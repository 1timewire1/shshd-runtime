# SHSHD Runtime v1.2.0

**This release brings Claire Hart to Cause of Death: Claire Hart Classic's 107 cases and Secret in the Shadows' 51,
translated with their real hidden-object rounds. It also lists every add-on game in the game chooser, adds trophies,
History, Save and Load Progress and Skip Promos, and lets the Creator make add-ons of its own.** Your libraries and
saves from v1.1.x carry over: no re-import needed.

## What's new

### Claire Hart

The Claire Hart games come as add-ons for Cause of Death. Import their zips (the Add-ons folder) with Add Content, from
your own copies of the games' files; no game files are included.

- **Claire Hart Classic** (107 cases): every case as a Cause of Death episode, in Classic's own look: its speech
  bubbles and screens (Story UI), Claire as narrator in her portrait ring, the story objects Claire finds shown in the
  dialogue box, backdrops dimmed as the game drew them, and its title screen and tune.
- **Secret in the Shadows** (51 cases): the sequel's cases with its own dialogue box and screens, every speaker's
  face, its story photos, and the **Case Journal** in the pause menu as the game's own notebook. It opens at the newest
  part over the paused story, a page at a time on a phone and the whole book on a tablet or computer.
- **Real hidden-object rounds** (the optional Rounds add-ons): Classic's rounds with its four Power-Ups, the hint
  orb, combos and the Level Summary's stars; the sequel's with close-ups, multi-part objects, the Gold Key, the Psychic
  Sensor and spotlight rounds. Pinch to zoom, and a round saved midway resumes exactly. **How To Play** behind each
  round's "?", Classic's told by Claire as narration. **Round Style** plays either game's rounds under the other's
  rules and screen.
- **Case trophies:** a case finished in one play with its rounds averaging four stars or more earns its trophy.
- **4:3 Layout:** turn a phone or tablet sideways (or widen the window) and a case shows in its own 4:3 frame, its
  menus too, as the games did.
- Each case's description and price from the original store are on its info card, and Now Airing lists them by
  their original release dates.

### The game chooser and each game's settings

- **The game chooser lists the add-on games:** SHS and Cause of Death first, then SHS '07, '08 and '11, New Rules,
  the Xbox 360 prototype, Surviving Hollywood and both Claire Hart games, in a row you can drag, with **All Games**
  showing them all. Opening one opens its library as that game, with its own title screen, tune and episodes. Start
  In and Last Played take them too, and the main menu's More Games button leads back to the chooser.
- **Each game keeps its own settings** (Story UI, Backdrop, Title Screen Music, Choice Hints, Ask to Skip
  Mini-Games and more). Add Content in the chooser's Data Management sorts episodes and add-ons into the right game,
  asking only when it can't tell.
