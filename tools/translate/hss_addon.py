"""High School Story's add-on, `shshss` (reference/Other Games/docs/HSS_HU_PLAN.md H4e), built from the game's extracted
APK folder: what every HSS episode (pack 31650) needs and the game it makes in SHS's library.

- Portraits: every bank of hss_art.LookTable (the 30 presets, the dressed cast, the clique classmates, the dates' pool,
  the typed picks' looks), each look's five expressions composited from the game's rig, SD at 26000 + 5n (past 26944,
  from 30000: hss_art.PORTRAIT_SPANS) and HD 1000 above.
- The Story UI skin (hss_dialogue_skin.py: 29100 on, Freshman at 29190).
- The game in the chooser: its icon (26950, the app's launcher icon at 26951), its title look (26960: the loading screen
  as a photo over HSS's own campus picture without its logo, `campus`) and title music (26990: the game's
  background.mp3; first_day.mp3 at 26991 for the stories), all keyed `hss`, which the manifest's pack (31650) then
  belongs to (game_chooser.library_games).
- Backgrounds (revision 2): every place's pictures (hss_backgrounds: 28000-28399, then 28500 on), JPEG: Choices' (1688 x 2048, a
  panorama's middle screen) from the player's Choices mirror (`--choices-backgrounds`: its assets/backgrounds/large);
  where Choices has none, SHS HD's from the SHS background catalogue's bg-hd folder (`--backgrounds`) or an SHS
  episode's SD one (its bg-sd, `--sd-backgrounds`). The campus title backdrop comes from bg-sd too.
- In-episode music (revision 2): Choices' mood tracks (hss_music: 28400 on), MP3 as published, from the mirror's
  assets/music (`--choices-music`). Since revision 5 HSS's own two tracks for the title screen and menus (and the `ipa:`
  in-episode copies a staged scene may name) come from HSS 5.4.0's IPA (`--hss-ipa`), full length, converted to MP3; in
  episodes they play as Choices' loops (owner, 2026-12-03).

    python tools/translate/hss_addon.py --apk "<High School Story - extracted>/apk" --out shshss.exp \
        [--choices-backgrounds <mirror>/assets/backgrounds/large] [--choices-music <mirror>/assets/music] \
        [--backgrounds <catalogue>/bg-hd] [--sd-backgrounds <catalogue>/bg-sd] [--hss-ipa <HSS 5.4.0>.ipa]
"""
import argparse
import io
import json
from pathlib import Path
import sys

from PIL import Image, ImageFilter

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
# Revision 4: the backgrounds as Claire Hart's scenes are drawn (owner, 2026-12-01, on the g54, where Choices' 1688 x 2048
# pictures sat short of a tall phone's bottom): as tall as the frame, panned with the speaker (backdrop_slices, upright).
SLICES = 26998
from exp_runtime.hss_bubbles import BACKGROUND_BASE as BUBBLE_BACKGROUND, SOUNDS as BUBBLE_SOUNDS  # noqa: E402
PHOTO_WIDTH, PHOTO_CENTRE = 640, (384, 420)     # the loading screen as a photo, points (the menu's buttons below it)
CAMPUS_FOCUS = (0.4, 0.6)       # (a tall phone's cover keeps the tree and the café in view)
BACKGROUNDS = Path(r'D:\SHSHD\portrait-catalog-2026-11\bg-hd')     # (the owner's catalogues: --backgrounds,
SD_BACKGROUNDS = Path(r'D:\SHSHD\portrait-catalog-2026-11\bg-sd')  # --sd-backgrounds)
CHOICES_BACKGROUNDS = Path(r'D:\SHSHD\choices-cdn\mirror\assets\backgrounds\large')     # (--choices-backgrounds)
CHOICES_MUSIC = Path(r'D:\SHSHD\choices-cdn\mirror\assets\music')                       # (--choices-music)
# (--hss-ipa: HSS 5.4.0's IPA, for its own two tracks at full quality; the owner's copy beside the restored APK)
HSS_IPA = (Path(__file__).resolve().parents[3] / 'reference' / 'Other Games' / 'High School Story' /
           'High School Story Hack No Jailbreak Cheats 5.4.0 Hacked IPA by iOSGods.com (1).ipa')
