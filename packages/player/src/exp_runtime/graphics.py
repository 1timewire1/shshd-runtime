"""Drawing/platform primitives for the shared presentation code.

Desktop uses pygame directly. A mobile host installs its backend before it
imports the application; menus, panel geometry and event handling stay shared.
"""
import logging

_backend = None
# A host's own vibrator, when its backend has none (Android's, platforms/android.py): called with a duration in ms.
_vibrator = None
# The options' switches and volume sliders a host shows as its own controls over the window, as SHS HD's were
# UIKit's (the iOS host's UISwitches and UISliders): None draws them into the frame (desktop, Android); a list, which
# the host empties before each frame, receives where each is this frame (desktop_pause_hd.place_controls) instead.
native_controls = None
_gamepads = None        # the desktop's connected controllers (gamepad.py): they rumble as the device's vibrator
# A touch screen is the input (the Android and iOS hosts set it): Help says "tap" there (addon_help.fill).
touch_screen = False


def set_vibrator(vibrator):
    """Register the device's vibrator (a callable taking ms), or None; General's Vibration switch shows where one is."""
    global _vibrator
    _vibrator = vibrator


def supports_vibration():
    return (_vibrator is not None or bool(getattr(_backend, 'vibration_available', False))
            or bool(_gamepads and _gamepads.vibration_available))


def vibrate(duration_ms=1000):
    """The device vibrates (service 82 asks Android's vibrator for 1000 ms; the iPhone plays its system alert); on the
    desktop, the connected controllers rumble."""
    if _vibrator is not None:
        _vibrator(duration_ms)
    elif getattr(_backend, 'vibration_available', False):
        _backend.vibrate()
    elif _gamepads and _gamepads.vibration_available:
        _gamepads.vibrate()


def gamepads():
    """The desktop's controllers (gamepad.Gamepads) while its run loop has them, else None."""
    return _gamepads


def controller_connected():
    return bool(_gamepads and _gamepads.connected)


def input_kind():
    """The input Help and prompts name (addon_help: 'touch', 'mouse' or 'controller'; owner, 2026-12-17): a connected
    controller, until something else is used (Gamepads.in_use), else a touch screen's taps, else the mouse."""
    if controller_connected() and getattr(_gamepads, 'in_use', True):
        return 'controller'
    return 'touch' if touch_screen else 'mouse'


def _story_input():
    return input_kind()


from . import addon_help as _addon_help                     # (stories' input words follow it: addon_help.story)
_addon_help.input_source = _story_input


def confirm_label():
    """What the confirm button is marked on the controller in use (gamepad.Gamepads.confirm_label)."""
    return getattr(_gamepads, 'confirm_label', 'A') if _gamepads is not None else 'A'


_addon_help.confirm_source = confirm_label


def vibration_source():
    """What General's Vibration would vibrate: 'device' (a phone's vibrator), 'controller' (only a connected
    controller: Options shows the switch on its Controller page), or None."""
    if _vibrator is not None or getattr(_backend, 'vibration_available', False):
        return 'device'
    return 'controller' if controller_connected() else None


def install_gamepads(gamepads):
    global _gamepads
    previous, _gamepads = _gamepads, gamepads
    return previous


class _MenuMusic:
    """An SDL channel independent of the paused story's streaming music."""
    def __init__(self, mixer):
        self.mixer = mixer
        self.sound = self.channel = None

    def load(self, stream):
        self.sound = self.mixer.Sound(file=stream)

    def play(self):
        self.channel = self.sound.play()
        if self.channel is None:
            raise ValueError('No audio channel is available for menu music')
        self.channel.set_volume(1)

    def stop(self):
        if self.channel is not None:
            self.channel.stop()
        self.sound = self.channel = None

    def pause(self):
        if self.channel is not None:
            self.channel.pause()

    def unpause(self):
        if self.channel is not None:
            self.channel.unpause()

    def get_busy(self):
        return bool(self.channel is not None and self.channel.get_sound() is self.sound and self.channel.get_busy())

    def set_volume(self, volume):
        if self.get_busy():
            self.channel.set_volume(volume)


def create_menu_music():
    mixer = __getattr__('mixer')
    return mixer.menu_music if hasattr(mixer, 'menu_music') else _MenuMusic(mixer)


def play_sound(stream, start_ms=0):
    mixer = __getattr__('mixer')
    if hasattr(mixer, 'play_sound'):
        return mixer.play_sound(stream, start_ms)
    from .platforms.sdl_audio import Sound
    return Sound(stream, start_ms)


def music_position(start_ms=0):
    music = __getattr__('mixer').music
    if hasattr(music, 'position_ms'):
        return music.position_ms()
    from .platforms.sdl_audio import position_ms
    position = position_ms()
    return position if position is not None else start_ms + max(0, music.get_pos())


def set_music_repeat(repeat, *, start_ms=0, paused=False):
    music = __getattr__('mixer').music
    loops = -1 if repeat else 0
    if hasattr(music, 'set_loops'):
        music.set_loops(loops)
    else:
        # SDL2_mixer cannot alter loop count on an active stream. Reuse its
        # decoder at the actual current position; do not reload or rewind.
        position = music_position(start_ms)
        music.play(loops=loops, start=position / 1000)
        if paused:
            pause_music(True)


_pause_told = False


def pause_music(pause):
    """Pause (True) or resume the music stream. pygame's own music pauses through `sdl_audio.pause_music`, which
    releases the interpreter's lock (its `music.pause` could deadlock with a sound effect ending); a host's mixer
    pauses itself."""
    music = __getattr__('mixer').music
    if getattr(music, '__name__', '') == 'pygame.mixer_music':
        from .platforms.sdl_audio import pause_music as native
        try:
            if native(pause):
                return
        except (OSError, AttributeError):
            pass
        global _pause_told
        if not _pause_told:                 # (once: it says why, should this device ever freeze here; audit PLAT-07)
            _pause_told = True
            logging.warning("Music pauses through pygame's own call: SDL_mixer can't be reached directly")
    (music.pause if pause else music.unpause)()


