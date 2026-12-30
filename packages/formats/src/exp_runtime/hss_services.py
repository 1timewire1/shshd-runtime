"""shshd-runtime: High School Story's translations' question to the player (reference/Other Games/docs/HSS_HU_PLAN.md,
decision D17; owner, 2026-12-01): service 70 selector CAST_COUPLES_QUERY, answered 1 where the Cast Couples switch is on
for the episode (shs/profile.py TRANSLATED_CAST_COUPLES), 0 by every other player, so the stories' cast couples (Nishan
and Sakura...) date only where the player asked them to."""
import math

CAST_COUPLES_QUERY = 210
# The Date Salvage switch (owner, 2026-12-04; HSS_SIDE_CONTENT_PLAN.md 5a): selector DATE_SALVAGE_QUERY answers 1 where
# it's on for the episode (shs/profile.py TRANSLATED_DATE_SALVAGE), so a failed date night may be salvaged (HSS's
# paid salvage, here free and off by default: a failed date has a real cost unless the player turns it on).
DATE_SALVAGE_QUERY = 211
# High School Story's vocabulary bubble game, Extra Credit's rounds (engine hss_bubbles.py; HSS_BUBBLE_PLAN.md, owner
# 2026-12-05): play the round in text `spec` (the round's numbers and words), its best so far marked; the score back.
HSS_BUBBLES = 227
# Its query (service 70), answered 1 where the bubble game plays (Use Translated Mini-Games on), as the other translated
# games' are; a story without it skips the round.
HSS_BUBBLES_QUERY = 212
MAX_TARGETS = 3                         # two in the top corners, a Boss round's third lower right


# A round's numbers, as the story gives them (HSS's minigame_config's names), and what each must be.
NUMBERS = dict(num_targets=int, duration=int, points_per_bubble=int, target_max_matches=int, bad_match_penalty_time=int,
               bubble_expiration_time=float, bubble_warning_time=float, wave_duration_initial=float,
               wave_duration_multiplier=float, wave_duration_min=float, wave_burst_size_initial=float,
               wave_burst_size_multiplier=float, wave_burst_size_max=int, wave_burst_delay=float, timer_warning_time=int)
OPTIONAL = dict(bad_match_spawn_delay=float, additional_target_score=int, additional_wave_burst_size=int)


# The most a round's number can be: an hour's round, ten minutes for any other time or count of points, a burst of 100.
MOST = 600
LARGEST = dict(duration=3600, points_per_bubble=100000, additional_target_score=1000000, wave_burst_size_initial=100,
               wave_burst_size_max=100, additional_wave_burst_size=100, wave_duration_multiplier=100,
               wave_burst_size_multiplier=100)


def check_round(spec):
    """A round as the story gives it (the translator's hss_bubble_round): raises ValueError if it can't be played."""
    if not isinstance(spec, dict):
        raise ValueError('A bubble round is a table')
    for key, kind in NUMBERS.items():
        value = spec.get(key)
        if type(value) not in ((int,) if kind is int else (int, float)) or value < 0:
            raise ValueError(f'A bubble round needs {key}')
    for key, kind in OPTIONAL.items():
        value = spec.get(key)
        if value is not None and (type(value) not in ((int,) if kind is int else (int, float)) or value < 0):
            raise ValueError(f"A bubble round's {key} is a number")
    for key in (*NUMBERS, *OPTIONAL):                           # (NaN passes every comparison, Infinity never ends: TOOL-9)
        value = spec.get(key)
        if value is not None and not (math.isfinite(value) and value <= LARGEST.get(key, MOST)):
            raise ValueError(f"A bubble round's {key} is out of range")
    if not 1 <= spec['num_targets'] <= MAX_TARGETS or spec['duration'] < 1 or not 1 <= spec['target_max_matches'] <= 4:
        raise ValueError("A bubble round's targets, time or matches are out of range")
    if spec['wave_duration_min'] <= 0 or spec['wave_burst_delay'] < 0:
        raise ValueError("A bubble round's waves need a length")
    packs = spec.get('word_packs')
    if (not isinstance(packs, list) or len(packs) < spec['num_targets'] + (spec.get('additional_target_score') is not None)
            or any(not isinstance(p, dict) or not isinstance(p.get('word'), str) or not isinstance(p.get('synonyms'), list)
                   or not p['synonyms'] or any(not isinstance(w, str) or not w for w in p['synonyms']) for p in packs)):
        raise ValueError("A bubble round needs a word pack for each target, each with its synonyms")
    spawns = spec.get('spawn_configs')
    if not isinstance(spawns, list) or not spawns:
        raise ValueError('A bubble round needs somewhere to launch bubbles from')
    for c in spawns:
        if (not isinstance(c, dict) or any(not isinstance(c.get(k), list) or not c[k] for k in ('spawn_points', 'target_points'))
                or any(not _point(p) for p in c['spawn_points'] + c['target_points'])
                or type(c.get('force_min')) not in (int, float) or type(c.get('force_max')) not in (int, float)
                or type(c.get('probability', 0)) not in (int, float)
                or (c.get('target_variance') is not None and not _point(c['target_variance']))):
            raise ValueError("A bubble round's launch is malformed")
    stars = spec.get('stars')
    if (not isinstance(stars, list) or len(stars) != 3 or any(type(s) is not int or s < 0 for s in stars)
            or type(spec.get('max_score')) is not int):
        raise ValueError('A bubble round needs its three star scores and its most')


def _point(p):
    return isinstance(p, dict) and all(type(p.get(k, 0)) in (int, float) for k in ('x', 'y'))
