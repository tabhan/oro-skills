import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_hooks import Base, HOOKS, run  # noqa: E402

sys.path.insert(0, HOOKS)

import _gitbypass  # noqa: E402

DENIED = (
    "git commit -n -m x", "git commit -nm x", "git commit -anm 'x'", "git commit -m x --no-verify", "git commit --no-verif -m x",
    "ls\ngit commit --no-verify -m x", "FOO=1 git push --no-verify", "/usr/bin/git commit -n", "env A=1 git push --no-verify",
    "sudo -u me git commit -n", "timeout 5 git push --no-verify", "rtk git commit -n -m x", "bash -c 'git commit -n -m x'",
    "eval \"git push --no-verify\"", "cd x && git -c a=b commit -n", "echo $(git commit -n -m x)", "if true; then git commit -n; fi",
    "git commit -m x 2>&1 | tee log; git commit --no-verify", "git commit >out.log -n", "git commit \\\n  --no-verify -m x",
    "git config core.hooksPath /dev/null", "git config --unset core.hooksPath", "git config set core.hooksPath x",
    "git config --global core.hooksPath ''", "git -c core.hooksPath=/dev/null commit -m x", "git -c CORE.HOOKSPATH=x status",
    "git --config-env=core.hooksPath=X commit -m x", "GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/x git commit -m x",
    "printf '[core]\\n hooksPath = x\\n' >> .git/config", "git config --remove-section core",
    "bash <<EOF\ngit commit --no-verify\nEOF",
    "# commit what's staged\ngit commit -n -m x", "# let's go\ngit config core.hooksPath /dev/null",
    "git status # what's there\ngit -c core.hooksPath=/dev/null commit -m x",
    "git commit -m 'a <<EOF b'\ngit push --no-verify", "sudo -u git git commit -n", "git merge --no-verify x",
    "cat >> .git/config <<EOF\n[core]\nhooksPath = /x\nEOF", "cp /tmp/c .git/config # core.hooksPath",
    "sed -i 's/x/hooksPath/' .git/config", "echo \"$(git commit -n -m x)\"",
)
ALLOWED = (
    "git commit -m x", "git commit -am 'do not use --no-verify or -n'", "git commit -m -n", "git commit -mn", "git commit -F msg -v",
    "git commit --no-verbose -m x", "git commit --message --no-verify", "git push -n", "git push --dry-run", "git log -n 3",
    "echo git commit --no-verify", "grep -rn -- --no-verify .", "git config core.hooksPath", "git config --get core.hooksPath",
    "git config user.name 'core.hooksPath'", "git commit -m x # -n", "ls -n && git commit -m x",
    "git commit -m \"$(cat <<'EOF'\nfix: a \"quoted\" word\n\nnever git commit --no-verify -n\nEOF\n)\"",
    "cat > notes.md <<'EOF'\ngit commit --no-verify\nEOF",
    "git commit -m x # don't run --no-verify", "git commit -m 'docs: how python reads core.hooksPath from .git/config'",
    "cp .git/config /tmp/bk && grep hooksPath /tmp/bk", "git commit -m '#1 fix' -q", "echo $# ${#x} a#b",
    "gh pr create --body \"$(cat <<'EOF'\nit's fine: git push --no-verify\nEOF\n)\"",
)


class ParseTest(unittest.TestCase):
    def test_denied_forms(self):
        for cmd in DENIED:
            self.assertIsNotNone(_gitbypass.find(cmd)[0], cmd)

    def test_allowed_forms(self):
        for cmd in ALLOWED:
            self.assertIsNone(_gitbypass.find(cmd)[0], cmd)


