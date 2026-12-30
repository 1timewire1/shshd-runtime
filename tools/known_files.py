"""The episodes and add-ons the project already has, for Report a Problem (known_files.py; owner, 2026-12-28).

    python tools/known_files.py scan INDEX ROOT [ROOT...] [--skip NAME ...]     find every EXP file under the roots
    python tools/known_files.py write INDEX [INDEX...]                          the app's list from the indexes
    python tools/known_files.py find INDEX ID [ID...]                           where a report's episode or add-on is

`scan` tells an EXP by its first bytes, not its name, and looks inside ZIPs (IPAs, APKs, JARs, app backups), tars and, with
7-Zip, RARs, one inside another too. INDEX is a JSON of {sha256: what it is and where}, kept outside the repository: it
names files on the maintainer's computer. A later scan reads only the files that changed, and nothing found before is ever
dropped (an old build's file may have been deleted since; `find` says so). `write` and `find` take a folder for all the
indexes in it.

`write` puts only the first eight bytes of each digest in the app (packages/player/src/exp_runtime/known_files_data.py)."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
for package in ('formats', 'engine', 'player'):
    sys.path.insert(0, str(ROOT / 'packages' / package / 'src'))
OUT = ROOT / 'packages' / 'player' / 'src' / 'exp_runtime' / 'known_files_data.py'
SEVEN_ZIP = Path(r'C:\Program Files\7-Zip\7z.exe')
EXP, ZIP, RAR = b'CSPUD', b'PK\x03\x04', b'Rar!'
WHOLE = 64 * 1024 * 1024                # an EXP up to this is read whole, for what it is
IN_MEMORY = 256 * 1024 * 1024           # an archive in an archive: kept in memory up to this
PLACES = 6                              # paths kept for one file


def described(data):
    """What an EXP is: {kind: episode, pack, number, title, revision} or {kind: addon, ...}; {kind: unread} for a damaged one."""
    from exp_runtime.addons import addon_record
    from exp_runtime.episode_version import episode_revision
    from exp_runtime.exp import ExpArchive
    try:
        archive = ExpArchive(data)
        record = addon_record(archive)
        if record is not None and record[0] == 'provides':
            provides = record[1]
            return dict(kind='addon', addon=provides['id'], revision=provides['revision'], title=provides['title'])
        meta = archive.metadata()
        return dict(kind='episode', pack=meta.pack_id, number=meta.episode_id, title=meta.titles[0], revision=episode_revision(archive))
    except Exception as error:          # (an EXP the app would refuse is still one we have)
        return dict(kind='unread', error=str(error)[:120])


class Scan:
    def __init__(self, index, skip):
        self.path, self.skip = Path(index), {name.casefold() for name in skip}
        old = json.loads(self.path.read_text(encoding='utf-8')) if self.path.is_file() else {}
        self.found, self.read = old.get('found', {}), old.get('read', {})
        self.new = self.looked = 0
        self.failed = []

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.part')
        temporary.write_text(json.dumps(dict(found=self.found, read=self.read), indent=0, ensure_ascii=False), encoding='utf-8')
        temporary.replace(self.path)

    def keep(self, stream, first, place, shas):
        sha, size, parts = hashlib.sha256(first), len(first), [first]
        while block := stream.read(1 << 20):
            sha.update(block)
            size += len(block)
            if parts is not None:
                parts.append(block)
                if size > WHOLE:
                    parts = None
        name = sha.hexdigest()
        shas.append(name)
        entry = self.found.get(name)
        if entry is None:
            self.new += 1
            if parts is None:
                what = dict(kind='large')
                if os.path.isfile(place):
                    what = described(Path(place).read_bytes())
            else:
                what = described(b''.join(parts))
            entry = self.found[name] = dict(what, size=size, places=[])
        if place not in entry['places'] and len(entry['places']) < PLACES:
            entry['places'].append(place)

    def stream(self, stream, place, shas, depth=0):
        """One file's bytes, from its start: an EXP is kept, an archive looked into."""
        first = stream.read(8)
        if first.startswith(EXP):
            self.keep(stream, first, place, shas)
        elif depth and depth < 5 and first.startswith((ZIP, RAR)):
            with tempfile.SpooledTemporaryFile(IN_MEMORY) as whole:
                whole.write(first)
                while block := stream.read(1 << 20):
                    whole.write(block)
                whole.seek(0)
                (self.zip if first.startswith(ZIP) else self.rar)(whole, place, shas, depth)

    def zip(self, source, place, shas, depth):
        with zipfile.ZipFile(source) as archive:
            for info in archive.infolist():
                if info.is_dir() or not info.file_size:
                    continue
                try:
                    with archive.open(info) as member:
                        self.stream(member, f'{place}!{info.filename}', shas, depth + 1)
                except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, ValueError) as error:
                    self.failed.append((f'{place}!{info.filename}', str(error)[:100]))

    def rar(self, source, place, shas, depth):
        with tempfile.TemporaryDirectory(prefix='known-') as folder:
            if not isinstance(source, (str, Path)):
                inner = Path(folder) / 'inner.rar'
                with open(inner, 'wb') as out:
                    while block := source.read(1 << 20):
                        out.write(block)
                source = inner
            out = Path(folder) / 'out'
            done = subprocess.run([str(SEVEN_ZIP), 'x', '-y', f'-o{out}', str(source)], capture_output=True, stdin=subprocess.DEVNULL)
            if done.returncode:
                self.failed.append((place, f'7-Zip: {done.returncode}'))
            for path in sorted(out.rglob('*')) if out.is_dir() else ():
                if path.is_file():
                    with open(path, 'rb') as member:
                        self.stream(member, f'{place}!{path.relative_to(out).as_posix()}', shas, depth + 1)

    def file(self, path):
        place, shas = str(path), []
        try:
            stat = path.stat()
            stamp = [stat.st_size, stat.st_mtime_ns]
            if self.read.get(place, [None])[0] == stamp:
                return
            self.looked += 1
            with open(path, 'rb') as stream:
                first = stream.read(8)
                stream.seek(0)
                if first.startswith(EXP):
                    self.stream(stream, place, shas)
                elif first.startswith(ZIP):
                    self.zip(stream, place, shas, 0)
                elif first.startswith(RAR):
                    self.rar(path, place, shas, 0)
                elif path.name.lower().endswith(('.tar', '.tgz', '.tar.gz')):
                    with tarfile.open(fileobj=stream) as archive:
                        for member in archive:
                            if member.isfile():
                                self.stream(archive.extractfile(member), f'{place}!{member.name}', shas, 1)
                else:
                    return                                  # (nothing of ours: not worth a line)
        except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError, ValueError) as error:
            self.failed.append((place, str(error)[:100]))
            return
        self.read[place] = [stamp, len(shas)]

    def walk(self, root):
        if Path(root).is_file():
            self.file(Path(root))
            return
        for folder, folders, names in os.walk(root):
            folders[:] = sorted(name for name in folders if name.casefold() not in self.skip)
            for name in sorted(names):
                self.file(Path(folder) / name)
            if self.looked > 400:
                self.looked = 0
                self.save()