- **Recently Played** in the games without air dates (New Rules, '07, the X360 prototype): what you played, latest
  first, then what you haven't yet. **Now Airing** now has '08, '11 and Surviving Hollywood by their own dates.

### Playing

- **Trophies:** an episode earns its trophy when it shows its own verdict for the best result ("You got the perfect
  score!"), 407 episodes reviewed one by one; a bundle's chapters earn theirs one by one. They show beside the play
  button and on the tiles. **Show Trophies** (Extras: Show Earned, Show All, Off) and a count, "Trophies: 42 of 407",
  that opens a list of those still to earn. **Mark Trophies** in Data Management ticks them by hand.
- **Bonus Scenes** (Extras): Off, Ask or Always Show, for a bonus scene your score missed.
- **History** in the story's pause menu (or the H key): the last 100 lines and the answers you picked. With Allow
  Undo on, tap a "You chose" entry to go back to that choice.
- **Save Progress and Load Progress** in the pause menu: a saved game of your own beside the autosave, with **Load
  Save** on the episode's New Game / Continue popup.
- **Skip Ahead over read lines:** Allow Skip Ahead is now Off, All Lines or **Read Lines Only**, which stops at the
  first line you haven't read.
- **Show Read Lines** draws lines you've read before in softer text; **Show Picked Choices** ticks answers you've
  picked before.
- **Skip Promos** (Options → General): choose which kinds of promo lines to pass unseen (Ad Intros, Store Plugs,
  Social Media, Other Games, Announcements, Next Time & Sneak Peeks, Sign-offs), in every game. It replaces Skip
  Ad Intros and Skip Upsell Intros, and your choices there carry over.
- **Choice Hints on many more choices:** a hint now looks past Claire Hart's rounds and New Rules' arena; the X360
  prototype's reactions, Surviving Hollywood's tones and stats and the BREW games' relationships count; an answer
  that changes something without a clear right or wrong shows amber; and typed answers are hinted in every game.
- **SD Portraits** (Extras, SHS): draw portraits in their standard originals, everywhere or only for the 54 the HD
  release redesigned. **SD Background Tints** keeps the noir and tinted scenes of two stories in HD.
- **Better HD art for standard episodes:** 187 more portraits and 43 more backgrounds, and 40 pictures recreated to
  match a standard scene that looks different on purpose. **Updating HD Art** runs once after you update.
- **Full screen on a computer:** Alt+Enter or F11 fills the display without changing its resolution.

### The episode creator

- **It makes add-ons:** **New add-on…** opens an add-on in its own window for backdrops, portraits and their looks,
  music, sounds and fonts, a Story UI skin, and hidden-object rounds built from layered pictures. It checks, packs
  and installs it into your library. **Move to add-on…** moves an episode's pictures and sounds into an add-on.
- **Claire Hart Classic as a base:** a Cause of Death project can take Classic as its primary add-on and get a
  case's look, with Classic's scenes, looks and rounds.
- **Description** and **Price** for the episode's info card, and each answer's **Hint** (right, wrong, better or
  worse) for Choice Hints.
- Storyboard cutscenes in Cause of Death projects, and new MCP tools for all of the above.

## Fixes

- **A Cause of Death save made mid-line could be set aside as corrupt** after Story UI changed. It now loads, the
  line laid out again from where you were reading.
- **Main menus ran slowly on phones** (20-32 fps on a Moto g54); an idle menu now draws at full speed.
- **The pause and Options pages glide after a flick** on touch screens, as the episode lists do.
- **An SHS '11 quiz that timed out stopped the story.**
- **A fast drag on a word grid skipped cells.**
- **The Xbox 360 Diss Battle's music jumped** where it looped.
- **Memory is let go when an episode ends**, and a long episode no longer piles it up.
- **Choice Hints no longer freeze a choice** or slow its frames on phones.
- **A timed choice reached by Skip Ahead or Undo** waits for the screen before its clock starts.
- **Back Up Progress now keeps your trophies and the lines you've read**, as Sync does.
- **A sync cut short** no longer leaves half-received files in the library.
- **Back Up Progress and Sync failed on a save dated before 1980.**
- **The episode lists ran under a phone's status bar**, and a letter notice ran off a tall screen's edge.
- **The Creator's MCP couldn't set a project's settings** (its `project_update` options); the Creator's window was
  never affected.
- **iPhone and iPad:** a notice now names a folder as the Files app shows it ("On My iPad / SHSHD Runtime /
  SHSHD Runtime Backups"), not by the app's internal id.

## Upgrading

- **Saves:** v1.2.0 saves are a newer format. Saves from v1.1.0 and v1.1.1 load as they are. v1.1.1 keeps a v1.2.0
  save rather than deleting it, but can't load it, so Back Up Progress first if you might go back.
- **HD art:** the first time you open SHS after updating, **Updating HD Art** runs once (about a minute on a
  computer, several minutes on a phone).
- **Settings:** each game now keeps its own. Your shared settings carry over as each game's starting values.
- **Add-ons:** the Add-ons folder holds every set's full zip; its **updates** folder holds only what changed since
  v1.1.1, so you don't have to download whole sets again. The Claire Hart zips are new.

## Downloads

- **Windows, macOS, Linux:** `shshd-runtime-<version>-<platform>` archives. Unzip
  and run SHSHD Runtime. Builds are unsigned (macOS: ad-hoc signed, not notarized): the first time, right-click
  the app and choose Open on macOS, or More info, Run anyway on Windows.
- **Episode Creator:** `shshd-runtime-creator-<version>-<platform>` archives, for the platforms whose build passed.
  Its first launch is the same as the player's.
- **Android:** `shshd-runtime-<version>-android.apk`, for Android 7.0 or newer. Sideload it; it isn't on the Play
  Store. It installs over v1.1.x and keeps your data.
- **iOS:** `shshd-runtime-<version>-ios-arm64-unsigned.ipa`. It's unsigned: sign it with your own Apple ID
  or a signing tool before installing.

Each download has a SHA-256 checksum beside it.

See CHANGELOG.md for the full list of changes.
