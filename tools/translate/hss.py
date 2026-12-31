"""High School Story's quest chains as SHS episodes (reference/Other Games/docs/HSS_HU_PLAN.md; Hollywood U later).

One quest chain is one episode (decision D2). Its quests play in the chain's order: who goes (the quest's picks, D6), the
quest giver's request (the quest's quote, its how-to-play note in brackets left out), then the quest's intro and outro
scenes. The scenes are Lua 5.1 (lua_subset), walked into creator graph nodes as x360.py walks the Xbox 360 prototype's;
the chain's quests come from config.protobin (hss_proto), read with the schema the game's libHSS.so embeds.

What the builder game decided outside the story lives in the game store (owner STORE_OWNER, HSS_HU_PLAN.md H2): the
player's gender and type (asked in the setup the first episode played opens with, D5), their partner and how far
each relationship has gone (the date nights, HSS_SIDE_CONTENT_PLAN.md 5a: "Start dating X?" after a good date), the quest
properties another chain reads, and whether a quest another chain checks is finished. Their keys are in hss_store_keys.json, only ever added to (`keys` adds what a new scan finds), so a stored
value keeps its meaning across builds.

Portraits are the HSS add-on's (`shshss`, hss_addon.py: composited from the game's own parts by hss_art, H4), at fixed
banks (hss_art.LookTable) the episodes name and need the add-on for: the named cast in their config looks, the player in
the preset look the setup's picker gave them (KEY_LOOK, set on the player's character as each episode opens), a
clique's member or first classmate in a look seeded by its reference, a date's companion in one of a pool. Classmates go under `$HSS_...` name keys (HSS's
own names table, set `hss`): a quest's picks (`$HSS_Q1`.., named lines), the chain's connected character, a date's two
people, the first classmates and each clique's member. Where a scene branches on who was sent, the player chooses among
those it tests (D6); elsewhere the pick is a fixed classmate named from the game's starting-name lists.

    python tools/translate/hss.py census --apk "<High School Story - extracted>/apk"
    python tools/translate/hss.py keys --apk ...                 (adds what a scan finds to hss_store_keys.json)
    python tools/translate/hss.py report CHAIN --apk ...
    python tools/translate/hss.py build CHAIN --apk ... --out EPISODE.exp [--project EPISODE.expproj] [--corrections FOLDER]

--corrections (build, build-all): Story Corrections the episodes carry (resource 11), kept outside the repository as they
quote the story: FOLDER/CHAIN.json, {text as written: corrected}. The script keeps the text as written; a fix whose text the
chain no longer has is left out and reported.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import gzip
import json
from pathlib import Path
import random
import re
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hss_backgrounds  # noqa: E402
import hss_music  # noqa: E402
import hss_proto  # noqa: E402
import hss_staging  # noqa: E402
import lua_subset  # noqa: E402

PACK_ID = 31650                         # High School Story's pack (presentation.TRANSLATION_PACKS; Hollywood U 31750)
EPISODE_VERSION = 6     # (2: music by mood, bd20ef83; 3: box colours, hand staging; 4: Choices' loops as own music; 2026-12-03;
#                         5: no music under the title card, 2026-12-04; 6: each story's own title card picture, 2026-12-30)
NAME_KEY = '$HSS_YOU'                   # the player's name in HSS, its own (decision D5), carried between its episodes
NAME_PROMPT = "What's your name?"
GAME_TITLE = 'High School Story'
PLACEHOLDER_BACKGROUND = 1132           # the shared bank's school building by day: the opening's without the add-on
OPENING_PLACE = 'school_front'          # ...and with it (hss_backgrounds: Choices' HSS school)
PORTRAIT_BASE, HIRES_OFFSET = 26000, 1000     # the add-on's portrait banks (5 each; HD at +1000): hss_art.LookTable
# The add-on the episodes need (hss_addon.py). Revisions: 2 the backgrounds (hss_backgrounds.ADDON_BACKGROUNDS: Choices');
# 3 the typed picks' looks (the second portrait range: 102, skin tones mixed by clique) and the in-episode music; 4 the
# backgrounds filled and panned as Claire Hart's scenes (hss_addon.SLICES); 5 HSS's own music from its IPA, the pilot's
# staged tracks and pictures (hss_staging); 6 the first main-story batch's places (the empty lot, Hearst High's field,
# campsite, alley, robotics, computer lab, outdoor stage, backstage) and music_adventure_chill; 7-10 batch 2's places
# and side stories; 11 Autumn's bedroom at night (the School Play's slumber party detour); 12 batch 3's places
# (Athena's soccer pitch, the country club, Greece, the courthouse...); 13 Payton's backyard pool and bathroom (Truth or
# Dare); 14-21 batches 4-11's places (hss_backgrounds); 22 the lists by kind and Story Order (hss_lists, in its manifest);
# 23 side batch S1's places; 24 S2's; 25 S3-S4's; 26 S5-S6's; 27 the named dates' (and Story Order puts a guest's date
# after their guest story); 28 the guest stories'; 29 the story premiums'; 30 the
# holidays'; 31 the Lincoln Memorial (ch. 67) and partner picks that offer friends who speak in the quest; 32 the pool
# hall and Cinderella's hearth from Choices' new pictures; 33 the clique stories'; 34 the unused draft of Soccer Sabotage
# in Extras (DRAFT_CHAINS); 35 the promos marked for Skip Promos (episode_groups.promos) and five clique stories placed
# in Story Order; 36 the 22 Extra Credit quizzes in Extras (extra_credit_chains); 37 Date Night and Matchmaker (FREE_DATES);
# 38 the bubble game's art, backgrounds and sounds (hss_addon.bubble_art); 39 Story Order by release dates, milestone gates
# and a spread of two or three side episodes a chapter (hss_lists, hss_release_dates.json); 40 the guests' introductions
# placed by reading them (GUEST_PLACES), the dates' titles and lists, and the owner's playtest notes' eleven backgrounds;
# 41 the game's Help pages (addon_help_pages.py, reference/addon-help-pages/hss.md; owner 2026-12-17, for v1.2.2's testers);
# 42 fourteen of Choices' newer pictures (owner, 2026-12-30); 43 its episodes' descriptions (the manifest's; owner, the same day).
ADDON_ID, ADDON_TITLE, ADDON_REVISION = 'shshss', 'High School Story', 43
# hss.lua's animations -> SHS's expression slots (0 neutral, 1 angry, 2 happy, 3 sad, 4 surprised).
EXPRESSION = {0: 0, 1: 2, 2: 3, 3: 1, 4: 4, 5: 2, 6: 2, 7: 2, 8: 2, 9: 2, 10: 0, 11: 0}
# hss.lua's speaker constants.
CONSTANTS = {'D1': '{DATE_CHAR_1}', 'D2': '{DATE_CHAR_2}', 'HJ': 'HEARST_JULIAN', 'A': 'AUTUMN', 'J': 'JULIAN', 'U': 'YOU',
             'Q1': '{QUEST_CHAR_1}', 'Q2': '{QUEST_CHAR_2}', 'Q3': '{QUEST_CHAR_3}', 'P': 'PAYTON', 'N': 'NISHAN',
             'HM': 'HEARST_MIA', 'S': 'SAKURA', 'B': 'BRIGETTE', 'K': 'KATHERINE', 'L': 'LACEY'}
# Whose look and name a reference stands for (Julian and Mia while they were still at Hearst High).
ALIASES = {'HEARST_JULIAN': 'JULIAN', 'HEARST_MIA': 'MIA'}
GENERIC = re.compile(r'_[A-Z0-9_]+_')    # a clique's member ('_JOCK_', '_PROM_'): a classmate of that type
TOKEN = re.compile(r'\{([A-Z0-9_]+)\}')
# Calls that only drive the game around the story: requirements, checkpoints, telemetry, tutorials, debugging, the rating
# prompt, the weekly goals' picture cards.
IGNORED = {'hss.checkEnvironment', 'hss.emitPrimaryCheckpoint', 'hss.notifyTelemetryEvent', 'pcall',
           'hss.markQuestScriptRequirementFinished', 'hss.runOpt', 'hss.runScene', 'require', 'hss.showRateGame',
           'hss.showImage', 'hss.showFullscreenImage', 'hss.changeCharacterReferenceName', 'hss.updateSeason',
           'hss.showRingEffect', 'hss.setArgument'}
IGNORED_PREFIXES = ('hss.tutorial', 'hss.debug', 'hss.emit')
# Narration that tells the player how to play the builder (tap a sign, buy from the Store) rather than the story.
# (the game's Store, capitalised: a "store" in the story is a place, as Paris's shoe store and Cotillion's "At the
# store...", which this once dropped)
# Only a tap or click on the game's own interface ("tap on a person", "tap the button below", "Tap 'Go Now'", "click the
# link below"): a bare "tap"/"click" dropped story lines ("someone taps you on the shoulder", "with a click, sparks fly").
INSTRUCTION = re.compile(r"\b(tap|click) on (?!(?:your|my|his|her|their|the) shoulder)"
                         r"|\b(tap|click) (the )?(button|link)\b|\b(tap|click) '|\b(tap|click) here\b"
                         r"|(?-i:\bStore\b)|\bFor Sale sign|\bunlocked the ability\b", re.IGNORECASE)
# A staging prologue's how-to-play notes (tutorial_start.lua's: Hangouts, the Admissions Office, Books, Quests).
TUTORIAL_NOTE = re.compile(r'\b(Hangouts?|Admissions|Classmates?|Classrooms?|Books?|Quests?|construct|enroll|rush|coins)\b')
STORY_CALLS = ('hss.dlg', 'hss.dlgA', 'hss.evt', 'hss.showDialog', 'hss.showTextMenu', 'hss.showPremiumTextMenu')


def speaks(statement):
    """Whether a statement says or asks something (a line, narration or a menu), itself or inside it."""
    found = []

    def walk(node):
        if found:
            return
        if isinstance(node, tuple):
            if node and node[0] == 'callx' and lua_subset.dotted(node[1]) in STORY_CALLS:
                found.append(True)
                return
            for child in node:
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
    walk(statement)
    return bool(found)
LATIN = str.maketrans({'‘': "'", '’': "'", '“': '"', '”': '"', '…': '...', '–': '-',
                       '—': '--', ' ': ' '})

# -- the game store (owner STORE_OWNER, exp_runtime engine; HSS_HU_PLAN.md H2) -------------------------------------------
STORE_OWNER = -29999
KEY_GENDER, KEY_TYPE, KEY_LOOK, KEY_PARTNER = 1, 2, 3, 4
# The cast couples the stories ask about (D17; owner, 2026-12-01: a "Cast Couples" switch, off by default): they date
# while it's on and the player dates neither. Each quest of a story that asks who dates whom asks the switch first
# (hss_services.CAST_COUPLES_QUERY) into COUPLES_VAR.
COUPLES = (('NISHAN', 'SAKURA'), ('JULIAN', 'AUTUMN'), ('MIA', 'KATHERINE'), ('KALLIE', 'KOH'), ('EZRA', 'PAYTON'),
           ('CALVIN', 'RYAN'))
COUPLES_VAR = 'couples'
DATING_CALLS = ('hss.getDatingPartnerReferenceName', 'hss.getDatingPartnerReferenceNameByProperty')
PLAYER = 'you'                          # the player's character (their name key, the look they picked)
GENDERS = {'FEMALE': 1, 'MALE': 2}       # (0: not set up yet)
# The dialogue box's colour (SHS character property 651) by gender, as SHS's own episodes colour it: blue for a boy, pink
# for a girl (owner, 2026-12-02: every box was pink). The player and the quest picks, whose gender is only known as the
# game is played, are set then (Builder.theme).
THEME_PROPERTY, THEME_MALE, THEME_FEMALE = 651, 1, 2
THEME_OF_GENDER = f'(1 + ({{gender}} == {GENDERS["FEMALE"]}))'     # (a gender code's colour, as an expression)
CODE_NONE, CODE_YOU, CODE_CLASSMATE = 0, 1, 2
YOU_PICK_LINES = []                     # (chain, 'always' / 'maybe') of each pick's line the player speaks (a survey's)   # who a reference is, as numbers compare: nobody, the player, a classmate
KEYS_FILE = Path(__file__).with_name('hss_store_keys.json')
FLAG_BASE, FINISHED_BASE, CODE_BASE = 1000, 6000, 10
PLAYER_TYPES = ('JOCK', 'NERD', 'PREP')
SETUP_GENDER = ('Are you a girl or a guy?', ('Girl', 'Guy'))
SETUP_TYPE = 'Which one are you?'
SETUP_LOOK = 'Choose your look'
LOOK_RESULT = 'setup_look'              # (the picker's result variable)
SETUP_PARTNER = 'Who are you dating?'
NOBODY, MORE = 'Nobody', 'More...'
WHO_GOES = 'Who should go?'
SOMEONE_ELSE = 'Someone else'
# A clique as one of its members, where its id doesn't read as one ("Kendra (a Fry Cook)"), short enough that a
# "Who should go?" option stays on its button's one line (LABEL_FIT); from the game's own blurbs (type_configs
# profile_text) where they name one. The others: the id in title case ("a Jock", "an Emo").
TYPE_WORDS = {'FAST_FOOD': 'Fry Cook', 'MARCHING_BAND': 'Band Member', 'GLEE': 'Glee Singer', 'HIP_HOP': 'Hip Hop Fan',
              'PARKOUR': 'Free Runner', 'CLUB': 'Clubber', 'OUTDOOR': 'Outdoor Type', 'VARSITY': 'Varsity Star',
              'ANIME_CLUB': 'Anime Fan', 'YACHT_CLUB': 'Yachter', 'EARTH_CLUB': 'Eco Activist', 'JAZZ_CLUB': 'Jazz Fan',
              'AUTO_CLUB': 'Gearhead', 'YEARBOOK': 'Yearbooker', 'STREETARTIST': 'Street Artist',
              'PUNKROCK': 'Punk Rocker', 'MUSIC_FESTIVAL': 'Festival Fan', 'MOVIESTAR': 'Movie Star',
              'CLASS_PREZ': 'Class Prez', 'STUDENT_GOV': 'Student Rep', 'ELF_TYPE': 'Elf', 'COUNTRY_TYPE': 'Country Kid',
              'PROM': 'Prom-Goer', 'HOMECOMING': 'Homecoming Fan', 'CELEBRITY_HSS': 'Celebrity',
              'MONSTER_HIGH': 'Monster', 'SKATEBOARDER': 'Skater', 'DJ': 'DJ'}
LABEL_FIT = 28                          # (characters: "Elizabeth (a Homecoming Fan)" keeps to the line, HD and SD)
DATE_COMPLETE = 'Date complete!'


class TranslateError(ValueError):
    pass


def prop(key):
    return f'prop({STORE_OWNER}, {key})'


# -- the game's files -------------------------------------------------------------------------------------------------
# The restorer's edits, read from Pixelberry's own APK beside it (`original_apk`; HIGH_SCHOOL_STORY.md 9.1): the Prom
# Throne's "forever" lines in these scripts, and chapter 86's quest titles ("Trial by Fire", which the restoration calls
# "Chemical Reaction" again).
ORIGINAL_SCRIPTS = {'tert_0052_throne.lua', 'building_trigger_scripts.lua'}
ORIGINAL_TITLES = {'prim_0086_trial'}
# Unused drafts the game's files keep with no quest chain of their own, played as a bonus episode (HSS_HU_PLAN.md
# "Leftovers", 2026-11-30; owner, 2026-12-05): test_requirements.lua, a requirements test harness built on an earlier
# draft of Soccer Sabotage (ch. 20) parts 5-15 (Wes's distraction at the wood shop, Sakura's fear of the ball and the
# skaters' pep talk, the final, Autumn's locket). Each part is the real quest (its giver, its picks) playing the draft's
# scenes; its parts 1-4 and "inter_test" scenes are only test messages, and so are the outros of parts 5 and 6
# (`no_outro`). `extra_picks`: parts whose draft names one more pick than the real quest sends (part 5's shake).
DRAFT_CHAINS = {'test_requirements': dict(source='prim_0020_soccer', parts=range(5, 16), script='test_requirements.lua',
                                           title='Soccer Sabotage: The Unused Draft', no_outro={5, 6},
                                           extra_picks={5: 1})}
# A draft reads its own part's property where the real chapter sets it: the position you played in ch. 20.
PROPERTY_QUESTS = {'test_requirements_5': 'prim_0020_soccer_5'}
GENERIC_SEND = {'type': 'COMPLETION_REQUIREMENT_SENT_CHARACTER',
                'sent_character_requirement': {'requirement_type': 'CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_GENERIC',
                                               'min_count': 1}}


def draft_chain(chains, chain_id, source, parts, script, title, no_outro=(), extra_picks=None):
    """A DRAFT_CHAINS chain, from its source chain's quests: each part renumbered from 1 under `chain_id` (its scenes
    auto-named from the draft's own numbers, intro_test_requirements_5...), its scripts the draft's."""
    real = next(c for c in chains if c.get('id') == source)
    by_number = {int(q['id'].rsplit('_', 1)[1]): q for q in Game._list(real.get('quest_list'))}
    quests = []
    for k, n in enumerate(parts, 1):
        q = {key: value for key, value in by_number[n].items() if key not in ('viewing_requirements', 'end_script')}
        q.update(id=f'{chain_id}_{n}', title=f'{title}, Part {k}')
        if by_number[n].get('end_script') and n not in no_outro:
            q['end_script'] = by_number[n]['end_script']
        for key in ('start_script', 'end_script'):
            if q.get(key):
                q[key] = {'script_name': script, 'quest_autoname': True}
        requirements = list((q.get('completion_requirements_list') or {}).get('requirements') or [])
        requirements += [GENERIC_SEND] * (extra_picks or {}).get(n, 0)
        q['completion_requirements_list'] = {'requirements': requirements}
        quests.append(q)
    return {'id': chain_id, 'icon_image': real.get('icon_image'), 'display_priority': 0,
            'quest_list': {'quests': quests}}


# Extra Credit (D10; owner, 2026-12-05: the Extras before the bubble game): the config's SAT Vocab map has 22 challenge
# scripts, each an intro and an outro challenge (44 scored scenes, star thresholds each) with two bubble rounds between
# them and a boss round after some (the bubble game, H7b). Each script is an Extras episode, "Extra Credit N": its
# challenges as its parts, a part's vocab questions a choice of four that loops back on a wrong answer, worth
# CHALLENGE_POINTS by the try it was got on (the config's guess scores), the part's stars said at its end. As HSS
# (EducationLogic, decompiled; owner, 2026-12-05): each part's best score is kept (the store's EDU_BEST_BASE + its node's
# place on the map) and its stars are the best's; its classmates' scores (the node's game_maker_high_scores) are ranked
# with it; a part with no stars yet offers to try again (HSS opened the next part only after a star).
# Between its parts each story plays the map's two bubble rounds (the bubble game, service 227), and after every second
# story its Boss round (owner, 2026-12-05), each ended as a part is; only for a player with Use Translated Mini-Games on
# (query 212: off, the story is its two parts). The bubble game's tutorial is offered until one round has been played
# (the store's EDU_TUTORIAL, HSS's EducationData.seen_tutorial).
CHALLENGE_POINTS = (20, 12, 8, 6)
EXTRA_CREDIT_TITLE = 'Extra Credit {n}'
TRY_AGAIN = 'Not quite. Try again!'
CHALLENGE_TRIED = ('edu_tried_1', 'edu_tried_2', 'edu_tried_3')     # the wrong answers tried (each asked only once)
CHALLENGE_DONE = 'Challenge Complete'
NO_STARS = 'No stars yet. Play again to earn some!'
EDU_BEST_BASE = 3000
EDU_TUTORIAL = EDU_BEST_BASE - 1
ROUNDS_VAR, ROUND_SCORE = 'edu_rounds', 'edu_round'
ROUND_TITLE, BOSS_TITLE = '{title}, Round {k}', '{title}, Boss Round'
RANKINGS = 'Class Rankings'
RANKED_YOU = 'You'                      # (the player's row: a message panel's text is not substituted, 0009f420)
RETRY_PART = ('Try again for a star?', ['Try again', 'Move on'])


def challenge_order(prompt, answers):
    """An Extra Credit question's answers in their shown order (indexes; 0 the right one): a shuffle seeded by the
    question, so each build shows it the same way."""
    order = list(range(len(answers)))
    random.Random(zlib.crc32('|'.join((prompt, *answers)).encode('utf-8'))).shuffle(order)
    return order


def extra_credit_chains(config):
    """The Extra Credit chains (edu_challenge_1...22) from the config's education map: each script's challenge nodes in
    map order as its quests, each quest's `challenge` its stars' scores and its most."""
    nodes = ((((config.get('education_config') or {}).get('map_configs') or [{}])[0]).get('node_configs') or [])
    scripts = {}
    for node in nodes:
        invocation = node.get('challenge_script') or {}
        if invocation.get('script_name') and invocation.get('scene_name'):
            scripts.setdefault(invocation['script_name'], []).append((invocation, node))
    challenges = [i for i, node in enumerate(nodes) if (node.get('challenge_script') or {}).get('scene_name')]

    def challenge(index):
        node = nodes[index]
        return {'stars': [node.get(f'star_{s}_score', 0) for s in (1, 2, 3)], 'most': node.get('max_score', 100),
                'node': index, 'classmates': [[h.get('reference_name'), h.get('score', 0)]
                                              for h in node.get('game_maker_high_scores') or []]}

    def rounds(after, before):
        return [i for i in range(after + 1, before) if nodes[i].get('type') == 'MINIGAME' and nodes[i].get('minigame_config')]

    chains = []
    for n, (script, parts) in enumerate(sorted(scripts.items()), 1):
        chain_id, title = f'edu_challenge_{n}', EXTRA_CREDIT_TITLE.format(n=n)
        places = [nodes.index(node) for _, node in parts]
        quests = [{'id': f'{chain_id}_{k}', 'title': f'{title}, Part {k}',
                   'start_script': {'script_name': script, 'scene_name': invocation['scene_name']},
                   'challenge': challenge(place)}
                  for k, ((invocation, node), place) in enumerate(zip(parts, places), 1)]
        # (the map's rounds: between the story's first and last parts, then a Boss before the next story's first)
        between = [{'id': f'{chain_id}_round_{k}', 'title': ROUND_TITLE.format(title=title, k=k),
                    'bubble_round': bubble_round_spec(nodes[i]), 'challenge': challenge(i)}
                   for k, i in enumerate(rounds(places[0], places[-1]), 1)]
        following = next((i for i in challenges if i > places[-1]), len(nodes))
        boss = [{'id': f'{chain_id}_boss', 'title': BOSS_TITLE.format(title=title),
                 'bubble_round': bubble_round_spec(nodes[i]), 'challenge': challenge(i)}
                for i in rounds(places[-1], following)]
        quests = quests[:1] + between + quests[1:] + boss
        chains.append({'id': chain_id, 'display_priority': 0, 'quest_list': {'quests': quests}})
    return chains


def bubble_round_spec(node):
    """A map node's bubble round as service 227 takes it (hss_services.check_round): its minigame_config with the config's
    32-bit floats said as they were written (0.97, not 0.97000002), its star scores and its most."""
    def tidy(value):
        if isinstance(value, float):
            return float(f'{value:.6g}')
        if isinstance(value, dict):
            return {k: tidy(v) for k, v in value.items()}
        if isinstance(value, list):
            return [tidy(v) for v in value]
        return value
    spec = tidy(dict(node['minigame_config']))
    spec.update(stars=[node.get(f'star_{s}_score', 0) for s in (1, 2, 3)], max_score=node.get('max_score', 100))
    from exp_runtime.hss_services import check_round
    check_round(spec)
    return spec


# A paid answer's price in rings, in front of its label ("[rings:15]Step out"): every answer is free here, and two showed it
# (audit TRN-8). The game's only mark in brackets; another would stop the build.
RING_PRICE = re.compile(r'^\s*\[rings:\d+\]\s*')
GAME_MARK = re.compile(r'\[\w+:')
# The scenes quests name that the game has no script for (27 chapter intros, and one of Autumn's): any other one missing
# is a script cut short or a scene the translator stopped finding, and stops build-all (audit TRN-7).
MISSING_SCENES = Path(__file__).with_name('hss_missing.json')


def unknown_missing(chain, report, known=None):
    """The scenes `chain`'s quests name that weren't found and aren't in MISSING_SCENES."""
    if known is None:
        known = json.loads(MISSING_SCENES.read_text(encoding='utf-8'))
    return [name for name in report['missing'] if name not in known.get(chain, ())]


