"""shshd-runtime: Report a Problem's report (ROADMAP 3.82; owner, 2026-12-28): what goes in one, and how it is sent.

The player presses Send on the page (desktop_report.py); nothing here leaves the device otherwise. A report is a picture of the
screen, the player's comment, the app's version, the device's model and system, the story and where it is, the options changed
from their defaults and the end of the app's log. Never in it: an email address, the names the player typed (without_names; the
picture can show one, and the page can leave it out), the folders' paths past the app's own, or a network address (scrubbed).

It goes to REPORT_ADDRESS, a small web service of the project's (tools/report_relay), which makes an issue of it in a private
repository. The service holds the key; this app has none. An Outbox writes the report to the app's data folder first and
deletes it once it is taken, so one written offline goes out the next time the app starts."""
import base64
from concurrent.futures import Future
from datetime import datetime, timezone
from http.client import HTTPException
import json
import logging
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid
import zipfile

from .app_info import runtime_version
from .safety import LOG_NAME

# The relay's address, or None while there is none: the page then offers Save a Copy in Send's place.
REPORT_ADDRESS = 'https://shshd-reports.1timewire1.workers.dev/'      # (None: the page saves a copy instead)
HEADERS = {'Content-Type': 'application/json', 'User-Agent': 'SHSHD-Runtime-report'}
TIMEOUT = 25                            # seconds for the whole of one sending
COMMENT_MOST = 1000                     # characters
LOG_MOST = 40_000                       # characters of the log's end
PICTURE_WIDTH = 540                     # pixels
KEPT_MOST = 5                           # reports waiting to go out; an older one makes room
KEPT_DAYS = 30
HISTORY_LINES = 8                       # the story's last lines and answers

SENT, LATER, REFUSED = 'sent', 'later', 'refused'

PATHS = re.compile(r'''(?ix) (?: [a-z]:[\\/]+Users[\\/]+ | /(?:home|Users)/ ) [^\\/\s'"]+ ''')
CONTAINER = re.compile(r'(?i)/(?:private/)?var/(?:mobile|containers)/\S*?/[0-9A-F]{8}-[0-9A-F-]{27}')
ADDRESSES = re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
EMAILS = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def scrubbed(text):
    """`text` without the user's folder, a network address or an email address."""
    text = PATHS.sub('<user folder>', CONTAINER.sub('<app folder>', text))
    return EMAILS.sub('<email>', ADDRESSES.sub('<address>', text))


# What the stories keep in the names' tables themselves (reference NAMES_MAP): their bookkeeping, and words, not names.
STORY_KEYS = ('$BREW', '$SHW')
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


def without_names(text, names):
    """`text` with each typed name as its key ("$USR"), whole words only."""
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf'(?<!\w){re.escape(name)}(?!\w)', lambda _match, key=names[name]: key, text)
    return text


def log_end(folder, most=LOG_MOST):
    """The end of the app's log, from a whole line, scrubbed; '' without one."""
    try:
        with open(Path(folder) / LOG_NAME, 'rb') as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - most))
            text = stream.read(most).decode('utf-8', 'replace')
    except OSError:
        return ''
    if size > most:
        text = text.partition('\n')[2]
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
    """Where the open story is: its record, scene, script position, pending screen, last lines and error."""
    session = game.session
    record = getattr(session.resources, 'record', None) or {}
    out = dict(episode=(record.get('titles') or [''])[0], id=str(record.get('id', ''))[:16],
               pack=record.get('pack_id'), number=record.get('episode_id'), version=record.get('version'),
               scene=getattr(session, 'scene', None))
    action = getattr(session, 'pending', None)
    if action is not None:
        out['screen'] = action.name
        request = getattr(action, 'request', None)
        if request is not None:
            out['service'], out['pc'] = getattr(request, 'yield_id', None), getattr(request, 'pc', None)
    if getattr(game, 'error', None):
        out['error'] = scrubbed(str(game.error))
    lines = []
    for entry in (getattr(session, 'history', None) or ())[-HISTORY_LINES:]:
        kind, speaker, text = entry[:3]
        lines.append(without_names(f'> {text}' if kind == 'answer' else f'{speaker}: {text}' if speaker else text, names))
    out['history'] = lines
    return {key: value for key, value in out.items() if value not in (None, '')}


def _tried(what, work, default):
    """`work()`, or `default`: a report is made of whatever still can be read (it may be about that)."""
    try:
        return work()
    except Exception as error:
        logging.warning('A report goes without its %s: %s', what, error)
        return default


def build(app, folder, comment='', picture=None):
    """The report, as it is sent. `picture`: a JPEG's bytes, or None. `folder`: the app's data folder (its log's)."""
    game, library = getattr(app, 'game', None), getattr(app, 'library', None)
    names = _tried('names', lambda: typed_names(getattr(app, 'state', None), default_names(library)), {})
    story = _tried('place in the story', lambda: story_place(game, names), {}) if game is not None else {}
    window = _tried('window size', lambda: list(app.window.get_size()), None)
    report = dict(v=1, id=uuid.uuid4().hex, time=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                  comment=comment.strip()[:COMMENT_MOST], app=runtime_version(), device=device(), platform=system(),
                  game=str(getattr(app, 'game_title', '') or ''), screen=str(getattr(app, 'screen', '')), story=story,
                  options=_tried('options', lambda: changed_options(app), {}), window=window,
                  addons=_tried('add-ons', lambda: [f'{addon["title"]} r{addon["revision"]}'
                                                    for addon in getattr(library, 'listed_addons', None) or ()], []),
                  log=without_names(_tried('log', lambda: log_end(folder), ''), names))
    if picture:
        report['picture'] = base64.b64encode(picture).decode('ascii')
    return report


