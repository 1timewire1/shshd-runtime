"""shshd-runtime: Report a Problem's report (ROADMAP 3.82; owner, 2026-12-28): what goes in one, and how it is sent.

The player presses Send on the page (desktop_report.py); nothing here leaves the device otherwise. A report is a picture of the
screen, the player's comment, the app's version, the device's model and system, the story, where it is and what it shows, how the app is
doing (memory, free space), the options changed from their defaults, the end of the app's log and a save of the story
(report_save.py). An episode the project
doesn't have goes along where the player says so on a page of its own (known_files.py). Never in it: an email address, the names the player typed (without_names; the
picture can show one, and the page can leave it out), the folders a file is in past the app's own, the computer's account or name,
or a network address (scrubbed).

It goes to REPORT_ADDRESS, a small web service of the project's (tools/report_relay), which makes an issue of it in a private
repository. The service holds the key; this app has none. An Outbox writes the report to the app's data folder first and
deletes it once it is taken, so one written offline goes out the next time the app starts. An episode sent along waits beside it
as a copy and follows once the report is in."""
import base64
from concurrent.futures import Future
from contextlib import nullcontext
from datetime import datetime, timezone
import getpass
from http.client import HTTPException
import json
import logging
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import time
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
import uuid
import zipfile

from .app_info import runtime_version
from .report_save import last_save, story_save
from .safety import LOG_NAME

# The relay's address, or None while there is none: the page then offers Save a Copy in Send's place.
REPORT_ADDRESS = 'https://shshd-reports.1timewire1.workers.dev/'      # (None: the page saves a copy instead)
HEADERS = {'Content-Type': 'application/json', 'User-Agent': 'SHSHD-Runtime-report'}
FILE_HEADERS = {'Content-Type': 'application/octet-stream', 'User-Agent': HEADERS['User-Agent']}
TIMEOUT = 25                            # seconds for the whole of one sending
FILE_TIMEOUT = 20 * 60                  # and of an episode's or add-on's file (50 MB at 0.35 Mbit/s)
COMMENT_MOST = 1000                     # characters
LOG_MOST = 40_000                       # characters of the log's end
PICTURE_WIDTH = 540                     # pixels
PACKED_MOST = 1_300_000                 # characters of the picture and the save together (the relay takes 1.5 MB in all)
KEPT_MOST = 5                           # reports waiting to go out; an older one makes room
KEPT_DAYS = 30
FILE_DAYS = 2                           # an episode's file the relay answers for and doesn't take
FIELD_MOST = 380                        # characters of one of the story's facts (the relay takes 400)
OPENED = time.monotonic()               # (imported as the app starts)
HISTORY_LINES = 8                       # the story's last lines and answers

SENT, LATER, REFUSED = 'sent', 'later', 'refused'
INCLUDED, KEPT_BACK, TOO_LARGE = 'included', 'kept back', 'too large'     # what became of a story's file

# A whole path: its folders as "steps" (they may hold spaces, and an apostrophe within a word) and what follows the last of them, up to
# where another path begins. It starts at a drive, a network share, file: or a Unix root, never within a web address or a path of
# the app's own ("exp_runtime/...").
_LETTER = r'''(?:(?!\s(?:[a-z]:[\\/]|\\\\|/\w))[^\\/'"\r\n:*?<>|]|(?<=\w)'(?=\w))'''
_STEP = rf'{_LETTER}+(?<!\s)[\\/]+'
PATHS = re.compile(rf'(?i)(?:(?:(?<!\w)(?:file:[\\/]+)?[a-z]:[\\/]+)(?P<drive>(?:{_STEP})*)'
                   rf'|(?:(?<!\w)file:/+|(?<![\\\w:])\\{{2,4}}(?=\w)|(?<![\w.:/\\<>~-])/(?=\w))(?P<root>(?:{_STEP})+))(?P<last>{_LETTER}*)')
