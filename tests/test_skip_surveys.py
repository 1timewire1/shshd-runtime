"""Skip Promos' Surveys & Link Questions (ROADMAP 3.51; promo_lines.PromoFilter.answer, Session._pass_survey): the survey
offer and the link questions answered for the player, their plugs and the poll results skipped, on authored scripts."""
import re
import unittest
from types import SimpleNamespace

from exp_runtime import survey_lines_data, unread
from exp_runtime.promo_lines import KINDS, PromoFilter, digest, options_digest, summary
from exp_runtime.runtime import Session
from test_runtime import Resources, answer_screen, host_call, text_words
from test_vm import program

OFFER = 'Help us improve the game by taking this optional survey.'
NOVEL = 'Do you want to check out the authored novel?'
PLUG = 'Our authored novel is out now!'
REPLY = 'No problem! Thanks for playing!'
KISS = 'Mwah!'
RESULTS = 'Poll results:\nWho is best?\nAlex: 0.0\nSam: 0.0'


def tables():
    surveys = SimpleNamespace(
        BY_OPTIONS={options_digest(['Take Survey.', 'Skip Survey.']): digest('Skip Survey.')},
        BY_QUESTION={digest(NOVEL): (digest('No, thanks!'),)},
        LINES={digest(PLUG): ('plugged.exp',), digest(REPLY): ('plugged.exp',)},
        CONNECTORS={digest(KISS): ('plugged.exp',)})
    return SimpleNamespace(LINES={}, ONLY={}, EXCEPT={}, LEADINS=frozenset(), CONNECTORS=frozenset(), SWAPS={},
                           SURVEYS=surveys)


def fork(prompt, options, before=(), kinds=('surveys',), episode='plugged.exp', read=None):
    """`before`'s lines, then a choice (`prompt`, `options` 'a|b') whose first answer says 'Went left.' and second
    'Went right.' (test_runtime.branching_program's layout, in a script of its own), then the end."""
    words, (title, menu, question, left, right) = text_words('Choose', options, prompt, 'Went left.', 'Went right.')
    choice = program(
        *host_call(1, title, menu, question, 0, 1, -1, -1, 0),
        0x21, (0x2a, 5),
        *host_call(13, left, 0), (0x29, 18),
        *host_call(13, right, 0), 0x33, words=words, gap=2)
    if before:
        line_words, refs = text_words(*before)
        resources = Resources(program(*[step for ref in refs for step in host_call(13, ref, 0)],
                                      *host_call(10, 25002, 0), 0x33, words=line_words), choice)
    else:
        resources = Resources(choice)
    resources.record['name'] = episode
    played = Session(resources)
    played.skip_promos, played.promo_tables = kinds, tables()
    played.read_lines = read
    return played


def shown(played):
    seen = []
    while True:
        action = played.advance()
        if action.name in ('finished', 'episode_exit'):
            return seen
        seen.append(action.details['text'] if action.name == 'dialogue' else action.name)
        answer_screen(played, 0 if action.name == 'choice' else None)


class AnswerTests(unittest.TestCase):
    def test_the_survey_offer_is_answered_skip_survey_unseen(self):
        played = fork(OFFER, 'Take Survey.|Skip Survey.')
        self.assertEqual(shown(played)[:1], ['Went right.'])
        self.assertEqual(played.promo_skipped, 1)

    def test_off_or_another_kind_checked_the_player_answers(self):
        self.assertEqual(shown(fork(OFFER, 'Take Survey.|Skip Survey.', kinds=()))[:2], ['choice', 'Went left.'])
        self.assertEqual(shown(fork(OFFER, 'Take Survey.|Skip Survey.', kinds=('store',)))[:2], ['choice', 'Went left.'])

    def test_new_rules_lower_case_offer_is_the_same_choice(self):
        self.assertEqual(shown(fork(OFFER, 'Take survey.|Skip survey.'))[:1], ['Went right.'])

    def test_a_link_question_gets_its_no_and_its_plug_and_reply_go(self):
        played = fork(NOVEL, 'Yes, please!|No, thanks!', before=('The story ends.', PLUG))
        self.assertEqual(shown(played)[:2], ['The story ends.', 'Went right.'])

    def test_the_same_options_under_another_question_stay_the_players(self):
        self.assertEqual(shown(fork('Do you want dessert?', 'Yes, please!|No, thanks!'))[:2], ['choice', 'Went left.'])

    def test_a_plug_line_goes_only_in_its_episodes(self):
        self.assertEqual(shown(fork(NOVEL, 'Yes, please!|No, thanks!', before=(PLUG,), episode='other.exp'))[:2],
                         [PLUG, 'Went right.'])

    def test_a_disabled_answer_is_never_picked(self):
        promo = PromoFilter(('surveys',), 'plugged.exp', tables())
        details = dict(text=OFFER, options=['Take Survey.', 'Skip Survey.'], enabled=[True, False])
        self.assertIsNone(promo.answer(details))
        self.assertEqual(promo.answer(dict(details, enabled=[True, True])), 1)


