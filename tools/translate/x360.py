"""The cancelled Xbox 360 SHS prototype's stories as creator projects (docs/X360.md).

The prototype (MS4, 2009-05-26) is a 3D game on Wanako's "Tongas" engine. Its story logic is Lua 5.1 source: event
scripts embedded in templates/eventconfig.wxr and the conversations in scripts/dialogs/. This module reads its
data.pak directly, walks that Lua (lua_subset.py) and writes the story as an exp_runtime.creator Project, the route
TRANSLATOR_PLAN.md gives sources without bytecode. Two stories are new to this prototype:

* "Day of Diss" (kingofdiss/*): the King of Diss prequel. A hub picks Kim, Hector, Ryan or Nicole to talk to; five
  talks, then Hector's diss battle intro and the demo's end card;
* the puzzle test (prototype/puzzle/event1-2): two short scenes, Moondog and then Beth.

Episode 3's Monday Planner (episode3/monday_*) is New Rules' King of Diss cut down to one day and restaged, and comes
with its X360 cast, places and Diss Practice (docs/X360.md).

What carries over: every line, speaker, choice (with its enable condition), numeric state (gameStats.*, the
*Dialogs flags), condition, scene jump and the hub's min/max gating, as the scripts have them, including the
prototype's unfinished hub (five talks among four people, so someone is talked to twice). An answer's preview
emotion (AddChoices' third argument) becomes the speaker's expression on that answer's branch. Objectives the
selection post-it checks off become notices. What is dropped: cameras, 3D animation, waits, the bubbles' own sound,
emoticon effects and the skip button; Day of Diss's camera moves and presentation card become a storyboard
(Story.opening). A level's music and ambience play as one track (MIXES),
and script cues and sounds as they come (script_music, SCRIPT_SOUNDS); a story's own music comes with `music_files`.

Art: the King of Diss cast wears its New Rules looks (nr_art), as the New Rules translation of King of Diss does;
the puzzle test's Beth is the SHS shared-bank Beth. Backgrounds are New Rules' location strips.
"""
from dataclasses import dataclass, field
import lzma
from pathlib import Path
import re
import struct

from exp_runtime.creator.model import Asset, Character, Choice, Node, Project
from exp_runtime.emoticon_effects import HEART, LIGHTNING, SWEAT, X360_EFFECTS

import lua_subset
import nr_art

PAK_MAGIC = b'tongas_pack_v20000'
PACK_ID = 31400                         # shs/profile.py: TRANSLATED_PORTRAIT_ART
BACKGROUND_BASE = 26000                 # five IDs apart, as the creator allocates
SCENE_BACKGROUND_BASE = 26100           # the prototype's own backgrounds (scene_backgrounds), one ID each
PORTRAIT_BASE = 26200                   # five consecutive IDs per look
HIRES_PORTRAIT_OFFSET = 1000            # the X1i (HD-sized) set, as the New Rules translation stores it
# The X360 addon (shsx360, owner 2026-10-31): the prototype's own art, music and emoticons the three stories share, and
# the arena's X360 skin (x360_arena_art.py). Each render and each scene background has one ID in every story, so the
# stories can leave them out and read them from the addon (strip_addon). Add new ones at the end: the IDs are kept.
ADDON_ID, ADDON_TITLE, ADDON_REVISION = 'shsx360', 'Surviving High School (Xbox 360 prototype)', 25   # 25: the game's Help pages (addon_help_pages.py); 24: dissdown cut to loop cleanly, as WAV (LOOP_ENDS); 23: the picker icon (addon_icons.py); 22: Josh's dance and the leash game's cast moved to the animations add-on; 21: the leash game's cast (leash.cast); 20: Josh's dance under each room's own lights (rooms); 19: Spike's Diss Battle taunts (skin spec battle.taunts); 18: the Diss Battle's music (dissdown); 17: the Title Screen Look (with --ms3); 16: Day of Diss's opening for taller frames (spec version 2); 15: its main menu's music
# The stories' version (episode_version.py): a newer one replaces an older copy on import, and a rebuild at the same
# version replaces it too. Raise it when a build must never be replaced by an earlier one.
STORY_VERSION = 1
STORY_ADDON_REVISION = 3                # what a story needs unless it says (Story.addon_revision), so that one which
                                        # doesn't use a later revision's art isn't rebuilt, and keeps its saves
ADDON_EPISODE = 0                       # the addon's metadata episode number (no story has 0)
# The animations add-on (owner, 2026-11-18): Josh's dance and the leash game's cast, apart from the X360 add-on so that one
# stays about half the size. No story requires it; with it the dance and the cast show, without it the games play as
# before them (x360_arena_art.build_animations, desktop_nr_arena_x360.addon_animations).
ANIMATIONS_ID, ANIMATIONS_TITLE, ANIMATIONS_REVISION = 'shsx360anim', 'Surviving High School (Xbox 360 prototype): animations', 2   # 2: the cast's shadow only on the pound's floor (off its desk and crate); 1: the dance and the cast at 15 fps
ANIMATIONS_FILE, ANIMATIONS_EPISODE = 'X360_Addon_Animations', 99
ADDON_FILE = 'X360_Addon_Xbox_360'
RENDERS = ('josh', 'kim', 'ryan', 'nicole', 'hector', 'zack', 'beth', 'moondog',     # at PORTRAIT_BASE + 5 x index
           'mrpibb', 'mom_ryan', 'mrsfaulkner', 'spike', 'spud', 'dexter', 'andy')      # from LATER_RENDER_BASE
# The "MS3 Characters" switch (owner, 2026-11-02; shs/profile.py MS3_CHARACTER_ART): the renders the April build drew
# differently, MS3_PORTRAIT_OFFSET above their usual IDs, only at the larger size, in the addon alone. Everyone else stays
# as they are. MS3's Josh wears Zack's model. Its Kim, Ryan and Hector are MS4's old models, as `old ryan` has them, and
# its Zack keeps MS4's neutral pose (reference tools x360_ms3_zack.py), so the portraits all share one pose.
MS3_PORTRAIT_OFFSET = 2000
MS3_LOOKS = {'josh': 'zack_ms3_standard', 'zack': 'zack_ms3_standard', 'kim': 'old_kim', 'ryan': 'old_ryan',
             'hector': 'old_hector'}
SCENES = ('diss_battle', 'parking_lot', 'parking_lot_hector', 'parking_lot_kim', 'parking_lot_nicole',
          'parking_lot_ryan', 'beths_room', 'zachs_room', 'beths_house_out', 'dogpound',   # SCENE_BACKGROUND_BASE + index
          'hallway_a', 'front_morning', 'front_afternoon', 'math', 'ryan_house', 'hallway_b', 'english', 'old_lot',
          'josh_room', 'josh_practice', 'kim_room')
LOOK_PORTRAIT_BASE = 26250              # a cast member drawn in a New Rules look (no render): per story, in the episode
# PORTRAIT_BASE's eight run into LOOK_PORTRAIT_BASE; the others are here, inside what shs/profile.py's
# TRANSLATED_PORTRAIT_ART moves to the larger set, past the jewel puzzle (x360_arena_art.PUZZLE_JEWELS).
FIRST_RENDERS, LATER_RENDER_BASE = 8, 26750


def render_base(render):
    index = RENDERS.index(render)
    return PORTRAIT_BASE + 5 * index if index < FIRST_RENDERS else LATER_RENDER_BASE + 5 * (index - FIRST_RENDERS)


# The stories' title tag (shs/profile.py LEGACY_GAMES): the picker's X360 badge, and its own category.
TITLE_SUFFIX = ' (SHSX360)'
FRAME_BACKDROP = 26999                  # New Rules' UI backdrop under the strips (shs/profile.py TRANSLATED_FRAME_BACKDROP)
# Line emoticons (shs/profile.py TRANSLATED_PORTRAIT_EFFECTS, emoticon_effects): the global number set around a line,
# the six cells of the X360's 4x4 emoticon sheet (effect n = cell n - 1), and the sounds its effects play.
EFFECT_KEY, EFFECT_IMAGE_BASE = 31410, 26990
EFFECT_SHEET, EFFECT_CELLS, EFFECT_GRID = 'data/art/hud/emoticons.png', 6, 4
EFFECT_SOUNDS = {HEART: ('data/sound/fx/chimes2.wav', 26985), LIGHTNING: ('data/sound/fx/angry_spark.wav', 26986),
                 SWEAT: ('data/sound/fx/sweat1.wav', 26987)}
# `camera.CreateFx("sound/success")`, played as an objective is checked off (fx.wxr: SNFX:fx/success)
OBJECTIVE_SOUND = ('data/sound/fx/success.wav', 26988)
SING_TYPE, SING_MARK = 6, '{'           # OpenDialog type 6 is the X360's sing bubble; '{' is SHS's music note
# The prototype's own music, when the translation is given its files (music_assets): an intro and the loop it runs
# into (shs/profile.py TRANSLATED_MUSIC_LOOPS: Day of Diss's `dont_trust_me`), then any other cue.
MUSIC_INTRO, MUSIC_LOOP, MUSIC_OTHER = 26900, 26901, 26914
# What the maps and scripts play, as one track each: SHS has one music stream, and a level layers its music and ambience.
# (file, its SOUNDMASTER Volume), the music first, whose length the track takes; the ambience repeats under it. The gain
# comes from the music alone (mix_track), so it doesn't change level from place to place.
MIXES = {'freedom': (26902, (('data/sound/music/freedom.ogg', 40),)),
         'freedom_suburban': (26903, (('data/sound/music/freedom.ogg', 40), ('data/sound/ambient/suburban.ogg', 96))),
         'freedom_dog_pound': (26904, (('data/sound/music/freedom.ogg', 40), ('data/sound/ambient/dog_pound.ogg', 96))),
         # The crowd is 127 in the X360; here 16 dB under each music, as it drowned the music out (owner, 2026-11-01).
         'diss_battle': (26905, (('data/sound/music/diss_001.ogg', 40), ('data/sound/ambient/crowd.wav', 75))),
         'jumparound': (26906, (('data/sound/music/jumparound.ogg', 90), ('data/sound/ambient/crowd.wav', 99))),
         # The morning's hallway: its crowd is 127 in the X360; 16 dB under the music as above (diss_001, being louder,
         # takes it at full).
         'chilled': (26908, (('data/sound/music/chilled.ogg', 40), ('data/sound/fx/crowdindoor.wav', 68))),
         'diss_001': (26909, (('data/sound/music/diss_001.ogg', 40), ('data/sound/fx/crowdindoor.wav', 127))),
         'lazy': (26910, (('data/sound/music/lazy.ogg', 40),)),
         # After school, where the map has none (owner, 2026-11-02). No sound master names this file, and its passing
         # traffic sets its level, as a track's peak does.
         'city_street': (26911, (('data/sound/ambient/city_street.wav', 127),)),
         # Diss Practice's: the maps name the first, and the other two nothing; one for each round (owner, 2026-11-02).
         'dbp': (26907, (('data/sound/music/dbp_bg_music.ogg', 127),)),
         'dbp_2': (26912, (('data/sound/music/dbp_bg_music2.ogg', 127),)),
         'dbp_3': (26913, (('data/sound/music/dbp_bg_music3.ogg', 127),)),
         # The real Diss Battle's (owner, 2026-11-16): nothing in the prototype plays it, so no sound master gives it a
         # Volume; mixed at the others' 40 (the mix's gain sets its level anyway).
         'dissdown': (26997, (('data/sound/music/dissdown.ogg', 40),))}
