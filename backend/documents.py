"""Per-group local document extraction, SQLite chunk storage, and bilingual passage retrieval."""
from __future__ import annotations

import base64
import binascii
from collections import Counter
from contextlib import closing, contextmanager
import csv
import io
import math
from pathlib import Path
import re
import sqlite3
import time
import unicodedata
import uuid

import pypdf

MAX_FILE_BYTES = 12 * 1024 * 1024
MAX_BASE64_CHARS = ((MAX_FILE_BYTES + 2) // 3) * 4
MAX_CONTEXT_CHARS = 4200
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
MAX_NAME_LENGTH = 180
ALLOWED_EXTENSIONS = frozenset({'.pdf', '.txt', '.md', '.csv'})

_GROUP_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$')
_WINDOWS_RESERVED = frozenset({
    'con', 'prn', 'aux', 'nul',
    *(f'com{i}' for i in range(1, 10)),
    *(f'lpt{i}' for i in range(1, 10)),
})
_CONTROL_CHARS_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_NAME_CONTROL_RE = re.compile(r'[\x00-\x1f\x7f]')
_SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?…])\s+')
_TOKEN_RE = re.compile(r'[a-z0-9]+')
_PAGE_REF_RE = re.compile(
    r'(?:(?:sayfa|sf\.?|page|pg\.?|(?<!\w)p\.?|(?<!\w)s\.)\s*(\d{1,5})'
    r'|(\d{1,5})\s*\.?\s*(?:sayfa|page)(?!\w))'
)
_CP1254_ALLOWED_NON_ASCII = frozenset(
    'ÇĞİÖŞÜçğıöşüÂÎÛâîû€₺’‘“”–—…§°±²³µ·«»'
)

_STOPWORDS = frozenset({
    # Turkish stopwords (ASCII-folded)
    'acaba', 'ama', 'ancak', 'artik', 'asla', 'ayrica', 'bana', 'bazen', 'bazi',
    'belki', 'ben', 'bende', 'beni', 'benim', 'beri', 'bile', 'bir', 'biraz',
    'bircok', 'biri', 'birisi', 'birkac', 'birsey', 'biz', 'bize',
    'bizi', 'bizim', 'boyle', 'boylece', 'bu', 'buna', 'bunda', 'bundan',
    'bunlar', 'bunlari', 'bunlarin', 'bunu', 'bunun', 'burada', 'butun',
    'cunku', 'da', 'daha', 'dahi', 'de', 'defa', 'degil', 'diger',
    'diye', 'dolayi', 'eger', 'en', 'fakat', 'gibi', 'gore', 'hala', 'hangi',
    'hangisi', 'hani', 'hatta', 'hem', 'hemen', 'hep', 'hepsi', 'her', 'herkes',
    'hic', 'hicbir', 'icin', 'icinde', 'ile', 'ilgili', 'ise', 'iste', 'kadar',
    'karsi', 'kendi', 'kendine', 'kendini', 'ki', 'kim', 'kime', 'kimi',
    'kimin', 'mi', 'misin', 'misiniz', 'mu', 'musun', 'musunuz', 'nasil', 'ne',
    'neden', 'nedir', 'nelerdir', 'nerede', 'neresi', 'nereye', 'neyi', 'nicin',
    'niye', 'olan', 'olarak', 'oldu', 'oldugu', 'oldukca', 'olmak', 'olur',
    'olursa', 'ona', 'onda', 'ondan', 'onlar', 'onlara', 'onlari', 'onlarin',
    'onu', 'onun', 'oraya', 'oturu', 'oysa', 'pek', 'ragmen', 'sadece', 'sanki',
    'sen', 'sende', 'seni', 'senin', 'sey', 'seyler', 'siz', 'size', 'sizi',
    'sizin', 'sonra', 'su', 'suna', 'sunda', 'sunlar', 'sunu', 'tarafindan',
    'tum', 'tumu', 'uzere', 'var', 'vardir', 've', 'veya', 'ya', 'yani', 'yap',
    'yapar', 'yok', 'yoksa', 'zaten', 'zira', 'hakkinda', 'ver', 'verir',
    'soyle', 'anlat', 'yaziyor', 'geciyor', 'pdf', 'txt', 'csv',
    # English stopwords
    'a', 'about', 'above', 'after', 'again', 'against', 'all', 'am', 'an',
    'and', 'any', 'are', 'as', 'at', 'be', 'because', 'been', 'before',
    'being', 'below', 'between', 'both', 'but', 'by', 'can', 'could', 'did',
    'do', 'does', 'doing', 'down', 'during', 'each', 'few', 'for', 'from',
    'further', 'get', 'give', 'had', 'has', 'have', 'having', 'he', 'her',
    'here', 'hers', 'herself', 'him', 'himself', 'his', 'how', 'if', 'in',
    'into', 'is', 'it', 'its', 'itself', 'just', 'me', 'more', 'most', 'my',
    'myself', 'no', 'nor', 'not', 'now', 'of', 'off', 'on', 'once', 'only',
    'or', 'other', 'our', 'ours', 'ourselves', 'out', 'over', 'own', 'please',
    'same', 'say', 'says', 'she', 'should', 'so', 'some', 'such', 'tell',
    'than', 'that', 'the', 'their', 'theirs', 'them', 'themselves', 'then',
    'there', 'these', 'they', 'this', 'those', 'through', 'to', 'too', 'under',
    'until', 'up', 'very', 'was', 'we', 'were', 'what', 'when', 'where',
    'which', 'while', 'who', 'whom', 'why', 'will', 'with', 'would', 'you',
    'your', 'yours', 'yourself', 'yourselves',
})

