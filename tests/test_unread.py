"""Unread marks (owner, 2026-12-06, from a tester's idea; ROADMAP 3.65): an episode's countable lines and answers
(unread.py), how much of it the read-lines record holds, and the counts the library keeps."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from zlib import crc32

from exp_runtime import unread
from exp_runtime.runtime import Session
from test_runtime import Resources, answer_screen, branching_program, host_call, text_words
from test_vm import program


def line(text):
    return crc32(text.encode('utf-8'))


def answer(text):
    return crc32(b'picked:' + text.encode('utf-8'))


class CountTests(unittest.TestCase):
    def test_a_storys_lines_and_answers_are_found_and_its_titles_are_not(self):
        count = unread.count_programs({25001: branching_program()})
        self.assertEqual(count.lines, {line('Went left.'), line('Went right.')})
        self.assertEqual(count.answers, {answer('Left'), answer('Right')})      # (the choice's title and question aren't lines)

    def test_every_line_service_reads_its_own_argument(self):
        words, (plain, marked, named_title, named, styled, narrated, top, built) = text_words(
            'Plain.', 'Marked.', 'Title', 'Named.', 'Styled.', 'Narrated.', 'Top.', 'Built answer')
        count = unread.count_programs({25001: program(
            *host_call(13, plain, 4),
            *host_call(13, -2, marked, 4),          # (a style marker first: the text is second)
            *host_call(15, named_title, named),
            *host_call(76, -3, named_title, styled, 0, 0),       # (engine.hd_named_refs: past the marker)
            *host_call(65, 3, narrated, 0),
            *host_call(37, top),
            *host_call(33, named_title, named, 0),  # (a message panel: one key, no text)
            *host_call(3, built, -999, 1), *host_call(4, 0),
            0x33, words=words)})
        self.assertEqual(count.lines, {line(t) for t in ('Plain.', 'Marked.', 'Named.', 'Styled.', 'Narrated.', 'Top.', '')})
        self.assertEqual(count.answers, {answer('Built answer')})

    def test_a_routines_parameter_is_followed_to_its_calls(self):
        # say(text): `push text, SAVE_RETURN, jump say` twice; say: push FP, FP = SP, LOAD_FRAME(-3), push 0, call 13
        words, (first, second) = text_words('First.', 'Second.')
        count = unread.count_programs({25001: program(
            (0x1a, first), 0x42, (0x29, 8),
            (0x1a, second), 0x42, (0x29, 8),
            0x33, 0x33,
            0x48, 0x4a, (0x41, -3), (0x1a, 0), (0x1f, 13 << 8 | 2), 0x22, 0x43,
            words=words)})
        self.assertEqual(count.lines, {line('First.'), line('Second.')})

    def test_a_rewritten_call_is_followed_through_its_trampoline_and_shim(self):
        # tools/translate/kiwi_rewrite.py: the call site pushes its arguments and jumps to a trampoline (push the site,
        # jump to the shim), whose call never falls through; the shim reads the arguments under the return address
        words, (first, second) = text_words('Via shim one.', 'Via shim two.')
        count = unread.count_programs({25001: program(
            (0x1a, first), (0x1a, 7), (0x29, 10),           # 0-2: a site, its arguments (text, speaker)
            (0x1a, second), (0x1a, 7), (0x29, 12),          # 3-5
            0x33, 0x33, 0x33, 0x33,                         # 6-9
            (0x1a, 2), (0x29, 14),                          # 10-11: trampoline for site 2
            (0x1a, 5), (0x29, 14),                          # 12-13: trampoline for site 5
            0x48, 0x4a, (0x41, -4), (0x41, -3), (0x1f, 13 << 8 | 2), 0x22, (0x19, 2), 0x43,
            words=words)})
        self.assertEqual(count.lines, {line('Via shim one.'), line('Via shim two.')})

    def test_a_parameter_carried_past_another_routines_start_is_its_own_routines(self):
        # ROADMAP 3.66 ('07's say routine): a routine jumps on with its frame into code past another routine's start
        words, (text,) = text_words('Carried on.')
        count = unread.count_programs({25001: program(
            (0x1a, text), 0x42, (0x29, 4), 0x33,            # 0-3: call 4 with the text
            0x48, 0x4a, (0x41, -3), (0x29, 11), 0x33,       # 4-8: push its parameter, jump on
            0x48, 0x33,                                     # 9-10: another routine's start
            (0x1a, 0), (0x1f, 13 << 8 | 2), 0x33,           # 11-13: the line, with routine 4's parameter
            words=words)})
        self.assertEqual(count.lines, {line('Carried on.')})

    def test_a_call_reached_by_branches_keeps_the_words_they_agree_on(self):
        # ROADMAP 3.66 (New Rules' say call): one branch per style word, each carrying the same text there
        words, (text,) = text_words('Styled either way.')
        count = unread.count_programs({25001: program(
            (0x1a, text), 0x42, (0x29, 4), 0x33,            # 0-3: call 4 with the text
            0x48, 0x4a, (0x41, -3), (0x41, -3), (0x2b, 4),  # 4-8: the text, then a branch on it to 12
            (0x1a, 1), (0x29, 14), 0x33,                    # 9-11: style 1
            (0x1a, 2), (0x29, 14),                          # 12-13: style 2
            (0x1f, 13 << 8 | 2), 0x33,                      # 14-15: the line
            words=words)})
        self.assertEqual(count.lines, {line('Styled either way.')})

    def test_a_text_stored_in_a_word_is_found_where_the_word_is_shown(self):
        words, (first, second) = text_words('Stored one.', 'Stored two.')
        slot = len(words)
        count = unread.count_programs({25001: program(
            (0x1a, slot), (0x1a, first), 0x3e, 0x15,
            (0x40, slot), (0x1a, 0), (0x1f, 13 << 8 | 2),
            (0x1a, slot), (0x1a, second), 0x3e, 0x15,
            (0x40, slot), (0x1a, 0), (0x1f, 13 << 8 | 2), 0x33,
            words=words, gap=1)})
        self.assertEqual(count.lines, {line('Stored one.'), line('Stored two.')})

    def test_an_answer_with_a_name_in_it_isnt_counted(self):
        # (the record keeps it with the name put in, which a count made without playing can't know)
        words, (title, options) = text_words('Who?', '$USR|Nobody')
        count = unread.count_programs({25001: program(*host_call(1, title, options, -1, 0, 1, -1, -1, 0), 0x33,
                                                      words=words)})
        self.assertEqual(count.answers, {answer('Nobody')})

    def test_merged_words_share_one_copy_of_each_value(self):
        """iPad, 2026-12-20: HSS's Matchmaker 1 held 1.12 million copies of 9,685 merged words while counted (1.6 GB)."""
        shared = {}
        first = unread._merged([[('c', 1), ('c', 2)], [('c', 1), ('c', 3)]], shared)
        second = unread._merged([[('c', 4), ('c', 2)], [('c', 5), ('c', 3)]], shared)
        self.assertEqual(first[1], ('any', frozenset({('c', 2), ('c', 3)})))
        self.assertIs(first[1], second[1])
        self.assertEqual(unread._merged([[('c', 1), ('c', 2)], [('c', 1), ('c', 3)]]), first)    # (no `shared`: same words)

    def test_a_split_episode_counts_neither_its_pack_menus_nor_a_script_it_never_plays(self):
        # A tester's report (2026-12-11): Volume 8 Preview, split out of the Valentine's pack, stuck at 90% for the pack's
        # welcome and story menu, which the split answers for the player (runtime._split_choice)
        words, (story_line,) = text_words('The story itself.')
        story = program(*host_call(13, story_line, 0), 0x33, words=words)
        menu = branching_program()
        script = unread._Script(menu)
        script.scan()
        at = next(pc for pc, service, _ in script.yields if service == unread.MENU)
        played = unread.count_programs({25001: menu, 25002: story}, split=dict(answers=[[25001, at, 1]], scripts=[25002]))
        self.assertEqual(played.lines, {line('The story itself.')})
        self.assertEqual(played.answers, frozenset())
        # a menu in a script the split keeps (Volume 13's 25002): its answers aren't counted, the script's lines are
        kept = unread.count_programs({25001: menu, 25002: story},
                                     split=dict(answers=[[25001, at, 1]], scripts=[25001, 25002]))
        self.assertEqual(kept.lines, {line('Went left.'), line('Went right.'), line('The story itself.')})
        self.assertEqual(kept.answers, frozenset())
        self.assertEqual(unread.count_programs({25001: menu, 25002: story}).answers, {answer('Left'), answer('Right')})

    def test_a_script_nothing_schedules_isnt_counted(self):
        # The Wrong Side of Town carries a test script nothing loads ("Test2."): counted, it held the episode at 99%
        # (owner, 2026-12-12)
        words, (first, second, stray) = text_words('First.', 'Second.', 'Test2.')
        programs = {25001: program(*host_call(13, first, 0), *host_call(10, 25002, 0), 0x33, words=words),
                    25002: program(*host_call(13, second, 0), 0x33, words=words),
                    25004: program(*host_call(65, 34, stray, 0), 0x33, words=words)}
        self.assertEqual(unread.count_programs(programs).lines, {line('First.'), line('Second.')})
        # a schedule whose script can't be read leaves every script counted, as before
        unknown = SimpleNamespace(yields=[(0, unread.SCHEDULE, None)], values=lambda value, pc: frozenset())
        self.assertEqual(unread.unscheduled({25001: unknown, 25004: unknown}), set())
        self.assertEqual(unread.unscheduled({25002: unknown}), set())       # (no first script: a split's own start)

    def test_the_writers_debug_lines_arent_counted(self):
        # The Graduation List's error checks (`Error! Error! ... Investigate this bug or explode!`) show on no route of
        # play: counted, they held it at 99% (owner, 2026-12-13)
        words, (story, debug, robot) = text_words(
            'The story.', 'Error! Error! A variable has not been activated. Investigate this bug or explode!',
            'Error! Error! Initiating self-destruct!')
        count = unread.count_programs({25001: program(
            *host_call(13, story, 0), *host_call(65, 3, debug, 0), *host_call(13, robot, 0), 0x33, words=words)})
        self.assertEqual(count.lines, {line('The story.'), line('Error! Error! Initiating self-destruct!')})

    def test_a_surveys_own_answers_arent_counted(self):
        # Neither its thank-you nor its `Connection failed.`, which this player never shows: 232 episodes stopped at 99%
        # (the walks, 2026-12-29)
        from exp_runtime.shs import survey
        self.assertEqual((unread.SURVEY_THANKS, unread.SURVEY_FAILED), (survey.SURVEY_TEXT, survey.CONNECTION_ERROR))
        words, (story, *notices) = text_words('The story.', survey.SURVEY_TEXT, survey.CONNECTION_ERROR)
        calls = [part for text in (story, *notices) for part in host_call(65, 3, text, 0)]
        self.assertEqual(unread.count_programs({25001: program(*calls, 0x33, words=words)}).lines, {line('The story.')})

    def test_the_battle_and_line_number_checks_arent_counted_either(self):
        # Surviving Pet Society's battle past its five rounds and Magic School: Book 3's line checks (2026-12-14); a
        # shouted ERROR in the story itself stays. More the walks never reached (2026-12-29): Secret Files' kiosk, Greene
        # Zone's and Volumes 2's and 4's checks, and the game over ten Cause of Death chapters never show
        texts = ('ERROR! RESOLVE COMBAT!', 'Error! SMA5, LINE 2046', '`ERROR!!!` Check doActionSceneDeath1',
                 'ATTENTION! DATA ERROR! CHECK THE FORMULA!', '`Error!`', 'Error! Error! Error!',
                 'Coding Error. This path should not be seen.', unread.GAME_OVER,
                 'Warning: This text should not be displayed. Error in a nested function.')
        words, ids = text_words(*texts)
        calls = [part for text in ids for part in host_call(13, text, 0)]
        count = unread.count_programs({25001: program(*calls, 0x33, words=words)})
        self.assertEqual(count.lines, {line('ATTENTION! DATA ERROR! CHECK THE FORMULA!')})

    def test_a_speakers_number_isnt_taken_for_a_text(self):
        # '07's and '08's say routine shows a stored text under its speaker's number, and the text's word can also hold a
        # negative one: the numbers, read as addresses, counted `Art` and `t`, lines no play shows (2026-12-29)
        words, (stray, real) = text_words('Art', 'Hello there.')
        words += [0] * (unread.SPEAKERS - len(words))
        words, (far,) = [*words, *text_words('Far away.')[0]], (len(words),)
        self.assertEqual((stray, len(words) > unread.SPEAKERS), (0, True))
        slot = len(words)
        store = lambda value: ((0x1a, slot), (0x1a, value), 0x3e, 0x15)
        shown = lambda second: unread.count_programs({25001: program(
            *store(real), *store(-1), (0x40, slot), (0x1a, second), (0x1a, 0), (0x1f, 13 << 8 | 3), 0x33,
            words=words, gap=1)}).lines
        self.assertEqual(shown(0), {line('Hello there.')})
        self.assertEqual(shown(1), {line('Hello there.')})
        self.assertEqual(shown(far), {line('Hello there.'), line('Far away.')})     # (a real address still counts)
        # (a calendar sim's merged paths leave a text there: BUILT_PACKS keep it)
        self.assertEqual(unread.count_programs({25001: program(
            *store(real), *store(-1), (0x40, slot), (0x1a, 0), (0x1a, 0), (0x1f, 13 << 8 | 3), 0x33,
            words=words, gap=1)}, built=True).lines, {line('Hello there.'), line('Art')})
        # (after a marker alone, a low address is the text it names)
        self.assertEqual(unread.count_programs({25001: program(*host_call(13, -1, stray, 4), 0x33, words=words)}).lines,
                         {line('Art')})
        # (one that lands inside a text names none: SHS '11's speakers 32 to 50)
        self.assertEqual(unread.count_programs({25001: program(
            *host_call(13, real, 4), *host_call(13, real + 2, 4), *host_call(13, -2, real + 3, 4), 0x33,
            words=words)}).lines, {line('Hello there.')})

    def test_code_nothing_reaches_isnt_counted(self):
        # New Rules' first mini-game menus behind the jump to the ones that replaced them, and a menu behind `if (0)`
        # (Guys Versus Wild's `win minigame`): 46 episodes couldn't be read whole (2026-12-29)
        words, (old, new, never, always) = text_words('Old menu.', 'New menu.', 'Never.', 'Always.')
        shown = lambda text: ((0x1a, text), (0x1a, 0), (0x1f, 13 << 8 | 2))
        count = unread.count_programs({25001: program(
            (0x28, 4), *shown(old),                         # 0-3: jumps over it, and nothing jumps back
            *shown(new),                                    # 4-6
            0x5a, (0x2b, 4), *shown(never),                 # 7-11: if (0)
            0x5a, 0x13, (0x2b, 4), *shown(always),          # 12-17: if (!0)
            0x33, words=words)})
        self.assertEqual(count.lines, {line('New menu.'), line('Always.')})

    def test_a_part_whose_number_is_never_given_isnt_counted(self):
        # When Howard Met's Winter Formal waits for a part number no script sets (the 100% walk, 2026-12-31)
        words, (one, two, three, four) = text_words('Part two.', 'Part three.', 'Flag up.', 'After.')
        shown = lambda text: ((0x1a, text), (0x1a, 0), (0x1f, 13 << 8 | 2))
        ask = lambda number: ((0x1a, number), (0x1f, 45 << 8 | 1), 0x21)
        def lines(*sets):
            return unread.count_programs({25001: program(
                *sets,
                *ask(1001), 0x03, (0x5c, 3 << 8 | 2), (0x5c, 6 << 8 | 3), (0x28, 9),    # part 2: +3, part 3: +6
                *shown(one), 0x33, *shown(two), 0x33,
                *ask(2003), 0x5b, 0x0a, (0x2b, 4), *shown(three), *shown(four), 0x33, words=words)}).lines
        put = lambda number, *value: ((0x1a, number), *value, (0x1f, 44 << 8 | 2))
        every = {line('Part two.'), line('Part three.'), line('Flag up.'), line('After.')}
        self.assertEqual(lines(*put(1001, (0x1a, 2)), *put(2003, 0x5a)), every - {line('Part three.'), line('Flag up.')})
        self.assertEqual(lines(*put(1001, (0x1a, 2)), *put(1001, (0x1a, 3)), *put(2003, 0x5b)), every)
        # a value worked out, a number another service is handed, or one never set at all, could be anything
        self.assertEqual(lines(*put(1001, (0x40, 0)), (0x1a, 2003), (0x1f, 70 << 8 | 1)), every)
        self.assertEqual(lines(), every)

    def test_a_test_of_a_word_just_set_goes_one_way(self):
        # `if (answer = 1)`, a slip for `==` in four of the originals: the other way never plays
        words, (one, other) = text_words('One way.', 'Another way.')
        def shown(ref): return [(0x1A, 7), (0x1A, ref), (0x1B, -1), (0x1F, 13 << 8 | 3)]
        for setting, expected in (([0x5B], 'One way.'), ([0x5A], 'Another way.'), ([0x5B, 0x13], 'Another way.')):
            instructions = [0x5F, *setting, 0x3E, (0x2B, 6), *shown(one), 0x33, *shown(other), 0x33]
            count = unread.count_programs({25001: program(*instructions, words=words)})
            self.assertEqual(count.lines, {line(expected)}, setting)

    def test_the_translated_games_own_mini_games_count_as_there(self):
        # 70(200) asks whether the player has the arena: the rhymes a story shows without it can't be picked with it
        words, (rhyme, after) = text_words('Rhyme...', 'What a battle!')
        def shown(ref): return [(0x1A, 7), (0x1A, ref), (0x1B, -1), (0x1F, 13 << 8 | 3)]
        for selector, lines in ((200, {line('What a battle!')}), (99, {line('What a battle!'), line('Rhyme...')})):
            instructions = [(0x1A, selector), (0x1F, 70 << 8 | 1), (0x21, 0), (0x2B, 2), (0x28, 5), *shown(rhyme),
                            *shown(after), 0x33]
            self.assertEqual(unread.count_programs({25001: program(*instructions, words=words)}).lines, lines)

    def test_an_answer_kept_in_a_word_first_settles_the_test_too(self):
        # X360's and High School Story's way: word 7 = 70(selector), then `if word 7 == 1` (or `> 0`). High School Story's
        # Cast Couples (210) and Date Salvage (211) are off unless turned on, so what only they add doesn't count; its
        # bubble game (212) is on, as the other games' own mini-games are
        words, (extra, after) = text_words('Only sometimes.', 'Always.')
        def shown(ref): return [(0x1A, 7), (0x1A, ref), (0x1B, -1), (0x1F, 13 << 8 | 3)]
        both, always = {line('Only sometimes.'), line('Always.')}, {line('Always.')}
        for selector, against, compared, lines in ((201, 1, 0x0A, both), (210, 1, 0x0A, always), (211, 1, 0x0A, always),
                                                   (212, 0, 0x0C, both), (211, 0, 0x0C, always), (211, 2, 0x0A, both), (99, 1, 0x0A, both)):
            instructions = [(0x1A, selector), (0x1F, 70 << 8 | 1), (0x21, 0), 0x03, (0x1A, 7), 0x07, 0x3E, 0x15, (0x29, 9),
                            (0x40, 7), (0x1A, against), compared, (0x2B, 5), *shown(extra), *shown(after), 0x33]
            self.assertEqual(unread.count_programs({25001: program(*instructions, words=words)}).lines, lines, selector)

    def test_a_test_of_anything_but_a_constant_reaches_both_ways(self):
        words, (first, second) = text_words('One way.', 'Another way.')
        shown = lambda text: ((0x1a, text), (0x1a, 0), (0x1f, 13 << 8 | 2))
        for tested in ((0x40, 0), (0x1a, 0)):
            # (a constant another jump brings its own word to is no constant: 0-1 jumps to the test itself)
            before = ((0x40, 0), (0x2c, 2), tested) if tested[0] == 0x1a else (0x34, 0x34, tested)
            count = unread.count_programs({25001: program(*before, (0x2b, 5), *shown(first), 0x33, *shown(second), 0x33,
                                                          words=words)})
            self.assertEqual(count.lines, {line('One way.'), line('Another way.')}, tested)

    def test_a_service_takes_its_arguments_off_the_stack(self):
        # Secret in the Shadows looks its speaker up between a line's arguments: left on the stack, those words moved the
        # line's own, so 456 lines of seven cases weren't counted and their chapter titles were (2026-12-29)
        words, (title, real) = text_words('First Case', 'My first case.')
        count = unread.count_programs({25001: program(
            (0x1a, real), (0x1a, 500), (0x1a, title), (0x1f, 53 << 8 | 2), 0x21, (0x1a, 0), (0x1f, 13 << 8 | 3), 0x33,
            words=words)})
        self.assertEqual(count.lines, {line('My first case.')})

    def test_a_hidden_object_rounds_stand_in_isnt_counted(self):
        # (shown only with the real rounds off: every Claire Hart case stopped at 99%)
        stands_in = ('I searched the Magic Room.', "I searched Winston's Room.", 'I searched my living room.',
                     'I searched the Bank and found the Leaf.', 'I searched the lilacpark.',
                     'I searched my library and found the Collar, the Bell and the Hat broom.')
        told = ('I searched the car, and this time, I felt something.', 'I searched the room and realized who it was.',
                'I searched for any sign of him.', 'I searched the Bank! And found nothing.')
        words, ids = text_words(*stands_in, *told)
        programs = {25001: program(*[part for text in ids for part in host_call(13, text, 0)], 0x33, words=words)}
        self.assertEqual(unread.count_programs(programs, rounds=True).lines, {line(t) for t in told})
        self.assertEqual(len(unread.count_programs(programs).lines), len(ids))
        self.assertEqual(unread.ROUND_LINE_PACKS, {31500, 31900})

    def test_a_story_pictures_stand_in_panel_isnt_counted(self):
        # (Claire Hart's cases show the picture itself, service 225: 153 of the 158 stopped one line short)
        from exp_runtime.story_object_services import STORY_OBJECT, STORY_OBJECT_QUERY
        words, (told, title, text) = text_words('She hands me the letter.', 'You found', 'Letter')
        code = [*host_call(13, told, 0), *host_call(70, STORY_OBJECT_QUERY), 0x21]
        code += [(0x2A, len(host_call(33, title, text, 0)) + 2), *host_call(33, title, text, 0)]
        code += [(0x28, len(host_call(STORY_OBJECT, 900)) + 1), *host_call(STORY_OBJECT, 900), 0x33]
        programs = {25001: program(*code, words=words)}
        there = unread.ALWAYS_THERE['cod']
        self.assertEqual(unread.count_programs(programs, there=there).lines, {line('She hands me the letter.')})
        self.assertEqual(unread.count_programs(programs).lines, {line('She hands me the letter.'), line('')})
        self.assertNotIn('shs', unread.ALWAYS_THERE)        # (SHS shows the panel)

    def test_the_relationship_scores_checks_arent_counted(self):
        words, ids = text_words('Hey!  Invalid atrribute for BETH!', 'Hey!  Invalid likons for Buck!', 'Hey!  Watch it!')
        calls = [part for text in ids for part in host_call(13, text, 0)]
        self.assertEqual(unread.count_programs({25001: program(*calls, 0x33, words=words)}).lines, {line('Hey!  Watch it!')})

    def test_a_script_that_never_clears_its_stack_keeps_only_its_top(self):
        # A story whose code never clears the stack (2026-12-12: 2,750 words at 3,100 jump targets) ran the count past
        # 5 GB; the pass keeps the top MAX_STACK words, where calls and services read
        words, (text,) = text_words('Still found.')
        filler = [(0x1A, 7)] * (3 * unread.MAX_STACK)
        script = unread._Script(program(*filler, (0x40, 0), (0x2A, 2), *host_call(13, text, 0), 0x33, words=words))
        script.scan()
        self.assertTrue(all(len(stack) <= unread.MAX_STACK for stacks in script.entries.values() for stack in stacks))
        self.assertEqual(unread.count_programs({25001: script.program}).lines, {line('Still found.')})

    def test_the_keys_a_played_story_records_are_the_ones_counted(self):
        keys, resources = set(), Resources(branching_program())
        count = unread.count_programs(resources.programs)
        seen = []
        for choice in (0, 1):
            session = Session(resources)
            session.read_lines = keys
            session.advance()
            answer_screen(session, choice)
            while not session.episode_exited and session.pending is not None and session.pending.name == 'dialogue':
                answer_screen(session)
            seen.append(unread.progress(count, keys))
        self.assertEqual(seen, [(2, 4), (4, 4)])        # (one way: a line and an answer of each; both: all of it)

    def test_an_answer_picked_in_another_language_counts_as_the_storys_own(self):
        # 2026-12-11: answers were keyed as shown, so one picked in '11's Italian (or a DSi or Story Language) matched
        # none of the count, made from the scripts; they key by the story's own text now (engine.native_text)
        class Shouted:
            def line(self, text, remember=True):
                return text.upper()

        keys, resources = set(), Resources(branching_program())
        count = unread.count_programs(resources.programs)
        session = Session(resources)
        session.engine.hd_version = '1.4.38'
        session.engine.translation_source = lambda language=None: Shouted()
        session.read_lines = keys
        session.advance()
        self.assertEqual(session.pending.details['options'], ['LEFT', 'RIGHT'])
        answer_screen(session, 1)
        while not session.episode_exited and session.pending is not None and session.pending.name == 'dialogue':
            answer_screen(session)
        self.assertEqual(unread.progress(count, keys), (2, 4))
        self.assertIn(answer('Right'), {int(key.rpartition(':')[2]) & 0xFFFFFFFF for key in keys})