def as_text(report):
    """The report's words, for the copy a player saves."""
    story = report.get('story') or {}
    lines = ['SHSHD Runtime problem report', f'Time: {report["time"]}', f'App: {report["app"]}', f'Device: {report["device"]}',
             f'Game: {report["game"] or "-"}', f'Screen: {report["screen"]}', '', 'What went wrong:',
             report['comment'] or '(nothing written)', '']
    if story:
        lines += ['Story:'] + [f'  {key}: {value}' for key, value in story.items() if key != 'history']
        lines += ['  last lines:'] + [f'    {line}' for line in story.get('history', ())] + ['']
    if report['options']:
        lines += ['Options changed:'] + [f'  {key}: {value}' for key, value in report['options'].items()] + ['']
    if report['addons']:
        lines += ['Add-ons:'] + [f'  {addon}' for addon in report['addons']] + ['']
    return '\n'.join(lines + ['Log:', report['log'] or '(empty)', ''])


def save_copy(report, folder):
    """The report as a zip in `folder` (its words, and its picture), for sending by hand. Returns its path."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = report['time'].replace(':', '-').replace('T', ' ').rstrip('Z')
    path = folder / f'Problem Report {stamp}.zip'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('report.txt', as_text(report))
        if report.get('picture'):
            archive.writestr('screen.jpg', base64.b64decode(report['picture']))
    return path


# -- sending ------------------------------------------------------------------------------------------------------------

def outcome(status):
    """What a reply's HTTP `status` (None: no reply) makes of the report: taken; not one the service takes, so not to be sent
    again; or for another time (offline, too many just now, the service switched off)."""
    if status is not None and 200 <= status < 300:
        return SENT
    return REFUSED if status in (400, 413, 415, 422) else LATER


def post(address, body):
    """PC and Android's transport: a Future of the reply's status, or None. A daemon thread, so it never delays the app."""
    result = Future()

    def work():
        status = None
        try:
            from .updates import _ssl_context
            context = _ssl_context() if address.startswith('https:') else None
            with urlopen(Request(address, data=body, headers=HEADERS, method='POST'), timeout=TIMEOUT, context=context) as reply:
                status = reply.status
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
    """The reports on their way out: one file each in `folder` until it is taken. `tick` once a frame."""

    def __init__(self, folder, address=REPORT_ADDRESS, transport=None):
        self.folder, self.address, self.transport = Path(folder), address or None, transport or post
        self.queue, self.current = [], None             # (paths; (path, Future, started))
        self.outcomes = {}                              # report id -> SENT, LATER or REFUSED, for the page

    def waiting(self):
        """The kept reports' files, oldest first."""
        try:
            return sorted(self.folder.glob('*.json'))
        except OSError:
            return []

    def start(self):
        """The app has started: what is kept goes out, one after another, quietly."""
        for path in self.waiting():
            try:
                old = time.time() - path.stat().st_mtime > KEPT_DAYS * 86400
                if old:
                    path.unlink(missing_ok=True)
                    continue
            except OSError:
                continue
            self.queue.append(path)

    def submit(self, report):
        """Keep `report` and send it next. Raises OSError where it can't be kept."""
        self.folder.mkdir(parents=True, exist_ok=True)
        for path in self.waiting()[:-(KEPT_MOST - 1)]:
            path.unlink(missing_ok=True)
        path = self.folder / f'{report["time"].replace(":", "")}-{report["id"]}.json'
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=self.folder, prefix='.report-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(json.dumps(report))
        temporary.replace(path)
        self.queue.insert(0, path)

    def tick(self):
        if self.current is not None:
            path, future, started = self.current
            if future.done():
                try:
                    status = future.result()
                except Exception as error:
                    logging.info('A report could not be sent: %s', error)
                    status = None
            elif time.monotonic() - started > TIMEOUT * 2:
                future.cancel()
                status = None                           # (a host that never answers)
            else:
                return
            self.current = None
            self._settle(path, outcome(status), status)
        while self.current is None and self.queue and self.address is not None:
            path = self.queue.pop(0)
            try:
                body = path.read_bytes()
            except OSError:
                continue
            self.current = path, self.transport(self.address, body), time.monotonic()

    def _settle(self, path, result, status):
        self.outcomes[path.stem.rpartition('-')[2]] = result
        if result == LATER:
            self.queue.clear()                          # (the rest would fare the same: at the next start)
            return
        if result == REFUSED:
            logging.warning('A report was not taken (status %s)', status)
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            logging.warning('A sent report could not be deleted: %s', error)
