"""User-supplied game content, isolated from the distributable runtime.

APKs, IPAs and episode ZIPs/RARs are opened as data only. No supplied native code
is executed, and archive paths are never used as output paths. Imported files use
content-derived names.
"""
from collections import OrderedDict
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import logging
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import struct
import sys
import tempfile
import threading
import uuid
from zipfile import BadZipFile, ZipFile, ZipInfo
from xml.parsers.expat import ExpatError
from zlib import error as ZlibError

from .exp import ContentError, ExpArchive, LazyExpArchive, Metadata, MAX_PAYLOAD
from .decode.bytecode import decode_program
from .games import GAMES, PROFILES, SHS_ANDROID, SHS_IOS, game_id
from .addons import IDENTIFIER as ADDON_IDENTIFIER, RESOURCE as ADDON_RESOURCE, addon_record, record_from_bytes
from .episode_languages import import_fields as language_fields
from .episode_info import import_fields as info_fields
from .episode_split import import_fields as split_fields, split_record, table_name
from .episode_version import episode_revision
from .presentation import EFFECTS, presentation_record
from .addon_features import game_table
from .reading import patiently


PROFILE = SHS_ANDROID
IOS_PROFILE = SHS_IOS
MAX_EPISODE_ZIP_MEMBERS = 10_000
MAX_EPISODE_ZIP_BYTES = 2 * 1024 * 1024 * 1024
# shshd-runtime: an add-on may be far larger than an episode (Claire Hart's rounds, 1.1 GB; the sequel's about 3 GB). One
# past MAX_PAYLOAD is streamed to the library's staging folder and hashed on the way, never held in memory (a ZIP's or
# RAR's member as a loose file's), and only an add-on may be that large (owner's g54, 2026-11-21: the tester ZIP was
# refused, "ZIP member exceeds supported size"). Such members don't count toward MAX_EPISODE_ZIP_BYTES.
MAX_ADDON_BYTES = 8 * 1024 * 1024 * 1024
MAX_ZIP_ADDON_BYTES = 32 * 1024 * 1024 * 1024   # a ZIP's large ones together, as Bulk Import's whole archive
SPARE_BYTES = 256 * 1024 * 1024                 # what an import leaves free of the drive

# Optional companion import: the SHS HD (iPad) app bundle, supplementing an Android APK library. Unlike the APK
# (or a base-game IPA, which replaces it), this is never required -- it unlocks HD-native art: a handful of
# verified low-id chrome assets (HD_ASSET_MAP), same-id per-scene content (HD_SHARED_CONTENT_RANGE), its own
# raw resources (fonts, layout/menu banks) and Football Star's HD scripts. See legacy/findings.md, "HD chrome
# assets may be directly usable after all". Its bundle identifier also satisfies the SHS base-game pattern
# (shs/profile.py BUNDLE_PATTERN), so `_inspect_ipa` refuses it explicitly rather than misreading it as one.
HD_APP_EXECUTABLE = 'Payload/Surviving_HS.app/Surviving_HS'
HD_APP_SHA256 = '327cf59ddb8efd704795099d5b5e9a04ceec51f6c084bf7d0962e78e3ae7e875'
HD_RESOURCE_PREFIX = 'Payload/Surviving_HS.app/res_generated/'
HD_BUNDLE_PATTERN = r'com\.ea\.shs\.ipad(?:\.[A-Za-z0-9-]+)*'
HD_ASSET_MAP = {
    # Dialogue/choice/character-picker portrait mask (a plain bottom-aligned
    # rounded cutout, see ui_assets.Raster.portrait_mask): Android ships it
    # at 128x150; HD's own id 311 is the identical shape at a clean native
    # 256x300 -- confirmed by rendering both and comparing, not assumed from
    # the size match alone.
    268: 311,
    # Dialogue/choice box border pack, per speaker theme (see
    # desktop_dialogue.DialogueRenderer.box's own {1: 204, 2: 220, 3: 252}
    # .get(theme, 236)): HD renumbers each one, but every HD pack has the
    # identical 14-frame layout as its Android counterpart, confirmed by
    # parsing both -- a direct substitution, no frame remapping needed.
    # Which HD id belongs to which theme is read directly off
    # GameModel::setBubbleSex's own branches (param_1 0/1/2/3 -> resource
    # 0x117/0xf7/0x107/0x127), and `theme` here is already sourced from the
    # same per-character number (entity property 651) that native's
    # "sex" parameter is, so the branch numbering lines up directly.
    204: 247,
    220: 263,
    236: 279,
    252: 295,
    # The dialogue "Continue" button and the choice-timer wheel: genuinely
    # new HD-only content with no Android original at all (Android's build
    # never implemented either), both loaded from one master image at HD id
    # 155 (SHSEngine::initPermanents's own `CSResourceMgr::getData(mgr,
    # 0x9b, true)`). Self-mapped (155 -> 155) so hd_asset() can still serve
    # it through this same lookup path -- but unlike every entry above,
    # android_asset(155) always raises ContentError (there is truly nothing
    # to fall back to); callers must treat a missing hd_asset(155) as "skip
    # this feature entirely", not fall back to an Android original.
    155: 155,
}

# Per-scene content (backgrounds/portraits) ships at the SAME numeric id on
# both platforms, unlike the chrome ids above (which HD renumbers or omits
# entirely). Verified by sampling 667 ids that exist in both the Android
# APK and a real HD ipa: 606 are genuine HD upgrades of the identical asset
# (confirmed by rendering and comparing, not just size), and every mismatch
# found was a low chrome/icon id well below this range. Also confirmed
# every Android base id in this window decodes as an image (zero KiWi
# programs; those start at 25000) -- see legacy/findings.md, "53% ...
# questioned and checked properly" and "HD chrome assets may be directly
# usable after all". Below this, ids are chrome with different numbering
# and sometimes coincidentally-reused numbers meaning unrelated content
# (e.g. id 10 is a menu button on Android, an unrelated loading-screen
# collage on HD) -- never substituted except via the explicit,
# individually-verified HD_ASSET_MAP above. At or above it, ids are KiWi
# bytecode programs, confirmed by their `kiwi` header -- substituting those
# would run the wrong script dialect entirely.
HD_SHARED_CONTENT_RANGE = range(1000, 25000)


def _inspect_apk(apk):
    return GAMES['shs'].inspect_apk(apk)


def __getattr__(name):
    # Compatibility for existing diagnostics without making all libraries
    # import the optional Android adapter.
    if name in ('NATIVE_MEMBER', 'NATIVE_SHA256'):
        GAMES['shs']
        from .shs import content
        return getattr(content, name)
    if name == 'IOS_DOWNLOADED_MUSIC':
        return GAMES['shs'].DOWNLOADED_MUSIC
    raise AttributeError(name)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_bundled(record: dict) -> bool:
    return any(key in record for key in ('apk_member', 'ipa_member')) or record.get('builtin') in ('football-star', 'volume-one')


def _with_episode_alias(record, name):
    """Remember a duplicate's filename without changing its identity or source."""
    if name.casefold() in {n.casefold() for n in (record['name'], *record.get('aliases', []))}:
        return record
    return dict(record, aliases=[*record.get('aliases', []), name])


def legacy_fields(titles, game, episode_id=None, tags=None):
    """shshd-runtime: an episode translated from another SHS game is recognised by its title's tag (the game profile's
    LEGACY_GAMES: " (SHSNR)" for New Rules). The tag is dropped from every title and recorded with the category the
    episode is filed under, so the picker can badge it and never takes it for its smartphone twin, and with its place
    in that category where the game gives one. Returns {titles, legacy, category[, order]}, or {} for any other
    episode. `tags`: the tags to go by in place of the active ones (an import's, with the add-ons it brings)."""
    if tags is None:
        tags = game_table(game, 'LEGACY_GAMES', {})                         # (an add-on's manifest may add one)
    for tag, info in tags.items():
        suffix = f' ({tag})'
        if titles and titles[0].endswith(suffix):
            fields = dict(titles=[t[:-len(suffix)] if t.endswith(suffix) else t for t in titles], legacy=tag,
                          category=info['category'])
            if episode_id in info.get('order', {}):
                fields['order'] = info['order'][episode_id]
            return fields
    return {}


def authored_fields(archive, record):
    """shshd-runtime (owner, 2026-11-17): an episode made in the Creator carries its authoring record (resource 2,
    authored.py, written by every export), and is listed under User-Created Episodes rather than falling back to
    Premium Content. A translation's own category (legacy_fields) comes first: some translators build through the
    Creator's compiler. Returns {category[, series]} or {}; `series`: its series' name (creator_series.py)."""
    if record.get('category') or record.get('legacy'):
        return {}
    from .authored import authoring_record
    from .episode_index import USER_CREATED_LABEL
    try:
        found = authoring_record(archive)
    except ContentError:
        found = None                    # (a damaged authoring record: it plays as before, filed as before)
    if found is None:
        return {}
    from .authored import series_name
    name = series_name(found.get('series'))
    return {'category': USER_CREATED_LABEL, **({'series': name} if name else {})}


def _following(record, old, own=False):
    """shshd-runtime (owner, 2026-12-08): `record` with `follows`, the ids of the older copies whose player marks it takes
    (finished, trophy, last played, lines read: `progress_ids`) but not their saves: those `old` follows, and with `own`
    (`old` replaced by it, its scripts not the same) `old` itself and the copies it carries."""
    follows = {*record.get('follows', ()), *old.get('follows', ())}
    if own:
        follows |= {old['sha256'], *old.get('carries', ())}
    follows -= {record['id'], *record.get('carries', ())}
    return dict(record, follows=sorted(follows)) if follows else dict(record)


def progress_ids(record):
    """shshd-runtime: the older copies' ids whose player marks this copy shows as its own: those it carries (same scripts,
    saves too) and those it follows (other scripts, marks only)."""
    return (*(record.get('carries') or ()), *(record.get('follows') or ()))


def _with_authored(record, data):
    """An already imported episode filed as authored_fields says, so importing a Creator episode again moves a copy
    imported before the category existed."""
    if record.get('category') or record.get('legacy') or 'file' not in record:
        return record
    try:
        fields = authored_fields(ExpArchive(data), record)
    except ContentError:
        return record
    return dict(record, **fields) if fields else record


def _with_legacy_order(record, game):
    """An already imported translation with its place as the game now gives it (legacy_fields), so importing it again
    picks up a new order. Its title's tag is long gone, so this goes by the `legacy` it was recorded with."""
    info = game_table(game, 'LEGACY_GAMES', {}).get(record.get('legacy'), {})
    order = info.get('order', {}).get(record['episode_id'])
    return record if order is None or record.get('order') == order else dict(record, order=order)


def file_digest(path: Path) -> str:
    with path.open('rb') as stream:
        result = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
        return result.hexdigest()



def episode_index_fields(archive, programs, variant=None):
    """What the picker needs to know about an episode, read once at import: its release (from its portrait art,
    when it has any; a split episode whose art went to the shared add-on names its pack's: episode_split.py) and a
    sketch of its script text (episode_index.py)."""
    from .episode_index import INDEX_VERSION, image_variant, script_signature
    variant = variant or image_variant(archive)
    if variant is None:
        try:
            split = split_record(archive)
        except ContentError:
            split = None
        variant = ((split or {}).get('art') or {}).get('variant')
    return dict(variant=variant, signature=script_signature(programs), index=INDEX_VERSION)


def _zip_read(apk: ZipFile, name: str | ZipInfo, *, limit=MAX_PAYLOAD) -> bytes:
    kind = Path(str(apk.filename)).suffix[1:].upper()
    kind = kind if kind in ('IPA', 'APK') else 'ZIP'
    label = name.filename if isinstance(name, ZipInfo) else name
    try:
        info = name if isinstance(name, ZipInfo) else apk.getinfo(name)
        if info.file_size > limit:
            raise ContentError(f'{kind} member exceeds supported size: {label}')
        return apk.read(info)
    except KeyError:
        raise ContentError(f'{kind} is missing {label}') from None
    except (BadZipFile, RuntimeError, NotImplementedError, EOFError, ZlibError) as error:
        raise ContentError(f'Cannot read {kind} member {label}: {error}') from error


def _ipa_game(identifier):
    if isinstance(identifier, str):
        for game, profile in GAMES.items():
            if re.fullmatch(profile.BUNDLE_PATTERN, identifier, re.IGNORECASE):
                return game
    raise ContentError(f'IPA bundle identifier {identifier!r} does not identify SHS or Cause of Death')


def _resource_members(names, asset_root, game):
    """Numeric resource id -> member name. Only native resource locations participate: UI atlas names such as
    images/1.png are not aliases of global resource 1. A CoD 1.4.7 IPA is exposed under its 1.3.4 ids
    (cod/assets.py, `logical_members`)."""
    members = {}
    for name in names:
        relative = name.removeprefix(asset_root)
        if name.startswith(asset_root) and re.fullmatch(r'(0|[1-9][0-9]*)', relative):
            members[int(relative)] = name
    if game == 'cod':
        from .cod.assets import logical_members
        members = logical_members(members)
    return members


def _inspect_ipa(package: ZipFile):
    """Identify compatible assets without requiring a particular executable."""
    names = package.namelist()
    if len(names) != len(set(names)):
        raise ContentError('IPA contains ambiguous duplicate member names')
    plists = [name for name in names if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', name)]
    if len(plists) != 1:
        raise ContentError('IPA must contain exactly one Payload app with Info.plist')
    root = plists[0].removesuffix('Info.plist')
    try:
        info = plistlib.loads(_zip_read(package, plists[0]))
    except (ValueError, TypeError, OverflowError, ExpatError) as error:
        raise ContentError('Invalid IPA Info.plist') from error
    if not isinstance(info, dict):
        raise ContentError('Invalid IPA Info.plist dictionary')
    identifier = info.get('CFBundleIdentifier')
    if isinstance(identifier, str) and re.fullmatch(HD_BUNDLE_PATTERN, identifier, re.IGNORECASE):
        raise ContentError('This is the SHS HD (iPad) app, which supplements the SHS Android 1.0.9 APK rather '
                           'than replacing it: choose the APK as the game, with this IPA alongside it')
    game = _ipa_game(identifier)
    members = _resource_members(names, root + 'res_generated/', game)
    if game == 'cod':
        from .cod.profile import profile_for
        profile = profile_for(lambda resource: _zip_read(
            package, root + 'res_generated/' + str(resource)))
    else:
        from .shs.ios_assets import validate_assets

        def read(resource):
            if resource not in members:
                raise ContentError(f'IPA is missing {root}res_generated/{resource}')
            return _zip_read(package, members[resource])
        validate_assets(read)
        profile = IOS_PROFILE
    # Version fields are informative. Source identity is the complete
    # archive hash, including repacks or differently encrypted executables.
    details = {key: info[key] for key in ('CFBundleIdentifier', 'CFBundleShortVersionString', 'CFBundleVersion')
               if isinstance(info.get(key), str)}
    return root, details, profile


_INSPECTIONS = {}               # (kind, path, size, mtime) -> what inspecting a library's own app file answered


def _kept_inspection(kind, path, inspect):
    """`inspect()`'s answer about a library's own app file (content/<sha256>.ipa / .apk, never rewritten in place), kept
    for the process: each opening of a library inspected its files again, hashing executables and decoding CoD's programs
    (g54, 2026-12-10: All Episodes, which opens both libraries, took 1.4 s to open, most of it this). A file replaced or
    touched has another size or time, so is inspected again; a refusal (ContentError) is never kept."""
    try:
        stat = Path(path).stat()
        key = (kind, str(path), stat.st_size, stat.st_mtime_ns)
    except OSError:
        return inspect()
    if key not in _INSPECTIONS:
        _INSPECTIONS[key] = inspect()
    return _INSPECTIONS[key]


def _inspected_ipa(path, package: ZipFile):
    """_inspect_ipa of a library's IPA, kept (_kept_inspection)."""
    root, details, profile = _kept_inspection('ipa', path, lambda: _inspect_ipa(package))
    return root, dict(details), profile


def is_hd_ipa(path) -> bool:
    """Whether `path` is an SHS HD (iPad) app bundle, by its bundle identifier (unvalidated otherwise)."""
    try:
        with ZipFile(path) as package:
            plists = [name for name in package.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', name)]
            if len(plists) != 1:
                return False
            info = plistlib.loads(_zip_read(package, plists[0]))
    except (BadZipFile, OSError, ContentError, ValueError, TypeError, OverflowError, ExpatError):
        return False
    identifier = info.get('CFBundleIdentifier') if isinstance(info, dict) else None
    return isinstance(identifier, str) and re.fullmatch(HD_BUNDLE_PATTERN, identifier, re.IGNORECASE) is not None


def ipa_kind(path) -> str:
    """Which app an IPA holds, unvalidated otherwise: 'hd' for the SHS HD (iPad) app (its executable, or its bundle
    identifier), else the game its bundle identifier names ('shs' or 'cod'). Raises ContentError for anything else."""
    try:
        with ZipFile(path) as package:
            names = package.namelist()
            if HD_APP_EXECUTABLE in names:
                return 'hd'
            plists = [name for name in names if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', name)]
            if len(plists) != 1:
                raise ContentError(f'{Path(path).name} is not an iOS app (one Payload app with an Info.plist)')
            info = plistlib.loads(_zip_read(package, plists[0]))
    except (BadZipFile, OSError, ValueError, TypeError, OverflowError, ExpatError) as error:
        raise ContentError(f'{Path(path).name} is not a readable IPA') from error
    identifier = info.get('CFBundleIdentifier') if isinstance(info, dict) else None
    if isinstance(identifier, str) and re.fullmatch(HD_BUNDLE_PATTERN, identifier, re.IGNORECASE):
        return 'hd'
    return _ipa_game(identifier)


def _inspect_hd_ipa(ipa: ZipFile):
    names = ipa.namelist()
    if len(names) != len(set(names)):
        raise ContentError('HD ipa contains ambiguous duplicate member names')
    actual = digest(_zip_read(ipa, HD_APP_EXECUTABLE))
    if actual != HD_APP_SHA256:
        raise ContentError(f'Unsupported HD ipa executable ({actual}); '
                           'the currently supported build is SHS HD (iPad) 1.4.38')
    return actual


@dataclass(frozen=True)
class _ZippedEpisodeInput:
    package: ZipFile
    member: ZipInfo
    name: str

    def read_bytes(self, *, limit=MAX_PAYLOAD):
        return _zip_read(self.package, self.member, limit=limit)


@dataclass(frozen=True)
class _StagedEpisodeInput:
    path: Path
    name: str

    def read_bytes(self, *, limit=MAX_PAYLOAD):
        with self.path.open('rb') as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ContentError(f'RAR member exceeds supported size: {self.name}')
        return data


def _input_size(item) -> int:
    """An import input's size in bytes: a loose file, a ZIP member or a RAR member staged on disk."""
    if isinstance(item, _ZippedEpisodeInput):
        return item.member.file_size
    return (item.path if isinstance(item, _StagedEpisodeInput) else Path(item)).stat().st_size


def _input_open(item):
    """An import input as a binary stream (a ZIP member decompressed as it is read)."""
    if isinstance(item, _ZippedEpisodeInput):
        return item.package.open(item.member)
    return (item.path if isinstance(item, _StagedEpisodeInput) else Path(item)).open('rb')


@dataclass(frozen=True)
class _LargeInput:
    """An input past MAX_PAYLOAD (an add-on's, MAX_ADDON_BYTES at most): `_install_episodes` streams it to its staging
    folder and hashes it on the way instead of reading it into memory."""
    item: object
    size: int

    def stage(self, folder: Path):
        """Copy it into `folder` as it is read: (the staged path, its SHA-256)."""
        target = folder / f'incoming-{os.getpid()}-{id(self)}.exp'
        free = shutil.disk_usage(folder).free
        # (said before it fills the drive: audit IMP-12. Apple's figure leaves out what the system clears by itself, so there
        # the copy is tried: a full drive ends it with its own message; FXT-3)
        if free < self.size + SPARE_BYTES and sys.platform not in ('ios', 'darwin'):
            raise ContentError(f'An add-on among the files needs about {(self.size + SPARE_BYTES) / 2 ** 30:.1f} GB free on that drive '
                               f'({free / 2 ** 30:.1f} GB is free)')
        hasher, copied = hashlib.sha256(), 0
        try:
            with _input_open(self.item) as source, target.open('wb') as output:
                while chunk := source.read(1024 * 1024):
                    copied += len(chunk)
                    if copied > MAX_ADDON_BYTES:
                        raise ContentError('An add-on exceeds the supported size')
                    hasher.update(chunk)
                    output.write(chunk)
        except (BadZipFile, OSError, EOFError, ZlibError) as error:
            target.unlink(missing_ok=True)
            raise ContentError(f'Cannot read a large EXP: {error}') from error
        except ContentError:
            target.unlink(missing_ok=True)
            raise
        return target, hasher.hexdigest()


def _episode_rar_inputs(path, catalog_name, stack):
    from .episode_catalog import MAX_CATALOG_BYTES
    from .rar import RarReader, RarError
    stage = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='exp-rar-')))
    episodes, sidecars, seen, total = [], [], set(), 0
    try:
        with RarReader(path) as reader:
            for index, member in enumerate(reader):
                if index >= MAX_EPISODE_ZIP_MEMBERS:
                    raise ContentError('Episode RAR contains too many entries')
                if member['size'] < 0:
                    raise ContentError('Episode RAR has an unknown member size')
                normalized = member['name'].replace('\\', '/')
                parts, name = normalized.split('/'), normalized.rsplit('/', 1)[-1]
                is_catalog = name.lower() == catalog_name
                # Solid archives may decode skipped entries to build their
                # dictionary, so bound all declared data, including ignored files
                # (an add-on's large EXP is bounded by MAX_ADDON_BYTES instead).
                large = name.lower().endswith('.exp') and MAX_PAYLOAD < member['size'] <= MAX_ADDON_BYTES
                if not large:
                    total += member['size']
                if total > MAX_EPISODE_ZIP_BYTES:
                    raise ContentError('Episode RAR exceeds the supported total size')
                if (member['mode'] == stat.S_IFDIR or not name or name.startswith('._')
                        or any(part.casefold() == '__macosx' for part in parts)
                        or not (is_catalog or name.lower().endswith('.exp'))):
                    reader.skip()
                    continue
                if ('\0' in normalized or normalized.startswith('/') or '..' in parts
                        or re.match(r'^[A-Za-z]:', normalized)):
                    raise ContentError(f'Invalid episode RAR member path: {member["name"]}')
                normalized = '/'.join(part for part in parts if part not in ('', '.'))
                if member['mode'] not in (0, stat.S_IFREG) or member['link']:
                    raise ContentError(f'Episode RAR member is not a regular file: {name}')
                if normalized in seen:
                    raise ContentError(f'Episode RAR contains duplicate member names: {normalized}')
                seen.add(normalized)
                if member['encrypted']:
                    raise ContentError('Encrypted episode RARs are not supported; extract the EXP files first')
                limit = MAX_CATALOG_BYTES if is_catalog else MAX_ADDON_BYTES
                if member['size'] > limit:
                    raise ContentError(f'RAR member exceeds supported size: {name}')
                destination = stage / str(index)  # Never the archive's pathname.
                with destination.open('wb') as output:
                    reader.copy_to(output, member['size'])
                source = _StagedEpisodeInput(destination, name)
                (sidecars if is_catalog else episodes).append(source)
    except RarError as error:
        raise ContentError(f'Cannot import episode RAR {path.name}: {error}') from error
    if not episodes and not sidecars:
        raise ContentError(f'No EXP episodes or {catalog_name} found in {path.name}')
    return episodes, sidecars


