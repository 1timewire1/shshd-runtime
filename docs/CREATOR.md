# Episode creator

The optional desktop creator authors **new SHS and CoD episodes** for EXP
Runtime and the original games. It exports the native CSPUD `.exp` container
with KiWi v2 bytecode. Authored scripts pass checks against the original
SHS Android, SHS iOS and CoD iOS loaders and interpreters; full playback in
the original apps remains unverified. See the compatibility details below.
The creator came from exp-runtime v0.6.0. From v1.1.0, releases carry a
standalone **SHSHD Runtime Creator** download
([Standalone builds and MCP](#standalone-builds-and-mcp)). It also installs from
a release's Python wheels (Python 3.10 or newer; pip fetches Qt):

```sh
python -m pip install --find-links ./wheels "shshd-runtime[creator]==1.2.2"
shshd-creator
```

To run from this checkout:

```sh
uv run --locked --extra creator shshd-creator
```

The screenshots below use an authored example episode, **The Lantern Club**.
Select an image to view it at full size.

[![Creator showing a branching story graph and the selected timed choice's settings.](images/creator/story-graph.png)](images/creator/story-graph.png)

The selected choice connects to two dialogue paths. Its inspector sets a
15-second time limit and selects Answer 2 when time runs out.

## Make an episode

1. Choose **Surviving High School** or **Cause of Death**, then enter a
   title. The pack number is given, as episode 1: change them only for a series or
   an original slot ([Episode version](#episode-version)). They do not create
   native catalog entries. Use **Translations** to edit the five title fields and
   story text, and choose the language used by export and preview.
2. Select a node type and press **Add node**. Select its card to edit dialogue,
   connections and character/expression selection. **Edit settings** opens typed
   fields and nested row editors for that node's parameters. **Characters**
   creates reusable speaker definitions using image IDs from the project list.
3. Connect **Next**, condition branches and each choice answer. A choice has
   two to eight answers, optional numeric enable conditions, a timer with an
   explicit default, and optional native random ordering. Start-node selection
   is independent of card order.
4. Save an editable `.expproj` document. **Validate** compiles in memory: it shows
   the first error, or lists what to check in a story that can go out.
   **Export EXP** produces an episode for the player's usual EXP/ZIP/RAR import.
   Unfinished graphs can be saved; invalid exports never replace an older file.

| Node/control | Authoring behavior |
| --- | --- |
| Dialogue, choice | Narration, named text, portraits, expressions 0–4 or the character default, native themes (SHS's Color menu: Gold 0, Blue 1, Pink 2, Gray 3, as SHS draws them; Cause of Death: its grey box with the name standard or upright, as its own episodes have it), timed answers and conditional options |
| Player / narrator | Native primary speaker (74) and the character whose lines become narration (75); both change mid-episode |
| Background, pan | Image selection, automatic speaker tracking or left/center/right alignment |
| Music, sound, stop audio | Native resource IDs or embedded MP3/WAV, looping flag, immediate runtime stop; listen to a library or embedded track. SHS: a "then loop" track the music runs into (see below) |
| Relationship | Add/set character property 407, hide indicators, select romance, store the resulting number in a variable |
| Score/property | Add/set an explicit native owner/key (by a fixed value, or by an expression worked out as the story runs; the key too may be an expression, `key_expression`), optional dialogue notification, and a result variable. Owner -29999 is this runtime's game store: kept across the game's episodes ([RUNTIME.md](RUNTIME.md#the-game-store-this-fork)) |
| Set variable, condition | Signed-word arithmetic, comparisons, boolean conditions and increments such as `points + 1`; game-state reads `prop`, `bit` and `art` |
| Property flag | Set or clear one bit of a numeric property (50); read it with `bit(owner, key, n)` |
| Random variable | Native service 27 with an exclusive positive upper bound; save result for branches |
| Story object picture | shshd-runtime: a picture (imported, or an add-on's) in a framed square along the bottom of the dialogue box from the next line on, as Claire Hart shows the items Claire finds (service 225). Up to 8 stack in a row, which goes at the next change of speaker or at a node with **Clear**. Other players show a message naming the item (the node's text, under its title) |
| Cutscenes?, storyboard cutscene | SHS and Cause of Death, shshd-runtime only: whether the player draws them, then [a timeline](#storyboard-cutscenes) of panned pictures, overlays and sounds |
| Text input, text answer condition | Native name/input panel, stored `{variable}` or shared `$KEY` substitution and native string comparison |
| Set text, text default | Store a text under `{name}` or `$KEY` (46), or only while it is empty (47), as the original stories do for `$ZOE` |
| Default expression, character art, rename character | Mid-episode character changes: the expression used by default (5), a new portrait base (72), a new name that may contain `$KEY` (49) |
| Choose a look | Native portrait picker (78) over 1–5 characters; the chosen look's portrait can pass to another character (73, 72) |
| Vibrate | Native vibration request (82); the desktop plays a buzz |
| Append text | Append to a stored text with native concatenation (47, 25, 46) through a per-script scratch text of 1023 characters; an append past that stops the story there. **Validate** warns when a text's pieces come to more than 1,000 |
| Loading screen, open a link | SHS's 3 s Loading overlay (91); a link the original apps leave the game for and this runtime offers (100). The player opens `https://` and `http://` addresses only (App Store `itms://` ones as their web page); Validate warns about any other, here and in a Faceplace link |
| Survey | SHS only. Uploads answers to a poll (9) with HD's recovered frame; offline the player gets a local receipt and the results stay 0 |
| Faceplace, post, link / photo | SHS HD only. Enable or clear the wall, default `$USR`, name/face chosen (113, 114, 118–120); posts from a character with an expression (115); a link (116) or photo with caption (117) under the newest post |
| Decision Tree, tree scene, tree result | SHS HD only. Enable the episode's tree, joins and accumulators (101, 112, 108); scenes by type 1202–1223 with an optional width or Football Star branch test (102, 103, 111); results with an optional exit label (106, 107) |
| Title, message, notification, scene label | Existing title/message panels, queued dialogue notices and scene badges |
| Emphasize, transition, close dialogue | Existing engine presentation commands; retain its documented native parity limits |
| Timed word choices | Good/bad word lists, time limits, refresh interval, character and returned score; both games |
| Football | Six interleaved offense/defense tables, instructions, teams, clocks, flags, returned margin and both final scores (95); SHS only |
| Word/picture grid | Problems, alphabets, picture symbols, fixed tutorial boards, timing, tutorial branches and returned result; SHS only |
| Scene link/group | Connect any nodes across scene groups; compiler schedules separate native scripts |
| End episode | Native service 7 returns to the existing game menu; use its episode picker to play another installed story |

Minigame settings contain authored example data. Football play rows are
`[code, yards, variation, weight]`; picture symbols are `[character, image ID]`.
The row editors let you add, edit, duplicate and reorder tables. Choice and
word-game portraits use native expression zero; expression selection applies
to character dialogue. See
[MINIGAMES.md](MINIGAMES.md) for the recovered record meanings. CoD's supplied
native 94/96 handlers are no-ops, so football and grid exports are rejected for
CoD. Result variables can be used by ordinary conditions after the game.

Score/property does not claim that every story uses the same score key. Choose
an owner/key deliberately; numeric graph variables are separate. Relationship
icons and gain/loss animation follow the engine's native rules on subsequent
character dialogue, including cached prior values. They are not arbitrary
animation clips. Five custom expression images are copied to a consecutive
native bank; arbitrary combinations of external base references cannot be
remapped without embedding their images.

Expressions support integers, variable names, `+`, `-`, `*`, `//`, `%`,
comparisons and `and`/`or`/`not`. Booleans short-circuit. Arithmetic follows
native signed 16-bit wrapping and **truncation toward zero**, including `//`;
it is not Python floor division. Three calls read game state: `prop(owner, key)`
(service 53), `bit(owner, key, n)` (51) and `art(character)` (73). An owner may be
a character's ID in quotes, such as `prop('alex', 407)` for Alex's relationship.
Owner `-30000` stays reserved. Other calls, attribute access and evaluation of
Python code are prohibited. Unread numeric variables start at zero.

Story text can show numbers. A `{expression}` placeholder whose variables are the
story's numeric variables, or that reads game state, is formatted by native
service 0 into a dynamic string slot: `You have {points} points` or
`{prop(0, 400)}`. Other braces stay literal, including `{name}` of a stored text
and Faceplace emoticons. Shared `$KEY` names, such as `$USR`, are substituted by
the game's own name table, which carries them into later episodes. A name cannot
be both a stored text and a number. Minigame tables keep plain text.

Undo/redo covers graph, character and translation changes. Copy/paste preserves
internal connections; duplicate, search and auto-arrange work on authored
nodes. Autosave writes a separate recovery document every 15 seconds while
work is dirty. On launch, the editor offers recovery; saving or intentionally
closing/discarding removes that window's recovery document. Canceling an
unsaved-work prompt preserves it. Project and EXP writes are atomic.

## Images, audio and imported game assets

**Add MP3 / WAV** embeds music (MP3) or a sound effect (MP3 or WAV) at the
next free episode ID, as the original episodes do; Music and Sound effect nodes
then select it.

**Add PNG / JPEG** embeds an image in the project. Embedded images are portable:
moving the project or deleting the original image does not break the export.
The creator allocates episode resource IDs from 26000, reserving five IDs for
each image so unrelated images cannot become portrait expression variants.
Use artwork sized for the original game's portrait/background presentation;
the shared renderer retains its usual scaling and masking rules.

The desktop creator automatically uses the player's existing library for the
selected game, including a custom location remembered by the player. A project
with a saved library selection keeps it. Discovery only reads the library;
assets and player saves remain in place. If no usable library is found, you
can still create and export stories with your own images.

**Use imported library** lets you select a different game folder containing
`library.json`, created by importing your APK/IPA through the player.
**Browse library images** shows base resources and imported episode banks,
with a preview of single images. Numeric IDs are retained because original
archives do not always provide descriptive filenames. Fonts, scripts and UI
atlases are not offered as usable single images.

- Base images remain references to the selected game's resources. They are
  not copied into the exported episode. Recipients must supply the corresponding
  game assets through the usual player import, or use the matching original
  game. A base ID must exist in the version they play; the EXP does not include
  missing base assets from a different APK/IPA.
- Episode images are copied into the project and assigned local IDs. The
  source episode is no longer required. Embedded images are included in the
  exported EXP; review which assets you intend to distribute.
- SHS and CoD libraries stay separate. The project game must match the selected
  library. Switching games in a project without base assets or native scripts
  selects that game's player library. Once you use base images, music/sound
  IDs or native scripts, start a new project to change games. The format itself
  does not identify a game: import the export under the same game you selected
  in the creator.

No original content ships with the editor. A project can be edited and
exported without a game library, using narration and your own images.

## Add-ons

An add-on is a shared pack of resources ([ADDONS.md](ADDONS.md)). **Browse library images** lists a library's add-ons with its episodes, and for one of their pictures or sounds offers:

- **Use from add-on:** the asset keeps the add-on's ID and holds no data, and the project declares the add-on at the library's revision. The export stays small, and players need the add-on. Removing the last asset taken from it drops the declaration.
- **Copy into project:** embedded at a free ID of the project's own, as an episode's image is, so that no add-on is needed.

A cutscene from an add-on can only be used, not copied, as what it draws is in the add-on too.

An `.expproj` records what it takes, as `addons` and each asset's `addon`, in project format 3. Projects saved without them still open. Importing an export brings them back. Translated stories work the same way, so one re-exports byte for byte.

An embedded image's automatic ID can match one an add-on's own cutscene draws. The episode wins, so check for this if a project embeds images and plays an add-on's cutscene.

In MCP: `asset_list` takes `addon`, and `asset_use_addon` takes one, with `copy` to embed.

### The primary add-on and extras

**Add-ons and settings…** (SHS and CoD projects; owner, 2026-11-09, CoD's from 2026-11-24) picks the episode's **primary**
add-on: the translated game it's built on. The episode then takes that game's settings that need its pictures and sounds, as its translated stories have them:

| Primary | It brings |
| --- | --- |
| `shsbrew`, '08 or '07 | BREW's frame around the scene, pink behind a pink box; its relationship icons; its right/wrong music for answer hints; '08 the Java '08 Look switch, '07 the '08 Backgrounds switch |
| `shs11` | '11's relationship icons and their sounds; its one sound channel; its right/wrong music |
| `shsnr` | New Rules' frame; the Hi-Res Portraits switch; its right/wrong music |
| `shsx360` | The X360 frame; the MS3 Characters switch |
| `shshw` | Surviving Hollywood's panel behind the scene; the catch game in Hollywood's own look (nothing from BREW's: a catch node then needs only `shshw`, with picture numbers from its catch art); its title tune and title screen where Title Screen Music and Look are on Auto |
| `chc` (CoD) | Claire Hart Classic's look, as its cases have it: Story UI's bubbles and screens with **Auto**; narration with the narrator's portrait in Claire Hart's ring (with **Narration shows the narrator's portrait** ticked, below); backdrops darkened as Claire Hart drew them (**Dim Backdrops**); Claire Hart's green beside the scene; its scenes as a 3:4 slice that fills the frame, and whole with **4:3 Layout**; its title tune and title screen where Title Screen Music and Look are on Auto |
| `ch2` (CoD) | Secret in the Shadows' look: its UI's dialogue box and screens with **Auto**; narration in the narrator's ring (with **Narration shows the narrator's portrait** ticked); backdrops darkened as the sequel drew them (**Dim Backdrops**); its violet beside the scene; its 3:4 scene slices, whole with **4:3 Layout**; its title tune and title screen on Auto |
| An add-on of your own (its Settings page: primary ticked) | Its Story UI skin with **Auto**, its looks, its frame backdrop and its title screen |

The primary is listed first, so its pictures win where add-ons share a number. Every other add-on the project uses is an
**extra**: its pictures and sounds keep their numbers, aliased to it in the export, and its mini-games play from it. Adding a
mini-game node declares its add-on (the catch game `shsbrew`, Reflex `shs11`, the X360 games `shsx360`), and an export
without it is refused. Memory declares `shs11` when the library has it, and plays without it too (below). Players need every add-on the episode lists. The switches only move the add-on's pictures, never the
project's own. The project still can't take two pictures with the same number from different add-ons: copy one in instead.

The same dialog turns on the translated games' settings that need no add-on: `a(n)` and `word(s)` picked by the word or number
in formatted lines, title cards with the date first, word games of three words, and portrait pickers of up to ten photos (the
**Choose a look** node then takes up to ten characters; seven to nine use the ten-photo layout's shape, six wrap round the
chosen one, and three sit either side of it). Those four are SHS's (the BREW games'). A Cause of Death project has one of its
own: **Narration shows the narrator's portrait**, the narrator (set with a **Player / narrator** node) speaking in a small box
attached to its portrait, as Claire Hart's cases do; with Story UI on, in Claire Hart's narrator box and ring.

Every episode made in the Creator keeps the Creator's own names table, apart from the smartphone stories' and every translation's
(a name typed in one is the one the others use). It shows in the episode lists as itself, not as the primary's game. Projects using
the translators' packs (31000-31799) get none of this: their game's own tables apply.

#### Example: a Claire Hart scene in a CoD project

A short case of your own in Claire Hart's dress, as made and played while this was written (2026-11-24); the template
`primary_chc` is this episode:

1. New project, game **Cause of Death**, with a library holding `chc` (and `chcrounds` for the round).
2. **Add-ons and settings…**: primary **Claire Hart Classic**; tick **Narration shows the narrator's portrait** if a
   **Player / narrator** node names the narrator.
3. A **Background** node: **Browse library images**, pick a Claire Hart scene (`chc` 26000–26786, listed by name, such as
   "scene Claires Office", 26160) and **Use from add-on**. The export keeps its number and holds no picture.
4. **Characters…**: a character whose portrait is one of `chc`'s **looks** ("look Claire", 30175: **Use from add-on**).
   A look is five numbers in a row, one a face from Normal to Surprised, which the player reads from `chc` in CoD's order
   (`chc` stores each face once, in its own order), so nothing is copied. A **Player / narrator** node can make her the
   narrator. Then a few narration and dialogue lines, and its story-object pictures ("story object bracelet") in **Story
   object picture** nodes.
5. **Real minigames?** asking about Claire Hart's rounds: 1 to a **Hidden-object round (Claire Hart)** node (round 11, Case 1's first, in
   Claire's Office), 0 to a line such as "Claire searches her office."
6. Export. The `.exp` is a few kilobytes and requires `chc` (and `chcrounds`, an extra). On a player with both, the lines take
   Claire Hart's bubbles (with Story UI on Auto), the office is dimmed and fills a 3:4 frame (whole in a 4:3
   window with 4:3 Layout on), and the round plays with its skip prompt, Power-Ups and Level Summary; its pause menu
   offers the Claire Hart switches.

The `.expproj` keeps the primary as `primary` and `edition` on its `addons` entry, and the settings as `options`; projects saved
before them have neither. In MCP: `project_set_primary_addon` (library, addon or null, edition), and `project_update` takes
`options` as `{name: true or false}` (`word_forms`, `date_first`, `three_word_games`, `big_pickers`; CoD's
`narration_portrait`).

### Making an add-on

**New add-on…** on the toolbar makes one: its title, id (lower case letters, digits and `-`), game and a new folder.
**Open add-on…** opens one again, or any folder `tools/addon_pack.py` takes. An add-on is that folder (`addon.json`,
`features.json` and numbered files, as [ADDONS.md](ADDONS.md#writing-your-own) describes), and its window writes every
change to it as you go: there's no Save.

- **Its files, by kind:** Backdrops, Portraits, Music, Sounds, Pictures (logos, icons, anything else drawn), Fonts (with a
  licence file beside them; an OGG sound may be silent on an iPad or iPhone, an MP3 plays everywhere) and Other files (kept as they are with a number of your choosing: a skin, a set of rounds, a
  spec made elsewhere). **Add…** puts files in at the kind's own numbers; select one to see it, rename, **Replace…** or
  **Remove** it (the window says what it was used as, and that goes too). A portrait facing the wrong way has **Mirror**:
  Cause of Death's portraits face left, and the player mirrors them on the right.
- **A backdrop** can have a **4:3 part** for 4:3 Layout (drag its centre; the window draws it over the picture) and an
  **ambience loop**, one of the Sounds, played under the music at the volume set while it shows.
- **Looks:** a character's five faces (Normal, Angry, Happy, Sad, Surprised) from the Portraits; faces may repeat. An
  episode sets a character's portrait to the look's number (30000, 30005...), taken from the add-on.
- **Rounds:** hidden-object rounds from layered pictures. A **scene** is its picture without its objects (**New
  scene…**); **Add objects…** puts its objects in as transparent pictures, dragged into place over it. Objects can be
  renamed, **counted together** ("Bird ×3", found in any order) or given a **list picture** (a silhouette shown in place of
  the name); a scene may list fewer at once or ask for fewer finds than the rules. A **round** plays a scene, its title on
  the round's screen, with the objects ticked always listed and optionally in the spotlight; its **key** is what an
  episode's Hidden-object round names, behind a Real minigames? node asking about an add-on's rounds. The rules: names
  listed at once, finds, score, power-ups (Secret in the Shadows', or one Hint refilling), the "Not So Fast" lock, and
  where the keys start (another add-on's rounds mustn't share them). The rounds play on Secret in the Shadows' round
  screen, or the add-on's own HUD files (Other files; [ADDONS.md](ADDONS.md#rounds)). **Try in player…** plays one.
- **Speakers** (Cause of Death add-ons): who its people are, for Story UI's Surviving High School look, which colours
  each speaker blue, pink or gray (owner, 2026-12-10). Each look's type (also on the look's own page), a portrait outside
  a look (on its Portraits page), and speakers of named lines without a portrait by name (Person keeps SHS's yellow
  box; Gray is for a thing, such as a phone). Anyone not set is gray; once a look is set, the check names the looks
  still unset. Kept in `speaker_types.json` and packed as the add-on's speaker key ([ADDONS.md](ADDONS.md#speaker-types)).
- **Skin:** a Story UI skin for its lines (Auto wears it in its episodes). **Start a skin** draws plain pieces in your
  colours (boxes, name tab, portrait ring and disc, story object slot, Continue pill: pictures you can replace with your
  own art) on CoD's own faces; or use a skin spec made elsewhere. The page sketches a line, and sets the colours, which
  picture each piece is, the boxes' corners and reach, the tab's geometry, the fonts (CoD's ArialRoundedMTBold, ArialMT
  and Trebuchet faces at 11, 14, 15, 16, 20, 22, 28 or 30, or the skin's own after its font prefix) and Continue's label;
  **Edit as JSON…** reaches the rest (`ui`: CoD's other screens). **Try in player…** installs the add-on and plays a short
  episode in the skin.
- **Help:** the pages its game's Help & About shows before this player's own (owner, 2026-12-17; ADDON_HELP_PLAN.md
  stage 6). Each page is a title and a body; what the player does goes in braces so it reads right with a touch screen,
  a mouse or a controller (`{tap}`, `{pick}`, `{pause}`, or three forms `{Touch the screen|Click|Press A}`), and
  `~game~` is the game's title. **Reads as** shows the page with each input, and names braces the player can't read.
  **Start with the usual pages** adds drafts to edit: How to Play, Rounds (when it has rounds), Controls and About (a
  page titled About gets this player's notice and versions after it). They show only in an add-on game of its own, so the
  check asks for a picker icon and a Title Screen Look ([ADDONS.md](ADDONS.md#help-pages)).
- **Settings:** its pack (the number its settings are kept under), whether Creator episodes can take it as their
  **primary**, the **tag** on its episodes' titles (with the list badge, colour and category), the **frame backdrop** and
  a **Backdrop** choice, **Title Screen Music** and **Look** (a background, a logo and where it sits), the **picker icon**,
  and Cause of Death's presentation switches.

The bar at the foot checks as you go (the problems list shows what to fix). **Pack add-on…** writes the `.exp`; **Install
in library…** packs it and imports it into the episode's library (or one you choose), a rebuild at the same revision
replacing the one there, so an episode can use it and **Preview in player** has it. Raise **Revision** for each release.

**Move to add-on…** beside the asset buttons moves an episode's embedded pictures and sounds into an add-on, and the
episode takes them from it by reference: it gets small, and other episodes can share the files. A file keeps its number
when the add-on has it free (or the same file); otherwise it takes a free one and the episode's references follow it. A
character's own five-face set becomes a look in the add-on, and the character takes the look. Cutscenes stay, follow a
file that takes a new number, and the report says what stayed and why. Undo puts the files back in the episode (they stay in the add-on folder too).

In MCP: `addon_create`, `addon_get`, `addon_check`, `addon_add_files`, `addon_change_file` (rename, replace, remove,
mirror), `addon_set` (identity, tag, flag, frame and side backdrops, title music and look, ambience, slice, icon),
`addon_look`, `addon_speaker` (a look's, a picture's or a name's speaker type), `addon_skin` (start, get, set, font prefix, remove), `addon_round` (scenes, objects, groups, rounds,
rules), `addon_help` (get, starter, add, set, move, remove, preview with an input), `addon_preview_file`, `addon_pack`, `addon_install`
and `project_move_to_addon`. The packer itself is
`exp_runtime.addon_pack`.

## Speaker types (Cause of Death)

Story UI's **Surviving High School** look draws a Cause of Death story in SHS HD's boxes and colours each speaker blue,
pink or gray, which Cause of Death's own episodes don't say (owner, 2026-12-10; GENDER_KEY_PLAN.md G4). A Cause of
Death project says it for its own people:

- **Characters…**: each character's **Speaker type** (Blue, Pink, Gray, or Not set, which is gray). It's who they are, so
  it holds whatever portrait they show. SHS projects don't show it: SHS gives each speaker their colour itself.
- **Speaker names…**: speakers who aren't characters, by the name their lines show: a phone or a radio (Gray), an
  announcer (Person keeps SHS's yellow box), or a one-off portrait speaker (Blue or Pink). **Add the story's speakers**
  lists the story's own.
- Once anyone has a type, **Validate** warns of the characters still unset (`speaker_type_unset`).

The export writes them as the episode's speaker key (resource 10, [SCHEMA.md](SCHEMA.md)); names are keyed in every
language the episode carries. Nothing is written when nothing is set. Art taken from an add-on is typed in the add-on
(its **Speakers** page, [Making an add-on](#making-an-add-on)); the episode's own type wins. The `.expproj` keeps them
as each character's `speaker_type` and the project's `speaker_names`. In MCP: `character_edit`'s `speaker_type` and
`project_update`'s `speaker_names`.

## Story corrections

**Story corrections…** fixes lines already written without changing them: each line is listed as written, and
whatever you type in its **Corrected** column is what players see while Story Corrections is on (Options → Reading);
off, they see the line as written. The episode keeps the written text, so saves made either way load either way, and
an update that only adds corrections carries players' saves over. A line's `{placeholders}` stay as written (the
correction changes the words around them), and two lines with the same text take the same correction.

A correction belongs to the text it was written against: if the line is changed afterwards, the correction is kept but
not exported, and **Validate** says so (`stale_correction`; `unused_correction` for a line removed). Corrections apply
to the export language's text; a translated line shows its translation.

The export writes them as the episode's corrections record (resource 11, [SCHEMA.md](SCHEMA.md#episode-corrections-extension-shshd-runtime)),
nothing when there are none. The `.expproj` keeps them as `corrections`, `{field key: [as written, corrected]}` by the
Translations' field keys; renaming a node renames its keys. In MCP: `project_update`'s `corrections`.

## Episode version

A new project gets a **Pack** number of its own (13001–19999 or 24001–29999, clear of the
games' own), as Episode 1. Two episodes with the same pack and episode
number are versions of one episode to a player's library, so keep it for one story, or give the episodes of a series the
same pack and their own episode numbers. Projects made before v1.3.0 were all pack 30000, episode 1, unless changed, and
keep their numbers; change the pack before sharing one with a Version. MCP's `project_create` picks a number the same way
when it is given none.

## A series

Episodes with the same **Pack** are a series, played in the order of their **Episode** numbers. When a player finishes one, Up
Next offers the part after it (the next number they have, so a part they lack is passed over); after the last there is no offer.

- **Continue a series…**, on the **Series** row, asks for the part before this one, its `.expproj` or its `.exp`, and takes its
  Pack and series name and the next Episode number. You can also type the numbers yourself.
- **Series** is its name, up to 100 characters. The player's lists give a named series a heading of its own, after User-Created
  Episodes. The first part that has a name names it, so parts exported earlier needn't be exported again.
- All its parts are for the same game. Pack 30000 names no series, as every project before v1.3.0 had it: give the parts another
  number (**Validate** says so: `series_pack`).

The `.expproj` keeps the name as `series`, importing an export brings it back, and MCP's `project_update` takes it.

**Version**, beside Pack and Episode, is the episode's version (None, or 1–65535; [SCHEMA.md](SCHEMA.md#episode-version-extension-shshd-runtime)). With one, importing a newer export replaces an older copy of the episode in a player's library instead of sitting beside it; an episode with a game in progress is asked about first. The `.expproj` keeps it as `episode_version` (projects saved before it have none), importing an export brings it back, and MCP's `project` edit takes it.

## Episode description

**Description**, under the title, is the episode's text for the player's episode info card (up to 2000 characters;
[SCHEMA.md](SCHEMA.md#episode-description-extension-shshd-runtime)), as Cause of Death's store listing describes its
own episodes. Its other languages are the Translations' `description` row; a player sees the one for its Preferred
Language, else the project's own. **Price**, beside it, is an optional line for the card's price (what the episode cost
where it was first sold; up to 40 characters). The `.expproj` keeps them as `description` and `price`, importing an
export brings them back (with the description's other languages), and MCP's `project` edit takes both.

## Translated mini-games

**The BREW catch game.** The **Catch game (BREW)** node plays [the BREW games' catch game](BREW.md), in SHS projects with the
`shsbrew` add-on. Put it behind **Real minigames?** asking about the catch game, and give other players a word game. Its settings are the kind (angled: items
fall at an angle, a chance of them at it; sideways: from the left; orbit: round a circle the spread wide), the target, the time
between items, their speed, the player's picture, and the items: a value, a picture and how many. Pictures are BREW picture
numbers from the add-on, the same numbers as its badge icons, whose sizes come from the project's library. The result
is the score, 0 to the target. Branches on it tell the skip prompt where the story parts.

**SHS '11's games.** The Memory and Reflex nodes play [SHS '11's minigames](SHS11.md#minigames), in SHS projects only. Put them behind a **Real minigames?** node asking about SHS '11's games, and give other players something else to do. Memory's rounds each have a cue, a word of 1 to 9 capital letters, a bonus, points a letter, a letter time and a limit. Reflex's rounds are the 13 numbers in [ENGINE_ABI.md](ENGINE_ABI.md#54-shs-11s-minigames-shshd-runtime-services-219-and-220). The result is 2, 1 or 0. Reflex needs the `shs11` add-on unless every right, wrong and skull icon is one of your own pictures (26000 up): then it plays in the HD word game's look on a player without it, with plain bars and gauge, and in either look with it (owner, 2026-11-17). Memory plays with it in '11's own look, or, on a player without it, from SHS HD's art in the HD word game's look with its sounds, as Memory in a word grid's place does (owner, 2026-11-17); a player with neither can't draw it.

**New Rules' minigames.** The **New Rules minigame** node (SHS projects; it needs the `shsnr` add-on) plays a game of New Rules' minigame library in its arena, as King of Diss and Dancing Queen call them: Rhyme, Rhythm, Dance steps, Beat boxing or DJ Fever, with a target score (7, 6, 5, 7 and 3 in the stories) and an intro. It needs no **Real minigames?** node: a player without the arena (or with Use Translated Mini-Games off) plays the translators' fallback instead, a speed diss of timed choices from your rhyme families for Rhyme, an SHS word game with your good and bad words for the others. The score goes in its result variable either way, passed at the target or more (a word game gives the target when passed, one less otherwise). Ask to Skip Mini-Games offers its outcomes before an arena game. After time's up, the arena's score waits for OK, as New Rules' does. A scene running beside the library must stay under 26,942 instructions and 29,396 data words.

**High School Story's bubble game.** The **Bubble game (High School Story)** node (SHS projects; it needs the `shshss`
add-on) plays a round of HSS's vocabulary bubble game ([ENGINE_ABI.md](ENGINE_ABI.md) 5.6d): word bubbles float out in waves
and the player drags each onto the corner target whose headword it is a synonym of. Its **round** is HSS's own round settings
(word packs, launch points and timings) with the three star scores and the most; **best** (the player's best so far, marked on
the score bar) and **tutorial** (1 to offer the tutorial) are expressions. The score goes in its result variable. Put it behind
**Real minigames?** asking about the bubble game: a player without it answers 0.

**Claire Hart's rounds.** The **Hidden-object round (Claire Hart)** node (CoD projects) plays one of Claire Hart Classic's
hidden-object rounds from the `chcrounds` add-on, as its cases do ([ADDONS.md](ADDONS.md#chcrounds-claire-hart-classic-rounds)):
12 objects to find in the round's scene, its story objects among them, the free hint and the power-ups (the player's Power-Ups
setting), then its Level Summary. Its **round** names it by its original episode and place: the episode's number x 10 + the round,
so E001's first is 11 and E018's third is 183. The result is the round's total score; the story has one outcome, so a branch on
it is a bonus, never the plot. Put it behind **Real minigames?** asking about Claire Hart's rounds: a player without
`chcrounds`, or with Use Translated Mini-Games off, answers 0 and should take a line saying what Claire searched instead (the
cases' own stand-in: "Claire searches the Office."). Adding the node declares `chcrounds` when the library has it.
A round of Secret in the Shadows is 20000 + case × 100 + part × 10 + the round (case 1 part 1's third is 20113), played from
the `ch2rounds` add-on as the sequel plays it; put it behind **Real minigames?** asking about Secret in the Shadows' rounds
instead. The player's **Round Style** may play either under the other's rules.

**Real minigames?** stores 1 where the player plays the game it asks about and 0 elsewhere, which should take your other path. Its **Asks about** list has ten: the X360 games (slot machine, leash, jewel puzzle, Diss Practice), the Diss Battle, SHS '11's games, the catch game, (CoD projects) Claire Hart's rounds, Secret in the Shadows' rounds and an add-on's rounds, High School Story's bubble game, and two that aren't games: whether High School Story's **Cast Couples** and **Date Salvage** switches are on for the episode (1 where they are). Each has its own question, since a player may have one and not another (an SHSHD Runtime from before the Diss Battle has the other X360 games). A project with a game not behind a question about it is refused.

## Storyboard cutscenes

A storyboard plays stills with a window moving across them, overlays growing or sliding in, and sounds at their moments, then holds for a press. Day of Diss's opening is one ([X360.md](X360.md#day-of-disss-opening)).

1. Add a **Cutscenes?** node, and a condition on its result, so that other players go straight on.
2. On the yes side, add a **Storyboard cutscene** node, and choose **New or edit timeline…** in its properties. To fade out of it, put a **Screen transition** just before it: that runs as the last press ends it.

The timeline's tables hold, with times in milliseconds:

- **Shots:** a picture, its start and end, and the window that fills the frame at each end, with an optional ease out. A shot stays up until the next one starts. A window the frame's own size draws sharpest and fastest, so scale pictures to the frame's height.
- **Overlays:** a picture, its start and end, and its centre and size at each end. Once started, it stays to the end.
- **Sounds:** a moment and a sound. Each plays once.

**Other frame shapes.** A phone's frame may be taller than 3:4 (up to 9:21) and a landscape 4:3 frame wider. **Tallest frame height** (at the frame size's width: 1792 for 9:21) and **Widest frame height** (576 for 4:3) say what your pictures serve; leave them at the frame height and 0 for a 3:4-only cutscene. Each shot then has a **Fit**: **Crop** draws its window at the tallest shape and cuts it about its centre to the frame's, so draw such pictures tall; **Height** draws its window at the frame size's shape and, in a taller frame, narrows it about its **Anchor** (picture pixels; **Anchor to** moves it as the window moves), or widens it in a wider one. **Min width** keeps a Height window at least that wide by zooming out instead, so two people side by side stay in a 9:21 frame, and **Min width to** makes that grow as the window moves (a reveal that widens as it pans). An overlay may **follow** a shot (its number, from 1), staying on the same place in its picture.

**Holds at** is where it waits for a press or Autoplay, so a title card belongs there. With **Goes on by itself at its hold** it waits for nothing and goes on there, as an opening that runs the length of its music. **A press jumps to** is where a press before that goes, playing any sound exactly at that moment. **Fades** put black over the whole frame, from one opacity to another (in percent) between a start and an end, one after another; the last one's stays, so a fade to 100 ends on black. **Follows the music** keeps the clock on a track's position, so sounds land on its beats. Start that track in a **Music** node just before.

**Preview from selected node** plays it. Cutscenes play in SHS and, since v1.2.0 (F5), Cause of Death stories, and the player's picker preview uses the held picture when an episode has no title card.

In MCP: `asset_save_cutscene` embeds or replaces a spec, in the format described in `cutscene.py`.

## Preview

**Preview in player** runs the compiled episode in the shared desktop player
with an imported game library and temporary saves. **Preview from selected
node** starts there with freshly initialized state. **Restart preview after
edits** recompiles and restarts the preview after an edit; it does not patch a
running VM or retain its old variables. The source library and its saves stay
unchanged. Import exported stories into a player library to test the normal
end-of-episode menu and select another story through its existing picker.

## Live editing with a model

Open a saved `.expproj` inside your [MCP client's workspace](MCP.md). When the
status bar says **MCP: live editing ready**, the model reads your unsaved edits
and its changes appear in the graph and inspector immediately. Each model
transaction is one undoable edit; **Undo** and **Redo** work across human and
model changes. **Save** writes the shared document to disk. Autosave recovery
also retains accepted model edits.

The model must reread if you change the project after its last read. It cannot
edit while you have a modal dialog open or are dragging a card. Only one
desktop window can own a project. If another program changes the saved file,
use **Save as** to retain your draft or reopen the file to use that program's
changes. Closing the project returns MCP to the saved file; a disconnected
desktop is reported as an error rather than silently overwritten.

The conversation remains in your MCP client.

## Coverage of the original episodes

`exp_runtime.creator.coverage` classifies every host service that a static scan
of SHS SD (97 episodes), SHS HD (187) and CoD (74) found: the node kinds that emit
it, an equivalent the creator uses instead, a native no-op, or still pending.
`tests/test_creator_coverage.py` compiles every claimed kind and fails when the
pending set changes. Set `SHSHD_COVERAGE_LIBRARIES` to imported library folders
(separated by the platform's path separator) to rescan local episodes for any
unclassified service. None is pending: every service the scanned episodes call is
emitted by a node kind or reached through an equivalent.

## SHSHD Runtime presentation

SHS projects can use four presentation features this runtime added for its
translated games. They are not native: the export declares them in resource 3
([SCHEMA.md](SCHEMA.md#presentation-extension-shshd-runtime)), and an app
without them shows the episode as SHS does. CoD projects reject them.

| Option | Where | This runtime | Other apps |
| --- | --- | --- | --- |
| Second speaker, their expression | A dialogue line with a portrait; the second speaker is a reusable character with a portrait | A portrait on each side and the speaker's name centered between them; the box is gray unless both share a blue or pink colour. For a title such as "Allison and Paige", rename the first speaker around the line | The first speaker alone |
| Bubble color | A named line without a portrait (a speaker name only) | Blue, pink or gray | The yellow named-line box |
| Emoticon | A dialogue line with a portrait; images from **Emoticon images…** | Lightning, sweat, anger, heart, exclamation or question over the speaker | Nothing |
| Then loop | A Music node; an embedded MP3/WAV | The track plays once, then the loop repeats without a gap | The track alone, repeating by its looping flag |

A line sets SHS global numbers 31310–31312 and 31410 (service 54) while it is
up and clears them after it, so score and property-flag nodes cannot use those
owner-0 keys in an episode that uses the matching option. An intro always runs
into the same loop. The emoticon images are part of the project (format
version 3; older projects upgrade on opening). Bring your own images: the
creator ships none.

### Surviving Hollywood's journal, details and stat pages

These came with the Surviving Hollywood translation and work on any SHS project (owner, 2026-11-17). **Set quest** also
works in Cause of Death projects (their Case Journal); Journal updated and the journal's stats stay SHS's.

- **Set quest** sets quest 0-63 in the pause menu's **Quest Journal**: a title and its lines (the node's text, one per line,
  `$USR` and other stored texts filled in). An empty title takes the quest off. **Quest journal…** picks up to eight stats the
  journal lists first, each a label, an owner-0 property (kept by **Score / property** nodes) and a prefix (`$` for money).
  The keys are the episode's own, so two episodes never show each other's quests. Other apps keep the texts and show nothing.
- **Journal updated** is a scene label saying so ("Quest journal updated" unless you write other words), with an icon and a
  sound if you like, as Hollywood shows it.
- A choice's answers take a **Detail**: a smaller line under the answer, as Where to?'s opening hours. Other apps show it after
  the answer.
- A choice's answers take a **Hint** for **Choice Hints** (`hint` in the schema and MCP: `right`, `wrong`, `better`, `worse`, or
  none): Right and Better show green, Wrong and Worse red. It compiles to a silent mark (service 79 with 7990–7993, which
  plays nothing here; other apps may log a missing sound). With none, the hints work the answer out as they do for any
  story: score notices ("Score Up!"), relationship changes, right/wrong sounds, other notices (amber: "changes something"),
  and, since a story made in the Creator asks for it (`creator`, or CoD's `choice_loops` in its presentation record), an
  answer that only brings the player back to the same question with nothing changed is wrong, the others right. A run of
  quick picks (at most two lines between them) counts as one puzzle: a wrong set that starts over at the first pick marks
  each pick, and a pick after a wrong one shows every answer red. A menu that remembers what was looked at (a variable set)
  is not a puzzle and stays unmarked. See `reference/CHOICE_HINTS_PLAN.md`.
- A word grid's **part_score** setting stores the most letters of one word the player traced in place (service 224), for a
  middle outcome after a missed word, as Glamlet's soliloquy has. Other apps stop at it, so it counts as this runtime's own.
- **Fill with stat changes…** on a Message node writes a `Stat changes` page, a line per property you pick. A `{+expression}`
  placeholder (in any text) shows `+` before a rise: `Looks: {+prop(0, 501)}` reads `Looks: +3`, `Looks: -2` or `Looks: 0`.

**Browse library images…** names Surviving Hollywood's pictures from its add-on (`shshw`): each portrait by the demo's number,
the same facing left, its eight silhouettes and its backgrounds by sky, listed first; MCP's `asset_list` names them too and
finds them by name. Take one by reference (**Use from add-on**) for a character's portrait. Claire Hart Classic's (`chc`, CoD) are named the same way from its spec: each portrait as its character and face ("Will Yu, Surprised"),
each scene, track and story object by name (`assets.claire_hart_labels`), and its 185 looks first, as "look Claire" at
30000 + 5 × the look, each shown by its Normal face, for a character's portrait (`assets.addon_looks`: the CoD profile's
`LOOK_BANKS`; a look is used from the add-on, never copied).

### Optional art

**Optional art…** (SHS projects) lets an optional add-on stand in for your own pictures while a player has it and its switch
is on: Surviving Hollywood's pictures by number (**Use SHW Art in Preview**, called Hollywood Art until 2026-11-19), or a DSi location for each of your backgrounds (**DSi
Backgrounds**; the DSi's two screens, as its own stories show them, once every background the episode can show has one). The
add-on is never required: players without it see your pictures. The export writes the map into resource 3
([SCHEMA.md](SCHEMA.md#presentation-extension-shshd-runtime)), and MCP's `project_update` takes it as `optional_art`.

## Calendars

**Calendars…** (SHS projects; owner, 2026-11-17) runs a story's events over school days, as the BREW games do. Each calendar has:

- its first date (with its weekday) and last, at most 120 days; its school days (Monday, Wednesday and Friday to begin with,
  any you like); when its day starts and ends (7:30 AM to midnight to begin with);
- a date card for each new day (`Friday, November 9`, with an optional title under it) and, if you like, week cards (`Week 2 of
  13` over that week's dates);
- an **After the calendar** node, where the story goes when it runs out (none ends the episode);
- a table of events: a name, the node it starts at, when (once, weekly on chosen days, or every school day between two dates), a
  time, timed with a length or any time in its half hour, **First** (wins its half hour), a badge icon (the clock, SHS's own
  3100-3127, or one of your pictures), a condition, and whether it shows a badge (`3:00 PM - Practice`).

**Start calendar** starts one: one runs at a time. Each half hour, its timed events run one at a time (a First one before the
others, then in the order they were scheduled), then its untimed ones; an event whose condition is false when its turn comes is
skipped. Each event ends with **Back to the calendar**. **Free time preset** adds a choice of activities on every school day.

While playing: **Schedule event** adds one (from the table, or any node with its own name and time) on a day given as an
expression (`day()`, `day() + 2`, `date(11, 9)`, `next_weekday(5)`); **Cancel event** takes an event's waiting occurrences off;
**Set the clock** and **Skip ahead** move the time; expressions read `day()`, `weekday()`, `minute()`, `date(m, d)`,
`next_weekday(w)`, `days_between(m, d, m, d)`, `event_first("name")` and `events_between(from, to)`; a Scene label can take its
icon from an expression. **Run due events** runs the events due since the last check here and now, each inside this scene, and
**Run a scene and come back** runs another scene until a **Return** node: these two use service 223, so an episode with them is
SHSHD Runtime's only. A calendar otherwise uses native services, so its episode can still go to the original apps.

The calendar keeps its state in the numbers multi-scene stories use (owner -30000), so saves, Skip Ahead and Undo need nothing
new. The playtest state and MCP's `calendar_preview` show its days and events; `project_update` takes `calendars`.

## SHS HD side panels

Faceplace and Decision Tree nodes target SHS HD and are rejected in CoD projects,
whose game would stop on them. Android 1.0.9's dispatcher takes its default path
for services above 100, so an export should play there without the panels; the
other original builds are unverified.
In this runtime a panel appears once the story enables it. Each episode other than
Football Star has its own tree (`dtview/<episode sha256>.json` in the library),
never locked, and every tree scene saves the game so the player can warp to it.

Tree scenes and results alternate on every graph path, as `SHSDTView` expects:
a scene of a waiting type (1209–1223) takes one Tree result, by index below its
number of results, before the next scene or join; types 1202–1208 go straight on.
Answer a choice into one result node per answer, and the tree labels each branch
with the answer the player saw. A branch condition (75–104) is one of Football
Star's native tests of its own tracked state; other episodes decide branches with
their own conditions and results.

## Debugging

**Debug** uses the production VM without requiring a window or base art. Step
by source node, run to comma-separated breakpoint IDs, inspect/change numeric
variables, submit actual inputs and advance the clock. It shows native PCs,
pending frames and minigame state. A missing base resource cannot be diagnosed
visually in this headless debugger; use player preview for layout and audio.
Unknown services and opcodes still stop explicitly. The debugger never inserts
a winning minigame result. MCP additionally exposes grid pointer phases, and plays and skips every translated
mini-game and cutscene as the player does ([MCP.md](MCP.md#translated-mini-games-and-cutscenes-shshd-runtime)).

[![Story debugger stopped at the example's choice, showing its options, timer, program counter and input controls.](images/creator/debugger.png)](images/creator/debugger.png)

The debugger is waiting for the same choice shown above. Enter `0` to choose
the first answer, or use **Advance clock 1s** to exercise the timeout.

## Scenes, translations and existing EXPs

Assign different **Scene group** values to split a story into scripts. Native
resource 25001 initializes characters/state; multiple groups are assigned
resources 25002 onward and connected using service 10 followed by HALT.
Multi-scene numeric variables use the reserved authoring owner `-30000`,
with key `-1` for the next node and nonnegative keys for variables. Do not use
that owner for explicit Score/property nodes. Single-scene projects retain
initialized script-memory variables. Native scene loading clears its usual UI
and expression history.

Translations cover title, dialogue, choices, character names and minigame text.
The EXP holds all five metadata titles and **one compiled story language**,
selected in Translations or with `--language`, and **carries the others**
(owner, 2026-11-17): every other language with translations goes into the file
as its languages record (resource 6,
[SCHEMA.md](SCHEMA.md#episode-languages-extension-shshd-runtime)), and the
player's **Preferred Language** (English, Français, Italiano, Deutsch,
Español: Options › General; until 2026-11-18 a Story Language of its own) shows the story
in it where the episode has it, in the HD presentation, as SHS '11's Italian is shown. One export plays
in all its languages; `--language` only picks the one compiled. Missing
translations fall back to the authored text, field by field. The player finds a line by its words, whatever their case
and punctuation, so two lines with the same words show one translation: Validate warns when theirs differ; Diagnostics warns
about text in any language that Latin-1 can't hold. Story
text uses Latin-1; title metadata uses UTF-8. Translated grid alphabets and
words must still agree.

[![Translations dialog with French title, dialogue and choice text alongside the authored English originals.](images/creator/translations.png)](images/creator/translations.png)

Select a language to edit its text alongside the originals. Empty translation
cells keep the original text.

**Import EXP** restores high-level graphs from this creator's exports. For an
older/original EXP it produces a graph of native basic blocks, retaining every
resource and instruction, including unknown calls. Select the project game
before importing because the native container does not identify it. Native
blocks expose instructions and data words; packed-text candidates can be edited
within their original allocation after checking the word address. Instruction
counts and data-bank lengths remain fixed to preserve branch/callback addresses.
These are native block edits, not inferred dialogue/choice decompilation.

```sh
uv run --locked python -m exp_runtime.creator imported.expproj \
  --import-exp original.exp --game cod
uv run --locked python -m exp_runtime.creator story.expproj \
  --language fr --export story-fr.exp
```

The project schema is version 3 and migrates version 1 and 2 documents on read.
Exports include optional resource 2 with `EXP-RUNTIME-AUTHORED\0` followed by
versioned JSON: graph, source locations and variable/character mappings.
Embedded image bytes stay in their own resource records; private library paths
are omitted. The native scripts do not depend on this extension. Imported
original archives retain their resources rather than acquiring a guessed graph.

## Export for an original app

The original apps select episodes through their own catalogs. They do not have
the runtime's general-purpose EXP import picker. **Original app export** creates
a replacement for an existing episode slot:

1. Choose an existing EXP from the matching original game that is already
   present in that installation's catalog.
2. Save the replacement to a separate location. The compiler keeps that EXP's
   pack and episode IDs and writes your authored story, title and images.
   It leaves the reference file and your project's assigned IDs unchanged.
3. On a compatible installation, back up its episode and save data, then place
   the replacement where that catalog expects the existing EXP, using the
   expected filename. Access to the app's episode storage is required; this
   step depends on the device, platform and installation.
4. Start that episode from the beginning. An existing save's script positions
   belong to the old story and cannot be reused with the replacement.

The original apps can't read add-ons or run this runtime's own mechanics, so:

- **A project using a mechanic is blocked,** with the explanation of which: the translated mini-games, the X360 games, SHS '11's games, the BREW catch game, storyboard cutscenes or story-object pictures, including an imported episode whose scripts call them.
- **A choice option with a condition is blocked,** because the original apps hide the option above it instead ([ENGINE_ABI.md](ENGINE_ABI.md#46-services-14-ordinary-choices)). Put a Branch before two choices.
- **A project that only takes pictures and sounds from add-ons is blocked with an offer** to pack them into the `.exp`, from the selected library. Your project stays as it is. Headlessly, that's `--pack-addons --library PATH`.

[Presentation features](#shshd-runtime-presentation) aren't blocked: other apps ignore them and show the episode as they do.

This flow does not create native catalog entries, install files on a device,
or repackage/sign an APK or IPA. The original catalog may still display the
old episode name. Bundled episodes can have special app-bundle lookup paths;
putting a replacement in the downloaded-episode folder is not sufficient for
those slots. Prefer a downloaded episode when testing.

The equivalent headless export is:

```sh
uv run --locked python -m exp_runtime.creator story.expproj \
  --native-slot /path/to/original/Existing_Episode.exp \
  --export /path/to/replacements/Existing_Episode.exp
```

### Native compatibility evidence

The compiler uses the native entry script ID `25001`, literal CSPUD records,
KiWi v2 instruction encoding and recovered host-service argument contracts.
Ghidra inspection covers the resource loaders and game host calls. A separate
ARM emulation check runs authored exports through the actual KiWi loader and
interpreter from each supplied reference binary:

| Profile | KiWi loader | Interpreter | CSPUD loader |
| --- | --- | --- | --- |
| SHS Android 1.0.9 (`libshs09.so`) | `00057068` | `00055ce0` | `0005e4c0` |
| SHS iOS (`Surviving_HS`) | `00010e9c` | `00011410` | `00017334` |
| CoD iOS (`CoD`, ARMv6 slice) | `0000d53c` | `0000cb8c` | `00007250` |
| SHS HD 1.4.38 (`Surviving_HS`, armv7) | `0000f87c` | `0000efe4` | — |

`tools/test_creator_native.py` pins the SHA-256 identities of those binaries.
It checks 63 SHS programs per platform (124 scene scripts) and 55 CoD programs (92 scripts), covering comparison
operators, choices, arithmetic/boolean control flow, initialized variables,
the presentation, audio, input and minigame argument frames, and the story
services added for translated episodes (formatting, game-state reads, speakers,
stored texts, character changes, the portrait picker and vibration) and, for
SHS, the Faceplace, Decision Tree, loading and survey frames. Each story-service probe also runs split into one
scene per node, so every scene script a story reaches is checked, scene links and multi-scene variables included;
the harness keeps the numeric properties those scripts store and read. `tests/test_creator_coverage.py` fails when
a service the creator emits has no probe. Native yield arguments and script memory must match
the production Python VM. The harness supplies stream I/O, allocation and
host callback results. It does **not** run the original UI, timers, image
decoder, catalog installation or OS integration.

For SHS HD the harness also runs the build's own host dispatcher,
`SHSScript::syscall`, on every yield's live VM and checks that it reads only words
inside the frame the creator pushed. The code of `SHSScript`, `CSKiwiEngine` and
the build's string classes runs, with the harness doing their C library calls, so
formatting reads its real pattern and values. `GameModel::getTopMostUI` returns a
zeroed stand-in panel, so the dialogue cases read their text and character. Every
other call (UI methods, the rest of GameModel, the entity table, Objective-C)
returns 0 at once: words a UI element reads later are not traced, and nothing is
drawn. The report lists the words each service's case read. CSPUD compatibility is based
on the inspected native loaders and the format's round-trip tests, not an
emulated app launch.

With a matching locally supplied binary, developers can repeat the optional
check without adding Unicorn to the player dependencies:

```sh
uv run --locked --with 'unicorn>=2,<3' python tools/test_creator_native.py \
  --profile cod-ios --binary /path/to/CoD
```

Use `shs-hd-ios`, `shs-ios` or `shs-android` with the corresponding binary for the other
profiles. No original code or assets are included in the tool. Original-app
playback is still a required verification step before claiming complete native
compatibility; a compatible installation is not currently available for it.

## Python API and package boundaries

`shshd-runtime-creator` contains the headless document model and compiler and
depends only on `shshd-runtime-formats`. Its `[desktop]` extra adds Qt for Python
(`PySide6-Essentials`), the existing desktop player and both game adapters. The
umbrella's `[creator]` extra selects that complete editor. Ordinary player
installs and desktop/iOS player bundles exclude the creator and Qt.

`python -m pip install --find-links ./wheels "shshd-runtime[creator]==1.2.2"`
installs the visual editor from a release's wheels. Source checkouts and locally built wheels support
the same authoring API.

```python
from pathlib import Path
from exp_runtime.creator import Project, load_project, save_project, export_project

project = Project(title="My episode", game="cod")
project.node("start").text = "A new story begins."
save_project(project, Path("story.expproj"))
export_project(load_project(Path("story.expproj")), Path("story.exp"))
```

Headless export does not load Qt or the game library:

```sh
uv run --locked python -m exp_runtime.creator story.expproj --export story.exp
```

The general `exp_runtime.formats.encode_exp({resource_id: payload_bytes})`
writer and `Metadata.to_bytes()` also work independently of the creator. The
writer emits deterministic literal records; it does not preserve an existing
archive's compression, aliases or physical layout.

## Remaining compatibility limits

Full playback and installation in original apps still require a compatible
installation. The native harness verifies loaders, instructions, memory and
yield frames; it supplies host callbacks and cannot prove original UI behavior.
The creator inherits documented runtime presentation/audio limitations; it does
not add original fade/channel semantics or complete animation parity.

**End episode** compiles to the existing native service 7 and uses the normal
episode-exit/menu flow in both games. Players choose another story through the
existing episode picker. No custom next-episode instruction or playback metadata
is required. See [the native exit contract](STORY_SERVICES.md#episode-exit-services-7-and-63).

Earlier unreleased **Next episode** nodes load as ordinary endings. Their
optional closing text/title and translations are preserved as a Message node
followed by End episode. Their old pack/episode target no longer triggers an
automatic handoff or a separate prompt; the player selects the next story.

Each script is limited to 32,767 instructions and less than `0x7000` data words;
projects support at most 998 scene groups and 199 characters plus the narrator.
Editable native imports are bounded by project/resource limits and do not
relocate unknown native pointers. No original game content is bundled.

## Standalone builds and MCP

Releases from v1.1.0 carry **SHSHD Runtime Creator** downloads for Windows, macOS and Linux, beside the player
(owner, 2026-11-17; [DISTRIBUTION.md](DISTRIBUTION.md#creator-downloads)). Extract it and open it as you would the player;
its first launch needs the same extra step ([First launch](DISTRIBUTION.md#first-launch)). It finds the player's library
in the player's own data folder, previews in the bundled player, and is its own MCP server:
`"SHSHD Runtime Creator" --mcp --workspace FOLDER` ([MCP.md](MCP.md#the-standalone-creator)). The creator also ships as the
`shshd-runtime-creator` wheel, and CI tests it there. The player downloads (desktop, Android and iOS) exclude the editor,
Qt and MCP server dependencies.

For automation, the optional **creator-mcp** extra runs a stdio MCP server using
the same model/compiler and debugger. See [MCP.md](MCP.md) for installation,
workspace setup, tools and a client configuration. It is independently usable
without Qt; the shared player and pygame provide isolated screenshots/audio previews.
