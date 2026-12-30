"""Build the SD Portraits add-on (`shssd`): the standard originals of the HD portraits an install shows, which its own
files do not hold, from the player's own standard episodes.

    python tools/build_sd_addon.py --source LIBRARY [--source LIBRARY ...] --install INSTALL [--install ...] \
        --scene-source DIR [--scene-source DIR ...] --out DIR

SD Portraits (Options > Extras, owner 2026-11-25) draws every portrait in its standard original, or only the
redesigned ones. A standard episode keeps its own; an HD episode needs the original from somewhere, and the shipped
twin map (`shs/hd_twin_map.py`: SD_OF, SD_OF_EPISODE) names which. The app finds each in the library's standard
episodes or in this add-on (`hd_twins.build_from_map`, the SD Portraits store).

INSTALL is what a player installs: a zip (the tester bulk zip), a folder or an `.exp`. Every HD portrait its EXP
files hold is looked up in the map; when none of that portrait's originals is in INSTALL either, the first is added,
found in the SOURCE libraries (which must hold the standard episodes: a reference library). An HD episode whose story
shows a different look of the original (SD_OF_EPISODE's strict entries) gets that one, and (revision 3) Restore SD
Scenes' standard pictures (story_corrections.SD_SCENES) come where INSTALL lacks them. The shared bank needs nothing:
the APK holds Android's portraits, drawn by id.

Revision 4 (2026-12-16) adds the scenes the HD release cut (story_corrections.CUT_SCENES): each HD script rebuilt with
the standard release's lines, and the sounds those scenes play that the HD episode lacks. `--scene-source DIR` names
folders holding the standard and HD episodes (found by their scripts' fingerprints); `--previous ADDON` carries an
earlier revision's pictures over instead of gathering them again:

    python tools/build_sd_addon.py --previous OLD.exp --scene-source DIR [--scene-source DIR ...] --out DIR

Writes DIR/SD_Addon_SD_Portraits.exp; import it as any add-on (docs/ADDONS.md). No picture or line comes from the project.
"""
import argparse
import hashlib
from dataclasses import replace
from pathlib import Path
import struct
import zipfile

import _checkout  # noqa: F401  (this checkout's packages: first)
from exp_runtime.addons import RESOURCE as ADDON_RECORD, provides_bytes
from exp_runtime.content import ContentLibrary
from exp_runtime.exp import ExpArchive, Metadata, encode_exp
from exp_runtime.hd_twins import LOCAL_ART, SD_ADDON, fingerprint

TITLE = 'SD Portraits'
REVISION = 4                # 2 (2026-11-25): the standard pictures SD Background Tints are fitted from; 3 (2026-12-16):
                            # those Restore SD Scenes draws (story_corrections.SD_SCENES); 4 (2026-12-16): the scenes HD
                            # cut (story_corrections.CUT_SCENES), so Restore SD Scenes is offered (SD_SCENES_REVISION)
PACK_ID = 32100             # its metadata's pack: it has no episodes (past Novel Extended's 32000)
FIRST = 26000
NAME = 'SD_Addon_SD_Portraits.exp'


def install_files(paths):
    """(record id: the sha256, fingerprints of its local resources) of every EXP in the install."""
    def exps():
        for path in paths:
            path = Path(path)
            if path.is_dir():
                for member in sorted(path.rglob('*.exp')):
                    yield member.read_bytes()
            elif path.suffix.lower() == '.zip':
                with zipfile.ZipFile(path) as archive:
                    for member in archive.namelist():
                        if member.lower().endswith('.exp'):
                            yield archive.read(member)
            else:
                yield path.read_bytes()
    for data in exps():
        try:
            archive = ExpArchive(data)
        except Exception:
            continue
        keys = set()
        for resource_id in archive.entries:
            if resource_id >= LOCAL_ART:
                try:
                    keys.add(fingerprint(archive.read(resource_id)))
                except Exception:
                    continue
        yield hashlib.sha256(data).hexdigest(), keys


