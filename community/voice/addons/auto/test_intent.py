"""Synthetic utterances only."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from intent import choose


class Intent(unittest.TestCase):
    def test_routing(self):
        cases = {
            'code': ('Review my project', 'Fix the tests', 'A game crashed. Please find out why.',
                     'Look over the repo', 'Write a C++ patch', 'Check this for bugs',
                     'Debug the memory leak', 'Analyze the code for GPU usage', 'Review main.rs',
                     'Use the coding GPU to help me'),
            'side': ('Use the side GPU for my code', "Don't use the big GPU for the repo"),
            'monitor': ('Which GPU are you using?', 'How hot is the GPU?', 'Memory usage?'),
            'normal': ('Did my game crash?', 'Check the time', 'Where is the verification code?',
                       'I read "use the coding GPU"', 'What is frame generation?'),
        }
        for route, questions in cases.items():
            for question in questions:
                with self.subTest(question=question):
                    self.assertEqual(choose(question), route)

    def test_followups(self):
        for kind in ('code', 'side'):
            self.assertEqual(choose('Keep going', kind), kind)
            self.assertEqual(choose('Make those changes', kind), kind)
            self.assertEqual(choose('How much RAM is left?', kind), 'monitor')
        self.assertEqual(choose('Continue'), 'normal')

    def test_skip_evidence(self):
        self.assertEqual(choose('Hello\n\nLocal, read-only game evidence:\nCompile error'), 'normal')
        self.assertEqual(choose('Hello\n\nRecent on-device reading for context only: test the app'), 'normal')
