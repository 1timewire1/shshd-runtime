"""Music routing uses native cues without aliasing the resource namespaces."""
import importlib.util
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

from exp_runtime.audio import MusicCue, music_cue
from exp_runtime.content import ContentError
from exp_runtime.runtime import SaveError, Session
from test_runtime import Resources, host_call
from test_vm import program
from scratch_settings import scratch_settings


def silent_wav(seconds, rate=1000):
    out = BytesIO()
    with wave.open(out, 'wb') as clip:
        clip.setnchannels(1); clip.setsampwidth(2); clip.setframerate(rate)
        clip.writeframes(b'\0\0' * round(seconds * rate))
    return out.getvalue()


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class CueFileTests(unittest.TestCase):
    def test_pausing_a_wav_cue_never_hangs_the_player(self):
        # The owner's hang, 2026-11-01: a stream read through Python holds SDL's audio lock waiting for the interpreter,
        # and pygame's `music.pause` waits for that lock holding the interpreter. From memory, this hung every run.
        script = '''
import os, sys, time
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
import pygame
from exp_runtime.music_stream import MusicStream
pygame.mixer.init(22050, -16, 2, 1024)
data = open(sys.argv[1], 'rb').read()
stream = MusicStream()
stream.play(1, 1, lambda music_id: (data, 0), 0)
assert pygame.mixer.music.get_busy()
for _ in range(60):
    end = time.monotonic() + 0.02
    while time.monotonic() < end:
        sum(i * i for i in range(2000))
    stream._pause_stream(True)
    time.sleep(0.002)
    stream._pause_stream(False)
stream.reset()
print('played', flush=True)
os._exit(0)
'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cue.wav'
            path.write_bytes(silent_wav(30, 22050))
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p),
                       TMPDIR=folder, TEMP=folder, TMP=folder)      # its cue files go with this folder
            try:
                result = subprocess.run([sys.executable, '-c', script, str(path)], capture_output=True, text=True,
                                        timeout=30, env=env)
            except subprocess.TimeoutExpired:
                self.fail('music.pause hung')
        self.assertIn('played', result.stdout, result.stderr)

    def test_pausing_while_sounds_end_never_hangs_the_player(self):
        # The owner's g54 froze, 2026-11-17: pygame's `music.pause` waits for SDL's audio lock holding the interpreter,
        # while the audio thread, as a sound effect ends, holds that lock in `endsound_callback` waiting for the
        # interpreter. Through pygame's own call this hung within seconds on the desktop too.
        script = '''
import os, sys, time
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
from exp_runtime.music_stream import MusicStream
pygame.mixer.init(22050, -16, 2, 256)
pygame.mixer.set_num_channels(32)
data = open(sys.argv[1], 'rb').read()
stream = MusicStream()
stream.play(1, 1, lambda music_id: (data, 0), 0)
tiny = pygame.mixer.Sound(buffer=bytes(22050 * 4 * 3 // 1000))
end, pauses = time.monotonic() + 4, 0
while time.monotonic() < end:
    for _ in range(8):
        tiny.play()
    stream._pause_stream(pauses % 2 == 0)
    pauses += 1
stream.reset()
print('played', pauses, flush=True)
os._exit(0)
'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cue.wav'
            path.write_bytes(silent_wav(4000, 22050))
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p),
                       TMPDIR=folder, TEMP=folder, TMP=folder)
            try:
                result = subprocess.run([sys.executable, '-c', script, str(path)], capture_output=True, text=True,
                                        timeout=40, env=env)
            except subprocess.TimeoutExpired:
                self.fail('music.pause hung as a sound ended')
        self.assertIn('played', result.stdout, result.stderr)

    def test_pygames_own_music_pauses_through_sdl_mixer_and_a_hosts_through_its_own_call(self):
        from exp_runtime import graphics
        host = SimpleNamespace(pause=Mock(), unpause=Mock())
        with patch.object(graphics, '__getattr__', lambda name: SimpleNamespace(music=host), create=True), \
                patch('exp_runtime.platforms.sdl_audio.pause_music') as native:
            graphics.pause_music(True)
            graphics.pause_music(False)
        native.assert_not_called()
        host.pause.assert_called_once_with()
        host.unpause.assert_called_once_with()
        pygames = SimpleNamespace(__name__='pygame.mixer_music', pause=Mock(), unpause=Mock())
        with patch.object(graphics, '__getattr__', lambda name: SimpleNamespace(music=pygames), create=True), \
                patch('exp_runtime.platforms.sdl_audio.pause_music', return_value=True) as native:
            graphics.pause_music(True)
        native.assert_called_once_with(True)
        pygames.pause.assert_not_called()

    def test_pygames_stream_takes_a_file_and_a_hosts_mixer_the_bytes(self):
        from exp_runtime.music_stream import CueFiles, cue_source
        import exp_runtime.music_stream as module
        with tempfile.TemporaryDirectory() as folder, patch.object(module, '_cue_files', CueFiles(folder)):
            source = cue_source(SimpleNamespace(__name__='pygame.mixer_music'), b'RIFFcue')
            self.assertEqual(Path(source).read_bytes(), b'RIFFcue')
            self.assertEqual(cue_source(SimpleNamespace(load=None), b'RIFFcue').getvalue(), b'RIFFcue')
            self.assertEqual(cue_source(Mock(), b'RIFFcue').getvalue(), b'RIFFcue')

    def test_a_cue_without_a_file_still_plays_from_memory(self):
        from exp_runtime.music_stream import CueFiles, cue_source
        import exp_runtime.music_stream as module
        with tempfile.TemporaryDirectory() as folder:
            files = CueFiles(Path(folder) / 'missing')
            with patch.object(module, '_cue_files', files):
                source = cue_source(SimpleNamespace(__name__='pygame.mixer_music'), b'RIFFcue')
        self.assertEqual(source.getvalue(), b'RIFFcue')

    def test_cue_files_are_shared_kept_for_an_intro_and_its_loop_and_cleared_after(self):
        from exp_runtime.music_stream import CueFiles
        with tempfile.TemporaryDirectory() as folder:
            files = CueFiles(folder)
            first = files.path(b'first')
            self.assertEqual(files.path(b'first'), first)
            second = files.path(b'second')
            self.assertTrue(Path(first).exists() and Path(second).exists())    # the intro, and its loop
            third = files.path(b'third')
            self.assertFalse(Path(first).exists())
            self.assertEqual(sorted(p.name for p in Path(third).parent.iterdir()),
                             sorted((Path(second).name, Path(third).name)))
            self.assertEqual(files.path(b'first'), first)                      # asked again: written again
            self.assertEqual(Path(first).read_bytes(), b'first')

    def test_a_folder_a_killed_run_left_is_cleared_a_days_later_but_not_a_running_ones(self):
        from exp_runtime.music_stream import CUE_FOLDER_PREFIX, STALE_CUE_FOLDER_S, CueFiles
        with tempfile.TemporaryDirectory() as folder:
            old, new = Path(folder) / (CUE_FOLDER_PREFIX + 'old'), Path(folder) / (CUE_FOLDER_PREFIX + 'new')
            for path in (old, new):
                path.mkdir()
                (path / 'x.cue').write_bytes(b'x')
            when = old.stat().st_mtime - STALE_CUE_FOLDER_S - 60
            os.utime(old, (when, when))
            CueFiles(folder).path(b'cue')
            self.assertFalse(old.exists())
            self.assertTrue((new / 'x.cue').exists())


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class MusicLoopTests(unittest.TestCase):
    def test_an_intro_runs_into_its_loop_and_resumes_in_the_right_one(self):
        # shshd-runtime: a translated pack's intro cue (shs profile TRANSLATED_MUSIC_LOOPS, the X360 Day of Diss's
        # dont_trust_me) plays once with its loop queued to repeat; its position counts on into the loop, and a
        # resume past the intro plays the loop alone from there.
        from exp_runtime.music_stream import MusicStream, audio_length_ms
        intro, loop = silent_wav(2), silent_wav(1)
        self.assertEqual((audio_length_ms(intro), audio_length_ms(loop)), (2000, 1000))
        stream = MusicStream()
        stream.chain = lambda music_id: loop if music_id == 26900 else None
        with patch('pygame.mixer.music') as music:
            stream.play(26900, 1, lambda music_id: (intro, 0), 0)
            self.assertEqual(music.load.call_args.args[0].getvalue(), intro)
            self.assertEqual(music.play.call_args.kwargs, {'loops': 0, 'start': 0})
            self.assertEqual(music.queue.call_args.args[0].getvalue(), loop)
            self.assertEqual(music.queue.call_args.kwargs, {'loops': -1})
            stream.update(3500, enabled=True, menu_open=False, paused=False)       # never "finished": it loops on
            self.assertTrue(stream.loaded)
            self.assertAlmostEqual(stream.position(), 2.5)                         # 1.5 s into the loop
            stream._replay(stream.position(), 3500)
            self.assertEqual(music.load.call_args.args[0].getvalue(), loop)
            self.assertEqual(music.play.call_args.kwargs, {'loops': -1, 'start': .5})
            stream.reset()
            stream.play(8201, 1, lambda music_id: (intro, 0), 0)                   # any other cue: as before
            self.assertEqual(music.play.call_args.kwargs, {'loops': -1, 'start': 0})
            self.assertEqual(music.queue.call_count, 1)

    def test_a_song_asked_for_again_on_repeat_goes_on_and_repeats_where_the_pack_says_so(self):
        # SHS '11's game song: the line before can have the same song on, playing once. It carries on, then loops.
        from exp_runtime.music_stream import MusicStream
        track = silent_wav(2)
        stream = MusicStream()
        with patch('pygame.mixer.music') as music:
            music.get_busy.return_value = True
            stream.play(8201, 0, lambda music_id: (track, 0), 0)
            stream.update(1000, enabled=True, menu_open=False, paused=False)
            music.play.reset_mock()
            stream.play(8201, 1, lambda music_id: (track, 0), 1000, takes_loop=True)
            music.play.assert_not_called()                                         # not started over
            music.get_busy.return_value = False
            with self.assertNoLogs(level='WARNING'):
                stream.update(2500, enabled=True, menu_open=False, paused=False)
            self.assertEqual(music.play.call_args.kwargs, {'loops': -1, 'start': 0})
            self.assertTrue(stream.loaded)

    def test_elsewhere_a_song_asked_for_again_keeps_the_flag_it_started_with_as_playmusic_does(self):
        from exp_runtime.music_stream import MusicStream
        track = silent_wav(2)
        stream = MusicStream()
        with patch('pygame.mixer.music') as music:
            music.get_busy.return_value = True
            stream.play(8201, 0, lambda music_id: (track, 0), 0)
            stream.play(8201, 1, lambda music_id: (track, 0), 1000)
            music.get_busy.return_value = False
            music.play.reset_mock()
            stream.update(2500, enabled=True, menu_open=False, paused=False)
            music.play.assert_not_called()
            self.assertFalse(stream.loaded)

    def test_a_looping_cue_the_mixer_lets_end_starts_again_and_a_single_one_still_ends(self):
        # Android's SDL_mixer played the word grid's 72 s MP3 (8201, `loops=-1`) once and fell silent (the owner's
        # g54, 2026-10-29): a looping cue found stopped is played again from its start, once logged.
        from exp_runtime.music_stream import MusicStream
        track = silent_wav(2)
        stream = MusicStream()
        with patch('pygame.mixer.music') as music:
            music.get_busy.return_value = True
            stream.play(8201, 1, lambda music_id: (track, 0), 0)
            music.play.reset_mock()
            stream.update(1000, enabled=True, menu_open=False, paused=False)
            music.play.assert_not_called()                                         # still playing: left alone
            music.get_busy.return_value = False
            with self.assertLogs(level='WARNING') as logged:
                stream.update(2500, enabled=True, menu_open=False, paused=False)
            self.assertIn('8201 stopped while looping', logged.output[0])
            self.assertEqual(music.play.call_args.kwargs, {'loops': -1, 'start': 0})
            self.assertTrue(stream.loaded)
            self.assertAlmostEqual(stream.position(), 0)
            stream.reset()
            stream.play(8202, 0, lambda music_id: (track, 0), 3000)                # not looping: it ends
            music.play.reset_mock()
            stream.update(5500, enabled=True, menu_open=False, paused=False)
            music.play.assert_not_called()
            self.assertFalse(stream.loaded)


