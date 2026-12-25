"""Faults here mutate copies of a bundled sample only."""
from pathlib import Path
import unittest
from acceptance.handoff import audit
from competition.check_handoff import check

TRACE = (Path(__file__).resolve().parents[1]/'examples/traces/request-phase-aware.csv').read_bytes()


class Handoff(unittest.TestCase):
    def test_reference(self):
        result = audit(TRACE)
        lines = [v['line'] for v in result['citations']]
        self.assertEqual(check(TRACE, lines)['trace_sha256'], result['sha256'])
        with self.assertRaises(ValueError):
            check(TRACE, lines[::-1])

    def test_cancel_needs_dispatch(self):
        for filename in ('request-phase-aware.csv', 'oe-handoff.csv'):
            sample = (Path(__file__).resolve().parents[1] / 'examples/traces' / filename).read_bytes()
            audit(sample)
            rows = sample.splitlines(keepends=True)
            cancel = next(i for i, row in enumerate(rows) if b',1,cancel,' in row)
            index = next(i for i, row in enumerate(rows) if i > cancel and b',1,running,' in row)
            del rows[index]
            with self.assertRaisesRegex(ValueError, '重新运行'):
                audit(b''.join(rows))

    def test_promotion_needs_live_probe_dispatch(self):
        for filename in ('request-phase-aware.csv', 'oe-handoff.csv'):
            data = (Path(__file__).resolve().parents[1] / 'examples/traces' / filename).read_bytes()
            rows = data.splitlines(keepends=True)
            done = next(i for i, row in enumerate(rows) if b',1,done,' in row)
            index = next(i for i, row in enumerate(rows) if i > done and b',2,running,' in row)
            ts = rows[index].split(b',')[0]
            for kind, replacement in (
                ('missing', b''),
                ('wrong_tid', rows[index].replace(b',2,running,', b',0,running,')),
                ('yielded', rows[index] + ts + b',2,ready,"yield"\n'),
                ('waiting', rows[index] + ts + b',2,wait_io,"read_eagain"\n'),
            ):
                with self.subTest(sample=filename, fault=kind):
                    altered = b''.join(rows[:index] + [replacement] + rows[index + 1:])
                    with self.assertRaisesRegex(ValueError, '探测任务未在运行'):
                        audit(altered)
            # Tied timestamps remain well ordered by row position.
            rows[index] = rows[index + 1].split(b',')[0] + b',' + rows[index].split(b',', 1)[1]
            audit(b''.join(rows))

    def test_faults(self):
        original = TRACE.splitlines()
        def index(mark):
            return next(i for i,row in enumerate(original) if mark in row)
        for fault, msg in [('early','接管过早'),('lost','未见关闭'),('duplicate','重复关闭'),
                           ('after','退出后'),('cut','不完整'),('clock','倒退'),('gap','不完整')]:
            with self.subTest(fault=fault):
                rows = original[:]
                n = index(b'connection_closed:1')
                if fault == 'early':
                    item = rows.pop(index(b'probe_promoted:2'))
                    rows.insert(n,rows[n].split(b',')[0]+b','+item.split(b',',1)[1])
                elif fault == 'lost':
                    rows.pop(n)
                elif fault == 'duplicate':
                    rows.insert(n,rows[n])
                elif fault == 'after':
                    k = index(b'1,done,')
                    rows.insert(k+1,rows[k])
                elif fault == 'cut':
                    rows.pop()
                elif fault == 'clock':
                    rows[n] = b'0,'+rows[n].split(b',',1)[1]
                else:
                    rows[n] = rows[n].replace(b',mark,',b',dropped,')
                with self.assertRaisesRegex(ValueError,msg):
                    audit(b'\n'.join(rows))
