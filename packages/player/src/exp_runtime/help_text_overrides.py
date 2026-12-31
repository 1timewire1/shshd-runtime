"""Optional replacement text for the HD pause menu's Help & About pages (`desktop_pause_hd.py`).

The app's own copy for 'airing' and 'demand' describes a service this runtime doesn't offer (paid weekly
episodes, EA's own purchase and restore flow), and 'about' credits EA's own original release rather than this
project. This player's own addition, with no native equivalent to preserve 1:1 against -- a page not listed
here still shows the app's own original string-bank text untouched (see `HdPauseMenu.text_lines()`).

Each entry is `(title, body)`. A bare URL, or `[label](url)` (shown as the label), is a tappable link
(`desktop_pause_hd.link_words`). `body` may still use the native app's own `~276~` version token, substituted the
same way as the original text; write a literal `™` where the native text uses its own trademark control byte,
since that substitution only applies to the original string bank's own encoding.
"""

# shshd-runtime: the About pages' own blocks (this project's notice, links and thanks), shared with the add-on games' About
# pages, which take their parent game's (owner, 2026-12-17; `addon_about`).
NOTICE = 'This is an unofficial fan preservation project, not affiliated with or endorsed by Electronic Arts or Centerscore Inc.'
# An add-on game made by someone else as well names them in its About page's notice (owner, 2026-12-17: High School Story)
NOTICE_MAKERS = {'hss': 'Pixelberry Studios'}
LINKS = '[shshd-runtime](https://github.com/1timewire1/shshd-runtime) by 1timewire1\nBased on the original [exp-runtime](https://github.com/joshrmcdaniel/exp-runtime) by Josh Mcdaniel'
NOTICES = 'Open-source components and their licences are listed in THIRD_PARTY_NOTICES.txt, which comes with the app.'
SHS_THANKS = "Special thanks to Alejandro for preserving Surviving High School HD, zazatree for their code contributions, andymenard for the Android groundwork we built on, jtenzer for [Tardy Slip](https://github.com/jtenzer/Tardy-Slip), the BREW games' player our BREW translations are checked against, the [Surviving High School Wiki](https://shs.fandom.com) and its editors for their episode lists and descriptions, and the [Surviving High School Community Discord](https://discord.gg/reJT83aAeD) in general for keeping the game alive! This project wouldn't have been possible without their contributions."
COD_THANKS = "Special thanks to zazatree for their code contributions, andymenard for the Android groundwork we built on, and the [Cause of Death Discord](https://discord.gg/NdCru4Vz3q) (especially racheletc) for keeping the game preserved & alive! This project wouldn't have been possible without their contributions."

# Cause of Death's (desktop_cod_pause.CodPauseMenu): the same pages adapted to CoD's library and airdate research
# (docs/COD_RELEASE_DATES.md) and the owner's About page (CoD's credits with this project's). CoD's own version token is
# ~259~ (SHS HD's ~276~); both are substituted.
COD_HELP_TEXT_OVERRIDES = {
    'airing': ('Now Airing', """Use the 'Now Airing' option to sort episodes by their airdate from earliest to latest in an easy-to-navigate list view.

Every chapter was originally released twice: first On Demand, then for free in Now Airing a week or more later. Episodes are listed by their first release, when each chapter first became playable.

Most release dates are exact, taken from the official Cause of Death Facebook page, which announced each release as it happened. The few it never announced are approximated from the weekly release schedule, the Cause of Death Wiki or the App Store listing, and may not be completely accurate."""),
    'demand': ('Episodes On Demand', """Episodes On Demand

Browse every episode in your library, grouped by volume or pack, in an easy-to-navigate classic list view, sorted by the original categories.

Airdates are approximate in a few cases. See the 'Now Airing' section for more info.

Play My Episodes

'Play/Resume' opens the tile grid selector instead, grouped the same way, with a preview thumbnail for each episode. Either screen works the same way: {tap} an episode to start or continue it."""),
    'about': ('About', """By purchasing and/or using this application, you agree to the terms of the End User License Agreement and EA's Privacy Policy and Terms of Service.

Cause of Death © 2011-2014 Electronic Arts Inc.

""" + NOTICE + """

""" + LINKS + """

""" + COD_THANKS + """

MUSIC
Chromosone Why,  No Hanging Fruit and Euphoric Neurosis  
Written by  Paul Haslinger

Covert Covenant 
Written by  Trevor Morris


Under the Radar
Written by  Rupert Gregson-Williams

Absorption Shock 
Written by  James Hannigan

Jawbreakin 
Written by  Zach Sciacca

Evil Eye
Written by  Jason Graves

Unlucky 13 
Written by  Brad Derrick


Version: ~259~
Upstream EXP Runtime: ~upstream~

Join the Cause of Death Discord: https://discord.gg/NdCru4Vz3q

""" + NOTICES + """"""),
}

