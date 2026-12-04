"""High School Story's in-episode music (reference/Other Games/docs/HSS_HU_PLAN.md H5; decision D15, owner 2026-12-01:
Choices', as its own High School Story books play it). HSS's bgm is each episode's own (Choices' cut, a proper loop: the
owner compared it with the IPA's full song and picked it, 2026-12-03; the IPA's copies play on the title screen and menus,
hss_addon.MUSIC_IPA; first_day only the story's opening's, OPENING, and a first day's scenes'), and a scene whose
place or words call for a mood plays one of the mood tracks Choices' HSS books use most. The HSS add-on carries them
(MUSIC_TRACKS, from the player's Choices mirror: assets/music). An episode staged by hand (hss_staging) picks its tracks
from the whole palette instead (reference/Other Games/docs/HSS_MUSIC.md).

A scene's mood: its place's when its narration names the place (a party is a party), else the first mood its opening
narration names, else the mood its narration and lines name often enough (NARRATED, ENOUGH; MOODS' order breaks a
tie). A scene with none keeps its quest's earlier scene's
track; a quest starts on the episode's own.
"""
import re

MUSIC_BASE = 28400
# The tracks the add-on carries, each at MUSIC_BASE + its place here (only ever added to once shipped): Choices' names.
MUSIC_TRACKS = ('music_hss_firstday', 'music_hss_bgm', 'music_romance_action_fun', 'music_romance_romcom',
                'music_adventure_sad', 'music_romance_tense_action', 'music_romance_comedy_mischief',
                'music_horror_mellow', 'music_romance_electronic_dance_party', 'music_romance_marching',
                'music_holiday_cheery',
                # revision 5 (2026-12-03): HSS's own two at full length from its IPA (`ipa:`, hss_addon.ipa_track; no
                # longer the episodes' own, which are Choices' loops again, but there for a scene that wants the whole
                # song), and the rest of the palette Choices' HSS books play most, for hand staging (reference/Other
                # Games/docs/HSS_MUSIC.md)
                'ipa:background', 'ipa:first_day', 'music_romance_friendly', 'music_romance_thoughtful',
                'music_romance_sentimental', 'music_romance_tense_sad', 'music_romance_drama', 'music_romance_hijinks',
                'music_romance_indie_upbeat', 'music_adventure_exciting', 'music_romance_love_sad',
                'music_romance_upbeat', 'music_romance_cheerful', 'music_romance_wistful', 'music_romance_tense_new',
                'music_romance_tense_electronic', 'music_romance_adventurous', 'music_crime_chill_long',
                'music_crime_sad_long', 'music_romance_tense_brewing',
                # revision 6 (main-story staging, batch 1)
                'music_adventure_chill')
# The episode's own: bgm. first_day sings about the first day (owner, 2026-12-01, after the g54 round: it was every
# main-story episode's own track, as Choices' HSS books play it most), so it is the own track only of the story's opening
# chains (OPENING) and otherwise the `first_day` mood's: a scene about a first day.
OPENING = frozenset({'tutorial', 'prim_0001_julian'})
# mood -> (track, the places that set it, the words that name it). Order: the first that a scene's opening narration
# names wins, and it breaks ties among the rest.
MOODS = {
    'first_day': ('music_hss_firstday', set(), r'\bfirst day\b'),
    'spooky': ('music_horror_mellow', {'haunted', 'cemetery'},
               r'\bghosts?\b|haunted|creepy|spooky|zombies?|vampires?|monsters?\b|eerie|graveyard'),
    'sad': ('music_adventure_sad', set(),
            r'\btears\b|\bcrying\b|\bcries\b|\bsobs?\b|heartbroken|\bsadly\b|miserable|devastated|\bsad\b'),
    'tense': ('music_romance_tense_action', {'police', 'prison', 'courtroom', 'security'},
              r'\bpanic|(?-i:\bchas(e|ing)\b)|\bdanger|alarm\b|trapped|\bescape|emergency|\bthreat|hurry!'),
    'mischief': ('music_romance_comedy_mischief', set(),
                 r'\bprank|\bscheme|sneak(s|ing)? (in|out|into|past)|\bheist\b|mischie|disguise'),
    'romantic': ('music_romance_romcom', {'wedding', 'bridal'},
                 r'\bkiss(es|ed|ing)?\b|\bblush|romantic|hold(s|ing)? hands|\bcrush\b|in love\b|\bflirt'),
    'holiday': ('music_holiday_cheery', {'holiday', 'santa'}, r'christmas|holiday party|\bsanta\b'),
    'party': ('music_romance_electronic_dance_party', {'party', 'dance', 'nightclub'},
              r'\bthe party\b|dance floor|\bdj\b'),
    'sports': ('music_romance_marching', {'field', 'track'},
               r'touchdown|pep rally|football game|marching band|halftime|the big game'),
    'fun': ('music_romance_action_fun', {'fair', 'arcade', 'skate_park', 'boardwalk'},
            r'roller coaster|carnival|ferris wheel'),
}
SETTING_LINES = 2          # (as hss_backgrounds: a scene's opening narration lines)
# Further in: a mood's words in narration count NARRATED, in the lines (talk: a play's rehearsal says "kiss") 1; a scene
# takes the mood at ENOUGH.
NARRATED, ENOUGH = 2, 3
_MOOD_RE = {mood: re.compile(words, re.I) for mood, (_, _, words) in MOODS.items()}


def mood_of(narration, lines, place=None, how='narration'):
    """A scene's mood, or None (see the module's note). Its place sets one only when its narration named the place
    (`how`, hss_backgrounds.choose's): a place its lines guessed is too loose for the music to follow."""
    for mood, (_, places, _) in MOODS.items():
        if place in places and how == 'narration':
            return mood
    for text in narration[:SETTING_LINES]:
        for mood, pattern in _MOOD_RE.items():
            if pattern.search(text):
                return mood
    counts = {mood: NARRATED * sum(len(pattern.findall(t)) for t in narration) +
              sum(len(pattern.findall(t)) for t in lines) for mood, pattern in _MOOD_RE.items()}
    best = max(MOODS, key=lambda m: (counts[m], -list(MOODS).index(m)))
    return best if counts[best] >= ENOUGH else None


def own_track(chain_id):
    """The episode's own track."""
    return 'music_hss_firstday' if chain_id in OPENING else 'music_hss_bgm'


def resource(track):
    return MUSIC_BASE + MUSIC_TRACKS.index(track)


def track_of(mood):
    return MOODS[mood][0]


def addon_music():
    """{add-on resource id: Choices track name} for every track the add-on carries."""
    return {MUSIC_BASE + k: name for k, name in enumerate(MUSIC_TRACKS)}