# The prototype's main menu tune (sound.wxr `music/main_menu`, Volume 40), which no story plays: the addon carries it for the
# player's Title Screen Music setting (shs profile TITLE_MUSIC; owner, 2026-11-09), mixed as the stories' tracks are. Its ID
# is apart from theirs (other cues count up from MUSIC_OTHER).
ADDON_MIXES = {'main_menu': (26996, (('data/sound/music/main_menu.ogg', 40),))}
# Tracks cut where they join their own start cleanly (seconds): dissdown's fade-out comes after the point it can loop from,
# so the whole file looped with a jump (owner, 2026-11-30, found by ear in Audacity: 42.634 s loops perfectly). A cut
# track is kept as WAV: an MP3 starts and ends with the encoder's silence (about 33 ms in all), which SDL_mixer and
# AVAudioPlayer play, so its loop would gap; Ogg would be exact but the iPad's player can't read it.
LOOP_ENDS = {'dissdown': 42.634}
LOOP_BLEND_S = 0.005
MENU_MUSIC = ADDON_MIXES['main_menu'][0]
MIX_RATE, MIX_PEAK, MIX_KNEE, MIX_RMS, MIX_BITRATE = 44100, 0.89, 0.7, 0.15, '128k'     # MIX_RMS: New Rules' louder tracks
# The lot's crowd under Day of Diss's music: its loudness (RMS) against the loop's, 16 dB under (see MIXES).
PAIR_AMBIENCE = ('data/sound/ambient/crowd.wav', 10 ** (-16 / 20))
# `CreateFx` on the level or camera that only plays a sound (fx.wxr). Day of Diss's `sound/whip` is in its opening's timeline
# (x360_arena_art.opening); `sound/step_dust` is left out with Josh's steps (owner, 2026-11-02).
SCRIPT_SOUNDS = {'generic/disaster': ('data/sound/fx/dbp_fail.wav', 26982)}
# A sound played at its SOUNDMASTER Volume, where playing it whole stands out from the rest (owner, 2026-11-02: the record
# scratch, at 64 of 127).
SOUND_VOLUMES = {'data/sound/fx/dbp_fail.wav': 64}
# `gameSHS.CloseDialog`'s `sound/bubble`: every dialogue's close (owner, 2026-11-01: trying it).
CLOSE_SOUND = ('data/sound/fx/zip.wav', 26981)
EXPRESSIONS = (1, 4, 2, 3, 5)           # New Rules faces in SHS slots 0-4: neutral, angry, happy, sad, surprised
# The prototype's own emotions rendered for those slots (reference/Other Games/tools/x360_portrait.py)
RENDERED_EMOTIONS = ('neutral', 'angry', 'happy', 'sad', 'excited')
# X360 emotion names (game._SetCharacterEmotion) -> SHS expression slot.
EMOTION = {'neutral': 0, 'happy': 2, 'sad': 3, 'angry': 1, 'brag': 2, 'exited': 4, 'excited': 4, 'question': 4,
           'rap': 0, 'rap_angry': 1, 'cruel': 1, 'concerned': 3, 'boxsearch': 0, 'walk': 0, 'shy': 3,
           'surprised': 4, 'phone': 0, 'pickup_phone': 0, 'bored': 3, 'dissing': 2, 'dance_001': 2}
CHOICE_TITLE = 'Make your choice!'      # as the New Rules translation titles its choices
HUB_TITLE = 'Who do you want to talk to?'
# The selection hub (guigroup hud/selection/main): gameStats.cam 1-4 within [minSel, maxSel], A runs the dialog.
HUB = (('Kim', 'kim'), ('Hector', 'hector'), ('Ryan', 'ryan'), ('Nicole', 'nicole'))
# The objectives post-it (guilabel menus/objectives/objective_00N), checked by gameStats.checkN.
OBJECTIVE_LABELS = ('menus/objectives/objective_001', 'menus/objectives/objective_002',
                    'menus/objectives/objective_003')
# Owner's additions (2026-10-26), not the X360's: before the end card, a tally of the objectives checked off
# (`checkN`), then one of these.
TALLY_TEXT = 'You completed {} out of {} objectives.'
TALLY_ALL, TALLY_SOME = 'Congratulations, you are the King of Diss!', 'Try again to complete them all.'
# ...and a scene transition into these events (SHS's location-change selector, 20: one of its two blinds). The X360
# cuts there; the condition is the one its scripts run the event under after a talk's last line.
TRANSITION_EVENTS = {'kingofdiss/diss_battle': '(conversations >= 5)'}
SCENE_TRANSITION = 20
# Script state that only drives the 3D/GUI presentation.
GUI_STATE = {'cam', 'firstChoice', 'scrolling', 'choiceStarted', 'optionSelected', 'objectives', 'newObj', 'tod'}
IGNORED_CALLS = re.compile(r'^(Wait|WaitFrames|Log|CreateCharacter|scene\..*|game\._.*|camera\..*|gui\..*|me\..*'
                           r'|guiscreen\..*|GuiScreen\.CloseControl|gameSHS\.(CameraPanTo|CameraPathLookAt|AddCharacter|'
                           r'SetCharacterPosition|PlayCharacterEmotion|MoveCharacter|PlayBlockingAnim|CloseChoice|'
                           r'ClearSlotMachineOptions|AddSlotMachineOption|SetDefaultSlotMachineOption|'
                           r'EndSlotMachineMinigame|ClearButtonSmashOptions|AddButtonSmashOption)'
                           r'|DissComment|rotateToAndBack.*|dissTutorial)$')
# The minigames Builder.minigame turns into word games (their set-up calls above only configure them)
MINIGAME_CALLS = ('gameSHS.RunSlotMachineMinigame', 'gameSHS.RunSmashButtonMinigame')


@dataclass
class Cast:
    id: str
    name: str
    theme: int                          # 1 male (blue), 2 female (pink)
    look: str = ''                      # a New Rules look (nr_looks.json key), drawn by nr_art
    bank: int | None = None             # or a shared-bank portrait base (five consecutive IDs)


@dataclass
class Story:
    title: str
    episode_id: int
    events: list                        # events played in order (a later one only if the earlier falls through)
    cast: list
    locations: dict                     # X360 LocationName -> New Rules location number
    player: str = ''
    renders: dict = field(default_factory=dict)     # cast id -> the x360_portrait.py render it wears, if not its own
    # An off-screen line (no speaker: a phone call, a voice from outside) in a cast member's text colour
    # ("R G B" of its leading &:R G B;) is theirs: SHS has no off-screen bubble, so it shows them speaking.
    voices: dict = field(default_factory=dict)
    # Plays the prototype's own music where it is given (translate's music_files): Day of Diss's (owner, 2026-10-26).
    # The other two were imported without it.
    own_music: bool = False
    # X360 LocationName -> the track its level plays (MIXES), started as the story arrives there.
    level_music: dict = field(default_factory=dict)
    # A script's music cue -> its track (MIXES); it runs until the script's next cue.
    script_music: dict = field(default_factory=dict)
    # The own music's intro and loop take this ambience (PAIR_AMBIENCE).
    pair_ambience: bool = False
    # The jewel puzzle plays after this event, where the player has it (owner, 2026-11-01). The prototype's scenes aren't
    # linked and never reach it; other players go straight on.
    puzzle_after: str = ''
    addon_revision: int = STORY_ADDON_REVISION
    # The storyboard cutscene's spec (x360_arena_art.opening) to play before the hub opens, where the player draws them.
    opening: int = 0
    # GUI_STATE this story's scripts decide by.
    keep_state: frozenset = frozenset()
    # X360 event -> the prototype's own background (SCENES) it uses, for a story with one per scene rather than location.
    event_scenes: dict = field(default_factory=dict)
    # X360 event -> the track (MIXES) to start as the story arrives there, or '' for silence: for a level's music where a
    # location's differs by the event.
    event_music: dict = field(default_factory=dict)
    # `CreateFx` and `Resources[n]` cues -> (file, asset ID), besides SCRIPT_SOUNDS.
    script_sounds: dict = field(default_factory=dict)
    # X360 event -> (old, new) text changes to its script, for what the prototype left unwired.
    script_edits: dict = field(default_factory=dict)
    # Unistrings the prototype lacks.
    extra_text: dict = field(default_factory=dict)
    # Its practice rounds and battle (Builder.diss_comment, diss_round, speed_diss).
    diss_rounds: bool = False
    # A title card before its first event, where the prototype has none: (its background, SCENES; the subtitle), under the
    # story's title (owner, 2026-11-11, from reference/screenshots/verify/title_cards/X360_BACKGROUNDS.png).
    title_card: tuple = ()
    version: int = STORY_VERSION


# The New Rules looks King of Diss gives these characters (nr_looks.json; its $josh's first look).
DAY_OF_DISS = Story('Day of Diss', 1, ['kingofdiss/introduction'], [
    Cast('josh', 'Josh', 1, '0020'), Cast('kim', 'Kim', 2, '0027'), Cast('ryan', 'Ryan', 1, '0042'),
    Cast('nicole', 'Nicole', 2, '0038'), Cast('hector', 'Hector', 1, '0016')],
    {'parking_lot': 23, 'diss_battle': 23}, player='josh', own_music=True, level_music={'diss_battle': 'diss_battle'},
    script_music={'jumparound': 'jumparound'}, pair_ambience=True, opening=26796, addon_revision=16)
# The test's hero is the zach model, called Josh in its text, so he wears Josh's render (owner, 2026-10-27: MS3's
# Josh stood in with Zack's model, and the test was never updated); Moondog's look is Dancing Queen's.
PUZZLE_TEST = Story('Puzzle Test', 2, ['prototype/puzzle/event1', 'prototype/puzzle/event2'], [
    Cast('zach', 'Josh', 1, '0020'), Cast('moondog', 'Moondog', 1, '0214'), Cast('beth', 'Beth', 2, bank=2050)],
    {'zachs_room': 5, 'beths_room': 4}, player='zach', renders={'zach': 'josh'},
    level_music={'zachs_room': 'freedom', 'beths_room': 'freedom'}, puzzle_after='prototype/puzzle/event1', addon_revision=5)
# BREW '08 "Dogged Pursuit" as the X360 retold it (episode1, titled "Dating Beth" in MS3's textbank): here the zach
# model is Zack. The house and the pound have no New Rules picture of their own (the prototype's own backgrounds
# are used: --backgrounds); the lot stands in.
DATING_BETH = Story('Dating Beth', 3, ['episode1/event1'], [
    Cast('zach', 'Zack', 1, '0020'), Cast('beth', 'Beth', 2, bank=2050), Cast('moondog', 'Moondog', 1, '0214')],
    {'zachs_room': 5, 'beths_room': 4, 'beths_house_out': 23, 'dogpound': 23}, player='zach',
    renders={'zach': 'zack'}, voices={'250 140 200': 'beth'},      # Beth's pink; Zack's dad (uncoloured) has no model
    level_music={'zachs_room': 'freedom', 'beths_room': 'freedom', 'beths_house_out': 'freedom_suburban',
                 'dogpound': 'freedom_dog_pound'}, title_card=('dogpound', 'Dogged Pursuit'))
# What MS4's Diss Practice does as it ends (minigames/dissbattlepractice/game.lua, DBP:EndGame), here as an event would.
# The script names a level's line whatever the score, so a failed second round would repeat "level 2": each is said on
# passing, and a fail has New Rules' own line, without its "try again later" (owner, 2026-11-01). Three slots make
# level 4 the most a player can reach, so "level 5" (dialog_003) is left out.
# The word game's goals (owner, 2026-11-02: King of Diss's level + 3, read as words, was far too easy): what New Rules'
# Rhythm asks of that target. Its grades 3, 4 and 5 in 40 s are scores of 50, 90 and 150, which are 10, 13 and 17 straight
# good notes on its speed ladder; for 30 s, three quarters of that. The HD word game fits about 18 picks in 30 s.
PRACTICE_TARGETS = (8, 10, 13)
WORD_GAME_PASSED = ' or '.join(f'((disslevel == {level}) and (diss_score >= {target}))'
                               for level, target in enumerate(PRACTICE_TARGETS))
_NARRATION = 'Dialog("","bubbles/narrator/left","bubbles/enter_from_bottom","episode3/diss_battle_practice/%s",20,"x")\n'
PRACTICE_END = ('if gameStats.diss_passed == 1 then\n'
                'gameStats.disslevel = gameStats.disslevel + 1\n'
                'if gameStats.disslevel == 1 then\n'
                + ''.join(_NARRATION % f'dialog_000{c}' for c in ('', 'b', 'c', 'd')) +
                'elseif gameStats.disslevel == 2 then\n' + _NARRATION % 'dialog_001' +
                'elseif gameStats.disslevel == 3 then\n' + _NARRATION % 'dialog_002' +
                'end\nelse\n' + _NARRATION % 'ouch' + 'end\n'
                'if gameStats.tod == 0 then\n'
                'GuiScreen.AddControl("gameover","GGRP:hud/gameover/main",CreateV2(0,0),"100")\n'
                'GuiScreen.gameover.main.gameovertext.Text = ToUniString("[:episode3/end_demo/dialog_001]")\n'
                'elseif gameStats.tod == 1 then\ngame.RunEvent("episode3/monday_afternoon")\n'
                'elseif gameStats.tod == 2 then\ngame.RunEvent("episode3/monday_evening")\nend\n')
