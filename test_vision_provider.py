"""Mocked unit tests for native visual input in providers."""
import base64
import json
import os
from pathlib import Path
import subprocess
import threading
import unittest
from unittest.mock import patch

import providers

JPEG_1 = b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9'
JPEG_2 = b'\xff\xd8\xff\xdb\x00\x04\x00\x01\xff\xd9'


class FakeProcess:
    def __init__(self, stdout=b'ok', stderr=b'', returncode=0, on_communicate=None, timeout=False):
        self.stdout_data = stdout
        self.stderr_data = stderr
        self.returncode = returncode
        self.on_communicate = on_communicate
        self.timeout = timeout
        self.payload = None
        self.killed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def communicate(self, payload=None, timeout=None):
        if self.timeout and not self.killed:
            raise subprocess.TimeoutExpired(cmd=['fake'], timeout=timeout)
        self.payload = payload
        if self.on_communicate is not None:
            self.on_communicate(payload, timeout)
        return self.stdout_data, self.stderr_data

    def kill(self):
        self.killed = True


class VisionSupportTests(unittest.TestCase):
    def test_supports_vision_matrix(self):
        supported = [
            'codex',
            'codex:gpt-5.4',
            'claude',
            'claude:sonnet',
            'claude:opus',
            'claude:haiku',
            'gemini:gemini-4-neon-low',
            'ollama:llava',
            'ollama:qwen2.5vl:7b',
            'openrouter:openai/gpt-4o',
            'openrouter:anthropic/claude-3.5-sonnet:beta',
        ]
        for model in supported:
            with self.subTest(model=model):
                result = providers.supports_vision(model)
                self.assertIs(result, True)

        unsupported = [
            'copilot',
            'copilot:gpt-5',
            None,
            '',
            123,
            'codex:-bad',
            'unknown:model',
            'ollama:',
            'openrouter:invalid',
        ]
        for model in unsupported:
            with self.subTest(model=model):
                result = providers.supports_vision(model)
                self.assertIs(result, False)


