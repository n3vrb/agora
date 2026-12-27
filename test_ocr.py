"""Unit tests for PDF OCR fallback in backend.documents."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import documents
from test_documents import b64, make_scanned_pdf, make_text_pdf


class PdfOcrTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_scanned_pdf_calls_ocr_for_empty_pages(self):
        raw = make_scanned_pdf(2)
        ocr_result = {
            1: 'First scanned page recognized text.',
            2: 'Second scanned page recognized text.',
        }

        with patch.object(documents, '_ocr_pages', return_value=ocr_result, create=True) as mock_ocr:
            total_pages, extracted = documents._extract_pdf(raw)

        mock_ocr.assert_called_once_with(raw, [1, 2])
        self.assertEqual(total_pages, 2)
        self.assertEqual(extracted, [
            (1, 'First scanned page recognized text.'),
            (2, 'Second scanned page recognized text.'),
        ])

        with patch.object(documents, '_ocr_pages', return_value=ocr_result, create=True) as mock_upload_ocr:
            doc = documents.upload(self.data_dir, 'ocr-group', 'scanned.pdf', b64(raw))

        mock_upload_ocr.assert_called_once_with(raw, [1, 2])
        self.assertEqual(doc['pages'], 2)
        self.assertGreater(doc['chars'], 0)
        ctx = documents.context(self.data_dir, 'ocr-group', [doc['id']], 'second scanned recognized')
        self.assertIn('[scanned.pdf | p. 2]', ctx)
        self.assertIn('Second scanned page recognized text.', ctx)

    def test_normal_text_pdf_does_not_call_ocr(self):
        raw = make_text_pdf([
            'First page contains native extractable text.',
            'Second page also contains native extractable text.',
        ])

        with patch.object(documents, '_ocr_pages', create=True) as mock_ocr:
            total_pages, extracted = documents._extract_pdf(raw)

        mock_ocr.assert_not_called()
        self.assertEqual(total_pages, 2)
        self.assertEqual(len(extracted), 2)
        self.assertEqual(extracted[0][0], 1)
        self.assertIn('First page contains native extractable text.', extracted[0][1])
        self.assertEqual(extracted[1][0], 2)
        self.assertIn('Second page also contains native extractable text.', extracted[1][1])

    def test_mixed_pdf_ocrs_only_textless_pages_and_preserves_order(self):
        raw = make_text_pdf([
            'Page one native text.',
            '',
            'Page three native text.',
            '',
        ])
        ocr_result = {
            2: 'Page two OCR text.',
            4: 'Page four OCR text.',
        }

        with patch.object(documents, '_ocr_pages', return_value=ocr_result, create=True) as mock_ocr:
            total_pages, extracted = documents._extract_pdf(raw)

        mock_ocr.assert_called_once_with(raw, [2, 4])
        self.assertEqual(total_pages, 4)
        self.assertEqual([page_num for page_num, _ in extracted], [1, 2, 3, 4])
        self.assertIn('Page one native text.', extracted[0][1])
        self.assertEqual(extracted[1][1], 'Page two OCR text.')
        self.assertIn('Page three native text.', extracted[2][1])
        self.assertEqual(extracted[3][1], 'Page four OCR text.')

    def test_ocr_empty_result_raises_doc_empty(self):
        raw = make_scanned_pdf(2)

        for empty_result in ({}, {1: '', 2: '   \n\t  '}, {1: '---', 2: '...'}):
            with self.subTest(ocr_result=empty_result):
                with patch.object(documents, '_ocr_pages', return_value=empty_result, create=True) as mock_ocr:
                    with self.assertRaisesRegex(ValueError, '^doc_empty$'):
                        documents._extract_pdf(raw)
                mock_ocr.assert_called_once_with(raw, [1, 2])

        with patch.object(documents, '_ocr_pages', return_value={}, create=True) as mock_upload_ocr:
            with self.assertRaisesRegex(ValueError, '^doc_empty$'):
                documents.upload(self.data_dir, 'ocr-group', 'empty_scan.pdf', b64(raw))
        mock_upload_ocr.assert_called_once_with(raw, [1, 2])


if __name__ == '__main__':
    unittest.main()
