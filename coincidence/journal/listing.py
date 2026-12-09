"""Read concise archive index pages without deserializing every receipt."""
from coincidence.pulse.contracts import RecordError, name


def cursor(value):
    return '' if value == '' else name(value)


def page_size(value):
    if type(value) is not int or not 1 <= value <= 64:
        raise RecordError('page size outside 1 to 64')
    return value


def list_dockets(db, capture, after, limit):
    rows = db.execute('''SELECT id, installed IS NOT NULL FROM docket WHERE capture=? AND id>?
                         ORDER BY id LIMIT ?''', (capture, after, limit+1)).fetchall()
    page = [{'id': key, 'adopted': bool(has_receipt)} for key, has_receipt in rows[:limit]]
    return {'items': page, 'next': page[-1]['id'] if len(rows) > limit else None}
