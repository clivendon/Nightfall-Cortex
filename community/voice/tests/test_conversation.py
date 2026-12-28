"""Run the same verified speech path without a device or a live account."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import engine
import handsfree
import larp_link as link


class Conversation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.multiple(link, LINK=Path(tmp.name)/'linked',
                                        DEFAULT=Path(tmp.name)/'default'))
        self.t = t = Mock()
        t.mode = 3
        t.label = 'Local'
        t.record = {'mode': 3, 'id': 'ses_example', 'directory': str(link.DOC),
                    'model': {'providerID':'example', 'id':'example'}}
        t.sid = t.record['id']
        t.info = {'time': {'updated': 1}, 'agent':'build', 'permissions':link.voice_rules()}
        t.pending.return_value = []
        t.busy.return_value = False
        link.write(link.LINK, t.record)
        link.write(link.DEFAULT, t.record)
        self.enterContext(patch.object(link, 'Target', return_value=t))
        self.enterContext(patch.object(link, 'setting', return_value=True))
        self.enterContext(patch.object(engine.standby.manager, 'chat',
                                       side_effect=AssertionError('Unexpected classifier or fallback')))
        self.enterContext(patch.object(engine.standby,'game_reserved',return_value=False))
        self.v = handsfree.Voice(threading.Event())
        self.v.verified = True
        self.v.watch = Mock()

    def test_gpu_work_is_not_a_measurement(self):
        with patch('app_usage._cards',return_value={0:('5080',1024,16000,14976,12,55)}):
            for phrase in ('Use the 5080 to look over the current project', 'Use the 5080',
                           'use both GPUs to review the project','can you review this code using the 5080'):
                self.t.send.reset_mock()
                self.assertIsNone(self.v.handle(phrase))
                self.assertIn('on it',engine.answer(phrase,[],self.v))
                self.t.send.assert_called_once_with(phrase)
            self.t.send.reset_mock()
            self.assertIn('12% busy',engine.answer('How busy is the 5080?',[],self.v))
            self.t.send.assert_not_called()

    def test_ordinary_request_reaches_tools(self):
        question = 'My headphones keep cutting out. Can you check what happened?'
        self.assertIsNone(self.v.handle(question))
        self.assertIn('on it', engine.answer(question,[],self.v))
        self.t.send.assert_called_once_with(question)
        self.v.watch.assert_called_once_with(self.t)

    def test_local_follow_up_and_cloud_boundary(self):
        context = [dict(role='user', content='What is using the most RAM?'),
                   dict(role='assistant',content='Example is using 3 GiB of RAM.')]
        engine.answer('Why is it doing that?',context.copy(), self.v)
        self.assertIn('Example is using', self.t.send.call_args.args[0])
        self.t.mode = 0
        self.t.send.reset_mock()
        self.assertIn('Confirm ', engine.answer('Why is it doing that?',context.copy(), self.v))
        self.assertNotIn('Example', self.v.pending.payload)
        self.t.send.assert_not_called()

    def test_no_unverified_dispatch_and_no_duplicate_task(self):
        self.v.verified = False
        self.assertIsNone(self.v.converse('Can you look into my audio?', []))
        self.v.verified = True
        self.t.busy.return_value = True
        self.assertIn('still working', self.v.converse('Can you look into my audio?', []))
        self.t.send.assert_not_called()

    def test_readback_and_permission_interruptions(self):
        self.v.queue_notice(0,self.t.record,'The check passed.')
        self.assertEqual(self.v.notice(),'The check passed.')
        self.assertEqual(self.v.handle('What did you say?'),'The check passed.')
        self.t.pending.return_value = [dict(action='read',resources=['notes.md'])]
        self.v.queue_notice(0,self.t.record,None)
        self.assertIn('Confirm ', self.v.notice())
        self.t.decide.assert_not_called()
        self.assertIn('four digits', self.v.handle('yes'))
        self.v.handle('Confirm number ' + self.v.pending.code)
        self.t.decide.assert_called_once_with(self.t.pending.return_value[0],'once')

    def test_results_stay_bound_to_chat_and_turn(self):
        self.v.queue_notice(0,self.t.record,'Stale response')
        link.write(link.LINK,dict(self.t.record,link='relinked'))
        self.assertEqual(self.v.notice(),'')
        self.v.queue_notice(-1,self.t.record,'Stale turn')
        self.assertEqual(self.v.notice(),'')
        self.assertFalse(self.v.pending)

    def test_draft_expiry_does_not_replay_previous_work(self):
        with patch.object(handsfree.time, 'monotonic', return_value=10):
            self.v.queue_notice(0, self.t.record, 'Earlier answer')
            self.v.offer(self.t, 'send', 'Draft', 'Read back')
            self.v.queue_notice(0, self.t.record, 'Another delayed result')
            self.assertFalse(self.v.notice())
        with patch.object(handsfree.time, 'monotonic', return_value=311):
            self.assertFalse(self.v.notice())
            self.assertTrue(self.v.alerts.empty())
            self.v.queue_notice(0, self.t.record, 'Fresh answer')
            self.assertEqual(self.v.notice(), 'Fresh answer')
        self.t.send.assert_not_called()
        self.t.decide.assert_not_called()

    def test_discard_before_short_draft_still_suppresses_prior_result(self):
        self.v.queue_notice(0, self.t.record, 'Earlier answer')
        self.v.offer(self.t, 'send', 'Draft', 'Read back')
        self.v.cancel()
        self.assertFalse(self.v.notice())

    def test_speech_queue_timeout_does_not_hide_live_permission(self):
        with patch.object(handsfree.time, 'monotonic', return_value=1):
            self.v.queue_notice(0, self.t.record, 'Old spoken answer')
            req = dict(action='read', resources=['notes.md'])
            self.t.pending.return_value = [req]
            self.v.queue_notice(0, self.t.record, req)
        with patch.object(handsfree.time, 'monotonic', return_value=15):
            self.assertFalse(self.v.notice())
            self.assertIn('Confirm ', self.v.notice())
        self.t.decide.assert_not_called()

    def test_privileged_requests_require_confirmation(self):
        for q in ('Delete my old logs', 'Restart my game', 'Install a package'):
            self.assertIn('Confirm ', engine.answer(q, [], self.v))
            self.v.handle('Cancel')
        self.t.send.assert_not_called()
