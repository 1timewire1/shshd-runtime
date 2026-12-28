"""LAN sync (Data Management, owner 2026-10-30): one device sends a game's progress, names, options and episodes to
another on the same network. This module only finds the other device and moves files; the app decides what is sent
and what a receiver does with it.

**Finding each other.** The receiver listens on TCP PORT (or any free port, if that one is taken) and announces itself
with a small UDP beacon to the network's broadcast addresses every BEACON_S. The sender listens for beacons on
DISCOVERY_PORT (an Android host holds a multicast lock meanwhile), and also asks each address of its own network on
PORT directly (`probe` -> `here` {app, protocol, name, game, port}, then the connection closes): iOS blocks an app's
broadcasts without Apple's multicast entitlement, so an iPhone or iPad is found, and finds others, that way (owner,
2026-11-19: Sync on every platform).

**A connection** carries frames: a 4-byte big-endian length, a JSON header of that length, then `size` bytes of
payload when the header names one. The conversation (a sync is of one game or of both, owner 2026-10-30):

    sender   -> hello   {protocol, app, name, games, categories, backup, nonce}
    receiver -> hello   {protocol, app, name, nonce, games, missing, takes?, error?}
                        games: those it takes (it has their library); missing: those it lacks; takes: what it takes
                        that a device before it wouldn't (the app's words; none from v1.2.2); an error ends it
    both     -> confirm {ok}                                   each person checks the other's name and the code
    sender   -> offer   {episodes: {game: [id]}, addons: {game: [{id, addon, revision}]}}
    receiver -> want    {episodes: {game: [id]}, addons: {game: [id]}}          (episodes and addons sent)
    sender   -> item    {kind, name, index, count, size} + payload, for each item; then end {}
                        (names start with their game: "shs/progress.zip", "cod/3/Volume_8.exp")
    receiver -> result  {ok, message, missing}
  and when the receiver lacks a game's library, that library can follow whole (both people asked again):
    sender   -> full    {games, size}
    both     -> confirm {ok}
    sender   -> item    {kind: 'library', name: '<game>/<path in the library>'} + payload...; end {}
    receiver -> result  {ok, message}

`code` (four digits from both nonces) is shown on both screens, so each person can see they paired the right devices.

A device on another protocol isn't listed, and is told to update if it connects by address (VERSION).
"""
import re
from dataclasses import dataclass, field
import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
import select
import socket
import struct
import threading
import time

PROTOCOL = 4                    # 2: a sync of both games, and a missing library sent whole; 3: receivers answer a probe;
                                # 4: a sync from inside a game is that game's alone (the hello's `scope`; ROADMAP 3.69)
APP = 'shshd-sync'
PORT = 47914                    # the receiver's TCP port, when it is free (the address typed by hand needs no port)
DISCOVERY_PORT = 47915          # the sender's UDP port, for receivers' beacons
BEACON_S = 1.0
DEVICE_TTL_S = 4.0              # a device not heard from for this long has gone
SCAN_TTL_S = 15.0               # ...or, found by a probe, not answering one for this long (a sweep takes a few seconds)
SCAN_S = 2.0                    # the pause between a sender's sweeps of its network
PROBE_S = 0.4                   # how long a probe waits to connect to an address (most have nothing listening)
PROBE_REPLY_S = 2.0             # ...and for the receiver's answer
SCAN_WORKERS = 32
CONNECT_S = 5.0
IDLE_S = 30.0                   # a peer silent this long (outside the confirmations) is gone
CONFIRM_S = 300.0               # how long a person has to answer the confirmation
MAX_HEADER = 1 << 20
MAX_ITEM = 1 << 31
CHUNK = 1 << 16
CATEGORIES = ('progress', 'names', 'options', 'episodes')

# The short reasons a failed sync gives (owner: "a short error explaining why").
LOST = 'The connection to the other device was lost.'
DECLINED = 'The other device said no.'
CANCELLED = 'Sync was cancelled.'
CANCELLED_THERE = 'Sync was cancelled on the other device.'
VERSION = 'The other device has a different version of SHSHD Runtime; update both to the same version.'


