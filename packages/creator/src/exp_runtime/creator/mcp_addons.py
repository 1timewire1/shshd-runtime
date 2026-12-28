"""shshd-runtime: the Creator's MCP tools for making add-ons (CREATOR_ADDON_MAKER_PLAN.md stage 5; owner, 2026-11-26: the
deferred check and pack tools, and more that help add-on makers). They work on an add-on folder (addon_folder.py) inside
the workspace, as the add-on window does; `project_move_to_addon` moves an episode project's files into one.
"""
from pathlib import Path
from typing import Any, Literal

from .addon_folder import FACES, KINDS, LOOK_BASE, AddonFolder, AddonFolderError
from .model import ProjectError, atomic_write

KIND = Literal['backdrop', 'music', 'sound', 'portrait', 'picture', 'font', 'round', 'file']
PART = Literal['identity', 'tag', 'flag', 'frame_backdrop', 'side_backdrop', 'title_music', 'title_look', 'ambience',
               'slice', 'icon']


def summary(folder, *, problems=True):
    """What an add-on folder holds and declares (and what's wrong with it)."""
    files = {}
    for number, entry in sorted(folder.entries.items()):
        files.setdefault(entry.kind, []).append(dict(number=number, name=entry.name, file=entry.file))
    out = dict(id=folder.addon_id, title=folder.about.get('title'), revision=folder.about.get('revision'),
               game=folder.game, path=str(folder.path), manifest=folder.full_manifest(), files=files,
               looks=[dict(number=LOOK_BASE + 5 * n, name=look['name'], faces=dict(zip(FACES, look['faces'])),
                           speaker_type=folder.look_type(n))
                      for n, look in enumerate(folder.looks)],
               speakers=folder.speakers,
               slices={str(k): v for k, v in sorted(folder.slices.items())}, title_look=folder.title_look, icon=folder.icon,
               skin=bool(folder.skin), rounds=round_summary(folder),
               help=dict(game=folder.game_key, pages=[page['title'] for page in folder.help]))
    if problems:
        out['problems'] = folder.check()
    return out


def round_summary(folder):
    """The rounds made in the folder: rules, scenes (their objects by place) and rounds with their keys."""
    if not folder.rounds:
        return None
    from .addon_rounds import round_key
    record = folder.rounds
    return dict(rules=record['rules'], key_base=record['key_base'],
                scenes={name: dict(base=scene['base'], objects=[dict(index=k, **obj) for k, obj in enumerate(scene['objects'])],
                                   groups=scene.get('groups', []), list_size=scene.get('list_size'),
                                   to_find=scene.get('to_find'))
                        for name, scene in record['scenes'].items()},
                rounds=[dict(index=k, key=round_key(record, k), **entry) for k, entry in enumerate(record['rounds'])])


