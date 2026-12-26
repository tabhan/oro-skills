import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_hooks import HOOKS, Base, run  # noqa: E402


class SubagentStartTest(Base):
    def start(self, cwd=None):
        return run("subagentstart.py", {"session_id": "s1", "hook_event_name": "SubagentStart", "agent_type": "general-purpose",
                                        "cwd": cwd or self.root}, self.home)

    def test_injects_short_instruction_with_paths(self):
        self.build_index()
        code, out = self.start()
        hso = out["hookSpecificOutput"]
        self.assertEqual((code, hso["hookEventName"]), (0, "SubagentStart"))
        ctx = hso["additionalContext"]
        self.assertLess(len(ctx.encode()), 900)
        for needle in ("bin/aaxis-oro", "--project " + self.root, "unsafe", "code", "binds"):
            self.assertIn(needle, ctx)
        self.assertNotIn("\n", ctx)
        self.assertNotIn("build", ctx.replace(self.root, ""))

    def test_silent_for_the_plugins_own_agents(self):
        self.build_index()
        code, out = run("subagentstart.py", {"session_id": "s1", "hook_event_name": "SubagentStart",
                                             "agent_type": "aaxis-oro:aaxis-reviewer", "cwd": self.root}, self.home)
        self.assertEqual((code, out), (0, None))

    def test_silent_without_index_or_outside_oro(self):
        self.assertEqual(self.start(), (0, None))
        self.build_index()
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(self.start(other), (0, None))

    def test_fails_open_on_garbage_stdin(self):
        p = subprocess.run([sys.executable, os.path.join(HOOKS, "subagentstart.py")], input="{nope", capture_output=True,
                           text=True, env=dict(os.environ, HOME=self.home))
        self.assertEqual((p.returncode, p.stdout), (0, ""))


class PluginHooksTest(unittest.TestCase):
    def test_plugin_registers_subagentstart_once(self):
        path = os.path.join(HOOKS, "..", "..", "hooks", "hooks.json")
        with open(path) as fh:
            data = json.load(fh)
        cmds = [h["command"] for g in data["hooks"]["SubagentStart"] for h in g["hooks"]]
        self.assertEqual(len(cmds), 1)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}", cmds[0])
        self.assertIn("atlas/hooks/subagentstart.py", cmds[0])


if __name__ == "__main__":
    unittest.main()