_GENERIC_DOC_PREFIXES = (
    'belge', 'dokuman', 'dosya', 'metin', 'metn', 'rapor',
    'document', 'file', 'paper', 'report', 'text',
)

_SUMMARY_TOKENS = frozenset({
    'ozet', 'genel', 'bakis', 'kisaca', 'kisa', 'ana', 'fikir', 'fikri',
    'konu', 'baslik', 'hatlar', 'icerik', 'icerig', 'anlatiyor', 'anlatilan',
    'neler', 'temel', 'nokta',
    'summary', 'summarize', 'summarise', 'overview', 'tldr', 'recap', 'digest',
    'brief', 'briefly', 'outline', 'highlight', 'highlights', 'takeaway',
    'takeaways', 'key', 'main', 'point', 'points', 'idea', 'ideas', 'whole',
    'entire', 'full', 'content', 'contents', 'gist', 'abstract', 'synopsis',
})

_SUMMARY_PREFIXES = (
    'ozet', 'bakis', 'icerik', 'icerig', 'baslik', 'konu', 'nokta', 'hatlar',
    'anlat', 'summar', 'overvi', 'outlin', 'highli', 'takeaw', 'recap',
)

_SUMMARY_PHRASES = (
    'genel bakis', 'genel olarak', 'ana fikir', 'ana konular', 'ana hatlar',
    'ne anlatiyor', 'neler var', 'ne hakkinda', 'konusu ne', 'tum belge',
    'butun belge', 'temel noktalar', 'tl dr', 'key points', 'main points',
    'main idea', 'main ideas', 'what is this about', 'what does it say',
    'whole document', 'entire document', 'high level', 'all pages',
)


def _validate_group_id(group_id: str) -> str:
    if not isinstance(group_id, str) or not _GROUP_ID_RE.fullmatch(group_id):
        raise ValueError('doc_invalid')
    if group_id.lower() in _WINDOWS_RESERVED:
        raise ValueError('doc_invalid')
    return group_id


def _db_path(data_dir: Path, group_id: str) -> Path:
    safe_group = _validate_group_id(group_id)
    if not isinstance(data_dir, (Path, str)) or not str(data_dir).strip():
        raise ValueError('doc_invalid')
    base = (Path(data_dir) / 'documents').resolve()
    path = (base / f'{safe_group}.sqlite3').resolve()
    if path.parent != base:
        raise ValueError('doc_invalid')
    return path


def _sanitize_name(name: str) -> tuple[str, str]:
    if not isinstance(name, str) or '\x00' in name:
        raise ValueError('doc_invalid')
    base = re.split(r'[/\\]', name)[-1]
    clean = _NAME_CONTROL_RE.sub('', base).strip()
    if not clean or clean in ('.', '..'):
        raise ValueError('doc_invalid')
    ext = Path(clean).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError('doc_invalid')
    stem = clean[:-len(ext)].strip()
    if not stem or stem in ('.', '..'):
        raise ValueError('doc_invalid')
    if len(clean) > MAX_NAME_LENGTH:
        keep = MAX_NAME_LENGTH - len(ext)
        stem = stem[:keep].rstrip()
        if not stem:
            raise ValueError('doc_invalid')
        clean = f'{stem}{ext}'
    return clean, ext


def _decode_base64(base64_string: str) -> bytes:
    if not isinstance(base64_string, str):
        raise ValueError('doc_invalid')
    payload = base64_string.strip()
    if payload.startswith('data:'):
        header, sep, body = payload.partition(',')
        if not sep or ';base64' not in header.lower():
            raise ValueError('doc_invalid')
        payload = body
    if len(payload) > MAX_BASE64_CHARS * 2:
        raise ValueError('doc_invalid')
    compact = ''.join(payload.split())
    if not compact:
        raise ValueError('doc_empty')
    if len(compact) > MAX_BASE64_CHARS:
        raise ValueError('doc_invalid')
    try:
        raw = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError('doc_invalid') from error
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError('doc_invalid')
    if not raw:
        raise ValueError('doc_empty')
    return raw