HELP_TEXT_OVERRIDES = {
    'airing': ('Now Airing', """Use the 'Now Airing' option to sort episodes by their airdate from earliest to latest in an easy-to-navigate list view.

Release dates are approximated using these sources in order of priority: @SHSTeam on X (Twitter) > Wikia Episode List > GameFAQs Walkthrough. Some may not be completely accurate.

At the bottom of the 'Now Airing' list are the Homecoming Princesses episode's vote packages, and season bundles that have all individual episodes accounted for."""),
    'demand': ('Episodes On Demand', """Episodes On Demand

Browse every episode in your library, grouped by season or pack, in an easy-to-navigate classic list view, sorted by the original categories.

Airdates are approximate, not exact. See the 'Now Airing' section for more info.

An episode marked 'SD' comes from the Standard (non-HD) release. Its art is automatically upgraded using matching higher-resolution art from the HD release of the same story wherever a match exists; the 'SD' tag only remains when some of its pictures couldn't be upgraded this way.

Play My Episodes

'Play/Resume' opens the HD exclusive tile grid selector instead, grouped the same way, with a preview thumbnail for each episode. Either screen works the same way: {tap} an episode to start or continue it."""),
    'about': ('About', """Surviving High School © 2011-2014 Electronic Arts Inc. All Rights Reserved. Electronic Arts, EA and the EA logo are trademarks or registered trademarks of Electronic Arts Inc. in the United States and/or other countries. EA™ is an Electronic Arts™ brand.

""" + NOTICE + """

""" + LINKS + """

""" + SHS_THANKS + """

Credits:
Andrew Shvarts
Bryce Gunkel
Darren Yamaguchi
Henry Shao
Jeremy Biddle
John Cloud
Kara Loo
Late Kan
Max Doty
Monte Lin
Oliver Miao
Phil Ponsaran
Phuong Vo
Rob James
Scott Dods
Winston She

Music Composed by David Lodge

Abhirup Bose
Adam Sussman
Alla Shanker Srinivas
Ankit Kumar
Audrea Topps-Harjo
Autumn Brown
Barry Cottle
Ben Liu
Bernard Kim
Christine Woertink
Dhruv Thukral
Farshid Almassizadeh
Fiona Stevenson
Gary James
Han Hu
Jaime Grieves
Jason Rothman
Jean-Christophe Bornaghi
Jessica Huang
Jimmy Liu
John Krause
Jonathan Correa
Justin Kubiak
Kirsty Sclanders
Leo Deza
Lesley Eastup
Madhava Golkonda
Mel Wallace
Neeraj Mathrani
Nick Rish
Nigel Collinson
Nicolas Stephens
Oliver Winder
Patrick Gunn
Patrick Yin
Rahul Bole
Robert Griffis
Steven Stamstad
Surendar Modugu
Travis Boatman
Wai Mui
Won Sang Jo

Version: ~276~
Upstream EXP Runtime: ~upstream~

Join the Surviving High School Discord: https://discord.gg/reJT83aAeD

""" + NOTICES + """"""),
}