def _addon_entry(entry):
    """Whether an offered addon's entry is one this side can read."""
    return (isinstance(entry, dict) and isinstance(entry.get('id'), str) and isinstance(entry.get('addon'), str)
            and type(entry.get('revision')) is int)


class SyncError(Exception):
    """A sync that cannot go on; its message is the short reason both screens show."""


def local_address():
    """This device's address on the local network (the route a packet would take; nothing is sent), or 127.0.0.1."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(('10.255.255.255', 1))
        return probe.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        probe.close()


def broadcast_addresses():
    """Where a beacon goes: the limited broadcast, and this network's own (assumed a /24, the home-router norm)."""
    address = local_address()
    found = ['255.255.255.255']
    if not address.startswith('127.'):
        found.append(address.rsplit('.', 1)[0] + '.255')
    return found


def scan_addresses(own=None):
    """The addresses a sender probes: the rest of its own network (assumed a /24, as broadcast_addresses does), none
    without one."""
    own = own or local_address()
    if own.startswith('127.') or own.count('.') != 3:
        return []
    prefix = own.rsplit('.', 1)[0]
    return [f'{prefix}.{n}' for n in range(1, 255) if f'{prefix}.{n}' != own]


def probe(address, port=PORT, *, timeout=PROBE_S, reply_timeout=PROBE_REPLY_S):
    """Ask `address` whether a receiver of this protocol waits on `port`: its Device, or None."""
    try:
        with socket.create_connection((address, port), timeout=timeout) as sock:
            sock.settimeout(reply_timeout)
            channel = Channel(sock)
            channel.send(dict(type='probe', app=APP, protocol=PROTOCOL))
            here = channel.header()
    except (OSError, SyncError):
        return None
    if (here.get('type') != 'here' or here.get('app') != APP or here.get('protocol') != PROTOCOL
            or not isinstance(here.get('port'), int) or not isinstance(here.get('name'), str)):
        return None
    return Device(here['name'][:40], str(here.get('game', '')), address, here['port'], ttl=SCAN_TTL_S)


def pairing_code(sender_nonce, receiver_nonce):
    digest = hashlib.sha256(f'{sender_nonce}:{receiver_nonce}'.encode()).hexdigest()
    return f'{int(digest, 16) % 10000:04d}'


# -- frames ---------------------------------------------------------------------------------------------------------

class Channel:
    """Frames over a connected socket (see the module docstring)."""

    def __init__(self, sock):
        self.sock = sock

    def send(self, header, payload=None, *, progress=None):
        """Send `header`; with `payload` (bytes, or a Path streamed from disk) its `size` is set and the payload follows.
        `progress(sent)` is told the payload bytes sent so far."""
        header = dict(header)
        if payload is not None:
            header['size'] = payload.stat().st_size if isinstance(payload, Path) else len(payload)
        data = json.dumps(header).encode()
        self.sock.sendall(struct.pack('>I', len(data)) + data)
        if payload is None:
            return
        if isinstance(payload, Path):
            sent = 0
            with payload.open('rb') as stream:
                for block in iter(lambda: stream.read(CHUNK), b''):
                    self.sock.sendall(block)
                    sent += len(block)
                    if progress:
                        progress(sent)
        else:
            self.sock.sendall(payload)
            if progress:
                progress(len(payload))

    def _exactly(self, count):
        data = bytearray()
        while len(data) < count:
            block = self.sock.recv(min(CHUNK, count - len(data)))
            if not block:
                raise SyncError(LOST)
            data += block
        return bytes(data)

    def header(self):
        (length,) = struct.unpack('>I', self._exactly(4))
        if length > MAX_HEADER:
            raise SyncError(LOST)
        try:
            header = json.loads(self._exactly(length))
        except ValueError as error:
            raise SyncError(LOST) from error
        if not isinstance(header, dict) or not isinstance(header.get('type'), str):
            raise SyncError(LOST)
        return header

    def payload(self, header, target=None):
        """The payload a header announced: as bytes, or written to `target` (a Path) when one is given."""
        size = header.get('size', 0)
        if not isinstance(size, int) or not 0 <= size <= MAX_ITEM:
            raise SyncError(LOST)
        if target is None:
            return self._exactly(size)
        with target.open('wb') as stream:
            left = size
            while left:
                block = self.sock.recv(min(CHUNK, left))
                if not block:
                    raise SyncError(LOST)
                stream.write(block)
                left -= len(block)
        return target

    def expect(self, kind):
        header = self.header()
        if header['type'] == 'cancel':
            raise SyncError(header.get('message') or CANCELLED)
        if header['type'] != kind:
            raise SyncError(LOST)
        return header


