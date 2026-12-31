"""tools/translate: the KiWi call-site rewriter and the New Rules shims, on authored programs (no original content)."""
import importlib.util
import os
from collections import Counter
from dataclasses import replace
from pathlib import Path
import re
import shutil
import struct
import sys
import unittest

from exp_runtime.decode.bytecode import OPERAND_OPCODES, decode_program
from exp_runtime.vm import KiwiVM, StopKind, linked_layout as nr_linked_layout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
from kiwi_rewrite import Rewriter  # noqa: E402

HAS_PIL = importlib.util.find_spec('PIL') is not None
HAS_NUMPY = importlib.util.find_spec('numpy') is not None


def text_words(text):
    data = text.encode('latin-1') + b'\0'
    data += b'\0' * (len(data) % 2)
    return [data[i] << 8 | data[i + 1] for i in range(0, len(data), 2)]


def program(*instructions, words=(), gap=0):
    code = bytearray()
    for item in instructions:
        op, arg = item if isinstance(item, tuple) else (item, None)
        code.append(op)
        if op in OPERAND_OPCODES:
            code.extend(struct.pack('>H', arg & 0xFFFF))
    header = b'kiwi\x02\x00\x00' + struct.pack('>4H', len(words), gap, 0, len(instructions))
    return decode_program(header + struct.pack(f'>{len(words)}H', *words) + code)


def call(service, argc):
    return (0x1F, service << 8 | argc)


def yields(prog, results=(), limit=50):
    """(service, args) of every yield until the program halts; each yield is answered from `results`, then 0."""
    vm, out, results = KiwiVM(prog), [], list(results)
    for _ in range(limit):
        stop = vm.run()
        if stop.kind == StopKind.HALT:
            return out
        out.append((stop.yield_id, stop.args))
        vm.resume(results.pop(0) if results else 0)
    raise AssertionError('program did not halt')


class RewriterTests(unittest.TestCase):
    def test_rename_keeps_arguments(self):
        source = program((0x1A, 5), (0x1A, 6), call(1, 2), 0x33)
        rewriter = Rewriter(source)
        (pc, service, argc), = rewriter.calls()
        rewriter.rename(pc, 22)
        self.assertEqual(yields(rewriter.finish()), [(22, (5, 6))])

    def test_shim_reorders_arguments_and_returns_the_new_service_result(self):
        # f(a, b) -> service 13 (b, a + 100); the original code then pushes R and passes it to service 99
        source = program((0x1A, 3), (0x1A, 4), call(40, 2), 0x21, call(99, 1), 0x33)
        rewriter = Rewriter(source)
        pc = rewriter.calls()[0][0]

        def build(s):
            s.arg(2); s.arg(1); s.push(100); s.emit(0x50); s.call(13, 2)
        rewriter.redirect(pc, 'swap', build)
        self.assertEqual(yields(rewriter.finish(), results=[7]), [(13, (4, 103)), (99, (7,))])

    def test_shared_shim_serves_every_site_and_select_maps_values(self):
        source = program((0x1A, 1), call(24, 1), (0x1A, 4), call(24, 1), (0x1A, 9), call(24, 1), 0x33)
        rewriter = Rewriter(source)
        for pc, _, _ in rewriter.calls():
            rewriter.redirect(pc, 'map', lambda s: (s.select(1, {1: 10, 4: 40}, -1), s.call(5, 1)))
        result = rewriter.finish()
        self.assertEqual(yields(result), [(5, (10,)), (5, (40,)), (5, (-1,))])
        self.assertEqual(len(rewriter.shims), 1)

    def test_prologue_runs_before_the_first_instruction(self):
        source = program((0x1A, 2), call(30, 1), 0x33)
        rewriter = Rewriter(source)
        rewriter.prologue(lambda s: (s.push(199), s.call(75, 1)))
        self.assertEqual(yields(rewriter.finish()), [(75, (199,)), (30, (2,))])

    def test_a_prologue_keeps_a_save_return_at_instruction_0(self):
        # Dancing Queen's 25106 opens by calling its main function: SAVE_RETURN, JUMP; the return lands on its HALT.
        source = program(0x42, (0x29, 3), 0x33, (0x1A, 2), call(30, 1), 0x43)
        rewriter = Rewriter(source)
        rewriter.prologue(lambda s: (s.push(199), s.call(75, 1)))
        self.assertEqual(yields(rewriter.finish()), [(75, (199,)), (30, (2,))])

    def test_appended_text_is_addressable(self):
        source = program(call(8, 0), 0x33)
        rewriter = Rewriter(source)
        pc = rewriter.calls()[0][0]
        rewriter.redirect(pc, 'title', lambda s: (s.text('Hello'), s.call(8, 1)))
        result = rewriter.finish()
        (_, (address,)), = yields(result)
        vm = KiwiVM(result)
        self.assertEqual(struct.pack('>3H', *(vm.data[address + i] for i in range(3))), b'Hello\0')

    def test_a_call_into_absent_code_runs_a_shim_that_reads_its_arguments(self):
        # A New Rules story calling its linked library: push the arguments, SAVE_RETURN, JUMP past its own code; the
        # caller drops the arguments and reads B.
        source = program((0x1A, 5), (0x1A, 7), 0x42, (0x29, 9999), (0x19, 2), 0x08, call(30, 1), 0x33)
        rewriter = Rewriter(source)
        rewriter.replace_call(3, 'library', 2, lambda s: (s.arg(2), s.arg(1), s.call(31, 2), s.push(4), s.emit(0x04)))
        self.assertEqual(yields(rewriter.finish()), [(31, (7, 5)), (30, (4,))])

    def test_zero_gap_makes_unwritten_words_read_as_zero(self):
        source = program((0x40, 1), call(9, 1), 0x33, words=[0], gap=4)       # reads gap word 1
        with self.assertRaises(Exception):
            yields(Rewriter(source).finish())                                 # SHS leaves the gap uninitialised
        self.assertEqual(yields(Rewriter(source, zero_gap=True).finish()), [(9, (0,))])


@unittest.skipUnless(HAS_PIL, "tools/translate/shs11.py needs Pillow")
class RetryLoopTests(unittest.TestCase):
    """SHS '11's The New Girl: a caller who doesn't answer calls the menu again (3.44 follow-up, 2026-12-18)."""
    MENU, CALLER, SETTER = 13, 22, 5

    def source(self):
        # main calls the menu, then reports N (data word 0). The menu asks (60) and calls the caller last thing; the
        # caller reads N into local0, asks (50) and, unanswered, calls the menu back; then N = local0 + 1, as '11 unwinds.
        return program(
            0x42, (0x29, self.MENU), (0x40, 0), call(91, 1), 0x33,
            0x48, 0x4A, (0x41, -4), (0x41, -3), 0x3E, 0x15, 0x22, 0x43,                          # 5: N = value
            0x48, 0x4A, call(60, 0), 0x21, (0x2B, 3), 0x42, (0x29, self.CALLER), 0x22, 0x43,     # 13: the menu
            0x48, 0x4A, (0x1B, 0), 0x5F, (0x40, 0), 0x3E, 0x15, 0x5F, 0x3F, call(50, 1), 0x21,   # 22: a caller
            (0x2B, 3), 0x42, (0x29, self.MENU),
            (0x1A, 0), 0x5F, 0x3F, 0x5B, 0x50, 0x42, (0x29, self.SETTER), 0x16, 0x22, 0x43,
            words=[0])

    def play(self, prog, retries):
        answers = [1, 1] * retries + [1, 0, 0]          # call, no answer (x retries); call, answered; alone
        vm, out, deepest = KiwiVM(prog), [], 0
        while True:
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                return out, deepest
            deepest = max(deepest, vm.sp)
            out.append((stop.yield_id, stop.args))
            vm.resume(answers.pop(0) if answers else 0)

    def test_unanswered_calls_loop_without_growing_the_stack_and_play_the_same(self):
        import shs11_story
        rewriter = Rewriter(self.source())
        self.assertEqual(shs11_story.retry_loops(rewriter), 1)
        looped = rewriter.finish()
        before, before_depth = self.play(self.source(), 20)
        after, after_depth = self.play(looped, 20)
        self.assertEqual(after, before)
        self.assertEqual(after[-1], (91, (1,)))           # N set once the chain is over
        self.assertLess(after_depth, 16)
        self.assertGreater(before_depth, 100)
        with self.assertRaises(Exception):
            self.play(self.source(), 300)                 # the original overflows the 0x400-word stack
        self.assertEqual(self.play(looped, 300)[0][-1], (91, (1,)))

    def test_a_script_without_the_pattern_is_left_alone(self):
        import shs11_story
        rewriter = Rewriter(program((0x1A, 2), call(30, 1), 0x33))
        self.assertEqual(shs11_story.retry_loops(rewriter), 0)