MUSIC_IPA = {TITLE_MUSIC: 'background', STORY_MUSIC: 'first_day'}     # (revision 5: from the IPA, no longer the APK's)
JPEG_QUALITY = 88
CHOICES_SCREEN = 1688           # a Choices screen's width at its large size: a panorama (two) gives its middle one
# Panoramas framed otherwise (owner, 2026-12-03): (left, width, sky rows) as `framed` takes them. Hearst's front: its sign's
# whole "HEARST" (columns 521 to 1493) in the 922 a tall phone (9:20) shows for a player's line, flush left.
CHOICES_FRAMINGS = {'bg_romance_ext_campus_retro_day': (496, 1860, 330),
                    'bg_romance_ext_campus_retro_night': (496, 1860, 330)}


DESCRIPTIONS = Path(__file__).with_name('hss_descriptions.json')      # {chain: its episode's description}


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


def manifest(game=None):
    """The add-on's manifest; with `game` (the APK's), its episodes' lists by kind and story order too (hss_lists; owner,
    2026-12-05), which change when a staging's "place" does or an episode joins another, and its info cards' texts (hss_descriptions.json, by
    chain; owner, 2026-12-30: HSS's own quest cards only have a line a character says)."""
    out = {'version': 1, 'game': 'shs', 'pack': hss.PACK_ID,
           'title_look': {'key': GAME_KEY, 'name': hss.GAME_TITLE, 'spec': LOOK},
           'title_music': {'key': GAME_KEY, 'name': hss.GAME_TITLE, 'resource': TITLE_MUSIC},
           'skin': hss_dialogue_skin.MANIFEST_SKIN,
           'backdrop_slices': {'spec': SLICES, 'upright': True}}
    if game is not None:
        import hss_lists
        episodes = hss.select(game)
        out['episode_groups'] = hss_lists.episode_groups(game, episodes)
        texts = json.loads(DESCRIPTIONS.read_text(encoding='utf-8'))
        out['descriptions'] = {str(e['episode']): texts[e['chain']] for e in episodes if e['chain'] in texts}
    return out


def slices(pictures):
    """The backdrop slices spec (backdrop_slices.py; content.EpisodeResources.backdrop_slice) for `pictures` ({resource:
    JPEG bytes}): each one's 3:4 slice centred. A Choices picture (1688 x 2048) and SHS's 2:3 ones are within the pan's
    width (backdrop_slices.PAN), so the whole picture is kept, filled to the frame's height and panned with the speaker."""
    scenes = {}
    for resource, data in sorted(pictures.items()):
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
        span = min(width, round(height * 3 / 4))
        scenes[str(resource)] = [resource, (width - span) // 2]
    return {'scenes': scenes}


def campus(sd_folder=SD_BACKGROUNDS):
    """HSS's own campus picture without its logo (owner, 2026-12-01): an SHS episode's two copies of High School Story's
    "Exciting News!" promotion (backgrounds 0139 and 0140 of the SD catalogue, 480 x 720) are the same picture outside
    rows 215-440, each with the logo on its own side. The band takes 0140's hearts, tree and cloud on the left, 0139's
    clean sky on the right and plain sky between; the cloud's right half, which both logos cover, is drawn as puffs
    continuing it. RGB."""
    import numpy as np
    from PIL import ImageDraw
    a = np.asarray(Image.open(Path(sd_folder) / '0139.png').convert('RGB')).astype(float)
    b = np.asarray(Image.open(Path(sd_folder) / '0140.png').convert('RGB')).astype(float)
    top, bottom, full, cut, clean = 215, 440, 110, 162, 330   # (the band; 0140 whole left of `full`; its logo from
    sky = np.repeat(a[top:bottom, 470:478].mean(axis=1)[:, None, :], 480, axis=1)    # `cut`; 0139 clean from `clean`)
    left = b[top:bottom]
    ys, xs = np.mgrid[top:bottom, 0:480]
    light = left.min(axis=2) > 150
    strong = np.abs(left - sky).max(axis=2) > 60
    hearts = left.max(axis=2) - left.min(axis=2) > 110          # (saturated: the hearts, not the cloud's rim)
    cloud = light & (xs >= 96) & (xs < cut) & (ys >= 236) & (ys < 340)
    keep = ((xs < full) | (strong & ~light & ((xs < cut - 40) | hearts) & (xs < cut - 4)) | cloud) & (xs < cut)
    m = np.asarray(Image.fromarray((keep * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(1.2)))
    m = m.astype(float)[..., None] / 255
    band = left * m + sky * (1 - m)
    # the cloud's right half: puffs, white over the original's blue-grey underside, eased in over the cut
    mask = Image.new('L', (480, bottom - top), 0)
    draw = ImageDraw.Draw(mask)
    for cx, cy, r in ((150, 268, 26), (176, 258, 30), (204, 272, 26), (226, 292, 20), (196, 300, 30), (160, 304, 32),
                      (130, 300, 26), (234, 313, 12)):
        draw.ellipse((cx - r, cy - top - r, cx + r, cy - top + r), fill=255)
    draw.rectangle((110, 300 - top, 236, 326 - top), fill=255)
    k = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.4))).astype(float)[..., None] / 255
    k[:, :cut - 44] = 0
    k[:, cut - 44:cut] *= np.linspace(0, 1, 44)[None, :, None]
    shade = np.clip((ys - 290) / 34.0, 0, 1)[..., None]
    colour = np.array([248.0, 250.0, 254.0]) * (1 - shade) + np.array([206.0, 222.0, 242.0]) * shade
    band = band * (1 - k) + colour * k
    held = keep & hearts & (xs >= cut - 44)                     # (the hearts stay in front of it)
    band[held] = left[held]
    # between the logos, above and below them, what both copies agree on (the roofs); 0139 right of its logo
    agree = (np.abs(a[top:bottom] - left).max(axis=2) <= 6) & (xs >= cut) & (xs < clean) & ((ys >= 416) | (ys < 228))
    band[agree] = a[top:bottom][agree]
    band[:, clean:] = a[top:bottom, clean:]
    out = a.copy()
    out[top:bottom] = band
    return Image.fromarray(out.clip(0, 255).astype('uint8'))