def _has_meaningful_text(text: str) -> bool:
    return any(ch.isalnum() for ch in text)


def _clean_text(text: str) -> str:
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = _CONTROL_CHARS_RE.sub('', text)
    lines = [line.rstrip() for line in text.split('\n')]
    cleaned = '\n'.join(lines)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    return cleaned.strip()


def _check_text_sanity(text: str) -> None:
    if not text:
        return
    bad = sum(1 for ch in text if ord(ch) < 32 and ch not in '\t\n\r\f')
    if bad > 0 and bad / len(text) > 0.01:
        raise ValueError('doc_invalid')


def _decode_text_bytes(raw: bytes) -> str:
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        try:
            decoded = raw.decode('utf-16')
        except UnicodeDecodeError as error:
            raise ValueError('doc_invalid') from error
        _check_text_sanity(decoded)
        return decoded
    if b'\x00' in raw:
        raise ValueError('doc_invalid')
    try:
        decoded = raw.decode('utf-8-sig')
        _check_text_sanity(decoded)
        return decoded
    except UnicodeDecodeError:
        pass
    try:
        decoded = raw.decode('cp1254')
    except UnicodeDecodeError as error:
        raise ValueError('doc_invalid') from error
    if any(ord(ch) > 127 and ch not in _CP1254_ALLOWED_NON_ASCII for ch in decoded):
        raise ValueError('doc_invalid')
    _check_text_sanity(decoded)
    return decoded


def _extract_pdf(raw: bytes) -> tuple[int, list[tuple[int, str]]]:
    if b'%PDF-' not in raw[:1024]:
        raise ValueError('doc_invalid')
    try:
        reader = pypdf.PdfReader(io.BytesIO(raw), strict=False)
        if reader.is_encrypted:
            if not reader.decrypt(''):
                raise ValueError('doc_invalid')
        total_pages = len(reader.pages)
        extracted: list[tuple[int, str]] = []
        for page_num, page in enumerate(reader.pages, start=1):
            page_text = _clean_text(page.extract_text() or '')
            if _has_meaningful_text(page_text):
                extracted.append((page_num, page_text))
    except ValueError as error:
        if str(error) in ('doc_invalid', 'doc_empty'):
            raise
        raise ValueError('doc_invalid') from error
    except Exception as error:
        raise ValueError('doc_invalid') from error

    if total_pages == 0 or not extracted:
        raise ValueError('doc_empty')
    return total_pages, extracted


def _extract_plain(raw: bytes) -> tuple[int, list[tuple[int, str]]]:
    decoded = _decode_text_bytes(raw)
    if '\f' in decoded:
        raw_pages = decoded.split('\f')
        extracted = []
        for page_num, segment in enumerate(raw_pages, start=1):
            cleaned = _clean_text(segment)
            if _has_meaningful_text(cleaned):
                extracted.append((page_num, cleaned))
        if not extracted:
            raise ValueError('doc_empty')
        return len(raw_pages), extracted
    cleaned = _clean_text(decoded)
    if not _has_meaningful_text(cleaned):
        raise ValueError('doc_empty')
    return 1, [(1, cleaned)]


def _detect_csv_delimiter(text: str) -> str:
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
        if dialect.delimiter in ',;\t|':
            return dialect.delimiter
    except csv.Error:
        pass
    first_line = next((line for line in sample.splitlines() if line.strip()), '')
    counts = {delim: first_line.count(delim) for delim in (',', ';', '\t', '|')}
    best_delim, best_count = max(counts.items(), key=lambda item: item[1])
    return best_delim if best_count > 0 else ','


def _is_header_row(row: list[str]) -> bool:
    if len(row) < 2:
        return False
    if any(not cell or len(cell) > 80 for cell in row):
        return False
    return any(any(ch.isalpha() for ch in cell) for cell in row)


