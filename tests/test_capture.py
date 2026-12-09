from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from coincidence.journal import SourcePage
from coincidence.pulse.import_csv import PRIMARY, SECONDARY, decimal, read_rows, translate
ROOT = Path(__file__).resolve().parents[1]

import unittest

from coincidence.pulse.capture import Arrival, Capture, Trigger
from coincidence.pulse.contracts import MAX_EVENTS, MAX_TICK, RecordError, interval, name, tick
from coincidence.pulse import find, range_usage


class TestCapture(unittest.TestCase):
    def setUp(self):
        self.capture = Capture.decode([['j',7,5,8],['a',5,5,9]], [['x',8],['z',5],['y',8]])

    def test_window_filters_both_channels_inclusively(self):
        triggers, arrivals = self.capture.scope((5,7),(8,8))
        self.assertEqual(triggers,(Trigger('a',5,5,9),Trigger('j',7,5,8)))
        self.assertEqual(arrivals,(Arrival('x',8),Arrival('y',8)))

    def test_sort_uses_identity_as_secondary_order(self):
        self.assertEqual([a.id for a in self.capture.arrivals],['z','x','y'])

    def test_original_measurement_keeps_its_gate(self):
        self.assertEqual(find(self.capture,'primary','j'),{'id':'j','tick':7,'gate':[5,8]})
        self.assertEqual(find(self.capture,'secondary','x'),{'id':'x','tick':8})
        self.assertIsNone(find(self.capture,'secondary','j'))

    def test_summary_distinguishes_raw_channel_spans(self):
        extent = range_usage(self.capture)
        self.assertEqual(extent['primary'],{'first_tick':5,'last_tick':7,'events':2})
        self.assertEqual(extent['secondary'],{'first_tick':5,'last_tick':8,'events':3})

    def test_missing_side_or_repeated_identity_is_rejected(self):
        for event in ([],[['x',1],['x',2]],[['x',True]],[['x',2,3]]):
            with self.subTest(event=event), self.assertRaises(RecordError):
                Capture.decode([['p',1,2,2]],event)

    def test_coordinates_fit_signed_sixty_four_bit_range(self):
        # TRAP-09
        self.assertEqual(tick(MAX_TICK),MAX_TICK)
        self.assertEqual(interval([MAX_TICK,MAX_TICK]),(MAX_TICK,MAX_TICK))
        for value in (False,-1,MAX_TICK+1,12.0):
            with self.subTest(value=value), self.assertRaises(RecordError):
                tick(value)

    def test_identifier_capacity_and_literal_lookalikes(self):
        self.assertEqual(name('p'+'-x'*23+'z'),'p'+'-x'*23+'z')
        for value in ('-starts','a/b','é','x'*49,1):
            with self.subTest(value=value), self.assertRaises(RecordError):
                name(value)

    def test_count_limit_checked_before_content(self):
        with self.assertRaisesRegex(RecordError,'event count'):
            Capture.decode([None]*(MAX_EVENTS+1),[['x',1]])

    def test_original_wire_round_trip(self):
        serialized = self.capture.encode()
        self.assertEqual(Capture.decode(serialized['triggers'],serialized['arrivals']),self.capture)


