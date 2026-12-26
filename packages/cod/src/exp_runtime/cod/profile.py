"""Cause of Death asset layouts, normalized to the iOS 1.3.4 reference.

Free packages share a duplicate Volume One at 13 and English strings at 14.
The compact layout shifts later UI members by one; the reported multilingual
layout inserts four more string banks and shifts them by five. Bundle IDs do
not distinguish these layouts. See docs/COD.md for evidence and limits.
"""
from ..exp import ContentError
from .audio import music_cue as MUSIC_CUE
from .content import BUILTIN, extract_builtin
from .services import dispatch as DISPATCH
from .scene_transition import SceneTransition

STATE_TYPES = {'scene_transition': SceneTransition | None}
# The session runs the queued transition (fade_transition.FadeTransition, shared with SHS HD); the player draws it.
SCENE_TRANSITION = SceneTransition
# GameModel::fadeToGame 0000f9d8, app mode 103 at 000201d4/000250f4.
MENU_TRANSITION = 6

KEY = 'cod'
TITLE = 'Cause of Death'
SOURCES = 'Cause of Death IPA'
CATALOG_FILENAME = 'cod_options.sav'


def background_twin_map():
    """This fork's shipped map of CoD backgrounds that are SHS HD pictures (`hd_twin_map.py`, fingerprints only),
    which `hd_twins.build` turns into the CoD library's twin store from the player's own SHS HD files."""
    from . import hd_twin_map
    return hd_twin_map


def speaker_types():
    """This fork's speaker types for SHS HD's look in Cause of Death (`speaker_types.py`: picture fingerprints and the
    names of portrait-less speakers, owner-reviewed; CROSS_GAME_SKINS_PLAN.md S4)."""
    from . import speaker_types as table
    return table


def split_art_table():
    """This fork's shipped numbering of the art Split Packs shares between the sets' and collections' split episodes
    (`split_art_data.py`, numbers and digests only; split_art.py)."""
    from . import split_art_data
    return split_art_data


def split_packs():
    """The Volume sets and story collections Split Packs splits ({file name: pack_split.Pack}; split_table.py)."""
    from .split_table import PACKS
    return PACKS


# This fork: 1.4.7's store listing (Documents/mtxprods), imported beside the episodes for the episode info card.
STORE_FILENAME = 'mtxprods'


def read_store_listing(data):
    """`mtxprods` bytes -> the kept listing's JSON bytes (products only; store.py)."""
    from .store import read_store, store_bytes
    return store_bytes(read_store(data))
# Native loadOptions 00019098 / saveOptions 000195b4: five flag bytes and
# two s32 values precede the current entry; EOF follows the rename table.
CATALOG_LAYOUTS = {17: ((33, 0),)}
PAID_PROFILE = 'cod-ios-assets-v1'
FREE_PROFILE = 'cod-ios-free-assets-v1'
LOCALIZED_FREE_PROFILE = 'cod-ios-free-localized-assets-v1'
# shshd-runtime: Claire Hart, as a tag for its switches for now (owner, 2026-11-02); its translated episodes will take it too.
# The sequel, Secret in the Shadows (pack 31900, " (CH2)"; CLAIRE_HART_PLAN.md "Packs"), its own category and badge, in a
# deep violet for its night-time look beside Classic's green.
# (The sequel's CH2 is ch2's manifest's, ADDON_MANIFESTS below. CHC stays here: CH_Slim's switches take it too, and CH_Slim
# carries no manifest.)
LEGACY_GAMES = {'CHC': dict(badge='CH', color=(12, 84, 48), category='Claire Hart')}
# shshd-runtime: the optional addon of Claire Hart's sharper originals of CoD's portraits, and the resource holding its map
# and the rest of its contents (tools/translate/chslim.py). A complete Claire Hart addon will supersede it.
PORTRAIT_ADDON = ('chslim', 28000)
# shshd-runtime: translated packs whose narration shows the narrator's portrait (presentation narration_portrait): Claire
# Hart Classic draws Claire (or an `_Event` alias's face) beside its narration (CLAIRE_HART_PLAN.md, decision E).
TRANSLATED_NARRATION_PORTRAITS = {}       # (Claire Hart's both: ADDON_MANIFESTS; the sequel's from its `narrator` field)
# shshd-runtime: the presentation members (resource 3, presentation.MEMBERS) a CoD episode may declare for itself: the
# narrator's portrait, a Creator setting (owner, 2026-11-19); and its primary add-on, its extras' aliases and its asking for the
# translated mini-games, as an SHS episode made in the Creator declares them (Claire Hart plan Stage 6, owner 2026-11-24).
# SHS's profile accepts every member (True).
PRESENTATION_RECORD = ('narration_portrait', 'addons', 'aliases', 'minigames', 'journal',    # (journal: its quest nodes')
                       'choice_loops')                  # (Choice Hints' retry loops, CHOICE_HINTS_PLAN.md W4)
