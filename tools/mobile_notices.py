"""THIRD_PARTY_NOTICES.txt for the Android and iOS apps (audit BLD-7; tools/notices.py is the desktop apps').

Android's is kept in the repository, android/THIRD_PARTY_NOTICES.txt: its libraries are python-for-android's, whose licence
texts are only at hand after a build has unpacked their sources. After a change of the pin in android/build-requirements.txt
or of a recipe, build once and write it again from that build's folder:

    python tools/mobile_notices.py BUILD/p4a --p4a-license LICENSE --lgpl COPYING.LGPLv2.1

`unnamed` lists the libraries of an APK no notice covers; the Android build stops at one. iOS's is written as the bundle is
staged (`ios_notices`), from the licences the embedded Python and Pillow's wheel carry.
"""
import argparse
from pathlib import Path
import re
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / 'android/THIRD_PARTY_NOTICES.txt'
SDL = 'bootstrap_builds/sdl2/jni/'
PYGAME = 'other_builds/pygame_ce/*/pygame_ce/docs/licenses/LICENSE.'
# (name, the APK's libraries it covers, licence, home, its licence files in a python-for-android build folder)
COMPONENTS = (
    ('Python 3.14', ('python3.14', 'python3', 'pythonbin', 'pybundle'), 'PSF-2.0 (Expat: MIT)', 'https://www.python.org/',
     ('other_builds/python3-*/*/python3/LICENSE', 'other_builds/python3-*/*/python3/Modules/expat/COPYING')),
    ('SDL 2', ('SDL2',), 'zlib', 'https://www.libsdl.org/', (PYGAME + 'sdl2.txt',)),
    ('SDL_image 2, with libwebp', ('SDL2_image',), 'zlib; BSD-3-Clause (libwebp)', 'https://github.com/libsdl-org/SDL_image',
     (PYGAME + 'sdl2_image.txt', SDL + 'SDL2_image/external/libwebp/COPYING')),
    ('SDL_mixer 2', ('SDL2_mixer',), 'zlib (its decoders dr_libs, minimp3 and stb_vorbis: public domain)',
     'https://github.com/libsdl-org/SDL_mixer', (PYGAME + 'sdl2_mixer.txt',)),
    ('SDL_ttf 2, with HarfBuzz', ('SDL2_ttf',), 'zlib; MIT-style (HarfBuzz)', 'https://github.com/libsdl-org/SDL_ttf',
     (SDL + 'SDL2_ttf/external/harfbuzz/COPYING',)),
    ('pygame-ce', (), 'LGPL-2.1-or-later; loaded as a library you may replace. Its source: '
     'https://github.com/pygame-community/pygame-ce', 'https://pyga.me/', ('LGPL',)),
    ('Pillow', (), 'MIT-CMU', 'https://python-pillow.github.io/', ('other_builds/Pillow/*/Pillow/LICENSE',)),
    ('FreeType', ('freetype',), 'FreeType License (FTL)', 'https://freetype.org/',
     ('other_builds/freetype/*/freetype/docs/FTL.TXT',)),
    ('libjpeg-turbo', ('jpeg', 'turbojpeg'), 'IJG, BSD-3-Clause and zlib. This software is based in part on the work of the '
     'Independent JPEG Group.', 'https://libjpeg-turbo.org/',
     ('other_builds/jpeg/*/jpeg/LICENSE.md', 'other_builds/jpeg/*/jpeg/README.ijg')),
    ('libpng', ('png16',), 'PNG Reference Library License 2', 'http://www.libpng.org/', ('other_builds/png/*/png/LICENSE',)),
    ('OpenSSL 3', ('crypto', 'ssl'), 'Apache-2.0', 'https://www.openssl.org/',
     ('other_builds/openssl/*/openssl3/LICENSE.txt',)),
    ('libffi', ('ffi',), 'MIT', 'https://sourceware.org/libffi/', ('other_builds/libffi/*/libffi/LICENSE',)),
    ('SQLite', ('sqlite3',), 'public domain', 'https://sqlite.org/', ('other_builds/sqlite3/*/sqlite3/LICENSE.md',)),
    ('bzip2', ('bz2',), 'bzip2-1.0.6', 'https://sourceware.org/bzip2/', ('other_builds/libbz2/*/libbz2/LICENSE',)),
    ('XZ Utils (liblzma)', ('lzma',), '0BSD or public domain (liblzma alone is in the app)', 'https://tukaani.org/xz/',
     ('other_builds/liblzma/*/liblzma/COPYING',)),
    ('libarchive', ('archive',), 'BSD-2-Clause', 'https://libarchive.org/',
     ('other_builds/libarchive/*/libarchive/COPYING',)),
    ('pyjnius', (), 'MIT', 'https://github.com/kivy/pyjnius', ('other_builds/pyjnius*/*/pyjnius/LICENSE',)),
    ('python-for-android', ('main',), 'MIT', 'https://github.com/kivy/python-for-android', ('P4A',)),
)


