"""Export Skip Promos' line list (packages/engine/src/exp_runtime/promo_lines_data.py) from the owner's line-by-line
review of every promotional line (reference/C3_REVIEW_BATCHES.md, batches 1-10, and C3_LINE_REVIEW.md's openings).

    python tools/export_promo_lines.py --reference DIR --shs-library SHS --cod-library COD

Every reviewed line is looked up in the libraries' scripts (their own text, `$ZOE` and all), so a row that no script has
stops the export. The module keeps digests only (promo_lines.digest: the line with case and runs of spaces folded), each
with its kind (the Skip Promos option that skips it) and where it applies: everywhere, only in some episodes, or
everywhere but some. Lead-ins (skipped only when the line after them is) and connectors (only right after a skipped
line) have no kind of their own. A swap keeps a line's first characters while its kind is skipped. The openings that
Skip Upsell Intros skipped whole (upsell_intro.SEQUENCES) join the list line by line, with the kinds below.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packages/engine/src'))
sys.path.insert(0, str(ROOT / 'packages/formats/src'))

import _table  # noqa: E402
from exp_runtime.exp import ExpArchive  # noqa: E402
from exp_runtime.promo_lines import KINDS, digest  # noqa: E402
from exp_runtime.upsell_intro import SEQUENCES, line_digest  # noqa: E402

OUTPUT = ROOT / 'packages/engine/src/exp_runtime/promo_lines_data.py'
PIPE = '│'
PROPOSALS = {'Store Plugs': 'store', 'Social Media': 'social', 'Other Games': 'other', 'Announcements': 'announcements',
             'Next Time & Sneak Peeks': 'next', 'Sign-offs': 'signoffs', 'Lead-in': 'leadin', 'Connector': 'connector'}
# Rows whose proposal names where they apply (the review's "in this episode only" / "except in" notes), by line.
ONLY = {"Yay! It's me!": ('13_4_Getting_Over_Howard.exp',), '...To this!': ('13_4_Getting_Over_Howard.exp',),
        'Oh no! Who am I?': ('13_4_Getting_Over_Howard.exp',), "Wait... `Where` am I?": ('13_4_Getting_Over_Howard.exp',)}
EXCEPT = {"The writers of Surviving High School are working on a brand new series to be sold in Surviving High School's "
          "On Demand store...": ('MTX_Story_Vote_Ticket.exp',),
          'The creators of Surviving High School have made a `brand new` game called `High School Story`, available now in '
          'the App Store!': ('7_7_Gameofcones1.exp',)}
FORCED = {'The creators of Surviving High School have made a `brand new` game called `High School Story`, available now '
          'in the App Store!': 'other'}           # batch 3's call, its Game of Cones exception in the additions table
# The one swap (batch 9's 38): with Store Plugs skipped, the line shows only up to its first sentence's end.
SWAPS = {"And that's your bonus scene! Now let's see a special message from Kimi Chen!": ('store', "And that's your bonus "
                                                                                              "scene!")}
# Reworded (owner, 2026-12-02; reference/V120_PLAN.md I4): with Other Games skipped, In The Cards 1 and 2's Pogo plug goes
# but its line about Claire Hart stays, reworded to stand on its own, since she is the episode's guest.
REWORDED = {'Claire Hart is about a clairvoyant with the ability of sensing memories and feelings contained within personal '
            'objects.': ('other', "This episode's special guest is Claire Hart, a clairvoyant who can sense the memories "
                                  'and feelings held in personal objects.'),
            # ...and Amanda's Valentine's Day's Soul Searching opens on the same plug (owner, 2026-12-05, playing it split;
            # batch 8 had kept all five lines): the Pogo plug goes, its Claire Hart line reworded for the story she leads.
            'Claire Hart is about a clairvoyant with the unique ability of sensing memories and feelings by touching '
            'personal objects...': ('other', 'This story stars Claire Hart, a clairvoyant who can sense the memories and '
                                             'feelings held in personal objects.')}
# The rest of Soul Searching's opening (owner, 2026-12-05): skipped with Other Games. Its first story line, Harper getting
# ready for her date with Spencer, follows.
SOUL_SEARCHING_OPENING = (
    'You probably know that the Centerscore team writes Surviving High School and Cause of Death...',
    'But did you know we also write `Claire Hart: Soul Searcher`, a mystery game for Pogo.com?',
    "And in her latest episode `Secret Admirer,` Claire helped her niece, Harper, score a date with Centerscore's very own "
    'Spencer!',
    'Find out how that date went now!')
# Batch 1: the openings the setting couldn't skip whole, by the sheet's episode titles (Skip rows).
OPENING_KINDS = {'Surviving High School: The Novel': 'store', "A New Start 2: Howard's Return": 'store',
                 'Set 9: Colt, Reformed': 'store', 'Volume 9: Livewire': 'other', 'Now Airing Special': 'announcements'}
# ...and the lines batch 1 placed by position, with their kinds (the Sunrise farewell's are taken from the episode).
BATCH1_LINES = {
    "Hi there! Welcome to a very special Now Airing 'Cause of Death!'": 'announcements',
    "From now on, we'll be moving to a Monday release schedule.": 'announcements',
    "And in 'A Christmas Curse', play a fantastical special, featuring $CADY from a new megapack `Magic School,` available "
    "now in Surviving High School!": 'other',
    "And want to find out more about this episode's special guest, `Claire Hart?`": 'other',
    "Play `Claire Hart: Soul Searcher` on Pogo.com, a mystery game written by the same team as Cause of Death and "
    "Surviving High School!": 'other',
    'Claire Hart is about a clairvoyant with the ability of sensing memories and feelings contained within personal '
    'objects.': 'other',
    "Check out her first case with Mal and Natara in `Case 6, Part 1: Quiet on the Set,` playable online at www.pogo.com!":
        'other',
    'Three important messages for Surviving High School fans...': 'store',
    "Follow $ZOE and Howard, Paige, and Amanda in our premium holiday content, `Holiday Short Stories!`": 'store',
    "It's the biggest Surviving High School event... `Ever!`": 'store',
    "Surviving High School has gone `SUPER!` Check out `The Super New Girl!`": 'store',
    '`One...`': 'connector', '`Two...`': 'connector', 'And `three...`': 'connector', 'And now...': 'connector',
}
SUNRISE = ('16_4_Sunrise.exp', "We'll have more specifics soon, but for now, be sure to grab everything you missed in "
                               "Episodes On Demand...")
# The openings Skip Upsell Intros skipped whole, line by line (None: kept, as the review's rules keep a season welcome
# and a recap and send the Presidential poll to the surveys; owner, 2026-11-28).
SEQUENCE_KINDS = {
    '8581f6498a1ee326': None, '295a382fde14c1e7': 'store', '3de17d2d8e0c06fc': 'store', 'da53abb8520709ac': 'store',
    '3c7d1d3b94328053': 'connector', '3f74d0dcfea47a24': 'store', '20dcc72a31b11a22': 'store', 'b656fe4665acd454': 'store',
    '853cc0442a85ef26': 'store', '0fbb162b8bcff6e2': 'store', '9a8290d334978d05': 'store', '35f89834ccd7d726': 'leadin',
    '6ee33d8e20adf34b': 'store', 'fcaf95bb0b0d60fa': 'store', '5c0d111a3441cfc3': 'next', 'aa6a256a6c909cf1': 'leadin',
    '3aab00510fb6dc53': 'store', '890c183ae0829c0f': 'store', '2738f42751c0503d': 'store', '21f5d521dd6d92c2': 'store',
    'c6be5aa3e91aab3b': 'store', '64807bde6aa76280': 'store', 'fbfc176cf7e6eb16': 'social', '2ef16df353b0521e': 'store',
    '0539c16578996f65': 'store', '459016c7a436ac87': 'announcements', '51c3bbf1e253f102': 'social', 'ea52b00d5a3249bf': None,
    '4ea9135c5720ea92': None, 'd522f2520826c702': None, 'bbc3ad2bcd10b83b': None, '9aa94248e2d982b0': None,
    'deb44940b64d5b7e': None, '97f7f8623c770d3e': 'store', '7bfb806078142c3f': 'store', 'f79e16e35fac0f2d': 'other',
    '998d5cb58923a27c': 'other', 'ea162ff7011c3dff': 'store', 'b09d6d542e5ec1e1': 'social', '747a7d85b08a70df': 'social',
    'b694a8ea221a5e5b': 'social', '73ffa10ee98c6f18': 'store', 'ec9b1b4d60b6f1d8': 'store', '2c8af3c30355e647': 'store',
    'ea10313f254a6750': 'other', 'edcd62562290de56': 'other', 'd4d44402cf64c44b': 'other', 'ea6cfa671edd04cf': 'other',
    '521b4ccdbb341ead': 'social'}


def strings(program):
    """A script's text, as the scans read it: two latin-1 bytes a word, each string ending at a zero byte."""
    out, chars = [], bytearray()
    for word in program.main_words:
        for byte in ((word >> 8) & 0xFF, word & 0xFF):
            if byte == 0:
                if chars:
                    out.append(chars.decode('latin-1'))
                chars = bytearray()
            else:
                chars.append(byte)
    return out


