"""Export Skip Promos' Surveys & Link Questions and Faceplace Ads lists (packages/engine/src/exp_runtime/survey_lines_data.py) from the
owner's review (reference/SKIP_SURVEYS_REVIEW.md, ROADMAP 3.51, agreed 2026-12-09).

    python tools/export_survey_lines.py --shs-library SHS --cod-library COD [--library OTHER ...]

Every choice and line below is looked up in the libraries' scripts (their own text), so one that no script has stops the
export, and a line's episodes are those that have it (of the ones named here). The module keeps digests only
(promo_lines.digest), as promo_lines_data does.
"""
import argparse
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packages/engine/src'))
sys.path.insert(0, str(ROOT / 'packages/formats/src'))
sys.path.insert(0, str(ROOT / 'tools'))

import _table  # noqa: E402
from exp_runtime.exp import ExpArchive  # noqa: E402
from exp_runtime.promo_lines import digest, options_digest  # noqa: E402

OUTPUT = ROOT / 'packages/engine/src/exp_runtime/survey_lines_data.py'

# Choices answered by their options (S1, S3 row 10, row 14): the options as the script has them -> the one answered.
BY_OPTIONS = {
    'Take Survey.|Skip Survey.': 'Skip Survey.',                                        # S1 (NR spells it in lower case)
    'Check out High School Story!|Continue on to the poll!': 'Continue on to the poll!',  # row 10
    # row 10's opening run: Autumn's lines before it go, so its menu gets the episode (2026-12-09 build)
    'Go to the High School Story app!|See a sneak peek of High School Story!|Play the Surviving High School episode!':
        'Play the Surviving High School episode!',
    # ...and the menu after its sneak peek, for the skip switched on there. Left off, its answers counted, and with the
    # skip on nobody could give them: those three episodes stopped at 99% (owner's question, 2026-12-30)
    'Go to the High School Story app!|Play the Surviving High School episode!': 'Play the Surviving High School episode!',
    "Check out 'Ghost Harvest'.|Unlock your Maskmaker Ghost [Requires Ghost Harvest]|Continue on to Cause of Death.":
        'Continue on to Cause of Death.',                                               # row 14 (owner, 2026-12-09)
}
# Choices answered by their question (rows 8, 9, 11, 12): the question -> the answers taken as its "No".
BY_QUESTION = {
    'Do you want to check out the SHS novel in iBooks?': ('No, thanks!',),
    'Do you want to check out the `How to Be a Star` novel in iTunes?': ('No, thanks!',),
    "Would you like to check out 'Surviving High School'?": ('No.', 'No, thanks.'),
    "Would you like to check out 'Cause of Death'?": ('No.', 'No, thanks.'),
}
# Lines skipped with the kind, in the episodes named (each a plug's lead-in, a reply to its "No" or a call to the poll).
LINES = {
    # row 8, 9: the replies to the novel questions' "No, thanks!"
    'No problem! Thanks for playing, everyone! We love you!': ('3_6_The_Snow_Ball_2.exp', '3_8_Howards_Holidays.exp',
                                                               'A_New_Start_Season_3.exp'),
    'No sweat! Thanks for playing, everyone!': ('6_2_Cheer_Off.exp', '6_3_Howtodateanerd.exp', '6_4_This_Friday_Night.exp',
                                                '6_5_TheNewestCheerleader.exp', '6_6_Talent_Search.exp',
                                                '6_7_Talent_Show.exp', '6_8_GraduationStories.exp'),
    # row 10: Autumn's run before "Check out High School Story! | Continue on to the poll!"
    **{text: ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp')
       for text in ("Whew! It's nice to be back!", 'Hey, everyone! Autumn here!', 'I have some wonderful news!',
                    'The creators of Surviving High School have made a `brand new` game called `High School Story`, '
                    'available now in the App Store!',
                    "Even though Lindsay's still mean to me, she's got nothing on the people at my new school!",
                    "Want to know what I've been doing since I left? Well, check me out in the `new` game, "
                    "`High School Story!`",
                    '`High School Story` is available in the App Store now! Go check it out!',
                    'If you want, you can check out the High School Story app directly or get a sneak peek of the game!')},
    # row 11 (CoD) and row 12 (SHS): What Happened To Colt's cross-plugs
    "Want to know who Colt is, or why he's involved in `Cause of Death`?": ('What_Happened_To_Colt_Part_2.exp',),
    "Download 'What Happened to Colt, Part 1' in the game `Surviving High School`, now available for free on the App "
    "Store!": ('What_Happened_To_Colt_Part_2.exp',),
    "To find out what happens next, download 'What Happened To Colt, Part 2' in the game 'Cause of Death', now available "
    "for FREE on the app store!": ('What_Happened_To_Colt_1.exp',),
    # row 14: the Ghost Harvest plug before its choice (the story lines before it stay)
    **{text: ('Halloween_Special_Dead_Man_Walking_1.exp',)
       for text in ('Find out today in `Ghost Harvest`, available for Free on the App Store...',
                    'And get your very own `special ghost` based on The Maskmaker!',
                    'Would you like to play Ghost Harvest?')},
    # S4: lines that only point at the poll
    'But before you go, please fill out our poll to tell us how you feel.': ('11_0_April_Fools.exp',),
    "You're about to cast your vote for President in the poll at the end of the episode!": (
        '11_5_The_Campaign_Trail.exp', 'Set_11.exp'),
    'Cast your vote in the poll at the end of this episode for Taylor, Colt, Sara, Ben, Amanda, or Justin for President!':
        ('11_5_The_Campaign_Trail.exp', 'Set_11.exp'),
    'Vote now! Polls close at 12:00PM Pacific Standard Time, on September 27, 2011!': (
        '7_2_Homecoming_Princesses.exp', '7_4_Big_Shoes_To_Phil.exp', '7_5_Homecoming_The_Game.exp'),
}
# Row 10's closing run: High School Story's five store pictures between Autumn's lines (the same five in each episode),
# passed with them: episode -> the presentations' asset ids.
PICTURES = {'7_7_Gameofcones1.exp': (26024, 26027, 26028, 26029, 26030),
            'The_Conned_Artist_1_Promotion.exp': (26012, 26015, 26016, 26017, 26018),
            'The_Conned_Artist_2_Promotion.exp': (26021, 26024, 26025, 26026, 26027)}
