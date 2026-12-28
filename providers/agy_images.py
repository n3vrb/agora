"""Multimodal Gemini inference via `agy --sandbox --no-server acp` over stdio JSON-RPC."""
import base64
import json
import queue
import subprocess
import tempfile
import threading
import time

import providers

TIMEOUT_SECONDS = getattr(providers, 'GENERATION_TIMEOUT', 150)
POLL_INTERVAL = 0.05
MAX_STDERR_BYTES = 64 * 1024
MAX_STDOUT_LINE_BYTES = 4 * 1024 * 1024
MAX_STDOUT_BYTES = 16 * 1024 * 1024
MAX_RESPONSE_CHARS = 1024 * 1024
ACP_ARGS = ('--sandbox', '--no-server', 'acp')
PROTOCOL_VERSION = 1


class _Cancelled(Exception):
    pass


def _kill_process(process):
    if process is None:
        return
    try:
        if process.poll() is None:
            process.kill()
    except OSError:
        pass


def _close_stream(stream):
    if stream is None:
        return
    try:
        stream.close()
    except (OSError, ValueError):
        pass


def _is_permission_method(method):
    return (
        method in ('session/request_permission', 'session/requestPermission',
                   'requestPermission', 'request_permission')
        or method.endswith('/request_permission')
        or method.endswith('/requestPermission')
    )


def _decline_permission(params):
    options = params.get('options') if isinstance(params, dict) else None
    if isinstance(options, list):
        for kind in ('reject_always', 'reject_once'):
            for option in options:
                if (isinstance(option, dict) and option.get('kind') == kind
                        and isinstance(option.get('optionId'), str) and option['optionId']):
                    return {'outcome': {'outcome': 'selected', 'optionId': option['optionId']}}
    return {'outcome': {'outcome': 'cancelled'}}


def _is_tool_update(kind):
    return isinstance(kind, str) and (kind in ('tool_call', 'tool_call_update') or 'tool_call' in kind)


def _build_prompt_blocks(prompt, images):
    blocks = [{'type': 'text', 'text': prompt}]
    for image in images:
        blocks.append({
            'type': 'image',
            'mimeType': 'image/jpeg',
            'data': base64.b64encode(bytes(image)).decode('ascii'),
        })
    return blocks


def _validate_inputs(variant, prompt, images, lock, is_active, run):
    if not isinstance(variant, str) or not variant.strip():
        raise ValueError('model_failed')
    if not isinstance(prompt, str):
        raise ValueError('model_failed')
    if not isinstance(images, (list, tuple)):
        raise ValueError('model_failed')
    for image in images:
        if not isinstance(image, (bytes, bytearray)) or not image:
            raise ValueError('model_failed')
    if lock is None or not callable(is_active) or not isinstance(run, dict):
        raise ValueError('model_failed')