class TestCounterImport(unittest.TestCase):
    def test_csv_serializes_in_physical_order(self):
        primary = StringIO('id,tick,opening,closing\nlast,50,0,51\nfirst,20,10,21\n')
        secondary = StringIO('id,tick\nupper,50\nlow,12\nsame,12\n')
        self.assertEqual(translate('trial',primary,secondary),{
            'op':'capture','id':'trial',
            'triggers':[['first',20,10,21],['last',50,0,51]],
            'arrivals':[['low',12],['same',12],['upper',50]],
        })

    def test_headers_are_channel_specific(self):
        primary = StringIO('id,tick\nfirst,20\n')
        secondary = StringIO('id,tick\nfirst,20\n')
        with self.assertRaisesRegex(RecordError,'columns'):
            translate('trial',primary,secondary)
        swapped = StringIO('tick,id\n20,first\n')
        with self.assertRaisesRegex(RecordError,'columns'):
            read_rows(swapped,SECONDARY)

    def test_csv_decimal_exact_and_rejects_near_lookalikes(self):
        for value in ('-0', ' 1','1.0','１','1e3','1/2','','0'*20):
            with self.subTest(value=value), self.assertRaisesRegex(RecordError,'line 5'):
                decimal(value,5)
        self.assertEqual(decimal('9223372036854775807',5),MAX_TICK)
        self.assertEqual(decimal('0005',5),5)

    def test_csv_parser_reports_physical_line_number(self):
        data = StringIO('id,tick,opening,closing\nfirst,10,10,10\nno-close,10,10\n')
        with self.assertRaisesRegex(RecordError,'line 3'):
            read_rows(data,PRIMARY)

    def test_csv_limit_fails_at_end_of_last_valid_row(self):
        data = StringIO('id,tick\nq,0\nw,1\ne,2\n')
        with patch('coincidence.pulse.import_csv.MAX_EVENTS',2):
            with self.assertRaisesRegex(RecordError,'capacity'):
                read_rows(data,SECONDARY)
        clean = StringIO('id,tick\nq,0\nw,1\n')
        self.assertEqual(read_rows(clean,SECONDARY),[['q',0],['w',1]])

    def test_export_tool_feeds_terminal_without_repacking(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            primary = base/'primary.csv'
            receiver = base/'receiver.csv'
            primary.write_bytes(b'id,tick,opening,closing\r\nf,3,4,4\r\n')
            receiver.write_bytes(b'id,tick\r\nr,4\r\n')
            command = [sys.executable,'-B','-m','coincidence.pulse.import_csv','flight',str(primary),str(receiver)]
            import_result = subprocess.run(command,cwd=ROOT,capture_output=True,check=True)
            self.assertEqual(import_result.stderr,b'')
            terminal = subprocess.run([sys.executable,'-B','bench.py'],cwd=ROOT,input=import_result.stdout,
                                      capture_output=True,check=True)
        self.assertEqual(json.loads(terminal.stdout),{'captured':'flight','triggers':1,'arrivals':1})

    def test_bad_physical_record_never_emits_partial_command(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            primary = base/'primary.csv'
            receiver = base/'receiver.csv'
            primary.write_text('id,tick,opening,closing\nf,3,4,4\n')
            receiver.write_text('id,tick\nr,4\nr,4\n')
            command = [sys.executable,'-B','-m','coincidence.pulse.import_csv','flight',str(primary),str(receiver)]
            result = subprocess.run(command,cwd=ROOT,capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout,b'')
        self.assertIn(b'duplicate event',result.stderr)


class TestSourcePage(unittest.TestCase):
    def test_read_pages_cover_origin_once(self):
        data = Capture.decode([['p1',MAX_TICK,0,MAX_TICK],['p0',1,1,1]], [['a',1],['b',1],['y',9]])
        first = SourcePage.decode('secondary',0,2).read(data)
        self.assertEqual(first,{'events':[['a',1],['b',1]],'next':2})
        after = SourcePage.decode('secondary',first['next'],2).read(data)
        self.assertEqual(after,{'events':[['y',9]],'next':None})
        final = SourcePage.decode('primary',1,2).read(data)
        self.assertEqual(final,{'events':[['p1',MAX_TICK,0,MAX_TICK]],'next':None})

    def test_source_cursor_is_canonical_at_and_beyond_end(self):
        data = Capture.decode([['p',1,1,1]], [['a',1]])
        for cursor in (1,20,MAX_TICK):
            with self.subTest(cursor=cursor):
                page = SourcePage.decode('secondary',cursor,1).read(data)
                self.assertEqual(page,{'events':[],'next':None})
        for case in (('all',0,1),('primary',False,1),('primary',0,1025),('primary',0,0)):
            with self.subTest(case=case),self.assertRaises(RecordError):
                SourcePage.decode(*case)
