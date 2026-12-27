"""Live model discovery and subscription quota snapshot via official provider CLIs."""
from concurrent.futures import ThreadPoolExecutor, wait
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import queue
import re
import subprocess
import tempfile
import threading
import time

import providers

CACHE_TTL = 60.0
PROBE_TIMEOUT = 8.0
SNAPSHOT_TIMEOUT = 10.0
MAX_MODEL_PAGES = 5
MAX_OUTPUT_BYTES = 1024 * 1024
QUOTA_PROVIDERS = ('codex', 'gemini', 'claude', 'copilot', 'openrouter')

PERCENT_RE = re.compile(r'^\s*([+-]?\d+(?:\.\d+)?)\s*%?(?:\s+remaining)?\s*$', re.IGNORECASE)
GEMINI_SLUG_RE = re.compile(
    r'(?<![A-Za-z0-9_.-])(?:gemini:)?(gemini-[A-Za-z0-9_][A-Za-z0-9_.-]{0,100})(?![A-Za-z0-9_.-])',
    re.ASCII,
)
GEMINI_EXACT_RE = re.compile(r'^(?:gemini:)?(gemini-[A-Za-z0-9_][A-Za-z0-9_.-]{0,100})$', re.ASCII)

_CACHE_LOCK = threading.Lock()
_CACHE = {'expires': 0.0, 'data': None}


def clear_cache():
    """Clear the cached monitor snapshot."""
    with _CACHE_LOCK:
        _CACHE['expires'] = 0.0
        _CACHE['data'] = None


def _empty_quota(provider):
    return {'provider': provider, 'label': '', 'remaining': None, 'reset': None}


