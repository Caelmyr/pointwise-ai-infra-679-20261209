"""Cross-check installed receipts against the original counter records."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Observed:
    lookup: str
    trigger: str
    arrival: str
    primary: int
    secondary: int
    lag: int

    @classmethod
    def decode(cls, docket, record):
        return cls(docket, record['trigger'], record['arrival'], record['primary'],
                   record['secondary'], record['lag'])

    def pointer(self):
        return {'docket': self.lookup, 'trigger': self.trigger, 'arrival': self.arrival}


class CaptureAudit:
    def __init__(self, capture):
        self.triggers = {row.id: row for row in capture.triggers}
        self.arrivals = {row.id: row for row in capture.arrivals}
        self.used_triggers = {}
        self.used_arrivals = {}
        self.pairs = 0
        self.issues = []

    def note(self, observed, reason, **fields):
        self.issues.append({**observed.pointer(), 'reason':reason, **fields})

    def record(self, observed, scope):
        self.pairs += 1
        p = self.triggers.get(observed.trigger)
        s = self.arrivals.get(observed.arrival)
        if p is None or s is None:
            self.note(observed, 'missing_event')
            return
        if (observed.primary, observed.secondary, observed.lag) != (p.time, s.time, s.time-p.time):
            self.note(observed, 'changed_source')
        (p_first,p_last),(s_first,s_last) = scope
        if not (p_first<=p.time<=p_last and s_first<=s.time<=s_last and p.opening<=s.time<=p.closing):
            self.note(observed, 'out_of_window')
        for side, identity, seen in (('trigger', observed.trigger,self.used_triggers),
                                     ('arrival',observed.arrival,self.used_arrivals)):
            if identity in seen:
                self.note(observed, 'double_use', side=side, previous=seen[identity])
            else:
                seen[identity] = observed.lookup

    def report(self):
        return {'pairs':self.pairs,'used_triggers':len(self.used_triggers),
                'used_arrivals':len(self.used_arrivals),'issues':self.issues}