def _episode_zip_inputs(package, catalog_name):
    """Select data members without ever materializing their archive paths."""
    from .episode_catalog import MAX_CATALOG_BYTES
    members = package.infolist()
    if len(members) > MAX_EPISODE_ZIP_MEMBERS:
        raise ContentError('Episode ZIP contains too many entries')
    episodes, sidecars, seen, total, large = [], [], set(), 0, 0
    for member in sorted(members, key=lambda member: member.filename):
        normalized = member.filename.replace('\\', '/')
        parts = normalized.split('/')
        name = parts[-1]
        if (member.is_dir() or not name or name.startswith('._')
                or any(part.casefold() == '__macosx' for part in parts)):
            continue
        is_catalog = name.lower() == catalog_name
        if not is_catalog and not name.lower().endswith('.exp'):
            continue
        if ('\0' in member.orig_filename or normalized.startswith('/') or '..' in parts
                or re.match(r'^[A-Za-z]:', normalized)):
            raise ContentError(f'Invalid episode ZIP member path: {member.filename}')
        normalized = '/'.join(part for part in parts if part not in ('', '.'))
        if stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG):
            raise ContentError(f'Episode ZIP member is not a regular file: {member.filename}')
        if normalized in seen:
            raise ContentError(f'Episode ZIP contains duplicate member names: {normalized}')
        seen.add(normalized)
        limit = MAX_CATALOG_BYTES if is_catalog else MAX_ADDON_BYTES
        if member.file_size > limit:
            raise ContentError(f'ZIP member exceeds supported size: {member.filename}')
        if member.file_size <= MAX_PAYLOAD:
            total += member.file_size
        else:                                           # (streamed: an add-on's)
            large += member.file_size
        if total > MAX_EPISODE_ZIP_BYTES or large > MAX_ZIP_ADDON_BYTES:
            raise ContentError('Episode ZIP exceeds the supported total size')
        source = _ZippedEpisodeInput(package, member, name)
        (sidecars if is_catalog else episodes).append(source)
    if not episodes and not sidecars:
        raise ContentError(f'No EXP episodes or {catalog_name} found in {Path(package.filename).name}')
    return episodes, sidecars



class ReplaceSavedEpisodes(ContentError):
    """shshd-runtime: an import would replace older copies of episodes that have games in progress; it stopped before
    writing anything, for the player to say whether they go (`add_episodes(..., replace_saved=...)`)."""

    def __init__(self, records):
        self.records = list(records)
        names = ', '.join(dict.fromkeys((r.get('titles') or [r['name']])[0] for r in self.records))
        super().__init__(f'Newer versions would replace episodes with saved games: {names}')


class ReplaceAddons(ContentError):
    """shshd-runtime (audit IMP-4): an import would replace add-ons with ones that don't look like newer revisions of them; it
    stopped before writing anything, for the player to say (`add_episodes(..., replace_addons=...)`). `pairs`: [(the held
    record, the new one)]."""

    def __init__(self, pairs):
        self.pairs = list(pairs)
        super().__init__('Different add-ons would replace ' + ', '.join(old['title'] for old, _ in self.pairs))


SHRUNK = 4                      # a new add-on under a quarter of the one it replaces isn't taken for its update unasked


def _same_episode(a, b):
    """shshd-runtime: copies of one episode, for versions (episode_version.py): the same pack, number and release. Every
    Creator story of before v1.3.0 has SHARED_EPISODE's, so of those the title must be the same too: another writer's took
    the place of one with it (owner, 2026-12-29; audit FXD-7)."""
    place = a['pack_id'], a['episode_id']
    if (*place, a.get('variant')) != (b['pack_id'], b['episode_id'], b.get('variant')):
        return False
    return place != SHARED_EPISODE or _plain_title(a) == _plain_title(b)


SHARED_EPISODE = 30000, 1


def _plain_title(record):
    return ' '.join(str((record.get('titles') or [''])[0]).split()).casefold()