@dataclass
class Game:
    """A High School Story (or Hollywood U) APK's extracted folder: its config's chains and cast, its scripts and renders;
    `original`, Pixelberry's own APK's (`original_apk` beside it), for what the restorer changed."""
    apk: Path
    config: dict = field(default_factory=dict)
    _parsed: dict = field(default_factory=dict)
    original: 'Game | None' = None
    lib: Path | None = None             # libHSS.so, whose embedded schemas read the game's protobin files

    @classmethod
    def open(cls, apk, original=True):
        apk = Path(apk)
        lib = next((p for p in (apk / 'lib/armeabi-v7a/libHSS.so', apk / 'lib/armeabi/libHSS.so') if p.exists()), None)
        if lib is None:
            raise TranslateError(f'no libHSS.so under {apk}/lib')
        _, messages, enums = hss_proto.load_schema(str(lib))
        config = hss_proto.decode((apk / 'assets' / 'config.protobin').read_bytes(), '.HSS.Proto.Config', messages, enums)
        game = cls(apk, config, lib=lib)
        beside = apk.parent / 'original_apk'
        if original and beside.is_dir() and beside != apk and (beside / 'assets' / 'config.protobin').exists():
            game.original = cls.open(beside, original=False)
        return game

    @staticmethod
    def _list(value):
        if isinstance(value, dict):
            return next((v for v in value.values() if isinstance(v, list)), [])
        return value or []

    def chains(self):
        """The config's chains, then the DRAFT_CHAINS whose script the game has, Extra Credit's
        (extra_credit_chains) and the generic dates' two (free_dates_chains)."""
        found = self._list(self.config.get('quest_chain_list'))
        if ('drafts',) not in self._parsed:
            self._parsed[('drafts',)] = [draft_chain(found, chain_id, **spec) for chain_id, spec in DRAFT_CHAINS.items()
                                         if (self.apk / 'assets' / spec['script']).exists()
                                         and any(c.get('id') == spec['source'] for c in found)]
            self._parsed[('drafts',)] += [c for c in extra_credit_chains(self.config)
                                          if all((self.apk / 'assets' / q['start_script']['script_name']).exists()
                                                 for q in self._list(c['quest_list']) if 'start_script' in q)]
            self._parsed[('drafts',)] += free_dates_chains(self)
        return found + self._parsed[('drafts',)]

    def chain(self, chain_id):
        chain = next((c for c in self.chains() if c.get('id') == chain_id), None)
        if chain is None:
            raise TranslateError(f'no chain {chain_id!r} in the config')
        return chain

    def quests(self, chain):
        quests = self._list(chain.get('quest_list'))
        if chain.get('id') in ORIGINAL_TITLES and self.original is not None:
            titles = {q.get('id'): q.get('title') for q in self.original.quests(self.original.chain(chain['id']))}
            quests = [dict(q, title=titles.get(q.get('id')) or q.get('title')) for q in quests]
        return quests

    def cast(self):
        """{reference name: the config's named character (name, gender, type, look parts)}, and after them the guests no
        config defines, rebuilt from the game's parts (hss_art.EXTRA_CAST: One Direction)."""
        import hss_art
        found = {c.get('reference_name'): c for c in self._list(self.config.get('game_maker_character_list'))
                 if isinstance(c, dict)}
        return {**found, **{k: v for k, v in hss_art.EXTRA_CAST.items() if k not in found}}

    def names(self, gender):
        return self.config.get('character', {}).get(f'{gender}_starting_names') or []

    def types(self):
        """hss.lua's CharacterType names in order: a type's code is its place (UNASSIGNED 0, JOCK 1...)."""
        source = self.script('hss.lua') if (self.apk / 'assets' / 'hss.lua').exists() else ''
        block = re.search(r'CharacterType\s*=\s*\{(.*?)\}', source, re.S)
        return re.findall(r'(\w+)\s*=', block.group(1)) if block else ['UNASSIGNED', *PLAYER_TYPES]

    def script(self, name):
        """A script's Lua source: its downloaded `v####_` copy (gzip) if the config's name is one, else the plain file
        (one the restorer changed, from the original APK)."""
        if name in ORIGINAL_SCRIPTS and self.original is not None and (self.original.apk / 'assets' / name).exists():
            return self.original.script(name)
        path = self.apk / 'assets' / name
        if not path.exists():
            raise TranslateError(f'no script {name}')
        data = path.read_bytes()
        if data[:2] == b'\x1f\x8b':
            data = gzip.decompress(data)
        return data.decode('utf-8')

    def functions(self, name):
        """A script's functions, {name: (parameters, body)} (parsed once)."""
        if name not in self._parsed:
            found = {}
            for statement in lua_subset.parse(self.script(name)):
                if statement[0] == 'function' and statement[1][0] == 'name':
                    found[statement[1][1]] = (statement[2], statement[3])
            self._parsed[name] = found
        return self._parsed[name]

    def chain_functions(self, chain):
        functions = {}
        for script in dict.fromkeys(i.get('script_name') for q in self.quests(chain)
                                    for i, _ in quest_scenes(q) if i and i.get('script_name')):
            functions.update(self.functions(script))
        return functions

    def render(self, reference):
        path = self.apk / 'assets' / f'{reference}-full-hd.png'
        return path.read_bytes() if path.exists() else None


def scene_name(invocation, quest_id, kind):
    """The scene a quest's ScriptInvocation runs: its scene_name, its `scene` argument, or the auto-named one."""
    if not invocation:
        return None
    if invocation.get('scene_name'):
        return invocation['scene_name']
    for argument in Game._list(invocation.get('arguments')):
        if isinstance(argument, dict) and argument.get('key') == 'scene':
            return argument.get('value')
    if invocation.get('quest_autoname'):
        return f'{kind}_{quest_id}'
    return None


def calls_any(functions, names):
    """Whether any of a chain's scenes (`functions`: name -> (parameters, body)) calls one of `names`."""
    def walk(node):
        if isinstance(node, tuple):
            if node and node[0] == 'callx' and lua_subset.dotted(node[1]) in names:
                return True
            return any(walk(child) for child in node)
        if isinstance(node, list):
            return any(walk(child) for child in node)
        return False
    return any(walk(body) for _, body in functions.values())


def scene_texts(body):
    """A scene's narration (hss.evt) and its other lines (what people say, the options it offers), in order: what
    hss_backgrounds.choose reads for its place."""
    narration, lines = [], []

    def walk(node):
        if isinstance(node, tuple):
            if node and node[0] == 'callx':
                name = lua_subset.dotted(node[1])
                strings = [a[1] for a in node[2] if a[0] == 'str']
                if name == 'hss.evt' and strings:
                    narration.append(strings[0])
                elif name in ('hss.dlg', 'hss.dlgA') and strings:
                    lines.append(strings[-1])
                elif name in ('hss.showTextMenu', 'hss.showPremiumTextMenu'):
                    lines.extend(strings)
            for child in node:
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
    walk(body)
    return narration, lines


def background_asset(resource, name):
    """A background's asset: no data, the bank's own or the add-on's."""
    from exp_runtime.creator.model import Asset
    if resource >= hss_backgrounds.ADDON_BG_BASE:
        return Asset(resource, name.replace('_', ' '), None, ADDON_ID)
    return Asset(resource, name.replace('_', ' '), None)


def scene_background(episode, scene, body, title, previous):
    """(resource id, place, how) of the background a scene plays over (hss_backgrounds: its words, or its entry in the
    overrides file). A scene that names no place keeps `previous` (its quest's earlier scene's place), else the quad.
    Without the add-on (no art), the shared bank's pictures for the places it has (hss_backgrounds.BANK)."""
    addon = episode.table is not None
    override = episode.background_overrides.get(f'{episode.chain.get("id", "")}/{scene}')
    narration, lines = scene_texts(body)
    place, time, how = hss_backgrounds.choose(narration, lines, title, addon=addon)
    if isinstance(override, int):
        return override, None, 'override'
    if override and (addon or override in hss_backgrounds.BANK):
        place, how = override, 'narration'                # (a reviewed place counts as the narration's)
    elif how == 'default' and previous:
        place = previous
    return hss_backgrounds.bank_id(place, time, addon), place, how


def opening_background(episode):
    """The opening's background: the school by day (the add-on's), or without the add-on the shared bank's school building."""
    return hss_backgrounds.bank_id(OPENING_PLACE) if episode.table is not None else PLACEHOLDER_BACKGROUND


def card_background(episode):
    """The title card's background: the place its staging names ("card"; owner, 2026-12-30: SHS's cards show where the
    story is, not always the school), else the opening's."""
    card = episode.staging.get('card')
    return (card and hss_staging.picture_id(card, episode.table is not None)) or opening_background(episode)


def requirements(quest):
    return [r for r in Game._list(quest.get('completion_requirements_list') or {}) if isinstance(r, dict)]


def quest_scenes(quest):
    """A quest's scenes in play order, [(invocation, kind)]: its intro, then the scenes its requirements have the
    player play ("pass script": the quest card's buttons, Opening Night's "Julian!" and "Payton!"; owner, 2026-12-05,
    when batch 5 found them missing: Quiz Bowl's last question, the play's own scenes), in the card's order, then its
    outro."""
    scenes = [(quest.get('start_script'), 'intro')]
    scenes += [(r['script_to_pass'], 'inter') for r in requirements(quest) if isinstance(r.get('script_to_pass'), dict)]
    return scenes + [(quest.get('end_script'), 'outro')]


def request_text(quote):
    """A quest's quote as its giver says it: the how-to-play note in brackets left out."""
    text = re.sub(r'\s*\([^)]*\)\s*', ' ', quote or '').strip()
    return re.sub(r' {2,}', ' ', text)


def latin(value):
    """Text as SHS's fonts can draw it: typographic punctuation as ASCII (LATIN) and an accented letter as its plain one
    ("café" -> "cafe"): the APK's bitmap fonts have no glyph above ASCII, and the dialogue's layout measures with them in
    HD too (H6: a FontError stopped three main-story episodes at their "é")."""
    import unicodedata
    value = value.translate(LATIN).replace('\r', '').replace('\n', ' ')
    value = ''.join(c for c in unicodedata.normalize('NFKD', value) if not unicodedata.combining(c))
    value = re.sub(r' {2,}', ' ', value).strip()
    if not value.isascii():
        raise TranslateError(f'text SHS fonts cannot draw: {value!r}')
    return value


def story_text(value, tokens=None):
    """HSS text as SHS shows it: `~emphasis~` as SHS's own emphasis (backticks), each `{TOKEN}` as the name key or name
    `tokens` gives it ({YOU} always the player's name key); Latin-1, as the creator compiles story text."""
    tokens = dict(tokens or {}, YOU=NAME_KEY)

    def named(match):
        if match.group(1) not in tokens:
            raise TranslateError(f'token {{{match.group(1)}}}')
        return tokens[match.group(1)]
    return latin(TOKEN.sub(named, value.replace('~', '`')))


def classmate_name(seed, gender, game_names):
    """A generic classmate's name from the game's starting-name lists, the same every build (by `seed`)."""
    pool = game_names.get(gender) or game_names.get('male') or ['Alex']
    return pool[zlib.crc32(seed.encode()) % len(pool)]


def generic_gender(seed):
    return 'female' if zlib.crc32(f'gender/{seed}'.encode()) % 2 else 'male'


# Names past the game's starting names (owner, 2026-12-01): 92 guys' looks, and 85 of HSS's 97 guys' names aren't a cast
# member's. Only ever added to, at the end (the looks that take them are the last to run out).
MORE_NAMES = {'male': ('Adam', 'Bryce', 'Garrett', 'Gilberto', 'Tony', 'Walter', 'Stan')}
# The owner's swaps after the labelled sheet (2026-12-01): the two looks going by these names trade them.
NAME_SWAPS = (('Gilberto', 'Chuck'), ('Garrett', 'Horace'), ('Austin', 'Royal'), ('Walter', 'Howard'),
              ('Bryce', 'Kanoro'), ('Edward', 'Zander'), ('Emilio', 'Hiroto'), ('Caitlin', 'Zoe'), ('Alex', 'Tsering'))


def look_names(table, game_names, cast_names=()):
    """{look key: name}: one name a look, so a face always goes by it (owner, 2026-12-01). The cast's are their own; the
    generic classmates (`_JOCK_`: their name keys' defaults, Episode.generic_key), then the dates' pool and the typed
    picks' looks, each take one of the game's starting names, seeded by the key, that no cast member or earlier look has;
    once a gender's run out, the next of its MORE_NAMES (so the earlier looks keep theirs); past those too, the name the
    fewest looks have (never two in one quest's picks: quest_classmate)."""
    names, used = {}, defaultdict(int)
    generics = set(table.generics)
    for key, name, _ in table.entries:
        if not key.startswith(('preset/', 'date/', 'pick/')) and key not in generics:
            names[key] = name
    # (no word of any cast member's name, looks or not: "Chris" for Chris Winters, "Edwin" for Prof. Edwin)
    cast = {word for name in list(cast_names) + list(names.values()) for word in name.split()}

    def unused(key, gender, start):
        pool = game_names.get(gender) or game_names.get('male') or ['Alex']
        order = [pool[(start + i) % len(pool)] for i in range(len(pool))]
        free = [name for name in order if name not in cast] or order
        if all(used[name] for name in free):
            more = [name for name in MORE_NAMES.get(gender, ()) if name not in cast and not used[name]]
            free = more[:1] or free
        names[key] = min(free, key=lambda name: used[name])
        used[names[key]] += 1
    for key, _, _ in table.entries:
        if key in generics:
            unused(key, generic_gender(key), zlib.crc32(key.encode()))         # (classmate_name's, while it's free)
    for key, _, _ in table.entries:
        if key.startswith(('date/', 'pick/')):
            unused(key, key.split('/')[-2], zlib.crc32(f'name/{key}'.encode()))
    named = {name: key for key, name in names.items() if key in generics or key.startswith(('date/', 'pick/'))}
    for a, b in NAME_SWAPS:
        if a in named and b in named:
            names[named[a]], names[named[b]] = b, a
    return names


def variable(name):
    name = re.sub(r'\W', '_', name).lower()
    if not re.fullmatch(r'[a-z_][a-z0-9_]*', name):
        raise TranslateError(f'variable {name!r}')
    return name


def string(arg):
    if arg[0] != 'str':
        raise TranslateError(f'not a string: {arg}')
    return arg[1]


# -- the store's keys -------------------------------------------------------------------------------------------------------
class StoreKeys:
    """hss_store_keys.json: {"flags": {"QUEST|key": n}, "finished": {"QUEST": n}, "codes": {"REFERENCE": n}} -- the
    store keys of the quest properties another chain reads and the quests another chain checks are finished, and the
    numbers that stand for named characters. Only ever added to."""

    def __init__(self, data=None):
        data = data or {}
        self.flags = dict(data.get('flags', {}))
        self.finished = dict(data.get('finished', {}))
        self.codes = dict(data.get('codes', {}))
        self.partners = list(data.get('partners', []))     # the setup's love interests, in order
        # the generic classmates the chains name ('_JOCK_', 'FIRST_CLASSMATE'; not the dates' one-quest companions), in
        # the order their portrait banks are numbered in the add-on (hss_art.LookTable): only ever added to
        self.generics = list(data.get('generics', []))
        # the typed picks' own looks ('JOCK/female/0': hss_art.LookTable, after the dates' pool), likewise
        self.pick_looks = list(data.get('pick_looks', []))

    @classmethod
    def load(cls, path=KEYS_FILE):
        path = Path(path)
        return cls(json.loads(path.read_text(encoding='utf-8')) if path.exists() else None)

    def save(self, path=KEYS_FILE):
        Path(path).write_text(json.dumps(dict(flags=self.flags, finished=self.finished, codes=self.codes,
                                              partners=self.partners, generics=self.generics,
                                              pick_looks=self.pick_looks), indent=1, sort_keys=True) + '\n',
                              encoding='utf-8', newline='\n')

    def add_generics(self, references):
        """The generic classmates `references` not yet kept, added after the others (sorted); returns how many."""
        new = [r for r in sorted(references) if r not in self.generics]
        self.generics += new
        return len(new)

    def add_pick_looks(self, picks):
        """The looks the typed picks `picks` ([(quest, type, gender)], one a pick) need and don't have, added after the
        others (sorted): per clique and gender one, two for a clique picked PICK_VARIETY_AT times or more, and as many
        as one quest picks of that clique and gender (owner, 2026-12-01: a quest's picks show different faces); the
        clique classmate's own look counts where it's that gender. Returns how many."""
        import hss_art
        uses, in_quest = defaultdict(int), defaultdict(int)
        for quest, type_name, gender in picks:
            uses[type_name] += 1
            in_quest[quest, type_name, gender] += 1
        most = defaultdict(int)
        for (_, type_name, gender), count in in_quest.items():
            most[type_name, gender] = max(most[type_name, gender], count)
        wanted = []
        for type_name, gender in sorted(most):
            variants = max(2 if uses[type_name] >= hss_art.PICK_VARIETY_AT else 1, most[type_name, gender])
            own = f'_{type_name}_'
            have = 1 if own in self.generics and generic_gender(own) == gender else 0
            wanted += [f'{type_name}/{gender}/{n}' for n in range(variants - have)]
        new = [w for w in wanted if w not in self.pick_looks]
        self.pick_looks += new
        return len(new)

    def add(self, scan):
        """What a scan found (Scan) added after what's there, in a sorted order; returns how many keys are new."""
        new = 0
        for pair in sorted(scan.flags):
            name = '|'.join(pair)
            if name not in self.flags:
                self.flags[name] = FLAG_BASE + len(self.flags); new += 1
        for quest in sorted(scan.finished):
            if quest not in self.finished:
                self.finished[quest] = FINISHED_BASE + len(self.finished); new += 1
        for reference in sorted(scan.references):
            if reference not in self.codes:
                self.codes[reference] = CODE_BASE + len(self.codes); new += 1
        for partner in scan.partners:
            if partner not in self.partners:
                self.partners.append(partner); new += 1
        if FLAG_BASE + len(self.flags) > FINISHED_BASE or FINISHED_BASE + len(self.finished) > 32767:
            raise TranslateError('store keys overflow their ranges')
        return new

    def flag(self, quest, key):
        return self.flags.get(f'{quest}|{key}')

    def code(self, reference):
        if reference in ('', None):
            return CODE_NONE
        if reference == 'YOU':
            return CODE_YOU
        reference = ALIASES.get(reference, reference)
        if reference not in self.codes:
            raise TranslateError(f'no code for {reference!r}: run `keys`')
        return self.codes[reference]


@dataclass
class Scan:
    """What every chain's scripts need from the store: quest properties read from another chain ((quest, key)), quests
    checked as finished from another chain, the references compared as people, and the setup's love interests."""
    flags: set = field(default_factory=set)
    finished: set = field(default_factory=set)
    references: set = field(default_factory=set)
    partners: list = field(default_factory=list)


IDENTITY_CALLS = ('hss.getDatingPartnerReferenceName', 'hss.getCharacterReferenceNameByProperty',
                  'hss.getDatingPartnerReferenceNameByProperty')


def scan(game: Game):
    result = Scan()
    chain_of = {q.get('id'): c.get('id') for c in game.chains() for q in game.quests(c)}
    result.references.update(r for r in game.cast() if r)
    for chain in game.chains():
        chain_id = chain.get('id')
        for reference in (chain.get('dating_reference_name'), chain.get('connected_reference_name')):
            if reference:
                result.references.add(ALIASES.get(reference, reference))

        def walk(node):
            if isinstance(node, tuple):
                if node and node[0] == 'callx':
                    name = lua_subset.dotted(node[1])
                    args = node[2]
                    if name in ('hss.getGameProperty', 'hss.hasGameProperty') and len(args) >= 2 \
                            and args[0][0] == 'str' and args[1][0] == 'str':
                        quest = PROPERTY_QUESTS.get(args[0][1], args[0][1])
                        if chain_of.get(quest, chain_id) != chain_id:
                            result.flags.add((quest, args[1][1]))
                    elif name == 'hss.tutorialIsQuestFinished' and args and args[0][0] == 'str':
                        if chain_of.get(args[0][1], chain_id) != chain_id:
                            result.finished.add(args[0][1])
                    elif name in IDENTITY_CALLS + ('hss.getCharacterGender', 'hss.getCharacterType') and args \
                            and args[0][0] == 'str' and not args[0][1].startswith('QUEST_CHAR'):
                        if args[0][1] != 'YOU':
                            result.references.add(ALIASES.get(args[0][1], args[0][1]))
                if node and node[0] == 'binop' and node[1] in ('==', '~='):
                    for call, other in ((node[2], node[3]), (node[3], node[2])):
                        if call[0] == 'callx' and lua_subset.dotted(call[1]) in IDENTITY_CALLS and other[0] == 'str' \
                                and other[1] not in ('', 'YOU'):
                            result.references.add(ALIASES.get(other[1], other[1]))
                for child in node:
                    walk(child)
            elif isinstance(node, list):
                for child in node:
                    walk(child)
        try:
            for _, body in game.chain_functions(chain).values():
                walk(body)
        except (TranslateError, lua_subset.LuaSyntaxError):
            continue
    result.finished.update(all_stars(game).values())     # (who has joined your school: the All-Star swap, admitted())
    counts = defaultdict(int)
    for chain in game.chains():
        if chain.get('id', '').startswith('date_') and chain.get('dating_reference_name'):
            counts[ALIASES.get(chain['dating_reference_name'], chain['dating_reference_name'])] += 1
    result.partners = sorted(counts, key=lambda r: (-counts[r], r))
    return result


