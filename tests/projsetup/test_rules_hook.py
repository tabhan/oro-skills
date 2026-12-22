import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(ROOT, "lib")]

import test_setup  # noqa: E402
from projsetup import cli  # noqa: E402

OLD = "<!-- aaxis-oro:plan-rules:start -->\nold text\n<!-- aaxis-oro:plan-rules:end -->"


class RulesHookTest(unittest.TestCase):
    setUp, tearDown, put = test_setup.SetupTest.setUp, test_setup.SetupTest.tearDown, test_setup.SetupTest.put

    def read(self):
        with open(os.path.join(self.d, "CLAUDE_project.md"), "rb") as fh:
            return fh.read().decode("utf-8")

    def hook(self, **env):
        code = ("import sys, json; sys.path[:0] = [%r, %r, %r]; import sessionstart_rules as h; "
                "print(json.dumps(h.decide({'cwd': %r})))" % (os.path.join(ROOT, "atlas", "hooks"), os.path.join(ROOT, "atlas"),
                                                             os.path.join(ROOT, "lib"), self.d))
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env=dict(os.environ, HOME=self.d, **env))
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def project(self, text):
        self.put(".oro-ai/config.json", "{}")
        with open(os.path.join(self.d, "CLAUDE_project.md"), "wb") as fh:
            fh.write(text.encode("utf-8"))

    def test_updates_only_the_old_block_once(self):
        self.project("# mine\r\n\r\n" + OLD.replace("\n", "\r\n") + "\r\ntail  ")
        out = self.hook()
        self.assertIn("plan-rules", out["hookSpecificOutput"]["additionalContext"])
        new = cli.template_block("plan-rules").replace("\n", "\r\n")
        self.assertEqual(self.read(), "# mine\r\n\r\n" + new + "\r\ntail  ")  # nothing added, nothing else changed
        self.assertIsNone(self.hook())

    def test_newer_revision_is_kept_by_the_hook_sync_and_status(self):
        newer = cli.template_block("plan-rules").replace("<!-- rev ", "<!-- rev 9")
        self.project(newer + "\n")
        self.assertIsNone(self.hook())
        self.assertEqual(self.read(), newer + "\n")
        self.assertIn(newer, cli.sync_block(newer, "plan-rules", cli.template_block("plan-rules")))

    def test_damaged_blocks_are_left_alone(self):
        start, end = cli.marker("plan-rules"), cli.marker("plan-rules", True)
        other = cli.marker("review-rules")
        for text in (start + "\nmine\n", "mine\n" + end + "\n", end + "\nmine\n" + start + "\n",
                     start + "\nmine\n" + OLD + "\n", start + "\n" + other + "\n" + end + "\n",
                     "<<<<<<< HEAD\n" + OLD + "\n", "x " + OLD + "\n",
                     "  " + start + "\n  mine\n  " + end + "\n"):
            self.project(text)
            self.assertIsNone(self.hook(), text)
            self.assertEqual(self.read(), text)
            self.assertRaises(cli.SetupError, cli.sync_block, text, "plan-rules", cli.template_block("plan-rules"))

    def test_silent_without_file_setup_or_when_opted_out(self):
        self.put(".oro-ai/config.json", "{}")
        self.assertIsNone(self.hook())
        self.assertFalse(os.path.exists(os.path.join(self.d, "CLAUDE_project.md")))
        self.project(OLD)
        self.assertIsNone(self.hook(AAXIS_ORO_NO_AUTO_RULES="1"))
        subprocess.run(["git", "-C", self.d, "config", "aaxis-oro.autoRules", "false"], check=True)
        self.assertIsNone(self.hook())
        subprocess.run(["git", "-C", self.d, "config", "--unset", "aaxis-oro.autoRules"], check=True)
        os.remove(os.path.join(self.d, ".oro-ai", "config.json"))
        self.assertIsNone(self.hook())
        self.assertEqual(self.read(), OLD)


if __name__ == "__main__":
    unittest.main()
