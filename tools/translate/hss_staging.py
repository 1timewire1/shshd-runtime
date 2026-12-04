"""High School Story's hand staging (reference/Other Games/docs/HSS_HU_PLAN.md H6b; owner, 2026-12-03): each episode's
backgrounds and music chosen by reading its story, line by line, and narration written for what the episode skips (the
school-building between a quest's parts). The owner plays an episode and notes changes; they go in the same file. A
chain with no staging file keeps the automatic choice (hss_backgrounds' keywords, hss_music's moods).

A staging file, hss_staging/<chain id>.json:

    {"scenes": {"<scene>": {"bg": PICTURE, "music": TRACK, "narration": ["...", ...],
                            "lines": {"<n>": {"bg": PICTURE, "music": TRACK, "narration": ["...", ...]}}}},
     "end": {"narration": ["...", ...]},
     "picks": {"<quest id>": {"<slot>": {"gender": "male" | "female"}}},
     "prologue": [{"script": "tutorial_start.lua", "function": "tutorial_4_build_admissions"}, ...],
     "requests": {"<quest id>": "the request in story words, or '' for none"},
     "revision": N}

A scene is a quest's intro or outro (its function's name, as `dump` lists it). Its "bg", "music" and "narration" apply as
it starts (narration over its picture, before its first line); "lines" apply before its line n (counted from 0 in the
order the script is written, as `dump` numbers them; a line inside an `if` arm changes only that arm). "end": after the
chain's last scene. "picks": a quest's classmate slot (1-3, $HSS_Qn) in the gender the story needs (Homecoming's football
players). "prologue": story functions of another script played before the first quest, story only (the tutorial's
opening, which the game told around its building tutorial); each is a scene "prologue/FUNCTION", staged as any other.
The text still comes from the APK at build time. "revision": raised with each change after the episode has been played, so a newer build replaces the copy
players have (the episode's version is hss.EPISODE_VERSION + it).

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
            except StagingError as error:
                problems.append(f'{scene}: {error}')
    return problems


def dump(chain_id, apk, out=sys.stdout):
    """The chain's scenes as the build walks them: each quest (title, giver's request, what the game made you build or do
    first), each scene's automatic place and track, its numbered lines (indented inside `if` arms)."""
    import hss
    game = hss.Game.open(apk)
    # (the automatic choices, with the file's prologue so its lines get numbers too)
    prologue = {'prologue': load(chain_id).get('prologue', [])} if load(chain_id).get('prologue') else {}
    project, info = hss.translate(game, chain_id, art=False, staging=prologue, keep_episode=True)
    episode = info['episode']
    for scene, auto in episode.scene_auto.items():
        if auto['quest'] == 'prologue':
            out.write(f"\n### {scene}  (prologue)\n")
            for s, n, depth, who, text in episode.line_log:
                if s == scene:
                    out.write(f"{n if n is not None else '':>4} {'  ' * depth}{(who + ': ') if who else ''}{text}\n")
    for quest in episode.quests:
        reqs = hss.requirements(quest)
        out.write(f"\n## Quest {quest.get('id')}: {quest.get('title')}\n")
        if quest.get('quote'):
            out.write(f"   request: {hss.request_text(quest.get('quote'))}\n")
        for r in reqs:
            out.write('   needs: ' + ', '.join(f'{k}={v}' for k, v in r.items() if v not in (None, '', 0)) + '\n')
        for scene, auto in episode.scene_auto.items():
            if auto['quest'] != quest.get('id'):
                continue
            out.write(f"\n### {scene}  (auto: {auto['place']} [{auto['how']}], {auto['track']})\n")
            for s, n, depth, who, text in episode.line_log:
                if s == scene:
                    out.write(f"{n if n is not None else '':>4} {'  ' * depth}{(who + ': ') if who else ''}{text}\n")


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'dump':
        apk = sys.argv[sys.argv.index('--apk') + 1]
        sys.stdout.reconfigure(encoding='utf-8')
        dump(sys.argv[2], apk)
    else:
        raise SystemExit(__doc__)