class ProgressTests(unittest.TestCase):
    def test_progress_matches_by_text_and_leaves_out_what_isnt_counted(self):
        count = unread.Count(frozenset({line('A'), line('B')}), frozenset({answer('Yes')}))
        keys = {f'25001:{(7 << 32) | line("A")}', f'25002:{(9 << 32) | line("A")}',        # (one text, two calls)
                f'25001:{(3 << 32) | answer("Yes")}', f'25001:{(4 << 32) | line("Score: 50")}', 'junk'}
        self.assertEqual(unread.progress(count, keys), (2, 3))
        self.assertEqual(unread.progress(count, None), (0, 3))

    def test_a_brew_storys_long_line_counts_as_the_lines_it_is_shown_as(self):
        # ROADMAP 3.66: tools/translate/brew.py's split_long, at sentence ends past 190 characters ('08's Cub Reporter)
        long = ' '.join(['This sentence is exactly forty-two chars.'] * 6)      # 251 characters
        words, (text,) = text_words(long)
        programs = {25001: program(*host_call(13, text, 4), 0x33, words=words)}
        pieces = unread.split_long(long)
        self.assertEqual([len(piece) for piece in pieces], [167, 83])
        self.assertEqual(unread.count_programs(programs, paged=True).lines, {line(piece) for piece in pieces})
        self.assertEqual(unread.count_programs(programs).lines, {line(long)})     # (any other story: whole)

    def test_a_lines_tail_cut_mid_word_isnt_counted(self):
        # ROADMAP 3.66 ('11): a value the pass mixed up reads a line from inside another; it never shows
        words, (whole, inside, other) = text_words('He goes to the Superstore.', 'uperstore.', 'unrelated.')
        count = unread.count_programs({25001: program(
            *host_call(13, whole, 4), *host_call(13, inside, 4), *host_call(13, other, 4), 0x33, words=words)})
        self.assertEqual(count.lines, {line('He goes to the Superstore.'), line('unrelated.')})

    def lines_of(self, *texts, **options):
        words, refs = text_words(*texts)
        programs = {25001: program(*[word for ref in refs for word in host_call(13, ref, 4)], 0x33, words=words)}
        return unread.count_programs(programs, **options)

    def test_a_bracketed_line_shown_bare_counts_once_bare(self):
        # ROADMAP 3.66: brew.py's say and shw_full.py show `(X)` as `X` (narration, or a thought SHS dresses itself)
        texts = ('(He leans in and kisses.)', 'He leans in and kisses.', '(Only bracketed.)')
        self.assertEqual(self.lines_of(*texts, bracketed='bare').lines,
                         {line('He leans in and kisses.'), line('(Only bracketed.)')})
        # Hollywood shows the player's bare and the narrator's bracketed: either may show, so neither twin counts
        self.assertEqual(self.lines_of(*texts, bracketed='either').lines, {line('(Only bracketed.)')})
        self.assertEqual(len(self.lines_of('(Aside.)', 'Aside.').lines), 2)              # (any other story: both)
        self.assertEqual([unread.bracket_rule(p) for p in (31100, 31700, 101)], ['bare', 'either', None])

    def test_a_bracketed_text_never_said_doesnt_count_bare(self):
        # brew.py's table that drops the brackets holds every bracketed text, a mini-game's captions too: `Grab!` counted
        # though no line call says `(Grab!)` (2026-12-29)
        words, (caption, bare, said, said_bare) = text_words('(Grab!)', 'Grab!', '(He nods.)', 'He nods.')
        programs = {25001: program(*host_call(13, bare, 0), *host_call(13, said, 0), *host_call(13, said_bare, 0), 0x33,
                                   words=words)}
        self.assertEqual(unread.count_programs(programs, bracketed='bare').lines, {line('He nods.')})
        self.assertEqual(unread.count_programs(programs, bracketed='bare', built=True).lines, {line('Grab!'), line('He nods.')})

    def test_chapter_ones_captions_arent_lines(self):
        from unittest import mock
        with mock.patch.object(unread, 'CAPTIONS', frozenset({line('Monday, at noon: Outside.')})):
            texts = ('Monday, at noon: Outside.', 'Monday, at noon, it rained.')
            self.assertEqual(self.lines_of(*texts, paged=True).lines, {line(texts[1])})
            self.assertEqual(len(self.lines_of(*texts).lines), 2)       # (another game's: both)

    def test_a_text_named_as_never_shown_isnt_counted(self):
        # SHS '11: `FLIP` stands where a speaker's number points
        self.assertEqual(self.lines_of('FLIP', 'Hello.', unshown=frozenset({line('FLIP')})).lines, {line('Hello.')})
        self.assertEqual(len(self.lines_of('FLIP', 'Hello.').lines), 2)
        self.assertEqual(unread.UNSHOWN[31600], {line(t) for t in ('Do a flip!', 'FLIP', 'Take it easy!')})
        self.assertLess({line('Wanna hit the movies sometime?'), line('Fr')}, unread.UNSHOWN[31200, 1])
        self.assertEqual(len(unread.UNSHOWN[31200, 1]), 15)
        self.assertIn(crc32(unread.PICKED_SALT + b'Yiew'), unread.UNSHOWN[31700, 1])        # (the job tutorial's menu)
        self.assertEqual(len(unread.UNSHOWN[31100, 22]), 12)        # (a test menu's four answers, each one's win and loss)
        # (days Battle of the Schools' timetable never gives, and an `else` Volume 4 can't come to)
        for episode in (314, 315):
            self.assertIn(line("Wednesday afternoon is your 'free study', so you head home for the day..."),
                          unread.UNSHOWN[300, episode])
        self.assertLess({line('Is that bad?'), line('Scene before!'), line('Scene after!')}, unread.UNSHOWN[101])
        self.assertEqual(unread.UNSHOWN[1101, 7],
                         {line('Achieving a grade of A or higher will unlock a special bonus scene!')})

    def test_an_answer_never_shown_isnt_counted(self):
        # High School Story's hidden `...`, where a timer lands (188 stories stopped at 99%); a `...` to pick counts, and
        # so does one shown by the story's own word
        words, refs = text_words('Go', '...')
        for shown, answers in (((0x1a, 0), {'Go'}), ((0x1a, 1), {'Go', '...'}), ((0x40, 3), {'Go', '...'})):
            count = unread.count_programs({25001: program(
                (0x1a, refs[0]), (0x1a, 1), (0x1a, 1), (0x1f, 3 << 8 | 3), (0x1a, refs[1]), (0x1a, 2), shown,
                (0x1f, 3 << 8 | 3), 0x33, words=words)})
            self.assertEqual(count.answers, {crc32(unread.PICKED_SALT + a.encode()) for a in answers}, shown)

    def test_an_answer_named_as_never_shown_isnt_counted(self):
        # The Bright Lights' job tutorial: its menu's answer, by its checksum in the read-lines record
        words, refs = text_words('Yiew', 'Pass')
        made = {25001: program(*(word for ref, number in zip(refs, (1, 2)) for word in
                                 ((0x1a, ref), (0x1a, number), (0x1a, 1), (0x1f, 3 << 8 | 3))), 0x33, words=words)}
        yiew, other = (crc32(unread.PICKED_SALT + a) for a in (b'Yiew', b'Pass'))
        self.assertEqual(unread.count_programs(made).answers, {yiew, other})
        self.assertEqual(unread.count_programs(made, unshown=frozenset({yiew})).answers, {other})

    def test_an_answer_whose_word_is_worked_out_somewhere_counts(self):
        # audit FXE-7: a word set to 0 at first and by a comparison later looked like one never shown.
        words, refs = text_words('Go', '...')
        def store(*value): return (0x1a, 40), *value, 0x3E, 0x15
        zero, worked_out = store((0x1a, 0)), store((0x1a, 3), (0x1a, 2), 0x0C)
        for stores, answers in ((zero, {'Go'}), (zero + zero, {'Go'}), (zero + worked_out, {'Go', '...'}),
                                (zero + store((0x1a, 1)), {'Go', '...'})):
            count = unread.count_programs({25001: program(
                *stores, (0x1a, refs[0]), (0x1a, 1), (0x1a, 1), (0x1f, 3 << 8 | 3), (0x1a, refs[1]), (0x1a, 2), (0x40, 40),
                (0x1f, 3 << 8 | 3), 0x33, words=words)})
            self.assertEqual(count.answers, {crc32(unread.PICKED_SALT + a.encode()) for a in answers}, stores)

    def test_a_storys_own_unshown_text_is_left_out_as_it_is_measured(self):
        # audit FXE-8: only the table was looked at, not that a count asks it by pack and episode.
        from unittest import mock
        asked = []

        def counted(*_, unshown=frozenset(), **__):
            asked.append(unshown)
            return unread.Count(frozenset(), frozenset())
        library = mock.Mock(closed=False, remember_checks=False)
        with mock.patch.object(unread, 'count_programs', counted), mock.patch.object(unread, 'counted', return_value=True), \
                mock.patch.object(unread, '_held', return_value={}), mock.patch('exp_runtime.runtime.split_of', return_value=None):
            for pack, episode in ((1101, 7), (31300, 12), (31100, 79), (31200, 1), (1101, 8), (31600, 2)):
                unread.measure(library, dict(id='a', name='A.exp', pack_id=pack, episode_id=episode))
        self.assertEqual(asked, [unread.UNSHOWN[1101, 7], unread.UNSHOWN[31300, 12], unread.UNSHOWN[31100, 79],
                                 unread.UNSHOWN[31200, 1], frozenset(),
                                 unread.UNSHOWN[31600]])

    def test_the_bubble_games_lines_count_as_it_is_on(self):
        from exp_runtime.hss_services import HSS_BUBBLES_QUERY
        self.assertIn(HSS_BUBBLES_QUERY, unread.MINIGAME_QUERIES)

    def test_a_brew_line_of_speech_and_asides_counts_as_its_parts(self):
        # brew.py's shown_parts: `"What?!" (Is she for real?)` is shown as the speech, then the aside as a thought
        count = self.lines_of('"What?!" (Is she for real?)', '(Whispers.) "Calm down."', paged=True)
        self.assertEqual(count.lines, {line('What?!'), line('Is she for real?'), line('(Whispers.) "Calm down."')})

    def test_a_brew_event_opener_reads_with_or_without_its_dots(self):
        # brew.py's dots: `After class.` opening an event shows as `After class...` while its badge is up
        count = self.lines_of('After class.', 'Lunchtime...', paged=True)
        self.assertEqual(unread.progress(count, ['25002:1:%d' % line('After class...')]), (1, 2))
        self.assertEqual(unread.progress(count, ['25002:1:%d' % line('After class.')]), (1, 2))
        self.assertEqual(unread.progress(count, ['25002:1:%d' % line('Lunchtime.....')]), (0, 2))
        self.assertEqual(unread.decode(unread.encode(count)), count)

    def test_a_calendar_sims_templates_and_pieces_arent_counted(self):
        # Fall '06's and Hollywood's scripts hand the pass format templates and pieces of other lines (BUILT_PACKS)
        texts = ('%s seems to be trying to get my attention.', 'es and gentlemen!', ', right?', ' happy.', '!', 'A',
                 'Rock|Paper', 'SR...', 'Nabb!', '', 'Scoring 60-69% yields a D.', '(Gulp.)', '"Hi."', "'Sup.", '...', '$USR...', 'Bye!', 'Lisa McNabb!')
        count = self.lines_of(*texts, built=True)
        # ('': a message panel's key; '...', the tail of '$USR...', may be a piece: left out, as any tail cut after a letter)
        self.assertEqual(count.lines, {line(t) for t in texts[9:] if t != '...'})
        # (any other story: all but the template and the marks alone, `!` and `...`)
        self.assertEqual(len(self.lines_of(*texts).lines), len(texts) - 3)

    def test_a_percentage_never_rounds_to_all_or_nothing(self):
        self.assertEqual([unread.percent(r, t) for r, t in ((0, 50), (1, 500), (499, 500), (250, 500), (5, 5), (0, 0))],
                         [0, 1, 99, 50, 100, 100])

    def test_every_pack_is_counted(self):
        # (Fall '06 and Surviving Hollywood since 2026-12-09, with BUILT_PACKS' rule)
        for pack in (101, 31000, 31100, 31200, 31300, 31400, 31500, 31600, 31650, 31700, 31900, 32000, None):
            self.assertTrue(unread.counted(dict(id='x', pack_id=pack)))
        self.assertEqual(unread.BUILT_PACKS, {31200, 31700})


class KeptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.opened = []

        def open_episode(key):
            self.opened.append(key)
            return SimpleNamespace(programs={25001: branching_program()})
        self.library = SimpleNamespace(directory=self.root, remember_checks=True, open_episode=open_episode)

    def test_a_count_is_made_once_kept_and_read_back(self):
        record = dict(id='e' * 64, name='Story.exp', pack_id=101)
        self.assertIsNone(unread.known(self.library, record))
        made = unread.measure(self.library, record)
        self.assertEqual(made.total, 4)
        self.assertEqual(unread.known(self.library, record), made)
        self.assertEqual(len(list((self.root / 'derived').glob(f'unread-{unread.COUNT_VERSION}-eee*.bin'))), 1)
        fresh = SimpleNamespace(directory=self.root)        # (another opening of the library: from the file)
        self.assertEqual(unread.known(fresh, record), made)
        self.assertEqual(self.opened, [record['id']])
        self.assertEqual(unread.decode(unread.encode(made)), made)
        with self.assertRaises(ValueError):
            unread.decode(unread.encode(made)[:-1])
        old = self.root / 'derived' / 'unread-9-eee.bin'        # (another version's: removed as a new one is kept, once)
        old.write_bytes(b'')
        unread.measure(self.library, record)
        self.assertTrue(old.exists())
        self.library._old_counts_dropped = False
        unread.measure(self.library, record)
        self.assertFalse(old.exists())

    def test_lists_asking_together_get_each_count_made_once_on_one_worker(self):
        # (g54, 2026-12-09: each sort's new list started its own thread; 18 counted High School Story at once)
        import threading
        import time
        gate = threading.Event()
        opened = self.library.open_episode

        def slow(key):
            gate.wait(5)
            return opened(key)
        self.library.open_episode = slow
        records = [dict(id=c * 64, name=f'{c}.exp', pack_id=101) for c in 'abc']
        for _ in range(3):                                  # (three lists, each asking for every row)
            for record in records:
                unread.request(self.library, record)
        workers = [t for t in threading.enumerate() if t.name == 'episode-unread']
        self.assertEqual(len(workers), 1)
        gate.set()
        workers[0].join(5)
        self.assertEqual(sorted(self.opened), [r['id'] for r in records])
        self.assertEqual(unread.made(self.library), 3)
        unread.request(self.library, records[0])            # (made: nothing more to do)
        time.sleep(0.05)
        self.assertEqual(len(self.opened), 3)

    def test_an_uncounted_story_or_an_unreadable_one_shows_nothing(self):
        from unittest import mock
        with mock.patch.object(unread, 'UNCOUNTED_PACKS', frozenset({31700})):
            self.assertIsNone(unread.measure(self.library, dict(id='t' * 64, pack_id=31700)))
        self.assertEqual(self.opened, [])

        def broken(key):
            raise OSError('gone')
        self.library.open_episode = broken
        with self.assertLogs(level='WARNING'):
            self.assertEqual(unread.measure(self.library, dict(id='b' * 64, name='Broken.exp')).total, 0)


if __name__ == '__main__':
    unittest.main()