def _extract_csv(raw: bytes) -> tuple[int, list[tuple[int, str]]]:
    decoded = _decode_text_bytes(raw)
    normalized = decoded.replace('\r\n', '\n').replace('\r', '\n')
    if not _has_meaningful_text(normalized):
        raise ValueError('doc_empty')
    delimiter = _detect_csv_delimiter(normalized)
    try:
        rows = [
            [_CONTROL_CHARS_RE.sub('', cell).strip() for cell in row]
            for row in csv.reader(io.StringIO(normalized, newline=''), delimiter=delimiter)
        ]
    except csv.Error as error:
        raise ValueError('doc_invalid') from error
    non_empty = [row for row in rows if any(cell for cell in row)]
    if not non_empty:
        raise ValueError('doc_empty')

    lines: list[str] = []
    if len(non_empty) >= 2 and _is_header_row(non_empty[0]):
        headers = non_empty[0]
        for row in non_empty[1:]:
            if len(row) == len(headers):
                parts = [f'{head}: {val}' for head, val in zip(headers, row) if val]
            else:
                parts = [val for val in row if val]
            if parts:
                lines.append(' | '.join(parts))
    if not lines:
        for row in non_empty:
            parts = [val for val in row if val]
            if parts:
                lines.append(' | '.join(parts))

    formatted = _clean_text('\n'.join(lines))
    if not _has_meaningful_text(formatted):
        raise ValueError('doc_empty')
    return 1, [(1, formatted)]


def _extract(raw: bytes, ext: str) -> tuple[int, list[tuple[int, str]]]:
    if ext == '.pdf':
        return _extract_pdf(raw)
    if ext == '.csv':
        return _extract_csv(raw)
    return _extract_plain(raw)


def _split_long_block(block: str, max_chars: int) -> list[str]:
    if len(block) <= max_chars:
        return [block]
    lines = [line.strip() for line in block.split('\n') if line.strip()]
    if len(lines) > 1:
        pieces: list[str] = []
        for line in lines:
            pieces.extend(_split_long_block(line, max_chars))
        return pieces
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(block) if s.strip()]
    if len(sentences) > 1:
        pieces = []
        for sentence in sentences:
            pieces.extend(_split_long_block(sentence, max_chars))
        return pieces
    words = block.split()
    pieces = []
    current = ''
    for word in words:
        if len(word) > max_chars:
            if current:
                pieces.append(current)
                current = ''
            for start in range(0, len(word), max_chars):
                pieces.append(word[start:start + max_chars])
            continue
        candidate = f'{current} {word}' if current else word
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                pieces.append(current)
            current = word
    if current:
        pieces.append(current)
    return pieces


def _tail_overlap(text: str, overlap: int) -> str:
    if overlap <= 0 or len(text) <= overlap:
        return ''
    tail = text[-overlap:]
    space = tail.find(' ')
    if 0 <= space < len(tail) - 1:
        tail = tail[space + 1:]
    return tail.strip()


def _split_chunks(text: str, *, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP, line_mode: bool = False) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    if line_mode:
        units = [line.strip() for line in text.split('\n') if line.strip()]
        sep = '\n'
        effective_overlap = 0
    else:
        raw_blocks = [block.strip() for block in text.split('\n\n') if block.strip()]
        units = []
        for block in raw_blocks:
            units.extend(_split_long_block(block, chunk_size))
        sep = '\n\n'
        effective_overlap = overlap

    chunks: list[str] = []
    current = ''
    for unit in units:
        if len(unit) > chunk_size:
            sub_units = _split_long_block(unit, chunk_size)
        else:
            sub_units = [unit]
        for part in sub_units:
            if not current:
                current = part
                continue
            candidate = f'{current}{sep}{part}'
            if len(candidate) <= chunk_size:
                current = candidate
            else:
                chunks.append(current)
                prefix = _tail_overlap(current, effective_overlap)
                if prefix and len(prefix) + 1 + len(part) <= chunk_size:
                    current = f'{prefix} {part}'
                else:
                    current = part
    if current:
        chunks.append(current)
    return chunks


@contextmanager
def _connect(db_path: Path, *, create: bool = True):
    if create:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path, timeout=15)) as conn, conn:
        conn.execute('PRAGMA foreign_keys = ON')
        if create:
            conn.execute(
                'CREATE TABLE IF NOT EXISTS documents ('
                'id TEXT PRIMARY KEY, '
                'name TEXT NOT NULL, '
                'pages INTEGER NOT NULL, '
                'chars INTEGER NOT NULL, '
                'created_at INTEGER NOT NULL)'
            )
            conn.execute(
                'CREATE TABLE IF NOT EXISTS chunks ('
                'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                'doc_id TEXT NOT NULL, '
                'page INTEGER NOT NULL, '
                'chunk_index INTEGER NOT NULL, '
                'seq INTEGER NOT NULL, '
                'text TEXT NOT NULL, '
                'FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE)'
            )
            conn.execute('CREATE INDEX IF NOT EXISTS idx_chunks_doc_seq ON chunks (doc_id, seq)')
        yield conn


