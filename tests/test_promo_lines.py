"""Skip Promos (promo_lines.py, Session.advance): promo lines skipped by kind as an episode plays, on authored scripts."""
import re
import unittest
from types import SimpleNamespace

from exp_runtime import promo_lines_data
from exp_runtime.promo_lines import KINDS, LEGACY, PromoFilter, chosen, digest, migrated, summary
from exp_runtime.runtime import Session
from test_runtime import Resources, answer_screen, host_call, text_words
from test_vm import program

STORY = 'The authored story goes on.'
PLUG = 'Grab the authored bundle in the store now!'
SOCIAL = 'Join us on the authored fan page!'
AND_NOW = 'And now...'
LEADIN = 'Before we tally your score, a few messages...'
SWAP = "And that's your bonus scene! Now let's see a special message!"
SHORT = 'See you then!'


def tables():
    return SimpleNamespace(
        LINES={digest(PLUG): 'store', digest(SOCIAL): 'social'},
        ONLY={digest(SHORT): ('next', ('plugged.exp',))}, EXCEPT={digest('Our own pack, opened.'): ('store', ('own.exp',))},
        LEADINS=frozenset((digest(LEADIN),)), CONNECTORS=frozenset((digest(AND_NOW),)),
        SWAPS={digest(SWAP): ('store', len("And that's your bonus scene!"))})


def session(*screens, kinds=('store', 'social', 'next'), episode='plugged.exp'):
    """Dialogue lines (and a choice where `screens` has CHOICE) in order, then the end."""
    texts = [text for text in screens if text is not CHOICE]
    words, refs = text_words('Choose', 'Yes|No', 'Pick one.', *texts)
    title, options, prompt, *lines = refs
    calls, at = [], iter(lines)
    for screen in screens:
        calls += host_call(1, title, options, prompt, 0, -1, -1, -1, 0) if screen is CHOICE else host_call(13, next(at), 0)
    resources = Resources(program(*calls, 0x33, words=words))
    resources.record['name'] = episode
    played = Session(resources)
    played.skip_promos, played.promo_tables = kinds, tables()
    return played


CHOICE = object()


def shown(played):
    """Every screen the player sees to the end: a dialogue line's text, or 'choice'."""
    seen = []
    while True:
        action = played.advance()
        if action.name == 'finished':
            return seen
        seen.append(action.details['text'] if action.name == 'dialogue' else action.name)
        answer_screen(played, 0 if action.name == 'choice' else None)


