import json, sys, tempfile, threading, unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import handsfree as h
import larp_link as link
import local_clock as clock
import speech

class Checks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths=patch.multiple(link,LINK=Path(tmp.name)/'linked',DEFAULT=Path(tmp.name)/'default')
        self.paths.start()
        self.addCleanup(self.paths.stop)
        self.voice=h.Voice(threading.Event())
        self.voice.watch=Mock()
        self.t=Mock()
        self.t.label='Example local'
        self.t.info={'time':{'updated':1000},'permissions':link.voice_rules(),'agent':'build'}
        self.t.record={'id':'ses_fixture','mode':3,'model':{'providerID':'local'},'directory':str(link.DOC)}
        self.t.mode=3
        link.write(link.LINK,self.t.record)
        self.t.sid='ses_fixture'
        self.t.pending.return_value=[]
        self.t.busy.return_value=False
        target=patch.object(link,'Target',return_value=self.t)
        target.start()
        self.addCleanup(target.stop)

    def test_clock_and_ordinary_questions(self):
        for h1 in range(24):
            for minute in range(60):
                now=datetime(2026,1,1,h1,minute)
                self.assertEqual(clock.answer('What time is it?',now),f'It’s {h1%12 or 12}:{minute:02d} '+('AM.' if h1<12 else 'PM.'))
        for q in ('How much time is left?','When is my appointment?', 'What time did my app crash?'):
            self.assertIsNone(clock.answer(q))
    def test_no_authorization_from_plain_speech(self):
        for cmd in ('yes','do it','please confirm number 4259','confirm number 425','approve always 1234','reject number 45212'):
            self.assertIsNone(h.decision(cmd))
        self.assertEqual(h.decision('Confirm number four two five nine.'),('confirm','4259'))
    def test_draft_commit_once(self):
        v=self.voice
        self.assertEqual(v.handle('Dictate hello.'),h.LEARN)
        v.verified=True
        self.assertIn('Confirm ',v.handle('Dictate hello.'))
        code=v.pending.code
        self.assertIn('Sent',v.handle('Confirm number '+code))
        v.handle('Confirm number '+code)
        self.t.send.assert_called_once()
    def test_stale_changed_and_cancelled(self):
        v=self.voice
        v.verified=True
        for case in ('expired','different','cancelled','wrong','busy'):
            v.handle('Dictate hello')
            c=v.pending.code
            if case=='expired':v.pending.until=0
            if case=='different':self.t.info['time']['updated']+=1
            if case=='cancelled':v.handle('Cancel')
            if case=='wrong':c=c[::-1]
            if case=='busy':self.t.busy.return_value=True
            v.handle('Confirm number '+c)
            self.t.send.assert_not_called()
    def test_permission_bound_to_readback(self):
        v=self.voice
        v.verified=True
        self.t.pending.return_value=[{'action':'read','resources':['example.txt']}]
        v.handle('Check permissions')
        cmd='Confirm number '+v.pending.code
        self.t.pending.return_value=[{'action':'read','resources':['other.txt']}]
        v.handle(cmd)
        self.t.decide.assert_not_called()
        v.handle('Check permissions')
        v.handle('Reject number '+v.pending.code)
        self.t.decide.assert_called_once_with(self.t.pending.return_value[0],'reject')
        self.assertIsNone(h.short_request({'action':'bash','resources':['sudo echo test']}))
    def test_quick_disabled_and_external_never_auto(self):
        link.write(link.LINK,self.t.record)
        link.write(link.DEFAULT,self.t.record)
        self.voice.verified=True
        self.voice.draft('Check recent errors.',quick=True)
        self.t.send.assert_not_called()
        self.t.mode=0
        with patch.object(link,'setting',return_value=True):
            self.voice.draft('Check recent errors.',quick=True)
        self.t.send.assert_not_called()
    def test_private_output_fails_closed(self):
        with self.assertRaises(speech.Unsafe):speech.inspect([])
        self.assertIn('private',h.summary(Mock(last=lambda:'My password is hidden.')))
