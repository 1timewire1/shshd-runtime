"""Compile story graphs into native KiWi, with exact source locations for tools."""
from copy import deepcopy
from dataclasses import dataclass, replace
import json
from itertools import cycle
from pathlib import Path
import re
import struct

from exp_runtime.exp import ContentError, ExpArchive, Metadata, encode_exp
from exp_runtime.authored import RESOURCE as AUTHORING_RESOURCE, MAGIC as AUTHORING_MAGIC
from exp_runtime.decode.bytecode import decode_program
from exp_runtime.x360_services import X360_BATTLE, X360_BATTLE_QUERY, X360_DISS, X360_LEASH, X360_MINIGAMES_QUERY, X360_PUZZLE, X360_SLOT
from exp_runtime.cutscene_spec import CUTSCENE, CUTSCENE_QUERY
from exp_runtime.story_object_services import STORY_OBJECT, STORY_OBJECT_CLEAR, STORY_OBJECT_QUERY
from exp_runtime.shs11_services import SHS11_MINIGAMES_QUERY
from exp_runtime.hss_services import CAST_COUPLES_QUERY, DATE_SALVAGE_QUERY, HSS_BUBBLES, HSS_BUBBLES_QUERY, check_round
from exp_runtime.brew_services import BREW_MINIGAMES_QUERY
from exp_runtime.claire_round_services import (ADDON_KEY_BASE, ADDON_ROUNDS_QUERY, CLAIRE2_ROUNDS_QUERY, CLAIRE_ROUND,
                                              CLAIRE_ROUNDS_QUERY, SHADOWS_KEY_BASE)
from exp_runtime.addons import RESOURCE as ADDON_RESOURCE, requires_bytes
from exp_runtime.episode_version import RESOURCE as VERSION_RESOURCE, version_bytes
from exp_runtime.episode_info import RESOURCE as INFO_RESOURCE, info_bytes
from exp_runtime.episode_languages import RESOURCE as LANGUAGES_RESOURCE, languages_bytes
from exp_runtime.episode_corrections import RESOURCE as CORRECTIONS_RESOURCE, corrections_bytes
from exp_runtime.episode_speakers import RESOURCE as SPEAKERS_RESOURCE, speakers_bytes
from exp_runtime.presentation import RESOURCE as PRESENTATION_RESOURCE, presentation_bytes
# An answer's Hint as Choice Hints' silent mark, service 79's resource (the engine's choice_hints.HINT_MARK_NAMES; the core
# compiler needs only the formats package, so the numbers are kept here too).
HINT_MARK_NAMES = {'right': 7990, 'wrong': 7991, 'better': 7992, 'worse': 7993}
from .model import (EMOTICONS, Project, ProjectError, ScriptTooLong, atomic_write, is_audio, is_image, is_mp3, project_record,
                    validate_structure)
from .features import DEFAULTS, INPUT_GATES, description_record, languages_record, parameters, translated
from . import expressions, minigames

VARIABLE_OWNER = -30000
# The hidden variable that holds the narrator's character number once a Player / narrator node has chosen one; not a
# Python identifier, so no authored expression can name it.
NARRATOR = '#narrator'
# `$KEY` names the native substitution table shares across episodes; any other text key is stored as `{name}`.
SHARED_KEY = re.compile(r'\$[A-Za-z0-9_]+')
PLACEHOLDER = re.compile(r'\{([^{}\n]+)\}')
# Service 0 formats into dynamic string slot 1 - a1 for a negative a1. Slots 2-9 are the creator's own: slot 0 holds
# input answers and stored-text reads, 1 is never selected and 10 is the formatter's scratch.
FORMAT_SLOTS = range(2, 10)
TEXT_KEY_KINDS = {'input': 'result', 'text_branch': 'variable', 'set_text': 'key', 'text_default': 'key',
                  'append_text': 'key'}
# Append text concatenates in VM memory (service 25 writes packed words): one scratch text per script, which holds at
# most TEXT_BUFFER_WORDS * 2 - 1 characters. Native writes past it unchecked.
TEXT_BUFFER_WORDS = 512
TEXT_BUFFER = ('text_buffer',)          # its label, which the code takes its address by
# What a failed survey upload shows: the offline runtime replaces exactly this response with its local receipt
# (exp_runtime.shs.survey.CONNECTION_ERROR).
SURVEY_FAILURE = 'Connection failed. Please try again later.'
SHS_ONLY_KINDS = frozenset(('loading', 'survey', 'journal_updated', 'start_calendar', 'calendar_back', 'schedule_event', 'cancel_event', 'set_clock', 'skip_ahead', 'run_due', 'call_scene', 'return_scene', 'nr_arena', 'minigames_available', 'x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss',
                            'x360_battle', 'shs11_memory', 'shs11_reflex', 'brew_catch', 'hss_bubbles'))
# (Storyboard cutscenes play in both games since F5, 2026-11-29: CoD's service 70 answers their query too.)
# SHS HD's side panels: Faceplace (services 113-120) and the Decision Tree (101-112). CoD has neither.
HD_KINDS = frozenset(('faceplace', 'faceplace_post', 'faceplace_link', 'tree', 'tree_node', 'tree_result'))
FACEPLACE_ACTIONS = {'enable': 114, 'clear': 118, 'name_chosen': 119, 'face_chosen': 120, 'default_name': 113}
TREE_ACTIONS = {'enable': 101, 'join': 112, 'clear_accumulator': 108}
# Tree scene types and their results (exp_runtime.dt_layout.SPECS): 1202-1208 are scenes that go straight on; 1209-1223
# wait for a Tree result (dtview_faceplace.AWAITING_NODES); 1219-1223 are branches whose results meet again at a join
# (1219/1220 shown, 1221-1223 automatic). The join itself, 1224, is the Decision Tree node's join action.
TREE_EXITS = {1202: 0, 1203: 1, 1204: 1, 1205: 1, 1206: 1, 1207: 1, 1208: 1, 1209: 2, 1210: 2, 1211: 3, 1212: 2,
              1213: 3, 1214: 2, 1215: 2, 1216: 3, 1217: 4, 1218: 5, 1219: 2, 1220: 3, 1221: 2, 1222: 3, 1223: 4}
TREE_AWAITING = range(1209, 1224)
# `addBranchNode`'s conditions are `DTNode::autobranch` tests of Football Star's tracked state (exp_runtime.dt_state).
TREE_CONDITIONS = range(0x4b, 0x69)
# The packs the translators use (tools/translate: BREW 31000-31200, New Rules 31300, the X360 prototype 31400, SHS '11 31600):
# their episodes take their game's own settings and names, so the Creator marks nothing of its own in them.
from exp_runtime.presentation import TRANSLATION_PACKS  # noqa: E402

# Service 70's question a Real minigames? node asks, by its `for`: each game's own, which an SHSHD Runtime answers 1 only
# where it plays that game (with Use Translated Mini-Games on). The X360 games ask 201; the Diss Battle came later (205),
# and SHS '11's games (203) and the catch game (204) have their own, as their translations ask (owner, 2026-11-17).
MINIGAME_QUERIES = {'': X360_MINIGAMES_QUERY, 'x360_battle': X360_BATTLE_QUERY, 'shs11': SHS11_MINIGAMES_QUERY,
                    'brew_catch': BREW_MINIGAMES_QUERY, 'claire_round': CLAIRE_ROUNDS_QUERY,
                    'claire2_round': CLAIRE2_ROUNDS_QUERY, 'addon_round': ADDON_ROUNDS_QUERY,
                    # (not a mini-game: HSS's translations ask whether its cast couples date; hss_services)
                    'cast_couples': CAST_COUPLES_QUERY, 'date_salvage': DATE_SALVAGE_QUERY,
                    'hss_bubbles': HSS_BUBBLES_QUERY}
QUERY_FOR = {'x360_slot': '', 'x360_leash': '', 'x360_puzzle': '', 'x360_diss': '', 'x360_battle': 'x360_battle',
             'shs11_memory': 'shs11', 'shs11_reflex': 'shs11', 'brew_catch': 'brew_catch', 'claire_round': 'claire_round',
             'hss_bubbles': 'hss_bubbles'}
QUERY_NAMES = {'': 'the X360 games', 'x360_battle': 'the Diss Battle', 'shs11': "SHS '11's games",
               'brew_catch': 'the catch game', 'claire_round': "Claire Hart's rounds",
               'claire2_round': "Secret in the Shadows' rounds", 'addon_round': "an add-on's rounds",
               'cast_couples': "High School Story's Cast Couples", 'date_salvage': "High School Story's Date Salvage",
               'hss_bubbles': "High School Story's bubble game"}
# CoD's own: Claire Hart Classic's hidden-object round (claire_round_services; Claire Hart plan Stage 3), and the query for it.
COD_ONLY_KINDS = frozenset(('claire_round',))
# shshd-runtime presentation (SCHEMA.md "Presentation extension"): the SHS global numbers (service 54) a dialogue line
# sets for its second speaker (ID + 1) and their expression, a named line's bubble colour and the emoticon over its
# speaker, cleared after the line. They are the numbers tools/translate uses for New Rules and the X360 prototype; the
# episode names them in resource 3. Score and flag nodes may not use one on owner 0 while a line's option does.
DUET_KEYS = (31310, 31311)
# The quest journal (presentation `journal`, quest_journal.py): the global number holding how many quests, as Surviving Hollywood's
# translation keeps it, and its stored-text keys, made the episode's own: the names table every Creator episode shares would
# otherwise show one episode's quests in another's journal.
JOURNAL_COUNT_KEY = 31728
# The engine's (exp_runtime.engine; the Creator's core needs only the formats package, so a test checks they match): the word
# grid's part score (service 224, ENGINE_ABI.md 5.6a) and what separates an option's label from its detail line.
GRID_PART_SCORE = 224
OPTION_DETAIL = ''
MAX_QUESTS = 64
JOURNAL_UPDATED = 'Quest journal updated'


def journal_forms(project):
    """(title form, lines form) of the project's quest texts, each with one %d for the quest's number."""
    return (f'{{quest {project.pack_id}.{project.episode_id} title %d}}', f'{{quest {project.pack_id}.{project.episode_id} lines %d}}')
BUBBLE_KEY = 31312
EMOTICON_KEY = 31410


def _node_expression(node):
    p = parameters(node)
    if node.kind == 'set':
        return p['expression'] or str(node.value)
    if node.kind == 'branch':
        return p['expression'] or None
    if node.kind == 'score':
        return p['expression'] or None
    return None


