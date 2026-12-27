from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ['AGORA_DATA']=tmp.name
import agora as a
from backend.storage import Store
from integrations.altay import AltayAdapter
import providers

class AgoraTests(unittest.TestCase):
    def setUp(self):
        self.k=a.api('create',dict(name='Test',ids=[9,0,7]))['id']
        self.call('mode',auto=True,limit=3)
    def call(self,op,**args):
        return a.api(op,dict(id=self.k,**args))
    def test_document_round(self):
        import base64
        encoded=base64.b64encode(('Background material. '*1300+'Orchid code AMBER742.').encode()).decode()
        doc=self.call('doc_upload',name='reference.txt',data=encoded)
        with patch.object(a.documents,'context',wraps=a.documents.context) as retrieve, patch.object(a,'infer',return_value='ok') as generate:
            r=self.call('send',t='@herkes Orchid code?',docs=[doc['id']])
            for _ in range(3):
                self.call('turn',key=r['key'])
            self.assertEqual(retrieve.call_count,1)
            self.assertEqual(generate.call_count,3)
            for invocation in generate.call_args_list:
                request=invocation.args[1]
                self.assertIn('AMBER742',request)
                self.assertLessEqual(len(request.split('<excerpts>')[1].split('</excerpts>')[0]),4202)
            self.assertNotIn('AMBER742',str(self.call('history')))
            self.call('doc_delete',doc=doc['id'])
            self.assertFalse(self.call('docs'))
    def test_direct(self):
        with patch.object(a,'infer',return_value='merhaba'):
            r=self.call('send',t='@Sokrates Selam')
            self.assertEqual(r['next'],0)
            self.assertNotIn('next',self.call('turn',key=r['key']))
            r=self.call('send',t='@Atlas fikrin?',q=1)
            self.assertEqual(r['next'],0)
            self.assertNotIn('next',self.call('turn',key=r['key']))
    def test_stop(self):
        r=self.call('send',t='Konuşun')
        def interrupt(*args):
            self.call('stop')
            return 'geç yanıt'
        with patch.object(a,'infer',interrupt):
            self.assertEqual(self.call('turn',key=r['key']),{})
            self.assertEqual(len(a.history(self.k)),1)
    def test_dialogue(self):
        self.call('edit',name='Mucitler',ids=[1,3,7])
        with patch.object(a,'infer',side_effect=[
            'Veri yeter.\nNEXT: Feynman',
            'Karpathy, bunu nasıl ölçtün?\nNEXT: Karpathy',
            'Yeni sorularla ölçtüm.\nNEXT: Leonardo']) as model:
            r=self.call('send',t='Dil modeli nasıl gelişir?')
            for _ in range(3):self.call('turn',key=r['key'])
            h=a.history(self.k)
            self.assertEqual([x['i'] for x in h],[-1,7,3,7])
            self.assertIn('bunu nasıl ölçtün?',model.call_args.args[1])
            self.assertNotIn('NEXT:',str(h))
            self.assertEqual(h[-1]['q'],2)
            self.assertEqual(self.call('turn',key=r['key']),{})
    def test_pass_and_stop(self):
        with patch.object(a,'infer',side_effect=['Fikir\nNEXT: Atlas, Sokrates','PAS','Başka?\nNEXT: DUR']):
            r=self.call('send',t='Karpathy ne der?')
            turn=lambda:self.call('turn',key=r['key'])
            self.assertEqual(turn()['next'],9)
            self.assertEqual(turn(),dict(next=0))
            self.assertNotIn('next',turn())
            self.assertEqual([m['i'] for m in a.history(self.k)],[-1,7,0])
    def test_eligible_only(self):
        self.assertEqual(a.handoff('Selam\nNEXT: Atlas, Feynman, Nova',[9,0],9),('Selam',[]))
        self.assertEqual(a.handoff('Atlas, neden?',[9,0],0),('Atlas, neden?',[9]))
    def test_memory(self):
        a.append(self.k,9,'Kutup yıldızı')
        a.append(self.k,0,'itiraz')
        for _ in range(20):a.append(self.k,-1,'konu')
        a.append(self.k,9,'tekrar')
        self.assertIn('Kutup yıldızı',a.prompt(0,a.history(self.k),True))
        self.assertNotIn('Kutup yıldızı',a.prompt(7,a.history(self.k),True))
        self.assertEqual(a.history(a.state['groups'][0]['id']),[])
    def test_detail(self):
        with patch.object(a,'infer',return_value='örnek') as model:
            r=self.call('send',t='@Karphaty /detay')
            self.assertEqual(r['next'],7)
            self.assertNotIn('next',self.call('turn',key=r['key']))
            self.assertIn('ayrıntılı yanıt',model.call_args.args[1])
            r=self.call('send',t='@Karpathy başka?')
            self.call('turn',key=r['key'])
            self.assertIn('en fazla 30',model.call_args.args[1])
            self.assertNotIn('/detay',model.call_args.args[1])
    def test_mix(self):
        for i, model in ((9, 'codex'), (0, 'claude:sonnet'), (7, 'gemini:gemini-4-neon-low')):
            a.api('model', dict(i=i, model=model))
        with patch.object(a,'infer',return_value='örnek'):
            r=self.call('send',t='@herkes fikir?')
            for _ in range(3):self.call('turn',key=r['key'])
            self.assertEqual([m['model'].split(':')[0] for m in a.history(self.k)[1:]],['codex','claude','gemini'])
            self.assertEqual(len(a.state['groups'][-1]['ids']),3)
            self.assertEqual(self.call('usage')['total'], 3)


