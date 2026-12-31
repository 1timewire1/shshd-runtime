"""Up Next (ROADMAP 3.80; owner, 2026-12-28): the episode the end-of-episode window offers after the one just finished.

SHS and Cause of Death go by Reading Order (episode_sorting.reading_order_rows): each season runs on into the next, with the
side stories where they are read. The exceptions (`READ_THROUGH`; owner, 2026-12-30) are the Football episodes, Magic School
and Battle of the Schools: stories of their own, spread through the order by date. Each is read through from where its first
part is (Magic School between two eras, Battle of the Schools after the Series Finale), its last part goes back to the main
stories, and those pass over the rest of it. An add-on game goes by its own Episodes On Demand list, High School Story by
its Story Order. Surviving Hollywood and the Xbox 360 prototype offer none (owner).

An episode with a place in its order has a next one even where it is never offered itself (a vote package, a set sold again
after its episodes, a Clique Story): it was picked out of turn, so what follows is the first one after its place not
finished yet. One with no place (a demo) has none.

An episode made in the Creator goes by its series: the next part, by episode number (creator_series.py; owner, 2026-12-28).
"""
from io import BytesIO
import logging

from . import graphics as pygame
from . import motion
from .backdrop_slices import pan_box
from .content import ContentError
from .creator_series import next_part
from .episode_dates import REDUNDANT_BUNDLES, VOTE_PACKAGES
from .episode_index import USER_CREATED_LABEL
from .episode_picker import PickerModel
from .episode_sorting import READING
from .hd_scale import S
from .menu_engine import CUSTOM_ACTIONS, CUSTOM_MENUS, ENGINE, Action
from .pack_split import tables

NO_GAMES = frozenset({'shw', 'x360'})
# High School Story's lists (its add-on's `episode_groups`) that are offered, and those with no place in its order. Whom to
# date is the player's pick, and many of the Events are one year's holiday specials (owner, 2026-12-28).
OFFERED_LISTS = {'hss': frozenset({'Main Story', 'Side Stories', 'Guest Stories'})}
UNPLACED_LISTS = {'hss': frozenset({'Extras'})}
# SHS's own never offered: ballots, not stories (owner, 2026-12-28 and 30)
BALLOTS = VOTE_PACKAGES | {'Story Vote Ticket'}
# (pack id, episode id) never offered: '08's quizzes, '07's M.A.S.H. packs, New Rules' Train That Brain!...
NEVER = frozenset({(31000, 9001), (31000, 9002), (31000, 9003), (31300, 23)} | {(31100, n) for n in range(76, 82)})
# ...and those with no place either: '07's Surviving Hollywood Preview, New Rules' '11 demos, King of Diss Lite and arena test.
UNPLACED = frozenset({(31100, 73), (31300, 48), (31300, 100), (31300, 200)})


def key_of(record):
    return record.get('pack_id'), record.get('episode_id')


class Order:
    """A game's episodes in the order they're read: `records`; `offered`, the ids Up Next may offer; `after`, {id: where in
    `records` the search for its next one starts}, for every episode with a place; and `closing`, the ids after which it goes
    back to a story left off, so on to the first one not finished."""

    def __init__(self, records, offered, after, closing=frozenset()):
        self.records, self.offered, self.after, self.closing = records, offered, after, closing


def _read_through(records):
    """`records` with each story of READ_THROUGH in one piece, at the place it gives or its first held part's; the ids of its
    parts, and of each one's last part."""
    from .episode_reading_order import READ_THROUGH, READING_ORDER
    places = {title: index for index, title in enumerate(READING_ORDER)}
    moved, last = set(), set()
    for titles, place in READ_THROUGH.items():
        parts = sorted((r for r in records if r['titles'][0] in titles), key=lambda r: titles.index(r['titles'][0]))
        if len(parts) > 1 or parts and place is not None:
            place = places[place or parts[0]['titles'][0]]
            ids = {r['id'] for r in parts}
            records = [r for r in records if r['id'] not in ids]
            at = next((index for index, r in enumerate(records)
                       if r['id'] not in moved and places.get(r['titles'][0], -1) > place), len(records))
            records[at:at] = parts
            moved |= ids
            last.add(parts[-1]['id'])
    return records, moved, frozenset(last)