def needed(twin_map, files):
    """The originals the add-on must carry for an install whose EXP files are `files` [(record id, fingerprints)]."""
    held = set().union(*(keys for _, keys in files)) if files else set()
    need = []
    for hd, candidates in sorted(twin_map.SD_OF.items()):
        if hd in held and not any(key in held for key in candidates):
            need.append(candidates[0])
    for record, keys in files:
        for hd, (key, strict) in sorted(twin_map.SD_OF_EPISODE.get(record, {}).items()):
            if strict and hd in keys and key not in held:
                need.append(key)
        # SD Background Tints (revision 2): the standard pictures an HD episode's tinted scenes are fitted from.
        for _, standard in sorted(getattr(twin_map, 'TINTS_OF_EPISODE', {}).get(record, {}).items()):
            if standard not in held:
                need.append(standard)
    # Restore SD Scenes (revision 3): the standard pictures HD episodes' restored scenes draw (The Storm's rain, its
    # fortress, Thanksgiving Surprise's dining room...), where the install's files lack them. Those with an HD version come
    # too: the twin store has that only where the player holds the HD episode it is in.
    from exp_runtime.story_corrections import sd_scene_pictures
    need.extend(key for key in sorted(sd_scene_pictures()) if key not in held)
    return list(dict.fromkeys(need))


def find(libraries, wanted):
    """{fingerprint: bytes} from the libraries' standard episodes (and any other)."""
    found = {}
    for library in libraries:
        for record in sorted(library.episodes, key=lambda r: r.get('variant') != 'standard'):
            if len(found) == len(wanted):
                return found
            try:
                archive = library.open_episode(record['id']).archive
            except Exception:
                continue
            for resource_id in archive.entries:
                if resource_id < LOCAL_ART:
                    continue
                try:
                    data = archive.read(resource_id)
                except Exception:
                    continue
                key = fingerprint(data)
                if key in wanted and key not in found:
                    found[key] = data
    return found


# -- Revision 4: the scenes HD cut (story_corrections.CUT_SCENES)

PUSH, JUMP = 0x1A, 0x29
LINE_SERVICES = (13, 65)


def scene_files(folders):
    """{script fingerprint: (archive, resource)} of every KiWi script in the folders' EXP files."""
    found = {}
    for folder in folders:
        for path in sorted(Path(folder).rglob('*.exp')):
            try:
                archive = ExpArchive(path.read_bytes())
            except Exception:
                continue
            for resource_id in archive.entries:
                if 25000 <= resource_id < 26000:
                    data = archive.read(resource_id)
                    if data[:4] == b'kiwi':
                        found.setdefault(fingerprint(data), (archive, resource_id))
    return found


def renumbering(episode, standard, hd):
    """{standard resource: HD resource} for a standard episode's own pictures and sounds: the HD episode's twin of each
    (the shipped map's TWINS), else the HD picture Restore SD Scenes draws it in place of (SD_SCENES), else the number
    CUT_SCENE_RESOURCES gives the add-on's copy."""
    from exp_runtime.shs.hd_twin_map import TWINS
    from exp_runtime.story_corrections import CUT_SCENE_RESOURCES, SD_SCENES
    held = {fingerprint(hd.read(r)): r for r in hd.entries if r >= LOCAL_ART}
    shown_for = {target: r for r, (_, (kind, target)) in SD_SCENES.get(episode, {}).items() if kind == 'sd'}
    carried = {key: number for number, key in CUT_SCENE_RESOURCES.get(episode, {}).items()}
    numbers = {}
    for resource_id in sorted(r for r in standard.entries if r >= LOCAL_ART):
        key = fingerprint(standard.read(resource_id))
        twin = TWINS.get(key)
        number = held.get(twin[0]) if twin else None
        number = number if number is not None else shown_for.get(key, carried.get(key))
        if number is None:
            raise SystemExit(f'{episode}: no HD resource for the standard {resource_id} ({key})')
        numbers[resource_id] = number
    return numbers