# shshd-runtime: the primary add-on an episode made in the Creator may name, and the translated pack whose settings it then
# takes (content.feature_pack; shs/profile.py's, CREATOR_ADDONS_PLAN.md): Claire Hart Classic's `chc` brings pack 31500's,
# its dialogue skin with Claire Hart Cases, narrator portraits, Dim Backdrops, the green beside the scene, its looks, its
# scenes' slices (whole with 4:3 Layout) and its title look and tune on Auto.
ADDON_FEATURE_PACKS = {}                  # (chc -> 31500, ch2 -> 31900: their manifests' `primary`, ADDON_MANIFESTS)
# shshd-runtime: translated packs whose backdrops the player darkens as it draws them, to n/255, while the shared Dim
# Backdrops switch is on: Claire Hart Classic's 110 (its backdrop node's colour; the sequel's 102 comes with pack 31900).
# The add-on keeps them at full brightness (CLAIRE_HART_PLAN.md, decision F).
TRANSLATED_BACKDROP_DIM = {}              # (31500: 110, 31900: 102: ADDON_MANIFESTS)
# shshd-runtime: translated packs whose story-object pictures (service 225) are Secret in the Shadows' one photo, shown with
# the next line and gone as the line after starts, a new one replacing it (CLAIRE_HART_PLAN.md P; engine.story_photo_for_line),
# not Classic's row along the dialogue box.
STORY_OBJECT_PHOTO = ()                   # (31900: ADDON_MANIFESTS)
# shshd-runtime: where the "Use Translated Mini-Games" switch changes something (pack -> its episodes, or None for all):
# Claire Hart Classic's cases, whose rounds are played for real with chcrounds, else told as a line (Stage 3).
TRANSLATED_MINIGAMES = {}                 # (31500: ADDON_MANIFESTS)
# shshd-runtime: a translated pack's looks (CoD draws one as 5 consecutive IDs, an expression each) taken from an add-on that
# holds each picture once: pack -> (the add-on, its spec resource, the first ID). Look n's expression e is ID first + 5n + e,
# the picture the spec's `looks`[n][e] names (content.EpisodeResources._look_bank; CLAIRE_HART_PLAN.md, look banks (a)).
LOOK_BANKS = {}                           # (31500 chc, 31900 ch2: spec 26998, first ID 30000; ADDON_MANIFESTS)
# shshd-runtime (owner, 2026-12-02; V120_PLAN.md I3): a pack whose journal opens as its game's notebook
# (desktop_case_notebook.py): pack -> (the add-on, its notebook spec). An older add-on without the spec keeps the journal's
# pages.
NOTEBOOKS = {31900: ('ch2', 29300)}
# shshd-runtime: a translated pack whose 4:3 scenes show as a 3:4 slice that fills the frame (Claire Hart decision M, A):
# pack -> (the add-on, its spec resource, whose `scenes` give each slice), the episode's own resource 7 first
# (content.EpisodeResources.backdrop_slice, backdrop_slices.py).
BACKDROP_SLICES = {}                      # (chc, ch2: spec 26998; ADDON_MANIFESTS)
# shshd-runtime: translated packs whose title cards show a part's title over its case's, so the picker's preview, a photo of
# the first card, swaps them back: the case on top (Claire Hart; episode_thumbnails.capture_title_card).
PREVIEW_CASE_TITLE = ()                   # (31500, 31900: ADDON_MANIFESTS)
# shshd-runtime: a translated pack's own picture for the whole frame, under its backdrops (desktop._frame_backdrop): Claire
# Hart's 4:3 scenes leave bands in CoD's 3:4 frame, which take chslim's green backdrop (28001, kept in chc).
TRANSLATED_FRAME_BACKDROP = {}            # (31500: 28001, 31900: 26999, the sequel's violet; ADDON_MANIFESTS)
# shshd-runtime: the Backdrop choice beside the frame (owner, 2026-11-25; menu.CH_BACKDROPS): Classic's is PORTRAIT_ADDON's
# map's `backdrop` (chslim's green, kept in chc); the others an add-on's picture: (add-on, resource).
SIDE_BACKDROPS = {}                       # ('shadows': ch2's 26999, ADDON_MANIFESTS)
# shshd-runtime: Add-Ons' Title Screen Look for CoD (as shs/profile.py's; owner, 2026-11-19): Claire Hart's Play Now screen
# (its forest, and Claire and Paul over the gem banner) from chc's spec at 26960 (title_look.py), drawn in place of CoD's
# painting behind the same buttons (desktop_cod_main). Auto follows the case last played. Secret in the Shadows' (owner,
# 2026-11-25) from ch2's revision 3: its episode select's violet backdrop, and its loading picture's cast and logo.
TITLE_LOOKS, TITLE_LOOK_PACKS = {}, {}    # (chc's and ch2's spec 26960: ADDON_MANIFESTS)
# ...and its Title Screen Music: the 13 s Claire_Hart_Main_Jingle, which Classic's episode select plays once
# (playsoundonload.js: `Main_Jingle`, loop false), as an MP3 at chc's 26990, played once in place of MENU_MUSIC. The sequel
# ships the same file byte for byte; ch2 carries its own copy at 26990, for a library with the sequel alone.
TITLE_MUSIC, TITLE_MUSIC_PACKS = {}, {}   # (chc's and ch2's 26990: ADDON_MANIFESTS)
# shshd-runtime: Add-Ons' Story UI (owner, 2026-11-19 as Claire Hart Dialogue; CLAIRE_HART_PLAN.md Stage 0 and S2b): CoD's
# dialogue, choices, windows and pause menu in a Claire Hart game's dress, each game's own (owner, 2026-11-24): the choice ->
# (the add-on, its skin spec, the packs it is that game's for, its fonts' name prefix: vector_text.skin_font). Auto gives each
# pack its own game's skin, CoD's own episodes and menus CoD's look; a skin chosen by name is every episode's and the menus'
# (content.skin_entry). The specs and art: tools/translate/ch_dialogue_skin.py (Classic's), ch2_dialogue_skin.py (the sequel's).
DIALOGUE_SKINS = {}                       # ('classic': chc's 29100, CHRomic; 'shadows': ch2's, CH2Roboto: ADDON_MANIFESTS)
# shshd-runtime: the Claire Hart games' air dates (Now Airing, opened as their add-on games; owner, 2026-11-28): pack ->
# {episode: ISO date}. Researched on BadgeHungry's release posts (reference/Other Games/docs/CLAIRE_HART_DATES.md,
# claire_hart_dates.json): Classic's are the original Soul Searcher releases, 2011-10-27 to 2018-04-11 (it came back
# whole as Classic on 2019-01-31); a case is dated by its first part. Case 19 and Mother's Day Special II (positions
# 25, 26) have none yet. The sequel's halves take their own part's date where it came out on another day.
TRANSLATED_AIR_DATES = {
    31500: {10: '2011-10-27', 20: '2011-10-27', 30: '2011-12-06', 40: '2011-12-20', 50: '2012-01-10',
            60: '2012-02-07', 70: '2012-02-28', 80: '2012-03-13', 90: '2012-03-27', 100: '2012-05-08',
            110: '2012-05-22', 120: '2012-07-03', 130: '2012-07-31', 140: '2012-08-14', 150: '2012-09-11',
            160: '2012-10-23', 170: '2012-11-06', 180: '2012-12-04', 190: '2012-12-18', 200: '2013-01-08',
            210: '2013-02-12', 220: '2013-02-12', 230: '2013-03-12', 240: '2013-04-02', 270: '2013-06-04',
            280: '2013-07-02', 290: '2013-07-02', 300: '2013-08-06', 310: '2013-09-03', 320: '2013-10-08',
            330: '2013-11-05', 340: '2013-12-03', 350: '2013-12-16', 360: '2013-12-17', 370: '2014-02-04',
            380: '2014-02-10', 390: '2014-03-03', 400: '2014-04-07', 410: '2014-05-05', 420: '2014-06-02',
            430: '2014-06-23', 440: '2014-07-07', 450: '2014-08-04', 460: '2014-08-25', 470: '2014-09-01',
            480: '2014-09-15', 490: '2014-10-20', 500: '2014-11-03', 510: '2014-11-17', 520: '2014-12-01',
            530: '2014-12-22', 540: '2015-01-05', 550: '2015-02-04', 560: '2015-02-11', 570: '2015-03-04',
            580: '2015-03-11', 590: '2015-04-01', 600: '2015-04-08', 610: '2015-05-06', 620: '2015-06-03',
            630: '2015-07-01', 640: '2015-07-08', 650: '2015-08-05', 660: '2015-09-02', 670: '2015-09-23',
            680: '2015-10-07', 690: '2015-11-04', 700: '2015-12-02', 710: '2015-12-23', 720: '2016-01-06',
            730: '2016-02-03', 740: '2016-03-02', 750: '2016-03-30', 760: '2016-04-20', 770: '2016-05-04',
            780: '2016-05-25', 790: '2016-06-15', 800: '2016-07-20', 810: '2016-08-03', 820: '2016-08-24',
            830: '2016-09-21', 840: '2016-10-26', 850: '2016-10-05', 860: '2016-12-07', 870: '2016-12-21',
            880: '2017-01-04', 890: '2017-02-01', 900: '2017-03-01', 910: '2017-04-05', 920: '2017-04-19',
            930: '2017-05-03', 940: '2017-06-07', 950: '2017-07-05', 960: '2017-07-19', 970: '2017-08-02',
            980: '2017-09-06', 990: '2017-10-04', 1000: '2017-10-25', 1010: '2017-11-01', 1020: '2017-11-22',
            1030: '2017-12-20', 1040: '2018-01-03', 1050: '2018-02-07', 1060: '2018-02-14', 1070: '2018-04-11'},
    31900: {10: '2018-04-04', 20: '2018-04-25', 30: '2018-05-16', 40: '2018-06-13', 50: '2018-07-18',
            60: '2018-07-25', 70: '2018-08-22', 80: '2018-10-03', 90: '2018-10-24', 100: '2018-10-31',
            110: '2018-11-28', 120: '2018-12-26', 130: '2019-02-13', 140: '2019-02-19', 150: '2019-03-20',
            160: '2019-06-19', 170: '2019-06-19', 180: '2019-09-11', 185: '2019-09-11', 190: '2019-09-11',
            200: '2019-12-18', 210: '2019-12-18', 215: '2019-12-18', 220: '2020-03-11', 230: '2020-03-11',
            235: '2020-03-11', 240: '2020-06-17', 250: '2020-06-17', 260: '2020-06-17', 270: '2020-12-16',
            280: '2020-12-16', 285: '2020-12-16', 290: '2021-02-08', 300: '2021-06-16', 303: '2021-06-16',
            310: '2021-09-22', 320: '2021-09-22', 330: '2021-12-17', 340: '2022-05-31', 350: '2022-05-31',
            360: '2022-10-18', 370: '2022-10-18', 380: '2022-11-15', 390: '2022-11-15', 400: '2023-03-14',
            410: '2023-03-14', 420: '2023-07-11', 430: '2023-07-11', 440: '2023-09-26', 443: '2023-09-26',
            450: '2023-09-26', 460: '2024-01-16', 470: '2024-01-16', 480: '2024-03-14', 490: '2024-03-14',
            500: '2024-06-18', 503: '2024-06-18', 510: '2024-06-18'}}