OWN_FOLDERS = {'exp_runtime', 'site-packages'}          # code: kept from here on (tools/open_report.py finds a bug by it)
APP_FOLDERS = {'shshd runtime', 'content', 'saves', 'dtsaves', 'derived', 'reports', 'files'}      # kept as a file's own folder
ACCOUNT_FOLDERS = {'users', 'home', 'media', 'volumes'}         # what is in them is named after a person, or by one
# (only what the app or the games have: "pat.lee" is a person, not a file)
FILE_NAME = re.compile(r'(?i)\.(?:7z|apk|bak|bin|bundle|corrupt|dat|dll|dylib|exe|exp|expd|gz|html|ini|ipa|jar|jpe?g|js|json|lnk|lock|log|md|mp3|newer|'
                       r'ogg|old|part|plist|png|pyc?|pyd|rar|sav|so|sys|tar|tmp|toml|ttf|otf|txt|wav|webp|xml|zip)(?!\w)')
COMMON_ACCOUNTS = {'user', 'users', 'admin', 'administrator', 'owner', 'home', 'guest', 'root', 'player', 'default', 'public', 'desktop',
                   'laptop', 'computer', 'localhost', 'android', 'mobile', 'runtime', 'story', 'episode', 'python', 'windows', 'linux'}
IPV6 = re.compile(r'(?i)(?<![\w:])(?=[0-9a-f:]*::|(?:[0-9a-f]{1,4}:){5})[0-9a-f:]*:[0-9a-f:]*(?:(?:\d{1,3}\.){3}\d{1,3})?(?:%\w+)?(?![\w:])')
ADDRESSES = re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
EMAILS = re.compile(r'[\w.+-]{1,64}@[\w-]+\.[\w.-]+')


def _without_folders(match):
    """A path as its file's name alone, or from the app's own folder on: any other folder can be named after a person."""
    steps, last = match['drive'] or match['root'] or '', match['last']
    folders = [(step.start(), step.group().rstrip('\\/').lower()) for step in re.finditer(r'[^\\/]+[\\/]+', steps)]
    own = [at for at, name in folders if name in OWN_FOLDERS]
    if own:
        return f'<folder>/{steps[own[-1]:]}{last}'
    if folders and folders[-1][1] in ACCOUNT_FOLDERS or not FILE_NAME.search(last):
        return '<folder>'
    if folders and folders[-1][1] in APP_FOLDERS:
        return f'<folder>/{steps[folders[-1][0]:]}{last}'
    return f'<folder>/{last}'


def account_names():
    """What this computer calls its user and itself, for scrubbed; none on a phone or tablet, or where it is an everyday word."""
    if system() in ('Android', 'iOS'):
        return frozenset()
    found = {_tried('user', getpass.getuser, ''), _tried('home', lambda: Path.home().name, ''), _tried('computer', platform.node, '')}
    return frozenset(name for name in found if name and len(name) > 2 and name.lower() not in COMMON_ACCOUNTS)


def scrubbed(text, names=None):
    """`text` without the folders its paths go through, the account's and the computer's `names` (this one's), a network address
    or an email address. A file's own name stays."""
    text = PATHS.sub(_without_folders, text)
    for name in sorted(account_names() if names is None else names, key=len, reverse=True):
        text = re.sub(rf'(?i)(?<!\w){re.escape(name)}(?!\w)', '<account>', text)
    text = IPV6.sub('<address>', ADDRESSES.sub('<address>', EMAILS.sub('<email>', text)))
    return re.sub('(?:<address>)+', '<address>', text)  # (an IPv4 address within an IPv6 one)


# What the stories keep in the names' tables themselves (reference NAMES_MAP): their bookkeeping, and words, not names.
STORY_KEYS = ('$BREW', '$SHW', '{quest ', 'Love Machine')     # ({quest ...}: Secret in the Shadows' case journal)
STORY_WORDS = {'you', 'he', 'him', 'his', 'she', 'her', 'hers', 'they', 'them', 'their', 'guy', 'girl', 'boy', 'man', 'woman'}