class CodexVisionTests(unittest.TestCase):
    def test_codex_sends_image_temp_files_before_trailing_dash_and_cleans_up(self):
        captured = {}
        seen_paths = []
        seen_bytes = []

        def fake_start(args, folder, family):
            captured['args'] = list(args)
            captured['folder'] = folder
            captured['family'] = family

            def on_comm(payload, timeout):
                for idx, token in enumerate(args):
                    if token == '--image':
                        path = Path(args[idx + 1])
                        seen_paths.append(path)
                        self.assertTrue(path.is_file())
                        seen_bytes.append(path.read_bytes())

            return FakeProcess(stdout=b'  chart shows growth  \n', on_communicate=on_comm)

        run = {}
        with patch.object(providers, 'command', return_value=['codex.exe']), \
                patch.object(providers, 'auth_status', return_value=True), \
                patch.object(providers, 'start', side_effect=fake_start):
            answer = providers.infer(
                'codex:gpt-5',
                'Describe these images',
                {},
                threading.RLock(),
                lambda: True,
                run,
                images=[JPEG_1, JPEG_2],
            )

        self.assertEqual(answer, 'chart shows growth')
        args = captured['args']
        self.assertEqual(captured['family'], 'codex')
        self.assertEqual(args[0:2], ['codex.exe', 'exec'])
        self.assertEqual(args[-1], '-')
        dash_idx = len(args) - 1
        image_flag_indices = [i for i, token in enumerate(args) if token == '--image']
        self.assertEqual(len(image_flag_indices), 2)
        for idx in image_flag_indices:
            self.assertLess(idx + 1, dash_idx)
        # Ensure a flag separates --image <FILE>... from trailing '-' so clap cannot swallow '-'.
        self.assertTrue(args[image_flag_indices[-1] + 2].startswith('-'))
        self.assertNotEqual(args[image_flag_indices[-1] + 2], '-')
        self.assertIn('-m', args)
        self.assertEqual(args[args.index('-m') + 1], 'gpt-5')
        # Protections preserved, no bypass flags.
        for flag in ('--ignore-user-config', '--ignore-rules', '--no-subagents',
                     '--ephemeral', '--skip-git-repo-check'):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index('--web-search') + 1], 'disabled')
        self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')
        self.assertEqual(args[args.index('-c') + 1], 'features.shell_tool=false')
        self.assertNotIn('--dangerously-bypass-approvals-and-sandbox', args)
        self.assertEqual(seen_bytes, [JPEG_1, JPEG_2])
        self.assertEqual(run['proc'].payload, b'Describe these images')
        for path in seen_paths:
            self.assertFalse(path.exists())
        self.assertFalse(Path(captured['folder']).exists())

    def test_codex_text_only_preserves_original_args(self):
        captured = {}

        def fake_start(args, folder, family):
            captured['args'] = list(args)
            return FakeProcess(stdout=b'plain text')

        for images in (None, []):
            with self.subTest(images=images):
                with patch.object(providers, 'command', return_value=['codex.exe']), \
                        patch.object(providers, 'auth_status', return_value=True), \
                        patch.object(providers, 'start', side_effect=fake_start):
                    answer = providers.infer('codex', 'Hello', {}, threading.RLock(), lambda: True, {}, images=images)
                self.assertEqual(answer, 'plain text')
                self.assertNotIn('--image', captured['args'])
                self.assertEqual(captured['args'][-1], '-')

    def test_codex_cleans_up_temp_files_on_failure_and_timeout(self):
        for mode in ('failed', 'timeout'):
            with self.subTest(mode=mode):
                created_paths = []

                def fake_start(args, folder, family):
                    for idx, token in enumerate(args):
                        if token == '--image':
                            path = Path(args[idx + 1])
                            self.assertTrue(path.is_file())
                            created_paths.append(path)
                    if mode == 'timeout':
                        return FakeProcess(timeout=True)
                    return FakeProcess(returncode=1)

                expected_error = '^model_timeout$' if mode == 'timeout' else '^model_failed$'
                with patch.object(providers, 'command', return_value=['codex.exe']), \
                        patch.object(providers, 'auth_status', return_value=True), \
                        patch.object(providers, 'start', side_effect=fake_start):
                    with self.assertRaisesRegex(ValueError, expected_error):
                        providers.infer('codex', 'Hello', {}, threading.RLock(), lambda: True, {}, images=[JPEG_1])

                self.assertEqual(len(created_paths), 1)
                self.assertFalse(created_paths[0].exists())


