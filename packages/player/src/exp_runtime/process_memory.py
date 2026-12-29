"""How much memory the app uses, for problem reports and the test channel."""
import sys
from pathlib import Path


def process_memory():
    """The process's memory in MB: resident now and its peak, by the platform's own count."""
    out = {}
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.K32GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        if kernel.K32GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            out.update(resident_mb=counters.WorkingSetSize / 2**20, peak_mb=counters.PeakWorkingSetSize / 2**20,
                       committed_mb=counters.PagefileUsage / 2**20)
    elif Path('/proc/self/status').exists():           # Linux, Android
        keys = {'VmRSS': 'resident_mb', 'VmHWM': 'peak_mb', 'VmSwap': 'swapped_mb'}
        for line in Path('/proc/self/status').read_text().splitlines():
            key, _, value = line.partition(':')
            if key in keys and value.strip().endswith('kB'):
                out[keys[key]] = int(value.split()[0]) / 1024
    else:                                               # iOS, macOS
        try:
            import resource
            out['peak_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20     # (bytes on Darwin)
        except (ImportError, OSError):
            pass
        try:
            out.update(_mach_footprint())
        except Exception as error:                      # (a best effort: the peak above still answers)
            out['footprint_error'] = f'{type(error).__name__}: {error}'
    return {key: round(value, 1) if isinstance(value, float) else value for key, value in out.items()}


def _mach_footprint():
    """Darwin's task_info(TASK_VM_INFO): resident, its peak and phys_footprint, the figure Jetsam ends an app by (MB)."""
    import ctypes
    import ctypes.util
    system = ctypes.CDLL(ctypes.util.find_library('System') or '/usr/lib/libSystem.B.dylib')
    task = ctypes.c_uint.in_dll(system, 'mach_task_self_')
    info = (ctypes.c_uint64 * 40)()
    count = ctypes.c_uint(38)                           # TASK_VM_INFO_REV0_COUNT: through phys_footprint
    if system.task_info(task, 22, ctypes.byref(info), ctypes.byref(count)) != 0:     # 22: TASK_VM_INFO
        raise OSError('task_info failed')
    return dict(resident_mb=info[2] / 2**20, resident_peak_mb=info[3] / 2**20, footprint_mb=info[18] / 2**20)