def faded(surface, alpha):
    """The surface to draw for `surface` at opacity `alpha` (0-255; None or 255: opaque). A pygame surface with its
    own per-pixel alpha gets a copy with that channel multiplied: SDL's whole-surface alpha over per-pixel alpha
    drew wrongly on macOS (the image's own transparency was lost while fading: the main menu title's white box and
    the info button's dark square, owner's report, 2026-10-21), and a multiply draws the same everywhere. Other
    surfaces take the whole-surface alpha as before (set in place, as `set_alpha` did). `surface`'s pixels are never
    changed, so a cached surface stays as it was."""
    if alpha is not None and alpha >= 255:
        alpha = None
    # The native backend's surfaces take a whole-surface alpha over their own as the host draws it (the old route).
    # Per-pixel alpha is the pixel format's own alpha channel (pygame-ce also reports SRCALPHA in get_flags once a
    # plain surface has had a whole-surface alpha, so that flag cannot tell them apart).
    get_masks = None if getattr(surface, 'native', False) else getattr(surface, 'get_masks', None)
    per_pixel = get_masks is not None and bool(get_masks()[3])
    if alpha is None and per_pixel:
        return surface              # (set_alpha(None) would also switch off its per-pixel blending)
    if alpha is None:
        # 255 first: pygame-ce's set_alpha(None) can keep the last alpha of a surface faded before. Then None, as a surface left at
        # 255 still blends: that took a full frame's blit from 0.1 ms to 10 on a PC and from about 1 to 34 on a phone.
        surface.set_alpha(255)
        surface.set_alpha(None)
        return surface
    if not per_pixel:
        surface.set_alpha(max(0, round(alpha)))
        return surface
    result = surface.copy()
    result.fill((255, 255, 255, max(0, round(alpha))), special_flags=__getattr__('BLEND_RGBA_MULT'))
    return result


def opaque(surface):
    """`surface` with every pixel's alpha at 255, in place, when its pixel format has an alpha channel. A display that
    has one (macOS) gives `convert()`ed canvases one, and a canvas built there can carry alpha 0 where its colour is
    right; anything later composed on it shows that alpha. Surfaces without per-pixel alpha (and the native
    backend's) are left as they are."""
    get_masks = None if getattr(surface, 'native', False) else getattr(surface, 'get_masks', None)
    if get_masks is not None and get_masks()[3]:
        surface.fill((0, 0, 0, 255), special_flags=__getattr__('BLEND_RGBA_MAX'))
    return surface


def color_matrix(surface, matrix):
    native = getattr(__getattr__('transform'), 'color_matrix', None)
    if native is not None:
        return native(surface, matrix)
    from .color_transform import transform_rgb
    image = __getattr__('image')
    pixels = transform_rgb(image.tobytes(surface, 'RGB'), matrix)
    return image.frombytes(pixels, surface.get_size(), 'RGB')


def project_quad(target, image, points):
    """Project a sprite with the shared scanline rule, batching on native hosts.

    Board-plane quads have horizontal top/bottom edges. Geometry and rounding
    stay here; the platform only draws the resulting textured rows.
    """
    tl, tr, br, bl = points
    top, bottom = round(tl[1]), round(bl[1])
    height = max(1, bottom - top)
    rows = []
    for y in range(height):
        t = (y + .5) / height
        left = tl[0] + (bl[0] - tl[0]) * t
        right = tr[0] + (br[0] - tr[0]) * t
        rows.append((round(left), max(1, round(right - left))))
    batch = getattr(__getattr__('draw'), 'textured_rows', None)
    if batch is not None:
        batch(target, image, top, rows)
        return
    transform = __getattr__('transform')
    source = transform.smoothscale(image, (image.get_width(), height))
    for y, (left, width) in enumerate(rows):
        row = source.subsurface((0, y, source.get_width(), 1))
        target.blit(transform.smoothscale(row, (width, 1)), (left, top + y))


class _Transform:
    """pygame.transform with a safe `smoothscale`. pygame's, enlarging a picture one pixel wide or high, reads the row or
    column after its only one, past the end of its memory: now and then the app closed without a word (the standard name
    entry's 302 x 1 line; found 2026-12-28, pygame-ce 2.5.8). Such a picture is doubled first, which looks the same."""

    def __init__(self, module):
        self._module = module

    def __getattr__(self, name):
        return getattr(self._module, name)

    def smoothscale(self, surface, size, *dest):
        width, height = surface.get_size()
        if width == 1 < size[0] or height == 1 < size[1]:
            surface = self._module.scale(surface, (2 if width == 1 < size[0] else width, 2 if height == 1 < size[1] else height))
        return self._module.smoothscale(surface, size, *dest)


_transform = None


def install(backend):
    """Draw through `backend` (None: pygame). The controls are drawn again until its host asks for its own."""
    global _backend, native_controls
    previous, _backend = _backend, backend
    native_controls = None
    return previous


def native():
    """Whether a host's own backend draws (iOS's), not pygame."""
    return _backend is not None and getattr(_backend, '__name__', None) != 'pygame'   # (the fallback below sets pygame)


def __getattr__(name):
    global _backend
    if _backend is None:
        import pygame
        _backend = pygame
    if name == 'transform' and not native():
        global _transform
        if _transform is None or _transform._module is not _backend.transform:
            _transform = _Transform(_backend.transform)
        return _transform
    return getattr(_backend, name)
