"""Optional hints from native word scores or isolated story-choice previews.

These are near-term outcome hints, not a solver for an episode's best ending.
Recognized relationship changes, score notices and per-game answer-feedback
sounds establish outcomes. Arbitrary counters and dialogue words do not.

shshd-runtime (reference/CHOICE_HINTS_PLAN.md, owner's decisions 2026-11-27): every stop ends a branch (W1), a branch cut
off by its budget keeps what it saw (W2), other notices mark "changes something" (W8), translated packs' stats and an
author's silent answer marks count (W6, W9), and an episode made in the Creator (or a pack that asks) reads a loop back to
the question as a wrong answer (W4).
"""
from copy import deepcopy
from dataclasses import dataclass
import re

from .content import ContentError
from .games import GAMES
from .vm import BudgetExceeded, VMError


# Observed in the supplied SHS and CoD scripts. Unrecognized/localized notices
# stay unknown; ordinary dialogue containing these words is not evidence.
SCORE_NOTICES = frozenset(('Score Up!', 'Detective Score Up!'))
# shshd-runtime: further score notices in the supplied SD-only episodes (legacy/findings.md, "Choice hints in the HD
# player"). Every other notice (a track's "Order Up!", "Nerd Approval Up!", "Object Acquired!"...) says something changed,
# not that it was better: since 2026-11-27 (CHOICE_HINTS_PLAN.md W8, owner) it marks its option `track`, drawn amber.
SCORE_NOTICE_VALUES = {**{text: 1 for text in SCORE_NOTICES}, 'Score Way Up!': 1, 'Detective Score Down!': -1}
DECISIONS = frozenset(('choice', 'character_picker', 'text_input', 'word_game',
                       'word_grid', 'football', 'x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle', 'shs11_memory', 'shs11_reflex', 'brew_catch', 'finished',
                       'episode_exit', 'hss_bubbles'))
PANELS = frozenset(('dialogue', 'presentation', 'message_panel', 'survey_confirmation', 'cutscene',
                    'loading', 'vm_pause'))
# shshd-runtime (CHOICE_HINTS_PLAN.md W1): the other stops a preview's branch may end at, as at a decision: Claire Hart's
# rounds (and an add-on's), New Rules' arena, a download poll. A branch that ran into one used to be thrown away, with
# whatever it had shown on the way (and User Test's typed answers with it).
PREVIEW_STOPS = DECISIONS | frozenset(('claire_round', 'arena_skip', 'arena_entrance', 'arena_frame', 'arena_menu',
                                       'arena_info', 'arena_exit', 'download_poll'))
# shshd-runtime (W9): answer marks an author or a translator puts after an option, through service 79: silent (the engine
# plays no sound for them, engine.HINT_MARK_SOUNDS), read here as right / wrong / better / worse. Free in both games' banks.
HINT_MARKS = {7990: 1, 7991: -1, 7992: 1, 7993: -1}
HINT_MARK_NAMES = {'right': 7990, 'wrong': 7991, 'better': 7992, 'worse': 7993}
AUTHORED_KINDS = {'right': 'gain', 'better': 'gain', 'wrong': 'loss', 'worse': 'loss', 'none': 'unknown'}
TRACK = 'track'                         # an effects key's first part: a notice that only says something changed


@dataclass(frozen=True)
class ChoiceHint:
    kind: str  # gain, loss, no_gain, mixed, track, unknown


STAT = 'stat'                           # an effects key's first part: one stat's weighted change (combined by `scored`)


def scored(effects, shared=None):
    """The effects that say better or worse: without the track notices, and with a translated pack's stat changes (each
    weighted, W6) less any change in `shared` ({stat: change} every option makes, decision (c) 2026-11-27) weighed up
    against each other: the larger side wins (`stats`), a tie with both is mixed (`stats_up`, `stats_down`)."""
    out, up, down = {}, 0, 0
    for key, value in effects.items():
        if isinstance(key, tuple) and key[0] == STAT:
            change = value - (shared or {}).get(key[1], 0)
            up, down = (up + change, down) if change > 0 else (up, down + change)
        elif not (isinstance(key, tuple) and key[0] == TRACK):
            value -= (shared or {}).get(key, 0)         # (a stat pack's tone every option plays alike, _shared_stats)
            if value:
                out[key] = value
    net = round(up + down, 6)
    if net:
        out['stats'] = net
    elif up:
        out['stats_up'], out['stats_down'] = up, down
    return out


