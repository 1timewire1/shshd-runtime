"""SHS's file of episode descriptions (`shs_mtxprods`): the SHS wiki's, in the form of a store listing (docs/SHS_STORE.md; owner,
2026-12-30). Made by whoever wants one, never part of the repository or the app: the wiki's text is under CC BY-SA and most of it is the
store's own. Each product names its page, the page's revision and the licence.

    python tools/build_shs_listing.py OUT/shs_mtxprods            reads the wiki's six "List of Episodes" pages and `SYNOPSES`' six
    python tools/build_shs_listing.py OUT/shs_mtxprods --pages pages.json [--keep pages.json]

Prints what it couldn't match, either way."""
import argparse
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import plistlib
import re
import struct
import time
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

import _checkout  # noqa: F401  (the packages on sys.path)
from exp_runtime.shs.episode_descriptions import DESCRIPTIONS

SITE = 'https://shs.fandom.com/'
LICENCE = 'CC BY-SA (https://www.fandom.com/licensing)'
# The era pages lead from one to the next; Magic School's isn't among them. The wiki's other list pages (all of them; Battle Of The
# Schools) give no descriptions, or send on to these.
ERAS = ('Football', 'The Classics', 'The New Girl', 'A New Start', 'Troublemakers', 'Magic School')
NONE = re.compile(r'(n/?a|none|unknown|tba|-*)\.?', re.I)
# (page, its title): the library's titles, where they differ by more than punctuation and a number; () leaves a row out
VOTES = tuple('Specials' if (name, size) == ('Taylor', 'Medium') else f'{name} {size} Vote Package'   # (what its file is titled)
              for name in ('Sam', 'Sara', 'Taylor', 'Zoe') for size in ('Small', 'Medium', 'Large'))
BY_HAND = {
    ('The Classics', 'Best Party Ever (Episode)'): ('12: Best Party Ever',),
    ('The Classics', 'The Break Up (The Classics)'): ('33: The Break Up',),
    ('The Classics', 'A Summer Fling'): ('01: Summer Fling',),
    ('The New Girl', 'Cheerleading Crush'): ('The New Girl',),
    ('The New Girl', 'Dance Dance Revelations'): ('46: Dance Dance Revelation',),
    ('The New Girl', 'The Quiz-aster'): ('52: Quiz-aster',),
    ('The New Girl', "Valentine's Date"): ("65: Valentine's Dates",),
    ('The New Girl', 'Hector vs Hector'): ('8: Hector Versus Hector',),
    ('The New Girl', 'Best Party Ever (Megapack)'): ('Best Party Ever',),
    ('The New Girl', "Taylor's Gossip Files"): ('Gossip Files',),
    ('The New Girl', 'Homecoming Short Stories'): VOTES,
    ('The New Girl', 'The Super New Girl 2: The Floating Isle'): ('The Super New Girl 2', 'The Floating Isle'),
    ('The New Girl', 'April Fools'): ('Special: April Fools',),
    ('The New Girl', "Father's Day"): ("Special: Father's Day",),
    ('The New Girl', 'The Storm, Part 1'): ('Special: The Storm, Part 1',),
    ('The New Girl', 'The Storm Part 2'): ('Special: The Storm, Part Two', 'Special: The Storm, Part 2'),
    ('The New Girl', 'Surviving High School, The Novel (Episode)'): ('Surviving High School: The Novel',),
    ('The New Girl', 'Getting Over Howard'): ('Special: Getting Over Howard', 'Getting Over Howard'),
    ('A New Start', 'Swim Retreat, Part 1'): ('2: Swim Team Retreat, Part 1',),
    ('A New Start', 'Swim Retreat, Part 2'): ('3: Swim Team Retreat, Part 2',),
    ('A New Start', 'The Debutante Dance, Part 1'): ('7: Debutante Dance, Part 1',),
    ('A New Start', 'The Debutante Dance, Part 2'): ('8: Debutante Dance, Part 2',),
    ('A New Start', 'Game of Cones'): ('7: Game Of Cones, Part 1',),
    ('Troublemakers', 'Troublemakers (Episode)'): ('1: Troublemakers',),
    ('Troublemakers', 'The Break Up (Troublemakers)'): ('5: The Breakup',),
}
# Episodes the lists give no text for, whose own page has a line of the same kind under Synopsis: the library's title, its page
SYNOPSES = {
    'College Scavenger Hunt': 'College Scavenger Hunt/Magic School Homecoming',
    '6: Christmas Stories': 'Christmas Stories',
    "Sierra's Challenge": "Sierra's Challenge",
    "Lauren's Story": "Lauren's Story",
    "Peter's Story": "Peter's Challenge",
    "Matteo's Date": "Matteo's Date",
}


