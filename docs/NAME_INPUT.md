# Name entry: services 17 and 40

Reference: Android 1.0.9 `libshs09.so`. The user reports an identical
iOS/Android game interface. The renderer reads the player's APK; no original
artwork, font metrics, screenshots, or native code are distributed.

The Android contract below remains unchanged. IPA playback uses the inspected
iOS layout-46 panel and Pajama Hip 24 for entered text/cursor, with installed-font
fallback when necessary. Its UIKit alert uses the desktop message skin. See
[IPA.md](IPA.md#platform-specific-ui) for evidence and compatibility limits.

## VM and editing contract

Both services select UI factory type 15. `000d4440` stores the substituted
title, prompt, and default at panel `+0x84`, `+0x90`, and `+0x9c`. The call
remains suspended, with all arguments intact, until confirmation.

`000d3cb0` processes one typed byte:

1. Accept ASCII `A–Z`, `a–z`, or `0–9` only.
2. Require the current length to be less than 16.
3. Require the **existing name's measured width plus the cursor's measured
   width** to be strictly less than 240 logical pixels, before appending.
4. Lowercase a newly typed uppercase letter when the current name is nonempty.
   The first character's case and the supplied default remain unchanged.

The width fields are `state+0x518e8` (name label `+0x130`) and
`state+0x53030` (cursor label `+0x130`). They are unkerned advances, not an
inset or the proposed new string's ink bounds. Consequently a final accepted
character can cross the threshold. `00085b54` selects font registry entry 8
for the name, confirmed in ARM instructions where the decompiler loses that
argument. The cursor is registry entry 12. These details supersede the
initial approximations in `CONTINUING.md`; the caller's constant 20 is not
the interactive length limit.

Backspace removes the final byte. Return with nonempty text sets the submit
flag (`000d3de0`); the update handler `000d3ae8` invokes the callback.
Empty Return hides the virtual keyboard without resuming. Callback
`000d3f5c` copies the name to dynamic string slot 0 and host last-input,
then resumes with handle `0x7ff5`. It does not write a numeric result cell.

`text_input.py` supplies the pure character helper and confirmation validator.
`Session.answer()` rejects empty, non-ASCII, unsupported-character, overlength,
and overwidth values before changing any host or VM state. A programmatic answer
is a complete value, so it retains its supplied case; only interactive typing
performs case conversion. Both paths use the same APK font advances. Authored
headless fixtures without an asset loader exercise the byte/length contract
without a width measurement.

### CoD input policy

The supplied CoD 1.3.4 `SHSUITextEntry::tick` (`0003b5f4`, character filter at
`0003b682`–`0003b6b4`) accepts only ASCII letters/digits and handles Return
separately. The capitalization path at `0003b872`–`0003b89e` uppercases an
initial lowercase ASCII character and preserves subsequent case. Shared
desktop/iOS typing follows that CoD rule; programmatic answers retain their
exact supplied case, and SHS retains the Android rule above.

exp-runtime v0.6.0 accepts ASCII spaces in CoD as its owner's convenience;
this fork keeps the native filter (`allow_space=False`, see "Cause of Death"
below). `name_input_metrics()` shares that policy with typing, player
confirmation and `Session.answer()`, so every host agrees with headless
callers. Saved drafts preserve their contents and remain subject to validation
on confirmation.

### Optional answer hints

**Options › Play Aids › Choice Hints** also covers typed puzzles on every
platform: CoD's first, every game's since 2026-11-27 (a Creator story's, a
translation's; an ordinary name entry has no answer, so it stays blank). The
answer is worked out on Choice Hints' worker, so it appears a moment after the
prompt. With the preference enabled, an empty entry field can show one
accepted spelling at alpha 96/255 in its normal input font. The hint fits and
clips to the entry region. A field the script fills (“Guess” in Soul
Searching and CoD's Volume 8, “Password” in Love and War) opens empty for the
hint once one is found, as long as nothing has been typed or erased in it yet
(owner, 2026-12-09: the hint over the word would look messy; until then the
word stayed and hid the hint). A field with no answer, such as a name entry,
keeps its text. Any typed character hides the hint. Empty Return still
hides the keyboard without submitting, and a hint never becomes a draft or
saved answer. The existing `choice_hints` preference retains its value.
Every entry panel draws it: the SD and HD SHS panels, the iPhone one, CoD's and
the skinned ones. SHS's HD panel (`_draw_hd`) lacked it until 2026-12-08
(ROADMAP 3.64, found playing Soul Searching): the answer was worked out there
but never drawn.

`input_hints.py` runs isolated copies from the actual pending service 17/40.
Two different probe inputs identify service-24 comparisons involving the
entered text, including copies through service 28 and dynamic strings. The
comparison operands are candidates, not an answer key: scripts also compare
wrong guesses and optional Easter eggs. Each candidate must pass the real
input length, character, width and initial-capitalization rules. Native CoD
`CSString::equals` (`00005490`) delegates to the bytewise `compareTo`
(`00005398`); hints preserve the script's spelling and case.

Candidate continuations are compared using the same explicit score notices,
relationship effects and correct/wrong sound cues as choice hints. A silent
retry loop can also establish acceptance when the probes both return to this
input and all accepted spellings follow the same subsequent panels. Distinct
silent branches remain uncertain: one could be a wrong guess corrected by
the story. One exception (ROADMAP 3.64, 2026-12-08, Halloween: In Colt Blood):
when exactly one continuation is shared by two or more accepted spellings
("Moustache", "Mustache") and the others each have one ("Uncle", a give-up
word), the shared one's first spelling is the hint. One spelling against one
stays uncertain. Merely matching a string in a name field is insufficient.

Each trace is bounded to 12,000 VM steps (scaled by a translated pack's
`TRANSLATED_PREVIEW_STEPS`, as Choice Hints' are) and 96 panels, with at most 32
comparison candidates and a stop at the next decision. Unknown services,
ambiguous outcomes and exhausted budgets produce no placeholder. No episode
names or answer tables are embedded. The cache belongs to the current pending
input; cursor ticks, typing and clearing do not rerun the search. Previewing
does not change live VM memory, RNG, clocks, drafts, saves, audio or vibration.

## Screen composition

`000d4658` constructs the normal screen. `000d42f0` places its background
at GL `(160,300)`, or top-origin center `(160,180)`. All coordinates below
are logical 320 by 480 pixels, before Desktop's window scaling.

| Element | APK source | Native placement / resulting bounds |
| --- | --- | --- |
| Header | Resource 14, layout 15; image slots 0=126, 2=204 | Texture width = layout 46 design width + 22, height 50; GL center `(160,415)`; supplied bounds `(9,40,302,50)` |
| Footer strip | Resource 14, layout 43; slot 3=16 | Design-size texture; GL center `(160,267)`; supplied bounds `(9,191,302,44)` |
| Main white box | Resource 14, layout 46; slots 0=126, 2=204 | Width = design width + 22, height 156; GL center `(160,340)`; supplied bounds `(9,62,302,156)` |
| Entry shadow/slot | Numeric resource 706 | Native 260 by 40 image at GL center `(160,283)`; top-origin `(30,177)` |
| Title | `ArialRoundedMTBold30`, registry 9 | GL `(160,415)`, anchor `(1/2,1)`; blue; downscale only when measured width exceeds layout 46 node 18's width |
| Prompt | `ArialRoundedMTBold16`, registry 5 | GL `(30,360)`; nominal height 16, initial gap -16; blue |
| Name | `ArialRoundedMTBold28`, registry 8 | GL `(35,290)`; nominal height 26, gap -26; blue |
| Cursor | `PajamaHip26`, registry 12, glyph `\|` | Update position GL `(name width + 33,266)`; blue |

Blue is RGB `(41,104,221)`. Setup overrides the name's initially white color.
The header, footer, and main-box sprites have increasing z order. Layout 46
reference roots 1 and 10 are explicitly hidden, including their descendants.
Layout 43's button subtree is hidden by its default visibility bits. Geometry
queries still include hidden nodes.

Changing the title's anchor through `00165c14` rebuilds its glyph children
with the ordinary BMFont algorithm: cumulative kerning, descriptor line
height, and a centered width. Other labels use the game's `0004dc20` layout.
The cursor's glyph was created by `000858cc` **before** its nominal height
was set to 26. It is never assigned text again by this panel. Its glyph
therefore retains the initial zero-height line origin; applying the later
nominal height to that existing glyph would move it below the input slot.

The values 22000, 23000, 24000, and 25000 in this path are scene-node tags
for labels, not image resource IDs. The normal screen does not use resource
707. It also does not attach the portrait picker's frame-41 checkmark or the
common lower-left gear. The keyboard's Return is the verified confirmation
path; input-panel touch methods `000d3278/000d327c` are empty.

### On-screen keyboard (controllers)

With a controller connected, the entry shows a keyboard under its box (`onscreen_keyboard.py`, drawn by
`InputRenderer.draw_keyboard`; ROADMAP 3.74 stage 2, owner 2026-12-17): digits, QWERTY letters, Shift, Erase and Done,
plus Space only for a field that takes spaces (none in this fork). It offers only what the field accepts: every key is
tried with `accept_name_character` and the game's `name_input_metrics`, so letters show in the case they would go in
(Android's rule offers Shift for the first letter only; SHS HD's and CoD's capitalize the first letter and offer Shift
after it), and a full field dims its letters. Shift starts on for an empty field and lasts one letter. The D-pad moves
the highlight (wrapping across a row), confirm presses its key, Y is Shift and the left face button (Backspace) erases;
a tap or click on a key presses it too. The keyboard's own typing and Enter work as before. It hides under the pause
menu and the rejected-input alert, and where the host shows its own controls.

## Rejected-input alert

`000d339c` hides the input widgets and keyboard and unregisters keyboard
listeners. It leaves the draft and suspended VM call untouched. It shows:

| Element | Source / placement |
| --- | --- |
| Clickable panel | Resource 707, 280 by 160, centered at `(160,240)` |
| Heading | Resource 13 string 258, `Alert`; Arial Rounded 20, nominal 16, white, origin `(130,169)` |
| Message | Resource 13 string 260; Arial Rounded 16, nominal 16, gap 2, center/top wrapping (`0x16`), content size `(280,160)`, label origin `(20,185)` |
| Confirmation caption | Resource 13 string 164, `OK`; Arial Rounded 20, nominal 16, black, origin `(140,275)` |

The error text is:

> The name entry screen only supports the following alphanumeric characters: A-Z and 0-9.

The same alert is used for invalid characters, the length limit, and the width
gate. `000d3f94` restores the widgets and keyboard after dismissal. Desktop
stops processing a paste at the first rejected character and ignores further
text while the alert is open. Clicking its panel or pressing Return dismisses
the alert without submitting the name. Backspace removes one character and
clears the alert so editing can continue.

## Desktop, saves, and verification limits

`desktop_input.py` draws a 320 by 480 canvas. Desktop converts logical hit
rectangles using the same window transform as the other native screens.
Clicking the entry slot reactivates SDL text input after empty Return. Escape
opens the desktop pause/save/load menu. Input stops while paused, unfocused,
or displaying the alert. The cursor blinks on the desktop clock and the
screen redraws each frame; neither affects the VM or saved clocks.

Saves have carried the draft since version 12 (the format is now version 53).
An optional `pending.details.draft` must be a
string on load. Old prototype drafts remain editable, but confirmation must
pass the new rules. Drafts do not update `last_input` or dynamic strings until
submission. Alert, keyboard visibility, and cursor phase are transient desktop
state, reset on restoring a save or changing the pending action.

For IPA fonts, the cursor's top-left origin is the entry origin plus
`(measured name width - 3, -4)`, verified in SHS **000a1308/000a1314** and
CoD **0003b5f4**; its native anchor is zero (**000a04c8**). The shared renderer
now keeps this offset separate from Android's retained bitmap-label origin.
SHS **000a0088/000a01e4** attaches/removes the input view and keyboard
immediately; there is no additional recovered panel entrance tween to add.

Authored tests cover both service IDs, callback/frame preservation, ASCII and
case rules, both limits (including the pre-append width boundary), empty
Return, backspace, modal rejection, focus/pause, save/load, scaled alert hit
testing, and cursor redraw. An optional local-content test loads the player's
actual layouts, image packs, fonts, and menu strings. Local rendering checks
are not a pixel comparison against a running original build.

The mobile system keyboard is supplied through native host interfaces and
is not reproduced as a drawn desktop keyboard; the drawn on-screen keyboard
above is only for controllers. Android bitmap history now
follows `000d4f34/000d4658` (empty footer, title, prompt, name) and `000d3ae8`
(name reassigned every active tick). The ordinary BMFont title-anchor rebuild
does not update the custom global byte. The cursor's application-startup seed,
unmodeled updates in other UI paths and native frame scheduling remain open;
see [the font-history scope](UI_FIDELITY.md#bitmap-history-and-reused-portrait-follow-up).
No unsupported native service is acknowledged to reach this UI.

## iOS HD build

Read from the HD binary's own `SHSUITextEntry` (Ghidra, `initTextEntry`,
`tick`, `render`, `setReturnValue`, `alertViewDismissed`; addresses
`0004a0f0`, `00049860`, `00049f04`, `000497f0`, `00049670`). This is a native
UIKit modal, not scripted content, and it matches Android's rules in most
places and differs in a few:

| Behavior | HD | Android (above) |
| --- | --- | --- |
| Widget | `getWidget(0x2e)` -- the same layout 46; sub-elements 0x12 (title), 0x17 (prompt), 0x2c (field) match Android's rectangles 18/23/44 | layout 46 |
| Editing | a real `UITextView`, keyboard type 6 (`UIKeyboardTypeNamePhonePad`), return key 9 (Done), `enablesReturnKeyAutomatically` | native widget |
| Accepted characters | `a-z A-Z 0-9` only; a newline means Done; anything else reverts the text and shows an alert | same |
| Case | a lowercase **first** letter is capitalized; later letters keep the case typed | uppercase after the first is lowercased |
| Length | no character cap in `tick`; only the width rule below | 16 characters |
| Width | the text is trimmed until its display length fits the field width minus 55, then the last removed character is re-appended (so the final character may cross the threshold, as on Android) | existing width + cursor < 240 |
| Done with empty text | clears the field; the call never resumes | same |
| Rejection alert | a system `UIAlertView` (title/message/cancel from string bank entries 235/237/154) added to the engine view | APK art 707 with strings 258/260/164 |
| Completion | `setReturnValue` copies the text to host `+0x94` and `+0x54` and calls `returnFromSyscall(0x7ff5)` | same callback |
| Cursor | a `|` `SHSTextLayer` in an `SHSAnimationLayer` (0.2 s), positioned at the text's display length | Pajama Hip 26 `|` |

The panel is positioned at `x = (0x300 - width) / 2`, `y = 0x13a - promptHeight`
in the HD layer's own units (0x300 = 768, the iPad point width), and enters
with `GameModel::setBubbleSex(1)`. This frontend draws layout 46 from the HD
bank with HD's own frames and fonts (`desktop_input._draw_hd`), centred in the
384-unit frame by the same rule.

The runtime applies the HD rules (`text_input.accept_name_character(hd=True)`,
`validate_name(hd=True)`) whenever an HD app bundle is imported, and Android's
otherwise (`Session.name_input_metrics`). Unverified: the exact character the
capitalization step produces (its argument is not legible in the decompile;
the test `byte + 0x9f < 26` selects lowercase letters, so it is read as
upper-casing), the field width in HD units, and the HD alert's look, which
this frontend approximates with Android's alert art.

A caveat that applies to both builds: the same services drive in-story password
prompts (Owen's Eleven), and these rules recase or reject anything that is not
alphanumeric. That is native behavior on both builds, so it is preserved rather
than special-cased.

## Cause of Death (this fork)

Cause of Death is iOS-only, so it always takes the iOS rules above (`hd=True`, `Session.name_input_metrics`), with or
without an SHS HD art source. Its 1.4.7 `SHSUITextEntry::tick`:
- **The filter.** The loop (`0003ee0e`-`0003ee96`) keeps `a-z A-Z 0-9` as typed, a newline ends the entry, and
  anything else marks the text invalid.
- **Then the game capitalizes.** After a newline the text is trimmed, and a lowercase first letter is replaced by
  its capital (`0003f03c`-`0003f0a6`: the first byte, if `a`-`z`, minus 0x20, then `substring(1, length)`). Later
  letters keep their case. 1.3.4 has the same code (armv6 slice `0003b872`-`0003b8cc`, as exp-runtime cites it).
  This corrects an earlier reading here, which found no recasing and credited the iPhone keyboard; the result is
  the same.
- **The scripts expect that capital.** Answers are compared case-sensitively (service 24), and the scripts expect
  the capital ("Ipconfig" in Volume 8).

So the desktop capitalizes the first letter and keeps the rest as typed. (It does so as the letter is typed; the
game does it when the entry ends, after a keyboard that capitalizes a field's first letter anyway.) Before this fork
change CoD fell to Android's rules: no capital, and later capitals lowercased. That made "Ipconfig", "EA",
"WHEELCHAIR" and "MerrittBurke" impossible to type.

**Audit of every typed answer (2026-10-15).** The tree explorer played each of the 74 episodes up to six times and
recorded what each text prompt's answer was compared with:
- 29 distinct prompts, 26 of which compare answers. Volume 8's Ipconfig prompt lies past the explorer's budget.
- Every accepted answer starts with a capital or a digit. The lowercase forms ("left", "tuesday", "hyde") are extra
  spellings beside capitalized ones, so first-letter capitalization never blocks an answer.
- Some answers also need later capitals, kept as typed under these rules: "EA", "WHEELCHAIR", "MerrittBurke".
- Answers with spaces ("Wheel chair", "Christian Rose", "Dr. Rose") cannot be typed natively either: the tick rejects
  spaces (see COD.md), and each has a space-free spelling the scripts also accept. exp-runtime v0.6.0 accepts ASCII
  spaces in CoD as its owner's convenience ("CoD input policy" above). This fork does not (owner's decision,
  2026-10-21): `Session.name_input_metrics` passes `allow_space=False` for both games.