def observe_effects(session, preview, action, effects):
    """Record explicit feedback on a preview without interpreting dialogue."""
    if action.name == 'set_next_dialogue_notice':
        text = action.details['text']
        if text in SCORE_NOTICE_VALUES:
            # This fork also counts "Score Way Up!" and CoD's "Detective Score Down!" (-1).
            effects['score_notice'] = effects.get('score_notice', 0) + SCORE_NOTICE_VALUES[text]
        elif isinstance(text, str) and text.strip() and not _quiet_notice(session, text):
            effects[(TRACK, text)] = effects.get((TRACK, text), 0) + 1
    elif action.name == 'request_audio' and action.request.yield_id in (79, 80):
        profile = GAMES[session.engine.game_key]
        feedback = 0
        asset = action.details['asset_id']
        if action.request.yield_id == 79:
            feedback = HINT_MARKS.get(asset, 0) or profile.CHOICE_FEEDBACK_SOUNDS.get(asset, 0)
        if not feedback:
            # shshd-runtime: a translated pack's own right/wrong cues (shs/profile.py TRANSLATED_FEEDBACK_MUSIC, or an add-on's
            # manifest `feedback_cues`): sound effects (79), and music (80) in New Rules translations made before 2026-10-25.
            from .content import pack_setting
            resources = getattr(session, 'resources', None)
            cues = (pack_setting(resources, 'TRANSLATED_FEEDBACK_MUSIC', {}) if resources is not None else {}) or {}
            feedback = cues.get(asset, 0)
        if feedback:
            # Opposite cues must not cancel each other.
            key = 'correct_feedback' if feedback > 0 else 'incorrect_feedback'
            effects[key] = effects.get(key, 0) + feedback
    elif action.name in ('set_number', 'set_number_bit'):
        owner, key = action.details['owner'], action.details['key']
        if owner > 0 and key == (_relationship_key(session) or 407):
            # shshd-runtime: a translated pack whose relationships run finer than SHS's icons names its own key (BREW's
            # 0-100 value, TRANSLATED_RELATIONSHIP_KEYS: its 407 only moves across the icons' bands); that one is read alone.
            address = preview.engine.number_key(owner, key)
            effects[address] = preview.engine.numbers[address] - session.engine.numbers.get(address, 0)
        elif owner == 0:
            stats = _stat_weights(session)
            if key in stats:
                # shshd-runtime (W6): a translated pack's stats (Surviving Hollywood's money, looks, body and stress), each
                # change weighed by its table's weight; `scored` weighs them against each other.
                # Keys that count toward one stat (TRANSLATED_STAT_GROUPS: Surviving Hollywood's times you turned Tony down,
                # kept in two numbers) are read together, so moving a count from one to the other is no change.
                groups = _stat_groups(session)
                group = groups.get(key, key)
                change = 0
                for member in stats:
                    if groups.get(member, member) == group:
                        address = preview.engine.number_key(0, member)
                        change += stats[member] * (preview.engine.numbers.get(address, 0)
                                                   - session.engine.numbers.get(address, 0))
                if change:
                    effects[(STAT, group)] = change
                else:
                    effects.pop((STAT, group), None)


def _relationship_key(session):
    from .content import pack_setting
    resources = getattr(session, 'resources', None)
    return pack_setting(resources, 'TRANSLATED_RELATIONSHIP_KEYS', None) if resources is not None else None


def _quiet_notice(session, text):
    """Whether a notice is one this pack shows whatever was chosen (TRANSLATED_QUIET_NOTICES: High School Story's
    quest-complete notices), so it is no track."""
    import re
    from .content import pack_setting
    resources = getattr(session, 'resources', None)
    pattern = pack_setting(resources, 'TRANSLATED_QUIET_NOTICES', None) if resources is not None else None
    return bool(pattern) and re.fullmatch(pattern, text) is not None


def _shared_costs(session):
    """Whether this pack's turns have a price every option pays, tone and all (Surviving Hollywood's map:
    TRANSLATED_SHARED_COSTS): its shared right/wrong tones are set aside too, and an option that changes nothing is
    unmarked rather than red beside one that gains."""
    from .content import pack_setting
    resources = getattr(session, 'resources', None)
    return bool(pack_setting(resources, 'TRANSLATED_SHARED_COSTS', False)) if resources is not None else False


def _shared_tones(session):
    """Whether this pack's right/wrong tones can be a scene's beat rather than a verdict (TRANSLATED_SHARED_TONES: the X360
    prototype's fail sting, a record scratch every answer of a Monday Planner question plays): a tone every option plays
    alike is set aside, as in a pack whose turns have a price (owner, 2026-11-28)."""
    from .content import pack_setting
    resources = getattr(session, 'resources', None)
    return bool(pack_setting(resources, 'TRANSLATED_SHARED_TONES', False)) if resources is not None else False


def _stat_groups(session):
    """{key: the stat key it counts toward} for a pack whose stat is kept in more than one number (TRANSLATED_STAT_GROUPS)."""
    from .content import pack_setting
    resources = getattr(session, 'resources', None)
    return (pack_setting(resources, 'TRANSLATED_STAT_GROUPS', {}) if resources is not None else {}) or {}


def _stat_weights(session):
    from .content import pack_setting
    resources = getattr(session, 'resources', None)
    return (pack_setting(resources, 'TRANSLATED_STAT_HINTS', {}) if resources is not None else {}) or {}


def _follow(source, value, effects, panels, deadline, max_panels, pause, observer):
    """One option played on an isolated copy of `source` to its next decision or stop: (copy, effects, panels, finished).
    A branch cut off by its budget of panels or instructions keeps what it saw (W2), `finished` False; one that meets an
    unknown service or fails is None, as before: it says nothing."""
    if pause is not None:
        pause()
    preview = deepcopy(source, {id(source.resources): source.resources, id(source.vm.program): source.vm.program})
    preview.vm.step_hook = pause
    # shshd-runtime: HD's Decision Tree saves tree_<serial> games as the script adds nodes; a preview must never
    # write those (or the shared tree file) from a branch the player did not take.
    preview.ephemeral = True
    effects = dict(effects or {})

    def observe(action):
        observer(preview, action, effects)

    try:
        preview._complete_choice(value)
        while preview.vm.steps_executed < deadline:
            if preview.transitioning and preview.engine.scene_transition.phase == 4:
                # Finish the queued native callback, retaining the bounded
                # observer below. Preview has no presentation clock to wait for.
                preview._finish_transition(advance=False)
            action = preview.advance(max_steps=deadline - preview.vm.steps_executed,
                                     max_events=2000, observe=observe)
            if preview.transitioning and preview.engine.scene_transition.phase == 3:
                preview.engine.scene_transition.clear()
            if action.name in PREVIEW_STOPS:
                return preview, effects, panels, True
            if action.name not in PANELS:
                return None
            if panels == max_panels:
                break
            panels += 1
            if action.name == 'vm_pause':
                # Resume the real bytecode pause without running an
                # unobserved advance through Session.answer/tick.
                preview.vm.continue_after_pause()
                preview.pending = None
            elif action.name == 'loading':
                if preview.engine.loading.blocking:
                    preview.vm.resume(0)
                preview.engine.loading = preview.pending = None
            elif action.name == 'survey_confirmation':
                preview._complete_survey(action)
            else:
                preview._complete_panel()
                preview.engine.title_screen = preview.engine.message_panel = None
    except BudgetExceeded:
        pass
    except (ContentError, VMError, OSError, ValueError):
        return None
    return preview, effects, panels, False


