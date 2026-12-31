"""Verified subset of the native yield dispatcher for headless tracing.

These handlers reconstruct game state. Presentation requests and unknown
handlers remain pending; episode exits are terminal application handoffs.
See docs/ENGINE_ABI.md for native addresses and current limitations.
"""
from copy import deepcopy
import json
import re
from dataclasses import asdict, dataclass, field
from typing import ClassVar

from .games import GAMES

from .randomness import NativeRandom, Random48, pipe_list
from .minigames import WordGame
from .nr_arena import NRArena
from .x360_games import LeashGame, SlotMachine, X360_LEASH, X360_SLOT
from .x360_diss import DissPractice, X360_DISS
from .x360_battle import DissBattle
from .x360_services import X360_BATTLE
# shshd-runtime: the last word grid's part score, the most letters of its word traced in their places (word_grid.part_score),
# read after service 96 as football's score is after 94 (95). Surviving Hollywood's rehearsals score a missed word by it.
GRID_PART_SCORE = 224
# shshd-runtime: service 79's silent answer marks (right, wrong, better, worse): a Creator option's Hint, or a translator's,
# that only Choice Hints' previews read (choice_hints.HINT_MARKS). No sound plays; IDs free in both games' banks.
HINT_MARK_SOUNDS = frozenset((7990, 7991, 7992, 7993))
from .x360_puzzle import JewelPuzzle, X360_PUZZLE
from .story_object_services import STORY_OBJECT, STORY_OBJECT_ROW
from .brew_catch import ANGLED, BREW_CATCH, CatchGame, ITEM_WORDS, MAX_ITEMS, ORBIT, SIDEWAYS
from .claire_round_services import CLAIRE_ROUND
from .claire_rounds import ClaireRound
from .claire_round_style import open_round
from .shadows_rounds import ShadowsRound
from .hss_bubbles import HSS_BUBBLES, BubbleGame
from .shs11_games import MemoryGame, REFLEX_ROUND_WORDS, ReflexGame, ROUND_WORDS, SHS11_MEMORY, SHS11_REFLEX
from .cutscene import CUTSCENE, Cutscene
from .episode_languages import latin1
from .game_state import GameState
from .character_picker import CharacterPicker
from .scene_badge import SceneBadge
from .loading import LoadingScreen
from .message_panel import MessagePanel
from .speaker_names import SpeakerNames
from .fonts import TextHistory
from .title_screen import TitleScreen
from .relationships import RelationshipChange
from .dialogue_animation import DialogueAnimation, DialogueHistory
from .background import BackgroundPan
from .music_state import MusicPlayback, SoundPlayback
from .dialogue_notice import notice_lifetime
from .dt_state import CLEARED_WITH_CHARACTER, read_state
from .dtview_faceplace import DTView, FaceplaceToast, FaceplaceWall
from .vm import KiwiVM, StopKind, VMError, VMStop, signed16

MAX_TEXT = 32767         # the longest text a line's names may make of it (a stored name's own limit)


# How long the poll's "Loading / Please wait..." bar shows before the failed download returns 0 to the script (the app waits for the
# network to fail, which takes as long as it takes; this is a fixed stand-in).
POLL_WAIT_MS = 1000
OPTION_DETAIL = '\x1f'      # shshd-runtime: separates a built choice option's label from its detail line (service 3)


# shshd-runtime (HSS_HU_PLAN.md H2): the owner whose properties are the game store (EngineState.store), carried between a
# translated game's episodes; -30000 is the Creator's own graph variables' (compiler.VARIABLE_OWNER).
STORE_OWNER = -29999


def hd_named_refs(args):
    """Service 15 / 76's (title, text) references in HD's presentation: its first two words, or past a style marker
    (-2 / -3) put first in a 5-word call (the eight such calls found: `-3, title, text, n, n`), as Android 1.0.9 and the
    iPhone build read it (V120_PLAN.md H5). A shorter call keeps HD's own reading."""
    return tuple(args[1:3]) if len(args) >= 5 and args[0] in (-2, -3) else tuple(args[:2])


@dataclass(frozen=True)
class EngineAction:
    name: str
    request: VMStop
    completed: bool
    details: dict = field(default_factory=dict)


@dataclass
class PanelState:
    background_id: int = -1
    character_id: int = -1
    expression: int = 0
    speaker: str = ''
    text: str = ''
    mode: int = 0
    presentation_mode: int = 0
    theme: int = -1
    emphasis_theme: int = 1
    # HD's location layer pans by speaker (GameModel::alignLocation): 1 left edge flush, 2 centered, 3 right
    # edge flush. `location_follow` is the pan flag every script load sets; `location_fixed` the mode a
    # script pinned with yield 97 (GameModel::setLocationPan).
    location_align: int = 1
    location_follow: bool = True
    location_fixed: int = 0


NATIVE_DEFAULT_YIELDS = frozenset((12, 14, 19, 20, 21, 23, 31, 41, 42, 48, 62, 67, 68, 69, 77, 92, 93, 100))
# Services this fork models from SHS HD's syscall table (NATIVE_DEFAULT_YIELDS included). Other games keep
# exp-runtime's handling: their own dispatch first, and these remain explicit unsupported stops.
SHS_HD_YIELDS = NATIVE_DEFAULT_YIELDS | frozenset((
    6, 15, 22, 26, 30, 32, 36, 37, 38, 43, 56, 57, 58, 59, 60, 61, 66, 83, 84, 85, 87, 98,
    *range(101, 121)))
# shshd-runtime: New Rules' minigame arena (nr_arena.py, docs/NEW_RULES.md), the services the
# translated New Rules stories and their minigame library call in place of New Rules' own (tools/translate
# newrules.ARENA_SERVICES): the panel (50-57), the frame wait (29), formats (5), the menu and the info box over the
# panel (9, 10) and the build query (32). Service 70 selector NR_ARENA_QUERY answers 1 where they work.
# 213 is this player's own, called before an arena game: -1 plays it, another value is the result the story reads
# instead (Ask to Skip Mini-Games, Session.skip_arena; docs/NEW_RULES.md).
NR_ARENA_SERVICES = frozenset(range(200, 214))
NR_ARENA_QUERY = 200
RELATIONSHIP_SKULL = 3011
OBJECT_CHARACTERS = 180     # shshd-runtime: the characters a named thing with a picture speaks as (object_portraits)
NR_BUILD = {1: 2, 3: 8, 4: 3, 5: 4, 7: 0, 8: 1, 9: 2}  # New Rules' 32 as the Java (arena) build answers it


def badge_sound(change, sounds):
    """The sound of a translated pack's relationship change: `sounds`' first if it's for the better, its second if for the
    worse, neither if it's only another icon for the same standing. More skulls are worse, as fewer of anything else are."""
    if not change.changed or change.asset_id < 0 or change.previous_asset < 0:
        return None
    standing = [-count if asset == RELATIONSHIP_SKULL else count
                for asset, count in ((change.previous_asset, change.previous_count), (change.asset_id, change.count))]
    return sounds[0] if standing[1] > standing[0] else sounds[1] if standing[1] < standing[0] else None


def _shs11_details(character):
    """An SHS '11 game's action: who a look that shows a portrait shows (the word game's look, desktop_shs11_hd)."""
    return dict(left_character=-1, left_expression=0, right_character=signed16(character), right_expression=0)


# shshd-runtime: "a(n)" before a word a script fills in (the BREW games' `a(n) %s`), as "a" or "an" by the word's sound (choose_articles).
ARTICLE_SLOT = re.compile(r'\b([Aa])\(n\)(\s+)(\S+)')
LETTER_NAMES_WITH_VOWELS = set('AEFHILMNORSX')                # an A, an F, an S: a grade or letter said by its name
A_BEFORE = ('uni', 'use', 'usu', 'uti', 'ure', 'uro', 'eu', 'one', 'once', 'ewe')    # a university, a one-way...
AN_BEFORE = ('hour', 'honest', 'honor', 'honour', 'heir')                          # ...an hour


# shshd-runtime: "word(s)" / "word(es)" after a number a script fills in (Fall '06's record: `%d Win(s) and %d Loss(es).  You
# have %d more game(s) to go.`), as the singular for 1 and the plural otherwise (choose_plurals; owner, 2026-11-09). The number may
# come up to two words before (`3 more game(s)`).
PLURAL_SLOT = re.compile(r"\b(-?\d+)((?:\s+[A-Za-z']+){0,2}?\s+)([A-Za-z]+)\((s|es)\)")


def choose_plurals(text):
    """`text` with each "N ... word(s)" made "word" when N is 1 and "words" otherwise ("Loss(es)": "Loss" or "Losses")."""
    return PLURAL_SLOT.sub(lambda m: m.group(1) + m.group(2) + m.group(3) + ('' if m.group(1) in ('1', '-1') else m.group(4)), text)


def choose_articles(text):
    """`text` with each "a(n) word" made "a word" or "an word" by how the word begins; "A(n)" keeps its capital."""
    def article(match):
        letter, space, word = match.groups()
        core = word.strip("\"'(").rstrip("+-.,!?;:)\"'")
        if not core:
            return match.group(0)
        if len(core) == 1 and core.isalpha():
            an = core.upper() in LETTER_NAMES_WITH_VOWELS
        else:
            lower = core.lower()
            an = (lower[0] in 'aeiou' and not lower.startswith(A_BEFORE)) or lower.startswith(AN_BEFORE)
        return letter + ('n' if an else '') + space + word
    return ARTICLE_SLOT.sub(article, text)


