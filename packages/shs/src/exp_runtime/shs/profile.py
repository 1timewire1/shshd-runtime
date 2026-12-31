"""Surviving High School content and host-service profile."""
from .audio import music_cue as MUSIC_CUE
from .content import BUILTIN, extract_builtin, _inspect_apk as inspect_apk
from .services import dispatch as DISPATCH
from .audio import IOS_DOWNLOADED_MUSIC as DOWNLOADED_MUSIC
from .football import Football
from .word_grid import WordGrid
from .scene_transition import SceneTransition
from ..fade_transition import FadeTransition

STATE_TYPES = {'word_grid': WordGrid | None, 'football': Football | None,
               'scene_transition': SceneTransition | FadeTransition | None}
# Android's transition is a nonvisual callback boundary (scene_transition.py). With the HD (iPad) bundle the session runs
# SHS HD's own SHSFadeLayer blinds and fade (fade_transition.FadeTransition, the same code as CoD's).
SCENE_TRANSITION = SceneTransition
HD_SCENE_TRANSITION = FadeTransition
MENU_TRANSITION = 0

KEY = 'shs'
TITLE = 'Surviving High School'
SOURCES = 'SHS Android 1.0.9 APK or SHS IPA'
CATALOG_FILENAME = 'shs_options.sav'
# This fork: a file of episode descriptions in the form of CoD's store listing (store_listing.py, docs/SHS_STORE.md): the wiki's,
# in place of the app's own (episode_descriptions.py). Its own name, so that it can lie beside CoD's, and its own key in
# library.json: v1.2.2 refuses a library of SHS's with a `store`.
STORE_FILENAME = 'shs_mtxprods'
STORE_KEY = 'descriptions'


def read_store_listing(data):
    """`shs_mtxprods` bytes -> the kept listing's JSON bytes."""
    from ..store_listing import read_store, store_bytes
    return store_bytes(read_store(data, 'file of Surviving High School descriptions (shs_mtxprods)'))


def twin_map():
    """This fork's shipped HD twin map (`hd_twin_map.py`, fingerprints only), which `hd_twins.build_from_map` turns
    into a library's twin store from the player's own HD episodes."""
    from . import hd_twin_map
    return hd_twin_map


def split_art_table():
    """This fork's shipped numbering of the art Split Packs shares between the seasons' and side packs' split episodes
    (`split_art_data.py`, numbers and digests only; split_art.py)."""
    from . import split_art_data
    return split_art_data
# Legacy and Android envelopes: (current-entry offset, trailing flag count).
CATALOG_LAYOUTS = {version: ((32, version - 16), (36, version - 16)) for version in (16, 17, 18)}
PROFILES = {'shs-android-1.0.9': 'apk', 'shs-ios-assets-v1': 'ipa'}
# `com.ea.shslite.row` is the free edition of the same app (1.4.2, build 1.4.3.53): its res_generated passes the
# full ios_assets contract and it ships the same three bundled stories (shshd-runtime).
BUNDLE_PATTERN = r'com\.ea\.shs(?:lite)?(?:\.[A-Za-z0-9-]+)*'
NAME_FONT = ('PajamaHip', 505)
# Android 000a92f4 scales this location's X axis only. Alignment still uses
# unscaled content width (0007b790 -> CCNode::getContentSize 0013b5b8).
BACKGROUND_SCALE_X = {1013: 1.01}
DIALOGUE_COLORS = {1: (41, 104, 221), 2: (180, 78, 78), 3: (108, 108, 108), -1: (223, 163, 52)}
IOS_DIALOGUE_COLORS = {1: (41, 104, 221), 2: (180, 78, 78), 3: (137, 137, 137), -1: (180, 109, 26)}
NARRATION_COLORS = (223, 163, 52), (125, 67, 0)
# HD's initFonts (1.4.38 0002af38): narration is +0xe274, TrebuchetMS-Italic in 0xffb46d1a, switching on '`' to +0xfa90, the
# same face and colour with a stroke of 1.2 at its 32 (0.6 at 16 points). Bold, then, not the Android build's darker colour.
NARRATION_EMPHASIS_FONT = 'TrebuchetMS_Italic16NarrationEmphasis'
NAME_COLORS = {'PajamaHip24': (41, 104, 221), 'PajamaHip26': (41, 104, 221),
               'PajamaHip266': (180, 78, 78), 'PajamaHipG26': (137, 137, 137),
               'PajamaHipY26': (180, 109, 26), 'PajamaHipS26': (254, 53, 0)}