def _clamp_percent(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    clamped = max(0.0, min(100.0, float(value)))
    rounded = round(clamped, 1)
    return int(rounded) if rounded.is_integer() else rounded


def _parse_percent(raw):
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return _clamp_percent(raw)
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or text.lower() in ('-', '—', 'n/a', 'na', 'none', 'unknown'):
        return None
    match = PERCENT_RE.fullmatch(text)
    if not match:
        return None
    try:
        return _clamp_percent(float(match.group(1)))
    except ValueError:
        return None


def _parse_timestamp(raw):
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        if not math.isfinite(raw) or raw <= 0:
            return None
        value = float(raw)
        if value > 1e12:
            value /= 1000.0
        return int(value)
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or text.lower() in ('-', '—', 'n/a', 'na', 'none', 'unknown'):
        return None
    if text.endswith(('Z', 'z')):
        text = text[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def _format_window_mins(mins):
    if isinstance(mins, bool) or not isinstance(mins, (int, float)) or not math.isfinite(mins) or mins <= 0:
        return None
    whole = int(round(mins))
    if whole <= 0:
        return None
    if whole % 1440 == 0:
        return f'{whole // 1440}d'
    if whole % 60 == 0:
        return f'{whole // 60}h'
    return f'{whole}m'


def _run_cli(args, family, timeout=PROBE_TIMEOUT):
    """Run a non-interactive provider CLI command with a bounded timeout."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            process = providers.start(args, folder, family)
            with process:
                try:
                    out, _ = process.communicate(timeout=timeout)
                except subprocess.TimeoutExpired:
                    process.kill()
                    try:
                        process.communicate(timeout=1)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                    return None
                if process.returncode != 0:
                    return None
                return out[:MAX_OUTPUT_BYTES] if isinstance(out, (bytes, bytearray)) else None
    except OSError:
        return None


def _parse_codex_models(result):
    models = []
    seen = set()
    if not isinstance(result, dict):
        return models
    entries = result.get('data')
    if not isinstance(entries, list):
        return models
    for entry in entries:
        if not isinstance(entry, dict) or entry.get('hidden') is True:
            continue
        raw_slug = entry.get('model') or entry.get('id')
        if not isinstance(raw_slug, str):
            continue
        raw_slug = raw_slug.strip()
        if not raw_slug:
            continue
        if raw_slug.startswith('codex:'):
            model_id = raw_slug
            slug = raw_slug.partition(':')[2]
        else:
            slug = raw_slug
            model_id = f'codex:{slug}'
        if model_id in seen or not providers.allowed_model(model_id, {}):
            continue
        display = entry.get('displayName') or entry.get('name') or slug
        name = str(display).strip() if isinstance(display, str) else slug
        models.append({'id': model_id, 'name': name or slug})
        seen.add(model_id)
    return models


def _parse_rate_limit_window(provider, prefix, slot, window):
    if not isinstance(window, dict):
        return None
    used = window.get('usedPercent')
    if used is None:
        used = window.get('used_percent')
    if not isinstance(used, bool) and isinstance(used, (int, float)) and math.isfinite(used):
        remaining = _clamp_percent(100.0 - float(used))
    else:
        rem = window.get('remainingPercent')
        if rem is None:
            rem = window.get('remaining_percent')
        remaining = _parse_percent(rem)
    reset_raw = (
        window.get('resetsAt')
        if 'resetsAt' in window
        else window.get('resets_at', window.get('resetAt', window.get('reset_at')))
    )
    reset = _parse_timestamp(reset_raw)
    mins = window.get('windowDurationMins')
    if mins is None:
        mins = window.get('window_duration_mins')
    win_label = _format_window_mins(mins) or slot
    label = f'{prefix} {win_label}'.strip() if prefix else win_label
    return {'provider': provider, 'label': label, 'remaining': remaining, 'reset': reset}


def _parse_codex_quotas(result):
    if not isinstance(result, dict):
        return []
    buckets = []
    by_id = result.get('rateLimitsByLimitId')
    if isinstance(by_id, dict) and by_id:
        for key, snap in by_id.items():
            if isinstance(snap, dict):
                buckets.append((key, snap))
    single = result.get('rateLimits')
    if isinstance(single, dict) and not buckets:
        buckets.append((single.get('limitId'), single))

    def _extract(items):
        out = []
        seen = set()
        for bucket_key, snap in items:
            limit_name = snap.get('limitName')
            limit_id = snap.get('limitId') or bucket_key
            prefix = ''
            if isinstance(limit_name, str) and limit_name.strip() and limit_name.strip().lower() != 'codex':
                prefix = limit_name.strip()
            elif isinstance(limit_id, str) and limit_id.strip() and limit_id.strip().lower() != 'codex':
                prefix = limit_id.strip()
            for slot in ('primary', 'secondary'):
                entry = _parse_rate_limit_window('codex', prefix, slot, snap.get(slot))
                if entry is None:
                    continue
                dedupe_key = (entry['provider'], entry['label'], entry['remaining'], entry['reset'])
                if dedupe_key not in seen:
                    out.append(entry)
                    seen.add(dedupe_key)
        return out

    quotas = _extract(buckets)
    if not quotas and isinstance(single, dict) and by_id:
        quotas = _extract([(single.get('limitId'), single)])
    return quotas


def _probe_codex(timeout=PROBE_TIMEOUT):
    """Query Codex app-server over stdio JSON-RPC for models and rate limits."""
    args = providers.command('codex')
    if not args:
        return [], []
    deadline = time.monotonic() + timeout
    models = []
    seen_models = set()
    quotas = []

    try:
        with tempfile.TemporaryDirectory() as folder:
            process = providers.start(args + ['app-server'], folder, 'codex')
            lines = queue.Queue()

            def _read_stdout():
                total = 0
                try:
                    stream = process.stdout
                    if stream is None:
                        return
                    while True:
                        raw = stream.readline()
                        if not raw:
                            break
                        total += len(raw)
                        if total > MAX_OUTPUT_BYTES:
                            break
                        lines.put(raw)
                except (OSError, ValueError):
                    pass
                finally:
                    lines.put(None)

            def _drain_stderr():
                try:
                    stream = process.stderr
                    if stream is None:
                        return
                    while stream.read(4096):
                        pass
                except (OSError, ValueError):
                    pass

            out_thread = threading.Thread(target=_read_stdout, daemon=True)
            err_thread = threading.Thread(target=_drain_stderr, daemon=True)
            out_thread.start()
            err_thread.start()

            def _send(payload):
                data = (json.dumps(payload, separators=(',', ':')) + '\n').encode('utf-8')
                process.stdin.write(data)
                process.stdin.flush()

            def _wait_response(expected_id):
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError()
                    try:
                        raw = lines.get(timeout=remaining)
                    except queue.Empty as error:
                        raise TimeoutError() from error
                    if raw is None:
                        return None
                    text = raw.decode('utf-8', errors='replace').strip() if isinstance(raw, (bytes, bytearray)) else str(raw).strip()
                    if not text:
                        continue
                    try:
                        message = json.loads(text)
                    except ValueError:
                        continue
                    if not isinstance(message, dict) or message.get('id') != expected_id:
                        continue
                    if message.get('error') is not None:
                        return None
                    return message.get('result')

            try:
                _send({
                    'jsonrpc': '2.0',
                    'id': 1,
                    'method': 'initialize',
                    'params': {'clientInfo': {'name': 'agora', 'version': '2'}},
                })
                init_result = _wait_response(1)
                if init_result is None:
                    return [], []
                _send({'jsonrpc': '2.0', 'method': 'initialized'})

                req_id = 2
                cursor = None
                seen_cursors = set()
                for _ in range(MAX_MODEL_PAGES):
                    params = {'cursor': cursor} if cursor else {}
                    _send({'jsonrpc': '2.0', 'id': req_id, 'method': 'model/list', 'params': params})
                    page = _wait_response(req_id)
                    req_id += 1
                    if not isinstance(page, dict):
                        break
                    for item in _parse_codex_models(page):
                        if item['id'] not in seen_models:
                            models.append(item)
                            seen_models.add(item['id'])
                    next_cursor = page.get('nextCursor')
                    if not isinstance(next_cursor, str) or not next_cursor or next_cursor in seen_cursors:
                        break
                    seen_cursors.add(next_cursor)
                    cursor = next_cursor

                _send({'jsonrpc': '2.0', 'id': req_id, 'method': 'account/rateLimits/read'})
                rate_result = _wait_response(req_id)
                quotas = _parse_codex_quotas(rate_result)
            except (OSError, BrokenPipeError, TimeoutError, ValueError):
                pass
            finally:
                for stream in (process.stdin,):
                    if stream is not None:
                        try:
                            stream.close()
                        except (OSError, ValueError):
                            pass
                if process.poll() is None:
                    try:
                        process.terminate()
                        process.wait(timeout=0.5)
                    except (OSError, subprocess.TimeoutExpired):
                        try:
                            process.kill()
                            process.wait(timeout=1)
                        except (OSError, subprocess.TimeoutExpired):
                            pass
                for stream in (process.stdout, process.stderr):
                    if stream is not None:
                        try:
                            stream.close()
                        except (OSError, ValueError):
                            pass
                out_thread.join(timeout=0.3)
                err_thread.join(timeout=0.3)
    except OSError:
        return [], []
    return models, quotas


def _extract_agy_response_lines(text):
    stripped = text.strip()
    if not stripped:
        return []
    try:
        payload = json.loads(stripped)
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        if payload.get('error'):
            return []
        response = payload.get('response')
        if response is None and isinstance(payload.get('result'), dict):
            if payload['result'].get('error'):
                return []
            response = payload['result'].get('response')
        if isinstance(response, str):
            return response.splitlines()
        if isinstance(response, list):
            return response
        return []
    if isinstance(payload, list):
        return payload

    # Fallback: NDJSON stream-json events
    for raw_line in reversed(stripped.splitlines()):
        try:
            event = json.loads(raw_line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get('error'):
            return []
        response = event.get('response')
        if response is None and isinstance(event.get('result'), dict):
            if event['result'].get('error'):
                return []
            response = event['result'].get('response')
        if isinstance(response, str):
            return response.splitlines()
        if isinstance(response, list):
            return response

    # Fallback: raw tab-separated lines
    return [line for line in stripped.splitlines() if '\t' in line]


def _parse_agy_usage(out):
    text = out.decode('utf-8', errors='replace') if isinstance(out, (bytes, bytearray)) else str(out)
    lines = _extract_agy_response_lines(text)
    quotas = []
    for item in lines:
        if not isinstance(item, str) or '\t' not in item:
            continue
        parts = [part.strip() for part in item.split('\t')]
        if len(parts) < 3:
            continue
        model_name, window, pct_raw = parts[0], parts[1], parts[2]
        iso_raw = parts[3] if len(parts) >= 4 else ''
        if not model_name or set(model_name) <= {'-', '=', '_'}:
            continue
        remaining = _parse_percent(pct_raw)
        reset = _parse_timestamp(iso_raw)
        if (
            remaining is None
            and reset is None
            and model_name.lower() in ('model', 'models', 'name')
            and window.lower() in ('window', 'period', 'limit')
        ):
            continue
        clean_window = '' if window in ('', '-', '—') else window
        label = f'{model_name} {clean_window}'.strip() if clean_window else model_name
        quotas.append({
            'provider': 'gemini',
            'label': label,
            'remaining': remaining,
            'reset': reset,
        })
    return quotas


def _clean_model_name(raw, slug):
    text = re.sub(r'\(\s*\)|\[\s*\]', '', raw)
    text = text.strip().lstrip('*-•').strip()
    text = re.sub(r'^[\s:–—-]+|[\s:–—-]+$', '', text)
    if text.startswith('(') and text.endswith(')'):
        text = text[1:-1].strip()
    text = re.sub(r'\s*\((?:default|current|active)\)\s*$', '', text, flags=re.IGNORECASE).strip()
    return text or slug


def _parse_agy_models(out):
    text = out.decode('utf-8', errors='replace') if isinstance(out, (bytes, bytearray)) else str(out)
    stripped = text.strip()
    if not stripped:
        return []
    models = []
    seen = set()

    def _add(slug, name):
        model_id = f'gemini:{slug}'
        if model_id in seen or not providers.allowed_model(model_id, {}):
            return
        models.append({'id': model_id, 'name': (name or slug).strip() or slug})
        seen.add(model_id)

    try:
        payload = json.loads(stripped)
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        if isinstance(payload.get('response'), str):
            stripped = payload['response']
            payload = None
        else:
            entries = payload.get('models') or payload.get('data')
            if isinstance(entries, list):
                payload = entries
            else:
                payload = None

    if isinstance(payload, list):
        for entry in payload:
            if isinstance(entry, dict):
                raw_id = entry.get('id') or entry.get('model') or entry.get('slug')
                if isinstance(raw_id, str):
                    match = GEMINI_EXACT_RE.fullmatch(raw_id.strip())
                    if match:
                        slug = match.group(1)
                        display = entry.get('displayName') or entry.get('name') or slug
                        _add(slug, str(display) if isinstance(display, str) else slug)
            elif isinstance(entry, str):
                match = GEMINI_EXACT_RE.fullmatch(entry.strip())
                if match:
                    _add(match.group(1), match.group(1))
        return models

    for line in stripped.splitlines():
        line = line.strip()
        if not line:
            continue
        if '\t' in line:
            parts = [part.strip() for part in line.split('\t') if part.strip()]
        else:
            parts = [part.strip() for part in re.split(r'\s{2,}', line) if part.strip()]
        if len(parts) >= 2:
            first = parts[0].lstrip('*-•').strip()
            second = parts[1].lstrip('*-•').strip()
            m0 = GEMINI_EXACT_RE.fullmatch(first)
            m1 = GEMINI_EXACT_RE.fullmatch(second)
            if m0:
                _add(m0.group(1), _clean_model_name(parts[1], m0.group(1)))
                continue
            if m1:
                _add(m1.group(1), _clean_model_name(parts[0], m1.group(1)))
                continue
        match = GEMINI_SLUG_RE.search(line)
        if not match:
            continue
        slug = match.group(1)
        remainder = (line[:match.start()] + ' ' + line[match.end():]).strip()
        _add(slug, _clean_model_name(remainder, slug))
    return models


def _probe_gemini_usage(timeout=PROBE_TIMEOUT):
    args = providers.command('gemini')
    if not args:
        return []
    out = _run_cli(args + ['usage', '--json'], 'gemini', timeout=timeout)
    if not out:
        return []
    return _parse_agy_usage(out)


def _probe_gemini_models(timeout=PROBE_TIMEOUT):
    args = providers.command('gemini')
    if not args:
        return []
    out = _run_cli(args + ['models'], 'gemini', timeout=timeout)
    if not out:
        return []
    return _parse_agy_models(out)


def _probe_claude(timeout=PROBE_TIMEOUT):
    """Query official Claude CLI only; return empty list if no official quota is reported."""
    args = providers.command('claude')
    if not args:
        return []
    out = _run_cli(args + ['auth', 'status', '--json'], 'claude', timeout=timeout)
    if not out:
        return []
    try:
        report = json.loads(out.decode('utf-8', errors='replace'))
    except ValueError:
        return []
    if not isinstance(report, dict) or report.get('loggedIn') is not True:
        return []
    quotas = []
    raw_quotas = report.get('quotas')
    if isinstance(raw_quotas, list):
        for entry in raw_quotas:
            if not isinstance(entry, dict):
                continue
            label = entry.get('label')
            label = label.strip() if isinstance(label, str) else ''
            remaining = _parse_percent(entry.get('remaining'))
            if remaining is None and 'usedPercent' in entry:
                used = entry.get('usedPercent')
                if not isinstance(used, bool) and isinstance(used, (int, float)) and math.isfinite(used):
                    remaining = _clamp_percent(100.0 - float(used))
            reset = _parse_timestamp(entry.get('reset', entry.get('resetsAt')))
            if remaining is not None or reset is not None:
                quotas.append({'provider': 'claude', 'label': label, 'remaining': remaining, 'reset': reset})
    elif isinstance(report.get('rateLimits'), dict):
        snap = report['rateLimits']
        for slot in ('primary', 'secondary'):
            entry = _parse_rate_limit_window('claude', '', slot, snap.get(slot))
            if entry is not None and (entry['remaining'] is not None or entry['reset'] is not None):
                quotas.append(entry)
    if not quotas and report.get('authMethod') in ('claude.ai','oauth'):
        usage = _run_cli(args + ['-p','/usage','--tools','','--strict-mcp-config',
            '--no-session-persistence','--setting-sources','','--output-format','json'], 'claude', timeout)
        if usage:
            try:
                text = json.loads(usage).get('result','')
            except (ValueError,AttributeError):
                text = ''
            for line in text.splitlines():
                found=re.match(r'^\s*(Current (?:session|week|month)[^:]{0,60}):\s*(\d+(?:\.\d+)?)% used',line,re.I)
                if not found:continue
                label=found[1]
                reset=re.search(r'resets ([^\n]{1,70})',line)
                if reset:label+=' · '+reset[1]
                quotas.append(dict(provider='claude',label=label,remaining=_clamp_percent(100-float(found[2])),reset=None))
    return quotas


def _collect():
    pool = ThreadPoolExecutor(max_workers=4)
    try:
        f_codex = pool.submit(_probe_codex, PROBE_TIMEOUT)
        f_gemini_models = pool.submit(_probe_gemini_models, PROBE_TIMEOUT)
        f_gemini_usage = pool.submit(_probe_gemini_usage, PROBE_TIMEOUT)
        f_claude = pool.submit(_probe_claude, PROBE_TIMEOUT)
        wait((f_codex, f_gemini_models, f_gemini_usage, f_claude), timeout=SNAPSHOT_TIMEOUT)

        def _done_result(future, default):
            if not future.done():
                return default
            try:
                return future.result(timeout=0)
            except Exception:
                return default

        codex_models, codex_quotas = _done_result(f_codex, ([], []))
        gemini_models = _done_result(f_gemini_models, [])
        gemini_quotas = _done_result(f_gemini_usage, [])
        claude_quotas = _done_result(f_claude, [])
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    models = []
    seen_ids = set()
    for item in (*codex_models, *gemini_models):
        model_id = item['id']
        if model_id not in seen_ids:
            models.append(item)
            seen_ids.add(model_id)

    by_provider = {
        'codex': codex_quotas,
        'gemini': gemini_quotas,
        'claude': claude_quotas,
        'copilot': [],
        'openrouter': [],
    }
    quotas = []
    for provider in QUOTA_PROVIDERS:
        entries = by_provider[provider]
        if entries:
            quotas.extend(entries)
        else:
            quotas.append(_empty_quota(provider))

    return {
        'models': models,
        'quotas': quotas,
        'checked': int(time.time()),
    }


def snapshot(force=False):
    """Return cached (60s TTL) live models and quotas snapshot."""
    with _CACHE_LOCK:
        now = time.monotonic()
        if not force and _CACHE['data'] is not None and now < _CACHE['expires']:
            return deepcopy(_CACHE['data'])
        data = _collect()
        _CACHE['data'] = data
        _CACHE['expires'] = time.monotonic() + CACHE_TTL
        return deepcopy(data)