def _calendar_expressions(node):
    """A calendar node's expressions (its day and minute), and a scene label's icon."""
    p = parameters(node)
    if node.kind == 'schedule_event':
        return [p['day'] or 'day()'] + ([p['minute']] if p['minute'].strip() else [])
    if node.kind in ('set_clock', 'skip_ahead'):
        return [p['minute']] if node.kind == 'set_clock' or p['to'] == 'time' else []
    if node.kind == 'scene_label' and p['icon_expression'].strip():
        return [p['icon_expression']]
    if node.kind == 'score' and p['key_expression'].strip():
        return [p['key_expression']]
    if node.kind == 'hss_bubbles':
        return [p['best'], p['tutorial']]
    return []


def node_expressions(node):
    answers = parameters(node)['answers'] if node.kind == 'survey' else []
    answers = [value for value in answers if isinstance(value, str)] if isinstance(answers, list) else []
    return [value for value in [_node_expression(node)] + [o.condition for o in node.options] + answers
            + _calendar_expressions(node) if value]


def text_key(name):
    """The native substitution key a stored text uses."""
    return name if name.startswith('$') else '{' + name + '}'


def text_keys(project):
    """Stored-text names written as `{name}` in story text (the `$KEY` ones are written as themselves)."""
    return {parameters(n)[TEXT_KEY_KINDS[n.kind]] for n in project.nodes if n.kind in TEXT_KEY_KINDS} - {''}


def variable_names(project):
    names = {n.variable for n in project.nodes if n.kind in ('set', 'branch') and n.variable}
    for node in project.nodes:
        p = parameters(node)
        if node.kind in ('random', 'minigames_available', 'cutscene_available', 'x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle', 'word_game', 'football', 'grid', 'shs11_memory', 'shs11_reflex', 'brew_catch', 'claire_round', 'hss_bubbles', 'relationship', 'score', 'picker'):
            names.add(p['result'])
        if node.kind == 'football':
            names.update(name for name in (p['home_result'], p['away_result']) if name)
        if node.kind == 'grid' and p['part_score']:
            names.add(p['part_score'])
        if node.kind == 'nr_arena':
            names.add(p['result'])
        if node.kind == 'survey' and isinstance(p['results'], list):
            names.update(p['results'])
        for expression in node_expressions(node):
            names.update(expressions.parse(expression)[1])
    for calendar in project.calendars:
        for event in calendar['events']:
            if event['condition'].strip():
                names.update(expressions.parse(event['condition'])[1])
    if any(n.kind == 'speakers' and parameters(n)['narrator'] for n in project.nodes):
        names.add(NARRATOR)
    return sorted(names)


def placeholders(value, numeric):
    """`{expression}` spans of a text that format a number: the expression parses, reads a variable or game state,
    and every variable it reads is one of `numeric`. Other braces, such as `{name}` of a stored text or a Faceplace
    emoticon, stay literal. A leading `+` ({+change}) shows a sign before a rise, as Surviving Hollywood's stat changes do:
    (match, tree, signed) each."""
    spans = []
    for match in PLACEHOLDER.finditer(value):
        inner = match.group(1).strip()
        signed = inner.startswith('+')
        try:
            tree, names = expressions.parse(inner[1:].strip() if signed else inner)
        except ProjectError:
            continue
        if (names or expressions.has_calls(tree)) and names <= numeric:
            spans.append((match, tree, signed))
    return spans


def format_pattern(value, spans):
    """(the pattern a text with `{expression}` placeholders keeps in the script, the values it formats): each placeholder
    a %d (after a %s for a signed one's sign), a literal percent sign %c."""
    pattern, values, position = [], [], 0
    def literal(part):
        for piece in re.split('(%)', part):
            if piece == '%':        # A literal percent sign would start a format: print it with %c.
                pattern.append('%c'); values.append(ord('%'))
            else:
                pattern.append(piece)
    for match, tree, signed in spans:
        literal(value[position:match.start()])
        if signed:                  # `+` before a rise, nothing otherwise (a fall has its own minus)
            pattern.append('%s'); values.append(('sign', tree))
        pattern.append('%d'); values.append(tree)
        position = match.end()
    literal(value[position:])
    return ''.join(pattern), values


def script_text(value, numeric):
    """The text a field's value keeps in the script: itself, or the pattern of one with `{expression}` placeholders."""
    spans = placeholders(value, numeric)
    return format_pattern(value, spans)[0] if spans else value


def corrections_record(project, numeric, written):
    """The episode's own Story Corrections (resource 11, episode_corrections; owner, 2026-12-17): {line digest: edits},
    each fix in `project.corrections` whose text as written is the field's text in the export language and is in the
    script (`written`, every text the scripts keep); {} for none. A line's placeholders stay as written: the fix changes
    the words around them. Two fixes of one line that disagree are refused."""
    from exp_runtime.episode_corrections import digest, edits_between
    from .features import text_fields
    fields, out, by = text_fields(project), {}, {}
    for key, (original, corrected) in project.corrections.items():
        if key not in fields or fields[key] != original or translated(project, key, original) != original:
            continue                                        # (stale or another language's: diagnostics say which)
        before, after = script_text(original, numeric), script_text(corrected, numeric)
        if before not in written:
            continue
        if [m.group(0) for m, _, _ in placeholders(original, numeric)] != \
                [m.group(0) for m, _, _ in placeholders(corrected, numeric)]:
            raise ProjectError(f'{key}: a correction keeps the line\'s {{placeholders}} as written')
        if by.setdefault(before, (key, after))[1] != after:
            raise ProjectError(f'{key}: corrected differently from {by[before][0]}, which has the same text')
        out[digest(before)] = edits_between(before, after)
    return out


def catch_library_sizes(project):
    """{picture: (width, height)} of the catch pictures in the project's library's add-on it plays from (BREW's, or Surviving
    Hollywood's as the primary: addons.node_addon), read once per library; {} with no library (a catch node then gives its
    pictures' sizes itself)."""
    if not project.library:
        return {}
    from .addons import node_addon
    addon = node_addon(project, 'brew_catch')
    cached = _CATCH_SIZES.get((project.library, addon))
    if cached is None:
        try:
            from exp_runtime.content import ContentLibrary
            with ContentLibrary(Path(project.library)) as library:
                cached = minigames.brew_catch_sizes(library, addon)
        except (ImportError, ContentError, OSError):
            cached = {}
        _CATCH_SIZES[project.library, addon] = cached
    return cached


_CATCH_SIZES = {}


def validate_calendars(project, nodes):
    """The calendars' nodes, events and conditions, and every calendar node and function's calendar (calendar.py)."""
    from . import calendar as cal
    if project.calendars and project.game != 'shs':
        raise ProjectError('Calendars are for Surviving High School episodes')
    ids = {c['id'] for c in project.calendars}
    names = {(c['id'], e['name']) for c in project.calendars for e in c['events']}
    for calendar in project.calendars:
        label = f'Calendar {calendar["name"] or calendar["id"]}'
        if calendar['after'] and calendar['after'] not in nodes:
            raise ProjectError(f'{label}: choose an existing After node')
        for event in calendar['events']:
            if event['node'] not in nodes:
                raise ProjectError(f'{label}: event {event["name"] or "?"} needs an existing node to start at')
            if event['condition'].strip():
                expressions.parse(event['condition'])
        cal.occurrences(calendar, calendar['events'])           # (its days and limits)
    for node in project.nodes:
        p = parameters(node)
        label = node.label or node.id
        if node.kind in ('start_calendar', 'schedule_event', 'cancel_event') and p['calendar'] not in ids:
            raise ProjectError(f'{label}: choose one of the project\'s calendars')
        if node.kind in ('schedule_event', 'cancel_event') and p['event'] and (p['calendar'], p['event']) not in names \
                and not (node.kind == 'cancel_event' and any(
                    n.kind == 'schedule_event' and parameters(n)['name'] == p['event'] for n in project.nodes)):
            raise ProjectError(f'{label}: {p["calendar"]} has no event named {p["event"]}')
        if node.kind == 'schedule_event' and not p['event']:
            if p['target'] not in nodes:
                raise ProjectError(f'{label}: choose an event, or the node a new one starts at')
            if not p['minute'].strip():
                raise ProjectError(f'{label}: give the new event a time')
        if node.kind == 'cancel_event' and not p['event']:
            raise ProjectError(f'{label}: name the event to cancel')
        if node.kind == 'skip_ahead' and p['to'] not in ('time', 'end_of_day'):
            raise ProjectError(f'{label}: skip ahead to a time or to the end of the day')
        if node.kind == 'call_scene' and p['target'] not in nodes:
            raise ProjectError(f'{label}: choose the node whose scene it runs')
        if node.kind in ('set_clock', 'skip_ahead', 'schedule_event', 'cancel_event', 'run_due') and not project.calendars:
            raise ProjectError(f'{label}: add a calendar to the project first')
        for expression in _calendar_expressions(node) + node_expressions(node):
            if expressions.uses_calendar(expressions.parse(expression)[0]) and not project.calendars:
                raise ProjectError(f'{label}: day(), minute() and the other calendar functions need a calendar')