# shshd-runtime (V120_PLAN.md C1; owner, 2026-11-28): Claire Hart's two games declared as add-on manifests (addon_features:
# the format a user-made add-on carries), in place of rows in the tables above. They take part in the tables always, as the
# rows did (addon_features.game_table); a later revision of either add-on may carry its own manifest, which then wins. What stays in
# code: the CHC tag (CH_Slim's too), Classic's Backdrop (CH_Slim's map), the rounds (chcrounds and ch2rounds have their own
# round screens), the CH switches and 4:3 Layout.
ADDON_MANIFESTS = {
    'chc': {'version': 1, 'game': 'cod', 'pack': 31500, 'primary': True, 'narration_portraits': True,
            'backdrop_dim': 110, 'case_titles': True, 'minigames': True,
            'look_banks': {'spec': 26998, 'base': 30000}, 'backdrop_slices': {'spec': 26998},
            'frame_backdrop': 28001, 'frame_backdrop_fills': False,
            'title_look': {'key': 'chc', 'name': 'Claire Hart Classic', 'spec': 26960},
            'title_music': {'key': 'chc', 'name': 'Claire Hart Classic', 'resource': 26990},
            'skin': {'key': 'classic', 'name': 'Claire Hart Classic', 'spec': 29100, 'font_prefix': 'CHRomic'}},
    'ch2': {'version': 1, 'game': 'cod', 'pack': 31900, 'primary': True, 'narration_portraits': True,
            'tag': {'code': 'CH2', 'badge': 'CH2', 'colour': [78, 40, 120],
                    'category': 'Claire Hart: Secret in the Shadows'},
            # (minigames: its rounds already ask Use Translated Mini-Games, claire2_round; the switch was missing from its
            # Options, V120_PLAN.md H2)
            'backdrop_dim': 102, 'story_photo': True, 'case_titles': True, 'minigames': True,
            'look_banks': {'spec': 26998, 'base': 30000}, 'backdrop_slices': {'spec': 26998},
            'frame_backdrop': 26999, 'frame_backdrop_fills': False,
            'side_backdrop': {'key': 'shadows', 'name': 'Secret in the Shadows', 'resource': 26999},
            'title_look': {'key': 'ch2', 'name': 'Secret in the Shadows', 'spec': 26960},
            'title_music': {'key': 'ch2', 'name': 'Secret in the Shadows', 'resource': 26990},
            'skin': {'key': 'shadows', 'name': 'Secret in the Shadows', 'spec': 29100, 'font_prefix': 'CH2Roboto'}}}
