"""Cross-game links (ROADMAP 3.67; owner, 2026-12-09; reference/CROSS_GAME_LINKS_REVIEW.md): the store links in a
story or on Faceplace's wall that plug a game this runtime plays, so "Yes" can open it here instead of the store.

Each link is matched by its App Store (or iBooks) id; a link from a named episode can start a named episode of the
other game (What Happened To Colt's two halves, the novel), else the game opens at its main menu. Links to games this
runtime does not play (Madden, The Sims 3, Need for Speed, Ghost Harvest, How to Be a Star) keep their store page.
"""
import re

# (store id, source episode or None for any, target game key, target episodes in order of preference)
LINKS = (
    ('631658837', None, 'shs/hss', ()),                                                 # L1/L2 High School Story
    ('404195897', 'What_Happened_To_Colt_1.exp', 'cod', ('What_Happened_To_Colt_Part_2.exp',)),     # L3
    ('404195897', None, 'cod', ()),                                                     # L7 Faceplace's CoD posts
    ('338277745', 'What_Happened_To_Colt_Part_2.exp', 'shs', ('What_Happened_To_Colt_1.exp',)),     # L4
    ('338277745', None, 'shs', ()),
    ('514075411', None, 'shs', ('Surviving_High_School_The_Novel_Complete.exp', 'Surviving_High_School_The_Novel_Extended.exp',
                                    '13_3_Novel.exp')),  # L5 the novel (Complete: 2026-12-12)
    ('373416293', None, 'cod/chc', ()),                 # L11 Pogo Games: Claire Hart Classic (owner, 2026-12-09)
)

STORE_ID = re.compile(r'(?:itunes|apps)\.apple\.com/.*?\bid(\d+)', re.I)


# An address a browser opens, with a host and no control characters. An App Store link (itms://) becomes its web page.
WEB_PAGE = re.compile(r'https?://[^\s/\\][^\x00-\x1f\x7f]*', re.I)
ITUNES = re.compile(r'itms(-apps)?://itunes\.apple\.com/', re.I)
STORE_SCHEME = re.compile(r'itms(-apps)?://', re.I)


def web_page(link):
    """The web address a story's `link` opens, or '' for anything else. A story's links come from whoever wrote it, and the
    system's opener takes far more than web pages: on Windows a program's or a network folder's path runs or opens it.
    Every link goes through here before it reaches the system."""
    page = (link or '').strip()
    if STORE_SCHEME.match(page):
        page = STORE_SCHEME.sub('https://', ITUNES.sub('https://apps.apple.com/', page, count=1), count=1)
    return page if WEB_PAGE.fullmatch(page) else ''


def store_id(link):
    """The App Store / iBooks id in `link`, or None."""
    match = STORE_ID.search(link or '')
    return match.group(1) if match else None


def target(link, source=None):
    """(game key, episode names to try) a link opens in this runtime, from episode `source` (its file name), or None for
    a link to a game it does not play."""
    found = store_id(link)
    if found is None:
        return None
    for number, origin, key, episodes in LINKS:
        if number == found and origin in (None, source):
            return key, episodes
    return None
