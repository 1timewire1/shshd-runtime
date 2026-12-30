"""Give New Rules' all-lowercase text its capitalisation back (the owner's decision 7).

New Rules' bitmap fonts had only capitals, so its scripts store text in lowercase. 45 of its stories also exist as
smartphone EXPs in mixed case. `learn` pairs their strings (same words, case ignored) into a dictionary of how each word
is written when it is not starting a sentence; `apply` puts a string into sentence case and uses the dictionary for the
other words. A word the dictionary hasn't seen stays lowercase and goes on the review list.

Casing never changes a string's length, so it can be written back into the script's data bank in place.
"""
from collections import Counter, defaultdict
import functools
import hashlib
import json
from pathlib import Path
import re
import string
import struct

WORD = re.compile(r"[A-Za-z][A-Za-z']*")
# A word starts a sentence after . ! ? (and closing quotes) and a space, at the start of the text or of a `|`-separated
# choice option, with only opening quotes, backticks or a music note before it ("team? `does` she", "{ nice goatee").
# After a comma or colon only a double quote opens one: single quotes mark terms ("when ryan calls, 'come over'").
SENTENCE_END = re.compile(r'[.!?]["\'`)]*\s+(?:["\'`(]|\{\s*)*$|(^|\||\n\s*\n)\s*(?:["\'`(]|\{\s*)*$|[,:]\s+"$')
# A capitalised form wins only when the smartphone texts write the word that way almost always ("Officer Smith" must
# not turn "parole officer" into "parole Officer").
CAPITAL_SHARE = 0.9
# learn_from_library(): a capital the pairs saw this many times or fewer is checked against the whole library.
THIN_CAPITAL = 2
# Single letters joined by dots ("h.e.c.t.o.r.", "p.r.a.t.t.") are spelled-out names, written in capitals.
# Place names the paired stories never teach: the US states and their capitals (Train That Brain!'s capitals quiz).
PLACES = (
    'Alabama Montgomery|Alaska Juneau|Arizona Phoenix|Arkansas|Little Rock|California Sacramento|Colorado Denver|'
    'Connecticut Hartford|Delaware Dover|Florida Tallahassee|Georgia Atlanta|Hawaii Honolulu|Idaho Boise|'
    'Illinois Springfield|Indiana Indianapolis|Iowa|Des Moines|Kansas Topeka|Kentucky Frankfort|Louisiana|'
    'Baton Rouge|Maine Augusta|Maryland Annapolis|Massachusetts Boston|Michigan Lansing|Minnesota|Saint Paul|'
    'Mississippi Jackson|Missouri|Jefferson City|Montana Helena|Nebraska Lincoln|Nevada|Carson City|'
    'New Hampshire|Concord|New Jersey|Trenton|New Mexico|Santa Fe|New York|Albany|North Carolina|Raleigh|'
    'North Dakota|Bismarck|Ohio Columbus|Oklahoma|Oklahoma City|Oregon Salem|Pennsylvania Harrisburg|'
    'Rhode Island|Providence|South Carolina|Columbia|South Dakota|Pierre|Tennessee Nashville|Texas Austin|Utah|'
    'Salt Lake City|Vermont Montpelier|Virginia Richmond|Washington Olympia|West Virginia|Charleston|'
    'Wisconsin Madison|Wyoming Cheyenne')
MULTI_WORD = ('Little', 'Des', 'Baton', 'Saint', 'Jefferson', 'Carson', 'New', 'Santa', 'North', 'Oklahoma', 'Rhode',
              'South', 'Salt', 'West')
# Other proper names the paired stories don't settle: the game's own ("a special episode of `surviving high school!`",
# the end card's "surviving high school", King of Diss's survey).
PROPER_PHRASES = ('Surviving High School: New Rules', 'Surviving High School', 'Surviving Hollywood', 'Centerscore High',
                  'Winter Queen')