UI_SHIFTS = {PAID_PROFILE: 0, FREE_PROFILE: 1, LOCALIZED_FREE_PROFILE: 5}
PROFILES = dict.fromkeys(UI_SHIFTS, 'ipa')
# Reference UI members. Character/background/audio banks retain their IDs.
SHIFTED_UI = range(14, 298)

# `com.ea.causeofdeathfree.bv` is the free edition (1.4.7, LOCALIZED_FREE_PROFILE). This fork's
# assets.logical_members re-keys a library's members by content, the same mapping as translate_members, so a
# 1.4.7 library imported before v0.6.1 (recorded as PAID_PROFILE) still opens.
BUNDLE_PATTERN = r'com\.ea\.causeofdeath(?:free)?(?:\.[A-Za-z0-9-]+)*'
# Explicit compatibility exceptions for observed out-of-range script defaults.
# Native setReturnValue reads outside the mapping; it does not define a result.
# Preserve these sentinels instead of guessing heap contents. See docs/COD.md.
CHOICE_TIMEOUT_FALLBACKS = frozenset((-1, 1000))


def in_game_banner(library) -> bool:
    """Whether the library is the free edition, whose layout leaves room for its in-game ad banner.

    1.4.7 reads `SHSEngine::g_bEnableInGameBanner` (zero-filled, set at run time by the ad code) in the SHSUIDialog
    constructor (0003c27c: narrator anchor y 135 instead of 120), GameModel::init (00012964: the schedule caption's
    y, +0x1c20, 55 instead of 10) and SHSUIChapterScreen::initChapterScreen (00040720). No banner is drawn here, but
    the owner's 1.4.7 device shows the shifted layout (IMG_0309: the narrator box 15 units lower than 1.3.4 puts it),
    so a free-edition library keeps it. 1.3.4 has no banner and no flag."""
    app = getattr(library, 'manifest', {}).get('ipa', {}).get('app', {})
    return str(app.get('CFBundleIdentifier', '')).startswith('com.ea.causeofdeathfree')


