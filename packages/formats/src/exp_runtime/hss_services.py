"""shshd-runtime: High School Story's translations' question to the player (reference/Other Games/docs/HSS_HU_PLAN.md,
decision D17; owner, 2026-12-01): service 70 selector CAST_COUPLES_QUERY, answered 1 where the Cast Couples switch is on
for the episode (shs/profile.py TRANSLATED_CAST_COUPLES), 0 by every other player, so the stories' cast couples (Nishan
and Sakura...) date only where the player asked them to."""
CAST_COUPLES_QUERY = 210
# The Date Salvage switch (owner, 2026-12-04; HSS_SIDE_CONTENT_PLAN.md 5a): selector DATE_SALVAGE_QUERY answers 1 where
# it's on for the episode (shs/profile.py TRANSLATED_DATE_SALVAGE), so a failed date night may be salvaged (HSS's
# paid salvage, here free and off by default: a failed date has a real cost unless the player turns it on).
DATE_SALVAGE_QUERY = 211
# High School Story's vocabulary bubble game, Extra Credit's rounds (engine hss_bubbles.py; HSS_BUBBLE_PLAN.md, owner
# 2026-12-05): play the round in text `spec` (the round's numbers and words), its best so far marked; the score back.
HSS_BUBBLES = 227
