"""High School Story's scenes over SHS's shared backgrounds (reference/Other Games/docs/HSS_HU_PLAN.md H5; decision D7: a
reviewed keyword table). HSS has no backgrounds of its own: its dialogue played over the campus map. Each scene here
takes the SHS bank background its words name: the first place its narration mentions, else the place its lines mention
most, else the school's quad. The time of day comes the same way (night, sunset), else day. A scene whose place is wrong
gets an entry in hss_background_overrides.json (`chain/scene` -> place or bank id).

SHS's shared bank (ids 1000-1138) is the app's own: an episode names a picture by id, and SHS HD shows its own HD copy
(ContentLibrary.hd_asset). Places the bank lacks (a pool, a hotel, a fair, a stable, snow...: about 450 scenes; owner,
2026-11-30) take SHS HD's episode backgrounds, which the HSS add-on carries as JPEG (ADDON_BACKGROUNDS, from the
background catalogue the player's SHS library gives: reference/Other Games/docs/HSS_HU_PLAN.md H5). Where no HD picture
fits (an airplane, a hospital, a farm, a limo...: owner, 2026-12-01), SD ones: SHS episodes' pictures with no HD copy,
and Cause of Death's (480 x 720, half the HD ones' size).
"""
import json
from pathlib import Path
import re

OVERRIDES_FILE = Path(__file__).with_name('hss_background_overrides.json')
DEFAULT_PLACE = 'quad'
# The episode backgrounds the add-on carries, each at ADDON_BG_BASE + its place here (only ever added to), by catalogue
# number: plain, SHS HD's (2026-11 audit's bg-hd/); `sd:`, an SHS episode's with no HD copy (its bg-sd/); `cod:`, Cause
# of Death's (cod-portrait-catalog's backgrounds/).
ADDON_BACKGROUNDS = ('0002', '0020', '0004', '0005', '0050', '0006', '0059', '0007', '0012', '0021', '0165', '0035', '0037',
                     '0038', '0127', '0057', '0058', '0135', '0136', '0137', '0065', '0102',
                     '0103', '0109', '0107', '0162', '0111', '0124', '0125', '0158', '0160', '0159', '0131', '0139',
                     '0142', '0146', '0147', '0151', '0152', '0164', '0166', '0051', '0013', '0126', '0106',
                     'sd:0127', 'sd:0265', 'sd:0084', 'sd:0083', 'sd:0099', 'sd:0122', 'sd:0161', 'sd:0128', 'sd:0072',
                     'sd:0136', 'sd:0433', 'sd:0073', 'sd:0074', 'sd:0224', 'sd:0262', 'sd:0259', 'sd:0260',
                     'cod:0027', 'cod:0028', 'cod:0038', 'cod:0146', 'cod:0069', 'cod:0079', 'cod:0099', 'cod:0116',
                     'cod:0117', 'cod:0159', 'cod:0283', 'cod:0453', 'cod:0329', 'cod:0347', 'cod:0381', 'cod:0389',
                     'cod:0402', 'cod:0365')
