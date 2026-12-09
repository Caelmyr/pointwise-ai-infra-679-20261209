"""Bounded capture and selection on both detectors."""
from bisect import bisect_left, bisect_right
import re
from .contracts import MAX_EVENTS, MAX_TICK
from .contracts import RecordError
from dataclasses import dataclass

_NAME = re.compile(r'[A-Za-z0-9][_.a-zA-Z0-9-]{0,47}\Z')


@dataclass(frozen=True, slots=True)
class Trigger:
    id: str
    time: int
    opening: int
    closing: int

    def encode(self):
        return [self.id, self.time, self.opening, self.closing]


@dataclass(frozen=True, slots=True)
class Arrival:
    id: str
    time: int

    def encode(self):
        return [self.id, self.time]


@dataclass(frozen=True, slots=True)
class Capture:
    triggers: tuple[Trigger, ...]
    arrivals: tuple[Arrival, ...]

    @classmethod
    def decode(cls, primary, secondary):
        if not isinstance(primary, list) or not 1 <= len(primary) <= MAX_EVENTS:
            raise RecordError('event count outside instrument capacity')
        if not isinstance(secondary, list) or not 1 <= len(secondary) <= MAX_EVENTS:
            raise RecordError('event count outside instrument capacity')
        triggers = []
        seen = set()
        name_match = _NAME.fullmatch
        for row in primary:
            if not isinstance(row, list) or len(row) != 4:
                raise RecordError('wrong number of event fields')
            identity = row[0]
            if not isinstance(identity, str) or name_match(identity) is None:
                raise RecordError('invalid identifier')
            if identity in seen:
                raise RecordError('duplicate event identifier')
            seen.add(identity)
            time_value, opening, closing = row[1], row[2], row[3]
            for value in (time_value, opening, closing):
                if type(value) is not int or not 0 <= value <= MAX_TICK:
                    raise RecordError('tick outside instrument range')
            if opening > closing:
                raise RecordError('range ends before it starts')
            triggers.append(Trigger(identity, time_value, opening, closing))
        arrivals = []
        seen.clear()
        for row in secondary:
            if not isinstance(row, list) or len(row) != 2:
                raise RecordError('wrong number of event fields')
            identity = row[0]
            if not isinstance(identity, str) or name_match(identity) is None:
                raise RecordError('invalid identifier')
            if identity in seen:
                raise RecordError('duplicate event identifier')
            seen.add(identity)
            time_value = row[1]
            if type(time_value) is not int or not 0 <= time_value <= MAX_TICK:
                raise RecordError('tick outside instrument range')
            arrivals.append(Arrival(identity, time_value))
        return cls(tuple(sorted(triggers, key=lambda event: (event.time, event.id))),
                   tuple(sorted(arrivals, key=lambda event: (event.time, event.id))))

    @classmethod
    def restore(cls, primary, secondary):
        """Rebuild a capture whose rows were already validated on first store."""
        triggers = tuple(Trigger(row[0], row[1], row[2], row[3]) for row in primary)
        arrivals = tuple(Arrival(row[0], row[1]) for row in secondary)
        return cls(tuple(sorted(triggers, key=lambda row: (row.time, row.id))),
                   tuple(sorted(arrivals, key=lambda row: (row.time, row.id))))

    def encode(self):
        return {'triggers': [row.encode() for row in self.triggers],
                'arrivals': [row.encode() for row in self.arrivals]}

    def scope(self, trigger_range, arrival_range):
        first, last = trigger_range
        opening, closing = arrival_range
        trigger_times = _last_trigger_times(self)
        arrival_times = _last_arrival_times(self)
        lo = bisect_left(trigger_times, first)
        hi = bisect_right(trigger_times, last)
        alo = bisect_left(arrival_times, opening)
        ahi = bisect_right(arrival_times, closing)
        return self.triggers[lo:hi], self.arrivals[alo:ahi]


_TRIGGER_CAPTURE = None
_TRIGGER_TIMES = None
_ARRIVAL_CAPTURE = None
_ARRIVAL_TIMES = None


def _last_trigger_times(capture):
    global _TRIGGER_CAPTURE, _TRIGGER_TIMES
    if _TRIGGER_CAPTURE is not capture:
        _TRIGGER_CAPTURE = capture
        _TRIGGER_TIMES = tuple(event.time for event in capture.triggers)
    return _TRIGGER_TIMES


def _last_arrival_times(capture):
    global _ARRIVAL_CAPTURE, _ARRIVAL_TIMES
    if _ARRIVAL_CAPTURE is not capture:
        _ARRIVAL_CAPTURE = capture
        _ARRIVAL_TIMES = tuple(event.time for event in capture.arrivals)
    return _ARRIVAL_TIMES


def channel(value):
    if value not in ('primary', 'secondary'):
        raise RecordError('channel must be primary or secondary')
    return value


def find(capture, side, identity):
    events = capture.triggers if side == 'primary' else capture.arrivals
    found = next((event for event in events if event.id == identity), None)
    if found is None:
        return None
    record = {'id': found.id, 'tick': found.time}
    if side == 'primary':
        record['gate'] = [found.opening, found.closing]
    return record


def range_usage(capture):
    return {'primary': {'first_tick': capture.triggers[0].time, 'last_tick': capture.triggers[-1].time,
                        'events': len(capture.triggers)},
            'secondary': {'first_tick':capture.arrivals[0].time, 'last_tick':capture.arrivals[-1].time,
                          'events':len(capture.arrivals)}}
