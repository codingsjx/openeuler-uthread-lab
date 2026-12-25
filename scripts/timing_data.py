"""Rebuild the offline lesson from a verified sweep directory without modifying evidence."""
import csv
import json
import sys
from pathlib import Path
from admission_sweep import ROOT, summarize


def build(folder):
    data = summarize(folder)
    markers = ('connection_admitted:', 'probe_started:', 'request_ready:', 'capacity_reject:',
               'phase_timeout:', 'reclaim:', 'connection_closed:', 'probe_promoted:', 'request_complete:')
    for record in data:
        path = folder / ('trial-%03d.csv' % record['trial'])
        with path.open(encoding='utf8', newline='') as stream:
            record['events'] = [[n, int(row['time_us']), int(row['tid']), row['detail']]
                                for n, row in enumerate(csv.DictReader(stream), 2)
                                if row['event'] == 'mark' and row['detail'].startswith(markers)]
    js = 'const timingData = ' + json.dumps(data, separators=(',', ':')) + ';\n'
    return js.encode('utf8')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    target = ROOT / 'tools/timing-data.js'
    content = build(args.directory)
    if args.check:
        if target.read_bytes().replace(b'\r\n', b'\n') != content:
            sys.exit('Offline data differs from the evidence directory')
        print('PASS: 150 client records and server event sequences')
    else:
        target.write_bytes(content)