class Tables(HTMLParser):
    """`rows`: (the last heading, [each cell's text]) of every table row."""

    def __init__(self):
        super().__init__()
        self.rows, self.heading, self.cells, self.text, self.into = [], '', None, None, None

    def handle_starttag(self, tag, attrs):
        if tag in ('h2', 'h3', 'h4'):
            self.into, self.text = 'heading', []
        elif tag == 'tr':
            self.cells = []
        elif tag in ('td', 'th') and self.cells is not None:
            self.into, self.text = 'cell', []
        elif tag == 'br' and self.text is not None:
            self.text.append('\n')

    def handle_data(self, data):
        if self.text is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag in ('h2', 'h3', 'h4') and self.into == 'heading':
            self.heading, self.into, self.text = ''.join(self.text).split('[')[0].strip(), None, None
        elif tag in ('td', 'th') and self.into == 'cell':
            self.cells.append(re.sub(r'\s+', ' ', ''.join(self.text)).strip())
            self.into = self.text = None
        elif tag == 'tr' and self.cells is not None:
            self.rows.append((self.heading, self.cells))
            self.cells = None


def fetch():
    """{an era, or an episode's page: {revid, html}} of the wiki's pages."""
    pages = {}
    for era in (*ERAS, *SYNOPSES.values()):
        name = 'List of Episodes: ' + era if era in ERAS else era
        query = urlencode(dict(action='parse', page=name, prop='text|revid', format='json', formatversion=2))
        with urlopen(Request(SITE + 'api.php?' + query, headers={'User-Agent': 'episode-list-reader/1.0'}), timeout=30) as answer:
            page = json.load(answer)['parse']
        pages[era] = dict(revid=page['revid'], html=page['text'])
        time.sleep(1)
    return pages


def described(html):
    """(heading, title, description) of each row with one."""
    parser, columns = Tables(), None
    parser.feed(html)
    for heading, cells in parser.rows:
        names = [cell.casefold() for cell in cells]
        if 'title' in names and 'description' in names:
            columns = names.index('title'), names.index('description')
        elif columns and len(cells) > max(columns):
            title, text = cells[columns[0]], cells[columns[1]]
            if title and text and not NONE.fullmatch(text):
                yield heading, title, text


class Synopsis(HTMLParser):
    """`text`: the paragraphs under the heading Synopsis."""

    def __init__(self):
        super().__init__()
        self.text, self.heading, self.under, self.into = '', None, False, False

    def handle_starttag(self, tag, attrs):
        if tag in ('h2', 'h3'):
            self.heading, self.under = '', False
        elif tag == 'p':
            self.into = True

    def handle_data(self, data):
        if self.heading is not None:
            self.heading += data
        elif self.under and self.into:
            self.text += data

    def handle_endtag(self, tag):
        if tag in ('h2', 'h3') and self.heading is not None:
            self.under, self.heading = self.heading.split('[')[0].strip() == 'Synopsis', None
        elif tag == 'p':
            self.into = False


def synopsis(html):
    parser = Synopsis()
    parser.feed(html)
    text = re.sub(r'\s+', ' ', parser.text).strip()
    return '' if NONE.fullmatch(text) else text