def typed_names(state, defaults=()):
    """{name: its key} of the names the player may have typed, in any of the games' tables. A game's own ("Zoe" for $ZOE;
    `defaults`: (key, name) pairs) and the words the stories keep there stay readable; anything in doubt counts as typed."""
    tables = [getattr(state, 'names', None) or {}, *(getattr(state, 'name_sets', None) or {}).values()]
    found = {}
    for table in tables:
        for key, value in table.items():
            value = value.strip() if isinstance(value, str) else ''
            if not (len(value) < 2 or key.startswith(STORY_KEYS) or value.lower() in STORY_WORDS or value.lower() == key[1:].lower()
                    or (key, value) in defaults or not any(char.isalpha() for char in value)):
                found[value] = key
    return found


def default_names(library):
    """(key, name) of the names the open game gives its characters where the player typed none."""
    from .games import GAMES
    listed = getattr(GAMES.get(getattr(library, 'game_id', None)), 'PLAYER_NAMES', {})
    return {(key, default) for names in listed.values() for key, default, _label in names}


def names_told(table, names):
    """How each key of a story's names' table stands, never a name: a default's word, the stories' own words as they are, and of
    anything the player may have typed (`names`: typed_names') only its length and whether it has more than plain letters."""
    told = []
    for key, value in sorted((table or {}).items()):
        if not key.startswith('$'):
            continue                                    # (a case journal's entries)
        value = value.strip() if isinstance(value, str) else ''
        if value in names:
            plain = value.isascii() and value.isalpha()
            told.append(f'{key} typed, characters: {len(value)}{"" if plain else ", not only plain letters"}')
        elif value.lower() in STORY_WORDS:
            told.append(f'{key} {value}')
        elif key.startswith(STORY_KEYS):
            continue                                    # (their bookkeeping)
        elif len(value) > 1 and any(char.isalpha() for char in value):
            told.append(f'{key} default')
        else:
            told.append(f'{key} {f"typed, characters: {len(value)}" if value else "empty"}')
    return told


def in_fields(name, items, most=FIELD_MOST, fields=4):
    """`items` joined into fields the relay takes whole: {name: ..., "name 2": ...}; what doesn't fit is counted."""
    out, line = [], ''
    for at, item in enumerate(items):
        item = item[:most]
        if line and len(line) + 2 + len(item) > most:
            out.append(line)
            line = ''
            if len(out) == fields:
                out[-1] = f'{out[-1][:most - 20]}... {len(items) - at} more'
                break
        line = f'{line}; {item}' if line else item
    if line:
        out.append(line)
    return {name if at == 0 else f'{name} {at + 1}': line for at, line in enumerate(out)}


def spellings(name):
    """A typed name as a story can show it: as typed, shouted, and with service 49's capitals ("pat" as "Pat")."""
    from .engine import EngineState
    return {name, name.upper(), EngineState._format_name(name)}


def without_names(text, names):
    """`text` with each typed name as its key ("$USR"), whole words only."""
    listed = {}
    for name, key in names.items():
        for spelling in spellings(name) - set(names):
            listed.setdefault(spelling, key)
    listed.update(names)
    if not listed:
        return text
    pattern = '|'.join(re.escape(name) for name in sorted(listed, key=len, reverse=True))
    return re.sub(rf'(?<!\w)(?:{pattern})(?!\w)', lambda match: listed[match.group()], text)


LOG_READ = 2 * 1024 * 1024              # bytes of the log's end looked through
ROUTINE = re.compile(r'\S+ \S+ WARNING (?:iOS view: |frames \()')
ROUTINE_KEPT = 4


def log_end(folder, most=LOG_MOST):
    """The end of the app's log, from a whole line, scrubbed; '' without one. Of the lines that come by the clock only the last few:
    an iPad's filled it, and the error before them was left out (audit REP-15)."""
    try:
        with open(Path(folder) / LOG_NAME, 'rb') as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - LOG_READ))
            text = stream.read(LOG_READ).decode('utf-8', 'replace')
    except OSError:
        return ''
    if size > LOG_READ:
        text = text.partition('\n')[2]
    lines = text.splitlines(keepends=True)
    routine = [at for at, line in enumerate(lines) if ROUTINE.match(line)]
    left_out = set(routine[:-ROUTINE_KEPT])
    text = ''.join(line for at, line in enumerate(lines) if at not in left_out)
    if len(text) > most:
        text = text[-most:].partition('\n')[2]
    return scrubbed(text)


