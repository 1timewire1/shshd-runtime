"""shshd-runtime: Story UI's other game's own look (owner, 2026-12-09; CROSS_GAME_SKINS_PLAN.md S3).

SHS and Cause of Death are one dialogue engine drawn two ways: the renderers and the dialogue layout ask whether the game
is Cause of Death (`game_id(resources) == 'cod'`) and read the game's own interface resources (its layout bank, resource
14; its interface packs through `read_ui`; its fonts). Story UI's "Cause of Death" choice in SHS (the value 'cod', listed
after the other game's skins) draws SHS's stories that way: their content (scripts, backgrounds, portraits, text) stays
SHS's, while the interface the renderers ask for is Cause of Death's, read from its library.

Cause of Death's "Surviving High School" choice (the value 'shs', S4) is the same switch the other way, offered only where
the SHS library holds SHS HD's iPad bundle (owner: HD only). SHS HD colours a speaker by type (1 blue, 2 pink, 3 gray) and
Cause of Death gives everyone the same one, so that look takes each speaker's type from a key instead (`speaker_type`,
`look_line`): Cause of Death's own (cod/speaker_types.py, picture fingerprints and names) and each add-on's
(its resource SPEAKER_TYPES, 26949: Claire Hart's from tools/translate/ch_speaker_key.py) and the story's own episode's
(episode_speakers, its resource 10: a Creator episode's, with its characters by number; GENDER_KEY_PLAN.md G1). A picture no key holds is
gray; a named line without a portrait whose name no key holds keeps SHS's own yellow named-line box.

`LookResources` is that pair: an episode's (or the main menu's) resources whose interface reads go to the other game's
library, opened read only (`look_library`: never activated, never writing its content checks). `look_resources` gives it
where the choice and the other library are there, and the resources themselves otherwise.
"""
import logging

from .games import GAMES

# A game's Story UI values that draw it in another game's look: the other game's key (S3: SHS in Cause of Death's).
LOOKS = {'shs': ('cod',), 'cod': ('shs',)}
LOOK_NAMES = {'cod': 'Cause of Death', 'shs': 'Surviving High School'}
# A look's speaker types (entity property 651) as it draws them: Cause of Death has one, normal (1), and its rose set (2)
# shows wrong in its frame (found in the first Claire Hart translation), so SHS's pink speakers take its normal one
# (owner's override, CROSS_GAME_SKINS_PLAN.md S3). Blue and gray are Cause of Death's normal and gray already.
LOOK_THEMES = {'cod': {2: 1}}


def look_theme(resources, theme):
    """A speaker type as `resources`' look draws it (LOOK_THEMES): itself outside a look."""
    return (getattr(resources, 'look_themes', None) or {}).get(theme, theme)


def look_details(resources, details):
    """A line's details with its speaker types as `resources`' look draws them; the details themselves outside one."""
    themes = getattr(resources, 'look_themes', None)
    if not themes or not any(details.get(key) in themes for key in ('theme', 'emphasis_theme')):
        return details
    return dict(details, theme=themes.get(details.get('theme'), details.get('theme')),
                emphasis_theme=themes.get(details.get('emphasis_theme'), details.get('emphasis_theme')))


def _library(resources):
    return getattr(resources, 'library', resources)


def look_choice(library):
    """The game whose look `library`'s Story UI choice asks for ('cod'), or None."""
    value = getattr(library, 'ch_dialogue', None)
    return value if value in LOOKS.get(getattr(library, 'game_id', None), ()) else None


def offered_looks(library):
    """The looks Story UI offers in `library`'s game: those whose game's library the app found (its `neighbours`);
    SHS's only with SHS HD's bundle there (decision 5: HD only)."""
    games = {getattr(reader, 'game_id', None) for reader in getattr(library, 'neighbours', ()) or ()
             if getattr(reader, 'game_id', None) != 'shs' or getattr(reader, 'has_hd_ipa', False)}
    return [game for game in LOOKS.get(getattr(library, 'game_id', None), ()) if game in games]


