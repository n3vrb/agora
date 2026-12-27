"""DOCX, PPTX and XLSX reading with zipfile and ElementTree. Every archive is treated as hostile."""
from __future__ import annotations

from datetime import datetime, timedelta
import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

MAX_ENTRIES = 10_000
MAX_TOTAL_BYTES = 400 * 1024 * 1024
MAX_XML_BYTES = 60 * 1024 * 1024
MAX_SHEET_BYTES = 200 * 1024 * 1024
MAX_MEDIA_BYTES = 40 * 1024 * 1024
MAX_RATIO = 200
RATIO_FLOOR = 4 * 1024 * 1024
MAX_CELLS = 2_000_000
MAX_TEXT_CHARS = 20_000_000
MAX_CELL_CHARS = 32_767
MEDIA_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.webp')

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
FALLBACK = '{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback'
_OLE_MAGIC = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
_DATE_FORMATS = frozenset((*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)))


def open_archive(raw: bytes) -> zipfile.ZipFile:
    if raw.startswith(_OLE_MAGIC):
        # Password-protected Office files are OLE containers; so are the legacy .doc and .xls formats.
        raise ValueError('doc_protected' if 'EncryptedPackage'.encode('utf-16-le') in raw else 'doc_invalid')
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, OSError, NotImplementedError, ValueError) as error:
        raise ValueError('doc_invalid') from error
    infos = archive.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ValueError('doc_invalid')
    total = 0
    for info in infos:
        if info.flag_bits & 0x1:
            raise ValueError('doc_protected')
        total += info.file_size
        if info.file_size > RATIO_FLOOR and info.file_size > MAX_RATIO * max(1, info.compress_size):
            raise ValueError('doc_invalid')
    if total > MAX_TOTAL_BYTES:
        raise ValueError('doc_invalid')
    return archive


def read_member(archive: zipfile.ZipFile, name: str, limit: int = MAX_XML_BYTES) -> bytes:
    """Read one member into memory; zipfile never returns more than the declared size."""
    try:
        info = archive.getinfo(name)
        if info.file_size > limit:
            raise ValueError('doc_invalid')
        return archive.read(info)
    except (KeyError, zipfile.BadZipFile, zlib.error, OSError, NotImplementedError, EOFError, RuntimeError) as error:
        raise ValueError('doc_invalid') from error


def _safe_xml(data: bytes) -> bytes:
    # Office writes UTF-8. Refusing NUL bytes (UTF-16/32) makes the DOCTYPE search complete.
    if b'\x00' in data or b'<!DOCTYPE' in data or b'<!ENTITY' in data:
        raise ValueError('doc_invalid')
    return data


def _xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    try:
        return ET.fromstring(_safe_xml(read_member(archive, name)))
    except (ET.ParseError, LookupError) as error:
        raise ValueError('doc_invalid') from error


def _has(archive: zipfile.ZipFile, name: str) -> bool:
    return name in archive.NameToInfo


def _rels(archive: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """Relationship id -> (type suffix, member name) for one part."""
    folder, base = posixpath.split(part)
    path = posixpath.join(folder, '_rels', base + '.rels')
    if not _has(archive, path):
        return {}
    result = {}
    for rel in _xml(archive, path):
        target = rel.get('Target', '')
        if rel.get('TargetMode') == 'External' or not target:
            continue
        full = target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join(folder, target))
        result[rel.get('Id', '')] = (rel.get('Type', '').rsplit('/', 1)[-1], full)
    return result


def _walk(element: ET.Element, skip: tuple[str, ...] = (FALLBACK,)):
    """Document-order traversal without recursion, skipping duplicated fallback markup."""
    stack = [element]
    while stack:
        node = stack.pop()
        if node.tag in skip:
            continue
        yield node
        stack.extend(reversed(node))


def _media(archive: zipfile.ZipFile, rels: dict) -> list[str]:
    return [target for kind, target in rels.values()
            if kind == 'image' and target.lower().endswith(MEDIA_EXTENSIONS) and _has(archive, target)]


# ---------------------------------------------------------------- Word

def _word_paragraph(paragraph: ET.Element) -> str:
    parts = []
    for node in _walk(paragraph):
        tag = node.tag
        if tag == W + 't':
            parts.append(node.text or '')
        elif tag == W + 'tab':
            parts.append(' ')
        elif tag in (W + 'br', W + 'cr'):
            parts.append('\n')
        elif tag in (W + 'footnoteReference', W + 'endnoteReference'):
            parts.append(f'[{node.get(W + "id", "")}]')
    return ''.join(parts).strip()


