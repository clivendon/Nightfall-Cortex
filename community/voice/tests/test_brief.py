"""Voice confirmations use exact digits, the matched user and the current request."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import handsfree as h
import larp_link as link
import speech


class BriefApprovals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(link, 'LINK', Path(tmp.name)/'link'))
        self.enterContext(patch.object(h, 'digits', return_value='4259'))
        t = self.t = Mock()
        t.record = {'id':'ses_sample', 'mode':3}
        link.write(link.LINK, t.record)
        t.info = {'time':{'updated':1}}
        t.label = 'Demo'
        t.mode = 3
        t.busy.return_value = False
        self.req = {'action':'read', 'resources':['RuneLite-5080.txt']}
        t.pending.return_value = [self.req]
        self.enterContext(patch.object(link,'Target',return_value=t))
        self.v = h.Voice(threading.Event())
        self.v.verified = True
        self.v.watch = Mock()

    def test_brief_accurate_prompt(self):
        message = self.v.permissions(self.t)
        self.assertEqual(message,'Demo. read RuneLite-5080.txt? Confirm four two five nine.')
        self.assertEqual(self.v.handle('Repeat'), message)
        self.assertEqual(speech.spoken_text(message),message)
        self.assertEqual(self.v.handle('yes'),'Say the four digits.')
        self.t.decide.assert_not_called()

    def test_visual_reminder_is_scoped_and_timed(self):
        p=self.v.permissions(self.t)
        v=self.v.pending_view()
        self.assertEqual(v['code'],'4259')
        self.assertEqual(v['action'],'read')
        self.assertGreaterEqual(v['seconds'],299)
        self.assertNotIn('RuneLite',str(v))
        self.assertEqual(p,self.v.handle('What needs approval?'))
        self.assertIsNone(self.v.handle('What time is it?'))
        self.assertEqual(self.v.pending_view()['code'],'4259')
        self.v.pending.until-=270
        self.assertLessEqual(self.v.pending_view()['seconds'],30)
        self.assertEqual(self.v.handle('4259'),'Approved just once.')
        self.assertIsNone(self.v.pending_view())
        self.v.permissions(self.t)
        self.v.pending.until=0
        self.assertIsNone(self.v.pending_view())
        self.v.permissions(self.t)
        self.v.waiting=None
        self.assertIsNone(self.v.pending_view())
        self.v.permissions(self.t)
        link.write(link.LINK,{'id':'ses_other','mode':3})
        self.assertIsNone(self.v.pending_view())

    def test_visual_draft_is_discarded(self):
        self.t.pending.return_value=[]
        self.v.draft("Please check my headphones.")
        self.assertEqual(self.v.pending_view()['kind'],'send')
        self.v.handle('cancel')
        self.assertIsNone(self.v.pending_view())
        self.t.send.assert_not_called()

    def test_named_and_bare_exact_replies(self):
        for text,action in [('Confirm 4259','once'),('Approve, 4. 2. 5. 9.','once'),
                            ('Four two five nine.','once'), ('4259','once'),
                            ('Reject four, two, five, nine.','reject')]:
            with self.subTest(text=text):
                self.v.permissions(self.t)
                self.v.handle(text)
                self.v.handle(text)
                self.t.decide.assert_called_once_with(self.req,action)
                self.t.decide.reset_mock()
        self.assertIsNone(h.decision('4259'))

    def test_no_guessing_and_no_stale_target(self):
        self.v.permissions(self.t)
        for text in ('425','confirm four to five nine','approve always 4259','yes','confirm 42599'):
            self.assertIn('four digits', self.v.handle(text))
        self.v.handle('4258')
        self.assertIsNone(self.v.pending)
        self.v.permissions(self.t)
        self.v.verified = False
        self.v.handle('4259')
        self.v.verified = True
        self.v.pending.until = 0
        self.v.handle('4259')
        self.v.permissions(self.t)
        self.t.pending.return_value=[{'action':'read','resources':['other.txt']}]
        self.v.handle('4259')
        self.t.decide.assert_not_called()

    def test_incomplete_denial_cannot_turn_into_approval(self):
        for phrase in ('deny', 'Reject 425', 'Please don’t approve it'):
            with self.subTest(phrase=phrase):
                self.v.permissions(self.t)
                prompt=self.v.handle(phrase)
                self.assertIn('reject number four two five nine',prompt)
                self.assertTrue(self.v.pending_view()['deny_only'])
                for reply in ('yes','4259','Confirm 4259','Approve once 4259','Check permissions'):
                    self.assertEqual(self.v.handle(reply),prompt)
                self.t.decide.assert_not_called()
                self.assertEqual(self.v.handle('Reject number four two five nine.'),'Denied.')
                self.v.handle('4259')
                self.t.decide.assert_called_once_with(self.req,'reject')
                self.t.decide.reset_mock()

    def test_incomplete_denial_cannot_send_draft(self):
        self.t.pending.return_value=[]
        self.v.draft('Check the logs.')
        prompt=self.v.handle('Do not send')
        self.assertEqual(self.v.handle('4259'),prompt)
        self.assertEqual(self.v.handle('Send 4259'),prompt)
        self.assertEqual(self.v.handle('Deny number 4259'),'Cancelled.')
        self.assertIsNone(self.v.pending_view())
        self.t.send.assert_not_called()

    def test_draft_once_or_reject(self):
        self.t.pending.return_value=[]
        self.v.draft('What happened?')
        self.assertEqual(self.v.handle('Reject 4259'),'Cancelled.')
        self.t.send.assert_not_called()
        self.v.draft('What happened?')
        self.assertEqual(self.v.handle('4 2 5 9'),'Sent.')
        self.assertIn('no current', self.v.handle('4 2 5 9'))
        self.t.send.assert_called_once_with('What happened?')
