# Compatible runtime and user content

This is an experimental implementation of the shared SHS/CoD EXP engine.
CoD-specific support and limits are in [COD.md](COD.md); the fidelity notes
below describe the SHS reference.
It executes original KiWi instructions and reuses original assets. It plays SHS
(including the HD release) and Cause of Death episodes, and the translated
games, from their original bytecode; complete 1:1 equivalence is still being
verified.

## Fidelity target and implementation order

(Upstream's text, kept for merges. In this fork the player is the HD screens, menus and music hand-off described in
[COD.md](COD.md), [MAIN_MENU.md](MAIN_MENU.md) and [UI_FIDELITY.md](UI_FIDELITY.md).)

The required destination is a **1:1 game experience**, including behavior and
presentation. The existing desktop UI is a temporary playback/debugging frontend.
Its remaining prototype layouts, simplified music playback, and convenient desktop
controls do not define the final design. Dialogue now uses the original APK
layout, fonts, borders and masked portrait frames, with native left/right
placement, progressive text, animated portrait/name transitions and session-owned
pagination. Ordinary choices use a reconstruction
of the supplied original screenshots: one translucent bordered panel, a circular
portrait, the original fonts, divided rows and the gear/footer. Remaining
placement/timing differences are listed in [UI_FIDELITY.md](UI_FIDELITY.md#ordinary-choice-panels).
Mini games reuse the original APK art with recovered input/scoring contracts;
their remaining presentation differences are in [MINIGAMES.md](MINIGAMES.md).
Episode introductions and week cards now use their original background,
external glyph fonts, placement, entrance and acknowledgement gate; see
[TITLE_SCREENS.md](TITLE_SCREENS.md). Name entry uses recovered native layouts;
see [NAME_INPUT.md](NAME_INPUT.md).

The user reports that the iOS and Android interfaces were identical. The
available **Android 1.0.9 executable and APK assets** are therefore the working
reference for reconstructing the shared original interface. Native layout
calculations and shipped glyph/art data take priority over estimates from the
prototype. Newly discovered platform differences must remain explicit; shared
appearance does not establish identical engine internals or platform services.
The current concrete asset/code evidence is in [UI_FIDELITY.md](UI_FIDELITY.md).
IPA asset import and the inspected iOS differences are documented in
[IPA.md](IPA.md), including system-font fallback and its fidelity limits.

Implement fidelity in this order:

| Work | When / reason |
| --- | --- |
| Original coordinate system, asset scale, font metrics, text layout and pagination | Establish early; these determine screen geometry, option placement, and input regions |
| Panel creation/destruction, script-visible panel side effects, input acceptance, animation completion and timers | Model with each engine feature; these affect execution and cannot be recovered by changing colors or textures |
| Minigame rules, timing, random state, input/result mapping | Recover together with the minigame's UI; a visually similar screen can otherwise produce different outcomes |
| Persistent panel/timing state and ordered audio requests | Preserve in the engine/session model as understood; saving only the current visible asset IDs is insufficient for full fidelity |
| Final artwork composition, borders, colors, and small spacing adjustments | Refine after the relevant behavior and layout contracts are stable |

The VM, resource layer, and frontend are already separate. Visual changes should
reuse the EXP decoder and VM, but the current host/presentation state is still
incomplete. Adding native panel, animation, audio, and random state can require
new save fields and explicit save-version migrations. The present save schema
must not prevent those corrections.

Use an original dialogue/choice sequence as an early reference before expanding
the UI. Compare the same inputs against the selected release: VM requests and
game state for behavior, screenshots for stable layouts, and recordings or
frame traces for transitions, sound, and timing. Extend those comparisons to
each recovered minigame. Automated tests of the reimplementation establish its
own consistency; they do not alone establish equivalence to the original.

This permits incremental progress on the missing services while avoiding a
large final rewrite of behavior that was initially treated as styling. All
known approximations remain explicit until their native contract is recovered
and the corresponding comparison passes.

## Distribution model

Each player supplies their own **SHS Android 1.0.9 APK** or **compatible SHS IPA**, or **CoD IPA**,
and any additional **episode EXP files**. The package provides the base resource
bank, available audio, and bundled stories. Additional episode files remain necessary for their
respective stories. There are no game downloads or dependencies on this
repository's extracted assets, Ren'Py projects, Ghidra installation, or original
directory layout.

The reusable program ships separately from that content. This is the same
user-supplied-content model discussed for game recompilation projects; this
implementation is a **compatible engine with a KiWi interpreter**, rather
than a static recompilation of the ARM executable. APK native code is used
only to identify the supported Android profile. IPA import uses the game bundle
identifier and required assets, with informational version/build metadata.
Neither package's native code is executed.

`MANIFEST.in` explicitly selects runtime source and authored documentation for
the source distribution. Setuptools package discovery is restricted to
`packages/*/src/exp_runtime`. Original APKs/IPAs/EXPs, extracted art/audio, decompiled native C,
generated Ren'Py games, and saved progress are excluded from Python packages
and executable builds. Players can clone the engine's source and build their
own executable before supplying any game content. See
[DISTRIBUTION.md](DISTRIBUTION.md) for that workflow and the separate Git
publishing boundary. The standalone project contains authored files and no
Git history or native decompilations from the research checkout. Libraries
created under custom directory names must likewise remain local.

## Install and play

From a source checkout:

```sh
uv run --locked --extra desktop shshd-runtime
```

`shshd-runtime` (or `shshd-tool play` without `--library` / `--game`) opens the
game last played (General → Start In), or the game chooser when there is none.
In the chooser, pick SHS, Cause of Death or an add-on game they hold, then import
its assets or open its existing library. Options accepts additional episodes for
the selected game; drag-and-drop also works. **More Games** (the main menu's
Switch Game) checkpoints the current story and opens the game chooser.
No assets or saved progress cross game
libraries. The `shs` and `shs-tool` commands remain compatibility aliases.
See [MAIN_MENU.md](MAIN_MENU.md) for launcher migration and native menu evidence.

Command-line imports and direct episode launch remain supported:

```sh
uv run --locked exp-tool import --apk /path/to/game.apk --episodes /path/to/Episodes --library /path/to/my-shs-library
uv run --locked exp-tool list --library /path/to/my-shs-library
uv run --locked --extra desktop exp-tool play --library /path/to/my-shs-library --episode "The_New_Girl.exp"
```

For an SHS IPA, replace `--apk /path/to/game.apk` with `--ipa /path/to/game.ipa`.
Optionally add `--music-apk /path/to/game.apk` to supply its missing original
music. For an existing IPA library, drop the APK onto the window (the classic menu also has
**Options → Content Library → Add APK Music**) or use `exp-tool add-music --apk /path/to/game.apk --library /path/to/library`.
The IPA remains the base package; its assets and installed original fonts take
precedence. See [optional APK music](IPA.md#optional-apk-music) for the exact scope.

Without uv, install with `python -m pip install -e '.[desktop]'`, then use
`exp-tool` from that environment. Decoder/headless tools do not require pygame.

`--episodes` accepts multiple files or directories and recursively finds EXP
files, including uppercase `.EXP`. It is optional when using only the episodes
inside the supplied APK or IPA. Import creates a **new** library directory; it refuses
to overwrite an existing library. Add more episodes through the app's Options
screen; the batch is validated before updating the manifest. Saves can be copied
between libraries with identical content hashes. IPA dialogue checkpoints also
require matching font metrics; see [IPA fonts](IPA.md#fonts). Imports preserve supplied files.

CLI import requires an explicit `--library` destination. `list` retains the
legacy `.shs-library` default; supply `--library` for another game or location.
The launcher remembers a separate path for each game and otherwise uses
`SHSHD Runtime/libraries/shs` or `SHSHD Runtime/libraries/cod` in application data.
It discovers a source checkout's `.shs-library` without moving it. It never reads
upstream's `EXP Runtime` or older `SHS Runtime` folders (this fork is a separate app). An explicit `--library` opens that library directly;
`--game shs|cod` opens a game directly and checks that supplied assets match.
`--episode` accepts an exact title from any of the five metadata slots, filename, or unique hash prefix printed by
`list`. Starting with `play --episode` begins a fresh session. To resume the
newer automatic/manual checkpoint:

```sh
uv run --locked exp-tool play --library /path/to/my-shs-library --episode "The_New_Girl.exp" --resume
```

`--load /path/to/progress.shs-save.json` loads a specific save instead.
`--no-audio` disables playback. These are runtime JSON saves; original game
saves are not supported.

**Options → General → Preferred Language** (it was Episode Titles) selects English, French, Italian, German
or Spanish titles where supplied, with English/filename fallback for empty
slots. `exp-tool list` follows the saved preference; `--title-language en|fr|it|de|es`
overrides it without writing preferences. Search accepts all supplied titles.
The inspected game files contain English story text; a title slot does not
translate SHS or CoD dialogue or menus (the same choice does pick the story language of
add-ons that carry translations: DSiWare, SHS '11 and Creator episodes; `languages.language_settings`).
Saves and live progress stay compatible.
See [the localization evidence](MAIN_MENU.md#episode-title-languages).

| Input | Action |
| --- | --- |
| Checkmark, tap dialogue, Enter, or Space | Finish an unfinished text reveal; once complete, show the next page or acknowledge the VM after the last page |
| Tap a title screen / Enter / Space | Complete an unfinished title wipe; once its input gate opens, acknowledge the presentation |
| Click an option or press 1–9 | Submit that choice to the VM |
| Click a word or press 1–4 in timed words | Score the selected word and deal new options |
| Hold and drag across grid cells | Trace a word or picture sequence, including diagonal steps; no repeated cell |
| Click a football target or press 1–9 | Commit that play; targets change over time |
| Tap football help / Enter / Space | Continue after its native reading delay |
| Gear on title, dialogue, choice or mini-game screens | Open the pause menu (Resume, then Skip Ahead, Undo, Save Progress, Load Progress, History and the Quest or Case Journal where offered, Options, Help & About, Report a Problem, Main Menu); active game time and music pause |
| N | Skip Ahead to the next stop (with Reading → Allow Skip Ahead set to All Lines or Read Lines Only; not while a name is typed) |
| U | Undo back to the last stop kept (with Reading → Allow Undo on; not while a name is typed) |
| Tab | Show or hide the side panels |
| Alt+Enter or F11 (a computer) | Borderless full screen on and off: the window fills the display it is on, at that display's own resolution, and returns to its size and place (`Application.toggle_fullscreen`, SDL's desktop full screen). The frame fits it as it fits any window: Fit Screen fills it, a picked shape is letterboxed |
| Type, Backspace, Enter | Edit a name (up to 16 ASCII letters/digits, subject to native font width); Enter submits a nonempty name or dismisses its alert |
| F5 (also Pause → Save Progress; without the HD app the pause menu's Save, and the fallback screen's Save button) | Replace the current episode's manual save slot |
| F9 (also Pause → Load Progress; without the HD app the pause menu's Load, and its Load button) | Restore that slot |
| Arrow keys, Enter or Space | Select and pick a choice, or a pause or main menu item. Left/Right adjust a volume slider |
| Arrow keys, Enter or Space (episode pickers) | Move between episodes; in the New Game / Continue popup, between its two cards and back (Continue first) |
| I (episode pickers) | Open the highlighted episode's info card, where it has one (CoD with its store listing) |
| Left / Right (episode lists) | To the highlighted episode's star, where Enter makes it a favorite, and back |
| F (episode lists) | Search the titles: type, Enter for the first result, Escape for the whole list again |
| Left / Right (portrait picker) | Bring the previous / next portrait to the front; Enter confirms |
| Wheel, arrow keys, Page Up/Down | Scroll long option lists and other non-dialogue screens |
| Escape | Open/close the pause menu during play; go back within application menus |
| Main Menu / Close window | Save a separate automatic checkpoint and return to the menu / exit |
| Controller (XInput, DirectInput, PlayStation, Switch Pro, Stadia) | Buttons by position (`gamepad.py`): the button marked A confirms (Enter), Cross on a PlayStation pad, and the other of the bottom and right buttons goes back (Escape), the left one erases a typed name's last letter (Backspace), the top one opens a highlighted episode's info card (I); that is Confirm Button's Automatic, the default, and Options' Controller page can fix confirm to the Bottom or the Right button instead (with the right one, the other face buttons swap too). Start = Escape (pause); Back/View/Share = Tab (side panels); D-pad or left stick = arrows (held, they repeat); LB/RB = Page Up/Down. With nothing highlighted, confirm shows the first item (or presses a window's only button): a choice, a menu, a window's buttons (the chooser's Options windows and the HD update prompt take the arrows too). A text page's links take Left / Right; the episode lists' left button (X on an Xbox pad) opens the sort menu and Back/View/Share the search, typed on the on-screen keyboard (X erases, Done goes to the results); B closes an info card, the sort menu or the search before it leaves a list; a locked add-on game's Add Content sits below its last row. A typed answer or name shows an on-screen keyboard (docs/NAME_INPUT.md): Y is its Shift. A hidden-object round shows a cursor (docs/CLAIRE_HART.md): Y is the hint, X the next power-up, the triggers zoom. High School Story's bubble game: its questions take the D-pad and confirm, its slides confirm, and in play a cursor (see-through) moves with the D-pad or stick; confirm held on a bubble grabs it, moving carries it, and letting go throws it at the cursor's speed. The Decision Tree and Faceplace wall: over the screen (Back opens them where they don't fit beside the game) the D-pad moves a highlight to the nearest scene, Rewind, Fast Forward or linked post that way (or scrolls the panel when there is none), confirm warps or opens, LB/RB scroll the panel, the triggers zoom the tree and B closes them; beside the game Back hands them the highlight and Back or B gives the keys back to the story (Start still pauses; the keyboard's Tab still closes them there, and its arrows and Enter work over the screen). The file browser: the highlight walks the whole folder, scrolling the list to keep its row in view, and stays on a row when LB/RB page; confirm on the path row does nothing with a controller (the keyboard types a path there, and the arrows or Escape leave it); a folder opened with the keys puts the highlight on its first row. Football's nine plays by position: top / bottom / left / right face buttons = the edges' middles, LT/RT the top corners, LB/RB the bottom corners, R3 the centre (the keyboard's number pad matches the field). The word grid (Options' Controller page, Word Grid Controls): Hold (the default), confirm held lays a finger on the highlighted cell, the D-pad or stick (eight ways, two D-pad buttons for a diagonal) drags it a cell at a time, and letting go lifts it; Tap, the arrows move a highlighted cell, confirm adds it to the word and the left button lets the word go. New Rules' Sequences (its number keys 1-6 round the ring): the D-pad or stick moves a highlight round the keys and confirm presses the highlighted one; before the first move, and while a bubble such as "Press OK to start" shows, confirm is OK. The other translated minigames need no more than confirm, the D-pad, the stick and the left button (the arena's right soft key). A name entry with nothing typed takes its default name. Sound's Vibration rumbles a connected controller (with no phone vibrator, the switch is on the Controller page) |
| (nothing to press) | The automatic checkpoint is also written every 60 s of play and once when the window loses focus, as the app's `SHSEngine::onTick` / `onExit` do. One that falls due while a minigame plays (the arena's included) waits for the game to end, since a save stalls a frame (109 ms on the g54; owner, 2026-11-16) |

## Content library contract

### Episode archives

Episode selection, folder imports, drag-and-drop and CLI `--episodes` accept
loose EXPs and ZIP/RAR collections. Subfolders are scanned for EXPs and the
selected game's catalog. macOS metadata and unrelated files are ignored.
Imported episodes/catalogs persist independently of the source archive.
The existing batch validation, content deduplication and save preservation
apply to every input form; a failed batch does not partially publish episodes.

An episode archive's paths are never used as output paths (Bulk Import unpacks to a
staging folder at its members' own paths, checked first). Selected members reject parent
traversal, absolute/drive paths, links, duplicate normalized names, encryption
and oversized data. Limits: 10,000 entries; 64 MiB an EXP; 2 GiB of unpacked data in all, not
counting add-ons; an add-on up to 8 GiB, and an archive's large add-ons 32 GiB together. Catalogs retain their own smaller limit. RAR streams stage
selected members to numbered temporary files, cleaned on success or failure.
RAR's total includes ignored members because a solid decoder may unpack them.

RAR4/RAR5 decoding uses libarchive via ctypes, without external commands or a
network request at import time. macOS/iOS use `/usr/lib/libarchive.2.dylib`;
Windows/Linux downloads bundle the pinned decoder built by `tools/build_rar.py`.
Source users on Windows can run that helper with CMake and a C compiler;
Linux can use its system libarchive. Unsupported variants (including RAR4
solid archives in Apple's decoder), encrypted or incomplete multipart inputs
report decoder errors; extract those to EXP/ZIP first. Archive checksum
enforcement follows the platform decoder: Apple's tested system library did
not reject a stored-member CRC mismatch. Every imported EXP still receives
the same full structural/script validation as a loose EXP. Do not interpret
content hashes as proof that a source archive was undamaged.

### Layout

```text
library/
  library.json
  content/<package SHA-256>.apk  # or .ipa
  content/<EXP SHA-256>.exp       # external episodes and extracted Football Star
  saves/<EXP SHA-256>.shs-save.json
```

Android manifests have `format: "shs-content-library"`, `version: 1`, and
`profile: "shs-android-1.0.9"`. `apk` contains `file`, `sha256`, and
`native_sha256`. IPA manifests use `version: 2`, `profile: "shs-ios-assets-v1"`,
and `ipa` containing `file`, `sha256`, and informational `app` plist metadata.
They do not contain an `apk` record or require a native executable hash.
With optional APK music, an IPA library uses version 3 and a separate
`music_apk` record (`file`, `sha256`, `native_sha256`). Only the ten verified
iOS download IDs absent from the IPA can resolve through this supplemental
archive. All required tracks are validated before publishing the new manifest.
Each `episodes` entry contains:

| Field | Type / meaning |
| --- | --- |
| `id`, `sha256` | Identical lowercase 64-digit SHA-256 of the complete EXP bytes |
| `name` | Original basename, for display/selection |
| `pack_id`, `episode_id` | Unsigned metadata words |
| `titles` | Five UTF-8 localized metadata strings, in archive order |
| `scripts` | Sorted exact resource IDs containing KiWi programs |
| Exactly one of `file`, `apk_member`, `ipa_member` | Copied EXP path or member inside the matching base package |

Duplicate EXP bytes produce one entry, even when supplied under different
names or also present inside the package. Metadata IDs alone are not unique content
identities. All filesystem paths in the manifest are relative, content-derived
paths, so the entire library can be moved to another directory or computer.

The optional manifest field `episode_catalog` retains original English category
metadata imported from a user's `shs_options.sav` or CoD's `cod_options.sav`.
It supplies season, volume and story group headers without changing EXP
identities or saves. Folder/EXP imports
discover this optional sidecar; users can also add it through the episode
picker. The native envelope, normalized metadata schema, matching and fallback
rules are in [EPISODE_CATALOG.md](EPISODE_CATALOG.md).

The optional manifest field `store` (CoD libraries only; this fork) points at
`content/<sha256>.json`, the products of Cause of Death 1.4.7's store listing
(`Documents/mtxprods`) imported the same way. The device's user record in that
file is never kept. The format and the kept schema are in
[COD_STORE.md](COD_STORE.md).

Import validates a private copy of the APK or IPA, decodes all imported EXP payloads,
and parses their KiWi programs before publishing the library by directory
rename. A failed import leaves no partially initialized destination. Archive
paths are never used as output paths. Import checks duplicate member names. Android import
rejects an unknown native profile; its supported member is `lib/armeabi/libshs09.so`, with
SHA-256:

```text
b17aa4c71bc46666d414cafae6fac92bbcd755f3dcccd73975cf05f4a119665b
```

IPA import instead checks its bundle identifier, app root, and the required UI
asset contract described in [IPA.md](IPA.md#identification-and-compatibility).
It accepts compatible assets independently of the package's version number.

The complete APK/IPA hash is checked when opening the library; the selected EXP hash
is checked when opening its episode. The native-library hash identifies the
Android engine profile, whereas the **profile and complete package/EXP hashes**
identify save content compatibility. A differently repacked package may import
but has a different save identity. IPA saves use `ipa_sha256` in place of
`apk_sha256`; the JSON save version does not change.
The optional music APK is hash-checked on open but excluded from save identity:
adding audio does not alter the story, layout or fonts, and old IPA saves remain
compatible. Its addition does not rewrite any manual or automatic save files.

`import_game`/`shs-tool import --hd-ipa` optionally accepts the iOS HD
(iPad) build's own `.ipa` alongside the required Android APK. It is never
required. When present, the manifest gains an `hd_ipa` field shaped like
`apk` (`file`, `sha256`, `executable_sha256`), validated the same way on
every open. The supported executable is
`Payload/Surviving_HS.app/Surviving_HS` from the SHS HD (iPad) 1.4.38
build, with SHA-256:

```text
327cf59ddb8efd704795099d5b5e9a04ceec51f6c084bf7d0962e78e3ae7e875
```

`ContentLibrary.hd_asset(resource_id)`/`EpisodeResources.hd_asset(...)`
return the HD ipa's raw bytes for a resource id, or `None` if no HD ipa was
imported or the id isn't eligible -- every caller must keep working from
the Android original alone. Two disjoint id ranges are eligible, per
`content.HD_ASSET_MAP`/`HD_SHARED_CONTENT_RANGE`:

- **`HD_SHARED_CONTENT_RANGE` (1000 <= id < 25000):** per-scene content
  (backgrounds/portraits) ships at the *same* numeric id on both
  platforms. Trusted directly by id, without a per-asset check: sampling
  667 ids that exist in both banks found 606 genuine HD upgrades of the
  identical asset (confirmed by rendering and comparing, not just size),
  every mismatch found was a low chrome/icon id well outside this range,
  and every Android base id inside it decodes as an image (KiWi bytecode
  programs start at 25000, confirmed by their `kiwi` header -- never
  substituted, or a script load would run the wrong dialect entirely).
- **`HD_ASSET_MAP` (below 1000):** a small, individually-verified table
  for the handful of chrome ids HD numbers or formats differently --
  currently just the dialogue/choice/character-picker portrait mask
  (Android id 268 -> HD id 311, confirmed identical shape at a clean
  native 2x resolution). Never extended by id alone; low ids can
  coincidentally collide with unrelated HD content (id 10 is a menu
  button on Android, an unrelated loading-screen collage on HD).

`ContentLibrary.read_asset`/`EpisodeResources.read_asset` (used by every
`<26000` asset load, not a separate opt-in call) transparently prefer
`hd_asset()`'s result when it returns something, so this upgrade reaches
every background/portrait/mask consumer without per-call-site changes. See
the owner's old findings log, "HD chrome assets may be directly usable after all"
and "53% ... questioned and checked properly" for how this was verified.
Audited live across the real 195-episode HD library: HD background
coverage went from 53% to 100% of episodes with an HD ipa imported (1315
vs 202 unique HD backgrounds found, 5956 vs 2926 unique HD portraits),
zero decode errors either way.

The runtime's strict EXP reader follows [SCHEMA.md](SCHEMA.md): BE outer
fields, the LE LZMA wrapper, aliases, and five UTF-8 titles. It rejects partial
overlap, duplicate IDs, unknown flag bits, inconsistent sizes, unsupported
compression properties, and oversized records/members (64 MiB). These checks
are a supported-input policy; the native reader is less defensive and, for
example, ignores compression flag bits other than bit 0. Native grouped
fallback and EXPD variants remain unsupported.

### HD art for standard episodes (this fork)

A standard (non-HD) SHS episode can draw HD pictures where another
episode's HD release has the same picture: the library's **twin store**
(`hd_twins/` in the library: `index.json` and `pack.bin`) maps a standard
picture's fingerprint to its HD twin's bytes. `hd_art` in `player.json`
(or `SHS_HD_ART`) picks the mode: `off`; `twins` (twinned pictures only);
or `fill`, the default (twins, and every other standard picture drawn at 2x
so the episode keeps HD's density). `hd_twins/coverage.json` records how much
of each standard episode has a twin. An episode whose counted pictures are
all HD loses the picker's **SD** mark.

The store holds extracted art, so it is never shipped. It is built on the
player's machine from **SHS's shipped twin map**
(`packages/shs/src/exp_runtime/shs/hd_twin_map.py`), which contains no art:
- each standard picture's fingerprint and size, with its HD twin's
  fingerprint, and for a few an **effect** (`hd_effects.py`): the HD picture
  is recreated to match a standard picture that looks different on purpose.
  `E` makes a greyscale scene (34_Andy_Cannelloni_PI's noir) from the HD
  colour picture through the standard picture's own colour-to-grey mix, with
  a local levels fit's lighting; `Ecolour` does the same for a colour-graded
  one (Magic School's blue cave); `F` colours E's grey by the standard
  picture's tint (a green hallway); `('M', n)` is a horizontal motion blur;
  `MIRROR` flips a portrait a standard episode ships mirrored;
- per standard episode, the resource ids its coverage counts.

**The build** (`hd_twins.build_from_map`):
- **When:** during the picker's preparation (the "Updating HD Art" card: once
  after an update, a few minutes on a phone), for any SHS library with HD
  episodes whose store did not come from the shipped map's `VERSION`. A
  library imported by an earlier version gets it on its next open; nothing is
  re-imported.
- **Episodes imported later** (owner, 2026-11-25): the store records the
  standard and HD episodes it has searched (`source.json` `episodes`). One
  imported since is searched on its own (`hd_twins.new_episodes`): the twins,
  effect pictures and SD Portraits' originals it makes possible are added
  without emptying the store, and the rest of the library is read only for
  an effect's other half. A store built before the list was kept takes the
  library's episodes as searched.
- **How:** a new `VERSION` empties the store first, so a pair the new map
  drops or moves leaves every player's store too. It then searches the
  library's own episodes for each HD fingerprint (HD episodes first), copies
  what it finds, and counts coverage from what was actually built. An entry
  with an effect also needs the player's own copy of the standard picture,
  which the effect is fitted to; without it the entry is left out (nothing in
  that library shows it). A picture the player's files cannot supply stays
  standard, and the episode keeps its SD mark.
- **Time:** on the owner's 284-episode library it found all 1,795 twins in
  about 45 seconds. The 2026-11 map on a 491-episode library: 74 s on the PC,
  480 s on a Moto g54 (2026-11-25). The card stays up meanwhile: run behind
  the menus, its pure-Python effect fitting would stall a story's frames and
  the emptied store would swap art mid-scene.

**Making the map.** The map comes from a library that holds both the standard
and HD copies of the stories. Since the 2026-11 art audit (every SHS episode
walked through its branches, every pair checked by eye with the owner) the
store is written from that audit's reviewed list of pairs:
1. `tools/write_hd_twins.py --library LIBRARY --pairs audit_pairs.json
   --source REFERENCE_LIBRARY` writes the store (the list holds fingerprints
   only and lives with the art catalogue, outside the project; `--source`
   supplies the standard copies the owner's library lacks).
2. `tools/export_hd_twin_map.py --library LIBRARY` writes the map, counts
   that library's coverage and marks its store as built from the new map, so
   the app does not rebuild the owner's store from its own files alone.

The earlier tools (`build_hd_twins.py`, `extend_hd_twins.py`,
`build_hd_coverage.py`) still pair stories automatically, for a library the
list does not cover. Rerun the export after changing that library's store;
the new `VERSION` makes every library rebuild once.

**SD Portraits** (Options › Look; SHS only; owner, 2026-11-25) draws
portraits in their standard originals: **Off** (the default), **Everywhere**,
or **Redesigns Only** (the 54 pairs the HD release redesigned, such as Magic
School's red-haired player or Madame Fortuna). Backgrounds are never affected.
An original is drawn at twice its size, as `fill` draws a standard picture,
so the ring and layout stay the same.

- A standard episode keeps its own portrait instead of the HD twin.
- An HD episode needs the original from elsewhere. The map's `SD_OF` names
  it for each HD portrait, and `SD_OF_EPISODE` an episode's own where its
  story's standard release shows a different one (one HD picture can be Viv
  in one story and Patchouli in another; a different look never falls back
  to the shared one). The originals are kept in `sd_portraits/` beside the
  twin store, gathered in the same build from the library's standard episodes
  and the SD Portraits add-on (`shssd`, [ADDONS.md](ADDONS.md)); the build
  runs again when the map's `VERSION` or the add-on's revision changes.
- A shared-bank portrait is drawn from Android's bank by its id
  (`BANK_PORTRAITS`); no bank portrait's pair is a redesign.
- A portrait whose original the player has nowhere stays HD.

**SD Background Tints** (Options › Look; SHS, offered only with the
`shssd` add-on; owner, 2026-11-25) shows an HD episode's scenes tinted as its
story's standard release showed them: 34_Andy_Cannelloni_PI's noir scenes and
green hallway, 38_The_Prince_Plot_Part_2's noir. The map's
`TINTS_OF_EPISODE` lists them per HD episode and resource, matched to the
standard release scene by scene, so the same HD picture in another story
(The Break Up, Big Man On Campus...) stays as it is. The tinted picture is
the twin store's recreated one (`hd_effects`), fitted from the standard
picture the add-on carries (`EpisodeResources._sd_tint`).

### Story Corrections (this fork)

**Story Corrections** (Options › Reading; On; ROADMAP 3.61) shows the original SHS and Cause of Death stories with
their slips fixed: typos, punctuation, casing, names and story details, from a by-hand read of every story (the
approved sets and their rules are kept outside the repository). The fixes ship as
`story_corrections_data.py`, written by `tools/export_story_corrections.py`: for each corrected line, a digest of its
exact script text and its edits, and the episodes (by original file name, `episode_split.table_name`) it belongs to.
No story text is in the repository. The export checks every edit against both libraries and stops on any line no
script has. The add-on games read so far ('07, '08, New Rules, X360, '11, Surviving Hollywood and both Claire
Hart games), and Football Star and Battle of the Schools, which the first read missed, are covered the same way, by
their packs' episodes (the export's `SHS_ADDON_PACKS`, `COD_ADDON_PACKS`); a line exactly the same as a corrected original's takes that fix
there too. An episode made in the Creator can carry its own fixes (resource 11, `episode_corrections`; [SCHEMA.md](SCHEMA.md)),
joined to the table at each start (`Session._set_corrections`). A correction can also take a line out: Claire Hart's
store sign-offs, whose fixed text is empty. The line then counts as read and the story goes straight on; with Story
Corrections off it shows as written.

- The fixes apply only to what is shown: `EngineState.substitute(display=True)` corrects a line before names go in,
  so scripts, comparisons, the read marks and saves keep the native text. A thought or an emphasised line is matched
  by its script text inside the brackets or backticks the engine adds (`story_corrections.correct`). A
  line the script builds from listed parts (a format filled in by service 0 or 22, "...out of 100 Points...", or a
  quiz question joined to its answer by service 25) keeps the script's text in the VM, and is remembered with its
  corrected twin, which is what's shown (`EngineState._remember_made`, not saved); a listed line kept under a
  name by service 46 and shown through its `$TOKEN` takes its fix when the token goes in (`EngineState._twin`). The texts shown as the script has
  them, a word game's banner, prompt and word lists and service 33's message page, take their fixes too
  (`EngineState.shown_raw`). Not while a DSiWare translation is shown.
- A save keeps the line as shown; `shown_forms`, `raw_forms` and the title card's check accept the corrected and the
  native form, so a save made either way loads either way. The switch takes effect from the next line.
- Player switches (`SWITCHES`, same switch): service 74 calls skipped or redirected by episode, script and call
  position, or a switch made when a given line shows, where a story made the wrong character the player.
- Flipped portraits (`FLIPPED_PORTRAITS`, same switch; SHS): pictures drawn facing the other way from the rest of the
  cast (Magic School's familiars, Ben's light-shirt set, Jeasyxs, the Pig, Kenji, Lisa, the shared badger, Captain Lisa,
  Piratica) are drawn mirrored wherever they show, so they face the centre (`EpisodeResources._facing`). Each is known
  by its fingerprint: the HD picture, the standard one, or the standard picture SD Portraits draws at twice its size in
  an HD picture's place (`_shown_from`), so a standard picture that faces the centre already (Ben's, the familiars')
  stays as drawn. Grey-bubble portraits are never mirrored by the player, so none is listed.
- Swapped portraits (`PORTRAIT_SWAPS`, same switch; SHS HD): Magic School 2's Brian and Pietro, whom HD drew in each
  other's looks, are drawn in their own (`EpisodeResources._swapped`; owner 2026-12-16: a fix, so no add-on is needed).
- **Restore SD Scenes** (Options › Reading; SHS only; On for now, owner 2026-12-16) brings back what the HD release
  changed in a few episodes. It is offered only with the SD Portraits add-on at `SD_SCENES_REVISION` (4) or later
  (`sd_scenes_ready`), so no episode is half restored:
  - pictures (`SD_SCENES`, `EpisodeResources._sd_scene`): a standard picture by fingerprint (its HD version where the
    twin store has one, else the original from the SD Portraits store, drawn at twice its size) or another of the
    episode's resources (The Floating Isle's night). Each entry checks the HD picture's fingerprint, so another build of
    the episode is left alone.
  - cut scenes (`CUT_SCENES`): The Storm, Part 1's crash and its grade-A memory scene with Nick, and The New Girl's two
    lines on meeting $ZOE. `EpisodeResources.program` plays the HD script rebuilt with the standard release's lines,
    which the add-on carries (built by `tools/build_sd_addon.py`; the project holds only fingerprints), and
    `_cut_scene_resource` reads the sound the crash plays from it (`CUT_SCENE_RESOURCES`). The Storm's is the standard
    script whole, its pictures and sounds renumbered to the HD episode's (the build checks it is the HD script up to the
    cut); The New Girl's is the HD script with the standard lines played from its end, so nothing else moves. A save
    keeps the script it was made with (`script_as_saved`): the switch reaches a script from its next start. The
    static passes (read counts, the tree) see the shipped scripts, so the restored lines are read without counting.
    April Fools' free Easter story is not restored: it is the standard Easter Egg Hunt episode.
- Translations (the add-on games) take their fixes through the same layer, keyed by their own episodes, and their
  episodes are left as built, so the switch can always show the original wording.

### Authored answer marks (this fork)

**Choice Hints** shows authored right/wrong (better/worse) marks over its preview's guess for the answers they name, and
runs no preview when every enabled answer is named (`choice_hints.authored_marks`). A translated game's add-on carries
its own in its manifest's `choice_marks` (ROADMAP 3.44; [ADDONS.md](ADDONS.md)). The original SHS and Cause of Death
episodes' (ROADMAP 3.77) ship as `choice_marks_data.py`, written by `tools/export_choice_marks.py` from the approved
marks kept outside the repository: a question is found by the episode's original file name (`episode_split.table_name`;
HD and SD copies apart), the script and the pc asking it, and each answer by a digest of its own words
(`choice_marks.digest`: emphasis marks, the games' quote characters, case and spaces folded), the script's
(`native_options`) or as shown. So shuffled timed answers and menus whose answers come and go keep their marks, a
question asked again elsewhere with another right answer has its own, and the marks hold with Story Corrections off and
in a DSiWare language (where a correction changed an answer, the data has both forms). A `none` mark leaves an answer
uncoloured, over the preview and an add-on's own marks, where the right answer depends on earlier picks (Spud the Stud's
activities, both versions). No story text: digests only.

### Frame-time log (this fork)

Set `SHSHD_FRAME_LOG` to a file path before launching to record one CSV line per application frame
(`frame_log.py`): the frame interval and wall time, and within the render the time spent fitting the canvas to
the window (`present`), the background and the art beside the frame (`backdrop`), the side panels and the display
flip, then the tick and event handling, with the screen, menu stage and pending story action. Drawing is the
render less those parts. Without the variable nothing is timed or written. The 2026-10-21 measurements and what
is still slow are in CHANGELOG.md ("Smoother menus").

### Safety net and log (this fork)

`safety.py`. Each host makes its calls into the app (one input, the tick, the drawing) through `Application.guarded`, so an
error of a type no narrower handler lists becomes a message, or stops the story on "Playback paused". Rules:

- An error of the app's own (`ERRORS`) shows its words; anything else shows a plain sentence, its traceback in the log.
- A story stopped in a step (not in its drawing) is marked `session.broken`: `MenuState.checkpoint` and the autosave leave
  its last save alone. Main Menu lets a stopped story go, so Continue reads the save afresh.
- A tick or drawing that fails `RESCUE_AFTER` frames in a row gives way to the game chooser, and after `CLOSE_AFTER` the
  error goes on and the app ends, logged. Inputs never count: a player may tap a bad row at will.
- The iOS self-test sets `raise_errors`. The test channel's `state` has `caught`, the number of errors caught so far.
- `shshd-runtime.log` is in the data folder (iOS: Documents): warnings and errors, 2 MB, the one before kept as
  `.log.old`. It can name episodes and files. Only Report a Problem sends any of it, its end, when the player presses Send.

Keep catching known errors where they happen: the net is for what was missed, and it ends the player's step.

## Report a Problem

`desktop_report.ReportPage` is the app's own page (`Application.open_report`), never a game's look, so it opens when the look or
the story is what broke. It takes every event while it is open; what is under it stays paused. It opens from a story's pause menu,
"Playback paused", a game's Help & About and the game chooser's Options.

`problem_report.build` makes the report; a part that can't be read is left out. What goes, only on Send:

- the comment and a picture of the screen (a tap leaves the picture out);
- the player's name or Discord name, if they give one: typed once, kept in `settings.json` (`report_name`) and cleared by the game
  chooser's Reset Settings. In the report it is the story's `from`;
- the app's version, the device's model and system, the game, the options changed and the add-ons, each with its file's id;
- the story, its version, its file's id (the first 16 characters of its SHA-256, which names the exact build), whether the
  project has that file, the scene and step, its error, and the last 8 lines shown;
- sent from the menus, all of that for the story left last, if one was, as `last_episode` and `last_screen`: the report is then
  named after the game, not that story;
- what the story shows: the character, expression, background, music and mini-game by their numbers, and which of its names
  are its own and which were typed (how long a typed one is, never the name);
- the memory the app uses, the free space, and how long the app has been open;
- the end of the log (40,000 characters);
- a save of the story (`report_save.py`), 20 to 45 KB gzipped, in the app's own format.

The save is the story as it stands. One that stopped halfway through a step can't be saved, so Undo's latest save goes, else the
autosave, else the one Save Progress kept; the report says which. Each name the player typed becomes a stand-in of the same length
("Pat" is "Aaa") in every text and in the machine's memory, so the save still loads: gunzip it and give it to `Session.load`
with the same build of the episode.

"Playback paused", and the page of a step the build can't play, offer **Report This Problem** themselves (`Desktop.stuck`), also
with Enter or a controller's confirm. Once a report about it is on its way, the button says so instead.

The log, the errors and the crash record are cleaned first (`problem_report.scrubbed`). Of a path only the file's own name stays,
or its part from `exp_runtime` on: any folder can be named after a person. The computer's account and name, network addresses and
emails are taken out, and names the player typed become their keys (`$USR`). The comment goes as written, a file's own name
stays, and a picture can show a typed name.

`Outbox` keeps a report as a file (`reports/` in the data folder) until the relay takes it. One that can't go is tried again at
the next start: at most 5, for 30 days. `REPORT_ADDRESS` is the relay's address (tools/report_relay); while it is `None` the page
saves a copy (a zip beside the backups) instead. The app never holds a key. Tests and scripted runs set settings.json's hidden
`report_address` to a stand-in, or `""` to send nowhere. On iOS Swift sends it (`report_request`, `report_result`).

**After a crash or a freeze** (`crash_watch.py`, 2026-12-28) the next start offers a report: "SHSHD Runtime stopped responding last
time, in ...", **No Thanks** or **Report It**.

- `last-run.json` in the data folder says a run is going, and where the player is; a usual close takes it away. On a phone or an
  iPad it says "away" while another app is in front, so the system closing the app there is never asked about.
- `last-crash.txt` is `faulthandler`'s: every thread's place as the process died, or once no frame came for 10 seconds. A C thread
  writes the second, so it works with the whole of Python stuck. An app that goes on afterwards only logs it.
- Nothing is asked after a restart, a new sign-in (Windows) or an update of the app, nor when Android says the player closed it
  (`ApplicationExitInfo`, Android 11 on), unless the app stood still first.
- The report has the last place, the crash record at the head of the log and the newer of Undo's latest save and the autosave, no
  picture. `stopped.json` keeps the question until it is answered, two weeks at most; No Thanks drops that crash, and it is not asked about again.
- To try it: the test channel's `poke crash` and `poke freeze`.

**Reading them** (the maintainer's computer only): `tools/open_report.py list` puts reports of one bug together, by the function
the app stopped in; `show NUMBER` tells one; `open NUMBER` plays it from its save, in the report's own build of the episode and
with the player's options, on a scratch copy of a library that has its own data folder and sends nothing. The build comes from the
library, the files sent with the report, the pack it was split from, or `tools/known_files.py`'s index; an add-on the story needs
comes from the index too.

**The episode's file** (ROADMAP 3.88, owner 2026-12-28). In a story the project doesn't have, Send leads to a question first:
**Include Episode** or **Send Without**, with the size.

- *Known* is exact: a library's record is named by its file's SHA-256, and `known_files_data.py` holds the first eight bytes of
  the digest of every episode and add-on the maintainer has (`known_files.known`). An episode split on the device counts as the
  pack it came from. `tools/known_files.py` makes the list (`scan`, `write`) and finds the file a report names (`find`). Run
  it again before each release, after the zips are made: a build it hasn't seen is only asked about, never refused. `write` says
  how many files are new and stops where any are gone (an index left out).
- An episode goes up to 50 MB. Add-ons it declares that aren't known go with it, up to 50 MB together and four of them. One
  past the limit stays behind, and the question and the report say so. Known add-ons never go: the report has their revisions.
- The report goes first, so a slow upload never holds it up. The files wait as copies in `reports/files/REPORT-SHA256.exp`, and
  follow once it is taken, now or at a later start (`Outbox`). The relay takes only a file an accepted report named, at that
  size, and streams it into a release of the private repository, where the issue links it.

### Names, options and their files (this fork, 2026-12-28)

- `player.json` and `settings.json` are read entry by entry. What can't be kept is left out (`menu.kept_names`, `kept_store`,
  `kept_tables`; `PLAYER_FILE_CHECKS` for the options), counted in `warning`, and the file is copied to `.corrupt` first. The
  same functions check what Sync and Restore bring, and what `persist` writes, so the app never writes what it can't read.
- A `version` above 1 is read as far as it's known and copied to `.newer`.
- Stored keys needn't start with `$` (Secret in the Shadows' journal, `Love Machine`): only their length is limited. A line its
  names would make longer than `engine.MAX_TEXT` raises `VMError`.
- `Application.apply_every_option` carries every option to the open library and a story left for the main menu. A new option the
  library reads needs its `apply_` method in `Application.APPLIED`; a test compares it with what `open_library` sets.
- `HdShell.keep` saves an option or puts the old value back. The start windows' answers (sound, usage sharing) hold without it.

### One copy at a time (this fork, 2026-12-28)

`single_copy.py`, desktop only (`application.main`). The running copy holds a system lock on `shshd-runtime.lock` in its data
folder; a second one waits up to 3 seconds (the first may be closing), then shows a system message box and ends without
opening anything. The system drops the lock when a copy ends, a crash included. Copies with their own data folders (the Sync
test's two players) don't meet, `--smoke-test` and the Creator's previews don't ask, and a folder that can't be locked never
keeps the app shut.

### Saves that must load again (this fork, 2026-12-28)

- `MenuState.checkpoint` loads a new autosave back before it replaces the last one (`Session.save_fault`: a copy that writes
  nothing). One that would be refused is kept beside it as `.corrupt`, logged, and the last save stays; `save_refused` has what the player is told, as the
  story or the app is left (2026-12-29). A phone's autosave each minute skips it (`check=False`: a stalled frame there, about
  10 ms on a PC).
- **An autosave that can't be loaded** is set aside, and the story opens from the newest other copy that can
  (`MenuState.spare_session`: the save slots, the Undo chain, the Decision Tree's scenes), saying which (2026-12-29).
- A saved dialogue page whose end differs from today's layout is laid out again from its read offset, in every game. It used
  to be refused where no Story UI skin existed. Speaker name fonts are still checked strictly.
- Packed saves (the tree's scenes, Undo's, replays') are read by `read_packed_save`, which turns every kind of damage into
  `SaveError`. A damaged tree file becomes `<name>.corrupt`.
- **A file that can't be read just now is not a damaged one** (`reading.read_patiently`: tried for half a second; another program
  holds it, its drive is offline). `player.json`, a save and a story's tree raise `FileInUse`: the game isn't opened (back to the
  game chooser), or Continue says so, and nothing is written over the file or set aside. `settings.json`: the defaults for that
  run, never written (audit WIP-1 to WIP-4).
- **What an app ended partway left undone is finished at the next open** (`moves.finish`, also after each of a library's jobs):
  the saves of an updated copy still under the copies it `carries`, and Split Packs, which notes what goes where in
  `split-pending.json` before the library changes. A story whose save another program still holds isn't begun again, and a save
  that finds the new copy with one of its own goes to the library's `set_aside` folder rather than away.
- **The autosave is always dated after the Save Progress slot** (`menu.keep_newest`): Continue opens the later of the two, and a
  clock set back made it the older game. `library.json` is forced to disk before it takes the old one's place
  (`content.write_manifest`).
- **A save starts with `saved_at`** (`runtime.next_stamp`): Continue opens the later of an episode's two saves by it, and by
  the files' dates only where one has none (a version before v1.3.0's, which passes over the key).
- **A folder is a library only with its `library.json`** (`content.has_library`): what Delete Library had to leave is imported into
  (`import_game(leftovers=True)`, the app's own folders only). A `launcher.json` entry with no library there gives way to one at
  the usual place in the data folder (`launcher.default_library`), and stays for a drive that is away.
- `ended: true` (an optional top-level key, only at the end of a story that never loaded a second script) lets
  `episode_ended`, `resume_path` and `has_saved_game` tell such an end from a first script that halted before any input.
  Without the key, a `finished` save that has a History counts as ended. v1.2.2 ignores it. `ended_saves.json`'s entries end
  with `ENDED_RULE`; a "not ended" from an older rule is worked out again.
- `Application.saves_on_leaving` is what the phone hosts ask before saving as the app is left: not a story held behind the
  main menu while a job or Sync runs.
- One step of a story may make `MOST_TREE_CALLS` (250) story tree calls; Football Star's busiest script holds 123.

### What imported content may reach (this fork)

Episodes, add-ons and archives can come from anyone, so nothing in them may name a place on the player's device:

- **Links** (services 100, 116, 117, an add-on's help pages) go through `game_links.web_page` before the system's opener,
  which on Windows would start a program from its path. Only `http(s)://` addresses, and App Store links as their web page,
  come back from it; anything else shows Connection Error. Call it in any new code that opens a link.
- **Files** are written under names the app makes (hashes, numbers) wherever it can. A bulk import keeps its archive's own
  paths, so `staged_import._member_path` refuses the unsafe ones and `_Extraction.add` checks that each file lands inside the
  stage. Test a new check with a drive name in the middle of the path (`wrap/D:/x.exp`): on Windows it replaces the path.

### Test channel (this fork)

Set `SHSHD_TEST_CHANNEL` to a port before launching to let a script drive the running app (`test_channel.py`; owner,
2026-11-06): one command a line on 127.0.0.1, one JSON reply a line. Commands run on the app's own thread between
frames, as input would, and act on its state rather than the screen: `state` (the screen, the pending story screen with
its text and options, a skip prompt, switches, the undo chain), `continue`, `answer N`, `type TEXT`, `key NAME`,
`back`, `skip`, `undo`, `pause`, `resume`, `set KEY on|off`, `aspect 3:4|2:3|9:16|fit|default` (Display's Aspect Ratio), `resize W H` (a computer's window at that size, as a drag leaves it: with `aspect fit`, any shape, such as 9:20), `game shs|cod` (as the game picker), `import PATH` (Add
Content with a file the app can read; it waits for the import), `window yes|no|ok|LABEL` (a button of the menu's
confirmation or notice, which `state` shows as `window`), `open TITLE` (or an
id prefix; of several imported copies, the newest; `reopen TITLE` continues it from its autosave), `endless GAME [new]` (an Endless mini-game: `word_grid`, `memory`, `reflex`, `jewels`, `diss_practice`, `rhythm`, `dj_fever`, `dance_steps`, `beat_boxing`, `bubbles` or `catch`, docs/MINIGAMES.md 8), `board` (what the open mini-game shows a player, and nothing it hides: its letters, icons, jewels, notes, ring or bubbles, with an Endless run's round and target; `minigame_board.py`), `hold on|off` and `step [MS]` (the app's clock stands still but for each step, so a scripted player's reactions are its own whatever the machine is doing, and a round is over in seconds), `move VERB [N...]` (a move at once, then the board: `press [N]`, the word grid's `cells A B C` or `down`, `over`, `up`, the jewel puzzle's `grab I J`, `to I J`, `let_go`, a bubble's `drop ID CORNER`; tools/endless_players.py plays with them), `replays [GAME [KEY|TEXT]]` (Episode Rounds: how many of each kind; with a game, its rounds, TEXT in the episode's title; with a KEY, plays one and says how long it took, docs/MINIGAMES.md 9), `run-until KIND [SECONDS]` (lines advance until that screen, or the
first stop it can't pass, a skip prompt included), `wait`, `timing on|off` (fps, median, p90, worst frame, and each
frame of 100 ms or more with the command running and what showed after it), `profile on|off [WORD]` (cProfile on the
app's thread; the costliest calls, only those naming WORD if given; `profile off save NAME` writes the whole profile as NAME.prof beside the shots, for `get` and a computer's pstats), `music [seek S [play|set_pos]]` (the mixer's stream; `seek` times moving the loaded cue to S seconds, ms, as Resume does or with set_pos), `layers` (the open story's last frame: the window, the frame, and each layer's size beside the area it fills and whether it has alpha, whether the frame is covered and the UI canvas empty: a layer not its area's size is resampled every frame), `pinch FACTOR [MS] [MOVES]` (not on iOS, which has no pygame; two scripted
fingers on the open story tree, through Android's own pinch, or a stand-in of it on a desktop), `shot NAME [inline]` (with
`inline`, the PNG in the reply), `log [N]` (the app's last log lines), `tap X Y` and `drag X1 Y1 X2 Y2 [MS]` (pointer
events in window pixels, delivered inside the app), `files [PATH]`, `get PATH` and `put PATH BASE64` (the app's data
folder only) and `quit`. Actions wait for a fade or
transition before and after, as a player would; `answer` refuses a row a player couldn't pick rather than hand it to
the game.

For the phone passes (roadmap 3.22, 2026-11-18) it also has `menu` (the pause menu's Main Menu: the story saved and
kept for Resume), `main play|airing|demand|options|help|more` (a main menu button; `back` returns), `episodes [TEXT]` (id, title, pack, episode, revision, category, whether it is built in and whether a
saved game holds it), `addons` (name, title, revision, id), `trophies [TEXT]` (C4, 2026-11-29: the earned
best-score trophies, a bundle's earned chapters, Show Trophies and Bonus Scenes, and in a story this play's earned
chapters, whether a bonus the setting opened plays and the script's bonus tests; `picker` rows carry `trophy` and
`read` (the percentage read the row draws), `state` a chapter menu's `marks`, and at a choice with Show Unseen Counts on,
`unseen`: each picked answer's unseen lines), `poke stop` (the story
breaks at its next step), `poke crash` / `poke freeze [SECONDS]` (the app dies, or stands still), `poke number KEY [VALUE [CHARACTER]]` / `poke word ADDRESS [VALUE]` (read or set a story's
number, SHS/CoD's score being key 2000, or a script data word, '07/'08's counters: a score's ending without playing for
it), `delete ID|TITLE` and `delete-addon NAME|ID` (Data
Management's own Delete for one episode, with its saves, screenshots, previews and Decision Tree, or one add-on; an id
prefix of 6 or more, an exact title, or the one title that contains the text; a story on screen is refused, one kept for
Resume is let go first), `controllers` (what SDL sees, each joystick and whether it is a game controller, and the app's controllers: connected pads, the confirm button, buttons held, and the last key presses handed on, each with its controller button), `memory` (the process's resident memory and its peak by the platform's own count: Windows'
working set, Linux's and Android's VmRSS/VmHWM, iOS's phys_footprint, the figure Jetsam ends an app by; `memory
holders` adds the app's attributes holding the most pictures and bytes, and on Linux and Android resident memory by
kind and the largest mappings), `gc` (live Python objects by type after a full collection, with the story's big
objects counted by name, so a session copy kept by mistake shows; `gc nocollect` only counts; `gc referrers TYPE` the chains of referrers
that keep the first live object of that type), `orient landscape|free` (Android: the app turns to landscape and stays
there while the phone lies flat, or rotation goes back to the user's setting; `orient` alone reports the window's size)
and
`timing off groups` (the frames grouped by what showed and whether a sound started in them; on iOS each group also has
Python's and the host's drawing time). `open` waits for the requested story itself, so opening one from inside another
no longer replies with the old one's screen.

Mini-games run by command too (owner, 2026-11-21). `state` adds `minigame` when one is open: the same report the
Creator's playtests give (`minigame_report.py`: kind, score, time left, phase and `waits_for`); a Claire Hart round
also lists its names (slot, name, object, found), the count, score, multiplier, clock, misclicks and lock, the hint and
each Power-Up's uses left, the markers shown and `view` (zoom and centre). `play press [VALUE]` is the player's press:
the go-ahead or the game's button, a cell for SHS '11's Memory and Reflex, a key code (`nr_arena.KEY_BITS`) or menu pick
on New Rules' arena, football's tap or a play (0-8), the word game's option; `play cells A B C` drags through the word
grid's cells (its report gives the board and width; `play press` taps off the board); `play drag I J I2 J2` is a finger
on the X360 jewel puzzle, down on row I column J (1-8), moved to I2 J2 and lifted once the cursor gets there. `play word`
finds one of the grid's own words on the board, from a cell it may still start from (the game's `find_path`), and
drags through it a cell every 70 ms, so the match, its breaking tiles and the score's rise play as for a finger;
`play word WORD` that word, `play word miss` two neighbours that start no word; a tutorial's fixed board takes it too,
a tutorial page that a tap moves on from wants `play press` (the report's `tutorial` and `tap_page`; `starts` counts
the cells a word may still start from). SHS '11's Memory (a grid's stand-in too) takes `play next`, the word's next
right box, and `play wrong`; the word game `play right` and `play wrong` (an option among its right words, or not;
all 2026-12-10, for profiling; `poke tutorials` makes the story's next grid or '11 game open with its rules pages).
Football's, the word game's and the
grid's report says which they want (added in v1.1.1's full check, 2026-11-22: they were not drivable before). High
School Story's bubble game reports its phase, slide, score, time left, stars and best, and its live bubbles and targets
with `at`, their place in its 768 x 1024 frame pixels: `play press` says yes to its questions and goes on past a slide
or the goals, `play no` says no, and `play drop [ID]` drags a bubble (by default the oldest whose target is open) onto
its own target with the desktop's pointer, as a finger would (2026-12-05). In a round, `play find NAME|SLOT` taps a pixel of that listed object where it shows (the view
centres on it first if it's off screen), `play miss` taps where nothing is, `play hint` taps the hint orb,
`play powerup focus|locator|clairvoyance|time_warp` a Power-Up's segment, `play pick SLOT` a listed name (the Psychic
Locator's choice) and `play continue` the Level Summary's Continue; `pinch` in a round zooms it about its centre. All
are real pointer events through the round's own hit tests, refused while a skip prompt is up or what's asked isn't
there to tap (a name not listed); a spent Power-Up or an unready hint is tapped as a player would, and the round
ignores it (the reply's `minigame` shows nothing changed).

Everything else a player can reach runs by command too (owner, 2026-11-21: the channel should see and drive all of it).
`state`'s `window` is the window on top, whichever drew it: a story's own ("Exit Game?" from a Faceplace link, the
Decision Tree's "Locked", Connection Error), the app's message card ("Added 3 episodes.") and Update Available, the
episode picker's info card and Restore answer, the chooser's Options' question, or the menus' windows; `window` presses
any of them. In a story `state` also gives the pause menu's `page`, a name the game turned down (`input_error`), the look
picker's portraits (`picker`), a dialogue page's `reveal` (its Text Animation, whether it is out, its letters), the toast only
while it shows, and `panels` where an episode has a Decision Tree or
Faceplace wall (beside the game or over the screen, the corner button, the Faceplace alert, the warp lock, the posts).
`panels open|close` opens or closes them as Tab does; `tree` lists the tree's scenes (serial, label, current, which a
warp reaches) and `tree warp SERIAL|LABEL`, `tree rewind` and `tree forward` tap them through the tree's own handling
(`Desktop._tree_target`), the panels open as a player's would be; `wall` lists the posts and `wall link N` taps one's
link (`Desktop._wall_link`). Help & About's list and its text pages read through `rows` (a text page's title, text and
links). `picker` lists the episode picker's rows and tiles and taps a tile, the New Game / Continue popup's buttons, an
info button, Restore or Back; on the chooser's All Episodes (`press All Episodes` there) its rows name their game,
`picker sort reading|release|games|az` sorts them and a tile opens its episode in its game; on Mini-Games (`press Mini-Games`), `press Word Grid` and
the like play a game, and `window Continue` or `window New Run` answers its question. The game chooser (`game chooser`) takes `options`, `rows`, `press` and `window` as the main
menu's Options do, and its Episodes lists `ticks`, `pick` and `act`. Screens outside a story and the HD menus (the
chooser, Setup's Open Library, Bulk Import, the file browser, the menus of a game without HD art) list their buttons with
`buttons` and take `button WORDS` (a browser's `button file NAME` reaches files scrolled out of view); `type` fills their
fields, and `key NAME MS` holds a key.

Sync Devices runs by command too (owner, 2026-11-19: the device passes drove it by taps, screenshots and coordinates):
`sync receive` and `sync send [shs|cod|both] [noepisodes]` open Data Management's Sync Devices where a player reaches it
(the open game's Options over its main menu, or the chooser's) and start Receive, or Send with every switch on and Find
Receiver; `sync devices [SECONDS]` lists the receivers found, `sync choose NAME|N` connects, `sync answer yes|no` answers
the open question (the code, or a whole library), `sync wait [SECONDS]` lasts until the sync ends or asks this device
something, and `sync status` reports the page, the session (status, peer, code, progress), whether a question is open
and the last result's notice; `sync ok` closes that notice, `sync cancel` presses the busy card's Cancel, and `sync stop` leaves Sync. Two copies of the app on one
computer (`SHSHD_SYNC_LOOPBACK=1`, `SHSHD_DEVICE_NAME`, play-sync-test.ps1) sync this way with no window shown.

The main menu's Options and Data Management, and a story's pause menu, run by name too (owner, 2026-11-21: no
screenshot and tap): `options [PAGE]` opens them at a page (in a story, the pause menu's Options: it opens first) (`general`, `display`, `reading`, `sound`, `aids` (also `extras`, the page Play Aids' rows came from), `marks`, `look`, `addons`, `per_game` (the retired Per-Game Settings: opens Add-Ons), `controller`, `data`,
`library`, `episodes`, `progress`, `sync`, or a screen name such as `choice:start_in`); `rows` lists the open page's rows (the pause menu itself too: Resume, Skip Ahead, Undo, Save Progress, Load Progress, History, the journal, Options, Help, Main Menu)
(label, kind, key and value: a switch's on/off, a choice's current value, a pick's tick); `press LABEL` presses one as a
tap does (its label or key: a page opens, a switch flips, a choice opens its page, a pick is chosen, an action runs and
its question shows as `window`); `do ACTION` runs a Data Management action by its key (`verify_library`, `back_up`,
`mark_read`, `delete_game`, `reset_settings`...; a page they open, such as Reset Settings' three choices or Delete
<Game>'s two, takes `press`); `data scope [ACTION]` shows what an action acts on in the open game (its key, title,
episodes, ids, packs, names tables and stores; ROADMAP 3.69); `pick TITLE|ID` ticks or unticks an episode in a tick list (Mark as Finished, Delete, Export, Reset
Decision Tree) and `act` presses its verb button. `set` takes any option directly: a switch, a choice option (passed to
an open story too, as its pause menu does),
`start_in auto|games|shs|cod`, `music_volume|sound_volume 0-100`. `state` names the open game (`game`) and the open
Options page (`page`), and shows a window in words (a game's own windows carry string ids, now resolved; `window` takes
the words); `run-until` stops when the story ends (`ended`); `game` lets go of a story kept for Resume, as the main
menu's switch button does.

**Who can switch it on** (`channel_gate.py`; owner, 2026-12-28). Any program on the device can talk to an open channel,
so it is off for every player, and one test decides for the channel and for `dev-modules` alike. The port is a number
from 1024 to 65535; anything else leaves it off, with a line in the log.

| App | `SHSHD_TEST_CHANNEL` | settings.json's hidden `test_channel` |
| --- | --- | --- |
| Windows, macOS, Linux | yes | no |
| Android, a debug build | yes | yes |
| Android, a release build | no | no |
| iOS | (an app gets no environment from its launch) | yes, in the normal app too |

While it is on, every menu says "Test channel on" in its corner (`Application.channel_note`; a story's screen doesn't,
but pictures of menus carry it) and the log has a warning. The game chooser's Reset Settings takes the key away.

`tools/test_channel.py` is the client. On Android, `--adb SERIAL --enable` writes the variable into the app's
`p4a_env_vars.txt` with `run-as`; an update resets that file. `--adb` forwards the port over USB. On iOS `--ios --enable`
sets the key (kept by the app's own writes) through the app's Documents (File Sharing, with pymobiledevice3), and `--ios`
forwards the port over usbmux. If the settings can't be read it stops and changes nothing; `--fresh` writes new ones,
for an app never opened. `--disable` switches it off on either device, from the app's next start.
`--shot NAME OUT`, `--put LOCAL REMOTE` and `--get REMOTE OUT` move pictures and files through the channel itself.
With the channel switched on by the settings key (a phone or an iPad), the data folder's `dev-modules` (as `exp_runtime/NAME.py`) goes first
on the module path from the next start (`launcher.install_dev_modules`): a module `put` there is tried on a device
without a new build, and `ping` names the folder while it's in use (the log warns too). Without the variable or the key
nothing listens.

A connection whose first line is no command is closed without a word (a web page's request ran the lines of its body).
`cancel`, from any connection, ends the command still running; no wait is longer than an hour. A command whose reply timed
out (5 minutes) before it began is dropped; one already running, such as a long import, goes on. A `hold on` ends with
its connection. Eight connections at once, and a line no longer than the largest `put` (256 MB of file).

## Resource and execution boundaries

| Layer | Responsibility |
| --- | --- |
| `content.py` | Import, profile/content identity, EXP reader, resource banks |
| `decode/bytecode.py` | Lossless KiWi schema decoder |
| `vm.py` | Signed-word execution, memory, calls, branches, suspension |
| `engine.py` | Native host services and persistent game/panel state |
| `runtime.py` | Input callbacks, scene scheduling, timers, save/load |
| `fonts.py` | Original descriptor records, native text metrics, wrapping, color controls |
| `ios_assets.py`, `ios_fonts.py` | Validated IPA UI roles and installed-font rendering/fallback |
| `ui_assets.py` | Native layout records, ARGB/alpha image packs, transforms and masks |
| `atlas.py` | ABGR sprite atlases, signed composites and binary glyph-font records |
| `minigames.py`, `word_grid.py`, `football.py` | Game rules, random streams, input phases, scoring and clocks |
| `dialogue.py` | Native dialogue geometry, name placement and page layout |
| `title_screen.py`, `desktop_title.py` | Episode/week title fonts, layout, entrance animation and input gate |
| `desktop_text.py` | Original atlas drawing for dialogue; font/layout/glyph caches |
| `desktop_dialogue.py` | Original dialogue artwork and portrait composition |
| `desktop.py` | pygame input, presentation, images, and basic audio |
| `audio.py` | Verified Android/iOS music-cue redirects and millisecond start offsets; separate from exact resource lookup |
| `menu.py`, `desktop_menu.py` | Native menu geometry, string/glyph resources, menu UI, local preferences/checkpoints |
| `application.py` | Setup/import, menu navigation, session lifecycle, worker/event loop and exit |

The original script chooses the next instruction. A button submits an option
index; the runtime performs the recovered callback, and the VM executes the
resulting branch. A renderer does not select scene links or interpret nearby
numbers as dialogue.

Native image-bank selection (`FUN_00082bc0`, iOS `0003dd60`) uses the base bank for
resource IDs below 26000 and the selected EXP bank for IDs at least 26000. APK numeric files
live directly under `assets/Assets/`; six native IDs have a `.mp3` suffix,
including image pack 16. The audio subdirectories have explicit
numeric filenames. Font/image/animation atlas filenames in other subdirectories
are separate namespaces, so `images/1.png` never replaces global resource 1.
An absent episode resource does not silently fall back to an unrelated APK ID.
Named Android UI resources are read explicitly with `ContentLibrary.read_ui_asset()`.
IPA numeric files live in `Payload/<app>.app/res_generated/` without suffixes.
Host UI roles use `read_ui_resource()` to select the matching platform assets;
this never remaps script-visible `read_asset()` calls.
Music playback separately applies eleven verified Java sound-engine redirects:
for example, cue 8202 plays APK track 8201 starting at 2800 ms. The requested
ID remains in engine/save state, and generic resource reads stay exact. These
cues use the APK already in the library; no additional download or import is
needed. See [Android music cues](ENGINE_ABI.md#android-music-cues).
Font atlases are read directly from the imported APK, including `.dat` files
that contain PNG data. Neither original font tables nor images ship with the
runtime; no system-font installation is needed for Android dialogue. IPA text
uses its bundled or installed original faces, then the system default if absent.
Its font rendering and missing audio limits are in [IPA.md](IPA.md).

Script loading follows a different path: the selected episode's exact script
IDs take priority, including its scripts in the 25000 range. Playback starts at
25001. Service 10 appends a scheduled script; after HALT the runtime loads the
last scheduled script. Registers and complete stack backing survive that load,
while data and PC/SP/FP reset according to the core VM contract.

<a id="runtime-save-schema-version-13"></a>
<a id="runtime-save-schema-version-14"></a>
<a id="runtime-save-schema-version-15"></a>
<a id="runtime-save-schema-version-17"></a>
<a id="runtime-save-schema-version-18"></a>
<a id="runtime-save-schema-version-23"></a>

<a id="runtime-save-schema-version-24"></a>
<a id="runtime-save-schema-version-25"></a>
<a id="runtime-save-schema-version-26"></a>
<a id="runtime-save-schema"></a>

## Runtime save schema, version 53

This is a new format for the reimplementation. No pickle, object deserialization,
or original executable code is used.

This HD fork and upstream exp-runtime number their saves independently after
the shared version 12. This fork's versions 13–22 add the Decision Tree,
Faceplace, location pan, portrait expression changes, status icons and
tree-free saves; version 23 adds exp-runtime v0.4.1's background pan, Continue
tab expansion and word-grid tile effects (upstream's own versions 17–19), and
its survey receipt; version 24 adds the HD word game's pacing (`WordGame.hd` and
its selection, fly-off, fly-on and score-effect clocks; older saves load with
`hd` false); version 25 adds exp-runtime v0.4.2's dialogue lifecycle (upstream's
own versions 20 and 21, described below in their terms) and drops this fork's
own expression memory it replaces (`engine.last_speaker`/`last_expressions`,
the animation's `expression_committed`, the portraits' `from_asset_id`); the
animation keeps this fork's uncapped `age_ms` for HD's letters and portrait housing. An HD build's saved notice clock may also run past Android's
lifetime, to the HD letters' start plus their own lifetime. Version 26 adds
`engine.notice_mode`, the portrait side (1 or 2) those letters started on, which they keep on later lines; older
saves load with 0, following the current portrait. Version 27 adds exp-runtime v0.6.x's fields (upstream's own versions 22-26, described below in their terms): music and effect playheads (`music_serial`, `music_stop_ms`, `music_playback`, `sound_playback`), the scene-transition state and its random stream, bitmap/widget text history, the choice entrance clock, expression layers and the minigame effects; older saves take their defaults without inventing missing history, and an IPA library's older save reflows its typography. This fork's player does not fill the audio playheads yet (its music is `music_stream.py`'s). The scene transition is the session's: Android SHS's tick boundary, or with an HD bundle (and in CoD) `fade_transition.FadeTransition`, whose fields (`selector`, `phase`, `elapsed_ms`, `result`, `random_state`) are saved; the player only draws it. Version 28 adds each dialogue line's expression request time (`dialogue_animation.expression_ms`: 1 ms in SHS HD and CoD, whose dialog requests the expression on its first tick, issue #2; 1000 ms on Android); older saves take 1000 ms, the time they were made with. Version 29 adds an open portrait picker's slot positions (`character_picker.positions`), which a translated pack may set its own way (the SHS profile's `TRANSLATED_PICKER_LAYOUTS`); older saves take the native slots. Version 30 adds New Rules' minigame arena while it is open (`engine.nr_arena`, `nr_arena.py`) and, for a story running beside a linked segment (New Rules' minigame library), that segment's data (`vm.linked_data`); older saves never had an arena open. Version 31 adds the X360 translations' slot machine (`engine.x360_slot`), 32 the leash game (`x360_leash`), 33 the jewel puzzle (`x360_puzzle`), 34 Diss Practice (`x360_diss`) and 35 a storyboard cutscene (`cutscene`). Version 36 adds SHS '11's Memory and Reflex (`shs11_memory`, `shs11_reflex` and their tutorial flags), and version 37 Memory's `grid`, for one that stands in for a word grid. Version 38 adds the BREW games' catch game (`brew_catch`), 39 the scripts waiting for a nested one to end (the top-level `nested`, service 223), 40 the Monday Planner's Diss Battle (`x360_battle`) and 41 the word grid's part score (`grid_part_score`, `word_grid.part_score`, service 224). An older save never had any of them open. Version 42 gives the leash game its swings and its cast's animation (`x360_leash`: `level_max`, `level_min`, `last_script`, `cast_anim`, `cast_ms`, `cast_from`, `cast_from_ms`, `cast`); an open one in an older save takes its level as both, no script run, the cast idling and not drawn. Version 43 adds story-object pictures (`story_objects_due`, `story_objects`, `story_objects_speaker`, service 225); an older save showed none. Version 44 adds Claire Hart's hidden-object round (`claire_round`), 45 a dialogue page's Text Animation (`dialogue_animation`'s `text_mode`, `wipe_lines`, `wipe_ms`; an older save's page types letter by letter), 47 Secret in the Shadows' story photo (`story_photo_due`, `story_photo`, `story_photo_lines`), and 48-50 that round's source, an add-on's generic options and its refilling Hint ([ENGINE_ABI.md](ENGINE_ABI.md)). Version 51 adds the History page (`history`, below); version 52 the game store (`engine.store`, [the game store](#the-game-store-this-fork)), empty in an older save; version 53 High School Story's bubble game (`engine.hss_bubbles`, [ENGINE_ABI.md](ENGINE_ABI.md)), never open in an older save. The fork keeps the `shs-runtime-save` marker; upstream's
`exp-runtime-save` saves are not accepted, because the same version numbers
describe different fields there. Version-number references below that concern
IPA libraries and survey receipts are upstream's numbering. JSON fields are:

| Field | Contract |
| --- | --- |
| `format`, `version` | `"shs-runtime-save"`, `53` |
| `content` | `profile`, `apk_sha256`, `episode_sha256`; must exactly match loaded content |
| `scene` | Unsigned current script resource ID |
| `script_sha256` | Hash of the losslessly encoded current program |
| `vm` | Full mutable machine state, defined below |
| `nested` | The scripts waiting for a nested one to end (service 223), outermost first: `{scene, script_sha256, vm}` each; empty when none |
| `engine` | All current `EngineState` dataclass fields, including panel, speaker font history, dialogue/title animation, choice builder, random streams and any active mini game |
| `pending` | Null, or `{name, details}` for the suspended screen/service or terminal episode exit |
| `remaining_ms` | Null for no timer; otherwise the remaining active choice time in milliseconds. Zero is still pending; the next positive active tick expires it. The visible circular timer derives from this value. |
| `scene_loads` | Nonnegative number of scheduled script loads |
| `history` | (version 51) The pause menu's History page: up to 100 `[kind, speaker, text]` entries, `kind` `line` or `answer`, all strings, an answer's with its choice's point after (`[scene, "choice", pc, steps]`, as `undo.point` gives it; Rewind from History); an older save's is empty |

The selected game and native `app_version` are derived from the validated
library, not serialized engine fields. CoD service 70 selector 6 reads
`CFBundleVersion` from the retained IPA's `Info.plist` and writes dynamic string
slot 0; that mutable slot is saved normally. Missing native version metadata
keeps the query pending. Older CoD stops at services 70, 94, 96 and 100 resume their
original call and continuation without replaying previous choices or random
draws. Their outgoing portrait is recovered from the saved panel when needed.
These handlers were introduced without changing the version-16 save schema.

SHS stops at 14, 15 and 21 also resume their retained calls. Services 14/21
complete with the verified native zero result. Service 15 presents named
dialogue and retains its complete frame through paging and acknowledgement;
save validation honors its optional negative prefix. Loading an older stop
recovers the outgoing portrait before continuing without replaying earlier
bytecode or random draws. These additions originally retained save version 16.

Version 17 adds `dialogue_animation.continue_ms`, the 0–250 ms visual clock
for the native Continue tab. It stays zero until typing completes, advances
only with active story time and resets on each page. Versions 1–16 remain
readable: an already completed page gets a settled tab; an unfinished page
gets a hidden one. VM state, reading position and input gates are unchanged.

Version 18 adds the grid's selected-tile pop clocks, glint clock and active
fragment bursts. These preserve in-flight effects without drawing new random
values on load. Versions 1–17 retain their board, selection, scores, random
state and VM frame; absent effects start inactive. Native fragment creation
now consumes its recovered random draws, so future generated boards may differ
from older runtime builds after a successful word. Historical omitted draws
are not reconstructed. See [GRID_UI.md](GRID_UI.md#saved-presentation-and-verification).

Version 19 adds `engine.background_pan`: `automatic:bool`, signed-word
`alignment:int`, `start:float[0..1]`, `target:float[0..1]` and
`elapsed_ms:int[0..250]`. The fractions represent horizontal image overflow;
no image pixels or device dimensions are needed to restore the movement.
The native 250 ms linear pan shares the active session clock and freezes with
pause/focus loss. Versions 1–18 start with their previous centered view and
automatic alignment enabled, without replaying dialogue or altering VM state.
Old SHS/CoD stops at service 97 resume only that retained call and continuation.
See [background panning](UI_FIDELITY.md#background-panning). Older runtime builds
cannot read version-19 saves.

Upstream's version 20 (this fork's 25) adds `dialogue_animation.box_grow:bool`. The existing elapsed
clock also drives the native iOS bubble entrance now shared by both games.
Versions 1–19 retain a full-size box for the saved dialogue without changing
its revealed text, portrait/name clocks, pending call or VM. The next new
portrait-speaker entrance uses the recovered 120+200 ms animation.

Upstream's version 21 (also this fork's 25) adds `engine.dialogue_history`, containing the hidden portrait's
`anchor_mode` (0/1/2) and a character-ID map of signed last-expression bytes.
Dialogue details also retain `initial_expression`. The animation adds
`native_lifecycle:bool`, `anchor_mode:int`, nullable `initial_portrait`, integer
`initial_expression`/`expression`, `presentation_ms:int[0..2400]`, and booleans
`visuals_finished`/`housing_clipped`. The presentation clock is independent of
page-local text timing. It controls the one-second expression update and both
art fades; the existing elapsed clock drives bubble and shake completion.

Covered dialogue remains saved while a choice or other temporary panel is
active, without ticking. Explicit panel removal and scene teardown clear the
animation. A new scene clears both expression tables for IDs 0–199 while
retaining the global portrait anchor. Loading validates typed fields, portrait
identity, expression cache, text and progress without executing VM callbacks.
This fork's versions 1–24 remain readable: their current expression stays
visible, their old shake/box timing continues, and no new fade or clipping is
replayed. The next dialogue uses the new lifecycle. Older runtimes cannot read
version 25 or 26.

Version 22 adds:

- `engine.music_serial:int >= 0` and `music_stop_ms:int[0..32767]` for repeated
  music requests and CoD's requested stop duration. Optional `music_playback`
  records the host's actual `asset`, boolean `repeat`, `position_ms >= 0`,
  `fade_ms`, `fade_total` and boolean `finished`. The fade has
  `0 <= fade_ms <= fade_total <= 32767`; a zero remaining fade has zero total.
  Host save/checkpoint operations capture it; a new script cue invalidates
  stale captured playback. Headless and older saves leave it null.
- `engine.sound_playback` lists active effects as `{asset, position_ms}` with
  `asset:int[0..32767]` and nonnegative integer position. Host checkpoints
  capture their playheads; headless and older saves use an empty list. IPA
  pause/menu handoffs retain the snapshot taken before the outgoing fade,
  including effects, with the native whole-second truncation, until audio is
  restored. Backend handles and menu clicks
  never enter the save. Restoring effects does not repeat VM calls.
- `dialogue_animation.expression_effects:bool` and an extended
  `presentation_ms:int[0..3150]` clock for expression 6–9 decorations. Poses
  are derived from the existing portrait identity and expression request.
- Grid `score_effects` (value, first-tile X/Y, 1–400 ms remaining),
  `score_pending`, `score_phase` (0/1/2), `score_target` and `display_score`.
  Score flights, pending points and target sum to the committed game score;
  the script callback does not wait for the displayed counter to catch up.
- Grid `highlight_offsets` maps cell indices to shuffled 0–2999 ms countdown
  offsets. A departing board retains its offsets and round clock. Null means
  an old save has no offset history; it stays fully bright until the next
  board is committed, without inventing historical random draws.
- Grid `tiles` retains each cube's flip, growth/shrink and shine countdowns,
  delays and active flags. Null retains legacy elapsed-time rendering until
  the next board setup. `transition.deferred` distinguishes a pending native
  board generation from an older save that already generated its next board.
- Both adapters' `scene_transition` retain `selector`, `phase` (0 idle, 4 out,
  1 waiting for the next UI, 3 in) and the deferred signed-word `result`.
  CoD also stores `elapsed_ms` and its separate libc `random_state`; SHS's
  nonvisual boundary uses successive ticks. Restoring checks the phase and retained
  result against the pending VM/UI; [CoD](COD.md#native-ui-and-audio-bindings) describes
  durations, callback order and remaining limits.
- Football `touchdown_stars`, up to 50 finite position/velocity, angle/spin,
  delay and opacity/fade records. Creation consumes 450 engine RNG draws;
  ticking and drawing consume none.
- Football `shadow_ms` holds nine retained 440 ms animation clocks, using -1
  before a slot's shadow is first created. Null preserves the older saved
  presentation until its next setup; later deals retain already created clocks.

Versions 1–21 keep their existing VM, random state and committed scores.
Missing effects start empty, an older grid counter starts at its recorded
score, and the current dialogue suppresses decorations whose history was not
saved. No historical random draws or sound cues are replayed. New dialogues
and subsequent minigame actions use the recovered effects. Older runtime
versions cannot read version-22 saves.

Version 23 adds:

- `engine.text_history`: signed-byte `previous_glyph:int[-128..127]`, a
  `labels` map of label names to their incoming signed bytes, and the last
  assigned `footer:string`. Android bitmap text assignments advance the
  global byte; measurement, redraw, glyph reveal and save restoration do not.
  The saved label inputs reproduce first-glyph kerning independently of draw
  order. The footer skips identical assignments, matching native code.
  `RuntimeProcess` carries this history across episodes of the same game;
  explicit restores use the saved history. IPA outline fonts do not use it.
- `engine.dialogue_history.indicators`: up to four retained icon poses with
  `asset_id`, finite `x/y/rotation`, `flash_asset`, finite `flash_scale` and
  `flash_alpha`. These represent the active Android portrait's children,
  including their frozen state after dialogue removal or narration.
- `dialogue_animation.relationship.retained`: null for an ordinary derived
  effect, or the frozen pose list for a suppressed Android SHS indicator.
  Native reattachment cancels child actions before the negative asset request
  leaves those children unchanged. Character 45 and the player clear them;
  SHS/CoD IPA requests clear their own children instead. Restoring validates
  asset IDs, finite bounded poses, count, platform and suppression state.

Versions 1–22 start bitmap history at -1 and hidden indicator history empty:
those saves contain no evidence for the missing earlier updates. Their active
relationship effect continues using its existing descriptor. Migration does
not replay a panel assignment, random draw, sound or VM callback. Older
runtimes cannot read version-23 saves. See the [font/widget follow-up](
UI_FIDELITY.md#bitmap-history-and-reused-portrait-follow-up) for coverage and
the remaining original-app comparison limits.

Version 24 adds `engine.choice_ms`, an integer in `[0,250]`. Ordinary
choice attachment resets it to zero; active ticks advance it independently
of the script's timeout. The menu rejects early answers without a callback
or click sound. IPA drawing fades the panel over this clock; Android draws
it immediately. Pausing freezes both clocks. Versions 1–23 migrate to 250
(an already attached choice), preserving the saved remaining timeout rather
than replaying an entrance. Rendering and restoration never advance time.
Creator playtest `choose` waits out this real gate and checks whether a short
timer has already moved the story on before applying the requested answer.

Version 25 separates expression layers from the dialogue's one-second request
clock. `dialogue_animation.expression_transition` is null before a request,
or contains `previous` and `portrait` descriptors, the requested `expression`,
and `elapsed_ms:int[0..2150]`. Consecutive same-speaker lines retain this state
until their next request; a speaker/side change clears it. Removing the layer
animations settles the track without advancing `presentation_ms` or the VM.
`expression_decorations` stores the overlay `expression` (0 or 6–9), its
`elapsed_ms:int[0..2150]`, and independent `flash_ms:int[0..1300]`. New ordinary
expressions leave these tracks running, and pausing IPA playback settles them.
Versions 1–24 derive only the fade/effect progress already present in their
saved line, preserving VM, random state and last-expression bytes. They do
not reconstruct unknown earlier transitions. Older runtimes cannot read
version-25 saves. See [expression lifecycle](UI_FIDELITY.md#delayed-expressions-and-panel-reuse).

Version 26 reflows older IPA dialogue pages with the original italic emphasis
font's advances and semicolon punctuation. It retains `page_start`, validates
the saved speaker-font banks, and recomputes only `page_end`; VM state, random
state and reveal/expression clocks do not advance. Versions before 15 retain
their existing missing-name-history migration. Current IPA pages and APK
version-10+ pages still require an exact saved end. The schema adds no fields;
the version distinguishes pagination computed with the corrected metrics.
Older runtimes cannot read version-26 saves. See [IPA dialogue](IPA.md#dialogue-text-placement).

The `vm` object contains `pc`, `sp`, `fp`, `a`, `b`, `result`, `data`, `stack`,
`pending`, `steps_executed`, `opcode_counts`, and `recent_pcs`.

- Memory/register words are signed 16-bit integers or JSON null for
  uninitialized storage. Null must not be changed to zero on load.
- `stack` contains **all allocated cells**, including cells above SP. Popped
  values remain addressable by native scripts. `data` includes the mutable
  initialized words and gap cells, not just changes to the original script.
- `vm.pending` is null or `{kind, pc, byte_offset, yield_id, args}`. Its PC is the
  issuing instruction; `vm.pc` is already advanced for a yield or pause and
  remains on the HALT instruction for a halt. Pending argument words remain
  in the stack until the callback completes. Service 91 with a zero wait value
  is an application gate after an already completed call: its loading screen
  has `vm.pending=null`. Empty service-91 frames read their wait flag from
  retained backing at SP; they do not default to zero. Completed compact calls
  recover argc from bytecode; register-count calls with argc other than 1
  preserve it in the pending loading screen's `details.argument_count`.
  Services 7/63 instead retain their final yield as a terminal audit record;
  no callback or subsequent instruction is permitted.
- `opcode_counts` and numeric engine map keys use decimal strings as JSON
  object keys. They are restored to integer keys in memory.
- `engine` includes numeric/string variables, names and art variants, expression
  bytes, all 11 dynamic string slots, 10 optional result words, UI defaults,
  scheduled `(script_id, flag)` records, panel presentation, audio requests,
  last input, and any choice under construction. A text-input draft is retained
  in its pending screen details when saving from the desktop and validated as
  a string on load. It becomes script-visible only after valid confirmation;
  input alerts, keyboard visibility, and cursor phase are not serialized.

The panel additionally stores `presentation_mode` (native modes 1–4, or 0
before setup), `theme`, and `emphasis_theme` (last ordinary theme-1/2 backtick
palette). `mode` is still the separate script text-decoration prefix.
A pending dialogue includes the requested `character_id`, `visible_character_id`,
visible `speaker`, `expression`, raw/displayed text, those mode/palette fields,
and `page_start` / `page_end`, as Latin-1 source-byte offsets. The VM stays
suspended while these offsets advance. Page layout is derived from the same
user-supplied library and selected fonts; current-version saved page extents
are checked on load.
The pending `speaker` precedes the native display-spacing rewrites; the panel's
retained `speaker` includes them. Neither changes the character's stored name.

Version-1 saves are migrated without executing the pending VM instruction or
replaying choices. Pending dialogue is reconstructed from its raw text and
configured character IDs, fixing old visible narrator names and thought text.
It starts on page zero because version 1 stored no page position. Historical
font state absent from version 1 starts with the initial palette, then applies
the current dialogue theme. Unknown save versions are rejected.

Version 3 adds `random48`, `random`, `word_game`, `football`, `football_scores`,
`word_grid`, `grid_tutorials_seen`, `sound_ids`, and queued/active dialogue notice
state. Game fields include generated choices/boards/targets, score, consumed
starts, pointer selection, phases, timers and sound requests. Both random
generator states are integers. Games are restored without consuming randomness;
their typed fields and correspondence to the pending VM request are validated.
See [MINIGAMES.md](MINIGAMES.md#7-saves-verification-and-remaining-fidelity-work).
Version 1/2 saves receive defaults for these fields. If their retained stop is
service 71, 94 or 96, the game is initialized from that original frame; missing
historical random state cannot be reconstructed.

The optional `pending.details.minigame_started` boolean records choosing Play
at an enabled minigame-skip prompt; older saves infer entry from their existing
game clocks/phases. It applies to that pending call only. `Session.start_minigame()`
records this choice, `tick(..., pause_minigame=True)` holds a minigame while its
entry prompt is visible, and `skip_minigame(success: bool)` uses the implemented
game's completion callback. Ordinary choices and unsupported services are never
skippable. See [the explicit cheat policy](MINIGAMES.md#optional-minigame-skips)
for script-visible outcomes. The frontend preference is separate from the save.

Service-88 notices derive their letter motion from the existing remaining
`notice_ms` countdown, independently of the dialogue reveal clock. Its native
upper bound is `165*(len(notice)+1)+300` for nonempty text, zero otherwise.
Older notice saves retain their remaining time and VM state. No fields were
added for this rendering correction. See the
[notification contract](STORY_SERVICES.md#dialogue-notifications-service-88).

Version 4 adds `dialogue_animation`: the current and outgoing portrait identities,
speaker/page transition flags, active elapsed time, source-index reveal counter,
completion flag and pending fast-completion state. The field is required on a
pending dialogue, can survive a VM pause, and is null on other presented screen
types. See the field schema and native timing evidence in
[UI_FIDELITY.md](UI_FIDELITY.md#dialogue-transitions-and-reveal-scheduler).
Version-1/2/3 dialogue saves migrate with the current page fully revealed and
its entrance settled, preserving their previous immediately visible behavior.
They retain the saved VM frame and, for version 2/3, the page offset.

Version 5 adds `character_picker`, `scene_badge`, `next_dialogue_wobble`, and dialogue animation `wobble_direction`. These hold copied character IDs, their index permutation, per-portrait 50 ms motions, the 200 ms scene-label entrance, and the next dialogue rotation. The complete typed field schema is in [STORY_SERVICES.md](STORY_SERVICES.md#save-schema-additions-version-5). Older saves receive null/false/zero defaults; a retained unsupported service-78 frame upgrades to a working selector without replaying earlier choices. Existing dialogue checkpoints retain their progress.

For portrait selection, click and release a portrait, then click the checkmark. Keys 1–9 (and 0 for a tenth) select the original portrait index, Left / Right the previous / next one; Enter/Space confirms. `Session.answer(index)` selects without completing, and `Session.answer()` confirms. Animation freezes while paused or unfocused.

Version 6 adds the service-91 loading gate and relationship indicator animation
state. A loading screen continues automatically only when active time exceeds
3000 ms; a click cannot dismiss it. NPC icon/count changes write the original
cache keys, play the native sound, and add their original dialogue delay.
Older unsupported service-91 saves enter the recovered screen; old dialogue
checkpoints acquire settled icons without losing reveal/page progress. See
[STORY_SERVICES.md](STORY_SERVICES.md#save-schema-additions-version-6) for the
fields, validation and migration rules.

Version 7 adds `visual_ms`, `board_entry_ms`, `banner` and `transition` to the word-grid state.
They preserve active decorative time, the banner's entrance/hold clock, and
outgoing letters during board transitions. The renderer uses the original
atlas fonts and instruction panel geometry without mutating the VM or game.
Earlier grid saves keep their exact board, score, selection and random state;
missing decorative history starts at zero/null. See
[GRID_UI.md](GRID_UI.md#saved-presentation-and-verification) for the typed schema.

Version 8 adds football's `visual_ms`, `camera_position`, `hud_position`,
`message_ids`, `message_values`, `message_hold_ms` and `effects`. These retain
the moving field, localized message sequence and selected-play animation.
Older football saves preserve recorded text, timers, scores, VM and random
state; missing camera history starts at the saved field position and outgoing
effects start empty. See [FOOTBALL_UI.md](FOOTBALL_UI.md#saved-presentation-and-verification).

Version 9 adds `message_panel`, holding service 33's raw title/body, retained
third argument and active reading time. Older saves gain a null field; saves
paused at unsupported service 33 enter its recovered Instructions/message
screen without replaying earlier inputs. Panel text and arguments are checked
against the pending VM call, and restored clocks do not restart. See
[STORY_SERVICES.md](STORY_SERVICES.md#saves-and-verification-version-9).

Version 10 adds `engine.speaker_names`. Native name labels retain layout inputs
between dialogues, so treating this state as a disposable renderer cache could
change the next name's placement or large-name branch after restoring a save.

| Field | Type / contract |
| --- | --- |
| `fonts` | Map from font name to the state after the current name layout |
| `basis` | Null before layout, otherwise the font-state map immediately before the current dialogue |
| Map keys | Only `PajamaHip26`, `PajamaHipY26`, `PajamaHip266`, `PajamaHipG26`; absent keys use initial state |
| Per-font `width`, `height` | Integer content dimensions, 0–65535; initially 0 |
| Per-font `gap` | Integer -16 initially, or 8 after the native large-name branch |
| Per-font `lines` | Integer previous line count, 0–65535; initially 1 |
| Per-font `indents` | Integer list `[]`, `[0,5]` or `[0,20]`; initially empty |

Layout advances `fonts` once when presenting a dialogue. Redraws and page
turns work from a copy of `basis`; they never advance that history. A version-10
pending dialogue with asset layout requires a non-null basis. Loading replays
only the pure name layout on that copy and checks its resulting bank against
`fonts`, along with the page extent. This does not execute any VM instructions.
Both banks survive panel close; they are fresh for a new episode session.

Versions 1–9 have no saved name-font history. Migration initializes it and
applies the current name once. Versions 2–9 retain their saved `page_start`
and reflow the remaining page; version 1 still starts at zero as described
above. Saved VM frames, previous choices, random streams and reveal clocks
are not replayed or restarted. No APK/episode reimport is needed. The generic
ink-bounds correction is derived drawing data, never serialized back into the
native font state. Bounding speaker ink to the selected normal/tall header
therefore does not itself change font history or page extents. Game-specific
text colors likewise affect only drawing. Version 16 additionally corrects
outline-font measurement and body regions, which can change IPA page ends.
See the recovered rules and explicit compatibility limit in
[UI_FIDELITY.md](UI_FIDELITY.md#speaker-labels-and-persistent-font-state).

Version 11 adds `engine.title_screen`, holding service 8's active `elapsed_ms`
(0–4000), horizontal `reveal_width` (0–320) and boolean `ready` input gate.
It is non-null exactly while a title presentation is pending. Width, gate,
resolved strings and asset/flag fields are validated against the clock and
retained VM frame. Older title saves migrate to a fully revealed, settled
screen without replaying the VM or consuming randomness. Current saves retain
the exact entrance phase. See [TITLE_SCREENS.md](TITLE_SCREENS.md#save-schema-version-11)
for the field constraints, early-tap state and shared completion side effects.

Version 12 adds the terminal `episode_exit` action for services 7/63, with
empty details, a validated final VM yield frame and cleared scene state.
Older unsupported stops recover by dispatching only that retained call.
The application returns to its main menu and writes a terminal automatic
checkpoint that masks older Resume entries while preserving the manual slot.
A subsequent play starts fresh; explicit manual Load remains available.
Terminal scene checks, persistence behavior and the native/reset-memory
boundary are specified in [STORY_SERVICES.md](STORY_SERVICES.md#save-schema-version-12).

Version 13 adds `survey_confirmation` for supported service-9 submissions.
The pending details contain only the verified `response_pc`; the original
submission frame remains suspended. The existing `engine.message_panel`
stores the local thank-you receipt and its active reading time (0–1000 ms).
Loading validates the upload type, exact receipt, response PC and original
script's not-uploaded branch without changing live VM state. Older unsupported
service-9 saves enter this confirmation without replaying questions or sending
answers. Acknowledgement executes the verified branch and its dialogue callback
once, then continues the remaining story. It does not mark the episode ended;
only the script's original services 7/63 do that. See the
[offline survey contract](STORY_SERVICES.md#offline-surveys-service-9).

Version 14 introduced a separate IPA dialogue layout, since superseded by the
owner's shared v0.1.3 presentation reference. It added no fields; its IPA
checkpoints stored empty `fonts` and `basis` maps and reflowed older IPA pages.

Version 15 restores the shared dialogue layout and speaker-font history for
both games and package types. No fields are added. Older IPA dialogue saves
preserve `page_start`, VM state and reveal clocks, then derive `page_end`
once using the shared layout. The current speaker is prepared from the saved
`basis` for pre-v14 checkpoints, preventing the name from advancing twice.
Version-14 IPA saves have no earlier speaker history to recover, so migration
initializes it and prepares the current name once. It never executes the
pending VM call. Current-version pages and font history remain strictly
validated; APK saves from version 10 onward retain their strict checks too.
Version 16 uses verified CSFont title wrapping and ordinary body metrics
within the shared renderer. The title's 8/40-pixel extension is no longer
counted as IPA body capacity. No JSON fields are added. Version-15 IPA saves
keep both name-history banks and validate them normally; only `page_end` is
recomputed from the retained `page_start`. Pre-v15 IPA saves also use the
earlier history migration above. VM memory, pending arguments, random state,
panel state and animation clocks remain unchanged. Version-16 page ends are
strictly validated; APK version-10+ validation is unchanged.
Upstream accepts versions 1–15 and the legacy `shs-runtime-save` marker; this fork accepts `shs-runtime-save` 1–53.
See [IPA dialogue](IPA.md#dialogue-text-placement) for geometry and font limits.

Saves stopped at unsupported service 4 now validate the retained choice builder
and shuffle argument, then perform the native shuffle once using the saved
game random stream. No preceding script input or random draws are replayed.
An already displayed choice keeps its saved order, return mapping and timer
without reshuffling. No fields or save version change; see the
[choice contract](ENGINE_ABI.md#46-services-14-ordinary-choices).

A save retained at unsupported service 39 now completes the recovered panel
close through its validated VM frame and follows the saved script queue to
the next stop. This also applies to version-6 saves; no schema fields change.
Earlier choices and random draws are not replayed. See
[STORY_SERVICES.md](STORY_SERVICES.md#dialogue-panel-close-service-39).

Saves stopped at unsupported service 76 now enter the recovered named-dialogue
screen from their validated pending frame. The retained previous panel supplies
its outgoing portrait identity; no earlier choices, VM instructions or random
draws are replayed. Service-76 saves use the existing dialogue animation/name
fields and keep reveal/page progress. No save version changes; see the
[named-dialogue contract](STORY_SERVICES.md#named-dialogue-without-a-portrait-service-76).

Saves stopped at service 70 now complete its verified fixed queries, including
Football Star's selector 10, and execute the following bytecode without
replaying earlier progress. Selector 11 still requires unmodeled native
application identity and retains its pending frame. No save fields change;
see the [query contract](STORY_SERVICES.md#build-and-application-query-service-70).

Loading checks content identity, program identity, machine extents, field
types, and correspondence between the pending request, saved instruction, and
argument frame. It restores the suspended screen directly. It does not replay
prior script input or reapply choice side effects. Saving uses a temporary file
and atomic replacement, with one slot per episode by default.

Timers count active foreground time. Saving preserves the remaining interval;
time spent with the application closed or unfocused does not consume it. Music
pauses while the pause menu is open, the window is unfocused, or the live
episode is in the main menu. Resuming that live episode keeps the stream's
position; both focus and menu holds must clear before it resumes. The save
format has room for the playback position and fades (version 22), but this
fork's player doesn't fill it: a loaded game starts its cue at the cue's own start.
Implemented dialogue/title/mini-game animation clocks and modeled random streams
are serialized. Other native animation and panel-lifecycle state remains partial;
newly modeled fields will require explicit save migrations.

Version 21 leaves the story tree out of a save: `engine.dt_view` keeps `enabled`, `pending_result_index`, `awaiting_result` and `last_was_result`, `root` and `current` are null, and the current scene is `engine.dt_view.current_serial` (0 for none). `SHSDTView saveGame:` does the same (the tree is `tree_nodes.txt`, kept whatever the game); loading finds that serial in the episode's tree. Football Star, the one episode whose tree the app built, keeps the library's `dtview_tree.json` and `dtsaves/<serial>.json.gz`; any other episode that builds a tree (an authored one) has its own, `dtview/<episode sha256>.json` and `dtsaves/<episode sha256>/<serial>.json.gz`, so its scenes never join Football Star's. Only Football Star's tree is locked until Football Season ends (string 271 names it), and only its warps install the 67 tracked variables (`installStateData`); another episode's scene save already holds its state. Older saves that embed a tree still load: the library's tree is used when it has the scene (same type and ids), the embedded one when it does not.

## Names shared across episodes

The app keeps one name-replacement table for the whole install: `SHSEntityTable`'s
renames, the `$KEY` → text pairs that every shown `$KEY` is replaced with. It
is saved in `shs_options.sav` after the catalog (`saveRenames`: a count, the
pairs, then 200 persisted-expression bytes), loaded at start, and never
cleared by a new game, an episode or a loaded save.

The scripts write it:
- Service 46 stores a key, a fixed text or one the player typed or picked.
- Service 47 reads a key, storing the script's default when it is empty (and
  saving the file at once).
- Service 113 stores a key only while `$USR` is empty.

Episodes use it to carry names forward. A series' first episode stores the
lead's typed name (`$ZOE`, `$Scott`, `$Travis`, `$CADY`…); the later ones read
it through service 47, falling back to the default only when it was never
set. Football Star stores `$USR` and `$DATE`. The portrait a player picks is
not kept: `SHSUIPortraitSelect` always starts at the first one.

This runtime keeps the table in the library's `player.json` as `names`. The
desktop shares it with every session it plays (`Session.share_names`):
- Services 46, 47 and 113 write into it, and it is saved with `player.json`
  (each checkpoint, save, episode change and exit).
- A session's own save still records the table as it stood. When a save
  loads, the shared table keeps its values and only adds keys it lacks, such
  as names typed before the table was shared.
- A warp keeps the table as it is, as the app keeps `$USR`.
- Choice previews, the episode explorer and other copied sessions never
  change it.

### One table per game (this fork)

The library's table is the base game's: SHS's or Cause of Death's own
episodes share it. Each add-on game keeps a table of its own
(`player.json` `name_sets`, by `MenuState.name_set`), so a name typed in one
game never changes another's:
- A translated game's key comes from the profile's `TRANSLATED_NAME_SETS`
  (`new_rules`, `brew`, `brew07`, `shs11`, `shw`, `hss`), and an SHS episode
  made in the Creator takes `creator`.
- Any other add-on game takes its own chooser key (`own_name_set`, from
  `TITLE_LOOK_PACKS`, an add-on manifest's `title_look` included): the X360's
  `x360`, Claire Hart Classic's `chc`, Secret in the Shadows' `ch2`, and a
  user-made add-on's own key (owner, 2026-12-09; ROADMAP 3.69).

Those last games shared the library's table before. `MenuState.split_names`
gave each one present a table of its own once, recorded as `names_split`: a
copy of the library's table (so a name two games use stays in both, each its
own from then on), with each Creator case journal (`{quest PACK.EPISODE …}`
keys, named by pack because the table was shared) moved to its own game's
table alone. A game imported later starts with an empty table. A backup from
before the split is split the same way when it is restored, and journal keys
an older device syncs over go to their game's table.

Data Management's **Reset Names & Choices** inside a game empties that game's
tables alone; the game chooser's empties every table in the library. A game's
backup and sync carry its own tables alone, and Delete <Game> can remove them
(MAIN_MENU.md, "Data Management in a game").

**Edit Names** (owner, 2026-12-25; `desktop_names.py`), beside it inside a
game, writes one name into its table in place, so a story kept for Resume shows
it from its next line (the line on screen keeps the text it was shown with).
The names it offers are the profile's `PLAYER_NAMES`: those the player types
which more than one episode shows. It never clears one: emptied, a name is
stored as the game's own, since a script may add to what it finds (Halloween
Dance Part 2 would make " Mask" of an empty `$ZOE`). A refused
character opens the alert a story's name entry shows, as a menu window. An episode that asks for the name
replaces it, as before.

A name shown before any episode stored it takes the profile's `NAME_DEFAULTS`
(`EngineState.substitute`), in what is shown only and with Story Corrections on:
Series Finale and Queen of Hearts show `$ZOE`, `$ALLISON` and `$USR` without
setting them, so natively a fresh install shows the keys themselves.

### The game store (this fork)

Names are text. A translated game also needs numbers that outlive an episode:
High School Story asks the player's gender and type once, remembers a picked
look, who is dating whom and flags an earlier chain set
(reference/Other Games/docs/HSS_HU_PLAN.md, stage H2). Those live in the
**game store**, the properties of one reserved owner, `STORE_OWNER` (-29999):
- Services 50-53 (a property or one of its bits, written or read) with that
  owner use the engine's `store` (key -> value) instead of its `numbers`. Every
  other owner is unchanged, and -30000 stays the Creator's graph variables'.
- The library keeps one store per game, by the key its names take
  (`MenuState.name_set`: a translated game's own, such as `hss`, the Creator's,
  or `''` for the library's), in `player.json` as `stores`.
- `Session.share_store` shares it as `share_names` shares the names: a save
  records the store as it stood, and loading one (or Undo, Rewind, a warp)
  keeps the latest values, only adding keys the table lacks (owner,
  2026-11-30).
- Data Management's **Reset Names & Choices** empties the names and the
  stores (inside a game, its own). Backups and Sync Devices carry the stores
  with the names.

In the Creator, a Score/property node with owner -29999 stores a value and
`prop(-29999, key)` reads it, so an episode made there can carry numbers to
the next one too.

## Verified playback and remaining work

With the supplied local APK, the runtime executes 25001 initialization, loads
25002, and reaches service 8's opening presentation after 2,561 instructions.
After acknowledging 35 title/dialogue screens it reaches service 1 at PC 316.
Submitting options 0 and 1 reaches different original dialogue instructions at
PCs 336 and 352. Save/load at that choice preserves both possible continuations.
Continuing reaches **service 71 at PC 92**, still in scene 25002. This timed
word game is now playable, and scores 0 and 10 produce different actual script
branches. Service 88's post-game notification now continues into dialogue.
An all-first-choice route with ten positive word selections reaches service 91
at PC 60 in scene 25004. This APK-bundled call has zero arguments and reads a
retained wait value of 407. The imported `SHS_The_New_Girl.exp` passes 1 at PC 61.
Both loading gates preserve the original frame and timer across saves and
continue into the word-grid game. A route choosing Algebra when available and
spending free time alone later reaches the shuffled service-4 choice in scene
25005: PC 1465 in the bundled episode and 1478 in the imported episode.
Both recover old unsupported saves without replaying the earlier route;
each displayed option then reaches its original dialogue and mapped result.
Separate local tests
exercise the original driving-grid frame in script 25003 and the football
frame in **Big Man On Campus** without adding production script skips.

The full local import audit consumed 274 archive paths (271 external paths and
three APK members), deduplicated them to **271 distinct episodes**, and parsed
**974 distinct-episode script records**, with no import or startup exception.
Initial stops were 58 title presentations, 53 dialogue screens, 159 unsupported
service-99 calls, and one unsupported service-89 call. See
`runtime-import-audit.json`. These counts describe
initialization only, not complete episode support.
The startup audit was repeated after adding dialogue layout and pagination:
`runtime-panel-audit.json` has the same counts and
zero failures across all 271 episodes and 974 script records.

Reproduce the audit from the source checkout (the temporary imported copy is
removed afterward):

```sh
uv run --locked python tools/audit_runtime.py --apk surviving-high-school-1-0-9.apk --episodes Episodes > docs/runtime-import-audit.json
```

Use `--library /path/to/library` instead to audit an existing import.

The authored unit tests cover hostile/truncated archives, compressed aliases,
relocatable imports, wrong profiles/content, actual branch execution, scene
loads, complete saved stack/data, timers, custom choice values, text callbacks,
unsupported-service suspension, and desktop keyboard/mouse/save/load behavior.
Text tests cover the native descriptor quirks, wrapping independently of
kerning, color controls, original atlas dimensions, glyph alpha, and clipping.
Optional tests exercise the local New Girl content without packaging it as a
fixture. New checks cover image-pack transforms, mask alignment, signed layout
coordinates, configured narrator IDs, version-1 migration and saved page turns.
Choice checks cover native font/skin composition, neutral portraits, disabled
rows, long-list hit testing, resized selection, custom result mappings and menu
timer suspension. Rendering never answers a pending choice.
Dialogue checks cover delayed/progressive reveal, fast-completion taps without
VM acknowledgement, speaker swaps on either side, repeated speakers, page
delays, clock partitioning, old-save migration and mid-transition save/load.
Local rendering checks confirm intermediate portrait frames and freeze clocks
on menu pause/focus loss. A macOS Cocoa smoke check rendered 401 dialogue frames
and restored a partially revealed frame with identical pixels.
Mini-game checks cover native random vectors, word scoring, grid tutorials and
path rules, football drives and overtime, callbacks, saved random replay,
malformed state and original sprites. Desktop tests exercise each game using
resized pointer coordinates, menu pause and focus loss. These checks do not
establish full equivalence to a running original game.
Run `uv run --locked python -m unittest discover -s tests`.

Remaining compatibility work includes other scene/state services, remaining
mini-game presentation and global random-state
lifetimes, linked KiWi beyond New Rules' minigame library, native
saves, grouped resources, remaining texture/composite animation formats, and
iOS/Android differences. Dialogue uses the original fonts, layout bank, box
artwork, masked portrait placement and paging. Narration hides the configured
character's name and portrait; thought prefixes add parentheses. Ordinary
choices use the supplied screenshot layout and APK artwork. Episode/week title
screens now use their original glyph fonts, layout and entrance animations.
Name-entry screens use native APK layouts, bitmap fonts, and error artwork,
with SDL keyboard input (a controller gets an on-screen keyboard, `onscreen_keyboard.py`). Dialogue portraits scale in/out and
names fade while text reveals; backgrounds pan to the native speaker-side
alignment over 250 ms, with script-controlled fixed alignment and saved motion.
Basic music/SFX playback is supported. NPC relationship icons use original assets, cache writes, sounds,
gains/losses and dialogue delays. Name layout includes the native exceptions
and persistent font inputs, with a documented glyph-bounds correction for
remaining overlaps. Cross-object kerning, other widgets' shared font effects
and uncommon widget-reuse paths remain incomplete; see
[UI_FIDELITY.md](UI_FIDELITY.md). Dialogue now retains hidden portrait position,
speaker reuse, box-completion clipping and delayed expression fades across
temporary panels. Scene fades, SHS's nonvisual callback boundary and CoD music
fades are modeled. Other panel-lifecycle exceptions, Android promotional
branches and the full menu/story audio handoff are not fully reproduced.
Name entry accepts up to 16 ASCII alphanumeric characters, with the recovered
pre-append bitmap-width gate and interactive case conversion. See
[NAME_INPUT.md](NAME_INPUT.md) for keyboard controls and remaining fidelity
limits, including the mobile system keyboard and inherited UI state.

The exploratory Ren'Py exporter remains in the original research checkout
and is not included in this standalone runtime.

## Built-in Football Star extraction

The importer extracts the 22 loose APK scripts into a deterministic local EXP with native IDs 25001–25021 and 25023. Its five titles come from string-bank 13, entries 193–197; pack/episode IDs are 0/0. IPA extraction uses its 21 scripts at 25001–25021 and string-bank 12. Shared art/audio remain in the base package bank. Startup upgrades existing libraries atomically and preserves their episodes, preferences and saves. See [MAIN_MENU.md](MAIN_MENU.md#built-in-story-extraction) and [IPA.md](IPA.md).

The opening has been exercised through character creation, the first classes,
service 91 in scene 25006 at PC 1245, and the following football mini game at
PC 1270. Both halves complete through ordinary tap/tick input and the original
script returns to Howard's dialogue. This required services 0, 24, 25, 27, 28,
50, 51, 78, 82, 89, 90, 91 and 99 alongside the existing game handlers.
Extraction includes the whole story; this check does not establish full-story
playback. Earlier 271-episode audit counts above are historical and predate
these newly supported services.
