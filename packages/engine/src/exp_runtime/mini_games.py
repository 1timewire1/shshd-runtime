"""shshd-runtime: whether the chooser's Mini-Games (Endless runs, arcade.py; replays, replays.py) are offered. Off since
2026-12-26 (owner, ROADMAP 3.81): they need tuning, so v1.3.0 goes out without them. settings.json's hidden `mini_games`
turns them on, for that work.

Off, the chooser has no Mini-Games button, stories keep no games to play again, and a backup or a sync carries no scores of
this device's. Scores and games already kept stay where they are, and a bundle that has some is still taken in."""

_offered = False
channel = False         # whether the test channel is on: the rounds it may have played are marked in the log (arcade.LOG)


def offered():
    return _offered


def offer(value):
    global _offered
    _offered = bool(value)