NOTICE_FONTS = {}
MUSIC_RANGE = range(8201, 8233)
# SHS iOS doSoundManagerTransition (0003b44c), splashScreenFlewIn (0002adb0).
MENU_MUSIC = 8215
MINIGAME_MUSIC = 8201           # shshd-runtime: what most stories play under their word grids, quizzes and SHS '11's games
DEFAULT_EPISODE = (5, 9)
RELATIONSHIP_ASSETS = (3010, 3011, 3012)
RELATIONSHIP_FLASH = {3010: 3013, 3011: 3015, 3012: 3017}
RELATIONSHIP_LOSS = {3010: 3014, 3011: 3016, 3012: 3018}
CLICK_SOUND = 8010
# SHSUIMenu::handleMenuSelection: Android 000afee8, iOS 00084600.
WORD_CHOICE_SOUNDS = {1: 8001, -1: 8002}
# SHSEngine::buttonPressed pause branch (iOS 00051214).
PAUSE_SOUND = 8011
# -[SHSViewController toggleDTZ] (0004d0dc): every toggle of the tree zoom tab (desktop_tree_zoom.py).
TREE_ZOOM_SOUND = 8017
# SHS HD's Options (ui_sound.py): switching Sound on plays 0x1f44 with the other effects stopped
# (SHSEngine::setSoundEnabled 00022280, from SHSWidgetMenu::buttonPressed tag 11); the Sound FX slider previews
# getToggleSoundID (0001ae18, 0x1f47) and the Music slider 0x1f49 at its own volume (sliderChanged 0004f1cc).
SOUND_ON_SOUND = 8004
SOUND_SLIDER_SOUND = 8007
MUSIC_SLIDER_SOUND = 8009
# Original quiz scripts dispatch these through service 79 for correct/wrong
# feedback (Football Star's shared classroom routine also covers finals).
# They are fixed SHS base-bank IDs, not episode counters or text heuristics.
CHOICE_FEEDBACK_SOUNDS = {8007: 1, 8003: -1}
# shshd-runtime: episodes translated from SHS: New Rules (tools/translate, pack 31300) keep New Rules' own right/wrong
# jingles, its music tracks 13 and 1, which the smartphone versions replaced with 8007/8003 at the same beats (~590
# each across the 45 paired stories). They play as episode sound effects (service 79; music, 80, in translations made
# before 2026-10-25) at the translator's MUSIC_BASE (26980) + track, so for that pack those requests are answer
# feedback too. Pack -> {resource ID: feedback}. SHS '11's (31600, tools/translate shs11_story.CUE_TRACKS) are its tracks 0
# and 2, at the beats of 8007 and 8003 too.
# The X360 prototype's (31400, owner 2026-11-27, CHOICE_HINTS_PLAN.md W6) are its reaction sounds (tools/translate
# x360.EFFECT_SOUNDS): the heart's chimes a gain, the angry spark's and the sweat's a loss; and (owner, 2026-11-28) its
# objective sound a gain (x360.OBJECTIVE_SOUND, only as an objective is checked off) and its fail sting a loss
# (x360.FAIL_SOUND: `generic/disaster` after Nicole's two answers that go badly, the record scratch, a missed speed diss). Surviving Hollywood's (31700) are
# the demo's success and fail tones, cues 3010 and 3006 (shw_full.SOUND_CUES, played as sounds at shw.MUSIC_BASE + cue - 3000).
TRANSLATED_FEEDBACK_MUSIC = {31300: {26980 + 13: 1, 26980 + 1: -1}, 31600: {26980: 1, 26980 + 2: -1},
                             **{pack: {26900 + 11: 1, 26900 + 1: -1} for pack in (31000, 31100, 31200)},
                             31400: {26985: 1, 26986: -1, 26987: -1, 26988: 1, 26982: -1}, 31700: {26910: 1, 26906: -1}}
# shshd-runtime (W6): a translated pack's stats for Choice Hints: owner-0 key -> weight, its change times the weight counting
# as better (+) or worse (-), weighed against each other where a choice moves both (choice_hints.observe_effects). Surviving
# Hollywood's money, looks, body and stress (tools/translate shw_full.GLOBAL_BASE + 0..3): stress going up is worse, and
# money counts $5 as one stat point (its changes are $3-$50 where the stats' are 1-7). And (owner, 2026-11-28) the times
# you turned Tony down (globals 84 + 86) and ignored Mike (83 + 85), each one point worse: the epilogue's verdicts on them
# (script 11003: 0-2 great, 3-5 lukewarm, 6+ bad). Bedtime moves 83/84 into 85/86, which counts as no change.
TRANSLATED_STAT_HINTS = {31700: {32000: 0.2, 32001: 1, 32002: 1, 32003: -1, 32083: -1, 32084: -1, 32085: -1, 32086: -1},
                         # BREW's player traits that its stories' outcomes follow (CHOICE_HINTS_PLAN.md, Fall '06 analysis;
                         # owner 2026-11-27, the narrow P2): 402 brains (the grades), 401 athletic (the football). The other
                         # four (403-406) have no better direction the game shows.
                         **{pack: {401: 1, 402: 1} for pack in (31000, 31100, 31200)}}
# shshd-runtime: keys that count toward one stat for Choice Hints (choice_hints._stat_groups): Surviving Hollywood keeps the
# times you ignored Mike in 83 and 85 (bedtime moves counts from the first to the second), Tony's in 84 and 86.
TRANSLATED_STAT_GROUPS = {31700: {32085: 32083, 32086: 32084}}
# shshd-runtime: packs whose turns have a price every option pays, tone and all (choice_hints._shared_costs): Surviving
# Hollywood's map, where every trip costs a point of stress and plays the fail tone.
TRANSLATED_SHARED_COSTS = (31700,)
# shshd-runtime: packs whose right/wrong tones can be a scene's beat that every answer plays (choice_hints._shared_tones):
# the X360 prototype, whose fail sting is also its record scratch (owner, 2026-11-28).
TRANSLATED_SHARED_TONES = (31400,)
# shshd-runtime: notices a translated pack shows that are no consequence of a choice (choice_hints.observe_effects, as a
# full-match pattern): High School Story's quest-complete notices ("The Heist: complete!", tools/translate hss.py), which
# made whichever answer reached its quest's end before the next question look like a track (H6, 2026-12-01).
TRANSLATED_QUIET_NOTICES = {31650: r'.+: complete!|Quest complete!|Date complete!'}
# shshd-runtime (P1): a translated pack's own relationship key, read by Choice Hints in place of 407: BREW's 0-100 value
# (tools/translate brew.RELATIONSHIP_BREW), whose 407 only moves across the icons' bands (20, 30, 40, 66, 76).
TRANSLATED_RELATIONSHIP_KEYS = {pack: 30407 for pack in (31000, 31100, 31200)}
# shshd-runtime (W4): translated packs whose stories read a loop back to a question as a wrong answer (an add-on's manifest
# can add its own, `choice_loops`). None yet: episodes made in the Creator do it by themselves.
CHOICE_LOOP_PACKS = ()
# shshd-runtime (R3): a translated pack's preview budget in place of 6,000 instructions (choice_hints.preview_steps): BREW's.
TRANSLATED_PREVIEW_STEPS = {pack: 20000 for pack in (31000, 31100, 31200)}
# shshd-runtime: a translated episode's own picture for the whole 384x512-unit frame, drawn under the location art
# where SHS leaves black (desktop.py _draw_background_layer). New Rules' location strips are 3:1, so they leave bands
# above and below; the translator stores New Rules' UI backdrop at its FRAME_BACKDROP (26999). Pack -> resource ID.
# The X360 prototype's translations (31400) show the same strips, so they carry the same backdrop.
TRANSLATED_FRAME_BACKDROP = {31300: 26999, 31400: 26999, 31000: 26999, 31100: 26999, 31200: 26999,
                             31700: 26990}       # Surviving Hollywood: the demo's own panel (shshw, tools/translate shw.py)