# -- discovery ------------------------------------------------------------------------------------------------------

@dataclass
class Device:
    name: str
    game: str
    address: str
    port: int
    seen: float = field(default_factory=time.monotonic)
    ttl: float = DEVICE_TTL_S       # (SCAN_TTL_S when a probe found it)

    @property
    def key(self):
        return self.address, self.port


class Beacon:
    """The receiver's announcement, sent every BEACON_S until stopped."""

    def __init__(self, name, game, port, *, addresses=None, discovery_port=DISCOVERY_PORT):
        self.message = json.dumps(dict(app=APP, protocol=PROTOCOL, name=name, game=game, port=port)).encode()
        self.addresses = addresses
        self.discovery_port = discovery_port
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._run, name='sync-beacon', daemon=True)
        self.thread.start()

    def _run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            while not self.stopped.is_set():
                for address in self.addresses or broadcast_addresses():
                    try:
                        sock.sendto(self.message, (address, self.discovery_port))
                    except OSError:
                        pass                    # a network without that broadcast address; the other one may work
                self.stopped.wait(BEACON_S)
        finally:
            sock.close()

    def stop(self):
        self.stopped.set()


class Finder:
    """The sender's ear for beacons: `devices()` are the receivers heard in the last DEVICE_TTL_S (those speaking
    this PROTOCOL). With `scan` (addresses), it also probes each of them on `scan_port` in turn, every SCAN_S: a
    receiver found so lasts SCAN_TTL_S. A host whose broadcasts are blocked (iOS) still finds receivers by probing."""

    def __init__(self, *, port=DISCOVERY_PORT, bind='0.0.0.0', scan=None, scan_port=PORT):
        self.found = {}
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock.bind((bind, port))
        except OSError:
            self.sock.close()
            if not scan:
                raise
            self.sock = None                    # (no beacons heard here; probes still find receivers)
        else:
            self.sock.settimeout(0.1)
        self.thread = threading.Thread(target=self._run, name='sync-finder', daemon=True)
        self.thread.start()
        self.scanner = None
        if scan:
            self.scanner = threading.Thread(target=self._scan, args=(list(scan), scan_port), name='sync-scan',
                                            daemon=True)
            self.scanner.start()

    def _scan(self, addresses, port):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(SCAN_WORKERS, thread_name_prefix='sync-probe') as pool:
            while not self.stopped.is_set():
                for device in pool.map(lambda address: None if self.stopped.is_set() else probe(address, port),
                                       addresses):
                    if device is not None:
                        with self.lock:
                            self.found[device.key] = device
                self.stopped.wait(SCAN_S)

    def _run(self):
        if self.sock is None:
            return
        try:
            while not self.stopped.is_set():
                try:
                    data, (address, _) = self.sock.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    return
                try:
                    beacon = json.loads(data)
                except ValueError:
                    continue
                if (not isinstance(beacon, dict) or beacon.get('app') != APP or beacon.get('protocol') != PROTOCOL
                        or not isinstance(beacon.get('port'), int) or not isinstance(beacon.get('name'), str)):
                    continue
                device = Device(beacon['name'][:40], str(beacon.get('game', '')), address, beacon['port'])
                with self.lock:
                    self.found[device.key] = device
        finally:
            self.sock.close()

    def devices(self, game=None):
        now = time.monotonic()
        with self.lock:
            return [device for device in self.found.values() if now - device.seen < device.ttl
                    and (game is None or device.game in ('', game))]

    def stop(self):
        """Stop listening; the port is free on return (macOS won't bind it again while the thread still holds it)."""
        self.stopped.set()
        self.thread.join(1)
        if self.scanner is not None:
            self.scanner.join(PROBE_S + PROBE_REPLY_S + 1)


