import json
import os
import subprocess
import sys
import unittest
from unittest import mock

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

    def test_failed_write_leaves_the_file_and_no_temp_file(self):
        self.project("\ufeffmine\r\n" + OLD + "\r\n")
        before, names = self.read(), sorted(os.listdir(self.d))
        for call in ("fsync", "replace"):
            with mock.patch.object(cli.os, call, side_effect=OSError(28, "No space left on device")):
                self.assertRaises(OSError, cli.refresh_blocks, os.path.join(self.d, "CLAUDE_project.md"))
            self.assertEqual((self.read(), sorted(os.listdir(self.d))), (before, names))

    def test_symlink_mode_and_bom_are_kept_and_a_read_only_file_is_left_alone(self):
        self.put(".oro-ai/config.json", "{}")
        self.put("docs/project.md", "\ufeffmine\n" + OLD + "\n")
        real, link = os.path.join(self.d, "docs", "project.md"), os.path.join(self.d, "CLAUDE_project.md")
        os.symlink(real, link)
        os.chmod(real, 0o444)
        self.assertIsNone(self.hook())
        self.assertIn("old text", self.read())
        os.chmod(real, 0o640)
        self.assertIsNotNone(self.hook())
        self.assertTrue(os.path.islink(link))
        self.assertEqual(os.stat(real).st_mode & 0o777, 0o640)
        self.assertTrue(self.read().startswith("\ufeffmine\n"))
        self.assertEqual(os.listdir(os.path.dirname(real)), ["project.md"])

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