def title_look(assets, sd_folder=SD_BACKGROUNDS):
    """{resource: bytes}: the spec, the backdrop (HSS's campus without its logo, covering the frame; owner, 2026-12-01)
    and the photo (the loading screen)."""
    art = Image.open(assets / 'loading_screen-hd.png').convert('RGB')
    cover = campus(sd_folder)
    photo = title_looks.framed_photo(art.resize((PHOTO_WIDTH, round(art.height * PHOTO_WIDTH / art.width)), Image.LANCZOS))
    spec = {'background': {'cover': title_looks.picture(LOOK + 1, title_looks.FRAME[0] / cover.width),
                           'focus': list(CAMPUS_FOCUS)},
            'photo': {'picture': title_looks.picture(LOOK + 2), 'centre': list(PHOTO_CENTRE)}}
    return {LOOK: title_looks.spec_bytes(spec), LOOK + 1: png(cover), LOOK + 2: png(photo)}


def icon(apk):
    picture = Image.open(Path(apk) / 'res' / 'drawable-xxxhdpi' / 'ic_launcher.png').convert('RGBA')
    spec = {'version': 1, 'games': [{'key': GAME_KEY, 'title': hss.GAME_TITLE, 'icon': ICON, 'smooth': True}]}
    return {ICON_SPEC: json.dumps(spec).encode(), ICON: png(picture)}


def choices_file(folder, name, suffix='.jpg'):
    """A Choices file's latest version in a mirror folder (`NAME-vNN.jpg`: a background; `.mp3`: a track)."""
    import re
    found = [(int(m.group(1)), p) for p in Path(folder).glob(f'{name}-v*{suffix}')
             if (m := re.fullmatch(re.escape(name) + r'-v(\d+)' + re.escape(suffix), p.name))]
    if not found:
        raise FileNotFoundError(f'{name} is not in {folder}')
    return max(found)[1]


def choices_picture(path, framing=None):
    """A Choices background's bytes: its JPEG as it is, or a panorama's middle screen (CHOICES_SCREEN wide), or its
    `framing` (CHOICES_FRAMINGS)."""
    with Image.open(path) as image:
        if framing is None and image.width <= CHOICES_SCREEN + 2:
            return Path(path).read_bytes()
        picture = image.convert('RGB')
        if framing is not None:
            picture = framed(picture, *framing)
        else:
            left = (image.width - CHOICES_SCREEN) // 2
            picture = picture.crop((left, 0, left + CHOICES_SCREEN, image.height))
        stream = io.BytesIO()
        picture.save(stream, 'JPEG', quality=JPEG_QUALITY)
        return stream.getvalue()