# -- sessions -------------------------------------------------------------------------------------------------------

class Session:
    """One side of a sync, run on its own thread. The app polls `status` ('connecting', 'confirm', 'transfer', 'done',
    'failed'), `peer`, `code`, `progress` (a short line) and `message`, and answers with `confirm(ok)` / `cancel()`."""

    def __init__(self, name, app_version):
        self.name, self.app_version = name, app_version
        self.status, self.peer, self.code, self.progress, self.message = 'connecting', '', '', '', ''
        self.nonce = secrets.token_hex(8)
        self._answer = None
        self._answered = threading.Event()
        self._cancelled = threading.Event()
        self.channel = None
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._guarded, name=f'sync-{type(self).__name__}', daemon=True)
        self.thread.start()
        return self

    def confirm(self, ok):
        self._answer = bool(ok)
        self._answered.set()

    def cancel(self):
        """End it from this side: the other side is told why first, then this session's thread lets go (were it let go
        first, it could close the connection before the message went, and the other side would read a lost one)."""
        self._cancelled.set()
        channel = self.channel
        if channel is not None:
            try:
                channel.send(dict(type='cancel', message=CANCELLED_THERE))
            except OSError:
                pass
            try:
                channel.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._answered.set()

    @property
    def finished(self):
        return self.status in ('done', 'failed')

    def _guarded(self):
        try:
            self.message = self._run() or ''
            self.status = 'done'
        except SyncError as error:
            self.message, self.status = (CANCELLED if self._cancelled.is_set() else str(error)), 'failed'
        except (OSError, socket.timeout) as error:
            logging.warning('Sync: %s', error)
            self.message, self.status = (CANCELLED if self._cancelled.is_set() else LOST), 'failed'
        except Exception as error:              # the app's own step failed: its message is the reason
            logging.exception('Sync failed')
            self.message, self.status = str(error) or LOST, 'failed'
        finally:
            if self.channel is not None:
                try:
                    self.channel.sock.close()
                except OSError:
                    pass

    def _confirm(self, channel, status='confirm', *, strict=True):
        """Both people answer (`status` while they think: 'confirm', or 'confirm_full' for a whole library); a no on
        either side ends it (`strict`), else only returns False. While this person thinks, the other side's answer (or
        its cancel) is read as soon as it comes, so a no there closes this side's question at once."""
        self._answer = None
        self._answered.clear()
        self.status = status
        channel.sock.settimeout(CONFIRM_S)
        deadline, peer = time.monotonic() + CONFIRM_S, None
        while not self._answered.wait(0.2):
            if time.monotonic() > deadline:
                raise SyncError(CANCELLED)
            if peer is None and select.select([channel.sock], [], [], 0)[0]:
                peer = channel.expect('confirm')
                if not peer.get('ok'):
                    if strict:
                        raise SyncError(DECLINED)
                    channel.send(dict(type='confirm', ok=False))    # the other side waits for this side's answer
                    self.status = 'transfer'            # (this side's question closes: the other said no)
                    return False
        if self._cancelled.is_set():
            raise SyncError(CANCELLED)
        channel.send(dict(type='confirm', ok=self._answer))
        if not self._answer:
            if strict:
                raise SyncError(CANCELLED)
            if peer is None:
                channel.expect('confirm')               # the other's answer, whatever it is
            self.status = 'transfer'
            return False
        if peer is None:
            peer = channel.expect('confirm')
        channel.sock.settimeout(IDLE_S)
        self.status = 'transfer'
        if not peer.get('ok'):
            if strict:
                raise SyncError(DECLINED)
            return False
        return True

    def _hello(self, header):
        if header.get('protocol') != PROTOCOL:
            raise SyncError(VERSION)
        self.peer = str(header.get('name', ''))[:40] or 'Another device'


