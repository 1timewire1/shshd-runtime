# SHS mini-game contracts and asset schemas

Revision: 2026-09-13. Reference: Android SHS 1.0.9, `lib/armeabi/libshs09.so`,
SHA-256 `b17aa4c71bc46666d414cafae6fac92bbcd755f3dcccd73975cf05f4a119665b`.
Addresses below are Ghidra virtual addresses with image base `0x10000`.
The three mini-game families in this dispatcher are services **71, 94, 96**.
Translated games add their own: [New Rules' arena](NEW_RULES.md), the
[X360 games](X360.md#minigames) and [SHS '11's](SHS11.md#minigames);
[Surviving Hollywood's](HOLLYWOOD.md) play as these and BREW's catch game.
Their rules run independently of pygame and return results to the original
KiWi instruction stream. This is an implemented subset of the original engine,
not a claim of complete episode support or verified pixel/frame equivalence.

## 1. Common conventions

Arguments and table members are signed 16-bit KiWi words. Table addresses are
**word addresses**, not byte offsets or resource IDs. Packed KiWi strings are
Latin-1 bytes, high byte then low byte per word, terminated by NUL; dynamic
references `0x7ff5..0x7fff` address the engine's eleven string slots. See
[VM_SPEC.md](VM_SPEC.md) for addressing, stack frames and yield suspension.
`raw(ref)` resolves text only; `text(ref)` additionally applies substitutions.
List strings use literal `|` separators; a trailing whitespace-only field becomes
an empty last entry. Word matching is case-sensitive byte matching.

Each game owns its generated state, scores, active timers, input phase and audio
requests. Rendering must not consume random numbers or choose outcomes. The
pending VM frame remains intact until the terminal callback. Time is in integer
milliseconds in this engine; native panels use floating-point milliseconds.
Football and grid updates cap each supplied frame interval at 250 ms. Service
71 does not have that cap. Desktop focus loss and the gear menu suspend active
time. Ordinary input does not invent a result to dismiss an unfinished game;
the optional skip cheat below is an explicit user-selected override.

| Service | Return in VM R | Other callback effects |
| --- | --- | --- |
| 71 | Score, narrowed to signed 16-bit | Writes UI result cell 0 to the same word |
| 94 | Home score minus away score, narrowed to signed 16-bit | Stores both final scores for service 95; UI result cells unchanged |
| 95 | Home score if selector is 1, otherwise away score | Immediate query; the runtime rejects a query before scores have been established |
| 96 | 1 if score meets/exceeds the target, otherwise 0 | UI result cells unchanged |

Evidence: `000add90`, `000b10d8`, grid virtual result method `000c1bc4`, football
completion `000c0310`, dispatcher cases 94–96. Native football writes
application offsets `+0x6aaec/+0x6aaf0`, which correspond to scene offsets
`+0x1c0c/+0x1c10` with the scene at application `+0x68ee0`.

### Instructions on the bottom bar

shshd-runtime puts one line of instructions on the bottom bar of the translated games' mini-games, as the original word choices
and football have theirs (`minigame_footer.py`; the words are this player's, for touch, mouse or controller). It follows the
game: "Click to continue" on New Rules' pages and SHS '11's tutorials, nothing once time is up. Name entry has one too, but not
while the on-screen keyboard shows. Games drawn without the bar have none: Claire Hart's rounds, Word Grid and SHS '11's games in
its look, and High School Story's bubbles.

### Optional minigame skips

**Options › Play Aids › Ask to Skip Mini-Games** (Options → Cheats → Skip
mini-games in the Android menus) is an authored feature, disabled by default
and saved separately from Choice Hints. Before **each** service-71, 94 or 96
minigame, the shared player (desktop, iOS and Android) uses the native
system-menu skin to offer **Win**, **Lose** and **Play** (or each outcome the
story has; see below).
Timers, introductory animation and game input wait for this decision. A native
scene reveal may finish first. Choosing Play releases the original entry gate
and saves that decision for the current call; resuming it does not prompt
again. The next minigame gets a new prompt, even in the same scene. Existing
saves already in play are not interrupted.

shshd-runtime: where the prompt offers each outcome its story has (word games,
the BREW catch game, the New Rules arena, the X360 slot machine, SHS '11's
games), those outcomes are worked out on a worker thread from a copy of the
session (`Desktop._search_outcomes`). One done within 0.1 s opens the prompt at
once; a slower one stands in with service 91's loading band (its native 0.4 s
delay and 0.4 s entrance) until it is ready, the game held as under the prompt.
Undo's restart, which answers Play, waits for it instead (owner, 2026-11-07:
M.A.S.H. 3 and 4's catch prompts took 2 s on the g54).
Undo starts a game over only once it has had a move since the story reached it
or Undo landed on it; before that, Undo goes back one, as it does at the skip
prompt (`Desktop._undo_restarts`, 2026-12-08: with the prompt off, each Undo
restarted the game it had just landed on).

This covers SHS football and word grids, plus the four-option word-selection
game shared with CoD. The inspected CoD collection contains service-71 calls;
its services 94/96 are not SHS minigames. Ordinary choices, including timed
services 1/4, character selection and unknown services never receive this
prompt and cannot be completed by `Session.skip_minigame()`.

Skip outcomes deliberately override normal play, then use its existing VM
callback: word selection returns a perfect game's score for success and **0**
for failure, including result cell 0 and any queued native scene transition.
Service 71 supplies no success target. shshd-runtime (ROADMAP 3.30,
2026-11-29): the success score is every pick in the quiz's time at HD's pace
(`WordGame.best_score`: a pick every 1.3 s, 16 for a 20 s quiz), never under
the lowest score of the story's best outcome as Choice Hints' previews find it,
and never under 15 (the most they try) where they can't tell
(`WordGame.skip_score`). It was the maximum signed word, 32767, which a Creator
story that shows the score printed. The episode still decides how to interpret
the score; every translator's pass mark (6) is under it.
Football preserves starting scores where possible, puts the requested winner
at least a touchdown ahead within 0–32767, and updates both service-95 scores.
Grid skipping returns **1/0** directly, including a requested failure of a
zero-target tutorial. Football/grid callbacks leave UI result cells unchanged.

Initial setup uses the usual random draws; skipping does not simulate rounds
or consume their future random draws. Subsequent script execution and native
scene transitions keep their own effects. The optional `minigame_started`
pending-action flag is validated as a boolean and needs no save-version bump.

## 2. Random streams

There are **two independent streams**. Both are saved with the session.

### 2.1 Choice-panel libc stream

```text
state:u48 initially 0x1234abcd330e
state = (state * 0x5deece66d + 0xb) & ((1 << 48) - 1)
next() = state >> 17
below(n) = next() % n              # n > 0
```

The service-71 mini-game choice panel uses `lrand48`, including its shuffles. This matches
the Bionic/POSIX default state and the recovered native calls. First outputs:
`851401618, 1804928587, 758783491, 959030623`. The runtime starts this stream at
the default for each new session; it does not emulate a single libc stream
shared with other episodes and all application panels.

### 2.2 Football/grid engine stream

```text
state:u32 initially CPU process clock in microseconds, low 32 bits
product = state * 0x41c64e6d + 0x3039  # retain full product
state = product & 0xffffffff
value = signed32((product >> 16) & 0xffffffff)
next() = abs(value)
below(n) = next() % n
signed_below(n) = below(n) with sign chosen by a SECOND next() & 1
```

Evidence: seed constructor `0004c248`, initializer `00126fa8`, generator
`00122554`, wrappers `0004c1bc/000b1394/000b13f8`. This is **not** ANSI rand's
15-bit result. Seed 1 produces `16838` then `1507104382`; stored states are
`1103527590` and `2524885223`. Native explicit seed 0 maps to `0xaaaaaaaa`;
the native default constructor passes -1 to select `clock()`. Python's explicit
`NativeRandom(state)` accepts an already initialized state for saved replay.
Native signed `abs(INT_MIN)` overflow is not emulated. Service 27 and ordinary
choice shuffling (service 4, `000aeee4`) share this stream; the latter consumes
one draw per option. See [ENGINE_ABI.md](ENGINE_ABI.md#46-services-14-ordinary-choices).
Other engine random services and their application-wide lifetime remain outside
this implementation.

## 3. Service 71: timed word choices

```text
word_game(
  a1:raw_text_ref,          # supplied title; this helper replaces it with empty title
  a2:raw_text_ref,          # instructions/description
  a3:raw_text_ref,          # positive choices, pipe-separated
  a4:raw_text_ref,          # negative choices, pipe-separated
  a5:s16,                  # total duration, milliseconds
  a6:s16,                  # character ID
  a7:s16,                  # portrait mode
  a8:s16                   # refresh counter, milliseconds
)
```

The supported configuration requires at least two positive entries, three
negative entries and positive duration. Native rejection loops assume those
list lengths; malformed configurations remain explicit stops here. This fork
also takes exactly two negative entries, where the fourth entry is always
positive: BREW's word games always show two of each ([BREW.md](BREW.md)).

A deal samples one positive index and two distinct negative indices. A random
bit selects the fourth entry's category; rejection sampling avoids reusing an
index from that category. Then **twenty pairs of random indices in `[0,4)`**
are swapped. Entry identity is by list index, so equal text in different list
positions is not deduplicated. The four weights remain attached to their text.

Input is ignored during the first 400 ms. A selected positive/negative item adds
`+1/-1`, clamps score to zero, requests sound `8001/8002` in SHS or `8003/8004`
in CoD, deals again and starts the 200 ms label transition. Its value is not a
story choice index. Expiry uses
`remaining_ms < 0`, strictly: at exactly zero the frame remains pending. The
refresh counter is decremented and saved, but the inspected Android tick does
not redeal when it expires. Do not add an automatic reshuffle based on that
counter. Evidence: `000af010`, `000afee8`, `000af32c`, `000ae4f4`, `000b06bc`.

Presentation reuses choice skins and portrait masks, with 37-pixel minimum rows,
original timer art `708/709` and skin timer/score pieces. The ordinary choice
screen's layout is described in [UI_FIDELITY.md](UI_FIDELITY.md).

## 4. Service 94: football

### 4.1 Frame and tables

| Argument | Meaning |
| --- | --- |
| a1, a2 | First/second half duration in seconds. If a1 ≤ 0 start in half 2; if a2 ≤ 0 after a positive first half finish after half 1 |
| a3, a4 | First-half offense/defense play-table word addresses |
| a5, a6 | Second-half offense/defense tables |
| a7, a8 | Overtime offense/defense tables |
| a9 | Address of six raw text references, in the same interleaved order as the six supplied tables |
| a10 | Boolean: first possession is offense when true, defense when false. Second half reverses that initial possession |
| a11, a12 | Team selectors, low byte; localized team labels use selectors 1–9 |
| a13, a14 | Starting field positions for home/away possession |
| a15, a16 | Initial home/away scores |
| a17 | Enable special defensive block code -6 |
| a18, a19 | Enable bonus pass/run codes 6/7 |
| a20 | Boolean selecting coach art: frame `!bool(a20)` in atlas 290 |
| a21, a22 | Optional raw additional offense/defense instructions; -1 means absent |

```text
play_table := play_row* + 0x7ffe
play_row  := code:s16, base_yards:s16, variation:s16, weight:s16
```

Native storage reserves ten seven-word expanded records plus a terminator per
table; only four input words per row come from KiWi. The runtime bounds tables
to ten rows, checks codes and nonnegative weights, and requires an eligible
positive-weight ordinary outcome. Native internally groups offense tables
before defense tables; the Python model retains the frame's interleaved order.
Evidence: dispatcher 94, `000bc144`, `000c0050`, `000bdf7c`.

| Code | Outcome | Atlas 290 signed frame |
| --- | --- | --- |
| 1 / 2 | Run / pass | -47 / -53 |
| 3 / -3 | Block/ordinary defensive yardage | -41 |
| 4 / -4 | Turnover | -59 |
| 5 / -5 | Field goal attempt | -45 |
| 6 / 7 | Bonus pass / run | -54 / -48 |
| -1 / -2 | Opponent run / pass | -51 / -57 |
| -6 | Special block, zero yards | -42 |

### 4.2 Selection and timers

Nine targets use centers `(60,160,260) × (220,300,380)`, in row order, with
top-down 320×480 coordinates. Inclusive input bounds are `x ± 35`,
`y - 53 .. y + 17`, independent of the sprite's scale. Invisible waiting and
finished targets reject input. Initial help accepts a touch strictly after
3500 ms; subsequent help uses 900 ms. Acknowledgement has an 800 ms exit;
play starts after a 2400 ms countdown. Additional supplied help is shown when
applicable. Help, feedback, possession changes and result panels pause play time.

For each target, draw a weighted eligible code, derive yardage, then draw hold
time `800 + below(2)*500` and initial delay `below(1200)`. Code -4 is eligible
only on zero-based down 2 or 3; code 5 only on down 3; code -5 only on down 3
with `65 < position < 95`. Disabled 6/7/-6 map to 2/1/-3 **after** weighted
selection. Yardage looks up the first row for the mapped code, falling back to
the first table row. Variation is `sign(variation)*below(abs(variation))` and
is exclusive of the bound. ±4, ±5 and -6 have zero yardage without that draw.

```text
1 wait(delay) -> 2 grow(500) -> 3 hold(800 or 1300)
3 -> 4 shrink(500) -> 5 grow-worst(500) -> 6 worst
3 -> 6 directly if already the worst code AND yards; retain elapsed time
all targets in 6 and each elapsed >= 500 -> 7 shrink -> 8 finished at 600
all targets finished -> apply worst automatically
```

Overshoot is discarded on the timed transitions except the direct 3→6 branch.
The common worst is the first minimum-ranked generated target: turnover 4
ranks -200, turnover -4 ranks +200, special block -6 ranks 0, bonus 6/7 ranks
yards+5, and other plays rank by yards. Choosing a visible target commits its
current outcome immediately. Evidence: `000bce84`, `000bccdc`, `000b467c`,
`000b45d8`, `000bf300`, `000bf450`, `000b1f6c`, `000bfae8`, `000bc2ec`.

### 4.3 Drives and completion

Positive yards move position toward 0; negative yards toward 100, clamped to
that range. Bonus offense codes add five yards. Touchdowns occur at position 0
on offense or 100 on defense and award seven points. Four plays without a
touchdown cause a possession change; this mini game has no simulated
ten-yard first-down rule. Turnovers switch possession immediately after feedback.
Touchdowns and successful kicks restart at the receiving side's supplied
starting position. Scores wrap as signed 16-bit values.

For field goal distance `d` (position on offense, 100-position on defense), the
native threshold is `min(.99, 1 - log(d)/3.9120230674743652)` for `0<d<50`,
otherwise `.99`, stored as float32. With `r=below(10000)/10000`, the kick succeeds
when `r >= threshold`, awarding three points. Otherwise native failure variants
split at `r/threshold > .9`. This unusual formula is retained as recovered.

A separate internal performance score adds twice the yards, ±70 for a
touchdown, +10 for a defensive turnover or -50 for an offensive turnover. It
is saved but is **not** the service-94 return. A half ending mid-play resolves
that play and its feedback. A tied second half starts sudden-death overtime,
with no play clock, initially on offense. The first scoring result ends overtime.
After result presentation and exit the callback stores the match scores and
resumes KiWi. Evidence: `000b78c8`, `000b618c`, `000c0310`.

Feedback uses an 800 ms entrance, 300 ms shine and a hold of 0 ms for ordinary
yards/turnovers or 800 ms for touchdowns, kicks and half results. Additional
messages add 100/100/300/hold stages, followed by an 800 ms exit (`000b4db4`).
The messages, localized team/score labels, camera interpolation, play animations,
fonts, help panels and four-step countdown are implemented and specified in
[FOOTBALL_UI.md](FOOTBALL_UI.md). The final 960 ms exit timer is modeled;
its original overlay and the other remaining differences are listed below.

## 5. Service 96: word and picture grids

### 5.1 Frame

| Argument | Meaning |
| --- | --- |
| a1 | Overall play duration, seconds |
| a2 | Target score |
| a3, a4 | Per-board deadline and correct-answer time bonus, milliseconds |
| a5, a6 | Background variant and base resource ID |
| a7..a10 | Left character/expression, right character/expression |
| a11 | Shuffle problem order if exactly 1 |
| a12, a13 | Problem count and ten-word problem table address |
| a14 | Show between-round feedback if exactly 1 |
| a15, a16 | Success/failure substituted text references, read when feedback enabled |
| a17, a18 | Picture-symbol count and two-word symbol table address |
| a19, a20 | Tutorial count and seventeen-word tutorial table address |

```text
problem[10] = width, height, heading_ref, prompt_ref, valid_words_ref,
              alphabet_ref, highlight_starts, advance_after_one, minimum_starts, id
symbol[2]   = byte_character, asset_id
tutorial[17]= title_ref, body_ref, text_position, tap_to_advance, hide_board,
              width, height, heading_ref, prompt_ref, valid_words_ref,
              highlight_starts, fixed_board_ref, show_hints, animate_board,
              timed_tutorial, failure_next, success_next
```

Problem and tutorial text is substituted, except fixed-board bytes are raw.
Target-word lists use `000cccd0`, which trims bytes 0x00–0x20 at each field's
ends through `0005f838` and omits empty fields. This differs from the choice
list parser. An empty reference produces zero target words, not one empty
word. The native delimiter loop also stops when at most one byte remains after
`|`: `cat|x` yields only `cat`, while `cat|x ` keeps both words after trimming.
Duplicates and the order of retained words are preserved.

An ID of -1 uses 1001; the inspected native loop does not increment that default.
The problem loop ends after adding a record whose alphabet is exactly
`"inspirem"` (`00098344`/`0005edd8`: equality, not substring search).
Tutorial title/body references can be negative; absent body disables its text
position, tap and hide flags. Fixed boards have `width` bytes per row separated
by one byte, normally newline or `|`. Untimed, tap-to-advance instruction pages
may have zero target words and zero valid starting cells; they display the
fixed board and advance on a tap without awarding points. Playable puzzles
still require valid target words.

Tutorial branches are table indices, or -2 to finish tutorials. Shipped untimed
instruction pages also use -1 for their unused failure branch. The runtime
accepts that value only when the tutorial timer is disabled; it does not treat
-1 as a transition or an instruction to skip a page. The selected link is still
checked by `next_problem`, matching `000d01a4`'s direct branch selection.
Finishing tutorials clears their score before the real game.
The application suppresses already-seen tutorials; the current runtime stores
that flag per session and preserves it across the session's script changes.

Football Star scene 25011, service 96 at PC 4578, supplies three generated
problems and sixteen tutorial records. Records 3, 10 and 13 have empty target
lists; the instruction pages use unused failure links of -1. The parser and
validation support these records, including timeout → explanation → hinted
retry paths, without changing the VM arguments, scores or random stream.

### 5.2 Boards, paths, scoring

Dimensions are 1..5 with at most 25 cells. Native storage is column-major with
a five-row stride; the Python API/save uses row-major `row*width+column`.
Eight neighboring cells may be joined, including diagonals, without reusing a
cell. Search order is down, up, down-right, right, up-right, down-left, left,
up-left. Valid starting cells are enumerated column first, then row.

Generation makes up to fifteen attempts. Each attempt clears the board,
chooses target words and tries random neighbor walks, committing only complete
words; each next step draws independent signed offsets in [-1,1]. Out-of-bounds
steps retry without consuming the sixteen-collision allowance. Empty cells
are filled from the alphabet in row order. If too few valid starts exist,
fallback fills cyclically from the alphabet and repeatedly shuffles cells,
traversing columns first. Problem-order shuffling avoids immediately repeating
the previous problem at the start of a new cycle. The runtime bounds placement,
fallback and DFS work to reject pathological input rather than hang.

Mouse down starts a trace; moves extend to adjacent cells. A complete target
word submits immediately, without waiting for release. Previously consumed
starting cells cannot score again on that board. Each success scores
`100 * (number of starts already consumed + 1)`; subsequent words from distinct
starts therefore award 100, 200, 300, etc. Normally it consumes that start and
adds the supplied time bonus, capped by the per-board deadline. An ordinary
`advance_after_one` problem ends immediately instead; fixed tutorials consume
starts and use the time bonus. Invalid release clears the trace and requests
8109, throttled for 250 ms; success requests both 8110 and 8111. Letters remain
in place after a success. Picture grids use the same byte/path rules, replacing
glyphs via the supplied resource map.

### 5.3 Lifecycle

| Phase | Meaning / transition |
| --- | --- |
| -2 | Initial wait, 1000 ms |
| -1 | Ready, 1500 ms |
| 0 | Initial tutorial board entry, 2800 ms |
| 6 | Target-score announcement, 1600 ms |
| 2 | Board entry, 1800 ms; native permits input in this phase |
| 1 | Active board; overall clock runs only outside tutorials; round clock runs outside tutorials or for a timed tutorial |
| 3 | Optional round feedback, 1100 ms |
| 4 | Board change, 800 ms, then phase 2 (or 6 on tutorial completion) |
| 5 | Time-up/results sequence; main 4200 ms counter with 2600 and 4600 ms overlays |
| 7 | Final exit, 960 ms, then boolean callback |

Tutorial dialogue has a separate entry timer. A `tap_to_advance` tutorial accepts
acknowledgement instead of tracing. Between-board phases suspend both clocks.
Overall expiry clears active dragging. The renderer uses the native projected
cell geometry: 450-unit squares, 72-unit gaps, 30-degree tilt, camera depth
-3000/-3400/-3800 depending on dimensions. Initial pointer hits use a full cell;
continuation uses a 65% inset. Fast motion does not interpolate skipped cells
in the current frontend. Exact native interpolation behavior remains to compare.

Evidence: dispatcher 96; record builders `000cd014/000cce44/000ccf0c`;
generation `000cb570/000c536c/000c512c/000c4318`; input `000d08fc/000cf228/000cf35c`;
scoring `000c3874`; transitions `000d01a4/000cfb30`; tick `000d1124`;
camera `000cc398/000c7ef8/000c7f98/0004e114`.

### 5.4 As SHS '11's Memory

With **Options → Play Aids → Use '11's Memory for Word Grid** on (this player's own, off by default), a letter grid plays as SHS '11's Memory instead, and returns the grid's own result. See [SHS11.md](SHS11.md#memory-in-place-of-letter-grids) for which grids qualify. The story can't tell the difference, and a grid with pictures, or one Memory can't hold, stays a grid.

## 6. Sprite-atlas and glyph-font payload schemas

These are **separate** from the ARGB image packs in [UI_ASSETS.md](UI_ASSETS.md).
Read numeric resources directly from the user's APK/episode bank; do not use
PNG-conversion filenames as resource identifiers. Multi-byte fields below are
**big-endian**. `s8/s16` are signed, and counts must be nonnegative.

```text
SpriteAtlas {
  flags:u8
  frame_capacity:s16
  sequence_count:s8
  if sequence_count > 0 {
    sequence_base:s16
    total_sequence_entries:s16
    sequences[sequence_count] {
      count:s8
      delta[count]: (flags & 4 ? s16 : s8)
      # actual frame reference = sequence_base + delta
    }
  }
  composite_count:s16
  total_parts:s16
  composites[composite_count] {
    count:s8
    parts[count] {
      reference:(flags & 1 ? s16 : s8)
      x:(flags & 2 ? s16 : s8)
      y:(flags & 2 ? s16 : s8)
    }
  }
  transform_count:s16
  transforms[transform_count] { frame:s16, transform:s8 }
  coordinate_scale:s16
  atlas_side:s16
  frame_count:s16
  frames[frame_count] {
    atlas_x:s16, atlas_y:s16,
    logical_width:s16, logical_height:s16,
    stored_width:s16, stored_height:s16
  }
  pixels:byte[atlas_side * atlas_side * 4]  # A,B,G,R per pixel
}
```

Multiply atlas x/y by coordinate_scale. Nonnegative references name literal
frames; negative references name composite `~reference`. Parts retain signed
offsets and painter order and may reference other composites. The decoder
checks totals/extents and bounded acyclic composite expansion. Pixel upload
reverses ABGR to RGBA. Current rasterization requires logical and stored sizes
to match; scaled-storage variants reject explicitly. Transform codes 0..7 use
the same flip/rotation convention documented for image packs. Other native
flags and playback of atlas sequences are not fully implemented.

```text
AtlasFont {
  space_width:s8
  style:u8
  tracking:s8
  glyph_count:s16
  glyph_height:s8
  glyphs[glyph_count] { byte:u8, atlas_x:s16, atlas_y:s16, width:s8 }
}
```

Glyph images come from a paired SpriteAtlas. Missing ASCII/Latin-1 letter case
falls back to the opposite case. The grid's blue letter image/metrics are
resources `522/523`; tile/arrow sprites are atlas `446`. Football uses atlas
`290`, including nested field markings, play symbols, coach art and number
glyphs. Evidence: atlas `000507b8/000503dc`, font `000538ac`.

The service-96 renderer now uses its own paired fonts `510/511`, `512/513`,
`516/517` and `522/523`, rather than generic dialogue labels. Tutorial panels
use atlas 446 frames 45–47, measured paragraphs and the record's top/center/bottom
position. Portraits, cloud borders, headings, the time/score HUD, bottom word
list and banners follow the recovered native layout. See [GRID_UI.md](GRID_UI.md)
for coordinates, font metrics, animation contracts and the validation boundary.

## 7. Saves, verification and remaining fidelity work

Save version **3** embeds the complete typed game dataclasses under
`engine.word_game`, `engine.football`, or `engine.word_grid`, exactly one matching
the pending service. It also records both random states, football scores,
tutorial history and queued/active dialogue notices. Generated options, boards,
consumed starts, selection path, targets, animation phases and clocks are saved;
loading never redraws them randomly. Version 1/2 saves acquire new defaults;
an old stopped 71/94/96 frame is initialized using its retained original args.
Historical random draws absent from an old save cannot be reconstructed.

Version **7** additionally preserves grid decorative time, active banner state
and outgoing board faces. Version 1–6 grid saves migrate with zero decorative
time and no reconstructed banner/outgoing faces, retaining the generated board,
selection, score, random generator and VM state. Full field schemas and native
evidence are in [GRID_UI.md](GRID_UI.md#saved-presentation-and-verification).

Version **8** adds football's camera/HUD positions, decorative time, distinct
localized message IDs/values and outgoing play effects. Older football saves
retain their recorded feedback and game state; absent camera history starts at
the saved field position. See [FOOTBALL_UI.md](FOOTBALL_UI.md#saved-presentation-and-verification).

Version **18** preserves grid tile pop/glint clocks and fragment bursts. Eight
fragments per selected tile consume twelve native engine RNG draws each, up to
twenty active bursts. Rendering does not draw randomness. Older saves retain
their existing gameplay/RNG state and start the missing effects inactive.

Version **22** preserves grid score flights/pending and displayed counters,
and football touchdown stars. Home touchdowns now consume 450 engine RNG
draws to create 50 stars. Rendering consumes none. Old saves start these
missing effects inactive without reconstructing historical random draws.

Service 88 queues a substituted notification for the next dialogue, with the
original Pajama Hip S font, rising letters and length-dependent fade
(`0009c814/0009c750`). This shared path handles post-game notifications and stat
changes without changing their scripted results. The lifetime is
`165*(source_length+1)+300` ms; dialogue input dismisses it even on a reveal/page
tap. See the [notification specification](STORY_SERVICES.md#dialogue-notifications-service-88).

Tests cover libc and native random vectors, choices and score clamps, held VM
frames, callback/result-cell differences, diagonal paths and cell reuse, generated
solvable grids, tutorial transitions, football target decay and no-input outcomes,
weighted-code remapping, downs, turnovers, touchdowns, sudden death, save/replay,
malformed saves, actual user-supplied script frames, original atlas decoding,
resized mouse coordinates and pause/focus gating. These are implementation and
native-derived rule checks; no running-original frame trace has been compared.

Remaining differences include football internal score-flight reachability,
the full audio timeline (see [FOOTBALL_UI.md](FOOTBALL_UI.md)), native GL
depth precision/edge sampling and uncommon overlay-reuse boundaries. Native
minigame exit fades, football shadows/final-score sound, float32 grid fragments,
per-pixel depth, selection opacity, highlight shuffles, per-cell clocks and
the deferred outgoing-board generation path are now modeled;
see [GRID_UI.md](GRID_UI.md) for isolated native checks and save migration.
Integer clocks may differ from fractional native frame deltas at floating-point
boundaries. Fonts outside the recovered glyph path use existing APK bitmap fonts,
but not every native font-object parameter. Random generators and speaker fonts
now persist across episodes in the same application process; other native
widget lifetimes remain partial. Full visual fidelity remains a requirement.

shshd-runtime: saves taken while a minigame plays.
- **The 60 s autosave waits** while any minigame or New Rules arena screen is up
  (`application.AUTOSAVE_HELD`), and runs on the first frame after it closes; leaving
  the app still saves at once (owner, 2026-11-16: the save's ~110 ms cost a visible
  stall on the g54 during the Diss Battle).
- **Every game's state is typed for the loader:** a save's dataclasses are checked
  field by field against their annotations, with no int-for-float leeway. A clock that
  can hold whole or fractional milliseconds, such as the X360 turntable's 50/3 ms
  frames, is declared `float | int` (owner, 2026-11-16: Diss Practice's arm at rest,
  -1 in a float field, made Undo at its start fail). `test_x360_diss` runs its state
  through the loader at every frame.

The translated games' own rules, results and skip outcomes are in their documents:
[New Rules' arena](NEW_RULES.md), the [X360 games](X360.md#minigames), including the
Diss Battle, and [SHS '11's](SHS11.md#minigames).

Unimplemented surrounding engine services remain explicit stops. Service 91's
loading timer and service 99's native stub have since been recovered; Football
Star now enters its first match through the loading screen and returns to
dialogue after both halves. See [STORY_SERVICES.md](STORY_SERVICES.md).
Assets, local previews, original episodes,
native decompilations and saved games are excluded from distributable packages.

## 8. Endless mini-games (shshd-runtime)

**On** since 2026-12-30 (owner, for v1.3.0; off from 2026-12-26 until then, for tuning). `mini_games.py` says whether this
section's games, the next one's rounds and their page are offered: `"mini_games": false` in settings.json, which no menu
shows, turns them off. Off, the chooser has no Mini-Games button, stories keep no games to play again, the
test channel's `endless` and `replays` say so, and backups and syncs from the device carry no scores. What was kept
before stays in the library, and a backup or sync that brings some is still taken in.

`exp_runtime/arcade.py` (ROADMAP 3.81) plays one mini-game over and over, each round asking for a higher score, until a
round's target is missed. Eleven games (`GAMES`), started from the game chooser's Mini-Games page (MAIN_MENU.md) or the test
channel (`endless GAME [new]`).

- **The one-game episode.** `ArcadeResources` is an episode made in memory whose scripts are written as they're asked for
  (`ArcadeRun.program`): a page saying what the round asks for (service 33), the game's own service, then service 10 to the
  next script, whose text depends on how the round went. The end page is a choice (service 1), Play Again or Done. It plays
  in the ordinary story window, so nothing is drawn or controlled anew.
- **Words** are `arcade_words.py`'s own themed list (672 words), so Word Grid and Memory need no episode installed. Every
  word is dealt before one comes round again. Headings are two short lines (12 and 10 letters at most, as the grid's
  screen fits) and never name one of their words. A Word Grid board has every word it lists, from one cell each: one on a
  4 x 4 board, two on a 5 x 5. Its rows ask for that with a start count of -1 (`word_grid.EVERY_WORD`), which no story's has.
- **Curves** (2026-12-27, replacing the first ones by eye). `tools/endless_players.py` plays every game from what its screen
  shows, at four levels (casual, regular, good, expert: how long each takes to see, find and reach, and how often it slips).
  Each level scores much the same in every round, so where a run ends is where the targets pass that score: `CLIMB` puts
  them at a casual player's middle score at round 3, a regular one's at 6, a good one's at 10 and an expert's near 16,
  with a straight line between and on past the last.

  | Game | Round 1 | 3 | 6 | 10 | 16 | What else a round changes |
  | --- | --- | --- | --- | --- | --- | --- |
  | Word Grid, 45 s | 500 | 800 | 1,400 | 2,200 | 3,300 | A word's bonus time 5 s down to 2, 5 x 5 boards from round 5, a board's time 10 s down to 6 |
  | Memory, 60 s | 90 | 130 | 210 | 290 | 350 | Faster letters, longer words |
  | Reflex, 60 s | 335 | 380 | 465 | 565 | 650 | Icons flash 300 ms down to 120, more skulls, fewer single bars |
  | Jewel Puzzle, 60 s | 100 | 180 | 340 | 560 | 900 | - |
  | Diss Practice, 60 s | 500 | 1,500 | 4,500 | 14,000 | 32,000 | - (the game's own pass is 5,000) |
  | Rhythm, 40 s | 15 | 50 | 225 | 825 | 2,475 | - |
  | DJ Fever, 40 s | 15 | 90 | 390 | 1,300 | 3,100 | - |
  | Dance Steps, Beat Boxing, 40 s | 45 | 120 | 270 | 670 | 1,330 | - |
  | Thought Bubbles, 60 s | 60 | 85 | 110 | 150 | 200 | Faster and bigger waves, three targets from round 5 |
  | Catch | 45 | 55 | 59 | 64 | 74 | One more good item and two more bad, sooner and faster (`SPEEDS`, `INTERVALS`), through its three ways of moving |

  Rhythm, DJ Fever and Diss Practice depend most on the deal: one player's scores there can differ tenfold between rounds
  (a ring that fills with bent notes, a combo lost early). New Rules' four games ask each round for
  the next of their own ten grades (`EndlessArena.grade`; the sequences from the second), so the page and the dial agree, and
  past the tenth for as much more again each round.
  Catch's orbit kind is all but unplayable past a speed of about 400, so it barely gets faster. Thought Bubbles' words are `arcade_words.SYNONYMS`, 40 packs of ours, no word in two.
- **New Rules' games** run the library's own code from the add-on (`Script.call_library`: the arguments, SAVE_RETURN, a jump
  to the game's entry). There's no one screen to complete, so `ArcadeSession.tick` takes the round's score from the panel as
  it closes. The tutorial offer and intro come in the first round only.
- **Apart from stories.** `Session.arcade` marks a run. The app makes no save, autosave, screenshot, read lines, finished
  mark or trophy of it, shares no names or stores with it, and Skip Mini-Games, Skip Ahead, Undo, Choice Hints and "Use
  '11's Memory for Word Grid" don't apply.
- **Kept** in the library's `arcade.json`: each game's best run (highest total) and the run left partway, which goes on from
  the start of its round. The page's Reset Scores forgets them all (`ArcadeStore.reset`).
- **Every round's score** (owner, 2026-12-28; for the tuning) is added to the
  library's `arcade-log.jsonl`: the game, round, score, target, whether it was reached, and the seed. Only where settings.json
  has `"mini_games": true`, so no player's library gathers one. Reset Scores, backups and restores leave it alone, and a Sync of the whole library carries it; a round with the test channel on is marked.
  `tools/round_scores.py` tells the scores a game and round at a time, from a library or a phone (`--adb`), and clears the log
  (`--clear DIRECTORY`, a copy kept there).

## 9. Episode Rounds (shshd-runtime)

ROADMAP 3.81 (owner, 2026-12-25; all open from the start since 2026-12-30): the episodes' own mini-games, each played on its own from
the Mini-Games page or the episode's info card (`replays.KINDS`; Endless' games are among them, as a story's have their own words
and scores to pass).

- **The table.** `rounds_data.py` holds, for each episode, its rounds and the way to each: a random seed and the answers to the
  story's decisions, a character each, with where in the scripts a round's name is. Numbers and digests only, no story text.
  An episode is known by its file's digest (`rounds.episode_key`), or for a split one its pack's and its number; builds with
  the same scripts share a line. `tools/export_rounds.py` makes it: `find` plays each episode until every place its scripts
  open a mini-game has been found, `shorten` leaves out of the longest ways what they don't need, `write` writes the table, and
  `verify` follows every way in a library. Run them again when a translated story changes. A New Rules story's word games for
  apps without the arena, and an SHS one's for apps without the word grid, are nobody's rounds here.
- **Getting there.** `replays.reach` plays the story headlessly along the way (`rounds.Drive`) off the UI thread and checks that
  the round is the one meant. Nothing is saved for it but the best score; a round that took over `SLOW` seconds keeps its save too,
  so the next time is at once. Most take under a quarter of a second on a PC, The Bright Lights' last ones about 20.
- **Rounds the table lacks** (a Creator story's, High School Story's, a build nobody had) are kept as a story opens them:

- **Keeping one.** `ReplayKeeper` skips what the table has. Most stories build a game's settings as they run, so what's kept is the whole game as Undo keeps it
  (`Session.snapshot`), in the library's `replays/` with a list, `index.json`: 11 to 40 KB each. `ReplayKeeper.look` runs each
  frame and keeps a game the first time it comes up. An episode's games are told apart by where the script opens them, and
  a quiz's by its words too. One of New Rules' arena is taken as its panel opens and kept once its ring shows which
  game it is. Failing to keep one never stops the story.
- **Playing one.** `ReplaySession` is the story there with new random numbers and the game's own service answered again, so it's
  dealt afresh with today's settings (Round Style, Power-Ups). Where the story would go on, a script of its own shows the
  score, Play Again and Done. Football's best is the widest margin, a leash only won or lost.
- **Apart from stories**, as an Endless run is (`Session.arcade`), and with no Decision Tree or Faceplace. It earns no
  trophies, a Claire Hart case's from its rounds included, though the round's save is the case's own.
- **Its list** is read as Endless' scores are (`arcade.read_games`): damaged, it's set aside as `.corrupt` and starts afresh;
  one that can't be read just now, or a newer version's, is left alone and nothing is kept meanwhile. Neither file ever
  makes a library's folder.
- **Going.** An episode's games go when it's deleted, and with Delete All Saves; a newer build with the same scripts takes
  them over, as it does the saves. Reset Scores clears their bests and keeps the games.
- **Waiting.** Games of an episode the library lacks (a backup restored before it's imported) wait for it, unlisted.

## 10. Backups and Sync (shshd-runtime)

Endless' scores and Episode Rounds go with a game's progress (`minigame_progress.py`): in a progress bundle, `mini_games.json`
(both lists) and each kept game's save at `replays/<key>.json.gz`. A round of the table goes as its best alone (`way`): the other
device reaches it by itself.

- **Back Up Progress** takes them all, or inside a game, that game's: a replay is its episode's game's, and Endless' scores
  are SHS's own, whichever game's art they use. **Restore Progress** puts them back as they were; a backup without any
  leaves the device's alone. Damaged ones are refused before anything changes.
- **Sync** (with Saved Games & Trees) adds and never takes away: the better best of the two devices, the run left partway with
  the higher total, and the kept games the receiver lacks. So a "before sync" backup needn't hold any.
  A run played to its end stays ended: each device remembers the seeds of its last 20 (`ended` in the scores), so the other's
  copy of it doesn't come back.
- **Older versions.** v1.2.2 and earlier refuse files they don't know. A bundle with mini-games is version 3
  (`progress_bundle.MINI_GAMES_VERSION`), which they leave out of their Restore list; one without is the same as before. In a
  sync the receiver's hello says what it takes (`takes`, `ReceiveHost.TAKES`), and an older one, which says nothing, is
  sent the rest without them. One that knows `held` says, once both people agreed, which kept games it has: those go without
  their saves, for their bests alone. The protocol is still 4.
