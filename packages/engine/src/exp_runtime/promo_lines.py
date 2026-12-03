"""Skip Promos (C3, owner 2026-11-28): the promotional lines of SHS and Cause of Death episodes, each of a kind the player
can choose to skip (store plugs, social media, other games, the writers' announcements, "next time" lines, sign-offs),
and the High School Story ad episodes' intros (ad_intro.py).

Every line was reviewed by the owner in its script (reference/C3_REVIEW_BATCHES.md); promo_lines_data.py keeps their
digests only. A line on the list for a checked kind is answered before it ever shows (Session.advance), as if the player
had tapped through it. Some lines apply only in some episodes (a short line that is story elsewhere) or everywhere but
some (a line that opens the pack it plugs). A **lead-in** ("Before we tally your score, a few messages...") goes only
when the line after it goes; a **connector** ("And now...") only right after a skipped line. A **swap** shows a line cut
short while the kind it sets up is skipped. Choices are never skipped. Lines match the script's own text (`$ZOE`, not
the name shown), with case and runs of spaces folded.
"""
from hashlib import sha256

KINDS = (('ad_intros', 'Ad Intros'), ('store', 'Store Plugs'), ('social', 'Social Media'), ('other', 'Other Games'),
         ('announcements', 'Announcements'), ('next', 'Next Time & Sneak Peeks'), ('signoffs', 'Sign-offs'))
KIND_KEYS = tuple(key for key, _ in KINDS)
LINE_KINDS = frozenset(KIND_KEYS) - {'ad_intros'}       # the kinds skipped line by line (ad intros: ad_intro.py)
# The two settings Skip Promos replaced: Skip Ad Intros, and Skip Upsell Intros (the openings' store, Facebook and
# other-game plugs).
LEGACY = {'skip_ad_intros': ('ad_intros',), 'skip_upsell_intros': ('store', 'social', 'other')}


def digest(text):
    """A line's key: its script text with case and runs of spaces folded (so `CauseOfDeathEA` / `CauseofDeathEA` and a
    padded "facebook.com/          CauseofDeathEA" share one), hashed."""
    return sha256(' '.join(text.casefold().split()).encode('utf-8')).hexdigest()[:16]


def forms(details):
    """A dialogue line's texts to look up, each with the characters it has before the shown raw text. The lists key a
    line's script string, and a line can reach the runtime without the parentheses or backquotes that string has: the
    script blanks them in its data before showing it (the '07/'08 translations' narration, shown as plain lines, and
    thoughts and signs, service 13 modes -2 and -3, which present_dialogue puts them back on). So the raw text is
    looked up, then wrapped (a thought or sign wrapped first)."""
    raw = details.get('raw_text', '') or ''
    if not raw:
        return ((raw, 0),)
    paren, quote = ('(' + raw + ')', 1), ('`' + raw + '`', 1)
    mode = details.get('mode')
    if mode == -2:
        return (paren, (raw, 0))
    if mode == -3:
        return (quote, (raw, 0))
    return ((raw, 0), paren, quote)


def chosen(value):
    """The kinds a saved `skip_promos` holds (unknown ones dropped), in KINDS order."""
    try:
        wanted = set(value or ())
    except TypeError:                       # (not a collection: none)
        return ()
    return tuple(key for key in KIND_KEYS if key in wanted)


def migrated(data):
    """`skip_promos` for saved preferences: as saved, else from the two settings it replaced."""
    if 'skip_promos' in data:
        return chosen(data['skip_promos'])
    return chosen(kind for key, kinds in LEGACY.items() if data.get(key) is True for kind in kinds)


def summary(kinds, offered=KIND_KEYS):
    """The row's value: Off, All, or one kind's name / how many are on, of the kinds `offered` (CoD has no ad intros)."""
    kinds = [kind for kind in chosen(kinds) if kind in offered]
    if not kinds:
        return 'Off'
    if len(kinds) == len(offered):
        return 'All'
    if len(kinds) == 1:
        return dict(KINDS)[kinds[0]]
    return f'{len(kinds)} of {len(offered)}'


def toggled(kinds, kind):
    """`kinds` with `kind` switched (on if it was off), as a list in KINDS order."""
    kinds = set(chosen(kinds))
    return list(chosen(kinds - {kind} if kind in kinds else kinds | {kind}))


class PromoFilter:
    """Which dialogue lines to skip, for the kinds checked, in one episode (`episode`: its library file name)."""

    def __init__(self, kinds, episode='', tables=None):
        if tables is None:
            from . import promo_lines_data as tables
        self.kinds = frozenset(chosen(kinds)) & LINE_KINDS
        self.episode = episode or ''
        self.tables = tables
        self.last_skipped = False           # the line just before was skipped (a connector goes too)
        self.reworded = False               # a reworded line shows in this run of promo lines (its connector stays)

    def __bool__(self):
        return bool(self.kinds)

    def __deepcopy__(self, memo):
        """A copy of the session (Choice Hints' preview, a lead-in's look ahead) shares the lists: they're a module."""
        copy = PromoFilter.__new__(PromoFilter)
        memo[id(self)] = copy
        vars(copy).update(vars(self))
        return copy

    def kind(self, text):
        """The kind of `text` here (None: not a promo, or not in this episode)."""
        key = digest(text)
        tables = self.tables
        if key in tables.LINES:
            return tables.LINES[key]
        if key in tables.ONLY:
            kind, episodes = tables.ONLY[key]
            return kind if self.episode in episodes else None
        if key in tables.EXCEPT:
            kind, episodes = tables.EXCEPT[key]
            return None if self.episode in episodes else kind
        return None

    def decide(self, text):
        """'skip', 'leadin' (skip if the next line is skipped), ('swap', characters kept) or ('swap', the line's new text:
        a plug line reworded to stand on its own while the plug around it goes) or None (show it)."""
        if not self.kinds:
            return None
        key = digest(text)
        if key in self.tables.SWAPS:
            kind, keep = self.tables.SWAPS[key]
            if kind in self.kinds and isinstance(keep, str):
                self.reworded = True
            return ('swap', keep) if kind in self.kinds else None
        if key in self.tables.CONNECTORS:
            # (a reworded line stands for the plug around it, so the connector after it stays: In The Cards 1's guest
            # line leads into "And now...", I4; smoke test 2026-12-02 found the skipped line between them took it too)
            reworded, self.reworded = self.reworded, False
            return 'skip' if self.last_skipped and not reworded else None
        if key in self.tables.LEADINS:
            return 'leadin'
        verdict = 'skip' if self.kind(text) in self.kinds else None
        if verdict is None:
            self.reworded = False               # (a story line ends the run)
        return verdict
