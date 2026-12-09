"""High School Story's lists by kind and its story order (owner, 2026-12-05; reference/Other Games/docs/
HSS_SIDE_CONTENT_PLAN.md §3 step 4 and §5; ROADMAP 4.5b; reworked 2026-12-08).

The add-on game's episodes go in lists by kind (LISTS), and Now Airing's button, Recently Played in a game without air
dates, is Story Order: every episode, main and side, in one interleaved order. The add-on's manifest carries both
(`episode_groups`, addon_features.py; hss_addon.manifest), each episode id's [list, place in it, place in the story].

Story Order (owner, 2026-12-08, after playing it: 2018's events after Chapter 4, Beckett's story and date before The
Party Girl, the player talking of a built-up school): each side episode goes after a main chapter, in release order
(hss_release_dates.json: Pixelberry's notes and posts, the fan wiki).
- Content released with Chapters 88-106 (from Chapter 88's date on; the config interleaves what has no date) goes after
  the last chapter out by its release.
- The older side content (the config's side block, released while the first 87 chapters were out, most of it after
  them: Dates from mid-2015, Guest Stories from late 2015) is spread over Chapters 2-87 in its release order, about
  three a chapter, so the early chapters have their side stories and the late ones aren't crowded.
- Never before its floor: the main chapter its staging names (its file's top-level "place", set by reading it), the
  main quest that unlocked it in HSS (its first quest's viewing requirements), the side episode that unlocked it, and
  the milestones: no Date before The Party Girl (Payton's dating lesson), no Guest Story before The Final Challenge
  (the school saved: the guests talk of all the player has built).
- A series (each unlocked by the one before, in the same list) stays together, in its order, where its first one goes.
- The Extras go after the last chapter.

Within a list:
- Main Story: the chapters in order;
- Side Stories, Dates, Guest Stories and Clique Stories: HSS's own numbering (the config's order), a series kept
  together where its first one is (a guest's specials after their story);
- Events: the story premiums so (one-offs with the main cast), then the holiday events by month (a chain the game
  showed only in a month: its viewing requirements' game state), each month's in release order;
- Extras: Extra Credit's opening and stories, the free dates, the promos, the unused draft.
"""
import json
from pathlib import Path
import re

import hss
import hss_staging

LISTS = ('Main Story', 'Side Stories', 'Dates', 'Guest Stories', 'Events', 'Clique Stories', 'Extras')
STORY_ORDER = 'Story Order'
MAIN, SIDE, DATES, GUESTS, EVENTS, CLIQUES, EXTRAS = range(len(LISTS))
# In-world promos for Pixelberry's other games (Choices twice, Hollywood U), kept as extras for now (owner, 2026-12-05:
# revisit later, remove them or have Skip Promos cover them), and Extra Credit's intro (D10).
EXTRA_CHAINS = frozenset({'tert_0077_choices', 'tert_0081_choicespromo', 'tert_hwu', 'tert_education'})
# The Extras that only promote other games (the Choices stories and Hollywood U), which the player leaves out of the
# lists while Skip Promos' Other Games is on (manifest `episode_groups.promos`; owner, 2026-12-05).
PROMO_CHAINS = frozenset({'tert_0077_choices', 'tert_0081_choicespromo', 'tert_hwu'})
# Extras' order: Extra Credit's library opening, its 22 stories (hss.extra_credit_chains), the generic dates' Date Night
# and Matchmaker (hss.FREE_DATES), the promos, then the unused draft of Soccer Sabotage last (owner, 2026-12-05).
def extras_rank(chain_id):
    return (0 if chain_id == 'tert_education' else 1 if chain_id.startswith('edu_challenge_')
            else 2 if chain_id in hss.FREE_DATES else 4 if chain_id == 'test_requirements' else 3)


MAIN_CHAIN = re.compile(r'(v\d{4}_)?(prim_\d{4}_\w+|tutorial\w*)')
MONTH = re.compile(r'\.m(\d{1,2})\b')


# Dates by another id: All-Star Date (a "What if?" date with Julian, as every Date; owner, 2026-12-08).
DATE_CHAINS = frozenset({'premium_0048_boardwalk'})