# -- Lua -> graph -------------------------------------------------------------------------------------------------------
class Builder:
    """Walks a chain's scenes in order, appending creator nodes. `pending` holds the open exits, (node id, slot): 'next',
    'otherwise' or ('option', i); the next node takes them all."""

    def __init__(self, episode, prefix='n'):
        from exp_runtime.creator.model import Node
        self.Node = Node
        self.episode = episode
        self.prefix = prefix
        self.nodes, self.pending, self.count = [], [], 0
        self.returns = []               # the open exits of each inlined function's `return`
        self.depth = 0
        self.arm = 0                    # how many `if` arms deep the walk is
        self.story_only = False         # (a staging prologue: only statements that say something)
        self.scene_line = 0             # the current scene's next line's number (hss_staging's "lines")
        self.shown = self.playing = None    # the background and track last set (None: set the next one regardless)
        self.backgrounds, self.tracks = set(), set()
        self.first_track = None         # the episode's own track, started by the first scene with none of its own
        self.started = False            # (whether any music has been started yet)

    # staging (hss_staging): pictures, music and narration set by hand
    def show(self, picture, force=False):
        if picture is not None and (force or picture != self.shown):
            self.add('background', asset=picture, params={'variant': 0})
            self.backgrounds.add(picture)
        self.shown = picture if picture is not None else self.shown

    def play(self, track, force=False):
        if track is None and not self.started:
            track = self.first_track
        if track is not None and (force or track != self.playing):
            self.add('music', params={'resource': track, 'loop': True})
            self.tracks.add(track)
            self.started = True
        self.playing = track if track is not None else self.playing

    def theme(self, character, expression):
        """`character`'s box colour set to `expression` (THEME_OF_GENDER) as the game is played: property 651 through a
        score node, whose owner (the character's number in the compiled episode) translate() fills in at the end."""
        node = self.add('score', params={'owner': 0, 'key': THEME_PROPERTY, 'operation': 'set', 'value': 0,
                                         'notification': '', 'result': 'theme_set', 'expression': expression})
        self.episode.theme_nodes.append((node, character))

    def stage(self, cue):
        """A staging cue ({"bg", "music", "narration"}): its picture and track (the add-on's), then its narration. Inside
        an `if` arm the other arms don't see the change, so the next picture and track after it are set regardless."""
        episode = self.episode
        addon = episode.table is not None
        if cue.get('bg'):
            self.show(hss_staging.picture_id(cue['bg'], addon), force=True)
        if cue.get('music') and addon:
            self.play(hss_staging.track_id(cue['music']), force=True)
        for text in cue.get('narration') or ():
            self.add('dialogue', text=story_text(text, episode.tokens()))
        if self.arm and (cue.get('bg') or cue.get('music')):
            self.shown = self.playing = None

    def cue(self, who, text):
        """Before a scene's line: its staging cue, if any (and the line logged for hss_staging.dump). The text to show:
        the line's, the cue's own ("text") or None for one left out ("skip")."""
        episode = self.episode
        if episode.scene is None:
            return text
        n = self.scene_line
        self.scene_line += 1
        episode.line_log.append((episode.scene, n, self.arm, who, text))
        if episode.line_range is not None and not episode.line_range[0] <= n <= episode.line_range[1]:
            return None
        cue = ((episode.staging.get('scenes') or {}).get(episode.scene, {}).get('lines') or {}).get(str(n))
        if cue:
            if cue.get('date_night') is not None:
                # (a date night inside a scene, before this line: where the evening falls mid-scene; 2026-12-05, The
                # Final Tally's party planning, then "On the day of the party")
                if self.arm:
                    raise TranslateError(f'staging: a date night inside an if arm ({episode.scene} line {n})')
                scene, line = episode.scene, self.scene_line
                date_night(self, episode, cue['date_night'], scene)
                episode.scene, self.scene_line = scene, line
            self.stage(cue)
            if cue.get('skip'):
                return None
            if cue.get('text'):
                return story_text(cue['text'], episode.tokens())
            for wrong, right in (cue.get('fix') or {}).items():
                # (a typo in the game's line: the smallest piece around it and its correction; owner, 2026-12-04)
                if wrong not in text:
                    raise TranslateError(f'staging: {episode.scene} line {n} has no {wrong!r}')
                text = text.replace(wrong, right)
        return text

    def add(self, kind, **fields):
        self.count += 1
        node = self.Node(f'{self.prefix}{self.count}', kind, **fields)
        self.nodes.append(node)
        self.link(node.id)
        self.pending = [] if kind in ('end', 'choice', 'branch', 'text_branch') else [(node.id, 'next')]
        return node

    def link(self, target):
        by_id = {n.id: n for n in self.nodes}
        for node_id, slot in self.pending:
            source = by_id[node_id]
            if slot == 'next':
                source.next = target
            elif slot == 'otherwise':
                source.otherwise = target
            else:
                source.options[slot[1]].target = target
        self.pending = []

    def store(self, key, expression, operation='set', key_expression=''):
        """Sets (or adds to) the game store's `key` (or the key `key_expression` works out as the story runs)."""
        self.add('score', params={'owner': STORE_OWNER, 'key': key, 'operation': operation, 'value': 0,
                                  'notification': '', 'result': 'stored', 'expression': expression,
                                  'key_expression': key_expression})

    def text(self, kind, key, value):
        """A name key set (`set_text`), or set only while empty (`text_default`)."""
        self.add(kind, text=value, params={'key': key})

    def choice(self, title, answers, *, timeout_ms=0, shuffle=False, hidden=False, conditions=None):
        """A choice; returns the exits of its answers, one list each (the last the timeout's when `hidden`).
        `conditions`: each answer's, shown only while it holds ('' always)."""
        from exp_runtime.creator.model import Choice
        options = [Choice(a, '', c) for a, c in zip(answers, conditions or [''] * len(answers))]
        if hidden:
            options.append(Choice('...', '', '0'))      # (never shown: where the timer lands, or a one-answer menu's pair)
        node = self.add('choice', text=title, options=options,
                        timeout_ms=timeout_ms, timeout_option=len(answers) if timeout_ms else 0,
                        params={'shuffle': shuffle})
        return [[(node.id, ('option', i))] for i in range(len(options))]

    def branch(self, expression):
        """A condition; returns (the exits when true, when false)."""
        node = self.add('branch', params={'expression': expression})
        return [(node.id, 'next')], [(node.id, 'otherwise')]

    # statements
    def block(self, statements):
        for statement in statements:
            self.statement(statement)

    def statement(self, s):
        kind = s[0]
        if self.story_only and not speaks(s):
            # (a prologue's machinery: arrows, store tips, its config checks; its variables kept where they can be)
            if kind in ('local', 'assign'):
                try:
                    self.statement_kept(s)
                except TranslateError:
                    pass
            return
        self.statement_kept(s)

    def statement_kept(self, s):
        kind = s[0]
        if kind == 'call':
            self.call(s[1])
        elif kind == 'local':
            for name, value in zip(s[1], s[2]):
                self.assign(name, value)
        elif kind == 'assign':
            for target, value in zip(s[1], s[2]):
                if target[0] != 'name':
                    raise TranslateError(f'assignment to {target[0]}')
                self.assign(target[1], value)
        elif kind == 'if':
            self.if_(s[1], s[2])
        elif kind == 'while':
            self.while_(s[1], s[2])
        elif kind == 'do':
            self.block(s[1])
        elif kind == 'function':
            pass                        # (a helper defined inside a scene: called by name, inlined from the script's)
        elif kind == 'return' and not s[1]:
            if not self.returns:
                raise TranslateError('return outside a function')
            self.returns[-1].extend(self.pending)
            self.pending = []
        else:
            raise TranslateError(f'statement {kind}')

    def assign(self, name, value):
        if value[0] == 'callx' and lua_subset.dotted(value[1]) == 'hss.showChallenge':
            self.challenge(value[2], name)
            return
        if value[0] == 'callx' and lua_subset.dotted(value[1]) in ('hss.showTextMenu', 'hss.showPremiumTextMenu'):
            self.text_menu(value[2], name, premium=lua_subset.dotted(value[1]) == 'hss.showPremiumTextMenu')
            return
        if value[0] == 'str':
            self.episode.string_locals[name] = value[1]
        if value[0] == 'callx' and lua_subset.dotted(value[1]) == 'math.random':
            # math.random(n): 1..n (math.random(a, b): a..b), from the native random (service 27: 0..bound-1)
            bounds = [self.episode.expression(a) for a in value[2]]
            if not bounds or not all(b.lstrip('-').isdigit() for b in bounds):
                raise TranslateError('math.random with no fixed bounds')
            low, high = (1, int(bounds[0])) if len(bounds) == 1 else (int(bounds[0]), int(bounds[1]))
            self.add('random', params={'bound': high - low + 1, 'result': variable(name)})
            self.add('set', variable=variable(name), params={'expression': f'({variable(name)} + {low})'})
            return
        self.add('set', variable=variable(name), params={'expression': self.episode.expression(value)})

    def if_(self, arms, otherwise):
        (cond, body), rest = arms[0], arms[1:]
        yes, no = self.branch(self.episode.expression(cond))
        self.pending = yes
        self.arm += 1
        self.block(body)
        ends = self.pending
        self.pending = no
        if rest:
            self.if_(rest, otherwise)
        elif otherwise:
            self.block(otherwise)
        self.arm -= 1
        self.pending = ends + self.pending

    def while_(self, cond, body):
        yes, no = self.branch(self.episode.expression(cond))
        test = yes[0][0]
        self.pending = yes
        self.block(body)
        self.link(test)                 # (back to the test)
        self.pending = no

    def call(self, expr):
        if expr[0] == 'method':
            return                      # (ScriptManager / object calls: the game's own machinery)
        name = lua_subset.dotted(expr[1]) if expr[0] == 'callx' else None
        args = expr[2] if expr[0] == 'callx' else []
        episode = self.episode
        if name in IGNORED or (name or '').startswith(IGNORED_PREFIXES):
            return
        if self.story_only and name == 'hss.evt' and TUTORIAL_NOTE.search(episode.text(args[1])):
            episode.dropped.append(episode.text(args[1]))
            return                      # (the tutorial's how-to-play notes)
        if name in ('hss.dlg', 'hss.dlgA', 'hss.showDialog'):
            animation = args[3] if name == 'hss.dlgA' and len(args) > 3 else (args[5] if len(args) > 5 else None)
            self.line(args[1], args[2], animation)
        elif name == 'hss.evt':
            text = episode.text(args[1])
            if INSTRUCTION.search(text):
                episode.dropped.append(text)
                return
            text = self.cue('', text)
            if text is not None:
                self.add('dialogue', text=text)
        elif name == 'hss.showQuestComplete':
            title = episode.quest.get('title') if episode.quest else ''
            self.add('notice', text=latin(f'{title}: complete!') if title else 'Quest complete!')
        elif name in ('hss.showDateComplete', 'hss.showHwuDateComplete'):
            if not episode.date_night:
                self.add('notice', text=DATE_COMPLETE)      # (a date night says how the couple is doing instead)
        elif name in ('hss.showDateSalvage', 'hss.showBreakup'):
            return                      # (the builder's date outcome cards)
        elif name in ('hss.showTextMenu', 'hss.showPremiumTextMenu'):
            self.text_menu(args, None, premium=name == 'hss.showPremiumTextMenu')
        elif name == 'hss.startChallenge':
            self.challenge_start()
        elif name == 'hss.endChallenge':
            self.challenge_end(args[0])
        elif name in ('hss.setQuestProperty', 'hss.addToQuestProperty'):
            self.set_property(episode.quest_id, string(args[0]), args[1], add=name == 'hss.addToQuestProperty')
        elif name in ('hss.setGameProperty', 'hss.addToGameProperty'):
            self.set_property(string(args[0]), string(args[1]), args[2], add=name == 'hss.addToGameProperty')
        elif name in episode.functions:
            self.inline(name, args)
        else:
            raise TranslateError(f'call {name or expr[0]}')

    def set_property(self, quest, key, value, add=False):
        episode = self.episode
        local = episode.property_variable(quest, key)
        expression = episode.expression(value)
        self.add('set', variable=local, params={'expression': f'({local} + {expression})' if add else expression})
        flag = episode.keys.flag(quest, key)
        if flag is not None:
            self.store(flag, local)

    def inline(self, name, args):
        parameters, body = self.episode.functions[name]
        if self.depth > 8:
            raise TranslateError(f'{name} calls itself')
        for parameter, arg in zip(parameters, args):
            if parameter != 'co':
                if arg[0] == 'str':
                    self.episode.string_locals[parameter] = arg[1]
                self.add('set', variable=variable(parameter), params={'expression': self.episode.expression(arg)})
        self.depth += 1
        self.returns.append([])
        self.block(body)
        self.pending += self.returns.pop()
        self.depth -= 1

    def line(self, who, text, animation):
        expression_slot = 0
        if animation is not None and animation[0] == 'num':
            expression_slot = EXPRESSION.get(int(animation[1]), 0)
        character, name = self.episode.speaker(who)
        shown = self.cue(name or character, self.episode.text(text))
        if shown is None:
            return
        # (a pick that is the player speaks as the player, on their side: The Party Girl's "Are these girls bothering
        # you, Payton?" is the player's own line, HSS sending them; owner, 2026-12-08)
        you = self.episode.slot_you.get(int(character[1:])) if re.fullmatch(r'q[123]', character or '') else None
        if you == 'always':
            character, name = self.episode.player()
        elif you == 'maybe':
            yes, no = self.branch(f'(qc{character[1:]} == {CODE_YOU})')
            self.pending = yes
            player, _ = self.episode.player()
            self.add('dialogue', text=shown, character=player, expression=expression_slot)
            ends = self.pending
            self.pending = no
            self.add('dialogue', text=shown, character=character, expression=expression_slot)
            self.pending += ends
            YOU_PICK_LINES.append((self.episode.chain.get('id'), you))
            return
        if you:
            YOU_PICK_LINES.append((self.episode.chain.get('id'), you))
        if character:
            self.add('dialogue', text=shown, character=character, expression=expression_slot)
        else:
            # (no portrait: a named line, as the creator writes one)
            self.add('dialogue', text=shown, speaker=name,
                     theme=self.episode.named_themes.get(name, THEME_FEMALE))

    def challenge(self, args, result):
        """Extra Credit's question (hss.showChallenge(co, score, top character, top text, animation, bottom character,
        bottom text, right answer, three wrong ones)): the top line, its `^word^` emphasised; then the bottom text as a
        choice of the four answers, shuffled; a wrong one says TRY_AGAIN and asks again with it disabled in its place (HSS
        crosses it out and disables its button: ScriptChallenge::markButtonWrong), the right one adds its try's
        CHALLENGE_POINTS to `result` with a notice and the bottom character says the line with it filled in. The order
        is shuffled here, once a question (challenge_order): the native shuffle moves labels but leaves the rows' enabled
        flags where they were (engine service 4), so a disabled answer would land on another's place."""
        episode = self.episode
        if len(args) != 11 or any(a[0] != 'str' for a in (args[3], args[6], *args[7:])):
            raise TranslateError('showChallenge with unexpected arguments')
        top_who, top_text, animation, bottom_who = args[2], args[3], args[4], args[5]
        self.line(top_who, ('str', top_text[1].replace('^', '~')), animation)
        prompt = episode.text(args[6])
        answers = [episode.text(a) for a in args[7:]]
        if episode.scene is not None:
            episode.line_log.append((episode.scene, None, self.arm, 'CHOICE', f'{prompt} [{" | ".join(answers)}]'))
        for tried in CHALLENGE_TRIED:
            self.add('set', variable=tried, params={'expression': '0'})
        ends, wrong, retry = [], [], None
        for k, points in enumerate(CHALLENGE_POINTS):
            if k:
                self.pending = wrong
                node = self.add('dialogue', text=TRY_AGAIN)
                retry = node.id
            order = challenge_order(prompt, answers)
            conditions = [''] + [f'({tried} == 0)' for tried in CHALLENGE_TRIED]
            shown = self.choice(prompt, [answers[i] for i in order], conditions=[conditions[i] for i in order])
            exits = [shown[order.index(i)] for i in range(len(answers))]
            self.pending = exits[0]
            self.add('set', variable=variable(result), params={'expression': f'({variable(result)} + {points})'})
            self.add('notice', text=f'+{points} points!')
            ends += self.pending
            wrong = []
            for tried, pending in zip(CHALLENGE_TRIED, exits[1:]):
                self.pending = pending
                self.add('set', variable=tried, params={'expression': '1'})
                wrong += self.pending
        self.pending = wrong
        self.link(retry)                # (wrong again on the last try: asked again for its points)
        self.pending = ends
        # The blank is two or more underscores ("___ for it", "a ____ friend"), now and then with a space before its mark.
        said = (re.sub(r'__+(?:\s+(?=[!?.,]))?', lambda _: answers[0], prompt) if '__' in prompt
                else f'{prompt} {answers[0]}')
        if said[-1:].isalnum():
            said += '.'
        character, name = episode.speaker(bottom_who)
        if character:
            self.add('dialogue', text=said, character=character, expression=0)
        else:
            self.add('dialogue', text=said, speaker=name, theme=episode.named_themes.get(name, THEME_FEMALE))

    def challenge_start(self):
        """A challenge's start (hss.startChallenge()): where trying the part again comes back to (challenge_end); HSS's
        score bar is left out (each right answer's points are noticed instead)."""
        spec = (self.episode.quest or {}).get('challenge')
        if spec is not None:
            self.challenge_from = self.add('set', variable='edu_part', params={'expression': str(spec.get('node', 0))})

    def challenge_end(self, score):
        """A challenge's end (hss.endChallenge(score)): the part's best score kept (the store's EDU_BEST_BASE + its map
        node), its stars by the best and the quest's thresholds (the config's) on a panel (CHALLENGE_DONE; a notice
        waits for a next line, and the last part has none), then the classmates' scores ranked with the best (RANKINGS),
        and while the best has no star, an offer to play the part again (RETRY_PART)."""
        spec = (self.episode.quest or {}).get('challenge')
        if spec is None:
            raise TranslateError('endChallenge outside an Extra Credit challenge')
        self.part_end(spec, self.episode.expression(score))

    def part_end(self, spec, total, perfect=True):
        """An Extra Credit part's or round's end, `total` its score (an expression): challenge_end. `perfect`: three stars
        is the most there is (a part's; a round's score goes on past its score bar's end)."""
        (one, two, three), most = spec['stars'], spec['most']
        best = prop(EDU_BEST_BASE + spec.get('node', 0))
        self.store(EDU_BEST_BASE + spec.get('node', 0), f'(({total} > {best}) * {total} + ({total} <= {best}) * {best})')
        lines = [(f'{best} >= {three}', f'3 stars! A perfect {most} points!' if perfect and three >= most else '3 stars!'),
                 (f'{best} >= {two}', '2 stars!'),
                 (f'{best} >= {one}', '1 star!'),
                 ('', NO_STARS)]
        ends = []
        for condition, stars in lines:
            if condition:
                yes, no = self.branch(condition)
                self.pending = yes
            for better, said in ((f'({total} < {best})', f'{{{total}}} points this time; your best is {{{best}}}. '),
                                 ('', f'{{{total}}} points! ')):
                if better:
                    worse, same = self.branch(better)
                    self.pending = worse
                self.add('message', text=said + stars, params={'title': CHALLENGE_DONE, 'flag': 0})
                ends += self.pending
                if better:
                    self.pending = same
            if condition:
                self.pending = no
        self.pending = ends
        self.rankings(spec.get('classmates') or [], best)
        if getattr(self, 'challenge_from', None) is not None:
            yes, no = self.branch(f'({best} < {one})')
            self.pending = yes
            again, on = self.choice(RETRY_PART[0], RETRY_PART[1])
            self.pending = again
            self.link(self.challenge_from.id)
            self.pending = no + on

    def bubble_round(self, quest):
        """An Extra Credit bubble round (extra_credit_chains): for a player with Use Translated Mini-Games on, the round
        (its best so far on its score bar, the tutorial offered until a round has been played), then its end as a part's,
        whose retry plays the round again."""
        spec = quest['challenge']
        best = prop(EDU_BEST_BASE + spec['node'])
        self.add('minigames_available', params={'for': 'hss_bubbles', 'result': ROUNDS_VAR})
        playing, off = self.branch(f'({ROUNDS_VAR} > 0)')
        self.pending = playing
        self.challenge_from = self.add('hss_bubbles', params={'round': quest['bubble_round'], 'best': best,
                                                              'tutorial': f'({prop(EDU_TUTORIAL)} == 0)',
                                                              'result': ROUND_SCORE})
        self.store(EDU_TUTORIAL, '1')
        self.part_end(spec, ROUND_SCORE, perfect=False)
        self.challenge_from = None
        self.pending += off

    def rankings(self, classmates, best):
        """The classmates' scores (`classmates`: [reference, score], highest first) with the player's `best` among them,
        as HSS ranked them (EducationLogic::getHighScores), on a RANKINGS panel."""
        if not classmates:
            return
        names = [(self.episode.person(reference)[1], value) for reference, value in classmates]
        ends = []
        for place in range(len(names) + 1):
            # (the player goes above an equal score)
            above = f'({best} < {names[place - 1][1]})' if place else ''
            here = f'({best} >= {names[place][1]})' if place < len(names) else ''
            condition = ' * '.join(c for c in (above, here) if c)
            yes, no = self.branch(condition) if place < len(names) else (self.pending, [])
            self.pending = yes
            rows = names[:place] + [(RANKED_YOU, f'{{{best}}}')] + names[place:]
            self.add('message', text='\n'.join(f'{k}. {name}: {value}' for k, (name, value) in enumerate(rows, 1)),
                     params={'title': RANKINGS, 'flag': 0})
            ends += self.pending
            self.pending = no
        self.pending = ends

    def text_menu(self, args, result, premium=False):
        """A menu: a choice whose answers each set the result (0-based, as hss.showTextMenu returns) and go on; a timed
        one's timer lands on a hidden answer that sets -1, the value the scripts' `else` takes as the timeout."""
        episode = self.episode
        title = episode.text(args[1]) if len(args) > 1 and args[1][0] == 'str' else ''
        answers = [episode.text(('str', a)) for a in string(args[2]).split('|')]
        cue = ((episode.staging.get('scenes') or {}).get(episode.scene, {})
               if episode.scene is not None and episode.staging else {})
        # (a typo in a menu's prompt or answers, which `fix` can't reach: the scene's "menu_fix"; 2026-12-05, "Viking
        # Bearseker" in Building the Clan's quiz)
        answers = [RING_PRICE.sub('', answer) for answer in answers]
        for shown in (title, *answers):
            if GAME_MARK.search(shown):
                raise TranslateError(f'a mark of the game\'s in a menu: {shown!r}')
        for wrong, right in (cue.get('menu_fix') or {}).items():
            title, answers = title.replace(wrong, right), [a.replace(wrong, right) for a in answers]
        taken = (cue.get('menu_take') or {}).get(title)
        if taken is not None:
            # (a menu about the game rather than the story, taken without asking: the scene's "menu_take"; 2026-12-05,
            # 12 Angry Classmates' "Have you met Kallie?", whose "Not yet!" skipped the jury's opening)
            if taken not in answers:
                raise TranslateError(f'menu_take: {taken!r} is not an answer of {title!r}')
            episode.line_log.append((episode.scene, None, self.arm, 'CHOICE', f'{title} [taken: {taken}]'))
            if result is not None:
                self.add('set', variable=variable(result), params={'expression': str(answers.index(taken))})
            return
        shuffle = len(args) > 3 and args[3] == ('bool', True)
        seconds = args[4] if len(args) > 4 and not premium else ('nil',)
        if seconds[0] not in ('nil', 'num'):
            raise TranslateError(f'menu time {seconds}')
        timeout_ms = int(seconds[1] * 1000) if seconds[0] == 'num' else 0
        if len(answers) > 8:
            raise TranslateError(f'a menu of {len(answers)} answers')
        if episode.scene is not None:
            episode.line_log.append((episode.scene, None, self.arm, 'CHOICE', f'{title} [{" | ".join(answers)}]'))
        hidden = bool(timeout_ms) or len(answers) == 1
        if shuffle and hidden:
            # (the native shuffle moves labels but leaves the rows' shown flags where they were (engine service 4), so
            # the hidden answer's "..." could take a real answer's place: shuffled here, once a menu, as Extra Credit's
            # questions (challenge_order); owner, 2026-12-08: The Cybersmiler's phone call offered "..." for an answer)
            order = challenge_order(title, answers)
            shown = self.choice(title, [answers[i] for i in order], timeout_ms=timeout_ms, hidden=True)
            exits = [shown[order.index(i)] for i in range(len(answers))] + shown[len(answers):]
        else:
            exits = self.choice(title, answers, timeout_ms=timeout_ms, shuffle=shuffle, hidden=hidden)
        ends = []
        for i, pending in enumerate(exits):
            self.pending = pending
            if result is not None:
                self.add('set', variable=variable(result), params={'expression': str(i if i < len(answers) else -1)})
            ends += self.pending
        self.pending = ends


