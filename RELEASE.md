# SHSHD Runtime v1.3.0

**This release adds Search, Favorites, Up Next, Dark Mode and text sizes, and a Report a Problem page. Your progress is
also better protected, after a full check of the whole app.** Your libraries and saves from v1.2.2 carry over: no re-import
needed.

## Before you update

- **Phones and tablets: install the new version over the old one.** Never delete the app first: that deletes your
  libraries, your saves and your backups, which are all in the app's own folder. To be safe, use Back Up Progress first
  (Options → Data Management → Progress) and copy the backup off the device. From this version on, **Save a Copy** does
  that for you.
- **Android: the app couldn't tell you about this version.** Its update check never worked up to v1.2.2. From v1.3.0 on it does.
- **The first start is slower, once.** Each story you've started is counted again in the background, so some
  percentages change: lines nobody could reach no longer count, and lines it had missed now do. Nothing you've read is
  forgotten.
- **Going back to v1.2.2 isn't supported.** It opens the same library, but doesn't know your Favorites, and it can't restore a
  backup that holds mini-game scores.

## What's new

### Finding and picking episodes

- **Search:** the magnifier in Episodes On Demand, Now Airing and All Episodes finds a title as you type (F on a keyboard).
- **Favorites:** tap the star beside an episode, and sort any list by Favorites.
- **Up Next:** when an episode ends, the window that follows offers the next one: by Reading Order in Surviving High
  School and Cause of Death, by its own list in an add-on game. The Football episodes lead into each other, as do Magic School and Battle of the Schools. Nothing starts by itself (Options → Reading, on the main menu).
- **Restore** (in Play/Resume, and an arrow in Episodes On Demand) now says which episodes you're missing, set by set, and which translated stories have a newer version.
- **My Stats** (Options → Marks, on the main menu): episodes finished, lines read, trophies and favorites, game by game.

### Reading

- **Dark Mode** (Options → Display): Surviving High School's and Cause of Death's menus, dialogue and choices on dark cards.
- **Text Size** and **Menu Text Size** (Options → Display): Small, Normal, Large or Extra Large, for stories and for menus.
- **Choice & Answer Hints** mark an answer with a shape as well as a colour.
- **In This Player**, a new page in Help & About, says what this app adds and where to find it.

### Your progress

- **Save a Copy** puts a backup outside the app on a phone or tablet, and **Choose File** in Restore Progress brings one back.
- **Edit Names** (Options → Data Management → Progress): change a name you typed without replaying the episode that asked.
- **Sync Devices** always backs up what it replaces, can be cancelled, and leaves out a damaged file instead of failing.
- The app keeps the newest 10 backups it makes by itself for each game. Yours are never removed.
- A damaged save or list of episodes opens from its last good copy, and the app says so. A place that can't be saved says so too.
- On a computer, the app opens once at a time: two copies used to save over each other.

### Mini-Games

- **Endless** (Mini-Games, in the game chooser): play one mini-game on its own, over and over. Each round asks for a higher score, and
  the run ends when you miss one. Word Grid works with any library, Memory needs SHS HD or the SHS '11 add-on, and Reflex,
  Jewel Puzzle, Diss Practice, Rhythm, DJ Fever, Dance Steps, Beat Boxing and Catch need their game's add-on.
- **Episode Rounds** (same page): the mini-games inside your episodes, all open from the start, whether you've played the episode or
  not. Pick a mini-game, then an episode (or **Random**), or press **Mini-Games** on an episode's info card. One deep in a long story can take a
  while to open; you can cancel it.
- Best scores go in your backups and with Sync. Nothing here changes a story's saves or trophies.
- The translated games' mini-games have a line of instructions on the bottom bar now, as football does.

### Descriptions for every episode

- Every Surviving High School episode has an info card now, with its airdate and a line or two on where it starts, as Cause of
  Death's have. They're written for this player: SHS's own store listing was never preserved.
- SHS '07, '08 and '11, New Rules, the Xbox 360 prototype and Surviving Hollywood have them too, and so does Cause of Death where its
  store listing (`mtxprods`) wasn't imported.

### Report a Problem

In a story's pause menu, in Help & About, and on the page a story shows if it has to stop. Write what went wrong, if you
like, and press **Send**.

- **Nothing leaves your device until you press Send.** A report holds your words, the name you may give, a picture of the
  screen (which you can leave out), the app's version and the end of its log, your device's model, memory and free space, your
  settings, your add-ons' names, and a copy of your place in the story with its last lines. The names you typed in stories are
  taken out of all but the picture.
- If the project doesn't have the episode, it asks before adding the file. Reports go to a private list for this project's owner.
- After a crash or a freeze, the next start offers a report, once.
- The app now keeps a log on every platform (`shshd-runtime.log`). It stays on your device unless you send a report.

### The episode creator

- **Series:** episodes with the same Pack number play one after another through Up Next. **Continue a series…** fills in the numbers.
- Each new project gets a pack number of its own. Projects made before kept pack 30000, episode 1: give yours another
  number before you share it with a Version.
- **Validate** also lists what to check in a story that can go out.

## Fixes

- **Security:** an episode made to do harm could start a program on Windows through a link on Faceplace's wall, and a Bulk Import
  archive made to do harm could write files onto another drive. Both are closed. Until you update, open only files from people
  you trust.
- **Speed:** smoother menus, lists and pause menu on Android, a faster Word Grid on the iPad, and less memory everywhere.
- **Saves that were refused** ("Save file was corrupt") though nothing was wrong with them, in several rare moments, now open.
- **Bonus Scenes** covers 118 bonus tests it had missed, and no longer asks in the middle of a mini-game.
- **Without Surviving High School HD's or Cause of Death's HD menus,** the message after adding content closes with OK again.
- **Claire Hart:** her cases can reach 100% read.
- **An unexpected error** no longer closes the app: it says what happened, and a story can be left for the main menu.
- **iPad and iPhone:** a sound that can't be played is skipped instead of stopping the game.
- **Android:** the screen turns off as usual while the app is open, and stays on during an import, a sync or Autoplay.

CHANGELOG.md has many more.

## Upgrading

- **Saves:** the same format as v1.2.2's.
- **Sync Devices:** works with v1.2.2, but update both devices to keep Favorites and get the fixes.
- **Add-ons:** nothing needs importing again. A newer version of a translated story replaces the older copy when imported and keeps your
  marks; a game in progress in the old copy may not move to it.

## Downloads

- **Windows, macOS, Linux:** `shshd-runtime-<version>-<platform>` archives. Unzip
  and run SHSHD Runtime. Builds are unsigned (macOS: ad-hoc signed, not notarized), so the first launch
  is refused. On macOS, open System Settings, Privacy & Security, scroll down to the message about SHSHD Runtime and
  choose Open Anyway (macOS 14 and earlier: right-click the app and choose Open). On Windows, choose More info, Run
  anyway.
- **Episode Creator:** `shshd-runtime-creator-<version>-<platform>` archives, for the platforms whose build passed.
  Its first launch is the same as the player's.
- **Android:** `shshd-runtime-<version>-android.apk`, for Android 7.0 or newer. Sideload it; it isn't on the Play
  Store. It installs over v1.2.2 and keeps your data.
- **iOS:** `shshd-runtime-<version>-ios-arm64-unsigned.ipa`. It's unsigned: sign it with your own Apple ID
  or a signing tool before installing. Install it over the app you have. Don't delete the app first: that
  deletes your games, saves and backups with it.

Each download has a SHA-256 checksum beside it.

See CHANGELOG.md for the full list of changes.