def framed(picture, left, width, sky):
    """`width` columns of a panorama from `left`, as a Choices screen: scaled to CHOICES_SCREEN wide, the rows that leaves
    it short made up by stretching its top `sky` rows, the more the higher (a plain sky; below them nothing changes)."""
    rows = round(picture.height * width / CHOICES_SCREEN)
    extra = rows - picture.height
    strip = picture.crop((left, 0, left + width, picture.height))
    if extra > 0:
        out = Image.new('RGB', (width, rows))
        out.paste(strip, (0, extra))
        top = sky + extra

        def source(y):
            t = y / top                     # 0 at the top, `sky` at the rows left alone, its slope there 1
            return sky * t + extra * (t ** 3 - t ** 2)
        for y in range(top):
            # (each row from the source rows it stands for, between them)
            out.paste(strip.resize((width, 1), Image.BILINEAR, (0, source(y), width, max(source(y + 1), source(y) + 0.01))),
                      (0, y))
        strip = out
    return strip.resize((CHOICES_SCREEN, picture.height), Image.LANCZOS)


def backgrounds(folder=BACKGROUNDS, sd_folder=SD_BACKGROUNDS, choices_folder=CHOICES_BACKGROUNDS):
    """{resource: JPEG bytes} of every background the add-on carries (hss_backgrounds.addon_backgrounds: Choices' with
    `ch:`, SHS HD's plain, an SHS episode's SD one with `sd:`)."""
    folders = {'': folder, 'sd': sd_folder}
    out = {}
    for resource, picture in hss_backgrounds.addon_backgrounds().items():
        source, _, number = picture.partition(':') if ':' in picture else ('', '', picture)
        if source == 'ch':
            out[resource] = choices_picture(choices_file(choices_folder, number), CHOICES_FRAMINGS.get(number))
            continue
        stream = io.BytesIO()
        Image.open(Path(folders[source]) / f'{number}.png').convert('RGB').save(stream, 'JPEG', quality=JPEG_QUALITY)
        out[resource] = stream.getvalue()
    return out


def portraits(game, keys, progress=None):
    """{resource: PNG bytes} of every bank, SD and HD."""
    art = hss_art.Art.of(game)
    table = hss_art.LookTable(art.looks, game.cast(), keys.generics, hss.generic_gender, keys.pick_looks)
    out = {}
    for n, (key, _, look) in enumerate(table.entries):
        base = table.bank(key)
        for i, (sd, hd) in enumerate(art.busts(look)):
            out[base + i], out[base + hss_art.HIRES_OFFSET + i] = sd, hd
        if progress:
            progress(n + 1, len(table.entries), key)
    return out


def ipa_track(ipa, name):
    """One of HSS's own tracks from the HSS 5.4.0 IPA (`name`.caf: AAC, 32 kHz mono, full length; the APK's MP3s are
    24 kbps and cut off near 6 kHz, Choices' copies only the first minute; owner's IPA, 2026-12-03) as MP3 (LAME VBR
    quality 2, the format every player host plays). Only the audio file is read from the IPA."""
    import subprocess
    import tempfile
    import zipfile
    with zipfile.ZipFile(ipa) as archive:
        caf = archive.read(f'Payload/HSS.app/{name}.caf')
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / f'{name}.caf', Path(folder) / f'{name}.mp3'   # (CAF needs a seekable input)
        source.write_bytes(caf)
        subprocess.run(['ffmpeg', '-v', 'error', '-i', str(source), '-c:a', 'libmp3lame', '-q:a', '2', str(target)],
                       capture_output=True, check=True)
        return target.read_bytes()


def music(folder=CHOICES_MUSIC, ipa=HSS_IPA):
    """{resource: MP3 bytes} of the in-episode tracks (hss_music.MUSIC_TRACKS: Choices' by name, `ipa:` HSS's own)."""
    import hss_music
    return {resource: ipa_track(ipa, name[4:]) if name.startswith('ipa:') else
            choices_file(folder, name, '.mp3').read_bytes()
            for resource, name in hss_music.addon_music().items()}