def validate_node(project, node, nodes, assets, characters):
    label = node.label or node.id
    if node.kind == 'native':
        raise ProjectError('Native blocks belong to imported native projects')
    for _, target in node.links():
        if target not in nodes:
            raise ProjectError(f'{label}: choose a destination for every connection')
    if node.character and node.character not in characters:
        raise ProjectError(f'{label}: unknown character {node.character}')
    if node.kind == 'choice':
        if not 2 <= len(node.options) <= 8 or any(not o.text.strip() for o in node.options):
            raise ProjectError(f'{label}: provide two to eight nonempty choices')
        if node.timeout_option >= len(node.options):
            raise ProjectError(f'{label}: select an existing answer for timer expiry')
    if node.kind in ('dialogue', 'choice') and not node.text.strip():
        raise ProjectError(f'{label}: enter dialogue or a choice prompt')
    if node.kind == 'set' or node.kind == 'branch' and not parameters(node)['expression']:
        if not node.variable.strip():
            raise ProjectError(f'{label}: enter a variable name')
    if node.kind == 'background' and node.asset not in assets:
        raise ProjectError(f'{label}: select an imported background image')
    if node.kind == 'dialogue' and not node.character and node.portrait is not None:
        if node.portrait not in assets or not node.speaker.strip():
            raise ProjectError(f'{label}: a portrait needs an imported image and a speaker name')
    if node.kind in ('football', 'grid') and project.game != 'shs':
        raise ProjectError(f'{label}: the supplied native CoD game does not implement {node.kind}')
    if set(node.params) - DEFAULTS[node.kind].keys():
        raise ProjectError(f'{label}: unknown parameters {sorted(set(node.params) - DEFAULTS[node.kind].keys())}')
    p = parameters(node)
    for key, default in DEFAULTS[node.kind].items():
        value = p[key]
        if type(value) is not type(default):
            raise ProjectError(f'{label}: {key} must be {type(default).__name__}')
        if type(value) is int and not -32768 <= value <= 32767:
            raise ProjectError(f'{label}: {key} exceeds the native signed-word range')
        if isinstance(value, str) and ('\0' in value or len(value) > 60000):
            raise ProjectError(f'{label}: invalid text in {key}')
    if node.kind == 'score' and p['owner'] == VARIABLE_OWNER:
        raise ProjectError('Owner -30000 is reserved for multi-scene authoring state')
    if node.kind == 'dialogue':
        validate_presentation(project, node, p, label, characters)
    if node.kind == 'music' and p['then_loop'] != -1:
        if project.game != 'shs':
            raise ProjectError(f'{label}: an intro running into a loop is SHS presentation; CoD has none')
        loop = assets.get(p['then_loop'])
        if loop is None or not loop.addon and (loop.data is None or not is_audio(loop.data)):
            raise ProjectError(f'{label}: the loop after the intro must be an embedded MP3 or WAV')
        if p['then_loop'] == p['resource']:
            raise ProjectError(f'{label}: the loop must be another track than the intro')
    if node.kind in ('relationship', 'score') and p['operation'] not in ('set', 'add'):
        raise ProjectError(f'{label}: property operation must be set or add')
    if node.kind == 'relationship' and not node.character:
        raise ProjectError(f'{label}: choose a reusable character')
    if node.kind in ('random', 'minigames_available', 'cutscene_available', 'x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle', 'word_game', 'football', 'grid', 'shs11_memory', 'shs11_reflex', 'brew_catch', 'claire_round', 'hss_bubbles', 'input', 'relationship',
                     'score') and not p['result'].strip():
        raise ProjectError(f'{label}: enter a result variable')
    if node.kind == 'cutscene':
        validate_cutscene(label, p, assets)
    if node.kind == 'story_object' and not p['clear']:
        if not node.text.strip():
            raise ProjectError(f'{label}: name the item (a player without the picture shows the name)')
        if node.asset is None or node.asset not in assets or (assets[node.asset].data is not None
                                                             and not is_image(assets[node.asset].data)):
            raise ProjectError(f"{label}: choose the picture, an imported image or an add-on's")
    if node.kind == 'random' and p['bound'] <= 0:
        raise ProjectError('Random upper bound must be positive')
    if node.kind == 'minigames_available' and p['for'] not in MINIGAME_QUERIES:
        raise ProjectError('A minigames query is for the X360 games (empty), x360_battle, shs11, brew_catch, claire_round, '
                           'claire2_round, addon_round or hss_bubbles')
    if node.kind == 'claire_round' and not 1 <= p['round'] <= 32767:
        raise ProjectError(f"{label}: the round is its original episode's number x 10 + the round (E018's third: 183), or "
                           "a Secret in the Shadows round's 20000 + case x 100 + part x 10 + round, or an add-on's "
                           f"from its declared range ({ADDON_KEY_BASE} up)")
    if node.kind == 'hss_bubbles':
        try:
            check_round(p['round'])
        except ValueError as error:
            raise ProjectError(f'{label}: {error}') from error
        if any(not isinstance(p[key], str) or not p[key].strip() for key in ('best', 'tutorial')):
            raise ProjectError(f'{label}: best and tutorial are expressions (0 for none)')
    if node.kind == 'x360_diss' and p['tutorial'] not in (0, 1):
        raise ProjectError('Diss Practice tutorial is 0 or 1')
    if node.kind == 'x360_battle':
        rounds = p['rounds']
        if p['tutorial'] not in (0, 1) or not 0 <= p['bonus'] <= 10:
            raise ProjectError('Diss Battle tutorial is 0 or 1, and its bonus 0 to 10')
        if not isinstance(rounds, list) or not all(
                isinstance(r, dict) and isinstance(r.get('target'), str) and isinstance(r.get('words'), list)
                and all(isinstance(w, str) for w in r['words']) for r in rounds):
            raise ProjectError(f'{label}: a Diss Battle round is {{target: a word, words: four words}}')
        if not rounds or any(not r['target'].strip() or len(r['words']) != 4
                             or len({w.strip().lower() for w in r['words']}) != 4 or not all(w.strip() for w in r['words'])
                             for r in rounds):
            raise ProjectError('Each Diss Battle round needs a target and four different words: the rhyme, then three wrong ones')
    if node.kind in ('music', 'sound') and p['resource'] < 0:
        raise ProjectError('Audio resource IDs must be nonnegative')
    music = range(8201, 8210 if project.game == 'cod' else 8233)
    embedded = assets[p['resource']].data if node.kind in ('music', 'sound') and p['resource'] in assets else None
    # (An addon's track is its own to check: only the library has its bytes.)
    from_addon = node.kind in ('music', 'sound') and p['resource'] in assets and bool(assets[p['resource']].addon)
    if node.kind == 'music' and p['resource'] not in music and not from_addon and not (embedded and is_audio(embedded)):
        raise ProjectError('Choose a native music ID for the selected game, or an embedded MP3 or WAV')
    if node.kind == 'sound' and p['resource'] in music:
        raise ProjectError('This ID selects music; use a Music node')
    if node.kind == 'sound' and p['resource'] >= 25000 and not from_addon and not (embedded and is_audio(embedded)):
        raise ProjectError('Embed the sound effect (MP3 or WAV) before using an episode audio ID')
    for resource in ([node.asset] if node.kind in ('background', 'character_art') else
                     [node.portrait] if node.kind == 'dialogue' and not node.character and node.portrait is not None else []):
        if resource in assets and assets[resource].data is not None and not is_image(assets[resource].data):
            raise ProjectError(f'{label}: resource {resource} is audio, not an image')
    if node.kind == 'pan' and p['alignment'] not in (1, 2, 3):
        raise ProjectError('Pan alignment must be 1 (left), 2 (center) or 3 (right)')
    if node.kind in TEXT_KEY_KINDS:
        name = p[TEXT_KEY_KINDS[node.kind]]
        if not name.strip() or name.startswith('$') and not SHARED_KEY.fullmatch(name) or set(name) & set('{}'):
            raise ProjectError(f'{label}: name the stored text, for example answer, or $KEY (letters, digits, _) '
                               'to share it with other episodes')
    for expression in node_expressions(node):
        unknown = expressions.characters(expressions.parse(expression)[0]) - characters.keys()
        if unknown:
            raise ProjectError(f'{label}: unknown character {sorted(unknown)[0]} in an expression')
    if node.kind == 'flag':
        if not 0 <= p['bit'] <= 31:
            raise ProjectError(f'{label}: a property flag is bit 0 to 31')
        if not node.character and p['owner'] == VARIABLE_OWNER:
            raise ProjectError('Owner -30000 is reserved for multi-scene authoring state')
    if node.kind == 'speakers':
        for key in ('player', 'narrator'):
            if p[key] and p[key] not in characters:
                raise ProjectError(f'{label}: unknown {key} character {p[key]}')
    if node.kind in ('expression_default', 'character_art', 'character_name') and not node.character:
        raise ProjectError(f'{label}: choose a reusable character')
    if node.kind == 'expression_default' and node.expression < 0:
        raise ProjectError(f'{label}: choose expression 0 to 4')
    if node.kind == 'character_art' and node.asset not in assets:
        raise ProjectError(f'{label}: select an imported portrait image')
    if node.kind == 'character_name' and not node.text.strip():
        raise ProjectError(f'{label}: enter the new name')
    if node.kind == 'picker':
        looks = p['characters']
        most = 10 if project.options.get('big_pickers') else 5      # BREW's pickers of up to ten photos (owner, 2026-11-09)
        if not 1 <= len(looks) <= most or any(not isinstance(value, str) or value not in characters for value in looks):
            raise ProjectError(f'{label}: choose one to {"ten" if most == 10 else "five"} reusable characters whose portraits '
                               'are the looks' + ('' if most == 10 else ' (up to ten with the ten-photo picker setting)'))
        if not p['result'].strip():
            raise ProjectError(f'{label}: enter a result variable')
    if node.kind in HD_KINDS:
        validate_hd_node(project, node, p, label, assets)
    claire_query = node.kind == 'minigames_available' and p.get('for') in ('claire_round', 'claire2_round', 'addon_round')
    if node.kind in SHS_ONLY_KINDS and project.game != 'shs' and not claire_query:
        raise ProjectError(f'{label}: the CoD game has no {node.kind.replace("_", " ")} service')
    if (node.kind in COD_ONLY_KINDS or claire_query) and project.game != 'cod':
        raise ProjectError(f"{label}: Claire Hart's rounds are Cause of Death's")
    from .addons import node_addon
    needed = node_addon(project, node.kind)
    if (needed is not None and not any(entry['id'] == needed for entry in project.addons)
            and project.pack_id not in TRANSLATION_PACKS):     # (a translator declares its own)
        # Its game plays from that add-on's art, so the episode needs it to play (owner, 2026-11-09).
        raise ProjectError(f'{label}: add the {needed} add-on (as the primary or an extra)')
    if node.kind == 'open_url' and not p['url'].strip():
        raise ProjectError(f'{label}: enter the link to open')
    if node.kind == 'append_text' and len(node.text) > 400:
        raise ProjectError(f'{label}: append at most 400 characters at a time')
    if node.kind == 'survey':
        answers, results = p['answers'], p['results']
        if not 1 <= len(answers) <= 32 or any(not isinstance(a, str) or not a.strip() for a in answers):
            raise ProjectError(f'{label}: a survey sends 1 to 32 answers, each a numeric expression')
        if len(results) > 32 or any(not isinstance(r, str) or not r.isidentifier() for r in results):
            raise ProjectError(f'{label}: survey results are at most 32 variable names')
    if node.kind == 'football':
        for key in ('home_result', 'away_result'):
            if p[key] and not p[key].isidentifier():
                raise ProjectError(f'{label}: {key} must be a variable name')
    if node.kind == 'nr_arena':
        from . import nr_arena
        nr_arena.validate(p)
    if node.kind == 'shs11_reflex':
        minigames.validate_reflex_icons(p, {a.id for a in project.assets if a.data is not None and is_image(a.data)})
    if node.kind == 'grid' and p['part_score'] and not p['part_score'].isidentifier():
        raise ProjectError(f'{label}: part_score must be a variable name')
    if node.kind == 'quest':
        if not 0 <= p['number'] < MAX_QUESTS:
            raise ProjectError(f'{label}: a quest number is 0 to {MAX_QUESTS - 1}')
        if '\n' in p['title'] or len(p['title']) > 80:
            raise ProjectError(f'{label}: a quest title is one line of at most 80 characters')
    if node.kind == 'journal_updated':
        if p['sound'] != -1 and p['sound'] < 0:
            raise ProjectError(f'{label}: the sound is a resource, or -1 for none')
    if node.kind in ('word_game', 'football', 'grid', 'shs11_memory', 'shs11_reflex', 'brew_catch'):
        minigames.validate(node.kind, p)
    if node.kind == 'grid':
        for key in ('left_character', 'right_character'):
            if p[key] and p[key] not in characters:
                raise ProjectError(f'{label}: unknown grid character')


