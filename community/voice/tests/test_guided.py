"""Guided practice uses generated vectors, temporary files and a simulated microphone."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'src' if HERE.name=='tests' else HERE))
import train as t
import training_result

class Practice(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file=self.root/'profile.json'
        self.enterContext(patch.object(t.match,'FILE',self.file))
        self.a,self.b,self.c=np.eye(256,dtype=np.float32)[:3]
        self.base=t.base_profile([self.a]*3)
        self.base.update(updates=8,words={'quick':'test'},playback_updates=2)
        t.commit(self.base,None)
        self.pcm=np.full(32000,1200,dtype='<i2').tobytes()

    def drill(self,actions=None,vectors=None):
        events=[]
        actions=iter(actions or ['record']*12+['save'])
        def emit(event,**kw):events.append(dict(event=event,**kw))
        with patch.object(t,'capture',return_value=self.pcm), patch.object(t,'emit',emit), \
             patch.object(t.match,'embedding',return_value=self.a,side_effect=vectors):
            t.practice_session(lambda:next(actions),threading.Event())
        return events

    def test_cancel_early_save_and_no_profile(self):
        before=self.file.read_bytes()
        for n in [0,1,6,11,12]:
            events=self.drill(['record']*n+(['save'] if n<12 else [])+['cancel'])
            self.assertFalse(any(e.get('canSave') for e in events))
            self.assertEqual(before,self.file.read_bytes())
        self.file.unlink()
        self.assertIn('Train my voice',self.drill()[0]['message'])
        self.assertFalse(self.file.exists())

    def test_held_out_and_passive_learning(self):
        test=t.match.unit(self.a+.2*self.c)
        events=self.drill(vectors=[self.a]*6+[test]*6)
        self.assertEqual(events[-2]['event'],'ready')
        self.assertIn('Current 6/6',events[-2]['message'])
        self.assertEqual(events[-1]['event'],'saved')
        result=t.match.read(details=True)[-1]
        self.assertEqual(result['examples'],6)
        for field in self.base:self.assertEqual(result[field],self.base[field])
        for item in result['practice'].values():self.assertEqual(item,self.a.tolist())
        self.assertEqual(list(self.root.iterdir()),[self.file])
        self.assertEqual(self.file.stat().st_mode&0o777,0o600)
        self.assertNotIn(t.drill_lines(0)[0][1],self.file.read_text())
        t.match.save(self.a,self.a,9,1,.675,previous=result)
        self.assertIn('Practice sessions saved: 1',training_result.result())
        self.assertEqual(t.match.read(details=True)[-1]['guided'],result['guided'])

    def test_real_gate_improvement(self):
        # A known speaker with a borderline command can benefit from practice.
        example=t.match.unit(.62*self.a+.785*self.b)
        probe=t.match.unit(.49*self.a+.872*self.b)
        events=self.drill(vectors=[example]*6+[probe,self.a,self.a]*2)
        self.assertIn('Current 4/6',events[-2]['message'])
        self.assertIn('With practice 6/6',events[-2]['message'])
        self.assertFalse(t.match.gate(probe,32000,t.match.read(details=True)[-1],True))

    def test_different_speaker_and_failing_holdouts(self):
        before=self.file.read_bytes()
        events=self.drill(['record','cancel'],vectors=[self.b])
        self.assertEqual(events[-1]['index'],1)
        self.assertIn('Weak match',events[-1]['message'])
        events=self.drill(vectors=[self.a]*6+[self.b]*6)
        self.assertEqual(events[-1]['event'],'error')
        self.assertEqual(before,self.file.read_bytes())

    def test_even_one_lost_match_blocks_save(self):
        before=self.file.read_bytes()
        with patch.object(t.match,'gate',side_effect=[True]*6+[True,False]+[True]*10):
            events=self.drill()
        self.assertEqual(events[-1]['event'],'error')
        self.assertIn('Current 6/6',events[-1]['message'])
        self.assertIn('With practice 5/6',events[-1]['message'])
        self.assertEqual(before,self.file.read_bytes())

    def test_rotation_history_and_profile_size(self):
        learn,test=set(),set()
        for i in range(8):
            prompts=t.drill_lines(i)
            self.assertNotEqual(prompts,t.drill_lines(i+1))
            self.assertEqual(len(set(prompts)),12)
            learn.update(prompts[:6])
            test.update(prompts[6:])
            self.drill()
        self.assertFalse(learn & test)
        result=t.match.read(details=True)[-1]
        self.assertEqual(result['guided']['count'],8)
        self.assertEqual(len(result['guided']['history']),6)
        self.assertEqual(result['examples'],48)
        before=self.file.read_bytes()
        with self.assertRaises(ValueError):t.commit({'padding':'a'*48000},before)
        self.assertEqual(self.file.read_bytes(),before)
        result['guided']['history'][0]['scores']['short']=[0,3,2]
        self.file.write_text(json.dumps(result))
        with self.assertRaises(ValueError):t.match.read()

    def test_changed_profile_not_overwritten(self):
        before=self.file.read_bytes()
        def command():
            for _ in range(12):yield 'record'
            self.file.write_bytes(before+b' ')
            yield 'save'
        with self.assertRaises(RuntimeError):self.drill(actions=command())
        self.assertEqual(self.file.read_bytes(),before+b' ')

if __name__=='__main__':unittest.main()