@dataclass
class EngineState:
    # Not saved: the HD build's app version when an HD app bundle is imported (Session sets it); switches the
    # few services whose HD handler differs from Android's.
    hd_version = None
    # Not saved: Skip Promos' Faceplace Ads (ROADMAP 3.67; Session sets it): the digests of the wall posts that only
    # advertise another game (survey_lines_data.FACEPLACE_ADS), or None while that kind is off; and whether the post
    # being dropped is one (its continuations go with it).
    faceplace_ads = None
    faceplace_ad_dropped = False
    # Not saved: the DSiWare add-on's translation for the language picked (EpisodeResources.dsi_translation; Session sets it).
    translation_source = None
    # Not saved: Claire Hart's rounds (Session sets them): a round by its key (claire_round_style.RoundData, or a Classic
    # source's (scene, names, story objects, title)) from the chcrounds / ch2rounds add-on, or None without it; the
    # Power-Ups setting for a round opened, and Round Style (claire_round_style.ROUND_STYLES).
    claire_round_source = None
    claire_powerups = 'once'
    unlimited_hints = False             # shshd-runtime: an add-on's recharging Hint never waits (Unlimited Hints, H8c)
    claire_round_style = 'own'
    claire_rounds_ready = False             # (chcrounds is in the library)
    claire2_rounds_ready = False            # (ch2rounds is in the library)
    addon_rounds_ready = False              # (an add-on declaring rounds, with its screen: runtime.addon_rounds_ready)
    story_photo_mode = False                # service 225 as Secret in the Shadows' one photo (the profile's STORY_OBJECT_PHOTO)
    badge_sounds = None            # Not saved: a translated pack's own (for, against) (TRANSLATED_BADGE_SOUNDS; Session sets it)
    # Not saved: whether service 22 makes "a(n) word" "a word" or "an word", and "1 Win(s)" "1 Win" (choose_plurals) (a pack in
    # TRANSLATED_ARTICLE_PACKS; Session sets it).
    choose_articles = False
    # Not saved: whether a word game of three words, at least one good and one bad, plays (WordGame.three_words: a pack in
    # TRANSLATED_THREE_WORD_PACKS, the BREW games; Session sets it). Elsewhere it stays the stop it is natively.
    three_word_games = False
    # Not saved: whether a choice drops a blank last option, as BREW's menus do (FUN_0000d6a0 adds the part after the last `|` only
    # when something other than spaces and control characters is left; a pack in TRANSLATED_BREW_MENU_PACKS; Session sets it).
    # SHS keeps it, blank (FUN_000b04b8).
    brew_menus = False
    # Not saved: whether a choice drops every blank option (TRANSLATED_SKIP_BLANK_MENU_PACKS; Session sets it).
    skip_blank_options = False
    # Not saved: a translated pack's own portrait picker layouts, by count (TRANSLATED_PICKER_LAYOUTS; Session sets it). Service 78
    # takes one of those counts even past the native five (the BREW M.A.S.H. packs' ten photos).
    picker_layouts = None
    # Not saved: shshd-runtime's switch for New Rules' minigame arena (Session.nr_arena sets it); service 70
    # selector NR_ARENA_QUERY answers 1 only with it on.
    nr_arena_enabled = False
    shs11_seen_this_run = None      # Not saved: the SHS '11 tutorials finished since the app started (Session.shs11_seen_this_run sets it)
    grids_as_memory = False         # Not saved: shshd-runtime's "Use '11's Memory for Word Grid" (Session.grids_as_memory sets it)
    cutscenes_enabled = False       # shshd-runtime: service 70 selector CUTSCENE_QUERY (Session.cutscenes)
    cast_couples_enabled = False    # shshd-runtime: service 70 selector CAST_COUPLES_QUERY (Session.cast_couples)
    date_salvage_enabled = False    # shshd-runtime: service 70 selector DATE_SALVAGE_QUERY (Session.date_salvage)
    # Not saved: whether service 213 asks before an arena game (Session.skip_arena sets it); else it plays at once.
    nr_arena_skip = False
    # Not saved: the last link a script asked service 100 to open (a no-op in HD; see dispatch), for the host.
    store_link = ''
    vibration_serial = 0
    # Derived from the validated library, never accepted from saved engine data.
    game_key: ClassVar[str] = 'shs'
    app_version: ClassVar[str | None] = None
    _sound_batch: ClassVar[list[int] | None] = None
    numbers: dict[int, int] = field(default_factory=dict)
    # shshd-runtime (HSS_HU_PLAN.md H2): the game store, owner STORE_OWNER's numbers by key: what a translated game's
    # episodes carry between them (the player's gender and type, a picked look, who dates whom, an earlier chain's flags).
    # Session.share_store makes it the library's table for the episode's game, kept in player.json as the names are.
    store: dict[int, int] = field(default_factory=dict)
    strings: dict[str, str] = field(default_factory=dict)
    character_names: dict[int, str] = field(default_factory=dict)
    character_art_bases: dict[int, int] = field(default_factory=dict)
    dynamic_strings: list[str] = field(default_factory=lambda: [''] * 11)
    ui_defaults: dict[int, int] = field(default_factory=dict)
    scheduled_scripts: list[tuple[int, bool]] = field(default_factory=list)
    audio_stopped: bool = False
    character_art_variants: dict[int, list[int]] = field(default_factory=dict)
    character_expressions: dict[int, int] = field(default_factory=dict)
    # SHSEntityTable's int-array properties (services 56-59), keyed like `numbers`, and the two values of the
    # last setStatusIcons (service 38). `music_paused` is SHSSoundManager::pauseMusic (service 83).
    int_arrays: dict[int, list[int]] = field(default_factory=dict)
    status_icons: list[int] = field(default_factory=lambda: [-1, -1])
    music_paused: bool = False
    panel: PanelState = field(default_factory=PanelState)
    background_pan: BackgroundPan = field(default_factory=BackgroundPan)
    music_id: int = -1
    music_flag: bool = False
    music_serial: int = 0
    music_stop_ms: int = 0
    music_playback: MusicPlayback | None = None
    sound_id: int = -1
    sound_serial: int = 0
    sound_ids: list[int] = field(default_factory=list)
    sound_playback: list[SoundPlayback] = field(default_factory=list)
    scene_value: int = 0
    scene_transition: GameState | None = None
    last_input: str = ''
    result_cells: list[int | None] = field(default_factory=lambda: [None] * 10)
    choice_builder: dict | None = None
    choice_ms: int = 250
    random48: Random48 = field(default_factory=Random48)
    word_game: WordGame | None = None
    nr_arena: NRArena | None = None     # shshd-runtime: New Rules' minigame arena panel, while open (nr_arena.py)
    x360_slot: SlotMachine | None = None        # shshd-runtime: the X360 translations' slot machine (x360_games.py)
    x360_leash: LeashGame | None = None         # shshd-runtime: and their leash game
    x360_puzzle: JewelPuzzle | None = None      # shshd-runtime: and their jewel puzzle
    cutscene: Cutscene | None = None            # shshd-runtime: a storyboard cutscene
    x360_diss: DissPractice | None = None       # shshd-runtime: and their Diss Practice
    x360_battle: DissBattle | None = None       # shshd-runtime: and the Monday Planner's Diss Battle
    shs11_memory: MemoryGame | None = None      # shshd-runtime: SHS '11's Memory (shs11_games.py)
    shs11_tutorial_seen: bool = False           # (per story: see shs11_games.py)
    shs11_reflex: ReflexGame | None = None      # shshd-runtime: and its Reflex
    shs11_reflex_tutorial_seen: bool = False
    brew_catch: CatchGame | None = None         # shshd-runtime: the BREW games' catch game (brew_catch.py)
    hss_bubbles: BubbleGame | None = None       # shshd-runtime: High School Story's bubble game (hss_bubbles.py)
    # shshd-runtime: Claire Hart's hidden-object round, under Classic's rules (claire_rounds.py) or the sequel's
    # (shadows_rounds.py): Round Style (claire_round_style.py)
    claire_round: ClaireRound | ShadowsRound | None = None
    random: NativeRandom = field(default_factory=NativeRandom)
    word_grid: GameState | None = None
    grid_tutorials_seen: bool = False
    football: GameState | None = None
    football_scores: list[int | None] = field(default_factory=lambda: [None, None])
    grid_part_score: int = 0                    # shshd-runtime: the last word grid's part score (service 224)
    # shshd-runtime: story-object pictures (service 225, Claire Hart plan P): those due with the next line, the row shown with
    # the current speaker's lines, and that speaker ([character, name, presentation]), whose change empties the row.
    story_objects_due: list[int] = field(default_factory=list)
    story_objects: list[int] = field(default_factory=list)
    story_objects_speaker: list | None = None
    # ...and Secret in the Shadows' one photo (the profile's STORY_OBJECT_PHOTO; plan P, the sequel): the picture due with
    # the next line (-1 none), the one shown (-1 none), and how many lines have started since it showed: it lasts one line
    # (storyobjectmanager: every line hides it, the first hide ignored), a new one replacing it.
    story_photo_due: int = -1
    story_photo: int = -1
    story_photo_lines: int = 0
    next_dialogue_notice: str = ''
    notice: str = ''
    notice_ms: int = 0
    notice_mode: int = 0
    dialogue_animation: DialogueAnimation | None = None
    dialogue_history: DialogueHistory = field(default_factory=DialogueHistory)
    character_picker: CharacterPicker | None = None
    scene_badge: SceneBadge | None = None
    next_dialogue_wobble: bool = False
    loading: LoadingScreen | None = None
    message_panel: MessagePanel | None = None
    speaker_names: SpeakerNames = field(default_factory=SpeakerNames)
    text_history: TextHistory = field(default_factory=TextHistory)
    title_screen: TitleScreen | None = None
    dt_view: DTView = field(default_factory=DTView)
    faceplace: FaceplaceWall = field(default_factory=FaceplaceWall)
    faceplace_toast: FaceplaceToast | None = None

    def clear_dialogue(self):
        self.dialogue_history.remember(self.dialogue_animation)
        self.dialogue_animation = None

    def request_sound(self, *assets):
        """Keep every cue emitted by one session input/tick in native order."""
        self.sound_id = assets[0]
        if self._sound_batch is None:
            self.sound_ids = list(assets)
        else:
            self._sound_batch.extend(assets)
            self.sound_ids = self._sound_batch[:]
        self.sound_serial += 1

    def clear_scene_expressions(self):
        """loadScript09NoGUI clears both 200-byte expression tables."""
        for table in (self.character_expressions, self.dialogue_history.expressions):
            for character in list(table):
                if 0 <= character < 200:
                    del table[character]

    def close_episode(self):
        """FUN_0007e614/0007e59c: dispose scene UI and cancel its work."""
        self.scheduled_scripts.clear()
        self.numbers.clear()  # FUN_0009623c frees the numeric key/value arrays.
        self.int_arrays.clear()
        self.music_paused = False
        # The same reset zeros 200 expression bytes, but retains names, art,
        # replacement strings, dynamic strings, UI results and random streams.
        self.clear_scene_expressions()
        self.panel = PanelState()
        self.background_pan.center()
        self.background_pan.automatic = True  # 0007e59c resets automatic panning.
        self.dialogue_animation = self.scene_badge = self.faceplace_toast = None
        self.dialogue_history = DialogueHistory()
        self.word_game = self.word_grid = self.football = self.nr_arena = self.x360_slot = self.x360_leash = None
        self.x360_puzzle = None
        self.cutscene = None
        self.x360_diss = self.x360_battle = None
        self.shs11_memory = self.shs11_reflex = self.brew_catch = None
        self.claire_round = self.hss_bubbles = None
        self.character_picker = self.loading = self.message_panel = self.title_screen = None
        self.choice_builder = None
        self.choice_ms = 250
        self.next_dialogue_notice = self.notice = self.last_input = ''
        self.notice_ms = self.notice_mode = self.scene_value = 0
        if self.scene_transition is not None:
            self.scene_transition.clear()

    @staticmethod
    def number_key(owner: int, key: int) -> int:
        # Native addition of signed short operands, not OR of unsigned halves.
        return (signed16(owner) * 0x10000 + signed16(key)) & 0xFFFFFFFF

    def number_table(self, owner: int, key: int):
        """(the table, its key) a property lives in: the game store's (`store`, by key) for STORE_OWNER, else `numbers`."""
        if signed16(owner) == STORE_OWNER:
            return self.store, signed16(key)
        return self.numbers, self.number_key(owner, key)

    def dialogue_presentation(self, character: int, expression: int):
        """FUN_000ab048/000ab344: visible character and panel variant.

        Service 75 selects the narrator by ID. Its script name is metadata;
        no string (including the usual name 'Event') identifies narration.
        """
        if character == self.ui_defaults.get(75, -1):
            # shshd-runtime (presentation narration_portrait, Claire Hart's narration): the narrator's portrait beside the
            # narration box, when the episode wants it and the narrator has art for this expression.
            variants = self.character_art_variants.get(character, ())
            if self.narration_portrait and character >= 0 and variants and variants[expression % len(variants)] >= 0:
                return 1, character, 0     # a speaker's layout, as narration (present_dialogue marks it)
            return 4, -1, -1
        variants = self.character_art_variants.get(character, ())
        if character < 0 or not variants or variants[expression % len(variants)] < 0:
            return 3, -1, -1
        mode = 1 if character == self.ui_defaults.get(74, -1) else 2
        return mode, character, self.numbers.get(self.number_key(character, 651), 0)

    def present_dialogue(self, character: int, expression: int, raw_text: str, mode: int, *,
                         settled_relationship=False, speaker: str | None = None, status_icons=None):
        """Keep script prefixes separate from panel modes and explicit speakers."""
        text = '(' + raw_text + ')' if mode == -2 else '`' + raw_text + '`' if mode == -3 else raw_text
        if self.player_lines and self.corrections_on:
            from .story_corrections import digest
            player = self.player_lines.get(digest(text), self.player_lines.get(digest(raw_text)))
            if player is not None:
                self.ui_defaults[74] = player         # (Story Corrections: the player this line belongs to)
        text = self.substitute(text)
        old = self.dialogue_animation.portrait if self.dialogue_animation else None
        initial_expression = self.dialogue_history.expressions.get(character, 0) if (
            old is not None and old.character_id == character) else 0
        narration = False
        if speaker is None:
            presentation, visible, theme = self.dialogue_presentation(character, expression)
            if presentation in (1, 2) and self.dialogue_presentation(character, initial_expression)[0] == 3:
                presentation, visible, theme = 3, -1, -1
            # shshd-runtime (narration_portrait): the narrator with a portrait speaks in a speaker's layout, the box
            # attached to the portrait, but as narration: its text, no name plate, no relationship (owner, 2026-11-19).
            narration = presentation in (1, 2) and character == self.ui_defaults.get(75, -1)
            if narration:
                self.panel.speaker = ''
            elif presentation in (1, 2):
                self.panel.speaker = self.substitute(self.character_names.get(character, ''))
        elif speaker in self.object_portraits:
            # shshd-runtime: a named thing the pack shows with a picture elsewhere (BREW's Phone and TV, owner 2026-11-18):
            # spoken by a character of its own with that picture, on the right, as the stories that give it one show it.
            character = OBJECT_CHARACTERS + sorted(self.object_portraits).index(speaker)
            bank = self.object_portraits[speaker]
            self.character_names[character] = speaker
            self.character_art_variants[character] = [bank] * 5
            presentation, visible, theme = 2, character, self.numbers.get(self.number_key(character, 651), 0)
            self.panel.speaker = self.substitute(speaker)
        else:
            # Service 76: ab344(3) -> ab048(-1,0), then aa028(name).
            # This is named dialogue without an NPC or portrait, not narration.
            presentation, visible, theme = 3, -1, -1
            self.panel.speaker = self.substitute(speaker)
        # The name remains on the panel; narrator mode 4 only hides it.
        speaker = '' if presentation == 4 else self.panel.speaker
        if theme in (1, 2):
            self.panel.emphasis_theme = theme
        self.panel.character_id, self.panel.expression = visible, expression
        self.panel.text, self.panel.mode = text, mode
        self.panel.presentation_mode, self.panel.theme = presentation, theme
        self.align_location()
        self.background_pan.dialogue(presentation)
        if self.next_dialogue_notice:
            self.notice, self.next_dialogue_notice = self.next_dialogue_notice, ''
            self.notice_ms, self.notice_mode = notice_lifetime(self.notice), 0
        wobble, self.next_dialogue_wobble = self.next_dialogue_wobble, False
        if status_icons is not None and visible > 0 and presentation in (1, 2):
            # Service 37 does not call setCurrentSpeaker: the icons stay as they were (or as service 38 set
            # them) and are shown settled, without reading or writing the relationship properties.
            relationship = RelationshipChange(visible, *status_icons, *status_icons)
            try:
                relationship.validate()
            except ValueError:
                relationship = None
        else:
            relationship = self.prepare_relationship(visible if presentation in (1, 2) and not narration else -1,
                                                     settled=settled_relationship)
        extra = dict(status_icons=True) if status_icons is not None else {}
        if narration:
            extra['narration'] = True
        if self.story_photo_mode:
            photo, leaving = self.story_photo_for_line()
            if photo >= 0:
                extra['story_photo'] = photo
            if leaving >= 0:
                extra['story_photo_leaving'] = leaving          # (fading out as this line starts)
        else:
            row = self.story_object_row([character, self.panel.speaker, presentation])
            if row:
                extra['story_objects'] = row
        return dict(**extra, text=text, raw_text=raw_text, character_id=character,
                    visible_character_id=visible, speaker=speaker, expression=expression,
                    initial_expression=initial_expression,
                    mode=mode, presentation_mode=presentation, theme=theme,
                    emphasis_theme=self.panel.emphasis_theme, box_wobble=wobble,
                    relationship=asdict(relationship) if relationship else None)

    def dt_add_node(self, node_type: int, label: str, exw: int, pc: int = 0):
        """`SHSDTView addNode`, with the node's ids: the entity properties 2000 * 1000 + 0x3e9 of owner 0, and the
        short at `SHSEngine+0x62ef8` = GameModel+0x2a4 = the running script's (GameModel+0x274) +0x30, its program
        counter: where in the script the node was added. A join reached again from another branch therefore has the
        ids of the first join there and merges into it."""
        uid = self.numbers.get(self.number_key(0, 2000), 0) * 1000 + self.numbers.get(self.number_key(0, 0x3e9), 0)
        return self.dt_view.add_node(node_type, label, exw, uid, pc, state=read_state(self))

    def story_photo_for_line(self):
        """shshd-runtime (service 225 in the sequel's way, the profile's STORY_OBJECT_PHOTO): (the photo shown with this line,
        the one fading out as it starts), -1 for none. One at a time: a picture due shows with the next line, replacing any
        other, and goes as the line after that starts (Secret in the Shadows' storyobjectmanager hides it at every line but
        ignores the first, and fades it out over 0.3 s)."""
        leaving = -1
        if self.story_photo_due >= 0:
            leaving = self.story_photo if self.story_photo != self.story_photo_due else -1
            self.story_photo, self.story_photo_due, self.story_photo_lines = self.story_photo_due, -1, 0
        elif self.story_photo >= 0:
            self.story_photo_lines += 1
            if self.story_photo_lines >= 1:
                leaving, self.story_photo = self.story_photo, -1
        return self.story_photo, leaving

    def story_object_row(self, speaker):
        """shshd-runtime (service 225, Claire Hart plan P): the story-object pictures shown with this line. As Classic's
        storyobjectmanager: pictures wait hidden and show when the next box comes in, and that row goes at the change of
        speaker after (or when a script empties it). Pictures added while the same speaker goes on join the row."""
        if self.story_objects and speaker != self.story_objects_speaker:
            self.story_objects = []
        if self.story_objects_due:
            self.story_objects = (self.story_objects + self.story_objects_due)[:STORY_OBJECT_ROW]
            self.story_objects_due = []
        self.story_objects_speaker = speaker
        return list(self.story_objects)

    def align_location(self):
        """SHSUIDialog::animateLocationLayer: speaker type 1 aligns the location left, type 2 right; the
        narrator and named voices leave it where it is. A pinned pan mode (yield 97) overrides the speaker."""
        panel = self.panel
        side = {1: 1, 2: 3}.get(panel.presentation_mode)
        if side is None:
            return
        mode = side if panel.location_follow else panel.location_fixed
        if mode in (1, 2, 3):
            panel.location_align = mode

    def prepare_relationship(self, character: int, *, settled=False):
        """FUN_000ab048: snapshot and write UI caches once per NPC dialogue."""
        if character <= 0:
            return None
        owned = lambda key: self.numbers.get(self.number_key(character, key), 0)
        value = owned(407)  # 0x197 in FUN_000ab048 and FUN_000a90f0.
        heart, skull, smile = GAMES[self.game_key].RELATIONSHIP_ASSETS
        asset = (-1 if owned(629) == 1 else skull if value < 0 else
                 heart if character == self.numbers.get(self.number_key(0, 601), 0) else smile)
        count = {-3: 3, -2: 2, -1: 1, 0: 1, 1: 2, 2: 3}.get(value, 4)
        change = RelationshipChange(character, asset, count,
                                    asset if settled else signed16(owned(3000)),
                                    count if settled else owned(3001))
        change.validate()
        self.numbers[self.number_key(character, 3000)] = asset
        self.numbers[self.number_key(character, 3001)] = count
        sound = change.sound if self.badge_sounds is None else badge_sound(change, self.badge_sounds)
        if not settled and sound is not None:
            self.request_sound(sound)
        return change

    def _alert_for(self, post) -> None:
        """A continuation of the post whose alert is still showing extends that alert; otherwise it alerts."""
        toast = self.faceplace_toast
        if (toast is not None and toast.message.kind == post.kind and toast.message.text == post.text
                and toast.message.from_id == post.from_id):
            toast.message = post
        else:
            self.faceplace_toast = FaceplaceToast(post)

    def shs11_tutorial_due(self, flag, kind):
        """Whether an SHS '11 game opening now shows its tutorial: `shs11_games`' note."""
        seen = self.shs11_seen_this_run
        due = kind not in seen if seen is not None else not getattr(self, flag)
        setattr(self, flag, True)
        return due

    def read_text(self, vm: KiwiVM, reference: int) -> str:
        """FUN_0009f420/0009f258: packed text or a runtime string slot."""
        reference = signed16(reference)
        if reference == -1:
            return ''
        if reference >= 0x7FF5:
            return self.dynamic_strings[reference - 0x7FF5]
        chars = bytearray()
        for address in range(reference, 0x7FF5):
            word = vm.read_word(address) & 0xFFFF
            for byte in (word >> 8, word & 0xFF):
                if byte == 0:
                    return chars.decode('latin-1')
                chars.append(byte)
        raise VMError(f'unterminated text at data word {reference}')

    def translation(self, language=None):
        """shshd-runtime: the DSiWare add-on's translation this episode shows (`translation_source`, dsi.Translation): in
        the HD presentation only (owner, 2026-11-15: SD's bitmap fonts have no accents), for `language` or the one picked.
        A language asked for by name is given with any build: a save made with the HD one may be loaded without it."""
        source = self.translation_source
        found = None if source is None or language is None and self.hd_version is None else source(language)
        if found is None or not hasattr(found, 'view'):
            return found
        # The episode's one table, read through this engine's own view: which line came last is this copy of the story's,
        # not a preview's (Choice Hints, unseen counts, Skip Ahead run copies ahead on the same resources).
        views = self.__dict__.setdefault('_translation_views', {})
        view = views.get(found.language)
        if view is None or view.table is not found.table:
            view = views[found.language] = found.view()
        return view

    def _made_fix(self, text):
        """A line the script made from corrected parts (`made_fixes`) shown corrected, a thought's or an emphasised
        line's inside the wrapping the engine adds (story_corrections.WRAPS); else `text`."""
        from .story_corrections import WRAPS
        fixes = self.made_fixes
        if text in fixes:
            return fixes[text]
        if len(text) > 2 and (text[0], text[-1]) in WRAPS and text[1:-1] in fixes:
            return text[0] + fixes[text[1:-1]] + text[-1]
        return text

    def _twin(self, text):
        """Story Corrections: `text` as the layer has it, a listed line's fix or a made line's twin; else `text`."""
        fixes = self.__dict__.get('made_fixes')
        if fixes and text in fixes:
            return fixes[text]
        from .story_corrections import apply_edits, digest
        edits = self.correction_table.get(digest(text))
        return apply_edits(text, edits) if edits else text

    def _remember_made(self, made, twin):
        """Story Corrections (L5, 2026-12-16): a line the script builds (a format filled in, a question joined to its
        answer) keeps the script's text, so the VM compares and stores it natively; one made from corrected parts is
        remembered with its corrected twin, which substitute shows while the switch is on. Not saved: a save keeps the
        line as shown, and a line made again after loading is remembered again."""
        if twin != made:
            fixes = self.__dict__.setdefault('made_fixes', {})
            if len(fixes) > 256:
                fixes.clear()
            fixes[made] = twin

    def shown_raw(self, text: str) -> str:
        """shshd-runtime: a text the game shows as the script has it (no names put in): in the language picked
        (translated_raw), else with Story Corrections' fix while the switch is on (a word game's banner and prompt,
        service 33's message page). An add-on story's input token is filled, as `substitute` fills it."""
        from .addon_help import story
        if self.translation() is None and self.corrections_on and self.correction_table:
            fixes = self.__dict__.get('made_fixes')
            if fixes and text in fixes:     # (a list the script joined from corrected words: BREW's word games, 2026-12-17)
                return story(fixes[text])
            from .story_corrections import correct
            return story(correct(self.correction_table, text))
        return story(self.translated_raw(text))

    def raw_forms(self, text: str) -> set:
        """Every way `shown_raw` can have shown `text` (a save keeps it as shown; the switch and the language can
        change before it's loaded), an add-on story's input words in every input's form (a catch game's Instructions page
        could not be loaded at all, `$[Tap]` shown as Click: the walks, 2026-12-29), in every language the story has."""
        from .addon_help import story_forms
        forms = {text} | {table.line(text, remember=False) for language in self._languages()
                          if (table := self.translation(language)) is not None}
        if self.correction_table:
            from .story_corrections import correct
            forms.add(correct(self.correction_table, text))
        return {shown for form in forms for shown in story_forms(form)}

    def translated_raw(self, text: str) -> str:
        """shshd-runtime: a script's raw text in the language picked, its tokens kept (a quiz's word lists, which its
        game reads unsubstituted)."""
        translation = self.translation()
        return text if translation is None else translation.line(text)

    def _languages(self):
        """Every language the story's lines can be shown in (its translations'), none for a story without."""
        from .dsi import LANGUAGES
        return () if self.translation_source is None else tuple(getattr(self.translation_source, 'languages', LANGUAGES))

    def shown_forms(self, text: str) -> set:
        """shshd-runtime: every way `text` can have been shown: as the game shows it, natively, and in each language the
        DSiWare add-on has (a save keeps the line as shown, and the language can change before it's loaded), with an
        add-on story's input words in every input's form (a save made with the mouse and loaded on a phone)."""
        from .addon_help import story_forms
        from .dsi import LANGUAGE_OFF
        forms = {self.substitute(text, display=False), self.substitute(text, inputs=False)}
        # (Story Corrections: a save made with it on loads with it off, and back; it also names a $KEY no episode stored)
        if self.correction_table or '$' in text:
            forms.add(self.substitute(text, corrected=not self.corrections_on, inputs=False))
        if self.translation_source is not None:
            forms |= {self.substitute(text, language=language, remember=False, inputs=False)
                      for language in (LANGUAGE_OFF, *self._languages())}
        return {shown for form in forms for shown in story_forms(form)}

    # shshd-runtime: {key a story uses: key the shared names table keeps it under} (presentation `name_keys`; the BREW '07
    # stories' `$USR` as `$USR_M` / `$USR_F`, owner 2026-11-18). Set by the session for its episode; not part of a save.
    name_keys = {}
    # shshd-runtime: {name: picture bank} for a pack's named things that have a picture where a story gives them one (the
    # profile's TRANSLATED_OBJECT_PORTRAITS; Session sets it); a named line under that name shows it.
    object_portraits = {}
    narration_portrait = False      # shshd-runtime: narrator lines show the narrator's portrait (presentation narration_portrait)
    # shshd-runtime (Story Corrections, ROADMAP 3.61; story_corrections.py): the episode's fixes, {line digest: edits}, and
    # whether they're shown (Options -> Reading). Set by the session for its episode; not part of a save.
    correction_table = {}
    corrections_on = True
    # ...and its player-switch fixes (story_corrections.SWITCHES): {(script, call pc): player or None}, {line digest:
    # player}; `script_scene` is the script the session is running, for the first.
    player_calls = {}
    player_lines = {}
    script_scene = -1
    nr_arena_at = None                      # Not saved: where the story asked for the New Rules arena game (replays.py)

    def name_key(self, key: str) -> str:
        """The names table's key for a name the story calls `key` (name_keys), and that key's first value: the name the
        table held under `key`, so a name typed before the split carries on under both (owner, 2026-11-18)."""
        other = self.name_keys.get(key)
        if other is None:
            return key
        if other not in self.strings and self.strings.get(key):
            self.strings[other] = self.strings[key]
        return other

    def substitute(self, text: str, *, display=True, language=None, remember=True, corrected=None,
                   inputs=True) -> str:
        """FUN_00096c9c; retain cycle checks for unsupported replacement loops. Everything shown on screen passes
        through here (scripts compare and store raw text through `read_text`), so a game's DISPLAY_CHARACTERS apply
        last, and only to what is shown (`display=False` gives the native result). shshd-runtime: what's shown is first
        put in the language picked for the DSiWare add-on's stories (`translation`), its tokens kept; a default name
        token takes that language's name. Story Corrections' fixes for the episode apply first, to a shown line in English
        (`corrected`: whether they do, else as the switch says). An add-on story's input token, `$[Tap|Click|Press A]`, is
        filled for the input in use (addon_help.story) in what's shown only (`inputs=False` keeps it, for shown_forms)."""
        translation = self.translation(language) if display else None
        fixing = (translation is None and display and (self.corrections_on if corrected is None else corrected)
                  and bool(self.correction_table))
        if translation is not None:
            text = translation.line(text, remember=remember)
        elif fixing:
            from .story_corrections import correct
            fixed = correct(self.correction_table, text)
            if fixed == text and self.__dict__.get('made_fixes'):
                fixed = self._made_fix(text)
            text = fixed
        aliases = self.name_keys
        for key, other in aliases.items():          # a name kept under another key (name_key): shown from that one
            if key in text:
                text = re.sub(re.escape(key) + r'(?![A-Za-z0-9_])', lambda _m, other=other: other, text)
        seen = set()
        for _ in range(100):
            if text in seen:
                raise VMError('cyclic text substitution')
            seen.add(text)
            changed = False
            # shshd-runtime: the longer of two keys first, where one begins the other (the one table is the whole
            # install's: a date night's $HSS_DATE, kept there, turned High School Story's later $HSS_DATE1_... into
            # "Julian1_..."; 2026-12-05). Keys begin with '$', so one is inside another only as its start: any other
            # order is the table's own, as natively.
            for key, value in sorted(self.strings.items(), key=lambda item: -len(item[0])):
                if key and key in text and key not in aliases:
                    if translation is not None:
                        value = translation.token(key, value)
                    elif fixing:
                        # (Story Corrections: a listed line the script keeps under a name and shows through its token,
                        # This Friday Night's essay; L5, 2026-12-16)
                        value = self._twin(value)
                    if key in value:
                        raise VMError(f'self-referencing text substitution {key!r}')
                    # shshd-runtime (audit VM-03, 2026-12-28): two names made of several of each other are a new, longer
                    # text each round, which the check for a repeat never sees: it filled the memory.
                    if len(text) + text.count(key) * (len(value) - len(key)) > MAX_TEXT:
                        raise VMError('text substitution too long')
                    text = text.replace(key, value)
                    changed = True
            if not changed:
                if display:
                    if '$' in text and translation is None and (self.corrections_on if corrected is None else corrected):
                        # shshd-runtime (Story Corrections; ROADMAP 3.86): a name shown before any episode stored it
                        for key, name in getattr(GAMES[self.game_key], 'NAME_DEFAULTS', {}).items():
                            if key in text:
                                text = re.sub(re.escape(key) + r'(?![A-Za-z0-9_])', name, text)
                    if inputs and '$[' in text:     # (an add-on story's input words, addon_help.story; ROADMAP 3.72)
                        from .addon_help import story
                        text = story(text)
                    for character, shown in getattr(GAMES[self.game_key], 'DISPLAY_CHARACTERS', {}).items():
                        text = text.replace(character, shown)
                return text
        raise VMError('text substitution limit exceeded')

    def _arena_text(self, vm: KiwiVM, reference: int) -> str:
        """A line New Rules' arena shows, with the minigame library's phone keys in this player's words."""
        from .addon_help import library_line
        return library_line(self.resolve_text(vm, reference))

    def resolve_text(self, vm: KiwiVM, reference: int) -> str:
        """FUN_0009f9fc/00096c9c applies stored text substitutions repeatedly."""
        return self.substitute(self.read_text(vm, reference))

    def native_text(self, vm: KiwiVM, reference: int) -> str:
        """shshd-runtime: a text as the story has it, names put in: not in a picked language, nor with the game's
        DISPLAY_CHARACTERS. A choice keeps its answers so too (`native_options`), which key them in the read-lines record
        (Session.option_key): the count of an episode's answers is made from its scripts, so an answer picked in Italian
        or with a curly quote matched none (2026-12-11)."""
        return self.substitute(self.read_text(vm, reference), display=False)

    def title_details(self, vm: KiwiVM, args):
        # 0009fa3c does not dereference a negative title. Its Android
        # promotional branch is separate from the title card itself.
        return dict(title='' if args[0] < 0 else self.resolve_text(vm, args[0]),
                    subtitle=self.resolve_text(vm, args[1]), asset_id=args[2], flag=args[3])

    @staticmethod
    def write_text(vm: KiwiVM, address: int, text: str):
        """FUN_00056b78: complete packed words, including NUL and zero padding."""
        # (shshd-runtime: a text from outside the script, as a translation's, may hold a character the VM's bytes can't)
        data = latin1(text.split('\0', 1)[0]).encode('latin-1') + b'\0'
        if len(data) % 2:
            data += b'\0'
        addresses = [signed16(address + i) for i in range(len(data) // 2)]
        if any(not (0 <= a < len(vm.data) or vm.stack_base <= a < 0x7ff5) for a in addresses):
            raise VMError('Packed string destination exceeds writable VM memory')
        for offset, destination in enumerate(addresses):
            vm.write_word(destination, int.from_bytes(data[offset * 2:offset * 2 + 2], 'big'))

    @staticmethod
    def _format_name(text: str) -> str:
        # Case 49 changes case at spaces, preserving $VARIABLE tokens.
        if text.startswith('$'):
            return text
        result = []
        first = True
        for char in text:
            byte = ord(char)
            if byte == 0x20:
                first = True
            else:
                if first and (0x61 <= byte <= 0x7A or 0xE0 <= byte <= 0xFC):
                    byte -= 0x20
                elif not first and (0x41 <= byte <= 0x5A or 0xC0 <= byte <= 0xDC):
                    byte += 0x20
                first = False
            result.append(chr(byte))
        return ''.join(result)

    def _nr_arena_service(self, vm, request, y, args, need, at_least, complete):
        """New Rules' arena and the New Rules services its minigame library calls (NR_ARENA_SERVICES), as New Rules'
        engine answers them. The frame wait, the menu and the info box wait for the session. Its text takes the
        stored substitutions ($keys), as New Rules' own strings do (class_6.method_268)."""
        arena = self.nr_arena
        if y == 200:                                            # 50: open (margins, show the score)
            need(2)
            self.nr_arena = NRArena.opened(args[0] != 0, args[1] != 0)
            return EngineAction('arena_entrance', request, False)       # the script waits out the entrance
        if y == 208:                                            # 29: wait one frame
            need(0)
            return EngineAction('arena_frame', request, False)
        if y == 209:                                            # 5: format into a string slot
            at_least(2)
            return complete('format_string', self._nr_format(vm, args))
        if y == 210:                                            # 9: a menu over the panel; waits for the answer
            need(3)
            options = [option for option in self._arena_text(vm, args[1]).split('|')]
            return EngineAction('arena_menu', request, False, dict(
                title=self._arena_text(vm, args[0]), options=options, selected=max(0, args[2])))
        if y == 211:                                            # 10: an info box over the panel; waits for OK
            need(1)
            if arena is not None:
                arena.open_info()                               # its hourglass and OK's hold (nr_arena.INFO_*)
            return EngineAction('arena_info', request, False, dict(text=self._arena_text(vm, args[0])))
        if y == 212:                                            # 32: the build query
            need(1)
            return complete('query_build', NR_BUILD.get(args[0], 0), selector=args[0])
        if y == 213:                                            # this player's: play the arena game, or skip it
            need(0)
            self.nr_arena_at = request.pc
            if not self.nr_arena_skip:
                return complete('arena_play', -1)
            return EngineAction('arena_skip', request, False)
        if arena is None:
            raise VMError(f'New Rules arena service {y} without an open arena')
        if y == 201:                                            # 51: a label
            need(2)
            arena.set_label(args[0], None if args[1] == -1 else self._arena_text(vm, args[1]))
            return complete('nr_arena_label')
        if y == 203:                                            # 53: read a property
            need(1)
            return complete('nr_arena_get', signed16(arena.get(args[0])))
        if y == 204:                                            # 54: a slot's item
            need(1)
            return complete('nr_arena_get', signed16(arena.item(args[0])))
        if y == 205:                                            # 55: put an item in a slot
            need(2)
            if arena.item_kind == 3 and args[1] >= 0:
                arena.set_text_item(args[0], self._arena_text(vm, args[1]))
            else:
                arena.set_item(args[0], args[1])
            return complete('nr_arena_item')
        # 52 (the selected slot), 56 (three values) and 57 (one value): set a property.
        if y == 202:
            need(2)
            slot, prop, values = -10, args[0], (args[1], -1, -1)
        elif y == 206:
            at_least(3)
            slot, prop = args[0], args[1]
            values = tuple(args[2 + i] if 2 + i < len(args) else -1 for i in range(3))
        else:
            need(3)
            slot, prop, values = args[0], args[1], (args[2], -1, -1)
        text = None
        if prop in (762, 763):
            text = self._arena_text(vm, values[0]) if values[0] != -1 else ''
        elif prop == 747 and values[2] != -1:
            text = self._arena_text(vm, values[2])
        closed = arena.set(slot, prop, *values, text=text)
        for asset in arena.sounds:                      # the panel's own (time's up)
            self.request_sound(asset)
        arena.sounds.clear()
        if closed:
            arena.exit_ms = 0                   # New Rules' exit plays before the script goes on (nr_arena.py)
            return EngineAction('arena_exit', request, False)
        return complete('nr_arena_set', prop=prop)

    def _nr_format(self, vm, args):
        """New Rules' 5: ([-k], format, values...) formats into string slot k-1 (slot 0 without a selector) and returns
        its handle (0x7FF5 + slot), with %d, %s and %c."""
        slot, at = (-args[0] - 1, 1) if args[0] < 0 else (0, 0)
        if not 0 <= slot < len(self.dynamic_strings) - 1:
            raise VMError('Formatting destination is outside the string slots')
        pattern, position, argument, out = self.read_text(vm, args[at]), 0, at + 1, ''
        while position < len(pattern):
            char = pattern[position]
            if char == '%' and position + 1 < len(pattern) and pattern[position + 1] in 'cds' and argument < len(args):
                spec, value = pattern[position + 1], args[argument]
                char = (self.read_text(vm, value) if spec == 's' else str(signed16(value))
                        if spec == 'd' else chr(value & 0xff))
                position += 1
                argument += 1
            out += char
            position += 1
        self.dynamic_strings[slot] = out
        return 0x7FF5 + slot

    def dispatch(self, vm: KiwiVM, *, resource_exists=None, dialogue_override=None) -> EngineAction:
        request = vm.pending
        if request is None or request.kind != StopKind.YIELD:
            raise VMError('engine dispatch requires a pending yield')
        y, args = request.yield_id, request.args
        if GAMES[self.game_key].DISPATCH is not None:
            action = GAMES[self.game_key].DISPATCH(self, vm, resource_exists=resource_exists)
            if action is not None:
                return action
        if self.game_key != 'shs' and y in SHS_HD_YIELDS:
            return EngineAction('unhandled_yield', request, False)

        def need(count):
            if len(args) != count:
                raise VMError(f'yield {y} at pc {request.pc}: expected {count} arguments, got {len(args)}')

        def at_least(count):
            if len(args) < count:
                raise VMError(f'yield {y} at pc {request.pc}: needs at least {count} arguments')

        def complete(action_name, result=0, **details):
            vm.resume(result)
            return EngineAction(action_name, request, True, dict(result=result, **details))

        if y in (7, 63):
            # Both cases enter 0007e614 without reading any arguments. The
            # native scene destroys its VMs; there is no script continuation.
            # Retain this final frame for diagnostics/save validation, never
            # as a callback that could run the following instruction.
            self.close_episode()
            return EngineAction('episode_exit', request, False)
        if y == 0:
            at_least(1)
            slot, format_at = (1 - args[0], 1) if args[0] < 0 else (0, 0)
            if not 0 <= slot < len(self.dynamic_strings):
                raise VMError('Formatting destination is outside the native string slots')
            at_least(format_at + 1)
            pattern = self.read_text(vm, args[format_at])  # Copy before clearing aliased scratch slot 10.
            translation = self.translation()
            shown = (lambda text: text) if translation is None else (lambda text: translation.line(text, remember=False))
            # shshd-runtime: the format and the texts it takes in the language picked, so the line it makes is too
            # (SHS '11's Italian: "%s has %d dollars!", a shop's "%s ($%d).")
            pattern = shown(pattern)

            def formatted(pattern, live=False, fix=lambda text: text):
                # (`live`: made in slot 10 as it goes, as natively: a `%s` of that slot reads what is made so far;
                # `fix`: the texts it takes as Story Corrections has them, for the line's corrected twin)
                out, position, argument = '', 0, format_at + 1
                while position < len(pattern):
                    char = pattern[position]
                    if char == '%' and position + 1 < len(pattern) and pattern[position + 1] in 'cds':
                        at_least(argument + 1)
                        spec, value = pattern[position + 1], args[argument]
                        char = (fix(shown(self.read_text(vm, value))) if spec == 's' else str(signed16(value))
                                if spec == 'd' else chr(value & 0xff))
                        position += 1
                        argument += 1
                    out += char
                    if live:
                        self.dynamic_strings[10] = out
                    position += 1
                if self.choose_articles:
                    # shshd-runtime: as service 22's, for an episode made in the Creator, whose `{placeholders}` format
                    # here (presentation `word_forms`; owner, 2026-11-09).
                    out = choose_plurals(choose_articles(out))
                return out
            self.dynamic_strings[10] = ''
            made = formatted(pattern, live=True)
            if translation is None and self.correction_table:
                # shshd-runtime (Story Corrections): "...out of 100 Points..." shown corrected once filled in
                # (_remember_made); the slot read live while it's made is read again here for the twin
                self.dynamic_strings[10] = made
                self._remember_made(made, formatted(self._twin(pattern), fix=self._twin))
            self.dynamic_strings[10] = made
            self.dynamic_strings[slot] = self.dynamic_strings[10]
            return complete('format_string', 0x7ff5 + slot, slot=slot)
        if y in (50, 51):
            need(4 if y == 50 else 3)
            owner, key, bit = args[:3]
            table, address = self.number_table(owner, key)
            value = table.get(address, 0)
            shift = bit & 0xff  # ARM register-shift amount, not modulo 32.
            if y == 51:
                return complete('get_number_bit', (value >> shift) & 1, owner=owner, key=key, bit=bit)
            mask = (1 << shift) if shift < 32 else 0
            value = (value | mask) if args[3] == 1 else (value & ~mask)
            value &= 0xffffffff
            table[address] = value - 0x100000000 if value & 0x80000000 else value
            return complete('set_number_bit', owner=owner, key=key, bit=bit, value=args[3])
        if y in (44, 54, 52):
            need(3 if y == 52 else 2)
            owner, key, value = args if y == 52 else (0, *args)
            table, address = self.number_table(owner, key)
            table[address] = value
            return complete('set_number', owner=owner, key=key, value=value)
        if y in (45, 55, 53):
            need(2 if y == 53 else 1)
            owner, key = args if y == 53 else (0, args[0])
            table, address = self.number_table(owner, key)
            result = table.get(address, 0)
            return complete('get_number', result, owner=owner, key=key)
        if y == 46:
            need(2)
            key, value = (self.read_text(vm, ref) for ref in args)
            key = self.name_key(key)
            self.strings[key] = value
            return complete('set_string', key=key, value=value)
        if y == 47:
            need(3)
            slot = ~args[2]
            if not 0 <= slot < len(self.dynamic_strings):
                raise VMError(f'yield 47: invalid string slot selector {args[2]}')
            key = self.name_key(self.read_text(vm, args[0]))
            value = self.strings.get(key, '')
            if not value:
                value = self.read_text(vm, args[1])
                self.strings[key] = value
            self.dynamic_strings[slot] = value
            return complete('get_string_with_default', 0x7FF5 + slot,
                            key=key, value=value, slot=slot)
        if y in (49, 64):
            need(3 if y == 49 else 2)
            name = self.read_text(vm, args[1])
            if y == 49 and args[2]:
                name = self._format_name(name)
            self.character_names[args[0]] = name
            return complete('set_character_name', character_id=args[0], name=name)
        if y == 72:
            need(2)
            self.character_art_bases[args[0]] = args[1]
            base = args[1]
            self.character_art_variants[args[0]] = [
                base + n if base > 0 and resource_exists and resource_exists(base + n) else base
                for n in range(5)]
            return complete('set_character_art_base', character_id=args[0], asset_id=args[1])
        if y == 73:
            need(1)
            # Real HD Football Star bytecode calls this on a character with
            # no prior yield-72 (confirmed live: byte-identical to Android's
            # script through this point, then diverges -- Android calls a
            # subroutine here that HD's compiled script doesn't, going
            # straight to this yield instead). Native's own entity table is
            # zero-initialized storage, not a sentinel/error path, so an
            # unset character's base portrait reads as 0 -- raising here
            # was an untested assumption from Android-only evidence.
            return complete('get_character_art_base', self.character_art_bases.get(args[0], 0))
        if y == 5:
            need(2)
            byte = args[1] & 255
            self.character_expressions[args[0]] = byte - 256 if byte > 127 else byte
            return complete('set_character_expression')
        if y == 39:
            # FUN_000a7cd0 marks panel 3 for removal; no arguments are read
            # and no UI callback is requested. Retire its presentation state.
            #
            # Real device correction: resetting to a fully blank PanelState()
            # also discarded background_id, whose own dataclass default is
            # -1 -- confirmed live, this is the real cause of the black
            # background seen immediately after the football minigame (whose
            # script closes the dialogue panel via this yield right before
            # entering it): the scene background is conceptually a separate
            # layer from the closing text-box widget, not something a script
            # would expect a bare panel-close to erase; the very next
            # dialogue lines after football rendered as -1 (blank) for
            # several steps until an explicit yield 35 set a new background.
            self.panel = PanelState(background_id=self.panel.background_id)
            self.clear_dialogue()
            self.next_dialogue_notice, self.notice, self.notice_ms, self.notice_mode = '', '', 0, 0
            return complete('close_dialogue_panel')
        if y in (11, 34, 35, 86):
            at_least(4 if y == 35 else 3 if y == 86 else 2)
            base, variant = (args[2], args[1]) if y == 35 else ((args[0], args[1]) if y == 86 else (args[1], args[0]))
            # Real device correction: this only special-cased base == -2 as
            # "keep the current background," so base == -1 fell through and
            # got written as panel.background_id literally -- rendering as a
            # blank/black background (confirmed live: the real dialogue line
            # immediately after the football minigame, whose script sets
            # base=-1 right beforehand, rendered solid black instead of
            # showing the story scene that was on screen already). The
            # sibling KiWi engine's own native disassembly (see reference/
            # codkiwi-main's KIWI_CALL_REFERENCE.txt, "Locations": "GameModel
            # ::setLocationImageID returns without change for negative base")
            # confirms this is a KEEP sentinel for *any* negative base, not
            # just -2 specifically.
            if base >= 0:
                candidate = base + variant if variant in (1, 2) else base
                self.panel.background_id = candidate if not resource_exists or resource_exists(candidate) else base
                # 000a92f4 replaces the node even when its ID is unchanged.
                self.background_pan.center()
            if y == 35:
                self.panel.character_id, self.panel.expression = args[0], max(0, args[3])
                self.panel.presentation_mode, _, _ = self.dialogue_presentation(
                    self.panel.character_id, self.panel.expression)
            self.background_pan.dialogue(self.panel.presentation_mode)
            return complete('set_background', asset_id=self.panel.background_id)
        if y == 97:
            # SHSScript::syscall case 0x61: GameModel::setLocationPan(args[0] != 0, args[1]); Android's
            # 0007b790 (background.BackgroundPan) is the same request. HD's frame pans by location_align
            # (location_pan.py); the 320-unit Android/iPhone frame by background_pan.
            at_least(2)
            self.panel.location_follow, self.panel.location_fixed = args[0] != 0, args[1]
            if args[1] in (1, 2, 3):
                self.panel.location_align = args[1]
            self.background_pan.configure(args[0] != 0, args[1])
            return complete('set_background_pan', automatic=self.background_pan.automatic,
                            alignment=self.background_pan.alignment)
        if y == 16:
            need(1)
            self.scene_value = args[0]
            return complete('set_scene_value', value=args[0])
        if y in (74, 75):
            need(1)
            value = args[0]
            if y == 74 and self.corrections_on and (self.script_scene, request.pc) in self.player_calls:
                value = self.player_calls[self.script_scene, request.pc]     # (Story Corrections' switch fix)
                if value is None:
                    return complete('set_ui_default', slot=y, value=self.ui_defaults.get(y, -1), skipped=True)
            self.ui_defaults[y] = value
            return complete('set_ui_default', slot=y, value=value)
        if y == 10:
            need(2)
            self.scheduled_scripts.append((args[0], args[1] != 0))
            return complete('schedule_script', file_id=args[0], flag=args[1] != 0)
        if y == 81:
            need(1)
            self.audio_stopped = True
            self.music_id = -1
            # SHSSoundManager::stopMusic(short, true) (SHS HD case 0x51 -> 00053424, CoD 1.4.7 00046a10 / 1.3.4 00042d70):
            # 0 stops at once, 0xffff means 1000 ms and any other value is the fade in ms (-[SHSSound setFadeTime:]
            # divides it by 1000.0). Another negative short ends before it starts, so its first tick stops it; at once here. SHS
            # Android's 000a3260 ignores the argument, so SHS without its HD build stops at once.
            fade = args[0] & 0xffff
            fades = self.game_key == 'cod' or self.hd_version is not None
            self.music_stop_ms = (1000 if fade == 0xffff else fade if fade < 0x8000 else 0) if fades else 0
            self.music_serial += 1
            self.music_playback = None
            return complete('stop_audio', fade_ms=self.music_stop_ms)
        if y == 82:
            need(0)
            # FUN_000a3040 requests 1000ms from the optional vibrator, only
            # when present and enabled. The iPhone host uses its native
            # system vibration alert; the desktop plays a buzz in its place (vibration.py, PR #10).
            self.vibration_serial += 1
            return complete('vibrate', duration_ms=1000)
        if y in (79, 80):
            need(1 if y == 79 else 2)
            if y == 80 or args[0] in GAMES[self.game_key].MUSIC_RANGE:
                self.music_id = args[0]
                self.music_flag = bool(args[1]) if y == 80 else False
                self.music_stop_ms = 0
                self.music_serial += 1
                self.music_playback = None
                self.audio_stopped = False
            elif args[0] not in HINT_MARK_SOUNDS:
                self.request_sound(args[0])
            return complete('request_audio', asset_id=args[0])
        if y == 18:  # Explicit default/no-op in this Android dispatcher.
            need(0)
            return complete('native_noop')
        if y in (6, 61):
            # getEntityName(entity) copied into VM memory at args[1]; case 6 (which prints a "not supposed to be
            # using" warning natively) also takes a negative destination as a host-string slot.
            need(2)
            name = self.character_names.get(args[0], '') if 0 <= args[0] < 200 else ''
            if y == 6 and args[1] < 0:
                slot = ~args[1]
                if not 0 <= slot < len(self.dynamic_strings):
                    raise VMError(f'yield 6: invalid string slot selector {args[1]}')
                self.dynamic_strings[slot] = name
                return complete('get_entity_name', 0x7ff5 + slot, entity=args[0])
            self.write_text(vm, args[1], name)
            return complete('get_entity_name', entity=args[0])
        if y == 22:
            # my_sprintf(destination, format, values...): only %s and %d are formats (%s reads a text, %d the
            # signed value); any other `%x` drops the percent sign and keeps x. An empty format writes nothing.
            at_least(2)
            pattern = self.read_text(vm, args[1])
            translation = self.translation()
            shown = (lambda text: text) if translation is None else (lambda text: translation.line(text, remember=False))
            if pattern:
                # shshd-runtime: the format and its texts in the language picked, so the line it makes is too
                pattern = shown(pattern)

            def formatted(pattern, fix=lambda text: text):
                out, argument, keep_last, index = '', 2, True, 0
                while index < len(pattern) - 1:
                    char = pattern[index]
                    if char == '%':
                        following = pattern[index + 1]
                        keep_last = index != len(pattern) - 2
                        if following == 's':
                            at_least(argument + 1)
                            out += fix(shown(self.read_text(vm, args[argument])))
                            argument += 1
                            index += 1
                        elif following == 'd':
                            at_least(argument + 1)
                            out += str(signed16(args[argument]))
                            argument += 1
                            index += 1
                    else:
                        keep_last = True
                        out += char
                    index += 1
                if keep_last:
                    out += pattern[-1]
                if self.choose_articles:
                    out = choose_plurals(choose_articles(out))
                return out
            if pattern:
                out = formatted(pattern)
                if translation is None and self.correction_table:      # (Story Corrections: _remember_made)
                    self._remember_made(out, formatted(self._twin(pattern), fix=self._twin))
                self.write_text(vm, args[0], out)
            return complete('format_into_memory', destination=args[0])
        if y == 26:
            # my_atoi() parses a text but its result is never returned (the dispatcher's result stays the
            # "no result" sentinel), so the call has no effect.
            at_least(1)
            return complete('native_noop')
        if y == 30:
            # SHSEngine::playSound(id): a sound effect, immediately.
            need(1)
            self.sound_id = args[0]
            self.sound_ids = [args[0]]
            self.sound_serial += 1
            return complete('request_audio', asset_id=args[0])
        if y == 32:
            # GameModel::addMaster(id, ...): registers an image master; art is loaded on demand here.
            at_least(1)
            return complete('add_master')
        if y == 36:
            # Title of the top-most dialogue (no name replacement).
            need(1)
            self.panel.speaker = self.read_text(vm, args[0])
            return complete('set_dialogue_title', text=self.panel.speaker)
        if y == 37:
            # Text of the top-most dialogue, animated, and the script waits: the current speaker says it.
            need(1)
            panel = self.panel
            raw_text = self.read_text(vm, args[0])
            if panel.presentation_mode in (1, 2):
                character = panel.character_id
                icons = (self.status_icons if self.status_icons != [-1, -1] else
                         [signed16(self.numbers.get(self.number_key(character, 3000), -1)),
                          self.numbers.get(self.number_key(character, 3001), 1)])
                details = self.present_dialogue(character, panel.expression, raw_text, 0, status_icons=tuple(icons))
                self.status_icons = [-1, -1]
            elif panel.presentation_mode == 4:
                details = self.present_dialogue(self.ui_defaults.get(75, -1), 0, raw_text, 0)
            else:
                details = self.present_dialogue(-1, 0, raw_text, 0, speaker=panel.speaker)
            return EngineAction('dialogue', request, False, details)
        if y == 38:
            # SHSUIDialog::setStatusIcons(icon, count, animated = false, ...): the relationship icons the top
            # dialogue draws; kept as state, the relationship model still derives its own from properties.
            need(2)
            # Stored as (icon asset, icon count); the next service 37 shows them.
            self.status_icons = [signed16(args[0]), args[1]]
            return complete('set_status_icons')
        if y == 43:
            # setNameReplacement("$USR", text).
            need(1)
            key = self.name_key('$USR')
            self.strings[key] = self.read_text(vm, args[0])
            return complete('set_string', key=key, value=self.strings[key])
        if y in (56, 57, 58, 59):
            need({56: 3, 57: 3, 58: 2, 59: 3}[y])
            key = self.number_key(args[0], args[1])
            values = self.int_arrays.get(key)
            if y == 56:
                self.int_arrays.setdefault(key, []).append(signed16(args[2]))
                return complete('append_int_array')
            if y == 58:
                return complete('count_int_array', len(values) if values else 0)
            if not values or not 0 <= args[2] < len(values):
                # Native reads / removes through a null or out-of-range vector element; nothing sane to do.
                return complete('int_array_miss', 0)
            if y == 57:
                return complete('get_int_array', values[args[2]])
            del values[args[2]]
            return complete('remove_int_array')
        if y == 60:
            # getIndexOfRegisteredName: the first of the 200 entity names equal to the text, or -1.
            need(1)
            text = self.read_text(vm, args[0])
            index = next((i for i in range(200) if self.character_names.get(i, '') == text), -1)
            return complete('index_of_name', index)
        if y == 66:
            # Weighted random pick: the index whose cumulative weight first exceeds rand() % total.
            total = sum(signed16(weight) for weight in args)
            if total <= 0:
                return complete('weighted_random', max(0, len(args) - 1))
            roll, running = self.random.below(total), 0
            for index, weight in enumerate(args):
                running += signed16(weight)
                if running > roll:
                    return complete('weighted_random', index)
            return complete('weighted_random', len(args) - 1)
        if y in (83, 84):
            need(0)
            self.music_paused = y == 83
            return complete('pause_music' if y == 83 else 'resume_music')
        if y == 85:
            # GameModel::locationWipe() is an empty function in the HD build.
            return complete('native_noop')
        if y == 87:
            # Reads GameModel+0x260, which nothing but a save load ever writes: 0.
            return complete('native_noop')
        if y == 98:
            # SHSEngine::hideLoadingBar: dismisses a loading screen that is showing without waiting.
            if self.loading is not None and not self.loading.blocking:
                self.loading = None
            return complete('hide_loading_bar')
        if y in (104, 105):
            # Cases 0x68 / 0x69: addNode(type, three labels read without name replacement); exw not passed.
            need(4)
            texts = [self.read_text(vm, ref) for ref in args[1:4]]
            self.dt_add_node(args[0], texts[2], 0, pc=request.pc)
            return complete('dt_add_node')
        if y == 109:
            return complete('dt_update')
        if y == 110:
            return complete('dt_save')
        if y in NATIVE_DEFAULT_YIELDS:
            # These ids have no case in SHSScript::syscall's jump table: the native default returns 0 without
            # side effects, arguments consumed (see legacy/findings.md, "Script services").
            if y == 100 and args:
                # Episodes made for a later app open a link with it (the High School Story ads: the App Store
                # page), then end their script. HD 1.4.38 ignores it; the link is kept for the host to offer.
                try:
                    text = self.read_text(vm, args[0])
                except VMError:
                    text = ''
                if '://' in text:
                    self.store_link = text
            return complete('native_noop')
        if y == 111:
            # Case 0x6f: SHSDTView addBranchNode:condition:innerLabel:upperLabel:lowerLabel:exw: =
            # addNode(...) then the node's branch condition (`+0x1b4`). The three labels are script strings read
            # without name replacement (the model keeps only the lower one; the order of the three is assumed:
            # inner, upper, lower); exw is not passed at this call site (0 assumed).
            need(5)
            for ref in args[2:4]:
                self.read_text(vm, ref)
            node = self.dt_add_node(args[0], self.read_text(vm, args[4]), 0, pc=request.pc)
            node.condition = args[1]
            return complete('dt_add_node')
        if y == 112:
            # Case 0x70: addNode(0x4c8, "", "", "") -- a join node; `DTView.add_node` carries the story on from the
            # node that owns its ids when it repeats them (`find_prototype`), and the panel draws the merge.
            need(0)
            self.dt_add_node(0x4c8, '', 0, pc=request.pc)
            return complete('dt_add_node')
        if y == 99:
            need(1)
            # The supported release's FUN_00082adc is literally MOV R0,#0;
            # BX LR. The dispatcher takes its ordinary completion path.
            return complete('native_noop')
        if y == 88:
            need(1)
            self.next_dialogue_notice = self.resolve_text(vm, args[0])
            return complete('set_next_dialogue_notice', text=self.next_dialogue_notice)
        if y == 89:
            need(0)
            self.next_dialogue_wobble = True
            return complete('wobble_next_dialogue')
        if y == 90:
            need(2)
            text = self.resolve_text(vm, args[1]) if args[1] != -1 else ''
            if args[0] == -1:
                self.scene_badge = None
            else:
                previous = self.scene_badge
                badge = SceneBadge(args[0], text, previous.blue if previous else text == 'Free Time',
                                   previous.elapsed_ms if previous else 0)
                try:
                    badge.validate()
                except ValueError as error:         # (before it's stored: audit VM-09)
                    raise VMError(f'yield 90 at pc {request.pc}: {error}') from error
                self.scene_badge = badge
            return complete('set_scene_badge', asset_id=args[0], text=text)
        if y == 8:
            need(4)
            self.title_screen = TitleScreen()
            return EngineAction('presentation', request, False, self.title_details(vm, args))
        if y == 33:
            at_least(3)
            # 0009f420, not 0009f9fc: these two texts are NOT substituted. shshd-runtime: they are put in the language
            # picked (translated_raw, tokens kept), as a story's lines are: the '11 stories' closing page in Italian.
            panel = MessagePanel(self.shown_raw(self.read_text(vm, args[0])),
                                 self.shown_raw(self.read_text(vm, args[1])), args[2])
            panel.validate()
            self.message_panel = panel
            return EngineAction('message_panel', request, False)
        if y in (1, 2):
            need(8 if y == 1 else 6)
            title = self.resolve_text(vm, args[0])
            text = self.resolve_text(vm, args[2]) if y == 1 and args[2] >= 0 else ''
            if y == 1:
                options = self.resolve_text(vm, args[1]).split('|')
                native = self.native_text(vm, args[1]).split('|')
                # FUN_000b04b8 leaves a blank last field when it is whitespace.
                if options and not options[-1].strip():
                    options[-1] = ''
                if self.brew_menus and len(options) > 1 and all(ord(c) <= 0x20 for c in options[-1]):
                    options.pop()                       # shshd-runtime: BREW's menus (Fall '06's math answers end in `|`)
                if self.skip_blank_options and len(native) >= len(options):
                    kept = [k for k, option in enumerate(options) if option.strip()]
                    options, native = [options[k] for k in kept], [native[k] for k in kept]
                character = self.ui_defaults.get(74, -1) if args[5] == -2 else args[5]
                extra = dict(native_options=native[:len(options)]) if len(native) >= len(options) else {}
                return EngineAction('choice', request, False, dict(
                    title=title, text=text, options=options, values=list(range(len(options))),
                    enabled=[True] * len(options), timeout_ms=max(0, args[3]),
                    timeout_result=args[4], character_id=character, portrait_mode=args[7], **extra,
                ))
            self.choice_builder = dict(title=title, text=self.resolve_text(vm, args[1]),
                                       options=[], values=[], enabled=[], timeout_ms=max(0, args[2]),
                                       timeout_result=args[3], character_id=args[4], portrait_mode=args[5])
            return complete('begin_choice')
        if y == 78:
            need(3)
            text, count, address = args
            layout = (self.picker_layouts or {}).get(count)
            if layout is None and not 1 <= count <= 5:
                raise VMError('Character selection requires 1 to 5 character IDs')
            characters = [signed16(vm.read_word(address + i)) for i in range(count)]
            prompt = self.resolve_text(vm, text)
            self.character_picker = CharacterPicker.start(characters, *(() if layout is None else (layout,)))
            return EngineAction('character_picker', request, False, dict(text=prompt))
        if y == 71:
            need(8)
            good, bad = (pipe_list(self.shown_raw(self.read_text(vm, ref))) for ref in args[2:4])
            three = self.three_word_games and len(good) + len(bad) == 3 and bool(good) and bool(bad)   # shshd-runtime: BREW's menus of three
            if (len(good) < 2 or len(bad) < 2) and not three or args[4] <= 0:
                return EngineAction('unhandled_yield', request, False, dict(
                    reason='Unsupported word-game lists or nonpositive duration'))
            game = WordGame(good, bad, args[4], args[7], args[4], args[7])
            if self.hd_version is not None or GAMES[self.game_key].IOS_ACTION_MENU:
                # The HD build's own pacing (WordGame.hd); its first labels fly on with input open. CoD's iOS
                # SHSUIMenu quiz is the same code (cod/profile.py, IOS_ACTION_MENU).
                game.hd, game.entry_ms = True, 0
            game.deal(self.random48)
            self.word_game = game
            # args[0] is a real category banner ("Snacks!", "Concentrate!", "Bonfire!", ...), confirmed by
            # statically decoding real host_call(71, ...) sites in an imported episode's own compiled bytecode
            # (Football_Star.exp's "Get Snacks" scene: args[0]='Snacks!', args[1]='Pick sweet foods!') -- not a
            # discarded argument, despite an earlier, unverified assumption to that effect. `ChoiceLayout.page()`
            # already lays this out at the portrait-adjacent banner position in the decorative PajamaHip title
            # font for every choice type, title included; a word_game choice just never supplied one before.
            return EngineAction('word_game', request, False, dict(
                title=self.shown_raw(self.read_text(vm, args[0])), text=self.shown_raw(self.read_text(vm, args[1])),
                character_id=args[5], portrait_mode=args[6]))
        if y in NR_ARENA_SERVICES:
            return self._nr_arena_service(vm, request, y, args, need, at_least, complete)
        if y == X360_SLOT:                                      # asked for only where service 70 said it plays
            need(0)
            self.x360_slot = SlotMachine()
            return EngineAction('x360_slot', request, False)
        if y == X360_LEASH:                                     # (likewise)
            need(0)
            self.x360_leash = LeashGame(swap_ms=(2 + self.random.below(4)) * 1000)      # math.random(2,5)
            return EngineAction('x360_leash', request, False)
        if y == X360_PUZZLE:                                    # (likewise)
            need(0)
            self.x360_puzzle = JewelPuzzle.dealt(self.random)
            return EngineAction('x360_puzzle', request, False)
        if y == CUTSCENE:                                       # (likewise); the session reads its spec (`args[0]`)
            need(1)
            return EngineAction('cutscene', request, False, dict(spec=args[0]))
        if y == X360_DISS:                                      # (likewise), its argument: show its tutorial first
            need(1)
            self.x360_diss = DissPractice.opened(bool(args[0]))
            return EngineAction('x360_diss', request, False)
        if y == X360_BATTLE:                                    # (likewise): tutorial, bonus, rounds, their table
            need(4)
            rounds = [[self.read_text(vm, vm.read_word(args[3] + 5 * k + i)) for i in range(5)] for k in range(args[2])]
            try:
                self.x360_battle = DissBattle.opened(rounds, bonus=max(0, min(10, args[1])), tutorial=bool(args[0]))
            except ValueError as error:
                return EngineAction('unhandled_yield', request, False, dict(reason=str(error)))
            return EngineAction('x360_battle', request, False)
        if y == SHS11_MEMORY:                                   # (likewise): seconds, target, rounds, their table, the player
            need(5)
            rounds = []
            translation = self.translation()
            for k in range(args[2]):
                cue, word, *numbers = [vm.read_word(args[3] + ROUND_WORDS * k + i) for i in range(ROUND_WORDS)]
                word = self.read_text(vm, word)
                if translation is not None:
                    # shshd-runtime: the word in the language shown (SHS '11's Italian Memory has words of its own: ELFO)
                    found = translation.words.get(word.lower(), {}).get(translation.language)
                    word = found.upper() if found else word
                rounds.append([self.resolve_text(vm, cue), word, *numbers])
            try:
                self.shs11_memory = MemoryGame.checked(
                    rounds, args[0], args[1], tutorial=self.shs11_tutorial_due('shs11_tutorial_seen', MemoryGame.KIND))
            except ValueError as error:
                return EngineAction('unhandled_yield', request, False, dict(reason=str(error)))
            return EngineAction('shs11_memory', request, False, _shs11_details(args[4]))
        if y == SHS11_REFLEX:                                   # (likewise)
            need(5)
            rounds = [[signed16(vm.read_word(args[3] + REFLEX_ROUND_WORDS * k + i)) for i in range(REFLEX_ROUND_WORDS)]
                      for k in range(args[2])]
            try:
                self.shs11_reflex = ReflexGame.checked(
                    rounds, args[0], args[1], tutorial=self.shs11_tutorial_due('shs11_reflex_tutorial_seen', ReflexGame.KIND))
            except ValueError as error:
                return EngineAction('unhandled_yield', request, False, dict(reason=str(error)))
            return EngineAction('shs11_reflex', request, False, _shs11_details(args[4]))
        if y == CLAIRE_ROUND:                                   # (likewise): the round's key (claire_round_services.round_key)
            need(1)
            found = self.claire_round_source(args[0]) if self.claire_round_source is not None else None
            if found is None:
                return EngineAction('unhandled_yield', request, False,
                                    dict(reason=f'Claire Hart round {args[0]}: no rounds add-on has it'))
            style = self.claire_round_style         # (a style whose screen's add-on has gone: each game's own)
            if (style == 'shadows' and not self.claire2_rounds_ready) or (style == 'classic' and not self.claire_rounds_ready):
                style = 'own'
            self.claire_round = open_round(found, self.random, self.claire_powerups, style, self.unlimited_hints)
            return EngineAction('claire_round', request, False)
        if y == HSS_BUBBLES:                                    # (likewise): the round (its text), the best so far, tutorial
            need(3)
            try:
                spec = json.loads(self.read_text(vm, args[0]))
                self.hss_bubbles = BubbleGame.opened(spec, self.random, high_score=max(0, signed16(args[1])),
                                                     tutorial=bool(args[2]))
            except ValueError as error:                         # (json's errors are ValueErrors)
                return EngineAction('unhandled_yield', request, False, dict(reason=f'Bubble game: {error}'))
            return EngineAction('hss_bubbles', request, False)
        if y == GRID_PART_SCORE:
            need(0)
            return complete('get_grid_part_score', self.grid_part_score)
        if y == STORY_OBJECT:
            need(1)
            picture = signed16(args[0])
            if picture < 0:                     # STORY_OBJECT_CLEAR: the row goes now, and nothing waits for the next line
                self.story_objects, self.story_objects_due = [], []
                self.story_photo, self.story_photo_due = -1, -1
            elif self.story_photo_mode:         # (the sequel's: one photo, the latest)
                self.story_photo_due = picture
            elif len(self.story_objects_due) < STORY_OBJECT_ROW:
                self.story_objects_due.append(picture)
            return complete('story_object')
        if y == BREW_CATCH:                                     # (likewise): the kind, target, spawn ms, speed, spread, chance, angle,
            if len(args) != 12:                                 # player's picture, list of items, table of sizes, sizes in it, and
                need(11)                                        # (12th, optional) the story's cut-offs, for the skip prompt only
            count = signed16(vm.read_word(args[8]))
            if not 0 <= count <= MAX_ITEMS:
                raise VMError('A catch game has too many kinds of item')
            items = [tuple(signed16(vm.read_word(args[8] + 1 + ITEM_WORDS * k + i)) for i in range(ITEM_WORDS)) for k in range(count)]
            sizes = {signed16(vm.read_word(args[9] + 3 * k)): (vm.read_word(args[9] + 3 * k + 1), vm.read_word(args[9] + 3 * k + 2))
                     for k in range(args[10])}
            mode, target, interval, speed, spread, chance, angle, sprite = (signed16(v) for v in args[:8])
            if sprite not in sizes or any(item[1] not in sizes for item in items):
                raise VMError('A catch game shows a picture with no size')
            if mode not in (ANGLED, SIDEWAYS, ORBIT) or target <= 0 or interval <= 0 or (mode == ORBIT and spread <= 0):
                return EngineAction('unhandled_yield', request, False, dict(
                    reason=f'A catch game cannot be played: kind {mode}, target {target}, {interval} ms, spread {spread}'))
            self.brew_catch = CatchGame.opened(mode, target, interval, speed, spread, chance, angle, sprite, items, sizes, self.random)
            return EngineAction('brew_catch', request, False)
        if y == 3:
            need(3)
            if self.choice_builder is None:
                raise VMError('Choice option without a choice builder')
            builder = self.choice_builder
            # shshd-runtime: an option may carry a line of detail after OPTION_DETAIL (a translated story's opening hours under
            # a place: Surviving Hollywood's Where to?; owner, 2026-11-14), which the HD menu shows under its label in
            # smaller letters; the label alone is the option everywhere else.
            label, _, detail = self.resolve_text(vm, args[0]).partition(OPTION_DETAIL)
            if 'native_options' in builder or not builder['options']:
                builder.setdefault('native_options', []).append(self.native_text(vm, args[0]).partition(OPTION_DETAIL)[0])
            builder['options'].append(label)
            if detail or builder.get('details'):
                builder.setdefault('details', [''] * (len(builder['options']) - 1)).append(detail)
            builder['values'].append(len(builder['values']) if args[1] == -999 else args[1])
            builder['enabled'].append(args[2] != 0)
            return complete('add_choice_option')
        if y == 4:
            need(1)
            if self.choice_builder is None:
                raise VMError('Choice display without a choice builder')
            details = deepcopy(self.choice_builder)
            if args[0]:
                # 000aeee4: one draw per row from the shared game LCG, with
                # every partner drawn from the full list (not Fisher-Yates).
                # Only labels and return mappings move; row flags stay put.
                count = len(details['options'])
                for index in range(count):
                    other = self.random.below(count)
                    for key in ('options', 'values', 'details', 'native_options'):  # (shshd-runtime: with its label)
                        if key not in details:
                            continue
                        items = details[key]
                        items[index], items[other] = items[other], items[index]
            self.choice_builder = None
            return EngineAction('choice', request, False, details)
        if y in (17, 40):
            need(3)
            return EngineAction('text_input', request, False, dict(
                title=self.resolve_text(vm, args[0]), prompt=self.resolve_text(vm, args[1]),
                default=self.resolve_text(vm, args[2])))
        if y == 24:
            need(2)
            return complete('text_equal', int(self.read_text(vm, args[0]) == self.read_text(vm, args[1])))
        if y == 25:
            need(2)
            first, second = self.read_text(vm, args[0]), self.read_text(vm, args[1])
            text = first + second
            if self.correction_table and self.translation() is None:
                # (Story Corrections: a quiz's question joined to its answer, "...by mass is" + "The Aspen tree.")
                self._remember_made(text, self._twin(first) + self._twin(second))
            self.write_text(vm, args[0], text)
            return complete('append_text', destination=args[0])
        if y == 27:
            need(1)
            return complete('random_below', self.random.below(args[0]) if args[0] > 0 else 0, bound=args[0])
        if y == 28:
            need(1)
            self.write_text(vm, args[0], self.last_input)
            return complete('copy_last_input', destination=args[0])
        if y == 29:
            need(1)
            if not 0 <= args[0] < len(self.result_cells) or self.result_cells[args[0]] is None:
                raise VMError('Read of uninitialized UI result cell')
            return complete('get_ui_result', self.result_cells[args[0]])
        if y in (15, 76):
            # SHSScript::syscall cases 0xf and 0x4c are the same code: the top-most dialogue gets speaker type 3,
            # a title and a text (both name-replaced), animates, and the script waits.
            at_least(2)
            # Only the first two arguments are read (title, text); the rest of a 4- or 5-argument call is
            # ignored. A negative pointer other than -1 dereferences unmapped memory natively (an empty
            # string).
            # shshd-runtime (V120_PLAN.md H5, owner 2026-12-01: a user's report of Homecoming Queen's "Audience"): eight
            # 5-argument calls in six episodes put a style marker first, `(-3, title, text, ...)` (Homecoming Queen's
            # "Audience" / "WOO HOO!" and "Bike", As Time Goes By's "Audience", Party Fowl's "Voice", Road Rules' "HORN"
            # and "ENGINE", When Howard Met...'s "SNOW MACHINE"). HD's own reading showed each title as a nameless line;
            # Android 1.0.9 and the iPhone build skip the marker and show the title over the text, no emphasis
            # (shs/services.py named_dialogue_refs), as HD now does (hd_named_refs).
            speaker, text = ('' if ref < 0 else self.read_text(vm, ref) for ref in hd_named_refs(args))
            return EngineAction('dialogue', request, False,
                                self.present_dialogue(-1, 0, text, 0, speaker=speaker))
        if y in (13, 65):
            if len(args) < 2:
                raise VMError(f'yield 13 at pc {request.pc}: incomplete dialogue arguments')
            text_index = 1 if y == 65 or args[0] < 0 else 0
            if y == 65:
                need(3)
            if len(args) <= text_index + 1:
                raise VMError(f'yield 13 at pc {request.pc}: missing speaker argument')
            character_id = args[0] if y == 65 else args[text_index + 1]
            override_at = 2 if y == 65 else text_index + 2
            expression = self.character_expressions.get(character_id, 0)
            if len(args) > override_at and args[override_at] != -1:
                expression = (args[override_at] + 128) % 256 - 128
            expression = max(0, expression)
            raw_text = (self.read_text(vm, args[text_index]) if dialogue_override is None
                        else dialogue_override)
            mode = args[0] if y == 13 and text_index and args[0] in (-2, -3) else 0
            return EngineAction('dialogue', request, False,
                                self.present_dialogue(character_id, expression, raw_text, mode))
        if y in (101, 114):
            # SHSScript::syscall cases 0x65 and 0x72, from the HD iOS build's
            # own Surviving_HS binary (neither present in the Android 1.0.9
            # reference; this build's syscall range runs 0-0x78, all densely
            # populated via a Thumb-2 TBH jump table). Both decompile to the
            # identical bare objc_msgSend(<view>, @selector(scriptEnable)),
            # differing only in the receiver: g_engineDTView for 101, versus
            # g_engineFSView (Faceplace) for 114. Neither call's return value
            # is consumed by the caller. g_engineFSView's neighboring cases
            # 115-120 message the same object with incomingMessage:from:
            # expression:, incomingContinuationMessageText:/Image:, clearWall,
            # nameChosen: and faceChosen: -- the actual Faceplace wall/
            # notification content and the avatar/name picker -- and remain
            # unimplemented pending their own argument verification.
            need(0)
            (self.dt_view if y == 101 else self.faceplace).enabled = True
            return complete('script_enable', view='dt' if y == 101 else 'faceplace')
        if y == 103:
            # SHSScript::syscall case 0x67, g_engineDTView (see 101/114 above).
            # Ghidra's decompile of this function is not trustworthy at the
            # argument level here (it shows real VM-stack strings fetched via
            # getStringFromStackNoTranslation and then discarded, which cannot
            # be real behavior; the function also triggers 300+ "unreachable
            # block" warnings during decompilation). Content fidelity resolved
            # by hand-disassembling the raw Thumb-2 call site instead of
            # trusting the decompile (see docs/ENGINE_ABI.md section 6.2):
            # addNode:innerLabel:upperLabel:lowerLabel:exw:(nodeType=args[0],
            # innerLabel="", upperLabel="", lowerLabel=read_text(args[1]),
            # exw=args[2]) -- innerLabel/upperLabel are hardcoded empty
            # CSString literals at this call site, confirmed in the raw
            # instructions, not omitted. Return value still never captured by
            # the caller, same safe "fire and forget" shape as 101/114. The
            # one real instance seen (Football Star scene 25008) pushed
            # exactly 3 words, matching this argument count exactly.
            need(3)
            self.dt_add_node(args[0], self.read_text(vm, args[1]), args[2], pc=request.pc)
            return complete('dt_add_node')
        if y == 113:
            # SHSScript::syscall case 0x71 (HD 0004069a..): reads two strings (key first, then value, as service 46) and,
            # only while SHSEntityTable::getNameReplacement("$USR") is empty, stores key = value; then redraws Faceplace
            # (g_engineFSView setNeedsDisplay). Football Star 25008 uses it once, ("$USR", "John"): the player's name
            # before any was typed -- the "John" a fresh install's shs_options.sav holds. The table is the library's
            # shared one (Session.share_names).
            need(2)
            key, value = (self.read_text(vm, ref) for ref in args)
            if not self.strings.get(self.name_key('$USR'), ''):
                self.strings[self.name_key(key)] = value
            return complete('faceplace_needs_display', key=key, value=value)
        if y == 108:
            # SHSScript::syscall case 0x6c: `SHSDTView clearGlobalAccumulator:(id)`. The id joins `DTNode::accumulators_set` (its
            # changes are kept by the next scene as absolute values, `dt_state.compute_deltas`) and the counter is emptied:
            # `setIntProperty(entity id, 0x197, 0)` for an id below 600 (a character's relationship value), else
            # `setIntProperty(0, id, 0)`. Football Star clears the relationship values and the 3038 / 3100 / 3105 counters this
            # way; the game reads them again afterwards.
            need(1)
            identifier = signed16(args[0])
            self.dt_view.accumulators.append(identifier)
            owner, key = (identifier, 0x197) if identifier < CLEARED_WITH_CHARACTER else (0, identifier)
            self.numbers[self.number_key(owner, key)] = 0
            return complete('dt_clear_global_accumulator')
        if y in (119, 120):
            # SHSScript::syscall cases 0x77/0x78, g_engineFSView (Faceplace):
            # objc_msgSend(g_engineFSView, @selector(nameChosen:) or
            # @selector(faceChosen:)). Despite the colon, the real call site
            # passes no visible second argument, and the VM confirms this
            # empirically -- both are observed with zero pushed arguments.
            # Confirmed live: this is exactly the old avatar-picker gap from
            # the original bytecode-only research (a `derefPointer`-fed
            # portrait picker whose 5 real ids were never recovered there) --
            # running HD's own Football Star through this engine reached the
            # real character_picker with characters=[88, 89, 90, 91, 92],
            # confirmed the picker's completion (already correctly modeled,
            # not from this session's work) resumes straight into yield 120.
            # Return value not captured by the caller, same confirmed-safe
            # shape as 101/103/108/114 above; the actual selection is already
            # applied through the existing character_picker completion path
            # (_complete_choice), so this is just a native redraw/notify hook.
            need(0)
            return complete('faceplace_name_chosen' if y == 119 else 'faceplace_face_chosen')
        if y == 115:
            # SHSScript::syscall case 0x73, g_engineFSView (Faceplace):
            # objc_msgSend(g_engineFSView, @selector(incomingMessage:from:
            # expression:), message, from, expression). from=args[1] and
            # expression=args[2] (both raw shorts read directly off the
            # script's own argument buffer via the same `local_7c0`-style
            # addressing every other handler in this engine already uses
            # for its own args list). Return value still confirmed
            # discarded by the caller.
            #
            # Real device correction: an earlier pass read message text with
            # read_text (no substitution) based on this call site using the
            # native getStringFromStackNoTranslation helper, distinct from
            # getStringFromStack (confirmed WITH substitution, see yield 113
            # above) -- but real gameplay clearly substitutes $USR in
            # Faceplace wall posts ("Say what you will about $USR..." showed
            # up literally, unsubstituted, in this engine; real HD shows the
            # player's chosen name there). "NoTranslation" more plausibly
            # means "skip locale/language selection" (the string is already
            # one fixed literal, not a localized string-table reference),
            # not "skip token substitution" -- resolve_text matches
            # present_dialogue's own established pattern (substitute once at
            # creation, matching real dialogue's raw_text/text split).
            need(3)
            if self.faceplace_ads and args[1] == -1:
                from .promo_lines import digest
                self.faceplace_ad_dropped = digest(self.read_text(vm, args[0])) in self.faceplace_ads
                if self.faceplace_ad_dropped:           # (an ad by no character: no post, no toast, no alert)
                    return complete('faceplace_incoming_message', dropped=True)
            else:
                self.faceplace_ad_dropped = False
            self.faceplace.incoming_message(self.resolve_text(vm, args[0]), args[1], args[2])
            self.faceplace_toast = FaceplaceToast(self.faceplace.messages[-1])
            return complete('faceplace_incoming_message')
        if y == 102:
            # SHSScript::syscall case 0x66, g_engineDTView: another
            # @selector(addNode:innerLabel:upperLabel:lowerLabel:exw:)
            # invocation (same selector as yield 103/case 0x67 above).
            # Raw disassembly: nodeType=args[0], innerLabel=upperLabel=""
            # (hardcoded empty CSString literals, same as case 0x67),
            # lowerLabel=read_text(args[1]), exw=0 (hardcoded, not read from
            # the script at all at this call site). Same confirmed-safe
            # discarded-return shape as every other case in this cluster.
            need(2)
            self.dt_add_node(args[0], self.read_text(vm, args[1]), 0, pc=request.pc)
            return complete('dt_add_node')
        if y == 106:
            # SHSScript::syscall case 0x6a, g_engineDTView:
            # objc_msgSend(g_engineDTView, @selector(addResult:exitLabel:),
            # args[0], read_text(args[1])) -- verified from raw Thumb
            # disassembly (docs/ENGINE_ABI.md section 6.2). Return value not
            # captured (falls straight to buffer cleanup and break), same
            # confirmed-safe shape as the rest of this cluster.
            need(2)
            self.dt_view.add_result(args[0], self.read_text(vm, args[1]))
            return complete('dt_add_result')
        if y == 116:
            # SHSScript::syscall case 0x74, g_engineFSView (Faceplace):
            # objc_msgSend(g_engineFSView, @selector(
            # incomingContinuationMessageText:url:), text(args[0]),
            # url(args[1])), verified from raw Thumb disassembly. Return
            # value confirmed discarded. args[0] is caption text --
            # resolve_text, matching yield 115's real-device correction
            # above (substitution applies to displayed text, not the URL).
            need(2)
            if self.faceplace_ad_dropped:
                return complete('faceplace_continuation_text', dropped=True)
            post = self.faceplace.incoming_continuation_text(self.resolve_text(vm, args[0]), self.read_text(vm, args[1]))
            self._alert_for(post)
            return complete('faceplace_continuation_text')
        if y == 117:
            # SHSScript::syscall case 0x75, g_engineFSView (Faceplace).
            # Raw disassembly (docs/ENGINE_ABI.md section 6.2) shows this
            # case is NOT the same shape as 116 despite the similar selector
            # name -- it reads 3 words, not 2 (need(2) here was an
            # unverified guess before this session; 117 was never reached
            # live until now), and fires two objc_msgSend calls back to
            # back: @selector(incomingContinuationMessageImage:url:) with
            # (args[0] raw int, url(args[2])), immediately followed by
            # @selector(incomingContinuationMessageText:url:) with
            # (text(args[1]), url(args[2])) -- the same url both times. Both
            # return values confirmed discarded. args[1] is caption text --
            # resolve_text, matching yield 115's real-device correction.
            need(3)
            if self.faceplace_ad_dropped:
                return complete('faceplace_continuation_image', dropped=True)
            post = self.faceplace.incoming_continuation_image(
                args[0], self.resolve_text(vm, args[1]), self.read_text(vm, args[2]))
            self._alert_for(post)
            return complete('faceplace_continuation_image')
        if y == 118:
            # SHSScript::syscall case 0x76, g_engineFSView:
            # objc_msgSend(g_engineFSView, @selector(clearWall)). Bare,
            # argument-less (no colon in the selector), same confirmed-safe
            # shape as scriptEnable/nameChosen/faceChosen above.
            need(0)
            self.faceplace.clear()
            return complete('faceplace_clear_wall')
        if y == 107:
            # SHSScript::syscall case 0x6b, g_engineDTView: another
            # @selector(addResult:exitLabel:) invocation (same selector as
            # yield 106/case 0x6a above). Raw disassembly: exitLabel is built
            # by sprintf-formatting args[0] itself as a decimal string (not a
            # separate script argument) -- resultIndex=exitLabel=str(args[0])
            # exactly. Return value not captured, same confirmed-safe shape
            # as the rest of this cluster.
            need(1)
            self.dt_view.add_result(args[0], str(args[0]))
            return complete('dt_add_result')
        return EngineAction('unhandled_yield', request, False)