# Faceplace Ads (ROADMAP 3.67, owner 2026-12-09; reference/CROSS_GAME_LINKS_REVIEW.md): the posts on Football Star's
# wall that only advertise another game (each posted by no character, with a "Tap here..." link after it).
FACEPLACE_ADS = ('Like football? Try Madden NFL 11!', 'Looking for another fun game to try?', 'Feel like taking a drive?',
                 'Want to try more games?', 'Looking to play something a little scarier?',
                 'Want to meet a guy who makes Adam look like a helpless kitten by comparison?')
FACEPLACE_EPISODES = ('Football_Star.exp',)
# Skipped only right after a skipped line (row 9: Kimi's kiss after her reply).
CONNECTORS = {'Mwah!': ('6_2_Cheer_Off.exp', '6_3_Howtodateanerd.exp', '6_4_This_Friday_Night.exp',
                        '6_5_TheNewestCheerleader.exp', '6_6_Talent_Search.exp', '6_7_Talent_Show.exp',
                        '6_8_GraduationStories.exp')}


def picture_digests(directories):
    """{episode: sorted image digests} for PICTURES' episodes (each must hold its listed images)."""
    import json
    from hashlib import sha256
    out = {}
    for directory in directories:
        data = json.loads((directory / 'library.json').read_text(encoding='utf-8'))
        for record in data.get('episodes', ()):
            if record.get('name') in PICTURES and 'file' in record:
                archive = ExpArchive((directory / record['file']).read_bytes())
                images = [archive.read(asset) for asset in PICTURES[record['name']]]
                if not all(image[:4] == b'\x89PNG' or image[:2] == b'\xff\xd8' for image in images):
                    raise SystemExit(f"{record['name']}: a listed picture isn't an image")
                out[record['name']] = sorted(sha256(image).hexdigest() for image in images)
    return out