# shshd-runtime: a pack's backdrop for a speaker's box colour (key 651), in place of the one above: pack -> {theme: resource}.
# BREW's dialogue panel turns pink behind a pink box and back for anyone else (screens.js DialogueScreen, seen in the real game).
TRANSLATED_THEME_BACKDROP = {pack: {2: 26991} for pack in (31000, 31100, 31200)}
# shshd-runtime: the "Java '08 Look" switch (ContentLibrary.java_look): pack -> how far above one of its addon's pictures the Java
# '08 demo's own copy is (tools/translate brew.JAVA_OFFSET): the frame's backdrop, the relationship icons, the time-badge icons
# and the catch game's art. A picture with no copy stays as it is; the catch game draws Java's skin (desktop_brew_catch).
# The '08 Campaign only (owner, 2026-11-06): '07's stories never had it; frames shared across the BREW games and New Rules may
# come later.
JAVA_LOOK_ART = {31000: 10000}
# shshd-runtime: the "'08 Backgrounds" switch (ContentLibrary.brew_08_backgrounds; decision 7B): an '07-badged BREW story (Classic,
# Fall '06) shows '07's copies of the 28 shared locations (tools/translate brew.LOCATION_07_OFFSET); on, '08's, which the addon
# keeps 40 locations x 3 skies below them. pack -> (first, end, offset).
# A Classic story's own pictures (29000 up) move to '08's redraws, 500 above them, where the addon has one (brew.OWN_08_REDRAWS).
BREW_08_BACKGROUNDS = {pack: ((26000 + 3 * 40, 26000 + 3 * 68, -3 * 40), (29000, 29500, 500)) for pack in (31100, 31200)}
# shshd-runtime: optional add-ons whose art an episode can name in its presentation record (`optional_art`), each with the
# library switch that turns it on: switch -> add-on. "Hollywood Art" (owner, 2026-11-13): the Surviving Hollywood demo's
# portraits and backgrounds in the BREW Surviving Hollywood Preview (Classic 73), from `shshw` (tools/translate shw.py).
OPTIONAL_ART = {'hollywood_art': 'shshw'}
# shshd-runtime: a translated pack whose catch game (BREW's service 221) wears an add-on's own catch skin (spec `catch`), with
# its pictures by number, in place of the BREW add-on's (desktop_brew_catch): pack -> add-on. Surviving Hollywood's lite Chapter
# 1 (tools/translate shw_lite.py) uses nothing from the BREW add-on (owner, 2026-11-14).
TRANSLATED_CATCH_ADDON = {31700: 'shshw'}
# shshd-runtime: where a translated pack's portrait picker (service 78) puts its portraits, by how many there are, in
# place of the native slots (character_picker.POSITIONS), which leave one side empty for four. King of Diss offers four
# faces: the chosen one in the middle, one above it, one either side. Pack -> {count: [(x, y) per slot]}.
# The BREW M.A.S.H. packs (Classic, 31100; Stage 4) offer ten photos, past the native five (owner, 2026-11-07: try a bigger
# picker before pages): the chosen one in front as ever, the other nine at 0.4 (a slot's third number), two either side of it
# and five in a row behind, left to right.
MASH_PICKER = [(160, 275), (34, 232, .4), (84, 232, .4), (56, 168, .4), (108, 168, .4), (160, 168, .4), (212, 168, .4),
               (264, 168, .4), (236, 232, .4), (286, 232, .4)]
