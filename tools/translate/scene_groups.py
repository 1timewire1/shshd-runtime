"""Scene groups for stories too long for one native script (shared by the translators; owner, 2026-12-02).

The Creator compiles each scene group into a script of its own (resources 25002 on), each with the native single-script
limit (0x7000 data words, 32,767 instructions: compiler `finish`), and carries the story's variables between them
(docs/CREATOR.md, "Scenes, translations and existing EXPs"). So a story that doesn't fit one script needn't be split into
two episodes (Secret in the Shadows' halves until v1.2.0): it's cut into scene groups at points its translator names, a
part's or chapter's title card, where the switch's cleared dialogue and expressions go unseen.

`assign` packs the pieces between those points into as few groups as compile, each the longest run of consecutive pieces
that still fits (fewest switches; a longer run never fits when a shorter one doesn't). A story that fits one script is
left as it is: one scene, script 25001.
"""
from exp_runtime.creator.model import ProjectError, ScriptTooLong

FIRST = 25001


def too_long(error):
    """Whether a ProjectError is the single-script limit (any other error is the story's own)."""
    return isinstance(error, ScriptTooLong)


def compiles(project):
    """Whether `project` compiles within the per-script limit; any other error is raised."""
    from exp_runtime.creator import compile_project
    try:
        compile_project(project)
    except ProjectError as error:
        if too_long(error):
            return False
        raise
    return True


def pieces(project, cuts):
    """The project's nodes, in their order, as runs that start at each node whose id is in `cuts` (and at the first)."""
    cuts, runs = set(cuts), []
    for node in project.nodes:
        if not runs or node.id in cuts:
            runs.append([])
        runs[-1].append(node)
    return runs


def _place(runs, groups):
    for number, members in enumerate(groups):
        for index in members:
            for node in runs[index]:
                node.scene = FIRST + number


def assign(project, cuts, fits=compiles):
    """Give `project`'s nodes scene groups, cut only at `cuts` (node ids; translators pass their title cards), so every
    script fits. Returns the number of groups (1: left as one script). Raises ProjectError when a piece alone is too long."""
    runs = pieces(project, cuts)
    _place(runs, [range(len(runs))])
    if fits(project):
        return 1
    singles = [[i] for i in range(len(runs))]
    _place(runs, singles)
    if not fits(project):
        raise ProjectError(f'a piece between the {len(runs) - 1} cut points is too long for one script even alone; '
                           'cut the story at more points')
    groups, start = [], 0
    while start < len(runs):
        end = start + 1                             # (a single piece fits: checked above)
        while end < len(runs):
            _place(runs, groups + [range(start, end + 1)] + singles[end + 1:])
            if not fits(project):
                break
            end += 1
        groups.append(range(start, end))
        start = end
    _place(runs, groups)
    return len(groups)
