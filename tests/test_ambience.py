"""shshd-runtime: an add-on's scene ambience (ambience.py; the manifest's `ambience`, addon_features)."""
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

from exp_runtime import addon_features as features
from exp_runtime import ambience as amb
from exp_runtime.platforms import drawing

LOOPS = {'26010': [26901, 0.5], '26011': [26901, 1], '26012': [26902, 0.25]}
MANIFEST = dict(version=1, game='cod', pack=31950, ambience=dict(loops=LOOPS))


class FakeChannel:
    def __init__(self):
        self.sound, self.loops, self.volume, self.busy, self.plays = None, None, None, False, 0

    def play(self, sound, loops=0):
        self.sound, self.loops, self.busy = sound, loops, True
        self.plays += 1

    def set_volume(self, volume):
        self.volume = volume

    def get_busy(self):
        return self.busy

    def stop(self):
        self.busy = False


class FakeMixer:
    def __init__(self):
        self.reserved, self.channel = 0, FakeChannel()

    def set_reserved(self, count):
        self.reserved = count

    def Channel(self, index):
        assert index == 0 and self.reserved >= 1
        return self.channel

    def Sound(self, *, file):
        return SimpleNamespace(data=file.read())


class ManifestTests(unittest.TestCase):
    def test_backdrops_are_given_loops_and_volumes(self):
        manifest = features.parse(json.dumps(MANIFEST).encode(), 'cod')
        self.assertEqual(features.contributions('ust', manifest)['AMBIENCE_LOOPS'],
                         {31950: ('ust', {26010: (26901, 0.5), 26011: (26901, 1.0), 26012: (26902, 0.25)})})
        for bad in ({}, {'loops': {}}, {'loops': {'bg': [26901, 1]}}, {'loops': {'26010': [26901, 2]}},
                    {'loops': {'26010': [70000, 1]}}, {'loops': {'26010': 26901}}, {'loops': {'70000': [26901, 1]}}):
            with self.subTest(bad=bad), self.assertRaises(features.ManifestError):
                features.parse(json.dumps(dict(MANIFEST, ambience=bad)).encode(), 'cod')
        with self.assertRaises(features.ManifestError):                     # (a per-pack declaration: it needs one)
            features.parse(json.dumps(dict(version=1, game='cod', ambience=dict(loops=LOOPS))).encode(), 'cod')

    def test_loops_may_be_named_to_decode_ahead(self):
        manifest = features.parse(json.dumps(dict(MANIFEST, ambience=dict(loops=LOOPS, preload=[26902]))).encode(), 'cod')
        self.assertEqual(features.contributions('ust', manifest)['AMBIENCE_PRELOAD'], {31950: ('ust', (26902,))})
        self.assertNotIn('AMBIENCE_PRELOAD', features.contributions('ust', features.parse(json.dumps(MANIFEST).encode(), 'cod')))
        for bad in ([26999], 26902, ['26902'], [26901] * 9):
            with self.subTest(bad=bad), self.assertRaises(features.ManifestError):
                features.parse(json.dumps(dict(MANIFEST, ambience=dict(loops=LOOPS, preload=bad))).encode(), 'cod')

    def test_the_packer_wants_each_loop_in_the_add_on(self):
        from exp_runtime import addon_pack
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / 'addon.json').write_text(json.dumps(dict(id='made', title='Made', revision=1)))
            (folder / 'features.json').write_text(json.dumps(MANIFEST))
            (folder / '26901 street.mp3').write_bytes(b'authored loop')
            with self.assertRaisesRegex(addon_pack.PackError, 'ambience.loops.26012'):
                addon_pack.pack(folder)
            (folder / '26902 hum.mp3').write_bytes(b'authored loop')
            addon_pack.pack(folder)


