"""Verify the evidence files delivered to the reviewer. Uses only Python's standard library."""
import csv
import json
import math
import sys
from pathlib import Path

if __package__:
    from .handoff import audit
else:
    from handoff import audit


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_trace(path):
    with path.open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        require(reader.fieldnames == ['time_us', 'tid', 'event', 'detail'], 'invalid CSV header')
        rows = list(reader)
    require(rows, 'empty trace')
    previous = 0
    for row in rows:
        require(None not in row and None not in row.values(), 'invalid CSV row')
        timestamp = int(row['time_us'])
        int(row['tid'])
        require(timestamp >= previous, 'timestamps out of order')
        require(row['event'] in ('ready', 'running', 'wait_io', 'done', 'mark', 'cancel'),
                'unknown event or incomplete trace')
        previous = timestamp
    return rows


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def check_basics(folder):
    summary = read_json(folder / 'summary.json')
    require(summary['status'] == 'passed' and summary['environment']['system'] == 'Linux',
            'missing Linux smoke result')
    for policy, expected in [('first', 'AAAABBBBCCCC'), ('rr', 'ABCABCABCABC')]:
        rows = read_trace(folder / ('schedule-' + policy + '.csv'))
        require([r['detail'] for r in rows if r['event'] == 'mark'] == list(expected), policy)
    for mode in ('blocking', 'event'):
        rows = read_trace(folder / ('io-' + mode + '.csv'))
        ends = [int(r['time_us']) for r in rows if r['detail'] == 'read_end']
        ticks = [int(r['time_us']) for r in rows if r['detail'] == 'worker_tick']
        require(len(ends) == 1 and len(ticks) == 40, 'incomplete I/O experiment')
        before = sum(t < ends[0] for t in ticks)
        require((before > 0) == (mode == 'event'), 'unexpected I/O ordering')
        require(summary['io'][mode] == dict(worker_ticks_before_read_end=before,
                first_worker_tick_us=ticks[0], read_end_us=ends[0]), 'I/O summary differs from trace')


def check_case(folder, policy, body_ms=3000, arrival=None):
    name = ('request-slow-body-%s-%dms-%s' % (policy, body_ms, arrival)
            if arrival else 'request-' + policy)
    evidence = read_json(folder / (name + '.json'))
    rows = read_trace(folder / (name + '.csv'))
    marks = [row['detail'] for row in rows if row['event'] == 'mark']
    config, counts = evidence['configuration'], evidence['counters']
    require(evidence['status'] == 'passed' and evidence['exit_code'] == 0, 'failed process or assertions')
    require((config['policy'], config['capacity'], config['probes'], config['body_ms']) ==
            (policy, 1, 2, body_ms), 'incorrect policy, budget or deadline')
    require('policy:' + policy in marks and 'budget_ms:body:%x' % body_ms in marks,
            'trace configuration differs from case')
    require(counts['event'] == 'stopped' and counts['accepted'] == 2 and
            counts['opened'] == counts['closed'] == marks.count('connection_closed:1') +
            marks.count('connection_closed:2'), 'connection accounting differs from trace')
    require(all(counts[key] == 0 for key in ('workers_remaining', 'probes_remaining',
            'reservations_remaining', 'owned_fds_remaining', 'fallback_connection_closes')),
            'resources survived task exit')
    if arrival:
        observations = evidence['client_observations']
        slow, new = observations['slow'], observations['newcomer']
        early = arrival == 'early'
        for item in (slow, new):
            require(math.isfinite(item['attempted_ms']) and item['attempted_ms'] >= 0,
                    'invalid client timestamp')
        require((slow['scheduled_ms'], new['scheduled_ms']) == (350, 150 if early else 550),
                'unexpected client schedule')
        require(new['attempted_ms'] < slow['attempted_ms'] if early else
                slow['attempted_ms'] < new['attempted_ms'], 'client attempt order reversed')
        slow_ok = body_ms != 60 and not (early and policy == 'phase-aware')
        new_ok = not (early and policy == 'reject' and body_ms == 3000)
        for item, ok, size in ((slow, slow_ok, 8), (new, new_ok, 5)):
            require(item['received_full_response'] is ok and item['received_bytes'] == (size if ok else 0)
                    and item['connection_end'] in ('eof', 'reset'), 'client observation differs from case')
    else:
        slow_ok, new_ok = False, policy == 'phase-aware'
    reclaimed = policy == 'phase-aware' and (arrival is None or arrival == 'early')
    expected = {'reclaimed': (reclaimed, 'reclaim:1>2'),
                'body_timeouts': (body_ms == 60, 'phase_timeout:1:body'),
                'probe_rejected': (policy == 'byte-stalled', 'probe_rejected:2'),
                'direct_rejected': (policy == 'reject' and not new_ok, 'capacity_reject:2')}
    for counter, (value, mark) in expected.items():
        require(counts[counter] == marks.count(mark) == int(value), counter + ' differs from case or trace')
    require(counts['requests_completed'] == int(slow_ok) + int(new_ok)
            and marks.count('request_complete:1') == int(slow_ok)
            and marks.count('request_complete:2') == int(new_ok), 'completion mismatch')
    return name


def verify(folder):
    errors = []
    try:
        check_basics(folder / 'check-results')
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        errors.append('check-results: ' + str(error))
    cases = [(policy, 3000, None) for policy in ('reject', 'byte-stalled', 'phase-aware')]
    cases += [(policy, deadline, arrival) for policy, deadline in
              [('phase-aware', 3000), ('reject', 3000), ('reject', 60)] for arrival in ('early', 'late')]
    for policy, deadline, arrival in cases:
        try:
            check_case(folder / 'admission', policy, deadline, arrival)
        except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
            errors.append(f'{policy}/{deadline}/{arrival or "header"}: {error}')
    # Older archives have no saved audit. Always recompute from the actual CSV.
    try:
        timeline = audit((folder / 'admission' / 'request-phase-aware.csv').read_bytes())
        report = folder / 'handoff.json'
        if report.exists():
            require(read_json(report) == timeline, 'saved handoff differs from CSV')
    except (OSError, ValueError, csv.Error) as error:
        errors.append('handoff: ' + str(error))
    return errors


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    errors = verify(folder)
    codes = read_json(folder / 'command-status.json')
    passed = all(codes[key] == 0 for key in ('check_linux_exit', 'admission_demo_exit',
                 'check_log_exit', 'demo_log_exit')) and not errors
    result = dict(codes, expected_admission_pairs=9, evidence_errors=errors, passed=passed)
    (folder / 'acceptance.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))
    sys.exit(0 if passed else 1)
