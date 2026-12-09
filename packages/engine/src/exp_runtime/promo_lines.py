"""Skip Promos (C3, owner 2026-11-28): the promotional lines of SHS and Cause of Death episodes, each of a kind the player
can choose to skip (store plugs, social media, other games, the writers' announcements, "next time" lines, sign-offs),
and the High School Story ad episodes' intros (ad_intro.py).

Every line was reviewed by the owner in its script (reference/C3_REVIEW_BATCHES.md); promo_lines_data.py keeps their
digests only. A line on the list for a checked kind is answered before it ever shows (Session.advance), as if the player
had tapped through it. Some lines apply only in some episodes (a short line that is story elsewhere) or everywhere but
some (a line that opens the pack it plugs). A **lead-in** ("Before we tally your score, a few messages...") goes only
when the line after it goes; a **connector** ("And now...") only right after a skipped line. A **swap** shows a line cut
short while the kind it sets up is skipped. Lines match the script's own text (`$ZOE`, not the name shown), with case
and runs of spaces folded.

**Surveys & Link Questions** (ROADMAP 3.51, owner 2026-12-09; reference/SKIP_SURVEYS_REVIEW.md) is the one kind that
answers choices: the survey offer every SHS and New Rules episode ends with ("Take Survey. | Skip Survey.") gets Skip
Survey, a question that plugs another game or the novel its "No" (survey_lines_data, by the choice's options or its
question), before either shows. With it go the plugs' lead-ins and replies there (and High School Story's store pictures
in Autumn's run), the lines that only point at the poll, every earlier poll's results screen ("Poll results:", POLL_RESULTS) and the poll download's wait. Other choices are never
answered.
"""
from hashlib import sha256

KINDS = (('store', 'Store Plugs'), ('social', 'Social Media'), ('other', 'Other Games'),
         ('announcements', 'Announcements'), ('next', 'Next Time & Sneak Peeks'), ('signoffs', 'Sign-offs'),
         ('surveys', 'Surveys & Link Questions'), ('faceplace', 'Faceplace Ads'))
KIND_KEYS = tuple(key for key, _ in KINDS)
# The kinds skipped line by line (Faceplace Ads: the engine's wall, EngineState.faceplace_ads).
LINE_KINDS = frozenset(KIND_KEYS) - {'faceplace'}
# SHS's own kinds: Cause of Death has no Faceplace wall, so its pages leave it out.
SHS_ONLY_KINDS = frozenset({'faceplace'})
# Kinds merged into another (owner, 2026-12-09): Ad Intros, High School Story's ad opening, is a link question's run, so
# Surveys & Link Questions skips it now; a saved Ad Intros reads as that kind.
MERGED = {'ad_intros': 'surveys'}
# The two settings Skip Promos replaced: Skip Ad Intros, and Skip Upsell Intros (the openings' store, Facebook and
# other-game plugs).
# What Happened To Colt's hand-off between its halves (SHS's Part 1 and CoD's Part 2), kept whatever kinds are on (owner,
# 2026-12-09): since ROADMAP 3.67 its question opens the other half here, so it's the story's way on, not a plug. By
# digest: Part 1's "To find out what happens next..." and "Find out what happens next by downloading..." lines and its
# "check out 'Cause of Death'?" question; Part 2's opening "Want to know who Colt is..." and "Download 'What Happened to
# Colt, Part 1'..." lines and its closing "check out 'Surviving High School'?" question.
HANDOFFS = {
    'What_Happened_To_Colt_1.exp': frozenset(('434f6358c9f7b1b4', '92bff7a36bebc0e2', 'da1e8ed51e8334ec')),
    'What_Happened_To_Colt_Part_2.exp': frozenset(('cc8086696ad7dedc', '618f428fd9ca558c', '775326ce61f36277')),
}



def handoff(episode, text):
    """Whether `text` is one of What Happened To Colt's hand-off lines (or its question) in `episode` (HANDOFFS)."""
    return digest(text) in HANDOFFS.get(episode, ())


def arrival_answer(episode, details):
    """A half of What Happened To Colt opened from the other's question (ROADMAP 3.67; owner, 2026-12-09: Part 2 starts
    straight into its story): its own "check out the other game?" question answered No, by the option's index, or None
    (not that question)."""
    if not handoff(episode, str(details.get('text') or '')):
        return None
    options = [str(option).strip().casefold() for option in details.get('options') or ()]
    enabled = details.get('enabled') or [True] * len(options)
    return next((index for index, option in enumerate(options)
                 if option.rstrip('.!') == 'no' and index < len(enabled) and enabled[index]), None)