def scan(index, roots, skip):
    work = Scan(index, skip)
    for root in roots:
        if not Path(root).exists():
            sys.exit(f'No such folder: {root}')
        work.walk(root)
        work.save()
        print(f'{root}: {len(work.found)} files known, {work.new} new', flush=True)
    for place, error in work.failed:
        print('could not read', place, error)


def merged(places):
    """{sha256: entry} of the indexes, or folders of them, at `places`."""
    found = {}
    for place in map(Path, places):
        for index in sorted(place.glob('*.json')) if place.is_dir() else [place]:
            for sha, entry in json.loads(index.read_text(encoding='utf-8'))['found'].items():
                held = found.setdefault(sha, entry)
                if held is not entry:
                    held['places'] = held['places'] + [at for at in entry['places'] if at not in held['places']]
    return found


def listed(path):
    """The digests a list made by `write` holds."""
    space = {}
    if path.is_file():
        exec(path.read_text(encoding='utf-8'), space)       # (this repository's own file)
    data = base64.b64decode(''.join(space.get('DIGESTS', '').split()))
    return {data[at:at + 8] for at in range(0, len(data), 8)}


def write(indexes, out=OUT, force=False):
    """The app's list from the indexes. A file it had and they don't stops it: an index was left out, or a drive wasn't there."""
    now, before = {bytes.fromhex(sha[:16]) for sha in merged(indexes)}, listed(out)
    print(f'{len(now - before)} new, {len(before - now)} gone')
    if before - now and not force:
        raise SystemExit('Nothing was written: give every index, or --force to let the gone ones go.')
    data = b''.join(sorted(now))
    text = base64.b64encode(data).decode('ascii')
    lines = '\n'.join(text[at:at + 120] for at in range(0, len(text), 120))
    out.write_text('"""Made by tools/known_files.py: see known_files.py. The first eight bytes of each file\'s SHA-256, in order, as base64."""\n'
                   f'DIGESTS = """\n{lines}\n"""\n', encoding='utf-8', newline='\n')
    print(f'{len(data) // 8} files in {out.name}, {out.stat().st_size} bytes')


def find(index, ids):
    found = merged([index])
    for wanted in ids:
        for sha, entry in found.items():
            if sha.startswith(wanted.lower()):
                print(sha[:16], {key: value for key, value in entry.items() if key != 'places'})
                for place in entry['places']:
                    print('   ', place, '' if Path(place.split('!')[0]).exists() else '(gone)')
                break
        else:
            print(wanted, 'not one we have')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('scan')
    one.add_argument('index')
    one.add_argument('roots', nargs='+')
    one.add_argument('--skip', nargs='*', default=[], help='folder names not to go into')
    one = commands.add_parser('write')
    one.add_argument('indexes', nargs='+')
    one.add_argument('--force', action='store_true', help='also where files of the list before are gone')
    one = commands.add_parser('find')
    one.add_argument('index')
    one.add_argument('ids', nargs='+')
    options = parser.parse_args()
    if options.command == 'scan':
        scan(options.index, options.roots, options.skip)
    elif options.command == 'write':
        write(options.indexes, force=options.force)
    else:
        find(options.index, options.ids)


if __name__ == '__main__':
    main()