FOUR_PICKER = [(160, 275), (52, 241), (160, 170), (269, 241)]
# Four photos (M.A.S.H. 2, 3, 4 and 6) take New Rules' four-face layout too: the native slots leave one side empty (owner).
# shshd-runtime: packs whose formatted lines say "a(n) %s" (the BREW games: M.A.S.H. Pack 1's houses and cars, Fall '06's grades),
# where the engine picks "a" or "an" by the word filled in (engine.choose_articles; owner, 2026-11-07).
TRANSLATED_ARTICLE_PACKS = (31000, 31100, 31200)
# shshd-runtime: packs whose title and date cards show the date as the card's title and the story's name under it (BREW '07: a
# story over several days opens each day with a card, so the date matters most; owner, 2026-11-07). The episode's preview picture,
# taken from its first card, keeps the story's name as the title (episode_thumbnails, Desktop capture). Fall '06 (31200) isn't one: its
# cards are week cards, `Week 1 of 13` over the week's dates (owner, 2026-11-07). Nor is '08 (31000): each story has one card, and
# its date matters less there, so the story's name is on top (owner, 2026-11-11).
TRANSLATED_DATE_FIRST_PACKS = (31100,)
# shshd-runtime: packs whose word games may have three words, one or two of them good (BREW's Skating Dating and Artistic Differences,
# Stage 5; engine.three_word_games). Native needs two good and two bad, and stops otherwise.
TRANSLATED_THREE_WORD_PACKS = (31000, 31100, 31200)
# shshd-runtime: packs whose menus drop a blank last option, as BREW's (FUN_0000d6a0; engine.brew_menus): an option list ending in `|`
# has one option fewer. SHS's own menus keep it (2026-11-07, the decompiled BREW engine check).
TRANSLATED_BREW_MENU_PACKS = (31000, 31100, 31200)
# shshd-runtime: packs whose menus drop every blank option (engine.skip_blank_options). Fall '06's dance ("Maybe I should ask one of
# those girls to dance.") writes `Janet|Monique|Mira|` and then `|Give up and go home.`, and looks its answers up in a table that has
# Give up right after the last girl: with the blank between them shown, the blank left the dance and Give up only asked again (the
# walks, 2026-12-29).
TRANSLATED_SKIP_BLANK_MENU_PACKS = (31200,)
# Six photos (Fall '06's look choice, Stage 6): the chosen photo in front and the other five around it, as the native five's four
# (owner, 2026-11-19; until then a row behind it): the native slots' circle (radius 114 about the front photo, from its left slot
# to its right one), five evenly spaced, each a little smaller (.46: the native .6 by how much closer together they are).
SIX_PICKER = [(160, 275), (52, 241, .46), (93, 183, .46), (160, 161, .46), (227, 183, .46), (269, 241, .46)]
# Three photos (Surviving Hollywood's look choice): the four-face layout with its top slot empty, so the two small photos sit
# either side of the chosen one (owner, 2026-11-19; the native slots put them both to the left).
THREE_PICKER = [(160, 275), (52, 241), (269, 241)]
TRANSLATED_PICKER_LAYOUTS = {31300: {4: FOUR_PICKER}, 31100: {4: FOUR_PICKER, 10: MASH_PICKER},
                             31200: {4: FOUR_PICKER, 6: SIX_PICKER, 10: MASH_PICKER}, 31700: {3: THREE_PICKER}}


def _seven_to_nine(count):
    """Seven to nine photos: the chosen one in front, two small either side of it (as the ten-photo layout), and the rest in a
    row behind, centred, 52 apart as the ten-photo layout's five."""
    behind = count - 5
    first = 160 - 26 * (behind - 1)
    return MASH_PICKER[:3] + [(first + 52 * n, 168, .4) for n in range(behind)] + MASH_PICKER[8:]


# shshd-runtime: an episode made in the Creator may offer up to ten photos (presentation `big_pickers`; owner, 2026-11-09): BREW's
# layouts for three, four, six and ten, and the ten-photo layout's shape for seven to nine. One, two and five keep the native slots.
CREATOR_PICKER_LAYOUTS = {3: THREE_PICKER, 4: FOUR_PICKER, 6: SIX_PICKER, **{n: _seven_to_nine(n) for n in (7, 8, 9)},
                          10: MASH_PICKER}
# shshd-runtime: a translated pack's second portrait set, shown while the player keeps "hi-res portraits" on
# (ContentLibrary.hires_portraits): pack -> (first, end, offset), portrait resources in [first, end) moved by offset.
# New Rules' translations keep the WinMo portraits at 26200 and the X1i jar's redrawn ones, tripled (HD-sized), at
# 27200 on (tools/translate newrules.PORTRAIT_BASE / HIRES_PORTRAIT_OFFSET).
# The cancelled Xbox 360 prototype's translations (pack 31400, tools/translate x360.py) store theirs the same way, and
# High School Story's (pack 31650, tools/translate hss.py; reference/Other Games/docs/HSS_HU_PLAN.md) too.
# (HSS's banks start lower, 26000-26944, HD 27000-27944, and go on at 30000-30994, HD 31000-31994: hss_art.LookTable,
# PORTRAIT_SPANS; 26945 on are the add-on's own records. A pack with more than one range lists them.)
TRANSLATED_PORTRAIT_ART = {31300: (26200, 26980, 1000), 31400: (26200, 26980, 1000),
                           31650: ((26000, 26945, 1000), (30000, 30995, 1000))}
# Whose two sets the "Hi-Res Portraits" switch chooses between: New Rules' WinMo and X1i art. The X360's are two sizes of
# one render, so it always shows the larger (owner, 2026-11-01: the switch doesn't belong in its episodes).
HIRES_SWITCH_PACKS = (31300,)
# shshd-runtime: the "MS3 Characters" switch (ContentLibrary.ms3_characters): pack -> how far above a portrait's ID its
# April 2009 look is (tools/translate x360.MS3_LOOKS). A portrait with none stays as it is.
MS3_CHARACTER_ART = {31400: 2000}
# shshd-runtime: a translated pack's own pictures for the relationship icons, on the smartphone's places and motion
# (DialogueRenderer.indicator_image): pack -> {SHS's icon: the pack's}. The ring that grows under a new icon stays SHS's.
TRANSLATED_BADGE_ART = {pack: {3010: 26992, 3011: 26993, 3012: 26994, 3014: 26995, 3016: 26996, 3018: 26997}
                        for pack in (31600, 31000, 31100, 31200)}
