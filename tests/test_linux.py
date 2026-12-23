import os, subprocess, sys, tempfile, time, unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")


class PlainLinux(unittest.TestCase):
    """A PATH without powershell.exe stands in for plain Linux; a fake ffplay writes down what it was given."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        with open(os.path.join(self.dir, "ffplay"), "w") as f:
            f.write(f'#!/bin/sh\nfor a; do :; done\necho "$a" >> "{self.dir}/played"\nexec sleep "${{FAKE_SECONDS:-0}}"\n')
        os.chmod(os.path.join(self.dir, "ffplay"), 0o755)
        self.env = dict(os.environ, PATH=f"{self.dir}:/usr/bin:/bin", READ_ALOUD_HOME=self.dir)

    def test_player_plays_the_queue_in_order_and_ends(self):
        for name in ("001.wav", "000.wav", "end"):
            open(os.path.join(self.dir, name), "w").close()
        subprocess.run([os.path.join(SCRIPTS, "speak-player.sh"), self.dir, "wav"], env=self.env, timeout=10, check=True)
        with open(os.path.join(self.dir, "played")) as f:
            self.assertEqual([os.path.basename(x) for x in f.read().split()], ["000.wav", "001.wav"])

    def test_pause_next_and_back(self):
        q = os.path.join(self.dir, "queue-test")
        os.mkdir(q)
        for name in ("000.wav", "001.wav", "002.wav", "end"):
            open(os.path.join(q, name), "w").close()
        p = subprocess.Popen([os.path.join(SCRIPTS, "speak-player.sh"), q, "wav"], env=dict(self.env, FAKE_SECONDS="30"),
                             start_new_session=True)
        self.addCleanup(p.wait)
        self.addCleanup(os.killpg, p.pid, 9)

        def played():
            try:
                with open(os.path.join(self.dir, "played")) as f:
                    return [os.path.basename(x)[2] for x in f.read().split()]
            except OSError:
                return []

        def wait_for(check):
            for _ in range(60):
                if check():
                    return
                time.sleep(0.05)
            self.fail(f"played: {played()}")

        def send(cmd):
            subprocess.run([sys.executable, os.path.join(SCRIPTS, "speak.py"), cmd], env=self.env, check=True)

        paused = lambda: os.path.exists(os.path.join(q, "paused"))
        wait_for(lambda: played() == ["0"])
        send("next")
        wait_for(lambda: played() == ["0", "1"])
        send("back")  # right after the start of a part: the previous one
        wait_for(lambda: played() == ["0", "1", "0"])
        send("pause")
        wait_for(paused)
        send("pause")
        wait_for(lambda: not paused())
        send("pause")
        wait_for(paused)
        send("next")  # also ends the pause
        wait_for(lambda: played() == ["0", "1", "0", "1"] and not paused())

    def test_listen_points_to_claude_dictation(self):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "listen.py"), "on"], env=self.env,
                           capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 1)
        self.assertIn("/voice tap", r.stderr)


if __name__ == "__main__":
    unittest.main()