def bubble_art(game):
    """{resource: bytes} of the bubble game's art and sounds (engine hss_bubbles: ART at ART_BASE on as PNG, its three
    backgrounds at BACKGROUND_BASE as JPEG, its two sounds as MP3). HSS's backgrounds are landscape (1136 x 720): each is
    cropped to its middle at the portrait screen's shape and scaled to its 768 x 1024 (owner, 2026-12-05: Portrait fit)."""
    import subprocess
    import tempfile
    from PIL import Image
    from exp_runtime.hss_bubbles import ART, ART_BASE, BACKGROUND_BASE, BACKGROUNDS as COUNT, OWN_FILES, SOUNDS
    import hss_art
    assets = game.apk / 'assets'
    frames = hss_art.Rig.of(game).atlas('education_map.png')
    out = {}
    for index, name in enumerate(ART):
        picture = (Image.open(assets / f'{name}-hd.png').convert('RGBA') if name in OWN_FILES else frames[f'{name}.png'])
        out[ART_BASE + index] = png(picture)
    for index in range(COUNT):
        picture = Image.open(assets / f'bubble_minigame_{index + 1:02d}-hd.png').convert('RGB')
        width = round(picture.height * 768 / 1024)
        left = (picture.width - width) // 2
        picture = picture.crop((left, 0, left + width, picture.height)).resize((768, 1024), Image.LANCZOS)
        data = io.BytesIO()
        picture.save(data, 'JPEG', quality=JPEG_QUALITY)
        out[BACKGROUND_BASE + index] = data.getvalue()
    for sound, resource in SOUNDS.items():
        name = {'good': 'good_1', 'bad': 'bad_2'}[sound]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / f'{name}.mp3'
            subprocess.run(['ffmpeg', '-v', 'error', '-i', str(assets / f'{name}.ogg'), '-c:a', 'libmp3lame', '-q:a', '2',
                            str(target)], capture_output=True, check=True)
            out[resource] = target.read_bytes()
    return out


def build(apk, keys=None, progress=None, background_folder=BACKGROUNDS, sd_folder=SD_BACKGROUNDS,
          choices_folder=CHOICES_BACKGROUNDS, music_folder=CHOICES_MUSIC, ipa=HSS_IPA):
    """The add-on's bytes."""
    from exp_runtime.addon_pack import pack_resources
    game = hss.Game.open(apk)
    keys = keys if keys is not None else hss.StoreKeys.load()
    assets = Path(apk) / 'assets'
    resources = portraits(game, keys, progress)
    resources.update(hss_dialogue_skin.build(apk))
    resources.update(title_look(assets, sd_folder))
    resources.update(icon(apk))
    for resource, name in MUSIC_IPA.items():
        resources[resource] = ipa_track(ipa, name)
    pictures = backgrounds(background_folder, sd_folder, choices_folder)
    resources.update(pictures)
    resources[SLICES] = json.dumps(slices(pictures), separators=(',', ':')).encode()
    tracks = music(music_folder, ipa)
    resources.update(tracks)
    resources.update(bubble_art(game))                  # (revision 38: the bubble game's)
    from addon_help_pages import HELP_ID, help_resources_here
    resources.update(help_resources_here(['hss']))      # (revision 41: the game's Help pages)
    suffix = {hss_dialogue_skin.SPEC: '.json', LOOK: '.json', ICON_SPEC: '.json', SLICES: '.json',
              hss_dialogue_skin.NAME_FACE: '.ttf',
              TITLE_MUSIC: '.mp3', STORY_MUSIC: '.mp3', **{n: '.jpg' for n in pictures}, **{n: '.mp3' for n in tracks},
              **{BUBBLE_BACKGROUND + n: '.jpg' for n in range(3)}, **{n: '.mp3' for n in BUBBLE_SOUNDS.values()},
              HELP_ID: '.json'}
    files = {n: (f'{n}{suffix.get(n, ".png")}', data) for n, data in resources.items()}
    about = {'id': hss.ADDON_ID, 'title': hss.ADDON_TITLE, 'revision': hss.ADDON_REVISION, 'pack': hss.PACK_ID}
    data, _, _ = pack_resources(json.dumps(about).encode(), files, json.dumps(manifest(game), separators=(',', ':')).encode())
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--apk', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--backgrounds', default=str(BACKGROUNDS), help="the SHS background catalogue's bg-hd folder")
    parser.add_argument('--sd-backgrounds', default=str(SD_BACKGROUNDS), help='its bg-sd folder')
    parser.add_argument('--choices-backgrounds', default=str(CHOICES_BACKGROUNDS),
                        help="the Choices mirror's assets/backgrounds/large folder")
    parser.add_argument('--choices-music', default=str(CHOICES_MUSIC), help="the Choices mirror's assets/music folder")
    parser.add_argument('--hss-ipa', default=str(HSS_IPA), help="HSS 5.4.0's IPA (its own two tracks)")
    args = parser.parse_args(argv)
    data = build(args.apk, progress=lambda n, total, key: print(f'\r  portraits {n}/{total}', end='', flush=True),
                 background_folder=args.backgrounds, sd_folder=args.sd_backgrounds,
                 choices_folder=args.choices_backgrounds, music_folder=args.choices_music, ipa=args.hss_ipa)
    Path(args.out).write_bytes(data)
    print(f'\nwrote {args.out} ({len(data) / 2 ** 20:.1f} MB)')


if __name__ == '__main__':
    main()
