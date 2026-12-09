"""Bounded UTF-8 framing and response encoding."""
import json
import sqlite3

from coincidence.compute import LagError
from coincidence.pulse import RecordError

MAX_FRAME = 8 * 1024 * 1024


def incoming(stream):
    while raw := stream.readline(MAX_FRAME + 1):
        if len(raw) <= MAX_FRAME:
            if raw.strip():
                yield raw
            continue
        while raw and not raw.endswith(b'\n'):
            raw = stream.readline(MAX_FRAME + 1)
        yield None


def unique(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise RecordError('repeated field')
    return found


def serve(source, sink, handler):
    for raw in incoming(source):
        try:
            if raw is None:
                raise RecordError('frame exceeds 8 MiB')
            data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
            reply = handler(data)
        except (RecordError, LagError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            reply = {'error': str(exc)}
        except sqlite3.Error:
            reply = {'error': 'archive operation failed'}
        sink.write(json.dumps(reply, separators=(',', ':')) + '\n')
        sink.flush()