def text_at(program, address):
    """The NUL-terminated Latin-1 text at a data address (main words, then the gap, then the extra words)."""
    words = list(program.main_words) + [0] * program.gap_count + list(program.extra_words)
    data = struct.pack(f'>{len(words)}H', *words)
    end = data.index(b'\0', address * 2)
    return data[address * 2:end].decode('latin-1')


def with_texts(program, texts):
    """(program with `texts` appended to its extra words, their addresses)."""
    extra, addresses = list(program.extra_words), []
    for text in texts:
        addresses.append(len(program.main_words) + program.gap_count + len(extra))
        data = text.encode('latin-1') + b'\0'
        data += b'\0' * (len(data) % 2)
        extra.extend(struct.unpack(f'>{len(data) // 2}H', data))
    return replace(program, extra_words=tuple(extra)), addresses


def line_texts(program, start, end):
    """{pc: text} of the line text pushes among instructions [start, end): each line service's first argument."""
    instructions, found = program.instructions, {}
    for instruction in instructions[start:end]:
        if instruction.opcode != 0x1F or (instruction.operand >> 8) not in LINE_SERVICES:
            continue
        wanted, pc = instruction.operand & 0xFF, instruction.pc
        while wanted > 0:
            pc -= 1
            wanted -= 2 if instructions[pc].opcode == 0x1B else 1
        if instructions[pc].opcode != PUSH or pc < start:
            raise SystemExit(f'no text push before the line at {instruction.pc}')
        found[pc] = text_at(program, instructions[pc].operand)
    return found


def restored_script(episode, entry, sources):
    """The rebuilt script's bytes for a CUT_SCENES entry."""
    from exp_runtime.decode.bytecode import BytecodeInstruction, decode_program
    sd_archive, sd_id = sources[entry['sd']]
    hd_archive, hd_id = sources[entry['hd']]
    sd_program, hd_program = decode_program(sd_archive.read(sd_id)), decode_program(hd_archive.read(hd_id))
    if 'from' in entry:
        numbers = renumbering(episode, sd_archive, hd_archive)
        instructions = [replace(i, operand=numbers.get(i.operand, i.operand)) if i.opcode == PUSH else i
                        for i in sd_program.instructions]
        same = [(i.opcode, i.operand) for i in instructions[:entry['from']]]
        if same != [(i.opcode, i.operand) for i in hd_program.instructions[:entry['from']]]:
            raise SystemExit(f'{episode}: the standard script, renumbered, is not the HD one before {entry["from"]}')
        return replace(sd_program, instructions=tuple(instructions)).to_bytes()
    at, start, end = entry['insert']
    texts = line_texts(sd_program, start, end)
    pc_text = entry.get('text')
    if pc_text:
        texts[('text',)] = text_at(sd_program, sd_program.instructions[pc_text[1]].operand)
    program, addresses = with_texts(hd_program, list(texts.values()))
    placed = dict(zip(texts, addresses))
    instructions = list(program.instructions)
    if any(i.branch_target() == at for i in instructions):
        raise SystemExit(f'{episode}: something jumps to {at}')
    if pc_text:
        instructions[pc_text[0]] = replace(instructions[pc_text[0]], operand=placed[('text',)])
    tail = len(instructions)
    block = [(i.opcode, placed.get(i.pc, i.operand)) for i in sd_program.instructions[start:end]]
    block += [(instructions[at].opcode, instructions[at].operand), (JUMP, at + 1)]
    instructions[at] = replace(instructions[at], opcode=JUMP, operand=tail)
    for index, (opcode, operand) in enumerate(block):
        instructions.append(BytecodeInstruction(tail + index, 0, opcode, operand))
    if any(i.branch_target() is not None and i.opcode != JUMP and not 0 <= i.branch_target() < len(instructions)
           for i in instructions):
        raise SystemExit(f'{episode}: a branch leaves the script')
    return replace(program, instructions=tuple(instructions)).to_bytes()


