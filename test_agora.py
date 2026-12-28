from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ['AGORA_DATA']=tmp.name
import agora as a
a.BACKGROUND=False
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
        self.call('mode',auto=True,limit=4)
        with patch.object(a,'pick',side_effect=lambda ids,messages,count:[i for i in (7,3,1) if i in ids][:count]), \
                patch.object(a,'infer',side_effect=[
            'Veri yeter.\nNEXT: Feynman','Ölçmeden bilemeyiz.\nNEXT: Karpathy',
            'Önce hayal edelim.\nNEXT: Karpathy','Veri mi, deney mi? Sen hangisiyle başlarsın?']) as model:
            r=self.call('send',t='Dil modeli nasıl gelişir?')
            self.assertEqual(r['wave'],[7,3,1])
            results=[self.call('turn',key=r['key']) for _ in range(4)]
            h=a.history(self.k)
            self.assertEqual([x['i'] for x in h],[-1,7,3,1,7])
            self.assertEqual(results[2]['wave'],[7])
            self.assertIn('Bu turu sen kapatıyorsun',model.call_args.args[1])
            self.assertIn('Ölçmeden bilemeyiz',model.call_args.args[1])
            self.assertNotIn('NEXT:',str(h))
            self.assertEqual(self.call('turn',key=r['key']),{})
    def test_reaction_then_question(self):
        self.call('mode',auto=True,limit=6)
        with patch.object(a,'pick',side_effect=lambda ids,messages,count:[i for i in (7,0,9) if i in ids][:count]), \
                patch.object(a,'infer',side_effect=['Bir\nNEXT: DUR','İki\nNEXT: Karpathy','Üç','PAS','Sence?']) as model:
            r=self.call('send',t='Fikir?')
            turn=lambda:self.call('turn',key=r['key'])
            turn();turn()
            self.assertEqual(turn()['wave'],[7])
            self.assertIn('tepki ver',str(model.call_args_list[2].args[1])+a.discussion(7,[7,0,9],'react'))
            closing=turn()
            self.assertNotIn('m',closing)
            self.assertNotIn('next',turn())
            self.assertEqual([m['t'] for m in a.history(self.k)],['Fikir?','Bir','İki','Üç','Sence?'])
    def test_speakers_write_at_the_same_time(self):
        import threading
        both=threading.Barrier(2,timeout=10)
        def write(*args,**kwargs):
            both.wait()
            return 'fikir '+str(threading.get_ident())
        with patch.object(a,'infer',write):
            r=self.call('send',t='Konuşun')
            self.assertEqual(len(r['wave']),2)
            results=[]
            threads=[threading.Thread(target=lambda i=i:results.append(self.call('turn',key=r['key'],i=i))) for i in r['wave']]
            for t in threads:t.start()
            for t in threads:t.join(15)
        self.assertEqual(sorted(x['at'] for x in results),[1,2])
        self.assertEqual(sum('wave' in x for x in results),1)
        self.assertEqual({m['i'] for m in a.history(self.k)[1:]},set(r['wave']))
    def test_one_failure_keeps_the_table_talking(self):
        with patch.object(a,'infer',side_effect=[ValueError('model_timeout'),'Ben varım','Sence?']):
            r=self.call('send',t='Konuşun')
            first=self.call('turn',key=r['key'])
            self.assertEqual(first['failed'],r['wave'][0])
            self.assertTrue(first['error'])
            closer=self.call('turn',key=r['key'])['next']
            self.assertNotEqual(closer,r['wave'][0])
            self.call('turn',key=r['key'])
        self.assertEqual(len(a.history(self.k)),3)
        with patch.object(a,'infer',side_effect=ValueError('model_failed')):
            r=self.call('send',t='Konuşun')
            self.assertIn('failed',self.call('turn',key=r['key']))
            with self.assertRaisesRegex(ValueError,'model_failed'):self.call('turn',key=r['key'])
        self.assertNotIn(self.k,a.RUN)
    def test_only_emojis_still_gets_an_answer(self):
        with patch.object(a,'infer',side_effect=['👍','😂','Sence ilk adım ne?']):
            r=self.call('send',t='Konuşun')
            self.call('turn',key=r['key'])
            self.assertEqual(len(self.call('turn',key=r['key'])['wave']),1)
            self.assertNotIn('next',self.call('turn',key=r['key']))
        self.assertEqual([m['t'] for m in a.history(self.k)],['Konuşun','Sence ilk adım ne?'])
    def test_deleting_a_file_only_stops_a_round_that_uses_it(self):
        old = a.documents.upload(a.DATA, self.k, 'eski.txt', 'ZXNraSBub3RsYXI=')['id']
        self.call('send', t='Konuşun')
        new = a.documents.upload(a.DATA, self.k, 'yeni.txt', 'eWVuaSBub3RsYXI=')['id']
        self.call('doc_delete', doc=new)
        self.assertIn(self.k, a.RUN)
        self.call('doc_delete', doc=old)
        self.assertNotIn(self.k, a.RUN)

    def test_quiet_characters_come_first(self):
        messages=[dict(i=9,t='x',q=None),dict(i=-1,t='diğerlerinin fikirleri neler',q=None)]
        for _ in range(20):self.assertNotIn(9,a.pick([9,0,7],messages,2))
    def test_sources_only_on_request(self):
        text='Sponsor sonra gelsin (gemini_ai.pdf, s. 3, 6; diğer dosya.md, s. 7). Plan (iki adım) net (s. 4).'
        for ask in ('kaynağı ne?','bunu nereden çıkardın','hangi sayfada','nerede yazıyor','source?'):self.assertTrue(a.wants_sources(ask),ask)
        for chat in ('sizce nereden başlayalım?','sayfayı açtım','nerede buluşalım'):self.assertFalse(a.wants_sources(chat),chat)
        self.assertEqual(a.drop_citations(text),'Sponsor sonra gelsin. Plan (iki adım) net.')
        with patch.object(a,'infer',return_value=text) as model:
            r=self.call('send',t='@Atlas ne dersin?');self.assertNotIn('.pdf',self.call('turn',key=r['key'])['m']['t'])
            self.assertIn('Dosya adı, sayfa numarası veya kaynak yazma',model.call_args.args[1])
            r=self.call('send',t='@Atlas kaynağın ne?');self.assertIn('gemini_ai.pdf',self.call('turn',key=r['key'])['m']['t'])
    def test_table_remembers_files_and_old_messages(self):
        import base64
        text='Kulübün hedefi Türkçe modelleri sınamak. '*60+'Bütçe kodu MAVI42.'
        doc=self.call('doc_upload',name='plan.md',data=base64.b64encode(text.encode()).decode())
        with patch.object(a,'memory_models',return_value=['codex']),patch.object(a,'infer',return_value='OZET: Türkçe model kulübü') as model:
            a.remember(self.k);a.remember(self.k)
            self.assertEqual(model.call_count,1)
            for n in range(30):a.append(self.k,-1,f'mesaj {n}')
            model.return_value='NOT: kullanıcı kulüp kuruyor'
            a.remember(self.k);a.remember(self.k)
            self.assertEqual(model.call_count,2)
            self.assertIn('mesaj 13',model.call_args.args[1]);self.assertNotIn('mesaj 14',model.call_args.args[1])
        with patch.object(a,'infer',return_value='tamam') as model:
            r=self.call('send',t='@Atlas naber');self.call('turn',key=r['key'])
            request=model.call_args.args[1]
            self.assertIn('OZET: Türkçe model kulübü',request);self.assertIn('NOT: kullanıcı',request)
            self.assertNotIn('MAVI42',request)
            r=self.call('send',t='@Sokrates bütçe kodu neydi');self.call('turn',key=r['key'])
            self.assertIn('MAVI42',model.call_args.args[1])
            self.call('doc_delete',doc=doc['id'])
            self.assertEqual(a.documents.digests(a.DATA,self.k),{})
    def test_readable_pages_are_not_inspected_as_images(self):
        page=dict(key='a'*64,name='tarama.pdf',page=1,data=b'jpeg',text_chars=2000)
        docs=[dict(id='d',name='tarama.pdf',pages=1,chars=2000,visual_count=1)]
        with patch.object(a.documents,'list_docs',return_value=docs),patch.object(a.documents,'context',return_value='metin'), \
                patch.object(a.documents,'visuals',side_effect=lambda *_:[dict(page)]),patch.object(a,'get_analysis',return_value=None), \
                patch.object(a,'save_analysis'),patch.dict(a.state,models=['claude:sonnet']*len(a.state['models'])), \
                patch.object(a,'infer',return_value='yanıt') as model:
            r=self.call('send',t='@Atlas bunu tartışalım',docs=['d']);self.call('turn',key=r['key'])
            self.assertEqual(model.call_count,1)
            r=self.call('send',t='@Atlas grafik ne diyor',docs=['d']);self.call('turn',key=r['key'])
            self.assertEqual(model.call_count,3)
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
                # 3 was the old default, so it becomes automatic (0). A length someone chose stays.
                self.assertEqual(store.get_state()['groups'], [dict(settings['groups'][0], limit=0)])
                changed = store.get_state()
                changed['groups'][0]['limit'] = 3
                store.save_state(changed)
                self.assertEqual(store.get_state()['groups'][0]['limit'], 3)
                self.assertEqual(store.get_state()['models'], settings['models'])
                self.assertEqual(json.loads(settings_path.read_text(encoding='utf-8')), settings)
                self.assertEqual(old.execute('SELECT count(*) FROM messages').fetchone()[0], 4)
                archives = list((data / 'legacy-backups').iterdir())
                self.assertEqual(len(archives), 1)
                with closing(sqlite3.connect(archives[0] / 'agora.db')) as backup:
                    self.assertEqual(backup.execute('SELECT count(*) FROM messages').fetchone()[0], 4)
                self.assertEqual(Store(data).history('existing'), [first, second])
                self.assertEqual(len(list((data / 'legacy-backups').iterdir())), 1)

    def test_notification_choice_is_saved(self):
        self.assertTrue(a.api('preferences', {'notify': True})['notify'])
        self.assertTrue(a.STORE.get_state()['notify'])
        with self.assertRaises(ValueError):
            a.api('preferences', {'notify': 'yes'})
        a.api('preferences', {'notify': False})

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

