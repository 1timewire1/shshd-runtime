"""High School Story's add-on, `shshss` (reference/Other Games/docs/HSS_HU_PLAN.md H4e), built from the game's extracted
APK folder: what every HSS episode (pack 31650) needs and the game it makes in SHS's library.

- Portraits: every bank of hss_art.LookTable (the 30 presets, the dressed cast, the clique classmates, the dates' pool),
  each look's five expressions composited from the game's rig, SD at 26000 + 5n and HD 1000 above.
- The Story UI skin (hss_dialogue_skin.py: 29100 on, Freshman at 29190).
- The game in the chooser: its icon (26950, the app's launcher icon at 26951), its title look (26960: the loading screen
  as a photo over a soft copy of itself) and title music (26990: the game's background.mp3; first_day.mp3 at 26991 for
  the stories), all keyed `hss`, which the manifest's pack (31650) then belongs to (game_chooser.library_games).
- Backgrounds (revision 2): SHS HD's episode backgrounds for the places SHS's shared bank lacks (hss_backgrounds:
  28000 on), JPEG, from the background catalogue's bg-hd folder (`--backgrounds`; the SHS HD episodes' own 960 x 1440
  pictures).

    python tools/translate/hss_addon.py --apk "<High School Story - extracted>/apk" --out shshss.exp \
        [--backgrounds <catalogue>/bg-hd]
"""
import argparse
import io
import json
from pathlib import Path
import sys

from PIL import Image, ImageEnhance, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hss  # noqa: E402
import hss_art  # noqa: E402
import hss_backgrounds  # noqa: E402
import hss_dialogue_skin  # noqa: E402
import title_looks  # noqa: E402

GAME_KEY = 'hss'
ICON_SPEC, ICON = 26950, 26951
LOOK = 26960
TITLE_MUSIC, STORY_MUSIC = 26990, 26991
MUSIC_FILES = {TITLE_MUSIC: 'background.mp3', STORY_MUSIC: 'first_day.mp3'}
PHOTO_WIDTH, PHOTO_CENTRE = 640, (384, 420)     # the loading screen as a photo, points (the menu's buttons below it)
BACKGROUNDS = Path(r'D:\SHSHD\portrait-catalog-2026-11\bg-hd')     # (the owner's catalogue; --backgrounds)
JPEG_QUALITY = 88


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


def manifest():
    return {'version': 1, 'game': 'shs', 'pack': hss.PACK_ID,
            'title_look': {'key': GAME_KEY, 'name': hss.GAME_TITLE, 'spec': LOOK},
            'title_music': {'key': GAME_KEY, 'name': hss.GAME_TITLE, 'resource': TITLE_MUSIC},
            'skin': hss_dialogue_skin.MANIFEST_SKIN}


def title_look(assets):
    """{resource: bytes}: the spec, the backdrop (the loading screen blurred and dimmed, covering the frame) and the photo."""
    art = Image.open(assets / 'loading_screen-hd.png').convert('RGB')
    w, h = title_looks.FRAME[0] // 2, title_looks.TALLEST // 2          # (half the points, shown at 2: it's blurred)
    scale = max(w / art.width, h / art.height)
    cover = art.resize((round(art.width * scale), round(art.height * scale)), Image.LANCZOS)
    left, top = (cover.width - w) // 2, (cover.height - h) // 2
    cover = cover.crop((left, top, left + w, top + h)).filter(ImageFilter.GaussianBlur(10))
    cover = ImageEnhance.Brightness(cover).enhance(0.8)
    photo = title_looks.framed_photo(art.resize((PHOTO_WIDTH, round(art.height * PHOTO_WIDTH / art.width)), Image.LANCZOS))
    spec = {'background': {'cover': title_looks.picture(LOOK + 1, 2)},
            'photo': {'picture': title_looks.picture(LOOK + 2), 'centre': list(PHOTO_CENTRE)}}
    return {LOOK: title_looks.spec_bytes(spec), LOOK + 1: png(cover), LOOK + 2: png(photo)}


def icon(apk):
    picture = Image.open(Path(apk) / 'res' / 'drawable-xxxhdpi' / 'ic_launcher.png').convert('RGBA')
    spec = {'version': 1, 'games': [{'key': GAME_KEY, 'title': hss.GAME_TITLE, 'icon': ICON, 'smooth': True}]}
    return {ICON_SPEC: json.dumps(spec).encode(), ICON: png(picture)}


def backgrounds(folder=BACKGROUNDS):
    """{resource: JPEG bytes} of every background the add-on carries (hss_backgrounds.addon_backgrounds)."""
    out = {}
    for resource, number in hss_backgrounds.addon_backgrounds().items():
        stream = io.BytesIO()
        Image.open(Path(folder) / f'{number}.png').convert('RGB').save(stream, 'JPEG', quality=JPEG_QUALITY)
        out[resource] = stream.getvalue()
    return out


def portraits(game, keys, progress=None):
    """{resource: PNG bytes} of every bank, SD and HD."""
    art = hss_art.Art.of(game)
    table = hss_art.LookTable(art.looks, game.cast(), keys.generics, hss.generic_gender)
    out = {}
    for n, (key, _, look) in enumerate(table.entries):
        base = hss_art.PORTRAIT_BASE + 5 * n
        for i, (sd, hd) in enumerate(art.busts(look)):
            out[base + i], out[base + hss_art.HIRES_OFFSET + i] = sd, hd
        if progress:
            progress(n + 1, len(table.entries), key)
    return out


def build(apk, keys=None, progress=None, background_folder=BACKGROUNDS):
    """The add-on's bytes."""
    from exp_runtime.addon_pack import pack_resources
    game = hss.Game.open(apk)
    keys = keys if keys is not None else hss.StoreKeys.load()
    assets = Path(apk) / 'assets'
    resources = portraits(game, keys, progress)
    resources.update(hss_dialogue_skin.build(apk))
    resources.update(title_look(assets))
    resources.update(icon(apk))
    for resource, name in MUSIC_FILES.items():
        resources[resource] = (assets / name).read_bytes()
    pictures = backgrounds(background_folder)
    resources.update(pictures)
    suffix = {hss_dialogue_skin.SPEC: '.json', LOOK: '.json', ICON_SPEC: '.json', hss_dialogue_skin.NAME_FACE: '.ttf',
              TITLE_MUSIC: '.mp3', STORY_MUSIC: '.mp3', **{n: '.jpg' for n in pictures}}
    files = {n: (f'{n}{suffix.get(n, ".png")}', data) for n, data in resources.items()}
    about = {'id': hss.ADDON_ID, 'title': hss.ADDON_TITLE, 'revision': hss.ADDON_REVISION, 'pack': hss.PACK_ID}
    data, _, _ = pack_resources(json.dumps(about).encode(), files, json.dumps(manifest()).encode())
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--apk', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--backgrounds', default=str(BACKGROUNDS), help="the background catalogue's bg-hd folder")
    args = parser.parse_args(argv)
    data = build(args.apk, progress=lambda n, total, key: print(f'\r  portraits {n}/{total}', end='', flush=True),
                 background_folder=args.backgrounds)
    Path(args.out).write_bytes(data)
    print(f'\nwrote {args.out} ({len(data) / 2 ** 20:.1f} MB)')


if __name__ == '__main__':
    main()