def _bundle_place(title, records, moved):
    """Where the episodes of a set sold again end in `records`: past the last one read up to its season's end ('Set 10: The
    Spartan Games' is The New Girl's 'Season 11: The Spartan Games'), whether or not the library holds them. (`moved`: the
    ids read out of their own place.)"""
    from .episode_reading_order import READING_ORDER, STORYLINES
    name = title.split(': ', 1)[-1]
    places = {other: index for index, other in enumerate(READING_ORDER)}
    ends = [places[other] for other, (_, section) in STORYLINES.items()
            if section and section.split(': ', 1)[-1] == name and other in places]
    if not ends:
        return None
    return next((index for index, record in enumerate(records)
                 if record['id'] not in moved and places.get(record['titles'][0], -1) > max(ends)), len(records))


def base_order(library, keep):
    """SHS's or Cause of Death's own episodes by Reading Order, each story of READ_THROUGH in one piece."""
    model = PickerModel(library, keep=keep, sort=READING)
    records = [record for row in model.rows if not row.key.startswith('extra:') for record in row.episodes]
    records, moved, last = _read_through(records)
    offered = {record['id'] for record in records if record['titles'][0] not in BALLOTS}
    after = {record['id']: index + 1 for index, record in enumerate(records)}
    for row in model.rows:
        if row.key == 'extra:bundles':
            for record in row.episodes:
                place = _bundle_place(record['titles'][0], records, moved)
                if place is not None:
                    after[record['id']] = place
    return Order(records, offered, after, last)


def addon_order(library, sub, packs, keep):
    """An add-on game's episodes: its Story Order where it has one, else its Episodes On Demand list."""
    from .game_chooser import episode_groups, game_list_rows, story_labels, story_order_name, story_order_rows
    groups = episode_groups(library.game_id, packs)
    story = story_order_name(groups)
    model = PickerModel(library, keep=keep, grid=lambda rows: (
        story_order_rows(rows, groups) if story else game_list_rows(rows, sub, groups=groups)))
    records = [record for row in model.rows for record in row.episodes]
    labels = story_labels(records, groups) if groups else {}
    lists, without = OFFERED_LISTS.get(sub), UNPLACED_LISTS.get(sub, ())
    records = [r for r in records if key_of(r) not in UNPLACED and labels.get(r['id']) not in without]
    offered = {r['id'] for r in records if key_of(r) not in NEVER and (lists is None or labels.get(r['id']) in lists)}
    return Order(records, offered, {record['id']: index + 1 for index, record in enumerate(records)})


def order(library, keep, view=None):
    """The open game's Order (`view`: Application.game_view, an add-on game's), or None where Up Next has none."""
    if view is None:
        return base_order(library, keep)
    return None if view['sub'] in NO_GAMES else addon_order(library, view['sub'], view['packs'], keep)


def _stories(library, record):
    """The stories of a pack (pack_split's tables) as {key: title}, its own among them where it is an episode with more
    beside it, not a set; {} for an ordinary episode."""
    packs, _ = tables(getattr(library, 'game_id', None))
    pack = packs.get(record.get('name')) if not record.get('split') else None
    return {} if pack is None else {story.key: story.title for story in pack.stories}


def next_episode(library, record, keep, *, view=None, finished=frozenset()):
    """The record of the episode to offer after `record`, or None: `keep` which episodes the open game's lists hold,
    `finished` the ids played to their end (Application.finished_ids). A set is passed over where the library has all its
    stories apart, and so are the stories of the pack just finished."""
    if record.get('category') == USER_CREATED_LABEL:
        found = next_part([r for r in library.episodes if keep(r)], record)
        if found is not None or view is None:
            return found                                # (an add-on game's own, filed so for want of a tag: by its list; NEW-4)
    found = order(library, keep, view)
    if found is None:
        return None
    if record['id'] not in found.after:                 # (a second copy the lists leave out: as the one they show)
        record = next((r for r in found.records if key_of(r) == key_of(record) or r['titles'][0] == record['titles'][0]), None)
        if record is None:
            return None
    in_turn = record['id'] in found.offered and record['id'] not in found.closing
    keys, titles = {key_of(r) for r in found.records}, {r['titles'][0] for r in found.records}
    inside = _stories(library, record)
    for candidate in found.records[found.after[record['id']]:]:
        if candidate['id'] not in found.offered or not in_turn and candidate['id'] in finished:
            continue
        if key_of(candidate) in inside or candidate['titles'][0] in inside.values():
            continue
        stories = _stories(library, candidate)
        if (stories and key_of(candidate) not in stories
                and all(key in keys or title in titles for key, title in stories.items())):
            continue
        return candidate
    return None


