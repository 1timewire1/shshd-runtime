"""High School Story's hand staging (reference/Other Games/docs/HSS_HU_PLAN.md H6b; owner, 2026-12-03): each episode's
backgrounds and music chosen by reading its story, line by line, and narration written for what the episode skips (the
school-building between a quest's parts). The owner plays an episode and notes changes; they go in the same file. A
chain with no staging file keeps the automatic choice (hss_backgrounds' keywords, hss_music's moods).

A staging file, hss_staging/<chain id>.json:

    {"card": PICTURE,
     "scenes": {"<scene>": {"bg": PICTURE, "music": TRACK, "narration": ["...", ...], "after": ["...", ...],
                            "lines": {"<n>": {"bg": PICTURE, "music": TRACK, "narration": ["...", ...],
                                              "skip": true, "text": "...", "fix": {"..": "."}}},
                            "detour": {"chain": SIDE CHAIN, "ask": "What do you say?", "go": "...", "stay": "...",
                                       "back": ["...", ...], "back_bg": PICTURE, "back_music": TRACK},
                            "date_night": {"chapter": N, "only_single": true, "intro": ["...", ...], "ask": "...", "go": "...",
                                           "stay": "...", "after": ["...", ...], "bg": PICTURE, "music": TRACK,
                                           "back": ["...", ...], "back_bg": PICTURE, "back_music": TRACK}}},
     "end": {"narration": ["...", ...]},
     "picks": {"<quest id>": {"<slot>": {"gender": "male" | "female", "choose": true, "ask": "...", "people": [REF, ...]}}},
     "prologue": [{"script": "tutorial_start.lua", "function": "tutorial_4_build_admissions", "from": N, "to": N}, ...],
     "requests": {"<quest id>": "what its giver says first, in story words"},
     "joins": [CHAIN, ...],
     "place": MAIN CHAIN,
     "revision": N}

"card" is the title card's picture (so the episode's preview's and Up Next's): the place the story is about, one it uses, and
none that gives a surprise away; the school front for a story about the school itself (owner, 2026-12-30;
HSS_TITLE_CARDS_PLAN.md).
A scene is a quest's intro, outro or one of the scenes between them that its card had the player play ("pass
script": Opening Night's "Julian!" and "Payton!"; hss.quest_scenes), by its function's name, as `dump` lists it. Its "bg", "music" and "narration" apply as
it starts (narration over its picture, before its first line); "after" is narration past its last line (before the next quest's
picks are asked). "detour", at the scene's end, is a choice: "go" plays a side story there (another chain the game
branched to from this scene, ROADMAP 4.5a: its quests, staged by its own file, as part of this episode), then "back"
narration (over "back_bg" and "back_music" when given, else the side story's last) and the picture and track from
before it; "stay" plays the scene's "after" instead. "date_night", at the scene's end (before any detour), offers a
date (hss.date_night; HSS_SIDE_CONTENT_PLAN.md 5a): its "intro" narration (over its "bg" and "music"), then "ask"
(default "Ask someone out tonight?") with "go" and "stay"; staying plays its own "after", going plays the date (who,
where, HSS's scene, the level) and then "back" over "back_bg" and "back_music"; "only_single" offers it only while the
player dates nobody (the chapters that need a partner); "chapter" names the chapter whose night it is when that
chapter has no free evening (ch. 63's dance night is offered at the end of ch. 62). A line may carry a "date_night"
too, offered before it (and before its own cue), where the evening falls inside a scene (The Final Tally's party
planning, then "On the day of the party"); never inside an `if` arm. A chapter must be in
hss.DATE_NIGHT_CHAPTERS. "lines" apply before its line n (counted from 0 in the
order the script is written, as `dump` numbers them; a line inside an `if` arm changes only that arm). A line's "skip" leaves
it out (its cue still plays) and "text" is said instead of it, by the same speaker, in our own words: for lines about the
game's quests and buildings rather than the story. "fix" corrects a typo in the line: the smallest piece around it and
what it should be (`typos` lists suspects); a scene's "menu_fix" ({"..": "."}) does the same in its menus' prompts and
answers; its "menu_take" ({"prompt": "answer"}) takes that answer without asking, for a menu about the game rather than
the story (12 Angry Classmates' "Have you met Kallie?"). Narration and "text" may name the quest's picks
({QUEST_CHAR_1_NAME}) and the player ({YOU}). "end": after the chain's last scene. "requests": a staged chain leaves out
its quest cards' captions (the quest menu's, which the scenes say again), unless one is given here. "picks": a quest's classmate slot (1-3, $HSS_Qn) in the gender the story needs (Homecoming's football
players); "choose" makes the slot the player's answer to a story question ("ask", e.g. Mia's "The cutest person in
school is..."): the named cast already in the story (or "people"), of the slot's gender and type, and two classmates
(owner, 2026-12-04: a prompt to choose a person shouldn't pick one for the player); "as" ("QUEST/SLOT") sends the
classmate an earlier quest's slot sent, where the story goes on with them (The Transfer Student's actor and emo). "prologue": story functions of another script played before the first quest, story only (the tutorial's
opening, which the game told around its building tutorial); each is a scene "prologue/FUNCTION", staged as any other.
"from" and "to" play only that stretch of it (its first and last lines, as `dump` numbers them): a side story's invitation,
cut from the main story with "skip" and played as the side story's setup instead (owner, 2026-12-04).
The text still comes from the APK at build time. "revision": raised with each change after the episode has been played, so a newer build replaces the copy
players have (the episode's version is hss.EPISODE_VERSION + it). "joins": chains the game split off this one's story
(The Wild Wes's Parts 2-9, prim_0012_wes_b), played after its quests in the same episode and staged in this file; they
are no episodes of their own (hss.select); nor is a side story a "detour" plays. "place" (a side episode's): the main-story
chapter (its chain id) it comes after in Story Order and its list (hss_lists; owner, 2026-12-05), set when it is staged, by
reading it (the cast it assumes, the season); without it, after the chapter that unlocked it in HSS.

PICTURE: a place of hss_backgrounds.PLACES, with "/night" or "/sunset" for that time ("hallway/night"), or a Choices
background by name ("ch:bgz_romance_int_school_hallway_neutral"), which must be in hss_backgrounds.ADDON_BACKGROUNDS.
TRACK: a track hss_music.MUSIC_TRACKS has, by its Choices name ("music_romance_friendly").

    python tools/translate/hss_staging.py dump CHAIN --apk "<HSS - extracted>/apk"   (the scenes, numbered lines, places)
"""
import json
from pathlib import Path
import sys