def validate_cutscene(label, p, assets):
    """A cutscene node's spec is an asset, in the project or an addon; an embedded one is checked, with what it draws and plays."""
    from exp_runtime.cutscene_spec import read_spec
    asset = assets.get(p['spec']) if type(p['spec']) is int else None
    if asset is None:
        raise ProjectError(f'{label}: choose a cutscene from the project or an add-on')
    if asset.data is None:
        return
    try:
        spec = read_spec(asset.data)
    except ValueError as error:
        raise ProjectError(f'{label}: {error}') from error
    for resource in ([item['image'] for item in spec['shots'] + spec.get('overlays', [])]
                     + [item['sound'] for item in spec.get('sounds', [])]):
        if resource not in assets:
            raise ProjectError(f'{label}: the cutscene uses resource {resource}, which isn\'t in the project')


def validate_presentation(project, node, p, label, characters):
    """A dialogue line's shshd-runtime presentation: a second speaker, a named line's bubble colour, an emoticon."""
    if not (p['partner'] or p['bubble'] or p['emoticon']):
        return
    if project.game != 'shs':
        raise ProjectError(f'{label}: second speakers, bubble colours and emoticons are SHS presentation; CoD has none')
    portrait = bool(node.character) or node.portrait is not None
    if p['partner']:
        partner = characters.get(p['partner'])
        if partner is None:
            raise ProjectError(f'{label}: unknown second speaker {p["partner"]}')
        if not portrait:
            raise ProjectError(f'{label}: a second speaker joins a line with a portrait')
        if p['partner'] == node.character:
            raise ProjectError(f'{label}: the second speaker must be another character')
        if partner.portrait is None and not (partner.expressions and None not in partner.expressions):
            raise ProjectError(f'{label}: the second speaker needs a portrait')
        if not 0 <= p['partner_expression'] <= 4:
            raise ProjectError(f'{label}: choose the second speaker\'s expression 0 to 4')
    if p['bubble']:
        if not 1 <= p['bubble'] <= 3:
            raise ProjectError(f'{label}: a bubble colour is 1 (blue), 2 (pink) or 3 (gray)')
        if portrait or not node.speaker.strip():
            raise ProjectError(f'{label}: a bubble colour is for a named line without a portrait')
    if p['emoticon']:
        if not 1 <= p['emoticon'] <= len(EMOTICONS):
            raise ProjectError(f'{label}: an emoticon is 1 to {len(EMOTICONS)}')
        if not portrait:
            raise ProjectError(f'{label}: an emoticon shows over a speaker\'s portrait')
        if project.emoticons[p['emoticon'] - 1] is None:
            raise ProjectError(f'{label}: choose an image for the {EMOTICONS[p["emoticon"] - 1]} emoticon '
                               '(Emoticon images)')


def presentation_marks(p, characters):
    """The global numbers a dialogue line sets for its presentation, as (key, value); each is cleared after it."""
    marks = []
    if p['partner']:
        marks += [(DUET_KEYS[0], characters[p['partner']] + 1), (DUET_KEYS[1], p['partner_expression'])]
    if p['bubble']:
        marks.append((BUBBLE_KEY, p['bubble']))
    if p['emoticon']:
        marks.append((EMOTICON_KEY, p['emoticon']))
    return marks


def presentation_record(project):
    """Resource 3's members for the presentation the project uses (exp_runtime.presentation), {} for none."""
    dialogue = [parameters(n) for n in project.nodes if n.kind == 'dialogue']
    record = {}
    if any(p['partner'] for p in dialogue):
        record['duet'] = list(DUET_KEYS)
    if any(p['bubble'] for p in dialogue):
        record['narration_theme'] = BUBBLE_KEY
    if any(p['emoticon'] for p in dialogue):
        record['portrait_effects'] = dict(key=EMOTICON_KEY, images=list(project.emoticons))
    loops = {str(p['resource']): p['then_loop'] for p in (parameters(n) for n in project.nodes if n.kind == 'music')
             if p['then_loop'] != -1}
    if loops:
        record['music_loops'] = loops
    if any(node.kind == 'quest' for node in project.nodes) and (project.game == 'cod' or project.pack_id in TRANSLATION_PACKS):
        # A CoD story's or a translation's quests, under the episode's own keys (Claire Hart: Secret in the Shadows' case
        # journal, owner 2026-11-24); an SHS Creator story declares its journal below, with its stats.
        title_form, lines_form = journal_forms(project)
        record['journal'] = dict(count=JOURNAL_COUNT_KEY, title=title_form, lines=lines_form, stats=[])
    if project.native or project.pack_id in TRANSLATION_PACKS:
        return record                   # an original episode, or a translation: its game's own tables
    if project.game == 'cod':
        # CoD's declared members (cod/profile.py PRESENTATION_RECORD): the narrator's portrait, and as an SHS episode's the
        # mini-games ask, the primary add-on and the extras' aliases (Claire Hart plan Stage 6, owner 2026-11-24).
        if project.options.get('narration_portrait'):
            record['narration_portrait'] = True
        record['choice_loops'] = True   # Choice Hints read its retry loops (an SHS story's `creator` says the same)
        return _addon_members(project, record)
    if project.game != 'shs':
        return record
    record['creator'] = True            # the Creator's own names table (owner, 2026-11-09)
    art = {addon: dict(sorted(table.items())) for addon, table in sorted(project.optional_art.items()) if table}
    if art:
        record['optional_art'] = art
    if project.journal or any(node.kind == 'quest' for node in project.nodes):
        title_form, lines_form = journal_forms(project)
        record['journal'] = dict(count=JOURNAL_COUNT_KEY, title=title_form, lines=lines_form,
                                 stats=[[stat['label'], stat['key'], stat['prefix']] for stat in project.journal])
    record.update({name: True for name, on in sorted(project.options.items()) if on})
    return _addon_members(project, record)


def _addon_members(project, record):
    """`record` with the members an episode made in the Creator declares for its mini-games and add-ons: `minigames` where
    it plays one (Use Translated Mini-Games then applies), its primary add-on, and its extras' aliases."""
    if any(node.kind in ('minigames_available', 'brew_catch', 'shs11_memory', 'shs11_reflex', 'x360_slot', 'x360_leash',
                         'x360_puzzle', 'x360_diss', 'x360_battle', 'claire_round', 'hss_bubbles') for node in project.nodes):
        record['minigames'] = True
    from .model import primary_addon
    primary = primary_addon(project)
    if primary is not None:
        record['addons'] = dict(primary=primary['id'], edition=primary.get('edition', ''))
    # An extra add-on's pictures and sounds keep their numbers, aliased to it: the add-ons reuse numbers, and an episode reads a
    # number from the first add-on it lists that has it, the primary.
    first = project.addons[0]['id'] if project.addons else None
    aliases = {str(asset.id): [asset.addon, asset.id] for asset in sorted(project.assets, key=lambda a: a.id)
               if asset.addon and asset.addon != first}
    if aliases:
        record['aliases'] = aliases
    return record


def validate_hd_node(project, node, p, label, assets):
    if project.game != 'shs':
        raise ProjectError(f'{label}: Faceplace and the Decision Tree are SHS HD features; CoD has neither')
    kind = node.kind
    if kind == 'faceplace':
        if p['action'] not in FACEPLACE_ACTIONS:
            raise ProjectError(f'{label}: Faceplace action must be one of {", ".join(FACEPLACE_ACTIONS)}')
        if p['action'] == 'default_name' and (not SHARED_KEY.fullmatch(p['key']) or not node.text.strip()):
            raise ProjectError(f'{label}: a default name needs a $KEY and the name')
    if kind == 'faceplace_post' and (not node.text.strip() or node.expression < 0):
        raise ProjectError(f'{label}: a post needs text and expression 0 to 4')
    if kind == 'faceplace_link':
        if not node.text.strip():
            raise ProjectError(f'{label}: enter the text shown under the post')
        if node.asset is not None and (node.asset not in assets or assets[node.asset].data is not None
                                       and not is_image(assets[node.asset].data)):
            raise ProjectError(f'{label}: the photo must be an imported image')
    if kind == 'tree' and p['action'] not in TREE_ACTIONS:
        raise ProjectError(f'{label}: Decision Tree action must be one of {", ".join(TREE_ACTIONS)}')
    if kind == 'tree_node':
        if p['type'] not in TREE_EXITS:
            raise ProjectError(f'{label}: tree scene type must be 1202 to 1223')
        if p['condition'] and (p['condition'] not in TREE_CONDITIONS or p['type'] not in range(1219, 1224)):
            raise ProjectError(f"{label}: a condition is one of Football Star's native tests (75 to 104) "
                               'on a branch type 1219-1223')
        if p['condition'] and p['width']:
            raise ProjectError(f'{label}: a conditional branch has no width')
    if kind == 'tree_result' and not 0 <= p['index'] < 5:
        raise ProjectError(f'{label}: a result is 0 to 4')