class LineTests(unittest.TestCase):
    def lines(self, *texts, kinds=('surveys',), episode='plugged.exp', read=None):
        words, refs = text_words(*texts)
        resources = Resources(program(*[s for r in refs for s in host_call(13, r, 0)], 0x33, words=words))
        resources.record['name'] = episode
        played = Session(resources)
        played.skip_promos, played.promo_tables = kinds, tables()
        played.read_lines = read
        return played

    def test_poll_results_go_whatever_their_numbers(self):
        self.assertEqual(shown(self.lines('Story.', RESULTS, 'More story.')), ['Story.', 'More story.'])
        self.assertEqual(shown(self.lines(RESULTS, kinds=())), [RESULTS])

    def test_a_reply_and_the_kiss_after_it_go_but_a_kiss_alone_stays(self):
        self.assertEqual(shown(self.lines(REPLY, KISS, 'Story.')), ['Story.'])
        self.assertEqual(shown(self.lines('Story.', KISS)), ['Story.', KISS])

    def test_a_passed_line_counts_as_read(self):
        # (any Skip Promos kind: a line passed as if tapped through never keeps an episode from 100%)
        read = set()
        played = self.lines('Story.', RESULTS, read=read)
        self.assertEqual(shown(played), ['Story.'])
        crcs = {int(key.split(':')[1]) & 0xFFFFFFFF for key in read}
        self.assertEqual(crcs, {unread.crc32(b'Story.'), unread.crc32(RESULTS.encode())})

    def test_another_games_store_pictures_pass_with_the_kind(self):
        for kinds, episode, expected in ((('surveys',), 'plugged.exp', ['Story.']),
                                         ((), 'plugged.exp', ['presentation', 'Story.']),
                                         (('surveys',), 'other.exp', ['presentation', 'Story.'])):
            words, (blank, line) = text_words('', 'Story.')
            resources = Resources(program(*host_call(8, blank, blank, 26027, -1), *host_call(13, line, 0), 0x33,
                                          words=words))
            resources.record['name'] = episode
            played = Session(resources)
            played.skip_promos, played.promo_tables = kinds, tables()
            played.promo_tables.SURVEYS.PICTURES = {'plugged.exp': (26027,)}
            self.assertEqual(shown(played), expected, (kinds, episode))

    def test_the_poll_download_is_passed_at_once(self):
        for kinds, expected in ((('surveys',), 'dialogue'), ((), 'download_poll')):
            words, (line,) = text_words('Story.')
            resources = Resources(program(*host_call(9, 1001, 0), *host_call(13, line, 0), 0x33, words=words))
            played = Session(resources)
            played.skip_promos, played.promo_tables = kinds, tables()
            self.assertEqual(played.advance().name, expected, kinds)


class ColtHandoffTests(unittest.TestCase):
    """What Happened To Colt's hand-off between its halves stays whatever kinds are on (owner, 2026-12-09)."""
    PART_1 = ("To find out what happens next, download 'What Happened To Colt, Part 2' in the game 'Cause of Death', "
              "now available for FREE on the app store!",
              "Find out what happens next by downloading 'Cause of Death', now available for FREE on the App store!")
    PART_2 = ("Want to know who Colt is, or why he's involved in `Cause of Death`?",
              "Download 'What Happened to Colt, Part 1' in the game `Surviving High School`, now available for free on "
              "the App Store!")

    def test_every_kind_on_leaves_the_lines_and_questions_to_the_player(self):
        from exp_runtime.promo_lines import KIND_KEYS
        for episode, lines, question in (
                ('What_Happened_To_Colt_1.exp', self.PART_1, "Would you like to check out 'Cause of Death'?"),
                ('What_Happened_To_Colt_Part_2.exp', self.PART_2,
                 "Would you like to check out 'Surviving High School'?")):
            promo = PromoFilter(KIND_KEYS, episode)
            self.assertEqual([promo.decide(line) for line in lines], [None] * len(lines), episode)
            self.assertIsNone(promo.answer(dict(text=question, options=['Yes.', 'No.'])), episode)
        # (elsewhere the same question is still answered)
        self.assertEqual(PromoFilter(KIND_KEYS, 'x.exp').answer(
            dict(text="Would you like to check out 'Cause of Death'?", options=['Yes.', 'No.'])), 1)

    def arrive(self, arriving, before=PART_2, kinds=()):
        played = fork("Would you like to check out 'Surviving High School'?", 'Yes.|No.', before=before, kinds=kinds,
                      episode='What_Happened_To_Colt_Part_2.exp')
        played.link_arrival = arriving
        return shown(played)

    def test_opened_from_part_1_its_hand_off_passes_into_the_story(self):
        # (owner, 2026-12-09: from Part 1's question Part 2 starts straight into its story; "No." takes it there)
        for kinds in ((), ('store',), ('surveys',)):
            self.assertEqual(self.arrive(True, kinds=kinds), ['Went right.'], kinds)

    def test_opened_otherwise_the_hand_off_is_the_players(self):
        self.assertEqual(self.arrive(False), [*self.PART_2, 'choice', 'Went left.'])

    def test_the_first_story_line_ends_the_arrival(self):
        # (the same question later on, the story's end, stays the player's)
        self.assertEqual(self.arrive(True, before=('A story line.', *self.PART_2)),
                         ['A story line.', *self.PART_2, 'choice', 'Went left.'])

    def test_each_kept_digest_is_one_the_tables_list(self):
        # (a re-export that changed one would leave its line skipped again: this says so)
        from exp_runtime import promo_lines_data
        from exp_runtime.promo_lines import HANDOFFS
        listed = (set(promo_lines_data.LINES) | set(survey_lines_data.LINES) | set(survey_lines_data.BY_QUESTION))
        for episode, keys in HANDOFFS.items():
            self.assertLessEqual(keys, listed, episode)