def scan(libraries):
    """{episode file name: [line, ...]} for every episode of the libraries."""
    found = {}
    for library in libraries:
        manifest = json.loads((library / 'library.json').read_text(encoding='utf-8'))
        for record in manifest['episodes']:
            if 'file' not in record:
                continue
            try:
                programs = ExpArchive((library / record['file']).read_bytes()).programs()
            except Exception as error:                  # (an episode whose scripts don't decode: reported, skipped)
                print('skipped', record.get('name'), error, file=sys.stderr)
                continue
            lines = found.setdefault(record['name'], [])
            for pid in sorted(programs):
                lines.extend(strings(programs[pid]))
    return found


def tables(text):
    """(line, proposal) for every table row with a Line column."""
    column = None
    for row in text.splitlines():
        if not row.startswith('| '):
            column = None
            continue
        cells = [c.strip().replace(PIPE, '|') for c in row.replace('\\|', PIPE).strip('|').split(' | ')]
        if row.startswith('| ---'):
            continue
        if column is None:
            column = cells.index('Line') if 'Line' in cells else -1
            continue
        if column >= 0 and len(cells) > column:
            yield cells[column], cells[-1], cells


def role(proposal):
    for name, kind in PROPOSALS.items():
        if proposal.startswith(name):
            return kind
    return None                                     # Keep, or Revisit with the surveys


