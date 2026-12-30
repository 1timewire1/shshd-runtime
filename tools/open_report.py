"""Problem reports on the maintainer's computer (ROADMAP 3.82; owner, 2026-12-28): the open ones, those of one bug together, and
the app opened where the player was.

    python tools/open_report.py list [--closed]             the reports, what looks like the same bug on one line
    python tools/open_report.py show NUMBER                 one report's facts, and what of it this computer has
    python tools/open_report.py open NUMBER [--fresh]       the app in that story, from the report's save (--fresh: its beginning)

`open` never touches a library of yours. It makes a scratch copy in WORK (default: `reports`, beside the repository): the episodes
hard-linked, the rest copied, none of its saves or names. The report's own build of the episode goes in where the library has
another (from the report itself, or from the index of tools/known_files.py), then its save and the options the player had. The
app started on it has its own data folder and sends no reports. What it plays is gone at the next `open`.

It reads the issues with `gh`, which must be signed in to an account that sees the repository. A report's text and files come from
whoever sent it: they are read as data only."""
import argparse
import collections
import functools
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packages' / package / 'src') for package in ('formats', 'engine', 'player', 'shs', 'cod', 'creator')]
sys.path.insert(1, str(ROOT / 'tools'))

REPO = '1timewire1/shshd-reports'
LIBRARIES = [ROOT.parent / 'test-library', ROOT.parent / 'cod-library']
INDEX = ROOT.parent / 'reference' / 'known-files'
WORK = ROOT.parent / 'reports'
MARK = 'made-by-open-report'            # in the scratch copy: only a folder with it is ever cleared
SAVE_MOST = 4 * 1024 * 1024             # bytes of a save, unpacked (the largest seen: under 300 KB)
OURS = 'exp_runtime'

FRAME = re.compile(r'File "([^"]+)", line (\d+),? in (\S+)')
KEPT_FILE = re.compile(r'/blob/[^/\s]+/((pictures|saves)/\d{4}-\d\d/[0-9a-f]{32}\.(?:jpg|json\.gz))\?raw=true')
SENT_FILE = re.compile(r'/releases/download/(files-\d{4}-\d\d)/([0-9a-f]{64})\.exp')
ADDON = re.compile(r'(.*) r(\d+) ([0-9a-f]{16})')


CONTROLS = re.compile('[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]')


def plain(text):
    """A report's text for this terminal: no escape codes and nothing that turns the writing round (audit REP-11)."""
    return CONTROLS.sub('?', text)


def say(text):
    print(plain(text))


# -- a report, from its issue ------------------------------------------------------------------------------------------

def blocks(body):
    """(heading, text) of an issue's fenced blocks, and the text outside them: what a player wrote is always inside one, whatever
    it holds, as the relay makes each fence longer than any in it (worker.js's `block`)."""
    found, outside, heading, fence, lines = [], [], '', None, []
    for line in body.replace('\r\n', '\n').split('\n'):
        if fence is not None:
            if line == fence:
                found.append((heading, '\n'.join(lines)))
                fence, lines, heading = None, [], ''
            else:
                lines.append(line)
            continue
        opening = re.fullmatch(r'(`{3,})text', line)
        if opening:
            fence = opening.group(1)
            continue
        named = re.search(r'<summary>(.*?)</summary>', line)
        heading = named.group(1) if named else heading
        outside.append(line)
    return found, '\n'.join(outside)


def pairs(text):
    return dict(line.split(': ', 1) for line in text.split('\n') if ': ' in line)


def parsed(issue):
    """A report as its issue ({number, title, body, ...}) tells it."""
    found, outside = blocks(issue.get('body') or '')
    unnamed = [text for heading, text in found if not heading]
    named = {heading: text for heading, text in found if heading}
    out = dict(number=issue['number'], title=issue.get('title', ''), comment=unnamed[0] if unnamed else '',
               facts=pairs(unnamed[1]) if len(unnamed) > 1 else {}, log=named.get('Log', ''),
               lines=named.get('Last lines', '').split('\n') if named.get('Last lines') else [],
               options={key: option(value) for key, value in pairs(named.get('Options changed', '')).items()},
               addons=[(match[1], int(match[2]), match[3]) for line in named.get('Add-ons', '').split('\n')
                       if (match := ADDON.fullmatch(line))])
    for key in ('id', 'pack_file'):                     # (a file's digest, whole: one letter would name the first that has it)
        if not re.fullmatch('[0-9a-f]{16}', out['facts'].get(key, '0' * 16)):
            del out['facts'][key]
    if out['comment'] == '(nothing written)':
        out['comment'] = ''
    out['files'] = {kind: path for path, kind in KEPT_FILE.findall(outside)}
    out['sent'] = SENT_FILE.findall(outside)            # (release, sha256)
    return out


