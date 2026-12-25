"""One-slot slow-body timing study. Run with make admission-sweep, or --verify DIR."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from test_request_server import RequestTests

TIMES = (150, 340, 350, 360, 550)
POLICIES = (('phase-aware', 3000), ('reject', 3000), ('reject', 60))
SEED = 20261225
REPEATS = 10


def plan():
    rng = random.Random(SEED)
    for block in range(1, REPEATS + 1):
        pairs = [(ms, p, limit) for ms in TIMES for p, limit in POLICIES]
        rng.shuffle(pairs)
        for ms, policy, limit in pairs:
            yield block, ms, policy, limit


def require(ok, label):
    if not ok:
        raise ValueError(label)


def summarize(folder):
    checks = RequestTests()
    records = []
    for i, (block, ms, policy, limit) in enumerate(plan(), 1):
        base = folder / f'trial-{i:03}'
        e = json.loads(base.with_suffix('.json').read_text(encoding='utf8'))
        config, counts = e['configuration'], e['counters']
        require(e['status'] == 'passed' and e['exit_code'] == 0 and e['block'] == block, str(base))
        require((config['capacity'], config['probes'], config['policy'], config['body_ms']) ==
                (1, 2, policy, limit), f'{base}: setup')
        obs = e['client_observations']
        slow, new = obs['slow'], obs['newcomer']
        require((slow['scheduled_ms'], new['scheduled_ms']) == (350, ms), f'{base}: times')
        events = checks.read_admission_trace(base.with_suffix('.csv'))
        marks = [x['detail'] for x in events if x['event'] == 'mark']
        require('policy:' + policy in marks and 'budget_ms:body:%x' % limit in marks, f'{base}: policy')
        for user, size, tid in ((slow, 8, 1), (new, 5, 2)):
            ok = user['received_full_response']
            require(type(ok) is bool and user['received_bytes'] == (size if ok else 0)
                    and user['connection_end'] in ('eof', 'reset')
                    and math.isfinite(user['attempted_ms']) and user['attempted_ms'] >= 0
                    and marks.count(f'request_complete:{tid}') == int(ok), f'{base}: client {tid}')
        require(counts['accepted'] == 2 and counts['opened'] == counts['closed']
                and counts['peak_workers'] <= 1 and counts['peak_probes'] <= 2
                and counts['requests_completed'] == slow['received_full_response'] + new['received_full_response']
                and counts['reclaimed'] == marks.count('reclaim:1>2')
                and counts['direct_rejected'] == marks.count('capacity_reject:2')
                and counts['body_timeouts'] == marks.count('phase_timeout:1:body')
                and all(counts[k] == 0 for k in ('workers_remaining', 'probes_remaining',
                    'reservations_remaining', 'owned_fds_remaining', 'fallback_connection_closes')),
                f'{base}: counters')
        if counts['reclaimed']:
            checks.assert_admission_trace(base.with_suffix('.csv'), policy, victim_phase='body')
        records.append(dict(trial=i, block=block, planned_ms=ms, policy=policy, body_ms=limit,
                            slow_ms=slow['attempted_ms'], new_ms=new['attempted_ms'],
                            slow_ok=int(slow['received_full_response']), new_ok=int(new['received_full_response']),
                            reclaimed=counts['reclaimed'], rejected=counts['direct_rejected'],
                            body_timeout=counts['body_timeouts']))
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.verify:
        folder = args.verify
    else:
        (ROOT / 'results').mkdir(exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix='sweep-', dir=ROOT / 'results'))
        print(folder, flush=True)
        (folder / 'environment.txt').write_text(Path('/etc/os-release').read_text() + sys.version + '\n')
        paths = ['Makefile', 'src/uthread.c', 'include/uthread.h', 'include/request_policy.h',
                 'examples/request_server.c', 'examples/request_policy.c', 'tests/request_trace_sync.c',
                 'tests/test_request_server.py', 'scripts/admission_sweep.py']
        (folder / 'sources.sha256').write_text(''.join(
            hashlib.sha256((ROOT / p).read_bytes()).hexdigest() + '  ' + p + '\n' for p in paths))
        for i, (block, ms, policy, limit) in enumerate(plan(), 1):
            base = folder / f'trial-{i:03}'
            evidence = dict(status='failed', block=block)
            try:
                RequestTests().run_body_pair(policy, limit, ms, base.with_suffix('.csv'), evidence)
                evidence['status'] = 'passed'
            except Exception as error:
                evidence['failure'] = str(error)
                raise
            finally:
                base.with_suffix('.json').write_text(json.dumps(evidence, indent=2) + '\n')
    records = summarize(folder)
    summary = folder / 'trials.csv'
    if args.verify:
        with summary.open(newline='') as stream:
            require(list(csv.DictReader(stream)) == [{k: str(v) for k, v in r.items()} for r in records],
                    'summary differs from raw evidence')
    else:
        with summary.open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    print('Verified', len(records), 'trials. Counts below are observations, not expected outcomes.')
    for policy, limit in POLICIES:
        for ms in TIMES:
            group = [r for r in records if (r['policy'], r['body_ms'], r['planned_ms']) == (policy, limit, ms)]
            print(policy, limit, ms, 'slow/new/both', sum(r['slow_ok'] for r in group),
                  sum(r['new_ok'] for r in group), sum(r['slow_ok'] * r['new_ok'] for r in group))


if __name__ == '__main__':
    main()