def preview_steps(session, ordinary=6000):
    """shshd-runtime (CHOICE_HINTS_PLAN.md R3): a preview's instruction budget, `ordinary` (choices' 6,000, typed answers'
    12,000) times the pack's TRANSLATED_PREVIEW_STEPS / 6000 where it has one. A translated line costs a few hundred
    instructions: the BREW stories' cues came after 6,000 (the full BREW pass, 2026-11-27); New Rules', '11's, X360's and
    Surviving Hollywood's didn't, where a larger budget only made previews slower."""
    from .content import pack_setting
    try:
        steps = pack_setting(session.resources, 'TRANSLATED_PREVIEW_STEPS', None)
    except (AttributeError, KeyError, TypeError, ValueError):
        steps = None
    return ordinary * steps // 6000 if steps else ordinary


def preview_choices(session, *, max_steps=None, max_panels=48, max_options=16,
                    max_decisions=4, max_branches=192, pause=None, loops=True):
    """Compare native outcomes on bounded, isolated runtime copies.

    shshd-runtime: `pause`, if given, is called before each copy and every KiwiVM.STEP_HOOK_EVERY instructions of the
    copies' scripts: a preview on a worker thread steps aside there for the thread drawing the frames.

    Immediate feedback takes precedence. For deferred feedback, compare the
    same later answers across every initial option. An option dominates another
    only if it is never worse and is better for at least one continuation.
    Unmatched decisions, unknown services or exhausted budgets remain unknown.
    In an episode that asks for it (retry_loops_wanted), an option whose every way on comes back to the question unchanged is
    wrong (retry_loop_hints, W4).
    """
    if session.pending and session.pending.name == 'word_game':
        # Service 71 supplies explicit good/bad answers. Read the current deal's
        # weights, including duplicate labels and its native random order.
        game = session.engine.word_game
        return tuple(ChoiceHint('gain' if weight > 0 else 'loss' if weight < 0 else 'no_gain')
                     for weight in game.weights) if game else ()
    if not session.pending or session.pending.name != 'choice':
        return ()
    if max_steps is None:
        max_steps = preview_steps(session)
    if min(max_steps, max_panels, max_options, max_decisions, max_branches) < 1:
        raise ValueError('Preview budgets must be positive')
    details = session.pending.details
    authored = authored_marks(session, details)
    enabled_options = [index for index, on in enumerate(details.get('enabled') or ()) if on]
    if authored and enabled_options and all(index in authored for index in enabled_options):
        # (every answer authored: no preview needed)
        return tuple(ChoiceHint(authored.get(index, 'unknown')) for index in range(len(details.get('options') or ())))
    deadline = session.vm.steps_executed + max_steps
    branches = 0

    def follow(source, value, effects=None, panels=0):
        nonlocal branches
        branches += 1
        if branches > max_branches:
            return None
        return _follow(source, value, effects, panels, deadline, max_panels, pause,
                       lambda preview, action, seen: observe_effects(session, preview, action, seen))

    nodes = [follow(session, value) if enabled and index < max_options else None
             for index, (value, enabled) in enumerate(zip(details['values'], details['enabled']))]
    shared, views = _shared_stats(session, nodes, details, deadline, max_panels, pause)
    stat_pack = _shared_costs(session)
    hints = [ChoiceHint(_node_kind(node, shared, index in views, stat_pack)) for index, node in enumerate(nodes)]
    if stat_pack:
        hints = _stats_over_tones(nodes, shared, hints)
    if not any(node and any(scored(node[1], shared).values()) for node in nodes):
        enabled = [i for i, value in enumerate(details['enabled']) if value]

        def outcomes(group, depth):
            if not group or any(node is None for node in group):
                return None
            if any(any(scored(node[1], shared).values()) for node in group):
                # A branch cut off with nothing seen can't be compared (W2: silence beyond the horizon proves nothing).
                if any(not node[3] and not any(scored(node[1], shared).values()) for node in group):
                    return None
                return [[scored(node[1], shared) for node in group]]
            if any(not node[3] for node in group):
                return None
            actions = [node[0].pending for node in group]
            if all(a.name in ('finished', 'episode_exit') for a in actions):
                return [[{} for _ in group]]
            if depth >= max_decisions or any(a.name != 'choice' for a in actions):
                return None
            # Match the actual script decision and result values, independently
            # of native randomized display order. Do not guess how unrelated
            # questions, disabled options or minigames correspond.
            signatures = [(node[0].scene, a.request.pc,
                           tuple(sorted(v for v, on in zip(a.details['values'], a.details['enabled']) if on)))
                          for node, a in zip(group, actions)]
            if any(s != signatures[0] for s in signatures) or not signatures[0][2]:
                return None
            values = tuple(dict.fromkeys(signatures[0][2]))
            if len(values) > max_options:
                return None
            result = []
            for value in values:
                children = [follow(preview, value, effects, panels) for preview, effects, panels, _ in group]
                leaves = outcomes(children, depth + 1)
                if leaves is None:
                    return None
                result.extend(leaves)
            return result

        try:
            leaves = outcomes([nodes[i] for i in enabled], 1)
        finally:
            # (outcomes calls itself through its own closure cell: a cycle that would keep `follow`, and through it the
            # preview's session copy, until a full collection. Emptying the cell frees them at once.)
            del outcomes
        if leaves is not None:
            dominates = set()
            for a in range(len(enabled)):
                for b in range(len(enabled)):
                    deltas = [row[a].get(key, 0) - row[b].get(key, 0)
                              for row in leaves for key in row[a].keys() | row[b].keys()]
                    if deltas and min(deltas) >= 0 and max(deltas) > 0:
                        dominates.add((a, b))
            for index, original in enumerate(enabled):
                if any(b == index for _, b in dominates):
                    hints[original] = ChoiceHint('no_gain')
                elif any(a == index for a, _ in dominates):
                    hints[original] = ChoiceHint('gain')
    # Absence of recognized feedback alone is not proof of a wrong answer.
    # Mark non-scoring alternatives only when this decision has a known gain.
    has_gain = any(hint.kind == 'gain' for hint in hints)
    hints = [ChoiceHint('unknown') if hint.kind == 'no_gain' and not has_gain else hint for hint in hints]
    hints = _track_hints(nodes, hints, details)
    if loops and not any(hint.kind in ('gain', 'loss', 'mixed') for hint in hints) and retry_loops_wanted(session):
        found = retry_loop_hints(session, nodes, max_steps=max_steps, max_panels=max_panels, pause=pause)
        if found is not None:
            hints = [ChoiceHint(kind) for kind in found]
    if authored:
        hints = [ChoiceHint(authored[index]) if index in authored else hint for index, hint in enumerate(hints)]
    return tuple(hints)


