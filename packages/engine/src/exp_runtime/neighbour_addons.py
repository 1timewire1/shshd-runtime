"""shshd-runtime: the add-ons of another game's library, read only (owner, 2026-12-09; CROSS_GAME_SKINS_PLAN.md S1).

Story UI may dress one game's screens in a skin whose add-on the other game's library holds (High School Story's in
Cause of Death, Claire Hart's in SHS). The other library is never opened as a ContentLibrary for that: opening one makes
its add-ons' manifests take part in its game's tables (addon_features.activate), hashes its apps and may write its
content checks. Only its `library.json` add-on list and the add-ons' own files are read, a resource at a time, as
ContentLibrary.addon_resource reads them.

What's read is kept for as long as the open library is open: the app opens a fresh reader with each library
(Application.open_library), and nothing writes another game's library while one is open (imports, Sync and Data
Management write the open one, or none is open).

A reader stands in for a library where add-on code asks one (addon_features.manifests: `game_id`, `addons`,
`addon_resource`), so the other game's manifests are read as that game's.
"""
import json
import logging
from pathlib import Path
import re

from .addons import IDENTIFIER
from .exp import ContentError, file_index, read_file_resource
from .games import PROFILES


class NeighbourAddons:
    """Another game's library's add-ons (`directory`: that library's folder), read lazily."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self._loaded = False
        self._game_id = None
        self._addons = []
        self._hd_ipa = False
        self._indexes = {}

    def _load(self):
        if self._loaded:
            return
        self._loaded = True
        try:
            manifest = json.loads((self.directory / 'library.json').read_text(encoding='utf-8'))
            self._game_id = PROFILES[manifest['profile']][0]
            self._hd_ipa = bool(manifest.get('hd_ipa'))
        except FileNotFoundError:
            return                              # (that game isn't installed: nothing to say)
        except (OSError, ValueError, KeyError, TypeError) as error:
            logging.warning('Add-ons of %s could not be read: %s', self.directory, error)
            return
        records = manifest.get('addons', [])
        if not isinstance(records, list):
            return
        names = [record.get('addon') for record in records if isinstance(record, dict)]
        self._addons = [record for record in records if self._valid(record) and names.count(record['addon']) == 1]

    @staticmethod
    def _valid(record):
        sha = record.get('sha256') if isinstance(record, dict) else None
        return (isinstance(sha, str) and re.fullmatch('[0-9a-f]{64}', sha) is not None
                and record.get('file') == f'content/{sha}.exp'
                and isinstance(record.get('addon'), str) and IDENTIFIER.fullmatch(record['addon']) is not None)

    @property
    def game_id(self):
        """The other library's game ('shs', 'cod'), or None if its library.json can't be read."""
        self._load()
        return self._game_id

    @property
    def has_hd_ipa(self):
        """Whether the other library holds SHS HD's iPad bundle (its library.json's `hd_ipa`): Story UI offers SHS HD's
        look in Cause of Death only then (CROSS_GAME_SKINS_PLAN.md S4)."""
        self._load()
        return self._hd_ipa

    @property
    def addons(self):
        """Its add-on records (library.json's), the malformed ones left out."""
        self._load()
        return self._addons

    def _path(self, addon_id):
        record = next((a for a in self.addons if a['addon'] == addon_id), None)
        return None if record is None else (record['id'] if 'id' in record else record['sha256'],
                                             self.directory / record['file'])

    def addon_has(self, addon_id: str, resource_id: int) -> bool:
        found = self._path(addon_id)
        if found is None:
            return False
        try:
            index = self._indexes.get(found[0])
            if index is None:
                # (not setdefault(key, file_index(...)): that read the file's index again at every question, ten a frame
                # in the pause menu's Story UI list: 22 ms a frame on the g54, 2026-12-10)
                index = self._indexes[found[0]] = file_index(found[1])
            return resource_id in index
        except (ContentError, OSError):
            return False

    def addon_resource(self, addon_id: str, resource_id: int) -> bytes | None:
        found = self._path(addon_id)
        if found is None:
            return None
        try:
            return read_file_resource(found[1], resource_id)
        except (ContentError, OSError):
            return None

    def addon_json(self, addon_id: str, resource_id: int):
        """An add-on's JSON resource, parsed once (shared: callers must not change it), or None."""
        found = self._path(addon_id)
        if found is None:
            return None
        cache = self.__dict__.setdefault('_addon_json', {})
        key = found[0], resource_id
        if key not in cache:
            data = self.addon_resource(addon_id, resource_id)
            try:
                cache[key] = json.loads(data) if data else None
            except (ValueError, UnicodeError) as error:
                logging.warning('%s resource %s is not valid JSON: %s', addon_id, resource_id, error)
                cache[key] = None
        return cache[key]