def list_of(chain_id):
    """The list (an index of LISTS) a chain's episode is in, by its id."""
    if chain_id in EXTRA_CHAINS:
        return EXTRAS
    if chain_id in DATE_CHAINS:
        return DATES
    if MAIN_CHAIN.fullmatch(chain_id):
        return MAIN
    kind = re.sub(r'^v\d{4}_', '', chain_id).split('_')[0]
    return {'tert': SIDE, 'date': DATES, 'upsell': GUESTS, 'special': GUESTS, 'premium': EVENTS, 'seasonal': EVENTS,
            'android': EVENTS, 'sec': CLIQUES}.get(kind, EXTRAS)


def month_of(game, chain_id):
    """The month a holiday event showed in (its first quest's viewing requirements' game state, "...m10"), or None."""
    quests = game.quests(game.chain(chain_id))
    state = ((quests[0].get('viewing_requirements') or {}).get('game_state_property') or {}) if quests else {}
    match = MONTH.search(str(state.get('key') or ''))
    return int(match[1]) if match else None


RELEASES = Path(__file__).with_name('hss_release_dates.json')
# The milestones (owner, 2026-12-08): a list's episodes go no earlier than after this chapter.
GATES = {DATES: 'prim_0003_payton', GUESTS: 'prim_0011_game'}
# The guests' introductions, placed by reading them against the chapters (owner, 2026-12-08): as early as their text
# allows from Chapter 16 (the school built up), about one every two chapters, so the All-Stars join the school early and
# can be sent where their clique is (HSS itself unlocked most after Chapters 2-9). {chain: the chapter it follows}; the
# reading stands in for the cast floor, while HSS's unlock, the milestone and a staged place still hold. Each one's
# sequel stays where release order puts it, but for Lea's three parts, one musical.
GUEST_PLACES = {
    'upsell_0003_beckett': 'prim_0015_showdown',       # (a built-up school: "my school isn't like most other ones")
    'upsell_0007_shane': 'prim_0017_talent_show',      # (its cheer squad and team, ch. 5; Kara still a bully)
    'upsell_0001_lea': 'prim_0019_pandora',            # (HSS's unlock; an earlier musical, ch. 10; Kara still a bully)
    'special_0001_lea_2': 'prim_0019_pandora',
    'special_0002_lea_3': 'prim_0019_pandora',         # (Kara and Max still sneering)
    'upsell_0005_chase': 'prim_0021_art_festival',     # (Payton a friend; Asher met in Hope's Story III)
    'upsell_0011_phoebe': 'prim_0023_country_club',    # (Professor Edwin friendly to the school, from ch. 16)
    'upsell_0013_ryan': 'prim_0025_greek_holiday',     # (the Artist Hangout, ch. 9)
    'upsell_0015_dizzy': 'prim_0027_presumed',         # (no ties: anywhere after the milestone)
    'upsell_0017_hannah': 'prim_0029_clash',           # (Mia a friend with a car, ch. 9 and 24)
    'upsell_0009_twins': 'prim_0031_cheer',            # (your student government, ch. 28)
    'upsell_0023_calvin': 'prim_0033_big',             # (Ryan's friend; the marching band plays, ch. 33)
    'upsell_0021_ellie': 'prim_0035_prefinals',        # (Kara's "total losers": before her truce, ch. 53)
    'upsell_0019_logan': 'prim_0037_games',            # (Payton a friend)
    'upsell_0025_quinn': 'prim_0039_rumble',           # (Hope at Statton, ch. 33; Kara and Max a couple, to ch. 59)
    'upsell_0027_janey': 'prim_0041_halftime',         # (Mia's house, Max hostile but there: after ch. 16)
}
# Yearly reruns whose text names their year (the run the episode plays: "Happy 2018!"), dated by that run.
PLAYED_RUN_DATED = frozenset({'seasonal_0087_newyears2018', 'premium_0124_countdown2018'})
YEAR = re.compile(r'(20[12]\d)$')
FIRST_PLACE = 1                     # (the spread starts after Footbrawl: the tutorial's chapter is the game's opening)
GUEST_DEBUT_LINES = 10              # (the lines that make a Guest Story a guest's first: Monster High School Story, Cleo's)


def chain_kind(chain_id):
    """A chain's kind by its id (premium, seasonal, date, tert, sec...): each kind's config order is its release order."""
    return re.sub(r'^v\d{4}_', '', chain_id).split('_')[0]


