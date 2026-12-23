import json, os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import speak  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "speak.py")


class Clean(unittest.TestCase):
    def test_drops_markdown_and_code(self):
        t = speak.clean("## Done\n- **Fixed** the [bug](https://x.y)\n```py\nprint(1)\n```\nRun `npm test` now.")
        self.assertEqual(t, "Done\nFixed the bug\nRun npm test now.")

    def test_file_paths_become_a_word_but_next_js_stays(self):
        self.assertEqual(speak.clean("See src/app/page.md:12 and Next.js docs."), "See file and Next.js docs.")
        self.assertEqual(speak.clean("Zobacz plik notatki.md, to jest ważne."), "Zobacz plik plik, to jest ważne.")


class Language(unittest.TestCase):
    def test_detects_both_languages(self):
        self.assertEqual(speak.lang_of("This is the plan for you."), "en")
        self.assertEqual(speak.lang_of("To jest plan, który już mam."), "pl")
        self.assertIsNone(speak.lang_of("Next.js 16"))

    def test_one_polish_name_does_not_switch_an_english_sentence(self):
        self.assertEqual(speak.lang_of("Our office is in Kraków."), "en")

    def test_segments_switch_voice_per_sentence_and_inherit_when_unsure(self):
        segs = speak.segments("Mam dla ciebie plan. It is the best one. React 19.")
        self.assertEqual(segs, [["pl", "Mam dla ciebie plan."], ["en", "It is the best one. React 19."]])


class Chunks(unittest.TestCase):
    def test_first_sentence_alone_then_short_then_long(self):
        text = " ".join(f"This is sentence number {i} of the answer." for i in range(20))
        out = speak.chunked([["en", text]])
        self.assertEqual(out[0][1], "This is sentence number 0 of the answer.")
        self.assertLessEqual(len(out[1][1]), 120)
        self.assertTrue(any(len(c[1]) > 120 for c in out[2:]))
        self.assertEqual(" ".join(c[1] for c in out), text)


class Transcript(unittest.TestCase):
    def test_prefers_last_assistant_message(self):
        self.assertEqual(speak.last_text({"last_assistant_message": "Hi"}), "Hi")

    def test_reads_only_the_last_turn_and_skips_tool_results(self):
        lines = [
            {"type": "user", "message": {"content": "first question"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "old answer"}]}},
            {"type": "user", "message": {"content": "second question"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Let me check."}, {"type": "tool_use"}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "All good."}]}},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(json.dumps(l) for l in lines))
        try:
            self.assertEqual(speak.last_text({"transcript_path": f.name}), "Let me check.\n\nAll good.")
        finally:
            os.remove(f.name)


class Commands(unittest.TestCase):
    def run_cmd(self, home, *args, stdin=""):
        env = dict(os.environ, READ_ALOUD_HOME=home)
        return subprocess.run([sys.executable, SCRIPT, *args], input=stdin, env=env,
                              capture_output=True, text=True, timeout=10)

    def test_off_by_default_and_stop_hook_stays_silent(self):
        with tempfile.TemporaryDirectory() as home:
            r = self.run_cmd(home, stdin=json.dumps({"last_assistant_message": "Hello there."}))
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
            self.assertFalse(os.path.exists(os.path.join(home, "last.txt")))

    def test_toggle_speed_and_voice_are_remembered(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertIn("ON", self.run_cmd(home, "toggle").stdout)
            self.assertIn("1.5x", self.run_cmd(home, "speed", "1,5").stdout)
            self.assertIn("2x", self.run_cmd(home, "speed", "9").stdout)  # clamped
            self.assertIn("Zofia", self.run_cmd(home, "voice", "Zofia").stdout)
            wrong = self.run_cmd(home, "voice", "nobody")
            self.assertEqual(wrong.returncode, 1)
            self.assertIn("justyna", wrong.stderr)
            status = self.run_cmd(home, "status").stdout
            self.assertEqual(status.split("\n")[:3], ["Read aloud: ON", "Speed: 2x", "Voice: Zofia (Microsoft, online)"])
            self.assertIn("OFF", self.run_cmd(home, "toggle").stdout)


class Voices(unittest.TestCase):
    def test_download_addresses(self):
        self.assertEqual(speak.voice_url("en_GB-northern_english_male-medium"),
                         "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium.onnx")
        self.assertTrue(speak.voice_url("pl_PL-justyna_wg_glos-medium").startswith("https://huggingface.co/WitoldG/"))

    def test_voice_names_do_not_clash(self):  # "voice X" picks the list by the name alone
        self.assertFalse(set(speak.VOICE_LIST) & set(speak.PIPER_EN_LIST))


if __name__ == "__main__":
    unittest.main()
