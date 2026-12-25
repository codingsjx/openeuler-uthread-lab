"""Protocol, admission and ownership regression checks; no performance claims."""
import contextlib
import csv
import errno
import json
import selectors
import socket
import struct
import subprocess
import threading
import time
import unittest
import os
import shutil
import tempfile
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@contextlib.contextmanager
def admission_artifacts(path, name):
    evidence = {'status': 'failed', 'configuration': None, 'counters': None}
    try:
        yield evidence
        evidence['status'] = 'passed'
    except Exception as error:
        evidence['failure'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        destination = os.environ.get('TRACE_TEST_ARTIFACT_DIR')
        if destination:
            folder = Path(destination)
            folder.mkdir(parents=True, exist_ok=True)
            stem = 'request-' + name
            if path.is_file():
                shutil.copyfile(path, folder / (stem + '.csv'))
            (folder / (stem + '.json')).write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')


def capture_server_exit(evidence, process, output, errors):
    evidence['exit_code'] = process.returncode
    if errors:
        evidence['stderr'] = errors
    try:
        evidence['counters'] = json.loads(output)
    except json.JSONDecodeError:
        evidence['stdout'] = output


@contextlib.contextmanager
def server(evidence=None, event_socket=None, **options):
    configuration = {'port': 0, 'limit': 1, 'capacity': 2, 'probes': 2,
                     'header-ms': 3000, 'body-ms': 3000, 'response-ms': 3000,
                     'idle-ms': 3000, 'lifetime-ms': 20000, 'stall-ms': 10}
    configuration.update({key.replace('_', '-'): value for key, value in options.items()})
    binary = 'request_server_sync' if event_socket is not None else 'request_server'
    command = [str(ROOT / 'build' / binary), *['--'+k+'='+str(v) for k, v in configuration.items()]]
    event_options = {}
    if event_socket is not None:
        fd = event_socket.fileno()
        event_options = {'pass_fds': (fd,), 'env': {**os.environ, 'UT_TEST_EVENT_FD': str(fd)}}
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, **event_options)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            if not selector.select(10):
                raise RuntimeError('Request server did not start')
        line = process.stdout.readline()
        if not line:
            raise RuntimeError(process.stderr.read())
        ready = json.loads(line)
        if evidence is not None:
            evidence['configuration'] = ready
            evidence['policy'] = ready['policy']
        yield process, ('127.0.0.1', ready['port']), ready
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if evidence is not None and 'exit_code' not in evidence:
            capture_server_exit(evidence, process, *process.communicate())
        process.stdout.close()
        process.stderr.close()


def exact(connection, size):
    data = b''
    while len(data) < size:
        chunk = connection.recv(size - len(data))
        if not chunk:
            raise EOFError('Incomplete response')
        data += chunk
    return data


def request(connection, payload):
    connection.sendall(struct.pack('!I', len(payload)) + payload)
    return read_response(connection, len(payload))


def read_response(connection, expected_size):
    size, = struct.unpack('!I', exact(connection, 4))
    if size != expected_size:
        raise AssertionError('Response length mismatch')
    return exact(connection, size)


def closed(connection):
    try:
        return connection.recv(1) == b''
    except ConnectionResetError:
        return True


def finish_client(connection):
    connection.shutdown(socket.SHUT_WR)
    if not closed(connection):
        raise AssertionError('Unexpected bytes after response')


def send_final_bytes(connection, data):
    try:
        connection.sendall(data)
        connection.shutdown(socket.SHUT_WR)
    except OSError as error:
        if error.errno not in (errno.EPIPE, errno.ECONNRESET, errno.ENOTCONN):
            raise


def wait_for_event(observer, label):
    deadline = time.monotonic() + 5
    while (remaining := deadline - time.monotonic()) > 0:
        observer.settimeout(remaining)
        try:
            if observer.recv(48) == label:
                return
        except socket.timeout:
            break
    raise TimeoutError(f'Server did not emit {label.decode()}')


def wait_until(start, offset_ms):
    time.sleep(max(0, start + offset_ms / 1000 - time.monotonic()))


def send_slow_remainder(connection, data, start, planned_ms, observation):
    wait_until(start, planned_ms)
    observation['attempted_ms'] = round((time.monotonic() - start) * 1000, 3)
    send_final_bytes(connection, data)


