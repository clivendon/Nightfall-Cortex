"""All personal learning tests use an invented embedding and temporary files."""
import os,sys,unittest,tempfile,time
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import speaker_match as m

class Words(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(m,'FILE',Path(tmp)/'profile.json'))
        self.v=m.unit(np.ones(256))
        m.save(self.v,self.v,0,0,.55)
    def test_explicit_and_delete(self):
        q,answer=m.personalize('When I say hover craft, I mean Hovercraft.')
        self.assertFalse(q)
        self.assertIn('Saved',answer)
        self.assertEqual(m.personalize('Review the Hover Craft project.')[0],'Review the Hovercraft project.')
        self.assertEqual(m.personalize('Hover crafter')[0],'Hover crafter')
        self.assertEqual(m.teach('hover craft'),0)
        self.assertEqual(m.words(),{})
    def test_after_adaptation(self):
        m.teach('bad name','BetterName')
        original=m.read(details=True)[-1]
        m.save(self.v,self.v,1,time.time(),.55,previous=original)
        self.assertEqual(m.words(),{'bad name':'BetterName'})
        self.assertEqual(m.count(),1)
        self.assertEqual(m.FILE.stat().st_mode&0o777,0o600)
        m.forget()
        self.assertFalse(m.words())
        self.assertFalse(list(m.FILE.parent.iterdir()))
    def test_no_decisions_or_host_commands(self):
        for term in ('confirm','reject','approve once','zero','cancel','rm -rf','my password','run','not',
                     'delete','send','bad\nterm\nword\nexample\nend','4567','bearer.token'):
            with self.assertRaises(ValueError):m.teach('hello',term)
        m.teach('Raven','Robin')
        for text in ('Confirm Raven', 'Reject Raven','Send Raven','Dictate Raven','/project/Raven.py'):
            self.assertEqual(m.personalize(text)[0],text)
        self.assertEqual(m.words(),{'raven':'Robin'})
    def test_no_automatic_transcript_storage(self):
        m.personalize('This is an ordinary request.')
        self.assertFalse(m.words())
        self.assertNotIn('ordinary',m.FILE.read_text())
