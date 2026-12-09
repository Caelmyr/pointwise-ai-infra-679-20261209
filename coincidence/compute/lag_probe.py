"""Evaluate signed delay bins of an adopted sheet without the unadopted proposal."""
from bisect import bisect_left
from dataclasses import dataclass

MAX_LAG = (1 << 63) - 1
MAX_BINS = 256


class LagError(ValueError):
    """The instrument cannot describe that delay histogram."""


@dataclass(frozen=True, slots=True)
class LagBins:
    cutoffs: tuple[int, ...]

    @classmethod
    def decode(cls, raw):
        if not isinstance(raw, list) or len(raw) > MAX_BINS:
            raise LagError(f'expected up to {MAX_BINS} lag cutoffs')
        previous = -MAX_LAG - 1
        for cutoff in raw:
            if type(cutoff) is not int or not -MAX_LAG <= cutoff <= MAX_LAG:
                raise LagError('expected a signed instrument lag in each cutoff')
            if cutoff <= previous:
                raise LagError('lag cutoffs must be strictly increasing')
            previous = cutoff
        return cls(tuple(raw))

    def measure(self, pairs):
        if pairs is None:
            return {'adopted':False,'bins':[],'unbinned':0}
        counts = [0] * (len(self.cutoffs) + 1)
        for pair in pairs:
            counts[bisect_left(self.cutoffs,pair['lag'])] += 1
        return {'adopted':True,
                'bins':[{'through':stop,'count':count} for stop,count in zip(self.cutoffs,counts)],
                'unbinned':counts[-1]}
