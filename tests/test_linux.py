import os, subprocess, sys, tempfile, unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")


class PlainLinux(unittest.TestCase):
    """A PATH without powershell.exe stands in for plain Linux; a fake ffplay writes down what it was given."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        with open(os.path.join(self.dir, "ffplay"), "w") as f:
            f.write(f'#!/bin/sh\nfor a; do :; done\necho "$a" >> "{self.dir}/played"\n')
        os.chmod(os.path.join(self.dir, "ffplay"), 0o755)
        self.env = dict(os.environ, PATH=f"{self.dir}:/usr/bin:/bin", READ_ALOUD_HOME=self.dir)

    def test_player_plays_the_queue_in_order_and_ends(self):
        for name in ("001.wav", "000.wav", "end"):
            open(os.path.join(self.dir, name), "w").close()
        subprocess.run([os.path.join(SCRIPTS, "speak-player.sh"), self.dir, "wav"], env=self.env, timeout=10, check=True)
        with open(os.path.join(self.dir, "played")) as f:
            self.assertEqual([os.path.basename(x) for x in f.read().split()], ["000.wav", "001.wav"])

    def test_listen_points_to_claude_dictation(self):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "listen.py"), "on"], env=self.env,
                           capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 1)
        self.assertIn("/voice tap", r.stderr)


if __name__ == "__main__":
    unittest.main()
