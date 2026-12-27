"""Unit tests for image uploads, mixed PDF visual extraction, visual retrieval, and analysis cache."""
from __future__ import annotations

import base64
from contextlib import closing
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, PngImagePlugin
import pypdf
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)
import pypdfium2 as pdfium

from backend import documents
from test_documents import make_scanned_pdf, make_text_pdf


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode('ascii')


def make_chart_image(
    width: int = 360,
    height: int = 240,
    colors: tuple[tuple[int, int, int], ...] = ((30, 100, 200), (210, 80, 50), (40, 165, 95)),
    seed: int = 0,
) -> Image.Image:
    """Create a distinct synthetic bar-chart PIL image."""
    img = Image.new('RGB', (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    margin_x = max(20, width // 10)
    base_y = height - max(20, height // 8)
    top_y = max(16, height // 10)
    draw.line([(margin_x, base_y), (width - margin_x, base_y)], fill=(20, 20, 20), width=2)
    draw.line([(margin_x, base_y), (margin_x, top_y)], fill=(20, 20, 20), width=2)
    n = len(colors)
    slot = (width - 2 * margin_x - 20) // max(1, n)
    for idx, color in enumerate(colors):
        x0 = margin_x + 12 + idx * slot
        x1 = x0 + max(14, slot - 16)
        bar_h = int((base_y - top_y) * (0.3 + 0.17 * ((idx + seed) % 4)))
        draw.rectangle([x0, base_y - bar_h, x1, base_y - 2], fill=color)
    return img


def pil_bytes(img: Image.Image, fmt: str = 'PNG', **kwargs) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def _add_jpeg_xobject(writer: pypdf.PdfWriter, img: Image.Image) -> tuple:
    jpg = pil_bytes(img.convert('RGB'), 'JPEG', quality=90)
    stream = DecodedStreamObject()
    stream._data = jpg
    stream[NameObject('/Type')] = NameObject('/XObject')
    stream[NameObject('/Subtype')] = NameObject('/Image')
    stream[NameObject('/Width')] = NumberObject(img.width)
    stream[NameObject('/Height')] = NumberObject(img.height)
    stream[NameObject('/ColorSpace')] = NameObject('/DeviceRGB')
    stream[NameObject('/BitsPerComponent')] = NumberObject(8)
    stream[NameObject('/Filter')] = NameObject('/DCTDecode')
    return writer._add_object(stream)


def make_rich_pdf(page_specs: list[dict]) -> bytes:
    """Build a multi-page PDF with optional text, embedded JPEG images, and raw vector ops.

    Each spec dict may contain:
      - text: str
      - images: list[tuple[Image.Image, float, float, float, float]]  # (img, x, y, w, h)
      - ops: str  # raw PDF drawing operators
    """
    writer = pypdf.PdfWriter()
    font = DictionaryObject({
        NameObject('/Type'): NameObject('/Font'),
        NameObject('/Subtype'): NameObject('/Type1'),
        NameObject('/BaseFont'): NameObject('/Helvetica'),
        NameObject('/Encoding'): NameObject('/WinAnsiEncoding'),
    })
    font_ref = writer._add_object(font)

    for spec in page_specs:
        page = writer.add_blank_page(width=612, height=792)
        resources = DictionaryObject()
        cmd_parts: list[str] = []

        text = spec.get('text', '')
        if text:
            resources[NameObject('/Font')] = DictionaryObject({NameObject('/F1'): font_ref})
            lines = text.split('\n')
            cmd_parts.extend(['BT', '/F1 11 Tf', '50 750 Td', '14 TL'])
            for idx, line in enumerate(lines):
                escaped = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
                cmd_parts.append(f'({escaped}) Tj' if idx == 0 else f'T* ({escaped}) Tj')
            cmd_parts.append('ET')

        images = spec.get('images', [])
        if images:
            xobjs = DictionaryObject()
            for idx, (img, x, y, w, h) in enumerate(images, start=1):
                name = NameObject(f'/Im{idx}')
                xobjs[name] = _add_jpeg_xobject(writer, img)
                cmd_parts.append(f'q {w} 0 0 {h} {x} {y} cm /Im{idx} Do Q')
            resources[NameObject('/XObject')] = xobjs

        extra_ops = spec.get('ops', '')
        if extra_ops:
            cmd_parts.append(extra_ops)

        if resources:
            page[NameObject('/Resources')] = resources
        if cmd_parts:
            stream = DecodedStreamObject()
            stream.set_data('\n'.join(cmd_parts).encode('cp1252'))
            page[NameObject('/Contents')] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


VECTOR_BAR_OPS = (
    '0 0 0 RG 1 w 80 300 m 500 300 l S 80 300 m 80 600 l S '
    '0.2 0.4 0.8 rg 120 300 40 120 re f 200 300 40 200 re f '
    '280 300 40 160 re f 360 300 40 240 re f'
)

VECTOR_LINE_OPS = (
    '0 0 0 RG 1 w 80 300 m 500 300 l S 80 300 m 80 600 l S '
    '0.8 0.1 0.1 RG 2 w 100 320 m 180 410 l 260 380 l 340 490 l 420 550 l S'
)


class VisualDocsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_image_uploads_jpg_jpeg_png_webp_and_sanitization(self):
        # Large RGBA PNG with PNG text metadata -> resized, flattened to RGB JPEG, metadata stripped
        big_rgba = Image.new('RGBA', (2200, 1400), (255, 255, 255, 0))
        draw = ImageDraw.Draw(big_rgba)
        draw.rectangle([200, 200, 1800, 1100], fill=(40, 120, 210, 220))
        pnginfo = PngImagePlugin.PngInfo()
        pnginfo.add_text('Comment', 'SECRET_METADATA_LEAK')
        png_raw = pil_bytes(big_rgba, 'PNG', pnginfo=pnginfo)

        # JPEG with EXIF orientation=6 (90 deg rotation) + EXIF comment
        rect = Image.new('RGB', (320, 180), (20, 150, 90))
        exif = Image.Exif()
        exif[0x0112] = 6  # Rotate 90 CW -> expected stored aspect becomes portrait (180x320)
        exif[0x010E] = 'PRIVATE_EXIF_DESC'
        jpg_raw = pil_bytes(rect, 'JPEG', exif=exif.tobytes(), quality=90)
        jpeg_raw = pil_bytes(make_chart_image(300, 200, seed=1), 'JPEG', quality=88)
        webp_raw = pil_bytes(make_chart_image(280, 220, seed=2), 'WEBP', quality=85)

        d_png = documents.upload(self.data_dir, 'img-g', 'diagram.png', f'data:image/png;base64,{b64(png_raw)}')
        d_jpg = documents.upload(self.data_dir, 'img-g', 'photo.JPG', b64(jpg_raw))
        d_jpeg = documents.upload(self.data_dir, 'img-g', 'chart.jpeg', b64(jpeg_raw))
        d_webp = documents.upload(self.data_dir, 'img-g', 'screen.WebP', b64(webp_raw))
        d_txt = documents.upload(self.data_dir, 'img-g', 'plain.txt', b64(b'Just plain text notes.'))

        for doc in (d_png, d_jpg, d_jpeg, d_webp):
            self.assertEqual(set(doc.keys()), {'id', 'name', 'pages', 'chars', 'visual_count', 'kind', 'created_at'})
            self.assertEqual(doc['pages'], 1)
            self.assertEqual(doc['chars'], 0)
            self.assertEqual(doc['visual_count'], 1)
        self.assertEqual(set(d_txt.keys()), {'id', 'name', 'pages', 'chars', 'kind', 'created_at'})
        self.assertNotIn('visual_count', d_txt)

        listed = documents.list_docs(self.data_dir, 'img-g')
        self.assertEqual(listed, [d_png, d_jpg, d_jpeg, d_webp, d_txt])

        # Verify PNG resized, converted to clean JPEG, metadata stripped
        vis_png = documents.visuals(self.data_dir, 'img-g', [d_png['id']], '')
        self.assertEqual(len(vis_png), 1)
        self.assertEqual(set(vis_png[0].keys()), {'key', 'name', 'page', 'data', 'text_chars'})
        self.assertEqual(vis_png[0]['name'], 'diagram.png')
        self.assertEqual(vis_png[0]['page'], 1)
        self.assertTrue(vis_png[0]['data'].startswith(b'\xff\xd8\xff'))
        self.assertLessEqual(len(vis_png[0]['data']), documents.MAX_VISUAL_BYTES)
        self.assertNotIn(b'SECRET_METADATA_LEAK', vis_png[0]['data'])
        with Image.open(io.BytesIO(vis_png[0]['data'])) as out_im:
            self.assertEqual(out_im.format, 'JPEG')
            self.assertEqual(out_im.mode, 'RGB')
            self.assertLessEqual(max(out_im.size), documents.MAX_VISUAL_DIM)

        # Verify EXIF orientation applied and EXIF text stripped
        vis_jpg = documents.visuals(self.data_dir, 'img-g', [d_jpg['id']], 'anything')
        self.assertEqual(len(vis_jpg), 1)
        self.assertNotIn(b'PRIVATE_EXIF_DESC', vis_jpg[0]['data'])
        with Image.open(io.BytesIO(vis_jpg[0]['data'])) as rot_im:
            self.assertEqual(rot_im.size, (180, 320))
            self.assertEqual(len(rot_im.getexif()), 0)

        # Invalid image payloads rejected cleanly
        gif_raw = pil_bytes(Image.new('RGB', (40, 40), (10, 20, 30)), 'GIF')
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'img-g', 'fake.png', b64(gif_raw))
        with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
            documents.upload(self.data_dir, 'img-g', 'corrupt.jpg', b64(b'\xff\xd8\xffbroken'))
        with self.assertRaisesRegex(ValueError, '^doc_empty$'):
            documents.upload(self.data_dir, 'img-g', 'empty.webp', '')

    def test_mixed_pdf_extracts_figures_and_vector_charts_with_page_numbers(self):
        chart_img = make_chart_image(360, 240, seed=1)
        pdf_raw = make_rich_pdf([
            {'text': 'Page one executive summary. Company founded in 2019 in Ankara.'},
            {'text': 'Page two quarterly revenue growth chart for 2026.', 'images': [(chart_img, 120, 260, 360, 240)]},
            {'text': 'Page three legal compliance terms and privacy policy clauses.'},
            {'text': 'Page four latency benchmark bar chart across regions.', 'ops': VECTOR_BAR_OPS},
            {'text': 'Page five throughput trend line chart over time.', 'ops': VECTOR_LINE_OPS},
            {'text': 'Page six appendix glossary of acronyms and definitions.'},
        ])

        doc = documents.upload(self.data_dir, 'mix', 'report.pdf', b64(pdf_raw))
        self.assertEqual(doc['pages'], 6)
        self.assertGreater(doc['chars'], 0)
        self.assertEqual(doc['visual_count'], 3)
        self.assertEqual(documents.list_docs(self.data_dir, 'mix'), [doc])

        # Text retrieval remains intact
        ctx = documents.context(self.data_dir, 'mix', [doc['id']], 'privacy policy compliance')
        self.assertIn('[report.pdf | p. 3]', ctx)

        # Visual retrieval reads cached JPEGs without re-running pdfium/pypdf
        with patch.object(pdfium, 'PdfDocument', side_effect=AssertionError('pdfium must not run on visuals')), \
             patch.object(pypdf, 'PdfReader', side_effect=AssertionError('pypdf must not run on visuals')):
            summary_vis = documents.visuals(self.data_dir, 'mix', [doc['id']], 'Summarize this report')
        self.assertEqual([v['page'] for v in summary_vis], [2, 4, 5])
        for item in summary_vis:
            self.assertEqual(item['name'], 'report.pdf')
            self.assertTrue(item['data'].startswith(b'\xff\xd8\xff'))
            self.assertRegex(item['key'], r'^[0-9a-f]{64}$')

        # Stable key across re-upload
        doc2 = documents.upload(self.data_dir, 'mix2', 'report.pdf', b64(pdf_raw))
        vis2 = documents.visuals(self.data_dir, 'mix2', [doc2['id']], '')
        self.assertEqual([v['key'] for v in summary_vis], [v['key'] for v in vis2])

        # Pure text PDF has no visual_count
        text_pdf = make_text_pdf(['First plain page.', 'Second plain page.'])
        tdoc = documents.upload(self.data_dir, 'mix', 'plain.pdf', b64(text_pdf))
        self.assertNotIn('visual_count', tdoc)
        self.assertEqual(documents.visuals(self.data_dir, 'mix', [tdoc['id']], ''), [])

    def test_filter_repeated_logos_and_dedupe_identical_images(self):
        logo = make_chart_image(120, 80, colors=((10, 40, 120), (180, 180, 200)), seed=0)
        real_chart = make_chart_image(360, 240, colors=((220, 60, 40), (30, 150, 80), (40, 90, 200)), seed=2)

        # 4 pages: all 4 have the same corner logo; page 2 and page 4 repeat the exact same chart
        pdf_raw = make_rich_pdf([
            {'text': 'Page one cover text.', 'images': [(logo, 40, 690, 100, 60)]},
            {'text': 'Page two revenue chart.', 'images': [(logo, 40, 690, 100, 60), (real_chart, 120, 260, 340, 220)]},
            {'text': 'Page three methodology text.', 'images': [(logo, 40, 690, 100, 60)]},
            {'text': 'Page four repeated revenue chart.', 'images': [(logo, 40, 690, 100, 60), (real_chart, 120, 260, 340, 220)]},
        ])
        doc = documents.upload(self.data_dir, 'logo-g', 'branded.pdf', b64(pdf_raw))
        self.assertEqual(doc.get('visual_count'), 1)
        vis = documents.visuals(self.data_dir, 'logo-g', [doc['id']], '')
        self.assertEqual([v['page'] for v in vis], [2])

        # PDF with ONLY repeated logo and text -> zero visuals, no visual_count key
        logo_only_pdf = make_rich_pdf([
            {'text': 'Page one text only with logo.', 'images': [(logo, 40, 690, 100, 60)]},
            {'text': 'Page two text only with logo.', 'images': [(logo, 40, 690, 100, 60)]},
            {'text': 'Page three text only with logo.', 'images': [(logo, 40, 690, 100, 60)]},
        ])
        logo_doc = documents.upload(self.data_dir, 'logo-g', 'logos_only.pdf', b64(logo_only_pdf))
        self.assertNotIn('visual_count', logo_doc)
        self.assertEqual(documents.visuals(self.data_dir, 'logo-g', [logo_doc['id']], ''), [])

        # Visual-only PDF with 2 identical full-page chart pages -> deduped to 1 visual
        dup_visual_pdf = make_rich_pdf([
            {'images': [(real_chart, 80, 200, 420, 300)]},
            {'images': [(real_chart, 80, 200, 420, 300)]},
        ])
        with patch.object(documents, '_ocr_pages', side_effect=ValueError('ocr_unavailable')):
            dup_doc = documents.upload(self.data_dir, 'logo-g', 'dup_charts.pdf', b64(dup_visual_pdf))
        self.assertEqual(dup_doc['pages'], 2)
        self.assertEqual(dup_doc['chars'], 0)
        self.assertEqual(dup_doc['visual_count'], 1)
        self.assertEqual([v['page'] for v in documents.visuals(self.data_dir, 'logo-g', [dup_doc['id']], '')], [1])

    def test_visual_only_pages_without_ocr_and_preserve_blank_doc_empty(self):
        # Visual-only embedded image PDF works even when OCR is unavailable
        chart_img = make_chart_image(360, 240, seed=3)
        img_only_pdf = make_rich_pdf([{'images': [(chart_img, 100, 240, 380, 260)]}])
        with patch.object(documents, '_ocr_pages', side_effect=ValueError('ocr_unavailable')):
            doc = documents.upload(self.data_dir, 'vis-only', 'figure_only.pdf', b64(img_only_pdf))
        self.assertEqual(doc['pages'], 1)
        self.assertEqual(doc['chars'], 0)
        self.assertEqual(doc['visual_count'], 1)
        self.assertEqual(documents.context(self.data_dir, 'vis-only', [doc['id']], 'anything'), '')
        vis = documents.visuals(self.data_dir, 'vis-only', [doc['id']], 'unrelated text question')
        self.assertEqual(len(vis), 1)
        self.assertEqual(vis[0]['page'], 1)

        # Visual-only vector chart PDF works when OCR returns empty
        vec_only_pdf = make_rich_pdf([{'ops': VECTOR_BAR_OPS}])
        with patch.object(documents, '_ocr_pages', return_value={}):
            vdoc = documents.upload(self.data_dir, 'vis-only', 'vector_only.pdf', b64(vec_only_pdf))
        self.assertEqual(vdoc['visual_count'], 1)

        # Mixed PDF with a visual-only page works without OCR
        mixed_no_ocr = make_rich_pdf([
            {'text': 'Introduction page with native text.'},
            {'images': [(chart_img, 100, 240, 380, 260)]},
        ])
        with patch.object(documents, '_ocr_pages', side_effect=ValueError('ocr_unavailable')):
            mdoc = documents.upload(self.data_dir, 'vis-only', 'mixed_no_ocr.pdf', b64(mixed_no_ocr))
        self.assertEqual(mdoc['pages'], 2)
        self.assertGreater(mdoc['chars'], 0)
        self.assertEqual(mdoc['visual_count'], 1)
        self.assertEqual([v['page'] for v in documents.visuals(self.data_dir, 'vis-only', [mdoc['id']], 'page 2')], [2])

        # Blank page PDF and trivial scanned_pdf still raise doc_empty when OCR finds no text
        blank_pdf = make_rich_pdf([{}])
        with patch.object(documents, '_ocr_pages', return_value={}):
            with self.assertRaisesRegex(ValueError, '^doc_empty$'):
                documents.upload(self.data_dir, 'vis-only', 'blank.pdf', b64(blank_pdf))
            with self.assertRaisesRegex(ValueError, '^doc_empty$'):
                documents.upload(self.data_dir, 'vis-only', 'scanned.pdf', b64(make_scanned_pdf(3)))

    def test_visuals_selection_explicit_page_relevance_default_and_skip_irrelevant(self):
        c1 = make_chart_image(360, 240, colors=((200, 50, 40), (40, 120, 200)), seed=0)
        c2 = make_chart_image(360, 240, colors=((40, 170, 90), (220, 150, 30)), seed=1)
        c3 = make_chart_image(360, 240, colors=((130, 50, 190), (30, 170, 180)), seed=2)
        pdf_raw = make_rich_pdf([
            {'text': 'Page one executive summary. CEO Deniz founded the firm in 2019.'},
            {'text': 'Page two quarterly revenue growth forecast for European markets.', 'images': [(c1, 120, 240, 360, 240)]},
            {'text': 'Page three legal compliance terms, GDPR privacy policy, and audit clauses.'},
            {'text': 'Page four distributed cache latency benchmarks across cloud regions.', 'images': [(c2, 120, 240, 360, 240)]},
            {'text': 'Page five solar battery thermal degradation curves in winter.', 'images': [(c3, 120, 240, 360, 240)]},
            {'text': 'Page six appendix glossary of abbreviations and legal definitions.'},
        ])
        pdf_doc = documents.upload(self.data_dir, 'sel', 'annual.pdf', b64(pdf_raw))
        png_doc = documents.upload(self.data_dir, 'sel', 'board.png', b64(pil_bytes(make_chart_image(240, 180, seed=3), 'PNG')))

        # Explicit page with visual -> exact page
        self.assertEqual([v['page'] for v in documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'Sayfa 4 ne gösteriyor?')], [4])
        self.assertEqual([v['page'] for v in documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'Check page 2 and page 5')], [2, 5])

        # Explicit page without visual -> skip visuals
        self.assertEqual(documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'What is on page 3?'), [])
        self.assertEqual(documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'sayfa 1 özet'), [])

        # Text relevance matching visual page -> returns that visual page
        rev = documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'European markets quarterly revenue growth')
        self.assertEqual([v['page'] for v in rev], [2])
        bat = documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'solar battery thermal degradation winter')
        self.assertEqual([v['page'] for v in bat], [5])

        # Irrelevant text-only query on PDF -> skip visuals
        self.assertEqual(documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'GDPR privacy policy compliance clauses'), [])
        self.assertEqual(documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'Who is the CEO Deniz founded 2019?'), [])
        self.assertEqual(documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'glossary abbreviations definitions'), [])

        # Multi-doc: PDF skipped for text-only query, standalone PNG still returned
        combo = documents.visuals(self.data_dir, 'sel', [pdf_doc['id'], png_doc['id']], 'GDPR privacy policy compliance')
        self.assertEqual([(v['name'], v['page']) for v in combo], [('board.png', 1)])

        # Visual-intent queries (Turkish & English) return visuals
        self.assertGreater(len(documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'Grafikte neler görünüyor?')), 0)
        self.assertEqual(
            [v['page'] for v in documents.visuals(self.data_dir, 'sel', [pdf_doc['id']], 'Explain the latency chart')],
            [4],
        )

        # Default representative (summary / empty) capped at 3 across a 5-figure PDF
        five_pages = [
            {'text': f'Figure {i} details.', 'images': [(make_chart_image(300, 200, colors=((20 * i, 90, 200 - 20 * i), (220 - 15 * i, 60, 80)), seed=i), 120, 260, 320, 220)]}
            for i in range(1, 6)
        ]
        big_doc = documents.upload(self.data_dir, 'sel', 'five_figs.pdf', b64(make_rich_pdf(five_pages)))
        self.assertEqual(big_doc['visual_count'], 5)
        rep = documents.visuals(self.data_dir, 'sel', [big_doc['id']], 'Bu belgeyi özetle')
        self.assertEqual(len(rep), 3)
        self.assertEqual([v['page'] for v in rep], [1, 3, 5])

    def test_analysis_cache_per_group_and_remove_cleanup(self):
        img_raw = pil_bytes(make_chart_image(260, 180, seed=1), 'PNG')
        doc1 = documents.upload(self.data_dir, 'cache-a', 'chart1.png', b64(img_raw))
        vis = documents.visuals(self.data_dir, 'cache-a', [doc1['id']], '')
        key = vis[0]['key']

        # Missing group / missing key returns None without creating DB
        self.assertIsNone(documents.get_analysis(self.data_dir, 'never-created', key))
        self.assertFalse((self.data_dir / 'documents' / 'never-created.sqlite3').exists())
        self.assertIsNone(documents.get_analysis(self.data_dir, 'cache-a', key))

        # Save, read, update, and isolate across groups
        documents.save_analysis(self.data_dir, 'cache-a', key, 'Bar chart showing rising sales.')
        self.assertEqual(documents.get_analysis(self.data_dir, 'cache-a', key), 'Bar chart showing rising sales.')
        self.assertIsNone(documents.get_analysis(self.data_dir, 'cache-b', key))

        documents.save_analysis(self.data_dir, 'cache-a', key, 'Updated chart summary.')
        self.assertEqual(documents.get_analysis(self.data_dir, 'cache-a', key), 'Updated chart summary.')

        # Upload a second doc with the identical image in same group -> shared key preserved until both removed
        # Same pixels in other bytes: identical files are now stored only once.
        info = PngImagePlugin.PngInfo()
        info.add_text('note', 'copy')
        other_raw = pil_bytes(make_chart_image(260, 180, seed=1), 'PNG', pnginfo=info)
        doc2 = documents.upload(self.data_dir, 'cache-a', 'chart2.png', b64(other_raw))
        vis_file = self.data_dir / 'documents' / 'cache-a' / f'{key}.jpg'
        self.assertTrue(vis_file.exists())

        documents.remove(self.data_dir, 'cache-a', doc1['id'])
        self.assertTrue(vis_file.exists())
        self.assertEqual(documents.get_analysis(self.data_dir, 'cache-a', key), 'Updated chart summary.')

        # Removing the last doc referencing key clears local image file, empty folder, DB rows, and analysis cache
        documents.remove(self.data_dir, 'cache-a', doc2['id'])
        self.assertFalse(vis_file.exists())
        self.assertFalse((self.data_dir / 'documents' / 'cache-a').exists())
        self.assertIsNone(documents.get_analysis(self.data_dir, 'cache-a', key))
        with closing(sqlite3.connect(self.data_dir / 'documents' / 'cache-a.sqlite3')) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM visuals').fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT count(*) FROM visual_analyses').fetchone()[0], 0)

        # Path safety checks on new APIs
        for bad_group in ('../escape', 'CON', 'a/b', ''):
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                documents.visuals(self.data_dir, bad_group, [doc1['id']], '')
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                documents.get_analysis(self.data_dir, bad_group, key)
            with self.assertRaisesRegex(ValueError, '^doc_invalid$'):
                documents.save_analysis(self.data_dir, bad_group, key, 'text')

    def test_bounded_pdf_visual_extraction_cap(self):
        pages = []
        for i in range(1, 22):
            img = make_chart_image(
                240, 160,
                colors=(((i * 11) % 240, (i * 23) % 240, (i * 37) % 240), (240 - i * 8, 80, 120)),
                seed=i,
            )
            pages.append({'text': f'Slide {i} summary metrics.', 'images': [(img, 120, 260, 300, 200)]})
        doc = documents.upload(self.data_dir, 'cap-g', 'deck.pdf', b64(make_rich_pdf(pages)))
        self.assertEqual(doc['pages'], 21)
        self.assertEqual(doc['visual_count'], documents.MAX_PDF_VISUALS)
        self.assertEqual(len(documents.visuals(self.data_dir, 'cap-g', [doc['id']], '')), 3)


if __name__ == '__main__':
    unittest.main()
