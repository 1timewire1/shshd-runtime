"""High School Story's lists by kind and its story order (owner, 2026-12-05; reference/Other Games/docs/
HSS_SIDE_CONTENT_PLAN.md §3 step 4 and §5; ROADMAP 4.5b).

The add-on game's episodes go in lists by kind (LISTS), and Now Airing's button, Recently Played in a game without air
dates, is Story Order: every episode, main and side, in one interleaved order. The add-on's manifest carries both
(`episode_groups`, addon_features.py; hss_addon.manifest), each episode id's [list, place in it, place in the story].

Where a side episode goes in the story: after the main chapter its staging names (its file's top-level "place": that
chapter's chain id, set when it is staged by reading it), else after the main quest that unlocked it in HSS (its first
quest's viewing requirements), and never before the side episode that unlocked it. An episode nothing in the main story
unlocks (the clique stories: building a dorm unlocked them) goes after the last chapter, and so do the Extras.

Within a list:
- Main Story: the chapters in order;
- Side Stories, Dates and Guest Stories: by where they go in the story, with a series (each unlocked by the one before,
  in the same list) kept together where its first one goes; a guest's special follows their story;
- Events: the story premiums so (one-offs with the main cast), then the holiday events by month (a chain the game
  showed only in a month: its viewing requirements' game state), each month's in release order;
- Clique Stories and Extras: in the config's order.
"""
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


def list_of(chain_id):
    """The list (an index of LISTS) a chain's episode is in, by its id."""
    if chain_id in EXTRA_CHAINS:
        return EXTRAS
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


def episode_groups(game, episodes=None, staging=hss_staging.load):
    """The manifest's `episode_groups` for `episodes` (hss.select's): {"labels", "story_order", "episodes": {id: [list,
    place, story place]}}."""
    episodes = hss.select(game) if episodes is None else episodes
    owner = {}                                           # any chain -> the episode it plays in
    for e in episodes:
        for chain_id in (*e['runs'], *(staging(e['chain']).get('joins') or ())):
            owner[chain_id] = e
    for guest, offer in hss.recruit_offers(game).items():
        if guest in owner:
            owner[offer] = owner[guest]
    quest_chain = {}
    for chain in game.chains():
        for quest in game.quests(chain):
            quest_chain[quest.get('id')] = chain.get('id')
    kind = {e['chain']: list_of(e['chain']) for e in episodes}
    main = [e for e in episodes if kind[e['chain']] == MAIN]
    chapter = {e['chain']: i for i, e in enumerate(main)}
    end = len(main)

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

    unlock = {e['chain']: unlocked_by(e) for e in episodes if kind[e['chain']] != MAIN}
    place = {e['chain']: i for i, e in enumerate(main)}

    def placed(e, seen=()):
        if e['chain'] in place:
            return place[e['chain']]
        if kind[e['chain']] == EXTRAS:
            place[e['chain']] = end
            return end
        named = staging(e['chain']).get('place')
        if named is not None:
            if named not in chapter:
                raise hss.TranslateError(f'{e["chain"]}: staging "place" {named!r} is no main-story chapter')
            place[e['chain']] = chapter[named]
            return place[e['chain']]
        at, after = unlock[e['chain']]
        found = at
        if after is not None and after['chain'] not in seen:
            earlier = placed(after, (*seen, e['chain']))
            found = earlier if found is None else max(found, earlier)
        place[e['chain']] = end if found is None else found
        return place[e['chain']]

    def series(e):
        """The first episode of its series (each unlocked by the one before in the same list), and its depth."""
        depth, seen = 0, {e['chain']}
        while True:
            after = unlock[e['chain']][1]
            if after is None or kind[after['chain']] != kind[e['chain']] or after['chain'] in seen:
                return e, depth
            e, depth = after, depth + 1
            seen.add(e['chain'])

    def list_key(e):
        k = kind[e['chain']]
        if k == MAIN:
            return (chapter[e['chain']],)
        if k == EXTRAS:
            return (extras_rank(e['chain']), e['episode'])
        if k == CLIQUES:
            return (e['episode'],)
        root, depth = series(e)
        story = (placed(root), root['episode'], depth, e['episode'])
        if k == EVENTS:
            month = month_of(game, e['first_run'])
            return (0, *story) if month is None else (1, month, e['episode'])
        return story

    for e in episodes:
        placed(e)
    keys = {e['chain']: list_key(e) for e in episodes}
    in_list = {}
    for k in range(len(LISTS)):
        members = sorted((e for e in episodes if kind[e['chain']] == k), key=lambda e: keys[e['chain']])
        in_list.update((e['chain'], n) for n, e in enumerate(members))
    def crossings(e, seen=()):
        """How many times the episodes that unlocked it at its own place change list (a guest's date after their guest
        story: 1), so that at one place it follows them; a series within one list stays together (0)."""
        if kind[e['chain']] == MAIN:
            return 0
        after = unlock[e['chain']][1]
        if after is None or after['chain'] in seen or place[after['chain']] != place[e['chain']]:
            return 0
        return crossings(after, (*seen, e['chain'])) + (kind[after['chain']] != kind[e['chain']])

    story = sorted(episodes, key=lambda e: (place[e['chain']], kind[e['chain']] != MAIN, crossings(e),
                                            kind[e['chain']], in_list[e['chain']]))
    in_story = {e['chain']: n for n, e in enumerate(story)}
    used = sorted({kind[e['chain']] for e in episodes})
    index = {k: n for n, k in enumerate(used)}           # (only the lists that have episodes)
    return {'labels': [LISTS[k] for k in used], 'story_order': STORY_ORDER,
            'episodes': {str(e['episode']): [index[kind[e['chain']]], in_list[e['chain']], in_story[e['chain']]]
                         for e in episodes},
            'promos': sorted(e['episode'] for e in episodes if e['chain'] in PROMO_CHAINS)}