NAME_FONT = ('VerdanaBoldItalic', 291)
# SHSEngine::initFonts 000234da..000237ee; normal/gray/default dialogue
# uses black body text and dark-red names. Theme 2 retains its rose color.
DIALOGUE_COLORS = {1: (0, 0, 0), 2: (180, 78, 78), 3: (0, 0, 0), -1: (0, 0, 0)}
# initFonts (1.3.4 armv7 00025e68), case 7. Narration is CSFont +0xe254, TrebuchetMS-Italic 16 black, switching on '`'
# to +0xfa74 (the same face in 0xffb46d1a, stroke 0.6). Body text switches only on '`' (CSFont::handleSwitchChar
# 00004b54 toggles the base font's own switch characters; a ';' in body text is an ordinary character): theme 1's
# +0x142d4 goes to +0x15af4, red 0xfffe3535 italic; theme 2's +0x1d394 (rose) to +0x1ebb4, blue 0xff2968dd; the gray
# and default sets (+0x26454, +0x2f514) to black (+0x27c74 at 0002669e, +0x30d34 at 000267fc: fill 0xff000000). The
# switch face is TrebuchetMS-Italic (+0x1ec) with stroke 0.5: the switch font's own colour, except gray and default,
# whose stroke is red 0xfffe3535 (exp-runtime reads that stroke as their colour; the fill is black). EMPHASIS_FONTS
# names the switch font per dialogue theme (vector_text.cod_emphasis_font draws it): the italic face at 16 points with
# that 0.5-point edge, in the fill's colour or, for gray and default, red. Narration's switch font (+0xfa74) is the
# narration face itself with a 0.6-point edge in its own colour.
EMPHASIS_FONTS = {1: 'TrebuchetMS_Italic16Emphasis', 2: 'TrebuchetMS_Italic16Emphasis',
                  -1: 'TrebuchetMS_Italic16EmphasisRedEdge'}