def _node_kind(node, shared=None, view=False, stat_pack=False):
    """An option's own hint from its branch: what it saw, else no_gain when it reached its next decision (W2). Where a
    change every option shares was set aside (the map's price of a turn), an option left with nothing, or one that only
    shows a page and comes back (`view`), is no answer at all: unmarked, never red beside the one that gains (decision (c)).
    In a pack whose turns have a price (`stat_pack`: TRANSLATED_SHARED_COSTS), an option that changes nothing is unmarked
    too: on Surviving Hollywood's map a destination that costs nothing is no worse a place to go than the one that pays."""
    if node is None:
        return 'unknown'
    effects = scored(node[1], shared)
    if any(effects.values()):
        return _kind(effects)
    if stat_pack or shared and (view or any(isinstance(k, tuple) and k[0] == STAT for k in node[1])):
        return 'unknown'
    return 'no_gain' if node[3] else 'unknown'


FEEDBACK_KEYS = ('correct_feedback', 'incorrect_feedback')


def _stats_over_tones(nodes, shared, hints):
    """In a pack whose turns have a price (TRANSLATED_SHARED_COSTS), where an answer moves a stat, an answer whose only
    sign is a right/wrong tone says nothing: the stats are the game's own measure (owner, 2026-11-28: Surviving
    Hollywood's "Tony" question, where "No, it's The Jeff" only plays the fail tone beside a point of stress)."""
    effects = [scored(node[1], shared) if node is not None else {} for node in nodes]
    if not any(key in ('stats', 'stats_up') for row in effects for key in row):
        return hints
    return [ChoiceHint('unknown') if row and set(row) <= set(FEEDBACK_KEYS) else hint for row, hint in zip(effects, hints)]


def _shared_stats(session, nodes, details, deadline, max_panels, pause):
    """({key: change} every option makes alike, {indices of the options that are only a page}) for a pack with stats
    (decision (c), owner 2026-11-27: Surviving Hollywood's map, where every trip costs a point of stress and plays its
    fail tone): the price of the turn, not of the answer, so it says nothing. A key is a stat, or in such a pack a
    right/wrong tone. Where every option moves it the same way, only what one does beyond the least of them counts.
    Options whose branch says nothing (None, or cut off with no stat seen) or that only show a page and come back (Stats
    on the map; Quest Journal's menu, whose own answer leads back) take no part."""
    tones = _shared_costs(session) or _shared_tones(session)
    if not _stat_weights(session) and not tones:
        return {}, set()
    question, costs = question_of(session), _shared_costs(session)

    def view(node):
        preview = node[0]
        if any(scored(node[1]).values()) or preview.pending is None or preview.pending.name != 'choice':
            return False
        if question_of(preview) == question:
            return True
        if node[2] > CHAIN_PANELS or not costs:
            # (A submenu's way straight back is looked for only where turns have a price, Surviving Hollywood's map: in
            # BREW each daily activity opens one, and trying their answers cost seconds a choice for nothing.)
            return False
        for value, on in list(zip(preview.pending.details['values'], preview.pending.details['enabled']))[:8]:
            back = _follow(preview, value, None, 0, preview.vm.steps_executed + (deadline - session.vm.steps_executed),
                           max_panels, pause, lambda _p, _a, _e: None) if on else None
            # Straight back, no line between (a page may count its views; a place on a map that leads back here doesn't)
            if back is not None and back[3] and back[2] == 0 and question_of(back[0]) == question:
                return True
        return False

    views, taking = set(), []
    for index, (node, on) in enumerate(zip(nodes, details['enabled'])):
        if not on or node is None:
            continue
        stats = any(isinstance(k, tuple) and k[0] == STAT for k in node[1])
        if not node[3] and not stats:
            continue
        if node[3] and not stats and view(node):
            views.add(index)
            continue
        taking.append(node)
    if len(taking) < 2:
        return {}, views
    keys = {key for node in taking for key in node[1]
            if (isinstance(key, tuple) and key[0] == STAT) or tones and key in FEEDBACK_KEYS}
    shared = {}
    for key in keys:
        values = {node[1].get(key, 0) for node in taking}
        if len(values) == 1 or all(v > 0 for v in values) or all(v < 0 for v in values):
            # Every option moves it the same way: only what one does beyond the least of them tells them apart.
            shared[key[1] if isinstance(key, tuple) else key] = min(values, key=abs)
    return {key: value for key, value in shared.items() if value}, views


def _track_hints(nodes, hints, details):
    """W8: an option with no better/worse that raised a track ("Order Up!") is `track`, unless every option raised the same."""
    tracks = [tuple(sorted(k[1] for k, v in node[1].items() if isinstance(k, tuple) and k[0] == TRACK and v))
              if node is not None else None for node in nodes]
    live = [t for t, on in zip(tracks, details['enabled']) if on]
    if not any(live) or len(set(live)) == 1:
        return hints
    return [ChoiceHint(TRACK) if tracks[i] and hint.kind in ('unknown', 'no_gain') else hint for i, hint in enumerate(hints)]


