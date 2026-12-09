"""Generate a deterministic optical-counter window review for a fresh archive."""
import argparse
import json
from pathlib import Path
import random

from coincidence.pulse import MAX_EVENTS


def capture(count, randomizer):
    triggers = []
    for i in range(count):
        stamp = 200000 + 2*i
        opening = randomizer.randrange(40000,180000)
        closing = randomizer.randrange(200000,400000)
        triggers.append([f'M-{i:05d}',stamp,opening,closing])
    arrivals = [[f'S-{i:04d}',180800+13*i] for i in range(2100)]
    return {'op':'capture','id':'visit','triggers':triggers,'arrivals':arrivals}


def requests(count=MAX_EVENTS, sheet_count=20, seed=620122):
    yield capture(count,random.Random(seed))
    for index in range(sheet_count):
        start = 180800 + 91*index
        yield {'op':'offer','id':f'view-{index:02d}','capture':'visit','primary':[200000,400000],
               'secondary':[start,start+4000]}
    yield {'op':'adopt','id':'view-00'}
    yield {'op':'adopt','id':'view-01'}
    yield {'op':'lags','id':'view-01'}
    yield {'op':'audit','id':'visit'}
    yield {'op':'read','id':'view-00'}


def write(stream, count, sheets, seed):
    for command in requests(count,sheets,seed):
        stream.write(json.dumps(command,separators=(',',':'))+'\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--events',type=int,default=MAX_EVENTS)
    parser.add_argument('--sheets',type=int,default=20)
    parser.add_argument('--seed',type=int,default=620122)
    config = parser.parse_args(argv)
    if not 1 <= config.events <= MAX_EVENTS:
        parser.error(f'events must be between 1 and {MAX_EVENTS}')
    if not 2 <= config.sheets <= 40:
        parser.error('sheets must be between 2 and 40')
    with config.output.open('w',encoding='utf-8',newline='\n') as output:
        write(output,config.events,config.sheets,config.seed)


if __name__ == '__main__':
    main()