ADDON_BG_BASE = 28000
# place -> ((day, night, sunset) pictures: a bank id, or an add-on background's catalogue number; the words that name
# it). The first place whose words a line has wins on that line; the order puts the more particular places (locker room,
# ballroom) before the general ones (school, restaurant).
PLACES = {
    # -- from the add-on (SD: SHS episodes' and CoD's)
    'plane': (('sd:0127', 'sd:0127', 'sd:0127'), r'airplane|\bplane\b|\bflight\b|first class|cockpit'),
    'airport': (('cod:0079', 'cod:0079', 'cod:0079'), r'airport|baggage claim|boarding gate'),
    'police': (('sd:0265', 'sd:0265', 'sd:0265'), r'police station|precinct|interrogation|sheriff'),
    'hospital': (('cod:0027', 'cod:0028', 'cod:0027'), r'hospital|emergency room|hospital bed'),
    'cemetery': (('cod:0038', 'cod:0146', 'cod:0038'), r'cemetery|graveyard|tombstone|gravestone'),
    'farm': (('sd:0084', 'sd:0099', 'sd:0084'), r'\bfarm|pumpkin patch|corn maze|cornfield|scarecrow|orchard|apple picking|'
                                                r'hay ?ride'),
    'barn': (('sd:0083', 'sd:0083', 'sd:0083'), r'hay ?bales?|hayloft|outside the barn'),
    'club_stage': (('sd:0122', 'sd:0122', 'sd:0122'), r'comedy club|open mic|jazz club|karaoke|\bvenue\b|\bgig\b'),
    'island': (('cod:0159', 'sd:0161', 'sd:0161'), r'island|luau|tiki|tropical|hawaii'),
    'bridal': (('sd:0072', 'sd:0072', 'sd:0072'), r'bridal|wedding dress'),
    'boutique': (('sd:0128', 'sd:0128', 'sd:0128'), r'boutique|dress shop|dress(es)? shopping|fitting room|'
                                                    r'try(ing)? on dresses'),
    'wedding': (('sd:0136', 'sd:0136', 'sd:0136'), r'wedding|chapel|\baltar\b|church'),
    'nightclub': (('sd:0433', 'sd:0433', 'sd:0433'), r'nightclub|night club|dance club|\bthe club\b'),
    'castle': (('sd:0073', 'sd:0074', 'sd:0073'), r'castle|palace|kingdom|throne room'),
    'mountain': (('sd:0224', 'sd:0224', 'sd:0224'), r'mountain|\bhik(e|ing)\b|summit|cliff'),
    'treehouse': (('sd:0262', 'sd:0262', 'sd:0262'), r'tree ?house'),
    'santa': (('sd:0259', 'sd:0260', 'sd:0259'), r"santa's workshop|christmas (shop|store)|mall santa|\bsanta\b|\belves\b"),
    'limo': (('cod:0116', 'cod:0116', 'cod:0116'), r'\blimo|limousine'),
    'cabin': (('cod:0117', 'cod:0117', 'cod:0117'), r'(?<!train )\bcabins?\b|\blodge\b|chalet'),
    'jungle': (('cod:0099', 'cod:0099', 'cod:0099'), r'jungle|rainforest|rain forest|waterfall'),
    'zoo': (('cod:0389', 'cod:0389', 'cod:0389'), r'\bzoo\b|safari|animal shelter'),
    'maze': (('cod:0402', 'cod:0402', 'cod:0402'), r'hedge maze|\bmaze\b'),
    'boardwalk': (('cod:0347', 'cod:0347', 'cod:0347'), r'boardwalk(?! rides)|seaside|ice cream (stand|shop|truck)'),
    'diner': (('cod:0329', 'cod:0329', 'cod:0329'), r'\bdiner\b|milkshake|burger joint'),
    'pool_outdoor': (('cod:0283', 'cod:0453', 'cod:0283'), r'pool party|poolside|by the pool|hot tub|jacuzzi'),
    'opera': (('cod:0365', 'cod:0365', 'cod:0365'), r'broadway|opera|playhouse'),
    # -- from the add-on (SHS HD's episode backgrounds)
    'pool': (('0002', '0020', '0002'), r'swimming pool|indoor pool|swim meet|diving board|\bpool\b(?! table| party| hall)'),
    'old_west': (('0004', '0004', '0004'), r'old west|wild west|saloon|cowboy town|ghost town|high noon'),
    'stable': (('0005', '0050', '0005'), r'stables?\b|\bbarn\b|horse(back)?\b|ranch|riding lesson|pumpkin patch|hay ?ride'),
    'vineyard': (('0006', 'sd:0099', '0059'), r'vineyard|winery|countryside'),
    'lab': (('0007', '0007', '0007'), r'\blab\b|laboratory|bunsen|experiment|test tube'),
    'mall_inside': (('0012', '0012', '0012'), r'\bmall\b|shopping|food court'),
    'marina': (('0021', '0021', '0021'), r'marina|\bdock\b|\bpier\b|harbor|yacht club'),
    'boat': (('0165', '0165', '0165'), r'sailboat|sailing|\byacht\b|on the boat|aboard|cruise ship|on deck'),
    'executive_office': (('0035', '0035', '0035'), r'\bceo\b|boardroom|headquarters|corporate office'),
    'train_station': (('0037', '0037', '0037'), r'train station|subway|on (a|the) train\b|train car\b'),
    'hotel_room': (('0038', '0038', '0038'), r'hotel room|hotel suite'),
    'hotel': (('0127', '0127', '0127'), r'hotel|resort|check-in desk'),
    'forest': (('0057', '0058', '0057'), r'\bwoods\b|forest|hiking trail|wilderness|campsite|\btent\b|camping|campfire|'
                                       r'summer camp'),
    'snow': (('0135', '0136', '0137'), r'\bsnow|\bski(ing|s)?\b|slopes|sled|winter wonderland|igloo'),
    'cave': (('0065', '0065', '0065'), r'\bcave|cavern|mine shaft'),
    'mansion': (('0102', '0106', '0102'), r'mansion|manor\b'),
    'ballroom': (('0103', '0103', '0103'), r'ballroom|\bgala\b|banquet|cotillion|masquerade'),
    'bakery': (('0109', '0109', '0109'), r'bakery|cupcake|pastr'),
    'flower_shop': (('0107', '0107', '0107'), r'flower shop|florist'),
    'toy_store': (('0162', '0162', '0162'), r'toy store|toy shop'),
    'gallery': (('0111', '0111', '0111'), r'gallery|museum|exhibit|art show|art studio'),
    'dressing_room': (('0124', '0124', '0124'), r'dressing room|backstage|green room|makeup chair'),
    'film_set': (('0125', '0125', '0125'), r'film set|movie set|film(ing)? studio|tv studio|soundstage|on set\b'),
    'holiday': (('0158', '0160', '0159'), r'christmas|holiday party|mistletoe|winter break'),
    'rooftop': (('0131', '0131', '0131'), r'rooftop|\broof\b'),
    'garden': (('0139', '0139', '0139'), r'garden|greenhouse|botanical'),
    'golf': (('cod:0069', '0142', 'cod:0069'), r'\bgolf|country club'),
    'fair': (('0146', '0147', '0146'), r'amusement park|carnival|county fair|state fair|street fair|\bthe fair\b|fairground|ferris wheel|roller coaster|theme park|'
                                       r'boardwalk rides|frightland'),
    'haunted': (('0151', '0152', '0151'), r'haunted|spooky house|creepy house'),
    'college': (('0164', 'cod:0381', '0164'), r'university|campus tour|college campus|college tour|\bdorms?\b'),
    'prison': (('0166', '0166', '0166'), r'\bjail|prison|behind bars|jail cell'),
    'aquarium': (('0051', '0051', '0051'), r'aquarium|fish tank'),
    'security': (('0013', '0126', '0013'), r'security (room|office|cameras?)|surveillance|control room'),
    # -- SHS's shared bank
    'locker_room': ((1066, 1067, 1068), r'locker ?rooms?'),
    'hallway': ((1111, 1112, 1113), r'hallways?|halls?\b|lockers?'),
    'cafeteria': ((1030, 1031, 1032), r'cafeteria|lunch ?(room|line|table)|lunch\b'),
    'classroom': ((1033, 1034, 1035), r'class ?rooms?|in class\b|homeroom|lecture|chemistry|history class|science class'),
    'library': ((1063, 1064, 1065), r'library|librar|study hall'),
    'gym': ((1054, 1055, 1056), r'\bgym\b|gymnasium|basketball|pep rally|bleachers|volleyball'),
    'field': ((1051, 1052, 1053), r'football field|football game|the field\b|stadium|end zone|soccer|touchdown|kickoff'),
    'track': ((1129, 1130, 1131), r'\btrack\b(?! of)|starting line|finish line|marathon|relay race|track meet'),
    'auditorium': ((1117, 1120, 1120), r'auditorium|stage\b|rehearsal|audition|the play\b|musical|talent show|spotlight'),
    'band_room': ((1075, 1075, 1075), r'band room|music room|band practice|orchestra'),
    'office': ((1087, 1088, 1089), r"principal|office\b|detention|dean'?s"),
    'nurse': ((1084, 1085, 1086), r'\bnurse'),
    'weight_room': ((1138, 1138, 1138), r'weight room|weights\b|workout|work out'),
    'quad': ((1105, 1106, 1107), r'\bquad\b|courtyard|campus|school grounds'),
    'school_front': ((1108, 1109, 1110), r'school (entrance|steps|gate)|front of (the )?school|bus\b|drop-off'),
    'parking_lot': ((1090, 1091, 1092), r'parking lot|parking'),
    'party': ((1036, 1039, 1036), r'\bthe party\b|party room|\bdance floor|\bthe dance\b|\bprom\b|homecoming dance|\bformal\b|'
                                  r'\bdj\b'),
    'restaurant': ((1096, 1097, 1098), r'restaurant|dinner|fancy|candlelit'),
    'pizza': ((1093, 1094, 1095), r'pizza|burger|fast food|snack'),
    'cafe': ((1093, 1094, 1095), r'coffee|caf[eé]\b|latte|smoothie'),
    'movies': ((1126, 1126, 1126), r'movie theater|cinema|the movies\b|a movie\b|film screening'),
    'mall': ((1072, 1073, 1074), r'mall entrance|outside the mall|mall parking'),
    'store': ((1123, 1123, 1123), r'\bstore\b|\bshop\b|counter\b|cashier'),
    'beach': ((1012, 1013, 1014), r'beach|ocean|surf|waves\b|sand\b|boardwalk'),
    'park': ((1069, 1070, 1071), r'\bpark\b|picnic|fountain'),
    'lake': ((1060, 1061, 1062), r'\blake\b|\briver'),
    'skate_park': ((1114, 1115, 1116), r'skate ?park|skateboard|half-?pipe'),
    'city': ((1135, 1136, 1137), r'\bcity\b|downtown|skyscraper|new york|hollywood'),
    'street': ((1078, 1079, 1080), r'\bstreet\b|sidewalk|neighborhood|walk home|walking home'),
    'car': ((1042, 1043, 1044), r'\bis driving|driving (you|us|down|along)|road trip|backseat|back seat|passenger seat|'
                                r'behind the wheel|in the car\b'),
    'bedroom': ((1018, 1019, 1020), r'bedroom|your room\b|her room\b|his room\b|sleepover|slumber party'),
    'house': ((1057, 1058, 1059), r"\bhouse\b|\bhome\b|front door|porch|'s place\b"),
    'backyard': ((1009, 1010, 1011), r'backyard|back yard|barbecue|bbq'),
    'kitchen': ((1048, 1049, 1050), r'kitchen|dining room|family dinner|thanksgiving'),
    'rec_room': ((1045, 1045, 1045), r'game room|rec room|ping[- ]pong|pool table|living room|basement|couch|sofa'),
    'arcade': ((1000, 1003, 1003), r'arcade|video game'),
    'garage': ((1006, 1007, 1008), r'garage|auto shop|mechanic|engine\b'),
    'bus_stop': ((1024, 1025, 1026), r'bus stop'),
    'restroom': ((1099, 1102, 1102), r'restroom|bathroom|mirror\b'),
}
TIMES = (('night', r'\bnight\b|tonight|midnight|\bdark\b|stars\b|moonlight|late at night|evening'),
         ('sunset', r'sunset|sundown|dusk|golden hour|sun sets|setting sun'))