def plain(title):
    title = re.sub(r'^\d+: ', '', title).casefold().replace('&', 'and').replace('part one', 'part 1').replace('part two', 'part 2')
    return re.sub('[^a-z0-9]', '', title)


def products(pages, titles=None):
    """({sell id: (library title, description, its page)}, rows with no episode, episodes with no row)."""
    titles = list(titles or DESCRIPTIONS)
    by_plain = {}
    for title in titles:
        by_plain.setdefault(plain(title), []).append(title)
    found, unmatched = {}, []
    for era in ERAS:
        for heading, title, text in described(pages[era]['html']):
            by_hand = BY_HAND.get((era, heading, title), BY_HAND.get((era, title)))
            for name in by_hand if by_hand is not None else by_plain.get(plain(title)) or [None]:
                if name is None or name in found:
                    unmatched.append((era, heading, title))
                else:
                    found[name] = text, f'List of Episodes: {era}', pages[era]['revid']
    for name, page in SYNOPSES.items():
        text = synopsis(pages[page]['html']) if page in pages else ''
        if name in titles and name not in found and text:
            found[name] = text, page, pages[page]['revid']
    return found, unmatched, [title for title in titles if title not in found]


def contents(title):
    def string(text):
        raw = text.encode('utf-8')
        return struct.pack('>H', len(raw)) + raw
    name = re.sub('[^A-Za-z0-9]+', '_', title).strip('_') + '.exp'
    return (b'DownloadContents' + struct.pack('>H', 4) + string(title) + struct.pack('>iH', 9, 26) + string('') * 5
            + struct.pack('>H', 1) + string(name) + struct.pack('>HH', 0, 0) + string(title) * 5)


def listing(found):
    """The file's bytes: an NSKeyedArchiver property list, as EA's store client keeps its own (docs/COD_STORE.md)."""
    objects = ['$null']

    def add(value):
        objects.append(value)
        return plistlib.UID(len(objects) - 1)

    classes = {name: add({'$classname': name, '$classes': [name, 'NSObject']})
               for name in ('EAMTX_MTXProduct', 'NSMutableDictionary', 'NSMutableArray', 'NSMutableData')}
    keys, values = [], []
    for number, (title, (text, page, revision)) in enumerate(found.items(), 1):
        pack = BytesIO()
        with ZipFile(pack, 'w') as package:
            package.writestr('contents.bin', contents(title))
        fields = dict(sellId=f'shs{number:04d}', title=title, desc=text, licence=LICENCE,
                      source=f'{SITE}wiki/{quote(page.replace(" ", "_"), safe=":/")}?oldid={revision}')
        keys.append(add(fields['sellId']))
        values.append(add({**{key: add(value) for key, value in fields.items()}, '$class': classes['EAMTX_MTXProduct'],
                           'binPack': add({'NS.data': pack.getvalue(), '$class': classes['NSMutableData']})}))
    table = add({'NS.keys': keys, 'NS.objects': values, '$class': classes['NSMutableDictionary']})
    root = add({'NS.objects': [table], '$class': classes['NSMutableArray']})
    return plistlib.dumps({'$version': 100000, '$archiver': 'NSKeyedArchiver', '$top': {'root': root}, '$objects': objects},
                          fmt=plistlib.FMT_BINARY)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path)
    parser.add_argument('--pages', type=Path, help='the pages as --keep wrote them, in place of the site')
    parser.add_argument('--keep', type=Path, help='write the pages read here')
    args = parser.parse_args()
    pages = json.loads(args.pages.read_text(encoding='utf-8')) if args.pages else fetch()
    if args.keep:
        args.keep.write_text(json.dumps(pages), encoding='utf-8')
    found, unmatched, missing = products(pages)
    args.out.write_bytes(listing(found))
    print(f'{len(found)} descriptions in {args.out}')
    for row in unmatched:
        print('no episode:', ' | '.join(row))
    print('no description on the wiki:', '; '.join(title for title in missing))


if __name__ == '__main__':
    main()