def validate_tree_pairing(project, nodes):
    """Native `addNode` and `addResult` alternate: a scene of a waiting type takes exactly one result before the next scene,
    and a result only follows such a scene (SHSDTView prints assertions otherwise). Checked along every graph path."""
    def adds_scene(node):
        return node.kind == 'tree_node' or node.kind == 'tree' and parameters(node)['action'] == 'join'
    if not any(adds_scene(n) or n.kind == 'tree_result' for n in project.nodes):
        return
    seen, work = set(), [(project.start, None)]       # state: the waiting scene's result count, or None
    while work:
        key, waiting = work.pop()
        if (key, waiting) in seen or key not in nodes:
            continue
        seen.add((key, waiting))
        node = nodes[key]
        p, label = parameters(node), node.label or node.id
        if adds_scene(node):
            if waiting is not None:
                raise ProjectError(f'{label}: the tree scene before it still waits for a Tree result')
            waiting = TREE_EXITS[p['type']] if node.kind == 'tree_node' and p['type'] in TREE_AWAITING else None
        elif node.kind == 'tree_result':
            if waiting is None:
                raise ProjectError(f'{label}: a Tree result must follow a tree scene that waits for one (types 1209-1223)')
            if p['index'] >= waiting:
                raise ProjectError(f'{label}: result {p["index"]} does not exist; that scene has {waiting}')
            waiting = None
        work.extend((target, waiting) for _, target in node.links())


def validate(project: Project):
    validate_structure(project)
    if project.native:
        from .native import validate_native
        validate_native(project)
        return
    if not project.title.strip():
        raise ProjectError('Give the episode a title')
    nodes = {node.id: node for node in project.nodes}
    if project.start not in nodes:
        raise ProjectError('Choose a valid starting node')
    assets = {a.id: a for a in project.assets}
    characters = {c.id: c for c in project.characters}
    implicit = {(n.speaker, n.portrait, n.theme) for n in project.nodes
                if n.kind == 'dialogue' and not n.character and n.portrait is not None}
    if len(implicit) + len(characters) > 199:
        raise ProjectError('The native character table allows 199 portrait speakers plus the narrator')
    for c in project.characters:
        for resource in (c.portrait, *c.expressions):
            if resource is not None and resource not in assets:
                raise ProjectError(f'{c.name}: select an imported character image')
    for name, resource in zip(EMOTICONS, project.emoticons):
        if resource is not None and (resource not in assets or assets[resource].data is not None
                                     and not is_image(assets[resource].data)):
            raise ProjectError(f'The {name} emoticon needs an imported image')
    for node in project.nodes:
        try:
            validate_node(project, node, nodes, assets, characters)
        except (AttributeError, KeyError, TypeError, ValueError, IndexError) as error:
            if isinstance(error, ProjectError):
                raise
            # (a table of the wrong shape, which only an assistant's edit or one by hand can make: audit CRE-4)
            raise ProjectError(f'{node.label or node.id}: a field of this {node.kind} node has the wrong kind of value '
                               f'({error})') from error
    record = presentation_record(project)
    owned = set(record.get('duet', ())) | {record.get('narration_theme')} | {record.get('portrait_effects', {}).get('key')}
    for node in project.nodes:
        p = parameters(node)
        if (node.kind == 'score' or node.kind == 'flag' and not node.character) and p['owner'] == 0 \
                and p['key'] in owned:
            # A translation (tools/translate x360.py) may set these numbers itself, when no line's option does.
            raise ProjectError(f'{node.label or node.id}: owner 0 key {p["key"]} holds a line\'s second speaker, '
                               'bubble colour or emoticon in this episode; use another key')
    loops = {}
    for p in (parameters(n) for n in project.nodes if n.kind == 'music'):
        if loops.setdefault(p['resource'], p['then_loop']) != p['then_loop']:
            raise ProjectError(f'Music {p["resource"]} runs into a loop in one node but not the same way in another; '
                               'an intro always runs into one loop')
    validate_tree_pairing(project, nodes)
    validate_calendars(project, nodes)
    asked = {parameters(n)['for'] for n in project.nodes if n.kind == 'minigames_available'}
    for node in project.nodes:
        wants = QUERY_FOR.get(node.kind)
        if node.kind == 'claire_round' and parameters(node)['round'] >= ADDON_KEY_BASE:
            wants = 'addon_round'               # (an add-on's: CUSTOM_ADDONS_PLAN.md A2)
        elif node.kind == 'claire_round' and parameters(node)['round'] >= SHADOWS_KEY_BASE:
            wants = 'claire2_round'             # (a Secret in the Shadows round asks for ch2rounds)
        if wants is not None and wants not in asked:
            raise ProjectError(f'{node.label or node.id}: put it behind a Real minigames? node asking about '
                               f'{QUERY_NAMES[wants]}, so a player without it takes your other path')
    both = text_keys(project) & set(variable_names(project))  # Also validates all expression syntax before writing.
    if both:
        raise ProjectError(f'{sorted(both)[0]} names both a stored text and a number; rename one of them')
    automatic = {n.id: n for n in project.nodes if n.kind not in INPUT_GATES | {'end'}}
    degrees = {key: 0 for key in automatic}
    for node in automatic.values():
        for _, target in node.links():
            if target in degrees: degrees[target] += 1
    ready, visited = [key for key, degree in degrees.items() if degree == 0], 0
    while ready:
        node = automatic[ready.pop()]
        visited += 1
        for _, target in node.links():
            if target in degrees:
                degrees[target] -= 1
                if degrees[target] == 0: ready.append(target)
    if visited != len(automatic):
        raise ProjectError('An automatic loop needs a dialogue, choice or other input gate')

