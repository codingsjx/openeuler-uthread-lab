"""Exercise the reviewer-facing validator with a real CI archive and damaged copies."""
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'acceptance'))
from verify import check_basics, check_case, read_trace, verify


class EvidenceTests(unittest.TestCase):
    def test_empty_csv_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'empty.csv'
            for data in ('', 'time_us,tid,event,detail\n'):
                path.write_text(data, encoding='utf-8')
                with self.assertRaises(ValueError):
                    read_trace(path)

    def test_missing_summary_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(any('summary.json' in message for message in verify(Path(tmp))))


def check_delivered_archive(archive):
    # Copy just the reviewer inputs to a temporary directory for negative checks.
    with tempfile.TemporaryDirectory() as temp, tarfile.open(archive) as tar:
        out = Path(temp)
        # Published copies may be renamed. Select the unique internal evidence root.
        roots = [m.name for m in tar if m.isfile() and m.name.endswith('/acceptance.json')]
        if len(roots) != 1 or roots[0].count('/') != 1:
            raise ValueError('expected a single evidence directory')
        prefix = roots[0].split('/')[0] + '/'
        for item in tar:
            if not item.isfile() or not item.name.startswith(prefix):
                continue
            relative = Path(item.name[len(prefix):])
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('unexpected archive path')
            if relative.parts[0] not in ('admission', 'check-results', 'acceptance.json', 'handoff.json'):
                continue
            path = out / relative
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(tar.extractfile(item).read())
        if not json.loads((out / 'acceptance.json').read_text())['passed']:
            raise ValueError('archived verdict failed')
        errors = verify(out)
        if errors:
            raise ValueError(errors)

        checks = unittest.TestCase()
        admission = out / 'admission'
        saved = out / 'handoff.json'
        if saved.exists():
            original = saved.read_bytes()
            saved.write_text('{}')
            checks.assertTrue(any('saved handoff' in msg for msg in verify(out)))
            saved.write_bytes(original)
        json_path = admission / 'request-slow-body-reject-60ms-early.json'
        observations = json.loads(json_path.read_text())
        observations['client_observations']['newcomer']['attempted_ms'] = (
            observations['client_observations']['slow']['attempted_ms'] + 1)
        json_path.write_text(json.dumps(observations))
        with checks.assertRaisesRegex(ValueError, 'attempt order'):
            check_case(admission, 'reject', 60, 'early')
        (admission / 'request-reject.csv').write_text('')
        with checks.assertRaises(ValueError):
            check_case(admission, 'reject')
        (admission / 'request-phase-aware.json').write_text('{"status":"passed"}')
        with checks.assertRaises(KeyError):
            check_case(admission, 'phase-aware')
        (out / 'check-results' / 'summary.json').unlink()
        with checks.assertRaises(FileNotFoundError):
            check_basics(out / 'check-results')
    print('PASS: delivered archive and damaged evidence cases')


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1].endswith('.tar.gz'):
        check_delivered_archive(sys.argv[1])
        if (ROOT / 'results/proj5/sweep-1225.tar.gz').is_file():
            import subprocess
            subprocess.run([sys.executable, str(ROOT / 'tests/test_timing_evidence.py')], check=True)
    else:
        unittest.main()