# shshd-runtime: the Help of an add-on game (ADDON_HELP_PLAN.md B; owner, 2026-12-17). Its own pages ride in its add-on
# (addon_help.HELP); this player's page follows them, and a game whose add-on has none shows this page and a short About
# ('about', with ~game~ for its title). Bodies take the input token (addon_help.fill).
ADDON_GAME_HELP = {
    'player': ('In This Player', """~game~ plays here in SHSHD Runtime, an independent player that brings it to today's phones, tablets and computers. Its stories are translated from the original, and anything the original did with a phone's keys is done here as on the rest of the app.

Reading
{Tap the screen|Click|Press A} to show a line at once, and again to continue.

Choices
{Tap an option to choose it|Click an option to choose it|Highlight an option with the D-pad and press A to choose it}. Timed choices must be made before the timer runs out.

Mini-games
Where the original asked for its keys, {tap|click|press A} instead: on the game's pieces, or anywhere on the screen to do what its OK key did. Options can ask before each mini-game whether to play it or skip it (Ask to Skip Mini-Games).

Pausing and saving
{Pause} to pause the game. Your progress is saved as you play, and the pause menu can also Save Progress and Load Progress. Turn on Allow Skip Ahead in Options to skip ahead to the next choice or mini-game, and Allow Undo to go back to an earlier one.

Other devices
Options' Data Management can send your progress to another of your devices on the same network (Sync Devices)."""),
    # (a game not from a phone, its Help record's `phone_original` false: made in the Creator, or User Test; what the page says
    # about a phone original left out)
    'made_player': ('In This Player', """~game~ plays here in SHSHD Runtime, an independent player for today's phones, tablets and computers.

Reading
{Tap the screen|Click|Press A} to show a line at once, and again to continue.

Choices
{Tap an option to choose it|Click an option to choose it|Highlight an option with the D-pad and press A to choose it}. Timed choices must be made before the timer runs out.

Mini-games
Options can ask before each mini-game whether to play it or skip it (Ask to Skip Mini-Games).

Pausing and saving
{Pause} to pause the game. Your progress is saved as you play, and the pause menu can also Save Progress and Load Progress. Turn on Allow Skip Ahead in Options to skip ahead to the next choice or mini-game, and Allow Undo to go back to an earlier one.

Other devices
Options' Data Management can send your progress to another of your devices on the same network (Sync Devices)."""),
    'about': ('About', """~game~'s stories are translated from the original game, which you supply. The original's own Help comes with this game's add-on, so update the add-on to see it."""),
}


# shshd-runtime: Surviving High School's and Cause of Death's own "In This Player" page, before About (owner, 2026-12-29: the
# wording is theirs to approve). `~names~`: only Surviving High School's own episodes share a name the player types.
PLAYER_PAGE = ('In This Player', """You're playing ~game~ in SHSHD Runtime, a fan-made player. These are the things it adds to the original. The switches are all in Options, and a few of them are only in the main menu's.

Finding an episode
{Tap the magnifier|Click the magnifier, or press F,|Press Back, View or Share} in an episode list to search by title. In Episodes On Demand, the sort button lists episodes by title, by Reading Order, by what you played last and more. {Tap the star beside an episode|Click the star beside an episode|Press Left on an episode, then A,} to make it a favorite. Restore lists the episodes you don't have yet.

Easier reading
Options' Display page has Text Size for the story, Menu Text Size for the menus, and Dark Mode. Autoplay Dialogue, on the Reading page, moves the story along by itself.

Skipping ahead and going back
On Options' Reading page, Allow Skip Ahead adds a Skip Ahead row to the pause menu, which takes you to the next choice or mini-game. Allow Undo adds one that takes you back to the last. History, also in the pause menu, shows the lines you just read.

Help with choices and games
Options' Play Aids page can mark the good and bad answers in many choices and show the answer to most typed puzzles (Choice & Answer Hints), turn off the timer on choices (Disable Choice Timer), and offer to skip each mini-game (Ask to Skip Mini-Games).

When an episode ends
Up Next offers the episode that follows, and nothing starts until you pick it. My Stats, on the Marks page of the main menu's Options, shows how much you've finished.

Saving
Your place is saved every minute and whenever you leave. Save Progress, in the pause menu, keeps one more save of your own for each episode, and Load Progress goes back to it.

Backups and other devices
In the main menu, Options' Data Management has Sync Devices, which sends your progress to another device on the same network, and, under Progress, Back Up Progress.~names~ On a phone or tablet, removing the app removes its backups too, so use Save a Copy after a backup to keep one somewhere else.

If something goes wrong
Report a Problem, in the pause menu and in Help & About, sends us a picture of the screen, your place in the story, your device's model and system, and the app's settings and log. You can add a note, and nothing is sent until you press Send.""")
PLAYER_NAMES = " Edit Names, under Progress, changes a name you've typed without replaying the episode that asked for it."
PLAYER_GAMES = {'shs': ('Surviving High School', PLAYER_NAMES), 'cod': ('Cause of Death', '')}


