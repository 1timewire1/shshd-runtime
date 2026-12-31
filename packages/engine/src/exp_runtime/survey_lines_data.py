"""Skip Promos' Surveys & Link Questions list, exported by tools/export_survey_lines.py from the owner's review
(reference/SKIP_SURVEYS_REVIEW.md, ROADMAP 3.51, 2026-12-09). Digests only (promo_lines.digest; a choice's options
by promo_lines.options_digest), no story text. Re-export after a review change."""

# A choice answered by its options: their digest -> the answer's.
BY_OPTIONS = {
    '086d8a1a0b4fb2df': '1f9b91e894c173e0',
    '1c9d7d5192704872': 'c733bef29c05ebec',
    '4eece351b8770264': '1f9b91e894c173e0',
    '50dc7a754f6b2867': '6477fe70a3145885',
    'eb0f2e552e61c86d': 'a4077ccf4bce4df9',
}

# A choice answered by its question: its digest -> the answers taken as its "No".
BY_QUESTION = {
    '1b7e81e20135edec': ('13da6efbea073b12',),
    '2e3c193ca1fc333d': ('13da6efbea073b12',),
    '775326ce61f36277': ('3b20ece829b0bd68', '7de6136be07d0b92'),
    'da1e8ed51e8334ec': ('3b20ece829b0bd68', '7de6136be07d0b92'),
}

# Lines skipped with the kind, in these episodes only.
LINES = {
    '028a4bc9d5f27441': ('Halloween_Special_Dead_Man_Walking_1.exp',),
    '142c2404eb18283d': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    '2032ea48dbe83255': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    '2e46ff6f2e509ec4': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    '2ff611da01271ecc': ('3_6_The_Snow_Ball_2.exp', '3_8_Howards_Holidays.exp', 'A_New_Start_Season_3.exp'),
    '434f6358c9f7b1b4': ('What_Happened_To_Colt_1.exp',),
    '493ec04ebbfea526': ('7_2_Homecoming_Princesses.exp', '7_4_Big_Shoes_To_Phil.exp', '7_5_Homecoming_The_Game.exp'),
    '618f428fd9ca558c': ('What_Happened_To_Colt_Part_2.exp',),
    '7474234d56c04be6': ('11_5_The_Campaign_Trail.exp', 'Set_11.exp'),
    '92e708507a2b8bb0': ('6_2_Cheer_Off.exp', '6_3_Howtodateanerd.exp', '6_4_This_Friday_Night.exp', '6_5_TheNewestCheerleader.exp', '6_6_Talent_Search.exp', '6_7_Talent_Show.exp', '6_8_GraduationStories.exp'),
    '9499bac92b62787d': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    '97c6bae413d851c8': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    'a0930bcfe41d8cb8': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    'ae1043b053d48c5e': ('Halloween_Special_Dead_Man_Walking_1.exp',),
    'c03b441d956ca080': ('11_0_April_Fools.exp',),
    'c3531808b18cf13f': ('Halloween_Special_Dead_Man_Walking_1.exp',),
    'c7d33c30e678545c': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    'cc8086696ad7dedc': ('What_Happened_To_Colt_Part_2.exp',),
    'dc7361ebb0f77ddd': ('7_7_Gameofcones1.exp', 'The_Conned_Artist_1_Promotion.exp', 'The_Conned_Artist_2_Promotion.exp'),
    'f97433909f34ef0c': ('11_5_The_Campaign_Trail.exp', 'Set_11.exp'),
}

# Skipped only right after a skipped line, in these episodes.
CONNECTORS = {
    'b5650f324647e749': ('6_2_Cheer_Off.exp', '6_3_Howtodateanerd.exp', '6_4_This_Friday_Night.exp', '6_5_TheNewestCheerleader.exp', '6_6_Talent_Search.exp', '6_7_Talent_Show.exp', '6_8_GraduationStories.exp'),
}

# Presentations passed with the kind: episode -> their asset ids (another game's store pictures).
PICTURES = {
    '7_7_Gameofcones1.exp': (26024, 26027, 26028, 26029, 26030),
    'The_Conned_Artist_1_Promotion.exp': (26012, 26015, 26016, 26017, 26018),
    'The_Conned_Artist_2_Promotion.exp': (26021, 26024, 26025, 26026, 26027),
}

# Faceplace Ads: the wall posts (by no character) that only advertise another game, by their digests.
FACEPLACE_ADS = frozenset(('06c4f5ec2f688d0f', '0fd344e8a191a890', '1e5f4b10fd71b4c0', '4390e631efa9d2e2', '5870e9f455f1fbf0', 'ab7659f623b5af31'))