# Titles New Rules writes in quotes: King of Diss's soap opera, "today on 'the valley'". Only quoted, since other
# stories have plain valleys ("stare out at the valley below them", Guys Versus Wild).
QUOTED_TITLES = re.compile(r"(?<=')the valley(?=')", re.IGNORECASE)
# Named things only King of Diss mentions, written as the owner reads them (lowercase -> written form), or as the
# Xbox 360 prototype's King of Diss writes them (owner's pick of its differences, 2026-10-26): the battle's epithets,
# and, only where the prototype capitalizes them, the announcer's "Team Battle" and the earned "Yo' Mama" (its other
# team battles and yo' mamas are lowercase, as ours). They match across New Rules' emphasis marks ("the beatdown of
# `'06`", "next round... `team battle`"), which stay where they are.
OWN_TITLES = {title.lower(): title for title in (
    "The Beatdown of '06", 'I Eat Your Brains With Salsa', 'The Blueberries of Anger', 'Happy Hippo Hijinks',
    'DJ Fever', 'Fever Man', 'The Duke of Dissing', 'The Regal Rhymer', 'The King of Comedic Insults',
    'The Jack of All Jokes', 'The Baron of Battling', 'The Chief of Cheekiness', 'next round... Team Battle',
    "earned the mega-diss Yo' Mama")}
OWN_TITLE = re.compile('|'.join('`?'.join(re.escape(c) for c in title)
                                for title in sorted(OWN_TITLES, key=len, reverse=True)), re.IGNORECASE)
# Acronyms New Rules writes in lowercase that the smartphone stories may not teach ("djs" -> "DJs").
COMMON_ACRONYMS = {word.lower(): word for word in ('DJ', 'TV', 'DVD', 'CD', 'MP3')}
# Names only New Rules' own stories use, which no smartphone story teaches (King of Diss's soap opera star, a yeti's
# home, Dancing Queen's Greggy, whom Paula calls "greggy-kins" and "greggers", and its Rob; New Rules only ever
# writes "robbed" for the verb). "Alaskan" too, and "winter" pinned lowercase, which the paired stories teach as
# "Winter" from their Winter Queen (King of Diss: "it feels like winter lasted forever"; owner, 2026-10-26).
OWN_NAMES = {word.lower(): word for word in ('Krystal', 'Nepal', 'Facebook', 'Greggy', 'Greggers', 'Rob', 'Alaskan',
                                             'winter')}
# The owner's read of every New Rules line (2026-12-11, reference NR_CASING_READ.md). Pieces of New Rules' own mini-game
# and survey strings, which no smartphone story writes, fixed wherever they appear; its parody MP3 player (the
# smartphone stories swapped in another one, so they never teach it); and single lines, in `nr_casing_fixes.json`: a
# line's key is the first 16 hex digits of the SHA-1 of its lowercase text, its value the [as cased, fixed] pieces in it.
# The single lines are our misses and the smartphone stories' own slips that New Rules copied (the owner had both fixed
# here; the slips are listed for the smartphone stories in SMARTPHONE_CASING_SLIPS.md). Every fix changes case only.
SHARED_PIECES = (('Press ok to start', 'Press OK to start'), ('Q, w, and E', 'Q, W, and E'),
                 ('\nhelp us improve', '\nHelp us improve'), ('\nstreak: ', '\nStreak: '), ('speed Max!', 'speed max!'))
PARODY_BRANDS = ((re.compile(r'\b[Mm]ypod\b'), 'myPod'),)
LINE_FIXES = json.loads((Path(__file__).resolve().parent / 'nr_casing_fixes.json').read_text(encoding='utf-8'))


def line_key(text):
    """A line's key in LINE_FIXES: its lowercase text's SHA-1, 16 hex digits."""
    return hashlib.sha1(text.lower().encode('latin-1')).hexdigest()[:16]


