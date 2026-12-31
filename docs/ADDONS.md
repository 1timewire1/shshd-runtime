# Addons

An addon is a pack of resources kept apart from the episodes that use them. It's an ordinary EXP archive, so it imports the
same way an episode does, but no picker lists it. Addons are this fork's own feature: native players and upstream exp-runtime
never read them.

The record format is in [SCHEMA.md](SCHEMA.md#addon-extension-shshd-runtime). This page covers how they behave, what the
current addons hold and how to build them.

No addon ships with the runtime, and no game art belongs in the repository. Each is built from the player's own game files by
`tools/translate`.

## Why they exist

Of the 299 MB of resources in the 50 New Rules translations, 263 MB is also in other episodes. With those in one addon, the whole
set takes about 90 MB, and the episodes' scripts don't change. An addon also gives a home to what belongs to no single episode, such
as a minigame library, a renderer's skin or an optional art pack.

## Required and optional addons

| Kind | Who asks for it | Without it | Examples |
| --- | --- | --- | --- |
| **Required** | The episode, in its `requires` record | The episode opens for indexing and previews, but starting it shows a message naming the addon | `shsnr` and `shsx360` for their own stories |
| **Optional** | The player, through `ContentLibrary.addon(id)` | Everything works, and the addon's switches aren't offered | `shsx360` as New Rules' arena skin; `chslim` in Cause of Death; `shshw` in the Surviving Hollywood Preview; `shsx360anim` in the X360 stories (Josh's dance, the leash game's cast) and behind the X360 arena skin's deck |

An addon can be both: New Rules' stories never declare `shsx360`, but the X360 Arena Skin reads it when it's there, and the X360
stories require it.

## In the library

The manifest keeps addons in an `addons` list, apart from `episodes`, one per id:

- a higher revision replaces a lower one, and the old file is deleted;
- a rebuild at the same revision replaces it too;
- a lower revision is ignored.

An id isn't tied to who made the add-on, so Add Content asks first ("Replace Add-On?", `ReplaceAddons`) when the new one has the
same id and another title, or is under a quarter of the size of the one it replaces or `supersedes`. No leaves it out and adds
the rest. An import that can't ask (a sync, Bulk Import, Add Content for a game that isn't open) takes it, and Add Content's
notice names what went. So keep an add-on's title from one revision to the next.

An import can hold addons and the episodes that need them together, in any order.

**Staged and bulk imports** take addons as they take episodes: put them under `shs_episodes` or `cod_episodes`, in any subfolder
([staged_import.py](../packages/engine/src/exp_runtime/staged_import.py)). The library they go to is the one that folder fills, so
`chslim` goes under `cod_episodes`. Every import copies an add-on in as it reads it, never holding it whole.

**Sync Devices** sends them with the episodes ([below](#sync-devices)). The iOS and Android builds take them the same way.

### Lookup

For a required addon, an episode-bank resource (26000 and up) resolves from the episode first, then from each addon in the order
the episode lists them (`EpisodeResources._bank_archive`). Lower IDs keep coming from the game package.

The addons reuse numbers (the frame backdrop 26999 and the relationship icons 26991-26997 are in several), so in an episode that
lists more than one, the first wins. An episode made in the Creator lists its primary add-on first, and names each picture or sound
it takes from another (an extra) in an alias table (SCHEMA.md "Presentation extension", `aliases`), which is read before that
lookup. Mini-games read their art from their own addon directly, whatever else the episode lists.

An optional addon is never part of that lookup. Whatever uses it asks the library for it and reads its archive directly. This means
its IDs can't collide with an episode's own.

### Superseding

An addon can declare that it replaces others, in its `provides` record:

```json
{"id": "chfull", "title": "Claire Hart", "revision": 1, "supersedes": [{"id": "chslim", "revision": 1}]}
```

It promises to hold everything those addons hold under the same IDs, at those revisions. Then:

- importing it deletes them;
- `ContentLibrary.addon('chslim')` returns it, with the revision it stands in at;
- episodes requiring `chslim` read it, and a story that needs a higher revision than it stands in for still reports `chslim` as
  missing;
- importing `chslim` afterwards is ignored, unless it's newer than the revision the other stands in at.

## Revisions and rebuilding

A revision numbers an addon's resource layout. An episode's requirement is a minimum, so a newer addon serves every older story.

Keep every resource's ID once it has shipped. Add new ones at the end of a range. A story only needs rebuilding when it uses
something new, so stories can ask for less than the newest revision (`Story.addon_revision` in the X360 translator), and keep their
saves.

Replacing an episode adds a new record beside the old one, as an episode's id is its hash. Remove the stale record with
`ContentLibrary.remove_episodes`. Saves are kept.

## Picker icons

Each translated game's add-on holds the game's icon for a game chooser that lists the add-on games beside SHS and CoD
(owner, 2026-11-21; ROADMAP 3.31): packed now, so that feature needs no add-on update. The game chooser reads them (spec 26950).

| Resource | What |
| --- | --- |
| 26950 | The spec, JSON: `{"version": 1, "games": [{"key", "title", "icon", "smooth"[, "edition"]}, ...]}`, one entry per game: its tag (`nr`, `brew07`, `brew08`, `shs11`, `shw`, `x360`), its name for the chooser, the resource of its picture, `smooth` false for pixel art (scaled nearest), and `edition` where one add-on holds two games (`shsbrew`: '07 and '08, as the Title Screen Looks tell them apart) |
| 26951 on | The pictures: square PNGs at their source size, which the chooser scales to its icon |

The owner's picks (2026-11-21), from the player's own files and the Web Archive's store art in the owner's reference
folder (never shipped with the project):

| Add-on | Game | Picture |
| --- | --- | --- |
| `shsnr` (revision 6) | New Rules | EA's store thumbnail (`product-thumbnail_shsnr`, 150 px) |
| `shsbrew` (14) | '07 | Centerscore's box art (`92046_front`, its top 150 px) |
| | '08 | EA's store thumbnail (`product-thumbnail_SHS`, 150 px) |
| `shs11` (4) | '11 | Its own app icon (the 480x800 jar's `icon.png`, 102 px) |
| `shshw` (9) | Surviving Hollywood | Vivendi's banner: the logo and gold reel (`bannerhollywood`, 178 px) |
| `shsx360` (23) | X360 prototype | It had none: its title logo and the logo's black splat on its rayed sky (MS4's `gui` art, 256 px) |
| `chc` (3) | Claire Hart Classic | Its title logo (Claire and Paul over the gem banner, as its Title Screen Look) centred on its teal loading backdrop, 256 px (owner, 2026-11-25) |
| `ch2` (4) | Claire Hart: Secret in the Shadows | Claire's own portrait (her sd normal face, head to waist) centred on the episode select's violet backdrop, 256 px (owner, 2026-11-25) |

`tools/translate/addon_icons.py` makes them: each builder adds them as it builds (`add_icons`, which warns and goes on
without the reference files), and `addon_icons.py patch IN OUT` adds them to an add-on already built, raising its
revision by one and keeping every other record byte for byte (how the 2026-11-21 revisions were made, and the Claire
Hart ones on 2026-11-25). The DSi add-on has none yet.

## The addons

### `shsnr`: New Rules

Required by every [New Rules](NEW_RULES.md) translation. Revision 7, about 45 MB; the stories ask for revision 3, since 4
adds only the main menu's art, 6 only its [picker icon](#picker-icons), 7 only its [Help pages](#help-pages) and 5 only the arena's own info box (layout 23 and its hourglass in the skin;
[NEW_RULES.md](NEW_RULES.md)), which an older revision draws as a bubble.

