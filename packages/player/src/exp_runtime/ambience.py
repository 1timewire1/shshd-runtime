"""shshd-runtime: an add-on's scene ambience (owner, 2026-11-26; CUSTOM_ADDONS_PLAN.md, B2 Music).

An add-on's manifest may give its backdrops loops (`ambience`, addon_features: the AMBIENCE_LOOPS table, per pack):
while a story frame shows one of them, its loop plays under the music, at its share of Sound's volume. A game's scenes
may have background sound of their own (User Test's: a room's hum, a street) that CoD's engine has no channel for: its
sounds play once (service 79) and only its music loops.

- **Which loop:** the backdrop the frame draws (`Desktop._ambience_wanted`): the story's current background, when the
  frame is showing it. A title card's picture, a mini-game's screen or black has none.
- **Changes** fade: the playing loop out over FADE_MS, then the next in over FADE_MS; the same loop on the next
  backdrop plays on. It fades out too with Sound off or at 0, while the pause menu is open, the window is inactive or
  the story's panels hold the music, and starts from its beginning when it comes back.
- **Decoding** (owner, 2026-12-02): SDL_mixer decodes a loop holding the audio device's lock, so the music stops while
  it does (a thread doesn't help: the story's frame asks the music's state each frame and waits too). A 72 s loop took
  the g54 a second. Decoded loops are kept for the backdrops that come back, up to KEEP_BYTES, and an add-on may name
  loops to decode ahead (`ambience.preload`, AMBIENCE_PRELOAD): the player does as a cutscene's first frame loads,
  while the music is held anyway (Desktop._warm_story).
- **One channel:** desktop and Android reserve the mixer's channel 0 for it, so effects never take it; the iOS host
  plays it as an effect track whose loop count is set to repeat (`music_loops`). A host that stopped it (leaving an
  episode, an app sent to the background) has it started again, faded in.

Nothing is saved: the backdrop is (the engine's panel), and the loop follows it after a load, Undo or Skip Ahead.
"""
from io import BytesIO
import logging

from . import graphics as pygame

FADE_MS = 800
SETTLE_MS = 1000                # a loop just started counts as playing this long (the iOS host reports a frame late)
CHANNEL = 0                     # desktop / Android: the channel kept for it (set_reserved)
KEEP_BYTES = 24 * 1024 * 1024   # decoded loops kept (their PCM, estimated from their length): a 72 s loop is ~12.7 MB


def _decoded_bytes(sound, mixer):
    """A decoded loop's size, estimated (its length at the mixer's rate, 16-bit), or 0 if the mixer can't say."""
    try:
        frequency, _, channels = mixer.get_init()
        return int(sound.get_length() * frequency * channels * 2)
    except Exception:
        return 0