def export(reference, libraries, check=False):
    episodes = scan(libraries)
    known = defaultdict(set)
    for name, lines in episodes.items():
        for line in lines:
            known[line].add(name)
    entries, problems = {}, []
    folded = {digest(line): line for line in known}      # (as the player finds a line: a story's casing may change since)

    def add(text, kind, *, only=(), but=(), source=''):
        if text not in known:
            text = folded.get(digest(text)) or folded.get(digest(text.replace(' / ', '\n')))
            if text is None:
                problems.append(f'not in any script: {source}')
                return
        if text in REWORDED:
            return                                      # (a reworded line is a swap of its own, not skipped)
        key = digest(text)
        entry = (kind, tuple(sorted(only)), tuple(sorted(but)))
        if key in entries and entries[key][0] != entry:
            problems.append(f'two calls for one line ({entries[key][0]} / {entry}): {text[:80]!r} ({source})')
            return
        entries[key] = (entry, text)

    batches = (reference / 'C3_REVIEW_BATCHES.md').read_text(encoding='utf-8')
    for words, proposal, cells in tables(batches):
        texts = [words.split(' (batch')[0]]
        if ' / ' in texts[0] and texts[0] not in known and texts[0].replace(' / ', '\n') not in known:
            texts = texts[0].split(' / ')
        for text in texts:
            kind = FORCED.get(text) or role(proposal)
            if text in SWAPS or kind is None:
                continue
            add(text, kind, only=ONLY.get(text, ()), but=EXCEPT.get(text, ()), source=f'review row {text[:60]!r}')
    sheet = (reference / 'C3_LINE_REVIEW.md').read_text(encoding='utf-8')
    for part in sheet.split('### Openings not covered yet')[1:]:
        for row in part.split('\n### ')[0].splitlines():
            m = re.match(r'^\| ([^|]+) \| (.+) \| (Skip|Keep|\?) \|', row)
            if m and m.group(3) == 'Skip' and m.group(1) in OPENING_KINDS:
                add(m.group(2).replace('\\|', '|'), OPENING_KINDS[m.group(1)], source=f'opening {m.group(1)}')
            elif m and m.group(3) == 'Skip' and m.group(1).startswith('Volume'):
                text = m.group(2)
                add(text, 'social' if 'facebook' in text else 'store', source=f'opening {m.group(1)}')
            elif m and m.group(3) == 'Skip' and m.group(1) == 'Chapter Four: Sunrise':
                text = m.group(2)
                add(text, 'social' if 'facebook' in text else 'store', source='opening Sunrise')
    for text, kind in BATCH1_LINES.items():
        add(text, kind, source=f'batch 1 {text[:40]!r}')
    for text in SOUL_SEARCHING_OPENING:
        add(text, 'other', source=f'Soul Searching {text[:40]!r}')
    episode, eleventh = SUNRISE
    lines = [line for line in episodes.get(episode, []) if line]
    if eleventh in lines:
        at = lines.index(eleventh)
        for text in lines[at - 7:at] + [lines[at + 2]]:
            add(text, 'announcements', source='batch 1 Sunrise farewell')
        print('Sunrise farewell, lines 4-10 and 13:', *(t[:70] for t in lines[at - 7:at] + [lines[at + 2]]), sep='\n  ')
    else:
        problems.append('Sunrise: its eleventh opening line was not found')
    by_raw = {line_digest(t): t for t in known}
    for key, kind in SEQUENCE_KINDS.items():
        if kind is not None:
            text = by_raw[key]
            add(text, kind, only=ONLY.get(text, ()), but=EXCEPT.get(text, ()), source=f'opening sequence {key}')
    missing = {key for lines in SEQUENCES for key in lines} - set(SEQUENCE_KINDS)
    if missing:
        problems.append(f'opening sequence lines without a kind: {sorted(missing)}')
    swaps = {}
    for text, (kind, shown) in SWAPS.items():
        if text not in known or not text.startswith(shown):
            problems.append(f'swap not found: {text!r}')
        else:
            swaps[digest(text)] = (kind, len(shown))
    for text, (kind, shown) in REWORDED.items():
        if text not in known:
            problems.append(f'reworded line not found: {text!r}')
        else:
            swaps[digest(text)] = (kind, shown)
    if problems:
        sys.exit('\n'.join(problems))
    write(entries, swaps, check)
    counts = defaultdict(int)
    for (kind, only, but), _ in entries.values():
        counts[kind] += 1
    print(len(entries), 'lines', dict(counts), len(swaps), 'swap')