def upload(data_dir: Path, group_id: str, name: str, base64_string: str) -> dict:
    """Extract text once from a PDF/TXT/MD/CSV file and store page chunks in the group's SQLite DB."""
    db_path = _db_path(data_dir, group_id)
    clean_name, ext = _sanitize_name(name)
    raw = _decode_base64(base64_string)
    total_pages, extracted_pages = _extract(raw, ext)

    doc_id = uuid.uuid4().hex
    total_chars = sum(len(text) for _, text in extracted_pages)
    line_mode = ext == '.csv'
    chunk_rows: list[tuple[str, int, int, int, str]] = []
    seq = 0
    for page_num, page_text in extracted_pages:
        for chunk_idx, chunk_text in enumerate(_split_chunks(page_text, line_mode=line_mode)):
            chunk_rows.append((doc_id, page_num, chunk_idx, seq, chunk_text))
            seq += 1

    if not chunk_rows:
        raise ValueError('doc_empty')

    created_at = int(time.time() * 1000)
    with _connect(db_path, create=True) as conn:
        conn.execute(
            'INSERT INTO documents (id, name, pages, chars, created_at) VALUES (?, ?, ?, ?, ?)',
            (doc_id, clean_name, total_pages, total_chars, created_at),
        )
        conn.executemany(
            'INSERT INTO chunks (doc_id, page, chunk_index, seq, text) VALUES (?, ?, ?, ?, ?)',
            chunk_rows,
        )

    return dict(id=doc_id, name=clean_name, pages=total_pages, chars=total_chars)


def list_docs(data_dir: Path, group_id: str) -> list[dict]:
    """Return metadata dicts {id, name, pages, chars} for all documents in a group."""
    db_path = _db_path(data_dir, group_id)
    if not db_path.exists():
        return []
    with _connect(db_path, create=False) as conn:
        rows = conn.execute(
            'SELECT id, name, pages, chars FROM documents ORDER BY created_at ASC, rowid ASC'
        ).fetchall()
    return [dict(id=doc_id, name=name, pages=pages, chars=chars) for doc_id, name, pages, chars in rows]


def remove(data_dir: Path, group_id: str, doc_id: str) -> None:
    """Delete a document and its stored chunks from a group's SQLite DB."""
    db_path = _db_path(data_dir, group_id)
    if not isinstance(doc_id, str) or not doc_id or not db_path.exists():
        return None
    with _connect(db_path, create=False) as conn:
        conn.execute('DELETE FROM chunks WHERE doc_id = ?', (doc_id,))
        conn.execute('DELETE FROM documents WHERE id = ?', (doc_id,))
    return None


def _fold(text: str) -> str:
    text = text.replace('İ', 'i').replace('I', 'i').replace('ı', 'i').casefold()
    decomposed = unicodedata.normalize('NFKD', text)
    return ''.join(ch for ch in decomposed if unicodedata.category(ch) != 'Mn')


def _tokenize(folded_text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(folded_text) if len(tok) >= 2 or tok.isdigit()]


def _extract_page_refs(folded_query: str) -> set[int]:
    pages: set[int] = set()
    for first, second in _PAGE_REF_RE.findall(folded_query):
        num = first or second
        if num:
            val = int(num)
            if val >= 1:
                pages.add(val)
    return pages


def _term_match(query_term: str, doc_term: str) -> float:
    if query_term == doc_term:
        return 1.0
    if query_term.isdigit() or doc_term.isdigit():
        return 0.0
    short_len = min(len(query_term), len(doc_term))
    long_len = max(len(query_term), len(doc_term))
    if short_len >= 4 and (doc_term.startswith(query_term) or query_term.startswith(doc_term)):
        if short_len / long_len >= 0.45:
            return 0.85
    if short_len >= 5 and query_term[:5] == doc_term[:5]:
        return 0.70
    return 0.0


