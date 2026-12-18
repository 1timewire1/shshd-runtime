"""shshd-runtime: the Help pages a maker starts from (ADDON_HELP_PLAN.md stage 6; owner, 2026-12-17: the add-on window
offers them as drafts to edit).

They are this project's own wording, in the Help record's input token (addon_help): `{tap}` reads "tap", "click" or
"press A" by the input in use, and `~game~` is the add-on game's title. A page titled About gets this player's notice,
links and versions after it (help_text_overrides.addon_about), so the draft only asks for the maker's own credits.
"""

HOW_TO_PLAY = (
    "~game~ is a story you play through.\n\n"
    "{Tap the screen|Click|Press A} to move the story along. When a choice comes up, {pick} the answer you want. Some choices are "
    "timed: a timer shows how long you have, and when it runs out an answer is picked for you.\n\n"
    "What you choose changes what happens next, so think it over.\n\n"
    "Your progress is saved as you play, so you can stop at any time and pick up where you left off.")

ROUNDS = (
    "In a hidden-object round, the list shows what to find. {Tap an object to find it|Click an object to find it|Move "
    "the cursor onto an object with the D-pad or a stick and press A to find it}.\n\n"
    "{Pinch to zoom in and drag to move around the scene|Zoom in with the mouse wheel and drag to move around the scene|"
    "Move the cursor to an edge, or use the shoulder buttons, to move around the scene, and hold the right trigger to zoom "
    "in (the left zooms out)}; arrows at the edges show "
    "there's more to see.")

HINT = ("\n\nStuck? The Hint shows where one of the listed objects is. It recharges after a short wait.{|| Press Y for "
        "it.}")

CONTROLS = (
    "Move the story along: {tap the screen|click|press A}.\n\n"
    "Choose an answer: {tap it|click it|highlight it and press A}.\n\n"
    "Type an answer: {type it with the keyboard that appears|type it|type it with the keyboard under the box: move "
    "with the D-pad, press A on each letter, then choose Done}.\n\n"
    "Pause the game: {pause}.")

ABOUT = ("~game~ by (your name).\n\n"
         "(Who made what, and your thanks.)")


def starter_pages(game, rounds=False, hint=False):
    """The draft pages, [{title, body}], for an add-on of `game` ('cod', 'shs'); a Rounds page when it has rounds."""
    pages = [{'title': 'How to Play', 'body': HOW_TO_PLAY}]
    if rounds:
        pages.append({'title': 'Rounds', 'body': ROUNDS + (HINT if hint else '')})
    pages.append({'title': 'Controls', 'body': CONTROLS})
    pages.append({'title': 'About', 'body': ABOUT})
    return pages