def _finished_save(path):
    """shshd-runtime: a save made at its episode's end (has_saved_game); False for one that can't be read."""
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return False
        return finished_save(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False


def finished_save(text):
    """shshd-runtime: whether a saved game's text is a save made at its episode's end; False for one that can't be read."""
    try:
        saved = json.loads(text)
        pending = saved.get('pending')
        name = pending.get('name') if isinstance(pending, dict) else None
        scene_loads = saved.get('scene_loads', 0)
        return name == 'episode_exit' or (name == 'finished' and type(scene_loads) is int and scene_loads > 0
                                          or ran_to_its_end(saved))
    except (ValueError, AttributeError):
        return False


def ran_to_its_end(saved):
    """shshd-runtime: whether a save waits at the end of a one-script story that was played (Session.episode_ended): it says so
    (`ended`), or it has a History (a build before `ended`: its Continue opened the dead last scene for good)."""
    pending = saved.get('pending')
    return (isinstance(pending, dict) and pending.get('name') == 'finished'
            and (saved.get('ended') is True or bool(saved.get('history'))))


@contextmanager
def _episode_inputs(paths, *, game):
    """Collect EXPs and optional native category sidecars as one import batch."""
    from .episode_catalog import EpisodeCatalog, MAX_CATALOG_BYTES, read_options_catalog
    catalog_name = GAMES[game].CATALOG_FILENAME
    store_name = getattr(GAMES[game], 'STORE_FILENAME', None)
    episodes, sidecars, checked, checked_archives = {}, {}, set(), set()
    # Keep archives open only for this batch, including validation and rollback.
    # Each EXP is read on demand, so a collection is not loaded into RAM at once.
    with ExitStack() as stack:
        for candidate in paths:
            path = Path(candidate)
            if path.is_dir():
                candidates = sorted(p for p in path.rglob('*') if p.is_file())
            elif path.is_file() and store_name and path.name.lower() == store_name:
                continue                    # read by _store_listing
            elif path.is_file() and (path.suffix.lower() in ('.exp', '.zip', '.rar') or path.name.lower() == catalog_name):
                candidates = [path]
            elif path.is_file() and game == 'shs' and path.suffix.lower() == '.ipa' and is_hd_ipa(path):
                # shshd-runtime: the HD app joins a library only as it is made (import_game), so say how (the g54 pass,
                # 2026-11-19: Add Episodes showed only the list of what it takes).
                raise ContentError('The SHS HD (iPad) IPA is added with the APK when the library is made. To add it now, '
                                   'back up your progress, delete the library and choose the APK and the HD IPA together '
                                   '(or use Bulk Import), then restore your progress.')
            else:
                raise ContentError(f'Choose an EXP file, episode ZIP/RAR, folder, or {catalog_name}: {path.name}')
            for item in candidates:
                if item.suffix.lower() in ('.zip', '.rar'):
                    key = item.resolve()
                    if key in checked_archives:
                        continue
                    checked_archives.add(key)
                    if item.suffix.lower() == '.rar':
                        zipped, catalogs = _episode_rar_inputs(item, catalog_name, stack)
                    else:
                        try:
                            package = stack.enter_context(ZipFile(item))
                        except (BadZipFile, UnicodeError) as error:
                            raise ContentError(f'Invalid episode ZIP: {item.name}') from error
                        zipped, catalogs = _episode_zip_inputs(package, catalog_name)
                    for entries, sources in ((episodes, zipped), (sidecars, catalogs)):
                        for index, source in enumerate(sources):
                            entries[key, index] = source
                elif item.suffix.lower() == '.exp':
                    episodes[item.resolve()] = item
                    parent = item.parent.resolve()
                    if parent not in checked:
                        checked.add(parent)
                        for sibling in parent.glob('*'):
                            if sibling.is_file() and sibling.name.lower() == catalog_name:
                                sidecars[sibling.resolve()] = sibling
                elif item.name.lower() == catalog_name:
                    sidecars[item.resolve()] = item
        catalog = EpisodeCatalog()
        for path in sidecars.values():
            if isinstance(path, (_ZippedEpisodeInput, _StagedEpisodeInput)):
                data = path.read_bytes(limit=MAX_CATALOG_BYTES)
            else:
                with path.open('rb') as stream:
                    data = stream.read(MAX_CATALOG_BYTES + 1)
            catalog = catalog.merge(read_options_catalog(data, game=game))
        yield list(episodes.values()), catalog


def store_key(game):
    """library.json's key of a game's store listing."""
    return getattr(GAMES[game], 'STORE_KEY', 'store')


def _store_listing(paths, *, game):
    """The kept store listing (JSON bytes) from a game's store file among loose import paths and folders (this fork:
    CoD's `mtxprods`, SHS's `shs_mtxprods`: store_listing.py), or None. Archives are not searched. Two different listings are refused."""
    profile = GAMES[game]
    name = getattr(profile, 'STORE_FILENAME', None)
    if name is None:
        return None
    files = []
    for candidate in paths:
        path = Path(candidate)
        if path.is_dir():
            files += sorted(p for p in path.rglob('*') if p.is_file() and p.name.lower() == name)
        elif path.is_file() and path.name.lower() == name:
            files.append(path)
    listings = {profile.read_store_listing(path.read_bytes()) for path in files}
    if len(listings) > 1:
        raise ContentError(f'More than one different {name} was supplied; keep one')
    return listings.pop() if listings else None


def _apk_music_members(apk: ZipFile, ipa_members):
    """Verify only the known iOS download bank; IPA bytes always win."""
    members = {}
    for resource in GAMES['shs'].DOWNLOADED_MUSIC:
        if resource not in ipa_members:
            name = f'assets/Assets/audio/music/{resource}.mp3'
            _zip_read(apk, name)  # Validate presence, ZIP integrity and size before publishing.
            members[resource] = name
    return members


def write_manifest(target, manifest):
    """A library.json, to a path or an open binary file, forced to disk before it takes the old one's place: a power cut
    just after an import could leave it the right length and empty, and the game could not be opened, imported again or
    deleted (audit WIP-5)."""
    data = (json.dumps(manifest, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    with nullcontext(target) if hasattr(target, 'write') else open(target, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


# The list as it was before the last change to it, or as the app first opened it: opened in its place when a power cut leaves
# library.json unreadable, which no flush can rule out on every drive (audit WIP-5, 2026-12-30).
MANIFEST_COPY = 'library.json.bak'
MANIFEST_LOST = ("This game's list of episodes is damaged, so it can't be opened. Import the game again: your saved games are "
                 'still here and will come back with it.')
MANIFEST_REPAIRED = ('The list of episodes was damaged, so it was put back as it was before its last change. If an episode or add-on '
                     'is missing, add its file again: your saved games are kept.')


def put_manifest(staged, directory):
    """The library's new list (write_manifest's) in place of its own, which is kept as MANIFEST_COPY."""
    directory = Path(directory)
    keep_manifest(directory)
    Path(staged).replace(directory / 'library.json')


def keep_manifest(directory):
    """Keep the library's list as MANIFEST_COPY, if it can be read. A convenience: a full disk stops nothing."""
    staged = Path(directory) / f'.library-{uuid.uuid4().hex}.json'
    try:
        data = json.loads((Path(directory) / 'library.json').read_text(encoding='utf-8'))
        if isinstance(data, dict):
            write_manifest(staged, data)
            staged.replace(Path(directory) / MANIFEST_COPY)
    except (OSError, ValueError) as error:
        logging.warning('No copy of the library\'s list was kept: %s', error)
    finally:
        try:
            staged.unlink(missing_ok=True)
        except OSError:
            pass


def read_manifest(directory, repair=False, repaired=None):
    """The library's list, or MANIFEST_COPY where it is damaged, without the episodes and add-ons whose files are gone since.
    `repair` (the player app's own opening): the damaged one is set aside and the copy put in its place; with no copy
    either, the folder is then one the game can be imported into again (its saves stay). `repaired`: a list told of it."""
    path, copy = Path(directory) / 'library.json', Path(directory) / MANIFEST_COPY
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            if repair and not copy.is_file():
                keep_manifest(directory)            # (a library from before the copies)
            return data
        raise ValueError('not a list')
    except OSError as error:
        raise ContentError(f'Cannot open content library: {error}') from error
    except (ValueError, RecursionError) as error:
        fault = error
    try:
        data = json.loads(copy.read_text(encoding='utf-8'))
        for key in ('episodes', 'addons'):
            if key in data:
                data[key] = [r for r in data[key] if 'file' not in r or (Path(directory) / r['file']).is_file()]
    except (OSError, ValueError, TypeError, RecursionError):
        data = None
    if repair:
        logging.error('library.json is damaged (%s): %s', fault, 'its copy is used' if data else 'it has no copy')
        path.replace(path.with_name(path.name + '.corrupt'))
        if data:
            staged = Path(directory) / f'.library-{uuid.uuid4().hex}.json'
            write_manifest(staged, data)
            staged.replace(path)
            if repaired is not None:
                repaired.append(MANIFEST_REPAIRED)
    if not data:
        raise ContentError(MANIFEST_LOST if repair else f'Cannot open content library: {fault}') from fault
    return data


def has_library(directory):
    """Whether a folder holds a library: its list is there. (A folder alone may be what Delete Library had to leave.)"""
    return (Path(directory) / 'library.json').is_file()


def _join_leftovers(staged, destination):
    """A finished import into the folder a deleted library left behind, whatever is still in it (a Mac's .DS_Store, a file
    that was in use): each file in its place, library.json last, so that one cut short leaves no library either."""
    for path in sorted((p for p in staged.rglob('*') if p.is_file()), key=lambda p: p == staged / 'library.json'):
        target = destination / path.relative_to(staged)
        target.parent.mkdir(parents=True, exist_ok=True)
        patiently(lambda: path.replace(target))
    (destination / MANIFEST_COPY).unlink(missing_ok=True)       # (the library's that was: this one's is kept as it opens)


def import_game(apk_path: Path, episode_paths: list[Path], destination: Path, hd_ipa_path: Path | None = None, *,
                music_apk: Path | None = None, game: str | None = None, progress=None, leftovers=False) -> dict:
    """Create a relocatable library atomically; keep original inputs untouched.

    A failed import leaves no partly usable library. Additional episodes are
    optional because the supplied APK or IPA includes playable episode data.
    The historical ``apk_path`` argument also accepts the supported iOS IPA.
    ``hd_ipa_path`` is the optional SHS HD (iPad) bundle, accepted only alongside
    an SHS APK: it unlocks HD-native art (see HD_ASSET_MAP) but nothing requires it.
    ``progress`` (a line of text, from the worker) is told how far it has got.
    """
    report = progress or (lambda text: None)
    apk_path, destination = Path(apk_path), Path(destination)
    hd_ipa_path = Path(hd_ipa_path) if hd_ipa_path is not None else None
    if (hd_ipa_path is None and music_apk is not None and apk_path.suffix.lower() == '.ipa'
            and is_hd_ipa(apk_path)):
        # One IPA plus one APK reads as an IPA library with a music APK; the HD (iPad) app instead
        # supplements that APK (see _inspect_ipa), so swap the roles.
        apk_path, hd_ipa_path, music_apk = Path(music_apk), apk_path, None
    kind = apk_path.suffix.lower().lstrip('.')
    if kind not in ('apk', 'ipa'):
        raise ContentError('Choose an SHS Android 1.0.9 APK, SHS IPA or Cause of Death IPA')
    if game is not None:
        GAMES[game]
    if music_apk is not None and kind != 'ipa':
        raise ContentError('An optional music APK can only supplement an SHS IPA library')
    if hd_ipa_path is not None and kind != 'apk':
        raise ContentError('The SHS HD (iPad) IPA can only supplement an SHS Android APK library')
    # (`leftovers`: a folder of the app's own that a deleted library left something in is imported into. Audit WIP-12.)
    if has_library(destination) or destination.exists() and not (leftovers and destination.is_dir()):
        raise ContentError(f'Library already exists: {destination}; choose a new directory')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.exp-import-', dir=destination.parent) as temporary:
        staged = Path(temporary) / 'library'
        (staged / 'content').mkdir(parents=True)
        # Validate the private copy, so source changes during import cannot
        # leave a manifest describing different bytes from those we retain.
        copied_apk = staged / 'content' / ('input.' + kind)
        report('copying the game')
        shutil.copyfile(apk_path, copied_apk)
        apk_hash = file_digest(copied_apk)
        final_apk = copied_apk.with_name(apk_hash + '.' + kind)
        copied_apk.rename(final_apk)
        hd_ipa_manifest = final_ipa = None
        if hd_ipa_path is not None:
            copied_ipa = staged / 'content' / 'input.ipa'
            report('copying the HD app')
            shutil.copyfile(hd_ipa_path, copied_ipa)
            ipa_hash = file_digest(copied_ipa)
            final_ipa = copied_ipa.with_name(ipa_hash + '.ipa')
            copied_ipa.rename(final_ipa)
            try:
                with ZipFile(final_ipa) as ipa:
                    executable_hash = _inspect_hd_ipa(ipa)
            except BadZipFile as error:
                raise ContentError('The supplied HD ipa is not a valid ZIP archive') from error
            hd_ipa_manifest = dict(file=f'content/{ipa_hash}.ipa', sha256=ipa_hash,
                                   executable_sha256=executable_hash)
        records = {}

        def episode_record(data, name, location):
            archive = ExpArchive(data)
            meta = archive.metadata()
            programs = archive.programs()
            if not programs:
                raise ContentError(f'No KiWi scripts in {name}')
            sha = digest(data)
            if sha not in records:
                records[sha] = dict(id=sha, sha256=sha, name=name,
                                    pack_id=meta.pack_id, episode_id=meta.episode_id,
                                    titles=list(meta.titles), scripts=sorted(programs), **location,
                                    **episode_index_fields(archive, programs))
                records[sha].update(legacy_fields(records[sha]['titles'], source_game, meta.episode_id))
            else:
                records[sha] = _with_episode_alias(records[sha], name)
            return sha

        report('reading the game')
        try:
            with ZipFile(final_apk) as apk:
                if kind == 'ipa':
                    root, app_info, profile = _inspect_ipa(apk)
                    source_game = _ipa_game(app_info['CFBundleIdentifier'])
                    assets = root + 'res_generated/'
                else:
                    native_hash = _inspect_apk(apk)
                    source_game = 'shs'
                    profile = PROFILE
                    root = assets = 'assets/Assets/'
                if game is not None and source_game != game:
                    raise ContentError(f'This package belongs to {GAMES[source_game].TITLE}; '
                                       f'choose assets for {GAMES[game].TITLE}')
                if music_apk is not None and source_game != 'shs':
                    raise ContentError('SHS APK music can only supplement an SHS IPA')
                with (ZipFile(final_ipa) if final_ipa is not None else nullcontext()) as hd_zip:
                    built_in = GAMES[source_game].extract_builtin(
                        apk, assets, ios=kind == 'ipa', **({} if hd_zip is None else dict(hd_ipa=hd_zip)))
                if built_in is not None:
                    data, name, tag = built_in
                    sha = digest(data)
                    location = dict(file=f'content/{sha}.exp', **tag)
                    episode_record(data, name, location)
                    (staged / location['file']).write_bytes(data)
                for name in sorted(apk.namelist()):
                    rest = name.removeprefix(root)
                    if name.startswith(root) and '/' not in rest and rest.lower().endswith('.exp'):
                        episode_record(_zip_read(apk, name), rest, {kind + '_member': name})
        except BadZipFile as error:
            raise ContentError(f'The supplied {kind.upper()} is not a valid ZIP archive') from error
        held_addons = []                # shshd-runtime: add-ons among the files, added once the library exists (below)
        with _episode_inputs(episode_paths, game=source_game) as (external, catalog):
            external = list(external)
            for index, path in enumerate(external):
                report(f'episode {index + 1} of {len(external)}')
                size = _input_size(path)
                if size > MAX_ADDON_BYTES:
                    raise ContentError(f'{path.name} exceeds the supported size')
                # An add-on is streamed in below, never held here: past MAX_PAYLOAD nothing else may be, and
                # _install_episodes refuses it if it isn't one.
                data = None if size > MAX_PAYLOAD else path.read_bytes()
                declared = None if data is None else addon_record(ExpArchive(data))
                if data is None or declared is not None and declared[0] == 'provides':
                    held_addons.append((_LargeInput(path, size), path.name, {}))
                    continue
                sha = digest(data)
                episode_record(data, path.name, dict(file=f'content/{sha}.exp'))
                if 'file' in records[sha]:
                    (staged / records[sha]['file']).write_bytes(data)
            if not records:
                raise ContentError('No episodes found; supply episode EXP files')
            store = _store_listing(episode_paths, game=source_game)
            manifest = dict(format='exp-content-library', version=1, game=source_game, profile=profile,
                            episodes=list(records.values()))
            manifest[kind] = dict(file=f'content/{apk_hash}.{kind}', sha256=apk_hash,
                                  **(dict(app=app_info) if kind == 'ipa' else dict(native_sha256=native_hash)))
            if hd_ipa_manifest is not None:
                manifest['hd_ipa'] = hd_ipa_manifest
            if catalog.entries:
                manifest['episode_catalog'] = catalog.to_data()
            if store is not None:
                sha = digest(store)
                (staged / 'content' / f'{sha}.json').write_bytes(store)
                manifest[store_key(source_game)] = dict(file=f'content/{sha}.json', sha256=sha)
            write_manifest(staged / 'library.json', manifest)
            if music_apk is not None:
                with ContentLibrary(staged) as library:
                    library.add_music_apk(music_apk)
                    manifest = library.manifest
            if held_addons:
                # An add-on among the first files (Bulk Import's cod_episodes holding CoD's `chslim`, the g54 pass 2026-11-19:
                # the whole CoD import failed on it) goes in as Add Episodes adds one.
                with ContentLibrary(staged) as library:
                    library._install_episodes(iter(held_addons))
                    manifest = library.manifest
        if destination.exists():
            _join_leftovers(staged, destination)
        else:
            staged.rename(destination)
    return manifest


class PackageReads:
    """shshd-runtime: what was unzipped from a library's game packages, the most recently used `limit` bytes of it. Kept
    without a limit, a long sitting held everything it had shown or played, up to the packages' own size (about 140 MB for
    SHS with HD). What is asked every frame stays."""
    LIMIT = 32 * 1024 * 1024

    def __init__(self, limit=LIMIT):
        self.limit, self.held = limit, 0
        self._data, self._lock = OrderedDict(), threading.Lock()

    def get(self, key, read):
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                return self._data[key]
        data = read()                               # (outside the lock: the slow part)
        with self._lock:
            if key in self._data:                   # (another thread read it meanwhile)
                return self._data[key]
            self._data[key] = data
            self.held += len(data)
            while self.held > self.limit and len(self._data) > 1:
                self.held -= len(self._data.popitem(last=False)[1])
        return data

    def clear(self):
        with self._lock:
            self._data.clear()
            self.held = 0


class ContentLibrary:
    def __init__(self, directory: Path, *, remember_checks=False):
        self.directory = Path(directory)
        # Whether opening it may write CONTENT_CHECKS: the player app's own openings pass True; the Creator, tools and
        # tests read a library without writing to it (test_creator_libraries), checking within each opening.
        self.remember_checks = remember_checks
        # The other games' libraries' add-ons, read only (neighbour_addons; CROSS_GAME_SKINS_PLAN.md): the app sets them
        # on the library it opens (Application.open_library); none for any other opening.
        self.neighbours = ()
        repaired = []
        try:
            self.manifest = read_manifest(self.directory, repair=remember_checks, repaired=repaired)
        except OSError as error:
            raise ContentError(f'Cannot open content library: {error}') from error
        self.repaired = repaired[0] if repaired else None       # (what the app says of it: audit FXE-4)
        m = self.manifest
        if not isinstance(m, dict) or m.get('profile') not in PROFILES:
            raise ContentError('Unsupported content library format or game profile')
        self.profile = self.recorded_profile = m['profile']
        self.game_id, self.kind = PROFILES[self.profile]
        legacy = m.get('format') == 'shs-content-library'
        if legacy:
            valid = (m.get('version'), self.profile) in ((1, PROFILE), (2, IOS_PROFILE), (3, IOS_PROFILE))
        else:
            valid = (m.get('format') == 'exp-content-library' and m.get('version') == 1
                     and m.get('game') == self.game_id)
        if not valid or ('game' in m and m['game'] != self.game_id):
            raise ContentError('Unsupported content library format or conflicting game identity')
        self.game_title = GAMES[self.game_id].TITLE
        member_key = self.kind + '_member'
        if (not isinstance(m.get(self.kind), dict) or ('apk' in m and 'ipa' in m)
                or (legacy and ('music_apk' in m) != (m['version'] == 3))
                or ('music_apk' in m and (self.game_id, self.kind) != ('shs', 'ipa'))
                or ('music_apk' in m and not isinstance(m['music_apk'], dict))
                or not isinstance(m.get('episodes'), list) or not m['episodes']):
            raise ContentError('Invalid content library manifest')
        if 'hd_ipa' in m and ((self.game_id, self.kind) != ('shs', 'apk') or not isinstance(m['hd_ipa'], dict)
                              or not isinstance(m['hd_ipa'].get('sha256'), str)
                              or not re.fullmatch('[0-9a-f]{64}', m['hd_ipa']['sha256'])
                              or not isinstance(m['hd_ipa'].get('executable_sha256'), str)):
            raise ContentError('Invalid content library manifest')
        # Cause of Death may name the SHS HD bundle as a presentation-only art source (cod/hd_art.py); it never becomes
        # `hd_ipa`, so none of SHS HD's screens, strings or scripts apply to CoD.
        if 'shs_hd_art' in m and (self.game_id != 'cod' or not isinstance(m['shs_hd_art'], dict)
                                  or not isinstance(m['shs_hd_art'].get('sha256'), str)
                                  or not re.fullmatch('[0-9a-f]{64}', m['shs_hd_art']['sha256'])
                                  or not isinstance(m['shs_hd_art'].get('executable_sha256'), str)):
            raise ContentError('Invalid content library manifest')
        seen = set()
        for record in m['episodes']:
            if (not isinstance(record, dict) or not isinstance(record.get('sha256'), str)
                    or not re.fullmatch('[0-9a-f]{64}', record['sha256'])
                    or record.get('id') != record['sha256'] or record['id'] in seen
                    or not isinstance(record.get('name'), str)
                    or not isinstance(record.get('titles'), list) or len(record['titles']) != 5
                    or not all(isinstance(title, str) for title in record['titles'])
                    or any(type(record.get(key)) is not int or not 0 <= record[key] <= 65535
                           for key in ('pack_id', 'episode_id'))
                    or sum(key in record for key in ('file', 'apk_member', 'ipa_member')) != 1
                    or record.get('file', f"content/{record['sha256']}.exp") != f"content/{record['sha256']}.exp"
                    or ('ipa_member' if self.kind == 'apk' else 'apk_member') in record
                    or ('builtin' in record and (record['builtin'] != GAMES[self.game_id].BUILTIN or 'file' not in record))
                    or not isinstance(record.get('legacy', ''), str) or not isinstance(record.get('category', ''), str)
                    or not isinstance(record.get('series', ''), str)
                    or type(record.get('order', 0)) not in (int, float)
                    or not isinstance(record.get('aliases', []), list)
                    or not all(isinstance(alias, str) for alias in record.get('aliases', []))
                    or (member_key in record and not isinstance(record[member_key], str))):
                raise ContentError('Invalid episode entry in content library manifest')
            seen.add(record['id'])
        # shshd-runtime: addons (addons.py), shared resource packs episodes declare; listed apart from the episodes, so
        # no picker shows them.
        if not isinstance(m.get('addons', []), list):
            raise ContentError('Invalid addon list in content library manifest')
        for record in m.get('addons', []):
            if (not isinstance(record, dict) or not isinstance(record.get('sha256'), str)
                    or not re.fullmatch('[0-9a-f]{64}', record['sha256']) or record.get('id') != record['sha256']
                    or record['id'] in seen or record.get('file') != f"content/{record['sha256']}.exp"
                    or not isinstance(record.get('name'), str) or not isinstance(record.get('title'), str)
                    or not isinstance(record.get('addon'), str) or not ADDON_IDENTIFIER.fullmatch(record['addon'])
                    or type(record.get('revision')) is not int or not 1 <= record['revision'] <= 65535
                    or sum(1 for other in m['addons'] if other.get('addon') == record['addon']) != 1
                    or not isinstance(record.get('supersedes', {}), dict)):
                raise ContentError('Invalid addon entry in content library manifest')
            seen.add(record['id'])
        self.addons = m.get('addons', [])
        from .addon_features import activate
        activate(self)                      # its add-ons' manifests take part in the game's tables (addon_features)
        self._addon_archives = {}
        self._episode_requires = {}     # an episode's sha -> the addons it declares (episode_requires)
        self._episode_presentation = {}     # an episode's sha -> its presentation record (episode_presentation)
        self._addon_indexes = {}            # an addon's id -> its file's index (addon_has)
        from .episode_catalog import EpisodeCatalog
        self.catalog = EpisodeCatalog.from_data(m.get('episode_catalog', []))
        self.store_key = store_key(self.game_id)
        listing = m.get(self.store_key)
        if self.store_key in m and (getattr(GAMES[self.game_id], 'STORE_FILENAME', None) is None
                                    or not isinstance(listing, dict) or not isinstance(listing.get('sha256'), str)
                                    or listing.get('file') != f"content/{listing['sha256']}.json"
                                    or not re.fullmatch('[0-9a-f]{64}', listing['sha256'])):
            raise ContentError('Invalid store listing in the content library manifest')
        self._store = None
        path = self._content_file(m[self.kind], '.' + self.kind)
        try:
            self.package = ZipFile(path)
            # Retain the existing APK API for clients and old test fixtures.
            self.apk = self.package
            if self.kind == 'ipa':
                self.app_root, self.app_info, profile = _inspected_ipa(path, self.package)
                if _ipa_game(self.app_info['CFBundleIdentifier']) != self.game_id:
                    raise ContentError('IPA game does not match the library profile')
                if profile != self.profile:
                    # shshd-runtime 1.0.x recorded every CoD library under the paid layout, the free editions' too
                    # (assets.logical_members reads members by content), so such a library opens under the layout
                    # its IPA actually has. library.json is left as it is.
                    legacy = (self.game_id == 'cod' and self.profile == GAMES['cod'].PAID_PROFILE
                              and profile != self.profile)
                    if not legacy:
                        raise ContentError('IPA asset layout does not match the library profile')
                    self.profile = profile
                self.asset_root = self.app_root + 'res_generated/'
            else:
                native_hash = _kept_inspection('apk', path, lambda: _inspect_apk(self.package))
                self.app_root = self.asset_root = 'assets/Assets/'
            if self.kind == 'apk' and native_hash != m[self.kind].get('native_sha256'):
                raise ContentError('Native profile hash does not match the library manifest')
            for record in m['episodes']:
                if member_key in record:
                    member = record[member_key]
                    relative = member.removeprefix(self.app_root)
                    if (not member.startswith(self.app_root) or '/' in relative
                            or not relative.lower().endswith('.exp')):
                        raise ContentError('Invalid bundled episode path')
        except (BadZipFile, ContentError) as error:
            if hasattr(self, 'apk'):
                self.apk.close()
            raise ContentError(f'Invalid imported {self.kind.upper()}: {error}') from error
        self.episodes = m['episodes']
        self.base_members = _resource_members(self.apk.namelist(), self.asset_root, self.game_id)
        self._package_reads = PackageReads()
        for name in self.apk.namelist() if self.kind == 'apk' else ():
            if re.fullmatch(r'assets/Assets/audio/(music/[1-9][0-9]*\.mp3|sfx/[1-9][0-9]*\.wav)', name):
                stem = Path(name).stem
                self.base_members.setdefault(int(stem), name)
        # FUN_0004b4fc appends .mp3 to these six resource names. The suffix
        # does not identify an audio stream: resource 16 is an image pack.
        for resource_id in (16, 290, 446, 496, 499, 502) if self.kind == 'apk' else ():
            name = f'assets/Assets/{resource_id}.mp3'
            if name in self.apk.namelist():
                self.base_members[resource_id] = name
        self.music_apk, self.music_members = None, {}
        if 'music_apk' in m:
            try:
                music_path = self._content_file(m['music_apk'], '.apk')
                self.music_apk = ZipFile(music_path)
                if _kept_inspection('apk', music_path, lambda: _inspect_apk(self.music_apk)) \
                        != m['music_apk'].get('native_sha256'):
                    raise ContentError('Music APK native profile does not match the library manifest')
                self.music_members = _apk_music_members(self.music_apk, self.base_members)
            except (BadZipFile, ContentError, OSError) as error:
                self.close()
                raise ContentError(f'Invalid imported music APK: {error}') from error
        # Higher-density art for standard episodes (hd_twins.py): 'off', 'twins' or 'fill'. 'fill' is the only
        # mode a player reaches through the app itself (there is no in-game toggle for this); 'off'/'twins'
        # stay reachable only through SHS_HD_ART or a hand-edited player.json, for this project's own testing.
        self.hd_art_mode = os.environ.get('SHS_HD_ART', 'fill')
        # shshd-runtime: translated New Rules episodes carry two portrait sets; True shows the X1i jar's redrawn,
        # higher-resolution ones (the game profile's TRANSLATED_PORTRAIT_ART), False New Rules' WinMo ones.
        self.hires_portraits = True
        self.ms3_characters = False     # translated X360 episodes: the April build's looks (MS3_CHARACTER_ART)
        self.java_look = False          # translated BREW episodes: the Java '08 demo's look (JAVA_LOOK_ART)
        self.brew_08_backgrounds = False    # '07-badged BREW episodes: '08's shared locations (BREW_08_BACKGROUNDS)
        self.ch_portraits = True        # CoD with its portrait addon (PORTRAIT_ADDON): Claire Hart's sharper originals
        self.hollywood_art = True       # the BREW Surviving Hollywood Preview with `shshw`: the demo's own art (OPTIONAL_ART)
        self.dsi_backgrounds = False    # with `shsdsi`: the DSiWare game's two screens for the backgrounds (dsi.py)
        self.dsi_pixels = 'sharp'       # ...enlarged 'sharp' (nearest neighbour) or 'smooth'
        self.dsi_language = 'off'       # ...and its stories' lines in 'fr', 'it', 'de' or 'es' (HD only), or 'off'
        self.shs11_language = 'off'     # "'11 Language": SHS '11's episodes in their own Italian ('it'; HD only)
        self.story_language = 'off'     # "Story Language": Creator episodes in another of their languages (HD only)
        # SD Portraits (Extras; owner, 2026-11-25): 'off'; 'all', every portrait in its standard original; 'redesigns',
        # only the pairs the HD release redesigned (hd_twins.SdPortraits).
        self.sd_portraits = 'off'
        self.sd_tints = False           # SD Background Tints (Extras, with the SD add-on): EpisodeResources._sd_tint
        self.restore_sd_scenes = True   # Restore SD Scenes (Reading; story_corrections.SD_SCENES): EpisodeResources._sd_scene
        self.story_corrections = True   # Story Corrections' flipped portraits (story_corrections.FLIPPED_PORTRAITS): ._facing
        self._portrait_addon_map = None, None
        self._twins = None
        self._sd_portraits = None
        self.hd_ipa, self.hd_members = None, {}
        if 'hd_ipa' in m:
            try:
                hd_path = self._content_file(m['hd_ipa'], '.ipa')
                self.hd_ipa = ZipFile(hd_path)
                if _kept_inspection('hd', hd_path, lambda: _inspect_hd_ipa(self.hd_ipa)) \
                        != m['hd_ipa'].get('executable_sha256'):
                    raise ContentError('HD executable hash does not match the library manifest')
            except (BadZipFile, ContentError) as error:
                self.close()
                raise ContentError(f'Invalid imported HD ipa: {error}') from error
            for name in self.hd_ipa.namelist():
                relative = name.removeprefix(HD_RESOURCE_PREFIX)
                if name.startswith(HD_RESOURCE_PREFIX) and re.fullmatch(r'(0|[1-9][0-9]*)', relative):
                    self.hd_members[int(relative)] = name
        self.shs_hd_art, self.shs_hd_members = None, {}
        if 'shs_hd_art' in m:
            self._open_shs_hd_art(m['shs_hd_art'])

    def _open_shs_hd_art(self, record):
        try:
            art_path = self._content_file(record, '.ipa')
            art = ZipFile(art_path)
            if _kept_inspection('hd', art_path, lambda: _inspect_hd_ipa(art)) != record.get('executable_sha256'):
                art.close()
                raise ContentError('HD executable hash does not match the library manifest')
        except (BadZipFile, ContentError) as error:
            self.close()
            raise ContentError(f'Invalid imported SHS HD art source: {error}') from error
        self.shs_hd_art = art
        self.shs_hd_members = {int(name.removeprefix(HD_RESOURCE_PREFIX)): name for name in art.namelist()
                               if name.startswith(HD_RESOURCE_PREFIX)
                               and re.fullmatch(r'(0|[1-9][0-9]*)', name.removeprefix(HD_RESOURCE_PREFIX))}

    def shs_hd_resource(self, resource_id):
        """A resource of the SHS HD bundle linked to a CoD library as an art source, or None."""
        if resource_id not in self.shs_hd_members:
            return None
        return self._package_reads.get(('shs_hd', resource_id), lambda: _zip_read(self.shs_hd_art,
                                                                                  self.shs_hd_members[resource_id]))

    def cod_hd_common(self) -> bytes | None:
        """CoD's common frames at HD density (cod/hd_art.COMMON_FRAMES): SHS HD's pack 155 with those frames in
        CoD's look. None unless this is a CoD library with the SHS HD art source linked. Deliberately not served as
        hd_asset(155), which would switch on SHS HD's own screens and behaviour."""
        if self.game_id != 'cod' or self.shs_hd_art is None:
            return None
        hd = self.shs_hd_resource(155)
        if hd is None:
            return None
        return self._derived(*self._cod_hd_job('common', 126, hd))

    def _cod_hd_job(self, kind, cod_id, hd):
        """(kind, inputs, compute) of one derived CoD HD pack: CoD's own pack `cod_id` and SHS HD's `hd`, read now."""
        from .cod.hd_art import derived_common, derived_pack
        cod = self.android_asset(cod_id)
        derive = derived_common if kind == 'common' else derived_pack
        return kind, (cod, hd), lambda: derive(cod, hd)

    def cod_hd_jobs(self):
        """shshd-runtime: every derived CoD HD pack as (kind, inputs, compute), its inputs read now, so a thread can make
        them while the launch screens show (application_cod.warm_hd_art) through `_derived`."""
        if self.game_id != 'cod' or self.shs_hd_art is None:
            return []
        from .cod.hd_art import SKIN_PACKS
        jobs = []
        hd = self.shs_hd_resource(155)
        if hd is not None:
            jobs.append(self._cod_hd_job('common', 126, hd))
        for resource_id, hd_id in SKIN_PACKS.items():
            hd = self.shs_hd_resource(hd_id)
            if hd is not None:
                jobs.append(self._cod_hd_job(f'skin{resource_id}', resource_id, hd))
        return jobs

    DERIVED = 'derived'

    def _derived(self, kind, inputs, compute):
        """shshd-runtime: art derived from the library's own files (Cause of Death's HD skins from SHS HD's, cod/hd_art.py),
        made once and kept in the library's `derived` folder by a hash of its inputs and the method's version. Made in pure
        Python, a choice's skin held a CoD story's first choice 1.9 s at every start (the Claire Hart skip prompt, 2026-11-21).
        A library opened without writing (the Creator's) makes it and keeps it in memory only."""
        from .cod.hd_art import DERIVE_VERSION
        digest_ = hashlib.sha256(f'{kind}:{DERIVE_VERSION}'.encode())
        for part in inputs:
            digest_.update(hashlib.sha256(part).digest())
        key = digest_.hexdigest()[:40]
        held = self.__dict__.setdefault('_derived_art', {})
        if key in held:
            return held[key]
        path = self.directory / self.DERIVED / f'{kind}-{key}.bin'
        try:
            data = path.read_bytes()
        except OSError:
            data = compute()
            if self.remember_checks:
                try:
                    path.parent.mkdir(exist_ok=True)
                    staged = path.with_name(f'{path.name}.{threading.get_ident()}.part')   # (the warm-up thread's too)
                    staged.write_bytes(data)
                    staged.replace(path)
                except OSError as error:
                    logging.warning('Derived art not kept: %s', error)
        held[key] = data
        return data

    def add_shs_hd_art(self, source: Path) -> bool:
        """Link the SHS HD (iPad) IPA to a CoD library as its HD art source, transactionally (cod/hd_art.py)."""
        source = Path(source)
        if self.game_id != 'cod':
            raise ContentError('Only a Cause of Death library takes the SHS HD IPA as an art source')
        with tempfile.TemporaryDirectory(prefix='.exp-import-', dir=self.directory) as temporary:
            copied = Path(temporary) / 'shs-hd.ipa'
            shutil.copyfile(source, copied)
            sha = file_digest(copied)
            try:
                with ZipFile(copied) as ipa:
                    executable = _inspect_hd_ipa(ipa)
            except BadZipFile as error:
                raise ContentError('The supplied SHS HD IPA is not a valid ZIP archive') from error
            record = dict(file=f'content/{sha}.ipa', sha256=sha, executable_sha256=executable)
            current = json.loads((self.directory / 'library.json').read_text(encoding='utf-8'))
            if current != self.manifest:
                raise ContentError('The library changed during import; reopen it and try again')
            if self.manifest.get('shs_hd_art') == record:
                return False
            updated = dict(self.manifest, shs_hd_art=record)
            manifest_path = Path(temporary) / 'library.json'
            write_manifest(manifest_path, updated)
            copied.replace(self.directory / record['file'])
            put_manifest(manifest_path, self.directory)
        if self.shs_hd_art is not None:
            self.shs_hd_art.close()
        self.manifest = updated
        self._open_shs_hd_art(record)
        return True

    def twin_store(self):
        """The library's HD twin store (empty until `tools/build_hd_twins.py` fills it)."""
        if self._twins is None:
            from .hd_twins import TwinStore
            self._twins = TwinStore(self.directory)
        return self._twins

    def sd_portraits_store(self):
        """The library's SD Portraits store (hd_twins.SdPortraits; built with the twin store)."""
        if self.__dict__.get('_sd_portraits') is None:
            from .hd_twins import SdPortraits
            self._sd_portraits = SdPortraits(self.directory)
        return self._sd_portraits

    def hd_app_version(self) -> str | None:
        """The HD bundle's `CFBundleVersion` (SHSEngine::getAppVersionString), or None without one."""
        if self.hd_ipa is None:
            return None
        for name in self.hd_ipa.namelist():
            if name.startswith('Payload/') and name.endswith('.app/Info.plist') and name.count('/') == 2:
                try:
                    return str(plistlib.loads(self.hd_ipa.read(name)).get('CFBundleVersion', ''))
                except (plistlib.InvalidFileException, ValueError):
                    return None
        return None

    def app_icon(self):
        if self.kind == 'ipa':
            try:
                info = plistlib.loads(_zip_read(self.package, self.app_root + 'Info.plist'))
            except (ContentError, ValueError, TypeError, OverflowError, ExpatError):
                return None
            listed = [info.get('CFBundleIconFile'), *info.get('CFBundleIconFiles', ())]
            for icons in (info.get('CFBundleIcons'), info.get('CFBundleIcons~ipad')):
                if isinstance(icons, dict) and isinstance(icons.get('CFBundlePrimaryIcon'), dict):
                    listed += icons['CFBundlePrimaryIcon'].get('CFBundleIconFiles', ())
            stems = {name.removesuffix('.png') for name in listed if isinstance(name, str) and name}
            wanted = {self.app_root + stem + suffix for stem in stems for suffix in ('.png', '@2x.png')}
            members = [name for name in self.package.namelist() if name in wanted]
        else:
            members = [name for name in self.package.namelist()
                       if re.fullmatch(r'res/drawable[a-z-]*/icon\.png', name)]
        from .cgbi import CgBIError, decode
        best = None
        for name in sorted(members):
            try:
                image = decode(_zip_read(self.package, name))
            except (CgBIError, ContentError):
                continue
            if best is None or image.width * image.height > best.width * best.height:
                best = image
        return best

    def hd_asset(self, resource_id: int) -> bytes | None:
        """The verified HD-native equivalent of a low-id asset, if an HD app
        bundle was imported. Two disjoint cases: HD_ASSET_MAP is a small,
        individually-verified table for chrome ids below the shared-content
        range (renumbered or reformatted on HD, so never trusted by number
        alone); ids inside HD_SHARED_CONTENT_RANGE are per-scene content
        that ships at the same id on both platforms, trusted directly. See
        the comments on both constants. None otherwise -- always optional;
        callers must keep working from the base package alone.
        """
        if self.game_id == 'cod':
            # Only CoD's own verified map, from the SHS HD art source (cod/hd_art.py); nothing by number alone.
            if self.shs_hd_art is None:
                return None
            from .cod.hd_art import IDENTICAL, SKIN_PACKS
            if resource_id in SKIN_PACKS:
                hd = self.shs_hd_resource(SKIN_PACKS[resource_id])
                return None if hd is None else self._derived(*self._cod_hd_job(f'skin{resource_id}', resource_id, hd))
            if resource_id in IDENTICAL:
                return self.shs_hd_resource(IDENTICAL[resource_id])
            return None
        if resource_id in HD_SHARED_CONTENT_RANGE:
            hd_id = resource_id
        else:
            hd_id = HD_ASSET_MAP.get(resource_id)
        if hd_id is None or hd_id not in self.hd_members:
            return None
        return self._cached_hd_read(hd_id)

    def hd_raw_resource(self, resource_id: int) -> bytes | None:
        """An HD app bundle resource by its exact id, with no Android
        counterpart implied -- e.g. the embedded TrueType fonts (568 is
        Pajama Hip). None when no HD bundle was imported or it lacks the id."""
        if resource_id not in self.hd_members:
            return None
        return self._cached_hd_read(resource_id)

    def _cached_hd_read(self, hd_id: int) -> bytes:
        """`hd_id`'s bytes from the HD ipa, decompressed once and kept while in use (PackageReads): the ipa's
        own content never changes mid-session, but callers that only check a resource's presence (an
        `available()` gate re-evaluated every frame, e.g. `HdFootballRenderer.available()`) would otherwise
        re-read and re-`zlib`-decompress it from the zip archive on every single call."""
        return self._package_reads.get(('hd', hd_id), lambda: _zip_read(self.hd_ipa, self.hd_members[hd_id]))

    def _content_path(self, record: dict, suffix: str) -> Path:
        """shshd-runtime: an imported file's path, its name checked but not its bytes (`_content_file` hashes the whole file),
        for reading a small part of it: an episode's presentation record, an addon's index or one resource. What it opens is
        verified then, as ever."""
        sha = record.get('sha256')
        if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha) or record.get('file') != f'content/{sha}{suffix}':
            raise ContentError('Invalid content path in library')
        return self.directory / record['file']

    def _content_file(self, record: dict, suffix: str) -> Path:
        sha = record.get('sha256')
        if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha):
            raise ContentError('Invalid content hash in library')
        expected = f'content/{sha}{suffix}'
        if record.get('file') != expected:
            raise ContentError('Invalid content path in library')
        path = self.directory / expected
        self._check_content_file(record, path, f'Imported content changed: {path.name}')
        return path

    def select(self, selector: str) -> dict:
        if len(selector) == 64:
            # A whole ID (IDs are content hashes): the menus look up every episode's saves this way each time they
            # refresh, so the full scan below (prefixes, names, titles, aliases) is kept for other selectors.
            exact = next((e for e in self.episodes if e['id'] == selector), None)
            if exact is not None:
                return exact
        matches = [e for e in self.episodes if e['id'].startswith(selector)
                   or e['name'] == selector or (selector.strip() and selector in e['titles'])
                   or selector.casefold() in [alias.casefold() for alias in e.get('aliases', [])]]
        if len(matches) != 1:
            raise ContentError(f'Episode selector {selector!r} matched {len(matches)} episodes; use a unique ID from list')
        return matches[0]

    def open_episode(self, selector: str):
        record = self.select(selector)
        return EpisodeResources(self, record, ExpArchive(self.episode_bytes(record)))

    def portrait_addon_map(self, addon):
        """The map in the game's portrait addon (`addon`: the profile's PORTRAIT_ADDON), read once per file."""
        record, archive = self.addon(addon[0])
        if self._portrait_addon_map[0] != record['id']:
            self._portrait_addon_map = record['id'], json.loads(archive.read(addon[1]))
        return self._portrait_addon_map[1]

    def addon_has(self, addon_id: str, resource_id: int) -> bool:
        """shshd-runtime: whether the imported addon `addon_id` holds a resource, from its file's index alone: `addon` reads and
        hashes the whole file first (Options' Title Screen Music asks about four addons)."""
        from .exp import file_index
        record = next((a for a in self.addons if a['addon'] == addon_id), None)
        if record is None:
            return False
        if record['id'] in self._addon_archives:
            return resource_id in self._addon_archives[record['id']].entries
        try:
            index = self._addon_indexes.get(record['id'])
            if index is None:
                # (read once: setdefault(key, file_index(...)) read the index again at every question; g54, 2026-12-10)
                index = self._addon_indexes[record['id']] = file_index(self._content_path(record, '.exp'))
            return resource_id in index
        except (ContentError, OSError):
            return False

    def addon_resource(self, addon_id: str, resource_id: int) -> bytes | None:
        """shshd-runtime: one resource of the imported addon `addon_id` (its index and that record only), or None."""
        from .exp import read_file_resource
        record = next((a for a in self.addons if a['addon'] == addon_id), None)
        if record is None:
            return None
        if record['id'] in self._addon_archives:
            archive = self._addon_archives[record['id']]
            return archive.read(resource_id) if resource_id in archive.entries else None
        try:
            return read_file_resource(self._content_path(record, '.exp'), resource_id)
        except (ContentError, OSError):
            return None

    def addon_json(self, addon_id: str, resource_id: int):
        """shshd-runtime: an addon's JSON resource, parsed once for the library (Claire Hart's rounds spec: 2.4 MB, which the
        engine and the round's renderer each parsed at a case's first round, ~200 ms a parse on the g54, 2026-11-21), or
        None. The parsed value is shared: callers must not change it."""
        record = next((a for a in self.addons if a['addon'] == addon_id), None)
        if record is None:
            return None
        cache = self.__dict__.setdefault('_addon_json', {})
        key = (record['id'], resource_id)
        if key not in cache:
            data = self.addon_resource(addon_id, resource_id)
            try:
                cache[key] = json.loads(data) if data else None
            except (ValueError, UnicodeError) as error:
                raise ContentError(f'{addon_id} resource {resource_id} is not valid JSON: {error}') from error
        return cache[key]

    def menu_skin(self):
        """shshd-runtime (Add-Ons' Story UI set to a skin by name, Claire Hart Classic or Secret in the Shadows; owner,
        2026-11-22 and 2026-11-24): the skin's spec (EpisodeResources.dialogue_skin's) for the screens with no episode, the
        main menu's; else None (Auto and Off leave them CoD's). The same dict while the add-on stays, so what is kept for it
        (desktop_ch_ui.ChUi.of) is kept."""
        entry = skin_entry(self.game_id, getattr(self, 'ch_dialogue', 'auto'), None)
        if entry is None:
            return None
        from .addon_features import skin_source
        other = entry[4] if len(entry) > 4 else None          # (another game's skin: its library's reader holds it)
        try:
            spec = skin_source(self, other).addon_json(entry[0], entry[1])
        except ContentError as error:
            logging.warning('The dialogue skin in %s %s is unreadable: %s', entry[0], entry[1], error)
            return None
        if not isinstance(spec, dict) or spec.get('version') != 1:
            return None
        kept = self.__dict__.get('_menu_skin')
        if kept is None or kept[0] is not spec or kept[1].get('addon') != entry[0]:
            kept = self._menu_skin = spec, dict(spec, addon=entry[0], **({'game': other} if other else {}))
        return kept[1]

    def addon(self, addon_id: str):
        """shshd-runtime: the imported addon `addon_id` as (its manifest record, its archive), or None. An addon that
        supersedes it stands in, its record's revision the one it stands in at."""
        record = next((a for a in self.addons if a['addon'] == addon_id), None)
        if record is None:
            record = next((a for a in self.addons if addon_id in a.get('supersedes', {})), None)
            if record is None:
                return None
            record = dict(record, revision=record['supersedes'][addon_id])
        cached = self._addon_archives.get(record['id'])
        if cached is None:
            # Read a record at a time (Claire Hart plan Stage 0, O): held whole and hashed at every open, a large addon
            # cost its size in memory and a full read each time a library opened, Sync asked or Options looked.
            path = self._content_path(record, '.exp')
            self._check_content_file(record, path, 'Addon content does not match its imported hash')
            try:
                cached = self._addon_archives[record['id']] = LazyExpArchive(path)
            except OSError as error:
                raise ContentError(f'Cannot read imported content: {error}') from error
        return record, cached

    # Beside library.json: {file name: [size, mtime_ns]} of imported files found as imported (_check_content_file).
    CONTENT_CHECKS = 'content_checks.json'

    def _check_content_file(self, record, path, refusal):
        """That an imported file (the game's app, its music APK or HD IPA, an episode, an addon) is the one imported: hashed
        (a block at a time) the first time it's opened, then known by its size and time, kept in CONTENT_CHECKS; a file
        changed since is hashed again, and `refusal` raised if it no longer matches. Each library open hashed the game's
        apps whole, over 100 MB on the iPad for an HD library (2026-11-19)."""
        try:
            stat = path.stat()
        except OSError as error:
            raise ContentError(f'Cannot read imported content: {error}') from error
        known = [stat.st_size, stat.st_mtime_ns]
        with self._checks_lock:
            if self._content_checks().get(path.name) == known:
                return
        try:
            actual = file_digest(path)
        except OSError as error:
            raise ContentError(f'Cannot read imported content: {error}') from error
        if actual != record['sha256']:
            raise ContentError(refusal)
        with self._checks_lock:
            checks = self._content_checks()
            checks[path.name] = known
            if not self.remember_checks:
                return
            try:
                with tempfile.NamedTemporaryFile('w', dir=self.directory, prefix='.checks-', suffix='.json', delete=False,
                                                 encoding='utf-8', newline='\n') as stream:
                    temporary = Path(stream.name)
                    stream.write(json.dumps(checks, separators=(',', ':')))
                temporary.replace(self.directory / self.CONTENT_CHECKS)
            except OSError:
                pass                            # (only a note: the next open hashes it again)

    _checks = None
    _checks_lock = threading.Lock()

    def _content_checks(self):
        """CONTENT_CHECKS' entries, read once (those of files no longer imported dropped); called under _checks_lock."""
        if self._checks is None:
            try:
                checks = json.loads((self.directory / self.CONTENT_CHECKS).read_text(encoding='utf-8'))
                checks = checks if isinstance(checks, dict) else {}
            except (OSError, ValueError):
                checks = {}
            try:
                present = {item.name for item in (self.directory / 'content').iterdir()}
            except OSError:
                present = set()
            self._checks = {name: value for name, value in checks.items() if name in present}
        return self._checks

    def addon_on_hand(self, record: dict) -> bool:
        """shshd-runtime: whether an addon record can be read: already open (a preview's isolated copy has no files of its own), or
        with its file in place."""
        return record['id'] in self._addon_archives or (self.directory / record['file']).is_file()

    def episode_requires(self, record: dict):
        """shshd-runtime: the addons an episode declares, ((id, revision), ...). Read from its file once: the manifest
        doesn't hold them, so this works for episodes already imported. Only an imported file can declare any."""
        sha = record.get('sha256')
        found = self._episode_requires.get(sha)
        if found is None:
            found = ()
            if 'file' in record:
                from .exp import read_file_resource
                try:        # (resource 4 alone, as episode_presentation reads 3: every episode's is asked for)
                    declared = record_from_bytes(read_file_resource(self._content_path(record, '.exp'), ADDON_RESOURCE))
                except (ContentError, OSError):
                    declared = None
                if declared is not None and declared[0] == 'requires':
                    found = tuple(declared[1])
            self._episode_requires[sha] = found
        return found

    def episode_presentation(self, record: dict):
        """shshd-runtime: an episode's presentation record (resource 3, presentation.normalize), {} for none or a malformed
        one. Read from its file once, as episode_requires is."""
        from .presentation import TRANSLATION_PACKS
        sha = record.get('sha256')
        found = self._episode_presentation.get(sha)
        if found is None:
            found = {}
            # A translation declares none of what the library asks about (its pack's tables have it), so only other
            # imported files are read: the g54's 186 translations were most of the first Options visit.
            if 'file' in record and record.get('pack_id') not in TRANSLATION_PACKS:
                from .exp import read_file_resource
                from .presentation import RESOURCE as PRESENTATION, presentation_from_bytes
                try:        # (resource 3 alone: reading every episode whole froze a phone's Options for minutes)
                    found = presentation_from_bytes(read_file_resource(self._content_path(record, '.exp'), PRESENTATION)) or {}
                except (ContentError, OSError):
                    found = {}
            self._episode_presentation[sha] = found
        return found

    def feature_packs(self):
        """shshd-runtime: the packs whose add-on settings the library's episodes have (content.feature_pack): each
        translation's own, and each episode made in the Creator its primary add-on's."""
        key = self.episodes_key()
        if self._feature_packs[0] != key:
            mapping = game_table(getattr(self, 'game_id', None), 'ADDON_FEATURE_PACKS', {})
            packs = set()
            for record in self.episodes:
                primary = self.episode_presentation(record).get('addons')
                packs.add(mapping.get(tuple(primary), record.get('pack_id')) if primary else record.get('pack_id'))
            self._feature_packs = (key, frozenset(packs))
        return set(self._feature_packs[1])

    def episodes_key(self):
        """shshd-runtime: what the library's episodes and addons are now, for answers kept until they change (Options asks
        its questions every frame)."""
        # Every change replaces the manifest and its lists (never edits them in place), so their identities and lengths say
        # whether anything changed, without walking 470 records a question (g54: 5 ms a frame).
        return id(self.manifest), id(self.episodes), len(self.episodes), id(self.addons), len(self.addons)

    _feature_packs = (None, frozenset())

    @property
    def listed_addons(self):
        """shshd-runtime: the add-ons Data Management lists: all but the ones the library made itself as part of the game
        (split_art.PART_OF_GAME: Split Packs Art, which split base episodes need; owner, 2026-12-05)."""
        from .split_art import PART_OF_GAME
        return [a for a in self.addons if a.get('addon') not in PART_OF_GAME]

    def addon_users(self, addon: dict):
        """shshd-runtime: the episodes that need an addon record, or an addon it stands in for."""
        names = {addon['addon'], *addon.get('supersedes', ())}
        return [record for record in self.episodes if any(name in names for name, _ in self.episode_requires(record))]

    def episode_bytes(self, record: dict) -> bytes:
        """An episode's EXP file as it was imported (from the library's content, or the game package it ships in)."""
        if self.kind + '_member' in record:
            data = _zip_read(self.package, record[self.kind + '_member'])
        else:
            data = self._content_file(record, '.exp').read_bytes()
        if digest(data) != record['sha256']:
            raise ContentError('Episode content does not match its imported hash')
        return data

    def remove_episodes(self, ids) -> int:
        """Take episodes out of the library (Delete Episodes): a new manifest without them, then their content files.
        Built-in episodes, and those inside the game's package, stay (the next open would list them again). Returns
        how many went."""
        ids = set(ids)
        gone = [e for e in self.episodes if e['id'] in ids and 'file' in e and not e.get('builtin')]
        if not gone:
            return 0
        current = json.loads((self.directory / 'library.json').read_text(encoding='utf-8'))
        if current != self.manifest:
            raise ContentError('The library changed since it was opened; reopen it and try again')
        updated = dict(self.manifest, episodes=[e for e in self.episodes if e not in gone])
        with tempfile.NamedTemporaryFile('wb', dir=self.directory, prefix='.library-', suffix='.json', delete=False) as stream:
            write_manifest(stream, updated)
        put_manifest(stream.name, self.directory)
        self.manifest, self.episodes = updated, updated['episodes']
        for record in gone:
            (self.directory / record['file']).unlink(missing_ok=True)
        return len(gone)

    def has_saved_game(self, record) -> bool:
        """shshd-runtime: whether an episode has a game in progress (its autosave or its saved game). A save made at the
        episode's end (Session.episode_ended: waiting at its exit, or `finished` after a scene load) is not one: the menu
        offers no Continue for it either (MenuState.resume_path). A save that can't be read counts, so nothing is lost."""
        saves = self.directory / 'saves'
        return any(path.is_file() and not _finished_save(path)
                   for path in (saves / (record['id'] + suffix) for suffix in ('.shs-auto.json', '.shs-save.json')))

    def _same_scripts(self, old, archive, path=None):
        """shshd-runtime: whether a held copy's scripts are byte for byte the ones in `archive` (the same KiWi resources,
        the same bytes), so a save made in it plays on in the new build. False when its file (`path`, for one still being
        imported) can't be read."""
        try:
            held = ExpArchive((path or self.directory / old['file']).read_bytes())
        except (OSError, KeyError, ContentError):
            return False
        def scripts(source):
            return {rid: source.read(rid) for rid in source.entries if source.read(rid).startswith(b'kiwi')}
        try:
            return scripts(held) == scripts(archive)
        except ContentError:
            return False

    def move_episode_files(self, old, new, keep=False):
        """shshd-runtime: an older copy's own files moved to the copy replacing it, whose scripts are the same
        (`_same_scripts`): its saved games and screenshot, its undo chain, its mini-games' replays and its Decision Tree with its scenes' saves.
        They stay as they were written, under the old build's identity, which the new copy accepts (`carries`,
        EpisodeResources.same_content). Its preview is dropped, to be drawn again. (The menu's selection is the app's
        to move: `last_carried`.) A file held just now is waited for a moment, and stops the move there: the rest stays for
        moves.finish, which moves with `keep`: what the new copy has of its own by then stays, and the old one's goes to the
        library's `set_aside`."""
        from types import SimpleNamespace
        from .replays import ReplayStore
        from .runtime import Session
        from .undo import directory as undo_directory
        saves = self.directory / 'saves'

        def move(source, target):
            if not source.exists():
                return
            if keep and target.exists():
                target = self.directory / 'set_aside' / source.name
                target.parent.mkdir(exist_ok=True)
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            patiently(lambda: source.replace(target))
        for suffix in ('.shs-auto.json', '.shs-save.json', '.shs-shot.jpg'):     # (first the one Continue opens)
            move(saves / (old['id'] + suffix), saves / (new['id'] + suffix))
        move(undo_directory(self.directory, old['id']), undo_directory(self.directory, new['id']))
        ReplayStore(self.directory).move(old['id'], new['id'], keep)
        for suffix in ('.jpg', '.none'):
            (self.directory / 'thumbs' / (old['id'] + suffix)).unlink(missing_ok=True)
        def tree(record):
            return Session.tree_files(SimpleNamespace(library=self, record=record,
                                                      identity={'episode_sha256': record['sha256']}))
        if not Session.original_tree(SimpleNamespace(record=old)):
            for source, target in zip(tree(old), tree(new)):
                move(source, target)

    def forget_episode_files(self, record):
        """shshd-runtime: an episode's own files beside its content (Delete Episodes, or a newer version replacing it):
        its saved games and screenshot, its undo chain, its preview, and its Decision Tree with its scenes' saves.
        Football Star's scenes are the top level of `dtsaves/`, which other episodes' folders sit in."""
        from types import SimpleNamespace
        from .replays import ReplayStore
        from .runtime import Session
        from .undo import clear
        saves = self.directory / 'saves'
        for suffix in ('.shs-auto.json', '.shs-save.json', '.shs-shot.jpg'):
            (saves / (record['id'] + suffix)).unlink(missing_ok=True)
        clear(self.directory, record['id'])
        ReplayStore(self.directory).forget(record['id'])        # (its mini-games kept to play again)
        for suffix in ('.jpg', '.none'):
            (self.directory / 'thumbs' / (record['id'] + suffix)).unlink(missing_ok=True)
        resources = SimpleNamespace(library=self, record=record, identity={'episode_sha256': record['sha256']})
        tree, scenes = Session.tree_files(resources)
        tree.unlink(missing_ok=True)
        if Session.original_tree(resources):
            for path in scenes.glob('*.json.gz'):
                path.unlink(missing_ok=True)
        elif scenes.is_dir():
            shutil.rmtree(scenes)

    def remove_addons(self, ids) -> int:
        """shshd-runtime: the addons with these record ids out of the library, as remove_episodes; how many went. Episodes that
        need one say so until it's imported again (EpisodeResources.check_addons)."""
        ids = set(ids)
        gone = [a for a in self.addons if a['id'] in ids]
        if not gone:
            return 0
        current = json.loads((self.directory / 'library.json').read_text(encoding='utf-8'))
        if current != self.manifest:
            raise ContentError('The library changed since it was opened; reopen it and try again')
        updated = dict(self.manifest, addons=[a for a in self.addons if a not in gone])
        with tempfile.NamedTemporaryFile('wb', dir=self.directory, prefix='.library-', suffix='.json', delete=False) as stream:
            write_manifest(stream, updated)
        put_manifest(stream.name, self.directory)
        self.manifest, self.addons = updated, updated['addons']
        self._portrait_addon_map = None, None
        for record in gone:
            self._addon_archives.pop(record['id'], None)
            (self.directory / record['file']).unlink(missing_ok=True)
        return len(gone)

    def read_ui_asset(self, name: str) -> bytes:
        """Read an exact named UI asset, separately from numeric EXP resources.

        Descriptors refer to atlases by filename. Keep those references in
        their APK namespace; never resolve them against the host filesystem.
        """
        if (not isinstance(name, str)
                or not re.fullmatch(r'(fonts|images)/[A-Za-z0-9_][A-Za-z0-9_.-]*', name)):
            raise ContentError(f'Invalid named UI asset: {name!r}')
        if self.kind == 'ipa':
            raise ContentError(f'IPA has no named UI asset {name}; its text uses installed system fonts')
        return _zip_read(self.package, self.asset_root + name)

    def read_ui_resource(self, role: int) -> bytes:
        """Resolve a host UI role without changing script-visible numeric IDs."""
        if self.game_id == 'cod':
            from .cod.assets import ui_resource
            return ui_resource(self, role)
        if self.kind == 'ipa':
            from .shs.ios_assets import ui_resource
            return ui_resource(self, role)
        return self.read_asset(role)

    def read_asset(self, resource_id: int) -> bytes:
        """Read the base package bank without opening an episode -- upgraded
        transparently to the HD ipa's own bytes where hd_asset() has a verified
        correspondence (never required; see its docstring).
        """
        hd_data = self.hd_asset(resource_id)
        if hd_data is not None:
            return hd_data
        return self.android_asset(resource_id)

    def android_asset(self, resource_id: int) -> bytes:
        """The base package's own bytes for a resource id (the APK, or a base-game
        IPA), bypassing any HD substitution. Needed by small UI chrome (icons,
        badges) that has no scale compensation of its own: unlike backgrounds and
        portraits, which are meant to gain real extra density and explicitly
        compensate for it (see desktop_dialogue.py's ANDROID_MASK_SIZE), these
        assets must keep their original apparent size no matter which density
        actually decoded -- see Desktop._chrome_image. Cached: the package never
        changes while open.
        """
        def read():
            try:
                return _zip_read(self.apk, self.base_members[resource_id])
            except KeyError:
                if resource_id not in self.music_members:
                    raise ContentError(f'{self.kind.upper()} resource {resource_id} is missing') from None
                return _zip_read(self.music_apk, self.music_members[resource_id])
        return self._package_reads.get(('base', resource_id), read)

    @property
    def missing_music_ids(self):
        if (self.game_id, self.kind) != ('shs', 'ipa'):
            return ()
        return tuple(resource for resource in GAMES['shs'].DOWNLOADED_MUSIC
                     if resource not in self.base_members and resource not in self.music_members)

    def add_music_apk(self, source: Path) -> int:
        """Attach optional music transactionally, preserving IPA assets and saves.

        Only the verified iOS download IDs are exposed. Android fonts, UI,
        scripts, episodes and other resources never enter the IPA's banks.
        """
        source = Path(source)
        if (self.game_id, self.kind) != ('shs', 'ipa'):
            raise ContentError('An optional music APK can only supplement an SHS IPA library')
        if source.suffix.lower() != '.apk':
            raise ContentError('Choose your SHS Android 1.0.9 APK for missing music')
        if not self.missing_music_ids:
            return 0
        with tempfile.TemporaryDirectory(prefix='.exp-import-', dir=self.directory) as temporary:
            stage = Path(temporary)
            copied = stage / 'music.apk'
            shutil.copyfile(source, copied)
            sha = file_digest(copied)
            try:
                with ZipFile(copied) as apk:
                    native = _inspect_apk(apk)
                    members = _apk_music_members(apk, self.base_members)
            except BadZipFile as error:
                raise ContentError('The supplied music APK is not a valid ZIP archive') from error
            record = dict(file=f'content/{sha}.apk', sha256=sha, native_sha256=native)
            current = json.loads((self.directory / 'library.json').read_text(encoding='utf-8'))
            if current != self.manifest:
                raise ContentError('The library changed during import; reopen it and try again')
            version = 3 if self.manifest['format'] == 'shs-content-library' else 1
            updated = dict(self.manifest, version=version, music_apk=record)
            manifest_path = stage / 'library.json'
            write_manifest(manifest_path, updated)
            target = self.directory / record['file']
            existed = target.exists()
            copied.replace(target)
            retained = None
            try:
                retained = ZipFile(target)
                put_manifest(manifest_path, self.directory)
            except BaseException:
                if retained is not None:
                    retained.close()
                if not existed:
                    target.unlink(missing_ok=True)
                raise
            self.manifest, self.music_apk, self.music_members = updated, retained, members
            return len(members)

    def add_episodes(self, paths: list[Path], progress=None, *, replace_saved=None, keep=(), saved=(),
                     replace_addons=None) -> int:
        """Validate a batch before atomically publishing an expanded manifest.

        Content is copied under its hash; existing content and saves are never
        replaced. Duplicate filenames become aliases for catalog matching. A
        failed validation leaves the entire library unchanged. A store listing
        (CoD's mtxprods) in the batch replaces the library's.

        shshd-runtime: a versioned episode (episode_version.py) replaces the
        library's older copies of itself instead (`_install_episodes`);
        `replace_saved` answers whether one with a saved game goes too; ids
        in `keep` (the episode being played) always stay, and those in
        `saved` count as having one (a sync's, whose saves come after).
        `replace_addons` answers ReplaceAddons (`_doubtful`).
        """
        with _episode_inputs(paths, game=self.game_id) as (candidates, catalog):
            store = _store_listing(paths, game=self.game_id)
            if not candidates and not catalog.entries and store is None:
                raise ContentError('No EXP episodes found in the selected files, ZIPs, RARs or folders')
            candidates = list(candidates)

            def episodes():
                for index, path in enumerate(candidates):
                    if progress:
                        progress(f'Episode {index + 1} of {len(candidates)}')
                    size = _input_size(path)
                    if size > MAX_ADDON_BYTES:
                        raise ContentError(f'{path.name} exceeds the supported size')
                    # Past MAX_PAYLOAD only an add-on may go: streamed by _install_episodes, never held whole.
                    yield (_LargeInput(path, size) if size > MAX_PAYLOAD else path.read_bytes()), path.name, {}
            return self._install_episodes(episodes(), catalog=catalog, store=store, replace_saved=replace_saved, keep=keep,
                                          saved=saved, replace_addons=replace_addons)

    def store_listing(self):
        """The imported store listing (CoD's mtxprods products, or SHS's file of descriptions: store_listing.py) as data, or None."""
        record = self.manifest.get(self.store_key)
        if record is None:
            return None
        if self._store is None:
            data = (self.directory / record['file']).read_bytes()
            if digest(data) != record['sha256']:
                raise ContentError('The library\'s store listing does not match its manifest')
            self._store = json.loads(data.decode('utf-8'))
        return self._store

    def unindexed(self) -> list:
        """Episodes imported before the picker existed (no script signature), or whose release an older
        `image_variant` left undecided (it read widths only: HD art narrower than 256 told nothing)."""
        from .episode_index import INDEX_VERSION
        return [r for r in self.episodes if 'signature' not in r
                or (r.get('variant') is None and r.get('index', 1) < INDEX_VERSION)]

    def index_missing(self) -> int:
        """Give `unindexed()` episodes their release and script signature.

        Published atomically like an import; a library another importer changed meanwhile is left for next time.
        """
        missing = self.unindexed()
        if not missing:
            return 0
        updated = {}
        for record in missing:
            resources = self.open_episode(record['id'])
            updated[record['id']] = dict(record, **episode_index_fields(resources.archive, resources.programs))
        current = json.loads((self.directory / 'library.json').read_text(encoding='utf-8'))
        if current != self.manifest:
            raise ContentError('The library changed while indexing; reopen it and try again')
        episodes = [updated.get(r['id'], r) for r in self.episodes]
        manifest = dict(self.manifest, episodes=episodes)
        with tempfile.TemporaryDirectory(prefix='.exp-import-', dir=self.directory) as temporary:
            staged = Path(temporary) / 'library.json'
            write_manifest(staged, manifest)
            put_manifest(staged, self.directory)
        self.manifest, self.episodes = manifest, episodes
        return len(updated)

    def ensure_builtin_episodes(self) -> int:
        """Upgrade a library using its retained game package, once per story. SHS's Football Star follows the HD
        (iPad) bundle when an APK library has one (its scripts have Faceplace and Decision Tree support), so a
        library that gained or lost the ipa swaps its copy; progress in the old copy stays in its own save files."""
        profile = GAMES[self.game_id]
        existing = [e for e in self.episodes if e.get('builtin') == profile.BUILTIN]
        if self.game_id == 'shs' and self.kind == 'apk':
            from .shs.builtin_episode import hd_scripts_available
            wanted = hd_scripts_available(self.hd_ipa)
            if existing and all(bool(e.get('hd_scripts')) == wanted for e in existing):
                return 0
            record = profile.extract_builtin(self.package, self.asset_root, ios=False, hd_ipa=self.hd_ipa)
            if record is None:
                return 0
            return self._install_episodes([record], drop={e['id'] for e in existing})
        if existing:
            return 0
        record = profile.extract_builtin(self.package, self.asset_root, ios=self.kind == 'ipa')
        if record is None:
            return 0
        return self._install_episodes([record])

    def restore_builtin_episodes(self) -> int:
        """Write a built-in episode's missing content file again from the retained game package (Verify Library);
        returns how many came back. Only the copy the library already lists is restored (its checksum must match)."""
        profile = GAMES[self.game_id]
        lost = [e for e in self.episodes if e.get('builtin') == profile.BUILTIN and 'file' in e
                and not (self.directory / e['file']).is_file()]
        if not lost:
            return 0
        hd = dict(hd_ipa=self.hd_ipa) if self.game_id == 'shs' and self.kind == 'apk' else {}
        record = profile.extract_builtin(self.package, self.asset_root, ios=self.kind == 'ipa', **hd)
        if record is None or digest(record[0]) not in {e['id'] for e in lost}:
            return 0
        self._install_episodes([record])
        return sum(1 for e in lost if (self.directory / e['file']).is_file())

    def _install_episodes(self, episodes, *, catalog=None, drop=(), store=None, replace_saved=None, keep=(),
                          saved=(), carried=None, replace_addons=None) -> int:
        """shshd-runtime: an episode with a version (episode_version.py) replaces the library's copies of the same episode
        (pack, episode number, release) that have none or an older or equal one (a rebuild at the same version, as an
        addon's), and is itself left out if a newer copy is held (owner, 2026-11-06). A copy being replaced that has a
        saved game is asked about (owner): with `replace_saved` None the import stops before writing anything and
        raises ReplaceSavedEpisodes naming them; True replaces them too, False keeps them beside the new one.
        `last_replaced`, `last_kept` and `last_older` say what happened. `carried` ({new copy's sha256: old record}) names
        copies remade with the same scripts (a split episode whose art went into the shared add-on: pack_split.share_art),
        which carry the old one as an update with the same scripts does. A copy replaced by one with other scripts
        hands the new one its marks but not its saves (`follows`; `last_followed`).

        An add-on that would replace a held one it doesn't look like an update of (`_doubtful`) stops the import the same way
        (ReplaceAddons): `replace_addons` True takes it, False leaves it out. An import that asks about nothing
        (`replace_saved` answered, `replace_addons` not) takes it, and `last_addons_replaced` names what went."""
        self.last_replaced, self.last_kept, self.last_older, self.last_adopted = [], [], [], []
        self.last_carried = []                  # (old copy, new) whose scripts are the same: its progress moves over
        self.last_followed = []                 # (old copy, new) the old one was replaced by: its marks follow (follows)
        self.last_addons_replaced = []          # held add-ons that gave way to one of another title
        self.last_addons_added = 0              # (0 too when nothing goes in: the notice counted the last import's)
        self.last_store_added = False           # a store listing (or SHS's descriptions) went in
        self.last_addons_left = []              # titles of the add-ons left out for not looking like an update (_doubtful)
        self._importing_manifests = {}          # add-on id -> the manifest of one this import brings (_addon_entry)
        records = {e['id']: e for e in self.episodes if e['id'] not in drop}
        addons = {a['addon']: a for a in self.addons}
        catalog = self.catalog.merge(catalog) if catalog is not None else self.catalog
        with tempfile.TemporaryDirectory(prefix='.exp-import-', dir=self.directory) as temporary:
            stage = Path(temporary)
            additions, repairs, repaired, addon_additions = [], [], set(), []
            asking = []                                     # older copies with saved games, when replace_saved is None
            doubted = []                                    # (held add-on, new one) to ask about: `_doubtful`

            def takes(addon, size):
                pairs = [(old, addon) for old in self._doubtful(addon, size)]
                if not pairs or replace_addons or (replace_addons is None and replace_saved is not None):
                    return True
                if replace_addons is None:
                    doubted.extend(pairs)
                elif addon['title'] not in self.last_addons_left:
                    self.last_addons_left.append(addon['title'])
                return False
            listed = {record['id'] for record in self.episodes}     # in the library before this batch
            for data, name, source in episodes:
                if isinstance(data, _LargeInput):
                    staged, sha = data.stage(stage)
                    merged = self._merged_split_art(LazyExpArchive(staged), sha)
                    if merged is not None:
                        if merged is False:
                            staged.unlink(missing_ok=True)
                            continue
                        staged.write_bytes(merged)
                        sha = digest(merged)
                    try:
                        addon = self._addon_entry(LazyExpArchive(staged), sha, name, addons)
                    except ContentError:
                        staged.unlink(missing_ok=True)
                        raise
                    if addon is None:
                        staged.unlink(missing_ok=True)
                        raise ContentError(f'{name} is larger than an episode may be ({MAX_PAYLOAD // 2 ** 20} MB); '
                                           'only an add-on may be larger')
                    held = next((a for a in self.addons if a['sha256'] == sha), None)
                    if addon is not False and not takes(addon, staged.stat().st_size):
                        staged.unlink(missing_ok=True)
                        continue
                    if addon is not False:
                        staged.replace(stage / (sha + '.exp'))
                        addons[addon['addon']] = addon
                        addon_additions.append(addon)
                        for superseded in addon.get('supersedes', ()):
                            addons.pop(superseded, None)
                    elif (held is not None and sha not in repaired
                          and not (self.directory / held['file']).is_file()):
                        staged.replace(stage / (sha + '.exp'))      # (its missing file restored, as below)
                        repairs.append(held)
                        repaired.add(sha)
                    else:
                        staged.unlink(missing_ok=True)
                    continue
                sha = digest(data)
                merged = self._merged_split_art(data, sha)
                if merged is False:
                    continue
                if merged is not None:
                    data, sha = merged, digest(merged)
                addon = self._addon_entry(data, sha, name, addons)
                if addon is not None:
                    # shshd-runtime: an addon (addons.py) is kept once per id, the highest revision.
                    if addon is not False and not takes(addon, len(data)):
                        continue
                    if addon is not False:
                        (stage / (sha + '.exp')).write_bytes(data)
                        addons[addon['addon']] = addon
                        addon_additions.append(addon)
                        for superseded in addon.get('supersedes', ()):
                            addons.pop(superseded, None)
                    else:
                        # Its file went missing (Verify Library removes a damaged one): this copy restores it.
                        held = next((a for a in self.addons if a['sha256'] == sha), None)
                        if (held is not None and sha not in repaired
                                and not (self.directory / held['file']).is_file()):
                            (stage / (sha + '.exp')).write_bytes(data)
                            repairs.append(held)
                            repaired.add(sha)
                    continue
                old = (carried or {}).get(sha)
                if old is not None and (old['id'] == sha or old['id'] not in records):
                    old = None
                if old is not None and sha in records:
                    # (the remade copy is already here, from another device: the old one's files go to it)
                    records[sha] = _following(dict(records[sha], carries=sorted({*records[sha].get('carries', ()),
                                                                                 *old.get('carries', ()), old['sha256']})),
                                              old)
                    self.last_carried.append((old, records[sha]))
                    del records[old['id']]
                    continue
                if sha in records:
                    records[sha] = _with_authored(
                        _with_legacy_order(_with_episode_alias(records[sha], name), self.game_id), data)
                    if (sha in listed and sha not in repaired and 'file' in records[sha]
                            and not (self.directory / records[sha]['file']).is_file()):
                        # Its file went missing (Verify Library removes a damaged one): this copy restores it.
                        (stage / (sha + '.exp')).write_bytes(data)
                        repairs.append(records[sha])
                        repaired.add(sha)
                    continue
                archive = ExpArchive(data)
                meta, programs = archive.metadata(), archive.programs()
                if not programs:
                    raise ContentError(f'No KiWi scripts in {name}')
                record = dict(id=sha, sha256=sha, name=name, pack_id=meta.pack_id,
                              episode_id=meta.episode_id, titles=list(meta.titles),
                              scripts=sorted(programs), file=f'content/{sha}.exp', **source,
                              **episode_index_fields(archive, programs))
                record.update(legacy_fields(record['titles'], self.game_id, meta.episode_id))
                record.update(authored_fields(archive, record))
                record.update(language_fields(archive))
                record.update(info_fields(archive))         # (its own description, resource 8: episode_info.py)
                record.update(split_fields(archive))        # (the pack it was split out of, resource 9: episode_split.py)
                if old is not None:
                    # shshd-runtime: a copy remade with the same scripts (pack_split.share_art) carries the old one
                    for key in ('source', 'variant', 'aliases'):
                        if key in old and key not in record:
                            record[key] = old[key]
                    record['carries'] = sorted({*old.get('carries', ()), old['sha256']})
                    record.update(_following(record, old))
                    self.last_carried.append((old, record))
                    del records[old['id']]
                revision = episode_revision(archive)
                if revision is not None:
                    record['revision'] = revision
                    # (never one inside the game's own APK or IPA: it has no file here, and nothing brings it back:
                    # audit IMP-2, 2026-12-28)
                    copies = [r for r in records.values() if _same_episode(r, record) and not r.get('builtin')
                              and not is_bundled(r)]
                    newer = max(copies, key=lambda r: r.get('revision', 0), default=None)
                    if newer is not None and newer.get('revision', 0) > revision:
                        self.last_older.append(record)          # a newer copy is held: this one is left out
                        # shshd-runtime (audit SYNC-21, 2026-12-28): the newer one takes its marks, and with the same scripts
                        # its saves, as when the older was here first; a sync's went under an id nothing opened.
                        waiting = stage / (newer['id'] + '.exp') if newer in additions else None
                        same = self._same_scripts(newer, archive, waiting)
                        known = (_following(dict(newer, carries=sorted({*newer.get('carries', ()), sha})), record) if same
                                 else _following(newer, record, own=True))
                        records[newer['id']] = known
                        if newer in additions:
                            additions[additions.index(newer)] = known
                        if same:
                            self.last_adopted.append((record, known))
                        continue
                    for old in copies:
                        if old['id'] in keep:
                            self.last_kept.append(old)
                            continue
                        if old not in additions and self._same_scripts(old, archive):
                            # shshd-runtime (owner, 2026-11-17): a rebuild that changes only data (SHS '11's Italian,
                            # resource 6) keeps the copy's saves, undo chain and tree: they move to the new copy, which
                            # accepts saves made in the builds it carries (same_content).
                            record['carries'] = sorted({*old.get('carries', ()), old['sha256']})
                            record.update(_following(record, old))
                            self.last_carried.append((old, record))
                            del records[old['id']]
                            continue
                        if (self.has_saved_game(old) or old['id'] in saved) and replace_saved is not True:
                            (asking if replace_saved is None else self.last_kept).append(old)
                            continue
                        del records[old['id']]
                        # shshd-runtime (owner, 2026-12-08): its marks (finished, trophy, last played, lines read)
                        # follow the new copy; its saves don't, as they load only in the scripts they were made in
                        if old in additions:                    # (an older one earlier in this batch: what it followed)
                            additions.remove(old)
                            record.update(_following(record, old))
                        else:
                            self.last_replaced.append(old)
                            record.update(_following(record, old, own=True))
                            self.last_followed.append((old, record))
                (stage / (sha + '.exp')).write_bytes(data)
                records[sha] = record
                additions.append(record)
            # shshd-runtime (CUSTOM_ADDONS_PLAN.md A1): an add-on's manifest may declare a tag. Its episodes are filed
            # by the tags the library will know once this import is done, so they find their category whether the
            # add-on comes in the same batch (in any order) or later; a held episode is filed by a copy of its record.
            tags = self._import_tags(addons)
            if tags.keys() - self._built_in_tags().keys():
                held = {id(e) for e in self.episodes}
                for sha, record in list(records.items()):
                    if record.get('legacy') or not record.get('titles'):
                        continue
                    fields = legacy_fields(record['titles'], self.game_id, record.get('episode_id'), tags)
                    if fields and id(record) in held:
                        records[sha] = dict(record, **fields)
                    elif fields:
                        record.update(fields)
            if doubted:
                raise ReplaceAddons(doubted)
            if asking:
                raise ReplaceSavedEpisodes(asking)
            store_sha = digest(store) if store is not None else None
            for record in repairs:
                (stage / (record['id'] + '.exp')).replace(self.directory / record['file'])
            if (not additions and not addon_additions and not drop and not self.last_replaced and not self.last_carried
                    and list(records.values()) == self.episodes
                    and catalog.entries == self.catalog.entries
                    and (store is None or self.manifest.get(self.store_key, {}).get('sha256') == store_sha)):
                return 0
            # Refuse to lose additions made by another importer since we opened.
            current = json.loads((self.directory / 'library.json').read_text(encoding='utf-8'))
            if current != self.manifest:
                raise ContentError('The library changed during import; reopen it and try again')
            updated = dict(self.manifest, episodes=list(records.values()))
            if addons:
                updated['addons'] = list(addons.values())
            replaced = [a for a in self.addons if addons.get(a['addon']) is not a]
            if catalog.entries:
                updated['episode_catalog'] = catalog.to_data()
            if store is not None:
                (stage / f'{store_sha}.json').write_bytes(store)
                updated[self.store_key] = dict(file=f'content/{store_sha}.json', sha256=store_sha)
            manifest_path = stage / 'library.json'
            write_manifest(manifest_path, updated)
            for record in additions + addon_additions:
                (stage / (record['id'] + '.exp')).replace(self.directory / record['file'])
            if store is not None:
                (stage / f'{store_sha}.json').replace(self.directory / updated[self.store_key]['file'])
            put_manifest(manifest_path, self.directory)
            self.manifest, self.episodes = updated, updated['episodes']
            self.addons = updated.get('addons', [])
            for record in replaced:                                 # an older revision of an addon just imported
                self._addon_archives.pop(record['id'], None)
                (self.directory / record['file']).unlink(missing_ok=True)
            # (The library is what it is now: one file another program holds must not keep the others' saves from following.
            # moves.finish does the rest. Audit WIP-6.)
            for record in self.last_replaced:                       # an older version of an episode just imported
                try:
                    self.forget_episode_files(record)
                    (self.directory / record['file']).unlink(missing_ok=True)
                except OSError as error:
                    logging.warning("A replaced episode's files are not all gone: %s", error)
            for old, new in self.last_carried:                      # ...whose scripts the new one has unchanged
                try:
                    self.move_episode_files(old, new)
                    (self.directory / old['file']).unlink(missing_ok=True)
                except OSError as error:
                    logging.warning("An updated episode's progress has not all moved: %s", error)
            if self.last_adopted:                                   # an older build's saves that waited here for its episode
                from .progress_bundle import member_episode, progress_files
                holding = {member_episode(name) for name, _ in progress_files(self.directory)}
                for old, new in self.last_adopted:
                    if old['id'] in holding and new['id'] not in holding:
                        try:
                            self.move_episode_files(old, new)
                        except OSError as error:
                            logging.warning("An older build's progress has not all moved: %s", error)
                        holding.add(new['id'])
            self._store = None
            self.last_store_added = store is not None
            self.catalog = catalog
            self.last_addons_added = len(addon_additions)
            titles = {addon['title'] for addon in self.addons}
            self.last_addons_replaced = [record for record in replaced if record['title'] not in titles]
            return len(additions) + len(addon_additions)

    def _doubtful(self, addon, size):
        """The held add-ons the new one `addon` (its record; `size` bytes) would take the place of without looking like their
        update: one of its id and another title, or one of its id or that it says it stands in for, over SHRUNK times its
        size. An id isn't tied to who made the add-on, so a stranger's small file could take a real one's place."""
        found = []
        for held in self.addons:
            same = held['addon'] == addon['addon']
            if not same and held['addon'] not in addon.get('supersedes', ()):
                continue
            try:
                before = (self.directory / held['file']).stat().st_size
            except OSError:                             # (its file is gone: this restores it)
                continue
            if size * SHRUNK < before or (same and held['title'].casefold() != addon['title'].casefold()):
                found.append(held)
        return found

    def _merged_split_art(self, data, sha):
        """For `_install_episodes`: where `data` (bytes or an open archive) is a split art add-on (split_art.py) and the
        library holds another, the two merged (bytes), or False when it brings no piece the library's lacks; None for
        any other input, or the library's first, which installs as it is. Pieces that aren't this game's (the other
        game's add-on, or one with pieces of both) are left out."""
        from . import split_art
        try:
            archive = data if isinstance(data, LazyExpArchive) else ExpArchive(data)
            if not split_art.is_store(archive):
                return None
        except ContentError:
            return None                                 # (`_addon_entry` says what is wrong with it)
        record = next((a for a in self.addons if a['addon'] == split_art.ADDON), None)
        if record is None or not self.addon_on_hand(record):
            found = split_art.checked(archive, self.game_id)
            if found is False:
                logging.warning('Split Packs Art of another game was left out')
            return found
        if record['sha256'] == sha:
            return False
        held = self.addon(split_art.ADDON)
        found = split_art.merged(held[1], archive, self.game_id)
        return False if found is None else found

    def _addon_entry(self, data, sha, name, addons):
        """For `_install_episodes`: None when `data` is no addon; False for an addon the library already holds, or holds
        at a higher revision; else the new addon's manifest record (a rebuild at the same revision replaces it). `data`
        may be an archive already open (a LazyExpArchive of a large add-on staged on disk)."""
        try:
            archive = data if isinstance(data, LazyExpArchive) else ExpArchive(data)
            record = addon_record(archive)
        except ContentError as error:
            raise ContentError(f'{name}: {error}') from error
        if record is None or record[0] != 'provides':
            return None
        provides = record[1]
        held = addons.get(provides['id'])
        if held is not None and (held['sha256'] == sha or held['revision'] > provides['revision']):
            return False
        if any(provides['revision'] <= a.get('supersedes', {}).get(provides['id'], 0) for a in addons.values()):
            return False                                # what a held addon already stands in for
        entry = dict(id=sha, sha256=sha, name=name, addon=provides['id'], title=provides['title'],
                     revision=provides['revision'], file=f'content/{sha}.exp')
        if 'supersedes' in provides:
            entry['supersedes'] = dict(provides['supersedes'])
        from .addon_features import FEATURES, ManifestError, parse
        if FEATURES in archive.entries:
            # shshd-runtime (CUSTOM_ADDONS_PLAN.md A1): its manifest is checked now, so a made add-on that would be
            # ignored says why; kept for this import's tags (_import_tags), not in library.json.
            try:
                self._importing_manifests[entry['addon']] = parse(archive.read(FEATURES), self.game_id)
            except ManifestError as error:
                other = self._other_game(archive.read(FEATURES))
                if other is not None:
                    raise ContentError(f'{name} is an add-on for {other}. Open {other} and add it there.') from error
                raise ContentError(f'{name}: its features (resource {FEATURES}) are not valid: {error}') from error
        return entry

    def _other_game(self, manifest):
        """The title of the other game an add-on's manifest (its bytes) names, or None."""
        try:
            game = json.loads(manifest).get('game')
        except (ValueError, UnicodeError, RecursionError, AttributeError):
            return None
        titles = {'shs': 'Surviving High School', 'cod': 'Cause of Death'}      # (also with that game not installed)
        return titles.get(game) if isinstance(game, str) and game != self.game_id else None

    def _built_in_tags(self):
        """The tags the library knows whatever its add-ons: the profile's and its built-in manifests' (Claire Hart's CH2)."""
        from .addon_features import builtin_manifests, contributions
        from .games import GAMES
        tags = {}
        for addon_id, manifest in builtin_manifests(self.game_id):
            tags.update(contributions(addon_id, manifest).get('LEGACY_GAMES', {}))
        tags.update(getattr(GAMES.get(self.game_id), 'LEGACY_GAMES', {}))
        return tags

    def _import_tags(self, addons):
        """The episode tags (LEGACY_GAMES) the library will know once `addons` ({id: record}, an import's result) are
        its own: the profile's, and those of each add-on's manifest, just imported or held."""
        from .addon_features import contributions, manifests
        held = dict(manifests(self))
        tags = {}
        for addon_id, record in addons.items():
            if record in self.addons:
                manifest = held.get(addon_id)
            else:
                manifest = self._importing_manifests.get(addon_id)
            if manifest is not None:
                tags.update(contributions(addon_id, manifest).get('LEGACY_GAMES', {}))
        tags.update(self._built_in_tags())                                           # (the profile's win)
        return tags

    def close(self):
        from .addon_features import deactivate
        deactivate(self)
        self.closed = True              # (the background counts stop: unread.py)
        self.apk.close()
        if self.music_apk is not None:
            self.music_apk.close()
        if getattr(self, 'hd_ipa', None) is not None:
            self.hd_ipa.close()
        if getattr(self, 'shs_hd_art', None) is not None:
            self.shs_hd_art.close()
        look = self.__dict__.pop('_look_library', None)     # (Story UI's other game's look: game_look.py)
        if look is not None and look[1] is not None:
            look[1].close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# shshd-runtime: the game profile's table holding each presentation feature for the translated packs, and how its
# entry becomes the episode record's form (presentation.normalize). Portrait effects there name the first image.
PRESENTATION_TABLES = dict(duet=('TRANSLATED_DUETS', tuple), narration_theme=('TRANSLATED_NARRATION_THEMES', int),
                           portrait_effects=('TRANSLATED_PORTRAIT_EFFECTS',
                                             lambda spec: (spec[0], tuple(range(spec[1], spec[1] + EFFECTS)))),
                           music_loops=('TRANSLATED_MUSIC_LOOPS', dict),
                           narration_portrait=('TRANSLATED_NARRATION_PORTRAITS', bool),
                           journal=('TRANSLATED_JOURNALS', tuple))      # (profile only: quest_journal.py)


def presentation_feature(resources, name):
    """shshd-runtime: an episode's setting for a presentation feature (presentation.MEMBERS), in the record's form, or
    None. The game profile's table for the episode's pack comes first (the translations: New Rules 31300, the X360
    prototype 31400); any other episode uses its own declaration (resource 3) where the profile accepts one
    (PRESENTATION_RECORD)."""
    record = getattr(resources, 'record', None) or {}
    game = game_id(resources)
    profile = GAMES.get(game)
    table, convert = PRESENTATION_TABLES[name]
    # (with the add-on manifests' entries: Claire Hart's narration portraits moved there in C1, and read from the profile
    # alone they were lost; smoke test 2026-12-02)
    value = (game_table(game, table, {}) or {}).get(record.get('pack_id'))
    if value is not None:
        return convert(value)
    if not accepts_declared(profile, name):
        return None
    return (getattr(resources, 'presentation', None) or {}).get(name)


def accepts_declared(profile, name):
    """Whether a game's episodes may declare presentation member `name` themselves: its PRESENTATION_RECORD, True for every
    member or a tuple of those it takes (CoD's narrator portrait)."""
    accepted = getattr(profile, 'PRESENTATION_RECORD', False)
    return accepted is True or isinstance(accepted, tuple) and name in accepted


def declared(resources, name):
    """shshd-runtime: an episode's own declaration of a presentation member (resource 3), where its game accepts one
    (PRESENTATION_RECORD); None otherwise."""
    if not accepts_declared(GAMES.get(game_id(resources)), name):
        return None
    return (getattr(resources, 'presentation', None) or {}).get(name)


def optional_art_offered(resources, switch):
    """shshd-runtime: whether an episode names pictures of the optional add-on behind `switch` (presentation `optional_art`;
    the profile's OPTIONAL_ART: switch -> add-on) and its library holds that add-on, so the switch changes something."""
    addon = getattr(GAMES.get(game_id(resources)), 'OPTIONAL_ART', {}).get(switch)
    library = getattr(resources, 'library', None)
    return (addon is not None and bool((declared(resources, 'optional_art') or {}).get(addon))
            and hasattr(library, 'addon') and library.addon(addon) is not None)


def library_has_optional_art(library, switch):
    """shshd-runtime: whether a library holds the optional add-on behind `switch` (the profile's OPTIONAL_ART), for the
    menus' Per-Game Settings. Only the episodes that name its pictures change with it."""
    addon = getattr(GAMES.get(getattr(library, 'game_id', None)), 'OPTIONAL_ART', {}).get(switch)
    return addon is not None and hasattr(library, 'addon') and library.addon(addon) is not None


SKIN_CHOICES = ('auto', 'off', 'classic', 'shadows')       # Story UI (owner, 2026-11-24; Claire Hart UI until 2026-11-25)
OLD_SKIN_CHOICES = {'cases': 'auto', 'all': 'classic'}      # (its first three choices: Off, Claire Hart Cases, Everywhere)


def skin_choice(value):
    """A saved Story UI choice as it is now: Off, Cases and Everywhere carry over as Off, Auto and Claire Hart Classic; an
    add-on's skin by its key (addon_features) is kept; anything else is Auto."""
    from .addon_features import KEY
    value = OLD_SKIN_CHOICES.get(value, value)
    return value if value in SKIN_CHOICES or (isinstance(value, str) and KEY.fullmatch(value)) else 'auto'


def skin_entry(game, choice, pack):
    """shshd-runtime: the dialogue skin (the game profile's DIALOGUE_SKINS entry: add-on, spec, packs, font prefix) Claire
    Hart UI's `choice` gives an episode of translated pack `pack` (None: a screen with no episode, the main menu's): Off none;
    Auto the skin whose game the pack is, none for any other pack or a menu; a skin by name always that one, the other
    game's library's too (addon_features.story_ui_skins: its entry's fifth part names that game; owner, 2026-12-09)."""
    from .addon_features import story_ui_skins
    skins = story_ui_skins(game)
    choice = skin_choice(choice)
    if choice in GAMES:
        # Another game's own look (game_look.py: no skin; owner, 2026-12-09); Auto, as for its skins, where that game's
        # library is missing or unreadable.
        from .addon_features import _open_library
        from .game_look import look_library
        library = _open_library(game)
        if library is not None and look_library(library) is not None:
            return None
        choice = 'auto'
    if choice not in ('auto', 'off') and choice not in skins:
        choice = 'auto'                     # (an add-on's skin whose add-on this library lacks)
    if choice == 'off':
        return None
    if choice == 'auto':
        return next((entry for entry in skins.values() if pack is not None and pack in entry[2]), None)
    return skins.get(choice)


def feature_pack(resources):
    """shshd-runtime: the pack whose settings that need an add-on's pictures and sounds an episode has (the profile's tables
    of translated packs: frame backdrop, relationship icons, answer-feedback music, the add-ons' switches): an episode made
    in the Creator takes its primary add-on's (presentation `addons`, mapped by ADDON_FEATURE_PACKS; owner, 2026-11-09),
    any other its own pack's."""
    primary = declared(resources, 'addons')
    if primary is not None:
        pack = game_table(game_id(resources), 'ADDON_FEATURE_PACKS', {}).get(tuple(primary))
        if pack is not None:
            return pack
    return (getattr(resources, 'record', None) or {}).get('pack_id')


def pack_setting(resources, table, default=None):
    """shshd-runtime: an episode's entry in one of the profile's per-pack tables of settings that need an add-on
    (feature_pack), or `default`."""
    entries = game_table(game_id(resources), table, None) or {}       # (with the add-ons' manifests: addon_features)
    pack = feature_pack(resources)
    if isinstance(entries, dict):
        return entries.get(pack, default)
    return pack in entries or default


def free_setting(resources, table, member):
    """shshd-runtime: whether an episode has a setting that needs no add-on: its pack is in the profile's `table` (a
    translation), or it declares `member` (resource 3: an episode made in the Creator)."""
    record = getattr(resources, 'record', None) or {}
    if record.get('pack_id') in game_table(game_id(resources), table, ()):
        return True
    return bool(declared(resources, member))


class EpisodeResources:
    def __init__(self, library: ContentLibrary, record: dict, archive: ExpArchive):
        self.library, self.record, self.archive = library, record, archive
        self.programs = archive.programs()
        self._presentation = False
        self._corrections = False
        self._addon_archives = None
        self._required_addons = None
        self._addon_pictures = {}

    @property
    def required_addons(self):
        """shshd-runtime: the addons the episode reads (addons.py), ((id, revision), ...). A malformed record is set
        aside with a warning, as the presentation record is."""
        if self._required_addons is None:
            self._required_addons = ()
            try:
                declared = addon_record(self.archive)
            except ContentError as error:
                logging.warning('%s: %s', self.record.get('name', 'episode'), error)
                declared = None
            if declared is not None and declared[0] == 'requires':
                self._required_addons = declared[1]
        return self._required_addons

    def missing_addons(self):
        """The required addons the library lacks or holds at too low a revision, as [(id, revision), ...]."""
        missing = []
        for addon_id, revision in self.required_addons:
            held = next((a for a in getattr(self.library, 'addons', ()) if a['addon'] == addon_id), None)
            if held is None:
                stand_in = next((a for a in getattr(self.library, 'addons', ()) if addon_id in a.get('supersedes', {})), None)
                held = None if stand_in is None else dict(revision=stand_in['supersedes'][addon_id])
            if held is None or held['revision'] < revision:
                missing.append((addon_id, revision))
            elif 'file' in held and not self.library.addon_on_hand(held):
                missing.append((addon_id, revision))    # its file went (Verify Library removes a damaged one)
        return missing

    def check_addons(self):
        """Raise ContentError naming the addons this episode needs and the library lacks (before playing it)."""
        missing = self.missing_addons()
        if missing:
            names = ', '.join(f'"{addon_id}" (revision {revision} or later)' for addon_id, revision in missing)
            raise ContentError(f'This episode needs the {names} addon. Import the addon file that came with it, then '
                               'try again.' if len(missing) == 1 else
                               f'This episode needs these addons: {names}. Import them, then try again.')

    def _addons(self):
        """The archives of the required addons the library holds, in the order the episode lists them."""
        if self._addon_archives is None:
            self._addon_archives = []
            for addon_id, revision in self.required_addons:
                found = self.library.addon(addon_id) if hasattr(self.library, 'addon') else None
                if found is not None and found[0]['revision'] >= revision:
                    self._addon_archives.append(found[1])
        return self._addon_archives

    def _bank_archive(self, resource_id):
        """The archive holding an episode-bank resource (26000 and up): the episode's own, else the first required
        addon with it; None when neither has it."""
        return self._resolve(resource_id)[0]

    def _resolve(self, resource_id):
        """(archive, resource) for an episode-bank resource: the episode's own; else, for a number the episode aliases to an
        add-on (presentation `aliases`: an extra add-on's picture or sound in an episode made in the Creator), that
        add-on's resource; else the first required addon with it. (None, resource) when none has it."""
        if resource_id in self.archive.entries or not self.required_addons:
            return (self.archive if resource_id in self.archive.entries else None), resource_id
        shared = self._split_art()
        if shared is not None and resource_id in shared[1]:
            found = self.library.addon(shared[0]) if hasattr(self.library, 'addon') else None
            number = shared[1][resource_id]
            return (found[1] if found is not None and number in found[1].entries else None), number
        aliases = declared(self, 'aliases') or {}
        alias = aliases.get(resource_id)
        if alias is not None:
            found = self.library.addon(alias[0]) if hasattr(self.library, 'addon') else None
            if found is not None and alias[1] in found[1].entries:
                return found[1], alias[1]
        looked = self._alias_look(resource_id, aliases) if aliases else None
        if looked is not None:
            return looked
        if alias is not None:
            return None, resource_id
        banked = self._look_bank(resource_id)
        if banked is not None:
            return banked
        archive = next((archive for archive in self._addons() if resource_id in archive.entries), None)
        if archive is None:
            looked = self._required_look(resource_id)       # (a look from the first add-on whose bank has it)
            if looked is not None:
                return looked
        return archive, resource_id

    def _split_art(self):
        """shshd-runtime: (add-on, {resource: shared number}) of a split episode whose pack's art is in the library's
        shared art add-on (its split record's `art`: split_art.py), else None."""
        kept = self.__dict__.get('_split_art_map', False)
        if kept is False:
            kept = None
            try:
                record = split_record(self.archive) if hasattr(self.archive, 'entries') else None
            except ContentError as error:
                logging.warning('%s: %s', self.record.get('name', 'episode'), error)
                record = None
            if record is not None and 'art' in record:
                kept = record['art']['addon'], {resource: number for resource, number in record['art']['map']}
            self._split_art_map = kept
        return kept

    def _alias_look(self, resource_id, aliases):
        """shshd-runtime (CREATOR_ADDON_MAKER_PLAN.md, 2026-11-26): a look an episode made in the Creator takes from an extra
        add-on (presentation `aliases`: its number to [add-on, look]), or one of its four expressions after it, resolved
        through that add-on's own look bank (its manifest's or the profile's LOOK_BANKS) as the primary's look is in
        `_look_bank`: (the add-on's archive, the picture), or None."""
        for addon_id, spec, base in (game_table(game_id(self), 'LOOK_BANKS', None) or {}).values():
            if resource_id < base:
                continue
            start = resource_id - (resource_id - base) % 5
            alias = aliases.get(start)
            if alias is None or alias[0] != addon_id:
                continue
            found = self.library.addon(addon_id) if hasattr(self.library, 'addon') else None
            if found is None:
                return None
            looks = self._look_banks(found[1], spec)
            look, expression = divmod(alias[1] + resource_id - start - base, 5)
            picture = looks[look][expression] if 0 <= look < len(looks) and len(looks[look]) == 5 else None
            if type(picture) is int and picture in found[1].entries:
                return found[1], picture
            return None
        return None

    def _required_look(self, resource_id):
        """shshd-runtime: a look number (or its expression) an episode made in the Creator reads from the first of its
        required add-ons with a look bank holding it, as an unaliased number is read from the first add-on that has it:
        (the add-on's archive, the picture), or None."""
        banks = game_table(game_id(self), 'LOOK_BANKS', None) or {}
        for addon_id, _ in self.required_addons:
            for bank_addon, spec, base in banks.values():
                if bank_addon != addon_id or resource_id < base:
                    continue
                start = resource_id - (resource_id - base) % 5
                looked = self._alias_look(resource_id, {start: [addon_id, start]})
                if looked is not None:
                    return looked
        return None

    def _look_bank(self, resource_id):
        """shshd-runtime (Claire Hart plan, look banks): CoD draws a look as 5 consecutive IDs, one an expression, but Claire
        Hart's add-on holds each picture once, shared between looks. For a pack in the game profile's LOOK_BANKS, (add-on,
        spec, base), the ID base + 5 x look + expression is the picture its spec's `looks` names there: (that add-on's archive,
        the picture), or None (another ID, no such look or picture, or no add-on)."""
        bank = pack_setting(self, 'LOOK_BANKS')
        if bank is None or resource_id < bank[2]:
            return None
        addon_id, spec, base = bank
        found = self.library.addon(addon_id) if hasattr(self.library, 'addon') else None
        if found is None:
            return None
        looks = self._look_banks(found[1], spec)
        look, expression = divmod(resource_id - base, 5)
        picture = looks[look][expression] if look < len(looks) and len(looks[look]) == 5 else None
        if type(picture) is not int or picture not in found[1].entries:
            return None
        return found[1], picture

    def dialogue_skin(self):
        """shshd-runtime (Add-Ons' Story UI, the game profile's DIALOGUE_SKINS): the skin's spec (its art's numbers in its
        add-on, `addon`, its text colour and fonts) when the player's choice (`library.ch_dialogue`: skin_entry) gives this
        episode one and the library has the add-on with its spec; else None."""
        entry = skin_entry(game_id(self), getattr(self.library, 'ch_dialogue', 'auto'), feature_pack(self))
        if entry is None:
            return None
        from .addon_features import skin_source
        other = entry[4] if len(entry) > 4 else None          # (another game's skin: its library's reader holds it)
        held = self.__dict__.get('_skin')
        kept = held[1] if held is not None and held[0] == (entry[0], other) else None   # (a choice moved to another)
        if kept is None:
            source = skin_source(self.library, other)
            data = source.addon_resource(entry[0], entry[1]) if hasattr(source, 'addon_resource') else None
            spec = {}
            if data is not None:
                try:
                    spec = json.loads(data)
                except ValueError as error:
                    logging.warning('The dialogue skin in %s %s is unreadable: %s', entry[0], entry[1], error)
                if not isinstance(spec, dict) or spec.get('version') != 1:
                    spec = {}
            kept = dict(spec, addon=entry[0], **({'game': other} if other else {})) if spec else {}
            self._skin = (entry[0], other), kept
        return kept or None

    def _look_banks(self, archive, spec):
        """The `looks` of an add-on's spec (JSON at `spec`: a list of each look's 5 picture IDs), read once; [] without one."""
        kept = self.__dict__.get('_looks')
        if kept is None or kept[0] is not archive:
            looks = []
            if spec in archive.entries:
                try:
                    looks = json.loads(archive.read(spec)).get('looks', [])
                except (ValueError, AttributeError, ContentError) as error:
                    logging.warning('The look banks in resource %s are unreadable: %s', spec, error)
                if not isinstance(looks, list):
                    looks = []
            kept = self._looks = (archive, looks)
        return kept[1]

    def backdrop_slice(self, resource_id):
        """shshd-runtime (Claire Hart plan Stage 2, decision M): the left edge, in the picture's pixels, of the 3:4 slice
        of a 4:3 scene this episode shows as its backdrop, or None to draw the picture as any other. For a pack in the
        game profile's BACKDROP_SLICES, (add-on, spec): the episode's own record (resource 7, backdrop_slices.py) first,
        so a case can move a slice without a new add-on, then the add-on spec's `scenes` ({folder: [resource, x]})."""
        bank = pack_setting(self, 'BACKDROP_SLICES')
        if bank is None:
            return None
        kept = self.__dict__.get('_slices')
        if kept is None:
            from .backdrop_slices import RESOURCE as SLICES, decode as decode_slices
            slices = {}
            found = self.library.addon(bank[0]) if hasattr(self.library, 'addon') else None
            if found is not None and bank[1] in found[1].entries:
                try:
                    scenes = json.loads(found[1].read(bank[1])).get('scenes', {})
                    slices.update({entry[0]: entry[1] for entry in scenes.values()
                                   if isinstance(entry, list) and len(entry) == 2
                                   and all(type(value) is int for value in entry)})
                except (ValueError, AttributeError, ContentError) as error:
                    logging.warning('The backdrop slices in %s %s are unreadable: %s', bank[0], bank[1], error)
            if SLICES in self.archive.entries:
                try:
                    slices.update(decode_slices(self.archive.read(SLICES)))
                except ContentError as error:
                    logging.warning('%s: %s', self.record.get('name', 'episode'), error)
            kept = self._slices = slices
        return kept.get(resource_id)

    # New Rules loads its minigame library (25200) beside whichever story runs: a linked segment (VM_SPEC.md §2.3).
    LINKED_SCRIPT = 25200

    def linked_program(self):
        """shshd-runtime: the linked segment the scripts run beside, or None: resource LINKED_SCRIPT in the episode or
        one of its addons, when its header marks it linked (an ordinary script there stays an ordinary script)."""
        if not hasattr(self, '_linked'):
            self._linked = None
            program = self.programs.get(self.LINKED_SCRIPT)
            if program is None and hasattr(self.archive, 'entries'):
                archive = next((a for a in self._addons() if self.LINKED_SCRIPT in a.entries), None) \
                    if self.required_addons else None
                if archive is not None:
                    try:
                        program = decode_program(archive.read(self.LINKED_SCRIPT))
                    except ValueError as error:
                        raise ContentError(f'Cannot load the linked script: {error}') from error
            if program is not None and program.previous_flag:
                self._linked = program
        return self._linked

    def _bank_read(self, resource_id):
        if not hasattr(self.archive, 'entries'):            # a stand-in archive that only reads
            return self.archive.read(resource_id)
        archive, resource_id = self._resolve(resource_id)
        return (archive or self.archive).read(resource_id)

    @property
    def presentation(self):
        """shshd-runtime: the episode's declared presentation features (resource 3, presentation.normalize), {} for
        none. A malformed record is set aside with a warning: the episode plays as SHS shows it."""
        if self._presentation is False:
            try:
                self._presentation = presentation_record(self.archive) or {}
            except ContentError as error:
                logging.warning('%s: %s', self.record.get('name', 'episode'), error)
                self._presentation = {}
        return self._presentation

    @property
    def corrections(self):
        """shshd-runtime: the episode's own Story Corrections (resource 11, episode_corrections; owner, 2026-12-17), {line
        digest: edits}, {} for none. A malformed record is set aside with a warning: the episode shows as written."""
        if self._corrections is False:
            from .episode_corrections import episode_corrections
            try:
                self._corrections = episode_corrections(self.archive) or {}
            except ContentError as error:
                logging.warning('%s: %s', self.record.get('name', 'episode'), error)
                self._corrections = {}
        return self._corrections

    @property
    def identity(self):
        # Optional music is presentation-only: attaching it must not invalidate
        # an existing IPA checkpoint. Both source archives are still hashed and
        # checked on open; script/layout/font identities stay with the IPA.
        return dict(profile=self.library.profile, episode_sha256=self.record['sha256'],
                    **{self.library.kind + '_sha256': self.library.manifest[self.library.kind]['sha256']})

    def same_content(self, content) -> bool:
        """Whether a save's `content` is this episode's. A CoD library from shshd-runtime 1.0.x is recorded under the paid
        layout and opens under its IPA's own (ContentLibrary.__init__), so the saves made before carry the recorded
        profile with the same IPA and episode."""
        if content == self.identity:
            return True
        # shshd-runtime: a save made in an older build of this episode with the same scripts, carried over at import
        # (ContentLibrary.move_episode_files; owner, 2026-11-17)
        if any(content == dict(self.identity, episode_sha256=old) for old in (self.record or {}).get('carries', ())):
            return True
        # shshd-runtime: a save made in the pack this episode was split out of (pack_split.py), whose scripts it plays
        # unchanged; it was moved here because its scene is one of this story's (owner, 2026-12-05)
        split = (self.record or {}).get('split')
        if isinstance(split, dict) and content == dict(self.identity, episode_sha256=split.get('sha256')):
            return True
        recorded = getattr(self.library, 'recorded_profile', self.library.profile)
        return recorded != self.library.profile and content == dict(self.identity, profile=recorded)

    def read_ui_resource(self, role: int) -> bytes:
        return self.library.read_ui_resource(role)

    def exists(self, resource_id: int) -> bool:
        # FUN_00082bc0 selects the episode bank at 26000 for art resources.
        if resource_id >= 26000:
            return self._bank_archive(resource_id) is not None or self._cut_scene_resource(resource_id) is not None
        return resource_id in self.library.base_members or resource_id in self.library.music_members

    def read_asset(self, resource_id: int) -> bytes:
        self._shown_from = None
        carried = self._cut_scene_resource(resource_id)
        if carried is not None:
            return carried
        restored = self._sd_scene(resource_id)
        if restored is None:
            restored = self._swapped(resource_id)
        picture = restored if restored is not None else self._read_asset(resource_id)
        self.__dict__.setdefault('_doubled', {})[resource_id] = (self._shown_from is not None
                                                                  and picture != self._shown_from)  # (not drawn as itself)
        return self._facing(picture)

    def shown_doubled(self, resource_id) -> bool:
        """shshd-runtime: whether `read_asset` last drew this picture as a standard one at twice its size (`_shown_from`:
        SD Portraits' originals, a standard episode's HD art fill), so the player sizes it as 2x art in its own
        proportions. Its pixel size alone can't tell: a standard portrait wider than 128 doubles past HD's 256."""
        return bool(self.__dict__.get('_doubled', {}).get(resource_id))

    def _shipped_as(self, resource_id, expected):
        """Whether the episode's own picture is the one an entry was made for (another build is left alone)."""
        checked = self.__dict__.setdefault('_sd_scene_checked', {})
        if resource_id not in checked:
            from .hd_twins import fingerprint
            try:
                checked[resource_id] = fingerprint(self.raw_asset(resource_id)) == expected
            except Exception:
                checked[resource_id] = False
        return checked[resource_id]

    def _swapped(self, resource_id):
        """shshd-runtime: Story Corrections' swapped portraits (SHS HD; story_corrections.PORTRAIT_SWAPS): another of the
        episode's resources drawn in this one's place, where HD gave two characters each other's looks; else None."""
        if (not getattr(self.library, 'story_corrections', True) or getattr(self.library, 'game_id', None) != 'shs'
                or self.record.get('variant') != 'hd'):
            return None
        from .story_corrections import portrait_swap
        entry = portrait_swap(table_name(self.record), resource_id)
        if entry is None or not self._shipped_as(resource_id, entry[0]):
            return None
        return self._read_asset(entry[1])

    def _facing(self, data):
        """shshd-runtime: Story Corrections' flipped portraits (SHS; story_corrections.FLIPPED_PORTRAITS): a listed
        picture drawn mirrored, so it faces the centre as the rest of the cast does. Known by its own fingerprint, or by
        the standard picture `_read_asset` drew at twice its size (`_shown_from`). Portrait-sized pictures only."""
        source, self._shown_from = self._shown_from, None
        if not getattr(self.library, 'story_corrections', True) or getattr(self.library, 'game_id', None) != 'shs':
            return data
        from .hd_twins import fingerprint, image_size, mirrored
        size = image_size(data)
        if not size or max(size) >= 300:
            return data
        from .story_corrections import FLIPPED_PORTRAITS
        if fingerprint(data) not in FLIPPED_PORTRAITS and (source is None or fingerprint(source) not in FLIPPED_PORTRAITS):
            return data
        flipped = self.library.__dict__.setdefault('_flipped_pictures', {})
        key = fingerprint(data)
        if key not in flipped:
            if len(flipped) > 64:
                flipped.clear()
            flipped[key] = mirrored(data)
        return flipped[key]

    def _sd_scene(self, resource_id):
        """shshd-runtime: Restore SD Scenes (Reading, SHS; story_corrections.SD_SCENES): what an HD episode's picture is
        drawn as where its standard release drew that scene otherwise, or None (the picture as shipped): another of the
        episode's resources, or a standard picture's HD version from the twin store, else the standard picture itself
        (twice its size) from the SD Portraits store, which gathers it from the SD add-on or the player's standard
        episodes. Only with the SD add-on from story_corrections.SD_SCENES_REVISION on (owner, 2026-12-16: the switch is
        offered with it, so no scene is half restored). Saves name resources, never pictures, so the switch needs
        nothing of them."""
        if (not getattr(self.library, 'restore_sd_scenes', False) or getattr(self.library, 'game_id', None) != 'shs'
                or self.record.get('variant') != 'hd'):
            return None
        from .story_corrections import sd_scene, sd_scenes_ready
        entry = sd_scene(table_name(self.record), resource_id)
        if entry is None or not sd_scenes_ready(self.library):
            return None
        expected, (kind, target) = entry
        if not self._shipped_as(resource_id, expected):
            return None                                 # (another build of the episode: left as it is)
        if kind == 'id':
            return self._read_asset(target)
        if hasattr(self.library, 'twin_store'):
            twin = self.library.twin_store().twin_by_key(target)
            if twin is not None:
                return twin
        if hasattr(self.library, 'sd_portraits_store'):
            store = self.library.sd_portraits_store()
            original = store.pictures.twin_by_key(target)
            if original is not None:
                return store.scaled(original)
        return None

    def _read_asset(self, resource_id: int) -> bytes:
        optional = self._optional_art(resource_id)
        if optional is not None:
            return optional
        resource_id = self._brew_08_background(self._primary_alias(resource_id))
        java = self._java_look(resource_id)
        if java is not None:
            return self._bank_read(java)
        sharper = self._addon_portrait(resource_id)
        if sharper is not None:
            return sharper
        hires = self._hires_portrait(resource_id)
        if hires is not None:
            return self._bank_read(hires)       # already HD-sized: no twin store fill on top
        if resource_id >= 26000:
            data = self._bank_read(resource_id)
        else:
            # A verified HD-native upgrade (ContentLibrary.hd_asset) always wins outright and is returned as-is:
            # it is already HD, so running it through the twin store below too would upscale it a second time.
            hd_data = self.library.hd_asset(resource_id)
            if hd_data is not None:
                if self._sd_bank_portrait(resource_id):
                    self._shown_from = self.library.android_asset(resource_id)
                    return self.library.sd_portraits_store().scaled(self._shown_from)
                return hd_data
            data = self.library.android_asset(resource_id)
        mode = self.library.hd_art_mode
        original = self._sd_original(data) if resource_id >= 26000 else None
        if original is not None:
            return original
        tinted = self._sd_tint(resource_id) if resource_id >= 26000 else None
        if tinted is not None:
            return tinted
        if mode != 'off' and self.record.get('variant') == 'standard':
            self._shown_from = data             # (a 2x fill of it, or its HD twin: listed with it where flipped)
            if self._keeps_standard_portrait(data):
                return self.library.twin_store().fill(data) if mode == 'fill' else data
            return self.library.twin_store().art(data, mode)      # the HD release's picture, or a 2x fill
        if mode != 'off' and getattr(self.library, 'game_id', None) == 'cod':
            # Cause of Death: the SHS HD picture a background is (cod/hd_twins.py), never a 2x fill.
            twin = self.library.twin_store().twin(data)
            if twin is not None:
                return twin
        return data

    # -- SD Portraits (Extras; owner, 2026-11-25): portraits only, each in its standard original at twice its size.

    def _sd_mode(self):
        mode = getattr(self.library, 'sd_portraits', 'off')
        return mode if mode in ('all', 'redesigns') and getattr(self.library, 'game_id', None) == 'shs' else 'off'

    def _sd_bank_portrait(self, resource_id):
        """Whether this shared-bank picture is a portrait SD Portraits draws from Android's bank (Everywhere only: no
        bank portrait's pair is a redesign)."""
        return (self._sd_mode() == 'all' and resource_id in HD_SHARED_CONTENT_RANGE
                and resource_id in self.library.sd_portraits_store().tables['bank_portraits'])

    def _keeps_standard_portrait(self, data):
        """Whether a standard episode's own portrait is drawn as itself rather than its HD twin."""
        mode = self._sd_mode()
        if mode == 'off':
            return False
        from .hd_twins import fingerprint, image_size
        size = image_size(data)
        if not size or max(size) >= 300:                # a background: SD Portraits is portraits only
            return False
        return mode == 'all' or fingerprint(data) in self.library.sd_portraits_store().tables['redesigned']

    def _sd_tint(self, resource_id):
        """SD Background Tints (Extras, with the SD add-on; owner, 2026-11-25): in an HD episode whose story's standard
        release showed this scene tinted (34_Andy_Cannelloni_PI's noir, its green hallway), the HD picture with that tint
        (the twin store's recreated picture, hd_effects), else None. Only the scenes the map lists for this episode
        (`TINTS_OF_EPISODE`): the same HD picture stays as it is in another story."""
        if (not getattr(self.library, 'sd_tints', False) or getattr(self.library, 'game_id', None) != 'shs'
                or self.record.get('variant') != 'hd' or not hasattr(self.library, 'sd_portraits_store')):
            return None
        standard = self.library.sd_portraits_store().tint(self.record.get('id'), resource_id)
        return None if standard is None else self.library.twin_store().twin_by_key(standard)

    def _sd_original(self, data):
        """For an HD episode's portrait, its standard original at twice its size when SD Portraits asks for it, else
        None. The original comes from the player's standard episodes or the SD add-on (hd_twins.SdPortraits)."""
        mode = self._sd_mode()
        if mode == 'off' or self.record.get('variant') != 'hd':
            return None
        from .hd_twins import fingerprint, image_size
        size = image_size(data)
        if not size or size[0] >= 300 or size[1] > 300:
            return None
        store = self.library.sd_portraits_store()
        found = store.original(self.record.get('id'), fingerprint(data))
        if found is None or (mode == 'redesigns' and not found[1]):
            return None
        self._shown_from = found[0]
        return store.scaled(found[0])

    def standard_portrait(self, resource_id):
        """The episode's own portrait (raw bytes) that `read_asset`'s hi-res copy stands in for, so the player can
        show the copy at the size the original fills; None when `read_asset` returns no hi-res copy."""
        if self._hires_portrait(resource_id) is None and self._addon_portrait(resource_id) is None:
            return None
        return self.raw_asset(resource_id)

    def _addon_portrait(self, resource_id):
        """shshd-runtime: a sharper copy of this picture from the game's optional portrait addon (the profile's
        PORTRAIT_ADDON: its id, and the resource holding its map), while the player wants them (library.ch_portraits). No
        episode declares that addon, and a portrait has a different ID in each episode, so the map goes by a hash of the
        picture's bytes; an entry for the hash and the resource comes first, where one picture serves two expressions and
        the addon has one for only one of them. Else None."""
        addon = getattr(GAMES.get(getattr(self.library, 'game_id', None)), 'PORTRAIT_ADDON', None)
        if addon is None or not getattr(self.library, 'ch_portraits', False) or not hasattr(self.library, 'addon'):
            return None
        found = self.library.addon(addon[0])
        if found is None:
            return None
        if resource_id not in self._addon_pictures:
            spec = self.library.portrait_addon_map(addon)
            try:
                key = hashlib.sha1(self.raw_asset(resource_id)).hexdigest()[:20]
            except (ContentError, KeyError, OSError):
                key = None
            self._addon_pictures[resource_id] = spec['resources'].get(f'{key}:{resource_id}', spec['portraits'].get(key))
        target = self._addon_pictures[resource_id]
        return None if target is None else found[1].read(target)

    def dsi_pictures(self):
        """shshd-runtime: {background: DSi picture} when the library holds the DSiWare add-on and every background this
        episode can show has a DSi counterpart (dsi.episode_pictures), else None. Read once per episode."""
        if not hasattr(self, '_dsi_pictures'):
            from .dsi import episode_pictures
            try:
                self._dsi_pictures = episode_pictures(self)
            except (ContentError, KeyError, OSError, ValueError) as error:
                logging.warning('DSi backgrounds unavailable: %s', error)
                self._dsi_pictures = None
        return self._dsi_pictures

    def dsi_translation(self, language=None):
        """shshd-runtime: this episode's lines in `language` (default: the one picked, library.dsi_language) from the
        DSiWare add-on (dsi.Translation), or None: not one of the stories the DSi ported, no add-on, or 'off'."""
        from .dsi import translation
        language = getattr(self.library, 'dsi_language', 'off') if language is None else language
        return translation(self, language)

    def own_languages(self):
        """shshd-runtime: this episode's own translations (episode_languages.py, resource 6), or None. Read once."""
        if not hasattr(self, '_own_languages'):
            from .episode_languages import episode_languages
            try:
                self._own_languages = episode_languages(self.archive)
            except (ContentError, KeyError, OSError) as error:
                logging.warning("This episode's translations cannot be read: %s", error)
                self._own_languages = None
        return self._own_languages

    def episode_translation(self, language=None):
        """shshd-runtime: this episode's lines in `language` (default: the one its record's switch picks, as the library
        holds it: library.shs11_language) from its own record (dsi.Translation), or None ('off', or a language it
        doesn't have)."""
        record = self.own_languages()
        if record is None:
            return None
        if language is None:
            language = getattr(self.library, record['setting'], 'off')
        if language not in record['languages']:
            return None
        made = self.__dict__.setdefault('_own_translations', {})
        if language not in made:
            from .dsi import Translation
            made[language] = Translation(record, language)
        return made[language]

    def dsi_screens(self, picture):
        """shshd-runtime: the (left, right) screens of a DSi picture, as PNG bytes, or None."""
        from .dsi import ADDON, screens
        ids = screens(self, picture)
        found = self.library.addon(ADDON) if ids is not None else None
        if found is None:
            return None
        return tuple(found[1].read(resource) for resource in ids)

    def _optional_art(self, resource_id):
        """shshd-runtime: the picture an optional add-on draws for this one (presentation `optional_art`), while its switch is
        on (the profile's OPTIONAL_ART: switch -> add-on) and the library holds it; else None. The BREW Surviving Hollywood
        Preview's portraits and backgrounds from `shshw` (owner, 2026-11-13)."""
        source = self.optional_art_source(resource_id)
        return None if source is None else source[0].read(source[1])

    def optional_art_source(self, resource_id):
        """shshd-runtime: (the optional add-on's archive, its resource) that draws this picture instead (presentation
        `optional_art`), while its switch is on and the library holds it; else None. The BREW catch game asks it for its board
        and pictures, which it reads from its add-on directly (desktop_brew_catch)."""
        tables = declared(self, 'optional_art')
        if not tables or resource_id < 26000 or not hasattr(self.library, 'addon'):
            return None
        for switch, addon in getattr(GAMES.get(getattr(self.library, 'game_id', None)), 'OPTIONAL_ART', {}).items():
            target = tables.get(addon, {}).get(resource_id)
            if target is None or not getattr(self.library, switch, False):
                continue
            found = self.library.addon(addon)
            if found is not None and target in found[1].entries:
                return found[1], target
        return None

    def _primary_alias(self, resource_id):
        """shshd-runtime: a number the episode aliases to its first required add-on (presentation `aliases`), as that
        add-on's own, so the switches that move its pictures ("'08 Backgrounds") move it too: the Surviving Hollywood
        Preview's dream shows '07's dance floor under a number of its own, which `optional_art` maps to the red carpet.
        Any other number is itself."""
        alias = (declared(self, 'aliases') or {}).get(resource_id)
        if alias is None or resource_id in getattr(self.archive, 'entries', ()) or not self.required_addons \
                or alias[0] != self.required_addons[0][0]:
            return resource_id
        return alias[1]

    def _own_picture(self, resource_id):
        """shshd-runtime: whether an episode made in the Creator holds this picture itself: its primary add-on's switches move
        only the add-on's pictures (feature_pack). A translated episode's pictures are its add-on's, and always move."""
        return declared(self, 'addons') is not None and resource_id in getattr(self.archive, 'entries', ())

    def _brew_08_background(self, resource_id):
        """shshd-runtime: '08's copy of a shared location an '07-badged BREW episode shows, while the player wants '08's
        (library.brew_08_backgrounds; the profile's BREW_08_BACKGROUNDS: pack -> ranges of (first, end, offset): the shared locations, and a
        Classic story's own pictures '08 redrew); else the resource itself."""
        if resource_id < 26000 or not getattr(self.library, 'brew_08_backgrounds', False):
            return resource_id
        ranges = pack_setting(self, 'BREW_08_BACKGROUNDS', ())
        if ranges and self._own_picture(resource_id):
            return resource_id
        for first, end, offset in ranges:
            if first <= resource_id < end and self._bank_archive(resource_id + offset) is not None:
                return resource_id + offset
        return resource_id

    def _java_look(self, resource_id):
        """shshd-runtime: the resource holding the Java '08 demo's copy of a translated BREW episode's addon picture, while the
        player wants that look (library.java_look; the profile's JAVA_LOOK_ART: pack -> how far above it the copy is), or None."""
        if resource_id < 26000 or not getattr(self.library, 'java_look', False):
            return None
        offset = pack_setting(self, 'JAVA_LOOK_ART')
        if offset is None or self._own_picture(resource_id) or self._bank_archive(resource_id + offset) is None:
            return None
        return resource_id + offset

    def _hires_portrait(self, resource_id):
        """shshd-runtime: the resource holding the hi-res copy of a translated episode's portrait, when the player
        wants them (library.hires_portraits, for the packs the switch concerns: HIRES_SWITCH_PACKS) and the episode has
        one: the game profile's TRANSLATED_PORTRAIT_ART, pack -> (first, end, offset), moves portraits in [first, end)
        by offset; a pack whose portraits fill more than one range lists them, ((first, end, offset), ...). Else
        None."""
        profile = GAMES.get(getattr(self.library, 'game_id', None))
        pack = feature_pack(self)
        if not getattr(self.library, 'hires_portraits', False) and pack in getattr(profile, 'HIRES_SWITCH_PACKS', ()):
            return None
        spans = getattr(profile, 'TRANSLATED_PORTRAIT_ART', {}).get(pack)
        if spans is not None and isinstance(spans[0], int):
            spans = (spans,)
        span = next((s for s in spans or () if s[0] <= resource_id < s[1]), None)
        if span is None or self._own_picture(resource_id):
            return None
        offset = getattr(profile, 'MS3_CHARACTER_ART', {}).get(pack)
        if offset is not None and getattr(self.library, 'ms3_characters', False):
            if self._bank_archive(resource_id + offset) is not None:
                return resource_id + offset
        hires = resource_id + span[2]
        return hires if self._bank_archive(hires) is not None else None

    def raw_asset(self, resource_id: int) -> bytes:
        """The episode's own bytes, never substituted (what the twin store is built from). `library.read_asset`
        is not used here for a low id: it silently prefers a verified HD-native upgrade when one is imported
        (ContentLibrary.hd_asset), which is a different, unrelated substitution this must stay clear of."""
        if resource_id >= 26000:
            return self._bank_read(resource_id)
        return self.library.android_asset(resource_id)

    def hd_asset(self, resource_id: int) -> bytes | None:
        return self.library.hd_asset(resource_id)

    def android_asset(self, resource_id: int) -> bytes:
        return self.library.android_asset(resource_id)

    # -- Restore SD Scenes' cut scenes (story_corrections.CUT_SCENES)

    def _cut_scenes_on(self):
        if (not getattr(self.library, 'restore_sd_scenes', False) or getattr(self.library, 'game_id', None) != 'shs'
                or self.record.get('variant') != 'hd'):
            return False
        from .story_corrections import sd_scenes_ready
        return sd_scenes_ready(self.library)

    def _cut_scene_index(self):
        """(add-on archive, {fingerprint: resource}) of the SD add-on's cut-scene resources, found once per add-on file
        from its last resource down (the build puts them there); (None, {}) without the add-on."""
        from .hd_twins import SD_ADDON
        found = self.library.addon(SD_ADDON) if hasattr(self.library, 'addon') else None
        if found is None:
            return None, {}
        record, archive = found
        indexes = self.library.__dict__.setdefault('_cut_scene_indexes', {})
        if record['id'] not in indexes:
            from .hd_twins import fingerprint
            from .story_corrections import CUT_SCENE_RESOURCES, CUT_SCENES
            wanted = {entry['restored'] for scripts in CUT_SCENES.values() for entry in scripts.values()}
            wanted |= {key for numbers in CUT_SCENE_RESOURCES.values() for key in numbers.values()}
            index = {}
            for resource_id in sorted(archive.entries, reverse=True):
                if resource_id < 26000 or len(index) == len(wanted):
                    break
                try:
                    key = fingerprint(archive.read(resource_id))
                except Exception:
                    continue
                if key in wanted:
                    index[key] = resource_id
            indexes[record['id']] = index
        return archive, indexes[record['id']]

    def _cut_scene_resource(self, resource_id):
        """A restored scene's sound or picture the HD episode lacks (story_corrections.CUT_SCENE_RESOURCES), from the SD
        add-on, while Restore SD Scenes is on; else None."""
        if resource_id < 26000:
            return None
        from .story_corrections import cut_scene_resource
        key = cut_scene_resource(table_name(self.record), resource_id)
        if key is None or resource_id in self.archive.entries or not self._cut_scenes_on():
            return None
        archive, index = self._cut_scene_index()
        return archive.read(index[key]) if key in index else None

    def _restored_program(self, resource_id):
        """The HD script rebuilt with a scene HD cut, from the SD add-on (whether or not the switch is on: a save made
        in it loads either way), or None: no entry, another build of the episode, or no add-on holding it."""
        if getattr(self.library, 'game_id', None) != 'shs' or self.record.get('variant') != 'hd':
            return None
        from .story_corrections import cut_scene
        entry = cut_scene(table_name(self.record), resource_id)
        if entry is None or resource_id not in self.archive.entries:
            return None
        kept = self.__dict__.setdefault('_restored_programs', {})
        if resource_id not in kept:
            from .hd_twins import fingerprint
            program = None
            if fingerprint(self.archive.read(resource_id)) == entry['hd']:
                archive, index = self._cut_scene_index()
                if entry['restored'] in index:
                    try:
                        program = decode_program(archive.read(index[entry['restored']]))
                    except ValueError:
                        program = None
            kept[resource_id] = program
        return kept[resource_id]

    def script_as_saved(self, resource_id, script_sha256):
        """The script a save was made with, where it is the shipped one or Restore SD Scenes' rebuilt one (a save keeps
        its script whichever way the switch is now); else None."""
        for program in (self.program(resource_id), self.programs.get(resource_id), self._restored_program(resource_id)):
            if program is not None and digest(program.to_bytes()) == script_sha256:
                return program
        return None

    def program(self, resource_id: int):
        if self._cut_scenes_on():
            restored = self._restored_program(resource_id)
            if restored is not None:
                return restored
        if resource_id not in self.programs:
            # Engine script loading and image-bank selection are different
            # paths: episode scripts in the 25000 range take precedence here.
            try:
                self.programs[resource_id] = decode_program(self.read_asset(resource_id))
            except ValueError as error:
                raise ContentError(f'Cannot load script {resource_id}: {error}') from error
        return self.programs[resource_id]

    def dialogue_layout(self):
        """The dialogue layout, in the other game's look where Story UI chose it (game_look.py: its layout bank, faces
        and geometry, owner 2026-12-09); kept."""
        from .game_look import look_resources
        look = look_resources(self)
        if look is not self:
            return look.dialogue_layout()
        kept = self.__dict__.get('_dialogue_layout')
        if kept is None:
            from .dialogue import DialogueLayout
            kept = self.__dict__['_dialogue_layout'] = DialogueLayout(self)
        return kept
