"""The HD picker's data: rows of episodes, their previews, and saved-game screenshots.

Rows come from episode_index.py; this module binds them to a library, its release variants and its images.
"""
from collections import OrderedDict
from dataclasses import dataclass
from io import BytesIO
import logging
import threading

from . import graphics as pygame

from . import episode_thumbnails
from .content import ContentError, is_bundled
from .hd_scale import S
from .episode_dates import RELEASE_DATES, REDUNDANT_BUNDLES, VOTE_PACKAGES
from .episode_sorting import (ALPHABETICAL, CATEGORIES, COD_NUMBERING, FAVORITES, FULLY, NOT_STARTED, PARTLY, READING, RECENT, SORTS,
                              STARTED, TROPHIES, UNREAD, alphabetical_rows, favorite_rows, reading_order_rows, trophy_rows, unread_rows)
from . import unread
from .games import GAMES, game_id
from .episode_index import (HD, PickerRow, STANDARD, build_chronological_rows, build_rows, category_labels,
                            duplicates, episode_label, format_airdate, resolve_variants)
from .addon_features import game_table

DSI_TAG, DSI_MARK = 'SHSDSI', 'DSi'     # the list view's tag for episodes with the DSi's backgrounds (dsi_mark)
TILE_PIXELS = (216 * S, 290 * S)  # the 216 x 290 point tile at the menus' scale (hd_scale)
PREVIEWS_KEPT = 80                # the tiles whose pictures stay in memory (each up to 1 MB): several screens of them


@dataclass(frozen=True)
class EpisodeInfo:
    """The episode info card (this fork): the picker's own title and airdate, the store's description and price."""
    title: str
    description: str
    airdate: str | None
    price: str | None
    played: str | None = None       # G4 (owner, 2026-11-29): 'Last played: ...' (F3's record), or None
    seen: str | None = None         # ROADMAP 3.59: 'Lines seen: 62%' once a line is read (unread.py's count), or None
    rounds: str | None = None       # its record id where the card's Mini-Games button opens its rounds (episode_rounds.py)


def library_variants(library, prefer):
    """(resolve_variants, duplicates) of the library's episodes: kept on the library while its episodes stay the same
    (episodes_key), since every list made from one library asks the same (All Episodes makes 13 of them: about 0.3 s of its
    opening on the g54, profiled, 2026-12-10). Both are read, never changed, by the lists."""
    key = library.episodes_key() if hasattr(library, 'episodes_key') else None
    kept = getattr(library, '_list_variants', None)
    if key is not None and kept is not None and kept[0] == (key, prefer):
        return kept[1]
    records = library.episodes
    answer = resolve_variants(records, library.catalog), duplicates(records, prefer, bundled=is_bundled)
    if key is not None:
        try:
            library._list_variants = ((key, prefer), answer)
        except AttributeError:
            pass
    return answer


def list_title(library, record, title_language='en'):
    """An episode's title as the lists show it, its own game's way and in the language chosen (Up Next's row too)."""
    if getattr(library, 'game_id', None) == 'cod':
        from .cod import episodes as cod
        return cod.label(record, bundled=is_bundled)
    own = (record.get('languages') or {})
    language = getattr(library, own.get('setting', ''), 'off') if own else 'off'
    if language != 'off' and getattr(library, 'hd_ipa', None) is not None and own.get('titles', {}).get(language):
        # shshd-runtime: an episode carrying its own translations (resource 6: SHS '11's Italian), under its title in
        # the language its switch picks (owner, 2026-11-17).
        return own['titles'][language]
    language = getattr(library, 'dsi_language', 'off')
    if language != 'off' and getattr(library, 'hd_ipa', None) is not None:
        # shshd-runtime: a story the DSiWare game ported, under its title in the DSi's language (owner, 2026-11-15).
        from .dsi import episode_title
        title = episode_title(library, record, language)
        if title is not None:
            return title
    return episode_label(record, title_language)


