"""Actual pair addresses and signed time of flight."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Pair:
    trigger: str
    arrival: str
    primary: int
    secondary: int

    @classmethod
    def from_events(cls, trigger, arrival):
        return cls(trigger.id, arrival.id, trigger.time, arrival.time)

    def encode(self):
        return {'trigger': self.trigger, 'arrival': self.arrival,
                'primary': self.primary, 'secondary': self.secondary,
                'lag': self.secondary - self.primary}


def lag_stats(installed):
    if not installed:
        return {'count':0,'minimum':None,'maximum':None,'total':0,'negative':0,'zero':0,'positive':0}
    distribution = Counter(pair['lag'] for pair in installed)
    minimum = min(distribution)
    maximum = max(distribution)
    count = sum(distribution.values())
    negative = sum(amount for lag, amount in distribution.items() if lag < 0)
    zero = distribution.get(0,0)
    return {'count':count,'minimum':minimum,'maximum':maximum,'negative':negative,'zero':zero,
            'positive':count-negative-zero,'total':sum(lag*amount for lag,amount in distribution.items())}
