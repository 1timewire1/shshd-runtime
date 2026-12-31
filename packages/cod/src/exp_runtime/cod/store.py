"""Cause of Death 1.4.7's store listing (`Documents/mtxprods`), for the episode info card (this fork): the reader and the index
are store_listing.py's, which SHS's own file of descriptions shares."""
from ..store_listing import Store, file_stem, price_label, read_contents, read_store, store_bytes

# Volume One is the base game, never a store product. Its description is the App Store listing's, supplied by the
# owner (2026-10-15), and shown only when a store listing was imported, like every other description; price free.
VOLUME_ONE_DESCRIPTION = (
    'In Volume One, play as Detective Mal Fallon and Special Agent Natara Williams on the trail of a terrifying killer '
    'known as "The Maskmaker." Gather evidence, ask hard questions, and make smart decisions... or else. From the '
    'shocking opening, the storyline grips you and doesn\'t let go. Chapter by chapter the plot unfolds. It\'s a '
    'virtual page turner! But remember, how the case ends depends on the choices YOU make. You\'ll find out who did '
    'it...  or you might be done in yourself. Play again and again to see all the twists and turns the investigation '
    'can take.')
