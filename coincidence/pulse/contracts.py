"""Original arrivals and the timing limits measured for each trigger."""
import re

MAX_TICK = (1 << 63) - 1
MAX_EVENTS = 32768
ID = re.compile(r'[A-Za-z0-9][_.a-zA-Z0-9-]{0,47}\Z')


class RecordError(ValueError):
    """The request did not describe available instrument data."""


def name(value):
    if not isinstance(value, str) or ID.fullmatch(value) is None:
        raise RecordError('invalid identifier')
    return value


def tick(value):
    if type(value) is not int or not 0 <= value <= MAX_TICK:
        raise RecordError('tick outside instrument range')
    return value


def interval(value):
    if not isinstance(value, list) or len(value) != 2:
        raise RecordError('range needs two ticks')
    first, last = map(tick, value)
    if first > last:
        raise RecordError('range ends before it starts')
    return first, last


def rows(value, size):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_EVENTS:
        raise RecordError('event count outside instrument capacity')
    seen = set()
    for row in value:
        if not isinstance(row, list) or len(row) != size:
            raise RecordError('wrong number of event fields')
        identity = name(row[0])
        if identity in seen:
            raise RecordError('duplicate event identifier')
        seen.add(identity)
        yield identity, row[1:]