class SendSession(Session):
    """The sender. `provider` supplies what goes (called on this session's thread):
    - `offer(games)`: {game: the episode ids it could send} (only with the episodes category);
    - `offer_addons(games)`: {game: [{id, addon, revision}]} of its addons (likewise);
    - `items(games, wanted, addons)`: after both confirmed, [(kind, name, payload bytes or Path)] for `games` (those the
      receiver takes), given {game: the episodes it wants} and {game: the addons it wants}; each name starts with its game;
    - `library_size(game)` and `library_items(game)` ([(path in the library, file)]): a whole library, for a
      receiver that lacks it."""

    def __init__(self, address, port, *, name, app_version, games, categories, backup, provider, scope=None):
        super().__init__(name, app_version)
        self.address, self.port = address, port
        self.games, self.categories, self.backup = list(games), list(categories), bool(backup)
        self.scope = scope              # dict(key, title, packs): the game a sync from inside one sends alone
        self.provider = provider
        self.full = None                # (games, bytes) of the whole libraries offered after the sync

    def _run(self):
        sock = socket.create_connection((self.address, self.port), timeout=CONNECT_S)
        sock.settimeout(IDLE_S)
        channel = self.channel = Channel(sock)
        channel.send(dict(type='hello', protocol=PROTOCOL, app=self.app_version, name=self.name, games=self.games,
                          categories=self.categories, backup=self.backup, nonce=self.nonce,
                          **(dict(scope=self.scope) if self.scope else {})))
        reply = channel.expect('hello')
        self._hello(reply)
        if reply.get('error'):
            raise SyncError(str(reply['error']))
        taken = [game for game in reply.get('games', ()) if game in self.games]
        takes = reply.get('takes') if isinstance(reply.get('takes'), list) else ()
        self.provider.receiver_takes = frozenset(word for word in takes if isinstance(word, str))
        self.code = pairing_code(self.nonce, reply.get('nonce', ''))
        self._confirm(channel)
        wanted, wanted_addons = {}, {}
        if 'episodes' in self.categories and taken:
            offer, addons = self.provider.offer(taken), self.provider.offer_addons(taken)
            channel.send(dict(type='offer', episodes=offer, addons=addons))
            reply = channel.expect('want')
            asked, addons_asked = reply.get('episodes', {}), reply.get('addons', {})
            wanted = {game: [key for key in asked.get(game, ()) if key in set(offer.get(game, ()))] for game in taken}
            wanted_addons = {game: [key for key in addons_asked.get(game, ())
                                    if key in {entry['id'] for entry in addons.get(game, ())}] for game in taken}
        self.progress = 'Packing...'
        self.send_items(channel, self.provider.items(taken, wanted, wanted_addons) if taken else [])
        result = self.result(channel)
        message = str(result.get('message', ''))
        missing = [game for game in result.get('missing', ()) if game in self.games]
        if not missing:
            return message
        # The receiver lacks these games' libraries: offered whole, both people asked again.
        size = sum(self.provider.library_size(game) for game in missing)
        self.full = (missing, size)
        channel.send(dict(type='full', games=missing, size=size))
        if not self._confirm(channel, 'confirm_full', strict=False):
            return message
        self.send_items(channel, [('library', f'{game}/{path}', file) for game in missing
                                  for path, file in self.provider.library_items(game)])
        return ' '.join(part for part in (message, str(self.result(channel).get('message', ''))) if part)

    def send_items(self, channel, items):
        for index, (kind, name, payload) in enumerate(items):
            self.progress = f'Sending {index + 1} of {len(items)}'
            channel.send(dict(type='item', kind=kind, name=name, index=index, count=len(items)), payload)
        channel.send(dict(type='end'))

    def result(self, channel):
        self.progress = 'Waiting for the other device...'
        channel.sock.settimeout(None)               # the receiver applies everything before it answers
        result = channel.expect('result')
        channel.sock.settimeout(IDLE_S)
        if not result.get('ok'):
            raise SyncError(str(result.get('message') or LOST))
        return result


