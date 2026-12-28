"""Check local overview selection without a microphone, model, or conversation."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from voice_result import overview, wants_overview, voice_disclaimer


class OverviewTests(unittest.TestCase):
    def test_last_answer_references(self):
        for q in ('Can you read that back to me?', 'Give me the gist.', 'Summarize this.',
                  'I need a quick version of the last answer.', 'Read it aloud.',
                  'Keep the technical details, but you should be giving me like an overview '
                  'of that by voice whenever you do that.', 'What’s the short version?'):
            with self.subTest(q=q):
                self.assertTrue(wants_overview(q))

    def test_new_work_is_not_a_readback(self):
        for q in ('Give me a summary of my downloads.', 'Read this file.',
                  'Can you summarize that article?', 'Give me a voice overview of memory usage.',
                  'Never read that aloud.', 'Write a report with a summary.', 'Read my last message.',
                  'Read that and delete the file.', 'Do not read this.', 'Read the permissions.'):
            with self.subTest(q=q):
                self.assertFalse(wants_overview(q))

    def test_voice_capability(self):
        self.assertTrue(voice_disclaimer("I don't have a voice or text-to-speech tool available."))
        self.assertTrue(voice_disclaimer('I can’t read this to you out loud.'))
        self.assertFalse(voice_disclaimer('The TTS voice is active.'))
        self.assertFalse(voice_disclaimer('No memory issues. Text-to-speech is working.'))

    def test_lead_and_caveat(self):
        text = ('**Short answer: There is no memory pressure.**\n\n'
                '## Details\n- The browser uses 1.65 GiB.\n- The stream was not tested.\n'
                '~~~sh\nsomething private\n~~~\n')
        result = overview(text)
        self.assertIn('no memory pressure', result)
        self.assertIn('not tested', result)
        self.assertNotIn('private', result)
        self.assertNotIn('*',result)
        self.assertIn('1.65 GiB', overview(text.replace('The stream was not tested.', '')))

    def test_long_and_flattened(self):
        text = 'The report includes a detailed timeline. ' * 30 + 'Bottom line: No errors were found.'
        self.assertTrue(overview(text).startswith('No errors were found.'))
        line = 'The renderer used 2.4 GiB of video memory, ' + 'and it kept running, ' * 40
        self.assertIn('2.4 GiB',overview(line))
        self.assertLessEqual(len(overview(line)), 225)
        self.assertIn('failed', overview('several words ' * 30 + 'the check failed.'))

    def test_markdown_table(self):
        answer = '| App | Memory |\n| --- | --- |\n| Browser | 1.8 GiB |\n| Editor | 857 MiB |'
        result = overview(answer)
        self.assertIn('Browser',result)
        self.assertIn('1.8 GiB',result)
        self.assertIn('857 MiB',result)
        self.assertNotIn('|',result)

    def test_explicit_conclusion_survives_long_secondary_caveat(self):
        text = ("**Short answer: Your games have plenty of free video memory and the graphics card "
                "still has room for the current settings.**\n\n"
                "The renderer uses 2.4 GiB.\n"
                "This separate check can't confirm what a remote viewer is seeing during a screen share, "
                "because the system only reports the local state.")
        result = overview(text)
        self.assertIn('plenty of free video memory', result)
        self.assertIn('2.4 GiB', result)

    def test_does_not_add_memory_components(self):
        line = overview('**Example app itself:** RSS ~2.4 GiB, heap ~1.2 GiB.')
        self.assertEqual(line,'Example app is using about 2.4 GiB of RAM.')

    def test_repeated_answer_keeps_the_preferred_wording(self):
        self.assertEqual(overview('Short answer: Done\nDone.'), 'Done')
        self.assertEqual(overview('Done.\nShort answer: DONE!\ndone?\nDone…'), 'DONE!')

    def test_repeated_warning_leaves_room_for_a_distinct_warning(self):
        text = 'Short answer: Build failed!\nBUILD FAILED.\nTests not verified.\nNext: Retry.'
        self.assertEqual(overview(text), 'Build failed! Tests not verified. Next, Retry.')

    def test_distinct_facts_survive_shared_text_and_decimals(self):
        self.assertEqual(overview('New York is clear.\nYork is clear.'), 'New York is clear. York is clear.')
        self.assertEqual(overview('Ratio: 1.65.\nRatio: 1.6.'), 'Ratio: 1.65. Ratio: 1.6.')
