"""Presentation-independent game session and versioned, local JSON saves."""
from copy import deepcopy
from dataclasses import asdict, fields, is_dataclass
import gzip
from functools import wraps
import itertools
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time
from types import UnionType
from typing import get_args, get_origin, get_type_hints
import zlib

from .content import ContentError, EpisodeResources, digest, presentation_feature, ran_to_its_end
from .games import GAMES, game_id
from .engine import POLL_WAIT_MS, EngineAction, EngineState
from .dialogue_animation import (DialogueAnimation, DialoguePortrait, DialogueHistory,
                                 ExpressionTransition, EXPRESSION_MS, IOS_EXPRESSION_MS)
from .background import BackgroundPan
from .character_picker import CharacterPicker, POSITIONS, MOST as PICKER_MOST
from .fade_transition import FadeTransition
from .dialogue_notice import hd_letter_start_ms, hd_notice_lifetime, notice_lifetime, notice_limit
from .dt_state import install_state
from .dtview_faceplace import DTNode, DTView, FaceplaceWall
from .portrait_effects import ExpressionDecorations
from .relationships import RelationshipAnimation, RelationshipChange
from .speaker_names import SpeakerNames
from .fonts import TextHistory, TextStyle, layout_text
from .menu_assets import MenuStrings
from .story_labels import prepare_labels, story_labels
from .title_screen import TitleScreen
from .loading import loading_waits, retained_word
from .minigames import MINIGAMES
from .shs11_games import GRID_SOUNDS, SOUND_RIGHT_PICK
from .cutscene import Cutscene, read_spec as read_cutscene_spec
from .x360_diss import PASS_SCORE
from .x360_games import SLOTS
from .shadows_rounds import ShadowsRound
from .text_input import input_fonts, validate_name
from .randomness import NativeRandom, RAND48_INITIAL, RAND48_MASK
from .reading import read_patiently
from .vm import BudgetExceeded, KiwiVM, StopKind, VMError, VMStop, linked_layout, signed16
from .episode_split import split_record, table_name

ARENA_FRAME_CAP_MS = 250                # New Rules' arena: the longest a single frame counts (as the minigames cap theirs)
LINE_KINDS = ('dialogue', 'message_panel')      # what counts as a line read (F4; skip_ahead.TEXT)
HISTORY_SIZE = 100                               # G1: the History page's entries, kept in the save
# An answer's key in the read-lines record, apart from any line's. Every choice keeps its answers, quizzes too (owner,
# 2026-11-29): nothing in the scripts tells a quiz from a story choice (a timer running out to 1000 is the usual timed
# story choice in both games, about 2,700 of them; Football Star's trivia is untimed), and a tick says only "picked".
PICKED_SALT = b'picked:'



def split_of(resources):
    """shshd-runtime: the split episode record (episode_split.py) of an episode split out of a pack, or None."""
    archive = getattr(resources, 'archive', None)
    if archive is None or not hasattr(archive, 'entries'):
        return None
    cached = getattr(resources, '_split_record', False)
    if cached is False:
        cached = split_record(archive)
        try:
            resources._split_record = cached
        except AttributeError:
            pass
    return cached

def _history_entry(entry):
    """A saved History entry: [kind, speaker, text], an answer's with its choice's point after (Rewind)."""
    if not isinstance(entry, list) or len(entry) not in (3, 4) or entry[0] not in ('line', 'answer'):
        return False
    if not all(isinstance(part, str) for part in entry[:3]):
        return False
    if len(entry) == 4:
        point = entry[3]
        return (entry[0] == 'answer' and isinstance(point, list) and len(point) == 4 and type(point[0]) is int
                and isinstance(point[1], str) and type(point[2]) is int and type(point[3]) is int)
    return True


# Story tree calls (services 102-112) one step of a story may make before its next screen: far past any story's few. Each
# writes the tree's file, so a script looping on one stood still for gigabytes of writes and then overran Python's own
# stack, long before the 50,000-call stop (audit VM-15).
MOST_TREE_CALLS = 250


class SaveError(ValueError):
    pass


class NewerSaveError(SaveError):
    """shshd-runtime: a save in a format this build does not read but a newer one does (a later version). It is not
    corrupt: the player keeps it where it is (v1.1.1 check, 2026-11-22)."""


class FileInUse(SaveError, OSError):
    """shshd-runtime: one of the player's files is there and can't be read just now (reading.py). It isn't damaged: nothing may
    be written over it, nor set aside."""


def transition_class(resources):
    """The game's queued-transition model: HD_SCENE_TRANSITION with an HD bundle (SHS HD's SHSFadeLayer), else
    SCENE_TRANSITION, or None."""
    profile = GAMES[game_id(resources)]
    library = getattr(resources, 'library', None)
    hd = library.hd_app_version() if hasattr(library, 'hd_app_version') else None
    if hd is not None and hasattr(profile, 'HD_SCENE_TRANSITION'):
        return profile.HD_SCENE_TRANSITION
    return getattr(profile, 'SCENE_TRANSITION', None)


def _typed_value(value, annotation, *, state_types=None):
    """Decode dataclass state without permitting arbitrary object construction."""
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is UnionType:
        for candidate in args:
            try:
                return _typed_value(value, candidate)
            except SaveError:
                pass
        raise SaveError('Invalid optional state value')
    if is_dataclass(annotation):
        names = {f.name for f in fields(annotation)}
        if not isinstance(value, dict) or set(value) != names:
            raise SaveError('Engine snapshot fields do not match this runtime')
        hints = get_type_hints(annotation)
        if annotation is EngineState:
            # Only the selected installed adapter supplies these concrete
            # dataclasses. Other games must have null fields, even when SHS
            # happens to be installed. Saved input cannot select a type.
            hints.update(word_grid=type(None), football=type(None), scene_transition=type(None))
            hints.update(state_types or {})
        return annotation(**{key: _typed_value(item, hints[key]) for key, item in value.items()})
    if origin is dict:
        if not isinstance(value, dict):
            raise SaveError('Expected a state map')
        result = {}
        for key, item in value.items():
            if args[0] is int and isinstance(key, str):
                try:
                    converted = int(key)
                except ValueError:
                    raise SaveError('Invalid numeric state key') from None
                if str(converted) != key:
                    raise SaveError('Noncanonical numeric state key')
                key = converted
            result[_typed_value(key, args[0])] = _typed_value(item, args[1])
        return result
    if origin in (list, tuple):
        if not isinstance(value, (list, tuple)):
            raise SaveError('Expected a state sequence')
        if origin is list:
            return [_typed_value(item, args[0]) for item in value]
        if len(value) != len(args):
            raise SaveError('Invalid state tuple size')
        return tuple(_typed_value(item, hint) for item, hint in zip(value, args))
    if type(value) is not annotation:
        raise SaveError(f'Expected state value of type {annotation.__name__}')
    return deepcopy(value)


SAVE_PAIR = ('.shs-auto.json', '.shs-save.json')
SAVE_STAMP = re.compile(rb'\{"saved_at":(\d{1,20}),')


def save_stamp(path):
    """When a save was made, by the number it starts with (Session.save; nanoseconds, later than the episode's other
    save's whatever the clock says), or None for one from before 2026-12-30 or that can't be read."""
    try:
        with open(path, 'rb') as stream:
            found = SAVE_STAMP.match(stream.read(48))
    except OSError:
        return None
    return int(found.group(1)) if found else None


def next_stamp(path):
    """The number for a save about to be written to `path`: past that of the episode's other one (the autosave's or Save
    Progress'), so that Continue knows the later of the two even in a folder copied without its dates (audit WIP-10)."""
    now = time.time_ns()
    for mine, other in (SAVE_PAIR, SAVE_PAIR[::-1]):
        if path.name.endswith(mine):
            return max(now, (save_stamp(path.with_name(path.name[:-len(mine)] + other)) or 0) + 1)
    return now


def read_packed_save(path) -> dict:
    """A gzipped JSON save (a tree scene's, Undo's, a replay's), or SaveError for one that can't be read, however it is
    damaged: cut short (EOFError), a changed bit (zlib.error), another file (OSError), not a save at all. FileInUse for one that
    is there and can't be read just now."""
    try:
        raw = read_patiently(path)
    except FileNotFoundError as error:
        raise SaveError(f'Cannot read the saved game: {error}') from error
    except OSError as error:
        raise FileInUse(f'The saved game could not be read just now ({error.strerror or error}). It is kept as it is.') from error
    try:
        data = json.loads(gzip.decompress(raw))
    except (OSError, ValueError, EOFError, zlib.error, RecursionError) as error:
        raise SaveError(f'Cannot read the saved game: {error}') from error
    if not isinstance(data, dict):
        raise SaveError('Cannot read the saved game: it is not one')
    return data


def _title_matches(engine, vm, args, details):
    """Whether a saved title card is this call's: a save keeps its two lines as shown, so they may be in any language the
    story has, with Story Corrections either way and an input's own words, as a line of dialogue's (audit WLK-1)."""
    return (len(args) == 4 and set(details) == {'title', 'subtitle', 'asset_id', 'flag'}
            and (details['asset_id'], details['flag']) == tuple(args[2:])
            and details['title'] in ({''} if args[0] < 0 else engine.shown_forms(engine.read_text(vm, args[0])))
            and details['subtitle'] in engine.shown_forms(engine.read_text(vm, args[1])))


def _validate_choice(details):
    try:
        options, values, enabled = (details[k] for k in ('options', 'values', 'enabled'))
        if not (isinstance(options, list) and isinstance(values, list) and isinstance(enabled, list)
                and len(options) == len(values) == len(enabled)
                and all(isinstance(v, str) for v in options)
                and all(type(v) is int and -32768 <= v <= 32767 for v in values)
                and all(type(v) is bool for v in enabled)
                and type(details['timeout_ms']) is int and 0 <= details['timeout_ms'] <= 32767
                and type(details['timeout_result']) is int
                and -32768 <= details['timeout_result'] <= 32767
                and all(isinstance(details[k], str) for k in ('title', 'text'))
                and all(type(details[k]) is int for k in ('character_id', 'portrait_mode'))
                and ('details' not in details or (isinstance(details['details'], list)
                                                  and len(details['details']) == len(options)
                                                  and all(isinstance(v, str) for v in details['details'])))):
            raise SaveError('Invalid choice data')
    except (KeyError, TypeError) as error:
        raise SaveError('Incomplete choice data') from error


def _sound_batch(operation):
    @wraps(operation)
    def run(self, *args, **kwargs):
        engine = self.engine
        if engine._sound_batch is not None:
            return operation(self, *args, **kwargs)
        engine._sound_batch = []
        try:
            return operation(self, *args, **kwargs)
        finally:
            engine._sound_batch = None
    return run


NESTED_SCRIPT_SERVICE, NESTED_SCRIPT_DEPTH = 223, 16


def claire_round_source(resources):
    """shshd-runtime: Claire Hart's rounds for the engine (EngineState.claire_round_source): a round's key -> its
    claire_round_style.RoundData, from the chcrounds add-on (Classic's keys, claire_round_services.round_key) or ch2rounds
    (Secret in the Shadows', from SHADOWS_KEY_BASE), or None for a round neither has."""
    library = getattr(resources, 'library', None)
    read = getattr(library, 'addon_resource', None)
    if read is None:
        return None
    cache = {}

    def spec_of(addon, resource=26000):
        if addon not in cache:
            shared = getattr(library, 'addon_json', None)          # (parsed once for the library: the renderer's too)
            if shared is not None:
                cache[addon] = shared(addon, resource)
            else:
                import json
                data = read(addon, resource)
                cache[addon] = json.loads(data) if data else None
        return cache[addon]

    def source(key):
        from .addon_features import round_source
        from .claire_round_services import is_addon_key, is_shadows_key, round_of
        from .claire_round_style import RoundData
        declared = round_source(getattr(library, 'game_id', None), key) if is_addon_key(key) else None
        if is_shadows_key(key) or declared is not None:
            # (an add-on's rounds are in the sequel's format: CUSTOM_ADDONS_PLAN.md A2)
            addon, resource, rules = declared or ('ch2rounds', 26000, '')
            spec = spec_of(addon, resource)
            found = (spec or {}).get('rounds', {}).get(str(key))
            entry = spec['scenes'].get(found[0]) if found else None
            if entry is None:
                return None
            scene, story, location, spotlight = found
            objects = entry['objects']
            options = {}
            if declared is not None:            # (an add-on's generic options: its spec's rules, the scene's counted)
                # (a scene may set its own list_size and to_find: User Test's silhouette rounds list 6 of their pictures)
                generic = dict(spec.get('rules') or {}, **{k: entry[k] for k in ('list_size', 'to_find') if k in entry})
                options = dict(list_size=int(generic.get('list_size', 6)), scoring=generic.get('scoring', True) is not False,
                               counted=[int(w) for w in entry.get('counted', ())])
                if generic.get('to_find'):
                    options['to_find'] = int(generic['to_find'])
                if generic.get('spam') is False:            # (no "Not So Fast" lock)
                    options['spam'] = False
                if generic.get('powerups') == 'hint':       # (one Hint refilling over hint_refill_s: User Test's own game's)
                    options['hint_refill_ms'] = max(1, round(float(generic.get('hint_refill_s', 45)) * 1000))
                    held = {a.get('addon') for a in getattr(library, 'addons', None) or ()}
                    options['sequel_powerups'] = 'ch2rounds' in held      # (Round Style's sequel power-ups need its art)
            return RoundData(addon, scene, [o[0] for o in objects], list(story), location or scene,
                             [o[1] for o in objects], {int(w): list(p) for w, p in entry.get('parts', {}).items()},
                             bool(spotlight), rules, options)
        if is_addon_key(key):
            return None                                             # (no add-on held declares it)
        spec = spec_of('chcrounds')
        if spec is None:
            return None
        epid, number = round_of(key)
        rounds = spec.get('rounds', {}).get(epid)
        if not rounds or not 1 <= number <= len(rounds):
            return None
        scene, story, *title = rounds[number - 1]
        entry = spec['scenes'].get(scene)
        if entry is None:
            return None
        return RoundData('chcrounds', scene, [o[0] for o in entry['objects']], list(story), title[0] if title else scene)
    return source


def addon_rounds_ready(library):
    """shshd-runtime (CUSTOM_ADDONS_PLAN.md A2): whether an add-on's declared rounds can be played here: one is held, and its
    rule set's screen has its HUD, the rule set's add-on's (ch2rounds, chcrounds) or the add-on's own: its spec's `hud` and
    `fonts` (the sequel's screen then reads its fonts, sounds and colours from it too)."""
    from .addon_features import game_table
    held = {a.get('addon') for a in getattr(library, 'addons', None) or ()}
    for addon, (_, _, resource, rules) in game_table(getattr(library, 'game_id', None), 'ROUND_SOURCES', {}).items():
        if addon not in held:
            continue
        if ('ch2rounds' if rules == 'shadows' else 'chcrounds') in held:
            return True
        shared = getattr(library, 'addon_json', None)
        try:
            own = (shared(addon, resource) or {}) if shared is not None else {}
            if own.get('hud') and own.get('fonts'):
                return True
        except (ContentError, ValueError):
            pass
    return False


SERIALS = itertools.count(1)


def cut_of(shown, script):
    """Whether `shown` is a line's `script` text, or the end or the start of it that Bonus Scenes or Skip Promos leaves
    (_cut_verdict, _cut_promo_line; audit WLK-2: a save on a named speaker's cut line never loaded)."""
    return shown == script or bool(shown) and (script.startswith(shown) or script.endswith(shown)
                                               or script[:1] == shown[:1] == '(' and len(shown) > 1 and script.endswith(shown[1:]))


def serial_of(session):
    """A session's own number, for what a renderer keeps of the line it drew: an address (`id`) is given to another session
    once this one is gone, so Undo or Load Progress could show the old one's page (audit VIEW-3)."""
    return getattr(session, 'serial', None) or id(session)       # (a test's stand-in has none)