def look_library(library):
    """The other game's library for `library`'s chosen look, opened read only and kept while the choice stays; None
    without the choice or that library."""
    game = look_choice(library)
    if game is None:
        return None
    kept = library.__dict__.get('_look_library')
    if kept is not None and kept[0] == game:
        return kept[1]
    reader = next((r for r in getattr(library, 'neighbours', ()) or () if getattr(r, 'game_id', None) == game), None)
    other = None
    if reader is not None:
        from .addon_features import _active
        from .content import ContentError, ContentLibrary
        before = _active.get(game)
        try:
            # (read only: remember_checks stays off, so nothing is written in its folder)
            other = ContentLibrary(reader.directory)
        except (ContentError, OSError) as error:
            logging.warning('Story UI: the %s library could not be read: %s', GAMES[game].TITLE, error)
            other = None
        finally:
            # Its add-ons stay out of the tables (this library's game is the open one): as registered before.
            if before is not None:
                _active[game] = before
            else:
                _active.pop(game, None)
    library.__dict__['_look_library'] = (game, other)
    return other


def look_resources(resources):
    """`resources` in its library's chosen look (LookResources, kept on them), or `resources` itself."""
    library = _library(resources)
    other = look_library(library) if library is not None else None
    if other is None:
        return resources
    kept = resources.__dict__.get('_look') if hasattr(resources, '__dict__') else None
    if kept is None or kept[0] is not other:
        kept = (other, LookResources(resources, other))
        if hasattr(resources, '__dict__'):
            resources.__dict__['_look'] = kept
    return kept[1]


class LookLibrary:
    """A library in another game's look: that game's identity, interface and faces; everything else this library's."""

    _OTHER = frozenset({'game_id', 'kind', 'profile', 'game_title', 'read_ui_resource', 'read_ui_asset', 'hd_asset',
                        'hd_raw_resource', 'cod_hd_common', 'android_asset', 'package', 'asset_root', 'fonts_directory',
                        'base_members', 'read_asset', 'music_members',    # (read_asset: its faces, CoD's name font 291)
                        'hd_ipa', 'shs_hd_art', 'shs_hd_resource', 'shs_hd_members'})  # (its HD art source: vector faces)

    def __init__(self, content, other):
        self.__dict__['_content'], self.__dict__['_other'] = content, other

    @property
    def look_content(self):
        """The library whose stories these are."""
        return self._content

    def __getattr__(self, name):
        return getattr(self._other if name in self._OTHER else self._content, name)

    def __setattr__(self, name, value):
        setattr(self._content, name, value)


class LookResources:
    """An episode's resources (or a bare library) drawn in another game's look: its interface (read_ui, the layout bank,
    interface packs, faces) from `other`, its content from `content`."""

    def __init__(self, content, other):
        self.__dict__.update(_content=content, _other=other, library=LookLibrary(_library(content), other),
                             look_themes=LOOK_THEMES.get(getattr(other, 'game_id', None), {}))

    @property
    def look_content(self):
        return self._content

    def __getattr__(self, name):
        return getattr(self._content, name)

    def read_ui_resource(self, role):
        return self._other.read_ui_resource(role)

    def hd_asset(self, resource_id):
        return self._other.hd_asset(resource_id)

    def android_asset(self, resource_id):
        """An interface pack the other game's (its numbered UI members), any other asset (a portrait) the story's."""
        if resource_id in UI_PACKS or resource_id in self.look_icons():
            return self._other.android_asset(resource_id)
        return self._content.android_asset(resource_id)

    def read_asset(self, resource_id):
        """The story's pictures, but the look's own relationship icons (`look_icons`)."""
        if resource_id in self.look_icons():
            return self._other.read_asset(resource_id)
        return self._content.read_asset(resource_id)

    def look_icons(self):
        """SHS HD's relationship icons, rings and falls (3010-3018), which SHS HD's look draws for any story's heart, skull
        and smile (relationships.HD_ICONS; 2026-12-10: a Cause of Death story's showed 'Image 3012 could not be
        displayed'). Only in SHS's look: Cause of Death's own draw the story's icons as ever."""
        kept = self.__dict__.get('_icon_ids')
        if kept is None:
            game = GAMES.get(getattr(self._other, 'game_id', None))
            kept = frozenset()
            if getattr(self._other, 'game_id', None) == 'shs' and game is not None:
                kept = frozenset(game.RELATIONSHIP_ASSETS) | frozenset(game.RELATIONSHIP_FLASH.values()) \
                    | frozenset(game.RELATIONSHIP_LOSS.values())
            self.__dict__['_icon_ids'] = kept
        return kept

    def dialogue_skin(self):
        return None                                 # (the look stands in for a skin)

    def dialogue_layout(self):
        kept = self.__dict__.get('_layout')
        if kept is None:
            from .dialogue import DialogueLayout
            kept = self.__dict__['_layout'] = DialogueLayout(self)
        return kept