# -- an episode: one chain ---------------------------------------------------------------------------------------------
class Episode:
    """The chain being translated: its quests, scenes and picks, the store keys, and what an expression or a speaker
    means in it."""

    def __init__(self, game: Game, keys: StoreKeys, chain, art=True):
        """`art`: True gives speakers their portraits in the HSS add-on (hss_art.LookTable's banks, by the config's
        looks), False leaves every speaker a named line; or an object with `looks` (hss_art.Looks)."""
        import hss_art
        if art is True:
            from types import SimpleNamespace
            art = SimpleNamespace(looks=hss_art.Looks(game.config))
        self.game, self.keys, self.chain, self.art = game, keys, chain, art or None
        self.quests = game.quests(chain)
        self.functions = {name: value for name, value in game.chain_functions(chain).items()}
        self.chain_quests = {q.get('id'): i for i, q in enumerate(self.quests)}
        self.cast = game.cast()
        self.types = game.types()
        self.game_names = {'female': game.names('female'), 'male': game.names('male')}
        self.quest, self.quest_id, self.quest_index = None, '', -1
        self.slots = {}                 # slot -> the current quest's pick: dict(code=expr, name=text, type=expr, gender=expr)
        self.slot_you = {}              # slot -> 'always' / 'maybe': the pick is (or can be) the player (Builder.line)
        self.string_locals = {}         # a Lua local given a reference name (sec_starting's newFirstCharacterName)
        self.properties = {}            # (quest, key) -> its variable
        self.generics = {}              # name key -> (its default name: text_default, gender)
        self.characters = {}
        self.generic_refs = set()       # the generic classmates this chain names (`keys` keeps them: StoreKeys.generics)
        self.typed_picks = []           # (quest, type, gender) of each typed pick (`keys`: StoreKeys.add_pick_looks)
        self.star_slots = []            # (quest, slot, All-Star) an All-Star may fill (fill_slot, swap_stars)
        self.quest_looks = set()        # the looks the current quest's picks took (one face a pick)
        self.quest_picks = {}           # its classmates (quest_classmate)
        self.asks_couples = calls_any(self.functions, DATING_CALLS)      # (its quests ask the Cast Couples switch)
        self.dropped = []
        self.table, self.presets = None, []     # the add-on's banks; the player's 30 presets' among them
        self.look_names = {}
        if self.art is not None:
            self.table = hss_art.LookTable(self.art.looks, self.cast, keys.generics, generic_gender, keys.pick_looks)
            self.presets = [self.table.bank(f'preset/{n}') for n in range(len(hss_art.PRESETS) * hss_art.PRESETS_PER_ROW)]
            self.look_names = look_names(self.table, self.game_names,
                                         [entry.get('name') or '' for entry in self.cast.values()])
        self.date_refs = {}             # 1, 2 -> the current quest's date's two references
        self.date_night = False         # (playing a date night's scenes: date_night)
        self.background_overrides = hss_backgrounds.overrides()
        self.staging = {}               # the chain's hand staging (hss_staging; translate() loads it)
        self.scene = None               # the scene being built (staging's lines count within it)
        self.slot_people = {}           # {(quest id, slot): the named cast a staged choice offered}
        self.line_range = None          # a prologue entry's ("from", "to") lines: the others left out
        self.line_log = []              # (scene, line, arm depth, speaker, text) of every line, for hss_staging.dump
        self.scene_auto = {}            # scene -> its automatic place and track (and quest), for hss_staging.dump
        self.theme_nodes = []           # (score node, character id): box colours set as the game is played (Builder.theme)
        self.named_themes = {}          # name -> box colour, for a portrait-less character's named lines
        connected = chain.get('connected_reference_name')
        self.connected = ALIASES.get(connected, connected) if connected else None

    # -- portraits
    def portraits(self, bases):
        """The banks `bases` as the add-on's assets (no data: the add-on holds each expression, SD and HD)."""
        from exp_runtime.creator.model import Asset
        names = {self.table.bank(key): name for key, name, _ in self.table.entries}
        return [Asset(base + i, f'{names.get(base, base)} {i}', None, ADDON_ID) for base in sorted(bases) for i in range(5)]

    def portrait_character(self, key, name, bank_key, theme=THEME_FEMALE):
        """A character over the add-on's bank `bank_key` (None, or one the table lacks: a named line), their box in
        `theme`'s colour (by their gender: THEME_MALE, THEME_FEMALE)."""
        from exp_runtime.creator.model import Character
        if key not in self.characters:
            base = self.table.bank(bank_key) if self.table is not None and bank_key else None
            self.characters[key] = Character(key, name, base, theme,
                                             [base + i for i in range(5)] if base is not None else [])
        self.named_themes[name] = self.characters[key].theme
        character = self.characters[key]
        return (key if character.portrait is not None else ''), character.name

    def bank_of(self, reference):
        """A named character's bank in the add-on, or None."""
        if self.table is None:
            return None
        look = ALIASES.get(reference, reference)
        return next((self.table.bank(k) for k in (reference, look) if k in self.cast and self.table.bank(k)), None)

    def slot_character(self, n):
        """Pick `n`'s character: its name key over the portrait slot_art turns to whoever is picked."""
        from exp_runtime.creator.model import Character
        key = f'q{n}'
        if key not in self.characters:
            base = self.presets[0]
            self.characters[key] = Character(key, f'$HSS_Q{n}', base, 2, [base + i for i in range(5)])
        return key

    def date_character(self):
        """A date night's date: DATE_NAME over the portrait date_night turns to whoever was asked out."""
        from exp_runtime.creator.model import Character
        if self.art is None:
            return '', DATE_NAME
        if DATE_SLOT not in self.characters:
            base = self.presets[0]
            self.characters[DATE_SLOT] = Character(DATE_SLOT, DATE_NAME, base, 2, [base + i for i in range(5)])
        return DATE_SLOT, DATE_NAME

    def match_character(self):
        """Matchmaker's first of the couple (free_dates): MATCH_NAME over the portrait it turns to them."""
        from exp_runtime.creator.model import Character
        if self.art is None:
            return '', MATCH_NAME
        if MATCH_SLOT not in self.characters:
            base = self.presets[0]
            self.characters[MATCH_SLOT] = Character(MATCH_SLOT, MATCH_NAME, base, 2, [base + i for i in range(5)])
        return MATCH_SLOT, MATCH_NAME

    def look_character(self, number):
        """Preset `number` as a character the look picker shows."""
        from exp_runtime.creator.model import Character
        key = f'look{number + 1}'
        if key not in self.characters:
            base = self.presets[number]
            self.characters[key] = Character(key, f'Look {number + 1}', base, 2, [base + i for i in range(5)])
        return key

    def player(self):
        """The player: their name key on their lines, over the look they picked (the opening sets it, D4), on the left
        and turned as SHS shows its player (the opening's `speakers` node)."""
        from exp_runtime.creator.model import Character
        if self.art is None:
            return '', NAME_KEY
        if PLAYER not in self.characters:
            base = self.presets[0]
            self.characters[PLAYER] = Character(PLAYER, NAME_KEY, base, 2, [base + i for i in range(5)])
        return PLAYER, NAME_KEY

    # -- references and names
    def person(self, reference):
        """(character id or '' for a named line, the name or name key) for a reference name, slot or token."""
        if reference == 'YOU':
            return self.player()
        m = re.fullmatch(r'\{QUEST_CHAR_([123])\}', reference)
        if m:
            n = int(m.group(1))
            name = self.slot(n)['name']
            # (over the portrait its pick turned it to: slot_art; without the add-on's art, a named line)
            return (f'q{n}', name) if f'q{n}' in self.characters else ('', name)
        m = re.fullmatch(r'\{DATE_CHAR_([12])\}', reference)
        if m:
            return self.person(self.date_ref(int(m.group(1))))
        if reference == DATE_REF:
            return self.date_character()
        if reference == MATCH_REF:
            return self.match_character()
        if reference == '{CONNECTED_CHARACTER}':
            if not self.connected:
                raise TranslateError('{CONNECTED_CHARACTER} in a chain that has none')
            return self.person(self.connected)
        if reference in ('FIRST_CLASSMATE', 'SECOND_CLASSMATE') or GENERIC.fullmatch(reference):
            return self.generic(reference)
        return self.named(reference)

    def named(self, reference):
        """A named character: their config look composited (H4b); one the config doesn't dress, a named line."""
        look = ALIASES.get(reference, reference)
        entry = self.cast.get(reference) or self.cast.get(look) or {}
        name = latin(entry.get('name') or look.replace('_', ' ').title())
        gender = (entry.get('gender') or '').upper() or generic_gender(reference).upper()
        return self.portrait_character(look.lower(), name, next((k for k in (reference, look) if k in self.cast), None),
                                       THEME_MALE if gender == 'MALE' else THEME_FEMALE)

    def generic(self, reference):
        """A clique's member or a first classmate: their name key over the add-on's look for them (seeded by the
        reference, in their type's starter outfit: H4c); a date's companion over one of the dates' pool."""
        import hss_art
        key = self.generic_key(reference)
        if hss_art.DATE.fullmatch(reference):
            bank_key = self.table.date_key(reference, generic_gender(reference)) if self.table is not None else None
        else:
            self.generic_refs.add(reference)
            bank_key = reference
        return self.portrait_character('g_' + key[1:].lower(), key, bank_key,
                                       THEME_MALE if generic_gender(reference) == 'male' else THEME_FEMALE)

    def generic_key(self, reference):
        """A clique's member or a first classmate: a name key the episode sets only while it's empty, so the same
        classmate keeps one name across the game."""
        import hss_art
        key = '$HSS_' + reference.strip('_')
        if key not in self.generics:
            gender = generic_gender(reference)
            name = classmate_name(reference, gender, self.game_names)
            if hss_art.DATE.fullmatch(reference) and self.table is not None:
                name = self.look_name(self.table.date_key(reference, gender))    # (a date's companion: their look's)
            elif reference in self.look_names:
                name = self.look_name(reference)                                # (one name a look)
            self.generics[key] = (name, gender)
        return key

    def look_name(self, key):
        """The one name a look (`look_names`) goes by."""
        return self.look_names[key]

    def generic_gender_code(self, reference):
        return GENDERS['FEMALE' if generic_gender(reference) == 'female' else 'MALE']

    def date_ref(self, n):
        if n not in self.date_refs:
            raise TranslateError(f'{{DATE_CHAR_{n}}} with no date in the quest')
        return self.date_refs[n]

    def slot(self, n):
        if n not in self.slots:
            raise TranslateError(f'quest character {n} with no pick')
        return self.slots[n]

    def tokens(self):
        tokens = {f'QUEST_CHAR_{n}_NAME': slot['name'] for n, slot in self.slots.items()}
        tokens.update({f'QUEST_CHAR_{n}': slot['name'] for n, slot in self.slots.items()})   # (a bare one: the name too)
        for n in (1, 2):
            if n in self.date_refs:
                tokens[f'DATE_CHAR_{n}_NAME'] = self.person(self.date_refs[n])[1]
        if self.connected:
            tokens['CONNECTED_CHARACTER_NAME'] = self.person(self.connected)[1]
        for reference in ('FIRST_CLASSMATE', 'SECOND_CLASSMATE'):
            tokens[f'{reference}_NAME'] = self.generic_key(reference)
        return tokens

    def text(self, arg):
        if arg[0] == 'str':
            return story_text(arg[1], self.tokens())
        if arg[0] == 'binop' and arg[1] == '..':
            raise TranslateError('text joined at run time')
        raise TranslateError(f'text {arg[0]}')

    def speaker(self, arg):
        if arg[0] == 'field' and (lua_subset.dotted(arg) or '').startswith('hss.'):
            reference = CONSTANTS.get(arg[2])
            if reference is None:
                raise TranslateError(f'speaker constant {arg[2]}')
        elif arg[0] == 'str':
            reference = arg[1]
        elif arg[0] == 'name' and arg[1] in self.string_locals:
            reference = self.string_locals[arg[1]]
        else:
            raise TranslateError(f'speaker {arg[0]}')
        return self.person(reference)

    # -- quest properties
    def property_variable(self, quest, key):
        if (quest, key) not in self.properties:
            index = self.chain_quests.get(quest, 0)
            self.properties[(quest, key)] = variable(f'p{index}_{key}')
        return self.properties[(quest, key)]

    def game_property(self, quest, key):
        quest = PROPERTY_QUESTS.get(quest, quest)
        if quest in self.chain_quests:
            return self.property_variable(quest, key)
        flag = self.keys.flag(quest, key)
        if flag is None:
            return '0'                  # (a property no chain sets: never set, as the game reads it)
        return prop(flag)

    # -- expressions
    def expression(self, expr):
        """A Lua expression -> creator expression syntax: numbers and the scenes' locals, quest properties, and what the
        game's queries mean here (the store, the picks, constants)."""
        kind = expr[0]
        if kind == 'num':
            if expr[1] != int(expr[1]):
                raise TranslateError(f'not an integer: {expr[1]}')
            return str(int(expr[1]))
        if kind == 'bool':
            return '1' if expr[1] else '0'
        if kind == 'nil':
            return '0'
        if kind == 'str':
            return str(self.keys.code(expr[1]))     # (a reference name, as a person's code)
        if kind == 'name':
            return variable(expr[1])
        if kind == 'field':
            dotted = lua_subset.dotted(expr) or ''
            if dotted.startswith('hss.Gender.'):
                return str(GENDERS.get(dotted.rsplit('.', 1)[1], 0))
            if dotted.startswith('hss.CharacterType.'):
                return str(self.type_code(dotted.rsplit('.', 1)[1]))
            raise TranslateError(f'field {dotted}')
        if kind == 'unop' and expr[1] in ('not', '-'):
            return f'{"not " if expr[1] == "not" else "-"}({self.expression(expr[2])})'
        if kind == 'binop':
            op = {'~=': '!='}.get(expr[1], expr[1])
            if op not in ('or', 'and', '<', '>', '<=', '>=', '!=', '==', '+', '-', '*', '%'):
                raise TranslateError(f'operator {expr[1]}')
            return f'({self.expression(expr[2])} {op} {self.expression(expr[3])})'
        if kind == 'callx':
            return self.query(lua_subset.dotted(expr[1]), expr[2])
        raise TranslateError(f'expression {kind}')

    def type_code(self, name):
        if name not in self.types:
            # (a type a requirement names that hss.lua's list lacks, STREET_ARTIST: the next number, for this episode's
            # comparisons; only the player's type is kept in the store, and it is one of PLAYER_TYPES)
            self.types.append(name)
        return self.types.index(name)

    def query(self, name, args):
        def text_arg(i=0):
            return string(args[i]) if len(args) > i else ''
        if name == 'hss.getQuestProperty':
            return self.property_variable(self.quest_id, text_arg())
        if name == 'hss.hasQuestProperty':
            return f'({self.property_variable(self.quest_id, text_arg())} != 0)'
        if name == 'hss.getGameProperty':
            return self.game_property(text_arg(0), text_arg(1))
        if name == 'hss.hasGameProperty':
            return f'({self.game_property(text_arg(0), text_arg(1))} != 0)'
        if name == 'hss.getArgument' and text_arg() == 'QUEST_ID':
            return '1'
        if name == 'hss.getBranchingQuestSlot':
            return 'slot'
        if name == 'hss.tutorialIsQuestFinished':
            quest = text_arg()
            if quest in self.chain_quests:
                return '1' if self.chain_quests[quest] < self.quest_index else '0'
            key = self.keys.finished.get(quest)
            return prop(key) if key is not None else '0'
        if name == 'hss.isCharacterAdmitted':
            return self.admitted(text_arg())
        if name == 'hss.isQuestAvailable':
            return '1'                  # (the story's path: everyone it names is at the school)
        if name == 'hss.isPlatformIOS':
            return '0'                  # (the Android game's text)
        if name == 'hss.isPlatformGoogle':
            return '1'                  # (its Google Play build's)
        if name == 'hss.getCharacterGender':
            return self.gender_of(text_arg())
        if name == 'hss.getCharacterType':
            return self.type_of(text_arg())
        if name == 'hss.getCharacterReferenceNameByProperty':
            return self.slot(self.slot_number(text_arg()))['code']
        if name == 'hss.getCharacterTypeByProperty':
            return self.slot(self.slot_number(text_arg()))['type']
        if name == 'hss.getDatingPartnerReferenceName':
            return self.partner_of(text_arg())
        if name in self.functions:
            return self.function_value(name, args)
        if name == 'hss.getDatingPartnerReferenceNameByProperty':
            slot = self.slot(self.slot_number(text_arg()))
            code, other = slot['code'], slot['other']
            # (the player's partner when the pick is the player; else the player, if the player dates the pick; else
            # their cast couple's other half (`qo{n}`, set with the pick: fill_slot), with the switch on, when the player
            # dates neither)
            return (f'((({code}) == {CODE_YOU}) * {prop(KEY_PARTNER)} + (({code}) != {CODE_YOU}) * '
                    f'(({prop(KEY_PARTNER)} == ({code})) * {CODE_YOU} + ({prop(KEY_PARTNER)} != ({code})) * '
                    f'({COUPLES_VAR} * ({prop(KEY_PARTNER)} != {other}) * {other})))')
        raise TranslateError(f'expression call {name}')

    def function_value(self, name, args):
        """A script's helper called for its value, of the form `if COND then return A end return B` (tutorial_start's
        is_missing_type): COND ? A : B as arithmetic, its parameters standing for the call's arguments."""
        parameters, body = self.functions[name]
        statements = [s for s in body if s[0] != 'function']
        if not (len(statements) == 2 and statements[0][0] == 'if' and len(statements[0][1]) == 1
                and statements[0][2] is None and statements[0][1][0][1] and statements[0][1][0][1][-1][0] == 'return'
                and len(statements[0][1][0][1]) == 1 and statements[1][0] == 'return'):
            raise TranslateError(f'{name} called for a value')
        bound = dict(zip(parameters, args))

        def substitute(node):
            if isinstance(node, tuple):
                if node[:1] == ('name',) and node[1] in bound:
                    return bound[node[1]]
                return tuple(substitute(child) for child in node)
            if isinstance(node, list):
                return [substitute(child) for child in node]
            return node
        cond = self.expression(substitute(statements[0][1][0][0]))
        when, otherwise = (self.expression(substitute(s[1][0])) for s in (statements[0][1][0][1][0], statements[1]))
        return f'((({cond}) * ({when})) + ((not ({cond})) * ({otherwise})))'

    @staticmethod
    def slot_number(prop_name):
        m = re.fullmatch(r'QUEST_CHAR_([123])', prop_name)
        if not m:
            raise TranslateError(f'property {prop_name}')
        return int(m.group(1))

    def admitted(self, reference):
        """hss.isCharacterAdmitted: an All-Star is at your school once their guest story's recruit part is played (its
        finished flag; owner, 2026-12-08: HSS's own cameo checks, as at The All-Star Party); anyone else the story names
        is (the story's path)."""
        quest = all_stars(self.game).get(ALIASES.get(reference, reference))
        key = self.keys.finished.get(quest) if quest else None
        return f'({prop(key)} != 0)' if key is not None else '1'

    def gender_of(self, reference):
        if reference == 'YOU':
            return prop(KEY_GENDER)
        if reference == '{CONNECTED_CHARACTER}' and self.connected:
            reference = self.connected
        if GENERIC.fullmatch(reference) or reference in ('FIRST_CLASSMATE', 'SECOND_CLASSMATE'):
            return str(self.generic_gender_code(reference))
        entry = self.cast.get(reference) or self.cast.get(ALIASES.get(reference, reference))
        if entry is None:
            raise TranslateError(f'gender of {reference}')
        return str(GENDERS.get(entry.get('gender'), 0))

    def type_of(self, reference):
        you = prop(KEY_TYPE)
        jock, nerd, prep = (self.type_code(t) for t in PLAYER_TYPES)
        if reference == 'YOU':
            return you
        # The first classmates are the starting types the player isn't (tutorial_start's is_missing_type).
        if reference == 'FIRST_CLASSMATE':
            return f'(({you} == {jock}) * {nerd} + ({you} != {jock}) * {jock})'
        if reference == 'SECOND_CLASSMATE':
            return f'(({you} == {prep}) * {nerd} + ({you} != {prep}) * {prep})'
        entry = self.cast.get(reference) or self.cast.get(ALIASES.get(reference, reference))
        if entry is None:
            raise TranslateError(f'type of {reference}')
        return str(self.type_code(entry.get('type') or 'UNASSIGNED'))

    def partner_of(self, reference):
        """Who a reference dates, as a code (decision D17): the player's partner is in the store; anyone else dates the
        player when the player dates them, else, with the Cast Couples switch on (COUPLES_VAR, asked at each quest),
        their cast couple's other half when the player dates neither of them, else nobody."""
        if reference == 'YOU':
            return prop(KEY_PARTNER)
        if reference == '{CONNECTED_CHARACTER}' and self.connected:
            reference = self.connected
        code, partner = self.keys.code(reference), prop(KEY_PARTNER)
        if not any(ALIASES.get(reference, reference) in pair for pair in COUPLES):
            return f'(({partner} == {code}) * {CODE_YOU})'
        return f'((({partner} == {code}) * {CODE_YOU}) + ({partner} != {code}) * {self.couple_of(str(code))})'

    def other_half(self, code):
        """The code of a cast couple's other half for a known code (an int), else 0 (CODE_NONE)."""
        for a, b in COUPLES:
            if all(ALIASES.get(r, r) in self.keys.codes for r in (a, b)):
                ca, cb = self.keys.code(a), self.keys.code(b)
                if code in (ca, cb):
                    return cb if code == ca else ca
        return CODE_NONE

    def couple_of(self, code):
        """The code of `code`'s (an expression's) cast couple when the switch is on and the player dates neither, else 0
        (CODE_NONE): a sum over COUPLES, each term 0 unless `code` is one of its two."""
        known = int(code) if re.fullmatch(r'-?\d+', code.strip()) else None
        terms = []
        for a, b in COUPLES:
            if not all(ALIASES.get(r, r) in self.keys.codes for r in (a, b)):
                continue                # (a game whose store doesn't know them: a made-up test chain)
            ca, cb = self.keys.code(a), self.keys.code(b)
            for mine, other in ((ca, cb), (cb, ca)):
                if known is None:
                    terms.append(f'(({code}) == {mine}) * ({prop(KEY_PARTNER)} != {other}) * {other}')
                elif known == mine:
                    # (a named character: only their own couple's term, so the expression stays within the Creator's
                    # 256-node limit; prim_0014_heist's twelve terms didn't)
                    terms.append(f'({prop(KEY_PARTNER)} != {other}) * {other}')
        return f'({COUPLES_VAR} * ({" + ".join(terms)}))' if terms else str(CODE_NONE)


