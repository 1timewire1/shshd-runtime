"""Stage only owned runtime sources, optionally build the APK: debug, a release signed with the release key, or an unsigned one
to sign afterwards (--sign), away from the build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

try:
    from .mobile_notices import unnamed
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from mobile_notices import unnamed

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ('formats', 'engine', 'player', 'shs', 'cod')
# The release key's certificate, by its SHA-256 digest (public: every signed APK shows it).
CERTIFICATE = ROOT / 'android/release-certificate.sha256'


def prepare_recipe_cache(storage):
    """Keep compiled dependencies, rebuilding only changed custom recipes."""
    storage = Path(storage)
    marker = storage / '.shshd-recipes.json'
    try:
        previous = json.loads(marker.read_text())
    except (FileNotFoundError, ValueError):
        previous = {}
    current = {}
    changed = False
    for name, module in (('android', 'android'), ('pygame_ce', 'pygame'), ('Pillow', 'PIL'), ('libarchive', None)):
        recipe = ROOT / 'android/recipes' / name
        digest = hashlib.sha256()
        for path in sorted(recipe.rglob('*.py')):
            digest.update(path.relative_to(recipe).as_posix().encode())
            digest.update(path.read_bytes())
        current[name] = digest.hexdigest()
        if previous.get(name) == current[name]:
            continue
        changed = True
        builds = storage / 'build/other_builds'
        for directory in builds.glob(name + '*'):
            if directory.name == name or directory.name.startswith(name + '-'):
                shutil.rmtree(directory)
        installs = storage / 'build/python-installs/shshd'
        for arch in installs.glob('*') if module is not None else ():     # a native library has no Python module
            if arch.is_dir():
                shutil.rmtree(arch / module, ignore_errors=True)
        print(f'Custom Android recipe will rebuild: {name}', flush=True)
    if changed:
        shutil.rmtree(storage / 'dists/shshd', ignore_errors=True)
    storage.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps(current, sort_keys=True) + '\n')


def libarchive_notices():
    """The APK carries libarchive for RAR import (android/recipes/libarchive): its notices, as the desktop builds'
    (tools/build_rar.py downloads the pinned release once and checks it)."""
    sys.path.insert(0, str(ROOT / 'tools'))
    from build_rar import license_text
    return license_text()


def stage(destination):
    destination = Path(destination).resolve()
    # Never let --source-dir wipe arbitrary data. Staging is an owned build path.
    build_root = (ROOT / 'build/android').resolve()
    if not destination.is_relative_to(build_root) or destination == build_root:
        raise ValueError('Source staging must be a subdirectory of build/android')
    shutil.rmtree(destination, ignore_errors=True)
    destination.mkdir(parents=True)
    shutil.copy2(ROOT / 'android/main.py', destination / 'main.py')
    for component in COMPONENTS:
        source = ROOT / 'packages' / component / 'src'
        for path in sorted((source / 'exp_runtime').rglob('*')):
            if not path.is_file() or path.is_symlink() or '__pycache__' in path.parts:
                continue
            if path.suffix != '.py' and path.relative_to(source).as_posix() != 'exp_runtime/assets/kiwi.svg':
                continue
            target = destination / path.relative_to(source)
            if target.exists():
                raise ValueError(f'Duplicate namespace owner: {target}')
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    # Embedded Python does not run pip for the runtime: the same distribution record build_ios writes, so
    # app_info.runtime_version (the About page, the update check) knows this build's version.
    version = project_version()
    record = destination / f'shshd_runtime-{version}.dist-info'
    record.mkdir()
    (record / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: shshd-runtime\nVersion: {version}\n')
    licenses = destination / 'licenses'
    licenses.mkdir()
    shutil.copy2(ROOT / 'LICENSE', licenses / 'runtime-MIT.txt')
    for component in COMPONENTS:
        shutil.copy2(ROOT / 'packages' / component / 'LICENSE', licenses / f'{component}-MIT.txt')
    (licenses / 'libarchive-LICENSE.txt').write_text(libarchive_notices(), encoding='utf-8')
    shutil.copy2(ROOT / 'android/THIRD_PARTY_NOTICES.txt', destination / 'THIRD_PARTY_NOTICES.txt')
    manifest = {p.relative_to(destination).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(destination.rglob('*')) if p.is_file()}
    (destination / 'source-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return destination


ARCHES = ('arm64-v8a', 'x86_64')     # phones, and the x86-64 emulator images


# The iOS app's icon background (build_ios.icons) and its plain launch screen.
ICON_BACKGROUND = (243, 244, 247)
SAFE_ZONE = 66 / 108                    # an adaptive icon's foreground keeps its art in the middle 66 of 108 dp


def project_version():
    sys.path.insert(0, str(ROOT / 'tools'))
    from components import check_versions
    return check_versions(ROOT)


def render_icons(directory):
    """The launcher icon as the iOS app's (build_ios.icons): the authored kiwi.svg on its light background, as a
    square icon and as an adaptive icon's two layers (the kiwi inside the safe zone, over that background); and the
    plain launch screen. Never a player's artwork, nor python-for-android's own Kivy logo."""
    os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
    import pygame
    directory.mkdir(parents=True, exist_ok=True)
    source = str(ROOT / 'packages/player/src/exp_runtime/assets/kiwi.svg')
    square = pygame.Surface((1024, 1024))
    square.fill(ICON_BACKGROUND)
    square.blit(pygame.image.load_sized_svg(source, (1024, 1024)), (0, 0))
    pygame.image.save(square, str(directory / 'icon.png'))
    foreground = pygame.Surface((1024, 1024), pygame.SRCALPHA)
    side = round(1024 * SAFE_ZONE)
    foreground.blit(pygame.image.load_sized_svg(source, (side, side)), ((1024 - side) // 2,) * 2)
    pygame.image.save(foreground, str(directory / 'icon_foreground.png'))
    background = pygame.Surface((1024, 1024))
    background.fill(ICON_BACKGROUND)
    pygame.image.save(background, str(directory / 'icon_background.png'))
    return directory


def version_code(version):
    """Android's own number for a build, which must grow with every release or the phone refuses the update. It is what
    python-for-android made for every build up to v1.2.2 ("10", its lowest Android version 24, two digits a part:
    1.2.2 is 102410202), given here because it would drop if --ndk-api ever did (audit BLD-1)."""
    parts = version.split('.')
    if len(parts) != 3 or not all(part.isascii() and part.isdigit() and int(part) < 100 for part in parts):
        raise ValueError(f'{version}: the Android version number takes three parts, each under 100')
    return 102400000 + sum(int(part) * place for part, place in zip(parts, (10000, 100, 1)))


def build_command(source, sdk, ndk, arches=ARCHES, icons=None, version=None, release=False, sign=True):
    return [sys.executable, '-m', 'pythonforandroid.toolchain', 'apk',
            '--bootstrap=sdl2', '--dist-name=shshd', *(f'--arch={arch}' for arch in arches),
            '--requirements=python3,pygame_ce,pillow,pyjnius,android,libbz2,liblzma,libarchive',
            f'--local-recipes={ROOT / "android/recipes"}',
            f'--private={source}', f'--storage-dir={ROOT / "build/android/p4a"}',
            f'--sdk-dir={sdk}', f'--ndk-dir={ndk}', '--android-api=35', '--ndk-api=24',
            # The iOS app's name and identifier; the project's version, and Android's number for it.
            '--package=org.shshd.runtime', '--name=SHSHD Runtime', f'--version={version or project_version()}',
            f'--numeric-version={version_code(version or project_version())}',
            # Portrait first; landscape for the side panels (platforms/android.py, OrientationBridge).
            '--orientation=portrait', '--orientation=landscape', '--orientation=landscape-reverse',
            # VIBRATE: General's Vibration, the phone's own vibrator (platforms/android.Host.find_vibrator). The Wi-Fi and
            # network states and the multicast lock: Sync Devices (sync_flow.py; Host.hold_multicast).
            f'--add-source={ROOT / "android/java"}', '--permission=INTERNET', '--permission=VIBRATE',
            '--permission=ACCESS_WIFI_STATE', '--permission=ACCESS_NETWORK_STATE',
            '--permission=CHANGE_WIFI_MULTICAST_STATE',
            # A release build is signed by python-for-android from the P4A_RELEASE_* environment (signing_env): --sign
            # adds the Gradle signing config that reads it (without it, shshd-release-unsigned).
            *((('--release', '--sign') if sign else ('--release',)) if release else ('--debug',)),
            *((f'--icon={icons / "icon.png"}', f'--icon-fg={icons / "icon_foreground.png"}',
               f'--icon-bg={icons / "icon_background.png"}', f'--presplash={icons / "icon_background.png"}',
               '--presplash-color=#{:02x}{:02x}{:02x}'.format(*ICON_BACKGROUND)) if icons else ())]


def read_signing(path):
    """The release key from a properties file: keystore (relative to the file), alias, store_password and
    key_password (the store's when absent). One key signs every build that testers install, so an update installs over
    the last; each machine's own debug key did not (a CI build and a local one each needed an uninstall)."""
    path = Path(path)
    values = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip()
    missing = [key for key in ('keystore', 'alias', 'store_password') if not values.get(key)]
    if missing:
        raise ValueError(f'Signing file {path} lacks {", ".join(missing)}')
    keystore = (path.parent / values['keystore']).resolve()
    if not keystore.is_file():
        raise ValueError(f'Keystore not found: {keystore}')
    return dict(keystore=keystore, alias=values['alias'], store_password=values['store_password'],
                key_password=values.get('key_password') or values['store_password'])


def signing_env(signing):
    """python-for-android's release signing (its Gradle template reads these)."""
    return {'P4A_RELEASE_KEYSTORE': str(signing['keystore']), 'P4A_RELEASE_KEYALIAS': signing['alias'],
            'P4A_RELEASE_KEYSTORE_PASSWD': signing['store_password'],
            'P4A_RELEASE_KEYALIAS_PASSWD': signing['key_password']}


def apksigner(sdk):
    """The newest build-tools' apksigner."""
    tools = sorted(Path(sdk).glob('build-tools/*/apksigner'), key=lambda p: [int(n) for n in p.parent.name.split('.')
                                                                            if n.isdigit()])
    if not tools:
        raise RuntimeError(f'No apksigner under {sdk}/build-tools')
    return str(tools[-1])


def resign(apk, signing, sdk):
    """`apk` signed with the release key: a debug build stays debuggable for development and installs over a tester's
    release build. Passwords go through the environment, not the command line."""
    tool = apksigner(sdk)
    env = dict(os.environ, SHSHD_STORE_PASSWORD=signing['store_password'], SHSHD_KEY_PASSWORD=signing['key_password'])
    subprocess.run([tool, 'sign', '--ks', str(signing['keystore']), '--ks-key-alias', signing['alias'],
                    '--ks-pass', 'env:SHSHD_STORE_PASSWORD', '--key-pass', 'env:SHSHD_KEY_PASSWORD', str(apk)],
                   env=env, check=True)
    subprocess.run([tool, 'verify', str(apk)], check=True)


def certificates(apk, sdk):
    """The SHA-256 digests of the certificates `apk` is signed with (Android compares them when it updates an app)."""
    report = subprocess.run([apksigner(sdk), 'verify', '--print-certs', str(apk)], check=True, capture_output=True, text=True)
    return sorted(set(re.findall(r'certificate SHA-256 digest: ([0-9a-f]{64})', report.stdout)))


def checksum(apk):
    apk.with_suffix(apk.suffix + '.sha256').write_text(f'{hashlib.sha256(apk.read_bytes()).hexdigest()}  {apk.name}\n')


def sign_release(unsigned, signing, sdk):
    """The unsigned release build `unsigned` signed as `shshd-release-<version>.apk`, which takes its place. Refused, and
    nothing left behind, unless the certificate is the one every earlier build carries: another could not install over
    them (a fork with a key of its own puts its certificate's digest in CERTIFICATE)."""
    unsigned = Path(unsigned)
    if '-unsigned' not in unsigned.name:
        raise ValueError(f'{unsigned.name} is not an unsigned release build')
    signed = unsigned.with_name(unsigned.name.replace('-unsigned', '', 1))
    shutil.copy2(unsigned, signed)
    try:
        resign(signed, signing, sdk)
        found, expected = certificates(signed, sdk), CERTIFICATE.read_text().split()
        if found != expected:
            raise ValueError(f'The APK is signed with certificate {", ".join(found) or "none"}, not {", ".join(expected)} '
                             f'({CERTIFICATE.name}): it could not install over the builds players have')
    except BaseException:
        signed.unlink()
        raise
    finally:
        signed.with_suffix(signed.suffix + '.idsig').unlink(missing_ok=True)      # (apksigner's v4 signature, for adb only)
    checksum(signed)
    for path in (unsigned, unsigned.with_suffix(unsigned.suffix + '.sha256')):
        path.unlink(missing_ok=True)
    return signed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', action='store_true', help='Compile with the installed Android toolchain')
    parser.add_argument('--arch', action='append', choices=ARCHES,
                        help='An ABI to build (repeatable); default: both, arm64-v8a for devices and x86_64 for the emulator')
    parser.add_argument('--release', action='store_true',
                        help='A release build (not debuggable), signed with --signing: what testers install')
    parser.add_argument('--signing', type=Path,
                        help='The release key (a properties file, see read_signing). With a debug build, the APK is '
                             're-signed with it, so it installs over a release build')
    parser.add_argument('--unsigned', action='store_true', help='Leave the release build for --sign, on its own')
    parser.add_argument('--sign', type=Path, metavar='APK',
                        help='Only sign this unsigned release build with --signing, and check its certificate')
    args = parser.parse_args(argv)
    if args.sign:
        if not args.signing or args.build or args.release or args.unsigned:
            parser.error('--sign takes the APK and --signing only')
        sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
        if not sdk:
            parser.error('Set ANDROID_HOME; see docs/ANDROID_APP.md')
        print(f'APK: {sign_release(args.sign, read_signing(args.signing), sdk)}')
        return
    if args.unsigned and (not args.release or args.signing):
        parser.error('--unsigned goes with --release, and without --signing')
    if args.release and not (args.signing or args.unsigned):
        parser.error('--release needs --signing (or --unsigned, to sign it afterwards): an unsigned release APK does not install')
    signing = read_signing(args.signing) if args.signing else None
    source = stage(ROOT / 'build/android/source')
    print(f'Staged runtime sources: {source}', flush=True)
    if not args.build:
        return
    if platform.system() == 'Linux' and platform.machine() not in ('x86_64', 'AMD64'):
        parser.error('The official Linux Android NDK needs an x86-64 host. Use the Android APK workflow.')
    sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    ndk = os.environ.get('ANDROID_NDK_HOME')
    if not sdk or not ndk:
        parser.error('Set ANDROID_HOME and ANDROID_NDK_HOME; see docs/ANDROID_APP.md')
    prepare_recipe_cache(ROOT / 'build/android/p4a')
    output = ROOT / 'dist/android'
    output.mkdir(parents=True, exist_ok=True)
    icons = render_icons(ROOT / 'build/android/icons')
    env = dict(os.environ, **signing_env(signing)) if args.release and signing else None
    earlier = {path: path.stat().st_mtime_ns for path in output.glob('*.apk')}
    subprocess.run(build_command(source, sdk, ndk, tuple(args.arch or ARCHES), icons, release=args.release,
                                 sign=not args.unsigned),
                   cwd=output, check=True, env=env)
    # This build's APKs only: an earlier build's (the other kind, another version) stays as it was.
    apks = sorted(path for path in output.glob('*.apk') if earlier.get(path) != path.stat().st_mtime_ns)
    if not apks:
        raise RuntimeError('Android toolchain finished without an APK')
    for path in apks:
        if missing := unnamed(path):
            raise RuntimeError(f'{path.name} carries {", ".join(missing)}, which android/THIRD_PARTY_NOTICES.txt does not name '
                               '(tools/mobile_notices.py)')
    if signing is not None and not args.release:
        for path in apks:
            resign(path, signing, sdk)
    for path in apks:
        checksum(path)
        print(f'APK: {path}')


if __name__ == '__main__':
    main()
