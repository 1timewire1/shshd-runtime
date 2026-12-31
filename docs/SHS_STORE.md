# SHS's episode descriptions

Every Surviving High School episode's info card has a description (owner, 2026-12-30). SHS's store listing (`mtxprods`, as Cause of
Death's: docs/COD_STORE.md) was never preserved: the ones in our device saves hold the device's own record and no products.

## The app's own

`shs/episode_descriptions.py`: `DESCRIPTIONS`, by the library's English title (`titles[0]`), one or two sentences each on where the
episode starts, with nothing of how it ends. They were written for this app from the episodes themselves, not from the wiki or any
store text. `SPLIT_DESCRIPTIONS` holds other text for the five stories whose file has a second one, shown once Split Packs has made that an
episode of its own.

`shs/addon_descriptions.py` has the add-on games' the same way, by the game's tag (`legacy`), then title: SHS '07, '08 and '11, New
Rules, the Xbox 360 prototype and Surviving Hollywood. Claire Hart's cases carry their own (resource 8), and any other add-on can bring
its episodes' in its manifest (`descriptions`, docs/ADDONS.md). Cause of Death's are in docs/COD_STORE.md. A Creator story shows only the
one its author wrote, whatever its title.

## A file of others: `shs_mtxprods`

A player can import a file whose descriptions take the place of the app's. It has the form of EA's store listing, read by the same code
(`store_listing.py`), with a product an episode:

| Field | Value |
| --- | --- |
| `sellId` | `shs0001`... |
| `title` | the library's English title, which finds the episode (`TitleStore`; its case doesn't matter) |
| `desc` | the description |
| `source`, `licence` | where the text is from, down to the page's revision, and its licence |
| `binPack` | as EA's: a ZIP with a `contents.bin` that names one file, whose title is the episode's |

There is no price or date: the card shows none, and the airdate is the app's own.

- **Name:** `shs_mtxprods`, any case. Not `mtxprods`, so that both games' files can lie in one folder.
- **Where:** Add Content (in the game or from the game list, as a file of its own, not in a zip), or a Bulk Import, beside the APK or in
  `shs_episodes` / `shshd_episodes`. A newer file replaces an older one.
- **Kept as:** `content/<sha256>.json`, named by library.json's `descriptions` (CoD's is `store`: v1.2.2 refuses an SHS library that has one).
- **Order:** an episode's own description (resource 8: a Creator's), then the file's, then the app's own. An episode the file leaves out
  keeps the app's. Add-on games' episodes and Creator stories never take the file's.

## Making one from the wiki

    python tools/build_shs_listing.py shs_mtxprods

reads the SHS wiki's six "List of Episodes" pages (the five eras' and Magic School's, which the eras don't link to) and, for six
episodes the lists give no text for, the Synopsis on their own page (`SYNOPSES`), and writes the file: 272 titles on 2026-12-30. The rest
have none there: seasons sold as one pack, side stories the lists don't have, a few premium episodes, and rows marked N/A. The
wiki's text is available under CC BY-SA, and much of it is the store's own (the wiki's copy of a promotional picture for The Fashionista
has the same words), so neither the text nor the file belongs in this repository or in the app.
