"""The tests' one QApplication (the Creator's windows), and its windows let go before PySide's own shutdown.

The tests close their editors and dialogs but leave them to Python. At exit PySide's shutdown destroys the application
and visits every wrapper left, deleting children their parents had already deleted: CI's Linux and macOS runners
aborted there (a double free, QWidget's destructor), Windows' with an access violation, every run from 2026-11-30, after
all the tests had passed. Deleting every top-level widget first, through Qt, lets Qt invalidate their wrappers in order.
"""
import atexit

_registered = []


def qt_app():
    """The QApplication (made once), with release_widgets registered to run before PySide's shutdown."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    if not _registered:
        atexit.register(release_widgets)            # (registered after PySide's own, so it runs before it)
        _registered.append(True)
    return app


def release_widgets():
    try:
        import shiboken6
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return
    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        if shiboken6.isValid(widget):
            shiboken6.delete(widget)                # (not close(): an editor left unsaved would ask, and wait)
    app.processEvents()
