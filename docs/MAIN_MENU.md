# Main menu and desktop application contract

Reference: SHS Android 1.0.9, `libshs09.so`, SHA-256
`b17aa4c71bc46666d414cafae6fac92bbcd755f3dcccd73975cf05f4a119665b`.
Addresses below refer to that loaded binary. The Android interface is the
working reference for the shared interface described by the user.

SHSHD Runtime opens the game last played (General → Start In), or, when there is none, an asset-free game chooser (on
a first launch, Bulk Import). SHS and CoD each open
their own validated library and game menu; the SHS evidence below does not
establish complete CoD presentation parity. [COD.md](COD.md) records its bindings.

## 1. Native application states and commands

The main menu is outside the KiWi VM. `FUN_00090818` switches application
states; `FUN_000de258` handles its buttons. These commands are **not** script
yield IDs and must never be fed into the engine-service dispatcher.

| Native state | Meaning | Native constructor/setup |
| --- | --- | --- |
| 101 / `0x65` | Main menu, input enabled | `000861c0`, `000deac4` |
| 110 / `0x6e` | Play/Resume selection | `0007ad74` |
| 111 / `0x6f` | Options | `00076c7c` |
| 112 / `0x70` | Help/About | `0006ee04` |
| 105 / `0x69` | Episodes on demand/network listing | `00090818` |
| 107 / `0x6b` | Weekly episode/network listing | `00090818` |

| Button tag | Native action | String-bank ID | Desktop action |
| --- | --- | --- | --- |
| 10002 | Play/Resume | 125; 126 if a save exists | All installed episodes, with saved-progress indicators |
| 10004 | NowAiring | 127 | Locally imported episode list |
| 10003 | OnDemand | 91 | All local episodes |
| 10005 | MoreGames | 252 or 253, depending on ad state | Switch Game; checkpoint progress and open the game chooser (owner, 2026-11-28) |
| 1006 | Options | Gear artwork | General, Display, Reading, Sound, Controller, Play Aids, Marks, Look, Add-Ons and Data Management (HD; General and Extras until ROADMAP 3.70), or the Android menus' Music/Sound, update checks, episode title language and library controls |
| 10007 | Help/About | Info artwork | Player controls, runtime version and GitHub project link; in an add-on game, its add-on's own Help pages (ROADMAP 3.72) |
| 10008 | DisableAds | 300 | Omitted; no advertising or purchase system |

`0008cfe4` checks native save availability; `0008ce68` distinguishes the New
Girl save from the current expansion save. Native save formats are not read by
the compatible runtime. The native analytics names and visible English labels
differ: string 127 is "Weekly Free Episode", and 91 is "More Episodes".
Native labels are loaded from the player's APK, not embedded as copied game
data. The fourth button is the authored **Switch Game** action (labelled **More
Games** in the HD menus, leading to the game chooser); it retains the original
533 glyph font, artwork, placement and entrance/pressed states.
Help/About displays the installed SHSHD Runtime version, independently of the
imported game's version. Its GitHub button opens the configured public project
URL in the system browser only when selected, on desktop and iOS.

Native button handling rejects input during a transition and unless the
application is in the main-menu state. Selection feedback uses sound 8010.
CoD uses its own verified sound 8005; see [COD.md](COD.md). The shared menu
reads the click from the selected game's base bank and respects Sound separately
from Music. It never substitutes the other game's identically numbered asset.
Native network listings refer to server-provided episode/ad configuration.
The desktop lists the user's own EXP files instead; it neither contacts those
servers nor pretends that a local episode is the latest weekly release.

### Runtime update check

This fork asks its own repository's releases (`app_info.UPDATE_REPOSITORY`,
`1timewire1/shshd-runtime`), never upstream's, which are a different program.
A release tag must be a plain version newer than the running one, such as
`v1.0.1` or `1.0.1` (the running version is the packages' own, 1.0.0 at the
first release).

On each application launch, the shared application checks the project's
[latest public release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release)
on GitHub. This is a runtime feature, separate from the original games'
episode servers. It fetches release metadata without authentication or any
game files, saves or player identifiers in the request. Numeric version
comparison ignores older, equal, draft, prerelease and malformed releases.
Unknown development versions skip the check. Network failures and rate limits
do not show an error or delay startup/shutdown.

**In the HD menus** (both games) the switch is **Options → General → Check for
Updates**, on the main menu only. The offer is an HD card, "Update Available",
with No and Yes, drawn with the game's own footer buttons, over the launch's
loading screen, before "Play with sound?" (owner, 2026-10-15). The launch waits
up to `UPDATE_WAIT` (2.5 s) past the loading screen for the check, which
usually answers during it. An answer arriving later, or a launch that skipped
the loading screen (a game switch), waits for the main menu with no window,
Options card or fade over it. Escape, Enter and Space mean No; only a click on
Yes acts.

**The offer's text and Yes** (owner, 2026-10-15; `updates.update_message`):
- **Desktop:** "SHSHD Runtime x.y.z is available. Would you like to update?
  (Yes will close the game and open your browser)". Yes opens the
  release page in the system browser, then closes the game the way its window's
  close button does (`Application.quit_requested`; `close()` checkpoints as
  usual). Nothing is downloaded, installed or restarted.