# ---------------------------------------------------------------- speaker types (S4)

def speaker_key(resources):
    """(faces, names, characters) for a look that colours speakers by type over a game that has none (SHS HD's over Cause
    of Death's), or None: {picture fingerprint: type}, {speaker name: type, 0 for SHS's yellow named-line box} and
    {script character number: type}. Cause of Death's own, merged with each add-on's key (`addon_speaker_types`) and then
    the story's own episode's (`episode_speaker_types`): the later wins, the episode being the most particular. Only an
    episode's key has characters (an add-on's numbers would mean nothing in another story). Kept on the look."""
    if getattr(resources, 'look_content', None) is None:
        return None
    kept = resources.__dict__.get('_speaker_key')
    if kept is not None:
        return kept[0]
    key = None
    other, content = getattr(resources.library, 'game_id', None), getattr(resources.look_content, 'library', None)
    if other == 'shs' and getattr(content, 'game_id', getattr(resources.look_content, 'game_id', None)) == 'cod':
        faces, names, characters = {}, {}, {}
        table = getattr(GAMES.get('cod'), 'speaker_types', None)
        if table is not None:
            table = table()
            faces.update(table.FACES)
            names.update(table.NAMES)
        for extra_faces, extra_names in addon_speaker_types(resources.look_content):
            faces.update(extra_faces)
            names.update(extra_names)
        own = episode_speaker_types(resources.look_content)
        if own is not None:
            faces.update(own[0])
            names.update(own[1])
            characters.update(own[2])
        key = (faces, names, characters)
    resources.__dict__['_speaker_key'] = (key,)
    return key


SPEAKER_TYPES = 26949               # an add-on's speaker key, JSON (free in every add-on, checked 2026-12-10)


def addon_speaker_types(content):
    """Each add-on of `content`'s library that carries a speaker key (SPEAKER_TYPES, JSON: {"version": 1, "faces":
    {fingerprint: type}, "names": {name: type}}): ({fingerprint: type}, {name: type}). An add-on (or a revision of one)
    without it adds nothing, so its speakers are gray (owner, 2026-12-10). Kept in the add-on, not its manifest: Claire
    Hart's manifests are the profile's (ADDON_MANIFESTS), and a key is the add-on's own data."""
    library = getattr(content, 'library', content)
    out = []
    for record in getattr(library, 'addons', None) or ():
        try:
            data = library.addon_json(record['addon'], SPEAKER_TYPES)
        except Exception as error:          # (a broken key leaves its speakers gray, never the story unplayable)
            logging.warning('Story UI: add-on %s speaker key could not be read: %s', record.get('addon'), error)
            continue
        parsed = parse_speaker_types(data)
        if parsed is not None:
            out.append(parsed)
    return out


def episode_speaker_types(content):
    """(faces, names, characters) of the story's own episode's key (episode_speakers, resource 10 of the episode itself),
    or None. A Creator episode writes it for its own people (GENDER_KEY_PLAN.md G1/G4). A broken key is left out with a
    warning: its speakers stay gray."""
    from .episode_speakers import episode_speakers
    try:
        return episode_speakers(getattr(content, 'archive', None))
    except Exception as error:
        logging.warning('Story UI: the episode\'s speaker key could not be read: %s', error)
        return None