# ...and how its pictures scale to frame units, where it isn't '11's: BREW's are 6 times its 26-pixel icons, shown at SHS's 24 units.
TRANSLATED_BADGE_UNITS = {pack: 24 / (26 * 6) for pack in (31000, 31100, 31200)}
# shshd-runtime: a translated pack's own sounds for a relationship icon, for and against (`dc` in SHS '11: its value going up
# or down, whichever icons that shows), in place of SHS's (engine._relationship).
TRANSLATED_BADGE_SOUNDS = {31600: (26980 + 6, 26980 + 5)}
# shshd-runtime: a translated pack's sounds that have only one channel between them, as SHS '11's player has (`dk`: a new one
# stops the last, co.a(dd, dd)): pack -> their resources (Desktop._play_sounds). SHS's own and the music go on as they do.
TRANSLATED_ONE_SOUND_CHANNEL = {31600: range(26980, 26992)}
# shshd-runtime: where the "Smartphone Music" switch changes something (Desktop.smartphone_switch): translated packs whose
# stories carry the smartphone's music (shs11_story.smartphone_music). Off, those calls stay in the story and go unheard.
# Their sound effects are the game's own either way (owner, 2026-11-03).
SMARTPHONE_MUSIC_PACKS = (31600,)
# shshd-runtime: where the "Use Translated Mini-Games" switch changes something: pack -> its episodes, or None for all of
# them. Day of Diss (31400's episode 1) has no minigame.
# shshd-runtime: a translated game's air dates (Now Airing, opened as its add-on game; owner, 2026-11-28): pack ->
# {episode: ISO date}. SHS '08's Campaign came out a week at a time on the dates its stories are set on (Wayback: on
# 2008-06-03 the server's newest was 5.7, set on Friday May 30, "next episode June 6", 5.8's date; SHS_BREW.md), the
# year read from each date's weekday (6.3 says Monday July 25, a Friday in 2008: its week's Friday kept). Chapter 1's
# stories (dated on no card) take the week before 2.1, an estimate for '08's own release.
TRANSLATED_AIR_DATES = {
    31000: {101: '2007-11-02', 102: '2007-11-02', 103: '2007-11-02', 201: '2007-11-09', 202: '2007-11-16',
            203: '2007-11-23', 204: '2007-11-30', 205: '2007-12-07', 206: '2007-12-14', 207: '2007-12-21',
            208: '2007-12-28', 209: '2008-01-04', 210: '2008-01-11', 301: '2008-01-18', 302: '2008-01-25',
            303: '2008-02-01', 304: '2008-02-08', 305: '2008-02-15', 306: '2008-02-22', 307: '2008-02-22',
            308: '2008-03-07', 309: '2008-03-14', 310: '2008-03-21', 401: '2008-03-28', 402: '2008-04-04',
            500: '2008-04-11', 501: '2008-04-18', 502: '2008-04-25', 503: '2008-05-02', 504: '2008-05-09',
            505: '2008-05-16', 506: '2008-05-23', 507: '2008-05-30', 508: '2008-06-06', 509: '2008-06-13',
            510: '2008-06-13', 511: '2008-06-16', 512: '2008-07-04', 601: '2008-07-11', 602: '2008-07-18',
            603: '2008-07-25', 604: '2008-08-08', 605: '2008-08-08', 606: '2008-08-15', 607: '2008-08-22',
            608: '2008-08-29', 701: '2008-09-05', 702: '2008-09-12', 703: '2008-09-19', 704: '2008-09-26',
            705: '2008-10-03', 706: '2008-10-10', 707: '2008-10-17', 801: '2008-10-31', 802: '2008-11-07',
            901: '2008-11-14', 902: '2008-11-21', 903: '2008-11-28', 904: '2008-12-05', 9001: '2008-01-30',
            9002: '2008-02-06', 9003: '2008-04-02', 9101: '2008-10-24'},
    # SHS '11 (owner, 2026-11-29; OG/docs/ADDON_GAME_DATES.md): all five stories were built in at its launch, August 10,
    # 2010 (New Rules' message of the day; @SHSTeam's Verizon tweet the next day), not their smartphone twins' dates.
    31600: {1: '2010-08-10', 2: '2010-08-10', 3: '2010-08-10', 4: '2010-08-10', 5: '2010-08-10'},
    # Surviving Hollywood: Chapter 1 is the retail game's built-in chapter, out the week of August 6, 2007 (TechCrunch,
    # The Hollywood Reporter / AP, Variety); the Lite chapter (2), the low-end edition's, has no known date.
    31700: {1: '2007-08-06'}}