import hss_backgrounds
import hss_music

STAGING_DIR = Path(__file__).with_name('hss_staging')


CUE_KEYS = {'bg', 'music', 'narration', 'skip', 'text', 'fix', 'date_night'}         # (a line's; a scene's: SCENE_KEYS)
SCENE_KEYS = {'bg', 'music', 'narration', 'after', 'lines', 'detour', 'date_night', 'menu_fix', 'menu_take'}
DETOUR_KEYS = {'chain', 'ask', 'go', 'stay', 'back', 'back_bg', 'back_music'}
DATE_NIGHT_KEYS = {'chapter', 'only_single', 'intro', 'ask', 'go', 'stay', 'after', 'bg', 'music', 'back', 'back_bg', 'back_music'}


class StagingError(ValueError):
    pass


def load(chain_id, folder=STAGING_DIR):
    """The chain's staging ({} with none)."""
    path = Path(folder) / f'{chain_id}.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def picture_id(value, addon=True):
    """A staging PICTURE's resource id (with the add-on; without it, the shared bank's for a place it has, else None)."""
    if value.startswith('ch:') or value.startswith('sd:'):
        if value not in hss_backgrounds.ADDON_BACKGROUNDS:
            raise StagingError(f'{value} is not in hss_backgrounds.ADDON_BACKGROUNDS')
        return hss_backgrounds.resource_id(value) if addon else None
    place, _, time = value.partition('/')
    time = time or 'day'
    if place not in hss_backgrounds.PLACES or time not in ('day', 'night', 'sunset'):
        raise StagingError(f'unknown place {value}')
    if not addon:
        return hss_backgrounds.bank_id(place, time, False) if place in hss_backgrounds.BANK else None
    return hss_backgrounds.bank_id(place, time, True)


def track_id(name):
    if name not in hss_music.MUSIC_TRACKS:
        raise StagingError(f'{name} is not in hss_music.MUSIC_TRACKS')
    return hss_music.resource(name)


