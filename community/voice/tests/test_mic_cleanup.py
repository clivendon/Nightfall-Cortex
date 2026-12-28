"""Synthetic microphone arrays. No microphone, playback, profile or model access."""
import collections
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import engine as e


def pcm(x):
    return np.rint(x).astype('<i2').tobytes()


def signal(frames=25):
    t = np.arange(frames*e.N//2)/16000
    noise = 850*np.sin(2*np.pi*50*t) + 480*np.sin(2*np.pi*350*t)
    voice = (t > .45)*(t < 1.55)*3600*np.sin(2*np.pi*775*t)
    return pcm(noise+voice), voice


class Cleanup(unittest.TestCase):
    def test_low_cut_and_steady_noise_reduction(self):
        raw, voice = signal()
        clean = e.clean_mic(raw)
        self.assertEqual(len(raw), len(clean))
        before = np.frombuffer(raw, '<i2').astype(float)
        after = np.frombuffer(clean, '<i2').astype(float)
        # Measure a quiet stretch and a stronger, separate speech-like tone.
        self.assertLess(np.std(after[500:6000]), .35*np.std(before[500:6000]))
        self.assertGreater(np.dot(after,voice)/np.dot(voice,voice), .96)
        self.assertLess(np.std(after-voice), .5*np.std(before-voice))

    def test_frame_does_not_harden_gate_or_lose_length(self):
        t = np.arange(e.N//2)/16000
        for freq in (50, 775):
            raw = pcm(1200*np.sin(2*np.pi*freq*t))
            filtered = e.clean_mic(raw, detector=True)
            ratio = e.rms(filtered)/e.rms(raw)
            self.assertEqual(len(filtered), e.N)
            if freq == 50: self.assertLess(ratio, .45)
            else: self.assertGreater(ratio, .95)
        self.assertEqual(e.clean_mic(e.SILENCE), e.SILENCE)
        self.assertEqual(len(e.clean_mic(e.SILENCE*202)), e.N*202)

    def test_bad_frames_and_nonfinite_results_rejected(self):
        for bad in (None, b'', b'x', e.SILENCE[:-2], e.SILENCE*203):
            with self.assertRaises(ValueError): e.clean_mic(bad)
        with self.assertRaises(ValueError): e.clean_mic(e.SILENCE*2, detector=True)
        with patch.object(e.np.fft,'irfft',return_value=np.full((5,640),np.nan)):
            with self.assertRaises(ValueError): e.clean_mic(signal(1)[0])


class Interaction(unittest.TestCase):
    def setUp(self):
        self.raw, _ = signal()
        self.listener = v = e.Listener(Mock())
        v.check_speaker = True
        v.voice = Mock(pending=None, verified=True)
        v.wake_audio = self.raw[:e.N]
        self.enterContext(patch.object(e,'MIC_CLEANUP',True))
        self.enterContext(patch.object(e.speaker_match,'enabled',return_value=True))
        self.verify = self.enterContext(patch.object(e.speaker_match,'verify',return_value=True))
        self.stt = self.enterContext(patch.object(e,'transcribe',return_value=''))

    def test_original_speaker_audio_and_cleaned_recognition_copy(self):
        self.listener.respond(self.raw)
        self.verify.assert_called_once_with(self.raw, confirming=False, wake=self.raw[:e.N])
        self.stt.assert_called_once_with(e.clean_mic(self.raw))
        self.assertNotEqual(self.stt.call_args.args[0], self.raw)
        self.listener.voice.handle.assert_not_called()

    def test_disabled_and_confirmation_paths_are_original(self):
        with patch.object(e,'MIC_CLEANUP',False):
            self.listener.respond(self.raw)
        self.stt.assert_called_once_with(self.raw)
        self.listener.voice.pending = Mock(until=float('inf'))
        with patch.object(e,'clean_mic') as cleanup:
            self.listener.respond(self.raw)
            cleanup.assert_not_called()
        self.verify.assert_called_with(self.raw,confirming=True,wake=b'')
        self.stt.assert_called_with(self.raw,True)

    def test_reject_malformed_mismatched_and_failed_cleanup(self):
        self.listener.respond(self.raw[:-2])
        self.verify.assert_not_called()
        self.assertFalse(self.listener.voice.verified)
        self.verify.return_value = False
        self.listener.respond(self.raw)
        self.verify.return_value = True
        with patch.object(e,'clean_mic',side_effect=ValueError):
            self.listener.respond(self.raw)
        self.assertFalse(self.listener.voice.verified)
        self.stt.assert_not_called()
        self.listener.voice.handle.assert_not_called()

    def test_capture_keeps_original_frames_and_training(self):
        frame = self.raw[:e.N]
        for practice in (True, False):
            with patch.object(e,'vad_score',return_value=.8) as vad:
                result = self.listener.capture([frame,frame],None,collections.deque(maxlen=6),
                                               0,practice=practice)
                self.assertEqual(result,frame*2+e.SILENCE*2)
                vad.assert_called_with(None,frame if practice else e.clean_mic(frame,detector=True))
        with self.assertRaises(ValueError):
            self.listener.capture([frame[:-2]],None,collections.deque(maxlen=6),0)


if __name__=='__main__':
    unittest.main()
