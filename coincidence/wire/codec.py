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


def write_reply(sink, reply):
    """Encode one reply without materializing a frame-sized string.

    A sheet read can contain two full pair lists, so a plain ``json.dumps``
    would hold the whole serialized frame next to the decoded objects.
    Encoding field by field keeps only one small chunk live at a time while
    emitting byte-identical compact JSON.
    """
    encoder = json.JSONEncoder(separators=(',', ':'))

    def emit(value):
        for chunk in encoder.iterencode(value):
            sink.write(chunk)

    if not isinstance(reply, dict):
        emit(reply)
        sink.write('\n')
        return
    sink.write('{')
    first = True
    for key, value in reply.items():
        if not first:
            sink.write(',')
        first = False
        emit(key)
        sink.write(':')
        emit(value)
    sink.write('}\n')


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
        write_reply(sink, reply)
        sink.flush()