def owner_fixes(text, cased, pieces=SHARED_PIECES, lines=LINE_FIXES):
    """`cased` (the casing of New Rules' `text`) with the owner's read applied: the shared pieces, the parody brands and
    the line's own pieces. Case only, so the length stays."""
    for old, new in pieces:
        cased = cased.replace(old, new)
    for pattern, written in PARODY_BRANDS:
        cased = pattern.sub(written, cased)
    for old, new in lines.get(line_key(text), ()):
        cased = cased.replace(old, new)
    return cased


# A web address keeps its words as written ("www.facebook.com/...").
URL = re.compile(r"\S*\.(?:com|net|org)\b\S*", re.IGNORECASE)
# A grade letter: before -plus/-minus ("a d-plus"), or quoted ("your 'a' game"); only a-f, so "rock 'n' roll" stays.
GRADE = re.compile(r"\b[a-f](?=-(?:plus|minus)\b)|(?<=')[a-f](?=')", re.IGNORECASE)
GAZETTEER = re.compile(r'\b(?:' + '|'.join(sorted(
    {p.lower() for group in PLACES.split('|')
     for p in ([group] if ' ' in group and group.split()[0] in MULTI_WORD else group.split())}
    | {p.lower() for p in PROPER_PHRASES}, key=len, reverse=True)) + r')\b', re.IGNORECASE)
SUBSTRING_MIN = 12                     # recase_program: shorter strings are too common to place inside a twin line
ACRONYM = re.compile(r"(?<![A-Za-z.])(?:[A-Za-z]\.){2,}")
# A dot after an abbreviation or a dotted acronym doesn't end the sentence ("mr. hotpants", "h.e.c.t.o.r. method").
# A word after an honorific is a name ("mr. narrator" -> "Mr. Narrator").
HONORIFIC = re.compile(r"\b(?:mr|mrs|ms|dr)\.\s+$", re.IGNORECASE)
ABBREVIATION = re.compile(r"(?:\b(?:mr|mrs|ms|dr|vs|jr|sr|st)\.|(?<![A-Za-z.])(?:[A-Za-z]\.){2,})[\"'`)]*\s+$",
                          re.IGNORECASE)


def twin_records(expd_folder, library, twin_of=None, twin_files=()):
    """The library records of the episodes telling the download `twin_of`'s story (pairs.related), or of a built-in
    story's twin files (`twin_files`, by name)."""
    import pairs as pairing
    records = list(pairing.related(Path(expd_folder), Path(library), twin_of)) if twin_of is not None else []
    if twin_files:
        manifest = json.loads((Path(library) / 'library.json').read_text(encoding='utf-8'))
        records += [record for record in manifest['episodes'] if record.get('name') in twin_files and 'file' in record]
    return records