class ClaudeVisionTests(unittest.TestCase):
    def test_claude_sends_stream_json_base64_images_with_required_flags(self):
        captured = {}
        stream_out = b'\n'.join([
            json.dumps({'type': 'system', 'subtype': 'init'}).encode(),
            json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'draft'}]}}).encode(),
            json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': '  seen image  '}).encode(),
        ]) + b'\n'

        def fake_start(args, folder, family):
            captured['args'] = list(args)
            captured['family'] = family
            proc = FakeProcess(stdout=stream_out)
            captured['proc'] = proc
            return proc

        run = {}
        with patch.object(providers, 'command', return_value=['claude.exe']), \
                patch.object(providers, 'auth_status', return_value=True), \
                patch.object(providers, 'start', side_effect=fake_start):
            answer = providers.infer(
                'claude:opus',
                'What is in the photos?',
                {},
                threading.RLock(),
                lambda: True,
                run,
                images=[JPEG_1, JPEG_2],
            )

        self.assertEqual(answer, 'seen image')
        self.assertEqual(captured['family'], 'claude')
        args = captured['args']
        self.assertIn('-p', args)
        self.assertEqual(args[args.index('--model') + 1], 'opus')
        self.assertEqual(args[args.index('--input-format') + 1], 'stream-json')
        self.assertEqual(args[args.index('--output-format') + 1], 'stream-json')
        self.assertIn('--verbose', args)
        # Protections preserved, no permission or tool bypass.
        self.assertEqual(args[args.index('--tools') + 1], '')
        self.assertIn('--strict-mcp-config', args)
        self.assertIn('--no-session-persistence', args)
        self.assertIn('--disable-slash-commands', args)
        self.assertEqual(args[args.index('--setting-sources') + 1], '')
        for forbidden in ('--dangerously-skip-permissions', '--allow-dangerously-skip-permissions',
                          'bypassPermissions'):
            self.assertNotIn(forbidden, args)

        raw_payload = captured['proc'].payload
        self.assertTrue(raw_payload.endswith(b'\n'))
        sent = json.loads(raw_payload.decode('utf-8'))
        self.assertEqual(sent, {
            'type': 'user',
            'message': {
                'role': 'user',
                'content': [
                    {'type': 'text', 'text': 'What is in the photos?'},
                    {
                        'type': 'image',
                        'source': {
                            'type': 'base64',
                            'media_type': 'image/jpeg',
                            'data': base64.b64encode(JPEG_1).decode('ascii'),
                        },
                    },
                    {
                        'type': 'image',
                        'source': {
                            'type': 'base64',
                            'media_type': 'image/jpeg',
                            'data': base64.b64encode(JPEG_2).decode('ascii'),
                        },
                    },
                ],
            },
        })

    def test_claude_stream_errors_raise_model_failed(self):
        error_outputs = [
            json.dumps({'type': 'result', 'subtype': 'error_during_execution', 'is_error': True, 'result': 'boom'}).encode(),
            json.dumps({'type': 'result', 'subtype': 'error_max_turns', 'is_error': False, 'result': 'partial'}).encode(),
            json.dumps({'type': 'system', 'subtype': 'init'}).encode(),
            b'not json at all',
        ]
        for stdout in error_outputs:
            with self.subTest(stdout=stdout):
                with patch.object(providers, 'command', return_value=['claude.exe']), \
                        patch.object(providers, 'auth_status', return_value=True), \
                        patch.object(providers, 'start', return_value=FakeProcess(stdout=stdout)):
                    with self.assertRaisesRegex(ValueError, '^model_failed$'):
                        providers.infer('claude:sonnet', 'Inspect', {}, threading.RLock(), lambda: True, {}, images=[JPEG_1])

    def test_claude_text_only_preserves_plain_print_mode(self):
        captured = {}

        def fake_start(args, folder, family):
            captured['args'] = list(args)
            proc = FakeProcess(stdout=b'  hello text  ')
            captured['proc'] = proc
            return proc

        for images in (None, []):
            with self.subTest(images=images):
                with patch.object(providers, 'command', return_value=['claude.exe']), \
                        patch.object(providers, 'auth_status', return_value=True), \
                        patch.object(providers, 'start', side_effect=fake_start):
                    answer = providers.infer('claude:sonnet', 'Hi', {}, threading.RLock(), lambda: True, {}, images=images)
                self.assertEqual(answer, 'hello text')
                self.assertNotIn('--input-format', captured['args'])
                self.assertNotIn('--output-format', captured['args'])
                self.assertNotIn('--verbose', captured['args'])
                self.assertEqual(captured['proc'].payload, b'Hi')


