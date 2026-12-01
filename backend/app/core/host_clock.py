"""Clocks that tell active time apart from time the host spent suspended, and a wake lock.

Why this exists (24 Nov 2026 live evaluation): one Mentor answer measured 7,451.3 s. The
Windows Kernel-Power log shows the laptop entered Modern Standby (idle timeout) at 16:06:04
while the request was in flight and resumed at 18:09:50 (7,426 s). Ollama, whose Go clock
excludes sleep, reported 24.6 s for the same request. Python's perf_counter (Windows QPC)
includes sleep, so the wall-clock figure was real but the engine was not slow.

- wall_seconds():   elapsed time including any suspension (what a waiting user experiences).
- active_seconds(): elapsed time excluding suspension (what the engine and network consumed).
- keep_awake():     asks the OS not to idle-sleep while inference is in flight. Windows only;
                    elsewhere a no-op (servers do not idle-suspend).

The difference wall - active is reported as host-suspended time; it is never subtracted from
reported latency.
"""
import contextlib
import ctypes
import sys
import threading
import time

_WINDOWS = sys.platform == 'win32'

if _WINDOWS:
    _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _unbiased = ctypes.c_ulonglong()

    def active_seconds():
        # QueryUnbiasedInterruptTime: 100 ns units, excludes time spent in sleep/hibernate/standby.
        _kernel32.QueryUnbiasedInterruptTime(ctypes.byref(_unbiased))
        return _unbiased.value / 10_000_000

    def wall_seconds():
        return time.perf_counter()   # QueryPerformanceCounter: includes suspension
else:
    def active_seconds():
        return time.monotonic()      # CLOCK_MONOTONIC (Linux) / mach_absolute_time (macOS): excludes suspension

    _BOOTTIME = getattr(time, 'CLOCK_BOOTTIME', None)

    def wall_seconds():
        return time.clock_gettime(_BOOTTIME) if _BOOTTIME is not None else time.monotonic()


ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
_holders = threading.local()


@contextlib.contextmanager
def keep_awake():
    """Hold a system (and display) execution request on this thread for the duration.

    On Modern Standby laptops an idle display timeout is what enters standby, so the display
    request is needed as well as the system request. Nested use on one thread is counted."""
    if not _WINDOWS:
        yield
        return
    depth = getattr(_holders, 'depth', 0)
    if depth == 0:
        _kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
    _holders.depth = depth + 1
    try:
        yield
    finally:
        _holders.depth -= 1
        if _holders.depth == 0:
            _kernel32.SetThreadExecutionState(ES_CONTINUOUS)


class Stopwatch:
    """Wall and active elapsed time from one start point."""

    def __init__(self):
        self.wall_start = wall_seconds()
        self.active_start = active_seconds()

    def wall(self):
        return wall_seconds() - self.wall_start

    def active(self):
        return active_seconds() - self.active_start

    def suspended(self):
        # Clock granularity differs slightly; ignore sub-second noise.
        gap = self.wall() - self.active()
        return gap if gap >= 1.0 else 0.0
