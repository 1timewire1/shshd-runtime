# Changelog

## Unreleased (shshd-runtime)

### Added

- **In This Player**, a page in Surviving High School's and Cause of Death's Help & About: what this player adds to the original
  and where to find it.
- **Mini-Games** (the game chooser, under All Episodes): play one mini-game on its own, endlessly. Each round asks
  for a higher score, and the run ends when you miss one. There are eleven:
  Word Grid; SHS '11's Memory and Reflex; the Xbox 360 prototype's Jewel Puzzle and Diss Practice; New Rules' Rhythm, DJ
  Fever, Dance Steps and Beat Boxing; High School Story's Thought Bubbles (listed only with its add-on); and the BREW games'
  Catch. Your best run is kept (Reset Scores forgets them all), and a run you leave picks up at the start of its round. Word
  Grid needs nothing else, Memory needs SHS HD or the SHS '11 add-on, and the others need their game's add-on. Nothing here
  touches a story's saves.
- **Descriptions for every episode**: Surviving High School's, SHS '07's, '08's and '11's, New Rules', the Xbox 360 prototype's and
  Surviving Hollywood's episodes all have an info card now, with a line or two on where the episode starts. So do Cause of Death's
  without its store listing (`mtxprods`), whose own text still comes first. They're written for this player. For Surviving High
  School's own episodes a file of others, `shs_mtxprods`, added with Add Content or Bulk Import takes their place
  (docs/SHS_STORE.md). An add-on can bring its episodes' descriptions in its manifest (`descriptions`, docs/ADDONS.md).
- **Episode Rounds** (the Mini-Games page's other half, beside Endless): the mini-games inside your episodes, to play on their
  own. All of them are open from the start, whether you've played the episode or not: word quizzes, Word Grid, football, Catch,
  Claire Hart's rounds, New Rules' music and rhyming games, SHS '11's Memory and Reflex, and the Xbox 360 prototype's. Pick a
  mini-game, then an episode, or **Random** for any round of any; or press **Mini-Games** on an episode's info card, which lists that episode's
  right there in its game. The app plays the story up to the round out of
  sight, which takes a moment, or longer for one deep in a long story (there's a Cancel button). Each is dealt afresh every
  time and ends on your score instead of going on with the story, and your best is kept. A Creator story's join as it opens
  them. An episode without a description has an info card where it has mini-games.
- **Missing Episodes**: Play/Resume's **Restore** now looks through your library and says what isn't in it, set by set, and
  which translated stories have a newer version. With nothing missing it answers "Restore Not Necessary", as it always did.
  Episodes On Demand has it too, as an arrow between Back and the magnifier (R on a keyboard), and so does Options › Data
  Management › Episodes. Each game reports its own episodes only; the game chooser's Data Management reports on every game you
  have, add-on games included. **Add Content** at the list's foot adds the files.
- **Instructions on the bottom bar** in the translated games' mini-games, one line beside the gear as football and the word
  quizzes have: New Rules', the BREW games' Catch, SHS '11's Memory and Reflex, and the Xbox 360 prototype's. They're worded for
  touch, mouse or controller. Name entry has a line there too.
- **Mini-game scores in backups and Sync**: Back Up Progress and Restore Progress carry the Mini-Games page's scores and
  games. Sync Devices keeps the better score of the two devices and adds the games the other lacks. A backup that holds
  them needs this version to restore; syncing with v1.2.2 still works, without them.
- **Dark Mode** (Options › Display, off by default): Surviving High School's and Cause of Death's own looks on dark
  cards with light text: the menus, lists, windows and game chooser, and in stories the dialogue box, choices, name
  entry, messages, look picker, Decision Tree and Faceplace. The ring round a speaker's portrait goes dark with the
  box. Buttons, borders, portraits, scenes and title screens keep their colours, and so do add-on looks (Story UI).
  One switch for every game, kept on its device by Sync. Off draws every screen as before.
- **Text Size** (Options › Display): Small, Normal, Large or Extra Large for what a story says: dialogue, narration,
  choices, messages and name entry's question, in every look: Surviving High School's, Cause of Death's and the add-ons'
  (Claire Hart's and High School Story's). The box grows upward for larger text, and a line too long for it takes another tap, as
  before. It changes the line on screen at once, each device keeps its own, and saves work at any size. Normal draws
  every screen as before. Names, menus (see Menu Text Size) and mini-games keep their size, and libraries without SHS HD's
  fonts don't have it.
- **Menu Text Size** (Options › Display, under Text Size): the same four sizes for the menus' own text: Options and its pages,
  help, questions and notices, the episode lists and info cards, the file browser and the game chooser's pages, in every look.
  Rows grow with their text, and a page or question that wouldn't fit at the size is drawn at the largest that does. Page
  titles, buttons and the main menu keep their size, and Small leaves the small print as it was. Each device keeps its own.
- **Search** in the episode lists: the magnifier beside Back, in All Episodes and each game's Episodes On Demand and Now Airing.
  Type part of a title, or a few words from it; capitals, accents and punctuation don't matter. What matches stays under its
  own headings, in the list's sort. The x or Back brings the whole list back where it was. F opens it on a keyboard, and
  Back / View / Share on a controller, which types on the on-screen keyboard.
- **Favorites**: tap the star beside an episode in All Episodes, Episodes On Demand or Now Airing. The Favorites sort lists
  the starred ones first, and Play's pictures show the star. On a keyboard or controller, Left goes to the highlighted
  episode's star. Stars go with backups and Sync, which takes each episode's latest tap, and Delete All Saves leaves them.
- A-Z ignores the chapter numbers in SHS '08's titles (2.10 Another Catastrophe is under A), there and in All Episodes.
- All Episodes' Reading Order has New Rules' King of Diss just before Making Some Dough, as the Classics refer back to it.
- **My Stats** (Options › Marks, on the main menu): the open game's episodes finished and being played, lines read, episodes
  read in full, trophies and favorites, the one last played, and how many are finished in each list.
- **Up Next**: when an episode ends, the window that follows offers the next one first, with its title and the scene behind its
  title card. Surviving High School and Cause of Death go by Reading Order, side stories included, and add-on games by their
  own list, High School Story by Story Order. The Football episodes lead into each other, and
  so do Magic School's books and the Battle of the Schools stories. One you've started continues from where you left it. Episodes you don't have are
  passed over, nothing starts by itself, and vote packages, quizzes and sets you hold episode by episode aren't offered.
  Turn it off in Options › Reading, on the main menu.
- **Series from the Creator**: episodes that share a Pack number are a series, and Up Next offers each part after the one before
  it. Give the series a name in the Creator's new Series field and players see its parts under that name. **Continue a series…**
  fills in the numbers and the name from the part before.
- **Report a Problem** (a story's pause menu, a game's Help & About, the game chooser's Options, and "Playback paused"): write what
  went wrong, if you like, and press Send. A picture of the screen, the app's version and log, your device's model, your settings,
  your add-ons' names and a copy of your place in the story with its last few lines go with it, so there's nothing to look up. A story that can't go on offers it right there, and after a crash or a freeze the app offers one the next time it opens. Tap the picture to leave it out. Names you typed are
  taken out of the rest, and nothing is ever sent without Send. You can add your own name or Discord name, once, so we can ask you more. With no connection the app keeps the report and sends it at a
  later start. In an episode the project doesn't have, such as one made in the Creator, it asks whether to include the file.
- **Edit Names** (Options › Data Management › Progress): the names you've typed that a game's other episodes use, such as
  The New Girl's or High School Story's player, listed with what each is now. Change one there instead of replaying the
  episode that asks; a paused story uses it from its next line. Each game has its own list, and a controller types with the
  on-screen keyboard. A character a name can't have brings up the same alert as in a story. Leaving a name empty goes back to the game's own, where it has one.
- **Josh dances behind the deck** in New Rules' musical arena games with Use X360 Arena Skin on, as in the X360's Diss
  Practice: Rhythm, DJ Fever and the stories' own music games. It needs the X360 animations add-on.

- **Back Up Progress** on a phone or tablet offers **Save a Copy**, which asks where, so a backup can be kept outside the app:
  removing the app takes its own folder with it. **Restore Progress** has **Choose File** to bring one back.

### Changed

- The iPad draws Word Grid faster, and a PC or an Android phone the menus and, above all, All Episodes.
- An Android phone's screen turns off by itself as in other apps, no longer staying on for as long as the app is open. It
  stays on while the app imports, copies or syncs, and while Autoplay turns the pages, as an iPad's now does too.
- Lines read: an answer that's never shown (where a timer runs out) no longer counts, nor do a few texts no one can reach, so
  those stories can reach 100%. So can the Claire Hart games' cases, which nearly all stopped at 99%. The app counts each
  story's lines again the first time.
- **Skip Promos**' Surveys & Link Questions also answers the menu after the High School Story ad's sneak peek (Game of Cones, The
  Conned Artist), and its answers don't count as lines, so those three episodes can reach 100% with it on.
- **Story Corrections** also takes out 28 leftover store lines ("members receive a discount...") in the Claire Hart games.
- Surviving High School's **Choice Hints** switch is named **Choice & Answer Hints**, as Cause of Death's is: it has shown a
  typed puzzle's answer there too since v1.2.1.
- The backups made by themselves before a sync or a restore: the newest 10 of each game are
  kept, for each library on its own. Yours are never removed, nor any made before this version.
- Favorites have a file of their own (`favorites.json`), so opening an older version on the same library doesn't lose them.
- Less memory after looking through an episode list in several sorts: each one shown kept its rows' pictures until the
  game was left (seven sorts and a story took 1 GB on a PC; about half that now).
- Less memory in a long sitting, on phones and iPad above all: only the last 80 episode pictures, the last 32 MB read from
  the game's own files and the line counts in their packed form are kept. A first import copies a large add-on in as it
  reads it. iPad and iPhone: when iOS says memory is short, the app lets go of what it only keeps to be quick.
- With hundreds of episodes, Options and lists sorted by Trophies, Unread or Recently Played no longer go through every
  episode each frame, and which add-ons episodes need is found without reading each file whole.
- **Sync Devices**: the receiving device always backs up what a sync replaces, and its question says so. The sender's Back Up
  Receiver First switch is gone.
- **Restore Progress** lists a backup made by a newer version greyed, with the reason, where it left it out.
- When automatic saves keep failing (a full disk), the story says so. It was only written to the log.
- **Bulk Import**, given a file that holds only episodes or add-ons, says so and where to add it: Options › Data Management ›
  Add Content, on the game chooser. It said only that the file held no game files.
- An episode title too long for its row in a list takes two lines instead of ending in "...", at every size.
- Help and information pages scroll about twice as smoothly on a phone.
- A web address or folder path wider than a help or information page goes on to the next line.
- In High School Story's look, the arrows, ticks and slider names on the blue rows of Options, and the file browser's names,
  are white (they were dark on dark). In Secret in the Shadows' look, the file browser's path can be read.
- In High School Story's look, an answer of two or more lines keeps off its row's white rim, and the fade over a long list
  of answers is the panel's cream, not teal.
- **Choice Hints** no longer rest on colour alone: a marked answer's edge is a wider tab with a mark on it, pointing up for a
  good answer, down for a bad one, or a diamond for one that does some of both.
- Prompts name the button as the controller in use has it marked: A or B, or Cross or Circle on a PlayStation one, and
  go by whichever was used last, the controller, the mouse or the screen. **Confirm Button** has a new choice, Automatic:
  the button marked A on a Nintendo controller, the bottom one on others. It is the default where none was saved before.
- **Add Content** asks before an add-on takes the place of one with another title, or one over four times its size. A newer
  revision with the same title replaces it unasked, as before. An add-on's settings no longer reach episodes that don't
  need it.
- PC, Mac and Linux: closing the window during an import shows that it is finishing, where it stood frozen.
- **Sync Devices**: choosing the receiver, or leaving the Find Receiver page, no longer holds the menu for a moment.
- **Creator**: a scene group with too much in it is named, with the cure (another Scene group). The MCP server's
  `addon_pack` asks for the current SHA-256 before it replaces a file, as an episode's export does, and `addon_install`
  leaves no file in the workspace.
- The Android and iOS apps carry the licences of the open-source parts they are built with, as the desktop ones do.

### Security

- A story's link opens web pages only, on every platform. A post on Faceplace's wall handed its link to the computer as
  written, so an episode made to do harm could have a tap, and a Yes to "Exit Game?", start a program on Windows. Such a
  link shows Connection Error now, as a choice's already did, and the Creator's Validate points it out.
- Windows: a Bulk Import archive made to do harm could write files of the kinds it takes onto another drive. Every file
  stays in the import's own folder now, and an archive with such a path is refused.
- The hidden setting that lets a testing script drive the app no longer works on a computer, nor in Android's release
  builds. On an iPad or iPhone, where testing needs it, every menu says "Test channel on" while it is, and the game
  chooser's Reset Settings turns it off. It has always been off unless someone sets it.

### Fixed

- A damaged list of episodes (`library.json`) no longer loses the library: the app opens the copy kept from before the last
  change and says so, and with neither, importing the game again, or getting it whole through a Sync, keeps its saved games.
- Continue opens the latest save even where the device's clock was changed.
- A saved game on a line that Bonus Scenes or Skip Promos shows cut short opens again.
- With Limited Animations on, menus, windows, title cards and a word quiz's new words take a tap as soon as they show, and so
  does the story after Skip Ahead or a warp. A mini-game, New Rules' arena included, waits for its picture after one.
- Story Corrections switched at the main menu also reaches the portraits of a story left for later.
- F9 with nothing saved says so plainly, and Export Episodes leaves out only the files it can't write.
- The Super New Girl was listed with a trophy it can't earn.
- In another language, word games' prompts that were left in English are translated, and a scene shows its own wording where a
  line is said differently in two (needs revision 3 of the DSiWare add-on).
- A damaged autosave no longer begins the story again while another good copy is there: Continue opens the newest one (your
  other saved game, Undo's or the Decision Tree's), and says so.
- A place in a story that can't be saved says so as you leave it, with how old your last good save is.
- A story uses less memory (about 70 MB less while it's played, 100 MB less once left, on a PC): each kind of screen is made
  when it's first shown, and the main menu no longer holds the last story's pictures.
- The Unread sort no longer stutters while lines are still being counted.
- Find Receiver says what to check when nothing is found after 15 seconds.
- Edit Names asks before a changed name is dropped by Back.
- DSi Backgrounds covers every Creator story on the game's own locations, whichever version made it.
- A Creator story made before v1.3.0 only replaces another of the same title: they all had one episode number.
- Episode lists: a button tapped while the list still glides answers, instead of only stopping the list.
- Android: the app no longer moves down by the status bar's height while the keyboard is up in Edit Names.
- One damaged entry in a game's saved names or options costs that entry alone, not every name (or the trophies and finished
  marks with them), and names brought by a Sync or a backup are checked the same way. The app says so and keeps a copy of the file beside it.
- A damaged app settings file is kept as a copy, and the app says its options are back to their defaults. A file from a newer
  version is read as far as this one knows it, with a copy kept.
- Reset Settings, a Sync and a restored backup reach the stories at once: SD Portraits, SD Background Tints and the Claire Hart
  round options could stay as they were until the game was opened again.
- An option that can't be saved (a full disk) goes back to what it was, with a message. Changing one in a story's pause menu
  no longer stops the story.
- Two stored names made of each other can no longer freeze the app.
- PC, Mac and Linux: the app opens once at a time. A second copy opened by accident saved its settings, names, trophies and
  read lines over the first one's; it says the app is already open and closes now.
- An error nobody expected no longer closes the app. It shows a message and the app stays open; in a story it stops on
  "Playback paused", which has a Main Menu button now, so a finger or a mouse can leave it as well as the keyboard. A story
  stopped halfway through a step isn't saved over: Continue goes back to its last save. A menu that can't be drawn at all
  gives way to the game chooser. What went wrong is written to `shshd-runtime.log` in the app's data folder on every
  platform, not only on iPad and iPhone. It stays on the device unless you send a report yourself: Report a Problem takes the
  last part of it along.
- Saved games that couldn't be opened again ("Save file was corrupt"), though nothing was wrong with them: one made as a
  word quiz ran out of time right before a change of scene, or as a word grid's two clocks ran out together; one made on a
  line that shows a name never entered, once Story Corrections was switched; and one from an older version whose line would
  wrap differently now. Such saves open now. As the app is left, a save that couldn't be opened again no longer takes the
  place of the one before it.
- A damaged Decision Tree file cost the episode its saved game and kept it from starting. The tree is set aside
  (`.corrupt`) and begins again, and the saved game stays. A damaged Undo save or tree scene says so instead of stopping the
  story, and leaves the others.
- **Sync Devices** can be cancelled: its waiting card has a Cancel button (Escape, Back or a controller's B too) until this
  device's own library starts to change, and the other device is told. A sender could wait for good for a device that had
  gone quiet, and closing the app then hung on Windows.
- **Sync Devices**: when a sync fails after part of it arrived, the names and marks that belong to the saved games go in with
  them, and the notice says what was synced and what was not. A device short of space says so.
- **Sync Devices**: one damaged episode no longer fails the whole sync. The sender leaves it out and says so, and the
  receiver leaves out one it can't read.
- **Sync Devices**: a saved game from an older build of an episode continues in the newer build the receiver has, when their
  scripts are the same, and the older build is no longer sent again at each sync.
- **Sync Devices**: something else on the network that isn't this app could end Receive's waiting, or hold it up.
- **Restore Progress** of a "before sync" backup, which undoes a sync, keeps the trophies, finished marks and read lines
  earned since. It gives back the replaced saved games and the names.
- **Restore Progress**: a damaged backup is refused before anything changes, with a message. It could stop halfway, or leave
  the game chooser's restore of both games with only the first done. Inside a game, a backup from before v1.2.0 no longer
  takes away trophies and read lines it never held.
- Saved games keep their exact times through a backup or a sync, so Continue opens the latest one also on the night the
  clocks change.
- **Creator**: each new project gets a pack number of its own. Every new story was pack 30000, episode 1, so importing one
  with a version number could replace somebody else's. Projects already made keep their number
  ([CREATOR.md](docs/CREATOR.md#episode-version)).
- **Add Content** on PC, Mac and Linux: "Replace Saved Episodes?" came up behind the file browser, so the import seemed to do
  nothing. Closing the question with Back or Escape now answers No (the old copy and its saved game stay, and the rest is
  added); it dropped the whole import without a word.
- **Add Content** from the game chooser's list of a missing game: a newer version of an episode with a saved game ended the
  import. It is added now, beside the old copy. On phones and iPad, cancelling the file picker there could send the next
  import to the wrong game.
- **Add Content** from the game chooser: split episodes of Surviving High School and Cause of Death, and the art they share,
  could go to the other game when both have split packs. Each goes to its own, and art that isn't a game's is left out.
- A newer version of an episode that is part of the game's own app file failed to import, or took that episode off the
  lists. Both are listed now.
- A file that isn't a font, or half of one, under a font's name closed the app without a message. An import leaves it out
  and says so, and one already in a library's `fonts` folder is passed over.
- Damaged add-ons, cutscenes and store listings (`mtxprods`) are refused with a message, and so are an episode's
  translations or an Apple picture that would unpack to gigabytes. An add-on too large for the drive is said first.
- The app could close without a word at the standard name entry page: pygame reads past the end of a picture one pixel
  high or wide when it enlarges it. Such pictures are drawn another way now.
- After Undo, Load Progress or a restart, the page drawn is always that story's own. It went by the old one's place in
  memory, which the new one could be given.
- **Add Content**'s notice could count the add-ons of the import before when nothing was added ("Added -1 episodes").
- What an import, sync or restore unpacked, when the app was closed in the middle, is removed at a later start. It stayed for
  good, as large as the files imported; on iPad and iPhone the Files app showed it as `Imports`.
- **Check for Updates** on Android: it never found a new version, because Python had no root certificates to check GitHub's
  with. It uses the phone's now, and the offer opens the release page (it gave the iPad's instructions). Versions up to
  v1.2.2 can't tell you about this one.
- Timed choices, word quizzes, word grids and football: time the app spent standing still, such as while its window is
  dragged on Windows, no longer comes off the clock. A choice could run out before it was seen.
- Switching away with "Exit Game?", "Locked" or another window open in a story pauses the music, as it does without one.
- **Data Management**: when deleting, restoring, splitting or adding stops with an error part of the way, the message says
  which job it was, and the lists show what is there now. They showed what was there before, and a story left for the main
  menu could be saved over the one a restore had just put back.
- PC, Mac and Linux: dropping a file on the window while one of **Data Management**'s episode lists was open sent Back in
  Episodes On Demand to Data Management.
- PC, Mac and Linux: Yes to an update closed the app even when no browser could be opened. It stays open, with the page's
  address on screen. Long addresses and file names no longer run off a message's card.
- In Surviving High School's own look, an angry speaker's red burst and the colored glow of a strong emotion start with the
  change of face, as in SHS HD. They came a second late.
- PC, Mac and Linux: switching to another window, closing the app's, or letting a key go, right after a click or key press
  that changed the screen, could go unnoticed: the music played on and a timed choice ran out behind the other window, or a
  mini-game's cursor kept moving.
- A choice whose question is very long always shows an answer to pick, in smaller text when it has to. None could show, and
  the title ran off the top.
- Libraries without SHS HD: a character their fonts don't have, such as "ß" or "¿", shows as the nearest one or a "?". It
  stopped the story.
- Phones: **Show Read Lines** changes the line on screen at once.
- SD Portraits and the other portrait options also change the faces on Faceplace and in looks with a square portrait at once.
- Saved games made as a scene change faded into a mini-game, or closed over a cutscene, and in the instant a New Rules ring
  stopped on its first slot, open again.
- An episode that opens SHS '11's Memory or Reflex or BREW's catch game with numbers it can't be played with stops with a
  reason. It closed the app or left a save that wouldn't open.
- In a story shown in another language, Choice Hints, Show Unseen Counts and Skip Ahead no longer change the wording of the
  next line, and a character the scripts can't hold no longer stops it.
- iPad and iPhone: a sound that can't be played, such as an add-on's OGG, or any during a call, stopped the game with "Audio
  unavailable" each time. It is skipped now, as on the other platforms. The Creator says an OGG may be silent there.
- iPad and iPhone: the app could stop while episode previews were being drawn, when two parts of it used the same pictures
  at once.
- iPad and iPhone, **Edit Names**: typing a name the same as its gray hint left it gray.
- Quitting from a page of the classic pause menu (libraries without SHS HD) saves the story.
- An Undo save that couldn't be written (a full disk, or a virus scanner holding the file) no longer stops the story.
- One-script episodes played to their end, such as O.M.G.! It's St. Patrick's Day!, no longer offer Continue, which opened
  their dead last scene.
- **Reset Decision Tree** for a story left for the main menu: the old tree came back when the story was continued.
- Phones and iPad: switching away from the app during a Restore or Sync could save the story left for the main menu over
  the one coming in.
- An episode whose lines couldn't be counted once (its game closed meanwhile) never showed its percent read again. It is
  counted again now.
- With Limited Animations on, a save could refuse to load ("Save file was corrupt"), and Undo with it: one made just after
  Skip Ahead, or in the first moment of a line whose speaker changes expression. Saves made that way load now as well.
- Split Packs: Holiday Special and Paige's Nightmare After Christmas, left at their first title card, ended at the next tap
  when opened again. They start their stories now, from saves already made too.
- iOS: the app no longer closes when another device drops a connection it is still writing to, as during Sync Devices.
  iOS ends an app for that unless it is told not to; it is an ordinary failed connection now, as on PC and Android.
- SHS '11 in Italian: 14 lines, in all five stories, stopped the story where they came up. They show now, with nothing to
  import again.
- **Manage Add-Ons**: after the only add-on listed was deleted, its page stayed open, and Details or Delete there closed
  the app. Deleting it goes back to Data Management now.
- **Sync Devices** from inside a game, to a device without that game: the episodes came, and their saved games were left
  out though the message counted them. They come with the episodes now.
- **Sync Devices**, when it also brought a newer build of an episode saved on both devices: the receiver kept its own save
  and said the sender's was synced. The sender's comes now, and the backup made first has the one it replaces.
- **Sync Devices** on Android, iPad, iPhone and Mac: Receive opened again within a minute of a sync could wait where an
  iPad or iPhone never finds it.
- **Sync Devices**: pressing a receiver twice while it connected closed the app.
- A library from another device (Sync Devices, Open Library) whose list names a file outside its own `content` folder for an
  episode is refused. Deleting or updating that episode would have deleted the file it named.
- A damaged `player.json` (names, trophies, read lines) is kept as `player.json.corrupt` instead of being written over.
- A bundle's chapter menu keeps its trophy marks after Undo, Load Progress and Load Save.
- Undo no longer jumps forward, or into another playthrough. It could after Load Progress with Allow Undo off, Load Save,
  a save brought over by Sync, or a crash: the Undo saves from before were still there. Opening a story now keeps only the
  ones from its own past.
- Opening a game and going straight back to the game chooser, before its menu music had loaded, could close the app
  (phones above all, where the song takes longer).
- Phones and iPad: adding a newer version of an episode with a game in progress failed whichever way "Replace Saved
  Episodes?" was answered. The app had already dropped its copy of the picked file while it asked.
- Smoother on phones: messages (instructions, results, The End) and the start of the Xbox 360 prototype's Jewel Puzzle.
- On a tall phone, a save made on a very long line (one that needs a second bubble even there) could not be loaded
  again. It now saves properly, and such saves made before this load too.
- Without SHS HD (a library from the Android app alone), a line with an accented letter stopped its episode with an error:
  four Story Corrections put one in ("4: Paige's Thanksgiving Party" and three others). The Android app's fonts have no
  accents, so the letter now shows without one.
- On a phone, a scene label no longer covers "Enter your name" (The Bright Lights): it goes up with the box.
- King of Diss's and Dancing Queen's music games and their tutorials say "Click to start" (or Tap, or Press A) and how to
  pick the items, instead of the phone's OK and number keys, as New Rules' other stories already did.
- In High School Story's bubble rounds with a third target, the score bar no longer covers that target's word.
- **Smoother pause menu and Play popup on Android**: both redrew what they cover every frame, and the pause menu got
  slower each time it was opened. On a Moto g54 they went from about 35-40 frames a second to 50-60. Changing Aspect
  Ratio in a story's pause menu no longer leaves a black picture behind the menu.
- **Smoother arena games in the X360 look** (Use X360 Arena Skin): the moving sky and city are drawn only where each has
  something, a wrong answer's smoke is drawn small and enlarged once, and the deck's shake reuses its pictures; on Android
  the clouds are redrawn a band at a time. On a Moto g54, DJ Fever went from 31-56 frames a second while playing to 51-56,
  and holds about 60 between presses. The smoke is cheaper in Diss Practice and the Diss Battle too.
- **Message windows** (Surviving High School, Cause of Death) say Click or Press A to continue with a mouse or
  controller, as dialogue already did.
- **Bonus Scenes** (ROADMAP 5.16): Ask no longer offers the bonus scene in the middle of a New Rules arena mini-game, a
  quiz or another mid-story branch (41 places the script scan had taken for a bonus test), and Always no longer forces
  them. A bonus it opens drops another 30 lines that say the game was perfect, and drops such a line too where Story
  Corrections or a name changed its wording. SHS '08's 7.7 Graduation no longer asks at its near-miss hints, where Show
  It (or Always) skipped a bonus a perfect game had earned; after a near miss its hint no longer ends the episode before
  the bonus the setting opened, and 8.2 Beach House no longer says you need more work, or that you scored perfectly,
  after one. A save made during such a bonus remembers that the setting opened it.
- **Bonus Scenes** now covers 118 bonus tests it had missed: every chapter of the Sets, Seasons and Volumes that hold
  several (only their first three were listed), as packs or split into episodes, and New Rules' Road Rules, Quest Rewards
  and The Break Up. The exporter stops if a chapter's test is missing. A split episode's pause menu has the setting too.
- **Choice Hints** no longer colours Spud the Stud's "What to work on?" answers (SHS and New Rules): the good ending needs
  all three in turn, so any fixed colour led away from it.
- **Series Finale** and **Queen of Hearts** played before the episodes that ask for their names showed the names' codes
  (`$ZOE`, `$ALLISON`, `$USR`) in their lines. They show the game's own names now, with Story Corrections on, as does a line
  in Battle of the Schools: Girl that spelled its code differently.
- **Restore Progress and Sync Devices**: an episode with both an autosave and a Save Progress slot continued from the slot
  afterwards, even when the autosave was further on, and the next autosave then replaced the newer game. Saves keep their
  own dates now, so Continue opens the newer one, from older backups too.
- **Delete Library** left the library's folder behind once a story had been played or SD Portraits used, and
  importing that game again then said it already had a library.
- On a computer, switching windows started the one-minute autosave clock over, so switching often could put the next
  autosave off for as long as you kept at it.
- A Decision Tree file another program is holding (a virus scanner, for one) no longer stops the story.
- The **corner button** that opens the Decision Tree and Faceplace no longer covers the end of the name entry's title, or a
  tall choice such as Football Star's four-answer quiz questions, where it also took taps meant for the box. It is a
  little smaller, and on a phone it and the Faceplace alert sit higher, just below the status bar.
- The pause menu's own messages ("Progress saved", "Save failed", "That choice is too far back to go to") were white on the
  white card once the menu had eight rows, and always on History. They have a dark band of their own now.
- Pause, Options and Help & About scroll when they have too many rows for the screen, as the option pages do. With ten rows
  at 3:4 the card ran off the top and bottom, and with more its Back button went with it.
- History and other text pages: Right and Tab (or a controller) stopped at the first link that wraps onto a second line, so
  the answers below it couldn't be reached that way.
- **Cause of Death**: episodes added after its HD backgrounds were first made get theirs too, by themselves. They kept the
  standard ones until Rebuild HD Art. Libraries that already have such episodes catch up once, after the update.
- A Cause of Death store listing (`mtxprods`) made to be slow could hold an import for minutes and fill the memory. It is
  refused now, and an odd one already in a library costs the info cards, not the episode picker.
- **Creator: Validate** lists what to check in a story that can go out, such as a correction whose line changed. The
  window only ever showed errors.
- **Creator, long texts and translations**: Append text past 1,023 characters stops the story at that step. It wrote over
  the scene's other texts first. Validate warns of pieces that come to more, and of two lines with the same words
  translated differently, which a player in that language sees as one. SHS '11 Memory's words now play in the language picked.
- **Creator, files**: a save cut short no longer loses or half-writes a file of an add-on folder, and a damaged one is
  named rather than dropped at the next change. Moving a picture or sound to an add-on takes the episode's cutscenes
  along when its number changes. A damaged WAV is refused with a message.
- **Creator, assistants (MCP)**: a wrongly shaped table or project gets a message, not a failure without one; one
  damaged sound no longer stops the list of files; and a playtest keeps every variable's value at a story's end.
- **Creator: Original app export** refuses a choice option with a condition, and says why: the original apps would hide the
  option above it instead.
- **First launch on macOS 15 and later**: the README and the release notes give the steps that work there (Privacy &
  Security, Open Anyway). Right-clicking the app and choosing Open only works up to macOS 14.
- Builds: the Android release key is used in a job of its own, which runs none of the build's third-party code and refuses
  an APK that couldn't update the ones players have. A Creator build that hangs no longer holds up a release.

## 1.2.2 (shshd-runtime)

### Added

- **Story Corrections** (Options › Reading, on by default): the original SHS and Cause of Death stories shown with
  their typos, punctuation, casing and story slips fixed, about 19,700 lines from a by-hand read of every story, and
  a few scenes where the wrong character was the player (Best Party Ever, Peacemaker Part 2, Volume 8, Life Lessons).
  Off shows every line as it shipped; a save made either way loads either way. Only digests of the lines and the
  corrected pieces are in the repository.
- **Restore SD Scenes** (Options › Reading, SHS): a few HD episodes' scenes drawn as their standard release drew them:
  The Storm's rain and storm, The Break Up's and Spring Break's, Thanksgiving Surprise's dining room, Mordack's
  fortress and The Floating Isle's night; and two scenes HD cut, The Storm, Part 1's crash (and, with a grade of A,
  its memory scene with Nick) and Sam's and Aunt Cathy's lines on meeting $ZOE in The New Girl. It needs the SD
  Portraits add-on's revision 4, which carries the pictures, lines and sound these use, and is offered only with it.
- **Creator: Story corrections…** fixes lines already written without changing them: the episode keeps each line as
  written and carries its correction (a new episode record), which players see while Story Corrections is on; off,
  they see the line as written, and saves load either way. Corrections written against a line changed since aren't
  exported, and Validate says which. The `.expproj` keeps them as `corrections`; MCP's `project_update` takes them.
- Story Corrections also turns SHS portraits that were drawn facing away from the centre to face it, as the rest of
  the cast does: Magic School's Drakeling, Pig Bird and Eagle Badger, Ben's light-shirt set, Jeasyxs, the Pig, Kenji,
  Lisa, Petunia and the other badgers, Captain Lisa and Piratica, in their HD and standard pictures where each faced away;
  and draws Brian and Pietro in their own looks in Magic School 2 (HD gave each the other's).
- Story Corrections now covers Football Star, Battle of the Schools (Girl and Guy), SHS '07, SHS '08, New Rules,
  SHS '11, the Xbox 360 stories and Surviving Hollywood too: about 3,900 lines of their own, plus every line they
  share with a corrected smartphone story. Both Claire Hart games are covered too (about 2,900 lines), with their
  cut-offs written "--" and their search lines' common names in lowercase. The translations themselves are
  unchanged, so turning it off shows them as before.
- **Game controllers everywhere they were missing** (ROADMAP 3.74): every window's buttons take the D-pad and confirm;
  typed answers and names show an **on-screen keyboard** with only the keys the field takes (X erases, Y is Shift);
  in an episode list X opens Sort, Y an info card and B closes either; hidden-object rounds (Claire Hart, Creator
  rounds) have a **cursor** that taps, pans past the edge, zooms on the triggers, with Y for the Hint and X for the next
  power-up; High School Story's bubble game grabs and throws with a held confirm; the Decision Tree and Faceplace wall
  have a highlight (the Back button reaches them beside the game); and the file browser scrolls with its highlight.
  **Android** now takes controllers too, and keeps the phone's keyboard closed while one is connected.
- **Each add-on game's own Help** (ROADMAP 3.72): the pause and main menus' Help & About show the open add-on game's
  pages (the original game's instructions, then "In This Player"), packed in its add-on (`help.json`, resource
  26947): '07 and '08, New Rules, '11, the Xbox 360 prototype, Surviving Hollywood and both Claire Hart games. Their
  About pages carry this project's notice, links and versions. Pages, prompts and the translated stories' own
  instructions say tap, click or press A by the input in use (`addon_help.py`; a story's `$[...]` token), and SHS's and
  Cause of Death's Help leave out Network and Push Notifications.
- The Creator's add-on window has a **Help** page: the add-on game's pages with input braces, a Reads as preview, and
  Start with the usual pages (How to Play, Rounds, Controls, About); MCP's `addon_help` does the same.
- **Authored answer marks for Choice Hints** (ROADMAP 3.44, 3.77): answers whose effect only shows later (a quiz's
  right answer, a choice that wins, loses or leads to a better or worse ending) are marked right/wrong or
  better/worse, in the original SHS and Cause of Death stories (`choice_marks_data.py`, digests only) and in the
  translated games (each add-on's `choice_marks`). Each was worked out from the script and checked in play.
- **A trophy for every story** (ROADMAP 3.52): stories without a perfect-score line earn theirs on their best
  ending's own line (either of two where two endings are equally best, both where it takes two), their top score,
  or for a one-ending story its finish; Football Star and Battle of the Schools on their GPA payoffs, The Bright
  Lights on an agent's yes, Fall '06's season on 7-0. Long '07/'08 lines now match on their last screen, which also
  makes four earlier trophies earnable.

### Changed

- The SHS novel's whole first book, "Surviving High School: The Novel (Complete)", is filed, sorted and linked where
  the Extended adaptation it replaces was (The New Girl's Premium Content, Story Order and the joint order, the novel
  links), and is no longer listed under User-Created Episodes. Extended keeps its places for libraries that still
  hold it.
- SHS '07's stories told through one character (Out of this World Fashions, Revenge of the Geeks, Science Camp, The
  Tea Leaf) make their lead the player, and Rock Band, Part 2 makes Spud the player, with MoonDog and Raven asking
  their own menus.
- Add Content from the game chooser sends an episode with the add-on it came with, so a new add-on game's zip no longer
  asks "Which Game?" for each episode.

### Fixed

- SD Portraits no longer squeezes a standard portrait wider than 128 pixels (Ben in Season 1: A New Start was drawn
  too big and narrow, his hair over the ring); each standard picture is now sized in its own proportions.
- *The Bright Lights* (Surviving Hollywood): the rehearsals' first spelling game opened with the demo's help, "Spell
  out the target word using your keypad... press 2, 2, 2", so on a touch screen players tapped the letters one at a
  time. It now shows the word grid's own help (trace the word's letters in order), as the later rehearsals did. The
  episode is rebuilt as version 5 (an import replaces the old copy, asking first where it has a saved game).
- Football Star's coach tips on the football screen now follow Story Corrections, as its other text does.
- A word game whose lists the story puts together word by word (SHS '07's) now shows each word's Story Corrections fix.
- A save made on a line spoken by a pictured thing in SHS '07 and '08 (the Phone, the TV) now loads; it was refused.
- The pause menu's journal (Secret in the Shadows' case notes, Surviving Hollywood's quests) shows Story
  Corrections' fixes.
- Pausing within a quarter second of a scene change in a Cause of Death story (Claire Hart's too) no longer closes
  the app; the old picture finishes fading where it was.
- Android's own respacing of a few speaker names for its bitmap font ("Judge Ti gh", "Th e Mayor", "Th e Whole Room")
  is kept to that look. SHS HD's look, Story UI skins and the other game's look show the name as the story writes it;
  the respaced name could show there on a named line that reused the previous name.
- The Wrong Side of Town (Season 1) could never be read past 99%: it carries a leftover test script, never played,
  whose one line ("Test2.") the read count included. Scripts no part of a story schedules are now left out of its
  count, when every script it schedules is known (a scan of every SHS and Cause of Death episode found only this one,
  and New Rules' copy of it). Every episode is counted again once.
- A save made while a scene faded into a loading screen was set aside as unreadable. It loads now, and plays on
  from the loading screen.
- Counting a story's lines for the read marks could use several gigabytes of memory on a very long script whose code
  never clears its stack (a user's own test story), enough to close the app on a phone. The count now keeps only the
  top of the stack, where it reads; every other episode's count is unchanged, and counting the whole library is faster
  and uses less memory.
- Counting the read marks of two High School Story Extras took over 1.5 GB, enough for iOS to close the app after an
  Unread sort; each merged value is now kept once per script (79 MB at most). Opening many episodes in Claire Hart's or
  High School Story's look no longer keeps a copy of the skin's pieces per episode (iOS memory).
- Read counts leave out the writers' debug checks no play reaches (The Graduation List, Surviving Pet Society's battle,
  Magic School: Book 3), so those episodes can reach 100%.
- SHS '08's Valentine's Day no longer stops at the catch game after "No." (the BREW add-on's revision 17 carries the
  apple), and SHS '11's The New Girl no longer stops after about 126 unanswered calls in a row.
- Copying the game for Choice Hints, Skip Ahead or the mini-game prompt no longer recurses through the Decision Tree
  (a long tree could pass Python's recursion limit in the Creator's playtest).
- Mark as Finished, Mark Trophies, Delete and Export Episodes list a one-episode add-on game's episode instead of
  opening it.

## 1.2.1 (shshd-runtime)

### Added

- An episode can carry its own speaker key (resource 10, `episode_speakers.py`): its characters' types by number,
  and names and pictures as an add-on's key. SHS HD's look over a Cause of Death story reads it after Cause of
  Death's and the add-ons' keys, and it wins. The Creator will write it for its Cause of Death projects.
- An add-on folder can say who its people are in `speaker_types.json` (looks, pictures and portrait-less names as
  blue, pink, gray or person); `tools/addon_pack.py` and the Creator pack it as the add-on's speaker key
  (resource 26949), checked first, and `--check` lists who is what (ADDONS.md "Speaker types").
- The Creator's add-on window has a **Speakers** page for a Cause of Death add-on: each look's speaker type (also
  on the look's page), a lone portrait's, and portrait-less speakers by name; the MCP tool `addon_speaker` sets
  them too. A look left unset is named in the add-on's check once others are set.
- Creator Cause of Death projects say who their people are: a Speaker type on each character (Characters…) and a
  Speaker names… table for speakers who aren't characters. The export writes them as the episode's speaker key
  (resource 10), names in every language it carries; Check names unset characters once anyone is typed.

- **Story UI across games** (owner, 2026-12-09). Look's Story UI now also lists the other game's skins, after a
  line: Claire Hart Classic and Secret in the Shadows in SHS, High School Story in Cause of Death. They're read from the
  other game's library as they are, so nothing needs importing twice; with that library gone the choice reads as Auto.
  Auto still only gives a game's own cases their skin. A narrator's box under Claire Hart's skins in SHS is tall enough
  for its last line. SHS's list also has **Cause of Death**, first past the line: SHS's stories in Cause of Death's own
  look (its boxes, names, choices, pause menu and prompts), every speaker in its one colour. Pick it on the main menu.
  Cause of Death's list has **Surviving High School** there in turn (with SHS HD set up): its stories in SHS HD's look,
  each speaker in blue or pink as SHS shows them, from a reviewed list of every face; masked faces and voices with no
  face go by what the story says, and things that talk (a TV, a phone) are gray. Claire Hart Classic revision 4 and
  Secret in the Shadows revision 6 carry their casts' colours; on an older revision their speakers are gray there.
- **Show Unseen Counts** (ROADMAP 3.65, a tester's idea; owner's decisions and look, 2026-12-09). A new Marks switch
  under Show Picked Choices, off by default: under the tick of an answer picked before, the number of lines past it, up
  to the next decision or the end, not read yet. At 0 the tick shows alone. Each picked answer is played on a copy of
  the story in the background, as Choice Hints' previews are, so the count is exact for that stretch. The picked tick
  is drawn light on dark rows (the Claire Hart skins), where its white edge looked washed out.
- **All Episodes on the game chooser** (ROADMAP 3.68, a playtester's idea). A button above Bulk Import lists every
  game's episodes in one list: SHS, Cause of Death and each add-on game set up here. Its sort button offers Reading
  Order (SHS and CoD read together, as the "SHS CoD Reading Order" spreadsheet pairs them row by row, under SHS's
  seasons, then each add-on game), Release Date (by year, from sourced dates only; episodes without one come last under
  their game), By Game (the first sort) and A-Z, and the sort chosen is remembered. Each row names its game, and an
  episode with an info card (Cause of Death's, Claire Hart's cases...) has its info button. A tap opens the episode in
  its game as that game's own list would: a new one starts, a saved one shows New Game / Continue. Lists on the chooser
  scroll more smoothly on phones (the g54's All Episodes went from about 23 to 48 frames a second).
- **Skip Promos: Surveys & Link Questions** (ROADMAP 3.51). An eighth kind, the only one that answers choices for the
  player. The survey offer at the end of SHS and New Rules episodes gets Skip Survey. A question plugging another game or
  the novel gets its "No" (or its Continue, as in CoD's Halloween special and High School Story's promotions), along with
  its plug lines, Autumn's High School Story store pictures and the lines that only point at the poll. Neither the offer,
  its thank-you nor a link question counts toward an episode's read percentage any more (every episode is counted again
  once). It takes over Ad Intros, which skipped the same High School Story ad: a saved Ad Intros turns it on. The ad's
  own "Skip ad intros?" question is gone, since the kind now covers much more than the ad.
- **Skip Promos: Faceplace Ads** (ROADMAP 3.67). Keeps the game ads (Madden NFL 11, The Sims 3, Need for Speed, Pogo
  Games, Cause of Death) off Football Star's Faceplace wall: no post, no pop-up, no alert. The characters' posts stay.
- **Links to the other games open them here** (ROADMAP 3.67). A story's or Faceplace's link to a game the runtime plays
  asks "Open <game>?" in the game's own window, naming the episode it starts and saying this episode's progress is
  saved, then saves and opens that game: What Happened To Colt's two halves open each other (SHS and CoD), the novel
  links open The Novel (Extended where installed), High School Story's links open its add-on game, Faceplace's Cause of
  Death posts open CoD and its Pogo Games post opens Claire Hart Classic. A game not set up here keeps its store page,
  as do links to games the runtime doesn't play. The Colt halves' hand-off (its lead-in lines and question) now shows
  whatever Skip Promos kinds are on, since it's the story's way on. Part 2 opened from Part 1's question skips its own
  opening (the "Want to know who Colt is" lines and its "check out Surviving High School?" question) and starts straight
  into the story; opened any other way, that opening stays.
- **A game saved at a message screen loads again.** Since Show Read Lines (2026-11-29), a save taken while a message
  screen (a story's closing card, What Happened To Colt, Part 1's after its link question) was up was refused as corrupt
  and set aside. It loads now, and a save already set aside that way can be put back under its name.
- **Episode lists stay quick while read counts are made.** The % read and Unread counts were made on a thread per list,
  and every sort built a new list, so a few sorts in High School Story set 18 counting at once (the same episodes in
  several) and each tap took 13-23 s on the g54. One worker per library now counts each episode once; sorts take about
  a second while it works.
- **Autoplay Speed** (ROADMAP 3.60). General has a Slow / Normal / Fast choice under Autoplay Dialogue: how long a line
  stays once it's out before Autoplay moves on (1.5 s, 0.75 s as before, 0.3 s; a title card twice that). It's shared
  like Autoplay, and the story's pause menu has it too.
- **Read percentages for the translated stories** (ROADMAP 3.66). '07, '08, New Rules and '11's episodes now show how much
  is read beside the trophy, sort by Unread and have Lines seen on their card, as the other stories do. The count follows
  their say routines and shims and counts BREW's long lines as the pieces they're shown as; on 16 sampled episodes it
  holds every line read but the ones built while playing (vote tallies, money, MASH's fortunes, quiz questions) and a
  dozen in '07's Trick or Treat. Fall '06 and Surviving Hollywood, calendar sims that build much of their text while
  playing, count their whole lines: a score, grade, date or result line is read without counting. A bracketed line
  counts as it's shown (BREW shows it bare), a line of speech and asides as its parts, and an event's opening line with
  or without the dots it gains, so no episode is held below 100% by a form it never shows. Every episode is counted
  again once (in the background); Fall '06's takes several seconds.
- **Lines seen on the episode's info card** (ROADMAP 3.59). Once a line of an episode is read, its card says how
  much of it has been seen ("Lines seen: 61%", under Last played), by the same count as the row's percentage: its lines
  and answers over every playthrough. Fully read shows 100%.
- **Sorting Episodes On Demand** (owner, 2026-12-05). A button beside Back, labelled with the list's sort,
  opens Sort Episodes: Categories (as before), A-Z, Recently Played, Reading Order and Trophies. Each game keeps its own sort.
  - **A-Z** gives each letter a header. Numbering such as "01:" and "Set 9:" is ignored.
  - **Recently Played** lists the played episodes first, each row giving the date it was last played.
  - **Reading Order** follows the community's recommended order, with a header for each storyline season (from the
    SHS wiki's era pages). A Football sequel or premium story stays in its place and names its storyline on its
    second line.
  - **Trophies** (a tester's idea; ROADMAP 3.65) groups the episodes as Trophy Still to Earn, Trophy Earned and No
    Trophy. Each group stays in the game's order, and each row names its category. The menu offers it only while
    Extras' Show Trophies is on. A remembered Trophies sort falls back to Categories while it's off.
  - Every header still folds. The sources and matches are in `docs/EPISODE_READING_ORDER.md`.
  - **The add-on games** (owner, 2026-12-06): the translated games, High School Story, Claire Hart and the others
    have the button too, each with its own sort and only the sorts that suit it. Reading Order is left out, and so is
    Recently Played where Now Airing already is that. Trophies needs a trophy episode, and Unread an episode with a
    count (not the translated stories yet). A game with one flat list calls its usual order All Episodes.
  - **Cause of Death** has the same four sorts (`reference/COD_SPLIT_SORT_PLAN.md`). Its Reading Order follows the
    spreadsheet's CoD columns, with a header for each Volume and its name ("Volume 7: The Ladykiller"):
    - Side stories and story collections sit where they are read.
    - A collection's split stories take its place.
    - The Claire Hart cases come last, a group per game.
    - A-Z files the chapters by their names.
- **How much of an episode you've read** (a tester's idea, owner 2026-12-06; ROADMAP 3.65). In the episode lists, a
  started episode shows the share of its lines and answers you've seen, such as "17%", beside the trophy. It shows
  nothing before you start and once you've seen everything.
  - **The count** comes from a scan of the episode's scripts for every line and answer it could show. It's done in
    the background and kept in the library's `derived` folder. Lines read before 2026-11-29 were never recorded.
  - **Which episodes:** SHS and CoD stories, the Claire Hart cases, High School Story, the X360 stories and the
    novel. The
    translated stories ('07/'08, New Rules, '11 and Surviving Hollywood) show no mark for now (ROADMAP 3.66).
  - **Unread sort:** Sort Episodes adds Unread: Partly Read, Started (played or saved but not counted), Not Started
    and Fully Read, each in the game's order. Its six sorts now sit in two columns; Left and Right move between them.
- **Split Packs** (owner, 2026-12-05; `reference/PACK_SPLITTING_PLAN.md`). Troublemakers 2 and 3, A New Start 2
  and 3, and five packs with a side story become one episode per story.
  - **Where:** Data Management's Episodes page has Split Packs (SHS and CoD, when a pack is there). It is also offered after
    an import that brings a pack, and once when a library set up before this opens: on the EA screen, before "Play
    with sound?" and the flash (after the update offer). Split there opens the page once the main menu is up.
  - **The page:** Copies is Keep Only Missing or Replace All (HD preselected; your own copy on a tie). Each story
    shows the copy it keeps, and a tap changes it. The Split button sits beside the back button; it asks first,
    naming any game in progress that would be lost.
  - **Engine:** a split episode is the pack's own file without the other stories' scripts, plus a record (resource
    9, `docs/SCHEMA.md` "Split episode extension") naming the pack's menus it answers and where its story ends. It
    plays the pack's scripts unchanged, so a game saved in the pack carries on in it.
  - **Library:** `pack_split.plan` lists each story's copies, with the library's own standalones matched by their
    text. `pack_split.apply` makes the chosen ones, removes the packs, and moves a pack's saved game to the story it
    was in. A New Start 4 and 5 and Sets 9-12 can only be removed, once every chapter is held.
  - **New episodes:** Christmas Stories, all of Troublemakers 3, The Christmas Curse, Magic School Homecoming,
    Paige's Nightmare After Christmas, Mother's Day and Soul Searching. They have release dates and Reading Order
    places.
  - **Shared art for Cause of Death** (owner, 2026-12-05; `reference/COD_SPLIT_SORT_PLAN.md`): a CoD pack's split
    episodes keep only their scripts. The library holds the art once, in a "Split Packs Art" add-on it makes itself,
    so the split takes less space than the packs did, not about 680 MB more. Every distinct piece has a fixed number
    (`cod/split_art_data.py`, from `tools/export_split_art.py`), so an import or a LAN sync merges two libraries'
    add-ons piece by piece. A pack whose bytes differ from the numbered ones keeps whole copies.
  - **Shared art for Surviving High School** too (owner, 2026-12-05): its nine packs' splits hold 448 MB of art as
    whole copies, 53 MB distinct (`shs/split_art_data.py`). A split episode names the release its art is, which its
    own pictures no longer tell, so HD twins and SD Portraits still go by it.
    - Splits made before (whole copies) are made again with the art shared as their library opens, on the main menu
      under a busy card, then a notice says how much space it freed (379 MB on a test library). Each new copy is the
      same bytes a fresh split gives and carries the old one: its saves, Decision Tree, undo chain, preview and HD
      twin search move to it, and finished, trophies, read lines and the selection follow.
    - The split episodes need it, so it counts as part of the game, not as an add-on:
      - Data Management's Add-Ons page doesn't list it, so it can't be deleted there.
      - Library Info says the split episodes share their art.
      - Storage counts it with the episodes, and Verify Library calls it shared art.
  - **Cause of Death** (owner, 2026-12-05): Volumes 2-13 and 15 become their chapters and interludes, and the eight
    story collections their stories (`cod/split_table.py`). Volume One stays whole.
    - **Chapters** take the store's titles, ids and files, and stay in their Volume's row. Volumes 9 and 10's
      interludes are one episode each, holding their two stories' menu.
    - **Collections:** each story gets its own description, made from its clause of the collection's store blurb.
      The stories with no clause get new ones: Volume 8 Preview, The Christmas Curse, and Volume 13's April Fools:
      The Break-Up, March of Madness: A Good Day and Volume 14 Prologue.
    - **Copies:** Love and Bullets' Just Another Day is the Now Airing Special, and a held copy stays. Volume 15's
      holiday stories give way to Holiday Stories' own. The Christmas Curse stays with SHS: CoD's split leaves it out
      when the SHS library holds a copy (`pack_split.held_keys`).
    - **The info card:** chapters sold only two at a time (Volumes 2-4) show their own paragraph of the combo's
      description, with no price. Every new episode has a release date.
  - **CoD's HD backgrounds** find the SHS pictures they name in A New Start 2 and 3 in those sets' split episodes too,
    without scanning the whole SHS library.
  - **Soul Searching's opening** (owner, 2026-12-05): with Skip Promos' Other Games on, its Pogo plug for Claire Hart
    goes and one line stays: "This story stars Claire Hart, a clairvoyant who can sense the memories and feelings held
    in personal objects." The same happens in the whole Amanda's Valentine's Day pack.
- **High School Story's All-Stars join your school** (owner, 2026-12-08). Once you finish an All-Star's guest
  story, including the part where they enroll, they can be the classmate a later quest sends. HSS let you send them
  the same way.
  - The All-Star must be of the clique the quest asks for, such as Beckett for a Wallflower. The swap is automatic,
    happens at most once per All-Star in an episode, and skips All-Stars who already speak in that episode.
  - A quest that asks for a guy or a girl only takes an All-Star of that gender. Any other slot takes either.
  - A classmate the staging places, or one a later part goes on with, stays as before.
  - **A quest that sends any student** can take an All-Star too, but only one such swap per episode, so the
    made-up classmates don't vanish. The All-Stars whose clique the game rarely sends for come first (Janey,
    Phoebe, Hannah, Sebastian, Dizzy, Logan). Who goes first is shuffled for each episode.
  - **No All-Star goes into a romance that isn't theirs:** Romeo and Juliet's stage kiss, the Art Festival couple,
    Greek Holiday's kisses, the Prom clique story's crush, the blog couple and a few more. Nor does Sebastian, the
    movie star, ask "You're saying I get to be in a movie?". The list is in `hss.STAR_FREE_SLOTS`.
  - HSS's own checks of who is at your school now answer from the same record. So the All-Star Party, Star-Crossed
    and Get Out the Vote only show the All-Stars you've recruited (before, they showed everyone). Ace, who has no
    recruit part, is always there.
  - Reach: 225 episodes have a slot an All-Star can take (449 clique slots and 200 any-student slots). The Student
    Government twins and Shane fill the most clique slots.
- **High School Story's Story Order follows the game's own history** (owner, 2026-12-08). The side episodes had been
  all over the place: the 2018 events came after chapter 5, and Beckett and the dates came before Payton's dating
  lesson in The Party Girl. Also, the player talked as if the school were built up already. The order now:
  - Places the stories, events and dates released with chapters 88-106 where they came out, never before what unlocks
    them. The release dates come from the HSS wiki and the game's announcements (`hss_release_dates.json`).
  - Waits for milestones: no Dates before The Party Girl, and no Guest Stories until the school is saved in The Final
    Challenge. A story also waits for the chapter that introduces its cast, and for a guest's own story when it has
    them (Ellie's Who's That Girl? before The Cookie Crumbles, Hannah's before This Means War).
  - Brings the guests' own stories forward, about one every two chapters from chapter 16. Each one goes as early as
    its text allows, found by reading it against the chapters: The Hedgehog after The Showdown, The Musical (with its
    two sequels) after Pandora's Revenge, and so on to Into The Woods after chapter 42. The Musical and Breaking
    Routine also no longer come after Kara has made friends with you. The guests' sequels and dates stay where
    release order puts them, and the other side episodes keep their order.
  - Spreads the older side episodes about two or three to a chapter, in release order. The Clique Stories fill the
    early chapters. A yearly event goes by its first run, and the hand-placed episodes still keep their places as
    the earliest they can go.
  - Keeps each list in HSS's own numbering, with a series together and a guest's date after their story. Extras stay
    at the end. The add-on is revision 39.

### Changed

- **Faster menus and pause menu on phones** (owner's performance pass, 2026-12-10; testers found menus sometimes
  slow). Measured on the g54:
  - Options pages on the main menu went from about 38 to 58 frames a second: the page is kept while it rests, and the
    settings it reads are worked out once, not every frame.
  - All Episodes opens in about a fifth of the time (its slowest frame, 1.4 s, is now about 0.3 s) and scrolls at
    about 55 frames a second instead of 43: list rows are kept as pictures while they scroll.
  - The pause menu over a story went from about 23 to 51 frames a second. The scene under it was still drawn every
    frame, hidden by the tinted picture; and Story UI's list read each add-on's index again every frame.
  - Resume no longer freezes the screen while the music finds its place (0.7 s, 50 s into a song): the song is moved
    back while the menu rests, so Resume only unpauses it, at the same place as before.
  - In stories: the look picker went from about 46 to 60 frames a second and a waiting chapter card from 39 to 54
    (both keep their picture while nothing moves), and the minute's autosave pauses a story about half as long.
  - SHS's football game went from about 27 to 55 frames a second (its help panel is kept, and the turf is copied
    rather than blended).
  - Mini-games: High School Story's bubble game went from 52 to 59 frames a second (over its opaque background the
    canvas is opaque, and nothing is drawn under it), and SHS '11's Memory and Reflex from 53 to 58 (the canvas is
    cleared once, not twice). The word grid's haze takes about 2 ms less of each frame in play (it is enlarged into
    the same picture each time). Claire Hart's rounds, the BREW catch game, the jewel puzzle, both New Rules arenas
    and Cause of Death's story screens already held 52-60 and are unchanged.
  - The main menu's entrance: SHS's went from about 42 to 48 frames a second and Cause of Death's from 51 to 56. The
    menu's song is decoded in the background and starts a frame or two later (it held one frame for 0.3-0.5 s), the
    photo's spin turns only the part that shows (half the work while it's zoomed in), and the menu's art is read
    during the EA flash's opening hold rather than on the menu's first frame. Opening a game still holds the game
    chooser for about 0.25 s.
  - Word games on phones: the word grid went from about 28 to 46 frames a second in play, with real matches (its haze
    turns 25 times a second rather than every frame, and stands still under Limited Animations); the word game from
    about 40 to 48 (its timer layer is cleared and drawn only where the timer and the running man are); '11's Memory
    for Word Grid from 49 to 52. A screen drawn on its own layer no longer clears the story's canvas again each frame.
  - The word grid's turning haze no longer shows its corners on tall phones (from 9:16 up): it is a little larger there.
- **A hinted typed answer opens with an empty field** (owner, 2026-12-09). With Choice Hints on, a typed
  puzzle whose field the story fills ("Guess" in Soul Searching and Cause of Death's Volume 8, "Password" in Love and
  War) now opens empty with the faint answer, instead of the word hiding it until you deleted it. Only until you type;
  a name entry keeps its text.
- **Options in short pages** (ROADMAP 3.70, owner 2026-12-09). General (11 rows in SHS) and Extras (15) are split
  into short pages, each still one tap from Options: **General** (Preferred Language, Start In, Check for Updates),
  **Display** (Aspect Ratio, Side Panels, Backdrop, Limited Animations, Text Animation), **Reading** (Autoplay Dialogue,
  Autoplay Speed, Skip Promos, Allow Skip Ahead, Allow Undo), **Sound** (now with a device's Vibration), **Play Aids**
  (Disable Choice Timer, Choice Hints, Ask to Skip Mini-Games, '11's Memory for Word Grid, Use Translated Mini-Games),
  **Marks** (Show Read Lines, Show Picked Choices, Show Unseen Counts, Show Trophies and the trophy list, Bonus Scenes)
  and **Look** (DSi Backgrounds, SD Portraits, SD Background Tints, HD Portraits in CoD, Story UI, Title Screen Music).
  A page with nothing for the game open is left out. Settings keep their values: only their pages moved.
- **Data Management acts on the game that's open** (ROADMAP 3.69, the owner's idea). Inside a game, Delete All Saves,
  Reset Names & Choices and the Episodes page's lists (Mark as Finished, Mark Trophies, Delete Episodes, Export
  Episodes, Reset Decision Tree) now touch that game alone: in High School Story, its saves, marks and names, not SHS's;
  in SHS or Cause of Death, their own episodes, not the add-on games'. Their questions and notices name the game.
  Split Packs is offered in SHS and CoD themselves. The game chooser's Data Management still acts on whole libraries.
  Every add-on game now keeps its own names: the X360 stories, Claire Hart Classic, Secret in the Shadows and add-ons
  made by players shared SHS's or CoD's table before. Each starts from a copy of it, and Secret in the Shadows' case
  journal moves out of CoD's table into its own. Reset Settings in a game asks what to put back: This Game's Settings
  (its look, music, hints and mini-game options), Shared Settings (the options every game shares) or Both; the game
  chooser's Reset Settings is the complete reset, every game's own settings, Start In and the chosen folders included
  (before, other games' own settings survived it). Back Up Progress in a game backs up that game alone, in a file named
  after it, and Restore Progress there restores that game alone, from its own backups or its part of the library's
  whole ones (marked "whole library"); every other game keeps its progress. An older version of the app refuses a
  game's backup instead of restoring it as a whole library's. The game chooser keeps whole-library backups. Sync
  from inside a game sends that game alone: its saved games, names, marks and episodes, and its own settings in place of
  the shared options; the receiving device replaces only that game's progress (backing up that game's first, when
  asked) and keeps its other games as they are. The game chooser still syncs whole libraries. Both devices need this
  version (sync protocol 4). In a game, the Library page's Library Info, Storage, Verify Library, Rebuild Previews
  and Add-Ons show that game (Storage lists the parts its library's games share apart); Rebuild HD Art still rebuilds
  the whole library's, which its games share, and says so. Delete Library is on the game chooser only, and an add-on
  game has Delete <Game> instead: its episodes, progress and the add-ons no other game uses go, and it asks whether
  its names and own settings go too, then returns to SHS's or CoD's menu. SHS and CoD have no in-game delete.
- **Choice Hints' look on SHS HD's rows** (ROADMAP 1.15). A hinted row keeps its own colour under a soft wash of the
  hint's, with a coloured bar on its left edge, as the Claire Hart skin's rows already had; it was the whole row filled.
  The older choice box draws them the same way.

### Fixed
- iOS: the episode grid (Play/Resume's tiles) scrolls at 55-60 frames a second on the iPad; it ran at 16-30. Each tile
  is now drawn once into a picture of its own and kept while it looks the same, so the iOS side moves the grid on the
  GPU instead of redrawing every tile's shadow, card, tags and caption on the CPU each frame.
- iOS: a copied piece of an opaque picture stays opaque. High School Story's bubble game cut its background that way,
  its canvas kept every frame's bubbles under the new ones, and the iPad drew them all again each frame (3 frames a
  second; now 58).
- Episodes that ask for the player's look before their title card get a preview again: the preview maker picked the
  first portrait over and over instead of confirming it, and marked the episode as having no card (SHS's Lauren's
  Story, Matteo's Date, Peter's Story and Sierra's Challenge, and every High School Story episode). Episodes marked
  that way are tried once more.
- Back on a game's Reset Settings page (Data Management) stopped the app: it went to a page that doesn't exist
  instead of Data Management.
- Split Packs no longer reports "a game in progress could not be kept" for a pack saved at its own menu, before any
  story was picked (Cause of Death's First Date, First Kiss, First Kill): there was nothing of a story to keep.
- All Episodes runs at 60 frames a second on the iPad, standing still and scrolling (it held 57, and 49 while
  scrolling): the app screens' orange and blue buttons are made once and kept, not drawn again every frame.
- All Episodes no longer shows the top of the chooser's kiwi over its card's edge on a 3:4 screen (iPad).
- Split Packs shows titles as the episode lists do ("The Dance Dilemma", not "The Dance_Dilemma").
- An answer picked in another language (SHS '11's Italian, a DSiWare language, a Creator story's Story Language)
  counts toward its episode's read percentage and shows its picked mark in any language: answers are kept by the
  story's own text, as lines already were. Answers picked in another language before this are picked again once.
- A split episode's read percentage can reach 100% (a tester's report: Volume 8 Preview stuck at 90%). Its pack's
  menus, which the split answers for the player, and scripts it never plays are no longer counted, and a pack line it
  passes before its story counts as read. Paige's Nightmare After Christmas split out of A New Start 3 starts at its
  story instead of showing the season's episode menu (it answered a fifth entry the menu doesn't have); splits already
  made are mended as they're read. Counts are made again (unread COUNT_VERSION 5).
- New Rules translations make the player who their smartphone versions do, at the same lines, instead of guessing
  from choices and the narrator (ROADMAP 4.16): choices show the player, as the smartphone stories' do. Best Party
  Ever's Truth or Dare keeps Brendan as the player until the scene changes, since both its choices are his (the
  smartphone story switches to Spike as he walks in). Stories with no smartphone version keep the guesses. The stories
  are at version 4 (those the named-line rules changed, and Train That Brain!, at 3; a rebuild at the same version still
  replaces the old copy); their text is unchanged.
- New Rules translations' casing, from a read of every line of all 51 stories (owner, 2026-12-11): Best Party Ever's
  myPod, "Press OK to start" and the other mini-game and survey strings, a story's title inside a line only where its
  smartphone version writes it so ("the concert", "a skate video"), Andy Cannelloni's title, about 70 single lines our
  translator missed, and 180 slips the original writers made that the smartphone stories share (listed in
  SMARTPHONE_CASING_SLIPS.md for a later fix there). Case only; the stories are at version 3.
- A Cause of Death story in Story UI's Surviving High School look closed the player when a character's
  relationship icon showed (a Creator episode's characters have them). The look now shows SHS HD's own heart, skull
  and smile there, with their ring and fall.
- The Creator's SHS colour menu named its colours wrongly: "Pink" gave a blue speaker, "Blue" a pink one and "Gray" a
  gold one. It now reads Gold, Blue, Pink, Gray, the colours SHS draws; saved projects compile exactly as before, so a
  line that looked wrong in the menu was always drawn as it now reads.

- **Surviving Hollywood no longer stops at the job board's fifth call** (2026-12-09, found by explored playthroughs).
  Once all four jobs (pet groomer, advertiser, executive assistant, lifeguard) had been taken, the bulletin board's
  "(Call them.)" stopped the story with a script error. The demo sets a flag bit there that its 32-bit numbers ignore;
  the translation's 16-bit flags now leave any bit outside 0-15 alone, as the demo does. The Bright Lights is rebuilt
  as version 4 (an import replaces the old copy).
- **Undo goes back past a mini-game it lands on** (2026-12-08, looking into a tester's Undo report). With Skip
  Mini-games off there's no prompt before a game, and an Undo there always started the game over, so once Undo landed
  on one (a word game, a word grid, football), each further Undo restarted it and nothing before it could be reached.
  Undo now starts a game over only once it has had a move since the story reached it (or Undo landed on it); before
  that it goes back one, as it does at the skip prompt.
- **Typed answers get their faint hint in SHS HD** (owner, 2026-12-05, playing Soul Searching; ROADMAP 3.64). With
  Choice Hints on, SHS's HD entry panel worked the answer out but never drew it. It now shows it as the SD, iPhone and
  Cause of Death panels do. A sweep of every SHS episode in the library, the translations included, found 26 typed
  prompts:
  - 13 get an answer, among them Soul Searching's "Jacket", Magic School's "Apero", Set 9's "Ruler", Love and War's
    "Howiebear" and Queen of Hearts' "Glitter".
  - **Halloween: In Colt Blood** now gets "Moustache". The script also lets you through on "Uncle", a give-up word,
    so the hint used to stay blank. When the answers that go on split, the hint now takes the continuation that two or
    more spellings share ("Moustache", "Mustache") over a single word. One spelling against one still gets no hint.
  - The other 13 are free names (your name, a familiar's, a dragon's, the M.A.S.H., Surviving Hollywood and Fall '06 entries), where a
    blank hint is right.
- **A newer episode version no longer loses your progress** (owner, 2026-12-08). When an update changed an episode's
  scripts, the copy it replaced took its finished mark, trophy, last played time and lines read with it, so the list
  showed the episode as new again (31 High School Story episodes on the g54). The new copy now keeps those marks. A
  game in progress in the old copy still can't move, since a save loads only in the version it was made in.
- **High School Story playtest fixes** (owner, 2026-12-08):
  - **A line HSS gives the player now shows on the player's side.** The Party Girl's "Are these girls bothering
    you, Payton?" is the player's own line, but it showed on the right, where other characters stand. Pandora Revealed
    and The Water War had the same problem. In three more, the speaker can be you (whoever dates Katherine, Ezra or
    the Prom clique's pick), and those lines now check who it is.
  - **Date nights offer only students at your school.** The Party Girl offered Max, Mia and Kara, who are at Hearst.
    Mia comes in once she transfers, Nishan, Sakura and Wes once they join, and Max and Kara once their own Date has
    come in Story Order.
  - **Dates are titled with whom**, as in "The Art of Love: A Date With Autumn". Title cards keep the title alone.
    All-Star Date, a "what if" date with Julian, moves from Events to Dates.
  - **23 Dates now open with HSS's "what if" line** ("Have you ever wondered what it would be like to go on a
    special date with...?") unless you date that person. Their scripts never had one, because HSS said it on its
    Fantasy Photo Booth screen. Playing a Date never changes who you date.
  - **Timed menus with shuffled answers lost an answer.** The engine's shuffle moves the answers but leaves the
    hidden timer answer's row hidden, so "..." could take a real answer's place, as in The Cybersmiler's phone call.
    These 310 menus in 151 scripts are now shuffled once when the episode is built, as Extra Credit's questions are.
  - **Eleven episodes get better pictures, music or lines.** Examples: the Jeep on Zoo for Two's safari, an
    elevator up to the gala in You're All That, one field by day and night in Breaking Routine, a school kitchen for the
    Valentine's cupcakes, and a high-rise restaurant at The Tower. Autumn's upset "it's nice" now plays in The Last
    Minute Birthday, which is about her birthday; The First Party gives her a happy reply instead. That's Rich drops
    a narration it repeated and the music change it made two lines apart. The add-on is revision 40.
- **Long words and italic narration broke out of their boxes** (owner, HSS, 2026-12-08). A word too long for a
  line, such as "betraying-Hearst-by-transferring", now splits after its last hyphen that fits, not mid-word. HD
  narration with italic emphasis now measures its box in the italic face, so the box is wide enough for the line.
- **A long narration's last line ran under a Story UI skin's button** (owner, HSS on the g54, 2026-12-03): in SHS a
  skin's narration box grew HD's 20.9 units a line while its text steps 24.9, so each line lost a little more room. A
  page of six lines met the button, and a seventh went to a page of its own. The box now counts the skin's own step
  (`dialogue.narrator_height`); one- and two-line boxes are unchanged.
- **High School Story's unfinished episodes looked finished** (owner, 2026-12-06). In its skin's lists the play and
  pause icons took the skin's teal, a green like a finished episode's. They're now the skin's red; finished episodes
  stay green, and Data Management's tick boxes keep the teal.
- **The last High School Story screens without its skin** (owner, 2026-12-08). "Miss An Episode?" and the Yes / No
  windows now wear the skin, as Claire Hart's do in CoD: Delete Saved Game?, Exit Game? before a link,
  and Data Management's questions and notices. The end menu takes the skin's panel and rows, and each question its
  popup and pills (`desktop_skin_windows.py`, shared with CoD).
  - **Story Order** joins "Miss An Episode?" in a game that has one, above Episodes On Demand.
- **Undo went back chapters after Allow Undo was switched back on** (a tester, CoD's Volume One, 2026-12-06). The tester
  had Allow Undo on in chapter 1, then off. In chapter 3's warehouse fight they switched it on again, and Undo went back
  to chapter 1. The episode's chain kept its old saves while Undo was off.
  - Now the first new stop reached while it's off drops them. They stay if the story still sits on the chain's last save
    (a resume).
  - Switching Allow Undo on mid-story takes a save where the story waits (a line too), so the first Undo comes back
    there rather than to the episode's start.

## 1.2.0 (shshd-runtime)

### Fixed

- **iPad/iPhone notices named a folder by the app container's id** (v1.2.0 iPad smoke test, 2026-12-03): Back Up
  Progress said "Saved to A559DB35-... / Documents / SHSHD Runtime Backups". A folder in the app's Documents is now
  named as the Files app shows it: "On My iPad / SHSHD Runtime / SHSHD Runtime Backups" (`Application.folder_text`,
  `USER_FOLDER_SHOWN`).
- **The Creator's MCP `project_update` couldn't set a project's options** (v1.2.0 smoke test, 2026-12-03, the frozen
  Creator): its `options` were taken as a choice's answers, so neither the settings that need no add-on (SHS's BREW
  four) nor CoD's `narration_portrait` could be set through MCP ("Options must be a list" / "Invalid choice"). They are
  `{name: true or false}` now, as the model checks them; the Creator's window was never affected.
- **A Cause of Death save made mid-line could be set aside as corrupt after Story UI changed** (v1.2.0 smoke test,
  2026-12-03): the skin lays out the dialogue page, so a line saved in one skin no longer matched its page in another,
  and Continue said "Save file was corrupt". The page is now laid out again from where it was being read, as an old IPA
  save's is (`Session.from_snapshot`).
- **The main menu ran at 20-32 fps on the g54** (g54 round, 2026-11-30): an idle menu rebuilt its whole backdrop (wood,
  photo, ribbon, title) and rescaled every button piece each frame. Once the opening has settled the backdrop is one
  still picture made once, and each piece is scaled once (`HdMainMenu.backdrop_still`, `scaled_piece`).
- **The pause and Options menus' pages didn't glide after a flick** (owner, 2026-11-30): History, Help & About, the
  Quest Journal and every page of rows now coast on as the episode picker, the story tree and long choices do, on touch
  hosts; a press catches the glide without tapping what's under it (`desktop_pause_hd.scroll_fling`).
- **The Xbox 360 Diss Battle's music jumped where it looped** (owner, by ear): the original's fade-out falls after the
  point it can loop from. The add-on's `dissdown` (revision 24) is cut at 42.634 s, its first 5 ms blended from what
  followed the cut so the seam has no step, and kept as WAV: an MP3's encoder silence (about 33 ms) would gap every
  loop, and the iPad can't play Ogg (`x360.LOOP_ENDS`). `translated-v1/SHSHD_X360_v2.zip`, and the add-on alone in
  `updates/SHSHD_X360_update_v2.zip`.
- **An SHS '11 quiz that timed out stopped the story** (found by C3's walks; fixed 2026-11-29): Best Party Ever's
  translated quizzes ask through service 4 (their answers shuffled) and time out to the native quiz's 1000, "time ran
  out", which the engine tried to map through the answers and stopped with "Incremental choice timeout index is out of
  range". SHS now returns a selection past the options unmapped, as CoD does (`TIMEOUT_PAST_OPTIONS_UNMAPPED`), so a
  timed-out quiz plays the script's own "Too slow! You lose!" branch. All five SHS '11 stories walk through.
- **A Creator episode's Secret in the Shadows round required Classic's rounds** (found writing the v1.2.0 Creator guide,
  2026-11-29): a Hidden-object round node always declared `chcrounds`, and kept it, whatever its round, and never
  `ch2rounds`; an episode playing only the sequel's rounds asked players for Classic's. A round now declares the add-on its
  key plays from (`addons.round_addon`: Classic's, the sequel's or an add-on's), as it's added and when its round
  changes, and `chcrounds` goes when no Classic round is left.
- **Lines listed in brackets** (C3/C4, 2026-11-29): the '07/'08 translations blank a narration line's parentheses
  before showing it (thoughts and signs arrive without theirs too), so the lists, which key the script string, missed
  them: 73 '07/'08 trophy lines never earned, 30 bonus verdicts weren't skipped and 81 promo lines weren't passed.
  A line is now looked up as shown, then in its brackets (`promo_lines.forms`).
- **Memory kept after an episode ends** (g54 round, 2026-11-29): the story classes' method caches let go of an
  episode's view only when the next one started, so an ended episode's renderers, its Desktop and its art stayed
  (about 450 MB on the g54 after User Test). They now go when the app lets go of the story (`Application.drop_game`): 555 →
  303 MB after SHS's first episode.
- **Claire Hart's games listed as missing** (g54 round, 2026-11-29): an add-on from before the chooser's icon spec
  (Claire Hart Classic revision 2, the sequel's 3) made its game a missing one, its episodes locked, although the
  add-on was there. An add-on named as one of the profile's games is that game, with a blank icon
  (`game_chooser.library_games`).

- **A skipped word game's score** (ROADMAP 3.30): a won skip scored 32767, which a Creator story that shows the
  score printed. It now scores a perfect game: every pick in the quiz's time at HD's pace (16 for a 20 s quiz), never
  under the story's winning threshold as Choice Hints finds it (15 where it can't tell), so every win stays a win
  (`WordGame.skip_score`).

- **Sync's Receive page showed the kiwi logo through its text** (ROADMAP 9.14): the host's own text pages (Receive,
  Library Info) are now drawn solid; the game's own text pages keep their see-through card.
- **Tests no longer write the real settings.json** (ROADMAP 9.9): every test that builds an `Application` passes its
  own (`tests/scratch_settings.py`). A layout walk and an atlas composite no longer leave a cycle for the collector
  (ROADMAP 9.24: `LayoutBank._walk_layout`, `SpriteAtlas._flatten`).

- **A fast drag on a word grid skipped cells** (ROADMAP 3.19): the grid saw only the cell under each pointer event, so a
  cell crossed between two broke the word. The cells crossed between pointer points now join in order, sampled along
  the drag (`Desktop._grid_crossed`); the grid's own rules still decide each.

### Added

- **Secret in the Shadows' Case Journal as the game's own notebook** (owner, 2026-12-02): the pause menu's Case Journal
  opens the game's open notebook over the dimmed story, every part's notes so far set on its pages and opened where the
  newest part begins, its corners turning the pages (the arrow keys too) with the page-flip sound, the close button,
  Escape or a tap anywhere else closing it. The story stays paused under it, its music too, and closing it shows the
  pause menu again; a tap counts only if it began on the book (the menu's row opens it on the press). A frame no taller
  than 2:3 shows the whole book, with the game's corners from three pages; a taller one (a phone) a page at a time, at
  twice the text size, its two arrows along the book's foot from two pages (owner's g54 review, 2026-12-03). Its art, sound and layout are in `ch2` revision 5 (from the game's JournalUI prefab); an older
  `ch2` keeps the journal's pages (`desktop_case_notebook.py`, `cod/profile.py` NOTEBOOKS).
- **How To Play for Claire Hart Classic's rounds** (owner, 2026-12-02; ROADMAP 3.34): a "?" in the round's top bar (the
  right socket, where Classic's options gear was) opens eight pages shown as a case's narration is: Claire in the
  narrator's small ring on the narrator box, no name tab, the text wrapping around the ring (upright, not narration's
  slant) and the Continue pill, at the story's own size, over the round screen dimmed but for the part each page tells
  of (the list, the combo, the hint, the power-ups...). A tap finishes a line, then turns the page; the round's clock
  waits while it shows. Classic had no round tutorial of its own (its code names `howToHOG`, with no data), so the pages
  are new. `chcrounds` revision 3 carries them (the art is `chc`'s; `claire_hart.py rounds --patch` adds them to a built
  revision 2).
- **Secret in the Shadows' How To Play on a phone** (owner, 2026-12-02): taller than 4:3, its pages are restaged: the
  game's own picture whole at the top, Claire's box under it across the frame (its tab and arrow kept) with the text 1.8
  times larger and wrapped anew, Claire standing behind it as before. At 4:3 it stays the game's own stage.
- **In The Cards' guest line, reworded** (owner, 2026-12-02; ROADMAP 3.2's last piece): with Skip Promos' Other Games on,
  Cause of Death's two In The Cards side stories still drop their Pogo plug, but its line about Claire Hart, the
  episodes' guest, stays, reworded to stand on its own ("This episode's special guest is Claire Hart, a clairvoyant who
  can sense the memories and feelings held in personal objects."). A swap can now carry new text as well as cut a line
  short (`promo_lines_data.SWAPS`, `tools/export_promo_lines.py` REWORDED); the episodes are untouched.
- **Claire Hart's cases earn trophies from their rounds** (owner, 2026-12-02): a case finished in one play with its
  hidden-object rounds averaging four stars or more (a skipped round counts 0) earns its trophy, in both games, with
  their rounds add-on. The Level Summaries' half-stars ride in the engine's numbers (owner -30002), so saves, Undo and
  Skip Ahead carry them; the cases show as trophy episodes wherever C4's trophies show (`score_lines.case_trophy`).
- **Secret in the Shadows' object names in Classic's casing** (owner, 2026-11-30): each word capitalised ("Bag of
  Apples", "Emergency Evacuation Plan"), short joining words small, words with their own capitals kept ("ECG", "CDs",
  "WiFi"); its caps-lock slips and three names split in the wrong place ("Tennisr acket") put right. Display only, in
  both Round Styles (`claire_round_style.display_name`); the add-on is unchanged.
- **History has the lines Skip Ahead passes** (owner, 2026-11-30): the page tells the whole story so far, the line a
  skip lands on included; they still count as unread for Read Lines Only.
- **Rewind from History** (owner, 2026-11-29): with Allow Undo on, each "You chose" entry on the History page whose
  choice still has its Undo save is underlined; tapping it asks "Go Back to This Choice?" (progress since is lost) and
  goes back to that choice, faded in as Undo is, ready to pick again. The saves after it go, so Undo carries on from
  there. Each answer entry keeps its choice's point (`[scene, "choice", pc, steps]`), and the Undo chain reads its saves'
  points from their files' heads (`UndoChain.points`, `rewind`).
- **Show Picked Choices** (owner, 2026-11-29): an Extras switch under Show Read Lines, off by default: an answer picked
  before, in any playthrough (this one too, so after Undo the answer just taken), has a grey tick at its row's right
  end, where a chapter's trophy sits; every choice, quizzes too (nothing in the scripts tells one apart: a timer running
  out to 1000 is the usual timed story choice in both games). The answers are kept in the read-lines record (F4), so
  they are backed up, synced and cleared with it. A timeout isn't a pick.
- **History** (V120_PLAN.md G1; owner, 2026-11-29): the story's pause menu has **History** under Save / Load Progress
  (also the **H** key): the story's last 100 lines, each with its speaker's name (a narrator's alone), and each answer
  picked (`You chose: "..."`, after the choice's own line), on a text page in the game's own card, newest at the
  bottom, opened there. Lines a skip passes aren't on it. Saves keep it (save version 51; an older save's starts
  empty), so Continue, Load Progress and Undo show what came before.
- **Show Read Lines** (V120_PLAN.md G2; owner, 2026-11-29): an Extras switch, off by default: a line read before this
  showing (F4's record) has its text drawn softer, laid on the box at 150/255, the same in any font, colour and skin
  (DialogueRenderer.read_softly; the line's `read_before`, set as it shows). The line on screen as the record reaches a
  session is noted now too: an episode's first line, shown before the app handed the record over, was never kept.
- **Last played on the info card** (V120_PLAN.md G4; owner, 2026-11-29): an episode's info card says when it was last
  played (F3's record), under its airdate and price. Episodes without a card don't gain one (to revisit before v1.2.0).
- **Trophies in Extras** (V120_PLAN.md G5; owner, 2026-11-29): under Show Trophies, "Trophies: 42 of 407" for the open
  game (one per episode, an older copy beside a newer counting once); it opens a page of those still to earn, then those
  earned, by name. Hidden with Show Trophies Off.
- **Save Progress and Load Progress** (V120_PLAN.md F6, ROADMAP 3.15; owner, 2026-11-29): the story's pause menu has
  Save Progress under Undo, keeping the game in the episode's own slot beside the autosave (F5 did, unlisted), and Load
  Progress once one is kept (F9), faded in from black as Undo's is, the Undo chain starting again from it. The New Game /
  Continue popup has **Load Save** for that slot where one is kept (Continue still takes the newer of it and the autosave).
  HD, SD and CoD menus alike; the test channel's `picker load` presses it. Load Progress and Load Save ask first
  ("Load Saved Game?"), and Save Progress before replacing a kept game ("Replace Saved Game?"), in the game's own window
  (V120_PLAN.md G3); F5 and F9 act at once.
- **Storyboard cutscenes in Cause of Death** (V120_PLAN.md F5, ROADMAP 3.11): CoD's service 70 answers the cutscene
  query (selector CUTSCENE_QUERY) as SHS's does, so a CoD story plays its storyboard cutscenes (service 218) where the
  player draws them, and the Creator lets cutscene nodes into CoD projects.
- **Skip Ahead over read lines** (V120_PLAN.md F4, ROADMAP 3.4; owner, 2026-11-29): Allow Skip Ahead is now Off / All
  Lines / Read Lines Only (the old switch's On is All Lines). Read Lines Only also stops at the first line not read
  before. Every line shown is kept as read in player.json (`read_lines`, by episode and script), backed up, restored,
  synced and cleared by Delete All Saves; a skip marks none of the lines it passes (`Session.line_key`, `skip_ahead`'s
  `read_only`). The test channel's `set skip_ahead` takes off / all / read (on is all).
- **Recently Played** (V120_PLAN.md F3, ROADMAP 3.47; owner, 2026-11-29): in an add-on game without air dates (New Rules,
  '07, the X360), the main menu's Now Airing is Recently Played: the episodes played, latest first, each saying when, then
  Not Played Yet in the game's order. Each episode's last start is kept in player.json (`played`), backed up, restored,
  synced (the later time wins) and cleared by Delete All Saves. **Back Up Progress now keeps the trophies** too: C4's
  were restored and synced, but a backup never held them (`Application.player_data`).
- **Now Airing for SHS '11 and Surviving Hollywood** (ROADMAP 3.48): their own release dates, researched in
  `reference/Other Games/docs/ADDON_GAME_DATES.md`: '11's five stories on 2010-08-10 (built in at its launch) and
  Hollywood's Chapter 1 the week of 2007-08-06; never their smartphone twins' dates.
- **Episode descriptions** (owner, 2026-11-29; ROADMAP 3.53): an episode can carry its own description (resource 8,
  `episode_info.py`, with other languages), shown on the episode info card in any game as Cause of Death's store
  descriptions are, with the lists' airdate. The Creator's **Description** field (under the title; its translations in
  the Translations' `description` row, and MCP's `project` edit) writes it. The Claire Hart translators write the
  games' own text: Secret in the Shadows' case descriptions (all 51 cases; case 45 ships only a placeholder, so its text is Pogo's store blurb, read at build time from the research map with `--descriptions`) and
  Classic's part descriptions, a line per part under its title (all 107 cases; the game describes parts, not cases).
  A skinned card starts its text in the skin popup's text band, under the sequel's rule, where it fits. An episode
  can also declare its price (resource 8's `price`, the Creator's **Price**): the Claire Hart cases show what the
  whole case cost in Pogo's gems, with its Club price where every part's is known ("60 Gems (Club: 20)"), read at
  build time from the research map with `--prices`. Three part titles take Pogo's store spelling where the game's is
  wrong: Classic's *Puzzling Memento* (CASE 16), the sequel's *The Wheel Turns* (7.6) and *Claire's Heart* (31.4).
- **Best-score trophies** (V120_PLAN.md C4; owner, 2026-11-28): an episode earns its trophy when it shows its own
  verdict for the best result ("You got the perfect score!", "In fact, you were perfect!", '07/'08's narrator verdicts,
  Day of Diss's 3 of 3 objectives...): 407 episodes' lines, each reviewed by the owner (`reference/C4_REVIEW_BATCHES.md`,
  kept as digests in `score_lines_data.py`, exported by `tools/export_score_lines.py`). A bundle's chapters earn theirs
  one by one; the bundle's comes with the last. Trophies are kept in the library's player.json as they are earned,
  backed up, restored and synced; Delete All Saves clears them, and an episode unmarked as finished loses its own.
  Data Management's Episodes page has **Mark Trophies**, a tick list of the episodes that can earn one: a ticked
  episode has its trophy (a bundle every chapter) and is marked finished too. The episode lists show it beside the play
  button, the tile grid on a plate at the tile's bottom left, and a bundle's own chapter menu at each chapter's row
  (its options read from the script: the chapter each one starts). Extras' **Show Trophies**: Show Earned (the
  default), Show All (every episode that can earn one, those not earned yet greyed) or Off (none shown, Mark Trophies
  hidden; they're still kept).
- **Bonus Scenes** (V120_PLAN.md C4; owner, 2026-11-28): an Extras choice, each game its own (SHS, CoD, '08, New
  Rules, '11), for a bonus scene the player's score missed: Off (as the game plays it), Ask ("Show the bonus scene
  anyway?" at that moment) or Always Show. The bonus opens at its own test in the script (372 tests, each checked
  against its script, `score_lines_data.GATES`), after any extra-credit offer; the score is untouched, the bonus earns no
  trophy, and its "you were perfect" lines are skipped or cut to their bonus part (the owner's review, batch C). A save
  made while it asks is the game just before the test, so a load asks again. '08's 3.4, 4.1, 7.4, 7.5 and 7.6, whose
  bonus is a part of the story of its own, open it at the counter's test that picks that part.
- **Skip Promos** (V120_PLAN.md C3; owner, 2026-11-28): one General row whose page checks the kinds of promo to skip,
  each on its own: Ad Intros (the High School Story ad episodes, as Skip Ad Intros did), Store Plugs, Social Media,
  Other Games, Announcements, Next Time & Sneak Peeks and Sign-offs. Checked kinds' lines are passed unseen wherever
  they come in an episode, in SHS, CoD and the translated games alike: 676 lines, each reviewed by the owner in its
  script (`reference/C3_REVIEW_BATCHES.md`), kept as digests only (`promo_lines.py`, exported by
  `tools/export_promo_lines.py`). A lead-in ("Before we tally your score, a few messages...") goes only with the plug
  after it, a connector ("And now...") only after a skipped line; congratulations, bonus-scene markers, cliffhangers,
  recaps and choices always stay. It replaces Skip Ad Intros and Skip Upsell Intros (their settings carry over:
  Skip Upsell Intros as Store Plugs, Social Media and Other Games), and the story's pause menu lists it too.
- **Choice Hints on many more choices** (`reference/CHOICE_HINTS_PLAN.md`; owner's decisions, 2026-11-27). A preview now
  ends at every stop (Claire Hart rounds, New Rules' arena) and keeps what a branch showed before its budget ran out;
  other notices mark an answer amber ("changes something"); the X360 prototype's reactions, Surviving Hollywood's tones
  and stats (a cost every option shares set aside), and BREW's own 0-100 relationships and brains/athletics count; and in Creator stories an answer that only asks the question again is wrong, chains of quick picks
  included (a pick after a wrong one all red; each new attempt read afresh, not by the last one's picks). Typed answers
  are hinted in every game, worked out beside the frames.
- **The game chooser lists the add-on games** (V120_PLAN.md C2; owner, 2026-11-28): a grid of icons, SHS and CoD
  first, then the games their add-ons hold (SHS '07, '08, '11, Surviving Hollywood, New Rules, the X360 prototype,
  Claire Hart Classic, Secret in the Shadows, User Test), in one row that slides sideways like the episode grid's (owner,
  2026-11-30: drag it, or the wheel; the next game peeks in at the edge) with **All Games** showing them all, the one
  played last first. Opening one opens its library as that game: its title look and tune on the main menu, its episodes alone
  in the episode lists. Start In and Last Played take them too, and the main menu's Switch Game now leads to the chooser.
- **Now Airing in SHS '08 and both Claire Hart games** (owner, 2026-11-28): '08's episodes by the dates they're set on
  (its weekly releases, November 2007 to December 2008), Claire Hart Classic's by Soul Searcher's original releases
  (2011–2018) and Secret in the Shadows' by its own (2018–2024), researched on BadgeHungry's release posts. Two Classic
  cases have no date yet and are listed last.
- **Each game's own settings** (owner, 2026-11-28): an add-on game opened from the chooser has its own rows on its
  Add-Ons; SHS and CoD have no Add-Ons (CoD's Backdrop is on General, HD Portraits in CoD and its own Story UI on Extras).
  Per-Game Settings and Title Screen Look are retired, Story UI loses Auto, and Title Screen Music moves to Extras. Use
  Translated Mini-Games, Dim Backdrops, 4:3 Scenes, Power-Ups, Round Style, Story UI and Title Screen Music keep a value per
  game. A choice page goes back to the page it was opened from (the pause menu's Back no longer lands on a hidden page).
- **4:3 menus for the 4:3 games** (V120_PLAN.md C2.5; owner, 2026-11-28): Claire Hart Classic, Secret in the Shadows and
  User Test, opened from the game chooser in a phone or iPad turned sideways (or a wide window), show their main menu at 4:3 as
  Claire Hart's own title screens do (the title centred, the buttons two a row below it, in every Story UI skin) and their
  grid five tiles a row; the lists, Options and Help keep their card at its size in the middle. **4:3 Scenes is renamed 4:3
  Layout** and turns the menus with the stories. A title look's `cover` may keep a `focus` point in view, and its spec may lay
  it out for 4:3 (`wide`). A game with a Story UI skin of its own now starts on it, whatever skin was shared before, and any other game
  opened for the first time starts with Story UI Off.
- **The add-on games' lists, Backdrop, Title Screen Music and the chooser's Add Content** (C2 third pass; owner,
  2026-11-28): an add-on game's Episodes On Demand is one flat list and its rows name no category or game tag (Now
  Airing keeps its years; SHS '08's On Demand and grid keep its chapters, quizzes and specials). The Settings pages' game tags are gone.
  **Backdrop** is one choice on General in every game, SHS HD Backdrop's switch and CoD's Backdrop together: Off, SHS
  HD, and in CoD's games each held add-on's, each game keeping its own (Claire Hart Classic, Secret in the Shadows and
  User Test start on theirs). **Title Screen Music** offers Surviving High School and Cause of Death by name (the other
  game's tune read from its library) in place of Default, which in an add-on game had left both base tunes out of
  reach; each game starts on its own. The chooser's Data Management has **Add Content**: episodes, add-ons and ZIP/RAR
  files sorted to SHS's or CoD's library, asking which game for a file it can't place. An add-on manifest's choice
  keys can't take the settings' own values (`off`, `default`, `auto`, `hd`, `shs`, `cod`). An add-on game of one
  episode (User Test) has Play/Resume alone on its main menu: it starts the episode, or with a save asks New Game or
  Continue. Choice Hints and Ask to Skip Mini-Games are kept per game too (the chooser's own Options no longer list
  them).
- **The X360 prototype's objective sound and fail sting are Choice Hints cues** (owner, 2026-11-28): the success sound
  played as an objective is checked off reads as right, the fail sting (Nicole's answers that go badly, a missed speed
  diss) as wrong. The sting is also a scene's record scratch, so one every answer plays alike says nothing (a Monday
  Planner question no longer shows all three answers red).
- **Surviving Hollywood's Choice Hints count Tony and Mike** (owner, 2026-11-28): turning Tony down or ignoring Mike's
  call counts against them, a point each beside the stats, as the epilogue's verdicts on them read those counts. Where
  an answer moves a stat, one that only plays the fail tone is left unmarked ("No, it's The Jeff" beside the point of
  stress "Yeah, it's Tony" costs).
- **Claire Hart's games are declared as add-on manifests** (V120_PLAN.md C1; owner, 2026-11-28): their rows in Cause of
  Death's tables (looks, slices, skins, title look and music, dimming, narration portraits, the sequel's tag and story
  photo...) are now the `chc` and `ch2` manifests in `cod/profile.py` (`ADDON_MANIFESTS`), in the format a made add-on
  carries, and take part in the tables as the rows did. Nothing changes in play (every table checked identical with and
  without either add-on). Two new manifest parts: `frame_backdrop_fills` and `minigames`.
- **Creator: an answer's Hint** (Right, Wrong, Better, Worse): what Choice Hints show for it, compiled to a silent mark
  (service 79, 7990–7993). In the editor, the schema (`hint`) and MCP.
- **Add-on manifests declare Choice Hints:** `feedback_cues`, `stat_hints` and `choice_loops`.

- **The Creator makes add-ons** (CREATOR_ADDON_MAKER_PLAN.md; owner, 2026-11-26). **New add-on…** and **Open add-on…**
  open an add-on folder in its own window: backdrops (with their 4:3 part and ambience loop), portraits and their looks,
  music, sounds, pictures, fonts and files kept as they are, each kind at its own numbers; a Story UI skin (started from
  plain pieces in the maker's colours, then edited, sketched, and tried in the player); hidden-object rounds from layered
  pictures (a scene and its objects dragged into place, counted groups, silhouettes, rounds and their rules); its tag, primary, frame and
  Backdrop choice, Title Screen Music and Look and picker icon. It checks as it changes, packs, and installs into a
  library. **Move to add-on…** moves an episode's embedded pictures and sounds into an add-on, the episode then taking
  them by reference. New MCP tools do the same (`addon_*`, `project_move_to_addon`). The packer is now
  `exp_runtime.addon_pack` (its command line, `tools/addon_pack.py`, is unchanged).

### Fixed

- **Every row of an HD choice menu keeps its divider on phones** (the g54, 2026-11-28): at a tall phone's 2.4 pixels a
  unit, every other row's one-pixel rule sat under the next row's band (each row's top and height were rounded
  apart), so two answers of the same Choice Hints colour ran together. Rows are now rounded by their edges.
- **The 60-second autosave no longer stalls a frame** (the g54, 2026-11-28): after each save the app checked every
  episode's save files again, two file lookups each on the app's thread; while a Choice Hints preview ran, every lookup
  waited for the interpreter lock, and a library of hundreds of episodes froze the screen for 2.5–3 s. An autosave now
  looks again at its own episode alone.
- **Choice Hints no longer freeze a choice or slow its frames** (the g54 round, 2026-11-27): a long preview's copies set
  off CPython's full cycle collection, which walks the whole app holding the interpreter lock (a 3.3 s frozen frame on
  the g54). The hints' worker now holds the collector off while it works. Its copies are freed as each one finishes (the
  g54 round, 2026-11-28): a copy of the app's session took along its own copy of the session's RuntimeProcess, whose
  `current` pointed back at it, so every branch was cyclic garbage that only a full collection could free (+177 sessions
  and +26 MB a preview, slower each round). A copy now shares the process, and the preview's own recursive helpers let go
  of their closures when done. While the player
  touches, scrolls or types (and for a moment after) it waits while each frame is made (Application.render and tick
  mark them), with a 1 ms switch interval, so the screen answers smoothly; the rest of the time it takes its old slices,
  as previews put frames first all the time ran 2.2 times slower on the g54. It may run while a frame is presented
  (pygame.display.flip). A hidden settings.json key, `hint_worker`: "frames", puts frames first all the time, for timing.
- **A timed choice reached by Skip Ahead or Undo waits for the screen** (owner, 2026-11-27): its clock ran down while
  the screen was still fading back in from black. It now starts once the screen is mostly shown.

- **An add-on's photo as its frame backdrop no longer streaks** (g54, 2026-11-27): round a scene with no slice on a tall
  phone, the frame backdrop was lengthened by repeating one of its rows (the way New Rules' and BREW's tiled panels
  grow), and at 3:4 it was squashed. An add-on's backdrop with no repeating pattern now covers the frame, scaled and cut
  at the edges; patterns and Claire Hart's backdrops keep their ways. The Creator's add-on window says so under Frame
  backdrop.

- **An add-on skin's episode lists are readable again** (g54, 2026-11-27): Episodes On Demand, Now Airing and Data
  Management's lists drew a skin's row text, User Test's dark (for its pale tags), on their dark rows. They now take the
  skin's panel text. A skin can also drop the empty tab over a choice with no title (`ui.panel.untitled_tab: false`,
  ADDONS.md); User Test does from its revision 2.

- **A long episode no longer piles up memory** (g54, 2026-11-27, User Test's 21 rounds): the round screen kept every
  scene's art it had shown, and a Story UI skin kept its speech box at every size and fade it grew through. The round
  screen now keeps only its round's scene, and the skin's art is kept within a budget. On the g54, swap stayed at
  20 MB through the episode (it reached 420 MB), and the episode ended at 784 MB in all, from 1,141 MB.

- **Android: a module copied into the test channel's dev-modules now loads**: the folder was looked for before the
  app had named its data folder.

- **Switching Story UI from Secret in the Shadows to Claire Hart Classic mid-line no longer stops playback** (owner,
  2026-11-27): "Playback paused, Parameter 'height' is invalid". The two skins' pictures share numbers, and Classic's box
  was cut from the sequel's kept art; the art kept for one skin (the dialogue's, and the other screens' pieces) is now
  dropped when the skin changes.

- **A look from an add-on that isn't the episode's primary now shows** (found making an add-on in the Creator,
  2026-11-26): a Creator episode taking a character's look (Claire Hart's, or an add-on's own) from an extra add-on, or
  from its only add-on without making it the primary, showed "Image 30000 could not be displayed". The look and its
  expressions are now read through that add-on's look bank.

- **An add-on's rounds can bring their own round screen** (CUSTOM_ADDONS_PLAN.md B4, owner 2026-11-26): with its own HUD
  frames and fonts, an add-on's hidden-object rounds play without Secret in the Shadows' add-on, in its own fonts,
  sounds and colours, with its own Menu, Hint, arrows, close button and close-up frame. A new rule gives one Hint that
  refills over time and no other power-ups (Round Style = Secret in the Shadows brings the sequel's back where its add-on
  is held), and another drops the "Not So Fast" lock. Saves are version 50.

### Changed

- **Claire Hart 4:3 is now 4:3 Scenes** (owner, 2026-11-26), without the CH tag: an add-on's sliced scenes
  (its manifest's `backdrop_slices`) get the same 4:3 frame. Saved choices carry over.

- **Claire Hart's Backdrop: Off / Claire Hart Classic / Secret in the Shadows** (owner, 2026-11-25), each offered with its
  add-on; a saved On is Classic's. In a round zoomed in, the scene can now be dragged out from under the HUD's bars, and
  whatever lies past the scene's edge shows the chosen backdrop (black when it's Off). Long names on Classic's round
  screen fit their column in tall frames.

- **HD art for standard episodes: the art audit's corrections** (owner's review, 2026-11-24/25). Every SHS episode,
  standard and HD, was walked through its branches with the engine, and every SD-HD pair checked by eye with the owner.
  The twin map (`shs/hd_twin_map.py`, version `e84754aafab0`) now holds 2,028 pairs (was 1,795):
  - **Added:** 187 portraits (characters the old short walk never reached, costume looks, art one story shares
    with another story's HD) and 43 backgrounds.
  - **Removed:** a night house paired with a cemetery path, and the rainy windshield whose scenes are about the rain.
    **Moved:** two mountain views to the HD copy with the same grade.
  - **Recreated pictures:** 40 pairs carry an effect (`hd_effects.py`, new): the HD picture is recreated to match a
    standard picture that looks different on purpose, fitted from the player's own copy of it. 34_Andy_Cannelloni_PI's
    and 38_The_Prince_Plot_Part_2's noir scenes stay greyscale in HD, a green-tinted hallway stays green, Magic School's
    cave stays blue, a motion-blurred lab stays blurred, and Ben's mirrored copies (15) face the way they do in SD.
  - **Every player's store follows the map:** a new map version now rebuilds the store from nothing
    (`build_from_map`), so removed and moved pairs leave existing stores too. Its card says so: **Updating HD
    Art**, once after an update (8 minutes on a Moto g54, 74 s on a PC).
  - **Episodes imported later get their HD art at once:** a standard or HD episode imported after the build is
    searched on its own for the twins, effect pictures and SD originals it makes possible, without a rebuild (before,
    they waited for the next map or Rebuild HD Art).
  - Coverage of the owner's 80 standard episodes: mean 92.1% → 93.8%, 29 complete (was 28).
  - New `tools/write_hd_twins.py` writes the store from the reviewed pairs (kept with the art catalogue, outside the
    project). `export_hd_twin_map.py` writes effects and marks the owner's store as built from the new map, and leaves
    the translated games out of coverage. CoD's background effects share the engine's fitting helpers.

- **Claire Hart's rounds: Classic's HUD text** (owner, 2026-11-22: "match Claire Hart's layout exactly"). The scene's
  name, the combo, the score and HINT are Romic regular at Classic's sizes (the bold face drew them short), and the
  count is bold at its size. The name, score, menu icon and the six names sit where Classic's do, measured against
  its play-test photos at 800 x 600. The same at every frame shape. Our changes stay: the menu button opens the pause
  menu and Classic's top-right gear stays out.
- **v1.1.1 merged into the Claire Hart branch** (2026-11-22). Saves are **version 46**, joining the two lines that
  branched from 42: this branch's 43 (story-object pictures) and 44 (hidden-object rounds), and v1.1.1's 45 (Text
  Animation). Every one of them loads, each gaining what its own line left out; v1.1.1 refuses 46 as newer and keeps
  the save.

### Added

- **Secret in the Shadows, Stage 0** (Claire Hart's sequel; `CLAIRE_HART_PLAN.md` S0, owner 2026-11-24): what its
  translated cases (pack 31900, " (CH2)") will need in the player. Its own tag and category ("Claire Hart: Secret in the
  Shadows"); its backdrops dimmed to 102/255 under Dim Backdrops; narration with the narrator's portrait; and its story
  photo (service 225's `STORY_OBJECT_PHOTO` mode). That is one framed photo at a time, above the dialogue box at its right
  (the owner's pick, since the sequel's own spot lands on CoD's text). It slides in from the right with a 0.5 s fade,
  lasts one line, and fades out over 0.3 s as the next starts, as the sequel's does. Saves are version 47 (the photo's
  state); older ones load with none. No sequel episodes exist yet: the translator is Stage 1.

- **Claire Hart: Secret in the Shadows, all 51 cases** (Claire Hart plan S1–S4, 2026-11-24/25; [CLAIRE_HART.md](docs/CLAIRE_HART.md#secret-in-the-shadows)).
  `tools/translate/claire_hart_shadows.py` translates the sequel's cases into 51 Cause of Death entries (pack 31900, CH2)
  with the `ch2` add-on (653 MB, revision 3). The seven cases too long for one script are one episode each, compiled as
  two scene groups cut at a part's title card (`tools/translate/scene_groups.py`, shared by the translators; story
  version 3; ROADMAP 3.35). They were two entries each, "(Part 1)" and "(Part 2)", before v1.2.0 was released.
  - **Each line has its speaker's face** on the game's stage, 84 looks cropped to Classic's head size, and photos framed
    as the game's.
  - **The Case Journal** (pause menu): a page a part, with a notice and the game's cue at each new entry; the
    Creator's `quest` node now compiles for CoD.
  - **Secret in the Shadows UI:** the sequel's own dialogue box and screens. **Claire Hart UI** became Auto / Off /
    Claire Hart Classic / Secret in the Shadows, and the old choices carry over.
  - **Title Screen Look and Music** for the sequel.
  - **`ch2rounds`** (574 MB, optional) plays its 855 rounds for real on its own round screen: close-ups, multi-part
    objects, the Gold Key, the Psychic Sensor, spotlight rounds, the ×6 combo, "Not So Fast!", ten half-star checks and
    "Scene Cleared!", with How To Play behind the top bar's "?".
  - **Round Style** (Each Game's Own / Claire Hart Classic / Secret in the Shadows) plays either game's rounds under the
    other's rules and screen.

  Saves are version 48 (a round may be the sequel's). Checked: all 51 entries against an independent walk; save/load and
  Skip Ahead (and, in the seven long cases, saved and loaded on both sides of the scene switch); every round of both games under both styles at 3:4, 4:3 and 9:20 (`tools/claire_round_audit/`); the
  g54 at 57–60 fps in rounds.

- **SD Portraits** (owner, 2026-11-25; Options › Extras, SHS only). Draws portraits in their standard originals:
  **Off** (the default), **Everywhere** or **Redesigns Only**, which brings back the 54 portraits the HD release
  redesigned (Magic School's red-haired player, Madame Fortuna, Kevin's lime shirt...) and leaves every redraw in HD.
  - Backgrounds stay HD, and each original is drawn at twice its size, so the layout does not move.
  - A standard episode keeps its own portraits.
  - An HD episode takes the original its story's standard release shows, from the player's standard episodes or the
    new **SD Portraits add-on** (`shssd`, built by `tools/build_sd_addon.py`). Built for the v1.1.0 bulk zip, it carries
    the 471 originals and backgrounds that install lacks. A second review (2026-11-25) gave 116 more HD portraits
    their originals (a pair the walk never reached), five more redesigns and five Blue Danoob pairs.
  - Changes at once, mid-episode too; saves are unaffected.
- **SD Background Tints** (owner, 2026-11-25; Options › Extras, SHS, offered with the SD Portraits add-on): HD
  episodes show the scenes their story's standard release showed tinted: Andy Cannelloni PI's noir scenes and green
  hallway (18) and The Prince Plot Part 2's noir (8), at HD sharpness. Only those stories' own scenes, matched by
  resource (`TINTS_OF_EPISODE`): the same HD pictures elsewhere stay in colour. The add-on's revision 2 carries the
  standard backgrounds they're fitted from. Off by default; changes at once.

- **Claire Hart Classic in the Creator** (Claire Hart plan Stage 6, owner 2026-11-24; `claire-hart` branch). A Cause of Death
  project can take `chc` as its primary add-on (Add-ons and settings…, now open to CoD projects, which also reaches CoD's
  **Narration shows the narrator's portrait**). It then has a case's look: the skin with Claire Hart Cases, narrator
  portraits, Dim Backdrops, the green backdrop, the scenes' slices and Claire Hart 4:3, the title look and tune on Auto (the
  CoD profile's `ADDON_FEATURE_PACKS`). CoD episodes now declare their primary, extras' aliases and mini-games (so a
  Creator-made round's pause menu offers Power-Ups and Use Translated Mini-Games). Browse library images and MCP name `chc`'s
  pictures from its spec ("Aaron Mitchels, Angry", "scene Claires Office"), and list its 185 looks ("look Claire"): used from
  the add-on, a look is a character's portrait, its five faces read from `chc` in CoD's order as the cases' are. New `docs/CLAIRE_HART.md`; CREATOR.md gains the
  round node and a worked example, and ADDONS.md the add-on's revision 2 and the 4:3 switch.

- **Claire Hart cases in their own 4:3** (owner, 2026-11-22; `reference/Other Games/docs/CLAIRE_HART_43_PLAN.md`,
  ROADMAP 4.1c; `claire-hart` branch). A new switch, **Claire Hart 4:3** (Per-Game Settings, CH tag, on by default),
  shows a Claire Hart case in a 4:3 frame whenever the window is at least 4:3: a phone or iPad turned to landscape, a
  maximized or full-screen window. Narrower windows show it as before, and the window is never widened to make room.
  It switches at once as the window turns or resizes. In the 4:3 frame each scene shows whole, as Classic framed it,
  rather than its 3:4 slice (`WHOLE_BACKDROPS`, `Desktop.wide_frame`), and the dialogue is drawn 1.35x larger
  (`WIDE_DIALOGUE`, the owner's pick from 1.2 / 1.35 / 1.5), with the gear and bar at their size. With either dialogue
  look. Wider than 4:3, Claire Hart's green shows beside it. A save's picture is still taken at 3:4 (`snapshot` turns the 4:3
  frame off for it), so the episode picker's tiles aren't squeezed.

- **Borderless full screen on a computer: Alt+Enter or F11** (owner, 2026-11-22). The window fills the display it is
  on (not necessarily the main one) at that display's own resolution, without changing it, and the same keys bring it
  back to its size and place (`Application.toggle_fullscreen`, SDL's desktop full screen). The frame fits it as it fits
  any window; the side panels and a picked Aspect Ratio leave a full-screen window as it is. Not on phones. The test
  channel's `key` takes `f11`.

- **Narration with the narrator's portrait** (Claire Hart plan Stage 0, E; `claire-hart` branch): a presentation flag,
  `narration_portrait`, has a narrator line with art speak as a small dialogue box attached to the narrator's portrait (the
  lead's side), in narration's italic text, with no name plate and no relationship icons (owner, 2026-11-19); on for
  Claire Hart Classic's pack 31500 (`TRANSLATED_NARRATION_PORTRAITS`). Stand-in review sheet:
  `reference/screenshots/verify/claire_hart/narration_portrait_stand_in.png`. A Cause of Death project in the Creator turns
  it on with **Narration shows the narrator's portrait** (Add-Ons; the episode declares it, the one member CoD takes); the
  Add-Ons dialog now offers each free setting only for its game (the BREW ones for SHS).
- **Story-object pictures** (Claire Hart plan Stage 0, P; `claire-hart` branch): a new service, 225, shows a picture
  (an episode's own, or a required add-on's) in a framed square along the bottom of the dialogue box from the next line
  on, as Claire Hart Classic shows the items Claire finds. Up to 8 stack in a row, which goes at the next change of
  speaker, at a clear, or on Skip Ahead; the box grows a row to hold them. Cause of Death answers its question (service
  70 selector 206); other players show a message naming the item. The Creator's **Story object picture** node makes
  both ([ENGINE_ABI.md](docs/ENGINE_ABI.md#56b-story-object-pictures-shshd-runtime-service-225)). Saves are version 43.
  Stand-in review sheet: `reference/screenshots/verify/claire_hart/story_objects_stand_in.png`.
- **Dim Backdrops** (Claire Hart plan Stage 0, F; `claire-hart` branch): Claire Hart's translated cases darken their
  backdrops as the game drew them, to 110/255 (pack 31500, `TRANSLATED_BACKDROP_DIM`), at draw time, so the add-on keeps
  full-brightness art. A shared Add-Ons switch with the CH tag, on by default, offered once the library has a case and in
  their pause menu; it changes the picture at once. Stand-in sheet:
  `reference/screenshots/verify/claire_hart/backdrop_dim_stand_in.png`. Title cards, and so the picker's previews of
  them, are left bright, as Claire Hart's store pictures are (owner, 2026-11-20).
- **Claire Hart's pack 31500 registered** (Claire Hart plan Stage 0; `claire-hart` branch): its cases (titles tagged `(CHC)`)
  are filed under Claire Hart with the CH badge; they take chc's green backdrop under their 4:3 scenes and reach chc's
  portraits through look banks (look n's expression e at 30000 + 5n + e, from chc's spec at 26998;
  [ADDONS.md](docs/ADDONS.md#chc-claire-hart-classic)). Probe sheet:
  `reference/screenshots/verify/claire_hart/pack_31500_probe.png`.
- **Title Screen Look for Cause of Death: Claire Hart** (Claire Hart plan Stage 0; owner, 2026-11-19; `claire-hart`
  branch): Add-Ons' Title Screen Look now works in CoD, with Claire Hart Classic's Play Now screen (its forest, and Claire and
  Paul over the gem banner) from `chc` in place of CoD's painting, behind the same buttons; the episode lists follow it, and
  Auto takes it after a Claire Hart case. Stand-in sheet: `reference/screenshots/verify/claire_hart/title_look_stand_in.png`.
  Title Screen Music has Claire Hart's too: the 13 s main jingle, which Classic plays once at its episode select after Play
  Now, played once on CoD's main menu in place of its own tune (`chc` 26990).
- **Claire Hart Dialogue** (Claire Hart plan Stage 0; owner, 2026-11-19; `claire-hart` branch): an Add-Ons choice, Off /
  Claire Hart Cases / All Episodes, that draws CoD's dialogue in Claire Hart's own speech bubbles and Romic Bold, in its dark
  red, with a new portrait ring in the bubble's style attached as CoD's is: the name in the bubble's tab beside the ring, no
  tail, Claire Hart's narrator box for narration (with the ring when the narrator has a portrait), its Play Now button as
  Continue, and its story-object squares. Narration is Romic Bold slanted by the player (Romic has no italic; owner,
  2026-11-19), as CoD's narration is italic. CoD's emphasis takes Claire Hart's gold. A glyph a font lacks now draws nothing
  instead of the face's box (`vector_text.ttf_covered`). Art in `chc` 29100 on (`tools/translate/ch_dialogue_skin.py`).
  Review sheet: `reference/screenshots/verify/claire_hart/dialogue_skin_stand_in.png`. A new speaker's tab now comes in
  with the box's strip, ahead of the name (which had shown over the backdrop until the box finished growing), and the
  ring stays whole over the box instead of being cut square at its corner as the box finished opening (owner,
  2026-11-20; `dialogue_entrance_before_after.png`). The text wraps around the ring's own circle, so no line runs
  under it, and a narrator's ring is 80% as large, telling narration from speech besides its missing tab (owner,
  2026-11-20; `ring_options.png`, `ring_wrap_final.png`): about 5% more pages in the Claire Hart cases.
- **Claire Hart Classic's reader and `chc` revision 1** (Claire Hart plan Stage 1; `claire-hart` branch):
  `tools/translate/claire_hart.py` reads Classic's cases (`report`; `ids` writes the E-number table) and writes the story
  add-on (`addon`, 454 MB): all 835 portraits folded into 185 looks of CoD's five expressions (the spec's look banks), the 787
  scenes' backdrops with each one's 3:4 slice (at Cause of Death's own cut of it, else centred), the 33 tracks as MP3, the
  645 story-object pictures, the Title Screen Look and jingle, and Claire Hart Dialogue, used by a case or not, beside
  chslim revision 1's pictures under their IDs. Review sheets: `reference/screenshots/verify/claire_hart/chc_rev1_*.png`.
- **Claire Hart Classic's hidden-object rounds, played for real** (Claire Hart plan Stage 3; `claire-hart` branch;
  [ENGINE_ABI.md](docs/ENGINE_ABI.md#56c-claire-harts-hidden-object-rounds-shshd-runtime-service-226)): with the optional
  `chcrounds` add-on and Use Translated Mini-Games on, each case's rounds are Classic's own: 12 objects to find in the scene, six
  names at a time, the clue items the next chapter reads among them, the combo, the misclick lock, the free hint and the four
  power-ups, then the Level Summary, in Classic's own art, sounds and effects. The round fills the frame at any shape to 9:21;
  drag, the edge arrows (hover or hold), the arrow keys, Q / E or a controller's L / R pan it, and the wheel or a pinch zooms it.
  A new **Power-Ups** setting (Add-Ons' Per-Game Settings and the pause menu, CH tag): Once Each Round (the default),
  Unlimited or Off. A save mid-round resumes it exactly; Ask to Skip offers Skip or Play. Without the add-on, the round is the
  case's line naming the place searched, as before. `claire_hart.py rounds` builds the add-on (1.1 GB) from the player's own
  Claire Hart files.
- **Claire Hart Classic's cases as Cause of Death episodes** (Claire Hart plan Stage 2; `claire-hart` branch):
  `claire_hart.py build` turns each case into one translated episode (pack 31500, the case's place × 10, requiring
  `chc`): a title card per original episode over the scene its store picture shows, every line with its speaker's look
  and face (a narrator of its own, so Claire's own lines keep her name plate), backdrops, music as Classic restarts it,
  story objects, and each hidden-object round as a line naming the place searched and what's found. Its rules follow a
  check of Classic's decompiled story player. A new episode record, **backdrop slices** (resource 7,
  [SCHEMA.md](docs/SCHEMA.md#backdrop-slices-extension-shshd-runtime)), and the cod profile's `BACKDROP_SLICES` show a
  4:3 scene as its 3:4 slice filling the frame, the episode's own slice first, so moving one needs no new add-on.
  Pilot: Case 1, Case 6, Case 45 and Christmas Special II, matching Classic line for line. From the owner's play of it
  (2026-11-20): the part's player (Claire, or Troy in his cases) is on the left and narrates, with their own portrait
  and no name plate; a round line is in their voice ("I searched my office and found the Belt."); later parts drop the
  repeated introduction, episodes their store sign-off; joined names get their space (Jillian Gish, Will Yu).
- **Mini-games on the test channel** ([RUNTIME.md](docs/RUNTIME.md#test-channel-this-fork)): `state` reports the open
  mini-game (the Creator's playtest report, now shared as `minigame_report.py`; a Claire Hart round lists its names,
  Power-Ups and hint), and `play` presses, picks a cell or arena key, or in a round finds a listed object, misses, uses
  the hint or a Power-Up, picks a name and continues, by real taps through the round's own hit tests; `pinch` zooms a
  round. Checked on a PC with six rounds from three random cases (72 of 72 finds, zoomed finds too).
- **The test channel reaches every screen** ([RUNTIME.md](docs/RUNTIME.md#test-channel-this-fork)): `window` sees and
  presses a story's own windows ("Exit Game?", "Locked"), the app's message card and Update Available, the picker's info
  card and the chooser's questions; `panels`, `tree` (warp, Rewind, Fast Forward) and `wall` (posts, links) for the side
  panels; `picker` for the episode picker and its New Game / Continue popup; Help's pages and text through `rows`; the game
  chooser's Options and tick lists (`game chooser`, `ticks`); `buttons` / `button` for the chooser, Setup, the file browser
  and the menus without HD art; held keys. `state` adds the look picker's portraits, a refused name, the in-story Options
  page and the side panels.

### Changed

- **chslim revision 2, and `chc` begun** (owner, 2026-11-19; `claire-hart` branch): chslim keeps only what CoD shows (17 MB,
  was 21); Claire Hart's own extras (the rest of Troy, Paul and Claire, the speech bubbles, the Romic fonts) move to `chc`,
  Claire Hart Classic's add-on, which starts as chslim revision 1 exactly and supersedes chslim
  (`tools/translate/chslim.py --chc`).

### Fixed

- **A sync cut short left its files in the library**: a receiver closed or killed mid-transfer left everything received
  so far in a hidden `.sync-...` folder (348 MB of Claire Hart's add-on, 2026-11-24), and only Delete Library removed it.
  A new sync now clears such leftovers before it starts (`sync_flow.clear_stale_stages`). The library itself was never
  touched: what arrives is applied only once all of it has.
- **Back Up Progress and Sync Devices failed on a save dated before 1980** ("ZIP does not support timestamps before 1980"):
  the progress zips now store such a file as of 1980 (`strict_timestamps=False`). Found on the g54, whose restored saves
  were dated 1970 (2026-11-24); every sync from it failed before sending anything.
- **A letter notice ran off a tall screen's edge** (reported with an e-ink phone's photo of SHS's "New Move Learned!";
  the owner saw the X360 Day of Diss's "Objective Complete" do it, 2026-11-22): HD's notice is centred over the
  portrait, and over a left-hand one a long notice reaches into the frame's margin, which a 3:4 frame shows and a
  taller one shows less of (none on a phone). It now moves in by as much as it would be cut, kept 4 units from the
  edge, and stays put as its letters come (`desktop_dialogue.notice_shift`); in HD's frame it is where it was. The test
  channel's `run-until` takes `notice`.
- **Help & About's Privacy Policy / EULA / Terms & Conditions is a page of the menu card** (owner, 2026-11-22): it opened
  the game's own window (SHS HD's menu 16, CoD's 15), the one Help page that didn't slide in and out and, in Cause of
  Death's Claire Hart skin, the one left in CoD's look. Its title and items are now a page of the card
  (`HdShell.open_legal_page`), dressed and slid as Help's other pages are; its header is the window's own (a two-line
  title set smaller, the message "By purchasing and/or using this application..." under it: `show_rows`' `text`,
  `window_header`), and in the Claire Hart skin, whose panel keeps the title on its tab, the message sits on the panel
  at the rows' inset. Each row presses the window's own item, so its "Exit Game?" and the link are as before, and back
  returns to Help.
- **Claire Hart Dialogue's name tab was missing on a portrait-less speaker** (owner, g54, 2026-11-22: Volume One's
  "Television", after narration): the tab waits for the box to settle, and a box gliding from the last line's frame
  ended on a rounded copy that never equalled a taller frame's fractional place, so only a tap brought the tab. The
  glide now ends on the box itself (`DialogueAnimation.box_rect`), and the tab takes a box within half a point.
- **The episode lists ran under a phone's status bar** (owner, g54, 2026-11-22; every game, worst in the Claire Hart
  skin, where the camera hole covered the "On" of Episodes On Demand): Now Airing's and Episodes On Demand's card, and
  Data Management's tick lists, now keep clear of the status and navigation bars as the text pages do
  (`HdEpisodeList.card_layout`; the app gives the list the bars' pads, which only the tile grid had). The game chooser's
  tick list also takes the frame's height on a tall screen.
- **A save on Claire Hart's narration couldn't be loaded** (Claire Hart plan check 3, 2026-11-21): a narration line beside
  the narrator's portrait (Stage 0 E) has no relationship state, and the loader refused any line in a speaker's layout
  without one, so Resume and Undo failed on 55 of Case 1's 169 lines. It now takes that narration, checked against its
  narrator.
- The test channel's `rows` on Help & About no longer fails, and `state`'s `notice` is the toast only while it shows.
- **Large add-ons import from a ZIP or RAR** (Claire Hart plan Stage 5, the g54, 2026-11-21): Claire Hart's tester ZIPs
  were refused ("ZIP member exceeds supported size": `chc` is 480 MB, `chcrounds` 1.1 GB, past an episode's 64 MB). An
  add-on past that size (8 GB at most) is now streamed to the library and hashed on the way, never held in memory, from a
  ZIP, a RAR, Bulk Import or a loose file; an episode that large is still refused, saying only an add-on may be.
- **A Claire Hart case closed the app in a frame taller than 3:4** (the g54 at 20:9, 2026-11-21): its frame backdrop's
  strip is at the picture's very top, and lengthening it grew the empty part above by empty rows, so the picture came out
  short (`backdrop_fit.lengthen`). That part now grows from the picture's first row.
- **A Cause of Death word quiz closed the app with Ask to Skip Mini-Games on** (found 2026-11-21; in v1.1.0): while its
  skip prompt's outcomes were worked out, Android's loading band read the scene's pan from a stand-in engine that had none.
  The stand-in now carries it (`Desktop._loading_view`).
- **Entering a Claire Hart round no longer holds the screen** (Claire Hart plan Stage 5, owner, 2026-11-21): on the g54 a
  round's skip prompt held a frame ~200 ms, and 1.8 s the first time. The rounds spec (2.4 MB) is now parsed once per
  library, while the case opens, not twice at its first round (`ContentLibrary.addon_json`); the round's scene and bars
  are read and drawn ahead a few milliseconds a frame while its prompt shows (`ClaireRoundRenderer.preload_steps`); and
  Cause of Death's HD dialogue and choice skins, derived from SHS HD's in pure Python at every start (the 1.8 s: any CoD
  story's first choice paid it), are kept in the library's `derived` folder once made, and made at launch on a thread.
- **Claire Hart rounds on taller phones** (rounds plan R7, the owner's choice, 2026-11-21): the top bar now sits below a
  phone's status bar, the bar's colour run up under it and fading darker toward the screen's edge; in frames taller than
  3:4 the HUD grows toward 20:9 (the bottom bar 1.45x, its menu and wheel sockets with it and its middle stretched; the
  top bar, names and count 1.3x; the Level Summary to 88% of the width), and taps follow. At 3:4 it's Classic's as
  before. The score showed two stars (the bar art's and a second the renderer drew): one now.
- **Claire Hart UI: Claire Hart Dialogue on CoD's other screens** (`CLAIRE_HART_SKIN_PLAN.md`; the owner's choices 2026-11-21:
  Classic's panel with its title tab, dark rows with a gold-edged highlight, Classic's bar as the timer, Romic Bold):
  chc revision 2 adds Classic's UI pieces (29109 on: the panel, its Yes/No popup, the rows, the capsule, the combo bar, the
  close button; `ch_dialogue_skin.py`), the cases still needing revision 1; `desktop_ch_ui.ChUi` draws them for any screen
  (sliced, kept by size); the **message panel** (`CodMessageRenderer.draw_skinned`) and the story's windows ("Exit Game?",
  Connection Error, as Classic's own Yes/No popup: `CodMenuWindows.draw_popup`) are in them, and so are **choices**, the
  rounds' **skip prompt** and the **timed word quiz** (`ChoiceRenderer.draw_skinned`: CoD's rows, scrolling, taps and timer
  place kept; the panel's top brought down to Classic's header, the options in dark bars with the focused or picked one
  lit gold, the combo bar running down in place of the circle timer, the quiz's score on the teal capsule with its "+n"
  teal and "-n" red, the dialogue skin's ring round a portrait, whole, with the tab moved beside it, and an option's detail
  line under it). The **pause menu** with its pages (`CodPauseMenu`: the panel as the card, rows as dark bars lit gold,
  values under their labels, the back and value buttons as the Play Now pill, a gold tick; UIKit's switches and slider
  kept), **text entry** (`InputRenderer._draw_cod_skinned`: the name in the teal capsule, a gold caret; the refused name's
  alert as Classic's popup) and the **portrait picker** (`CodCharacterPickerRenderer`: the panel, the skin's rings, the
  check button as the pill) follow, their places and taps CoD's. The setting is now **Claire Hart UI** (owner, 2026-11-22),
  its All Episodes now **Everywhere**: every episode and the main menu's screens too (`ContentLibrary.menu_skin`): the title
  screen's buttons as Play Now pills in Romic, Options, Help & About and Data Management (its tick lists, the file browser),
  Now Airing and Episodes On Demand's list with its New Game / Continue and info cards, the prompts ("Play with sound?",
  Update Available) and the busy card as Classic's popup (`ChUi.window`); the episode grid and the game chooser keep their
  looks, and Claire Hart Cases leaves the menus CoD's. A library with chc revision 1 keeps CoD's own look. The test channel's `state` reports the scene badge (`badge`).
  After the g54 pass (owner, 2026-11-22): **Choice Hints read on the skin** (CoD's pastel row tints washed out to one
  grey-green on the dark rows; each kind now takes a stronger tint of its own and a bar of its colour down the row's left
  edge, `SKIN_HINT_COLORS`), the **switches' OFF** keeps the control's grey (the skin's text colouring had turned it
  off-white on the white track), and the **episode lists' tags** are Options' gold badge at its size. The **episode
  grid's** back and Restore buttons are the pill and its New Game / Continue, info and alert cards Classic's popup, as
  the list's (`CodSkinnedCards`), while the grid itself (its tiles, its rows' labels) keeps CoD's look (owner, 2026-11-22).

## 1.1.1 (shshd-runtime)

### Added

- **Text Animation** (Options → General; a player's suggestion, owner 2026-11-22): dialogue text Letter by Letter
  (Android's, the default, as before), in the iOS games' own **Line Wipe** (decompiled from SHS HD's
  `SHSTextLayer`: each line wiped in over 0.6 s a text width, the next once its text is out; a tap hurries the rest to
  0.2 s) or **Instant**. With Autoplay Dialogue a page still waits as long as its letters would have taken. Saves are
  version 45 and keep a page's mode; older saves load as Letter by Letter. See docs/MAIN_MENU.md.
- **The test channel reaches every screen** (brought from the Claire Hart branch for v1.1.1's full check;
  [RUNTIME.md](docs/RUNTIME.md#test-channel-this-fork)): `window` sees and presses a story's own windows ("Exit Game?",
  "Locked"), the app's message card and Update Available, the picker's info card and the chooser's questions; `panels`,
  `tree` (warp, Rewind, Fast Forward) and `wall` (posts, links) for the side panels; `picker` for the episode picker and its
  New Game / Continue popup; Help's pages and text through `rows`; the game chooser's Options and tick lists (`game
  chooser`, `ticks`); `buttons` / `button` for the chooser, Setup, the file browser and the menus without HD art; held keys.
  `state` adds the open mini-game (the Creator's playtest report, now shared as `minigame_report.py`), the look picker's
  portraits, a refused name, the in-story Options page and the side panels; `play` presses, picks a cell or an arena key.

### Fixed

- **The main menu's General page ran off a 3:4 frame** (owner, 2026-11-22; ten rows since Text Animation joined
  it): the card ran past the frame's bottom and its back button was cut off. A page of rows too tall for its frame
  now fills a text page's bounds and its rows scroll: a drag (begun on a row too, once it moves 8 points), the wheel,
  Page Up / Down; the arrow keys go row by row and bring the highlighted one into view. On iOS the UISwitches and
  UISliders show on whole rows only. Pages that fit are laid out as before. The test channel's `rows` gives a
  scrolling page's `scroll`, and `key` takes `pageup` / `pagedown`.
- **iOS stopped the app after a first Bulk Import** (found in v1.1.1's full check on the iPad, 2026-11-22): drawing a
  library's grid previews left about 1 GB behind (1153 MB for SHS's 146; 1.36 GB idle after a Bulk Import), so the
  next large job crossed iOS's memory limit and the app closed with no report. The iOS drawing backend's cache of
  pixels made into surfaces (`ImageAPI.frombytes`) was bounded by entries only, and each preview's title card added
  about 11 MB it never asked for again; it is now bounded to 32 MB as well. Rebuilding SHS's 191 previews peaks at
  221 MB. Desktop and Android draw with pygame and were not affected.
- **Delete Library left a folder that Bulk Import took for a library** (found on the iPad, 2026-11-22; every
  platform since v1.1.0): the imports' checks (`content_checks.json`) and the ended saves' cache (`ended_saves.json`)
  stayed, and Bulk Import said "… already has a library. Nothing was imported." Both now go with the library.
- **Options → Sound in the game chooser stopped the app** (reported on iOS 2026-11-22; every platform, since the
  iOS volume sliders): "AppCard.slider() got an unexpected keyword argument 'key'". The chooser's card takes the
  slider's key, and on iOS its UISliders and UISwitches now reach the chooser's Options (they went nowhere there).
- **A saved game from a newer version was set aside as corrupt** (found in v1.1.1's full check, 2026-11-22): Continue
  said "Save file was corrupt… Deleting save file." and moved it out of the way. A save in a format only a newer build
  reads (a later version, or the Claire Hart development branch's 43 / 44) now stays where it is, and the message says
  it was made by a newer version (`NewerSaveError`).
- **Letters typed in one frame were lost in name entry** (found in v1.1.1's full check, 2026-11-22; inherited from
  upstream): the app stops a frame's input when the screen changes, so a queued tap never lands on a new screen, and the
  name being typed counted as a change, so after a frame's first letter the rest and its Enter were dropped ("Sam" came
  out "S"). A keyboard's autocorrect or a suggestion sends several at once. The name no longer counts; a refused
  letter's alert still does (`Desktop._screen_token`).
- **A window raised from the side panels over the screen was hidden and could not be answered** (found in v1.1.1's full
  check, 2026-11-22): with the Decision Tree and Faceplace wall over the screen (where there is no room beside the game:
  a phone, a 3:4 window), the tree's "Locked" notice and a wall link's "Exit Game?" were drawn under the panels, and the
  panels took every tap, so nothing seemed to happen until they were closed. The window now draws over them and takes
  the input first.
- **Backups made in the same second could list in the wrong order** (v1.1.1's Windows CI, 2026-11-22): a backup's
  `created` stamp was to the second, and Windows' file times tie too, so a restore's "(before restore)" backup could
  list below the one it was made from. Stamped to the microsecond now.
- **Test channel:** `set` passes a choice option (Text Animation, Word Grid Controls…) to the open story too, as its
  pause menu does; `state` reports a dialogue page's `reveal` (its Text Animation, complete, letters out); `play` drives
  football (a tap, or a play 0-8), the HD word game (an option) and the word grid (`play cells A B C`), whose reports
  now say what they wait for (they read "time"); a notice's button reads OK, as drawn (the "Locked" notice's read as
  the credits).
- **A Cause of Death word quiz closed the app with Ask to Skip Mini-Games on** (found 2026-11-21; in v1.1.0): while its
  skip prompt's outcomes were worked out, Android's loading band read the scene's pan from a stand-in engine that had none.
  The stand-in now carries it (`Desktop._loading_view`).

## 1.1.0 (shshd-runtime)

### Added

- **Picker icons in the translated games' add-ons** (owner, 2026-11-21): each add-on holds its game's icon (resource 26950's
  spec, the pictures from 26951) for a game chooser that lists the add-on games later (ROADMAP 3.31), so that needs no
  add-on update: New Rules' and '08's EA store thumbnails, '07's Centerscore box, '11's own app icon, Surviving
  Hollywood's Vivendi banner, and a new one for the X360 prototype from its title logo. `tools/translate/addon_icons.py`
  builds them, and patched the shipped add-ons: `shsnr` 6, `shsbrew` 14, `shs11` 4, `shshw` 9, `shsx360` 23 (every
  other record unchanged). The player doesn't read them yet. See docs/ADDONS.md.
- **Mark as Finished** (owner, 2026-11-21): Data Management's Episodes page lists every episode with the finished ones
  (the lists' green play icon) already ticked; Save makes the ticked ones finished and the others not.
- **Test channel: Sync Devices by command** (owner, 2026-11-19): `sync receive`, `sync send [shs|cod|both]
  [nobackup]`, `sync devices`, `sync choose`, `sync answer yes|no`, `sync wait`, `sync status`, `sync ok` and
  `sync stop` run a sync without taps or screenshots ([RUNTIME.md](docs/RUNTIME.md#test-channel-this-fork)).
- **Finished episodes show green** (owner, 2026-11-19): once an episode has been played to its end, its play / pause
  icon in Now Airing and Episodes On Demand is green, in both games. Episodes whose last save ended the story count
  from before; a newer copy keeps the mark; Back Up / Restore Progress and Sync Devices carry the marks (`finished`
  in the library's player.json), and Delete All Saves clears them.
- **Sync Devices on iPhone and iPad** (owner, 2026-11-19: every version alike): a sender also probes each address of its
  network directly, as iOS blocks an app's broadcasts, so an iOS device finds receivers and is found. iOS asks for Local
  Network access with the app's own reason, and the device calls itself "iPad" or "iPhone". Sync protocol 3: every
  device needs this version to sync.
- **User-Created Episodes in Now Airing** (owner, 2026-11-19): the Creator's episodes, which have no airdate, are listed
  last under their own row in both games, as On Demand lists them, instead of under Date Unknown.
- **Zack and the doberman in the X360 leash game** (B1, owner, 2026-11-17/18; X360 add-on revision 21,
  [X360.md](docs/X360.md#the-leash-game-dating-beth)): Dating Beth's leash game now shows Zack wrestling the doberman on
  its collar and lead behind the power bar, as the prototype stages it in the pound: its idle tug, the gain and loss
  animations on each swing of 13 in the level (RunSmashButtonMinigame's own tracking), and the win or loss at the end,
  held for its 4 s or 2.6 s while the bar fades (OK cuts it short). Rendered from the prototype's models at the pound
  background's own camera, with their floor shadow (kept to the pound's floor, off its desk and crate: the animations
  add-on, `shsx360anim` revision 2), in MS4's look or MS3's (MS3 Characters); moved back on the floor in
  front of the doors and sized to the room there, they follow the pound's pan and fill taller frames with it.
  Save version 42; an older add-on plays the game as before, without them.
- **SHS '11 in Italian** (owner, 2026-11-17; [SHS11.md](docs/SHS11.md#italian)): the five '11 stories (version 2) carry
  '11's own Italian inside their files, a new episode languages record (resource 6,
  [SCHEMA.md](docs/SCHEMA.md#episode-languages-extension-shshd-runtime)), shown with **'11 Language** (English /
  Italiano, SHS11 tag) in the HD presentation: lines, choices, names, title cards and titles in the episode list,
  formatted lines, the closing page, Memory's own words and Memory's and Reflex's boxes. The stand-in word games and
  grids, which have no Italian original, are this fork's translation. Message pages (service 33) and formatted lines
  (services 0 and 22) now follow DSi Language too.
- **Creator episodes carry all their languages** (owner, 2026-11-17; [CREATOR.md](docs/CREATOR.md)): an export
  keeps the project's other translations (French, Italian, German, Spanish, English) in the file, resource 6 as SHS
  '11's Italian, and the player's new **Story Language** shows them in the HD presentation. Diagnostics warns about text
  in any language that Latin-1 can't hold.
- **A rebuild that changes only data keeps its saves** (owner, 2026-11-17;
  [SCHEMA.md](docs/SCHEMA.md#episode-version-extension-shshd-runtime)): when a newer version's scripts are byte for byte
  the copy's it replaces, its saved games, undo chain and Decision Tree move to the new copy without asking (the Add
  Episodes notice says so), and its saves load there. The SHS '11 Italian builds (version 2) carry players' games on.
- **SHSHD Runtime Creator downloads** (owner, 2026-11-17; [DISTRIBUTION.md](docs/DISTRIBUTION.md#creator-downloads)): the
  episode creator as its own app for Windows, macOS and Linux, built on version tags beside the player. It finds the
  player's library, previews in the bundled player and runs as an MCP server (`--mcp --workspace FOLDER`). Before it,
  the Creator caught up with this fork: playtest and MCP play or skip every translated minigame and cutscene; Surviving
  Hollywood as a primary add-on, the quest journal, answer details, the word grid's part score and stat-change pages;
  optional art from Hollywood and the DSi; Reflex with your own icons; BREW-style calendars with school days, events and
  date cards; and New Rules' minigames in their arena. Its episodes are listed under **User-Created Episodes**, after
  the official ones, instead of Premium Content (re-import one added before to move it), and the SHS novel's Extended
  adaptation joins the novel's bonus chapter under Special SHS Novel Content. It is built as pack 32000 since 2026-11-18
  (it shared 31500 with the planned Claire Hart translation); import the rebuilt copy and delete the old one.
- **Sequences with a controller** (owner, 2026-11-17): New Rules' number-key game, which a controller couldn't play,
  takes a highlight moved round its six keys with the D-pad or stick and pressed with confirm: New Rules' highlight box
  behind the key, or a yellow outline in the X360 look.
- **Third-party notices** in both desktop apps (`THIRD_PARTY_NOTICES.txt`, generated at build time), and first-launch
  steps for the unsigned builds ([DISTRIBUTION.md](docs/DISTRIBUTION.md#first-launch)).
- **The Android app** ([ANDROID_APP.md](docs/ANDROID_APP.md); begun in @andymenard's fork, merged 2026-11-03): the
  desktop engine and renderer in an SDL2 activity, one APK for Android 7.0 or newer (ARM64 devices and the x86-64
  emulator). It brings touch with flicked lists that glide on, pinch-to-zoom on the story tree (following the fingers
  and keeping their middle still), the side panels turning the phone to landscape, RAR import through the APK's own
  libarchive, supplied fonts by face and style, and the device's vibrator (General → Vibration). Tester builds and
  releases share one release key, so each installs over the last. Tuned on a Moto g54 to hold 50-60 fps in stories,
  menus and minigames (see Fixed for what each frame stopped doing).
- **The iOS app caught up** (2026-11-13; [IOS_APP.md](docs/IOS_APP.md)). This fork's SHS HD and Cause of Death screens,
  the app's own screens and the translated games now run on iPhone and iPad through `exp_runtime.graphics`'s iOS
  backend, with frames composited on the GPU, edge to edge within the safe area's insets, and pinch on the story tree.
  It was tested on an iPad mini 5 (a 50-minute soak through 15 episodes at 54-60 fps). Its CI job runs on every build,
  on an Intel Mac when Apple Silicon runners are short.
- **Aspect Ratio** (Options → General; owner, 2026-11-11; `frame_shape.py`): **Fit Screen** (the window's shape, from
  3:4 to about 9:21), 3:4, 2:3 or 9:16. Phones open in Fit Screen and computers in 3:4; on a computer, picking a shape
  resizes the window. In a taller frame:
  - The story fills it without squeezing dialogue. Backgrounds keep their scale and show more of the scene (at 2:3 a
    location's whole picture, so nothing pans), and from 9:16 the frame is the story's 320-unit column wide, as SD SHS
    and Cause of Death fill an iPhone.
  - Title and chapter cards cover the whole frame; choices, narration, notices and name entry are placed for it.
  - Every minigame is laid out for it: HD football and the word game, New Rules' arena in both skins (spread through
    the frame: timer and score high, the table and ring in the middle, the gear on the frame's corner), '11's Memory and
    Reflex, the X360 games (Diss Practice scales its scene with Josh) and the BREW catch game.
  - So are the menus: SHS HD's (main menu, picker, lists, windows), Cause of Death's and the app's own screens, clear
    of a phone's status and navigation bars.
  - Storyboards gain spec version 2 (a travelling anchor, black above and below), and Day of Diss's opening has a
    version for taller frames (X360 add-on revision 16).
- **Side panels on any screen shape** (2026-11-12): where the frame is too narrow for them beside the story, the
  Faceplace wall and story tree open over it, half the screen each, with a whoosh, while the music waits. Turning a
  phone or tablet to landscape shows them beside the story. A linked Faceplace post closes the panels before asking.
- **Controller support** (thanks @zazatree; [RUNTIME.md](docs/RUNTIME.md)): XInput, DirectInput, PlayStation, Switch
  Pro and Stadia controllers, with buttons by position. Football's nine plays map to the face buttons, triggers,
  bumpers and R3, and the word grid has a Hold mode (the default: hold confirm and drag a finger cell by cell) and a
  Tap mode. Options gains a Controller page (Confirm Button for a Nintendo layout, Word Grid Controls), and General's
  Vibration rumbles a connected controller.
- **The app's own screens in HD** (2026-10-30; [MAIN_MENU.md](docs/MAIN_MENU.md)): the game chooser, Bulk Import and
  each game's Setup are drawn in SHS HD's style, with the message, update and busy cards over them, and a file browser
  for every pick (Choose Game, Open Library, Bulk Import, Add Episodes, the folders).
- **Options shared by both games** (2026-10-29), kept in the app's `settings.json` and offered from the game chooser
  too:
  - **Start In** (General): Last Played (the default), Choose a Game, Surviving High School or Cause of Death.
  - **Skip Sound Prompt** (Sound): launches go on without "Play with sound?".
  - **Unlock Warping** (Extras, SHS's main menu): clears the story tree's lock, as finishing Football Season does,
    with the game's own "Options Unlocked" notice.
- **Data Management** (main menu and the game chooser; 2026-10-29/30):
  - **Library:** Library Info, Storage, Verify Library, Rebuild Previews, Rebuild HD Art, Open Another Library and
    Delete Library (asked twice; it deletes the library's own parts only).
  - **Episodes:** Add, Delete and Export Episodes, and Reset Decision Tree, each on a list of ticked episodes.
  - **Progress:** Back Up Progress and Restore Progress (a bundle of saves, trees, names and the warp lock, keyed by
    each episode's content hash, so it restores into any library of that game; a restore backs up first), Reset
    Names and Delete All Saves.
  - On a computer, the Backups and Exports folders can be chosen; from the game chooser, both games at once.
- **Sync Devices** (2026-10-30): sends saved games and trees, names, options and episodes with their add-ons to
  another device on the same network, after both screens show the same four-digit code. The receiver merges by
  episode, can back itself up first, and is offered the sender's whole library of a game it lacks. Options that
  belong to one device (vibration, controller settings) stay put.
- **SHS '11, translated** (2026-11-04; [SHS11.md](docs/SHS11.md)): its five stories (pack 31600, tagged SHS11, needing
  the `shs11` add-on) with its two minigames ported, **Memory** and **Reflex**, its Word Grid skin and Smartphone
  Music. An Extras switch plays Memory in place of letter grids, and the Creator can use both games.
- **Skip Ahead** (Options → Extras → Allow Skip Ahead, off by default; 2026-11-05): a pause-menu item under Resume,
  and the N key, that goes straight to the next thing that needs the player: a choice, name entry, the look picker, a
  quiz, a mini-game, the arena, or the next title card. The script still runs on the way, so flags, the tree and the
  wall keep up. An all-games version of SHS '11's hidden code 4687.
- **Title Screen Look** (SHS's HD main menu, Options → Add-Ons; owner, 2026-11-16;
  [ADDONS.md](docs/ADDONS.md#settings)): Default, Auto (the game last played) or a translated game's own title art
  ('07, '08, New Rules, X360, '11 or Surviving Hollywood) from its add-on. The gold buttons stay; the wood, photo,
  ribbon and title give way to the game's, and the episode picker's backdrop follows.
- **The Diss Battle** (Monday Planner; owner, 2026-11-16; [X360.md](docs/X360.md)): the battle against Spike the
  prototype never built, as New Rules' Rhyme on Diss Practice's turntable (service 222, a Creator node). Catch the
  rhyming word as it reaches the needle; streaks double and triple the points over 40 s, and the story gets New
  Rules' grade. Without Use Translated Mini-Games it is a speed diss. Saves keep a battle in progress (save version
  40), and Spike's taunts (X360 add-on revision 19) are on trial.
- **The BREW games, SHS '07 and '08, translated** (`tools/translate/translate.py brew`; [BREW.md](docs/BREW.md)). 126
  stories under their own badges: the '08 Campaign (pack 31000), the Classic stories and M.A.S.H. packs as '07 (31100),
  and Fall '06 Football Season (31200), with the `shsbrew` add-on (revision 11) holding their art and music. Each
  matches the Tardy-Slip reference player on its tested answer paths.
  - **Calendar:** the Classic stories run on a calendar driver (days, date cards, time badges with BREW's icons at
    the smartphone's size), and Fall '06 on a season driver with week cards and events run inside others.
  - **The catch game** plays for real behind Use Translated Mini-Games (service 221), or as a word game; its skip prompt
    knows where each story parts.
  - **Look and text:** BREW's frame, pink behind a pink box; grey boxes for things and animals; name plates; '07's
    art and a '08 Backgrounds switch; the Java '08 Look switch for '08; `a(n)` and plurals; BREW's menus.
  - **Runtime:** service 223 runs a script and comes back (save version 39); pickers of four, six and ten photos.
  - **Title cards** show SHS pictures picked for the location and sky each story opens on (HD in SHS HD).
- **DSi Backgrounds** (owner, 2026-11-15; `tools/translate/dsi.py`): the optional `shsdsi` add-on, built from the player's
  own SHS DSiWare image, holds the DSiWare game's redrawn backgrounds (60 locations, each two 192 × 256 screens). With it
  imported and the switch on (DSi tag, off by default), an SHS episode whose every background the DSi drew shows the left
  screen while the speaker is on the left and the right one while they're on the right, crossfading between them;
  narration keeps the screen. Every episode takes whatever the DSi showed, its stand-in times of day included (at first
  only its eight stories did; since 2026-11-18 all do: 87 copies in the test library, from 28); an episode's own plain
  black screen needs no DSi picture. **DSi Pixels** enlarges
  them Sharp (the default) or Smooth. With the switch on, the episode list's list view tags those episodes "DSi".
- **DSi Language** (owner, 2026-11-15): the `shsdsi` add-on (revision 2, built with `--library`) also carries the DSiWare
  game's French, Italian, German and Spanish translations of the eight stories it ported (Football Star and Classics 1, 2,
  5, 7, 8, 10 and 12), read from its five compiled copies of each scene and matched to the smartphone's lines. In the HD
  presentation a story shows the language picked from its next line: dialogue, narration, choices ("Make your choice!"),
  name plates (German's own names), title cards, quizzes and the DSi's own word grid lists, and its title in the episode
  list. Lines the DSi cut stay English; saves load in any language. The HD faces now draw accented letters.
- **Hollywood Art** for the BREW *Surviving Hollywood Preview* (owner, 2026-11-13): with the optional `shshw` add-on
  (`tools/translate/shw.py`, built from the Surviving Hollywood demo's jar), the Preview shows that game's own painted
  portraits and backgrounds, its dialogue panel as the frame, its music by scene, its catch game's look (the star, its
  board and score) and its moon on the time badge, the dream on its red carpet and the club on its club floor. A switch
  with the '07 tag, on by default. The Preview is rebuilt at version 4; episodes can name an optional add-on's pictures
  and music (`optional_art`), and the BREW catch game wears an add-on's skin where the episode maps its board to one.
- **Surviving Hollywood: The Bright Lights** (owner, 2026-11-14; `tools/translate/shw_full.py`): the full 1.0.2 demo's
  month-long Chapter 1 as episode 1 of pack 31700 (the lite moves to episode 2). The demo's 21 scripts run with the month
  around them in KiWi: a **Where to?** choice of the places open now (`District: Place`, then Quest Journal and Stats), time
  badges on arrival, a date card each morning, **Stat changes** pages, the quest journal's pages. Its minigames are SHS's:
  the action menus and word association as the timed word game, the catch games as BREW's catch in the demo's skin, the
  rehearsals' spelling as a one-word word grid, where a missed word scores the letters traced in their places (service
  224, save version 41; owner, 2026-11-17), as the demo scores the letters typed right, so Glamlet's soliloquy can give its
  middle reaction. The demo's lowercase text gets its capitals back by rule and word list
  (reference/Other Games/docs/SURVIVING_HOLLYWOOD_CASING.md). Replayed against Tardy-Slip's engine on 16 random months, it
  says the same lines, runs the same scripts and holds the same numbers to the end.
- **Quest Journal in the pause menu** for *The Bright Lights* (owner, 2026-11-14): the demo's journal (14 quests, about 25
  reminders a month, key 1 on the phone) lists its quests in the pause menu, each opening its lines, kept current mid-scene,
  with a Stats page first (Money, Looks, Body, Stress); Where to? shows each place's opening hours under its name in
  smaller letters (a built choice option's detail line), and travel badges the time and place alone, by day with the demo's
  sun (`shshw` revision 5);
  the reminder now says to pause. Its speakers' boxes take the lite's colours (they had none: a blue plate, yellow text),
  the portrait-less walk-ons and system voices too.
- **Silhouettes for *The Bright Lights*' faceless people** (owner, 2026-11-15): the 21 speakers the demo gives no
  portrait (Mom, Dad, the cop, the kid, Myra, the telemarketer...) now wear one of the low-end 1.0.4 demo's eight
  silhouettes in their portrait ring, matched by the owner (`shshw` revision 6, built with that demo's jar too); the
  voices with no one behind them (Phone, Advice Column, Reel Times, Instructions) keep the named box.
- ***The Bright Lights* version 2, final** (owner's g54 notes and second casing read, 2026-11-17;
  [HOLLYWOOD.md](docs/HOLLYWOOD.md)): badges show for their one screen and never over a title or date card; the journal's
  badge is the demo's phone; silhouettes face the middle (`shshw` revision 8 adds them turned and the phone); the player's
  `You` pages are her own lines with her portrait; the street kid who says `You're bootyful!` is a girl. Lines the casing
  rules can't get right are written out whole (`tools/translate/shw_casing_fixes.json`, after two full reads in context),
  with a joining word after `...` kept lowercase.
- **Surviving Hollywood: The Bright Lights (Lite)** (owner, 2026-11-14; `tools/translate/shw_lite.py`): the 1.0.4 demo's
  Chapter 1 as an episode under its own SHW badge and Surviving Hollywood group, in the demo's painted art, frame, sounds
  and catch game (the peanut-butter dodge, behind Use Translated Mini-Games, else a word game; its instructions open it as
  a page, as BREW's do), with place badges, a title card and its own names table. The fight with Chelsea is a timed word
  game (keep calm: `Be cool`, `Be good`). It needs only `shshw` (revision 4), never the BREW add-on, and matches the
  untranslated script line for line on all 112 of its answer paths. Title Screen Music offers its main-menu tune.
- **Title cards for the translated stories that opened without one:** New Rules' Dancing Queen (the smartphone
  Homecoming Queen's card under its own name) and King of Diss, and X360's Dating Beth and Monday Planner.
- **Undo** (Options -> Extras -> Allow Undo, off by default): a save at every stop Skip Ahead makes; the pause menu's
  Undo loads the last, and again the one before. A mini-game under way restarts from its own save.
- **Episode versions** (resource 5): a newer import replaces the library's older copies of the same episode, asking
  first about one with a game in progress. The translators write version 1; the Creator has a Version box.
- **Test channel** (`SHSHD_TEST_CHANNEL`, 127.0.0.1 only; debuggable Android builds): drive the app by its state.
  For the phone passes (2026-11-18, [RUNTIME.md](docs/RUNTIME.md#test-channel-this-fork)) it gained `resize W H`,
  `menu`, `main`, `episodes`, `addons`, `delete` and `delete-addon` (Data Management's own Delete), `memory` and
  `timing off groups`, and `open` from inside a story now waits for the one it asked for.
- **Options' choice pages:** Episode Titles, Start In, Confirm Button and Word Grid Controls open a page of their
  values, and show the current one under their names.
- **Title Screen Music** (main menu, Options -> Add-Ons): Default, Auto (the game last played), or the title tune of
  '07 / '08, New Rules, X360 or '11 from its add-on, played once. The other add-on switches move to a Per-Game Settings
  page on the main menu. The X360 add-on (revision 15) gains its main menu tune.
- **HD choices** stop above the bottom bar and scroll the rest, with touch dragging, momentum, and arrows that show
  more options above or below.

- **Creator: a primary add-on and extras** (owner, 2026-11-09). A project picks the add-on its episode is built on (BREW
  '08 or '07, '11, New Rules, X360) and takes that game's frame, relationship icons, answer music and switches; other
  add-ons are extras for their pictures, sounds and mini-games, aliased so a shared number never reaches the wrong one.
  Settings that need no add-on (`a(n)`/plurals, date-first cards, three-word word games, pickers of up to ten photos)
  are project options. Every Creator episode keeps the Creator's own names table. New node: the BREW catch game.
  MCP: `project_set_primary_addon`, `project_update(options=)`. Runtime: presentation record members `creator`,
  `addons`, `aliases`, `word_forms`, `date_first`, `three_word_games`, `big_pickers`, `minigames`.

- **Addons: shared resource packs for episodes.** An addon is an `.exp` file holding resources several episodes use,
  such as a translated game's backgrounds and music; each episode declares the addons it reads (resource 4,
  SCHEMA.md "Addon extension") instead of carrying its own copies.
  - **Import:** importing an addon files it apart from the episodes, so no picker lists it. A newer revision replaces
    an older one.
  - **Lookup:** an episode reads its own art first, then its addons'.
  - **Missing addon:** an episode without its addon says which one it needs, rather than starting with missing art.
  - **`tools/translate`:** `newrules addon` writes the New Rules addon (every background in every time of day, the
    music, the frame backdrop), and `--addon` builds the translations against it. The 50 New Rules episodes shrink
    from 299 MB to 91 MB in all, the 44 MB addon included; their scripts and every picture and track are unchanged.
  - **Data Management:** an Add-Ons page per library has Details, Export and Delete. Delete warns how many episodes
    need the addon, and saves stay. Add Episodes, Library Info, Storage and Verify know about addons, and Export
    Episodes offers the addons the exported episodes need.
  - **Sync Devices:** addons travel with the episodes (the row is now "Episodes & Add-Ons"): every addon the receiver
    lacks or holds older.
  - **Creator:** a project can use an addon's pictures, sounds and cutscenes by reference, or copy pictures and sounds
    in, and a timeline editor writes storyboards (MCP: `asset_list(addon=)`, `asset_use_addon`,
    `asset_save_cutscene`). Native export is blocked with an explanation for a project using a fork-only mechanic; one
    taking only addon pictures and sounds is offered to pack them into the `.exp`. Making an addon in the Creator is
    not offered yet.
  - **Options > Add-Ons** holds the switches that only concern translated games and addons, each shown when it
    applies: Use Translated Mini-Games, MS3 Characters, Hi-Res Portraits, HD Portraits in CoD, Backdrop, and Use X360
    Arena Skin.
  - The docs are `docs/ADDONS.md`, `docs/NEW_RULES.md` and `docs/X360.md`.
- **New Rules' minigame arena.** All 50 New Rules translations now play their minigames on New Rules' own arena: the
  player runs its library code beside the story (the VM now allows a script beside a linked segment), and draws the
  panel from the `shsnr` addon's skin, the X1i build's own art, fonts and layouts (`nr_arena.py`, `desktop_nr_arena.py`).
  Keys, a controller, clicks and taps play it, and a game can be saved mid-way.
  - The rules stay in the library's bytecode. The panel only keeps state and draws.
  - Each game asks to be skipped first, with its results probed in advance, and sounds are added where New Rules plays
    none.
  - `tools/translate --arena` wires a translation's games to it. Each is guarded by service 70 selector 200, so another
    player takes the word game instead.
  - `tools/translate/nr_arena_test.py` writes *Minigame Arena Test*: all 5 library games and 5 download rounds.
  - New Rules' library word games have real goals, capped at 19, after a scan of their timed goals.
- **The X360 arena skin.** With the `shsx360` addon, Use X360 Arena Skin (off by default) redraws New Rules' arena as the
  Xbox 360 prototype's turntable: its deck, digits and turning record, its title screen as the backdrop, and the
  arm's swing on presses. Same geometry, rules and saves, so New Rules' stories need no rebuild.
- **The Xbox 360 stories' real minigames.** Dating Beth's slot machine and leash game, Puzzle Test's jewel puzzle and Diss
  Practice run from the prototypes' own rules (services 214-217, guarded by service 70 selector 201), behind Use
  Translated Mini-Games. Other players take the word games. The Xbox 360 stories now need the `shsx360` addon.
  - **Monday Planner** is a new translation: Diss Practice three times, on the real turntable with Josh dancing behind
    the deck, and a speed diss.
  - **MS3 Characters** (off by default) swaps in the April prototype's looks and dancer.
  - Level music and ambience are mixed into one track per combination, with `zip.wav` at each dialogue's close.
- **Storyboard cutscenes** (service 218, guarded by service 70 selector 202; `cutscene.py`, `desktop_cutscene.py`): stills
  with a 3:4 window panned across them, overlays and sounds on a timeline, its clock following the music. Day of Diss
  opens with one, holding on Josh's title card, which also serves as the picker's preview. SHS only for now.
- **`chslim`, an optional Cause of Death pack:** Claire Hart's sharper portraits, found by a hash of the picture's bytes,
  and its backdrop, behind HD Portraits in CoD and Backdrop. Sophie is left out on purpose, as her red hair matters to
  the plot. A full Claire Hart pack could replace it later (`supersedes`).
- **Cause of Death shows 64 of its backgrounds in HD** when you also have SHS HD. Many CoD locations are SHS HD
  backgrounds at half size. On its first preparation, a CoD library copies them from your own SHS library's HD
  episodes and the linked SHS HD bundle, in about 17 seconds. Where CoD changed a picture, the HD copy gets the
  same change: brighter or darker levels, a blur, a sunlit glow, a haze or less colour. The pairs were checked one by
  one; the app ships only their fingerprints (`cod/hd_twin_map.py`), never a picture. The store rebuilds when a new
  map ships, or when pictures were missing and your SHS library has gained HD episodes since. Both CoD 1.3.4's and
  1.4.7's bundle backgrounds are recognised. With HD art off, CoD shows its own pictures.
- **Creator episodes can use the translated games' presentation.** Two-speaker lines, coloured named lines,
  emoticons over the speaker and intros that run into a loop are no longer tied to the New Rules and X360
  translations' pack IDs. An episode declares them in a small record of its own (resource 3, `presentation.py`,
  SCHEMA.md "Presentation extension"), which the runtime reads when the shs profile has no table for its pack
  (`content.presentation_feature`). Packs 31300 and 31400 keep their tables. Native SHS and other apps ignore the
  record and show the line as SHS does.
  - In the creator (SHS projects): a dialogue line's **Second speaker** and **Their expression**, a named line's
    **Bubble color** (blue, pink or gray), a line's **Emoticon** with the project's own **Emoticon images…**, and a
    Music node's **Then loop** track. They are in the inspector, the node schema and the MCP tools
    (`project_update` takes `emoticons`). Projects move to format version 3; older ones upgrade on opening.
  - A line sets SHS global numbers 31310–31312 / 31410 while it is up. A score or property-flag node may not use
    one of those owner-0 keys in an episode whose lines use the matching option.
- **`tools/translate x360`: the cancelled Xbox 360 prototype's two new stories as creator projects.** It reads the
  May 2009 prototype's `data.pak` and walks its Lua scripts (`lua_subset.py`). *Day of Diss* is the King of Diss
  prequel: a hub to talk to Kim, Hector, Ryan or Nicole, then Hector's diss battle intro. The *Puzzle Test* is two
  short scenes. Lines, choices with their enable conditions, story variables, objectives (as "Objective Complete"
  notices with the X360's success sound, shown on the talk's last line) and the hub's gating carry over, with a
  scene transition into Hector's diss battle intro and a closing tally of the objectives completed; the 3D staging doesn't. Names the X360 colours are drawn in SHS's emphasis
  colour, and its spaced ellipses (". . .") are joined. The cast wears its New Rules looks, as the King of Diss translation does.
  Each story is written as an editable `.expproj` and an `.exp` (pack 31400), and `x360_check.py` plays one down many
  random answer paths. *Dating Beth*, the prototype's retelling of BREW's "Dogged Pursuit", is translated too
  (`--story dating-beth`): its slot-machine and leash minigames become word games with BREW's own words for them.
  `--portraits` and `--backgrounds` put the prototype's own characters (rendered from its models) and locations
  (captured in Xenia) in place of the New Rules art, with a background per talk in Day of Diss. The shs profile gives pack 31400 the New Rules translations' hi-res portrait set and frame
  backdrop.
- **Emoticons over a translated speaker's portrait** (the X360 prototype's line effects). Hearts, lightning bolts, a
  sweat drop, an anger mark, an exclamation mark or a question mark appear at the portrait ring's corner on the box's
  side, once the portrait is in. Each has its own animation, then a quiet loop for the rest of the line
  (`emoticon_effects`, `Session.portrait_effect`, shs profile `TRANSLATED_PORTRAIT_EFFECTS`).
  - `tools/translate x360` now carries the X360's emoticon cells and effect sounds, and sets the effect around each
    line the scripts decorate; the three effects the X360 left empty are shown too.
  - Sung lines get SHS's `{` music notes.
  - The X360 translations hide SHS's relationship badges.
- **Episodes translated from other SHS games get their own tag and category.** An episode titled
  "... (SHSNR)" (a New Rules translation) imports without the tag in its title, files itself under New Rules, and
  shows an "NR" tag in both episode pickers: New Rules' blue in the list view, blue text on the usual dark plate in
  the grid. It is never hidden as a copy of its smartphone version. The list view's "SD" tag is now gray. Dancing
  Queen, New Rules' other built-in story, is listed right after King of Diss (shs profile `LEGACY_GAMES` order). Now
  Airing lists them under their own "Legacy Game Episodes" row after Season Bundles, without airdates (they share
  their smartphone versions' titles, which had given two of them those versions' dates).
- **Music that runs from an intro into a loop.** A translated pack can name a track as an intro that continues into
  a loop (shs profile `TRANSLATED_MUSIC_LOOPS`): the intro plays once and the loop repeats after it without a gap,
  and the pause menu resumes in whichever is playing. The X360 prototype's Day of Diss uses it for its own
  "dont_trust_me" theme (`translate.py x360 --music-file`), levelled so the cutscene's loud opening matches the
  rest. Episode music may be a WAV as well as an MP3, in the creator too.
- **Translated New Rules episodes, owner's review of 2026-10-25** (`tools/translate`): title cards show SHS's own
  location pictures (with their HD copies) instead of New Rules' stretched strips, chosen card by card; a character
  telling a story off stage (King of Diss's Ryan and Nicole) is a named line in their own colour instead of over
  someone else's portrait; lines from a TV or a doorbell take the colour New Rules gives their bubble (gray), and a
  crowd of mixed voices keeps the yellow box, as New Rules' banner is; a
  two-speaker line puts the first-named speaker on the left; no transition falls just before a game or the face
  picker; beat boxing and the dance steps describe themselves instead of repeating the story's first line; "Ill"
  leaves the speed disses. King of Diss takes seven capitals from the Xbox 360 prototype's copy of the story (its
  epithets, "Team Battle", "The Beatdown of '06", "Yo' Mama", "Alaskan", and a lowercase "winter").
- **King of Diss Lite borrows the full story's expressions and crowd colour** (`tools/translate`). Lite's lines carry
  no expressions and list its crowd as the offscreen group (gray). Its lines that the full King of Diss also has
  (375 of 488 with a portrait, matched in story order, Hector taking Kim's lines as Lite has no Kim) now show the full
  story's expression, and its crowd lines the full story's colour (yellow), the TV's staying gray.
- **The skip prompt offers each outcome a word quiz has.** A quiz whose story goes more than two ways by score (Football
  Star's movie date: 0-3, 4-5, 6 or more; Local Ghosts, Spud the Stud, Battle of the Schools: Guy, Best Party Ever)
  offers each range, best first, and finishes the quiz with that score. The ranges are found when the prompt opens,
  by playing the quiz's next few scenes on throwaway copies for each score. A quiz whose score changes nothing offers
  Skip; the rest keep Win and Lose. In the HD player, the "NR" tag also marks the Hi-Res Portraits switch.
- **A short buffer against double clicks.** A tap or click in a dialogue line's (or page's) first quarter second is
  ignored, so the second click of a double click no longer finishes or skips the next line.
- **Named lines without a portrait can take a colour in translated episodes.** The translator can mark such a line
  blue, pink or gray (shs profile `TRANSLATED_NARRATION_THEMES`), as New Rules shows an off-stage character in their
  own colour and a TV or radio in gray; unmarked lines keep the yellow box.
- **Skip Upsell Intros** (both games, Options > General on the main menu, and the older menu's Cheats page;
  [#8](https://github.com/1timewire1/shshd-runtime/issues/8)). Thirty-three episodes open with store plugs before
  their story: "Want to catch up? Grab the Season 1 Set...", the Story Vote Ticket and genre votes, the Season 2
  update, the Novel Prelude pack, Holiday Short Stories, the Cause of Death plug. With the switch on, a new game
  passes those lines and starts at the episode's title card or its own recap. The lines were chosen one by one from
  every episode's opening (Game of Cones' and the novel's openings are story, and April Fools' joke messages stay).
  The runtime keeps them as hashes of their text; an opening that does not match is left alone. In Cause of Death
  (owner, 2026-11-17) it passes the bundle, Facebook and Claire Hart plugs that open 38 episodes, and keeps the
  Halloween special's Ghost Harvest lines, which lead into its choice. Plugs that come after a chapter menu or a
  story line (A New Start Season 2, Set 9, the Novel, CoD's volume sets) wait for line-level skipping.
- **Each episode has its own Decision Tree.** Football Star keeps the library's original tree files; any other episode
  that builds a tree keeps its own (`dtview/` and `dtsaves/<episode>/`), is not warp-locked, and its warps restore its
  own saved state rather than Football Star's tracked variables.
- The older menu's Cheats page (libraries without SHS HD) is respaced: its four switches and their notes now fit
  inside the box instead of running under the Back button.
- **`tools/translate/`: a research tool that translates other SHS games' episodes into `.exp` files** (not part of any
  wheel or app). It reads your own copy of a game and writes the translation to a folder you choose. It starts with
  *Surviving High School: New Rules* downloads: their bytecode is rewritten to call SHS's services, the paper-doll
  characters become portrait banks, the MIDI music is rendered to MP3 through a General MIDI soundfont, and the
  all-lowercase text gets capitals back. Each minigame round is played as SHS's word game, as the smartphone
  versions play it, from the arena-free version of the round that every New Rules download carries. It also
  translates *King of Diss*, the story built into New Rules, in two versions: the full story with its compact dialogue
  streams written out, its speed disses played as the Lite builds play theirs (timed rhyme choices, from the
  minigame library's own rhyme pairs), its rhythm and beat-boxing games as word games and its face picker as SHS's
  portrait picker; and the Lite Java builds' condensed retelling, whose text table becomes data, with its own
  speed-diss choices. *Dancing Queen*, New Rules' other built-in story, translates too (`dancing-queen`). Its
  minigames play as King of Diss's do, with DJ Fever and its dance steps as word games, so every New Rules
  translation plays its games the same way. Its scripts move to where SHS starts an episode, and so do the scripts
  its jumps name. The whole New Rules set (50 stories) now translates and plays to its end. A line New Rules
  shows under another name ("Girl", "Boy", "Announcer") now keeps that name over the character's portrait and
  bubble, where it used to show no portrait. Objects, sounds, unseen voices and crowds ("Radio", "Boom box",
  "Crowd") stay named lines without a portrait.
- **Two-speaker lines in translated New Rules episodes** ("Both", "Andy and Laura", "Dexter and Spud"). They show
  the gray dialogue box with a portrait on each side at 80% size, the player's on the left when they are one of the
  pair, and the name centered between them, shrunk if needed to fit two lines at most. Two speakers of one
  colour give the box and title that colour; otherwise each name in the title takes its speaker's colour. Lines
  with three or more speakers stay named lines without portraits. The translator records the second speaker in two
  global numbers around the line, and the player reads them for that pack only (shs profile `TRANSLATED_DUETS`), so
  an app without this shows the first speaker alone.
- **Translated New Rules cues sound as the game wrote them.** Music cues 0 and 2–8 now render the right MIDI: New
  Rules' own pack keeps its tracks in cue order, not the Java builds' track order the translator assumed. The six
  short cues the smartphone versions play as sound effects (the right/wrong jingles and four stings) now play as
  sound effects too, over the music and at the sound volume, still with New Rules' own sounds. The answer hints
  read the jingles either way. The translator now renders the MIDI through Java's built-in synthesizer, as the J2ME
  emulator plays the Java builds, with its reverb and chorus (`--synth java`, the default); the SF2 mixer stays as
  `--synth sf2`. The timed word game plays New Rules' own right/wrong jingles in these episodes instead of SHS's
  (shs profile `TRANSLATED_WORD_GAME_SOUNDS`; an episode without them keeps SHS's).
- **Each translated game keeps its own names.** A name typed in a translated New Rules story (`$Emily`, `$Date`...)
  goes in that game's own table (player.json `name_sets`, shs profile `TRANSLATED_NAME_SETS`), not the one the
  smartphone stories share, where Homecoming Queen writes the same keys.
  `tools/test_creator_native.py --exp FILE` runs any `.exp` in the original interpreters; the iOS builds' integer
  division helper is now stood in for.
- **Song lines show SHS HD's music notes** (SHS with the HD bundle). HD's dialogue fonts draw `{` as a music note in
  the speaker's color (blue, rose or gray; `SHSEngine::initPermanents`), so "{ Toby or not Toby... {" now opens and
  closes on ♪ as on the iPad, spaced as HD spaces it. HD's gold fonts (narration, named lines without a portrait)
  register no note and showed a plain brace; this player gives them the gray note in their text color, so sung
  narration keeps its notes too. The choice menu's description and options use the same face, so sung choices show their
  notes there as well.
- **Answer hints know translated New Rules episodes' right/wrong jingles.** Those episodes keep New Rules' own
  answer jingles, where the smartphone versions play SHS's correct/wrong sounds, so for that pack (31300) the jingles
  count as answer feedback. In *Train That Brain!*'s quiz, the right answer shows green.
- **Translated New Rules episodes fill the frame with New Rules' own backdrop.** Their 3:1 location strips used to
  leave black bands above and below. The translator now stores the backdrop New Rules draws behind its scene: its
  blue pattern, with the cream stripe down the middle between thin orange edges, as wide a share as on New Rules'
  WinMo screen. The art comes from its own greyscale UI packs, tinted as the game tints them and drawn at the
  strips' pixel scale. For that pack (31300) the player draws it under the strip instead of black. Other episodes
  are unchanged. Their portrait picker places four portraits evenly (one above the chosen face, one either side),
  where SHS's own slots leave one side empty; other episodes keep the native slots. The orange frame New Rules puts
  around its scene borders the strip too. Its sides fall outside the
  view, as on New Rules' own screen, so its top and bottom bars show.
- **Hi-Res Portraits** (SHS, Options > General on the main menu, and on the in-episode menu's General page in a
  translated New Rules episode; on by default). Translated New Rules episodes now
  carry two portrait sets: the WinMo busts, doubled, and the X1i build's redrawn ones, tripled to HD size. With the
  switch on the player shows the X1i set at the height its WinMo portrait fills, so either set sits the same in the
  ring, without the HD art fill on top; off, it shows the WinMo set as before. Flipping it mid-episode swaps the
  portraits on screen at once, and a save always loads with the current set (saves name only the story's own
  portraits). The switch only appears when the library holds such an episode (pack 31300). The X1i portraits had been
  missing their torsos: the X1i copy of New Rules' clothing pack adds a group before the others, so every shirt
  index pointed one group too early. The translator now shifts those indices, which puts back the suits, collars,
  jackets and necklaces (49 looks use that pack).
- **The episode creator covers more of what SHS and CoD episodes use** (`shshd-runtime-creator`), toward translating
  other games' episodes:
  - Story text shows numbers: `{points}`, `{points * 2}` or `{prop(0, 400)}` are formatted by the game's own service 0.
  - Expressions read game state with `prop(owner, key)`, `bit(owner, key, n)` and `art(character)`; an owner can be a
    character, as in `prop('alex', 407)`. A **Property flag** node sets or clears a bit.
  - **Player / narrator** chooses the game's primary speaker and the character whose lines are narration.
  - Shared `$KEY` names (`$USR`, `$ZOE`...) for answers, plus **Set text** and **Text default** nodes; they join the
    names table that carries into later episodes.
  - **Default expression** (dialogue expression "Character default"), **Character art** and **Rename character**
    change a character mid-episode; **Choose a look** is the game's portrait picker; **Vibrate**.
  - Embedded MP3/WAV music and sound effects (**Add MP3 / WAV**, MCP `asset_import_audio`).
  - **SHS HD's side panels**: Faceplace (enable, posts, links and photos, default name, clear) and the Decision Tree
    (tree scenes, results, joins), with a check that scenes and results alternate on every path. SHS only.
  - `exp_runtime.creator.coverage` lists every service the original episodes call and how the creator covers it;
    `tests/test_creator_coverage.py` keeps that list honest; nothing is missing now.
  - **Append text**, **Loading screen**, **Open a link**, **Survey** (with SHS HD's poll frame, recovered from its
    binary: results type and size are words 4 and 6), `build(n)` in expressions and the football node's final scores.
  - The native harness gains an SHS HD 1.4.38 profile, which also runs HD's own `SHSScript::syscall` on every yield to
    check that it reads only the frame the creator pushed. The native harness (`tools/test_creator_native.py`) checks the
    new frames in Android 1.0.9, SHS iOS and CoD iOS.

### Changed

- **About** (both games; owner, 2026-11-21): special thanks now include andymenard for the Android groundwork this
  port built on, and the open-source notices line moved to the end, under the Discord link.
- **Add Content** (owner, 2026-11-21): Data Management's Add Episodes moves to Data Management's own page, first, as Add
  Content. It takes what it took (episodes, add-ons, ZIP/RAR collections, a catalog) and now fonts (`.ttf`, `.otf`), copied
  into the library's fonts as Bulk Import copies them; the notice counts them and offers **Reopen**, which closes the
  game's library and opens it again (as Switch Game does, on every platform) so the new fonts are used.
- **Add-ons are read a record at a time** (Claire Hart plan Stage 0): an add-on was read whole into memory and hashed
  each time a library opened (and by Sync, Options and the Creator asking about it). Now only its index is read, each
  record as it's needed, and its file is hashed the first time and then known by its size and time
  (`content_checks.json`). A 503 MB add-on opens in under 10 ms instead of 1.2 s, and adds 43 MB of memory, not 525.
- **Libraries open faster** (iPad, 2026-11-19): each opening hashed the game's own apps whole (its APK or IPA, the music
  APK, the HD IPA: over 100 MB on the iPad); every imported file is now hashed once and then known by its size and time.
- **Faster launches and library openings** (roadmap 3.16): what each saved game was found to be (a story left at its
  end, which hides Resume, or not) is kept in the library's `ended_saves.json`, by the save's name, time and size,
  so a save is read in full only once. Checking them at every start took 0.9 s for the test library on a PC
  (0.09 s now) and seconds on the iPad.
- **Back Up Progress names the Decision Trees** (roadmap 9.11): "N saved games, the Decision Trees and the names
  went to..." when the backup holds any, as Restore's question does.
- **Options tidied** (owner, 2026-11-19):
  - **DSi Backgrounds** is one choice on Extras: Off, Sharp or Smooth. It replaces Add-Ons' switch and its DSi Pixels
    ([ADDONS.md](docs/ADDONS.md)).
  - The add-on switches follow the episode list's order of their games. The two that need two add-ons come last:
    **Use SHW Art in Preview** (was Hollywood Art, its SHW in the Surviving Hollywood gold) and the X360 Arena Skin.
  - Title Screen Music and Title Screen Look list the games in the episode list's order too.
  - Data Management's **Exports Folder** and **Backups Folder** show the folder under their name, as General's choices
    do, instead of on an orange button.
  - **Surviving Hollywood** is listed between '07 and '08 in the episode lists.
- **Portrait pickers of three and six photos** (owner, 2026-11-19): Surviving Hollywood's three take the four-face layout
  without its top slot, one either side of the chosen photo (the native slots put both to the left), and Fall '06's six wrap
  round the chosen one as the native five do, in place of a row behind it. Episodes made in the Creator with big pickers
  take both too.
- **Surviving Hollywood's title and date cards** (owner, 2026-11-19; [HOLLYWOOD.md](docs/HOLLYWOOD.md)) show SHS HD's city
  skyline at sunset (1137) in both chapters, in place of the demo's pixel city and living room (The Bright Lights version 3,
  Lite version 2).
- **Named lines without a portrait in the translated episodes** (owner, 2026-11-18; reference/TRANSLATION_AUDITS.md):
  - **New Rules** (25 stories, revision 2; [NEW_RULES.md](docs/NEW_RULES.md#how-a-script-is-translated)):
    - A cast member speaking off stage now has their own portrait (Skazz, Howard, Taylor, Kel, Dexter, Kim, Mallika,
      Paula, Megan, the Construction Foreman). King of Diss's Ryan narrates with the present-day look.
    - The loudspeaker, the newswoman and Ryan's mom have looks of their own: the sports announcer's, the clerk's, and
      King of Diss's.
    - Things are gray (the radio, boom box, pants, phones, speaker, music), and crowds are yellow.
    - A voice takes the colour of whoever speaks it, and gray when no one is named (the dogs' "Grr!", Party Fowl's
      "Doooom!").
    - Names in capitals show only their first capital (`Crowd`, `Wipers`).
  - **BREW:** named things are gray, and the Tutorial is yellow. The Phone and the TV speak with the pictures other
    stories give them (the profile's `TRANSLATED_NAMED_LINE_THEMES` and `TRANSLATED_OBJECT_PORTRAITS`).
  - **Elsewhere:** Surviving Hollywood's Instructions are yellow, and '11's Secret Ingredient cats are gray.
- **'07's player name is kept by the lead's gender** (owner, 2026-11-18; [BREW.md](docs/BREW.md)):
  - The 16 '07 stories with a lead of known gender (version 4) keep it as `$USR_M` or `$USR_F`, so a boy's name and a
    girl's no longer overwrite each other. This uses a new presentation member, `name_keys`
    ([SCHEMA.md](docs/SCHEMA.md#presentation-extension-shshd-runtime)).
  - A name typed before the split carries on under both.
  - '08 and the M.A.S.H. packs are unchanged.
- **Preferred Language** (owner, 2026-11-18; [MAIN_MENU.md](docs/MAIN_MENU.md)): one choice in Options › General in place
  of Episode Titles and the add-ons' DSi Language, '11 Language and Story Language. English, Français, Italiano, Deutsch or
  Español: the episode titles in it where an episode has them and, in the HD presentation, the DSi's stories, SHS '11's
  (Italian) and Creator episodes in it where they have it (`languages.language_settings`). In play it's on the pause
  menu's General while the episode has a translation. Saved settings, backups and syncs from before it take the first of
  the four that wasn't English, and a sync sends the four as well for a device that hasn't it yet.
- **One Funky Monkey** (owner, 2026-11-18; [BREW.md](docs/BREW.md#how-a-story-is-translated)): '08's `(Classic)` copy
  (9238) is gone, as its writing turned out to be a copy-edit of '07's. The `'07` entry (version 4) keeps '07's style and
  date and takes '08's six typo fixes and nine rewordings into its lines, but keeps '07's two rewritten lines ("Hello
  Officer?" and the zoo keeper's "and some fecal."). A longer line is a new string the script takes as its own.
- **The X360 add-on splits in two** (owner, 2026-11-18; [ADDONS.md](docs/ADDONS.md#shsx360anim-the-x360-animations)):
  Josh's dance and the leash game's cast move into an optional animations add-on, `shsx360anim` (about 47 MB), so the X360
  add-on itself (revision 22) is about 48 MB instead of 89. No story requires the animations; without them Diss Practice
  and the leash play as they did before them. The leash's cast is now rendered at 15 fps (it was 10), as the dance is.
- **BREW badges get the icons they were missing** (owner's badge review, 2026-11-18; BREW add-on revision 13,
  [BREW.md](docs/BREW.md)): ten named events BREW leaves without an icon show one of BREW's small pictures (the owner's
  picks), and the events BREW gives its heart, badger or lizard show them rather than the cell phone (*Sadie Hawkins
  Day*, Fall '06's dates and quest events). The cell phone stays where BREW itself shows it. Ten '07 stories rebuilt.
- **New Rules' arena shows its own info box** (owner, 2026-11-18; New Rules add-on revision 5,
  [NEW_RULES.md](docs/NEW_RULES.md)): each game's intro text is in New Rules' full-width bordered box with its hourglass,
  in place of a speech bubble, and as in New Rules OK closes it only once the hourglass has run (about 2.2 s), so OK
  pressed after "view tutorial?" no longer skips the intro. An older add-on, and the X360 Arena Skin, keep the bubble.
  Also, a save holding an open arena from before 2026-11-17 loads again (the key queue's depth was renamed then).
- **Josh's dance under each room's own lights** (owner, 2026-11-17; X360 add-on revision 20,
  [X360.md](docs/X360.md#joshs-dance)): Diss Practice in the hallway and in his room draws him lit as the prototype
  lights those rooms, not as on the school's steps; MS3 Characters' dancer too.
- **Releases carry the Android APK and the unsigned iOS IPA** (`shshd-runtime-<tag>-android.apk`,
  `shshd-runtime-<tag>-ios-arm64-unsigned.ipa`), with their checksums, beside the desktop downloads and wheels. A
  version tag's Builds run builds the APK too, and the release waits for both ([DISTRIBUTION.md](docs/DISTRIBUTION.md)).
- **Cause of Death's end of episode** ([#16](https://github.com/1timewire1/shshd-runtime/pull/16), thanks
  @zazatree):
  - **"Thanks for playing!" is CoD's own panel**, the iOS form SHS HD's panel already used, on CoD's layout bank
    (HD's at half size): the gray box, one even gray body with thin dividers, black title and text, the gray pill
    across the bottom edge. It opens on black as the scene and the last line fade out (0.25 s); the pill grows in and
    the title fades in. Its Continue clicks. Checked against the owner's photo and zazatree's recording.
  - **The "Miss An Episode?" window zooms in**, as the original's (entrance 20).
  - **An episode whose later scene stops with nothing left to load returns to the menu** ("Your Case: The Missing
    Child", "Try again") instead of sitting on a blank scene. What the original shows there is unverified.
  - The Options pages' Back button stays dark while its page slides away.
- **Resume zooms the pause menu out** before the story runs on, as the original does
  ([#15](https://github.com/1timewire1/shshd-runtime/pull/15), thanks @zazatree): the card shrinks away over 0.4 s
  (`animateView`'s exit zoom, to 1e-05 with ease-in/out), and the sepia goes at once (checked on the iPad). Taps and
  keys wait until the menu has gone.
- **The dialogue box, the Options switches and the pause menu's song**
  ([#14](https://github.com/1timewire1/shshd-runtime/pull/14), thanks @zazatree):
  - **A retained speaker's box resizes instead of snapping**, narration to narration included: from the last line's
    box to the new one over 0.25 s, linearly. The original lets Core Animation carry its bubble there with its
    defaults (`SHSUIDialog::animateTextLayer` sets the new frame with implicit actions enabled).
  - **The Options switches slide** to their new side, as UIKit's switches do (0.2 s, not measured).
  - **The Options switches click** as the menu's rows do (owner's choice: they are silent in the original). The Sound
    switch keeps only its own sound when it is switched on.
  - **Leaving Options > Sound fades the menu's song** that switching Music on there started, as Resume does (owner's
    choice).
- **Episode picker popups, resuming and the app icon**
  ([#12](https://github.com/1timewire1/shshd-runtime/pull/12), thanks @zazatree):
  - The New Game / Continue popup zooms open (an accepted difference: the original shows it at once).
  - **"Delete Saved Game?"** slides in from the right while the picker, its popup still open, zooms out behind it.
    "No" slides it back out to the right as the picker slides in from the left (matched to iPad photos).
  - **Continue resumes the episode paused**, as `SHSEngine::onTick` opens the pause menu after a load, with no gear
    sound. The episode's music stays silent until Resume, also when the episode was left for the main menu.
  - The window shows the game's own icon, and the Windows and macOS builds use the kiwi icon instead of
    PyInstaller's default.
- **Starting an episode shows a loading screen first**, as the original games do
  ([#13](https://github.com/1timewire1/shshd-runtime/pull/13), thanks @zazatree): the "Loading / Please wait..."
  overlay with its running man shows over the main menu's art, which at once fades out to black under it (1 s), and
  the story starts after 1.5 s, the original's own loading time (`showLoadingBar`'s timer in SHS HD and Cause of Death
  1.4.7). The episode picker zooms out over it (0.4 s, as the pause box does), and the menu's music fades out over
  1 s instead of stopping at the click. Cause of Death, which has no HD release, uses SHS HD's band with CoD's grey
  rules, its own "Loading / Please wait..." strings in black and its grey runner. CoD's HD runner and chrome (about
  2 s to derive) are prepared in the background during the launch, so the click no longer stalls. This covers New
  Game, Continue, the "Delete Saved Game?" Yes and the end menu's Replay, in SHS HD and Cause of Death.

### Fixed

- **Add Content's file browser hid CoD's store listing** (2026-11-21): a library takes `mtxprods` through Add Content
  (the episode descriptions), but a computer's in-app browser listed only the catalog beside the episodes, so the file
  could be added only with its folder or by dragging. It lists the game's store file now.
- **A preview that failed once never came back** (owner, g54, 2026-11-21): a render that failed (Cause of Death's whole
  grid, during a first setup) was remembered like an episode with no title card, so its tile stayed blank until Rebuild
  Previews. Only "no title card" is remembered now; a failed render is tried again at the next launch, or by Rebuild
  Previews.
- **The iPad's screen flickered** (owner, 2026-11-20): parts of the picture went black for a frame now and then (the
  title screen, story screens, and often New Rules' arena under "View tutorial?"; also the rare black flash of
  2026-11-19). Each frame the host moved the layers it kept into the new picture in one Core Animation commit and put
  that picture up in a second; a refresh between them showed the old picture without those layers. Both are one
  commit now.
- **A wrong answer slowed the X360 arena skin on the iPad** (owner, 2026-11-20): its smoke puffs, growing over a
  second, were tinted after each new size, a multiply the iPad works out in Python and sends on as a new picture (up
  to 400 ms frames). The tint is made once a colour at the sprite's own size and scaled after, the same pixels; the
  flares, sparks, flames and stink of the Diss Battle and Practice share it.
- **Eight one-script episodes never ended** (owner, g54, 2026-11-20): Easter Egg Hunt, O.M.G.! It's St. Patrick's
  Day! and the six Homecoming vote packages end with a halt in their only script, which kept the story open on its
  last scene with nothing to tap. Once the story has run, that halt ends the episode as an exit does ("Miss An
  Episode?"); a script that halts before anything is shown stays as it was.
- **A black bar down a saved game's picture** (owner, g54, 2026-11-20): leaving a story at Fit Screen on a phone in a
  scene that pans with the speaker drew the 3:4 picture with the live frame's pan, short of its right edge. The picture
  now takes the pan's place for its own frame, and the live pan is left alone.
- **The Creator's colours for Cause of Death** (owner, 2026-11-19): CoD has one box style, grey, with the speaker's
  name slanted (every character in its episodes) or upright (its narrator, and Holiday Interlude's Ghostly Specter); its
  pink-red box is never used. The Creator offered SHS's four colours and gave new characters "Blue", which drew that
  pink-red box. A CoD project now chooses Name: Standard or Upright, new characters start Standard, and older CoD projects
  export with CoD's own (upright stays, anything else is standard).
- **"Play with sound?" came back as Cause of Death's launch faded** (owner, 2026-11-19): after the answer, CoD's EA
  screen fades out with the launch still waiting on the question, and the check that asks again when a window over it
  closed it (iPad, 2026-11-17) showed it again under the fade. It no longer asks while a fade is under way.
- **The chooser's Options cost a frame's time sitting still** (iPad, 2026-11-19): its pages were laid out again every
  frame, 28 ms on a PC and 38 on the iPad. A page is drawn again as it was until something on it changes.
- **UIKit switches over Sync's notice on the iPad** (2026-11-19): the chooser's Options placed the page's switches
  while its own question or notice was up, and UIKit draws them over everything.
- **The X360 notes' sparks, flames and stink on iOS** (with the hit effects): each spark and flame was added in
  Python by the iOS drawing backend (about 4 ms apiece on a PC) and each faded puff was a new picture to send; on a
  native host they are drawn as sprites with their brightness as alpha, and faded by the blit's own alpha.
- **The Diss Battle stuttered on the iPad after a catch** (iPad, 2026-11-19): every particle of a hit's flares and
  puffs was made again each frame at its new size (the deck's shared store also emptied itself every 400 pictures),
  and on iOS each new sprite was tinted in Python and sent as a PNG. Sizes now go in 6% steps, the sprites keep
  their own store, and on iOS the puffs turn in 6 degree steps and fade as they are drawn: the battle went from 31
  to 42 fps on the iPad (p90 67 to 34 ms). The flares' additive glow is still costly there.
- **The iPad's episode picker stuttered while its tiles filled in** (iPad, 2026-11-19): each tile's picture was
  decoded on the drawing thread, as on a computer, and the picker held 17-28 fps. The iPad now loads them behind the
  scene with the placeholder meanwhile, as Android does.
- **Backups and exports on iPhone and iPad** (iPad, 2026-11-19): Back Up Progress, a sync's Back Up Receiver First
  and Export Episodes wrote beside the app's data, where iOS lets no app write (Sync Devices failed with "Operation
  not permitted"). They now go in the app's Documents (SHSHD Runtime Backups, SHSHD Runtime Episodes), which the
  Files app shows.
- **The iPad could freeze on its last frame** (iPad, 2026-11-19): when iOS paused the app (an audio interruption, or
  the app leaving the front) without telling it later that it was back, the host kept the runtime paused while
  the app was on screen: the picture stayed, taps did nothing, and after some minutes iOS closed it. The host now
  carries on by itself once the app has been in front for a second.
- **Fall '06's week 1 card showed the bedroom** (owner, 2026-11-19): a title card shows the first picture its story does, which since the bedroom went behind the first day's line was that bedroom. The season's cards keep the owner's pick again, the school every week shows (version 6).
- **Tall menu pages ran under a phone's status and navigation bars** (owner, g54, 2026-11-19): Help's and About's text pages, the chooser's (Receive, Library Info) and the file browser filled the frame's height. They now keep 12 points clear of both bars where a phone has them (`menu_top_pad` / `menu_bottom_pad`); a computer is unchanged.
- **The panels' whoosh came a second late** (owner, g54, 2026-11-19): opening or closing the panels over the screen played HD's tree zoom whoosh from its start, which swells for 0.6 s, so its peak came after the 300 ms slide. It now starts 300 ms in (a copy cut once, `ui_sound.trimmed_wave`); the tree zoom tab keeps the whole sound.
- **Options received by Sync Devices on the game chooser were lost** (g54 to a computer, 2026-11-19): the names were
  saved after the options, and saving them also wrote back the shared options the library had when it was opened. The
  same happened to a second game's bundle with a game open. The names are saved first now.
- **Restoring a "before sync" backup cleared the episodes it doesn't hold** (owner, 2026-11-19): a sync's backup keeps
  only what the sync replaced, but Restore Progress put a backup's progress in place of all of a game's. Such a backup
  is now marked partial and merged: its episodes get their saves and trees back, the others keep theirs. Older sync
  backups are known by their note, and Restore's question says which way it goes.
- **Sync Devices' pages stayed after a sync ended** (g54 and a computer, 2026-11-19): Choose Receiver kept listing a
  receiver that did nothing when picked, and Receive still said it was waiting while nothing listened. A finished sync
  now goes back to the page before (Send, or Sync Devices).
- **New Rules' minigame arena ran at 16 fps on the g54** (device pass, 2026-11-19): the frame picture under the arena
  is opaque, but smoothscale left its alpha at 251-253, so the test meant to draw it as an opaque copy never passed and
  the whole frame was blended every frame (62 ms). Opacity is now judged on the skin's own picture and the scaled copy
  has no alpha, in both looks: 16 -> 33-43 fps on the g54 (still climbing as its clocks rose).
- **Fall '06's first day line had no background** (owner, 2026-11-19): `Monday, September 13.`, right after week 1's card,
  came before any event set a scene. The bedroom, where the day begins, is behind it now (version 5).
- **A Creator episode's photo post showed an empty frame on the Faceplace wall** (owner's Creator tests, 2026-11-19): the
  wall read a photo only as an image pack, since no original story posts one, so a project's own picture or a background
  it named (PNG or JPEG) showed nothing. Those now load as they are, no wider than the post's text.
- **Train That Brain! stopped after about 33 rounds of "Keep up the brain training?"** (owner, 2026-11-18): the menu
  called itself again each round and ran out of New Rules' 256-word script stack. The call now keeps its caller's
  return, so the menu loops (revision 2; [NEW_RULES.md](docs/NEW_RULES.md#how-a-script-is-translated)).
- **The X360 cutscenes started under the loading screen on a phone** (owner's g54, 2026-11-18): a storyboard's first
  frame loads all its pictures, which took the phone seconds while the episode's loading screen stayed up, and its
  music, which the cutscene's clock follows, played on, so most of Day of Diss's first sweep was missed. The clock and
  the music now wait for that first frame.
- **Episode title cards keep off a narrow screen's edges** (owner, 2026-11-18): from 9:16 on, the title and subtitle
  sit 24 points further in each side (none at 3:4 or 2:3), where HD's own margin read as touching a phone's edge.
- **The X360 leash cast cuts between poses** (owner's g54, 2026-11-18): the prototype's 0.3 s blend from one pose to the
  next showed as two frames at once on a phone; the new pose now shows straight away.
- **A flick in the X360 jewel puzzle** (owner, 2026-11-18): letting go of a row or column while it's still moving carries
  it on a step or two (three at most), slowing, as far as the cursor can go; a slow drag stops where it's left.
- **A saved game's picture lost the choice at 9:16 and taller** (2026-11-18, the switch matrix at 9:20): the picker's
  tile is drawn at 3:4, which from 9:16 lays the story out at another density, and that restarted the choice's fade-in,
  so the picture (and the frame after it) showed the scene with no choice or portrait. A phone at Fit Screen saved every
  choice that way. The same choice laid out again now keeps its fade, and the picture is drawn in its own 3:4 frame
  from the start.
- **New Rules' tutorial bubbles under a phone's status bar** (owner's g54, 2026-11-18): the bubbles at New Rules'
  screen top ("In this game and others...") were drawn where Android puts its status bar. The arena now takes the
  status bar's share of the frame's top, as the HD games' HUDs do, and a bubble keeps below it (one that points at
  something stays where it points), in both looks.
- **The X360 leash game stalled as it opened, and the X360 games' art outlived them** (owner's g54, 2026-11-18): the cast's
  five atlases were decoded in the game's first frames (677 ms on the g54); they now decode on a thread from when the game
  is due, its skip prompt included (worst frame 69 ms). Josh's dance atlas stayed loaded after Diss Practice, and an
  episode left for Resume, or replaced by another, kept its dance and cast (the g54 at about 1 GB with Dating Beth after
  Monday Planner): they go when their game does, when the episode is left, and a replaced episode's player is collected
  at once (746 MB for the same steps).
- **A DSi language renamed New Rules' Making Some Dough** (owner, 2026-11-18): the episode list gave the DSi's title to any
  story of one of its eight names, a translated game's too. Only SHS's own copy takes it now, as only it takes the lines.
- **iOS: sound effects and additive blends held up frames** (owner, 2026-11-18, found in the X360 jewel puzzle):
  every effect sent its sound's whole data with the play, and the host set the audio session's category and made it
  active again before each one, within the frame (every frame a sound started in took about 39 ms). A sound's data now
  goes to the host once (`sound_data`, the least recently played let go past 64) and plays name it; the session is
  set once, and again after an interruption or a return to the app. CoreGraphics' additive blend (plusLighter) drew a
  puzzle's frame in 12-20 ms where the same frame without adds took about 1: the host now adds an unstretched,
  whole-pixel picture into a drawing's bytes itself (SIMD, with saturation, alpha kept: SDL's RGB add exactly).
- **The X360 jewel puzzle stuttering on the iPad** (owner, 2026-11-18): each clearing jewel's glow and sparks, and a
  chain's sheen, were added into the puzzle's see-through canvas, which iOS's drawing backend works out in Python and
  sends as a new picture every frame (a chain: 2.8 s a frame through the backend on a PC). The board's grid now draws on
  an opaque layer of its own, where the host adds them itself; only the board's rim takes them in Python (17 ms for the
  same frame), and both boards are drawn while the game opens. On iOS the sheen's pieces on the rim are drawn once a
  step (8 px) and the sparks and pulsing glows once a step of their fade, so the host keeps them (a chain's frame:
  3.6 ms through the backend on a PC). The backend also composites only the part of a picture that lands on a region.
  On the iPad, with these as dev-modules, Python takes 2.6 ms a frame (7-13 before) and a round runs at 50-53 fps:
  what's left is the host's, each sound effect's start (a new player and the audio session set again, within the
  frame: 39 ms frames) and CoreGraphics' additive blend (a chain's frame draws in 19.6 ms). Within 5 levels of the
  old look (the steps); on the desktop the grid is opaque, as the art is (smoothscale had left it 251-253).
- **A freeze when music paused as a sound effect ended** (the owner's g54, 2026-11-17, changing settings): pygame's
  `music.pause`/`unpause` wait for SDL's audio lock holding Python's, while the audio thread, as a sound ends, holds that
  lock waiting for Python's. Music now pauses through SDL_mixer by ctypes, which lets Python's lock go
  (`sdl_audio.pause_music`); every other pygame call that takes the audio lock already did. Desktop too: a stress test
  hung within seconds before.
- **Phones draw less each frame** (Moto g54 profiles, 2026-11-17): the X360 games read their skin once rather than
  every frame; translated episodes skip the black under their opaque frame backdrop; outlined glyphs share their shapes
  across colours; HD menus keep their layout walks; the quiz and timed menus keep their still panel while only the clock
  and the score's rising effect move. Word game 29 -> 55 fps, jewel puzzle 39 -> 58, main menu 53 -> 60.
- **Choice Hints no longer freeze a choice as it opens.** Working out the hints took 20 ms to 0.8 s on a PC (about
  five times that on a phone) in the frame the choice came up. They are now worked out beside the frames on every
  platform, and the choice's first frame takes as long as with hints off (25-30 ms where it took 165-350 ms); the
  hints show a moment later.
- **The 60 s autosave no longer stalls a minigame.** It waits until the minigame ends. Every translated minigame's
  state also loads back at any frame now (`float | int` clocks), which a test checks frame by frame.
- **The menus no longer slow down as you finish episodes.** Each time the main menu or the episode picker came
  back, the app reopened every finished episode to check its save was an ending: several seconds once dozens were
  done. Each save is now checked once, and again only when it changes.
- **Opening Options froze a phone for minutes** (Moto g54, 2026-11-09). Its add-on switches asked about every episode,
  reading and hashing each whole file for one small record, and asked again every frame. They now read a file's index
  or one record only, and keep their answers until the library changes; the Java '08 Look and X360 Arena Skin checks
  read their add-on's spec alone. The first open went from minutes to 0.15 s, and Options runs at 16 ms a frame.
- **Frame rate on phones, above all in the minigame arena.** A phone's clocks drop once frames miss their budget, so
  an untouched arena sat at 20 fps on a Moto g54 and only rose after a tap. Each frame now does less: the window's backdrop
  is painted only around the frame, an empty canvas is neither scaled nor drawn, the bottom bar's scale is kept, and
  nothing is drawn under an arena that hides it. On a phone the standard arena scales once, straight to the frame's
  size (a touch softer than a desktop's two passes). Rounds now run near 60 fps in the standard look and about 47 in the
  X360 skin.
- **Freezes while scrolling the episode tiles on a phone.** Each tile decoded on the drawing thread, about 34 ms on a
  Moto g54, so every new row froze the screen for about 200 ms, and opening Play/Resume for up to a second. On phones they
  now load in the background, with the rows just out of sight loaded ahead; a tile not ready yet shows SHS's
  no-thumbnail image under its title (a plain card in Cause of Death). A saved episode's tile is also composed once rather than every frame.
- **The main menu's opening spin on a phone** ran at 18 fps; it now turns a half-size photo (over 40 fps), a touch softer
  until it settles.
- **Minigames fade as SHS HD's do.** Football and the word grid fade in over the scene over 0.8 s, and out again to show it,
  rather than fading to black and cutting back. The loading band opens from a line after 0.4 s and closes the same way,
  over 0.4 s, about the frame's centre. Decompiled from HD 1.4.38; the Mac display fix for both games stays.
- **Bold narration.** A narrator's emphasised words were darker rather than bold on the iOS and HD fonts.
- **A hitch at every sound effect.** Each play read and decoded its file on the drawing thread, about 45 ms on that phone.
  The last few short effects are kept decoded, so only the first play of each costs anything.
- **An import says how far it has got.** The busy card shows what is happening instead of one fixed line: on Android
  how much of the picked files has copied into the app, then the files unpacked from a bulk archive, then each game's
  copy and its episodes ("Surviving High School: episode 12 of 300"), and for Add Episodes which of how many. (Suggested
  by zazatree.)
- **Music no longer freezes the player.** Pausing music played from a Python file object could deadlock against the
  audio thread, stopping the player at 0 CPU. Music now plays from a temporary file.
- **Deleting a save lets go of that episode's live game.** A game left for the main menu stays alive behind it, so
  Continue could still resume a deleted save, and its next autosave brought the save back. Restoring and syncing
  progress do the same now.
- The first launch after an import no longer crashes on the busy card.
- **The episode explorer plays through scene fades.** When a tap on a dialogue line started a queued fade, the
  explorer (`tree_explorer.py`, `tools/explore_tree.py`) kept tapping the line, which ignores taps until the fade
  ends, so a run stopped there at its 30000-screen limit. It now lets the fade run. This happened in almost every
  Cause of Death episode: a walk taking the first option on every screen now gets 5-10 times further, and
  MTX_Secret_Files_02's exit plays to the end of the episode.
- **A translated episode's end card keeps its frame.** The sepia scene behind "Miss An Episode?" now shows a New
  Rules (or X360) translation's last location strip where the episode showed it, over the frame backdrop, instead
  of stretched over the whole frame. The end card's scene is also settled rather than caught at the start of a
  location crossfade, which had let the screen before it (King of Diss's closing download notice) cover it.
- **A speaker joined by a partner comes back in as a pair.** When a translated two-speaker line's first speaker
  also said the line before, that portrait now zooms out and the pair zooms in, as for a new speaker; before, it
  jumped to its two-speaker size and place with the partner already there. A pair that carries on together is
  unchanged. A two-speaker line's box now grows from between its two portraits, and into or out of one, the box
  stays hidden until it sets off (its starting point had shown as a small ring where the last portrait was).
- **A two-speaker line's portraits leave together.** Past a translated line with a portrait on each side, both
  portraits now shrink away at their two-speaker size; before, the partner vanished and the speaker jumped back to full
  size first. A speaker who goes on alone stays, and only the partner leaves.
- **A fade into a mini-game no longer stays black under the skip prompt.** With Skip mini-games on, the player held
  every clock while it asked, including a scene transition still fading in, so the prompt waited under a black
  screen (King of Diss's "practice dissing" fades straight into a word game). The fade now finishes; the game waits.
- **Long one-word names fit the HD name plate** (SHS HD and Cause of Death). A word wider than the plate, such as
  a typed handle like "StanTheDevil", is drawn smaller so it fits on one line, down to half size. The iPad's title code
  broke it mid-word and pushed the last letters onto the dialogue text. Names with spaces still wrap at a space onto
  two lines, as on the iPad.
- **A name an episode resets at its start stays reset.** With Skip Upsell Intros on, a new game ran its opening
  before joining the library's shared names, so a name the opening set lost to the last playthrough's value. Replaying
  *Hector's Guide to Girls* (New Rules) showed the last handle until the new one was typed, instead of "You".
- **Scene changes fade instead of cutting** in Cause of Death and SHS HD (@zazatree's lighttouch recordings): a new
  background crossfades in over 0.25 s, as the original's location layer does with Core Animation's implicit
  actions. The chapter card's picture still appears at once. When the card closes, its framing glides into the
  scene's as the next picture fades in.
- **The chapter card's picture fades in later and slower**, as in the original: black for 1.8 s, clear by 3.0 s
  (it was 1.275 s and 2.125 s). Both games' card animations hold for 60% of 3.0 s.
- **Now Airing and Episodes On Demand no longer open over black on macOS** (zazatree's report). While their card
  zoomed in over the main menu, the menu's canvas could carry alpha 0 on a display with an alpha channel, so all but
  the card showed black until the zoom ended. The menu under the zoom is made opaque first (`graphics.opaque`).
- **Skip Ad Intros skips the High School Story ad again** (Game of Cones, The Conned Artist Parts 1 and 2). Since
  exp-runtime v0.6.1's merge a choice ignores taps for its first 250 ms, as SHS's menu does, and the skip answered
  the ad's choice at once, so it gave up and the ad played. It now waits out those 250 ms first. It also stops at
  the end of the ad (its "And now..."), so Game of Cones' "Previously, on Surviving High School..." recap before
  the title card is no longer skipped with it.
- **The novels' "Yes, please!" opens the book's page.** Episodes plugging the Surviving High School novel and *How to
  Be a Star* (Snow Ball 2, Howard's Holidays, A New Start Season 3, Cheer Off and Season 6's later episodes) ask for
  the book's link and then go on to the survey, so the link was dropped. It now asks with the "Exit Game?" prompt
  first, as the wall's links do, and the episode moves on to the survey once the prompt closes, whatever the answer.
  Only episodes whose scripts hold a link try a choice's answer ahead (on a copy of the game). SHS's What Happened to
  Colt, Part 1 ("download Part 2 in Cause of Death") works the same way.
- **Cause of Death's links are offered too.** CoD 1.4.7 opens a script's link (service 100), which the runtime had
  treated as CoD 1.3.4's no-op: What Happened to Colt, Part 2's SHS plug and the Halloween special's "Check out
  'Ghost Harvest'." now ask with the "Exit Game?" prompt. The Halloween special's "Unlock my Maskmaker ghost" needs
  the Ghost Harvest app: it shows the Connection Error window, and after OK the choice comes back with its whole
  entrance. Behind either prompt the scene is dimmed without the choice, which has already faded out.
- **What Happened to Colt, Part 1 no longer stops when a timed choice runs out.** Its "Dodge!" / "Collide!" choice
  times out to "no option", which stopped the episode with "Incremental choice timeout index is out of range". SHS
  HD's menu returns the empty slot before its option table (`SHSUIMenu::setReturnValue`), which is zero for a new
  menu, as Cause of Death already does here.
- **Expressions change a second sooner in SHS HD and Cause of Death**
  ([#2](https://github.com/1timewire1/shshd-runtime/issues/2)). Both games
  request a line's expression on the dialog's first tick: `SHSUIDialog::tick`
  waits for 1.0 of a clock counted in milliseconds (the run loop multiplies by
  1000 before `onTick`). This was read as one second, so the new face came in
  at 1.4–1.6 s instead of 0.4–0.6 s. Expressions 6–9's effects start with it.
  Android SHS keeps its 1000 ms. Saves are version 28; older ones load.
- **Fading pictures keep their transparency on macOS.** The main menu's title showed a white box and the info
  button a dark square while fading in (a player's report, macOS). Pictures with their own transparency now fade by
  multiplying that transparency (`graphics.faded`) instead of taking SDL's whole-surface alpha over it, which macOS
  drew wrongly; every fade in the player goes through it. Unchanged on Windows (within one level of 255).
- **Smoother menus** (measured on a 1080p window with the new frame-time log, `SHSHD_FRAME_LOG`):
  - The main menu's photo intro turns at 1 pixel per point and is scaled up, about three times faster (it ran at
    about 6 fps).
  - The pause menu and notices tint the held scene once, as the original does, and keep the finished card while it
    is still: a frame takes about 12 ms instead of 40.
  - Every HD menu frame no longer re-reads the HD layout data twice (two screens' copies evicted each other from a
    one-entry cache) or looks up the Arial Rounded font file for each text measurement.
  - On the owner's machine (median frame, before / after): the photo intro 160 / 27 ms (6 / about 38 fps), the
    pause menu 48 / 17.5 ms, the episode picker 25.6 / 22.2 ms; dialogue holds 60 fps (16.5 ms).
  - **Still slow, to revisit:** the photo intro is not yet 60 fps (turning the full-frame photo on the CPU; drawing
    on the GPU would fix it, with the planned move onto the shared drawing layer); the pause menu's page slides
    (~40 ms a frame for 0.4 s, both cards rebuilt each frame); returning to the main menu from a story (one burst of
    ~30 frames at ~58 ms); opening the episode picker and other menu windows (~35-42 ms bursts).

## 1.0.2 (shshd-runtime)

### Added

- **Keyboard navigation**
  ([1timewire1/shshd-runtime#6](https://github.com/1timewire1/shshd-runtime/pull/6), by zazatree). In choices, the
  pause menu, the main menu and its windows: arrows / Tab move a highlight, Enter or Space activates, Left / Right
  move a volume slider (docs/RUNTIME.md). A desktop addition; the originals are touch-only.
  - Also the episode pickers' New Game / Continue popup (arrows, Enter; Continue highlighted first, its card
    outlined and its label in the game's accent colour), `I` for the highlighted episode's info card, and Left /
    Right in the portrait picker. Portrait keys wait for a running swap to end, so mashing them no longer leaves the
    rings misplaced.
- **Menu animations** ([1timewire1/shshd-runtime#9](https://github.com/1timewire1/shshd-runtime/pull/9),
  by zazatree).
  - "Play with sound?", Options, Help & About and the pause menu zoom in, as do the in-game "Exit Game?" (a
    Faceplace link) and the Decision Tree's "Locked" notices, over the sepia scene.
  - Pages opened from them slide in and out (0.4 s, as SHS HD's menu engine
    does). Options opened from the main menu no longer stops responding after
    choosing a category.
  - The pause card zooms out over the main menu, which then replays its photo
    animation (no EA flash or jingle).
  - Cause of Death's main menu fades in from black at launch with its
    original timing
    ([#3](https://github.com/1timewire1/shshd-runtime/issues/3)).
  - The main menu's buttons now come and go with the original's own timing:
    each holds its delay twice, so they start 0.16 s apart.
  - Taking an option slides them out, as on the device.
  - The episode pickers' own layer zooms in over the main menu while its
    buttons slide out.
  - Now Airing and Episodes On Demand now use the game's own menu card, like
    Options and Help & About: no dim behind them, and the back button in the
    card's footer (SHS HD and CoD).
- **Vibration as a buzz**
  ([1timewire1/shshd-runtime#10](https://github.com/1timewire1/shshd-runtime/pull/10), by zazatree). When a story
  asks to vibrate (service 82), the desktop can play a short synthesized buzz in its place, at the Sound FX volume.
  - Options -> Sound ends with a "Simulated Vibration Sound" switch, in both games (named apart from the games'
    own Vibration switch, which a real vibration option could use later). It is off by default (a quality-of-life
    addition) and remembered with the other options. Switching it on buzzes once, as `setVibrationEnabled` vibrates
    an iPhone once.
  - The originals vibrated only on an iPhone, with Vibration on: CoD on the iPhone; SHS HD, an iPad app, never did,
    though its episodes still make the calls (docs/STORY_SERVICES.md).

### Changed

- **Merged upstream exp-runtime v0.6.1.** Saves are version 27: upstream's
  versions 22-26 fields, filled in for any older save of this fork. Upstream's
  `exp-runtime-save` saves are still refused.
  - **Taken from upstream:**
    - CoD's free-edition asset profiles, detected from the IPA's contents. A
      CoD library made by 1.0.x (recorded as the paid layout) still opens, under
      its IPA's own layout.
    - Choices shrink to fit instead of scrolling.
    - Right-side portrait headers in choices.
    - Native IPA dialogue colours and italic emphasis for SHS iPhone IPAs.
    - Faint CoD answers in empty puzzle fields when Choice hints is on.
    - CoD's correct/wrong choice cues in Choice hints.
    - Bitmap kerning history and the 250 ms choice entrance clock.
    - The word grid's tile dimming, score effects and ring pulse (Android art).
    - Background 1013's 1% stretch.
    - Device vibration (iPhone backend) beside this fork's simulated buzz.
    - Random streams and fonts carried across episodes in one process.
    - The loading runner's 70 ms frames on iOS and in SHS HD
      (`initLoadingBar` 00022fec sets 0.07 s).
    - The optional episode creator, as `shshd-runtime-creator`
      (`shshd-creator`, `shshd-creator-mcp`): a wheel on the release, but no
      standalone creator app yet (it needs work for the HD features first).
  - **Kept from this fork where the two overlap:**
    - Music and the pause-menu audio handoff (`music_stream.py`).
    - CoD's typed answers keep the native filter: no spaces (upstream allows
      them; owner's decision, 2026-10-21).
    - The HD choice, dialogue, notice and menu screens.
    - Ask to skip mini-games (upstream's Minigame skips does the same).
    - Low control bytes drawn as a gap or mapped by `DISPLAY_CHARACTERS`.
    - CoD's timeout results (`TIMEOUT_NO_OPTION_RESULT` and
      `TIMEOUT_PAST_OPTIONS_UNMAPPED`).
- **Scene transitions now follow SHS HD's own code.** Compared against SHS
  HD's GameModel and SHSFadeLayer, which are the same as CoD's. Both games now
  run upstream's session model (`fade_transition.FadeTransition`), and the
  player only draws it.
  - The old element stays on screen under the closing blinds, and its script
    runs only once they are shut. Its music and sounds no longer start early.
  - The next dialogue is revealed already open with its text in full:
    `GameModel::tick` stops the new screen's animations before the fade-in
    (SHS HD `000158ba`).
  - Title cards appear without a fade-in.
  - A queued transition now also follows a choice, name entry or the portrait
    picker. Before, it waited for the next dialogue to finish.
  - The random blind (selector 20) draws libc `rand()`, as `setupQueuedFade`
    does. It no longer takes a draw from the script's random stream.
  - The black fade-in holds black for 1.2 s and clears in 0.3 s, as the
    binary's keyframes have it. (Upstream clears it over 1.2 s; that is this
    fork's one change to its model.)
  - Android SHS (no HD bundle) keeps upstream's tick-only callback, as Android
    draws no blinds.

### Added (Options)

- **An Extras category** (under Sound; above Data Management on the main
  menu) holds the play aids: Disable Choice Timer, Choice Hints (CoD: Choice &
  Answer Hints) and Ask to Skip Mini-Games. General keeps Side Panels,
  Autoplay Dialogue, SHS HD Backdrop, Episode Titles and Check for Updates.
  Skip Ad Intros is listed on the main menu only, since it acts as an episode
  starts.
- **Autoplay Dialogue** (General). Dialogue, title cards and message panels take no taps.
  - Their text reveals at its own pace.
  - Then, instead of the Continue pill, they wait 0.75 s (a title card
    1.5 s) and advance by themselves.
  - Choices, name entry, mini-games and the portrait picker still wait for you.
- **Disable Choice Timer** (Extras). Timed choices hold their clock and show as
  ordinary choices.
  - They get a last row, **Let the Timer Run Out**, for scenes that need no
    answer. It runs the game's own timeout.
  - The word quiz keeps its clock (Ask to Skip Mini-Games covers it).
- **Cause of Death:**
  - Its Options now list Ask to Skip Mini-Games, for its word quizzes.
  - Its Choice Hints switch is named Choice & Answer Hints, as only CoD has the
    typed puzzles whose faint answers it shows.
  - Ask to Skip Mini-Games now covers the word quiz in both games.
- **Cause of Death's emphasised words are styled as in the game.** They now
  use the italic switch font from `initFonts`: TrebuchetMS-Italic with a
  0.5-point edge.
  - The fill is red in the normal theme and blue in the rose theme.
  - Gray and default-theme emphasis is black with a red edge.
  - Narration's highlighted words keep their gold, with a 0.6-point edge.
- **About** (both games): thanks to zazatree for their code contributions, and
  the upstream exp-runtime release last merged (v0.6.1) under the version.
- **Vibration on devices.** On a device that can vibrate, the Sound page's
  last switch is the game's own Vibration, and the device vibrates instead of
  buzzing.

### Fixed

- **The "Score Up!" letters no longer vanish when you tap through the line**
  ([#5](https://github.com/1timewire1/shshd-runtime/issues/5), in #6). The iOS letter notice now survives the tap
  that finishes the text reveal, and keeps to the portrait side it started on. (Android's typed notice still clears
  on a tap, as its 000a9868 does.) Saves are version 26; older ones load. The letters are their own animation layer
  in the iOS games; that a tap leaves them running is this reading of it, not yet checked in a decompile.
- **Music fades as in the original games**
  ([#4](https://github.com/1timewire1/shshd-runtime/issues/4)). Both games now
  share SHS HD's / CoD 1.4.7's music rules:
  - A script's stop fades out over the time it asks for (10 ms to 8 s in the
    shipped episodes), in SHS too.
  - A new song waits for the fade.
  - The pause menu fades the episode's music over a second, and Resume brings
    it back from where it was paused.
  - Switching Music on in the pause menu plays the menu's song there, as the
    original does. Resume fades it out before the episode's song returns.
    Going to the main menu keeps it playing, where the original fell silent.
  - The Music switch fades out over a second. In the main menu, turning it
    back on restarts the menu's song (or cancels the fade if it is still
    running). In an episode, songs asked for while Music is off are skipped.
- **Interface sounds now match the originals**
  ([1timewire1/shshd-runtime#1](https://github.com/1timewire1/shshd-runtime/issues/1)).
  Picking a story choice clicks again, as do the pause menu's rows and back
  button.
  - Switching Sound on plays its own sound. Dragging a volume slider previews
    it, as SHS HD and CoD 1.4.7 do.
  - Clicks follow the Sound FX volume.
  - Switches no longer click, in the main menu either.
  - Every call to the native sound player in both games was checked; the table
    is in docs/MAIN_MENU.md, "Interface sounds".
- **Cause of Death's typed answers now capitalize their first letter.** The
  game capitalizes a lowercase first letter when the entry ends (1.4.7
  `0003f03c`), and CoD's puzzles expect it ("Ipconfig"). The desktop didn't, and CoD also used Android's rules, which
  lowercase later capitals. CoD now uses the iOS rules: first letter
  capitalized, the rest as typed. An audit of all 26 answer-checking prompts
  found every accepted answer starting with a capital or digit. Answers needing
  later capitals ("EA", "WHEELCHAIR", "MerrittBurke") can now be typed too.
- **The relationship badge's flourish on a left-hand portrait**
  ([#7](https://github.com/1timewire1/shshd-runtime/issues/7)). `setStatusIconAnimated`'s arc constants are
  shaped for a right-hand portrait. A left-hand one now takes the same path mirrored onto its own slots, so the
  icon sweeps over the top to its slot instead of snapping across.
- **Episodes that open on no background show black**
  ([#8](https://github.com/1timewire1/shshd-runtime/issues/8)), as Spirit Week and the Series Finale do, instead of
  whatever was drawn last.
- **A two-line speaker name no longer overflows the box**
  ([#11](https://github.com/1timewire1/shshd-runtime/issues/11), "Spud The Stud"). The tall name's extra 40 units
  hold no body lines, so such a page holds 5 lines, not 7, and the rest goes to the next page.
- **Cause of Death saves made with 1.0.x keep loading.** Since the v0.6.1
  merge, a CoD library recorded by 1.0.x opens under its IPA's own layout.
  Its saves name the recorded layout, with the same IPA and episode, and are
  recognized as its own; during development they were turned away and set
  aside as `.corrupt`. A save the app could not load is kept as
  `<episode>.shs-auto.json.corrupt` in the library's `saves` folder; renaming
  it back to `.shs-auto.json` restores it.
- **The "save file was corrupt" notice's OK button responds to clicks** in the
  episode list (Enter already worked).
- **The portrait ring no longer runs over the text after a fast tap** (both
  games). A tap during typing calls `SHSUIDialog::stopAnimation` (SHS HD
  `0004440c`, CoD `0003b124`), which clips the ring against the box at once.
  Before, a tap during the box's grow left the ring whole for the rest of the
  line.
- **Cause of Death's pressed gear** is CoD's own pressed art over SHS HD's
  gear, not a recolour of the plain one.
- **The scene caption, the Decision Tree's exit labels and its "not supported"
  notice space their letters as the originals do.** Every ArialMT text in
  both iOS games advances by Arial Rounded MT Bold's widths (`initFonts`
  builds the ArialMT advance table from the Rounded face; `DTcheckFontInit`
  `000916c4`). "Before School" is now 97 units wide, as photographed (89.5
  before).
- **Previews for more episodes.** The preview capture now answers choices at a
  person's pace (a choice ignores taps for its first moments, and CoD's fights
  repeat until their clock runs out) and skips mini-games on the way. CoD's
  Sunset gets its title card, as do SHS episodes that open on a chapter
  select. Libraries retry the episodes that had no preview. CoD's Fourth of
  July Special, Part 2 has no title card of its own; its preview is Part 1's
  card with its own subtitle (it opens on that picture).
- **Continue comes when the page's text is out** (SHS HD and CoD). A line too
  long for one box waited for the whole line to type, unseen pages included.
  The iOS games type only the visible lines (`SHSTextLayer
  addTypingAnimations:lineTime:`). Android keeps its own rule: its cursor scans
  the whole remaining text.

## 1.0.1 (shshd-runtime)

### Fixed

- **HD art for standard episodes now works in imported libraries.** In 1.0.0
  only a library prepared by the developer's tools had an HD twin store, so
  every imported library showed **SD** on episodes that play fully in HD and
  drew their pictures at 2x instead of HD.
  - The app now ships SHS's twin map. It holds fingerprints only, no art.
  - From it, the app builds the store from the player's own HD episodes
    during first-time preparation, in about 45 seconds. A 1.0.0 library gets
    it on its next open, with no re-import.
  - Built from a zip import, it matches the reference library: 1,795 twins
    and the same SD marks.
- Two tests that passed only on Windows: one depended on folder-listing order,
  the other gave a test app no screenshot cache.

## 1.0.0 (shshd-runtime)

The first release of this fork. Earlier sections are upstream exp-runtime's history.

### Changed

- **Merged upstream exp-runtime v0.5.0 (4ed86d0): the component layout.**
  The source now lives under `packages/{formats,engine,player,shs,cod}/src`
  as upstream's does, so later merges line up file for file.
  - **Names.** The distributions are `shshd-runtime` and
    `shshd-runtime-<component>`, all version 1.0.0, never upstream's names.
  - **Placement.** Every module keeps its import name. Ours are placed by
    role: drawing code in `player`, headless state and layout in `engine`,
    `cod/hd_art.py` in `cod`.
  - **Checks.** A headless session runs with no pygame loaded, and each game
    package works on its own.
  - **Taken from upstream:**
    - `exp_runtime.formats` and `exp.py`, with `ExpArchive`, `Metadata` and
      `ContentError` moved there unchanged;
    - `exp-tool inspect` / `extract`;
    - adapter-owned saved state (`STATE_TYPES`);
    - lazy SHS imports in the engine;
    - RAR decoder discovery for the new layout;
    - upstream's component and RAR tests.
  - **Kept from this fork:**
    - the HD style-1 menu font, now in `menu_assets.py`;
    - the decision-tree save relinking, the `ephemeral` sessions and SHS
      HD's own named-dialogue words;
    - `add-hd-art`;
    - the "SHS Runtime" desktop build, without the kiwi icon.

  The merged tree passes 955 tests. `uv.lock` still names upstream's packages:
  this fork does not use uv. See AGENTS.md for the fork's packaging rules.
- **Truncated curly quotes show as apostrophes, in both games.** The authoring
  tool stored U+2019 as the byte 0x19 and U+2018 as 0x18:
  - Cause of Death: 3 lines, in Volumes 6, 7 and 8.
  - SHS: 23 strings with 0x19 and 6 with 0x18, for example 11_3 The
    Endorsement's cupcakes that say 'BEN'.

  The device draws a missing-glyph box (owner photos IMG_0512/0513), and SHS
  drew a space-width gap. By the owner's choice, the runtime shows a straight
  quote, through each profile's `DISPLAY_CHARACTERS`, applied in
  `EngineState.substitute`. Scripts still see the raw bytes, and saves made on
  those lines load either way.
- **A second free Cause of Death build imports.** Upstream PR
  joshrmcdaniel/exp-runtime#1 describes a free build with no language banks.
  It keeps the duplicate Volume One at 13 and moves 1.3.4's 13-297 up by one.
  `cod.assets.logical_members` now recognises that layout from its members, as
  it does the reference .bv build (language banks at 15-18, the rest +5).
- **Cause of Death choices use CoD's own panel.** CoD's iPhone `SHSWidgetMenu`
  is SHS HD's at half scale. With the SHS HD art source, choices are laid out
  by SHS HD's port with CoD's constants, layout bank, packs and fonts
  (`hd_choice.COD_GEOMETRY`, `hd_layout.BankLayouts`). This brings in black
  descriptions and options, the per-theme rows, the housing and the circle
  timer. They match the 1x photos to within half a point (docs/COD.md, "The
  choice panel").
- **Options layout.**
  - The switches sit against the card's right side, as the Episode Titles button
    does.
  - That button is smaller: 104 x 34, a little bigger than a switch.
  - Data Management adds Open Another Library. A library opened from there
    arrives as a game switch does, with no loading screen or sound question.
- **Options gains Episode Titles and Data Management (main menu).**
  - **Episode Titles** is a button at the end of General that steps through the
    title languages. It appears only where an episode has a translated title,
    so not in Cause of Death. The HD picker and lists now caption episodes in
    the chosen language too; before, they always used English.
  - **Data Management** holds Add Episodes. It opens the file browser, and an
    import now returns to the HD main menu instead of the SD episode list.
- **Options has categories, in both games.** Options lists General and Sound,
  laid out like Help & About, and each opens a page of its own switches:
  - General: Side Panels (in a story), Choice Hints, Ask to Skip Mini-Games, Skip
    Ad Intros and SHS HD Backdrop;
  - Sound: Game Music and Sound FX with their sliders.

  Cause of Death leaves out the SHS-only switches (Side Panels, Ask to Skip
  Mini-Games, Skip Ad Intros). SHS HD Backdrop now works in SHS too (main menu,
  picker and episodes). A Data Management category is planned.
- **Fixed: SHS HD's intro ran about three times too slowly** on a full-screen
  window. The cap that stops a library opening from skipping a fade had
  slowed every slow frame; it now applies only to frames over 0.25 s.
- **Fixed: opening Cause of Death directly (not by switching) crashed** on its
  first frame. The CoD shell lacked the new fade state.
- **This fork is a distinct app: "SHSHD Runtime".** Its data folder
  (`%LOCALAPPDATA%\SHSHD Runtime`, `~/Library/Application Support/SHSHD
  Runtime`, `$XDG_DATA_HOME/SHSHD Runtime`, iOS Documents), window title, game
  chooser, desktop build (`SHSHD Runtime.exe` / `.app`) and iOS identity
  (display name, bundle identifier `org.shshd.runtime`) no longer share the
  original's names. It no longer adopts the original's `SHS Runtime` launcher
  file or library either. So an install of upstream EXP Runtime and this app
  never open, write or remember each other's libraries, saves or settings.
  The iOS project's product file is still `EXP Runtime.app`, which is only a
  build-output name. Libraries made under an earlier name can be opened with
  Open Library.
- **Fixes from the owner's first full Cause of Death test.**
  - **Chapter cards** are drawn on the whole HD frame, so the opening black covers
    the picture. Their text uses SHS HD's 2x glyphs on CoD's layout, so it is no
    longer pixelated.
  - **Help & About's Push Notifications** shows CoD's own page (strings 235 /
    237) instead of the iOS permission prompt.
  - **CoD's window cards** (Pause, Options, Help & About, Exit Game and the
    other menu-engine windows) are drawn as vectors at HD's size, as SHS HD's
    are. Before, they were CoD's 1x pieces stretched, and their corners were
    soft and off the grey edge. The grey edge now runs beside a window's body,
    as on the device.
  - **CoD's main menu plays its own music** (0x2011, from
    `doSoundManagerTransition`). The app had always asked for SHS's.
  - **SHS HD's faded collage beside the frame in CoD**, on the menus and in
    episodes, with a new "SHS HD Backdrop" switch in Options (off: the dark
    fill). The stretched title painting is gone.
  - **Fades.** Switching games fades the frame (not the backdrop beside it) to
    black. CoD then fades its menu in; SHS plays SHS HD's flash, with its jingle,
    over black. CoD's launch also fades to black between its EA screen and its
    menu. The shell's animations advance at most 1/20 s a frame, so the half
    second a library takes to open no longer skips a fade.
- **"More EA Games" is Switch Game in both HD front ends.** The main menu's
  fourth button and the end menus' row run upstream's Switch Game: the other
  game's library opens, or the game chooser does when it isn't set up. Each
  is labelled with the other game's name: "Cause of Death" in SHS HD, and
  "Surviving HS" in CoD, because the full title is too wide for the button.
  A switch goes straight to the main menu's entrance, with no loading screen
  or sound question. New option `--game-library GAME PATH` says where a
  game's library is without remembering it. `play-hd-art-test.ps1` uses it
  to pair `test-library` with `cod-library`.
- **Cause of Death's episode screens are SHS HD's, in CoD's style**
  (`desktop_cod_episodes.py`, `cod/episodes.py`).
  - **Screens.** Play/Resume opens the tile grid with a title-card preview per
    episode. Episodes On Demand opens the category list, and Now Airing the
    list by year of first release.
  - **Categories** are CoD's catalogue's own. Volume One is "Volume One: The
    Maskmaker". The two names a volume can carry share one row. The Now Airing
    Special ("Just Another Day") leads Side Stories, and A Fallon Family
    Christmas sits in Premium Content (owner's placements).
  - **Order.** The volumes come first, then Side Stories and Premium Content.
    Episodes within a category go by first release.
  - **Dates** are docs/COD_RELEASE_DATES.md's first releases. A Volume set takes
    its Chapter One's date. The first Secret Files, never announced, takes its
    store date, now added to the doc.
  - **Styling.** The parts styled as CoD are the backdrop (its title painting),
    the blue buttons, the popup's recoloured border, and the list's bands,
    rows, icons and text from CoD's pack 16, checked against IMG_0467.
    `HdEpisodePicker` and `HdEpisodeList` expose their colours, string ids,
    masks and popup card for this.
  - **Previews** are generated for 72 of the 74 episodes. The Restore alert and
    a picker message use the game's own strings and title.
  - **Without the SHS HD art source** the buttons open the plain episode
    browser.
- **Cause of Death has its own title screen and launch flow**
  (`application_cod.CodShell`, `desktop_cod_main.py`). It is SHS HD's front end
  on CoD's menu engine, in SHS HD's layout with CoD's art:
  - the six buttons in SHS HD's places, with CoD's labels;
  - CoD's title painting, filling the 3:4 frame with its logo kept just above
    Play/Resume as on the device (IMG_0464); only the buttons slide in;
  - "Play with sound?" over CoD's EA launch image (IMG_0473), then straight to
    the main menu;
  - Help & About, Options, the Privacy Policy / EULA / Terms list (its usage
    sharing rows follow their item conditions), Delete Saved Game?, the end
    menus and the Connection Error notice, all from CoD's menu engine.

  CoD's menu and action numbers are translated onto SHS HD's (docs/COD.md,
  "The title screen and launch"). Every CoD menu-engine window is now SHS HD's
  `HdMenuWindows` in CoD's style, the in-game "Exit Game?" too, so it no
  longer uses CoD's iPhone geometry. Until CoD's own picker is built, the
  episode buttons open the episode browser. "More EA Games" keeps the
  Connection Error for now.
- **Cause of Death's Help & About pages.** Now Airing and Episodes On Demand
  are SHS's rewrites adapted to CoD:
  - CoD's two release stages, listed by first release;
  - why most dates are exact (the Facebook page announced each release) and
    how the rest are approximated;
  - the planned tile grid selector;
  - no SD tag.

  About is the owner's (CoD's and this project's credits, the fan-project
  disclaimer and the Discord link). The other pages keep CoD's text, and
  CoD's version token `~259~` is substituted. A link in a help page now
  opens behind the "Exit Game?" prompt during a story too, in both games;
  before, it only worked from SHS's main menu.
- **Cause of Death has its own Pause, Options and Help & About menus**
  (`desktop_cod_pause.py`). They are CoD's menu-engine windows (Pause is menu
  24, Options menu 20, Help & About menu 13). By the owner's choice, every CoD
  menu keeps SHS HD's scaling and layout: `HdPauseMenu`'s card, rows, centring,
  UIKit switches and sliders, and text pages. Only the styling is CoD's:
  - its pack-16 card art, Arial Rounded text and row tints;
  - CoD's back button and speakers, at HD's sizes.

  `HdPauseMenu` exposes its colours, `font`, `control_font`, `art` and `panel`
  for this. Options keeps every setting shared with SHS. By the owner's choice
  the sliders are drawn although CoD's photos show none, and "Play My Music"
  and Side Panels are left out.
- **Cause of Death's quiz uses CoD's own panel, with SHS HD's art mirrored.**
  The word quiz (service 71) is CoD's `SHSUIMenu::initActionMenu`, which is
  SHS HD's at half size: the panel, the score layers 41x19 / 18x15, and the
  running man at (161, footer + 31). The "+1 / -1" effect still rises 30
  points, because `doScoreEffectAnimation` is the same in both builds.
  - With the SHS HD art source, the timer pie, score capsule and running man
    are SHS HD's 2x frames in CoD's colours.
  - The quiz now shows "Touch choice before time runs out" in both games,
    since `initActionMenu` calls `setTimed`.

  Checked against the owner's Accelerant photos IMG_0516 / IMG_0520
  (docs/COD.md, "The quiz").
- **Cause of Death's script links go through its own "Exit Game?" prompt.**
  A service-100 link is offered behind CoD's own menu-engine alert (menu 16:
  No, or Yes for engine action 24, `exitAndShowURL`), in SHS HD's window
  layout and CoD's purple-blue style (`desktop_cod_menu.py`). The buttons have
  SHS HD's sharper outline filled with CoD's own colours. It dims and holds the
  game like the SHS notices.
- **The bottom hint runs at Arial Rounded's advances on iOS.** Both iOS
  builds lay ArialMT out with Arial Rounded MT Bold's advance table, an
  original bug (CoD `initFonts` case 4; SHS HD 0002b04a, as on the faceplace
  wall). "Touch the screen to continue" is now 154 units wide, as in SHS HD's
  IMG_0132 and CoD's IMG_0496; it was 141. Android's bitmap hint is
  unchanged.
- **Cause of Death's portrait picker and name entry use CoD's own screens.**
  Both are SHS HD's at iPhone size, with CoD's layout bank, packs and fonts:
  - **Portrait picker** (`desktop_picker.CodCharacterPickerRenderer`). The
    box is at (0, 120, 320 x 240) and the portrait positions are SHS HD's
    halved. Ring and art take the portrait's opacity separately.
  - **Name entry** (`InputRenderer._draw_cod`). Layout 46 is placed at
    151 - promptHeight. The title, prompt and typed text are black, and the
    cursor is a dark-red bar. A two-line title centres on the one-line slot,
    as CoD's does. With the SHS HD art source, the widgets' white fill and
    the field's outline come from SHS HD's 2x frames in CoD's look
    (`cod.hd_art.COMMON_FRAMES`).

  Checked against Fallon Family Christmas, Volume 8 and Your Case photos,
  within half a point (docs/COD.md, "The portrait picker" and "Name entry").
- **Cause of Death backgrounds fill the frame without stretching.** Scenes now
  pan with the speaker the way SHS's SD backgrounds do in the HD frame (owner's
  choice), so the window always stays inside the art. They used to be
  stretched about 26% wide. A window that does run past an art's edge keeps the
  art's scale.
- **Cause of Death's speaker names wrap like the iPhone's.** CoD's
  `SHSUIDialog` title code is SHS HD's over its own layout 17, so long names
  now wrap onto two lines in the tall header ("Natara / Williams"). They used
  to shrink onto one line by Android's rule. The short-title threshold and
  shift stay 135 and 15 in CoD's own points. Matches IMG_0392, IMG_0415 and
  IMG_0310.
- **Cause of Death's "Detective Score Up!" banner.** CoD's score notice is SHS
  HD's letter effect, with CoD's raise, limit and housing and its red Trebuchet
  Italic letters in a white outline. It used Android's typed notice, which the
  CoD library drew with SHS HD's iPad geometry and the speaker-name face, so it
  never appeared on screen. Matches IMG_0322 within a point.
- **Cause of Death's chapter card.** CoD's `SHSUIChapterScreen` is SHS HD's in
  a 320x480 screen. The new `CodTitleRenderer` draws it with CoD's layout 48
  regions (the title 30 lower with the free edition's banner), its image fonts,
  and the HD card's black fade and title wipe. Title and subtitle match
  IMG_0479 and IMG_0474. Its picture is scaled evenly to cover the frame.
- **Native notices dim the scene sepia.** The "Locked" notice and the faceplace
  link's "Exit Game?" confirmation now tint the frame the way the pause menu
  does, matching an HD photo of the "Locked" notice. The tint goes when the
  button closes the notice. Like the pause menu, the notice also holds the game
  behind it: typing and clocks wait until it closes.
- **Hand-confirmed art pairs override automatic ones**
  (`tools/extend_hd_twins.py --confirmed`, `TwinStore.add(replace=, remove=)`).
  A `= none` line removes a wrong pair. First use: the owner's catalogue check
  moved MTX_Pranksgiving's school exterior (Lizards sign) to its own HD
  picture; the correlation had picked the Squirrels version.
- **HD episodes with narrower portraits are no longer marked SD.** Release
  detection (`episode_index.image_variant`) now reads picture heights as well
  as widths. HD portraits narrower than 256 are still 256 tall. 29 HD episodes
  had no 256-wide art, among them the Sara and Taylor Small/Medium vote
  packages, so they were left undecided and then tagged SD. Existing libraries
  re-read undecided records once (record `index` 2).
- **Pictures already HD inside standard files** (Set_12's pool is 12_5's
  own HD picture) are no longer doubled by the fill mode, and the coverage
  measure counts them as covered.
- Merged upstream exp-runtime v0.4.2 (`4bae56b`; see its section below).
  - **Dialogue lifecycle.** Both games, with or without an HD bundle, now use
    upstream's recovered iOS lifecycle, which replaces this fork's own versions:
    - A new speaker's box grows out of the portrait through a strip, in
      120 + 200 ms.
    - Service 89's shake holds the box hidden, then scales it from 0.5 and
      rotates it. Our left-hand keyframe was at 50%; it is at 75% for both
      sides in SHS HD and CoD alike (`initAnimations`).
    - The portrait housing is clipped when the entrance finishes; for a
      shake, that is when its rotation ends, not when its growth ends.
    - New speakers enter neutral, and old and new art crossfade on two
      tracks.
    - Hidden dialogue survives temporary panels.
  - **Music.** The script's music repeat flag is honoured.
  - **Saves** are version 25 (upstream's 20 and 21); older saves keep their
    full-size box.
  - **Update checks.** Upstream's release check is included but switched off:
    this fork has no release repository (`app_info.UPDATE_REPOSITORY`), and
    upstream's releases are a different program.
- Merged upstream exp-runtime v0.4.1 (joshrmcdaniel/exp-runtime `6fb7191`; the
  project formerly named shs-runtime). The package is now `exp_runtime`, with
  SHS-only modules under `exp_runtime/shs/`; this fork's HD modules stay at the
  top level for now. The distribution is `shshd-runtime`; the app still opens
  directly into SHS (`--game cod` is reachable but Cause of Death is untested
  here), and the desktop executable keeps its "SHS Runtime" name.
- Saves stay `shs-runtime-save`, now version 23. Both projects numbered saves
  independently after the shared version 12. Version 23 adds upstream's
  background pan, Continue-tab expansion and word-grid tile effects. Earlier
  saves from this fork migrate; upstream `exp-runtime-save` files are not
  accepted (docs/RUNTIME.md).

### Added (from upstream, without an HD bundle unless noted)

- Speaker-side background panning (service 97 / `BackgroundPan`). With the HD
  app bundle, HD's own location pan still drives the frame.
- The supplied skin's Continue tab, the original pause menu artwork with its
  held-gear release-to-open and click/pause sounds (sounds also play over the
  HD pause menu), the looping menu theme (not over HD's main menu), Choice
  hints, episode-title languages, adding a music APK, ZIP/RAR episode archives
  (RAR needs libarchive; see tools/build_rar.py), and local survey receipts.
- iPhone SHS IPA libraries, now also from the free edition's IPA
  (`com.ea.shslite.row`, 1.4.2 build 1.4.3.53). Its assets pass the same
  checks as `com.ea.shs.row`. An SHS HD (iPad) IPA chosen together with the
  APK is recognized and imported as the APK's HD supplement, as before.
- RAR import works in source runs once `tools/build_rar.py` has built the
  pinned libarchive (3.8.9) into `build/rar/install`. Desktop builds bundle it
  when present and otherwise import EXP/ZIP only.

### Added (shshd-runtime)

- **Update check, against this fork's releases** (`1timewire1/shshd-runtime`).
  - In the HD menus the offer is an "Update Available" card with the game's
    own No / Yes buttons. It appears at the end of the launch's loading
    screen, before "Play with sound?" (the launch waits up to 2.5 s for the
    check), or later on the idle main menu if the answer comes late.
  - The offer reads "SHSHD Runtime x.y.z is available. Would you like to
    update? (Clicking Yes will close the game and open your browser)". Yes
    opens the release page and closes the game.
  - On iOS, which cannot update or quit itself, the offer only says an update
    is out and how to install it, with an OK that carries on.
- **Release downloads are named `shshd-runtime-<tag>-…`** (desktop archives and
  the unsigned iOS IPA), no longer upstream's `exp-runtime-<tag>-…`.
- **CI and packaging for this fork.**
  - `uv.lock` is regenerated for the shshd-runtime names; CI's
    `uv sync --locked` would have failed.
  - The wheel audit and install tests use the fork's names.
  - The iOS app's metadata, its simulator test's bundle id and the macOS bundle
    id are the fork's own.
  - The release workflow names the fork's downloads and never publishes to
    PyPI. Releases carry the desktop downloads and wheels. The iOS job runs
    but no longer gates or joins a release.

### Known issues

- **The iOS app does not work in this fork.** The tests pass and the simulator
  app builds, but it stops on launch with "No module named 'pygame'". The HD
  and CoD screens import pygame directly, while the iOS app draws through
  `exp_runtime.graphics` and embeds no pygame. Its backend also lacks several
  features those screens use: file fonts, blend-mode masks, `PixelArray`, some
  draw calls and `image.save`. Set aside after v1.0.0; see docs/IOS_APP.md.
  - `RELEASE.md` has v1.0.0 notes.
- **Commands and documentation name the fork.**
  - The app is `shshd-runtime` and the file tools `shshd-tool`. Upstream's
    `exp-runtime` / `exp-tool` and `shs` / `shs-tool` remain aliases.
  - README, AGENTS, MAINTAINERS and the docs describe SHSHD Runtime as a
    separate app, a fork of exp-runtime. They now name its own data folder,
    releases and wheels (GitHub releases, not PyPI).
  - They no longer claim the launcher reads the old SHS Runtime folders.
- **A Cause of Death-only install works.** SHS HD's football and word-grid
  screens are loaded only when SHS's package is installed.
  - General gains a **Check for Updates** switch on the main menu.
  - The About pages link **shshd-runtime** and **exp-runtime** to their
    repositories. Help pages may now hold any number of links, written
    `[label](url)` or as bare URLs.
  - SHS's About credit names exp-runtime, not the old shs-runtime.
  - The special thanks link each game's Discord server (the bare links at the
    bottom stay). A link of several words underlines as one.
- **Usage Sharing is hidden** in both games' Privacy Policy / EULA / Terms
  window. The runtime sends no usage data, so the switch only confused.
- **README** documents the SHS HD IPA's role, the import folder, Bulk Import
  and the store listing.
- **Episode info for Cause of Death.**
  - An "i" button on each episode opens a card with its title, airdate,
    original price and store description. On the tile grid it sits where
    SHS's SD mark goes; in the lists it sits beside the play / pause icon.
  - The data comes from 1.4.7's store listing (`mtxprods`, from a device
    backup), imported like the episode catalogue. It goes in `cod_episodes`,
    beside the IPAs, in a bulk archive, or through Add Episodes.
  - The library keeps every store product, including the chapters inside
    the Volume sets, for splitting those later. The file's own user record
    (device and account identifiers) is never kept.
  - The On Demand copy's text is preferred over the Now Airing one. A Volume
    set shows its set's text.
  - Volume One, never sold, shows the App Store listing's description, free.
  - Without a store listing, nothing changes.
  - On the tile grid the button takes the SD mark's style: its dark plate,
    with an "i" in a ring.
  - The format is documented in docs/COD_STORE.md.
- **The Now Airing Special follows the store.** It is now "Now Airing
  Special", in a category of its own after Premium Content, as 1.4.7's store
  listing files it. Before, it was first in Side Stories as "Now Airing
  Special: Just Another Day".
- **Bulk Import: both games from one .zip or .rar.**
  - The archive holds the `import` folder's layout, at its root or inside
    one folder.
  - **First boot** with nothing to import opens a Bulk Import page. Drag the
    archive onto it, or press Choose File. Back leads to the game chooser,
    which now has a Bulk Import button too.
  - **The import folder** may instead hold just the archive; it is imported
    at first boot as loose files are.
  - Only the game files are extracted, into a temporary folder beside the
    libraries that is removed afterwards. Before extracting a ZIP, the app
    checks there is room for it and its libraries.
  - A game that already has a library is left as it is, and a message says
    so.
  - With a library open, a dropped archive still adds episodes as before.
  - A first boot whose only library is Cause of Death's opens it, rather
    than SHS's setup screen.
- **The `import` folder sets up both games at first boot.**
  - Beside the SHS APK, HD IPA and fonts it now takes the Cause of Death IPA
    and a `cod_episodes` folder (EXPs and `cod_options.sav`; a device's whole
    Library/Caches folder works, since everything else there is skipped).
  - The IPAs are told apart by what they hold, not by file name.
  - The fonts go into each new library, and the CoD library gets the SHS HD
    IPA as its art source, as `add-hd-art` does.
  - Either game can be staged alone. If one game's import fails, the other is
    still kept, and the error is shown.
  - The desktop build's empty `import` folder gains `cod_episodes`.
- Names carry from episode to episode, as the original app's
  (`shs_options.sav` keeps one name table for the whole install).
  - A name you type or pick, or one a script stores, is saved with the
    library's `player.json` (`names`). Examples are the player (`$USR`), a
    series lead (`$ZOE`, `$Scott`, `$Travis`…), a familiar or `$DATE`.
  - Every later episode reads it there instead of falling back to its
    default. 231 episode files in the test library read these names.
  - Loading an older save keeps the shared names; any name only that save
    has joins them.
  - Service 113 now stores its name while no player name exists. That is
    Football Star's "John" before you type yours.
  - The look you pick in a portrait picker is not carried over: the
    original starts every picker on the first portrait.

- A Side Panels switch in the in-game Options screen, under the Sound FX
  slider and above the player's extras, does what Tab does. The panels are a
  native feature the device shows on rotation, so there is no native string;
  the label is this project's. Opening the panels widens the window to 4:3
  only when it is narrower than that. A window already 4:3 or wider has room
  for both 224-point panels beside the game at full height and keeps its size.
  Closing them no longer narrows the window back to 3:4.

- Cause of Death can link the SHS HD (iPad) IPA as an optional HD art source
  (`exp-tool add-hd-art`). Its dialogue then gets crisp vector text in CoD's
  own fonts and colours (black Trebuchet italic narration, Arial Rounded body,
  dark-red names) and HD box skins derived from SHS HD's, recoloured and
  verified against CoD's own art. The portrait ring, its disc, the choice
  timer's wedges, the Continue tab, the gear and bottom bar and the portrait
  picker's rings are HD too, and the bottom bar runs edge to edge across the
  3:4 frame with the gear flush left, as in SHS HD. Without the link CoD's art
  is as before.
  SHS HD's screens, strings and scripts never apply to CoD (docs/COD.md).
- `docs/COD_RELEASE_DATES.md`: Cause of Death's release dates, from the
  developers' own Facebook page (all 556 posts), cross-checked against the CoD
  wiki. Every chapter, side story, special and volume set has its On Demand and
  Now Airing dates (each chapter shipped in both stages), along with the
  release-schedule history and the gaps the page never announced.
- Cause of Death 1.4.7 (the free edition, `com.ea.causeofdeathfree`) imports
  alongside 1.3.4. Its resources are renumbered: string banks for five
  languages at 14–18, and 1.3.4's 14–999 five higher. The library reads them
  under the 1.3.4 ids, English only, so the existing CoD contracts apply
  unchanged (docs/COD.md).
- A **Choice Hints** On/Off switch in the HD Options screen, under the sound
  volume slider, in both the in-game pause menu and the main menu. It is saved
  with the other options. It shows exp-runtime's Choice hints on the HD choice
  panel for HD and standard episodes alike (a 153-episode HD/SD comparison
  agreed on 99.8% of choices). Time spent computing a preview is kept off the
  story clock, so it never shortens a timed choice's countdown.

### Fixed

- The screens shown before any game is imported (the game chooser and each
  game's setup) no longer cut off their text. Every label there was drawn at
  one large size; each now keeps its own. The setup screen's HD (iPad) IPA
  note is shown for SHS only.
- A fresh desktop build no longer reports "files staged but no base game"
  at first boot. The build's own empty `import` subfolders counted as a
  drop; now only game files do.
- Opening the side panels no longer freezes the app when the story path loops.
  Football Star's practice hub replays scenes: a later join repeats the hub's
  ids, so the recorded path continues from the hub again. With the current
  scene off that loop (a save from earlier in the story), Rewind's parent
  search walked the loop forever. `DTView.real_parent` and `real_child` now
  visit each node once, as `sweep_forward` already did. The tree file was
  fine.
- Cause of Death's dialogue text follows its own `SHSUIDialog`: narration is
  measured in its own font and wrapped at 220. It now breaks lines as the
  device does ("…You struggle to / open your eyes."), in a box at CoD's place,
  15 units lower in the free edition, which leaves room for its ad banner.
  Typed lines sit 4 units up and left of the text layer, step by whole points,
  and drop 2.4 units (photo-measured). With vector text it had used SHS HD's
  photo-fitted placement: text about 4 units right of the device's, and the
  narration box about 30 units left.
  The bottom bar's hints read "Touch the screen to continue", "Touch the best
  choice" and "Touch choice before time runs out", from CoD's own string
  indices (docs/COD.md).
- Cause of Death's portraits sit as its iPhone `SHSPortraitLayer` places them:
  flush on the ring's bottom edge, with no gap under the chin. The ring is
  clipped against the bubble with CoD's 10-point corners, in dialogue and in
  choices. They used to follow Android SHS's anchoring (docs/COD.md).
- Cause of Death's timed word quiz (service 71) runs on the iOS action menu
  its own code builds, the same pacing as SHS HD's (fly-off 0.5 s, fly-on
  0.7 s, a 0.1 s selection). It plays CoD's own answer sounds, 8003 and 8004,
  instead of SHS's 8001 and 8002. CoD's portrait selector (service 78) plays
  CoD's click, 8005, for both a swap and the confirm, instead of SHS sounds
  that CoD doesn't have (docs/COD.md).
- Cause of Death no longer stops when a timed action choice runs out. Most
  Volume bundles and Side Stories 18 have choices whose timeout picks no
  option (-1). CoD's menu then returns the never-written slot before its
  result table, which the runtime models as 0, so the script's "no answer"
  branch plays. It used to raise "Incremental choice timeout index is out of
  range" (docs/COD.md). Volume 2's number puzzle, whose timeout points past
  its options, returns that selection unmapped. It matches no answer, so the
  wrong-answer branch plays (an adaptation, to be checked on device).
- The episode explorer (`tree_explorer.py`) also lets timed choices run out.
  Side Stories 12's lone "Shoot!" can only be passed by holding fire, and an
  explorer that always answered never reached the rest of the story. It also
  plays the iOS quiz (SHS HD, CoD) frame by frame, tapping only while input
  is open; its one large tick used to leave that quiz unfinished.
- HD dialogue speaker names follow the iPad build's own title layout, decompiled
  from `SHSUIDialog::updateTitleBounds` / `animateTitleLayer`, `SHSTextLayer` and
  `CSFont`. That replaces Android's label history, per-name cases and the ink fit:
  - **Regions:** layout 17's normal or tall title region comes from the HD layout
    bank, with the tall one used when the name wraps beyond the normal height.
    Speaker type 1 nudges right 1 unit and type 2 left 2.
  - **Flags and offsets:** 0x1b/0x19/0x1a, with title line offsets {40, 10}
    points.
  - **Short names:** a name under 135 points shifts 15 points, which is half
    what the iPhone port's units imply.
  - **Vertical placement:** the line block is centered with cap-height lines
    16 points apart, each baseline one cap height below its line's top.
  Matched to the pixel against the iPad photos IMG_0070 (Adam) and IMG_0075
  (You).
- HD dialogue body text starts at the text node's x with HD's line offsets
  (80/70 units, ARR_TEXT_LINE_OFFSETS) instead of Android's bitmap 85/75 and a
  photo-fitted shift. It now matches IMG_0075's three lines.
- HD dialogue and choice portraits are composed as `SHSPortraitLayer` does
  (`drawLayer:inContext:`, decompiled): each sits in a 256x320-point layer whose
  bottom is the housing's, at its own size, centered with its bottom 2 points
  above the housing's edge. It is clipped by the 256x300 mask (resource 311,
  soft-edged as CoreGraphics clips) from 20 points down, and mirrored after the
  clip, so the mask is not mirrored. The Android 12-row crop and inner-disc
  anchor no longer apply in HD. Standard-episode portraits with no HD twin (1x
  art, e.g. As Time Goes By's Mr. Hotpants) are drawn at 2x like HD art. Before,
  HD's 256x300 mask was applied to the 1x art before enlarging it, so the clip
  was twice too large and the art ended above the disc. IMG_0070 and IMG_0075
  still match within a pixel.
- HD relationship icons share the portrait ring's center (they are
  sublayers of the same layer, `setStatusIconAnimated`); they sat 5 units high,
  visible against IMG_0070's skull.
- The HD Word Game draws a standard episode's 1x portrait at 2x, as the dialogue
  does. It used to be half size, mostly off the bottom edge.
- HD choice panels are laid out and drawn as `SHSWidgetMenu` / `SHSMenu` do
  (`hd_choice.py`, decompiled) instead of from photo fits:
  - **Header:** layout bank widgets 7/16/8 (portrait left/right/none), with the
    tall title region when the title wraps.
  - **Description:** widget 65, with ARR_LINE_OFFSETS_MENU around a portrait;
    a portrait's description is at least 136 points.
  - **Rows:** fixed 88-point table cells of enabled options with 24x12 label
    insets, (166,166,166) separators and setPortrait's row colors; only the 6-point
    side strips sit behind them.
  - **Footer:** widget 3, or 22 when timed.
  - **Placement:** the panel is centered at (1024 - total) / 2 with rows dropped
    past 964 points, and only the row table scrolls. A tall panel (As Time Goes
    By's "What quality is most important...") therefore fits as on the device.
  - **Portrait:** the housing's top is the panel's top, which fixes the 3-unit
    offset against IMG_0085. The ring is clipped by `clipPortraitHousing`.
  The light-mode photos IMG_0226, IMG_0227 and IMG_0222 match within a point,
  including every row separator.
- The HD choice timer is the native `SHSCircleTimerLayer`: resource 155's 16
  wedge frames over the timed footer's notch (box frame 9), centered at
  (385, footer top + 61). Each wedge holds full opacity until its sixteenth of
  the timeout, then drops to 0.8 and fades out, clockwise from twelve o'clock.
  This replaces the drawn 12-slice wheel.
- Pajama Hip's cap height (CSFont's line height) is its ascent, as CoreGraphics
  returns for that version-1 OS/2 table. Two-line choice titles were 10 points
  too tight, and one-line dialogue names 5 points high (IMG_0226/0227,
  IMG_0070/0075).
- With an HD bundle, the rapid-fire quiz (word game) is HD's own action menu:
  - **Panel:** the same SHSWidgetMenu panel as a choice. Its timed footer shows the
    score capsule.
  - **Footer:** the running man (resource 155 frames 28-32, 0.07 s each) runs over
    the circle timer. The score is drawn in white TrebuchetMS-Bold 50, and a
    "+1"/"-1" (green/red TrebuchetMS-Bold 32) fades in and out while rising
    30 points over 1 s.
  - **Pacing (engine):** a tap highlights its row for 0.1 s, then scores. The
    labels then fly off over 0.5 s, the new ones deal and fly on, and input
    returns 0.7 s later. The game ends once its time is out with no selection
    pending. Save format 24.
- HD choice rows draw the option text as SHSMenu's two half-alpha labels. They
  fly on when a choice appears (0.35 s per row, staggered; 0.15 s in the quiz)
  and, in the quiz, fly off after an answer. The settled color is the native
  theme color at 75% (IMG_0226 measures (92,140,227); ours (94,140,229)). The
  photo-fitted lightened option colors are no longer used there.
- HD flair notices ("Strength Up") follow `startLetterEffectAnimation`:
  - **Spacing:** each letter is placed separately, 3 points apart.
  - **Position:** the text is centered over the portrait housing and clamped to
    the screen, with its top at housing.y - 60 - cap/2 + 20.
  - **Timing:** the letters start when the portrait animation ends plus 0.25 s,
    0.12 s before the name, not when the line starts.
  The white outline was 2 points instead of 3 at the normal window size
  (half-stroke widths were rounded half-to-even). Matches IMG_0088 to a point
  vertically; the word is ~4% wider, from the Windows Trebuchet MS Italic file.
- HD stroked text (flair notices, Pajama Hip names, the quiz score) is drawn as
  CoreGraphics fill-and-stroke (`glyph_outline.py`):
  - **Outlines:** glyph outlines are read from the face's `glyf` table.
  - **Stroke:** each is filled and stroked at the font's width with mitered
    joins (limit 10), instead of a round dilation of the rendered glyph.
  - **Effect:** corners are sharp ("th"), counters stay open ("e", "g"), and
    outlines meet in flat edges (under "n").
  - **Stroke colors:** a font's own stroke can now differ from its fill, so the
    quiz score's 0.6-point stroke is gray (0xffb4b4b4) over the white rather
    than thickening it. Its stem now matches IMG_0293.
  - **Flair spacing:** a flair notice's space is 5 points wide (the letter loop
    gives zero-width letters 5), and the centering width counts its advance.
    Every letter of "Strength Up" now lands within half a point of IMG_0088.
- The HD faceplace wall is laid out from the decompiled `drawMessage` /
  `measureMessage*` instead of photo-fitted spacing (legacy/findings.md, "The
  wall's rows"):
  - **Rows:** each post and each continuation is a row of its own. A face post's
    group is made up to 56 points (by its heights, so a continuation's 3-point
    padding comes on top), and a "Tap here" link has no padding above it.
  - **Separators:** start at x 11, 2 points above the next row.
  - **Face:** centered at (43.5, row + 27.5); the portrait is clipped to its row.
  - **Picture frames:** drawn around a 2-point margin.
  - **Order:** a post's newest continuation sits directly under it.
  - **Check:** every separator in IMG_0299 and IMG_0245 lands on the photo's
    point.
- Faceplace body text keeps an original bug: the app sizes its Arial letters
  with Arial Rounded Bold's advances (`initFonts` builds the ArialMT advance
  table from the wrong CGFont). The wall and alert now draw Arial 14 at those
  advances instead of the earlier fitted "Arial 15.1", so lines wrap where the
  device's do ("Raven When you end" fits, "Wilson! We're coming" does not).
  Emoticons use `addCharImage`'s offset (-1, 6), bottom-left anchored, with a
  16-point advance.
- HD art for standard episodes reaches season bundles and backgrounds reused
  across stories (`tools/extend_hd_twins.py`, added to the existing twin
  store):
  - **Season bundles:** a season shipped as one HD file (A New Start Seasons 2
    and 3) pairs with each standalone episode found inside it by its script
    text. Portraits pair by name with the bundle intro's cast, including the
    shared-bank characters the HD app has no art for (Ben, Cameron).
  - **Costumes:** characters with more than one look in a season are left for
    a short hand review (`--review`, `--confirmed`). A confirmed line may name
    the HD episode that holds the look
    (`<episode> <base> = [<HD episode>] <base>`), and pairing stops at the
    first unused expression slot. The owner's review paired seven looks
    (35 pictures): every A New Start S2/S3 episode except 3_7 A Fallon
    Family Christmas (114/119) is now fully HD.
  - **Backgrounds:** a background correlating 0.98 or more with any HD one is
    taken as the same picture.
- `tools/build_hd_coverage.py` counted the app's shared-bank pictures and the
  unused expression slots against coverage. Shared-bank pictures the HD bundle
  or the twin store replaces now count as HD, and unused slots aren't counted.
  `--only` merges into the cache instead of replacing it.
- The HD picker's thumbnail pass now gets past the High School Story ad (it
  takes the "Play the Surviving High School episode!" option), so Game of
  Cones, Part 1 and The Conned Artist, Parts 1 and 2 show their title cards.
  Episodes once marked as having no title card are tried again once.
- The High School Story ad that opens Game of Cones, Part 1 and The Conned
  Artist, Parts 1 and 2 no longer leaves the episode stuck after "Go to the
  High School Story app!":
  - **Cause:** the script asks service 100 to open the App Store link (a no-op
    in the HD app, as in ours) and then ends.
  - **Now:** the choice comes back, and the app's "Exit Game?" confirmation
    offers the link's web page.
- Picking "Play the Surviving High School episode!" in that ad asks whether to
  skip these intros from now on. Yes sets **Skip ad intros**, also under
  Options → Cheats and in the HD Options page. With it on, a new game of those
  episodes starts at its title card: the ad's dialogue and choice are played
  through headlessly (`ad_intro.py`).
- An **Ask to skip mini-games** option (Options → Cheats, and the HD Options
  page), off by default:
  - **The prompt:** before each football game or word grid, a narrator-styled
    choice offers Win, Lose or Play. It shows football's half, side and
    starting score, or the grid's target, time and words.
  - **Win or Lose:** finishes the game with that result, as the Decision Tree
    explorer decides it.
  - **Play:** starts the game as usual.
- With the HD app bundle, the main menu's faded collage now fills the whole
  window around the game: beside the frame, above and below it in a tall
  window (the main menu included), and beyond the side panels. The empty dark
  blue margins are gone.
- `tools/export_art_catalog.py LIBRARY OUT` catalogues a library's character
  portraits and backgrounds as Markdown documents with full-resolution
  exports, all written outside the project:
  - **HD documents:** every HD picture, and whether a standard picture
    already resolves to it.
  - **Standard documents:** every standard picture with no HD counterpart.
  - **Leads for unmatched standard pictures:** portraits list HD portraits
    with the same name. Backgrounds list the same resource id in the same
    story's HD release, and the closest-looking unlinked HD background.
  - **Portrait names:** each portrait gets its character names from every
    episode's scripts.
  - **Expression slots:** a slot is listed only when it really holds a
    portrait. The app fills a character's unused slots with whatever follows
    its art in the file.
- HD choice panels now appear and close as the app's do (`SHSUIMenu`
  transitions, decompiled):
  - **Appearing:** the panel and its portrait fade in over 0.25 s while the
    labels fly on. The circle timer does not fade.
  - **Picking:** the picked row shows its pressed color for 0.1 s, the timer
    disappears, and the panel fades out over 0.25 s before the story moves on.
  - **Timing out:** the panel fades out the same way. So does the rapid-fire
    quiz when its time runs out, before the game ends.
  - Ordinary choices have no label fly-off natively (only the quiz does), so
    none was added.
- HD vector text draws letters whose ink starts left of the pen (Arial
  Rounded's "j" and "f") where CoreGraphics does. SDL_ttf starts the bitmap at
  the leftmost ink, which put them up to 1.5 points too far right: the "j" of
  "just" crowded the "u". Every HD text font is affected.
- The Decision Tree's Rewind and Fast Forward bars show their labels while
  warping is still locked (Football Season unfinished), even with nowhere to
  go, as the device does; a tap brings up the "Locked" notice. Both bars now
  have the native 1-point black line along the tree's side.
- HD body text no longer drops 4 units when the speaker's name wraps to the tall
  title (animateTextLayer ignores the title; IMG_0298, "Mrs. / Sworelin").
- Choice hints also read "Score Way Up!" as a gain and "Detective Score Down!"
  as a loss.
- 4_The_Great_Float_Caper no longer stops at its first loading screen
  ("uninitialized stack word 18"). A zero-argument service 91 reads the stack
  slot above the top. HD allocates that stack once with an unfilled
  `new short[0x400]` (CSKiwiEngine::init), so a slot never written this session
  now reads as 0 (the overlay shows without holding the script). The native
  value is unverified, but the story continues either way.
- Best_Party_Ever no longer stops at its "Creep Stealthily!" word grid, whose
  alphabet has no "e". Target words are kept even when they use letters their
  alphabet lacks: the native walk places a word's own letters, and the
  alphabet only fills empty cells (docs/MINIGAMES.md 5.2). This also restores
  the words this fork used to drop in 46_Dance_Dance_Revelation ("dinah") and
  67_Basketball_Woes ("clydes"). Such puzzles keep retrying normal placement
  instead of the alphabet-only fallback, which could never form them.

- Choice-hint previews are ephemeral: a previewed branch can no longer write
  Decision Tree saves (`tree_<serial>`, the shared tree file) to the library.

### Kept from this fork where the two disagree

- Service 9 non-survey uploads wait on HD's poll download (`download_poll`).
- Service 15 with an HD bundle reads HD's own title/text words. Services
  12/19/100 take HD's default case, and 101-120 are the Decision Tree and
  Faceplace (SHS only).
- Any negative background base keeps the scene background, and closing the
  panel keeps the background and its pan position.
## v0.6.1 (upstream exp-runtime; merged into shshd-runtime, see 1.0.2)

### Added

- Add Options → Cheats → Minigame skips. Before each football, word-grid or
  word-selection minigame, offer Skip with success, Skip with failure, or Play
  minigame while holding its timer. Keep skips available in the pause menu;
  save the Play decision for that game. Ordinary timed story choices are excluded.
  The prompt uses the Answer hints green/red rows for success/failure and a
  neutral Play row, including feedback while pressed.
- Show faint answers in empty CoD puzzle-entry fields when Cheats → Answer
  hints is enabled. Discover accepted spellings from isolated script previews;
  preserve defaults, typed text and explicit submission, and leave uncertain
  answers and ordinary name fields unhinted.

### Fixed

- Correct CoD's narration and score-notification colors: black narration and
  neutral/gray notices, with the original red/rose notice variants selected
  by dialogue theme. Preserve SHS's palette.
- Restore native IPA dialogue typography in both games: fixed-size character
  names in their original headers, italic emphasis with its own spacing and
  fine outline, and the original text colors. Keep substitute-font fitting and
  reflow older IPA checkpoints without replaying story commands.
- Restore the loading runner's original 70 ms frame timing for IPA imports;
  keep APK timing, the loading wait and saved progress intact.
- Keep every choice on screen without scrolling. Reposition tall quiz panels
  above the footer before reducing text; reflow oversized choices while
  preserving all answers, disabled states and timer space in both games.
- Preserve portrait-expression fades across consecutive lines and settle active
  layers when pausing IPA playback. Correct both iOS games' full-opacity flash
  and SHS IPA's pulse/fade timing; keep overlapping decorations independent.
- Deliver script vibration requests on iPhone using the original iOS system
  alert, with a persistent Vibration switch independent of Music and Sound.
  Drop inactive requests and never replay vibration from saves or choice hints.
- Recognize CoD's correct/wrong choice cues in optional hints, including
  Volume Two's death/restart branch. Preview across native pause/loading
  boundaries and local survey receipts without changing the live session.
- Restore ordinary choices' 250 ms input gate and IPA fade, including saved
  entrance progress and creator playtests that honor short timer expiries.
- Share native footer strings, font roles and anchors across story panels;
  restore Android's choice-heading spacing repairs without changing scripts.
- Decode sprite-atlas frames with distinct logical/stored sizes and their
  native transforms, separate from ImagePack's transform convention.
- Restore native portrait decorations for expressions 6–9, including each
  game's flash timing and layer order, without changing dialogue geometry.
- Fade CoD music changes and stops using the native durations; repeated
  requests cancel an outgoing fade or restart a finished cue. Host checkpoints
  retain the actual playhead and outgoing fade; iOS repeat changes keep the
  same playing audio object.
- Restore IPA pause/menu audio handoffs for both games: save story music and
  effects before their 1000/100 ms fades, wait for menu audio to stop, then
  resume the saved playheads. Background checkpoints retain active effects.
- Restore story-choice clicks and CoD's timed-word answer sounds. Preserve
  ordered sound requests when a choice immediately dispatches script cues.
- Restore CoD's scene blinds and black fades, including delayed callbacks,
  input locks, title-screen exceptions, menu-to-story entry and a separate
  saved random stream. Preserve SHS's nonvisual callback tick boundary.
- Keep random streams and speaker-font banks across episodes in the same
  application process, with explicit save loads restoring saved state.
- Preserve Android bitmap kerning history across story labels, including
  choices, word-game scores, messages, loading, name entry and the appearance
  picker. Follow native text-assignment order without changing state on redraw;
  choice-title measurements now affect subsequent speaker-font layout.
- Preserve suppressed Android relationship icons at their last visible poses,
  including interrupted effects and dialogue/scene handoffs. Keep the iOS
  games' explicit clearing behavior and Android's character-45 exception.
- Apply SHS background 1013's native 1% width correction around its pan center.
- Restore main-menu info/gear entrances and departures; add the recovered
  Android pause tint, iOS sepia capture, closing animation and submenu transitions.
  APK submenus zoom/slide over the departing main rows instead of waiting
  for them; the underlying strip completes its native departure afterward.
- Use alternate choice headers and signed text insets for right-side portraits;
  correct IPA name-entry cursor placement and appearance-picker pressed art.
- Animate SHS grid points flying from the selected tile into the score
  counter, and restore the Android reference's portrait-ring pulse.
- Dim grid highlights and selected tiles with the native round countdown;
  retain the shuffled start offsets and their gameplay random draws.
- Preserve native per-tile flip/pop/shine clocks, including delay-boundary
  behavior, and defer board generation until a shrinking board has left.
- Match fragment float32 arithmetic and depth-test intersecting grid faces.
- Restore football's home-touchdown stars and their 450 native random draws,
  retained target shadows and final-score sound staging. Restore iOS grid and
  football exit overlays while freezing completed minigame clocks.
  Save version 26 retains the new effects, bitmap/widget history, choice entrance and expression layers; older
  saves preserve their story and random state without inventing missing history.
- Keep CoD relationship effects usable when only the CoD component is installed.

The native presentation audit and remaining parity gaps are recorded in
[UI_FIDELITY.md](docs/UI_FIDELITY.md#2026-10-15-presentation-audit).

## v0.6.0 (upstream exp-runtime; merged into shshd-runtime, see 1.0.2)

### Added

- Add an optional desktop episode creator with a visual story graph, dialogue,
  timed choices, variables and conditional branches, undo/redo, editable
  projects and native EXP export for EXP Runtime and the original games.
- Add creator music/SFX controls, reusable characters and expressions,
  relationships/properties, arithmetic and conditional answers, text puzzles,
  title/presentation nodes, native minigame authoring and multiple scenes.
- Add translations, reversible authored EXP import, lossless original EXP block
  editing, autosave/recovery, graph editing/search/layout and a production-VM
  debugger. Preview can restart automatically after edits.
- Use native episode exits and the existing game menu/episode picker for
  creator endings. Preserve closing messages when opening earlier unreleased
  next-episode nodes.
- Build separate creator downloads for Windows, Linux, Apple Silicon and Intel
  macOS, include them in the release files, and expose an optional stdio MCP
  server for project editing, asset import, native export and debugging.
- Share open creator projects with MCP: models read unsaved desktop work and
  apply live transactions through the editor's undo/redo history. Recheck
  revisions to preserve concurrent edits, retain recovery copies, and guard
  saves against external file changes.
- Add atomic MCP edit batches, checkpoint undo, focused graph queries,
  per-node schemas, structured diagnostics and repeatable playtest scenarios.
  Browse image/audio metadata and previews, and capture screenshots through
  the shared player. Use consistent tool names and bounded, recoverable results.
- Export a separate replacement for an existing original-game episode slot,
  preserving its catalog IDs. Validate compiled scripts against the original
  SHS Android, SHS iOS and CoD iOS KiWi loaders/interpreters; full original-app
  playback remains unverified.
- Browse images from imported SHS/CoD libraries or embed custom PNG/JPEG
  images. Keep base-game references separate from portable episode assets.
  Automatically use the player's matching library in the desktop creator,
  preserving saved project selections. Preview with the shared player and
  temporary saves.
- Add the `exp-runtime-creator` component and `[creator]` extra, plus a
  headless authoring API and deterministic native EXP/metadata writers.
  Keep the editor and its optional Qt dependency out of player/iOS bundles.
- Import compact and multilingual free Cause of Death IPA layouts. Validate
  the actual asset banks instead of selecting a layout from the bundle ID;
  preserve existing compact-free libraries and keep each game's assets isolated.

### Changed

- Allow ASCII spaces in CoD text entry as a convenience on desktop and iOS,
  including typing, confirmation and saved drafts. This deliberately extends
  the original keyboard filter; the inspected puzzles have space-free solutions.

### Fixed

- Use space/apostrophe glyphs for undefined dialogue bytes `0x09`, `0x18` and
  `0x19` in both games. Preserve a font's own glyphs when present. This is a
  readability adaptation, not a claim of identical original rendering.
- Let CoD incremental choices expire with the observed `-1` and `1000`
  defaults as an explicit compatibility workaround for undefined native reads.
  Valid indices still map to option values; SHS and other invalid indices
  retain explicit errors and their pending calls.
- Match CoD's native text-entry capitalization: uppercase an initial lowercase
  letter and preserve the remaining input's case.

## v0.5.0 (upstream exp-runtime; merged into shshd-runtime, see above)

### Added

- Split EXP Runtime into formats, engine, player, SHS and CoD component wheels
  within one project and shared `exp_runtime` namespace. Pip extras select
  only the required source and dependencies; the player/desktop extras
  include both games by default. Existing source development commands and
  import paths remain supported.
- Add the public `exp_runtime.formats` API and `exp-tool inspect` / `extract`
  commands, usable without installing the engine, games or graphics packages.
- Document custom UI and EXP-tool integration, and add source/wheel audits
  and isolated pip installation checks for minimal and full installations.
- Publish all six Python distributions to PyPI from version-tag CI after
  package, desktop and iOS checks pass, using Trusted Publishing and verified
  build artifacts. Reject tags that differ from the common package version.

### Changed

- A bare Python package install now provides file tools. Use `[engine,shs]`
  or `[engine,cod]` for headless playback and `[player]` or `[desktop]` for
  the app. Game discovery, minigame state restoration and app builders support
  the component layout without changing library or save formats.

## v0.4.2 (upstream exp-runtime; merged into shshd-runtime, see above)

### Added

- Check for newer public releases once per launch on desktop and iOS, with a
  persistent **Options → Update checks** switch shared by both games. A newer
  release shows “Update available. Download here.” using the game's Yes/No
  menu skin; Yes opens its GitHub release page and No dismisses it for this
  launch. Checks run in the background, fail quietly offline, and wait for a
  menu before showing the prompt during play.

### Fixed

- Honor the script's music repeat flag on desktop and iOS. Repeating CoD
  story tracks keep playing; one-shot cues and the native CoD menu theme
  still finish normally. Pause/resume preserves the repeat setting.
- Restore the original iOS dialogue-box entrance for portrait speakers in
  both games: 120 ms from the portrait to a narrow strip, then 200 ms to full
  height. Keep the common layout and fixed-size border pieces. Save/load
  preserves an entrance in progress; older saves retain their full-size box.
- Complete the recovered dialogue lifecycle for SHS and CoD: grow narration
  from the retained portrait position, clip only the outer portrait frame at
  box completion, and use the native shake hold, scale and rotation timing.
  Early reveal taps settle the box/name while portrait animation continues.
- Restore neutral speaker entrances and delayed expression crossfades. Reuse
  speaker state across choices, and clear expression caches at native scene
  boundaries. Save version 21 preserves these states; older saves remain
  readable without replaying their current dialogue.
- Give iOS simulator installation its own five-minute timeout in CI, with
  progress output and diagnostics, so slow installs can finish after boot
  without consuming the app's verification time.
- Report the release version in macOS app metadata and direct Xcode builds,
  matching the runtime's Help/About version.

## v0.4.1

### Fixed

- Restore speaker-side background panning in SHS and CoD on desktop and iOS,
  using the native 250 ms movement and script-controlled automatic/fixed
  alignment (service 97). Preserve the current pan through pause and save/load;
  older saves remain readable without replaying dialogue.
- Include the unsigned iOS IPA and SHA-256 checksum in tagged GitHub Release
  downloads. Wait for all desktop builds and iOS verification before publishing;
  keep simulator reports in separate Actions artifacts.

## v0.4.0

### Fixed

- Fix Windows RAR decoder builds failing on unused POSIX regex detection or
  missing linkage to the system BCrypt library.
- Write portable iOS library paths and explicit IPA executable permissions,
  fixing their Windows-hosted packaging and launcher checks.
- Show the selected iOS simulator runtime and live boot progress, with up to
  ten minutes for CI cold boots and a separate app-verification deadline.
  Preserve console output, reports and simulator diagnostics on failure,
  and attempt cleanup even when simulator commands time out.
- Recognize classroom-quiz answer feedback in Choice hints, including Football
  Star's shuffled questions and finals. Correct answers turn green and wrong
  answers red without changing grades, timers, audio or saved state.
- Keep scene captions such as Football Star's “Before School” inside the
  badge, using the native 14-point Arial region for IPA fonts in both games.
  Substitute fonts fit the same region; Android bitmap labels retain their
  original layout rules.
- Restore the orange held gear, release-to-open behavior, 400 ms pause-menu
  expansion and original pause/menu click sounds in both games. Dragging off
  cancels the press; the entrance freezes story clocks and gates menu input.
- Highlight held menu rows and choices until release, canceling when dragged
  away or when the question changes. Preserve the Pause menu's side borders
  instead of stretching row backgrounds over them, in both games.
- Apply Choice hints to timed word quizzes and deferred rewards across short
  choice sequences, including Football Star's Beth conversation. Compare
  matching later answers without changing the live story or guessing scores.
- Restore solid word-grid tiles, rotating side/back faces, shine frames and
  shattering fragments followed by tile pops. Native fragment RNG draws and
  active effects survive save/load; older saves migrate without replaying play.
- Speed up iOS football by reusing sprite images and scaling them in the native
  renderer. Restore SHS's original You–Opp score strip and bitmap lettering.
  Game timing, scoring and target input remain unchanged.
- Batch word-grid tile projection in the iOS renderer and cache tile artwork,
  avoiding hundreds of image-strip commands per frame. Timed word choices
  also benefit from the shared scaling and text-baseline fixes.
- Keep glyph baselines aligned at half-pixel origins, fixing raised letters
  such as the “i” in Continue across dialogue and choices in both games.
- Restore the bottom “Touch the screen to continue” instruction in dialogue.
- Use the original Pause menu's artwork and Resume, Options, Help & About and
  Main Menu entries. Manual Save/Load is available in paused Options; timers
  remain paused while browsing those pages.
- Make iOS safe areas and letterboxing black, including the top and bottom
  margins around the game.
- Restore CoD's original menu click sound, respecting the Sound setting
  independently of Music.
- Play the original SHS and CoD main-menu themes on desktop and iOS. Menu
  music respects Music/focus settings and preserves the paused story stream.
- Restore the original dialogue Continue tab in both games, with supplied
  theme artwork and its 250 ms expansion after text finishes. Older saves
  migrate without replaying the story.
- Allow opaque files in the iOS Files picker so IPA/EXP/ZIP selection does
  not depend on a provider identifying their type before the first opening.
  The shared importer continues to validate the selected content.

### Added

- Optional **Options → Cheats → Choice hints** colors recognized near-term
  score/relationship gains green, losses or alternatives without a recognized
  gain red, and mixed effects amber. Unknown effects retain the normal style.
  The preview leaves the live story, timers, random state and saves untouched.
- Import RAR4/RAR5 episode collections on desktop and iOS, with nested EXPs,
  catalogs, duplicate detection and atomic publication. Password-protected and
  unsupported archive variants report an error.
- Show the runtime version and a clickable GitHub project link in Help/About,
  opened with the main menu's info icon.
- Import ZIP collections of EXP episodes on desktop and iOS, including nested
  folders and SHS/CoD catalogs. Episodes persist in the library without the
  source ZIP; repeated imports preserve existing episodes and saved progress.
- An iPhone/iPad app sharing the Python engine, importers, menus and game
  renderers with desktop. Native iOS drawing, fonts, audio, touch, keyboard
  and Files access support SHS/CoD libraries and existing save formats.
  Backgrounding pauses playback and checkpoints progress. The Xcode project
  supports device signing; CI produces an unsigned IPA and checksum for
  users to sign and install. See [iOS setup](docs/IOS_APP.md).

### Changed

- Replace More EA Games with **Switch Game**, preserving the original menu
  artwork, lettering and animation. Switching checkpoints the current story
  and opens the other installed game, or the chooser if it is not installed.

## v0.3.0

**Renamed from shs-runtime to exp-runtime**

### Fixed

- Implement SHS service 15's named dialogue, including its optional negative
  prefix and ignored extra arguments, using the shared dialogue renderer.
  Native defaults 14/21 now complete with zero. Existing saves stopped at
  these services resume without restarting the episode. Verified with both
  APK and IPA assets and original imported callers.
- CoD service 100 now follows the supplied native runtime's return-zero path,
  allowing promotional-link choices in What Happened to Colt, Part 2 and
  Dead Man Walking, Part 1 to continue. Existing saves stopped at these calls
  resume the actual remaining script; no browser or other app is opened.
- Read CoD's native `cod_options.sav` catalog so imported episodes use their
  original volume and category names. Folder imports, individual EXP imports
  and the episode picker now discover the selected game's catalog. The shared
  matching and update behavior also applies to SHS's `shs_options.sav` in
  existing and newly imported APK/IPA libraries.
- Preserve alternate filenames when identical EXPs are imported again in
  either game, allowing catalogs to match renamed copies. Existing content
  deduplication keeps one entry per EXP hash and preserves saved progress;
  different editions with the same title remain separate.
- Correct dialogue names and text placement with IPA fonts in both games,
  using their verified native wrapping, font metrics and normal/tall headers.
  Long names retain their original size and may straddle the box border.
  Body text stays in its own region; expanding the header no longer crowds
  the first line or adds body capacity. The shared renderer fits fallback
  glyphs/outlines to the selected header without character or scene overrides.
  Existing IPA saves retain progress and reflow the current page once.
- Correct CoD's normal dialogue to black text with dark-red speaker names,
  using its own native palette instead of SHS's blue. Theme colors remain
  separate from the shared layout.
- Share v0.1.3's SHS dialogue skin between SHS and CoD, across APK and IPA
  libraries, with each game's own artwork and native font rules. Android
  bitmap-font geometry/history and common narration/animation remain supported.
  Older IPA checkpoints reflow at their saved reading position without
  replaying the story; libraries do not need to be reimported.

### Added

- A kiwi fruit app logo, drawn as an SVG and shown in the game chooser and
  window icon. Desktop builds generate macOS and Windows app icons from it.
- Implement CoD's build/platform queries (service 70), including the supplied
  IPA's version string and the native store-unavailable result on desktop.
  Services 94/96 now follow CoD's native return-zero paths. Existing saves
  stopped at these calls resume without replaying previous story actions.
- Choose Surviving High School or Cause of Death in the launcher. Each game
  requires its own supplied assets and keeps a separate library and progress.
  **Options → Switch Game** checkpoints the current story before switching.
- Import a compatible CoD IPA, including its bundled Volume One EXP. CoD uses
  its own UI strings, fonts, relationship assets and nine music sources.
  Service 15 supports named dialogue; service 99 follows the offline no-ad
  continuation. Unverified services still stop explicitly; see [CoD support](docs/COD.md).

### Changed

- Rename the project/package to `exp-runtime` / `exp_runtime`, with
  `exp-runtime` and `exp-tool` commands. `shs` and `shs-tool` remain aliases.
- Organize game-specific code under `exp_runtime/shs/` and `exp_runtime/cod/`.
  The EXP reader, KiWi VM, common panels, saves and launcher remain shared.
- New libraries identify the game explicitly. Existing SHS APK/IPA libraries,
  launcher locations and saves remain supported without moving player files.
  Matching numeric resource IDs never resolve against the other game's assets.

## v0.2.0

### Added

- Choose English, French, Italian, German or Spanish episode titles in Options.
  The preference applies to episode lists, title sorting and desktop captions;
  search and episode selectors accept all supplied titles. Missing translations
  fall back to English. Story text keeps the supplied episode's language, and
  existing saves remain compatible. CLI lists accept `--title-language`.
- Import an SHS IPA through setup, drag-and-drop, or `shs-tool import --ipa`
  as an alternative to the Android APK, including its bundled episodes and
  Football Star. Import identifies SHS by its bundle identifier and validates
  required assets; version and build numbers are informational.
- IPA playback uses its original UI assets, including its timer wedges,
  name-entry panel and football graphics. System fonts use the installed
  original face when available, then the system default. Font rendering and
  missing-content limits are documented in [IPA support](docs/IPA.md). The
  inspected IPA omits ten music tracks the original app downloaded separately;
  scenes requesting these tracks remain silent with the IPA alone.
- Optionally supply an Android 1.0.9 APK to restore missing IPA music during
  import or later through **Add APK Music** / `shs-tool add-music`. IPA assets
  and original installed fonts keep priority. Existing IPA saves and live
  story progress are preserved; no server download is required.

## v0.1.3

### Added

- Episode surveys now show “Thanks for taking the survey!” locally and continue
  any remaining story, without sending responses to a server. Saves stopped at
  survey submission recover without repeating the questions.

### Fixed

- The HD "Continue" pill under a narrator dialogue box no longer spills past the box's own left edge and overlaps its corner for a very
  short line ("Except...", "SMASH!" in 7_5_WeddingSmashers.exp): a narrator box sizes tightly around its own text (`dialogue.py`'s
  `DialoguePage.page()`), so a one- or two-word line can be narrower than the pill itself. The pill now stays clamped to the box's own
  left edge in that case (still not confirmed against a real device photo of this specific short-line case, unlike the rest of the
  pill's measured position) -- and, since a narrator box's fixed x is already slightly negative by design, is now drawn on the same
  wider layer the box's own background uses instead of the narrower one it was on, which had been silently re-clipping it at its own
  edge even after the first fix.
- Script service 108 (`clearGlobalAccumulator`) now empties the counter it names (a character's relationship value or a global counter such as
  3100); it used to do nothing, so those values carried over. Football Star calls it nine times.
- Episodes that wait on the poll download (service 9, at the end of most episodes) show the app's "Loading / Please wait..." bar for a fixed
  second and then carry on, as the app does when the poll server does not answer; it used to skip past instantly. Mini-game and other loading
  screens are untouched.
- A save that cannot be loaded is set aside (as `.corrupt`) and the app's "Save file was corrupt ..." message shown at the menu, as the app does
  (which deletes it).
- Loading a game (Resume, F9 or a restored save) links the Decision Tree to the scene you were at again: Rewind shows its words and the
  scene is highlighted. Saves used to carry their own copy of the tree, so the scene they named was not in the tree on screen (and loading an
  old save replaced the tree you had built with the smaller one it held). Saves now keep only the scene's serial, as the app's do.
- Episodes that never turn the Decision Tree or faceplace panel on (every downloaded episode) show "not supported in this episode"
  again. The saved tree is library-wide, and the panel had treated any saved tree (or wall message) as enabling it, so the Football
  Star tree appeared beside other episodes; only the script's own enable call (`script_enable`, per episode) does now.
- A speaker name that wraps to two lines no longer lets the last line of dialogue duck under the portrait (seen in Magic School:
  Book 3's Beastmaster Kimuko); the body text was nudged up by an undocumented approximation that only made sense for a one-line name.
- A relationship badge on a left-housed speaker's own portrait (seen in Battle of the Schools: Girl, on the player's own first
  line) no longer clips off the screen's left edge; it was using the right-housing's slot positions regardless of which side the
  speaking portrait was actually on.
- HD art substitution for standard episodes (`hd_twins`) no longer risks pairing a standard picture with a different HD character
  who happens to share its numeric id (found in This is Spartan: the HD release folds one of three "Colt" ids away, shifting
  every id after it by one, so the old id-only matching would have shown "Jeeves"'s HD art on "Colt"'s line). Matching now also
  checks the two releases' own character names, and falls back to finding the same name elsewhere when the numbered id
  disagrees or is missing; rebuild an existing twin store with `tools/build_hd_twins.py` to pick this up.
- HD art substitution recognizes more genuine twins than before: a background reused under a different, unrelated id between
  releases (found in MTX: The Storm) no longer blocks a real match found elsewhere by content; two flat-colored transition
  frames (a fade to black or white) no longer register as a failed correlation check and go unpaired; and a portrait or
  background that grew unevenly rather than uniformly 2x (several found across the library) is no longer rejected once its
  identity is otherwise confirmed. A background recovered by content also required too little correlation, so an episode
  with more than one similar-looking shot (found in 4_8_Sectionals and 5_3_Paigeagainstthemachine) could leave a real
  match unrecovered as a false ambiguity; the floor is now well clear of a merely similar photo. Rebuild an existing twin
  store with `tools/build_hd_twins.py` to pick these up.
- Fixed a real bug in the built HD twin store, not just the review tool: an SD picture reused under a different identity
  by more than one story (found in 11_0_April_Fools, whose own "Monkey" costume shares its SD bytes with several other
  episodes' "Amanda") used to take whichever story's HD picture happened to build first (an accident of alphabetical
  episode order -- confirmed the store was serving Monkey's portrait for every standard episode's Amanda). The builder
  now ranks every story's match across the whole library and keeps the HD picture the most of them agree on. Rebuild an
  existing twin store with `tools/build_hd_twins.py` to pick this up.
- HD art substitution recognizes a character across releases even when one names them more fully than the other (found in
  Anger Management's own "Coach"/"Coach Kessler" and flex games' own "Judge"/"Judge Tigh"); this used to be treated as a
  disagreeing name (the same guard that catches a real identity swap like This is Spartan's Colt/Jeeves) and left unpaired.
  Also recognizes more real backgrounds than before: the sample walk that finds an episode's own art now runs longer,
  reaching a background (confirmed real content in This Friday Night) the previous, shorter walk never showed at all.
  Rebuild an existing twin store with `tools/build_hd_twins.py` to pick these up.
- The episode picker no longer shows some episodes twice. A vote pack's own HD and standard releases (MTX_Dr_Pepper_1
  through _5, Sam3, Sara3, Taylor3, Zoe3) were treated the same as two different candidates sharing a vote pack's generic
  title, which must never merge; and a same-episode retitling between releases (Getting Over Howard's own "Special:"
  prefix, The Storm Part 2's "Two" vs "2", The Floating Isle's fuller HD title) meant the two releases were never even
  compared, since the picker only ever compares episodes that already share an exact title. Both also mean HD art
  substitution now recognizes these episodes' own real HD releases instead of only ever giving them art borrowed from
  elsewhere in the library; rebuild an existing twin store with `tools/build_hd_twins.py` to pick this up.
- The HD end-of-episode card ("Want More Content?" / "Miss An Episode?") no longer shows a flat, undecorated background
  behind it where the real app shows the last scene's photo under a sepia tone. Three separate bugs combined to hide it:
  `Desktop.snapshot()` (also used to build the card's sepia backdrop) forced a real frame present (`pygame.display.flip()`)
  as a side effect of its own render, briefly flashing a live, un-sepia'd frame to the screen first; the episode's own
  teardown resets `panel.background_id` to -1 once it exits (confirmed in `test_episode_exit.py`), which left nothing for
  the generic background lookup to draw at all; and, once the background itself was showing again, `finished`/`episode_exit`
  still fell to this player's own placeholder UI for states with no native rendering (a dark title bar with the episode
  name, an "Episode complete" heading, Save/Load buttons) -- a real device never shows this, and this player only ever
  drew it here because the end card's snapshot is the sole caller that ever renders this state at all (live gameplay
  calls `return_to_menu()` the instant `episode_exited` is set, never `Desktop.render()`). `Desktop` now remembers the
  last real scene background it rendered and falls back to it once the panel's own id goes empty, the same as pausing
  mid-scene (whose `panel.background_id` is still valid) already could; and `finished`/`episode_exit` (when not a real
  error) now return a clean frame, the same early-return shape dialogue and choice screens already use, instead of
  reaching that placeholder bar.
- The HD end-of-episode "Episodes On Demand" button opened the tile-grid picker instead of the scrollable list view the
  main menu's own "Episodes On Demand" button opens; `leave_end_menu()` now takes the picker style the caller wants, and
  the end menu's window dispatch passes `'list'` for Episodes On Demand and `'tile'` for Now Airing, matching the main
  menu's own split.
- The Android-native episode list (`desktop_menu.py`) drew every category header orange; the owner's own iPad SD
  screenshots (the full list, not just one screen) confirm only "Mega Packs" is orange and every other category is blue.
  A prior pass already sampled both strips straight from the APK's own art (pack 16 frame 73 blue, frame 76 orange) and
  flagged this as a known gap without fixing it; the header now picks between them by comparing the section's title
  against the Mega Packs string, the same way the HD list view's own header already does.
- The HD Episodes On Demand list (`desktop_episode_list_hd.py`) drew every header blue, including its own Mega Packs
  row, despite already having the same orange/blue rule the fix above copied from it: `episode_index.build_rows()`
  title-cases every row's own label before storing it, but `PickerModel.mega_label` keeps the raw string it was
  built with, so the header's exact `==` between the two never matched. Now compares case-insensitively, the way
  `build_rows()`'s own sort key already has to.

### Changed

- The Decision Tree's automatic branches now follow the game state the way the app's do: each scene records what changed since the one before
  it (the gates of the app's `tree_nodes.txt`), the followed story rebuilds the state from those, and a branch takes the result its condition
  gives. Checked against the iPad's completed save: all 25 branches it could decide agree. A tree made before this has no state; rebuild it
  with `tools/explore_tree.py --reset`.
- Warping installs the scene's game state as the app does, and only scenes on the followed story (colored, not grayed) can be warped to.
- Warping starts locked, as on the iPad, until Football Season has been completed once (an existing `player.json` keeps its setting).
- The pause menus no longer list Save and Load (the app's has no such rows); F5 and F9 still quick-save and load.

### Added

- HD art for standard episodes (`tools/build_hd_twins.py --library DIR` gathers the HD release's version of the portraits and backgrounds
  a standard episode shares with a story that has both releases) is now on by default (`fill`): a picture with a twin is served as the
  twin, and every other picture of a standard episode is scaled 2x so a portrait that would otherwise show tiny inside an HD-sized
  circle fills it instead, softer than a real HD asset but no longer undersized. `off`/`twins` stay reachable only through `SHS_HD_ART`
  or a hand-edited `player.json`; there is no in-game toggle. On a story that has both releases, the standard episode with twins renders
  pixel-identically to the HD one. See `legacy/findings.md`.
- Fixed: HD art substitution only ever applied to an episode's own local pictures (resource ids 26000 and up); a picture from the app's
  shared asset bank (below 26000, e.g. a stock character reused across many episodes) never got its own twin or the 2x fill scale even
  when one existed, because the whole check was gated on the id range rather than on whether the picture was actually eligible. A
  verified same-app HD-native upgrade for a low id (a separate, older mechanism, `ContentLibrary.hd_asset`) still wins outright and is
  never run through the twin store on top of that, which would have scaled an already-HD picture a second time.
- `tools/build_hd_coverage.py --library DIR` measures how much of each standard episode's own art has an HD twin. With `hd_art` on, the
  HD picker's SD marker is now dropped for a standard episode whose coverage cache says every one of its pictures already has an HD
  twin (nothing about it still looks lower-resolution); an episode still missing some, or never measured, keeps the marker.
- The HD picker now dims the main-menu backdrop behind its rows, and captions each row with its catalog category in the otherwise-empty
  gutter above its tiles. Neither is measured against a reference photo (this player's own addition, like the SD marker itself).
- The main menu's Episodes On Demand button now opens a scrollable text list of episodes (`HdEpisodeList`) instead of the tile grid --
  a blue-bordered white card with a blue or orange category strip per group (orange only for Mega Packs, sampled from the base APK's
  own pack 16 frames 73/76) and alternating rows in blue text with a pale blue play/pause icon, colors sampled straight from the
  standard-edition app's own list screen (`desktop_menu.py`) and reproduced as flat vectors so nothing is soft at HD's size. Tap a
  header to fold or unfold its group (every group starts expanded); a tap elsewhere is a normal episode selection, reusing the tile
  grid's resume popup unchanged. Play/Resume still opens the tile grid (Now Airing now opens the chronological list described
  below instead). The card itself is one 248/255 translucent layer, same as `MenuRenderer`'s own `art.box(..., alpha=248)` for
  this exact screen, so the bare title area shows a faint bleed of what is behind it, same as the real thing; a row or header
  bar's own opaque fill on top of that reads solid, also matching. (`render_picker()` and `picker_event()` both called
  `ensure_picker()` with no style -- once per frame and once per input event respectively -- silently rebuilding
  the list back into the tile grid the moment either next ran; both now pass `self.picker_style` so the chosen
  view actually stays open.)
- The main menu's Now Airing button (and the end-of-episode card's own "Now Airing" entry) opens the same scrollable list as
  Episodes On Demand, but grouped by release year (earliest first) instead of by category -- a cross-check on the library's
  own completeness as much as a new way to browse it. The dates themselves are external research with no native source
  (GameFAQs' walkthrough changelog, Wikia, @SHSTeam's own tweets, cross-checked against a fan-made canonical episode order);
  see `docs/EPISODE_RELEASE_DATES.md` for the full sourcing and `src/shs_runtime/episode_dates.py` for the data itself. An
  episode whose own content already has a separately-dated individual release elsewhere (a season sold again later as one
  bundle, e.g. `A New Start 2: Howard's Return`) is left out of the year it would otherwise duplicate and shown in its own
  "Season Bundles" group instead; a bundle with no individual counterpart at all (`Season 1: A New Start`, `Troublemakers 3:
  Secrets Exposed`, `Battle of the Schools: Guy`/`Girl`) stays in its real year, since nothing else represents that content.
  The twelve character-specific "Vote Package" purchases get their own trailing group the same way, ahead of the bundles.
  An episode with no researched date at all (none currently) would fall into a trailing "Date Unknown" group rather than
  vanish from the list.
- Fixed two bad captions on the tile grid and both list views, which all three share one caption function
  (`episode_index.episode_label()`): `Homecoming_Taylor_2.exp` shipped titled just "Specials" -- its own file
  slot for what its three siblings correctly title "`<Name>` Medium Vote Package" -- read confusingly out of
  context in a flat list, and is now corrected to "Taylor Medium Vote Package" to match them; and `2: The
  Dance_Dilemma, Part 1`'s stray underscore now renders as the space it was clearly meant to be.
- Fixed the last row in both list views (Episodes On Demand and Now Airing) being cut off when scrolled all
  the way down: `HdEpisodeList.list_height()`, which the scroll-clamping math treats as the visible area,
  overstated it by 24px against the rect `draw()` actually clips rows to (the 2px gap under the title divider
  and the panel's own rounded-corner inset, both accounted for in the clip rect but not in `list_height()`).
  `draw()` now builds that clip rect's height from `list_height()` itself so the two can't drift apart again.
- Both list views now show a second, smaller and dulled-down line under each title (`PickerModel.subtitle()`,
  no native screen to sample): Now Airing shows the episode's own category and its researched airdate
  ("MEGA PACKS - Airdate: 11/09/2009"), since its own rows are grouped by year, not category; Episodes On
  Demand shows just the airdate ("Airdate: 11/09/2009"), leaving the category out since its own header above
  already names it. Rows grew from 58 to 72 points tall to fit the extra line.
- The HD pause menu's Help & About pages (`desktop_pause_hd.py`) can now have their text replaced per page
  (`help_text_overrides.py`'s `HELP_TEXT_OVERRIDES`), for a page whose native copy describes a service this
  runtime doesn't offer (paid weekly episodes, EA's own purchase/restore flow). Empty by default, so every page
  still shows the app's own original string-bank text until one is filled in; this player's own addition, with
  no native equivalent to preserve 1:1 against. Populated the Now Airing and About pages with the owner's own
  rewritten copy.
- A `https://` URL in a Help & About page's own body text (so far, only possible in override text -- a native
  page's body never carries a literal link) is now underlined and tappable, reusing the app's own native "Exit
  Game?" confirmation (menu 17) exactly the way the EULA/Privacy/Terms rows already do: tapping it stores the
  link and asks before leaving to open it in the browser. Used for the About page's new Discord invite link.
- Episode release dates (`episode_dates.py`) now prefer Wikia over GameFAQs on a conflict, the reverse of before:
  a direct contact from the original community confirmed the developers' only consistently-updated channel was
  a Facebook page (since deleted) that Wikia's own numbers were compiled from, and explained the small, mostly
  one-week gaps between the two sources as a real release-stage distinction (On Demand vs. Now Airing), not an
  error. 150 of 165 GameFAQs-sourced dates had a matching Wikia date and were superseded; the rest had no Wikia
  entry to match at all and are unchanged. See `docs/EPISODE_RELEASE_DATES.md` for the full reprocessing writeup.
  Populated the Episodes On Demand help page with the owner's own text, which also explains the SD badge and the
  automatic HD-art substitution shared with Play/Resume's tile grid. The About page now also states up front that
  this is an unofficial fan preservation project, not affiliated with or endorsed by Electronic Arts or
  Centerscore Inc.
- Tapping a faceplace wall link now goes through the same "Exit Game?" confirmation (menu 17) as the About page's
  Discord link and the main menu's own EULA/Privacy/Terms rows, instead of opening the browser immediately --
  this player's own addition, since the wall's native link-opening (`SHSFSMessageContentView touchesEnded:`) has
  no confirmation at all. Falls back to opening directly when no HD bundle is imported (no resource 17 to read),
  matching the base app's own behavior in that case.
- A player who owns Arial Rounded MT Bold but hasn't (or can't) install it system-wide can now drop the font
  file into their own library's `fonts/` folder instead (`vector_text.py`'s `system_font_path`), named after one
  of its own family candidates (e.g. `ArialRoundedMTBold.ttf`; case doesn't matter). Checked ahead of the OS's
  installed fonts and behind an explicit `SHS_*_FONT` environment override, the same "a file in the player's own
  library" convention the HD twin store already uses.

### Added

- A pre-configured "drop your files here before first boot" folder, alongside the app's own existing manual
  browse/drag-and-drop import rather than replacing it: an `import` folder shipped as a sibling of `_internal`
  in the distributed build (or `SHS_IMPORT_DIR`, for a source checkout) can hold the base APK, the HD ipa, any
  number of font files for the player's own `fonts/` folder (`vector_text.py`), and two episode folders
  (`shs_episodes`, `shshd_episodes`) -- each accepting files directly inside them or organized into further
  subfolders, flattened into one set at import time the same way a folder already dropped onto the app's own
  browse screen does. Checked once on startup when no library exists yet; an absent or empty folder is not an
  error (most players never touch it), but files staged with no `.apk` among them is, so an incomplete drop
  doesn't fail silently. See `staged_import.py`. `tools/build_desktop.py` now also creates the `import` folder
  itself, empty, with its `shs_episodes`/`shshd_episodes` subfolders already in place in the distributed
  Windows/Linux build, so a player has an obvious spot to drag files into rather than needing to create it by
  hand (macOS's `.app` bundle has no matching sibling-of-`_internal` location, so it's skipped there).
- The About page's "Version: ~276~" line now reports shshd-runtime's own release (`desktop_pause_hd.py`'s
  `VERSION`) instead of the native app's own build number (1.4.38) that token originally stood for -- the only
  place it appears at all (checked against a real HD string bank) is the About page, and only this project's own
  override of it is ever shown, so there's no other native text this could affect. One constant to edit on a
  release, not the whole About body; `pyproject.toml`'s own version now starts matching it too. First release:
  **1.0.0** -- substantial, broad functionality (real HD rendering, the Decision Tree, faceplace wall, a staged
  import pipeline, extensive performance work) well past the 0.1.x the upstream project this forked from is
  still at, even without the formal API-stability guarantees a 1.0 traditionally implies for a library.

### Fixed

- The setup and "Importing content" screens (anything shown before a library exists yet, `desktop_menu.py`)
  rendered visibly blurrier text than the rest of the app: a fallback to pygame's own crude built-in font
  instead of a real installed face. Now uses the same OS-font search (`vector_text.py`'s `system_font_path`)
  every other screen already relies on, and renders each line at 3x size before downscaling it to the exact
  footprint the normal size would have produced, so the antialiasing survives this screen's own ~1.6x upscale
  to the window far better. See `legacy/findings.md` for why this screen is softer than the rest of the app to
  begin with, and what a full fix would take.
- Trying to warp the Decision Tree before Football Season unlocks it (`touchesEnded:` behavior) printed the
  native "Locked" message (string 271) as a bottom-bar toast instead of the real modal window the app uses for
  it (menu 28 -- title 127, an orange OK button, pausing input behind it until dismissed), the same native
  menu-engine mechanism the faceplace wall's own "Exit Game?" confirmation already draws. `Desktop`'s wall-only
  `wall_menu_data`/`wall_windows`/`wall_stack`/`wall_pressed` are now the shared `notice_data`/`notice_windows`/
  `notice_stack`/`notice_pressed` both features queue onto, so the lock opens the real window instead; the toast
  remains only as a fallback with no HD bundle imported (no resource 17 to read menu 28 from, same as the wall).
- The HD football minigame's coach portrait, sliding in over the "Offensive/Defensive Plays" instructions panel,
  rested far short of the frame's own right edge instead of flush against it: `football_layout.py`'s
  `help_motion()` computes everything in its own native 320-wide SD coordinates (its own module docstring says
  so), including the coach's resting position (`320 - coach_width`), but the HD renderer's frame is 768 wide --
  a different, independently-measured image, not an SD one scaled up -- and was using that SD-space x directly
  as an HD pixel position. `help_motion()` now takes the resting edge as a `frame_width` parameter (default 320,
  unchanged for the standard renderer); the HD renderer passes its own frame's width.
- The timed rapid-fire quiz (`session.engine.word_game`, e.g. "Get Snacks," "Concentrate!," "Bonfire!") never
  showed its own category banner ("Snacks!" in the decorative title font above the box) -- `engine.py` always
  supplied an empty title for it, on the strength of an earlier, unverified comment claiming the native app
  deliberately discards this argument. Statically decoding real `host_call(71, ...)` sites in an imported
  episode's own compiled bytecode (Football_Star.exp has a dozen; "Get Snacks" is one of them) showed the
  discarded argument is a real, populated string every time -- `'Snacks!'`, `'Concentrate!'`, `'Bonfire!'`,
  one per quiz topic -- not blank at all. No new rendering code was needed: `ChoiceLayout.page()` already lays
  a title out at the portrait-adjacent banner position in the right decorative font for every choice type,
  title included, and `desktop_choice.py` already draws it unconditionally; a word_game choice just never had
  one to draw. See `legacy/findings.md`.
- A long two-word speaker name not already hand-measured into `speaker_names.py`'s own named branches (unlike
  `"Howard's Mom"`, `'French Teacher'`, ...) could render on one line in a dialogue box sized for two, floating
  above the box instead of attached to it, with the box left empty where the (unwrapped) name should have
  wrapped into it ("Mrs. Sworelin," a teacher who isn't one of the specifically-measured names). The generic
  fallback branches for this case (`elif state.lines < 2:`, `elif len(text) < 19:`) compute a box width sized
  for padding, not for actually constraining the word-wrap, and for some names that padded width ends up wider
  than the name's own natural (unwrapped) width -- so it never wraps. Both branches now clamp the wrap width to
  strictly less than the natural width whenever the name was already measured as not fitting one line (`large`),
  guaranteeing `layout_label`'s own word-wrap actually breaks it, without touching the already-correct
  hand-measured named branches or the fixed-width "very long name" fallback. See `legacy/findings.md`.

### Performance

- Fixed the football and word-grid minigames (and, to a lesser extent, every other HD screen) spending most of
  each frame re-reading and re-`zlib`-decompressing HD app bundle resources from the imported ipa's own zip
  archive: `ContentLibrary.hd_raw_resource()`/`hd_asset()` had no cache at all, so an `available()` gate
  re-evaluated every rendered frame (`HdFootballRenderer.available()`, `HdWordRenderer.available()`, ...) paid a
  fresh zip read for every resource it checked, every single frame, even though the ipa's own content never
  changes mid-session. Profiled live against a real HD bundle: football gameplay dropped from 4.22s to 0.78s
  over the same 90 frames (~47ms/frame to ~9ms/frame, roughly 5.4x).
- Fixed `Desktop.render()`'s renderer selection building one dict literal out of every action type's own value
  (word grid, football, character picker, loading, message panel, presentation, text input) and then indexing
  into it by the actual action's name -- Python evaluates every value in a dict literal up front, so selecting
  one action's renderer still ran every *other* action's own `available()` check first, multiplying the cost
  above by roughly the number of branches. Rewritten as a dict of callables, evaluated only for the selected key.
- Fixed `LayoutBank.rectangle()` (`ui_assets.py`) -- the single function every native UI layout computation goes
  through (dialogue, choice, menu, message, title, input) -- re-walking its node tree from scratch on every call,
  even for a node id it had already answered the frame before. Now cached per `(bank, layout_id, node_id, rect)`,
  since a parsed layout bank is immutable and the same question always has the same answer. Measured live in
  ordinary dialogue (holding one line, portrait steady, no transition): ~13.8ms to ~6.9ms per frame, roughly 2x,
  with the relationship-icon placement that originally surfaced this (~13 full tree walks every single frame)
  no longer showing up in a profile at all. `android_asset()` got the same read-caching fix as `hd_raw_resource()`
  above, for the same reason.
- The game saves itself the way the app does: every 60 seconds of play, and once when the window loses focus (as well as on Main Menu and
  when closing), so a crash costs at most a minute.
- The faceplace wall scrolls: the mouse wheel or a drag moves it, it stops at both ends (no bounce), a new post scrolls it back to the
  newest, and a scroll indicator shows for a moment. Tapping a linked post ("Tap here to get ...") opens its link in the browser.
- Braces and `>` in posts are the app's emoticons (a frown, a heart, a smile) on the wall and the alert; a continuation with a picture
  draws it framed; the alert plays its sound (`0x1f52`) once it has slid on.
- Warping keeps the side panels open (the tree scrolls to the scene you warped to).
- The Decision Tree is drawn the way the iOS app draws it, from its decompiled node classes: rows, branch offsets and stubs where each
  node's shape puts them, forks spaced by how wide each branch is and rejoining below, exit labels with their white boxes, outlines
  and the yellow path / black story / gray off-path colors. The scene you are at is outlined in yellow, icons off the story you followed
  are grayed, and Rewind / Fast Forward show their words only when there is a scene to go to (blank and inert at the first or last scene).
  Fixed a story tree that stacked scenes at one spot after replays that met a repeated join.
- The Decision Tree zooms with the mouse wheel (about the pointer; Shift+wheel or a drag scrolls, the middle button fits the tree
  to the panel again).
- `tools/stage_tree_save.py` copies an iOS save folder and replaces the copy's `tree_nodes.txt` (the app's own text form of the
  tree, now readable and writable in `shs_runtime.native_tree`) with a simulated tree, after checking it against what the app's
  loader accepts (a file it rejects makes the app delete the game's main save).
- The Decision Tree labels each branch you have taken with its exit label ("Sports", "Girls", "TV") beside a yellow stub, keeps the
  labels of earlier playthroughs on the gray stubs of the other results, and no longer stacks a fork's branches on one lane.
  Long trees scroll (mouse wheel, or drag) and centre on the current scene when the panel opens; they zoom out only to a readable size.
- `tools/explore_tree.py --library <dir>` plays the built-in Football Star (or `--episode`) through again and again, taking every
  choice and football / word-game / grid-game outcome across the runs, so the tree and every scene's warp save fill in. Add `--reset`
  to start from an empty tree.
- The Decision Tree's warp feature works: open the side panels (Tab), tap any scene on the tree to jump back to it, or use
  Rewind / Fast Forward to step to the scene before or after the current one. Every scene's starting point is saved when the
  story first reaches it (`dtsaves/` in the library), your names, `$USR` and the tree itself are kept, the message wall is
  emptied and the game fades in from black. The feature starts unlocked (`warp_unlocked` in `player.json`; locked, a tap shows
  "Please complete Football Season episode to unlock this feature."). Trees recorded before this version only become warpable
  as their scenes are played again, and a scene that follows a plain node now continues in slot 0 as the app does.
- Relationship-icon rings now disappear after their 0.5 s pop-in (only the icons stay), the portrait ring is complete until the
  dialogue box has finished growing, and it is clipped against the box 3 units closer, so it crosses the box's colored border line like
  the iOS app. Football Star uses the iOS HD bundle's scripts (Faceplace and Decision Tree support) when an HD bundle is imported, and
  the main menu plays its music (once, as the app does) when you arrive and when you return from an episode.
- The launch and main menu are now the iOS HD ones when an HD bundle is imported: the EA loading screen, "Play with sound?", the
  EA flash, and the main menu with its photo / ribbon / title entrance and sliding buttons (positions and timings decompiled and fitted
  to your photos). Help & About (with Push Notifications and the legal page), Options (light-mode switches and sliders, the same as
  the in-game ones; volumes now persist and start at 50), the legal / usage-sharing windows and "Delete Saved Game?" come from the
  app's own menu data. Finishing an episode shows "Want More Content?" (Football Season) or "Miss An Episode?" over the sepia last frame.
  Wider windows show the faded collage beside the frame. More EA Games reports a connection error, as the app does offline.
- The episode picker is now the iOS HD one when an HD bundle is imported: rows of preview tiles (one row per catalog category,
  HD's `shs_options.sav` first, Android's optional) over the main-menu photo, sideways and vertical scrolling, and a resume
  popup with the preview and your saved game's screenshot. Episodes that exist in both releases show once, as HD; standard-
  only episodes carry a small "SD" tag. Missing previews are rendered from each episode's title card while a library is set
  up (or first opened), and saved games get a screenshot when you leave the episode.
- HD message panels ("Instructions", "The End") drawn like the iOS app, checked against photos; the continue pill's label
  is TrebuchetMS Bold as in the app. With an HD bundle, build queries use HD's answers, so Football Star's ending shows the
  app's "tune-in each week" text. Relationship icons keep their ring for the whole line and sit above the portrait art; lost
  icons circle before falling. Story-tree joins merge by script position. Service 38's icons show on the next text change.
- Music crossfades: a different cue fades the playing one out over 1 s before starting. The story-tree panel now merges join
  nodes, keeps one branch under choice / game nodes like the app, and only waits for results on the node types that do.
  Save format is now version 19.
- Scene transitions between story elements (blinds or fade to black, queued by script service 16) now run like the iOS app,
  with input off while they play.
- HD relationship icons fly in on arcs with the ring effect and fall when lost; HD dialogue shakes (service 89) use the
  decoded keyframes; the scene label slides back out when dismissed; music honors its loop flag.
- Every script service the HD binary implements now has a handler (about 25 that no shipped episode calls: string formatting,
  entity name copies, int arrays, weighted random, music pause, hide loading bar, more story-tree calls). Save format is now
  version 18.
- HD portraits change expression like the iOS app: a portrait starts in the expression the character last showed (neutral
  for a new speaker) and fades to the line's own a second in, with the angry starburst and the yellow / blue / white
  emotion balls for expressions 6-9. Save format is now version 17.
- The gear's touch area matches the icon (its left part in the side margin and its top rim did nothing before).
- Script services: yields 111 / 112 (story-tree branch and join nodes), 15 (titled dialogue), 9 (download poll) and the
  ids the native dispatcher ignores (14, 21, 100, ...) no longer stop an episode; Football Star now plays through to
  its exit in a scripted run.
- HD story scenes pan the background with the speaker like the iOS app (left-hand speaker: image flush
  left, right-hand: flush right, narration keeps the last side; 0.25 s move), and script yield 97
  (`setLocationPan`) pins the side. Save format is now version 16.
- Merged upstream `shs-runtime` v0.1.2 (commits `2cf78b8f`..`01b73c30`, on top
  of the `d01bf1a7` this fork started from):
  - Android's randomized choice order (service 4 with a shuffle argument):
    choices keep their script return values and saved random state, and saves
    stopped there resume without replaying earlier progress.
  - The name-entry screen (services 17/40): native APK layouts, bitmap fonts,
    cursor and rejection alert, keyboard rules, and drafts that survive
    save/load ([NAME_INPUT.md](docs/NAME_INPUT.md)). Drawn at story density
    through the same window-resolution layer as dialogue and choices.
  - The Android timed-choice panel (layout 22, assets 708/709), used when no
    HD app bundle is imported (an episode that never shipped on HD); with one,
    the HD wheel below is kept and the box keeps its ordinary footer.
  - Service 91 with zero arguments (the APK-bundled New Girl episode) and
    exact-zero choice expiry, which now happens strictly below zero.
- HD scene label, title / week cards and character selector, rebuilt from the decompiled native code: the label is
  ArialMT at HD density with the native slide (0.5 s delay, 0.6 s bounce) and wraps in its region; the title card is
  full-frame with the native wipe / fade timing and HD's image fonts; the selector is a full-width panel with HD-sharp
  portraits and the button where HD puts it.
- Fixes from the first live HD run: translucent dialogue bubbles, HD's narrator box size and position, the pressed
  state of odd choice rows, faceplace promo continuations (one post and alert instead of two), an HD loading screen
  and scene label, the trademark sign on the About page, and a large frame-time cut (a cached bundle lookup).
  Saves are version 15; older saves still load.
- The story-tree and faceplace panels now honor the script's own enable calls (services 101 and 114), so HD's
  bundled Football Star shows its (initially empty) faceplace wall instead of "not supported in this episode".
  Saves are version 14; older saves still load.
- HD choice panels follow the light-mode photos: lighter option labels, tinted alternate rows (blue and gold
  themes photographed), corrected header/row spacing and box position, and HD's timer wheel. The pause menu's
  rows now alternate lavender-gray and pink as photographed.
- HD pause menu. The in-game gear menu now matches the HD app: the scene dimmed sepia with the Pause card
  (Resume, Options, Help & About, Main Menu), the real Options (music and sound switches, volume sliders that
  work) and Help & About text pages (Introduction, Controls, Now Airing, Episodes On Demand, Network, About).
  Save (F5) and Load (F9) rows are kept as host extras; Escape steps back one screen.
- HD word game. With the HD app bundle imported, the word game is drawn in the full 768 x 1024 frame with
  HD's own art: real 3D letter cubes (selection, hint pulses, flips, pop-in), the scene background with haze and
  clouds, the portraits in their rings, the question and keyword text, tutorial popups, banners, the flying "+N"
  score with the counting digits, and the shard bursts, checked against photos of the real game. Input uses the
  projected cells. Game rules are unchanged; a found word now also records its cells for the effects.
- HD football. With the HD app bundle imported, the football minigame is drawn with HD's own art in the
  768 x 1024 frame: the scrolling turf and yard lines, scoreboard, the 3 x 3 play grid with yardage numbers,
  help panel and coach, countdown, down/time banners (including the spinning ones) and the touchdown stars,
  checked against photos of the real game. Game rules are unchanged.
- HD side panels. The Tab panels now use HD's own art: the story tree with the
  real node icons (colored on the current lineage, gray elsewhere), yellow path
  lines, the "Rewind" / "Fast Forward" bars and dark dividers, and the faceplace
  wall with faces, the sender's name and a rule under each message. An episode
  with no story tree or wall (or the main menu's own landscape view) gets HD's
  "not supported in this episode" state: the faded school collage with the
  original message, matched to the real screen. The collage is read from the
  imported app bundle (resource 10, an Apple-format PNG that `cgbi.py` decodes).
- HD name-entry screen. With an HD app bundle imported the panel is HD's own
  layout 46 (its translucent frames, Pajama Hip typed name and bar cursor,
  centered by the prompt's height), matched to a photo of the real screen to
  about a pixel, with the HD bottom bar and gear under it.
- HD faceplace alert. The card that slides in at the top right when a
  faceplace message arrives is now drawn from HD's own frames (header with
  "faceplace alert", rounded body, the sender's face in its ring and disc) at
  native pixels, cut by the screen's edge as on the device; it slides in over
  0.2 s.
- HD vector text. With an HD app bundle imported, story text is drawn from real
  vector fonts instead of the Android bitmap atlases, the way the HD build does
  (`SHSEngine::initFonts`): every font's size is exactly twice the number in
  its Android name, glyph advances come from the font with no kerning, and
  Pajama Hip titles are the TrueType face inside the bundle, filled per theme
  with a white outline. Layout code is unchanged, so wrapping, indents and
  vertical placement stay native while glyph shapes and widths match HD (the
  Android "Arial Rounded" atlases were generated from a generic Java font, so
  their widths never matched). Fonts are found on the player's machine, never
  bundled: Arial Rounded MT Bold when installed (macOS, Office), otherwise
  Arial Bold / Liberation Sans Bold, with `SHS_ARIAL_ROUNDED_FONT` and
  `SHS_VECTOR_TEXT=0` overrides. See [UI_FIDELITY.md](docs/UI_FIDELITY.md#hd-vector-text).
- HD's real frame geometry. HD lays its UI out in a 384x512-unit frame (an iPad's
  768x1024 points at half size): the 320x480 column sits in it 32 units from each
  side, 5.5 units above the bottom, at ~3.9 px per unit at 1500x2000 (this build
  fitted the column to the window height at 4.17, which is why HD's boxes measured
  ~6% narrower), the background fills the whole frame (offset 48 units right and
  20.5 up from its Android focal point, matched against two HD photos), and the
  bottom bar and gear run to the frame's edges. With it, the HD dialogue and
  choice screenshots line up with ours to within a few pixels at 1500x2000.
- The bottom bar and settings gear are HD's own 2x art (resource 155 frames 55/56
  for the bar, 58 for the gear at 0.915 of its nominal size, 59 pressed), drawn
  edge to edge and flush in the bottom-left corner on every screen that has them
  (dialogue, choices, the word grid, football, the character picker, message
  panels and title screens); Android's frames 47/49 are the fallback. The menu
  button's hit area follows the gear out of the column.
- The Strength Up notice follows HD's letter effect (read from
  `SHSUIDialog::startLetterEffectAnimation`): letters start 50 ms apart, rise from
  3 cap heights below while fading in over 200 ms, hold, then leave upward while
  fading out over the last 150 ms, all ending together at (n-1)*50+1550 ms. It is
  drawn in red Trebuchet Italic (size 20 units, `0xf0513c`) with a same-color
  thickening stroke and a 9/40 white outline, as in HD.
- The Continue pill expands: its height scales from ~0 to full over 250 ms once
  the text has settled (`GameModel::expandContinue`).
- Timed choices in HD have a 33-unit footer under the last row and option lines
  17.5 units apart (rows stay 44), and the wheel is ~22% of the box width.
- HD's real dialogue portrait housing, decoded from the binary
  (`SHSPortraitLayer.drawInContext`): the outer ring is HD frame 46 (a crisp 256 px
  ring-and-fill, not the stretched Android frame), clipped against the dialogue
  bubble so it never draws inside the box; the inner disc is a vector-filled circle
  in the theme's exact colors (pale blue / pink / gray) instead of Android's frames.
  It reaches into the frame's side margins, so dialogue and choices now draw on a
  canvas as wide as the whole 384-unit frame. The character picker uses HD's
  selection rings (frames 46/47/48). The HD layout bank turned out to be resource
  16 (and the strings 15), not the "undeciphered" 13/14; see
  [findings](../legacy/findings.md).
- The iOS HD build's own name-entry rules, read from its `SHSUITextEntry`
  (see [NAME_INPUT.md](docs/NAME_INPUT.md#ios-hd-build)): the first letter is
  capitalized, later letters keep their case, and there is no 16-character
  cap. Applied whenever an HD app bundle is imported.

- Read the iOS HD build's version-19 `shs_options.sav` episode catalog. That
  envelope differs from Android versions 16-18 (u16 entry count, no separate
  current-episode slot, one extra per-entry alias string, fixed trailer); see
  [Version 19](docs/EPISODE_CATALOG.md#version-19-ios-hd-build). Verified
  end-to-end against one real HD file (195 entries, 25 categories).
- Implemented the iOS HD build's DTView/Faceplace syscall cluster (services
  101-120, native cases `0x65`-`0x78`), verified from raw disassembly of the
  HD binary's own dispatcher rather than its unreliable decompiler output;
  see [iOS HD-build-only services](docs/ENGINE_ABI.md#6-ios-hd-build-only-services-faceplace--dt-view).
  Unblocks the HD build's native Football Star, which now runs cleanly
  through its entire story opening (278 dialogue lines) with no unhandled
  services. Confirmed this cluster is also the real mechanism behind a
  long-standing avatar-picker gap from earlier KiWi-bytecode-only research,
  recovering its actual 5 portrait ids live.
- DTView (a persistent decision-tree/progression outline) and Faceplace (an
  ordered, timestamped social-wall message feed) now capture real content
  instead of safely discarding it: `DTView`/`FaceplaceWall` in the new
  `dtview_faceplace` module. The real per-argument mapping (which yield
  argument is the node type vs. label vs. exit label vs. message/from/
  expression/url) was recovered by hand-disassembling the raw Thumb-2
  `SHSScript::syscall` call sites -- Ghidra's decompiler is confirmed wrong
  at the argument level for these specific calls -- and verified against
  real content: running HD's own Football Star now builds a `DTView` tree
  whose labels read as a real story-progression outline ("Week 1" -> "Meet
  Beth" -> "What are you into?" -> ...) and a `FaceplaceWall` full of real,
  in-voice social posts. See
  [DTView/Faceplace real per-argument mapping](docs/ENGINE_ABI.md#62-dtviewfaceplace-real-per-argument-mapping-from-raw-thumb-disassembly).
  In the process, found and fixed a real argument-count bug: yield 117
  (`incomingContinuationMessageImage:url:`) was draining only 2 words
  (assumed to share yield 116's shape, never confirmed live); it actually
  needs 3. The on-screen diagram/wall drawing routines themselves are now
  implemented too -- see the DTView/Faceplace side panels entry below.
- A "faceplace alert" corner toast: when a new Faceplace post arrives, a
  card (header, poster portrait, name, message text) appears in the
  top-right corner and fades out after a few seconds, independent of the
  still-unbuilt full side panel. Confirmed against a real HD gameplay
  screenshot rather than decompiled -- an exhaustive symbol-table search of
  `SHSFSView`/`SHSViewController` found no matching alert/toast/badge
  method (`SHSEngine::handleBadges`/`decrementBadgeNumber` turned out to be
  the iOS home-screen app icon badge, unrelated), so the trigger condition
  and timing are a best-effort match to that screenshot, not a recovered
  native constant. Save format bumped to version 13 for the new DTView/
  Faceplace/toast fields (added earlier this session without a version
  bump); older saves migrate in an empty tree/wall and no pending toast.
- DTView and Faceplace now render as real, toggleable side panels
  (`desktop_panels.py`) instead of just capturing data. Recovered the real
  layout algorithm from raw disassembly of `-[SHSDTView
  layoutNodeInSubview:withParent:]`: a Reingold-Tilford-style recursive
  tree layout, confirmed to be the *same* drawing code across all 23 real
  DTNode subclasses (read every one of their vtables directly rather than
  assuming from a sample). Built with a simpler direct layout algorithm
  that produces the same real tree shape rather than replicating the
  native accumulator/tile-recycling implementation node-for-node -- see
  [DTView/Faceplace side panels](legacy/findings.md) for exactly what was
  and wasn't reconstructed. In the real app both panels slide on/off
  screen on a portrait<->landscape device rotation; this desktop app has
  no such gesture, so it's bound to the Tab key instead (user's choice).
  Panel arrangement (DTView left, Faceplace right, flanking the game view)
  matches a real landscape-orientation reference screenshot rather than
  simulating the portrait-mode top-ribbon/sidebar shapes and a rotation
  transform on top of them.
- Three corrections to the panels above, from comparing against a real
  device and a copy of its own save data (`tree_<serial>.sav` files and
  debug text dumps confirming the exact persistence model): panels now pop
  the window open (3:4 -> 4:3, the center game view keeping its original
  size) instead of overlaying it, and render at real window resolution
  instead of the blurrier fixed canvas budget; the DTView tree now
  persists across separate playthroughs in a library-wide
  `dtview_tree.json` (outside any one save, matching the real app's own
  tree files) and correctly reuses/updates existing branches instead of
  always starting fresh, with previously-explored-but-inactive branches
  shown desaturated alongside the current path; the corner alert no longer
  fires while its own panel is already open. See
  [DTView/Faceplace side panels](legacy/findings.md).
- `shs-tool import --hd-ipa` (and dropping an `.ipa` alongside the APK in
  the desktop app) optionally imports the iOS HD build's own app bundle.
  Never required. Every background/portrait asset id from 1000 up to
  (not including) 25000 ships at the identical numeric id on both
  platforms -- confirmed by sampling 667 overlapping ids, 606 genuine HD
  upgrades of the exact same asset, verified by rendering and comparing,
  not just matching sizes -- so importing an HD ipa transparently upgrades
  every one of those to its real HD-native art. A small, separately
  verified table (`content.HD_ASSET_MAP`) covers the handful of lower-id
  chrome assets that are numbered differently on HD, currently the
  dialogue/choice/character-picker portrait mask (Android id 268 -> HD id
  311). Ids at or above 25000 (KiWi bytecode programs) are never touched.
  Audited across the real 195-episode HD library: HD background coverage
  went from 53% to 100% of episodes once an HD ipa was imported, with the
  same driver and zero decode errors either way. See
  [Content library contract](docs/RUNTIME.md#content-library-contract).
- DTView side-panel nodes now record a label for every result slot they
  offer, not just the one actually taken (`DTNode.choice_labels`), sourced
  from the game's separate choice-presentation syscalls rather than
  addNode's own (confirmed-empty) label arguments. Confirmed against a real
  device's live `tree_nodes.txt` debug dump captured over USB (iPad3,1, iOS
  8.4.1): a branching node there lists a label for every slot regardless of
  which one was explored. Slots with a label but no explored branch now
  render as an outline-only placeholder in the tree instead of being
  omitted, matching the real "see all the choices map out" tree behavior.
- DTView side-panel nodes now draw a small icon badge matching their real
  node type (`NODE_TYPE_IMAGE_ID`/`ICON_COLORS`/`_draw_node_icon` in
  `desktop_panels.py`) instead of a plain colored box -- diamonds with
  paired dots for choices, a heart for dates, a laced oval for the
  football minigame, a diamond with "?" for quiz/final nodes, and a
  triangle for branch/join connectors. The per-node-type mapping is real,
  recovered from raw-disassembling each of the 23 `DTNode_*` subclasses'
  own `get_image_id()` getters; the glyph art itself is this renderer's
  own design cross-checked against real device screenshots of the
  unlocked, populated tree, not recovered native sprite assets. Ghost
  placeholders (offered-but-unexplored choices) intentionally draw no
  icon, since their node type is never actually known.
- The dialogue box border pack now upgrades to real HD art when an HD ipa
  is imported. HD renumbers each of the four per-theme packs (204/220/236/
  252 on Android become 247/263/279/295 on HD) but keeps the identical
  14-frame layout, confirmed by parsing both -- a direct id substitution
  via `content.HD_ASSET_MAP`, activated automatically through the existing
  `read_asset()`/`hd_asset()` path with no renderer changes needed.
- Dialogue now shows a real "Continue" button once the text finishes
  revealing, when an HD ipa is imported: HD-only content
  (`content.HD_ASSET_MAP[155]`), positioned and styled per real-device
  reference photos of settled dialogue lines, replacing this build's
  implicit tap-anywhere affordance. See `DialogueRenderer.draw_continue()`.
  Its vertical position accounts for `box()`'s own border art having
  ~16.5px of padding before its colored line actually starts -- found by
  sampling this renderer's own canvas pixels directly, not assumed; an
  earlier pass measured the button correctly against real photos but
  anchored that measurement to the wrong (unrendered) reference line.
- Timed choices now show a filling circular wheel straddling the choice
  box's own bottom border instead of "Xs" appended to the footer hint
  text, matching real HD behavior -- position, size, 12-segment coloring
  and fill direction all measured directly against real-device screenshots
  of an active timed choice (including the exact same "parking ticket"
  choice this session's own driver reaches, at three different elapsed
  points). Depletes from a full wheel as time runs out rather than filling
  from empty (real device behavior isn't fully confirmed either way from
  static screenshots alone -- implemented per explicit direction). The
  exact native 16-frame composite (also HD-only content at the same
  resource as the Continue button) isn't reproduced pixel-for-pixel --
  `ChoiceRenderer.draw_timer_wheel()` draws the same real-device-measured
  appearance with plain pygame drawing instead of compositing the real
  frames at a guessed, geometrically-inconsistent position. See
  `legacy/findings.md` for what would be needed to make this pixel-exact.
- The choice panel's own portrait no longer renders too small with a
  large gap of empty ring backdrop above the hair. Unlike the main
  dialogue panel's portrait (genuinely bottom-anchored, confirmed against
  real photos), this panel's real device behavior turned out to be
  top-anchored -- pixel-traced directly against a real screenshot of the
  exact same choice: the portrait fills the ring almost edge to edge, not
  anchored to one edge with the other left wherever the art's height
  happens to land. `ChoiceRenderer.draw()` now positions it accordingly.
  (An earlier attempt in this same area only fixed which ring frame the
  anchor read its size from, not the anchor model itself, and made this
  visibly worse.) Its size was also wrong: `portrait()`'s own HD-vs-
  Android scale (a "contain" fit, correct for the dialogue panel) left
  this specific asset short on height since its HD source and Android
  original don't share an aspect ratio -- confirmed with a zoomed,
  matched-scale comparison against real HD showing the portrait's own
  bottom curve falling short of the ring's. `ChoiceRenderer.draw()` now
  rescales to the real measured target (94% of the ring's own diameter)
  instead of trusting that contain-fit result as final, and anchors it
  slightly above the ring's own top so the shoulders stay inside the
  ring's bottom edge (confirmed against a matched-scale zoomed comparison
  with real HD).

- The dialogue panel now draws at 2x density (`STORY_SCALE`) and is
  composited once at window resolution, so HD portraits, emoticons, the
  Continue pill and box borders keep their real pixels instead of being
  shrunk to 1x and stretched back. Android-only art (rings, footer, gear)
  and all text (Android bitmap fonts) are still upscaled and soft.

- The choice panel (including the timed wheel and word-game variant) draws
  at the same 2x density and composites through the same window-resolution
  layer, so its HD portrait and box border are crisp too.

### Fixed

- The HD gear is drawn at its layout size (74 x 72 units) at the position measured from
  a photo of the real screen, instead of 8% smaller and flush in the corner.
- The dialogue and choice portraits of HD art are drawn at their own 2x size
  (226x256 is 113x128 layout units) instead of being fitted into the Android
  original's size. Beth's near-2x pair hid the difference; the player avatar's
  smaller 94x123 original made it ~20% too small (confirmed against a real HD
  photo). With vector text the dialogue body also wraps at its measured 246
  width, which reproduces HD's line breaks.
- HD dialogue text no longer runs under the portrait ring. Against two real HD
  photos (a portrait on each side) the body text sits 6 units lower and 6 further
  from the box's left edge, and the ring's center is 5 units below the box's top
  line (it had been calibrated at 29 against the old, too-thick borders). The
  ring frames are now drawn beneath the body text, as in HD, and the portrait
  art above the relationship icon.
- Small vector text no longer sits ~16 layout units too low. The Android font
  descriptors' `common base` is meaningless (26 whatever the line height), so
  the baseline now comes from each bitmap font's capital H; the bottom bar's
  hint had been pushed off the screen.
- The bottom bar shows its hint again on choices ("Touch the best choice", or
  "Touch choice before time runs out" for a timed one, as in HD) and, new,
  "Touch the screen to continue" in dialogue, all from string bank 13.
- Downloadable HD episodes ship their portraits at 2x inside the episode file
  (226x256, 256x256, ...). With no Android copy to compare against they were
  treated as mask-sized, so any 1x consumer (character picker, panels) drew
  them 13% too big (128x145 instead of 113x128). They are now recognized as
  2x art, clipped with exactly twice the portrait mask, and drawn at half
  size in logical units.
- The native 12-row portrait crop now lives in `DialogueRenderer.portrait(...,
  crop=True)` with a shared `portrait_rect()`, used by dialogue, choices and
  the appearance picker. Dialogue's anchor is unchanged on screen: cropped art
  aligned to the inner ring ends where the previous uncropped art aligned to
  the outer ring did (independently confirmed by decompile and by the HD photo).

- HD-substituted box border packs are no longer drawn at native 2x pixel
  size in 1x layout units: borders were twice as thick and boxes ~10 units
  wider per side on every screen that uses `box()`. `DialogueRenderer.frame()`
  now returns chrome at its logical (Android) size.
- `get_character_art_base` (yield 73) no longer raises for a character
  that never received a matching `set_character_art_base` (yield 72); it
  now reads 0, matching native's zero-initialized entity table. Found by
  driving the real HD build's own Football Star bytecode (loose `kiwi`
  files in the HD ipa, not the Android APK's `.exp`-wrapped version, which
  predates this syscall cluster and never exercises it): HD's compiled
  script calls yield 73 directly at a point where Android's script instead
  calls a subroutine that guarantees initialization first, byte-identical
  up to the exact instruction where the two diverge. This previously made
  every real HD episode unplayable through this runtime immediately after
  character creation.
- Faceplace wall posts referencing `$USR` (e.g. "Say what you will about
  $USR, but...") now correctly substitute the player's chosen name instead
  of showing the literal token. `incomingMessage:from:expression:`/
  `incomingContinuationMessage{Text,Image}:url:` (yields 115/116/117) now
  resolve message/caption text with substitution applied, matching this
  engine's own established dialogue pattern; found and confirmed by
  actually playing a real HD episode interactively.
- The story background no longer goes blank/black immediately after the
  football minigame (or more generally, immediately after any dialogue
  panel closes). Two layered causes, both fixed: `set_dialog_location`/
  `ensure_dialog`/`speaker_and_location`/`set_location_wipe_option`
  (yields 11/34/35/86) only treated a `-2` base as "keep the current
  background," so the real script's `-1` (sent right before football)
  fell through and got written literally, which renders as no background
  at all; and `close_dialogue_panel` (yield 39) reset the entire panel
  state to its defaults, including `background_id`, even though the
  scene background is conceptually separate from the closing text-box
  widget. The sibling KiWi engine's own native disassembly
  (`reference/codkiwi-main`) independently confirms any negative base is
  a KEEP sentinel, not just `-2`. Found and confirmed against real HD
  Football Star content played interactively.
- Word-grid portraits no longer render comically oversized. They were
  loaded with a raw, uncompensated image call instead of the same
  HD-vs-Android scale compensation `DialogueRenderer`'s own portraits
  already had; `GridRenderer` now applies the same ratio to its own
  (unmasked, frame-decorated) portrait art.
- The DTView/Faceplace side panels no longer cover part of the background
  on each side. `Desktop._present()` deliberately draws the background
  wider than the actual game viewport (showing more of HD's true 3:4 view
  beyond the narrower Android-authored UI canvas), but the panel margins
  were computed from the narrower viewport's own edge, so a panel started
  inside the region the wider background already occupied. Margins now
  start at the wider background's own edge instead.
- The Faceplace corner toast no longer auto-fades after a few seconds.
  Real-device testing overturned that earlier assumption: the toast has no
  timer of its own, popping in alongside the next dialogue beat and staying
  on screen until the player explicitly dismisses it by advancing dialogue,
  opening the settings menu, or opening the side panels. `FaceplaceToast`
  dropped its hold/exit timing; dismissal is now wired into
  `Session.answer()`'s dialogue branch and `Desktop`'s menu-open/panels-open
  handling.
- The dialogue relationship indicator (the small "emoticon" next to a
  speaker's portrait) no longer renders on top of the portrait.
  `DialogueRenderer.draw()` now draws it before both portraits instead of
  after, matching real-device screenshots where the icon sits behind the
  character art.
- The dialogue portrait no longer floats with a visible gap above the
  dialogue box. Measured directly against two real HD device photos of
  named dialogue: the box's top edge should sit at ~37% of the portrait
  ring's own diameter down from the ring's top (~63% overlap), not the
  ~59%/41% split the Android-sourced layout bank rect alone produced.
  `DialogueRenderer._portrait_rect()` applies this correction once, shared
  by the portrait, the relationship emoticon and the Faceplace-style notice
  label so all three move together.
- The dialogue portrait's own artwork no longer overflows above its ring
  (hair visibly poking out past the border) with a matching gap of
  backdrop showing below the chin. `portrait_group()` anchored the art's
  bottom edge to the smaller inner themed ring's height instead of the
  fixed outer ring every theme shares, sitting the art 12px too high.
  Verified against a real-device screenshot of the exact dialogue line
  being tested (`reference/football_star_beth_greeting_hd.webp`).
- The dialogue portrait no longer renders visibly larger than the real HD
  build's own. `portrait()` scaled every HD portrait down against a fixed
  `(128, 150)` constant (resource 268's own mask canvas size) instead of
  that specific portrait's own Android-native size -- most portraits
  aren't actually 128x150 on Android (Beth's is 113x122), so this
  under-scaled the HD source. Now reads the real per-portrait Android size
  the same way `chrome_image()` already did for small UI icons.
- The dialogue relationship indicator (emoticon) no longer renders behind
  the speaker name and body text -- confirmed on real device, it should sit
  on top of everything except the portrait itself. Also stopped applying
  the portrait's own ring/box vertical correction to the emoticon, which
  had pulled it down onto the name text; it uses its own, unshifted
  position again.
- Small UI chrome (relationship "likon" icons, the scene-badge sun icon)
  no longer renders oversized with an HD ipa attached. The generalized
  HD-asset fallback correctly upgrades backgrounds/portraits, which have
  their own scale compensation, but nothing was scaling these back down --
  confirmed live, relationship icons (3010-3012) came back at 44x48
  instead of their real 22x24 apparent size. `Desktop._chrome_image` /
  `DialogueRenderer.chrome_image` now normalize these back to the Android
  apparent size using the new `ContentLibrary.android_asset`.
- Dialogue, choice, word grid, loading, message, character-picker, title and
  the generic/text-input background now render HD content at its real pixel
  density instead of the Android-reference resolution the whole pipeline is
  otherwise calibrated to. The background is composited as a separate layer
  directly at window resolution in `Desktop._present()`, underneath the
  existing, unchanged UI canvas, rather than being baked into that canvas's
  fixed 480x720 pixel budget first. Verified against a real 960x1440 HD
  background: legible signage and visibly more scene detail versus the
  previous single-canvas compositing, confirmed live end-to-end on a real
  choice screen (background, panel and HD portrait composited together).
  The title screen's background fade-in keeps working, now applied to the
  separately-composited layer instead of the baked-in one. Football has no
  per-episode background content to begin with (its field art is fixed
  game chrome), so it needed no change; the main menu is APK-only and out
  of scope for the same reason.
- HD dialogue portraits (per-episode art at real HD density, well past the
  Android-reference 113x123 the mask was cut for) no longer stop playback
  with "Unsupported portrait mask dimensions." `DialogueRenderer` now scales
  the mask's geometry up to cover the portrait before clipping, rather than
  requiring a native-resolution mask that only the iOS HD build's own
  undeciphered low-id chrome format would provide. Verified against real
  220x240 through 256x256 portraits from a genuine HD episode.
- HD portraits no longer render comically oversized next to their (still
  Android-sized) ring and panel: the previous fix left the masked cutout at
  its own native pixel count, with nothing scaling it back down. The result
  is now always normalized to the size an Android portrait would have
  occupied, whichever mask (real HD-native or algorithmically scaled) did
  the clipping. When an HD ipa is imported, the real native HD portrait
  mask (id 311) is used directly instead of the algorithmic approximation.
  Verified live: a real HD choice screen's portrait now matches its ring
  instead of overflowing past it.
- The default window is now 3:4 instead of 2:3, and the background layer
  (see above) fills that wider shape while the Android-authored UI chrome
  stays exactly where it was. HD's own main game view is a fixed 768x1024
  (3:4) in every orientation -- confirmed from
  `SHSViewController::setupLocalInterfaceOrientation:`, which only ever
  rotates that rectangle for landscape, never resizes it -- so this shows
  real extra background content at the edges without touching any
  already-correct chrome position. Verified live against a real HD choice
  screen: more of the school building and street are visible around an
  unchanged dialogue panel and portrait.
- Word-grid puzzles no longer refuse to start when one target word needs a
  letter its own alphabet doesn't have. Confirmed against two real HD
  episodes (a one-character content typo each, not a decoding bug -- every
  other row in the same episodes checks out fine) that this is real
  shipped puzzle data, not a shs-runtime bug. The unspellable word is now
  dropped before the puzzle starts instead of refusing the whole grid,
  keeping its other, well-formed words playable.
- Dialogue text embedding a handful of low control-range bytes (confirmed
  in three real HD episodes, sitting exactly where an apostrophe, a quoted
  phrase, and a sentence break belong) no longer stops the episode with
  "no defined glyph." The Android font resource genuinely has no glyph
  data below the space character, so these now render as an invisible,
  space-width gap instead -- keeping affected dialogue readable rather
  than halting playback. Printable characters with no glyph still raise.

## 0.1.1

### Fixed

- Implemented services 7/63 for episode exit, fixing Football Star scene
  25001, PC 130. Endings now cancel queued scripts and return to the main menu.
  Save version 12 recovers older stops there and retires ordinary Resume
  progress while preserving manual saves and other episodes' checkpoints.
- Implemented service 70's verified Android query constants, fixing Football
  Star scene 25001, PC 222 (selector 10). Existing saves stopped at fixed
  queries now continue normally. Selector 11 remains explicit until native
  weekly-episode identity is modeled.
- Implemented service 76's named dialogue without a portrait, fixing Football
  Star scene 25011, PC 4303 and other group-speaker lines. Existing saves
  stopped there resume through the original dialogue reveal and input gates.
  Dialogue completion now also consumes the queued transition selector and
  its native random draw, shared with title/message panels.
- Restored the shared episode-intro and week-card screen, including Football
  Star's week titles: original fonts, background scaling, text placement,
  title wipe, background fade, subtitle animation and tap behavior. Save
  version 11 preserves intro animation state and migrates existing saves.
- Music now pauses with gameplay and resumes from the same position after
  closing the pause menu, regaining window focus, or returning to a live
  episode from the main menu.
- Restored native speaker-name widths, alignment and persistent spacing,
  including Howard's parents and quiz teachers. A shared glyph-bounds
  correction keeps names clear of dialogue and portraits across page turns.
  Save version 10 retains font history and migrates existing saves.
- Fixed top-left location/time labels so their text aligns inside the badge,
  including wrapped labels. No content reimport is needed.
- Restored eleven Android music cues that reuse another APK track at a
  specific start offset. This fixes missing-music warnings for 8202, 8208,
  8211, 8220, 8225 and the other verified redirects, using existing libraries.
- Implemented service 33's Instructions/message panel, fixing Football Star
  scene 25011, PC 629. Restored its original panel assets, reading delay and
  acknowledgement callback, including the shared random-stream side effect.
  Save version 9 preserves reading time and recovers older saves paused there.
- Relationship indicators now read the correct NPC property, so script changes
  update the icons and count, including Adam's four skulls in Football Star.
- Implemented service 39's dialogue panel cleanup, fixing the Football Star
  stop at scene 25013, PC 13. Saves paused there resume from their existing state.
- Fixed Football Star's word-grid tutorial initialization by matching the
  native word-list parser and accepting instruction pages with no targets and
  unused failure links. Playable-grid validation remains enforced.
- Restored the word-grid UI's original bitmap fonts, tutorial panels, portrait
  placement, time/score display, cloud borders and word prompts. Added native
  banner and panel motion, outgoing tile faces, and corrected hint/trace art.
  Save version 7 retains these animations and reads earlier saves.
- Restored Strength Up and other service-88 notifications with the original
  lettering, portrait-relative placement, rising letters and fade. Corrected
  their lifetime and dismissal on dialogue taps. The fix applies across
  episodes, and existing saves retain their remaining notice time.
- Restored football's original help panels, play legend, fonts, team/score HUD,
  four-step countdown, target motion and selection effects. Added smooth field
  movement and native localized result sequences with corrected feedback timing.
  Save version 8 preserves football animation state and reads earlier saves.

## v0.1.0

### Added

- Compatible KiWi engine that executes original scripts and imports resources
  locally from a player-supplied Android 1.0.9 APK and EXP episodes.
- Desktop launcher and main menu with persistent episode libraries, catalog
  grouping, manual saves and automatic checkpoints.
- Dialogue animation, portrait masks, choices, character selection,
  relationship indicators, and word, grid and football mini games.
- EXP, VM, engine-service and UI specifications documenting recovered behavior
  and remaining uncertainties.

### Known limitations

- Complete episode playback and full original-game fidelity remain in
  progress. Unsupported services stop explicitly with their pending arguments
  preserved.
- macOS builds use ad-hoc signing and are not notarized; Windows builds are
  unsigned.
