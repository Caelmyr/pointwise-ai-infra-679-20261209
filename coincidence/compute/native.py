"""Return measured pairs from a specified range of the captured pulse trains.

Each physical pulse may only appear in one pair of a sheet: neither a trigger
nor an arrival can be handed out twice within the same sheet.  Every eligible
relation is an interval (trigger gate) containing a point (arrival tick).

Gates are processed in earliest-deadline order (closing tick, then opening
tick, then trigger position) and each gate claims the earliest still-unused
arrival inside its window.  A disjoint-set successor structure over the
sorted arrival indices turns that claim into an almost constant time step,
so a sheet costs ``O((T + A) log A)`` (the gate ordering itself is
``O(T log T)`` and is computed once per capture and reused).  The sweep stops
as soon as every arrival is paired.
"""
from bisect import bisect_left


def _deadline_order(triggers):
    return sorted((event.closing, event.opening, position, event)
                  for position, event in enumerate(triggers))


def _record(trigger, arrival):
    primary = trigger.time
    secondary = arrival.time
    return {'trigger': trigger.id, 'arrival': arrival.id,
            'primary': primary, 'secondary': secondary, 'lag': secondary - primary}


class MatchEngine:
    def __init__(self):
        # Holds the capture object itself plus its deadline ordering, so the
        # match is exact even if a freed object's id() value gets reused.
        self._gate_capture = None
        self._gate_order = None

    def gates(self, capture):
        """Earliest-deadline gate ordering for a whole capture, computed once."""
        if self._gate_capture is not capture:
            self._gate_capture = capture
            self._gate_order = _deadline_order(capture.triggers)
        return self._gate_order

    def match(self, triggers, arrivals, gates=None):
        if not triggers or not arrivals:
            return []
        if gates is None:
            gates = _deadline_order(triggers)
        arrivals = sorted(arrivals, key=lambda event: (event.time, event.id))
        arrival_count = len(arrivals)
        times = tuple(event.time for event in arrivals)
        # Successor structure with path halving: parent[i] is the next free
        # arrival index at or after i.
        parent = list(range(arrival_count + 1))
        chosen = []
        bisect = bisect_left
        remaining = arrival_count
        for closing, opening, position, trigger in gates:
            if remaining == 0:
                # Every arrival is already paired; no later gate can match.
                break
            index = bisect(times, opening)
            root = index
            while parent[root] != root:
                parent[root] = parent[parent[root]]
                root = parent[root]
            if root < arrival_count and times[root] <= closing:
                chosen.append((position, _record(trigger, arrivals[root])))
                parent[root] = root + 1
                remaining -= 1
        chosen.sort()
        return [pair for _, pair in chosen]

    def rematch(self, capture, scope, used_triggers, used_arrivals):
        """Maximum matching over a scope after other sheets occupied pulses."""
        triggers, arrivals = capture.scope(*scope)
        free_triggers = tuple(event for event in triggers if event.id not in used_triggers)
        free_arrivals = tuple(event for event in arrivals if event.id not in used_arrivals)
        return self.match(free_triggers, free_arrivals)