# -- picks (decision D6) ---------------------------------------------------------------------------------------------------
def tested_names(functions, scenes, slot):
    """The reference names `scenes` compare quest character `slot` with (getCharacterReferenceNameByProperty), in order."""
    found = []
    target = f'QUEST_CHAR_{slot}'

    def walk(node):
        if isinstance(node, tuple):
            if node and node[0] == 'binop' and node[1] in ('==', '~='):
                for call, other in ((node[2], node[3]), (node[3], node[2])):
                    if call[0] == 'callx' and lua_subset.dotted(call[1]) == 'hss.getCharacterReferenceNameByProperty' \
                            and call[2] and call[2][0] == ('str', target) and other[0] == 'str' \
                            and other[1] not in found:
                        found.append(other[1])
            for child in node:
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
    for scene in scenes:
        if scene in functions:
            walk(functions[scene][1])
    return found


def sent_specs(quest):
    """A quest's sent-character requirements, each {kind: named / dating / typed / generic, ...}, by slot. A branching
    quest's requirements are alternatives (one is chosen); a plain quest's fill the slots in order, min_count each."""
    specs = []
    for requirement in requirements(quest):
        if requirement.get('type') != 'COMPLETION_REQUIREMENT_SENT_CHARACTER':
            continue
        sent = requirement.get('sent_character_requirement') or {}
        kind = sent.get('requirement_type', '')
        if sent.get('dating_reference_name'):
            spec = dict(kind='dating', reference=sent['dating_reference_name'])
        elif 'NAMED' in kind and sent.get('character_reference_name'):
            spec = dict(kind='named', reference=sent['character_reference_name'])
        elif sent.get('type'):
            spec = dict(kind='typed', type=sent['type'])
        else:
            spec = dict(kind='generic')
        spec['gender'] = sent.get('gender')
        spec['except'] = list(Game._list(sent.get('except_character_reference_names')) or
                              (sent.get('except_character_reference_names') or []))
        specs.append((spec, max(1, int(sent.get('min_count') or 1))))
    return specs


def date_refs(quest, episode):
    """The two people of a quest's date (COMPLETION_REQUIREMENT_ACTION_COMPLETE_DATE / BREAKUP): named, or classmates."""
    for requirement in requirements(quest):
        for field_name in ('complete_date_requirement', 'breakup_requirement'):
            pair = requirement.get(field_name)
            if isinstance(pair, dict):
                refs = {}
                for n, side in ((1, pair.get('requirement_one') or {}), (2, pair.get('requirement_two') or {})):
                    reference = side.get('character_reference_name')
                    refs[n] = reference or f'_DATE{n}_{quest.get("id", "")}_'.upper()
                return refs
    chain = episode.chain
    if chain.get('dating_reference_name'):
        return {1: 'YOU', 2: chain['dating_reference_name']}
    return {}


def place_picks(builder: Builder, episode: Episode, quest):
    """The quest's picks set at its start: each slot's code, type and name key (`$HSS_Qn`), from its requirement; a
    branching quest asks which of its alternatives goes (getBranchingQuestSlot), and a slot the scenes test by name is a
    choice among those names (D6)."""
    quest_id = quest.get('id', '')
    specs = sent_specs(quest)
    scenes = [scene_name(at, quest_id, kind) for at, kind in quest_scenes(quest)]
    episode.slots, episode.slot_you = {}, {}
    episode.quest_looks, episode.quest_picks = set(), {}
    if not specs:
        return
    if quest.get('branching') and len(specs) > 1:
        labels = [spec_label(episode, quest_id, 1, spec) for spec, _ in specs]
        exits = builder.choice(WHO_GOES, labels)
        ends = []
        for i, pending in enumerate(exits):
            builder.pending = pending
            builder.add('set', variable='slot', params={'expression': str(i)})
            fill_slot(builder, episode, quest_id, 1, specs[i][0], scenes)
            ends += builder.pending
        builder.pending = ends
        episode.slots[1] = slot_record(1)
        return
    slot = 1
    for spec, count in specs:
        for _ in range(count):
            if slot > 3:
                break
            fill_slot(builder, episode, quest_id, slot, spec, scenes)
            episode.slots[slot] = slot_record(slot)
            if spec['kind'] == 'named' and spec['reference'] == 'YOU':
                episode.slot_you[slot] = 'always'
            slot += 1


def slot_record(n):
    return dict(code=f'qc{n}', type=f'qt{n}', name=f'$HSS_Q{n}', other=f'qo{n}')


def spec_label(episode, quest_id, n, spec):
    if spec['kind'] == 'named':
        return episode.person(spec['reference'])[1]
    if spec['kind'] in ('typed', 'generic'):
        return classmate_label(episode, quest_id, n, spec)
    return SOMEONE_ELSE


def classmate_label(episode, quest_id, n, spec):
    """The option that sends the quest's classmate: their name and what they are ("Kendra (a Gamer)"; owner, 2026-12-01,
    for "Someone else")."""
    return pick_label(quest_classmate(episode, quest_id, n, spec), spec)    # (too long for the line: the name alone)


def first_unused(options, start, used):
    """The first of `options` from `start` on (round) not in `used`, or None."""
    for i in range(len(options)):
        option = options[(start + i) % len(options)]
        if option not in used:
            return option
    return None


def staged_pick(episode, quest_id, n):
    """The staging's "picks" entry for a quest's slot n ({} if none)."""
    return ((episode.staging.get('picks') or {}).get(quest_id) or {}).get(str(n)) or {}


def quest_classmate(episode, quest_id, n, spec, variant=0):
    """The classmate slot `n` of a quest sends for `spec` (generic or typed): {key, name, bank, type_code}, chosen once a
    quest. A classmate of a type takes one of that clique's looks in the pick's gender, by the pick; any other, or a clique
    with none left, one of the dates' pool, by gender: each a look the quest's other picks haven't taken, under the look's
    own name (owner, 2026-12-01). `variant`: another classmate for the same slot (a staged choice's second)."""
    memo = (n, spec['kind'], spec.get('type'), spec.get('gender'), variant)
    if memo in episode.quest_picks:
        return episode.quest_picks[memo]
    # (the staging's gender for this slot, where the story needs one: Homecoming's football players; owner, 2026-12-03)
    staged = staged_pick(episode, quest_id, n)
    # (or the classmate an earlier quest's slot sent, where the story goes on with them: "as"; 2026-12-05, The Transfer
    # Student's actor and emo, who apologize to Derek in Part 4 for Part 3)
    same = staged.get('as')
    if same:
        earlier, _, slot = same.rpartition('/')
        staged = dict(staged_pick(episode, earlier, int(slot)), **{k: v for k, v in staged.items() if k != 'as'})
    seed = (same or f'{quest_id}/{n}') + (f'/{variant}' if variant else '')
    gender = staged.get('gender') or (spec.get('gender') or '').lower() or generic_gender(seed)
    type_code = episode.type_code(spec['type']) if spec['kind'] == 'typed' else 0
    if spec['kind'] == 'typed':
        episode.typed_picks.append((quest_id, spec['type'], gender))
    if episode.table is None:
        pick = dict(key=None, name=classmate_name(seed, gender, episode.game_names), bank=None, type_code=type_code,
                    gender=gender)
    else:
        table = episode.table
        options = table.pick_options(spec['type'], gender) if spec['kind'] == 'typed' else []
        pool = table.date_options(gender)
        start = zlib.crc32(f'pick/{seed}'.encode())
        # (nor a name the quest's picks have: a few guys' looks share one, look_names)
        names = {episode.look_name(k) for k in episode.quest_looks}
        taken = episode.quest_looks | {k for k in options + pool if episode.look_name(k) in names}
        key = first_unused(options, start, taken) or \
            first_unused(pool, pool.index(table.date_key(seed, gender)), taken) or \
            (options[start % len(options)] if options else table.date_key(seed, gender))
        episode.quest_looks.add(key)
        pick = dict(key=key, name=episode.look_name(key), bank=table.bank(key), type_code=type_code, gender=gender)
    episode.quest_picks[memo] = pick
    return pick


def chain_speakers(game, chain, quest_id, slot):
    """Who speaks in a chain's scenes, in play order: (before the quest `quest_id`, in those of its own scenes where its
    pick `slot` appears too)."""
    before, own = [], []
    for quest in game.quests(chain):
        here = quest.get('id') == quest_id
        for at, kind in quest_scenes(quest):
            name = scene_name(at, quest.get('id', ''), kind)
            if not at or not at.get('script_name') or not name:
                continue
            try:
                source = game.script(at['script_name'])
            except TranslateError:
                continue
            start = re.search(rf'^function\s+{re.escape(name)}\s*\(', source, re.M)
            if start:
                stop = re.search(r'^function\s', source[start.end():], re.M)
                body = source[start.start():start.end() + stop.start() if stop else len(source)]
                if not here:
                    before += speakers(body)
                elif re.search(rf'\bhss\.Q{slot}\b|QUEST_CHAR_{slot}\b', body):
                    own += speakers(body)
        if here:
            break
    return before, own


def school_members(game):
    """{reference: (chapter, quest index)}: when each named character joins your school, in that order (the main chapters'
    NAMED_CHARACTER rewards; Autumn founds it with you)."""
    found = getattr(game, '_school_members', None)
    if found is not None:
        return found
    found = {'AUTUMN': (0, 0)}
    for chain in game.chains():
        chapter = chapter_number(chain.get('id'))
        if chapter is None:
            continue
        for i, quest in enumerate(game.quests(chain)):
            for reward in Game._list(quest.get('reward_list')) or quest.get('reward_list') or []:
                if isinstance(reward, dict) and reward.get('reward_type') == 'NAMED_CHARACTER':
                    reference = reward.get('character_reference_name')
                    if reference and (chapter, i) < found.get(reference, (10 ** 6, 0)):
                        found[reference] = (chapter, i)
    game._school_members = found = dict(sorted(found.items(), key=lambda item: item[1]))
    return found


def all_stars(game):
    """{reference: the quest that has them join your school}: the All-Stars, each by the recruit part of their guest story
    (an `upsell_..recruit` chain's quest that needs them: COMPLETION_REQUIREMENT_HAS_CHARACTER), in config order."""
    found = getattr(game, '_all_stars', None)
    if found is not None:
        return found
    found = {}
    for chain in game.chains():
        if not re.fullmatch(r'upsell_\d{4}_\w+recruit', chain.get('id', '')):
            continue
        for quest in game.quests(chain):
            for requirement in requirements(quest):
                if requirement.get('type') == 'COMPLETION_REQUIREMENT_HAS_CHARACTER':
                    reference = (requirement.get('character_requirement') or {}).get('character_reference_name')
                    if reference:
                        found.setdefault(ALIASES.get(reference, reference), quest.get('id'))
    game._all_stars = found
    return found


def episode_speakers(episode):
    """Everyone who speaks anywhere in the episode's scenes (once a chain)."""
    found = getattr(episode, '_speakers', None)
    if found is None:
        found = set()
        for quest in episode.quests:
            for at, kind in quest_scenes(quest):
                if at and at.get('script_name'):
                    try:
                        found.update(speakers(episode.game.script(at['script_name'])))
                    except TranslateError:
                        continue
        episode._speakers = found
    return found


# The slots no All-Star takes (owner, 2026-12-08: an All-Star isn't put into a romance that isn't theirs, nor a line that
# can't be them), read from the swap slots' lines: (quest, slot) -> None (none of them) or those who don't.
STAR_FREE_SLOTS = {
    ('prim_0009_play_7', 1): None, ('prim_0009_play_7', 2): None,                  # (Romeo and Juliet's stage kiss)
    ('prim_0021_art_festival_5', 2): None, ('prim_0021_art_festival_5', 3): None,  # (a couple's kiss)
    ('prim_0024_pandora_revealed_7', 3): None,                                     # (dances with their date)
    ('prim_0025_greek_holiday_7', 3): None, ('prim_0025_greek_holiday_8', 2): None,
    ('prim_0025_greek_holiday_12', 3): None,                                       # (the kisses of Greek Holiday)
    ('special_0008_mhfinale_5', 2): None, ('special_0008_mhfinale_5', 3): None,    # ("the love of my life")
    ('sec_filmmaker_4', 3): None,                                                  # (their significant other)
    ('sec_prom_2', 2): None, ('sec_prom_3', 1): None, ('sec_prom_3', 2): None,     # (a crush, asked out)
    ('sec_wes_5', 3): None,                                                        # (would make out with a band guy)
    ('tert_blog_1_6', 1): None, ('tert_blog_1_6', 2): None,                        # (the blog's couple)
    ('tert_ezra_1_5', 3): None,                                                    # (life and love with Ezra)
    ('sec_actor_6', 2): {'SEBASTIAN'},                                             # ("I get to be in a movie?")
}