# -- retry loops (W4) ----------------------------------------------------------------------------------------------------

CHAIN_PANELS = 2                # at most so many panels between two choices of one chain of picks
CHAIN_LENGTH = 4                # the chain's choices a session remembers (Session.hint_chain)
LOOP_DEPTH = 3                  # picks followed from a question, its own included
LOOP_BRANCHES = 150             # branches one question's loop search may play
# Numbered values a line's portrait rewrites as it shows (the relationship badge's caches) or a choice sets every time
# (the box colour, the badge's hiding): not the game's state.
_UI_KEYS = frozenset((3000, 3001, 629, 651))


def _plain(text):
    return ' '.join(str(text or '').split())


def authored_marks(session, details=None):
    """shshd-runtime (ROADMAP 3.44, AUTHORED_MARKS_PLAN.md): the pending question's authored marks from its add-on
    (manifest `choice_marks`, TRANSLATED_CHOICE_MARKS), as {option index: hint kind}, or {}. A question is matched by its
    options with spaces trimmed, and by the entry's title and text where it gives them. An original_marks question whose
    answers take no colour goes first, so a translated episode's can be cleared without a new add-on."""
    from .content import pack_setting
    resources = getattr(session, 'resources', None)
    if resources is None:
        return {}
    try:
        table = pack_setting(resources, 'TRANSLATED_CHOICE_MARKS', {}) or {}
    except (AttributeError, KeyError, TypeError, ValueError):
        return {}
    details = details if details is not None else session.pending.details
    entries = table.get((getattr(resources, 'record', None) or {}).get('episode_id')) if table else None
    original = original_marks(session, details)
    if not entries or 'unknown' in original.values():
        return original
    options = [_plain(option) for option in details.get('options') or ()]
    for entry in entries:
        if [_plain(option) for option in entry['options']] != options:
            continue
        if 'title' in entry and _plain(entry['title']) != _plain(details.get('title')):
            continue
        if 'text' in entry and _plain(entry['text']) != _plain(details.get('text')):
            continue
        return {int(index): AUTHORED_KINDS[mark] for index, mark in entry['marks'].items()}
    return {}


def original_marks(session, details):
    """ROADMAP 3.77 (ORIGINAL_MARKS_PLAN.md): the pending question's marks in an original SHS or Cause of Death episode
    (choice_marks: by the episode, the script and pc asking it, and each answer's words), as {option index: hint kind}."""
    from .choice_marks import marks
    from .games import game_id
    resources = session.resources
    request = getattr(getattr(session, 'pending', None), 'request', None)
    try:
        found = marks(game_id(resources), getattr(resources, 'record', None), getattr(session, 'scene', None),
                      getattr(request, 'pc', None), details.get('options') or (), details.get('native_options'))
    except (AttributeError, KeyError, TypeError, ValueError):
        return {}
    return {index: AUTHORED_KINDS[mark] for index, mark in found.items()}


def retry_loops_wanted(session):
    """Whether this episode reads a loop back to its question as a wrong answer (owner, 2026-11-27, decision 2): an episode
    made in the Creator (presentation `creator`, or CoD's `choice_loops`), or a pack whose table or add-on manifest says so
    (`CHOICE_LOOP_PACKS`, manifest `choice_loops`)."""
    from .content import declared, pack_setting
    resources = getattr(session, 'resources', None)
    if resources is None:
        return False
    try:
        return bool(declared(resources, 'creator') or declared(resources, 'choice_loops')
                    or pack_setting(resources, 'CHOICE_LOOP_PACKS', False))
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def question_of(session):
    """What makes a choice the same question again: where it is asked, its words, its answers and which are offered."""
    action = session.pending
    if action is None or action.name != 'choice':
        return None
    details = action.details
    return (session.scene, action.request.pc, str(details.get('title')), str(details.get('text')),
            tuple(map(str, details.get('options') or ())), tuple(details.get('enabled') or ()))


def state_of(session):
    """The game's state, for "came back unchanged": the script's data, the linked library's, and the numbered values."""
    numbers = tuple(sorted((k, v) for k, v in session.engine.numbers.items() if v and (k & 0xFFFF) not in _UI_KEYS))
    return hash((tuple(session.vm.data), tuple(getattr(session.vm, 'linked_data', None) or ()), numbers))


def chain_mark(session):
    """The pending choice as Session.hint_chain remembers it."""
    return question_of(session), state_of(session)


