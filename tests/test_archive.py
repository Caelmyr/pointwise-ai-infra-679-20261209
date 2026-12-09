from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from coincidence.compute.native import MatchEngine
from coincidence.journal.archive import Archive
from coincidence.pulse.capture import Capture
from coincidence.pulse.contracts import RecordError


class TestArchive(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = Path(self.folder.name)/'test.db'
        self.store = Archive(self.file)
        self.addCleanup(self.store.close)
        self.engine = MatchEngine()
        self.store.add('trace',Capture.decode([['t',20,8,8],['u',23,21,21]], [['recv1',8],['recv2',21]]))
        self.gates = ((20,20),(8,8))
        self.first = self.store.offer('sheet','trace',self.gates,self.engine)

    def test_witness_comes_only_from_adoption(self):
        self.assertIsNone(self.store.witness('sheet','t'))
        self.assertEqual(self.store.adopt('sheet',self.engine),(self.first,False))
        self.assertEqual(self.store.witness('sheet','t'),self.first[0])
        self.assertIsNone(self.store.witness('sheet','u'))

    def test_cold_open_keeps_actual_receipt_and_replay(self):
        # TRAP-35
        self.store.adopt('sheet',self.engine)
        cold = Archive(self.file)
        self.addCleanup(cold.close)
        self.assertEqual(cold.adopt('sheet',self.engine),(self.first,True))
        self.assertEqual(cold.require('sheet')['installed'],self.first)
        self.assertEqual(cold.source('trace').triggers[0].id,'t')

    def test_duplicate_offer_cannot_replace_original_scope(self):
        with self.assertRaisesRegex(RecordError,'offer already exists'):
            self.store.offer('sheet','trace',((23,23),(21,21)),self.engine)
        self.assertEqual(self.store.require('sheet')['scope'],[[20,20],[8,8]])
        self.assertEqual(self.store.adopt('sheet',self.engine)[0],self.first)

    def test_invalid_source_does_not_poison_next_transaction(self):
        with self.assertRaisesRegex(RecordError,'unknown capture'):
            self.store.offer('again','missing',self.gates,self.engine)
        self.assertEqual(self.store.offer('again','trace',self.gates,self.engine),self.first)

    def test_catalog_cursor_and_adopted_status(self):
        self.store.offer('next','trace',((23,23),(21,21)),self.engine)
        self.store.adopt('next',self.engine)
        self.assertEqual(self.store.catalog('trace','',1),
                         {'items':[{'id':'next','adopted':True}],'next':'next'})
        self.assertEqual(self.store.catalog('trace','next',1),
                         {'items':[{'id':'sheet','adopted':False}],'next':None})

    def test_audit_ignores_speculative_proposals(self):
        self.assertEqual(self.store.audit('trace')['pairs'],0)
        self.store.adopt('sheet',self.engine)
        self.assertEqual(self.store.audit('trace'),{'pairs':1,'used_triggers':1,'used_arrivals':1,'issues':[]})

    def test_archived_source_cannot_be_replaced(self):
        with self.assertRaisesRegex(RecordError,'capture already exists'):
            self.store.add('trace',Capture.decode([['other',2,2,2]],[['other',2]]))
        self.assertEqual(self.store.source('trace').triggers[0].time,20)

    def test_process_cache_does_not_obscure_other_writer_receipt(self):
        second = Archive(self.file)
        self.addCleanup(second.close)
        self.assertEqual(second.source('trace'),self.store.source('trace'))
        self.assertIsNone(second.require('sheet')['installed'])
        self.store.adopt('sheet',self.engine)
        self.assertEqual(second.require('sheet')['installed'],self.first)
        self.assertEqual(second.provenance('trace','secondary','recv1')['adoptions'][0]['pair'],self.first[0])

    def test_queries_for_similar_names_keep_distinct_captures(self):
        self.store.add('trace-other',Capture.decode([['t',35,8,8]],[['recv1',8]]))
        self.store.offer('other','trace-other',((35,35),(8,8)),self.engine)
        self.store.adopt('sheet',self.engine)
        self.store.adopt('other',self.engine)
        original = self.store.provenance('trace','primary','t')
        other = self.store.provenance('trace-other','primary','t')
        self.assertEqual(original['source']['tick'],20)
        self.assertEqual(other['source']['tick'],35)
        self.assertEqual([link['offer'] for link in original['adoptions']],['sheet'])
        self.assertEqual([link['offer'] for link in other['adoptions']],['other'])