- **iOS** (`platforms/ios.Host` passes `can_quit=False`): an app cannot update
  or quit itself there, and a new build is signed and installed from a
  computer. So the offer only informs ("... To update, download the new IPA
  from the release page on a computer, then sign and install it.") with one
  **OK**, which carries on.
- **Android** (`platforms/android.Host` passes `update_page=True`): No and Yes. Yes
  opens the release page, where the new APK is, in the phone's browser, and the
  app stays open.

**Options → Check for Updates** defaults to On. It is accessible from the game
chooser even before importing assets and persists in the app's `settings.json`,
outside either game's library. Turning it off prevents checks on later launches
and ignores an already pending response. Re-enabling it starts a check if none
has run during this launch; switching games or returning from the background
does not repeat it. Automated verification and smoke tests disable live checks.

A newer release shows **Update available. Download here.** at the chooser,
import setup or main menu. A result arriving during play, an import, a transition
or another alert waits until a menu is ready. **No** dismisses the offer for this
launch; **Yes** opens that release's page on the configured project in the system
browser. Nothing is downloaded or installed by the runtime. Keyboard Escape and
the initial Enter selection mean No; the arrows (a controller's D-pad) highlight
either button, and Enter then presses it. Pointer presses cannot pass through the
modal or carry over from a covered button.

With game assets loaded, the prompt uses the original two-button menu skin:
header 33, footer 39 and orange normal/held button layouts 72/73. SHS iOS
`SHSWidgetMenu::generateNewMenu` (`000a2f80`) and `finalizeMenu` (`000a4b84`)
confirm those widgets; the footer's flattened nodes 3/4 place the left/right
buttons (nodes 1/2 draw its background and separator). Yes/No labels come
from each game's string bank (SHS 25/26, CoD 24/25). This new message's title,
height and placement are a runtime adaptation, not a reconstructed original
update service. Before loading game assets, the launcher's authored fallback
provides the same Yes/No actions.

Desktop HTTPS runs in a daemon worker with verified system certificate trust;
iOS uses an ephemeral `URLSession` and sends the result to shared Python. On
Android the worker reads the system's own root certificates (`updates.android_roots`),
which Python's OpenSSL doesn't look for: without them every check failed, up to
v1.2.2, so those versions never offer a newer one. The
version check, preference, message, rendering and input rules remain shared.
Requests use an eight-second timeout and responses over 1 MiB are ignored.
The browser destination is constructed from the project and validated release
tag, rather than an arbitrary URL or message in downloaded metadata.

## 2. Artwork and layout

All menu resources are read directly from the **APK bank**, before any episode
is opened. This avoids requiring an arbitrary episode to render application UI.

| Resource | Use |
| --- | --- |
| 6 | 320 × 480 wooden background |
| 7 | 303 × 104 title logo |
| 8 | 336 × 69 dark ribbon |
| 9 | 477 × 398 character photograph |
| 13 | Byte-string bank |
| 14 | Layout bank |
| 16 (`16.mp3`) | Episode rows, navigation icons, blue/orange buttons |
| 126 | Common UI art |
| 204 | Blue window border |
| 272 | Gold menu-button pack, background wedge, gear and info icons |
| 532 / 533 | Embedded menu glyph fonts; 532 used for main labels |

`000dfde8` loads 272 and binds it to layout image slot 5. Layout 74 describes
the 275 × 135 menu group. Layout 79 supplies its 109px-high backdrop;
75/77 are normal/pressed three-piece gold buttons. `000e0988` independently
constructs the four live buttons from 75/77. The default width is **184px**;
it is not the 205px placeholder width found by flattening layout 74.

`000df488` sets the staggered horizontal destinations. `00147df8` centers
four 28px-high buttons vertically with 5px gaps. With the ad-free fourth
button width 155, the reconstructed top-left rectangles, rounded to pixels,
are `(14,344,184,28)`, `(40,378,184,28)`, `(26,410,184,28)` and
`(13,444,155,28)`. `menu.main_button_rects()` derives them from the APK's
layout dimensions and these native placement operations. Half-pixel origins
are rounded at rasterization. The gear and info controls occupy the lower
right corner. The desktop uses the ad-free arrangement.

Entry uses the native relative moves of 478, 458, 438 and 418 pixels for the
supplied 184-pixel button bank, over 250, 500, 750 and 1000 ms with rate-10
ease-in/out. Exit derives a different relative distance from each child's
retained parent-space X; it is not the reverse of the entrance or a move just
to the screen edge. Intermediate positions keep half pixels until drawing.

`000df868` centers the background/photo at logical `(160,240)`;
`000dfa48` centers the title/ribbon at GL `(160,384)`, or top-origin y=96.
The title ribbon rotates -5 degrees in the native clockwise convention.
Logical rendering is 320 × 480, scaled uniformly into a resizable desktop
window with letterboxing; pointer coordinates use the inverse transform.

Native list assets recovered through `0006ca44`/`0006cf00` and layouts
62/63 supply 296 × 42 alternating episode rows, with status icons 96 (pause),
97 (replay), and 101 (play) from pack 16. Layouts 70/71 provide the blue
normal/pressed footer buttons. The desktop uses those resources with local
metadata, scrolling, and a searchable list. The native category strings retained
in the user's `shs_options.sav` or CoD's `cod_options.sav` organize the list
into collapsible sections; saved games also appear as shortcuts at the top
of Play/Resume. Headers use
original frame 76 and font registry 2. Search includes category names and
temporarily expands results. By Number / By Title sorts within sections and
remembers the choice. Default ordering uses `(pack_id, episode_id, title)`,
with bundled versions first for matching IDs and titles. Unknown categories
use numeric pack headers. Matching titles distinguish bundled and imported
versions rather than merging different EXP hashes. The complete catalog schema,
native evidence, import behavior and desktop adaptations are documented in
[EPISODE_CATALOG.md](EPISODE_CATALOG.md).

### Episode title languages

Options exposes the five EXP metadata slots in their observed order: English,
French, Italian, German and Spanish (`en`, `fr`, `it`, `de`, `es`). The language
names are read from original menu strings 118–122. The preference changes list
rows, episode detail titles, desktop captions and By Title ordering. Search
and exact episode selectors accept all five supplied titles; ambiguous matches
still require an ID. Empty/whitespace translations fall back to the English
title, then the filename if English is empty too. Repeated English titles are
displayed as supplied. Catalog grouping and content identity retain their
original keys.

This is a desktop metadata preference, not a recovered dialogue-language
switch. Inspection of the supplied Android 1.0.9 APK and iOS 1.4.2 IPA found
one 303-entry UI string bank in each (13 and 12, respectively), and no alternate
translated scene scripts. iOS `SHSEngine::getLanguageIndex` (`0003dd48`)
returns 0; `getLanguageCode` (`0003dd50`) returns English. `loadLanguageCSL`
(`0003a074`) loads resource 12, and `CSLocalizer::loadCSL` (`00013350`) reads
a single offset/string table. The language labels and some multilingual art
do not establish that a complete translation is present. Service 70 and script
resource IDs retain their verified contracts.

The extracted APK's 2,840-byte `resources.arsc` has no locale-specific resource
configurations; its string values are English launcher/connection labels.
The IPA root `Localizable.strings` is a binary plist with seven
`default_ticket_string_*` entries: EA Mobile promotional text in English,
French, Italian, German, Spanish, Korean and Chinese. It supplies no story or
game-menu translations. These observations apply to the inspected files, not
every historical regional build.

Android's supplied bitmap fonts have no accented glyphs. Menu labels which
need them use the installed Arial Rounded MT Bold face, then pygame's default
font when absent. Other menu labels retain their original bitmap metrics;
IPA's existing original-font lookup remains first. This fallback is confined
to desktop menu text. Story font/layout validation is independent of the
title-language setting. Choosing a title language preserves live sessions and existing
manual/automatic checkpoints.

## 3. Additional resource schemas

### String bank (resource 13)

All integer fields are big endian. The supported asset has this structure:

```text
version        : s32 = 1
flags          : u8  = 0
bank           : s16 = 0
string_count   : s16 = 303
offsets        : s16[string_count]  # Absolute byte offsets from file start
strings        : NUL-terminated byte strings
```

`00058de4` reads the three header fields, count, and offsets. It subtracts 9
when copying offsets into its own headerless in-memory buffer. `00058d4c`
indexes those offsets by `2 * string_id`. These strings use byte characters,
unlike EXP metadata's UTF-8 titles. Dynamic `~number~` substitutions are handled
by `00058bc4` through the application's string callback; the main-menu labels
used here are static. The parser validates all offsets and terminators. It does
not implement substitutions for unrelated strings in this bank.

### Embedded menu glyph font (532 / 533)

```text
space_width    : s8  = 5
style          : u8  = 0
tracking       : s8  = -2
glyph_count    : s16 = 88
height         : s8  = 24
character      : u8[glyph_count]
pixel_marker   : s16 = -1
image_count    : s16 = glyph_count
for each glyph:
    width      : u8
    height     : u8
    pixels     : (A,R,G,B)[width * height]
```

The character lookup and every pixel come from the asset. Lowercase labels
fall back to their uppercase glyphs; spacing uses the stored tracking. This
is a different representation from the external-atlas fonts 529/531/541 and
the named `.fnt` descriptors. `000e0988` explicitly selects 532 for the first
three labels and 533 for the fourth; the renderer follows that selection.

## 4. Lifecycle and persistence

```text
No library -> Setup -> Choose/drop APK or IPA -> Validate/copy -> Main menu
Main menu -> Play or episode list -> Episode -> Play/Resume -> Session
Session -> Pause -> Main menu -> Automatic checkpoint -> Main menu
Session -> Service 7/63 -> Terminal checkpoint -> Main menu (no Resume)
Main menu -> Options -> Add EXP files/folder -> Validate/copy -> Episode list
IPA library -> Options -> Content Library -> Add APK Music -> Validate/copy -> Library
```

The file picker is implemented inside the application, so a packaged app does
not need a terminal, Python installation, Tk, or an external file-dialog
utility. Files and whole episode folders can also be dropped onto the menu.
A multi-file SDL drop is collected into one import transaction. Parsing and
copying run on a worker; the render/event loop continues at 60 Hz.

An initial drop containing one IPA and one APK uses the IPA as the base game
and the APK only for its verified missing music. An existing IPA library also
accepts a single dropped APK or, in the classic menu, the **Add APK Music** file picker, which
filters for `.apk` files (the HD menus have no row for it: drop the APK). The library panel shows the missing track count and offers
the action only while tracks are absent. Music import preserves the live story,
checkpoints and loaded audio; Resume retries a cue whose earlier load failed.
See [IPA.md](IPA.md#optional-apk-music) for asset precedence and manifest version 3.

Initial imports stage a new library and publish by directory rename.
`ContentLibrary.add_episodes()` stages and validates the entire batch before
atomically replacing `library.json`. SHA-256 deduplication preserves existing
content identities, the original inputs, and saved progress in both games.
An identical EXP imported under another filename adds a lookup alias, allowing
catalogs to name that existing entry; it does not add another episode. Only
the selected game's catalog is discovered and shown in the file picker.
A failed validation changes neither the manifest nor the content files.
A crash during the final file moves
can leave unreferenced content files, but cannot publish a half-written manifest.
Use one writer per library; a manifest change detected since opening aborts the
import. This is not a multi-process database locking protocol.

The application holds one live session. Menus and unfocused windows do not
tick its dialogue, choice or mini-game clocks. Returning through Main Menu
checkpoints it; resuming that episode reuses the live session exactly. Starting
a different episode constructs fresh renderers and image caches, preventing
episode-specific IDs from reusing the old episode's images. Unsupported VM
services remain suspended and visible to the player.

Services 7/63 end the episode, cancel its queued scripts and retire ordinary
Resume progress. The application stores a terminal automatic checkpoint,
stops audio and releases that live session. A validated terminal checkpoint
masks older saves for Resume; the manual F5 slot remains available to explicit
Load. Starting the episode again creates a fresh session. Other episodes'
progress is unchanged. A failed checkpoint retains the terminal live session
and reports the write error. See the [exit contract](STORY_SERVICES.md#episode-exit-services-7-and-63).

| File, relative to the library | Schema / behavior |
| --- | --- |
| `player.json` | `{version:1, selected:SHA256, music:bool, sound:bool, order:"episode"\|"title", preferred_language:"en"\|"fr"\|"it"\|"de"\|"es"}`; old files default to episode order and English, or (from before Preferred Language, 2026-11-18) take the first of `title_language`, `dsi_language`, `shs11_language` and `story_language` that isn't English (`languages.preferred_from`). `names` (object of `$KEY` to string, at most 4096) is the name table every episode shares ([RUNTIME.md](RUNTIME.md#names-shared-across-episodes)); since ROADMAP 3.69 each add-on game keeps its own table ([RUNTIME.md](RUNTIME.md#one-table-per-game-this-fork)). `finished` (sorted list of episode ids, this fork's, 2026-11-19): the episodes played to their end once, whose play / pause icon in Now Airing and Episodes On Demand is green (a newer copy takes the mark of the copies it replaced, its `carries`); filled in from saves left at a story's end, carried by Back Up / Restore Progress and Sync Devices (added to the receiver's), cleared by Delete All Saves |
| `saves/<episode-sha>.shs-save.json` | Existing manual F5/F9 slot, [runtime save schema](RUNTIME.md#runtime-save-schema) |
| `library_id.json` | `{id, folder}`: the library's own id (`progress_bundle.library_id`), written in the manifest of each backup made here, so that only this library's automatic backups count towards the newest 10. A copy of the folder, or one moved (they can't be told apart), gets a new one, except on an iPad; never synced or restored |
| `library.json.bak` | The list of episodes as it was before the last import (`content.put_manifest`), opened when `library.json` is damaged; the damaged one stays as `library.json.corrupt`. With neither, the game is imported again into the same folder and keeps its saved games |
| `favorites.json` | `{version:1, favorites:{SHA256:seconds}}`: the stars, in a file of their own since v1.2.2 rewrites player.json with the keys it knows (`menu.load_favorites`; one kept in player.json is merged in). `progress_bundle` still carries them in a bundle's `player.json` |
| `settings.json` (the app's data folder, not a library) | `{version:1, check_for_updates:bool, preferences:{...}, start_in:"auto"\|"games"\|"shs"\|"cod" (default "auto"), last_game:"shs"\|"cod"\|null}`; `start_in` and `last_game` also take an add-on game's chooser key (`shs/nr`). `preferences` holds the Options both games share (`menu.SHARED_PREFERENCES`), which override `player.json`'s copies; `per_game` (chooser key to its own values of `menu.PER_GAME_PREFERENCES`) the settings each game keeps for itself; `played` (chooser key to when an episode of it was last started) the chooser's order. An older file with only `check_for_updates` still reads. Also `aspect_ratio` ("3:4"\|"2:3"\|"9:16"\|"fit"\|null: Display's Aspect Ratio, this device's own), `all_episodes_sort` (the chooser's All Episodes sort), `backup_folder` and `export_folder` (Data Management's folders, null for the default), the hidden `test_channel` port (phones and iPads only: `channel_gate.py`) the hidden `hint_worker` ("touch"\|"frames", how Choice Hints' worker shares the frames), `report_name` (the name Report a Problem last went out with, at most 40 characters: this device's alone, cleared by the game chooser's Reset Settings), the hidden `report_address` (tests: where reports go, `""` nowhere) and the hidden `mini_games` (true shows the Mini-Games page) |
| `saves/<episode-sha>.shs-auto.json` | Automatic checkpoint on menu return and application exit, same schema |

Preferences and saves use temporary files plus atomic replacement. Resume after
restart chooses the newer automatic/manual file, then validates its full
profile/APK/episode identity through `Session.load`. A valid terminal checkpoint
suppresses Resume rather than falling back to older progress. A bad save is reported;
it is not silently replaced by a fresh game. New Game has an in-app restart
confirmation when progress exists. Subsequent checkpoints replace the automatic
slot; the manual slot is preserved. Existing libraries without preferences use
their most recent save, or the New Girl metadata ID `(5,9)` when no save exists.

Music/Sound preferences gate playback separately from VM-visible audio state.
APK playback pauses a live episode's music stream; resuming that same session
continues from its current position. IPA playback uses the native stored-audio
handoff described below. Starting another episode, restarting, or loading a
saved session selects its own cue. A saved game
doesn't keep the music's position in this fork: loaded, its cue starts from the
beginning (upstream's version-22 checkpoints kept the playhead).
Headless saves without playback information start the requested cue normally.

The shared menu now requests the selected game's original theme: **8215**
for SHS and **8209** for CoD. Ghidra identifies these in iOS
`splashScreenFlewIn:` (SHS `0002adb0`, CoD `00014c0c`) and
`doSoundManagerTransition` (SHS `0003b44c`, CoD `00022b04`). Both supplied
IPAs contain their menu track. Playback uses a separate SDL channel on desktop
and a separate AVAudioPlayer on iOS. Music mute and focus/background holds
apply to the menu too. Switching games releases the old theme.
Both native menu call sites request one-shot playback, matching the player.
CoD story cue replacement and service-81 stop fades now follow its native
sound manager; see [COD.md](COD.md). Both games' IPA pause/main-menu handoffs
snapshot story music and effects, fade them over 1000/100 ms, and restore their
saved playheads after the outgoing menu audio has faded. SHS `storeGameAudio`
**0003ffb4**, `restoreGameAudio` **0003ff0c**, `stopMusic` **00075d5c** and
`stopSounds` **00075c10** confirm the matching SHS path. The menu theme waits
until story audio has stopped; a pause subpage does not start the theme. The
saved positions precede the fade, use the native whole-second truncation, and
cannot be overwritten by a later paused checkpoint. Effects are restored
independently and obey Sound mute. Exact
splash-to-theme scheduling and device output latency still need comparison.

APK main-menu exits hide the gear parent, run its child scale for 250 ms,
then hide the info parent and run its child fade over 300 ms, followed by the
staggered 1000 ms row departure. Native callbacks
**000df168 → 000dede4 → 000e0988 → 000df270 → 000de9fc** establish this
sequence. Menu vtable **002a2708** slot `+0x6c` resolves to **0013b518**, which
writes the visibility flag read by **00169d54** before traversing children.
Thus the outgoing gear scale and info fade run while hidden; only the row
departure is visible. After the last row, **000de9fc → 000de7fc** moves the
underlying strip offscreen over another 500 ms. The photo background stays fixed.

Android **00090818** attaches the requested submenu and starts the main-menu
departure together. **00077e00** scales Options from 0.2 to 1 over 300 ms;
**0006eb7c** scales Help from 0.1 to 1 over 400 ms; **0007aaa8** scales
Play/Resume from 0.2 to 1 over 400 ms. Their zero-size CCNode parents are at
GL `(160,464)`, giving a downward-coordinate pivot `(160,16)`. These are
linear `CCScaleTo` actions, not fades or UIKit easing. A submenu becomes
selectable after its entry while the main rows continue departing behind it.
Subpage movement uses a 200 ms linear slide. On return, Play/Resume shrinks
to 0.1 over 400 ms (**0007a1b4**); Help/Options hold until their 400 ms removal
callbacks (**0006eefc/0006e4fc**, **00077040/00076480**). The main-menu entry
clock starts afterward. Library/search/cheat screens retain authored content
within these shared transitions, not original store behavior.

IPA submenus use the recovered 400 ms UIKit
zoom/slide transitions. CoD's native menu-to-story fade (`fadeToGame`) is not
used: the menu's entry is application.py's ([COD.md](COD.md#native-ui-and-audio-bindings)).

## 5. Executable and content boundary

`shshd-runtime`, `python -m exp_runtime.application`, and `shshd-tool play` launch
the game chooser. `exp-runtime` / `exp-tool` and `shs` / `shs-tool` remain command aliases. `--game shs|cod`
opens one game directly; `--library` opens a specified relocatable library.
New libraries default to per-user application data, replacing `<game>` with
`shs` or `cod`:

- macOS: `~/Library/Application Support/SHSHD Runtime/libraries/<game>`
- Windows: `%LOCALAPPDATA%/SHSHD Runtime/libraries/<game>`
- Linux: `$XDG_DATA_HOME/SHSHD Runtime/libraries/<game>`, defaulting to `~/.local/share`

This fork keeps its data under its own name, `SHSHD Runtime` (`launcher.APP_NAME`), so it is a distinct app from
upstream's EXP Runtime: neither reads, writes or remembers the other's libraries, saves or settings.

A frozen executable uses application data independently of its working directory
or extraction location. **Open Library remembers the chosen folder** in
`SHSHD Runtime/launcher.json`. Its schema is
`{version:2, libraries:{shs:absolute_path, cod:absolute_path}}`; either game
may be absent. Publication is atomic and preserves the other game's location.
Selecting a game uses its remembered library across working directories.
Upstream's folders (`EXP Runtime`, and its older `SHS Runtime` with a v1
launcher and default `library` folder) are not discovered in this fork; a
library there can be opened with Open Library. Source checkouts additionally
discover `.shs-library`. No original player files are moved or rewritten by discovery.
An explicit `--library` is a launch override and does not change the remembered
default. Imported episodes appear in Play/Resume even before they have saves.

**Switch Game** checkpoints a live session before closing its library,
stops audio and discards per-game rendering caches. If the checkpoint fails,
the session stays open. It then opens the game chooser (owner, 2026-11-28; before, it opened the other game), where
each game loads its own preferences and saves. Setup's Back action always returns to the chooser.
Setup rejects packages/libraries belonging to the other selected game.
EXPs themselves have no reliable game marker and must be added to the correct
selected library. SHS APK supplementation is unavailable for CoD libraries.

### Pause menu and choice hints

Read-only native verification of SHS iOS `invokePauseMenu` **0003b53c** and
CoD **00024888**, plus their supplied layout banks, confirms four ordinary
rows: Resume, Options, Help & About, Main Menu. The shared renderer uses pack
16, header layout 33, alternating row colors and footer layout 36
(frames 74/79, without the list's navigation icons). Width is 302 at X 9;
height is `56 + 4*44 + 43`, vertically centered. SHS `generateNewMenu`
**000a2f80**, `solveMetrics` **000a3dc0** (assembly), iOS table row height
**0005ceb0**, and `initFonts` **0003c440** provide geometry and the rounded
28/14-point title/body fonts. Standalone desktop sessions retain their Save/Load shortcuts;
the application exposes manual slots in paused Options and via F5/F9.
Options/Help/Cheats retain the paused story, timers, RNG and audio state.

SHS `initPermanents` at **0003e8d8–0003ea28** assigns common atlas frame 49
to the gear's normal state and frame 50 to highlighted/selected states, with
touch-up-inside dispatch. The alternate frame supplies the orange glow.
The shared gear now tracks down/move/up across dialogue, choices, pickers,
title/message panels and minigames. Moving outside removes the highlight;
moving back restores it, while releasing outside or losing the panel cancels.

The supplied menu banks select entry transition **20** for Pause (SHS menu
22, CoD menu 21). `notifyNewMenu` **00045318 / 00020a0c**, including SHS
assembly **00045620–00045720**, scales the menu from **0.001** to **1** about
its center over **400 ms**, with UIKit ease-in/out (curve 0). The frontend
uses that curve and duration, with story clocks frozen and pointer input gated
until entry finishes. Closing an IPA pause menu scales from 1 to 0.00001 over
400 ms before resuming the story: `notifyMenuRemoved` (SHS HD 00027b50) runs the
menu's exit byte through `animateView`, whose kind 21 (00023a7c) sets the transform
to 1e-05 in a 0.4 s UIKit ease-in/out with no delay. Resume takes the sepia away at
once and only the card zooms out (the owner, on the iPad, 2026-10-23); the story
runs on once the zoom ends (PR #15). Subpages preserve the captured background
and use the corresponding zoom/slide direction.

iOS `updatePauseLayer` (SHS **0003b9a8**, CoD **00018728**) settles the dialogue
layers, captures the scene and applies a sepia RGB matrix. The renderer now
uses those double-precision coefficients, truncation and channel saturation,
once per pause opening; Options/Help retain the same image. Pending expression
UI timers and the VM stay paused. Android **0008b900** instead attaches a
full-screen color layer with packed RGBA `0x6e2483b8`: `(184,131,36,110)`.
The layer initializer **0013a708** and draw path **0013a7e4** confirm that
nonopaque colors use source-alpha/one-minus-source-alpha blending. APK pause
now uses that bronze tint in place of the previous black overlay.

### Menu entrances (PR #9, checked against SHS HD)

The menu data's header bytes 13 and 14 (`menu_engine.Menu.layouts`) are each
menu's entrance and exit transitions. SHS HD's `SHSEngine::notifyNewMenu`
(`00027bd0`) reads the entrance:
- **Entrance 20: zoom.** The window scales from 0.001 to 1 about its centre
  in a 0.4 s UIKit ease-in/out. These are "Play with sound?" (menu 7), the main
  menu's Help & About (15) and Options (22), and the pause menu (25). CoD's are
  the same windows (7, 14, 21 and 24).
- **In-game notices.** The "Exit Game?" confirmation (a Faceplace link) and the Decision Tree's "Locked" notice
  zoom in the same way over the scene, which turns sepia at once (the owner, on the device). Their menus carry no
  entrance byte (0xff), so this follows the device rather than `notifyNewMenu`'s byte test.
- **Any other entrance: slide** (`00027f1a`). Examples are 16, the Options and
  Help & About pages opened from the pause menu. The new window starts one
  width to the right and moves in while the old one moves a width to the left,
  0.4 s ease-in/out, with no delay. Both kinds wait 0.4 s while a loading
  screen shows.
- **Back.** Going back runs the same slide the other way. The page categories
  this player adds (General / Display / Reading / Sound / Controller / Play Aids / Marks / Look / Add-Ons / Data Management;
  General and Extras split into those short pages by ROADMAP 3.70, owner 2026-12-09) slide like native pages.
- **Pages too tall for the frame** (owner, 2026-11-22). A page of rows that would not fit centred (the main menu's General,
  ten rows at 3:4 before ROADMAP 3.70 split it) takes a text page's bounds (`page_bounds`: the frame's height less 30 points above and 31 below, and a
  phone's bars) and its rows scroll between the header and the footer, as a text page's lines do: a drag anywhere on them
  (a press scrolls once it moves 8 points, `DRAG_SLOP`; else it is a tap on its row), the wheel, Page Up / Down. The arrow
  keys still step row by row, scrolling the highlighted one into view. The host's own controls (iOS's UISwitches and
  UISliders) are placed on whole rows only. A page that fits is laid out as before. The lists of Pause, Options and Help &
  About do the same from the row that no longer fits the frame, the tenth at 3:4 (`HdPauseMenu.list_page`, 2026-12-28).
- **The pause menu's message** ("Progress saved", up 3.5 seconds) is white on a dark band of its own, near the frame's foot
  or, on a page with a Back button, above it (`message_line`, 2026-12-28).
- **A link over two lines** is two buttons with one command, and one stop for the arrow keys.
- **Choice pages** (owner, 2026-11-09). An option that is one of a few values (General's Preferred Language and Start In,
  the Controller page's Confirm Button and Word Grid Controls) shows its current value under its name, in smaller
  letters as the episode lists' airdates, with a `>`. Its row slides in a page of the values, the current one ticked;
  picking one sets it and slides back (`desktop_pause_hd.CHOICE_NAMES`, screen `choice:<key>`). They were buttons that
  stepped through the values. Look's DSi Backgrounds (Off, Sharp, Smooth) is one too (owner, 2026-11-19). Data
  Management's Exports Folder and Backups Folder show their folder the same way, under the name with a `>`; the row opens
  the folder browser (it was an orange button with the folder's name; owner, 2026-11-19).
- **Add-Ons on the main menu** (owner, 2026-11-09; since 2026-11-28 only in an add-on game opened from the game chooser):
  the game's own switches (Use Translated Mini-Games and its add-on's). Per-Game Settings is retired, and **Title Screen
  Music**, a choice page of the tunes the menu can play ([ADDONS.md](ADDONS.md#settings)), is on Look. Choosing one plays
  it at once, from its start. The pause menu keeps the game's switches on Add-Ons.
  Native exits (`notifyMenuRemoved` -> `animateView` with the exit byte) are not
  decompiled, so the reverse slide is ours.
- **Music switch.** In the main menu, off fades the menu's song over 1000 ms
  (`setMusicEnabled(false)` -> `stopMusic(-1, true)`). On plays it again from
  the start (`doSoundManagerTransition`), or cancels the fade if it is still
  fading. The volume slider only sets the volume.
- **Main Menu row.** The pause card zooms back out over the main menu (ours, for
  its exit byte 21; unverified). The main menu replays its first-launch entrance from the photo
  animation on, without the EA flash or its jingle (the owner, on the device).
  CoD shows only its buttons' entrance (unverified).
- **Main menu buttons** (`desktop_main_hd.py`, decompiled in full: `animateMainMenuButtons{In,Out}`).
  - Each layer's keyframe animation begins after its delay, lasts delay + 0.35 s, and holds until key time
    delay / (delay + 0.35). So each layer moves from twice its delay, and the buttons start 0.16 s apart, not 0.08 s.
  - PR #9's 1.6x slowdown made up for that misreading. It has been replaced by the native timing.
  - The first entrance passes 1.5 s in both games (the 3.2 s used before belonged to `showUnlockedInter`).
  - Taking any main-menu option slides them out in reverse (`animateMainMenuButtonsOut(0)`): the gear shrinks, the
    info button fades, More EA Games leaves first and the wedge last. Coming in, the gear grows and the info button
    fades in (checked on the iPad).
  - The info button's frames are swapped in SHS HD (owner's choice): pack 315 frame 15 at rest and 14 pressed, where
    the app draws 14 at rest, so a resting button does not look like the keyboard's highlight. CoD's are unchanged.
  - An episode picker (`SHSMTXMenu`) zooms in over the menu meanwhile (`setAppMode` -> `animateView(20)`), as do
    Options and Help & About.
    - Now Airing and Episodes On Demand use the game's menu card (`HdPauseMenu` / `CodPauseMenu`): a tall card like
      a text page, undimmed, with the back button in its footer. The tile grid keeps its dim.
    - Only the picker's own layer zooms: its dim, tiles and buttons. The live main menu shows through it until its
      buttons have slid out (`Application.picker_over_menu`); the picker's usual dimmed backdrop takes over after.

SHS `buttonPressed` **00050fe8** (pause branch **00051188**) plays resource
**8011**; CoD **000249d0** (branch **00024d86**) plays **8006**. Pause row
dispatch in `SHSWidgetMenu::buttonPressed` **000a5c64 / 0003fd60** plays
**8010 / 8005** after the selected action. Both sounds use the game's base
bank and Sound preference independently of Music. They do not dispatch a
story sound service or alter the saved VM/audio state. Objective-C decompilation
stops prematurely at some UIKit calls; these paths were followed in assembly
and checked against Ghidra memory without changing its analysis.

### Interface sounds

The table lists every direct `SHSSoundManager::playSound` call in SHS HD
(`000538c8`) and CoD 1.4.7 (`00046eb4`) that belongs to the interface. They
were found by a Capstone scan of both binaries for calls to it, and each
caller was read. The sounds come from the game's base bank (`ui_sound.py`).
SHS HD's own bundle holds byte-identical copies of 8004, 8007, 8009, 8010 and
8011.

| Control | SHS HD | CoD 1.4.7 | Native path |
| --- | --- | --- | --- |
| Main menu button | 8010 | 8005 | `SHSEngine::buttonPressed` |
| Pause button | 8011 | 8006 | `SHSEngine::buttonPressed`, pause branch |
| Story choice picked (ordinary, mode 1; incremental, mode 3) | 8010 | 8005 | `SHSUIMenu::handleMenuSelection` `00046138` / `0003cbc0` |
| Choice timing out | none | none | `SHSUIMenu::tick` `00046814` / `0003d298` calls `finishUI` directly |
| Menu row (pause and Options rows, Resume, Main Menu) | 8010 | 8005 | `SHSWidgetMenu::itemSelected` `0004f028` / `000436e8` |
| Menu button (back, tags 1-4) | 8010 | 8005 | `SHSWidgetMenu::buttonPressed` `0004f288` / `00043944` |
| Switches (tags 10-12) | none (ours: 8010, owner's choice) | none (ours: 8005) | `buttonPressed`; this fork clicks every switch but Sound as a row does, while Sound is on; the Sound switch keeps its own cue (next row) |
| Sound switched on | 8004 | 8005 | `SHSEngine::setSoundEnabled(true, true)` `00022280` / `0001f4e4` |
| Sound FX slider | 8007 | 8005 | `sliderChanged` `0004f1cc` / `00043888`, `getToggleSoundID` |
| Music slider, while Music is on | 8009 | 8005 | `sliderChanged` |
| Portrait swap / confirm | 8013 / 8010 | 8005 / 8005 | `SHSUIPortraitSelect::touchesEnded` (`PICKER_SOUNDS`) |

How the sounds play:
- **Volume.** A volume of -1 plays at the Sound FX volume and only with Sound
  on, which covers every click.
- **Music slider.** It passes its own value instead, so its sound plays even
  with Sound off. A value of 0 plays nothing.
- **Sound switch.** Its sound stops the other effects first.
- **Slider previews** (`playFXVolumeFeedbackEffect` `0001c1e4` / `0001a8a8`)
  play only while no effect is playing, so dragging never stacks them. Ours
  counts only the interface's own effects, not the story's.
- **Scored action menu** (mode 2, the quiz) plays its answer sounds instead
  (`WORD_GAME_SOUNDS`).

Not applied:
- The Decision Tree zoom toggle (`-[SHSViewController toggleDTZ]`, 8011 and
  8017). Ours zooms with the wheel and has no such button. HD 1.4.38 never creates
  that button or its portrait twin (`togglePZ`): no code names either class. Both
  are ported as an experiment, off unless `SHSHD_TREE_ZOOM=1`, in
  `desktop_tree_zoom.py`, whose docstring has the details.
- The store pages' clicks (`SHSMTXMenu`). Their stand-ins, the episode pickers,
  click as rows.

Rows and switches this player adds follow the same rule: a row clicks
(Options categories, Data Management actions, Title Language), a switch does
not.

Rows fill only the 296-pixel interior; the three-pixel sides come from frame
74. Stretching the row art across all 302 pixels covered those borders.
`SHSMenuCell::setSelected:animated:` **0005d018**, palette setup **000a2f80**,
and `tableView:didSelectRowAtIndexPath:` **0005bc24** confirm held selection
followed by release dispatch. Normal alternating RGBA colors are
`(239,239,249,239)` and `(255,242,255,239)`; selected is `(170,225,249,243)`.
Shared menu buttons use their supplied pressed artwork. Dragging off, scrolling,
losing focus, replacing a panel or redealing a timed quiz cancels the old press.

In the Android menus, **Options → Cheats → Skip mini-games** is the same
switch as Ask to Skip Mini-Games below (Win, Lose or Play). See
[the skip contract](MINIGAMES.md#optional-minigame-skips) for callback values.

**Options → Cheats → Answer hints** (formerly **Choice hints**), added in v0.4.0, is an
authored, opt-in per-game preference, off by default. Green marks recognized
gains/correct answers, red recognized losses/wrong answers or a
no-gain alternative when another option has a known gain, amber mixed effects.
The tab down a marked answer's left edge says the same without the colour
(`desktop_choice.draw_hint_tab`): a mark pointing up, down, or a diamond.
Episodes translated from SHS: New Rules (`tools/translate`, pack 31300) also count New Rules' own right/wrong answer
jingles, which they play as episode music where the smartphone versions play SHS's correct/wrong sounds
(`shs/profile.py` `TRANSLATED_FEEDBACK_MUSIC`). Those from SHS '11 and the BREW games do the same with their own chimes.
Unresolved choices retain their original styling.

Since 2026-11-27 (`reference/CHOICE_HINTS_PLAN.md`, the owner's decisions) the hints also: end a preview at every stop
(Claire Hart rounds, New Rules' arena, a download poll), where before such a branch was thrown away; keep the feedback
a branch showed before its budget of 48 panels or 6,000 instructions ran out (a branch that showed nothing stays
unmarked, never red); mark an option amber for any other notice ("Order Up!", "Nerd Approval Up!", "Object Acquired!"),
which says only that something changed, unless every option shows the same; read the X360 prototype's reactions (the
heart's chimes right, the angry spark and the sweat wrong) and Surviving Hollywood's success and fail tones and its stats
(Money, Looks and Body up better, Stress up worse, money weighing $5 to a stat point, the larger side winning, a tie
amber; a change every option shares, the map's price of a trip, set aside); read the BREW stories' own 0-100
relationship value (their hearts only move across bands) and their brains and athletics (key 402 and 401, up better);
read a Creator story's own Right/Wrong/Better/Worse marks; and, in a story made in the Creator (or a pack or an
add-on that asks for it), mark an answer wrong when it only brings the player back to the same question with nothing
changed, and the others right, a quick run of picks counting as one puzzle. Typed answers (below) are hinted in every game. It applies to ordinary
choices, including their actual randomized/custom return values. Service 71
word quizzes use the current deal's explicit good/bad weights, including bad
answers at score zero and duplicate words with different weights. Authored
marks (an add-on's `choice_marks`, and `choice_marks_data.py` for the original
SHS and CoD episodes; ROADMAP 3.44, 3.77) take the place of the preview's guess
for the answers they name ([RUNTIME.md](RUNTIME.md#authored-answer-marks-this-fork)).

**Options → Cheats → Ask to skip mini-games** (HD Options: "Ask to Skip
Mini-Games") is another authored, opt-in preference, off by default:
- **When:** a football game, word grid or word quiz (service 71, both games;
  CoD's Options list the switch for its quizzes) waits on a narrator-styled
  choice (no portrait, the HD choice panel and its fades). Its clocks don't
  start until the choice is made.
- **The prompt:** it states the game's half, side and starting score, the
  grid's target, time and words, or the quiz's length.
- **Win and Lose** finish the game through `Session.skip_minigame`, giving the
  script the result a real game would (exp-runtime v0.6.0's skip, which this
  fork's option now uses). Football keeps the starting scores where the chosen
  winner already leads by a touchdown; otherwise the winner ends 7 points ahead
  of the other side. Those are recorded as the scores. The grid passes or fails.
  A quiz scores a perfect game (every pick in its time at HD's pace, never under
  its story's winning threshold; `WordGame.skip_score`) or nothing.
- **Play** starts the game, and the same game is not asked again.

**Options → Reading → Autoplay Dialogue** (this player's, off by default): dialogue, title cards and message panels
take no taps. Their text reveals at its own pace; then, instead of the Continue pill, they wait 750 ms (a title card
1500 ms; `Desktop.AUTOPLAY_WAIT_MS` / `AUTOPLAY_TITLE_WAIT_MS`, set longer than the pill's 250 ms expansion to be
safe) and advance as a tap would. It is not a full autoplay: choices, name entry, the mini-games
and the portrait picker still wait for the player, and the gear still opens the pause menu.
**Autoplay Speed** (Reading, under it; ROADMAP 3.60) is a choice page of **Slow**, **Normal** (the default, the waits
above) and **Fast**, scaling both waits by `Desktop.AUTOPLAY_PACE` (2.0, 1.0, 0.4: 1.5 s, 0.75 s, 0.3 s a line). It is
shared like Autoplay, and the story's pause menu has it too (`menu.AUTOPLAY_SPEEDS`).

**Options → Display → Text Animation** (this player's, owner 2026-11-22): a dialogue page's text **Letter by Letter**
(Android's cursor, one source index a 1/30 s: the default, as before), in **Line Wipe** (the iOS builds' typed lines,
`-[SHSTextLayer addTypingAnimations:lineTime:]`, SHS HD 1.4.38 00058634: each visible line's clip slides across it, a
region's width in 0.6 s, the next line starting once this one's text is out; a tap re-adds them at 0.2 s, as
`speedUpTyping`, so it hurries the wipe rather than ending it) or **Instant** (the page when its text would start).
Either of the others keeps the page's clock running to where the letters would have ended, and Autoplay Dialogue
waits for that too, so it reads the same at any setting. A page keeps the mode it began with; saves keep it (version
45). Its choice page is on Display in the main menu, the story's pause menu and the chooser's Options
(`dialogue_animation.TEXT_ANIMATIONS`, `Session._text_reveal`, `DialogueRenderer.draw_wipe`).

**Options → Play Aids → Disable Choice Timer** (this player's, off by default): a timed choice holds its clock
(`Session.choice_timer`) and is drawn untimed, with one more row, last, **Let the Timer Run Out**, for the scenes
that need no answer. That row runs the native timeout callback (`Session.expire_choice`), with its own timeout
result. The word quiz (service 71) keeps its clock; that is Ask to Skip Mini-Games'. Hints mark the real options
only.

**Options → Play Aids → Use '11's Memory for Word Grid** (this player's, off by default): letter grids play as SHS '11's Memory. It's offered in SHS with HD's word game art or the `shs11` addon. See [SHS11.md](SHS11.md#memory-in-place-of-letter-grids).

**Options → Reading → Allow Skip Ahead** (this player's, off by default): adds **Skip Ahead** to the pause menu, under Resume, and the **N** key. Either one goes straight to the next thing that needs the player (`skip_ahead.py`), and the screen fades in on it. It is an all-games version of SHS '11's hidden code 4687 (`reference/Other Games/docs/SHS_11_JAVA_ENGINE.md`), and is one-shot, unlike that code. Since F4 (owner, 2026-11-29) it is a choice: **Off**, **All Lines** (as before; the old switch's On) or **Read Lines Only**, which also stops at the first line the player hasn't read. Every line shown is kept as read, by episode, in the library's player.json (`read_lines`: each script's lines as one number, the pc of the call that shows it and a checksum of its text as written, since a translated story shows many lines from one call); a skip notes none of the lines it passes. The record is backed up, restored and synced (read on either device: read on both), and Delete All Saves clears it. **Show Read Lines** (Marks, off by default; G2, owner 2026-11-29) draws a line read before this showing softer: its text on a layer of its own, laid on the box at 150/255, in any font and skin. **Show Picked Choices** (Marks, off by default; owner 2026-11-29) puts a grey tick at the right end of an answer picked before, in any playthrough including this one (`Session.picked_marks`, drawn where a bundle's chapter trophy sits): every choice, quizzes too, since no script marks a quiz. The answers go in the same read-lines record, as their choice's script and pc and a salted checksum of the answer's text (`Session.option_key`; a shuffled quiz keeps its keys), so they're backed up, synced and cleared with the lines. A timer running out isn't a pick. On a dark row (the Claire Hart skins') the tick is drawn light over a dark edge, where its white edge looked washed out (owner, 2026-12-09). **Show Unseen Counts** (Marks, under Show Picked Choices, off by default; ROADMAP 3.65, owner 2026-12-09) puts a number under a picked answer's tick: how many lines past it, up to the next thing the player decides (another choice, a mini-game, a round) or the episode's end, haven't been read yet. The tick shrinks a little to make room; at 0 the tick shows alone, as before. It ticks the picked answers by itself, so it works with Show Picked Choices off. The count is exact for that stretch: each picked answer is played on an isolated copy of the session (as Choice Hints' previews are, on the same worker, after the choice's first frame) and every line it would show is looked up in the read-lines record (`unread.unseen_past`); past the next decision nothing is counted, since what comes depends on what's picked there. A stretch longer than its budget (`UNSEEN_PANELS` screens, `UNSEEN_STEPS` instructions) shows what it counted with a `+`. Until the counts are ready the ticks show alone.

- **It stops at:** a choice, name entry, the look picker, a quiz, a mini-game, the arena, a service with no handler, and the next title card.
- **It goes past:** dialogue, message panels, cutscenes, loading and poll screens, and the title card it was pressed on. Their sounds and vibration are dropped. The script still runs as in play, so flags, the tree and the wall keep up, and the music is whichever should be playing at the stop.
- **It never finishes a story:** with nothing left to stop at, it holds on the last line. On that line, it says "Nothing left to skip".

With All Lines everything is skipped, read or not; Read Lines Only (above) also stops at the first unread line, from the read-lines record (the tree only tracks scenes).

**Save Progress / Load Progress** (this player's; owner, 2026-11-29, V120_PLAN.md F6, ROADMAP 3.15): the story's pause menu has **Save Progress** under Undo (also the **F5** key), which keeps the game in the episode's own slot beside the autosave (`<episode>.shs-save.json`; one slot an episode), and, once one is kept, **Load Progress** (also **F9**), which goes back to it, faded in from black as Undo's is; the Undo chain starts again from there. Continue on the picker still takes the newer of the slot and the autosave; where a game is kept, the New Game / Continue popup has **Load Save** between its back and Delete buttons for the slot itself. From the pause menu, Load Progress asks first ("Load Saved Game?": the progress since goes) and Save Progress asks before replacing a kept game ("Replace Saved Game?"), in the game's own window (G3; owner, 2026-11-29); the popup's Load Save asks the same, as the autosave's progress goes too. F5 and F9 act at once. The SD pause menu lists both after Main Menu, as it does Skip Ahead and Undo; the standalone story viewer keeps its own Save and Load.

**History** (this player's; owner, 2026-11-29, V120_PLAN.md G1): the story's pause menu has **History** under Save / Load Progress (also the **H** key, not while a name is typed), once the story has shown a line. It is a text page in the game's own card (`story:history`), newest at the bottom and opened there: the story's last 100 lines (`runtime.HISTORY_SIZE`), each with its speaker's name before it (a narrator's line alone), and each answer picked as `You chose: "..."`, after the choice's own line where it has one. Lines a skip passes are on it too (owner, 2026-11-30), though they stay unread for Read Lines Only. The session keeps it (`Session.history`, `[kind, speaker, text]` entries) and so do saves (save version 51; an older save's starts empty), so Continue, Load Progress and Undo show what came before. HD pause menus only. **Rewind** (owner, 2026-11-29): with Allow Undo on, an answer whose choice still has its Undo save (the chain keeps 400) is an underlined link (`rewind:<index>`); tapping it asks "Go Back to This Choice?" in the game's window and loads that save, faded in as Undo is. The saves after it go, so Undo carries on from the choice. Each answer entry keeps its choice's point, `[scene, "choice", pc, steps]` (`undo.point`'s shape); `UndoChain.points` reads each save's point from its file's head.

**Options → Reading → Allow Undo** (this player's, off by default; owner, 2026-11-06): Skip Ahead's inverse (`undo.py`). While it's on, the game keeps a save each time the story reaches one of Skip Ahead's stops (title cards included), taken as it comes up. **Undo** in the pause menu, under Resume, and the **U** key load the latest, so a wrong choice or a lost mini-game can be taken back; the screen fades in on it.

- **Past the latest save:** back to it. **Sitting at it** (an unanswered choice): it's deleted and the one before loads.
- **In a mini-game under way:** that game starts over from its own save (owner). With Skip Mini-games on, the restart skips the prompt, since Play was already picked; at the skip prompt itself, Undo goes back one, as at any stop. This covers the engine's games (catch, word games and grids, football, SHS '11's, the X360's). New Rules' arena games are the story's own script and undo stop by stop.
- After an undo the chain ends where it landed, so a new path never meets the old one's saves.
- A save is the whole game, randomness included, so a random pick comes out the same. The story tree isn't part of it: scenes seen stay seen.
- The chain lives beside the autosave (`saves/<episode>.shs-undo/`, about 10 KB a save, at most 400), survives closing the app, and goes when the episode ends, starts over or its saved game is deleted. It is never synced or backed up. Nothing is kept while the switch is off.

**Quest Journal** (pause menu, under Resume, Skip Ahead and Undo; owner, 2026-11-14): in a story that keeps a quest journal (the game profile's `TRANSLATED_JOURNALS`: Surviving Hollywood's *The Bright Lights*, whose demo opened it with key 1 or from its pause menu), while it holds a quest. It lists the story's stats first (Money, Looks, Body, Stress, as they stand), then the quests' titles; each opens a page of its lines (`quest_journal.py`, pages as Data Management's). The translation rebuilds the journal whenever the story says it changed and at each map turn, so it's current mid-scene.

The Choice Hints switch is named **Choice & Answer Hints**: it also shows a typed puzzle's faint answer, in every game since
2026-11-27 (only Cause of Death's switch said so until 2026-12-29). A device or controller that can vibrate gets Sound's **Vibration** switch (General's until 3.70) (on
the Controller page when only a controller vibrates); Sound keeps **Simulated Vibration Sound**, this player's buzz.

Answer-entry puzzles also show a faint accepted spelling when the field
is empty. A field the script fills ("Guess" in Volume 8) opens empty for the
hint until something is typed or erased (owner, 2026-12-09); typed text stays
unchanged, and confirmation still requires a typed answer. This uses the same saved preference. Ordinary name
entry and uncertain answers stay unhinted. See the [input hint contract](
NAME_INPUT.md#optional-answer-hints) for comparison discovery and preview limits.

The preview executes isolated copies of the current session, bounded to
6,000 VM steps/48 panels per path, 16 options per decision, four decisions
including the current one, and 192 branch copies across the whole preview.
It observes relationship property 407, actually dispatched service-88
“Score Up!”/“Detective Score Up!” notices and game-specific service-79 answer
feedback sounds (SHS: 8007 correct / 8003 wrong; CoD: 8002 correct / 8001 wrong).
It does not infer score from
arbitrary counters or words in dialogue. When feedback is deferred, it compares
every matching sequence of later answers across the initial options. Later
questions must match by scene, instruction and enabled return values. An
option is marked better only when it is never worse on those continuations
and strictly improves at least one; equal outcomes and conflicting tradeoffs
remain unmarked. This handles multi-question thresholds such as Football
Star's Beth conversation without any episode, character or counter overrides.
Immediate recognized feedback retains the existing gain/loss/mixed colors.
Missing resources, unmatched decisions, unknown services and exhausted
budgets stay unknown. Previewing never saves, emits audio/host requests or
changes live VM state, clocks or random state. The real choice still runs the
original branch, including the ordinary Score Up animation.
Native bytecode pauses, loading waits and the local survey receipt can be
crossed on the isolated copy. Their real callback/continuation is used;
neither an external request nor a fabricated result is introduced.

Football Star's classroom questions use ordinary **service 1**, not the
service-71 timed-word minigame. Its shared quiz routine (scene25004, PC300)
shuffles the answer data and branches on the selected answer: correct plays
8007, displays confirmation and increments a local count; wrong or timeout
plays 8003. Weekly quizzes and finals call that routine. It never emits a
Score Up notice for each answer, which is why the original preview missed it.
The per-game sound bindings now establish feedback for any choice using
those cues; no scene, question, answer text or grade-counter ID is special-cased.
CoD has separate assets and does not inherit these SHS bindings. Ghidra's
Android `000a3bc8` and SHS iOS `playSound` **0004a714** confirm the resource
handoff; the original EXP establishes the correct/wrong meaning. Authored tests
cover shuffled values, muted/stale audio independence, mixed feedback, unknown
services and saves; optional replays check original APK/IPA classroom questions.

The reported CoD Volume Two opening fight is in chapter 3, scene 25006.
At PC187 the successful branch plays 8002; the fatal branch plays 8001 and
reaches the retry/menu decision at PC2080. There is no Score Up notice on
that fatal path. CoD's native `SHSSoundManager::playSound` **000431cc**
confirms the asset handoff; the EXP establishes each cue's meaning. The
runtime uses the profile's cue mapping for every episode, with no character,
scene, PC or dialogue-text exception. CoD's timed-word cues (8003/8004) are
separate and use the minigame's explicit weights.

A bounded walk reached 10,355 choice states across 80 unique CoD archives
and 271 unique archives in the supplied SHS episode folder. CoD's literal
service-79 sites include 2,326 positive and 2,618 negative feedback calls.
The walk limits each archive to 48 choice states, depth 12 and five seconds;
it stops at minigames and unsupported contracts. These counts are sampled
coverage, not an exhaustive proof or a promise to solve every ending.
Uninitialized script storage, SHS promotional service 100, resource-dependent
minigames and budget limits remain explicit boundaries. All original scripts
and the detailed audit stay outside distribution artifacts.

The original gray choice skin (property 651 = 3, resource 252) does contain
red/green button art, but those are native selection colors rather than an
outcome oracle. No gray-skin override is exposed.

Build on the target operating system:

```sh
uv sync --locked --extra build
uv run --locked --extra build python tools/build_desktop.py
```

The build creates `dist/desktop/SHSHD Runtime.app` on macOS and a
`dist/desktop/SHSHD Runtime` executable directory on other systems. Distribute the
whole app/directory. The build entry point is a temporary authored launcher;
LICENSE and the authored kiwi SVG logo are the only repository files explicitly
collected as data. The game chooser and window use this logo; macOS and Windows
app icons are generated from the same SVG during the build. Runtime modules,
Python, pygame/SDL, dependencies and their support files ship; **no
APK, EXP, extracted game assets, original native executable, screenshots,
decompilation, library manifest or save files ship**. Users import their data
on first launch. The same build works from a source checkout without any game
files; see [DISTRIBUTION.md](DISTRIBUTION.md). Build and inspect each platform
independently; creating the macOS app does not validate a Windows or Linux
executable. See the official
[PyInstaller build options](https://pyinstaller.org/en/stable/usage.html).

## 6. Verification boundary

The main artwork, glyphs, original button commands and static geometry are
grounded in native code/assets. Full screenshot/recording equivalence is not
yet established. Known adaptations and gaps:

- Local episode lists, search, setup, file picker, help content and library
  controls replace server/purchase/platform flows.
- Options implements audio, episode title language, aspect ratio, controller, autoplay, play aids, add-ons and
  content management, not all original native settings. Original episode preview/download details are not reconstructed.
- Entrance models the one-second photo scale, title at 1.1s, menu backdrop at
  1.6s, and staggered 250/500/750/1000ms buttons starting at 2s. Native
  `000dede4`/`000df168` subsequently fade the info button over 300 ms from
  3s, then grow the gear from .1 to 1 over 250 ms. Those two stages are now
  implemented. Submenus use exp-runtime v0.6.0's recovered transitions
  (`Application._menu_transition`): on Android, a zoom from or back over the
  main rows (300 ms for Options, otherwise 400 ms) and a 200 ms slide between
  submenus; an IPA library's 400 ms UIKit zoom or slide. Screens with no
  library open crossfade over 200 ms.
- Save formats and automatic checkpoints are compatible-runtime features,
  not emulation of the original binary `.sav` files.

Tests cover authored string/font records, failed-batch atomicity, deduplication,
manual/automatic save separation, corrupt resume behavior, first launch without
content, multi-file drops, menu input gates, resized hit testing, long-list
search/scrolling, pause timing and exact live resume. Optional visual tests use
the player's local library; they do not package it as a fixture.

## Built-in story extraction

Football Star is not an APK `.exp` member. Its scripts are loose numeric assets:
25001–25021 and 25023. The importer copies all 22, byte for byte and under the
same IDs, into a deterministic local CSPUD archive with literal records.
Metadata resource 1 has pack/episode IDs 0/0; `FUN_0008b048` identifies the
Football save by native key zero, and `FUN_0009794c` composes that key from the
pack and episode shorts. The five title strings are read from APK resource 13,
entries 193–197. The catalog filename is `Football_Star.exp`.

The resulting record has an ordinary hash-derived `file` location plus
`builtin: "football-star"` and text search aliases, including Football Season.
These optional manifest fields do not change library schema version 1. Art,
fonts and audio keep their original APK namespace. No proprietary EXP or
metadata blob is embedded in the executable; every extraction requires a
validated user APK, which the library retains.

Fresh imports include this story automatically. Application startup and CLI
listing call `ensure_builtin_episodes()` to upgrade earlier libraries from the
retained APK. Publication uses the same staged, validated, atomic manifest
update as added episodes, checking for concurrent edits. Existing episode
identities, player preferences, and manual/automatic saves are preserved.
Repeated upgrades do not duplicate the entry. Numeric order puts it at 0/0;
it is classified as bundled even though its generated EXP is a local file.
The local library now contains 272 episodes and 996 script records. A startup
audit reached 179 title screens and 93 dialogue screens with no failures;
these counts establish initialization, not full-story compatibility.

Football Star's opening, appearance selection, name entry, dialogue choices
and first classes have been tested using original bytecode. Service 91 at
scene 25006, PC 1245 now completes into the first football mini game. The tested
route plays both halves and returns to dialogue. Relationship indicators now
render with native icon/count selection, cache writes, sound and animation;
see [UI_FIDELITY.md](UI_FIDELITY.md#npc-relationship-indicators).

## This player's own screens in HD

The game chooser, Bulk Import and each game's Setup page (with the message, update and busy cards over them) are drawn
in the HD frame by `desktop_app_hd.py` (owner, 2026-10-30), no longer by the SD renderer. No HD art exists before a
library: it comes from the player's own SHS HD app, and none ships. So they use the HD pause menu's card (its
measurements, colours, rows and Arial Bold), and `AppCard` draws the parts that card takes from the art (the blue
back button and the orange buttons) as shapes. They are drawn in SHS HD's blue on a dark gradient, with the kiwi
above the card. The chooser shows each imported game's own app icon.

**Add-on games** (owner, 2026-11-28; `game_chooser.py`, reference/C2_DECISIONS.md): the chooser is a grid of games, four
a row. Choose a Game shows them in one row: SHS and CoD, then the add-on games, the one played last first (never
played: their add-on's import, newest first). With more than four, the row slides sideways (owner, 2026-11-30) as the
episode grid's rows do: a drag (gliding on touch screens), the wheel, or a controller's focus brings the others in, a
fifth tile peeks in at the right edge, and the row starts over each time the chooser opens. **All Games** shows them all
at once. An add-on game is one an add-on carries a chooser icon for (spec
26950, [ADDONS.md](ADDONS.md#picker-icons)) with at least one of its episodes in the library: SHS '07, '08, '11,
Surviving Hollywood, New Rules and the X360 prototype in SHS's; Claire Hart Classic, Secret in the Shadows and made
add-ons such as User Test in CoD's. Its episodes are the packs whose Title Screen Look is its key. Opening one opens its
library as that game (`Application.game_view`): the main menu in its Title Screen Look and Music, and Now Airing and
Episodes On Demand holding its episodes alone. (At first Options and Data Management stayed the whole library's; the
second pass below gave each game its own lists, and ROADMAP 3.69 its own Data Management: see "Data Management in a
game" below.)
General's Start In lists the add-on games too (`shs/nr`), Last Played reopens one as it was opened, and the chooser's
order is kept in settings.json's `played`.

**All Episodes** (ROADMAP 3.68, owner 2026-12-09; `all_episodes.py`, `desktop_app_hd.AllEpisodesList`): a button under the
games, above Bulk Import, lists every game's episodes in one list on the chooser's card: SHS, CoD and each add-on game set
up here. Its sort button offers By Game (the first sort: each game's Episodes On Demand categories), Reading Order (SHS
and CoD read together, as the owner's "SHS CoD Reading Order" spreadsheet pairs them, then each add-on game; New Rules' King of
Diss is read just before Making Some Dough, as the Classics go back to it: `PLACED`), Release
Date (by year, sourced dates only; the rest last, under their game), A-Z and Favorites; the sort is kept in settings.json's
`all_episodes_sort`. Each row's second line names its game; an episode with an info card has its info button. A tap
opens the episode in its game as that game's own list would (`Application.open_from_all_episodes`): a new one starts, a
saved one shows New Game / Continue. The test channel reaches it with `press All Episodes`, then `picker` (`picker sort
reading|release|games|az|favorites`, `picker star TITLE`, `picker search TEXT`, `picker tile`, `picker info`, `picker back`).

**Missing Episodes** (ROADMAP 3.90, owner 2026-12-31; `episode_sets.py`): Restore, which only ever answered "Restore Not
Necessary", compares the library with a table of every game's sets (`episode_sets_data.py`: pack, number and title, made by
`tools/export_episode_sets.py LIBRARY...` from libraries that hold them all; `--check` compares). With nothing missing the original
answer stays. Otherwise a list (`MissingModel` in the lists' own look, `HdEpisodeList.show_missing`) has a header per set, with
"(All)" where none of it is there, then **Newer Versions**: translated stories the table knows a later version of. Up to 14
episodes show at once; more start folded. A tap says the episode isn't there, and the footer's **Add Content** opens the file
browser. An episode is its pack and number, so either release (HD or standard) will do, and so will a pack or the stories Split
Packs makes of it. A game asks about its own episodes only: an add-on game's are never missing from SHS or CoD. The ways in: the
tile grid's and Now Airing's Restore button; an arrow on Episodes On Demand (`checks`); **R**, or a controller's left face
button on the grid; and Data Management › Episodes in a game (`Application.open_missing`) or in the chooser
(`desktop_app_hd.MissingList`: SHS, CoD and each add-on game whose add-on is here, each set named with its game). A game made
with an add-on the table doesn't know has only the original answer. **After new or rebuilt translations, make the table again.**

**Favorites** (ROADMAP 3.84, owner 2026-12-28; `star_icon.py`, `episode_sorting.favorite_rows`): this player's own. Each row of
those lists has a star left of its title, an outline until it's tapped, then gold; tick lists and a locked game's have none.
Play's tiles show a favorite's star at their bottom left, beside a trophy's. The Favorites sort puts the starred under
Favorites, in the game's order, and the rest under Everything Else (No Favorites Yet over them all while there are none). It
opens at its top, unless the episode played last is starred. A star tapped there leaves the row where it is until the list is
opened again. Left moves a keyboard's or controller's
highlight to the row's star, Enter taps it, Right goes back. favorites.json's `favorites` is `{episode id: when last tapped}`,
negative where that tap took the star off, so a sync takes the later tap of the two devices; a newer copy goes by the last tap
on it or a copy it replaced, and a split pack's stories take the pack's. Back Up / Restore and Sync carry them (a game's part
alone from inside a game); Delete All Saves leaves them.

**My Stats** (ROADMAP 3.84; `my_stats.py`): the first row of Options → Marks on a game's main menu, a page of the open game's
numbers, by the episodes its Episodes On Demand lists: finished, being played (a saved game), lines read (answers aside, by
`unread.py`'s counts), episodes read in full, trophies (as the Trophies page counts them; not while Show Trophies is off),
favorites, the one last played, and the finished in each of its lists.

**Search** (ROADMAP 3.79, owner 2026-12-28; `desktop_episode_search.py`): this player's own. The magnifier in the footer of the
episode lists (All Episodes, Episodes On Demand, Now Airing and its Story Order / Recently Played; not the tick lists or a
locked game's) opens a field over the rows. An episode stays when one of its titles (as shown, its others, its aliases) holds
every word typed, each anywhere in it, compared without case, accents or punctuation; the sort and the headings stay, and
folded groups show what matches. The x, Back or Escape closes it, back to the place the list was at; opening an episode or
leaving the list forgets it, and sorting keeps it. On a touch screen a scroll or a tap on the list puts the keyboard away and
a tap on the field brings it back. Opened with a controller, it draws the name entry's on-screen keyboard (without Shift)
over the list's lower part.

**Up Next** (ROADMAP 3.80, owner 2026-12-28; `up_next.py`): this player's own. The end-of-episode windows ("Miss An Episode?",
"Want More Content?") get a first row: a picture, "Up Next" ("Up Next: Continue" where a game of it is saved) and the next
episode's title. A tap starts it, or continues its save, paused as the picker's Continue is. Nothing starts by itself.

- **Order.** SHS's and CoD's own episodes by Reading Order, side stories in their places; an add-on game by its Episodes On
  Demand list, High School Story by Story Order. SHS's Football episodes, Magic School (its side stories too, once Split
  Packs has them apart) and Battle of the Schools with its short stories are stories of their own (`READ_THROUGH`): each is read
  through from where its first part is (Magic School at the break before Troublemakers, Battle of the Schools after the Series Finale), its last part goes back to the first main story after there not finished, and the main
  stories pass over the rest of it (owner, 2026-12-30; the lists keep them by date). An episode the library lacks is passed over, a set held story by story too, and
  the stories of a pack just finished. A Creator episode goes by its series, the episodes of its pack in episode order
  (`creator_series.py`, [CREATOR.md](CREATOR.md#a-series)). Surviving Hollywood and the Xbox 360 prototype have none.
- **Never offered:** vote packages and the Story Vote Ticket, sets sold again after their episodes, '08's quizzes, '07's M.A.S.H. packs, New Rules' Train
  That Brain!, and High School Story's Dates, Events and Clique Stories. After one of them the row is the first episode past
  its place **not finished yet** (after any other it is the next one, finished or not). Demos, Lite versions and High
  School Story's Extras have no place in an order, so no row; nor has the last episode, or a mini-game replay.
- **Picture.** The scene behind the next episode's title card: the episode runs unseen to that card on the hints' worker
  (`title_card_picture`, about 0.1 s on a PC) once the window has opened, and the picture fades in. One with no such card shows
  the scene it opens on; an unreadable one costs only the picture.
- **Switch.** Options › Reading › **Up Next** (`up_next`, on by default, one for every game), on the main menus and the game
  chooser. Off, the windows are as before.

The row is `HdMenuWindows.up_next` (`Application.offer_up_next`), an action of this player's own (`MenuEngineData.add_action`,
engine action `UP_NEXT_ACTION`). Without SHS HD there is no end-of-episode window, so no Up Next.

**Mini-Games** (ROADMAP 3.81, owner 2026-12-25; `arcade.py`, `desktop_app_hd.draw_minigames`; off with settings.json's hidden
`"mini_games": false`, `mini_games.py`, [MINIGAMES.md](MINIGAMES.md) 8): a button under All Episodes
leads to **Endless** and **Episode Rounds** (owner, 2026-12-30), whose pages slide in and back as the chooser's own do. Endless lists its mini-games ([MINIGAMES.md](MINIGAMES.md) 8), each with its best run and the round one was left on; a game
whose add-on isn't there says what it needs (Thought Bubbles isn't listed: few have its add-on). They come from SHS's library, which opens for one without counting as SHS
played (`choose_game(played=False)`: Last Played and the chooser's order stay). A run left partway asks New Run or
Continue first. The pause menu's last row is Mini-Games there, and it and the end page's Done come back to the page. The list scrolls
(`ScrollList`: a drag, the wheel or a controller's highlight), and **Reset Scores**, once there is one, asks first.
**Episode Rounds** has a row for each kind of mini-game the episodes have ([MINIGAMES.md](MINIGAMES.md) 9), SHS's and CoD's
libraries together: it leads to its episodes in Reading Order (`episode_rounds.py`), and an episode with more than one to its
rounds (`minigame_view`). First in a kind's list is **Random** (owner, 2026-12-30; `Application.start_random_round`): any episode,
then any of its rounds, never the same twice running; the score's page says which episode it was. Back goes up the same way, each list where it was, and a round left comes back to the list it was
picked from. An episode's **info card** has **Mini-Games** beside OK where it has some: that episode's rounds, on a card of the
game's own menu over the list (`desktop_rounds_card.py`; owner, 2026-12-30: it led to the chooser's page, and Back then opened the
game from its EA logo again). Back is the info card, and a round left comes back to its card (`Application.leave_round`); All
Episodes has the same over its own list. SHS's episodes have descriptions of the app's own, or an imported file's (docs/SHS_STORE.md); an add-on game's episode with
none has a card for this, naming its mini-games.
A round whose save isn't kept opens as a job (`Application.start_replay`): after 0.4 s the busy card shows how far the story has
been played, with Cancel, and the screen is drawn 12 times a second so the work gets the time.

The second pass (owner, 2026-11-28; C2_DECISIONS.md "Second pass"): an add-on game's episodes are listed only in it, never
in SHS's or CoD's own lists, and Data Management's lists follow the game open. One shows with its add-on alone (opened, its
lists are empty); one whose add-on is missing shows with a blank icon, its tile listing its episodes on the chooser, locked,
with Add Content. In an add-on game the grid wraps, three tiles a row (SHS '08: a row per chapter, then its quizzes and
specials), and Now Airing shows where its episodes have air dates (`TRANSLATED_AIR_DATES`: SHS '08, '11, Surviving
Hollywood, both Claire Hart games); without (New Rules, '07, the X360), the button is **Recently Played** (owner, 2026-11-29;
ROADMAP 3.47): the episodes played, latest first, each with "Played" and its date, then **Not Played Yet** in the game's
order (`game_chooser.recently_played_rows`). When each episode was last started or resumed is kept in the library's
player.json (`played`), backed up, restored and synced (the later time wins), and Delete All Saves clears it. The fourth button is **More Games** (the chooser, fading in from black), and opening a game counts as
playing it. Each game's settings: [ADDONS.md](ADDONS.md#settings).

The third pass (owner, 2026-11-28; C2_DECISIONS.md "Third pass"): an add-on game's lists show no categories and no game
tags. Episodes On Demand is one flat list with no header (`game_chooser.game_list_rows`; an untitled group), Now Airing keeps
its years, each row's second line is its airdate alone, and the grid's rows have no caption. SHS '08 keeps its Chapter /
Quizzes / Specials groups in On Demand and the grid; its Now Airing is by year, in release order, like the others.
An add-on game of one episode (User Test) has **Play/Resume alone** on its main menu (`Application.single_episode`): it
starts the episode, or with a save opens the New Game / Continue popup by itself (`play_single`; the picker drawn `bare`,
no grid or buttons), whose back returns to the main menu; the end menus' list buttons go to the main menu too. SHS's own lists keep SD and DSi. The busy card notes that an import can take a
while, and shows how far it has got (`Application.report_progress`, the import functions' `progress`). Commands are the SD screens' own; the buttons are listed in frame points (`Application.buttons_in_frame`).
**Data Management in a game** (owner, 2026-12-09; ROADMAP 3.69, reference/DATA_MANAGEMENT_PLAN.md): what a game's
own Data Management does touches that game alone, so nothing there wipes more than the player meant. A game is an add-on
game's episodes, or SHS's or CoD's own (not their add-on games'); `data_scope.game_scope` builds it, and
`Application.data_scope(action)` gives the open game's for the actions in `SCOPED_ACTIONS`.
- **Episodes:** Missing Episodes (above), Mark as Finished, Mark Trophies, Delete, Export and Reset Decision Tree list the game's episodes.
  Split Packs is SHS's or CoD's own (not in an add-on game).
- **Progress:** Delete All Saves deletes the game's saves, Decision Trees, finished marks, trophies, played times and
  lines read; Reset Names & Choices empties its names tables and stores. **Edit Names** (ROADMAP 3.86, owner 2026-12-25;
  `desktop_names.py`) lists the names the player types that the game's other episodes show too (the profile's
  `PLAYER_NAMES`, mapped from every script), each with the story that asks and the name now; a row opens a page with one
  field at the frame's top, typed by name entry's rules (RUNTIME.md, "Edit Names"). A game with none (CoD, Claire Hart, the
  X360's) has no row, nor has the game chooser. **Back Up Progress** writes the game's own
  backup (named after it; a version 2 bundle whose manifest names the game: `progress_bundle.GAME_VERSION`, which an
  older app refuses) and **Restore Progress** lists the game's backups and the library's whole ones ("whole library"),
  restoring only the game's part of either (`progress_bundle.restore_part`, `Application.restore_player_part`).
  Mini-game scores and Episode Rounds go too, and with Sync, unless Mini-Games is off ([MINIGAMES.md](MINIGAMES.md) 10).
- **A copy outside the app** (owner, 2026-12-29). On a phone or tablet the Backups folder goes with the app, so the notice
  after a backup offers **Save a Copy**, where the system asks for the place (Android's "create document" page, iOS's
  export page), and Restore Progress has **Choose File**, which brings such a copy back into the folder. A backup picked
  with Add Content is known for what it is and goes there too.
- **Sync Devices:** sends the game alone (sync protocol 4, the hello's `scope`): its episodes, the add-ons they need,
  its progress and names, and with Options its own settings rather than the shared ones; the receiver replaces only
  that game's progress.
- **Library:** Library Info, Storage, Verify Library, Rebuild Previews and Add-Ons cover the game (Storage shows the
  library's shared parts apart). SHS or CoD itself counts as a game apart only when its library holds add-on games
  (`Application.narrowed`); otherwise it is the whole library, as before. Rebuild HD Art stays the library's: its games
  share the pictures, and its question says so. Delete Library is the chooser's alone; an add-on game has **Delete
  <Game>**, which asks whether its names and own settings go too, deletes its episodes, progress and the add-ons no
  other game needs, and returns to SHS's or CoD's menu. SHS and CoD have no delete of their own in the game.
- **Reset Settings** asks: This Game's Settings, Shared Settings, or Both. The complete reset (Start In, the folders,
  every game's own settings) is the chooser's.
- Each game has its own names table ([RUNTIME.md](RUNTIME.md#one-table-per-game-this-fork)).
- Progress the library holds for episodes it doesn't have ("waiting" progress) is touched only by the chooser's actions.
The chooser's Data Management keeps acting on whole libraries.

The chooser's Options is the HD main menu's Options (`AppOptions`): the pause menu's own pages, controls and
input, on the same card. Its value buttons and the sliders' speakers are drawn as shapes too. It reads and writes the
shared options in `settings.json`, since no library is open there; the next game opened takes them, because the
shared copy wins. Options each game keeps for itself are left out (`ONE_GAME_OPTIONS`: Choice Hints, Ask to Skip Mini-Games,
the translated games' and add-ons' switches, the backdrops, Dim Backdrops, 4:3 Layout and Preferred Language); each game's own
Options still has them. Its pages:
- General, Display, Reading, Sound, Controller (with a controller connected), Play Aids and Marks (no Look: its rows
  are each game's own, so the page is left out, as a page with nothing to offer is; no Add-Ons: that page is an add-on
  game's own);
- Data Management for both games (owner, 2026-10-30), with the Backups and Exports folders and Reset Settings.
  Choosing a folder returns to its page with the notice. Each game that has a library is opened for a row in turn
  (`AppOptions.each`, `Application.opened_library`):
  - Library: Library Info, Storage, Verify Library and the two Rebuild rows cover each game; Delete has a row per
    game, then Delete Both Libraries.
  - Episodes: Delete / Export Episodes and Reset Decision Tree pick the game first, then show that game's own list on
    the app's card (`ChooserList`), with no game menu opened.
  - Progress: Back Up Progress asks Combined (one file holding a bundle per game, `progress_bundle.write_set`; the
    default) or Separate. Restore Progress lists both kinds. Reset Names & Choices and Delete All Saves cover each game.
  - Add-Ons picks the game first, when both have a library ([ADDONS.md](ADDONS.md#data-management)).
  - Sync Devices sends both games, or the one chosen on the send page's Games row (see COD.md's Sync Devices).
    Receiving needs no library at all.
  - **Add Content** (owner, 2026-11-28; `Application.sort_content`, `content_routing.py`): episodes, add-ons and ZIP/RAR
    files, each .exp sorted to SHS's or CoD's library on a job. An add-on goes by its id (the built-in ones', those either
    library holds, or its manifest's `game`); an episode by the add-ons it requires, its pack (a translated game's) or its
    title (each game's release dates). Anything else (a Creator story) asks which game, among those with a library, or
    Skip; a file whose game has no library yet is skipped, and the notice says so. An older copy with a saved game stays
    beside the new one (each game's own Add Content asks). Fonts, catalogs and store listings stay in each game's own.
  Open Another Library, the game's own Add Content (with fonts) and Add APK Music stay per game.

The file browser is drawn here too (`draw_browser`), for all seven kinds: Choose Game, Open Library, Bulk Import,
Add Content, Add APK Music, and the Backups and Exports folders. It is a tall card with:
- the folder's path at the top (a tap lets you type one, and Enter opens it);
- a strip with Up, and Default for the two folder settings;
- the folder's entries as rows, with shape icons, scrolled by the wheel and Page Up / Down; the arrow keys' (a
  controller's D-pad's) highlight walks every row, scrolling it into view, and stays on its row when a page turns;
- Back and, where a folder is what you choose, Use This Folder.

Opened from an HD library, it wears that game's own card (`shell.pause`, SHS's or CoD's art and colours) over its main
menu without the buttons, as On Demand does. Before a library it wears the app's card on the dark backdrop.

iOS draws these screens the same way. The standard edition's own SD menus stay as they are.
