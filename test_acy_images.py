"""Mock-only unit tests for providers.agy_images (ACP stdio JSON-RPC multimodal)."""
import base64
import io
import json
from pathlib import Path
import queue
import threading
import time
import unittest
from unittest.mock import patch

import providers
from providers import agy_images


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
        if self.closed:
            raise BrokenPipeError('closed')

    def close(self):
        self.closed = True


class FakePipeReader:
    def __init__(self, q):
        self._q = q
        self.closed = False

    def readline(self, size=-1):
        if self.closed:
            return b''
        item = self._q.get()
        return b'' if item is None else item

    def close(self):
        self.closed = True
        self._q.put(None)


class TrackingStderr(io.BytesIO):
    def __init__(self, data=b''):
        super().__init__(data)
        self.bytes_read = 0

    def read(self, size=-1):
        chunk = super().read(size)
        self.bytes_read += len(chunk)
        return chunk


class FakeAcpProcess:
    """Interactive fake `agy --sandbox --no-server acp` process speaking stdio JSON-RPC."""

    def __init__(self, handler, stderr_bytes=b'', hang=False):
        self._handler = handler
        self._hang = hang
        self._out_q = queue.Queue()
        self.received = []
        self.stdin = FakePipeWriter(self._handle_line)
        self.stdout = FakePipeReader(self._out_q)
        self.stderr = TrackingStderr(stderr_bytes)
        self.returncode = None
        self.terminated = False
        self.killed = False
        self.started_event = threading.Event()

    def emit(self, item):
        if item is None:
            self._out_q.put(None)
            return
        if isinstance(item, dict):
            raw = (json.dumps(item) + '\n').encode('utf-8')
        elif isinstance(item, str):
            raw = item.encode('utf-8')
        else:
            raw = item
        self._out_q.put(raw)

    def _handle_line(self, raw_line):
        msg = json.loads(raw_line.decode('utf-8'))
        self.received.append(msg)
        self.started_event.set()
        if self._hang:
            return
        responses = self._handler(msg, self)
        if responses:
            for item in responses:
                self.emit(item)

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        if self.returncode is None:
            self.returncode = 0
        self.stdin.close()
        self._out_q.put(None)

    def kill(self):
        self.killed = True
        if self.returncode is None:
            self.returncode = -9
        self.stdin.close()
        self._out_q.put(None)

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


def standard_handler(*, current_model='gemini-default', image_cap=True, protocol_version=1,
                     chunks=('Hello ', 'world!'), extra_updates=(), stop_reason='end_turn',
                     set_model_error=None, prompt_error=None, on_prompt=None):
    def _handle(msg, proc):
        method = msg.get('method')
        req_id = msg.get('id')
        if method == 'initialize':
            return [
                'non-json startup banner\n',
                {
                    'jsonrpc': '2.0',
                    'id': req_id,
                    'result': {
                        'protocolVersion': protocol_version,
                        'agentCapabilities': {'promptCapabilities': {'image': image_cap}},
                    },
                },
            ]
        if method == 'session/new':
            return [{
                'jsonrpc': '2.0',
                'id': req_id,
                'result': {
                    'sessionId': 'sess-123',
                    'models': {'currentModelId': current_model},
                    'modes': {'currentModeId': 'default', 'availableModes': []},
                },
            }]
        if method == 'session/set_model':
            if set_model_error is not None:
                return [{'jsonrpc': '2.0', 'id': req_id, 'error': set_model_error}]
            return [{'jsonrpc': '2.0', 'id': req_id, 'result': {}}]
        if method == 'session/prompt':
            if on_prompt is not None:
                return on_prompt(msg, proc)
            if prompt_error is not None:
                return [{'jsonrpc': '2.0', 'id': req_id, 'error': prompt_error}]
            out = list(extra_updates)
            for piece in chunks:
                out.append({
                    'jsonrpc': '2.0',
                    'method': 'session/update',
                    'params': {
                        'sessionId': 'sess-123',
                        'update': {
                            'sessionUpdate': 'agent_message_chunk',
                            'content': {'type': 'text', 'text': piece},
                        },
                    },
                })
            out.append({'jsonrpc': '2.0', 'id': req_id, 'result': {'stopReason': stop_reason}})
            return out
        return []
    return _handle