def write(entries, swaps, check=False):
    groups = defaultdict(list)
    for key, ((kind, only, but), _text) in sorted(entries.items()):
        if kind == 'leadin':
            groups['LEADINS'].append(f"    '{key}',")
        elif kind == 'connector':
            groups['CONNECTORS'].append(f"    '{key}',")
        elif only:
            groups['ONLY'].append(f"    '{key}': ('{kind}', {only!r}),")
        elif but:
            groups['EXCEPT'].append(f"    '{key}': ('{kind}', {but!r}),")
        else:
            groups['LINES'].append(f"    '{key}': '{kind}',")
    kinds = ', '.join(repr(key) for key, _ in KINDS)
    out = ['"""Skip Promos\' line list, exported by tools/export_promo_lines.py from the owner\'s line-by-line review',
           '(reference/C3_REVIEW_BATCHES.md, batches 1-10, 2026-11-28). Digests only (promo_lines.digest), no story text.',
           f'Kinds: {kinds}. Re-export after a review change."""', '',
           'LINES = {', *groups['LINES'], '}', '',
           '# Lines skipped only in these episodes (their text is story elsewhere).',
           'ONLY = {', *groups['ONLY'], '}', '',
           '# Lines skipped everywhere but these episodes (where they open or set up what plays).',
           'EXCEPT = {', *groups['EXCEPT'], '}', '',
           '# Skipped only when the line after them is.',
           'LEADINS = frozenset((', *groups['LEADINS'], '))', '',
           '# Skipped only right after a skipped line.',
           'CONNECTORS = frozenset((', *groups['CONNECTORS'], '))', '',
           '# Shown cut short (the characters kept) or reworded (the text shown) while their kind is skipped.',
           'SWAPS = {', *(f"    '{key}': ('{kind}', {keep!r})," for key, (kind, keep) in sorted(swaps.items())), '}', '']
    _table.write(OUTPUT, '\n'.join(out), check)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--shs-library', type=Path, required=True)
    parser.add_argument('--cod-library', type=Path, required=True)
    _table.add_check(parser)
    args = parser.parse_args()
    export(args.reference, (args.shs_library, args.cod_library), args.check)


if __name__ == '__main__':
    main()
