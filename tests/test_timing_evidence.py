"""Check offline playback against raw observations, including exact CSV source rows."""
import csv
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from timing_data import build


class TimingEvidence(unittest.TestCase):
    def test_playback(self):
        archive = ROOT / 'results/proj5/sweep-1225.tar.gz'
        if not archive.exists():
            self.skipTest('Full repository with raw evidence required')
        with tempfile.TemporaryDirectory() as tmp, tarfile.open(archive) as tar:
            dest = Path(tmp)
            for m in tar:
                if not m.isfile():
                    continue
                name = m.name.split('/')
                if len(name) != 2 or not name[1] or name[1] in ('.', '..') or any(c in name[1] for c in '\\:'):
                    raise ValueError('Unexpected evidence path')
                with (dest / name[1]).open('xb') as f:
                    f.write(tar.extractfile(m).read())
            self.assertEqual(len(list(dest.glob('trial-*.csv'))), 150)
            self.assertEqual(len(list(dest.glob('trial-*.json'))), 150)
            data = build(dest)
            self.assertTrue(data == (ROOT / 'tools/timing-data.js').read_bytes().replace(b'\r\n', b'\n'))
            trials = json.loads(data.decode().split(' = ', 1)[1].rstrip(';\n'))
            with (dest / 'trials.csv').open(newline='') as f:
                self.assertEqual(list(csv.DictReader(f)), [
                    {k: str(v) for k, v in r.items() if k != 'events'} for r in trials])
            for n, sequence in [(5, ['connection_closed:1', 'connection_admitted:2']),
                                (29, ['request_complete:1', 'capacity_reject:2', 'connection_closed:1']),
                                (36, ['probe_started:2', 'connection_closed:1', 'probe_promoted:2'])]:
                events = [e[-1] for e in trials[n-1]['events']]
                indices = [events.index(key) for key in sequence]
                self.assertEqual(indices, sorted(indices))
            # A wrong client verdict must fail even if the summary is untouched.
            sample = dest / 'trial-029.json'
            evidence = json.loads(sample.read_text())
            evidence['client_observations']['newcomer']['received_full_response'] = True
            sample.write_text(json.dumps(evidence))
            with self.assertRaisesRegex(ValueError, 'client 2'):
                build(dest)


if __name__ == '__main__':
    unittest.main()