# -- the row (desktop_hd_menu.HdMenuWindows) ----------------------------------------------------------------------
UP_NEXT_ACTION = CUSTOM_MENUS + 2                        # its engine action, HdShell.perform's
ROW = Action(CUSTOM_ACTIONS + 32, 'Up Next', (0xff, 0xff), ((ENGINE, UP_NEXT_ACTION),))    # (past HdShell's windows' own)
PICTURE_POINTS, FADE_MS = 108, 200                      # the picture's side, and how long it fades in


def decoded(resources, asset_id):
    """A scene's picture as a surface of its own, cut to what a 3:4 frame shows of a 4:3 one; None for no scene. No display
    state: the worker runs it."""
    if asset_id is None or asset_id < 0:
        return None
    data = resources.read_asset(asset_id)
    if data.startswith((b'\x89PNG', b'\xff\xd8')):
        image = pygame.image.load(BytesIO(data))
    else:
        from .assets import ImagePack
        frame = ImagePack.parse(data).images[0]
        image = pygame.image.frombytes(frame.pixels, (frame.width, frame.height), frame.mode)
    slicer = getattr(resources, 'backdrop_slice', None)
    x = slicer(asset_id) if slicer is not None else None
    return image if x is None else image.subsurface(pan_box(image.get_size(), x))


def title_card_picture(library, record, *, pause=None):
    """The middle of the scene behind the title card of `record`'s episode, PICTURE_POINTS square, or None. The episode runs
    unseen to its card (episode_thumbnails.run_to_title_card: 0.1 s on a PC); one that opens without a card (a
    conversation, a mini-game) shows the scene it opens on."""
    from .episode_thumbnails import run_to_title_card
    from .runtime import Session
    try:
        session = Session(library.open_episode(record['id']), ephemeral=True)
        if pause is not None:
            session.vm.step_hook = pause
        run_to_title_card(session)
        details = session.pending.details if session.pending is not None and session.pending.name == 'presentation' else {}
        image = decoded(session.resources, details.get('asset_id', session.engine.panel.background_id))
        if image is None:
            return None
        side = min(image.get_size())
        middle = image.subsurface(((image.get_width() - side) // 2, (image.get_height() - side) // 2, side, side))
        flat = pygame.Surface((side, side), 0, 32)       # (a palette or a clear corner: the smooth scale takes neither)
        flat.blit(middle, (0, 0))
        return pygame.transform.smoothscale(flat, (PICTURE_POINTS * S,) * 2)
    except Exception as error:                          # an unreadable episode, a library let go: the row without a picture
        logging.warning('Up Next has no picture: %s', error)
        return None


class UpNext:
    """The episode the end window offers: its `record`, `title` as the lists show it, whether a game of it is saved
    (`saved`: the row continues it), and its picture, made on the hints' worker once `start`ed."""

    def __init__(self, library, record, title, saved=False):
        self.library, self.record, self.title, self.saved = library, record, title, saved
        self._job = self._picture = self._shown = None

    @property
    def caption(self):
        return 'Up Next: Continue' if self.saved else 'Up Next'

    def start(self):
        if self._job is None:
            from .desktop_choice import submit_hint
            self._job = submit_hint(title_card_picture, self.library, self.record)

    @property
    def settled(self):
        """Whether the picture is shown in full, or there is none."""
        return self._job is not None and self._job.done() and (self._job.result() is None or self._alpha() >= 255)

    @property
    def pictureless(self):
        """Whether it is known to have no picture (a Creator episode without a background, say)."""
        return self._job is not None and self._job.done() and self._job.result() is None

    def _alpha(self):
        if self._shown is None:
            return 0
        return 255 if motion.reduced() else min(255, 255 * (pygame.time.get_ticks() - self._shown) // FADE_MS)

    def draw_picture(self, layer, box):
        """The picture in `box` (pixels), fading in when it arrives; nothing until then."""
        if self._picture is None:
            if self._job is None or not self._job.done() or self._job.result() is None:
                return
            self._picture = self._job.result().convert()
        if self._shown is None:
            self._shown = pygame.time.get_ticks()
        picture = self._picture
        if picture.get_size() != (box[2], box[3]):
            picture = self._picture = pygame.transform.smoothscale(picture, (box[2], box[3]))
        alpha = self._alpha()
        layer.blit(picture if alpha >= 255 else pygame.faded(picture, alpha), (box[0], box[1]))
