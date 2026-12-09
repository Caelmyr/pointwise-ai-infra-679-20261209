"""Return measured pairs from a specified range of the captured pulse trains."""
import ctypes as ct
from pathlib import Path

from .pair import Pair


class NativeTrigger(ct.Structure):
    _fields_ = [('time', ct.c_uint64), ('opening', ct.c_uint64), ('closing', ct.c_uint64)]


class MatchEngine:
    def __init__(self, library=None):
        path = Path(library) if library else Path(__file__).with_name('kernel.so')
        self._library = ct.CDLL(str(path.resolve()))
        self._select = self._library.match_pulses
        self._select.argtypes = (ct.POINTER(NativeTrigger), ct.c_size_t,
                                 ct.POINTER(ct.c_uint64), ct.c_size_t, ct.POINTER(ct.c_int32))
        self._select.restype = None

    def match(self, triggers, arrivals):
        if not triggers or not arrivals:
            return []
        encoded = (NativeTrigger * len(triggers))(*(NativeTrigger(t.time, t.opening, t.closing) for t in triggers))
        times = (ct.c_uint64 * len(arrivals))(*(arrival.time for arrival in arrivals))
        indices = (ct.c_int32 * len(triggers))()
        self._select(encoded, len(triggers), times, len(arrivals), indices)
        return [Pair.from_events(event, arrivals[index]).encode()
                for event, index in zip(triggers, indices) if index >= 0]