class Session:
    """Execute original KiWi code until real player input is required.

    Unknown engine services stay suspended. A bounded advance prevents an
    unsupported script loop from freezing the desktop event loop forever.
    """
    # Whether answering a choice requests its click (exp-runtime v0.6.0). This fork's desktop plays the click itself at
    # the tap, before an HD choice's fade-out answers it, and switches this off.
    choice_click = True
    # Whether a timed choice's clock runs. The desktop's Disable Choice Timer (this player's option, not native) holds
    # it; `expire_choice` then lets it run out on request. Not saved: the remaining time is kept as it was.
    choice_timer = True
    # shshd-runtime: whether New Rules' minigame arena plays (nr_arena.py) where a translated story offers it; off, its
    # story plays the word game or timed choices it carries for apps without the arena. Not saved: read at each call.
    nr_arena = True
    arcade = None               # shshd-runtime: the Endless run it plays (arcade.ArcadeSession), whose app keeps no save of it
    grids_as_memory = False     # the "Use '11's Memory for Word Grid" switch: asked as each grid opens, so one already open stays
    shs11_seen_this_run = None  # the SHS '11 tutorials finished since the app started, from the player (shs11_games.py's note)
    shs11_hd_sounds = False     # '11's games drawn in the Word Grid skin have its sounds too (GRID_SOUNDS; owner, 2026-11-04)
    # F4 (owner, 2026-11-29): the set of this episode's lines the player has read (Session.line_key), the menu state's own
    # (the app hands it over as the episode starts); None keeps no record. Not saved: player.json keeps it. A skip turns
    # `noting_lines` off while it passes lines.
    read_lines = None
    noting_lines = True
    cutscenes = False           # shshd-runtime: whether a player draws storyboard cutscenes (desktop_cutscene)
    cast_couples = False        # shshd-runtime: High School Story's Cast Couples switch (hss_services)
    date_salvage = False        # shshd-runtime: High School Story's Date Salvage switch (hss_services)
    # shshd-runtime: Ask to Skip Mini-Games for New Rules' arena: service 213 waits (an 'arena_skip' screen) for the
    # result to give the story instead, or -1 to play. Off, it plays at once. Not saved: read at each call.
    skip_arena = False
    # shshd-runtime (Skip Promos, C3; promo_lines.py): the promo kinds the player skips. A dialogue line on the list for one
    # of them is answered before it is ever pending. Not saved: read at each line. `promo_skipped` counts the lines passed.
    skip_promos = ()
    promo_skipped = 0
    # shshd-runtime (Story Corrections, ROADMAP 3.61): whether the episode's fixes show (story_corrections.py; the engine
    # keeps its table, EngineState.correction_table). Not saved: set at each start, and live from the next line.
    _story_corrections = True
    promo_tables = None         # the list (promo_lines_data); a test's own in its place
    _promo_filter = None
    # shshd-runtime (ROADMAP 3.67): the episode was opened from the other half's link question (What Happened To Colt,
    # Part 1's "check out 'Cause of Death'?"): its opening hand-off lines pass unseen and its own question is answered
    # No, whatever kinds are on, until its first other line (owner, 2026-12-09: Part 2 starts straight into the story).
    # Not saved.
    link_arrival = False
    # shshd-runtime (C4): a bonus the bonus setting opened for a player who missed it earns no trophy (Stage 5 sets this
    # while such a branch plays); `trophy_tables` is the trophy list (score_lines_data), a test's own in its place.
    bonus_forced = False
    trophy_tables = None
    # Extras' Show Trophies and the bundle chapters the player had earned when the session began (MenuState.session):
    # a bundle's chapter menu marks them as it is drawn (score_lines.chapter_marks). Not saved: set at each start.
    show_trophies = 'earned'
    earned_chapters = frozenset()
    # Extras' Bonus Scenes (C4 stage 5): 'off', 'ask' or 'always' for a bonus test the player failed (score_lines_data.GATES;
    # KiwiVM.gates). Not saved: set at each start (MenuState.session).
    bonus_scenes = 'off'
    _gates_key = None
    # shshd-runtime (Choice Hints' retry loops, CHOICE_HINTS_PLAN.md W4): in an episode that reads a loop back to a question
    # as a wrong answer, the last choices of one chain of picks (choice_hints.chain_mark: each as it was asked), and the
    # panels answered since the last of them; a chain ends where more than choice_hints.CHAIN_PANELS pass. Not saved: a
    # restored game starts a new chain.
    hint_chain = ()
    _hint_panels = 0
    _hint_counted = None
    _loops_wanted = None
    # shshd-runtime: (the dialogue motion, its two-speaker line's partner ID or -1), so the next line knows whether its
    # partner is new. Not saved: a restore takes it from the restored line.
    _duet_line = None
    _extra_rows = 0
    # shshd-runtime (General's Aspect Ratio): (right, up) in units, where a bubble moves in a frame of another shape than
    # HD's (DialogueLayout.page `dialogue_offset`); (0, 0) headless and at 3:4. Only where it is drawn: not saved.
    dialogue_offset = (0, 0)

    @property
    def dialogue_extra_rows(self):
        """shshd-runtime (General's Aspect Ratio): rows a speaker's bubble may hold past HD's own (DialogueLayout.page),
        set by the player for a frame taller than 3:4; 0 headless and at 3:4. The display's, not the story's: a change
        re-pages the line on screen from where it is, and a save keeps HD's own page (snapshot), so it loads anywhere."""
        return self._extra_rows

    @dialogue_extra_rows.setter
    def dialogue_extra_rows(self, rows):
        if rows == self._extra_rows:
            return
        self._extra_rows = rows
        self._page_again()

    _text_scale = 1

    @property
    def text_scale(self):
        """shshd-runtime (Display's Text Size, text_size.py): the size a story's text is laid out and drawn at, set by the
        player; 1, the game's own, headless. The display's, as dialogue_extra_rows is."""
        return self._text_scale

    @text_scale.setter
    def text_scale(self, scale):
        if scale == self._text_scale:
            return
        self._text_scale = scale
        self._page_again()

    def _page_again(self):
        """The line on screen laid out again from where its page starts, after a change of the display's."""
        action = self.pending
        if action is None or action.name != 'dialogue' or 'page_end' not in action.details:
            return
        page = self.dialogue_page()
        if page is None:
            return
        action.details['page_end'] = page.end
        motion = self.engine.dialogue_animation
        if motion is not None:
            motion.fit(self._typed_length(action.details), self._wipe_lines(page) if motion.text_mode == 'wipe' else ())

    # shshd-runtime: service 223 (script) runs that script and comes back (NESTED_SCRIPT_SERVICE): the scripts waiting for one
    # to end, innermost last, each (scene, its machine with the call pending). Saved (version 39).
    nest_stack = ()

    def __init__(self, resources: EpisodeResources, *, start_script: int = 25001, ephemeral: bool = False):
        self.serial = next(SERIALS)
        GAMES[game_id(resources)]  # Fail before executing with a missing adapter.
        self.resources = resources
        # shshd-runtime (pack splitting, episode_split.py; owner, 2026-12-05): a split episode's record (the pack's menus it
        # answers, where its story ends) or None. `_split_given` counts the menus answered this play: until the last is,
        # the pack's lines before it are passed unseen. Not saved: a restored game tells (_split_given_at).
        self.split = split_of(resources)
        self._split_given = 0
        # An ephemeral session (a preview capture) never writes the library's shared tree file.
        self.ephemeral = ephemeral
        self.scene = start_script
        # shshd-runtime (C4, score_lines.py): the chapters this play has earned a trophy for, each when its trophy line was
        # shown (score_lines.WHOLE, or a bundle chapter's script). Not saved: the app keeps them in player.json as they
        # come (MenuState.keep_trophies), so a copy of the session carries them and a restored one starts empty.
        self.trophies = set()
        # shshd-runtime (G1; owner, 2026-11-29): the History page's last HISTORY_SIZE entries, [kind, speaker, text]: each
        # line shown ('line') and each answer picked ('answer'). Saved (version 51), so Continue shows what came before.
        self.history = []
        # shshd-runtime: a linked segment beside the scripts (New Rules' minigame library, from its addon), if any.
        linked = resources.linked_program() if hasattr(resources, 'linked_program') else None
        self.vm = KiwiVM(resources.program(start_script), **linked_layout(linked))
        self.engine = EngineState()
        self._set_build()
        self.engine.game_key = game_id(resources)
        self.engine.name_keys = self.name_keys()
        self.engine.object_portraits = self.object_portraits()
        self.engine.narration_portrait = bool(presentation_feature(resources, 'narration_portrait'))
        self._set_corrections()
        self.engine.app_version = getattr(resources.library, 'app_info', {}).get('CFBundleVersion')
        transition = transition_class(resources)
        if transition is not None:
            self.engine.scene_transition = transition()
        self.pending: EngineAction | None = None
        self.remaining_ms: int | None = None
        self.scene_loads = 0
        # Inputs this session has answered (a save says only that a story ended by it, `ended`): a first script's HALT ends
        # the episode only after the story ran (episode_ended).
        self.answered = 0
        self.nest_stack = []
        self._load_dt_view()
        self._vibrations = 0

    def take_vibrations(self) -> int:
        """Drain live device requests; saves never replay a past vibration."""
        count, self._vibrations = self._vibrations, 0
        return count

    @property
    def save_path(self) -> Path:
        return (self.resources.library.directory / 'saves'
                / (self.resources.identity['episode_sha256'] + '.shs-save.json'))

    def _badge_sounds(self):
        """shshd-runtime: a translated pack's own relationship sounds (profile TRANSLATED_BADGE_SOUNDS), or None for its game's."""
        from .content import pack_setting
        return pack_setting(self.resources, 'TRANSLATED_BADGE_SOUNDS')

    def _set_build(self):
        library = getattr(self.resources, 'library', None)
        version = library.hd_app_version() if hasattr(library, 'hd_app_version') else None
        self.engine.hd_version = version
        # shshd-runtime: the episode's own translations (resource 6: SHS '11's Italian), else the DSiWare add-on's,
        # asked for as each line is shown (the language can change)
        own = getattr(self.resources, 'own_languages', None)
        record = own() if callable(own) else None
        source = getattr(self.resources, 'episode_translation' if record is not None else 'dsi_translation', None)
        if source is not None:
            from .dsi import LANGUAGES, Source
            source = Source(source, tuple(record['languages']) if record is not None else LANGUAGES)
        self.engine.translation_source = source
        self.engine.claire_round_source = claire_round_source(self.resources)
        self.engine.claire_rounds_ready = any(a.get('addon') == 'chcrounds' for a in getattr(library, 'addons', None) or ())
        self.engine.claire2_rounds_ready = any(a.get('addon') == 'ch2rounds' for a in getattr(library, 'addons', None) or ())
        self.engine.addon_rounds_ready = addon_rounds_ready(library)
        self.engine.claire_powerups = getattr(getattr(self.resources, 'library', None), 'claire_powerups', 'once')
        self.engine.unlimited_hints = bool(getattr(getattr(self.resources, 'library', None), 'unlimited_hints', False))
        self.engine.claire_round_style = getattr(getattr(self.resources, 'library', None), 'claire_round_style', 'own')
        from .content import pack_setting
        self.engine.story_photo_mode = bool(pack_setting(self.resources, 'STORY_OBJECT_PHOTO', False))

    @staticmethod
    def original_tree(resources) -> bool:
        """Whether this is Football Star, the one episode whose tree the app itself built."""
        return (getattr(resources, 'record', None) or {}).get('builtin') == 'football-star'

    @staticmethod
    def tree_files(resources) -> tuple[Path, Path]:
        """Where an episode's story tree and its scenes' saved games live: `(tree file, folder of <serial>.json.gz)`. Not tied
        to any one save -- matching the real app's own tree_<serial>.sav files, which live in the app's shared cache
        directory and persist across separate playthroughs (confirmed from a real device's own data; see
        legacy/findings.md). The app only ever had Football Star's tree, which keeps the library's `dtview_tree.json` and
        `dtsaves/`; any other episode that builds one (an authored episode) has its own, by its content hash, so its
        scenes never join Football Star's."""
        directory = resources.library.directory
        if Session.original_tree(resources):
            return directory / 'dtview_tree.json', directory / Session.TREE_STATE_DIRECTORY
        key = resources.identity['episode_sha256']
        return directory / 'dtview' / f'{key}.json', directory / Session.TREE_STATE_DIRECTORY / key

    @property
    def dt_view_path(self) -> Path:
        return self.tree_files(self.resources)[0]

    durable = True      # forced to disk after every write; a bulk run (tree_explorer) turns it off

    def _load_dt_view(self) -> None:
        path = self.dt_view_path
        try:
            self.engine.dt_view = DTView.from_dict(json.loads(read_patiently(path).decode('utf-8')))
        except OSError as error:
            if self.ephemeral or isinstance(error, (FileNotFoundError, NotADirectoryError)):
                return                      # (none yet)
            # (It went on with an empty tree, and the next scene wrote that over the real one: audit WIP-3.)
            raise FileInUse(f"The story's Decision Tree could not be read just now ({error.strerror or error}).") from error
        except (KeyError, TypeError, AttributeError, ValueError, RecursionError) as error:
            # A damaged or foreign file: the story plays on with an empty tree, whose next scene writes a new file. The old
            # one is kept beside it, as a save that can't be loaded is. (A wrong key's ValueError went on, and the episode's
            # good save was taken for the damaged file: audit SAVE-11.)
            logging.warning('The story tree %s cannot be read, and is set aside: %s', path.name, error)
            self.engine.dt_view = DTView()
            if not self.ephemeral:
                try:
                    path.replace(path.with_name(path.name + '.corrupt'))
                except OSError as failed:
                    logging.warning('Could not set the story tree aside: %s', failed)

    def _save_dt_view(self) -> None:
        if self.ephemeral:
            return
        path = self.dt_view_path
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                             prefix='.dtview-', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(json.dumps(self.engine.dt_view.to_dict(), ensure_ascii=False, separators=(',', ':')))     # dump() streams token by token
                stream.write('\n')
                stream.flush()
                if self.durable:
                    os.fsync(stream.fileno())
            temporary.replace(path)
        except (OSError, RecursionError) as error:      # (a file a virus scanner holds: the story goes on, and the next scene writes it)
            logging.warning('Could not save the story tree: %s', error)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    # -- the story tree's per-node saves and warping --------------------------------------------------------------

    TREE_STATE_DIRECTORY = 'dtsaves'
    # Entity 0's integer properties `warpToNode:` keeps across the load (their meaning is not known).
    WARP_KEPT_PROPERTIES = (0xbbc, 0xbbd, 0xbbe, 0xbda, 0xbdc, 0xbdf)

    def _tree_state_path(self, serial: int) -> Path:
        return self.tree_files(self.resources)[1] / f'{serial}.json.gz'

    def tree_serials(self) -> set:
        """The tree nodes that have a saved game (the app's `tree_<serial>.sav` files): the ones that can be warped to."""
        if self._tree_serials is None:
            try:
                names = self.tree_files(self.resources)[1].glob('*.json.gz')
                self._tree_serials = {int(path.name[:-8]) for path in names if path.name[:-8].isdecimal()}
            except (OSError, AttributeError):
                self._tree_serials = set()
        return self._tree_serials

    _tree_serials = None

    def has_tree_state(self, node) -> bool:
        return node is not None and node.serial in self.tree_serials()

    def _save_tree_state(self, node) -> None:
        """`SHSEngine::saveGameFile("tree_<serial>.sav")` at the end of `addNode`: the whole game as it is now."""
        if self.ephemeral or node is None or not node.serial:
            return
        path, temporary = self._tree_state_path(node.serial), None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # No screen is pending yet, so the previous screen's animation is not part of this point. Nor is the tree
            # (a warp keeps the live one), which would make every save grow with it.
            engine = self.engine
            animation = engine.dialogue_animation
            engine.dialogue_animation = None
            try:
                state = self.snapshot()
            finally:
                engine.dialogue_animation = animation
            data = gzip.compress(json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 3)
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.tree-', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
            temporary.replace(path)
        except (OSError, AttributeError) as error:
            logging.warning('Could not save tree node %s: %s', node.serial, error)
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
            return
        self.tree_serials().add(node.serial)

    def name_keys(self) -> dict:
        """shshd-runtime: the names this episode keeps under other keys (presentation `name_keys`), {} for none."""
        cached = self.__dict__.get('_name_keys')
        if cached is None:
            from .content import declared
            try:
                cached = dict(declared(self.resources, 'name_keys') or {})
            except Exception:           # (an episode without a record, or resources that can't say)
                cached = {}
            self._name_keys = cached
        return cached

    def object_portraits(self) -> dict:
        """shshd-runtime: {name: picture bank} for this pack's named things with a picture (the profile's
        TRANSLATED_OBJECT_PORTRAITS), {} for none."""
        record = getattr(self.resources, 'record', None) or {}
        return dict(getattr(GAMES.get(game_id(self.resources)), 'TRANSLATED_OBJECT_PORTRAITS', {}).get(record.get('pack_id'), {}))

    def share_names(self, table: dict) -> None:
        """Make the engine's name-replacement table (`$USR`, `$ZOE`, `$DATE`... -- services 46, 47 and 113 and every
        `$KEY` in shown text) the library's own `table` (player.json `names`), as the app's `SHSEntityTable` renames
        are one table for the whole install: saved in shs_options.sav, loaded at start and never cleared by a new game,
        episode or loaded save. Keys only this session's save holds (written before the table was shared) join it; a
        key the table already has keeps the table's value."""
        for key, value in self.engine.strings.items():
            table.setdefault(key, value)
        self.engine.strings = table

    def share_store(self, table: dict) -> None:
        """shshd-runtime (HSS_HU_PLAN.md H2): make the engine's game store (EngineState.store, owner STORE_OWNER's numbers)
        the library's `table` for the episode's game (player.json `stores`), as share_names does the names: kept across
        its episodes, never changed by loading a save, Undo or Rewind (owner, 2026-11-30: the latest values stay). Keys
        only this session's save holds join it; a key the table already has keeps the table's value."""
        for key, value in self.engine.store.items():
            table.setdefault(key, value)
        self.engine.store = table

    def warp(self, node) -> 'Session':
        """`SHSDTView warpToNode:` -- load the game saved at `node`, then put back what a load must not change: the
        tree itself (its shape is not part of a save) with `node` current, the six kept properties, the 200 entity
        names and `$USR`; the message wall is emptied. Returns the new session, run to its next input."""
        if not self.has_tree_state(node):
            raise SaveError('There is no saved game for that scene')
        restored = Session.from_snapshot(self.resources, read_packed_save(self._tree_state_path(node.serial)))
        live, engine = self.engine, restored.engine
        view = live.dt_view
        # `installStateData` sets Football Star's 67 tracked variables; another episode's scene save already holds its state.
        if view.root is not None and node.deltas is not None and self.original_tree(self.resources):
            view.sweep_forward(view.root)                   # the scene's state as the story followed now leaves it
            if node.active:
                install_state(engine, node.snapshot)       # `installStateData`: the 67 tracked variables, then what is kept below
        engine.character_names = dict(live.character_names)
        engine.name_keys, engine.object_portraits = live.name_keys, live.object_portraits
        engine.narration_portrait = live.narration_portrait
        engine.correction_table, engine.corrections_on = live.correction_table, live.corrections_on
        engine.player_calls, engine.player_lines = live.player_calls, live.player_lines
        engine.strings[engine.name_key('$USR')] = live.strings.get(live.name_key('$USR'), '')
        engine.store = live.store                           # (the game store, as the names: kept)
        for property_id in self.WARP_KEPT_PROPERTIES:
            key = live.number_key(0, property_id)
            if key in live.numbers:
                engine.numbers[key] = live.numbers[key]
            else:
                engine.numbers.pop(key, None)
        view.accumulators.clear()                           # (`accumulators_set` is emptied before the sweep)
        view.current, view.pending_result_index, view.awaiting_result = node, 0, False
        view.sweep_forward(node)                        # `warpToNode:` sweeps the flags forward from the target
        engine.dt_view = view
        wall = live.faceplace
        wall.clear()
        engine.faceplace, engine.faceplace_toast = wall, None
        restored._tree_serials = self._tree_serials
        restored.advance()
        return restored

    @property
    def episode_exited(self) -> bool:
        return self.pending is not None and self.pending.name == 'episode_exit'

    @property
    def episode_ended(self) -> bool:
        """Service 7/63's exit, or a HALT with no script left to load. CoD's "Your Case: The Missing Child" "Try again"
        branch ends that way in a scheduled scene instead of calling scene 25003's exit routine, leaving a blank scene
        with its music playing; and eight one-script SHS episodes end so in their first (Easter Egg Hunt, O.M.G.! It's
        St. Patrick's Day!, the Homecoming vote packages), which sat on their last scene for good (owner, g54,
        2026-11-20): once this session has answered an input there. A first script that halts before any input (a
        test's whole story) keeps its ordinary resumable state, as a save made at such a HALT does (_finished_save).
        What the native scene shows after such a HALT is unverified; the player hands it back to the menu like an
        exit."""
        if self.pending is None:
            return False
        return self.pending.name == 'episode_exit' or (self.pending.name == 'finished'
                                                       and (self.scene_loads > 0 or self.answered > 0))

    @property
    def transitioning(self) -> bool:
        transition = self.engine.scene_transition
        return transition is not None and transition.active

    @property
    def choice_ready(self) -> bool:
        """Native SHSUIMenu ignores selections during its 250 ms attachment."""
        return self.engine.choice_ms >= 250

    @property
    def minigame_unstarted(self) -> bool:
        """Entry prompt eligibility, including saves made before this feature."""
        action = self.pending
        if not action or action.name not in MINIGAMES or action.details.get('minigame_started', False):
            return False
        game = getattr(self.engine, action.name)
        if action.name == 'word_game':
            return game.round == 1 and game.entry_ms == 400 and game.remaining_ms == game.duration_ms
        if action.name == 'word_grid':
            return game.visual_ms == 0 and game.phase == -2 and game.phase_ms == 1000 and game.round == 1
        if action.name in ('x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle', 'shs11_memory', 'shs11_reflex',
                           'brew_catch', 'claire_round', 'hss_bubbles'):
            return not game.started
        return game.visual_ms == 0 and game.phase == 20 and game.phase_elapsed_ms == 0 and game.round == 0

    def start_minigame(self):
        if not self.pending or self.pending.name not in MINIGAMES:
            raise ValueError('There is no pending minigame')
        self.pending.details['minigame_started'] = True

    @_sound_batch
    def skip_minigame(self, success: bool):
        """Explicit cheat; finish only an implemented minigame's real callback."""
        if type(success) is not bool:
            raise ValueError('Minigame success must be true or false')
        if not self.pending or self.pending.name not in MINIGAMES or self.transitioning:
            raise ValueError('There is no skippable minigame')
        self.start_minigame()
        kind = self.pending.name
        game = getattr(self.engine, kind)
        if kind == 'word_game':
            # This service returns a score, not a boolean or a supplied target.
            # shshd-runtime: a perfect game's score, or zero (WordGame.skip_score; was the highest VM word, 32767,
            # which a Creator story that shows the score printed). Retain a valid deal
            # count if a native scene transition holds the callback for saving.
            game.score = game.skip_score() if success else 0
            game.round = max(game.round, game.score + 1)
        elif kind == 'word_grid':
            # Explicit success/failure, including tutorial grids with target 0
            # that ordinary play cannot fail. No raw grid score escapes the UI.
            return self._complete_minigame(result=int(success))
        elif kind == 'x360_slot':
            return self._complete_minigame(result=SLOTS if success else 0)
        elif kind == 'x360_leash':
            return self._complete_minigame(result=int(success))
        elif kind == 'brew_catch':
            return self._complete_minigame(result=game.target if success else 0)
        elif kind == 'claire_round':
            if getattr(game, 'scoring', True):          # (I1: a skipped round counts 0 toward the case's trophy)
                from .score_lines import note_round
                note_round(self.engine, getattr(self.resources, 'record', None), 0)
                self._remember_round_stars()
            return self._complete_minigame(result=0)    # (its story reads no result: it has one outcome)
        elif kind == 'x360_puzzle':
            return self._complete_minigame(result=0)    # (its story reads no result)
        elif kind == 'x360_diss':
            return self._complete_minigame(result=PASS_SCORE + 1 if success else 0)
        elif kind == 'x360_battle':
            return self._complete_minigame(result=10 if success else 0)     # the grade: the best, or none
        elif kind in ('shs11_memory', 'shs11_reflex'):
            return self._complete_minigame(result=getattr(game, 'best_result', 2) if success else 0)
        elif kind == 'hss_bubbles':
            return self._complete_minigame(result=game.spec['stars'][2] if success else 0)     # (three stars, or none)
        else:
            # Preserve starting scores where possible, adding enough points for
            # the requested side to win by a touchdown without signed overflow.
            winner, loser = (game.home, game.away) if success else (game.away, game.home)
            loser = min(32760, max(0, loser))
            winner = min(32767, max(winner, loser + 7))
            game.home, game.away = (winner, loser) if success else (loser, winner)
        return self._complete_minigame()

    # -- shshd-runtime: Claire Hart's rounds (claire_rounds.ClaireRound; the player finds what a tap hits) ------------------
    def _claire(self):
        if not self.pending or self.pending.name != 'claire_round' or self.transitioning:
            raise ValueError('There is no Claire Hart round')
        self.pending.details['minigame_started'] = True
        game = self.engine.claire_round
        game.started = True
        return game

    def claire_tap(self, objects):
        """A tap on the scene over `objects` (their places in the scene, topmost first): the object found, or None."""
        if not isinstance(objects, (list, tuple)) or any(type(o) is not int for o in objects):
            raise ValueError("A round's tap is a list of the objects under it")
        return self._claire().tap(list(objects))

    def claire_use(self, what: str):
        """The hint or a power-up: Classic's ('hint', 'focus', 'locator', 'clairvoyance', 'time_warp') or, under the sequel's
        rules (shadows_rounds.ShadowsRound), 'sensor', 'hint', 'time_warp', 'clairvoyance' and the close-up's 'open_pip' /
        'close_pip': whether it was used."""
        game = self._claire()
        random = self.engine.random
        if isinstance(game, ShadowsRound):
            moves = {'sensor': lambda: game.use_sensor() is not None, 'hint': lambda: bool(game.hint()),
                     'time_warp': game.warp_time, 'clairvoyance': game.clairvoyance,
                     'open_pip': lambda: game.open_pip() or game.pip_open,
                     'close_pip': lambda: game.close_pip() or not game.pip_open}
        else:
            moves = {'hint': lambda: game.hint(random) is not None, 'focus': lambda: game.focus(random) is not None,
                     'locator': game.locate, 'clairvoyance': game.clairvoyance, 'time_warp': game.warp_time}
        if what not in moves:
            raise ValueError(f'No such hint or power-up: {what}')
        return moves[what]()

    def claire_backing(self):
        """A tap on the open close-up's empty backing (the sequel's rules): it feeds the spam check, no misclick."""
        game = self._claire()
        if isinstance(game, ShadowsRound):
            game.backing_tap()

    def claire_pick(self, slot: int):
        """A name picked for the Psychic Locator (Classic's rules)."""
        if type(slot) is not int:
            raise ValueError('A slot is a number')
        game = self._claire()
        return game.pick_located(slot) if not isinstance(game, ShadowsRound) else False

    def claire_continue(self):
        """The Level Summary's Continue: the story goes on."""
        game = self._claire()
        if not game.over:
            raise ValueError('The round is still being played')
        summary = game.summary()
        if summary.get('scoring', True):        # (I1: the case's trophy counts each scored round's half-stars)
            from .score_lines import note_round
            note_round(self.engine, getattr(self.resources, 'record', None), summary['half_stars'])
            self._remember_round_stars()
        game.finish()
        return self._complete_minigame()

    _kept_round_stars = ()

    def _remember_round_stars(self):
        """I1: a copy of this play's rounds' half-stars while the engine holds them. A case's exit (service 7/63) clears
        the engine's numbers as the native scene does (Engine.close_episode), so its end asks this copy (smoke test
        2026-12-02: no case ever earned its trophy)."""
        from .score_lines import round_stars
        stars = round_stars(self.engine)
        if stars:
            self._kept_round_stars = tuple(stars)

    def note_case_trophy(self):
        """I1 (score_lines.case_trophy): at a Claire Hart case's end, its rounds averaging four stars earn its trophy."""
        from .score_lines import WHOLE, case_trophy, round_stars
        if WHOLE in self.trophies or not self.episode_ended:
            return
        stars = round_stars(self.engine) or list(self._kept_round_stars)
        if case_trophy(self.engine, getattr(self.resources, 'record', None), stars):
            self.trophies.add(WHOLE)

    @_sound_batch
    def skip_shs11(self, result: int):
        """shshd-runtime: finish the pending SHS '11 game with `result`, the skip prompt's outcome."""
        if not self.pending or self.pending.name not in ('shs11_memory', 'shs11_reflex') or self.transitioning:
            raise ValueError("There is no skippable SHS '11 game")
        self.start_minigame()
        return self._complete_minigame(result=result)

    @_sound_batch
    def skip_hss_bubbles(self, score: int):
        """shshd-runtime: finish the pending bubble game with `score`, the skip prompt's outcome."""
        if not self.pending or self.pending.name != 'hss_bubbles' or self.transitioning:
            raise ValueError('There is no skippable bubble game')
        if type(score) is not int or score < 0:
            raise ValueError("A bubble game's score is a number")
        self.start_minigame()
        return self._complete_minigame(result=score)

    # -- shshd-runtime: High School Story's bubble game (hss_bubbles.BubbleGame; the player finds what a touch takes) ---------
    HSS_BUBBLE_MOVES = ('answer', 'tap', 'grab', 'drag', 'release', 'leave')

    @_sound_batch
    def hss_bubbles_move(self, move: str, *args):
        """A move in the bubble game: answer(yes), tap(), grab(bubble), drag(bubble, dx, dy), release(bubble[, vx, vy]) in
        points (a second) with y up, leave(); returns its outcome (whether a bubble moved, for the last four)."""
        if not self.pending or self.pending.name != 'hss_bubbles' or self.transitioning:
            raise ValueError('There is no bubble game')
        if move not in self.HSS_BUBBLE_MOVES:
            raise ValueError(f'No such bubble game move: {move}')
        if any(type(a) not in (int, float, bool) for a in args):
            raise ValueError("A bubble game move's arguments are numbers")
        self.pending.details['minigame_started'] = True
        game = self.engine.hss_bubbles
        game.started = True
        outcome = getattr(game, move)(*args)
        self._hss_bubble_sounds(game)
        return outcome

    def hss_bubbles_fit(self, height):
        """The player's frame's height for the bubble game's world (points, 384 wide: BubbleGame.fit), before its first
        bubble; not a move (the round isn't started by it). Whether the world changed."""
        if not self.pending or self.pending.name != 'hss_bubbles' or self.engine.hss_bubbles is None:
            return False
        if type(height) not in (int, float):
            raise ValueError("The bubble game's height is a number")
        return self.engine.hss_bubbles.fit(height)

    def _hss_bubble_sounds(self, game):
        from .hss_bubbles import SOUNDS
        if game.sounds:
            self.engine.request_sound(*(SOUNDS[s] for s in game.sounds if s in SOUNDS))
            game.sounds.clear()

    @_sound_batch
    def skip_x360_slot(self, points: int):
        """shshd-runtime: finish the pending slot machine with `points`, the skip prompt's outcome."""
        if not self.pending or self.pending.name != 'x360_slot' or self.transitioning:
            raise ValueError('There is no skippable slot machine')
        self.start_minigame()
        return self._complete_minigame(result=points)

    @_sound_batch
    def skip_brew_catch(self, score: int):
        """shshd-runtime: finish the pending BREW catch game with `score` (0 to its target), the skip prompt's outcome
        (choice_hints.brew_catch_outcomes: a game may have more than winning and losing)."""
        if not self.pending or self.pending.name != 'brew_catch' or self.transitioning:
            raise ValueError('There is no skippable catch game')
        if type(score) is not int or not 0 <= score <= self.engine.brew_catch.target:
            raise ValueError('A catch game score is from 0 to its target')
        self.start_minigame()
        return self._complete_minigame(result=score)

    @_sound_batch
    def skip_word_game(self, score: int):
        """shshd-runtime: finish the pending word quiz with `score`, the skip prompt's outcome
        (choice_hints.word_game_outcomes: a quiz may have more than winning and losing)."""
        if type(score) is not int or not 0 <= score <= 32767:
            raise ValueError('A word quiz score is a word from 0 to 32767')
        if not self.pending or self.pending.name != 'word_game' or self.transitioning:
            raise ValueError('There is no skippable word quiz')
        self.start_minigame()
        game = self.engine.word_game
        game.score = score
        game.round = max(game.round, score + 1)
        return self._complete_minigame()

    def _complete_minigame(self, *, result=None):
        kind = self.pending.name
        game = getattr(self.engine, kind)
        if kind == 'word_game':
            game.settle_clocks()
            if not self._complete_choice(game.score):
                return self.pending
        else:
            if kind == 'football':
                self.engine.football_scores = [game.home, game.away]
            elif kind == 'word_grid':
                self.engine.grid_part_score = game.part_score
            self.vm.resume(game.result if result is None else result)  # UI result cells are unchanged.
            self.pending = None
        setattr(self.engine, kind, None)
        return self.advance()

    def dialogue_page(self, extra_rows=None, text_scale=None):
        """Layout is a session contract, shared by headless and desktop input. `extra_rows`: in place of the display's
        own (dialogue_extra_rows), as `text_scale`."""
        action = self.pending
        if not action or action.name != 'dialogue' or not hasattr(self.resources, 'dialogue_layout'):
            return None
        duet = self.dialogue_duet()
        partner = (self.engine.substitute(self.engine.character_names.get(duet.character_id, ''))
                   if duet is not None else None)
        details, narration_theme = self.look_line()
        return self.resources.dialogue_layout().page(details, action.details.get('page_start', 0),
                                                    names=self.engine.speaker_names, text_history=self.bitmap_history,
                                                    duet=duet, partner_name=partner,
                                                    narration_theme=narration_theme,
                                                    extra_rows=self.dialogue_extra_rows if extra_rows is None
                                                    else extra_rows, dialogue_offset=self.dialogue_offset,
                                                    text_scale=self.text_scale if text_scale is None else text_scale)

    def look_line(self):
        """shshd-runtime: (the pending line's details, its narration theme) as Story UI's look draws them: SHS HD's look in
        Cause of Death colours each speaker by the speaker key (game_look.look_line; CROSS_GAME_SKINS_PLAN.md S4),
        anything else is the line as it is. Only drawing changes: the pending details (and saves) keep the game's own
        types. The emphasis colour follows the last speaker the look coloured, as the engine's does."""
        details = self.pending.details
        from .game_look import look_line, look_resources
        look = look_resources(self.resources)
        lined = (look_line(look, self.engine, details, self.__dict__.get('_look_emphasis'))
                 if look is not self.resources else None)
        if lined is None:
            return details, self.narration_theme()
        details, narration = lined
        own = details['theme'] if details.get('presentation_mode') in (1, 2) else narration
        if own in (1, 2):
            self.__dict__['_look_emphasis'] = own
        return details, narration if narration is not None else (
            None if details.get('presentation_mode') == 3 else self.narration_theme())

    def narration_theme(self):
        """shshd-runtime: a translated pack's colour for a named line without a portrait (panel mode 3), or None. The
        game profile's TRANSLATED_NARRATION_THEMES names a global number the translator sets around such a line:
        1 blue, 2 pink, 3 gray, 0 the line's own. New Rules gives an object or unseen voice (a TV, a radio) its gray
        bubble and an off-stage character its own colour; SHS shows both as named lines (15) without a portrait.
        Any other episode can declare its own number (presentation_feature, resource 3)."""
        action = self.pending
        if not action or action.name != 'dialogue' or action.details.get('presentation_mode') != 3:
            return None
        # The profile's TRANSLATED_NAMED_LINE_THEMES (owner, 2026-11-18): a speaker's own colour by name first, then the number
        # the translator set, then the pack's default ('*'); 0 is the yellow named-line box.
        table = getattr(GAMES.get(game_id(self.resources)), 'TRANSLATED_NAMED_LINE_THEMES', {}).get(
            (getattr(self.resources, 'record', None) or {}).get('pack_id'), {})
        speaker = action.details.get('speaker') or ''
        if speaker in table:
            return table[speaker] if table[speaker] in (1, 2, 3) else None
        key = presentation_feature(self.resources, 'narration_theme')
        theme = self.engine.numbers.get(self.engine.number_key(0, key), 0) if key is not None else 0
        if theme in (1, 2, 3):
            return theme
        theme = table.get('*', 0)
        return theme if theme in (1, 2, 3) else None

    def portrait_effect(self):
        """shshd-runtime: the emoticon over a translated pack's speaker on this line, as (effect, image ID), or None.
        The game profile's TRANSLATED_PORTRAIT_EFFECTS names the global number the translator sets around the line (an
        emoticon_effects effect, 1-6) and the pack's first effect image; a line with a portrait shows it. The number is
        part of the saved state, so a restored line shows its effect again. Any other episode can declare its own
        number and an image per effect (presentation_feature, resource 3); an effect without an image shows none."""
        action = self.pending
        if not action or action.name != 'dialogue' or action.details.get('presentation_mode') not in (1, 2):
            return None
        spec = presentation_feature(self.resources, 'portrait_effects')
        if spec is None:
            return None
        from .emoticon_effects import EFFECTS
        effect = self.engine.numbers.get(self.engine.number_key(0, spec[0]), 0)
        image = spec[1][effect - 1] if effect in EFFECTS else None
        return (effect, image) if image is not None else None

    def dialogue_duet(self):
        """shshd-runtime: the second speaker of a translated pack's two-speaker line, as a DialoguePortrait on the
        other side from the first, or None. The game profile's TRANSLATED_DUETS names the global numbers the
        translator sets around the line (pack -> (partner key, expression key), the partner as its ID + 1); they are
        part of the saved state, so a restored line finds its partner again. Any other episode can declare its own
        numbers (presentation_feature, resource 3)."""
        action = self.pending
        if not action or action.name != 'dialogue' or action.details.get('presentation_mode') not in (1, 2):
            return None
        keys = presentation_feature(self.resources, 'duet')
        if keys is None:
            return None
        engine = self.engine
        partner = engine.numbers.get(engine.number_key(0, keys[0]), 0) - 1
        variants = engine.character_art_variants.get(partner, ())
        if partner < 0 or partner == action.details['visible_character_id'] or not variants:
            return None
        expression = max(0, engine.numbers.get(engine.number_key(0, keys[1]), 0))
        art = variants[expression % len(variants)]
        if art < 0:
            return None
        return DialoguePortrait(partner, art, 3 - action.details['presentation_mode'],
                                engine.numbers.get(engine.number_key(partner, 651), 0), expression)

    def _duet_partner(self):
        duet = self.dialogue_duet()
        return duet.character_id if duet is not None else -1

    @property
    def bitmap_history(self):
        # CSFont does not use Android's global previous-byte variable.
        return self.engine.text_history if getattr(self.resources.library, 'kind', 'apk') == 'apk' else None

    def _prepare_continue_text(self):
        if (self.bitmap_history is None or not hasattr(self.resources, 'dialogue_layout')
                or not hasattr(self.resources, 'read_ui_resource')):
            return
        font = self.resources.dialogue_layout().font('TrebuchetMS_Bold14')
        text = MenuStrings.load(self.resources)[29]
        self.bitmap_history.update('dialogue_continue', font, text,
                                   layout_text(font, text, 2**31, TextStyle(16, 5)))

    def name_input_metrics(self):
        """Use the selected game's glyph advances for both input paths.

        `hd` follows the engine build being emulated: an imported HD app
        bundle (its HD-only resource 155 is present) brings the HD build's
        name-entry rules, otherwise Android's. Cause of Death is iOS-only, so
        it always takes the iOS rules (this fork): its 1.4.7
        `SHSUITextEntry::tick` (0003ee0e-0003ee96) keeps letters and digits
        as typed with no length cap, and the first letter is capitalized by
        the iPhone keyboard (a UITextView's default), not by the game. Its
        typed answers expect that capital ("Ipconfig"); desktop keyboards do
        not add it, and Android's rules also lowercased later capitals."""
        try:
            hd = self.resources.hd_asset(155) is not None or game_id(self.resources) == 'cod'
        except AttributeError:
            hd = game_id(self.resources) == 'cod'
        # No spaces in CoD answers (owner's decision, 2026-10-21). exp-runtime v0.6.0 accepts ASCII spaces in CoD as its
        # owner's convenience (text_input.accept_name_character(allow_space=True)). This fork keeps the native filter:
        # CoD 1.4.7's SHSUITextEntry::tick (0003ee0e-0003ee96) keeps only a-z, A-Z and 0-9, and every answer the
        # scripts accept has a space-free spelling (docs/NAME_INPUT.md, the 2026-10-15 audit).
        policy = dict(hd=hd, allow_space=False)
        if not hasattr(self.resources, 'dialogue_layout'):
            return dict(font=None, cursor_width=0, **policy)
        layout = self.resources.dialogue_layout()
        name, cursor = input_fonts(self.resources)
        return dict(font=layout.font(name), cursor_width=layout.font(cursor).glyph('|').advance, **policy)

    def _ios_dialogue(self):
        """The iOS builds' dialogue (SHS HD, or an IPA library): CSFont paging and SHSUIDialog's own clocks."""
        return self.engine.hd_version is not None or getattr(self.resources.library, 'kind', 'apk') == 'ipa'

    text_animation = 'letters'      # General's Text Animation (dialogue_animation.TEXT_ANIMATIONS), set by the player

    def _text_reveal(self, motion):
        """`motion` (the page's animation) in General's Text Animation: a wipe takes each visible line's share of the
        region's width at WIPE_LINE_MS (`addTypingAnimations:lineTime:` steps by the line's display length over the
        drawRegion's width); without a layout to measure, letter by letter."""
        from .dialogue_animation import TEXT_ANIMATIONS
        # (The player keeps the setting on the library, which outlives a session: a load or a restart keeps it.)
        mode = getattr(getattr(self.resources, 'library', None), 'text_animation', None) or self.text_animation
        mode = mode if mode in TEXT_ANIMATIONS else 'letters'
        lines = ()
        if mode == 'wipe':
            lines = self._wipe_lines(self.dialogue_page())
            if not lines:
                mode = 'letters'
        motion.set_text(mode, lines)
        from . import motion as ui_motion
        if ui_motion.reduced():
            motion.reduce()                 # General's Limited Animations: the page in its final state at once
            self._note_expression(motion)
        return motion

    def _note_expression(self, motion):
        """A line's expression, once it's requested, is the speaker's last one (the hidden history a save checks it by)."""
        if motion.portrait is not None and motion.presentation_ms >= motion.expression_ms:
            value = motion.expression & 255
            self.engine.dialogue_history.expressions[motion.portrait.character_id] = value - 256 if value > 127 else value

    @staticmethod
    def _wipe_lines(page):
        """Each visible line's time in a wipe (_text_reveal), or () without a layout to measure."""
        from math import ceil
        from .dialogue_animation import WIPE_LINE_MS
        width = getattr(page, 'body_width', 0) if page is not None else 0
        return [max(0, ceil(line.width / width * WIPE_LINE_MS)) for line in page.body.lines] if width > 0 else ()

    def _typed_length(self, details):
        """The source indices a page's reveal runs over. Android's cursor scans the whole remaining substring; the iOS
        builds type only the page's own lines (`-[SHSTextLayer setupTypingLayers]` lays out the visible lines and
        `addTypingAnimations:lineTime:` ends with the last of them), so their Continue comes when the page is out."""
        end = details.get('page_end', len(details['text'])) if self._ios_dialogue() else len(details['text'])
        return end - details['page_start']

    def _prepare_dialogue(self, *, new_name=False, update_text=False):
        details = self.pending.details
        history = self.bitmap_history if update_text else None
        if new_name and hasattr(self.resources, 'dialogue_layout'):
            displayed = self.resources.dialogue_layout().prepare_name(
                details, self.engine.speaker_names, text_history=history)
            if details['presentation_mode'] != 4:
                # Native display-only spacing corrections modify the panel's
                # retained string; the script's character metadata stays intact.
                self.engine.panel.speaker = displayed
        details.setdefault('page_start', 0)
        if history is not None:
            history.labels['dialogue_body'] = history.previous_glyph
        page = self.dialogue_page()
        details['page_end'] = page.end if page else len(details['text'])
        if history is not None and page is not None:
            history.previous_glyph = page.body.previous_glyph
            # 000aaa40: name -> body -> Continue -> optional score notice.
            if new_name:
                self._prepare_continue_text()
            if new_name and self.engine.notice:
                from .dialogue_notice import NOTICE_FONT, NOTICE_STYLE
                font = self.resources.dialogue_layout().font(NOTICE_FONT)
                history.update('dialogue_notice', font, self.engine.notice,
                               layout_text(font, self.engine.notice, 2**31, NOTICE_STYLE))

    def _engine_options(self):
        """This session's settings, as the engine reads them when it answers a service."""
        self.engine.nr_arena_enabled = self.nr_arena
        self.engine.grids_as_memory = self.grids_as_memory
        self.engine.shs11_seen_this_run = self.shs11_seen_this_run
        self.engine.nr_arena_skip = self.skip_arena
        self.engine.badge_sounds = self._badge_sounds()
        self.engine.picker_layouts = self._picker_layouts()
        from .content import free_setting
        self.engine.choose_articles = free_setting(self.resources, 'TRANSLATED_ARTICLE_PACKS', 'word_forms')
        self.engine.three_word_games = free_setting(self.resources, 'TRANSLATED_THREE_WORD_PACKS', 'three_word_games')
        self.engine.brew_menus = (getattr(self.resources, 'record', None) or {}).get('pack_id') in getattr(
            GAMES[game_id(self.resources)], 'TRANSLATED_BREW_MENU_PACKS', ())
        self.engine.skip_blank_options = (getattr(self.resources, 'record', None) or {}).get('pack_id') in getattr(
            GAMES[game_id(self.resources)], 'TRANSLATED_SKIP_BLANK_MENU_PACKS', ())
        self.engine.cutscenes_enabled = self.cutscenes
        self.engine.cast_couples_enabled = self.cast_couples
        self.engine.date_salvage_enabled = self.date_salvage
        self.engine.name_keys = self.name_keys()
        self.engine.object_portraits = self.object_portraits()
        self.engine.narration_portrait = bool(presentation_feature(self.resources, 'narration_portrait'))
        self._set_corrections()

    @_sound_batch
    def advance(self, *, max_steps: int = 1_000_000, max_events: int = 50_000,
                observe=None) -> EngineAction:
        # shshd-runtime: up to 50,000 host calls before an input (from 10,000): BREW's Fall '06 dresses its whole cast in its
        # setup, about 13,000 calls on the translated story's lists (Stage 6). A safety net for runaway scripts, not a pace.
        if self.pending is not None:
            return self.pending
        if max_steps < 1 or max_events < 1:
            raise ValueError('Execution budgets must be positive')
        self._remember_round_stars()                    # (before a script's exit clears the engine's numbers: I1)
        tree_calls = 0
        deadline = self.vm.steps_executed + max_steps
        for _ in range(max_events):
            remaining = deadline - self.vm.steps_executed
            if remaining <= 0:
                raise BudgetExceeded('Session instruction budget exceeded before the next input')
            self._arm_gates()
            request = self.vm.run(remaining)
            if request.kind == StopKind.GATE:
                # (C4) a bonus test the player failed, Bonus Scenes on Ask: its question waits for the answer
                self.pending = EngineAction('bonus_prompt', request, False, {})
                return self.pending
            if request.kind == StopKind.YIELD and request.yield_id == NESTED_SCRIPT_SERVICE:
                # shshd-runtime: (script) run it now and come back here when it ends, as BREW runs an event inside another
                # (translated Fall '06; Stage 6b). The caller's machine waits with its call pending.
                if len(request.args) != 1 or len(self.nest_stack) >= NESTED_SCRIPT_DEPTH:
                    raise VMError('Service 223 runs one script, and nests at most 16 deep')
                program = self.resources.program(request.args[0])
                self.nest_stack.append((self.scene, self.vm))
                deadline -= self.vm.steps_executed
                self.vm = KiwiVM(program, stack_capacity=len(self.vm._stack), linked=self.vm.linked)
                self.scene = request.args[0]
                continue
            if request.kind == StopKind.HALT and self.nest_stack:
                deadline -= self.vm.steps_executed                  # (the budget is counted on whichever machine runs)
                self.scene, self.vm = self.nest_stack.pop()
                deadline += self.vm.steps_executed
                self.vm.resume(0)
                continue
            if request.kind == StopKind.YIELD:
                queued_notice = self.engine.next_dialogue_notice
                self._engine_options()
                prelude = self._split_prelude()
                panel = (dict(vars(self.engine.panel)) if self.skip_promos or self.bonus_forced or prelude
                         or self.link_arrival else None)                                    # (a skipped line leaves it so)
                before = panel if panel is not None else dict(vars(self.engine.panel)) if self.engine.correction_table else None
                self.engine.faceplace_ads = self._faceplace_ads()
                self.engine.script_scene = self.scene              # (Story Corrections' switch fixes, by script)
                action = self.engine.dispatch(self.vm, resource_exists=self.resources.exists)
                if action.name == 'cutscene':
                    try:
                        self.engine.cutscene = Cutscene.opened(action.details['spec'], self.resources.read_asset(action.details['spec']))
                    except ValueError as error:
                        raise VMError(str(error)) from error
                if action.name in ('dt_add_node', 'dt_add_result', 'dt_save'):
                    tree_calls += 1
                    if tree_calls > MOST_TREE_CALLS:
                        raise VMError('The script adds to the story tree over and over, with no screen between')
                    # Real native behavior: every addNode/addResult call
                    # auto-saves its own tree_<serial>.sav immediately, not
                    # just at the next regular checkpoint.
                    self._save_dt_view()
                    if action.name == 'dt_add_node':
                        self._save_tree_state(self.engine.dt_view.current)
                if action.name == 'vibrate':
                    self._vibrations += 1
                if observe is not None:
                    observe(action)
                if action.completed:
                    if action.name in ('loading', 'set_scene_badge'):
                        prepare_labels(self, action)
                    continue
                if action.name == 'choice' and self.split is not None:
                    split = self._split_choice(action)
                    if split is True:
                        continue
                    if split is not None:
                        return split
                if action.name == 'choice':
                    _validate_choice(action.details)
                    self.remaining_ms = action.details['timeout_ms'] or None
                    # Real device confirmed (see dtview_faceplace.py module
                    # docstring): the DTView tree labels every result slot
                    # with the choice button text the player actually saw,
                    # not just the one taken. dt_add_node already set
                    # `current` to this decision's own node; the matching
                    # dt_add_result that resolves it is still ahead, so this
                    # is the only point where both the node and the button
                    # text/slot-index pairing are available together.
                    current = self.engine.dt_view.current
                    if current is not None and self.engine.dt_view.awaiting_result:
                        current.choice_labels = dict(zip(action.details['values'], action.details['options']))
                    self.engine.choice_ms = 0
                if action.name == 'character_picker':
                    self._place_picker()
                if action.name == 'dialogue' and self._corrected_away(action):
                    self._note_line(action)             # (read, so it never keeps an episode from 100%)
                    passed = self._pass_promo_line(before, action, count=False)
                    if passed is True:
                        continue
                    return passed
                if prelude and action.name == 'dialogue':
                    # (a split episode: the pack's lines before its story's menu, "two stories this week!", unseen; read,
                    # as a promo's passed line is, so a menu script the split keeps never holds it below 100%: Mother's
                    # Day's two, 2026-12-11)
                    passed = self._pass_promo_line(panel, action)
                    if passed is True:
                        continue
                    if passed:
                        return passed
                if panel is not None and action.name in ('choice', 'download_poll', 'presentation'):
                    passed = self._pass_survey(panel, action)      # (Skip Promos' Surveys & Link Questions)
                    if passed is True:
                        continue
                    if passed:
                        return passed
                if panel is not None:
                    verdict = self._promo_verdict(action)
                    if verdict == 'skip':
                        passed = self._pass_promo_line(panel, action)
                        if passed is True:
                            continue
                        if passed:
                            return passed           # the screen after a scene fade the line would have started
                    if isinstance(verdict, tuple):
                        self._cut_promo_line(action, verdict[1])
                    if self.bonus_forced and action.name == 'dialogue':
                        # (C4, decision 10) a bonus the setting opened: its "you were perfect" lines skipped or cut
                        start = self._verdict_start(action)
                        if start == -1:
                            passed = self._pass_promo_line(panel, action)
                            if passed is True:
                                continue
                            if passed:
                                return passed
                        elif start:
                            self._cut_verdict(action, start)
                self.pending = action
                self._note_line(action)
                self._note_history(action)
                if action.name == 'dialogue':
                    self._note_trophy(action)
                    self._prepare_dialogue(new_name=True, update_text=True)
                    # shshd-runtime: a speaker joined by a new partner (Session.dialogue_duet) changes size, so their
                    # portrait leaves and the pair comes in, as for a new speaker, instead of snapping.
                    previous, partner = self.engine.dialogue_animation, self._duet_partner()
                    held = self._duet_line[1] if self._duet_line is not None and self._duet_line[0] is previous else -1
                    self.engine.dialogue_animation = DialogueAnimation.start(
                        action.details, self.engine.character_art_variants, previous,
                        self.engine.dialogue_history,
                        retain_suppressed=self.engine.game_key == 'shs'
                        and getattr(self.resources.library, 'kind', 'apk') == 'apk',
                        length=self._typed_length(action.details),
                        expression_ms=IOS_EXPRESSION_MS if self._ios_dialogue() else EXPRESSION_MS,
                        restage=partner >= 0 and partner != held)
                    self._text_reveal(self.engine.dialogue_animation)
                    self._duet_line = (self.engine.dialogue_animation, partner)
                    if self.engine.notice and (self.engine.hd_version is not None
                                               or GAMES[self.engine.game_key].LETTER_NOTICE):
                        # HD's letters wait for the portrait (dialogue_notice.hd_letter_start_ms).
                        limit = (hd_letter_start_ms(self.engine.dialogue_animation)
                                 + hd_notice_lifetime(self.engine.notice))
                        if queued_notice and not self.engine.next_dialogue_notice:
                            # the letters belong to this speaker's portrait layer and stay on its side
                            portrait = self.engine.dialogue_animation.portrait
                            self.engine.notice_ms = limit
                            self.engine.notice_mode = portrait.mode if portrait is not None else 0
                        else:
                            self.engine.notice_ms = min(self.engine.notice_ms, limit)
                prepare_labels(self, action)
                # Native addUIElement covers the dialogue panel; removing the
                # temporary panel returns to the same speaker/expression.
                # Hidden dialogue does not tick. Only explicit teardown or a
                # new scene discards it.
                self._reveal_transition()
                return action
            if (request.kind == StopKind.HALT and self.engine.scheduled_scripts
                    and not self._split_leaves(self.engine.scheduled_scripts[-1][0])):
                scene, _flag = self.engine.scheduled_scripts[-1]
                program = self.resources.program(scene)
                self.engine.scheduled_scripts.pop()
                self.vm.load_next(program)
                # runScript09 clears the old scene UI before loadScript09.
                # The global hidden portrait position outlives that panel.
                self.engine.clear_dialogue()
                self.engine.clear_scene_expressions()
                self.scene, self.scene_loads = scene, self.scene_loads + 1
                self.engine.panel.location_follow = True   # GameModel::loadScript09NoGUI
                continue
            if request.kind == StopKind.BUDGET:
                raise BudgetExceeded('Session instruction budget exceeded before the next input')
            self.pending = EngineAction('finished' if request.kind == StopKind.HALT else 'vm_pause',
                                        request, False)
            if self.pending.name == 'finished':
                self.engine.clear_dialogue()
            self._reveal_transition()
            return self.pending
        raise BudgetExceeded('Session service budget exceeded before the next input')

    def _complete_choice(self, result: int):
        if self._queue_transition(result):
            return False
        self.engine.result_cells[0] = signed16(result)  # FUN_000add90
        self.vm.resume(result)
        self.pending, self.remaining_ms = None, None
        return True

    def _complete_text_input(self, value: str):
        self.engine.dynamic_strings[0] = self.engine.last_input = value
        if self._queue_transition(0x7ff5):
            return False
        self.vm.resume(0x7ff5)  # FUN_000d3f5c
        self.pending = None
        return True

    def _remember_chain(self):
        """shshd-runtime: the pending choice joins Choice Hints' chain of picks (hint_chain), where the episode wants it."""
        from .choice_hints import CHAIN_LENGTH, chain_mark, retry_loops_wanted
        if self._loops_wanted is None:
            self._loops_wanted = retry_loops_wanted(self)
        if not self._loops_wanted:
            return
        chain, mark = self.recent_chain(), chain_mark(self)
        if mark in chain:
            # Back at a pick of this chain (a wrong set started over): the attempt before ends here, so only the path to this
            # pick is kept. A later attempt's search must not take the old attempt's later picks for a way back.
            chain = chain[:chain.index(mark)]
        self.hint_chain = (*chain, mark)[-CHAIN_LENGTH:]
        self._hint_panels = 0

    def recent_chain(self):
        """shshd-runtime: hint_chain while the pending choice still belongs to it (at most CHAIN_PANELS panels since)."""
        from .choice_hints import CHAIN_PANELS
        return tuple(self.hint_chain) if self._hint_panels <= CHAIN_PANELS else ()

    @_sound_batch
    def answer(self, value=None) -> EngineAction:
        action = self.pending
        if action is None:
            raise VMError('There is no pending input')
        if self.episode_exited:
            raise VMError('The episode has ended; there is no pending input')
        self.answered += 1
        if self.transitioning:
            return action
        if action.name in ('dialogue', 'message_panel', 'presentation', 'cutscene', 'survey_confirmation') \
                and action is not self._hint_counted:
            self._hint_counted, self._hint_panels = action, self._hint_panels + 1    # (one a line, however many taps)
        if action.name == 'choice':
            options = action.details
            if (type(value) is not int or not 0 <= value < len(options['values'])
                    or not options['enabled'][value]):
                raise ValueError('Choose an enabled option by its zero-based index')
            if not self.choice_ready:
                return action
            if self.choice_click:
                self.engine.request_sound(GAMES[self.engine.game_key].CLICK_SOUND)
            self._remember_chain()
            if self.read_lines is not None and self.noting_lines and value < len(options.get('options') or ()):
                self.read_lines.add(self.option_key(action, value))      # (picked before: the record keeps it)
            if self.noting_lines and value < len(options.get('options') or ()):
                # G1: the answer picked, on the History page, after the choice's own line where it has one
                prompt = str(options.get('text') or '').replace('`', '').strip()
                if prompt and (not self.history or self.history[-1][2] != prompt):
                    self.history.append(['line', '', prompt])
                # (and the choice's point in the story, as undo.point gives it: Rewind finds the Undo save taken there)
                self.history.append(['answer', '', str(options['options'][value]).replace('`', '').strip(),
                                     [self.scene, 'choice', self.vm.pc, self.vm.steps_executed]])
                del self.history[:-HISTORY_SIZE]
            self._complete_choice(options['values'][value])
        elif action.name == 'character_picker':
            picker = self.engine.character_picker
            swap_sound, confirm_sound = GAMES[self.engine.game_key].PICKER_SOUNDS
            if value is not None:
                if picker.select(value):
                    self.engine.request_sound(swap_sound)
                return action
            self.engine.request_sound(confirm_sound)
            if not self._complete_choice(picker.selected):  # FUN_000d1b48: original index, not ID.
                return action
            self.engine.character_picker = None
        elif action.name == 'word_game':
            game = self.engine.word_game
            previous_options = game.options[:]
            if game.pick(value, self.engine.random48):
                labels = story_labels(self)
                if labels is not None:
                    labels.word_round(previous_options)
                right, wrong = self._word_game_sounds()
                if game.last_delta:
                    self.engine.request_sound(right if game.last_delta > 0 else wrong)
            return action
        elif action.name == 'word_grid':
            if value is not None:
                raise ValueError('Grid input uses pointer phases and cell indices')
            return self.grid_pointer('down', None)
        elif action.name == 'football':
            game = self.engine.football
            before = game.sound_serial
            game.tap(value, self.engine.random)
            self._game_sound(game, before)
            return action
        elif action.name == 'x360_slot':
            if value is not None:
                raise ValueError('The slot machine takes a press')
            self.engine.x360_slot.press()
            self._slot_sounds()
            return action
        elif action.name == 'brew_catch':
            if value is not None:
                raise ValueError('The catch game takes a press')
            self.engine.brew_catch.press()
            return action
        elif action.name == 'claire_round':
            if value is not None:
                raise ValueError("A round's answer is a press (its moves are Session.claire_*)")
            return self.claire_continue() if self.engine.claire_round.over else action
        elif action.name == 'x360_leash':
            if value is not None:
                raise ValueError('The leash game takes a press')
            self.engine.x360_leash.press()
            return action
        elif action.name == 'cutscene':
            if value is not None:
                raise ValueError('A cutscene takes a press')
            return self._press_cutscene(action)
        elif action.name == 'x360_puzzle':
            if value is not None:
                raise ValueError('The jewel puzzle takes a press')
            self.engine.x360_puzzle.press()
            return action
        elif action.name == 'x360_diss':
            if value is not None:
                raise ValueError('Diss Practice takes a press')
            self.engine.x360_diss.press()
            return action
        elif action.name == 'x360_battle':
            if value is not None:
                raise ValueError('The Diss Battle takes a press')
            self.engine.x360_battle.press()
            return action
        elif action.name == 'shs11_memory':
            if value is not None and (type(value) is not int or not 0 <= value < 9):
                raise ValueError('Memory takes a press, or a cell')
            self.engine.shs11_memory.press(value)
            self._shs11_sounds(self.engine.shs11_memory)
            return action
        elif action.name == 'shs11_reflex':
            if value is not None and (type(value) is not int or not 0 <= value < 9):
                raise ValueError('Reflex takes a press, or a cell')
            self.engine.shs11_reflex.press(value)
            self._shs11_sounds(self.engine.shs11_reflex)
            return action
        elif action.name == 'text_input':
            validate_name(value, **self.name_input_metrics())
            if not self._complete_text_input(value):
                return action
        elif action.name in ('message_panel', 'survey_confirmation'):
            if value is not None:
                raise ValueError('This screen expects an acknowledgement')
            if not self.engine.message_panel.ready:
                return action  # 000abb3c ignores early input; it is not queued.
            if action.name == 'survey_confirmation':
                self._complete_survey(action)
            else:
                if not self._complete_panel():
                    return action
                self.engine.message_panel = None
        elif action.name == 'presentation':
            if value is not None:
                raise ValueError('This screen expects an acknowledgement')
            if not self.engine.title_screen.acknowledge():
                return action
            if not self._complete_panel():
                return action
            self.engine.title_screen = None
        elif action.name == 'download_poll':
            return action                            # the bar takes no input; the download's end completes it
        elif action.name in ('dialogue', 'vm_pause'):
            if value is not None:
                raise ValueError('This screen expects an acknowledgement')
            letters = action.name == 'dialogue' and (self.engine.hd_version is not None
                                                     or GAMES[self.engine.game_key].LETTER_NOTICE)
            if action.name == 'dialogue' and not letters:
                # 000a9868 hides the notice even when this tap only requests
                # the unfinished text reveal, or turns a page in the same call.
                self.engine.notice, self.engine.notice_ms = '', 0
            if action.name == 'dialogue':
                # Real device confirmed: a Faceplace toast has no timer of its
                # own and instead persists until the player advances dialogue
                # (or opens the menu/side panels -- see Desktop), so any
                # dialogue-advance tap dismisses it here, same as the notice.
                self.engine.faceplace_toast = None
            if action.name == 'dialogue' and not self.engine.dialogue_animation.complete:
                self.engine.dialogue_animation.finish()
                return action
            if action.name == 'dialogue' and action.details['page_end'] < len(action.details['text']):
                action.details['page_start'] = action.details['page_end']
                self._prepare_dialogue(update_text=True)
                self.engine.dialogue_animation.next_page(self._typed_length(action.details))
                self._text_reveal(self.engine.dialogue_animation)
                return action
            if action.name == 'vm_pause':
                self.vm.continue_after_pause()
            else:
                if not self._complete_panel():
                    return action
            self.pending = None
        elif action.name == 'arena_menu':
            # New Rules' menu over the arena (its 9): the chosen option's index goes back to the library.
            if type(value) is not int or not 0 <= value < len(action.details['options']):
                raise ValueError('Choose an option by its zero-based index')
            self.vm.resume(value)
            self.pending = None
        elif action.name == 'arena_info':
            # New Rules' info box (its 10): OK closes it. The player holds OK until nr_arena.info_ready, as New Rules
            # does; a script's or Skip Ahead's answer goes through at once.
            if self.engine.nr_arena is not None:
                self.engine.nr_arena.info_ms = -1
            self.vm.resume(0)
            self.pending = None
        elif action.name == 'bonus_prompt':
            # (C4) Show the bonus scene anyway? A true answer passes the test (the bonus then earns no trophy).
            if value:
                self.bonus_forced = True
            self.vm.answer_gate(bool(value))
            self.pending = None
        elif action.name == 'arena_skip':
            # Before an arena game (213): -1 plays it; another value is the result its story reads instead.
            if type(value) is not int or not -1 <= value <= 0x7FFF:
                raise ValueError('Skip an arena game with its result, or -1 to play it')
            self.vm.resume(value)
            self.pending = None
        else:
            raise VMError(f'Cannot answer {action.name}; its native contract is not implemented')
        return self.advance()

    def arena_press(self, key_code: int) -> None:
        """A key press on New Rules' minigame arena (a Nokia key code, nr_arena.KEY_BITS), for its library to read."""
        arena = self.engine.nr_arena
        if arena is not None and not arena.entering and not arena.leaving:   # none while it comes or goes
            arena.press(key_code)

    def _complete_survey(self, action):
        from .shs.survey import RESPONSE_STEPS, SURVEY_TEXT, script_response
        response = script_response(self.vm, self.engine.read_text)
        if response is None or response.pc != action.details['response_pc']:
            raise VMError('Survey response continuation changed while awaiting acknowledgement')
        self.vm.resume(0)  # Local status: not uploaded; leave aggregate memory alone.
        request = self.vm.run(RESPONSE_STEPS)
        if request != response:
            raise VMError('Survey response did not match its verified continuation')
        # The player has already acknowledged the replacement for this exact
        # connection-error notice. Execute its real frame and callback once,
        # preserving speaker/panel state and the queued transition's effects.
        self.pending = self.engine.dispatch(self.vm, resource_exists=self.resources.exists,
                                            dialogue_override=SURVEY_TEXT)
        self._prepare_dialogue(new_name=True)
        self._complete_panel()
        self.engine.message_panel = None

    def _word_game_sounds(self):
        """Service 71's right/wrong answer sounds: the game profile's WORD_GAME_SOUNDS, or a translated pack's own
        (shshd-runtime: TRANSLATED_WORD_GAME_SOUNDS, pack -> (right, wrong) episode resources) when the episode
        carries both."""
        profile = GAMES[self.engine.game_key]
        record = getattr(self.resources, 'record', None) or {}
        sounds = getattr(profile, 'TRANSLATED_WORD_GAME_SOUNDS', {}).get(record.get('pack_id'))
        exists = getattr(self.resources, 'exists', None)
        if sounds is not None and exists is not None and all(exists(sound) for sound in sounds):
            return sounds
        return profile.WORD_GAME_SOUNDS

    def _picker_layouts(self):
        """shshd-runtime: a translated pack's own portrait picker layouts (the game profile's TRANSLATED_PICKER_LAYOUTS, by portrait
        count), which service 78 starts its picker in; every other episode keeps the native slots."""
        record = getattr(self.resources, 'record', None) or {}
        layouts = getattr(GAMES[game_id(self.resources)], 'TRANSLATED_PICKER_LAYOUTS', {}).get(record.get('pack_id'))
        if layouts is None:
            from .content import declared
            if declared(self.resources, 'big_pickers'):
                # An episode made in the Creator may offer up to ten photos (presentation `big_pickers`; owner, 2026-11-09).
                return getattr(GAMES[game_id(self.resources)], 'CREATOR_PICKER_LAYOUTS', None)
        return layouts

    def _place_picker(self):
        """A new portrait picker in its pack's own layout (_picker_layouts), if service 78 didn't already start it there."""
        picker = self.engine.character_picker
        positions = (self._picker_layouts() or {}).get(len(picker.characters))
        if positions is not None and picker.positions != [tuple(p) for p in positions]:
            self.engine.character_picker = CharacterPicker.start(picker.characters, positions)

    def _complete_panel(self):
        # 000ab8b8 / 0007efe8, shared by title, message and dialogue panels; a queued transition holds the callback
        # (_queue_transition). 000a6448 returns zero without writing result cells.
        if self._queue_transition(0):
            return False
        self.vm.resume(0)
        self.pending = None
        return True

    _promo_probe = None        # a lead-in's look ahead (_promo_next_goes): the first line's verdict, once decided

    def _arm_gates(self):
        """C4: the running script's bonus tests (score_lines.gates_for) on its machine, once a script is loaded. A new
        script ends a bonus the setting opened (its next chapter can earn its own trophy)."""
        key = (id(self.vm), self.scene, self.bonus_scenes)
        if key == self._gates_key:
            return
        if self._gates_key is not None and self._gates_key[1] != self.scene:
            self.bonus_forced = False
        self._gates_key = key
        if self.bonus_scenes == 'off' and not self.vm.gates:
            return
        from .score_lines import gates_for
        name = table_name(getattr(self.resources, 'record', None) or {})
        gates = gates_for(name, self.scene, self.trophy_tables, self.vm.program)
        self.vm.gates = gates
        self.vm.gate_decide = self._decide_gate if gates else None

    def _decide_gate(self, pc):
        """C4: a bonus test the player failed: Always passes it (no trophy for what it opens), Ask asks (a preview copy
        never does), Off leaves it. A hint for a missed bonus (score_lines.gates_for) is left out once one is opened."""
        if (self.vm.gates or {}).get(pc, True) is None:
            return False if self.bonus_forced else None
        if self.bonus_scenes == 'always':
            self.bonus_forced = True
            return True
        if self.bonus_scenes == 'ask' and not self.ephemeral:
            return 'ask'
        return None

    def _verdict_start(self, action):
        from .score_lines import verdict_start
        from .promo_lines import forms
        name = table_name(getattr(self.resources, 'record', None) or {})
        for text, before in forms(action.details):
            start = verdict_start(name, text, self.trophy_tables)
            if start is not None:
                return start if start == -1 else max(0, start - before)     # (from the raw text's start)
        return None

    def _cut_verdict(self, action, start):
        """C4: a verdict line shown from character `start` (its bonus part); one in parentheses keeps its opening one."""
        raw = action.details.get('raw_text', '')
        text = action.details.get('text', '')
        if not raw:
            return
        kept = raw[start:]
        if raw.startswith('(') and not kept.startswith('('):
            kept = '(' + kept
        if raw in text:
            shown = text.replace(raw, kept, 1)
        else:
            # (5.16) names put in, or Story Corrections' fixes ("... That you were perfect!" shown as "... that"): the
            # kept part found in the line as shown, with the line's opening parenthesis or backquote
            j = self._shown_tail(text, raw[start:])
            if j is None:
                return
            lead = text[:1] if text[:1] in '(`' and (text[:1] == '(' or action.details.get('mode') == -3) else ''
            shown = (lead if not text[j:].startswith(lead) else '') + text[j:]
        action.details['text'] = self.engine.panel.text = shown
        action.details['raw_text'] = kept

    def _shown_tail(self, text, tail):
        """Where `tail`, the end of a line's script text, starts in the line as shown (names put in, Story Corrections'
        casing; a fix that rewords it isn't found): its index, or None."""
        lower = text.lower()
        for part in dict.fromkeys((tail.strip(), self.engine.substitute(tail, corrected=False).strip())):
            j = lower.rfind(part.lower()) if part else -1
            if j >= 0 and text[j + len(part):].strip() in ('', ')', '`'):
                return j
        return None

    def line_key(self, action):
        """F4: a line's key in the read-lines record: its script, then the pc of the call that shows it and a checksum of
        its text as written (before names are put in), as one number. The pc alone isn't enough: a translated story shows
        many lines from one call (its say routine), so its lines shared a key (New Rules' 4th of July, 2026-11-29)."""
        from zlib import crc32
        details = action.details or {}
        text = details.get('raw_text', details.get('text', '')) or ''
        return f'{self.scene}:{(max(0, action.request.pc) << 32) | crc32(str(text).encode("utf-8"))}'

    def option_key(self, action, index):
        """An answer's key in the read-lines record (picked-before marks, owner 2026-11-29): its choice's script and pc,
        and a checksum of the answer's text (a translated quiz shuffles them, so not its place), salted apart from the
        lines'. Kept in the same record, it is backed up, synced and cleared with them. The text is the story's own
        (`native_options`, engine.native_text), so an answer keys alike in any language the story is shown in and
        matches its count (unread); a choice saved before it had them keys by what's shown."""
        from zlib import crc32
        options = action.details.get('options') or ()
        native = action.details.get('native_options')
        shown = native if isinstance(native, list) and len(native) == len(options) else options
        text = str(shown[index]).replace('`', '').strip()
        return f'{self.scene}:{(max(0, action.request.pc) << 32) | crc32(PICKED_SALT + text.encode("utf-8"))}'

    def picked_marks(self):
        """The pending choice's answers picked before (in any playthrough, this one too): {index: 'picked'}."""
        action = self.pending
        if self.read_lines is None or action is None or action.name != 'choice' or action.request is None:
            return {}
        return {index: 'picked' for index in range(len(action.details.get('options') or ()))
                if self.option_key(action, index) in self.read_lines}

    def _note_history(self, action):
        """G1: a line shown goes on the History page (not twice in a row). Lines a skip passes go on it too (owner,
        2026-11-30: the page tells the whole story so far), though they aren't read (`_note_line`)."""
        if action is None or action.name != 'dialogue':
            return
        details = action.details or {}
        text = str(details.get('text') or '').replace('`', '').strip()
        if not text:
            return
        narrated = details.get('narration') or details.get('presentation_mode') == 4
        entry = ['line', '' if narrated else str(details.get('speaker') or '').replace('`', '').strip(), text]
        if not self.history or self.history[-1] != entry:
            self.history.append(entry)
            del self.history[:-HISTORY_SIZE]

    def _note_line(self, action):
        """F4 (owner, 2026-11-29): a line of text shown to the player is read (Skip Ahead's Read Lines Only). Not while a
        skip passes it (noting_lines), nor in a copy that isn't the player's (`read_lines` None)."""
        if self.read_lines is not None and self.noting_lines and action is not None and action.name in LINE_KINDS:
            key = self.line_key(action)
            # G2: whether it was read before this showing (Extras' Show Read Lines draws it softer); kept with the line
            action.details['read_before'] = action.details.get('read_before') or key in self.read_lines
            self.read_lines.add(key)

    def _note_trophy(self, action):
        """shshd-runtime (C4): a trophy line shown marks its chapter earned (score_lines.trophy_chapter)."""
        if self.bonus_forced:
            return
        from .score_lines import WHOLE, _tables, note_all_line, trophy_chapter
        name = table_name(getattr(self.resources, 'record', None) or {})
        from .promo_lines import digest, forms
        all_lines = getattr(_tables(self.trophy_tables), 'ALL_LINES', {}).get(name)
        if all_lines:
            # (3.52: one form per shown line counted, the one in the list)
            listed = {line for line, _ in all_lines}
            text = next((text for text, _ in forms(action.details) if digest(text) in listed), None)
            if text is not None and note_all_line(self.engine, name, text, self.trophy_tables):
                self.trophies.add(WHOLE)
            return
        key = next((key for text, _ in forms(action.details)
                    for key in (trophy_chapter(name, self.scene, text, self.trophy_tables),) if key is not None), None)
        if key is not None:
            # (a split episode plays one chapter of its pack: a trophy line there is its own whole trophy)
            self.trophies.add(WHOLE if self.split is not None else key)

    def _promo_lines(self):
        """shshd-runtime (Skip Promos): the line filter for this episode and the kinds the player skips (None: none)."""
        from .promo_lines import PromoFilter, chosen
        kinds = chosen(self.skip_promos)
        episode = table_name(getattr(self.resources, 'record', None) or {})
        promo = self._promo_filter
        if promo is None or (promo.key, promo.episode) != (kinds, episode):
            promo = PromoFilter(kinds, episode, self.promo_tables)
            promo.key = kinds
            self._promo_filter = promo
        return promo if promo else None

    @property
    def story_corrections(self):
        """Story Corrections (ROADMAP 3.61): whether the episode's fixes show; set live, it applies from the next line."""
        return self._story_corrections

    @story_corrections.setter
    def story_corrections(self, value):
        self._story_corrections = bool(value)
        self.engine.corrections_on = self._story_corrections

    def _set_corrections(self):
        """The episode's Story Corrections (story_corrections.table: by its game and original file name) to the engine, with
        the ones the episode carries itself (resource 11, an episode made in the Creator; owner, 2026-12-17)."""
        from .story_corrections import switches, table
        record = getattr(self.resources, 'record', None) or {}
        key = (game_id(self.resources), table_name(record)) if record else None
        own = getattr(self.resources, 'corrections', None) or {}
        self.engine.correction_table = {**table(*key), **own} if key and own else table(*key) if key else dict(own)
        self.engine.player_calls, self.engine.player_lines = switches(*key) if key else ({}, {})
        self.engine.corrections_on = self._story_corrections

    def _corrected_away(self, action):
        """Whether Story Corrections takes the dialogue line just dispatched out altogether: its fix leaves nothing of it
        (Claire Hart's store sign-offs that were a line of their own; audit OG-7). It is passed, unseen."""
        text = action.details.get('raw_text')
        if not text or not self.engine.corrections_on or not self.engine.correction_table \
                or self.engine.translation() is not None:
            return False
        from .story_corrections import correct
        return not correct(self.engine.correction_table, text)

    def _promo_verdict(self, action):
        """'skip', ('swap', characters kept) or None for the action just dispatched (a promo line only skips while it's a
        dialogue line; anything else in between ends a run of skipped lines, so a connector after it stays)."""
        if self.link_arrival and action.name == 'dialogue':
            from .promo_lines import forms, handoff
            episode = table_name(getattr(self.resources, 'record', None) or {})
            if any(handoff(episode, text) for text, _ in forms(action.details)):
                return 'skip'                       # (the hand-off's opening lines, arriving from the other half)
            self.link_arrival = False               # (the story's own first line: arrived)
        promo = self._promo_lines()
        if promo is None:
            return None
        verdict = None
        if action.name == 'dialogue':
            from .promo_lines import forms
            for text, before in forms(action.details):     # (a thought's script string has its parentheses)
                verdict = promo.decide(text)
                if verdict is not None:
                    if isinstance(verdict, tuple) and isinstance(verdict[1], int):
                        verdict = (verdict[0], max(0, verdict[1] - before))
                    break
        if verdict == 'leadin':
            verdict = 'skip' if self._promo_next_goes() else None
        if self._promo_probe is not None and not self._promo_probe and action.name == 'dialogue':
            self._promo_probe.append(verdict)
        if verdict != 'skip':
            promo.last_skipped = False
        return verdict

    def _promo_next_goes(self):
        """A lead-in goes when the line after it goes: a copy of the session (writing nothing) plays one line on."""
        memo = {id(self.resources): self.resources, id(self.vm.program): self.vm.program}
        for _scene, vm in self.nest_stack:
            memo[id(vm.program)] = vm.program
        if self._promo_filter is not None:
            memo[id(self._promo_filter.tables)] = self._promo_filter.tables
        probe = deepcopy(self, memo)
        probe.ephemeral, probe.durable = True, False
        probe._promo_probe = []
        probe._promo_filter.last_skipped = True         # as if this lead-in went (a connector after it goes too)
        try:
            if not probe._pass_promo_line(None):
                return False
            probe.advance()
        except (VMError, ValueError, OSError, BudgetExceeded):
            return False                                # (the story fails ahead: play shows the lead-in)
        return probe._promo_probe[:1] == ['skip']

    def _split_prelude(self):
        """Whether a split episode's story menu is still ahead (its lines before it are passed unseen)."""
        return self.split is not None and self._split_given < len(self.split['answers'])

    def _split_given_at(self, state):
        """How many of its pack's menus a saved game is past: all of them, unless the story hasn't said a line yet and
        waits, in a menu's own script, ahead of it (Holiday Special and Paige's Nightmare After Christmas show title cards
        first: saved there, they ended at the menu that starts them. 2026-12-27)."""
        if self.split is None:
            return 0
        answers, waiting = self.split['answers'], self.vm.pending
        if waiting is not None and not state.get('history'):
            for index, (scene, pc, _) in enumerate(answers):
                if scene == state['scene'] and waiting.pc < pc:
                    return index
        return len(answers)

    def _split_choice(self, action):
        """A split episode (episode_split.py) at one of its pack's menus: a story menu answered for the player (True: run
        on; or the screen after a scene fade the answer started), or the story's end where the pack offers what's next
        (the episode's exit, returned). None for any other choice."""
        at = [self.scene, action.request.pc]
        for scene, pc, value in self.split['answers'] if self._split_prelude() else ():
            # once the story is picked a menu it was picked at is its end (Holiday Special's comes back after the story)
            if [scene, pc] == at and value in action.details.get('values', ()):
                self._split_given += 1
                self.pending = action
                if self._complete_choice(value):
                    return True
                return self._finish_transition()
        if at in self.split['ends']:
            return self._split_end(action.request)
        return None

    def _split_leaves(self, scene):
        """Whether loading script `scene` takes a split episode out of its story (the pack's next one, in a row): it ends
        there instead (a HALT with the load left undone, as an episode's last script ends)."""
        return self.split is not None and 'scripts' in self.split and scene not in self.split['scripts']

    def _split_end(self, request):
        """The split story's end: the scene closed as an episode's own exit closes it (service 7), at the pack's menu."""
        self.engine.close_episode()
        self.pending = EngineAction('episode_exit', request, False)
        self._reveal_transition()
        return self.pending

    def _pass_promo_line(self, panel, action=None, *, count=True):
        """Answer the promo line just dispatched (`action`), unseen: the panel as it was before it (`panel`), the script
        resumed (True). A line whose answer starts a scene fade (it closes the scene) starts it, its fade-out cut short:
        the screen goes black at once and the next scene fades in as ever (that screen is returned). A lead-in's look
        ahead (no `action`) shows such a line (False)."""
        engine = self.engine
        if panel is not None:
            vars(engine.panel).update(panel)
        if count and action is not None:
            self._note_line(action)         # (passed as if tapped through: read, so it never keeps an episode from 100%)
        if engine.scene_transition is not None and engine.scene_value:
            if action is None:
                if self._promo_filter is not None:
                    self._promo_filter.last_skipped = False
                return False
            self.pending = action
            self._queue_transition(0)
            if count:
                self.promo_skipped += 1
                if self._promo_filter is not None:
                    self._promo_filter.last_skipped = True
            return self._finish_transition()
        self.vm.resume(0)
        if count:
            self.promo_skipped += 1
            if self._promo_filter is not None:
                self._promo_filter.last_skipped = True
        return True

    def _faceplace_ads(self):
        """Skip Promos' Faceplace Ads (ROADMAP 3.67): the wall ads' digests for the engine to drop, or None while it's off."""
        if 'faceplace' not in (self.skip_promos or ()):
            return None
        from .survey_lines_data import FACEPLACE_ADS
        return FACEPLACE_ADS

    def _pass_survey(self, panel, action):
        """Surveys & Link Questions (ROADMAP 3.51): a listed choice just dispatched (`action`) answered for the player,
        unseen, a listed store picture passed, or the poll download's wait passed (the script gets 0, as when it fails). True once the script goes on, the
        screen after a scene fade the answer starts, or None: not one of the kind's, or the kind isn't checked."""
        promo = self._promo_lines()
        index = None
        if self.link_arrival and action.name == 'choice':
            from .promo_lines import arrival_answer
            index = arrival_answer(table_name(getattr(self.resources, 'record', None) or {}), action.details)
        if index is not None:
            return self._answer_unseen(panel, action, index, promo)
        if promo is None or 'surveys' not in promo.kinds:
            return None
        if action.name == 'download_poll':
            self.vm.resume(0)
            return True
        if action.name == 'presentation':
            if not promo.passes_picture(action.details):
                return None
            vars(self.engine.panel).update(panel)
            self.engine.title_screen = None
            self.promo_skipped += 1
            promo.last_skipped = True
            if self._queue_transition(0):
                self.pending = action
                return self._finish_transition()
            self.vm.resume(0)
            return True
        index = promo.answer(action.details)
        if index is None:
            return None
        return self._answer_unseen(panel, action, index, promo)

    def _answer_unseen(self, panel, action, index, promo):
        """The choice just dispatched (`action`) answered with option `index` for the player, unseen (_pass_survey)."""
        vars(self.engine.panel).update(panel)
        if self.read_lines is not None and self.noting_lines:
            self.read_lines.add(self.option_key(action, index))
        value = action.details['values'][index]
        self.remaining_ms = None
        self.promo_skipped += 1
        if promo is not None:
            promo.last_skipped = True
        if self._queue_transition(value):
            self.pending = action
            return self._finish_transition()
        self.engine.result_cells[0] = signed16(value)
        self.vm.resume(value)
        return True

    def _cut_promo_line(self, action, keep):
        """A swap: the line shown up to `keep` characters of its script text, or (`keep` a text) as that text instead,
        where its shown text has its script text."""
        raw = action.details.get('raw_text', '')
        text = action.details.get('text', '')
        shown = keep if isinstance(keep, str) else raw[:keep].rstrip()
        if self.read_lines is not None and self.noting_lines:
            # (the whole line read too, as a skipped one is, or the setting would keep its episode from 100%)
            self.read_lines.add(self.line_key(action))
        if raw and raw in text:
            action.details['text'] = self.engine.panel.text = text.replace(raw, shown, 1)
            action.details['raw_text'] = shown
        elif raw and shown and isinstance(keep, int):
            # (5.16) names put in, or Story Corrections' casing: the kept start found in the line as shown
            off = 1 if text[:1] in '(`' and not raw.startswith(text[:1]) else 0
            for part in dict.fromkeys((shown, self.engine.substitute(shown, corrected=False))):
                if text[off:].lower().startswith(part.lower()):
                    cut = text[:off + len(part)] + (text[-1] if off and text[-1] in ')`' else '')
                    action.details['text'] = self.engine.panel.text = cut
                    action.details['raw_text'] = shown
                    break

    def _queue_transition(self, result):
        transition = self.engine.scene_transition
        if transition is None or not self.engine.scene_value:
            return False
        selector = self.engine.scene_value
        if selector == 20 and not hasattr(transition, 'random_state'):
            # Android SHS draws lrand48; the iOS games' FadeTransition draws its own libc rand() stream.
            selector = 1 + (self.engine.random48.next() & 1)
        transition.start(selector, result)
        self.engine.scene_value = 0
        return True

    def _finish_transition(self, *, advance=True):
        """0000ee5c/00012516: wake the old UI, return once, then run KiWi."""
        transition = self.engine.scene_transition
        kind = self.pending.name
        if kind in ('choice', 'character_picker', 'word_game'):
            self.engine.result_cells[0] = signed16(transition.result)
        self.vm.resume(transition.result)
        self.pending, self.remaining_ms = None, None
        if kind == 'presentation':
            self.engine.title_screen = None
        elif kind == 'message_panel':
            self.engine.message_panel = None
        elif kind in ('character_picker', 'word_game', 'cutscene'):
            setattr(self.engine, kind, None)
        # A VM pause or debugger stop can occur before the next UI is ready.
        # Retain native phase 1 so a later tick/advance cannot return twice.
        transition.wake()
        return self.advance() if advance else None

    def _reveal_transition(self):
        transition = self.engine.scene_transition
        if transition is None or transition.phase != 1:
            return
        action = self.pending
        if action.name == 'vm_pause':
            return
        if action.name in ('presentation', 'episode_exit', 'finished', 'unhandled_yield'):
            # GameModel::tick skips fade-in for UI type 16. An explicit
            # unsupported-service stop must also remain visible to the host.
            transition.clear()
        else:
            transition.reveal()
            if action.name == 'dialogue' and isinstance(transition, FadeTransition):
                # GameModel::tick stops the new UI's animations before the fade-in (SHS HD 000158ba, CoD's the same).
                self.engine.dialogue_animation.stop_layers()

    @_sound_batch
    def expire_choice(self) -> EngineAction:
        """Let the pending timed choice run out now, as its clock would (Disable Choice Timer's extra row): the same
        timeout callback, with one millisecond of the other clocks."""
        if not self.pending or self.pending.name != 'choice' or self.remaining_ms is None:
            raise ValueError('There is no timed choice to let run out')
        held, self.choice_timer = self.choice_timer, True
        try:
            self.remaining_ms = 0
            return self.tick(1)
        finally:
            self.choice_timer = held

    def _game_sound(self, game, before):
        if game.sound_serial != before:
            self.engine.request_sound(*game.sound_ids)

    def _shs11_sounds(self, game):
        if game.sounds:
            if self.shs11_hd_sounds or getattr(game, 'grid', False):
                sounds = [asset for sound in game.sounds for asset in GRID_SOUNDS.get(sound, (sound,))]
            else:
                sounds = [sound for sound in game.sounds if sound != SOUND_RIGHT_PICK]
            if sounds:
                self.engine.request_sound(*sounds)
            game.sounds.clear()
        if self.shs11_seen_this_run is not None and not game.tutorial:
            self.shs11_seen_this_run.add(game.KIND)

    def _slot_sounds(self):
        game = self.engine.x360_slot
        if game.sounds:
            self.engine.request_sound(*game.sounds)
            game.sounds.clear()

    @_sound_batch
    def grid_pointer(self, phase, index=None):
        """Feed a down/move/up/cancel event to the pending original grid."""
        if not self.pending or self.pending.name != 'word_grid':
            raise VMError('There is no pending grid game')
        game = self.engine.word_grid
        before = game.sound_serial
        game.pointer(phase, index, self.engine.random)
        self._game_sound(game, before)
        return self.pending

    @_sound_batch
    def _press_cutscene(self, action):
        self.engine.cutscene.press()
        if not self.engine.cutscene.finished:
            return action
        if self._queue_transition(0):           # service 16 before it: it stays up under the closing blinds
            return action
        return self._complete_minigame(result=0)

    def _cutscene_goes_on(self, game):
        """Whether the cutscene goes on by itself at its hold (its spec's `go_on`; read again after a load)."""
        if game.goes_on is None:
            game.goes_on = read_cutscene_spec(self.resources.read_asset(game.spec)).get('go_on') is True
        return game.goes_on

    def tick(self, elapsed_ms: int, *, pause_minigame: bool = False) -> EngineAction:
        """Advance active time only; time spent outside the app is excluded."""
        if type(elapsed_ms) is not int or elapsed_ms < 0:
            raise ValueError('Elapsed time must be nonnegative milliseconds')
        if self.episode_exited:
            return self.pending
        hold = pause_minigame and self.pending and self.pending.name in MINIGAMES
        if hold and not self.transitioning:
            return self.pending
        if self.pending and self.pending.name == 'choice':
            self.engine.choice_ms = min(250, self.engine.choice_ms + elapsed_ms)
        if self.transitioning:
            transition = self.engine.scene_transition
            if transition.phase == 1:
                if self.pending and self.pending.name == 'vm_pause':
                    self.vm.continue_after_pause()
                    self.pending = None
                return self.advance()
            if isinstance(transition, FadeTransition) and transition.phase == 4:
                # UIKit/Core Animation continues while tickFade suppresses
                # the game's UI tick (CoD 00037e64 only delays expression).
                self.engine.background_pan.tick(elapsed_ms)
                if self.engine.scene_badge:
                    self.engine.scene_badge.tick(elapsed_ms)
                if self.pending and self.pending.name == 'dialogue':
                    self.engine.dialogue_animation.tick(elapsed_ms, ui=False)
            if not transition.tick(elapsed_ms):
                return self.pending
            if transition.phase == 4:
                return self._finish_transition()
            transition.clear()
        if hold:
            return self.pending
        self.engine.background_pan.tick(elapsed_ms)
        if self.engine.scene_badge:
            self.engine.scene_badge.tick(elapsed_ms)
        self.engine.notice_ms = max(0, self.engine.notice_ms - elapsed_ms)
        if not self.engine.notice_ms:
            self.engine.notice = ''
        if self.engine.faceplace_toast:
            self.engine.faceplace_toast.tick(elapsed_ms)
        if self.engine.loading:
            if self.engine.loading.tick(elapsed_ms):
                if self.engine.loading.blocking:
                    self.vm.resume(0)  # No choice-result cell is written.
                self.engine.loading = None
                self.pending = None
                return self.advance()
            return self.pending
        if self.pending and self.pending.name == 'vm_pause':
            return self.answer()
        if self.pending and self.pending.name == 'download_poll':
            details = self.pending.details
            details['elapsed_ms'] += elapsed_ms
            if details['elapsed_ms'] >= POLL_WAIT_MS:
                self.vm.resume(0)                   # `finishPollDownload(false)`: the script gets 0
                self.pending = None
                return self.advance()
            return self.pending
        if self.pending and self.pending.name == 'arena_exit':
            # New Rules' exit: the panel has closed; its bands and table leave before the script goes on.
            if self.engine.nr_arena is None or self.engine.nr_arena.leave(min(elapsed_ms, ARENA_FRAME_CAP_MS)):
                self.engine.nr_arena = None
                self.vm.resume(0)
                self.pending = None
                return self.advance()
            return self.pending
        if self.pending and self.pending.name == 'arena_entrance':
            # New Rules' entrance: the panel's clock waits, and so does the script, until it has run (nr_arena.py).
            if self.engine.nr_arena is None or self.engine.nr_arena.enter(min(elapsed_ms, ARENA_FRAME_CAP_MS)):
                self.vm.resume(0)
                self.pending = None
                return self.advance()
            return self.pending
        if self.engine.nr_arena is not None:
            # New Rules' arena keeps turning under its own menu and info box; a long gap counts as one capped frame.
            self.engine.nr_arena.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS))
        if self.pending and self.pending.name == 'arena_frame':
            self.vm.resume(0)                       # the library's frame wait (New Rules' 29): its next pass
            self.pending = None
            return self.advance()
        if self.pending and self.pending.name == 'dialogue':
            motion = self.engine.dialogue_animation
            was_complete = motion.complete
            motion.tick(elapsed_ms)
            if motion.complete and not was_complete:
                self._prepare_continue_text()
            self._note_expression(motion)
            return self.pending
        if self.pending and self.pending.name == 'character_picker':
            self.engine.character_picker.tick(elapsed_ms)
            return self.pending
        if self.pending and self.pending.name == 'text_input':
            details = self.pending.details
            period = 400 if getattr(self.resources.library, 'kind', 'apk') == 'ipa' else 500
            details['cursor_ms'] = (details.get('cursor_ms', 0) + elapsed_ms) % period
            labels = story_labels(self)
            if labels is not None:
                labels.entry()
            return self.pending
        if self.pending and self.pending.name in ('message_panel', 'survey_confirmation'):
            panel = self.engine.message_panel
            previous_caption = panel.ready, panel.countdown
            panel.tick(elapsed_ms)
            labels = story_labels(self)
            if labels is not None:
                labels.message(previous_caption=previous_caption)
            return self.pending  # Reading time never acknowledges the panel.
        if self.pending and self.pending.name == 'presentation':
            self.engine.title_screen.tick(elapsed_ms)
            return self.pending
        if self.pending and self.pending.name == 'word_game':
            game = self.engine.word_game
            finished = game.tick(elapsed_ms, self.engine.random48)
            if game.scored:
                right, wrong = self._word_game_sounds()
                self.engine.request_sound(right if game.scored > 0 else wrong)
                game.scored = 0
            if finished:
                return self._complete_minigame()  # FUN_000add90, mode 2.
            return self.pending
        if self.pending and self.pending.name == 'x360_slot':
            finished = self.engine.x360_slot.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS))
            self._slot_sounds()
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name == 'shs11_memory':
            finished = self.engine.shs11_memory.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS), self.engine.random)
            self._shs11_sounds(self.engine.shs11_memory)
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name == 'shs11_reflex':
            finished = self.engine.shs11_reflex.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS), self.engine.random)
            self._shs11_sounds(self.engine.shs11_reflex)
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name == 'hss_bubbles':
            game = self.engine.hss_bubbles
            finished = game.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS), self.engine.random)
            self._hss_bubble_sounds(game)
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name == 'brew_catch':
            finished = self.engine.brew_catch.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS), self.engine.random)
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name == 'claire_round':
            self.engine.claire_round.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS))
            return self.pending
        if self.pending and self.pending.name == 'x360_leash':
            finished = self.engine.x360_leash.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS))
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name in ('x360_diss', 'x360_battle'):
            game = getattr(self.engine, self.pending.name)
            finished = game.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS), self.engine.random)
            if game.sounds:
                self.engine.request_sound(*game.sounds)
                game.sounds.clear()
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name == 'cutscene':
            game = self.engine.cutscene
            game.tick(elapsed_ms)
            if game.sounds:
                self.engine.request_sound(*game.sounds)
                game.sounds.clear()
            if game.held and not game.finished and self._cutscene_goes_on(game):
                return self._press_cutscene(self.pending)
            return self.pending
        if self.pending and self.pending.name == 'x360_puzzle':
            game = self.engine.x360_puzzle
            finished = game.tick(min(elapsed_ms, ARENA_FRAME_CAP_MS), self.engine.random)
            if game.sounds:
                self.engine.request_sound(*game.sounds)
                game.sounds.clear()
            return self._complete_minigame() if finished else self.pending
        if self.pending and self.pending.name in ('word_grid', 'football'):
            kind = self.pending.name
            game = getattr(self.engine, kind)
            before = game.sound_serial
            finished = game.tick(elapsed_ms, self.engine.random)
            self._game_sound(game, before)
            if finished:
                return self._complete_minigame()
            return self.pending
        if self.remaining_ms is not None and self.choice_timer:
            remaining = self.remaining_ms - elapsed_ms
            self.remaining_ms = max(0, remaining)
            if remaining < 0:  # 000ae4f4: exactly zero remains selectable.
                # For incremental choices the native callback maps the timeout
                # selection through the per-option return-value table as well.
                details = self.pending.details
                selected = details['timeout_result']
                if self.pending.request.yield_id == 4:
                    profile = GAMES[self.engine.game_key]
                    unset = getattr(profile, 'TIMEOUT_NO_OPTION_RESULT', None)
                    if 0 <= selected < len(details['values']):
                        selected = details['values'][selected]
                    elif selected == -1 and unset is not None:
                        selected = unset
                    elif (getattr(profile, 'TIMEOUT_PAST_OPTIONS_UNMAPPED', False) and selected >= len(details['values'])
                          and selected not in details['values']):
                        pass    # the selection itself, matching no option (cod/profile.py)
                    else:
                        raise VMError('Incremental choice timeout index is out of range')
                self._complete_choice(selected)
                return self.advance()
        return self.advance()

    def _engine_state(self) -> dict:
        """The engine as a save keeps it. The story tree is not part of a save: `SHSDTView saveGame:` writes only the current scene's
        serial, the result index and the last-was-result flag (the tree itself is `tree_nodes.txt`, kept whatever the game), so the
        tree is left out and the current scene is its serial."""
        engine, view = self.engine, self.engine.dt_view
        engine.dt_view = DTView(enabled=view.enabled, pending_result_index=view.pending_result_index,
                                awaiting_result=view.awaiting_result, last_was_result=view.last_was_result,
                                accumulators=list(view.accumulators))
        try:
            state = asdict(engine)
        finally:
            engine.dt_view = view
        state['dt_view']['current_serial'] = view.current.serial if view.current is not None else 0
        return state

    def snapshot(self) -> dict:
        # (C4) The bonus question is never saved: the machine waits before its test, nothing popped, so the save is the
        # game as it was just before it, and a load comes to the test and asks again.
        asking = self.pending is not None and self.pending.name == 'bonus_prompt'
        vm, engine = self.vm.snapshot(), self._engine_state()
        if asking:
            vm['pending'] = None
            engine['dialogue_animation'] = None         # (the line before it answered: no screen up in such a save)
        details = self._saved_details() if self.pending and not asking else None
        if details is not None and details.get('page_end') != self.pending.details.get('page_end'):
            engine['dialogue_animation'] = self._saved_motion(details)
        return dict(format='shs-runtime-save', version=53,
                    content=self.resources.identity, scene=self.scene,
                    script_sha256=digest(self.vm.program.to_bytes()),
                    vm=vm, engine=engine,
                    nested=[dict(scene=scene, script_sha256=digest(vm.program.to_bytes()), vm=vm.snapshot())
                            for scene, vm in self.nest_stack],
                    pending=dict(name=self.pending.name, details=details) if details is not None else None,
                    remaining_ms=self.remaining_ms, scene_loads=self.scene_loads,
                    history=[list(entry) for entry in self.history[-HISTORY_SIZE:]],
                    # (5.16) A bonus the setting opened stays one: its praise cut, its hints left out, no trophy. An
                    # older build ignores it.
                    **({'bonus_forced': True} if self.bonus_forced else {}),
                    # A one-script story's end, told from a first script's HALT with nothing answered (episode_ended): an
                    # older build ignores it, and offers Continue there as it did (audit SAVE-15).
                    **({'ended': True} if self.episode_ended and not self.episode_exited and not self.scene_loads else {}))

    def _saved_details(self):
        """The pending action's details as a save keeps them. A dialogue page the display laid out its own way (extra rows,
        Text Size) is saved as HD's own page from the same start, which every build and shape checks and loads (the loading
        display lays it out again)."""
        details = deepcopy(self.pending.details)
        if self.pending.name == 'dialogue' and (self._extra_rows or self._text_scale != 1) and 'page_end' in details:
            page = self.dialogue_page(extra_rows=0, text_scale=1)
            if page is not None:
                details['page_end'] = page.end
        return details

    def _saved_motion(self, details):
        """The line's animation as a save keeps it, for HD's own page (`details`, _saved_details): its text's length is
        checked against the page's when it loads."""
        motion = deepcopy(self.engine.dialogue_animation)
        if motion is None:
            return None
        lines = self._wipe_lines(self.dialogue_page(extra_rows=0, text_scale=1)) if motion.text_mode == 'wipe' else ()
        motion.fit(self._typed_length(details), lines)
        return asdict(motion)

    def _link_tree(self, library_view: DTView, serial, embedded: dict | None, wanted: dict | None) -> None:
        """`SHSDTView loadGame:` -- the saved game names its current scene by serial and that scene is looked up in the tree the
        game already has (`root->find(serial)`). The engine restored from a save carries only the flags; an older save that embeds
        its own tree (`embedded`, with the scene it was at as `wanted`) is used only when the library's tree does not have that scene."""
        saved = self.engine.dt_view
        if serial is None and wanted is not None:
            serial = wanted.get('serial') or None
        view, target = library_view, None
        if serial and view.root is not None:
            target = view.by_serial(serial)
            if target is not None and wanted is not None and (
                    (target.node_type, target.uid, target.script)
                    != (wanted.get('node_type'), wanted.get('uid', 0), wanted.get('script', 0))):
                target = None
        if target is None and embedded:
            view = DTView(root=DTNode.from_dict(embedded))
            view.ensure_serials()
            target = view.by_serial(serial) if serial else None
            if target is None and wanted is not None:
                target = view.find(wanted.get('uid', 0), wanted.get('script', 0))
        if target is None and serial:
            logging.warning('The saved game names scene %s, which the story tree does not have', serial)
        view.enabled = saved.enabled
        view.pending_result_index, view.awaiting_result = saved.pending_result_index, saved.awaiting_result
        view.last_was_result, view.accumulators = saved.last_was_result, saved.accumulators
        view.current = target
        if view.root is not None:
            view.refresh_flags()
        self.engine.dt_view = view

    @classmethod
    def from_snapshot(cls, resources: EpisodeResources, state: dict):
        reflowed = False                    # (the dialogue page laid out again, otherwise than saved: below)
        try:
            # Version 46 joins the two lines that branched from 42: the Claire Hart branch's 43 (story-object pictures)
            # and 44 (hidden-object rounds), and v1.1.1's 45 (Text Animation). Each step below fills in what its own
            # line left out, so a 43 / 44 save gains the Text Animation and a 45 save the Claire Hart parts.
            if (state['format'] == 'shs-runtime-save' and type(state['version']) is int and state['version'] > 53):
                raise NewerSaveError('This save was made by a newer version of SHSHD Runtime')
            if state['format'] != 'shs-runtime-save' or state['version'] not in range(1, 54):
                raise SaveError('Unsupported save format or version')
            version = state['version']
            # Version 53 adds High School Story's bubble game (EngineState.hss_bubbles); an older save has none under way.
            if version < 53 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('hss_bubbles', None)
            # Version 52 adds the game store (EngineState.store, HSS_HU_PLAN.md H2); an older save's episode used none.
            if version < 52 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('store', {})
            # Version 50 gives a Secret in the Shadows round an add-on's hint-only power-ups (a refilling Hint) and its
            # spam check switch; an older save's round has the sequel's.
            if version < 50 and isinstance((state.get('engine') or {}).get('claire_round'), dict) \
                    and 'kinds' in state['engine']['claire_round']:
                state = deepcopy(state)
                for key, value in (('hint_refill_ms', 0), ('hint_wait_ms', 0), ('spam_check', True)):
                    state['engine']['claire_round'].setdefault(key, value)
            # Version 49 gives a Secret in the Shadows round an add-on's generic options (CUSTOM_ADDONS_PLAN.md A2): the
            # list's size, scoring, counted objects; an older save's round has the sequel's.
            if version < 49 and isinstance((state.get('engine') or {}).get('claire_round'), dict)                     and 'kinds' in state['engine']['claire_round']:
                state = deepcopy(state)
                state['engine']['claire_round'].update(
                    {key: value for key, value in dict(list_size=6, scoring=True, counted=[], gathered={}).items()
                     if key not in state['engine']['claire_round']})
            # Version 48 lets the round be Secret in the Shadows' (shadows_rounds.py) and gives a round the add-on its scene
            # is from (Round Style); an older save's round is Classic's, from chcrounds.
            if version < 48 and isinstance((state.get('engine') or {}).get('claire_round'), dict):
                state = deepcopy(state)
                state['engine']['claire_round'].setdefault('source', 'chcrounds')
            # Version 47 adds Secret in the Shadows' story photo (service 225's one-photo mode); an older save showed none.
            if version < 47 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('story_photo_due', -1)
                state['engine'].setdefault('story_photo', -1)
                state['engine'].setdefault('story_photo_lines', 0)
            # Version 45 gives a dialogue page its Text Animation (General's, dialogue_animation.TEXT_ANIMATIONS): an older
            # save's page types letter by letter, as it did.
            if version < 45 and isinstance((state.get('engine') or {}).get('dialogue_animation'), dict):
                state = deepcopy(state)
                state['engine']['dialogue_animation'].update(text_mode='letters', wipe_lines=[], wipe_ms=0)
            # Version 44 adds Claire Hart's hidden-object round (claire_rounds.py); an older save never had one open.
            if (version < 44 or version == 45) and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('claire_round', None)
            # Version 43 adds story-object pictures (service 225, Claire Hart plan P); an older save showed none.
            if (version < 43 or version == 45) and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('story_objects_due', [])
                state['engine'].setdefault('story_objects', [])
                state['engine'].setdefault('story_objects_speaker', None)
            # Version 42 gives the X360 leash game its swings and its cast's animation (B1, x360_games.LeashGame). An open
            # game takes its level as its highest and lowest, no script run yet, and the cast idling, not drawn: a close
            # already under way keeps its 0.3 s.
            if state['version'] < 42 and isinstance((state.get('engine') or {}).get('x360_leash'), dict):
                state = deepcopy(state)
                leash = state['engine']['x360_leash']
                level = leash.get('level', 50000)
                for name, value in (('level_max', level), ('level_min', level), ('last_script', ''),
                                    ('cast_anim', 'MG1_IDLE2'), ('cast_ms', 0), ('cast_from', None), ('cast_from_ms', 0),
                                    ('cast', False)):
                    leash.setdefault(name, value)
            # New Rules' arena, saved open (as it opens, for Undo, or as the app is left): its key queue's depth was
            # `unknown_768` before 2026-11-17, and the info box's clock (`info_ms`) came 2026-11-18. By key, not version.
            arena = (state.get('engine') or {}).get('nr_arena') if isinstance(state.get('engine'), dict) else None
            if isinstance(arena, dict) and ('unknown_768' in arena or 'info_ms' not in arena):
                state = deepcopy(state)
                arena = state['engine']['nr_arena']
                if 'unknown_768' in arena:
                    arena['key_limit'] = arena.pop('unknown_768')
                arena.setdefault('info_ms', -1)
            # Version 38 adds the BREW games' catch game (brew_catch.py); an older save never had one open.
            if state['version'] < 38 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('brew_catch', None)
            # Version 37 lets Memory stand in for a word grid (shs11_games.grid_memory); an older save's never does.
            if state['version'] < 37 and isinstance(state.get('engine'), dict) and isinstance(state['engine'].get('shs11_memory'), dict):
                state = deepcopy(state)
                state['engine']['shs11_memory'].setdefault('grid', False)
            # Version 36 adds SHS '11's Memory and Reflex (shs11_games.py); an older save never had one, and saw no tutorial.
            if state['version'] < 36 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('shs11_memory', None)
                state['engine'].setdefault('shs11_tutorial_seen', False)
                state['engine'].setdefault('shs11_reflex', None)
                state['engine'].setdefault('shs11_reflex_tutorial_seen', False)
            # Version 41 adds the word grid's part score (service 224); an older save had traced nothing toward one.
            if state['version'] < 41 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('grid_part_score', 0)
                if isinstance(state['engine'].get('word_grid'), dict):
                    state['engine']['word_grid'].setdefault('part_score', 0)
            # Version 40 adds the Monday Planner's Diss Battle (x360_battle.py); an older save never had one.
            if state['version'] < 40 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('x360_battle', None)
            # Version 35 adds a storyboard cutscene (cutscene.py); an older save never had one.
            if state['version'] < 35 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('cutscene', None)
            # Version 34 adds the X360 translations' Diss Practice (x360_diss.py); an older save never had one.
            if state['version'] < 34 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('x360_diss', None)
            # Version 33 adds the X360 translations' jewel puzzle (x360_puzzle.py); an older save never had one.
            if state['version'] < 33 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('x360_puzzle', None)
            # Version 32 adds the X360 translations' leash game (x360_games.py); an older save never had one.
            if state['version'] < 32 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('x360_leash', None)
            # Version 31 adds the X360 translations' slot machine (x360_games.py); an older save never had one open.
            if state['version'] < 31 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('x360_slot', None)
            # Version 30 adds New Rules' minigame arena (nr_arena.py); an older save never had one open.
            if state['version'] < 30 and isinstance(state.get('engine'), dict):
                state = deepcopy(state)
                state['engine'].setdefault('nr_arena', None)
            # Version 29 stores an open portrait picker's slot positions (a translated pack may place them its own
            # way); an older one used the native slots.
            if state['version'] < 29 and (state.get('engine') or {}).get('character_picker') is not None:
                state = deepcopy(state)
                state['engine']['character_picker']['positions'] = [list(p) for p in POSITIONS]
            # Version 27 adds exp-runtime v0.6.1's state (its own versions 22-24, numbered independently of this
            # fork's): the choice entrance clock, Android's bitmap text history, the music/sound playback records,
            # the minigames' new effects and the expression decorations. Every field is filled with setdefault, so
            # any older save of this fork takes them.
            if state['version'] < 27:
                state = deepcopy(state)
                state['engine'].setdefault('choice_ms', 250)
            if state['version'] < 27:
                state = deepcopy(state)
                state['engine'].setdefault('text_history', asdict(TextHistory()))
                history = state['engine'].get('dialogue_history')
                if history is not None:
                    history.setdefault('indicators', [])
                motion = state['engine'].get('dialogue_animation')
                if motion is not None and motion.get('relationship') is not None:
                    motion['relationship'].setdefault('retained', None)
            if state['version'] < 27:
                state = deepcopy(state)
                state['engine'].setdefault('music_serial', 0)
                state['engine'].setdefault('music_stop_ms', 0)
                state['engine'].setdefault('music_playback', None)
                state['engine'].setdefault('sound_playback', [])
                transition = transition_class(resources)
                if state['engine'].get('scene_transition') is None:
                    state['engine']['scene_transition'] = asdict(transition()) if transition else None
                football = state['engine'].get('football')
                if football is not None:
                    football.setdefault('touchdown_stars', [])
                    football.setdefault('shadow_ms', None)
                grid = state['engine'].get('word_grid')
                if grid is not None:
                    grid.setdefault('score_effects', [])
                    grid.setdefault('score_pending', 0)
                    grid.setdefault('score_phase', 0)
                    grid.setdefault('score_target', grid['score'])
                    grid.setdefault('display_score', grid['score'])
                    # Historical highlight shuffles are unknown. Preserve
                    # their full brightness without consuming random draws.
                    grid.setdefault('highlight_offsets', None)
                    grid.setdefault('tiles', None)
                    if grid.get('transition') is not None:
                        grid['transition'].setdefault('highlight_offsets', None)
                        grid['transition'].setdefault('round_ms', 0)
                        grid['transition'].setdefault('deferred', False)
                motion = state['engine'].get('dialogue_animation')
                if motion is not None:
                    # Older saves have no decoration history. Do not invent
                    # an in-progress burst on an already visible portrait.
                    motion.setdefault('expression_effects', False)
            if state['version'] < 26:
                state = deepcopy(state)
                state['engine']['notice_mode'] = 0
            # Version 24 adds the HD word game's own pacing (minigames.WordGame.hd and its phase clocks).
            if state['version'] < 24 and (state.get('engine') or {}).get('word_game') is not None:
                state = deepcopy(state)
                state['engine']['word_game'].update(hd=False, selected=-1, select_ms=0, fly_off_ms=0, fly_off_row=-1,
                                                    fly_on_ms=0, shown_ms=0, effect_ms=0, scored=0)
            legacy = state['version'] == 1
            # Version 25 adds exp-runtime v0.4.2's dialogue lifecycle (its own versions 20-21): the iOS box entrance,
            # the native shake and housing clip, delayed expressions and the hidden portrait history. It replaces this
            # fork's own expression memory (the engine's last_speaker / last_expressions, the animation's
            # expression_committed, the portraits' from_asset_id). An older save keeps its already full-size box.
            if state['version'] < 25:
                state = deepcopy(state)
                engine_state = state['engine']
                engine_state.pop('last_speaker', None)
                engine_state.pop('last_expressions', None)
                motion = engine_state.get('dialogue_animation')
                history = DialogueHistory()
                if motion is not None:
                    motion.pop('expression_committed', None)
                    for key in ('portrait', 'previous'):
                        if motion.get(key) is not None:
                            motion[key].pop('from_asset_id', None)
                    portrait = motion.get('portrait')
                    expression = engine_state['panel']['expression']
                    mode = portrait['mode'] if portrait else 0
                    history.anchor_mode = mode
                    if portrait:
                        byte = expression & 255
                        history.expressions[portrait['character_id']] = byte - 256 if byte > 127 else byte
                    defaults = dict(native_lifecycle=False, anchor_mode=mode,
                                    initial_portrait=dict(portrait) if portrait else None,
                                    initial_expression=expression, expression=expression,
                                    presentation_ms=2400, visuals_finished=False, housing_clipped=False,
                                    box_grow=False)
                    for key, value in defaults.items():
                        motion.setdefault(key, value)
                engine_state.setdefault('dialogue_history', asdict(history))
                if state.get('pending') and state['pending']['name'] == 'dialogue':
                    details = state['pending']['details']
                    details.pop('expression_from', None)
                    details.setdefault('initial_expression', details['expression'])
            # Version 23 adds exp-runtime v0.4.1's state (its own versions 17-19, numbered independently of this
            # fork's 17-22): the background pan, the Continue tab's expansion and the word grid's tile effects.
            if state['version'] < 23:
                state = deepcopy(state)
                # Preserve the older renderer's centered view until the next
                # native alignment request; never replay dialogue on load.
                state['engine']['background_pan'] = asdict(BackgroundPan())
                if state['engine'].get('word_grid') is not None:
                    state['engine']['word_grid'].update(pop_ms={}, explosions=[], glint_ms=100_000_000)
                motion = state['engine'].get('dialogue_animation')
                if motion is not None:
                    motion['continue_ms'] = 250 if motion['complete'] else 0
            if state['version'] < 18:
                state = deepcopy(state)
                state['engine'].update(int_arrays={}, status_icons=[-1, -1], music_paused=False)
            if state['version'] < 20:
                state = deepcopy(state)

                def add_serials(node):
                    node.setdefault('serial', 0)
                    for child in node.get('children', {}).values():
                        add_serials(child)
                tree = state['engine'].get('dt_view') or {}
                for key in ('root', 'current'):
                    if tree.get(key):
                        add_serials(tree[key])
            if state['version'] < 19:
                state = deepcopy(state)

                def add_ids(node):
                    node.setdefault('uid', 0)
                    node.setdefault('script', 0)
                    node.setdefault('primary', True)
                    for child in node.get('children', {}).values():
                        add_ids(child)
                root = (state['engine'].get('dt_view') or {}).get('root')
                if root:
                    add_ids(root)
            if state['version'] < 17:
                state = deepcopy(state)
                # Portrait expression changes (portrait_effects.py) did not exist yet: nothing is mid-change.

                def add_condition(node):
                    node.setdefault('condition', 0)
                    for child in node.get('children', {}).values():
                        add_condition(child)
                root = (state['engine'].get('dt_view') or {}).get('root')
                if root:
                    add_condition(root)
                motion = state['engine'].get('dialogue_animation')
                if motion is not None:
                    motion.update(age_ms=60000)
                    for key in ('portrait', 'previous', 'initial_portrait'):
                        if motion.get(key) is not None:
                            motion[key].setdefault('expression', 0)
            if state['version'] < 16:
                state = deepcopy(state)
                # The location pan state (speaker-side background alignment) did not exist yet.
                state['engine']['panel'].update(location_align=1, location_follow=True, location_fixed=0)
            if state['version'] < 15 and state['version'] >= 13:
                state = deepcopy(state)
                # Continuations used to be posts of their own; older saves keep them that way.
                for message in state['engine']['faceplace']['messages']:
                    message.setdefault('continuations', [])
                toast = state['engine'].get('faceplace_toast')
                if toast:
                    toast['message'].setdefault('continuations', [])
            if state['version'] < 14 and state['version'] >= 13:
                state = deepcopy(state)
                # The script-enable flags were approximated by "has content" before this version.
                state['engine']['dt_view']['enabled'] = state['engine']['dt_view'].get('root') is not None
                state['engine']['faceplace']['enabled'] = bool(state['engine']['faceplace'].get('messages'))
            if state['version'] < 13:
                state = deepcopy(state)
                # DTView/Faceplace state didn't exist before this version --
                # every real save predating it was written by a build that
                # never reached the iOS-HD-only services (101-120) these
                # model, so an empty tree/wall and no pending toast is
                # exactly what that save's engine state actually had.
                state['engine'].update(dt_view=asdict(DTView()), faceplace=asdict(FaceplaceWall()),
                                       faceplace_toast=None)
            if state['version'] < 11:
                state = deepcopy(state)
                state['engine']['title_screen'] = None
            if state['version'] < 10:
                state = deepcopy(state)
                state['engine']['speaker_names'] = asdict(SpeakerNames())
            if state['version'] < 9:
                state = deepcopy(state)
                state['engine']['message_panel'] = None
            if state['version'] < 8 and state['engine'].get('football') is not None:
                state = deepcopy(state)
                football = state['engine']['football']
                # Old saves lack both camera history and individual native
                # messages. Keep their current text/timers until the next play.
                football.update(visual_ms=0, camera_position=float(football['position']),
                                hud_position=float(football['position']), message_ids=[],
                                message_values=[], message_hold_ms=800, effects=[])
            if state['version'] < 7 and state['engine'].get('word_grid') is not None:
                state = deepcopy(state)
                # Older saves have no decorative clock or outgoing tile face.
                # Resume their board and VM exactly, with settled decoration.
                state['engine']['word_grid'].update(visual_ms=0, board_entry_ms=2000,
                                                    banner=None, transition=None)
            if state['version'] < 6:
                state = deepcopy(state)
                state['engine']['loading'] = None
                if state['engine'].get('dialogue_animation') is not None:
                    state['engine']['dialogue_animation']['relationship'] = None
            if state['version'] < 5:
                state = deepcopy(state)
                state['engine']['character_picker'] = None
                state['engine']['scene_badge'] = None
                state['engine']['next_dialogue_wobble'] = False
                if state['engine'].get('dialogue_animation') is not None:
                    state['engine']['dialogue_animation']['wobble_direction'] = 0
            if state['version'] < 4:
                state = deepcopy(state)
                state['engine']['dialogue_animation'] = None
            if state['version'] < 3:
                state = deepcopy(state)
                state['engine'].update(random48=dict(state=RAND48_INITIAL), word_game=None,
                                       random=asdict(NativeRandom()), word_grid=None,
                                       grid_tutorials_seen=False, sound_ids=[],
                                       football=None, football_scores=[None, None],
                                       next_dialogue_notice='', notice='', notice_ms=0)
            if legacy:
                state = deepcopy(state)
                state['engine']['panel'].update(presentation_mode=0, theme=-1, emphasis_theme=1)
            # exp-runtime's version 25 (its expression layers); every save of this fork before 27 lacks them.
            if state['version'] < 27:
                state = deepcopy(state)
                motion = state['engine'].get('dialogue_animation')
                if motion is not None:
                    track = None
                    decorations = ExpressionDecorations()
                    if (motion['native_lifecycle'] and motion['portrait'] is not None
                            and motion['initial_expression'] != motion['expression']
                            and motion['presentation_ms'] >= EXPRESSION_MS):
                        track = asdict(ExpressionTransition(
                            DialoguePortrait(**motion['initial_portrait']), DialoguePortrait(**motion['portrait']),
                            motion['expression'], motion['presentation_ms'] - EXPRESSION_MS))
                        if motion['expression_effects']:
                            decorations.change(motion['expression'], motion['presentation_ms'] - EXPRESSION_MS)
                    motion.setdefault('expression_transition', track)
                    motion.setdefault('expression_decorations', asdict(decorations))
            # Version 28: each line's expression request time (issue #2). Earlier saves made the request at 1000 ms.
            if state['version'] < 28:
                state = deepcopy(state)
                motion = state['engine'].get('dialogue_animation')
                if motion is not None:
                    motion.setdefault('expression_ms', EXPRESSION_MS)
            same = getattr(resources, 'same_content', None)
            if not (same(state['content']) if same else state['content'] == resources.identity):
                raise SaveError('Save requires the same imported game and episode')
            if type(state['scene']) is not int or not 0 <= state['scene'] <= 65535:
                raise SaveError('Invalid saved scene ID')
            session = cls(resources, start_script=state['scene'])
            program = session.vm.program
            if state['script_sha256'] != digest(program.to_bytes()):
                # (Restore SD Scenes' cut scenes: a save keeps the script it was made with, whichever way the switch is)
                saved = getattr(resources, 'script_as_saved', None)
                program = saved(state['scene'], state['script_sha256']) if saved else None
                if program is None:
                    raise SaveError('Saved script does not match the loaded script')
            session.vm = KiwiVM.from_snapshot(program, state['vm'], linked=session.vm.linked)
            session._split_given = session._split_given_at(state)
            # Version 39: the scripts waiting for a nested one to end (service 223); an older save has none.
            nested = state.get('nested', []) if state['version'] >= 39 else []
            if not isinstance(nested, list) or len(nested) > NESTED_SCRIPT_DEPTH:
                raise SaveError('Invalid nested scripts in save')
            for entry in nested:
                if not isinstance(entry, dict) or type(entry.get('scene')) is not int or not 0 <= entry['scene'] <= 65535:
                    raise SaveError('Invalid nested script in save')
                program = resources.program(entry['scene'])
                if entry.get('script_sha256') != digest(program.to_bytes()):
                    saved = getattr(resources, 'script_as_saved', None)
                    program = saved(entry['scene'], entry.get('script_sha256')) if saved else None
                    if program is None:
                        raise SaveError('Saved nested script does not match the loaded script')
                session.nest_stack.append((entry['scene'],
                                           KiwiVM.from_snapshot(program, entry['vm'], linked=session.vm.linked)))
            library_view = session.engine.dt_view          # the library's own tree, read when the session was made
            engine_state = dict(state['engine'])
            saved_view = dict(engine_state['dt_view'])
            serial = saved_view.pop('current_serial', None)     # (an older save embeds the tree and its current scene instead)
            embedded, wanted = saved_view.pop('root', None), saved_view.pop('current', None)
            for key, default in (('pending_result_index', 0), ('awaiting_result', False), ('enabled', False),
                                 ('last_was_result', False), ('version', 0), ('accumulators', [])):
                saved_view.setdefault(key, default)               # (fields older saves lack)
            engine_state['dt_view'] = dict(saved_view, root=None, current=None)
            session.engine = _typed_value(engine_state, EngineState,
                                          state_types=GAMES[game_id(resources)].STATE_TYPES)
            session._link_tree(library_view, serial, embedded, wanted)
            session._set_build()
            engine = session.engine
            engine.game_key = game_id(resources)
            engine.name_keys = session.name_keys()
            engine.object_portraits = session.object_portraits()
            session._set_corrections()
            engine.app_version = getattr(resources.library, 'app_info', {}).get('CFBundleVersion')
            if engine.music_serial < 0 or not 0 <= engine.music_stop_ms <= 32767:
                raise SaveError('Invalid music request state')
            engine.background_pan.validate()
            engine.dialogue_history.validate()
            engine.speaker_names.validate()
            engine.text_history.validate()
            wanted = transition_class(resources)
            if (wanted is not None and type(engine.scene_transition) is not wanted
                    and engine.scene_transition is not None and not engine.scene_transition.active):
                # A save made with or without the HD bundle, loaded the other way: an idle transition takes this
                # library's model.
                engine.scene_transition = wanted()
            if engine.scene_transition is None and wanted is not None:
                # CoD had no transition model until this fork's 1.0.2 (fade_transition), so its version 27 saves from
                # before it hold none: nothing was queued, and the model starts idle.
                engine.scene_transition = wanted()
            if engine.scene_transition is not None:
                engine.scene_transition.validate()
            if engine.music_playback is not None:
                engine.music_playback.validate()
            for sound in engine.sound_playback:
                sound.validate()
            if engine.title_screen is not None:
                engine.title_screen.validate()
            if not 0 <= engine.random48.state <= RAND48_MASK:
                raise SaveError('Invalid random generator state')
            if not 0 <= engine.random.state <= 0xffffffff:
                raise SaveError('Invalid native random generator state')
            if engine.word_game is not None:
                if engine.word_game.over:
                    engine.word_game.settle_clocks()        # (saved so by v1.2.2 and before: audit MGS-1)
                engine.word_game.validate()
            if engine.nr_arena is not None:
                try:
                    engine.nr_arena.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.x360_slot is not None:
                try:
                    engine.x360_slot.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.hss_bubbles is not None:
                try:
                    engine.hss_bubbles.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.shs11_reflex is not None:
                try:
                    engine.shs11_reflex.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.shs11_memory is not None:
                try:
                    engine.shs11_memory.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.brew_catch is not None:
                try:
                    engine.brew_catch.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.claire_round is not None:
                try:
                    engine.claire_round.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.x360_leash is not None:
                try:
                    engine.x360_leash.validate()
                except ValueError as error:
                    raise SaveError(str(error)) from error
            if engine.cutscene is not None:
                try:
                    engine.cutscene.validate()
                except (ValueError, TypeError) as error:
                    raise SaveError(str(error)) from error
            if engine.x360_puzzle is not None:
                try:
                    engine.x360_puzzle.validate()
                except (ValueError, KeyError, TypeError, IndexError) as error:
                    raise SaveError(str(error)) from error
            for game in (engine.x360_diss, engine.x360_battle):
                if game is not None:
                    try:
                        game.validate()
                    except (ValueError, KeyError, TypeError, IndexError) as error:
                        raise SaveError(str(error)) from error
            if not 0 <= engine.choice_ms <= 250:
                raise SaveError('Invalid choice entrance clock')
            if engine.word_grid is not None:
                if engine.word_grid.phase in (5, 7):
                    engine.word_grid.transition = None      # (saved so by v1.2.2 and before: audit MGS-2)
                engine.word_grid.validate()
            if engine.football is not None:
                engine.football.validate()
            if engine.character_picker is not None:
                engine.character_picker.validate()
            if engine.scene_badge is not None:
                engine.scene_badge.validate()
            if engine.loading is not None:
                engine.loading.validate()
            if engine.message_panel is not None:
                engine.message_panel.validate()
            if (len(engine.football_scores) != 2 or
                    any(v is not None and not -32768 <= v <= 32767 for v in engine.football_scores)):
                raise SaveError('Invalid football scores')
            hd_motion = (engine.dialogue_animation if engine.hd_version is not None
                         or GAMES[engine.game_key].LETTER_NOTICE else None)
            if not 0 <= engine.notice_ms <= notice_limit(engine.notice, hd_motion):
                raise SaveError('Invalid dialogue notice timer')
            if engine.notice_mode not in (0, 1, 2):
                raise SaveError('Invalid dialogue notice side')
            if len(engine.dynamic_strings) != 11 or len(engine.result_cells) != 10:
                raise SaveError('Invalid engine slot count')
            if any(v is not None and not -32768 <= v <= 32767 for v in engine.result_cells):
                raise SaveError('Invalid engine result word')
            if engine.choice_builder is not None:
                _validate_choice(engine.choice_builder)
            pending = state['pending']
            if pending is None and session.vm.pending is not None:
                raise SaveError('Suspended VM is missing its pending screen')
            if pending is not None:
                request = session.vm.pending
                name, details = pending['name'], pending['details']
                if not isinstance(details, dict):
                    raise SaveError('Invalid pending screen details')
                if name == 'loading' and engine.loading and not engine.loading.blocking:
                    # A nonwaiting service 91 has already popped its frame. The host
                    # gate pauses before the very next instruction, so the
                    # completed call is recoverable from the program and stack
                    # backing without inventing a suspended VM frame.
                    pc = session.vm.pc - 1
                    if request is not None or pc < 0:
                        raise SaveError('Invalid completed loading call')
                    instruction = session.vm.instruction_at(pc)
                    if (not ((instruction.opcode == 0x1f and instruction.operand >> 8 == 91)
                             or (instruction.opcode == 0x1e and instruction.operand == 91))
                            or session.vm.result != 0
                            or retained_word(session.vm) != 0):
                        raise SaveError('Loading gate does not match the completed VM call')
                    # Older register-count saves could only contain one argument.
                    count = (instruction.operand & 255 if instruction.opcode == 0x1f
                             else details.get('argument_count', 1))
                    address = session.vm.stack_base + session.vm.sp
                    if type(count) is not int or not 0 <= count <= 0x7ff5 - address:
                        raise SaveError('Invalid completed loading argument count')
                    args = tuple(session.vm.read_word(address + i) for i in range(count))
                    request = VMStop(StopKind.YIELD, pc, instruction.byte_offset, 91, args)
                if request is None:
                    raise SaveError('Pending screen has no suspended VM request')
                expected_kind = {'finished': StopKind.HALT, 'vm_pause': StopKind.PAUSE}.get(name, StopKind.YIELD)
                if request.kind != expected_kind:
                    raise SaveError('Pending screen does not match the VM stop')
                allowed = {'choice': (1, 4), 'character_picker': (78,), 'word_game': (71,), 'word_grid': (96,), 'football': (94,), 'dialogue': (13, 65, 15, 37, 76), 'text_input': (17, 40),
                           'presentation': (8,), 'loading': (91,), 'message_panel': (33,), 'download_poll': (9,),
                           'survey_confirmation': (9,), 'episode_exit': (7, 63),
                           'finished': (None,), 'vm_pause': (None,),
                           'arena_frame': (208,), 'arena_menu': (210,), 'arena_info': (211,),
                           'arena_entrance': (200,), 'arena_exit': (202, 206, 207), 'arena_skip': (213,),
                           'brew_catch': (221,), 'x360_slot': (214,), 'x360_leash': (215,), 'x360_puzzle': (216,), 'x360_diss': (217,), 'x360_battle': (222,), 'cutscene': (218,), 'shs11_memory': (219, 96), 'shs11_reflex': (220,), 'claire_round': (226,), 'hss_bubbles': (227,)}
                if game_id(resources) == 'cod':
                    for unsupported in ('word_grid', 'football', 'loading', 'survey_confirmation'):
                        allowed.pop(unsupported)
                if (name == 'episode_exit' and session.split is not None and request.yield_id in allowed['choice']
                        and [session.scene, request.pc] in session.split['ends']):
                    pass                                    # (a split story's end at its pack's menu: Session._split_end)
                elif name != 'unhandled_yield' and (name not in allowed or request.yield_id not in allowed[name]):
                    raise SaveError('Pending screen does not match its native service')
                if name in MINIGAMES and 'minigame_started' in details:
                    _typed_value(details['minigame_started'], bool)
                if name == 'choice':
                    _validate_choice(details)
                elif name == 'episode_exit':
                    closed = deepcopy(engine)
                    closed.close_episode()
                    if state['version'] < 12 or details or engine != closed:
                        raise SaveError('Episode exit does not match its cleared scene')
                elif name == 'survey_confirmation':
                    from .shs.survey import SURVEY_TEXT, SURVEY_TITLE, is_survey, script_response
                    panel = engine.message_panel
                    response = script_response(session.vm, engine.read_text)
                    # Survey receipts arrived with this fork's version 23 (exp-runtime's own 13).
                    if (state['version'] < 23 or not is_survey(request.args) or response is None
                            or details != dict(response_pc=response.pc)
                            or type(details['response_pc']) is not int or panel is None
                            or (panel.title, panel.text, panel.argument) != (SURVEY_TITLE, SURVEY_TEXT, 0)):
                        raise SaveError('Survey confirmation does not match its submission frame')
                elif name == 'loading':
                    expected_details = {}
                    if (engine.loading and not engine.loading.blocking and len(request.args) != 1
                            and session.vm.instruction_at(request.pc).opcode == 0x1e):
                        expected_details['argument_count'] = len(request.args)
                    if (engine.loading is None or details != expected_details
                            or engine.loading.blocking != loading_waits(session.vm, request)):
                        raise SaveError('Loading screen does not match its VM arguments')
                elif name == 'download_poll':
                    if (set(details) != {'elapsed_ms'} or type(details['elapsed_ms']) is not int
                            or not 0 <= details['elapsed_ms'] < POLL_WAIT_MS):
                        raise SaveError('Invalid poll download state')
                elif name == 'message_panel':
                    panel = engine.message_panel
                    # (G2's `read_before`, Show Read Lines, is the one detail a panel has: since abd63352 a save at a
                    # panel kept it, and was set aside as corrupt here until 2026-12-09, Colt Part 1's link question)
                    if (panel is None or len(request.args) < 3 or set(details) - {'read_before'}
                            or type(details.get('read_before', False)) is not bool
                            or panel.argument != request.args[2]
                            or panel.title not in engine.raw_forms(engine.read_text(session.vm, request.args[0]))
                            or panel.text not in engine.raw_forms(engine.read_text(session.vm, request.args[1]))):
                        raise SaveError('Message panel does not match its VM arguments')
                elif name == 'character_picker':
                    _typed_value(details['text'], str)
                    if engine.character_picker is None or len(request.args) != 3:
                        raise SaveError('Character selection is missing its native state')
                    text, count, address = request.args
                    if (not 1 <= count <= PICKER_MOST or
                            engine.character_picker.characters != [signed16(session.vm.read_word(address + i))
                                                               for i in range(count)]
                            or details['text'] not in engine.shown_forms(engine.read_text(session.vm, text))):
                        raise SaveError('Character selection does not match its VM arguments')
                elif name == 'word_game':
                    for key in ('title', 'text'):
                        _typed_value(details[key], str)
                    for key in ('character_id', 'portrait_mode'):
                        _typed_value(details[key], int)
                elif name == 'word_grid':
                    for key in ('background_id', 'left_character', 'left_expression', 'right_character', 'right_expression'):
                        _typed_value(details[key], int)
                elif name == 'dialogue':
                    for key in ('text', 'raw_text', 'speaker'):
                        _typed_value(details[key], str)
                    for key in ('character_id', 'expression', 'initial_expression', 'mode'):
                        _typed_value(details[key], int)
                    if legacy:
                        details = engine.present_dialogue(details['character_id'], details['expression'],
                                                          details['raw_text'], details['mode'], settled_relationship=True)
                        engine.background_pan.center()
                    else:
                        for key in ('visible_character_id', 'presentation_mode', 'theme',
                                    'emphasis_theme', 'page_start', 'page_end'):
                            _typed_value(details[key], int)
                        if (details['presentation_mode'] not in (1, 2, 3, 4)
                                or details['emphasis_theme'] not in (1, 2)
                                or not 0 <= details['page_start'] <= details['page_end'] <= len(details['text'])):
                            raise SaveError('Invalid dialogue presentation or page')
                    if state['version'] < 6:
                        change = engine.prepare_relationship(details['visible_character_id'], settled=True)
                        details['relationship'] = asdict(change) if change else None
                    change = _typed_value(details['relationship'], RelationshipChange | None)
                    # shshd-runtime (narration_portrait, Claire Hart Stage 0 E): the narrator beside its portrait speaks in
                    # a speaker's layout but as narration, with no relationship state (engine.present_dialogue); found by
                    # check 3 (2026-11-21), when such a line's save could not be loaded.
                    narration = _typed_value(details.get('narration', False), bool)
                    if narration and (change is not None or details['visible_character_id'] != details['character_id']
                                      or details['presentation_mode'] not in (1, 2)):
                        raise SaveError('Narration with a portrait does not match its narrator')
                    if change is not None and details.get('status_icons'):
                        change.validate()          # service 37's settled icons: not from the property cache
                    elif change is not None:
                        change.validate()
                        if ((change.asset_id != -1 and change.asset_id not in GAMES[engine.game_key].RELATIONSHIP_ASSETS)
                                or change.character_id != details['visible_character_id']
                                or details['presentation_mode'] not in (1, 2)
                                or engine.numbers.get(engine.number_key(change.character_id, 3000)) != change.asset_id
                                or engine.numbers.get(engine.number_key(change.character_id, 3001)) != change.count):
                            raise SaveError('Relationship indicators do not match their NPC cache')
                    elif details['visible_character_id'] > 0 and details['presentation_mode'] in (1, 2) and not narration:
                        raise SaveError('NPC dialogue is missing its relationship state')
                    if request.yield_id in (15, 76):
                        # HD's own case 0xf reads its first two words, or those past a style marker (engine.py
                        # hd_named_refs); Android's and the iPhone's skip a negative prefix (shs/services.py).
                        from .engine import hd_named_refs
                        refs = hd_named_refs(request.args)
                        if request.yield_id == 15 and game_id(resources) == 'shs' and engine.hd_version is None:
                            from .shs.services import named_dialogue_refs
                            refs = named_dialogue_refs(request)
                        speaker = engine.read_text(session.vm, refs[0]) if len(refs) >= 2 else ''
                        if speaker in engine.object_portraits:
                            # (a named thing with a picture, BREW's Phone and TV, speaks as a character of its own on
                            # the right: engine.present_dialogue; such a save could not be loaded before, 2026-12-17)
                            from .engine import OBJECT_CHARACTERS
                            own = OBJECT_CHARACTERS + sorted(engine.object_portraits).index(speaker)
                            presented = (details['character_id'], details['visible_character_id'],
                                         details['mode'], details['presentation_mode']) == (own, own, 0, 2)
                        else:
                            presented = (details['character_id'], details['visible_character_id'],
                                         details['expression'], details['mode'], details['presentation_mode'],
                                         details['theme'], details['relationship']) == (-1, -1, 0, 0, 3, -1, None)
                        if (len(refs) < 2
                                or details['speaker'] not in engine.shown_forms(speaker)
                                or not cut_of(details['raw_text'], engine.read_text(session.vm, refs[1]))
                                or details['text'] not in engine.shown_forms(details['raw_text'])
                                or not presented):
                            raise SaveError('Named dialogue does not match its VM arguments')
                elif name == 'presentation':
                    for key in ('title', 'subtitle'):
                        _typed_value(details[key], str)
                    for key in ('asset_id', 'flag'):
                        _typed_value(details[key], int)
                    if not _title_matches(engine, session.vm, request.args, details):
                        raise SaveError('Title screen does not match its VM arguments')
                    if state['version'] < 11:
                        engine.title_screen = TitleScreen.settled()
                elif name == 'text_input':
                    for key in ('title', 'prompt', 'default'):
                        _typed_value(details[key], str)
                    if 'draft' in details:
                        _typed_value(details['draft'], str)
                    if 'cursor_ms' in details:
                        _typed_value(details['cursor_ms'], int)
                        period = 400 if getattr(resources.library, 'kind', 'apk') == 'ipa' else 500
                        if not 0 <= details['cursor_ms'] < period:
                            raise SaveError('Invalid name cursor clock')
                session.pending = EngineAction(name, request, False, deepcopy(details))
                if name == 'dialogue':
                    saved_end = details.get('page_end')
                    # exp-runtime v0.6.1 changed IPA dialogue typography (its version 26); this fork's saves before its
                    # version 27 reflow an IPA library's dialogue page without replaying script commands.
                    reflow_ipa = (state['version'] < 27
                                  and getattr(getattr(resources, 'library', None), 'kind', None) == 'ipa')
                    rebuild_names = reflow_ipa and state['version'] < 15
                    if rebuild_names:
                        # v14 used a separate IPA layout with no name history.
                        # Earlier IPA saves retain the state before this name:
                        # use that basis so we do not advance it twice.
                        engine.speaker_names = SpeakerNames(deepcopy(engine.speaker_names.basis or {}))
                    if state['version'] >= 10 and not rebuild_names and hasattr(resources, 'dialogue_layout'):
                        names = engine.speaker_names
                        if names.basis is None:
                            raise SaveError('Dialogue is missing its speaker layout state')
                        check = SpeakerNames(deepcopy(names.basis))
                        resources.dialogue_layout().prepare_name(session.pending.details, check)
                        if check.fonts != names.fonts:
                            raise SaveError('Speaker layout does not match its saved font state')
                    session._prepare_dialogue(new_name=state['version'] < 10 or rebuild_names)
                    # Earlier saves either lack font history or used different
                    # IPA placement/metrics. Keep the read offset and reflow
                    # that page once without executing the pending VM call.
                    if state['version'] >= 10 and not reflow_ipa and session.pending.details['page_end'] != saved_end:
                        # Laid out otherwise now: another Story UI skin (smoke test 2026-12-03: a sequel case saved in its
                        # own was set aside as corrupt), a font added since, or an older build's line breaks (2026-12-28: a
                        # good save from September refused for good, one word further on). The page reflows from its read
                        # offset, as an old IPA save's does.
                        reflowed = True
                    if state['version'] < 4:
                        session.pending.details['initial_expression'] = session.pending.details['expression']
                        engine.dialogue_animation = DialogueAnimation.start(
                            session.pending.details, engine.character_art_variants,
                            history=engine.dialogue_history)
                        engine.dialogue_animation.native_lifecycle = False
                        engine.dialogue_animation.box_grow = False
                        engine.dialogue_animation.settle()
                    if state['version'] < 6 and engine.dialogue_animation is not None:
                        engine.dialogue_animation.relationship = RelationshipAnimation(change, 0) if change else None
                        if engine.dialogue_animation.relationship:
                            engine.dialogue_animation.relationship.settle()
            motion = engine.dialogue_animation
            if motion is not None:
                motion.validate()
                if (motion.relationship is not None and motion.relationship.retained is not None
                        and (engine.game_key != 'shs' or getattr(resources.library, 'kind', 'apk') != 'apk')):
                    raise SaveError('Retained relationship icons require the Android SHS widget')
                continuing = engine.scene_transition is not None and engine.scene_transition.phase == 1
                if ((not session.pending and not continuing)
                        or session.pending and session.pending.name in ('finished', 'episode_exit')):
                    raise SaveError('Dialogue animation does not match its pending screen')
                if motion.native_lifecycle and motion.portrait is not None:
                    expression = (motion.expression if motion.presentation_ms >= motion.expression_ms
                                  else motion.initial_expression)
                    byte = expression & 255
                    first = motion.initial_expression & 255
                    if (motion.presentation_ms >= motion.expression_end_ms and motion.text_mode == 'instant'
                            and engine.dialogue_history.expressions.get(motion.portrait.character_id)
                            == (first - 256 if first > 127 else first)):
                        # Up to v1.2.2, a line saved in its first frame with Limited Animations on: its expression had
                        # already changed, and the history caught up a frame later (2026-12-27).
                        session._note_expression(motion)
                    if (engine.dialogue_history.anchor_mode != motion.anchor_mode or
                            engine.dialogue_history.expressions.get(motion.portrait.character_id) !=
                            (byte - 256 if byte > 127 else byte)):
                        raise SaveError('Dialogue expression does not match its portrait history')
            if session.pending and session.pending.name == 'dialogue':
                details = session.pending.details
                if reflowed and motion is not None:
                    # (the reflowed page's reveal: as far as it had got, a finished one finished)
                    motion.text_length = session._typed_length(details)
                    motion.revealed = motion.text_length if motion.complete else min(motion.revealed, motion.text_length)
                typed = session._typed_length(details)
                if (motion is not None and typed < motion.text_length < len(details['text']) - details['page_start']
                        and motion.revealed <= motion.text_length):
                    # A line saved on a display that lengthened its page (extra rows) and still split it: before
                    # 2026-12-25 the save kept that page's length beside HD's page, and could not be loaded.
                    motion.fit(typed, session._wipe_lines(session.dialogue_page()) if motion.text_mode == 'wipe' else ())
                # Saves from before 1.0.2 hold the whole remaining length on iOS too.
                if (motion is None or motion.text_length not in (len(details['text']) - details['page_start'],
                                                                 session._typed_length(details))
                        or motion.portrait != DialoguePortrait.from_details(details, engine.character_art_variants)
                        or motion.initial_portrait != DialoguePortrait.from_details(
                            dict(details, expression=details['initial_expression']), engine.character_art_variants)
                        or motion.expression != details['expression']
                        or motion.initial_expression != details['initial_expression']
                        or (asdict(motion.relationship.change) if motion.relationship else None) != details['relationship']):
                    raise SaveError('Dialogue animation does not match its text or portrait')
            if (engine.word_game is not None) != bool(session.pending and session.pending.name == 'word_game'):
                raise SaveError('Word game does not match its pending screen')
            if (engine.word_grid is not None) != bool(session.pending and session.pending.name == 'word_grid'):
                raise SaveError('Grid game does not match its pending screen')
            if (engine.football is not None) != bool(session.pending and session.pending.name == 'football'):
                raise SaveError('Football game does not match its pending screen')
            if (engine.character_picker is not None) != bool(session.pending and session.pending.name == 'character_picker'):
                raise SaveError('Character selection does not match its pending screen')
            if (engine.loading is not None) != bool(session.pending and session.pending.name == 'loading'):
                raise SaveError('Loading state does not match its pending screen')
            if (engine.message_panel is not None) != bool(session.pending and session.pending.name in
                                                         ('message_panel', 'survey_confirmation')):
                raise SaveError('Message panel does not match its pending screen')
            if (engine.title_screen is not None) != bool(session.pending and session.pending.name == 'presentation'):
                raise SaveError('Title screen does not match its pending screen')
            transition = engine.scene_transition
            if transition is not None and transition.active:
                kind = session.pending.name if session.pending else None
                if transition.phase == 1:
                    if kind not in (None, 'vm_pause'):
                        raise SaveError('Scene transition is waiting on an already prepared UI')
                elif (kind in (None, 'finished', 'episode_exit', 'unhandled_yield') if transition.phase == 3 else
                      kind not in ('dialogue', 'choice', 'presentation', 'message_panel', 'text_input', 'character_picker',
                                   'word_game', 'vm_pause', 'loading', 'cutscene')):
                    # Phase 3 fades in whatever screen comes next (_reveal_transition: a loading screen, any mini-game, a
                    # cutscene); 4 closes over the screen answered. A save during one it missed was set aside as corrupt.
                    raise SaveError('Scene transition has no pending UI')
                if transition.phase == 4:
                    expected = {0}
                    if kind == 'choice':
                        details = session.pending.details
                        expected = set(details['values']) | {details['timeout_result']}
                    elif kind == 'text_input':
                        expected = {0x7ff5}
                    elif kind == 'character_picker':
                        expected = {engine.character_picker.selected}
                    elif kind == 'word_game':
                        expected = {engine.word_game.score}
                    elif kind == 'vm_pause':
                        expected = set()
                    if transition.result not in expected:
                        raise SaveError('Scene transition result does not match its pending UI')
            session.remaining_ms = state['remaining_ms']
            if session.remaining_ms is not None:
                if (session.pending is None or session.pending.name != 'choice'
                        or type(session.remaining_ms) is not int
                        or not 0 <= session.remaining_ms <= session.pending.details['timeout_ms']):
                    raise SaveError('Invalid saved choice timer')
            elif session.pending and session.pending.name == 'choice' and session.pending.details['timeout_ms']:
                raise SaveError('Timed choice is missing its remaining time')
            session.scene_loads = _typed_value(state['scene_loads'], int)
            session.bonus_forced = state.get('bonus_forced') is True
            # Version 51 keeps the History page's entries (G1); an older save's page starts empty.
            history = state.get('history', [])
            if not isinstance(history, list) or not all(_history_entry(entry) for entry in history):
                raise SaveError('Invalid history in save')
            session.history = [list(entry) for entry in history[-HISTORY_SIZE:]]
            if session.scene_loads < 0:
                raise SaveError('Invalid scene transition count')
            # (also a save from before `ended` was written, whose History shows its story ran)
            session.answered = int(ran_to_its_end(state))
            if (game_id(resources) == 'shs' and state['version'] < 3 and session.pending and session.pending.name == 'unhandled_yield'
                    and session.pending.request.yield_id in (71, 94, 96)):
                session.pending = engine.dispatch(session.vm, resource_exists=resources.exists)
            if (game_id(resources) == 'shs' and state['version'] < 5 and session.pending and session.pending.name == 'unhandled_yield'
                    and session.pending.request.yield_id == 78):
                session.pending = engine.dispatch(session.vm, resource_exists=resources.exists)
                engine.dialogue_animation = None
            if (game_id(resources) == 'shs' and state['version'] < 6 and session.pending and session.pending.name == 'unhandled_yield'
                    and session.pending.request.yield_id == 91):
                session.pending = engine.dispatch(session.vm, resource_exists=resources.exists)
                engine.dialogue_animation = None
            newly_supported = ((70, 94, 96, 97, 100) if game_id(resources) == 'cod'
                               else (4, 7, 9, 14, 15, 21, 33, 39, 63, 70, 76, 97))
            if (session.pending and session.pending.name == 'unhandled_yield'
                    and session.pending.request.yield_id in newly_supported):
                # Dispatch only the newly supported call from its validated
                # frame, without replaying previous input or random draws.
                if session.pending.request.yield_id == 4:
                    if len(session.pending.request.args) != 1 or engine.choice_builder is None:
                        raise SaveError('Choice stop is missing its builder or shuffle argument')
                if session.pending.request.yield_id == 9 and len(session.pending.request.args) < 2:
                    raise SaveError('Survey stop is missing its submission arguments')
                if (engine.dialogue_animation is None and engine.panel.presentation_mode and
                        (game_id(resources) == 'cod' or session.pending.request.yield_id in (14, 15, 21, 70, 76, 97))):
                    # Unsupported stops discarded their animation, but retained
                    # the visible panel. Recover its outgoing portrait identity
                    # for the new dialogue's entrance, without replaying its text.
                    panel = engine.panel
                    previous = dict(visible_character_id=panel.character_id,
                                    presentation_mode=panel.presentation_mode,
                                    expression=panel.expression, theme=panel.theme)
                    portrait = DialoguePortrait.from_details(previous, engine.character_art_variants)
                    engine.dialogue_animation = DialogueAnimation(
                        0, portrait=portrait, initial_portrait=portrait,
                        anchor_mode=portrait.mode if portrait else 0,
                        expression=panel.expression, initial_expression=panel.expression)
                    engine.dialogue_animation.settle()
                    if portrait is not None:
                        engine.dialogue_history.anchor_mode = portrait.mode
                        byte = panel.expression & 255
                        engine.dialogue_history.expressions[portrait.character_id] = byte - 256 if byte > 127 else byte
                session.pending = None
                session.advance()
            if session._duet_line is None:
                session._duet_line = (engine.dialogue_animation, session._duet_partner())
            return session
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            if isinstance(error, SaveError):
                raise
            raise SaveError(f'Invalid save: {error}') from error

    def save(self, path: Path | None = None) -> Path:
        if self.pending is None:
            raise SaveError('Save requires a suspended screen or completed episode')
        path = Path(path) if path is not None else self.save_path
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                             prefix='.save-', delete=False) as stream:
                temporary = Path(stream.name)
                # (dumps, not dump: dump streams token by token in Python, dumps encodes in C; the same text. The 60 s
                # autosave spent ~50 ms here on the g54, 2026-12-10)
                stream.write(json.dumps({'saved_at': next_stamp(path), **self.snapshot()}, ensure_ascii=False,
                                        separators=(',', ':')))
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return path

    def save_fault(self):
        """What stops a save made now from being loaded again, or None: MenuState.checkpoint asks before it replaces the last
        one. (Its own copy, which writes nothing.) Any error at all: one of another kind left `checkpoint` before anything was
        written, not even the copy kept aside (audit FXD-1)."""
        try:
            _SaveCheck.from_snapshot(self.resources, json.loads(json.dumps(self.snapshot())))
        except Exception as error:
            return error
        return None

    @classmethod
    def loads(cls, resources, path):
        """Whether the save at `path` can be loaded (a copy that writes nothing)."""
        try:
            _SaveCheck.load(resources, path)
        except Exception:
            return False
        return True

    @classmethod
    def load(cls, resources: EpisodeResources, path: Path):
        try:
            path = Path(path)
            if path.stat().st_size > 8 * 1024 * 1024:
                raise SaveError('Save exceeds supported size')
            return cls.from_snapshot(resources, json.loads(read_patiently(path).decode('utf-8')))
        except (OSError, ValueError) as error:
            if isinstance(error, SaveError):
                raise
            if isinstance(error, OSError) and not isinstance(error, FileNotFoundError):
                raise FileInUse(f'The saved game could not be read just now ({error.strerror or error}).') from error
            if isinstance(error, FileNotFoundError):
                raise SaveError('There is no saved game to load.') from error        # (never the file's path: audit MNU-1)
            raise SaveError(f'Cannot load save: {error}') from error


class _SaveCheck(Session):
    """A session loaded only to see that its save loads (Session.save_fault): it never writes the story tree's files."""

    def __init__(self, resources, *, start_script=25001):
        super().__init__(resources, start_script=start_script, ephemeral=True)
