"""Recover bounded pages of original event records for an external reader."""
from dataclasses import dataclass

from coincidence.pulse import RecordError, channel, tick

MAX_SCOPE = 1024


@dataclass(frozen=True, slots=True)
class SourcePage:
    side: str
    start: int
    limit: int

    @classmethod
    def decode(cls, source, after, count):
        if type(count) is not int or not 1 <= count <= MAX_SCOPE:
            raise RecordError(f'expected an event page size from 1 to {MAX_SCOPE}')
        return cls(channel(source),tick(after),count)

    def read(self, capture):
        chosen = capture.triggers if self.side == 'primary' else capture.arrivals
        end = self.start + self.limit
        return {'events':[record.encode() for record in chosen[self.start:end]],
                'next':end if end < len(chosen) else None}