def check(staging, scenes):
    """Problems with a staging file against the chain's scenes ({scene: line count}): unknown scenes, lines past a
    scene's end, pictures or tracks the add-on lacks."""
    problems = []
    for scene, entry in (staging.get('scenes') or {}).items():
        if scene not in scenes:
            problems.append(f'no scene {scene}')
            continue
        cues = [entry] + list((entry.get('lines') or {}).values())
        for n in entry.get('lines') or {}:
            if not n.isdigit() or int(n) >= scenes[scene]:
                problems.append(f'{scene}: no line {n} (it has {scenes[scene]})')
        for cue in cues:
            try:
                if cue.get('bg'):
                    picture_id(cue['bg'])
                if cue.get('music'):
                    track_id(cue['music'])
                unknown = set(cue) - (SCENE_KEYS if cue is entry else CUE_KEYS)
                if unknown:
                    problems.append(f'{scene}: unknown {", ".join(sorted(unknown))}')
                if cue.get('skip') and cue.get('text'):
                    problems.append(f'{scene}: a line both left out and replaced')
                if cue is entry and cue.get('detour') is not None:
                    detour = cue['detour']
                    if set(detour) - DETOUR_KEYS:
                        problems.append(f'{scene}: unknown detour {", ".join(sorted(set(detour) - DETOUR_KEYS))}')
                    if not all(detour.get(k) for k in ('chain', 'go', 'stay')):
                        problems.append(f'{scene}: a detour needs its "chain", "go" and "stay"')
                    if detour.get('back_bg'):
                        picture_id(detour['back_bg'])
                    if detour.get('back_music'):
                        track_id(detour['back_music'])
                if cue.get('date_night') is not None:
                    night = cue['date_night']
                    if set(night) - DATE_NIGHT_KEYS:
                        problems.append(f'{scene}: unknown date_night {", ".join(sorted(set(night) - DATE_NIGHT_KEYS))}')
                    for key in ('bg', 'back_bg'):
                        if night.get(key):
                            picture_id(night[key])
                    for key in ('music', 'back_music'):
                        if night.get(key):
                            track_id(night[key])
            except StagingError as error:
                problems.append(f'{scene}: {error}')
    return problems


def dump(chain_id, apk, out=sys.stdout):
    """The chain as the build plays it: each quest (title, its card's caption, what the game made you build or do first),
    each scene's automatic place and track, its numbered lines (indented inside `if` arms), with the staging file's
    pictures and tracks in [brackets] and its narration after >> where they come."""
    import hss
    game = hss.Game.open(apk)
    staging = load(chain_id)
    staged = staging.get('scenes') or {}
    # (the automatic choices, with the file's prologue so its lines get numbers too)
    prologue = {k: staging[k] for k in ('prologue', 'joins') if staging.get(k)}
    project, info = hss.translate(game, chain_id, art=False, staging=prologue, keep_episode=True)
    episode = info['episode']

    def write_cue(cue, depth=0):
        pad = '     ' + '  ' * depth
        marks = [f'{k} {cue[k]}' for k in ('bg', 'music') if cue.get(k)]
        if marks:
            out.write(f"{pad}[{', '.join(marks)}]\n")
        for text in cue.get('narration') or ():
            out.write(f'{pad}>> {text}\n')

    # (a prologue entry's "from"/"to" stretch: the lines outside it aren't played)
    ranges = {f"prologue/{e['function']}": (e.get('from', 0), e.get('to', 10 ** 6))
              for e in staging.get('prologue') or () if 'from' in e or 'to' in e}

    def write_scene(scene):
        entry = staged.get(scene) or {}
        write_cue(entry)
        first, last = ranges.get(scene, (0, 10 ** 6))
        for s, n, depth, who, text in episode.line_log:
            if s == scene:
                if n is not None and not first <= n <= last:
                    who = f'(outside from/to) {who}'
                elif n is not None and str(n) in (entry.get('lines') or {}):
                    cue = entry['lines'][str(n)]
                    if cue.get('date_night'):
                        out.write(f"     DATE NIGHT{' (only while single)' if cue['date_night'].get('only_single') else ''}"
                                  f": {cue['date_night'].get('ask') or 'Ask someone out tonight?'}\n")
                    write_cue(cue, depth)
                    if cue.get('skip'):
                        who = f'(left out) {who}'
                    elif cue.get('text'):
                        text = f"{cue['text']}   (was: {text})"
                    elif cue.get('fix'):
                        text = f"{text}   (fixed: {cue['fix']})"
                out.write(f"{n if n is not None else '':>4} {'  ' * depth}{(who + ': ') if who else ''}{text}\n")
        night = entry.get('date_night')
        if night:
            out.write(f"     DATE NIGHT{' (only while single)' if night.get('only_single') else ''}: "
                      f"{night.get('ask') or 'Ask someone out tonight?'}\n")
        detour = entry.get('detour')
        if detour:
            out.write(f"     DETOUR {detour.get('ask') or 'What do you say?'} [{detour.get('go')} -> "
                      f"{detour.get('chain')} | {detour.get('stay')}]   (dump {detour.get('chain')} for its scenes)\n")
            for text in detour.get('back') or ():
                out.write(f'       back >> {text}\n')
        for text in entry.get('after') or ():
            out.write(f"     {'stay ' if detour else ''}>> {text}\n")

    for scene, auto in episode.scene_auto.items():
        if auto['quest'] == 'prologue':
            out.write(f"\n### {scene}  (prologue)\n")
            write_scene(scene)
    for quest in episode.quests:
        out.write(f"\n## Quest {quest.get('id')}: {quest.get('title')}\n")
        if quest.get('quote'):
            kept = (staging.get('requests') or {}).get(quest.get('id'))
            out.write(f"   card: {hss.request_text(quest.get('quote'))}\n")
            if kept:
                out.write(f'   >> {kept}\n')
        for r in hss.requirements(quest):
            out.write('   needs: ' + ', '.join(f'{k}={v}' for k, v in r.items() if v not in (None, '', 0)) + '\n')
        # (a staged "choose" pick: who it offers, as the build will; slots in order, min_count each, as place_picks)
        slots = [spec for spec, count in hss.sent_specs(quest) for _ in range(count)][:3]
        for n, spec in enumerate(slots, 1):
            pick = ((staging.get('picks') or {}).get(quest.get('id')) or {}).get(str(n)) or {}
            if pick.get('choose') and spec['kind'] in ('generic', 'typed') and not quest.get('branching'):
                episode.staging = staging
                people, _ = hss.pick_choices(episode, quest.get('id'), n, spec)
                names = ', '.join(episode.person(c)[1] for c in people)
                out.write(f"   CHOICE (slot {n}): {pick.get('ask') or hss.WHO_GOES} [{names}{', ' if names else ''}"
                          f"two classmates]\n")
        for scene, auto in episode.scene_auto.items():
            if auto['quest'] != quest.get('id'):
                continue
            out.write(f"\n### {scene}  (auto: {auto['place']} [{auto['how']}], {auto['track']})\n")
            write_scene(scene)
    if staging.get('end'):
        out.write('\n### end\n')
        write_cue(staging['end'])