def cut_scenes(folders):
    """[(the rebuilt scripts' and the carried resources' bytes)] for every CUT_SCENES entry, with each rebuilt
    script's fingerprint checked against the table's."""
    from exp_runtime.story_corrections import CUT_SCENE_RESOURCES, CUT_SCENES
    sources = scene_files(folders)
    made = []
    for episode, scripts in sorted(CUT_SCENES.items()):
        for script, entry in sorted(scripts.items()):
            for side in ('sd', 'hd'):
                if entry[side] not in sources:
                    raise SystemExit(f'{episode} {script}: no {side.upper()} script {entry[side]} in the scene sources')
            data = restored_script(episode, entry, sources)
            key = fingerprint(data)
            print(f'  {episode} {script}: rebuilt {key}' + ('' if key == entry['restored'] else
                                                              f' (the table has {entry["restored"]})'))
            made.append(data)
        for number, key in sorted(CUT_SCENE_RESOURCES.get(episode, {}).items()):
            archive = next((a for a, _ in sources.values() if any(
                fingerprint(a.read(r)) == key for r in a.entries if r >= LOCAL_ART)), None)
            if archive is None:
                raise SystemExit(f'{episode}: no resource {key} in the scene sources')
            made.append(next(archive.read(r) for r in archive.entries
                             if r >= LOCAL_ART and fingerprint(archive.read(r)) == key))
    return made


def build(pictures):
    """The add-on's bytes: the originals at 26000 on (their order is the add-on's own; the app finds them by content)."""
    resources = {FIRST + index: data for index, data in enumerate(pictures)}
    resources[ADDON_RECORD] = provides_bytes(SD_ADDON, TITLE, REVISION)
    resources[1] = Metadata(PACK_ID, 0, (TITLE + ' (addon)',) * 5).to_bytes()
    return encode_exp(resources)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', type=Path, action='append')
    parser.add_argument('--install', type=Path, action='append')
    parser.add_argument('--previous', type=Path, help='an earlier revision whose pictures to carry over')
    parser.add_argument('--scene-source', type=Path, action='append', required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--allow-missing', action='store_true', help='build without the originals no source holds')
    args = parser.parse_args()
    scenes = cut_scenes(args.scene_source)
    if args.previous:
        previous = ExpArchive(args.previous.read_bytes())
        pictures = [previous.read(r) for r in sorted(previous.entries) if r >= FIRST]
        data = build(pictures + scenes)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / NAME).write_bytes(data)
        print(f'{len(pictures)} pictures from {args.previous.name}, {len(scenes)} scene resources '
              f'-> {args.out / NAME} ({len(data) // 1024} KB)')
        return
    if not args.source or not args.install:
        parser.error('--source and --install are needed without --previous')
    from exp_runtime.shs import hd_twin_map
    libraries = [ContentLibrary(path) for path in args.source]
    for library in libraries:
        library.hd_art_mode = 'off'
    files = list(install_files(args.install))
    # The shared bank's portraits are in the APK every install holds: never carried (the app reads them by id).
    bank = set()
    for resource_id in hd_twin_map.BANK_PORTRAITS:
        try:
            bank.add(fingerprint(libraries[0].android_asset(resource_id)))
        except Exception:
            continue
    need = needed(hd_twin_map, [*files, ('apk', bank)])
    found = find(libraries, set(need))
    missing = [key for key in need if key not in found]
    for key in missing:
        print('  not found:', key)
    if missing and not args.allow_missing:                  # (an add-on short of pictures looked like a good build)
        raise SystemExit(f'{len(missing)} of {len(need)} originals not found, nothing written: add their library '
                         '(--source), or --allow-missing')
    data = build([found[key] for key in need if key in found] + scenes)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / NAME).write_bytes(data)
    print(f'{len(files)} install files; {len(need)} originals needed, {len(need) - len(missing)} found '
          f'-> {args.out / NAME} ({len(data) // 1024} KB)')
    for library in libraries:
        library.close()


if __name__ == '__main__':
    main()