def observe_response(connection, payload):
    expected = struct.pack('!I', len(payload)) + bytes(byte ^ 0x5a for byte in payload)
    data = bytearray()
    end = 'extra_bytes'
    while len(data) <= len(expected):
        try:
            chunk = connection.recv(len(expected) + 1 - len(data))
        except ConnectionResetError:
            end = 'reset'
            break
        except socket.timeout:
            end = 'timeout'
            break
        if not chunk:
            end = 'eof'
            break
        data.extend(chunk)
    return {'received_full_response': data == expected, 'received_bytes': len(data), 'connection_end': end}


class RequestTests(unittest.TestCase):
    def read_admission_trace(self, path):
        with path.open(encoding='utf-8', newline='') as stream:
            events = list(csv.DictReader(stream))
        self.assertTrue(events, 'Empty admission trace')
        self.assertFalse(any(row['event'] in ('overwritten', 'dropped') for row in events),
                         'The admission lesson requires a complete trace')
        return events

    def assert_admission_trace(self, path, policy, victim_phase='header'):
        events = self.read_admission_trace(path)
        marks = [(row['event'], row['detail']) for row in events]
        if policy == 'reject':
            self.assertIn(('mark', 'capacity_reject:2'), marks)
            self.assertNotIn(('mark', 'probe_started:2'), marks)
            return

        expected = [('mark', 'probe_started:2'), ('mark', 'request_ready:2')]
        if policy == 'byte-stalled':
            expected.append(('mark', 'probe_rejected:2'))
        else:
            expected.extend([
                ('mark', f'victim_phase:1:{victim_phase}'), ('cancel', 'cancel_requested'),
                ('mark', 'reclaim:1>2'), ('mark', 'connection_closed:1'),
                ('mark', 'probe_promoted:2'), ('mark', 'request_complete:2'),
            ])

        position = 0
        for entry in expected:
            self.assertIn(entry, marks[position:], f'{policy}: missing or out of order')
            position = marks.index(entry, position) + 1

        if policy == 'phase-aware':
            phase = marks.index(('mark', f'phase:1:{victim_phase}'))
            request_ready = marks.index(('mark', 'request_ready:2'))
            closed = marks.index(('mark', 'connection_closed:1'))
            promoted = marks.index(('mark', 'probe_promoted:2'))
            cancelled = marks.index(('cancel', 'cancel_requested'))
            victim_task = events[closed]['tid']
            self.assertEqual(events[cancelled]['tid'], victim_task)
            self.assertTrue(any(row['tid'] == victim_task and row['event'] == 'wait_io'
                                for row in events[phase + 1:request_ready]),
                            'The victim must have waited for I/O before the new request was ready')
            self.assertTrue(any(row['tid'] == victim_task and row['event'] == 'done'
                                for row in events[closed + 1:promoted]),
                            'The victim must return before the probe takes its slot')

    def finish(self, process, ready, evidence=None):
        output, errors = process.communicate(timeout=10)
        if evidence is not None:
            capture_server_exit(evidence, process, output, errors)
        self.assertEqual(process.returncode, 0, errors)
        result = json.loads(output.strip())
        self.assertEqual(result['accepted'], result['opened'] + result['direct_rejected'])
        self.assertEqual(result['opened'], result['closed'])
        self.assertEqual(result['closed'], sum(result[key] for key in
                         ('clean_closed', 'timeout_closed', 'protocol_closed', 'error_closed',
                          'reclaimed', 'shutdown_closed', 'probe_rejected')))
        for key in ('workers_remaining', 'probes_remaining', 'reservations_remaining', 'owned_fds_remaining',
                    'fallback_connection_closes'):
            self.assertEqual(result[key], 0, key)
        self.assertLessEqual(result['peak_workers'], ready['capacity'])
        self.assertLessEqual(result['peak_probes'], ready['probes'])
        self.assertLessEqual(result['peak_tasks'], ready['task_budget'])
        self.assertLessEqual(result['peak_fds'], ready['fd_budget'])
        return result

    def test_binary_frames_and_persistent_requests(self):
        with server() as (process, address, ready), socket.create_connection(address, timeout=5) as connection:
            for payload in (b'hello', bytes(range(256))*16):
                self.assertEqual(request(connection, payload), bytes(x ^ 0x5a for x in payload))
            finish_client(connection)
            result = self.finish(process, ready)
            self.assertEqual(result['requests_completed'], 2)
            self.assertEqual(result['clean_closed'], 1)

    def test_client_command_interoperates(self):
        with server() as (process, address, ready):
            client = subprocess.run([sys.executable, str(ROOT/'scripts/request_client.py'),
                                     '--port', str(address[1]), '--message', 'demo', '--repeat', '2'],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(client.returncode, 0, client.stderr)
            responses = [json.loads(line) for line in client.stdout.splitlines()]
            self.assertEqual(len(responses), 2)
            self.assertTrue(all(row['verified'] for row in responses))
            self.assertEqual(self.finish(process, ready)['requests_completed'], 2)

    def test_invalid_length_and_truncated_body(self):
        for wire in (struct.pack('!I', 4097), struct.pack('!I', 0), struct.pack('!I', 5)+b'x'):
            with self.subTest(wire=wire), server() as (process, address, ready):
                with socket.create_connection(address, timeout=5) as connection:
                    connection.sendall(wire)
                    connection.shutdown(socket.SHUT_WR)
                    self.assertTrue(closed(connection))
                result = self.finish(process, ready)
                self.assertEqual(result['protocol_closed'], 1)
                self.assertEqual(result['requests_completed'], 0)

    def test_body_deadline_is_not_refreshed_by_trickle(self):
        with server(body_ms=250, lifetime_ms=3000) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as connection:
                connection.sendall(struct.pack('!I', 4096))
                stop = threading.Event()
                def trickle():
                    while not stop.is_set():
                        try:
                            connection.sendall(b'x')
                        except OSError:
                            return
                        stop.wait(0.05)
                thread = threading.Thread(target=trickle, daemon=True)
                thread.start()
                try:
                    self.assertTrue(closed(connection))
                finally:
                    stop.set()
                    thread.join(timeout=5)
            result = self.finish(process, ready)
            self.assertEqual(result['body_timeouts'], 1)
            self.assertEqual(result['lifetime_timeouts'], 0)

    def test_partial_header_three_policies(self):
        for admission in ('reject', 'byte-stalled', 'phase-aware'):
            with self.subTest(admission=admission), tempfile.TemporaryDirectory() as temporary:
                trace = Path(temporary)/'request.csv'
                observer, channel = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
                with observer, channel, admission_artifacts(trace, admission) as evidence, server(
                    evidence=evidence, event_socket=channel, limit=2, capacity=1, admission=admission, trace=trace,
                ) as (process, address, ready):
                    with socket.create_connection(address, timeout=5) as partial:
                        partial.sendall(b'\0')
                        wait_for_event(observer, b'phase:1:header')
                        time.sleep(ready['stall_ms'] / 1000 + 0.02)
                        with socket.create_connection(address, timeout=5) as newcomer:
                            if admission == 'phase-aware':
                                self.assertEqual(request(newcomer, b'valid'), bytes(x ^ 0x5a for x in b'valid'))
                                finish_client(newcomer)
                                self.assertTrue(closed(partial))
                            else:
                                try:
                                    newcomer.sendall(struct.pack('!I', 5)+b'valid')
                                except (ConnectionResetError, BrokenPipeError):
                                    pass
                                self.assertTrue(closed(newcomer))
                                partial.shutdown(socket.SHUT_WR)
                                self.assertTrue(closed(partial))
                    result = self.finish(process, ready, evidence)
                    self.assertEqual(result['reclaimed'], int(admission == 'phase-aware'))
                    self.assertEqual(result['requests_completed'], int(admission == 'phase-aware'))
                    self.assertEqual(result['direct_rejected'], int(admission == 'reject'))
                    self.assertEqual(result['probe_rejected'], int(admission == 'byte-stalled'))
                    self.assert_admission_trace(trace, admission)

    def run_body_pair(self, policy, body_ms, fast_at, trace, evidence):
        """Capture observations without assuming which client wins near the boundary."""
        payload = b'slow'
        slow_at = 350
        observations = {'slow': {'scheduled_ms': slow_at},
                        'newcomer': {'scheduled_ms': fast_at}}
        evidence['client_observations'] = observations
        observer, event_socket = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        with observer, event_socket, server(
            evidence=evidence, event_socket=event_socket, limit=2, capacity=1,
            admission=policy, body_ms=body_ms, trace=trace,
        ) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as slow:
                slow.sendall(struct.pack('!I', len(payload)) + payload[:1])
                wait_for_event(observer, b'phase:1:body')
                start = time.monotonic()
                with ThreadPoolExecutor(max_workers=1) as executor:
                    slow_send = executor.submit(send_slow_remainder, slow, payload[1:],
                                                start, slow_at, observations['slow'])
                    wait_until(start, fast_at)
                    observations['newcomer']['attempted_ms'] = round((time.monotonic() - start) * 1000, 3)
                    with socket.create_connection(address, timeout=5) as newcomer:
                        send_final_bytes(newcomer, struct.pack('!I', 1) + b'B')
                        observations['newcomer'].update(observe_response(newcomer, b'B'))
                    slow_send.result()
                observations['slow'].update(observe_response(slow, payload))
            result = self.finish(process, ready, evidence)
        return observations, result

    def test_slow_body_capacity_tradeoff(self):
        slow_at = 350
        cases = (
            ('phase-aware', 3000, 550, True, True, 0, 0),
            ('phase-aware', 3000, 150, False, True, 1, 0),
            ('reject', 3000, 550, True, True, 0, 0),
            ('reject', 3000, 150, True, False, 0, 0),
            ('reject', 60, 550, False, True, 0, 1),
            ('reject', 60, 150, False, True, 0, 1),
        )
        for policy, body_ms, fast_at, slow_ok, fast_ok, reclaimed, timeouts in cases:
            timing = 'early' if fast_at < slow_at else 'late'
            scenario = f'slow-body-{policy}-{body_ms}ms-{timing}'
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temporary:
                trace = Path(temporary) / 'request.csv'
                with admission_artifacts(trace, scenario) as evidence:
                    observations, result = self.run_body_pair(policy, body_ms, fast_at, trace, evidence)
                    first, second = ('newcomer', 'slow') if timing == 'early' else ('slow', 'newcomer')
                    self.assertLess(observations[first]['attempted_ms'], observations[second]['attempted_ms'],
                                    f'Client attempt order diverged from schedule: {observations}')
                    for client, expected in (('slow', slow_ok), ('newcomer', fast_ok)):
                        actual = observations[client]
                        self.assertIn(actual['connection_end'], ('eof', 'reset'), actual)
                        self.assertEqual(actual['received_full_response'], expected, actual)
                        if not expected:
                            self.assertEqual(actual['received_bytes'], 0, actual)
                    self.assertEqual(result['accepted'], 2)
                    self.assertEqual(result['reclaimed'], reclaimed)
                    self.assertEqual(result['requests_completed'], slow_ok + fast_ok)
                    self.assertEqual(result['direct_rejected'], int(not fast_ok))
                    self.assertEqual(result['timeout_closed'], timeouts)
                    self.assertEqual(result['body_timeouts'], timeouts)
                    if reclaimed:
                        self.assert_admission_trace(trace, 'phase-aware', victim_phase='body')
                    events = self.read_admission_trace(trace)
                    marks = [row['detail'] for row in events if row['event'] == 'mark']
                    self.assertEqual('request_complete:1' in marks, slow_ok)
                    self.assertEqual('request_complete:2' in marks, fast_ok)
                    self.assertEqual('phase_timeout:1:body' in marks, bool(timeouts))
                    if timeouts or timing == 'late':
                        close_reason = 'phase_timeout:1:body' if timeouts else 'request_complete:1'
                        self.assertLess(marks.index(close_reason), marks.index('connection_closed:1'))
                        self.assertLess(marks.index('connection_closed:1'), marks.index('connection_admitted:2'))
                    elif not fast_ok:
                        self.assertLess(marks.index('phase:1:body'), marks.index('capacity_reject:2'))
                        self.assertLess(marks.index('capacity_reject:2'), marks.index('request_complete:1'))

    def test_silent_probe_does_not_hold_up_ready_probe(self):
        with server(limit=3, capacity=1, probes=2, header_ms=2000) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as partial:
                partial.sendall(b'\0'); time.sleep(0.08)
                with socket.create_connection(address, timeout=5) as silent:
                    with socket.create_connection(address, timeout=5) as fast:
                        self.assertEqual(request(fast, b'A'), b'\x1b')
                        finish_client(fast)
                    # The earlier silent probe remains usable after the later
                    # request completes: the acceptor did not wait on that probe.
                    self.assertEqual(request(silent, b'B'), b'\x18')
                    finish_client(silent)
                self.assertTrue(closed(partial))
            result = self.finish(process, ready)
            self.assertEqual(result['requests_completed'], 2)
            self.assertEqual(result['promoted'], 2)
            self.assertEqual(result['timeout_closed'], 0)

    def test_established_idle_session_is_not_reclaimed(self):
        with server(limit=2, capacity=1) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as established:
                self.assertEqual(request(established, b'H'), b'\x12')
                time.sleep(0.04)
                with socket.create_connection(address, timeout=5) as newcomer:
                    newcomer.sendall(struct.pack('!I', 1)+b'N')
                    self.assertTrue(closed(newcomer))
                self.assertEqual(request(established, b'R'), b'\x08')
                finish_client(established)
            result = self.finish(process, ready)
            self.assertEqual(result['reclaimed'], 0)
            self.assertEqual(result['probe_rejected'], 1)
            self.assertEqual(result['requests_completed'], 2)

    def test_malformed_probe_cannot_evict_partial_request(self):
        with server(limit=2, capacity=1) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as partial:
                partial.sendall(b'\0'); time.sleep(0.04)
                with socket.create_connection(address, timeout=5) as malformed:
                    malformed.sendall(struct.pack('!I', 4097))
                    self.assertTrue(closed(malformed))
                partial.sendall(b'\0\0\x01H')
                self.assertEqual(exact(partial, 5), struct.pack('!I', 1)+b'\x12')
                finish_client(partial)
            result = self.finish(process, ready)
            self.assertEqual(result['reclaimed'], 0)
            self.assertEqual(result['protocol_closed'], 1)
            self.assertEqual(result['requests_completed'], 1)

    def test_concurrent_handoffs_preserve_capacity_reservations(self):
        with server(limit=4, capacity=2, probes=2) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as first, socket.create_connection(address, timeout=5) as second:
                first.sendall(b'\0'); second.sendall(b'\0'); time.sleep(0.08)
                errors = []
                barrier = threading.Barrier(2, timeout=5)
                def replace():
                    try:
                        with socket.create_connection(address, timeout=5) as connection:
                            if request(connection, b'X') != b'\x02':
                                raise AssertionError('Bad replacement response')
                            barrier.wait()  # keep the first replacement occupying its slot
                            finish_client(connection)
                    except Exception as error:
                        errors.append(error)
                        barrier.abort()
                threads = [threading.Thread(target=replace) for _ in range(2)]
                for thread in threads: thread.start()
                for thread in threads: thread.join(timeout=10)
                self.assertFalse(any(thread.is_alive() for thread in threads))
                self.assertFalse(errors, errors)
                self.assertTrue(closed(first) and closed(second))
            result = self.finish(process, ready)
            self.assertEqual(result['reclaimed'], 2)
            self.assertEqual(result['requests_completed'], 2)

    def test_probe_budget_rejects_excess_without_reclaim(self):
        with server(limit=4, capacity=1, probes=1) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as partial:
                partial.sendall(b'\0'); time.sleep(0.03)
                with socket.create_connection(address, timeout=5) as silent:
                    time.sleep(0.03)
                    for _ in range(2):
                        with socket.create_connection(address, timeout=5) as excess:
                            self.assertTrue(closed(excess))
                    silent.shutdown(socket.SHUT_WR); self.assertTrue(closed(silent))
                partial.shutdown(socket.SHUT_WR); self.assertTrue(closed(partial))
            result = self.finish(process, ready)
            self.assertEqual(result['direct_rejected'], 2)
            self.assertEqual(result['reclaimed'], 0)

    def test_single_initialization_fd_and_slot_reuse(self):
        with server(limit=65) as (process, address, ready):
            descriptor_directory = Path('/proc')/str(process.pid)/'fd'
            baseline = len(list(descriptor_directory.iterdir()))
            for index in range(64):
                with socket.create_connection(address, timeout=5) as connection:
                    self.assertEqual(request(connection, b'X'), b'\x02')
                    finish_client(connection)
                if index % 16 == 15:
                    self.assertEqual(len(list(descriptor_directory.iterdir())), baseline)
            with socket.create_connection(address, timeout=5) as connection:
                self.assertEqual(request(connection, b'Y'), b'\x03'); finish_client(connection)
            result = self.finish(process, ready)
            self.assertEqual(result['requests_completed'], 65)

    def test_stop_cleans_workers_and_probes(self):
        with server(limit=0, capacity=1, header_ms=60000, lifetime_ms=120000) as (process, address, ready):
            with socket.create_connection(address, timeout=5) as first, socket.create_connection(address, timeout=5) as second:
                first.sendall(b'\0'); second.sendall(b'\0'); time.sleep(0.05)
                process.terminate()
                result = self.finish(process, ready)
                self.assertEqual(result['timeout_closed'], 0)
                self.assertEqual(result['shutdown_closed'], result['opened'])

    def test_task_budget_configuration_is_checked(self):
        result = subprocess.run([str(ROOT/'build/request_server'), '--capacity=31', '--probes=1'], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 2)
        self.assertIn('<= 31', result.stderr)


if __name__ == '__main__':
    unittest.main()
