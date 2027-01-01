"""Data Management (owner, 2026-10-29): its pages, this player's own confirmation windows, and the actions behind them."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from font_file import FONT_FILE


class CustomWindowTests(unittest.TestCase):
    def test_a_window_of_this_players_own_carries_its_text_and_its_buttons_steps(self):
        from exp_runtime.menu_engine import (BACK, CUSTOM_MENUS, ENGINE, MenuEngineData, MenuEngineError,
                                             MenuStack, STYLE_ALERT)
        data = MenuEngineData.__new__(MenuEngineData)
        data.menus, data._actions, data.custom = (), {}, {}
        data.add_window(CUSTOM_MENUS, 'Delete All Saves?', 'Every saved game...', (('No', ((BACK, 0),)),
                                                                                  ('Delete', ((ENGINE, 1000),))))
        menu = data.menu(CUSTOM_MENUS)
        self.assertEqual((menu.title, menu.message, menu.style), ('Delete All Saves?', 'Every saved game...', STYLE_ALERT))
        no, delete = data.items(CUSTOM_MENUS)
        self.assertEqual((no.label, delete.label, delete.steps), ('No', 'Delete', ((ENGINE, 1000),)))
        with self.assertRaises(MenuEngineError):
            data.add_window(5, 'x', 'y', ())                               # a game's own ids are not this player's
        performed = []
        stack = MenuStack(data, performed.append)
        stack.queue(CUSTOM_MENUS)
        stack.press(no)
        self.assertEqual(stack.stack, [])                                  # No steps back
        stack.queue(CUSTOM_MENUS)
        stack.press(delete)
        self.assertEqual(performed, [1000])                                # the verb's action goes to the host
        from exp_runtime.desktop_hd_menu import HdMenuWindows
        windows = HdMenuWindows.__new__(HdMenuWindows)
        self.assertEqual(windows.text_for('Reset Names & Choices?'), 'Reset Names & Choices?')  # text, not a string id

    def test_a_confirmations_yes_runs_its_action_then_shows_what_it_did(self):
        from exp_runtime.application_hd import HdShell
        shell = HdShell.__new__(HdShell)
        shell.data = Mock()
        shell.stack = Mock(stack=[])
        shell.app = SimpleNamespace(_attempt=lambda operation: operation(), state=None)
        notices = []
        shell.notify = lambda title, message: notices.append((title, message))
        shell.confirm('Delete All Saves?', 'Every saved game...', 'Delete', lambda: shell.notify('Saves Deleted', '3'))
        shell.stack.queue.assert_called_once_with(HdShell.CONFIRM_MENU)
        shell.perform(HdShell.CONFIRM_ACTION)
        self.assertEqual(notices, [('Saves Deleted', '3')])
        self.assertIsNone(shell.confirmed)

    def test_a_confirmations_no_can_run_an_action_of_its_own(self):
        # Add Episodes' question about replacing saved episodes goes on either way (owner, 2026-11-06).
        from exp_runtime.application_hd import HdShell
        from exp_runtime.menu_engine import BACK, ENGINE
        shell = HdShell.__new__(HdShell)
        shell.data = Mock()
        shell.stack = Mock(stack=[])
        shell.app = SimpleNamespace(_attempt=lambda operation: operation(), state=None)
        ran = []
        shell.confirm('Replace?', 'Older copies...', 'Replace', lambda: ran.append('yes'), cancel=lambda: ran.append('no'))
        buttons = shell.data.add_window.call_args[0][3]
        self.assertEqual(buttons[0], ('No', ((ENGINE, HdShell.DECLINE_ACTION),)))
        shell.perform(HdShell.DECLINE_ACTION)
        self.assertEqual((ran, shell.confirmed, shell.declined), (['no'], None, None))
        shell.confirm('Delete?', 'x', 'Delete', lambda: None)               # without one, No only closes it
        self.assertEqual(shell.data.add_window.call_args[0][3][0], ('No', ((BACK, 0),)))


class UserFolderTests(unittest.TestCase):
    def test_a_host_names_where_the_players_files_go(self):
        # Android's external files folder (platforms/android.py): a phone's Downloads isn't the app's to write to.
        from unittest.mock import patch
        from exp_runtime.application import Application
        self.assertIn('SHSHD Runtime Backups', str(Application.user_folder('Backups')))
        with patch.object(Application, 'USER_FOLDER_ROOT', 'external'):
            self.assertEqual(Application.user_folder('Backups'), Path('external') / 'SHSHD Runtime Backups')

    def test_a_notice_names_a_folder_as_the_devices_file_app_does(self):
        # (iPad smoke test, 2026-12-03: "Saved to A559DB35-... / Documents / SHSHD Runtime Backups", the container's id)
        from unittest.mock import patch
        from exp_runtime.application import Application
        from exp_runtime.platforms.ios import device_name
        documents = Path('/private/var/mobile/Containers/Data/Application/A559DB35/Documents')
        self.assertEqual(Application.folder_text(Path('/Users/me/Downloads/SHSHD Runtime Backups')),
                         'me / Downloads / SHSHD Runtime Backups')                   # (a computer's, as ever)
        with patch.object(Application, 'USER_FOLDER_ROOT', str(documents)), \
                patch.object(Application, 'USER_FOLDER_SHOWN', f'On My {device_name("iPad11,1")} / SHSHD Runtime'):
            self.assertEqual(Application.folder_text(documents / 'SHSHD Runtime Backups'),
                             'On My iPad / SHSHD Runtime / SHSHD Runtime Backups')
            self.assertEqual(Application.folder_text(Path('/elsewhere/x/y')), 'elsewhere / x / y')


class LibraryActionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def app(self):
        from exp_runtime.application import Application
        from exp_runtime.menu import MenuState
        directory = self.root / 'shs'
        (directory / 'saves').mkdir(parents=True)
        for name in ('a.shs-auto.json', 'a.shs-shot.jpg', 'b.shs-save.json', 'b.shs-auto.json'):
            (directory / 'saves' / name).write_text('{}')
        (directory / 'dtsaves' / 'k').mkdir(parents=True)
        (directory / 'dtsaves' / '1.json.gz').write_bytes(b'')
        (directory / 'dtview').mkdir()
        (directory / 'dtview' / 'k.json').write_text('{}')
        (directory / 'dtview_tree.json').write_text('{}')
        library = SimpleNamespace(directory=directory, episodes=[{'id': 'a'}, {'id': 'b'}], game_id='shs',
                                  select=lambda key: {'id': key})
        (directory / 'player.json').write_text(json.dumps(dict(version=1, music=True, sound=True, selected='a',
                                                               names={'$USR': 'Zoe'})))
        app = Application.__new__(Application)
        app.library, app.game, app.shot_cache, app.selected_game = library, None, {'a': object()}, 'shs'
        app.state = MenuState(library)
        app.state.resume_path = lambda episode: (directory / 'saves' / f'{episode}.shs-auto.json'
                                                 if (directory / 'saves' / f'{episode}.shs-auto.json').exists() else None)
        app.picker = object()
        return app

    def test_delete_save_takes_one_episodes_saves_and_picture_and_leaves_its_tree(self):
        app = self.app()
        app.delete_save('a')
        folder = app.library.directory / 'saves'
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ['b.shs-auto.json', 'b.shs-save.json'])
        self.assertEqual(app.saved, {'b'})
        self.assertNotIn('a', app.shot_cache)
        self.assertTrue((app.library.directory / 'dtview_tree.json').exists())

    def live_game(self, episode):
        """The game a player left for the main menu: it stays alive behind it, and counts as saved."""
        return SimpleNamespace(session=SimpleNamespace(resources=SimpleNamespace(record={'id': episode}), episode_ended=False))

    def test_delete_save_lets_go_of_that_episodes_live_game_too(self):
        # Or Continue would resume it, as if nothing was deleted, and its next autosave would bring the save back.
        app = self.app()
        app.game = self.live_game('a')
        app.refresh_saves()
        self.assertEqual(app.saved, {'a', 'b'})
        app.delete_save('a')
        self.assertIsNone(app.game)
        self.assertEqual(app.saved, {'b'})

    def test_delete_save_leaves_another_episodes_live_game_alone(self):
        app = self.app()
        app.game = game = self.live_game('b')
        app.delete_save('a')
        self.assertIs(app.game, game)
        self.assertEqual(app.saved, {'b'})

    def test_delete_all_saves_lets_go_of_the_live_game_too(self):
        app = self.app()
        app.game = self.live_game('a')
        app.delete_all_saves()
        self.assertIsNone(app.game)
        self.assertEqual(app.saved, set())

    def test_delete_all_saves_of_another_library_leaves_this_ones_live_game_alone(self):
        app = self.app()
        app.game = game = self.live_game('a')
        other = SimpleNamespace(directory=self.root / 'other', game_id='cod', episodes=[])
        (other.directory / 'saves').mkdir(parents=True)
        other_state = SimpleNamespace(ended_saves=set(), finished={'x'}, persist=lambda: None)
        app.delete_all_saves(other, other_state)
        self.assertIs(app.game, game)
        self.assertEqual(other_state.finished, set())                # the finished marks go with the saves

    def test_delete_all_saves_takes_every_save_and_every_tree(self):
        app = self.app()
        title, message = app.delete_all_saves()
        directory = app.library.directory
        self.assertEqual(title, 'Saves Deleted')
        self.assertIn('2 saved games of Surviving High School', message)
        self.assertEqual(list((directory / 'saves').iterdir()), [])
        self.assertFalse((directory / 'dtview_tree.json').exists())          # Football Star's tree is SHS's own
        self.assertFalse((directory / 'dtsaves' / '1.json.gz').exists())
        # `k` is no episode here: its tree waits for it, and only the chooser's Delete All Saves takes it (ROADMAP 3.69)
        self.assertTrue((directory / 'dtsaves' / 'k').is_dir())
        self.assertTrue((directory / 'dtview' / 'k.json').exists())
        self.assertEqual((app.saved, app.picker, app.shot_cache), (set(), None, {}))
        player = json.loads((directory / 'player.json').read_text())
        self.assertEqual((player['names'], player['finished']), ({'$USR': 'Zoe'}, []))
        whole = SimpleNamespace(**vars(app.library))                         # the chooser's: a copy of its own
        app.delete_all_saves(whole, app.state)
        for name in ('saves', 'dtsaves', 'dtview', 'dtview_tree.json'):
            self.assertFalse((directory / name).exists(), name)

    def test_delete_all_saves_in_a_game_takes_that_games_alone(self):
        # Owner, 2026-12-09 (ROADMAP 3.69): Delete All Saves in High School Story left SHS's saves alone.
        app = self.app()
        app.library.episodes = [{'id': 'a'}, {'id': 'b', 'pack_id': 31650, 'legacy': True}]
        app.game_view = dict(key='shs/hss', sub='hss', title='High School Story', packs=frozenset({31650}))
        directory = app.library.directory
        app.state.finished, app.state.trophies = {'a', 'b'}, {'a', 'b'}
        app.state.played = {'a': 1.0, 'b': 2.0}
        title, message = app.delete_all_saves()
        self.assertIn('1 saved game of High School Story', message)
        self.assertEqual(sorted(path.name for path in (directory / 'saves').iterdir()), ['a.shs-auto.json', 'a.shs-shot.jpg'])
        self.assertTrue((directory / 'dtview_tree.json').exists())          # SHS's Football Star tree stays
        self.assertEqual((app.state.finished, app.state.trophies, app.state.played), ({'a'}, {'a'}, {'a': 1.0}))

    def test_delete_all_saves_takes_the_trophies_too(self):
        # Owner, 2026-11-28 (C4).
        app = self.app()
        app.state.trophies, app.state.chapter_trophies = {'a'}, {'b': {25003}}
        app.delete_all_saves()
        player = json.loads((app.library.directory / 'player.json').read_text())
        self.assertEqual((player['trophies'], player['chapter_trophies']), ([], {}))

    def test_delete_all_saves_takes_recently_playeds_times_too(self):
        # Owner, 2026-11-29 (F3): a fresh start reads every episode as not played yet.
        app = self.app()
        app.state.played = {'a': 10.0}
        app.delete_all_saves()
        self.assertEqual(json.loads((app.library.directory / 'player.json').read_text())['played'], {})

    def test_an_episode_unmarked_as_finished_loses_its_trophy(self):
        # Owner, 2026-11-28 (C4): Mark as Finished, unticked, takes the trophy (and a bundle's chapters) with it.
        app = self.episode_app()
        app.state.finished, app.state.trophies, app.state.chapter_trophies = {'a', 'f'}, {'a', 'f'}, {'f': {25003}}
        app.mark_read(app.library, {'a'})
        self.assertEqual((app.state.finished, app.state.trophies, app.state.chapter_trophies), ({'a'}, {'a'}, {}))

    def test_mark_trophies_lists_the_scored_episodes_and_a_trophy_finishes_one(self):
        # Owner, 2026-11-28 (C4): trophies by hand, apart from Mark as Finished; a ticked episode is finished too, and a
        # ticked bundle has every chapter. Only episodes that can earn a trophy are listed (TROPHY), and any that have one.
        app = self.episode_app()
        app.library.episodes += [dict(id='s', sha256='s', titles=['Set 10'], name='Set_10.exp', file='content/s.exp'),
                                 dict(id='d', sha256='d', titles=['Dog Days'], name='1_2_Dog_Days.exp', file='content/d.exp')]
        self.assertEqual(app.choice_allowed('mark_trophies'), {'s', 'd', 'f'})   # (Football Star: a 3.52 trophy)
        app.state.trophies = {'a'}                                         # (one with a trophy it can't earn today)
        self.assertEqual(app.choice_allowed('mark_trophies'), {'s', 'd', 'f', 'a'})
        title, text = app.mark_trophies(app.library, {'s', 'd'})
        from exp_runtime.score_lines_data import CHAPTERS
        self.assertEqual((title, text), ('Trophies Marked', '2 episodes have a trophy.'))
        self.assertEqual(app.state.trophies, {'s', 'd'})                  # 'a' was listed and left unticked
        self.assertEqual(app.state.finished, {'s', 'd'})
        self.assertEqual(app.state.chapter_trophies, {'s': set(CHAPTERS['Set_10.exp'])})
        self.assertEqual(app.mark_trophies(app.library, {'s', 'd'})[1], 'Nothing changed.')
        app.mark_trophies(app.library, set())
        self.assertEqual((app.state.trophies, app.state.chapter_trophies, app.state.finished), (set(), {}, {'s', 'd'}))

    def test_reset_names_empties_the_tables(self):
        app = self.app()
        app.state.name_sets['new_rules'] = {'$Emily': 'Em'}
        app.reset_names()
        data = json.loads((app.library.directory / 'player.json').read_text())
        # In SHS, SHS's own table alone: New Rules' is New Rules' (owner, 2026-12-09; ROADMAP 3.69)
        self.assertEqual((data['names'], data['name_sets']), ({}, {'new_rules': {'$Emily': 'Em'}}))
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        app.library.episodes.append({'id': 'n', 'pack_id': 31300, 'legacy': True})
        app.state.names['$USR'] = 'Zoe'
        title, text = app.reset_names()
        self.assertEqual((app.state.names, app.state.name_sets), ({'$USR': 'Zoe'}, {'new_rules': {}}))
        self.assertIn('New Rules', text)
        whole = SimpleNamespace(**vars(app.library))                         # the chooser's: every table
        app.state.name_sets['new_rules']['$Emily'] = 'Em'
        app.state.library = whole
        app.reset_names(app.state)
        self.assertEqual((app.state.names, app.state.name_sets), ({}, {'new_rules': {}}))

    def reset_app(self):
        from exp_runtime.settings import AppSettings
        app = self.app()
        app.settings = AppSettings(self.root / 'settings.json')
        app.state.shared = app.settings
        app.settings.set_start_in('cod')
        app.settings.set_update_check(False)
        app.apply_hires_portraits = app.sync_controller = app.menu_music_changed = lambda *a, **k: None
        app.set_update_check = app.settings.set_update_check
        app.own_title_tune = lambda: 'shs'
        app.state.use_game('shs')
        return app

    def test_reset_settings_in_a_game_asks_which_and_keeps_the_rest(self):
        # Owner, 2026-12-09 (ROADMAP 3.69): This Game's Settings, Shared Settings or Both; Start In, the folders and
        # Check for Updates are the chooser's to reset.
        from exp_runtime.menu import PER_GAME_PREFERENCES, preference_defaults
        defaults = preference_defaults()
        app = self.reset_app()
        app.state.autoplay, app.state.music_volume, app.state.warp_unlocked = True, 10, True
        app.state.choice_hints, app.state.skip_minigames = True, True
        app.state.persist()
        app.settings.set_game_preferences('cod', dict(choice_hints=True))   # another game's own
        title, text = app.reset_settings('game')
        self.assertIn("Surviving High School's own settings", text)
        self.assertEqual((app.state.choice_hints, app.state.skip_minigames), (defaults['choice_hints'], defaults['skip_minigames']))
        self.assertEqual((app.state.autoplay, app.state.music_volume), (True, 10))      # the shared ones stay
        self.assertEqual(app.settings.per_game['shs']['choice_hints'], defaults['choice_hints'])
        app.state.choice_hints = True
        app.reset_settings('shared')
        self.assertEqual((app.state.autoplay, app.state.music_volume), (defaults['autoplay'], defaults['music_volume']))
        self.assertTrue(app.state.choice_hints)                                      # the game's own stay
        app.state.autoplay = True
        app.reset_settings('both')
        shared = {key for key in defaults if key not in PER_GAME_PREFERENCES}
        self.assertEqual({key: getattr(app.state, key) for key in shared}, {key: defaults[key] for key in shared})
        self.assertEqual((app.state.choice_hints, app.state.ch_dialogue), (defaults['choice_hints'], 'off'))
        self.assertTrue(app.state.warp_unlocked)                           # a game's own progress stays
        self.assertEqual((app.settings.start_in, app.settings.check_for_updates), ('cod', False))
        self.assertEqual(app.settings.per_game['cod'], dict(choice_hints=True))      # other games' own stay
        self.assertEqual(app.settings.preferences['music_volume'], 50)

    def test_the_choosers_reset_settings_puts_back_everything(self):
        from exp_runtime.desktop_app_hd import AppOptions
        from exp_runtime.menu import preference_defaults
        app = self.reset_app()
        app.settings.set_game_preferences('cod', dict(choice_hints=True))
        app.settings.set_preferences(dict(autoplay=True))
        options = AppOptions.__new__(AppOptions)
        notices = []
        options.app, options.notice = app, lambda *a: notices.append(a)
        app.shape_window = lambda: None
        options.reset()
        self.assertEqual(app.settings.per_game, {})
        self.assertEqual(app.settings.preferences['autoplay'], preference_defaults()['autoplay'])
        self.assertEqual((app.settings.start_in, app.settings.check_for_updates), ('auto', True))
        self.assertEqual(notices[0][0], 'Settings Reset')

    def test_reset_settings_page_offers_three_choices_then_confirms(self):
        from exp_runtime.application_hd import HdShell
        shell = HdShell.__new__(HdShell)
        app = self.reset_app()
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        shell.app = app
        shown, asked = [], []
        shell.pause = SimpleNamespace(show_rows=lambda *args, **kwargs: shown.append((args, kwargs)))
        shell.confirm = lambda title, message, verb, run: asked.append((title, message, run))
        HdShell.activate(shell, ('pause_action', 'reset_settings'))
        (screen, title, rows, parent), kwargs = shown[0]
        # (v1.2.1 smoke test: its Back went to 'data', which isn't a page, and drawing it stopped the app)
        self.assertEqual((screen, parent), ('data:reset_settings', 'options:data'))
        from exp_runtime.desktop_pause_hd import DATA_TITLES, PAGES
        self.assertTrue(parent in DATA_TITLES or parent in PAGES or parent.startswith('options'))
        self.assertEqual([label for _, label in rows], ["This Game's Settings", 'Shared Settings', 'Both'])
        self.assertIn("New Rules' own settings", kwargs['text'])
        HdShell.activate(shell, ('pause_action', rows[0][0]))
        self.assertEqual(asked[0][0], 'Reset Settings?')
        self.assertIn("New Rules' own settings", asked[0][1])

    def test_storage_counts_each_part_of_the_folder(self):
        app = self.app()
        directory = app.library.directory
        (directory / 'content').mkdir()
        (directory / 'content' / 'e.exp').write_bytes(b'x' * 3000)
        (directory / 'content' / 'g.apk').write_bytes(b'x' * 2_500_000)
        (directory / 'thumbs').mkdir()
        (directory / 'thumbs' / 'a.jpg').write_bytes(b'x' * 1500)
        lines = app.storage_text(app.library).split('\n')
        self.assertIn('Episodes: 3.0 KB', lines)
        self.assertIn('Game apps: 2.5 MB', lines)
        self.assertIn('Previews: 1.5 KB', lines)
        self.assertTrue(any(line.startswith('Total: 2.5 MB') for line in lines))
        self.assertTrue(any(line.startswith('Free on this drive: ') for line in lines))

    def test_verify_removes_a_damaged_episode_and_names_what_is_wrong(self):
        import hashlib
        app = self.app()
        directory = app.library.directory
        (directory / 'content').mkdir()
        good, bad = b'good episode', b'damaged episode'
        (directory / 'content' / 'good.exp').write_bytes(good)
        (directory / 'content' / 'bad.exp').write_bytes(bad)
        sha = lambda data: hashlib.sha256(data).hexdigest()
        app.library.manifest = {'apk': dict(file='content/game.apk', sha256=sha(b'app'))}   # missing
        app.library.episodes = [dict(id='g', titles=['Good'], file='content/good.exp', sha256=sha(good)),
                                dict(id='b', titles=['Bad'], file='content/bad.exp', sha256=sha(b'what it was'))]
        app.library.restore_builtin_episodes = lambda: 0
        checked, missing, damaged, restored = app.verify_library(app.library)
        self.assertEqual((checked, missing, damaged, restored), (3, ['The Android app'], ['Bad'], 0))
        self.assertFalse((directory / 'content' / 'bad.exp').exists())      # adding it again restores it
        self.assertTrue((directory / 'content' / 'good.exp').exists())
        app.shell = SimpleNamespace(pause=Mock(), notify=Mock())
        app.verify_report((checked, missing, damaged, restored))
        screen, title, body, parent = app.shell.pause.show_text.call_args.args
        self.assertEqual((screen, title, parent), ('data:verify', 'Verify Library', 'data:library'))
        self.assertIn('Damaged: Bad', body)
        self.assertIn('importing the game again', body)
        app.verify_report((3, [], [], 1))
        title, message = app.shell.notify.call_args.args
        self.assertEqual(title, 'Library Verified')
        self.assertIn('1 built-in episode was restored', message)

    def test_rebuild_previews_draws_every_preview_again(self):
        from unittest.mock import patch
        app = self.app()
        thumbs = app.library.directory / 'thumbs'
        thumbs.mkdir()
        (thumbs / 'a.jpg').write_bytes(b'old')
        (thumbs / 'b.none').write_bytes(b'4')
        with patch('exp_runtime.application.PickerModel', lambda library: SimpleNamespace(records=['a', 'b'])), \
                patch('exp_runtime.episode_thumbnails.ensure', lambda library, records, progress: len(records)):
            self.assertEqual(app.rebuild_previews(app.library), 2)
        self.assertFalse(thumbs.exists())

    def episode_app(self):
        """self.app() with three episode records: one imported, one built in, one inside the game's package."""
        app = self.app()
        app.library.episodes = [dict(id='a', sha256='a', titles=['A'], name='A.exp', file='content/a.exp'),
                                dict(id='f', sha256='f', titles=['Football Star'], name='Football_Star.exp',
                                     file='content/f.exp', builtin='football-star'),
                                dict(id='p', sha256='p', titles=['P'], name='P.exp', apk_member='assets/P.exp')]
        app.library.select = lambda key: next(r for r in app.library.episodes if r['id'] == key)
        from exp_runtime.content import ContentLibrary
        app.library.forget_episode_files = lambda record: ContentLibrary.forget_episode_files(app.library, record)
        return app

    def test_each_episode_list_offers_the_episodes_it_can_act_on(self):
        app = self.episode_app()
        directory = app.library.directory
        self.assertEqual(app.choice_allowed('delete_episodes'), {'a'})         # not built in, not in the package
        self.assertEqual(app.choice_allowed('export_episodes'), {'a', 'f', 'p'})
        self.assertEqual(app.choice_allowed('reset_trees'), {'f'})             # dtview_tree.json + dtsaves/1.json.gz
        (directory / 'dtview' / 'a.json').write_text('{}')
        self.assertEqual(app.choice_allowed('reset_trees'), {'a', 'f'})
        app.game = SimpleNamespace(session=SimpleNamespace(resources=SimpleNamespace(record={'id': 'a'})))
        self.assertEqual(app.choice_allowed('delete_episodes'), set())         # the one being played stays
        self.assertEqual(app.choice_allowed('mark_read'), {'a', 'f', 'p'})     # Mark as Finished: every episode

    def test_mark_as_finished_sets_the_finished_marks_to_the_ticked_episodes(self):
        """Owner, 2026-11-21: Mark as Finished sets the lists' green icon. Ticked ones become finished, unticked ones (and
        their older copies' marks) stop being finished; the marks are kept at once."""
        app = self.episode_app()
        app.library.episodes[0]['carries'] = ['old-a']                       # a newer copy of an episode read before
        app.state.finished = {'old-a', 'p'}
        self.assertEqual(app.finished_ids(), {'a', 'p'})                    # what the list starts with ticked
        title, text = app.mark_read(app.library, {'f'})
        self.assertEqual(app.state.finished, {'f'})
        self.assertEqual((title, text), ('Episodes Marked', '1 episode is marked as finished.'))
        saved = json.loads((app.library.directory / 'player.json').read_text())
        self.assertEqual(saved['finished'], ['f'])
        self.assertEqual(app.mark_read(app.library, {'f'})[1], 'Nothing changed.')
        app.mark_read(app.library, set())                                    # none ticked: none finished
        self.assertEqual(app.state.finished, set())

    def test_in_a_game_the_episode_lists_and_marks_are_that_games(self):
        """Owner, 2026-12-09 (ROADMAP 3.69): the Episodes page's lists in an add-on game list its episodes alone, and
        Mark as Finished leaves every other game's marks as they were."""
        app = self.episode_app()
        app.library.episodes.append({'id': 'n', 'sha256': 'n', 'pack_id': 31300, 'legacy': True, 'file': 'n.exp',
                                     'follows': ['old-n']})
        self.assertNotIn('n', app.choice_allowed('export_episodes'))           # SHS's lists: its own episodes
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        self.assertEqual(app.choice_allowed('export_episodes'), {'n'})
        self.assertEqual(app.choice_allowed('mark_read'), {'n'})
        self.assertEqual(app.choice_allowed('reset_trees'), set())             # Football Star's tree is SHS's
        app.state.finished = {'a', 'p', 'old-n'}
        app.mark_read(app.library, set())                                    # New Rules' unticked: SHS's stay
        self.assertEqual(app.state.finished, {'a', 'p'})
        app.mark_read(app.library, {'n'})
        self.assertEqual(app.state.finished, {'a', 'p', 'n'})
        self.assertIn('New Rules', app.data_title('delete_episodes'))

    def test_split_packs_is_offered_in_shs_or_cod_itself_alone(self):
        app = self.app()
        app.splits_packs = lambda game: True
        app._split_offer = (getattr(app.library, 'manifest', None), True)
        app.library.manifest = app._split_offer[0]
        self.assertTrue(app.split_packs_offered())
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        self.assertFalse(app.split_packs_offered())

    def test_add_content_copies_fonts_into_the_library_and_names_them(self):
        """Owner, 2026-11-21: Add Content takes fonts too, as Bulk Import copies them."""
        app = self.app()
        font = self.root / 'trebucbd.ttf'
        font.write_bytes(FONT_FILE)
        jobs = []
        app.executor = SimpleNamespace(submit=lambda work, *args, **kwargs: jobs.append((work, args)) or 'job')
        app.library.add_episodes = Mock(return_value=0)
        app.add_episode_files([font])
        self.assertEqual((app.library.directory / 'fonts' / 'trebucbd.ttf').read_bytes(), FONT_FILE)
        self.assertEqual(jobs[0][0](), 0)                                    # nothing for the library to read
        app.library.add_episodes.assert_not_called()
        self.assertEqual(app.added_text(0), 'Added 1 font. The font is used once the game is reopened.')
        story = self.root / 'story.exp'
        story.write_bytes(b'x')
        app.add_episode_files([story, font])
        self.assertEqual(jobs[1][1][0], [story])                             # the library gets the episode alone
        app.add_episode_files([story], replace_saved=True)                   # "Replace Saved Episodes?" runs again
        self.assertEqual(app.fonts_added, 1)
        bad = self.root / 'letter.ttf'
        bad.write_bytes(b'a letter')
        app.add_episode_files([bad, font])
        self.assertEqual((app.fonts_added, app.fonts_refused), (1, ['letter.ttf']))
        self.assertFalse((app.library.directory / 'fonts' / 'letter.ttf').exists())

    def test_reopen_opens_the_same_game_again(self):
        """Add Content's font notice offers Reopen: the game's library closes and opens again, as Switch Game does."""
        app = self.app()
        app.shell, app._switch_to = None, Mock()
        app.reopen_game()
        app._switch_to.assert_called_once_with('shs')
        app.shell = SimpleNamespace(fading=False, leave=Mock())
        app.screen = 'main'
        app.reopen_game()                                                    # the main menu fades out first
        app.shell.leave.call_args[0][0]()
        self.assertEqual(app._switch_to.call_count, 2)

    def test_reset_trees_clears_football_stars_tree_but_not_the_others_folders(self):
        app = self.episode_app()
        directory = app.library.directory
        title, message = app.reset_trees(app.library, {'f'})
        self.assertEqual(title, 'Trees Reset')
        self.assertFalse((directory / 'dtview_tree.json').exists())
        self.assertFalse((directory / 'dtsaves' / '1.json.gz').exists())
        self.assertTrue((directory / 'dtsaves' / 'k').is_dir())               # another episode's scenes
        (directory / 'dtsaves' / 'a').mkdir()
        (directory / 'dtview' / 'a.json').write_text('{}')
        app.reset_trees(app.library, {'a'})
        self.assertFalse((directory / 'dtsaves' / 'a').exists())
        self.assertFalse((directory / 'dtview' / 'a.json').exists())
        self.assertTrue((directory / 'dtsaves' / 'k').is_dir())

    def test_delete_episodes_takes_their_saves_previews_and_trees(self):
        app = self.episode_app()
        directory = app.library.directory
        (directory / 'thumbs').mkdir()
        (directory / 'thumbs' / 'a.jpg').write_bytes(b'')
        (directory / 'saves' / 'a.shs-save.json').write_text('{}')
        (directory / 'dtview' / 'a.json').write_text('{}')
        removed = []
        app.library.remove_episodes = lambda ids: removed.extend(ids) or len(ids)
        title, message = app.delete_episodes(app.library, {'a'})
        self.assertEqual((title, removed), ('Episodes Deleted', ['a']))
        self.assertEqual(sorted(p.name for p in (directory / 'saves').iterdir()), ['b.shs-auto.json', 'b.shs-save.json'])
        self.assertFalse((directory / 'thumbs' / 'a.jpg').exists())
        self.assertFalse((directory / 'dtview' / 'a.json').exists())
        self.assertTrue((directory / 'dtview_tree.json').exists())             # Football Star's tree stays

    def test_export_copies_each_file_under_its_own_name_without_overwriting_another(self):
        app = self.episode_app()
        folder = self.root / 'exports'
        app.export_folder = lambda library=None: folder
        app.library.episode_bytes = lambda record: record['id'].encode()
        folder.mkdir()
        (folder / 'A.exp').write_bytes(b'someone else')
        title, message = app.export_episodes(app.library, {'a', 'p'})
        self.assertEqual(title, 'Episodes Exported')
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()},
                         {'A.exp': b'someone else', 'A (2).exp': b'a', 'P.exp': b'p'})
        app.export_episodes(app.library, {'a'})                                # the same file again: no third copy
        self.assertEqual(len(list(folder.iterdir())), 3)

    def test_back_up_then_restore_brings_back_the_saves_and_names_and_keeps_the_newer_progress(self):
        app = self.episode_app()
        app.library.game_id = 'shs'
        app.backup_folder = lambda: self.root / 'backups'
        app.shell = SimpleNamespace(notify=Mock(), pause=Mock())
        directory = app.library.directory
        app.state.names['$USR'] = 'Zoe'
        path, manifest = app.back_up_progress(app.library, app.player_data())
        self.assertEqual([entry['id'] for entry in manifest['saved']], ['a', 'b'])
        app.backed_up((path, manifest))
        self.assertIn('2 saved games', app.shell.notify.call_args.args[1])
        app.backed_up((path, dict(manifest, trees=3)))             # (roadmap 9.11: the trees named when it has them)
        self.assertIn('2 saved games of Surviving High School, the Decision Trees and the names', app.shell.notify.call_args.args[1])
        self.assertNotIn('Removing the app', app.shell.notify.call_args.args[1])
        # (audit W2, M1: a phone's and a tablet's Backups folder is the app's own, and goes with it)
        from exp_runtime.application import Application
        for root, warned in ((self.root, True), (self.root / 'elsewhere', False)):
            with patch.object(Application, 'USER_FOLDER_ROOT', str(root)):
                app.backed_up((path, manifest))
            self.assertEqual('Removing the app deletes this folder too' in app.shell.notify.call_args.args[1], warned)
        # (owner, 2026-12-29: there, Save a Copy puts it somewhere that stays)
        app.shell.confirm, app.copy_out = Mock(), Mock()
        with patch.object(Application, 'USER_FOLDER_ROOT', str(self.root)):
            app.backed_up((path, manifest))
        self.assertEqual((app.shell.confirm.call_args.args[2], app.shell.confirm.call_args.kwargs), ('Save a Copy', dict(decline='OK')))
        app.shell.confirm.call_args.args[3]()
        app.copy_out.assert_called_once_with(path)
        app.backed_up((path, manifest))                             # (a folder that stays: no offer)
        self.assertEqual(app.shell.confirm.call_count, 1)
        # Newer progress: a save deleted, a name changed.
        app.delete_save('a')
        app.state.names['$USR'] = 'Max'
        app.show_backups()
        screen, title, rows, parent = app.shell.pause.show_rows.call_args.args
        self.assertEqual((screen, title, parent, len(rows)), ('data:restore', 'Restore Progress', 'data:progress', 1))
        self.assertTrue(rows[0][1].endswith(': whole library'))             # (in a game: ROADMAP 3.69)
        self.assertTrue(app.backup_label(manifest).endswith(': 2 saves'))
        result = app._restore(app.library, app.backup_choices[rows[0][0]], app.player_data())
        app.progress_restored(result)
        self.assertTrue((directory / 'saves' / 'a.shs-auto.json').exists())
        self.assertEqual(app.state.names['$USR'], 'Zoe')
        self.assertEqual(json.loads((directory / 'player.json').read_text())['names'], {'$USR': 'Zoe'})
        self.assertEqual(app.saved, {'a'})                                   # of this library's episodes
        self.assertIn('1 more wait', app.shell.notify.call_args.args[1])     # 'b' is no episode of this library
        labels = [app.backup_label(m) for _, m in app.backups()]
        self.assertEqual(len(labels), 2)
        self.assertTrue(labels[0].endswith('(before restore)'))              # the newer progress, kept

    def test_a_copy_saved_elsewhere_comes_back_through_choose_file(self):
        import shutil
        from exp_runtime.content import ContentError
        app = self.game_backup_app()
        app.file_picker, app.message, app.job, app.import_target = Mock(), '', None, None
        app.show_backups()                              # (a fresh install: nothing here, and the page opens all the same)
        page = app.shell.pause.show_rows.call_args
        self.assertEqual((page.args[2], page.kwargs['action']), ([], ('restore_file', 'Choose File')))
        self.assertIn('no backups', page.kwargs['text'])
        path, _manifest = app.back_up_progress(app.library, app.player_data())
        away = self.root / 'away'
        away.mkdir()
        copy = Path(shutil.move(path, away / path.name))
        with patch('pygame.key.stop_text_input'):
            app.choose_backup()
        app.file_picker.assert_called_once_with('backup')
        app.import_paths([copy])
        self.assertEqual(path.read_bytes(), copy.read_bytes())
        self.assertEqual(len(app.shell.pause.show_rows.call_args.args[2]), 1)
        self.assertIsNone(app.shell.pause.show_rows.call_args.kwargs['text'])
        self.assertEqual(app.message, '')
        app.import_paths([copy])                        # picked as content: it is known for what it is, and not copied again
        self.assertIn('is a progress backup', app.message)
        self.assertEqual(len(list(app.backup_folder().iterdir())), 1)
        # An older one than the page's eight is on it all the same (audit FXE-5).
        found = [(Path(f'{n}.zip'), {}) for n in range(12)]
        self.assertEqual([p.stem for p, _ in app.newest_backups(found)], list('01234567'))
        self.assertEqual([p.stem for p, _ in app.newest_backups(found, Path('9.zip'))], [*'0123456', '9'])
        self.assertEqual([p.stem for p, _ in app.newest_backups(found, Path('3.zip'))], list('01234567'))
        other = away / 'episodes.zip'
        other.write_bytes(b'PK')
        app.import_target = app.BACKUP
        with self.assertRaisesRegex(ContentError, 'Choose one progress backup'):
            app.import_paths([other])
        self.assertIsNone(app.import_target)

    def game_backup_app(self):
        """episode_app with a New Rules episode `n` (a save, a name, a finished mark) and SHS's own progress."""
        app = self.episode_app()
        app.library.game_id = 'shs'
        app.backup_folder = lambda: self.root / 'backups'
        app.chosen_folder = lambda key: None
        app.shell = SimpleNamespace(notify=Mock(), pause=Mock(), confirm=Mock())
        app.library.episodes.append(dict(id='n', sha256='n', titles=['N'], name='N.exp', file='content/n.exp',
                                         pack_id=31300, legacy=True))
        directory = app.library.directory
        (directory / 'saves' / 'n.shs-auto.json').write_text('{"then": 1}')
        app.state.names['$USR'] = 'Zoe'
        app.state.name_sets['new_rules'] = {'$Emily': 'Em'}
        app.state.finished, app.state.played = {'a', 'n'}, {'a': 1.0, 'n': 2.0}
        return app

    def test_a_games_backup_holds_that_game_alone_and_restores_it_alone(self):
        # Owner, 2026-12-09 (ROADMAP 3.69): Back Up / Restore Progress in a game are that game's.
        import zipfile
        from exp_runtime.progress_bundle import BundleError, GAME_VERSION, read_manifest, restore_bundle
        app = self.game_backup_app()
        directory = app.library.directory
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        scope = app.data_scope('back_up')
        path, manifest = app.back_up_progress(app.library, app.player_data(scope=scope), scope=scope)
        self.assertTrue(path.name.startswith('New Rules '))
        self.assertEqual((manifest['version'], manifest['scope'], manifest['packs']), (GAME_VERSION, 'shs/nr', [31300]))
        self.assertEqual([entry['id'] for entry in manifest['saved']], ['n'])
        with zipfile.ZipFile(path) as bundle:
            self.assertEqual([name for name in bundle.namelist() if '/' in name], ['saves/n.shs-auto.json'])
            player = json.loads(bundle.read('player.json'))
        self.assertEqual((player['names'], player['name_sets'], player['finished']),
                         ({}, {'new_rules': {'$Emily': 'Em'}}, ['n']))
        self.assertNotIn('warp_unlocked', player)                           # (Football Star's: SHS's own)
        with self.assertRaises(BundleError):                                 # never swapped in as a whole library's
            restore_bundle(directory, path, 'shs')
        # Newer progress in both games: a New Rules save made since, its name changed; SHS's save deleted and name too.
        (directory / 'saves' / 'n.shs-save.json').write_text('{"since": 1}')
        (directory / 'saves' / 'n.shs-auto.json').write_text('{"now": 1}')
        app.state.name_sets['new_rules']['$Emily'] = 'X'
        app.state.finished.discard('n')
        app.delete_save('a')
        app.state.names['$USR'] = 'Max'
        app.show_backups()
        rows = app.shell.pause.show_rows.call_args.args[2]
        self.assertEqual(len(rows), 1)
        app.restore_progress(rows[0][0])
        self.assertIn('of New Rules will be replaced', app.shell.confirm.call_args.args[1])
        result = app._restore(app.library, app.backup_choices[rows[0][0]], app.player_data(scope=scope), None, scope)
        app.progress_restored(result)
        self.assertEqual(json.loads((directory / 'saves' / 'n.shs-auto.json').read_text()), {'then': 1})
        self.assertFalse((directory / 'saves' / 'n.shs-save.json').exists())    # made since: gone with the rest
        self.assertFalse((directory / 'saves' / 'a.shs-auto.json').exists())    # SHS's stays as it is now
        self.assertEqual((app.state.names, app.state.name_sets['new_rules']), ({'$USR': 'Max'}, {'$Emily': 'Em'}))
        self.assertEqual((app.state.finished, app.state.played), ({'a', 'n'}, {'a': 1.0, 'n': 2.0}))
        before = [m for _, m in app.backups() if m.get('note') == 'before restore']
        self.assertEqual((len(before), before[0]['scope']), (1, 'shs/nr'))   # the newer progress, kept as its own

    def test_a_game_restores_its_part_of_a_whole_backup_and_the_chooser_lists_whole_ones(self):
        from exp_runtime.desktop_app_hd import AppOptions
        app = self.game_backup_app()
        directory = app.library.directory
        whole, _ = app.back_up_progress(app.library, app.player_data())
        app.state.name_sets['new_rules']['$Emily'] = 'X'
        app.state.names['$USR'] = 'Max'
        (directory / 'saves' / 'n.shs-auto.json').unlink()
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        scope = app.data_scope('restore')
        own, _ = app.back_up_progress(app.library, app.player_data(scope=scope), scope=scope)
        app.show_backups()
        labels = [label for _, label in app.shell.pause.show_rows.call_args.args[2]]
        self.assertEqual(len(labels), 2)
        self.assertTrue(labels[1].endswith(': whole library'))
        app.restore_progress('restore:1')
        self.assertIn("its part of New Rules; the other games' stay", app.shell.confirm.call_args.args[1])
        app.progress_restored(app._restore(app.library, whole, app.player_data(scope=scope), None, scope))
        self.assertTrue((directory / 'saves' / 'n.shs-auto.json').exists())
        self.assertEqual((app.state.names['$USR'], app.state.name_sets['new_rules']), ('Max', {'$Emily': 'Em'}))
        options = AppOptions.__new__(AppOptions)
        options.app = app
        listed = {path for path, _ in options.backups()}
        self.assertIn(whole, listed)
        self.assertNotIn(own, listed)                                        # a game's own: restored in that game

    def test_a_backup_from_a_newer_version_is_listed_greyed_with_why(self):
        # Audit SYNC-9: it was left out of the list without a word.
        from datetime import datetime
        import zipfile
        from exp_runtime.desktop_app_hd import AppOptions
        app = self.game_backup_app()
        folder = self.root / 'backups'
        folder.mkdir()

        def put(name, **manifest):
            with zipfile.ZipFile(folder / name, 'w') as bundle:
                bundle.writestr('manifest.json', json.dumps(manifest))
        year = datetime.now().year + 1                                      # (this year's isn't shown)
        put('newer.zip', format='shshd-progress', version=99, game='shs', created=f'{year}-01-02T03:04:05', saved={'odd': 1})
        put('other game.zip', format='shshd-progress', version=99, game='cod', created=5)
        put('someone else.zip', format='their own', version=99, game='shs')
        (folder / 'broken.zip').write_bytes(b'PK')
        app.show_backups()                                                  # (the newer one alone: still a page)
        rows = app.shell.pause.show_rows.call_args.args[2]
        self.assertEqual([(row[0], row[2]) for row in rows], [('restore_newer', 'off')])
        self.assertIn(f'Jan 2, {year}, 3:04 AM', rows[0][1])
        self.assertIn('newer version', rows[0][3])
        own, _ = app.back_up_progress(app.library, app.player_data())
        app.show_backups()
        rows = app.shell.pause.show_rows.call_args.args[2]
        self.assertEqual([row[0] for row in rows], ['restore:0', 'restore_newer'])
        self.assertEqual([path for path, _ in app.backups()], [own])        # (never among those that can be restored)
        options = AppOptions.__new__(AppOptions)
        options.app, options.menu = app, Mock()
        options.show_backups()
        rows = options.menu.show_rows.call_args.args[2]
        self.assertEqual([row[0] for row in rows], ['restore:0', 'restore_newer', 'restore_newer'])     # (both games')
        self.assertEqual(rows[2][1], 'an unknown date')

    def test_a_sync_from_a_game_sends_and_takes_that_game_alone(self):
        # Owner, 2026-12-09 (ROADMAP 3.69): Sync in a game is that game's; the receiver keeps its other games as they are.
        import zipfile
        from exp_runtime.data_scope import scope_hello
        from exp_runtime.sync_flow import ReceiveHost, SendProvider, SyncFlow
        app = self.game_backup_app()
        directory = app.library.directory
        app.library.addons = []
        app.library_path = lambda game: directory
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        scope = app.data_scope('sync_send')
        provider = SendProvider(app, ['progress', 'names', 'episodes'], ['shs'], scope)
        self.assertEqual(provider.offer(['shs']), {'shs': ['n']})          # (not SHS's own 'a')
        self.assertEqual(provider.player['name_sets'], {'new_rules': {'$Emily': 'Em'}})
        self.assertEqual((provider.player['names'], provider.player['finished']), ({}, ['n']))
        items = provider.items(['shs'], {}, {})
        with zipfile.ZipFile(items[0][2]) as bundle:
            self.assertEqual([name for name in bundle.namelist() if '/' in name], ['saves/n.shs-auto.json'])
        stage = self.root / 'stage' / 'shs'
        stage.mkdir(parents=True)
        (stage / 'progress.zip').write_bytes(items[0][2].read_bytes())
        # The receiver (this library again, its progress changed since): a New Rules save made since, other names.
        (directory / 'saves' / 'n.shs-save.json').write_text('{}')
        (directory / 'saves' / 'n.shs-auto.json').write_text('{"now": 1}')
        app.state.name_sets['new_rules']['$Emily'] = 'X'
        app.state.names['$USR'] = 'Max'
        app.state.finished = {'a'}
        app.game_view = None                                               # (it receives in SHS itself, or anywhere)
        flow = SyncFlow(app)
        hello = dict(categories=['progress', 'names'], backup=False, scope=scope_hello(scope))    # (backed up all the same)
        self.assertEqual(ReceiveHost(flow).apply(hello, self.root / 'stage', ['shs']),
                         'New Rules: 1 saved game and the names were synced.')
        player, options, sent = flow.pending['shs']
        from exp_runtime.data_scope import sent_scope
        flow.apply(player, options, app.state, sent_scope(app.library, sent))
        self.assertEqual(json.loads((directory / 'saves' / 'n.shs-auto.json').read_text()), {'then': 1})
        self.assertFalse((directory / 'saves' / 'n.shs-save.json').exists())
        self.assertTrue((directory / 'saves' / 'b.shs-auto.json').exists())     # SHS's stay
        self.assertEqual((app.state.names['$USR'], app.state.name_sets['new_rules']), ('Max', {'$Emily': 'Em'}))
        self.assertEqual(app.state.finished, {'a', 'n'})
        self.assertFalse([m for _, m in app.backups() if m.get('note') == 'before sync'])  # (not SHS's own)
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        before = [m for _, m in app.backups() if m.get('note') == 'before sync']
        self.assertEqual((len(before), before[0].get('scope')), (1, 'shs/nr'))   # New Rules' own, listed there

    def test_a_games_sync_brings_the_saves_of_episodes_this_device_lacked(self):
        """The game sent whole to a device without it: its saves came as "synced" and were dropped, as its episodes were
        only added after (2026-12-27)."""
        from types import SimpleNamespace
        from exp_runtime.data_scope import scope_hello, sent_scope
        from exp_runtime.sync_flow import ReceiveHost, SendProvider, SyncFlow
        app = self.game_backup_app()
        directory = app.library.directory
        app.library.addons = []
        app.library_path = lambda game: directory
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        app.state.finished = {'n'}
        scope = app.data_scope('sync_send')
        items = SendProvider(app, ['progress', 'names', 'episodes'], ['shs'], scope).items(['shs'], {}, {})
        stage = self.root / 'stage' / 'shs'
        (stage / 'episodes' / '0').mkdir(parents=True)
        (stage / 'progress.zip').write_bytes(items[0][2].read_bytes())
        (stage / 'episodes' / '0' / 'n.exp').write_bytes(b'n')
        # The receiver: SHS without New Rules, and a save of SHS's own the sync must leave.
        record = next(r for r in app.library.episodes if r['id'] == 'n')
        app.library.episodes.remove(record)
        for path in (directory / 'saves').glob('n.*'):
            path.unlink()
        before = {path.name: path.read_bytes() for path in (directory / 'saves').iterdir()}
        app.state.finished = set()

        def add(paths, **options):
            app.library.episodes.append(record)
            app.library.last_addons_added = 0
            return 1
        app.library.add_episodes = add
        app.game_view = None
        flow = SyncFlow(app)
        hello = dict(categories=['progress', 'names', 'episodes'], backup=False, scope=scope_hello(scope))
        self.assertEqual(ReceiveHost(flow).apply(hello, self.root / 'stage', ['shs']),
                         'New Rules: 1 saved game, the names and 1 episode were synced.')
        self.assertEqual(json.loads((directory / 'saves' / 'n.shs-auto.json').read_text()), {'then': 1})
        for name, data in before.items():
            self.assertEqual((directory / 'saves' / name).read_bytes(), data)
        player, options, sent = flow.pending['shs']
        flow.apply(player, options, app.state, sent_scope(app.library, sent))
        self.assertEqual(app.state.finished, {'n'})
        # Another game's episode that is here stays that game's, whoever's progress a bundle says it holds.
        forged = sent_scope(app.library, dict(scope_hello(scope), owners=['a', 'x', 5]))
        self.assertTrue(forged.owns_id('x'))
        self.assertFalse(forged.owns_id('a'))
        self.assertFalse(sent_scope(app.library, dict(scope_hello(scope), owners=['*endless'])).owns_mini_game('*endless'))

    def test_in_an_add_on_game_the_library_page_shows_that_game(self):
        # Owner, 2026-12-09 (ROADMAP 3.69): Info, Storage, Verify and Rebuild Previews cover the open game.
        from unittest.mock import patch
        app = self.game_backup_app()
        directory = app.library.directory
        app.library.manifest, app.library.kind, app.library.profile = {}, 'apk', 'shs-1.0'
        app.library.game_title = 'Surviving High School'
        app.library.addons = []
        (directory / 'content').mkdir(exist_ok=True)
        (directory / 'content' / 'n.exp').write_bytes(b'n' * 10)
        (directory / 'content' / 'a.exp').write_bytes(b'a' * 1000)
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}))
        info = app.library_info()
        self.assertTrue(info.startswith('New Rules, in the Surviving High School library'))
        self.assertIn('Episodes: 1.', info)
        self.assertIn('Saved games: 1.', info)
        self.assertIn('Names remembered: 1.', info)                         # (its own table: SHS's $USR is not)
        storage = app.storage_text(app.library)
        self.assertIn('Episodes: 10 bytes', storage)
        self.assertIn("Shared with the Surviving High School library's other games:", storage)
        self.assertEqual([name for name, *_ in app.library_files(app.library)], ['N'])
        thumbs = directory / 'thumbs'
        thumbs.mkdir()
        for name in ('a.jpg', 'n.jpg', 'n.none'):
            (thumbs / name).write_bytes(b'x')
        with patch('exp_runtime.application.PickerModel', lambda library: SimpleNamespace(records=library.episodes)), \
                patch('exp_runtime.episode_thumbnails.ensure', lambda library, records, progress: len(records)):
            self.assertEqual(app.rebuild_previews(app.library), 1)
        self.assertEqual(sorted(path.name for path in thumbs.iterdir()), ['a.jpg'])   # SHS's stays
        app.game_view = None                     # SHS itself: its own, as New Rules is a game of the library
        self.assertEqual([name for name, *_ in app.library_files(app.library)], ['A', 'Football Star'])

    def delete_game_app(self):
        """game_backup_app open as New Rules, its add-on `nr` imported, and SHS's X360 skin (an add-on no episode needs)."""
        from unittest.mock import Mock
        app = self.game_backup_app()
        library = app.library
        library.game_title = 'Surviving High School'
        library.addons = [dict(id='nr1', addon='nr', revision=1, title='NR', file='content/nr.zip'),
                          dict(id='x1', addon='x360', revision=1, title='X360', file='content/x.zip'),
                          dict(id='s1', addon='shared', revision=1, title='Shared', file='content/s.zip')]
        library.listed_addons = library.addons
        needs = {'n': (('nr', 1), ('shared', 1)), 'a': (('shared', 1),)}
        library.episode_requires = lambda record: needs.get(record['id'], ())
        library.remove_episodes = Mock(side_effect=lambda ids: len(ids))
        library.remove_addons = Mock(side_effect=lambda ids: len(ids))
        library.forget_episode_files = Mock()
        app.game_view = dict(key='shs/nr', sub='nr', title='New Rules', packs=frozenset({31300}), addon='nr')
        app.settings = SimpleNamespace(clear_game_preferences=Mock())
        app._attempt = lambda operation: operation()
        app.start_data_job = lambda title, work, done: done(work(library))
        app._switch_to = Mock()
        app.screen = 'main'
        app.shell = SimpleNamespace(notify=Mock(), fading=False, leave=lambda then: then())
        app.state.stores = {'new_rules': {'k': 1}, '': {'j': 2}}
        return app

    def test_delete_game_takes_its_episodes_progress_and_own_add_ons_and_asks_about_names(self):
        from unittest.mock import patch
        games = [dict(key='shs/nr', sub='nr', title='New Rules', addon='nr', packs=frozenset({31300}))]
        for names in (False, True):
            self.root = self.root / f'names-{names}'                     # (a library of its own each time)
            with self.subTest(names=names), patch('exp_runtime.game_chooser.library_games', lambda library: games):
                app = self.delete_game_app()
                directory = app.library.directory
                self.assertIn("New Rules's 1 episode", app.delete_game_text())
                app.delete_game(names)
                app.library.remove_episodes.assert_called_once_with(['n'])
                app.library.remove_addons.assert_called_once_with(['nr1'])       # (not x360, nor `shared`: SHS's 'a')
                self.assertFalse((directory / 'saves' / 'n.shs-auto.json').exists())
                self.assertTrue((directory / 'saves' / 'b.shs-auto.json').exists())
                self.assertEqual(app.state.finished, {'a'})
                self.assertEqual('new_rules' in app.state.name_sets, not names)
                self.assertEqual('new_rules' in app.state.stores, not names)
                self.assertEqual(app.state.names, {'$USR': 'Zoe'})               # SHS's own stay
                self.assertEqual(app.settings.clear_game_preferences.called, names)
                app._switch_to.assert_called_once_with('shs')                    # back to SHS's menu
                title, text = app.notice_pending                                 # (shown once its menu is idle)
                self.assertIn('New Rules was deleted: 1 episode and 1 add-on', text)

    def test_manage_add_ons_lists_the_add_ons_of_the_game_open(self):
        from unittest.mock import patch
        games = [dict(key='shs/nr', sub='nr', title='New Rules', addon='nr', packs=frozenset({31300}))]
        app = self.delete_game_app()
        with patch('exp_runtime.game_chooser.library_games', lambda library: games):
            self.assertEqual([a['id'] for a in app.listed_addons_of(app.library)], ['nr1', 's1'])
            app.game_view = None                     # SHS: what its episodes need, and the X360 skin no episode needs
            self.assertEqual([a['id'] for a in app.listed_addons_of(app.library)], ['x1', 's1'])

    def test_delete_game_is_an_add_on_games_alone(self):
        app = self.delete_game_app()
        app.game_view = None
        app.delete_game(True)
        app.library.remove_episodes.assert_not_called()
        self.assertTrue((app.library.directory / 'saves' / 'n.shs-auto.json').exists())

    def test_backups_before_a_sync_are_kept_to_ten_and_the_one_being_restored_stays(self):
        # Audit FX3-6: drop_old_backups had a test of its own, and none that the app asks it, nor names what it restores.
        import datetime as clock
        app = self.episode_app()
        app.library.game_id = 'shs'
        backups = self.root / 'backups'
        app.backup_folder = lambda: backups
        start, tick = clock.datetime(2026, 12, 30, 9), iter(range(99))

        class Clock(clock.datetime):
            @classmethod
            def now(cls, tz=None):
                return start + clock.timedelta(minutes=next(tick))
        with patch('datetime.datetime', Clock), patch('exp_runtime.progress_bundle.datetime', Clock):
            made = [app.back_up_progress(app.library, app.player_data(), note='before sync')[0] for _ in range(12)]
            self.assertEqual({p for p in backups.iterdir()}, set(made[-10:]))
            oldest = made[-10]
            app._restore(app.library, oldest, app.player_data())
            self.assertTrue(oldest.is_file())

    def test_a_chosen_folder_takes_backups_and_exports_and_restore_still_finds_the_default_ones(self):
        from exp_runtime.settings import AppSettings
        app = self.episode_app()
        app.library.game_id = 'shs'
        app.settings = AppSettings(self.root / 'settings.json')
        default = self.root / 'downloads'
        app.user_folder = lambda name: default / f'SHSHD Runtime {name}'
        self.assertEqual(app.backup_folder(), default / 'SHSHD Runtime Backups')
        self.assertEqual(app.export_folder(), default / 'SHSHD Runtime Episodes' / 'Surviving High School')
        old, _ = app.back_up_progress(app.library, app.player_data())
        chosen = self.root / 'My Backups'
        chosen.mkdir()
        app.browser_kind = 'backups'
        app.shell = SimpleNamespace(notify=Mock(), activate=Mock(), pause=Mock())
        app.show = Mock()
        app.use_folder(chosen)
        self.assertEqual(AppSettings(self.root / 'settings.json').backup_folder, str(chosen))    # kept
        app.shell.pause.open.assert_called_once_with('data:progress')
        self.assertIn('My Backups', app.shell.notify.call_args.args[1])
        new, _ = app.back_up_progress(app.library, app.player_data())
        self.assertEqual(new.parent, chosen)
        self.assertEqual({path for path, _ in app.backups()}, {old, new})
        self.assertEqual(app.folder_label('backup_folder'), 'My Backups')
        app.settings.set_folder('export_folder', self.root / 'Exports')
        self.assertEqual(app.export_folder(), self.root / 'Exports')
        app.browser_kind = 'exports'
        app.use_folder(None)                                                  # the browser's Default button
        self.assertIsNone(app.settings.export_folder)
        self.assertIn('SHSHD Runtime Episodes', app.shell.notify.call_args.args[1])
        app.settings.set_folder('export_folder', self.root / 'Exports')
        app.state.shared = app.settings
        app.apply_hires_portraits = app.sync_controller = app.menu_music_changed = lambda *a, **k: None
        app.set_update_check = app.settings.set_update_check
        app.reset_settings()                                                 # a game's keeps the folders (3.69)
        self.assertEqual(app.settings.export_folder, str(self.root / 'Exports'))
        from exp_runtime.desktop_app_hd import AppOptions
        options = AppOptions.__new__(AppOptions)
        options.app, options.notice = app, lambda *a: None
        app.shape_window = lambda: None
        options.reset()                                                      # the chooser's: the complete reset
        self.assertEqual((app.settings.backup_folder, app.settings.export_folder), (None, None))
        self.assertEqual(app.backup_folder(), default / 'SHSHD Runtime Backups')

    def test_deleting_a_library_takes_only_its_own_parts(self):
        from exp_runtime.application import remove_library
        app = self.app()
        directory = app.library.directory
        for name in ('content', 'thumbs', 'hd_twins', 'sd_portraits', 'fonts', 'derived', '.sync-abc'):
            (directory / name).mkdir()
            (directory / name / 'x').write_bytes(b'x')
        (directory / 'library.json').write_text('{}')
        (directory / 'dsi_backgrounds.json').write_text('{}')                # DSi Backgrounds' record (dsi.py)
        (directory / 'content_checks.json').write_text('{}')                 # ContentLibrary.CONTENT_CHECKS
        (directory / 'ended_saves.json').write_text('{}')                    # menu.ENDED_CACHE
        (directory / '.checks-abc.json').write_text('{}')                    # a checks write cut short
        (directory / '.ended-abc.json').write_text('{}')
        (directory / 'player.json.corrupt').write_text('{')                  # a damaged player.json kept aside
        (directory / '.dtview-abc').write_text('{}')                         # Football Star's tree, a write cut short
        self.assertEqual(remove_library(directory), 0)
        self.assertFalse(directory.exists())                                   # nothing else was there
        app = self.app()
        directory = app.library.directory
        (directory / 'library.json').write_text('{}')
        (directory / 'my notes.txt').write_text('mine')                       # the player's own file
        remove_library(directory)
        self.assertEqual([p.name for p in directory.iterdir()], ['my notes.txt'])

    def test_delete_library_knows_everything_the_app_keeps_in_one(self):
        """One left out keeps the folder, and importing that game again is refused (SD Portraits' was, 2026-12-27)."""
        from exp_runtime import arcade, dsi, hd_twins, menu, replays
        from exp_runtime.application import LIBRARY_PARTS
        from exp_runtime.content import ContentLibrary
        from exp_runtime.runtime import Session
        from exp_runtime.vector_text import FONTS_DIRECTORY
        for name in (hd_twins.DIRECTORY, hd_twins.SD_DIRECTORY, ContentLibrary.DERIVED, ContentLibrary.CONTENT_CHECKS,
                     menu.ENDED_CACHE, arcade.FILE, replays.FOLDER, dsi.COVERAGE_FILE, Session.TREE_STATE_DIRECTORY,
                     FONTS_DIRECTORY):
            with self.subTest(name=name):
                self.assertIn(name, LIBRARY_PARTS)

    def test_actions_on_another_library_leave_the_open_ones_menus_alone(self):
        from exp_runtime.menu import MenuState
        app = self.app()
        picker = app.picker
        other_dir = self.root / 'cod'
        (other_dir / 'saves').mkdir(parents=True)
        (other_dir / 'saves' / 'x.shs-auto.json').write_text('{}')
        (other_dir / 'player.json').write_text(json.dumps(dict(version=1, names={'$USR': 'Ana'})))
        other = SimpleNamespace(directory=other_dir, episodes=[{'id': 'x'}], game_id='cod',
                                select=lambda key: {'id': key})
        state = MenuState(other)
        title, message = app.delete_all_saves(other, state)
        self.assertEqual(title, 'Saves Deleted')
        self.assertIn('1 saved game of Cause of Death', message)
        self.assertFalse((other_dir / 'saves').exists())
        self.assertTrue((app.library.directory / 'saves').exists())          # the open library's saves stay
        self.assertIs(app.picker, picker)
        self.assertEqual(app.reset_names(state), ('Names Reset', 'Cause of Death will ask for the names and choices again.'))
        self.assertEqual(json.loads((other_dir / 'player.json').read_text())['names'], {})
        self.assertEqual(app.state.names, {'$USR': 'Zoe'})                  # the open library's names stay

    def test_library_info_breaks_the_folder_where_a_page_can_wrap_it(self):
        from exp_runtime.application import folder_lines
        lines = folder_lines(Path('C:/Users/someone/AppData/Local/SHSHD Runtime/libraries/shs'), width=20)
        self.assertTrue(all(len(line) <= 24 for line in lines))
        self.assertEqual(''.join(lines).replace('\\', '/'), 'C:/Users/someone/AppData/Local/SHSHD Runtime/libraries/shs')


if __name__ == '__main__':
    unittest.main()