LEGACY = {'skip_ad_intros': ('surveys',), 'skip_upsell_intros': ('store', 'social', 'other')}


def digest(text):
    """A line's key: its script text with case and runs of spaces folded (so `CauseOfDeathEA` / `CauseofDeathEA` and a
    padded "facebook.com/          CauseofDeathEA" share one), hashed."""
    return sha256(' '.join(text.casefold().split()).encode('utf-8')).hexdigest()[:16]


def options_digest(options):
    """A choice's key by its options: each stripped, joined by '|', as `digest` folds it (a script's "Yes, please! | No,
    thanks..." and the options shown share one)."""
    return digest('|'.join(str(option).strip() for option in options))


# An earlier poll's results (Surveys & Link Questions): every one opens so, whatever numbers follow (226 SHS screens).
POLL_RESULTS = ('poll results:', '...and here are our poll results so far')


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
    """The kinds a saved `skip_promos` holds (merged ones as the kind they joined, unknown ones dropped), in KINDS order."""
    try:
        wanted = {MERGED.get(key, key) if isinstance(key, str) else key for key in value or ()}
    except TypeError:                       # (not a collection: none)
        return ()
    return tuple(key for key in KIND_KEYS if key in wanted)


def migrated(data):
    """`skip_promos` for saved preferences: as saved, else from the two settings it replaced."""
    if 'skip_promos' in data:
        return chosen(data['skip_promos'])
    return chosen(kind for key, kinds in LEGACY.items() if data.get(key) is True for kind in kinds)


def summary(kinds, offered=KIND_KEYS):
    """The row's value: Off, All, or one kind's name / how many are on, of the kinds `offered` (CoD has no Faceplace wall)."""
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

    def __init__(self, kinds, episode='', tables=None, surveys=None):
        if tables is None:
            from . import promo_lines_data as tables
        if surveys is None:
            surveys = getattr(tables, 'SURVEYS', None)      # (a test's own tables carry theirs)
            if surveys is None:
                from . import survey_lines_data as surveys
        self.kinds = frozenset(chosen(kinds)) & LINE_KINDS
        self.episode = episode or ''
        self.tables = tables
        self.surveys = surveys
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

    def answer(self, details):
        """The option to answer a choice with for the player (Surveys & Link Questions), by its index, or None (theirs)."""
        if 'surveys' not in self.kinds:
            return None
        if digest(str(details.get('text') or '')) in HANDOFFS.get(self.episode, ()):
            return None                         # (What Happened To Colt's hand-off: the player's own)
        options = [str(option) for option in details.get('options') or ()]
        enabled = details.get('enabled') or [True] * len(options)
        wanted = self.surveys.BY_OPTIONS.get(options_digest(options))
        wanted = (wanted,) if wanted else self.surveys.BY_QUESTION.get(digest(str(details.get('text') or '')), ())
        for index, option in enumerate(options):
            if digest(option.strip()) in wanted and index < len(enabled) and enabled[index]:
                return index
        return None

    def passes_picture(self, details):
        """Whether a presentation (its `details`) is another game's store picture Surveys & Link Questions passes."""
        return ('surveys' in self.kinds
                and details.get('asset_id') in getattr(self.surveys, 'PICTURES', {}).get(self.episode, ()))

    def _survey_line(self, key, text):
        """'skip', 'connector' or None: `text` (its digest `key`) as Surveys & Link Questions has it here."""
        surveys = self.surveys
        if self.episode in surveys.LINES.get(key, ()):
            return 'skip'
        if self.episode in surveys.CONNECTORS.get(key, ()):
            return 'connector'
        if ' '.join(text.casefold().split()).startswith(POLL_RESULTS):
            return 'skip'
        return None

    def decide(self, text):
        """'skip', 'leadin' (skip if the next line is skipped), ('swap', characters kept) or ('swap', the line's new text:
        a plug line reworded to stand on its own while the plug around it goes) or None (show it)."""
        if not self.kinds:
            return None
        key = digest(text)
        if key in HANDOFFS.get(self.episode, ()):
            self.reworded = False               # (What Happened To Colt's hand-off stays: a story line)
            return None
        if 'surveys' in self.kinds:
            survey = self._survey_line(key, text)
            if survey == 'connector':
                return 'skip' if self.last_skipped else None
            if survey:
                return survey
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
