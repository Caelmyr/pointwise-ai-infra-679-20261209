"""Translate two counter CSV exports into a standard capture request."""
import argparse
import csv
import json
from pathlib import Path

from .capture import Capture
from .contracts import MAX_EVENTS, RecordError, name

PRIMARY = ('id', 'tick', 'opening', 'closing')
SECONDARY = ('id', 'tick')


def decimal(field, line):
    if not field or not field.isascii() or not field.isdigit() or len(field) > 19:
        raise RecordError(f'line {line} needs an integer counter value')
    return int(field)


def read_rows(stream, header):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != list(header):
        raise RecordError('counter export columns are out of order or missing')
    events = []
    for row in reader:
        if len(row) != len(header):
            raise RecordError(f'wrong number of counter columns at line {reader.line_num}')
        if len(events) == MAX_EVENTS:
            raise RecordError('counter export exceeds event capacity')
        events.append([name(row[0]), *(decimal(value,reader.line_num) for value in row[1:])])
    return events


def translate(capture_id, primary, secondary):
    capture = Capture.decode(read_rows(primary,PRIMARY), read_rows(secondary,SECONDARY))
    return {'op':'capture','id':name(capture_id),**capture.encode()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture')
    parser.add_argument('primary', type=Path)
    parser.add_argument('secondary', type=Path)
    settings = parser.parse_args(argv)
    try:
        with settings.primary.open(encoding='utf-8',newline='') as primary:
            with settings.secondary.open(encoding='utf-8',newline='') as secondary:
                print(json.dumps(translate(settings.capture,primary,secondary),separators=(',',':')))
    except (RecordError, OSError, UnicodeError, csv.Error) as failure:
        parser.exit(2,f'{failure}\n')


if __name__ == '__main__':
    main()
