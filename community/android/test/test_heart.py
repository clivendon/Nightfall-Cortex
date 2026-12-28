"""Desktop JDK regression for Heart playback. No SDK, device or services needed."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "src/app/larpcode/echo"


def jdk(command):
    home = os.environ.get("JAVA_HOME")
    if not home:
        return command
    return str(Path(home) / "bin" / (command + (".exe" if os.name == "nt" else "")))


class Playback(unittest.TestCase):
    def test_fallback_after_decoder_error(self):
        # Compile production playback and sentence splitting with test doubles
        # for Android media, the main looper and HTTP. None enter the APK.
        sources = [SOURCE / "HeartPlayer.java", SOURCE / "SpokenAudio.java",
                   *sorted((HERE / "heart").rglob("*.java"))]
        with tempfile.TemporaryDirectory() as output:
            subprocess.run([jdk("javac"), "-encoding", "UTF-8", "--release", "17",
                            "-proc:none", "-d", output, *map(str, sources)],
                           check=True, timeout=60, cwd=output)
            subprocess.run([jdk("java"), "-cp", output, "app.larpcode.echo.HeartPlayerTest"],
                           check=True, timeout=30, cwd=output)


if __name__ == "__main__":
    unittest.main()
