# Episode reading order and storylines

External research, not decompilation, like `EPISODE_RELEASE_DATES.md`. This is the data behind Episodes On Demand's
**Reading Order** sort (`packages/engine/src/exp_runtime/episode_reading_order.py`, used by `episode_sorting.py`). The
owner asked for it on 2026-12-05; the decisions are in `reference/EPISODE_SORTING_PLAN.md`.

## Sources

- **The order:** the community's recommended SHS reading order, from the owner's spreadsheet "SHS CoD Reading Order"
  (three tabs). SHS's order runs down the SHS tab's column A, then its column C. After that come the "SHS CoD 1" and
  "SHS CoD 2" tabs' SHS columns: A ("SHS 1"), D ("SHS 2"), then G ("SHS 3"). The CoD columns beside them (B, E, H) are
  Cause of Death's order, row-aligned with SHS's (see "Cause of Death" below; the game chooser's All Episodes reads
  the two together, `joint_reading_order.py` from `tools/export_joint_order.py`). The spreadsheet has 262 SHS entries.
- **The storylines:** the SHS wiki's five "List of Episodes" era pages, read on 2026-12-05. The wiki refuses automated
  fetches, so they were read in a browser. Each page links the next: Football, The Classics, The New Girl, A New
  Start, Troublemakers. Each page lists its seasons, then its Premium Content, plus Summer Season and Additional
  Episodes where it has them.

## How the spreadsheet was matched to the library

Each entry was matched to the library's own English title (`titles[0]`, the key `episode_dates.RELEASE_DATES` uses).
Numbering, case, punctuation and "Part One" vs "Part 1" were ignored. 232 entries matched that way. The rest were
matched by hand:

| Spreadsheet | Library |
|---|---|
| Football Season | Football Star |
| A Summer Fling | 01: Summer Fling |
| Best Party Ever (Episode) / (Special) | 12: Best Party Ever / Best Party Ever (the Mega Pack) |
| Dance Dance Revolution | 46: Dance Dance Revelation |
| Homecoming Princesses + Vote Packages | 2: Homecoming Princesses, then the twelve vote packages (Sam, Sara, Taylor, Zoe; Small, Medium, Large; Taylor's Medium is "Specials") |
| Premium Content: Holiday Tales | its five stories (the library's episodes released 2012-01-12), in pack order |
| The Floating Isle | The Super New Girl 2 |
| Getting Over Howard | Special: Getting Over Howard |
| SHS Novel + Bonus Chapter | Surviving High School: The Novel, the novel's Extended adaptation (or the Complete book that replaced it), Special Novel Chapter |
| A New Start Season 1 | Season 1: A New Start (the season's only copy) |
| A Fallon Christmas | 7: A Fallon Family Christmas |
| The Debutante Dance, Part 1 / 2 | 7: Debutante Dance, Part 1 / 8: Debutante Dance, Part 2 |
| Special: The Conned Artist, Part 1 / 2 | The Conned Artist, Part 1 / 2 |
| Christmas Stories | Troublemakers 2: Holiday Hearts (the bundle is its only copy) |
| The Date | Troublemakers 3: Secrets Exposed (the season's only copy, at its first episode) |
| Pyramid Scheme ... Hart Attack (seven) | none: in Troublemakers 3 |
| Battle of the Schools: Guy/Girl | Battle of the Schools: Guy, Battle of the Schools: Girl |
| Battle of the Schools: Sierra's Challenge / Lauren's Story / Peter's Challenge / Matteo's Date | Sierra's Challenge / Lauren's Story / Peter's Story / Matteo's Date |
| SHS Novel 2 | none: the second novel is not an episode |

That gives 273 library titles in order (the table below; its row 188 holds Extended and Complete, both in
`READING_ORDER`, since a library may still hold Extended).

**Split Packs** (owner, 2026-12-05; `pack_split.py`) added the episodes split out of packs, which the table below
doesn't list. They follow their pack: 6: Christmas Stories just before Troublemakers 2, Troublemakers 3's eight
chapters (1: The Date ... 8: Hart Attack) right after its bundle, and each side story right after its main story
(Soul Searching after Amanda's Valentine's Day, Mother's Day after 4: The Last Straw, The Christmas Curse after A
Fallon Family Christmas, Paige's Nightmare After Christmas after Holiday Special, Magic School Homecoming after College
Scavenger Hunt). The two Magic School ones (The Christmas Curse, Magic School Homecoming) have no storyline, as
Magic School's books have none (`episode_reading_order.py`).

## Where the app reads it differently

- **Up Next** reads three stories of their own through (`episode_reading_order.READ_THROUGH`; owner, 2026-12-30): each part leads
  to the next, the last back to the main stories, which pass over the rest. The sort keeps them by date.
  - The five Football episodes, then Summer Fling.
  - Magic School, at the break after A New Start's last episode (8: A Clash of Queens), so as not to break off the season Book 1
    is in: Book 1, The Christmas Curse, Books 2 and 3, Magic School Homecoming, Book 4 (the two side stories only where they
    are split from their packs), then 1: Troublemakers.
  - Battle of the Schools, Guy then Girl, with its four short stories, after the Series Finale, whose opening message presents
    them as what comes after it. They end the order.
- **All Episodes** has New Rules' King of Diss just before 01: Making Some Dough (`all_episodes.PLACED`; owner, 2026-12-30):
  it had no smartphone version, and Skate Video, Best Party Ever and Lost Recipe go back to it.

## What the order leaves out

- **The bundles sold again after their episodes** (`episode_dates.REDUNDANT_BUNDLES`: A New Start 2-5, Sets 9-12).
  The sort lists them last, under Mega Packs.
- **Titles the spreadsheet doesn't name** (Easter Egg Hunt, Story Vote Ticket, and any episode imported later). Each
  is slotted in by its release date, after the listed episode with the latest date not after its own. Easter Egg Hunt
  lands after Owen's Eleven, and Story Vote Ticket after The Super New Girl 2. An episode with no date goes in a
  trailing group, as do episodes translated from other SHS games and the Creator's.

## How the storylines become headers

Each library title is matched to its wiki entry the same way, with these by hand: Dance Dance Revelations,
Best Party Ever (Megapack), Holiday Tales (its five), Christmas Stories, The Date, the novel (Episode),
the Novel Bonus Chapter (Special Novel Chapter), The First Day (Season 1: A New Start), The Break Up's two eras, Cheerleading Crush
(The New Girl), Valentine's Date, Hector vs Hector, Taylor's Gossip Files (Gossip Files), Homecoming Short Stories
(the vote packages), The Floating Isle, the Specials (April Fools, Father's Day, The Storm), the Swim Retreat parts,
Game of Cones, A Troublemakers Thanksgiving, and College Scavenger Hunt/Magic School Homecoming.

The list opens a header where it moves into a season (the Classics' Summer Season counts as one; Football has no
seasons, so only the list's first header is its own). An episode from elsewhere stays where the order puts it, under
the current header. Its second line names its storyline instead of the airdate, e.g. a Football sequel or a premium
story. Episodes the wiki doesn't list name their category instead (Magic School, Battle of the Schools...).

The wiki's Train That Brain, King of Diss, President's Day and Fitting In have no library episode. Nor do the
episodes inside the A New Start Season 1 bundle, or Troublemakers 3's until its pack is split (the split chapters
take their Season 3 entries).

## The table

| # | Library title | Spreadsheet cell | Storyline (wiki) |
|---|---|---|---|
| 1 | Football Star | SHS!A2 | Football |
| 2 | 01: Summer Fling | SHS!A3 | The Classics - Summer Season |
| 3 | 02: As Time Goes By | SHS!A4 | The Classics - Summer Season |
| 4 | 01: Making Some Dough | SHS!A5 | The Classics - Season 1 |
| 5 | 02: A Float Is Born | SHS!A6 | The Classics - Season 1 |
| 6 | 03: Assembling the Team | SHS!A7 | The Classics - Season 1 |
| 7 | 04: The Great Float Caper | SHS!A8 | The Classics - Season 1 |
| 8 | 05: Break A Leg | SHS!A9 | The Classics - Season 1 |
| 9 | 06: The Outcast | SHS!A10 | The Classics - Season 1 |
| 10 | 07: Surviving Europe | SHS!A11 | The Classics - Season 1 |
| 11 | 08: From Europe With Love | SHS!A12 | The Classics - Season 1 |
| 12 | 09: Skate Video | SHS!A13 | The Classics - Season 1 |
| 13 | 10: The Wrong Side of Town | SHS!A14 | The Classics - Season 1 |
| 14 | 11: The Concert | SHS!A15 | The Classics - Season 1 |
| 15 | 12: Best Party Ever | SHS!A16 | The Classics - Season 1 |
| 16 | 13: Local Ghosts | SHS!A17 | The Classics - Season 1 |
| 17 | 14: Spud the Stud | SHS!A18 | The Classics - Season 1 |
| 18 | 15: Lost Recipe | SHS!A19 | The Classics - Season 1 |
| 19 | 16: Secret Ingredient | SHS!A20 | The Classics - Season 1 |
| 20 | 17: Halloween | SHS!A21 | The Classics - Season 1 |
| 21 | 18: Writer's Block | SHS!A22 | The Classics - Season 1 |
| 22 | Homecoming Queen | SHS!A23 | The Classics - Premium Content |
| 23 | 19: Flex Games | SHS!A24 | The Classics - Season 1 |
| 24 | 20: Party Fowl | SHS!A25 | The Classics - Season 1 |
| 25 | 21: Road Rules | SHS!A26 | The Classics - Season 2 |
| 26 | 22: Winter Queen | SHS!A27 | The Classics - Season 2 |
| 27 | 23: Quest Rewards | SHS!A28 | The Classics - Season 2 |
| 28 | 24: The Holiday Party | SHS!A29 | The Classics - Season 2 |
| 29 | 25: Tom Prince's Carol | SHS!A30 | The Classics - Season 2 |
| 30 | Football: Big Man On Campus | SHS!A31 | Football |
| 31 | 26: New Year's Kiss | SHS!A32 | The Classics - Season 2 |
| 32 | Hector's Guide To Girls | SHS!A33 | The Classics - Premium Content |
| 33 | 27: Prank Wars | SHS!A34 | The Classics - Season 2 |
| 34 | 28: Boot Camp Breakout | SHS!A35 | The Classics - Season 2 |
| 35 | Love Potion Fun Pack | SHS!A36 | The Classics - Premium Content |
| 36 | 29: Guys Versus Wild | SHS!A37 | The Classics - Season 2 |
| 37 | 30: Proof | SHS!A38 | The Classics - Season 2 |
| 38 | 31: The Crosstown Races, Part One | SHS!A39 | The Classics - Season 2 |
| 39 | 32: The Crosstown Races, Part Two | SHS!A40 | The Classics - Season 2 |
| 40 | 33: The Break Up | SHS!C2 | The Classics - Season 2 |
| 41 | 34: Andy Cannelloni, P.I. | SHS!C3 | The Classics - Season 2 |
| 42 | 35: Fair Catch | SHS!C4 | The Classics - Season 2 |
| 43 | 36: The Cheer-Lationship | SHS!C5 | The Classics - Season 2 |
| 44 | 37: The Prince Plot, Part One | SHS!C6 | The Classics - Season 2 |
| 45 | 38: The Prince Plot Part Two | SHS!C7 | The Classics - Season 2 |
| 46 | 39: Prom Night | SHS!C8 | The Classics - Season 2 |
| 47 | 40: The Graduation List | SHS!C9 | The Classics - Season 2 |
| 48 | 41: When Howard Met... | SHS!C10 | The Classics - Season 2 |
| 49 | The New Girl | SHS!C11 | The New Girl - Season 1: Cheerleading Crush |
| 50 | 42: Spirit Week | SHS!C12 | The New Girl - Season 2: Howard's Choice |
| 51 | 43: Love and War | SHS!C13 | The New Girl - Season 2: Howard's Choice |
| 52 | 44: Green With Kenji | SHS!C14 | The New Girl - Season 2: Howard's Choice |
| 53 | 45: Foreign Exchange | SHS!C15 | The New Girl - Season 2: Howard's Choice |
| 54 | 46: Dance Dance Revelation | SHS!C16 | The New Girl - Season 2: Howard's Choice |
| 55 | 47: Party Crashers | SHS!C17 | The New Girl - Season 2: Howard's Choice |
| 56 | 48: Sam's Formation, Part One | SHS!C18 | The New Girl - Season 2: Howard's Choice |
| 57 | 49: Sam's Formation, Part Two | SHS!C19 | The New Girl - Season 2: Howard's Choice |
| 58 | Football: Halloween | SHS!C20 | Football |
| 59 | 50: Surviving Pet Society | SHS!C21 | The New Girl - Season 3: Sam's Past |
| 60 | 51: Halloween: In Colt Blood | SHS!C22 | The New Girl - Season 3: Sam's Past |
| 61 | 52: Quiz-aster | SHS!C23 | The New Girl - Season 3: Sam's Past |
| 62 | 53: Twinstigators | SHS!C24 | The New Girl - Season 3: Sam's Past |
| 63 | 54: Long Distance Relation-Trip | SHS!C25 | The New Girl - Season 3: Sam's Past |
| 64 | 55: Denni and Raven's Thanksgiving | SHS!C26 | The New Girl - Season 3: Sam's Past |
| 65 | Pranksgiving | SHS!C27 | The New Girl - Premium Content |
| 66 | 56: The Truth About Colt, Part One | SHS!C28 | The New Girl - Season 3: Sam's Past |
| 67 | 57: The Truth About Colt, Part Two | SHS!C29 | The New Girl - Season 3: Sam's Past |
| 68 | Holiday Cheer | SHS!C30 | The New Girl - Premium Content |
| 69 | 58: A Very Tom Prince Holiday | SHS!C31 | The New Girl - Season 4: Holiday Fun |
| 70 | 59: Bringing Home Christmas | SHS CoD 1!A2 | The New Girl - Season 4: Holiday Fun |
| 71 | 60: New Year's Date | SHS CoD 1!A5 | The New Girl - Season 4: Holiday Fun |
| 72 | 61: School Ski Trip | SHS CoD 1!A6 | The New Girl - Season 4: Holiday Fun |
| 73 | 62: The Reluctant Matchmaker | SHS CoD 1!A7 | The New Girl - Season 4: Holiday Fun |
| 74 | 63: How to Fight Nerdy | SHS CoD 1!A8 | The New Girl - Season 4: Holiday Fun |
| 75 | 64: The Kim-Provised First Date | SHS CoD 1!A9 | The New Girl - Season 4: Holiday Fun |
| 76 | 65: Valentine's Dates | SHS CoD 1!A10 | The New Girl - Season 4: Holiday Fun |
| 77 | 66: Queen of Hearts | SHS CoD 1!A11 | The New Girl - Season 5: School Rebellion |
| 78 | Football: Valentine's Carnival | SHS CoD 1!A12 | Football |
| 79 | 67: Basketball Woes | SHS CoD 1!A13 | The New Girl - Season 5: School Rebellion |
| 80 | 68: Spring Break Up | SHS CoD 1!A14 | The New Girl - Season 5: School Rebellion |
| 81 | 69: Wilson High's Demise | SHS CoD 1!A15 | The New Girl - Season 5: School Rebellion |
| 82 | Football: King of Spring Break | SHS CoD 1!A16 | Football |
| 83 | 70: The New Regime | SHS CoD 1!A17 | The New Girl - Season 5: School Rebellion |
| 84 | 71: Officer Monte's Ridealong | SHS CoD 1!A18 | The New Girl - Season 5: School Rebellion |
| 85 | 72: Trapped in the Classroom | SHS CoD 1!A20 | The New Girl - Season 5: School Rebellion |
| 86 | 73: School Rebellion | SHS CoD 1!A21 | The New Girl - Season 5: School Rebellion |
| 87 | 74: Good Chemistry | SHS CoD 1!A22 | The New Girl - Season 6: Prom |
| 88 | 75: Anger Management | SHS CoD 1!A23 | The New Girl - Season 6: Prom |
| 89 | 76: Sink or Swim | SHS CoD 1!A24 | The New Girl - Season 6: Prom |
| 90 | 77: Tough Guy on Campus | SHS CoD 1!A25 | The New Girl - Season 6: Prom |
| 91 | 78: Justin for President | SHS CoD 1!A26 | The New Girl - Season 6: Prom |
| 92 | 79: Return of the Astrid | SHS CoD 1!A27 | The New Girl - Season 6: Prom |
| 93 | 80: Erik's Date | SHS CoD 1!A28 | The New Girl - Season 6: Prom |
| 94 | 81: Breaking News | SHS CoD 1!A29 | The New Girl - Season 6: Prom |
| 95 | 82: Broken Prom-ises, Part 1 | SHS CoD 1!A30 | The New Girl - Season 6: Prom |
| 96 | 83: Broken Prom-ises, Part Two | SHS CoD 1!A31 | The New Girl - Season 6: Prom |
| 97 | Best Party Ever | SHS CoD 1!A32 | The New Girl - Premium Content |
| 98 | 84: Spike Must Graduate | SHS CoD 1!A33 | The New Girl - Season 6: Prom |
| 99 | 85: Howard's Summer Bummer | SHS CoD 1!A35 | The New Girl - Season 6: Prom |
| 100 | Fourth of July Flashback | SHS CoD 1!A36 | The New Girl - Premium Content |
| 101 | 1: Freedom Festival | SHS CoD 1!A37 | The New Girl - Season 7: Zoe's Departure |
| 102 | 2: Girls Night In | SHS CoD 1!A39 | The New Girl - Season 7: Zoe's Departure |
| 103 | 3: Camping Trip Visions | SHS CoD 1!A40 | The New Girl - Season 7: Zoe's Departure |
| 104 | 4: French Connection, Paris Part 1 | SHS CoD 1!D2 | The New Girl - Season 7: Zoe's Departure |
| 105 | 5: French Kiss, Paris Part 2 | SHS CoD 1!D3 | The New Girl - Season 7: Zoe's Departure |
| 106 | 6: French Finale, Paris Part 3 | SHS CoD 1!D4 | The New Girl - Season 7: Zoe's Departure |
| 107 | 7: A College Date | SHS CoD 1!D5 | The New Girl - Season 7: Zoe's Departure |
| 108 | Gossip Files | SHS CoD 1!D6 | The New Girl - Premium Content |
| 109 | 8: Hector Versus Hector | SHS CoD 1!D7 | The New Girl - Season 7: Zoe's Departure |
| 110 | 1: Back to School | SHS CoD 1!D8 | The New Girl - Season 8: Ben's Rise |
| 111 | 2: Homecoming Princesses | SHS CoD 1!D9 | The New Girl - Season 8: Ben's Rise |
| 112 | Sam Small Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 113 | Sam Medium Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 114 | Sam Large Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 115 | Sara Small Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 116 | Sara Medium Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 117 | Sara Large Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 118 | Taylor Small Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 119 | Specials | SHS CoD 1!D9 | The New Girl - Premium Content |
| 120 | Taylor Large Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 121 | Zoe Small Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 122 | Zoe Medium Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 123 | Zoe Large Vote Package | SHS CoD 1!D9 | The New Girl - Premium Content |
| 124 | 3: Ben's Blowup | SHS CoD 1!D10 | The New Girl - Season 8: Ben's Rise |
| 125 | 4: Big Shoes to Phil | SHS CoD 1!D11 | The New Girl - Season 8: Ben's Rise |
| 126 | 5: Homecoming, The Game | SHS CoD 1!D13 | The New Girl - Season 8: Ben's Rise |
| 127 | 6: Homecoming, The Dance | SHS CoD 1!D14 | The New Girl - Season 8: Ben's Rise |
| 128 | 7: Nerd No More | SHS CoD 1!D15 | The New Girl - Season 8: Ben's Rise |
| 129 | 8: Halloween: The Second Kiss, Part One | SHS CoD 1!D16 | The New Girl - Season 8: Ben's Rise |
| 130 | 1: Halloween: The Second Kiss, Part Two | SHS CoD 1!D17 | The New Girl - Season 9: Cheer Revolution |
| 131 | What Happened To Colt, Part 1 | SHS CoD 1!D18 | The New Girl - Premium Content |
| 132 | 2: Cheerevolution, Part One | SHS CoD 1!D20 | The New Girl - Season 9: Cheer Revolution |
| 133 | 3: Cheerevolution, Part Two | SHS CoD 1!D21 | The New Girl - Season 9: Cheer Revolution |
| 134 | 4: Double Date | SHS CoD 1!D22 | The New Girl - Season 9: Cheer Revolution |
| 135 | 5: Thanksgiving Surprise | SHS CoD 1!D23 | The New Girl - Season 9: Cheer Revolution |
| 136 | 6: Taylor the Nerd | SHS CoD 1!D24 | The New Girl - Season 9: Cheer Revolution |
| 137 | 7: Secret Santa, Part One | SHS CoD 1!D25 | The New Girl - Season 9: Cheer Revolution |
| 138 | 8: Secret Santa, Part Two | SHS CoD 1!D26 | The New Girl - Season 9: Cheer Revolution |
| 139 | 1: Christmas Break | SHS CoD 1!D27 | The New Girl - Season 10: Colt, Reformed |
| 140 | 2: Christmas Exchange | SHS CoD 1!D28 | The New Girl - Season 10: Colt, Reformed |
| 141 | Holiday Short Stories | SHS CoD 1!D29 | The New Girl - Premium Content |
| 142 | The Super New Girl | SHS CoD 1!D30 | The New Girl - Premium Content |
| 143 | 3: New Year's Parties | SHS CoD 1!D31 | The New Girl - Season 10: Colt, Reformed |
| 144 | 4: This is Spartan | SHS CoD 1!D32 | The New Girl - Season 10: Colt, Reformed |
| 145 | 5: Clash of the Immortals | SHS CoD 1!D33 | The New Girl - Season 10: Colt, Reformed |
| 146 | The Mistletoe Match | SHS CoD 1!D34 | The New Girl - Premium Content |
| 147 | New Year's Connection | SHS CoD 1!D34 | The New Girl - Premium Content |
| 148 | A Tom Prince New Year's Eve | SHS CoD 1!D34 | The New Girl - Premium Content |
| 149 | Officer Monte's New Year's Bash | SHS CoD 1!D34 | The New Girl - Premium Content |
| 150 | Christmas in Helzeroth | SHS CoD 1!D34 | The New Girl - Premium Content |
| 151 | 6: Valentine's Dilemma | SHS CoD 1!D35 | The New Girl - Season 10: Colt, Reformed |
| 152 | 7: A Spartan Love Story, Part 1 | SHS CoD 1!D36 | The New Girl - Season 10: Colt, Reformed |
| 153 | 8: A Spartan Love Story, Part 2 | SHS CoD 1!D37 | The New Girl - Season 10: Colt, Reformed |
| 154 | 1: 300's A Crowd | SHS CoD 1!D38 | The New Girl - Season 11: The Spartan Games |
| 155 | Amanda's Valentine's Day | SHS CoD 1!D39 | The New Girl - Premium Content |
| 156 | 2: The Contestants | SHS CoD 1!D40 | The New Girl - Season 11: The Spartan Games |
| 157 | 3: The Spartan Games, Part One | SHS CoD 1!D41 | The New Girl - Season 11: The Spartan Games |
| 158 | 4: The Spartan Games, Part 2 | SHS CoD 1!G2 | The New Girl - Season 11: The Spartan Games |
| 159 | The Super New Girl 2 | SHS CoD 1!G3 | The New Girl - Premium Content |
| 160 | 5: The Spartan Games, Part 3 | SHS CoD 1!G5 | The New Girl - Season 11: The Spartan Games |
| 161 | 6: Eyes on the Prize | SHS CoD 1!G7 | The New Girl - Season 11: The Spartan Games |
| 162 | 7: Faceplace Zero | SHS CoD 1!G8 | The New Girl - Season 11: The Spartan Games |
| 163 | 8: Real Life Hero | SHS CoD 1!G9 | The New Girl - Season 11: The Spartan Games |
| 164 | Special: April Fools | SHS CoD 1!G10 | The New Girl - Premium Content |
| 165 | 1: Photo Op | SHS CoD 1!G11 | The New Girl - Season 12: The Election |
| 166 | 2: The Candidates | SHS CoD 1!G12 | The New Girl - Season 12: The Election |
| 167 | The Super New Girl 3: The Sinking Schools | SHS CoD 1!G13 | The New Girl - Premium Content |
| 168 | 3: The Endorsement | SHS CoD 1!G14 | The New Girl - Season 12: The Election |
| 169 | 4: The Last Straw | SHS CoD 1!G15 | The New Girl - Season 12: The Election |
| 170 | 5: The Campaign Trail | SHS CoD 1!G16 | The New Girl - Season 12: The Election |
| 171 | 6: Sara The TV Star | SHS CoD 1!G17 | The New Girl - Season 12: The Election |
| 172 | 7: Ballot Breakup | SHS CoD 1!G18 | The New Girl - Season 12: The Election |
| 173 | 8: Nice Girl Unleashed | SHS CoD 1!G19 | The New Girl - Season 12: The Election |
| 174 | 1: The New Head Cheerleader | SHS CoD 1!G20 | The New Girl - Season 13: Howard's Goodbye |
| 175 | Special: Father's Day | SHS CoD 1!G21 | The New Girl - Premium Content |
| 176 | The Super New Girl 4: Reign of Dyre | SHS CoD 1!G22 | The New Girl - Premium Content |
| 177 | 2: Date Auction | SHS CoD 1!G23 | The New Girl - Season 13: Howard's Goodbye |
| 178 | 3: Howard's Last Day | SHS CoD 1!G25 | The New Girl - Season 13: Howard's Goodbye |
| 179 | 4: Wilson Strikes Back | SHS CoD 1!G26 | The New Girl - Season 13: Howard's Goodbye |
| 180 | 5: Swim Team Trip | SHS CoD 1!G27 | The New Girl - Season 13: Howard's Goodbye |
| 181 | 6: The Island Party | SHS CoD 1!G28 | The New Girl - Season 13: Howard's Goodbye |
| 182 | 7: Howard's College Tour | SHS CoD 1!G29 | The New Girl - Season 13: Howard's Goodbye |
| 183 | 8: A Kingston King | SHS CoD 1!G30 | The New Girl - Season 13: Howard's Goodbye |
| 184 | Special: The Storm, Part 1 | SHS CoD 1!G31 | The New Girl - Premium Content |
| 185 | Special: The Storm, Part Two | SHS CoD 1!G32 | The New Girl - Premium Content |
| 186 | Special: Getting Over Howard | SHS CoD 1!G33 | The New Girl - Premium Content |
| 187 | Surviving High School: The Novel | SHS CoD 1!G34 | The New Girl - Premium Content |
| 188 | Surviving High School: The Novel (Extended), then (Complete) | SHS CoD 1!G34 | The New Girl - Premium Content |
| 189 | Special Novel Chapter | SHS CoD 1!G34 | A New Start - Premium Content |
| 190 | Season 1: A New Start | SHS CoD 1!G36 | A New Start - Season 1: A New Start |
| 191 | 1: Howard's Return | SHS CoD 1!G37 | A New Start - Season 2: Howard's Return |
| 192 | 2: Swim Team Retreat, Part 1 | SHS CoD 1!G38 | A New Start - Season 2: Howard's Return |
| 193 | 3: Swim Team Retreat, Part 2 | SHS CoD 1!G39 | A New Start - Season 2: Howard's Return |
| 194 | 4: Howard's Secret | SHS CoD 1!G40 | A New Start - Season 2: Howard's Return |
| 195 | 5: Psych Project, Subject: Owen | SHS CoD 2!A2 | A New Start - Season 2: Howard's Return |
| 196 | 6: Psych Project, Subject: Paige | SHS CoD 2!A3 | A New Start - Season 2: Howard's Return |
| 197 | 7: The Halloween Dance, Part 1 | SHS CoD 2!A4 | A New Start - Season 2: Howard's Return |
| 198 | 8: The Halloween Dance, Part 2 | SHS CoD 2!A5 | A New Start - Season 2: Howard's Return |
| 199 | 1: Basketball Tryouts | SHS CoD 2!A7 | A New Start - Season 3: The Dance Dilemma |
| 200 | 2: The Dance_Dilemma, Part 1 | SHS CoD 2!A8 | A New Start - Season 3: The Dance Dilemma |
| 201 | 3: The Dance Dilemma, Part 2 | SHS CoD 2!A9 | A New Start - Season 3: The Dance Dilemma |
| 202 | 4: Paige's Thanksgiving Party | SHS CoD 2!A10 | A New Start - Season 3: The Dance Dilemma |
| 203 | Magic School: Book 1 | SHS CoD 2!A11 | (none) |
| 204 | 5: The Snow Ball, Part 1 | SHS CoD 2!A12 | A New Start - Season 3: The Dance Dilemma |
| 205 | 6: The Snow Ball, Part 2 | SHS CoD 2!A13 | A New Start - Season 3: The Dance Dilemma |
| 206 | 7: A Fallon Family Christmas | SHS CoD 2!A14 | A New Start - Season 3: The Dance Dilemma |
| 207 | Magic School: Book 2 | SHS CoD 2!A15 | (none) |
| 208 | 8: Holiday Special | SHS CoD 2!A16 | A New Start - Season 3: The Dance Dilemma |
| 209 | 1: Full Court Pressure | SHS CoD 2!A17 | A New Start - Season 4: Love and Basketball |
| 210 | 2: Showcase Sabotage, Part 1 | SHS CoD 2!A18 | A New Start - Season 4: Love and Basketball |
| 211 | 3: Showcase Sabotage, Part 2 | SHS CoD 2!A19 | A New Start - Season 4: Love and Basketball |
| 212 | 4: Girl Trouble | SHS CoD 2!A20 | A New Start - Season 4: Love and Basketball |
| 213 | 5: Paige and Owen's Valentine's Outing | SHS CoD 2!A21 | A New Start - Season 4: Love and Basketball |
| 214 | 6: Anti-Valentine's Day | SHS CoD 2!A22 | A New Start - Season 4: Love and Basketball |
| 215 | 7: The Art Showcase | SHS CoD 2!A23 | A New Start - Season 4: Love and Basketball |
| 216 | 8: Sectionals | SHS CoD 2!A24 | A New Start - Season 4: Love and Basketball |
| 217 | 1: The Play | SHS CoD 2!A25 | A New Start - Season 5: Spring Break Romeo |
| 218 | 2: Casting Call | SHS CoD 2!A26 | A New Start - Season 5: Spring Break Romeo |
| 219 | O.M.G.! It's St. Patrick's Day! | SHS CoD 2!A27 | A New Start - Premium Content |
| 220 | 3: Paige Against The Machine | SHS CoD 2!A28 | A New Start - Season 5: Spring Break Romeo |
| 221 | 4: The Show Must Go On | SHS CoD 2!A29 | A New Start - Season 5: Spring Break Romeo |
| 222 | 5: Owen's Eleven | SHS CoD 2!A30 | A New Start - Season 5: Spring Break Romeo |
| 223 | 6: Perfect Paige | SHS CoD 2!A31 | A New Start - Season 5: Spring Break Romeo |
| 224 | Romeo and Juliet | SHS CoD 2!A32 | A New Start - Premium Content |
| 225 | 7: Debutante Dance, Part 1 | SHS CoD 2!A33 | A New Start - Season 5: Spring Break Romeo |
| 226 | 8: Debutante Dance, Part 2 | SHS CoD 2!A34 | A New Start - Season 5: Spring Break Romeo |
| 227 | 1: Ready, S.E.T., Go | SHS CoD 2!A35 | A New Start - Season 6: The Talent Show |
| 228 | 2: Cheer Off | SHS CoD 2!A36 | A New Start - Season 6: The Talent Show |
| 229 | 3: How to Date a Nerd | SHS CoD 2!A37 | A New Start - Season 6: The Talent Show |
| 230 | 4: This Friday Night | SHS CoD 2!A38 | A New Start - Season 6: The Talent Show |
| 231 | 5: The Newest Cheerleader | SHS CoD 2!A40 | A New Start - Season 6: The Talent Show |
| 232 | 6: Talent Search | SHS CoD 2!A41 | A New Start - Season 6: The Talent Show |
| 233 | 7: Talent Show | SHS CoD 2!D2 | A New Start - Season 6: The Talent Show |
| 234 | 8: Graduation Stories | SHS CoD 2!D3 | A New Start - Season 6: The Talent Show |
| 235 | 1: Summer Beginnings | SHS CoD 2!D4 | A New Start - Season 7: Summer Showdowns |
| 236 | 2: Admit Weekend | SHS CoD 2!D5 | A New Start - Season 7: Summer Showdowns |
| 237 | 3: Sorority Showdown | SHS CoD 2!D6 | A New Start - Season 7: Summer Showdowns |
| 238 | 4: Rehearsal Dinner | SHS CoD 2!D7 | A New Start - Season 7: Summer Showdowns |
| 239 | 5: Wedding Smashers | SHS CoD 2!D8 | A New Start - Season 7: Summer Showdowns |
| 240 | 6: College Stories | SHS CoD 2!D9 | A New Start - Season 7: Summer Showdowns |
| 241 | The Conned Artist, Part 1 | SHS CoD 2!D10 | A New Start - Premium Content |
| 242 | The Conned Artist, Part 2 | SHS CoD 2!D11 | A New Start - Premium Content |
| 243 | 7: Game Of Cones, Part 1 | SHS CoD 2!D12 | A New Start - Season 7: Summer Showdowns |
| 244 | 8: A Clash of Queens | SHS CoD 2!D14 | A New Start - Season 7: Summer Showdowns |
| 245 | Magic School: Book 3 | SHS CoD 2!D15 | (none) |
| 246 | 1: Troublemakers | SHS CoD 2!D16 | Troublemakers - Season 1: Origins |
| 247 | 2: Dog Days | SHS CoD 2!D17 | Troublemakers - Season 1: Origins |
| 248 | 3: The Fashionista | SHS CoD 2!D18 | Troublemakers - Season 1: Origins |
| 249 | 4: Spencer's Story | SHS CoD 2!D19 | Troublemakers - Season 1: Origins |
| 250 | 5: The Breakup | SHS CoD 2!D20 | Troublemakers - Season 1: Origins |
| 251 | 6: The Pumpkin Farmer's Daughter | SHS CoD 2!D21 | Troublemakers - Season 1: Origins |
| 252 | 7: The Float | SHS CoD 2!D22 | Troublemakers - Season 1: Origins |
| 253 | 8: The Unusual Suspects | SHS CoD 2!D23 | Troublemakers - Season 1: Origins |
| 254 | College Scavenger Hunt | SHS CoD 2!D24 | Troublemakers - Premium Content |
| 255 | 1: The Tutors | SHS CoD 2!D25 | Troublemakers - Season 2: Holiday Hearts |
| 256 | 2: Homecoming Kiss | SHS CoD 2!D26 | Troublemakers - Season 2: Holiday Hearts |
| 257 | 3: A Troublemaker's Thanksgiving | SHS CoD 2!D27 | Troublemakers - Season 2: Holiday Hearts |
| 258 | 4: Nate's Revenge | SHS CoD 2!D28 | Troublemakers - Season 2: Holiday Hearts |
| 259 | 5: Getaway | SHS CoD 2!D29 | Troublemakers - Season 2: Holiday Hearts |
| 260 | Troublemakers 2: Holiday Hearts | SHS CoD 2!D30 | Troublemakers - Season 2: Holiday Hearts |
| 261 | Troublemakers 3: Secrets Exposed | SHS CoD 2!D31 | Troublemakers - Season 3: Secrets Exposed |
| 262 | 1: The Kimi Dates | SHS CoD 2!D39 | Troublemakers - Season 4: Troublemakers |
| 263 | 2: Just the Four of Us | SHS CoD 2!D40 | Troublemakers - Season 4: Troublemakers |
| 264 | 3: Kimi Strikes Back | SHS CoD 2!G2 | Troublemakers - Season 4: Troublemakers |
| 265 | 4: Prom | SHS CoD 2!G3 | Troublemakers - Season 4: Troublemakers |
| 266 | Battle of the Schools: Guy | SHS CoD 2!G5 | (none) |
| 267 | Battle of the Schools: Girl | SHS CoD 2!G5 | (none) |
| 268 | Series Finale | SHS CoD 2!G6 | Troublemakers - Season 4: Troublemakers |
| 269 | Sierra's Challenge | SHS CoD 2!G7 | (none) |
| 270 | Lauren's Story | SHS CoD 2!G8 | (none) |
| 271 | Peter's Story | SHS CoD 2!G9 | (none) |
| 272 | Matteo's Date | SHS CoD 2!G10 | (none) |
| 273 | Magic School: Book 4 | SHS CoD 2!G11 | (none) |

## Cause of Death

Episodes On Demand sorts Cause of Death's list the same ways as SHS's (owner, 2026-12-05; `reference/COD_SPLIT_SORT_PLAN.md`).
Its order is `packages/cod/src/exp_runtime/cod/reading_order.py`.

- **The order:** the spreadsheet's CoD columns: B, E and H on "SHS CoD 1", then the same on "SHS CoD 2". That is 168
  entries, 204 library titles once each pack is listed beside its split stories.
- **How entries were matched:**
  - Chapters ("V2C1: Tough Love") by Volume and number, under Split Packs' titles (`cod/split_table.py`). Only one
    name differs: "Sins of the Father" is "Chapter Three: Sins of the Fathers".
  - A Volume set's own title goes just before its first chapter, for a library that hasn't split it.
  - Interludes ("V9 Interlude") by Volume:
    - V9-V11: "Volume N Interlude".
    - V13: Interlude: Perfect Getaway.
    - V14: Madness In Orbit.
    - V15: The Days We Remember.
    - V16: Promises and Compromises.
  - Side stories by name and part ("Side Stories 1: Fallon and Young" is Side Stories: Fallon And Yeong, Part 1).
  - "Side Stories 1/2: Halloween Special: Dead Man Walking" are the two Halloween Special episodes.
  - "Retreats and Advances" is Short Story: Retreats and Advances.
- **Collections:** each collection is followed by its stories in pack order, so a split or unsplit library reads in
  the same place. Love and Bullets' first story is the Now Airing Special, so it comes first there, not by its date.
  The Christmas Curse follows A Fallon Family Christmas when the CoD library holds it.
- **Left out of the spreadsheet:**
  - April Fools: The Break-Up goes in by its date, after Volume 13's fourth chapter.
  - March of Madness: A Good Day and Volume 14 Prologue carry the Volume 13 set's date, which would place them inside
    Volume 14. They are placed by hand: after Volume 13's last chapter, and just before Volume 14's first.
  - The Claire Hart cases stay out (decision 2). They come last, a group for each game.
- **Headers:** one per Volume, with its store name: Volume 1: The Maskmaker, 2 The Connoisseur, 3 The Hunter, 4 Zero, 5
  Hand of Justice, 6 Mad Stranger, 7 The Ladykiller, 8 The Kraken, 9 Livewire, 10 Nightmare, 11 The Salazars, 12 The
  Boogeyman, 13 Spinnerette, 14 The Firstborn, 15 The Cleaners, 16 Ronin. The split Volume 8 Preview opens Volume 8's.
  Side stories and collections open none: they sit under the Volume they're read in and name their category on their
  second line.
- **A-Z** files a chapter by its name ("Chapter Three: Prey" under P).
