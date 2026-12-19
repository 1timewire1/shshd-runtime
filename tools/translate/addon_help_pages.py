"""shshd-runtime: each add-on game's own Help pages, packed in its add-on (ROADMAP 3.72, ADDON_HELP_PLAN.md stage 3; owner,
2026-12-17).

The pages are the original game's help, adapted and filled out (decision 6), so they're the game's content and never part
of this project: they're written, and reviewed by the owner, as one Markdown file per game in the owner's reference folder
(`reference/addon-help-pages/<game key>.md`), and this tool packs them into the add-on's Help record (resource 26947,
`addon_help.HELP`; format in docs/ADDONS.md "Help pages").

A page file: optional notes first (ignored), then each page as a level-2 heading (its title) and its body, up to the next
level-2 heading. Anything in `<!-- ... -->` is a review note, not shown. Bodies keep
their paragraphs (blank lines) and the input token (`{tap}`, `{Touch the screen|Click|Press A}`...).

Usage:
    addon_help_pages.py check [--pages FOLDER]                       parse every game's pages and report them
    addon_help_pages.py patch IN.exp OUT.exp GAME... [--pages FOLDER] add the pages of GAME (keys) to a built add-on and
                                                                     raise its revision by one (every other record kept)
                                                    [--same-revision] (or keep its revision: one never given to players)
Builders call `help_resources(games)` to put the same record in a fresh build.
"""
import argparse
import json
import re
import struct
import sys
from pathlib import Path

HELP_ID = 26947
PAGES = Path(__file__).resolve().parents[3] / 'reference' / 'addon-help-pages'
_COMMENT = re.compile(r'<!--.*?-->', re.S)


def read_pages(path):
    """[(title, body)] of one game's page file."""
    text = _COMMENT.sub('', Path(path).read_text(encoding='utf-8')).replace('\r\n', '\n')
    pages, title, lines = [], None, []
    for line in text.split('\n'):
        if line.startswith('## '):
            if title is not None:
                pages.append((title, '\n'.join(lines).strip('\n')))
            title, lines = line[3:].strip(), []
        elif title is not None:
            lines.append(line.rstrip())
    if title is not None:
        pages.append((title, '\n'.join(lines).strip('\n')))
    body = [(t, re.sub(r'\n{3,}', '\n\n', b)) for t, b in pages]
    if not body:
        raise ValueError(f'{path}: no pages (a page starts at a "## Title" line)')
    for title, text in body:
        if not title or not text:
            raise ValueError(f'{path}: page {title!r} is empty')
    return body


def help_record(games, folder=PAGES):
    """The Help record's bytes for game keys `games`."""
    record = {'version': 1, 'games': {}}
    for game in games:
        record['games'][game] = [{'title': title, 'body': body}
                                 for title, body in read_pages(Path(folder) / f'{game}.md')]
    return json.dumps(record, ensure_ascii=False, indent=1).encode('utf-8')


def help_resources(games, folder=PAGES):
    return {HELP_ID: help_record(games, folder)}


def help_resources_here(games, folder=PAGES):
    """A builder's Help record for `games` ({resource: bytes}), or {} where the owner's reference folder isn't here (a build
    elsewhere then lacks the pages, and says so)."""
    missing = [game for game in games if not (Path(folder) / f'{game}.md').exists()]
    if missing:
        print(f'Help pages: {", ".join(missing)} not found in {folder}, so this build has none')
        return {}
    return help_resources(games, folder)


def patch(source, target, games, folder=PAGES, *, replace=None, same_revision=False):
    """Write `source` (a built add-on) to `target` with the Help record of `games` and its revision raised by one, the
    other records copied as they are, a record at a time (an add-on can be 800 MB). `replace`: {resource: bytes} other
    records to replace or add as well. `same_revision`: keep the revision (a revision never given to players, rebuilt:
    an import replaces a held add-on of the same revision whose file differs). Returns (addon id, old revision, new
    revision)."""
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / 'packages' / sub / 'src') for sub in ('formats', 'engine')]
    from exp_runtime.addons import RESOURCE as ADDON_RECORD, addon_record, provides_bytes
    from exp_runtime.addon_help import parse
    from exp_runtime.exp import LazyExpArchive
    archive = LazyExpArchive(source)
    record = addon_record(archive)
    if record is None or record[0] != 'provides':
        raise ValueError(f'{source} is not an add-on')
    provides = record[1]
    revision = provides['revision'] + (0 if same_revision else 1)
    new = dict(replace or {})
    if games:                                               # (none: only `replace`'s records change; addon_choice_marks)
        data = help_record(games, folder)
        parse(data)                                         # (the runtime's own check)
        new[HELP_ID] = data
    new[ADDON_RECORD] = provides_bytes(provides['id'], provides['title'], revision, list(provides.get('supersedes', ())))
    ids = sorted(set(archive.entries) | set(new))
    with open(source, 'rb') as stream:
        sizes = {}                                          # (each kept record's whole length: its header and bytes)
        for resource in ids:
            if resource not in new:
                stream.seek(archive.entries[resource])
                sizes[resource] = 12 + struct.unpack('>I', stream.read(4))[0]
        offset = 9 + 6 * len(ids)
        index = bytearray()
        for resource in ids:
            index += struct.pack('>HI', resource, offset)
            offset += 12 + len(new[resource]) if resource in new else sizes[resource]
        if offset > 0xffffffff:
            raise ValueError('EXP exceeds the native 32-bit archive size')
        with open(target, 'wb') as out:
            out.write(b'CSPUD' + struct.pack('>I', len(ids)) + index)
            for resource in ids:
                if resource in new:
                    out.write(struct.pack('>III', len(new[resource]), len(new[resource]), 0) + new[resource])
                    continue
                stream.seek(archive.entries[resource])
                left = sizes[resource]
                while left:
                    chunk = stream.read(min(left, 1 << 20))
                    if not chunk:
                        raise ValueError(f'{source}: resource {resource} is cut short')
                    out.write(chunk)
                    left -= len(chunk)
    check = LazyExpArchive(target)                          # (the copy reads back: every record, its Help and revision)
    for resource in ids:
        if resource in new and check.read(resource) != new[resource]:
            raise ValueError(f'{target}: resource {resource} did not read back')
    return provides['id'], provides['revision'], revision


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    checking = commands.add_parser('check')
    checking.add_argument('--pages', type=Path, default=PAGES)
    patching = commands.add_parser('patch')
    patching.add_argument('source', type=Path)
    patching.add_argument('target', type=Path)
    patching.add_argument('games', nargs='+')
    patching.add_argument('--pages', type=Path, default=PAGES)
    patching.add_argument('--same-revision', action='store_true',
                          help='keep the revision (one never given to players, rebuilt)')
    args = parser.parse_args(argv)
    if args.command == 'check':
        for path in sorted(args.pages.glob('*.md')):
            if path.stem.upper() == path.stem:              # (README.md and other notes)
                continue
            pages = read_pages(path)
            print(f'{path.stem}: ' + ', '.join(f'{title} ({len(body.split())} words)' for title, body in pages))
    else:
        addon, old, new = patch(args.source, args.target, args.games, args.pages, same_revision=args.same_revision)
        print(f'{addon}: revision {old} -> {new}, Help pages of {", ".join(args.games)} added: {args.target}')


if __name__ == '__main__':
    main()
