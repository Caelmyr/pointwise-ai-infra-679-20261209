"""Read a transcript and recover a compact checklist of actual adoption."""
import argparse
import json
from pathlib import Path


def summarize(replies):
    captured = set()
    offered = set()
    installed = set()
    errors = []
    replays = 0
    for line, record in enumerate(replies, start=1):
        if 'error' in record:
            errors.append({'line': line, 'error': record['error']})
        elif 'captured' in record:
            captured.add(record['captured'])
        elif 'offer' in record:
            offered.add(record['offer'])
        elif 'adopted' in record and isinstance(record['adopted'], str):
            replays += bool(record.get('replay'))
            installed.add(record['adopted'])
    return {'captures': sorted(captured), 'offers': sorted(offered), 'installed': sorted(installed),
            'replays': replays, 'errors': errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('transcript', type=Path)
    args = parser.parse_args()
    with args.transcript.open(encoding='utf-8') as stream:
        result = summarize(json.loads(row) for row in stream if row.strip())
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