class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.mixer = FakeMixer()
        patcher = patch.object(amb, 'pygame', SimpleNamespace(mixer=self.mixer))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.opened = []
        self.ambience = amb.Ambience()

    def opener(self, loop):
        self.opened.append(loop)
        return b'loop %d' % loop

    def run_to(self, now, wanted, volume=0.8):
        self.ambience.update(now, wanted, volume, self.opener)

    def test_a_loop_fades_in_on_the_reserved_channel(self):
        self.run_to(0, (26901, 0.5))
        channel = self.mixer.channel
        self.assertEqual((self.mixer.reserved, channel.loops, channel.volume), (1, -1, 0.0))
        self.run_to(amb.FADE_MS // 2, (26901, 0.5))
        self.assertAlmostEqual(channel.volume, 0.5 * 0.5 * 0.8)
        self.run_to(amb.FADE_MS * 2, (26901, 0.5))
        self.assertAlmostEqual(channel.volume, 0.5 * 0.8)
        self.assertEqual(self.ambience.playing, 26901)

    def test_the_same_loop_plays_on_and_another_fades_out_first(self):
        self.run_to(0, (26901, 0.5))
        self.run_to(2000, (26901, 0.5))
        self.run_to(2100, (26901, 1.0))                     # the next backdrop, the same loop at its own share
        self.assertEqual((self.mixer.channel.plays, self.opened), (1, [26901]))
        self.assertAlmostEqual(self.mixer.channel.volume, 0.8)
        self.run_to(2100 + amb.FADE_MS // 2, (26902, 0.25))
        self.assertTrue(self.mixer.channel.busy)            # still the old one, fading
        self.assertAlmostEqual(self.mixer.channel.volume, 0.5 * 0.8)
        self.run_to(2100 + amb.FADE_MS * 2, (26902, 0.25))  # faded out, so the next one starts silent
        self.assertEqual((self.opened, self.mixer.channel.plays, self.mixer.channel.volume), ([26901, 26902], 2, 0.0))
        self.run_to(2100 + amb.FADE_MS * 4, (26902, 0.25))
        self.assertAlmostEqual(self.mixer.channel.volume, 0.25 * 0.8)

    def test_no_backdrop_loop_or_no_volume_fades_it_out_and_stops_it(self):
        for silence in ((None, 0.8), ((26901, 0.5), 0.0)):
            with self.subTest(silence=silence):
                self.ambience = amb.Ambience()
                self.run_to(0, (26901, 0.5))
                self.run_to(2000, (26901, 0.5))
                self.run_to(2000 + amb.FADE_MS // 2, *silence)
                self.assertTrue(self.mixer.channel.busy)
                self.run_to(2000 + amb.FADE_MS * 2, *silence)
                self.assertFalse(self.mixer.channel.busy)
                self.assertIsNone(self.ambience.playing)
        self.run_to(9000, (26901, 0.5))                      # Sound back on: from its beginning, faded in
        self.assertEqual((self.mixer.channel.busy, self.mixer.channel.volume), (True, 0.0))

    def test_a_loop_the_host_stopped_starts_again_faded_in(self):
        self.run_to(0, (26901, 0.5))
        self.run_to(2000, (26901, 0.5))
        self.mixer.channel.busy = False                     # leaving the episode, an app sent to the background
        self.run_to(2100, (26901, 0.5))
        self.assertEqual((self.mixer.channel.plays, self.mixer.channel.volume), (2, 0.0))
        self.assertEqual(self.opened, [26901])              # (its sound kept)

    def test_just_started_counts_as_playing_while_the_host_catches_up(self):
        self.run_to(0, (26901, 0.5))
        self.mixer.channel.busy = False
        self.run_to(amb.SETTLE_MS - 100, (26901, 0.5))
        self.assertEqual(self.mixer.channel.plays, 1)

    def test_a_loop_comes_back_without_being_read_again(self):
        """Owner, 2026-12-02: a decoded loop is kept for a backdrop that comes back (the g54 took a second over a
        72 s one), up to KEEP_BYTES."""
        self.run_to(0, (26901, 0.5))
        self.run_to(2000, (26902, 0.5))
        self.run_to(2000 + amb.FADE_MS * 2, (26902, 0.5))
        self.run_to(6000, (26901, 0.5))
        self.run_to(6000 + amb.FADE_MS * 2, (26901, 0.5))
        self.assertEqual((self.opened, self.ambience.playing), ([26901, 26902], 26901))
        with patch.object(amb, '_decoded_bytes', return_value=amb.KEEP_BYTES // 2 + 1):
            self.run_to(9000, (26903, 0.5))
            self.run_to(9000 + amb.FADE_MS * 2, (26903, 0.5))
        self.assertEqual(list(self.ambience.kept), [26903])        # (the older ones let go past the cap)

    def test_a_preloaded_loop_plays_without_being_read_again(self):
        self.ambience.preload([26902, 26903], self.opener)
        self.assertEqual(self.opened, [26902, 26903])
        self.run_to(0, (26902, 0.5))
        self.assertEqual((self.opened, self.ambience.playing), ([26902, 26903], 26902))
        with self.assertLogs(level='WARNING'):
            self.ambience.preload([26904], lambda loop: (_ for _ in ()).throw(KeyError(loop)))

    def test_a_loop_that_cannot_be_read_is_tried_once(self):
        def broken(loop):
            raise KeyError(loop)
        with self.assertLogs(level='WARNING'):
            self.ambience.update(0, (26901, 0.5), 0.8, broken)
        self.ambience.update(100, (26901, 0.5), 0.8, broken)        # (no second warning: assertLogs would fail)
        self.assertIsNone(self.ambience.playing)


class HostTests(unittest.TestCase):
    def test_the_ios_host_plays_it_as_an_effect_track_set_to_repeat(self):
        mixer = drawing.Mixer()
        with patch.object(amb, 'pygame', SimpleNamespace(mixer=mixer)):
            ambience = amb.Ambience()
            ambience.update(0, (26901, 0.5), 0.8, lambda loop: b'authored loop')
            kinds = [(c['kind'], c.get('volume', c.get('loops'))) for c in mixer.commands]
            self.assertEqual(kinds, [('sound_data', None), ('music_load', None), ('music_volume', 0.0),
                                     ('music_play', 0), ('music_loops', -1)])
            track = mixer.commands[1]['track']
            mixer.commands.clear()
            ambience.update(400, (26901, 0.5), 0.8, lambda loop: b'authored loop')
            ambience.update(400, (26901, 0.5), 0.8, lambda loop: b'authored loop')     # (unchanged: nothing sent)
            self.assertEqual(mixer.commands, [dict(kind='music_volume', track=track, volume=0.2)])
            mixer.stop()                                    # the host's focus loss
            mixer.commands.clear()
            ambience.update(400 + amb.SETTLE_MS, (26901, 0.5), 0.8, lambda loop: b'authored loop')
            self.assertIn(('music_loops', -1), [(c['kind'], c.get('loops')) for c in mixer.commands])

    def test_the_real_mixer_loops_it_and_effects_leave_its_channel_alone(self):
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        pygame.mixer.init(frequency=8000, size=-16, channels=1, buffer=128)
        self.addCleanup(pygame.mixer.quit)
        sample = BytesIO()
        with wave.open(sample, 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(b'\0\1' * 800)               # 100 ms, wholly authored
        ambience = amb.Ambience()
        ambience.update(0, (26901, 0.5), 0.8, lambda loop: sample.getvalue())
        pygame.time.wait(300)
        channel = pygame.mixer.Channel(0)
        self.assertTrue(channel.get_busy())                  # past its length: looping
        self.assertIs(channel.get_sound(), ambience.sound)
        effects = [pygame.mixer.Sound(file=BytesIO(sample.getvalue())) for _ in range(pygame.mixer.get_num_channels())]
        for effect in effects:
            effect.play()
        self.assertIs(channel.get_sound(), ambience.sound)  # (channel 0 is reserved)
        pygame.mixer.stop()
        ambience.update(amb.SETTLE_MS, (26901, 0.5), 0.8, lambda loop: sample.getvalue())
        self.assertTrue(pygame.mixer.Channel(0).get_busy())


class DesktopTests(unittest.TestCase):
    """Which loop the frame asks for (Desktop._sync_ambience)."""

    def setUp(self):
        from exp_runtime.desktop import Desktop
        self.sync = Desktop._sync_ambience
        backdrop, card = object(), object()
        self.backdrop, self.card = backdrop, card
        self.ui = SimpleNamespace(
            session=SimpleNamespace(engine=SimpleNamespace(panel=SimpleNamespace(background_id=26010)),
                                    resources=SimpleNamespace(library=SimpleNamespace(
                                        addon_resource=Mock(return_value=b'authored loop')))),
            images={26010: backdrop, 30001: card}, pending_background=backdrop, active=True, menu_open=False,
            sound_enabled=True, sound_volume=0.6, ambience=Mock(loop=None),
            _panels_hold_music=lambda: False, _cutscene_waiting=lambda: False)
        patcher = patch('exp_runtime.desktop.pack_setting', return_value=('ust', {26010: (26901, 0.5)}))
        self.pack_setting = patcher.start()
        self.addCleanup(patcher.stop)

    def asked(self):
        self.sync(self.ui)
        now, wanted, volume, opener = self.ui.ambience.update.call_args.args
        return wanted, volume, opener

    def test_a_cutscenes_first_frame_decodes_the_add_ons_preload(self):
        """Owner, 2026-12-02: a 72 s loop stopped the g54's music a second as it decoded; named in
        `ambience.preload`, it decodes while a cutscene's first frame loads, its music held anyway."""
        from exp_runtime.desktop import Desktop
        self.ui.audio, self.ui._story_warm = True, False
        with patch('exp_runtime.desktop.pack_setting', return_value=('ust', (26901,))) as setting:
            Desktop._warm_story(self.ui)
            Desktop._warm_story(self.ui)                    # (once a view)
        self.assertEqual(setting.call_args.args[1], 'AMBIENCE_PRELOAD')
        loops, opener = self.ui.ambience.preload.call_args.args
        self.assertEqual((loops, opener(26901), self.ui.ambience.preload.call_count), ((26901,), b'authored loop', 1))

    def test_the_shown_backdrops_loop_at_sounds_volume(self):
        wanted, volume, opener = self.asked()
        self.assertEqual((wanted, volume), ((26901, 0.5), 0.6))
        self.assertEqual(opener(26901), b'authored loop')
        self.ui.session.resources.library.addon_resource.assert_called_with('ust', 26901)

    def test_a_title_card_or_another_picture_has_none(self):
        self.ui.pending_background = self.card
        self.assertIsNone(self.asked()[0])
        self.ui.pending_background = None
        self.assertIsNone(self.asked()[0])

    def test_sound_off_the_pause_menu_and_an_inactive_window_silence_it(self):
        for change in (dict(sound_enabled=False), dict(menu_open=True), dict(active=False),
                       dict(_panels_hold_music=lambda: True)):
            with self.subTest(change=change):
                saved = {key: getattr(self.ui, key) for key in change}
                vars(self.ui).update(change)
                self.assertEqual(self.asked()[1], 0.0)
                vars(self.ui).update(saved)

    def test_an_episode_without_loops_leaves_the_channel_alone(self):
        self.pack_setting.return_value = None
        self.sync(self.ui)
        self.ui.ambience.update.assert_not_called()
        self.ui.ambience.loop = 26901                       # ...unless one is still playing: it fades out
        self.assertIsNone(self.asked()[0])


class FrameTests(unittest.TestCase):
    def test_a_real_dialogue_frame_draws_the_backdrops_own_picture(self):
        """The check above on a real frame: when the audio is synced, the frame's background is the picture the
        player keeps for the panel's background (so a slice or a DSi screen, swapped in later, doesn't hide it)."""
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.desktop import Desktop
        from test_background import story
        self.addCleanup(pygame.quit)
        session = story('cod')
        surface = pygame.Surface((64, 64))
        stream = BytesIO()
        pygame.image.save(surface, stream, 'x.png')
        picture = stream.getvalue()
        session.resources.read_asset = lambda resource: picture if resource == 42 else b''
        with tempfile.TemporaryDirectory() as temporary:
            session.resources.library.directory = Path(temporary)
            ui = Desktop(session, audio=False)
            session.engine.panel.background_id = 42
            seen = []
            ui._sync_audio = lambda: seen.append((session.pending.name, ui.pending_background is not None
                                                  and ui.images.get(42) is ui.pending_background))
            ui.render()
            self.assertEqual(seen, [('dialogue', True)])


class FocusTests(unittest.TestCase):
    def test_losing_focus_stops_it_at_once(self):
        """Owner, 2026-12-01: in Android's app switcher the ambience played on (its fade-out needs frames, which stop
        there) while the music paused; it stops with the focus and fades back in on return."""
        from exp_runtime.desktop import Desktop
        ui = SimpleNamespace(active=True, ambience=Mock(), _sync_music=Mock(), cancel_pointer=Mock(),
                             _sync_text_input=Mock())
        Desktop._focus_changed(ui, False)
        self.assertFalse(ui.active)
        ui.ambience.stop.assert_called_once()
        Desktop._focus_changed(ui, True)
        self.assertTrue(ui.active)
        ui.ambience.stop.assert_called_once()                 # (not again: the frame starts it, faded in)


if __name__ == '__main__':
    unittest.main()