class HttpVisionTests(unittest.TestCase):
    def test_ollama_sends_base64_images_array(self):
        with patch.object(providers, 'json_url', return_value={'response': '  a red chart  '}) as mock_http:
            answer = providers.infer(
                'ollama:qwen2.5vl:7b',
                'Summarize image',
                {},
                threading.RLock(),
                lambda: True,
                {},
                images=[JPEG_1, JPEG_2],
            )

        self.assertEqual(answer, 'a red chart')
        opener, url, body = mock_http.call_args.args[:3]
        self.assertIs(opener, providers.LOCAL_HTTP)
        self.assertEqual(url, 'http://127.0.0.1:11434/api/generate')
        self.assertEqual(body, {
            'model': 'qwen2.5vl:7b',
            'prompt': 'Summarize image',
            'stream': False,
            'think': False,
            'options': {'num_predict': 800},
            'images': [
                base64.b64encode(JPEG_1).decode('ascii'),
                base64.b64encode(JPEG_2).decode('ascii'),
            ],
        })

    def test_ollama_text_only_omits_images_key(self):
        with patch.object(providers, 'json_url', return_value={'response': 'ok'}) as mock_http:
            answer = providers.infer('ollama:qwen3:8b', 'Hello', {}, threading.RLock(), lambda: True, {}, images=None)

        self.assertEqual(answer, 'ok')
        body = mock_http.call_args.args[2]
        self.assertNotIn('images', body)

    def test_openrouter_sends_multimodal_content_array(self):
        with patch.dict(os.environ, {'OPENROUTER_API_KEY': 'test-key'}), \
                patch.object(providers, 'json_url',
                             return_value={'choices': [{'message': {'content': '  two slides  '}}]}) as mock_http:
            answer = providers.infer(
                'openrouter:openai/gpt-4o',
                'Compare slides',
                {'openrouter': True},
                threading.RLock(),
                lambda: True,
                {},
                images=[JPEG_1, JPEG_2],
            )

        self.assertEqual(answer, 'two slides')
        opener, url, body, headers = mock_http.call_args.args[:4]
        self.assertIs(opener, providers.REMOTE_HTTPS)
        self.assertEqual(url, 'https://openrouter.ai/api/v1/chat/completions')
        self.assertEqual(headers, {'Authorization': 'Bearer test-key'})
        self.assertEqual(body, {
            'model': 'openai/gpt-4o',
            'messages': [{
                'role': 'user',
                'content': [
                    {'type': 'text', 'text': 'Compare slides'},
                    {
                        'type': 'image_url',
                        'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(JPEG_1).decode('ascii')},
                    },
                    {
                        'type': 'image_url',
                        'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(JPEG_2).decode('ascii')},
                    },
                ],
            }],
            'max_tokens': 800,
        })

    def test_openrouter_text_only_keeps_string_content(self):
        with patch.dict(os.environ, {'OPENROUTER_API_KEY': 'test-key'}), \
                patch.object(providers, 'json_url',
                             return_value={'choices': [{'message': {'content': 'plain'}}]}) as mock_http:
            answer = providers.infer(
                'openrouter:openai/gpt-4o',
                'Hello',
                {'openrouter': True},
                threading.RLock(),
                lambda: True,
                {},
            )

        self.assertEqual(answer, 'plain')
        body = mock_http.call_args.args[2]
        self.assertEqual(body['messages'], [{'role': 'user', 'content': 'Hello'}])


