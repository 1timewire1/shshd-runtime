"""Cyclic garbage that one module's code leaves, ignoring what other threads leave meanwhile.

A bare ``gc.collect() == 0`` also counts cycles from threads earlier tests left running (a Linux runner found 42 such
objects once), so these checks keep only the garbage functions that module defined: a recursive closure's
function <-> cell cycle (ROADMAP 9.24) always holds one.
"""
import gc
import types


def module_cycles(module_file, run):
    """Run ``run`` with the collector off, then return the garbage functions defined in ``module_file``."""
    gc.collect()
    debug = gc.get_debug()
    gc.disable()
    try:
        run()
        gc.set_debug(gc.DEBUG_SAVEALL)
        gc.collect()
        return [found.__code__.co_name for found in gc.garbage
                if isinstance(found, types.FunctionType) and found.__code__.co_filename == module_file]
    finally:
        gc.set_debug(debug)
        gc.garbage.clear()
        gc.enable()