# King of Diss's word game for Rhythm (newrules.WORDLESS_GAMES, LIBRARY_GAME_MS, WORD_GAME_REFRESH_MS; its intro line).
DISS_PRACTICE = {'text': "Work on your rhythm until you get hot! Don't hit the wrong notes...",
                 'good': ['Beat', 'Groove', 'Flow', 'Bass', 'Tempo', 'Rhythm'],
                 'bad': ['Bent note', 'Off-key', 'Screech', 'Clunk', 'Sour note', 'Static'],
                 'duration_ms': 30000, 'refresh_ms': 3000, 'result': 'diss_score'}
DISS_COMMENTS = tuple(f'episode3/comment/diss_00{n}' for n in range(1, 6))     # DissComment, functions/episode3.lua
DISS_PASS = 5000                        # exp_runtime.x360_diss.PASS_SCORE
# The battle (owner, 2026-11-01): the prototype has `--call diss practice minigame or something` where New Rules plays
# its Rhyme game, and only the win. New Rules' Spike battle as our King of Diss translation plays it: its speed diss, the
# same rounds (newrules.rhyme_rounds(library, 2)), ten hits to finish, three misses to lose, seven to win.
SPEED_DISS_TITLE = 'Speed diss!'
SPEED_DISS_PROMPT = 'Flow: {{flow}}/{hits}\nMiss: {{miss}}/{misses}\nRhymes with {{ {word} {{'
SPEED_DISS_HITS, SPEED_DISS_MISSES, SPEED_DISS_WIN, SPEED_DISS_MS = 10, 3, 7, 3900
SPIKE_ROUNDS = (('rude', ('lewd', 'crook', 'socks'), 0), ('crash', ('trash', 'chatter', 'ride', 'rat'), 0),
                ('cradle', ('ladle', 'crime', 'tool'), 0), ('ran', ('fun', 'sing', 'lend', 'tan'), 3),
                ('lily', ('membrane', 'chilly', 'store'), 1), ('guy', ('shorty', 'thigh', 'door', 'ran'), 1),
                ('dues', ('money', 'ruse', 'socks'), 1), ('lewd', ('crude', 'pimple', 'took', 'guy'), 0),
                ('tan', ('street', 'lewd', 'can'), 2), ('spend', ('president', 'cruise', 'door', 'bend'), 3),
                ('rap', ('snap', 'planned', 'bling'), 0), ('cool', ('shoes', 'ladle', 'school', 'store'), 2))
# The real Diss Battle (owner, 2026-11-16; reference/Other Games/docs/DISS_BATTLE_X360_PLAN.md): New Rules' Rhyme on the
# practice's turntable, with the speed diss above as its fallback. Its rounds are the speed diss's (battle_rounds), its
# target Spike's 7 in New Rules, plus New Rules' first-play bonus (this is the only battle), and its music `dissdown`,
# which nothing in the prototype plays.
BATTLE_EVENT, BATTLE_TARGET, BATTLE_BONUS, BATTLE_MUSIC = 'episode3/diss_battle_001', 7, 2, 'dissdown'


def battle_rounds():
    """SPIKE_ROUNDS as the Diss Battle's rounds: the target, its rhyme, and three wrong words. A round with only two
    wrong words takes the next round's target as its third (none of them rhymes with another round's target)."""
    rounds = []
    for k, (word, options, answer) in enumerate(SPIKE_ROUNDS):
        wrong = [o for i, o in enumerate(options) if i != answer]
        step = 1
        while len(wrong) < 3:
            extra = SPIKE_ROUNDS[(k + step) % len(SPIKE_ROUNDS)][0]
            if extra not in wrong and extra != options[answer] and extra != word:
                wrong.append(extra)
            step += 1
        rounds.append({'target': word, 'words': [options[answer]] + wrong[:3]})
    return rounds


FAIL_SOUND = ('data/sound/fx/dbp_fail.wav', 26982)      # SCRIPT_SOUNDS' generic/disaster; `sound/scratch` too (fx.wxr)
WHOOSH_SOUND = ('data/sound/fx/whoosh_002.wav', 26983)
_SPIKE_LOSS = ('else\ngameSHS.SetCharacterEmotion("spike","happy")\ngameSHS.SetCharacterEmotion("josh","sad")\n'
               'OpenDialog("spike", 6)\nDialogText("episode3/diss_battle_001/dialog_007b")\n'
               'DialogText("episode3/diss_battle_001/dialog_008b")\nCloseDialog()\n'
               'OpenDialog("hector", 0)\nDialogText("episode3/diss_battle_001/dialog_009b")\n'
               'DialogText("episode3/diss_battle_001/dialog_010b")\nCloseDialog()\n'
               'OpenDialog("josh", 2)\nDialogText("episode3/diss_battle_001/dialog_011b")\nCloseDialog()\nend\n')
MONDAY_PLANNER = Story('Monday Planner', 4, ['episode3/monday_morning'], [
    Cast('josh', 'Josh', 1, '0020'), Cast('kim', 'Kim', 2, '0027'), Cast('ryan', 'Ryan', 1, '0042'),
    Cast('nicole', 'Nicole', 2, '0038'), Cast('hector', 'Hector', 1, '0016'), Cast('mrpibb', 'Mr. Pibb', 1),
    Cast('mom_ryan', "Ryan's Mom", 2), Cast('mrsfaulkner', 'Mrs. Faulkner', 2), Cast('spike', 'Spike', 1),
    Cast('spud', 'Spud', 1), Cast('dexter', 'Dexter', 1)],
    {location: 23 for location in ('school_hallway_a', 'school_front', 'math_classroom', 'ryan_house_out', 'school_hallway_b',
                                   'english_classroom', 'parking_lot', 'josh_house_in', 'kim_house_in')},
    player='josh', voices={'255 192 192': 'kim'},       # Kim on the phone (the telephone bubble has no speaker)
    title_card=('front_afternoon', 'King of Diss'),
    version=2,                                          # 2: the practice's tutorial shown once (audit OG-5)
    script_music={'chilled': 'chilled', 'diss_001': 'diss_001', 'lazy': 'lazy'}, addon_revision=18,   # 18: dissdown
    # Andy is fully modelled and nobody's in the prototype (its `andy` template wears Moondog): he's Spike (owner, 2026-11-02).
    renders={'spike': 'andy'},
    keep_state=frozenset({'tod'}), diss_rounds=True,
    # One background per place, as most SHS episodes have; the school front and Josh's room by scene (owner, 2026-11-01).
    event_scenes={'episode3/monday_morning': 'hallway_a', 'episode3/practice_diss_001': 'front_morning',
                  'episode3/talk_teachers': 'math', 'episode3/talk_mom_001': 'ryan_house',
                  'episode3/talk_mom_002': 'ryan_house', 'episode3/monday_afternoon': 'front_afternoon',
                  'episode3/practice_diss_002': 'hallway_b', 'episode3/talk_teachers_002': 'english',
                  'episode3/diss_battle_001': 'old_lot', 'episode3/memory_lane_002': 'old_lot',
                  'episode3/monday_evening': 'josh_room', 'episode3/practice_diss_003': 'josh_practice',
                  'episode3/talk_kim_001': 'kim_room', 'episode3/talk_kim_001b': 'kim_room'},
    # The levels' music where their scene has no cue of its own. A practice map's cue is Diss Practice's. Memory lane and
    # back at Kim's run on from Kim's.
    event_music={'episode3/practice_diss_001': 'dbp', 'episode3/practice_diss_002': 'dbp_2',
                 'episode3/practice_diss_003': 'dbp_3', 'episode3/talk_teachers': 'freedom',
                 'episode3/talk_teachers_002': 'freedom', 'episode3/talk_mom_001': 'freedom_suburban',
                 'episode3/talk_mom_002': 'freedom_suburban', 'episode3/monday_afternoon': 'city_street',
                 'episode3/diss_battle_001': 'freedom', 'episode3/talk_kim_001': 'freedom'},
    script_sounds={'sound/whoosh': WHOOSH_SOUND, 'sound/scratch': FAIL_SOUND,
                   'SNFX:fx/doorbell.wav': ('data/sound/fx/doorbell.wav', 26984),
                   'SNFX:fx/phone_tone.wav': ('data/sound/fx/phone_tone.wav', 26989)},
    script_edits={
        # Mrs. Faulkner's scene is whole and in both builds, but nothing leads to it (`gameStats.teachers` is never set):
        # a second visit after school, as Ryan's mom has (owner, 2026-11-01). It goes on to the evening by `tod`.
        'episode3/talk_teachers': (('--Scenario setting', 'gameStats.teachers = 1\n--Scenario setting'),),
        'episode3/monday_afternoon': (
            ('if gameStats.disslevel > 0 then',
             'if gameStats.teachers == 1 then\ngameSHS.AddChoices(ToUniString("[:episode3/choice/talk_teachers]"),'
             '"GGRP:bubbles/choice/choice","me.RunCmd(0) gameStats.choice = 3")\nend\n'
             'if gameStats.disslevel > 0 then'),
            ('elseif gameStats.choice == 2 then',
             'elseif gameStats.choice == 3 then\ngame.RunEvent("episode3/talk_teachers_002")\n'
             'elseif gameStats.choice == 2 then')),
        # A local of the scene, which the story's numbers have to hold.
        'episode3/talk_mom_002': (('local kissmom = 0', 'gameStats.kissmom = 0'), ('kissmom = 1', 'gameStats.kissmom = 1'),
                                  ('if kissmom == 0 then', 'if gameStats.kissmom == 0 then')),
        # Her line given to Mr. Pibb, who isn't there.
        'episode3/talk_teachers_002': (('Dialog("mrpibb",', 'Dialog("mrsfaulkner",'),),
        'episode3/diss_battle_001': (
            ('--call diss practice minigame or something', f'SpeedDiss()\nif gameStats.flow >= {SPEED_DISS_WIN} then'),
            ('--Call next decision making state', _SPIKE_LOSS + '--Call next decision making state')),
    },
    extra_text={'episode3/diss_battle_practice/ouch':
                "Ouch. You couldn't quite move up to the next level of diss battling..."})
STORIES = {'day-of-diss': DAY_OF_DISS, 'puzzle-test': PUZZLE_TEST, 'dating-beth': DATING_BETH,
           'monday-planner': MONDAY_PLANNER}
# Dating Beth's two minigames as the SHS word game, with BREW Dogged Pursuit's own words for them (its catch
# minigames "Think!" and "Catch Rex"). The slot machine (bulbs +1, crosses -1, 15 s) and the leash's power bar
# (won: choice 1, lost: 0) become word games whose score decides the same branches. SHS's word game needs three bad
# words and BREW's have two: Think! adds "???" (the slot machine's question-mark icon, which scored 0 there; tapped
# here it costs a point), Catch Rex adds "(SNAP!)" from the episode's third catch game, "Get the Collar".
SLOT_MACHINE = {'good': ['Bingo!', 'Eureka!'], 'bad': ['Durr...', 'Um...', '???'], 'duration_ms': 15000,
                'refresh_ms': 1400, 'result': 'idea'}
BUTTON_SMASH = {'good': ['(Got it.)', '(Nice grip, dude!)'], 'bad': ['(Ow my fingers!)', '(Whoa, slippy!)', '(SNAP!)'],
                'duration_ms': 15000, 'refresh_ms': 1400, 'result': 'leash'}
# The word game in 15 s makes the X360's scores too easy (owner, 2026-10-27), so its score is mapped onto the
# script's: 5 or better is the slot machine's best (choice 3: the pound), 3-4 its middle (2: the river), less fails
# (0); the leash is held at 5 or better. The real slot machine's bulbs are mapped the same way (owner, 2026-11-01);
# the real leash game's win or loss is the script's own choice.
SLOT_MACHINE_LEVELS = ((5, 3), (3, 2))  # (word game score at least, the script's choice points)
BUTTON_SMASH_WIN = 5                    # the leash held: this score or better


