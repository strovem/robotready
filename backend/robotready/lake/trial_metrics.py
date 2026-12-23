"""Best-effort, local aggregate measurements. No path or image identifiers."""
import os
import sys

from .inventory import files


def peak_mib():
    """Peak resident memory of this Python process before starting Studio."""
    try:
        if os.name == "nt":
            import ctypes as c
            from ctypes import wintypes as w

            class Counters(c.Structure):
                _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD),
                            ("PeakWorkingSetSize", c.c_size_t), ("remaining", c.c_size_t * 7)]

            current = c.windll.kernel32.GetCurrentProcess
            current.restype = w.HANDLE
            query = c.windll.psapi.GetProcessMemoryInfo
            query.argtypes = (w.HANDLE, c.POINTER(Counters), w.DWORD)
            query.restype = w.BOOL
            data = Counters(cb=c.sizeof(Counters))
            if query(current(), c.byref(data), data.cb):
                return data.PeakWorkingSetSize / 1048576
        elif sys.platform in ("linux", "darwin"):
            import resource
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            return peak / (1048576 if sys.platform == "darwin" else 1024)
    except (AttributeError, ImportError, OSError):
        pass
    return None


def results_mib(home):
    try:
        return sum(path.stat().st_size for path in files(home)) / 1048576
    except OSError:
        return None