def _word_blocks(container: ET.Element) -> list[str]:
    blocks = []
    stack = list(reversed(container))
    while stack:
        node = stack.pop()
        if node.tag == W + 'p':
            text = _word_paragraph(node)
            if not text:
                continue
            style = node.find(f'{W}pPr/{W}pStyle')
            value = (style.get(W + 'val', '') if style is not None else '').lower()
            match = re.match(r'(?:heading|balk|başlık|baslik|konubal)\D*(\d?)', value)
            if match or value == 'title':
                text = '#' * int((match and match.group(1)) or 1) + ' ' + text
            blocks.append(text)
        elif node.tag == W + 'tbl':
            rows = []
            for row in node.iter(W + 'tr'):
                cells = [' '.join(filter(None, (_word_paragraph(p) for p in cell.iter(W + 'p'))))
                         for cell in row.findall(W + 'tc')]
                if any(cells):
                    rows.append(' | '.join(cells))
            if rows:
                blocks.append('\n'.join(rows))
        elif node.tag != FALLBACK:
            stack.extend(reversed(node))
    return blocks


def _docx(archive):
    root = _xml(archive, 'word/document.xml')
    body = root.find(W + 'body')
    blocks = _word_blocks(body if body is not None else root)
    for part, tag, label in (('word/footnotes.xml', 'footnote', 'Footnotes'), ('word/endnotes.xml', 'endnote', 'Endnotes')):
        if not _has(archive, part):
            continue
        notes = []
        for note in _xml(archive, part).iter(W + tag):
            if note.get(W + 'type') in ('separator', 'continuationSeparator', 'continuationNotice'):
                continue
            text = ' '.join(filter(None, (_word_paragraph(p) for p in note.iter(W + 'p'))))
            if text:
                notes.append(f'[{note.get(W + "id", "")}] {text}')
        if notes:
            blocks.append(f'{label}:\n' + '\n'.join(notes))
    images = [(1, name) for name in _media(archive, _rels(archive, 'word/document.xml'))]
    return 1, [(1, '\n\n'.join(blocks))], images


# ---------------------------------------------------------------- PowerPoint

def _drawing_text(root: ET.Element) -> list[str]:
    blocks = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.tag == A + 'tbl':
            rows = []
            for row in node.iter(A + 'tr'):
                cells = [' '.join(filter(None, (_drawing_paragraph(p) for p in cell.iter(A + 'p'))))
                         for cell in row.findall(A + 'tc')]
                if any(cells):
                    rows.append(' | '.join(cells))
            blocks.extend(rows)
        elif node.tag == A + 'p':
            text = _drawing_paragraph(node)
            if text:
                blocks.append(text)
        elif node.tag != FALLBACK:
            stack.extend(reversed(node))
    return blocks


def _drawing_paragraph(paragraph: ET.Element) -> str:
    parts = []
    for node in paragraph:
        if node.tag == A + 'br':
            parts.append('\n')
        elif node.tag == A + 'r' or (node.tag == A + 'fld' and node.get('type') != 'slidenum'):
            parts.append(node.findtext(A + 't') or '')
    return ''.join(parts).strip()


def _pptx(archive):
    presentation = _xml(archive, 'ppt/presentation.xml')
    rels = _rels(archive, 'ppt/presentation.xml')
    slides = [rels[s.get(R + 'id')][1] for s in presentation.iter(P + 'sldId') if s.get(R + 'id') in rels]
    pages, images, seen, total = [], [], set(), 0
    for number, part in enumerate(slides, start=1):
        slide_rels = _rels(archive, part)
        lines = _drawing_text(_xml(archive, part))
        for kind, target in slide_rels.values():
            if kind == 'notesSlide' and _has(archive, target):
                notes = _drawing_text(_xml(archive, target))
                if notes:
                    lines.append('Notes:\n' + '\n'.join(notes))
        text = '\n'.join(lines)
        total += len(text)
        if total > MAX_TEXT_CHARS:
            raise ValueError('doc_invalid')
        pages.append((number, text))
        for name in _media(archive, slide_rels):
            if name not in seen:
                seen.add(name)
                images.append((number, name))
    return len(slides), pages, images


# ---------------------------------------------------------------- Excel

def _rich_text(element: ET.Element) -> str:
    """Shared and inline strings: plain or rich runs, without the phonetic hints."""
    parts = []
    for child in element:
        if child.tag == S + 't':
            parts.append(child.text or '')
        elif child.tag == S + 'r':
            parts.append(child.findtext(S + 't') or '')
    return ''.join(parts)[:MAX_CELL_CHARS]


def _stream(archive, name: str, tag: str, limit: int):
    """Yield each element with this tag, then free it, so large sheets stay small in memory."""
    data = _safe_xml(read_member(archive, name, limit))
    try:
        parents = []
        for event, node in ET.iterparse(io.BytesIO(data), events=('start', 'end')):
            if event == 'start':
                parents.append(node)
                continue
            parents.pop()
            if node.tag == tag:
                yield node
                if parents:
                    parents[-1].remove(node)
    except (ET.ParseError, LookupError) as error:
        raise ValueError('doc_invalid') from error