class TranslateError(ValueError):
    pass


# -- the prototype's files ------------------------------------------------------------------------------------------
def read_pak(data):
    """data.pak -> {path: bytes}: a tongas_pack_v20000 table of (offset, size, name), every blob LZMA "alone"."""
    if data[:18] != PAK_MAGIC:
        raise TranslateError('not a tongas_pack_v20000 data.pak')
    count = struct.unpack_from('<I', data, 18)[0]
    pos, files = 26, {}
    for _ in range(count):
        offset, size, length = struct.unpack_from('<III', data, pos)
        name = data[pos + 12:pos + 12 + length].decode('latin-1')
        pos += 12 + length
        files[name] = lzma.decompress(data[offset:offset + size], format=lzma.FORMAT_ALONE)
    return files


WC_DIGITS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789*+'


def decode_wc(value):
    """A unistring "Text" property: 'WC' + three base-64 digits per UTF-16 unit, low digit first."""
    body = value[2:]
    return ''.join(chr(sum(WC_DIGITS.index(body[i + k]) << 6 * k for k in range(3)))
                   for i in range(0, len(body) - 2, 3))


def template_objects(xml, kind):
    """{name: {property: value}} for one object type in a .wxr template (WC text decoded, CDATA unwrapped)."""
    objects = {}
    for m in re.finditer(rf'<object key="[^"]*" type="{kind}" name="([^"]*)"(.*?)</object>', xml, re.S):
        props = {}
        for p in re.finditer(r'<p k="[^"]*" n="(\w+)"[^>]*>(.*?)</p>', m.group(2), re.S):
            value = p.group(2).strip()
            cdata = re.fullmatch(r'<!\[CDATA\[(.*)\]\]>', value, re.S)
            if cdata:
                value = cdata.group(1)
            elif value.startswith('WC'):
                value = decode_wc(value)
            props.setdefault(p.group(1), value)
        objects[m.group(1)] = props
    return objects


class Prototype:
    def __init__(self, pak_bytes):
        self.files = read_pak(pak_bytes)
        text = lambda path: self.files[path].decode('utf-8')        # noqa: E731
        self.strings = {k: v.get('Text', '') for k, v in
                        template_objects(text('data/templates/unistrings.wxr'), 'UNISTRINGSMASTER').items()}
        self.events = template_objects(text('data/templates/eventconfig.wxr'), 'EVENTCONFIGMASTER')
        self.labels = {k: v.get('Text', '') for k, v in
                       template_objects(text('data/templates/guilabel.wxr'), 'GUILABELMASTER').items()}

    def script(self, path):
        return lua_subset.parse(self.files[f'data/scripts/{path}.lua'].decode('utf-8'))

    def event(self, name, edits=()):
        event = self.events[name]
        script = event['Script']
        for old, new in edits:
            if script.count(old) != 1:
                raise TranslateError(f'{name}: {old!r} is there {script.count(old)} times')
            script = script.replace(old, new)
        return event.get('LocationName', ''), lua_subset.parse(script)

    def text(self, key, depth=0):
        """A unistring with its `[:id]` includes and `<:str,id>` names resolved (a name is the speaker's name-plate
        string, "<:color,...><:font,1>Josh<:color,...><:font,0>", without its codes and in backticks: the X360 draws
        an inserted name in its plate colour, SHS draws backticked text in the emphasis colour); other codes kept."""
        if key not in self.strings:
            raise TranslateError(f'no unistring {key!r}')
        value = self.strings[key]
        if depth < 8:
            value = re.sub(r'\[:([^\]]+)\]', lambda m: self.text(m.group(1), depth + 1), value)
            value = re.sub(r'<:str,([^>]+)>',
                           lambda m: '`' + re.sub(r'<:[^>]*>', '', self.text(m.group(1), depth + 1)) + '`', value)
        return value


IMA_STEPS = (7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88,
             97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658,
             724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660,
             4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818,
             18500, 20350, 22385, 24623, 27086, 29794, 32767)
IMA_INDEX = (-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8)


def pcm_wav(data):
    """A RIFF WAVE as 16-bit PCM: the X360's effect sounds are mono IMA ADPCM (format 0x11), decoded here so the
    player needs no ADPCM codec; PCM passes through."""
    pos, fmt, body = 12, None, None
    while pos + 8 <= len(data):
        tag, size = data[pos:pos + 4], struct.unpack_from('<I', data, pos + 4)[0]
        if tag == b'fmt ':
            fmt = struct.unpack_from('<HHIIHH', data, pos + 8) + (data[pos + 8 + 16:pos + 8 + size],)
        elif tag == b'data':
            body = data[pos + 8:pos + 8 + size]
        pos += 8 + size + (size & 1)
    code, channels, rate, _, block, _, _ = fmt
    if code == 1:
        return data
    if code != 0x11 or channels != 1:
        raise TranslateError(f'unsupported WAV format {code:#x}, {channels} channels')
    out = bytearray()
    for start in range(0, len(body) - 3, block):
        chunk = body[start:start + block]
        sample, index = struct.unpack_from('<hB', chunk)
        out += struct.pack('<h', sample)
        for byte in chunk[4:]:
            for nibble in (byte & 15, byte >> 4):
                step = IMA_STEPS[index]
                diff = step >> 3
                if nibble & 1: diff += step >> 2                    # noqa: E701
                if nibble & 2: diff += step >> 1                    # noqa: E701
                if nibble & 4: diff += step                         # noqa: E701
                sample = max(-32768, min(32767, sample - diff if nibble & 8 else sample + diff))
                index = max(0, min(88, index + IMA_INDEX[nibble]))
                out += struct.pack('<h', sample)
    header = struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36 + len(out), b'WAVE', b'fmt ', 16, 1, 1, rate, rate * 2, 2, 16,
                         b'data', len(out))
    return header + bytes(out)


