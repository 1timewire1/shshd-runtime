"""Native application lifetimes shared by successive episode sessions."""
from .speaker_names import SpeakerNames


class RuntimeProcess:
    """Own live streams without module globals or cross-game contamination.

    Native episode teardown retains the random generators and font objects.
    An explicit save restore replaces their state, preserving deterministic
    continuation. Headless sessions remain isolated unless attached here.
    """
    def __init__(self):
        self.current = None

    def __deepcopy__(self, memo):
        # shshd-runtime: the process is the application's, never a copy's. A copied session (a Choice Hints branch, a Skip
        # Ahead probe) shares it rather than getting its own process whose `current` is the copy: that pair was a
        # reference cycle, so every finished copy stayed until a full collection (the g54's +26 MB a preview, 2026-11-28).
        return self

    def attach(self, session, *, restored=False):
        previous = self.current.engine if self.current is not None else None
        engine = session.engine
        if previous is not None and previous.game_key != engine.game_key:
            raise ValueError('An application process cannot mix game adapters')
        if previous is not None and not restored:
            engine.random, engine.random48 = previous.random, previous.random48
            engine.speaker_names = SpeakerNames(fonts=previous.speaker_names.fonts)
            engine.text_history = previous.text_history
            old, new = previous.scene_transition, engine.scene_transition
            if old is not None and new is not None and hasattr(old, 'random_state'):
                new.random_state = old.random_state
            # Already at its first line (Skip Upsell / Ad Intros play the opening before attaching): that line is laid
            # out again on the fonts it now has. Left without a basis, a save made on it would never load again.
            if session.pending is not None and session.pending.name == 'dialogue':
                session._prepare_dialogue(new_name=True)
        self.current = session
        session.process = self
        return session