@unittest.skipUnless(HAS_PIL, 'tools/translate/nr_art.py needs Pillow')
class NewRulesShimTests(unittest.TestCase):
    def setUp(self):
        import newrules
        self.nr = newrules

    def translate_calls(self, source, names=None, music=True, primary=1, sexes=None, episode_id=0, quiet=(),
                        borrowed=None, borrowed_themes=None, extra_speaker=None):
        nr = self.nr
        rewriter = Rewriter(source, zero_gap=True)
        last_line = rewriter.words([-1])
        report = nr.Report()
        for pc, service, argc in rewriter.calls():
            if service in nr.RENAME:
                rewriter.rename(pc, nr.RENAME[service])
                continue
            nr.HANDLERS[service](rewriter, pc, argc, dict(
                last_line=last_line, rid=25001, bank_of={}, report=report, program=source,
                music={} if music else None, names=names or {}, primary=primary, service=service,
                keyboard_guards=nr.keyboard_guards(source), scores=Counter(),
                scene_players=nr.scene_players(source, names or {}, Counter()), sexes=sexes or {},
                episode_id=episode_id, quiet_transitions=set(quiet), borrowed=borrowed or {},
                borrowed_themes=borrowed_themes or {},
                extra_speaker=extra_speaker or (lambda name: (nr.EXTRA_SPEAKER, 27000, 2))))
        return rewriter.finish(), report

    def test_a_service_with_no_translation_stops_the_story(self):
        # audit TRN-6: it answered 0 and went on, with a line in the log.
        from types import SimpleNamespace
        nr = self.nr
        art = SimpleNamespace(backdrop=lambda: None)
        with self.assertRaisesRegex(nr.TranslateError, 'script 25001 at 1: no translation for service 99'):
            nr.translate(nr.Episode(9, 'Test', {25001: program((0x1A, 1), call(99, 1), 0x33)}), art)

    def test_the_minigame_library_keeps_its_place_and_calls_the_arena_services(self):
        # New Rules' library 25200 is a linked segment (VM_SPEC.md 2.3): its calls are renamed (arena 50-57, the frame
        # wait 29, formats 5... to 200-212; random and globals to SHS's), and nothing moves.
        from test_vm_linked import linked
        nr = self.nr
        library = linked((0x1A, 3), call(6, 1), (0x1A, 707), call(53, 1), call(29, 0), (0x1A, 1900), call(16, 1), 0x43,
                         words=(1, 2), data_boundary=50, code_boundary=100)
        out = nr.translate_library(library)
        self.assertEqual((out.previous_instruction_count, out.previous_data_count), (100, 50))
        self.assertEqual(out.instructions[0].pc, 100)
        self.assertEqual([i.operand >> 8 for i in out.instructions if i.opcode == 0x1f], [27, 203, 208, 55])
        with self.assertRaisesRegex(nr.TranslateError, 'service 48'):
            nr.translate_library(linked(call(48, 0), 0x43, data_boundary=50, code_boundary=100))
        with self.assertRaisesRegex(Exception, 'appended'):
            Rewriter(library).words([1])                    # a linked segment can't grow

    def test_the_librarys_sound_hooks_play_new_rules_tracks_with_the_addons_music(self):
        # The library's games call its empty sound hooks where the downloads' copies play tracks: the play hook with
        # a sound effect's index (13, right; 1, wrong: 0x5B pushes 1) and the game-music hook. With the addon's music
        # the hooks play them (79 / 80 at MUSIC_BASE + index). The library's code already reaches the KiWi limit, so
        # the shims overwrite a function nothing calls (its room); every other instruction stays where it was.
        from unittest.mock import patch
        from test_vm_linked import linked
        nr = self.nr
        base = nr.LIBRARY_PLAY
        assert nr.LIBRARY_GAME_MUSIC == base + 4
        stub = (0x48, 0x4A, 0x22, 0x43)
        game, room = base + 8, (base + 19, base + 39)
        source = (*stub, *stub, (0x1A, 13), 0x42, (0x29, base), 0x15, 0x5B, 0x42, (0x29, base), 0x15,
                  0x42, (0x29, base + 4), 0x43, *(0x43,) * 20, 0x43)
        library = linked(*source, words=(0,), data_boundary=50, code_boundary=base)
        story = program(0x42, (0x29, game), 0x33)

        def played(segment):
            vm = KiwiVM(story, **nr_linked_layout(segment))
            seen = []
            while (stop := vm.run()).kind == StopKind.YIELD:
                seen.append((stop.yield_id, stop.args))
                vm.resume(0)
            return seen
        def code(instructions):
            return [(i.pc, i.opcode, i.operand) for i in instructions]
        with patch.object(nr, 'LIBRARY_ROOM', (room,)):
            out = nr.translate_library(library, music=True)
            self.assertEqual(played(out), [(79, (nr.MUSIC_BASE + 13,)), (79, (nr.MUSIC_BASE + 1,)),
                                           (80, (nr.MUSIC_BASE + nr.GAME_MUSIC_TRACK, 0))])
            self.assertEqual(len(out.instructions), len(library.instructions))
            self.assertEqual([out.instructions[0].opcode, out.instructions[4].opcode], [0x29, 0x29])
            self.assertEqual(code(out.instructions[8:19]), code(library.instructions[8:19]))
            self.assertEqual(code(out.instructions[39:]), code(library.instructions[39:]))
            self.assertEqual(played(nr.translate_library(library)), [])       # no music in the addon: still empty
            music = linked(*source[:12], (0x1A, 8), *source[13:], words=(0,), data_boundary=50, code_boundary=base)
            with self.assertRaisesRegex(nr.TranslateError, 'track 8'):
                nr.translate_library(music, music=True)                       # a music track would need 80

    def test_arena_additions_find_their_code_by_its_shape_and_run_before_it(self):
        # A download's copy of Rhythm (its good-note branch, entered by the jump at 0) and of Rhyme (its wrong answer,
        # entered at 13): each site is found by its code's shape, addresses aside, and its addition runs first, the
        # right jingle (79) and the shake (202 with SHAKE), then the code that was there (52: 708 = 1 or 2).
        nr = self.nr
        rhythm = [(0x29, 2), (0x28, 73), (0x1A, 708), 0x5B, (0x1F, 0x3402), 0x62, (0x40, 5), 0x3E, 0x15, (0x40, 6),
                  (0x1A, 1500), 0x53, 0x33]
        rhyme = [(0x29, 16), 0x15, (0x28, 19), (0x1A, 708), (0x1A, 2), (0x1F, 0x3402), 0x5B, 0x42, (0x29, 40), 0x15,
                 0x61, (0x1A, 4000), 0x3E, 0x33]
        source = program(*rhythm, *rhyme, words=(0,) * 8)
        rewriter = Rewriter(source, zero_gap=True)
        made = nr.arena_additions(rewriter, source, music=True)
        self.assertEqual(made, [('rhythm good note', 2), ('rhyme wrong answer', 16)])
        out = rewriter.finish()
        self.assertEqual(len([i for i in out.instructions if i.pc < len(source.instructions)]),
                         len(source.instructions))

        def first_calls(start):
            vm = KiwiVM(out)
            vm.pc = start
            seen = []
            while len(seen) < 2 and (stop := vm.run()).kind == StopKind.YIELD:
                seen.append((stop.yield_id, stop.args))
                vm.resume(0)
            return seen
        self.assertEqual(first_calls(0), [(79, (nr.MUSIC_BASE + 13,)), (52, (708, 1))])
        from exp_runtime.nr_arena import SHAKE
        self.assertEqual(first_calls(13), [(202, (SHAKE, nr.ARENA_SHAKE_MS)), (52, (708, 2))])
        self.assertEqual([name for name, _ in nr.arena_additions(Rewriter(source), source, music=False)],
                         ['rhyme wrong answer'])                    # no music: the shake alone

    def test_a_library_call_enters_the_librarys_own_game_where_the_player_has_the_arena(self):
        # The story calls the game at 100 with two arguments; the library leaves 42 in B. With the arena (70(200)
        # answers 1) the shim asks whether to skip the game (213: -1 plays it), then drops its frame and jumps there,
        # so the story reads the library's own result; a skip's answer is the result instead. Without the arena, the
        # word game plays as before.
        from test_vm_linked import linked
        nr = self.nr
        library = linked((0x1A, 42), 0x04, 0x43, data_boundary=50, code_boundary=100)
        story = program((0x1A, 7), (0x1A, 0), 0x42, (0x29, 100), (0x19, 2), 0x08, (0x1F, 0x0D01), 0x33,
                        words=text_words('intro'))
        rewriter = Rewriter(story, zero_gap=True)
        for pc, entry, argc in nr.library_calls(story):
            rewriter.replace_call(pc, ('library', 'rhythm', 0), argc,
                                  lambda s, entry=entry: nr.library_game(s, 'rhythm', 0, None, True, False, entry))
        out = rewriter.finish()

        def play(arena, skip=-1):
            vm = KiwiVM(out, **nr_linked_layout(library))
            stop = vm.run()
            self.assertEqual((stop.yield_id, stop.args), (70, (nr.ARENA_QUERY,)))
            vm.resume(arena)
            seen = []
            while (stop := vm.run()).kind == StopKind.YIELD and len(seen) < 20:
                seen.append((stop.yield_id, stop.args))
                vm.resume(skip if stop.yield_id == nr.ARENA_SKIP else 0)
            return seen
        self.assertEqual(play(1), [(nr.ARENA_SKIP, ()), (13, (42,))])
        self.assertEqual(play(1, skip=5), [(nr.ARENA_SKIP, ()), (13, (5,))])     # skipped: the story reads 5
        self.assertIn(71, [service for service, _ in play(0)])

    def test_a_downloads_arena_round_is_found_and_its_platform_query_asks_the_player(self):
        # The download's own arena game (the function at 9 calls a helper at 16 that waits a frame, 29, then opens the
        # panel, 50) is renamed to the player's arena services; its platform query (32(1)) before the call to the game
        # answers 2 where the player has the arena, else 1. A query elsewhere still answers 1. The story's call into the
        # game first asks whether to skip it (213): -1 plays it; a result skips it, read from B.
        nr = self.nr
        source = program((0x1A, 1), call(32, 1), 0x42, (0x29, 9), 0x33,                       # 0-4: the story
                         (0x1A, 1), call(32, 1), 0x33, 0x33,                                    # 5-8: another query
                         0x48, 0x4A, 0x42, (0x29, 16), call(50, 0), 0x22, 0x43,                 # 9-15: the game
                         call(29, 0), 0x43)
        pcs, guards = nr.arena_code(source)
        self.assertEqual(guards, {1})
        self.assertEqual(nr.arena_calls(source), {3: 9})
        self.assertTrue({13, 16} <= pcs and not {1, 6} & pcs)
        rewriter = Rewriter(source, zero_gap=True)
        rewriter.replace_call(3, ('arena entry', 9), 0, lambda s: nr.arena_entry(s, 9))
        for pc, service, argc in rewriter.calls():
            if pc in pcs and service in nr.ARENA_SERVICES:
                rewriter.rename(pc, nr.ARENA_SERVICES[service])
            elif service == 32:
                nr.build_query(rewriter, pc, argc, dict(keyboard_guards=set(), arena_guards=guards))
        out = rewriter.finish()
        services = [i.operand >> 8 for i in out.instructions if i.opcode == 0x1f]
        self.assertIn(200, services)
        self.assertIn(208, services)
        self.assertIn(70, services)
        vm = KiwiVM(out)
        stop = vm.run()
        self.assertEqual((stop.yield_id, stop.args), (70, (nr.ARENA_QUERY,)))
        vm.resume(1)                                                # the query answers 2: the game plays
        self.assertEqual(vm.run().yield_id, nr.ARENA_SKIP)
        vm.resume(-1)
        self.assertEqual(vm.run().yield_id, 208)
        vm.resume(0)
        self.assertEqual(vm.run().yield_id, 200)
        vm = KiwiVM(out)
        vm.run(); vm.resume(1)
        vm.run(); vm.resume(4)                                      # skipped with 4
        self.assertEqual((vm.run().kind, vm.b), (StopKind.HALT, 4))

    def test_king_of_diss_lite_borrows_the_full_storys_expressions_and_crowd_colour(self):
        # Lite's 40 has no expression word and its crowd lists the offscreen group (gray); a line the full story also
        # has takes its expression (Hector standing in for Kim, whom Lite leaves out), and its crowd the full colour.
        from unittest.mock import patch
        from types import SimpleNamespace
        nr = self.nr
        crowd = 0
        words = text_words('crowd') + text_words('Go, Josh!') + text_words('Welcome back!') + text_words('Lite only.')
        cheer, welcome, own = (len(text_words('crowd')), len(text_words('crowd') + text_words('Go, Josh!')),
                               len(text_words('crowd') + text_words('Go, Josh!') + text_words('Welcome back!')))
        lite = program((0x1A, welcome), (0x1A, 19), call(40, 2), (0x1A, own), (0x1A, 19), call(40, 2),
                       (0x1A, crowd), (0x1A, cheer), (0x1A, 20), (0x1A, 0), call(42, 4), 0x33, words=words)
        full = program((0x1A, welcome), (0x1A, 20), (0x1A, 2), call(40, 3),
                       (0x1A, crowd), (0x1A, cheer), (0x1A, 5), (0x1A, 0), (0x1A, 9), (0x1A, 0), call(42, 6),
                       0x33, words=words)
        names = {id(lite): ({'hector': {19}, 'offscreen group': {20}}, {19: 1, 20: -1}),
                 id(full): ({'kim': {20}, 'megan': {5}, 'bob': {9}, 'offscreen group': {37}}, {20: 0, 5: 0, 9: 1})}

        def discover(episode, sexes=None):
            found, found_sexes = names[id(episode.scripts[25001])]
            sexes.update(found_sexes)
            return {}, found
        with patch.object(nr, 'discover', discover):
            expressions, themes = nr.borrowed_presentation(SimpleNamespace(scripts={25001: lite}),
                                                           SimpleNamespace(scripts={25001: full}))
        calls = [i.pc for i in lite.instructions if i.opcode == 0x1f]
        self.assertEqual(expressions, {(25001, calls[0]): 2})          # "Lite only." has nothing to borrow
        self.assertEqual(themes, {(25001, calls[2]): 0})                # Megan and Bob: New Rules' yellow banner
        result, _ = self.translate_calls(lite, sexes={19: 1, 20: -1},
                                         borrowed=expressions, borrowed_themes=themes)
        self.assertEqual(yields(result)[:2], [(13, (welcome, 19, nr.EXPRESSION[2])), (13, (own, 19))])
        self.assertNotIn(54, [service for service, _ in yields(result)])        # no gray narration key for the crowd
        result, _ = self.translate_calls(lite, sexes={19: 1, 20: -1})
        self.assertNotIn(54, [service for service, _ in yields(result)])        # without them: a crowd is yellow too
                                                                                # (owner, 2026-11-18)

    def test_mode_lines_keep_the_thought_prefix_and_drop_other_box_modes(self):
        words = text_words('hm.')
        source = program((0x1A, -2), (0x1A, 0), (0x1A, 3), call(40, 3),
                         (0x1A, -5), (0x1A, 0), (0x1A, 3), call(40, 3),
                         (0x1A, 0), (0x1A, 3), (0x1A, 4), call(40, 3), 0x33, words=words)
        result, _ = self.translate_calls(source)
        # A thought stays its thinker's: no one becomes the player (King of Diss's Mrs. Faulkner thinks too).
        self.assertEqual(yields(result), [(13, (-2, 0, 3)), (13, (0, 3)), (13, (0, 3, 1))])

    def test_named_lines_speak_as_the_character_or_under_the_name(self):
        # An empty name is the character speaking; another name ("girl", "kay and kel") is shown over the first
        # listed character's portrait, its own name kept and put back; a line without a character has no portrait.
        empty, crowd = 0, 1
        words = [0] + text_words('kay and kel') + text_words('hey!')
        line = 1 + len(text_words('kay and kel'))
        source = program((0x1A, empty), (0x1A, line), (0x1A, 6), call(41, 3),
                         (0x1A, crowd), (0x1A, line), (0x1A, 6), (0x1A, 2), (0x1A, 7), (0x1A, 2), call(42, 6),
                         (0x1A, crowd), (0x1A, line), call(41, 2), 0x33, words=words)
        result, _ = self.translate_calls(source)
        events = yields(result)
        kept = events[2][1][1]
        partner, expression = self.nr.DUET_KEYS
        nr = self.nr
        # A two-speaker line makes its first-named speaker (here the first listed: the name names neither) SHS's
        # primary speaker (74) for the line, then the player again (PLAYER_KEY). A line without a character is
        # New Rules' default yellow banner: SHS's own named line, no colour key.
        self.assertEqual(events, [(13, (line, 6)), (74, (6,)), (61, (6, kept)), (64, (6, crowd)),
                                  (54, (partner, 7 + 1)), (54, (expression, 2)), (13, (line, 6, 2)),
                                  (54, (partner, 0)), (55, (nr.PLAYER_KEY,)), (74, (0,)), (64, (6, kept)),
                                  (15, (crowd, line))])

    def test_named_lines_without_a_portrait_take_new_rules_bubble_colour(self):
        # h.java d: one listed character's colour, the colour several share, else New Rules' default yellow banner
        # (SHS's own box: no key). A known character speaking over someone else (King of Diss's Ryan over Chris) speaks
        # with their own portrait (owner, 2026-11-18; New Rules showed none).
        nr = self.nr
        group = 'all the guys in the crowd'                  # an unseen group the owner left to New Rules' rule
        words = text_words(group) + text_words('ryan') + text_words('hey!')
        kids, ryan, line = 0, len(text_words(group)), len(text_words(group) + text_words('ryan'))
        source = program((0x1A, kids), (0x1A, line), (0x1A, 5), (0x1A, 0), (0x1A, 9), (0x1A, 0), call(42, 6),
                         (0x1A, kids), (0x1A, line), (0x1A, 6), (0x1A, 0), (0x1A, 9), (0x1A, 0), call(42, 6),
                         (0x1A, ryan), (0x1A, line), (0x1A, 6), call(41, 3),
                         (0x1A, ryan), (0x1A, line), (0x1A, 17), call(41, 3), 0x33, words=words)
        sexes = {5: 0, 6: 1, 9: 1, 17: 1}
        result, report = self.translate_calls(source, names={'ryan': {17}}, sexes=sexes)
        themes = [args[1] for service, args in yields(result) if service == 54 and args[0] == nr.NARRATION_KEY]
        self.assertEqual(themes, [1, 0])                    # mixed group: yellow (no key); two boys: blue
        self.assertEqual([args for service, args in yields(result) if service in (13, 15)][-2:], [(line, 17)] * 2)
        self.assertEqual(report.owner_named, 1)             # Ryan off stage
        self.assertEqual(nr.bubble_theme([37], {37: -1}), 3)          # the offscreen group (King of Diss's TV): gray
        self.assertEqual(nr.bubble_theme([], {}), 0)                  # no one listed: yellow
        self.assertEqual(nr.bubble_theme([12], {}), 0)                # unknown: yellow

    def test_the_owners_colours_for_things_crowds_and_voices(self):
        # Owner, 2026-11-18 (TRANSLATION_AUDITS.md §4): things gray, crowds yellow whoever is listed, a voice by who
        # speaks it (else gray); names shown without all capitals.
        nr = self.nr
        self.assertEqual(nr.named_theme('Phone', 'Ring!', [6], {6: 1}), nr.GRAY)
        self.assertEqual(nr.named_theme('WIPERS', 'Squeak.', [], {}), nr.GRAY)
        self.assertEqual(nr.named_theme('Crowd', 'Yay!', [6, 9], {6: 1, 9: 1}), nr.YELLOW)
        self.assertEqual(nr.named_theme('Voice', 'Yes. That would be Kim...', [], {}), nr.BLUE_THEME)
        self.assertEqual(nr.named_theme('Voice', 'Hello?', [], {}), nr.GRAY)
        self.assertIsNone(nr.named_theme('The guys', 'Hey!', [6], {6: 1}))       # New Rules' own rule
        self.assertEqual([nr.shown_name(n) for n in ('CROWD', 'HORN', 'Kel', 'TV', 'A', None)],
                         ['Crowd', 'Horn', 'Kel', 'TV', 'A', None])
        words = text_words('CROWD') + text_words('Go!')
        line = len(text_words('CROWD'))
        result, report = self.translate_calls(program((0x1A, 0), (0x1A, line), (0x1A, 6), (0x1A, 0), (0x1A, 9), (0x1A, 0),
                                                      call(42, 6), 0x33, words=words), sexes={6: 1, 9: 0})
        (_, (plate, said)), = yields(result)
        self.assertEqual(said, line)
        data = KiwiVM(result).data
        self.assertEqual(struct.pack('>3H', *(data[plate + i] for i in range(3))), b'Crowd\0')
        self.assertEqual(report.owner_named, 1)

    def test_a_speaker_the_cast_lacks_takes_the_owners_look(self):
        # The loudspeaker (the sports announcer's look), the newswoman (the clerk's) and Ryan's mom speak as a
        # character of their own (EXTRA_LOOKS), in their colour and without a badge.
        nr = self.nr
        words = text_words('Loudspeaker') + text_words('Attention!')
        line = len(text_words('Loudspeaker'))
        asked = []

        def extra_speaker(name):
            asked.append(name)
            return nr.EXTRA_SPEAKER, 27000, 1
        result, report = self.translate_calls(program((0x1A, 0), (0x1A, line), (0x1A, 6), (0x1A, 0), call(42, 4),
                                                      0x33, words=words), sexes={6: 1}, extra_speaker=extra_speaker)
        c = nr.EXTRA_SPEAKER
        self.assertEqual(asked, ['loudspeaker'])
        self.assertEqual(yields(result), [(52, (c, nr.THEME, 1)), (52, (c, nr.NO_BADGE, 1)), (72, (c, 27000)),
                                          (64, (c, 0)), (13, (line, c))])
        self.assertEqual(report.owner_named, 1)

    def test_train_that_brains_menu_loops_instead_of_growing_the_stack(self):
        # Its "Keep up the brain training?" > Yes calls the menu again as its last act; that call keeps the caller's
        # return (LEAVE for SAVE_RETURN), so the menu loops (owner, 2026-11-18). Other code there is refused.
        nr = self.nr
        source = program(0x42, (0x29, 4), 0x22, 0x43, 0x48, 0x22, 0x43)
        pc = 0
        looped = nr.tail_call_loops(source, 0, 25001)
        self.assertIs(looped, source)                         # not Train That Brain!
        from unittest.mock import patch
        with patch.object(nr, 'TAIL_CALL_LOOPS', ((23, 25001, pc, 4),)):
            looped = nr.tail_call_loops(source, 23, 25001)
            self.assertEqual([i.opcode for i in looped.instructions], [0x22, 0x29, 0x22, 0x43, 0x48, 0x22, 0x43])
            with self.assertRaises(nr.TranslateError):
                nr.tail_call_loops(program(0x42, (0x29, 4), 0x33, 0x43, 0x48, 0x22, 0x43), 23, 25001)

    def test_a_title_card_shows_its_chosen_shs_picture(self):
        # TITLE_CARD_BACKGROUNDS: (download id, script, PC) -> a shared-bank picture, or one per time of day (MODE_KEY).
        from unittest.mock import patch
        nr = self.nr
        words = text_words('Title') + text_words('Sub')
        title, sub = 0, len(text_words('Title'))
        source = program((0x1A, title), (0x1A, sub), (0x1A, 3), (0x1A, 0), call(30, 4), 0x33, words=words)
        pc = next(i.pc for i in source.instructions if i.opcode == 0x1f)
        with patch.dict(nr.TITLE_CARD_BACKGROUNDS, {(9, 25001, pc): 1108}):
            result, _ = self.translate_calls(source, episode_id=9)
        self.assertEqual(yields(result), [(8, (title, sub, 1108, 0))])
        with patch.dict(nr.TITLE_CARD_BACKGROUNDS, {(9, 25001, pc): {0: 1051, 4: 1053}}):
            result, _ = self.translate_calls(source, episode_id=9)
        self.assertEqual(yields(result, [4])[-1], (8, (title, sub, 1053, 0)))
        self.assertEqual(yields(result, [2])[-1], (8, (title, sub, 1051, 0)))      # another mode: the first
        result, _ = self.translate_calls(source, episode_id=10)                     # not listed: its own strip
        self.assertEqual(yields(result, [1])[-1], (8, (title, sub, nr.BACKGROUND_BASE + nr.MODES * 3 + 1, 0)))
        episode = nr.Episode(9, 'Test', {25001: source})
        self.assertEqual(nr.used_scenes(episode, {(25001, pc)}), set())         # a listed card needs no strip

    def test_the_built_in_stories_without_a_card_get_the_owners(self):
        # Owner, 2026-11-11: Dancing Queen takes the smartphone Homecoming Queen's card with its own name; King of Diss, bank 1090
        self.assertEqual(self.nr.ADDED_TITLE_CARDS, {101: ('Dancing Queen', 'Meet the new girl...', 1108),
                                                     1: ('King of Diss', '', 1090)})

    def test_no_transition_falls_just_before_a_game(self):
        # SHS 16 shows its transition when the next panel ends: one queued just before a panel that a game follows
        # would fall between them, so that engine-mode-11 call is dropped.
        nr = self.nr
        source = program((0x1A, 11), call(47, 1), (0x1A, 0), (0x1A, 6), call(40, 2), (0x1A, 0), (0x1A, 6),
                         call(40, 2), 0x33, words=text_words('line'))
        mode, then, after = [i.pc for i in source.instructions if i.opcode == 0x1f][0], \
            source.instructions[5].pc, source.instructions[-1].pc
        self.assertEqual(nr.game_transitions(source, set(), {then}), {mode})       # line, then the game
        self.assertEqual(nr.game_transitions(source, set(), {after}), set())       # two lines first
        kept, _ = self.translate_calls(source)
        dropped, _ = self.translate_calls(source, quiet={mode})
        self.assertIn((16, (20,)), yields(kept))
        self.assertNotIn((16, (20,)), yields(dropped))

    def test_a_library_games_word_goals_answer_the_storys_grade_target(self):
        # The story's target is the call's first argument, and it reads B against it: the shim leaves that target once
        # the hits are enough, one short of it otherwise (docs/NEW_RULES.md).
        nr = self.nr

        def result(kind, index, target, hits):
            story = program((0x1A, target), *[(0x1A, 0)] * 7, 0x42, (0x29, 100), (0x19, 8), 0x08, (0x1F, 0x0D01), 0x33,
                            words=text_words('intro'))
            rewriter = Rewriter(story, zero_gap=True)
            for pc, _, argc in nr.library_calls(story):
                rewriter.replace_call(pc, 'game', argc, lambda s: nr.library_game(s, kind, index, None, False))
            seen = yields(rewriter.finish(), [hits])
            self.assertEqual(seen[0][0], 71)
            return next(args[0] for service, args in seen if service == 13)

        for target, hits in ((3, 8), (4, 10), (5, 13), (6, 16), (7, 19), (8, 19), (9, 19), (10, 19)):   # level + 3, capped
            self.assertEqual(result('rhythm', 1, target, hits), target)
            self.assertEqual(result('rhythm', 1, target, hits - 1), target - 1)
            self.assertEqual(result('rhythm', 1, target, 32767), target)                                # a skip's win
            self.assertEqual(result('rhythm', 1, target, 0), target - 1)                                # and its loss
        self.assertEqual(result('rhythm', 0, 6, 10), 6)                                                 # first play
        self.assertEqual(result('rhythm', 0, 6, 9), 5)
        for kind, target in (('beat boxing', 7), ('dance steps', 5), ('dj fever', 3), ('dj fever', 7)):
            self.assertEqual(result(kind, 0, target, 9), target)
            self.assertEqual(result(kind, 0, target, 8), target - 1)

    def test_the_sequence_games_show_their_own_description(self):
        nr = self.nr
        source = program((0x1A, 7), 0x42, (0x29, 9999), (0x19, 1), 0x08, 0x33)
        rewriter = Rewriter(source)
        rewriter.replace_call(2, 'beat', 1, lambda s: nr.library_game(s, 'beat boxing', 0, None, player=False))
        result = rewriter.finish()
        game = next(args for service, args in yields(result) if service == 71)
        self.assertEqual(game[1], rewriter.strings[nr.GAME_DESCRIPTIONS['beat boxing']])   # not the call's argument
        self.assertEqual(nr.readable_families([['ill', 'chill', 'skill'], ['ill', 'pill'], ['cat', 'fat']]),
                         [['chill', 'skill'], ['cat', 'fat']])                   # "Ill" reads as "lll"

    def test_a_two_speaker_line_puts_the_first_named_speaker_on_the_left(self):
        nr = self.nr
        words = text_words('andy and laura') + text_words('hey!')
        name, line = 0, len(text_words('andy and laura'))
        source = program((0x1A, name), (0x1A, line), (0x1A, 26), (0x1A, 0), (0x1A, 27), (0x1A, 0), call(42, 6),
                         0x33, words=words)
        result, _ = self.translate_calls(source, names={'andy': {27}, 'laura': {26}})
        self.assertEqual([args for service, args in yields(result) if service == 74][0], (27,))   # Andy
        self.assertTrue(nr.name_order('andy and laura', 26, 27, {'andy': {27}, 'laura': {26}}))
        self.assertFalse(nr.name_order('laura and andy', 26, 27, {'andy': {27}, 'laura': {26}}))
        self.assertFalse(nr.name_order('both', 26, 27, {'andy': {27}, 'laura': {26}}))

    def test_the_runtime_reads_the_duet_keys_the_translator_sets(self):
        from types import SimpleNamespace
        from exp_runtime.engine import EngineState
        from exp_runtime.runtime import Session
        from exp_runtime.shs import profile
        self.assertEqual(profile.TRANSLATED_DUETS[self.nr.PACK_ID], self.nr.DUET_KEYS)
        # The partner (Jacob, 12) goes on the other side from the first speaker, with its own art and expression.
        engine = SimpleNamespace(numbers={}, character_art_variants={12: [500, 501, 502]}, number_key=EngineState.number_key)
        line = SimpleNamespace(name='dialogue', details=dict(presentation_mode=1, visible_character_id=0))
        session = SimpleNamespace(pending=line, engine=engine, resources=SimpleNamespace(
            record=dict(pack_id=self.nr.PACK_ID), library=SimpleNamespace(game_id='shs')))
        self.assertIsNone(Session.dialogue_duet(session))
        partner, expression = self.nr.DUET_KEYS
        engine.numbers[EngineState.number_key(0, partner)] = 12 + 1
        engine.numbers[EngineState.number_key(0, expression)] = 2
        duet = Session.dialogue_duet(session)
        self.assertEqual((duet.character_id, duet.asset_id, duet.mode), (12, 502, 2))
        session.resources.record = dict(pack_id=5)                  # a smartphone episode: never
        self.assertIsNone(Session.dialogue_duet(session))

    def test_the_runtime_reads_a_named_lines_colour_from_its_key(self):
        # shs profile TRANSLATED_NARRATION_THEMES: a named line without a portrait (mode 3) takes the theme in the
        # pack's global number (1 blue, 2 pink, 3 gray); 0, another mode or another pack keeps the line's own.
        from types import SimpleNamespace
        from exp_runtime.engine import EngineState
        from exp_runtime.runtime import Session
        from exp_runtime.shs import profile
        key = profile.TRANSLATED_NARRATION_THEMES[self.nr.PACK_ID]
        engine = SimpleNamespace(numbers={}, number_key=EngineState.number_key)
        line = SimpleNamespace(name='dialogue', details=dict(presentation_mode=3))
        session = SimpleNamespace(pending=line, engine=engine, resources=SimpleNamespace(
            record=dict(pack_id=self.nr.PACK_ID), library=SimpleNamespace(game_id='shs')))
        self.assertIsNone(Session.narration_theme(session))
        for theme in (1, 2, 3):
            engine.numbers[EngineState.number_key(0, key)] = theme
            self.assertEqual(Session.narration_theme(session), theme)
        engine.numbers[EngineState.number_key(0, key)] = 7
        self.assertIsNone(Session.narration_theme(session))
        engine.numbers[EngineState.number_key(0, key)] = 3
        line.details = dict(presentation_mode=4)                    # the narrator keeps its gold box
        self.assertIsNone(Session.narration_theme(session))
        line.details = dict(presentation_mode=3)
        session.resources.record = dict(pack_id=5)
        self.assertIsNone(Session.narration_theme(session))

    def test_a_line_three_speakers_say_is_named_without_portraits(self):
        words = text_words('All') + text_words('Yup.')
        line = len(text_words('All'))
        source = program((0x1A, 0), (0x1A, line), (0x1A, 4), (0x1A, 0), (0x1A, 5), (0x1A, 0), (0x1A, 6), (0x1A, 0),
                         call(42, 8), 0x33, words=words)
        result, _ = self.translate_calls(source)
        self.assertEqual(yields(result), [(15, (0, line))])

    def test_a_line_spoken_by_no_one_on_stage_has_no_portrait(self):
        # Dancing Queen's radio plays while Spike (17) stands by it: 42 lists him, but the radio speaks, in a thing's gray
        # (owner, 2026-11-18).
        words = text_words('Radio') + text_words('{')
        line = len(text_words('Radio'))
        source = program((0x1A, 0), (0x1A, line), (0x1A, 17), (0x1A, 0), call(42, 4), 0x33, words=words)
        result, _ = self.translate_calls(source)
        key = self.nr.NARRATION_KEY
        self.assertEqual(yields(result), [(54, (key, 3)), (15, (0, line)), (54, (key, 0))])

    def test_named_line_with_the_characters_own_name_keeps_its_portrait(self):
        words = text_words('kel') + text_words('yo.')
        line = len(text_words('kel'))
        source = program((0x1A, 0), (0x1A, line), (0x1A, 6), (0x1A, 2), call(42, 4), 0x33, words=words)
        result, _ = self.translate_calls(source, names={'kel': {6}})
        self.assertEqual(yields(result), [(13, (line, 6, 2))])

    def test_music_indices_read_res_large_in_index_order(self):
        # res_large.pud keeps the tracks as 283 + index (index 0 is the Java builds' 8004, which sits first there).
        self.assertEqual([self.nr.music_resource(i) for i in (0, 1, 8, 14)], [283, 284, 291, 297])

    def test_music_plays_once_and_preload_mode_does_nothing(self):
        source = program((0x1A, 3), (0x1A, 1), call(7, 2), (0x1A, 3), (0x1A, 0), call(7, 2),
                         (0x1A, 4), (0x1A, 2), call(7, 2), 0x33)
        result, _ = self.translate_calls(source)
        base = self.nr.MUSIC_BASE
        self.assertEqual(yields(result), [(80, (base + 3, 0)), (80, (base + 4, 0))])
        # the cues the smartphone versions play as sound effects go to 79, still New Rules' own rendered cue
        source = program((0x1A, 6), (0x1A, 0), call(7, 2), (0x1A, 13), (0x1A, 2), call(7, 2),
                         (0x1A, 12), (0x1A, 0), call(7, 2), 0x33)
        result, _ = self.translate_calls(source)
        self.assertEqual(yields(result), [(79, (base + 6,)), (79, (base + 13,)), (80, (base + 12, 0))])
        result, _ = self.translate_calls(source, music=False)
        self.assertEqual(yields(result), [])

    def test_a_look_sets_the_bubble_theme_from_the_records_sex_and_hides_the_badge(self):
        nr = self.nr
        # look records: (owner, id, sex, slots...) at 0 (male) and 4 (female); service 25 points at the record
        source = program((0x1A, 3), (0x1A, 0), call(25, 2), (0x1A, 5), (0x1A, 4), call(25, 2), 0x33,
                         words=[3, 0, 1, 0, 5, 0, 0, 0])
        rewriter = Rewriter(source, zero_gap=True)
        report = nr.Report()
        for pc, service, argc in rewriter.calls():
            nr.look(rewriter, pc, argc, dict(rid=25001, bank_of={(25001, 0): 26200, (25001, 4): 26205}, report=report))
        self.assertEqual(yields(rewriter.finish()), [
            (52, (3, nr.THEME, 1)), (52, (3, nr.NO_BADGE, 1)), (72, (3, 26200)),
            (52, (5, nr.THEME, 2)), (52, (5, nr.NO_BADGE, 1)), (72, (5, 26205))])

    def test_timed_choices_keep_new_rules_padded_limit_and_time_out_to_the_first_option(self):
        # 12: (title, cursor interval, limit): the minigame rounds' jumping cursor (600) has no SHS counterpart
        source = program((0x1A, 0), (0x1A, 600), (0x1A, 3000), call(12, 3), (0x1A, 0), (0x1A, -1), (0x1A, -1),
                         call(12, 3), 0x33, words=text_words('think!'))
        result, _ = self.translate_calls(source)
        out = yields(result, results=[7, 0, 7, 0])                   # the current player (PLAYER_KEY) is 7
        title, key = out[1][1][0], self.nr.PLAYER_KEY
        self.assertEqual(out, [(55, (key,)), (2, (title, 0, 3900, 0, 7, 1)), (55, (key,)), (2, (title, 0, -1, 0, 7, 1))])

    def test_a_choice_titled_with_a_name_makes_that_character_the_player(self):
        words = text_words('mallika') + text_words('put on the pheromones.|no way.')
        source = program((0x1A, 0), (0x1A, len(text_words('mallika'))), (0x1A, -1), (0x1A, -1), call(11, 4), 0x33,
                         words=words)
        rewriter = Rewriter(source, zero_gap=True)
        last_line = rewriter.words([-1])
        (pc, _, argc), = rewriter.calls()
        self.nr.choice(rewriter, pc, argc, dict(program=source, names={'mallika': {5}}, scores=Counter(),
                                                last_line=last_line))
        out = yields(rewriter.finish())
        key = self.nr.PLAYER_KEY
        self.assertEqual(out[:2], [(74, (5,)), (54, (key, 5))])
        self.assertEqual(out[2][0], 1)
        self.assertEqual(out[2][1][2], -1)            # the description is the last line shown, not "Mallika"
        self.assertEqual(out[2][1][5], 5)             # Mallika's portrait

    def test_the_narrator_hands_over_the_player(self):
        lines = ['jake rushes in, where kim is waiting.', "play as her, and see if you can fix it!",
                 'play as jake and find out!', 'which guy do you want to play as next?']
        words, code = [], []
        for line in lines:
            code += [(0x1A, len(words)), call(43, 1)]
            words += text_words(line)
        source = program(*code, 0x33, words=words)
        found = self.nr.announcements(source, {'kim': {0}, 'jake': {3}}, Counter(), {0: 0, 3: 1})
        self.assertEqual(sorted(found.values()), [0, 3])       # her: Kim, not Jake; "play as next" names no one

    def twin_pair(self, lines):
        """(twin, ours): a smartphone-style twin and a New Rules script telling `lines` ((text, speaker, switch)), the
        twin switching the player (74) before each line with a switch; a speaker None is narration."""
        twin_words, twin_code, our_words, our_code = [], [], [], []
        for text, speaker, switch in lines:
            if switch is not None:
                twin_code += [(0x1A, switch), call(74, 1)]
            if speaker is None:
                twin_code += [(0x1A, 32), (0x1A, len(twin_words)), (0x1A, 0), call(65, 3)]
                our_code += [(0x1A, len(our_words)), call(43, 1)]
            else:
                twin_code += [(0x1A, len(twin_words)), (0x1A, speaker), (0x1A, 0), call(13, 3)]
                our_code += [(0x1A, len(our_words)), (0x1A, speaker), call(40, 2)]
            twin_words += text_words(text.upper())          # the twins are cased; New Rules is lowercase
            our_words += text_words(text)
        return program(*twin_code, 0x33, words=twin_words), program(*our_code, 0x33, words=our_words)

    def test_a_paired_story_switches_the_player_where_its_twin_does(self):
        # ROADMAP 4.16: the twin's switch goes on the line telling the same as the twin's next line, and a switch
        # before the twin's first line is the start; TWIN_SWITCH_SKIPS leave the twins' wrong switches out.
        lines = [('meanwhile, at the mall...', None, 2), ('we need a plan, and fast!', 2, None),
                 ('sure thing, chief. what now?', 0, None), ('a girl walks into the room.', None, None),
                 ('what is going on in here?', 4, 4), ('nothing much, just planning.', 2, None),
                 ('later, back at the house...', None, 0), ('home sweet home, at last!', 0, None)]
        twin, ours = self.twin_pair(lines)
        episode = self.nr.Episode(9, 'Test', {25001: ours})
        pcs = [i.pc for i in ours.instructions if i.opcode == 0x1f]
        self.assertEqual(self.nr.twin_cast([[twin]], episode), {2: 2, 0: 0, 4: 4})
        switches, start, unmatched = self.nr.twin_switches([[twin]], episode)
        self.assertEqual((switches, start, unmatched), ({(25001, pcs[0]): 2, (25001, pcs[4]): 4,
                                                         (25001, pcs[6]): 0}, 2, 0))
        skipped, _, _ = self.nr.twin_switches([[twin]], episode, frozenset(('what is going on in here',)))
        self.assertNotIn((25001, pcs[4]), skipped)
        self.assertIn((25001, pcs[6]), skipped)

    def test_a_twin_switch_goes_on_the_copy_followed_by_the_same_lines(self):
        # a line told in two branches: the switch goes on the copy whose next lines are the twin's
        twin, _ = self.twin_pair([('the hallway is quiet today.', None, None), ('hello there, everyone!', 1, 1),
                                  ('the first branch goes on.', 0, None), ('and it keeps on going.', 1, None)])
        _, other = self.twin_pair([('hello there, everyone!', 1, None), ('the other branch is here.', 0, None),
                                   ('with lines of its own.', 1, None)])
        _, first = self.twin_pair([('hello there, everyone!', 1, None), ('the first branch goes on.', 0, None),
                                   ('and it keeps on going.', 1, None)])
        episode = self.nr.Episode(9, 'Test', {25001: other, 25002: first})
        pc = next(i.pc for i in first.instructions if i.opcode == 0x1f)
        switches, _, _ = self.nr.twin_switches([[twin]], episode)
        self.assertEqual(switches, {(25002, pc): 1})

    def test_a_round_of_jumping_cursor_choices_becomes_a_word_game(self):
        # a round function: two choices of a good (0) and a bad (1) answer, counting good answers in a word -> B
        words = text_words('think!') + text_words('yes!') + text_words('um...') + [0]
        yes, um, count = 4, 7, len(words) - 1
        one_round = [(0x1A, 0), (0x1A, 600), (0x1A, 3000), call(12, 3),
                     (0x1A, yes), (0x1A, 0), (0x5b, None), (0x5a, None), call(13, 4),
                     (0x1A, um), (0x1A, 1), (0x5b, None), (0x5a, None), call(13, 4),
                     (0x5b, None), call(14, 1), 0x21, (0x1A, 1), 0x0e, (0x2b, 7),        # R < 1: a good answer
                     (0x1A, count), (0x40, count), (0x1A, 1), 0x50, 0x3e, 0x15]           # count += 1
        source = program((0x42, None), (0x29, 4), 0x33, 0x33,                            # main: call it, halt
                         (0x48, None), (0x4a, None), *one_round, *one_round,             # 4: the round function
                         (0x40, count), 0x04, 0x22, 0x43, words=words)
        nr = self.nr
        found = nr.word_games(source)
        self.assertEqual(found, {4: nr.WordGame(2, 0, [yes], [um])})
        rewriter = Rewriter(source, zero_gap=True)
        rewriter.replace_function(4, 'game', lambda s: nr.word_game(s, source, found[4]))
        result = rewriter.finish()
        for score, good in ((6, 2), (3, 1), (0, 0)):
            vm, calls = KiwiVM(result), []
            while (stop := vm.run()).kind != StopKind.HALT:
                calls.append((stop.yield_id, stop.args))
                vm.resume(score if stop.yield_id == 71 else 5)
            self.assertEqual(vm.b, good)
        title, description, good_words, bad_words, *rest = calls[1][1]
        text = lambda address: bytes(b for w in vm.data[address:address + 40] for b in (w >> 8, w & 255)).split(b'\0')[0]
        self.assertEqual((calls[0], calls[1][0], text(good_words), text(bad_words), rest),
                         ((55, (nr.PLAYER_KEY,)), 71, b'yes!|yes!', b'um...|um...|um...', [20000, 5, 1, 3000]))

    def test_platform_query_answers_like_the_smartphone_versions(self):
        # 32(1) == 1: New Rules' own choice rounds instead of the arena; 2 only where it guards typing a name (49)
        def answer(*after):
            result, _ = self.translate_calls(program((0x1A, 1), call(32, 1), 0x21, call(15, 1), *after, 0x33,
                                                     words=text_words('name')))
            return yields(result)[0]
        self.assertEqual(answer(), (54, (1,)))
        self.assertEqual(answer((0x1A, 0), (0x1A, 0), (0x1A, 0), call(49, 3)), (54, (2,)))

    def test_new_rules_own_character_keys_move_out_of_the_dialogue_theme(self):
        source = program((0x1A, 2), (0x1A, 630), (0x1A, 1), call(22, 3),            # shared key: kept
                         (0x1A, 2), (0x1A, 652), call(23, 2),                          # constant own key
                         (0x1A, 2), (0x40, 0), (0x1A, 9), call(22, 3),                 # computed key 651
                         (0x1A, 2), (0x40, 1), (0x1A, 9), call(22, 3), 0x33,           # computed key 630
                         words=[651, 630])
        result, _ = self.translate_calls(source)
        self.assertEqual(yields(result), [(52, (2, 630, 1)), (53, (2, 31652)), (52, (2, 31651, 9)),
                                          (52, (2, 630, 9))])

    def test_location_pictures_follow_the_time_of_day(self):
        nr = self.nr
        source = program((0x1A, 4), (0x1A, 2), call(35, 2), (0x1A, -1), (0x1A, 3), call(35, 2), 0x33)
        result, _ = self.translate_calls(source)
        vm, out, mode = KiwiVM(result), [], 0
        for _ in range(20):
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                break
            out.append((stop.yield_id, stop.args))
            if stop.yield_id == 54:
                mode = stop.args[1]
            vm.resume(mode if stop.yield_id == 55 else 0)               # the global number store, as SHS keeps it
        base, modes = nr.BACKGROUND_BASE, nr.MODES
        self.assertEqual([x for x in out if x[0] == 11], [(11, (0, base + modes * 2 + 4)), (11, (0, base + modes * 3 + 4))])
        episode = nr.Episode(1, 'Test', {25001: source})
        self.assertEqual(nr.used_scenes(episode), {(2, 4), (3, 0)})

    def test_choice_hints_know_the_translated_jingles(self):
        from exp_runtime.shs import profile
        nr = self.nr
        self.assertEqual(profile.TRANSLATED_FEEDBACK_MUSIC[nr.PACK_ID],
                         {nr.MUSIC_BASE + track: feedback for track, feedback in nr.FEEDBACK_TRACKS.items()})

    def test_the_runtime_draws_the_translated_backdrop(self):
        from exp_runtime.shs import profile
        self.assertEqual(profile.TRANSLATED_FRAME_BACKDROP[self.nr.PACK_ID], self.nr.FRAME_BACKDROP)

    def test_backdrop_is_the_tinted_game_screen_cut_to_the_frame(self):
        # Authored stand-ins for WinMo's packs 56/59/99 (grey frames: one each, ten 2 x 2 edge frames), its layout
        # bank (the game screen, layout 2, holding the stripe, layout 3) and a 240 x 96 strip.
        from io import BytesIO
        from PIL import Image
        import nr_art

        def pack(width, height, count=1):
            return (struct.pack('>BhbhhhH', 0, count, 0, 0, 0, 0, 2) + bytes(3) + b'\xff' * 3 + struct.pack('>h', count)
                    + (struct.pack('>BB', width, height) + b'\x01' * (width * height)) * count)

        def node(base, relative, flags, payload, fmt='>hh'):
            return struct.pack('>8hB', *base, *relative, flags) + struct.pack(fmt, *payload)

        screen = node((20, 0, 220, 240), (2048, 0, 2048, 4096), 23, (3,), '>b')     # the stripe layout, visible
        stripe = (node((20, 0, 220, 120), (0, 0, 4096, 2048), 17, (3, 0))         # bars over the top half
                  + node((0, 0, 20, 240), (0, 0, 0, 4096), 17, (1, 0)))           # its own 20-pixel left edge
        bank = (struct.pack('>4b', 13, 2, 0, 0) + struct.pack('>h', 4) + struct.pack('>3h', 1, 1, 0) * 2
                + struct.pack('>3h', 240, 240, 1) + screen + struct.pack('>3h', 240, 240, 2) + stripe)
        strip = BytesIO()
        Image.new('RGB', (240, 96)).save(strip, format='PNG')
        art = nr_art.Art({56: pack(8, 8), 59: pack(4, 4), 99: pack(2, 2, 10), 2: bank, 5000: strip.getvalue()})
        backdrop = art.backdrop()
        self.assertEqual(backdrop.size, (192 * 7, 256 * 7))        # the frame at 0.5 px per unit, the strip's 7x
        tinted = [tuple(255 * c // 256 for c in nr_art.rgb565(t)) for t in nr_art.BACKDROP_TINTS]
        # The stripe is 154 of the frame's 192 pixels (80%) from x 19: the scene frame's 2-pixel side piece at each
        # end, the bars between them (not its own 20-pixel edge), and the pattern either side.
        for x, colour in ((18, tinted[0]), (19, tinted[2]), (20, tinted[2]), (21, tinted[1]), (96, tinted[1]),
                          (170, tinted[1]), (171, tinted[2]), (172, tinted[2]), (173, tinted[0])):
            self.assertEqual(backdrop.getpixel((x * 7, 0)), colour, x)
        self.assertEqual(backdrop.getpixel((96 * 7, 250 * 7)), tinted[0])          # the tile where the bars stop
        # The scene frame's bars (the edge pack's frame 0, 2 x 2 here, so 14 rows) just outside the strip, shown
        # 192 units high centred at unit 191.5, 3.5 px each: rows 334-1006, with one art pixel more underneath.
        for row, colour in ((319, tinted[1]), (320, tinted[2]), (340, tinted[2]), (341, tinted[1]),
                            (998, tinted[0]), (999, tinted[2]), (1019, tinted[2]), (1020, tinted[0])):
            self.assertEqual(backdrop.getpixel((96 * 7, row)), colour, row)
        self.assertIsNone(nr_art.Art({2: bank, 5000: strip.getvalue()}).backdrop())

    def test_a_dialogue_stream_becomes_the_calls_it_stands_for(self):
        # Text at 0, then the stream: character 5 speaks with expression 2 (box mode -1), a narration line, a thought
        # (mode -2), several characters under a name, location 3 in mode 1, a bounce (dropped), the end.
        words = text_words('hi.') + [2 | 1 << 4 | 5 << 7, 0, 6, 0, 0 | 2 << 4 | 5 << 7, 0,
                                     7 | 2 << 7, 4 | 3 << 8, 0xff, 0, 0, 11 | 1 << 4 | 3 << 7, 14 | 1 << 4, 9, 15]
        source = program((0x1A, 2), call(48, 1), call(30, 0), 0x33, words=words)
        expanded = self.nr.expand_streams(source)
        self.assertEqual(yields(expanded), [(40, (0, 5, 2)), (43, (0,)), (40, (-2, 0, 5, 0)),
                                            (42, (0, 0, 4, 3, -1, 0)), (35, (1, 3)), (30, ())])

    def test_choice_options_lose_their_emphasis_backticks(self):
        words = text_words('`bear`.|chair.') + text_words('`dude`.')
        second = len(text_words('`bear`.|chair.'))
        source = program((0x1A, 0), (0x1A, 0), (0x1A, -1), (0x1A, -1), call(11, 4),
                         (0x1A, second), (0x1A, 1), (0x5B), (0x5A), call(13, 4), 0x33, words=words)
        plain = self.nr.plain_options(source)
        self.assertEqual((self.nr.text_at(plain, 0), self.nr.text_at(plain, second)), ('bear.|chair.', 'dude.'))

    def test_a_formatted_title_cards_format_is_its_headline(self):
        # King of Diss's day cards: 5 formats "%s morning." with a day, and 30 shows the result (PUSH_R).
        # The day comes from a table indexed by a global (16), a host call within the arguments.
        words = text_words('%s morning.') + text_words('tuesday')
        day = len(text_words('%s morning.'))
        source = program((0x1A, 0), (0x1A, 1001), call(16, 1), 0x21, (0x40, day), 0x50, call(5, 2), 0x21,
                         (0x1A, 0), (0x1A, 25), (0x1A, 0), call(30, 4), 0x33, words=words)
        self.assertEqual(self.nr.title_card_titles(source), {0})
        import casing
        self.assertEqual(casing.headline_case('%s morning.'), '%s Morning.')

    def test_a_moved_storys_script_jumps_move_with_it(self):
        # Dancing Queen's scripts are 25101-25106; SHS starts at 25001, so a jump to 25102 goes to 25002.
        source = program((0x1A, 25102), (0x1A, 0), call(34, 2), 0x33)
        rewriter = Rewriter(source)
        self.nr.script_jump(rewriter, rewriter.calls()[0][0], 100)
        self.assertEqual(yields(rewriter.finish()), [(10, (25002, 0))])

    def test_a_menu_that_leaves_no_score_is_not_an_arena_round(self):
        # A timed choice (12 with an interval) whose function never sets B: Dancing Queen's "choose a move!".
        source = program(0x33, 0x48, 0x4A, (0x1A, 0), (0x1A, 500), (0x1A, 0), call(12, 3), (0x1A, 0), (0x1A, 1),
                         call(13, 2), call(14, 0), 0x22, 0x43, words=text_words('move'))
        self.assertEqual(self.nr.word_games(source), {})

    def test_dancing_queens_games_play_as_king_of_disss(self):
        nr = self.nr
        entries = nr.DANCING_QUEEN_ENTRIES
        self.assertEqual({entries[e] for e in (32611, 31473, 28201)}, {'rhyme', 'rhythm', 'faces'})
        for entry in (28903, 30244):                    # dance steps and DJ Fever: word games of their own words
            banner, good, bad = nr.WORDLESS_GAMES[entries[entry]]
            self.assertGreaterEqual((len(good), len(bad)), (2, 3))

    def test_library_reads_read_zero_once_the_library_is_gone(self):
        source = program((0x40, 30000), call(30, 1), 0x33, words=[0])
        self.assertEqual(yields(self.nr.expand_streams(source, library_data=29396)), [(30, (0,))])

    def test_library_reads_stay_where_the_library_runs_beside_the_story(self):
        # An arena build: the dance steps pass the library's own tables (32426, 32423, 32424) to its sequences game.
        source = program((0x40, 30000), call(30, 1), 0x33, words=[0])
        kept = self.nr.expand_streams(source)
        self.assertEqual((kept.instructions[0].opcode, kept.instructions[0].operand), (0x40, 30000))

    def test_the_arena_test_menu_needs_the_arena_and_quits(self):
        import nr_arena_test
        rewriter = Rewriter(program(0x33))
        rewriter.prologue(nr_arena_test.menu)
        menu = rewriter.finish()
        # Without the arena (70(200) = 0): a line saying so, then the episode ends (7).
        self.assertEqual([service for service, _ in yields(menu, [0])], [70, 13, 7])
        # With it: the first menu (2, three options, 4), whose Quit ends the episode.
        quit = yields(menu, [1, 0, 0, 0, 0, nr_arena_test.QUIT])
        self.assertEqual([service for service, _ in quit], [70, 2, 3, 3, 3, 4, 7])

    def test_a_speed_diss_is_timed_rhyme_choices_until_its_hits_or_misses_run_out(self):
        # The story calls the library (SAVE_RETURN + JUMP past its code) and reads B; here it shows B with 30.
        source = program(0x42, (0x29, 9999), 0x08, call(30, 1), 0x33)
        rewriter = Rewriter(source)
        rounds = [('cat', ['rat', 'cool', 'girl'], 0), ('cool', ['beat', 'fool'], 1)] * 5
        rewriter.replace_call(1, 'diss', 0, lambda s: self.nr.speed_diss(s, rounds, player=False, music=True))
        result = rewriter.finish()
        # Each round: the prompt's format (a handle back), the choice (the answer), the jingle. A hit, then three
        # misses (a wrong answer, a time out, a wrong answer) end it with one hit in B.
        answers = [0, 0, -1, 0]                     # the rounds' rhymes are at 0, 1, 0, 1
        events = yields(result, [r for answer in answers for r in (32757, answer, 0)], limit=60)
        choices = [args for service, args in events if service == 1]
        jingles = [args[0] - self.nr.MUSIC_BASE for service, args in events if service == 79]
        self.assertEqual((len(choices), choices[0][3], choices[0][4]), (4, self.nr.SPEED_DISS_MS, -1))
        self.assertEqual(jingles, [13, 1, 1, 1])                    # right, then wrong three times
        self.assertEqual(events[-1], (30, (1,)))

    def test_rhyme_pairs_group_into_families(self):
        pairs = [('cat', 'fat'), ('cool', 'fool'), ('rat', 'chat'), ('school', 'tool'), ('beat', 'street'),
                 ('elite', 'beat'), ('water', 'slaughter'), ('matter', 'chatter')]
        self.assertEqual(self.nr.rhyme_groups(pairs), [
            ['cat', 'fat', 'rat', 'chat'], ['cool', 'fool', 'school', 'tool'], ['beat', 'street', 'elite'],
            ['water', 'slaughter'], ['matter', 'chatter']])

    def test_a_lite_scripts_text_indices_become_addresses(self):
        # The Lite builds address text by index into a string table (script + 50). Index 0 is a line (spoken by
        # character 3); a PUSH2 packs a key and its value (indices 2 and 1) for 17, with a stray 0 below a title
        # card's first word (index 1) in another. Data word 0 points to a one-record table whose word 1 holds index 2.
        table = struct.pack('>3h', 1, 3, 0) + b'hello.\0bob\0$key\0'
        code = program((0x1A, 0), (0x1A, 3), call(40, 2),
                       (0x1B, 1 << 8 | 2), call(17, 2),
                       (0x1B, 1 << 8 | 0), (0x1A, 1), (0x1A, -1), 0x5A, call(30, 4), 0x33, words=[1, 0, 2])
        source = {25001: code.to_bytes(), 25051: table}
        episode = self.nr.read_lite(source, tables={0: (2, 1, lambda record: (1,))})
        lite = episode.scripts[25001]
        text = lambda address: self.nr.text_at(lite, address)
        (_, (line, character)), (_, (key, value)), (_, (title, subtitle, location, flag)) = yields(lite)
        self.assertEqual((text(line), character, text(key), text(value)), ('hello.', 3, '$key', 'bob'))
        self.assertEqual((text(title), text(subtitle), location, flag), ('bob', 'bob', -1, 0))
        self.assertEqual(text(lite.main_words[2]), '$key')                       # the table's field
        self.assertEqual(episode.text_addresses[25001], {line, value, key})
        # The analyses still see the packed values as constants (pushes_block), and a choice titled with a name's
        # key without its `$` is that character's.
        self.assertEqual(self.nr.pushed_values(lite, 4, 2), [key, value])        # the call at 4
        self.assertEqual(self.nr.chooser('josh.', {'$josh': {9}}, Counter()), 9)

    def test_x1i_collars_move_up_past_its_extra_group(self):
        # The X1i jar's pack 1300 has four groups (a white collar first); New Rules' numbering knows three.
        import nr_art

        class Pack:
            def __init__(self, groups):
                self.groups, self.drawn = [()] * groups, []

            def draw(self, canvas, index, x, y):
                self.drawn.append(index)

        slots = [-1] * 33
        slots[17] = -1301                                           # layer 2's slot: the black suit collar
        for groups, expected in ((3, -1), (4, -2)):
            art = nr_art.Art({1300: b''})
            pack = Pack(groups)
            art.pack = lambda base, variant: pack
            art.portrait(slots, 0)
            self.assertEqual(pack.drawn, [expected])

    def test_achievement_beats_become_notices(self):
        notice = self.nr.NOTICE
        for text in ('good answer!', 'handle approved!', 'exhibit successful!', 'Clue Acquired!'):
            self.assertTrue(notice.match(text), text)
        for text in ('and misses!', "that's right!", 'to be continued!', 'smash!', 'the fight begins!'):
            self.assertFalse(notice.match(text), text)
        words = text_words('item obtained!')
        result, report = self.translate_calls(program((0x1A, 0), call(43, 1), 0x33, words=words))
        self.assertEqual((yields(result), report.notices), ([(88, (0,))], 1))

    def test_protagonist_counts_thought_lines_more(self):
        lines = [((0x1A, 0), (0x1A, 5), call(40, 2))] * 5 + [((0x1A, -2), (0x1A, 0), (0x1A, 2), call(40, 3))] * 2
        source = program(*[i for group in lines for i in group], 0x33, words=text_words('x'))
        episode = self.nr.Episode(1, 'Test', {25001: source})
        self.assertEqual(self.nr.protagonist(episode), 2)              # 2 thoughts x 4 beat 5 lines
        self.assertEqual(self.nr.protagonist(self.nr.Episode(1, 'Empty', {25001: program(0x33)})),
                         self.nr.PLAYER)


class CasingTests(unittest.TestCase):
    def test_learned_forms_and_sentence_case(self):
        import casing
        dictionary = casing.learn([(['i met hector at the mall.'], ['I met Hector at the mall.'])])
        self.assertEqual(casing.apply('hector? he left. bye, hector', dictionary), 'Hector? He left. Bye, Hector')
        unknown = Counter()
        self.assertEqual(casing.apply('zorp is here', dictionary, unknown=unknown), 'Zorp is here')
        self.assertEqual(unknown, Counter({'zorp': 1, 'is': 1, 'here': 1}))     # unseen words go on the review list
        self.assertEqual(casing.apply('the h.e.c.t.o.r. method.', dictionary), 'The H.E.C.T.O.R. method.')
        self.assertEqual(casing.apply('the capital of new hampshire? concord.', dictionary),
                         'The capital of New Hampshire? Concord.')
        self.assertEqual(casing.headline_case('Bonus scene!'), 'Bonus Scene!')
        self.assertEqual(casing.apply('an episode of `surviving high school!`', dictionary),
                         'An episode of `Surviving High School!`')
        self.assertEqual(casing.headline_case('the prince plot, part one'), 'The Prince Plot, Part One')
        self.assertEqual(casing.headline_case('a night at the opera'), 'A Night at the Opera')

    def test_names_acronyms_and_marked_sentence_starts(self):
        import casing
        dictionary = casing.learn([(['i met mark at the mall.'], ['I met Mark at the mall.'])])
        self.assertEqual(casing.apply("for zoe's first meal", dictionary, {'zoe'}), "For Zoe's first meal")
        self.assertEqual(casing.apply('professional djs and a tv.', dictionary), 'Professional DJs and a TV.')
        self.assertEqual(casing.apply('he marks it.', dictionary), 'He marks it.')     # a plural only after an acronym
        self.assertEqual(casing.apply('the team? `does` she?', dictionary), 'The team? `Does` she?')
        self.assertEqual(casing.apply('{ nice goatee. at least... {', dictionary), '{ Nice goatee. At least... {')
        self.assertEqual(casing.apply("today on 'the valley', krystal got a d-plus. bring your 'a' game, rock 'n' roll.",
                                      dictionary),
                         "Today on 'The Valley', Krystal got a D-plus. Bring your 'A' game, rock 'n' roll.")
        self.assertEqual(casing.apply('they stare out at the valley below.', dictionary),
                         'They stare out at the valley below.')
        self.assertEqual(casing.apply("known as `the beatdown of '06`... i was going to watch, 'i eat your brains "
                                      "with salsa'. when he calls, 'come over', they stay.", dictionary),
                         "Known as `The Beatdown of '06`... I was going to watch, 'I Eat Your Brains With Salsa'. "
                         "When he calls, 'come over', they stay.")
        self.assertEqual(casing.apply('he said, "hi."', dictionary), 'He said, "Hi."')
        self.assertEqual(casing.apply("a quiz on 'the blueberries of anger'. let's play 'happy hippo hijinks'. "
                                      "a yeti from `nepal`.", dictionary),
                         "A quiz on 'The Blueberries of Anger'. Let's play 'Happy Hippo Hijinks'. "
                         "A yeti from `Nepal`.")
        self.assertEqual(casing.apply('go to our facebook group at www.facebook.com/shs.', {'facebook': 'facebook'}),
                         'Go to our Facebook group at www.facebook.com/shs.')
        # Dancing Queen: a banner's text after a blank line starts a sentence; its Rob is a name.
        self.assertEqual(casing.apply("`dj fever`\n\nkeep the `music` flowing! get fever man for double points!",
                                      dictionary),
                         "`DJ Fever`\n\nKeep the `music` flowing! Get Fever Man for double points!")
        self.assertEqual(casing.apply('a deal with rob.', {'rob': 'rob'}), 'A deal with Rob.')
        # The Xbox 360 prototype's King of Diss casing (owner's picks): titles across emphasis marks, which stay.
        self.assertEqual(casing.apply("back from the beatdown of `'06`. the duke of dissing, the regal rhymer... "
                                      "our next round... `team battle`! you just earned the mega-diss `yo' mama`!",
                                      dictionary),
                         "Back from The Beatdown of `'06`. The Duke of Dissing, The Regal Rhymer... "
                         "Our next round... `Team Battle`! You just earned the mega-diss `Yo' Mama`!")
        # Only where the prototype capitalizes them: its other team battles and yo' mamas stay lowercase.
        self.assertEqual(casing.apply("let the `team battle` begin! great yo' mama jokes!", dictionary),
                         "Let the `team battle` begin! Great yo' mama jokes!")
        winter = {'winter': 'Winter'}                         # as the paired stories teach it
        self.assertEqual(casing.apply('it feels like winter lasted forever. vote for winter queen! alaskan woods.',
                                      winter),
                         'It feels like winter lasted forever. Vote for Winter Queen! Alaskan woods.')
        # A `$KEY` takes the spelling the story registers it with everywhere (SHS substitutes case-sensitively).
        names = program(0x33, words=text_words('$Kenji'))
        survey = program(0x33, words=text_words('$kenji |Paula'))
        keys = casing.unify_keys({25001: names, 25002: survey})
        self.assertEqual([t for _, t in casing.strings(replace(survey, main_words=keys[25002]))], ['$Kenji |Paula'])
        with self.assertRaisesRegex(ValueError, 'changes the length'):          # (it ran into the next string: audit TRN-2)
            casing._write(bytearray(40), 0, 'kenji', 'Kenji.')
        # A line found inside a twin's that has a name key there ("$ZOE") writes the name, not the key.
        source = program(0x33, words=text_words('zoe tries to catch sam, but...'))
        for twin in ('$ZOE tries to catch Sam, but...', '$SUPERZOE tries to catch Sam, but...'):
            cased = casing.recase_program(source, dictionary, names=('zoe', 'sam'), exact={'x': twin})
            self.assertEqual(casing.strings(replace(source, main_words=cased))[0][1], 'Zoe tries to catch Sam, but...')

    def test_a_line_with_the_games_own_quotes_gets_its_capitals_and_a_number_table_is_left(self):
        # audit TRN-4: seven lines with New Rules' curly quotes (bytes 0x18 and 0x19) stayed all in lowercase.
        import casing
        dictionary = casing.learn([(["i don't know hector."], ["I don't know Hector."])])
        source = program(0x33, words=text_words('i don\x19t know hector.'))
        cased = casing.recase_program(source, dictionary)
        self.assertEqual(casing.strings(replace(source, main_words=cased))[0][1], 'I don\x19t know Hector.')
        for table in ('s\x19', 'tw\x18', '\x19\x18z'):
            source = program(0x33, words=text_words(table))
            self.assertEqual(casing.recase_program(source, dictionary), source.main_words, table)

    def test_the_owners_read_changes_only_case(self):
        # Owner, 2026-12-11: every New Rules line read (NR_CASING_READ.md); its fixes may only change case.
        import casing
        self.assertGreater(len(casing.LINE_FIXES), 200)
        for key, pieces in casing.LINE_FIXES.items():
            self.assertRegex(key, r'^[0-9a-f]{16}$')
            for old, new in pieces:
                self.assertEqual((old.lower(), len(old)), (new.lower(), len(new)), old)
                self.assertNotEqual(old, new)
        for old, new in casing.SHARED_PIECES:
            self.assertEqual((old.lower(), len(old)), (new.lower(), len(new)), old)
        line = 'your new mypod plays music.'
        self.assertEqual(casing.owner_fixes(line, 'Your new mypod plays music.'), 'Your new myPod plays music.')
        self.assertEqual(casing.owner_fixes('press ok to start', 'Press ok to start'), 'Press OK to start')
        # A line's own pieces apply to that line only, found by its lowercase text.
        lines = {casing.line_key('besides, no one cares.'): [['Besides, No one', 'Besides, no one']]}
        self.assertEqual(casing.owner_fixes('besides, no one cares.', 'Besides, No one cares.', lines=lines),
                         'Besides, no one cares.')
        self.assertEqual(casing.owner_fixes('besides, no one knows.', 'Besides, No one knows.', lines=lines),
                         'Besides, No one knows.')

    def test_a_storys_title_in_a_line_is_cased_as_its_twin_writes_it(self):
        # The Concert's twin writes "the concert" as ordinary words: only the quoted title and the ending keep capitals.
        # Winter Queen's writes it as a name, so every "winter queen" does.
        import casing
        dictionary = casing.learn([(['see you.'], ['See you.'])])
        source = program(0x33, words=text_words("tickets for the concert!") + text_words("`the concert`")
                         + text_words('thanks for playing the concert'))
        twin = {'a': 'Tickets for the concert!', 'b': 'Everyone loves the concert.'}
        cased = casing.recase_program(source, dictionary, titles=['14: The Concert'], exact=twin)
        self.assertEqual([t for _, t in casing.strings(replace(source, main_words=cased))],
                         ['Tickets for the concert!', '`The Concert`', 'Thanks for playing The Concert'])
        source = program(0x33, words=text_words('vote for winter queen!'))
        cased = casing.recase_program(source, dictionary, titles=['25: Winter Queen'],
                                      exact={'a': 'She is the Winter Queen.'})
        self.assertEqual(casing.strings(replace(source, main_words=cased))[0][1], 'Vote for Winter Queen!')

    def test_andy_cannellonis_title_is_written_as_its_twin_writes_it(self):
        import newrules
        self.assertEqual(newrules.shown_title('37: ANDY Cannelloni, P.I.'), '37: Andy Cannelloni, P.I.')
        self.assertEqual(newrules.shown_title('14: The Concert'), '14: The Concert')


@unittest.skipUnless(HAS_PIL, 'Pillow is not installed')
class ArenaSkinTests(unittest.TestCase):
    def test_a_new_rules_font_reads_its_metrics_and_glyphs(self):
        import nr_arena_art
        # space 8, gap 1, track -2, two characters (A, B) 12 high; two colours; A is 2 x 1 (clear, red), B empty.
        data = (bytes([8, 1, 0xFE]) + struct.pack('>h', 2) + bytes([12]) + b'AB' + struct.pack('>h', 2)
                + bytes([0, 0, 0, 255, 0, 0]) + struct.pack('>h', 2) + bytes([2, 1, 0, 1, 0]))
        font = nr_arena_art.read_font(data)
        self.assertEqual((font['space'], font['gap'], font['track'], font['height']), (8, 1, -2, 12))
        self.assertEqual(sorted(font['glyphs']), [ord('A')])
        self.assertEqual(list(font['glyphs'][ord('A')].getdata()), [(0, 0, 0, 0), (255, 0, 0, 255)])


@unittest.skipUnless(HAS_NUMPY, 'tools/translate/midi_render.py needs numpy')
class MidiTests(unittest.TestCase):
    def test_notes_and_tempo(self):
        import midi_render
        track = bytes([0x00, 0xFF, 0x51, 0x03, 0x07, 0xA1, 0x20,          # 500000 us per quarter
                       0x00, 0xC0, 0x05, 0x00, 0x90, 60, 100,              # program 5, note on
                       0x60, 0x80, 60, 0, 0x00, 0xFF, 0x2F, 0x00])         # 96 ticks later: off; end
        data = (b'MThd' + struct.pack('>IHHH', 6, 0, 1, 96) + b'MTrk' + struct.pack('>I', len(track)) + track)
        song = midi_render.parse_midi(data)
        self.assertEqual(song.notes, [(0.0, 0.5, 0, 60, 100)])
        self.assertEqual(song.controls, [(0.0, 0, 'program', 5)])
        self.assertAlmostEqual(song.duration, 0.5)

    @unittest.skipUnless(shutil.which('java'), 'render_java needs a JDK on PATH')
    def test_java_synthesizer_renders_trims_and_normalises(self):
        import numpy as np
        import midi_render
        track = bytes([0x00, 0xC0, 0x05, 0x00, 0x90, 60, 100, 0x60, 0x80, 60, 0, 0x00, 0xFF, 0x2F, 0x00])
        data = (b'MThd' + struct.pack('>IHHH', 6, 0, 1, 96) + b'MTrk' + struct.pack('>I', len(track)) + track)
        once = midi_render.render_java(data)
        self.assertGreater(len(once), midi_render.RATE // 2)                 # the note, then its release and reverb
        self.assertLess(len(once), int((0.5 + midi_render.JAVA_TAIL) * midi_render.RATE))   # silence cut
        self.assertAlmostEqual(float(np.abs(once).max()), 0.89, places=4)
        self.assertEqual(len(midi_render.render_java(data, loop=True)), midi_render.RATE // 2)


class NovelPatchTests(unittest.TestCase):
    """novel_patch on an authored two-line script: new words, a removed line and a new scene around the rest."""
    chapters = {1: ['', 'CHAPTER ONE', '“Hello there,” she said, “old friend—really.” And she left.',
                    '“*One.* Two. Three.”', '“Amir,” he said. “Is here.”']}

    def script(self):
        first, second, third = text_words('Keep me'), text_words('Change me'), text_words('Drop me')
        words = first + second + third
        return program((0x1A, 0), (0x1B, 0x0102), call(13, 3),
                       (0x1A, len(first)), (0x1B, 0x0304), call(13, 3),
                       (0x1A, 32), (0x1A, len(first) + len(second)), 0x5A, call(65, 3), 0x33, words=words)

    def patched(self, ops, renames=None):
        from exp_runtime.exp import ExpArchive, Metadata, encode_exp
        from novel_patch import apply
        exp = encode_exp({1: Metadata(9, 1, ('T',) * 5).to_bytes(), 25001: self.script().to_bytes()})
        data, _ = apply(dict(ops=ops, pack_id=32000, title='T (Extended)', cast={'Emily': 7},
                             renames=renames or {}), exp, self.chapters)
        archive = ExpArchive(data)
        self.assertEqual((archive.metadata().pack_id, archive.metadata().titles[0]), (32000, 'T (Extended)'))
        return decode_program(archive.read(25001))

    @staticmethod
    def said(prog):
        memory = list(prog.main_words) + [0] * prog.gap_count + list(prog.extra_words)
        lines = []
        for service, args in yields(prog):
            address = args[0] if service == 13 else args[1] if service == 65 else None
            if address is None:
                lines.append(service)
                continue
            text = b''
            while memory[address]:
                text += struct.pack('>H', memory[address])
                address += 1
                if not memory[address - 1] & 255:
                    break
            lines.append(text.rstrip(b'\0').decode('latin-1'))
        return lines

    def test_house_style_joins_quotations_at_the_tag(self):
        from novel_patch import reference
        self.assertEqual(reference({'ch': 1, 'p': 2}, self.chapters, {}), 'Hello there, old friend... Really.')
        self.assertEqual(reference({'ch': 1, 'p': 3, 's': [0, 2]}, self.chapters, {}), '`One.` Two.')
        self.assertEqual(reference({'ch': 1, 'p': 4, 'join': '...'}, self.chapters, {'Amir': 'Dex'}), 'Dex... Is here.')

    def test_long_text_splits_at_sentences(self):
        from novel_patch import LONGEST_LINE, split_long
        lines = split_long('A long sentence goes here. ' * 12)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(line) <= LONGEST_LINE for line in lines))
        carried = split_long('A long sentence goes here. ' * 6 + 'It trails off... and then it carries on.')
        self.assertFalse(any(line[:1].islower() for line in carried))
        self.assertIn('It trails off... and then it carries on.', ' '.join(carried))

    def test_patch_keeps_everything_it_does_not_name(self):
        prog = self.patched([
            {'op': 'replace', 'find': 'Change me', 'text': {'own': 'Changed'}},
            {'op': 'remove', 'find': 'Drop me'},
            {'op': 'before', 'find': 'Change me', 'do': [
                {'bg': 1087}, {'say': 'Emily', 'expr': 2, 'text': {'ch': 1, 'p': 3}}, {'music': 8223}]},
            {'op': 'after', 'find': 'Keep me', 'do': [{'narrate': {'own': 'Own words'}}]}])
        self.assertEqual(self.said(prog), ['Keep me', 'Own words', 11, '`One.` Two. Three.', 80, 'Changed'])

    def test_a_prefix_must_name_one_place(self):
        from novel_patch import PatchError
        with self.assertRaises(PatchError):
            self.patched([{'op': 'remove', 'find': 'Nothing like this'}])


@unittest.skipUnless(importlib.util.find_spec('PIL'), 'needs Pillow')
class BrewShimTests(unittest.TestCase):
    """brew.py's shims on authored scripts, run against a small host that keeps SHS's numbers."""

    def context(self, rewriter, looks=(), player=True):
        return self.brew.script_context(rewriter, 25001, dict(looks), player, rewriter.program)

    def setUp(self):
        import brew
        self.brew = brew

    def test_fall_06s_first_day_line_has_the_bedroom_behind_it(self):
        # Owner, 2026-11-19: the season's first line, `Monday, September 13.`, came before any event set a scene. The driver sets
        # the bedroom by day (location 40, BACKGROUND_BASE + 3 x 40 = 26120, where `See tutorial?` begins) before it.
        from test_vm import program as vm_program
        brew = self.brew
        self.assertEqual(brew.SEASON_OPENING_SCENE, 26120)
        self.assertGreater(brew.SEASON_VERSION, brew.NAME_KEYS_VERSION)
        rewriter = Rewriter(vm_program(0x33), zero_gap=True)
        rewriter.prologue(brew.opening_scene)
        self.assertEqual(yields(rewriter.finish()), [(11, (0, 26120))])

    def test_fall_06s_cards_keep_the_owners_pick_not_its_first_picture(self):
        # Owner, 2026-11-19: with the bedroom set first (SEASON_OPENING_SCENE), the story's first picture made week 1's card the
        # bedroom (1015). A season's second build takes no first picture, so its cards are CARD_BY_TITLE's school (1108).
        from unittest.mock import patch
        brew = self.brew
        cards = []
        with patch.object(brew, '_translate', side_effect=lambda *a, **k: cards.append(a[6]) or b'story'), \
                patch.object(brew, 'opening_picture', return_value=brew.SEASON_OPENING_SCENE), \
                patch.object(brew, 'day_pictures', return_value={}):
            brew.translate({}, 'res_xlarge.pud', {}, brew.PACK_SEASON, 1, calendar='season', title=brew.SEASON_TITLE)
            brew.translate({}, 'story.pud', {}, brew.PACK_CAMPAIGN, 1)
        self.assertEqual(cards, [-1, -1, -1, brew.SEASON_OPENING_SCENE])         # (each built twice: the first with no card)
        self.assertEqual(brew.title_card(-1, brew.SEASON_TITLE, {}), 1108)
        self.assertEqual(brew.title_card(brew.SEASON_OPENING_SCENE, brew.SEASON_TITLE, {}), 1015)
        self.assertGreaterEqual(brew.SEASON_VERSION, 6)

    def test_fall_06s_two_slips_are_put_right_where_they_are(self):
        # Owner, 2026-12-31: a class rolls seven events, not six, and the dogs' menu's second and third answers have their scenes.
        from types import SimpleNamespace
        brew = self.brew
        for script, slips in brew.SEASON_SLIPS.items():
            code = [(0x1A, 6)] * (max(pc for pc, *_ in slips) + 1)
            for pc, opcode, old, _new in slips:
                code[pc] = (opcode, old)
            before = list(code)
            brew.fix_season_slips(SimpleNamespace(code=code), script)
            self.assertEqual({pc: code[pc] for pc in range(len(code)) if code[pc] != before[pc]},
                             {pc: (opcode, new) for pc, opcode, _old, new in slips})
            with self.assertRaises(brew.StoryError):            # (another build of it: not patched blind)
                brew.fix_season_slips(SimpleNamespace(code=code), script)
        self.assertEqual([(new & 255, new >> 8) for _pc, _op, _old, new in brew.SEASON_SLIPS[25045]], [(1, 55), (2, 64)])
        untouched = [(0x1A, 6)] * 800
        brew.fix_season_slips(SimpleNamespace(code=untouched), 25003)
        self.assertEqual(untouched, [(0x1A, 6)] * 800)
        self.assertGreater(brew.SEASON_SLIPS_VERSION, max(brew.INPUT_VERSION, brew.SEASON_VERSION))

    def test_the_calendar_counts_days_past_the_end_of_a_month_and_a_year(self):
        # audit TRN-9: the real stories the tests play stay inside one month, and CI has none of them.
        from test_vm import program as vm_program
        brew, numbers = self.brew, {}

        def run(start, build, count):
            """The values of service 13 `build(s, context)` calls, with the calendar started on `start` (month, date, weekday)."""
            rewriter = Rewriter(vm_program(0x33), zero_gap=True)
            context = brew.calendar_words(rewriter)
            keys = brew.START_MONTH_KEY, brew.START_DATE_KEY, brew.WEEKDAY_KEY

            def prologue(s):
                for key, value in zip(keys, start):
                    brew.set_global(s, key, lambda value=value: s.push(value))
                build(s, context)
            rewriter.prologue(prologue)
            vm, seen = KiwiVM(rewriter.finish()), []
            numbers.clear()
            for _ in range(5000):
                stop = vm.run()
                if stop.kind == StopKind.HALT:
                    self.assertEqual(len(seen), count)
                    return seen
                if stop.yield_id == 54:
                    numbers[stop.args[0]] = stop.args[1]
                elif stop.yield_id == 13:
                    seen.append(stop.args)
                vm.resume(numbers.get(stop.args[0], 0) if stop.yield_id == 55 else 0)
            self.fail('it did not end')

        def dates(days):
            def build(s, context):
                for day in days:
                    brew.date_of(s, context, lambda: s.push(day))
                    s.emit(0x40, context['cal_t']); s.emit(0x40, context['cal_t'] + 1)
                    brew.push_weekday(s, lambda: s.push(day))
                    s.call(13, 3)
            return build

        def indexes(days):
            def build(s, context):
                for month, date in days:
                    brew.push_day_index(s, context, lambda: s.push(month), lambda: s.push(date))
                    s.call(13, 1)
            return build
        # Thursday, April 29: a 30-day month, then May's 31 days.
        self.assertEqual(run((4, 29, 4), dates((0, 1, 2, 33)), 4), [(4, 29, 4), (4, 30, 5), (5, 1, 6), (6, 1, 2)])
        self.assertEqual(run((4, 29, 4), indexes(((4, 29), (4, 30), (5, 1), (6, 1))), 4), [(0,), (1,), (2,), (33,)])
        # Wednesday, December 30, into the next year.
        self.assertEqual(run((12, 30, 3), dates((1, 2)), 2), [(12, 31, 4), (1, 1, 5)])
        self.assertEqual(run((12, 30, 3), indexes(((12, 31), (1, 1), (2, 1))), 3), [(1,), (2,), (33,)])

    def test_a_changed_line_too_long_for_its_place_stops_the_build(self):
        # audit TRN-5: it was cut there and ran into the next line.
        brew = self.brew
        source = program(0x33, words=(*text_words('abc'), *text_words('next line')))
        strings = lambda p: [t for _, t, _ in brew.data_strings(p)]
        self.assertEqual(strings(brew.rewrite_strings(source, lambda t: b'xyz' if t == b'abc' else None)), [b'xyz', b'next line'])
        for text in (b'abcd', b'abcdefg'):
            with self.assertRaisesRegex(brew.StoryError, 'bytes of room'):
                brew.rewrite_strings(source, lambda t: text if t == b'abc' else None)

    def test_07s_player_name_is_kept_by_the_leads_gender(self):
        # TRANSLATION_AUDITS.md §2 (owner, 2026-11-18): eight male and eight female '07 stories and Fall '06 (male); '08's
        # Campaign and the M.A.S.H. packs (76-81) keep `$USR`. Each key is a valid presentation record.
        from exp_runtime.presentation import presentation_bytes
        keys = self.brew.PLAYER_NAME_KEYS
        self.assertEqual(sorted(e for (p, e), k in keys.items() if k == '$USR_M' and p == 31100),
                         [14, 16, 20, 23, 25, 26, 27, 75])
        self.assertEqual(sorted(e for (p, e), k in keys.items() if k == '$USR_F'), [6, 8, 9, 15, 19, 21, 28, 74])
        self.assertEqual(keys[31200, 1], '$USR_M')
        self.assertFalse({pack for pack, _ in keys} - {31100, 31200})
        self.assertFalse({e for _, e in keys} & set(range(76, 82)))
        for key in set(keys.values()):
            presentation_bytes(dict(name_keys={'$USR': key}))

    def test_a_title_card_shows_the_owners_pick_for_its_location_or_story(self):
        # CARD_BANK by the strip it opens on (location index, sky), else CARD_BY_TITLE; an add-on picture only once it has one
        brew = self.brew
        strip = lambda index, sky: brew.BACKGROUND_BASE + brew.SKY_MODES * index + sky
        self.assertEqual(brew.title_card(strip(44, 0), 'Any', {}), 1030)
        self.assertEqual(brew.title_card(strip(21, 1), 'Any', {}), 1133)
        self.assertEqual(brew.title_card(strip(21, 2), 'Any', {}), strip(21, 2))          # no pick: the strip itself
        self.assertEqual(brew.title_card(29012, 'Euro Trashed', {}), 1033)
        self.assertEqual(brew.title_card(-1, brew.SEASON_TITLE, {}), 1108)
        self.assertEqual(brew.title_card(-1, 'Any', {}), -1)
        self.assertEqual(brew.title_card(29000, 'Theme Park', {}), 29000)
        self.assertEqual(brew.title_card(29000, 'Theme Park', {'card_pictures': {'theme_park': 26980}}), 26980)
        self.assertEqual(brew.CARD_PICTURES['theme_park'][0], 26980)

    def test_badge_icon_fixes_pick_brews_own_pictures_and_leave_other_stories_alone(self):
        # The owner's badge review (2026-11-18): every icon shown is one of BREW's small pictures the add-on carries; the heart,
        # badger and lizard need revision 13; Kidnap Badger takes the badger; a story the review doesn't name gets no change.
        brew = self.brew
        for title, fixes in brew.EVENT_ICON_FIXES.items():
            for name, (before, after) in fixes.items():
                self.assertTrue(after in brew.EVENT_ICONS or after in brew.EXTRA_EVENT_ICONS, (title, name))
                self.assertNotEqual(before, brew.NO_ICON_BADGE, (title, name))     # BREW's own cell phone stays
        self.assertEqual(brew.EVENT_ICON_FIXES[brew.SEASON_TITLE]['Kidnap Badger'], (279, 276))
        self.assertEqual(brew.extra_icons(brew.SEASON_TITLE), [80, 276, 279])
        self.assertEqual(brew.extra_icons('Sadie Hawkins Day'), [80])
        self.assertEqual(brew.extra_icons('Bowling Team'), [])
        self.assertGreaterEqual(brew.ADDON_REVISION, brew.EXTRA_EVENT_ICONS_REVISION)
        icon = object()
        self.assertIs(brew.fixed_icon(None, {}, icon, None), icon)                 # no fixes: the same code as before
        self.assertIs(brew.fixed_icon(None, {'icon_fixes': []}, icon, None), icon)

    def test_a_date_card_shows_the_pick_for_the_scene_its_day_opens_on(self):
        # Owner, 2026-11-11: an '07 story's date cards each show the pick for their day's first scene (day_pictures finds them)
        brew = self.brew
        strip = lambda index, sky: brew.BACKGROUND_BASE + brew.SKY_MODES * index + sky
        self.assertEqual(brew.scene_card(strip(64, 0)), 1120)
        self.assertEqual(brew.scene_card(29015), 1027)
        self.assertIsNone(brew.scene_card(strip(21, 2)))
        self.assertEqual(brew.title_card(29003, 'French Connection', {}), 1114)       # an own picture, by its number
        def card(day):
            def prologue(rewriter, pc, argc, context):
                rewriter.prologue(lambda s: (brew.set_global(s, brew.DAY_KEY, lambda: s.push(day)),
                                             brew.set_global(s, 77, lambda: brew.push_day_card(s, {2: 1058, 4: 1120}, 1030))))
            return self.run_script(program((0x1f, 1 << 8 | 0), 0x33), {1: prologue})[1][0, 77]
        self.assertEqual((card(4), card(2), card(3)), (1120, 1058, 1030))

    def test_the_addon_takes_a_card_picture_only_from_the_episode_that_has_it(self):
        # CARD_PICTURES by hash, from a folder searched through: the smartphone's copy of the episode holds a thumbnail there
        import hashlib
        import tempfile
        from unittest.mock import patch
        from exp_runtime.exp import encode_exp
        brew, picture = self.brew, b'the HD theme park'
        table = {'theme_park': (26980, hashlib.sha1(picture).hexdigest(), (('A.exp', 26231), ('B.exp', 26021)))}
        with tempfile.TemporaryDirectory() as folder, patch.dict(brew.CARD_PICTURES, table, clear=True):
            Path(folder, 'A.exp').write_bytes(encode_exp({1: b'meta', 26231: b'a thumbnail'}))
            self.assertEqual(brew.card_pictures(folder), ({}, {}))
            Path(folder, 'HD', 'Storm').mkdir(parents=True)
            Path(folder, 'HD', 'Storm', 'B.exp').write_bytes(encode_exp({1: b'meta', 26021: picture}))
            self.assertEqual(brew.card_pictures(folder), ({26980: picture}, {'theme_park': 26980}))

    def run_script(self, prog, handlers, looks=(), numbers=None, player=True):
        """The rewritten script against SHS's number services. Returns (other calls, numbers); R after a handled call is the host's."""
        rewriter = Rewriter(prog)
        context = self.context(rewriter, looks, player)
        for pc, service, argc in rewriter.calls():
            handlers[service](rewriter, pc, argc, context)
        vm, numbers, calls = KiwiVM(rewriter.finish()), {} if numbers is None else numbers, []
        for _ in range(5000):
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                return calls, numbers
            service, args = stop.yield_id, stop.args
            result = 0
            if service in (44, 54):
                numbers[0, args[0]] = args[1]
            elif service in (45, 55):
                result = numbers.get((0, args[0]), 0)
            elif service == 52:
                numbers[args[0], args[1]] = args[2]
            elif service == 53:
                result = numbers.get((args[0], args[1]), 0)
            else:
                calls.append((service, args))
            vm.resume(result)
        raise AssertionError('the script did not halt')

    def test_quotes_go_only_where_they_wrap_a_whole_line_or_option(self):
        # '07 quotes every spoken line; SHS's box doesn't (owner, 2026-11-06). A choice list quotes each option.
        unquote = self.brew.unquote
        self.assertEqual(unquote(b'"Yeah. I wonder what this is all about?"'), b'Yeah. I wonder what this is all about?')
        self.assertEqual(unquote(b'"Yeah, definitely." | "Actually... Nah."'), b'Yeah, definitely. | Actually... Nah.')
        self.assertEqual(unquote(b"\"Why see 'Blood Baby'?\""), b"Why see 'Blood Baby'?")
        for kept in (b'"Hi," she said.', b'He said "no".', b'plain', b'"'):
            self.assertIsNone(unquote(kept), kept)
        self.assertEqual(unquote(b'"A "b" c"'), b'A "b" c')
        # Speech quoting a title keeps the inner pair (Trick or Treat, owner 2026-11-07); narrated quotes and split lines stay.
        self.assertEqual(unquote(b'"I just got this one, "Alone," that is cool."'), b'I just got this one, "Alone," that is cool.')
        self.assertEqual(unquote(b'"And, "taping of Mates" is three words."'), b'And, "taping of Mates" is three words.')
        for kept in (b'"A" and "B"', b'"Hi," she said, "bye."', b'"I think so..." (Oh, wow.) "Uh, could you roll off me?"'):
            self.assertIsNone(unquote(kept), kept)

    def test_entry_title_and_a_quoted_bracketed_option_are_tidied(self):
        # Owner, 2026-11-07: '07's name entry has no brackets; Male Cheerleader quotes a bracketed option as well.
        tidy = self.brew.tidy
        self.assertEqual(tidy(b'(Enter name:)'), b'Enter name:')
        self.assertIsNone(tidy(b'(Please enter your name.)'))
        self.assertEqual(tidy(b'Okay.|"(Point at Beth and say, "Let\'s go.")" '), b'Okay.|Point at Beth and say, "Let\'s go." ')

    def test_upgrade_gives_kiwi_v2_with_the_same_machine(self):
        body = struct.pack('>4H', 0, 0, 0, 1) + bytes((0x33,))
        upgraded = decode_program(self.brew.upgrade(b'kiwi\x01\x00' + body))
        self.assertEqual((upgraded.version, upgraded.previous_flag, [i.opcode for i in upgraded.instructions]), (2, 0, [0x33]))

    def test_a_look_is_found_when_its_character_is_next_shown(self):
        entries = [271, -1, 0, 219, 225]
        code = [0x5A, (0x1A, 1000), call(13, 2)]
        for value in entries:
            code += [(0x1A, 3), (0x1A, 635), (0x1A, value), call(62, 3)]
        line = [(0x1A, 3), (0x1A, 0), (0x1A, 2), call(72, 3)]
        handlers = {62: self.brew.list_push, 64: self.brew.list_set, 13: self.brew.scene_open, 72: self.brew.line}
        bank, changed_bank = 27005, 27010
        changed = [271, -1, 0, 219, 300]
        looks = [(self.brew.look_hash(entries), bank), (self.brew.look_hash(changed), changed_bank)]
        calls, numbers = self.run_script(program(*code, *line, *line, 0x33, words=text_words('Hi')), handlers, looks)
        # Found once, however many lines follow, and not while the list was being built.
        self.assertEqual([c for c in calls if c[0] == 72], [(72, (3, bank))])
        self.assertLess(calls.index((72, (3, bank))), next(i for i, c in enumerate(calls) if c[0] == 13 and len(c[1]) == 3))
        # Entry 2 is 0: BREW's pink box.
        self.assertEqual(numbers[3, self.brew.THEME], 2)
        # A thing's look (the phone, 144) or one with no picture is the smartphone's grey box (owner, 2026-11-07).
        for body in (144, -1):
            code = [0x5A]
            for value in (body, -1, 1):
                code += [(0x1A, 7), (0x1A, 635), (0x1A, value), call(62, 3)]
            _, grey = self.run_script(program(*code, 0x33), {62: self.brew.list_push}, looks)
            self.assertEqual(grey[7, self.brew.THEME], self.brew.GREY_THEME, body)
        # A re-dress to another known look: the hash moves with the changed entry.
        redress = [(0x1A, 3), (0x1A, 635), (0x1A, 4), (0x1A, 300), call(64, 4)]
        numbers[0, self.brew.DEPTH_KEY] = 1
        calls, numbers = self.run_script(program(*redress, *line, 0x33, words=text_words('Hi')), handlers, looks, numbers)
        self.assertEqual([c for c in calls if c[0] == 72], [(72, (3, changed_bank))])

    def said(self, words, code, captions=None):
        """What the narrator says and which badges show, running `code` (lines through line()) with a scene open."""
        rewriter = Rewriter(program(*code, words=words))
        context = self.context(rewriter)
        if captions is not None:
            context['captions'] = [(address, icon, rewriter.text(text)) for address, icon, text in captions]
        for pc, service, argc in rewriter.calls():
            {72: self.brew.line, 1: self.brew.title_line}[service](rewriter, pc, argc, context)
        vm, out, numbers = KiwiVM(rewriter.finish()), [], {(0, self.brew.DEPTH_KEY): 1}
        globals_ = {self.brew.DEPTH_KEY: 1}

        def read(address):
            text = bytearray()
            for w in vm.data[address:]:
                for c in ((w >> 8) & 255, w & 255):
                    if not c:
                        return text.decode()
                    text.append(c)
        for _ in range(5000):
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                return out
            args, result = stop.args, 0
            if stop.yield_id in (52, 53):
                if stop.yield_id == 52:
                    numbers[args[0], args[1]] = args[2]
                else:
                    result = numbers.get((args[0], args[1]), 0)
            elif stop.yield_id in (44, 54):
                globals_[args[0]] = args[1]
            elif stop.yield_id in (45, 55):
                result = globals_.get(args[0], 0)
            elif stop.yield_id == 13:
                thought = len(args) == 4 and args[0] in (0xFFFE, -2)
                out.append(('thought', read(args[1])) if thought else read(args[0]))
            elif stop.yield_id == 90:
                out.append(('badge', args[0], read(args[1]) if args[1] != 0xFFFF and args[1] != -1 else None))
            elif stop.yield_id == 22:                       # format, %s and %d only (an event opener's `%s..`: dots)
                values = iter(args[2:])
                text = re.sub(r'%[sd]', lambda m: read(next(values)) if m.group() == '%s' else str(next(values)), read(args[1]))
                data = text.encode() + b'\0' * (2 - len(text.encode()) % 2)
                for k in range(0, len(data), 2):
                    vm.data[args[0] + k // 2] = data[k] << 8 | data[k + 1]
            vm.resume(result)
        self.fail('did not halt')

    def test_a_line_led_by_speech_splits_from_its_asides_and_one_led_by_an_aside_does_not(self):
        # Owner, 2026-11-06 (Detention to the Rescue): '07 mixes quoted speech and bracketed asides in one line.
        led = '"Excellent. And we got Lyle." (She opens a pocket and the lizard pops his head out.)'
        said = self.said(text_words(led), [(0x1A, 3), (0x1A, 0), (0x1A, 0xFFFF), call(72, 3), 0x33])
        self.assertEqual(said, ['Excellent. And we got Lyle.', ('thought', 'She opens a pocket and the lizard pops his head out.')])
        self.assertEqual(self.brew.tidy(b'(Whispers.) "Calm down, little guy..."'), b'(Whispers.) Calm down, little guy...')
        self.assertEqual(self.brew.shown_parts(b'(Whispers.) Calm down, little guy...'), [(b'(Whispers.) Calm down, little guy...', False)])

    def test_a_story_told_through_a_lead_asks_with_the_lead_and_a_named_menu_with_its_one(self):
        # Owner, 2026-12-12 (ROADMAP 4.15): four stories have no You (character 0 is Event), so the lead is the player; Rock Band,
        # Part 2's menus titled MoonDog and Raven are theirs to answer, and Spud's otherwise
        brew = self.brew
        self.assertEqual({brew.STORY_PLAYERS[t] for t in ('Out of this World Fashions', 'Revenge of the Geeks', 'Science Camp',
                                                          'The Tea Leaf')}, {1})
        self.assertEqual(brew.STORY_PLAYERS['Rock Band, Part 2'], 2)
        words = text_words('MoonDog') + text_words('Raven') + text_words('You')
        rewriter = Rewriter(program(0x33, words=words))
        plain = self.context(rewriter)
        self.assertEqual((plain['player_id'], plain['askers']), (brew.PLAYER, ()))
        rewriter = Rewriter(program(0x33, words=words))
        asked = brew.script_context(rewriter, 25001, {}, True, rewriter.program, player_id=2,
                                    askers=brew.CHOICE_ASKERS['Rock Band, Part 2'])
        self.assertEqual(asked['player_id'], 2)
        self.assertEqual(sorted(character for _, character in asked['askers']), [3, 6])

    def test_choice_options_lose_brackets_but_lines_keep_theirs(self):
        self.assertEqual(self.brew.tidy(b"(Play it off like it's a joke.)|(Kiss Angie.)"), b"Play it off like it's a joke.|Kiss Angie.")
        self.assertEqual(self.brew.tidy(b'"Yes."|(Shrug.)'), b'Yes.|Shrug.')
        for kept in (b'(She sighs.)', b'(A) and (B)|Other', b'He said "no" (quietly).'):
            self.assertIsNone(self.brew.tidy(kept), kept)

    def test_a_word_games_question_gets_its_names(self):
        # Service 71 shows its texts raw (ENGINE_ABI), so the translator fills `$USR` in first (Detention, 2026-11-06).
        rewriter = Rewriter(program(0x33, words=text_words("Don't worry, $USR! Hand me a $TOOL.") + text_words('Plain.')))
        found = self.brew.named_texts(rewriter.program, rewriter)
        self.assertEqual([keys for _, _, keys in found], [['$USR', '$TOOL']])

    def test_a_long_line_is_said_in_pieces_at_sentence_ends(self):
        text = ('It\'s gym class today, and as usual, Jane has forged a doctor\'s note to get out of gym. It\'s not that she hates '
                'sports, it\'s just that she\'d rather be studying. That 4.0 GPA doesn\'t happen by accident.')
        said = self.said(text_words(text), [(0x1A, 0xFFFF), (0x1A, 0), (0x1A, 0xFFFF), call(72, 3), 0x33])
        self.assertEqual(said, self.brew.split_long(text))
        self.assertEqual(len(said), 2)
        self.assertTrue(all(len(piece) <= self.brew.LONGEST_LINE for piece in said))

    def test_the_title_line_is_left_out(self):
        fmt, title = text_words('%s\n\n%s'), text_words('Hi.')
        buffer = len(fmt) + len(title)
        words = fmt + title + [0] * 20
        code = [(0x1A, buffer), 0x5A, (0x1A, len(fmt)), (0x1A, len(fmt)), call(1, 4),
                (0x1A, 0xFFFF), (0x1A, buffer), (0x1A, 0xFFFF), call(72, 3),
                (0x1A, 0xFFFF), (0x1A, len(fmt)), (0x1A, 0xFFFF), call(72, 3), 0x33]
        self.assertEqual(self.said(words, code), ['Hi.'])

    def test_a_caption_is_a_badge_for_the_next_line_only(self):
        caption, line = text_words('Monday, after school: At the Gym.'), text_words('Hi.')
        code = [(0x1A, 0xFFFF), (0x1A, 0), (0x1A, 0xFFFF), call(72, 3)]
        code += [(0x1A, 0xFFFF), (0x1A, len(caption)), (0x1A, 0xFFFF), call(72, 3)] * 2 + [0x33]
        said = self.said(caption + line, code, captions=[(0, 26504, 'MON - At the Gym')])
        # The line said with the badge ends in three dots (an event's opener, owner 2026-11-07); the next is as written.
        self.assertEqual(said, [('badge', 26504, 'MON - At the Gym'), 'Hi...', ('badge', -1, None), 'Hi.'])

    def test_a_caption_badge_goes_after_the_first_piece_of_a_long_line(self):
        caption = text_words('Monday: At home.')
        text = 'A first sentence that runs on for quite a while. ' * 3 + 'And then a second one, which also takes its time to end.' * 2
        code = [(0x1A, 0xFFFF), (0x1A, 0), (0x1A, 0xFFFF), call(72, 3), (0x1A, 0xFFFF), (0x1A, len(caption)), (0x1A, 0xFFFF), call(72, 3), 0x33]
        said = self.said(caption + text_words(text), code, captions=[(0, 26566, 'MON - At home')])
        pieces = self.brew.split_long(text)
        self.assertEqual(said, [('badge', 26566, 'MON - At home'), pieces[0], ('badge', -1, None), *pieces[1:]])

    def test_a_caption_badge_names_the_day_and_place_with_brews_icon(self):
        self.assertEqual(self.brew.caption_badge('Wednesday, after school: Tryouts, Phase 2.'), (self.brew.EVENT_ICON_BASE + 104, 'WED - Tryouts, Phase 2'))
        self.assertEqual(self.brew.caption_badge('Wednesday night, Inside the party'), (self.brew.EVENT_ICON_BASE + 138, 'WED Night - Inside the party'))
        self.assertEqual(self.brew.caption_badge('Monday, after school: Driving home alone.')[0], self.brew.EVENT_ICON_BASE + 113)
        self.assertEqual(self.brew.caption_badge('At school: Meeting Brian.'), (self.brew.EVENT_ICON_BASE + 108, 'At school - Meeting Brian'))

    def test_the_title_card_has_the_events_day_as_brews_planner_heads_it(self):
        # setup: the calendar (69) from November 18, a Monday, then the event (33) on November 20.
        code = [(0x1A, 810), (0x1A, 900), (0x1A, 11), (0x1A, 18), (0x1A, 1), (0x1A, 11), (0x1A, 20), call(69, 7)]
        code += [(0x1A, 26000), 0x5A, 0x5A, 0x5A, (0x1A, 11), (0x1A, 20), (0x1A, 810), (0x1A, 0xFFFF), (0x1A, 104), 0x5A, call(33, 10), 0x33]
        script = program(*code).to_bytes()
        self.assertEqual(self.brew.event_date({25001: b'kiwi\x01' + script[6:]}), 'Wednesday, November 20')   # v2 less its link flag

    def test_text_entry_is_the_smartphones_and_its_answer_becomes_the_events_text(self):
        title, default = text_words('Enter your name'), text_words('Jenny')
        code = [(0x1A, 0), (0x1A, len(title)), 0x5B, call(29, 3), 0x21, call(99, 1), 0x33]
        rewriter = Rewriter(program(*code, words=title + default))
        context = self.context(rewriter)
        for pc, service, argc in rewriter.calls():
            if service == 29:
                self.brew.text_entry(rewriter, pc, argc, context)
        vm, seen = KiwiVM(rewriter.finish()), []

        def read(address):
            out = bytearray()
            for w in vm.data[address:]:
                for c in ((w >> 8) & 255, w & 255):
                    if not c:
                        return out.decode()
                    out.append(c)
        for _ in range(100):
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                break
            args = stop.args
            if stop.yield_id == 17:
                seen.append((17, read(args[0]), read(args[1]), read(args[2])))
            elif stop.yield_id == 46:
                seen.append((46, read(args[0]), args[1]))
            else:
                seen.append((stop.yield_id, tuple(args)))
            vm.resume(0x7FF5 if stop.yield_id == 17 else 0)
        # (55: is a badge up? one goes after the entry it came with, brew.badge_off)
        self.assertEqual(seen, [(17, 'Enter your name', '', 'Jenny'), (55, (self.brew.BADGE_UP_KEY,)),
                                (46, self.brew.EVENT_TEXT, 0x7FF5), (99, (1,))])

    def test_a_big_casts_setup_stays_within_the_sessions_budget(self):
        """Quiz 3's setup, 16 characters of 23 entries, once ran out searching the look table at every write."""
        code = []
        for character in range(16):
            for value in range(23):
                code += [(0x1A, character), (0x1A, 635), (0x1A, value + 200), call(62, 3)]
        rewriter = Rewriter(program(*code, 0x33))
        context = self.context(rewriter, [(i, 27000 + 5 * i) for i in range(30)])
        for pc, service, argc in rewriter.calls():
            self.brew.list_push(rewriter, pc, argc, context)
        vm, numbers, steps = KiwiVM(rewriter.finish()), {}, 0
        while True:
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                break
            steps += 1
            args = stop.args
            if stop.yield_id == 52:
                numbers[args[0], args[1]] = args[2]
            vm.resume(numbers.get((args[0], args[1]), 0) if stop.yield_id == 53 else 0)
        self.assertLess(steps, 2500)

    def test_a_timed_menu_counts_its_options_and_takes_a_random_one_at_the_limit(self):
        options = text_words('One|Two|Three|Four')
        code = [(0x1A, 0), (0x1A, 0), (0x1A, 500), call(30, 3), (0x1A, 4000), call(31, 1), call(74, 0), 0x33]
        handlers = {30: self.brew.spinning_menu, 31: self.brew.menu_timer, 74: self.brew.wait}
        rewriter = Rewriter(program(*code, words=options))
        context = self.context(rewriter)
        for pc, service, argc in rewriter.calls():
            handlers[service](rewriter, pc, argc, context)
        vm, seen = KiwiVM(rewriter.finish()), []
        while True:
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                break
            seen.append((stop.yield_id, stop.args))
            vm.resume(3 if stop.yield_id == 27 else 0)
        self.assertIn((27, (4,)), seen)
        choice = next(args for service, args in seen if service == 1)
        self.assertEqual((choice[3], choice[4], choice[5]), (4000, 3, -2))

    def test_narration_loses_its_brackets_and_a_characters_become_a_thought(self):
        text = text_words('(Thinking.)') + text_words('(One.) Two (three.)')
        words = len(text_words('(Thinking.)'))
        def said(character):
            code = [0x5A, (0x1A, 1000), call(13, 2), (0x1A, character), (0x1A, 0), (0x1A, -1), call(72, 3),
                    (0x1A, character), (0x1A, words), (0x1A, -1), call(72, 3), 0x33]
            prog = program(*code, words=text)
            rewriter = Rewriter(prog)
            context = self.context(rewriter)
            for pc, service, argc in rewriter.calls():
                {13: self.brew.scene_open, 72: self.brew.line}[service](rewriter, pc, argc, context)
            final = rewriter.finish()
            memory = list(final.main_words) + [0] * final.gap_count + list(final.extra_words)
            def read(address):
                out = bytearray()
                for w in memory[address:]:
                    for c in (w >> 8, w & 255):
                        if not c:
                            return out.decode()
                        out.append(c)
            vm, lines = KiwiVM(final), []
            numbers = {}
            while True:
                stop = vm.run()
                if stop.kind == StopKind.HALT:
                    return lines
                args, result = stop.args, 0
                if stop.yield_id in (44, 54):
                    numbers[args[0]] = args[1]
                elif stop.yield_id in (45, 55):
                    result = numbers.get(args[0], 0)
                elif stop.yield_id == 73:
                    result = 27000
                elif stop.yield_id == 13:
                    lines.append((args[0], read(args[1])) if args[0] < 0 else ('line', read(args[0]), args[1]))
                vm.resume(result)
        narrated = said(-1)
        self.assertEqual(narrated, [('line', 'Thinking.', self.brew.NARRATOR), ('line', '(One.) Two (three.)', self.brew.NARRATOR)])
        spoken = said(2)
        self.assertEqual(spoken, [(-2, 'Thinking.'), ('line', '(One.) Two (three.)', 2)])

    def word_game_run(self, scores, result, rounds=4):
        """An authored routine like the games', called with a word list and scores; (service 71's arguments as text, what it returned)."""
        names = ['Good', 'Fine', '(Bad)', 'Worse']
        words, addresses = [], []
        for name in names:
            addresses.append(len(words))
            words += text_words(name)
        word_list, score_list, title, options = len(words), len(words) + 4, len(words) + 8, len(words) + 20
        words += addresses + [s & 0xffff for s in scores] + text_words('Move %d/%d') + [0] * 40
        routine = 14
        code = [(0x1A, options), (0x1A, word_list), (0x1A, score_list), (0x1A, 4), (0x1A, 4), (0x1A, -1), (0x1A, rounds), (0x1A, title),
                (0x1A, 500), (0x1A, 4000), 0x5B, 0x42, (0x29, routine), 0x33][:-1]
        # the routine: its first instructions are replaced; what matters is that it holds the usual calls.
        code += [0x33, 0x48, 0x4A, (0x40, options), (0x40, options), (0x1A, 500), call(30, 3), (0x1A, 4000), call(31, 1), call(32, 0), call(74, 0), 0x22, 0x43]
        prog = program(*code, words=words)
        start = next(i.pc for i in prog.instructions if i.opcode == 0x48)
        rewriter = Rewriter(prog)
        # (The real routine is told by its opcodes' fingerprint, ROUTINE_SHAPE; this authored one has its own.)
        from unittest import mock
        with mock.patch.object(self.brew, 'ROUTINE_SHAPE', self.brew.routine_shape(prog.instructions, start)):
            context = self.context(rewriter)
        self.assertEqual(context['routine'], start)
        self.brew.word_game(rewriter, start, context)
        final = rewriter.finish()
        vm, game = KiwiVM(final), None
        def read(address):
            out = bytearray()
            for w in vm.data[address:]:
                w &= 0xffff
                for c in (w >> 8, w & 255):
                    if not c:
                        return out.decode()
                    out.append(c)
        store = {}
        for _ in range(4000):
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                return game, vm.b
            args, answer = stop.args, 0
            if stop.yield_id == 25:
                vm.data_text = None
                self.brew_append(vm, args)
            elif stop.yield_id == 71:
                game = (read(args[2]), read(args[3]))
                answer = result
            elif stop.yield_id == 53:
                answer = store.get((args[0], args[1]), 0)
            vm.resume(answer)
        self.fail('did not halt')

    @staticmethod
    def brew_append(vm, args):
        def read(address):
            out = bytearray()
            for w in vm.data[address:]:
                w &= 0xffff
                for c in (w >> 8, w & 255):
                    if not c:
                        return bytes(out)
                    out.append(c)
        text = read(args[0]) + read(args[1]) + b'\0'
        text += b'\0' * (len(text) % 2)
        for i in range(0, len(text), 2):
            value = text[i] << 8 | text[i + 1]
            vm.data[args[0] + i // 2] = value - 65536 if value > 32767 else value

    def test_a_spinning_menu_routine_plays_as_a_word_game_on_its_scores(self):
        game, total = self.word_game_run([1, 1, 0, 0], 6)
        # Bad words lose their brackets.
        self.assertEqual(game, ('Good|Fine', 'Bad|Worse'))
        self.assertEqual(total, 4)                          # the pass mark is every round's best score
        self.assertEqual(self.word_game_run([1, 1, 0, 0], 3)[1], 2)
        self.assertEqual(self.word_game_run([1, 1, 0, 0], 0)[1], 0)
        self.assertEqual(self.word_game_run([1, 1, 0, 0], 20)[1], 4)        # no more than the best total
        self.assertEqual(self.word_game_run([2, 1, 0, 0], 32767)[1], 8)     # the skip prompt's Win, which once overflowed into a loss
        self.assertEqual(self.word_game_run([2, 1, 0, 0], 6)[1], 8)         # a word worth 2

    def test_cues_play_as_sound_or_music_and_the_chimes_are_answer_hints(self):
        from exp_runtime.shs import profile
        for cue, service, args in ((8011, 79, (self.brew.MUSIC_BASE + 11,)), (8000, 80, (self.brew.MUSIC_BASE, 0)), (8003, 80, (self.brew.MUSIC_BASE + 3, 0))):
            calls, _ = self.run_script(program((0x1A, cue), call(9, 1), 0x33), {9: self.brew.music})
            self.assertEqual(calls, [(service, args)])
        self.assertEqual(profile.TRANSLATED_FEEDBACK_MUSIC[31000],
                         {self.brew.MUSIC_BASE + track: feedback for track, feedback in self.brew.FEEDBACK_TRACKS.items()})
        self.assertLessEqual(set(self.brew.FEEDBACK_TRACKS), self.brew.SOUND_TRACKS)

    def test_a_word_game_with_two_bad_words_shows_two_of_each(self):
        from exp_runtime.minigames import WordGame

        class Draws:
            state = 7

            def next(self):
                self.state = (self.state * 1103515245 + 12345) & 0x7fffffff
                return self.state >> 8

            def below(self, n):
                return self.next() % n
        draws = Draws()
        game = WordGame(['Move', 'Groove'], ['Fall', 'Trip'], 20000, 3000, 20000, 3000)
        for _ in range(40):
            game.deal(draws)
            self.assertEqual(sorted(game.options), ['Fall', 'Groove', 'Move', 'Trip'])
            self.assertEqual(sorted(game.weights), [-1, -1, 1, 1])
            game.validate()                         # and a save of it loads (Undo, the autosave), 2026-11-06

    def test_a_word_game_of_one_good_word_and_two_bad_shows_all_three(self):
        # Stage 5: Skating Dating's spinning menu has three words; native's word game needs two of each.
        from exp_runtime.minigames import WordGame

        class Draws:
            state = 3

            def below(self, n):
                self.state = (self.state * 1103515245 + 12345) & 0x7fffffff
                return (self.state >> 8) % n
        game = WordGame(['Skate'], ['Fall', 'Trip'], 20000, 3000, 20000, 3000)
        self.assertTrue(game.three_words)
        for _ in range(20):
            game.deal(Draws())
            self.assertEqual(sorted(game.options), ['Fall', 'Skate', 'Trip'])
            self.assertEqual(game.weights[game.options.index('Skate')], 1)
            game.validate()
        game.pick(2, Draws())
        with self.assertRaises(ValueError):
            game.pick(3, Draws())
        self.assertFalse(WordGame(['A', 'B'], ['C', 'D'], 20000, 3000, 20000, 3000).three_words)
        # Artistic Differences: two good and one bad.
        drops = WordGame(['1 drop', '2 drops'], ['0 drops'], 20000, 3000, 20000, 3000)
        drops.deal(Draws())
        self.assertEqual(sorted(drops.weights), [-1, 1, 1])
        self.assertEqual(drops.weights[drops.options.index('0 drops')], -1)
        drops.validate()

    def test_a_weekday_list_is_told_from_other_strings(self):
        # Stage 6: Fall '06's weekly calls build their other arguments from tables; the weekdays are the one weekday string pushed.
        is_list = self.brew.is_weekday_list
        for text in (b'Mo,We,Fr', b'Fr', b'Friday', b'Mon|Wed'):
            self.assertTrue(is_list(text), text)
        for text in (b'Free Time', b'Monday Planner', b'French', b'', b'Mo,Lunch'):
            self.assertFalse(is_list(text), text)

    def test_weekly_events_name_their_weekdays_by_two_letters(self):
        # 34 (CS Idol's school days): brew-calendar.js weekdaysBetween reads each day's first two letters.
        mask = self.brew.weekday_mask
        self.assertEqual(mask('Mo,We,Fr'), 0b0101010)
        self.assertEqual(mask('Tue|Thu'), 0b0010100)
        self.assertEqual(mask('Sunday|sa'), 0b1000001)
        self.assertEqual(mask(''), 0)

    def test_a_storys_own_catch_picture_is_the_addons_only_when_it_is_the_same_picture(self):
        # Stage 5: Invisible Man and Skating Dating catch their own 26501, in their 26500 bundle; other stories' 26501 differs.
        import hashlib
        from unittest import mock

        def bundle(payload):
            return b'CMB0\x01' + struct.pack('>I', 9) + payload
        picture = b'BM' + bytes(range(40))
        with mock.patch.dict(self.brew.OWN_CATCH_PICTURES, {26501: hashlib.sha1(picture).hexdigest()}, clear=True):
            missing = self.brew.missing_own_pictures
            self.assertEqual(missing({26500: bundle(picture)}), set())
            self.assertEqual(missing({26500: bundle(b'BM' + bytes(40))}), {26501})
            self.assertEqual(missing({1: b'kiwi'}), {26501})
        # (V120_PLAN.md H4: Chips Ahoy! holds the same face as 26505, its catch game's; the add-on carries it under both)
        face = self.brew.OWN_CATCH_PICTURES[26501]
        self.assertEqual(self.brew.OWN_CATCH_PICTURES[self.brew.OWN_FACE_26505], face)
        with mock.patch.dict(self.brew.OWN_CATCH_PICTURES, {26501: hashlib.sha1(picture).hexdigest(),
                                                             26505: hashlib.sha1(picture).hexdigest()}, clear=True):
            members = [b'BM' + bytes(9), b'xyz', b'abc', b'def', picture]       # (26501-26505: the face fifth)
            head, starts = 5 + 4 * len(members), []
            for member in members:
                starts.append(head + sum(len(m) for m in members[:len(starts)]))
            chips = {26500: b'CMB0' + bytes([len(members)]) + b''.join(struct.pack('>I', s) for s in starts)
                     + b''.join(members)}
            self.assertEqual(self.brew.missing_own_pictures(chips), {26501})
        self.assertGreaterEqual(self.brew.ADDON_REVISION, self.brew.OWN_FACE_26505_REVISION)

    def test_a_quiz_asks_in_the_narrators_gold(self):
        options = text_words('A|B')
        rewriter = Rewriter(program(0x5A, 0x5A, call(28, 2), call(74, 0), 0x33, words=options))
        context = self.context(rewriter, player=False)
        self.brew.menu(rewriter, 2, 2, context)
        self.brew.wait(rewriter, 3, 0, context)
        vm = KiwiVM(rewriter.finish())
        for _ in range(20):
            stop = vm.run()
            if stop.yield_id == 1:
                self.assertEqual(stop.args[5], self.brew.NARRATOR)
                return
            vm.resume(0)
        self.fail('no choice')

    def test_relationship_icons_follow_brews_value(self):
        for value, icons in ((0, -3), (19, -3), (20, -2), (30, -1), (40, 0), (65, 0), (66, 1), (76, 2), (100, 2)):
            calls, numbers = self.run_script(program((0x1A, 2), (0x1A, 407), (0x1A, value), call(58, 3), 0x33), {58: self.brew.owned_set})
            self.assertEqual((numbers[2, 407], numbers[2, self.brew.RELATIONSHIP_BREW]), (icons, value))
        # Other keys pass through, and a read of 407 is BREW's own value.
        _, numbers = self.run_script(program((0x1A, 2), (0x1A, 406), (0x1A, 50), call(58, 3), 0x33), {58: self.brew.owned_set})
        self.assertEqual(numbers, {(2, 406): 50})
        prog = program((0x1A, 2), (0x1A, 407), call(59, 2), 0x21, (0x1A, 9), 0x50, 0x04, 0x33)
        rewriter = Rewriter(prog)
        self.brew.owned_get(rewriter, 2, 2, self.context(rewriter))
        vm = KiwiVM(rewriter.finish())
        stop = vm.run()
        self.assertEqual((stop.yield_id, stop.args), (53, (2, self.brew.RELATIONSHIP_BREW)))

    def test_a_line_needs_an_open_scene_and_scenes_stack(self):
        text = text_words('Hello')
        line = [(0x1A, 2), (0x1A, 0), (0x1A, 3), call(72, 3)]
        handlers = {72: self.brew.line, 13: self.brew.scene_open, 18: self.brew.scene_close}
        calls, _ = self.run_script(program(*line, 0x33, words=text), handlers)
        self.assertEqual(calls, [])
        scenes = [0x5A, (0x1A, 1000), call(13, 2), (0x1A, 2), (0x1A, 1005), call(13, 2), *line, call(18, 0), 0x33]
        calls, _ = self.run_script(program(*scenes, words=text), handlers)
        base, sky = self.brew.BACKGROUND_BASE, self.brew.SKY_MODES
        self.assertEqual([c for c in calls if c[0] == 11],
                         [(11, (0, base)), (11, (0, base + sky * 5 + 2)), (11, (0, base))])
        self.assertIn((73, (2,)), calls)

    def test_build_query_answers_as_08(self):
        for selector, answer in ((1, 2), (2, 1), (3, 5), (4, 0)):
            prog = program((0x1A, selector), call(80, 1), 0x21, 0x04, 0x33)
            rewriter = Rewriter(prog)
            self.brew.build_query(rewriter, 1, 1, self.context(rewriter))
            vm = KiwiVM(rewriter.finish())
            self.assertEqual(vm.run().kind, StopKind.HALT)
            self.assertEqual(vm.b, answer)

    def test_name_marks_come_off_only_ends_of_short_strings(self):
        words = text_words('Girl~~') + text_words('$USR~') + text_words('a~b')
        stripped = self.brew.strip_name_marks(program(0x33, words=words))
        self.assertEqual(list(stripped.main_words), text_words('Girl') + [0] + text_words('$USR') + text_words('a~b'))

    def test_a_portrait_bank_fits_the_players_mask_exactly(self):
        """The player reads art up to twice its 128 x 150 mask as 2x; anything larger is squeezed out of proportion."""
        from PIL import Image
        left, top, right, bottom = self.brew.portrait_box((200, 240))
        width, height = self.brew.portrait_picture(Image.new('RGBA', (right - left, bottom - top))).size
        self.assertLessEqual(width, 256)
        self.assertLessEqual(height, 300)

    def test_campaign_numbers(self):
        for name, number in (('shs085_01_02_shs08.exp', 102), ('shs085_shs08_pt1.pud', 101), ('shs085_12_12_shs08.exp', 1212),
                             ('shs085_quiz_3.exp', 9003), ('shs085_SP1_shs08.exp', 9101)):
            self.assertEqual(self.brew.campaign_number(name), number)

    def test_classic_numbers_include_the_unnumbered_files(self):
        # Stage 3b: Trick or Treat is clsc_halloween.exp; French Connection's number ends its name; the rest follow 73.
        for name, number in (('clsc_034_Hooky.exp', 34), ('clsc_061_BREW_Spreading_Rumors.exp', 61), ('clsc_fr_conn_014.exp', 14),
                             ('clsc_cs_idol.exp', 74), ('clsc_halloween.exp', 75), ('clsc_mash01.exp', 76), ('clsc_mash06.exp', 81),
                             ('clsc_winter_love_day.exp', 82)):
            self.assertEqual(self.brew.classic_number(name), number)
        with self.assertRaises(self.brew.StoryError):
            self.brew.classic_number('meatloaf.exp')            # an '07 copy needs the Classic folder, to find it by title


CLASSIC_07 = (Path(__file__).resolve().parents[2] / 'reference' / 'Other Games' / "Surviving High School '07 (BREW)" / 'VX9800-backup-complete'
              / 'brew' / 'mod' / '32411')
BREW_ADDON = os.environ.get('SHSHD_BREW_ADDON')
BREW_08 = Path(__file__).resolve().parents[2] / 'reference' / 'Other Games' / "Surviving High School '08 (BREW)"


@unittest.skipUnless(importlib.util.find_spec('PIL') and (CLASSIC_07 / 'detention.exp').is_file() and BREW_08.is_dir(),
                     "needs Pillow and the player's own BREW game files")
class BrewCalendarTests(unittest.TestCase):
    """A Classic story on the calendar (Stage 3a): Detention to the Rescue runs over two days, as on BREW. They need the built
    BREW add-on too (SHSHD_BREW_ADDON); BrewShimTests has a calendar made up here, which runs everywhere (audit TRN-9)."""

    def addon(self):
        if not BREW_ADDON or not Path(BREW_ADDON).is_file():
            self.skipTest('SHSHD_BREW_ADDON (the built BREW add-on, .exp) is not set')
        return Path(BREW_ADDON)

    def test_its_events_run_in_order_under_a_card_for_each_date_and_a_badge_for_each_event(self):
        import brew
        from exp_runtime.exp import ExpArchive
        addon_path = self.addon()
        spec = ExpArchive(addon_path.read_bytes())
        name, data = brew.build_classic(CLASSIC_07 / 'detention.exp', addon_path, BREW_08 / 'addons' / 'Classic')
        self.assertEqual(name, 'Detention_to_the_Rescue_SHS07.exp')
        import playthrough as pt
        session = pt.session(data, addons=[spec])
        session.engine.random.state = 1
        cards, badges = [], []
        session.advance()
        for _ in range(6000):
            while session.transitioning:
                session.tick(session.engine.scene_transition.duration_ms)
            badge = session.engine.scene_badge
            if badge is not None and (not badges or badges[-1] != badge.text):
                badges.append(badge.text)
            action = session.pending
            if action is None or action.name in ('episode_exit', 'finished'):
                break
            if action.name == 'presentation':
                cards.append(action.details.get('subtitle'))
                session.tick(4000)
                if session.pending is not None and session.pending.name == 'presentation':
                    session.answer()
            elif action.name == 'dialogue':
                if not session.engine.dialogue_animation.complete:
                    session.answer(); session.tick(2000)
                session.answer()
            elif action.name == 'choice':
                if not session.choice_ready:
                    session.tick(250)
                session.answer(0)
            elif action.name in ('message_panel', 'loading'):
                session.tick(4000)
                if session.pending is not None and session.pending.name == action.name:
                    session.answer()
            elif action.name == 'text_input':
                session.answer('Matt')
            else:
                session.engine.word_game.score = 6
                session._complete_minigame()
        self.assertEqual(cards, ['Monday, April 10', 'Wednesday, April 12'])
        # Each badge has the time the planner jumps to (owner, 2026-11-07).
        self.assertEqual([b.strip() for b in badges], ['10:30 AM - Computer Class', '3:00 PM - Detention', '9:00 AM - Extra! Extra!'])

    def play_cards(self, data, addon):
        """A Classic build's date cards and badges, on first answers with games won."""
        import playthrough as pt
        session = pt.session(data, addons=[addon])
        session.engine.random.state = 1
        cards, badges = [], []
        session.advance()
        for _ in range(8000):
            while session.transitioning:
                session.tick(session.engine.scene_transition.duration_ms)
            badge = session.engine.scene_badge
            if badge is not None and (not badges or badges[-1] != badge.text):
                badges.append(badge.text)
            action = session.pending
            if action is None or action.name in ('episode_exit', 'finished'):
                return cards, [b.strip() for b in badges], action and action.name
            if action.name == 'presentation':
                cards.append(action.details.get('subtitle'))
                session.tick(4000)
                if session.pending is not None and session.pending.name == 'presentation':
                    session.answer()
            elif action.name == 'dialogue':
                if not session.engine.dialogue_animation.complete:
                    session.answer(); session.tick(2000)
                session.answer()
            elif action.name == 'choice':
                if not session.choice_ready:
                    session.tick(250)
                session.answer(0)
            elif action.name in ('message_panel', 'loading'):
                session.tick(4000)
                if session.pending is not None and session.pending.name == action.name:
                    session.answer()
            elif action.name == 'text_input':
                session.answer('Matt')
            elif action.name == 'brew_catch':
                session._complete_minigame(result=session.engine.brew_catch.target)
            else:
                session.engine.word_game.score = 6
                session._complete_minigame()
        self.fail('the story did not end')

    def test_weekly_school_days_run_on_their_weekdays_from_the_first_events_day(self):
        # Stage 5: CS Idol's school (34, Mo,We,Fr, its own script) runs on each of them; the setup schedules March 10 last, but the
        # title card has March 1, the first event's day, as Tardy-Slip's calendar runs; its nameless lunchtimes have no badge;
        # a badge goes after its first message in any of the story's scripts.
        import brew
        from exp_runtime.exp import ExpArchive
        addon_path = self.addon()
        import json
        if '26501' not in json.loads(ExpArchive(addon_path.read_bytes()).read(brew.SPEC))['catch']['pictures']:
            self.skipTest("needs the BREW addon's revision 6 (its catch game catches the yawning face)")
        name, data = brew.build_classic(BREW_08 / 'addons' / 'Classic' / 'clsc_cs_idol.exp', addon_path, BREW_08 / 'addons' / 'Classic')
        self.assertEqual(name, 'CS_Idol_SHS07.exp')
        cards, badges, end = self.play_cards(data, ExpArchive(addon_path.read_bytes()))
        self.assertEqual(end, 'episode_exit')
        self.assertEqual(cards, ['Monday, March 1', 'Wednesday, March 3', 'Friday, March 5', 'Monday, March 8', 'Wednesday, March 10',
                                 'Friday, March 12', 'Monday, March 15'])
        # Each school day's caption (`School / March %d`, narration in BREW) is its badge, and every badge shows the time the planner
        # jumps to, not a date, which the cards have (owner, 2026-11-07); a nameless event (March 5's breakfast) shows just its time. March
        # 12 and 15 say nothing at school, so Practice and CS Idol come straight after.
        self.assertEqual(badges, ['9:00 AM - School', "4:30 PM - Dad's Suprise", '9:00 AM - School', '3:00 PM - Audition', '7:30 AM',
                                  '9:00 AM - School', '3:00 PM - At Home', '9:00 AM - School', '3:00 PM - Practice', '9:00 AM - School', '3:00 PM - Practice',
                                  '3:00 PM - CS Idol'])

    def test_fall_06_runs_its_term_on_the_season_driver(self):
        # Stage 6a: '07's built-in season, on the season driver (events kept once, a list per day), runs its first school week
        # Monday to Friday with time badges, its spinning menus outside the word-game routine as questions. Stage 6c (owner,
        # 2026-11-07): a card each week, `Week 1 of 13` over its school days' dates, and a narration line naming each new day.
        import brew
        from exp_runtime.exp import ExpArchive
        pud = CLASSIC_07 / 'res_xlarge.pud'
        addon_path = self.addon()
        if not pud.is_file():
            self.skipTest("needs '07's base pack")
        name, data = brew.build_season(pud, addon_path)
        self.assertEqual(name, 'Fall_06_Football_Season_SHS07.exp')
        archive = ExpArchive(data)
        self.assertEqual((archive.metadata().pack_id, archive.metadata().episode_id), (brew.PACK_SEASON, brew.SEASON_EPISODE))
        self.assertIn(brew.DRIVER_SCRIPT, archive.entries)
        import playthrough as pt
        session = pt.session(data, addons=[ExpArchive(addon_path.read_bytes())])
        session.engine.random.state = 1
        cards, badges, seen, nested, days, classes, menus = [], [], Counter(), Counter(), [], [], set()
        session.advance()
        for _ in range(3000):
            while session.transitioning:
                session.tick(session.engine.scene_transition.duration_ms)
            nested[(session.scene, len(session.nest_stack))] += session.scene in (25039, 25040)
            badge = session.engine.scene_badge
            if badge is not None and (not badges or badges[-1] != badge.text):
                badges.append(badge.text)
            action = session.pending
            if action is None or action.name in ('episode_exit', 'finished') or len(days) > 3:
                break
            if action.name == 'dialogue' and re.fullmatch(r'\w+day, \w+ \d+\.', action.details.get('text') or ''):
                days.append((len(cards), action.details['text']))
            if action.name == 'dialogue' and re.fullmatch(r'\w+ class\.+', action.details.get('text') or ''):
                classes.append((action.details.get('speaker') or '', action.details['text']))
            if action.name == 'presentation':
                cards.append((action.details.get('title'), action.details.get('subtitle')))
                session.tick(4000)
                if session.pending is not None and session.pending.name == 'presentation':
                    session.answer()
            elif action.name == 'dialogue':
                if not session.engine.dialogue_animation.complete:
                    session.answer(); session.tick(2000)
                session.answer()
            elif action.name == 'choice':
                menus.add((action.details.get('title'), action.details.get('text')))
                if not session.choice_ready:
                    session.tick(250)
                options = action.details.get('options') or ['']
                key = tuple(options)
                session.answer(seen[key] % len(options))      # (a menu that comes back moves on: the tutorial asks till it's right)
                seen[key] += 1
            elif action.name == 'character_picker':
                session.answer(0); session.answer()
            elif action.name == 'text_input':
                session.answer('Matt')
            elif action.name == 'brew_catch':
                session._complete_minigame(result=session.engine.brew_catch.target)
            elif action.name == 'word_game':
                session.engine.word_game.score = 6
                session._complete_minigame()
            else:
                session.tick(4000)
                if session.pending is not None and session.pending.name == action.name:
                    session.answer()
        self.assertEqual(cards, [('Week 1 of 13', 'September 13-17'), ('Week 2 of 13', 'September 20-24')])
        self.assertEqual(days, [(1, 'Monday, September 13.'), (1, 'Wednesday, September 15.'), (1, 'Friday, September 17.'),
                                (2, 'Monday, September 20.')])
        # Owner, 2026-11-08: a class's plate (`Art` over `Art class.`) adds nothing, so the line is the narrator's.
        self.assertTrue(classes)
        self.assertEqual({speaker for speaker, _ in classes}, {''})
        # Owner, 2026-11-11: a menu with a title of its own and nothing under it says `Make your choice!` over that title.
        self.assertIn((brew.CHOICE_TITLE, 'Which class?'), menus)
        self.assertFalse({title for title, _ in menus} & {'Which class?', 'Action?', 'Eavesdrop?', brew.YOU_TITLE})
        self.assertIn('3:00 PM - Free Time', [b.strip() for b in badges])     # (the weekly Free Time; classes follow the answers)
        # Stage 6b: a class's due events (37) run inside it at its next wait, through the nest runner, one level deep: the native
        # engine runs them one after another, each to its end, never one inside another (FUN_0000af08).
        self.assertTrue(sum(nested.values()), 'no class event ran')
        self.assertEqual({depth for (scene, depth), count in nested.items() if count}, {2})

    def test_07_funky_monkey_takes_08s_ending_scenes(self):
        # Owner, 2026-11-07: Funky Monkey's '07 entry keeps its writing but takes '08's code fixes: five endings open on its own
        # scene (14 to 26505), where '07's kept whatever was showing.
        import brew
        from unittest import mock
        from exp_runtime.exp import ExpArchive
        addon_path = self.addon()

        def scenes():
            _, data = brew.build_classic(CLASSIC_07 / 'monkey.exp', addon_path, BREW_08 / 'addons' / 'Classic')
            story = brew.decode_program(ExpArchive(data).read(brew.STORY_SCRIPT))
            return sum(1 for i in story.instructions if (i.opcode, i.operand) == (0x1a, brew.OWN_SCENE_26505))
        fixed = scenes()
        with mock.patch.dict(brew.CONTEXT_FIXES, {}, clear=True):
            plain = scenes()
        self.assertEqual((fixed - plain) % len(brew.FUNKY_MONKEY_ENDINGS), 0)       # (each the same scene change, inserted once)
        self.assertGreater(fixed, plain)
        # Owner, 2026-11-18: it takes '08's copy-edit too (its typo fixes and rewordings, in '07's style), but keeps '07's two
        # rewritten lines, and it's the only Funky Monkey. A line that grows is a new string its push names, taken as one
        # of the script's own (its aside still its own line).
        import json
        import playthrough as pt
        _, data = brew.build_classic(CLASSIC_07 / 'monkey.exp', addon_path, BREW_08 / 'addons' / 'Classic')
        self.assertEqual(json.loads(ExpArchive(data).read(5).split(b'\0', 1)[1])['revision'], brew.FUNKY_MONKEY_VERSION)
        shown = [r['text'] for r in pt.play(data, [0] * 40, addons=[ExpArchive(addon_path.read_bytes())])
                 if r['kind'] == 'line']
        for line in ("Hi Lucas, I'm Adam. I'm standing at your left elbow and I'm about to extend my right fist, if your face "
                     "wants to take it.",
                     "(If it were, I'd be punching everyone from the math department all the time.)"):
            self.assertIn(line, shown)
        self.assertIn("'Cause he just thinks he's so smart and it really bugs me.", shown)       # (grown: a new string)
        self.assertFalse([line for line in shown if "you're face" in line or 'the math department all' in line
                          and 'everyone' not in line])
        story = brew.decode_program(ExpArchive(data).read(brew.STORY_SCRIPT))
        text = b''.join(w.to_bytes(2, 'big') for w in [*story.main_words, *story.extra_words])
        self.assertIn(b'Calling All Zoo Keepers | Hello Officer?', text)  # '07's two rewritten lines stay (quotes tidied)
        self.assertIn(b'items torn from the tree and some fecal.', text)

    def test_an_08_classic_copy_is_a_campaign_episode_on_the_calendar(self):
        # Stage 3b: Funky Monkey's '08 file, which really differs from '07's, is its own `(Classic)` entry under '08.
        import brew
        from exp_runtime.exp import ExpArchive
        addon_path = self.addon()
        name, data = brew.build_classic_copy(BREW_08 / 'addons' / 'Classic' / 'clsc_038_Monkey.exp', addon_path)
        self.assertEqual(name, 'Funky_Monkey_Classic_SHS08.exp')
        metadata = ExpArchive(data).metadata()
        self.assertEqual((metadata.pack_id, metadata.episode_id, metadata.title),
                         (brew.PACK_CAMPAIGN, 9238, 'Funky Monkey (Classic) (SHS08)'))
        # The calendar's driver is the story script's prologue: the setup queues it.
        story = brew.decode_program(ExpArchive(data).read(brew.STORY_SCRIPT))
        self.assertIn(brew.EVENTS_KEY, [i.operand for i in story.instructions if i.opcode == 0x1a])

    def test_a_menu_titled_you_says_make_your_choice(self):
        # Owner, 2026-11-11: BREW's `You` (967 menus in 120 stories) is the smartphone's `Make your choice!`.
        import brew
        import playthrough as pt
        from collections import Counter
        from exp_runtime.exp import ExpArchive
        addon_path = self.addon()
        _, data = brew.build_classic(CLASSIC_07 / 'detention.exp', addon_path, BREW_08 / 'addons' / 'Classic')
        session = pt.session(data, addons=[ExpArchive(addon_path.read_bytes())])
        session.engine.random.state = 1
        titles = Counter()
        session.advance()
        for _ in range(3000):
            while session.transitioning:
                session.tick(session.engine.scene_transition.duration_ms)
            action = session.pending
            if action is None or action.name in ('episode_exit', 'finished'):
                break
            if action.name == 'choice':
                titles[action.details.get('title')] += 1
                if not session.choice_ready:
                    session.tick(250)
                session.answer(0)
            elif action.name == 'dialogue':
                if not session.engine.dialogue_animation.complete:
                    session.answer(); session.tick(2000)
                session.answer()
            elif action.name == 'text_input':
                session.answer('Matt')
            elif action.name == 'word_game':
                session.engine.word_game.score = 6
                session._complete_minigame()
            elif action.name == 'brew_catch':
                session._complete_minigame(result=session.engine.brew_catch.target)
            else:
                session.tick(4000)
                if session.pending is not None and session.pending.name == action.name:
                    session.answer()
        self.assertTrue(titles[brew.CHOICE_TITLE])
        self.assertNotIn(brew.YOU_TITLE, titles)


class CasingEvidenceTests(unittest.TestCase):
    def test_translations_in_a_library_are_never_read_as_smartphone_text(self):
        # Casing learns capitals from the library's own episodes; this fork's translations (BREW's "Mathematics" class
        # among them) would teach it wrongly (2026-11-06).
        import json
        import tempfile
        import pairs
        from test_content import archive
        from test_vm import program
        from exp_runtime.exp import Metadata
        with tempfile.TemporaryDirectory() as folder:
            library = Path(folder)
            (library / 'content').mkdir()
            records = []
            for pack in (7, 31000, 31300, 31600):
                name = f'content/{pack}.exp'
                (library / name).write_bytes(archive({1: Metadata(pack, 1, ('x',) * 5).to_bytes(),
                                                      25001: program(0x33).to_bytes()}))
                records.append(dict(id=str(pack), pack_id=pack, episode_id=1, file=name, titles=['x']))
            (library / 'library.json').write_text(json.dumps(dict(episodes=records)), encoding='utf-8')
            self.assertEqual([record['pack_id'] for record, _ in pairs.library_episodes(library)], [7])


def setUpModule():
    """The builders' fixtures leave out the picker icons, wherever the owner's reference folder is (addon_icons.py)."""
    import addon_icons
    from unittest.mock import patch as _patch
    global _NO_ICON_REFERENCE
    _NO_ICON_REFERENCE = _patch.object(addon_icons, 'REFERENCE', Path(__file__).resolve().parent / 'no-reference')
    _NO_ICON_REFERENCE.start()


def tearDownModule():
    _NO_ICON_REFERENCE.stop()


if __name__ == '__main__':
    unittest.main()



class LinearEpisodeTests(unittest.TestCase):
    """linear_episode: a read-along episode re-staged as a Creator project shows the same lines, faces, backgrounds, music
    and title cards (the novel's Chapters 1-4; NOVEL_BOOK1_PLAN.md)."""

    @staticmethod
    def png(colour):
        import io
        from PIL import Image
        out = io.BytesIO()
        Image.new('RGB', (8, 8), colour).save(out, 'PNG')
        return out.getvalue()

    def source(self, choice=False):
        from exp_runtime.creator import Asset, Character, Choice, Node, Project, compile_project
        faces = [Asset(26000 + n, f'Emily {n}', self.png((10 * n, 0, 0))) for n in range(5)]
        assets = faces + [Asset(26010, 'Pool', self.png((0, 0, 200))), Asset(26011, 'Card', self.png((0, 200, 0)))]
        nodes = [Node('start', 'speakers', params={'player': 'emily', 'narrator': ''}, next='bg'),
                 Node('bg', 'background', asset=26010, next='tune'),
                 Node('tune', 'music', params={'resource': 8203, 'loop': True}, next='card'),
                 Node('card', 'title', text='The Novel', params={'subtitle': 'Chapter One', 'background': 26011}, next='a'),
                 Node('a', text='Emily dives in.', next='b'),
                 Node('b', text='(Smile at all costs.)', character='emily', expression=2, next='c'),
                 Node('c', text='Nice!', speaker='Chant', next='quiet' if not choice else 'ask'),
                 Node('quiet', 'stop_audio', next='end'),
                 Node('end', 'end')]
        if choice:
            nodes.insert(-1, Node('ask', 'choice', text='Swim?', options=[Choice('Yes', 'end'), Choice('No', 'end')]))
        project = Project(title='T', pack_id=32000, episode_id=30, nodes=nodes, assets=assets,
                          characters=[Character('emily', 'Emily', 26000, 1, [a.id for a in faces])])
        return compile_project(project)

    def shown(self, data):
        import hashlib
        from exp_runtime.exp import ExpArchive
        from linear_episode import trace
        archive = ExpArchive(data)

        def image(resource):
            return hashlib.sha1(archive.read(resource)).hexdigest() if resource in archive.entries else resource
        return [(item['kind'], item.get('speaker'), item.get('text'), item.get('subtitle'), item.get('presentation'),
                 image(item['background']), item['music'],
                 image(item['base'] + item['expression']) if item.get('base') is not None else None)
                for item in trace(data)]

    def test_the_project_shows_what_the_episode_shows(self):
        from exp_runtime.creator import compile_project
        from linear_episode import project_of
        source = self.source()
        project = project_of(source, title='T (Complete)', pack=32000, episode=31, version=1)
        self.assertEqual(self.shown(compile_project(project)), self.shown(source))
        self.assertEqual(project.characters[0].name, 'Emily')
        self.assertEqual(project.nodes[0].params['player'], project.characters[0].id)
        self.assertEqual([n.params['resource'] for n in project.nodes if n.kind == 'music'], [8203])

    def test_an_episode_with_a_choice_is_refused(self):
        from linear_episode import NotLinear, trace
        with self.assertRaises(NotLinear):
            trace(self.source(choice=True))


class NovelScenesTests(unittest.TestCase):
    """novel_scenes: scene files added after a converted episode, the book's words read by reference (authored text)."""
    chapters = {5: ['', 'CHAPTER FIVE', 'The next day, Alicia walked over.', '“Hello there,” said Alicia, “old friend.” She left.',
                    '“Thanks.”', '*Fine*, she thought. *Keep going*', 'Chatter9: Well… what’s new?',
                    '“Ask your—um—brother,” said Emily.']}

    def base(self):
        from exp_runtime.creator import Asset, Character, Node, Project
        faces = [Asset(26020 + n, f'Emily {n}', LinearEpisodeTests.png((n, 0, 0))) for n in range(5)]
        nodes = [Node('start', 'speakers', params={'player': 'char7', 'narrator': ''}, next='c1'),
                 Node('c1', text='Chapter Four ends.', next='end'), Node('end', 'end')]
        return Project(title='T', pack_id=32000, episode_id=30, nodes=nodes, assets=faces,
                       characters=[Character('char7', 'Emily', 26020, 2, [a.id for a in faces])])

    def book(self, scene, **options):
        from novel_scenes import Book, parse
        project = self.base()
        book = Book(project, card={'title': 'The Novel', 'asset': -1}, chapters=self.chapters, renames={'Alicia': 'Ali'},
                    **options)
        for step in parse(scene):
            book.step(step)
        book.finish()
        return project, book

    def test_references_read_the_books_quotations_and_narration(self):
        from novel_scenes import resolve
        self.assertEqual(resolve('@5.3', self.chapters, {}), 'Hello there, old friend.')
        self.assertEqual(resolve('@5.3 q0,1 j="..."', self.chapters, {}), 'Hello there... Old friend.')
        self.assertEqual(resolve('@5.3 q1', self.chapters, {}), 'old friend.')
        self.assertEqual(resolve('@5.2', self.chapters, {'Alicia': 'Ali'}, narration=True), 'The next day, Ali walked over.')
        self.assertEqual(resolve('Well. + @5.4', self.chapters, {}), 'Well. Thanks.')

    def test_thoughts_messages_and_carried_on_sentences(self):
        from novel_scenes import resolve
        self.assertEqual(resolve('@5.5 i', self.chapters, {}), '(Fine. Keep going.)')
        self.assertEqual(resolve('@5.5 i1', self.chapters, {}), '(Keep going.)')
        self.assertEqual(resolve('@5.6 t', self.chapters, {}), "Well... What's new?")
        self.assertEqual(resolve('@5.7', self.chapters, {}), 'Ask your... Um... Brother.')
        self.assertEqual(resolve('@5.7 k', self.chapters, {}), 'Ask your... um... brother.')
        self.assertEqual(resolve('@5.6 t k', self.chapters, {}), "Well... what's new?")

    def test_scenes_follow_the_episode_with_their_staging(self):
        project, book = self.book('title Chapter Five\nbg 1030\nmusic 8207\n> @5.2\nEmily 2: @5.4\nChant: Go!\n'
                                  'Mrs. Lee 1: Hi.\nmusic stop\n',
                                  cast={'Mrs. Lee': {'base': 2400, 'theme': 2}})
        kinds = [node.kind for node in project.nodes]
        self.assertEqual(kinds, ['speakers', 'dialogue', 'title', 'background', 'music', 'dialogue', 'dialogue', 'dialogue',
                                 'dialogue', 'stop_audio', 'end'])
        chain, node = [], project.nodes[0]
        by_id = {n.id: n for n in project.nodes}
        while node.kind != 'end':
            chain.append(node.kind); node = by_id[node.next]
        self.assertEqual(chain, kinds[:-1])
        said = [n for n in project.nodes if n.kind == 'dialogue'][1:]
        self.assertEqual((said[0].character, said[0].text), ('', 'The next day, Ali walked over.'))
        self.assertEqual((said[1].character, said[1].expression, said[1].text), ('char7', 2, 'Thanks.'))
        self.assertEqual((said[2].speaker, said[2].character), ('Chant', ''))
        self.assertEqual(said[3].character, next(c.id for c in project.characters if c.name == 'Mrs. Lee'))
        self.assertEqual([a.id for a in project.assets if a.data is None], [1030, 2400, 2401, 2402, 2403, 2404])

    def test_an_opening_replaces_what_plays_before_the_first_card(self):
        from exp_runtime.creator import Node
        from novel_scenes import Book, parse
        project = self.base()
        project.nodes = [Node('start', 'speakers', params={'player': 'char7', 'narrator': ''}, next='b1'),
                         Node('b1', 'relationship', character='char7', params={'hide': True}, next='p1'),
                         Node('p1', 'background', asset=1030, next='p2'),
                         Node('p2', text='Watch our new show!', next='t1'),
                         Node('t1', 'title', text='The Novel', params={'subtitle': 'Chapter One'}, next='c1'),
                         Node('c1', text='Chapter One begins.', next='end'), Node('end', 'end')]
        chapters = {**self.chapters, 0: ['', 'PROLOGUE', 'Rain fell on the road.', 'A car went by.']}
        book = Book(project, card={'title': 'The Novel', 'asset': -1}, chapters=chapters)
        book.opening(parse('title Prologue\nbg 1079\n> @0.2\n> @0.3\n'))
        book.step(parse('Emily: Later.\n')[0])
        book.finish()
        by_id, chain, node = {n.id: n for n in project.nodes}, [], project.nodes[0]
        while node.kind != 'end':
            chain.append((node.kind, node.params.get('subtitle', '') if node.kind == 'title' else node.text or ''))
            node = by_id[node.next]
        self.assertEqual(chain, [('speakers', ''), ('relationship', ''), ('title', 'Prologue'), ('background', ''),
                                 ('dialogue', 'Rain fell on the road.'), ('dialogue', 'A car went by.'),
                                 ('title', 'Chapter One'), ('dialogue', 'Chapter One begins.'), ('dialogue', 'Later.')])
        self.assertEqual([n.kind for n in project.nodes][:7], [k for k, _ in chain[:7]])     # (listed in story order)
        self.assertNotIn('p2', by_id)
        self.assertEqual(len({n.id for n in project.nodes}), len(project.nodes))

    def test_the_episode_is_filed_like_the_one_it_replaces(self):
        from exp_runtime.authored import RESOURCE
        from exp_runtime.content import authored_fields
        from exp_runtime.creator import compile_project
        from exp_runtime.exp import ExpArchive
        from novel_scenes import episode_bytes
        project, _book = self.book('> @5.2\n')
        made, plain = ExpArchive(episode_bytes(project)), ExpArchive(compile_project(project))
        self.assertIn(RESOURCE, plain.entries)
        self.assertNotIn(RESOURCE, made.entries)
        self.assertEqual(authored_fields(made, {}), {})
        self.assertEqual(sorted(made.entries), sorted(r for r in plain.entries if r != RESOURCE))
        self.assertEqual(made.read(1), plain.read(1))

    def test_the_books_corrections_travel_in_the_episode(self):
        # (owner, 2026-12-17: BOOK.json's "corrections", {text as written: corrected}, as the episode's own Story Corrections)
        from exp_runtime.creator.features import correct_texts
        from exp_runtime.episode_corrections import RESOURCE, episode_corrections
        from exp_runtime.exp import ExpArchive
        from novel_scenes import episode_bytes
        project, _book = self.book('> Ali walkd over.\n')
        self.assertEqual(correct_texts(project, {'Ali walkd over.': 'Ali walked over.'}), set())
        made = ExpArchive(episode_bytes(project))
        self.assertIn(RESOURCE, made.entries)
        self.assertEqual(len(episode_corrections(made)), 1)

    def test_a_cast_member_can_bring_faces_of_their_own(self):
        from novel_scenes import Book, LOOK_BASE
        project = self.base()
        files = [LinearEpisodeTests.png((0, n, 0)) for n in range(5)]
        Book(project, card={'title': 'The Novel'}, chapters=self.chapters,
             looks={'Emily pink': {'character': 'Emily', 'files': [LinearEpisodeTests.png((9, n, 9)) for n in range(5)]}},
             cast={'Mara': {'files': files}, 'Mrs. Lee': {'base': 2400}})
        mara = next(c for c in project.characters if c.name == 'Mara')
        self.assertEqual(mara.portrait, LOOK_BASE + 5)              # (after the looks)
        self.assertEqual(mara.expressions, list(range(LOOK_BASE + 5, LOOK_BASE + 10)))
        self.assertEqual([a.data for a in project.assets if a.id in mara.expressions], files)

    def test_hidden_badges_stay_hidden_for_added_characters(self):
        from linear_episode import hide_badges
        from novel_scenes import Book
        project = self.base()
        start = project.nodes[0]
        (badge,) = hide_badges(['char7'])
        badge.next, start.next = start.next, badge.id
        project.nodes.insert(1, badge)
        Book(project, card={'title': 'The Novel'}, chapters=self.chapters, cast={'Mrs. Lee': {'base': 2400}}).finish()
        hidden = [n.character for n in project.nodes if n.kind == 'relationship' and n.params['hide']]
        self.assertEqual(sorted(hidden), ['cast1', 'char7'])
        plain = self.base()
        Book(plain, card={'title': 'The Novel'}, chapters=self.chapters, cast={'Mrs. Lee': {'base': 2400}}).finish()
        self.assertFalse([n for n in plain.nodes if n.kind == 'relationship'])     # (an episode that shows its badges)

    def test_a_look_swaps_a_characters_art_and_back(self):
        from novel_scenes import LOOK_BASE
        files = [LinearEpisodeTests.png((200, n, 0)) for n in range(5)]
        project, book = self.book('look Emily pink\nEmily: Hi.\nlook Emily\n',
                                  looks={'Emily pink': {'character': 'Emily', 'files': files}})
        art = [n.asset for n in project.nodes if n.kind == 'character_art']
        self.assertEqual(art, [LOOK_BASE, 26020])
        self.assertEqual([a.data for a in project.assets if LOOK_BASE <= a.id < LOOK_BASE + 5], files)

    def test_mistakes_name_their_line(self):
        from novel_scenes import SceneError, parse
        with self.assertRaisesRegex(SceneError, 'ch05:2'):
            parse('bg 1030\nbg pool\n', 'ch05')
        with self.assertRaisesRegex(SceneError, 'no look'):
            self.book('look Emily gold\n')
        with self.assertRaisesRegex(SceneError, 'no paragraph'):
            self.book('Emily: @5.40\n')

    def test_the_whole_book_plays(self):
        from exp_runtime.creator import compile_project
        from linear_episode import trace
        project, _ = self.book('title Chapter Five\nbg 1030\n> @5.2\nEmily 2: @5.4\n')
        shown = [(x['kind'], x.get('speaker'), x.get('text'), x.get('subtitle')) for x in trace(compile_project(project))]
        self.assertEqual(shown, [('line', '', 'Chapter Four ends.', None), ('title', None, 'The Novel', 'Chapter Five'),
                                 ('line', '', 'The next day, Ali walked over.', None), ('line', 'Emily', 'Thanks.', None)])
