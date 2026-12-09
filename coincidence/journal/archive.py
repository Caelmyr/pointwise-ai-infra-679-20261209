"""Persistent instrument traces, proposals, and installed coincidence sheets."""
from collections import OrderedDict
from contextlib import contextmanager
import json
import sqlite3

from coincidence.pulse import Capture
from coincidence.pulse import RecordError

from .audit import CaptureAudit, Observed
from .listing import list_dockets
from .provenance import inspect, reverse_lags

SCHEMA = '''
CREATE TABLE IF NOT EXISTS capture(id TEXT PRIMARY KEY, source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS docket(id TEXT PRIMARY KEY, capture TEXT NOT NULL REFERENCES capture(id),
        scope TEXT NOT NULL, proposed TEXT NOT NULL, installed TEXT);
'''


def encode(value):
    return json.dumps(value, separators=(',', ':'))


class Archive:
    def __init__(self, path=None):
        self._sources = OrderedDict()
        self.db = sqlite3.connect(path or ':memory:', isolation_level=None)
        self.db.execute('PRAGMA foreign_keys = ON')
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    @contextmanager
    def change(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def add(self, key, capture):
        with self.change():
            if self.db.execute('SELECT 1 FROM capture WHERE id=?', (key,)).fetchone():
                raise RecordError('capture already exists')
            self.db.execute('INSERT INTO capture VALUES (?, ?)', (key, encode(capture.encode())))

    def source(self, key):
        if key in self._sources:
            self._sources.move_to_end(key)
            return self._sources[key]
        result = self.db.execute('SELECT source FROM capture WHERE id=?', (key,)).fetchone()
        if result is None:
            raise RecordError('unknown capture')
        row = json.loads(result[0])
        capture = Capture.decode(row['triggers'], row['arrivals'])
        self._sources[key] = capture
        if len(self._sources) > 2:
            self._sources.popitem(last=False)
        return capture

    def offer(self, key, capture, scope, engine):
        with self.change():
            if self.db.execute('SELECT 1 FROM docket WHERE id=?', (key,)).fetchone():
                raise RecordError('offer already exists')
            proposed = engine.match(*self.source(capture).scope(*scope))
            self.db.execute('INSERT INTO docket VALUES (?, ?, ?, ?, NULL)',
                            (key, capture, encode(scope), encode(proposed)))
        return proposed

    def require(self, key):
        row = self.db.execute('SELECT capture,scope,proposed,installed FROM docket WHERE id=?', (key,)).fetchone()
        if row is None:
            raise RecordError('unknown offer')
        source, scope, proposed, installed = row
        return {'capture': source, 'scope': json.loads(scope), 'proposed': json.loads(proposed),
                'installed': None if installed is None else json.loads(installed)}

    def adopt(self, key, engine):
        with self.change():
            row = self.require(key)
            if row['installed'] is not None:
                return row['installed'], True
            pairs = row['proposed']
            self.db.execute('UPDATE docket SET installed=? WHERE id=?', (encode(pairs), key))
        return pairs, False

    def witness(self, key, trigger):
        row = self.require(key)
        if row['installed'] is None:
            return None
        return next((pair for pair in row['installed'] if pair['trigger'] == trigger), None)

    def audit(self, capture):
        audit = CaptureAudit(self.source(capture))
        sql = 'SELECT id,scope,installed FROM docket WHERE capture=? AND installed IS NOT NULL ORDER BY rowid'
        for key, raw_scope, raw_pairs in self.db.execute(sql,(capture,)):
            scope = json.loads(raw_scope)
            for record in json.loads(raw_pairs):
                audit.record(Observed.decode(key,record),scope)
        return audit.report()

    def catalog(self, capture, after, limit):
        if not self.db.execute('SELECT 1 FROM capture WHERE id=?',(capture,)).fetchone():
            raise RecordError('unknown capture')
        return list_dockets(self.db,capture,after,limit)

    def provenance(self, capture, side, identity):
        return inspect(self.db, capture, self.source(capture), side, identity)

    def installed_by_sheet(self, capture):
        self.source(capture)
        return reverse_lags(self.db,capture)