_PLACE_RE = {place: re.compile(words, re.I) for place, (_, words) in PLACES.items()}
_TIME_RE = [(time, re.compile(words, re.I)) for time, words in TIMES]
_VARIANT = {'day': 0, 'night': 1, 'sunset': 2}
ADDON_PLACES = frozenset(place for place, (pictures, _) in PLACES.items() if isinstance(pictures[0], str))


def place_in(text, bank_only=False):
    """The first place `text` names (PLACES' order breaks a tie at the same spot), or None; `bank_only`: only the shared
    bank's places."""
    best = None
    for place, pattern in _PLACE_RE.items():
        if bank_only and place in ADDON_PLACES:
            continue
        m = pattern.search(text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), place)
    return best[1] if best else None


def time_in(texts):
    for time, pattern in _TIME_RE:
        if any(pattern.search(t) for t in texts):
            return time
    return 'day'


SETTING_LINES = 2          # (a scene's first narration lines say where it is; a place a later one names is where it goes)

def choose(narration, lines, title='', addon=True):
    """(place, time, how) for a scene: the first place its first SETTING_LINES narration lines name, else the bank place
    its lines (and its quest's title) name most, else DEFAULT_PLACE; how says which ('narration', 'lines', 'default').
    The add-on's places come only from the narration: a line naming a college or a jail is talk, not where the scene is
    (a 2026-11-30 sample of lines-chosen add-on places was mostly wrong). `addon` False: the bank's places only (an
    episode built without the add-on)."""
    for text in narration[:SETTING_LINES]:
        place = place_in(text, bank_only=not addon)
        if place:
            return place, time_in(narration + lines), 'narration'
    counts = {}
    for text in list(lines) + ([title] if title else []):
        place = place_in(text, bank_only=True)
        if place:
            counts[place] = counts.get(place, 0) + 1
    if counts:
        return max(counts, key=lambda p: (counts[p], -list(PLACES).index(p))), time_in(narration + lines), 'lines'
    return DEFAULT_PLACE, time_in(narration + lines), 'default'


def resource_id(picture):
    """A PLACES picture's resource id: a bank id as it is, an add-on background's catalogue number at its add-on id."""
    return picture if isinstance(picture, int) else ADDON_BG_BASE + ADDON_BACKGROUNDS.index(picture)


def bank_id(place, time='day'):
    """The resource id of `place`'s picture at `time` (a bank id, or an add-on background's id)."""
    return resource_id(PLACES[place][0][_VARIANT[time]])


def addon_backgrounds():
    """{add-on resource id: catalogue number} for every background the add-on carries."""
    return {ADDON_BG_BASE + k: n for k, n in enumerate(ADDON_BACKGROUNDS)}


def overrides(path=OVERRIDES_FILE):
    """{`chain/scene`: place or bank id} from the reviewed overrides file (missing: none)."""
    path = Path(path)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
