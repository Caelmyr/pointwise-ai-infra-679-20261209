"""Persistent instrument traces, proposals, and installed coincidence sheets.

Storage stays compact so the largest legal frame never needs several
full-sized copies in memory at once:

* a capture source is stored as parallel ``triggers``/``arrivals`` arrays;
* pair lists live once in a content-addressed ``pairset`` table and dockets
  only reference them, so forty sheets containing the same pairs cost one
  serialized copy instead of forty;
* a pair row is the compact ``[trigger, arrival, primary, secondary]`` array
  and is expanded to the public dictionary shape (with the signed lag) only
  when a request actually reads it.
"""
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
CREATE TABLE IF NOT EXISTS pairset(id INTEGER PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS docket(id TEXT PRIMARY KEY, capture TEXT NOT NULL REFERENCES capture(id),
        scope TEXT NOT NULL, proposed INTEGER NOT NULL REFERENCES pairset(id),
        installed INTEGER REFERENCES pairset(id));
'''


def encode(value):
    return json.dumps(value, separators=(',', ':'))


def pack_pairs(pairs):
    return json.dumps([[pair['trigger'], pair['arrival'], pair['primary'], pair['secondary']]
                       for pair in pairs], separators=(',', ':'))


def expand_pairs(raw):
    if raw is None:
        return None
    return [{'trigger': trigger, 'arrival': arrival, 'primary': primary,
             'secondary': secondary, 'lag': secondary - primary}
            for trigger, arrival, primary, secondary in json.loads(raw)]


def pack_capture(capture):
    return json.dumps({'triggers': [event.encode() for event in capture.triggers],
                       'arrivals': [event.encode() for event in capture.arrivals]},
                      separators=(',', ':'))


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

    def _store_pairs(self, packed):
        existing = self.db.execute('SELECT id FROM pairset WHERE data=?', (packed,)).fetchone()
        if existing is not None:
            return existing[0]
        return self.db.execute('INSERT INTO pairset(data) VALUES (?)', (packed,)).lastrowid

    def _pair_data(self, pairset_id):
        return self.db.execute('SELECT data FROM pairset WHERE id=?', (pairset_id,)).fetchone()[0]

    def add(self, key, capture):
        with self.change():
            if self.db.execute('SELECT 1 FROM capture WHERE id=?', (key,)).fetchone():
                raise RecordError('capture already exists')
            self.db.execute('INSERT INTO capture VALUES (?, ?)', (key, pack_capture(capture)))
        self._sources.clear()
        self._sources[key] = capture

    def source(self, key):
        if key in self._sources:
            self._sources.move_to_end(key)
            return self._sources[key]
        result = self.db.execute('SELECT source FROM capture WHERE id=?', (key,)).fetchone()
        if result is None:
            raise RecordError('unknown capture')
        row = json.loads(result[0])
        capture = Capture.restore(row['triggers'], row['arrivals'])
        self._sources.clear()
        self._sources[key] = capture
        return capture

    def offer(self, key, capture, scope, engine):
        with self.change():
            if self.db.execute('SELECT 1 FROM docket WHERE id=?', (key,)).fetchone():
                raise RecordError('offer already exists')
            source = self.source(capture)
            triggers, arrivals = source.scope(*scope)
            gates = engine.gates(source) if len(triggers) == len(source.triggers) else None
            proposed = engine.match(triggers, arrivals, gates)
            pairset_id = self._store_pairs(pack_pairs(proposed))
            self.db.execute('INSERT INTO docket(id,capture,scope,proposed,installed) VALUES (?,?,?,?,NULL)',
                            (key, capture, encode(scope), pairset_id))
        return proposed

    def _docket(self, key):
        row = self.db.execute(
            'SELECT capture,scope,proposed,installed FROM docket WHERE id=?', (key,)).fetchone()
        if row is None:
            raise RecordError('unknown offer')
        return row

    def require(self, key):
        source, raw_scope, proposed_id, installed_id = self._docket(key)
        proposed_pairs = expand_pairs(self._pair_data(proposed_id))
        if installed_id is None:
            installed_pairs = None
        elif installed_id == proposed_id:
            installed_pairs = proposed_pairs
        else:
            installed_pairs = expand_pairs(self._pair_data(installed_id))
        return {'capture': source, 'scope': json.loads(raw_scope),
                'proposed': proposed_pairs, 'installed': installed_pairs}

    def adopt(self, key, engine):
        with self.change():
            source, raw_scope, proposed_id, installed_id = self._docket(key)
            if installed_id is not None:
                return self.require(key)['installed'], True
            used_triggers, used_arrivals = self._occupied(source)
            if not used_triggers and not used_arrivals:
                self.db.execute('UPDATE docket SET installed=? WHERE id=?', (proposed_id, key))
                return expand_pairs(self._pair_data(proposed_id)), False
            scope = json.loads(raw_scope)
            pairs = engine.rematch(self.source(source), scope, used_triggers, used_arrivals)
            pairset_id = self._store_pairs(pack_pairs(pairs))
            self.db.execute('UPDATE docket SET installed=? WHERE id=?', (pairset_id, key))
        return pairs, False

    def _occupied(self, capture):
        triggers = set()
        arrivals = set()
        sql = '''SELECT pairset.data FROM docket
                 JOIN pairset ON pairset.id = docket.installed
                 WHERE docket.capture=? AND docket.installed IS NOT NULL'''
        for (raw_pairs,) in self.db.execute(sql, (capture,)):
            for record in json.loads(raw_pairs):
                triggers.add(record[0])
                arrivals.add(record[1])
        return triggers, arrivals

    def witness(self, key, trigger):
        row = self.require(key)
        if row['installed'] is None:
            return None
        return next((pair for pair in row['installed'] if pair['trigger'] == trigger), None)

    def audit(self, capture):
        audit = CaptureAudit(self.source(capture))
        sql = '''SELECT docket.id, docket.scope, pairset.data FROM docket
                 JOIN pairset ON pairset.id = docket.installed
                 WHERE docket.capture=? AND docket.installed IS NOT NULL ORDER BY docket.rowid'''
        for key, raw_scope, raw_pairs in self.db.execute(sql, (capture,)):
            scope = json.loads(raw_scope)
            for record in expand_pairs(raw_pairs):
                audit.record(Observed.decode(key, record), scope)
        return audit.report()

    def catalog(self, capture, after, limit):
        if not self.db.execute('SELECT 1 FROM capture WHERE id=?', (capture,)).fetchone():
            raise RecordError('unknown capture')
        return list_dockets(self.db, capture, after, limit)

    def provenance(self, capture, side, identity):
        return inspect(self.db, capture, self.source(capture), side, identity)

    def installed_by_sheet(self, capture):
        self.source(capture)
        return reverse_lags(self.db, capture)
