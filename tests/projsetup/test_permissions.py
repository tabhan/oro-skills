import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_setup  # noqa: E402
from test_setup import run  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib"))

from projsetup import permissions  # noqa: E402

UNSAFE = (
    "aaxis-oro env reset", "aaxis-oro env restore --yes", "aaxis-oro env switch x", "aaxis-oro env repair",
    "aaxis-oro env baseline --refresh", "aaxis-oro env setup", "aaxis-oro env render", "aaxis-oro env workers --write",
    "aaxis-oro env import-attachments", "aaxis-oro dev refresh", "aaxis-oro setup sync", "aaxis-oro setup hooks --uninstall",
    "aaxis-oro setup apply-rules --plan x", "aaxis-oro atlas setup", "aaxis-oro atlas migrate", "aaxis-oro atlas build",
    "aaxis-oro memory apply --plan x", "aaxis-oro task base main", "aaxis-oro task init AB-1",
    "aaxis-oro spec report --out /etc/x", "aaxis-oro test local console cache:clear",
    "aaxis-oro test local-test console doctrine:schema:drop --force", "aaxis-oro test local phpunit", "git push",
    "aaxis-oro test local-test e2e --update-snapshots", "aaxis-oro test local-test e2e --output=src",
    "aaxis-oro test local-test phpunit --log-junit composer.json", "aaxis-oro test local-test phpunit --bootstrap x.php",
)


def allowed(command):
    """Claude Code's Bash rule match: `Bash(x:*)` is x alone or x followed by arguments; otherwise exact."""
    for rule in permissions.ALLOW:
        body = rule[len("Bash("):-1]
        if body.endswith(":*"):
            if command == body[:-2] or command.startswith(body[:-2] + " "):
                return True
        elif command == body:
            return True
    return False


class PermissionRulesTest(unittest.TestCase):
    def test_destructive_and_writing_commands_stay_prompted(self):
        self.assertEqual([c for c in UNSAFE if allowed(c)], [])

    def test_workflow_commands_are_allowed(self):
        for command in ("aaxis-oro atlas search price", "aaxis-oro task check AB-1", "aaxis-oro task base",
                        "aaxis-oro review check --staged", "aaxis-oro test local-test phpunit", "aaxis-oro test local-test e2e"):
            self.assertTrue(allowed(command), command)


class PermissionSyncTest(unittest.TestCase):
    setUp, tearDown, put = (test_setup.SetupTest.setUp, test_setup.SetupTest.tearDown, test_setup.SetupTest.put)

    def settings(self):
        with open(os.path.join(self.d, ".claude", "settings.json")) as fh:
            return fh.read()

    def test_merge_keeps_existing_rules_and_is_idempotent(self):
        before = {"model": "x", "permissions": {"allow": ["Bash(ls:*)", permissions.ALLOW[0]], "deny": ["Read(.env)"],
                                               "ask": ["Bash(git push:*)"]}}
        self.put(".claude/settings.json", json.dumps(before))
        self.assertEqual(run("sync", cwd=self.d)[0], 0)
        data = json.loads(self.settings())
        self.assertEqual(data["permissions"]["allow"],
                         ["Bash(ls:*)", permissions.ALLOW[0]] + list(permissions.ALLOW[1:]))
        self.assertEqual((data["model"], data["permissions"]["deny"], data["permissions"]["ask"]),
                         ("x", ["Read(.env)"], ["Bash(git push:*)"]))
        text = self.settings()
        self.assertIn("permissions unchanged", run("sync", cwd=self.d)[1])
        self.assertEqual(self.settings(), text)

    def test_retired_wildcards_are_removed(self):
        text = json.dumps({"permissions": {"allow": ["Bash(ls:*)", *permissions.RETIRED]}})
        self.put(".claude/settings.json", text)
        self.assertIn("would remove 2", run("sync", "--dry-run", cwd=self.d)[1])
        self.assertEqual(self.settings(), text)
        self.assertIn("removed 2", run("sync", cwd=self.d)[1])
        self.assertEqual(json.loads(self.settings())["permissions"]["allow"], ["Bash(ls:*)", *permissions.ALLOW])
        self.assertIn("permissions unchanged", run("sync", cwd=self.d)[1])

    def test_dry_run_writes_nothing(self):
        self.assertIn("would add", run("sync", "--dry-run", cwd=self.d)[1])
        self.assertFalse(os.path.exists(os.path.join(self.d, ".claude", "settings.json")))

    def test_invalid_or_odd_json_is_left_alone(self):
        for text in ("{not json", '{"permissions": {"allow": "all"}}', "[]"):
            self.put(".claude/settings.json", text)
            code, out = run("sync", cwd=self.d)
            self.assertEqual(code, 0)
            self.assertIn("left untouched", out)
            self.assertEqual(self.settings(), text)


if __name__ == "__main__":
    unittest.main()