class SkipTests(unittest.TestCase):
    def test_a_listed_line_of_a_checked_kind_never_shows(self):
        played = session(STORY, PLUG, SOCIAL, STORY)
        self.assertEqual(shown(played), [STORY, STORY])
        self.assertEqual(played.promo_skipped, 2)

    def test_an_unchecked_kind_and_the_setting_off_show_everything(self):
        self.assertEqual(shown(session(STORY, PLUG, SOCIAL, kinds=('social',))), [STORY, PLUG])
        self.assertEqual(shown(session(STORY, PLUG, SOCIAL, kinds=())), [STORY, PLUG, SOCIAL])
        self.assertEqual(shown(session(STORY, PLUG, kinds=('ad_intros',))), [STORY, PLUG])     # (that kind: ad_intro.py)

    def test_a_connector_goes_only_right_after_a_skipped_line(self):
        self.assertEqual(shown(session(PLUG, AND_NOW, STORY)), [STORY])
        self.assertEqual(shown(session(STORY, AND_NOW, STORY)), [STORY, AND_NOW, STORY])
        self.assertEqual(shown(session(PLUG, AND_NOW, STORY, kinds=('social',))), [PLUG, AND_NOW, STORY])

    def test_a_lead_in_goes_only_when_the_line_after_it_goes(self):
        self.assertEqual(shown(session(STORY, LEADIN, PLUG, STORY)), [STORY, STORY])
        self.assertEqual(shown(session(STORY, LEADIN, STORY)), [STORY, LEADIN, STORY])
        self.assertEqual(shown(session(LEADIN, PLUG, kinds=('social',))), [LEADIN, PLUG])

    def test_the_lead_ins_look_ahead_leaves_the_game_as_it_was(self):
        played = session(LEADIN, STORY)
        self.assertEqual(played.advance().details['text'], LEADIN)
        self.assertEqual(played.promo_skipped, 0)
        self.assertFalse(played.ephemeral)

    def test_a_choice_is_never_skipped_and_ends_a_run(self):
        self.assertEqual(shown(session(PLUG, CHOICE, AND_NOW, STORY)), ['choice', AND_NOW, STORY])

    def test_per_episode_lines(self):
        self.assertEqual(shown(session(SHORT, STORY)), [STORY])
        self.assertEqual(shown(session(SHORT, STORY, episode='elsewhere.exp')), [SHORT, STORY])
        self.assertEqual(shown(session('Our own pack, opened.', episode='own.exp')), ['Our own pack, opened.'])
        self.assertEqual(shown(session('Our own pack, opened.', STORY)), [STORY])

    def test_a_line_listed_in_brackets_its_script_blanks_still_goes(self):
        # (the '07/'08 translations blank a narration line's parentheses before showing it; thoughts and signs, modes -2
        # and -3, have theirs put back on screen; the lists key the script string, brackets and all)
        from exp_runtime.promo_lines import forms
        self.assertEqual(forms(dict(raw_text='Hi', mode=0)), (('Hi', 0), ('(Hi)', 1), ('`Hi`', 1)))
        self.assertEqual(forms(dict(raw_text='Hi', mode=-2)), (('(Hi)', 1), ('Hi', 0)))
        self.assertEqual(forms(dict(raw_text='Hi', mode=-3)), (('`Hi`', 1), ('Hi', 0)))
        played = session(PLUG, STORY, SWAP, STORY)
        bracketed = tables()
        bracketed.LINES = {digest('(' + PLUG + ')'): 'store'}
        bracketed.SWAPS = {digest('(' + SWAP + ')'): ('store', len("(And that's your bonus scene!"))}
        played.promo_tables = bracketed
        self.assertEqual(shown(played), [STORY, "And that's your bonus scene!", STORY])
        words, (thought, story) = text_words(PLUG, STORY)
        thinking = Session(Resources(program(*host_call(13, -2, thought, 0), *host_call(13, story, 0), 0x33, words=words)))
        thinking.resources.record['name'] = 'plugged.exp'
        thinking.skip_promos, thinking.promo_tables = ('store',), bracketed
        self.assertEqual(shown(thinking), [STORY])

    def test_a_copy_of_the_session_shares_the_lists(self):
        # (Choice Hints' preview deep-copies the session; the real lists are a module, which can't be copied: g54,
        # 2026-11-29, the app closed at 7.4's first choice with Skip Promos and Choice Hints both on)
        from copy import deepcopy
        played = session(CHOICE, STORY)
        del played.promo_tables                         # (the app's: the real lists, a module)
        self.assertEqual(played.advance().name, 'choice')
        self.assertIsNotNone(played._promo_filter)
        copy = deepcopy(played, {id(played.resources): played.resources, id(played.vm.program): played.vm.program})
        self.assertIs(copy._promo_filter.tables, promo_lines_data)
        self.assertIsNot(copy._promo_filter, played._promo_filter)
        copy._promo_filter.last_skipped = True
        self.assertFalse(played._promo_filter.last_skipped)

    def test_a_swap_shows_the_line_cut_short_while_its_kind_is_skipped(self):
        self.assertEqual(shown(session(SWAP, STORY)), ["And that's your bonus scene!", STORY])
        self.assertEqual(shown(session(SWAP, STORY, kinds=('social',))), [SWAP, STORY])

    def test_a_line_shown_cut_short_reads_whole(self):
        # (audit WLK-3: its episode stopped short of 100% for as long as the setting was on)
        from exp_runtime import unread
        played = session(SWAP, STORY)
        played.read_lines = set()
        count = unread.count_programs(played.resources.programs)
        self.assertEqual(shown(played), ["And that's your bonus scene!", STORY])
        self.assertEqual(unread.progress(count, played.read_lines), (2, 2))

    def test_a_reworded_swap_stands_on_its_own_while_the_plug_around_it_goes(self):
        # (owner, 2026-12-02, V120_PLAN I4: In The Cards' Claire Hart line, kept reworded while the Pogo plug goes)
        guest, reworded = 'The guest is about a clairvoyant.', "This episode's special guest is a clairvoyant."
        def with_reword():
            played = session(PLUG, SOCIAL, guest, SOCIAL, AND_NOW, STORY)
            played.promo_tables.SWAPS = {digest(guest): ('social', reworded)}
            return played
        # (the connector stays after a reworded line, though a skipped line comes between: it leads into "And now...",
        # as V120_PLAN I4 says; smoke test 2026-12-02)
        self.assertEqual(shown(with_reword()), [reworded, AND_NOW, STORY])
        plain = session(PLUG, SOCIAL, AND_NOW, STORY)               # (without one, a connector after skipped lines goes)
        self.assertEqual(shown(plain), [STORY])
        unskipped = with_reword()
        unskipped.skip_promos = ('store',)
        self.assertEqual(shown(unskipped), [SOCIAL, guest, SOCIAL, AND_NOW, STORY])

    def test_case_and_spacing_are_folded(self):
        self.assertEqual(shown(session('GRAB the authored   bundle in the store now!', STORY)), [STORY])

    def test_the_panel_stays_as_the_last_line_shown(self):
        played = session(STORY, PLUG, CHOICE)
        played.advance()
        answer_screen(played)
        self.assertEqual(played.advance().name, 'choice')
        self.assertEqual(played.engine.panel.text, STORY)

    def test_a_line_that_closes_the_scene_starts_its_fade_cut_short(self):
        # Its answer starts a scene fade (a scene change asked during it): the fade starts at once, black, and the next
        # scene's first screen fades in as ever (10_8's opening, which ends its plug with one).
        from exp_runtime.fade_transition import FadeTransition
        played = session(PLUG, STORY)
        played.engine.scene_transition = FadeTransition()
        played.engine.scene_value = 1                   # (as if asked while the plug is up)
        action = played.advance()
        self.assertEqual((action.name, action.details['text'], played.promo_skipped), ('dialogue', STORY, 1))
        self.assertEqual(played.engine.scene_transition.phase, 3)       # fading in on the next screen

    def test_a_lead_in_before_a_scene_fade_stays(self):
        # (the look ahead can't take a fade with it: the lead-in shows)
        from exp_runtime.fade_transition import FadeTransition
        played = session(LEADIN, STORY)
        played.engine.scene_transition, played.engine.scene_value = FadeTransition(), 1
        self.assertEqual(played.advance().details['text'], LEADIN)