def system():
    if hasattr(sys, 'getandroidapilevel'):
        return 'Android'
    return {'ios': 'iOS', 'win32': 'Windows', 'darwin': 'macOS', 'linux': 'Linux'}.get(sys.platform, sys.platform)


def device():
    """The device's model and system, never its name or number."""
    try:
        if hasattr(sys, 'getandroidapilevel'):
            from jnius import autoclass
            build, version = autoclass('android.os.Build'), autoclass('android.os.Build$VERSION')
            return f'{build.MANUFACTURER} {build.MODEL}, Android {version.RELEASE}'
        if sys.platform == 'ios':
            info = platform.ios_ver()
            return f'{info.model}, {info.system} {info.release}'
        return f'{platform.system()} {platform.release()} ({platform.version()}), {platform.machine()}'
    except Exception as error:                          # (a report without it is still one)
        logging.warning('The device is not known: %s', error)
        return sys.platform


def changed_options(app):
    """{option: value} of the options that differ from their defaults: the open game's, else the shared ones."""
    from .menu import accepted_preferences, preference_defaults
    defaults, state = preference_defaults(), getattr(app, 'state', None)
    shared = accepted_preferences(getattr(app.settings, 'preferences', None) or {})
    values = {key: getattr(state, key, shared.get(key, default)) for key, default in defaults.items()}
    out = {key: value for key, value in sorted(values.items()) if value != defaults[key]}
    if getattr(app.settings, 'aspect_ratio', None):
        out['aspect_ratio'] = app.settings.aspect_ratio
    return out


def story_place(game, names):
    """Where the open story is: its record, scene, script position, pending screen, last lines and error. `id` is its file's own
    (tools/known_files.py finds the build by it: most builds of an episode share a version, or have none), `ours` whether that
    file is on the project's list, `pack_file` the pack an episode was split from."""
    from .known_files import known
    session = game.session
    record = getattr(session.resources, 'record', None) or {}
    out = dict(episode=(record.get('titles') or [''])[0], id=str(record.get('id', ''))[:16],
               pack=record.get('pack_id'), number=record.get('episode_id'), version=record.get('revision'),
               name=record.get('name'), ours=_tried('known file', lambda: known(record), None) if record else None,
               pack_file=str((record.get('split') or {}).get('sha256', ''))[:16],
               scene=getattr(session, 'scene', None))
    action = getattr(session, 'pending', None)
    if action is not None:
        out['screen'] = action.name
        request = getattr(action, 'request', None)
        if request is not None:
            out['service'], out['pc'] = getattr(request, 'yield_id', None), getattr(request, 'pc', None)
    if getattr(game, 'error', None):
        out['error'] = scrubbed(str(game.error))
    engine = getattr(session, 'engine', None)
    if engine is not None:
        out.update(_tried('screen', lambda: on_screen(session), {}))
        out.update(_tried('names told', lambda: in_fields('names', names_told(engine.strings, names)), {}))
        out.update(_tried('store', lambda: in_fields('store', [f'{key}={value}' for key, value in sorted(engine.store.items())]), {}))
    lines = []
    for entry in (getattr(session, 'history', None) or ())[-HISTORY_LINES:]:
        kind, speaker, text = entry[:3]
        lines.append(without_names(f'> {text}' if kind == 'answer' else f'{speaker}: {text}' if speaker else text, names))
    out['history'] = lines
    return {key: value for key, value in out.items() if value not in (None, '')}


