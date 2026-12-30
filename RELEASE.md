# SHSHD Runtime v1.2.2

**This release fixes the stories' typos and slips (and lets you turn the fixes off), brings back a few scenes the HD
release cut, gives every story a trophy, marks the answers whose effect only shows later, and lets a game controller
reach everything. Each translated game and both Claire Hart games now have their own Help.** Your libraries and saves
from v1.2.1 carry over: no re-import needed.

## What's new

### Story Corrections

- **Story Corrections** (Options → Reading, on by default): the original SHS and Cause of Death stories with their
  typos, punctuation, casing and story slips fixed, about 19,700 lines from a by-hand read of every story, and a few
  scenes where the wrong character was the player. It also covers Football Star, Battle of the Schools, SHS '07 and
  '08, New Rules, SHS '11, the Xbox 360 stories, Surviving Hollywood and both Claire Hart games, turns the portraits
  drawn facing away from the centre to face it, and draws Brian and Pietro in their own looks in Magic School 2. Off
  shows every line as it shipped, and a save made either way loads either way.
- **Restore SD Scenes** (Options → Reading, SHS): a few HD episodes' scenes drawn as the standard release drew them
  (The Storm's rain, The Break Up's and Spring Break's beaches, Thanksgiving Surprise's dining room, Mordack's fortress,
  The Floating Isle's night), and two scenes HD cut: The Storm, Part 1's crash and its memory scene with Nick, and
  Sam's and Aunt Cathy's lines in The New Girl. It needs the SD Portraits add-on's revision 4 and shows only with it.
- **The episode creator** can write corrections too (**Story corrections…**): the episode keeps each line as written
  and carries its fix, which players see while Story Corrections is on.

### Playing

- **A trophy for every story:** stories without a perfect-score line now earn theirs at their best ending, their top
  score or, with one ending, their finish. Football Star and Battle of the Schools reward the best grades, The Bright
  Lights an agent's yes, and Fall '06 a 7-0 season.
- **Choice Hints mark the answers whose effect shows later:** a quiz's right answer, or a choice that wins, loses or
  leads to a better or worse ending, is marked right/wrong or better/worse, in the SHS and Cause of Death stories and
  in the translated games. Each was worked out from the script and checked in play.
- **Each add-on game's own Help:** Help & About shows the game's own instructions ('07, '08, New Rules, '11, the Xbox 360
  prototype, Surviving Hollywood and both Claire Hart games), then this player's notes. Help pages, prompts and the
  stories' own instructions say tap, click or press A, by what you're playing with.

### Game controllers

- Every window's buttons take the D-pad and confirm, and typed answers and names show an **on-screen keyboard** with
  just the keys the field takes.
- In an episode list, X opens Sort, Y an episode's info card, and B closes either.
- Claire Hart's hidden-object rounds (and the Creator's) have a **cursor**: confirm taps, it pans past the edge, the
  triggers zoom, Y uses the Hint and X the next power-up.
- The Decision Tree, the Faceplace wall and the file browser have a highlight that follows the D-pad.
- **Android** takes controllers too, and keeps the phone's keyboard closed while one is connected. iPhone and iPad
  don't take controllers yet.

### The episode creator

- The add-on window has a **Help** page for the add-on game's own pages, with **Start with the usual pages** and a
  preview of how each reads; MCP's `addon_help` does the same.
- A new add-on's id now uses `-` instead of `_` (an id with `_` could never be packed).

## Fixes

- **SD Portraits squeezed some portraits:** a standard picture wider than 128 pixels (Ben in Season 1: A New Start) was
  drawn too big and narrow. Each is now sized in its own proportions.
- **The Bright Lights' first spelling game** showed the phone demo's keypad help, so players tapped letters one at a
  time. It now shows the word grid's own help. The episode is rebuilt as version 5.
- **SHS '08's Valentine's Day stopped at the catch game** after "No.", and **SHS '11's The New Girl stopped** after many
  unanswered calls in a row. Both play through now (the '08 fix needs the BREW add-on's revision 17).
- **Saves that were refused:** one made on a line spoken by the Phone or the TV in SHS '07 and '08, and one made while a
  scene faded into a loading screen, now load.
- **Pausing just as a Cause of Death scene changed** (Claire Hart's too) could close the app.
- **Read counts:** The Wrong Side of Town, The Graduation List, Surviving Pet Society and Magic School: Book 3 can now
  reach 100%, and counting very long episodes no longer uses enough memory to close the app on a phone or iPad.
- **Add Content from the game chooser** no longer asks "Which Game?" for each episode of a new add-on game's zip.
- **Data Management's lists** (Mark as Finished, Mark Trophies, Delete and Export Episodes) list a one-episode add-on
  game's episode instead of opening it.
- **SHS '07's stories told through one character** (Out of this World Fashions, Revenge of the Geeks, Science Camp, The
  Tea Leaf) make their lead the player, and Rock Band, Part 2 makes Spud the player.

## Upgrading

- **Saves:** v1.2.2 saves are the same format as v1.2.1's, so they load in either version.
- **Sync Devices:** v1.2.2 can sync with v1.2.1, but update both devices to see the same stories and fixes.
- **Read counts:** after updating, every episode is counted once more in the background.
- **Add-ons:** the newer add-on revisions carry the Help pages, answer marks and the fixes above; Restore SD Scenes
  needs SD Portraits revision 4. A newer version of an episode replaces the older copy when imported and keeps your
  marks; a game in progress in the old copy can't move to it.

## Downloads

- **Windows, macOS, Linux:** `shshd-runtime-<version>-<platform>` archives. Unzip
  and run SHSHD Runtime. Builds are unsigned (macOS: ad-hoc signed, not notarized), so the first launch
  is refused. On macOS, open System Settings, Privacy & Security, scroll down to the message about SHSHD Runtime and
  choose Open Anyway (macOS 14 and earlier: right-click the app and choose Open). On Windows, choose More info, Run
  anyway.
- **Episode Creator:** `shshd-runtime-creator-<version>-<platform>` archives, for the platforms whose build passed.
  Its first launch is the same as the player's.
- **Android:** `shshd-runtime-<version>-android.apk`, for Android 7.0 or newer. Sideload it; it isn't on the Play
  Store. It installs over v1.2.1 and keeps your data.
- **iOS:** `shshd-runtime-<version>-ios-arm64-unsigned.ipa`. It's unsigned: sign it with your own Apple ID
  or a signing tool before installing. Install it over the app you have. Don't delete the app first: that
  deletes your games, saves and backups with it.

Each download has a SHA-256 checksum beside it.

See CHANGELOG.md for the full list of changes.