def library_texts(directory):
    """{script text: {episode file names}} for every text in a library's episode scripts (option lists whole, as the
    script has them), read as tools/export_promo_lines.py reads them."""
    import json
    from export_promo_lines import strings
    found = defaultdict(set)
    data = json.loads((directory / 'library.json').read_text(encoding='utf-8'))
    for record in data.get('episodes', ()):
        if 'file' not in record:
            continue
        try:
            programs = ExpArchive((directory / record['file']).read_bytes()).programs()
        except Exception as error:                      # noqa: BLE001 (an episode whose scripts don't decode: skipped)
            print('skipped', record.get('name'), error, file=sys.stderr)
            continue
        for program in programs.values():
            for text in strings(program):
                found[text].add(record['name'])
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--shs-library', type=Path, required=True)
    parser.add_argument('--cod-library', type=Path, required=True)
    parser.add_argument('--library', type=Path, action='append', default=[])
    _table.add_check(parser)
    args = parser.parse_args()
    found = defaultdict(set)
    for directory in (args.shs_library, args.cod_library, *args.library):
        for text, episodes in library_texts(directory).items():
            found[text] |= episodes

    def where(text):
        episodes = found.get(text) or found.get(text.encode('utf-8').decode('latin-1'))
        if not episodes:
            raise SystemExit(f'No script has {text!r}')
        return episodes

    options = {}
    for listed, answer in BY_OPTIONS.items():
        where(listed)
        assert answer in listed.split('|')
        options[options_digest(listed.split('|'))] = digest(answer)
    questions = {}
    for question, answers in BY_QUESTION.items():
        where(question)
        questions[digest(question)] = tuple(sorted(digest(answer) for answer in answers))
    lines, connectors = {}, {}
    for table, out in ((LINES, lines), (CONNECTORS, connectors)):
        for text, episodes in table.items():
            missing = set(episodes) - where(text)
            if missing:
                raise SystemExit(f'{text!r} is not in {sorted(missing)}')
            out[digest(text)] = tuple(sorted(episodes))

    for text in FACEPLACE_ADS:
        if not set(FACEPLACE_EPISODES) & where(text):
            raise SystemExit(f'{text!r} is not in {FACEPLACE_EPISODES}')
    ads = tuple(sorted(digest(text) for text in FACEPLACE_ADS))
    pictures = picture_digests((args.shs_library, args.cod_library, *args.library))
    if set(pictures) != set(PICTURES) or len({tuple(digests) for digests in pictures.values()}) != 1:
        raise SystemExit(f'the store pictures differ or are missing: {sorted(pictures)}')

    def block(name, table):
        return [f'{name} = {{'] + [f'    {key!r}: {value!r},' for key, value in sorted(table.items())] + ['}', '']

    body = ['"""Skip Promos\' Surveys & Link Questions list, exported by tools/export_survey_lines.py from the owner\'s review',
            '(reference/SKIP_SURVEYS_REVIEW.md, ROADMAP 3.51, 2026-12-09). Digests only (promo_lines.digest; a choice\'s options',
            'by promo_lines.options_digest), no story text. Re-export after a review change."""', '',
            '# A choice answered by its options: their digest -> the answer\'s.', *block('BY_OPTIONS', options),
            '# A choice answered by its question: its digest -> the answers taken as its "No".',
            *block('BY_QUESTION', questions),
            '# Lines skipped with the kind, in these episodes only.', *block('LINES', lines),
            '# Skipped only right after a skipped line, in these episodes.', *block('CONNECTORS', connectors),
            "# Presentations passed with the kind: episode -> their asset ids (another game's store pictures).",
            *block('PICTURES', PICTURES),
            "# Faceplace Ads: the wall posts (by no character) that only advertise another game, by their digests.",
            f'FACEPLACE_ADS = frozenset({ads!r})', '']
    _table.write(OUTPUT, '\n'.join(body), args.check)
    print(f'{OUTPUT}: {len(options)} by options, {len(questions)} by question, {len(lines)} lines, '
          f'{len(connectors)} connectors')


if __name__ == '__main__':
    main()
