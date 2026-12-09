"""Spot conflicting adopted or retrieved results in a saved terminal transcript."""
import argparse
import json
from pathlib import Path


def compare(replies):
    adopted = {}
    seen_witnesses = []
    diagnostics = []
    for line, record in enumerate(replies,start=1):
        if 'adopted' in record and 'pairs' in record:
            key = record['adopted']
            previous = adopted.setdefault(key,record['pairs'])
            if previous != record['pairs']:
                diagnostics.append({'line':line,'id':key,'issue':'adopted pairs changed'})
        elif 'installed' in record or 'pair' in record:
            seen_witnesses.append((line,record))
    for line, record in seen_witnesses:
        key = record['id']
        if key not in adopted:
            continue
        if record.get('installed') is not None:
            if record['installed'] != adopted[key]:
                diagnostics.append({'line':line,'id':key,'issue':'installed readback changed'})
        elif record.get('pair') is not None and record['pair'] not in adopted[key]:
            diagnostics.append({'line':line,'id':key,'issue':'witness not in adopted receipt'})
    return sorted(diagnostics,key=lambda row:row['line'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('transcript',type=Path)
    options = parser.parse_args(argv)
    try:
        with options.transcript.open(encoding='utf-8') as source:
            problems = compare(json.loads(line) for line in source if line.strip())
    except (OSError, ValueError, KeyError, TypeError) as failure:
        parser.exit(2, f'{failure}\n')
    print(json.dumps({'issues':problems},indent=2))
    return int(bool(problems))


if __name__ == '__main__':
    raise SystemExit(main())