def parse_speaker_types(data):
    """({fingerprint: type}, {name: type}) of an add-on's speaker key, or None if it isn't one; bad entries left out."""
    if not isinstance(data, dict) or data.get('version') != 1:
        return None
    faces, names = data.get('faces') or {}, data.get('names') or {}
    if not isinstance(faces, dict) or not isinstance(names, dict):
        return None
    return ({str(k): v for k, v in faces.items() if v in (1, 2, 3) and type(v) is int},
            {str(k): v for k, v in names.items() if v in (0, 1, 2, 3) and type(v) is int})


def speaker_type(resources, asset_id):
    """The type a look with a speaker key draws the speaker whose picture is `asset_id` in: the key's, 3 (gray) for a
    picture it doesn't hold; None without a key (the line's own type stands)."""
    key = speaker_key(resources)
    if key is None or asset_id is None or asset_id < 0:
        return None
    cache = resources.__dict__.setdefault('_speaker_types', {})
    if asset_id not in cache:
        from .hd_twins import fingerprint
        try:
            cache[asset_id] = key[0].get(fingerprint(resources.raw_asset(asset_id)), 3)
        except Exception:                   # (an unreadable picture: gray, as an unknown one)
            cache[asset_id] = 3
    return cache[asset_id]


def portrait_type(resources, portrait):
    """A shown portrait's type (dialogue_animation.DialoguePortrait) as the look draws it."""
    theme = speaker_type(resources, getattr(portrait, 'asset_id', None))
    return look_theme(resources, portrait.theme) if theme is None else theme


def character_type(resources, engine, character):
    """A character's type as the look draws it (the choice page's): the episode key's for them, else from their first
    picture; their property 651 outside a key."""
    key = speaker_key(resources)
    if key is not None and character in key[2]:
        return key[2][character]
    variants = engine.character_art_variants.get(character, ()) if character is not None and character >= 0 else ()
    theme = speaker_type(resources, variants[0]) if variants and variants[0] > 0 else None
    if theme is None:
        theme = look_theme(resources, engine.numbers.get(engine.number_key(character, 651), 0))
    return theme


def look_line(resources, engine, details, emphasis=None):
    """(details, narration theme) of a dialogue line as a look with a speaker key draws it, or None outside one: a
    speaker's line takes their picture's type; a named line without a portrait the type of its name (1-3; 0 or an
    unknown name: SHS's yellow box, None); the emphasis colour the last coloured speaker's (`emphasis`, kept by the
    caller), else the line's own."""
    key = speaker_key(resources)
    if key is None or details.get('presentation_mode') not in (1, 2, 3):
        return None
    mode = details['presentation_mode']
    narration = None
    if mode == 3:
        # SHS's named line without a portrait is theme -1 (its brown text in the yellow box); Cause of Death's carry
        # its one speaker type, which drew the yellow box's text blue.
        theme = -1
        named = key[1].get((details.get('speaker') or '').strip())
        narration = named if named in (1, 2, 3) else None
    else:
        character = details.get('visible_character_id', -1)
        theme = key[2].get(character)                    # (an episode's own character: theirs, whatever picture shows)
        if theme is None:
            variants = engine.character_art_variants.get(character, ()) if character >= 0 else ()
            expression = details.get('expression') or 0
            asset = variants[expression % len(variants)] if variants else None
            theme = speaker_type(resources, asset)
        if theme is None:
            theme = details.get('theme')
    own = theme if mode != 3 else narration
    emphasis_theme = own if own in (1, 2) else (emphasis or details.get('emphasis_theme'))
    return dict(details, theme=theme, emphasis_theme=emphasis_theme), narration


UI_PACKS = range(14, 298)       # (the numbered interface members both games share: cod/profile.py SHIFTED_UI)
