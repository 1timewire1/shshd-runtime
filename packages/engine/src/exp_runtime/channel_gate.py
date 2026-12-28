"""Who can switch the test channel on (shshd-runtime; test_channel.py): one test for the channel and for dev-modules
(audit TC-3, TC-5, TC-13; owner, 2026-12-28). Apart from launcher.py, which dev-modules can't replace while it runs."""
import logging
import os
import sys

CHANNEL_PORTS = range(1024, 65536)


def on_android():
    return 'ANDROID_ARGUMENT' in os.environ         # (python-for-android's, set before Python starts)


def debuggable():
    """Whether this Android app was built as a debug one. Not known: it wasn't."""
    try:
        from jnius import autoclass
        info = autoclass('org.kivy.android.PythonActivity').mActivity.getApplicationInfo()
        return bool(info.flags & 2)                 # ApplicationInfo.FLAG_DEBUGGABLE
    except Exception as error:
        logging.warning('Not known to be a debug build: %s', error)
        return False


def channel_key_port(value):
    """The port the hidden settings key `test_channel` (its `value`) opens the channel on, or None: a phone's or an iPad's
    alone, where an app gets no environment from its launch, and on Android a debug build's. A computer's app takes only the
    variable, which whoever starts it sets."""
    if type(value) is not int or value not in CHANNEL_PORTS or not (sys.platform == 'ios' or on_android()):
        return None
    return value if sys.platform == 'ios' or debuggable() else None


def channel_port(key=None):
    """The port the test channel opens on, or None (off, as every player has it): SHSHD_TEST_CHANNEL's (on Android, a debug
    build's), else the settings key's (channel_key_port)."""
    value = os.environ.get('SHSHD_TEST_CHANNEL', '')
    if not value:
        return channel_key_port(key)
    if not (value.isascii() and value.isdigit() and len(value) <= 5 and int(value) in CHANNEL_PORTS):
        logging.warning('SHSHD_TEST_CHANNEL is not a port from 1024 to 65535: the test channel stays off')
        return None
    return int(value) if not on_android() or debuggable() else None