def infer(variant, prompt, images, lock, is_active, run):
    """Run one multimodal Gemini prompt over ACP stdio JSON-RPC and return assistant text."""
    _validate_inputs(variant, prompt, images, lock, is_active, run)

    base_cmd = providers.command('gemini')
    if not base_cmd:
        raise ValueError('model_failed')
    cmd = list(base_cmd) + list(ACP_ARGS)

    def _check_active():
        with lock:
            return bool(is_active())

    timeout = float(TIMEOUT_SECONDS)
    if timeout <= 0:
        raise ValueError('model_failed')

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        process = None
        try:
            with lock:
                if not is_active():
                    return ''
                process = run['proc'] = providers.start(cmd, folder, 'gemini')
        except OSError as error:
            raise ValueError('model_failed') from error

        lines = queue.Queue()
        stdout_overflow = threading.Event()
        timed_out = threading.Event()
        stderr_buf = bytearray()
        session_id = None
        completed = False

        def _on_timeout():
            timed_out.set()
            _kill_process(process)

        timer = threading.Timer(timeout, _on_timeout)
        timer.daemon = True

        def _read_stdout():
            stream = getattr(process, 'stdout', None)
            if stream is None:
                lines.put(None)
                return
            total = 0
            try:
                while True:
                    try:
                        raw = stream.readline(MAX_STDOUT_LINE_BYTES + 1)
                    except TypeError:
                        raw = stream.readline()
                    if not raw:
                        break
                    if len(raw) > MAX_STDOUT_LINE_BYTES:
                        stdout_overflow.set()
                        _kill_process(process)
                        break
                    total += len(raw)
                    if total > MAX_STDOUT_BYTES:
                        stdout_overflow.set()
                        _kill_process(process)
                        break
                    lines.put(raw)
            except (OSError, ValueError):
                pass
            finally:
                lines.put(None)

        def _drain_stderr():
            stream = getattr(process, 'stderr', None)
            if stream is None:
                return
            try:
                while True:
                    chunk = stream.read(4096)
                    if not chunk:
                        break
                    if isinstance(chunk, str):
                        chunk = chunk.encode('utf-8', errors='replace')
                    remaining = MAX_STDERR_BYTES - len(stderr_buf)
                    if remaining > 0:
                        stderr_buf.extend(chunk[:remaining])
            except (OSError, ValueError):
                pass

        out_thread = threading.Thread(target=_read_stdout, daemon=True)
        err_thread = threading.Thread(target=_drain_stderr, daemon=True)
        deadline = time.monotonic() + timeout
        timer.start()
        out_thread.start()
        err_thread.start()

        chunks = []
        collected_len = 0

        def _send(payload):
            stream = getattr(process, 'stdin', None)
            if stream is None:
                raise OSError('missing stdin')
            data = (json.dumps(payload, separators=(',', ':')) + '\n').encode('utf-8')
            stream.write(data)
            stream.flush()

        def _cancel_session():
            if session_id is None:
                return
            try:
                _send({'jsonrpc': '2.0', 'method': 'session/cancel', 'params': {'sessionId': session_id}})
            except (OSError, BrokenPipeError, ValueError):
                pass

        def _wait_response(expected_id, *, collect_chunks=False):
            nonlocal collected_len
            while True:
                if not _check_active():
                    raise _Cancelled()
                if timed_out.is_set() or stdout_overflow.is_set():
                    raise ValueError('model_failed')
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out.set()
                    _kill_process(process)
                    raise ValueError('model_failed')
                try:
                    raw = lines.get(timeout=min(POLL_INTERVAL, remaining))
                except queue.Empty:
                    continue
                if raw is None:
                    if not _check_active():
                        raise _Cancelled()
                    raise ValueError('model_failed')
                text = (raw.decode('utf-8', errors='replace')
                        if isinstance(raw, (bytes, bytearray)) else str(raw)).strip()
                if not text:
                    continue
                try:
                    message = json.loads(text)
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue

                method = message.get('method')
                if isinstance(method, str):
                    if 'id' in message and message['id'] is not None:
                        if _is_permission_method(method):
                            reply = {
                                'jsonrpc': '2.0',
                                'id': message['id'],
                                'result': _decline_permission(message.get('params')),
                            }
                        else:
                            reply = {
                                'jsonrpc': '2.0',
                                'id': message['id'],
                                'error': {'code': -32601, 'message': 'Method not permitted'},
                            }
                        try:
                            _send(reply)
                        except (OSError, BrokenPipeError, ValueError):
                            pass
                        _cancel_session()
                        raise ValueError('model_failed')

                    if method == 'session/update':
                        params = message.get('params')
                        if isinstance(params, dict) and params.get('sessionId') in (None, session_id):
                            update = params.get('update')
                            if isinstance(update, dict):
                                kind = update.get('sessionUpdate')
                                if _is_tool_update(kind):
                                    _cancel_session()
                                    raise ValueError('model_failed')
                                if collect_chunks and kind == 'agent_message_chunk':
                                    content = update.get('content')
                                    if isinstance(content, dict):
                                        block_type = content.get('type')
                                        if block_type in ('tool_use', 'tool_call'):
                                            _cancel_session()
                                            raise ValueError('model_failed')
                                        if block_type in (None, 'text') and isinstance(content.get('text'), str):
                                            piece = content['text']
                                            collected_len += len(piece)
                                            if collected_len > MAX_RESPONSE_CHARS:
                                                raise ValueError('model_failed')
                                            chunks.append(piece)
                    continue

                if type(message.get('id')) is int and message['id'] == expected_id:
                    if 'error' in message and message['error'] is not None:
                        raise ValueError('model_failed')
                    if 'result' not in message:
                        raise ValueError('model_failed')
                    return message['result']

        try:
            req_id = 1
            _send({
                'jsonrpc': '2.0',
                'id': req_id,
                'method': 'initialize',
                'params': {
                    'protocolVersion': PROTOCOL_VERSION,
                    'clientCapabilities': {
                        'fs': {'readTextFile': False, 'writeTextFile': False},
                        'terminal': False,
                    },
                    'clientInfo': {'name': 'agora', 'version': '1.3.2'},
                },
            })
            init_result = _wait_response(req_id)
            if not isinstance(init_result, dict):
                raise ValueError('model_failed')
            proto = init_result.get('protocolVersion')
            if type(proto) is not int or proto != PROTOCOL_VERSION:
                raise ValueError('model_failed')
            caps = init_result.get('agentCapabilities')
            prompt_caps = caps.get('promptCapabilities') if isinstance(caps, dict) else None
            if not isinstance(prompt_caps, dict) or prompt_caps.get('image') is not True:
                raise ValueError('model_failed')

            req_id += 1
            _send({
                'jsonrpc': '2.0',
                'id': req_id,
                'method': 'session/new',
                'params': {'cwd': folder, 'mcpServers': []},
            })
            session_result = _wait_response(req_id)
            if not isinstance(session_result, dict):
                raise ValueError('model_failed')
            session_id = session_result.get('sessionId')
            if not isinstance(session_id, str) or not session_id:
                raise ValueError('model_failed')
            models = session_result.get('models')
            current_model = models.get('currentModelId') if isinstance(models, dict) else None

            if current_model != variant:
                req_id += 1
                _send({
                    'jsonrpc': '2.0',
                    'id': req_id,
                    'method': 'session/set_model',
                    'params': {'sessionId': session_id, 'modelId': variant},
                })
                set_result = _wait_response(req_id)
                if isinstance(set_result, dict):
                    returned_model = set_result.get('currentModelId', set_result.get('modelId'))
                    if returned_model is None and isinstance(set_result.get('models'), dict):
                        returned_model = set_result['models'].get('currentModelId')
                    if returned_model is not None and returned_model != variant:
                        raise ValueError('model_failed')

            req_id += 1
            _send({
                'jsonrpc': '2.0',
                'id': req_id,
                'method': 'session/prompt',
                'params': {
                    'sessionId': session_id,
                    'prompt': _build_prompt_blocks(prompt, images),
                },
            })
            prompt_result = _wait_response(req_id, collect_chunks=True)
            if not isinstance(prompt_result, dict):
                raise ValueError('model_failed')
            stop_reason = prompt_result.get('stopReason')
            if stop_reason == 'cancelled':
                if not _check_active():
                    return ''
                raise ValueError('model_failed')
            if stop_reason is not None and stop_reason not in ('end_turn', 'max_tokens'):
                raise ValueError('model_failed')
            if not _check_active():
                return ''
            answer = ''.join(chunks).strip()
            if not answer:
                raise ValueError('model_failed')
            completed = True
            return answer
        except _Cancelled:
            return ''
        except (OSError, BrokenPipeError, ValueError) as error:
            if not _check_active():
                return ''
            if isinstance(error, ValueError) and str(error) == 'model_failed':
                raise
            raise ValueError('model_failed') from error
        finally:
            timer.cancel()
            _close_stream(getattr(process, 'stdin', None))
            if process.poll() is None:
                if completed:
                    try:
                        process.wait(timeout=0.2)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                if process.poll() is None:
                    try:
                        if completed and hasattr(process, 'terminate'):
                            process.terminate()
                            process.wait(timeout=0.3)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                if process.poll() is None:
                    _kill_process(process)
                    try:
                        process.wait(timeout=1.0)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
            _close_stream(getattr(process, 'stdout', None))
            _close_stream(getattr(process, 'stderr', None))
            out_thread.join(timeout=0.5)
            err_thread.join(timeout=0.5)
            with lock:
                if run.get('proc') is process:
                    run.pop('proc', None)
