"""Local SQLite storage and one-time import from Agora's Hermes data."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import uuid

from characters import defaults

DEFAULT_GROUPS = [
    ('Agora', [9, 0, 7, 2, 1, 3, 4, 5, 6, 8]),
    ('Gece 3', [6, 2, 8, 5]), ('Mucitler', [7, 1, 3]), ('Felsefe', [0, 2, 6]),
    ('Strateji', [4, 9, 5]), ('Laboratuvar', [3, 7, 1]),
]


@contextmanager
def data_lease(data):
    """Keep concurrent Agora servers from maintaining separate runs for one store."""
    import os

    data.mkdir(parents=True, exist_ok=True)
    with (data / 'agora-v2.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError('Another Agora server is already using this data folder.') from error
        yield


def new_group(name, ids):
    return dict(id=uuid.uuid4().hex, name=name, ids=ids, auto=False, limit=3)


class Store:
    def __init__(self, data):
        data.mkdir(parents=True, exist_ok=True)
        self.path = data / 'agora-v2.sqlite3'
        self.data = data
        with self.connection() as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1), content TEXT NOT NULL)')
            conn.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, group_id TEXT NOT NULL, content TEXT NOT NULL)')
            conn.execute('CREATE INDEX IF NOT EXISTS group_messages ON messages (group_id, id)')
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute('SELECT id FROM settings WHERE id = 1').fetchone() is None:
                legacy, snapshot = self.legacy_snapshot()
                state = self.initial_state(legacy)
                if snapshot is not None:
                    rows = self.legacy_messages(snapshot, {g['id'] for g in state['groups']})
                    conn.executemany('INSERT INTO messages (group_id, content) VALUES (?, ?)', rows)
                conn.execute('INSERT INTO settings (id, content) VALUES (1, ?)', (json.dumps(state, ensure_ascii=False),))

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as conn, conn:
            yield conn

    def legacy_snapshot(self):
        settings_file = self.data / 'settings.json'
        database = self.data / 'agora.db'
        if not settings_file.exists():
            if database.exists():
                raise RuntimeError('Legacy agora.db was found without its settings.json. Restore the matching settings file.')
            return None, None

        backups = self.data / 'legacy-backups'
        backups.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        archive = Path(tempfile.mkdtemp(prefix=f'{stamp}-', dir=backups))
        settings_copy = archive / settings_file.name
        shutil.copy2(settings_file, settings_copy)
        legacy = json.loads(settings_copy.read_text(encoding='utf-8-sig'))
        if not isinstance(legacy, dict) or not isinstance(legacy.get('groups'), list):
            raise RuntimeError('Legacy settings.json has an incompatible format.')

        if not database.exists():
            return legacy, None
        snapshot = archive / database.name
        # SQLite backup captures committed WAL data while treating the legacy database as read-only.
        with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as source:
            with closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
        return legacy, snapshot

    @staticmethod
    def initial_state(legacy):
        characters = defaults()
        if legacy is None:
            groups = [new_group(name, ids) for name, ids in DEFAULT_GROUPS]
            models = [None] * len(characters)
        else:
            groups = legacy['groups']
            models = list(legacy.get('models', []))
            models += [None] * (len(characters) - len(models))
        return dict(groups=groups, models=models, characters=characters, language='tr', theme='light',
                    onboarding=any(models), provider_settings=dict(copilot=False, openrouter=False),
                    altay=dict(enabled=False))

    @staticmethod
    def legacy_messages(snapshot, group_ids):
        with closing(sqlite3.connect(snapshot)) as conn:
            columns = {row[1] for row in conn.execute('PRAGMA table_info(messages)')}
            if not {'id', 'session_id', 'content'} <= columns:
                raise RuntimeError('Legacy Agora message schema has an incompatible format.')
            active = 'WHERE active = 1' if 'active' in columns else ''
            for session, raw in conn.execute(f'SELECT session_id, content FROM messages {active} ORDER BY id'):
                if session in group_ids:
                    value = json.loads(raw)
                    if not isinstance(value, dict) or not {'i', 't', 'q', 'ts'} <= value.keys():
                        raise RuntimeError('A legacy Agora message could not be imported.')
                    yield session, raw

    def get_state(self):
        with self.connection() as conn:
            state = json.loads(conn.execute('SELECT content FROM settings WHERE id = 1').fetchone()[0])
        state.setdefault('theme', 'light')
        return state

    def save_state(self, state):
        with self.connection() as conn:
            conn.execute('UPDATE settings SET content = ? WHERE id = 1', (json.dumps(state, ensure_ascii=False),))

    def history(self, group_id):
        with self.connection() as conn:
            return [json.loads(row[0]) for row in conn.execute(
                'SELECT content FROM messages WHERE group_id = ? ORDER BY id', (group_id,),
            )]

    def append(self, group_id, message):
        with self.connection() as conn:
            conn.execute('INSERT INTO messages (group_id, content) VALUES (?, ?)',
                         (group_id, json.dumps(message, ensure_ascii=False)))