class FaceplaceAdTests(unittest.TestCase):
    """Skip Promos' Faceplace Ads (ROADMAP 3.67): Football Star's wall ads never reach the wall."""

    @staticmethod
    def wall(kinds, from_id=-1):
        words, (ad, tap, url, post, line) = text_words('Feel like taking a drive?', 'Tap here to get the authored game!',
                                                       'http://example.invalid/app', 'Great game today!', 'Story.')
        resources = Resources(program(*host_call(115, ad, from_id, -1), *host_call(116, tap, url),
                                      *host_call(115, post, 3, 0), *host_call(13, line, 0), 0x33, words=words))
        played = Session(resources)
        played.skip_promos = kinds
        played.advance()
        return [(message.text, [c.text for c in message.continuations]) for message in played.engine.faceplace.messages]

    def test_an_ad_and_its_link_never_reach_the_wall(self):
        self.assertEqual(self.wall(('faceplace',)), [('Great game today!', [])])

    def test_off_or_posted_by_a_character_it_stays(self):
        shown = [('Feel like taking a drive?', ['Tap here to get the authored game!']), ('Great game today!', [])]
        self.assertEqual(self.wall(()), shown)
        self.assertEqual(self.wall(('surveys',)), shown)
        self.assertEqual(self.wall(('faceplace',), from_id=2), shown)


class CountTests(unittest.TestCase):
    def test_the_offer_its_thanks_and_link_answers_arent_counted(self):
        words, (title, offer_options, offer, thanks, story, novel_options, novel, other_options, other) = text_words(
            'Choose', 'Take Survey.|Skip Survey.', OFFER, 'Thanks for taking the survey!', 'A story line.',
            'Yes, please!|No, thanks!', 'Do you want to check out the `How to Be a Star` novel in iTunes?',
            'Left.|Right.', 'Which way?')
        count = unread.count_programs({25001: program(
            *host_call(1, title, offer_options, offer, 0, 1, -1, -1, 0),
            *host_call(13, thanks, 0), *host_call(13, story, 0),
            *host_call(1, title, novel_options, novel, 0, 1, -1, -1, 0),
            *host_call(1, title, other_options, other, 0, 1, -1, -1, 0), 0x33, words=words)})
        picked = {unread.crc32(unread.PICKED_SALT + a.encode()) for a in ('Left.', 'Right.')}
        self.assertEqual(count.answers, picked)
        self.assertEqual(count.lines, {unread.crc32(b'A story line.')})


class TableTests(unittest.TestCase):
    def test_the_list_has_digests_only(self):
        tables = survey_lines_data
        keys = [*tables.BY_OPTIONS, *tables.BY_OPTIONS.values(), *tables.BY_QUESTION, *tables.LINES, *tables.CONNECTORS,
                *(answer for answers in tables.BY_QUESTION.values() for answer in answers)]
        self.assertTrue(all(re.fullmatch('[0-9a-f]{16}', key) for key in keys))
        self.assertTrue(all(name.endswith('.exp') for names in (*tables.LINES.values(), *tables.CONNECTORS.values())
                            for name in names))
        self.assertIn(options_digest(['Take Survey.', 'Skip Survey.']), tables.BY_OPTIONS)

    def test_both_of_the_ads_menus_are_answered_and_uncounted(self):
        # (High School Story's ad asks again after its sneak peek: that menu's answers counted, and with the kind on they
        # never came, so its three episodes stopped at 99%)
        filter_ = PromoFilter(('surveys',), '7_7_Gameofcones1.exp')
        go, peek, play = ('Go to the High School Story app!', 'See a sneak peek of High School Story!',
                          'Play the Surviving High School episode!')
        for options in ([go, peek, play], [go, play]):
            with self.subTest(options=len(options)):
                self.assertEqual(filter_.answer(dict(text='What would you like to do?', options=options)), len(options) - 1)
                self.assertTrue(unread._promo_choice(options, ()))

    def test_the_kind_is_an_option(self):
        self.assertIn(('surveys', 'Surveys & Link Questions'), KINDS)
        self.assertEqual(summary(['surveys']), 'Surveys & Link Questions')


if __name__ == '__main__':
    unittest.main()
