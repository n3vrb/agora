"""Explicit model selection and provider adapters."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.error import URLError
from urllib.request import HTTPSHandler, HTTPRedirectHandler, ProxyHandler, Request, build_opener

PROVIDERS = {
    'codex': ('OpenAI Codex', 'subscription', [('codex', 'Codex')]),
    'claude': ('Claude Code', 'subscription', [
        ('claude:sonnet', 'Claude Sonnet'), ('claude:opus', 'Claude Opus'), ('claude:haiku', 'Claude Haiku'),
    ]),
    'gemini': ('Google Antigravity', 'subscription', [('gemini:gemini-4-neon-low', 'Gemini Neon Low')]),
    'ollama': ('Ollama', 'local', []),
    'copilot': ('GitHub Copilot', 'optional', [('copilot', 'Copilot')]),
    'openrouter': ('OpenRouter', 'optional', []),
}
OPTIONAL = {'copilot', 'openrouter'}
TOKEN = r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}'
MODELS = re.compile(
    rf'(?:codex|claude|copilot)(?::{TOKEN})?|gemini:gemini-{TOKEN}|'
    rf'ollama:(?:{TOKEN}/){{0,3}}{TOKEN}(?::{TOKEN})?|openrouter:{TOKEN}/{TOKEN}(?::{TOKEN})?',
    re.ASCII,
)
NPM_PACKAGES = {
    'codex': '@openai/codex',
    'claude': '@anthropic-ai/claude-code',
    'copilot': '@github/copilot',
}
LOGIN_ARGS = {
    'codex': ('codex', ['login']),
    'claude': ('claude', ['auth', 'login', '--claudeai']),
    'gemini': ('agy', ['login']),
}
GENERATION_TIMEOUT = 150
PROCESS_START_LOCK = threading.Lock()
LOGIN_PROCESSES = {}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


LOCAL_HTTP = build_opener(ProxyHandler({}), NoRedirect())
REMOTE_HTTPS = build_opener(HTTPSHandler(), NoRedirect())


def family_of(model):
    return model.partition(':')[0]


def allowed_model(model, settings):
    if model is None:
        return True
    if not isinstance(model, str) or MODELS.fullmatch(model) is None:
        return False
    family = family_of(model)
    return family not in OPTIONAL or settings.get(family) is True


def command(family):
    name = 'agy' if family == 'gemini' else family
    if os.name != 'nt':
        native = shutil.which(name)
        return [native] if native else None
    native = shutil.which(f'{name}.exe')
    if native:
        return [native]
    if family == 'gemini':
        agy = Path.home() / 'AppData' / 'Local' / 'agy' / 'bin' / 'agy.exe'
        return [str(agy)] if agy.is_file() else None
    package = NPM_PACKAGES.get(family)
    if not package:
        return None
    # Run npm packages through Node directly. Prompts and model ids are never passed through cmd.exe.
    node = shutil.which('node.exe')
    shim = shutil.which(f'{name}.cmd') or shutil.which(f'{name}.ps1')
    npm_dirs = [Path(shim).parent] if shim else []
    npm_dirs.append(Path.home() / 'AppData' / 'Roaming' / 'npm')
    for directory in npm_dirs:
        root = directory / 'node_modules' / package
        for executable in (root / 'bin' / f'{name}.exe', root / f'{name}.exe'):
            if executable.is_file():
                return [str(executable)]
        if not node:
            continue
        try:
            entry = json.loads((root / 'package.json').read_text(encoding='utf-8'))['bin']
            path = root / (entry[name] if isinstance(entry, dict) else entry)
            if path.resolve().is_relative_to(root.resolve()) and path.is_file():
                return [node, str(path)]
        except (OSError, KeyError, ValueError, TypeError):
            continue
    return windows_codex() if family == 'codex' else None


def windows_codex():
    windows = Path(os.environ.get('SystemRoot', r'C:\Windows'))
    powershell = windows / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    query = "(Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1).InstallLocation"
    try:
        with PROCESS_START_LOCK, clean_dll_search():
            result = subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', query],
                                    stdin=subprocess.DEVNULL, capture_output=True, timeout=4,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        install_path = os.fsdecode(result.stdout).strip()
        candidate = Path(install_path) / 'app' / 'resources' / 'codex.exe'
        return [str(candidate)] if result.returncode == 0 and install_path and candidate.is_file() else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def environment(family):
    env = os.environ.copy()
    stripped_prefixes = {
        'claude': ('ANTHROPIC_', 'CLAUDE_CODE_USE_', 'CLAUDE_CODE_OAUTH_TOKEN'),
        'codex': ('OPENAI_API_KEY', 'CODEX_API_KEY'),
        'gemini': ('GOOGLE_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_APPLICATION_CREDENTIALS', 'VERTEXAI_'),
        'copilot': ('GH_TOKEN', 'GITHUB_TOKEN', 'COPILOT_GITHUB_TOKEN'),
    }
    for key in list(env):
        if key.startswith(stripped_prefixes.get(family, ())):
            env.pop(key)
    env.pop('OPENROUTER_API_KEY', None)
    if getattr(sys, 'frozen', False):
        env['_PYINSTALLER_RESET_ENVIRONMENT'] = '1'
        original = env.get('LD_LIBRARY_PATH_ORIG')
        if original is None:
            env.pop('LD_LIBRARY_PATH', None)
        else:
            env['LD_LIBRARY_PATH'] = original
    return env


@contextmanager
def clean_dll_search():
    if os.name != 'nt' or not getattr(sys, 'frozen', False):
        yield
        return
    import ctypes
    dll_directory = ctypes.windll.kernel32.SetDllDirectoryW
    dll_directory(None)
    try:
        yield
    finally:
        dll_directory(sys._MEIPASS)


def start(args, folder, family):
    with PROCESS_START_LOCK, clean_dll_search():
        return subprocess.Popen(args, cwd=folder, env=environment(family), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def auth_status(family, args):
    auth_args = {'codex': ['login', 'status'], 'claude': ['auth', 'status', '--json'],
                 'gemini': ['login', '--status']}
    if family not in auth_args:
        return None
    try:
        with tempfile.TemporaryDirectory() as folder, start(args + auth_args[family], folder, family) as process:
            try:
                out, err = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                return None
    except OSError:
        return None
    if family == 'gemini':
        return process.returncode == 0 if process.returncode in (0, 1) else None
    if family == 'codex':
        report = (out + err).decode('utf-8', errors='replace').lower()
        if 'logged in using chatgpt' in report:
            return process.returncode == 0
        if 'not logged in' in report or 'api key' in report:
            return False
        return None
    try:
        report = json.loads(out)
    except ValueError:
        return None
    if not isinstance(report, dict):
        return None
    method = report.get('authMethod', '')
    return report.get('loggedIn') is True and method in ('claude.ai', 'oauth')


def login_command(family):
    entry = LOGIN_ARGS.get(family)
    return ' '.join([entry[0], *entry[1]]) if entry else None


def launch_login(family):
    label = login_command(family)
    if not label:
        raise ValueError('invalid')
    args = command(family)
    if os.name != 'nt' or not args:
        return dict(launched=False, command=label)
    with PROCESS_START_LOCK, clean_dll_search():
        previous = LOGIN_PROCESSES.get(family)
        if previous is None or previous.poll() is not None:
            try:
                LOGIN_PROCESSES[family] = subprocess.Popen(
                    args + LOGIN_ARGS[family][1], cwd=tempfile.gettempdir(), env=environment(family),
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
            except OSError:
                return dict(launched=False, command=label)
    return dict(launched=True, command=label)


def json_url(opener, url, body=None, headers=None, timeout=GENERATION_TIMEOUT):
    headers = headers or {}
    payload = None
    if body is not None:
        payload = json.dumps(body).encode('utf-8')
        headers = dict(headers, **{'Content-Type': 'application/json'})
    request = Request(url, data=payload, headers=headers)
    with opener.open(request, timeout=timeout) as response:
        return json.loads(response.read(4 * 1024 * 1024))


def ollama_models():
    try:
        tags = json_url(LOCAL_HTTP, 'http://127.0.0.1:11434/api/tags', timeout=2)
        return [('ollama:' + entry['name'], entry['name']) for entry in tags['models']
                if allowed_model('ollama:' + entry['name'], {})]
    except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def status(settings, selected, *, probe_auth=True):
    services = []
    for family, (name, kind, defaults) in PROVIDERS.items():
        enabled = family not in OPTIONAL or settings.get(family) is True
        models = list(defaults)
        authenticated = None
        if family == 'ollama':
            models = ollama_models()
            available = models is not None
            models = models or []
        elif family == 'openrouter':
            available = enabled and bool(os.environ.get('OPENROUTER_API_KEY'))
        else:
            args = command(family)
            available = args is not None
            if available and enabled and probe_auth:
                authenticated = auth_status(family, args)
        existing = {model for model, _ in models}
        for model in selected:
            if model and family_of(model) == family and model not in existing:
                models.append((model, model.partition(':')[2] or name))
                existing.add(model)
        services.append(dict(id=family, name=name, kind=kind, enabled=enabled,
                             available=available, authenticated=authenticated,
                             login_command=login_command(family),
                             can_launch_login=family in LOGIN_ARGS and os.name == 'nt' and available,
                             models=[dict(id=model, name=label) for model, label in models]))
    return dict(providers=services, selected=selected)


def infer(model, prompt, settings, lock, is_active, run):
    if not model:
        raise ValueError('model_unselected')
    if not allowed_model(model, settings):
        raise ValueError('model_disabled')
    family, _, variant = model.partition(':')
    if family == 'ollama':
        result = json_url(LOCAL_HTTP, 'http://127.0.0.1:11434/api/generate',
                          dict(model=variant, prompt=prompt, stream=False, think=False,
                               options=dict(num_predict=800)))
        return result['response'].strip()
    if family == 'openrouter':
        key = os.environ.get('OPENROUTER_API_KEY')
        if not key:
            raise ValueError('model_auth')
        result = json_url(REMOTE_HTTPS, 'https://openrouter.ai/api/v1/chat/completions',
                          dict(model=variant, messages=[dict(role='user', content=prompt)], max_tokens=800),
                          {'Authorization': 'Bearer ' + key})
        return result['choices'][0]['message']['content'].strip()

    args = command(family)
    if not args:
        raise ValueError('model_missing')
    if family in LOGIN_ARGS:
        with lock:
            if not is_active():
                return ''
            if auth_status(family, args) is not True:
                raise ValueError('model_auth')
    payload = prompt.encode('utf-8')
    if family == 'claude':
        args += ['-p', '--model', variant or 'sonnet', '--tools', '', '--strict-mcp-config',
                 '--no-session-persistence', '--disable-slash-commands', '--setting-sources', '']
    elif family == 'gemini':
        args += ['--mode', 'plan', '--sandbox', '--no-server', '--disable-slash-commands',
                 '--model', variant, '--input-format', 'stream-json',
                 '--output-format', 'stream-json', '-p', '']
        payload = (json.dumps(dict(event='user', message=dict(role='user', content=prompt))) + '\n').encode('utf-8')
    elif family == 'copilot':
        args += ['--no-ask-user', '--disable-builtin-mcps', '--deny-tool=*', '-p', prompt]
        if variant:
            args += ['--model', variant]
        payload = b''
    else:
        args += ['exec', '--ignore-user-config', '--ignore-rules', '--no-subagents', '--web-search', 'disabled',
                 '--ephemeral', '--sandbox', 'read-only', '--skip-git-repo-check', '--effort', 'low',
                 '-c', 'features.shell_tool=false']
        if variant:
            args += ['-m', variant]
        args += ['-']

    with tempfile.TemporaryDirectory() as folder:
        with lock:
            if not is_active():
                return ''
            process = run['proc'] = start(args, folder, family)
        with process:
            try:
                out, _ = process.communicate(payload, timeout=GENERATION_TIMEOUT)
            except subprocess.TimeoutExpired as error:
                process.kill()
                process.communicate()
                raise ValueError('model_timeout') from error
            if process.returncode:
                raise ValueError('model_failed')
    if family == 'gemini':
        for raw in reversed(out.splitlines()):
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if event.get('event') == 'result' and not event['result'].get('error'):
                return event['result']['response'].strip()
        raise ValueError('model_failed')
    return out.decode('utf-8').strip()