class _Assembler:
    def __init__(self):
        self.words = bytearray()
        self.strings = {}
        self.code = []
        self.labels = {}
        self.text_buffer = False    # Append text's scratch text, one per script that has such a node (`finish`)

    def text(self, value):
        if value not in self.strings:
            try:
                encoded = value.encode('latin-1') + b'\0'
            except UnicodeError as error:
                raise ProjectError('Story text must fit the native Latin-1 encoding; '
                                   'use straight quotes/dashes instead of curly punctuation or emoji') from error
            self.strings[value] = len(self.words) // 2
            self.words.extend(encoded + (b'\0' if len(encoded) % 2 else b''))
        return self.strings[value]

    def emit(self, op, arg=None):
        self.code.append((op, arg))

    def table(self, values):
        result = len(self.words) // 2
        for value in values:
            if type(value) is not int or not -32768 <= value <= 65535:
                raise ProjectError('Native table value exceeds a word')
            self.words.extend(struct.pack('>H', value & 65535))
        return result

    def call(self, service, *args):
        for arg in args:
            self.emit(0x1a, arg)
        self.emit(0x1f, service << 8 | len(args))

    def jump(self, target):
        self.emit(0x29, target)

    def jump_if(self, target):
        # Conditional instructions use relative PCs. Skip an absolute jump
        # on false, keeping long/backward graph edges independent of offsets.
        self.emit(0x2b, 2)
        self.jump(target)

    def finish(self, group=''):
        if self.text_buffer:
            # Last in the script's data, so a text too long for it runs off the end, which stops the story at the Append text
            # node; before the scene's other texts, it wrote over those and the story stopped a pass later (audit CRE-1).
            self.labels[TEXT_BUFFER] = self.table([0] * TEXT_BUFFER_WORDS)
        if len(self.words) // 2 >= 0x7000 or len(self.code) > 32767:
            much = 'text' if len(self.words) // 2 >= 0x7000 else 'story'
            raise ScriptTooLong(f'{group or "The episode"} holds too much {much} for one script (about 57,000 characters or '
                                '32,767 steps at most): give some of its nodes another Scene group')
        code = bytearray()
        for op, arg in self.code:
            code.append(op)
            if arg is not None:
                value = self.labels[arg] if not isinstance(arg, int) else arg
                code.extend(struct.pack('>H', value & 65535))
        result = (b'kiwi\x02\x00\x00' + struct.pack('>4H', len(self.words) // 2, 0, 0, len(self.code))
                  + self.words + code)
        return decode_program(bytes(result)).to_bytes()


@dataclass
class Compilation:
    data: bytes
    locations: dict[int, dict[str, int]]
    variables: dict[str, int]
    shared_variables: bool
    characters: dict[str, int]


# Cause of Death's own colours (owner, 2026-11-19; scanned in 60 of its episodes): every character 1, its grey box with a slanted
# name, and 3 for an upright name (its narrator, and Holiday Interlude's Ghostly Specter); its pink-red 2 and 0 never. A CoD
# project's colours come out as one of those two: 3 stays, anything else is 1. SHS keeps all four.
COD_THEMES = {1: 'Standard', 3: 'Upright name'}
# SHS's (character number 651, docs/UI_FIDELITY.md `FUN_000a81d8`): 1 blue, 2 pink, 3 gray, anything else (0) gold.
SHS_COLOURS = [('Gold', 0), ('Blue', 1), ('Pink', 2), ('Gray', 3)]


def game_theme(project, theme):
    """The colour (character number 651) a line or character of `project` is given: in CoD, 3 or 1 (COD_THEMES)."""
    return (3 if theme == 3 else 1) if project.game == 'cod' else theme


SPEAKER_TYPE_NUMBERS = {'person': 0, 'blue': 1, 'pink': 2, 'gray': 3}


def speaker_record(project, characters):
    """The episode's speaker key (resource 10, exp_runtime.episode_speakers; GENDER_KEY_PLAN.md G4), as
    (characters by script number, names), or None when nothing is set: what Story UI's Surviving High School look over a
    Cause of Death story colours each speaker. A typed character by their number; a character with no art speaks named
    lines, so by name too; Speaker names by name, and a one-off portrait speaker of that name by number. A name is keyed
    in every language the episode carries, as the line shows it (a translated name is still theirs)."""
    from exp_runtime.episode_languages import STORY_LANGUAGES
    if project.game != 'cod' or project.native:
        return None
    by_number, names = {}, {}

    def every_language(key, fallback):
        texts = {translated(project, key, fallback), fallback}
        texts |= {project.locales.get(code, {}).get(key) or '' for code in STORY_LANGUAGES}
        return {' '.join(text.split()) for text in texts if text and text.strip()}

    artless = artless_characters(project)
    for c in project.characters:
        if c.speaker_type is None:
            continue
        by_number[characters[c.id]] = SPEAKER_TYPE_NUMBERS[c.speaker_type]
        if c.id in artless:
            for name in every_language(f'character.{c.id}.name', c.name):
                names.setdefault(name, SPEAKER_TYPE_NUMBERS[c.speaker_type])
    typed = project.speaker_names
    for key, number in characters.items():          # (one-off portrait speakers: (name, portrait, theme))
        if isinstance(key, tuple) and typed.get(key[0]) in ('blue', 'pink', 'gray'):
            by_number[number] = SPEAKER_TYPE_NUMBERS[typed[key[0]]]
    for name, kind in typed.items():
        names[name] = SPEAKER_TYPE_NUMBERS[kind]
    for node in project.nodes:                      # (their name as each language shows it)
        if node.speaker in typed and not node.character:
            for name in every_language(f'node.{node.id}.speaker', node.speaker):
                names.setdefault(name, SPEAKER_TYPE_NUMBERS[typed[node.speaker]])
    return (by_number, names) if by_number or names else None


def artless_characters(project):
    """{id: character} of the characters that never show a portrait: none of their own, no expression images, and no node
    that gives them art or a new name mid-episode (character art 72, a look picked 73, rename 49). Their lines compile as
    named lines (service 76), so the name plate says who speaks: the native panel draws a line by a character with no
    art in the no-portrait layout but leaves the previous line's name on it (engine.dialogue_presentation)."""
    changed = {n.character for n in project.nodes if n.kind in ('character_art', 'character_name', 'picker')}
    changed |= {key for n in project.nodes if n.kind == 'picker' for key in n.params.get('characters', ())}
    return {c.id: c for c in project.characters
            if c.portrait is None and not any(value is not None for value in c.expressions) and c.id not in changed}


def _character_bank(project, resources):
    slots, definitions = {}, []
    assets = {asset.id: asset for asset in project.assets}
    for c in project.characters:
        portrait = c.portrait if c.portrait is not None else -1
        if c.expressions and any(value is not None for value in c.expressions):
            variants = [value if value is not None else c.portrait for value in c.expressions]
            if all(value == portrait + i for i, value in enumerate(variants)):
                pass  # A native base bank already provides the five consecutive slots.
            else:
                if any(value is None or assets[value].data is None for value in variants):
                    raise ProjectError(f'{c.name}: custom expression sets require embedded images in all five slots')
                portrait = next((base for base in range(26000, 32763, 5)
                                 if not set(range(base, base + 5)).intersection(set(resources) | set(assets))), None)
                if portrait is None: raise ProjectError('No space for the character expression bank')
                resources.update({portrait + i: assets[value].data for i, value in enumerate(variants)})
        number = len(definitions) + 1
        slots[c.id] = number
        definitions.append((number, translated(project, f'character.{c.id}.name', c.name), portrait, game_theme(project, c.theme)))
    for name, portrait, theme in sorted({(n.speaker, n.portrait, n.theme) for n in project.nodes
                                       if n.kind == 'dialogue' and not n.character and n.portrait is not None}):
        number = len(definitions) + 1
        slots[name, portrait, theme] = number
        definitions.append((number, name, portrait, game_theme(project, theme)))
    return slots, definitions


def compile_details(project: Project, *, language=None, start=None, include_project=True) -> Compilation:
    project = deepcopy(project)
    if language is not None: project.language = language
    if start is not None:
        if project.native: raise ProjectError('Imported native blocks retain their original entry point')
        project.start = start
    validate(project)
    if project.native:
        from .native import compile_native
        locations = {}
        for node in project.nodes:
            locations.setdefault(node.params['script'], {})[node.id] = node.params['pc']
        return Compilation(compile_native(project), locations, {}, False, {})
    variables = {name: i for i, name in enumerate(variable_names(project))}
    numeric = set(variables)
    written = set()                 # every text the scripts keep (Story Corrections: corrections_record)
    from itertools import count as _count
    sign_labels = _count()
    quest_count = 1 + max((parameters(n)['number'] for n in project.nodes if n.kind == 'quest'), default=-1)
    slots = cycle(FORMAT_SLOTS)
    nodes = {node.id: node for node in project.nodes}
    scenes = sorted({node.scene for node in project.nodes})
    shared = len(scenes) > 1 or bool(project.calendars)          # a calendar's driver is a script of its own
    if len(scenes) > 998: raise ProjectError('At most 998 authored scenes are supported')
    scripts = {scene: 25002 + i for i, scene in enumerate(scenes)} if shared else {scenes[0]: 25001}
    ordinals = {node.id: i for i, node in enumerate(project.nodes)}
    if project.calendars and len(scenes) > 997: raise ProjectError('A project with a calendar has at most 997 scenes')
    # With the shsnr add-on, New Rules' minigame library is linked beside every script (VM_SPEC.md 2.3), whose code and data must
    # stay below it.
    from .nr_arena import LIBRARY_CODE, LIBRARY_DATA
    linked_library = any(entry['id'] == 'shsnr' for entry in project.addons)
    from . import calendar as calendars
    from .calendar_driver import (KINDS as CALENDAR_KINDS, ENDS as CALENDAR_ENDS, Context as CalendarContext, badge_off,
                                  badge_owned, driver, emit_node)
    calendar_context = CalendarContext(project, parameters, ordinals, lambda node_id: scripts[nodes[node_id].scene],
                                       25002 + len(scenes) if project.calendars else None,
                                       lambda key, fallback: translated(project, key, fallback))

    def calendar_hook(asm):
        """The calendar functions' writer for an expression in this script, or None without a calendar."""
        if not project.calendars:
            return None
        return lambda name, args, walk: calendars.emit_function(calendars.emitter(asm), name, args, walk,
                                                                calendar_context.templates, calendar_context.by_name)
    resources = {asset.id: asset.data for asset in project.assets if asset.data is not None}
    characters, definitions = _character_bank(project, resources)
    nameless = artless_characters(project)
    locations = {}

    def initialize(asm):
        asm.call(75, 0); asm.call(74, 0); asm.call(72, 0, -1)
        for number, name, portrait, theme in definitions:
            asm.call(64, number, asm.text(name)); asm.call(72, number, portrait)
            asm.call(52, number, 651, theme)

    def route(asm, source_scene, target):
        target_node = nodes[target]
        if source_scene == target_node.scene:
            asm.jump(target)
        else:
            asm.call(52, VARIABLE_OWNER, -1, ordinals[target])
            asm.call(10, scripts[target_node.scene], 0)
            asm.emit(0x33)

    if shared:
        boot = _Assembler()
        initialize(boot)
        for address in variables.values(): boot.call(52, VARIABLE_OWNER, address, 0)
        route(boot, None, project.start)
        resources[25001] = boot.finish()
    for scene in scenes:
        asm = _Assembler()
        if not shared:
            asm.words.extend(b'\0\0' * len(variables))
            initialize(asm)
            asm.jump(project.start)
        else:
            for node in project.nodes:
                if node.scene == scene:
                    asm.call(53, VARIABLE_OWNER, -1); asm.emit(0x21)
                    asm.emit(0x1a, ordinals[node.id]); asm.emit(0x0a); asm.jump_if(node.id)
            asm.emit(0x33)  # Only the compiler's explicit scene-entry selectors can arrive here.
        script_id = scripts[scene]
        locations[script_id] = {}

        def read_variable(name):
            if shared:
                asm.call(53, VARIABLE_OWNER, variables[name]); asm.emit(0x21)
            else:
                asm.emit(0x40, variables[name])

        def store_variable(name):
            # Stack result -> A, then the destination and value in native order.
            asm.emit(0x03)
            if shared:
                asm.emit(0x1a, VARIABLE_OWNER); asm.emit(0x1a, variables[name]); asm.emit(0x07)
                asm.emit(0x1f, 52 << 8 | 3)
            else:
                asm.emit(0x1a, variables[name]); asm.emit(0x07); asm.emit(0x3e); asm.emit(0x15)

        def expression(value):
            expressions.emit(asm, expressions.parse(value)[0], read_variable, characters.__getitem__, calendar_hook(asm))
        calendar_context.expression = lambda _asm, value: expression(value)

        def store_word(address):
            # Stack value -> data word `address`, as a single-scene variable is stored.
            asm.emit(0x03); asm.emit(0x1a, address); asm.emit(0x07); asm.emit(0x3e); asm.emit(0x15)

        def formatted(value):
            """A text reference. `{expression}` placeholders first format the text into a dynamic slot (service 0),
            whose handle is the reference; slots rotate so that one call's texts never share one."""
            spans = placeholders(value, numeric)
            if not spans:
                return asm.text(value)
            slot = next(slots)
            pattern, values = format_pattern(value, spans)
            asm.emit(0x1a, 1 - slot); asm.emit(0x1a, asm.text(pattern))
            for item in values:
                if isinstance(item, int): asm.emit(0x1a, item)
                elif isinstance(item, tuple) and item and item[0] == 'sign':
                    rise, done = ('sign', next(sign_labels)), ('signed', next(sign_labels))
                    expressions.emit(asm, item[1], read_variable, characters.__getitem__)
                    asm.emit(0x1a, 0); asm.emit(0x0c); asm.jump_if(rise)
                    asm.emit(0x1a, asm.text('')); asm.jump(done)
                    asm.labels[rise] = len(asm.code); asm.emit(0x1a, asm.text('+'))
                    asm.labels[done] = len(asm.code)
                else: expressions.emit(asm, item, read_variable, characters.__getitem__, calendar_hook(asm))
            if len(values) > 253: raise ProjectError('A text can format at most 253 values')
            asm.emit(0x1f, 0 << 8 | len(values) + 2)
            return 0x7ff5 + slot

        for node in project.nodes:
            if node.scene != scene: continue
            asm.labels[node.id] = locations[script_id][node.id] = len(asm.code)
            p = parameters(node)
            base = f'node.{node.id}.'
            def text(field, fallback=None, *, raw=False, plain=False):
                """The translated field; a reference unless raw. Minigame tables keep plain references, read later."""
                key = base + field if field in ('text', 'speaker') else base + 'param.' + field
                if fallback is None: fallback = getattr(node, field) if field in ('text', 'speaker') else p[field]
                value = translated(project, key, fallback)
                return value if raw else asm.text(value) if plain else formatted(value)
            def character(field='character'):
                key = node.character if field == 'character' else p[field]
                return characters[key] if key else 0
            kind = node.kind
            if kind == 'dialogue':
                marks = presentation_marks(p, characters)
                for key, value in marks: asm.call(54, key, value)
                if node.character in nameless:
                    # (a character with no art at all speaks as a named line: through service 13 the native panel
                    # takes the no-portrait layout but keeps the name the line before left; HSS translation, 2026-11-30)
                    name = translated(project, f'character.{node.character}.name', nameless[node.character].name)
                    asm.call(76, formatted(name), text('text'))
                elif node.character or node.portrait is not None:
                    who = character() if node.character else characters[node.speaker, node.portrait, node.theme]
                    asm.call(13, text('text'), who, node.expression)
                elif node.speaker:
                    asm.call(76, text('speaker'), text('text'))
                elif NARRATOR in variables:
                    narration = text('text')    # The narrator's number is chosen at run time.
                    asm.emit(0x1a, narration); read_variable(NARRATOR); asm.emit(0x1a, 0); asm.emit(0x1f, 13 << 8 | 3)
                else:
                    asm.call(13, text('text'), 0, 0)
                for key, _ in marks: asm.call(54, key, 0)
                if project.calendars: badge_off(asm)
            elif kind == 'choice':
                asm.call(52, 0, 651, game_theme(project, node.theme))
                asm.call(2, text('speaker'), text('text'), node.timeout_ms, node.timeout_option, character(), 0)
                for i, option in enumerate(node.options):
                    label_text = translated(project, base + f'option.{i}', option.text)
                    if option.detail:       # its detail line (engine.OPTION_DETAIL), as a translated story's opening hours
                        label_text += OPTION_DETAIL + translated(project, base + f'option.{i}.detail', option.detail)
                    asm.emit(0x1a, formatted(label_text))
                    asm.emit(0x1a, i); expression(option.condition or '1'); asm.emit(0x1f, 3 << 8 | 3)
                asm.call(4, int(p['shuffle']))
                for i, option in enumerate(node.options):
                    asm.emit(0x21); asm.emit(0x1a, i); asm.emit(0x0a)
                    label = ('choice', node.id, i)
                    asm.jump_if(label)
                asm.emit(0x33)  # Preserve unexpected native outcomes; no invented answer.
                for i, option in enumerate(node.options):
                    asm.labels[('choice', node.id, i)] = len(asm.code)
                    if option.hint:         # Choice Hints' silent mark (CHOICE_HINTS_PLAN.md W9): service 79, no sound plays
                        asm.call(79, HINT_MARK_NAMES[option.hint])
                    if project.calendars: badge_off(asm)
                    route(asm, scene, option.target)
            elif kind == 'background':
                asm.call(11, p['variant'], node.asset)
            elif kind == 'set':
                expression(_node_expression(node)); store_variable(node.variable)
            elif kind in ('branch', 'text_branch'):
                if kind == 'text_branch':
                    asm.call(47, asm.text(text_key(p['variable'])), asm.text(''), -1)
                    asm.call(24, 0x7ff5, text('equals'))
                    asm.emit(0x21)
                elif p['expression']:
                    expression(p['expression'])
                else:
                    read_variable(node.variable); asm.emit(0x1a, node.value)
                    asm.emit({'==': 0x0a, '!=': 0x0b, '<': 0x0e, '<=': 0x0f, '>': 0x0c, '>=': 0x0d}[node.operator])
                yes = ('yes', node.id)
                asm.jump_if(yes); route(asm, scene, node.otherwise)
                asm.labels[yes] = len(asm.code); route(asm, scene, node.next)
            elif kind in ('music', 'sound', 'stop_audio'):
                if kind == 'music': asm.call(80, p['resource'], int(p['loop']))
                elif kind == 'sound': asm.call(79, p['resource'])
                else: asm.call(81, p['channel'])
            elif kind in ('relationship', 'score'):
                owner, key = (character(), 407) if kind == 'relationship' else (p['owner'], p['key'])
                keyed = kind == 'score' and p['key_expression'].strip()
                def push_key():         # (a score's key may be an expression: a pair's stored strength, HSS Matchmaker)
                    if keyed: expression(p['key_expression'])
                    else: asm.emit(0x1a, key)
                def read():
                    asm.emit(0x1a, owner); push_key(); asm.emit(0x1f, 53 << 8 | 2); asm.emit(0x21)
                asm.emit(0x1a, owner); push_key()
                def value():
                    if kind == 'score' and p['expression']: expression(p['expression'])
                    else: asm.emit(0x1a, p['value'])
                if p['operation'] == 'add':
                    read(); value(); asm.emit(0x50)
                else: value()
                asm.emit(0x1f, 52 << 8 | 3)
                if kind == 'relationship':
                    asm.call(52, owner, 629, int(p['hide']))
                    if p['romantic']: asm.call(54, 601, owner)
                elif p['notification']: asm.call(88, text('notification'))
                read(); store_variable(p['result'])
            elif kind == 'input':
                asm.call(17, text('speaker'), text('prompt'), text('default'))
                asm.call(46, asm.text(text_key(p['result'])), 0x7ff5)
                if project.calendars: badge_off(asm)
            elif kind == 'title':
                if project.calendars: badge_off(asm)
                asm.call(8, text('text'), text('subtitle'), p['background'], p['flag'])
            elif kind == 'message':
                asm.call(33, text('title'), text('text'), p['flag'])
                if project.calendars: badge_off(asm)
            elif kind == 'notice': asm.call(88, text('text'))
            elif kind == 'emphasis': asm.call(89)
            elif kind == 'scene_label':
                if p['icon_expression'].strip():        # its icon from the story's state, as BREW's time badges (plan Stage 3, 2)
                    expression(p['icon_expression']); asm.emit(0x1a, text('text') if node.text else -1)
                    asm.emit(0x1f, 90 << 8 | 2)
                else:
                    asm.call(90, p['icon'], text('text') if node.text else -1)
                if project.calendars: badge_owned(asm)
            elif kind in CALENDAR_KINDS:
                emit_node(asm, calendar_context, node, p, expression)
            elif kind == 'nr_arena':
                from . import nr_arena
                nr_arena.emit(asm, p, lambda field, value, raw=False: text(field, value, raw=raw, plain=not raw),
                              character('character') if node.character else 0, lambda: store_variable(p['result']),
                              ('nr_arena', node.id))
            elif kind == 'quest':
                # Its title and lines under the episode's own keys, and the count past the highest quest the project sets.
                title_form, lines_form = journal_forms(project)
                asm.call(46, asm.text(title_form % p['number']), text('title'))
                asm.call(46, asm.text(lines_form % p['number']), text('text'))
                asm.call(54, JOURNAL_COUNT_KEY, quest_count)
            elif kind == 'journal_updated':
                if p['sound'] != -1: asm.call(79, p['sound'])
                asm.call(90, p['icon'], text('text', node.text or JOURNAL_UPDATED))
                if project.calendars: badge_owned(asm)
            elif kind == 'pan': asm.call(97, int(p['automatic']), p['alignment'])
            elif kind == 'transition': asm.call(16, p['selector'])
            elif kind == 'close_dialogue': asm.call(39)
            elif kind == 'random':
                asm.call(27, p['bound']); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'minigames_available':
                # Each game asks its own (MINIGAME_QUERIES): an SHSHD Runtime that has the X360 games (201) but not the
                # Diss Battle, SHS '11's games or the catch game would stop at their services.
                selector = MINIGAME_QUERIES[p.get('for', '')]
                asm.call(70, selector); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'cutscene_available':
                asm.call(70, CUTSCENE_QUERY); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'cutscene':
                asm.call(CUTSCENE, p['spec'])
            elif kind == 'x360_slot':
                asm.call(X360_SLOT); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'x360_leash':
                asm.call(X360_LEASH); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'x360_puzzle':
                asm.call(X360_PUZZLE); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'x360_diss':
                asm.call(X360_DISS, p['tutorial']); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'x360_battle':
                # Service 222: tutorial, bonus, round count, then a table of five text references a round (target, the
                # rhyme, three wrong words), as SHS '11's Memory passes its rounds.
                refs = []
                for i, record in enumerate(p['rounds']):
                    refs.append(text(f'rounds.{i}.target', record['target'], plain=True))
                    refs.extend(text(f'rounds.{i}.words.{j}', word, plain=True) for j, word in enumerate(record['words']))
                asm.call(X360_BATTLE, p['tutorial'], p['bonus'], len(p['rounds']), asm.table(refs))
                asm.emit(0x21); store_variable(p['result'])
            elif kind == 'claire_round':
                asm.call(CLAIRE_ROUND, p['round']); asm.emit(0x21); store_variable(p['result'])
            elif kind == 'hss_bubbles':
                # Service 227: the round (its text, compact JSON), the best so far, whether to offer the tutorial.
                spec = json.dumps(p['round'], separators=(',', ':'), ensure_ascii=True)
                asm.emit(0x1a, asm.text(spec))                # (plain: JSON's braces are no placeholders)
                expression(p['best']); expression(p['tutorial'])
                asm.emit(0x1f, HSS_BUBBLES << 8 | 3)
                asm.emit(0x21); store_variable(p['result'])
            elif kind == 'brew_catch':
                branches = [(n.operator, n.value) for n in project.nodes
                            if n.kind == 'branch' and n.variable == p['result']]
                minigames.emit_catch(asm, p, minigames.catch_sizes(p, catch_library_sizes(project)),
                                     minigames.catch_cuts(p, branches))
                asm.emit(0x21); store_variable(p['result'])
            elif kind in ('word_game', 'football', 'grid', 'shs11_memory', 'shs11_reflex'):
                localized = deepcopy(p)
                for field in ('good', 'bad', 'instructions'):
                    if field in localized:
                        localized[field] = [text(f'{field}.{i}', v, raw=True) for i, v in enumerate(p[field])]
                for field in ('problems', 'tutorials', 'rounds'):
                    for i, record in enumerate(localized.get(field, [])):
                        for key, value in list(record.items()):
                            if isinstance(value, str): record[key] = text(f'{field}.{i}.{key}', value, raw=True)
                            elif key == 'words':
                                record[key] = [text(f'{field}.{i}.words.{j}', word, raw=True)
                                               for j, word in enumerate(value)]
                minigames.validate(kind, localized)
                minigames.emit(asm, kind, p, lambda *args, **options: text(*args, plain=True, **options), character)
                asm.emit(0x21); store_variable(p['result'])
                if kind == 'grid' and p['part_score']:
                    asm.call(GRID_PART_SCORE); asm.emit(0x21); store_variable(p['part_score'])     # (read right after 96)
                if kind == 'football':
                    for selector, name in ((1, p['home_result']), (0, p['away_result'])):
                        if name: asm.call(95, selector); asm.emit(0x21); store_variable(name)
            elif kind == 'flag':
                asm.call(50, character() if node.character else p['owner'], p['key'], p['bit'], int(p['value']))
            elif kind == 'speakers':
                player, narrator = (characters[p[key]] if p[key] else 0 for key in ('player', 'narrator'))
                asm.call(74, player); asm.call(75, narrator)
                if NARRATOR in variables:
                    asm.emit(0x1a, narrator); store_variable(NARRATOR)
            elif kind in ('set_text', 'text_default'):
                key = asm.text(text_key(p['key']))
                if kind == 'set_text': asm.call(46, key, text('text'))
                else: asm.call(47, key, text('text'), -1)
            elif kind == 'expression_default': asm.call(5, character(), node.expression)
            elif kind == 'character_art': asm.call(72, character(), node.asset)
            elif kind == 'character_name': asm.call(49, character(), text('text'), int(p['capitalize']))
            elif kind == 'picker':
                looks = [characters[key] for key in p['characters']]
                asm.call(78, text('text'), len(looks), asm.table(looks))
                asm.emit(0x21); store_variable(p['result'])
                if node.character:
                    # The chosen look's portrait base becomes the character's (73, then 72), as the original stories do.
                    for i, look in enumerate(looks):
                        other = ('look', node.id, i)
                        read_variable(p['result']); asm.emit(0x1a, i); asm.emit(0x0b); asm.jump_if(other)
                        asm.emit(0x1a, character()); asm.call(73, look); asm.emit(0x21); asm.emit(0x1f, 72 << 8 | 2)
                        asm.labels[other] = len(asm.code)
            elif kind == 'vibrate': asm.call(82)
            elif kind == 'faceplace':
                if p['action'] == 'default_name': asm.call(113, asm.text(p['key']), text('text'))
                else: asm.call(FACEPLACE_ACTIONS[p['action']])
            elif kind == 'faceplace_post':
                asm.call(115, text('text'), character() if node.character else -1, node.expression)
            elif kind == 'faceplace_link':
                if node.asset is None: asm.call(116, text('text'), asm.text(p['url']))
                else: asm.call(117, node.asset, text('text'), asm.text(p['url']))
            elif kind == 'tree':
                asm.call(TREE_ACTIONS[p['action']], *([p['id']] if p['action'] == 'clear_accumulator' else []))
            elif kind == 'tree_node':
                if p['condition']:
                    empty = asm.text('')
                    asm.call(111, p['type'], p['condition'], empty, empty, text('text'))
                elif p['width']: asm.call(103, p['type'], text('text'), p['width'])
                else: asm.call(102, p['type'], text('text'))
            elif kind == 'append_text':
                asm.text_buffer = True
                buffer, key = TEXT_BUFFER, asm.text(text_key(p['key']))
                asm.emit(0x1a, 0); store_word(buffer)                      # empty the scratch text
                asm.call(47, key, asm.text(''), -1)                        # the stored text, in slot 0
                asm.call(25, buffer, 0x7ff5); asm.call(25, buffer, text('text'))
                asm.call(46, key, buffer)
            elif kind == 'loading': asm.call(91, int(p['wait']))
            elif kind == 'open_url': asm.call(100, asm.text(p['url']), -1)
            elif kind == 'story_object':
                # Service 225 where 70 selector 206 says it's drawn; elsewhere a message naming the item (a clear: nothing).
                shown, done = ('story_object', node.id), ('story_object_done', node.id)
                asm.call(70, STORY_OBJECT_QUERY); asm.emit(0x21); asm.jump_if(shown)
                if not p['clear']:
                    asm.call(33, text('title'), text('text'), 0)
                    if project.calendars: badge_off(asm)
                asm.jump(done)
                asm.labels[shown] = len(asm.code)
                asm.call(STORY_OBJECT, STORY_OBJECT_CLEAR & 0xffff if p['clear'] else node.asset)
                asm.labels[done] = len(asm.code)
            elif kind == 'survey':
                # HD's getPollURL: pollID, upType 2 (an array of values), the values, upSize, resultsType 2, the results
                # buffer (finishPollDownload writes it through writeArrayToStack) and resultsSize. R is 1 when the
                # server's results came back, else 0.
                answers, results = asm.table([0] * len(p['answers'])), asm.table([0] * len(p['results']))
                for i, answer in enumerate(p['answers']):
                    expression(answer); store_word(answers + i)
                asm.call(9, p['poll_id'], 2, answers, len(p['answers']), 2, results, len(p['results']))
                uploaded = ('uploaded', node.id)
                asm.emit(0x21); asm.jump_if(uploaded)
                asm.call(65, 0, asm.text(SURVEY_FAILURE), -1)
                route(asm, scene, node.next)
                asm.labels[uploaded] = len(asm.code)
                for i, name in enumerate(p['results']):
                    asm.emit(0x40, results + i); store_variable(name)
            elif kind == 'tree_result':
                if node.text: asm.call(106, p['index'], text('text'))
                else: asm.call(107, p['index'])
            elif kind == 'end': asm.call(7); asm.emit(0x33)
            if kind not in ('choice', 'branch', 'text_branch', 'end', *CALENDAR_ENDS):
                route(asm, scene, node.next)
        if linked_library and (len(asm.code) >= LIBRARY_CODE or len(asm.words) // 2 >= LIBRARY_DATA):
            raise ProjectError('A scene is too large to run beside New Rules\' minigame library: split it into scene groups')
        written.update(asm.strings)
        resources[script_id] = asm.finish(f'Scene group {scene}')
    if project.calendars:
        # The calendar's own script, after the scenes' (CREATOR_CALENDAR_DESIGN.md "How it plays").
        asm = _Assembler()

        def driver_variable(name):
            asm.call(53, VARIABLE_OWNER, variables[name]); asm.emit(0x21)
        calendar_context.expression = lambda _asm, value: expressions.emit(
            asm, expressions.parse(value)[0], driver_variable, characters.__getitem__, calendar_hook(asm))
        driver(asm, calendar_context)
        written.update(asm.strings)
        resources[calendar_context.driver_script] = asm.finish()
        locations[calendar_context.driver_script] = {}
    titles = tuple(project.locales.get(language, {}).get('title', project.title) for language in ('en', 'fr', 'it', 'de', 'es'))
    resources[1] = Metadata(project.pack_id, project.episode_id, titles).to_bytes()
    record = project_record(project)
    record['library'] = ''  # Never distribute the author's private library path.
    for asset in record['assets']:
        if asset['data'] is not None: asset['data'] = '@resource'
    series = dict(series=project.series.strip()) if project.series.strip() else {}      # (kept without the project too)
    resources[AUTHORING_RESOURCE] = AUTHORING_MAGIC + json.dumps(dict(
        format='exp-runtime-authored', version=1, project=record if include_project else None, **series,
        locations=locations, variables=variables, shared_variables=shared,
        characters={key: value for key, value in characters.items() if isinstance(key, str)}),
        ensure_ascii=True, separators=(',', ':')).encode()
    presentation = presentation_record(project)
    if presentation:
        resources[PRESENTATION_RESOURCE] = presentation_bytes(presentation)
    if project.addons:
        resources[ADDON_RESOURCE] = requires_bytes([(entry['id'], entry['revision']) for entry in project.addons])
    resources.pop(VERSION_RESOURCE, None)                  # (an imported episode's own, which the project now holds)
    if project.episode_version is not None:
        resources[VERSION_RESOURCE] = version_bytes(project.episode_version)
    # Its other languages, carried in the file (owner, 2026-11-17): the player's Story Language shows them.
    resources.pop(LANGUAGES_RESOURCE, None)
    languages = languages_record(project)
    if languages is not None:
        resources[LANGUAGES_RESOURCE] = languages_bytes(languages)
    # Its description for the info card (owner, 2026-11-29), with the Translations' other languages.
    resources.pop(INFO_RESOURCE, None)                     # (an imported episode's own, which the project now holds)
    described = description_record(project)
    if described is not None:
        resources[INFO_RESOURCE] = info_bytes(*described)
    # Who its people are, for Story UI's Surviving High School look (owner, 2026-12-10; GENDER_KEY_PLAN.md G4).
    resources.pop(SPEAKERS_RESOURCE, None)
    speakers = speaker_record(project, characters)
    if speakers is not None:
        resources[SPEAKERS_RESOURCE] = speakers_bytes(characters=speakers[0], names=speakers[1])
    # Its own Story Corrections: the lines' fixes, which the player shows while the switch is on (owner, 2026-12-17).
    resources.pop(CORRECTIONS_RESOURCE, None)              # (an imported episode's own, which the project now holds)
    fixes = corrections_record(project, numeric, written)
    if fixes:
        resources[CORRECTIONS_RESOURCE] = corrections_bytes(fixes)
    return Compilation(encode_exp(resources), locations, variables, shared,
                       {key: value for key, value in characters.items() if isinstance(key, str)})


def compile_project(project: Project, *, language=None, start=None) -> bytes:
    return compile_details(project, language=language, start=start).data


def export_project(project: Project, path, *, language=None):
    atomic_write(path, compile_project(project, language=language))


def export_native_slot(project: Project, reference: Path, destination: Path, *, pack_from=None):
    """A replacement for an original app's episode. The apps can't read addons or this runtime's mechanics (creator/addons.py): a
    project using a mechanic is refused, and one taking addon assets raises AddonsNeeded unless `pack_from`, the library to pack them
    from, is given."""
    from .addons import AddonsNeeded, check_native_export, pack_addons
    reference, destination = Path(reference), Path(destination)
    try:
        check_native_export(project)
    except AddonsNeeded:
        if pack_from is None:
            raise
        project = pack_addons(project, pack_from)
    if reference.resolve() == destination.resolve():
        raise ProjectError('Export a separate replacement file; keep the original episode as a backup')
    archive = ExpArchive(reference.read_bytes())
    metadata = archive.metadata()
    if 25001 not in archive.programs():
        raise ProjectError('The reference episode has no native entry script at resource 25001')
    replacement = replace(project, pack_id=metadata.pack_id, episode_id=metadata.episode_id)
    export_project(replacement, destination)
    return metadata
