"""Resolve a raw event to all already adopted matches in the capture."""
import json

from coincidence.pulse import RecordError, channel, find


def inspect(db, capture_key, capture, side, identity):
    checked_side = channel(side)
    original = find(capture,checked_side,identity)
    if original is None:
        raise RecordError('unknown pulse on the requested channel')
    field = {'primary':'trigger','secondary':'arrival'}[checked_side]
    query = '''SELECT docket.id, entry.value
               FROM docket JOIN json_each(docket.installed) AS entry
               ON json_extract(entry.value, ?) = ?
               WHERE docket.capture=? AND docket.installed IS NOT NULL
               ORDER BY docket.id, entry.key'''
    key = '$.'+field
    links = [{'offer':sheet,'pair':json.loads(pair)} for sheet,pair in db.execute(query,(key,identity,capture_key))]
    return {'source':original,'adoptions':links}


def reverse_lags(db, capture_key):
    query = '''SELECT docket.id, entry.value
               FROM docket JOIN json_each(docket.installed) AS entry
               WHERE docket.capture=? AND docket.installed IS NOT NULL
               ORDER BY docket.id, entry.key'''
    by_sheet = {}
    for key, observation in db.execute(query,(capture_key,)):
        pair = json.loads(observation)
        by_sheet.setdefault(key,[]).append(pair)
    return by_sheet