def _styles(archive) -> list[str]:
    """Display kind of each cell style: 'date', 'percent' or ''."""
    if not _has(archive, 'xl/styles.xml'):
        return []
    root = _xml(archive, 'xl/styles.xml')
    codes = {}
    for fmt in root.iter(S + 'numFmt'):
        code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|[_*].', '', fmt.get('formatCode', '')).lower()
        codes[fmt.get('numFmtId')] = 'percent' if '%' in code else 'date' if re.search(r'[ymdhs]', code) else ''
    kinds = []
    xfs = root.find(S + 'cellXfs')
    for xf in (xfs if xfs is not None else ()):
        number = xf.get('numFmtId', '0')
        if number in codes:
            kinds.append(codes[number])
        elif number in ('9', '10'):
            kinds.append('percent')
        else:
            kinds.append('date' if number.isdigit() and int(number) in _DATE_FORMATS else '')
    return kinds


def _number(value: str, kind: str, epoch: datetime) -> str:
    try:
        number = float(value)
        if kind == 'date':
            moment = epoch + timedelta(seconds=round(number * 86400))
            if 0 <= number < 1:
                return moment.strftime('%H:%M')
            return moment.strftime('%Y-%m-%d' if moment.hour == moment.minute == moment.second == 0 else '%Y-%m-%d %H:%M')
        if kind == 'percent':
            return f'{round(number * 100, 6):g}%'
        if number.is_integer() and abs(number) < 1e15:
            return str(int(number))
        return f'{number:.15g}'
    except (ValueError, OverflowError):
        return value[:MAX_CELL_CHARS]


def _column(reference: str, fallback: int) -> int:
    letters = 0
    for char in reference:
        if not 'A' <= char <= 'Z':
            break
        letters = letters * 26 + ord(char) - 64
        if letters > 16_384:
            break
    return letters or fallback


def _xlsx(archive):
    workbook = _xml(archive, 'xl/workbook.xml')
    rels = _rels(archive, 'xl/workbook.xml')
    props = workbook.find(S + 'workbookPr')
    old_mac = props is not None and props.get('date1904') in ('1', 'true')
    epoch = datetime(1904, 1, 1) if old_mac else datetime(1899, 12, 30)
    kinds = _styles(archive)
    shared = []
    if _has(archive, 'xl/sharedStrings.xml'):
        shared = [_rich_text(item) for item in _stream(archive, 'xl/sharedStrings.xml', S + 'si', MAX_SHEET_BYTES)]

    pages, cells, chars = [], 0, 0
    sheets = [s for s in workbook.iter(S + 'sheet') if rels.get(s.get(R + 'id'), ('',))[0] == 'worksheet']
    for number, sheet in enumerate(sheets, start=1):
        headers, lines, first = None, [], None
        for row in _stream(archive, rels[sheet.get(R + 'id')][1], S + 'row', MAX_SHEET_BYTES):
            values = {}
            for position, cell in enumerate(row.findall(S + 'c'), start=1):
                cells += 1
                kind = cell.get('t', 'n')
                if kind == 'inlineStr':
                    inline = cell.find(S + 'is')
                    text = _rich_text(inline) if inline is not None else ''
                else:
                    text = cell.findtext(S + 'v') or ''
                    if not text:
                        continue
                    if kind == 's':
                        try:
                            text = shared[int(text)]
                        except (ValueError, IndexError):
                            raise ValueError('doc_invalid') from None
                    elif kind == 'b':
                        text = 'TRUE' if text == '1' else 'FALSE'
                    elif kind == 'n':
                        try:
                            style = kinds[int(cell.get('s', '0'))]
                        except (ValueError, IndexError):
                            style = ''
                        text = _number(text, style, epoch)
                text = ' '.join(text.split())
                if text:
                    values[_column(cell.get('r', ''), position)] = (text, kind in ('s', 'str', 'inlineStr'))
            if cells > MAX_CELLS:
                raise ValueError('doc_invalid')
            if not values:
                continue
            if first is None:
                first = [text for text, _ in values.values()]
                if len(values) >= 2 and all(is_text and len(text) <= 80 for text, is_text in values.values()):
                    headers = {column: text for column, (text, _) in values.items()}
                    continue
            line = ' | '.join(f'{headers[c]}: {t}' if headers and c in headers else t for c, (t, _) in values.items())
            chars += len(line)
            if chars > MAX_TEXT_CHARS:
                raise ValueError('doc_invalid')
            lines.append(line)
        if not lines and first:
            lines = [' | '.join(first)]
        if lines:
            title = ' '.join(sheet.get('name', str(number)).split())
            pages.append((number, f'Sheet: {title}\n' + '\n'.join(lines)))
    return len(sheets), pages, []


def extract(raw: bytes, ext: str) -> tuple[int, list[tuple[int, str]], list[tuple[int, str]]]:
    """Return (page count, [(page, text)], [(page, image member)])."""
    reader = {'.docx': _docx, '.pptx': _pptx, '.xlsx': _xlsx}[ext]
    with open_archive(raw) as archive:
        try:
            return reader(archive)
        except (KeyError, AttributeError, IndexError, RecursionError) as error:
            raise ValueError('doc_invalid') from error
