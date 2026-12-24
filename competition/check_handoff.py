"""Check a student's cited CSV lines against a partial-header phase-aware run."""
import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acceptance.handoff import audit


def check(data, lines):
    audit(data)
    reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    if reader.fieldnames != ['time_us', 'tid', 'event', 'detail']:
        raise ValueError('CSV 表头与运行时格式不符')
    rows = {}
    for row in reader:
        rows[reader.line_num] = row
    if any(r['event'] in ('overwritten', 'dropped') for r in rows.values()):
        raise ValueError('轨迹有覆盖或丢失，请使用完整记录')
    marks = {r['detail']: n for n, r in rows.items() if r['event'] == 'mark'}
    if not {'policy:phase-aware', 'victim_phase:1:header', 'reclaim:1>2'} <= marks.keys():
        raise ValueError('请选择部分请求头实验的 request-phase-aware.csv')
    if len(lines) != 5 or sorted(set(lines)) != list(lines) or any(n not in rows for n in lines):
        raise ValueError('五个引用须为文件中依次出现的不同行号，表头计作第一行')
    expected = [('wait_io', 'read_eagain'), ('cancel', 'cancel_requested'),
                ('mark', 'connection_closed:1'), ('done', 'function_return'),
                ('mark', 'probe_promoted:2')]
    citations = []
    for n, event in zip(lines, expected):
        row = rows[n]
        if (row['event'], row['detail']) != event:
            raise ValueError(f'第 {n} 行与所引用的动作不符')
        citations.append(dict(line=n, **row))
    tids = [r['tid'] for r in citations]
    if len(set(tids[:4])) != 1 or tids[4] == tids[0]:
        raise ValueError('请核对旧任务和接管任务的 tid')
    if not (marks.get('phase:1:header', float('inf')) < lines[0]
            < marks.get('request_ready:2', -1) < lines[1] < marks['reclaim:1>2'] < lines[2]):
        raise ValueError('引用与本次请求的等待、就绪或回收顺序不符')
    return dict(trace_sha256=hashlib.sha256(data).hexdigest(), citations=citations)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('lines', type=int, nargs=5, help='等待、取消、关闭、退出、接管的 CSV 行号')
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.csv.read_bytes(), args.lines), indent=2, ensure_ascii=False))
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(1, str(error) + '\n')