def learn_from_library(expd_folder, library, exclude=(), twin_of=None, twin_files=()):
    """The dictionary learned from every New Rules download paired with a library episode (pairs.py), and, for the
    download named `twin_of`, the strings of the episodes telling its story (`pairs.related`: its twin, or both
    stories the SHS 11 Demos excerpt) by lowercase text (`exact`, for recase_program), and their titles:
    (dictionary, exact, titles). A built-in story names its twin's library file instead (`twin_files`: Dancing Queen's
    Homecoming Queen). `exclude` leaves stories out of the dictionary (casing_eval measures it that way)."""
    from exp_runtime.decode.bytecode import decode_program
    from exp_runtime.exp import ExpArchive
    import newrules
    import pairs as pairing
    data, exact = [], {}
    for pair in pairing.pair(Path(expd_folder), Path(library)):
        if not pair['paired'] or pair['expd'] in exclude:
            continue
        episode = newrules.read_expd((Path(expd_folder) / pair['expd']).read_bytes())
        archive = ExpArchive((Path(library) / pair['file']).read_bytes())
        theirs = [straight(t) for r in archive.entries if archive.read(r)[:4] == b'kiwi'
                  for _, t in strings(decode_program(archive.read(r)))]
        data.append(([straight(t) for p in episode.scripts.values() for _, t in strings(p)], theirs))
    titles, related = [], []
    records = twin_records(expd_folder, library, twin_of, twin_files)
    if records:
        for record in records:
            archive = ExpArchive((Path(library) / record['file']).read_bytes())
            titles.append(record['titles'][0])
            for r in archive.entries:
                if archive.read(r)[:4] != b'kiwi':
                    continue
                for _, text in strings(decode_program(archive.read(r))):
                    text = straight(text)
                    related.append(text)
                    # the twins keep some lowercase leftovers: the best-cased copy wins
                    if capitals(text) > capitals(exact.get(text.lower(), '')):
                        exact[text.lower()] = text
    uses = {}
    dictionary = learn(data, uses)
    # A capital the pairs teach from a use or two (THIN_CAPITAL: "the Leech King", "my Love Wagon") is checked against
    # how the whole library writes the word: written lowercase more often than capitalized as a word of its own (not
    # inside a name like "Winter Formal"), it stays lowercase ("a leech", "a station wagon", "winter"). Capitals the
    # pairs see often (names, "I") are left alone.
    everywhere = library_word_forms(Path(library))
    for word, written in dictionary.items():
        if written != word and uses.get(word, 0) <= THIN_CAPITAL and word in everywhere:
            lower, alone, exact_form = everywhere[word]
            if lower > (exact_form.get(written, 0) if written.isupper() else alone):
                dictionary[word] = word
    # Words of this story that the other stories never teach ("samantha"): written as the related episodes write them
    # inside a sentence, capitalized only when they almost always are.
    for word, written in story_words(related).items():
        dictionary.setdefault(word, written)
    return dictionary, exact, titles


@functools.lru_cache(maxsize=2)
def library_word_forms(library):
    """{lowercase word: (lowercase uses, capitalized uses standing alone, Counter of every written form)} off sentence
    starts, over every string of every episode in the library (translations left out, pairs.library_episodes). A
    capital next to another capitalized word belongs to a name ("Winter Formal", "Auto Shop") and is not counted
    alone; all-caps shouting is not a capital either."""
    import pairs as pairing
    lower, alone, forms = Counter(), Counter(), defaultdict(Counter)
    for _, programs in pairing.library_episodes(Path(library)):
        for program in programs:
            for _, text in strings(program):
                text = straight(text)
                starts = sentence_starts(text)
                words = list(WORD.finditer(text))
                for n, match in enumerate(words):
                    word = match.group()
                    if match.start() in starts or (match.start() and text[match.start() - 1] == '$'):
                        continue
                    key = word.lower()
                    forms[key][word] += 1
                    if word == key:
                        lower[key] += 1
                    elif word[0].isupper() and not word.isupper():
                        before = words[n - 1] if n and not text[words[n - 1].end():match.start()].strip(' -') else None
                        after = (words[n + 1] if n + 1 < len(words)
                                 and not text[match.end():words[n + 1].start()].strip(' -') else None)
                        if not any(other is not None and other.group()[0].isupper() for other in (before, after)):
                            alone[key] += 1
    return {key: (lower[key], alone[key], forms[key]) for key in forms}


def story_words(texts):
    """{lowercase word: its written form} from mixed-case texts, by how each word is written off a sentence start."""
    forms = defaultdict(Counter)
    for text in texts:
        starts = sentence_starts(text)
        for match in WORD.finditer(text):
            if match.start() not in starts and not (match.start() and text[match.start() - 1] == '$'):
                forms[match.group().lower()][match.group()] += 1
    result = {}
    for word, counts in forms.items():
        written, count = counts.most_common(1)[0]
        result[word] = written if written == word or count >= CAPITAL_SHARE * sum(counts.values()) else word
    return result


# The curly quotes as the games' fonts hold them, which the engine draws as ' (profile.py): five New Rules stories write
# seven lines' apostrophes so. Not counted as text, those lines stayed all in lowercase (audit TRN-4).
QUOTES = b'\x18\x19'
# ...and only a line with one inside a word: a table of numbers holds those bytes too (Dancing Queen's would have changed).
QUOTED_WORD = re.compile(rb'(?=.* )(?=.*[a-z]{3}).*[A-Za-z][\x18\x19][A-Za-z]', re.S)


