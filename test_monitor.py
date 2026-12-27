"""Unit tests for providers.monitor using mocks only."""
from datetime import datetime, timezone
import io
import json
import os
import queue
import subprocess
import threading
import time
import unittest
from unittest.mock import patch

import providers
from providers import monitor


class FakePipeWriter:
    def __init__(self, on_line):
        self._on_line = on_line
        self._buf = bytearray()
        self.closed = False

    def write(self, data):
        if self.closed:
            raise BrokenPipeError('closed')
        self._buf.extend(data if isinstance(data, (bytes, bytearray)) else data.encode('utf-8'))
        while b'\n' in self._buf:
            idx = self._buf.index(b'\n')
            line = bytes(self._buf[:idx])
            del self._buf[:idx + 1]
            self._on_line(line)
        return len(data)

    def flush(self):
        pass

    def close(self):
        self.closed = True


class FakePipeReader:
    def __init__(self, q):
        self._q = q
        self.closed = False

    def readline(self):
        if self.closed:
            return b''
        item = self._q.get()
        return b'' if item is None else item

    def close(self):
        self.closed = True
        self._q.put(None)


class FakeCodexProcess:
    """Interactive fake codex app-server speaking line-delimited JSON-RPC over stdio."""

    def __init__(self, handler, stderr_bytes=b'WARNING: benign stderr noise\n', hang=False):
        self._handler = handler
        self._hang = hang
        self._out_q = queue.Queue()
        self.received = []
        self.stdin = FakePipeWriter(self._handle_line)
        self.stdout = FakePipeReader(self._out_q)
        self.stderr = io.BytesIO(stderr_bytes)
        self.returncode = None
        self.terminated = False
        self.killed = False

    def _emit(self, raw):
        if isinstance(raw, dict):
            raw = (json.dumps(raw) + '\n').encode('utf-8')
        elif isinstance(raw, str):
            raw = raw.encode('utf-8')
        self._out_q.put(raw)

    def _handle_line(self, raw_line):
        msg = json.loads(raw_line.decode('utf-8'))
        self.received.append(msg)
        if self._hang:
            return
        responses = self._handler(msg)
        if responses is None:
            return
        for item in responses:
            self._emit(item)

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        if self.returncode is None:
            self.returncode = 0
        self._out_q.put(None)

    def kill(self):
        self.killed = True
        if self.returncode is None:
            self.returncode = -9
        self._out_q.put(None)

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


class FakeCliProcess:
    """Fake non-interactive Popen for agy / claude CLI commands."""

    def __init__(self, stdout=b'', stderr=b'', returncode=0, delay=0.0, timeout_error=False):
        self._stdout = stdout if isinstance(stdout, bytes) else stdout.encode('utf-8')
        self._stderr = stderr if isinstance(stderr, bytes) else stderr.encode('utf-8')
        self.returncode = returncode
        self._delay = delay
        self._timeout_error = timeout_error
        self.killed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def communicate(self, input=None, timeout=None):
        if self._delay:
            time.sleep(self._delay)
        if self._timeout_error:
            self._timeout_error = False
            raise subprocess.TimeoutExpired(cmd=['fake'], timeout=timeout or 0)
        return self._stdout, self._stderr

    def kill(self):
        self.killed = True
        self.returncode = -9