GAME = re.compile(r'[a-z]+')


class ReceiveSession(Session):
    """The receiver's side of one connection. `host` decides (called on this session's thread):
    - `check(hello)`: None, or the reason this device cannot take the sync at all;
    - `games(hello)`: (the offered games it takes, those whose library it lacks);
    - `want(game, ids)`: which of a game's offered episodes it lacks;
    - `want_addons(game, entries)`: the ids of those of a game's offered addons ({id, addon, revision}) it lacks or holds older;
    - `apply(hello, stage, games)`: everything has arrived in `stage` (each game's: <game>/progress.zip,
      <game>/episodes/<n>/<file>.exp); returns the success message;
    - `install(game, folder)`: a whole library arrived in `folder` (its files at their paths); returns the message."""

    def __init__(self, sock, stage, *, name, app_version, host, first=None):
        super().__init__(name, app_version)
        self.sock, self.stage, self.host = sock, Path(stage), host
        self.first = first              # its first frame, when the Receiver read it already (to tell a probe apart)
        self.hello = None
        self.full = None                # (games, bytes) of the whole libraries offered after the sync

    def _run(self):
        self.sock.settimeout(IDLE_S)
        channel = self.channel = Channel(self.sock)
        if self.first is not None:
            if self.first['type'] == 'cancel':
                raise SyncError(self.first.get('message') or CANCELLED)
            if self.first['type'] != 'hello':
                raise SyncError(LOST)
            hello = self.hello = self.first
        else:
            hello = self.hello = channel.expect('hello')
        if hello.get('protocol') != PROTOCOL:
            channel.send(dict(type='hello', protocol=PROTOCOL, app=self.app_version, name=self.name,
                              nonce=self.nonce, error=VERSION))
            raise SyncError(VERSION)
        self._hello(hello)
        offered = [game for game in hello.get('games', ()) if isinstance(game, str) and GAME.fullmatch(game)]
        error = self.host.check(hello)
        taken, missing = self.host.games(hello) if not error else ([], [])
        taken = [game for game in taken if game in offered]
        missing = [game for game in missing if game in offered]
        channel.send(dict(type='hello', protocol=PROTOCOL, app=self.app_version, name=self.name, nonce=self.nonce,
                          games=taken, missing=missing, takes=list(getattr(self.host, 'TAKES', ())),
                          **(dict(error=error) if error else {})))
        if error:
            raise SyncError(error)
        self.code = pairing_code(hello.get('nonce', ''), self.nonce)
        self._confirm(channel)
        if 'episodes' in hello.get('categories', ()) and taken:
            sent = channel.expect('offer')
            offer, addons = sent.get('episodes', {}), sent.get('addons', {})
            channel.send(dict(type='want', episodes={game: list(self.host.want(game, [
                key for key in offer.get(game, ()) if isinstance(key, str)])) for game in taken},
                addons={game: list(self.host.want_addons(game, [entry for entry in addons.get(game, ()) if _addon_entry(entry)]))
                        for game in taken}))
        self.receive_items(channel, taken)
        self.progress = 'Applying...'
        message = self.reply(channel, lambda: self.host.apply(hello, self.stage, taken) if taken else '',
                             missing=missing)
        if not missing:
            return message
        offer = channel.expect('full')
        games = [game for game in offer.get('games', ()) if game in missing]
        self.full = (games, int(offer.get('size', 0)))
        if not self._confirm(channel, 'confirm_full', strict=False):
            return message
        self.receive_items(channel, games, library=True)
        self.progress = 'Installing...'
        more = self.reply(channel, lambda: ' '.join(self.host.install(game, self.stage / 'library' / game)
                                                     for game in games))
        return ' '.join(part for part in (message, more) if part)

    def receive_items(self, channel, games, *, library=False):
        while True:
            header = channel.header()
            if header['type'] == 'end':
                return
            if header['type'] == 'cancel':
                raise SyncError(header.get('message') or CANCELLED)
            if header['type'] != 'item' or (header.get('kind') == 'library') != library:
                raise SyncError(LOST)
            self.progress = f'Receiving {header.get("index", 0) + 1} of {header.get("count", 0)}'
            channel.payload(header, self._target(header, games))

    def reply(self, channel, work, **extra):
        """Run `work` (the host's apply / install) and tell the sender how it went; returns its message."""
        try:
            message = work()
        except Exception as error:
            logging.exception('Sync: applying failed')
            channel.send(dict(type='result', ok=False, message=str(error) or LOST))
            raise SyncError(str(error) or LOST) from error
        channel.send(dict(type='result', ok=True, message=message, **extra))
        return message

    def _target(self, header, games):
        """Where an item lands in the stage: under its game (one this sync takes). An episode is `<n>/<file>.exp`: a
        folder each, since two episodes may share a file name (an HD and a standard "The_New_Girl.exp"); a library's
        file keeps its path in the library."""
        kind, name = header.get('kind'), str(header.get('name', ''))
        game, _, rest = name.partition('/')
        parts = rest.split('/')
        if game not in games or not rest or any(part in ('', '.', '..') or ':' in part or '\\' in part
                                                for part in parts):
            raise SyncError(LOST)
        if kind == 'library':
            target = self.stage / 'library' / game / Path(*parts)
        elif kind == 'episode' and len(parts) == 2 and parts[0].isdigit() and parts[1].lower().endswith('.exp'):
            target = self.stage / game / 'episodes' / parts[0] / parts[1]
        elif kind == 'progress' and parts == ['progress.zip']:
            target = self.stage / game / 'progress.zip'
        else:
            raise SyncError(LOST)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target


