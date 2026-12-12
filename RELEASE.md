# SHSHD Runtime v1.2.1

**This release sorts the episode lists your way, shows how much of each episode you've read, lists every game's
episodes together in All Episodes, and splits multi-story packs into their stories. Options are now short pages, Data
Management works on the game that's open, and menus run much faster on phones.** Your libraries and saves from v1.2.0
carry over: no re-import needed.

## What's new

### Episode lists

- **Sort Episodes:** in Episodes On Demand, the button beside Back sorts the list by **Categories** (as before),
  **A-Z**, **Recently Played**, **Reading Order** (the community's recommended order, with a header per storyline
  season; Cause of Death's by Volume), **Trophies** or **Unread**. Each game keeps its own sort, and the add-on games
  have the sorts that suit them.
- **How much you've read:** a started episode shows the share of its lines and answers you've seen, such as "17%",
  beside the trophy, and its info card says **Lines seen**. The translated games ('07, '08, New Rules, '11, Fall '06
  and Surviving Hollywood) count too. Lines read before 2026-11-29 were never recorded.
- **All Episodes** on the game chooser: every game's episodes in one list, by Reading Order (SHS and Cause of Death
  read together), Release Date, By Game or A-Z. A tap opens the episode in its own game.
- **Split Packs** (Data Management → Episodes, in SHS and Cause of Death): Troublemakers 2 and 3, A New Start 2 and 3,
  Cause of Death's Volumes and story collections and other packs become one episode per story, each with its own title,
  description and release date. A pack's saved game moves to the story it was in, and the packs' art is kept once, so
  the split takes less space than the packs did. It's offered once when a library from an earlier version opens.

### Options and Data Management

- **Options in short pages:** General, Display, Reading, Sound, Play Aids, Marks and Look replace the long General and
  Extras pages. Your settings keep their values; only their pages moved.
- **Data Management acts on the game that's open:** inside a game, its saves, names, marks, episode lists, backups and
  Sync Devices touch that game alone. Reset Settings asks whether to reset the game's own settings, the shared ones or
  both. An add-on game can be deleted on its own with **Delete <Game>**. The game chooser's Data Management still works
  on whole libraries. Every add-on game now keeps its own names, starting from a copy of SHS's or Cause of Death's.
- **Autoplay Speed** (Reading, and the story's pause menu): Slow, Normal or Fast, how long a line stays before
  Autoplay Dialogue moves on.

### Playing

- **Show Unseen Counts** (Marks, off by default): under the tick of an answer you picked before, how many lines past it
  you haven't read yet.
- **Skip Promos** has two more kinds: **Surveys & Link Questions** answers the survey offer and the questions plugging
  another game or the novel for you (it takes over Ad Intros), and **Faceplace Ads** keeps the game ads off Football
  Star's wall.
- **Links to the other games open them here:** a story's or Faceplace's link to a game set up in the app asks "Open
  <game>?", saves your place and opens it. What Happened To Colt's two halves open each other.
- **Story UI across games:** each game's Story UI also lists the other game's skins. SHS's stories can play in Cause of
  Death's look, and Cause of Death's in SHS HD's (with SHS HD set up), each speaker in SHS's blue or pink.
- **Choice Hints** on SHS HD's rows keep the row's own colour under a soft wash with a coloured bar. A typed answer's
  faint hint now shows in SHS HD, and a hinted field the story fills opens empty.

### Faster on phones

Measured on a Moto g54: Options pages from about 38 to 58 frames a second, the pause menu from 23 to 51, All Episodes
scrolling at 55, SHS's football from 27 to 55 and the word grid from 28 to 46. Resume no longer freezes while the music
finds its place. On the iPad the episode grid scrolls at 55-60 frames a second instead of 16-30.

### The episode creator

- Cause of Death projects and add-ons say who their people are: a **Speaker type** on each character, a **Speaker
  names…** table, and a **Speakers** page in the add-on window (and the MCP tool `addon_speaker`), so SHS HD's look
  shows them in the right colours.
- The SHS colour menu names its colours correctly (Gold, Blue, Pink, Gray); saved projects compile as before.

## Fixes

- **A game saved at a message screen** (a story's closing card) was refused as corrupt. It loads now, and a save set
  aside that way can be put back.
- **Undo went back past a mini-game only by restarting it**, so nothing before it could be reached. It now goes back one
  until the game has had a move.
- **Undo jumped back chapters** after Allow Undo was switched off and on again.
- **A newer episode version lost your progress:** its finished mark, trophy, last played time and lines read now carry
  over to the new copy.
- **Surviving Hollywood stopped at the job board's fifth call.** The Bright Lights is rebuilt as version 4.
- **New Rules stories** now make the player who their smartphone versions do, and their casing is corrected from a read
  of every line. The updated stories replace the old copies when imported; a story in progress has to start again.
- **An answer picked in another language** counts toward the episode's read percentage and shows its picked mark.
- **Episodes that ask for your look before their title card** (Lauren's Story, Matteo's Date, Peter's Story and
  Sierra's Challenge) now get a preview on the grid.
- **Long words and italic narration broke out of their boxes:** a word too long for a line now splits after a hyphen,
  and HD narration with italic emphasis measures its box in the italic face.

## Upgrading

- **Saves:** v1.2.1 saves are a newer format. Saves from v1.2.0 and earlier load as they are. v1.2.0 keeps a v1.2.1
  save rather than deleting it, but can't load it, so Back Up Progress first if you might go back.
- **Sync Devices:** both devices need v1.2.1.
- **Read counts:** after updating, every episode is counted once in the background.
- **Add-ons:** a newer version of an episode replaces the older copy when imported and keeps your marks; a game in
  progress in the old copy can't move to it. Claire Hart's speakers show in SHS HD's look in their colours with the
  newer add-ons (Classic revision 4, Secret in the Shadows revision 6); the earlier ones show them gray.

## Downloads

- **Windows, macOS, Linux:** `shshd-runtime-<version>-<platform>` archives. Unzip
  and run SHSHD Runtime. Builds are unsigned (macOS: ad-hoc signed, not notarized): the first time, right-click
  the app and choose Open on macOS, or More info, Run anyway on Windows.
- **Episode Creator:** `shshd-runtime-creator-<version>-<platform>` archives, for the platforms whose build passed.
  Its first launch is the same as the player's.
- **Android:** `shshd-runtime-<version>-android.apk`, for Android 7.0 or newer. Sideload it; it isn't on the Play
  Store. It installs over v1.2.0 and keeps your data.
- **iOS:** `shshd-runtime-<version>-ios-arm64-unsigned.ipa`. It's unsigned: sign it with your own Apple ID
  or a signing tool before installing.

Each download has a SHA-256 checksum beside it.

See CHANGELOG.md for the full list of changes.