TRANSLATED_MINIGAMES = {31300: None, 31400: (2, 3, 4), 31600: None, 31000: None, 31100: None, 31200: None, 31700: None}
# shshd-runtime: the translated packs whose stories ask whether their cast couples date (the "Cast Couples" switch,
# hss_services.CAST_COUPLES_QUERY; off by default, each game its own; owner, 2026-12-01): High School Story's
# (HSS_HU_PLAN.md D17: Nishan and Sakura, Julian and Autumn...).
TRANSLATED_CAST_COUPLES = {31650: None}
# shshd-runtime: the translated packs whose failed date nights may be salvaged (the "Date Salvage" switch,
# hss_services.DATE_SALVAGE_QUERY; off by default; owner, 2026-12-04): High School Story's.
TRANSLATED_DATE_SALVAGE = {31650: None}
# shshd-runtime: a translated game's own name-replacement table (MenuState.names_for): pack -> its set's key in
# player.json `name_sets`. New Rules' stories share theirs, never the smartphone stories' (`$Emily`, `$Kenji` and
# `$Date` are in both Dancing Queen and Homecoming Queen).
# SHS '11's (31600) share theirs too: its `$ZOE` is another playthrough's, kept apart from the smartphone stories'.
# '07 and '08 were separate apps, each with its own prefs.sav, so each keeps its own table (owner, 2026-11-06): a name typed in an
# '07 story never reaches an '08 one, whose stories set `$USR` to Jenny when it's empty.
# Surviving Hollywood (31700) keeps its own too (owner, 2026-11-14): its `$USR` is the actress's, not a student's.
# High School Story (31650) keeps its own, and with it its game store (MenuState.stores; HSS_HU_PLAN.md D5, H2): its
# player's name, gender and type are that game's, apart from SHS's.
TRANSLATED_NAME_SETS = {31300: 'new_rules', 31600: 'shs11', 31000: 'brew', 31100: 'brew07', 31200: 'brew07', 31700: 'shw',
                        31650: 'hss'}
# shshd-runtime: two-speaker lines in a translated pack (Session.dialogue_duet): pack -> (partner key, expression
# key), global numbers the translator sets around a line two characters say together ("Both", "Andy and Laura"),
# the partner as its ID + 1 (0: none). The line shows the gray box with a portrait on each side and the name
# centered (owner, 2026-10-24). An app without this entry shows the first speaker alone, as SHS 13 does.
TRANSLATED_DUETS = {31300: (31310, 31311)}
# shshd-runtime: emoticons over a translated speaker's portrait (Session.portrait_effect, emoticon_effects): pack ->
# (key, first image), the global number the translator sets around the line (an emoticon_effects effect, 1-6; 0 none)
# and the episode image of effect 1, the other five following it. The cancelled X360 prototype's translations (31400,
# tools/translate x360.py) carry its emoticon sheet's six cells at 26990-26995.
TRANSLATED_PORTRAIT_EFFECTS = {31400: (31410, 26990)}
# shshd-runtime: a translated pack's colour for a named line without a portrait (Session.narration_theme): pack -> the
# global number the translator sets around the line (1 blue, 2 pink, 3 gray; 0 keeps SHS's own). New Rules shows an
# object or unseen voice ("TV", "Radio") in a gray bubble and an off-stage character in their own colour (owner,
# 2026-10-25); without this entry they keep the yellow named-line box.
TRANSLATED_NARRATION_THEMES = {31300: 31312,
                               31700: 31731}     # Surviving Hollywood: its walk-ons with no portrait (Mom, Dad...) by their own
                                                 # colours, its system voices (Instructions, Phone) gray (tools/translate shw_full.py)
# shshd-runtime: a translated pack's colours for named lines without a portrait (Session.narration_theme), over the number the
# translator sets: pack -> {speaker: theme, '*': the pack's default}; 1 blue, 2 pink, 3 gray, 0 the yellow named-line box
# (owner, 2026-11-18; TRANSLATION_AUDITS.md §4): BREW's named things gray but its Tutorial, '11's cats gray, Surviving
# Hollywood's Instructions yellow.
_BREW_NAMED = {'*': 3, 'Tutorial': 0}
TRANSLATED_NAMED_LINE_THEMES = {31000: _BREW_NAMED, 31100: _BREW_NAMED, 31200: _BREW_NAMED, 31600: {'*': 3},
                                31700: {'Instructions': 0}}
# shshd-runtime: a pack's named things that have a picture where a story gives them one, so that a line under that name shows it
# everywhere (owner, 2026-11-18): BREW's Phone (27075) and TV (27275), as Trick or Treat and Artistic Differences show them.
_BREW_OBJECTS = {'Phone': 27075, 'TV': 27275}
TRANSLATED_OBJECT_PORTRAITS = {31000: _BREW_OBJECTS, 31100: _BREW_OBJECTS, 31200: _BREW_OBJECTS}
# shshd-runtime: a translated pack's quest journal, shown by the pause menu's Quest Journal row while it holds a quest (owner,
# 2026-11-14: Surviving Hollywood's key 1 and pause menu; tools/translate shw_full.py): pack -> (the global number holding how
# many quests, the stored-text key of quest n's title as a %d form, its lines' key, and the stats the journal shows first, each
# (label, global number, prefix)). The translation rebuilds the quests whenever the demo's journal changes; the stats are
# read as they stand (owner, 2026-11-14: Money, Looks, Body and Stress, as Where to?'s Stats page).
TRANSLATED_JOURNALS = {31700: (31728, '$SHWQT%d', '$SHWQL%d',
                               (('Money', 32000, '$'), ('Looks', 32001, ''), ('Body', 32002, ''), ('Stress', 32003, '')))}