def option(value):
    """An option's value, as the relay's text of it."""
    try:
        return json.loads(value)
    except ValueError:
        return value


def threads(record):
    """The threads of faulthandler's record: [(whether it is the one that failed, its text)]."""
    parts = re.split(r'(?m)^(?=(?:Current thread|Thread) 0x)', record)[1:]
    return [(part.startswith('Current'), part) for part in parts]


def our_frame(text, *, last=False):
    """'file.py function' of the app's own code a trace is in: its first frame of the app's, or its last (a traceback's)."""
    frames = [(re.split(r'[\\/]', path), name) for path, _line, name in FRAME.findall(text)]
    ours = [frame for frame in frames if OURS in frame[0] and not frame[1].startswith('<')] or frames       # (no '<lambda>')
    if not ours:
        return ''
    path, name = ours[-1 if last else 0]
    return f'{path[-1]} {name}'


def bug(report):
    """What the report's bug goes by: the same words for two reports of one bug, '' where the app met no error."""
    error, log = report['facts'].get('error', ''), report['log']
    if not error:
        return ''
    head, mark, _rest = log.partition('--- the log ---')
    if mark and 'thread 0x' in head.lower():
        found = threads(head)
        text = next((text for failed, text in found if failed), found[-1][1] if found else '')     # (else the main one, told last)
        return f'{error}, in {our_frame(text)}'
    trace = log.rpartition('Traceback (most recent call last):')[2] if 'Traceback (most recent call last):' in log else ''
    if trace:
        ends = [line for line in trace.split('\n') if line and not line[0].isspace() and not re.match(r'\d{4}-', line)]
        kind = ends[0].partition(':')[0] if ends else 'Error'
        return f'{kind}, in {our_frame(trace, last=True)}'
    return re.sub(r'\d+', '#', error)


def grouped(reports):
    """[(what it is, its reports)], a bug met more often first; one without an error stands alone."""
    groups = collections.OrderedDict()
    for report in reports:
        groups.setdefault(bug(report) or report['number'], []).append(report)
    return sorted(((key if isinstance(key, str) else '', found) for key, found in groups.items()), key=lambda group: -len(group[1]))


def told(report):
    facts = report['facts']
    who = f', from {facts["from"]}' if facts.get('from') else ''
    words = report['comment'].replace('\n', ' ')
    return f'#{report["number"]} {facts.get("episode") or facts.get("game") or "the app"}{who}: {words[:90] or "(nothing written)"}'


# -- GitHub ------------------------------------------------------------------------------------------------------------

def gh(*args, binary=False):
    done = subprocess.run(['gh', *args], capture_output=True, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise SystemExit('gh: ' + done.stderr.decode('utf-8', 'replace').strip()[:400])
    return done.stdout if binary else done.stdout.decode('utf-8', 'replace')


def issues(repo, state):
    lines = gh('api', '--paginate', f'repos/{repo}/issues?state={state}&per_page=100', '--jq',
               '.[] | {number, title, body, state} | @json')
    return [parsed(json.loads(line)) for line in lines.splitlines() if line]


def fetch(repo, number, work):
    """(the report, its folder): its words, picture and save, and the files sent with it, read from the repository once."""
    issue = json.loads(gh('api', f'repos/{repo}/issues/{int(number)}'))
    report, folder = parsed(issue), Path(work) / f'issue-{int(number)}'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'report.md').write_text(issue.get('body') or '', encoding='utf-8', newline='\n')
    for kind, name in (('pictures', 'screen.jpg'), ('saves', 'save.json.gz')):
        if kind in report['files'] and not (folder / name).is_file():
            (folder / name).write_bytes(gh('api', '-H', 'Accept: application/vnd.github.raw',
                                           f'repos/{repo}/contents/{report["files"][kind]}', binary=True))
    for release, sha in report['sent']:
        if not (folder / f'{sha}.exp').is_file():
            gh('release', 'download', release, '--repo', repo, '--pattern', f'{sha}.exp', '--dir', str(folder))
    return report, folder