# Typo suspects (owner, 2026-12-04: a ".!" in batch 1): each a pattern and what it catches. Intended ones ("Ugggggh",
# "?!", a stammered "I... I...") are left; `typos` lists, the staging's "fix" corrects.
TYPO_PATTERNS = (
    (r'(?<![.!?])[.,;:][!?,;:]|[!?][.,;:]|,\.|(?<!\.)\.\.(?!\.)|\.{4,}', 'punctuation doubled'),
    (r'\b(\w+) \1\b', 'a word twice'),
    (r'\s[,.!?;:](?!\.\.)', 'space before punctuation'),
    (r'[a-z][,;:!?][A-Za-z]|[a-z]{2}\.[A-Z][a-z]', 'no space after punctuation'),
    (r'(?<!\.\.)(?<!\b[A-Z])[.!?] [a-z]', 'lower case after a sentence'),
    (r'\bi\b', 'a lower-case I'),
    (r"\b(?:a|an) (?:\w+s)\b(?! of)", 'a with a plural (check)'),
    (r"^(?:Congratulations!|Find out (?:in|next)|What(?:'s| is) going to happen next\?)|in (?:our|the) next quest",
     "the game's teaser"),
)


def typos(chain_id, apk=None, game=None):
    """[(scene, line, kind, text)] of the chain's lines (and menus) that look like typos."""
    import re
    import hss
    game = game or hss.Game.open(apk)
    staging = load(chain_id)
    prologue = {k: staging[k] for k in ('prologue', 'joins') if staging.get(k)}
    _, info = hss.translate(game, chain_id, art=False, staging=prologue, keep_episode=True)
    found = []
    own = {q.get('id') for q in info['episode'].quests} | {'prologue'}
    for scene, n, _, who, text in info['episode'].line_log:
        if info['episode'].scene_auto.get(scene, {}).get('quest') not in own:
            continue                    # (a detour's side story: `typos` it by its own chain)
        cue = (((staging.get('scenes') or {}).get(scene) or {}).get('lines') or {}).get(str(n)) or {}
        if cue.get('skip') or cue.get('text') or cue.get('fix'):
            continue                    # (handled in the staging already)
        for pattern, kind in TYPO_PATTERNS:
            flags = re.I if kind == 'a word twice' else 0
            if re.search(pattern, text, flags):
                found.append((scene, n, kind, f"{who + ': ' if who else ''}{text}"))
    return found


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] in ('dump', 'typos'):
        apk = sys.argv[sys.argv.index('--apk') + 1]
        sys.stdout.reconfigure(encoding='utf-8')
        if sys.argv[1] == 'dump':
            dump(sys.argv[2], apk)
        else:
            import hss
            game = hss.Game.open(apk)
            for chain in sys.argv[2:sys.argv.index('--apk')]:
                for scene, n, kind, text in typos(chain, game=game):
                    print(f'{chain} {scene} {n}: [{kind}] {text}')
    else:
        raise SystemExit(__doc__)
