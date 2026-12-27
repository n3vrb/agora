"""Office files, limits, duplicates, links, search synonyms and old databases."""
from __future__ import annotations

import base64
from contextlib import closing
import gzip
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
from pathlib import Path
import socket
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image

from backend import documents, files_api, links, office
from memory import shared
from test_documents import b64, make_text_pdf
from test_visualdocs import make_chart_image, make_rich_pdf, pil_bytes

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
RT = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'


def zip_bytes(parts: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return buf.getvalue()


def rels(*items) -> str:
    body = ''.join(f'<Relationship Id="{i}" Type="{RT}{kind}" Target="{target}"/>' for i, kind, target in items)
    return f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{body}</Relationships>'


def make_docx(extra: dict | None = None) -> bytes:
    body = ('<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Bütçe planı</w:t></w:r></w:p>'
            '<w:p><w:r><w:t xml:space="preserve">Toplam gider </w:t></w:r><w:r><w:t>arttı.</w:t></w:r>'
            '<w:r><w:footnoteReference w:id="2"/></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Kalem</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Tutar</w:t></w:r></w:p></w:tc></w:tr>'
            '<w:tr><w:tc><w:p><w:r><w:t>Kira</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>900</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
    return zip_bytes({
        'word/document.xml': f'<w:document {W}><w:body>{body}</w:body></w:document>',
        'word/footnotes.xml': f'<w:footnotes {W}><w:footnote w:type="separator" w:id="0"><w:p/></w:footnote>'
                              '<w:footnote w:id="2"><w:p><w:r><w:t>Kaynak muhasebe.</w:t></w:r></w:p></w:footnote></w:footnotes>',
        'word/_rels/document.xml.rels': rels(('rId1', 'image', 'media/a.png'), ('rId2', 'image', 'media/icon.png')),
        'word/media/a.png': pil_bytes(make_chart_image()),
        'word/media/icon.png': pil_bytes(Image.new('RGB', (16, 16), 'red')),
        **(extra or {}),
    })


def make_pptx(pictures: int = 1) -> bytes:
    def slide(text):
        return (f'<p:sld {P} {A}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p>'
                '</p:txBody></p:sp></p:spTree></p:cSld></p:sld>')
    parts = {
        'ppt/presentation.xml': f'<p:presentation {P} {R}><p:sldIdLst><p:sldId id="256" r:id="rId2"/>'
                                '<p:sldId id="257" r:id="rId1"/></p:sldIdLst></p:presentation>',
        'ppt/_rels/presentation.xml.rels': rels(('rId1', 'slide', 'slides/slide1.xml'), ('rId2', 'slide', 'slides/slide2.xml')),
        'ppt/slides/slide1.xml': slide('Second in order'),
        'ppt/slides/slide2.xml': slide('First in order'),
        'ppt/notesSlides/notesSlide1.xml': f'<p:notes {P} {A}><a:p><a:r><a:t>Speaker reminder</a:t></a:r></a:p>'
                                           '<a:p><a:fld type="slidenum"><a:t>77</a:t></a:fld></a:p></p:notes>',
    }
    images = []
    for n in range(pictures):
        colors = ((n * 11 % 250, 60, 120), (30, n * 7 % 250, 80))
        parts[f'ppt/media/i{n}.png'] = pil_bytes(make_chart_image(colors=colors, seed=n))
        images.append((f'img{n}', 'image', f'../media/i{n}.png'))
    parts['ppt/slides/_rels/slide2.xml.rels'] = rels(('n', 'notesSlide', '../notesSlides/notesSlide1.xml'), *images)
    return zip_bytes(parts)


def make_xlsx(rows: int = 3) -> bytes:
    shared_strings = ['Ürün', 'Fiyat', 'Tarih', 'Kalem']
    data = ['<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>']
    for n in range(2, rows + 2):
        data.append(f'<row r="{n}"><c r="A{n}" t="s"><v>3</v></c><c r="B{n}"><f>6*7</f><v>{n}.5</v></c>'
                    f'<c r="C{n}" s="1"><v>46023</v></c></row>')
    return zip_bytes({
        'xl/workbook.xml': f'<workbook {S} {R}><sheets><sheet name="Satışlar" sheetId="1" r:id="r1"/>'
                           '<sheet name="Notlar" sheetId="2" r:id="r2"/></sheets></workbook>',
        'xl/_rels/workbook.xml.rels': rels(('r1', 'worksheet', 'worksheets/sheet1.xml'), ('r2', 'worksheet', 'worksheets/sheet2.xml')),
        'xl/sharedStrings.xml': f'<sst {S}>' + ''.join(f'<si><t>{t}</t></si>' for t in shared_strings) + '</sst>',
        'xl/styles.xml': f'<styleSheet {S}><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>',
        'xl/worksheets/sheet1.xml': f'<worksheet {S}><sheetData>{"".join(data)}</sheetData></worksheet>',
        'xl/worksheets/sheet2.xml': f'<worksheet {S}><sheetData><row r="1"><c r="B1" t="inlineStr"><is><r><t>inline </t></r><r><t>text</t></r></is></c></row></sheetData></worksheet>',
    })


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.data = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def up(self, name, raw, group='g', **extra):
        return files_api.handle('doc_upload', dict(id=group, name=name, data=b64(raw), **extra), self.data)

    def text(self, doc, group='g'):
        return documents.source_text(self.data, group, doc['id'], 10_000)


class OfficeTests(Case):
    def test_docx(self):
        doc = self.up('plan.docx', make_docx())
        self.assertEqual((doc['kind'], doc['pages'], doc['visual_count']), ('docx', 1, 1))
        self.assertNotIn('limits', doc)
        text = self.text(doc)
        for part in ('## Bütçe planı', 'Toplam gider arttı.[2]', 'Kalem | Tutar', 'Kira | 900', '[2] Kaynak muhasebe.'):
            self.assertIn(part, text)

    def test_pptx_order_notes_and_slide_numbers(self):
        doc = self.up('talk.pptx', make_pptx())
        self.assertEqual((doc['pages'], doc['visual_count']), (2, 1))
        context = documents.context(self.data, 'g', [doc['id']], 'summary')
        self.assertLess(context.index('p. 1]\nFirst in order'), context.index('p. 2]\nSecond in order'))
        self.assertIn('Speaker reminder', context)
        self.assertNotIn('77', context)

    def test_xlsx(self):
        doc = self.up('sales.xlsx', make_xlsx(120))
        self.assertEqual((doc['kind'], doc['pages']), ('xlsx', 2))
        with documents._connect(documents._db_path(self.data, 'g'), create=False) as conn:
            chunks = [r[0] for r in conn.execute('SELECT text FROM chunks ORDER BY seq')]
        sheet = [c for c in chunks if c.startswith('Sheet: Satışlar\n')]
        self.assertGreater(len(sheet), 1)
        self.assertEqual(len(sheet), len(chunks) - 1)
        self.assertTrue(all(len(c) <= documents.CHUNK_SIZE for c in chunks))
        self.assertIn('Ürün: Kalem | Fiyat: 2.5 | Tarih: 2026-01-01', sheet[0])
        self.assertIn('Ürün: Kalem', sheet[-1])
        self.assertEqual(chunks[-1], 'Sheet: Notlar\ninline text')

    def test_hostile_and_unreadable_files(self):
        bomb = '<!DOCTYPE d [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        cases = {
            'doctype': make_docx({'word/document.xml': f'{bomb}<w:document {W}><w:body>&b;</w:body></w:document>'}),
            'utf16': make_docx({'word/document.xml': f'{bomb}<w:document {W}/>'.encode('utf-16')}),
            'ratio': make_docx({'word/media/big.png': b'\0' * (8 * 1024 * 1024)}),
            'garbage': b'PK\x03\x04 nonsense',
            'notzip': b'hello',
            'missing': zip_bytes({'other.xml': '<a/>'}),
            'broken-xml': make_docx({'word/document.xml': '<w:document'}),
            'legacy': office._OLE_MAGIC + b'\0' * 64,
        }
        for label, raw in cases.items():
            with self.subTest(label), self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                self.up(f'{label}.docx', raw)
        with patch.object(office, 'MAX_ENTRIES', 2), self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            self.up('many.docx', make_docx())
        with patch.object(office, 'MAX_TOTAL_BYTES', 100), self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            self.up('large.docx', make_docx())
        with self.assertRaisesRegex(ValueError, '^doc_protected$'):
            self.up('locked.xlsx', office._OLE_MAGIC + 'EncryptedPackage'.encode('utf-16-le'))
        flagged = bytearray(make_docx())
        flagged[flagged.index(b'PK\x01\x02') + 8] |= 1
        with self.assertRaisesRegex(ValueError, '^doc_protected$'):
            self.up('flag.docx', bytes(flagged))
        with self.assertRaisesRegex(ValueError, '^doc_protected$'):
            self.up('secret.pdf', make_text_pdf(['x'], password='pw'))
        for name in ('old.doc', 'old.xls'):
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                self.up(name, office._OLE_MAGIC)
        self.assertEqual(documents.list_docs(self.data, 'g'), [])

    def test_archive_paths_never_reach_the_disk(self):
        self.up('evil.docx', make_docx({'../../escape.txt': 'x', 'word/media/../../../x.png': 'x'}))
        self.assertEqual([p.name for p in self.data.rglob('*escape*')], [])


class LimitTests(Case):
    def test_long_pdf_visuals_are_reported_and_finished(self):
        pages = [{'text': f'Page {i}', 'images': [(make_chart_image(
            240, 160, colors=((i * 11 % 240, i * 23 % 240, 90), (200, i * 37 % 240, 40)), seed=i), 120, 260, 300, 200)]}
            for i in range(1, 25)]
        with patch.object(documents, 'MAX_PDF_SCAN_PAGES', 20):
            doc = self.up('long.pdf', make_rich_pdf(pages))
        self.assertEqual(doc['limits'], dict(pages=24, scanned=20, visuals_found=20, visuals_kept=16))
        original = documents._original_path(self.data, 'g', doc['id'])
        self.assertTrue(original.exists())
        self.assertEqual(documents.list_docs(self.data, 'g')[0]['limits'], doc['limits'])
        with patch.object(documents, 'MORE_VISUALS', 5):
            part = files_api.handle('doc_more', dict(id='g', doc=doc['id']), self.data)
        self.assertEqual(part['limits'], dict(pages=24, scanned=24, visuals_found=24, visuals_kept=21))
        self.assertTrue(original.exists())
        done = files_api.handle('doc_more', dict(id='g', doc=doc['id']), self.data)
        self.assertNotIn('limits', done)
        self.assertEqual(done['visual_count'], 24)
        self.assertFalse(original.exists())
        with documents._connect(documents._db_path(self.data, 'g'), create=False) as conn:
            order = [r[0] for r in conn.execute('SELECT page FROM visuals ORDER BY seq')]
        self.assertEqual(order, list(range(1, 25)))
        self.assertEqual(files_api.handle('doc_more', dict(id='g', doc=doc['id']), self.data), done)

    def test_ocr_beyond_the_first_pass(self):
        raw = make_text_pdf(['Native first page', '', '', ''])
        recognize = lambda _raw, pages: {n: f'recognized page {n}' for n in pages}
        with patch.object(documents, 'MAX_OCR_PAGES', 1), patch.object(documents, '_ocr_pages', recognize):
            doc = self.up('scan.pdf', raw)
            self.assertEqual(doc['limits'], dict(pages=4, scanned=2, visuals_found=0, visuals_kept=0))
            documents.save_digest(self.data, 'g', doc['id'], 'old summary')
            done = documents.more(self.data, 'g', doc['id'])
        self.assertNotIn('limits', done)
        self.assertGreater(done['chars'], doc['chars'])
        self.assertEqual(self.text(done).split('\n'), ['Native first page'] + [f'recognized page {n}' for n in (2, 3, 4)])
        self.assertEqual(documents.digests(self.data, 'g'), {})

    def test_failed_ocr_is_not_reported_as_read(self):
        def broken(*_):
            raise ValueError('ocr_unavailable')
        with patch.object(documents, '_ocr_pages', broken):
            doc = self.up('mixed.pdf', make_text_pdf(['Text page', '']))
            self.assertEqual((doc['limits']['pages'], doc['limits']['scanned']), (2, 1))
            with self.assertRaisesRegex(ValueError, '^ocr_unavailable$'):
                documents.more(self.data, 'g', doc['id'])
        documents.remove(self.data, 'g', doc['id'])
        self.assertEqual(list(self.data.rglob('*.orig')), [])

    def test_office_pictures_over_the_cap(self):
        doc = self.up('many.pptx', make_pptx(20))
        self.assertEqual(doc['limits'], dict(pages=2, scanned=2, visuals_found=20, visuals_kept=16))
        done = documents.more(self.data, 'g', doc['id'])
        self.assertEqual((done['visual_count'], 'limits' in done), (20, False))
        self.assertEqual(list(self.data.rglob('*.orig')), [])

    def test_more_on_a_missing_document(self):
        with self.assertRaisesRegex(ValueError, '^doc_missing$'):
            documents.more(self.data, 'g', 'nope')


class DuplicateTests(Case):
    def check(self, name, raw, group='g'):
        return files_api.handle('doc_check', dict(id=group, name=name, sha256=hashlib.sha256(raw).hexdigest()), self.data)

    def test_duplicate_conflict_replace_and_force(self):
        self.assertEqual(self.check('a.txt', b'one'), {})
        first = self.up('a.txt', b'one')
        self.assertEqual(self.check('other.txt', b'one')['duplicate']['id'], first['id'])
        self.assertEqual(self.check('A.TXT', b'two'), {'conflict': {'id': first['id'], 'name': 'a.txt'}})
        again = self.up('copy.txt', b'one')
        self.assertEqual((again['id'], again['duplicate']), (first['id'], True))
        self.assertEqual(self.up('a.txt', b'two'), {'conflict': {'id': first['id'], 'name': 'a.txt'}})
        both = self.up('a.txt', b'two', force=True)
        self.assertEqual(both['name'], 'a (2).txt')
        with self.assertRaisesRegex(ValueError, '^doc_empty$'):
            self.up('a.txt', b'   ', replace=first['id'])
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            self.up('a.pdf', b'broken', replace=first['id'])
        with patch.object(documents, '_insert_content', side_effect=OSError('disk full')), self.assertRaises(OSError):
            self.up('a.txt', b'three', replace=first['id'])
        self.assertEqual(self.text(first), 'one')
        new = self.up('a.txt', b'three', replace=first['id'])
        self.assertEqual(new['name'], 'a.txt')
        self.assertEqual([d['id'] for d in documents.list_docs(self.data, 'g')], [both['id'], new['id']])

    def test_parallel_uploads_of_the_same_file_store_one(self):
        raw = make_rich_pdf([{'text': 'Chart page', 'images': [(make_chart_image(), 120, 260, 300, 200)]}])
        results = []
        workers = [threading.Thread(target=lambda n=n: results.append(self.up(f'{n}.pdf', raw))) for n in range(6)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        self.assertEqual(len(results), 6)
        self.assertEqual(sum('duplicate' not in r for r in results), 1)
        self.assertEqual(len(documents.list_docs(self.data, 'g')), 1)

    def test_copy_keeps_summary_analyses_and_pictures(self):
        doc = self.up('deck.pptx', make_pptx(18))
        documents.save_digest(self.data, 'g', doc['id'], 'Summary', {'revenue': ['ciro']})
        key = documents.visuals(self.data, 'g', [doc['id']], '')[0]['key']
        documents.save_analysis(self.data, 'g', key, 'A chart.')
        copied = files_api.handle('doc_copy', dict(id='g', doc=doc['id'], to='h'), self.data)
        self.assertNotEqual(copied['id'], doc['id'])
        self.assertEqual(copied['limits'], doc['limits'])
        self.assertEqual(documents.digests(self.data, 'h'), {copied['id']: 'Summary'})
        self.assertEqual(documents.get_analysis(self.data, 'h', key), 'A chart.')
        self.assertEqual(files_api.handle('doc_copy', dict(id='g', doc=doc['id'], to='h'), self.data)['duplicate'], True)
        documents.remove(self.data, 'g', doc['id'])
        self.assertTrue(documents.visuals(self.data, 'h', [copied['id']], ''))
        self.assertNotIn('limits', documents.more(self.data, 'h', copied['id']))
        with self.assertRaisesRegex(ValueError, '^doc_missing$'):
            documents.copy(self.data, 'g', doc['id'], 'h')


OLD_SCHEMA = (
    'CREATE TABLE documents (id TEXT PRIMARY KEY, name TEXT NOT NULL, pages INTEGER NOT NULL, chars INTEGER NOT NULL, created_at INTEGER NOT NULL)',
    'CREATE TABLE chunks (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL, page INTEGER NOT NULL, chunk_index INTEGER NOT NULL, seq INTEGER NOT NULL, text TEXT NOT NULL, FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE)',
    'CREATE TABLE visuals (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL, page INTEGER NOT NULL, seq INTEGER NOT NULL, key TEXT NOT NULL, FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE)',
    'CREATE TABLE visual_analyses (key TEXT PRIMARY KEY, text TEXT NOT NULL, updated_at INTEGER NOT NULL)',
    'CREATE TABLE digests (doc_id TEXT PRIMARY KEY, text TEXT NOT NULL, FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE)',
)


class OldDatabaseTests(Case):
    def setUp(self):
        super().setUp()
        (self.data / 'documents').mkdir()
        with closing(sqlite3.connect(self.data / 'documents' / 'g.sqlite3')) as conn, conn:
            for statement in OLD_SCHEMA:
                conn.execute(statement)
            conn.execute("INSERT INTO documents VALUES ('old', 'notes.txt', 1, 9, 5)")
            conn.execute("INSERT INTO chunks (doc_id, page, chunk_index, seq, text) VALUES ('old', 1, 0, 0, 'old notes')")
            conn.execute("INSERT INTO digests VALUES ('old', 'old summary')")

    def test_reads_and_writes(self):
        self.assertEqual(documents.list_docs(self.data, 'g'),
                         [dict(id='old', name='notes.txt', pages=1, chars=9, kind='text', created_at=5)])
        self.assertEqual(documents.digests(self.data, 'g'), {'old': 'old summary'})
        self.assertIn('old notes', documents.context(self.data, 'g', ['old'], 'notes'))
        self.assertEqual(documents.upload(self.data, 'g', 'notes.txt', b64(b'old notes'))['conflict']['id'], 'old')
        documents.save_digest(self.data, 'g', 'old', 'new summary', {'note': ['memo']})
        self.assertIn('old notes', documents.context(self.data, 'g', ['old'], 'memo', relevant_only=True))
        copied = documents.copy(self.data, 'g', 'old', 'h')
        self.assertEqual(copied['name'], 'notes.txt')
        added = self.up('more.txt', b'something else')
        self.assertEqual(len(documents.list_docs(self.data, 'g')), 2)
        documents.remove(self.data, 'g', added['id'])
        documents.remove(self.data, 'g', 'old')
        self.assertEqual(documents.list_docs(self.data, 'g'), [])


class SearchTests(Case):
    def test_split_digest(self):
        summary, aliases = shared.split_digest(
            'The summary.\nSecond line.\nKEYWORDS: revenue=ciro, gelir; rent = kira; broken; =x; empty=')
        self.assertEqual(summary, 'The summary.\nSecond line.')
        self.assertEqual(aliases, {'revenue': ['ciro', 'gelir'], 'rent': ['kira']})
        self.assertEqual(shared.split_digest('Only summary'), ('Only summary', {}))
        for raw in ('S.\n**KEYWORDS:**', 'S.\nKEYWORDS: nothing here', 'S. KEYWORDS: a', 'S.\n**Keywords**\n- a, b',
                    'S.\nAnahtar kelimeler:\n', 'S.\nKEYWORDS: x\nKEYWORDS: y'):
            with self.subTest(raw):
                self.assertEqual(shared.split_digest(raw), ('S.', {}))
        self.assertEqual(shared.split_digest('S.\n**KEYWORDS:** a=b\n'), ('S.', {'a': ['b']}))
        self.assertEqual(shared.split_digest(None), ('', {}))
        for language in ('tr', 'en'):
            self.assertIn('KEYWORDS:', shared.digest_prompt('f', 'text', language))

    def test_aliases_find_other_words_but_weigh_less(self):
        doc = self.up('r.txt', ('Yillik ciro artti.\f' + 'Personel sayisi sabit.\f' + 'Revenue is discussed here.').encode())
        query = 'revenue ne oldu'
        self.assertNotIn('ciro', documents.context(self.data, 'g', [doc['id']], query, relevant_only=True))
        documents.save_digest(self.data, 'g', doc['id'], 'Özet', {'ciro': ['revenue', 'gelir']})
        found = documents.context(self.data, 'g', [doc['id']], query, relevant_only=True)
        self.assertIn('ciro artti', found)
        self.assertNotIn('Personel', found)
        chunks = [dict(text=t, page=n, doc_order=0, seq=n) for n, t in enumerate(('ciro', 'revenue', 'other'), 1)]
        self.assertEqual([c['text'] for _, c in documents._score_chunks(chunks, ['revenue'], set(), ['ciro'])],
                         ['revenue', 'ciro'])
        documents.save_digest(self.data, 'g', doc['id'], 'edited')
        self.assertIn('ciro', documents.context(self.data, 'g', [doc['id']], 'gelir', relevant_only=True))

    def test_forgotten_and_recreated_summary(self):
        doc = self.up('r.txt', b'ciro')
        documents.save_digest(self.data, 'g', doc['id'], 'x', {'ciro': ['revenue']})
        documents.save_digest(self.data, 'g', doc['id'], '')
        self.assertEqual(documents.digests(self.data, 'g'), {doc['id']: ''})
        self.assertEqual(documents.context(self.data, 'g', [doc['id']], 'revenue', relevant_only=True), '')
        self.assertIn('ciro', documents.context(self.data, 'g', [doc['id']], 'ciro'))
        self.assertEqual(shared.files_block([doc], documents.digests(self.data, 'g'), 'en').count('- r.txt'), 1)
        documents.save_digest(self.data, 'g', doc['id'], None)
        self.assertEqual(documents.digests(self.data, 'g'), {})


class Site(BaseHTTPRequestHandler):
    pages: dict = {}
    seen: list = []

    def do_GET(self):
        type(self).seen.append(dict(self.headers))
        status, headers, body = self.pages.get(self.path, (404, {}, b''))
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def html(body: str, title: str = 'Test page') -> tuple:
    page = (f'<html><head><meta charset="utf-8"><title>{title}</title><style>.x{{}}</style></head><body>'
            f'<nav>Menu junk</nav>{body}<script>var secret=1</script></body></html>')
    return 200, {'Content-Type': 'text/html'}, page.encode()


class LinkTests(Case):
    def setUp(self):
        super().setUp()
        Site.pages = {
            '/a': html('<article><h1>Başlık</h1><p>Güneş panelleri ucuzladı.</p></article>', 'Enerji / haber'),
            '/plain': (200, {'Content-Type': 'text/plain; charset=utf-8'}, b'Just a note.'),
            '/pdf': (200, {'Content-Type': 'application/pdf'}, make_text_pdf(['A linked report page'])),
            '/go': (302, {'Location': '/a'}, b''),
            '/loop': (302, {'Location': '/loop'}, b''),
            '/private': (302, {'Location': 'http://10.0.0.1/x'}, b''),
            '/file': (302, {'Location': 'file:///etc/passwd'}, b''),
            '/empty': html(''),
            '/image': (200, {'Content-Type': 'image/png'}, b'\x89PNG'),
            '/gzip': (200, {'Content-Type': 'text/plain', 'Content-Encoding': 'gzip'}, gzip.compress(b'zipped words')),
            '/zipbomb': (200, {'Content-Type': 'text/plain', 'Content-Encoding': 'gzip'}, gzip.compress(b'a' * 6_000_000)),
        }
        Site.seen = []
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        real = links._is_public
        self.patches = [patch.object(links, '_is_public', lambda a: a == '127.0.0.1' or real(a)),
                        patch.object(links, '_port_allowed', lambda scheme, port: True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def add(self, path, group='g'):
        return files_api.handle('doc_link', dict(id=group, url=self.base + path), self.data)

    def test_html_refresh_and_copy(self):
        doc = self.add('/a#part')
        self.assertEqual((doc['name'], doc['kind'], doc['url']), ('Enerji - haber', 'link', self.base + '/a'))
        text = self.text(doc)
        self.assertIn('Güneş panelleri ucuzladı.', text)
        for junk in ('Menu junk', 'secret', '.x{'):
            self.assertNotIn(junk, text)
        self.assertEqual(self.add('/a')['duplicate'], True)
        documents.save_digest(self.data, 'g', doc['id'], 'summary')
        Site.pages['/a'] = html('<p>Fiyatlar yeniden arttı.</p>')
        fresh = self.add('/a')
        self.assertEqual((fresh['id'], fresh['name'], 'duplicate' in fresh), (doc['id'], 'Enerji - haber', False))
        self.assertIn('yeniden arttı', self.text(fresh))
        self.assertEqual(documents.digests(self.data, 'g'), {})
        self.assertEqual(len(documents.list_docs(self.data, 'g')), 1)
        self.assertEqual(documents.copy(self.data, 'g', doc['id'], 'h')['url'], doc['url'])
        for headers in Site.seen:
            self.assertEqual(headers['User-Agent'], links.USER_AGENT)
            self.assertFalse({'Cookie', 'Authorization', 'Referer'} & set(headers))

    def test_other_types_and_redirects(self):
        self.assertIn('Just a note.', self.text(self.add('/plain')))
        self.assertIn('A linked report page', self.text(self.add('/pdf')))
        self.assertIn('zipped words', self.text(self.add('/gzip')))
        self.assertEqual(self.add('/go')['url'], self.base + '/go')

    def test_failures(self):
        for path, code in (('/loop', 'link_failed'), ('/private', 'link_private'), ('/file', 'link_failed'),
                           ('/nothing', 'link_failed'), ('/empty', 'link_empty'), ('/image', 'link_empty'),
                           ('/zipbomb', 'link_failed')):
            with self.subTest(path), self.assertRaisesRegex(ValueError, f'^{code}$'):
                self.add(path)
        self.assertEqual(documents.list_docs(self.data, 'g'), [])

    def test_connects_to_the_checked_address_only(self):
        answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', self.server.server_port))]
        real = socket.create_connection
        connected = []

        def record(address, *args, **kwargs):
            connected.append(address[0])
            return real(address, *args, **kwargs)

        with patch.object(links.socket, 'getaddrinfo', return_value=answers) as resolve, \
                patch.object(links.socket, 'create_connection', record):
            links.fetch(f'http://rebind.example:{self.server.server_port}/plain')
        # The name is looked up once; after that only the checked address is used.
        self.assertEqual([c.args[0] for c in resolve.call_args_list], ['rebind.example', '127.0.0.1'])
        self.assertEqual(connected, ['127.0.0.1'])
        self.assertTrue(Site.seen[-1]['Host'].startswith('rebind.example'))


PROSE = 'The invented harbour town keeps a ledger of tides, and the ledger is read aloud each spring. ' * 4


def read(body: str) -> str:
    return links.read_html(f'<html><head><title>T</title></head><body>{body}</body></html>'.encode())[1]


def menu(label: str, count: int = 12) -> str:
    return '<ul>' + ''.join(f'<li><a href="#{i}">{label} {i}</a></li>' for i in range(count)) + '</ul>'


class ReadingTests(unittest.TestCase):
    def test_main_content_wins_over_furniture(self):
        text = read(
            f'<header>{menu("Top")}</header><main><header><h1>Harbour</h1><div>{menu("Language")}</div></header>'
            f'<nav>{menu("Contents")}</nav><div class="toc">{menu("Section")}</div><div role="navigation">Jump around</div>'
            '<p hidden>Secret one</p><p aria-hidden="true">Secret two</p><div style="display: none">Secret three</div>'
            f'<button>Toggle</button><form><label>Search</label><input></form><aside>Advert</aside>'
            f'<h2>Tides<span class="mw-editsection">[<a href="#">edit</a>]</span></h2><p>{PROSE}</p><br><br><br>'
            f'<ul><li>A list item with a full sentence of prose about <a href="#">boats</a>.</li></ul>'
            '<table><tr><th>Month</th><th>Height</th></tr><tr><td>May</td><td>3 m</td></tr></table>'
            '<pre>def tide():\n    return 3</pre></main><footer>Imprint</footer>')
        for part in ('Harbour', 'Tides', 'invented harbour', 'full sentence of prose about boats', 'Month | Height',
                     'May | 3 m', 'def tide():\n    return 3'):
            self.assertIn(part, text)
        for junk in ('Top 1', 'Language', 'Contents', 'Section 1', 'Jump', 'Secret', 'Toggle', 'Search', 'Advert',
                     'edit', 'Imprint', '\n\n\n'):
            self.assertNotIn(junk, text)

    def test_page_without_main_or_article(self):
        text = read(f'<div class="bar">{menu("Menu")}</div><div id="c"><h1>Ledger</h1><p>{PROSE}</p></div>'
                    f'<div>{menu("Related")}</div>')
        self.assertTrue(text.startswith('Ledger'))
        self.assertNotIn('Menu 1', text)
        self.assertNotIn('Related', text)

    def test_malformed_and_void_tags_do_not_swallow_the_page(self):
        for opening in ('<nav>Menu', '<div hidden>', '<aside><img src=x><br><input>', '<button>Go', '<footer>',
                        '<div aria-hidden="true"><p>one<p>two', '</nav></div></main>', '<main><span>'):
            with self.subTest(opening):
                self.assertIn('invented harbour', read(f'{opening}<h1>Ledger</h1><p>{PROSE}'))
        self.assertIn('invented harbour', read('<div>' * 3000 + PROSE + '</p></span>' * 100))

    def test_falls_back_to_everything_when_filtering_leaves_too_little(self):
        self.assertIn('invented harbour', read(f'<nav><p>{PROSE * 3}</p></nav>'))
        self.assertIn('invented harbour', read(f'<form><p>{PROSE * 2}</p></form>'))


class AddressTests(unittest.TestCase):
    def test_public_addresses(self):
        for address in ('127.0.0.1', '10.1.2.3', '172.16.0.1', '192.168.1.1', '169.254.169.254', '0.0.0.0',
                        '100.64.0.1', '224.0.0.1', '240.0.0.1', '255.255.255.255', '::1', '::', 'fe80::1%3',
                        'fc00::1', 'ff02::1', '::ffff:8.8.8.8', '::ffff:127.0.0.1', '::127.0.0.1',
                        '2002:7f00:1::', '64:ff9b::7f00:1', 'not-an-ip'):
            with self.subTest(address):
                self.assertFalse(links._is_public(address))
        for address in ('8.8.8.8', '93.184.216.34', '2606:4700:4700::1111'):
            self.assertTrue(links._is_public(address))

    def test_address_checks(self):
        for url in ('ftp://example.com/', 'file:///c:/x', 'javascript:alert(1)', 'http://user:pw@example.com/',
                    'http://user@example.com/', 'http://example.com:8080/', 'https://example.com:80/', 'http://',
                    'example.com', 'http://exa mple.com/', 'http://a.com\\@b.com/', 'http://example.com/\r\nX: 1', '', None):
            with self.subTest(url), self.assertRaisesRegex(ValueError, '^link_invalid$'):
                links.fetch(url)
        self.assertEqual(links.normalize('HTTPS://Örnek.COM:443/a b'.replace(' ', '%20')),
                         'https://xn--rnek-4qa.com/a%20b')
        for url in ('http://127.0.0.1/', 'http://[::1]/', 'http://localhost/', 'http://2130706433/'):
            with self.subTest(url), self.assertRaisesRegex(ValueError, '^link_(private|failed)$'):
                links.fetch(url)
        mixed = [(2, 1, 6, '', ('8.8.8.8', 0)), (2, 1, 6, '', ('10.0.0.1', 0))]
        with patch.object(links.socket, 'getaddrinfo', return_value=mixed), \
                self.assertRaisesRegex(ValueError, '^link_private$'):
            links.fetch('http://example.com/')


if __name__ == '__main__':
    unittest.main()