class UnsupportedAndGuardTests(unittest.TestCase):
    def setUp(self):
        providers.AUTH_OK.clear()

    def test_sign_in_is_rechecked_after_a_while(self):
        with patch.object(providers, 'auth_status', return_value=True) as check:
            self.assertTrue(providers.signed_in('codex', []))
            self.assertTrue(providers.signed_in('codex', []))
            self.assertEqual(check.call_count, 1)
            providers.AUTH_OK['codex'] -= providers.AUTH_TTL + 1
            check.return_value = False
            self.assertFalse(providers.signed_in('codex', []))
            self.assertFalse(providers.signed_in('codex', []))
            self.assertEqual(check.call_count, 3)

    def test_gemini_vision_delegates_to_agy_images_after_auth(self):
        from providers import agy_images

        lock = threading.RLock()
        is_active = lambda: True
        run = {}
        with patch.object(providers, 'command', return_value=['agy.exe']), \
                patch.object(providers, 'auth_status', return_value=True) as mock_auth, \
                patch.object(providers, 'start') as mock_start, \
                patch.object(agy_images, 'infer', return_value='gemini visual answer') as mock_agy:
            answer = providers.infer(
                'gemini:gemini-4-neon-low',
                'Inspect screenshot',
                {},
                lock,
                is_active,
                run,
                images=[JPEG_1, JPEG_2],
            )

        self.assertEqual(answer, 'gemini visual answer')
        mock_auth.assert_called_once_with('gemini', ['agy.exe'])
        mock_agy.assert_called_once_with('gemini-4-neon-low', 'Inspect screenshot', [JPEG_1, JPEG_2],
                                         lock, is_active, run)
        mock_start.assert_not_called()

    def test_unsupported_models_raise_vision_unsupported_without_fallback(self):
        cases = [
            ('copilot', {'copilot': True}),
            ('copilot:gpt-5', {'copilot': True}),
        ]
        for model, settings in cases:
            with self.subTest(model=model):
                with patch.object(providers, 'command') as mock_cmd, \
                        patch.object(providers, 'auth_status') as mock_auth, \
                        patch.object(providers, 'start') as mock_start:
                    with self.assertRaisesRegex(ValueError, '^vision_unsupported$'):
                        providers.infer(
                            model,
                            'Read this image',
                            settings,
                            threading.RLock(),
                            lambda: True,
                            {},
                            images=[JPEG_1],
                        )
                mock_cmd.assert_not_called()
                mock_auth.assert_not_called()
                mock_start.assert_not_called()

    def test_copilot_and_gemini_text_only_preserved(self):
        with patch.object(providers, 'command', return_value=['copilot.exe']), \
                patch.object(providers, 'start', return_value=FakeProcess(stdout=b'copilot ok')) as mock_start:
            answer = providers.infer('copilot', 'Hi', {'copilot': True}, threading.RLock(), lambda: True, {})
        self.assertEqual(answer, 'copilot ok')
        self.assertIn('--deny-tool=*', mock_start.call_args.args[0])

        gemini_out = json.dumps({'event': 'result', 'result': {'response': 'gemini ok'}}).encode() + b'\n'
        with patch.object(providers, 'command', return_value=['agy.exe']), \
                patch.object(providers, 'auth_status', return_value=True), \
                patch.object(providers, 'start', return_value=FakeProcess(stdout=gemini_out)) as mock_start:
            answer = providers.infer('gemini:gemini-4-neon-low', 'Hi', {}, threading.RLock(), lambda: True, {}, images=[])
        self.assertEqual(answer, 'gemini ok')
        self.assertIn('--sandbox', mock_start.call_args.args[0])

    def test_disabled_optional_model_raises_model_disabled_before_vision_check(self):
        with self.assertRaisesRegex(ValueError, '^model_disabled$'):
            providers.infer('copilot', 'Hi', {}, threading.RLock(), lambda: True, {}, images=[JPEG_1])
        with self.assertRaisesRegex(ValueError, '^model_disabled$'):
            providers.infer('openrouter:openai/gpt-4o', 'Hi', {}, threading.RLock(), lambda: True, {}, images=[JPEG_1])

    def test_invalid_images_argument_rejected(self):
        for bad in (JPEG_1, 'not-a-list', 123, [b''], ['not-bytes'], [JPEG_1, None]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, '^invalid$'):
                    providers.infer('codex', 'Hi', {}, threading.RLock(), lambda: True, {}, images=bad)

    def test_cancellation_aborts_before_http_and_subprocess_start(self):
        with patch.object(providers, 'json_url') as mock_http:
            self.assertEqual(
                providers.infer('ollama:llava', 'Hi', {}, threading.RLock(), lambda: False, {}, images=[JPEG_1]),
                '',
            )
        mock_http.assert_not_called()

        with patch.dict(os.environ, {'OPENROUTER_API_KEY': 'test-key'}), \
                patch.object(providers, 'json_url') as mock_http:
            self.assertEqual(
                providers.infer('openrouter:openai/gpt-4o', 'Hi', {'openrouter': True},
                                threading.RLock(), lambda: False, {}, images=[JPEG_1]),
                '',
            )
        mock_http.assert_not_called()

        # Cancel after auth_status succeeds, before Codex subprocess starts.
        states = iter([True, False])
        with patch.object(providers, 'command', return_value=['codex.exe']), \
                patch.object(providers, 'auth_status', return_value=True), \
                patch.object(providers, 'start') as mock_start:
            self.assertEqual(
                providers.infer('codex', 'Hi', {}, threading.RLock(), lambda: next(states), {}, images=[JPEG_1]),
                '',
            )
        mock_start.assert_not_called()

    def test_auth_failure_does_not_start_process(self):
        with patch.object(providers, 'command', return_value=['claude.exe']), \
                patch.object(providers, 'auth_status', return_value=False), \
                patch.object(providers, 'start') as mock_start:
            with self.assertRaisesRegex(ValueError, '^model_auth$'):
                providers.infer('claude:sonnet', 'Hi', {}, threading.RLock(), lambda: True, {}, images=[JPEG_1])
        mock_start.assert_not_called()


if __name__ == '__main__':
    unittest.main()