def straight(text):
    """`text` with its QUOTES as ', to be compared and cased as the same words written with one are."""
    return text.replace('\x18', "'").replace('\x19', "'")


def strings(program):
    """(address, text) of every printable NUL-terminated string that starts on a word after another string's end."""
    data = struct.pack(f'>{len(program.main_words)}H', *program.main_words)
    result, start = [], 0
    while start < len(data):
        end = data.find(b'\0', start)
        if end < 0:
            break
        raw = data[start:end]
        if len(raw) >= 2 and all(32 <= b < 127 or b in (9, 10) or b in QUOTES for b in raw) \
                and (not any(b in QUOTES for b in raw) or QUOTED_WORD.search(raw)):
            result.append((start // 2, raw.decode('latin-1')))
        start = (end + 2) // 2 * 2
    return result


def norm(text):
    return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()


def sentence_starts(text):
    """The start offsets of words that begin a sentence."""
    starts = set()
    for match in WORD.finditer(text):
        before = text[:match.start()]
        if (SENTENCE_END.search(before) and not ABBREVIATION.search(before)) or not before.strip(' `"\'(.'):
            starts.add(match.start())
    return starts


def learn(pairs, uses=None):
    """`pairs`: (New Rules strings, smartphone strings) per story. Returns {lowercase word: written form}; `uses`, a
    dict, gets how many times each word was seen written that way."""
    forms = defaultdict(Counter)
    for ours, theirs in pairs:
        cased = {}
        for text in theirs:
            cased.setdefault(norm(text), text)
        for text in ours:
            twin = cased.get(norm(text))
            if twin is None:
                continue
            starts = sentence_starts(twin)
            twin_words = [(m.start(), m.group()) for m in WORD.finditer(twin)]
            our_words = [m.group() for m in WORD.finditer(text)]
            if [w.lower() for _, w in twin_words] != [w.lower() for w in our_words]:
                continue
            for (offset, written), lower in zip(twin_words, our_words):
                if offset not in starts:
                    forms[lower.lower()][written] += 1
    dictionary = {}
    for word, counts in forms.items():
        written, count = counts.most_common(1)[0]
        if written != word and count < CAPITAL_SHARE * sum(counts.values()) and word in counts:
            written = word
        dictionary[word] = written
        if uses is not None:
            uses[word] = counts[written]
    return dictionary


# Words a headline leaves lowercase unless they start or end it.
MINOR_WORDS = {'a', 'an', 'the', 'and', 'but', 'or', 'nor', 'for', 'of', 'on', 'at', 'to', 'by', 'in', 'from', 'with',
               'as', 'vs'}


def headline_case(text):
    """A title card's title: every word capitalized but minor ones inside it ("bonus scene!" -> "Bonus Scene!").
    Capitals already there stay; a `$KEY` and a format's `%s` are left alone ("%s morning." -> "%s Morning.")."""
    words = list(WORD.finditer(text))
    out = list(text)
    for n, match in enumerate(words):
        if match.start() > 0 and text[match.start() - 1] in '$%':
            continue
        if match.group().lower() in MINOR_WORDS and 0 < n < len(words) - 1:
            continue
        out[match.start()] = text[match.start()].upper()
    return ''.join(out)


def capitals(text):
    return sum(c.isupper() for c in text)


def title_case(text):
    """Names: every word capitalised ("mr. hotpants" -> "Mr. Hotpants")."""
    out = list(text)
    for match in WORD.finditer(text):
        if match.start() == 0 or text[match.start() - 1] != '$':
            out[match.start()] = text[match.start()].upper()
    return ''.join(out)


def known_form(lower, dictionary, names):
    """How a lowercase word is written: one of New Rules' own names, the dictionary's form, a name capitalized, a common
    acronym, or None."""
    if lower in OWN_NAMES:
        return OWN_NAMES[lower]
    if lower in dictionary:
        return dictionary[lower]
    if lower in names:
        return lower[:1].upper() + lower[1:]
    return COMMON_ACRONYMS.get(lower)


def apply(text, dictionary, names=(), unknown=None):
    """`text` with sentence case and the dictionary's forms; `names` are written with capitals. Same length."""
    out = list(text)
    starts = sentence_starts(text)
    places = set()
    for match in GAZETTEER.finditer(text):                  # "baton rouge" -> "Baton Rouge"
        out[match.start():match.end()] = string.capwords(match.group())
        places.update(range(match.start(), match.end()))
    for match in URL.finditer(text):                        # "www.facebook.com/..." stays as written
        places.update(range(match.start(), match.end()))
    for match in WORD.finditer(text):
        word = match.group()
        if match.start() > 0 and text[match.start() - 1] == '$' or match.start() in places:
            continue                                        # a $KEY substitution, or a place name
        lower = word.lower()
        written = known_form(lower, dictionary, names)
        for ending in ("'s", "s'", "'", 's'):               # "zoe's" as "Zoe" is written, "'ryan'", "djs" as "DJ"
            if written is None and lower.endswith(ending):
                base = known_form(lower[:-len(ending)], dictionary, names)
                # a plural only after an acronym: "marks" isn't "Marks"
                if base is not None and base != lower[:-len(ending)] and (ending != 's' or base.isupper()):
                    written = base + word[-len(ending):]
        if written is None:
            written = lower
            if unknown is not None and lower not in ('a',):
                unknown[lower] += 1
        if match.start() in starts or HONORIFIC.search(text[:match.start()]):
            written = written[:1].upper() + written[1:]
        if len(written) == len(word):
            out[match.start():match.end()] = written
    for match in ACRONYM.finditer(text):                    # "h.e.c.t.o.r." -> "H.E.C.T.O.R."
        out[match.start():match.end()] = match.group().upper()
    for match in GRADE.finditer(text):                      # "a d-plus" -> "a D-plus"
        out[match.start()] = match.group().upper()
    for match in QUOTED_TITLES.finditer(text):              # "'the valley'" -> "'The Valley'"
        out[match.start():match.end()] = string.capwords(match.group())
    for match in OWN_TITLE.finditer(text):                  # "the beatdown of `'06`" -> "The Beatdown of `'06`"
        written = iter(OWN_TITLES[match.group().replace('`', '').lower()])
        out[match.start():match.end()] = [c if c == '`' else next(written) for c in match.group()]
    return ''.join(out)


KEY = re.compile(r'\$[A-Za-z]\w*')


def _write(data, address, text, cased):
    """`cased` over `text` in the script's data bank, which has room for exactly its length: a longer one ran into the next
    string, and nothing said so (audit TRN-2)."""
    old, new = text.encode('latin-1'), cased.encode('latin-1')
    if len(new) != len(old):
        raise ValueError(f'A casing fix changes the length of the line at {address}: {len(old)} to {len(new)} characters')
    data[address * 2:address * 2 + len(new)] = new


def unify_keys(programs, addresses=None):
    """{resource: main words} with every `$KEY` written the way the story writes it most often with capitals. The keys
    are registered from strings the twin cased ("$kenji" -> "$Kenji"), while a string with no twin match leaves its
    `$kenji` alone, and SHS substitutes keys case-sensitively (Dancing Queen's survey showed "$kenji"). `addresses`:
    resource -> the string addresses to touch, where its data holds other words (recase_program's)."""
    forms = defaultdict(Counter)
    for rid, program in programs.items():
        for address, text in strings(program):
            if addresses and rid in addresses and address not in addresses[rid]:
                continue
            for match in KEY.finditer(text):
                if match.group() != match.group().lower():
                    forms[match.group().lower()][match.group()] += 1
    written = {key: counts.most_common(1)[0][0] for key, counts in forms.items()}
    out = {}
    for rid, program in programs.items():
        data = bytearray(struct.pack(f'>{len(program.main_words)}H', *program.main_words))
        for address, text in strings(program):
            if addresses and rid in addresses and address not in addresses[rid]:
                continue
            fixed = KEY.sub(lambda m: written.get(m.group().lower(), m.group()), text)
            if fixed != text:
                _write(data, address, text, fixed)
        out[rid] = tuple(struct.unpack(f'>{len(program.main_words)}H', bytes(data)))
    return out


def recase_program(program, dictionary, names=(), titles=(), addresses=None, unknown=None, exact=None,
                   headlines=(), fixes=False):
    """The program's main data bank with every string (or those at `addresses`) cased in place. A string the paired
    smartphone story writes too (`exact`: lowercase text -> its casing) takes that casing; one equal to a known
    mixed-case title (`titles`) takes its casing; a name (`names`, lowercase) is title-cased. A title card's title
    (`headlines`: addresses) is headline-cased. `fixes`: apply the owner's read (owner_fixes) last."""
    words = list(program.main_words)
    data = bytearray(struct.pack(f'>{len(words)}H', *words))
    known = {title.lower(): title for title in titles}
    known.update(exact or {})
    # New Rules often splits one smartphone line into several strings: a string found inside a twin line copies its
    # casing letter for letter, starting with a capital.
    twin = '\n'.join((exact or {}).values())
    twin_lower = twin.lower()
    # A title inside a line is written as the title only where the twins write it so at least as often as otherwise:
    # Winter Queen and Prom Night are names there, while "the concert" and "a skate video" are ordinary words (owner's
    # read, 2026-12-11). A story with no twin keeps its title; so does a title in quotes or after "playing".
    cores = []
    for title in titles:
        core = re.sub(r'^\d+:\s*', '', title).rstrip('!?.').strip()
        if core and ' ' in core:
            as_title = twin.count(core)
            cores.append((core, as_title >= twin_lower.count(core.lower()) - as_title))
    for address, text in strings(program):
        if addresses is not None and address not in addresses:
            continue
        written, text = text, straight(text)
        found = []
        if len(text) >= SUBSTRING_MIN and text == text.lower():
            start = twin_lower.find(text)
            while start >= 0 and len(found) < 20:
                if start > 0 and twin[start - 1].isalnum() and text[0].isalnum():
                    start = twin_lower.find(text, start + 1)     # inside a word or key ("$SUPERZOE tries...")
                    continue
                piece = list(twin[start:start + len(text)])
                for match in WORD.finditer(text):           # "$ZOE tries…" is a name key there: "Zoe tries…" here
                    if start + match.start() > 0 and twin[start + match.start() - 1] == '$':
                        piece[match.start():match.end()] = title_case(match.group())
                piece = ''.join(piece)
                found.append(piece[:1].upper() + piece[1:])
                start = twin_lower.find(text, start + 1)
        candidates = ([known[text]] if text in known else []) + found
        if candidates:
            cased = max(candidates, key=capitals)
        elif text in names:
            cased = title_case(text)
        else:
            cased = apply(text, dictionary, {w for name in names for w in WORD.findall(name)}, unknown)
        for core, everywhere in cores:                       # the story's own title (and related ones) inside a line
            pattern = r'\b' + re.escape(core) + r'\b' if everywhere else r"(?:(?<=['`])|(?<=playing ))" + re.escape(core)
            cased = re.sub(pattern, lambda m: core, cased, flags=re.IGNORECASE)
        if address in headlines:
            cased = headline_case(cased)
        if fixes:
            cased = owner_fixes(text, cased)
        if written != text and len(cased) == len(written):          # (its own quotes back, where they were)
            cased = ''.join(old if ord(old) in QUOTES else new for old, new in zip(written, cased))
        _write(data, address, written, cased)
    return tuple(struct.unpack(f'>{len(words)}H', bytes(data)))
