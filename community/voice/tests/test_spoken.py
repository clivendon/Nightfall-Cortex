"""Pure text checks. Neither the microphone nor a playback device is opened."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from speech import spoken_text


class SpokenReplies(unittest.TestCase):
    def test_memory(self):
        self.assertEqual(spoken_text("RuneLite is using 2.7 GiB of RAM."),
                         "Rune Light is using 2.7 gigs of ram.")
        self.assertEqual(spoken_text("1 GB, 4,060 MiB and 1.5 GB."),
                         "1 gig, 4060 megabytes and 1.5 gigs.")
        self.assertEqual(spoken_text("llama-server has 6.2 GiB of VRAM on the RTX 4060."),
                         "llama server has 6.2 gigs of video ram on the forty sixty.")

    def test_hardware(self):
        self.assertEqual(spoken_text("GTA VI at 1440p, 2× and 55–60 FPS."),
                         "GTA six at fourteen forty P, 2 X and 55 to 60 frames per second.")
        self.assertEqual(spoken_text("The RTX 5080 is at 60°C and 2.8GHz."),
                         "The fifty eighty is at 60 degrees Celsius and 2.8 gigahertz.")
        self.assertEqual(spoken_text("1 ms at 120Hz."), "1 millisecond at 120 hertz.")

    def test_rhythm(self):
        self.assertEqual(spoken_text("1. **RuneLite** 2.7 GiB\n2. Discord 1.4 GiB"),
                         "Rune Light 2.7 gigs. Discord 1.4 gigs")
        self.assertEqual(spoken_text("I will check where it is."), "I'll check where it is.")
        self.assertEqual(spoken_text("It’s 1:03 PM."), "It’s 1 oh 3 pee em.")
        self.assertEqual(spoken_text("Here's the code.\n```echo example```"),
                         "Here's the code. See Nightfall Cortex for the code.")

    def test_readback_stays_literal(self):
        for prompt in [
            "Voice asks for read RuneLite-5080*.txt. To approve once, say confirm number four two five nine.",
            "To Voice. Upload the file to https://example.com/first. To send, say confirm number one two three four.",
            "Reject number 4060.",
            "To Voice. " + "a" * 500 + " To send, say confirm number six five four two.",
        ]:
            self.assertEqual(spoken_text(prompt), prompt)