class MusicCueTests(unittest.TestCase):
    def test_stat_notices_use_explicit_script_sounds_and_do_not_invent_a_cue(self):
        from test_runtime import text_words
        for game, cue in (('shs', 8007), ('cod', 8002)):
            for explicit in (False, True):
                with self.subTest(game=game, explicit=explicit):
                    words, refs = text_words('Stat Up', 'Well done.')
                    calls = host_call(79, cue) if explicit else []
                    resources = Resources(program(*calls, *host_call(44, 3017, 1),
                                                  *host_call(88, refs[0]), *host_call(13, refs[1], 0),
                                                  0x33, words=words))
                    resources.library.game_id = game
                    session = Session(resources)
                    self.assertEqual(session.advance().name, 'dialogue')
                    self.assertEqual(session.engine.notice, 'Stat Up')
                    self.assertEqual(session.engine.numbers[3017], 1)
                    self.assertEqual(session.engine.sound_ids, [cue] if explicit else [])
                    self.assertEqual(session.engine.sound_serial, int(explicit))
                    restored = Session.from_snapshot(resources, session.snapshot())
                    restored.tick(500)
                    self.assertEqual(restored.engine.sound_serial, int(explicit))

    def test_choice_click_precedes_all_script_cues_and_timeout_is_silent(self):
        from test_runtime import text_words
        for game, click in (('shs', 8010), ('cod', 8005)):
            with self.subTest(game=game):
                words, refs = text_words('Choose', 'One|Two', 'Prompt', 'Continue')
                resources = Resources(program(*host_call(1, *refs[:3], 1000, 0, -1, -1, 1),
                                              *host_call(79, 28001), *host_call(79, 28002),
                                              *host_call(13, refs[3], 0), 0x33, words=words))
                resources.library.game_id = game
                session = Session(resources); session.advance()
                saved = session.snapshot()
                with self.assertRaises(ValueError):
                    session.answer(2)
                self.assertEqual(session.snapshot(), saved)
                session.tick(250)
                self.assertEqual(session.answer(0).name, 'dialogue')
                self.assertEqual(session.engine.sound_ids, [click, 28001, 28002])
                self.assertEqual(session.engine.sound_serial, 3)
                session.tick(10)
                self.assertEqual(session.engine.sound_ids, [click, 28001, 28002])
                restored = Session.from_snapshot(resources, saved)
                restored.tick(1001)
                self.assertEqual(restored.engine.sound_ids, [28001, 28002])
                self.assertEqual(restored.engine.sound_serial, 2)

    def test_word_choices_use_each_games_native_cues_and_ignore_early_taps(self):
        from test_minigames import word_resources
        # CoD's quiz is the iOS action menu in this fork (cod/profile.py IOS_ACTION_MENU): its answer sounds on the
        # fly-off (test_word_game_hd), not on the tap.
        for game, positive, negative in (('shs', 8001, 8002),):
            with self.subTest(game=game):
                resources = word_resources(); resources.library.game_id = game
                session = Session(resources); session.advance()
                session.answer(0)
                self.assertEqual(session.engine.sound_serial, 0)
                session.tick(400)
                for weight, cue in ((1, positive), (-1, negative)):
                    session.answer(session.engine.word_game.weights.index(weight))
                    self.assertEqual(session.engine.sound_ids, [cue])
                saved = session.snapshot()
                restored = Session.from_snapshot(resources, saved)
                restored.tick(1)
                self.assertEqual(restored.engine.sound_serial, 2)

    def test_native_stop_duration_request_serial_and_save_validation(self):
        for game in ('shs', 'cod'):
            for duration in (-5, -1, 0, 600, 32767):
                with self.subTest(game=game, duration=duration):
                    r = Resources(program(*host_call(80, 8201, 1), *host_call(80, 8201, 1),
                                          *host_call(81, duration), 0x33))
                    r.library.game_id = game
                    session = Session(r); session.advance()
                    engine = session.engine
                    expected = max(0, 1000 if duration == -1 else duration) if game == 'cod' else 0
                    self.assertEqual((engine.music_id, engine.music_serial, engine.music_stop_ms), (-1, 3, expected))
                    self.assertEqual(Session.from_snapshot(r, session.snapshot()).snapshot(), session.snapshot())
                    for field, value in (('music_serial', -1), ('music_stop_ms', -1), ('music_stop_ms', 32768)):
                        state = session.snapshot()
                        state['engine'][field] = value
                        with self.assertRaises(SaveError):
                            Session.from_snapshot(r, state)

    def test_shared_track_cues_and_unmapped_resources(self):
        self.assertEqual(music_cue(8213), MusicCue(8212, 4000))
        self.assertEqual(music_cue(8214), MusicCue(8212, 39200))
        for resource_id in (16, 8002, 8201, 8203, 8222, 8232, 26002, 28202):
            with self.subTest(resource_id=resource_id):
                self.assertEqual(music_cue(resource_id), MusicCue(resource_id, 0))


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class MusicPlaybackTests(unittest.TestCase):
    @unittest.skip("exp-runtime's own desktop audio handoff and saved playheads; this fork's music is music_stream.py's")
    def test_loading_saved_effects_waits_for_menu_without_overwriting_the_save(self):
        from exp_runtime.platforms.drawing import Mixer
        from exp_runtime.music_state import MusicPlayback, SoundPlayback
        ui, resources = self.make_ui(music=8201, repeat=1, game='cod')
        resources.library.kind = 'ipa'
        ui.session.engine.music_playback = MusicPlayback(8201, True, 14987)
        ui.session.engine.sound_playback = [SoundPlayback(28001, 1723)]
        ui.session = Session.from_snapshot(resources, ui.session.snapshot())
        before = ui.session.snapshot()
        mixer = Mixer()
        with patch('pygame.mixer.music', mixer.music), patch('exp_runtime.graphics.play_sound', mixer.play_sound):
            ui.audio_wait = True
            ui._sync_audio(); ui.capture_audio(); ui.tick(999)
            self.assertEqual(ui.session.snapshot(), before)
            self.assertFalse(any(c['kind'] == 'music_play' for c in mixer.commands))
            ui.audio_wait = False
            ui._sync_audio()
            self.assertIn(dict(kind='music_play', start=14.987, loops=-1), mixer.commands)
            self.assertIn(dict(kind='music_play', track='effect:1', start=1.723, loops=0), mixer.commands)

    @unittest.skip("exp-runtime's own desktop audio handoff and saved playheads; this fork's music is music_stream.py's")
    def test_ipa_pause_fades_and_restores_music_and_effects_from_saved_playheads(self):
        from exp_runtime.platforms.drawing import Mixer
        from exp_runtime.music_state import SoundPlayback
        for game in ('shs', 'cod'):
            with self.subTest(game=game):
                ui, resources = self.make_ui(music=8201, repeat=1, game=game)
                resources.library.kind = 'ipa'
                mixer = Mixer()
                with patch('pygame.mixer.music', mixer.music), patch('exp_runtime.graphics.play_sound', mixer.play_sound):
                    ui._sync_audio()
                    ui.session.engine.sound_ids = [8001, 28001]
                    ui.session.engine.sound_serial += 1
                    ui._sync_audio()
                    mixer.positions.update(music=4321, **{'effect:1': 71, 'effect:2': 132})
                    ui.menu_open = True
                    ui._sync_audio()
                    saved = ui.session.snapshot()
                    self.assertEqual(saved['engine']['music_playback']['position_ms'], 4000)
                    self.assertEqual(ui.session.engine.sound_playback, [SoundPlayback(8001, 0), SoundPlayback(28001, 0)])
                    self.assertEqual(Session.from_snapshot(resources, saved).snapshot(), saved)
                    ui.tick(50)
                    self.assertIn(dict(kind='music_volume', volume=.95), mixer.commands)
                    self.assertIn(dict(kind='music_volume', track='effect:1', volume=.5), mixer.commands)
                    ui.tick(50)
                    self.assertFalse(mixer.playing.get('effect:1'))
                    self.assertTrue(mixer.playing['music'])
                    ui.active = False
                    ui._sync_audio(); ui.tick(5000)
                    self.assertEqual(ui.music_fade_ms, 900)
                    ui.active = True
                    ui._sync_audio(); ui.tick(900)
                    self.assertFalse(mixer.playing.get('music'))
                    ui.capture_audio()
                    self.assertEqual(ui.session.snapshot(), saved)  # Do not save the outgoing fade instead.
                    ui.menu_open = False
                    mixer.commands.clear()
                    ui._sync_audio()
                    self.assertIn(dict(kind='music_play', start=4., loops=-1), mixer.commands)
                    self.assertIn(dict(kind='music_play', track='effect:3', start=0., loops=0), mixer.commands)
                    self.assertIn(dict(kind='music_play', track='effect:4', start=0., loops=0), mixer.commands)
                    self.assertFalse(ui.audio_stored)
                    self.assertEqual(ui.session.snapshot(), saved)
                    invalid = ui.session.snapshot()
                    invalid['engine']['sound_playback'][0]['position_ms'] = -1
                    with self.assertRaises(SaveError):
                        Session.from_snapshot(resources, invalid)

    @unittest.skip("exp-runtime's own desktop audio handoff and saved playheads; this fork's music is music_stream.py's")
    def test_ipa_main_menu_waits_for_story_and_menu_fades_before_restoring(self):
        from exp_runtime.application import Application
        from exp_runtime.platforms.drawing import Mixer
        for game in ('shs', 'cod'):
            with self.subTest(game=game):
                ui, resources = self.make_ui(music=8201, repeat=1, game=game)
                resources.library.kind = 'ipa'
                resources.record['id'] = 'authored-episode'
                app = Application(audio=False, game_key=game, directory=Path('/no-authored-library'), check_updates=False, settings_path=scratch_settings(self))
                self.addCleanup(app.close)
                app.library, app.selected, app.game = resources.library, resources.record['id'], ui
                resources.library.read_asset = resources.read_asset
                resources.library.close = Mock()
                app.state = Mock(music=True, sound=True)
                app.state.title.return_value = 'Authored'
                app.screen = 'game'
                app.audio = True
                app.refresh_saves = Mock()
                app.show = Mock(side_effect=lambda screen, **_: setattr(app, 'screen', screen))
                mixer = Mixer()
                app.menu_music = mixer.menu_music
                with patch('pygame.mixer.music', mixer.music), patch('pygame.mixer.stop'), \
                        patch('exp_runtime.graphics.play_sound', mixer.play_sound):
                    ui._sync_audio()
                    mixer.positions['music'] = 4321
                    app.return_to_menu()
                    app._sync_menu_music()
                    self.assertFalse(app.menu_music_loaded)
                    app._tick_menu_audio(999)
                    self.assertFalse(app.menu_music_loaded)
                    app._tick_menu_audio(1)
                    self.assertTrue(app.menu_music_loaded)
                    app.start()
                    self.assertEqual(app.menu_music_fade_ms, 1000)
                    self.assertTrue(ui.audio_stored)
                    mixer.commands.clear()
                    app._tick_menu_audio(999); ui._sync_audio()
                    self.assertFalse(any(c['kind'] == 'music_play' for c in mixer.commands))
                    app._tick_menu_audio(1); ui._sync_audio()
                    self.assertIn(dict(kind='music_play', start=4., loops=-1), mixer.commands)
                    self.assertFalse(app.menu_music_loaded)
                    self.assertFalse(ui.audio_stored)
                app.audio = False
                app.game = app.state = app.library = None

    def test_decoded_effect_seek_preserves_sample_boundaries_and_paused_clock(self):
        import pygame
        from exp_runtime.platforms.sdl_audio import Sound
        self.make_ui()
        pygame.mixer.init(frequency=8000, size=-16, channels=1, buffer=128)
        sample = BytesIO()
        pcm = b'\x10\x00' * 800 + b'\x20\x00' * 8000
        with wave.open(sample, 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(pcm)
        player = Sound(BytesIO(sample.getvalue()), 100)
        self.assertTrue(player.get_busy())
        self.assertEqual(player.sound.get_raw(), pcm[1600:])
        player.pause()
        position = player.position_ms()
        pygame.time.wait(30)
        self.assertEqual(player.position_ms(), position)
        player.unpause()
        player.stop()
        self.assertFalse(player.get_busy())
        self.assertFalse(Sound(BytesIO(sample.getvalue()), 2000).get_busy())

    @unittest.skip("exp-runtime's own desktop audio handoff and saved playheads; this fork's music is music_stream.py's")
    def test_ios_background_checkpoint_captures_playhead_without_advancing_story(self):
        from types import SimpleNamespace
        import pygame
        from exp_runtime.platforms.ios import Host
        ui, _ = self.make_ui(music=8201, repeat=1, game='cod')
        host = Host.__new__(Host)
        host.last_active = True
        host.backend = SimpleNamespace(WINDOWFOCUSGAINED=pygame.WINDOWFOCUSGAINED,
                                       WINDOWFOCUSLOST=pygame.WINDOWFOCUSLOST, mixer=Mock())
        checkpoints = []
        host.app = SimpleNamespace(game=ui, handle_event=ui.handle_event,
                                   _attempt=lambda operation: operation(),
                                   state=SimpleNamespace(checkpoint=lambda session: checkpoints.append(session.snapshot())))
        with patch('pygame.mixer.music') as music, patch('exp_runtime.graphics.music_position', return_value=4321):
            music.get_busy.return_value = True
            ui._sync_audio()
            before = ui.session.snapshot()
            host.active(False)
            host.active(False)  # Duplicate lifecycle notifications must not overwrite it.
            self.assertEqual(len(checkpoints), 1)
            playback = checkpoints[0]['engine']['music_playback']
            self.assertEqual(playback['position_ms'], 4321)
            self.assertTrue(playback['repeat'])
            self.assertFalse(playback['finished'])
            before['engine']['music_playback'] = playback
            self.assertEqual(checkpoints[0], before)
            music.pause.assert_called_once()
            host.active(True)
            music.unpause.assert_called_once()
            self.assertEqual(len(checkpoints), 1)

    @unittest.skip("exp-runtime's own desktop audio handoff and saved playheads; this fork's music is music_stream.py's")
    def test_save_restores_actual_outgoing_playhead_fade_and_queued_cue(self):
        from exp_runtime.music_state import MusicPlayback
        ui, resources = self.make_ui(music=8201, repeat=1, game='cod')
        with patch('pygame.mixer.music') as music, patch('exp_runtime.graphics.music_position', return_value=4237):
            music.get_busy.return_value = True
            ui._sync_audio()
            ui.session.engine.music_id = 8202
            ui._sync_audio(); ui._tick_music(350)
            ui.capture_audio()
            self.assertEqual(ui.session.engine.music_playback, MusicPlayback(8201, 1, 4237, 650, 1000, False))
            saved = ui.session.snapshot()
            ui.session = Session.from_snapshot(resources, saved)
            ui.music_restore_pending = True
            ui._sync_audio()
            music.play.assert_called_with(loops=-1, start=4.237)
            music.set_volume.assert_called_with(.65)
            ui._tick_music(649)
            self.assertEqual(ui.music_playing, (8201, 1))
            ui._tick_music(1)
            self.assertEqual(ui.music_playing, (8202, 1))
            music.play.assert_called_with(loops=-1, start=0)
            self.assertEqual(resources.read_asset.call_args.args, (8202,))
            for field, value in (('position_ms', -1), ('fade_ms', 1001), ('finished', 1)):
                state = ui.session.snapshot()
                state['engine']['music_playback'][field] = value
                with self.subTest(field=field), self.assertRaises(SaveError):
                    Session.from_snapshot(resources, state)

    @unittest.skip("exp-runtime's own desktop audio handoff and saved playheads; this fork's music is music_stream.py's")
    def test_finished_save_does_not_restart_and_native_repeat_changes_in_place(self):
        from exp_runtime.platforms.drawing import Mixer
        ui, resources = self.make_ui(music=8201, game='cod')
        mixer = Mixer()
        with patch('pygame.mixer.music', mixer.music):
            ui._sync_audio()
            mixer.commands.clear()
            ui.session.engine.music_flag = True
            ui._sync_audio()
            self.assertEqual(mixer.commands, [dict(kind='music_loops', loops=-1)])
            mixer.playing['music'] = False
            with patch('exp_runtime.graphics.music_position', return_value=10500):
                ui.capture_audio()
            saved = ui.session.snapshot()
            self.assertTrue(saved['engine']['music_playback']['finished'])
            ui.session = Session.from_snapshot(resources, saved)
            ui.music_restore_pending = True
            mixer.commands.clear()
            ui._sync_audio(); ui._sync_audio()
            self.assertEqual(mixer.commands, [dict(kind='music_stop')])

    def test_menu_click_uses_selected_library_and_sound_preference(self):
        from exp_runtime.application import Application
        for game, resource in (('shs', 8010), ('cod', 8005)):
            with self.subTest(game=game):
                app = Application.__new__(Application)
                app.selected_game, app.audio = game, True
                app.library = Mock(read_asset=Mock(return_value=b'authored click'))
                app.state = Mock(sound=False, music=True, sound_volume=100)
                with patch('pygame.mixer.Sound') as sound:
                    app._click_sound()
                    sound.assert_not_called()
                    app.state.sound, app.state.music = True, False
                    app._click_sound()
                    app._click_sound()
                    app.library.read_asset.assert_called_once_with(resource)
                    self.assertEqual(sound.call_args.kwargs['file'].getvalue(), b'authored click')
                    self.assertEqual(sound.return_value.play.call_count, 2)
                    app.state.sound = False
                    app._click_sound()
                    self.assertEqual(sound.return_value.play.call_count, 2)

    def make_ui(self, service=80, music=8202, repeat=0, game='shs'):
        from exp_runtime.desktop import Desktop
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)
        r = Resources(program(*host_call(service, *([music] if service == 79 else [music, repeat])), 0x33))
        r.library.game_id = game
        r.read_asset = Mock(return_value=b'authored music bytes')
        ui = Desktop(Session(r), audio=False)
        ui.audio = True
        return ui, r

    def test_script_repeat_flag_keeps_real_music_playing_past_the_end(self):
        import pygame
        sample = BytesIO()
        with wave.open(sample, 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(b'\0\0' * 960)  # 120ms, wholly authored.
        for game in ('shs', 'cod'):
            for service, flag in ((79, 0), (80, 0), (80, 1), (80, -3)):
                with self.subTest(game=game, service=service, flag=flag), \
                        patch('pygame.time.get_ticks') as clock:
                    clock.return_value = 10000
                    ui, resources = self.make_ui(service, 8201, flag, game)
                    resources.read_asset.return_value = sample.getvalue()
                    saved = ui.session.snapshot()
                    ui.session = Session.from_snapshot(resources, saved)
                    pygame.mixer.init(frequency=8000, size=-16, channels=1, buffer=128)
                    ui._sync_audio()
                    pygame.time.wait(400)
                    clock.return_value = 10400
                    ui._sync_audio()
                    self.assertEqual(pygame.mixer.music.get_busy(), bool(flag))
                    ui.menu_open = True                     # storeGameAudio: a 1000 ms fade, then held
                    ui._sync_audio()
                    self.assertEqual(pygame.mixer.music.get_busy(), bool(flag))
                    clock.return_value = 11500
                    ui._sync_audio()
                    self.assertFalse(pygame.mixer.music.get_busy())
                    ui.menu_open = False
                    ui._sync_audio()
                    self.assertEqual(pygame.mixer.music.get_busy(), bool(flag))
                    self.assertEqual(ui.session.snapshot(), saved)
                    ui.session.engine.music_id = -1
                    ui._sync_audio()
                    self.assertFalse(pygame.mixer.music.get_busy())
                    pygame.mixer.quit()

    def test_script_repeat_flag_reaches_native_music_commands(self):
        from exp_runtime.platforms.drawing import Mixer
        for flag in (0, 1):
            ui, _ = self.make_ui(music=26001, repeat=flag, game='cod')
            mixer = Mixer()
            with patch('pygame.mixer.music', mixer.music), patch('pygame.time.get_ticks') as clock:
                clock.return_value = 10000
                ui._sync_audio()
                ui._sync_audio()
                clock.return_value = 10250
                ui.menu_open = True
                ui._sync_audio()
                clock.return_value = 11300                  # the pause menu's fade is over: held
                ui._sync_audio()
                ui.menu_open = False
                ui._sync_audio()                            # restartFromLoad: the held cue from where it was
            commands = [c for c in mixer.commands if c['kind'] != 'music_volume']    # (exp-runtime's mixer logs them)
            self.assertEqual([c['kind'] for c in commands],
                             ['music_stop', 'music_load', 'music_play', 'music_pause', 'music_play'])
            self.assertEqual(commands[2], dict(kind='music_play', start=0., loops=-1 if flag else 0))
            self.assertEqual(commands[4], dict(kind='music_play', start=.25, loops=-1 if flag else 0))

    def test_both_music_services_load_and_seek_without_changing_vm_or_save_ids(self):
        # Expected destinations and offsets recovered from the Java player,
        # including redirects beyond the five IDs in the original report.
        cues = [(8202, 8201, 2.8), (8204, 8203, .72), (8206, 8205, 28.28),
                (8208, 8207, 3.27), (8211, 8210, 6.), (8213, 8212, 4.),
                (8214, 8212, 39.2), (8216, 8215, 1.32), (8218, 8217, 1.92),
                (8220, 8219, 10.6), (8225, 8224, 29.2), (8221, 8221, 0.),
                (26002, 26002, 0.)]
        for service in (79, 80):
            for requested, source, seconds in cues:
                if service == 79 and requested >= 26000:
                    continue  # Service 79 treats episode resources as SFX.
                with self.subTest(service=service, requested=requested):
                    ui, r = self.make_ui(service, requested)
                    saved = ui.session.snapshot()
                    with patch('pygame.mixer.music') as music:
                        ui._sync_audio()
                        music.stop.assert_called_once_with()
                        music.load.assert_called_once()
                        self.assertEqual(music.load.call_args.args[0].getvalue(), b'authored music bytes')
                        music.play.assert_called_once_with(loops=0, start=seconds)
                        r.read_asset.assert_called_once_with(source)
                        self.assertEqual(ui.session.snapshot(), saved)
                        self.assertEqual(ui.session.engine.music_id, requested)
                        ui._sync_audio()  # Rendering another frame must not restart it.
                        music.play.assert_called_once()

    def test_two_cues_in_one_track_and_the_music_switch(self):
        ui, r = self.make_ui(music=8213)
        with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui._sync_audio()
            ui.session.engine.music_id = 8214
            ui._sync_audio()
            # The playing cue fades out over 1000 ms before the new one starts (SHSSoundManager::playMusic).
            self.assertEqual(music.play.call_count, 1)
            clock.return_value = 10500
            ui._sync_audio()
            self.assertAlmostEqual(music.set_volume.call_args.args[0], .5 * ui.music_volume)
            self.assertEqual(music.play.call_count, 1)
            clock.return_value = 11000
            ui._sync_audio()
            self.assertEqual([call.kwargs['start'] for call in music.play.call_args_list], [4., 39.2])
            self.assertEqual([call.args for call in r.read_asset.call_args_list], [(8212,), (8212,)])
            saved = ui.session.snapshot()
            # Music off: setMusicEnabled(false) -> stopMusic(-1, true), a 1000 ms fade.
            ui.music_enabled = False
            ui._sync_audio()
            self.assertEqual(music.stop.call_count, 2)
            clock.return_value = 11500
            ui._sync_audio()
            self.assertAlmostEqual(music.set_volume.call_args.args[0], .5 * ui.music_volume)
            clock.return_value = 12000
            ui._sync_audio()
            self.assertEqual(music.stop.call_count, 3)
            # Requests while off are ignored, and turning Music on plays nothing until the script asks again.
            ui.session.engine.music_id = 8213
            ui._sync_audio()
            ui.music_enabled = True
            ui._sync_audio()
            self.assertEqual(music.play.call_count, 2)
            from test_background import dispatch
            dispatch(ui.session.engine, 80, 8213, 0)
            ui._sync_audio()
            self.assertEqual(music.play.call_args.kwargs, {'loops': 0, 'start': 4.})
            self.assertEqual(ui.session.snapshot()['engine'].keys(), saved['engine'].keys())

    def test_stop_fades_out_over_its_argument_and_holds_the_next_cue(self):
        # Service 81 is stopMusic(arg, true) in both iOS games (SHS HD case 0x51, CoD 1.4.7 00042d70).
        from test_background import dispatch
        # SHS fades only with its HD build ('shs-hd'); Android's 000a3260 stops at once ('shs').
        for game, fade, expected in (('cod', 2000, 2000), ('cod', 0xffff, 1000), ('cod', -1, 1000),
                                     ('cod', 0, 0), ('shs-hd', 2000, 2000), ('shs-hd', 0, 0), ('shs', 2000, 0)):
            with self.subTest(game=game, fade=fade):
                ui, r = self.make_ui(music=8201, repeat=1, game=game.removesuffix('-hd'))
                if game == 'shs-hd':
                    ui.session.engine.hd_version = '1.4.38'
                with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
                    clock.return_value = 10000
                    ui._sync_audio()
                    dispatch(ui.session.engine, 81, fade)
                    saved = ui.session.snapshot()
                    ui._sync_audio()
                    if not expected:
                        self.assertEqual(music.stop.call_count, 2)
                        continue
                    music.stop.assert_called_once_with()
                    ui.session.engine.music_id = 8203
                    clock.return_value = 10000 + expected // 2
                    ui._sync_audio()
                    self.assertAlmostEqual(music.set_volume.call_args.args[0], .5 * ui.music_volume)
                    music.play.assert_called_once()
                    clock.return_value = 10000 + expected
                    ui._sync_audio()
                    self.assertEqual(music.stop.call_count, 2)
                    self.assertEqual([call.args for call in r.read_asset.call_args_list], [(8201,), (8203,)])
                    self.assertEqual(saved['engine'].keys(), ui.session.snapshot()['engine'].keys())

    def test_cod_replaying_the_fading_cue_keeps_it_at_full_volume(self):
        from test_background import dispatch
        ui, _ = self.make_ui(music=8201, repeat=1, game='cod')
        with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui._sync_audio()
            dispatch(ui.session.engine, 81, 1000)
            clock.return_value = 10500
            ui._sync_audio()
            dispatch(ui.session.engine, 80, 8201, 1)
            ui._sync_audio()
            self.assertEqual(music.set_volume.call_args.args[0], ui.music_volume)
            clock.return_value = 12000
            ui._sync_audio()
            music.stop.assert_called_once_with()
            music.play.assert_called_once()

    def test_pause_menu_fades_out_then_resumes_from_where_it_paused_without_replaying_vm(self):
        # storeGameAudio saves the cue (its currentTime) and fades it over 1000 ms; restoreGameAudio plays it again from
        # there at full volume.
        import pygame
        for controls in ('buttons', 'escape'):
            with self.subTest(controls=controls):
                ui, resources = self.make_ui()
                saved = ui.session.snapshot()
                with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
                    clock.return_value = 10000
                    ui._sync_audio()
                    clock.return_value = 10500
                    if controls == 'buttons':
                        ui.command(('menu',))
                    else:
                        ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
                    clock.return_value = 11000
                    ui._sync_audio()
                    self.assertAlmostEqual(music.set_volume.call_args.args[0], .5 * ui.music_volume)
                    music.pause.assert_not_called()
                    clock.return_value = 11600
                    ui._sync_audio()
                    ui.tick(5000)
                    music.pause.assert_called_once_with()
                    clock.return_value = 15000
                    if controls == 'buttons':
                        ui.command(('resume',))
                    else:
                        ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
                    ui.tick(400)                            # the menu zooms out before the story resumes
                    ui._sync_audio()
                    ui._sync_audio()
                    music.unpause.assert_not_called()
                    music.load.assert_called_once()
                    self.assertEqual([call.kwargs for call in music.play.call_args_list],
                                     [dict(loops=0, start=2.8), dict(loops=0, start=3.3)])
                    self.assertEqual(music.set_volume.call_args.args[0], ui.music_volume)
                    resources.read_asset.assert_called_once_with(8201)
                    self.assertEqual(ui.session.snapshot(), saved)

    def test_a_game_left_for_the_main_menu_comes_back_under_its_pause_menu_silently(self):
        # Main Menu leaves the episode's cue paused (the game inactive); Continue opens the pause menu over it, and
        # the cue stays held instead of unpausing to fade out.
        ui, resources = self.make_ui()
        with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui._sync_audio()
            music.play.assert_called_once()
            ui.active = False
            clock.return_value = 11000
            ui._sync_audio()
            music.pause.assert_called_once()
            ui.active = True
            ui.open_pause(sound=False)
            for now in (11000, 11500, 13000):
                clock.return_value = now
                ui._sync_audio()
            music.unpause.assert_not_called()
            stored = ui.music_stream.stored
            self.assertEqual(stored, ui.music_stream.current['start'] + 1.0)    # 1 s played before the pause
            ui.command(('resume',)); ui.tick(400)
            ui._sync_audio()
            self.assertEqual(music.play.call_count, 2)                  # the saved cue, from where it stopped
            self.assertEqual(music.play.call_args.kwargs['start'], stored)

    def test_a_game_resumed_under_its_pause_menu_stays_silent_until_resume(self):
        # SHSEngine::onTick opens the pause menu after a load; the episode's music starts only on Resume (owner, on the
        # iPad: silent until unpausing), never a second of it fading out.
        ui, resources = self.make_ui()
        with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui.open_pause(sound=False)
            for now in (10000, 10500, 12000):
                clock.return_value = now
                ui._sync_audio()
            music.play.assert_not_called()
            music.load.assert_not_called()
            ui.command(('resume',)); ui.tick(400)
            ui._sync_audio()
            music.play.assert_called_once()
            self.assertEqual(music.set_volume.call_args.args[0], ui.music_volume)
            resources.read_asset.assert_called_once_with(8201)

    def test_focus_and_menu_holds_must_both_clear_before_music_resumes(self):
        import pygame
        ui, _ = self.make_ui()
        with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui._sync_audio()
            ui.command(('menu',))
            ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
            ui._sync_audio()
            music.pause.assert_called_once_with()
            clock.return_value = 11100                      # the pause menu's fade ends while the window is away
            ui._sync_audio()
            ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
            ui._sync_audio()
            music.unpause.assert_not_called()               # held by the pause menu
            ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
            ui.command(('resume',))
            ui._sync_audio()
            calls = [c[0] for c in music.method_calls if c[0] in ('play', 'pause', 'unpause')]
            self.assertEqual(calls[-1], 'pause')            # restored, but held until the window is back
            ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
            ui._sync_audio()
            calls = [c[0] for c in music.method_calls if c[0] in ('play', 'pause', 'unpause')]
            self.assertEqual(calls[-1], 'pause')            # back, but Resume's zoom has not run yet
            ui.tick(400)
            ui._sync_audio()
            calls = [c[0] for c in music.method_calls if c[0] in ('play', 'pause', 'unpause')]
            self.assertEqual(calls[-1], 'play')             # the held cue, from where it stopped
            self.assertEqual(music.play.call_count, 2)

    def test_muting_stopping_and_switching_cues_while_paused_do_not_resume_stale_music(self):
        for change in ('mute', 'stop', 'cue'):
            with self.subTest(change=change):
                ui, _ = self.make_ui(music=8213)
                with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock:
                    clock.return_value = 10000
                    ui._sync_audio()
                    ui.command(('menu',))
                    clock.return_value = 11100                  # held
                    ui._sync_audio()
                    if change == 'mute':
                        ui.music_enabled = False                # restartFromLoad drops it: Music is off
                    else:
                        ui.session.engine.music_id = -1 if change == 'stop' else 8214
                    ui._sync_audio()
                    clock.return_value = 12300
                    ui._sync_audio()
                    ui.command(('resume',))
                    ui._sync_audio()
                    starts = [call.kwargs['start'] for call in music.play.call_args_list]
                    if change == 'cue':                         # the new cue, held and resumed in its place
                        self.assertEqual(starts[:2], [4., 39.2])
                        self.assertEqual(starts[-1], 39.2)
                    else:
                        self.assertEqual(starts, [4.])
                    music.unpause.assert_not_called()

    def test_live_main_menu_resume_keeps_the_stream_and_restart_loads_a_new_one(self):
        from exp_runtime.application import Application
        ui, resources = self.make_ui()
        resources.record['id'] = 'authored-episode'
        # Exercise application lifecycle without original menu art or writes.
        app = Application.__new__(Application)
        app.selected_game = 'shs'
        app.shot_cache = {}             # __init__ is skipped here; save_screenshot drops the episode's cached shot
        app.game, app.selected, app.audio, app.active = ui, resources.record['id'], True, True
        app.window = ui.window
        app.library = resources
        app.menu_music = Mock()
        app.menu_music_token = None
        app.menu_music_loaded = app.menu_music_paused = False
        app.state = Mock(music=True, sound=True, music_volume=100, sound_volume=100)
        app.state.title.return_value = resources.record['titles'][0]
        shots = tempfile.TemporaryDirectory()
        self.addCleanup(shots.cleanup)
        app.state.shot_path.return_value = Path(shots.name) / 'shot.jpg'
        app.show = Mock(side_effect=lambda screen, **_: setattr(app, 'screen', screen))
        app.refresh_saves = Mock()
        saved = ui.session.snapshot()
        with patch('pygame.mixer.music') as music, patch('pygame.mixer.stop'):
            ui._sync_audio()
            app.return_to_menu()
            app._sync_menu_music()
            app.menu_music.play.assert_called_once_with()
            music.pause.assert_called_once_with()
            app.start()
            ui._sync_audio()
            self.assertIs(app.game, ui)
            music.unpause.assert_called_once_with()
            music.load.assert_called_once()
            music.play.assert_called_once_with(loops=0, start=2.8)
            self.assertEqual(ui.session.snapshot(), saved)
            app.return_to_menu()
            app.state.session.return_value = Session(resources)
            app.start(resume=False)
            app.game._sync_audio()
            self.assertIsNot(app.game, ui)
            self.assertEqual(music.load.call_count, 2)
            self.assertEqual(music.play.call_count, 2)

    def test_main_menu_music_switch_fades_out_and_restarts_or_cancels_the_fade(self):
        # setMusicEnabled(false): a 1000 ms fade. Back on: doSoundManagerTransition plays the menu's cue from the start,
        # or, still fading, playMusic of the same cue cancels the fade. The volume slider never restarts it.
        from exp_runtime.application import Application
        app = Application.__new__(Application)
        app.audio, app.screen, app.shell = True, 'main', object()
        app.library = Mock(game_id='shs', read_asset=Mock(return_value=b'authored theme'))
        app.state = SimpleNamespace(music=True, music_volume=80)
        app.menu_music_thread = False                       # (decoded at once: the worker's own test is below)
        with patch('pygame.mixer.Sound') as sound, patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            app.play_menu_music()
            song = app.menu_sound
            app.state.music = False
            app.menu_music_changed(switched=True)
            clock.return_value = 10500
            app._fade_menu_music()
            self.assertAlmostEqual(song.set_volume.call_args.args[0], .4)
            app.state.music = True                          # back on mid-fade: it plays on at full volume
            app.menu_music_changed(switched=True)
            self.assertEqual((app.menu_sound, song.set_volume.call_args.args[0]), (song, .8))
            self.assertEqual(sound.call_count, 1)
            app.state.music = False
            app.menu_music_changed(switched=True)
            clock.return_value = 11600
            app._fade_menu_music()
            self.assertIsNone(app.menu_sound)
            song.stop.assert_called_once_with()
            app.state.music = True                          # after the fade: from the start again
            app.menu_music_changed(switched=True)
            self.assertEqual(sound.call_count, 2)
            app.menu_sound.play.assert_called_with()
            app.state.music_volume = 50
            app.menu_music_changed()                        # the slider only sets the volume
            self.assertEqual(sound.call_count, 2)
            self.assertEqual(app.menu_sound.set_volume.call_args.args[0], .5)

    def test_the_menus_song_is_decoded_on_a_worker_and_played_by_the_frame_after(self):
        # (2026-12-10) Decoding the whole song held the main menu's entrance for about 0.4 s on the g54: a worker decodes
        # it and render's next frame plays it; stopped, switched off or left meanwhile, it never starts.
        import threading
        from exp_runtime.application import Application
        app = Application.__new__(Application)
        app.audio, app.screen, app.shell = True, 'main', object()
        app.library = Mock(game_id='shs', read_asset=Mock(return_value=b'authored theme'))
        app.state = SimpleNamespace(music=True, music_volume=80)
        app.title_music = lambda: None
        decoding, release = threading.Event(), threading.Event()

        def slow(**kwargs):
            decoding.set()
            release.wait(5)
            return Mock()
        with patch('pygame.mixer.Sound', side_effect=slow) as sound:
            app.play_menu_music()
            self.assertTrue(decoding.wait(5))
            self.assertIsNone(app.menu_sound)               # (the frame goes on while it decodes)
            app._collect_menu_music()
            self.assertIsNone(app.menu_sound)
            release.set()
            for _ in range(500):
                if app._menu_job['done']:
                    break
                threading.Event().wait(0.01)
            app._collect_menu_music()
            app.menu_sound.play.assert_called_once_with()
            self.assertEqual(app.menu_sound.set_volume.call_args.args[0], .8)
            self.assertEqual(sound.call_args.kwargs['file'].getvalue(), b'authored theme')
            # (the last: left for the game chooser, which has no settings of its own; it closed the app, 2026-12-26)
            for stop in (app.stop_menu_music, lambda: setattr(app.state, 'music', False), lambda: setattr(app, 'state', None)):
                app.state.music = True
                app.play_menu_music()                       # (release is set: decoded at once on the worker)
                job = app._menu_job
                stop()
                for _ in range(500):
                    if job['done']:
                        break
                    threading.Event().wait(0.01)
                app._collect_menu_music()
                self.assertIsNone(app.menu_sound)

    def test_music_switched_on_in_the_pause_menu_plays_the_menus_song_until_resume(self):
        # SHSEngine +0xb22c: the menu's song plays once the episode's music is held; Resume fades it over 1000 ms and
        # only then restores the episode's song from where it was paused (restoreGameAudio waits for silence).
        for game, menu_song in (('shs', 8215), ('cod', 8209)):
            with self.subTest(game=game):
                ui, resources = self.make_ui(music=8201, repeat=1, game=game)
                resources.library.read_asset = Mock(side_effect=lambda asset: f'base {asset}'.encode())
                with patch('pygame.mixer.music') as music, patch('pygame.time.get_ticks') as clock,                         patch('pygame.mixer.Sound') as sound:
                    song = sound.return_value
                    song.get_num_channels.return_value = 1
                    clock.return_value = 10000
                    ui._sync_audio()
                    clock.return_value = 10200
                    ui.command(('menu',))
                    ui.command(('pause_toggle', 'music'))       # off
                    ui.command(('pause_toggle', 'music'))       # on, while the episode's song still fades
                    played = lambda: [c.kwargs['file'].getvalue() for c in sound.call_args_list]
                    self.assertNotIn(f'base {menu_song}'.encode(), played())
                    clock.return_value = 11300                  # held: now the menu's song
                    ui._sync_audio()
                    self.assertIn(f'base {menu_song}'.encode(), played())
                    ui.command(('resume',)); ui.tick(400)
                    clock.return_value = 11800
                    ui._sync_audio()
                    self.assertAlmostEqual(song.set_volume.call_args.args[0], .5 * ui.music_volume)
                    self.assertEqual(music.play.call_count, 1)  # the episode waits
                    clock.return_value = 12400
                    ui._sync_audio()
                    song.stop.assert_called_once_with()
                    ui._sync_audio()
                    self.assertEqual(music.play.call_args.kwargs, dict(loops=-1, start=.2))

    def test_leaving_the_sound_page_fades_the_pause_menus_song(self):
        ui, resources = self.make_ui(music=8201, repeat=1)
        resources.library.read_asset = Mock(return_value=b'menu song')
        with patch('pygame.mixer.music'), patch('pygame.time.get_ticks') as clock, \
                patch('pygame.mixer.Sound') as sound:
            song = sound.return_value
            song.get_num_channels.return_value = 1
            clock.return_value = 10000
            ui._sync_audio()
            ui.command(('menu',))
            ui.command(('pause_open', 'options:sound'))
            clock.return_value = 11100
            ui.music_enabled = False
            ui.command(('pause_toggle', 'music'))
            ui._sync_audio()
            self.assertIs(ui.pause_song, song)
            ui.command(('pause_back',))                     # back to Options: the song fades at once
            clock.return_value = 11200
            ui._sync_audio()
            clock.return_value = 11700
            ui._sync_audio()
            self.assertAlmostEqual(song.set_volume.call_args.args[0], .5 * ui.music_volume)
            self.assertIsNone(ui.take_pause_song())
            clock.return_value = 12300
            ui._sync_audio()
            song.stop.assert_called_once_with()

    def test_the_pause_menus_song_carries_on_into_the_main_menu(self):
        ui, resources = self.make_ui(music=8201, repeat=1)
        resources.library.read_asset = Mock(return_value=b'menu song')
        with patch('pygame.mixer.music'), patch('pygame.time.get_ticks') as clock,                 patch('pygame.mixer.Sound') as sound:
            sound.return_value.get_num_channels.return_value = 1
            clock.return_value = 10000
            ui._sync_audio()
            ui.command(('menu',))
            clock.return_value = 11100
            ui.music_enabled = False
            ui.command(('pause_toggle', 'music'))
            ui._sync_audio()
            self.assertIs(ui.take_pause_song(), sound.return_value)
            self.assertIsNone(ui.take_pause_song())             # handed over once
            ui.command(('pause_toggle', 'music'))               # off again: nothing playing to fade

    def test_menu_uses_each_games_theme_and_obeys_mute_focus_and_game_changes(self):
        from exp_runtime.application import Application
        for game, resource in (('shs', 8215), ('cod', 8209)):
            with self.subTest(game=game):
                app = Application(audio=False, game_key=game, directory=Path('/no-authored-library'), check_updates=False, settings_path=scratch_settings(self))
                self.addCleanup(app.close)
                import pygame
                pygame.mixer.init()
                app.audio = True
                app.library = Mock(read_asset=Mock(return_value=b'authored theme'))
                app.state = Mock(music=True)
                app.menu_music = Mock()
                app.screen = 'main'
                app._sync_menu_music()
                app._sync_menu_music()
                app.library.read_asset.assert_called_once_with(resource)
                app.menu_music.play.assert_called_once_with()
                self.assertEqual(app.menu_music.load.call_args.args[0].getvalue(), b'authored theme')
                app.active = False
                app._sync_menu_music()
                app.menu_music.pause.assert_called_once_with()
                app.active = True
                app._sync_menu_music()
                app.menu_music.unpause.assert_called_once_with()
                app.state.music = False
                app._sync_menu_music()
                self.assertFalse(app.menu_music_loaded)
                app.state.music = True
                app._sync_menu_music()
                self.assertEqual(app.menu_music.play.call_count, 2)
                app.screen = 'game'
                app._sync_menu_music()
                self.assertFalse(app.menu_music_loaded)
                app.screen = 'main'
                app._sync_menu_music()
                self.assertEqual(app.menu_music.play.call_count, 3)
                app.release_library()
                self.assertFalse(app.menu_music_loaded)
                app.audio = False

    def test_real_menu_channel_leaves_paused_story_stream_intact(self):
        from exp_runtime.graphics import create_menu_music
        import pygame
        ui, resources = self.make_ui(music=8201)
        sample = BytesIO()
        with wave.open(sample, 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(b'\0\0' * 16000)
        resources.read_asset.return_value = sample.getvalue()
        pygame.mixer.init(frequency=8000, size=-16, channels=1, buffer=128)
        with patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui._sync_audio()
            ui.command(('menu',))
            clock.return_value = 11100                      # the pause menu's fade is over: held
            ui._sync_audio()
            position = pygame.mixer.music.get_pos()
            menu = create_menu_music()
            menu.load(BytesIO(sample.getvalue()))
            menu.play()
            self.assertTrue(menu.channel.get_busy())
            self.assertFalse(pygame.mixer.music.get_busy())
            pygame.time.wait(50)
            self.assertEqual(pygame.mixer.music.get_pos(), position)
            menu.pause()
            menu.unpause()
            menu.stop()
            ui.command(('resume',)); ui.tick(400)
            self.assertTrue(pygame.mixer.music.get_busy())
        resources.read_asset.assert_called_once_with(8201)

    def test_real_mixer_holds_and_resumes_authored_music_position(self):
        import pygame
        ui, resources = self.make_ui(music=8201)
        sample = BytesIO()
        with wave.open(sample, 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(b'\0\0' * 16000)
        resources.read_asset.return_value = sample.getvalue()
        pygame.mixer.init(frequency=8000, size=-16, channels=1, buffer=128)
        with patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui._sync_audio()
            self.assertTrue(pygame.mixer.music.get_busy())
            clock.return_value = 10050
            ui.command(('menu',))
            ui._sync_audio()
            self.assertTrue(pygame.mixer.music.get_busy())  # fading
            clock.return_value = 11100
            ui._sync_audio()
            self.assertFalse(pygame.mixer.music.get_busy())
            held = ui.music_stream.stored
            self.assertAlmostEqual(held, .05)
            ui.command(('resume',)); ui.tick(400)
            ui._sync_audio()
            self.assertTrue(pygame.mixer.music.get_busy())
            clock.return_value = 11200
            ui._sync_audio()
            self.assertGreater(ui.music_stream.position(), held)
            resources.read_asset.assert_called_once_with(8201)
            pygame.mixer.music.stop()  # A finished/stopped stream must not be restarted by Resume.
            ui._sync_audio()
            ui.command(('menu',))
            ui.command(('resume',)); ui.tick(400)
            ui._sync_audio()
            self.assertFalse(pygame.mixer.music.get_busy())

    def test_resume_unpauses_the_held_cue_moved_to_its_saved_position_on_a_worker(self):
        # shshd-runtime: SDL_mixer seeks an MP3 by decoding it from the start (0.7 s at Resume on the g54, 2026-12-10), so
        # the held cue is moved while the menu rests and Resume only unpauses it, at the same position.
        import pygame
        ui, resources = self.make_ui(music=8201)
        sample = BytesIO()
        with wave.open(sample, 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(b'\0\0' * 16000)
        resources.read_asset.return_value = sample.getvalue()
        pygame.mixer.init(frequency=8000, size=-16, channels=1, buffer=128)
        with patch('pygame.time.get_ticks') as clock:
            clock.return_value = 10000
            ui._sync_audio()
            clock.return_value = 10250
            ui.command(('menu',))
            ui._sync_audio()
            clock.return_value = 11300
            ui._sync_audio()                                      # the fade has ended: paused, and the move begins
            seek = ui.music_stream.seek
            self.assertIsNotNone(seek)
            seek['thread'].join(5)
            self.assertTrue(seek['ok'])
            self.assertAlmostEqual(seek['position'], .25)
            with patch.object(pygame.mixer.music, 'play', wraps=pygame.mixer.music.play) as play:
                ui.command(('resume',)); ui.tick(400)
                ui._sync_audio()
                play.assert_not_called()                          # unpaused where it was moved, not started again
            self.assertTrue(pygame.mixer.music.get_busy())
            self.assertFalse(ui.music_stream.paused)
            self.assertIsNone(ui.music_stream.seek)
            self.assertAlmostEqual(ui.music_stream.position(), .25)
            # A move that failed (the stream had ended) leaves Resume its restart.
            ui.command(('menu',))
            ui._sync_audio()
            clock.return_value = 12400
            ui._sync_audio()
            ui.music_stream.seek['thread'].join(5)
            ui.music_stream.seek['ok'] = False
            with patch.object(pygame.mixer.music, 'play', wraps=pygame.mixer.music.play) as play:
                ui.command(('resume',)); ui.tick(400)
                ui._sync_audio()
                play.assert_called_once()
            pygame.mixer.music.stop()

    def test_unknown_missing_music_warns_and_sound_effect_ids_stay_exact(self):
        ui, r = self.make_ui(music=8222)
        r.read_asset.side_effect = ContentError('APK resource 8222 is missing')
        with patch('pygame.mixer.music') as music, self.assertLogs(level='WARNING') as logs:
            ui._sync_audio()
            ui._sync_audio()
            ui.command(('menu',))
            ui.command(('resume',))
            music.play.assert_not_called()
            music.unpause.assert_not_called()
            r.read_asset.assert_called_once_with(8222)
        self.assertEqual(len(logs.output), 1)
        self.assertIn('Music 8222 cannot be played', logs.output[0])
        r.read_asset.reset_mock(); r.read_asset.side_effect = None
        # The episode SFX bank must never acquire music-cue redirects.
        ui.session.engine.sound_id = 28202
        ui.session.engine.sound_ids = [28202]
        ui.session.engine.sound_serial += 1
        with patch('pygame.mixer.Sound') as sound:
            sound.return_value.get_length.return_value = 1
            ui._sync_audio()
            r.read_asset.assert_called_once_with(28202)
            sound.return_value.play.assert_called_once_with()

    def test_a_short_sound_is_decoded_once_per_episode_and_only_the_last_few_are_kept(self):
        ui, r = self.make_ui(music=8222)
        with patch('pygame.mixer.Sound') as sound:
            sound.return_value.get_length.return_value = 1
            ui._play_sounds([28202])
            ui._play_sounds([28202])
            self.assertEqual(sound.call_count, 1)
            self.assertEqual(sound.return_value.play.call_count, 2)
            for asset in range(ui.SOUNDS_KEPT):         # pushes the oldest out; 28202 was played last before these
                ui._play_sounds([asset])
            sound.reset_mock()
            ui._play_sounds([ui.SOUNDS_KEPT - 1])
            sound.assert_not_called()
            ui._play_sounds([28202])
            self.assertEqual(sound.call_count, 1)
            sound.reset_mock()
            sound.return_value.get_length.return_value = ui.SOUND_KEPT_SECONDS + 1     # long: not worth the memory
            ui._play_sounds([9001])
            ui._play_sounds([9001])
            self.assertEqual(sound.call_count, 2)
            sound.reset_mock()
            sound.return_value.get_length.return_value = 1
            ui.session.resources = Mock(read_asset=Mock(return_value=b'other episode'))     # its ids are its own
            ui._play_sounds([28202])
            self.assertEqual(sound.call_count, 1)

    @unittest.skipUnless(Path('.shs-library/library.json').is_file(), 'user library is not present')
    def test_original_apk_contains_and_plays_every_redirected_track(self):
        import pygame
        from exp_runtime.content import ContentLibrary
        ui, _ = self.make_ui()
        pygame.mixer.init()
        with ContentLibrary(Path('.shs-library')) as lib:
            ui.session.resources = lib.open_episode('Football Star')
            for requested in (8202, 8204, 8206, 8208, 8211, 8213, 8214, 8216, 8218, 8220, 8225):
                with self.subTest(requested=requested), self.assertNoLogs(level='WARNING'):
                    cue = music_cue(requested)
                    # The APK has no standalone alias file. Keep generic
                    # resource reads exact even after implementing playback.
                    with self.assertRaises(ContentError):
                        lib.read_asset(requested)
                    self.assertIn(cue.asset_id, lib.base_members)
                    ui.session.engine.music_id = requested
                    ui._sync_audio()
                    self.assertTrue(pygame.mixer.music.get_busy())
            pygame.mixer.music.stop()