class Receiver:
    """The receiver's waiting room: a listening port, its beacon, and the session of the one sender that connects
    (`session`, None until then). Later senders are turned away while a session runs."""

    def __init__(self, stage, *, name, app_version, game, host, port=PORT, bind='0.0.0.0', beacon_addresses=None,
                 discovery_port=DISCOVERY_PORT):
        self.stage, self.name, self.app_version, self.host = Path(stage), name, app_version, host
        self.game = game
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name != 'nt':
            # The last sync's connections, just closed, hold the port up to a minute on phones, iPads and Macs: Receive
            # opened again took another port, which an iPad never finds (2026-12-27). (On Windows they don't, and there
            # this would let two programs share it.)
            self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.server.bind((bind, port))
        except OSError:
            self.server.bind((bind, 0))         # the usual port is taken: any free one (the beacon carries it)
        self.server.listen(2)
        self.server.settimeout(0.5)
        self.port = self.server.getsockname()[1]
        self.address = local_address()
        self.session = None
        self.stopped = threading.Event()
        self.beacon = Beacon(name, game, self.port, addresses=beacon_addresses, discovery_port=discovery_port)
        self.thread = threading.Thread(target=self._run, name='sync-receiver', daemon=True)
        self.thread.start()

    def _run(self):
        try:
            while not self.stopped.is_set():
                try:
                    sock, _ = self.server.accept()
                except socket.timeout:
                    continue
                except OSError:
                    return
                if self.session is not None and not self.session.finished:
                    sock.close()
                    continue
                # The first frame: a sender's probe is answered and let go; anything else starts the session.
                try:
                    sock.settimeout(PROBE_REPLY_S)
                    first = Channel(sock).header()
                except (OSError, SyncError):
                    sock.close()
                    continue
                if first['type'] == 'probe':
                    try:
                        Channel(sock).send(dict(type='here', app=APP, protocol=PROTOCOL, name=self.name,
                                                game=self.game, port=self.port))
                    except OSError:
                        pass
                    sock.close()
                    continue
                self.beacon.stop()
                self.session = ReceiveSession(sock, self.stage, name=self.name, app_version=self.app_version,
                                              host=self.host, first=first).start()
        finally:
            self.server.close()

    def stop(self):
        self.stopped.set()
        self.beacon.stop()
        if self.session is not None and not self.session.finished:
            self.session.cancel()