class AgyImagesTests(unittest.TestCase):
    def test_multimodal_success_set_model_and_cleanup(self):
        img1 = b'\xff\xd8\xff\xe0jpeg-one'
        img2 = b'\xff\xd8\xff\xe0jpeg-two'
        lock = threading.RLock()
        run = {}
        seen_proc_in_run = []
        spawn_record = {}

        thought_update = {
            'jsonrpc': '2.0',
            'method': 'session/update',
            'params': {
                'sessionId': 'sess-123',
                'update': {
                    'sessionUpdate': 'agent_thought_chunk',
                    'content': {'type': 'text', 'text': 'secret thought'},
                },
            },
        }

        def on_prompt(msg, proc):
            with lock:
                seen_proc_in_run.append(run.get('proc') is proc)
            return [
                thought_update,
                {
                    'jsonrpc': '2.0',
                    'method': 'session/update',
                    'params': {
                        'sessionId': 'sess-123',
                        'update': {
                            'sessionUpdate': 'agent_message_chunk',
                            'content': {'type': 'text', 'text': '  Chart shows '},
                        },
                    },
                },
                {
                    'jsonrpc': '2.0',
                    'method': 'session/update',
                    'params': {
                        'sessionId': 'sess-123',
                        'update': {
                            'sessionUpdate': 'agent_message_chunk',
                            'content': {'type': 'text', 'text': 'growth.  '},
                        },
                    },
                },
                {'jsonrpc': '2.0', 'id': msg['id'], 'result': {'stopReason': 'end_turn'}},
            ]

        fake_proc = FakeAcpProcess(standard_handler(current_model='gemini-other', on_prompt=on_prompt))

        def fake_start(args, folder, family):
            spawn_record['args'] = args
            spawn_record['folder'] = folder
            spawn_record['family'] = family
            spawn_record['folder_exists_at_start'] = Path(folder).is_dir()
            return fake_proc

        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', side_effect=fake_start):
            result = agy_images.infer('gemini-4-neon-low', 'Describe images', [img1, img2],
                                      lock, lambda: True, run)

        self.assertEqual(result, 'Chart shows growth.')
        self.assertEqual(spawn_record['args'], ['/mock/agy', '--sandbox', '--no-server', 'acp'])
        self.assertEqual(spawn_record['family'], 'gemini')
        self.assertTrue(spawn_record['folder_exists_at_start'])
        self.assertFalse(Path(spawn_record['folder']).exists())
        self.assertEqual(seen_proc_in_run, [True])
        self.assertNotIn('proc', run)

        methods = [m.get('method') for m in fake_proc.received]
        self.assertEqual(methods, ['initialize', 'session/new', 'session/set_model', 'session/prompt'])

        init_msg, new_msg, set_msg, prompt_msg = fake_proc.received
        self.assertEqual(init_msg['params']['protocolVersion'], 1)
        self.assertEqual(init_msg['params']['clientCapabilities'],
                         {'fs': {'readTextFile': False, 'writeTextFile': False}, 'terminal': False})
        self.assertEqual(new_msg['params'], {'cwd': spawn_record['folder'], 'mcpServers': []})
        self.assertEqual(set_msg['params'], {'sessionId': 'sess-123', 'modelId': 'gemini-4-neon-low'})
        self.assertEqual(prompt_msg['params']['sessionId'], 'sess-123')
        self.assertEqual(prompt_msg['params']['prompt'], [
            {'type': 'text', 'text': 'Describe images'},
            {'type': 'image', 'mimeType': 'image/jpeg', 'data': base64.b64encode(img1).decode('ascii')},
            {'type': 'image', 'mimeType': 'image/jpeg', 'data': base64.b64encode(img2).decode('ascii')},
        ])

    def test_skips_set_model_when_already_selected(self):
        fake_proc = FakeAcpProcess(standard_handler(current_model='gemini-4-neon-low', chunks=('OK',)))
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=fake_proc):
            result = agy_images.infer('gemini-4-neon-low', 'Hi', [b'\xff\xd8img'],
                                      threading.RLock(), lambda: True, {})
        self.assertEqual(result, 'OK')
        methods = [m.get('method') for m in fake_proc.received]
        self.assertEqual(methods, ['initialize', 'session/new', 'session/prompt'])

    def test_fails_closed_when_image_capability_absent_or_protocol_mismatch(self):
        for kwargs in ({'image_cap': False}, {'image_cap': None}, {'protocol_version': 2}):
            with self.subTest(**kwargs):
                fake_proc = FakeAcpProcess(standard_handler(**kwargs))
                with patch.object(providers, 'command', return_value=['/mock/agy']), \
                     patch.object(providers, 'start', return_value=fake_proc):
                    with self.assertRaisesRegex(ValueError, '^model_failed$'):
                        agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                         threading.RLock(), lambda: True, {})
                self.assertTrue(fake_proc.killed)

    def test_fails_closed_when_set_model_fails(self):
        fake_proc = FakeAcpProcess(standard_handler(
            current_model='other-model',
            set_model_error={'code': -32602, 'message': 'unknown model'},
        ))
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=fake_proc):
            with self.assertRaisesRegex(ValueError, '^model_failed$'):
                agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                 threading.RLock(), lambda: True, {})
        methods = [m.get('method') for m in fake_proc.received]
        self.assertEqual(methods, ['initialize', 'session/new', 'session/set_model'])
        self.assertTrue(fake_proc.killed)

    def test_declines_request_permission_and_fails_closed(self):
        cases = [
            (
                'session/request_permission',
                [{'optionId': 'allow_1', 'kind': 'allow_once'}, {'optionId': 'rej_1', 'kind': 'reject_once'}],
                {'outcome': {'outcome': 'selected', 'optionId': 'rej_1'}},
            ),
            (
                'requestPermission',
                [{'optionId': 'allow_1', 'kind': 'allow_once'}],
                {'outcome': {'outcome': 'cancelled'}},
            ),
        ]
        for method_name, options, expected_result in cases:
            with self.subTest(method=method_name):
                def on_prompt(msg, proc):
                    return [{
                        'jsonrpc': '2.0',
                        'id': 77,
                        'method': method_name,
                        'params': {'sessionId': 'sess-123', 'options': options},
                    }]

                fake_proc = FakeAcpProcess(standard_handler(current_model='gemini-4-neon-low', on_prompt=on_prompt))
                with patch.object(providers, 'command', return_value=['/mock/agy']), \
                     patch.object(providers, 'start', return_value=fake_proc):
                    with self.assertRaisesRegex(ValueError, '^model_failed$'):
                        agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                         threading.RLock(), lambda: True, {})

                replies = [m for m in fake_proc.received if m.get('id') == 77 and 'result' in m]
                self.assertEqual(len(replies), 1)
                self.assertEqual(replies[0]['result'], expected_result)
                self.assertTrue(fake_proc.killed)

    def test_blocks_tool_call_updates_and_client_tool_requests(self):
        for update_kind in ('tool_call', 'tool_call_update'):
            with self.subTest(update_kind=update_kind):
                def on_prompt(msg, proc, kind=update_kind):
                    return [{
                        'jsonrpc': '2.0',
                        'method': 'session/update',
                        'params': {
                            'sessionId': 'sess-123',
                            'update': {'sessionUpdate': kind, 'toolCallId': 'tc-1'},
                        },
                    }]

                fake_proc = FakeAcpProcess(standard_handler(current_model='gemini-4-neon-low', on_prompt=on_prompt))
                with patch.object(providers, 'command', return_value=['/mock/agy']), \
                     patch.object(providers, 'start', return_value=fake_proc):
                    with self.assertRaisesRegex(ValueError, '^model_failed$'):
                        agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                         threading.RLock(), lambda: True, {})
                self.assertTrue(any(m.get('method') == 'session/cancel' for m in fake_proc.received))
                self.assertTrue(fake_proc.killed)

        def on_fs_request(msg, proc):
            return [{
                'jsonrpc': '2.0',
                'id': 88,
                'method': 'fs/read_text_file',
                'params': {'path': 'secret.txt'},
            }]

        fake_proc = FakeAcpProcess(standard_handler(current_model='gemini-4-neon-low', on_prompt=on_fs_request))
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=fake_proc):
            with self.assertRaisesRegex(ValueError, '^model_failed$'):
                agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                 threading.RLock(), lambda: True, {})
        error_replies = [m for m in fake_proc.received if m.get('id') == 88 and 'error' in m]
        self.assertEqual(len(error_replies), 1)
        self.assertTrue(fake_proc.killed)

    def test_cancellation_before_spawn_and_mid_flight(self):
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start') as mock_start:
            result = agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                      threading.RLock(), lambda: False, {})
        self.assertEqual(result, '')
        mock_start.assert_not_called()

        lock = threading.RLock()
        run = {}
        active = {'ok': True}
        fake_proc = FakeAcpProcess(standard_handler(), hang=True)

        def cancel_soon():
            fake_proc.started_event.wait(timeout=2)
            with lock:
                active['ok'] = False
                proc = run.get('proc')
                if proc is not None and proc.poll() is None:
                    proc.kill()

        canceller = threading.Thread(target=cancel_soon, daemon=True)
        canceller.start()
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=fake_proc):
            result = agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                      lock, lambda: active['ok'], run)
        canceller.join(timeout=2)
        self.assertEqual(result, '')
        self.assertTrue(fake_proc.killed)
        self.assertNotIn('proc', run)

        # Cancellation via is_active flipping False without external kill
        active_flag = {'ok': True}
        hanging_proc = FakeAcpProcess(standard_handler(), hang=True)

        def flip_inactive():
            hanging_proc.started_event.wait(timeout=2)
            with lock:
                active_flag['ok'] = False

        flipper = threading.Thread(target=flip_inactive, daemon=True)
        flipper.start()
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=hanging_proc):
            result = agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                      lock, lambda: active_flag['ok'], run)
        flipper.join(timeout=2)
        self.assertEqual(result, '')
        self.assertTrue(hanging_proc.killed)
        self.assertNotIn('proc', run)

    def test_watchdog_timeout_kills_process_and_fails_closed(self):
        self.assertEqual(agy_images.TIMEOUT_SECONDS, 150)
        fake_proc = FakeAcpProcess(standard_handler(), hang=True)
        run = {}
        start_time = time.monotonic()
        with patch.object(agy_images, 'TIMEOUT_SECONDS', 0.15), \
             patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=fake_proc):
            with self.assertRaisesRegex(ValueError, '^model_failed$'):
                agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                 threading.RLock(), lambda: True, run)
        elapsed = time.monotonic() - start_time
        self.assertLess(elapsed, 2.0)
        self.assertTrue(fake_proc.killed)
        self.assertNotIn('proc', run)

    def test_bounded_stderr_drain(self):
        big_stderr = b'E' * (agy_images.MAX_STDERR_BYTES * 3 + 123)
        fake_proc = FakeAcpProcess(
            standard_handler(current_model='gemini-4-neon-low', chunks=('Done',)),
            stderr_bytes=big_stderr,
        )
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=fake_proc):
            result = agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                      threading.RLock(), lambda: True, {})
        self.assertEqual(result, 'Done')
        self.assertEqual(fake_proc.stderr.bytes_read, len(big_stderr))

    def test_error_conditions_fail_closed(self):
        with patch.object(providers, 'command', return_value=None):
            with self.assertRaisesRegex(ValueError, '^model_failed$'):
                agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                 threading.RLock(), lambda: True, {})

        for bad_args in (
            ('', 'Hi', [b'img']),
            ('gemini-4-neon-low', 123, [b'img']),
            ('gemini-4-neon-low', 'Hi', ['not-bytes']),
            ('gemini-4-neon-low', 'Hi', [b'']),
        ):
            with self.subTest(bad_args=bad_args):
                with self.assertRaisesRegex(ValueError, '^model_failed$'):
                    agy_images.infer(*bad_args, threading.RLock(), lambda: True, {})

        # Empty response chunks -> fail closed
        empty_proc = FakeAcpProcess(standard_handler(current_model='gemini-4-neon-low', chunks=('   ',)))
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=empty_proc):
            with self.assertRaisesRegex(ValueError, '^model_failed$'):
                agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                 threading.RLock(), lambda: True, {})

        # Premature EOF -> fail closed
        eof_proc = FakeAcpProcess(lambda msg, proc: [None])
        with patch.object(providers, 'command', return_value=['/mock/agy']), \
             patch.object(providers, 'start', return_value=eof_proc):
            with self.assertRaisesRegex(ValueError, '^model_failed$'):
                agy_images.infer('gemini-4-neon-low', 'Hi', [b'img'],
                                 threading.RLock(), lambda: True, {})


if __name__ == '__main__':
    unittest.main()
