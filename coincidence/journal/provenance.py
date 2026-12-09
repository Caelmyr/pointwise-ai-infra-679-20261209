"""Resolve a raw event to all already adopted matches in the capture."""
import json

from coincidence.pulse import RecordError, channel, find


def expand(record):
    trigger, arrival, primary, secondary = record
    return {'trigger': trigger, 'arrival': arrival, 'primary': primary,
            'secondary': secondary, 'lag': secondary - primary}


def inspect(db, capture_key, capture, side, identity):
    checked_side = channel(side)
    original = find(capture, checked_side, identity)
    if original is None:
        raise RecordError('unknown pulse on the requested channel')
    field = {'primary': 0, 'secondary': 1}[checked_side]
    query = '''SELECT docket.id, entry.value
               FROM docket
               JOIN pairset ON pairset.id = docket.installed
               JOIN json_each(pairset.data) AS entry
               ON json_extract(entry.value, ?) = ?
               WHERE docket.capture=? AND docket.installed IS NOT NULL
               ORDER BY docket.id, entry.key'''
    key = '$[' + str(field) + ']'
    links = [{'offer': sheet, 'pair': expand(json.loads(pair))}
             for sheet, pair in db.execute(query, (key, identity, capture_key))]
    return {'source': original, 'adoptions': links}


def reverse_lags(db, capture_key):
    query = '''SELECT docket.id, entry.value
               FROM docket
               JOIN pairset ON pairset.id = docket.installed
               JOIN json_each(pairset.data) AS entry
               WHERE docket.capture=? AND docket.installed IS NOT NULL
               ORDER BY docket.id, entry.key'''
    by_sheet = {}
    for key, observation in db.execute(query, (capture_key,)):
        by_sheet.setdefault(key, []).append(expand(json.loads(observation)))
    return by_sheet
