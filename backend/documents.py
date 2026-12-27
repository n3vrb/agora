"""Per-group local document extraction, SQLite chunk storage, and bilingual passage retrieval."""
from __future__ import annotations

import base64
import binascii
from collections import Counter
from contextlib import closing, contextmanager
import csv
from functools import lru_cache
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import subprocess
import tempfile
import time
import unicodedata
import uuid

from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError
import pypdf
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from backend import office

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_BASE64_CHARS = ((MAX_FILE_BYTES + 2) // 3) * 4
MAX_CONTEXT_CHARS = 4200
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
MAX_NAME_LENGTH = 180
IMAGE_EXTENSIONS = frozenset({'.jpg', '.jpeg', '.png', '.webp'})
OFFICE_EXTENSIONS = frozenset({'.docx', '.pptx', '.xlsx'})
ALLOWED_EXTENSIONS = frozenset({'.pdf', '.txt', '.md', '.csv'}) | OFFICE_EXTENSIONS | IMAGE_EXTENSIONS
MAX_VISUAL_DIM = 1280
MAX_VISUAL_BYTES = 350_000
MAX_IMAGE_PIXELS = 40_000_000
MAX_PDF_SCAN_PAGES = 500
MAX_PDF_VISUALS = 16
MAX_VISUAL_RESULTS = 3
# Recognizing a page takes seconds; the first pass stops here and doc_more continues.
MAX_OCR_PAGES = 60
MORE_OCR_PAGES = 150
MORE_SCAN_PAGES = 400
MORE_VISUALS = 100
ALIAS_WEIGHT = 0.5
SCORED_CHUNKS = 3000
_KEY_RE = re.compile(r'^[0-9a-f]{16,64}$')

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

_VISUAL_TOKENS = frozenset({
    'fig', 'bar', 'pie', 'axis', 'axes', 'foto', 'map', 'plot', 'plots',
    'chart', 'charts', 'graph', 'graphs', 'image', 'images', 'photo', 'photos',
    'curve', 'color', 'colors', 'colour', 'colours', 'shape', 'shapes',
    'slide', 'slides', 'legend', 'visual', 'visuals', 'figure', 'figures',
    'diagram', 'diagrams', 'picture', 'pictures', 'drawing', 'shown', 'depict',
    'depicts', 'renk', 'egri', 'eksen', 'sema', 'tablo', 'cizim', 'resim',
    'sekil', 'sekli', 'harita', 'pasta', 'sutun', 'ekran',
})

_VISUAL_PREFIXES = (
    'grafik', 'grafig', 'sekil', 'sekl', 'sema', 'gorsel', 'resim', 'fotograf',
    'diyagram', 'cizim', 'harita', 'goruntu', 'chart', 'graph', 'figur',
    'diagr', 'imag', 'pictur', 'photo', 'visual', 'illustrat', 'screensh',
    'infograph', 'flowchar', 'histogr',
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


def _visual_dir(data_dir: Path, group_id: str) -> Path:
    safe_group = _validate_group_id(group_id)
    if not isinstance(data_dir, (Path, str)) or not str(data_dir).strip():
        raise ValueError('doc_invalid')
    base = (Path(data_dir) / 'documents').resolve()
    folder = (base / safe_group).resolve()
    if folder.parent != base:
        raise ValueError('doc_invalid')
    return folder


def _visual_path(data_dir: Path, group_id: str, key: str) -> Path:
    if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
        raise ValueError('doc_invalid')
    folder = _visual_dir(data_dir, group_id)
    path = (folder / f'{key}.jpg').resolve()
    if path.parent != folder:
        raise ValueError('doc_invalid')
    return path


def _validate_analysis_key(key: str) -> str:
    if not isinstance(key, str) or _NAME_CONTROL_RE.search(key):
        raise ValueError('doc_invalid')
    clean = key.strip()
    if not clean or len(clean) > 128:
        raise ValueError('doc_invalid')
    return clean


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


def _ocr_pages(raw: bytes, pages: list[int]) -> dict[int, str]:
    """Render and recognize only the missing pages using local Windows components."""
    if os.name != 'nt':
        raise ValueError('ocr_unavailable')
    shell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        script = Path(__file__).with_name('ocr.ps1').read_text(encoding='ascii')
        with tempfile.TemporaryDirectory(prefix='agora-ocr-') as folder:
            work = Path(folder)
            (work/'input.pdf').write_bytes(raw)
            (work/'pages.txt').write_text('\n'.join(map(str, pages)), encoding='ascii')
            proc = subprocess.run([str(shell), '-NoProfile', '-NonInteractive', '-Command', script],
                env={**os.environ, 'AGORA_OCR_DIR': folder}, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=min(1200, 35 + 6*len(pages)))
            if proc.returncode:
                raise ValueError('ocr_unavailable' if proc.returncode == 3 else 'ocr_failed')
            result = json.loads((work/'text.json').read_text(encoding='utf-8-sig'))
            return {int(k): v for k,v in result.items()}
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        raise ValueError('ocr_failed') from exc


def _extract_pdf(raw: bytes) -> tuple[int, list[tuple[int, str]]]:
    total_pages, extracted, _ = _read_pdf(raw)
    return total_pages, extracted


def _read_pdf(raw: bytes) -> tuple[int, list[tuple[int, str]], list[int]]:
    """Return page count, page texts, and the textless pages that were not recognized."""
    if b'%PDF-' not in raw[:1024]:
        raise ValueError('doc_invalid')
    try:
        reader = pypdf.PdfReader(io.BytesIO(raw), strict=False)
        if reader.is_encrypted:
            if not reader.decrypt(''):
                raise ValueError('doc_protected')
        total_pages = len(reader.pages)
        extracted: list[tuple[int, str]] = []
        missing = []
        for page_num, page in enumerate(reader.pages, start=1):
            try:
                page_text = _clean_text(page.extract_text() or '')
            except Exception:
                page_text = ''
            if _has_meaningful_text(page_text):
                extracted.append((page_num, page_text))
            else:
                missing.append(page_num)
    except ValueError as error:
        if str(error) in ('doc_invalid', 'doc_empty', 'doc_protected'):
            raise
        raise ValueError('doc_invalid') from error
    except Exception as error:
        raise ValueError('doc_invalid') from error

    unread = []
    if missing:
        batch, unread = missing[:MAX_OCR_PAGES], missing[MAX_OCR_PAGES:]
        try:
            recognized = _ocr_pages(raw, batch)
        except ValueError:
            if not extracted:
                raise
            recognized, unread = {}, missing
        for number in batch:
            text = _clean_text(recognized.get(number, ''))
            if _has_meaningful_text(text):
                extracted.append((number, text))
        extracted.sort()
    if total_pages == 0 or not extracted:
        raise ValueError('doc_empty')
    return total_pages, extracted, unread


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


def _sanitize_pil_image(img: Image.Image) -> tuple[str, bytes]:
    """Strip metadata, flatten transparency, resize cleanly, and encode bounded JPEG."""
    if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
        rgba = img.convert('RGBA')
        rgb = Image.new('RGB', rgba.size, (255, 255, 255))
        rgb.paste(rgba, mask=rgba.getchannel('A'))
    else:
        rgb = img.convert('RGB')
    if max(rgb.size) > MAX_VISUAL_DIM:
        rgb = rgb.copy()
        rgb.thumbnail((MAX_VISUAL_DIM, MAX_VISUAL_DIM), Image.Resampling.LANCZOS)
    data = b''
    for quality in (82, 68, 55):
        buf = io.BytesIO()
        rgb.save(buf, format='JPEG', quality=quality, optimize=True)
        data = buf.getvalue()
        if len(data) <= MAX_VISUAL_BYTES:
            break
    if len(data) > MAX_VISUAL_BYTES and max(rgb.size) > 960:
        small = rgb.copy()
        small.thumbnail((960, 960), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        small.save(buf, format='JPEG', quality=65, optimize=True)
        data = buf.getvalue()
    return hashlib.sha256(data).hexdigest(), data


def _extract_image(raw: bytes) -> tuple[int, list[tuple[int, str]], list[tuple[int, str, bytes]]]:
    try:
        with Image.open(io.BytesIO(raw)) as img:
            if img.format not in ('JPEG', 'PNG', 'WEBP'):
                raise ValueError('doc_invalid')
            w, h = img.size
            if w <= 0 or h <= 0 or w * h > MAX_IMAGE_PIXELS:
                raise ValueError('doc_invalid')
            img.load()
            oriented = ImageOps.exif_transpose(img)
            key, jpeg = _sanitize_pil_image(oriented)
    except ValueError as error:
        if str(error) == 'doc_invalid':
            raise
        raise ValueError('doc_invalid') from error
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError('doc_invalid') from error
    return 1, [], [(1, key, jpeg)]


def _sample_indices(total: int, limit: int) -> list[int]:
    if total <= limit:
        return list(range(total))
    if limit <= 1:
        return [0]
    chosen: list[int] = []
    for j in range(limit):
        idx = round(j * (total - 1) / (limit - 1))
        if idx not in chosen:
            chosen.append(idx)
    return chosen


def _is_repeated_logo(occs: list[tuple[int, float, float, float, float, float, float, float, float, float]]) -> bool:
    pages = {item[0] for item in occs}
    if len(pages) < 2:
        return False
    max_frac = max(item[1] for item in occs)
    if len(pages) >= 3 and max_frac < 0.25:
        return True
    if max_frac < 0.04:
        return True
    if max_frac >= 0.15:
        return False
    ref = occs[0]
    same_pos = all(
        abs(o[2] - ref[2]) <= 16.0 and abs(o[3] - ref[3]) <= 16.0
        and abs(o[4] - ref[4]) <= 16.0 and abs(o[5] - ref[5]) <= 16.0
        for o in occs[1:]
    )
    if not same_pos:
        return False
    in_margin = all(o[3] >= 0.78 * o[9] or o[5] <= 0.22 * o[9] for o in occs)
    small_dim = max(max(o[6], o[7]) for o in occs) <= 160.0
    return in_margin or small_dim


def _inspect_pdf_page(page, page_num: int) -> tuple[list[tuple[bytes, tuple]], bool]:
    pw, ph = page.get_size()
    page_area = max(1.0, pw * ph)
    img_entries: list[tuple[bytes, tuple]] = []
    substantive = 0
    max_segs = 0
    shading = 0
    has_h_axis = False
    has_v_axis = False
    v_left, v_bottom, v_right, v_top = pw, ph, 0.0, 0.0
    v_any = False

    for obj in page.get_objects(max_depth=4):
        otype = obj.type
        try:
            left, bottom, right, top = obj.get_bounds()
        except Exception:
            continue
        dw, dh = abs(right - left), abs(top - bottom)
        if dw <= 0.5 and dh <= 0.5:
            continue
        frac = (dw * dh) / page_area

        if otype == pdfium_c.FPDF_PAGEOBJ_IMAGE:
            try:
                px_w, px_h = obj.get_px_size()
            except Exception:
                continue
            if px_w < 64 or px_h < 64 or px_w * px_h < 6400:
                continue
            if dw < 36.0 or dh < 36.0 or dw * dh < 2500.0:
                continue
            if max(dw, dh) / max(1.0, min(dw, dh)) > 10.0:
                continue
            try:
                raw_img = bytes(obj.get_data(decode_simple=False))
            except Exception:
                raw_img = f'{px_w}x{px_h}'.encode('ascii')
            sig = hashlib.sha256(f'{px_w}x{px_h}:'.encode('ascii') + raw_img).digest()[:16]
            img_entries.append((sig, (page_num, frac, left, bottom, right, top, dw, dh, pw, ph)))
        elif otype == pdfium_c.FPDF_PAGEOBJ_SHADING:
            if frac < 0.85 and dw >= 24.0 and dh >= 24.0:
                shading += 1
                v_left, v_bottom = min(v_left, left), min(v_bottom, bottom)
                v_right, v_top = max(v_right, right), max(v_top, top)
                v_any = True
        elif otype == pdfium_c.FPDF_PAGEOBJ_PATH:
            if frac >= 0.85:
                continue
            in_hf = bottom >= 0.90 * ph or top <= 0.10 * ph
            if in_hf and min(dw, dh) <= 4.0:
                continue
            is_h_line = dw >= 60.0 and dh <= 4.0 and not in_hf
            is_v_line = dh >= 60.0 and dw <= 4.0 and left >= 0.06 * pw and right <= 0.94 * pw
            if is_h_line:
                has_h_axis = True
            elif is_v_line:
                has_v_axis = True
            elif dw >= 4.0 and dh >= 4.0:
                substantive += 1
                try:
                    segs = int(pdfium_c.FPDFPath_CountSegments(obj))
                except Exception:
                    segs = 0
                if segs > max_segs:
                    max_segs = segs
            else:
                continue
            v_left, v_bottom = min(v_left, left), min(v_bottom, bottom)
            v_right, v_top = max(v_right, right), max(v_top, top)
            v_any = True

    has_vector_chart = False
    if v_any:
        uw, uh = v_right - v_left, v_top - v_bottom
        only_hf = v_bottom >= 0.85 * ph or v_top <= 0.15 * ph
        if not only_hf and uw >= 80.0 and uh >= 60.0 and uw * uh >= 8000.0:
            if (substantive >= 3 or (substantive >= 1 and has_h_axis and has_v_axis)
                    or max_segs >= 12 or (shading >= 1 and substantive >= 2)):
                has_vector_chart = True
    return img_entries, has_vector_chart


_pdfium_lock = threading.Lock()


def _extract_pdf_visuals(raw: bytes) -> tuple[int, list[tuple[int, str, bytes]], dict]:
    """Return page count, rendered figure pages, and what is still left to inspect or render."""
    state = dict(inspect=[], visual=[], logos=[], seen=[])
    # PDFium calls must not overlap across the HTTP server's upload threads.
    with _pdfium_lock:
        try:
            pdf = pdfium.PdfDocument(raw, password='')
        except Exception:
            return 0, [], state
        try:
            total_pages = len(pdf)
            if total_pages == 0:
                return 0, [], state
            scan = [i + 1 for i in _sample_indices(total_pages, MAX_PDF_SCAN_PAGES)]
            scanned = set(scan)
            state['inspect'] = [n for n in range(1, total_pages + 1) if n not in scanned]
            candidates = _find_figure_pages(pdf, scan, state)
            if len(candidates) > MAX_PDF_VISUALS:
                chosen = set(_sample_indices(len(candidates), MAX_PDF_VISUALS))
                state['visual'] = [n for i, n in enumerate(candidates) if i not in chosen]
                candidates = [n for i, n in enumerate(candidates) if i in chosen]
            return total_pages, _render_pages(pdf, candidates), state
        finally:
            pdf.close()


def _find_figure_pages(pdf, pages: list[int], state: dict) -> list[int]:
    """Pages with a new picture or a chart, ignoring logos. Signatures are remembered in state."""
    page_imgs: dict[int, list[str]] = {}
    page_vectors: set[int] = set()
    sig_occs: dict[str, list[tuple]] = {}
    for page_num in pages:
        page = pdf[page_num - 1]
        try:
            entries, has_vec = _inspect_pdf_page(page, page_num)
        finally:
            page.close()
        if entries:
            page_imgs[page_num] = [sig.hex() for sig, _ in entries]
            for sig, occ in entries:
                sig_occs.setdefault(sig.hex(), []).append(occ)
        if has_vec:
            page_vectors.add(page_num)

    logos = set(state['logos']) | {sig for sig, occs in sig_occs.items() if _is_repeated_logo(occs)}
    seen = set(state['seen'])
    candidates = []
    for page_num in pages:
        non_logo = list(dict.fromkeys(sig for sig in page_imgs.get(page_num, ()) if sig not in logos))
        new_sigs = [sig for sig in non_logo if sig not in seen]
        if new_sigs or (page_num in page_vectors and not non_logo):
            candidates.append(page_num)
            seen.update(new_sigs)
    state['logos'], state['seen'] = sorted(logos), sorted(seen)
    return candidates


def _render_pages(pdf, pages: list[int]) -> list[tuple[int, str, bytes]]:
    """Render bounded JPEG previews, dropping blank pages and repeats."""
    visuals_out: list[tuple[int, str, bytes]] = []
    seen_keys: set[str] = set()
    seen_thumbs: set[bytes] = set()
    for page_num in pages:
        page = pdf[page_num - 1]
        bitmap = None
        try:
            pw, ph = page.get_size()
            scale = min(2.0, MAX_VISUAL_DIM / max(pw, ph, 1.0))
            bitmap = page.render(scale=scale)
            rendered = bitmap.to_pil()
        finally:
            if bitmap is not None:
                bitmap.close()
            page.close()
        gray = rendered.convert('L')
        if ImageStat.Stat(gray).stddev[0] < 3.0:
            continue
        thumb = gray.resize((16, 16), Image.Resampling.BILINEAR).tobytes()
        key, jpeg = _sanitize_pil_image(rendered)
        if key in seen_keys or thumb in seen_thumbs:
            continue
        seen_keys.add(key)
        seen_thumbs.add(thumb)
        visuals_out.append((page_num, key, jpeg))
    return visuals_out


def _office_visuals(raw: bytes, refs: list) -> list[tuple[int, str, bytes]]:
    """Turn embedded pictures into visuals, skipping icons, broken files and repeats."""
    result, seen = [], set()
    if not refs:
        return result
    with office.open_archive(raw) as archive:
        for page, member in refs:
            try:
                data = office.read_member(archive, member, office.MAX_MEDIA_BYTES)
                with Image.open(io.BytesIO(data)) as img:
                    if img.format not in ('JPEG', 'PNG', 'WEBP'):
                        continue
                    w, h = img.size
                    if min(w, h) < 64 or w * h < 6400 or w * h > MAX_IMAGE_PIXELS:
                        continue
                    img.load()
                    key, jpeg = _sanitize_pil_image(ImageOps.exif_transpose(img))
            except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
                continue
            if key not in seen:
                seen.add(key)
                result.append((page, key, jpeg))
    return result


def _pending(ext: str, state: dict) -> dict | None:
    """Only keep state (and the original file) while something is left out."""
    if not (state.get('ocr') or state.get('inspect') or state.get('visual')):
        return None
    return dict(state, ext=ext)


def _analyze(raw: bytes, ext: str) -> tuple[int, list[tuple[int, str]], list, dict | None]:
    """Return (pages, page texts, visuals, what was left out) for any supported file."""
    if ext in IMAGE_EXTENSIONS:
        return (*_extract_image(raw), None)
    if ext in OFFICE_EXTENSIONS:
        total, pages, refs = office.extract(raw, ext)
        cleaned = [(n, _clean_text(t)) for n, t in pages]
        visuals_out = _office_visuals(raw, refs[:MAX_PDF_VISUALS])
        pages = [(n, t) for n, t in cleaned if _has_meaningful_text(t)]
        return total, pages, visuals_out, _pending(ext, dict(visual=refs[MAX_PDF_VISUALS:]))
    if ext != '.pdf':
        return (*_extract(raw, ext), [], None)
    try:
        total, pages, unread = _read_pdf(raw)
    except ValueError as error:
        if str(error) not in ('doc_empty', 'ocr_unavailable', 'ocr_failed'):
            raise
        vis_total, visuals_out, state = _extract_pdf_visuals(raw)
        if not (vis_total > 0 and visuals_out):
            raise
        total, pages = vis_total, []
        # An empty OCR result means those pages were read; a failed OCR means they were not.
        unread = list(range(MAX_OCR_PAGES + 1 if str(error) == 'doc_empty' else 1, total + 1))
    else:
        _, visuals_out, state = _extract_pdf_visuals(raw)
    state['ocr'] = unread
    return total, pages, visuals_out, _pending(ext, state)


def _chunk_pages(pages: list[tuple[int, str]], ext: str) -> list[tuple[int, int, str]]:
    rows = []
    for page_num, text in pages:
        if ext == '.xlsx':
            # Every chunk of a sheet names the sheet; rows already carry their column headers.
            title, _, body = text.partition('\n')
            parts = [f'{title}\n{part}' for part in
                     _split_chunks(body, chunk_size=max(200, CHUNK_SIZE - len(title) - 1), line_mode=True)]
        else:
            parts = _split_chunks(text, line_mode=ext == '.csv')
        rows.extend((page_num, index, part) for index, part in enumerate(parts))
    return rows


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


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


_DOC_COLUMNS = 'id, name, pages, chars, created_at, kind, url, pending, hash'
_ADDED_COLUMNS = (('documents', 'hash'), ('documents', 'kind'), ('documents', 'url'), ('documents', 'pending'),
                  ('digests', 'aliases'))
# Uploads run in parallel. Holding this around a write and its files keeps one upload from
# deleting a picture another one is about to use.
_write_lock = threading.RLock()


def _migrate(conn: sqlite3.Connection) -> None:
    """Add the newer columns to databases made by earlier versions."""
    for table, column in _ADDED_COLUMNS:
        columns = {row[1] for row in conn.execute(f'PRAGMA table_info({table})')}
        if columns and column not in columns:
            try:
                conn.execute(f'ALTER TABLE {table} ADD COLUMN {column} TEXT')
            except sqlite3.OperationalError as error:
                if 'duplicate column' not in str(error):
                    raise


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
            conn.execute(
                'CREATE TABLE IF NOT EXISTS visuals ('
                'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                'doc_id TEXT NOT NULL, '
                'page INTEGER NOT NULL, '
                'seq INTEGER NOT NULL, '
                'key TEXT NOT NULL, '
                'FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE)'
            )
            conn.execute('CREATE INDEX IF NOT EXISTS idx_visuals_doc_seq ON visuals (doc_id, seq)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_visuals_key ON visuals (key)')
            conn.execute(
                'CREATE TABLE IF NOT EXISTS visual_analyses ('
                'key TEXT PRIMARY KEY, '
                'text TEXT NOT NULL, '
                'updated_at INTEGER NOT NULL)'
            )
            conn.execute(
                'CREATE TABLE IF NOT EXISTS digests ('
                'doc_id TEXT PRIMARY KEY, '
                'text TEXT NOT NULL, '
                'FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE)'
            )
        _migrate(conn)
        yield conn


@contextmanager
def _transaction(db_path: Path):
    """One serialized write: everything checked inside still holds when it commits."""
    with _write_lock, _connect(db_path, create=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        yield conn


def _kind(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        return 'image'
    return ext[1:] if ext in OFFICE_EXTENSIONS or ext in ('.pdf', '.csv') else 'text'


def _load_state(pending: str | None) -> dict | None:
    try:
        state = json.loads(pending) if pending else None
    except ValueError:
        return None
    return state if isinstance(state, dict) else None


def _meta(row: tuple, visual_count: int = 0) -> dict:
    doc_id, name, pages, chars, created_at, kind, url, pending = row[:8]
    meta = dict(id=doc_id, name=name, pages=pages, chars=chars, kind=kind or _kind(name), created_at=created_at)
    if url:
        meta['url'] = url
    if visual_count:
        meta['visual_count'] = visual_count
    state = _load_state(pending)
    if state:
        left = set(state.get('ocr', ())) | set(state.get('inspect', ()))
        meta['limits'] = dict(pages=pages, scanned=pages - len(left),
                              visuals_found=visual_count + len(state.get('visual', ())), visuals_kept=visual_count)
    return meta


def _rows(conn: sqlite3.Connection) -> list[tuple]:
    return conn.execute(f'SELECT {_DOC_COLUMNS} FROM documents ORDER BY created_at ASC, rowid ASC').fetchall()


def _row(conn: sqlite3.Connection, doc_id: str) -> tuple | None:
    return conn.execute(f'SELECT {_DOC_COLUMNS} FROM documents WHERE id = ?', (doc_id,)).fetchone()


def _meta_of(conn: sqlite3.Connection, doc_id: str) -> dict:
    count = 0
    if _has_table(conn, 'visuals'):
        count = conn.execute('SELECT COUNT(*) FROM visuals WHERE doc_id = ?', (doc_id,)).fetchone()[0]
    return _meta(_row(conn, doc_id), count)


def _same(conn: sqlite3.Connection, column: str, value: str | None) -> str | None:
    """Id of the document with this content hash or url. Rows from older versions have neither."""
    if not value:
        return None
    row = conn.execute(f'SELECT id FROM documents WHERE {column} = ? ORDER BY created_at LIMIT 1', (value,)).fetchone()
    return row[0] if row else None


def _name_key(name: str) -> str:
    return unicodedata.normalize('NFC', name).casefold()


def _named(conn: sqlite3.Connection, name: str, ignore: str | None = None) -> dict | None:
    wanted = _name_key(name)
    for doc_id, other in conn.execute('SELECT id, name FROM documents ORDER BY created_at, rowid'):
        if doc_id != ignore and _name_key(other) == wanted:
            return dict(id=doc_id, name=other)
    return None


def _distinct_name(conn: sqlite3.Connection, name: str, ignore: str | None = None) -> str:
    ext = Path(name).suffix
    if ext.lower() not in ALLOWED_EXTENSIONS:
        ext = ''
    stem = name[:len(name) - len(ext)]
    candidate, number = name, 1
    while _named(conn, candidate, ignore):
        number += 1
        suffix = f' ({number})'
        candidate = f'{stem[:MAX_NAME_LENGTH - len(ext) - len(suffix)].rstrip()}{suffix}{ext}'
    return candidate


def _original_path(data_dir: Path, group_id: str, doc_id: str) -> Path:
    if not isinstance(doc_id, str) or not _KEY_RE.fullmatch(doc_id):
        raise ValueError('doc_invalid')
    return _visual_dir(data_dir, group_id) / f'{doc_id}.orig'


def _write_files(data_dir: Path, group_id: str, files: list[tuple[Path, bytes]], written: list[Path]) -> None:
    if not files:
        return
    _visual_dir(data_dir, group_id).mkdir(parents=True, exist_ok=True)
    for path, data in files:
        if not path.exists():
            written.append(path)
            path.write_bytes(data)


def _delete_files(data_dir: Path, group_id: str, paths: list[Path]) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        folder = _visual_dir(data_dir, group_id)
        if folder.exists() and not any(folder.iterdir()):
            folder.rmdir()
    except OSError:
        pass


def _insert_content(conn: sqlite3.Connection, doc_id: str, chunk_rows: list, visual_items: list) -> None:
    conn.executemany(
        'INSERT INTO chunks (doc_id, page, chunk_index, seq, text) VALUES (?, ?, ?, ?, ?)',
        [(doc_id, page, index, seq, text) for seq, (page, index, text) in enumerate(chunk_rows)],
    )
    conn.executemany(
        'INSERT INTO visuals (doc_id, page, seq, key) VALUES (?, ?, ?, ?)',
        [(doc_id, page, seq, key) for seq, (page, key, _) in enumerate(visual_items)],
    )


def _delete_content(conn: sqlite3.Connection, doc_id: str) -> list[str]:
    """Delete a document's passages and visuals; return the picture keys it used."""
    keys = [row[0] for row in conn.execute('SELECT DISTINCT key FROM visuals WHERE doc_id = ?', (doc_id,))]
    conn.execute('DELETE FROM visuals WHERE doc_id = ?', (doc_id,))
    conn.execute('DELETE FROM chunks WHERE doc_id = ?', (doc_id,))
    return keys


def _forget_unused(conn: sqlite3.Connection, data_dir: Path, group_id: str, keys: list[str]) -> list[Path]:
    """Drop cached analyses nothing refers to any more; return their picture files."""
    paths = []
    for key in keys:
        if conn.execute('SELECT 1 FROM visuals WHERE key = ? LIMIT 1', (key,)).fetchone():
            continue
        conn.execute('DELETE FROM visual_analyses WHERE key = ?', (key,))
        try:
            paths.append(_visual_path(data_dir, group_id, key))
        except ValueError:
            pass
    return paths


def _picture_files(data_dir: Path, group_id: str, visual_items: list) -> list[tuple[Path, bytes]]:
    return [(_visual_path(data_dir, group_id, key), jpeg) for _, key, jpeg in visual_items]


def upload(data_dir: Path, group_id: str, name: str, base64_string: str,
           *, replace: str | None = None, force: bool = False) -> dict:
    """Extract and store one file.

    Returns its meta; the existing meta with duplicate=True when identical content is already there; or
    {conflict} when the name is taken by other content and neither replace nor force was given.
    """
    db_path = _db_path(data_dir, group_id)
    clean_name, ext = _sanitize_name(name)
    raw = _decode_base64(base64_string)
    if replace is not None and not isinstance(replace, str):
        raise ValueError('doc_invalid')
    digest = hashlib.sha256(raw).hexdigest()

    def settled(conn):
        existing = _same(conn, 'hash', digest)
        if existing:
            return dict(_meta_of(conn, existing), duplicate=True)
        taken = _named(conn, clean_name) if not (replace or force) else None
        return {'conflict': taken} if taken else None

    # Answer before the slow extraction when we can; checked again inside the write transaction.
    if db_path.exists():
        with _connect(db_path, create=False) as conn:
            if _has_table(conn, 'documents') and (found := settled(conn)):
                return found

    total_pages, pages, visual_items, state = _analyze(raw, ext)
    chunk_rows = _chunk_pages(pages, ext)
    if not chunk_rows and not visual_items:
        raise ValueError('doc_empty')

    doc_id = uuid.uuid4().hex
    written: list[Path] = []
    stale: list[Path] = []
    try:
        with _transaction(db_path) as conn:
            if found := settled(conn):
                return found
            stored_name = _distinct_name(conn, clean_name, replace)
            old_keys = []
            if replace and _row(conn, replace):
                old_keys = _delete_content(conn, replace)
                conn.execute('DELETE FROM documents WHERE id = ?', (replace,))
                stale.append(_original_path(data_dir, group_id, replace))
            conn.execute(
                'INSERT INTO documents (id, name, pages, chars, created_at, hash, kind, pending) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (doc_id, stored_name, total_pages, sum(len(t) for _, t in pages), int(time.time() * 1000),
                 digest, _kind(clean_name), json.dumps(state) if state else None),
            )
            _insert_content(conn, doc_id, chunk_rows, visual_items)
            files = _picture_files(data_dir, group_id, visual_items)
            if state:
                files.append((_original_path(data_dir, group_id, doc_id), raw))
            _write_files(data_dir, group_id, files, written)
            stale += _forget_unused(conn, data_dir, group_id, old_keys)
            meta = _meta_of(conn, doc_id)
    except Exception:
        _delete_files(data_dir, group_id, written)
        raise
    with _write_lock:
        _delete_files(data_dir, group_id, stale)
    return meta


def check(data_dir: Path, group_id: str, name: str, sha256: str) -> dict:
    """Tell, before uploading, whether this content or name is already at the table."""
    db_path = _db_path(data_dir, group_id)
    clean_name, _ = _sanitize_name(name)
    if not isinstance(sha256, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', sha256):
        raise ValueError('doc_invalid')
    if not db_path.exists():
        return {}
    with _connect(db_path, create=False) as conn:
        if not _has_table(conn, 'documents'):
            return {}
        if existing := _same(conn, 'hash', sha256.lower()):
            return {'duplicate': _meta_of(conn, existing)}
        taken = _named(conn, clean_name)
        return {'conflict': taken} if taken else {}


def more(data_dir: Path, group_id: str, doc_id: str) -> dict:
    """Process the next part of what the first pass left out; call again while limits remain."""
    db_path = _db_path(data_dir, group_id)
    if not isinstance(doc_id, str) or not db_path.exists():
        raise ValueError('doc_missing')
    with _connect(db_path, create=False) as conn:
        row = _row(conn, doc_id) if _has_table(conn, 'documents') else None
        if not row:
            raise ValueError('doc_missing')
        pending = row[7]
        state = _load_state(pending)
        if not state:
            return _meta_of(conn, doc_id)
    try:
        raw = _original_path(data_dir, group_id, doc_id).read_bytes()
    except OSError as error:
        raise ValueError('doc_missing') from error

    ext = state.get('ext')
    pages: list[tuple[int, str]] = []
    visual_items: list[tuple[int, str, bytes]] = []
    if ext == '.pdf':
        unread = state.get('ocr', [])
        batch, failure = unread[:MORE_OCR_PAGES], None
        if batch:
            try:
                recognized = _ocr_pages(raw, batch)
            except ValueError as error:
                failure = error
            else:
                state['ocr'] = unread[len(batch):]
                for number in batch:
                    text = _clean_text(recognized.get(number, ''))
                    if _has_meaningful_text(text):
                        pages.append((number, text))
        inspect = state.get('inspect', [])[:MORE_SCAN_PAGES]
        waiting = state.get('visual', [])
        if inspect or waiting:
            with _pdfium_lock:
                pdf = pdfium.PdfDocument(raw, password='')
                try:
                    waiting = waiting + _find_figure_pages(pdf, inspect, state)
                    visual_items = _render_pages(pdf, waiting[:MORE_VISUALS])
                finally:
                    pdf.close()
            state['inspect'] = state.get('inspect', [])[len(inspect):]
            state['visual'] = waiting[MORE_VISUALS:]
        elif failure:
            raise failure
    elif ext in OFFICE_EXTENSIONS:
        waiting = state.get('visual', [])
        visual_items = _office_visuals(raw, waiting[:MORE_VISUALS])
        state['visual'] = waiting[MORE_VISUALS:]
    else:
        raise ValueError('doc_invalid')

    chunk_rows = _chunk_pages(pages, ext)
    state = _pending(ext, state)
    written: list[Path] = []
    try:
        with _transaction(db_path) as conn:
            row = _row(conn, doc_id)
            if not row:
                raise ValueError('doc_missing')
            if row[7] != pending:  # another request finished this part first
                return _meta_of(conn, doc_id)
            have = {r[0] for r in conn.execute('SELECT key FROM visuals WHERE doc_id = ?', (doc_id,))}
            visual_items = [item for item in visual_items if item[1] not in have]
            _insert_content(conn, doc_id, chunk_rows, visual_items)
            # Keep passages and pictures in page order after adding to the middle.
            for table, order in (('chunks', 'page, chunk_index, id'), ('visuals', 'page, id')):
                ids = conn.execute(f'SELECT id FROM {table} WHERE doc_id = ? ORDER BY {order}', (doc_id,)).fetchall()
                conn.executemany(f'UPDATE {table} SET seq = ? WHERE id = ?', [(i, r[0]) for i, r in enumerate(ids)])
            conn.execute(
                'UPDATE documents SET pending = ?, chars = chars + ? WHERE id = ?',
                (json.dumps(state) if state else None, sum(len(t) for _, t in pages), doc_id),
            )
            if chunk_rows:  # the summary predates this text; a summary the user removed stays removed
                conn.execute("DELETE FROM digests WHERE doc_id = ? AND text != ''", (doc_id,))
            _write_files(data_dir, group_id, _picture_files(data_dir, group_id, visual_items), written)
            meta = _meta_of(conn, doc_id)
    except Exception:
        _delete_files(data_dir, group_id, written)
        raise
    if not state:
        with _write_lock:
            _delete_files(data_dir, group_id, [_original_path(data_dir, group_id, doc_id)])
    return meta


def _link_name(title: str) -> str:
    name = _NAME_CONTROL_RE.sub(' ', title.replace('/', '-').replace('\\', '-'))
    return ' '.join(name.split())[:120].strip(' .') or 'link'


def add_link(data_dir: Path, group_id: str, page: dict) -> dict:
    """Store a fetched page {url, title, kind, raw}. The same url refreshes the stored copy in place."""
    db_path = _db_path(data_dir, group_id)
    url, raw = page['url'], page['raw']
    digest = hashlib.sha256(raw).hexdigest()
    if db_path.exists():
        with _connect(db_path, create=False) as conn:
            existing = _same(conn, 'url', url) if _has_table(conn, 'documents') else None
            if existing and _row(conn, existing)[8] == digest:
                return dict(_meta_of(conn, existing), duplicate=True)
    ext = '.pdf' if page['kind'] == 'pdf' else '.txt'
    try:
        total_pages, pages, visual_items, state = _analyze(raw, ext)
    except ValueError as error:
        if str(error) in ('doc_empty', 'doc_invalid'):
            raise ValueError('link_empty') from error
        raise
    chunk_rows = _chunk_pages(pages, ext)
    chars = sum(len(t) for _, t in pages)

    written: list[Path] = []
    stale: list[Path] = []
    try:
        with _transaction(db_path) as conn:
            doc_id = _same(conn, 'url', url)
            old_keys = []
            if doc_id:
                if _row(conn, doc_id)[8] == digest:
                    return dict(_meta_of(conn, doc_id), duplicate=True)
                old_keys = _delete_content(conn, doc_id)
                conn.execute("DELETE FROM digests WHERE doc_id = ? AND text != ''", (doc_id,))
                conn.execute('UPDATE documents SET pages = ?, chars = ?, hash = ?, pending = ? WHERE id = ?',
                             (total_pages, chars, digest, json.dumps(state) if state else None, doc_id))
                if not state:
                    stale.append(_original_path(data_dir, group_id, doc_id))
            else:
                doc_id = uuid.uuid4().hex
                conn.execute(
                    'INSERT INTO documents (id, name, pages, chars, created_at, hash, kind, url, pending) '
                    "VALUES (?, ?, ?, ?, ?, ?, 'link', ?, ?)",
                    (doc_id, _distinct_name(conn, _link_name(page['title'])), total_pages, chars,
                     int(time.time() * 1000), digest, url, json.dumps(state) if state else None),
                )
            _insert_content(conn, doc_id, chunk_rows, visual_items)
            _write_files(data_dir, group_id, _picture_files(data_dir, group_id, visual_items), written)
            if state:
                original = _original_path(data_dir, group_id, doc_id)
                original.parent.mkdir(parents=True, exist_ok=True)
                original.write_bytes(raw)
            stale += _forget_unused(conn, data_dir, group_id, old_keys)
            meta = _meta_of(conn, doc_id)
    except Exception:
        _delete_files(data_dir, group_id, written)
        raise
    with _write_lock:
        _delete_files(data_dir, group_id, stale)
    return meta


def copy(data_dir: Path, group_id: str, doc_id: str, to: str) -> dict:
    """Copy a document with its summary and visual analyses to another table."""
    source = _db_path(data_dir, group_id)
    target = _db_path(data_dir, to)
    if not isinstance(doc_id, str) or not source.exists():
        raise ValueError('doc_missing')
    with _write_lock:  # nothing may remove the source files while they are read
        with _connect(source, create=True) as conn:
            row = _row(conn, doc_id)
            if not row:
                raise ValueError('doc_missing')
            if to == group_id:
                return dict(_meta_of(conn, doc_id), duplicate=True)
            chunks = conn.execute(
                'SELECT page, chunk_index, text FROM chunks WHERE doc_id = ? ORDER BY seq', (doc_id,)).fetchall()
            visual_rows = conn.execute(
                'SELECT page, key FROM visuals WHERE doc_id = ? ORDER BY seq', (doc_id,)).fetchall()
            summary = conn.execute('SELECT text, aliases FROM digests WHERE doc_id = ?', (doc_id,)).fetchone()
            analyses = [found for _, key in visual_rows if (found := conn.execute(
                'SELECT key, text, updated_at FROM visual_analyses WHERE key = ?', (key,)).fetchone())]
        visual_items = []
        for page, key in visual_rows:
            try:
                visual_items.append((page, key, _visual_path(data_dir, group_id, key).read_bytes()))
            except OSError:
                continue
        _, name, pages, chars, _, kind, url, pending, digest = row
        original = None
        if _load_state(pending):
            try:
                original = _original_path(data_dir, group_id, doc_id).read_bytes()
            except OSError:
                pending = None

        new_id = uuid.uuid4().hex
        written: list[Path] = []
        try:
            with _transaction(target) as conn:
                if existing := _same(conn, 'url', url) or _same(conn, 'hash', digest):
                    return dict(_meta_of(conn, existing), duplicate=True)
                conn.execute(
                    f'INSERT INTO documents ({_DOC_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (new_id, _distinct_name(conn, name), pages, chars, int(time.time() * 1000), kind, url,
                     pending, digest),
                )
                _insert_content(conn, new_id, chunks, visual_items)
                if summary:
                    conn.execute('INSERT INTO digests (doc_id, text, aliases) VALUES (?, ?, ?)', (new_id, *summary))
                conn.executemany('INSERT OR IGNORE INTO visual_analyses (key, text, updated_at) VALUES (?, ?, ?)',
                                 analyses)
                files = _picture_files(data_dir, to, visual_items)
                if original is not None:
                    files.append((_original_path(data_dir, to, new_id), original))
                _write_files(data_dir, to, files, written)
                meta = _meta_of(conn, new_id)
        except Exception:
            _delete_files(data_dir, to, written)
            raise
    return meta


def list_docs(data_dir: Path, group_id: str) -> list[dict]:
    """Return the meta of every document in a group, oldest first."""
    db_path = _db_path(data_dir, group_id)
    if not db_path.exists():
        return []
    with _connect(db_path, create=False) as conn:
        if not _has_table(conn, 'documents'):
            return []
        rows = _rows(conn)
        vis_counts: dict[str, int] = {}
        if _has_table(conn, 'visuals'):
            vis_counts = dict(conn.execute('SELECT doc_id, COUNT(*) FROM visuals GROUP BY doc_id').fetchall())
    return [_meta(row, vis_counts.get(row[0], 0)) for row in rows]


def remove(data_dir: Path, group_id: str, doc_id: str) -> None:
    """Delete a document, its passages, kept original, unused visual files and their cached analyses."""
    db_path = _db_path(data_dir, group_id)
    if not isinstance(doc_id, str) or not doc_id or not db_path.exists():
        return None
    with _write_lock:
        with _transaction(db_path) as conn:
            if not _row(conn, doc_id):
                return None
            keys = _delete_content(conn, doc_id)
            conn.execute('DELETE FROM documents WHERE id = ?', (doc_id,))
            stale = _forget_unused(conn, data_dir, group_id, keys)
        if _KEY_RE.fullmatch(doc_id):
            stale.append(_original_path(data_dir, group_id, doc_id))
        _delete_files(data_dir, group_id, stale)
    return None


_COMBINING = dict.fromkeys(range(0x300, 0x370))


def _fold(text: str) -> str:
    text = text.replace('İ', 'i').replace('I', 'i').replace('ı', 'i').casefold()
    if text.isascii():
        return text
    return unicodedata.normalize('NFKD', text).translate(_COMBINING)


def _tokenize(folded_text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(folded_text) if len(tok) >= 2 or tok.isdigit()]


@lru_cache(maxsize=100_000)
def _folded(text: str) -> str:
    return _fold(text)


@lru_cache(maxsize=2 * SCORED_CHUNKS)
def _indexed(text: str) -> tuple[str, Counter, int]:
    """Folded text and token counts of a passage; reused by every message about the same file."""
    folded = _folded(text)
    tokens = _tokenize(folded)
    return folded, Counter(tokens), len(tokens)


def _shortlist(chunks: list[dict], weights: dict[str, float], requested_pages: set[int]) -> list[dict]:
    """For very large files, find the passages worth scoring with a plain substring search."""
    needles = [(term[:5], weight) for term, weight in weights.items()]
    ranked = []
    for index, chunk in enumerate(chunks):
        folded = _folded(chunk['text'])
        hits = [(weight, folded.count(needle)) for needle, weight in needles if needle in folded]
        if chunk['page'] in requested_pages:
            ranked.append((math.inf, 0, index))
        elif hits:
            ranked.append((sum(w for w, _ in hits), sum(n for _, n in hits), index))
    ranked.sort(key=lambda item: (-item[0], -item[1], item[2]))
    return [chunks[index] for index in sorted(item[2] for item in ranked[:SCORED_CHUNKS])]


def _expand_terms(terms: list[str], query_tokens: list[str], aliases: list[dict]) -> list[str]:
    """Other words for what the query says, from the saved per-file synonym lists."""
    def mentioned(phrase: list[str]) -> bool:
        return bool(phrase) and all(any(_term_match(q, word) for q in query_tokens) for word in phrase)

    extra: dict[str, None] = {}
    for table in aliases:
        for term, synonyms in table.items():
            group = [[w for w in _tokenize(_fold(phrase)) if w not in _STOPWORDS] for phrase in (term, *synonyms)]
            if any(mentioned(phrase) for phrase in group):
                extra.update(dict.fromkeys(word for phrase in group for word in phrase))
    return [word for word in extra if word not in terms][:40]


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

        if doc_raw_sizes[doc['id']] <= doc_budget:  # short enough to show whole, e.g. a small slide deck
            for chunk in doc_chunks:
                entry = _format_entry(doc['name'], chunk['page'], chunk['text'])
                sep_len = 2 if entries else 0
                if used + sep_len + len(entry) > max_chars:
                    break
                entries.append(entry)
                used += sep_len + len(entry)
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
    alias_terms: list[str] = (),
) -> list[tuple[float, dict]]:
    unique_terms = list(dict.fromkeys(query_terms))
    weights = dict.fromkeys(alias_terms, ALIAS_WEIGHT)
    weights.update(dict.fromkeys(unique_terms, 1.0))
    if not weights and not requested_pages:
        return []

    if len(all_chunks) > SCORED_CHUNKS:
        all_chunks = _shortlist(all_chunks, weights, requested_pages)
    n_chunks = len(all_chunks)
    tokenized = [_indexed(chunk['text']) for chunk in all_chunks]
    avgdl = sum(length for _, _, length in tokenized) / max(1, n_chunks)

    # Match each query word against the vocabulary once instead of once per passage.
    vocabulary = set().union(*(counts.keys() for _, counts, _ in tokenized))
    matched = {q: {d: m for d in vocabulary if (m := _term_match(q, d)) > 0.0} for q in weights}
    df_counts: dict[str, int] = {term: 0 for term in weights}
    chunk_term_tfs: list[dict[str, float]] = []
    for _, counts, _ in tokenized:
        tfs: dict[str, float] = {}
        for q, words in matched.items():
            hits = words.keys() & counts.keys()
            if hits:
                tfs[q] = sum(words[d] * counts[d] for d in hits)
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
            score += weights[q] * idfs[q] * ((tf * (k1 + 1.0)) / denom)
        if tfs and unique_terms:
            score *= 1.0 + 0.25 * (sum(q in tfs for q in unique_terms) / len(unique_terms))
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


def _is_visual_token(token: str) -> bool:
    return token in _VISUAL_TOKENS or any(token.startswith(prefix) for prefix in _VISUAL_PREFIXES)


def _representative_visuals(items: list[dict], limit: int = MAX_VISUAL_RESULTS) -> list[dict]:
    if len(items) <= limit:
        return list(items)
    return [items[i] for i in _sample_indices(len(items), limit)]


def visuals(data_dir: Path, group_id: str, ids: list[str], query: str) -> list[dict]:
    """Return up to 3 relevant or representative JPEG visuals {key, name, page, data} for selected docs."""
    db_path = _db_path(data_dir, group_id)
    if not ids or not db_path.exists():
        return []
    if isinstance(ids, (str, bytes)):
        raise ValueError('doc_invalid')

    ordered_ids: list[str] = []
    seen_ids: set[str] = set()
    for doc_id in ids:
        if isinstance(doc_id, str) and doc_id and doc_id not in seen_ids:
            seen_ids.add(doc_id)
            ordered_ids.append(doc_id)
    if not ordered_ids:
        return []

    placeholders = ', '.join('?' for _ in ordered_ids)
    with _connect(db_path, create=False) as conn:
        if not _has_table(conn, 'visuals'):
            return []
        doc_rows = conn.execute(
            f'SELECT id, name, pages, chars FROM documents WHERE id IN ({placeholders})',
            ordered_ids,
        ).fetchall()
        if not doc_rows:
            return []
        docs_by_id = {
            doc_id: dict(id=doc_id, name=name, pages=pages, chars=chars)
            for doc_id, name, pages, chars in doc_rows
        }
        docs = [docs_by_id[doc_id] for doc_id in ordered_ids if doc_id in docs_by_id]
        valid_ids = [doc['id'] for doc in docs]
        ph = ', '.join('?' for _ in valid_ids)
        vis_rows = conn.execute(
            f'SELECT doc_id, page, seq, key FROM visuals WHERE doc_id IN ({ph}) ORDER BY seq ASC',
            valid_ids,
        ).fetchall()
        if not vis_rows:
            return []
        chunk_rows = conn.execute(
            f'SELECT doc_id, page, chunk_index, seq, text FROM chunks WHERE doc_id IN ({ph}) ORDER BY seq ASC',
            valid_ids,
        ).fetchall()

    visuals_by_doc: dict[str, list[dict]] = {doc['id']: [] for doc in docs}
    for doc_id, page, seq, key in vis_rows:
        visuals_by_doc[doc_id].append(dict(doc_id=doc_id, name=docs_by_id[doc_id]['name'], page=page, seq=seq, key=key))

    chunks_by_doc: dict[str, list[dict]] = {doc['id']: [] for doc in docs}
    doc_order_map = {doc['id']: idx for idx, doc in enumerate(docs)}
    for doc_id, page, chunk_index, seq, text in chunk_rows:
        chunks_by_doc[doc_id].append(dict(
            doc_id=doc_id, doc_name=docs_by_id[doc_id]['name'], doc_order=doc_order_map[doc_id],
            page=page, chunk_index=chunk_index, seq=seq, text=text,
        ))

    query_text = query if isinstance(query, str) else ''
    folded_query = _fold(query_text)
    requested_pages = _extract_page_refs(folded_query)
    raw_tokens = _tokenize(folded_query)
    content_tokens = [tok for tok in raw_tokens if tok not in _STOPWORDS]
    has_visual_intent = any(_is_visual_token(tok) for tok in content_tokens)
    has_summary_intent = (
        any(phrase in folded_query for phrase in _SUMMARY_PHRASES)
        or any(_is_summary_token(tok) for tok in content_tokens)
    )
    topic_tokens = [
        tok for tok in content_tokens
        if not _is_summary_token(tok) and not _is_generic_doc_token(tok)
    ]
    non_visual_topics = [tok for tok in topic_tokens if not _is_visual_token(tok)]
    is_summary_or_empty = not content_tokens or (has_summary_intent and not topic_tokens)

    active_terms = non_visual_topics if (has_visual_intent and non_visual_topics) else (
        topic_tokens if (has_summary_intent and topic_tokens) else [
            tok for tok in content_tokens if not _is_generic_doc_token(tok)
        ] or content_tokens
    )
    if requested_pages:
        page_strs = {str(p) for p in requested_pages}
        active_terms = [tok for tok in active_terms if tok not in page_strs and tok not in ('sayfa', 'sf', 'page', 'pg')]

    # Select ranked candidates per document: list of (priority, score, doc_order, vis_dict)
    per_doc_picks: list[list[tuple[int, float, int, dict]]] = []
    for doc_order, doc in enumerate(docs):
        doc_vis = visuals_by_doc.get(doc['id'], [])
        if not doc_vis:
            continue
        doc_chunks = chunks_by_doc.get(doc['id'], [])
        visual_only = len(doc_chunks) == 0

        if requested_pages:
            page_hits = [v for v in doc_vis if v['page'] in requested_pages]
            if page_hits:
                per_doc_picks.append([(3, 100.0 - idx, doc_order, v) for idx, v in enumerate(page_hits)])
            continue

        if visual_only:
            reps = _representative_visuals(doc_vis, MAX_VISUAL_RESULTS)
            per_doc_picks.append([(2, 10.0 - idx, doc_order, v) for idx, v in enumerate(reps)])
            continue

        if is_summary_or_empty:
            reps = _representative_visuals(doc_vis, MAX_VISUAL_RESULTS)
            per_doc_picks.append([(1, 10.0 - idx, doc_order, v) for idx, v in enumerate(reps)])
            continue

        scored = _score_chunks(doc_chunks, active_terms, set()) if active_terms else []
        page_scores: dict[int, float] = {}
        for score, chunk in scored:
            p = chunk['page']
            if score > page_scores.get(p, 0.0):
                page_scores[p] = score
        top_score = max(page_scores.values(), default=0.0)

        matched_vis = [
            (page_scores[v['page']], v) for v in doc_vis if page_scores.get(v['page'], 0.0) > 0.0
        ]
        matched_vis.sort(key=lambda item: (-item[0], item[1]['seq']))

        if has_visual_intent:
            if matched_vis and (top_score == 0.0 or matched_vis[0][0] >= 0.4 * top_score):
                per_doc_picks.append([(2, sc, doc_order, v) for sc, v in matched_vis[:MAX_VISUAL_RESULTS]])
            else:
                reps = _representative_visuals(doc_vis, MAX_VISUAL_RESULTS)
                per_doc_picks.append([(1, 10.0 - idx, doc_order, v) for idx, v in enumerate(reps)])
            continue

        # Specific non-visual query on a mixed PDF: return visuals only if relevant to matched pages
        if matched_vis and top_score > 0.0:
            relevant = [(sc, v) for sc, v in matched_vis if sc >= 0.55 * top_score]
            if relevant:
                per_doc_picks.append([(2, sc, doc_order, v) for sc, v in relevant[:MAX_VISUAL_RESULTS]])
        elif not scored:
            text_pages = {c['page'] for c in doc_chunks}
            textless_vis = [v for v in doc_vis if v['page'] not in text_pages]
            if textless_vis:
                reps = _representative_visuals(textless_vis, MAX_VISUAL_RESULTS)
                per_doc_picks.append([(1, 5.0 - idx, doc_order, v) for idx, v in enumerate(reps)])

    if not per_doc_picks:
        return []

    # Round-robin across matching docs so multi-doc queries stay balanced, up to 3 unique keys
    per_doc_picks.sort(key=lambda picks: (-picks[0][0], -picks[0][1], picks[0][2]))
    chosen: list[dict] = []
    seen_keys: set[str] = set()
    round_idx = 0
    while len(chosen) < MAX_VISUAL_RESULTS:
        progressed = False
        for picks in per_doc_picks:
            if round_idx < len(picks):
                progressed = True
                item = picks[round_idx][3]
                if item['key'] not in seen_keys:
                    try:
                        img_bytes = _visual_path(data_dir, group_id, item['key']).read_bytes()
                    except (ValueError, OSError):
                        continue
                    seen_keys.add(item['key'])
                    text_chars = sum(
                        len(c['text']) for c in chunks_by_doc.get(item['doc_id'], []) if c['page'] == item['page']
                    )
                    chosen.append(dict(key=item['key'], name=item['name'], page=item['page'],
                                       data=img_bytes, text_chars=text_chars))
                    if len(chosen) >= MAX_VISUAL_RESULTS:
                        break
        if not progressed:
            break
        round_idx += 1
    return chosen


def get_analysis(data_dir: Path, group_id: str, key: str) -> str | None:
    """Return cached visual analysis text for a group and visual key, or None."""
    db_path = _db_path(data_dir, group_id)
    if not isinstance(key, str) or _NAME_CONTROL_RE.search(key):
        return None
    clean_key = key.strip()
    if not clean_key or len(clean_key) > 128 or not db_path.exists():
        return None
    with _connect(db_path, create=False) as conn:
        if not _has_table(conn, 'visual_analyses'):
            return None
        row = conn.execute('SELECT text FROM visual_analyses WHERE key = ?', (clean_key,)).fetchone()
    return row[0] if row else None


def save_analysis(data_dir: Path, group_id: str, key: str, text: str) -> None:
    """Persist cached visual analysis text for a group and visual key."""
    db_path = _db_path(data_dir, group_id)
    clean_key = _validate_analysis_key(key)
    if not isinstance(text, str):
        raise ValueError('doc_invalid')
    cleaned = _clean_text(text)
    if not cleaned:
        return None
    updated_at = int(time.time() * 1000)
    with _connect(db_path, create=True) as conn:
        conn.execute(
            'INSERT INTO visual_analyses (key, text, updated_at) VALUES (?, ?, ?) '
            'ON CONFLICT(key) DO UPDATE SET text = excluded.text, updated_at = excluded.updated_at',
            (clean_key, cleaned, updated_at),
        )
    return None


def digests(data_dir: Path, group_id: str) -> dict[str, str]:
    """Return the saved summary of each document in a group."""
    db_path = _db_path(data_dir, group_id)
    if not db_path.exists():
        return {}
    with _connect(db_path, create=False) as conn:
        return dict(conn.execute('SELECT doc_id, text FROM digests')) if _has_table(conn, 'digests') else {}


def save_digest(data_dir: Path, group_id: str, doc_id: str, text: str | None,
                aliases: dict[str, list[str]] | None = None) -> None:
    """Save a document summary and its synonyms, unless the document was deleted in the meantime.

    "" records that the user removed the summary (synonyms go too). None deletes the record so it is made again.
    Without aliases, the ones already saved are kept.
    """
    if text is not None and not isinstance(text, str):
        raise ValueError('doc_invalid')
    with _transaction(_db_path(data_dir, group_id)) as conn:
        if text is None:
            conn.execute('DELETE FROM digests WHERE doc_id = ?', (doc_id,))
            return
        cleaned = _clean_text(text)
        if aliases is None:
            row = conn.execute('SELECT aliases FROM digests WHERE doc_id = ?', (doc_id,)).fetchone()
            saved = row[0] if row else None
        else:
            saved = json.dumps(aliases, ensure_ascii=False) if aliases else None
        conn.execute(
            'INSERT OR REPLACE INTO digests (doc_id, text, aliases) SELECT id, ?, ? FROM documents WHERE id = ?',
            (cleaned, saved if cleaned else None, doc_id),
        )


def source_text(data_dir: Path, group_id: str, doc_id: str, max_chunks: int = 60) -> str:
    """Return a document's text for summarizing, sampled evenly when it is long."""
    db_path = _db_path(data_dir, group_id)
    if not db_path.exists():
        return ''
    with _connect(db_path, create=False) as conn:
        rows = conn.execute('SELECT text FROM chunks WHERE doc_id = ? ORDER BY seq', (doc_id,)).fetchall()
    return '\n'.join(rows[i][0] for i in _sample_indices(len(rows), max_chunks)) if rows else ''


def context(data_dir: Path, group_id: str, ids: list[str], query: str,
            *, limit: int = MAX_CONTEXT_CHARS, relevant_only: bool = False) -> str:
    """Return relevant or distributed passages with page numbers, up to limit characters.

    With relevant_only, return nothing unless the query matches a passage or names a page.
    """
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
        alias_rows = conn.execute(
            f'SELECT aliases FROM digests WHERE doc_id IN ({chunk_placeholders})', valid_ids,
        ).fetchall() if _has_table(conn, 'digests') else []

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
        if relevant_only:
            return ''
        return _build_distributed_context(docs, chunks_by_doc, limit)

    active_terms = topic_tokens if (has_summary_intent and topic_tokens) else [
        tok for tok in content_tokens if not _is_generic_doc_token(tok)
    ] or content_tokens
    if requested_pages:
        page_strs = {str(p) for p in requested_pages}
        active_terms = [tok for tok in active_terms if tok not in page_strs and tok not in ('sayfa', 'sf', 'page', 'pg')]

    alias_terms = _expand_terms(active_terms, raw_tokens, [t for row in alias_rows if (t := _load_state(row[0]))])
    scored = _score_chunks(all_chunks, active_terms, requested_pages, alias_terms)
    if not scored:
        if relevant_only:
            return ''
        return _build_distributed_context(docs, chunks_by_doc, limit)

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

    # Select passages fitting within limit
    selected: list[tuple[dict, str]] = []
    used = 0
    matched_doc_count = len(represented_docs)
    per_chunk_cap = 950 if matched_doc_count <= 2 else max(450, (limit - 200) // matched_doc_count)

    for chunk in prioritized:
        sep_len = 2 if selected else 0
        header = f"[{chunk['doc_name']} | p. {chunk['page']}]\n"
        avail = limit - used - sep_len - len(header)
        if avail < 60:
            break
        body_limit = min(avail, per_chunk_cap)
        excerpt_terms = active_terms + alias_terms
        body = _focused_excerpt(chunk['text'], excerpt_terms, body_limit)
        entry = f'{header}{body}'
        if used + sep_len + len(entry) > limit:
            body_limit = limit - used - sep_len - len(header)
            if body_limit < 40:
                break
            entry = f"{header}{_focused_excerpt(chunk['text'], excerpt_terms, body_limit)}"
        selected.append((chunk, entry))
        used += sep_len + len(entry)

    # Present selected passages cleanly in document order and page order
    selected.sort(key=lambda item: (item[0]['doc_order'], item[0]['page'], item[0]['seq']))
    result = '\n\n'.join(entry for _, entry in selected)
    return result[:limit] if len(result) > limit else result
