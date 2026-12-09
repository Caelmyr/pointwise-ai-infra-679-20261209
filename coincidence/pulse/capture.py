"""Bounded capture and selection on both detectors."""
from .contracts import RecordError
from dataclasses import dataclass

from .contracts import interval, rows, tick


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
        triggers = tuple(Trigger(key, tick(values[0]), *interval(values[1:]))
                         for key, values in rows(primary, 4))
        arrivals = tuple(Arrival(key, tick(values[0])) for key, values in rows(secondary, 2))
        return cls(tuple(sorted(triggers, key=lambda row: (row.time, row.id))),
                   tuple(sorted(arrivals, key=lambda row: (row.time, row.id))))

    def encode(self):
        return {'triggers': [row.encode() for row in self.triggers],
                'arrivals': [row.encode() for row in self.arrivals]}

    def scope(self, trigger_range, arrival_range):
        first, last = trigger_range
        opening, closing = arrival_range
        return (tuple(event for event in self.triggers if first <= event.time <= last),
                tuple(event for event in self.arrivals if opening <= event.time <= closing))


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