# shshd-runtime: a translated pack's music that is an intro running into a loop (music_stream.MusicStream.chain):
# pack -> {intro resource: loop resource}. The intro plays once, then the loop repeats without a gap. The X360
# prototype's Day of Diss plays `dont_trust_me` into `dont_trust_me_loop` (tools/translate/x360.py MUSIC_INTRO /
# MUSIC_LOOP; owner, 2026-10-26).
TRANSLATED_MUSIC_LOOPS = {31400: {26900: 26901}}
# shshd-runtime: any other episode may declare the four features above for itself (presentation.py, resource 3: the
# episode creator writes it) and the runtime honours it (content.presentation_feature); the tables above win for
# their packs. An app without them shows one speaker, the yellow named-line box, no emoticon, and the intro alone.
PRESENTATION_RECORD = True
# shshd-runtime: an episode made in the Creator takes the settings of its primary add-on that need the add-on's pictures and
# sounds (presentation `addons`: frame backdrop, relationship icons and sounds, answer-feedback music, one sound channel, and the
# add-on's switches) from the tables above as if it were that add-on's translated pack (content.feature_pack; owner,
# 2026-11-09, CREATOR_ADDONS_PLAN.md). (add-on, edition) -> pack. The settings that need no add-on it declares one by one.
# Surviving Hollywood's (`shshw`, 31700; owner, 2026-11-17): its panel behind the scene, its catch game's skin (TRANSLATED_CATCH_ADDON)
# and its title tune and look.
ADDON_FEATURE_PACKS = {('shsbrew', '08'): 31000, ('shsbrew', '07'): 31100, ('shs11', ''): 31600, ('shsnr', ''): 31300,
                       ('shsx360', ''): 31400, ('shshw', ''): 31700}
# shshd-runtime: Add-Ons' Title Screen Music (owner, 2026-11-09): each translated game's own title tune, which the main menu
# plays once in place of MENU_MUSIC when chosen: game -> (its addon, the resource). BREW's '07 and '08 share one MIDI (track
# 8006); New Rules' is its track 8 and '11's its track 1, the main menu's only full tune; the X360 prototype's is its
# `music/main_menu`, which its addon carries from revision 15 (tools/translate x360.MENU_MUSIC). A third number starts the tune
# that far in (ms, audio.mp3_from): '11's opens with 0.92 s of silence, which the menu skips (owner, 2026-11-09).
# Surviving Hollywood's is the demo's main-menu cue (3007; shshw's 26907, owner 2026-11-14).
TITLE_MUSIC = {'brew': ('shsbrew', 26906), 'nr': ('shsnr', 26988), 'x360': ('shsx360', 26996), 'shs11': ('shs11', 26981, 900),
               'shw': ('shshw', 26907)}
# ...and which game an episode is, for Auto: its pack, or for an episode made in the Creator its primary add-on's
# (content.feature_pack). Anything else is the smartphone's, 'default'.
TITLE_MUSIC_PACKS = {31000: 'brew', 31100: 'brew', 31200: 'brew', 31300: 'nr', 31400: 'x360', 31600: 'shs11', 31700: 'shw'}
# shshd-runtime: Add-Ons' Title Screen Look (owner, 2026-11-16; reference/TITLE_SCREENS_PLAN.md): each translated game's own
# title art for the HD main menu, which its addon carries as a spec (title_look.py) at the number given, its pictures after
# it: game -> (its addon, the spec). BREW's two editions are two looks in the one addon. Auto follows the episode last
# played, by its pack, as Title Screen Music's does, but tells the editions apart: '08 is the Campaign (31000), '07 the
# Classic stories and Fall '06 (31100, 31200).
TITLE_LOOKS = {'nr': ('shsnr', 26960), 'brew07': ('shsbrew', 26960), 'brew08': ('shsbrew', 26970), 'shw': ('shshw', 26960),
               'shs11': ('shs11', 26960), 'x360': ('shsx360', 26960)}
TITLE_LOOK_PACKS = {31000: 'brew08', 31100: 'brew07', 31200: 'brew07', 31300: 'nr', 31400: 'x360', 31600: 'shs11',
                    31700: 'shw'}
