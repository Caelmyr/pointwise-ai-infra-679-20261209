from tempfile import TemporaryDirectory
from coincidence.wire.inspect_replay import compare
from coincidence.wire.workload import requests

from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from coincidence.wire import codec
from coincidence.wire.replay import summarize


ROOT = Path(__file__).resolve().parents[1]


class TestWire(unittest.TestCase):
    def test_final_request_can_end_at_eof_and_blank_lines_are_ignored(self):
        src = BytesIO(b'\n \n{"op":"request"}')
        dst = StringIO()
        codec.serve(src,dst,lambda raw: raw)
        self.assertEqual(dst.getvalue(),'{"op":"request"}\n')

    def test_oversized_request_drains_only_to_next_newline(self):
        # TRAP-42
        with patch.object(codec,'MAX_FRAME',16):
            src = BytesIO(b'a'*110 + b'\n{"op":"ping"}\n')
            dst = StringIO()
            codec.serve(src,dst,lambda raw: raw)
        self.assertEqual([json.loads(row) for row in dst.getvalue().splitlines()],
                         [{'error':'frame exceeds 8 MiB'},{'op':'ping'}])

    def test_repeated_json_field_and_invalid_utf8_are_single_failures(self):
        src = BytesIO(b'{"a":1,"a":2}\n{"op":"\xff"}\n{"a":3}\n')
        dst = StringIO()
        codec.serve(src,dst,lambda raw: raw)
        rows = [json.loads(row) for row in dst.getvalue().splitlines()]
        self.assertEqual(rows[0],{'error':'repeated field'})
        self.assertIn('error',rows[1])
        self.assertEqual(rows[2],{'a':3})

    def test_transcript_checklist_distinguishes_offer_and_adoption(self):
        result = summarize([{'captured':'trace'},{'offer':'pending'},{'offer':'played'},
                            {'adopted':'played','replay':False},{'adopted':'played','replay':True},
                            {'error':'bad'}])
        self.assertEqual(result,{'captures':['trace'],'offers':['pending','played'],'installed':['played'],
                                 'replays':1,'errors':[{'line':6,'error':'bad'}]})

    def test_public_demo_is_a_complete_session(self):
        data = (ROOT/'demo.jsonl').read_bytes()
        done = subprocess.run([sys.executable,'-B','bench.py'],cwd=ROOT,input=data,capture_output=True,check=True)
        self.assertEqual(done.stderr,b'')
        rows = [json.loads(row) for row in done.stdout.splitlines()]
        self.assertEqual(len(rows),10)
        self.assertEqual(rows[0]['captured'],'bridge')
        self.assertEqual(rows[3]['adopted'],'guard')
        self.assertTrue(rows[7]['replay'])


def step(trigger, arrival):
    return {'trigger':trigger,'arrival':arrival,'primary':10,'secondary':11,'lag':1}


class TestTranscriptInspector(unittest.TestCase):
    def test_live_and_readback_can_precede_the_first_visible_adopt(self):
        pair = step('q','u')
        outcome = compare([{'id':'sheet','pair':pair},
                           {'id':'sheet','installed':[pair]},
                           {'adopted':'sheet','pairs':[pair],'replay':True}])
        self.assertEqual(outcome,[])

    def test_multiple_causes_preserve_location(self):
        original, replaced = step('q','u'), step('q','v')
        outcome = compare([{'id':'sheet','pair':replaced},
                           {'adopted':'sheet','pairs':[original],'replay':False},
                           {'id':'sheet','installed':[replaced]},
                           {'adopted':'other','pairs':[replaced],'replay':False},
                           {'adopted':'sheet','pairs':[replaced],'replay':True}])
        self.assertEqual(outcome,[
            {'line':1,'id':'sheet','issue':'witness not in adopted receipt'},
            {'line':3,'id':'sheet','issue':'installed readback changed'},
            {'line':5,'id':'sheet','issue':'adopted pairs changed'},
        ])

    def test_pending_and_absent_witness_distinct_from_false_reference(self):
        original = step('q','u')
        outcome = compare([{'id':'sheet','installed':None}, {'id':'sheet','pair':None},
                           {'id':'other','pair':original}, {'adopted':'sheet','pairs':[original]}])
        self.assertEqual(outcome,[])

    def test_inspector_command_signals_an_inconsistent_transcript(self):
        original = step('q','u')
        with TemporaryDirectory() as folder:
            filename = Path(folder)/'transcript.jsonl'
            filename.write_text('\n'.join(json.dumps(row) for row in [
                {'adopted':'sheet','pairs':[original]}, {'id':'sheet','installed':[]}]))
            cmd = [sys.executable,'-B','-m','coincidence.wire.inspect_replay',str(filename)]
            inspected = subprocess.run(cmd,cwd=ROOT,capture_output=True)
        self.assertEqual(inspected.returncode,1)
        self.assertEqual(inspected.stderr,b'')
        self.assertEqual(json.loads(inspected.stdout)['issues'][0]['id'],'sheet')

    def test_unreadable_or_non_json_transcript_gets_distinct_exit(self):
        with TemporaryDirectory() as folder:
            filename = Path(folder)/'transcript.jsonl'
            filename.write_text('[event]\n')
            cmd = [sys.executable,'-B','-m','coincidence.wire.inspect_replay',str(filename)]
            inspected = subprocess.run(cmd,cwd=ROOT,capture_output=True)
        self.assertEqual(inspected.returncode,2)
        self.assertEqual(inspected.stdout,b'')
        self.assertIn(b'Expecting value',inspected.stderr)


class TestWorkload(unittest.TestCase):
    def test_fixed_seed_reconstructs_exact_input(self):
        first = list(requests(3,4,100))
        same = list(requests(3,4,100))
        different = list(requests(3,4,101))
        self.assertEqual(first,same)
        self.assertNotEqual(first[0]['triggers'],different[0]['triggers'])
        self.assertEqual(first[1:],different[1:])
        self.assertEqual(len(first),10)

    def test_configurable_demo_has_audit_and_independent_read(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)/'workload.jsonl'
            cmd = [sys.executable,'-B','-m','coincidence.wire.workload',str(output),'--events','15','--sheets','2']
            generated = subprocess.run(cmd,cwd=ROOT,capture_output=True,check=True)
            self.assertEqual(generated.stderr,b'')
            executed = subprocess.run([sys.executable,'-B','bench.py'],cwd=ROOT,input=output.read_bytes(),
                                      capture_output=True,check=True)
        rows = [json.loads(row) for row in executed.stdout.splitlines()]
        self.assertEqual(len(rows),8)
        self.assertEqual(rows[0]['triggers'],15)
        self.assertEqual(rows[-2]['id'],'visit')
        self.assertEqual(rows[-1]['id'],'view-00')

    def test_generator_rejects_impossible_dimensions_before_open(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)/'unwritten'
            for arg, value in (('--events','0'),('--sheets','1'),('--sheets','41')):
                with self.subTest(arg=arg,value=value):
                    cmd = [sys.executable,'-B','-m','coincidence.wire.workload',str(out),arg,value]
                    launched = subprocess.run(cmd,cwd=ROOT,capture_output=True)
                    self.assertEqual(launched.returncode,2)
                    self.assertFalse(out.exists())
