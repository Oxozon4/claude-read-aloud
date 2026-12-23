import os, subprocess, sys, tempfile, unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
LISTEN = os.path.join(SCRIPTS, "listen.py")


class Sessions(unittest.TestCase):
    """bash renamed to "claude" stands in for a session, a sleeping script for the real listener."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.env = dict(os.environ, READ_ALOUD_HOME=self.home)
        os.makedirs(os.path.join(self.home, "venv/bin"))
        python = os.path.join(self.home, "venv/bin/python")
        with open(python, "w") as f:
            f.write("#!/bin/bash\nsleep 30\n")
        os.chmod(python, 0o755)
        self.addCleanup(self.run_listen, "stop")

    def run_listen(self, *args):
        return subprocess.run([sys.executable, LISTEN, *args], env=self.env, capture_output=True, text=True, timeout=10)

    def switch_on(self):
        open(os.path.join(self.home, "listen.on"), "w").close()

    def session(self):
        p = subprocess.Popen(["claude", "-c", f'"{sys.executable}" "{LISTEN}" start; echo ready; read'], executable="/bin/bash",
                             env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.close, p)
        self.assertEqual(p.stdout.readline(), "ready\n")
        return p

    def close(self, p):
        if p.returncode is None:
            p.communicate("\n")

    def listener(self):
        try:
            with open(os.path.join(self.home, "listen.pid")) as f:
                return f.read()
        except OSError:
            return None

    def closed(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import listen; print(listen.last_session_closed())"
        return subprocess.run([sys.executable, "-c", code, SCRIPTS], env=self.env, capture_output=True, text=True).stdout.strip()

    def test_one_listener_lives_until_the_last_session_closes(self):
        self.switch_on()
        a = self.session()
        pid = self.listener()
        self.assertTrue(pid)
        self.addCleanup(os.killpg, int(pid), 15)  # the stand-in does not end by itself
        b = self.session()
        self.assertEqual(self.listener(), pid)
        self.close(a)
        self.assertEqual(self.closed(), "False")
        self.close(b)
        self.assertEqual(self.closed(), "True")
        self.assertIsNone(self.listener())

    def test_a_session_opened_while_off_counts_after_switching_on(self):
        a = self.session()
        self.assertIsNone(self.listener())
        self.switch_on()
        b = self.session()
        self.close(b)
        self.assertEqual(self.closed(), "False")
        self.close(a)

    def test_a_stale_pid_of_another_program_does_not_block_the_start(self):
        self.switch_on()
        with open(os.path.join(self.home, "listen.pid"), "w") as f:
            f.write(str(os.getpid()))
        self.session()
        self.assertNotEqual(self.listener(), str(os.getpid()))


class EndWord(unittest.TestCase):
    def test_only_the_last_word_in_its_own_language_ends_dictation(self):
        sys.path.insert(0, SCRIPTS)
        import listen
        self.assertTrue(listen.is_end("pl", "dodaj test koniec"))
        self.assertTrue(listen.is_end("en", "please add a test over and out"))
        for lang, text in (("pl", "na koniec dnia"), ("en", "over and out of it"), ("en", "moreover and out"), ("en", "put it at the end"), ("pl", "over and out"), ("en", "")):
            self.assertFalse(listen.is_end(lang, text), text)

    def test_commands_need_the_whole_phrase_and_the_switch(self):
        sys.path.insert(0, SCRIPTS)
        import listen
        for ended, control, expected in (
                ({"pl": "klaudia pauza", "en": "[unk]"}, True, "pause"), ({"en": "claude next"}, True, "next"),
                ({"pl": "claude powtórz"}, True, "repeat"), ({"pl": "claude pauza"}, False, None),
                ({"pl": "[unk] claude stop"}, True, None), ({"en": "claude dalej"}, True, None),
                ({"en": "hey claude"}, False, "wake"), ({}, True, None)):
            self.assertEqual(listen.heard_command(ended, control), expected, ended)


if __name__ == "__main__":
    unittest.main()
