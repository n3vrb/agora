"""Unit tests for Agora 1.2.0 bilingual chat vision routing (mocked, no real model calls)."""
from __future__ import annotations

from http.server import ThreadingHTTPServer
import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

_TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ['AGORA_DATA'] = _TMP.name

import agora as a
import providers

JPEG_A = b'\xff\xd8\xff\xe0MOCK_JPEG_A_BYTES\xff\xd9'
JPEG_B = b'\xff\xd8\xff\xe0MOCK_JPEG_B_BYTES\xff\xd9'
a.BACKGROUND = False
VISION_MODELS = {'claude:sonnet', 'gemini:gemini-4-neon-low', 'codex'}


class FakeVisionDocs:
    """In-memory group-scoped fake matching backend.documents vision & cache contracts."""

    def __init__(self):
        self.docs: dict[str, list[dict]] = {}
        self.texts: dict[tuple[str, str], str] = {}
        self.visual_map: dict[tuple[str, str], list[dict]] = {}
        self.cache: dict[tuple[str, str], str] = {}
        self.get_calls: list[tuple[str, str]] = []
        self.save_calls: list[tuple[str, str, str]] = []
        self.visual_calls: list[tuple[str, list[str], str]] = []

    def add_doc(self, group_id: str, doc_id: str, name: str, *, text: str = '', visuals: list[dict] | None = None):
        items = list(visuals or [])
        meta = dict(id=doc_id, name=name, pages=max(1, len(items)), chars=len(text), visual_count=len(items))
        self.docs.setdefault(group_id, []).append(meta)
        if text:
            self.texts[(group_id, doc_id)] = text
        if items:
            self.visual_map[(group_id, doc_id)] = items
        return meta

    def list_docs(self, data_dir, group_id: str) -> list[dict]:
        return [dict(item) for item in self.docs.get(group_id, [])]

    def remove(self, data_dir, group_id: str, doc_id: str) -> None:
        self.docs[group_id] = [item for item in self.docs.get(group_id, []) if item['id'] != doc_id]
        self.texts.pop((group_id, doc_id), None)
        self.visual_map.pop((group_id, doc_id), None)

    def context(self, data_dir, group_id: str, selected: list[str], query: str, **options) -> str:
        parts = []
        for doc_id in selected:
            text = self.texts.get((group_id, doc_id))
            if text:
                parts.append(text)
        return '\n\n'.join(parts)

    def visuals(self, data_dir, group_id: str, selected: list[str], query: str) -> list[dict]:
        self.visual_calls.append((group_id, list(selected), query))
        out = []
        for doc_id in selected:
            for item in self.visual_map.get((group_id, doc_id), []):
                out.append(dict(item))
                if len(out) >= 3:
                    return out
        return out

    def get_analysis(self, data_dir, group_id: str, key: str) -> str | None:
        self.get_calls.append((group_id, key))
        return self.cache.get((group_id, key))

    def save_analysis(self, data_dir, group_id: str, key: str, text: str) -> None:
        self.save_calls.append((group_id, key, text))
        self.cache[(group_id, key)] = text