def register_addon_tools(workspace, read_tool, write_tool, edit_tool):
    def folder_at(addon):
        try:
            return AddonFolder.open(workspace.path(addon))
        except AddonFolderError as error:
            raise ProjectError(str(error)) from error

    def change(addon, action):
        """Run a change on the folder under the workspace's lock; its summary after."""
        with workspace.lock:
            folder = folder_at(addon)
            try:
                result = action(folder)
            except AddonFolderError as error:
                raise ProjectError(str(error)) from error
            out = summary(folder)
            if result is not None:
                out['result'] = result
            return out

    @write_tool(name='addon_create')
    def addon_create(addon: str, id: str, title: str, game: Literal['cod', 'shs']) -> dict:
        """Make a new add-on folder at `addon` (workspace-relative, new or empty): its id (2-24 lower case letters, digits,
        -), title and game. An add-on is a folder of numbered files, addon.json and features.json (docs/ADDONS.md
        "Writing your own"); the addon_* tools fill it, check it and pack it."""
        with workspace.lock:
            try:
                folder = AddonFolder.create(workspace.path(addon), id, title, game)
            except AddonFolderError as error:
                raise ProjectError(str(error)) from error
            return summary(folder)

    @read_tool(name='addon_get')
    def addon_get(addon: str) -> dict:
        """An add-on folder's files by kind (numbers, names), looks, 4:3 slices, title look, icon, its manifest as it will
        be packed, and its problems ([] when it packs). Works on any folder tools/addon_pack.py takes."""
        return summary(folder_at(addon))

    @read_tool(name='addon_check')
    def addon_check(addon: str) -> dict:
        """Check an add-on folder as the packer and the player will: [] when it packs, else what's wrong."""
        return dict(problems=folder_at(addon).check())

    @write_tool(name='addon_add_files')
    def addon_add_files(addon: str, kind: KIND, sources: list[str], names: list[str] | None = None,
                        number: int | None = None) -> dict:
        """Put workspace files into the add-on as `kind`: backdrop (scenes, PNG/JPEG), portrait (faces for looks), picture
        (anything else drawn: a logo, an icon, UI), music, sound (effects and ambience loops; MP3/WAV/OGG), font (TTF/OTF
        and its licence .txt), or file (kept as it is with its own `number`: a skin, a set of rounds, a spec). Each kind
        takes its own numbers; names default to the file names. Returns the numbers in `result`."""
        if names is not None and len(names) != len(sources):
            raise ProjectError('Give a name for each source, or none')
        if number is not None and len(sources) != 1:
            raise ProjectError('A number places one file')

        def add(folder):
            numbers = []
            for k, source in enumerate(sources):
                path = workspace.path(source)
                numbers.append(folder.add(kind, path.read_bytes(), path.suffix, names[k] if names else path.stem,
                                          number=number))
            return numbers
        return change(addon, add)

    @write_tool(name='addon_change_file')
    def addon_change_file(addon: str, number: int, action: Literal['rename', 'replace', 'remove', 'mirror'],
                          name: str | None = None, source: str | None = None) -> dict:
        """Change one of the add-on's files: rename (name), replace (source: a workspace file of its kind), remove (and
        whatever the add-on said about it: a slice, a loop, a look's face, a setting), or mirror (flip a picture left to
        right: CoD's portraits face left, the player mirrors them on the right)."""
        def apply(folder):
            if action == 'rename':
                if not name:
                    raise ProjectError('rename needs a name')
                folder.rename(number, name)
            elif action == 'replace':
                if not source:
                    raise ProjectError('replace needs a source')
                path = workspace.path(source)
                folder.replace(number, path.read_bytes(), path.suffix)
            elif action == 'remove':
                folder.remove(number)
            else:
                folder.mirror(number)
        return change(addon, apply)

    @write_tool(name='addon_set')
    def addon_set(addon: str, part: PART, value: Any = None) -> dict:
        """Set what the add-on declares (null `value` takes it away):
        identity {title?, revision?, pack?}; tag {code (2-8 capitals/digits), badge?, colour? [r,g,b], category?};
        flag {name: primary|narration_portraits|story_photo|case_titles, on}; frame_backdrop, side_backdrop (a backdrop or
        picture number: behind the frame, a Backdrop setting choice); title_music (a music number); title_look
        {background, logo?, centre? [x,y] in 768x1024, scale?}; ambience {backdrop, sound (null: none), share 0-1 of the
        Sound volume}; slice {backdrop, centre (x in its pixels; null: none)}: its 4:3 part for 4:3 Layout; icon {picture,
        smooth?}: the picker icon."""
        def apply(folder):
            v = value if isinstance(value, dict) else {}
            if part == 'identity':
                folder.set_identity(title=v.get('title'), revision=v.get('revision'), pack=v.get('pack'))
            elif part == 'tag':
                folder.set_tag(v.get('code') if value else None, badge=v.get('badge'), colour=v.get('colour'),
                               category=v.get('category'))
            elif part == 'flag':
                folder.set_flag(v.get('name'), bool(v.get('on')))
            elif part in ('frame_backdrop', 'side_backdrop', 'title_music'):
                {'frame_backdrop': folder.set_frame_backdrop, 'side_backdrop': folder.set_side_backdrop,
                 'title_music': folder.set_title_music}[part](value)
            elif part == 'title_look':
                folder.set_title_look(v.get('background') if value else None, v.get('logo'),
                                      centre=v.get('centre', (384, 300)), scale=v.get('scale', 1.0))
            elif part == 'ambience':
                folder.set_ambience(v.get('backdrop'), v.get('sound'), v.get('share', 0.5))
            elif part == 'slice':
                folder.set_slice(v.get('backdrop'), v.get('centre'))
            elif part == 'icon':
                folder.set_icon(v.get('picture') if value else None, v.get('smooth', True))
        return change(addon, apply)

    @write_tool(name='addon_look')
    def addon_look(addon: str, action: Literal['add', 'set', 'remove'], name: str | None = None,
                   faces: list[int] | None = None, index: int | None = None) -> dict:
        """A character's look: five portrait numbers, Normal, Angry, Happy, Sad, Surprised (faces may repeat). add (name,
        faces) returns its look number (30000 + 5 n), which an episode sets as a character's portrait; set (index, name?,
        faces?); remove (index: later looks' numbers move down one)."""
        def apply(folder):
            if action == 'add':
                if not name or not faces:
                    raise ProjectError('add needs a name and five faces')
                return folder.add_look(name, faces)
            if index is None or not 0 <= index < len(folder.looks):
                raise ProjectError(f'index is 0 to {len(folder.looks) - 1}')
            if action == 'set':
                folder.set_look(index, name=name, faces=faces)
            else:
                folder.remove_look(index)
        return change(addon, apply)

    @write_tool(name='addon_speaker')
    def addon_speaker(addon: str, type: Literal['blue', 'pink', 'gray', 'person'] | None = None,
                      look: int | None = None, picture: int | None = None, name: str | None = None) -> dict:
        """Who someone is, for Story UI's Surviving High School look over Cause of Death, which colours each speaker blue,
        pink or gray (docs/ADDONS.md "Speaker types"): give one of `look` (its index), `picture` (a portrait not in a
        look) or `name` (a speaker of named lines without a portrait; 'person' keeps SHS's yellow box, 'gray' is for a
        thing such as a phone). type None clears it; anyone not set is gray. The packer makes the add-on's speaker key
        (resource 26949) from these. Only Cause of Death add-ons need it."""
        def apply(folder):
            folder.set_speaker_type(type, look=look, picture=picture, name=name)
        return change(addon, apply)

    @write_tool(name='addon_round')
    def addon_round(addon: str, action: Literal['add_scene', 'add_objects', 'set_object', 'remove_object', 'group',
                                                  'ungroup', 'set_scene', 'remove_scene', 'add_round', 'set_round',
                                                  'remove_round', 'set_rules'],
                    scene: str | None = None, name: str | None = None, source: str | None = None,
                    sources: list[str] | None = None, index: int | None = None, at: list[int] | None = None,
                    members: list[int] | None = None, list_picture: int | None = None, title: str | None = None,
                    always: list[int] | None = None, spotlight: bool | None = None,
                    rules: dict | None = None) -> dict:
        """Hidden-object rounds from layered pictures (on Secret in the Shadows' round screen, or the add-on's own HUD
        files). add_scene (name, source: the scene WITHOUT its objects); add_objects (scene, sources: transparent PNGs,
        at? [x, y] for one); set_object (scene, index, name?, at?, list_picture: a picture listed instead of the name, -1
        none); remove_object (scene, index); group (scene, name, members: indexes counted together); ungroup (scene,
        index); set_scene (scene, rules {list_size?, to_find?, rename?}); remove_scene; add_round (scene, title, always:
        indexes always listed, spotlight) returns its key, which an episode's Hidden-object round names behind a Real
        minigames? node for an add-on's rounds; set_round (index, title?, always?, spotlight?); remove_round (index);
        set_rules (rules {list_size, to_find, scoring, powerups: sequel|hint, hint_refill_s, spam, key_base})."""
        def apply(folder):
            if action == 'add_scene':
                path = workspace.path(source or '')
                return folder.add_scene(name or path.stem, path.read_bytes(), path.suffix)
            if action == 'add_objects':
                placed = []
                for item in sources or []:
                    path = workspace.path(item)
                    placed.append(folder.add_object(scene, path.read_bytes(), path.suffix, path.stem,
                                                    at=at if at and len(sources) == 1 else None))
                return placed
            if action == 'set_object':
                folder.set_object(scene, index, name=name, at=at,
                                  list_picture=False if list_picture is None else (None if list_picture < 0 else list_picture))
            elif action == 'remove_object':
                folder.remove_object(scene, index)
            elif action == 'group':
                folder.group_objects(scene, name or 'Group', members or [])
            elif action == 'ungroup':
                folder.ungroup(scene, index)
            elif action == 'set_scene':
                r = rules or {}
                folder.set_scene(scene, list_size=r.get('list_size', False), to_find=r.get('to_find', False),
                                 rename=r.get('rename'))
            elif action == 'remove_scene':
                folder.remove_scene(scene)
            elif action == 'add_round':
                return folder.add_round(scene, title or scene, always or [], bool(spotlight))
            elif action == 'set_round':
                changes = {k: v for k, v in (('title', title), ('always', always), ('spotlight', spotlight))
                           if v is not None}
                folder.set_round(index, **changes)
            elif action == 'remove_round':
                folder.remove_round(index)
            else:
                folder.start_rounds()
                folder.set_rules(**(rules or {}))
        return change(addon, apply)

    @write_tool(name='addon_skin')
    def addon_skin(addon: str, action: Literal['start', 'get', 'set', 'font_prefix', 'remove'],
                   colours: dict | None = None, spec: dict | None = None, prefix: str | None = None) -> dict:
        """The add-on's Story UI skin (docs/ADDONS.md "Skins"): start (colours? {box, border, accent, text: [r, g, b]})
        draws plain pieces as pictures to replace and a spec over them on CoD's own faces; get returns the spec (`result`);
        set (spec: the whole spec, as get gave it, edited: pieces are picture numbers; font_names are CoD's
        ArialRoundedMTBold / ArialMT / TrebuchetMS_Bold / TrebuchetMS_Italic at 11, 14, 15, 16, 20, 22, 28 or 30, or the
        font prefix and a size for the skin's own fonts); font_prefix (prefix, or null: the add-on's id); remove (its
        pictures stay). The summary's problems say what the skin lacks."""
        def apply(folder):
            if action == 'start':
                c = colours or {}
                defaults = dict(box=(246, 240, 226), border=(70, 52, 36), accent=(94, 140, 60), text=(40, 32, 24))
                return folder.new_skin(*(tuple(c.get(k, v)) for k, v in defaults.items()))
            if action == 'get':
                return folder.skin
            if action == 'set':
                folder.set_skin(spec)
            elif action == 'font_prefix':
                folder.set_font_prefix(prefix)
            else:
                folder.set_skin(None)
        return change(addon, apply)

    @write_tool(name='addon_help')
    def addon_help(addon: str, action: Literal['get', 'starter', 'add', 'set', 'move', 'remove', 'preview'],
                   index: int | None = None, title: str | None = None, body: str | None = None, to: int | None = None,
                   input: Literal['touch', 'mouse', 'controller'] = 'touch') -> dict:
        """The add-on game's Help pages, shown in its Help & About before this player's own page (docs/ADDONS.md "Help").
        Bodies are plain text, blank lines between paragraphs; `~game~` is the game's title; what the player does goes in
        braces so it reads right on each input: {tap}, {Tap}, {pick}, {Pick}, {touch}, {pause}, {Pause} (tap / click /
        press A...), or three forms {Touch the screen|Click|Press A}. A page titled About gets this player's notice and
        versions after it. get returns the pages (`result`); starter adds the usual drafts (How to Play, Rounds when it
        has rounds, Controls, About) to edit; add (title, body?, index?: where); set (index, title? body?); move (index,
        to); remove (index); preview (index, input) returns the page as that input reads it. Help shows only in an add-on
        game of its own (a picker icon and a Title Screen Look)."""
        def apply(folder):
            if action == 'get':
                return folder.help
            if action == 'starter':
                return folder.starter_help()
            if action == 'add':
                return folder.add_help_page(title or 'New page', body or '', index)
            if action == 'set':
                folder.set_help_page(index, title=title, body=body)
            elif action == 'move':
                folder.move_help_page(index, to if to is not None else 0)
            elif action == 'remove':
                folder.remove_help_page(index)
            else:
                from exp_runtime import addon_help as help_text
                page = folder.help[folder._help_index(index)]
                game = folder.about.get('title') or 'This game'
                return dict(title=page['title'], body=help_text.fill(page['body'].replace('~game~', game), input),
                            not_read=help_text.unknown_tokens(page['body']))
        return change(addon, apply)

    @read_tool(name='addon_preview_file')
    def addon_preview_file(addon: str, number: int, size: int = 256) -> dict:
        """See an add-on picture (a thumbnail, 32-1024), with its 4:3 slice if it has one; a sound or other file is
        described."""
        from .media import inspect_asset, thumbnail
        from .mcp_results import media_result
        folder = folder_at(addon)
        try:
            data = folder.read(number)
        except AddonFolderError as error:
            raise ProjectError(str(error)) from error
        info = inspect_asset(data)
        if info.get('type') != 'image':
            return dict(number=number, name=folder.entries[number].name, **info)
        png, metadata = thumbnail(data, size=size)
        if number in folder.slices:
            metadata['slice_centre'] = folder.slices[number]
        return media_result(png, 'image/png', dict(number=number, name=folder.entries[number].name, **metadata))

    @write_tool(name='addon_pack')
    def addon_pack(addon: str, out: str, replace_revision: str | None = None) -> dict:
        """Pack the add-on into `out` (a workspace .exp), checked as the player will check it. Replacing an EXP requires its
        current SHA-256, as project_export_exp does."""
        folder = folder_at(addon)
        destination = workspace.path(out, '.exp')
        if destination.exists() and workspace.revision(destination) != replace_revision:
            raise ProjectError('EXP exists; provide its current SHA-256 as replace_revision to replace it')
        try:
            data, manifest, numbers = folder.pack()
        except ValueError as error:
            raise ProjectError(str(error)) from error
        atomic_write(destination, data)
        return dict(out=str(destination), bytes=len(data), revision=workspace.revision(destination), resources=len(numbers),
                    declares=[key for key in (manifest or {}) if key not in ('version', 'game', 'pack')])

    @write_tool(name='addon_install')
    def addon_install(addon: str, library: str) -> dict:
        """Pack the add-on and import it into a workspace player library (as the player imports one: a rebuild at the same
        revision replaces it), so episodes there can use it and a preview has it. Writes no EXP in the workspace."""
        import tempfile
        folder = folder_at(addon)
        try:
            with tempfile.TemporaryDirectory(prefix='shshd-addon-') as temporary:
                folder.install(workspace.path(library), Path(temporary, f'{folder.addon_id}.exp'))
        except ValueError as error:
            raise ProjectError(str(error)) from error
        return dict(installed=folder.addon_id, library=library, revision=folder.about.get('revision'))

    @edit_tool(name='project_move_to_addon')
    def project_move_to_addon(path: str, revision: str, addon: str, ids: list[int] | None = None) -> dict:
        """Move the episode project's embedded pictures and sounds (all, or those numbered in `ids`) into an add-on folder of
        its game; the project then takes them from the add-on by reference and declares it. A file keeps its number
        unless the add-on holds another there, when its references follow it to a free one. A character's own five-face
        set becomes a look in the add-on (`looks`), the character taking it; cutscene specs stay (`kept` says why).
        Install the add-on in the project's library to preview."""
        from .move_to_addon import move_to_addon
        folder = folder_at(addon)
        report = {}

        def apply(project):
            report.update(move_to_addon(project, folder, set(ids) if ids else None))
        result = workspace.edit(path, revision, apply)
        result['moved'] = [dict(was=old, now=new, kind=kind) for old, new, kind in report['moved']]
        result['kept'] = [dict(number=number, why=why) for number, why in report['kept']]
        result['looks'] = [dict(character=name, look=number, faces=faces) for name, number, faces in report['looks']]
        result['bytes_moved'] = report['bytes']
        return result
