"""Synthetic sessions and metadata. Never open devices, services or real profiles."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import handsfree as h
import larp_link as link
import standby
import voice_result as result


class Progress(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(link, 'LINK', Path(tmp)/'link'))
        t = self.t = Mock()
        t.sid = 'ses_demo01'
        t.turn_id = 'msg_first'
        t.record = dict(id=t.sid, mode=3)
        link.write(link.LINK, t.record)
        t.label = 'Example'
        t.info = dict(time=dict(updated=1))
        t.busy.return_value = True
        t.pending.return_value = []
        self.part = dict(type='tool', name='grep', state=dict(status='running', input={'query':'private'}))
        t.get.return_value = [dict(type='assistant', content=[dict(type='text',text='private'),self.part]),
                              dict(type='user',id=t.turn_id,text='private')]
        self.enterContext(patch.object(link, 'Target', return_value=t))
        v = self.voice = h.Voice(threading.Event())
        v.working = v.verified = True
        v.watched = t.record
        self.addCleanup(v.stop.set)

    def test_status_uses_only_fixed_labels_and_current_turn(self):
        for q in ('Any progress?', "How's it going?", 'Are you still working?', 'Status update'):
            self.assertEqual(self.voice.handle(q), 'I’m searching the project.')
        self.part['name'] = 'private tool'
        self.assertEqual(h.activity(self.t), 'I’m still working on it.')
        self.part['name'] = 'read'
        self.t.turn_id = 'msg_other'
        self.assertEqual(h.activity(self.t), 'I’m still working on it.')
        self.t.send.assert_not_called()
        self.t.decide.assert_not_called()

    def test_changed_steps_only_and_result_has_priority(self):
        v = self.voice
        v.update_progress(self.t, 0)
        self.assertIn('searching', v.notice())
        v.update_progress(self.t, 0)
        self.assertEqual(v.notice(), '')
        self.part['state']['status'] = 'completed'
        v.update_progress(self.t, 0)
        v.alerts.put((0, self.t.record, 'All checks passed.'))
        self.assertEqual(v.notice(), 'All checks passed.')
        self.assertEqual(v.notice(), '')
        self.assertEqual(v.handle('Repeat that'), 'All checks passed.')
        link.write(link.LINK, dict(self.t.record,link='new'))
        self.assertIn('changed',v.handle('Repeat that'))

    def test_watcher_delays_first_hint_then_only_reports_changes(self):
        v = self.voice
        ticks = iter((5, 14.9, 15, 23, 60, 61, 104, 105))
        notices = []
        def advance(timeout):
            text = v.notice()
            if text: notices.append((clock.return_value, text))
            when = next(ticks, None)
            if when is None: return True
            clock.return_value = when
            if when >= 61: self.part['name'] = 'read'
            return False
        self.t.verify.return_value = self.t.info
        with patch.object(h.time, 'monotonic', return_value=0) as clock, \
             patch.object(v.stop, 'wait', side_effect=advance), \
             patch.object(h.threading, 'Thread', side_effect=lambda **kw: Mock(start=kw['target'])):
            v.watch(self.t)
        self.assertEqual(notices, [(15, 'I’m searching the project.'), (105, 'I’m reading the files.')])
        self.assertEqual(self.t.get.call_count, 3)

    def test_stale_status_does_not_interrupt_or_cross_tabs(self):
        v = self.voice
        with patch.object(h.time,'monotonic',return_value=10):
            v.update_progress(self.t, 0)
            self.assertEqual(v.progress_due,55)
        with patch.object(h.time,'monotonic',return_value=24):
            self.assertEqual(v.notice(), '')
        self.part['name'] = 'edit'
        v.update_progress(self.t, 0)
        link.write(link.LINK, dict(self.t.record,link='new'))
        self.assertEqual(v.notice(), '')

    def test_approval_overrides_progress_and_keeps_confirmation(self):
        v = self.voice
        v.update_progress(self.t, 0)
        request = dict(id='per_review', sessionID=self.t.sid, action='shell', resources=['private-command'])
        self.t.pending.return_value = [request]
        v.alerts.put((0, self.t.record, request))
        prompt = v.notice()
        self.assertIn('Review shell on screen', prompt)
        self.assertNotIn('private-command', prompt)
        self.assertIn('Confirm ',prompt)
        self.assertEqual(v.notice(),'')
        pending = v.pending
        self.assertIn('waiting for your decision', v.handle('Any progress?'))
        self.assertIs(v.pending, pending)
        self.assertEqual(v.handle('Repeat that'), prompt)
        self.assertIn('four digits',v.handle('yes'))
        v.verified = False
        self.assertEqual(v.handle('Repeat that'), h.LEARN)
        v.verified = True
        link.write(link.LINK, dict(self.t.record, link='new'))
        self.assertIn('no current request', v.handle('Repeat that'))
        self.assertIsNone(v.pending)
        self.t.send.assert_not_called()
        self.t.decide.assert_not_called()

    def test_status_does_not_forward_as_a_new_task(self):
        self.t.busy.return_value = False
        self.t.last.return_value = 'Fixed the parser. Next step: Try another file.'
        self.assertIn('Try another file', self.voice.handle('Any updates?'))
        self.t.send.assert_not_called()
        self.voice.verified = False
        self.t.get.reset_mock()
        self.assertIsNone(self.voice.handle('Any progress?'))
        self.t.get.assert_not_called()

    def test_summary_prioritizes_next_step_and_caveats(self):
        text = ('**Result:** Updated the parser.\n- 14 files checked.\n'
                '- The final test failed.\n## Next step\n- Restart the app.')
        summary = result.overview(text)
        self.assertIn('Updated the parser',summary)
        self.assertIn('failed',summary)
        self.assertIn('Restart the app',summary)
        self.assertNotIn('14 files',summary)
        self.assertLessEqual(len(summary),225)

    def test_summary_skips_shell_commands_and_transcripts(self):
        for text in ('Fixed it.\nNext: Run `private-command`.', 'Result: Ready.\nUser: private\nAssistant: private',
                     'Done.\n~~~python\nprivate\n~~~', 'Done.\n$ private', 'Done.\nexport VALUE=private'):
            self.assertNotIn('private', result.overview(text))
        for text in ('token=example','Confirm 2468', 'api_key: example', 'cookie=example'):
            self.assertIn('private details',result.overview(text))


class LocalBridge(unittest.TestCase):
    def setUp(self):
        # mode_for reads local-engines.json beside the service config. Keep
        # that lookup inside the fixture even on an already configured PC.
        self.config = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(link, 'config_path', return_value=self.config/'service-community.json'))
        self.api = Mock()
        self.api.label = 'local'
        self.info = dict(model=dict(providerID='ollama',id='sample:latest'),location=dict(directory='/example/demo'))
        self.registry = dict(id='ollama', activation='enabled', package='@opencode/ai/providers/openai-compatible',
                             settings=dict(provider='ollama',baseURL='http://127.0.0.1:11434/v1'))
        self.model = dict(providerID='ollama', enabled=True, id='sample:latest', modelID='sample:latest')
        self.api.req.side_effect=lambda path:self.registry if path.startswith('provider/') else [self.model]
        self.local = self.enterContext(patch.object(standby,'local_model',return_value=True))
        self.enterContext(patch.object(link,'setting',return_value='ollama'))

    def test_custom_route_requires_verified_loopback_and_unchanged_model(self):
        provider='local-auto'
        self.info['model']['providerID']=self.registry['id']=self.model['providerID']=provider
        self.registry['settings']['provider']=provider
        self.assertEqual(link.mode_for(self.info,self.api),0)
        with patch.object(link,'setting',return_value=provider),patch.object(standby,'PORT',11434):
            self.assertEqual(link.mode_for(self.info),0)
            self.assertEqual(link.mode_for(self.info,self.api),3)
            self.local.assert_called_once_with('sample:latest',11434)
            self.local.reset_mock()
            for row in (self.model,self.registry):
                for value in (dict(package='different'),dict(settings=dict(provider=provider,baseURL='https://external.invalid/v1')),
                              dict(body={'model':'changed'})):
                    with patch.dict(row,value): self.assertEqual(link.mode_for(self.info,self.api),0)
            self.local.assert_not_called()
            self.local.return_value=False
            self.assertEqual(link.mode_for(self.info,self.api),0)

    def test_explicit_provider_name_cannot_override_loopback(self):
        self.assertEqual(link.mode_for(self.info), 0)
        self.assertEqual(link.mode_for(self.info,self.api), 3)
        self.local.assert_called_once_with('sample:latest',11434)
        for call in self.api.req.call_args_list:
            self.assertIn('location%5Bdirectory%5D=%2Fexample%2Fdemo',call.args[0])
        for url in ('https://remote.invalid/', 'http://127.0.0.1:11434@other.invalid/',
                    'http://localhost:11434/v1', 'http://127.0.0.1:11435/v1', 'http://127.0.0.1:11434/proxy'):
            self.registry['settings']['baseURL']=url
            self.assertEqual(link.mode_for(self.info,self.api),0)
        self.local.assert_called_once()

    def test_side_engine_needs_a_valid_and_distinct_primary(self):
        provider='ollama-side'
        self.info['model']['providerID']=self.model['providerID']=self.registry['id']=provider
        self.registry['settings'].update(provider=provider,baseURL='http://127.0.0.1:11437/v1')
        profile=self.config/'local-engines.json'
        for primary in ({},None,{'port':11437},{'port':1023},{'port':'11436'}):
            with self.subTest(primary=primary):
                profile.write_text(json.dumps([primary,{'port':11437}]))
                self.assertEqual(link.mode_for(self.info,self.api),0)
        self.local.assert_not_called()

    def test_dual_profile_requires_the_matching_port(self):
        profile = self.config / 'local-engines.json'
        profile.write_text(json.dumps([{'name': 'First', 'port': 11436}, {'name': 'Second', 'port': 11437}]))
        for provider, port in (('ollama', 11436), ('ollama-side', 11437)):
            with self.subTest(provider=provider):
                self.info['model']['providerID'] = self.model['providerID'] = self.registry['id'] = provider
                self.registry['settings']['provider'] = provider
                self.local.reset_mock()
                self.assertEqual(link.mode_for(self.info, self.api), 0)
                self.local.assert_not_called()
                self.registry['settings']['baseURL'] = f'http://127.0.0.1:{port}/v1'
                self.assertEqual(link.mode_for(self.info, self.api), 3)
                self.local.assert_called_once_with('sample:latest', port)
        profile.unlink()
        self.local.reset_mock()
        self.assertEqual(link.mode_for(self.info, self.api), 0)
        self.local.assert_not_called()

    def test_registration_and_resolved_model_must_agree(self):
        for override in (dict(enabled=False),dict(modelID='other'),dict(settings={'baseURL':'https://remote.invalid'}),
                         dict(providerID='other'),dict(body={'model':'other'})):
            with patch.dict(self.model,override):
                self.assertEqual(link.mode_for(self.info,self.api),0)
        self.local.assert_not_called()
        self.local.return_value=False
        self.assertEqual(link.mode_for(self.info,self.api),0)
        self.api.req.side_effect=link.Problem('unavailable')
        self.assertEqual(link.mode_for(self.info,self.api),0)

    def test_same_session_switch_invalidates_old_record(self):
        info=dict(self.info,id='ses_demo01',time={})
        self.api.req.side_effect=lambda path:info if path.startswith('session/') else (
            self.registry if path.startswith('provider/') else [self.model])
        with patch.object(link,'API',return_value=self.api):
            t=link.Target(link.record(info,3))
            for provider,model in (('ollama','changed'), ('other','sample:latest')):
                info['model']=dict(providerID=provider,id=model)
                with self.assertRaises(link.Problem):t.send('unsent')
                with self.assertRaises(link.Problem):t.decide({'id':'per_demo01'},'once')
            self.assertTrue(all(len(c.args)==1 for c in self.api.req.call_args_list))

    def test_service_match_by_real_executable_user_and_socket(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        program=root/'larpcode-community'
        program.touch()
        def process(path=program,uid=os.getuid(),port=9876):
            p=Mock()
            p.info={'name':program.name[:15]}
            p.exe.return_value=str(path)
            p.uids.return_value.real=uid
            p.net_connections.return_value=[Mock(status='LISTEN',laddr=('127.0.0.1',port))]
            return p
        good=process()
        others=[process(root),process(uid=os.getuid()+1),process(port=9877)]
        cli=Mock(stdout='http://127.0.0.1:9876',returncode=0)
        with patch.multiple(link,PROGRAM=program,DOC=root),patch.object(link.sp,'run',return_value=cli), \
             patch.object(link.psutil,'process_iter',return_value=others+[good]) as candidates:
            self.assertIs(link.API(3).server,good)
            candidates.return_value=others
            with self.assertRaises(link.Problem):link.API(3)


class DedicatedChat(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(link,LINK=root/'link',DEFAULT=root/'saved',DOC=root))
        self.model=dict(providerID='ollama',id='sample:latest')
        self.info=dict(id='ses_demo01',model=dict(self.model,variant='default'),
                       location={'directory':str(root)},time={})
        saved=link.record(self.info,3)
        link.write(link.DEFAULT,saved)
        link.write(link.LINK,saved)
        self.start=(link.DEFAULT.read_bytes(),link.LINK.read_bytes())
        self.enterContext(patch.object(link,'setting',side_effect={
            'local_provider':self.model['providerID'],'local_model':self.model['id']}.__getitem__))
        self.api=self.enterContext(patch.object(link,'API')).return_value
        self.api.label='local'
        self.api.req.side_effect=self.request
        self.mode=self.enterContext(patch.object(link,'mode_for',return_value=3))
        self.created=[]
        self.active=[]
        self.permissions=[]

    def request(self,path,data=None):
        if path=='session':
            self.created.append(dict(data,id='ses_new001',time={}))
            return self.created[-1]
        if path=='session/active':return self.active
        if path.endswith('/inbox'):return []
        if path.endswith('/permission'):return self.permissions
        if path=='session/ses_demo01':return self.info
        if path=='session/ses_new001':return self.created[-1]
        raise AssertionError(path)

    def test_reuse_rotates_only_the_link_and_reports_actual_nonce(self):
        t=link.home_chat()
        self.assertEqual(self.created,[])
        self.assertEqual(link.DEFAULT.read_bytes(),self.start[0])
        self.assertNotEqual(link.LINK.read_bytes(),self.start[1])
        self.assertEqual(t.record,json.loads(link.LINK.read_text()))

    def test_new_home_preserves_switched_history(self):
        self.info.update(model=dict(providerID='other',id='elsewhere'),title='Existing',messages=['private'])
        fresh=link.home_chat()
        self.assertEqual(fresh.sid,'ses_new001')
        self.assertEqual(fresh.record['model'],self.model)
        self.assertEqual(fresh.info['permissions'],link.voice_rules())
        self.assertNotIn('messages',self.created[0])
        self.assertEqual(self.info['title'],'Existing')
        self.assertEqual(self.info['model']['providerID'],'other')
        self.assertEqual(link.home_chat().sid,fresh.sid)
        self.assertEqual(len(self.created),1)

    def test_busy_pending_or_unverified_never_replaces_link(self):
        self.active.append(self.info['id'])
        with self.assertRaises(link.Problem):link.home_chat()
        self.active.clear()
        self.permissions.append(dict(sessionID=self.info['id']))
        with self.assertRaises(link.Problem):link.home_chat()
        self.permissions.clear()
        self.info['model']=dict(providerID='ollama',id='different')
        self.mode.return_value=0
        with self.assertRaises(link.Problem):link.home_chat()
        self.assertEqual(self.created,[])
        self.assertEqual((link.DEFAULT.read_bytes(),link.LINK.read_bytes()),self.start)


class Metadata(unittest.TestCase):
    def test_remote_tags_or_show_data_never_send_text(self):
        tag=dict(name='sample:latest',model='sample:latest',size=12)
        details=dict(capabilities=['completion'])
        for tags,info,allowed in (([tag],details,True),([dict(tag,remote_model='other')],details,False),
                                  ([tag],dict(details,remote_host='remote.invalid'),False),
                                  ([],details,False),([tag],dict(capabilities=[]),False)):
            with patch.object(standby.http.client,'HTTPConnection') as connect:
                client=connect.return_value
                response=client.getresponse.return_value
                response.status=200
                response.read.side_effect=[json.dumps({'models':tags}).encode(),json.dumps(info).encode()]
                self.assertEqual(standby.local_model('sample:latest',11434),allowed)
                self.assertTrue(all(call.args[0]=='127.0.0.1' for call in connect.call_args_list))
                self.assertTrue(all(c.args[1] in ('/api/tags','/api/show') for c in client.request.call_args_list))
        with patch.object(standby.http.client,'HTTPConnection') as connect:
            for name in ('sample:cloud','sample:16b-cloud','other/cloud:latest'):
                self.assertFalse(standby.local_model(name,11434))
            connect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
