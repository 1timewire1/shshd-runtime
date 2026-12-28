"""SHS-specific yields; common KiWi host services live in engine.py."""
from copy import deepcopy

from ..loading import LoadingScreen, loading_waits
from ..vm import VMError
from .football import read_football
from ..shs11_games import MemoryGame, grid_memory
from .word_grid import read_grid
from .survey import confirmation as survey_confirmation, is_survey, script_response


def named_dialogue_refs(request):
    """Service 15 ignores a negative prefix and all words after its two texts."""
    args = request.args
    offset = 1 if args and args[0] < 0 else 0
    if len(args) < offset + 2:
        raise VMError(f'yield 15 at pc {request.pc}: needs at least {offset + 2} arguments')
    return args[offset:offset + 2]


def dispatch(self, vm, *, resource_exists=None):
    from ..engine import EngineAction
    request = vm.pending
    y, args = request.yield_id, request.args

    def need(count):
        if len(args) != count:
            raise VMError(f'yield {y} at pc {request.pc}: expected {count} arguments, got {len(args)}')

    def at_least(count):
        if len(args) < count:
            raise VMError(f'yield {y} at pc {request.pc}: needs at least {count} arguments')

    def complete(action_name, result=0, **details):
        vm.resume(result)
        return EngineAction(action_name, request, True, dict(result=result, **details))

    if y == 9:
        response = script_response(vm, self.read_text) if is_survey(args) else None
        if response is not None:
            # Hold the submission through the local receipt. Acknowledgement
            # follows the verified not-uploaded branch, without poll results.
            self.message_panel = survey_confirmation()
            return EngineAction('survey_confirmation', request, False, dict(response_pc=response.pc))
        # SHSScript::syscall case 9 (HD): builds the poll URL, hides the dialogue layers and starts
        # GameModel::setDownloading (the "Loading / Please wait..." bar), and the script waits for the download.
        # The poll server is gone, so the request fails and `finishPollDownload(false)` returns 0 to the script
        # (nothing written to its stack); Session.tick completes it after POLL_WAIT_MS. 165 of the 195 HD
        # episodes call it once.
        return EngineAction('download_poll', request, False, dict(elapsed_ms=0))
    if y in (14, 21):
        # Android table entries 0009fedc/0009fef8 -> 000a00f8; SHS iOS
        # entries 0006de74/0006de90 -> 00071abc. Both complete with R=0
        # and pop the supplied frame without changing panel or game state.
        return complete('native_noop')
    if y == 15 and self.hd_version is None:
        # (HD's own case 0xf, shared with 0x4c, stays in engine.py.)
        # Android 000a1bd4 and SHS iOS 0006f8d8 both select mode 3 and
        # skip a negative first word before reading speaker/body strings.
        # The prefix does not add parentheses or emphasis as service 13 does.
        speaker, text = (self.read_text(vm, ref) for ref in named_dialogue_refs(request))
        return EngineAction('dialogue', request, False,
                            self.present_dialogue(-1, 0, text, 0, speaker=speaker))
    if y == 91:
        self.loading = LoadingScreen(loading_waits(vm, request), self.loading.elapsed_ms if self.loading else 0)
        details = {}
        if not self.loading.blocking:
            # Compact calls retain their count in bytecode. Register-count
            # calls lose it on completion; keep nonlegacy counts for saves.
            if vm.instruction_at(request.pc).opcode == 0x1e and len(args) != 1:
                details['argument_count'] = len(args)
            vm.resume(0)  # The call completes, but host +0x118 still gates execution.
        return EngineAction('loading', request, False, details)
    if y == 70:
        at_least(1)
        selector = args[0]
        from ..engine import NR_ARENA_QUERY
        if selector == NR_ARENA_QUERY:
            # shshd-runtime: whether New Rules' minigame arena plays here (its library attached and the player's
            # switch on); native players and upstream answer 0, and the story takes its other way.
            available = getattr(self, 'nr_arena_enabled', False) and vm.linked is not None
            return complete('query_build', int(available), selector=selector)
        from ..x360_games import X360_MINIGAMES_QUERY
        from ..x360_services import X360_BATTLE_QUERY
        if selector in (X360_MINIGAMES_QUERY, X360_BATTLE_QUERY):
            # shshd-runtime: whether the X360 translations' real minigames play here (the same switch); others take
            # the timed choice the story carries.
            return complete('query_build', int(getattr(self, 'nr_arena_enabled', False)), selector=selector)
        from ..shs11_services import SHS11_MINIGAMES_QUERY
        if selector == SHS11_MINIGAMES_QUERY:
            # shshd-runtime: whether SHS '11's real minigames play here (the same switch); others take what the
            # smartphone has at that spot.
            return complete('query_build', int(getattr(self, 'nr_arena_enabled', False)), selector=selector)
        from ..brew_services import BREW_MINIGAMES_QUERY
        if selector == BREW_MINIGAMES_QUERY:
            # shshd-runtime: whether the BREW games' catch game plays here (the same switch); others take timed word choices.
            return complete('query_build', int(getattr(self, 'nr_arena_enabled', False)), selector=selector)
        from ..hss_services import CAST_COUPLES_QUERY, DATE_SALVAGE_QUERY, HSS_BUBBLES_QUERY
        if selector == HSS_BUBBLES_QUERY:
            # shshd-runtime: whether High School Story's bubble game plays here (the same switch); others skip its rounds.
            return complete('query_build', int(getattr(self, 'nr_arena_enabled', False)), selector=selector)
        if selector == CAST_COUPLES_QUERY:
            # shshd-runtime: whether High School Story's cast couples date (the Cast Couples switch); others 0.
            return complete('query_build', int(getattr(self, 'cast_couples_enabled', False)), selector=selector)
        if selector == DATE_SALVAGE_QUERY:
            # shshd-runtime: whether a failed High School Story date night may be salvaged (the Date Salvage switch).
            return complete('query_build', int(getattr(self, 'date_salvage_enabled', False)), selector=selector)
        from ..cutscene import CUTSCENE_QUERY
        if selector == CUTSCENE_QUERY:
            # shshd-runtime: whether storyboard cutscenes play here (a player that draws them); others go straight on.
            return complete('query_build', int(getattr(self, 'cutscenes_enabled', False)), selector=selector)
        if self.hd_version is not None:
            # SHSScript::syscall case 0x46 (HD): 2 -> 2, 3 -> 6, 6 -> the app version (CFBundleVersion) in host
            # string slot 0, 9 -> 1, 10 -> 2 when the in-app store is available, else 1 (answered as available:
            # the photographed device's "The End" took that branch). Everything else, 11 included, is 0.
            if selector == 6:
                self.dynamic_strings[0] = self.hd_version
            result = {2: 2, 3: 6, 6: 0x7ff5, 9: 1, 10: 2}.get(selector, 0)
            return complete('query_build', result, selector=selector)
        if selector == 11:
            # 0009fe3c compares the current episode object with the native
            # weekly-episode slot. Local imports do not establish that identity.
            return EngineAction('unhandled_yield', request, False, dict(
                selector=selector, reason='Service 70 selector 11 needs native weekly-episode state'))
        # Android 1.0.9 constants; all other selectors explicitly return 0.
        # Selector 6 returns the existing dynamic slot, without writing it.
        result = {2: 2, 3: 6, 6: 0x7ff5, 9: 1}.get(selector, 0)
        return complete('query_build', result, selector=selector)
    if y == 94:
        need(22)
        try:
            game = read_football(vm, args, lambda ref: self.read_text(vm, ref))
            game.validate()
        except VMError:
            raise
        except ValueError as error:                 # (named by its service, as every other: audit VM-09)
            raise VMError(f'yield 94 at pc {request.pc}: {error}') from error
        self.football = game
        return EngineAction('football', request, False)
    if y == 95:
        need(1)
        result = self.football_scores[0 if args[0] == 1 else 1]
        if result is None:
            raise VMError('Read of uninitialized football score')
        return complete('get_football_score', result)
    if y == 96:
        need(20)
        try:
            game = read_grid(vm, args, lambda ref: self.read_text(vm, ref),
                             lambda ref: self.resolve_text(vm, ref),
                             tutorials_seen=self.grid_tutorials_seen)
        except VMError:
            raise
        except ValueError as error:
            raise VMError(f'yield 96 at pc {request.pc}: {error}') from error
        # Construct transactionally: invalid content leaves the frame and
        # engine random stream available for inspection and a saved stop.
        random = deepcopy(self.random)
        base, variant = args[5], args[4]
        background = base + variant if base >= 0 and variant in (1, 2) else base
        if resource_exists and not resource_exists(background):
            background = base
        details = dict(background_id=background, left_character=args[6], left_expression=args[7],
                       right_character=args[8], right_expression=args[9])
        # shshd-runtime: the "Use '11's Memory for Word Grid" switch.
        memory = grid_memory(game, random) if getattr(self, 'grids_as_memory', False) else None
        if memory is not None:
            if self.shs11_tutorial_due('shs11_tutorial_seen', MemoryGame.KIND):
                memory = MemoryGame.opened(memory.rounds, memory.total_ms // 1000, memory.target, tutorial=True)
                memory.grid = True
            self.shs11_memory, self.random = memory, random
            return EngineAction('shs11_memory', request, False, details)
        random = deepcopy(self.random)
        try:
            game.initialize(random)
        except VMError:
            raise
        except ValueError as error:
            raise VMError(f'yield 96 at pc {request.pc}: {error}') from error
        self.word_grid, self.random = game, random
        self.grid_tutorials_seen |= bool(game.tutorials)
        return EngineAction('word_grid', request, False, details)
    return None
