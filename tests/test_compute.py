from coincidence.compute import LagBins, LagError
from coincidence.journal import Archive
from coincidence.pulse import Capture, RecordError
from coincidence.wire.service import dispatch

import unittest

from coincidence.compute.native import MatchEngine
from coincidence.compute.pair import Pair
from coincidence.compute import lag_stats
from coincidence.pulse.capture import Arrival, Trigger
from coincidence.pulse.contracts import MAX_TICK


class TestCalculation(unittest.TestCase):
    def setUp(self):
        self.compute = MatchEngine()

    def test_measurements_exactly_at_gate_are_eligible(self):
        # TRAP-14
        triggers = (Trigger('strict',3,MAX_TICK,MAX_TICK),)
        arrivals = (Arrival('outside',MAX_TICK-1),Arrival('inside',MAX_TICK))
        self.assertEqual(self.compute.match(triggers,arrivals),
                         [Pair.from_events(triggers[0],arrivals[1]).encode()])

    def test_a_missing_candidate_does_not_create_lag(self):
        self.assertEqual(self.compute.match((Trigger('T',5,5,6),),(Arrival('A',4),)),[])
        self.assertEqual(self.compute.match((),(Arrival('A',4),)),[])
        self.assertEqual(self.compute.match((Trigger('T',5,5,6),),()),[])

    def test_lag_can_be_negative(self):
        result = self.compute.match((Trigger('left',MAX_TICK,0,0),),(Arrival('right',0),))
        self.assertEqual(result[0]['lag'],-MAX_TICK)

    def test_crossing_eligible_pairs_do_not_depend_on_primary_order(self):
        triggers = (Trigger('first',4,8,8),Trigger('second',5,2,2))
        arrivals = (Arrival('early',2),Arrival('late',8))
        self.assertEqual([row['arrival'] for row in self.compute.match(triggers,arrivals)],['late','early'])

    def test_keep_event_identity_at_equal_counter_values(self):
        row = self.compute.match((Trigger('t',4,9,9),),(Arrival('one',9),Arrival('two',9)))[0]
        self.assertIn(row['arrival'],{'one','two'})
        self.assertEqual((row['primary'],row['secondary'],row['lag']),(4,9,5))

    def test_lag_counts_and_sum_transport_large_integers(self):
        stats = lag_stats([{'lag':MAX_TICK},{'lag':MAX_TICK},{'lag':0},{'lag':-1}])
        self.assertEqual(stats,{'count':4,'minimum':-1,'maximum':MAX_TICK,'negative':1,'zero':1,
                                'positive':2,'total':2*MAX_TICK-1})

    def test_empty_lag_subset_has_no_extrema(self):
        self.assertIsNone(lag_stats([])['maximum'])
        self.assertEqual(lag_stats(None)['count'],0)


class TestLagBins(unittest.TestCase):
    def test_lags_exactly_on_threshold_enter_lower_bucket(self):
        pairs = [{'lag':item} for item in [MAX_TICK,0,0,1,2,-9,-8,-MAX_TICK]]
        bins = LagBins.decode([-9,0,2]).measure(pairs)
        self.assertEqual(bins,{'adopted':True,'bins':[{'through':-9,'count':2},
            {'through':0,'count':3},{'through':2,'count':2}],'unbinned':1})
        self.assertEqual(sum(b['count'] for b in bins['bins'])+bins['unbinned'],len(pairs))

    def test_absence_complete_empty_and_no_boundaries(self):
        parsed = LagBins.decode([0]); no_limits = LagBins.decode([])
        observed = [{'lag':3}]
        self.assertEqual(parsed.measure(None),{'adopted':False,'bins':[],'unbinned':0})
        self.assertEqual(parsed.measure([]),{'adopted':True,'bins':[{'through':0,'count':0}],'unbinned':0})
        self.assertEqual(no_limits.measure(observed),{'adopted':True,'bins':[],'unbinned':1})

    def test_bad_boundaries_cannot_appear_to_be_legal_numbers(self):
        for limits in (None, 0, [True], [0,0], [1,-1], [-MAX_TICK-1], [MAX_TICK+1], list(range(257))):
            with self.subTest(limits=limits), self.assertRaises(LagError):
                LagBins.decode(limits)
        self.assertEqual(LagBins.decode([-MAX_TICK,MAX_TICK]).cutoffs,(-MAX_TICK,MAX_TICK))

    def test_sum_matches_direct_partition_for_signed_delays(self):
        delays = [5,0,0,-9,2,3,-7]
        data = [{'lag':x} for x in delays]
        summary = lag_stats(data)
        self.assertEqual((summary['minimum'],summary['maximum']),(-9,5))
        self.assertEqual((summary['negative'],summary['zero'],summary['positive']),(2,2,3))
        self.assertEqual(summary['total'],sum(delays))
        self.assertEqual(summary['count'],len(delays))


class TestAdoptionSources(unittest.TestCase):
    def setUp(self):
        self.archive = Archive()
        self.addCleanup(self.archive.close)
        self.engine = MatchEngine()
        self.archive.add('flight',Capture.decode([['primary',9,1,3],['idle',10,9,9]],
                                                 [['secondary',2],['same-time',2]]))
        self.archive.offer('first','flight',((0,9),(2,2)),self.engine)

    def request(self, op, key, **other):
        return dispatch({'op':op,'id':key,**other},self.archive,self.engine)

    def test_proposal_does_not_appear_in_original_ownership(self):
        result = self.request('provenance','flight',channel='primary',event='primary')
        self.assertEqual(result['source'],{'id':'primary','tick':9,'gate':[1,3]})
        self.assertEqual(result['adoptions'],[])
        self.assertEqual(self.request('sheet_lags','flight')['sheets'],{})

    def test_adopted_reverse_ownership_names_both_original_events(self):
        installed = self.request('adopt','first')['pairs'][0]
        mapped = self.request('provenance','flight',channel='secondary',event=installed['arrival'])
        self.assertEqual(mapped['adoptions'],[{'offer':'first','pair':installed}])
        left = self.request('provenance','flight',channel='primary',event='primary')
        self.assertEqual(left['adoptions'],mapped['adoptions'])
        other = 'secondary' if installed['arrival']=='same-time' else 'same-time'
        unused = self.request('provenance','flight',channel='secondary',event=other)
        self.assertEqual(unused['adoptions'],[])

    def test_empty_sheet_is_distinguishable_from_unadopted(self):
        self.archive.offer('empty','flight',((10,10),(2,2)),self.engine)
        preview = self.request('lag_bins','empty',through=[-7])
        self.assertFalse(preview['adopted'])
        reply = self.request('adopt','empty')
        self.assertEqual(reply['pairs'],[])
        self.assertTrue(self.request('lag_bins','empty',through=[-7])['adopted'])
        self.assertNotIn('empty',self.request('sheet_lags','flight')['sheets'])

    def test_installed_lag_report_matches_original_sources(self):
        self.request('adopt','first')
        summary = self.request('sheet_lags','flight')['sheets']['first']
        for field in ('minimum','maximum','total'):
            self.assertEqual(summary[field],-7)
        self.assertEqual(summary['negative'],1)
        self.assertEqual(summary['positive'],0)
        result = self.request('lag_bins','first',through=[-8,-7,0])
        self.assertEqual([bin['count'] for bin in result['bins']],[0,1,0])
        self.assertEqual(result['unbinned'],0)

    def test_unknown_event_preserves_capture(self):
        with self.assertRaisesRegex(RecordError,'unknown pulse'):
            self.request('provenance','flight',channel='primary',event='secondary')
        self.assertEqual(self.request('origins','flight')['primary']['events'],2)