class TableTests(unittest.TestCase):
    def test_the_list_has_digests_only_and_known_kinds(self):
        kinds = {key for key, _ in KINDS}
        tables = promo_lines_data
        keys = [*tables.LINES, *tables.ONLY, *tables.EXCEPT, *tables.LEADINS, *tables.CONNECTORS, *tables.SWAPS]
        self.assertTrue(all(re.fullmatch('[0-9a-f]{16}', key) for key in keys))
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(set(tables.LINES.values()) <= kinds - {'ad_intros'})
        self.assertTrue(all(kind in kinds for kind, _ in (*tables.ONLY.values(), *tables.EXCEPT.values())))
        self.assertTrue(all(name.endswith('.exp') for _, names in (*tables.ONLY.values(), *tables.EXCEPT.values())
                            for name in names))
        self.assertGreater(len(tables.LINES), 600)

    def test_in_the_cards_guest_line_is_reworded_with_other_games_skipped(self):
        line = 'Claire Hart is about a clairvoyant with the ability of sensing memories and feelings contained within personal objects.'
        kind, shown_text = promo_lines_data.SWAPS[digest(line)]
        self.assertEqual(kind, 'other')
        self.assertTrue(shown_text.startswith("This episode's special guest is Claire Hart, a clairvoyant"))
        self.assertEqual(PromoFilter(('other',), 'SS12_In_The_Cards_2.exp').decide(line), ('swap', shown_text))

    def test_soul_searchings_opening_keeps_one_line_about_claire_with_other_games_skipped(self):
        # (owner, 2026-12-05: the same Pogo plug opens Amanda's Valentine's Day's Claire Hart story, split or not)
        lines = ('You probably know that the Centerscore team writes Surviving High School and Cause of Death...',
                 'But did you know we also write `Claire Hart: Soul Searcher`, a mystery game for Pogo.com?',
                 'Claire Hart is about a clairvoyant with the unique ability of sensing memories and feelings by touching '
                 'personal objects...',
                 "And in her latest episode `Secret Admirer,` Claire helped her niece, Harper, score a date with "
                 "Centerscore's very own Spencer!",
                 'Find out how that date went now!')
        for name in ('Soul_Searching.exp', 'amanda_valentines.exp'):
            promo = PromoFilter(('other',), name)
            decided = [promo.decide(line) for line in lines]
            self.assertEqual([d[0] if isinstance(d, tuple) else d for d in decided], ['skip', 'skip', 'swap', 'skip', 'skip'])
            self.assertEqual(decided[2], ('swap', 'This story stars Claire Hart, a clairvoyant who can sense the memories '
                                                  'and feelings held in personal objects.'))
            self.assertTrue(all(promo.kind(line) == 'other' for i, line in enumerate(lines) if i != 2))
        kept = PromoFilter(('store',), 'Soul_Searching.exp')
        self.assertEqual([kept.decide(line) for line in lines], [None] * 5)       # (only Other Games skips them)

    def test_the_owners_calls_for_a_few_lines(self):
        promo = PromoFilter(('store', 'social', 'other', 'announcements', 'next', 'signoffs'), 'any.exp')
        self.assertEqual(promo.kind('Thanks for playing!'), 'signoffs')
        self.assertEqual(promo.kind('Or follow us on Twitter @SHSTeam!'), 'social')
        self.assertIsNone(promo.kind('Will $ZOE be rescued, or will she be shot?'))      # a cliffhanger: kept
        self.assertEqual(promo.decide('Before we tally your score, a few messages...'), 'leadin')
        self.assertIsNone(promo.decide('And now...'))                                   # (nothing skipped before it)