class VisionFlowTests(unittest.TestCase):
    def setUp(self):
        self.fake_docs = FakeVisionDocs()
        # Group members: 0=Sokrates (text-only), 3=Feynman (vision), 7=Karpathy (vision)
        self.k = a.api('create', dict(name='VisionLab', ids=[0, 3, 7]))['id']
        a.api('preferences', dict(language='tr', copilot=False, openrouter=False))
        a.api('model', dict(i=0, model='ollama:llama3'))
        a.api('model', dict(i=3, model='claude:sonnet'))
        a.api('model', dict(i=7, model='gemini:gemini-4-neon-low'))
        self.call('mode', auto=True, limit=3)

        self.patches = [
            patch.object(a.documents, 'list_docs', side_effect=self.fake_docs.list_docs),
            patch.object(a.documents, 'remove', side_effect=self.fake_docs.remove),
            patch.object(a.documents, 'context', side_effect=self.fake_docs.context),
            patch.object(a.documents, 'visuals', side_effect=self.fake_docs.visuals, create=True),
            patch.object(a.documents, 'get_analysis', side_effect=self.fake_docs.get_analysis, create=True),
            patch.object(a.documents, 'save_analysis', side_effect=self.fake_docs.save_analysis, create=True),
            patch.object(providers, 'supports_vision', side_effect=lambda m: m in VISION_MODELS, create=True),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def call(self, op, **args):
        return a.api(op, dict(id=self.k, **args))

    def add_image(self, group_id=None, doc_id='img1', name='chart.jpg', key='sha-chart-1', data=JPEG_A, page=1, text=''):
        gid = group_id or self.k
        return self.fake_docs.add_doc(
            gid, doc_id, name, text=text,
            visuals=[dict(key=key, name=name, page=page, data=data)],
        )

    def test_eco_analyzes_once_caches_and_speakers_use_text_only(self):
        self.add_image()
        calls = []

        def fake_infer(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(model=model, prompt=prompt, images=images))
            if images:
                return 'OBS: Bar chart showing Q3 revenue at 420 and Q4 at 580.'
            if len(calls) == 2:
                return 'Q4 sıçraması dikkat çekici.'
            return 'Sayılar net ama baz etkisi önemli.'

        with patch.object(providers, 'infer', side_effect=fake_infer):
            # Target @herkes in eco mode (default): Sokrates (text-only), Feynman, Karpathy
            r = self.call('send', t='@herkes Bu grafik ne söylüyor?', docs=['img1'])
            for _ in range(3):
                self.call('turn', key=r['key'])

            # 1 analyzer call (first vision-capable member: Feynman -> claude:sonnet) + 3 text-only speaker calls
            self.assertEqual(len(calls), 4)
            self.assertEqual(calls[0]['model'], 'claude:sonnet')
            self.assertEqual(calls[0]['images'], [JPEG_A])
            self.assertEqual(self.fake_docs.cache[(self.k, 'sha-chart-1')], 'OBS: Bar chart showing Q3 revenue at 420 and Q4 at 580.')

            # All 3 speakers (including text-only Sokrates) receive observations via text only
            for speaker_call, expected_model in zip(calls[1:], ['ollama:llama3', 'claude:sonnet', 'gemini:gemini-4-neon-low']):
                self.assertEqual(speaker_call['model'], expected_model)
                self.assertIsNone(speaker_call['images'])
                self.assertIn('Q3 revenue at 420', speaker_call['prompt'])
                self.assertIn('<visual_observations>', speaker_call['prompt'])
            # First speaker gets first-interpretation instruction
            self.assertIn('ilk yorum', calls[1]['prompt'])

            # Second round with same image reuses cache: zero analyzer calls!
            r2 = self.call('send', t='@Sokrates peki Q3 neden düşük?', docs=['img1'])
            self.call('turn', key=r2['key'])
            self.assertEqual(len(calls), 5)
            self.assertIsNone(calls[4]['images'])
            self.assertEqual(calls[4]['model'], 'ollama:llama3')
            self.assertIn('Q3 revenue at 420', calls[4]['prompt'])

            # No raw JPEG bytes anywhere in history
            hist_dump = repr(a.history(self.k))
            self.assertNotIn('MOCK_JPEG_A_BYTES', hist_dump)
            self.assertNotIn('OBS: Bar chart', hist_dump)

    def test_eco_user_vision_model_override_and_partial_cache(self):
        self.add_image(doc_id='img1', name='a.jpg', key='key-a', data=JPEG_A)
        self.add_image(doc_id='img2', name='b.jpg', key='key-b', data=JPEG_B)
        self.fake_docs.save_analysis(a.DATA, self.k, 'key-a', 'CACHED_OBS_A')

        calls = []

        def fake_infer(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(model=model, prompt=prompt, images=images))
            if images:
                return 'FRESH_OBS_B'
            return 'İki görsel arasında fark var.'

        with patch.object(providers, 'infer', side_effect=fake_infer):
            r = self.call('send', t='@Sokrates karşılaştır', docs=['img1', 'img2'],
                          vision_mode='eco', vision_model='gemini:gemini-4-neon-low')
            self.call('turn', key=r['key'])

        self.assertEqual(len(calls), 2)
        # Only key-b analyzed, using user override vision_model
        self.assertEqual(calls[0]['model'], 'gemini:gemini-4-neon-low')
        self.assertEqual(calls[0]['images'], [JPEG_B])
        # Speaker gets both cached A and freshly analyzed B via text only
        self.assertIsNone(calls[1]['images'])
        self.assertIn('CACHED_OBS_A', calls[1]['prompt'])
        self.assertIn('FRESH_OBS_B', calls[1]['prompt'])

    def test_no_extra_model_when_no_visuals_and_image_only_send(self):
        self.fake_docs.add_doc(self.k, 'txt1', 'notes.txt', text='[notes.txt | p. 1]\nPlain text fact.')
        calls = []

        def fake_infer(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(model=model, prompt=prompt, images=images))
            return 'Notu okudum.'

        with patch.object(providers, 'infer', side_effect=fake_infer):
            # Text-only doc: no visuals -> no analyzer call even if vision_model passed
            r = self.call('send', t='@Sokrates özetle', docs=['txt1'], vision_model='claude:sonnet')
            self.call('turn', key=r['key'])
            self.assertEqual(len(calls), 1)
            self.assertIsNone(calls[0]['images'])
            self.assertEqual(self.fake_docs.visual_calls, [])

        # Empty text without docs is rejected
        with self.assertRaisesRegex(ValueError, '^invalid$'):
            self.call('send', t='   ', docs=[])

        # Image-only upload send (empty message with visual doc) is allowed
        self.add_image(doc_id='img_only', name='diagram.png', key='key-only', data=JPEG_A)
        calls.clear()

        def fake_infer_img(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(model=model, prompt=prompt, images=images))
            return 'OBS_DIAGRAM' if images else 'Diyagram üç katmanlı bir akış gösteriyor.\nNEXT: DUR'

        with patch.object(providers, 'infer', side_effect=fake_infer_img):
            r = self.call('send', t='', docs=['img_only'])
            res = self.call('turn', key=r['key'])
            self.assertIn('m', res)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]['images'], [JPEG_A])
            self.assertIsNone(calls[1]['images'])
            self.assertIn('[diagram.png]', calls[1]['prompt'])
            self.assertIn('OBS_DIAGRAM', calls[1]['prompt'])
            # History message has empty text and doc metadata without image bytes
            user_msg = [m for m in a.history(self.k) if m['i'] == -1][-1]
            self.assertEqual(user_msg['t'], '')
            self.assertEqual(user_msg['docs'], [dict(id='img_only', name='diagram.png')])
            self.assertNotIn('MOCK_JPEG_A_BYTES', repr(a.history(self.k)))

    def test_direct_triggers_bilingual_quotes_and_deselected_fallback(self):
        self.add_image(doc_id='img1', name='circuit.jpg', key='key-c1', data=JPEG_A)
        calls = []

        def fake_infer(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(model=model, prompt=prompt, images=images))
            if images:
                return 'Görselde direnç ters bağlı.'
            return 'Ortak gözleme göre devre hatalı.\nNEXT: DUR'

        with patch.object(providers, 'infer', side_effect=fake_infer):
            # Initial Eco round attaches img1
            r0 = self.call('send', t='@Sokrates bu devreye yorum yap', docs=['img1'])
            self.call('turn', key=r0['key'])
            self.assertEqual(len(calls), 2)  # 1 eco analyzer + 1 Sokrates text-only
            sokrates_msg_idx = len(a.history(self.k)) - 1

            # 1) @Feynman /incele with docs deselected -> direct actual image ONLY to Feynman
            calls.clear()
            r1 = self.call('send', t='@Feynman /incele', docs=[])
            self.assertEqual(r1['next'], 3)
            out1 = self.call('turn', key=r1['key'])
            self.assertNotIn('next', out1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]['model'], 'claude:sonnet')
            self.assertEqual(calls[0]['images'], [JPEG_A])
            self.assertNotIn('/incele', calls[0]['prompt'])
            feynman_msg_idx = len(a.history(self.k)) - 1

            # 2) Natural Turkish phrases with docs deselected
            for phrase in ('@Feynman sen de bir incele', '@Karpathy sen de bak'):
                calls.clear()
                expected_id = 3 if 'Feynman' in phrase else 7
                expected_model = 'claude:sonnet' if expected_id == 3 else 'gemini:gemini-4-neon-low'
                r = self.call('send', t=phrase, docs=[])
                self.assertEqual(r['next'], expected_id)
                out = self.call('turn', key=r['key'])
                self.assertNotIn('next', out)
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0]['model'], expected_model)
                self.assertEqual(calls[0]['images'], [JPEG_A])

            # 3) English equivalents with docs deselected
            a.api('preferences', dict(language='en'))
            for phrase in ('@Feynman /inspect', '@Feynman take a look too', '@Karpathy inspect it yourself'):
                calls.clear()
                expected_id = 3 if 'Feynman' in phrase else 7
                r = self.call('send', t=phrase, docs=[])
                self.assertEqual(r['next'], expected_id)
                out = self.call('turn', key=r['key'])
                self.assertNotIn('next', out)
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0]['images'], [JPEG_A])

            # 4) Quote reply to Feynman with natural phrase (no @mention) & docs deselected
            calls.clear()
            r_quote = self.call('send', t='take a closer look yourself', q=feynman_msg_idx, docs=[])
            self.assertEqual(r_quote['next'], 3)
            out_q = self.call('turn', key=r_quote['key'])
            self.assertNotIn('next', out_q)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]['model'], 'claude:sonnet')
            self.assertEqual(calls[0]['images'], [JPEG_A])

            # 5) Quote reply to Sokrates asking @Feynman to inspect -> routes direct image to Feynman
            calls.clear()
            r_q2 = self.call('send', t='@Feynman sen de bir incele', q=sokrates_msg_idx, docs=[])
            self.assertEqual(r_q2['next'], 3)
            self.call('turn', key=r_q2['key'])
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]['model'], 'claude:sonnet')
            self.assertEqual(calls[0]['images'], [JPEG_A])

            # 6) Plain quote reply without inspect trigger stays text-only (no images!)
            calls.clear()
            r_plain = self.call('send', t='Why do you say that?', q=feynman_msg_idx, docs=[])
            self.assertEqual(r_plain['next'], 3)
            self.call('turn', key=r_plain['key'])
            self.assertEqual(len(calls), 1)
            self.assertIsNone(calls[0]['images'])

            # 7) Standard @Feynman without inspect phrase stays Eco (text-only cached observation)
            calls.clear()
            r_eco = self.call('send', t='@Feynman what do you think about the chart?', docs=['img1'])
            self.assertEqual(r_eco['next'], 3)
            self.call('turn', key=r_eco['key'])
            self.assertEqual(len(calls), 1)
            self.assertIsNone(calls[0]['images'])

    def test_direct_mode_single_target_only_and_deleted_attachment_fallback(self):
        self.add_image(doc_id='img1', name='first.jpg', key='k1', data=JPEG_A)
        self.add_image(doc_id='img2', name='second.jpg', key='k2', data=JPEG_B)

        # Direct mode rejects multiple targets (@herkes or @Feynman @Karpathy)
        with self.assertRaisesRegex(ValueError, '^vision_direct_single$'):
            self.call('send', t='@herkes bak', docs=['img1'], vision_mode='direct')
        with self.assertRaisesRegex(ValueError, '^vision_direct_single$'):
            self.call('send', t='@Feynman @Karpathy bak', docs=['img1'], vision_mode='direct')
        with self.assertRaisesRegex(ValueError, '^vision_direct_single$'):
            self.call('send', t='@herkes /incele', docs=['img1'])

        calls = []

        def fake_infer(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(model=model, images=images))
            return 'OK'

        with patch.object(providers, 'infer', side_effect=fake_infer):
            # Attach img1 then img2 in history
            r1 = self.call('send', t='@Feynman bir', docs=['img1'])
            self.call('turn', key=r1['key'])
            r2 = self.call('send', t='@Feynman iki', docs=['img2'])
            self.call('turn', key=r2['key'])

            # Delete img2 -> fallback must skip deleted img2 and use still-available img1
            self.call('doc_delete', doc='img2')
            calls.clear()
            r3 = self.call('send', t='@Feynman /incele', docs=[])
            self.call('turn', key=r3['key'])
            self.assertEqual(calls[0]['images'], [JPEG_A])

            # Delete img1 too -> no available image -> vision_no_image
            self.call('doc_delete', doc='img1')
            with self.assertRaisesRegex(ValueError, '^vision_no_image$'):
                self.call('send', t='@Feynman /incele', docs=[])
            with self.assertRaisesRegex(ValueError, '^vision_no_image$'):
                self.call('send', t='@Feynman sen de bir incele', docs=[])

        # Explicit direct mode with no @ in auto=True group picks exactly one target and never hands off
        self.add_image(doc_id='img3', name='third.jpg', key='k3', data=JPEG_B)
        calls.clear()
        with patch.object(providers, 'infer', side_effect=fake_infer):
            r4 = self.call('send', t='Bunu tek kişi incelesin', docs=['img3'], vision_mode='direct')
            self.assertIn(r4['next'], (3, 7))
            out4 = self.call('turn', key=r4['key'])
            self.assertNotIn('next', out4)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]['images'], [JPEG_B])

    def test_council_mode_independent_originals_without_preceding_opinions(self):
        self.add_image(doc_id='img1', name='bridge.jpg', key='k-bridge', data=JPEG_A)
        calls = []

        def fake_infer(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(model=model, prompt=prompt, images=images))
            if model == 'claude:sonnet':
                return 'FEYNMAN_UNIQUE_OPINION_ALPHA'
            if model == 'gemini:gemini-4-neon-low':
                return 'KARPATHY_UNIQUE_OPINION_BETA'
            raise AssertionError(f'Unexpected unsupported model: {model}')

        with patch.object(providers, 'infer', side_effect=fake_infer):
            # Sokrates (0) is text-only and must be skipped; Feynman (3) & Karpathy (7) run independently
            r = self.call('send', t='Bu köprü tasarımını değerlendirin', docs=['img1'], vision_mode='council')
            self.assertEqual(r['next'], 3)
            t1 = self.call('turn', key=r['key'])
            self.assertEqual(t1['next'], 7)
            t2 = self.call('turn', key=r['key'])
            self.assertNotIn('next', t2)

        self.assertEqual(len(calls), 2)
        self.assertEqual([c['model'] for c in calls], ['claude:sonnet', 'gemini:gemini-4-neon-low'])
        for c in calls:
            self.assertEqual(c['images'], [JPEG_A])
        # Karpathy MUST NOT see Feynman's opinion from the same council round
        self.assertNotIn('FEYNMAN_UNIQUE_OPINION_ALPHA', calls[1]['prompt'])
        # Both replies are saved to history
        hist = a.history(self.k)
        self.assertEqual([m['t'] for m in hist[-2:]], ['FEYNMAN_UNIQUE_OPINION_ALPHA', 'KARPATHY_UNIQUE_OPINION_BETA'])

    def test_vote_with_image_shares_one_analysis(self):
        self.add_image()
        calls = []

        def fake_infer(model, prompt, settings, lock, is_active, run, images=None):
            calls.append(dict(prompt=prompt, images=images))
            return 'OBS: Two logo drafts.' if images else 'VOTE: Mavi logo\nDaha sakin duruyor.'

        with patch.object(providers, 'infer', side_effect=fake_infer):
            r = self.call('send', t='/oyla bu görseli incele, hangisi?', docs=['img1'], vision_mode='council')
            self.assertEqual((r['kind'], r['wave']), ('vote', [0, 3, 7]))
            results = [self.call('turn', key=r['key']) for _ in range(3)]
        self.assertEqual([bool(c['images']) for c in calls], [True, False, False, False])
        self.assertEqual([x['m']['vote'] for x in results], ['Mavi logo'] * 3)
        for c in calls[1:]:
            self.assertIn('Two logo drafts', c['prompt'])
            self.assertNotIn('Daha sakin', c['prompt'])

    def test_lock_not_held_while_generating_and_stop_error_respected(self):
        self.add_image(doc_id='img1', name='lock.jpg', key='k-lock', data=JPEG_A)
        lock_free_observations = []

        def check_lock_not_held():
            acquired = []

            def probe():
                got = a.LOCK.acquire(blocking=False)
                if got:
                    a.LOCK.release()
                acquired.append(got)

            t = threading.Thread(target=probe)
            t.start()
            t.join(timeout=2)
            lock_free_observations.append(bool(acquired and acquired[0]))

        # 1) Verify LOCK is NOT held during BOTH eco analyzer AND speaker generation
        def fake_infer_lock(model, prompt, settings, lock, is_active, run, images=None):
            check_lock_not_held()
            return 'OBS_LOCK' if images else 'Yanıt tamam.'

        with patch.object(providers, 'infer', side_effect=fake_infer_lock):
            r = self.call('send', t='@Sokrates incele bakalım', docs=['img1'])
            self.call('turn', key=r['key'])
        self.assertEqual(lock_free_observations, [True, True])

        # 2) Stop called DURING eco analyzer: no cache write, no speaker call, no message appended
        self.add_image(doc_id='img2', name='stop.jpg', key='k-stop', data=JPEG_B)
        hist_before = len(a.history(self.k))
        speaker_called = False

        def fake_infer_stop(model, prompt, settings, lock, is_active, run, images=None):
            nonlocal speaker_called
            if images:
                self.call('stop')
                return 'LATE_OBS'
            speaker_called = True
            return 'SHOULD_NOT_RUN'

        with patch.object(providers, 'infer', side_effect=fake_infer_stop):
            r = self.call('send', t='@Sokrates anlat', docs=['img2'])
            self.assertEqual(self.call('turn', key=r['key']), {})
        self.assertFalse(speaker_called)
        self.assertNotIn((self.k, 'k-stop'), self.fake_docs.cache)
        self.assertEqual(len(a.history(self.k)), hist_before + 1)  # only the user message

        # 3) Error during eco analyzer cancels run cleanly, does not call speaker, and continue retries cleanly
        def fake_infer_fail(model, prompt, settings, lock, is_active, run, images=None):
            if images:
                raise ValueError('model_failed')
            raise AssertionError('Speaker must not run after analyzer failure')

        with patch.object(providers, 'infer', side_effect=fake_infer_fail):
            r = self.call('send', t='@Sokrates tekrar', docs=['img2'])
            with self.assertRaisesRegex(ValueError, '^model_failed$'):
                self.call('turn', key=r['key'])
        self.assertNotIn(self.k, a.RUN)

        # Retry via continue succeeds once provider recovers
        retry_calls = []

        def fake_infer_recover(model, prompt, settings, lock, is_active, run, images=None):
            retry_calls.append(dict(model=model, images=images))
            return 'RECOVERED_OBS' if images else 'Kurtarıldı.'

        with patch.object(providers, 'infer', side_effect=fake_infer_recover):
            r_retry = self.call('continue')
            self.call('turn', key=r_retry['key'])
        self.assertEqual(len(retry_calls), 2)
        self.assertEqual(retry_calls[0]['images'], [JPEG_B])
        self.assertIsNone(retry_calls[1]['images'])

        # 4) Stop mid-council cancels remaining council members
        council_calls = []

        def fake_infer_council(model, prompt, settings, lock, is_active, run, images=None):
            council_calls.append(model)
            return 'Council opinion 1'

        with patch.object(providers, 'infer', side_effect=fake_infer_council):
            rc = self.call('send', t='Konsey', docs=['img2'], vision_mode='council')
            out_c1 = self.call('turn', key=rc['key'])
            self.assertEqual(out_c1['next'], 7)
            self.call('stop')
            self.assertEqual(self.call('turn', key=rc['key']), {})
        self.assertEqual(council_calls, ['claude:sonnet'])

    def test_privacy_group_isolation_and_optional_provider_guard(self):
        # Group A has an image and cached observation
        self.add_image(doc_id='img_a', name='secret.jpg', key='k-secret', data=JPEG_A)
        self.fake_docs.save_analysis(a.DATA, self.k, 'k-secret', 'GROUP_A_SECRET_OBS')
        with patch.object(providers, 'infer', return_value='A reply'):
            r = self.call('send', t='@Sokrates bu konuda ne dersin?', docs=['img_a'])
            self.call('turn', key=r['key'])

        # Group B must NOT access Group A's attachment or cache
        k_other = a.api('create', dict(name='OtherGroup', ids=[3, 7]))['id']
        with self.assertRaisesRegex(ValueError, '^vision_no_image$'):
            a.api('send', dict(id=k_other, t='@Feynman /incele', docs=[]))

        # Disabled optional provider cannot be used as vision_model override
        with self.assertRaisesRegex(ValueError, '^model_disabled$'):
            self.call('send', t='@Sokrates bu konuda ne dersin?', docs=['img_a'], vision_model='openrouter:openai/gpt-4o')

    def test_bilingual_errors_for_unsupported_and_no_image_via_http(self):
        self.add_image(doc_id='img1', name='x.jpg', key='k-x', data=JPEG_A)
        # Direct on text-only Sokrates -> vision_unsupported
        with self.assertRaisesRegex(ValueError, '^vision_unsupported$'):
            self.call('send', t='@Sokrates /incele', docs=['img1'])
        # Unsupported vision_model in eco -> vision_unsupported
        with self.assertRaisesRegex(ValueError, '^vision_unsupported$'):
            self.call('send', t='@Sokrates anlat', docs=['img1'], vision_model='ollama:llama3')
        # Council when no members support vision -> vision_unsupported
        text_only_group = a.api('create', dict(name='TextOnly', ids=[0]))['id']
        self.add_image(group_id=text_only_group, doc_id='img_t', name='t.jpg', key='k-t', data=JPEG_A)
        with self.assertRaisesRegex(ValueError, '^vision_unsupported$'):
            a.api('send', dict(id=text_only_group, t='anlat', docs=['img_t'], vision_mode='council'))
        with self.assertRaisesRegex(ValueError, '^vision_unsupported$'):
            a.api('send', dict(id=text_only_group, t='anlat', docs=['img_t'], vision_mode='eco'))

        class QuietHandler(a.Handler):
            def log_message(self, format, *args):
                pass

        # Verify bilingual HTTP 400 error responses (TR and EN)
        server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(path, payload):
            req = Request(
                f'http://127.0.0.1:{port}{path}',
                data=json.dumps(payload).encode('utf-8'),
                headers={
                    'Host': f'127.0.0.1:{port}',
                    'Origin': f'http://127.0.0.1:{port}',
                    'Content-Type': 'application/json',
                },
            )
            try:
                with providers.LOCAL_HTTP.open(req, timeout=5) as resp:
                    return resp.status, json.loads(resp.read())
            except HTTPError as err:
                with err:
                    raw = err.read()
                    return err.code, json.loads(raw) if raw else {'raw': repr(raw), 'headers': dict(err.headers)}

        for lang, expected_unsupported, expected_no_img in (
            ('tr', 'görsel destekli', 'uygun bir görsel'),
            ('en', 'vision-capable', 'No available image'),
        ):
            a.api('preferences', dict(language=lang))
            status1, body1 = post('/send', dict(id=self.k, t='@Sokrates /incele', docs=['img1']))
            self.assertEqual(status1, 400)
            self.assertEqual(body1['code'], 'vision_unsupported')
            self.assertIn(expected_unsupported, body1['error'])

            status2, body2 = post('/send', dict(id=self.k, t='@Feynman /incele', docs=[]))
            self.assertEqual(status2, 400)
            self.assertEqual(body2['code'], 'vision_no_image')
            self.assertIn(expected_no_img, body2['error'])

            status3, body3 = post('/send', dict(id=self.k, t='@herkes /incele', docs=['img1']))
            self.assertEqual(status3, 400)
            self.assertEqual(body3['code'], 'vision_direct_single')
            self.assertTrue(body3['error'])


if __name__ == '__main__':
    unittest.main()
