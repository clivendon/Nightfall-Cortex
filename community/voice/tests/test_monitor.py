"""Keep one-use decisions bound to the visible request across refreshes."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import handsfree as h
import larp_link as link
import voice_result as result


class Monitor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(link,'LINK',Path(tmp.name)/'test-link'))
        self.v=h.Voice(threading.Event())
        self.v.verified=True
        self.addCleanup(self.v.stop.set)
        t=self.t=Mock()
        t.sid='ses_sample'
        t.record={'id':t.sid,'mode':3}
        link.write(link.LINK,t.record)
        t.label='Test'
        t.verify.return_value=t.info={'outcome':'succeeded','time':{'updated':1}}
        t.busy.return_value=False
        t.last.return_value='The check passed.'
        self.enterContext(patch.object(link,'Target',return_value=t))
        self.req=dict(id='per_sample',sessionID=t.sid,action='shell',resources=['ps -eo pid,rss,comm --sort=-rss','head -15'],
                      source={'messageID':'msg_sample','id':'sample_call'})
        t.pending.return_value=[self.req]
        self.command='ps -eo pid,rss,comm --sort=-rss | head -15'
        self.tool={'type':'tool','name':'shell','id':'sample_call',
                   'state':{'status':'running','input':{'command':self.command}}}
        t.get.return_value=[{'type':'assistant','id':'msg_sample','content':[self.tool]}]

    def wait_for_voice(self):
        deadline=time.monotonic()+3.5
        while time.monotonic()<deadline:
            msg=self.v.notice()
            if msg:return msg
            time.sleep(.04)
        self.fail('No spoken prompt arrived')

    def test_manual_decision_and_next_approval(self):
        self.v.watch(self.t)
        self.assertIn('top 15 processes', self.wait_for_voice())
        first=self.v.pending.code
        self.t.pending.return_value=[dict(self.req,id='per_second',action='read',resources=['demo.md'])]
        self.assertIn('demo.md',self.wait_for_voice())
        self.assertEqual(self.v.pending.payload['id'],'per_second')
        self.t.pending.return_value=[]
        self.assertEqual(self.wait_for_voice(),'The check passed.')
        self.assertIsNone(self.v.pending)
        self.assertIn('no current',self.v.handle('Confirm number '+first))
        self.t.decide.assert_not_called()

    def test_reject_mutated_tool_payload(self):
        self.v.watch=Mock()
        self.v.permissions(self.t)
        code=self.v.pending.code
        self.tool['state']['input']['command']='different command'
        self.assertIn('changed',self.v.handle('Confirm number '+code))
        self.t.decide.assert_not_called()

    def test_private_on_screen_decision_still_requires_one_time_code(self):
        self.v.watch=Mock()
        self.tool['state']['input']['command']='a long private command | other things'
        message=self.v.permissions(self.t)
        self.assertIn('on screen',message)
        self.assertNotIn('private command',message)
        self.assertIn('four digits',self.v.handle('yes'))
        self.t.decide.assert_not_called()
        self.assertIn('Denied',self.v.handle('Reject number '+self.v.pending.code))
        self.t.decide.assert_called_once_with(self.req,'reject')

    def test_constrained_description(self):
        command="ps aux | grep -iE 'demo|app' | grep -v grep | awk '{print $11, $12}' | head -30"
        self.assertIn('private arguments',result.process_review(command))
        self.assertIsNone(result.process_review(command+'; echo extra'))
        self.assertIsNone(result.process_review(command.replace('$12','something_else')))

    def test_incomplete_tool_input_needs_screen(self):
        self.v.watch=Mock()
        for state in [None, [], {'status':'running','input':None}, {'status':'running','input':'private'}]:
            with self.subTest(state=state):
                self.tool['state']=state
                self.assertIn('on screen',self.v.permissions(self.t))
                self.t.decide.assert_not_called()

    def test_malformed_history_cannot_supply_preview(self):
        for history in [None,{},[None],[{'type':'assistant','id':'msg_sample','content':None}],
                        [{'type':'assistant','id':'msg_sample','content':[None]}]]:
            with self.subTest(history=history):
                self.t.get.return_value=history
                self.assertIsNone(result.command_for(self.t,self.req))

    def test_ambiguous_tool_is_not_a_preview(self):
        self.t.get.return_value[0]['content'].append(dict(self.tool))
        self.assertIsNone(result.command_for(self.t,self.req))

    def test_input_disappears_after_preview(self):
        self.v.watch=Mock()
        self.assertIn('top 15 processes',self.v.permissions(self.t))
        code=self.v.pending.code
        self.tool['state']['input']=None
        self.assertIn('changed',self.v.handle('Confirm number '+code))
        self.t.decide.assert_not_called()

    def test_invalid_source_or_tool_status(self):
        for key in ('messageID','id'):
            for value in (True,1,' ',[]):
                src=dict(self.req['source'],**{key:value})
                self.assertIsNone(result.command_for(self.t,dict(self.req,source=src)))
        for value in ('cancelled','error','completed',None):
            self.tool['state']['status']=value
            self.assertIsNone(result.command_for(self.t,self.req))

    def test_late_preview_cannot_use_screen_code(self):
        self.v.watch=Mock()
        self.tool['state']['input']=None
        self.assertIn('on screen',self.v.permissions(self.t))
        code=self.v.pending.code
        self.tool['state']['input']={'command':self.command}
        self.assertIn('changed',self.v.handle('Confirm number '+code))
        self.t.decide.assert_not_called()

    def test_late_preview_refreshes_once(self):
        self.v.watch=Mock()
        self.tool['state']['input']=None
        with patch.object(h,'digits',side_effect=['4316','5729']):
            original=self.v.permissions(self.t)
            self.assertIn('on screen',original)
            self.assertEqual(self.v.permissions(self.t),original)
            self.tool['state']['input']={'command':self.command}
            updated=self.v.permissions(self.t)
            self.assertIn('top 15 processes',updated)
            self.assertEqual(self.v.pending.code,'5729')
            self.assertEqual(self.v.permissions(self.t),updated)
            self.assertIn('mismatch',self.v.handle('Confirm number 4316'))
        self.t.decide.assert_not_called()

    def test_challenge_collision_is_bounded(self):
        with patch.object(h.secrets,'SystemRandom') as rng:
            rng.return_value.sample.return_value=list('4316')
            replacement=h.digits('4316')
            self.assertNotEqual(replacement,'4316')
            self.assertEqual(len(set(replacement)),4)
            rng.return_value.sample.assert_called_once()
