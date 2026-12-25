"""Audit one slot, two connections, no TID reuse. Never infer physical close from a mark."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path


def audit(data):
    reader = csv.reader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    if next(reader, []) != ['time_us', 'tid', 'event', 'detail']:
        raise ValueError('缺少四列运行时表头')
    times, spawned, finished, closed = {}, set(), set(), set()
    owner, last = None, -1
    # A wake-up targets another task; only dispatch grants CPU ownership.
    running = None
    # Order is established by record position, even when microsecond values tie.
    steps = [
        (-1, 'mark', 'policy:phase-aware'),
        (0, 'mark', 'connection_admitted:1'),
        (1, 'mark', 'phase:1:header'),
        (1, 'wait_io', 'read_eagain'),
        (0, 'mark', 'probe_started:2'),
        (2, 'mark', 'request_ready:2'),
        (2, 'mark', 'victim_phase:1:header'),
        (1, 'cancel', 'cancel_requested'),
        (1, 'ready', 'cancel_requested'),
        (2, 'mark', 'reclaim:1>2'),
        (1, 'mark', 'connection_closed:1'),
        (1, 'done', 'function_return'),
        (2, 'mark', 'probe_promoted:2'),
        (2, 'mark', 'request_complete:2'),
        (2, 'mark', 'connection_closed:2'),
        (2, 'done', 'function_return')]
    cursor = 0
    for row in reader:
        n = reader.line_num
        def require(ok, reason):
            if not ok:
                raise ValueError(f'第 {n} 行：{reason}')
        require(len(row) == 4, '列数错误')
        ts, tid, event, detail = row
        require(ts.isdigit() and tid in ('-1','0','1','2'), '时间或任务编号错误')
        ts, tid = int(ts), int(tid)
        require(ts >= last, '时间倒退')
        last = ts
        require(event not in ('dropped','overwritten'), '记录不完整')
        require(event in ('ready', 'running', 'wait_io', 'cancel', 'mark', 'done'), '未知事件')
        require(tid not in finished, '任务退出后仍有事件')
        if event == 'ready' and detail == 'spawn':
            require(tid >= 0 and tid not in spawned, '非本实验的任务复用')
            spawned.add(tid)
        require(tid == -1 or tid in spawned, '未创建的任务')
        if event == 'running' and detail == 'dispatch':
            running = tid
        elif event in ('wait_io', 'done') or (event == 'ready' and detail == 'yield'):
            if running == tid:
                running = None
        if event == 'mark' and detail.startswith(('connection_admitted:', 'probe_promoted:')):
            require(owner is None, f'处理槽仍属于任务 {owner}，接管过早')
            require((tid,detail) in [(0,'connection_admitted:1'),(2,'probe_promoted:2')], '额外准入')
            if detail == 'probe_promoted:2':
                require(running == tid, '接管时探测任务未在运行，请核对旧任务退出后的 dispatch')
            owner = int(detail.split(':')[1])
        if event == 'mark' and detail.startswith('connection_closed:'):
            require(tid != 1 or running == tid, '取消后未见旧任务重新运行')
            require(tid in (1,2) and detail == f'connection_closed:{tid}', '关闭对象不符')
            require(tid not in closed, '重复关闭标记')
            closed.add(tid)
        if event == 'done':
            require(tid == 0 or tid in closed, '退出前未见关闭标记')
            finished.add(tid)
            if owner == tid:
                owner = None
        key = (tid,event,detail)
        if key in steps:
            if key == steps[3] and cursor == 4:
                continue
            require(cursor < len(steps) and steps[cursor] == key, f'事件顺序错误 {detail}')
            times[str(cursor)] = dict(line=n, time_us=ts, tid=tid, event=event, detail=detail)
            cursor += 1
    if cursor != len(steps) or finished != {0,1,2} or owner is not None:
        raise ValueError('轨迹不完整：核对服务退出与处理槽归还')
    return dict(passed=True, sha256=hashlib.sha256(data).hexdigest(),
                cancel_to_promotion_us=times['12']['time_us']-times['7']['time_us'],
                citations=[times[str(i)] for i in (3,7,10,11,12)], timeline=list(times.values()))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('trace', type=Path)
    args = ap.parse_args()
    try:
        print(json.dumps(audit(args.trace.read_bytes()),ensure_ascii=False,indent=2))
    except (OSError,ValueError,csv.Error) as exc:
        ap.exit(1, str(exc)+'\n')