def retry_loop_hints(session, nodes, *, max_steps=6000, max_panels=48, pause=None, depth=LOOP_DEPTH,
                     max_branches=LOOP_BRANCHES):
    """W4: gain for the options with a way on, loss for those whose every way on comes back to this question, or to an
    earlier pick of its chain (Session.hint_chain), with the game unchanged; None when that can't be told, or when nothing
    comes back. Ways on are followed through the chain's next picks (choices at most CHAIN_PANELS panels on), `depth` picks
    deep. In a chain whose every option comes back (a later pick after a wrong one), all are wrong (decision 8)."""
    details = session.pending.details
    recent = getattr(session, 'recent_chain', None)
    chain = tuple(recent()) if recent is not None else ()
    root = chain_mark(session)
    if root in chain:
        # This question again, a new attempt (User Test's vision after a wrong set): only the picks before it lead here. The old
        # attempt's later picks are where this one's answers go, not ways back (the g54 round, 2026-11-27).
        chain = chain[:chain.index(root)]
    marks = {root, *chain}
    budget = [max_branches]
    deadline_steps = max_steps

    def verdict(node, level):
        """'back', 'on', or None (unsure)."""
        if node is None:
            return None
        if not node[3]:
            # Cut off by its budget: past the chain's few lines it has gone on (a right answer's story runs long before its
            # next decision: User Test's vision, rebuilt with its narration, 2026-11-27); within them, unsure.
            return 'on' if node[2] > CHAIN_PANELS else None
        preview = node[0]
        if preview.pending is None or preview.pending.name != 'choice':
            return 'on'
        if chain_mark(preview) in marks:
            return 'back'
        if node[2] > CHAIN_PANELS:
            return 'on'                 # a question further on is a new one
        if level >= depth:
            return None
        results = []
        for value, on in zip(preview.pending.details['values'], preview.pending.details['enabled']):
            if not on:
                continue
            budget[0] -= 1
            if budget[0] < 0:
                return None
            child = _follow(preview, value, None, 0, preview.vm.steps_executed + deadline_steps, max_panels, pause,
                            lambda _p, _a, _e: None)
            result = verdict(child, level + 1)
            if result is None:
                return None
            if result == 'on':
                return 'on'
            results.append(result)
        return 'back' if results else None

    if not any(node is not None and node[3] and node[0].pending is not None and node[0].pending.name == 'choice'
               and (chain_mark(node[0]) in marks or node[2] <= CHAIN_PANELS) for node in nodes):
        del verdict
        return None                     # (nothing comes back, nor is a chain's next pick: most choices stop here)
    results = []
    try:
        for node, on in zip(nodes, details['enabled']):
            if not on:
                results.append('off')
                continue
            # The first level's branches were played with today's budgets: their panels count from this question.
            results.append(verdict(node, 1))
    finally:
        del verdict                     # (its own closure cell: a cycle, as preview_choices' outcomes)
    live = [r for r in results if r != 'off']
    if not live or any(r is None for r in live) or 'back' not in live:
        return None
    if 'on' not in live:
        return ['loss' if r == 'back' else 'unknown' for r in results] if chain else None
    return ['gain' if r == 'on' else 'loss' if r == 'back' else 'unknown' for r in results]


WORD_GAME_SCORES = 16           # word_game_outcomes tries scores 0..15: a 20 s quiz deals about seven words
ARENA_RESULTS = 16              # arena_outcomes tries results 0..15 (the library's games grade 0-10)


def word_game_outcomes(session, *, max_steps=6000, max_panels=6):
    """shshd-runtime: the pending word quiz's outcomes, as [(lowest score, highest score or None for "or more")] in
    score order, or None when the previews cannot tell. Each score from 0 to WORD_GAME_SCORES - 1 finishes the quiz
    on an isolated runtime copy, which plays on through its next panels to its next decision; neighbouring scores
    whose stories are the same are one outcome. Most quizzes have two (passed at 6), some three (Football Star's
    movie date: 0-3, 4-5, 6 or more), the vote packages one. For the skip prompt (desktop.Desktop._host_prompt)."""
    if not session.pending or session.pending.name != 'word_game' or session.engine.word_game is None:
        return None

    def finish(preview, score):
        game = preview.engine.word_game
        game.score = score                                  # as Session.skip_minigame finishes it
        game.round = max(game.round, score + 1)
        preview._complete_choice(game.score)                # a queued transition finishes in the preview's loop
        preview.engine.word_game = None
    return _outcomes(session, finish, range(WORD_GAME_SCORES), max_steps, max_panels)


def x360_slot_outcomes(session, *, max_steps=6000, max_panels=30):
    """shshd-runtime: the outcomes of the X360 slot machine about to start, for its skip prompt: its points 0 to 5. Dating Beth's has
    three, parting at 3 and at 5."""
    if not session.pending or session.pending.name != 'x360_slot':
        return None

    def finish(preview, points):
        preview._complete_minigame(result=points)
    return _outcomes(session, finish, range(6), max_steps, max_panels, numbers=False)


# With the translator's cut-offs, a preview only confirms that the stretches either side of one tell different stories, which shows
# within a few messages: CUT_PANELS of them (all 75 the Campaign reaches matched the full search at 2, 2026-11-06; 4 leaves room).
CUT_PANELS = 4


def brew_catch_cuts(session):
    """The cut-offs the translator handed the pending catch game (service 221's 12th argument: a table of a count and the
    scores at which its story can go another way), or None when it gave none (-1) or the call has 11 arguments."""
    request = getattr(session.pending, 'request', None)
    args = getattr(request, 'args', ())
    if len(args) < 12 or args[11] == 0xFFFF or args[11] < 0:
        return None
    try:
        count = session.vm.read_word(args[11])
        if not 0 <= count <= 32:
            return None
        return [session.vm.read_word(args[11] + 1 + k) for k in range(count)]
    except (IndexError, VMError):
        return None


