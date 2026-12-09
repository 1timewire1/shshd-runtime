"""The name-replacement table every episode shares (SHSEntityTable renames; player.json `names`)."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from exp_runtime.menu import MenuState
from exp_runtime.runtime import Session
from test_runtime import Resources, host_call, text_words
from test_vm import program


def episode(*calls, strings):
    words, refs = text_words(*strings)
    body = [item for call in calls for item in host_call(call[0], *(refs[i] if isinstance(i, int) and i >= 0 else i
                                                                     for i in call[1:]))]
    return Session(Resources(program(*body, 0x33, words=words)))


def split_episode(*calls, strings, keys):
    """An episode declaring presentation `name_keys` (the BREW '07 stories' player name kept by the lead's gender)."""
    words, refs = text_words(*strings)
    body = [item for call in calls for item in host_call(call[0], *(refs[i] if isinstance(i, int) and i >= 0 else i
                                                                     for i in call[1:]))]
    resources = Resources(program(*body, 0x33, words=words))
    resources.presentation = dict(name_keys=keys)
    return Session(resources)


class SharedNamesTests(unittest.TestCase):
    def test_a_name_stored_in_one_episode_is_the_one_the_next_episode_reads(self):
        table = {}
        first = episode((46, 0, 1), strings=('$ZOE', 'Zelda'))
        first.share_names(table)
        first.advance()
        self.assertEqual(table, {'$ZOE': 'Zelda'})
        second = episode((47, 0, 1, -1), strings=('$ZOE', 'Zoe'))      # key, default, slot 0
        second.share_names(table)
        second.advance()
        self.assertEqual(second.engine.dynamic_strings[0], 'Zelda')
        self.assertEqual(table, {'$ZOE': 'Zelda'})

    def test_a_name_never_set_takes_the_scripts_default_and_keeps_it(self):
        table = {}
        session = episode((47, 0, 1, -1), strings=('$Scott', 'Scott'))
        session.share_names(table)
        session.advance()
        self.assertEqual((session.engine.dynamic_strings[0], table), ('Scott', {'$Scott': 'Scott'}))

    def test_service_113_names_the_player_only_while_no_name_exists(self):
        table = {}
        session = episode((113, 0, 1), strings=('$USR', 'John'))
        session.share_names(table)
        session.advance()
        self.assertEqual(table, {'$USR': 'John'})
        table['$USR'] = 'Johnny'
        session = episode((113, 0, 1), strings=('$USR', 'John'))
        session.share_names(table)
        session.advance()
        self.assertEqual(table, {'$USR': 'Johnny'})

    def test_a_split_player_name_starts_from_the_old_one_and_then_stays_apart(self):
        # Owner, 2026-11-18: the '07 stories keep `$USR` as `$USR_M` (a male lead) or `$USR_F`; a name typed before the
        # split carries on under both, and the stories that keep `$USR` ('08, the smartphone) never see the new ones.
        table = {'$USR': 'Pat'}
        male = split_episode((47, 0, 1, -1), strings=('$USR', 'You'), keys={'$USR': '$USR_M'})
        male.share_names(table)
        male.advance()
        self.assertEqual(male.engine.dynamic_strings[0], 'Pat')
        self.assertEqual(table, {'$USR': 'Pat', '$USR_M': 'Pat'})
        renamed = split_episode((43, 0), strings=('Sam',), keys={'$USR': '$USR_M'})
        renamed.share_names(table)
        renamed.advance()
        self.assertEqual(table, {'$USR': 'Pat', '$USR_M': 'Sam'})
        self.assertEqual(renamed.engine.substitute('Hi, $USR! ($USR_M)'), 'Hi, Sam! (Sam)')
        female = split_episode((46, 0, 1), strings=('$USR', 'Kim'), keys={'$USR': '$USR_F'})
        female.share_names(table)
        female.advance()
        self.assertEqual(table, {'$USR': 'Pat', '$USR_M': 'Sam', '$USR_F': 'Kim'})
        plain = episode((47, 0, 1, -1), strings=('$USR', 'You'))
        plain.share_names(table)
        plain.advance()
        self.assertEqual(plain.engine.dynamic_strings[0], 'Pat')
        self.assertEqual(plain.engine.substitute('$USR'), 'Pat')

    def test_a_split_name_is_restored_with_its_episode(self):
        table = {}
        session = split_episode((46, 0, 1), strings=('$USR', 'Kim'), keys={'$USR': '$USR_F'})
        session.share_names(table)
        session.advance()
        restored = Session.from_snapshot(session.resources, session.snapshot())
        restored.share_names(table)
        self.assertEqual(restored.engine.name_keys, {'$USR': '$USR_F'})
        self.assertEqual(restored.engine.substitute('$USR'), 'Kim')

    def test_saves_record_the_table_but_loading_one_keeps_the_shared_values(self):
        table = {'$USR': 'Johnny'}
        session = episode((46, 0, 1), strings=('$DATE', 'Raven'))
        session.share_names(table)
        session.advance()
        saved = session.snapshot()
        table['$DATE'] = 'Beth'                                     # a later episode changed it
        self.assertEqual(saved['engine']['strings'], {'$USR': 'Johnny', '$DATE': 'Raven'})
        saved['engine']['strings']['$OLD'] = 'From an older save'
        restored = Session.from_snapshot(session.resources, saved)
        restored.share_names(table)
        self.assertIs(restored.engine.strings, table)
        self.assertEqual(table, {'$USR': 'Johnny', '$DATE': 'Beth', '$OLD': 'From an older save'})


class PlayerFileTests(unittest.TestCase):
    def test_names_persist_in_player_json_and_bad_tables_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            record = dict(id='a' * 64, pack_id=5, episode_id=9, titles=['t'] * 5, name='x.exp')
            library = SimpleNamespace(directory=Path(directory), episodes=[record], select=lambda selector: record,
                                      open_episode=None)
            state = MenuState(library)
            self.assertEqual(state.names, {})
            state.names.update({'$ZOE': 'Zelda', '$USR': 'Johnny'})
            state.persist()
            self.assertEqual(MenuState(library).names, {'$USR': 'Johnny', '$ZOE': 'Zelda'})
            self.assertEqual(list(MenuState(library).names), ['$ZOE', '$USR'])   # insertion order kept
            path = Path(directory) / 'player.json'
            data = json.loads(path.read_text(encoding='utf-8'))
            data['names'] = {'$ZOE': 7}
            path.write_text(json.dumps(data), encoding='utf-8')
            again = MenuState(library)
            self.assertEqual(again.names, {})
            self.assertIn('Invalid saved names', again.warning)

    def test_a_translated_games_names_are_its_own_and_persist(self):
        # New Rules' Dancing Queen and the smartphone Homecoming Queen both write `$Emily`: each game keeps its own.
        with tempfile.TemporaryDirectory() as directory:
            smartphone = dict(id='a' * 64, pack_id=5, episode_id=10, titles=['t'] * 5, name='x.exp')
            translated = dict(id='b' * 64, pack_id=31300, episode_id=101, titles=['t'] * 5, name='y.exp')
            library = SimpleNamespace(directory=Path(directory), episodes=[smartphone, translated], game_id='shs',
                                      select=lambda selector: smartphone, open_episode=None)
            state = MenuState(library)
            self.assertIs(state.names_for(smartphone), state.names)
            state.names_for(translated)['$Emily'] = 'Nova'
            state.names['$Emily'] = 'Emily'
            state.persist()
            again = MenuState(library)
            self.assertEqual(again.names_for(smartphone), {'$Emily': 'Emily'})
            self.assertEqual(again.names_for(translated), {'$Emily': 'Nova'})

    def test_the_brew_games_each_keep_their_own_names(self):
        # '07 and '08 were separate apps with their own prefs.sav (owner, 2026-11-06): a name typed in an '07 story
        # never reaches the '08 Campaign, and Classic and Fall '06 share '07's.
        with tempfile.TemporaryDirectory() as directory:
            campaign, classic, season = (dict(id=c * 64, pack_id=p, episode_id=1, titles=['t'] * 5, name=f'{c}.exp')
                                         for c, p in (('a', 31000), ('b', 31100), ('c', 31200)))
            library = SimpleNamespace(directory=Path(directory), episodes=[campaign, classic, season], game_id='shs',
                                      select=lambda selector: campaign, open_episode=None)
            state = MenuState(library)
            state.names_for(classic)['$USR'] = 'Alex'
            self.assertEqual(state.names_for(season), {'$USR': 'Alex'})
            self.assertEqual(state.names_for(campaign), {})

    def test_a_name_the_opening_resets_wins_over_the_last_playthroughs(self):
        # The intro skips run the opening script before the window shares the table: Hector's Guide sets "$matt" back
        # to "you" there, and the last playthrough's handle must not come back.
        with tempfile.TemporaryDirectory() as directory:
            record = dict(id='a' * 64, pack_id=5, episode_id=9, titles=['t'] * 5, name='x.exp')
            opening = episode((46, 0, 1), strings=('$matt', 'you'))
            opening.resources.record = record
            library = SimpleNamespace(directory=Path(directory), episodes=[record], select=lambda selector: record,
                                      open_episode=lambda record: opening.resources)
            state = MenuState(library)
            state.names['$matt'] = 'StanTheDevil'
            session = state.session(record, resume=False)
            session.share_names(state.names)                        # what the window does next
            session.advance()                                       # the opening (no skip runs it first since C3)
            self.assertEqual(state.names['$matt'], 'you')
            self.assertEqual(session.engine.substitute('$matt'), 'you')

    def test_a_key_that_begins_another_does_not_cut_into_it(self):
        # (2026-12-05: a date night's $HSS_DATE, kept in the shared table, came before High School Story's later
        # $HSS_DATE1_... and showed it as "Julian1_...")
        session = episode(strings=('x',))
        session.share_names({'$HSS_DATE': 'Julian', '$HSS_DATE1_SEC_ARTIST_5': 'Ann'})
        self.assertEqual(session.engine.substitute('$HSS_DATE1_SEC_ARTIST_5 and $HSS_DATE'), 'Ann and Julian')


class DesktopSharingTests(unittest.TestCase):
    def test_every_session_the_window_plays_uses_the_library_table(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.desktop import Desktop
        self.addCleanup(pygame.quit)
        table = {'$ZOE': 'Zelda'}
        session = episode((47, 0, 1, -1), strings=('$ZOE', 'Zoe'))
        ui = Desktop(session, audio=False, names=table)
        self.assertIs(ui.session.engine.strings, table)
        self.assertEqual(ui.session.engine.dynamic_strings[0], 'Zelda')
        replacement = Session.from_snapshot(session.resources, session.snapshot())
        ui.session = replacement                                   # a load or a warp
        self.assertIs(replacement.engine.strings, table)
        alone = Desktop(episode((46, 0, 1), strings=('$X', 'y')), audio=False)
        self.assertEqual(alone.session.engine.strings, {'$X': 'y'})     # no table: the session keeps its own


class OwnTablesTests(unittest.TestCase):
    """Owner, 2026-12-09 (ROADMAP 3.69, DATA_MANAGEMENT_PLAN.md stage 3): every add-on game has its own names table."""

    def library(self, directory, game, *records, player=None):
        if player is not None:
            (Path(directory) / 'player.json').write_text(json.dumps(dict(version=1, music=True, sound=True, selected=None, **player)))
        return SimpleNamespace(directory=Path(directory), episodes=list(records), game_id=game,
                               select=lambda selector: records[0], open_episode=None)

    def test_the_add_on_games_that_shared_the_librarys_table_have_their_own(self):
        with tempfile.TemporaryDirectory() as directory:
            shs = dict(id='a' * 64, pack_id=5, episode_id=1, titles=['t'] * 5, name='a.exp')
            x360 = dict(id='b' * 64, pack_id=31400, episode_id=1, titles=['t'] * 5, name='b.exp')
            state = MenuState(self.library(directory, 'shs', shs, x360))
            self.assertIs(state.names_for(shs), state.names)
            self.assertIs(state.names_for(x360), state.name_sets['x360'])
            self.assertEqual(state.name_set(x360), 'x360')
            cod = MenuState(self.library(directory, 'cod', dict(shs, pack_id=31500), dict(x360, pack_id=31900)))
            self.assertEqual([cod.name_set(record) for record in cod.library.episodes], ['chc', 'ch2'])

    def test_the_split_copies_the_shared_table_and_moves_each_case_journal_to_its_game(self):
        # The g54's CoD table held Secret in the Shadows' journal beside CoD's own names.
        player = dict(names={'$Nickname': 'Rookie', '$CADY': 'Cady', '{quest 31900.10 title 0}': 'Part 1',
                             '{quest 31900.10 lines 0}': 'My husband...', '{answer}': '308'},
                      stores={'': {'7': 1}})
        with tempfile.TemporaryDirectory() as directory:
            cod, classic, shadows = (dict(id=c * 64, pack_id=p, episode_id=1, titles=['t'] * 5, name=f'{c}.exp')
                                     for c, p in (('a', 20), ('b', 31500), ('c', 31900)))
            state = MenuState(self.library(directory, 'cod', cod, classic, shadows, player=player))
            self.assertTrue(state.names_split)
            self.assertEqual(state.names, {'$Nickname': 'Rookie', '$CADY': 'Cady', '{answer}': '308'})
            self.assertEqual(state.name_sets['ch2'], dict(player['names']))       # its journal moved, the rest copied
            self.assertEqual(state.name_sets['chc'], state.names)                  # (another game's journal left out)
            self.assertEqual((state.stores['chc'], state.stores['ch2']), ({7: 1}, {7: 1}))
            state.name_sets['ch2']['$CADY'] = 'Cadence'                            # each its own now
            self.assertEqual(state.names['$CADY'], 'Cady')
            state.persist()
            again = MenuState(state.library)
            self.assertEqual((again.names_split, again.name_sets['ch2']['$CADY']), (True, 'Cadence'))
            again.names['{quest 31900.11 title 0}'] = 'Part 2'                     # (an older device's sync)
            self.assertTrue(again.split_names())
            self.assertNotIn('{quest 31900.11 title 0}', again.names)
            self.assertEqual(again.name_sets['ch2']['{quest 31900.11 title 0}'], 'Part 2')

    def test_a_game_added_after_the_split_starts_with_an_empty_table(self):
        with tempfile.TemporaryDirectory() as directory:
            shs = dict(id='a' * 64, pack_id=5, episode_id=1, titles=['t'] * 5, name='a.exp')
            library = self.library(directory, 'shs', shs, player=dict(names={'$USR': 'Sam'}))
            state = MenuState(library)
            self.assertEqual(state.name_sets, {})
            state.persist()
            library.episodes.append(dict(shs, id='b' * 64, pack_id=31400))         # the X360 imported later
            again = MenuState(library)
            self.assertEqual(again.names_for(library.episodes[1]), {})
            self.assertEqual(again.names, {'$USR': 'Sam'})

    def test_restoring_a_backup_from_before_the_split_splits_it(self):
        from exp_runtime.application import Application
        with tempfile.TemporaryDirectory() as directory:
            shs = dict(id='a' * 64, pack_id=5, episode_id=1, titles=['t'] * 5, name='a.exp')
            x360 = dict(shs, id='b' * 64, pack_id=31400)
            state = MenuState(self.library(directory, 'shs', shs, x360))
            live = state.names_for(x360)
            Application.restore_player(state, dict(names={'$USR': 'Old'}, name_sets={'new_rules': {'$Emily': 'Em'}}))
            self.assertEqual(state.name_sets, {'new_rules': {'$Emily': 'Em'}, 'x360': {'$USR': 'Old'}})
            Application.restore_player(state, dict(names={'$USR': 'New'}, name_sets={'x360': {'$USR': 'X'}},
                                                   names_split=True))
            self.assertIs(state.name_sets['x360'], live)                             # (in place: a live game's)
            self.assertEqual((state.names, live), ({'$USR': 'New'}, {'$USR': 'X'}))


if __name__ == '__main__':
    unittest.main()