def speakers(game, chain_ids):
    """{speaker: lines} of the chains' scenes: the main cast by name (hss.CONSTANTS), others as the script names them;
    the player, a date or quest stand-in and a clique's member are no one."""
    import lua_subset
    found = {}

    def walk(node):
        if isinstance(node, tuple):
            if node and node[0] == 'callx' and lua_subset.dotted(node[1]) in ('hss.dlg', 'hss.dlgA') and len(node[2]) > 1:
                who = node[2][1]
                name = (hss.CONSTANTS.get(who[2]) if who[0] == 'field' else who[1].upper() if who[0] == 'str' else None)
                name = hss.ALIASES.get(name, name)
                if name and name != 'YOU' and not hss.TOKEN.search(name) and not hss.GENERIC.fullmatch(name):
                    found[name] = found.get(name, 0) + 1
            for child in node:
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
    for chain_id in chain_ids:
        chain = game.chain(chain_id)
        functions = game.chain_functions(chain)
        for quest in game.quests(chain):
            for invocation, kind in hss.quest_scenes(quest):
                name = hss.scene_name(invocation, quest.get('id', ''), kind)
                if name in functions:
                    walk(functions[name][1])
    return found


def release_dates(path=RELEASES):
    """{chain id: its release date, "YYYY-MM-DD" or "YYYY-MM"}: the date, else the date it was out by."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    return {**data.get('by', {}), **data.get('released', {})}


def episode_groups(game, episodes=None, staging=hss_staging.load, released=None):
    """The manifest's `episode_groups` for `episodes` (hss.select's): {"labels", "story_order", "episodes": {id: [list,
    place, story place]}}."""
    episodes = hss.select(game) if episodes is None else episodes
    released = release_dates() if released is None else released
    owner = {}                                           # any chain -> the episode it plays in
    for e in episodes:
        for chain_id in (*e['runs'], *(staging(e['chain']).get('joins') or ())):
            owner[chain_id] = e
    for guest, offer in hss.recruit_offers(game).items():
        if guest in owner:
            owner[offer] = owner[guest]
    number = {}                                          # chain -> its place in the config
    quest_chain = {}
    for n, chain in enumerate(game.chains()):
        number[chain.get('id')] = n
        for quest in game.quests(chain):
            quest_chain[quest.get('id')] = chain.get('id')
    kind = {e['chain']: list_of(e['chain']) for e in episodes}
    main = [e for e in episodes if kind[e['chain']] == MAIN]
    chapter = {e['chain']: i for i, e in enumerate(main)}
    end = len(main)
    sides = [e for e in episodes if kind[e['chain']] not in (MAIN, EXTRAS)]
    first = {e['chain']: number.get(e['first_run'], e['episode']) for e in episodes}

    def unlocked_by(e):
        """(the main chapter's place, or None; the side episode, or None) that unlocked it in HSS."""
        quests = game.quests(game.chain(e['first_run']))
        needed = ((quests[0].get('viewing_requirements') or {}).get('completed_quests') or []) if quests else []
        at, after = None, None
        for quest in needed:
            other = owner.get(quest_chain.get(quest))
            if other is None or other is e:
                continue
            if other['chain'] in chapter:
                at = max(at or 0, chapter[other['chain']])
            elif after is None:
                after = other
        return at, after

    unlock = {e['chain']: unlocked_by(e) for e in sides}

    # Release dates: a chain's own (hss_release_dates.json), else a yearly rerun's year by its name ("..._2015") and
    # its month (month_of), else the one before it among the chains of its kind (premium_, seasonal_, date_...: each
    # kind's config order is its release order), else the one after. An episode is dated by its first run (a holiday
    # event first ran in 2013-14 and came back each year, nearly word for word), unless the run it plays names its year.
    chain_date = {}
    for chain_id in number:
        year = YEAR.search(chain_id)
        month = month_of(game, chain_id) if year and chain_id not in released else None
        chain_date[chain_id] = released.get(chain_id) or (f'{year[1]}-{month:02}' if month else year[1] if year else None)
    for family in {chain_kind(c) for c in number}:
        members = sorted((c for c in number if chain_kind(c) == family), key=number.get)
        for run in (members, members[::-1]):
            known = None
            for c in run:
                known = chain_date[c] = chain_date[c] or known
    date = {e['chain']: chain_date[e['chain'] if e['chain'] in PLAYED_RUN_DATED else e['first_run']] for e in episodes}
    first.update((c, number[c]) for c in PLAYED_RUN_DATED if c in first)
    # Content released with Chapters 88-106: the config interleaves it with them (from the first chapter with side
    # content between it and the chapter before: the side block), and dates it from that chapter's date on.
    late_from = next((i for i in range(1, end) if any(first[main[i - 1]['chain']] < first[s['chain']] <
                                                       first[main[i]['chain']] for s in sides)), end)
    late_date = date[main[late_from]['chain']] if late_from < end else '9'

    def late(e):
        return late_from < end and (first[e['chain']] > first[main[late_from]['chain']]
                                    or (date[e['chain']] or '') >= late_date)

    def series(e):
        """The first episode of its series (each unlocked by the one before in the same list, released in the same
        era; an event's unlocks chain holidays, no story), and its depth."""
        depth, seen = 0, {e['chain']}
        while kind[e['chain']] != EVENTS:
            after = unlock[e['chain']][1]
            if (after is None or kind[after['chain']] != kind[e['chain']] or after['chain'] in seen
                    or late(after) != late(e)):
                break
            e, depth = after, depth + 1
            seen.add(e['chain'])
        return e, depth

    def era(e):
        """A late episode's place: after the last chapter out by its release (its date, else the config's order)."""
        if date[e['chain']] and date[e['chain']] >= late_date:
            return max(i for i, m in enumerate(main) if i < late_from or (date[m['chain']] or '9') <= date[e['chain']])
        return max(i for i, m in enumerate(main) if first[m['chain']] < first[e['chain']])

    # Who it introduces: the main chapter each speaker first has lines in (three or more).
    introduced = {}
    for i, m in enumerate(main):
        for name, lines in speakers(game, m['runs'][-1:]).items():
            if lines >= 3:
                introduced.setdefault(name, i)
    cast = {e['chain']: speakers(game, [e['chain']]) for e in sides}
    floors = {}
    released_at = {e['chain']: (date[e['chain']] or '9', first[e['chain']]) for e in sides}
    # Who a guest story introduces: each guest no main chapter introduced, by the first of their introductions (HSS's
    # upsell_ chains) to give them ten lines or more, in release order (Ellie by Who's That Girl?, before The Cookie
    # Crumbles has her); then any Guest Story (Cleo, by Monster High School Story). Not a sequel first: Janey's second
    # story is dated before her first, and HSS doesn't unlock it by that one.
    debut = {}
    for e in sorted((e for e in sides if kind[e['chain']] == GUESTS),
                    key=lambda e: (chain_kind(e['chain']) != 'upsell', released_at[e['chain']])):
        for name, lines in cast[e['chain']].items():
            if lines >= GUEST_DEBUT_LINES and name not in introduced:
                debut.setdefault(name, e)

    def guests_met(e):
        """The guests' first stories it comes after: those of the guests with lines in it, where they came out first."""
        return [debut[name] for name, lines in cast[e['chain']].items() if lines >= 2 and name in debut
                and debut[name] is not e and (released_at[debut[name]['chain']] < released_at[e['chain']]
                                              or (kind[e['chain']] == GUESTS and chain_kind(e['chain']) != 'upsell'))]

    def floor(e):
        """Where it may go no earlier than: its staging's chapter, HSS's unlock, its list's milestone, and the main
        chapter that introduced someone with lines in it, where that chapter came out before it (a side story that came
        first introduced them itself: Koh's, Hope's)."""
        found = floors.get(e['chain'])
        if found is not None:
            return found
        named = staging(e['chain']).get('place')
        if named is not None and named not in chapter:
            raise hss.TranslateError(f'{e["chain"]}: staging "place" {named!r} is no main-story chapter')
        gate = GATES.get(kind[e['chain']])
        met = [introduced[name] for name, lines in cast[e['chain']].items() if lines >= 2 and name in introduced
               and (date[main[introduced[name]]['chain']] or '') <= (date[e['chain']] or '9')]
        if e['chain'] in GUEST_PLACES:
            if GUEST_PLACES[e['chain']] not in chapter:
                raise hss.TranslateError(f'{e["chain"]}: GUEST_PLACES names no main-story chapter')
            met = [chapter[GUEST_PLACES[e['chain']]]]     # (read: in place of the cast floor)
        found = floors[e['chain']] = max(chapter.get(named, 0), unlock[e['chain']][0] or 0, chapter.get(gate, 0), *met)
        return found

    # Release order: by date, the config's order on a tie; a series' members follow its first one.
    order = sorted(sides, key=lambda e: (date[e['chain']] or '9', first[e['chain']]))
    rank = {e['chain']: n for n, e in enumerate(order)}
    root = {e['chain']: series(e) for e in sides}
    key = {e['chain']: (rank[root[e['chain']][0]['chain']], root[e['chain']][1], rank[e['chain']]) for e in sides}
    order.sort(key=lambda e: key[e['chain']])
    place = {e['chain']: i for i, e in enumerate(main)}

    def settle(e, at):
        after = unlock[e['chain']][1]
        if after is not None and after['chain'] in place:
            at = max(at, place[after['chain']])           # (never before what unlocked it)
        at = max([at] + [place[d['chain']] for d in guests_met(e) if d['chain'] in place])    # (nor a guest's debut)
        place[e['chain']] = max(at, floor(e))

    # The older content, spread: each place after Chapters 2-87 in turn takes the next episodes ready for it (their
    # floor reached, what unlocked them placed) in release order, as many as leave an even share for the places left; one
    # taken brings the rest of its series that are ready, so a series reads on together until one has to wait.
    pending = [e for e in order if not late(e)]
    pending.sort(key=lambda e: e['chain'] not in GUEST_PLACES)      # (a placed guest first, once its chapter is reached)

    def ready(e, at):
        after = unlock[e['chain']][1]
        return floor(e) <= at and (after is None or late(after) or after['chain'] in place) and \
            all(d['chain'] in place for d in guests_met(e))

    for at in range(FIRST_PLACE, late_from):
        # (a placed guest comes on top of a place's share: the rest keep the places release order gives them)
        spread = [x for x in pending if x['chain'] not in GUEST_PLACES]
        share, taken = max(1, round(len(spread) / (late_from - at))), 0
        while taken < share:
            e = next((x for x in pending if ready(x, at)), None)
            if e is None:
                break
            # (a placed guest brings only the parts placed with it: its sequels keep their release order)
            for x in [e] + [x for x in pending if x is not e and root[x['chain']][0] is root[e['chain']][0]
                            and (e['chain'] not in GUEST_PLACES or x['chain'] in GUEST_PLACES)]:
                if x is e or ready(x, at):
                    pending.remove(x)
                    settle(x, at)
                    taken += x['chain'] not in GUEST_PLACES
    for e in pending:
        settle(e, floor(e))
    for e in order:
        if late(e):
            settle(e, era(e))
    for e in episodes:
        place.setdefault(e['chain'], end)                 # (the Extras)

    def list_key(e):
        k = kind[e['chain']]
        if k == MAIN:
            return (chapter[e['chain']],)
        if k == EXTRAS:
            return (extras_rank(e['chain']), e['episode'])
        top, depth = root[e['chain']]
        if k == EVENTS:
            month = month_of(game, e['first_run'])
            return (0, place[top['chain']], first[top['chain']], depth, first[e['chain']]) if month is None else \
                (1, month, date[e['chain']] or '9', first[e['chain']])
        return (first[top['chain']], depth, first[e['chain']])

    in_list = {}
    for k in range(len(LISTS)):
        members = sorted((e for e in episodes if kind[e['chain']] == k), key=list_key)
        in_list.update((e['chain'], n) for n, e in enumerate(members))
    position = {e['chain']: n for n, e in enumerate(order)}
    for e in order:                                       # (at one place, a guest's debut first)
        position[e['chain']] = max([position[e['chain']]] + [position[d['chain']] + 0.5 for d in guests_met(e)])
    story = sorted(episodes, key=lambda e: (place[e['chain']], kind[e['chain']] != MAIN,
                                            position.get(e['chain'], 0), kind[e['chain']], in_list[e['chain']]))
    in_story = {e['chain']: n for n, e in enumerate(story)}
    used = sorted({kind[e['chain']] for e in episodes})
    index = {k: n for n, k in enumerate(used)}           # (only the lists that have episodes)
    return {'labels': [LISTS[k] for k in used], 'story_order': STORY_ORDER,
            'episodes': {str(e['episode']): [index[kind[e['chain']]], in_list[e['chain']], in_story[e['chain']]]
                         for e in episodes},
            'promos': sorted(e['episode'] for e in episodes if e['chain'] in PROMO_CHAINS)}