NARRATION_EMPHASIS_FONT = 'TrebuchetMS_Italic16NarrationEmphasis'
NARRATION_COLORS = ((0, 0, 0), (180, 109, 26))
IOS_DIALOGUE_COLORS = DIALOGUE_COLORS
BODY_MARKERS = ('`', {1: (254, 53, 53), 2: (41, 104, 221), 3: (0, 0, 0), -1: (0, 0, 0)})
NAME_COLORS = {'PajamaHip24': (0, 0, 0), 'PajamaHip26': (139, 0, 0),
               'PajamaHip266': (180, 78, 78), 'PajamaHipG26': (139, 0, 0),
               'PajamaHipY26': (139, 0, 0), 'PajamaHipS26': (0, 0, 0),
               'PajamaHipS26Normal': (240, 81, 60), 'PajamaHipS26Rose': (180, 78, 78)}
# updateFonts 000355e4 selects the letter-effect fonts by dialogue theme.
# Keep these colors separate from the shared notice geometry/animation.
NOTICE_FONTS = {1: 'PajamaHipS26Normal', 2: 'PajamaHipS26Rose'}
MUSIC_RANGE = range(8201, 8210)
# CoD doSoundManagerTransition (00022b04), splashScreenFlewIn (00014c0c).
MENU_MUSIC = 8209
MINIGAME_MUSIC = 8208           # shshd-runtime: what most stories play under their word quizzes
DEFAULT_EPISODE = (101, 1)
RELATIONSHIP_ASSETS = (3000, 3001, 3002)
RELATIONSHIP_FLASH = {3000: 3003, 3001: 3005, 3002: 3007}
RELATIONSHIP_LOSS = {3000: 3004, 3001: 3006, 3002: 3008}
# SHSEngine::buttonPressed 000249d0 and SHSWidgetMenu::buttonPressed 0003fd60.
CLICK_SOUND = 8005
# SHSUIMenu::handleMenuSelection 000395ac; zero score delta is silent.
WORD_CHOICE_SOUNDS = {1: 8003, -1: 8004}
# SHSEngine::buttonPressed pause branch (00024d86).
PAUSE_SOUND = 8006
# CoD 1.4.7's Options (ui_sound.py): the click for all three -- switching Sound on (setSoundEnabled 0001f4e4, the
# other effects stopped), the Sound FX slider (getToggleSoundID 0001971c) and the Music slider (sliderChanged
# 00043888, at its own volume).
SOUND_ON_SOUND = 8005
SOUND_SLIDER_SOUND = 8005
MUSIC_SLIDER_SOUND = 8005
# A timed incremental choice (services 2-4) whose timeout selection is -1, "no option" (Volume 7's "Let go." /
# "Hang on."): SHSUIMenu::tick (0003f12c) takes the timeout selection, and setReturnValue (0003e994) returns
# mapping[-1], the short at +0x98 just before the table at +0x9a. Only loadElement (0003ed88) writes that slot, and
# each service-2 menu is a new operator-new allocation, so it holds the allocation's initial memory: zero, the
# fresh-heap value (a reused menu-sized block keeps the same untouched slot). Not guaranteed natively; the scripts
# seen test the result against the options' values, so any non-option value takes the same branch.
TIMEOUT_NO_OPTION_RESULT = 0
# A timeout selection past the options (only Volume 2 script 25011's number puzzle: 1000 with values 0-3) reads
# mapping[1000], far past the 0x114-byte menu: undefined heap memory. Adaptation, owner's choice (2026-10-08): return
# the selection unmapped, which matches no option, so the script's wrong-answer branch plays -- what players would
# almost always have seen. The owner will compare it on device.
TIMEOUT_PAST_OPTIONS_UNMAPPED = True
# CoD's authoring tool stored U+2019 (right single quote) truncated to 0x19: "You're", "I'll", "couples'" in Volumes 6,
# 7 and 8. The device has no glyph for it and draws the font's missing-glyph box (IMG_0512 / IMG_0513, Volume 6
# Chapter Three). Adaptation, owner's choice (2026-10-14): show the apostrophe the line means. Display only
# (engine.substitute); scripts keep the byte. 0x09 (a truncated thin space) already lays out as a space. U+2018 as
# 0x18 has not been seen in CoD but is mapped as in SHS (shs/profile.py).
DISPLAY_CHARACTERS = {'\x18': "'", '\x19': "'"}
# Service 71 builds the quiz with SHSUIMenu::initActionMenu (dispatcher case 0x47, 1.3.4 armv7 00038f5a table):
# the iOS action menu SHS HD ported as WordGame.hd -- setFlyDurations(0.3, 0.5) (0004003e), the 0.7 s flyOnFinished
# timer (0003fed8, literal 0003ff40), skip-input 400.0 and tick 0.2 (00040ab8 / 00040aac), arc4random deal with 20
# swaps (resetActionMenu 0003fb60). Its answer sounds differ: handleMenuSelection (0003ea4e) plays 8003 for a
# positive weight, 8004 for a negative one, nothing for zero.
IOS_ACTION_MENU = True
WORD_GAME_SOUNDS = (8003, 8004)
# Service 78 creates UI type 5, SHSUIPortraitSelect (createUIElement 00037e5c): the same swap-to-front model, returning
# the front portrait's original index (setReturnValue 0004f840). touchesEnded (0004fe00) plays 8005, CoD's click, for
# both a swap and the confirm button; tapping the front portrait is silent.
PICKER_SOUNDS = (8005, 8005)
# Score notices (service 88) are SHS HD's letter effect (`SHSUIDialog::startLetterEffectAnimation`, 1.4.7
# 00038d84: the same timings), not Android's typed notice: dialogue_notice.COD_NOTICE.
LETTER_NOTICE = True
# CoD scripts use these cues for positive/negative choice feedback, including
# lethal branches without a score notice (Volume 2's opening fight). These
# are distinct from both SHS's quiz cues and CoD's timed-word sounds above.
CHOICE_FEEDBACK_SOUNDS = {8002: 1, 8001: -1}