def star_order(game, seed):
    """The All-Stars in the order an any-student slot tries them (owner, 2026-12-08: so the same few don't fill them all):
    those whose clique the game sends for least first, then the rest, each group shuffled by `seed` (the chain: any
    few who have joined lead as often as each other)."""
    sends = getattr(game, '_clique_sends', None)
    if sends is None:
        sends = Counter(spec['type'] for chain in game.chains() for quest in game.quests(chain)
                        for spec, _ in sent_specs(quest) if spec['kind'] == 'typed')
        game._clique_sends = sends
    stars = list(all_stars(game))
    cast = game.cast()
    count = {r: sends.get((cast.get(r) or {}).get('type'), 0) for r in stars}
    middle = sorted(count.values())[len(stars) // 2]
    shuffle = random.Random(zlib.crc32(seed.encode())).shuffle
    rare, rest = [r for r in stars if count[r] < middle], [r for r in stars if count[r] >= middle]
    shuffle(rare)
    shuffle(rest)
    return rare + rest


def swap_stars(episode, quest_id, n, spec):
    """The All-Stars who may go for a typed slot in place of its classmate, in config order (owner, 2026-12-08; as HSS sent
    any student of the clique at your school), or for an any-student slot in `star_order` (at most one an episode:
    fill_slot): of the slot's clique; of its gender where the quest or the staging asks
    one (owner: a scene that expects a guy or a girl keeps one), else either; none the quest excepts or who speaks in the
    episode (their own stories, cameos); and only where the staging doesn't place this classmate (a staged pick other
    than its gender, or one a later quest goes on with: "as"). Whether each has joined is the store's (`admitted`), as
    the story runs. HSS's scripts never test a pick's gender, and the lines that give one ("his car", Ch. 30) are in quests
    that ask it."""
    staged = staged_pick(episode, quest_id, n)
    if spec['kind'] not in ('typed', 'generic') or set(staged) - {'gender'}:
        return []
    picks = (episode.staging.get('picks') or {}).values()
    if any(entry.get('as') == f'{quest_id}/{n}' for slots in picks for entry in (slots or {}).values()):
        return []
    if (quest_id, n) in STAR_FREE_SLOTS and STAR_FREE_SLOTS[quest_id, n] is None:
        return []
    gender = staged.get('gender') or (spec.get('gender') or '').lower()
    out = []
    typed = spec['kind'] == 'typed'
    for reference in all_stars(episode.game) if typed else star_order(episode.game, episode.chain.get('id', '')):
        entry = episode.cast.get(reference) or {}
        if (typed and entry.get('type') != spec['type']) or reference in spec['except'] or \
                reference in episode_speakers(episode) or reference in STAR_FREE_SLOTS.get((quest_id, n), ()):
            continue
        if gender and (entry.get('gender') or '').lower() != gender:
            continue
        if episode.keys.finished.get(all_stars(episode.game)[reference]) is None:
            continue
        out.append(reference)
    return out


def pick_choices(episode, quest_id, n, spec, candidates=()):
    """A staged choice's answers for slot n: (the named cast: the names the scenes test, then the "people" staged, else
    those who have joined your school before this quest (a side story: those of them who have spoken in it), in that
    order; of the slot's gender and type, none the quest excepts and none who speaks in a scene of it
    the pick is in),
    [two classmates' picks: a guy and a girl unless a gender is set])."""
    staged = staged_pick(episode, quest_id, n)
    gender = staged.get('gender') or (spec.get('gender') or '').lower() or None
    before, own = chain_speakers(episode.game, episode.chain, quest_id, n)
    people = staged.get('people')
    if people is None:
        # (those at your school by then: HSS sent only its own students; a side story's, those in it so far)
        members = school_members(episode.game)
        chapter = chapter_number(episode.chain.get('id'))
        if chapter is not None:
            ids = [q.get('id') for q in episode.game.quests(episode.chain)]
            place = (chapter, ids.index(quest_id) if quest_id in ids else 10 ** 6)     # (a joined chain's: after them)
            people = [r for r in members if members[r] < place]
        else:
            people = [r for r in members if r in before]
    chosen = [c for c in dict.fromkeys(candidates) if c not in spec['except']]     # (as the unstaged choice offers them)
    for reference in people:
        entry = episode.cast.get(reference)
        # (a partner pick, "speakers": also those who talk in the pick's quest, as HSS let you send them: owner, 2026-12-05)
        if reference in chosen or reference == 'YOU' or reference in spec['except'] or entry is None \
                or (reference in own and not staged.get('speakers')):
            continue
        if gender and (entry.get('gender') or '').lower() not in ('', gender):
            continue
        if spec['kind'] == 'typed' and entry.get('type') != spec['type']:
            continue
        chosen.append(reference)
    first = generic_gender(f'{quest_id}/{n}')
    genders = [gender, gender] if gender else [first, 'female' if first == 'male' else 'male']
    picks = [quest_classmate(episode, quest_id, n, dict(spec, gender=g), variant) for variant, g in enumerate(genders)]
    return chosen, picks


def paged_choice(builder, title, labels, per_page=6):
    """A choice of `labels`, six to a page with "More..." (round to the first): their exits, one list each."""
    pages = [list(range(len(labels)))[i:i + per_page] for i in range(0, len(labels), per_page)]
    out = [[] for _ in labels]
    starts, more = [], []
    for page in pages:
        if more:
            builder.pending = more
        exits = builder.choice(title, [labels[i] for i in page] + ([MORE] if len(pages) > 1 else []))
        starts.append(exits[0][0][0])
        for i, pending in zip(page, exits):
            out[i] += pending
        more = exits[len(page)] if len(pages) > 1 else []
    if more:
        builder.pending = more
        builder.link(starts[0])
    builder.pending = []
    return out


def pick_label(pick, spec):
    """A classmate's answer: their name and what they are ("Kendra (a Gamer)")."""
    if spec['kind'] == 'typed':
        what = TYPE_WORDS.get(spec['type']) or spec['type'].replace('_', ' ').title()
        what = f'{"an" if what[0] in "AEIOU" else "a"} {what}'
    else:
        what = 'a classmate'
    label = f"{pick['name']} ({what})"
    return latin(label if len(label) <= LABEL_FIT else pick['name'])


def fill_slot(builder, episode, quest_id, n, spec, scenes):
    """Sets qc{n} (who: a code), qt{n} (their type) and $HSS_Q{n} (their name) for one slot."""
    keys = episode.keys

    def set_pick(code, type_code, name, bank=None, theme=None):
        builder.add('set', variable=f'qc{n}', params={'expression': str(code)})
        if episode.asks_couples:
            # (their cast couple's other half, for who they date: getDatingPartnerReferenceNameByProperty)
            builder.add('set', variable=f'qo{n}', params={'expression': str(episode.other_half(code))})
        builder.add('set', variable=f'qt{n}', params={'expression': str(type_code)})
        builder.text('set_text', f'$HSS_Q{n}', name)
        slot_art(builder, episode, n, bank, theme)

    def gender_theme(gender):
        return str(THEME_MALE if gender == 'male' else THEME_FEMALE)

    def named(reference):
        if reference == 'YOU':
            episode.slot_you.setdefault(n, 'maybe')
            # (the player's type is the store's: rarely asked of a pick)
            set_pick(CODE_YOU, 0, NAME_KEY, 'you', THEME_OF_GENDER.format(gender=prop(KEY_GENDER)))
        else:
            entry = episode.cast.get(reference) or {}
            bank = episode.bank_of(reference)
            gender = (entry.get('gender') or '').lower() or generic_gender(reference)
            if bank is None and episode.table is not None:
                # (one the add-on has no look for: a pooled look, so the pick's portrait never stays the last one's)
                bank = episode.table.bank(episode.table.date_key(reference, gender))
            set_pick(keys.code(reference), episode.type_code(entry.get('type') or 'UNASSIGNED'),
                     episode.person(reference)[1], bank, gender_theme(gender))

    def classmate():
        pick = quest_classmate(episode, quest_id, n, spec)
        set_pick(CODE_CLASSMATE, pick['type_code'], pick['name'], pick['bank'], gender_theme(pick['gender']))

    if spec['kind'] == 'named':
        named(spec['reference'])
        return
    if spec['kind'] == 'dating':
        reference = spec['reference']
        if reference == 'YOU':
            # (whoever the player dates, from the store; nobody: a classmate)
            ends = []
            for partner in keys.partners:
                yes, no = builder.branch(f'({prop(KEY_PARTNER)} == {keys.code(partner)})')
                builder.pending = yes
                named(partner)
                ends += builder.pending
                builder.pending = no
            classmate()
            builder.pending += ends
        else:
            yes, no = builder.branch(f'({prop(KEY_PARTNER)} == {keys.code(reference)})')
            builder.pending = yes
            named('YOU')
            ends = builder.pending
            builder.pending = no
            classmate()
            builder.pending += ends
        return
    candidates = [name for name in tested_names(episode.functions, scenes, n) if name not in spec['except']]
    staged = staged_pick(episode, quest_id, n)
    if staged.get('choose'):
        # (a story question the player answers with a person: Mia's Truth or Dare, "who's the cutest in school?"; the
        # game had the player send anyone it allowed, so the cast already in the story and two classmates; owner,
        # 2026-12-04)
        people, picks = pick_choices(episode, quest_id, n, spec, candidates)
        title = latin(staged.get('ask') or WHO_GOES)
        # (an earlier slot of the quest chosen the same way: whoever it took isn't offered again)
        taken = [(m, c) for m in range(1, n) if staged_pick(episode, quest_id, m).get('choose')
                 for c in episode.slot_people.get((quest_id, m), ()) if c in people]
        ends = []

        def menu(offered):
            exits = paged_choice(builder, title, [episode.person(c)[1] for c in offered] +
                                 [pick_label(pick, spec) for pick in picks])
            for i, pending in enumerate(exits):
                builder.pending = pending
                if i < len(offered):
                    named(offered[i])
                else:
                    pick = picks[i - len(offered)]
                    set_pick(CODE_CLASSMATE, pick['type_code'], pick['name'], pick['bank'], gender_theme(pick['gender']))
                ends.extend(builder.pending)

        for m, c in taken:
            yes, no = builder.branch(f'(qc{m} == {keys.code(c)})')
            builder.pending = yes
            menu([p for p in people if p != c])
            builder.pending = no
        menu(people)
        episode.slot_people[(quest_id, n)] = people
        builder.pending = ends
        return
    if not candidates:
        # (an All-Star of the clique who has joined your school goes in the classmate's place, once an episode each; and
        # one an episode for any student; owner, 2026-12-08)
        ends = []
        generic = spec['kind'] == 'generic'
        for reference in swap_stars(episode, quest_id, n, spec):
            used = f'star{keys.code(reference)}'
            test = f'({episode.admitted(reference)} * ({used} == 0))'
            yes, no = builder.branch(f'({test} * (star_any == 0))' if generic else test)
            builder.pending = yes
            builder.add('set', variable=used, params={'expression': '1'})
            if generic:
                builder.add('set', variable='star_any', params={'expression': '1'})
            named(reference)
            ends += builder.pending
            builder.pending = no
            episode.star_slots.append((quest_id, n, reference, spec['kind']))
        classmate()
        builder.pending += ends
        return
    labels = [episode.person(c)[1] for c in candidates[:7]] + [classmate_label(episode, quest_id, n, spec)]
    exits = builder.choice(WHO_GOES, labels)
    ends = []
    for i, pending in enumerate(exits):
        builder.pending = pending
        if i < len(candidates[:7]):
            named(candidates[i])
        else:
            classmate()
        ends += builder.pending
    builder.pending = ends


# -- the setup (decisions D5, D17) -------------------------------------------------------------------------------------
def setup(builder: Builder, episode: Episode):
    """The first episode played asks the player's gender, type and look (D4: one of the type's five presets), and a
    main chapter past the first date night whom they date (the store's gender still 0); every episode then asks the
    player's name while it's empty."""
    yes, no = builder.branch(f'({prop(KEY_GENDER)} == 0)')
    builder.pending = yes
    ends = []
    for g, pending in enumerate(builder.choice(SETUP_GENDER[0], list(SETUP_GENDER[1]))):
        builder.pending = pending
        builder.store(KEY_GENDER, str(GENDERS['FEMALE'] if g == 0 else GENDERS['MALE']))
        for t, chosen in enumerate(builder.choice(SETUP_TYPE, [name.title() for name in PLAYER_TYPES])):
            builder.pending = chosen
            builder.store(KEY_TYPE, str(episode.type_code(PLAYER_TYPES[t])))
            look_choice(builder, episode, ('female', 'male')[g], PLAYER_TYPES[t])
            ends += builder.pending
    builder.pending = ends
    chapter = chapter_number(episode.chain.get('id'))
    if chapter is not None and chapter > DATE_NIGHT_CHAPTERS[0]:
        # (a player who starts past the first date night: whom they date, among those the story has brought in by now;
        # the others start single and date through the story's date nights: owner, 2026-12-04)
        partner_choice(builder, episode, date_candidates(episode, chapter))
    builder.pending += no
    ask = builder.add('text_branch', params={'variable': NAME_KEY, 'equals': ''})
    builder.pending = [(ask.id, 'next')]
    builder.add('input', params={'prompt': NAME_PROMPT, 'default': '', 'result': NAME_KEY})
    builder.pending.append((ask.id, 'otherwise'))


def look_choice(builder, episode, gender, type_name):
    """The player's look among their gender and type's five presets, kept as its number (0-29, hss_art.preset_index):
    "Choose a look" over the five portraits, or (no art) a choice of five."""
    import hss_art
    row = hss_art.preset_index(gender, type_name, 0)
    if episode.art is None:
        ends = []
        for i, pending in enumerate(builder.choice(SETUP_LOOK, [f'Look {i + 1}' for i in range(hss_art.PRESETS_PER_ROW)])):
            builder.pending = pending
            builder.store(KEY_LOOK, str(row + i))
            ends += builder.pending
        builder.pending = ends
        return
    looks = [episode.look_character(row + i) for i in range(hss_art.PRESETS_PER_ROW)]
    builder.add('picker', text=SETUP_LOOK, params={'characters': looks, 'result': LOOK_RESULT})
    builder.store(KEY_LOOK, f'({row} + {LOOK_RESULT})')


def player_art(builder, episode, character=PLAYER):
    """`character` (the player's, or a pick who is the player) turned to the look they picked (KEY_LOOK)."""
    ends = []
    for n, base in enumerate(episode.presets):
        yes, no = builder.branch(f'({prop(KEY_LOOK)} == {n})')
        builder.pending = yes
        builder.add('character_art', character=character, asset=base)
        ends += builder.pending
        builder.pending = no
    builder.pending += ends


def slot_art(builder, episode, n, bank, theme=None):
    """Pick `n`'s character (`$HSS_Qn` over a portrait) turned to whoever was picked: `bank`, the add-on's bank for them,
    or 'you' for the player's own look; none known (no art, or one the add-on lacks) leaves the art as it was. `theme`:
    their box colour (an expression), set with it."""
    if episode.table is None or bank is None:
        return
    character = episode.slot_character(n)
    if bank == 'you':
        player_art(builder, episode, character)
    else:
        builder.add('character_art', character=character, asset=bank)
    if theme is not None:
        builder.theme(character, theme)


def partner_choice(builder, episode, partners, per_page=6):
    """Who the player dates: Nobody or a love interest, six to a page with More... leading on (the last page back to
    the first)."""
    pages = [partners[i:i + per_page] for i in range(0, len(partners), per_page)] or [[]]
    starts, ends, more = [], [], []
    for p, page in enumerate(pages):
        if more:
            builder.pending = more
        labels = [episode.person(r)[1] for r in page] + [NOBODY] + ([MORE] if len(pages) > 1 else [])
        node_exits = builder.choice(SETUP_PARTNER, labels)
        starts.append(node_exits[0][0][0])
        for i, reference in enumerate(page):
            builder.pending = node_exits[i]
            builder.store(KEY_PARTNER, str(episode.keys.code(reference)))
            ends += builder.pending
        builder.pending = node_exits[len(page)]
        builder.store(KEY_PARTNER, str(CODE_NONE))
        ends += builder.pending
        more = node_exits[len(page) + 1] if len(pages) > 1 else []
    if more:
        builder.pending = more
        builder.link(starts[0])
    builder.pending = ends


# -- date nights (HSS_SIDE_CONTENT_PLAN.md 5a; owner, 2026-12-04) ------------------------------------------------------
# HSS's player dated from the Matchmaker whenever they liked; its story only ever sent classmates on dates. Here the
# main story offers a date night at these chapters: the six whose quests send classmates on dates, the one that first
# brings your partner along (50), three romantic ones later (63, 89, 100), and 52, 58 and 104, which need a partner
# too, only while you're single (the staging's "only_single").
DATE_NIGHT_CHAPTERS = (3, 5, 9, 19, 27, 29, 50, 52, 58, 63, 89, 100, 104)
# How far the player has got with each love interest: their good date nights (0: none; at most MAX_WINS), at store key
# LEVEL_BASE + their place in StoreKeys.partners. HSS's relationship level (config relationship_levels: flirting... over
# the moon, each with its success rate and its own dates) is one less, from the first good date: a level a date night
# (owner), where HSS's couples took five dates a level.
LEVEL_BASE = 500
MAX_WINS = 7
DATE_REF, DATE_NAME, DATE_SLOT = '{DATE_NIGHT}', '$HSS_TONIGHT', 'qd'   # (once $HSS_DATE: a prefix of the companions' $HSS_DATE1_...)
DATE_ASK, DATE_GO, DATE_STAY = 'Ask someone out tonight?', 'Ask someone out', 'Not tonight'
DATE_WHO, DATE_WHERE = 'Who do you ask out?', 'Where do you go?'
DATE_PLACES = 3                         # (the places a date night offers at the couple's level)
DATE_SCRIPT = 'date_basic.lua'
DATE_MUSIC, DATE_FAIL_MUSIC = 'music_romance_romcom', 'music_romance_comedy_mischief'
# A failed date: HSS's salvage (paid in hearts there) where the Date Salvage switch is on (hss_services; owner,
# 2026-12-04: off by default, so a failed date has a real cost); a date night the story needs a partner from offers
# HSS's "try again with another date".
SALVAGE_ASK, SALVAGE_YES, SALVAGE_NO = 'Try to save the date?', 'Save the date', 'Call it a night'
RETRY_ASK, RETRY_YES, RETRY_NO = 'Ask someone else?', 'Ask someone else', 'Go on'
NIGHT_PLACES = {'restaurant', 'ballroom', 'club_stage', 'opera'}     # (a date place shown at night)
SPEAKER_CALL = re.compile(r'hss\.dlgA?\s*\(\s*co\s*,\s*(?:"([A-Z_]+)"|hss\.([A-Z0-9]+))')


def chapter_number(chain_id):
    """A main-story chain's chapter (prim_0009_play: 9; chapter 43's download v0050_prim_0043_quiz2: 43), else None."""
    m = re.match(r'^(?:v\d+_)?prim_(\d{4})', chain_id or '')
    return int(m.group(1)) if m else None


def speakers(source):
    """The references a script's text has speak (hss.dlg/dlgA), in order: quoted names, constants, aliases."""
    constants = {k: v for k, v in CONSTANTS.items() if not v.startswith('{')}
    for quoted, constant in SPEAKER_CALL.findall(source):
        reference = quoted or constants.get(constant)
        reference = ALIASES.get(reference, reference)
        if reference:
            yield reference


def first_chapters(game):
    """{reference: the main chapter they first speak in}, from the main chapters' scripts (scanned once a Game)."""
    found = getattr(game, '_first_chapters', None)
    if found is not None:
        return found
    found = {}
    for chain in game.chains():
        n = chapter_number(chain.get('id'))
        if n is None:
            continue
        scripts = dict.fromkeys(i.get('script_name') for q in game.quests(chain)
                                for i, _ in quest_scenes(q) if i and i.get('script_name'))
        for script in scripts:
            try:
                source = game.script(script)
            except TranslateError:
                continue
            for reference in speakers(source):
                found[reference] = min(found.get(reference, n), n)
    game._first_chapters = found
    return found


def scene_speakers(game, chain, upto):
    """Who speaks in a chain's scenes, in play order, up to and including the scene `upto`."""
    found = []
    for quest in game.quests(chain):
        for at, _ in quest_scenes(quest):
            if not at or not at.get('script_name') or not at.get('scene_name'):
                continue
            try:
                source = game.script(at['script_name'])
            except TranslateError:
                continue
            start = re.search(rf'^function\s+{re.escape(at["scene_name"])}\s*\(', source, re.M)
            if start:
                stop = re.search(r'^function\s', source[start.end():], re.M)
                found += speakers(source[start.start():start.end() + stop.start() if stop else len(source)])
            if at['scene_name'] == upto:
                return found
    return found


# Love interests at Hearst, never your school's: the story's dates offer them once their own Date has come in Story Order
# (owner, 2026-12-08: The Party Girl offered Max and Kara).
HEARST_LOVE_INTERESTS = ('MAX', 'KARA')


def date_candidates(episode, chapter, scene=None):
    """The love interests (StoreKeys.partners) the main story has brought in before `chapter` (and in it, up to and
    including `scene`), in the order it did (owner, 2026-12-04: only characters who have already appeared), and only those
    at your school by then (owner, 2026-12-08): one who joins it (school_members) once they have, before the scene's quest
    (Mia, in The Mystery; Payton, at the start of The Party Girl), Hearst's (HEARST_LOVE_INTERESTS) after their own Date."""
    first, keys = first_chapters(episode.game), episode.keys
    order = {p: (first[p], keys.partners.index(p)) for p in keys.partners if first.get(p, 10 ** 6) < chapter}
    if scene is not None:
        for reference in scene_speakers(episode.game, episode.chain, scene):
            if reference in keys.partners and reference not in order:
                order[reference] = (chapter, len(order))
    members, here = school_members(episode.game), (chapter, scene_quest(episode, scene))

    def at_school(reference):
        if reference in members:
            return members[reference] < here
        if reference in HEARST_LOVE_INTERESTS:
            after = own_date_chapters(episode.game).get(reference)
            return after is not None and after < chapter
        return True
    return sorted((p for p in order if at_school(p)), key=order.get)


def scene_quest(episode, scene):
    """The index of the chain's quest a scene is in (-1 for none: the setup, before the chapter's first)."""
    if scene is None:
        return -1
    for i, quest in enumerate(episode.game.quests(episode.chain)):
        if any(scene_name(at, quest.get('id', ''), kind) == scene for at, kind in quest_scenes(quest)):
            return i
    return -1


def own_date_chapters(game):
    """{Hearst's love interest: the main chapter their own Date follows in Story Order} (hss_lists; found once a Game)."""
    found = getattr(game, '_own_date_chapters', None)
    if found is not None:
        return found
    import hss_lists
    episodes = select(game)
    story = hss_lists.episode_groups(game, episodes)['episodes']
    found, last = {}, None
    for e in sorted(episodes, key=lambda e: story[str(e['episode'])][2]):
        if hss_lists.list_of(e['chain']) == hss_lists.MAIN:
            last = chapter_number(e['chain'])
        reference = game.chain(e['chain']).get('dating_reference_name')
        if reference in HEARST_LOVE_INTERESTS and reference not in found and last is not None:
            found[reference] = last
    game._own_date_chapters = found
    return found


def level_key(keys, reference):
    return LEVEL_BASE + keys.partners.index(reference)


def relationship_levels(game):
    """HSS's relationship levels, [(name, success %)]: [('flirting', 90), ('crushing', 85)... ('over the moon', 60)]."""
    out = []
    for level in game.config.get('relationship_levels') or []:
        m = re.search(r'are now (.+?)!', level.get('dialog_text') or '')
        rate = int(round(100 * float(level.get('success_rate', 0.9))))
        out.append((m.group(1) if m else f'level {len(out) + 1}', rate))
    return out


def generic_dates(game):
    """HSS's generic dates by level, {level: [(title, success, failure, salvage scene)]} in the config's order, one each
    success scene, titled as a place ("Beach", "Mini Golf")."""
    out, seen = defaultdict(list), set()
    for date in (game.config.get('date_list') or {}).get('dates') or []:
        scenes = tuple((date.get(k) or {}).get('scene_name')
                       for k in ('end_success_script', 'end_failure_script', 'end_salvage_script'))
        if not all(scenes) or scenes[0] in seen:
            continue
        seen.add(scenes[0])
        title = re.sub(r'\s+2$', '', re.sub(r'\s*\bDate\b', '', date.get('title') or '').strip()) or 'A Date'
        out[int(date.get('min_relationship_level', 0))].append((latin(title), *scenes))
    return out


def night_places(dates, night):
    """The DATE_PLACES dates a level offers on date night `night` (each night its own, round the level's list), no two
    of one title."""
    chosen, titles = [], set()
    for i in range(len(dates)):
        date = dates[(night * DATE_PLACES + i) % len(dates)]
        if date[0] not in titles:
            chosen.append(date)
            titles.add(date[0])
        if len(chosen) == DATE_PLACES:
            break
    return chosen


def date_picture(title, addon):
    """The picture of a date's place, by hss_backgrounds' keywords for its title, or None."""
    for place, (_, pattern) in hss_backgrounds.PLACES.items():
        if re.search(pattern, title.lower()):
            return hss_staging.picture_id(f'{place}/{"night" if place in NIGHT_PLACES else "day"}', addon)
    return None


def date_art(body, episode, reference, slot=None):
    """The date's portrait and box colour (or `slot`'s: Matchmaker's first) turned to `reference` (as a quest's pick:
    slot_art)."""
    if episode.table is None:
        return
    character = slot or episode.date_character()[0]
    entry = episode.cast.get(reference) or {}
    gender = (entry.get('gender') or '').lower() or generic_gender(reference)
    bank = episode.bank_of(reference)
    if bank is None:
        bank = episode.table.bank(episode.table.date_key(reference, gender))
    body.add('character_art', character=character, asset=bank)
    body.theme(character, str(THEME_MALE if gender == 'male' else THEME_FEMALE))


def paged_choice(body, title, labels, per_page=6):
    """A choice of `labels`, `per_page` a page with MORE turning to the next (the last back to the first); returns each
    label's exits."""
    pages = [labels[i:i + per_page] for i in range(0, len(labels), per_page)]
    out, starts, more = [], [], []
    for page in pages:
        if more:
            body.pending = more
        exits = body.choice(title, page + ([MORE] if len(pages) > 1 else []))
        starts.append(exits[0][0][0])
        out += exits[:len(page)]
        more = exits[len(page)] if len(pages) > 1 else []
    if more:
        body.pending = more
        body.link(starts[0])
    body.pending = []
    return out


def date_scene(body, episode, name, refs):
    """One of date_basic.lua's scenes, its {DATE_CHAR_1} and {DATE_CHAR_2} as `refs` says."""
    functions = episode.game.functions(DATE_SCRIPT)
    if name not in functions:
        raise TranslateError(f'no {name} in {DATE_SCRIPT}')
    saved = episode.date_refs, episode.scene, episode.date_night
    episode.date_refs, episode.scene, episode.date_night = refs, None, True
    body.returns.append([])
    body.block(functions[name][1])
    body.pending += body.returns.pop()
    episode.date_refs, episode.scene, episode.date_night = saved


def first_date_free(keys):
    """Whether the next date is the first of all (HSS's DateLogic::createDateAction skips the roll while the player has
    no couple): no couple yet (KEY_ANY_COUPLE) and no good date night before it was kept."""
    levels = ' + '.join(prop(level_key(keys, c)) for c in keys.partners)
    return f'(({prop(KEY_ANY_COUPLE)} == 0) * (({levels}) == 0))'


def date_outing(body, episode, levels, top, options_of, refs, where=DATE_WHERE, surprise=False):
    """Where the couple goes at their level (`date_level`, 0...top; `options_of(level)` its dates; `surprise`: HSS's
    own pick, a random one of them, offered first), then HSS's own date scene, good or bad by the level's odds (the first
    date of all always good: first_date_free; a failed one salvaged where the switch is on); returns (the exits of a
    good date, of a bad one)."""
    addon = episode.table is not None
    body.add('set', variable='date_free', params={'expression': first_date_free(episode.keys)})

    def track(name):
        return hss_staging.track_id(name) if addon else None

    won, lost = [], []
    for k in range(top + 1):
        if k < top:
            here, rest = body.branch(f'(date_level == {k})')
        else:
            here, rest = body.pending, []
        body.pending = here
        options = options_of(k)
        if not options:
            raise TranslateError(f'no generic dates at level {k}')
        # (one date at a level: no choice, which needs two)
        if len(options) == 1:
            ways = [body.pending]
        elif surprise:
            picked = paged_choice(body, where, [SURPRISE] + [t for t, *_ in options])
            body.pending = picked[0]
            body.add('random', params={'bound': len(options), 'result': 'date_pick'})
            ways = []
            for n in range(len(options)):
                if n < len(options) - 1:
                    yes, no = body.branch(f'(date_pick == {n})')
                else:
                    yes, no = body.pending, []
                ways.append(yes + picked[n + 1])
                body.pending = no
        else:
            ways = paged_choice(body, where, [t for t, *_ in options])
        for (title, success, failure, salvage), pending in zip(options, ways):
            body.pending = pending
            body.show(date_picture(title, addon), force=True)
            body.play(track(DATE_MUSIC), force=True)
            body.add('random', params={'bound': 100, 'result': 'date_roll'})
            good, bad = body.branch(f'((date_roll < {levels[k][1]}) + date_free)')
            body.pending = good
            date_scene(body, episode, success, refs)
            won += body.pending
            body.pending = bad
            body.play(track(DATE_FAIL_MUSIC), force=True)
            date_scene(body, episode, failure, refs)
            body.add('minigames_available', params={'for': 'date_salvage', 'result': 'date_salvage'})
            can, cannot = body.branch('(date_salvage == 1)')
            body.pending = can
            save, call_off = body.choice(SALVAGE_ASK, [SALVAGE_YES, SALVAGE_NO])
            body.pending = save
            body.play(track(DATE_MUSIC), force=True)
            date_scene(body, episode, salvage, refs)
            won += body.pending
            lost += call_off + cannot
        body.pending = rest
    return won, lost


def level_news(body, episode, levels, upto, wins, couple):
    """After a good date: the level it brought (`wins` the good dates before it; none past MAX_WINS), as "`couple` are
    now crushing!"."""
    news = []
    for k, (name, _) in enumerate(levels[:upto]):
        yes, no = body.branch(f'(({wins} < {MAX_WINS}) * ({wins} == {k}))')
        body.pending = yes
        body.add('dialogue', text=story_text(f'{couple} are now {name}!', episode.tokens()))
        news += body.pending
        body.pending = no
    body.pending += news


def ask_out(body, episode, candidates, partner_first=True):
    """Who you ask out (`candidates`, your partner first where they're among them, unless not `partner_first`: a menu
    for each partner, which Date Night's every date at every level leaves no room for): sets date_who, date_wins (your
    good dates with them), date_level, DATE_NAME and the date's portrait."""
    keys = episode.keys
    picked = {c: [] for c in candidates}

    def menu(order):
        for c, exits in zip(order, paged_choice(body, DATE_WHO, [episode.person(c)[1] for c in order])):
            picked[c] += exits

    for partner in (candidates if partner_first else ()):
        yes, no = body.branch(f'({prop(KEY_PARTNER)} == {keys.code(partner)})')
        body.pending = yes
        menu([partner] + [c for c in candidates if c != partner])
        body.pending = no
    menu(candidates)
    merged = []
    for c in candidates:
        body.pending = picked[c]
        body.add('set', variable='date_who', params={'expression': str(keys.code(c))})
        body.add('set', variable='date_wins', params={'expression': prop(level_key(keys, c))})
        body.text('set_text', DATE_NAME, episode.person(c)[1])
        date_art(body, episode, c)
        merged += body.pending
    body.pending = merged
    body.add('set', variable='date_level', params={'expression': '((date_wins > 0) * (date_wins - 1))'})


def good_date(body, episode, candidates, levels, upto):
    """A good date of yours: one more good date with them (to MAX_WINS, in the store), the level it brings, and whether
    to start dating them."""
    keys = episode.keys
    body.store(KEY_ANY_COUPLE, '1')
    raised = []
    for c in candidates:
        yes, no = body.branch(f'(date_who == {keys.code(c)})')
        body.pending = yes
        body.store(level_key(keys, c), f'(date_wins + (date_wins < {MAX_WINS}))')
        raised += body.pending
        body.pending = no
    body.pending += raised
    level_news(body, episode, levels, upto, 'date_wins', f'You and {DATE_NAME}')
    other, same = body.branch(f'({prop(KEY_PARTNER)} != date_who)')
    body.pending = other
    single, taken = body.branch(f'({prop(KEY_PARTNER)} == {CODE_NONE})')
    asked = []
    for pending, title in ((single, f'Start dating {DATE_NAME}?'), (taken, f'Start dating {DATE_NAME} instead?')):
        body.pending = pending
        yes, no = body.choice(title, ['Yes', 'No'])
        body.pending = yes
        body.store(KEY_PARTNER, 'date_who')
        asked += body.pending + no
    body.pending = asked + same


def date_night(body, episode, spec, scene=None):
    """A scene's date night (hss_staging "date_night"; HSS_SIDE_CONTENT_PLAN.md 5a): "Ask someone out tonight?"; who
    (those the story has brought in, your partner first), where (DATE_PLACES of HSS's dates at your level with them),
    then HSS's own date scene, good or bad by its level's odds (a failed one salvaged where the switch is on). A good
    one raises the level (the store's LEVEL_BASE keys) and asks to start dating them. "only_single": only while the player
    dates nobody, and a failed date may ask someone else. Its "intro" narration comes before the question, "after"
    instead of the date, "back" (over "back_bg" and "back_music") after it."""
    game = episode.game
    chapter = spec.get('chapter') or chapter_number(episode.chain.get('id'))
    if chapter not in DATE_NIGHT_CHAPTERS:
        raise TranslateError(f'a date night in chapter {chapter}, which DATE_NIGHT_CHAPTERS lacks')
    night = DATE_NIGHT_CHAPTERS.index(chapter)
    levels = relationship_levels(game)
    dates = generic_dates(game)
    candidates = date_candidates(episode, chapter, scene)
    if not levels or not candidates:
        raise TranslateError('a date night with no relationship levels or nobody to ask')
    # (a couple's level here is at most one less than the date nights before it)
    top = min(len(levels) - 1, max(0, night - 1))
    shown, playing = body.shown, body.playing
    tokens = episode.tokens

    def say(lines):
        for text in lines or ():
            body.add('dialogue', text=story_text(text, tokens()))

    ends = []
    if spec.get('only_single'):
        single, taken = body.branch(f'({prop(KEY_PARTNER)} == {CODE_NONE})')
        ends += taken
        body.pending = single
    body.stage({'bg': spec.get('bg'), 'music': spec.get('music'), 'narration': spec.get('intro') or []})
    go, stay = body.choice(latin(spec.get('ask') or DATE_ASK), [latin(spec.get('go') or DATE_GO),
                                                                latin(spec.get('stay') or DATE_STAY)])
    body.pending = stay
    say(spec.get('after'))
    ends += body.pending
    body.pending = go
    asking = body.add('set', variable='date_asked', params={'expression': '1'})
    ask_out(body, episode, candidates)
    won, lost = date_outing(body, episode, levels, top, lambda k: night_places(dates.get(k) or [], night),
                            {1: 'YOU', 2: DATE_REF})
    body.pending = won
    good_date(body, episode, candidates, levels, min(len(levels), top + 2))
    after = body.pending

    # a failed one: where the story needs a partner, another try with someone else
    body.pending = lost
    if spec.get('only_single'):
        again, on = body.choice(RETRY_ASK, [RETRY_YES, RETRY_NO])
        body.pending = again
        body.link(asking.id)
        body.pending = on
    body.pending += after
    body.stage({'bg': spec.get('back_bg'), 'music': spec.get('back_music'), 'narration': spec.get('back') or []})
    body.pending += ends
    body.show(shown, force=True)
    body.play(playing, force=True)


# -- the generic dates in Extras (D11; owner, 2026-12-05: "Both") ------------------------------------------------------
# Extras episodes play HSS's generic dates (date_basic.lua) away from the story's date nights, which offer three a
# night: "Date Night", you and any of the love interests, any date at your level with them, as often as you like (your
# levels are the story's, LEVEL_BASE); and "Matchmaker", as HSS had it (MATCH_PARTNER_BASE), two of them set up by you
# and sent out, their couple kept. The 160 dates' scenes are twice what one episode's script
# holds, so each is FREE_PARTS episodes, each with a third of every level's dates (free_part).
FREE_PARTS = 3
FREE_DATES = {f'extra_{kind}_{n}': (f'{title} {n}', mode, n - 1)
              for kind, title, mode in (('dates', 'Date Night', 'player'), ('matchmaker', 'Matchmaker', 'matchmaker'))
              for n in range(1, FREE_PARTS + 1)}
FREE_PICTURE = 'quad/sunset'
FREE_INTRO = {'player': ['School is out, and the evening is yours.'],
              'matchmaker': ["Everyone at school knows you're the one to see about a love life."]}
FREE_AGAIN = ('Go out again?', ['Ask someone out', 'Call it a night'])    # (Date Night's; Matchmaker's MATCH_AGAIN)
FREE_END = {'player': 'What a night.', 'matchmaker': 'Another love match in the books.'}
MATCH_REF, MATCH_NAME, MATCH_SLOT = '{DATE_FIRST}', '$HSS_MATCH', 'qc'     # (no name key a prefix of another's)
MATCH_FIRST, MATCH_SECOND = 'Who are you setting up?', f'And who should {MATCH_NAME} go out with?'
MATCH_WHERE = 'Where do you send them?'
SURPRISE = 'Surprise them'
# Matchmaker as HSS had it (DateLogic and MatchMaker*, decompiled; owner, 2026-12-05): its couples kept (each love
# interest's partner, their place in StoreKeys.partners + 1 or 0, at MATCH_PARTNER_BASE + their place; the couple's
# strength, one a good date up to the last level's, at MATCH_STRENGTH_BASE + each one's place), a level each config
# relationship_levels strength (5 good dates); singles set up, couples sent out again or broken up (HSS's breakup scenes,
# a part's share of them as of the dates); the two in a random order, as HSS (who's CHARACTER_1). Every couple names its
# partner under its first one's MATCH_COUPLE_KEY, for the couples' menu. KEY_ANY_COUPLE: any couple yet, story's or
# Matchmaker's (first_date_free).
MATCH_PARTNER_BASE, MATCH_STRENGTH_BASE, KEY_ANY_COUPLE = 4000, 4100, 4200
MATCH_COUPLE_KEY = '$HSS_COUPLE_{}'
MATCH_MENU = ('Who needs your help?', ['Set up two singles', 'Check on a couple', 'Call it a night'])
MATCH_WHICH = 'Which couple?'
MATCH_COUPLE = (f'{MATCH_NAME} and {DATE_NAME}', ['Send them on a date', 'Break them up', 'Never mind'])
MATCH_AGAIN = ('What now?', ['Send them out again', 'Help someone else', 'Call it a night'])


def free_dates_chains(game):
    """FREE_DATES as chains of one quest each (`free_dates`: its mode), where the game has its generic dates."""
    if not (game.apk / 'assets' / DATE_SCRIPT).exists() or not generic_dates(game):
        return []
    return [{'id': chain_id, 'display_priority': 0,
             'quest_list': {'quests': [{'id': f'{chain_id}_1', 'title': title, 'free_dates': [mode, part]}]}}
            for chain_id, (title, mode, part) in FREE_DATES.items()]


def free_part(dates, part):
    """Part `part`'s share of a level's dates: every FREE_PARTS'th, at least two (a choice's least: the others' first)."""
    mine = dates[part::FREE_PARTS]
    return mine + [d for d in dates if d not in mine][:max(0, 2 - len(mine))]


def free_dates(body, episode, mode, part=0):
    """A FREE_DATES episode's evening (see above): the love interests in the order the story brings them in (those it
    never does last), every date at the couple's level; Matchmaker's as `matchmaker`."""
    game, keys = episode.game, episode.keys
    levels = relationship_levels(game)
    dates = {level: free_part(those, part) for level, those in generic_dates(game).items()}
    if not levels or not keys.partners:
        raise TranslateError('generic dates with no relationship levels or nobody to date')
    first = first_chapters(game)
    cast = sorted(keys.partners, key=lambda p: (first.get(p, 10 ** 6), keys.partners.index(p)))
    top, addon = len(levels) - 1, episode.table is not None
    picture = hss_staging.picture_id(FREE_PICTURE, addon)
    track = hss_staging.track_id(DATE_MUSIC) if addon else None
    body.show(picture, force=True)
    body.play(track, force=True)
    for text in FREE_INTRO[mode]:
        body.add('dialogue', text=text)
    if mode == 'player':
        start = body.add('set', variable='date_asked', params={'expression': '1'})
        ask_out(body, episode, cast, partner_first=False)
        won, lost = date_outing(body, episode, levels, top, lambda k: dates.get(k) or [], {1: 'YOU', 2: DATE_REF})
        body.pending = won
        good_date(body, episode, cast, levels, len(levels))
        body.pending += lost
        title, answers = FREE_AGAIN
        exits = body.choice(title, answers)
        body.pending = exits[0]
        body.show(picture, force=True)
        body.play(track, force=True)
        body.link(start.id)
    else:
        exits = matchmaker(body, episode, cast, levels, dates, part, picture, track)
    body.pending = exits[-1]
    body.add('dialogue', text=FREE_END[mode])


def relationship_strengths(game):
    """The strength each relationship level starts at (config relationship_levels: 0, 5, 10... 30)."""
    return [int(level.get('strength', 0)) for level in game.config.get('relationship_levels') or []]


def generic_breakups(game):
    """HSS's breakup scenes (config date_list breakups; every one at any level), in the config's order."""
    return [(b.get('end_breakup_script') or {}).get('scene_name')
            for b in (game.config.get('date_list') or {}).get('breakups') or []
            if (b.get('end_breakup_script') or {}).get('scene_name')]


def conditional_menu(body, title, labels, conditions, per_page=6):
    """A choice of `labels`, each shown while its condition holds, `per_page` a page with MORE turning to the next (the
    last back to the first); returns each label's exits. A page with none of its labels shown is passed over, and MORE
    is shown only while another page has one, so at least one label must be shown when the menu is reached."""
    pages = [list(range(i, min(i + per_page, len(labels)))) for i in range(0, len(labels), per_page)]

    def any_of(indexes):
        if any(not conditions[i] for i in indexes):
            return ''
        return '((' + ' + '.join(f'({conditions[i]})' for i in indexes) + ') > 0)'
    out, firsts, more, skip = [], [], [], []
    for p, page in enumerate(pages):
        if more or skip:
            body.pending = more + skip
        extra = [MORE] if len(pages) > 1 else []
        here = any_of(page) if extra else ''
        skip = []
        if here:
            body.pending, skip = body.branch(here)
            firsts.append(body.pending[0][0])
        others = [i for q in pages[:p] + pages[p + 1:] for i in q]
        exits = body.choice(title, [labels[i] for i in page] + extra,
                            conditions=[conditions[i] for i in page] + [any_of(others)] * len(extra))
        if not here:
            firsts.append(exits[0][0][0])
        if p == 0:
            top = exits[0][0][0]
        out += exits[:len(page)]
        more = exits[len(page)] if extra else []
    if more:
        body.pending = more
        body.link(firsts[0])
    if skip:
        # (the last page passed over goes to the first page's choice, not its condition: a loop of conditions alone
        # never waits, and the creator refuses one)
        body.pending = skip
        body.link(top)
    body.pending = []
    return out


def matchmaker(body, episode, cast, levels, dates, part, picture, track):
    """Matchmaker (see MATCH_PARTNER_BASE): singles set up or a couple checked on, then their date (SURPRISE first) or
    breakup; returns the exits of "Call it a night" (as the one list of a choice's)."""
    keys = episode.keys
    place = {c: keys.partners.index(c) for c in cast}
    partner = {c: prop(MATCH_PARTNER_BASE + place[c]) for c in cast}
    strengths = relationship_strengths(episode.game)
    breakups = free_part(generic_breakups(episode.game), part)
    first, second = 'match_ia', 'match_ib'

    def name(c):
        return episode.person(c)[1]

    def level_of(strength):
        return '(' + ' + '.join(f'({strength} >= {t})' for t in strengths[1:]) + ')'

    def by_place(variable, each):
        """`each(c)` for whichever of the cast `variable` holds the place of; all of them joined after."""
        ends = []
        for n, c in enumerate(cast):
            if n < len(cast) - 1:
                yes, no = body.branch(f'({variable} == {place[c]})')
            else:
                yes, no = body.pending, []
            body.pending = yes
            each(c)
            ends += body.pending
            body.pending = no
        body.pending = ends

    singles = ' + '.join(f'({partner[c]} == 0)' for c in cast)
    couples = ' + '.join(f'({partner[c]} > 0)' for c in cast)
    start = body.add('set', variable='match_s', params={'expression': '0'})
    title, answers = MATCH_MENU
    setup, check, done = body.choice(title, answers, conditions=[f'(({singles}) >= 2)', f'(({couples}) > 0)', ''])

    # singles: the first, then the second from the other singles
    body.pending = setup
    named = []
    for c, exits in zip(cast, conditional_menu(body, MATCH_FIRST, [name(c) for c in cast],
                                                 [f'({partner[c]} == 0)' for c in cast])):
        body.pending = exits
        body.add('set', variable=first, params={'expression': str(place[c])})
        body.text('set_text', MATCH_NAME, name(c))
        named += body.pending
    body.pending = named
    picked = []
    for c, exits in zip(cast, conditional_menu(body, MATCH_SECOND, [name(c) for c in cast],
                                                 [f'(({partner[c]} == 0) * ({first} != {place[c]}))' for c in cast])):
        body.pending = exits
        body.add('set', variable=second, params={'expression': str(place[c])})
        picked += body.pending
    body.pending = picked
    body.add('set', variable='match_s', params={'expression': '0'})
    single_date = body.pending

    # couples: listed under their first one, "Julian & Max"
    body.pending = check
    chosen = []
    for c, exits in zip(cast, conditional_menu(body, MATCH_WHICH,
                                                 [f'{name(c)} & {MATCH_COUPLE_KEY.format(c)}' for c in cast],
                                                 [f'({partner[c]} > {place[c] + 1})' for c in cast])):
        body.pending = exits
        body.add('set', variable=first, params={'expression': str(place[c])})
        body.add('set', variable=second, params={'expression': f'({partner[c]} - 1)'})
        chosen += body.pending
    body.pending = chosen
    body.add('set', variable='match_s', params={'expression': prop(f'({MATCH_STRENGTH_BASE} + {first})')})
    couple_date = body.pending

    # either way: the two in a random order (HSS's coin flip), their names and pictures
    body.pending = single_date + couple_date
    body.add('random', params={'bound': 2, 'result': 'match_flip'})
    yes, no = body.branch('(match_flip == 1)')
    body.pending = yes
    body.add('set', variable='match_t', params={'expression': first})
    body.add('set', variable=first, params={'expression': second})
    body.add('set', variable=second, params={'expression': 'match_t'})
    body.pending += no
    by_place(first, lambda c: (body.text('set_text', MATCH_NAME, name(c)),
                               date_art(body, episode, c, slot=episode.match_character()[0])))
    by_place(second, lambda c: (body.text('set_text', DATE_NAME, name(c)), date_art(body, episode, c)))
    body.show(picture, force=True)
    single, taken = body.branch('(match_s == 0)')

    # a couple: on a date, broken up, or back
    body.pending = taken
    title, answers = MATCH_COUPLE
    go, split, back = body.choice(title, answers)
    body.pending = back
    body.link(start.id)

    # the breakup: one of the part's breakup scenes, then they're single again
    body.pending = split
    body.play(hss_staging.track_id(DATE_FAIL_MUSIC) if track else None, force=True)
    if len(breakups) > 1:
        body.add('random', params={'bound': len(breakups), 'result': 'match_pick'})
    ends = [] if breakups else body.pending
    for n, scene in enumerate(breakups):
        if n < len(breakups) - 1:
            here, rest = body.branch(f'(match_pick == {n})')
        else:
            here, rest = body.pending, []
        body.pending = here
        date_scene(body, episode, scene, {1: MATCH_REF, 2: DATE_REF})
        ends += body.pending
        body.pending = rest
    body.pending = ends
    body.add('dialogue', text=f'{MATCH_NAME} and {DATE_NAME} called it quits!')
    for who in (first, second):
        body.store(0, '0', key_expression=f'({MATCH_PARTNER_BASE} + {who})')
        body.store(0, '0', key_expression=f'({MATCH_STRENGTH_BASE} + {who})')
    body.show(picture, force=True)
    body.play(track, force=True)
    body.link(start.id)

    # the date, at their level
    body.pending = single + go
    outing = body.add('set', variable='date_level', params={'expression': level_of('match_s')})
    won, lost = date_outing(body, episode, levels, len(levels) - 1, lambda k: dates.get(k) or [],
                            {1: MATCH_REF, 2: DATE_REF}, where=MATCH_WHERE, surprise=True)
    body.pending = won
    body.store(KEY_ANY_COUPLE, '1')
    body.add('set', variable='match_n', params={'expression': f'(match_s + (match_s < {strengths[-1]}))'})
    for who in (first, second):
        body.store(0, 'match_n', key_expression=f'({MATCH_STRENGTH_BASE} + {who})')
    new, known = body.branch('(match_s == 0)')
    # a new couple: each one's partner kept, the couple named under its first one, "now flirting"
    body.pending = new
    body.store(0, f'({second} + 1)', key_expression=f'({MATCH_PARTNER_BASE} + {first})')
    body.store(0, f'({first} + 1)', key_expression=f'({MATCH_PARTNER_BASE} + {second})')
    named = []
    for a in cast:
        yes, no = body.branch(f'(({first} == {place[a]}) + ({second} == {place[a]}))')
        body.pending = yes
        for b in cast:
            if place[b] <= place[a]:
                continue
            here, rest = body.branch(f'(({first} == {place[b]}) + ({second} == {place[b]}))')
            body.pending = here
            body.text('set_text', MATCH_COUPLE_KEY.format(a), name(b))
            named += body.pending
            body.pending = rest
        named += body.pending
        body.pending = no
    body.pending += named
    body.add('dialogue', text=story_text(f'{MATCH_NAME} and {DATE_NAME} are now {levels[0][0]}!', episode.tokens()))
    news = body.pending
    # a couple already: the level their new strength brings, when it's a new one
    body.pending = known
    for k, (level, _) in enumerate(levels[1:], 1):
        yes, no = body.branch(f'((match_s < {strengths[k]}) * (match_n >= {strengths[k]}))')
        body.pending = yes
        body.add('dialogue', text=story_text(f'{MATCH_NAME} and {DATE_NAME} are now {level}!', episode.tokens()))
        news += body.pending
        body.pending = no
    body.pending += news + lost
    title, answers = MATCH_AGAIN
    exits = body.choice(title, answers)
    body.pending = exits[0]
    # (out again: their strength as it is now; a new couple's partner kept, so they go as a couple)
    body.add('set', variable='match_s', params={'expression': prop(f'({MATCH_STRENGTH_BASE} + {first})')})
    body.show(picture, force=True)
    body.play(track, force=True)
    body.link(outing.id)
    body.pending = exits[1]
    body.show(picture, force=True)
    body.play(track, force=True)
    body.link(start.id)
    return [done + exits[2]]


# -- a chain as a Project ------------------------------------------------------------------------------------------------
def chain_title(quests):
    """The chain's title: its first quest's, its ", Part N" left out ("Footbrawl")."""
    title = (quests[0].get('title') or '') if quests else ''
    return latin(re.sub(r',?\s*Part \d+$', '', title).strip() or GAME_TITLE)


# A Date's partner where its chain names none (dating_reference_name): All-Star Date is Julian's, a Date in all but its
# id (premium_); Much Ado About Nick, Nick's.
DATE_PARTNERS = {'premium_0048_boardwalk': 'JULIAN', 'date_0028_nick': 'NICK'}
DATE_WITH = '{title}: A Date With {name}'


def date_partner(chain):
    """Who a Date is with (a reference), or None."""
    return chain.get('dating_reference_name') or DATE_PARTNERS.get(chain.get('id'))


# A Date's "what if" opening, in HSS's words (date_0002_memory.lua), for the Dates whose script has none (23 of 37: HSS
# said so on the Fantasy Photo Booth instead): shown before its first scene unless you date them (owner, 2026-12-08).
WHAT_IF = '~Have you ever wondered what it would be like to go on a special date with {name}?~'
WHAT_IF_OWN = re.compile(r"Have you ever wondered|won't ask you")


def what_if(episode):
    """A Date's what-if opening, (its text, the partner's code or None), where its script has none of its own; else
    None."""
    import hss_lists
    chain, game = episode.chain, episode.game
    partner = date_partner(chain)
    if not partner or hss_lists.list_of(chain.get('id')) != hss_lists.DATES:
        return None
    scripts = dict.fromkeys(i.get('script_name') for q in game.quests(chain)
                            for i, _ in quest_scenes(q) if i and i.get('script_name'))
    if any(WHAT_IF_OWN.search(game.script(script)) for script in scripts):
        return None
    code = episode.keys.code(partner) if partner in episode.keys.partners else None
    return WHAT_IF.format(name=episode.person(partner)[1]), code


def episode_title(episode):
    """An episode's name in the lists and menus: its title, a Date's with whom (owner, 2026-12-08: "The Art of Love: A Date
    With Autumn"; its title card keeps the title alone)."""
    import hss_lists
    title, chain = chain_title(episode.quests), episode.chain
    partner = date_partner(chain)
    if partner and hss_lists.list_of(chain.get('id')) == hss_lists.DATES:
        return DATE_WITH.format(title=title, name=episode.person(partner)[1])
    return title


def prologue(body, episode, staged, addon):
    """The staging's prologue: story functions of another script, before the chain's first quest (the tutorial's opening,
    tutorial_start.lua, whose story the game told around its building tutorial), story only: their lines, menus and
    the branches around them, without the tutorial's machinery or how-to-play notes. Each is a scene "prologue/NAME"
    (staged as any other: its picture, track and narration, and its lines)."""
    for entry in episode.staging.get('prologue') or ():
        functions = episode.game.functions(entry['script'])
        if entry['function'] not in functions:
            raise TranslateError(f"staging: no function {entry['function']} in {entry['script']}")
        name = f"prologue/{entry['function']}"
        cue = staged.get(name) or {}
        episode.scene_auto[name] = dict(quest='prologue', place=None, how='prologue', track=None)
        body.show(hss_staging.picture_id(cue['bg'], addon) if cue.get('bg') else None)
        body.play(hss_staging.track_id(cue['music']) if cue.get('music') and addon else None)
        episode.scene, body.scene_line, body.story_only = name, 0, True
        # (a stretch of a scene: "from" and "to", its first and last lines; a side story's invitation, cut from the main
        # story and played as the side story's setup: owner, 2026-12-04)
        episode.line_range = (entry.get('from', 0), entry.get('to', 10 ** 6)) \
            if 'from' in entry or 'to' in entry else None
        for text in cue.get('narration') or ():
            body.add('dialogue', text=story_text(text, episode.tokens()))
        body.returns.append([])
        body.block(functions[entry['function']][1])
        body.pending += body.returns.pop()
        episode.scene, body.story_only, episode.line_range = None, False, None
        for text in cue.get('after') or ():
            body.add('dialogue', text=story_text(text, episode.tokens()))


def translate(game: Game, chain_id, episode_id=1, art=True, keys=None, staging=None, keep_episode=False):
    """The chain as a creator Project, and a report. `staging`: the chain's hand staging (None: its hss_staging file's,
    {} for none); `keep_episode` adds the Episode to the report (hss_staging.dump)."""
    from exp_runtime.creator.model import Asset, Node, Project
    keys = keys if keys is not None else StoreKeys.load()
    chain = game.chain(chain_id)
    episode = Episode(game, keys, chain, art)
    episode.staging = hss_staging.load(chain_id) if staging is None else staging
    # (a staging's "joins": chains the game split off this one's story, played after its quests as one episode, staged
    # by this file; The Wild Wes's Part 1 and Parts 2-9, owner 2026-12-04)
    # (and a guest's recruit offer, always: recruit_offers)
    offer = recruit_offers(game).get(chain_id)
    for joined in list(episode.staging.get('joins') or ()) + ([offer] if offer else []):
        more = game.chain(joined)
        episode.functions = {**game.chain_functions(more), **episode.functions}
        episode.quests = list(episode.quests) + list(game.quests(more))
        for quest in episode.quests:
            episode.chain_quests.setdefault(quest.get('id'), len(episode.chain_quests))
    staged = episode.staging.get('scenes') or {}
    project = Project(title=episode_title(episode), game='shs', pack_id=PACK_ID, episode_id=episode_id,
                      episode_version=EPISODE_VERSION + int(episode.staging.get('revision', 0)), nodes=[])
    body = Builder(episode, 'n')
    missing = []
    opening_picture = opening_background(episode)
    body.shown = opening_picture
    card_picture = card_background(episode)
    body.backgrounds.update((opening_picture, card_picture))
    # (music, with the add-on: the episode's own track from the opening, a mood's where a scene asks: hss_music)
    own = hss_music.resource(hss_music.own_track(chain_id)) if episode.table is not None else None
    # (no music under the setup and the title card, as SHS has none there (owner, 2026-12-04): the episode's own track
    # starts with the first scene that sets none of its own)
    body.first_track = own
    prologue(body, episode, staged, own is not None)
    opening_what_if = what_if(episode)

    def detour(spec, cue):
        """A scene's detour (hss_staging): at its end, a choice between going with another chain (a side story the main
        story branches to, ROADMAP 4.5a) and staying. Going plays that chain's quests here, staged by its own file, then
        the detour's "back" narration (over its "back_bg" and "back_music" if it has them) and the picture and track
        from before it; staying, the scene's "after". Both go
        on to the next quest. The side chain's quests join this one's (chain_quests), so what the main story reads of
        them later (getGameProperty) is what was played here."""
        side = game.chain(spec['chain'])
        side_quests = game.quests(side)
        go, stay = body.choice(latin(spec.get('ask') or 'What do you say?'), [latin(spec['go']), latin(spec['stay'])])
        shown, playing = body.shown, body.playing
        body.pending = stay
        for text in cue.get('after') or ():
            body.add('dialogue', text=story_text(text, episode.tokens()))
        stayed = body.pending
        body.pending = go
        saved = episode.staging, episode.functions, episode.connected, episode.asks_couples
        episode.staging = hss_staging.load(spec['chain'])
        episode.functions = {**episode.functions, **game.chain_functions(side)}
        connected = side.get('connected_reference_name')
        episode.connected = ALIASES.get(connected, connected) if connected else None
        episode.asks_couples = saved[3] or calls_any(game.chain_functions(side), DATING_CALLS)
        for quest in side_quests:
            episode.chain_quests.setdefault(quest.get('id'), len(episode.chain_quests))
        play(side_quests)
        counts = {}
        for scene, n, *_ in episode.line_log:
            if n is not None:
                counts[scene] = max(counts.get(scene, 0), n + 1)
        problems = hss_staging.check(episode.staging, counts)
        if problems:
            raise TranslateError(f"staging ({spec['chain']}): " + '; '.join(problems))
        episode.staging, episode.functions, episode.connected, episode.asks_couples = saved
        body.stage({'bg': spec.get('back_bg'), 'music': spec.get('back_music'), 'narration': spec.get('back') or []})
        body.show(shown)
        body.play(playing)
        body.pending += stayed

    def play(quests):
        nonlocal opening_what_if
        for quest in quests:
            quest_id = quest.get('id', '')
            index = episode.chain_quests.get(quest_id, 0)
            staged = episode.staging.get('scenes') or {}
            episode.quest, episode.quest_id, episode.quest_index = quest, quest_id, index
            if quest.get('free_dates'):
                free_dates(body, episode, *quest['free_dates'])     # (an Extras evening of generic dates: D11)
                continue
            if quest.get('bubble_round'):
                body.bubble_round(quest)                            # (an Extra Credit round: the bubble game)
                continue
            episode.date_refs = date_refs(quest, episode)
            if episode.asks_couples:
                # (asked again each quest: the switch, turned in the pause menu, counts from the next one)
                body.add('minigames_available', params={'for': 'cast_couples', 'result': COUPLES_VAR})
            place_picks(body, episode, quest)
            request = request_text(quest.get('quote'))
            if episode.staging:
                # (a staged chain leaves its quest cards' captions out, which the scenes after them say again; owner,
                # 2026-12-03, on The Mean Girl. One the story needs is the staging's own, in story words)
                request = (episode.staging.get('requests') or {}).get(quest_id, '')
            giver = quest.get('quest_giver_reference_name')
            if request:
                character, name = episode.person(giver) if giver else ('', '')
                body.add('dialogue', text=story_text(request, episode.tokens()), character=character,
                         speaker='' if character else name, theme=episode.named_themes.get(name, THEME_FEMALE))
            place, quest_track = None, own
            for invocation, kind in quest_scenes(quest):
                name = scene_name(invocation, quest_id, kind)
                if name is None:
                    continue
                if name not in episode.functions:
                    missing.append(name)
                    continue
                picture, place, how = scene_background(episode, name, episode.functions[name][1], quest.get('title') or '',
                                                       place)
                mood = hss_music.mood_of(*scene_texts(episode.functions[name][1]), place, how) if own is not None else None
                quest_track = hss_music.resource(hss_music.track_of(mood)) if mood else quest_track
                episode.scene_auto[name] = dict(quest=quest_id, place=place, how=how,
                                                track=hss_music.MUSIC_TRACKS[quest_track - hss_music.MUSIC_BASE]
                                                if quest_track else None)
                if episode.staging:
                    # (a staged chain is set by hand throughout: a scene with no cue keeps what's shown and playing)
                    cue = staged.get(name) or {}
                    picture = hss_staging.picture_id(cue['bg'], episode.table is not None) if cue.get('bg') else None
                    quest_track = hss_staging.track_id(cue['music']) if cue.get('music') and own is not None else None
                else:
                    cue = {}
                body.show(picture)
                body.play(quest_track)
                episode.scene, body.scene_line = name, 0
                if opening_what_if:
                    text, code = opening_what_if
                    opening_what_if = None
                    ends = []
                    if code is not None:
                        ends, body.pending = body.branch(f'({prop(KEY_PARTNER)} == {code})')
                    body.add('dialogue', text=story_text(text))
                    body.pending += ends
                for text in cue.get('narration') or ():
                    body.add('dialogue', text=story_text(text, episode.tokens()))
                body.returns.append([])
                body.block(episode.functions[name][1])
                body.pending += body.returns.pop()
                episode.scene = None
                if cue.get('date_night') is not None:
                    date_night(body, episode, cue['date_night'], name)
                if cue.get('detour'):
                    detour(cue['detour'], cue)
                    continue
                for text in cue.get('after') or ():
                    body.add('dialogue', text=story_text(text, episode.tokens()))
            if quest_id in keys.finished:
                body.store(keys.finished[quest_id], '1')

    play(episode.quests)
    if episode.staging.get('end'):
        body.stage(episode.staging['end'])
    body.add('end')
    backgrounds, tracks = body.backgrounds, body.tracks

    # The opening, before the chain: the setup, the name, the episode's classmates' names, the background, the title.
    opening = Builder(episode, 'o')
    opening.add('background', asset=opening_picture, params={'variant': 0})
    setup(opening, episode)
    if PLAYER in episode.characters:
        player_art(opening, episode)
        opening.theme(PLAYER, THEME_OF_GENDER.format(gender=prop(KEY_GENDER)))
        if any(n.kind == 'dialogue' and n.character == PLAYER for n in body.nodes):
            # (the player's lines on the left, their portrait turned, as SHS shows its player: service 74's character;
            # owner, 2026-12-01, on the g54)
            opening.add('speakers', params={'player': PLAYER, 'narrator': ''})
    for key, (name, _) in sorted(episode.generics.items()):
        opening.text('text_default', key, name)
    opening.add('title', text=chain_title(episode.quests),     # (the title card: the title alone, a Date's too)
                params={'subtitle': GAME_TITLE, 'background': card_picture, 'flag': 0})
    opening.link(body.nodes[0].id)

    speaking = {n.character for n in body.nodes if n.kind == 'dialogue' and n.character}
    used = speaking | {key for n in opening.nodes if n.kind == 'picker' for key in n.params['characters']}
    turned = [n for n in body.nodes if n.kind == 'character_art']     # (the picks' portraits: slot_art)
    used |= {n.character for n in turned}
    project.characters = [c for key, c in episode.characters.items() if key in used]
    # (backgrounds: no data; a bank id is a reference into SHS's shared bank, which HD replaces with its own copy, and an
    # add-on id one into the HSS add-on)
    # (portraits: the presets', for the picker and the player, and the characters' who are in the episode, all in the
    # HSS add-on, which the episode then needs; a partner only named in the setup's question brings none)
    banks = ({c.portrait for c in project.characters} | set(episode.presets) | {n.asset for n in turned}) - {None}
    places = {hss_backgrounds.bank_id(p, t, addon): p for addon, table in ((False, hss_backgrounds.BANK),
                                                                         (True, hss_backgrounds.PLACES))
              for p in table for t in ('day', 'night', 'sunset')}
    music = hss_music.addon_music()
    project.assets = ([background_asset(i, places.get(i, 'school building')) for i in sorted(backgrounds)] +
                      [Asset(i, music[i].replace('_', ' '), None, ADDON_ID) for i in sorted(tracks)] +
                      (episode.portraits(banks) if episode.table is not None else []))
    if episode.table is not None:
        project.addons = [{'id': ADDON_ID, 'revision': ADDON_REVISION}]
    # No SHS relationship badges (owner, 2026-11-30): HSS has no meter that story choices move (its scripts only ask
    # who is dating whom), so each portrait's badge is hidden as the X360's and Surviving Hollywood's are: property
    # 629 = 1, the relationship (407) left as it is. Named lines without a portrait show none anyway.
    hidden = [Node(f'badge_{c.id}', 'relationship', character=c.id,
                   params={'operation': 'add', 'value': 0, 'romantic': False, 'hide': True, 'result': f'badge_{c.id}'})
              for c in project.characters if c.id in speaking]
    for node, after in zip(hidden, hidden[1:] + opening.nodes[:1]):
        node.next = after.id
    project.nodes = hidden + opening.nodes + body.nodes
    project.start = project.nodes[0].id
    # (the box colours set as the game is played: each score node's owner is its character's number, as the compiler
    # numbers them, project.characters' order from 1; one whose character the episode left out sets nothing)
    numbers = {c.id: i + 1 for i, c in enumerate(project.characters)}
    for node, character in episode.theme_nodes:
        if character in numbers:
            node.params['owner'] = numbers[character]
        else:
            node.kind, node.variable, node.params = 'set', 'theme_set', {'expression': '0'}
    for i, node in enumerate(project.nodes):
        node.x, node.y = 40 + 320 * (i % 12), 80 + 140 * (i // 12)
    report = dict(quests=len(episode.quests), scenes=len(episode.functions), missing=missing,
                  dropped=episode.dropped, nodes=len(project.nodes), characters=len(project.characters),
                  generics=sorted(episode.generic_refs), typed_picks=list(episode.typed_picks),
                  star_slots=list(episode.star_slots))
    if episode.staging:
        counts = {}
        for scene, n, *_ in episode.line_log:
            if n is not None:
                counts[scene] = max(counts.get(scene, 0), n + 1)
        problems = hss_staging.check(episode.staging, counts)
        if problems:
            raise TranslateError('staging: ' + '; '.join(problems))
    if keep_episode:
        report['episode'] = episode
    return project, report


def typed_picks_made(game, keys):
    """[(type, gender)] of every typed pick the episodes (select) make, for StoreKeys.add_pick_looks."""
    found = []
    for e in select(game):
        found += translate(game, e['chain'], e['episode'], art=False, keys=keys)[1]['typed_picks']
    return found


def generics_named(game, keys):
    """Every generic classmate the chains name (Episode.generic_refs), for StoreKeys.generics."""
    found = set()
    for chain in game.chains():
        try:
            found.update(translate(game, chain['id'], art=False, keys=keys)[1]['generics'])
        except (TranslateError, lua_subset.LuaSyntaxError):
            continue
    return found


# -- which chains are episodes (decision D1) ------------------------------------------------------------------------------
RERUN_SHARE = 0.85                      # two chains sharing this much of the smaller one's lines (normalized) are runs of
                                        # one story: the edited re-releases share 87-100%, The Cybersmiler's longer Android
                                        # run 90% of the iOS one's; the closest different stories, 59% (2026-12-05)
# Left out: the restorer's line-for-line copies of chapters 87-105 (prim_0086_trial is real: "Trial by Fire"), and the
# tutorial's three variants by the first classmate's type (16 builder lines each; one episode choosing by type is an H7 job).
LEFT_OUT = re.compile(r'prim_\d{4}_(\w+_)?trial$|tutorial_(jock|nerd|prep)$')
YEAR = re.compile(r'(20\d\d)')            # an event's year in its id (premium_0070_valentines2016): when a run aired


def run_order(chain_id, number):
    """When a run aired, as ids say: its year (none: the first year), then its place in the config."""
    m = YEAR.search(chain_id)
    return (int(m.group(1)) if m else 0, number)
KEPT_TRIAL = 'prim_0086_trial'
# Left out too: notices, apologies and feature tutorials, no story or the game's own UI (the Closet, polls, Weekly Goals,
# makeovers, "50,000 Likes!", the server apologies; HSS_SIDE_CONTENT_PLAN.md 1, owner 2026-12-05)
NOTICES = frozenset({
    'tert_closet_tutorial_1', 'tert_polling', 'tert_yearbook_warning', 'tert_teaser1D', 'tert_0050_kimono',
    'tert_0054_photobooth', 'tert_0058_weeklygoals', 'tert_0073_wgapology', 'tert_0074_makeover', 'tert_0079_tofu',
    'tert_0068_merch', 'seasonal_apology', 'seasonal_0020_likes', 'special_droidpology', 'special_droidpology_2',
    'special_propmpology', 'sec_starting', 'tert_0070_gwcsummer'})
LINE_CALLS = ('hss.dlg', 'hss.dlgA', 'hss.evt', 'hss.showDialog', 'hss.showTextMenu', 'hss.showPremiumTextMenu')


def normalized(text):
    """A line as select() compares it: lower case, words only (the edited re-releases add `~emphasis~`, commas and case
    changes; HSS_SIDE_CONTENT_PLAN.md 4)."""
    return ' '.join(re.findall(r"[a-z0-9$_']+", text.lower()))


def chain_lines(game, chain):
    """The distinct strings a chain's quest scenes say or offer, normalized."""
    functions = game.chain_functions(chain)
    lines = set()

    def walk(node):
        if isinstance(node, tuple):
            if node and node[0] == 'callx' and lua_subset.dotted(node[1]) in LINE_CALLS:
                lines.update(normalized(a[1]) for a in node[2] if a[0] == 'str' and ' ' in a[1])
            for child in node:
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
    for quest in game.quests(chain):
        for invocation, kind in quest_scenes(quest):
            name = scene_name(invocation, quest.get('id', ''), kind)
            if name in functions:
                walk(functions[name][1])
    return lines


RECRUIT = re.compile(r'upsell_\d{4}_(\w+)recruit')


def recruit_offers(game: Game):
    """{guest chain: its recruit offer}: the one-quest chains that end a guest's story ("Do you have a place for me?";
    upsell_0004_beckettrecruit after upsell_0003_beckett), joined to it as a staging's "joins" would (HSS_SIDE_CONTENT_PLAN.md
    3, 2026-12-05)."""
    ids = [c.get('id', '') for c in game.chains()]
    guests = {re.sub(r'^upsell_\d{4}_', '', i): i for i in ids if i.startswith('upsell_') and not RECRUIT.fullmatch(i)}
    return {guests[m[1]]: i for i in ids if (m := RECRUIT.fullmatch(i)) and m[1] in guests}


def select(game: Game):
    """The episodes, in the config's order: [dict(chain, episode, first_run, runs)]. Each chain's episode number is its
    place in the config (stable); a rerun (RERUN_SHARE of the lines with an earlier chain) joins the chain it repeats,
    and of a set of runs the last is the episode, dated by the first (D1b); LEFT_OUT's and NOTICES' chains are left out, and so are
    chains a staging file "joins" to another (played in that one's episode), the side stories one plays as a "detour"
    (they play only there: owner, 2026-12-05, HSS_SIDE_CONTENT_PLAN.md §5 decision 5), and the guests' recruit offers."""
    chains = game.chains()
    number = {c.get('id'): i + 1 for i, c in enumerate(chains)}
    joined = set()
    for c in chains:
        staged = hss_staging.load(c.get('id', ''))
        joined.update(staged.get('joins') or ())
        joined.update(scene['detour']['chain'] for scene in (staged.get('scenes') or {}).values()
                      if (scene.get('detour') or {}).get('chain'))
    joined |= set(recruit_offers(game).values())
    lines, root, runs = {}, {}, defaultdict(list)
    for chain in chains:
        chain_id = chain.get('id', '')
        if (LEFT_OUT.fullmatch(chain_id) and chain_id != KEPT_TRIAL) or chain_id in joined or chain_id in NOTICES:
            continue
        try:
            mine = chain_lines(game, chain)
        except (TranslateError, lua_subset.LuaSyntaxError):
            mine = set()
        closest, best = None, 0
        for earlier, theirs in (lines.items() if chain_id not in DRAFT_CHAINS and not chain_id.startswith('edu_challenge_')
                                else ()):           # (a draft or an Extra Credit story: never a rerun)
            shared = len(mine & theirs)
            if shared > best:
                closest, best = earlier, shared
        lines[chain_id] = mine
        if mine and closest is not None and best >= RERUN_SHARE * min(len(mine), len(lines[closest])):
            root[chain_id] = root[closest]
        else:
            root[chain_id] = chain_id
        runs[root[chain_id]].append(chain_id)
    episodes = []
    for first, chain_ids in runs.items():
        chain_ids = sorted(chain_ids, key=lambda c: run_order(c, number[c]))
        last = chain_ids[-1]
        episodes.append(dict(chain=last, episode=number[last], first_run=chain_ids[0], runs=chain_ids))
    return sorted(episodes, key=lambda e: e['episode'])


def add_corrections(project, chain_id, folder):
    """The chain's Story Corrections (FOLDER/CHAIN.json, {text as written: corrected}), put in `project`; the texts it
    lists that the chain doesn't have, sorted (none without a folder or a file)."""
    path = Path(folder, f'{chain_id}.json') if folder else None
    if path is None or not path.exists():
        return []
    from exp_runtime.creator.features import correct_texts
    corrections = json.loads(path.read_text(encoding='utf-8'))
    for corrected in corrections.values():
        if latin(corrected) != corrected:       # (the story's own lines go through latin(); a correction is stored as written)
            raise TranslateError(f'{path.name}: a correction SHS fonts cannot draw as written: {corrected!r}')
    return sorted(correct_texts(project, corrections))


def census(game: Game, keys=None):
    """Every chain in the config through translate() (no art): (the chains that translate, {what stops the others: the
    chains it stops}), the stopping messages with their particulars (names, numbers) taken out so like ones group."""
    keys = keys if keys is not None else StoreKeys.load()
    done, stops = [], defaultdict(list)
    for chain in game.chains():
        chain_id = chain.get('id')
        try:
            translate(game, chain_id, art=False, keys=keys)
            done.append(chain_id)
        except (TranslateError, lua_subset.LuaSyntaxError) as error:
            message = re.sub(r"'[^']*'|\"[^\"]*\"|\d+", '#', str(error))[:110]
            stops[f'{type(error).__name__}: {message}'].append(chain_id)
    return done, dict(stops)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('command', choices=('report', 'build', 'census', 'keys', 'select', 'build-all'))
    parser.add_argument('chain', nargs='?')
    parser.add_argument('--apk', required=True, help='the extracted APK folder (assets/, lib/)')
    parser.add_argument('--out', help='build: the episode (.exp)')
    parser.add_argument('--project', help='build: also the creator project (.expproj)')
    parser.add_argument('--episode', type=int, default=1)
    parser.add_argument('--corrections', help="build, build-all: the folder of the chains' Story Corrections (CHAIN.json)")
    args = parser.parse_args(argv)
    if args.corrections and not Path(args.corrections).is_dir():
        parser.error(f'--corrections: no folder {args.corrections}')
    game = Game.open(args.apk)

    def corrected(project, chain_id):
        for text in add_corrections(project, chain_id, args.corrections):
            print(f'{chain_id}: a correction matches no line: {text[:70]!r}', file=sys.stderr)
    if args.command == 'keys':
        keys = StoreKeys.load()
        new = keys.add(scan(game))
        new += keys.add_generics(generics_named(game, keys))
        new += keys.add_pick_looks(typed_picks_made(game, keys))
        keys.save()
        print(f'{KEYS_FILE.name}: {new} new; {len(keys.flags)} flags, {len(keys.finished)} finished, '
              f'{len(keys.codes)} codes, {len(keys.partners)} partners, {len(keys.generics)} generic classmates, '
              f'{len(keys.pick_looks)} pick looks')
        return
    if args.command in ('select', 'build-all'):
        episodes = select(game)
        reruns = sum(len(e['runs']) - 1 for e in episodes)
        print(f'{len(episodes)} episodes of {len(game.chains())} chains ({reruns} reruns joined to their first run)')
        if args.command == 'select':
            for e in episodes:
                if len(e['runs']) > 1:
                    print(f'  {e["chain"]}: runs {e["runs"]}')
            return
        from exp_runtime.creator import compile_project
        if not args.out:
            parser.error('build-all needs --out FOLDER')
        folder = Path(args.out)
        folder.mkdir(parents=True, exist_ok=True)
        keys = StoreKeys.load()
        for e in episodes:
            project, report = translate(game, e['chain'], e['episode'], keys=keys)
            if lost := unknown_missing(e['chain'], report):
                raise TranslateError(f'{e["chain"]}: no script for {", ".join(lost)} (hss_missing.json lists the known ones)')
            if report['dropped']:
                print(f'{e["chain"]}: {len(report["dropped"])} tutorial notes left out')
            corrected(project, e['chain'])
            (folder / f'{e["episode"]:03d}_{e["chain"]}.exp').write_bytes(compile_project(project))
        print(f'wrote {len(episodes)} episodes to {folder}')
        return
    if args.command == 'census':
        done, stops = census(game)
        print(f'{len(done)} chains translate; {sum(len(c) for c in stops.values())} stop:')
        for message, chains in sorted(stops.items(), key=lambda item: -len(item[1])):
            print(f'  {len(chains):4} {message}  e.g. {chains[0]}')
        return
    if not args.chain:
        parser.error(f'{args.command} needs a chain')
    project, report = translate(game, args.chain, args.episode)
    print(f'{args.chain}: "{project.title}", {report}')
    if args.command == 'build':
        from exp_runtime.creator import compile_project, save_project
        if not args.out:
            parser.error('build needs --out')
        corrected(project, args.chain)
        data = compile_project(project)
        Path(args.out).write_bytes(data)
        print(f'wrote {args.out} ({len(data):,} bytes)')
        if args.project:
            save_project(project, args.project)
            print(f'wrote {args.project}')


if __name__ == '__main__':
    main()
