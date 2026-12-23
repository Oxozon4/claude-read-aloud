import json, os, subprocess, sys, tempfile, unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")


class VoiceCommands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name

    def say(self, prompt):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "voice_cmd.py")],
                           input=json.dumps({"prompt": prompt, "cwd": self.home}), capture_output=True, text=True,
                           env=dict(os.environ, READ_ALOUD_HOME=self.home, HOME=self.home), timeout=10)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout else None

    def test_spoken_read_commands_run_without_claude(self):
        self.assertIn("ON", self.say("Slash read włącz.")["reason"])
        self.assertTrue(os.path.exists(os.path.join(self.home, "on")))
        r = self.say("Komenda czytaj szybkość 1,5.")
        self.assertEqual(r["decision"], "block")
        self.assertIn("1.5x", r["reason"])
        self.assertIn("OFF", self.say("slash read off")["reason"])

    def test_the_word_that_ends_dictation_is_not_part_of_the_command(self):
        for text in ("Slash read status. Koniec.", "slash read status, over and out", "Slash read status. Over and out."):
            self.assertIn("Read aloud: OFF", self.say(text)["reason"], text)
        self.assertIsNone(self.say("Dodaj test do tego pliku. Koniec."))

    def test_repeat_listen_and_resume(self):
        for text in ("/read-aloud:repeat", "Komenda powtórz."):
            self.assertIn("Nothing to repeat", self.say(text)["reason"])
        self.assertIn("OFF", self.say("slash listen status")["reason"])
        self.assertIn("No earlier sessions", self.say("slash resume")["reason"])

    def test_builtin_is_blocked_and_a_skill_is_passed_on(self):
        self.assertIn("type it", self.say("slash clear")["reason"])
        os.makedirs(os.path.join(self.home, ".claude/skills/deploy"))
        open(os.path.join(self.home, ".claude/skills/deploy/SKILL.md"), "w").close()
        self.assertIn("/deploy", self.say("slash deploy")["hookSpecificOutput"]["additionalContext"])

    def test_ordinary_messages_pass(self):
        for text in ("Dodaj test do tego pliku.", "slash read ten plik i powiedz, co robi", "komenda powtórz ostatni test",
                     "slash resume " + "x" * 200):
            self.assertIsNone(self.say(text), text)

    def test_answers_are_written_for_the_ear_only_while_reading_is_on(self):
        self.say("slash read on")
        for text in ("Dodaj test do tego pliku.", "Długa wiadomość. " * 50):
            self.assertIn("for the ear", self.say(text)["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("hookSpecificOutput", self.say("slash clear"))
        self.say("slash read off")
        self.assertIsNone(self.say("Dodaj test do tego pliku."))


if __name__ == "__main__":
    unittest.main()