def saved_state(path):
    """The report's save, or None without one."""
    if not Path(path).is_file():
        return None
    with gzip.open(path) as stream:
        data = stream.read(SAVE_MOST + 1)
    if len(data) > SAVE_MOST:
        raise SystemExit("The report's save is too large to be one.")
    try:
        state = json.loads(data)
    except (ValueError, RecursionError):
        state = None
    if not isinstance(state, dict) or state.get('format') != 'shs-runtime-save':
        raise SystemExit("The report's save is not one.")
    return state


# -- the episode, on this computer ---------------------------------------------------------------------------------------

def manifest(library):
    try:
        return json.loads((Path(library) / 'library.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def holding(libraries, facts):
    """(library, record) of the report's exact episode, else (the library of its game, None)."""
    wanted, game = facts.get('id', ''), None
    held = [(library, manifest(library)) for library in libraries]
    for library, data in held:
        for record in data.get('episodes', ()) if wanted else ():
            if record['id'].startswith(wanted):
                return library, record
    from exp_runtime.games import GAMES
    for library, data in held:
        key = data.get('game') or 'shs'
        if data and key in GAMES and (GAMES[key].TITLE == facts.get('game') or game is None):
            game = library
            if GAMES[key].TITLE == facts.get('game'):
                break
    return game, None


def inside(place):
    """The bytes of a file the index names: a path, or one in an archive ('a.zip!b.zip!c.exp'); None where it is gone or in one this
    doesn't open."""
    path, *names = place.split('!')
    try:
        if not names:
            return Path(path).read_bytes()
        if not path.lower().endswith(('.tar', '.tgz', '.tar.gz')):
            source = open(path, 'rb')
        else:
            with tarfile.open(path) as archive:
                source = io.BytesIO(archive.extractfile(names.pop(0)).read())
        with source:
            while names:
                with zipfile.ZipFile(source) as archive:
                    source = io.BytesIO(archive.read(names.pop(0)))
            return source.read()
    except (OSError, KeyError, AttributeError, zipfile.BadZipFile, tarfile.TarError):
        return None


@functools.lru_cache(maxsize=1)
def known(index):
    """{sha256: entry} of the maintainer's index (tools/known_files.py), {} without one."""
    from known_files import merged
    return merged([index]) if Path(index).exists() else {}


def from_index(index, wanted):
    """The bytes of the first file `wanted(sha256, entry)` is true of that is still where the index says, or None."""
    for name, entry in known(index).items():
        if wanted(name, entry):
            for place in sorted(entry['places'], key=lambda place: place.count('!')):
                data = inside(place)
                if data is not None and hashlib.sha256(data).hexdigest() == name:
                    return data
    return None


def scratch(library, folder):
    """A copy of `library` at `folder` to play in: its content hard-linked (never changed once written) where the drive is the
    same, the rest copied; no saves, names, marks or old manifests."""
    folder = Path(folder)
    if folder.exists():
        if not (folder.parent / MARK).is_file():
            raise SystemExit(f'{folder} is not a copy this made: move it away first.')
        shutil.rmtree(folder)
    folder.parent.mkdir(parents=True, exist_ok=True)
    (folder.parent / MARK).write_text('tools/open_report.py clears this folder.\n', encoding='utf-8')
    for path in sorted(Path(library).rglob('*')):
        name = path.relative_to(library)
        if path.is_dir() or name.parts[0] in ('saves', 'dtsaves', 'player.json', 'favorites.json', 'ended_saves.json', 'dtsaves.zip') \
                or path.name.startswith('library.json.'):
            continue
        to = folder / name
        to.parent.mkdir(parents=True, exist_ok=True)
        if name.parts[0] == 'content':
            try:
                os.link(path, to)
                continue
            except OSError:
                pass                                    # (another drive)
        shutil.copy2(path, to)
    return folder


def put_episode(library, facts, files, index):
    """The record of the report's episode in the open scratch `library`: the exact file it names, put in if need be, else the nearest
    this computer has. Returns (record, what to say about it)."""
    from exp_runtime import pack_split
    wanted, pack_file = facts.get('id', ''), facts.get('pack_file', '')

    def exact():
        return next((record for record in library.episodes if wanted and record['id'].startswith(wanted)), None)

    def same():
        return next((record for record in reversed(library.episodes) if str(record.get('pack_id')) == facts.get('pack')
                     and str(record.get('episode_id')) == facts.get('number')), None)
    if exact():
        return exact(), 'the exact episode'
    if pack_file:                                       # (split on the player's device: split here the same way)
        pack = next((record for record in library.episodes if record['id'].startswith(pack_file)), None)
        if pack is not None:
            plan = pack_split.plan(library, replace=True, only={pack['id']})
            pack_split.apply(library, plan, {row.key: next((at for at, copy in enumerate(row.copies) if not copy.held), row.pick)
                                             for row in plan.rows})
            found = exact() or same()
            if found:
                return found, 'split from its pack' + ('' if exact() else ', not byte for byte as theirs')
    if not files and wanted:
        data = from_index(index, lambda sha, _entry: sha.startswith(wanted))
        if data is not None:
            path = library.directory.parent / 'episode.exp'
            path.write_bytes(data)
            files = [path]
    if files:
        old = [record['id'] for record in library.episodes if str(record.get('pack_id')) == facts.get('pack')
               and str(record.get('episode_id')) == facts.get('number')]
        library.remove_episodes(old)                    # (else a newer version here would keep the player's out)
        library.add_episodes([Path(path) for path in files], replace_saved=True)
        if exact():
            return exact(), 'their own build of the episode'
    return same(), 'another build of the episode: the save may not fit it'


def is_addon(entry, addon):
    from known_files import described
    data = next((data for place in entry['places'] if (data := inside(place)) is not None), None)
    return data is not None and described(data).get('addon') == addon


def put_addons(library, record, report, index):
    """The add-ons the episode needs and the library lacks, put in from the index: the player's own, else a later one."""
    theirs, notes = [sha for _title, _revision, sha in report['addons']], []

    def own(sha, entry, addon):
        # (the index doesn't say which add-on one too large to look into is)
        return sha[:16] in theirs and (entry.get('addon') == addon or entry['kind'] == 'large' and is_addon(entry, addon))

    for addon, revision in library.open_episode(record['id']).missing_addons():
        data = (from_index(index, lambda sha, entry, addon=addon: own(sha, entry, addon))
                or from_index(index, lambda _sha, entry, addon=addon, least=revision:
                              entry.get('addon') == addon and (entry.get('revision') or 0) >= least))
        if data is None:
            notes.append(f'the story needs the add-on {addon} r{revision}, which is not on this computer')
            continue
        path = library.directory.parent / f'{addon}.exp'
        path.write_bytes(data)
        library.add_episodes([path], replace_saved=True)
        notes.append(f'put in the add-on {addon}')
    return notes


def addon_notes(report, library):
    """What differs between the player's add-ons and the library's, a line each."""
    here = {addon['title'][:60]: addon for addon in library.addons}
    notes = []
    for title, revision, sha in report['addons']:
        addon = here.get(title)
        if addon is None:
            notes.append(f'their add-on {title} r{revision} is not in this library')
        elif not addon['sha256'].startswith(sha):
            notes.append(f'their {title} is r{revision}, this library\'s r{addon["revision"]}')
    return notes


def prepare(report, folder, app, libraries, index, fresh=False):
    """The scratch copy at `app` ready to play the report's story. Returns (what `play` needs, lines to say)."""
    from exp_runtime.content import ContentLibrary
    from exp_runtime.launcher import APP_NAME
    facts = report['facts']
    source, _record = holding(libraries, facts)
    if source is None:
        raise SystemExit('No library here to play it in: name one with --library.')
    home = Path(app) / 'home' / APP_NAME
    where = scratch(source, Path(app) / 'library')
    if home.exists():
        shutil.rmtree(home)
    home.mkdir(parents=True)
    (home / 'settings.json').write_text(json.dumps(dict(version=1, check_for_updates=False, report_address='')), encoding='utf-8')
    notes, plan = [], dict(library=str(where), options=report['options'], record=None, resume=False)
    with ContentLibrary(where) as library:
        plan['game'] = library.game_id
        if facts.get('id'):
            files = [folder / f'{sha}.exp' for _release, sha in report['sent']]
            record, how = put_episode(library, facts, files, index)
            if record is None:
                raise SystemExit(plain(f'"{facts.get("episode") or facts.get("last_episode")}" ({facts["id"]}) is not on this computer.'))
            notes += [how, *put_addons(library, record, report, index)]
            state = None if fresh else saved_state(folder / 'save.json.gz')
            if state is not None:
                # (stamped as this library's: a save names the game app it was made with, which can be another release of it)
                state['content'] = library.open_episode(record['id']).identity
                (where / 'saves').mkdir(exist_ok=True)
                (where / 'saves' / f'{record["id"]}.shs-auto.json').write_text(json.dumps(state), encoding='utf-8')
            elif not fresh:
                notes.append('it has no save, so the story starts from its beginning')
            plan.update(record=record['id'], resume=state is not None)
        notes += addon_notes(report, library)
    (Path(app) / 'play.json').write_text(json.dumps(plan), encoding='utf-8')
    return plan, notes


# -- the app -------------------------------------------------------------------------------------------------------------

def play(app):
    """The app on the scratch copy, the player's options set, straight into the story."""
    from exp_runtime import safety
    from exp_runtime.application import Application
    from exp_runtime.launcher import user_data_directory
    from exp_runtime.menu import accepted_preferences
    plan = json.loads((Path(app) / 'play.json').read_text(encoding='utf-8'))
    safety.install_log(user_data_directory())
    safety.install_hooks()
    shown = Application(plan['library'], game_key=plan['game'], game_libraries={plan['game']: plan['library']})
    tick = shown.tick

    def first(elapsed):
        tick(elapsed)
        if shown.library is None or shown.state is None or shown.busy or shown.screen != 'main':
            return
        shown.tick = tick
        state = shown.state
        state.split_offered, shown.split_offer_pending = True, False
        options = dict(plan['options'])
        shape = options.pop('aspect_ratio', None)
        for key, value in accepted_preferences(options).items():
            setattr(state, key, value)
        state.persist()
        shown.apply_every_option()
        if shape:
            shown.settings.set_aspect_ratio(shape)
            shown.shape_window()
        if plan['record']:
            state.selected = shown.selected = plan['record']
            shown.enter_episode(resume=plan['resume'])
    shown.tick = first
    shown.run()


def summary(report):
    facts = report['facts']
    lines = [told(report)[:200]]
    if bug(report):
        lines.append(f'  bug       {bug(report)}')
        if facts.get('error') and facts['error'] not in bug(report):
            lines.append(f'  error     {facts["error"]}')
    for name, keys in (('app', ('app', 'device')), ('where', ('game', 'episode', 'last_episode', 'version', 'scene', 'screen')),
                       ('episode', ('id', 'pack', 'number', 'ours')), ('save', ('save',))):
        told_now = ', '.join(facts[key] if key in ('app', 'device', 'game', 'episode', 'save') else f'{key} {facts[key]}'
                             for key in keys if facts.get(key))
        if told_now:
            lines.append(f'  {name:<9} {told_now}')
    return lines + [f'  | {line}' for line in report['lines'][-4:]]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--repo', default=REPO)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('list')
    one.add_argument('--closed', action='store_true', help='the closed ones too')
    for name in ('show', 'open'):
        one = commands.add_parser(name)
        one.add_argument('number', type=int)
        one.add_argument('--work', type=Path, default=WORK)
        if name == 'open':
            one.add_argument('--fresh', action='store_true', help='the story from its beginning, not from the save')
            one.add_argument('--library', type=Path, action='append', help='a library to play it in (repeatable)')
            one.add_argument('--index', type=Path, default=INDEX, help="tools/known_files.py's index")
            one.add_argument('--no-start', action='store_true', help='only make it ready')
    one = commands.add_parser('play', help=argparse.SUPPRESS)
    one.add_argument('app', type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if args.command == 'play':
        play(args.app)
        return
    if args.command == 'list':
        reports = issues(args.repo, 'all' if args.closed else 'open')
        for what, found in grouped(reports):
            if what:
                say(f'{len(found)} x {what}')
            for report in found:
                say(('    ' if what else '') + told(report))
        print(f'{len(reports)} reports')
        return
    report, folder = fetch(args.repo, args.number, args.work)
    say('\n'.join(summary(report)))
    print(f'  files     {folder}')
    if args.command == 'show':
        return
    app = args.work / 'app'
    _plan, notes = prepare(report, folder, app, args.library or LIBRARIES, args.index, args.fresh)
    for note in notes:
        say(f'  here      {note}')
    if args.no_start:
        return
    print('Opening the app. Close it when you are done.', flush=True)
    home = str((app / 'home').resolve())
    subprocess.run([sys.executable, str(Path(__file__).resolve()), 'play', str(app.resolve())],
                   env=dict(os.environ, LOCALAPPDATA=home, XDG_DATA_HOME=home, PYTHONDONTWRITEBYTECODE='1'), check=False)


if __name__ == '__main__':
    main()
