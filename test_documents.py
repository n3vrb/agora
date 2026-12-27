"""Local unit tests for backend.documents."""
from __future__ import annotations

import base64
from contextlib import closing
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import pypdf
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend import documents


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode('ascii')


def make_text_pdf(pages: list[str], *, password: str | None = None) -> bytes:
    """Create a minimal valid multi-page PDF with real extractable text using pypdf."""
    writer = pypdf.PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        if text:
            font = DictionaryObject({
                NameObject('/Type'): NameObject('/Font'),
                NameObject('/Subtype'): NameObject('/Type1'),
                NameObject('/BaseFont'): NameObject('/Helvetica'),
                NameObject('/Encoding'): NameObject('/WinAnsiEncoding'),
            })
            font_ref = writer._add_object(font)
            page[NameObject('/Resources')] = DictionaryObject({
                NameObject('/Font'): DictionaryObject({NameObject('/F1'): font_ref}),
            })
            lines = text.split('\n')
            ops = ['BT', '/F1 11 Tf', '50 750 Td', '14 TL']
            for idx, line in enumerate(lines):
                escaped = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
                if idx == 0:
                    ops.append(f'({escaped}) Tj')
                else:
                    ops.append(f'T* ({escaped}) Tj')
            ops.append('ET')
            stream = DecodedStreamObject()
            stream.set_data('\n'.join(ops).encode('cp1252'))
            page[NameObject('/Contents')] = writer._add_object(stream)
    if password is not None:
        writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_scanned_pdf(page_count: int = 2) -> bytes:
    """Create a valid PDF whose pages contain only blank/image-like content and no text."""
    writer = pypdf.PdfWriter()
    for _ in range(page_count):
        page = writer.add_blank_page(width=612, height=792)
        stream = DecodedStreamObject()
        stream.set_data(b'q 100 0 0 100 50 50 cm 0 0 1 1 re f Q')
        page[NameObject('/Contents')] = writer._add_object(stream)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class DocumentsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_upload_list_remove_formats_and_schema(self):
        pdf_bytes = make_text_pdf([
            'Executive summary of quarterly revenue growth.',
            'Appendix with latency benchmarks and caching results.',
        ])
        txt_bytes = 'Plain text notes about architecture decisions.'.encode('utf-8')
        md_bytes = '# Roadmap\n\n## Phase 1\nShip local storage and indexing.'.encode('utf-8')
        csv_bytes = 'City,Revenue,Year\nIstanbul,1200,2026\nAnkara,950,2026\n'.encode('utf-8')

        d_pdf = documents.upload(self.data_dir, 'group-1', 'report.pdf', b64(pdf_bytes))
        d_txt = documents.upload(self.data_dir, 'group-1', 'notes.txt', f'data:text/plain;base64,{b64(txt_bytes)}')
        d_md = documents.upload(self.data_dir, 'group-1', 'plan.md', b64(md_bytes))
        d_csv = documents.upload(self.data_dir, 'group-1', 'sales.csv', b64(csv_bytes))

        for doc in (d_pdf, d_txt, d_md, d_csv):
            self.assertEqual(set(doc.keys()), {'id', 'name', 'pages', 'chars', 'kind', 'created_at'})
            self.assertIsInstance(doc['id'], str)
            self.assertGreater(doc['chars'], 0)

        self.assertEqual(d_pdf['pages'], 2)
        self.assertEqual(d_txt['pages'], 1)
        self.assertEqual(d_md['pages'], 1)
        self.assertEqual(d_csv['pages'], 1)

        listed = documents.list_docs(self.data_dir, 'group-1')
        self.assertEqual(listed, [d_pdf, d_txt, d_md, d_csv])

        # Remove one document and verify both documents and chunks rows are deleted
        documents.remove(self.data_dir, 'group-1', d_txt['id'])
        self.assertEqual(documents.list_docs(self.data_dir, 'group-1'), [d_pdf, d_md, d_csv])

        db_file = self.data_dir / 'documents' / 'group-1.sqlite3'
        self.assertTrue(db_file.exists())
        with closing(sqlite3.connect(db_file)) as conn:
            remaining = conn.execute('SELECT count(*) FROM chunks WHERE doc_id = ?', (d_txt['id'],)).fetchone()[0]
        self.assertEqual(remaining, 0)

        # Idempotent remove for unknown id or non-existent group
        self.assertIsNone(documents.remove(self.data_dir, 'group-1', 'nonexistent'))
        self.assertIsNone(documents.remove(self.data_dir, 'empty-group', 'nonexistent'))
        self.assertFalse((self.data_dir / 'documents' / 'empty-group.sqlite3').exists())

    def test_per_group_separate_sqlite_and_isolation(self):
        doc_a = documents.upload(self.data_dir, 'alpha', 'a.txt', b64(b'Alpha secret architecture notes'))
        doc_b = documents.upload(self.data_dir, 'beta', 'b.txt', b64(b'Beta public design document'))

        db_a = self.data_dir / 'documents' / 'alpha.sqlite3'
        db_b = self.data_dir / 'documents' / 'beta.sqlite3'
        self.assertTrue(db_a.exists())
        self.assertTrue(db_b.exists())
        self.assertNotEqual(db_a, db_b)

        self.assertEqual([d['id'] for d in documents.list_docs(self.data_dir, 'alpha')], [doc_a['id']])
        self.assertEqual([d['id'] for d in documents.list_docs(self.data_dir, 'beta')], [doc_b['id']])
        self.assertEqual(documents.list_docs(self.data_dir, 'gamma'), [])
        self.assertFalse((self.data_dir / 'documents' / 'gamma.sqlite3').exists())

        # Cross-group context and remove must not see or modify another group's docs
        self.assertEqual(documents.context(self.data_dir, 'beta', [doc_a['id']], 'secret'), '')
        documents.remove(self.data_dir, 'beta', doc_a['id'])
        self.assertEqual(len(documents.list_docs(self.data_dir, 'alpha')), 1)

    def test_pdf_extracted_once_and_cached_in_sqlite(self):
        pdf_bytes = make_text_pdf([
            'First page describes solar battery chemistry and degradation.',
            'Second page discusses thermal management in winter climates.',
        ])
        doc = documents.upload(self.data_dir, 'g1', 'battery.pdf', b64(pdf_bytes))

        # Retrieval must read persisted SQLite chunks without invoking pypdf again
        with patch.object(pypdf, 'PdfReader', side_effect=AssertionError('pypdf must not run on context')):
            ctx = documents.context(self.data_dir, 'g1', [doc['id']], 'thermal management winter')
        self.assertIn('[battery.pdf | p. 2]', ctx)
        self.assertIn('thermal management', ctx)

    def test_input_size_limit_50mb(self):
        # 50 MB + 1 byte must be rejected with ValueError('doc_invalid')
        too_big = b'a' * (documents.MAX_FILE_BYTES + 1)
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'big.txt', b64(too_big))

        # Oversized raw base64 string rejected before decode
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'huge.txt', 'A' * (documents.MAX_BASE64_CHARS + 4))

        # Exactly 50 MB boundary (using compact valid base64 of exact MAX_FILE_BYTES)
        exact_50mb = b'x' * documents.MAX_FILE_BYTES
        raw_decoded = documents._decode_base64(b64(exact_50mb))
        self.assertEqual(len(raw_decoded), documents.MAX_FILE_BYTES)

    def test_malformed_files_and_scanned_pdf_errors(self):
        # Empty / whitespace / scanned PDF -> ValueError('doc_empty')
        with self.assertRaisesRegex(ValueError, '^doc_empty$'):
            documents.upload(self.data_dir, 'g1', 'empty.txt', '')
        with self.assertRaisesRegex(ValueError, '^doc_empty$'):
            documents.upload(self.data_dir, 'g1', 'blank.txt', b64(b'   \n\t  '))
        with self.assertRaisesRegex(ValueError, '^doc_empty$'):
            documents.upload(self.data_dir, 'g1', 'empty.csv', b64(b',,,\n,,,\n'))
        with self.assertRaisesRegex(ValueError, '^doc_empty$'):
            documents.upload(self.data_dir, 'g1', 'scanned.pdf', b64(make_scanned_pdf(3)))

        # Malformed / unsupported -> ValueError('doc_invalid')
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'bad.txt', '!!!not-base64!!!')
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'bad.txt', 'data:text/plain,notbase64')
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'image.png', b64(b'hello world'))
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'noext', b64(b'hello world'))
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'corrupt.pdf', b64(b'%PDF-1.7\ncorrupted truncated payload'))
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'fake.pdf', b64(b'Not actually a PDF file'))
        with self.assertRaisesRegex(ValueError, '^doc_protected$'):
            encrypted_pdf = make_text_pdf(['Secret page'], password='secret-password')
            documents.upload(self.data_dir, 'g1', 'locked.pdf', b64(encrypted_pdf))
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'binary.txt', b64(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'))
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'g1', 'badutf8.md', b64(b'\xff\xff\xfe\xfd'))

    def test_safe_paths(self):
        payload = b64(b'Safe document contents for path validation.')
        unsafe_groups = [
            '', ' ', '.', '..', '../outside', '..\\outside', 'a/b', 'a\\b',
            'group:1', 'group*1', 'CON', 'nul', 'com1', 'bad\x00id', 'has space',
        ]
        for bad_group in unsafe_groups:
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                documents.upload(self.data_dir, bad_group, 'ok.txt', payload)
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                documents.list_docs(self.data_dir, bad_group)
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                documents.remove(self.data_dir, bad_group, 'doc1')
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                documents.context(self.data_dir, bad_group, ['doc1'], 'query')

        # Path components in filename are stripped to safe basename; null bytes rejected
        doc = documents.upload(self.data_dir, 'safe-group', '../../secret/C:\\fakepath\\rapor.txt', payload)
        self.assertEqual(doc['name'], 'rapor.txt')
        self.assertNotIn('/', doc['name'])
        self.assertNotIn('\\', doc['name'])
        self.assertNotIn('..', doc['name'])

        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'safe-group', 'evil\x00.txt', payload)

    def test_turkish_and_english_retrieval_with_page_numbers(self):
        # Turkish TXT with dotted/dotless I, diacritics, agglutination, and form-feed pages
        tr_text = (
            'Sayfa bir: İstanbul ofisinin yıllık çalışma takvimi ve genel tanıtım bilgileri.\n\f'
            'Sayfa iki: Şirketlerin 2026 bütçesinin yüzde otuzu araştırma maliyetlerine ayrıldı. '
            'Öğrenciler ve mühendisler için burs programı başlatıldı.\n\f'
            'Sayfa üç: Dağıtık önbellek mimarisi sayesinde gecikme süresi yarıya indi.'
        )
        tr_doc = documents.upload(self.data_dir, 'tr-group', 'strateji.txt', b64(tr_text.encode('utf-8')))
        self.assertEqual(tr_doc['pages'], 3)

        # ASCII-folded Turkish query + suffix variation ("butce maliyet" -> "bütçesinin ... maliyetlerine")
        ctx_tr = documents.context(self.data_dir, 'tr-group', [tr_doc['id']], 'butce maliyet sirket nedir?')
        self.assertIn('[strateji.txt | p. 2]', ctx_tr)
        self.assertIn('bütçesinin', ctx_tr)

        # Turkish dotted/dotless I ("ISTANBUL" -> "İstanbul")
        ctx_ist = documents.context(self.data_dir, 'tr-group', [tr_doc['id']], 'ISTANBUL takvimi')
        self.assertIn('[strateji.txt | p. 1]', ctx_ist)
        self.assertIn('İstanbul', ctx_ist)

        # Explicit page reference in Turkish
        ctx_page = documents.context(self.data_dir, 'tr-group', [tr_doc['id']], 'sayfa 3 ne anlatıyor?')
        self.assertIn('[strateji.txt | p. 3]', ctx_page)
        self.assertIn('önbellek', ctx_page)

        # Windows-1254 encoded Turkish CSV with semicolons
        csv_cp1254 = 'Şehir;Kategori;Gelir\nİstanbul;Yazılım;48000\nİzmir;Lojistik;31000\n'.encode('cp1254')
        csv_doc = documents.upload(self.data_dir, 'tr-group', 'gelirler.csv', b64(csv_cp1254))
        ctx_csv = documents.context(self.data_dir, 'tr-group', [csv_doc['id']], 'izmir lojistik gelir')
        self.assertIn('[gelirler.csv | p. 1]', ctx_csv)
        self.assertIn('İzmir', ctx_csv)
        self.assertIn('31000', ctx_csv)

        # Multi-page English PDF retrieval with exact page number
        en_pdf = make_text_pdf([
            'Introduction to distributed consensus protocols and fault tolerance.',
            'Security audit findings: token rotation and zero-trust certificate pinning.',
            'Pricing tiers and enterprise licensing revenue projections for 2027.',
            'Benchmarks comparing serialization throughput across workloads.',
        ])
        en_doc = documents.upload(self.data_dir, 'en-group', 'handbook.pdf', b64(en_pdf))
        ctx_en = documents.context(self.data_dir, 'en-group', [en_doc['id']], 'certificate pinning security audit')
        self.assertIn('[handbook.pdf | p. 2]', ctx_en)
        self.assertIn('certificate pinning', ctx_en)

        # English explicit page lookup
        ctx_en_p4 = documents.context(self.data_dir, 'en-group', [en_doc['id']], 'What is on page 4?')
        self.assertIn('[handbook.pdf | p. 4]', ctx_en_p4)
        self.assertIn('serialization throughput', ctx_en_p4)

    def test_distributed_samples_on_summaries(self):
        pages = [
            f'Page {i} topic marker_p{i}: ' + (f'Detailed analysis segment {i} covering milestone {i}. ' * 12)
            for i in range(1, 13)
        ]
        doc = documents.upload(self.data_dir, 'sum-group', 'manual.pdf', b64(make_text_pdf(pages)))
        self.assertEqual(doc['pages'], 12)

        for summary_query in ('Bu belgeyi özetle', 'Dokümanın genel bakışını ver', 'Summarize this document', 'TL;DR', ''):
            ctx = documents.context(self.data_dir, 'sum-group', [doc['id']], summary_query)
            self.assertLessEqual(len(ctx), documents.MAX_CONTEXT_CHARS)
            # Distributed across start, middle, and end pages
            self.assertIn('[manual.pdf | p. 1]', ctx, msg=f'Missing start page for query={summary_query!r}')
            self.assertIn('[manual.pdf | p. 12]', ctx, msg=f'Missing end page for query={summary_query!r}')
            middle_hit = any(f'[manual.pdf | p. {p}]' in ctx for p in range(4, 10))
            self.assertTrue(middle_hit, msg=f'Missing middle page for query={summary_query!r}')

        # Topic-specific summary should focus on the matching page instead of blind sampling
        targeted_pages = [
            f'Section {i}: general operational background and routine updates.' for i in range(1, 11)
        ]
        targeted_pages[6] = 'Section 7: cryptographic key escrow and hardware security modules.'
        tdoc = documents.upload(self.data_dir, 'sum-group', 'spec.pdf', b64(make_text_pdf(targeted_pages)))
        targeted_ctx = documents.context(self.data_dir, 'sum-group', [tdoc['id']], 'Summarize cryptographic escrow')
        self.assertIn('[spec.pdf | p. 7]', targeted_ctx)
        self.assertIn('cryptographic key escrow', targeted_ctx)

        # Long single-page TXT also gets distributed samples from beginning, middle, and end
        long_paragraphs = [
            f'Paragraph {i:02d} unique_marker_{i:02d}: ' + ('Long form narrative sentence for chunking. ' * 10)
            for i in range(1, 21)
        ]
        long_doc = documents.upload(self.data_dir, 'sum-group', 'essay.txt', b64('\n\n'.join(long_paragraphs).encode('utf-8')))
        long_ctx = documents.context(self.data_dir, 'sum-group', [long_doc['id']], 'kısaca özetler misin?')
        self.assertLessEqual(len(long_ctx), documents.MAX_CONTEXT_CHARS)
        self.assertIn('unique_marker_01', long_ctx)
        self.assertIn('unique_marker_20', long_ctx)

    def test_context_limit_4200_across_multiple_selected_docs(self):
        doc_ids = []
        for idx in range(5):
            pages = [
                f'Document {idx} page {p} keyword_shared: ' + (f'Substantive paragraph about architecture and metrics {idx}-{p}. ' * 16)
                for p in range(1, 8)
            ]
            doc = documents.upload(self.data_dir, 'multi', f'doc_{idx}.pdf', b64(make_text_pdf(pages)))
            doc_ids.append(doc['id'])

        # Query matching all 5 large documents must stay <= 4200 chars and represent multiple docs
        ctx_query = documents.context(self.data_dir, 'multi', doc_ids, 'keyword_shared architecture metrics')
        self.assertGreater(len(ctx_query), 0)
        self.assertLessEqual(len(ctx_query), 4200)
        represented = sum(1 for idx in range(5) if f'[doc_{idx}.pdf | p.' in ctx_query)
        self.assertGreaterEqual(represented, 3)

        # Summary across all 5 large documents must stay <= 4200 chars and cover all 5 docs
        ctx_sum = documents.context(self.data_dir, 'multi', doc_ids, 'Give an overview')
        self.assertGreater(len(ctx_sum), 0)
        self.assertLessEqual(len(ctx_sum), 4200)
        for idx in range(5):
            self.assertIn(f'[doc_{idx}.pdf | p.', ctx_sum)

        # Edge cases: empty ids, unknown ids, duplicate ids
        self.assertEqual(documents.context(self.data_dir, 'multi', [], 'architecture'), '')
        self.assertEqual(documents.context(self.data_dir, 'multi', ['missing-id'], 'architecture'), '')
        dedup_ctx = documents.context(self.data_dir, 'multi', [doc_ids[0], doc_ids[0], 'missing'], 'overview')
        self.assertIn('[doc_0.pdf | p.', dedup_ctx)
        self.assertLessEqual(len(dedup_ctx), 4200)


if __name__ == '__main__':
    unittest.main()