class Ambience:
    def __init__(self):
        self.loop = None            # the loop resource playing or fading (None: none)
        self.share = 1.0            # its manifest volume
        self.sound = None
        self.channel = None
        self.level = 0.0            # the fade, 0-1
        self.volume = None          # the channel volume last set
        self.at = None              # the last update's time (ms)
        self.started = None         # when the channel was started (ms)
        self.reserved = False
        self.failed = set()         # loops that could not be played (tried once, not every frame)
        self.kept = {}              # loop -> its decoded Sound, the most recently used last (KEEP_BYTES)

    @property
    def playing(self):
        """The loop resource sounding now (fading included), or None."""
        return self.loop if self.channel is not None else None

    def update(self, now, wanted, volume, opener):
        """One frame: `wanted` the (loop, share) the frame's backdrop gives or None, `volume` Sound's (0 when off or
        held), `opener(loop)` its bytes."""
        step = 0.0 if self.at is None else max(0, now - self.at) / FADE_MS
        self.at = now
        loop, share = wanted if wanted is not None and wanted[0] not in self.failed else (None, 0.0)
        if loop != self.loop:
            if self.channel is not None and self.level > 0:
                self.level = max(0.0, self.level - step)        # the old one fades out first
                if self.level > 0:
                    self._set_volume(volume)
                    return
            self._stop()
            self.loop, self.share, self.level = loop, share, 0.0
        self.share = share
        if self.loop is None:
            return
        audible = volume > 0
        stopped = self.channel is not None and now - self.started >= SETTLE_MS and not self._busy()
        if audible and (self.channel is None or stopped):
            if not self._start(opener):                 # (a host that stopped it: started again, faded in)
                return
            self.started, self.level, step = now, 0.0, 0.0      # (silent on its first frame)
        self.level = min(1.0, self.level + step) if audible else max(0.0, self.level - step)
        if self.level <= 0 and not audible:
            self._stop()
            return
        self._set_volume(volume)

    def stop(self):
        self._stop()
        self.loop, self.level, self.at = None, 0.0, None

    # --------------------------------------------------------------------------------------------- the host's mixer

    def _start(self, opener):
        try:
            if self.sound is None:
                self.sound = self._decoded(self.loop, opener)
            self.channel = self._play_looping(self.sound)
            self.volume = 0.0                       # (it starts silent)
        except Exception as error:      # (a missing or undecodable loop, or no mixer: the story goes on without it)
            logging.warning('Ambience %s cannot be played: %s', self.loop, error)
            self.failed.add(self.loop)
            self.loop, self.sound, self.channel = None, None, None
            return False
        if self.channel is None:
            self.sound = None
            return False
        return True

    def preload(self, loops, opener):
        """Decode `loops` now, kept for when their backdrops show (an add-on's `ambience.preload`). One that can't be
        read or decoded is left to fail where it plays."""
        for loop in loops:
            if loop not in self.kept and loop not in self.failed:
                try:
                    self._decoded(loop, opener)
                except Exception as error:
                    logging.warning('Ambience %s not decoded ahead: %s', loop, error)

    def _decoded(self, loop, opener):
        """The loop's Sound: kept, or decoded now (and kept)."""
        if loop in self.kept:
            self.kept[loop] = self.kept.pop(loop)               # (the most recent last)
            return self.kept[loop]
        return self._keep(loop, pygame.mixer.Sound(file=BytesIO(opener(loop))))

    def _keep(self, loop, sound):
        self.kept[loop] = sound
        mixer = pygame.mixer
        sizes = {key: _decoded_bytes(kept, mixer) for key, kept in self.kept.items()}
        while len(self.kept) > 1 and sum(sizes.values()) > KEEP_BYTES:
            oldest = next(iter(self.kept))
            del self.kept[oldest], sizes[oldest]
        return sound

    def _play_looping(self, sound):
        mixer = pygame.mixer
        if hasattr(mixer, 'set_reserved'):
            if not self.reserved:
                mixer.set_reserved(CHANNEL + 1)
                self.reserved = True
            channel = mixer.Channel(CHANNEL)
            channel.set_volume(0.0)
            channel.play(sound, loops=-1)
            return channel
        sound.set_volume(0.0)           # (the iOS host's effect track starts at its sound's volume)
        channel = sound.play()          # ...then told to repeat
        if channel is not None:
            channel.set_loops(-1)
        return channel

    def _busy(self):
        try:
            return bool(self.channel.get_busy())
        except Exception:
            return False

    def _set_volume(self, volume):
        if self.channel is None:
            return
        value = round(self.level * self.share * volume, 3)
        if value != self.volume:                    # (the iOS host is sent each change: not every frame)
            self.volume = value
            try:
                self.channel.set_volume(value)
            except Exception as error:
                logging.debug('Ambience volume failed: %s', error)

    def _stop(self):
        if self.channel is not None:
            try:
                self.channel.stop()
            except Exception as error:
                logging.debug('Ambience cannot stop: %s', error)
        self.channel, self.sound, self.volume = None, None, None
