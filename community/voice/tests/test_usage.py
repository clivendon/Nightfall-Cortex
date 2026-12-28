"""On-demand voice telemetry, no actual process, driver or microphone access."""
from collections import Counter
from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import app_usage as app


class UsageTests(unittest.TestCase):
    def test_pss_by_program(self):
        with patch.object(app.psutil, 'pids', return_value=[1, 2, 3, 4, 5]), \
             patch.object(app, '_name', side_effect=['Browser', 'Browser', 'Game', None, OSError()]), \
             patch('builtins.open', side_effect=[BytesIO(f'Rss: 999999 kB\nPss: {n} kB\n'.encode())
                                                 for n in [4096, 4096, 7168]]):
            self.assertEqual(app._ram(), {'Browser': 8, 'Game': 7})

    def test_spoken_questions_and_followups(self):
        top = Counter(Alpha=2760, Beta=1024, Gamma=992, Delta=700)
        with patch.object(app, '_ram', return_value=top):
            for q in ['What program is using most memory?', "What's using all my RAM?",
                      'What is eating up the most memory?', 'Which process is taking up my RAM?']:
                self.assertIn('Alpha is using 2.7 GiB of RAM', app.answer(q, []))
            self.assertIn('Beta is using', app.answer('How much memory is Beta using?', []))
            self.assertIsNone(app.answer('How much memory is Missing using?', []))
            history = [{'role': 'user', 'content': 'What program uses the most memory?'}]
            self.assertIn('Beta', app.answer('What else?', history))
            answer = app.answer('Show me the top three.', history)
            self.assertTrue(all(x in answer for x in ['Alpha', 'Beta', 'Gamma']))
            self.assertNotIn('Delta', answer)
        with patch.object(app, '_cpu', return_value=Counter(Editor=42.4)):
            self.assertIn('Editor is using 42% of CPU', app.answer('What’s hogging my CPU?', []))

    def test_named_app_taking_up_cpu(self):
        for totals, expected in [
            (Counter(Chrome=40, Firefox=7), 'Firefox is using 7% of CPU.'),
            (Counter(Chrome=40, Firefox=0), 'Firefox is using 0% of CPU.'),
            (Counter(Chrome=40), None),
            (Counter(Chrome=40, Firefox=7, firefox=2), None),
        ]:
            with self.subTest(totals=totals), patch.object(app, '_cpu', return_value=totals):
                self.assertEqual(app.answer('How much CPU is Firefox taking up?', []), expected)

    def test_taking_up_cpu_ranking_and_followup(self):
        with patch.object(app, '_cpu', return_value=Counter(Zulu=10, Alpha=10, Idle=0)):
            question = 'What is taking up my CPU?'
            history = [{'role': 'user', 'content': question}]
            self.assertEqual(app.answer(question, []), 'Zulu is using 10% of CPU.')
            self.assertEqual(app.answer('What else?', history), 'Alpha is using 10% of CPU.')
            question = 'How much CPU is Idle using up?'
            history = [{'role': 'user', 'content': question}]
            self.assertEqual(app.answer(question, []), 'Idle is using 0% of CPU.')
            self.assertEqual(app.answer('Top three', history), 'For CPU, Zulu at 10% and Alpha at 10%.')

    def test_spoken_pair_and_explicit_count_override(self):
        with patch.object(app, '_cpu', return_value=Counter(Editor=50, Game=30, Browser=10, Idle=0)):
            pair = 'For CPU, Editor at 50% and Game at 30%.'
            self.assertEqual(app.answer('Top two apps by CPU', []), pair)
            self.assertEqual(app.answer('Top 2 CPU', []), pair)
            history = [{'role':'user','content':'Top five CPU processes'}]
            self.assertEqual(app.answer('Show me the top two.', history), pair)
            self.assertEqual(app.answer('Next 2', history), 'For CPU, Game at 30% and Browser at 10%.')
            self.assertEqual(app.answer('Next two', [{'role':'user','content':'Top 3 CPU'}]),
                             'For CPU, Game at 30% and Browser at 10%.')
            history.append({'role':'user','content':'Top two'})
            self.assertEqual(app.answer('Top three', history),
                             'For CPU, Editor at 50%, Game at 30%, and Browser at 10%.')
            self.assertIsNone(app.answer('Top two', []))

    def test_three_turn_ranking_and_spoken_app_name(self):
        with patch.object(app, '_ram', return_value=Counter(RuneLite=3000, Browser=2000, Chat=1000)):
            history = [{'role':'user','content':"What's using the most RAM?"},
                       {'role':'assistant','content':'RuneLite is using 2.9 GiB of RAM.'},
                       {'role':'user','content':'What else?'},
                       {'role':'assistant','content':'Browser is using 2.0 GiB of RAM.'}]
            answer = app.answer('Show me the top three.', history)
            self.assertTrue(all(name in answer for name in ['RuneLite', 'Browser', 'Chat']))
            self.assertIn('RuneLite is using', app.answer('How much RAM is Rune Light using?', []))

    def test_spelled_memory_uses_the_right_device(self):
        cards = {0: ('5080', '1024', '16384', '15360', '15', '54')}
        ram = SimpleNamespace(total=32*2**30, available=6*2**30)
        with patch.object(app, '_cards', return_value=cards) as gpu, \
             patch.object(app.psutil, 'virtual_memory', return_value=ram) as system:
            for alias in ['V.R.A.M.', 'v r a m', 'V RAM', 'VR A M', 'video R A M', 'graphics R.A.M.', 'G.P.U. R.A.M.']:
                with self.subTest(alias=alias):
                    q = f'How much {alias} is free?'
                    self.assertEqual(app.answer(q, []), 'The 5080 has 15.0 GiB of VRAM free.')
                    self.assertEqual(app._normal(q), 'how much vram is free')
            system.assert_not_called()
            gpu.reset_mock()
            self.assertIn('6.0 GiB of RAM available', app.answer('How much R.A.M. is free?', []))
            gpu.assert_not_called()

    def test_gpu_memory_commands_still_go_to_the_assistant(self):
        with patch.object(app, '_cards', side_effect=AssertionError), \
             patch.object(app.psutil, 'virtual_memory', side_effect=AssertionError):
            for q in ['Use my G.P.U. R.A.M. to run this task', 'Use my GPU R.A.M. to render the landscape',
                      'Use the VRAM for this task', 'Use my graphics memory to draw a tree']:
                with self.subTest(q=q):
                    self.assertIsNone(app.answer(q, []))

    def test_spelled_vram_followup_and_word_boundaries(self):
        history = [{'role': 'user', 'content': 'How much RAM is available?'}]
        with patch.object(app, '_cards', return_value={0: ('4060', '4096', '8192', '4096', '8', '47')}), \
             patch.object(app.psutil, 'virtual_memory', side_effect=AssertionError):
            self.assertEqual(app.answer('And V. R. A. M.?', history), 'The 4060 has 4.0 GiB of VRAM free.')
            self.assertEqual(app.answer('How about GPU R A M?', history), 'The 4060 has 4.0 GiB of VRAM free.')
            self.assertIsNone(app.answer('Use my 5080 to check V.R.A.M.', []))
            self.assertIsNone(app.answer('How much C.P.U. and V.R.A.M. is free?', []))
        self.assertEqual(app._normal('program VRAMdisk diagram R.A.Mpage'), 'program vramdisk diagram r a mpage')

    def test_device_totals_and_pmon(self):
        def read(*args):
            if args[0] == 'pmon':
                return ['# gpu pid type fb', '0 1 G 1024 0 private-arguments',
                        '0 2 G 1536 0 private-arguments', '1 3 C 4096 0 private-arguments',
                        '1 - - - -', '0 4 G 9000 0 inaccessible']
            return ['0, NVIDIA RTX 5080, 3500, 16303, 12288, 38, 58.20',
                    '1, NVIDIA RTX 4060, 6346, 8188, 1536, 0, 48.70']
        with patch.object(app, '_smi', side_effect=read), \
             patch.object(app, '_name', side_effect=lambda pid: {1:'Game', 2:'Game', 3:'Chat'}.get(pid)):
            self.assertIn('58°C', app.answer('How hot is my 5080?', []))
            self.assertIn('1.5 GiB', app.answer('How much VRAM do I have left on the 4060?', []))
            q = 'Which app uses the most video memory?'
            text = app.answer(q, [])
            self.assertIn('Game is using 2.5 GiB of VRAM', text)
            self.assertIn('Chat is using 4.0 GiB of VRAM', text)
            self.assertNotIn('private', text)
            result = app.answer('What about the 4060?', [{'role':'user','content':q}])
            self.assertIn('Chat', result)
            self.assertNotIn('Game', result)
        with patch.object(app.psutil, 'virtual_memory', return_value=SimpleNamespace(total=8*2**30, available=3*2**30)):
            self.assertIn('3.0 GiB of RAM available', app.answer('How much RAM is free?', []))

    def test_defer_unavailable_or_compound(self):
        with patch.object(app, '_smi', side_effect=FileNotFoundError()), \
             patch.object(app, '_ram', return_value=Counter()):
            self.assertIsNone(app.answer('How much VRAM is free?', []))
            self.assertIsNone(app.answer('Which app uses the most RAM?', []))
        for q in ['Why is my GPU usage so high?', 'How do I check memory usage?',
                  'Close the program using the most RAM', 'Do I have enough memory?',
                  'What’s the top speed of my CPU?', 'How much memory is my game using?',
                  'What does VRAM usage mean?', 'What time is it?', 'Tell me the top three']:
            with self.subTest(q=q):
                self.assertIsNone(app.answer(q, []))