def emoticon_cells(png):
    """The first EFFECT_CELLS cells of the X360's square emoticon sheet (EFFECT_GRID x EFFECT_GRID), as PNG bytes."""
    from io import BytesIO
    from PIL import Image
    sheet = Image.open(BytesIO(png)).convert('RGBA')
    cell = sheet.width // EFFECT_GRID
    return [nr_art.png(sheet.crop(((i % EFFECT_GRID) * cell, (i // EFFECT_GRID) * cell,
                                   (i % EFFECT_GRID + 1) * cell, (i // EFFECT_GRID + 1) * cell)))
            for i in range(EFFECT_CELLS)]


PLAIN = str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"', '…': '...', '–': '-',
                       '—': '-', ' ': ' '})


def story_text(value, *, label=False):
    """The X360's formatting taken out: colour (`&:R G B;`, `<:color,..>`), size (`!:N;`), font (`<:font,N>`) and
    inline images (`{:...}`); line breaks
    become spaces, and a spaced ellipsis (". . .") is joined into "..." (onto the word it ends or starts a line
    with). Backticks (King of Diss's rhyme emphasis, inserted names) stay in dialogue, where SHS shows them as
    emphasis, and leave menu labels, where SHS would print them. Latin-1, as the creator compiles story text."""
    value = re.sub(r'&:\d+ \d+ \d+;|!:\d+;|\{:[^}]*\}|<:[^>]*>', '', value).replace('\r', '').replace('\n', ' ')
    value = re.sub(r'\.(?: *\.){2,}', '...', value.translate(PLAIN))
    value = re.sub(r' {2,}', ' ', value).strip()
    value = re.sub(r' +\.\.\.$', '...', re.sub(r'^\.\.\. +', '...', value))
    if label:
        value = value.replace('`', '')
    try:
        value.encode('latin-1')
    except UnicodeEncodeError as error:
        raise TranslateError(f'text outside Latin-1: {value!r}') from error
    return value


# -- Lua -> graph -----------------------------------------------------------------------------------------------------
def variable(dotted):
    """A script variable -> a creator variable: gameStats.kim -> kim, kimDialogs.side -> kim_side."""
    head, _, tail = dotted.partition('.')
    if head == 'gameStats' and tail and '.' not in tail:
        return tail
    m = re.fullmatch(r'(\w+)Dialogs', head)
    if m and tail and '.' not in tail:
        return f'{m.group(1)}_{tail}'
    return None


def expression(expr):
    """A Lua expression over script variables -> creator expression syntax."""
    kind = expr[0]
    if kind == 'num':
        if expr[1] != int(expr[1]):
            raise TranslateError(f'not an integer: {expr[1]}')
        return str(int(expr[1]))
    if kind == 'bool':
        return '1' if expr[1] else '0'
    if kind == 'nil':
        return '0'
    if kind in ('name', 'field', 'index'):
        name = variable(lua_subset.dotted(expr) or '')
        if name is None:
            raise TranslateError(f'not a story variable: {expr}')
        return name
    if kind == 'unop':
        op = {'not': 'not ', '-': '-'}.get(expr[1])
        if op is None:
            raise TranslateError(f'operator {expr[1]}')
        return f'{op}({expression(expr[2])})'
    if kind == 'binop':
        op = {'~=': '!=', '/': '//'}.get(expr[1], expr[1])
        if op not in ('or', 'and', '<', '>', '<=', '>=', '!=', '==', '+', '-', '*', '//', '%'):
            raise TranslateError(f'operator {expr[1]}')
        return f'({expression(expr[2])} {op} {expression(expr[3])})'
    raise TranslateError(f'expression {expr}')


def call_name(expr):
    return lua_subset.dotted(expr[1]) if expr[0] == 'callx' else None


def string_arg(args, index):
    if len(args) <= index:
        return None
    arg = args[index]
    if arg[0] == 'str':
        return arg[1]
    if arg[0] == 'callx' and call_name(arg) == 'ToUniString' and arg[2] and arg[2][0][0] == 'str':
        return arg[2][0][1]
    return None


class Builder:
    """Walks the scripts in order, appending graph nodes. `pending` holds the open exits, (node id, slot): 'next',
    'otherwise' or ('option', i); the next node created takes them all."""

    def __init__(self, proto: Prototype, story: Story, music=None, chained=()):
        self.proto, self.story, self.music = proto, story, music or {}
        self.chained = set(chained)         # loop cues an intro already runs into (MUSIC_INTRO / MUSIC_LOOP)
        self.nodes, self.pending, self.count = [], [], 0
        self.speaker = None
        self.emotions = {}
        self.choices = []
        self.choice_emotions = {}
        self.conditions = []
        self.event_starts = {}
        self.hub = None
        self.gameover = False
        self.bubble = 0                 # the open dialogue's OpenDialog type (SING_TYPE: the sing bubble)
        self.thought = False            # the open dialogue is a think bubble
        self.effects = []               # (character, emoticon effect) waiting for the next line
        self.effects_skipped = 0
        self.mixes_used, self.sounds_used = set(), set()    # what translate() embeds (MIXES, SCRIPT_SOUNDS)
        self.left_chain = False         # a script cue has taken over from the intro-and-loop pair
        self.spoke = False              # a line since the last dialogue closed (dialogue_closed)
        self.sounds = {}                # effect -> its embedded sound's ID (translate() fills it)
        self.objective_sound = None     # OBJECTIVE_SOUND's ID, when embedded
        self.line_start = None          # the first node of the latest line (its effect's score node, or the line)
        self.line_exit = None           # `pending` as that line left it
        self.transitions = 0            # lines given a transition (transition_into)
        self.cast = {c.id: c for c in story.cast}
        self.backgrounds = {}           # New Rules location -> its background's asset ID
        self.scene_backgrounds = {}     # the prototype's own: location or location_<who> -> asset ID
        self.location = None

    # graph plumbing
    def add(self, kind, **fields):
        self.count += 1
        node = Node(f'n{self.count}', kind, **fields)
        self.nodes.append(node)
        self.link(node.id)
        self.pending = [] if kind in ('end', 'choice', 'branch') else [(node.id, 'next')]
        return node

    def link(self, target):
        by_id = {n.id: n for n in self.nodes}
        for node_id, slot in self.pending:
            node = by_id[node_id]
            if slot == 'next':
                node.next = target
            elif slot == 'otherwise':
                node.otherwise = target
            else:
                node.options[slot[1]].target = target
        self.pending = []

    def insert_before(self, target, kind, **fields):
        """A node spliced in ahead of an already-linked one: everything that led to `target` leads to it instead."""
        self.count += 1
        node = Node(f'n{self.count}', kind, **fields)
        for other in self.nodes:
            if other.next == target:
                other.next = node.id
            if other.otherwise == target:
                other.otherwise = node.id
            for option in other.options or ():
                if option.target == target:
                    option.target = node.id
        for name, start in self.event_starts.items():
            if start == target:
                self.event_starts[name] = node.id
        node.next = target
        self.nodes.append(node)
        return node

    # statements
    def block(self, statements):
        for statement in statements:
            self.statement(statement)

    def statement(self, s):
        kind = s[0]
        if kind == 'call':
            self.call(s[1])
        elif kind == 'assign':
            for target, value in zip(s[1], s[2]):
                self.assign(target, value)
        elif kind == 'if':
            self.branch(s[1], s[2])
        elif kind in ('while', 'local', 'function', 'repeat'):
            pass                    # waits, helpers and locals only drive the presentation
        elif kind == 'do':
            self.block(s[1])
        else:
            raise TranslateError(f'statement {kind}')

    def assign(self, target, value):
        name = lua_subset.dotted(target) or ''
        if name == 'scene.level.Resources.0' or target[0] == 'index' and lua_subset.dotted(target[1]) == \
                'scene.level.Resources':
            cue = value[1] if value[0] == 'str' else ''
            if cue in self.story.script_sounds:
                self.play_sound(self.story.script_sounds[cue])
                return
            if cue.startswith('SNFX:music/') and cue[11:] in self.chained:
                if self.left_chain:         # back from another cue; otherwise the runtime runs the intro into this loop
                    self.left_chain = False
                    self.add('music', params={'resource': MUSIC_LOOP, 'loop': True})
                return
            if cue.startswith('SNFX:music/') and cue[11:] in self.story.script_music:
                if self.play_mix(self.story.script_music[cue[11:]]):
                    self.left_chain = True
                return
            if cue.startswith('SNFX:music/') and cue[11:] in self.music:
                self.add('music', params={'resource': self.music[cue[11:]], 'loop': True})
            return
        if name.endswith('.gameovertext.Text') and self.gameover:
            key = string_arg([value], 0)
            text = self.proto.text(key[2:-1]) if key and key.startswith('[:') else key
            if self.hub is not None:            # a story with objectives (the hub lists them)
                self.objective_tally()
            self.add('message', text=story_text(text), params={'title': '', 'flag': 0})
            self.add('end')
            return
        var = variable(name)
        if var is None or value[0] == 'table' or (var in GUI_STATE and var not in self.story.keep_state):
            return
        follows_line = self.line_start is not None and self.pending == self.line_exit
        self.add('set', variable=var, params={'expression': expression(value)})
        m = re.fullmatch(r'check([123])', var)
        if m and value == ('bool', True):
            # SHS shows a notice with the next line, and each conversation goes straight back to the hub's choice,
            # which would hold it to the next talk: when the objective comes straight after a line, it goes ahead
            # of that line instead. With the X360's success sound.
            put = (lambda kind, **f: self.insert_before(self.line_start, kind, **f)) if follows_line else self.add
            notice = put('notice', text='Objective Complete')
            if self.objective_sound is not None:
                put('sound', params={'resource': self.objective_sound})
            if follows_line:
                self.line_start = notice.id

    def objective_tally(self):
        """Narration: how many objectives were checked off, then TALLY_ALL or TALLY_SOME."""
        total = len(OBJECTIVE_LABELS)
        count = ' + '.join(f'check{i}' for i in range(1, total + 1))
        self.add('set', variable='objectives_done', params={'expression': f'({count})'})
        ends = []
        for n in range(total, -1, -1):
            if n:
                node = self.add('branch', params={'expression': f'(objectives_done == {n})'})
                self.pending = [(node.id, 'next')]
            self.add('dialogue', text=TALLY_TEXT.format(n, total))
            self.add('dialogue', text=TALLY_ALL if n == total else TALLY_SOME)
            ends += self.pending
            if n:
                self.pending = [(node.id, 'otherwise')]
        self.pending = ends

    def transition_into(self, condition):
        """SHS plays a queued transition when the next panel is dismissed, so the transition into an event goes ahead
        of each line that can be the last before it (under the condition the event runs on): that line leaves through
        it, and the event's first line comes in through it."""
        by_id = {n.id: n for n in self.nodes}
        leads = {}
        for node in self.nodes:
            for target in [node.next, node.otherwise] + [o.target for o in node.options or ()]:
                if target:
                    leads.setdefault(target, []).append(node.id)
        lines, seen, todo = [], set(), [node_id for node_id, _ in self.pending]
        while todo:
            node_id = todo.pop()
            if node_id in seen:
                continue
            seen.add(node_id)
            node = by_id[node_id]
            if node.kind == 'dialogue':
                lines.append(node_id)
            elif node.kind == 'choice':
                # Only through an answer test's fall-through (`if choice == 0 ... elseif choice == 1 ... end`), which
                # no answer takes; x360_check confirms every played path's transition.
                continue
            elif node.kind in ('message', 'end'):
                raise TranslateError(f'{node.kind} {node_id} comes between a transition and its last line')
            else:
                todo += leads.get(node_id, [])
        def last(line):                         # no line can follow it before the event (or the hub's choice)
            todo, walked = [by_id[line].next], set()
            while todo:
                node_id = todo.pop()
                if not node_id or node_id in walked:
                    continue
                walked.add(node_id)
                node = by_id[node_id]
                if node.kind == 'dialogue':
                    return False
                if node.kind != 'choice':
                    todo += [node.next, node.otherwise] + [o.target for o in node.options or ()]
            return True
        # A line that another can follow was only reached back through a fall-through no value takes (Kim's
        # `kim >= 5` / `kim <= -5` / in between): it is never the last.
        lines = [line for line in lines if last(line)]
        for line in sorted(lines, key=lambda node_id: int(node_id[1:])):
            fade = self.insert_before(line, 'transition', params={'selector': SCENE_TRANSITION})
            test = self.insert_before(fade.id, 'branch', params={'expression': condition})
            test.otherwise = line
        return lines

    def branch(self, arms, otherwise):
        # `if gameStats == nil then gameStats = {} end` and the like only set up tables.
        if len(arms) == 1 and otherwise is None and arms[0][0][0] == 'binop' and arms[0][0][3] == ('nil',):
            if lua_subset.dotted(arms[0][0][2]) in ('gameStats', 'gameStats.tod'):
                return
        # Dating Beth's events open `if gameStats ~= nil then ... else gameStats = {} ... end`: the table always
        # exists by then (the first event makes it), so the first arm is the one that runs.
        if len(arms) == 1 and arms[0][0][0] == 'binop' and arms[0][0][1] == '~=' and arms[0][0][3] == ('nil',) \
                and lua_subset.dotted(arms[0][0][2]) == 'gameStats':
            self.block(arms[0][1])
            return
        (cond, body), rest = arms[0], arms[1:]
        if self.collecting and all(
                st[0] == 'call' and call_name(st[1]) == 'gameSHS.AddChoices' for st in body) and not rest \
                and otherwise is None:
            self.conditions.append(expression(cond))
            self.block(body)
            self.conditions.pop()
            return
        node = self.add('branch', params={'expression': expression(cond)})
        saved = dict(self.emotions)
        self.pending = [(node.id, 'next')]
        m = self.choice_test(cond)
        if m is not None and m in self.choice_emotions:
            self.emotions.update(self.choice_emotions[m])
        self.block(body)
        ends = self.pending
        self.emotions = dict(saved)
        self.pending = [(node.id, 'otherwise')]
        if rest:
            self.branch(rest, otherwise)
        elif otherwise:
            self.block(otherwise)
        self.emotions = saved
        self.pending = ends + self.pending

    @staticmethod
    def choice_test(cond):
        if cond[0] == 'binop' and cond[1] == '==' and lua_subset.dotted(cond[2]) == 'gameStats.choice' \
                and cond[3][0] == 'num':
            return int(cond[3][1])
        return None

    collecting = False

    def play_sound(self, sound):
        if sound[0] in self.proto.files:
            self.sounds_used.add(sound)
            self.add('sound', params={'resource': sound[1]})

    def play_mix(self, key):
        """Starts a track of MIXES if the pak has its files; whether it did."""
        resource, layers = MIXES[key]
        if not all(path in self.proto.files for path, _ in layers):
            return False
        self.mixes_used.add(key)
        self.add('music', params={'resource': resource, 'loop': True})
        return True

    def call(self, expr):
        if expr[0] == 'method':
            return
        name, args = call_name(expr), expr[2]
        if name in ('scene.level.CreateFx', 'camera.CreateFx'):
            cue = string_arg(args, 0)
            sound = self.story.script_sounds.get(cue) or SCRIPT_SOUNDS.get(cue)
            if sound is not None:
                self.play_sound(sound)
            return
        effect = re.fullmatch(r'scene\.(\w+)\.CreateFx', name or '')
        if effect:                              # an emoticon over a character, shown with their next line
            fx = (string_arg(args, 0) or '').rpartition('hud/emoticon/')[2]
            if fx in X360_EFFECTS:
                self.effects.append((effect.group(1), X360_EFFECTS[fx]))
            return
        if self.story.diss_rounds and name in ('DissComment', 'dissTutorial', 'SpeedDiss'):
            {'DissComment': self.diss_comment, 'dissTutorial': self.diss_round, 'SpeedDiss': self.speed_diss}[name]()
            return
        if name is None or IGNORED_CALLS.match(name):
            return
        if name == 'OpenDialog':
            self.speaker = string_arg(args, 0)
            self.bubble = int(args[1][1]) if len(args) > 1 and args[1][0] == 'num' else 0
        elif name == 'CloseDialog':
            self.speaker = None
            self.dialogue_closed()
        elif name == 'DialogText':
            self.line(self.speaker, string_arg(args, 0))
        elif name == 'Dialog':
            self.bubble = 0                     # the older call names its bubble group; no sing type
            self.thought = '/think/' in (string_arg(args, 1) or '')
            self.line(string_arg(args, 0), string_arg(args, 3))
            self.thought = False
            self.dialogue_closed()
        elif name == 'gameSHS.OpenDialog':      # MS3's form (Dating Beth): (who, bubble group, entrance[, ...])
            self.speaker, self.bubble = string_arg(args, 0), 0
            self.thought = '/think/' in (string_arg(args, 1) or '')
        elif name == 'gameSHS.CloseDialog':
            self.speaker, self.thought = None, False
            self.dialogue_closed()
        elif name == 'gameSHS.SetDialogText':
            self.line(self.speaker, string_arg(args, 0))
        elif name in MINIGAME_CALLS:
            self.minigame(name)
        elif name == 'QuitGame':
            self.add('end')
        elif name == 'gameSHS.SetCharacterEmotion':
            self.emotions[string_arg(args, 0)] = string_arg(args, 1)
        elif name == 'gameSHS.ClearChoices':
            self.choices, self.collecting = [], True
        elif name == 'gameSHS.AddChoices':
            # MS4: (text, gui, preview script, action); MS3 (Dating Beth): (text, choice GUI group, action)
            preview, action = (string_arg(args, 2), string_arg(args, 3)) if len(args) >= 4 else ('', string_arg(args, 2))
            self.choices.append((string_arg(args, 0), preview or '', action or '', ' and '.join(self.conditions)))
        elif name == 'gameSHS.OpenChoice':
            self.choice()
        elif name == 'RunScript':
            path = string_arg(args, 0)
            if path.startswith('dialogs/'):
                self.block(self.proto.script(path))
        elif name in ('GuiScreen.AddControl', 'guiscreen.AddControl'):
            group = string_arg(args, 1) or ''
            if group == 'GGRP:hud/selection/main':
                self.open_hub()
            elif group == 'GGRP:hud/gameover/main':
                self.gameover = True
        elif name == 'game.RunEvent':
            event = string_arg(args, 0)
            if event in TRANSITION_EVENTS:
                self.transitions += len(self.transition_into(TRANSITION_EVENTS[event]))
            self.run_event(event)
        else:
            raise TranslateError(f'call {name}')

    def diss_comment(self):
        """One of Josh's five rhymes on his way to practise, at random, as DissComment has it."""
        self.add('random', params={'bound': len(DISS_COMMENTS), 'result': 'comment'})
        ends = []
        for i, key in enumerate(DISS_COMMENTS):
            test = self.add('branch', params={'expression': f'(comment == {i})'})
            self.pending = [(test.id, 'next')]
            self.line('josh', key)
            self.dialogue_closed()
            ends += self.pending
            self.pending = [(test.id, 'otherwise')]
        self.pending += ends

    def diss_round(self):
        """A practice round: Diss Practice where the player has it and its switch is on, with its tutorial the first
        time, or the word game; then what Diss Practice does when one ends (PRACTICE_END)."""
        self.add('minigames_available', params={'result': 'real_minigames'})
        real = self.add('branch', params={'expression': '(real_minigames == 1)'})
        self.pending = [(real.id, 'next')]
        first = self.add('branch', params={'expression': '(dissPractice == 0)'})
        self.pending = [(first.id, 'next')]
        self.add('x360_diss', params={'result': 'diss_score', 'tutorial': 1})
        ends = self.pending
        self.pending = [(first.id, 'otherwise')]
        self.add('x360_diss', params={'result': 'diss_score', 'tutorial': 0})
        self.pending += ends
        # The tutorial is shown once. The script's own line saying so follows its call to the practice, which here is
        # the whole round and every way on from it, so it was never reached (audit OG-5).
        self.add('set', variable='dissPractice', params={'expression': '-1'})
        self.add('set', variable='diss_passed', params={'expression': f'(diss_score > {DISS_PASS})'})
        ends = self.pending
        self.pending = [(real.id, 'otherwise')]
        self.add('word_game', text=DISS_PRACTICE['text'], params={k: v for k, v in DISS_PRACTICE.items() if k != 'text'})
        self.add('set', variable='diss_passed', params={'expression': f'({WORD_GAME_PASSED})'})
        self.pending += ends
        self.block(lua_subset.parse(PRACTICE_END))

    def speed_diss(self):
        """The battle: the real Diss Battle (x360_battle) where the player has it and its switch is on, to `dissdown`, its
        grade won at Spike's 7 (flow set to SPEED_DISS_WIN or 0, as the scene's script reads it); otherwise the speed
        diss, as before."""
        self.add('minigames_available', params={'result': 'real_minigames', 'for': 'x360_battle'})
        real = self.add('branch', params={'expression': '(real_minigames == 1)'})
        self.pending = [(real.id, 'next')]
        self.play_mix(BATTLE_MUSIC)
        self.add('x360_battle', params={'result': 'battle_grade', 'bonus': BATTLE_BONUS, 'tutorial': 1,
                                        'rounds': battle_rounds()})
        won = self.add('branch', params={'expression': f'(battle_grade >= {BATTLE_TARGET})'})
        self.pending = [(won.id, 'next')]
        self.add('set', variable='flow', params={'expression': str(SPEED_DISS_WIN)})
        ends = self.pending
        self.pending = [(won.id, 'otherwise')]
        self.add('set', variable='flow', params={'expression': '0'})
        self.pending += ends
        if self.story.event_music.get(BATTLE_EVENT):               # back to the scene's own music
            self.play_mix(self.story.event_music[BATTLE_EVENT])
        ends = self.pending
        self.pending = [(real.id, 'otherwise')]
        self.speed_diss_rounds()
        self.pending += ends

    def speed_diss_rounds(self):
        """The battle's speed diss (SPIKE_ROUNDS): the timed rounds until ten hits or three misses, or they run out. A
        round timed out counts as a miss: its timer picks a wrong answer."""
        for name in ('flow', 'miss'):
            self.add('set', variable=name, params={'expression': '0'})
        ends = []
        for word, options, answer in SPIKE_ROUNDS:
            test = self.add('branch', params={'expression':
                                              f'((flow >= {SPEED_DISS_HITS}) or (miss >= {SPEED_DISS_MISSES}))'})
            ends.append((test.id, 'next'))
            self.pending = [(test.id, 'otherwise')]
            wrong = [i for i in range(len(options)) if i != answer]
            node = self.add('choice', speaker=SPEED_DISS_TITLE, theme=1, character=self.story.player,
                            text=SPEED_DISS_PROMPT.format(hits=SPEED_DISS_HITS, misses=SPEED_DISS_MISSES,
                                                          word=word.capitalize()),
                            options=[Choice(option.capitalize()) for option in options],
                            timeout_ms=SPEED_DISS_MS, timeout_option=wrong[0])
            self.pending = [(node.id, ('option', answer))]
            self.add('set', variable='flow', params={'expression': '(flow + 1)'})
            self.play_sound(WHOOSH_SOUND)
            right = self.pending
            self.pending = [(node.id, ('option', i)) for i in wrong]
            self.add('set', variable='miss', params={'expression': '(miss + 1)'})
            self.play_sound(FAIL_SOUND)
            self.pending += right
        self.pending += ends

    def jewel_puzzle(self):
        """The jewel puzzle where the player has it and its switch is on. Nothing in the story reads its score."""
        self.add('minigames_available', params={'result': 'real_minigames'})
        test = self.add('branch', params={'expression': '(real_minigames == 1)'})
        self.pending = [(test.id, 'next')]
        self.add('x360_puzzle', params={'result': 'puzzle_score'})
        self.pending += [(test.id, 'otherwise')]

    def minigame(self, name):
        """Dating Beth's slot machine and leash power bar, as SHS word games (SLOT_MACHINE, BUTTON_SMASH), whose
        score sets the script's choice: the slot machine's points by SLOT_MACHINE_LEVELS (the real one's bulbs too,
        where the player has it and its switch is on), the leash won (1) at BUTTON_SMASH_WIN or better (the real one
        sets it for itself)."""
        slot = name == 'gameSHS.RunSlotMachineMinigame'
        game, levels, below = ((SLOT_MACHINE, SLOT_MACHINE_LEVELS, 0) if slot
                               else (BUTTON_SMASH, ((BUTTON_SMASH_WIN, 1),), 0))
        self.add('minigames_available', params={'result': 'real_minigames'})
        test = self.add('branch', params={'expression': '(real_minigames == 1)'})
        self.pending = [(test.id, 'next')]
        self.add('x360_slot' if slot else 'x360_leash', params={'result': game['result'] if slot else 'choice'})
        real = self.pending
        self.pending = [(test.id, 'otherwise')]
        self.add('word_game', params=dict(game))
        if slot:
            self.pending += real
            real = []
        ends = real
        for least, points in levels:            # the first level the score reaches
            test = self.add('branch', params={'expression': f"({game['result']} >= {least})"})
            self.pending = [(test.id, 'next')]
            self.add('set', variable='choice', params={'expression': str(points)})
            ends += self.pending
            self.pending = [(test.id, 'otherwise')]
        self.add('set', variable='choice', params={'expression': str(below)})
        self.pending += ends

    def dialogue_closed(self):
        """CLOSE_SOUND, once a dialogue that said something closes. A notice after it still goes ahead of the line."""
        if not self.spoke or CLOSE_SOUND[0] not in self.proto.files:
            self.spoke = False
            return
        self.spoke = False
        after_line = self.pending == self.line_exit
        self.sounds_used.add(CLOSE_SOUND)
        self.add('sound', params={'resource': CLOSE_SOUND[1]})
        if after_line:
            self.line_exit = self.pending

    def line(self, who, key):
        self.spoke = True
        raw = self.proto.text(key)
        colour = re.match(r'&:(\d+ \d+ \d+);', raw)
        if not who and colour and colour.group(1) in self.story.voices:
            who = self.story.voices[colour.group(1)]
        text = story_text(raw)
        if self.bubble == SING_TYPE:            # the sing bubble: SHS frames a song line in its music notes
            text = f'{SING_MARK} {text} {SING_MARK}'
        if self.thought:                        # a think bubble: in parentheses, as SHS (and BREW's original) write thoughts
            if not (text.startswith('(') and text.endswith(')')):       # (one has its own: "((Sniff.))", audit OG-6)
                text = f'({text})'
        effects, self.effects = self.effects, []
        self.line_start = f'n{self.count + 1}'
        if not who:
            self.add('dialogue', text=text)
            self.line_exit = self.pending
            return
        if who not in self.cast:
            raise TranslateError(f'speaker {who!r} has no cast entry')
        emotion = self.emotions.get(who, 'neutral')
        if emotion not in EMOTION:
            raise TranslateError(f'emotion {emotion!r}')
        # Only the speaker's portrait is on screen: an emoticon on anyone else is left out (counted).
        mine = [number for target, number in effects if target == who]
        self.effects_skipped += len(effects) - len(mine)
        if mine:
            number = mine[-1]
            self.add('score', params={'owner': 0, 'key': EFFECT_KEY, 'operation': 'set', 'value': number,
                                      'notification': '', 'result': 'effect'})
            if number in self.sounds:
                self.add('sound', params={'resource': self.sounds[number]})
        self.add('dialogue', text=text, character=who, expression=EMOTION[emotion])
        if mine:
            self.add('score', params={'owner': 0, 'key': EFFECT_KEY, 'operation': 'set', 'value': 0,
                                      'notification': '', 'result': 'effect'})
        self.line_exit = self.pending

    def choice(self):
        options = self.choices
        self.collecting = False
        if not 2 <= len(options) <= 8:
            raise TranslateError(f'{len(options)} choice options')
        # Dating Beth's options are BREW's menu split into buttons, "A. ...", "B. ...": SHS lists them unlettered.
        node = self.add('choice', text=CHOICE_TITLE, character=self.story.player, theme=1,
                        options=[Choice(re.sub(r'^[A-H]\.\s+', '', story_text(
                            self.proto.text(t[2:-1]) if t.startswith('[:') else t, label=True)), '', cond)
                            for t, _, _, cond in options])
        ends, self.choice_emotions = [], {}
        for i, (_, preview, real, _) in enumerate(options):
            self.pending = [(node.id, ('option', i))]
            before = dict(self.emotions)
            for statement in lua_subset.parse(preview):
                if statement[0] == 'call' and call_name(statement[1]) == 'gameSHS.SetCharacterEmotion':
                    self.call(statement[1])
            value = None
            for statement in lua_subset.parse(real):
                if statement[0] == 'assign' and lua_subset.dotted(statement[1][0]) == 'gameStats.choice':
                    v = statement[2][0]                         # a number, or minus one (Dating Beth: -1)
                    value = int(v[1]) if v[0] == 'num' else -int(v[2][1]) if v[0] == 'unop' and v[2][0] == 'num' \
                        else None
                self.statement(statement)
            if value is not None:
                self.choice_emotions[value] = {k: v for k, v in self.emotions.items() if before.get(k) != v}
            self.emotions = before
            ends += self.pending
        self.pending = ends
        self.choices = []

    def open_hub(self):
        if self.hub is not None:
            self.link(self.hub)
            return
        if self.story.opening:
            self.add('cutscene_available', params={'result': 'real_cutscene'})
            test = self.add('branch', params={'expression': '(real_cutscene == 1)'})
            self.pending = [(test.id, 'next')]
            self.add('transition', params={'selector': SCENE_TRANSITION})       # (runs as its last press ends it)
            self.add('cutscene', params={'spec': self.story.opening})
            self.pending += [(test.id, 'otherwise')]
        labels = [story_text(self.proto.labels[key]) for key in OBJECTIVE_LABELS]
        self.add('message', text='\n'.join(f'- {label}' for label in labels), params={'title': 'Objectives',
                                                                                    'flag': 0})
        # With the prototype's own backgrounds (scene_backgrounds), the hub shows the location's overview, and every
        # return from a talk passes through it, so the talk's background crossfades back.
        location = self.location        # a talk can run the next event (changing self.location) before the others
        entry = self.scene_background(location)
        hub = self.add('choice', text=HUB_TITLE, character=self.story.player, theme=1,
                       options=[Choice(name, '', f'(minSel <= {i}) and ({i} <= maxSel)')
                                for i, (name, _) in enumerate(HUB, 1)])
        self.hub = entry.id if entry is not None else hub.id
        ends = []
        for i, (_, who) in enumerate(HUB):
            self.pending = [(hub.id, ('option', i))]
            self.emotions, self.speaker = dict(self.emotions), None
            self.scene_background(f'{location}_{who}')              # the shot behind whoever Josh talks to
            self.block(self.proto.script(f'dialogs/{who}/dialog_001'))
            ends += self.pending
        self.pending = ends

    def scene_background(self, key):
        """A background node for one of the prototype's own backgrounds, if the translation has that one."""
        if key not in self.scene_backgrounds:
            return None
        return self.add('background', asset=self.scene_backgrounds[key], params={'variant': 0})

    def run_event(self, name):
        if name in self.event_starts:
            self.link(self.event_starts[name])
            return
        location, script = self.proto.event(name, self.story.script_edits.get(name, ()))
        if location not in self.story.locations:
            raise TranslateError(f'{name}: location {location!r} has no background')
        self.location = location
        node = self.scene_background(self.story.event_scenes.get(name, location)) or self.add(
            'background', asset=self.backgrounds[self.story.locations[location]], params={'variant': 0})
        self.event_starts[name] = node.id
        if location in self.story.level_music:
            self.play_mix(self.story.level_music[location])
        if self.story.event_music.get(name) == '':
            self.add('stop_audio', params={'channel': 0})
        elif name in self.story.event_music:
            self.play_mix(self.story.event_music[name])
        self.block(script)


def at_volume(wav, volume):
    """A 16-bit PCM WAVE (pcm_wav's) at a SOUNDMASTER Volume; what isn't one as it is, as pcm_wav leaves it."""
    import io
    import wave
    import numpy as np
    if wav[:4] != b'RIFF':
        return wav
    with wave.open(io.BytesIO(wav)) as reader:
        params, frames = reader.getparams(), reader.readframes(reader.getnframes())
    out = io.BytesIO()
    with wave.open(out, 'wb') as writer:
        writer.setparams(params)
        writer.writeframes((np.frombuffer(frames, '<i2') * (volume / 127)).astype('<i2').tobytes())
    return out.getvalue()


def even_level(intro, loop, window_s=2.0, settle_s=4.0, peak=0.89):
    """(intro, loop) 16-bit WAV bytes at one level (owner, 2026-10-26: Day of Diss's dont_trust_me opens loud, scoring
    the prototype's cutscene, then settles at the loop's level). The intro is turned down, never up, wherever its
    loudness over `window_s` passes the loop's, through a gain smoothed over the same window; over its last
    `settle_s` the gain eases to 1, so the intro still meets the loop exactly. Then both take one shared gain that puts
    the louder peak at `peak` (as midi_render's renders)."""
    import io
    import wave
    import numpy as np

    def read(data):
        with wave.open(io.BytesIO(data)) as clip:
            params = clip.getparams()
            samples = np.frombuffer(clip.readframes(params.nframes), '<i2').astype(np.float64) / 32768
        return samples.reshape(-1, params.nchannels), params

    def average(values, n):
        sums = np.concatenate(([0.0], np.cumsum(values)))
        low = np.clip(np.arange(len(values)) - n // 2, 0, len(values))
        high = np.clip(np.arange(len(values)) + n // 2 + 1, 0, len(values))
        return (sums[high] - sums[low]) / (high - low)

    def write(samples, params):
        out = io.BytesIO()
        with wave.open(out, 'wb') as clip:
            clip.setparams(params)
            clip.writeframes((np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes())
        return out.getvalue()

    a, a_params = read(intro)
    b, b_params = read(loop)
    target = np.sqrt((b ** 2).mean())
    n = max(1, int(window_s * a_params.framerate))
    loudness = np.sqrt(average((a ** 2).mean(axis=1), n))
    gain = average(np.minimum(1.0, target / np.maximum(loudness, 1e-9)), n)
    tail = min(len(gain), int(settle_s * a_params.framerate))
    if tail:
        gain[-tail:] = gain[-tail:] + (1.0 - gain[-tail:]) * np.linspace(0, 1, tail)
    a = a * gain[:, None]
    shared = peak / max(np.abs(a).max(), np.abs(b).max())
    return write(a * shared, a_params), write(b * shared, b_params)


def decoded(data, rate, channels):
    """Audio bytes (anything ffmpeg reads) as floats, (frames, channels)."""
    import numpy as np
    pcm = _ffmpeg(['-i', 'pipe:0', '-f', 's16le', '-acodec', 'pcm_s16le', '-ar', str(rate), '-ac', str(channels), 'pipe:1'], data)
    return (np.frombuffer(pcm, '<i2').astype(np.float64) / 32768).reshape(-1, channels)


def _ffmpeg(arguments, data):
    import shutil
    import subprocess
    ffmpeg = shutil.which('ffmpeg')
    if ffmpeg is None:
        raise TranslateError('the X360 stories\' mixed music needs ffmpeg on PATH')
    return subprocess.run([ffmpeg, '-v', 'error', *arguments], input=data, capture_output=True, check=True).stdout


_mix_cache = {}


def mix_track(files, key):
    """MIXES[key] as an MP3: its layers at their Volumes, the ambience repeating under the music, all brought up by what
    puts the music alone at MIX_RMS or MIX_PEAK, whichever comes first (at their literal Volumes `freedom` was far under
    the player's other music). The same files always give the same bytes (the stories share them in the addon)."""
    import numpy as np

    def layered(layers):
        music = None
        for path, volume in layers:
            samples = decoded(files[path], MIX_RATE, 2) * (volume / 127)
            if music is None:
                music = samples
            else:
                music = music + np.resize(samples, music.shape)     # (repeats whole frames: both have two channels)
        return music
    if key not in _mix_cache:
        layers = (MIXES.get(key) or ADDON_MIXES[key])[1]
        music = layered(layers[:1])
        gain = min(MIX_PEAK / max(np.abs(music).max(), 1e-9), MIX_RMS / max(np.sqrt((music ** 2).mean()), 1e-9))
        samples = limited(layered(layers) * gain)
        if key in LOOP_ENDS:
            # The cut, its first LOOP_BLEND_S blended in from what followed the cut point: the end runs on into the
            # start as it ran on in the original, with no step at the seam (dissdown's ends were 0.47 apart, more than
            # any step inside it: a click each time round). The loop keeps its length.
            end = round(LOOP_ENDS[key] * MIX_RATE)
            blend = min(round(LOOP_BLEND_S * MIX_RATE), len(samples) - end)
            weight = np.linspace(0.0, 1.0, blend, endpoint=False)[:, None]
            start = samples[:blend] * weight + samples[end:end + blend] * (1 - weight)
            samples = np.concatenate([start, samples[blend:end]])
            _mix_cache[key] = wav_bytes(samples)
            return _mix_cache[key]
        pcm = (samples * 32767).astype('<i2').tobytes()
        _mix_cache[key] = _ffmpeg(['-f', 's16le', '-ar', str(MIX_RATE), '-ac', '2', '-i', 'pipe:0', '-f', 'mp3',
                                   '-acodec', 'libmp3lame', '-b:a', MIX_BITRATE, '-write_xing', '0',
                                   '-id3v2_version', '0', 'pipe:1'], pcm)
    return _mix_cache[key]


def wav_bytes(samples):
    """Floats (frames, 2) at MIX_RATE as a 16-bit WAV."""
    import io
    import wave
    out = io.BytesIO()
    with wave.open(out, 'wb') as clip:
        clip.setnchannels(2)
        clip.setsampwidth(2)
        clip.setframerate(MIX_RATE)
        clip.writeframes((samples * 32767).round().astype('<i2').tobytes())
    return out.getvalue()


def limited(samples):
    """Peaks over MIX_KNEE rounded off below MIX_PEAK; everything under it untouched (a dog's bark over the music)."""
    import numpy as np
    over = np.abs(samples) > MIX_KNEE
    room = MIX_PEAK - MIX_KNEE
    out = samples.copy()
    out[over] = np.sign(samples[over]) * (MIX_KNEE + room * np.tanh((np.abs(samples[over]) - MIX_KNEE) / room))
    return out


def with_ambience(intro, loop, ambience, level):
    """An evened intro and loop (WAV bytes) with an ambience repeating under both, running on from the intro into the
    loop, its loudness `level` times the loop's. The music keeps its level; the sum's peaks are rounded off (limited)."""
    import io
    import wave
    import numpy as np

    def read(data):
        with wave.open(io.BytesIO(data)) as clip:
            params = clip.getparams()
            samples = np.frombuffer(clip.readframes(params.nframes), '<i2').astype(np.float64) / 32768
        return samples.reshape(-1, params.nchannels), params

    def write(samples, params):
        out = io.BytesIO()
        with wave.open(out, 'wb') as clip:
            clip.setparams(params)
            clip.writeframes((np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes())
        return out.getvalue()
    a, a_params = read(intro)
    b, b_params = read(loop)
    layer = decoded(ambience, a_params.framerate, a_params.nchannels)
    layer = layer * level * np.sqrt((b ** 2).mean()) / max(np.sqrt((layer ** 2).mean()), 1e-9)
    over = np.resize(layer, (len(a) + len(b), a_params.nchannels))
    return write(limited(a + over[:len(a)]), a_params), write(limited(b + over[len(a):]), b_params)


def music_assets(files, music, ambience=None):
    """Assets for the prototype's own music (cue -> bytes), each cue mapped in `music` to its resource. A cue with a
    `<cue>_loop` file is an intro the runtime runs into that loop without a gap (MUSIC_INTRO into MUSIC_LOOP, shs
    profile TRANSLATED_MUSIC_LOOPS): only the intro is started, and the prototype's later switch to the loop cue is
    left to the runtime (the returned `chained` cues). A WAV pair is brought to one level first (even_level), and
    takes `ambience` ((bytes, volume)) under it. Any other cue takes the next ID from MUSIC_OTHER."""
    assets, chained, other = [], set(), MUSIC_OTHER
    for cue, data in sorted(files.items()):
        if cue.endswith('_loop') and cue[:-5] in files:
            continue
        if cue + '_loop' in files:
            if chained:
                raise TranslateError('only one intro and loop pair has IDs of its own (MUSIC_INTRO, MUSIC_LOOP)')
            loop = files[cue + '_loop']
            if data[:4] == b'RIFF' and loop[:4] == b'RIFF':
                data, loop = even_level(data, loop)            # the WAVs, at one level
                if ambience is not None:
                    data, loop = with_ambience(data, loop, *ambience)
            assets += [Asset(MUSIC_INTRO, f'music {cue}', data), Asset(MUSIC_LOOP, f'music {cue}_loop', loop)]
            music[cue] = MUSIC_INTRO
            chained.add(cue + '_loop')
        else:
            assets.append(Asset(other, f'music {cue}', data))
            music[cue], other = other, other + 1
    return assets, chained


def rendered_portraits(folder, story):
    """cast id -> its five portraits from a folder of x360_portrait.py renders (<id>_<emotion>.png, SHS HD-sized; or
    the catalogue's layout, <id>/<id>_<emotion>.png), in SHS's slot order (RENDERED_EMOTIONS). A placeholder (Mom Ryan,
    Spike...) has only its neutral, in all five slots; other cast members without all five are left out."""
    from PIL import Image
    folder, out = Path(folder), {}
    for cast in story.cast:
        name = story.renders.get(cast.id, cast.id)
        for where in (folder, folder / name):
            paths = [where / f'{name}_{emotion}.png' for emotion in RENDERED_EMOTIONS]
            if all(p.exists() for p in paths):
                out[cast.id] = [Image.open(p).convert('RGBA') for p in paths]
                break
            if story.event_scenes and paths[0].exists():
                out[cast.id] = [Image.open(paths[0]).convert('RGBA')] * len(paths)
                break
    return out


def ms3_portraits(folder):
    """{resource ID: bytes} of the MS3 Characters set (MS3_LOOKS), from the catalogue's layout."""
    from PIL import Image
    out = {}
    for render, look in MS3_LOOKS.items():
        for i, emotion in enumerate(RENDERED_EMOTIONS):
            picture = Image.open(Path(folder) / look / f'{look}_{emotion}.png').convert('RGBA')
            out[render_base(render) + MS3_PORTRAIT_OFFSET + i] = nr_art.png(picture)
    return out


def scene_backgrounds(folder, story):
    """The prototype's own backgrounds for a story from a folder of captures (Additional Resources/x360-backgrounds:
    960 x 1440 JPEGs or PNGs cut by x360_bgshots.py): <location>.jpg for a location (and its hub), and
    <location>_<who>.jpg for a talk with <who> there; or for a story with event_scenes, just those. Those the story has
    no use for are left out."""
    from PIL import Image
    out = {}
    for path in sorted(Path(folder).iterdir()):
        if path.suffix.lower() not in ('.jpg', '.png'):
            continue
        location = next((loc for loc in story.locations if path.stem == loc or path.stem.startswith(loc + '_')), None)
        if story.title_card and path.stem == story.title_card[0] or (
                path.stem in story.event_scenes.values() if story.event_scenes else location is not None):
            out[path.stem] = Image.open(path).convert('RGB')
    return out


def translate(proto: Prototype, story: Story, art: nr_art.Art, hires_art=None, looks=None, music=None,
              music_files=None, rendered=None, backgrounds=None) -> Project:
    """One story as a creator Project. `art`/`hires_art`: nr_art.Art over res_large.pud / the X1i jar; `looks`:
    nr_looks.json's records; `music`: X360 cue name -> SHS resource ID; `music_files`: X360 cue name -> the
    prototype's own audio (WAV or MP3 bytes), embedded in the episode (music_assets); `rendered`: cast id -> the
    prototype's own characters drawn as SHS HD busts (rendered_portraits), used instead of their New Rules looks: as
    they are for HD, halved for SD; `backgrounds`: the prototype's own backgrounds (scene_backgrounds), HD-sized, used
    instead of the New Rules ones, with a background per talk where there is one (the runtime crossfades between
    them)."""
    rendered = rendered or {}
    backgrounds = backgrounds or {}
    music = dict(music or {})
    proto.strings.update(story.extra_text)
    under = (proto.files[PAIR_AMBIENCE[0]], PAIR_AMBIENCE[1]) if story.pair_ambience and PAIR_AMBIENCE[0] in proto.files \
        else None
    assets, chained = music_assets(music_files if story.own_music and music_files else {}, music, under)
    builder = Builder(proto, story, music, chained)
    project = Project(title=story.title + TITLE_SUFFIX, game='shs', pack_id=PACK_ID, episode_id=story.episode_id,
                      episode_version=story.version, nodes=[])
    project.assets.extend(assets)
    # New Rules backgrounds only for the locations the prototype's own don't cover
    scenes_covered = story.event_scenes and all(scene in backgrounds for scene in story.event_scenes.values())
    uncovered = sorted({number for name, number in story.locations.items() if name not in backgrounds
                        and not scenes_covered})
    for k, location in enumerate(uncovered):
        asset_id = BACKGROUND_BASE + 5 * k
        project.assets.append(Asset(asset_id, f'location {location}', nr_art.jpeg(art.background(location, 0))))
        builder.backgrounds[location] = asset_id
    for key, picture in sorted(backgrounds.items()):
        if key not in SCENES:
            raise TranslateError(f'background {key!r} has no ID: add it to SCENES')
        asset_id = SCENE_BACKGROUND_BASE + SCENES.index(key)
        project.assets.append(Asset(asset_id, f'scene {key}', nr_art.jpeg(picture)))
        builder.scene_backgrounds[key] = asset_id
    backdrop = art.backdrop()
    if backdrop is not None:
        project.assets.append(Asset(FRAME_BACKDROP, 'frame backdrop', nr_art.png(backdrop)))
    if EFFECT_SHEET in proto.files:
        for i, cell in enumerate(emoticon_cells(proto.files[EFFECT_SHEET])):
            project.assets.append(Asset(EFFECT_IMAGE_BASE + i, f'emoticon {i + 1}', cell))
    for number, (path, asset_id) in sorted(EFFECT_SOUNDS.items()):
        if path in proto.files:
            project.assets.append(Asset(asset_id, f'emoticon {number} sound', pcm_wav(proto.files[path])))
            builder.sounds[number] = asset_id
    if OBJECTIVE_SOUND[0] in proto.files:
        builder.objective_sound = OBJECTIVE_SOUND[1]        # embedded below if an objective is checked off
    for k, cast in enumerate(story.cast):
        if cast.id in rendered:                 # before the SHS bank too: Beth's renders replace SHS's own Beth
            from PIL import Image
            render = story.renders.get(cast.id, cast.id)
            if render not in RENDERS:
                raise TranslateError(f'render {render!r} has no ID: add it to RENDERS')
            base = render_base(render)
            for i, picture in enumerate(rendered[cast.id]):
                sd = picture.resize((picture.width // 2, picture.height // 2), Image.LANCZOS)
                project.assets.append(Asset(base + i, f'{cast.name} {i}', nr_art.png(sd)))
                project.assets.append(Asset(base + HIRES_PORTRAIT_OFFSET + i, f'{cast.name} HD {i}',
                                            nr_art.png(picture)))
        elif cast.bank is not None:
            base = cast.bank
            for i in range(5):
                project.assets.append(Asset(base + i, f'{cast.name} {i}', None))
        else:
            base = LOOK_PORTRAIT_BASE + 5 * k
            slots = looks[cast.look]['slots']
            for i, picture in enumerate(art.portrait_bank(list(slots), EXPRESSIONS)):
                project.assets.append(Asset(base + i, f'{cast.name} {i}', nr_art.png(picture)))
            if hires_art is not None:
                pictures = hires_art.portrait_bank(list(slots), EXPRESSIONS, nr_art.HIRES_PORTRAIT_SCALE)
                for i, picture in enumerate(pictures):
                    project.assets.append(Asset(base + HIRES_PORTRAIT_OFFSET + i, f'{cast.name} HD {i}',
                                                nr_art.png(picture)))
        project.characters.append(Character(cast.id, cast.name, base, cast.theme, [base + i for i in range(5)]))
    if story.opening:
        project.assets.append(Asset(story.opening, 'Opening', None, ADDON_ID))
        project.addons = [dict(id=ADDON_ID, revision=story.addon_revision)]
    builder.add('speakers', params={'player': story.player, 'narrator': ''})
    # No SHS relationship badges (the owner's call, 2026-10-26): the X360 shows none, and its own emoticons take the
    # portrait's corner. Property 629 = 1 hides a character's badge; the relationship (407) is left as it is.
    for cast in story.cast:
        builder.add('relationship', character=cast.id, params={'operation': 'add', 'value': 0, 'romantic': False,
                                                                'hide': True, 'result': f'badge_{cast.id}'})
    if story.title_card and story.title_card[0] in builder.scene_backgrounds:
        scene, subtitle = story.title_card
        builder.add('title', text=story.title, params={'subtitle': subtitle, 'background': builder.scene_backgrounds[scene],
                                                       'flag': 0})
    for name in story.events:
        builder.run_event(name)
        if name == story.puzzle_after:
            builder.jewel_puzzle()
    if builder.pending:
        builder.add('end')
    if any(n.kind == 'notice' for n in builder.nodes) and builder.objective_sound is not None:
        project.assets.append(Asset(OBJECTIVE_SOUND[1], 'objective sound', pcm_wav(proto.files[OBJECTIVE_SOUND[0]])))
    for key in sorted(builder.mixes_used):
        project.assets.append(Asset(MIXES[key][0], f'music {key}', mix_track(proto.files, key)))
    for path, resource in sorted(builder.sounds_used):
        data = pcm_wav(proto.files[path])
        if path in SOUND_VOLUMES:
            data = at_volume(data, SOUND_VOLUMES[path])
        project.assets.append(Asset(resource, f'sound {Path(path).stem}', data))
    project.nodes = builder.nodes
    project.start = builder.nodes[0].id
    for i, node in enumerate(project.nodes):
        node.x, node.y = 40 + 320 * (i % 12), 80 + 140 * (i // 12)
    return project


# -- the X360 addon -------------------------------------------------------------------------------------------------
def addon_holds(resource_id):
    """Whether a story's resource is one the addon carries: the scene backgrounds, the renders (both sizes), the
    prototype's music, the emoticons and their sounds, the objective sound and the frame backdrop (26900-26999), and
    the arena skin (x360_arena_art.SKIN_IDS). New Rules' location strips and looks stay in the story that uses them."""
    import x360_arena_art
    renders = {render_base(render) + i for render in RENDERS for i in range(5)}
    return (SCENE_BACKGROUND_BASE <= resource_id < SCENE_BACKGROUND_BASE + len(SCENES) or resource_id in renders
            or resource_id - HIRES_PORTRAIT_OFFSET in renders or 26900 <= resource_id <= 26999
            or resource_id in x360_arena_art.SKIN_IDS)


def build_addon(stories, skin=None):
    """The X360 addon's `.exp` bytes from the stories' exported `.exp` bytes (every story, built with the renders,
    backgrounds and music they are to share): each resource addon_holds, which every story holding it must hold
    alike; with `skin` (x360_arena_art.build_skin's {id: bytes}) the arena's X360 skin too."""
    from exp_runtime.addons import RESOURCE as ADDON_RECORD, provides_bytes
    from exp_runtime.exp import ExpArchive, Metadata, encode_exp
    resources = {}
    for data in stories:
        archive = ExpArchive(data)
        for resource_id in sorted(archive.entries):
            if not addon_holds(resource_id):
                continue
            payload = archive.read(resource_id)
            if resources.setdefault(resource_id, payload) != payload:
                raise TranslateError(f'resource {resource_id} differs between the stories')
    for resource_id, payload in (skin or {}).items():
        if resources.setdefault(resource_id, payload) != payload:
            raise TranslateError(f'skin resource {resource_id} is already a story resource')
    import addon_icons
    addon_icons.add_icons(resources, ADDON_ID)              # rev 23: the game chooser's icon
    from addon_help_pages import help_resources_here
    resources.update(help_resources_here(['x360']))
    from addon_choice_marks import marks_resources_here        # (ROADMAP 3.44: the answer marks)
    resources.update(marks_resources_here('shsx360'))
    resources[ADDON_RECORD] = provides_bytes(ADDON_ID, ADDON_TITLE, ADDON_REVISION)
    resources[1] = Metadata(PACK_ID, ADDON_EPISODE, (ADDON_TITLE + ' (addon)',) * 5).to_bytes()
    return encode_exp(resources)


def build_animations_addon(resources):
    """The animations add-on's `.exp` bytes from x360_arena_art.build_animations' {id: bytes}."""
    from exp_runtime.addons import RESOURCE as ADDON_RECORD, provides_bytes
    from exp_runtime.exp import Metadata, encode_exp
    resources = dict(resources)
    resources[ADDON_RECORD] = provides_bytes(ANIMATIONS_ID, ANIMATIONS_TITLE, ANIMATIONS_REVISION)
    resources[1] = Metadata(PACK_ID, ANIMATIONS_EPISODE, (ANIMATIONS_TITLE + ' (addon)',) * 5).to_bytes()
    return encode_exp(resources)


def strip_addon(data, addon, revision=STORY_ADDON_REVISION):
    """A story's `.exp` bytes without what the addon (its ExpArchive) holds, declaring the addon instead (resource 4).
    Every resource left out must be the addon's own byte for byte: a story built from other art needs the addon
    rebuilt with it. Returns (bytes, the IDs left out)."""
    from exp_runtime.addons import RESOURCE as ADDON_RECORD, requires_bytes
    from exp_runtime.exp import ExpArchive, encode_exp
    archive = ExpArchive(data)
    resources, left_out = {}, []
    # (A story with an opening already declares the addon its spec is in.)
    for resource_id in sorted(archive.entries):
        payload = archive.read(resource_id)
        if resource_id in addon.entries and resource_id >= 26000:
            if addon.read(resource_id) != payload:
                raise TranslateError(f'resource {resource_id} differs from the addon\'s: rebuild the addon')
            left_out.append(resource_id)
            continue
        resources[resource_id] = payload
    resources[ADDON_RECORD] = requires_bytes([(ADDON_ID, revision)])
    return encode_exp(resources), left_out


def use_addon(project, left_out, revision=STORY_ADDON_REVISION):
    """The project takes `left_out` (strip_addon's) from the addon, so that its `.expproj` and what compiles from it say so."""
    project.addons = [dict(id=ADDON_ID, revision=revision)]
    for asset in project.assets:
        if asset.id in left_out:
            asset.data, asset.addon = None, ADDON_ID
