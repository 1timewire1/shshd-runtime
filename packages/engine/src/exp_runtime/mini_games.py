"""shshd-runtime: whether the chooser's Mini-Games (Endless runs, arcade.py; replays, replays.py) are offered. On since 2026-12-30
(owner, ROADMAP 3.81), for v1.3.0; off from 2026-12-26 until then, while they needed tuning.

settings.json's hidden `mini_games` says otherwise. False turns them off: the chooser has no Mini-Games button, stories keep no
games to play again, and a backup or a sync carries no scores of this device's. Scores and games already kept stay where they
are, and a bundle that has some is still taken in. True also logs every Endless round (arcade.LOG), to tune the targets by;
without it no round is logged, so no player's library gathers one."""

_offered = True
logging_rounds = False
channel = False         # whether the test channel is on: the rounds it may have played are marked in the log (arcade.LOG)


def offered():
    return _offered


def offer(value):
    """`value` as settings.json has it: True, False, or None for none (offered, with no log)."""
    global _offered, logging_rounds
    _offered, logging_rounds = value is not False, value is True