def brew_catch_outcomes(session, *, max_steps=40000, max_panels=30):
    """shshd-runtime: the outcomes of the BREW catch game about to start, for its skip prompt, as word_game_outcomes has
    them, over its scores 0 to its target. Most part only at the target; about 30 of the Campaign's also at a lower
    cut-off (mostly 30: 0-29, 30-44, 45), and Classic and Fall '06 have others (2026-11-05, catch_bands). Every fifth
    score is tried, then each change is narrowed to the score it happens at. A translated line costs a few hundred
    instructions, hence the arena's budget."""
    if not session.pending or session.pending.name != 'brew_catch' or session.engine.brew_catch is None:
        return None
    target = session.engine.brew_catch.target

    def finish(preview, score):
        preview.start_minigame()
        preview._complete_minigame(result=score)
    cuts = brew_catch_cuts(session)
    if cuts is not None:
        # The translator read where the story parts (brew.catch_cuts): one score per stretch tells each stretch's story.
        starts = sorted({0, *(c for c in cuts if 0 < c <= target)})
        groups = []
        for start in starts:
            seen = _preview_story(session, finish, start, max_steps, CUT_PANELS, numbers=False)
            if seen is None:
                break
            if groups and groups[-1][1] == seen:
                continue
            groups.append([start, seen])
        else:
            return [(low, None if k == len(groups) - 1 else groups[k + 1][0] - 1) for k, (low, _) in enumerate(groups)]
    seen = {}

    def story(score):
        if score not in seen:
            seen[score] = _preview_story(session, finish, score, max_steps, max_panels, numbers=False)
        return seen[score]
    coarse = sorted({*range(0, target + 1, 5), target})
    if any(story(score) is None for score in coarse):
        return None
    cuts = []
    for low, high in zip(coarse, coarse[1:]):
        a, b = story(low), story(high)
        if a == b:
            continue
        # One change between them, narrowed by halves. A preview need only play as far as the two stories part (`depth`
        # panels): a shorter one is the start of the longer, so the narrowing previews stop there (owner, 2026-11-07: the
        # M.A.S.H. packs' fifteen-way prompts were slow to open).
        depth = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        side = a[:depth + 1]
        while high - low > 1:
            middle = (low + high) // 2
            if middle in seen:
                near = seen[middle] and seen[middle][:depth + 1]
            else:
                near = _preview_story(session, finish, middle, max_steps, depth, numbers=False)
            if near is None:
                return None
            low, high = (middle, high) if near == side else (low, middle)
        cuts.append(high)
    bounds = [0, *cuts, target + 1]
    return [(bounds[k], None if k == len(bounds) - 2 else bounds[k + 1] - 1) for k in range(len(bounds) - 1)]


def shs11_outcomes(session, *, max_steps=6000, max_panels=30):
    """shshd-runtime: the outcomes of the SHS '11 game about to start, for its skip prompt: its results 0 to 2. Nearly all its
    games have two, parting at 2; the Superstore has three."""
    if not session.pending or session.pending.name not in ('shs11_memory', 'shs11_reflex'):
        return None

    def finish(preview, result):
        preview._complete_minigame(result=result)
    game = getattr(session.engine, session.pending.name)
    return _outcomes(session, finish, range(getattr(game, 'best_result', 2) + 1), max_steps, max_panels, numbers=False)


def arena_outcomes(session, *, max_steps=40000, max_panels=30):
    """shshd-runtime: the outcomes of the New Rules arena game about to start (its skip question, service 213 pending),
    as word_game_outcomes has them, for the results 0 to ARENA_RESULTS - 1 the game could hand its story. It looks 30
    panels on: The Break Up's last game has a route (a result of exactly 5) that parts from 0-4 only 18 lines later.
    Checked on all 107 arena games of the 50 New Rules episodes against playing each result 0-40 to the episode's end
    (2026-10-31): two routes in 100, three in 6, one in 1, and none past 15. Stories that differ only in a number
    they show are one route (none of those games' do; the Arena Test shows each result)."""
    if not session.pending or session.pending.name != 'arena_skip':
        return None

    def finish(preview, result):
        preview.vm.resume(result)
        preview.pending = None
    return _outcomes(session, finish, range(ARENA_RESULTS), max_steps, max_panels, numbers=False)


def word_game_options(outcomes, game=None):
    """(option labels, the score each finishes the quiz with) for the skip prompt, best first, then "Play" (labels
    only): Win / Lose for two outcomes (or when the previews cannot tell), Skip for one, the score ranges for more
    ("Score 6 or more", "Score 4 to 5", "Score 0 to 3"). The best outcome scores a perfect game (`game`'s
    WordGame.skip_score: never under that outcome's lowest score; ROADMAP 3.30, 2026-11-29), or without `game` the most a
    quiz can, 32767, as Win always did; any other its lowest score."""
    def best(threshold=None):
        return game.skip_score(threshold) if game is not None else 32767
    if outcomes is None or len(outcomes) == 2:
        return ('Win', 'Lose', 'Play'), (best(outcomes[-1][0] if outcomes else None), 0)
    if len(outcomes) == 1:
        return ('Skip', 'Play'), (best(),)
    labels, scores = [], []
    for index, (low, high) in enumerate(reversed(outcomes)):
        labels.append(f'Score {low} or more' if high is None else f'Score {low}' if low == high
                      else f'Score {low} to {high}')
        scores.append(best(low) if index == 0 else low)
    return (*labels, 'Play'), tuple(scores)


def arena_skip_options(outcomes):
    """(option labels, the result each hands the story) for a New Rules arena game's skip prompt, as word_game_options
    labels them (Win / Lose, Skip, or the result ranges), then "Play" (labels only). Each outcome hands its lowest
    result: every result in it leads the same way to the episode's end (checked on all 50 episodes, 2026-10-31)."""
    labels, _ = word_game_options(outcomes)
    if outcomes is None:
        return labels, (ARENA_RESULTS - 1, 0)
    return labels, tuple(low for low, _ in reversed(outcomes))


def brew_catch_skip_options(outcomes, target):
    """(option labels, the score each finishes the BREW catch game with) for its skip prompt, as word_game_options labels
    them (Win / Lose, Skip, or the score ranges), then "Play" (labels only). The best outcome scores the target, as
    the game itself can at most; any other its lowest score."""
    labels, _ = word_game_options(outcomes)
    if outcomes is None or len(outcomes) == 2:
        return labels, (target, 0)
    if len(outcomes) == 1:
        return labels, (target,)
    best = outcomes[-1][0]                      # nothing scores more than the target, so the best names it
    labels = (f'Score {target}' if best >= target else f'Score {best} to {target}', *labels[1:])
    return labels, tuple(target if index == 0 else low for index, (low, _) in enumerate(reversed(outcomes)))


def shs11_skip_options(outcomes, best=2):
    """(option labels, the result each hands the story) for an SHS '11 game's skip prompt, best first, then "Play" (labels only):
    Win / Lose for two outcomes (or when the previews cannot tell), Skip for one, Win / Come close / Lose for its three."""
    if outcomes is None or len(outcomes) == 2:
        return ('Win', 'Lose', 'Play'), (best, 0)
    if len(outcomes) == 1:
        return ('Skip', 'Play'), (best,)
    return ('Win', 'Come close', 'Lose', 'Play'), (2, 1, 0)