# The names table every episode made in the Creator shares (presentation `creator`; player.json `name_sets`), apart from the
# smartphone stories' and each translation's (owner, 2026-11-09).
CREATOR_NAME_SET = 'creator'
# shshd-runtime (ROADMAP 3.86): the names the player types that other episodes show too, by names table (None: the library's
# own; reference/NAMES_MAP.md): (key, the game's own name or '' for none, the row's label: the story that asks for it). Data
# Management's Edit Names lists them (desktop_names.py). A name only its own episode uses isn't here: that episode asks again.
PLAYER_NAMES = {
    None: (('$ZOE', 'Zoe', 'The New Girl'), ('$USR', 'John', 'Football Star'), ('$ALLISON', 'Allison', 'Troublemakers'),
           ('$CADY', 'Cady', 'Magic School'), ('$NAMEOFFAMILIAR', 'Snerdle', 'Magic School: Familiar'),
           ('$SUPERZOE', 'Zoe', 'Super New Girl'), ('$Kelly', 'Kelly', 'Battle of the Schools: Girl'),
           ('$Michael', 'Michael', 'Battle of the Schools: Guy'), ('$Emily', 'Emily', 'Dancing Queen')),
    'brew': (('$USR', 'Jenny', 'Main Character'), ('$ANNA', 'Anna', 'A New Year')),
    'brew07': (('$USR_M', '', 'Male Lead'), ('$USR_F', '', 'Female Lead')),
    'new_rules': (('$Emily', 'Emily', 'Dancing Queen'),),
    'shs11': (('$ZOE', 'Zoe', 'The New Girl'), ('$Scott', 'Scott', 'Best Party Ever')),
    'shw': (('$USR', 'Kate', 'Main Character'),),
    'hss': (('$HSS_YOU', '', 'Your Character'),),
}
# What a line shows for a name no episode has stored yet (EngineState.substitute): Series Finale and Queen of Hearts show
# $ZOE, $ALLISON and $USR without setting them, so played first they showed the keys themselves.
NAME_DEFAULTS = {**{key: name for key, name, _label in PLAYER_NAMES[None]}, '$Scott': 'Scott', '$Travis': 'Travis'}
# shshd-runtime: episodes translated from other SHS games, recognised on import by their title's tag (content.py
# legacy_fields: "Lovers' Lane (SHSNR)" imports as "Lovers' Lane"): tag -> the picker's badge, its colour in the list
# view (the game's own: New Rules' was blue) and the category the episode is filed under (owner, 2026-10-25). `order`
# places an episode by another position than its id: New Rules' second built-in story, Dancing Queen (101), follows
# King of Diss (1), ahead of the downloads (2-48); King of Diss Lite (100) stays last, as the alternative version.
# The cancelled Xbox 360 prototype's translations (tools/translate/x360.py TITLE_SUFFIX) are tagged "X360" in the Xbox
# 360's green, under their own category (owner, 2026-10-31); their old place was Now Airing's "Date Unknown".
LEGACY_GAMES = {'SHSNR': dict(badge='NR', color=(41, 104, 221), category='New Rules', order={101: 1.5}),
                # Day of Diss, Monday Planner, Dating Beth, Puzzle Test (owner, 2026-11-02).
                'SHSX360': dict(badge='X360', color=(24, 150, 24), category='Xbox 360', order={4: 2, 3: 3, 2: 4}),
                # SHS '11, the J2ME game (tools/translate shs11_story.py), in the orange of the 11 in its logo: between that
                # 11's outline (216, 96, 32) and its gold fill (248, 176, 8), which is too pale to read on a menu's rows.
                'SHS11': dict(badge="'11", color=(232, 120, 16), category="SHS '11"),
                # The BREW games (tools/translate brew.py), in the Windows Mobile games' own badge colours (owner, 2026-11-06): SHS1's
                # green for '07, SHS2's purple for '08 (X360's green was brightened beside it). The '08 Campaign's unnumbered stories go by their in-game dates
                # (owner, 2026-11-05): Quizzes 1-3 and Special 1 Halloween.
                # '07 above '08 in the episode list (`section`: where its section sorts, before the Campaign's pack 31000; owner, 2026-11-06).
                'SHS07': dict(badge="'07", color=(17, 77, 0), category="SHS '07", section=30999),
                'SHS08': dict(badge="'08", color=(132, 44, 173), category="SHS '08",
                              order={9001: 302.5, 9002: 303.5, 9003: 401.5, 9101: 707.5}),
                # Surviving Hollywood's chapters (tools/translate shw_lite.py), in its logo's gold ring (owner, 2026-11-14: a colour
                # from the logo; its cream lettering is too pale for a menu's rows).
                # Between '07 and '08 in the episode list (owner, 2026-11-19): after '07's section (30999), before '08's pack.
                'SHW': dict(badge='SHW', color=(180, 140, 57), category='Surviving Hollywood', section=30999.5),
                # The DSiWare game (2010; tools/translate dsi.py): no episodes of its own, only its add-on's switches' tag.
                'SHSDSI': dict(badge='DSi', color=(0, 120, 150), category='SHS DSiWare')}
# Service 71's quiz: Android's own pacing unless the HD bundle is present (engine.py); right/wrong answer sounds.
IOS_ACTION_MENU = False
WORD_GAME_SOUNDS = (8001, 8002)
# shshd-runtime: a translated pack's own right/wrong sounds for service 71's quiz, pack -> (right, wrong) episode
# resources. Translated New Rules episodes play its own jingles (tracks 13 and 1, at the translator's MUSIC_BASE
# 26980 + track) there instead of SHS's (owner, 2026-10-25). An episode without both keeps WORD_GAME_SOUNDS.
TRANSLATED_WORD_GAME_SOUNDS = {31300: (26980 + 13, 26980 + 1), 31600: (26980 + 8, 26980 + 7)}
# Service 78's portrait selector: swapping a portrait to the front, then confirming (Android FUN_000d1b48).
PICKER_SOUNDS = (8013, 8010)
# Curly single quotes truncated to one byte by the authoring tool, as in Cause of Death (cod/profile.py): U+2019 as
# 0x19 (23 strings: "Ben\x19s", "haven\x19t") and U+2018 as 0x18 (6: cupcakes that say "\x18BEN\x19"). Neither
# font has a glyph for them. Adaptation, owner's choice (2026-10-14): show the straight quote. Display only
# (engine.substitute); 0x09 already lays out as a space.
DISPLAY_CHARACTERS = {'\x18': "'", '\x19': "'"}
# A timed incremental choice (service 4) whose timeout selection is -1, "no option" (What Happened to Colt, Part 1's
# "Dodge!" / "Collide!"): as in Cause of Death (cod/profile.py), SHS HD's SHSUIMenu::setReturnValue (00046100)
# returns mapping[-1], the short at +0xa4 before the table at +0xa6. The constructor (00047d94) never writes it and
# only loadElement (0004649a, a restored menu) does, so a new menu returns its allocation's initial memory: zero.
TIMEOUT_NO_OPTION_RESULT = 0
# A timeout selection past the options, as in Cause of Death (cod/profile.py): no native SHS script has one, but the SHS
# '11 translations' quizzes ask through service 4 (their answers shuffled) with the native quiz's 1000, "time ran out",
# as the timeout selection (Best Party Ever, script 25011). The standard episode asks the same quiz through service 1,
# which returns 1000 as is; return it unmapped here too, so the script's own answer check takes it (a timed-out quiz
# stopped the story with "Incremental choice timeout index is out of range", found by C3's walks, fixed 2026-11-29).
TIMEOUT_PAST_OPTIONS_UNMAPPED = True
# Android's typed notice; an HD build (engine.hd_version) uses the letter effect instead.
LETTER_NOTICE = False
