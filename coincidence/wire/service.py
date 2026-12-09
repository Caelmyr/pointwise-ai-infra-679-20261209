"""Connect decoded requests to the persistent instrument."""
from coincidence.compute import LagBins, lag_stats
from coincidence.journal import SourcePage, cursor, page_size
from coincidence.pulse import Capture
from coincidence.pulse import RecordError, interval, name
from coincidence.pulse import channel, find, range_usage


def fields(row, names):
    if set(row) != {'op', 'id', *names}:
        raise RecordError('wrong request fields')


def dispatch(row, archive, engine):
    if not isinstance(row, dict):
        raise RecordError('request needs an object')
    op, key = row.get('op'), name(row.get('id'))
    if op == 'capture':
        fields(row, ['triggers', 'arrivals'])
        original = Capture.decode(row['triggers'], row['arrivals'])
        archive.add(key, original)
        return {'captured': key, 'triggers': len(original.triggers), 'arrivals': len(original.arrivals)}
    if op == 'offer':
        fields(row, ['capture', 'primary', 'secondary'])
        scope = interval(row['primary']), interval(row['secondary'])
        pairs = archive.offer(key, name(row['capture']), scope, engine)
        return {'offer': key, 'pairs': pairs}
    if op == 'adopt':
        fields(row, [])
        pairs, replay = archive.adopt(key, engine)
        return {'adopted': key, 'pairs': pairs, 'replay': replay}
    if op == 'read':
        fields(row, [])
        return {'id': key, **archive.require(key)}
    if op == 'source_page':
        fields(row, ['channel','offset','limit'])
        page = SourcePage.decode(row['channel'],row['offset'],row['limit'])
        return {'id':key, **page.read(archive.source(key))}
    if op == 'provenance':
        fields(row, ['channel','event'])
        return {'id':key, **archive.provenance(key,row['channel'],name(row['event']))}
    if op == 'sheet_lags':
        fields(row, [])
        installed = archive.installed_by_sheet(key)
        return {'id':key, 'sheets':{sheet:lag_stats(pairs) for sheet,pairs in installed.items()}}
    if op == 'lag_bins':
        fields(row, ['through'])
        bins = LagBins.decode(row['through'])
        return {'id':key, **bins.measure(archive.require(key)['installed'])}
    if op == 'origins':
        fields(row, [])
        return {'id':key, **range_usage(archive.source(key))}
    if op == 'origin':
        fields(row, ['channel','event'])
        return {'id':key, 'event':find(archive.source(key),channel(row['channel']),name(row['event']))}
    if op == 'catalog':
        fields(row, ['after','limit'])
        return {'id':key, **archive.catalog(key,cursor(row['after']),page_size(row['limit']))}
    if op == 'lags':
        fields(row, [])
        installed = archive.require(key)['installed']
        return {'id':key, 'adopted':installed is not None, **lag_stats(installed)}
    if op == 'audit':
        fields(row, [])
        return {'id':key, **archive.audit(key)}
    if op == 'witness':
        fields(row, ['trigger'])
        return {'id': key, 'pair': archive.witness(key, name(row['trigger']))}
    raise RecordError('unknown operation')