class SettingTests(unittest.TestCase):
    def test_chosen_keeps_known_kinds_in_order(self):
        self.assertEqual(chosen(['next', 'store', 'nonsense', 'store']), ('store', 'next'))
        self.assertEqual(chosen(None), ())
        self.assertEqual(chosen(['ad_intros', 'store']), ('store', 'surveys'))      # (merged into Surveys & Link Questions)

    def test_the_two_settings_it_replaced_carry_over(self):
        self.assertEqual(migrated(dict(skip_ad_intros=True)), ('surveys',))           # (Ad Intros merged, 2026-12-09)
        self.assertEqual(migrated(dict(skip_upsell_intros=True)), ('store', 'social', 'other'))
        self.assertEqual(migrated(dict(skip_ad_intros=False, skip_upsell_intros=False)), ())
        self.assertEqual(migrated(dict(skip_promos=['signoffs'], skip_ad_intros=True)), ('signoffs',))
        self.assertEqual(set(LEGACY), {'skip_ad_intros', 'skip_upsell_intros'})

    def test_the_rows_value(self):
        self.assertEqual(summary(()), 'Off')
        self.assertEqual(summary([key for key, _ in KINDS]), 'All')
        self.assertEqual(summary(['store']), 'Store Plugs')
        self.assertEqual(summary(['store', 'next']), f'2 of {len(KINDS)}')


if __name__ == '__main__':
    unittest.main()
