"""Source-node stepping and breakpoints using the production VM and services."""
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass
from pathlib import Path
from types import SimpleNamespace

from exp_runtime.exp import ExpArchive
from .compiler import VARIABLE_OWNER, compile_details
from .model import ProjectError
from .playtest import ENDS


# The engine's open mini-games (and cutscene) whose whole state the debugger reports.
MINIGAME_STATES = ('word_game', 'football', 'word_grid', 'x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle',
                   'shs11_memory', 'shs11_reflex', 'brew_catch', 'claire_round', 'cutscene', 'hss_bubbles')


class _Paused(Exception):
    pass


class DebugSession:
    def __init__(self, project, *, start=None, seed=None, library=None, language=None, minigames=True, cutscenes=True,
                 skip_arena=False):
        from exp_runtime.runtime import Session
        from exp_runtime.content import digest
        from exp_runtime.vm import StopKind
        self.project = project
        self.context = None
        self.compilation = compile_details(project, start=start, language=language)
        self.archive = ExpArchive(self.compilation.data)
        programs = self.archive.programs()
        self.resources = SimpleNamespace(library=SimpleNamespace(game_id=project.game, directory=Path('.')),
            identity={'profile': 'creator-debug', 'episode_sha256': digest(self.compilation.data)},
            program=programs.__getitem__, read_asset=self.archive.read, exists=lambda key: key in self.archive.entries or
            any(a.id == key for a in project.assets))
        if library:
            from .preview import preview_resources
            self.context = preview_resources(self.compilation.data, library, project.game)
            self.resources = self.context.__enter__()
        try: self.session = Session(self.resources, ephemeral=True)  # A debug run never writes story-tree files.
        except Exception:
            self.close()
            raise
        # As a player with the translated mini-games and storyboard cutscenes plays it (both on, as the player has them), or
        # without them to test the story's other way; skip_arena is the player's Ask to Skip Mini-Games for New Rules' arena.
        if not all(type(value) is bool for value in (minigames, cutscenes, skip_arena)):
            self.close()
            raise ProjectError('minigames, cutscenes and skip_arena are true or false')
        self.session.nr_arena, self.session.cutscenes, self.session.skip_arena = minigames, cutscenes, skip_arena
        if seed is not None:
            if type(seed) is not int or not 0 <= seed <= 0xffffffff:
                self.close()
                raise ProjectError('Seed must be an unsigned 32-bit integer')
            self.session.engine.random.state = seed
            self.session.engine.random48.state = (seed << 16) | 0x330e
        self.seed = seed
        self.locations = {script: {pc: node for node, pc in entries.items()}
                          for script, entries in self.compilation.locations.items()}
        self.breakpoints = set()
        self.trace = []
        self.visited = set()
        self.overrides = []
        self.paused = False
        self._skip = None
        self._step = True
        self._held = {}         # a story of several scenes: its variables as its script last stopped (`state`)
        original_run = self.session.vm.run
        def run(budget=100000):
            for _ in range(budget):
                position = (self.session.scene, self.session.vm.pc)
                node = self.locations.get(position[0], {}).get(position[1])
                if node and position != self._skip and (self._step or node in self.breakpoints):
                    self._skip = position
                    self.paused = True
                    raise _Paused()
                self._skip = None
                result = original_run(1)
                if node:
                    self.visited.add(node)
                    self.trace.append(node)
                    del self.trace[:-500]
                if result.kind != StopKind.BUDGET: break
            if self.compilation.shared_variables: self._held = self._shared_values()
            return result
        self.session.vm.run = run
        try: self.resume(step=True)
        except Exception:
            self.close()
            raise

    def resume(self, *, step=False, answer=None, provide_answer=False, milliseconds=0):
        self.paused = False
        self._step = step
        try:
            if milliseconds:
                self.session.tick(milliseconds)
            elif provide_answer:
                self.session.answer(answer)
            else:
                self.session.advance()
        except _Paused:
            pass
        return self.state()

    def state(self):
        session = self.session
        pc = session.pending.request.pc if session.pending else session.vm.pc
        entries = self.locations.get(session.scene, {})
        before = [location for location in entries if location <= pc]
        node = entries[max(before)] if before else None
        pending = session.pending
        if not self.compilation.shared_variables:
            values = {name: session.vm.data[address] for name, address in self.compilation.variables.items()}
        elif pending is not None and pending.name in ENDS:
            values = dict(self._held)       # (the end empties the engine's numbers, as the game's does: audit CRE-11)
        else:
            values = self._shared_values()
        return {'node': node, 'scene': session.scene, 'pc': pc, 'variables': values,
                'text_variables': dict(session.engine.strings),
                'action': pending.name if pending else None,
                'details': pending.details if pending else {}, 'trace': list(self.trace),
                'minigames': {name: asdict(value) for name in MINIGAME_STATES
                              if is_dataclass(value := getattr(session.engine, name, None))},
                'stack': list(session.vm.stack), 'result': session.vm.result,
                'pending_arguments': list(session.vm.pending.args) if session.vm.pending else []}

    def _shared_values(self):
        engine = self.session.engine
        return {name: engine.numbers.get(engine.number_key(VARIABLE_OWNER, address), 0)
                for name, address in self.compilation.variables.items()}

    @contextmanager
    def plain(self):
        """The session without the stepping wrapper, for work on copies of it (the skip prompt's outcomes): a copy keeps the
        wrapper's function as it is, which would step this session's VM instead of the copy's."""
        wrapper = self.session.vm.__dict__.pop('run')
        try: yield self.session
        finally: self.session.vm.run = wrapper

    def set_variable(self, name, value):
        if name not in self.compilation.variables or type(value) is not int or not -32768 <= value <= 32767:
            raise ProjectError('Choose an existing numeric variable and signed 16-bit value')
        address = self.compilation.variables[name]
        if self.compilation.shared_variables:
            self.session.engine.numbers[self.session.engine.number_key(VARIABLE_OWNER, address)] = value
        else:
            self.session.vm.write_word(address, value)
        self.overrides.append(dict(variable=name, value=value))

    def close(self):
        if self.context is not None:
            self.context.__exit__(None, None, None)
            self.context = None
