"""shshd-runtime: Story UI's other game's own look (owner, 2026-12-09; CROSS_GAME_SKINS_PLAN.md S3).

SHS and Cause of Death are one dialogue engine drawn two ways: the renderers and the dialogue layout ask whether the game
is Cause of Death (`game_id(resources) == 'cod'`) and read the game's own interface resources (its layout bank, resource
14; its interface packs through `read_ui`; its fonts). Story UI's "Cause of Death" choice in SHS (the value 'cod', listed
after the other game's skins) draws SHS's stories that way: their content (scripts, backgrounds, portraits, text) stays
SHS's, while the interface the renderers ask for is Cause of Death's, read from its library.

`LookResources` is that pair: an episode's (or the main menu's) resources whose interface reads go to the other game's
library, opened read only (`look_library`: never activated, never writing its content checks). `look_resources` gives it
where the choice and the other library are there, and the resources themselves otherwise.
"""
import logging

from .games import GAMES

# A game's Story UI values that draw it in another game's look: the other game's key (S3: SHS in Cause of Death's).
LOOKS = {'shs': ('cod',)}
LOOK_NAMES = {'cod': 'Cause of Death'}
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
    """The looks Story UI offers in `library`'s game: those whose game's library the app found (its `neighbours`)."""
    games = {getattr(reader, 'game_id', None) for reader in getattr(library, 'neighbours', ()) or ()}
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
        if resource_id in UI_PACKS:
            return self._other.android_asset(resource_id)
        return self._content.android_asset(resource_id)

    def dialogue_skin(self):
        return None                                 # (the look stands in for a skin)

    def dialogue_layout(self):
        kept = self.__dict__.get('_layout')
        if kept is None:
            from .dialogue import DialogueLayout
            kept = self.__dict__['_layout'] = DialogueLayout(self)
        return kept


UI_PACKS = range(14, 298)       # (the numbered interface members both games share: cod/profile.py SHIFTED_UI)