def on_screen(session):
    """What a wrong picture, sound or score is found by: the pending screen's numbers, the background, music and mini-game."""
    from .minigame_report import describe
    engine, action, out = session.engine, getattr(session, 'pending', None), {}
    details = getattr(action, 'details', None) or {}
    numbers = [f'{key} {value}' for key, value in details.items() if type(value) in (int, bool)]
    out.update(in_fields('shown', numbers, fields=1))
    out['background'] = getattr(getattr(engine, 'panel', None), 'background_id', None)
    game = _tried('mini-game', lambda: describe(session), None)
    if game:
        out['minigame'] = json.dumps({key: value for key, value in game.items() if type(value) in (int, float, bool) or key == 'kind'})
    return out


def app_state(app, folder):
    """How the app itself is doing: memory, room on its drive, how long it has been open, errors its safety net caught."""
    from .process_memory import process_memory
    out = _tried('memory', lambda: {'memory': ', '.join(f'{key} {value}' for key, value in process_memory().items())}, {})
    out.update(_tried('free space', lambda: {'free_mb': shutil.disk_usage(folder).free // 2**20}, {}))
    out['open_minutes'] = round((time.monotonic() - OPENED) / 60)
    music = _tried('music', lambda: getattr(getattr(getattr(app, 'game', None), 'music_stream', None), 'current', None), None)
    if isinstance(music, dict):
        out['music'] = music.get('id')
    if getattr(app, 'caught', 0):
        out['errors_caught'] = app.caught
    return {key: value for key, value in out.items() if value not in (None, '')}


def _tried(what, work, default):
    """`work()`, or `default`: a report is made of whatever still can be read (it may be about that)."""
    try:
        return work()
    except Exception as error:
        logging.warning('A report goes without its %s: %s', what, error)
        return default


def story_files(app):
    """What a report about the open story could take along (known_files.unknown_files); [] for an episode the project has."""
    def found():
        from .known_files import unknown_files
        game = getattr(app, 'game', None)
        resources = None if game is None else game.session.resources
        return [] if resources is None else unknown_files(resources.library, getattr(resources, 'record', None))
    return _tried('files', found, [])


def build(app, folder, comment='', picture=None, files=(), include=False, name=''):
    """The report, as it is sent. `picture`: a JPEG's bytes, or None. `folder`: the app's data folder (its log's). `files`:
    story_files', which follow it (Outbox.submit) where the player said so (`include`). `name`: the player's own for themself, if
    they gave one, so they can be asked about it."""
    game, library = getattr(app, 'game', None), getattr(app, 'library', None)
    names = _tried('names', lambda: typed_names(getattr(app, 'state', None), default_names(library)), {})
    story = _tried('place in the story', lambda: story_place(game, names), {}) if game is not None else {}
    if getattr(app, 'screen', '') != 'game' and not getattr(app, 'paused_menu', False):
        # From the menus the story is the last one left: worth having, but the report isn't named after it, nor its screen's
        story = {{'episode': 'last_episode', 'screen': 'last_screen'}.get(key, key): value for key, value in story.items()}
    story.update(_tried('app state', lambda: app_state(app, folder), {}))
    if name:
        story = {'from': name, **story}                 # (among the facts, which the relay shows as they are)
    window = _tried('window size', lambda: list(app.window.get_size()), None)
    report = dict(v=1, id=uuid.uuid4().hex, time=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                  comment=comment.strip()[:COMMENT_MOST], app=runtime_version(), device=device(), platform=system(),
                  game=str(getattr(app, 'game_title', '') or ''), screen=str(getattr(app, 'screen', '')), story=story,
                  options=_tried('options', lambda: changed_options(app), {}), window=window,
                  addons=_tried('add-ons', lambda: [f'{addon["title"][:60]} r{addon["revision"]} {addon["sha256"][:16]}'
                                                    for addon in getattr(library, 'listed_addons', None) or ()], []),
                  log=without_names(_tried('log', lambda: log_end(folder), ''), names))
    if files:
        report['files'] = [dict(kind=file['kind'], name=file['name'][:120], sha256=file['sha256'], size=file['size'],
                                sent=TOO_LARGE if not file['goes'] else INCLUDED if include else KEPT_BACK) for file in files]
    which, save = _tried('save', lambda: story_save(app, default_names(library)), (None, None)) if game is not None else (None, None)
    if save:
        story['save'], report['save'] = which, base64.b64encode(save).decode('ascii')
    if picture:
        report['picture'] = base64.b64encode(picture).decode('ascii')
    if save and len(report['save']) + len(report.get('picture', '')) > PACKED_MOST:
        del report['save'], story['save']               # (the relay refuses a report past its size, picture, words and all)
    return report


def build_stopped(app, folder, stopped, comment='', name=''):
    """The report about the run before this one, which crashed or stood still (`stopped`: crash_watch.CrashWatch.stopped): where the
    player was, the crash record at the head of the log, and the story's last save."""
    from .crash_watch import facts
    report = build(app, folder, comment, name=name)
    place = stopped.get('place') if isinstance(stopped.get('place'), dict) else {}
    library, record = place.get('library'), place.get('record')
    defaults = _tried('default names', lambda: default_names(SimpleNamespace(game_id=place.get('game_id'))), set())
    names = _tried('names', lambda: typed_names(kept_names_of(library), defaults), {}) if library else {}
    now = {key: value for key, value in report['story'].items() if key in ('from', 'memory', 'free_mb')}
    who = {'from': now.pop('from')} if 'from' in now else {}
    report['story'] = dict(who, **_tried('last place', lambda: facts(stopped), dict(error='The app ended')), **now)
    report['game'], report['screen'] = place.get('game') or '', 'the start after'
    dump = scrubbed(str(stopped.get('dump') or ''))
    head = f'--- the crash record of the run before ---\n{dump}\n--- the log ---\n' if dump else ''
    report['log'] = head + without_names(report['log'], names)[-(LOG_MOST - len(head)):]
    report.pop('save', None)
    if library and record:
        which, save = last_save(library, record, defaults)
        if save:
            report['story']['save'], report['save'] = which, base64.b64encode(save).decode('ascii')
    return report


def kept_names_of(directory):
    """The names' tables in a library's player.json, as typed_names reads them."""
    try:
        data = json.loads((Path(directory) / 'player.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    tables = data.get('name_sets') if isinstance(data.get('name_sets'), dict) else {}
    return SimpleNamespace(names=data.get('names') if isinstance(data.get('names'), dict) else {},
                           name_sets={key: table for key, table in tables.items() if isinstance(table, dict)})


def as_text(report):
    """The report's words, for the copy a player saves."""
    story = report.get('story') or {}
    lines = ['SHSHD Runtime problem report', f'Time: {report["time"]}', f'App: {report["app"]}', f'Device: {report["device"]}',
             f'Game: {report["game"] or "-"}', f'Screen: {report["screen"]}', '', 'What went wrong:',
             report['comment'] or '(nothing written)', '']
    if story:
        lines += ['Story:'] + [f'  {key}: {value}' for key, value in story.items() if key != 'history']
        lines += ['  last lines:'] + [f'    {line}' for line in story.get('history', ())] + ['']
    if report.get('files'):
        lines += ['Files the project may not have:'] + [
            f'  {file["kind"]} {file["name"]} ({file["size"]:,} bytes, {file["sent"]}): {file["sha256"]}' for file in report['files']] + ['']
    if report['options']:
        lines += ['Options changed:'] + [f'  {key}: {value}' for key, value in report['options'].items()] + ['']
    if report['addons']:
        lines += ['Add-ons:'] + [f'  {addon}' for addon in report['addons']] + ['']
    return '\n'.join(lines + ['Log:', report['log'] or '(empty)', ''])


def save_copy(report, folder, files=()):
    """The report as a zip in `folder` (its words, its picture, its save, and `files`: (sha256, bytes) pairs), for sending by
    hand. Returns its path."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = report['time'].replace(':', '-').replace('T', ' ').rstrip('Z')
    path = folder / f'Problem Report {stamp}.zip'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('report.txt', as_text(report))
        if report.get('picture'):
            archive.writestr('screen.jpg', base64.b64decode(report['picture']))
        if report.get('save'):
            archive.writestr('save.json.gz', base64.b64decode(report['save']))
        for sha, data in files:
            archive.writestr(f'{sha}.exp', data)
    return path


# -- sending ------------------------------------------------------------------------------------------------------------

def outcome(status):
    """What a reply's HTTP `status` (None: no reply) makes of the report: taken; not one the service takes, so not to be sent
    again; or for another time (offline, too many just now, the service switched off)."""
    if status is not None and 200 <= status < 300:
        return SENT
    return REFUSED if status in (400, 413, 415, 422) else LATER


RELAY_WORDS = {'thank you', 'known'}


def relays(status, words):
    """A reply's `status`, or None for a success in other `words` than the relay's: a filter's page in its place, which passed for
    "Sent" and the report was gone (audit REP-6)."""
    if status is not None and 200 <= status < 300 and (words or '').strip() not in RELAY_WORDS:
        logging.warning("A report's reply was not the relay's (status %s)", status)
        return None
    return status


class _Here(HTTPRedirectHandler):
    """The relay never sends one elsewhere: a network's filter does."""

    def redirect_request(self, *_):
        return None


def post(address, body, path=None):
    """PC and Android's transport: a Future of the reply's status, or None. `body` is a report's; or `path` a file to put there,
    read as it goes. A daemon thread, so it never delays the app."""
    result = Future()

    def request(stream):
        if stream is None:
            return Request(address, data=body, headers=HEADERS, method='POST')
        return Request(address, data=stream, headers=dict(FILE_HEADERS, **{'Content-Length': str(path.stat().st_size)}), method='PUT')

    def work():
        status = None
        try:
            from .updates import _ssl_context
            context = _ssl_context() if address.startswith('https:') else None
            opener = build_opener(_Here, *([HTTPSHandler(context=context)] if context is not None else []))
            with (nullcontext() if path is None else open(path, 'rb')) as stream:
                with opener.open(request(stream), timeout=TIMEOUT) as reply:
                    status = relays(reply.status, reply.read(64).decode('utf-8', 'replace'))
        except HTTPError as error:
            status = error.code
            error.close()
        except (OSError, ValueError, HTTPException, subprocess.SubprocessError) as error:
            logging.info('A report could not be sent: %s', error)
        if result.set_running_or_notify_cancel():
            result.set_result(status)

    Thread(target=work, name='shshd-report', daemon=True).start()
    return result


class Outbox:
    """The reports on their way out: one file each in `folder` until it is taken, and a story's files in `files`, each named
    REPORT-SHA256.exp, which follow their report. `tick` once a frame."""

    def __init__(self, folder, address=REPORT_ADDRESS, transport=None):
        self.folder, self.address, self.transport = Path(folder), address or None, transport or post
        self.files = self.folder / 'files'
        self.queue, self.current = [], None             # (paths; (path, Future, started))
        self.outcomes = {}                              # report id -> SENT, LATER or REFUSED, for the page

    def waiting(self):
        """The kept reports' files, oldest first."""
        return self._listed(self.folder, '*.json')

    def waiting_files(self, report=''):
        """The kept stories' files, of one report (its id) or of all."""
        return self._listed(self.files, f'{report}*.exp')

    @staticmethod
    def _listed(folder, pattern):
        try:
            return sorted(folder.glob(pattern))
        except OSError:
            return []

    def start(self):
        """The app has started: what is kept goes out, one after another, quietly."""
        for path in self.waiting() + self.waiting_files():
            try:
                if self._older(path, KEPT_DAYS):
                    path.unlink(missing_ok=True)
                    continue
            except OSError:
                continue
            self.queue.append(path)
        for path in self._listed(self.files, '.part-*') + self._listed(self.folder, '.report-*'):
            self._drop(path)                            # (one cut short as it was written)

    @staticmethod
    def _older(path, days):
        return time.time() - path.stat().st_mtime > days * 86400

    def submit(self, report, files=()):
        """Keep `report` and send it next, then `files`: (sha256, bytes) pairs. Raises OSError where the report can't be kept; a
        file that can't be is left out."""
        self.folder.mkdir(parents=True, exist_ok=True)
        for path in self.waiting()[:-(KEPT_MOST - 1)]:
            path.unlink(missing_ok=True)
            self._drop_files(self._report_of(path))
        path = self.folder / f'{report["time"].replace(":", "")}-{report["id"]}.json'
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=self.folder, prefix='.report-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(json.dumps(report))
        temporary.replace(path)
        following = []
        for sha, data in files:
            part = self.files / f'.part-{sha}'
            try:
                self.files.mkdir(exist_ok=True)
                part.write_bytes(data)
                following.append(part.replace(self.files / f'{report["id"]}-{sha}.exp'))
            except OSError as error:
                logging.warning("A report goes without its story's file: %s", error)
                self._drop(part)
        self.queue[:0] = [path, *following]

    @staticmethod
    def _report_of(path):
        return path.stem.rpartition('-')[2] if path.suffix == '.json' else path.stem.partition('-')[0]

    def sending_file(self, report):
        """Whether a file of this report (its id) is going out or is next to."""
        return any(path.suffix == '.exp' and self._report_of(path) == report
                   for path in [*self.queue, *([self.current[0]] if self.current else ())])

    def behind_a_file(self, report):
        """Whether this report waits for an earlier one's file, which can take minutes."""
        return self.current is not None and self.current[0].suffix == '.exp' and self._report_of(self.current[0]) != report

    def _send(self, path):
        """The transport's Future for a kept report or file, None for one that is gone or whose report hasn't been taken."""
        if path.suffix == '.json':
            try:
                body = path.read_bytes()
            except OSError:
                return None
            return self.transport(self.address, body)
        report, _, sha = path.stem.partition('-')
        if not path.is_file() or any(self._report_of(kept) == report for kept in self.waiting()):
            return None
        return self.transport(f'{self.address.rstrip("/")}/files/{sha}?report={report}', None, path)

    def tick(self):
        if self.current is not None:
            path, future, started = self.current
            if future.done():
                try:
                    status = future.result()
                except Exception as error:
                    logging.info('A report could not be sent: %s', error)
                    status = None
            elif time.monotonic() - started > (TIMEOUT * 2 if path.suffix == '.json' else FILE_TIMEOUT):
                future.cancel()
                status = None                           # (a host that never answers)
            else:
                return
            self.current = None
            self._settle(path, outcome(status), status)
        while self.current is None and self.queue and self.address is not None:
            path = self.queue.pop(0)
            future = self._send(path)
            if future is not None:
                self.current = path, future, time.monotonic()

    def _settle(self, path, result, status):
        report = path.suffix == '.json'
        if report:
            self.outcomes[self._report_of(path)] = result
        if result == LATER:
            if status is None or status in (429, 503) or status < 500 and status != 409:
                self.queue.clear()                      # (the rest would fare the same: at the next start)
            elif not report and path.is_file() and self._older(path, FILE_DAYS):
                logging.warning("A report's file was given up (status %s)", status)
                self._drop(path)                        # (sent whole at every start for a month: audit REP-9)
            return                                      # (this one alone: the next goes on)
        if report and result != REFUSED:
            for file in self.waiting_files(self._report_of(path)):          # (their FILE_DAYS begin now: audit FXE-9)
                try:
                    os.utime(file)
                except OSError as error:
                    logging.warning('A report\'s file keeps its date: %s', error)
        if result == REFUSED:
            logging.warning("A report%s was not taken (status %s)", '' if report else "'s file", status)
            if report:
                self._drop_files(self._report_of(path))
        self._drop(path)

    def _drop_files(self, report):
        for path in self.waiting_files(report):
            self._drop(path)

    @staticmethod
    def _drop(path):
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            logging.warning('A sent report could not be deleted: %s', error)