class GroupFeelTests(unittest.TestCase):
    """Reactions, double bubbles, votes, unread counts and cutting in."""
    def setUp(self):
        self.k=a.api('create',dict(name='Grup',ids=[9,0,7]))['id']
        self.call('mode',auto=True,limit=4)
        order=patch.object(a,'pick',side_effect=lambda ids,messages,count:[i for i in (7,0,9) if i in ids][:count])
        order.start();self.addCleanup(order.stop)
    def call(self,op,**args):
        return a.api(op,dict(id=self.k,**args))
    def solo(self,answer,text='@Atlas ne dersin?',**args):
        with patch.object(a,'infer',return_value=answer) as model:
            r=self.call('send',t=text,**args)
            return self.call('turn',key=r['key']),model.call_args.args[1]
    def test_markers_never_reach_the_message(self):
        for raw,text in (('Olur.\nREACT: 👍 Atlas\nNEXT: Nova','Olur.'),('Olur. NEXT: Atlas','Olur.'),
                         ('**REACT:** 😂 Atlas NEXT: DUR','') ,('NEXT:\nAtlas\nOlur mu dersin, bence zor',"Olur mu dersin, bence zor"),
                         ('REACT: 🔥 Atlas\nTamam','Tamam'),('react 👍\nTamam','Tamam'),('Tamam\n`next: Atlas`','Tamam'),
                         ('React: the library is fine','React: the library is fine')):
            self.assertEqual(a.split_markers(raw)[0],text,raw)
    def test_reaction_targets(self):
        seen=[dict(i=9,t='a'),dict(i=-1,t='b'),dict(i=0,t='c'),dict(i=9,t='d'),dict(i=7,t='e')]
        read=lambda value,speaker=7:a.read_reaction([value],seen,speaker)
        self.assertEqual(read('😂 Atlas'),('😂',3))
        self.assertEqual(read('❤ @Kullanıcı'),('❤️',1))
        self.assertEqual(read('👍'),('👍',3))
        for bad in ('🔥 Atlas','👍 Karpathy','👍 Kimse','Atlas 👍','çok iyi 👍 Atlas'):self.assertIsNone(read(bad),bad)
        self.assertIsNone(a.read_reaction(['👍 Atlas'],[dict(i=9,t='x')]+[dict(i=-1,t='y')]*a.RECENT,7))
    def test_character_reacts_with_a_message(self):
        result,request=self.solo('Katılıyorum.\nREACT: ❤ Kullanıcı')
        self.assertIn('REACT:',request)
        self.assertEqual(result['m']['t'],'Katılıyorum.')
        self.assertEqual(result['reactions'],[dict(at=0,r={'❤️':[9]})])
        self.assertEqual(result['ms'],[dict(at=1,m=result['m'])])
        self.assertEqual(self.call('history')[0]['r'],{'❤️':[9]})
        result,request=self.solo('Olur.\nREACT: 👍 Kullanıcı')
        self.assertNotIn('REACT:',request)
        self.assertEqual((result['m']['t'],result['reactions']),('Olur.',[]))
    def test_emoji_only_replaces_pass(self):
        with patch.object(a,'infer',side_effect=['Bir\nNEXT: Atlas','İki\nNEXT: Karpathy','Üç\nNEXT: Karpathy','REACT: 😂 Atlas','Sence?']):
            self.call('mode',auto=True,limit=6)
            r=self.call('send',t='Fikir?')
            for _ in range(3):last=self.call('turn',key=r['key'])
            self.assertEqual(last['next'],7)
            result=self.call('turn',key=r['key'])
            self.assertEqual((result['ms'],result['reactions']),([],[dict(at=2,r={'😂':[7]})]))
            self.assertNotIn('m',result)
            self.assertNotIn('next',self.call('turn',key=r['key']))
        self.assertEqual([m['t'] for m in self.call('history')],['Fikir?','Bir','İki','Üç','Sence?'])
        result,_=self.solo('👍')
        self.assertEqual(result['ms'],[]);self.assertEqual(result['reactions'][0]['r'],{'👍':[9]})
    def test_user_reactions(self):
        self.solo('Merhaba')
        self.assertEqual(self.call('react',at=1,e='👍'),dict(at=1,r={'👍':[-1]}))
        self.assertIn('Atlas: Merhaba [Kullanıcı: 👍]',a.prompt(0,a.history(self.k),False))
        self.assertEqual(self.call('react',at=1,e='❤'),dict(at=1,r={'❤️':[-1]}))
        self.assertEqual(self.call('react',at=1,e='❤️'),dict(at=1,r={}))
        self.assertNotIn('r',self.call('history')[1])
        for bad in (dict(at=2,e='👍'),dict(at=-1,e='👍'),dict(at=True,e='👍'),dict(at=1,e='🔥'),dict(at=1)):
            with self.assertRaises(ValueError):self.call('react',**bad)
        r=self.call('send',t='@Atlas devam');self.call('react',at=1,e='👍')
        self.assertEqual(a.RUN[self.k]['key'],r['key'])
    def test_parallel_turns_with_reactions(self):
        import threading
        both=threading.Barrier(3,timeout=10)
        def write(*args,**kwargs):
            both.wait()
            free=[]
            probe=threading.Thread(target=lambda:free.append(a.LOCK.acquire(timeout=5) and (a.LOCK.release() or True)))
            probe.start();probe.join(6)
            assert free==[True]
            return f'fikir {threading.get_ident()}\nREACT: 👍 Kullanıcı'
        with patch.object(a,'infer',write):
            r=self.call('send',t='Konuşun');results=[]
            a.RUN[self.k]['limit']=10
            threads=[threading.Thread(target=lambda i=i:results.append(self.call('turn',key=r['key'],i=i))) for i in r['wave']]
            for t in threads:t.start()
            for t in threads:t.join(15)
        h=self.call('history')
        self.assertEqual(sorted(x['at'] for x in results),[1,2,3])
        self.assertEqual(sorted(h[0]['r']['👍']),[0,7,9])
        self.assertEqual(max((x['reactions'][0]['r']['👍'] for x in results),key=len),h[0]['r']['👍'])
    def test_reactions_with_messages_are_capped(self):
        with patch.object(a,'infer',side_effect=[f'{n}\nREACT: 👍 Kullanıcı' for n in range(3)]):
            r=self.call('send',t='Konuşun')
            runs=[]
            with a.LOCK:
                for i in r['wave']:runs.append(a.run_api('turn',dict(id=self.k,key=r['key'],i=i)))
            for turn in runs:a.perform_turn(*turn)
        self.assertEqual(self.call('history')[0]['r'],{'👍':[7,9]})
    def test_a_round_answers_first_and_doubts_at_most_once(self):
        # 0 Sokrates and 5 Diogenes are written to question and object.
        self.assertTrue(a.is_doubter(0) and a.is_doubter(5) and not a.is_doubter(7))
        self.assertEqual(a.assign_jobs([0,5,9,7],3),([9,7,0],{9:'answer',7:'build',0:'doubt'}))
        self.assertEqual(a.assign_jobs([5,9,7],2),([9,7],{9:'answer',7:'build'}))
        self.assertEqual(a.assign_jobs([9,7,8],3)[1],{9:'answer',7:'build',8:'doubt'})
        self.assertEqual(a.assign_jobs([0,5],2),([0,5],{}))
        self.assertEqual(a.assign_jobs([0,9],1),([0],{}))
        with patch.object(a,'infer',return_value='Olur.\nNEXT: Karpathy') as model:
            self.call('mode',auto=True,limit=6)
            r=self.call('send',t='Neden uzak?')
            for _ in range(4):self.call('turn',key=r['key'])
        asked=[c.args[1] for c in model.call_args_list]
        self.assertIn('ilk ve asıl cevabı sen',asked[0])
        self.assertIn('bir adım büyüt',asked[1])
        self.assertIn('zayıf noktayı',asked[2])
        self.assertIn('Yeni itiraz açma',asked[3])
        self.assertIn('elinde kalacak',a.discussion(7,[7,9],'close'))
    def test_replies_quote_who_they_answer(self):
        seen=[dict(i=-1,t='?'),dict(i=9,t='bir'),dict(i=0,t='iki'),dict(i=7,t='üç')]
        quote=lambda text:a.quoted_message(text,seen,8)
        self.assertEqual([quote('Atlas haklı, Sokrates değil'),quote('Sokrates, olur'),quote('Karpathy, olur'),quote('Bence olur')],[1,2,None,None])
    def test_user_is_not_called_user(self):
        for said,kept in (('Kullanıcı, istersen dene.','İstersen dene.'),('Kullanıcı arayüzü zor.','Kullanıcı arayüzü zor.')):
            self.assertEqual(self.solo(said)[0]['m']['t'],kept)
    def test_people_in_files_are_not_the_user(self):
        messages=[dict(i=-1,t='Merhaba',q=None,ts=1)]
        for language,rule in (('tr','kullanıcıya onların adıyla seslenme'),('en','Never call the user by such a name')):
            with patch.dict(a.state,language=language):
                self.assertIn(rule,a.prompt(0,messages,False))
    def test_chosen_limit_is_never_exceeded(self):
        for limit in range(2,11):
            self.call('mode',auto=True,limit=limit)
            before=len(self.call('history'))
            with patch.object(a,'infer',side_effect=lambda *x,**y:f'{uuid4().hex} ||| {uuid4().hex}\nNEXT: Atlas, Nova'):
                r=self.call('send',t='Fikir tartışalım mı?')
                while 'key' in r and self.k in a.RUN:self.call('turn',key=r['key'])
            self.assertLessEqual(len(self.call('history'))-before-1,limit)
    def test_automatic_length_follows_the_message(self):
        group=dict(ids=list(range(10)),limit=0)
        size=lambda text,**x:a.round_limit(group,text,**x)
        self.assertEqual([size('teşekkürler'),size('Selam!'),size('film izleyelim'),size('sence hangisi daha iyi olur'),size('bu fikri tartışalım, nasıl büyütürüz?')],[1,1,3,4,6])
        self.assertEqual(size('nasıl '*50,docs=True),8)
        self.assertEqual(a.round_limit(dict(ids=[0,1],limit=0),'nasıl '*50),4)
        self.assertEqual(a.round_limit(dict(ids=[0,1],limit=9),'selam'),9)
    def test_automatic_round_ends_when_openers_are_done(self):
        self.call('mode',auto=True,limit=0)
        with patch.object(a,'infer',side_effect=['Bir\nNEXT: DUR','İki\nNEXT: DUR','Üç\nNEXT: DUR','Sence?']):
            r=self.call('send',t='Bu fikri nasıl tartışalım?')
            while self.k in a.RUN:self.call('turn',key=r['key'])
        self.assertEqual([m['t'] for m in self.call('history')][-1],'Sence?')
        self.assertEqual(len(self.call('history')),5)
    def test_double_bubble_is_one_turn(self):
        self.call('mode',auto=True,limit=5)
        with patch.object(a,'infer',side_effect=['Yok ya ||| zor iş bu\nNEXT: DUR','Bir ||| iki','Üç','Sence?']) as model:
            r=self.call('send',t='Fikir?')
            first=self.call('turn',key=r['key'])
            self.assertIn('|||',model.call_args.args[1])
            self.assertEqual([(x['at'],x['m']['t'],x['m'].get('more')) for x in first['ms']],[(1,'Yok ya',None),(2,'zor iş bu',True)])
            self.assertEqual((first['at'],first['m']),(1,first['ms'][0]['m']))
            self.assertEqual(self.call('turn',key=r['key'])['m']['t'],'Bir iki')
            self.assertNotIn('|||',model.call_args.args[1])
            self.assertEqual(len(self.call('turn',key=r['key'])['wave']),1)
            self.assertNotIn('next',self.call('turn',key=r['key']))
            self.assertIn('Bu turu sen kapatıyorsun',model.call_args.args[1])
        self.assertEqual(len(self.call('history')),6)
    def test_vote(self):
        answers={9:'VOTE: evet\nUcuz ve hızlı.',0:'VOTE: Evet.\nDenemeden bilemeyiz.',7:'Kararsızım aslında'}
        with patch.object(a,'infer',side_effect=lambda model,request,*_:answers[next(i for i in answers if f"yaz: {a.character_name(i)} " in request)]) as model:
            r=self.call('send',t='/oyla @Atlas Yapalım mı?')
            self.assertEqual((r['kind'],r['wave']),('vote',[9,0,7]))
            results=[self.call('turn',key=r['key']) for _ in range(3)]
        self.assertEqual([x['m'].get('vote') for x in results],['Evet','Evet',None])
        self.assertEqual([x['m']['t'] for x in results],['Ucuz ve hızlı.','Denemeden bilemeyiz.','Kararsızım aslında'])
        self.assertNotIn('next',results[-1]);self.assertNotIn(self.k,a.RUN)
        for request in (c.args[1] for c in model.call_args_list):
            self.assertNotIn('/oyla',request);self.assertNotIn('NEXT:',request);self.assertNotIn('Ucuz',request)
            self.assertIn('en fazla 12 kelimelik',request)
        _,request=self.solo('Tamam')
        self.assertIn('(oy: Evet)',request)
        self.assertEqual(self.call('send',t='selam')['kind'],'chat')
    def test_vote_without_a_question(self):
        with self.assertRaisesRegex(ValueError,'vote_empty'):self.call('send',t='/vote')
        self.assertEqual(self.call('history'),[])
        self.solo('Kırmızı mı mavi mi?')
        with patch.object(a,'infer',return_value='VOTE: Mavi') as model:
            r=self.call('send',t='/oyla');turn=self.call('turn',key=r['key'])
        self.assertIn('Soru yazılmadı',model.call_args.args[1])
        self.assertEqual((turn['m']['t'],turn['m']['vote']),('Mavi','Mavi'))
        self.assertEqual(self.call('send',t='/oyla',q=1)['kind'],'vote')
        self.assertEqual(self.call('continue')['kind'],'vote')
    def test_vote_labels(self):
        for raw,expected in (('VOTE: **Evet**\nneden','neden|Evet'),('OY: hayır\nzor','zor|Hayır'),('VOTE: istanbul\nx','x|İstanbul'),
                             ('VOTE: Evet, çünkü bence çok ucuz','çünkü bence çok ucuz|Evet'),('VOTE:\nEvet\nucuz','ucuz|Evet'),
                             ('VOTE: bence buna hiç gerek yok\nyok','bence buna hiç gerek yok\nyok|None'),('Bilmem','Bilmem|None')):
            self.assertEqual('|'.join(map(str,a.read_vote(raw,'tr'))),expected,raw)
        self.assertEqual(a.read_vote('VOTE: MAVİ\nx','tr',['Mavi'])[1],'Mavi')
    def test_overview_and_seen(self):
        mine=lambda:a.api('overview',{})['groups'][self.k]
        self.assertEqual(mine(),dict(count=0,unread=0,last=None))
        with patch.object(a,'infer',return_value='Selam ||| naber'):
            r=self.call('send',t='@Atlas selam');self.assertEqual(mine()['unread'],0);self.call('turn',key=r['key'])
        view=mine();self.assertEqual((view['count'],view['unread']),(3,2));self.assertEqual(set(view['last']),{'i','t','ts'})
        self.assertEqual(self.call('seen',count=2),{});self.assertEqual(mine()['unread'],1)
        self.call('seen',count=99);self.call('seen',count=1);self.assertEqual(mine()['unread'],0);self.assertEqual(mine()['last']['t'],'naber')
        a.append(self.k,9,'yeni');self.assertEqual(mine()['unread'],1)
        for bad in (-1,True,None):
            with self.assertRaises(ValueError):self.call('seen',count=bad)
    def test_upgrade_starts_out_read(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(Path(folder))
            store.append('g',dict(i=9,t='eski',q=None,ts=1),dict(i=9,t='eski 2',q=None,ts=2))
            with store.connection() as conn:conn.execute('DROP TABLE seen')
            store=Store(Path(folder));self.assertEqual(store.overview(['g'])['g']['unread'],0)
            store.append('g',dict(i=9,t='yeni',q=None,ts=3))
            self.assertEqual(Store(Path(folder)).overview(['g'])['g']['unread'],1)
    def test_cutting_in(self):
        import threading
        writing,release=threading.Event(),threading.Event()
        def slow(model,request,k,run,images=None):
            if run['key']==first['key'] and run['n']:
                writing.set();release.wait(10)
                return 'geç kaldım\nREACT: 👎 Kullanıcı'
            return 'erken fikir' if run['key']==first['key'] else 'yeni konu'
        with patch.object(a,'infer',side_effect=slow) as model:
            first=self.call('send',t='Eski konu');self.call('turn',key=first['key'])
            late=[];thread=threading.Thread(target=lambda:late.append(self.call('turn',key=first['key'])));thread.start()
            self.assertTrue(writing.wait(10))
            second=self.call('send',t='Bir dakika, bütçe ne olacak?')
            release.set();thread.join(10)
            self.assertEqual(late,[{}])
            self.assertEqual([m['t'] for m in self.call('history')],['Eski konu','erken fikir','Bir dakika, bütçe ne olacak?'])
            self.assertNotIn('👎',str(self.call('history')))
            self.assertEqual(self.call('turn',key=first['key']),{})
            self.call('turn',key=second['key']);request=model.call_args.args[1]
            for part in ('erken fikir','bütçe ne olacak','araya girdi'):self.assertIn(part,request)
            third=self.call('send',t='Bir de şu var');self.call('send',t='ve şu');r=a.RUN[self.k]
            self.assertEqual(r['interrupted'],dict(spoken=False));self.call('stop')
            r=self.call('send',t='Yeni');self.call('turn',key=r['key']);self.assertNotIn('araya girdi',model.call_args.args[1])
    def test_cutting_in_kills_the_process(self):
        import sys,threading,time
        a.api('model',dict(i=9,model='codex'));self.addCleanup(a.api,'model',dict(i=9,model=None))
        with patch.object(providers,'command',return_value=[sys.executable,'-c','import time;time.sleep(60)']),patch.object(providers,'signed_in',return_value=True):
            r=self.call('send',t='@Atlas uzun iş');run=a.RUN[self.k];late=[]
            thread=threading.Thread(target=lambda:late.append(self.call('turn',key=r['key'])));thread.start()
            end=time.time()+15
            while not (run.get('slots') and run['slots'][0].get('proc')) and time.time()<end:time.sleep(.02)
            process=run['slots'][0]['proc'];self.assertIsNone(process.poll())
            self.call('send',t='@Atlas boşver');thread.join(10)
            self.assertIsNotNone(process.poll());self.assertEqual(late,[{}])
        self.call('stop')
    def test_stop_drops_late_emoji(self):
        r=self.call('send',t='@Atlas x')
        with patch.object(a,'infer',lambda *_:(self.call('stop'),'👍')[1]):self.assertEqual(self.call('turn',key=r['key']),{})
        self.assertNotIn('r',self.call('history')[0])
    def test_prompts_stay_short_and_bilingual(self):
        a.append(self.k,-1,'/oyla');h=a.history(self.k)
        self.assertIn('Kullanıcı: (oylama istedi)',a.prompt(9,h,False))
        for language in ('tr','en'):
            a.api('preferences',dict(language=language));self.addCleanup(a.api,'preferences',dict(language='tr'))
            for stage in ('open','react','close','vote'):
                request=a.prompt(9,h,stage=='react',stage,{'react','bubble'} if stage in ('open','react') else ())
                self.assertLess(len(request)-len(a.state['characters'][9]['prompt']),1700,(language,stage))


class RememberTests(unittest.TestCase):
    def setUp(self):
        import base64
        self.k=a.api('create',dict(name='Hafıza',ids=[9,0]))['id']
        self.doc=a.api('doc_upload',dict(id=self.k,name='plan.md',data=base64.b64encode(('Uzun bir plan. '*200).encode()).decode()))['id']
        models=patch.object(a,'memory_models',return_value=['codex']);models.start();self.addCleanup(models.stop)
    def test_aliases_are_saved(self):
        with patch.object(a,'infer',return_value='ham'),patch.object(a.shared,'split_digest',return_value=('Özet',{'plan':['taslak']}),create=True), \
                patch.object(a.documents,'save_digest') as save:
            a.remember(self.k)
        self.assertEqual(save.call_args.args[1:],(self.k,self.doc,'Özet',{'plan':['taslak']}))
    def test_forgotten_summary_stays_forgotten(self):
        with patch.object(a.documents,'digests',return_value={self.doc:''}),patch.object(a,'infer',return_value='olur') as model:
            a.remember(self.k);self.assertEqual(model.call_count,0)
            r=a.api('send',dict(id=self.k,t='@Atlas naber'));a.api('turn',dict(id=self.k,key=r['key']))
            self.assertIn('- plan.md\n',model.call_args.args[1])
    def test_edits_during_a_summary_win(self):
        for edit in ('Benim özetim',''):
            store={}
            with patch.object(a.documents,'digests',side_effect=lambda *_:dict(store)),patch.object(a.documents,'save_digest') as save, \
                    patch.object(a,'infer',side_effect=lambda *_:store.update({self.doc:edit}) or 'Modelin özeti'):
                a.remember(self.k)
            save.assert_not_called()
        grown=[dict(id=self.doc,name='plan.md',chars=9999)]
        with patch.object(a.documents,'list_docs',side_effect=[[dict(grown[0],chars=5000)],grown]),patch.object(a.documents,'save_digest') as save, \
                patch.object(a,'infer',return_value='Eski metnin özeti'):
            a.remember(self.k)
        save.assert_not_called()
        for n in range(30):a.append(self.k,-1,f'mesaj {n}')
        def edited(*_):
            a.STORE.save_notes(self.k,0,'Benim notum')
            return 'Modelin notu'
        with patch.object(a.documents,'digests',return_value={self.doc:'x'}),patch.object(a,'infer',side_effect=edited):
            a.remember(self.k);self.assertEqual(a.STORE.notes(self.k),(0,'Benim notum'))
        self.assertNotIn(self.k,a.JOBS)


if __name__=='__main__':unittest.main()