class MonitorTests(unittest.TestCase):
    def setUp(self):
        monitor.clear_cache()

    def tearDown(self):
        monitor.clear_cache()

    def test_codex_jsonrpc_handshake_models_and_quotas(self):
        initialized_seen = False

        def codex_handler(msg):
            nonlocal initialized_seen
            method = msg.get('method')
            req_id = msg.get('id')
            if method == 'initialize':
                return [
                    'non-json startup banner\n',
                    {'id': req_id, 'result': {'userAgent': 'codex/test'}},
                ]
            if method == 'initialized':
                initialized_seen = True
                return [{'method': 'account/updated', 'params': {'email': 'private@example.com'}}]
            self.assertTrue(initialized_seen, 'RPC called before initialized notification')
            if method == 'model/list':
                cursor = (msg.get('params') or {}).get('cursor')
                if not cursor:
                    return [
                        {'method': 'account/rateLimits/updated', 'params': {}},
                        {
                            'id': req_id,
                            'result': {
                                'data': [
                                    {'id': 'gpt-5.4', 'model': 'gpt-5.4', 'displayName': 'GPT-5.4', 'hidden': False},
                                    {'id': 'gpt-hidden', 'model': 'gpt-hidden', 'displayName': 'Hidden', 'hidden': True},
                                    {'id': '-bad-flag', 'model': '-bad-flag', 'displayName': 'Bad', 'hidden': False},
                                ],
                                'nextCursor': 'page-2',
                            },
                        },
                    ]
                return [{
                    'id': req_id,
                    'result': {
                        'data': [
                            {'id': 'gpt-5.3-codex', 'model': 'gpt-5.3-codex', 'displayName': 'GPT-5.3 Codex', 'hidden': False},
                            {'id': 'gpt-5.4', 'model': 'gpt-5.4', 'displayName': 'Duplicate', 'hidden': False},
                        ],
                        'nextCursor': None,
                    },
                }]
            if method == 'account/rateLimits/read':
                return [{
                    'id': req_id,
                    'result': {
                        'accountId': 'acct_secret_123',
                        'rateLimits': {
                            'limitId': 'codex',
                            'limitName': None,
                            'primary': {'usedPercent': 20, 'windowDurationMins': 300, 'resetsAt': 1798394400},
                            'secondary': {'usedPercent': 100, 'windowDurationMins': 10080, 'resetsAt': 1798999200},
                        },
                        'rateLimitsByLimitId': {
                            'codex': {
                                'limitId': 'codex',
                                'limitName': None,
                                'credits': {'hasCredits': True, 'unlimited': False, 'balance': '$42.00'},
                                'primary': {'usedPercent': 20, 'windowDurationMins': 300, 'resetsAt': 1798394400},
                                'secondary': {'usedPercent': 100, 'windowDurationMins': 10080, 'resetsAt': 1798999200},
                            },
                            'spark': {
                                'limitId': 'spark',
                                'limitName': 'Spark',
                                'primary': {'usedPercent': 37.5, 'windowDurationMins': 300, 'resetsAt': 1798394400},
                                'secondary': None,
                            },
                        },
                    },
                }]
            return []

        fake_codex = FakeCodexProcess(codex_handler)

        def fake_command(family):
            return ['/bin/codex'] if family == 'codex' else None

        def fake_start(args, folder, family):
            self.assertEqual(family, 'codex')
            self.assertEqual(args, ['/bin/codex', 'app-server'])
            return fake_codex

        with patch.object(providers, 'command', side_effect=fake_command), \
                patch.object(providers, 'start', side_effect=fake_start):
            snap = monitor.snapshot()

        self.assertEqual(
            [m['method'] for m in fake_codex.received],
            ['initialize', 'initialized', 'model/list', 'model/list', 'account/rateLimits/read'],
        )
        self.assertNotIn('id', fake_codex.received[1])
        self.assertTrue(fake_codex.terminated or fake_codex.killed)

        self.assertEqual(snap['models'], [
            {'id': 'codex:gpt-5.4', 'name': 'GPT-5.4'},
            {'id': 'codex:gpt-5.3-codex', 'name': 'GPT-5.3 Codex'},
        ])
        codex_quotas = [q for q in snap['quotas'] if q['provider'] == 'codex']
        self.assertEqual(codex_quotas, [
            {'provider': 'codex', 'label': '5h', 'remaining': 80, 'reset': 1798394400},
            {'provider': 'codex', 'label': '7d', 'remaining': 0, 'reset': 1798999200},
            {'provider': 'codex', 'label': 'Spark 5h', 'remaining': 62.5, 'reset': 1798394400},
        ])
        serialized = json.dumps(snap)
        self.assertNotIn('acct_secret_123', serialized)
        self.assertNotIn('private@example.com', serialized)
        self.assertNotIn('$42.00', serialized)
        self.assertIsInstance(snap['checked'], int)

    def test_gemini_agy_usage_and_models(self):
        usage_payload = {
            'response': (
                'Model\tWindow\tPercent Remaining\tReset\n'
                'Gemini 4 Neon\t5h\t85%\t2026-12-27T18:00:00Z\n'
                'Gemini 3 Pro\t24h\t0%\t2026-12-28T03:00:00+03:00\n'
                'Gemini Flash\t-\t12.5%\t-\n'
            )
        }
        models_output = (
            'MODEL\tNAME\n'
            'gemini-4-neon-low\tGemini Neon Low\n'
            'gemini-3-pro   Gemini 3 Pro (default)\n'
            'Gemini 2.5 Flash (gemini-2.5-flash)\n'
            'claude-sonnet-4-6\tClaude Sonnet\n'
        )
        seen_cmds = []

        def fake_command(family):
            return ['/bin/agy'] if family == 'gemini' else None

        def fake_start(args, folder, family):
            self.assertEqual(family, 'gemini')
            seen_cmds.append(tuple(args))
            if args == ['/bin/agy', 'usage', '--json']:
                return FakeCliProcess(stdout=json.dumps(usage_payload))
            if args == ['/bin/agy', 'models']:
                return FakeCliProcess(stdout=models_output)
            raise AssertionError(f'Unexpected args: {args}')

        with patch.object(providers, 'command', side_effect=fake_command), \
                patch.object(providers, 'start', side_effect=fake_start):
            snap = monitor.snapshot()

        self.assertIn(('/bin/agy', 'usage', '--json'), seen_cmds)
        self.assertIn(('/bin/agy', 'models'), seen_cmds)
        self.assertEqual(snap['models'], [
            {'id': 'gemini:gemini-4-neon-low', 'name': 'Gemini Neon Low'},
            {'id': 'gemini:gemini-3-pro', 'name': 'Gemini 3 Pro'},
            {'id': 'gemini:gemini-2.5-flash', 'name': 'Gemini 2.5 Flash'},
        ])
        for item in snap['models']:
            self.assertTrue(providers.allowed_model(item['id'], {}))

        expected_t1 = int(datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc).timestamp())
        expected_t2 = int(datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc).timestamp())
        gemini_quotas = [q for q in snap['quotas'] if q['provider'] == 'gemini']
        self.assertEqual(gemini_quotas, [
            {'provider': 'gemini', 'label': 'Gemini 4 Neon 5h', 'remaining': 85, 'reset': expected_t1},
            {'provider': 'gemini', 'label': 'Gemini 3 Pro 24h', 'remaining': 0, 'reset': expected_t2},
            {'provider': 'gemini', 'label': 'Gemini Flash', 'remaining': 12.5, 'reset': None},
        ])

    def test_claude_official_cli_only_and_no_fabricated_metrics(self):
        claude_status = {
            'loggedIn': True,
            'authMethod': 'claude.ai',
            'email': 'user@private.example',
            'orgId': 'org_private_999',
        }

        def fake_command(family):
            return ['/bin/claude'] if family == 'claude' else None

        def fake_start(args, folder, family):
            self.assertEqual(family, 'claude')
            if '/usage' in args:
                return FakeCliProcess(stdout='{"result":"Unavailable"}')
            self.assertEqual(args, ['/bin/claude', 'auth', 'status', '--json'])
            return FakeCliProcess(stdout=json.dumps(claude_status))

        with patch.object(providers, 'command', side_effect=fake_command), \
                patch.object(providers, 'start', side_effect=fake_start):
            snap = monitor.snapshot()

        by_provider = {q['provider']: q for q in snap['quotas']}
        self.assertEqual(set(by_provider), {'codex', 'gemini', 'claude', 'copilot', 'openrouter'})
        for name in ('codex', 'gemini', 'claude', 'copilot', 'openrouter'):
            self.assertIsNone(by_provider[name]['remaining'])
            self.assertIsNone(by_provider[name]['reset'])
        serialized = json.dumps(snap)
        self.assertNotIn('user@private.example', serialized)
        self.assertNotIn('org_private_999', serialized)

    def test_claude_official_cli_with_reported_quota(self):
        claude_status = {
            'loggedIn': True,
            'authMethod': 'claude.ai',
            'quotas': [{'label': '5h', 'remaining': 72, 'reset': '2026-12-27T19:00:00Z'}],
        }

        with patch.object(providers, 'command', side_effect=lambda f: ['/bin/claude'] if f == 'claude' else None), \
                patch.object(providers, 'start', return_value=FakeCliProcess(stdout=json.dumps(claude_status))):
            snap = monitor.snapshot()

        claude_rows = [q for q in snap['quotas'] if q['provider'] == 'claude']
        expected_ts = int(datetime(2026, 12, 27, 19, 0, tzinfo=timezone.utc).timestamp())
        self.assertEqual(claude_rows, [{'provider': 'claude', 'label': '5h', 'remaining': 72, 'reset': expected_ts}])

    def test_cache_60_seconds_and_mutation_isolation(self):
        calls = 0
        fake_mono = [1000.0]
        fake_wall = [1798370000.0]

        def fake_collect():
            nonlocal calls
            calls += 1
            return {
                'models': [{'id': 'codex:gpt-5.4', 'name': f'Run {calls}'}],
                'quotas': [{'provider': 'codex', 'label': '5h', 'remaining': 90, 'reset': None}],
                'checked': int(fake_wall[0]),
            }

        with patch.object(monitor, '_collect', side_effect=fake_collect), \
                patch.object(monitor.time, 'monotonic', side_effect=lambda: fake_mono[0]), \
                patch.object(monitor.time, 'time', side_effect=lambda: fake_wall[0]):
            first = monitor.snapshot()
            self.assertEqual(calls, 1)
            self.assertEqual(first['models'][0]['name'], 'Run 1')
            # Mutate returned snapshot to verify cache isolation
            first['models'].append({'id': 'codex:mutated', 'name': 'Mutated'})
            first['quotas'].clear()

            fake_mono[0] = 1059.9
            fake_wall[0] = 1798370059.0
            second = monitor.snapshot()
            self.assertEqual(calls, 1)
            self.assertEqual(second['models'], [{'id': 'codex:gpt-5.4', 'name': 'Run 1'}])
            self.assertEqual(len(second['quotas']), 1)

            fake_mono[0] = 1060.0
            fake_wall[0] = 1798370060.0
            third = monitor.snapshot()
            self.assertEqual(calls, 2)
            self.assertEqual(third['models'][0]['name'], 'Run 2')
            self.assertEqual(third['checked'], 1798370060)

            fourth = monitor.snapshot(force=True)
            self.assertEqual(calls, 3)
            self.assertEqual(fourth['models'][0]['name'], 'Run 3')

    def test_concurrent_execution_and_bounded_timeouts(self):
        # Verify concurrent execution across probes
        barrier_started = threading.Event()
        active = {'count': 0, 'max': 0}
        lock = threading.Lock()

        def track_sleep(result):
            with lock:
                active['count'] += 1
                active['max'] = max(active['max'], active['count'])
                if active['count'] >= 3:
                    barrier_started.set()
            barrier_started.wait(timeout=0.3)
            time.sleep(0.08)
            with lock:
                active['count'] -= 1
            return result

        with patch.object(monitor, '_probe_codex', side_effect=lambda t: track_sleep(([], []))), \
                patch.object(monitor, '_probe_gemini_models', side_effect=lambda t: track_sleep([])), \
                patch.object(monitor, '_probe_gemini_usage', side_effect=lambda t: track_sleep([])), \
                patch.object(monitor, '_probe_claude', side_effect=lambda t: track_sleep([])):
            t0 = time.monotonic()
            monitor.snapshot()
            elapsed = time.monotonic() - t0

        self.assertGreaterEqual(active['max'], 3)
        self.assertLess(elapsed, 0.5)

        # Verify hung Codex & hung agy processes are terminated within bounded timeout
        monitor.clear_cache()
        hung_codex = FakeCodexProcess(lambda msg: [], hang=True)
        hung_agy = FakeCliProcess(timeout_error=True)

        def fake_command(family):
            return [f'/bin/{family}'] if family in ('codex', 'gemini') else None

        def fake_start(args, folder, family):
            if family == 'codex':
                return hung_codex
            if args == ['/bin/gemini', 'usage', '--json']:
                return hung_agy
            return FakeCliProcess(stdout='gemini-4-neon-low\tGemini Neon Low\n')

        with patch.object(monitor, 'PROBE_TIMEOUT', 0.12), \
                patch.object(monitor, 'SNAPSHOT_TIMEOUT', 0.4), \
                patch.object(providers, 'command', side_effect=fake_command), \
                patch.object(providers, 'start', side_effect=fake_start):
            t0 = time.monotonic()
            snap = monitor.snapshot()
            elapsed = time.monotonic() - t0

        self.assertLess(elapsed, 0.6)
        self.assertTrue(hung_codex.terminated or hung_codex.killed)
        self.assertTrue(hung_agy.killed)
        self.assertEqual(snap['models'], [{'id': 'gemini:gemini-4-neon-low', 'name': 'Gemini Neon Low'}])
        by_provider = {q['provider']: q for q in snap['quotas']}
        self.assertIsNone(by_provider['codex']['remaining'])
        self.assertIsNone(by_provider['gemini']['remaining'])

    def test_partial_codex_rpc_error_and_snapshot_timeout(self):
        def error_on_models(msg):
            method = msg.get('method')
            req_id = msg.get('id')
            if method == 'initialize':
                return [{'id': req_id, 'result': {}}]
            if method == 'initialized':
                return []
            if method == 'model/list':
                return [{'id': req_id, 'error': {'code': -32000, 'message': 'unavailable'}}]
            if method == 'account/rateLimits/read':
                return [{'id': req_id, 'result': {
                    'rateLimits': {'primary': {'usedPercent': 10, 'windowDurationMins': 60, 'resetsAt': 1798390000}}
                }}]
            return []

        with patch.object(providers, 'command', side_effect=lambda f: ['/bin/codex'] if f == 'codex' else None), \
                patch.object(providers, 'start', return_value=FakeCodexProcess(error_on_models)):
            snap = monitor.snapshot()

        self.assertEqual(snap['models'], [])
        codex_rows = [q for q in snap['quotas'] if q['provider'] == 'codex']
        self.assertEqual(codex_rows, [{'provider': 'codex', 'label': '1h', 'remaining': 90, 'reset': 1798390000}])

        # Snapshot hard timeout protects against even a non-cooperative worker
        monitor.clear_cache()
        release = threading.Event()
        self.addCleanup(release.set)

        with patch.object(monitor, 'SNAPSHOT_TIMEOUT', 0.1), \
                patch.object(monitor, '_probe_codex', side_effect=lambda t: (release.wait(2.0), ([], []))[1]), \
                patch.object(monitor, '_probe_gemini_models', return_value=[{'id': 'gemini:gemini-3-pro', 'name': 'Gemini 3 Pro'}]), \
                patch.object(monitor, '_probe_gemini_usage', return_value=[]), \
                patch.object(monitor, '_probe_claude', return_value=[]):
            t0 = time.monotonic()
            snap = monitor.snapshot()
            elapsed = time.monotonic() - t0

        self.assertLess(elapsed, 0.35)
        self.assertEqual(snap['models'], [{'id': 'gemini:gemini-3-pro', 'name': 'Gemini 3 Pro'}])

    def test_no_shell_no_api_keys_or_direct_subprocess(self):
        fake_env = {
            'OPENAI_API_KEY': 'sk-secret-openai',
            'ANTHROPIC_API_KEY': 'sk-secret-anthropic',
            'GEMINI_API_KEY': 'sk-secret-gemini',
            'OPENROUTER_API_KEY': 'sk-secret-openrouter',
            'GITHUB_TOKEN': 'ghp_secret_copilot',
        }
        with patch.dict(os.environ, fake_env), \
                patch.object(subprocess, 'Popen', side_effect=AssertionError('must use providers.start')), \
                patch.object(subprocess, 'run', side_effect=AssertionError('must not call subprocess.run')), \
                patch.object(providers, 'command', return_value=None):
            snap = monitor.snapshot()

        serialized = json.dumps(snap)
        for secret in fake_env.values():
            self.assertNotIn(secret, serialized)
        self.assertEqual(snap['models'], [])
        self.assertEqual(len(snap['quotas']), 5)
        for q in snap['quotas']:
            self.assertIn(q['provider'], ('codex', 'claude', 'gemini', 'copilot', 'openrouter'))
            self.assertIsInstance(q['label'], str)
            self.assertIsNone(q['remaining'])
            self.assertIsNone(q['reset'])


if __name__ == '__main__':
    unittest.main()
