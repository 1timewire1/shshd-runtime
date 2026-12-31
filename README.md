# SHSHD Runtime

An experimental compatible engine for **Surviving High School** (including its
iPad **HD** release) and **Cause of Death**, aiming to reproduce the original
interface and gameplay. It executes the original KiWi scripts and reads
graphics, fonts, audio and episode data from files supplied by each player.

SHSHD Runtime is a fork of Josh Mcdaniel's
[exp-runtime](https://github.com/joshrmcdaniel/exp-runtime). It adds SHS HD's
own screens, ported from the iPad app, and plays Cause of Death in the same
presentation. It is a separate app: its own name, data folder
(`SHSHD Runtime` in your application data), window, app identifiers and
release downloads. It never opens, changes or shares an exp-runtime
installation's libraries, saves or settings, so both can be installed side by
side. Its update check asks this repository's releases only; see
[what the app sends](#what-the-app-sends).

Supply your own game files: the **SHS Android 1.0.9 APK** (optionally with the
**SHS HD 1.4.38 IPA**), an **SHS IPA**, or a **Cause of Death IPA**, plus any
additional **EXP episodes** for that game. The importer reads those files
locally. Game content is not included in this project or downloaded by it.
IPA import checks the game's bundle identifier and required assets; its version
number is informational. See [SHS IPA support](docs/IPA.md) and
[Cause of Death support](docs/COD.md) for details.

## Download an app

Open this repository's **Releases** page and download the file for your device:

| Device | Download |
| --- | --- |
| Windows | `shshd-runtime-<version>-windows-x64.zip` |
| macOS, Apple Silicon | `shshd-runtime-<version>-macos-arm64.zip` |
| macOS, Intel | `shshd-runtime-<version>-macos-x64.zip` |
| Linux | `shshd-runtime-<version>-linux-x64.tar.gz` |
| Android 7.0 or newer | `shshd-runtime-<version>-android.apk` (from v1.1.0) |
| iPhone and iPad | `shshd-runtime-<version>-ios-arm64-unsigned.ipa` (from v1.1.0) |
| Episode Creator (Windows, macOS, Linux) | `shshd-runtime-creator-<version>-<platform>` (from v1.1.0, where it built) |

On a computer, extract the archive and open **SHSHD Runtime** inside. Keep the
complete app or executable folder together. Python and the runtime
dependencies are bundled.

On Android, open the APK and allow installation from that app when Android
asks; it isn't on the Play Store. Each release installs over the last and keeps
your libraries and saves. See [the Android app](docs/ANDROID_APP.md).

The iPhone/iPad app is unsigned: sign it with your own Apple ID or a signing
tool before installing it. See [the iOS app](docs/IOS_APP.md).

### Updating, and where your data is

- **Computer:** extract the new version and open it; the old folder can go. Your libraries, saves, settings and the log
  (`shshd-runtime.log`) aren't in it. They are in `%LOCALAPPDATA%\SHSHD Runtime` (Windows),
  `~/Library/Application Support/SHSHD Runtime` (macOS) or `~/.local/share/SHSHD Runtime` (Linux).
- **Phone or tablet:** install the new version over the old one. Never delete the app first: that deletes its libraries,
  its saves and its backups. To be safe, use **Back Up Progress** and then **Save a Copy**, which puts the backup outside the app.

### Moving to another device

- **Sync Devices** (Options → Data Management) sends your episodes, add-ons and progress over your own network.
- Or **Back Up Progress** here, import the game on the other device, and **Restore Progress** there (**Choose File** on a
  phone or tablet; the Backups folder on a computer).
- Between computers you can also copy a game's library folder (`SHSHD Runtime/libraries/shs` or `cod`) and choose
  **Open Library** for it on the other one.

To make episodes, download **SHSHD Runtime Creator** for your computer from the
same release (its first launch is the same as the player's), or install it from
the release's Python wheels (see [Python components](#python-components)) and
run `shshd-creator`. It finds the player's library by itself, and can also run as
an MCP server (`--mcp --workspace FOLDER`). See [the creator guide](docs/CREATOR.md).

For development builds, open **Actions → Builds** (or **Actions → Android
APK** for Android), choose a successful run, and download its platform
artifact. Extract the artifact ZIP, then the app archive inside it.

Builds include a SHA-256 checksum. macOS builds use ad-hoc signing and are not
notarized; Windows builds are unsigned, so the first launch needs one extra
step. On macOS, try to open the app once, then choose **Open Anyway** in **System
Settings → Privacy & Security** (macOS 14 and earlier: right-click the app and
choose **Open**), or run `xattr -dr com.apple.quarantine "SHSHD Runtime.app"`. On Windows, choose **More
info → Run anyway**. See [distribution](docs/DISTRIBUTION.md#first-launch)
for CI triggers and packaging. Each app comes with `THIRD_PARTY_NOTICES.txt`,
the open-source components it bundles and their licences.

The Android app runs the desktop engine and renderer as they are. The
iPhone/iPad app shares the Python engine and menus, drawing through native iOS
graphics, audio and Files access.

## Build your own app

Install Git and uv, clone this project, then run from the project's directory:

```sh
uv sync --locked --extra build
uv run --locked --extra build python tools/build_desktop.py
```

No game files are needed during the build. Python 3.10 or newer is required;
uv prepares the local environment and installs the locked dependencies.

| Platform | App to open |
| --- | --- |
| macOS | `dist/desktop/SHSHD Runtime.app` |
| Windows | `dist/desktop/SHSHD Runtime/SHSHD Runtime.exe` |
| Linux | `dist/desktop/SHSHD Runtime/SHSHD Runtime` |

Build on the operating system where you will play. Keep the whole app or
executable directory together: it includes Python and its dependencies.
CI builds and checks all four targets; a successful run checks each platform's
startup, but full gameplay still needs testing on each system.

You can also run directly from source:

```sh
uv run --locked --extra desktop shshd-runtime
```

## Add your game files

### Both games at once: Bulk Import

On first launch the app opens **Bulk Import**. Choose (or drag in) one ZIP or
RAR laid out like this, or put the same files in the `import` folder beside
the desktop app's executable before starting it:

```text
<SHS 1.0.9>.apk        SHS's base game
<SHS HD>.ipa           optional: SHS HD's art and screens (and CoD's HD look)
<CoD 1.4.7>.ipa        Cause of Death's base game
<font>.ttf             optional, e.g. arialroundedmtbold.ttf, copied into each library
shs_episodes/          standard SHS EXPs (and shs_options.sav and, optionally, shs_mtxprods)
shshd_episodes/        SHS HD EXPs (and their shs_options.sav)
cod_episodes/          CoD EXPs, cod_options.sav and, optionally, 1.4.7's mtxprods
```

The IPAs are told apart by their contents, not their names, and either game
may be left out. A wrapping folder inside the archive is fine. A game that
already has a library is left as it is.

### One game at a time

From Bulk Import, **Back** leads to the game chooser. Select **Surviving High
School** or **Cause of Death**, then choose that game's APK/IPA or open its
existing library. Add EXP files, ZIP/RAR collections or a folder later
through Options (**Data Management → Add Content** in the HD menus, which also takes add-ons and fonts), or drag
them onto the menu. SHS's bundled stories, including Football Star, and CoD's
Volume One are imported automatically.

- **SHS HD.** The SHS HD IPA *supplements* the Android 1.0.9 APK: it is
  accepted only together with that APK, when the SHS library is created. The HD
  IPA alone is refused, and an existing APK library cannot gain it later yet.
  With it, SHS uses the iPad app's own launch flow, menus, episode grid and
  lists, dialogue, choices, mini-games, side panels, Decision Tree and
  Faceplace. See [RUNTIME.md](docs/RUNTIME.md).
- **Cause of Death** plays in the same presentation with its own styling,
  categories and airdates. Its HD look needs the SHS HD IPA as an art source
  (Bulk Import links it, or `shshd-tool add-hd-art`). Its store listing
  (`mtxprods`, from a 1.4.7 device backup) adds an info button to each episode
  with its store description and price; see [COD_STORE.md](docs/COD_STORE.md).
  SHS's own was never preserved. Its episodes, the add-on games' and, without
  the listing, Cause of Death's have descriptions written for this player, and a
  file of others can replace SHS's; see [SHS_STORE.md](docs/SHS_STORE.md).
- **More Games** (the main menu's fourth button; Switch Game in the menus
  without SHS HD) goes back to the game chooser, which lists SHS, Cause of
  Death and the add-on games (SHS '07, '08 and '11, New Rules, the Xbox 360
  prototype, Surviving Hollywood and both Claire Hart games), with All Games.
  Its **All Episodes** lists every game's episodes together, in Reading Order
  (SHS and CoD read together), Release Date, By Game or A-Z; a tap opens the
  episode in its game. **Mini-Games** plays one mini-game endlessly, each round
  asking for a higher score (eleven of them; most need their game's add-on). Its
  **Episode Rounds** are the mini-games inside your episodes, all open from the
  start.
  Each game has its own library, settings and saves. Shared asset IDs never
  pull artwork from the other game. The chooser's Add Content sorts files into
  the right game and asks only when it can't tell.

Select an episode in Play/Resume. Imported episodes and progress persist when
you close the app. In the episode lists, the magnifier searches the titles. In Episodes On
Demand, the button at the right sorts the list
(Categories, A-Z, Recently Played, Reading Order, Trophies, Unread or Favorites,
each game its own), the star beside an episode makes it a favorite, and a started episode shows how much of it you've read.

### Options

With the SHS HD IPA (and for Cause of Death), Options lists short pages, each
shown where it has rows: **General** (Preferred Language, Start In, Check for
Updates), **Display** (Aspect Ratio, Dark Mode, Text Size, Menu Text Size, Side Panels, Backdrop,
Limited Animations, Text Animation), **Reading** (Autoplay Dialogue, Autoplay Speed, Skip Promos,
Allow Skip Ahead, Allow Undo, Up Next (main menu only), Story Corrections, Restore SD Scenes), **Sound**, **Controller** (with a controller),
**Play Aids** (Disable Choice Timer, Choice & Answer Hints, Ask to Skip Mini-Games, Use
'11's Memory for Word Grid, Use Translated Mini-Games), **Marks** (Show Read
Lines, Show Picked Choices, Show Unseen Counts, Show Trophies, Bonus Scenes, and
My Stats on the main menu),
**Look** (DSi Backgrounds, SD Portraits, SD Background Tints, HD Portraits in
CoD, Story UI, Title Screen Music), **Add-Ons**
(in an add-on game opened from the game chooser) and, on the main menu, **Data
Management**. (Until 2026-12-09 General and Extras held these on two long pages.)
Without it, SHS uses the original Android menus: **Options → Cheats** has
Answer hints, Skip mini-games and Skip promos only (its button opens a page of
the eight kinds).

- **Choice hints** optionally marks recognized near-term score/relationship
  gains or correct quiz answers green, losses/wrong answers or no-gain
  alternatives red, and mixed effects amber (also any other notice, which says
  only that something changed). Creator stories' authored Right/Wrong answers
  and puzzles that ask again on a wrong answer are marked too, and so are the
  answers marked by hand for the original SHS and Cause of Death stories and in
  the translated games' add-ons, including ones whose effect only shows later.
  Other unknown or later consequences stay unmarked. It is off by default.
- **Ask to skip mini-games** shows a choice before each football game, word
  grid and word quiz: Win, Lose or Play. Win and Lose finish the game at once
  with that result: football ends at least a touchdown up or down, a quiz with
  the most or the least a quiz can score. It is off by default.
- **Autoplay Dialogue** (Options → Reading) advances dialogue by itself 0.75 s
  after its text is out (title cards after 1.5 s); **Autoplay Speed** under it
  makes that 1.5 s (Slow) or 0.3 s (Fast), title cards twice that. Choices, name
  entry and mini-games still wait for you. Off by default.
- **Text Animation** (Options → Display) is how dialogue text comes out:
  Letter by Letter (Android's, the default), Line Wipe (the iOS games' own:
  each line wiped in from the left, a tap hurrying it) or Instant. With
  Autoplay, a page still waits as long as its letters would have taken.
- **Disable Choice Timer** (Options → Play Aids) stops timed choices' clocks and
  adds a last row, Let the Timer Run Out, for scenes that need no answer. Off by
  default.
- **Skip Promos** (Options → Reading) opens a page of the kinds of promo to
  skip, each checked on its own: **Store Plugs**, **Social Media**, **Other
  Games**, **Announcements**, **Next Time & Sneak Peeks**, **Sign-offs**,
  **Surveys & Link Questions** and **Faceplace Ads**. Their lines pass unseen
  wherever they come in an episode, in SHS, Cause of Death and the translated
  games alike; each line was reviewed in its script. Surveys & Link Questions
  is the one kind that answers choices: the survey offer gets Skip Survey, a
  question plugging another game or the novel its "No", and the episodes that
  open with a High School Story ad (Game of Cones, Part 1 and The Conned
  Artist) start at their title card. Faceplace Ads keeps the
  game ads off Football Star's wall. Congratulations, bonus-scene markers,
  cliffhangers, recaps and other choices always stay. All off by default; it
  replaced Skip Ad Intros and Skip Upsell Intros, whose settings carry over.
- **Story Corrections** (Options → Reading, on by default) shows the original
  SHS and Cause of Death stories, and the translated games, with their typos
  and other slips fixed; off shows every line as it shipped, and saves load
  either way. **Restore SD Scenes** (SHS, offered with the SD Portraits
  add-on's revision 4 or later) brings back a few scenes the HD release
  redrew or cut. See [RUNTIME.md](docs/RUNTIME.md#story-corrections-this-fork).
- **Links to the other games:** a story's or Faceplace's link to a game the
  runtime plays (SHS, Cause of Death, High School Story, Claire Hart Classic
  for Pogo Games, the novel's episode) asks "Open <game>?" and opens it here,
  the current episode saved first; What Happened To Colt's two halves open
  each other, and that hand-off shows even with Skip Promos on (Part 2
  opened from Part 1's question starts straight into its story). Games not set up here, and games the runtime doesn't play, keep
  their store page.
- **Trophies:** an episode earns one when it shows its own best-result
  verdict ("You got the perfect score!") or, in a story without one, when it
  reaches its best ending, its top score or (with one ending) its finish; a
  bundle earns one when every chapter has.
  **Show Trophies** (Options → Marks) shows the earned ones beside the play
  button, on the tiles and on a bundle's chapter menu (Show Earned, the
  default), every one that can be earned with the rest greyed (Show All), or
  none (Off; they're still kept). **Data Management → Mark Trophies** ticks
  them by hand (a ticked episode is marked finished too); Delete All Saves
  clears them.
- **Bonus Scenes** (Options → Marks, each game its own): when the score
  misses an episode's bonus scene, Off plays on as the game does, Ask asks
  "Show the bonus scene anyway?" and Always Show shows it. A bonus opened this
  way earns no trophy, and its "you were perfect" lines are skipped.
- **Preferred Language** (Options › General) selects English, French, Italian,
  German or Spanish: episode names where the EXP includes them and, in the HD
  presentation, the stories of add-ons that carry translations (the DSi's, SHS
  '11's Italian, the Creator's). Other story text remains in the language
  supplied by each episode.
- **Backdrop** (each game its own) fills the space around the game: Off, SHS
  HD's collage, or in Cause of Death's games an add-on's own (Claire Hart's).
- **Data Management** inside a game acts on that game alone: its episodes,
  saves, names, backups, sync, Library Info and Storage. Reset Settings there
  asks whether to reset the game's own settings, the shared ones, or both. An
  add-on game (New Rules, Claire Hart...) can be deleted on its own with
  **Delete <Game>**. Whole-library actions (Delete Library, whole backups and
  syncs, the complete settings reset) are on the game chooser's Options. In
  SHS and Cause of Death, the Episodes page's **Split Packs** turns a pack of
  several stories into one episode per story, its saved game moved along.
- **Back Up Progress** keeps the saved games, Decision Trees, names, finished
  marks, trophies, read lines and favorites, not the options. The app also makes
  a backup by itself before a sync or a restore, and keeps each game's newest 10
  of those; yours are never removed.
- **Edit Names** (Data Management → Progress, in a game that keeps names) lists
  the names you typed that the game's other episodes use, and changes one
  without replaying the episode that asks for it.
- **Check for Updates** asks this repository's latest release at launch. When a
  newer one exists, **Yes** opens its page in your browser (and on a computer
  closes the game); on an iPhone or iPad it only tells you, since the new IPA is
  installed from a computer. Nothing is downloaded or installed by the app.

For an SHS IPA library, the original Android menus can add your Android 1.0.9
APK through **Options → Content Library → Add APK Music** to restore music the
iOS app downloaded separately. See [IPA import](docs/IPA.md#optional-apk-music).

### Archives, folders and catalogs

ZIP and RAR collections can be imported directly, including EXPs in subfolders
and the selected game's catalog. Imported episodes remain in the app's library;
the archive is not needed afterward. RAR imports use the OS decoder on Apple
platforms and a bundled decoder in Windows/Linux downloads. Source users need
libarchive; see [archive import](docs/RUNTIME.md#episode-archives).

If your episode folder includes the original `shs_options.sav` (SHS) or
`cod_options.sav` (CoD), its catalog supplies the original season, volume and
story groups. You can also add that file separately through **Add Content**
or drag-and-drop. Reimporting the folder updates these names without adding
duplicate copies of identical EXPs or resetting progress. Episodes absent from
the supplied catalog keep numeric pack names.

Existing libraries from `exp-decoder-python` still work: choose **Open
Library** (or **Data Management → Open Another Library**) and select the
existing library directory. It can stay outside this project. See
[runtime setup](docs/RUNTIME.md) for paths, controls, formats and command-line
import.

### What the app sends

Nothing about you or your play is collected. The app uses the network for three things:

- **The update check** asks GitHub for this repository's newest release. Options → General → **Check for Updates** turns it off.
- **Sync** talks to your own devices on your own network, only while a Sync page is open.
- **Report a Problem** (the pause menu, and Help & About) sends a report only when you press **Send**: your words, the
  name you may give, the app's version and changed options, the device's model and system, where you were in the story,
  the end of the app's log, a picture of the screen (which you can leave out) and the story's save. The names you typed
  in stories are taken out of all but the picture. If the story is one the project doesn't have, it asks before adding
  the episode file. After a crash or a freeze the app offers a report at its next start. Reports go to a private list
  for this fork's owner. One that can't be sent waits on the device, and goes at a later start within 30 days.

If a story stops, the page that says so offers a report too, and Help & About has the log.

## Commands

The app is `shshd-runtime`; the file tools are `shshd-tool`. Upstream's names
`exp-runtime` / `exp-tool` and the older `shs` / `shs-tool` remain as aliases.
The Python package namespace is `exp_runtime`, shared with upstream so merges
line up. Do not install upstream's `exp-runtime` into the same Python
environment, since both fill that namespace.

For example, import CoD into a separate library and open it directly:

```sh
uv run --locked shshd-tool import --game cod --ipa /path/to/CoD.ipa --episodes /path/to/CoD-Episodes --library /path/to/cod-library
uv run --locked --extra desktop shshd-runtime --game cod --library /path/to/cod-library
```

## Current state

SHS plays with the HD app's presentation when its HD IPA is supplied, and with
the Android 1.0.9 presentation otherwise: dialogue animation, portrait masks,
choices, character selection, relationship indicators, episode/week intros,
loading screens, the football, word grid and word quiz mini-games, Faceplace,
the Decision Tree (with warping), autosave and resume. Tap once to reveal
dialogue, then again to advance it.

Every episode in Cause of Death's 74-episode 1.4.7 library has been played
headlessly without errors, reaching every scene except some late chapters
inside the Volume sets, and its screens were checked against photos of the
original app. Complete 1:1 visual and timing equivalence is still being
verified. Unsupported services stop explicitly with their scene, service and
program counter. Current limits are recorded in [RUNTIME.md](docs/RUNTIME.md),
[ENGINE_ABI.md](docs/ENGINE_ABI.md) and [COD.md](docs/COD.md).

Game-specific import, UI/audio bindings and services live in
`packages/shs/src/exp_runtime/shs/` and `packages/cod/src/exp_runtime/cod/`.
The EXP parser, KiWi VM, session/save system, common panels and launcher
remain shared.

## Python components

The project builds seven wheels (`shshd-runtime` and `shshd-runtime-formats`,
`-engine`, `-player`, `-shs`, `-cod`, `-creator`), attached to each GitHub release. This
fork does not publish to PyPI. Install from a release's downloaded wheels:

```sh
# EXP readers, bytecode decoders and the inspect/extract CLI
python -m pip install --find-links ./wheels "shshd-runtime[tools]==1.2.2"

# Headless engine with one or both games, for a custom player UI
python -m pip install --find-links ./wheels "shshd-runtime[engine,shs]==1.2.2"
python -m pip install --find-links ./wheels "shshd-runtime[engine,shs,cod]==1.2.2"

# Full desktop player with both games
python -m pip install --find-links ./wheels "shshd-runtime[player]==1.2.2"

# Visual episode creator (exp-runtime v0.6.0's), with both games and player previews
python -m pip install --find-links ./wheels "shshd-runtime[creator]==1.2.2"

# Creator MCP server without Qt (combine with [creator] for live editing)
python -m pip install --find-links ./wheels "shshd-runtime[creator-mcp]==1.2.2"
```

The bare `shshd-runtime` install supplies file tools; `[desktop]` is an alias
for `[player]`. See [SDK.md](docs/SDK.md) for the components and custom UIs.

## Specifications and development

The **desktop episode creator** supports visual dialogue, choices,
branching, minigames, characters, audio, translations, debugging and native
`.exp` export with optional imported assets for SHSHD Runtime
and the original games. Native loader/VM checks pass; full original-app
playback remains unverified. It is available as a standalone
desktop download (from v1.1.0) or through pip. Launch a pip install with `shshd-creator`,
or run it from this checkout:

```sh
uv run --locked --extra creator shshd-creator
```

The creator automatically finds your player's imported library for the selected
game. See [the creator guide](docs/CREATOR.md) for saving editable projects,
using library assets and previewing through the shared player. The creator is
optional; ordinary player and iOS downloads keep their existing dependencies.
An optional [MCP server](docs/MCP.md) exposes the same authoring tools without Qt:

```sh
uv run --locked --extra creator-mcp shshd-creator-mcp --workspace /path/to/stories
```

Open a saved project from that workspace in the creator to edit alongside a
model. MCP sees unsaved desktop work, and model edits appear live with shared
undo/redo. Save in the creator to write the shared project.

To contribute code, tests, documentation or compatibility reports, start with
[MAINTAINERS.md](MAINTAINERS.md).

- [EXP format](docs/SCHEMA.md): container, index, compression, metadata and payloads.
- [KiWi VM](docs/VM_SPEC.md): bytecode, all core opcodes, memory, calls and yields.
- [Engine services](docs/ENGINE_ABI.md): native service contracts and coverage.
- [UI assets](docs/UI_ASSETS.md) and [UI fidelity](docs/UI_FIDELITY.md).
- [IPA import and system fonts](docs/IPA.md).
- [Main menu](docs/MAIN_MENU.md) and [episode catalog](docs/EPISODE_CATALOG.md).
- [Cause of Death](docs/COD.md), its [release dates](docs/COD_RELEASE_DATES.md)
  and [store listing](docs/COD_STORE.md).
- [Addons](docs/ADDONS.md), and the translated games:
  [New Rules](docs/NEW_RULES.md), the [cancelled Xbox 360 game](docs/X360.md),
  [SHS '11](docs/SHS11.md), the [BREW games, SHS '07 and '08](docs/BREW.md),
  [Surviving Hollywood](docs/HOLLYWOOD.md) and, for Cause of Death,
  [Claire Hart Classic](docs/CLAIRE_HART.md).
- [Episode introductions and week cards](docs/TITLE_SCREENS.md).
- [Mini games](docs/MINIGAMES.md) and [story services](docs/STORY_SERVICES.md).
- [Development and tests](docs/DEVELOPMENT.md), [distribution](docs/DISTRIBUTION.md)
  and [project provenance](docs/PROVENANCE.md).
- [Python components and custom UIs](docs/SDK.md).
- [Release notes](RELEASE.md) and [changelog](CHANGELOG.md).

Run the full test suite from the repository root with the command below.
See [Running unit tests](MAINTAINERS.md#running-unit-tests) for dependency
setup, running individual tests and interpreting optional skips.
For checks against your APK and episodes, follow
[Testing with your own game files](MAINTAINERS.md#testing-with-your-own-game-files)
to place the inputs and create the local test library.

```sh
uv run --locked --extra desktop python -m unittest discover -s tests
uv run --locked shshd-tool --help
```