| Resources | What |
| --- | --- |
| 25200 | New Rules' minigame library, run as a linked segment beside the story ([VM_SPEC.md](VM_SPEC.md)) |
| 26000–26173 | Backgrounds: 29 locations × 6 times of day |
| 26174–26178 | The arena's skin and frame |
| 26960–26963 | The [Title Screen Look](#settings) (revision 4): its spec, the X1i menu backdrop, Paula, Spike and Raven as a photo (EA Mobile's store header), and the WinMo logo |
| 26980–26994 | The 15 music tracks |
| 26999 | The frame backdrop |

Portraits stay in each episode, since each story numbers its looks in the order it meets them.

```sh
python tools/translate/translate.py newrules addon --pud RES_LARGE_PUD --x1i X1I_JAR --store-art STORE_ART_FOLDER --out OUT_DIR
```

`STORE_ART_FOLDER` holds EA Mobile's store art from the Wayback Machine (`header_mob_shsnr.jpg`); without it, or without
`--x1i`, the addon has no Title Screen Look.

### `shsx360`: the cancelled Xbox 360 game

Required by the four [X360](X360.md) stories, and read optionally for New Rules' X360 Arena Skin. Revision 25, about 48 MB (25 adds only its [Help pages](#help-pages); 24 recuts the Diss Battle's music to loop cleanly; 23 added only its [picker icon](#picker-icons)).
Revision 22 moves Josh's dance and the leash game's cast into their own add-on, [`shsx360anim`](#shsx360anim-the-x360-animations)
(owner, 2026-11-18), so this one is about half the size; no story needs them. Revision 21 added the leash game's cast (89 MB
with it), revision 20 the dance under each room's own lights ([X360.md](X360.md#joshs-dance)).
Revision 17 adds the main menu's [Title Screen Look](#settings), which needs the MS3 prototype's data.pak too (`--ms3`); no story asks for it.
Revision 15 adds the prototype's main menu tune for [Title Screen Music](#settings). Revision 16 rebuilds Day of Diss's opening for taller frames (storyboard spec version 2; [X360.md](X360.md#day-of-disss-opening)), which Day of Diss now asks for. Revision 18 adds the Diss Battle's tune, which Monday Planner asks for; revision 19 adds Spike's
taunts, which no story needs. The other stories ask for what they did.

| Resources | What |
| --- | --- |
| 26100–26120 | Scene backgrounds (`x360.SCENES`) |
| 26200–26239, 26750–26784 | Portrait renders, 113 × 128 (`x360.RENDERS`) |
| 27200–27239, 27750–27784 | The same, 226 × 256 |
| 28200–28784 | The MS3 Characters set (`x360.MS3_LOOKS`) |
| 26300 | The skin's spec: what the renderers read to find everything below (from revision 19 also Spike's Diss Battle taunts, `battle.taunts`) |
| 26301–26391 | Pictures, font pages, sounds and music for the arena skin |
| 26400–26418 | The deck, digits and title-screen backdrop, shot in an emulator |
| 26420–26435 | The slot machine and leash game |
| 26436–26749 | The jewel puzzle |
| 26790–26793 | Diss Practice's notes (Josh's dance, 26794–26795, is `shsx360anim`'s from revision 22) |
| 26796–26805 | Day of Diss's opening: its timeline, stills, card and whip |
| 26900–26914 | Music, each track mixed with its ambience |
| 26960–26963 | The Title Screen Look (revision 17): its spec, MS4's sky with its clouds, the roof scene (MS4's splash, two schools, the city, and five on the roof: MS3's girl and boy, MS4's Kim, Josh and Ryan), kept above the buttons, and the logo with its splat and tapes, which in taller frames moves down to stay centred in the sky |
| 26982–26995 | Sound effects and emoticons |
| 26996 | The main menu's tune (`music/main_menu`, mixed as the tracks are; `x360.MENU_MUSIC`) |
| 26997 | The Diss Battle's tune (revision 18): `music/dissdown`, which the prototype never plays (`x360.BATTLE_MUSIC`) |
| 26999 | The frame backdrop |

```sh
python tools/translate/translate.py x360 DATA_PAK --story addon --pud RES_LARGE_PUD --x1i X1I_JAR --looks NR_LOOKS_JSON \
    --portraits PORTRAIT_CATALOG --backgrounds BACKGROUNDS --dbp DECK_SHOTS --puzzle PUZZLE_SHOTS --opening OPENING_STILLS \
    --ms3 MS3_DATA_PAK --out OUT_DIR
```


### `shsx360anim`: the X360 animations

Read optionally by the [X360](X360.md) stories: Josh's dance behind Diss Practice's deck and Zack, the doberman and the
collar behind the leash game's bar. The X360 Arena Skin has the dance in New Rules' musical games too
([X360.md](X360.md#josh-behind-the-deck)). No story requires it; without it the games play as they did before the animations.
Split out of `shsx360` at its revision 22 (owner, 2026-11-18). Revision 2, about 47 MB: revision 1 with the cast's
shadow kept to the pound's floor, off its desk and crate (the dance byte for byte).

| Resources | What |
| --- | --- |
| 26300 | Its spec: `dance`, `dance_ms3` and `leash_cast` (format `shshd-x360-animations` 1) |
| 26794–26795 | Josh's dance on the steps, MS4's then MS3's (the MS3 Characters switch) |
| 26806–26809 | The dance under the hallway's and his room's own lights, MS4's then MS3's (`dance.rooms`) |
| 26810–26819 | The leash game's cast at 15 fps: an atlas per animation, MS4's five then MS3's (`leash_cast`) |

`translate.py x360 --story addon` writes it beside `shsx360` when given `--dbp` or `--leash` (the cast's frames, from
reference tools `x360_leashbooth.py` at `--size 960 540 --fps 15 --floor-mask pound_floor.json`, LOSE with `--pad 48`).
The mask (in the cast's folder) is the pound picture's floor in its pixels, less the crate, with the place it was cut
for; it must match `LEASH_CAST_PLACES`.

### `shs11`: Surviving High School '11

Required by the five [SHS '11](SHS11.md) stories, and read optionally for its Memory in place of letter grids. Revision 5, about 9 MB;
the stories ask for revision 2, since 3 adds only the main menu's art, 4 its [picker icon](#picker-icons) and 5 its [Help pages](#help-pages). Its pack is 31600.

| Resources | What |
| --- | --- |
| 26000–26049 | Backgrounds, two for each of the 25 locations: 26000 + 2 × location + variant |
| 26100–26198 | Interface pictures, in gamelib's order |
| 26199 | The addon's spec, JSON |
| 26200–26624 | Portraits, 26200 + 5 × look + expression |
| 26800– | Parts no look draws |
| 26960–26962 | The [Title Screen Look](#settings) (revision 3): its spec, the photo cut out of gamelib picture 1's wood (its left border carried past the picture's edge), which drops in on the smartphone's own wood, and the logo, picture 21 |
| 26980–26991 | Music and sound, the last a copy for the story's selector 2 |
| 26992– | Relationship badges: heart, skull and smiley, whole and then broken |

```sh
python tools/translate/translate.py shs11 --art IT_480X800_JAR --english N73_JAR --sounds KG800_JAR --out OUT_DIR
```

### `shsbrew`: the BREW games

Required by every translated [BREW](BREW.md) story (125: the '08 Campaign, the Classic stories, the M.A.S.H. packs and Fall
'06), under either game's badge. It holds all their art and music, and the stories hold only their scripts. Revision 17
(15, 2026-12-01, shipped with the fixed Chips Ahoy!), about 19.3 MB; the stories ask for revision 7 (Theme Park's card 11), since the later ones only redraw pictures or add the
main menu's art and (14) the [picker icons](#picker-icons), '07's and '08's. Revision 16 adds the games' Help pages, and
revision 17 (2026-12-18) the apple Valentine's Day dodges (26366), which that story asks for ([BREW.md](BREW.md)).

| Resources | What |
| --- | --- |
| 26000-26206 | Locations, three skies each: '08's, then '07's, then a sky alone (`brew.BACKGROUND_BASE`) |
| 26300-26366 | The catch game: frame, ring, digits, captions, then each item and player picture (`brew.CATCH_BASE`; the apple, 26366, last: `brew.CATCH_LATE`) |
| 26400 + picture | Time badge icons, BREW's small pictures 101-166 at the smartphone's size, 92 pixels (`EVENT_ICON_BASE`), and from revision 13 its heart (80), badger (276) and lizard (279) |
| 26600 | A story's own icon: CS Idol's yawning face (`OWN_ICON_BASE`) |
| 26900-26914 | Music, tracks 8000-8014 |
| 26960-26962 | '07's [Title Screen Look](#settings) (revision 12): its spec, the lilac tile, and picture 47 without CENTERSCORE, its band carried to the edges (it doesn't drop in) |
| 26970-26972 | '08's Title Screen Look (revision 12, with `--java-08` and `--store-art`): its spec, Java '08's blue SHS tile, and EA's store thumbnail as a photo |
| 26991 | The frame backdrop behind a pink box |
| 26992-26997 | Relationship icons: heart, skull and smiley, whole and then broken |
| 26998 | The spec: each story's looks, the Classic stories' own backgrounds, the catch game |
| 26999 | The frame backdrop |
| 27000- | Portraits, five faces each, 381 looks |
| 29000- | The Classic stories' own backgrounds, three skies each; '08's redraws of eleven of them 500 above |
| 36000- | The Java '08 Look: the demo's copy of a picture, 10000 above BREW's (frame, relationship icons, badge icons, catch game) |

Revisions: 2 the event icons; 3 the Java '08 Look; 4 the Classic stories' own backgrounds; 5 '08's redraws of them; 6 the
yawning face the catch games show; 7 that face as an event icon, and King of the Road's Michael centred; 8 the TV turned to face
the middle; 9 the Kid lowered onto the ring; 10 the badge icons at the smartphone's size; 11 Theme Park's card picture; 12
the Title Screen Looks; 13 the heart, badger and lizard as badge icons, which *Sadie Hawkins Day* and Fall '06 ask for.

```sh
python tools/translate/translate.py brew --base-08 GAME_08_FOLDER --base-07 MODULE_07_FOLDER --casts BREW_CASTS_JSON --java-08 JAVA_08_JAR --store-art STORE_ART_FOLDER --shs-hd-episodes SHS_HD_EPISODES_FOLDER --out OUT_DIR
```

### `shshw`: Surviving Hollywood

Optional for the BREW Classic *Surviving Hollywood Preview* (31100, 73), and required by Surviving Hollywood's own chapters
(pack 31700, [HOLLYWOOD.md](HOLLYWOOD.md): the Lite revision 4, *The Bright Lights* revision 8). Revision 10, about 4.2 MB (9 adds only its [picker icon](#picker-icons), 10 only its [Help pages](#help-pages)).
Built from the Surviving Hollywood demo's 240 × 320 jar (1.0.2): its painted portraits, its backgrounds, its dialogue panel as
the frame, its music, its catch game's look, its status bar's moon and sun (revision 5: the full chapter's daytime badges) and
its soft key's phone (revision 8: the journal's badge); and from the low-end 1.0.4 (88K) demo's jar, its eight silhouettes
(revision 6: the full chapter's people with no portrait; revision 8 adds them turned). Its numbers stay as they are. Revision
1 had the portraits at 4 times and no frame, music or turned faces; revision 2 had no catch skin or moon; revision 3 had no
numbered star or star badge; revision 4 no sun; revision 5 no silhouettes; revision 6 no Title Screen Look; revision 7 no
turned silhouettes or phone.

| Resources | What |
| --- | --- |
| 26600 | The catch game's board: the demo's layouts 4 and 44 (its header with two boxes, copper rims) drawn as its code does (`tools/translate/shw_ui.py`), the field filled with its 0x9198FE from y 39, at 3 times |
| 26601, 26610-26619, 26620-26621 | `Score: ` and the digits in its main font, and its closing lines `Time is up!` and `Max Points!` (strings 47, 48), at 3 times |
| 26630 | The star the demo's player steers (sprite 59), at 3 times |
| 26631 | Its status bar's moon (sprite 43) as a time badge icon, BREW's icons' size |
| 26633 | Its status bar's sun (sprite 67), the same way: the full chapter's daytime badges |
| 27200-27207 | The 1.0.4 demo's eight silhouettes (its sprite sheet 3000: a waving boy, a small girl, a man in a cap, a broad man, a heavy man, a rocker with a guitar, a posing woman, a woman in a dress) as portraits: their pedestal shadow left off, at 6 times, the head where the whole figure at 4.5 times would put it, the rest running down past the ring. Built only when that jar is given (`--lite-demo-jar`) |
| 27208-27215 | The same silhouettes turned the other way (revision 8), worn for the sprites the full chapter shows turned (`shw_full.TURNED_SILHOUETTES`) |
| 26632 | The star (sprite 59) as a badge icon, the same way: the lite chapter's place badges |
| 26634 | The soft key's phone (sprite 57) as a badge icon, the same way (revision 8): the full chapter's *Quest journal updated* badge |
| 26701-26745 | Its 45 icons (2501-2545) as catch pictures, at 3 times |
| 26012-26110 | Backgrounds 1504-1536, at 26000 + 3 × (picture − 1500) + BREW's sky mode (day, night, sunset), each over the demo's own sky strip, 6 times their pixels. A picture with no sky window is the same under all three |
| 26960-26964 | The [Title Screen Look](#settings) (revision 7): its spec; the main menu's layout 9 (the spotlight panel, rims, film strip and round logo, which stays under the photo) as a top, a two-row middle and a bottom, built at the frame's height; and the city map (1100, its sky filled; its middle doubled exactly, a little smaller in the 3:4 frame so the logo shows) as a photo |
| 26901-26914 | Music, the demo's cues 3001-3014 (city noise, club, comic, exciting, failure, fail tone, main menu, map day, map night, ringtone, sentimental, stressed, success, success tone), at 26900 + (cue − 3000), rendered through Java's synthesizer as BREW's are |
| 26990 | The frame backdrop: the demo's orange panel (sprites 4 and 5 of its resource 16, `tools/translate/shw_sprites.py`) with its copper rim along each edge of the strip, in the shape of BREW's (26999) |
| 26998 | The spec, JSON. Its catch pictures also list the star under 2499, a number no demo resource has, so an episode's catch list can name it |
| 27001-27052 | Portraits 2001-2052, at 27000 + (picture − 2000): 3.5 times their pixels, as BREW's portraits are, on a 256 × 300 picture, standing 7 art pixels above its foot |
| 27101-27152 | The same portraits turned the other way. The player mirrors a right-hand portrait, so a face the demo drew turned to its left looks away from the middle there |

**The Preview names them itself.** Its presentation record maps the BREW add-on's pictures and music to these (`optional_art`),
and the runtime serves them while `shshw` is imported and the **Use SHW Art in Preview** switch is on (`EpisodeResources._optional_art`).
The mapping is the translator's (`shw.PREVIEW_FACES`, `shw.PREVIEW_SCENES`, `shw.PREVIEW_MUSIC`; owner's picks):
- **Faces:** four of the Preview's speakers (Chelsea, The Jeff, Milan, Donny) take the turned copy, decided one by one with the
  owner; the rest face front or toward the middle as drawn.
- **The dream:** the welcome and red-carpet dream showed '07's dance floor, as the club does, so those two scene changes name a
  location of their own (30002-30004), an alias of the dance floor (`aliases`), which the map draws as the red carpet.
- **Music by role:** each of the Preview's 18 music calls plays one of nine numbers of its own (30010-30018), an alias of the
  BREW cue it had, which the map draws as a demo cue: the welcome is the main menu's tune, the club `club`, the chase `exciting`,
  though all three were BREW's `action`.
- **The frame** takes the place of BREW's (26999) and of its pink copy (26991): the demo's panel never turns pink.
- **The time badge** (`7:30 PM - Pheno what?`) shows the demo's moon for BREW's (event icon 139).
- **The catch game** ("Be cool!"): the Preview maps BREW's board (26300) to the demo's, which tells the catch renderer to
  draw the demo's skin (`desktop_brew_catch.draw_skin`, with `EpisodeResources.optional_art_source`): the board, `Score: n`
  centred in its left box, the bar of items still to come in its right box, its closing line. Its pictures by BREW number
  (owner, 2026-11-13): the player's face (151) is the star, the smile (152) 2522, the laughing face (128) 2525, the lightning
  (130) 2534's "pow", each centred on BREW's place. The game itself is BREW's: the demo's catch game is the same one.

The Preview was version 4 from this change and is 5 now, with badges for one line only (3 had no catch skin or moon; 2 only
the portraits and backgrounds).

**Switch:** "Use SHW Art in Preview" (its SHW in the Surviving Hollywood tag's gold, as the Arena Skin's X360; called "Hollywood
Art" until 2026-11-19), on by default: on SHS '07's Add-Ons and in the Preview's pause menu, when the library holds `shshw`.

```sh
python tools/translate/shw.py --demo-jar SURVIVING_HOLLYWOOD_DEMO_JAR --out OUT_DIR
```

**Surviving Hollywood's chapters** (pack 31700, badge SHW in the logo's gold, filed under Surviving Hollywood; owner,
2026-11-14; [HOLLYWOOD.md](HOLLYWOOD.md) has the whole story). Phase 2 is *The Bright Lights (Lite)*, the 1.0.4 demo's retelling of Chapter 1
(`tools/translate/shw_lite.py`). It requires `shshw` only, never the BREW add-on, and takes from it, through the profile's
pack tables: the frame (26990), the catch game's skin with its pictures by number (`TRANSLATED_CATCH_ADDON`, so
`desktop_brew_catch` reads this spec instead of BREW's), the demo's main-menu tune for Title Screen Music (`shw`, 26907),
and Use Translated Mini-Games. Its names (`$USR`) are a table of their own (`shw`), apart from every other game's. The
catch game's Instructions line becomes the page it opens with (as BREW's catch pages), and the fight's four action-menu
rounds become SHS's timed word game (71), as BREW's spinning-menu routine does. 1.0.4 keeps no clock, so its place badges
carry no time. It is episode 2; Phase 3, *The Bright Lights* (`tools/translate/shw_full.py`, the 1.0.2 demo's full
month), is episode 1 and takes the same from `shshw`, plus the sun and moon as its time badges' icons and the
silhouettes for its 21 people with no portrait (`shw_full.SILHOUETTES`). Its quest journal shows in the pause menu (`TRANSLATED_JOURNALS`) and its named lines without a portrait take
colours (`TRANSLATED_NARRATION_THEMES`). Its `--library`
option lists, beside the episode, the words its casing left lowercase that no SHS episode writes.

```sh
python tools/translate/shw_lite.py --jar LITE_DEMO_JAR --addon shshw.exp --out OUT_DIR
python tools/translate/shw.py --demo-jar DEMO_JAR --lite-demo-jar LITE_DEMO_JAR --out OUT_DIR
python tools/translate/shw_full.py --jar DEMO_JAR --addon shshw.exp --out OUT_DIR [--library SHS_LIBRARY]
```

### `shsdsi`: SHS DSiWare

Optional, for SHS's own episodes. Revision 3, about 5.9 MB (3 adds translated word-game prompts that were left in English, and tells apart a line said differently in two scenes). Built from the player's own image of *Surviving High School*
for DSiWare (2010, A2M; the EUR `.nds` or its CDN content file, the same bytes; all text is taken from EUR, decision 12) and
an SHS library holding the eight stories the DSi ported, as the owner decided on 2026-11-15
(`reference/Other Games/docs/DSI_ADDON_SCOPE.md`). It brings two things: the DSi's redrawn backgrounds (revision 1), and its
French, Italian, German and Spanish translations of those eight stories (revision 2).

| Resources | What |
| --- | --- |
| 26000 | The spec, JSON: `bank` (a smartphone picture: [DSi picture, same time of day]), `screens` (a DSi picture: [left, right]), `stories`, `text` (26900) |
| 26001– | The screens, 192 × 256 PNGs upright: 26001 + 2 × the picture's place in `dsi.PICTURES`, its right screen after |
| 26900 | The translations, JSON: `lines`, `context`, `menu`, `words` (below) |

#### The backgrounds

The DSi redrew the smartphone bank's locations as 2D pictures, each two screens, a left and a right, where the smartphone
pans one wide picture.

**The map** (`tools/translate/dsi.py`). A DSi scene changes background with `table[location + time]`, a table of name hashes
filled at start-up, in groups of three (day, night, sunset; the DSi repeats a time it didn't draw: `INDEX_GROUPS`). The
smartphone's bank is laid out the same way, a location at 1000 + 3k and its night and sunset after it. Aligning the eight
shared stories' background changes by the first line each shows paired the two (`BANK_GROUPS`); the rest were matched by
eye. 1003 (the arcade's pool table), 1024 (bus stop), 1075 (music room), 1099 and 1102 (washrooms) have no DSi drawing, and
the DSi drew the auto shop from outside where the bank's three pictures are inside (its own pairing, kept).

**Which episodes** (`exp_runtime/dsi.py`): SHS's own (not a translation from another game, nor an episode on an add-on)
whose every background, read from its scripts' constant arguments (services 11, 34, 35, 86 and title cards), has a DSi
picture:
every episode takes whatever the DSi showed for a picture, its stand-in times included (a night den is its day den).
At first only the eight stories the DSi ported (Football Star and Classics 1, 2, 5, 7, 8, 10 and 12) did, and any other
episode needed the same location at the same time; since 2026-11-18 every episode does (owner), which took test-library
from 28 qualifying copies to 87.

A picture of the episode's own that is plain black (a fade or flashback screen) needs no counterpart and shows as it is
(owner, 2026-11-15): seven episodes were held back by nothing else.

**In the episode list** (list view only, owner 2026-11-15): while DSi Backgrounds is on, an episode that shows them has a
DSi tag beside its play button, left of an SD or translated game's tag. Finding that out means opening the episode
(about 0.1 s on a PC), so a background thread does it the first time a row is drawn and the library keeps the answers in
`dsi_backgrounds.json`, for the add-on file it holds and the rule (`dsi.RULE`) it was measured under (`dsi.known`,
`dsi.measure`); the tag appears when it's known.

A background a script picks at run time is looked up the same way when it appears; one with no DSi picture shows as before.

**In play** (`Desktop._dsi_screen`): the left screen while the location is aligned left (a speaker on the left), the right one
while it's aligned right, the last one for narration; a change crossfades over the location layer's 0.25 s in either
presentation. A screen is the frame's own 3:4: it fills HD's frame and covers a taller one centred, its sides cut.

A minigame that draws its own frame (the word grid) keeps its own background.

#### The translations

**Reading them** (`tools/translate/dsi_text.py`). The DSi compiled each scene to C++ once per language: Football Season is
overlays 0–4, one language each; each Classic overlay holds all five, one after another. The copies are the same machine code
but for their literal pools, so a French line is the one the French copy's same instruction loads:
- the copies are split into functions (at each `push {…, lr}`; they have the same functions in the same order), and within
  a function the k-th string load in English is the k-th in French;
- where one language loads fewer strings (English shows a quiz question twice, as narration in quotes and as the prompt;
  French loads one and copies its register), the two are walked in step, following the copied registers;
- pointer tables no load reads (questions picked by index) pair in order, and a record a scene copies (a word grid's
  rounds: title, prompt, words, letters) pairs word by word.

About 99.7% of English lines pair in all four languages. A pairing is dropped when its name tokens, number formats, menu bars
or line breaks differ from the English, or its length is far off (a neighbouring line slipped in).

**Matching them** to the smartphone's text: a DSi line is kept when its English is one of the story's lines (in any copy in
the library, by letters, digits and tokens), or when it sits alone between two kept lines whose smartphone lines are as far
apart: a line the DSi rewrote (Weebox 360 as "the game thing"), which shows the DSi's wording (decision 10). A line with
different translations in different scenes takes the most common, and the others by the line shown before it (`context`).
The menu text (`GameText`) adds speaker names and episode titles (`menu`). Text is written in Latin-1, `œ` as `oe` and `…` as
`...` (decision 9). A word grid's words and letters (`words`, matched by the English exactly) are the DSi's own lists, which
it rebuilt per language (decision 11), lowercase and without accents for the grid's letter font. About 10,600 lines in all;
the lines the DSi cut (surveys, Faceplace, promos) stay English.

**In play** (`exp_runtime/dsi.py`, `Engine.substitute`): with General's "Preferred Language" on French, Italian, German or
Spanish, the eight stories (SHS's own copies, not a translation from another game) show it in the HD presentation only (decision 8: SD's bitmap fonts have no accents), from the
next line; the HD faces now draw Latin-1's accented letters (`vector_text.LATIN1_EXTRA`). Name tokens are kept, and a token
holding a name the DSi translates shows that name (German renames many characters, decision 16), never the player's own
(`$USR`). A quiz's title, prompt and word lists follow it, and choices show the DSi's "Make your choice!". The episode list
shows the stories' DSi titles: SHS's own copies only, as for the lines (a translated game's story of the same name, New Rules'
Making Some Dough, keeps its title; owner, 2026-11-18). A save keeps the line as shown, and loads in any language (`Engine.shown_forms`).

**Option:** "DSi Backgrounds" (DSi tag) on Look, the main menu's and the pause menu's: Off (the default), Sharp (nearest
neighbour) or Smooth, when the library holds `shsdsi` (in play: when the episode qualifies). Until 2026-11-19 it was a switch and a
"DSi Pixels" choice on Add-Ons; they stay two settings underneath (`dsi_backgrounds`, `dsi_pixels`), so Sharp or Smooth is kept
while it's Off (owner, 2026-11-19). Its language is General's Preferred Language (owner, 2026-11-18; until then a "DSi Language" of its own), with the
HD bundle: English is the stories' own.

```sh
python tools/translate/dsi.py --nds DSI_IMAGE --library SHS_LIBRARY --out OUT_DIR
```

### `chslim`: Claire Hart (Slim)

Optional, for Cause of Death. Revision 2, about 17 MB (revision 1, about 21 MB, also held Claire Hart's own extras: see `chc`). The v1.2.0 Bulk Import
zip carries revision 2.

CoD's portraits are 110 × 120, downscaled about 4.17 times from Claire Hart Classic's 458 × 500 originals, so this pack carries the
sharper art. CoD's episodes can't name an addon and a portrait's ID differs between episodes, so the player finds it by a hash of the
picture's bytes in the map at resource 28000 (`EpisodeResources._addon_portrait`, the profile's `PORTRAIT_ADDON`). The original's
size in play doesn't change, as `standard_portrait` keeps it at the size CoD's picture fills.

| Resources | What |
| --- | --- |
| 28000 | The map and contents, JSON |
| 28001 | The backdrop beside the frame |
| 28010 on | Portraits, each at 28010 + its place in the sorted list of all 835 (CoD's matched ones only) |
| 29000, 29001 | Pictures made for CoD: Natara's shocked portrait with her tie, Kai's shocked portrait from SHS HD |

- **Map keys:** a hash for any resource with that picture, or `hash:resource` for one expression where CoD uses one picture for
  two. Kai's sad and shocked share a picture, so his shocked has its own entry.
- **Left out of the map:** Sophie. Claire Hart's version has pink hair, and her red hair is plot-relevant.
- **Revision 2 (owner, 2026-11-19):** only what CoD shows. Revision 1 also held the rest of Troy Harris, Paul Clayton and Claire,
  the speech bubbles (28002, 28003) and the Romic fonts (28004, 28005), for playing Claire Hart's own episodes from it; checked
  against every Classic episode, that covers 4 of 107 cases, story only (Other Games/docs/CLAIRE_HART_PLAN.md, "chslim for
  translation"), so those moved to `chc`.
- **Stable IDs:** so that `chc` supersedes it. Both hold each portrait under the same ID.

**Switches:** "HD Portraits in CoD" on Cause of Death's Look and Claire Hart's green in Display's Backdrop, shown when the
addon is imported and on by default. The backdrop takes the place of SHS HD's collage in play and on CoD's menus.

```sh
python tools/translate/chslim.py --mirror CLAIRE_HART_DIR --pairs PAIRS.txt --catalog COD_CATALOG_PORTRAITS \
    --cod-library COD_LIBRARY --extras EXTRAS_DIR --out OUT_DIR [--chc]
```

### `chc`: Claire Hart Classic

The add-on of the translated Claire Hart Classic cases (Other Games/docs/CLAIRE_HART_PLAN.md), pack 31500. Revision 1 began
(2026-11-19) as chslim revision 1 exactly, under the same IDs and the same map at 28000, so CoD's portrait swap works the same
from either. Since Stage 1 (2026-11-19) `tools/translate/claire_hart.py addon` writes it (454 MB): chslim revision 1's
resources (`chslim.contents(chc=True)`) and everything else of Classic's, used by a case or not, under its own record (`chc`,
superseding chslim at revision 2). **Revision 2** (2026-11-21) adds the Claire Hart skin's pieces for CoD's other screens
(29109–29118, below); the Classic tester zip carries it (2026-11-24). A library with revision 1 keeps CoD's look on those
screens, its dialogue skinned as before. **Revision 3** (2026-11-25) adds only its [picker icon](#picker-icons).
**Revision 4** (2026-12-10) adds only its speaker key (26949, `tools/translate/ch_speaker_key.py`: below, and
[Speaker types](#speaker-types)); with an older revision its speakers are gray in SHS HD's look over Cause of Death.

```sh
python tools/translate/claire_hart.py addon --mirror CLAIRE_HART_DIR --pairs PAIRS.txt --catalog COD_CATALOG_PORTRAITS \
    --cod-library COD_LIBRARY --extras EXTRAS_DIR --sequel SHADOWS_DIR --out OUT_DIR   # FFmpeg on PATH, for the tracks
python tools/translate/claire_hart.py report --mirror CLAIRE_HART_DIR
python tools/translate/claire_hart.py ids --mirror CLAIRE_HART_DIR --out claire_hart_ids.tsv
python tools/translate/claire_hart.py build --mirror CLAIRE_HART_DIR --out OUT_DIR [--episodes E001,E018] [--cache STORE.json]
python tools/translate/claire_hart.py places --mirror CLAIRE_HART_DIR --out claire_hart_places.tsv
```

| Resources | What |
| --- | --- |
| 26000–26786 | The 787 scenes' clean pictures (each layout's base layer, without the hidden objects), in the scene folders' sorted order: Classic's own PNGs (paletted; full brightness, dimmed at draw time) |
| 26800 | An extra scene for a title card: the sequel's Van der Walt Den without its objects, which E265's store picture shows (from the sequel's mirror, `--sequel`) |
| 26900–26932 | The 33 tracks, MP3 128 kb/s |
| 26949 | Revision 4: the speaker key, JSON (the owner-reviewed portrait folders' types, `ch_speaker_types.json`, by picture fingerprint) |
| 26960–26962, 26990 | The Title Screen Look (its spec, Classic's Play Now forest, its logo) and Title Screen Music (the main jingle) |
| 26998 | The spec, JSON (version 1): `looks` (each look's 5 picture IDs: Normal, Angry, Happy, Sad, Surprised), `look_names`, `pictures` (portrait path → look, slot, ID), `scenes` (folder → backdrop ID, the 3:4 slice's left edge in the scene's pixels), `music` (track → ID), `story_objects` (picture path → ID) |
| 27000–27644 | The 645 story-object pictures, Classic's own PNGs |
| 28000–28005, 29000–29001 | chslim revision 1's, kept (the map, the backdrop, the speech bubbles, the Romic fonts, CoD's two edits) |
| 28010–28844 | All 835 portraits, each at 28010 + its place in the sorted list (chslim's rule): CoD's matches framed as chslim's, the rest whole at the same scale |
| 29100 | The Claire Hart skin's spec, JSON (`tools/translate/ch_dialogue_skin.py`): its density, text and emphasis colours, fonts, and where each picture is cut |
| 29101–29108 | Its art: the speaker body (the tail side mirrored away), the name tab, the narrator box, the new portrait ring and disc, the Play Now button (Continue, at rest and pressed) and the story-object square |
| 29109–29118 | Revision 2 (`ch_dialogue_skin.UI_SOURCES`): Classic's panel with its title tab, its Yes/No popup, the option row and its lit gold edge, the score capsule, the combo bar's backing and fill (stored at half size), the close button (at rest and pressed) and the Play Now button's hover look; the spec's `ui` places them |

Importing it removes chslim, and an episode or switch asking for chslim gets `chc` (it stands in for chslim's revision 2).

**Pack 31500's episodes** (tagged `(CHC)`: the Claire Hart category, CH badge) require it. They draw its green backdrop (28001)
under their scenes (the cod profile's `TRANSLATED_FRAME_BACKDROP`), and name their looks through **look banks**
(`LOOK_BANKS`): CoD draws a look as 5 consecutive IDs, but chc holds each picture once, so ID 30000 + 5 × look + expression is
the picture its spec at 26998 (`looks`: 185 looks, a face a look lacks given as its Normal) names there
(`EpisodeResources._look_bank`). An episode's own resource at such an ID wins.

**Story UI** (Look, every game's: owner 2026-11-30, on Extras until ROADMAP 3.70; it was on an add-on game's Add-Ons; owner, 2026-11-19 as Claire Hart Dialogue, Claire Hart UI 2026-11-22, four choices 2026-11-24,
Story UI 2026-11-25 when any add-on's manifest could bring a skin): CoD's dialogue and screens in a translated game's dress.
Each game keeps its own: a game with a skin of its own (Claire Hart Classic, Secret in the Shadows, an add-on game's) starts on
it, and any other starts **Off** (CoD's look). A skin by name (**Claire Hart Classic**, **Secret in the Shadows**, or an
add-on's) puts that one on the game's episodes and its main menu's screens. Only the skins whose add-on is imported are
offered. The page no longer offers Auto (owner, 2026-11-28); a saved Auto still gives each pack's cases their own skin, and a
saved one whose add-on is gone reads as Auto. Saved choices from before carry over: Off as Off, Claire Hart Cases as Auto,
Everywhere as Claire Hart Classic. The CoD profile's `DIALOGUE_SKINS` (add-on, spec,
packs, font prefix) with the manifests' skins; `content.skin_entry` chooses.

**Across games** (owner, 2026-12-09; `reference/CROSS_GAME_SKINS_PLAN.md` S1-S2): the page also offers the other game's
library's skins, after a divider (`desktop_pause_hd.CHOICE_DIVIDER`): Claire Hart's in SHS, High School Story's in CoD. They
are read from that library without opening it (`neighbour_addons.NeighbourAddons`: its `library.json` add-on list and
the add-ons' files, a record at a time; the app gives each library it opens a reader per other game). Their entries in
`addon_features.story_ui_skins` carry that game as a fifth part and no packs, so Auto never gives one; `skin_source`
says which library a skin's art and faces come from (a spec's `game`). With the other library gone, the choice reads as
Auto, as any skin's whose add-on is gone, and is kept. Parts a skin lacks fall back as they always have (High School Story's clock, Claire Hart's timer bar).

**Cause of Death's own look in SHS** (S3): SHS's page lists "Cause of Death" first past the divider when the CoD library
is there. It is no skin: `game_look.py` opens the CoD library read only and wraps a story's resources
(`LookResources`) so the screens' renderers read CoD's interface (layout bank, packs, faces) and take its code paths,
while the story's scripts, pictures and text stay SHS's. SHS's pink speakers draw as CoD's one normal type
(`LOOK_THEMES`). Chosen on the main menu; it applies as a story opens.

**SHS HD's look in Cause of Death** (S4, owner 2026-12-10): CoD's page lists "Surviving High School" first past the divider
when the SHS library holds SHS HD's iPad bundle (its `library.json` `hd_ipa`; HD only). The same switch the other way, with
SHS HD's pause menu. SHS HD colours a speaker by type (1 blue, 2 pink, 3 gray) and CoD gives everyone one, so the look
reads a **speaker key** (`game_look.speaker_type`, `look_line`): CoD's own (`cod/speaker_types.py`, owner-reviewed:
picture fingerprints, `hd_twins.fingerprint` of the bytes the episode reads, and the speakers without a portrait by
name) and each add-on's, resource **26949**, JSON `{"version": 1, "faces": {fingerprint: type}, "names": {name: type}}`
(names: 0 for SHS's yellow named-line box). An add-on's entries win over CoD's, and the story's own episode's key
(resource 10, `episode_speakers.py`: a Creator episode's, its characters by number) over both. A picture no key holds is gray, so an add-on, or an
older revision of one, without a key shows its speakers gray; a named line whose name no key holds keeps the yellow box.
Claire Hart's keys (chc revision 4, ch2 revision 6) are written by `tools/translate/ch_speaker_key.py` from the reviewed
portrait folders (`ch_speaker_types.json`), into a built add-on or in the full builds.
In SHS's narration box a skin's last line clears the skin's own frame (`dialogue.narrator_height`,
`SKIN_NARRATION_CLEAR`): Claire Hart's frame reaches 10 units below its box where High School Story's reaches 24.

Classic's (`chc`) has Claire Hart's speech bubbles with CoD's attached portrait ring. The text and names are
Romic Bold (28005; Romic, 28004, lacks `/`, `&` and most accented letters) in Claire Hart's dark red, emphasis in its gold;
narration is Romic Bold slanted by the player (Classic ships no italic, and Romic is a commercial ITC face);
the name sits in the bubble's tab beside the ring; no tail; Continue is the Play Now button. Narration takes the narrator box,
with the ring when the narrator has a portrait. `content.EpisodeResources.dialogue_skin`.
With chc revision 2 (29109 on: Classic's panel, popup, rows, capsule, combo bar; the spec's `ui`) CoD's other screens follow
(`desktop_ch_ui.ChUi`; CLAIRE_HART_SKIN_PLAN.md): choices and the rounds' skip prompt, the word quiz, text entry, the portrait
picker, message panels, the pause menu and the story's windows; with a skin by name also the main menu's (its buttons, Options,
Help & About, Data Management with its lists and file browser, Now Airing and Episodes On Demand's list with its cards, the
prompts and busy card: `ContentLibrary.menu_skin`), but not the episode grid or the game chooser. Their places and taps stay
CoD's. Title cards keep CoD's look.

The sequel's (`ch2` revision 2, 29100 on; `tools/translate/ch2_dialogue_skin.py`; CLAIRE_HART_PLAN.md S2b) has the same
pieces in Secret in the Shadows' own dress, redrawn from its art's colours and shapes at four pixels a unit (the game's own
art is for an 800 x 600 screen): its dark teal frame with a mint rim around a cream paper, the name in capitals in teal
Roboto Slab Bold on the frame's slanted tab, the text #212121 Roboto Condensed (its own italic for narration), a ring in
the frame's style around a disc of its photo backing, its purple button as CONTINUE, and its glass panels with a centred
title tab, dark rows with the selector's orange edge on the picked one, and teal accents for the other screens. The spec's
`font_names`, `name_colour`, `name_upper`, `pill_label` and `pill_text` say what differs from Classic's.

Its backdrops stay at full brightness, as the rounds need them. The player darkens them as it draws a case's story, to 110/255 as
Classic did (its backdrop node's colour; the cod profile's `TRANSLATED_BACKDROP_DIM`), while **Dim Backdrops** is on (each Claire Hart game's Add-Ons, on by default).

**4:3 Layout** (the game's Add-Ons, on by default; owner, 2026-11-22 as Claire Hart 4:3, renamed 4:3 Layout 2026-11-26 when an
add-on's sliced scenes, User Test's, could have it too, and 4:3 Layout 2026-11-28 when the menus turned 4:3 with it): where the
window is at least 4:3 (a phone or iPad in landscape, a maximized or full-screen window), a case shows in a 4:3 frame: each
scene whole, as Classic framed it, rather than its 3:4 slice (the spec's `scenes`, which keep both), the dialogue 1.35x larger,
and the round at Classic's own 800 x 600 layout. Narrower windows show it as before, and it switches as the window turns or
resizes (`Desktop.wide_frame`, `frame_shape.has_wide_room`). A save's picture is still 3:4.

**The 4:3 games' menus** (owner, 2026-11-28; `reference/C25_43_MENUS_PLAN.md`): a game whose scenes have 4:3 slices
(Claire Hart Classic, Secret in the Shadows, User Test), opened from the game chooser with 4:3 Layout on, turns its menus 4:3 on the
same rule (`Application.menu_wide`), 1365 x 1024 points (`frame_shape.WIDE_MENU`). The main menu is Claire Hart's own
composition: the Title Screen Look's title centred over its background, the buttons two a row below it, the gear beside the
last, the info button in the corner (`HdMainMenu.draw_wide`; the buttons slide in and out as the portrait menu's do, the
left column through the left edge and the right column through the right, `wide_slide`; a look may lay itself out for it in its spec's `wide` part,
`title_look.py`); every Story UI skin draws its own buttons there. The grid takes five tiles a row. The lists, Options and Help &
About keep their 3:4 card at its size and place in the middle, over the 4:3 main menu (`HdShell.frame_area`; taps there go
through `Application.input_dx`), as do the windows, notices and the New Game / Continue popup. The grey launch screen is as wide (only
in these games), the logo centred; the loading band and the end-of-episode menu stay 3:4 between the bands. Aspect Ratio stays one setting for every game.

**In the Creator** (Claire Hart plan Stage 6, owner 2026-11-24), a Cause of Death episode can take `chc` as its **primary
add-on** (Add-ons and settings…): it then has pack 31500's settings (the CoD profile's `ADDON_FEATURE_PACKS`: the skin with
Auto, the narrator's portrait, Dim Backdrops, the green backdrop, its scenes' slices and 4:3 Layout, its title
look and tune on Auto), and draws chc's scenes and portraits by reference. Its Claire Hart round node plays from `chcrounds`.
See [CREATOR.md](CREATOR.md#the-primary-add-on-and-extras).

The tool reads the real hashes from the CoD library, since a catalogue's copies are re-encoded, and stops with an error if a mapped
picture isn't found.

**Unverified:**

- The skin is seen in use on the PC and the g54, not yet on an iPad (ROADMAP 5.13). Romic is confirmed as Classic's own: see
  [CLAIRE_HART.md](CLAIRE_HART.md#not-verified-yet)'s checks.

### `chcrounds`: Claire Hart Classic: Rounds

Optional, for the translated cases (pack 31500): Classic's hidden-object rounds played for real
(Other Games/docs/CLAIRE_HART_ROUNDS_PLAN.md). Without it, or with Use Translated Mini-Games off, a round is the case's
narrated stand-in line. `tools/translate/claire_rounds_addon.py` writes it (via `claire_hart.py rounds`), streaming the archive
to disk as it goes (`write_exp`); `tools/translate/claire_rounds_check.py` redraws every scene from it and compares each with
Classic's own `template.png`. Revision 3 (2026-12-02) adds How To Play's pages (`claire_hart.py rounds --patch`); revision 4
(2026-12-17) words How To Play by input, adds its skill bonus line and the game's [Help pages](#help-pages).

```sh
python tools/translate/claire_hart.py rounds --mirror CLAIRE_HART_DIR --out OUT_DIR [--scenes A,B] [--workers 3]   # FFmpeg on PATH
python tools/translate/claire_rounds_check.py OUT_DIR/CH_Classic_Rounds.exp CLAIRE_HART_DIR [SCENE ...]
```

| Resources | What |
| --- | --- |
| 26000 | The spec, JSON (version 1): `scenes` (folder → `base`, `sprites`, `size` and its `objects`, each `[name, normal, found, hint offset]`, a sprite being `[number in the pack, width, height, left, top]`: its top left in the base's pixels), `rounds` (E-number → its rounds in order, each `[scene, [story object indices]]`), `balance` (Classic's gamebalance.json), `sounds`, `particles`, `fonts` |
| 26001–26787 | The 787 scenes' bases (1026 × 770; EstateBedroom's bg with its shadow), in the scene folders' sorted order, as chc's backdrops: Classic's own PNGs |
| 26800–26865 | The round screen's HUD (`hud_resources`, from the mirror's packed sprite frames by `cocos_frames.py`): every frame of the round scene's, the menus' and the modals' packs, cut whole (the bars, the wheel's segments, the hint orb's back and glass, the combo bar and its frozen look, stars, the summary and pop-up panels...), the orb's sparkle ring, and six animations as sprite packs (the orb's 120-frame fill, the explosion, the hint's starburst and tail, sparkles, smoke); the spec's `hud` names them |
| 26900–26912 | Classic's 13 round sound effects, as WAV (the jingle is chc's 26990) |
| 26930– | Its particle systems: each `.plist`, then its picture |
| 26960– | The Roboto, Roboto Condensed and Roboto Slab faces |
| 27001–27787 | Each scene's sprite pack (`claire_rounds.encode_sprite_pack`): every object's normal then found sprite, Classic's own PNG files after an index (the add-on's 16-bit IDs can't give the 78,577 sprites one each). Repacking them into true-colour atlas pages was tried first and more than doubled the add-on (2.4 GB) |

About 844 MB, built in under a minute.

A group with no normal sprite is no object (KeepersCottage's Handbell). Story objects are resolved as `chc`'s round lines are
(`Mirror.round_items`), then to the scene's object by its normal sprite: 983 in all; E014's Flyer and E125's Snowman Toy have no
sprite in their scenes (`names.json` entries without an object), so those rounds play as Classic picked them. Classic writes five names in lowercase ("love", "flute", "lemon", "microphone", "fleur-de-lis"); they take a capital here.

### `ch2`: Claire Hart: Secret in the Shadows

The add-on of the translated Secret in the Shadows cases (Other Games/docs/CLAIRE_HART_PLAN.md, sequel stages S0–S4), pack
31900. `tools/translate/claire_hart_shadows.py addon` writes it from the sequel's mirror (build 232). **Revision 1**
(2026-11-24) has the story's art and music; **revision 2** adds Secret in the Shadows UI (the dialogue skin, above);
**revision 3** (2026-11-25) adds the Title Screen Look and Music (`--patch` gives a revision 2 build the title without
rebuilding it); **revision 4** (2026-11-25) only its [picker icon](#picker-icons); **revision 5** (2026-12-02) the Case Journal's notebook;
**revision 6** (2026-12-10) only its speaker key (26949, `tools/translate/ch_speaker_key.py`, as `chc`'s). The
cases need revision 1; the tester zips carry revision 6 (2026-12-10). About 653 MB.

```sh
python tools/translate/claire_hart_shadows.py addon --mirror CH2_DIR --out OUT_DIR [--patch OUT_DIR/CH_Shadows.exp]   # FFmpeg on PATH
python tools/translate/claire_hart_shadows.py build --mirror CH2_DIR --out OUT_DIR [--cases 1,2,31] [--cache STORE.json]
python tools/translate/claire_hart_shadows.py report --mirror CH2_DIR
```

| Resources | What |
| --- | --- |
| 26000–26519 | The scenes' clean bases (each round layout's `default` layer, without the objects; else the template), the game's own files at their own size and full brightness, in the scene folders' sorted order. `ch2rounds` takes the same pictures from here |
| 26900–26936 | The 37 tracks, MP3 128 kb/s |
| 26940 | The Case Journal's cue, `DS_Call_Attention` |
| 26949 | Revision 6: the speaker key, JSON (as `chc`'s) |
| 26960–26961, 26990 | Revision 3: the Title Screen Look (its spec and the loading picture's cast over the violet backdrop) and Title Screen Music (the main jingle, the same file as Classic's) |
| 26998 | The spec, JSON (as `chc`'s): looks, look names, pictures, scenes and their slices, tracks, story objects |
| 26999 | The violet backdrop beside CoD's frame (the episode select's own); also the **Backdrop** setting's Secret in the Shadows choice |
| 27000–27257 | The story-object photos: the 253 pictures, then the 5 round sprites photos show |
| 28000–28417 | The portraits, cropped to Classic's head size (the crop rule in the tool's docstring), at 28000 + their place in the sorted list |
| 29100–29118 | Revision 2: Secret in the Shadows UI's spec and pieces (`ch2_dialogue_skin.py`) |
| 29190–29192 | Its faces: Roboto Condensed, Roboto Slab Bold, Roboto Condensed Italic |

**Pack 31900's episodes** (tagged `(CH2)`: the category "Claire Hart: Secret in the Shadows", its violet CH2 badge) require it.
They name their looks through look banks as Classic's cases do (84 looks), dim their backdrops to 102/255 under Dim Backdrops
(the sequel's own value), show the narrator's portrait in narration, and show a story photo one line at a time, framed as
the game's, above the dialogue box at its right (service 225's `STORY_OBJECT_PHOTO`). The sequel's journal is the pause
menu's **Case Journal**: one page a part, rewritten at each unlock with a notice and its cue.

### `ch2rounds`: Claire Hart: Secret in the Shadows: Rounds

Optional, for the sequel's translated cases (pack 31900): its hidden-object rounds played for real
(Other Games/docs/CLAIRE_HART_SHADOWS_ROUNDS_PLAN.md), on the sequel's own round screen (`desktop_shadows_round.py`), its HUD
placed from build 232's round scene. `tools/translate/claire_hart_shadows_rounds.py` writes it (`claire_hart_shadows.py
rounds`; `--story` takes the scenes' bases from `ch2`, `--patch` gives a revision 1 build How To Play, its rounds' new keys and
its HUD cut again without the hour-long build). Revision 3 (2026-12-17: only the game's [Help pages](#help-pages) added).

```sh
python tools/translate/claire_hart_shadows.py rounds --mirror CH2_DIR --out OUT_DIR --story OUT_DIR/CH_Shadows.exp   # FFmpeg on PATH
```

| Resources | What |
| --- | --- |
| 26000 | The spec, JSON: `scenes` (folder → `base` (a resource, or `[ch2, resource]`: the story add-on's same picture), `sprites`, `size`, `objects`, each `[name, kind, normal, found, hint offset]` with the kinds of `shadows_rounds.KINDS`, a multi-part object's `parts`, and its `close_up`: backing, hotspot cutout and glow), `rounds` (key → `[scene, [story objects], location, spotlight]`, 855), `balance` (gamebalance.json), `hud`, `sounds`, `particles`, `fonts`, `spotlight`, `tutorial` (How To Play's pages, pictures and Claire) |
| 26001–26512 | The scenes' bases not shared with `ch2` |
| 27001–27512 | Each scene's sprite pack (`claire_rounds.encode_sprite_pack`) |
| 28000–28217 | The HUD: every named frame of the game's UI atlases (`claire_hart_shadows_frames.py`'s table, each frame from its own texture) |
| 28600– | The 22 sound effects, as WAV |
| 28700– | The particle systems |
| 28800–28821 | The Roboto, Roboto Condensed and Roboto Slab faces |
| 28900 | The spotlight rounds' overlay |
| 28950–28959 | How To Play's nine pictures and Claire's standing picture |

About 573 MB. Story objects are resolved by name (decision G2): 630 of 646; the 16 the game couldn't place either are left out.

### `shssd`: SD Portraits

Optional, for SHS's **SD Portraits** and **SD Background Tints** (Options › Look; the second is offered only with this
add-on; [RUNTIME.md](RUNTIME.md#hd-art-for-standard-episodes-this-fork)), and **Restore SD Scenes** (Options › Reading,
offered only with revision 4; [RUNTIME.md](RUNTIME.md#story-corrections-this-fork)). Revision 4. It holds the standard originals of
the HD portraits an install shows that its own files lack, and (revision 2, 2026-11-25) the standard backgrounds the
tinted scenes of `TINTS_OF_EPISODE` are fitted from, at 26000 on in no particular order: the app finds each by content
(`hd_twins.build_from_map` gathers the originals into `sd_portraits/` and makes the tinted pictures in the twin store;
adding the add-on reads only the add-on, and removing or replacing it gathers the originals again). Its pack is 32100.

`tools/build_sd_addon.py --source LIBRARY --install INSTALL --scene-source REFERENCE_FOLDER --out DIR` builds it from the player's own standard episodes
(`--source`: a library holding them, such as a reference library) for what INSTALL (a zip, a folder or an `.exp`, such as
the tester bulk zip) shows: every HD portrait in INSTALL's files whose originals (the twin map's `SD_OF`, and an
episode's own different look in `SD_OF_EPISODE`) are all absent from INSTALL. For the v1.1.0 bulk zip that is 471
pictures (the tinted scenes' 22 backgrounds among them). Revision 3 (2026-12-16) adds the 6 standard backgrounds
Restore SD Scenes needs (`story_corrections.sd_scene_pictures`): 477 pictures. Without it, SD Portraits still shows every original the library's standard episodes hold.

Revision 4 (2026-12-16) adds the scenes HD cut (`story_corrections.CUT_SCENES`): The Storm, Part 1's and The New Girl's
scripts rebuilt with the standard release's lines, and the crash sound, after the pictures (480 resources). The scripts
are made from the player's own standard and HD episodes, found by fingerprint in `--scene-source` folders, and each must
match the fingerprint the app expects. `--previous` carries an earlier revision's pictures over instead of gathering
them again:

    python tools/build_sd_addon.py --previous SD_Addon_SD_Portraits_r3.exp --scene-source REFERENCE_FOLDER --out DIR

### `split-art`: Split Packs Art

Made by the library itself, never built or imported by hand (owner, 2026-12-05; `split_art.py`). Data Management's
**Split Packs** turns a pack into one episode per story (`pack_split.py`; the split record is resource 9,
[SCHEMA.md](SCHEMA.md#split-episode-extension-shshd-runtime)). Where the game numbers a pack's art (`cod/split_art_data.py`, `shs/split_art_data.py`, from
`tools/export_split_art.py`), its split episodes keep only their scripts and require this add-on, which holds each
distinct piece once at a fixed number from 50000 on; a split episode's record maps its own art numbers to them. The
numbers are the same in every library, so an import or a LAN sync merges two libraries' copies piece by piece. Both games' add-ons have this one id and count from
50000, so an import checks each piece against the game's numbering and leaves out the other game's, and the chooser's Add
Content goes by the pieces, not the id (`split_art.store_game`). A pack
whose bytes differ from the numbered ones keeps whole copies. Splits made before their game shared its art are made
again with it shared as their library opens (`pack_split.share_art`). It counts as part of the game: Data Management's
Add-Ons page doesn't list it, Storage counts it with the episodes, and Sync and Export Episodes still carry it.

## Settings

Switches that only concern translated games and addons live on **Options › Add-Ons** (`ADDON_KEYS` in `desktop_pause_hd.py`), which
hides itself when none of them is offered. On the menus a switch shows when the library has what it concerns. In play, it shows
when it concerns that episode. The game tags each switch wore before its label (`SWITCH_BADGES`) are retired (owner, 2026-11-28:
each game's Options hold only its own rows); a label naming another game still names it in that game's colour (`LABEL_TINTS`:
the X360 Arena Skin's X360).

| Switch | Shown when |
| --- | --- |
| Use Translated Mini-Games | Translated episodes with minigames |
| Unlimited Hints | An add-on game whose rounds have one recharging Hint (its manifest's `hint_setting`); off by default, and on, the Hint never waits |
| '08 Backgrounds | '07 BREW episodes |
| Java '08 Look | '08 BREW episodes, with an addon built with the Java demo |
| Hi-Res Portraits | New Rules episodes |
| MS3 Characters | X360 episodes |
| Smartphone Music | SHS '11 episodes |
| Use Word Grid Skin | SHS '11 episodes, with HD's word game art |
| HD Portraits in CoD | CoD with `chslim` imported |
| Dim Backdrops | Claire Hart's translated cases (pack 31500); on by default |
| 4:3 Layout | Claire Hart's translated cases and any add-on's sliced scenes (`backdrop_slices`); on by default |
| Cast Couples | High School Story's episodes (`TRANSLATED_CAST_COUPLES`): its cast couples (Nishan and Sakura, Julian and Autumn, Mia and Katherine, Kallie and Koh, Ezra and Payton, Calvin and Ryan) date where the player dates neither; off by default, each game its own (owner, 2026-12-01) |
| Date Salvage | High School Story's episodes (`TRANSLATED_DATE_SALVAGE`): a failed date night may be salvaged, as HSS's paid salvage was; off by default, each game its own (owner, 2026-12-04) |
| Use SHW Art in Preview | The Surviving Hollywood Preview, with `shshw` imported |
| Use X360 Arena Skin | New Rules episodes with `shsx360` imported; in play, also Use Translated Mini-Games on |

They're listed in the episode list's order of their games ('07, '08, New Rules, X360, '11, then CoD's), and last the two that need
two add-ons, Use SHW Art in Preview and the X360 Arena Skin (owner, 2026-11-19; `desktop_pause_hd.ADDON_KEYS`). DSi Backgrounds is a Look option (above).

**Each add-on game's own Add-Ons** (owner, 2026-11-28; it was one Per-Game Settings page for all of them): opened as its
game from the game chooser, a translated game's Options show its own rows alone on Add-Ons (New Rules: Use Translated
Mini-Games, Hi-Res Portraits and the X360 Arena Skin; Claire Hart's: Dim Backdrops, 4:3 Layout, Power-Ups and Round
Style; `game_chooser.addon_rows`), as the pause menu shows a story's. **Story UI is on Look for every game** (Extras until ROADMAP 3.70), an add-on
game's too (owner, 2026-11-30: Claire Hart's games had it under Add-Ons, CoD under Extras). SHS's and CoD's own Options
have no Add-Ons: HD Portraits in CoD is on its Look, SHS's DSi Backgrounds and SD Portraits on its Look, and '11's
Memory for Word Grid and Use Translated Mini-Games on its Play Aids. Use Translated Mini-Games, Dim Backdrops, 4:3 Layout, Cast Couples, Date Salvage, Power-Ups, Round Style, Unlimited Hints, Story UI, Title Screen
Music, Backdrop and Bonus Scenes, and Play Aids' Choice Hints and Ask to Skip Mini-Games, keep **a value per game** (`menu.PER_GAME_PREFERENCES`, settings.json `per_game`); a game opened the first
time takes the shared value saved before games kept their own. Episodes made in the Creator count for a switch through their
primary add-on.

**Backdrop** (Display, every game; owner, 2026-11-28, C2 third pass) is what fills the window beside the frame, one choice
joining SHS HD Backdrop's old switch and CoD's Backdrop (`menu.backdrop_value`, kept as `hd_backdrop` and `ch_backdrop`): Off,
**SHS HD** (SHS HD's collage, with the HD art), and in CoD's games each held add-on's (Claire Hart Classic's green with
`chslim`, Secret in the Shadows' violet, a made add-on's `side_backdrop`). Each add-on game starts on its own add-on's
(`game_chooser.own_backdrop`), the others on what they showed before.

**Title Screen Music** (the main menus, on Look, each game its own; owner, 2026-11-28) chooses the tune the main menu plays,
once, as its own: **Surviving High School** or **Cause of Death** (the other game's read from its library once it's imported,
`Application.base_title_tune`), or a translated game's title tune from its addon, offered when this library holds that addon
(`TITLE_MUSIC` in the game's profile). Each game starts on its own: SHS and CoD on theirs, an add-on game on its add-on's (one
without, on its library's). Default and Auto are retired; a kept Default reads as the game's own tune:

| Choice | Addon | Resource | The game's |
| --- | --- | --- | --- |
| '07 / '08 | `shsbrew` | 26906 | Track 8006, the MIDI both games share |
| New Rules | `shsnr` | 26988 | Track 8 |
| X360 | `shsx360` (revision 15) | 26996 | `music/main_menu` |
| '11 | `shs11` | 26981 | Track 1, the main menu's one full tune; started 0.9 s in, past its silence (`audio.mp3_from`) |
| Surviving Hollywood | `shshw` | 26907 | Cue 3007, the main menu's tune |
| Claire Hart Classic (CoD) | `chc` | 26990 | `Claire_Hart_Main_Jingle` (13 s), which Classic's episode select plays once after Play Now (`playsoundonload.js`), as an MP3 |
| Secret in the Shadows (CoD) | `ch2` (revision 3) | 26990 | The same jingle: the sequel ships the file byte for byte, so `ch2` carries its own copy for a library without `chc` |

**Title Screen Look** (owner, 2026-11-16; the setting retired 2026-11-28): a translated game opened from the game chooser wears
its own title art from its addon (`TITLE_LOOKS` in the SHS profile), SHS and CoD their own. The
gold buttons, their backdrop, the gear and the info button stay; the wood, photo, ribbon and title give way to the game's
(`title_look.py`), and the episode picker's backdrop follows. The first launch still drops the photo in and fades the title in
where the look has them. BREW's editions are two looks: SHS '08 (31000) wears '08's and SHS '07 (31100, 31200) '07's, each opened
from the game chooser. The looks are built by `tools/translate/title_looks.py`; which addon revisions carry
them is listed with each addon above as they land. The plan: `reference/TITLE_SCREENS_PLAN.md` beside the repository.

Cause of Death has two (the CoD profile's `TITLE_LOOKS` and `TITLE_LOOK_PACKS`). **Claire Hart Classic**: Classic's Play
Now screen, its misty forest and Claire and Paul over the gem banner, from `chc`'s spec at 26960. **Secret in the Shadows**
(`ch2` revision 3, 26960–26961; owner, 2026-11-25): the episode select's violet backdrop (26999) under the cast and logo of
the game's loading picture (`gameLoading/main_loading`: Troy, Claire, Paul and Harper over the banner), cut from its dark
nebula with soft edges, as the game has no cut-out of them; `claire_hart_shadows.py addon --patch` gives a revision 2 build
both, with the jingle, without a rebuild. Chosen, a look replaces CoD's painting behind the same buttons, laid out as SHS HD's
menu lays a look out (its picture is the look's title, fading in), and the episode lists' backdrop follows.

## Data Management

**Options › Data Management › Add-Ons** lists a library's addons, and hides itself when there are none. From the chooser it's always there, and picks the game first when both have a library. In a game it lists that game's (owner, 2026-12-09; ROADMAP 3.69; `data_scope.scope_addons`): an add-on game's own add-on and those its episodes need; SHS's or CoD's own, those their episodes need and those no episode needs that are no add-on game's own (the X360 Arena Skin). An add-on game's **Delete <Game>** removes its own add-on and those only its episodes need, unless another game of the library is in the same add-on. **Split Packs Art** ([below](#split-art-split-packs-art)) is part of the game, not listed here, so it is never exported or deleted from this page. Each addon has:

- **Details:** its ID, revision and size, and the episodes that need it. Reading those takes a moment the first time, as the manifest doesn't record them (`ContentLibrary.episode_requires`).
- **Export:** its file, under its own name, into the Exports folder.
- **Delete:** after a warning that counts the episodes needing it. Those show the "needs the addon" message until it's imported again, and their saves stay. It also lets go of a game left for the main menu, which could be drawing from it.

Elsewhere:

- **Add Content** (Data Management's first row; Add Episodes before 2026-11-21) takes addons and fonts too, and says how
  many of each came. Episodes have versions of their own (resource 5, [SCHEMA.md](SCHEMA.md#episode-version-extension-shshd-runtime)): a newer one replaces an older copy, and the notice says how many were replaced, kept or left out.
- **Library Info** lists them, and **Storage** counts them apart from episodes.
- **Verify Library** checks them. A damaged file is removed, and importing the addon again restores it, as it does an episode's.
- **Export Episodes** exports only what you chose. When those episodes need addons, it says so afterwards and offers to export those too.

## Sync Devices

The send page's **Episodes & Add-Ons** switch sends every addon the other device lacks or holds at a lower revision, whether or not an episode being sent needs it, as optional addons aren't declared by anything. A same-revision rebuild stays where it is, since neither device can tell which is newer. An addon standing in for another counts as holding it, and receiving a full pack deletes the slim one it supersedes. A sync from inside a game (sync protocol 4; ROADMAP 3.69, `sync_flow.addon_kept`) sends only that game's: from an add-on game, its own add-on and those its episodes declare; from SHS or CoD, every add-on but the add-on games' own.

They travel in the offer step of [`lan_sync.py`](../packages/engine/src/exp_runtime/lan_sync.py), as `addons` beside `episodes`. A whole library sent to a device without one carries them already.

## In the Creator

See [CREATOR.md](CREATOR.md#add-ons). A project can take pictures, sounds and cutscenes from an addon by reference, or copy pictures and sounds in. One addon can be its **primary**: the episode then takes that addon's settings (frame, relationship icons, answer music, switches) as its translated stories have them. Others are extras, for their pictures, sounds and mini-games. It also makes addons: **New add-on…** opens an addon's own window over the folder described below, and **Move to add-on…** moves an episode's files into one ([CREATOR.md](CREATOR.md#making-an-add-on)). It makes skins and hidden-object rounds too (rounds from layered pictures); a skin or a set of rounds made by the steps below goes in as files.

## Writing your own

An addon is a folder of your own art, sounds and data, packed by `tools/addon_pack.py` (owner, 2026-11-25;
CUSTOM_ADDONS_PLAN.md). It needs no change to the player: what a built-in game lists in its profile's tables, an addon
declares in its **manifest**.

```
python tools/addon_pack.py my-addon my-addon.exp     # build it
python tools/addon_pack.py my-addon --check          # check it, write nothing
```

### The folder

| File | What it is |
| --- | --- |
| `addon.json` | `{"id": "made", "title": "A Made Game", "revision": 1}`; optionally `"pack"` (its metadata's pack, by default the manifest's) and `"supersedes"` (`{"old-id": revision}`) |
| `features.json` | the manifest (below); optional |
| `speaker_types.json` | who your people are, for SHS HD's look over Cause of Death ([Speaker types](#speaker-types)); optional |
| `26999 frame.png`, `26000-rounds.json`, ... | each resource, named by its number (10 to 65535); subfolders are fine |
| `_notes.txt`, `README.md` | left out |

The packer refuses, before writing anything:
- a number used twice or out of range;
- a file the manifest names that the folder lacks (an ambience loop included);
- a round key outside the declared range;
- JSON that doesn't parse, or a picture that doesn't open;
- a picker icon spec (26950) that isn't well formed or names a picture the folder lacks;
- a speaker type for a look or picture the add-on lacks, a type that isn't one, or one picture given two types.

It then reads the result back as the player will. Raise `revision` with every rebuild you hand out, so an import replaces
the older copy ([Revisions and rebuilding](#revisions-and-rebuilding)). Your episodes name the addon in their resource 4
(`addons.requires_bytes([(id, revision)])`); the Creator does that for a project that uses it.

### The manifest

`features.json` (resource 26948), version 1. Every part but `version` and `game` is optional, and each becomes the entry a
built-in game has in its profile's table of the same meaning (`addon_features.py`). A built-in game's own entries always win,
so an addon can't change a value one has; it can add a switch a built-in pack doesn't set. Claire Hart's two games are declared this way too, by the CoD profile (`ADDON_MANIFESTS`
in `cod/profile.py`, the `chc` and `ch2` manifests), and are built-in in the same sense.

```json
{"version": 1, "game": "cod", "pack": 31950,
 "tag": {"code": "MADE", "badge": "MG", "colour": [40, 90, 160], "category": "A Made Game"},
 "primary": true, "narration_portraits": true, "backdrop_dim": 96, "story_photo": true, "case_titles": true,
 "look_banks": {"spec": 26998, "base": 30000}, "backdrop_slices": {"spec": 26998}, "frame_backdrop": 26999,
 "side_backdrop": {"key": "made", "name": "A Made Game", "resource": 26997},
 "title_look": {"key": "made", "name": "A Made Game", "spec": 26960},
 "title_music": {"key": "made", "name": "A Made Game", "resource": 26990},
 "skin": {"key": "made", "name": "A Made Game", "spec": 29100, "font_prefix": "MADE"},
 "rounds": {"spec": 26000, "key_base": 31000, "key_count": 100, "rules": "shadows"},
 "ambience": {"loops": {"26010": [26901, 0.5], "26011": [26902, 1]}},
 "feedback_cues": {"26903": 1, "26904": -1}, "stat_hints": {"32000": 1, "32003": -1}, "choice_loops": true}
```

| Part | What it does |
| --- | --- |
| `pack` | the pack number your episodes carry; the per-pack parts below apply to them |
| `tag` | episodes titled "Name (MADE)" are filed under `category` with the badge; they find it whether imported before, with or after the addon |
| `primary` | the Creator can make it a project's primary addon, so a project's episodes take these settings |
| `narration_portraits`, `backdrop_dim`, `story_photo`, `case_titles` | as Claire Hart's cases have them (Cause of Death) |
| `look_banks`, `backdrop_slices` | portrait looks and 4:3 scene slices, in the specs' formats `tools/translate` writes |
| `frame_backdrop`, `side_backdrop` | the picture behind the frame (round a scene with no slice; in a taller frame a photo covers it, scaled and cut at the edges, and a repeating pattern grows by its repeat); a choice for the Backdrop setting |
| `frame_backdrop_fills` | `false` keeps a frame backdrop that is a photo from covering the frame: it is drawn as a panel is (Claire Hart's) |
| `minigames` | `true` when Use Translated Mini-Games changes your episodes (they play your rounds for real, else tell them as a line) |
| `hint_setting` | `true` when your rounds have one recharging Hint (rules `powerups: "hint"`): your game's Add-Ons offer Unlimited Hints, off by default. Claire Hart's Power-Ups setting never reaches your rounds; the add-on maker writes this for you |
| `title_look`, `title_music` | your game's title screen (worn when it's opened from the game chooser) and its tune for Title Screen Music |
| `skin` | a Story UI skin, in the Claire Hart skin's spec format (`ch_dialogue_skin.py`); your game starts on it ([below](#skins)) |
| `rounds` | hidden-object rounds (below) |
| `choice_marks` | Choice Hints' authored answers, by episode id (or `"pack:id"` for another pack your add-on serves): `{"12": [{"options": ["Yes!", "No."], "marks": {"0": "right", "1": "wrong"}}]}`, each question matched by its options (spaces trimmed) and by its `title` and `text` where given; `right`/`wrong` (or `better`/`worse`) show over the preview's hints for the answers named |
| `descriptions` | Its episodes' info cards, by episode id: `{"12": "A line or two on where the story starts."}`. An episode's own description (the Creator's Description field) comes first. An app older than v1.3.0 ignores it |
| `ambience` | scene background sound (below) |
| `feedback_cues`, `stat_hints`, `choice_loops`, `relationship_key` | Choice Hints in your episodes: sounds (service 79) or music (80) that mean a right (+1) or wrong (-1) answer; owner-0 stats whose change, times its weight (-100 to 100, not 0), is better or worse, weighed against each other; `true` to read an answer that only loops back to its question as wrong (as Creator stories do); and the relationship property to read in place of 407, where yours runs finer than SHS's icons. Built-in packs keep theirs in `shs/profile.py` (`TRANSLATED_FEEDBACK_MUSIC`, `TRANSLATED_STAT_HINTS`, `CHOICE_LOOP_PACKS`) |

Keys are lower case letters, digits and `_`, and not one of the settings' own values (`off`, `default`, `auto`, `hd`, `shs`,
`cod`: `addon_features.RESERVED_KEYS`). A choice's `name` is what the settings show. A broken manifest is refused at import,
with the reason.

### Help pages

`help.json` (resource 26947), version 1: the Help pages of the add-on games the addon belongs to, which the pause menu's and
the main menu's Help & About show for that game in place of Surviving High School's or Cause of Death's
(`addon_help.py`). Each game key (the chooser's: `nr`, `shw`, `chc`...) lists its pages in order, each a title and a body:

    {"version": 1,
     "games": {"nr": [{"title": "Instructions", "body": "..."},
                      {"title": "Controls", "body": "{Tap} a choice to pick it. {Pause} to pause."}]}}

A body breaks into paragraphs at blank lines, as the other Help pages do. A phrase in braces names the player's input in
three forms, touch screen, mouse and controller, `{Touch the screen|Click|Press A}`; a few have names: `{tap}` / `{Tap}`
(tap, click, press A), `{tapping}`, `{taps}`, `{touch}` / `{Touch}` (touch, click, choose), `{pick}` / `{Pick}` (tap,
click, pick) and `{pause}` / `{Pause}` (how to open the pause menu); `~game~` is the game's title. Braces that are neither
stop the packer (`addon_help.problems`), since the player would show them as written. The player's own "In This Player"
page follows the game's pages; `"phone_original": false` beside `games` marks a game that isn't translated from a phone
game (one made in the Creator, which writes it, or User Test's PC case), and that page then says nothing about a phone
original's keys or its stories being translated. A game whose addon has none shows
that page and a short About instead. The first addon in the library with pages for a game wins; a record that can't be read
is skipped, with a warning in the log.

A page titled About gets this project's blocks, as Surviving High School's and Cause of Death's own About pages have them:
the unofficial-project notice, the runtime links and the parent game's special thanks after its first paragraph (or in
place of a paragraph `~ours~`), and this player's version, the upstream runtime's and the licence line at the end. The pages
themselves are the original games' text, so they're written outside the project and packed by
`tools/translate/addon_help_pages.py` (each add-on builder includes them when they're on hand). They ride in shsbrew
(`brew07`, `brew08`), shsnr, shs11, shsx360, shshw, shshss (`hss`, revision 42), and in Claire Hart's rounds add-ons (`chc`, `ch2`). In the Creator,
an add-on's **Help** page writes its own game's (under its game key: the Title Screen Look's, which the add-on window
makes the add-on's id), with drafts to start from ([CREATOR.md](CREATOR.md#making-an-add-on)). They show only for an
add-on game, one with a picker icon and a Title Screen Look.

A translated story's own instructions take the same three forms as `$[...]` (`$[Tap] to reverse directions.`,
`$[Tap|Click|Press A] to start`; `$[Pick]` gives tap, click, pick), which the engine fills as the line shows
(`addon_help.story`, from `substitute` and `shown_raw`); a story keeps its braces, which its font draws as button pictures.
The translators write it where an original told a phone's keys: Fall '06's tutorial and catch pages (`brew.INPUT_EDITS`),
The Bright Lights' mini-game pages (`shw_full.INPUT_EDITS`), New Rules' "Press OK to start", Sequences and name entry
(`newrules.INPUT_EDITS`). Read-line keys keep the token, so a line counts as read whatever the input.

### Rounds

An addon's rounds are in Secret in the Shadows' spec format (`ch2rounds`: scenes, sprite packs, objects as `[name, kind,
normal, found, hint]`), and play under the rule set `rules` names, `shadows` or `classic` (Round Style still chooses). Their
keys are `key_base` up to `key_base + key_count - 1`, within 30800 to 32767, one range an addon. A story plays one with
service 226 behind **Real minigames?** asking for `addon_round` (service 70 selector 209). Without HUD frames of its own
(the spec's `hud`), the rule set's addon's (`ch2rounds`, `chcrounds`) are used, frame by frame. With its own `hud` and
`fonts` it needs neither: the sequel's round screen then also takes the spec's `sounds`, `spotlight`, `tutorial` and
`colours` (`label`, `text`, `title`, `count`) where it has them, and draws its own buttons where its `hud` has them
(`btn_menu`, `btn_hint_full` / `btn_hint_empty`, `btn_arrow`, `btn_close`, `pip_frame`, with `slices` for a 9-patch
frame's insets), placed by `buttons` (`menu`, `hint`: [x, y, height] in the bottom bar's units; the Hint level with the
Menu by default), with `bottom_art` pictures behind the list. User Test's add-on is the example
([ENGINE_ABI.md](ENGINE_ABI.md) 5.6c).

The spec may also set, under the sequel's rules ([ENGINE_ABI.md](ENGINE_ABI.md) 5.6c):

| Option | Where | What |
| --- | --- | --- |
| `list_size` | `rules` or a scene | names listed at once, 1 to 9 (seven or more: three rows); a scene's own wins over `rules` |
| `to_find` | `rules` or a scene | finds a round asks for, 1 to 18 (default: the sequel's 12 and Clairvoyance's 6 more); User Test's 9 with `list_size` 9: the whole list at once, the round over when it's found |
| `scoring` | `rules` | `false`: no score, combo, Time Warp or stars; the summary shows objects found and time |
| `counted` | a scene | multi-part objects found piece by piece in any order: "Bird ×3" counting down |
| `list_pictures` | a scene | `{"object": resource}`: a picture (a silhouette) in the list instead of the name |
| `powerups` | `rules` | `"hint"`: one Hint, refilling over `hint_refill_s` seconds (default 45) after each use, and no Psychic Sensor, Time Warp or Clairvoyance; Round Style = Secret in the Shadows gives the sequel's back where `ch2rounds` is held |
| `spam` | `rules` | `false`: no "Not So Fast" lock on rapid taps |
| `scene_between_bars` | `rules` | `true`: the scene's height fills the space between the top and bottom bars instead of the whole frame, so objects at its top and bottom edges are never under a bar (where the scene leaves the frame, under the bars and beside it in a wide frame, its own blurred, darkened copy shows); without it a scene fills the frame's height, as Claire Hart's |

### Skins

A skin's spec is the Claire Hart skins' (`ch_dialogue_skin.py`, `ch2_dialogue_skin.py`): its boxes, name tab, ring and
disc, the Continue pill, colours and fonts, and optionally `ui` for CoD's other screens (without it they keep CoD's art).
A manifest of either game may bring one: an SHS add-on's dresses SHS's dialogue the same way (High School Story's).
These parts let a skin of your own differ further:

- **Fonts:** name your faces with the manifest's `font_prefix`, as Classic's are CHRomic: `font_names` like
  `{"body": "MADE15", "narration": "MADEItalic15", "name": "MADE17", "pill": "MADE12"}`, a size after the prefix and an
  optional `Bold` and `Italic`. The faces are TrueType files of the addon, named in the spec's `fonts` (`body`, `bold`,
  `italic`, `ui`); a skin without an italic has its narration slanted. Include a font's licence with it where it asks.
- **A face with an edge:** `outlines`, `{"bold": {"fill": [r, g, b], "stroke": 0.16}}`: that face drawn in its own
  colour with a white edge under it, the stroke a share of its size, as SHS HD's names are (High School Story's maroon
  Freshman names: `tools/translate/hss_dialogue_skin.py`). Give `name_colour` white then, so nothing tints the fill.
- **The name at the box's left:** `tab.align: "start"` puts the tab at the box's left end (as SHS's own names sit), set
  smaller as a long name nears a right-hand ring; with the ring on the left (the player's) it sits just past the ring,
  which would cover the box's end. A tab picture with nothing in it leaves the name alone on the box's top edge.
- **A Continue of another size:** `pill_size`, `[w, h]` in units (default Classic's 72 x 20). A Continue whose label is
  in its art (High School Story's NEXT, in its own bitmap font) has `pill_label: ""`, and the screens' buttons then need
  plain pictures of their own: `ui.pill`, `[idle, pressed]`.
- **Menus that ask in their title:** `ui.panel.title_face` (a `fonts` key: the title in a face of its own),
  `ui.colours.title_edge` (a white edge round the title), `ui.panel.text_as_title` (a choice with no title of its own
  shows its question there), `ui.text_shadow: false` (no drop shadow under light text), and `fonts.ui` given as a role,
  `"arial-rounded"`, for text in a face the player supplies rather than one of the addon's. High School Story's skin uses
  them all.
- **A stopwatch for a timer:** `ui.clock`, `{"dial": picture, "hand": picture, "size": [w, h], "pivot": [x, y]}`: the dial
  and the hand, one frame size, the hand turning once round its pivot as the time runs out, at the panel's lower left.
  Without it a timer is the `ui.timer` bar.
- **SHS HD's screens:** an SHS add-on's skin dresses SHS HD's choices, name entry, character picker, message panel and
  in-story pause menu with its `ui` pieces, as Claire Hart's do CoD's (the chapter title card and the bottom bar stay the
  game's). More `ui.colours` for them: `field_text` and `caret` (the name entry's field), `page` and `rule` (the pause
  menu's text pages and rules; Classic's dark teal by default).
- **The title screen's buttons:** where a skin dresses the menus (Story UI set to it by name, or an add-on game, which
  starts on its own skin), SHS HD's main menu draws its buttons and the gear as the skin's `ui.pill` with their labels in
  `fonts.ui` and `colours.pill_text`, and its busy card and windows as the skin's popup, as CoD's does for Claire Hart's
  (`desktop_main_hd.HdMainMenu.skin`; owner, 2026-12-01). The backdrop, the photo and the buttons' places stay. A light
  label on a busy pill may take an edge, `ui.pill_edge` `[r, g, b]` (High School Story's dark green round its white),
  instead of the drop shadow.
- **The menus' screens** (owner, 2026-12-05): with the skin on the menus, SHS HD's Options (and its pages, Data
  Management's included), Help & About, Episodes On Demand, Now Airing or Story Order and the grid's cards and buttons
  wear it too, as CoD's do Claire Hart's (`desktop_pause_skin.SkinnedPauseMenu` as the main menu's card;
  `desktop_skin_lists`: the list and grid mixins CoD's screens now share). A light skin's list (its `ui.colours.page`
  light, High School Story's cream) takes rows on its page, its `rule` between them, category bands in its `band` (else
  its `title`) and the play icons in its `teal`; `ui.colours.list` (SKIN_STYLE's names) overrides any of them. The grid's
  tiles and the game chooser keep the app's look.
- **A square frame:** `portrait_window`, the side (in the ring's 128 units) of the square the ring leaves open. The
  portrait then fills that window: scaled to its width, its top kept, cut to the square. Without it, the portrait
  stands on the disc and rises out of the ring, as CoD's do. The dialogue, choices and the character picker all draw
  it so.
- **Light pieces:** the `ui` pieces carry light text by default (`colours.text` on the panel, `lit` on a lit row, `gold`
  for a popup's title). Where your rows, pills or popup are light, give their text its own colour in `ui.colours`:
  `row_text`, `row_lit_text`, `pill_text`, `popup_title`, `popup_text`. Dark text is drawn without the drop shadow.
- **Shapes:** `ui.panel.tab_clear`, the art pixels at each end of the title tab a title keeps off (default 40; User Test's
  plate keeps its bolts clear, so its middle grows instead); `ui.panel.untitled_tab: false`, no tab over a panel with no
  title (a choice that asks nothing): the header's plain run before the tab is stretched across instead (without it the
  tab shows, empty, as Classic's does); `ui.row.end`, the art pixels at a row's right end the menus' controls keep
  clear of (User Test's tags end in an arrow).
- **A switch of your own:** `ui.switch`, `{"on": picture, "off": picture, "size": [w, h], "on_label": [text, x, y],
  "off_label": [...], "label_px": 17, "label_colour": [r, g, b], "height": points}`: the menus' on/off switches are
  drawn with it (labels at their art pixels, the whole `height` points high), and the iOS host's native switch is not
  placed over them.

### Ambience

`ambience.loops` gives backdrops (by resource number) a loop of the addon's own: `[loop, volume]`, the volume a share
(0 to 1) of Sound's. While a story frame draws that backdrop, the loop plays under the music, which goes on as it was:
a room's hum, a street (owner, 2026-11-26; `ambience.py`). Cause of Death's own engine has no such channel, since its
sounds play once and only its music loops.

- **Changes fade:** the old loop fades out over 0.8 s, then the next fades in. Backdrops that share a loop play it on.
- **Decoding:** a loop is decoded the first time it plays and kept for the backdrops that come back (up to about 24 MB
  of them). The decode stops the music while it runs, about a second for a 72 s loop on a phone. Optional
  `ambience.preload` lists up to 8 of the loops to decode ahead instead, as a cutscene's first frame loads, while the
  music is held anyway: the long loops a story reaches soon after an opening cutscene.
- **Silence:** a title card's picture, a mini-game or black has no loop. It also fades out with Sound off or at 0, in the
  pause menu, while the window is inactive, and while the story's panels or a cutscene hold the music. It starts from
  its beginning when it comes back.
- **Hosts:** desktop and Android keep the mixer's channel 0 for it, so effects never take it. On iOS it is an effect
  track told to repeat. A host that stopped it (leaving the episode, the app sent to the background) has it started
  again, faded in.
- **Saving:** nothing is saved. The backdrop is, and the loop follows it after a load, Undo or Skip Ahead.

MP3 loops repeat without a gap on desktop (SDL_mixer 2.8 drops the encoder's padding). Make each one a seamless loop
of its own, and set its level against your music's.

### Speaker types

Cause of Death gives every speaker one type, and SHS HD's look over a Cause of Death story (Story UI "Surviving High
School") colours each by theirs: blue, pink or gray. A Cause of Death add-on says who its people are in
`speaker_types.json`; the packer turns it into the add-on's speaker key, resource **26949** (owner, 2026-12-10;
GENDER_KEY_PLAN.md G2):

```json
{"looks": {"Mara": "pink", "Tom": "blue"},
 "pictures": {"29300": "gray"},
 "names": {"Radio": "gray", "Ann": "pink", "Voice": "person"}}
```

- **`looks`:** by the names in the add-on's looks spec (26998's `look_names`). Each of the look's five pictures takes the
  type.
- **`pictures`:** any other picture by its resource number (a portrait that isn't part of a look).
- **`names`:** speakers of named lines without a portrait. `"person"` keeps SHS's yellow named-line box, while a type
  colours it: gray for a thing (a phone, a radio), blue or pink for someone you know.
- **Types:** `"blue"`, `"pink"` and `"gray"`.

Anyone left out is gray in that look, and a name left out keeps the yellow box. The pictures are matched by their bytes
(`hd_twins.fingerprint`), so an episode showing the add-on's picture gets its type. A story's own episode can carry a
key too (SCHEMA.md, resource 10: the Creator writes it for its characters), and that wins. `tools/addon_pack.py --check`
lists who is what. Don't also put a `26949` file in the folder: the packer refuses both.

### By hand

The packer writes resource 4 with `addons.provides_bytes(id, title, revision)`, resource 1 with a `Metadata` of your pack
and episode 0, and saves with `exp.encode_exp`. `x360.build_addon` and `chslim.build` are short worked examples of the same.
