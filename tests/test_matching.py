"""Exclusivity and rematching rules for proposed and adopted coincidence sheets."""
import unittest

from coincidence.compute import MatchEngine
from coincidence.journal import Archive
from coincidence.pulse import Capture, RecordError
from coincidence.pulse.capture import Arrival, Trigger


def capture(triggers, arrivals):
    return Capture.decode([[t.id, t.time, t.opening, t.closing] for t in triggers],
                          [[a.id, a.time] for a in arrivals])


class TestMaximumMatching(unittest.TestCase):
    def setUp(self):
        self.engine = MatchEngine()

    def test_one_arrival_can_only_pair_with_one_trigger_per_sheet(self):
        triggers = (Trigger('t1', 10, 5, 15), Trigger('t2', 20, 5, 15))
        arrivals = (Arrival('a1', 10),)
        pairs = self.engine.match(triggers, arrivals)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]['arrival'], 'a1')

    def test_matching_is_maximum_cardinality_for_overlapping_gates(self):
        triggers = tuple(Trigger(f'g{i}', 0, max(0, i), 100) for i in range(5))
        arrivals = tuple(Arrival(f'p{i}', i) for i in range(3))
        pairs = self.engine.match(triggers, arrivals)
        self.assertEqual(len(pairs), 3)
        self.assertEqual(len({p['trigger'] for p in pairs}), 3)
        self.assertEqual(len({p['arrival'] for p in pairs}), 3)

    def test_every_pair_is_real_and_in_window(self):
        triggers = (Trigger('g1', 4, 2, 8), Trigger('g2', 9, 8, 9))
        arrivals = (Arrival('early', 1), Arrival('on', 8), Arrival('late', 9))
        pairs = self.engine.match(triggers, arrivals)
        self.assertEqual(len(pairs), 2)
        for pair in pairs:
            self.assertEqual(pair['lag'], pair['secondary'] - pair['primary'])
        gates = {t.id: (t.opening, t.closing) for t in triggers}
        for pair in pairs:
            opening, closing = gates[pair['trigger']]
            self.assertLessEqual(opening, pair['secondary'])
            self.assertLessEqual(pair['secondary'], closing)

    def test_equal_choices_are_deterministic(self):
        triggers = (Trigger('g', 0, 0, 10),)
        arrivals = (Arrival('r1', 5), Arrival('r2', 5))
        first = self.engine.match(triggers, arrivals)
        second = self.engine.match(triggers, arrivals)
        self.assertEqual(first, second)
        self.assertEqual(first[0]['arrival'], 'r1')

    def test_output_follows_trigger_order_not_assignment_order(self):
        # The wide gate is matched at the late arrival, the narrow gate at the early one.
        triggers = (Trigger('wide', 0, 0, 100), Trigger('narrow', 0, 9, 11))
        arrivals = (Arrival('early', 10), Arrival('late', 50))
        pairs = self.engine.match(triggers, arrivals)
        self.assertEqual([p['trigger'] for p in pairs], ['wide', 'narrow'])
        self.assertEqual([p['arrival'] for p in pairs], ['late', 'early'])


class TestAdoptionOccupancy(unittest.TestCase):
    def setUp(self):
        self.engine = MatchEngine()
        self.archive = Archive()
        self.addCleanup(self.archive.close)
        self.archive.add('flight', capture(
            [Trigger('t1', 10, 5, 100), Trigger('t2', 20, 5, 100)],
            [Arrival('a1', 10), Arrival('a2', 11), Arrival('a3', 20)]))
        limit = (1 << 63) - 1
        self.full = ((0, limit), (0, limit))

    def test_later_sheet_cannot_take_pulses_already_handed_out(self):
        self.archive.offer('first', 'flight', ((10, 10), (10, 10)), self.engine)
        first, replay = self.archive.adopt('first', self.engine)
        self.assertFalse(replay)
        self.assertEqual([(p['trigger'], p['arrival']) for p in first], [('t1', 'a1')])
        self.archive.offer('second', 'flight', self.full, self.engine)
        second, replay = self.archive.adopt('second', self.engine)
        self.assertFalse(replay)
        used = {(p['trigger'], p['arrival']) for p in second}
        self.assertNotIn(('t1', 'a1'), used)
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0]['trigger'], 't2')

    def test_old_proposal_rematches_against_current_availability(self):
        # Proposed first, but only adopted after another sheet consumed its pair.
        self.archive.offer('early', 'flight', ((10, 10), (10, 10)), self.engine)
        self.archive.offer('grabber', 'flight', ((10, 10), (10, 10)), self.engine)
        self.archive.adopt('grabber', self.engine)
        late, replay = self.archive.adopt('early', self.engine)
        self.assertFalse(replay)
        self.assertEqual(late, [])

    def test_repeated_adoption_returns_the_same_receipt_as_readback(self):
        self.archive.offer('sheet', 'flight', self.full, self.engine)
        pairs, first_replay = self.archive.adopt('sheet', self.engine)
        self.assertFalse(first_replay)
        again, second_replay = self.archive.adopt('sheet', self.engine)
        self.assertTrue(second_replay)
        self.assertEqual(again, pairs)
        self.assertEqual(self.archive.require('sheet')['installed'], pairs)
        self.assertEqual(self.archive.witness('sheet', pairs[0]['trigger']), pairs[0])

    def test_no_deliverable_pair_is_reported_as_empty_adoption(self):
        self.archive.add('blind', capture([Trigger('t', 1, 1, 2)], [Arrival('a', 9)]))
        self.archive.offer('blank', 'blind', self.full, self.engine)
        self.assertIsNone(self.archive.require('blank')['installed'])
        pairs, replay = self.archive.adopt('blank', self.engine)
        self.assertEqual(pairs, [])
        self.assertFalse(replay)
        self.assertEqual(self.archive.require('blank')['installed'], [])

    def test_sequential_adoptions_leave_no_double_use_in_audit(self):
        self.archive.offer('one', 'flight', ((10, 10), (10, 10)), self.engine)
        self.archive.offer('two', 'flight', ((20, 20), (20, 20)), self.engine)
        self.archive.adopt('one', self.engine)
        self.archive.adopt('two', self.engine)
        report = self.archive.audit('flight')
        self.assertEqual(report['issues'], [])
        self.assertEqual(report['pairs'], 2)
        self.assertEqual(report['used_triggers'], 2)
        self.assertEqual(report['used_arrivals'], 2)

    def test_unknown_sheet_adoption_still_raises(self):
        with self.assertRaises(RecordError):
            self.archive.adopt('missing', self.engine)


class TestColdReopen(unittest.TestCase):
    def test_reopened_archive_replays_stored_receipt(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        engine = MatchEngine()
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'station.sqlite'
            first = Archive(path)
            first.add('flight', capture(
                [Trigger('t1', 10, 5, 15)], [Arrival('a1', 10), Arrival('a2', 10)]))
            limit = (1 << 63) - 1
            proposed = first.offer('sheet', 'flight', ((0, limit), (0, limit)), engine)
            installed, replay = first.adopt('sheet', engine)
            self.assertFalse(replay)
            first.close()

            reopened = Archive(path)
            self.addCleanup(reopened.close)
            again, replay = reopened.adopt('sheet', engine)
            self.assertTrue(replay)
            self.assertEqual(again, installed)
            self.assertEqual(again, proposed)
            self.assertEqual(reopened.require('sheet')['installed'], proposed)


if __name__ == '__main__':
    unittest.main()