PLAY = None                     # skip_prompt's outcome for Play


def skip_prompt(session):
    """shshd-runtime: the skip prompt a player with Ask to Skip Mini-Games puts over the pending mini-game, as [(label, outcome)]
    in its order, Play last (outcome PLAY); None where it puts none. The same labels and outcomes as desktop.Desktop._host_prompt,
    for players without a window (the Creator's playtest); answer_skip_prompt answers it as the player does. A New Rules arena
    game's (service 213 waiting) is the one shown whatever has started; the others only before their game has."""
    action = session.pending
    name = action.name if action else None
    if name == 'arena_skip':
        labels, results = arena_skip_options(arena_outcomes(session))
        return list(zip(labels, (*results, PLAY)))
    if name not in ('word_game', 'word_grid', 'football') and not session.minigame_unstarted:
        return None
    if name in ('word_grid', 'football', 'x360_leash', 'x360_diss', 'x360_battle'):
        return [('Win', True), ('Lose', False), ('Play', PLAY)]
    if name == 'x360_puzzle':
        return [('Skip', False), ('Play', PLAY)]
    if name == 'hss_bubbles':
        return [('Skip', session.engine.hss_bubbles.spec['stars'][1]), ('Play', PLAY)]     # (its two-star score)
    if name == 'word_game':
        labels, values = word_game_options(word_game_outcomes(session), session.engine.word_game)
    elif name == 'x360_slot':
        labels, values = arena_skip_options(x360_slot_outcomes(session))
        labels = tuple(label.replace(' or more', '') for label in labels)        # (5 is all there is)
    elif name in ('shs11_memory', 'shs11_reflex'):
        labels, values = shs11_skip_options(shs11_outcomes(session), getattr(getattr(session.engine, name), 'best_result', 2))
    elif name == 'brew_catch':
        labels, values = brew_catch_skip_options(brew_catch_outcomes(session), session.engine.brew_catch.target)
    else:
        return None
    return list(zip(labels, (*values, PLAY)))


def answer_skip_prompt(session, outcome):
    """Answer the pending mini-game's skip prompt with one of skip_prompt's outcomes, as the player's choice does: an outcome
    finishes the game with it (the story going on), PLAY lets it play, with the go-ahead the prompt gave."""
    name = session.pending.name if session.pending else None
    if name == 'arena_skip':
        return session.answer(-1 if outcome is PLAY else outcome)
    if outcome is PLAY:
        session.start_minigame()
        if name in ('x360_slot', 'x360_leash', 'x360_diss', 'x360_battle', 'x360_puzzle'):
            getattr(session.engine, name).start()           # the prompt was its go-ahead: no second one
        return session.pending
    if name == 'word_game':
        return session.skip_word_game(outcome)
    if name == 'x360_slot':
        return session.skip_x360_slot(outcome)
    if name in ('shs11_memory', 'shs11_reflex'):
        return session.skip_shs11(outcome)
    if name == 'brew_catch':
        return session.skip_brew_catch(outcome)
    if name == 'hss_bubbles':
        return session.skip_hss_bubbles(outcome)
    return session.skip_minigame(outcome)


def _preview_story(session, finish, value, max_steps, max_panels, numbers=True):
    """What `finish(preview, value)` leads to on an isolated runtime copy that plays on through its next panels to its
    next decision, or None when the copy can't tell."""
    preview = deepcopy(session, {id(session.resources): session.resources,
                                 id(session.vm.program): session.vm.program})
    preview.ephemeral = True
    deadline = preview.vm.steps_executed + max_steps
    shown = []
    try:
        finish(preview, value)
        for _ in range(max_panels + 1):
            if preview.transitioning and preview.engine.scene_transition.phase == 4:
                preview._finish_transition(advance=False)
            action = preview.advance(max_steps=deadline - preview.vm.steps_executed, max_events=2000)
            if preview.transitioning and preview.engine.scene_transition.phase == 3:
                preview.engine.scene_transition.clear()
            details = action.details or {}
            text = str(details.get('text') or details.get('title') or '')
            shown.append((action.name, preview.scene, text if numbers else re.sub(r'\d+', '#', text)))
            if action.name in DECISIONS or action.name not in PANELS:
                break
            if action.name == 'vm_pause':
                preview.vm.continue_after_pause()
                preview.pending = None
            elif action.name == 'loading':
                if preview.engine.loading.blocking:
                    preview.vm.resume(0)
                preview.engine.loading = preview.pending = None
            elif action.name == 'survey_confirmation':
                preview._complete_survey(action)
            else:
                preview._complete_panel()
                preview.engine.title_screen = preview.engine.message_panel = None
    except (ContentError, VMError, OSError, ValueError, AttributeError):
        return None
    return tuple(shown)


def _outcomes(session, finish, values, max_steps, max_panels, numbers=True):
    """[(lowest value, highest value or None for "or more")] of the stories `finish(preview, value)` leads to, each
    value tried on an isolated runtime copy that plays on through its next panels to its next decision; or None.
    `numbers` False: text that differs only in its numbers reads the same."""
    def story(value):
        return _preview_story(session, finish, value, max_steps, max_panels, numbers)

    groups = []
    for value in values:
        seen = story(value)
        if seen is None:
            return None
        if groups and groups[-1][2] == seen:
            groups[-1][1] = value
        else:
            groups.append([value, value, seen])
    return [(low, None if index == len(groups) - 1 else high) for index, (low, high, _) in enumerate(groups)]


def _kind(effects):
    gain, loss = any(v > 0 for v in effects.values()), any(v < 0 for v in effects.values())
    return 'mixed' if gain and loss else 'gain' if gain else 'loss' if loss else 'no_gain'