def _trim_at_boundary(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    limit = max_chars - 3
    window = text[:limit]
    sentence_cut = max(window.rfind('. '), window.rfind('! '), window.rfind('? '), window.rfind('\n'))
    if sentence_cut >= limit // 2:
        return window[:sentence_cut + 1].rstrip() + '...'
    word_cut = window.rfind(' ')
    if word_cut >= limit // 3:
        return window[:word_cut].rstrip() + '...'
    return window.rstrip() + '...'


def _focused_excerpt(text: str, query_terms: list[str], max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    if not query_terms or max_chars < 40:
        return _trim_at_boundary(text, max_chars)

    folded = _fold(text)
    best_pos = -1
    for term in query_terms:
        needle = term[:5] if len(term) >= 5 else term
        pos = folded.find(needle)
        if pos != -1 and (best_pos == -1 or pos < best_pos):
            best_pos = pos
    if best_pos == -1 or best_pos < max_chars // 2:
        return _trim_at_boundary(text, max_chars)

    # Map folded index approximately onto original text (Turkish folding preserves length closely)
    center = min(best_pos, len(text) - 1)
    half = (max_chars - 6) // 2
    start = max(0, center - half)
    end = min(len(text), start + (max_chars - 6))
    start = max(0, end - (max_chars - 6))

    if start > 0:
        space = text.find(' ', start)
        if start < space < center:
            start = space + 1
    snippet = text[start:end].strip()
    if end < len(text):
        last_space = snippet.rfind(' ')
        if last_space > len(snippet) // 2:
            snippet = snippet[:last_space].rstrip()
    prefix = '...' if start > 0 else ''
    suffix = '...' if end < len(text) else ''
    result = f'{prefix}{snippet}{suffix}'
    return _trim_at_boundary(result, max_chars) if len(result) > max_chars else result


def _sample_distributed_chunks(chunks: list[dict], target_k: int) -> list[dict]:
    if not chunks or target_k <= 0:
        return []
    if len(chunks) <= target_k:
        return list(chunks)

    pages: list[int] = []
    first_chunk_by_page: dict[int, dict] = {}
    for chunk in chunks:
        page = chunk['page']
        if page not in first_chunk_by_page:
            pages.append(page)
            first_chunk_by_page[page] = chunk

    if len(pages) > 1:
        if target_k == 1:
            return [first_chunk_by_page[pages[0]]]
        if target_k <= len(pages):
            chosen_pages: list[int] = []
            for j in range(target_k):
                idx = round(j * (len(pages) - 1) / (target_k - 1))
                page = pages[idx]
                if page not in chosen_pages:
                    chosen_pages.append(page)
            return [first_chunk_by_page[p] for p in chosen_pages]

    if target_k == 1:
        return [chunks[0]]
    chosen_indices: list[int] = []
    for j in range(target_k):
        idx = round(j * (len(chunks) - 1) / (target_k - 1))
        if idx not in chosen_indices:
            chosen_indices.append(idx)
    return [chunks[idx] for idx in chosen_indices]


def _format_entry(doc_name: str, page: int, body: str) -> str:
    return f'[{doc_name} | p. {page}]\n{body}'


def _build_distributed_context(docs: list[dict], chunks_by_doc: dict[str, list[dict]], max_chars: int = MAX_CONTEXT_CHARS) -> str:
    active_docs = [doc for doc in docs if chunks_by_doc.get(doc['id'])]
    if not active_docs:
        return ''

    # Estimate natural raw need per doc so short docs donate unused budget to long docs
    doc_raw_sizes = {
        doc['id']: sum(len(_format_entry(doc['name'], c['page'], c['text'])) + 2 for c in chunks_by_doc[doc['id']])
        for doc in active_docs
    }
    remaining_budget = max_chars
    budgets: dict[str, int] = {}
    pending = list(active_docs)
    while pending:
        share = remaining_budget // len(pending)
        small = [doc for doc in pending if doc_raw_sizes[doc['id']] <= share]
        if not small:
            for idx, doc in enumerate(pending):
                extra = 1 if idx < (remaining_budget % len(pending)) else 0
                budgets[doc['id']] = share + extra
            break
        for doc in small:
            budgets[doc['id']] = doc_raw_sizes[doc['id']]
            remaining_budget -= doc_raw_sizes[doc['id']]
        pending = [doc for doc in pending if doc not in small]

    entries: list[str] = []
    used = 0
    for doc_idx, doc in enumerate(active_docs):
        doc_chunks = chunks_by_doc[doc['id']]
        remaining_total = max_chars - used
        docs_left = len(active_docs) - doc_idx
        doc_budget = min(budgets.get(doc['id'], remaining_total // docs_left), remaining_total)
        if doc_budget < 40:
            continue

        if doc_budget >= 2400:
            target_k = 6
        elif doc_budget >= 1500:
            target_k = 4
        elif doc_budget >= 900:
            target_k = 3
        elif doc_budget >= 480:
            target_k = 2
        else:
            target_k = 1

        sampled = _sample_distributed_chunks(doc_chunks, target_k)
        sep_cost = 2 * len(sampled)
        usable_for_doc = max(0, doc_budget - sep_cost)
        per_sample_slot = max(60, usable_for_doc // len(sampled)) if sampled else 0

        for sample_idx, chunk in enumerate(sampled):
            sep = '\n\n' if entries else ''
            avail = max_chars - used - len(sep)
            header = f"[{doc['name']} | p. {chunk['page']}]\n"
            min_entry = len(header) + 16
            if avail < min_entry:
                break
            samples_left = len(sampled) - sample_idx
            target_slot = max(per_sample_slot, len(header) + 40)
            if docs_left == 1 and samples_left == 1:
                target_slot = max(target_slot, avail)
            slot = min(avail, target_slot)
            body_limit = slot - len(header)
            if body_limit < 16:
                break
            body = _trim_at_boundary(chunk['text'], body_limit)
            entry = f'{header}{body}'
            if used + len(sep) + len(entry) > max_chars:
                body_limit = max_chars - used - len(sep) - len(header)
                if body_limit < 16:
                    break
                entry = f"{header}{_trim_at_boundary(chunk['text'], body_limit)}"
            entries.append(entry)
            used += len(sep) + len(entry)

    result = '\n\n'.join(entries)
    return result[:max_chars] if len(result) > max_chars else result


def _score_chunks(
    all_chunks: list[dict],
    query_terms: list[str],
    requested_pages: set[int],
) -> list[tuple[float, dict]]:
    unique_terms = list(dict.fromkeys(query_terms))
    if not unique_terms and not requested_pages:
        return []

    n_chunks = len(all_chunks)
    tokenized: list[tuple[str, Counter[str], int]] = []
    for chunk in all_chunks:
        folded = _fold(chunk['text'])
        tokens = _tokenize(folded)
        tokenized.append((folded, Counter(tokens), len(tokens)))

    avgdl = sum(length for _, _, length in tokenized) / max(1, n_chunks)
    df_counts: dict[str, int] = {term: 0 for term in unique_terms}
    match_cache: dict[tuple[str, str], float] = {}

    def match_score(q: str, d: str) -> float:
        key = (q, d)
        val = match_cache.get(key)
        if val is None:
            val = _term_match(q, d)
            match_cache[key] = val
        return val

    chunk_term_tfs: list[dict[str, float]] = []
    for _, counts, _ in tokenized:
        tfs: dict[str, float] = {}
        for q in unique_terms:
            weighted_tf = 0.0
            for d, count in counts.items():
                m = match_score(q, d)
                if m > 0.0:
                    weighted_tf += m * count
            if weighted_tf > 0.0:
                tfs[q] = weighted_tf
                df_counts[q] += 1
        chunk_term_tfs.append(tfs)

    idfs = {
        term: math.log(1.0 + (n_chunks - df + 0.5) / (df + 0.5))
        for term, df in df_counts.items()
    }
    full_phrase = ' '.join(query_terms) if len(query_terms) >= 2 else ''
    bigrams = [f'{query_terms[i]} {query_terms[i + 1]}' for i in range(len(query_terms) - 1)]

    scored: list[tuple[float, dict]] = []
    k1 = 1.2
    b = 0.5
    for idx, chunk in enumerate(all_chunks):
        folded, _, dl = tokenized[idx]
        tfs = chunk_term_tfs[idx]
        score = 0.0
        for q, tf in tfs.items():
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            score += idfs[q] * ((tf * (k1 + 1.0)) / denom)
        if tfs and unique_terms:
            score *= 1.0 + 0.25 * (len(tfs) / len(unique_terms))
            if full_phrase and full_phrase in folded:
                score += 2.5
            elif bigrams:
                score += 0.8 * sum(1 for bg in bigrams if bg in folded)
        if requested_pages and chunk['page'] in requested_pages:
            score += 10.0
        if score > 0.0:
            scored.append((score, chunk))

    scored.sort(key=lambda item: (-item[0], item[1]['doc_order'], item[1]['seq']))
    return scored


def _is_summary_token(token: str) -> bool:
    return token in _SUMMARY_TOKENS or any(token.startswith(prefix) for prefix in _SUMMARY_PREFIXES)


def _is_generic_doc_token(token: str) -> bool:
    return any(token.startswith(prefix) for prefix in _GENERIC_DOC_PREFIXES)


def context(data_dir: Path, group_id: str, ids: list[str], query: str) -> str:
    """Return up to 4200 characters of relevant or distributed passages with page numbers."""
    db_path = _db_path(data_dir, group_id)
    if not ids or not db_path.exists():
        return ''
    if isinstance(ids, (str, bytes)):
        raise ValueError('doc_invalid')

    ordered_ids: list[str] = []
    seen: set[str] = set()
    for doc_id in ids:
        if isinstance(doc_id, str) and doc_id and doc_id not in seen:
            seen.add(doc_id)
            ordered_ids.append(doc_id)
    if not ordered_ids:
        return ''

    placeholders = ', '.join('?' for _ in ordered_ids)
    with _connect(db_path, create=False) as conn:
        doc_rows = conn.execute(
            f'SELECT id, name, pages, chars FROM documents WHERE id IN ({placeholders})',
            ordered_ids,
        ).fetchall()
        if not doc_rows:
            return ''
        docs_by_id = {
            doc_id: dict(id=doc_id, name=name, pages=pages, chars=chars)
            for doc_id, name, pages, chars in doc_rows
        }
        docs = [docs_by_id[doc_id] for doc_id in ordered_ids if doc_id in docs_by_id]
        doc_order_map = {doc['id']: idx for idx, doc in enumerate(docs)}
        valid_ids = [doc['id'] for doc in docs]
        chunk_placeholders = ', '.join('?' for _ in valid_ids)
        chunk_rows = conn.execute(
            f'SELECT doc_id, page, chunk_index, seq, text FROM chunks '
            f'WHERE doc_id IN ({chunk_placeholders}) ORDER BY seq ASC',
            valid_ids,
        ).fetchall()

    chunks_by_doc: dict[str, list[dict]] = {doc['id']: [] for doc in docs}
    all_chunks: list[dict] = []
    for doc_id, page, chunk_index, seq, text in chunk_rows:
        item = dict(
            doc_id=doc_id,
            doc_name=docs_by_id[doc_id]['name'],
            doc_order=doc_order_map[doc_id],
            page=page,
            chunk_index=chunk_index,
            seq=seq,
            text=text,
        )
        chunks_by_doc[doc_id].append(item)
        all_chunks.append(item)

    if not all_chunks:
        return ''

    query_text = query if isinstance(query, str) else ''
    folded_query = _fold(query_text)
    requested_pages = _extract_page_refs(folded_query)
    raw_tokens = _tokenize(folded_query)
    content_tokens = [tok for tok in raw_tokens if tok not in _STOPWORDS]
    topic_tokens = [
        tok for tok in content_tokens
        if not _is_summary_token(tok) and not _is_generic_doc_token(tok)
    ]
    has_summary_intent = (
        any(phrase in folded_query for phrase in _SUMMARY_PHRASES)
        or any(_is_summary_token(tok) for tok in content_tokens)
    )

    if not requested_pages and (not content_tokens or (has_summary_intent and not topic_tokens)):
        return _build_distributed_context(docs, chunks_by_doc, MAX_CONTEXT_CHARS)

    active_terms = topic_tokens if (has_summary_intent and topic_tokens) else [
        tok for tok in content_tokens if not _is_generic_doc_token(tok)
    ] or content_tokens
    if requested_pages:
        page_strs = {str(p) for p in requested_pages}
        active_terms = [tok for tok in active_terms if tok not in page_strs and tok not in ('sayfa', 'sf', 'page', 'pg')]

    scored = _score_chunks(all_chunks, active_terms, requested_pages)
    if not scored:
        return _build_distributed_context(docs, chunks_by_doc, MAX_CONTEXT_CHARS)

    # Prioritize best hit per matching document so multi-doc queries stay balanced
    prioritized: list[dict] = []
    seen_chunks: set[tuple[str, int]] = set()
    best_per_doc: list[tuple[float, dict]] = []
    represented_docs: set[str] = set()
    for score, chunk in scored:
        if chunk['doc_id'] not in represented_docs:
            represented_docs.add(chunk['doc_id'])
            best_per_doc.append((score, chunk))
    for _, chunk in best_per_doc:
        key = (chunk['doc_id'], chunk['seq'])
        seen_chunks.add(key)
        prioritized.append(chunk)
    for _, chunk in scored:
        key = (chunk['doc_id'], chunk['seq'])
        if key not in seen_chunks:
            seen_chunks.add(key)
            prioritized.append(chunk)

    # Select passages fitting within MAX_CONTEXT_CHARS
    selected: list[tuple[dict, str]] = []
    used = 0
    matched_doc_count = len(represented_docs)
    per_chunk_cap = 950 if matched_doc_count <= 2 else max(450, (MAX_CONTEXT_CHARS - 200) // matched_doc_count)

    for chunk in prioritized:
        sep_len = 2 if selected else 0
        header = f"[{chunk['doc_name']} | p. {chunk['page']}]\n"
        avail = MAX_CONTEXT_CHARS - used - sep_len - len(header)
        if avail < 60:
            break
        body_limit = min(avail, per_chunk_cap)
        body = _focused_excerpt(chunk['text'], active_terms, body_limit)
        entry = f'{header}{body}'
        if used + sep_len + len(entry) > MAX_CONTEXT_CHARS:
            body_limit = MAX_CONTEXT_CHARS - used - sep_len - len(header)
            if body_limit < 40:
                break
            entry = f"{header}{_focused_excerpt(chunk['text'], active_terms, body_limit)}"
        selected.append((chunk, entry))
        used += sep_len + len(entry)

    # Present selected passages cleanly in document order and page order
    selected.sort(key=lambda item: (item[0]['doc_order'], item[0]['page'], item[0]['seq']))
    result = '\n\n'.join(entry for _, entry in selected)
    return result[:MAX_CONTEXT_CHARS] if len(result) > MAX_CONTEXT_CHARS else result