class PortableTests(unittest.TestCase):
    def test_clean_store(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            state = Store(data).get_state()
            self.assertFalse(state['onboarding'])
            self.assertEqual(state['models'], [None] * 10)
            self.assertEqual(state['altay'], {'enabled': False})
            self.assertFalse((data / 'agora.db').exists())

    def test_legacy_wal_and_settings_are_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            settings = dict(groups=[dict(id='existing', name='Özel', ids=[9], auto=False, limit=3)],
                            models=['claude:sonnet'] * 10, multi_v1=True)
            settings_path = data / 'settings.json'
            settings_path.write_text(json.dumps(settings, ensure_ascii=False), encoding='utf-8')
            first = dict(i=-1, t='Soru', q=None, ts=200)
            second = dict(i=9, t='Yanıt', q=0, ts=100, model='codex')
            original = data / 'agora.db'
            with closing(sqlite3.connect(original)) as old, old:
                old.execute('PRAGMA journal_mode=WAL')
                old.execute('PRAGMA wal_autocheckpoint=0')
                old.execute('CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, content TEXT, active INTEGER DEFAULT 1)')
                old.executemany('INSERT INTO messages (session_id, content, active) VALUES (?, ?, ?)',
                                [('existing', json.dumps(first), 1), ('existing', json.dumps(second), 1),
                                 ('existing', 'archive', 0), ('other', 'other source', 1)])
                old.commit()
                self.assertTrue((data / 'agora.db-wal').exists())
                store = Store(data)
                self.assertEqual(store.history('existing'), [first, second])
                self.assertEqual(store.history('other'), [])
                self.assertEqual(store.get_state()['groups'], settings['groups'])
                self.assertEqual(store.get_state()['models'], settings['models'])
                self.assertEqual(json.loads(settings_path.read_text(encoding='utf-8')), settings)
                self.assertEqual(old.execute('SELECT count(*) FROM messages').fetchone()[0], 4)
                archives = list((data / 'legacy-backups').iterdir())
                self.assertEqual(len(archives), 1)
                with closing(sqlite3.connect(archives[0] / 'agora.db')) as backup:
                    self.assertEqual(backup.execute('SELECT count(*) FROM messages').fetchone()[0], 4)
                self.assertEqual(Store(data).history('existing'), [first, second])
                self.assertEqual(len(list((data / 'legacy-backups').iterdir())), 1)

    def test_character_round_trip(self):
        character = a.api('character_save', dict(character={
            'name': 'Deep River', 'role': 'Observer', 'prompt': 'Test assumptions.', 'topics': 'river',
            'traits': {'tone': 'Warm'},
        }))
        i = character['id']
        self.assertIsNone(a.api('state', {})['models'][i])
        package = a.api('character_export', {'ids': [i]})
        imported = a.api('character_import', package)['characters'][0]
        self.assertEqual(imported['name'], 'Deep River (2)')
        self.assertEqual(imported['traits']['tone'], 'Warm')
        self.assertNotEqual(imported['id'], i)
        group = a.api('create', dict(name='Talk', ids=[i, imported['id'], 0]))
        response = a.api('send', dict(id=group['id'], t='@Deep River merhaba'))
        self.assertEqual(response['next'], i)
        response = a.api('send', dict(id=group['id'], t='@Deep River (2) merhaba'))
        self.assertEqual(response['next'], imported['id'])
        with self.assertRaisesRegex(ValueError, 'character_in_use'):
            a.api('character_archive', {'id': i})
        a.api('edit', dict(id=group['id'], name='Talk', ids=[0]))
        self.assertTrue(a.api('character_archive', {'id': i})['archived'])

    def test_local_profiles_and_provider_opt_in(self):
        self.assertFalse(providers.allowed_model('openrouter:company/model', {}))
        self.assertFalse(providers.allowed_model('copilot', {}))
        self.assertTrue(providers.allowed_model('openrouter:company/model', {'openrouter': True}))
        self.assertTrue(providers.allowed_model('ollama:qwen3:8b', {}))
        self.assertFalse(providers.allowed_model('codex:-config', {}))
        with patch.object(providers, 'command', return_value=None), patch.object(
                providers, 'ollama_models', return_value=[('ollama:qwen3:8b', 'qwen3:8b')]):
            result = {item['id']: item for item in providers.status({}, [None])['providers']}
        self.assertFalse(result['openrouter']['enabled'])
        self.assertFalse(result['codex']['available'])
        self.assertTrue(result['ollama']['available'])
        self.assertEqual(result['ollama']['models'][0]['id'], 'ollama:qwen3:8b')

    def test_language_and_memory_scope(self):
        group = a.api('create', dict(name='Language test', ids=[0, 9]))
        a.api('preferences', {'language': 'en', 'theme': 'dark'})
        self.addCleanup(a.api, 'preferences', {'language': 'tr', 'theme': 'light'})
        self.assertEqual(a.STORE.get_state()['theme'], 'dark')
        response = a.api('send', dict(id=group['id'], t='@Atlas /detail'))
        with patch.object(a, 'infer', return_value='One idea to test') as model:
            a.api('turn', dict(id=group['id'], key=response['key']))
            self.assertIn('Write one message in English', model.call_args.args[1])
            self.assertIn('3–6 paragraphs', model.call_args.args[1])
        found = a.api('memory', dict(id=group['id'], character=9, query='IDEA'))
        self.assertEqual(found['total'], 1)
        self.assertEqual(found['messages'][0]['index'], 1)
        other = a.api('create', dict(name='Other', ids=[9]))
        self.assertEqual(a.api('memory', dict(id=other['id'], query='idea'))['total'], 0)

    def test_altay_needs_enablement_and_consent(self):
        class FakeAltay:
            def search_memory(self, request):
                return dict(version=1, group_id=request['group_id'], matches=[])

        request = dict(version=1, group_id='outline-group', query='iteration', limit=10)
        transport = FakeAltay()
        with self.assertRaises(PermissionError):
            AltayAdapter(transport).search_memory(request, consent=True)
        adapter = AltayAdapter(transport, enabled=True)
        with self.assertRaises(PermissionError):
            adapter.search_memory(request)
        self.assertEqual(adapter.search_memory(request, consent=True),
                         dict(version=1, group_id='outline-group', matches=[]))


if __name__=='__main__':unittest.main()