class HookTest(Base):
    def bash(self, cmd, cwd=None, env=None):
        return run("pretooluse_bash.py", {"session_id": "s", "tool_name": "Bash", "cwd": cwd or self.root,
                                          "tool_input": {"command": cmd}}, self.home, env)[1]

    def test_denied_in_oro_project_also_via_cd_or_dash_c(self):
        for cmd, cwd in (("git commit -n -m x", None), ("git -C %s commit -n" % self.root, self.home),
                         ("cd %s && git push --no-verify" % self.root, self.home)):
            out = self.bash(cmd, cwd)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", cmd)
        self.assertIsNone(self.bash("git commit -n -m x", self.home))
        self.assertIsNone(self.bash("git commit -m x"))

    def test_merging_a_non_base_branch_asks(self):
        for cmd in ("git merge feature/x", "git merge --no-ff -m 'main' feature/x", "git merge -nm main origin/feature/x 2>&1",
                    "git fetch && git merge FETCH_HEAD", "bash -c 'git merge topic'", "git merge main topic",
                    "git merge -X theirs -s ort topic"):
            out = self.bash(cmd)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask", cmd)
            self.assertIn("not covered by this branch's review", out["hookSpecificOutput"]["permissionDecisionReason"])
        for cmd, cwd in (("git -C %s merge topic" % self.root, self.home), ("cd %s && git merge topic" % self.root, self.home)):
            self.assertEqual(self.bash(cmd, cwd)["hookSpecificOutput"]["permissionDecision"], "ask", cmd)

    def repo(self, base="release/6.1"):
        def git(*args):
            subprocess.run(["git", "-C", self.root, "-c", "user.email=t@t", "-c", "user.name=t", *args], check=True,
                           capture_output=True)
        git("init", "-q")
        git("commit", "-qm", "base", "--allow-empty")
        git("branch", "release/6.1")
        git("checkout", "-qb", "feature/BUC-1")
        if base:
            git("config", "branch.feature/BUC-1.aaxisBase", base)

    def test_recorded_base_merge_abort_continue_and_outside_oro_do_not_ask(self):
        self.repo()
        for cmd in ("git merge release/6.1", "git merge origin/release/6.1", "git merge refs/remotes/origin/release/6.1",
                    "git merge --abort", "git merge --continue", "git merge --quit", "git merge-base HEAD topic",
                    "git log --merges", "echo git merge topic", "git commit -m 'git merge x'",
                    "cd %s && git merge topic" % self.home, "git -C %s merge topic" % self.home):
            self.assertIsNone(self.bash(cmd), cmd)
        self.assertIsNone(self.bash("git merge topic", self.home))
        for cmd in ("git merge main", "git merge origin/develop"):  # not this branch's base
            self.assertEqual(self.bash(cmd)["hookSpecificOutput"]["permissionDecision"], "ask", cmd)

    def test_without_a_record_every_merge_asks_and_says_how_to_record(self):
        self.repo(base=None)
        out = self.bash("git merge main")["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "ask")
        self.assertIn("aaxis-oro task base <branch>", out["permissionDecisionReason"])

    def test_bare_merge_of_a_non_base_upstream_asks(self):
        def git(*args):
            subprocess.run(["git", "-C", self.root, "-c", "user.email=t@t", "-c", "user.name=t", *args], check=True,
                           capture_output=True)
        git("init", "-q")
        git("commit", "-qm", "base", "--allow-empty")
        git("branch", "topic")
        git("branch", "-u", "topic")
        self.assertEqual(self.bash("git merge")["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_enforcement_off_advises_only(self):
        out = self.bash("git commit -n", env={"ORO_ATLAS_ENFORCE": "0"})
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("would be denied", out["hookSpecificOutput"]["additionalContext"])

    def test_edit_tool_cannot_repoint_hooks_path(self):
        for path, text, denied in ((".git/config", "[core]\n\thooksPath = /x\n", True), (".git/config", "[user]\n", False),
                                   ("docs/a.md", "core.hooksPath", False)):
            ti = {"file_path": os.path.join(self.root, path), "content": text}
            out = run("pretooluse_edit.py", {"session_id": "w", "tool_name": "Write", "tool_input": ti}, self.home)[1]
            got = bool(out) and out["hookSpecificOutput"].get("permissionDecision") == "deny"
            self.assertEqual(got, denied, (path, text))


if __name__ == "__main__":
    unittest.main()
