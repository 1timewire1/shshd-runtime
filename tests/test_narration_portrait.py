"""Claire Hart plan Stage 0, E: a narrator line shows the narrator's portrait (presentation narration_portrait): a small
speaker-style box attached to the portrait (the lead's side), in narration's text, with no name plate (owner,
2026-11-19)."""
import unittest

from exp_runtime.dialogue_animation import DialoguePortrait
from exp_runtime.engine import EngineState


class NarrationPortraitTests(unittest.TestCase):
    def engine(self, on):
        engine = EngineState()
        engine.ui_defaults[75] = 7                  # the narrator (service 75)
        engine.character_art_variants[7] = [2401, 2402, -1, 2404, 2405]
        engine.narration_portrait = on
        return engine

    def test_the_narrator_speaks_beside_a_portrait_as_narration_when_wanted(self):
        self.assertEqual(self.engine(False).dialogue_presentation(7, 0), (4, -1, -1))
        self.assertEqual(self.engine(True).dialogue_presentation(7, 0), (1, 7, 0))
        self.assertEqual(self.engine(True).dialogue_presentation(7, 2), (4, -1, -1))       # no art for this face
        details = self.engine(True).present_dialogue(7, 1, 'The night was quiet.', 0)
        self.assertEqual((details['presentation_mode'], details['visible_character_id'], details['speaker'],
                          details.get('narration'), details['relationship']), (1, 7, '', True, None))
        portrait = DialoguePortrait.from_details(details, {7: [2401, 2402, -1, 2404, 2405]})
        self.assertEqual((portrait.asset_id, portrait.mode), (2402, 1))

    def test_a_narration_line_with_a_portrait_saves_and_loads(self):
        # Check 3 (2026-11-21): the loader wanted relationship state for every line in a speaker's layout, so a save on
        # Claire's narration (55 of case 1's 169 lines) could not be loaded: Resume and Undo failed there.
        import copy
        from exp_runtime.runtime import SaveError, Session
        from test_runtime import Resources, host_call, text_words
        from test_vm import program
        words, (ref,) = text_words('The night was quiet.')
        resources = Resources(program(*host_call(65, 7, ref, -1), 0x33, words=words))
        from unittest.mock import patch
        wanted = lambda episode, name: True if name == 'narration_portrait' else None      # as pack 31500 declares it
        with patch('exp_runtime.runtime.presentation_feature', wanted):
            session = Session(resources)
            session.engine.ui_defaults[75] = 7
            session.engine.character_art_variants[7] = [2401, 2402, -1, 2404, 2405]
            details = session.advance().details
            self.assertEqual((details['presentation_mode'], details.get('narration'), details['relationship']),
                             (1, True, None))
            restored = Session.from_snapshot(resources, session.snapshot())
            self.assertEqual(restored.snapshot(), session.snapshot())
            bad = copy.deepcopy(session.snapshot())
            bad['pending']['details']['visible_character_id'] = 9        # not the narrator's own portrait
            with self.assertRaises(SaveError):
                Session.from_snapshot(resources, bad)
            bad = copy.deepcopy(session.snapshot())
            bad['pending']['details']['narration'] = 'yes'
            with self.assertRaises(SaveError):
                Session.from_snapshot(resources, bad)

    def test_cod_turns_it_on_for_claire_harts_two_games(self):
        from exp_runtime.addon_features import game_table
        self.assertEqual(game_table('cod', 'TRANSLATED_NARRATION_PORTRAITS'), {31500: True, 31900: True})     # (both games)



class CreatorNarrationPortraitTests(unittest.TestCase):
    """The Creator's setting (owner, 2026-11-19): a CoD project may show the narrator's portrait beside narration, as Claire
    Hart's cases do; CoD accepts that one declared member and no other."""

    def test_a_cod_project_declares_it_when_set(self):
        from exp_runtime.creator import Project
        from exp_runtime.creator.compiler import presentation_record
        from exp_runtime.creator.model import FREE_SETTING_GAMES, validate_structure
        project = Project(game='cod')
        self.assertNotIn('narration_portrait', presentation_record(project))
        project.options = {'narration_portrait': True}
        validate_structure(project)
        self.assertEqual(presentation_record(project), {'narration_portrait': True, 'choice_loops': True})   # (Choice Hints)
        self.assertEqual(FREE_SETTING_GAMES['narration_portrait'], 'cod')

    def test_cod_reads_that_member_alone(self):
        from types import SimpleNamespace
        from exp_runtime.content import declared, presentation_feature
        episode = SimpleNamespace(record=dict(pack_id=30000), library=SimpleNamespace(game_id='cod'),
                                  presentation={'narration_portrait': True, 'duet': (1, 2), 'creator': True})
        self.assertIs(presentation_feature(episode, 'narration_portrait'), True)
        self.assertIsNone(presentation_feature(episode, 'duet'))         # not CoD's to declare
        self.assertIsNone(declared(episode, 'creator'))
        shs = SimpleNamespace(record=dict(pack_id=30000), library=SimpleNamespace(game_id='shs'), presentation={'duet': (1, 2)})
        self.assertEqual(presentation_feature(shs, 'duet'), (1, 2))       # SHS still takes every member

    def test_claire_harts_packs_take_it_from_their_manifests(self):
        """Smoke test 2026-12-02: C1 moved Claire Hart's rows into its add-on manifests (cod/profile ADDON_MANIFESTS), and
        presentation_feature read the profile's table alone, so neither game's narration showed a portrait."""
        from types import SimpleNamespace
        from exp_runtime.content import presentation_feature
        for pack in (31500, 31900):
            case = SimpleNamespace(record=dict(pack_id=pack), library=SimpleNamespace(game_id='cod'), presentation={})
            self.assertIs(presentation_feature(case, 'narration_portrait'), True, pack)


if __name__ == '__main__':
    unittest.main()