class PickerModel:
    def __init__(self, library, *, mega_label='Mega Packs', novel_label='Special SHS Novel Content',
                chronological=False, title_language='en', keep=None, grid=None, airdates=None, sort=None, played=None,
                trophies=None, reading=None, grid_sorts=False, favorites=None):
        """`sort`: On Demand's sort (episode_sorting.SORTS; owner, 2026-12-05), for a game's own list by category (not
        Now Airing or an add-on game's grid; SHS's and, since COD_SPLIT_SORT_PLAN.md, CoD's), with `played` ({id: when}, Application.played_times) for Recently
        Played, `trophies` ((earned ids, eligible ids)) for Trophies, and `reading` ((the read lines, {id: keys}; the
        ids played), Application.unread_reading) for Unread; None or 'categories' lists the categories as before.
        `favorites`: the starred ids (Application.favorite_ids), for Favorites (ROADMAP 3.84), as they were when the list
        was built: a star tapped stays in its place until the list is opened again.
        `grid_sorts`: an add-on game's list (`grid`, game_chooser.game_list_rows) takes the sort too (owner,
        2026-12-06)."""
        self.library = library
        # ROADMAP 3.65's counts (unread.py), made on the library's background worker as the rows ask for them
        self._percents = {}
        self.reading, self.unread_waiting = reading, set()
        self.title_language = title_language
        self.mega_label = mega_label
        self.chronological = chronological
        self.prefer = HD if library.hd_ipa is not None else STANDARD
        records = library.episodes
        self.variants, hidden = library_variants(library, self.prefer)
        self.records = [r for r in records if r['id'] not in hidden]
        if keep is not None:
            # shshd-runtime: a game's episodes alone (owner, 2026-11-28): the add-on game the library is opened as, or
            # SHS's / CoD's own without their add-on games' (Application.episode_filter, game_chooser.py)
            self.records = [r for r in self.records if keep(r)]
        self.cod = self.store = None
        if getattr(library, 'game_id', None) == 'cod':
            # Cause of Death's own categories and dates in the same picker (cod/episodes.py).
            from .cod import episodes as cod
            self.cod = cod
            try:
                # 1.4.7's store listing, when imported: each episode's description and price (cod/store.py).
                from .store_listing import Store
                listing = library.store_listing()
                self.store = Store(listing) if listing is not None else None
            except (ContentError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                logging.warning('Store listing unavailable: %s', error)
            self.rows = (cod.build_airing_rows(self.records) if chronological
                         else cod.build_rows(self.records, library.catalog, bundled=is_bundled))
            self._categories = cod.category_labels(self.records, library.catalog, bundled=is_bundled)
        self.read_descriptions(library)
        if self.cod is not None:
            pass
        elif chronological:
            self.rows = build_chronological_rows(self.records, RELEASE_DATES, redundant_bundles=REDUNDANT_BUNDLES,
                                                 vote_packages=VOTE_PACKAGES)
            self._categories = category_labels(self.records, self.variants, library.catalog, mega_label=mega_label,
                                               novel_label=novel_label, bundled=is_bundled)
        else:
            self.rows = build_rows(self.records, self.variants, library.catalog, mega_label=mega_label,
                                   novel_label=novel_label, bundled=is_bundled)
        if grid is not None:
            self.rows = grid(self.rows)                 # (an add-on game's tile grid: game_chooser.game_grid_rows)
        self.airdates = airdates                        # (an add-on game's own: game_chooser.air_dates)
        self.recent = None                              # (F3: Recently Played's {id: last played}, set by Application)
        self.sort, self.away = None, None
        self.grid_sorted = grid is not None and grid_sorts
        # (an add-on game's one header-less list: its Categories is called All Episodes, episode_sorting.sort_name)
        self.flat_list = self.grid_sorted and not any(row.title for row in self.rows)
        if sort in SORTS and not chronological and (grid is None or grid_sorts):
            self.sort = sort
            self.trophy_sets = trophies or (frozenset(), frozenset())
            self.starred = frozenset(favorites or ())
            self._sorted_rows(sort, played or {}, mega_label, novel_label)
        self.story_order = None                         # (Story Order's name, and {id: its list's name}: Application)
        self.story_labels = None
        self.by_id = {r['id']: r for r in self.records}
        self.position = {r['id']: (row, column) for row, entry in enumerate(self.rows)
                         for column, r in enumerate(entry.episodes)}
        self._previews = OrderedDict()  # {record id: its picture}, the last PREVIEWS_KEPT asked for
        self._preview_lock = threading.Lock()
        self._wanted = {}               # {record id: record} for the background thread, the newest asked for first
        self._dsi_wanted, self._dsi_thread = {}, None     # episodes the DSi tag waits on (dsi_mark)
        self._decoded = {}              # {record id: an image it finished, not yet in `_previews`}
        self._decoding = None           # the record id it has in hand; None once a forget_preview outdates that
        self._decoder = None
        self._has_info, self._has_rounds = {}, {}
        # The standard-edition marker only says something when HD episodes sit beside them.
        self.mixed = self.prefer == HD and any(self.variants[r['id']] == HD for r in self.records)

    def _sorted_rows(self, sort, played, mega_label, novel_label):
        """On Demand's rows in another sort than its categories (episode_sorting.py): A-Z by the titles as shown, Recently
        Played (the played first, newest first, then Not Played Yet: game_chooser.recently_played_rows), or Reading Order
        (by storyline, with `away` naming the storyline of an episode listed outside its own)."""
        if sort == CATEGORIES:
            return
        if self.grid_sorted:
            # an add-on game's rows name its own lists by kind (High School Story's), where it has them
            self._categories = {record['id']: row.title for row in self.rows for record in row.episodes if row.title}
        elif self.cod is None:
            self._categories = category_labels(self.records, self.variants, self.library.catalog,
                                               mega_label=mega_label, novel_label=novel_label, bundled=is_bundled)
        if sort == ALPHABETICAL:
            self.rows = alphabetical_rows(self.records, self.label,
                                          *(() if self.cod is None else (COD_NUMBERING,)))
        elif sort == RECENT:
            from .game_chooser import recently_played_rows
            self.rows = recently_played_rows(self.rows, played)
            self.recent = played
        elif sort == TROPHIES:
            self.rows = trophy_rows(self.rows, *self.trophy_sets)
        elif sort == FAVORITES:
            self.rows = favorite_rows(self.rows, self.starred)
        elif sort == UNREAD:
            self.rows = unread_rows(self.rows, self.unread_status)
        elif sort == READING and self.cod is not None:
            # Cause of Death's: a header per Volume, the Claire Hart cases last, a row per game (cod/reading_order.py)
            from .cod.reading_order import READING_ORDER, STORYLINES
            self.rows, self.away = reading_order_rows(
                self.records, self.cod.RELEASE_DATES, order=READING_ORDER, storylines=STORYLINES, opens=lambda storyline: True,
                titled=str, legacy_label=lambda record: record.get('category') or 'Legacy Game Episodes')
        elif sort == READING:
            self.rows, self.away = reading_order_rows(self.records, RELEASE_DATES, redundant_bundles=REDUNDANT_BUNDLES,
                                                      mega_label=mega_label)

    def mark(self, record):
        """The tile's or row's tag, or None: an episode translated from another SHS game's (the game profile's
        LEGACY_GAMES badge, "NR"), else the standard-edition "SD" (is_standard). An add-on game's lists and grid tag
        none of their episodes (owner, 2026-11-28: every one is that game's), so a translation shows neither."""
        legacy = game_table(game_id(self.library), 'LEGACY_GAMES', {}).get(record.get('legacy'))
        if self.airdates is not None:                   # (opened as an add-on game: Application.ensure_picker)
            return None if legacy is not None or record.get('legacy') else ('SD' if self.is_standard(record) else None)
        if legacy is not None:
            return legacy['badge']
        return 'SD' if self.is_standard(record) else None

    def dsi_mark(self, record):
        """The DSi tag of an episode that shows the DSiWare add-on's backgrounds while "DSi Backgrounds" is on (list view
        only; owner, 2026-11-15), else None. An episode not yet measured gets none until a background thread has found
        whether it qualifies (dsi.measure: about 0.1 s an episode on a PC), which the library then keeps."""
        if self.cod is not None or not getattr(self.library, 'dsi_backgrounds', False):
            return None
        from . import dsi
        qualifies = dsi.known(self.library, record)
        if qualifies is None:
            with self._preview_lock:
                if record['id'] not in self._dsi_wanted:
                    self._dsi_wanted[record['id']] = record
                if self._dsi_thread is None:
                    self._dsi_thread = threading.Thread(target=self._measure_wanted, name='episode-dsi', daemon=True)
                    self._dsi_thread.start()
            return None
        return DSI_MARK if qualifies else None

    def count(self, record):
        """An episode's unread.Count, or None until it's made: then a background thread counts it (about 70 ms an episode
        on a PC, most of it reading the file), and the library keeps it."""
        found = unread.known(self.library, record)
        if found is None:
            unread.request(self.library, record)
        return found

    @property
    def counted(self):
        """Counts the library has made in the background (the list's row cache redraws for each)."""
        return unread.made(self.library)

    def read_percent(self, record, keys):
        """A row's percentage read (owner, 2026-12-06, from a tester's idea; ROADMAP 3.65): 0 to 99 once a line of the
        episode is read and while some of it is left, else None: not started, fully read, a story whose lines
        aren't counted (unread.counted), or not counted yet (`count`)."""
        if not keys or not unread.counted(record):
            return None
        held = self._percents.get(record['id'])
        if held is not None and held[0] == len(keys):
            return held[1]
        count = self.count(record)
        if count is None:
            return None
        value = unread.percent(*unread.progress(count, keys)) if count.total else 100
        value = None if value >= 100 else value
        self._percents[record['id']] = (len(keys), value)
        return value

    def unread_status(self, record):
        """Unread's group for an episode (episode_sorting.unread_rows): Partly or Fully Read by its count, Started when
        played but not counted (Fall '06 or Surviving Hollywood, or played only before lines were recorded), else Not Started. One not
        counted yet waits in Partly Read (`unread_waiting`) until the app builds the list again."""
        lines, played = self.reading or ({}, frozenset())
        keys = lines.get(record['id'])
        if not keys:
            return STARTED if record['id'] in played else NOT_STARTED
        if not unread.counted(record):
            return STARTED
        count = self.count(record)
        if count is None:
            self.unread_waiting.add(record['id'])
            return PARTLY
        if not count.total:
            return STARTED
        read, total = unread.progress(count, keys)
        return FULLY if read >= total else PARTLY

    def unread_settled(self):
        """Whether every episode Unread put in Partly Read for want of its count is counted now."""
        return all(unread.known(self.library, self.by_id[i]) is not None for i in self.unread_waiting if i in self.by_id)

    _waited_at = None

    def unread_due(self):
        """Whether the list is to be built again: some episodes waited for their counts, and now all are in. Asked every
        frame, so it looks only when another count was made (audit FXP-6: the list was built again each frame until then)."""
        if not self.unread_waiting or self.counted == self._waited_at:
            return False
        self._waited_at = self.counted
        return self.unread_settled()

    def _measure_wanted(self):
        from . import dsi
        while True:
            with self._preview_lock:
                if not self._dsi_wanted:
                    self._dsi_thread = None
                    return
                _, record = self._dsi_wanted.popitem()
            dsi.measure(self.library, record)

    def dsi_mark_color(self):
        """The DSi tag's colour (the profile's LEGACY_GAMES 'SHSDSI')."""
        legacy = game_table(game_id(self.library), 'LEGACY_GAMES', {}).get(DSI_TAG)
        return None if legacy is None else legacy['color']

    def mark_color(self, record):
        """A legacy game's own colour for its tag (LEGACY_GAMES), else None."""
        legacy = game_table(game_id(self.library), 'LEGACY_GAMES', {}).get(record.get('legacy'))
        return None if legacy is None else legacy['color']

    def is_standard(self, record):
        """Whether the tile gets the standard-edition marker."""
        # Episodes bundled in the APK (Football Star ...) play with the HD bundle's art and minigames, so they are
        # not marked whichever release their script came from.
        if not (self.mixed and self.variants.get(record['id']) == STANDARD and not is_bundled(record)):
            return False
        if self.library.hd_art_mode == 'off':
            return True
        # With HD art substitution on, an episode whose own coverage cache (tools/build_hd_coverage.py) says every
        # one of its pictures already has an HD twin plays with nothing left looking lower-resolution, so the
        # marker would only be noise; one still missing some keeps it. An unmeasured episode keeps the marker too
        # (this player's own addition; an unmeasured cache must not silently claim full coverage). The cache's own
        # "total" is only what one sample walk found (see build_hd_coverage.py), so this is a lower-bound claim,
        # not a guarantee against a branch the walk never reached.
        coverage = self.library.twin_store().coverage(record['id'])
        return not (coverage is not None and coverage[0] > 0 and coverage[1] == coverage[0])

    def label(self, record):
        return list_title(self.library, record, self.title_language)

    def subtitle(self, record):
        """The list views' second line under a title: category and airdate for Now Airing (its rows aren't
        grouped by category, so each one names its own), or just the airdate for Episodes On Demand (its own
        header already names the category). The date itself is external research with no native source --
        see `episode_dates.py` -- and is left out for a title that research hasn't dated (none currently)."""
        # A translated episode shares its smartphone twin's title, not its airdate (shshd-runtime).
        if getattr(self, 'story_labels', None) is not None:
            return self.story_labels.get(record['id'], '')     # (Story Order's rows: which list each is in)
        if self.recent is not None:
            # F3 (owner, 2026-11-29): Recently Played's rows say when each was last played
            when = self.recent.get(record['id'])
            if when is None:
                return ''
            import time
            return 'Played ' + format_airdate(time.strftime('%Y-%m-%d', time.localtime(when)))
        airdate = self.airdate(record)
        if self.sort == READING and record['id'] in self.away:
            # Reading Order: an episode listed outside its storyline names it (else its category), and its airdate
            label = self.away[record['id']] or self._categories.get(record['id'], '')
            return ' - '.join(part for part in (label.upper(), airdate) if part)
        if self.sort in (ALPHABETICAL, TROPHIES, UNREAD):  # (their rows mix categories: each names its own)
            return ' - '.join(part for part in (self._categories.get(record['id'], '').upper(), airdate) if part)
        if not self.chronological or self.airdates is not None:
            return airdate                              # (an add-on game names no categories: owner, third pass 1)
        category = self._categories.get(record['id'], '').upper()
        if category and airdate:
            return f'{category} - {airdate}'
        return category or airdate

    # G4: {library id: when last played} (Application.played_times), asked as a card opens; the application binds it
    played_times = staticmethod(lambda: {})
    # ROADMAP 3.59: {library id: read-lines keys} (the player's F4 record), asked as a card opens; the application binds it
    read_lines = staticmethod(lambda: {})

    def info(self, record):
        """The episode's info card (card_info), with when it was last played (G4; owner, 2026-11-29), or None."""
        card = self.card_info(record)
        if card is None:
            return None
        from dataclasses import replace
        if self.has_rounds(record):
            card = replace(card, rounds=record['id'])
        seen = self.lines_seen(record)
        if seen is not None:
            card = replace(card, seen=seen)
        when = (self.played_times() or {}).get(record['id'])
        if when is None:
            return card
        import time
        return replace(card, played='Last played: ' + format_airdate(time.strftime('%Y-%m-%d', time.localtime(when))))

    def lines_seen(self, record):
        """ROADMAP 3.59 (brainstorm, 2026-11-29): 'Lines seen: 62%' on the card, by the count the row's percentage uses
        (its lines and answers), once a line of it is read; 100% once all of it is. None for a story whose lines aren't
        counted, or not counted yet."""
        keys = (self.read_lines() or {}).get(record['id'])
        if not keys or not unread.counted(record):
            return None
        count = self.count(record)
        if count is None or not count.total:
            return None
        return f'Lines seen: {unread.percent(*unread.progress(count, keys))}%'

    def card_info(self, record):
        """The episode's info card, or None. With an imported store listing (CoD's mtxprods), from the episode's own
        store product (the On Demand copy before the Now Airing one; a Volume bundle's own set product); Volume One,
        the base game, was never sold: its card is the App Store listing's text, free (cod/store.py). Otherwise, in
        any game, the episode's own description (resource 8, episode_info.py: Claire Hart's cases, a Creator
        project's), in the player's language where it carries one, with the price it declares, if any (owner,
        2026-11-29: Claire Hart's Pogo gems), or else one of ours or an imported file's (`other_description`)."""
        product = None
        if self.store is not None and self.cod is not None:
            from .cod.store import VOLUME_ONE_DESCRIPTION, price_label
            if record.get('builtin') == 'volume-one':
                date = self.cod.RELEASE_DATES.get(record['titles'][0])
                return EpisodeInfo(self.label(record), VOLUME_ONE_DESCRIPTION,
                                   f'Airdate: {format_airdate(date)}' if date else None, 'Free')
            product = self.store.product(record)
        if product is not None:
            date = self.cod.RELEASE_DATES.get(record['titles'][0])
            return EpisodeInfo(self.label(record), (product.get('desc') or '').strip() or self.other_description(record) or '',
                               f'Airdate: {format_airdate(date)}' if date else None, price_label(product))
        from .episode_info import described
        description = described(record, self.title_language) or self.other_description(record)
        if description is None:
            # (one with mini-games has a card for them: its dates, how much of it is read and the button; owner, 2026-12-30)
            if not self.has_rounds(record):
                return None
            from .episode_rounds import described_rounds
            return EpisodeInfo(self.label(record), described_rounds(self.library, record), self.airdate(record), None)
        return EpisodeInfo(self.label(record), description, self.airdate(record), record.get('price') or None)

    descriptions = split_descriptions = game_descriptions = addon_descriptions = {}     # (read_descriptions)

    def read_descriptions(self, library):
        """The descriptions the app has for its games' episodes (owner, 2026-12-30): SHS's own and CoD's by English title, the
        add-on games' by their tag, then title, and an add-on's for its own (its manifest's `descriptions`) by pack, then
        episode id. SHS's come from an imported file (`shs_mtxprods`) where it has the title; CoD's stand in for its store
        listing."""
        game = getattr(library, 'game_id', None)
        if game not in ('shs', 'cod'):
            return
        from .addon_features import game_table
        from .game_chooser import addon_packs
        self.addon_packs = addon_packs(game)
        self.addon_descriptions = game_table(game, 'EPISODE_DESCRIPTIONS', {}) or {}
        try:
            if game == 'cod':
                from .cod.episode_descriptions import DESCRIPTIONS
                self.descriptions = DESCRIPTIONS
                return
            from .shs.addon_descriptions import DESCRIPTIONS as GAMES_OWN
            from .shs.episode_descriptions import DESCRIPTIONS, SPLIT_DESCRIPTIONS
            self.descriptions, self.split_descriptions, self.game_descriptions = DESCRIPTIONS, SPLIT_DESCRIPTIONS, GAMES_OWN
            from .store_listing import TitleStore
            listing = library.store_listing()
            self.store = TitleStore(listing) if listing is not None else None
        except (ImportError, ContentError, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            logging.warning('Episode descriptions unavailable: %s', error)

    addon_packs = frozenset()

    def other_description(self, record):
        """What the card says of an episode that doesn't describe itself (read_descriptions), or None: an add-on game's
        episode only what is written for that game, and a Creator story nothing, whatever its title."""
        from .episode_info import from_creator
        from .game_chooser import is_addon_episode
        title = record['titles'][0]
        text = self.addon_descriptions.get(record.get('pack_id'), {}).get(record.get('episode_id'))
        if text or is_addon_episode(record, self.addon_packs):
            return text or self.game_descriptions.get(record.get('legacy'), {}).get(title)
        if from_creator(record.get('pack_id')):
            return None
        if self.store is not None and self.cod is None:
            product = self.store.product(record)
            text = str(product.get('desc') or '').strip() if product else ''
        return text or record.get('split') and self.split_descriptions.get(title) or self.descriptions.get(title)

    def airdate(self, record):
        """'Airdate: ...' as the lists show it (an add-on game's own dates, else the game's), or None."""
        if self.airdates is not None:
            date = self.airdates.get(record['id'])
        else:
            date = None if record.get('legacy') else (self.cod.RELEASE_DATES if self.cod else RELEASE_DATES).get(
                record['titles'][0])
        return f'Airdate: {format_airdate(date)}' if date else None

    def has_info(self, record):
        if record['id'] not in self._has_info:
            self._has_info[record["id"]] = self.card_info(record) is not None   # (not the played time: G4)
        return self._has_info[record['id']]

    def has_rounds(self, record):
        if record['id'] not in self._has_rounds:
            from .episode_rounds import has_rounds
            self._has_rounds[record['id']] = has_rounds(self.library, record)
        return self._has_rounds[record['id']]

    def preview(self, record):
        """The episode's preview as a 432 x 580 surface: the app's own image, else the generated title card, else
        the app's placeholder, else a flat card."""
        cached = self._kept_preview(record['id'])
        if cached is not None:
            return cached
        return self._keep_preview(record, self._decode_preview(record))

    def _kept_preview(self, record_id):
        cached = self._previews.get(record_id)
        if cached is not None:
            self._previews.move_to_end(record_id)
        return cached

    def preview_soon(self, record):
        """preview(), without the wait: None until the background thread has it. A phone took 34 ms a tile, on the
        drawing thread a freeze of 200 ms at each new row."""
        cached = self._kept_preview(record['id'])
        if cached is not None:
            return cached
        with self._preview_lock:
            image = self._decoded.pop(record['id'], False)
        if image is not False:
            return self._keep_preview(record, image)
        self.want_preview(record)
        return None

    _waiting = None

    def waiting_preview(self):
        """What a tile shows until preview_soon has its preview: SHS's placeholder, else the flat card (Cause of Death
        always: that picture is SHS's, owner 2026-11-03). One surface, decoded once, for them all."""
        if self._waiting is None:
            image = None
            try:
                data = episode_thumbnails.missing_preview(self.library) if self.cod is None else None
                image = pygame.image.load(BytesIO(data)) if data else None
            except (pygame.error, OSError, ValueError):     # (ValueError: an archive already closed)
                image = None
            if image is not None and image.get_size() != TILE_PIXELS:
                image = pygame.transform.smoothscale(image, TILE_PIXELS)
            if image is None:
                image = pygame.Surface(TILE_PIXELS)
                image.fill((70, 78, 100))
            self._waiting = image.convert()
        return self._waiting

    def want_preview(self, record):
        """Ask the background thread for a preview, ahead of those asked for earlier."""
        record_id = record['id']
        if record_id in self._previews:
            return
        with self._preview_lock:
            if record_id in self._decoded or record_id == self._decoding:
                return
            self._wanted.pop(record_id, None)
            self._wanted[record_id] = record
            while len(self._wanted) > PREVIEWS_KEPT:        # (tiles long scrolled past: asked for again if shown)
                self._wanted.pop(next(iter(self._wanted)))
            if self._decoder is None:           # it ends when it runs out, so a picker left behind holds no thread
                self._decoder = threading.Thread(target=self._decode_wanted, name='episode-previews', daemon=True)
                self._decoder.start()

    def _decode_wanted(self):
        while True:
            with self._preview_lock:
                if not self._wanted:
                    self._decoder = None
                    return
                record_id, record = self._wanted.popitem()
                self._decoding = record_id
            try:
                image = self._decode_preview(record)
            except Exception as error:          # a library let go under it, say: the flat card
                logging.warning('Episode preview cannot be read: %s', error)
                image = None
            with self._preview_lock:
                if self._decoding == record_id:
                    self._decoded[record_id] = image
                    while len(self._decoded) > PREVIEWS_KEPT:
                        self._decoded.pop(next(iter(self._decoded)))
                self._decoding = None

    def _decode_preview(self, record):
        """The preview at the tile's size, unconverted, or None. Takes no display state: the background thread runs it."""
        library, image = self.library, None
        for load in (lambda: episode_thumbnails.bundled_preview(library, record),
                     lambda: self._read(episode_thumbnails.thumbnail_path(library, record)),
                     lambda: episode_thumbnails.missing_preview(library)):
            try:
                data = load()
                image = pygame.image.load(BytesIO(data)) if data else None
            except (pygame.error, OSError):
                image = None
            if image is not None:
                break
        if image is not None and image.get_size() != TILE_PIXELS:
            image = pygame.transform.smoothscale(image, TILE_PIXELS)
        return image

    def _keep_preview(self, record, image):
        if image is None:
            image = pygame.Surface(TILE_PIXELS).convert()
            image.fill((70, 78, 100))
        else:
            image = image.convert()
        self._previews[record['id']] = image
        self._previews.move_to_end(record['id'])
        while len(self._previews) > PREVIEWS_KEPT:
            self._previews.popitem(last=False)
        return image

    def release_previews(self):
        """Let every picture go (a device short of memory); a tile shown again reads its own."""
        self._previews.clear()
        with self._preview_lock:
            self._decoded.clear()

    @staticmethod
    def _read(path):
        return path.read_bytes() if path.is_file() else None

    def forget_preview(self, record_id):
        self._previews.pop(record_id, None)
        with self._preview_lock:
            self._decoded.pop(record_id, None)
            self._wanted.pop(record_id, None)
            if self._decoding == record_id:
                self._decoding = None