def profile_for(read):
    """Select the one layout whose complete required asset bank validates.

    Import and reopen use payload validation rather than bundle suffixes.
    Keep the compact-free profile ID readable for existing libraries.
    """
    from .assets import validate_assets

    matches, failures = [], []
    for profile in PROFILES:
        try:
            validate_assets(lambda resource: read(base_resource(profile, resource)))
        except ContentError as error:
            failures.append(f'{profile}: {error}')
        else:
            matches.append(profile)
    if len(matches) > 1:
        raise ContentError('Ambiguous CoD asset layout: multiple resource banks validate')
    if not matches:
        raise ContentError('Unsupported CoD asset layout; ' + '; '.join(failures))
    return matches[0]


def base_resource(profile, resource):
    """The package member number holding reference resource ``resource``."""
    shift = UI_SHIFTS[profile]
    if shift and resource == 13:
        return 14  # English precedes any other language banks.
    if resource in SHIFTED_UI:
        return resource + shift
    return resource


def translate_members(profile, members):
    """Re-key a package's numeric members by reference resource ID."""
    if profile == PAID_PROFILE:
        return members
    aliases = {base_resource(profile, resource): resource for resource in (13, *SHIFTED_UI)}
    omitted = {13, *range(15, 19)} if profile == LOCALIZED_FREE_PROFILE else {13}
    translated = {}
    for number, member in members.items():
        if number not in omitted:
            translated[aliases.get(number, number)] = member
    return translated
