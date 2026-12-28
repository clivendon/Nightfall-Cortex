"""Conversation boundaries with synthetic frames and no device or model access."""
import contextlib
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import engine
import handsfree


class FollowEndings(unittest.TestCase):
    def setUp(self):
        self.listener = listener = engine.Listener(Mock())
        listener.speaker = Mock()
        listener.speaker.say.return_value = True
        listener.check_speaker = True
        listener.voice = handsfree.Voice(listener.stop)
        listener.history = [{'role': 'assistant', 'content': 'Earlier reply'}]
        self.enterContext(patch.object(engine, 'MIC_CLEANUP', False))
        self.enterContext(patch.object(engine.speaker_match, 'enabled', return_value=True))
        self.match = self.enterContext(patch.object(engine.speaker_match, 'verify', return_value=True))
        self.personalize = self.enterContext(patch.object(engine.speaker_match, 'personalize',
                                                          side_effect=lambda q: (q, None)))
        self.stt = self.enterContext(patch.object(engine, 'transcribe'))
        self.answer = self.enterContext(patch.object(engine, 'answer', side_effect=AssertionError('unexpected send')))

    def say(self, text):
        self.stt.return_value = text
        return self.listener.respond(engine.SILENCE)

    def test_whole_turns_only(self):
        for phrase in (
            'Thanks!', 'thanks man', 'Okay, thanks dude.', 'No, thanks.', 'Thank you.',
            'thank you very much', 'Appreciate it.', 'I really appreciate that.',
            'That’s it.', 'That is all.', 'That’s all I needed.', "That's all for tonight.",
            'That’s it for me.', 'we’re good', "I'm all set", 'all good', 'goodbye',
            'that’ll do', 'That will do it.', 'back to standby', 'Go back to standby.',
            'Stop waiting for a response.', 'Please stop waiting for my reply.',
            "Great, that's it, thanks.", "Thank you, that's all I need.",
        ):
            with self.subTest(phrase=phrase):
                self.assertTrue(engine.finish_turn(phrase))
        for phrase in (
            'Thanks, now check my memory.', 'Thank you. Can you check the build?',
            "That's it, but I need help.", "We're good to go, start the job.",
            'Is that all?', 'Are we good?', "I’m not done.", "Don't stop waiting for a response.",
            'Please do not go back to standby.', 'Can you say thanks?', 'Dictate thanks.',
            'Confirm number one two three four.', 'Approve once.', 'Reject.', 'Stop listening.',
            'Stop listening to the video.', 'Cancel', 'Stop', 'Mic off', 'yes', 'no', '',
        ):
            with self.subTest(phrase=phrase):
                self.assertFalse(engine.finish_turn(phrase))

    def test_sign_off_leaves_draft_or_permission_and_history_intact(self):
        listener = self.listener
        listener.voice.working = True
        listener.voice.returned = 'Readback'
        listener.voice.handle = Mock()
        for kind in ('send', 'permission'):
            pending = listener.voice.pending = Mock(kind=kind, until=float('inf'))
            for phrase in ('Thanks, man.', "That's all.", 'Goodbye.', 'Stop waiting for a response.'):
                self.assertFalse(self.say(phrase))
                self.assertTrue(listener.wake_only)
                self.assertIs(listener.voice.pending, pending)
                self.assertTrue(listener.voice.working)
                self.assertFalse(listener.stop.is_set())
                self.assertEqual(listener.voice.returned, 'Readback')
                self.assertEqual(len(listener.history), 1)
        self.stt.assert_called_with(engine.SILENCE, True)
        listener.speaker.say.assert_not_called()
        listener.voice.handle.assert_not_called()
        self.personalize.assert_not_called()
        self.answer.assert_not_called()

    def test_dictation_is_literal_and_cancel_is_explicit(self):
        listener = self.listener
        listener.voice.draft = Mock(return_value='Readback')
        for phrase in ('Thanks!', 'That’s all.', 'Back to standby.'):
            listener.voice.dictate_until = time.monotonic() + 30
            self.assertTrue(self.say(phrase))
            listener.voice.draft.assert_called_with(phrase, quick=False)
            self.assertFalse(listener.wake_only)
        listener.voice.pending = Mock(until=float('inf'))
        self.say('Cancel.')
        self.assertIsNone(listener.voice.pending)
        self.assertEqual(listener.voice.dictate_until, 0)
        self.assertEqual(listener.history, [])
        listener.post.assert_called_with('note', 'Cancelled.')

    def test_microphone_off_remains_a_privacy_command_even_during_dictation(self):
        listener = self.listener
        for phrase in ('Stop listening.', 'Pause listening!', 'Turn off the microphone.',
                       'Stop listening, please.', 'Microphone off.'):
            listener.stop.clear()
            listener.voice.dictate_until = time.monotonic() + 30
            self.say(phrase)
            self.assertTrue(listener.stop.is_set())
            listener.post.assert_called_with('off')
        listener.speaker.say.assert_not_called()

    def test_unmatched_voice_cannot_end_a_turn(self):
        self.match.return_value = False
        self.say('Thanks.')
        self.stt.assert_not_called()
        self.assertFalse(self.listener.wake_only)

    def test_follow_ends_without_reopening_after_background_result(self):
        listener = self.listener
        listener.voice.handle = Mock(return_value='Answer')
        self.stt.side_effect = ['Thanks, now check the build.', 'Thank you.']
        windows = []

        def capture(mic, follow):
            windows.append(follow)
            if len(windows) < 3:
                return engine.SILENCE
            if len(windows) == 3:
                listener.alert = 'Background result'
            else:
                listener.stop.set()

        with patch.object(engine, 'child', side_effect=lambda *args: contextlib.nullcontext(None)), \
                patch.object(engine, 'microphone', return_value=[]), \
                patch.object(engine, 'follow_seconds', return_value=6), \
                patch.object(listener, 'loop', side_effect=capture):
            listener.listen()
        self.assertEqual(windows, [0, 6, 0, 0])
        self.assertEqual(listener.speaker.say.call_count, 2)
        listener.voice.handle.assert_called_once_with('Thanks, now check the build.')

    def test_explicit_wake_or_ask_restores_follow_ups(self):
        listener = self.listener
        self.say("We're good.")
        for ask in (True, False):
            listener.wake_only = True
            if ask:
                listener.ask.set()
            worker = Mock()
            worker.poll.return_value = None
            worker.stdout.readline.side_effect = [b'READY', b'READY'] if ask else [b'READY', b'WAKE', b'READY']
            with patch.object(engine, 'child', side_effect=lambda *args: contextlib.nullcontext(worker)), \
                    patch.object(engine, 'wake_name', return_value='computer'), \
                    patch.object(engine.select, 'select', return_value=([1], [], [])), \
                    patch.object(listener, 'frames', return_value=[engine.SILENCE]), \
                    patch.object(listener, 'capture', return_value=engine.SILENCE):
                listener.loop(None)
            self.assertFalse(listener.wake_only)
            self.assertFalse(listener.ask.is_set())


if __name__ == '__main__':
    unittest.main()
