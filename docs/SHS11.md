# Surviving High School '11

*Surviving High School '11* is EA Mobile Montréal's J2ME game from 2010. It tells five of the smartphone stories again in flat-colour vector art, with its own two minigames. This fork translates those stories into `.exp` episodes on the SHS presentation, with the minigames ported.

None of the game's code runs here, and no file of it ships with the runtime: `tools/translate` reads the player's own jars.

**In the library:** five stories, pack 31600, tagged SHS11, in their own category, all needing the [`shs11` addon](ADDONS.md#shs11-surviving-high-school-11).

| Story | Reached lines | Lines the smartphone twin doesn't have |
| --- | --- | --- |
| Best Party Ever | 991 | 66 |
| The New Girl | 434 | 31 |
| Foreign Exchange | 309 | 24 |
| Lost Recipe | 441 | 17 |
| Secret Ingredient | 361 | 18 |

Those counts are floors, from a harness that took a few random paths rather than every one. Episode numbers follow '11's order, with Best Party Ever first.

## Building

```sh
python tools/translate/translate.py shs11 --art IT_480X800_JAR --english N73_JAR --sounds KG800_JAR --out OUT_DIR
python tools/translate/translate.py shs11 --english N73_JAR --story "The New Girl" --twin THE_NEW_GIRL_EXP --italian IT_480X800_JAR --out OUT_DIR
```

The first writes the addon (`shs11.py`). All the big builds hold the same art at different sizes and the images hold no text, so the sharpest build serves every language, here the Italian 480 × 800 one. Its English text comes from the N73 build and its sounds from the KG800 build. The second writes a story (`shs11_story.py`), and needs the smartphone twin for the fallbacks below (the standard smartphone episode the table was written from, as in `SHS Standard Episodes`: an SHS HD copy's scripts can differ, and the fallbacks are read at fixed places in the twin's, so a copy with no game there is refused); with `--italian`, it carries '11's Italian too ([below](#italian)). It also lists the smartphone music it has no place for, which belongs to scenes '11 cut. Stories are at version 4 (version 1 had no Italian; version 3 drops the polls' network-fees warning, which no line showed; version 4 writes the Italian's … as three dots, which every font has), and The New Girl at version 5: its gym practice has '11's middle result when a lost grid still had a word spelled (version 5), and its call menu as a loop (`retry_loops`). A caller who doesn't pick up calls the menu's function again, which calls the next caller's, so each unanswered call kept 8 words on the stack and about 126 in a row overflowed it (found by the 3.44 follow-up's replays, 2026-12-18). The translator makes that call a tail call and holds each caller's count change until the menu's outermost call returns, where the original's unwinding would have made it. 30 random routes, half leaning on unanswered calls, play line for line as before, and 7,300 unanswered calls in a row keep the stack at 14 words. The other stories with such a call (New Rules' Making Some Dough and The Wrong Side of Town, BREW '07's Rock Band Part 2) never go deeper than 58 of the stack's 1024 words.

## How a story is translated

'11's machine, script queue and scene tables match SHS's, so each story keeps its scripts, with every host call rewritten for SHS's services (`HANDLERS` in `shs11_story.py`). A few things differ underneath:

- **Numbers.** An unset '11 number reads -1 and an SHS one 0, and the scripts test for -1, so a number is stored plus one.
- **Relationships.** '11's values 0-3 show 4-1 skulls and 4-7 show 1-4 smileys, or hearts for one chosen character. SHS's key 407 shows the same icons from negative numbers up.
- **Minigames.** Each game plays [Memory or Reflex](#minigames) with Use Translated Mini-Games on. Otherwise it plays what the smartphone has at that spot, or a letter grid of '11's words.
- **Sound.** Effects stay '11's own, along with its one sound channel and its relationship sounds and icons. With **Smartphone Music** on, the smartphone's music plays too, placed by the lines it comes before. '11's own music is almost nothing: one real tune and ten short cues.

## Italian

Each story carries '11's own Italian inside its file (resource 6, [SCHEMA.md](SCHEMA.md#episode-languages-extension-shshd-runtime); owner, 2026-11-17), shown when General's **Preferred Language** is Italiano (owner, 2026-11-18; until then an '11 Language of its own), in the HD presentation only, as the DSi's languages are. The episode list shows the Italian titles (*Un party memorabile*, *La nuova ragazza*, *Scambio culturale*, *La ricetta perduta*, *L'ingrediente segreto*), and switching takes effect from the next line.

`shs11_italian.py` reads an Italian build (1.36.76 480 × 800; 1.37.32 has the same text). Its scripts are the N73's programs with translated text: 24 of the 30 match instruction for instruction, and six differ by one instruction each. The two are aligned by what they push (a text's address can be packed in one build and a word in the other), and each text an aligned push reads is paired; a table's texts (a shop's priced options, a quiz's questions) pair in order between those. A line translated two ways takes the second by the line before it. From the same build: the cast's names (`Zia Cathy`, `Presentatore`), the titles and blurbs, Memory's own words (`ELFO`), Memory's and Reflex's boxes and the look picker's title. A name entry's default stays as it is (the Italian build's is a placeholder).

What has no Italian original is this fork's own translation (`OWN`, `GRIDS` in `shs11_italian.py`): the stand-in word games and grids from the smartphone twins (Use Translated Mini-Games off), each grid's words within its 16-letter board, and the translator's own few strings (`Fai la tua scelta!`, the closing page). Played headless on six random paths each, every line the stories showed in Italian was translated but for names and interjections that read the same.

## Minigames

[ENGINE_ABI.md](ENGINE_ABI.md#54-shs-11s-minigames-shshd-runtime-services-219-and-220) has the calls, and `shs11_games.py` the rules, from the jars' code. Both games run on a 3 × 3 grid with a clock ring, a score ring and usually 60 seconds. The result is **2** at 98% of the target or more, **1** above 75%, else **0**. Each shows its tutorial once per app launch, as '11's flags do, and a skipped game doesn't count as having shown it.

**Memory.** A word's cue line and banner appear, then its letters flash one at a time into random cells. The rest are bad boxes. Every cell turns to `?`, and the player picks the letters' cells from memory. Each letter scores 10, picking them in spelling order adds a Spelling Bonus of 20, and a bad box costs 5 seconds and the bonus.

**Reflex.** Nine icons deal into the grid over and over. Each is the scene's right icon, its wrong icon or a skull, with 1 to 3 bars. Picking moves a gauge by that many bars, and a skull resets it.

### Use Word Grid Skin

This Add-Ons switch, off by default, draws both games in the HD word game's look (`desktop_shs11_hd.py`) instead of '11's. It needs HD's art.

With the skin, sounds are HD's word game sounds, chosen by ear by the owner (`GRID_SOUNDS`):

| In the game | Plays |
| --- | --- |
| A wrong pick | 8109 |
| A word without its bonus | 8001, 8111 |
| A finished word | 8110, 8111 |
| Time up | 8113 |
| A right pick, in Reflex | 8001 |

### Memory in place of letter grids

**Options → Play Aids → Use '11's Memory for Word Grid**, off by default, plays Memory wherever an SHS episode has a letter grid (service 96). It's our own idea: '11 only swapped a grid for Memory once. It needs only HD's art or the addon, and these games always have the skin when HD's art is there. It carries its own instructions, reworded for touch screens.

`grid_memory` leaves a grid alone if it has pictures, a word that won't fit the 9 tiles, no score to reach, or a very short time. A round takes '11's usual points and its middle speed. The target is 75% of what a steady pace would score through the grid's own time. The story still gets the grid's own result: reached or not.

## Not done

- **Lost downloads.** President's Day and Fitting In don't survive.
- **Hidden code mode.** '11 has one (hold 0 for 3 seconds). This fork's [Skip Ahead](MAIN_MENU.md) is an all-games version of its code 4687. Its others aren't ported.