def header(system):
    return [f'SHSHD Runtime for {system}: third-party notices', '',
            'SHSHD Runtime is free software under its own LICENSE. It is built with the components below, each under its own terms.',
            '']


def section(name, licence, home, texts):
    parts = ['=' * 78, name, f'Licence: {licence}'] + ([f'Home: {home}'] if home else [])
    for text in texts:
        parts += ['', '-' * 78, '\n'.join(line.rstrip() for line in text.strip().splitlines())]
    return parts + ['']


def android_notices(build, p4a_license, lgpl):
    """The text, from a python-for-android build folder (`BUILD/p4a/build`)."""
    build = Path(build)

    def read(pattern):
        found = {'P4A': [p4a_license], 'LGPL': [lgpl]}.get(pattern) or sorted(build.glob(pattern))
        if not found:
            raise FileNotFoundError(f'{pattern} is not in {build}')
        return Path(found[0]).read_text(encoding='utf-8', errors='replace')
    parts = header('Android')
    for name, _, licence, home, files in COMPONENTS:
        parts += section(name, licence, home, [read(pattern) for pattern in files])
    return '\n'.join(parts).rstrip() + '\n'


def unnamed(apk):
    """The native libraries inside `apk` that no component above covers."""
    known = {library for _, libraries, *_ in COMPONENTS for library in libraries}
    with ZipFile(apk) as archive:
        names = {match.group(1) for name in archive.namelist() if (match := re.fullmatch(r'lib/[^/]+/lib(.+)\.so', name))}
    return sorted(names - known)


def ios_notices(bundle):
    """The iOS app's, from its staged bundle: the embedded Python's licence and Pillow's, whose own file holds those of the
    libraries inside its wheel."""
    bundle = Path(bundle)
    python = sorted(bundle.glob('python/lib/python3*/LICENSE.txt'))
    pillow = sorted(bundle.glob('app_packages/[Pp]illow-*.dist-info/licenses/LICENSE'))
    if not python or not pillow:
        raise FileNotFoundError("The bundle lacks Python's or Pillow's licence")
    version = pillow[0].parents[1].name.removesuffix('.dist-info').split('-', 1)[1]
    python_version = python[0].parent.name.removeprefix('python')
    parts = header('iOS')
    parts += section(f'Python {python_version}', 'PSF-2.0', 'https://www.python.org/', [python[0].read_text(encoding='utf-8')])
    parts += section(f'Pillow {version}, with the libraries it bundles', 'MIT-CMU, and as each says below',
                     'https://python-pillow.github.io/', [pillow[0].read_text(encoding='utf-8')])
    return '\n'.join(parts).rstrip() + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path, help="python-for-android's storage folder (it holds `build`)")
    parser.add_argument('--p4a-license', type=Path, required=True, help="python-for-android's own LICENSE")
    parser.add_argument('--lgpl', type=Path, required=True, help='the LGPL 2.1 text (COPYING.LGPLv2.1 of liblzma)')
    args = parser.parse_args(argv)
    ANDROID.write_text(android_notices(args.build / 'build', args.p4a_license, args.lgpl), encoding='utf-8', newline='\n')
    print(f'Notices written to {ANDROID}')


if __name__ == '__main__':
    main()