def player_page(base):
    """(title, body) of SHS's or CoD's "In This Player" page, its input tokens still in (addon_help.fill)."""
    title, body = PLAYER_PAGE
    game, names = PLAYER_GAMES[base]
    return title, body.replace('~game~', game).replace('~names~', names)


# shshd-runtime: the input's words in the apps' own Controls pages (owner, 2026-12-17; ADDON_HELP_PLAN.md decision 2).
# Each touch phrase of SHS HD's and Cause of Death's own text (their string banks, 137) is shown in the input token's
# three forms (addon_help.fill: touch screen, mouse, controller); the rest of the page is the app's own, as it was.
CONTROLS_WORDS = (
    ('Touch the screen to fast forward', '{Touch the screen|Click|Press A} to fast forward'),
    ('Touch the screen again', '{Touch the screen|Click|Press A} again'),
    ('Touch the appropriate menu option', '{Touch the appropriate menu option|Click the appropriate menu option|Highlight the '
                                          'appropriate menu option with the D-pad and press A}'),
    ('Touch the desired menu option to select it',
     '{Touch the desired menu option|Click the desired menu option|Highlight the desired menu option and press A} to select it'),
    ('touch your desired portrait and then touch the confirmation checkmark',
     '{touch your desired portrait and then touch the confirmation checkmark|click your desired portrait and then click the '
     'confirmation checkmark|bring your desired portrait to the front with the D-pad and press A}'),
    ('Touch the gear icon in the lower left corner of the screen',
     '{Touch the gear icon in the lower left corner of the screen|Press Escape, or click the gear icon in the lower left '
     'corner of the screen,|Press Start}'),
    ('dragging your finger across the appropriate letters in the grid',
     '{dragging your finger across the appropriate letters in the grid|dragging across the appropriate letters in the '
     'grid|holding A on the first letter and moving across the rest with the D-pad (Options\' Controller page has another '
     'way)}'),
    ('Select icons by touching them',
     'Select icons by {touching them|clicking them|pressing the button in their place on the field: the face buttons for the '
     'middle of each edge, the bumpers and triggers for the corners, the right stick for the center}'),
)


def controls_text(body):
    """An app's own Controls page (its bank text) with CONTROLS_WORDS' tokens in place of its touch phrases."""
    for phrase, token in CONTROLS_WORDS:
        body = body.replace(phrase, token)
    return body


def addon_about(body, base='shs', game=None):
    """An add-on game's About page (`body`, its original's About without a version) with this project's blocks where SHS's
    and CoD's own About pages have them (owner, 2026-12-17): the notice, the links and the parent game's thanks (`base`:
    'shs' or 'cod') after its first paragraph, or in place of a paragraph `~ours~`; this player's version, the upstream
    runtime's and the licence line at the end. `~version~` and `~upstream~` are filled by the pause menu. `game`: the
    add-on game's key, whose maker (NOTICE_MAKERS) the notice names too."""
    paragraphs = body.strip('\n').split('\n\n')
    thanks = COD_THANKS if base == 'cod' else SHS_THANKS
    notice = NOTICE
    if game in NOTICE_MAKERS:
        notice = NOTICE.replace('Electronic Arts or Centerscore Inc.', f'Electronic Arts, Centerscore Inc. or {NOTICE_MAKERS[game]}.')
    at = paragraphs.index('~ours~') if '~ours~' in paragraphs else 1     # (a page may place them: a line `~ours~`)
    paragraphs[at:at + (paragraphs[at:at + 1] == ['~ours~'])] = [notice, LINKS, thanks]
    paragraphs += ['Version: ~version~\nUpstream EXP Runtime: ~upstream~', NOTICES]
    return '\n\n'.join(paragraphs)
