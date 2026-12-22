"""The git review hooks: installed by `aaxis-oro setup hooks|sync`, exercised with real `git commit`/`git push`."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BIN = os.path.join(ROOT, "bin", "aaxis-oro")
sys.path.insert(0, os.path.join(ROOT, "lib"))
from projsetup import reviewhooks  # noqa: E402

BAD = "src/Aaxis/Bundle/AppBundle/X.php"


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.d = os.path.join(self.tmp, "proj")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.env = dict(os.environ, HOME=self.home, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", AAXIS_ORO_NO_TOOL_INSTALL="1")
        for name in ("ORO_ATLAS_ENFORCE", "XDG_CONFIG_HOME", "AAXIS_ORO_CHAIN"):
            self.env.pop(name, None)
        subprocess.run(["git", "init", "-q", self.d], check=True, env=self.env)
        self.put("composer.lock", json.dumps({"packages": [{"name": "oro/platform", "version": "7.0.5"}]}))
        self.put("bin/console", "")
        self.put("composer.json", '{"require": {"oro/commerce": "7.0.*"}}')
        self.git("add", ".")
        self.git("commit", "-qm", "base")

    def put(self, rel, text, mode=None, base=None):
        path = os.path.join(base or self.d, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        if mode:
            os.chmod(path, mode)
        return path

    def read(self, path):
        with open(os.path.join(self.d, path)) as fh:
            return fh.read()

    def git(self, *args, cwd=None, env=None):
        return subprocess.run(["git", *args], cwd=cwd or self.d, capture_output=True, text=True, env=dict(self.env, **(env or {})))

    def setup_cmd(self, *args, root=None):
        p = subprocess.run([sys.executable, BIN, "setup", *args, "--project", root or self.d], capture_output=True, text=True, env=self.env)
        self.assertIn(p.returncode, (0, 2), p.stdout + p.stderr)
        return p.stdout

    def stage_bad(self, cwd=None):
        self.put(BAD, "<?php\n", base=cwd)
        self.git("add", "-f", "src", cwd=cwd)

    def assert_blocked(self, p):
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("review-no-appbundle", p.stderr)


class InstallTest(Repo):
    def test_install_blocks_ordinary_commit_forms_and_is_idempotent(self):
        out = self.setup_cmd("hooks")
        self.assertEqual(out.count("created"), 3, out)
        before = [self.read(".git/hooks/" + n) for n in reviewhooks.HOOKS]
        self.assertEqual(self.setup_cmd("hooks").count("unchanged"), 3)
        self.assertEqual(before, [self.read(".git/hooks/" + n) for n in reviewhooks.HOOKS])
        self.put("src/A.php", "<?php\n")
        self.git("add", "src")
        p = self.git("commit", "-qm", "ok")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.stage_bad()
        self.assert_blocked(self.git("commit", "-qm", "x"))
        self.assert_blocked(self.git("commit", "-qam", "x"))
        p = subprocess.run("FOO=1 %s commit -qm x" % shutil.which("git"), shell=True, cwd=self.d, capture_output=True, text=True, env=self.env)
        self.assert_blocked(p)
        p = self.git("commit", "-qm", "x", env={"ORO_ATLAS_ENFORCE": "0"})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("review-no-appbundle", p.stderr)
        self.put("src/B.php", "<?php\n")
        self.git("add", "src")
        self.assert_blocked(self.git("commit", "-qm", "about AppBundle/ things"))

    def test_existing_hook_runs_first_unchanged_and_its_failure_stops(self):
        body = '#!/usr/bin/env bash\necho "mine $(basename "$0") $#" >> ran\nif [ -f fail ]; then exit 3; fi\nexit 0\n'
        path = self.put(".git/hooks/pre-commit", body, 0o755)
        self.assertIn("chained after the existing hook", self.setup_cmd("hooks"))
        self.stage_bad()
        self.assert_blocked(self.git("commit", "-qm", "x"))  # the original ends in `exit 0`; the review still runs
        self.assertEqual(self.read("ran"), "mine pre-commit 0\n")
        self.put("fail", "")
        p = self.git("commit", "-qm", "x")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("review-no-appbundle", p.stderr)
        self.assertIn("removed from the hook", self.setup_cmd("hooks", "--uninstall"))
        self.assertEqual(self.read(path), body)
        self.assertFalse(os.path.exists(os.path.join(self.d, ".git/hooks/pre-push")))

    def test_pre_push_keeps_stdin_and_args_and_gates_the_ticket_branch(self):
        remote = os.path.join(self.tmp, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True, env=self.env)
        self.git("remote", "add", "origin", remote)
        self.git("branch", "-M", "main")
        self.put(".git/hooks/pre-push", '#!/bin/sh\necho "$1" > args\ncat > refs\n', 0o755)
        self.setup_cmd("hooks")
        self.put(".oro-ai/config.json", "{}\n")
        self.git("checkout", "-qb", "feature/BUC-1")
        self.put("src/A.php", "<?php\n")
        self.git("add", "src")
        self.git("commit", "-qm", "code")
        p = self.git("push", "origin", "HEAD")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("review-ticket-push", p.stderr)
        self.assertEqual(self.read("args"), "origin\n")
        self.assertIn("refs/heads/feature/BUC-1", self.read("refs"))
        head = self.git("rev-parse", "HEAD").stdout.strip()
        self.put(".oro-ai/task/BUC-1/review.md", "Verdict: skipped - test\nRange: %s..%s\n" % (head, head))
        self.assertEqual(self.git("push", "-q", "origin", "HEAD").returncode, 0)

    def test_husky_keeps_working_and_static_setup_leaves_it_alone(self):
        self.put(".husky/_/h", '#!/usr/bin/env sh\nn=$(basename "$0")\ns=$(dirname "$(dirname "$0")")/$n\n[ ! -f "$s" ] && exit 0\nsh -e "$s" "$@"\n')
        shim = '#!/usr/bin/env sh\n. "$(dirname "$0")/h"\n'
        for name in reviewhooks.HOOKS:
            self.put(".husky/_/" + name, shim, 0o755)
        self.put(".husky/pre-commit", "echo husky >> ran\n")
        self.git("config", "core.hooksPath", ".husky/_")
        out = self.setup_cmd("sync")
        self.assertIn("pre-commit: NOT installed", out)
        self.assertEqual(out.count("chained after"), 3, out)
        self.stage_bad()
        self.assert_blocked(self.git("commit", "-qm", "x"))
        self.assertEqual(self.read("ran"), "husky\n")
        self.assertEqual(self.git("config", "core.hooksPath").stdout.strip(), ".husky/_")

    def test_files_we_may_not_edit_are_left_alone_and_the_printed_line_works(self):
        self.git("config", "core.hooksPath", ".githooks")
        tracked = "#!/bin/sh\necho t >/dev/null\n"
        self.put(".githooks/pre-commit", tracked, 0o755)
        self.git("add", ".githooks")
        self.git("commit", "-qm", "hooks", "--no-verify")
        self.put(".githooks/commit-msg", "#!/usr/bin/env python3\n", 0o755)
        os.symlink("pre-commit", os.path.join(self.d, ".githooks", "pre-push"))
        out = self.setup_cmd("hooks")
        self.assertEqual(out.count("NOT installed"), 3, out)
        self.assertEqual(self.read(".githooks/pre-commit"), tracked)
        self.assertIn("review-hooks", self.setup_cmd("status"))
        line = [x.strip() for x in out.splitlines() if x.strip().startswith('"$HOME') and "pre-commit" in x][0]
        os.makedirs(os.path.join(self.home, ".local", "bin"))
        os.symlink(BIN, os.path.join(self.home, ".local", "bin", "aaxis-oro"))
        self.put(".githooks/pre-commit", tracked + line + "\n", 0o755)
        self.stage_bad()
        self.assert_blocked(self.git("commit", "-qm", "x"))
        self.assertIn("pre-commit: unchanged", self.setup_cmd("hooks"))
        os.remove(os.path.join(self.home, ".local", "bin", "aaxis-oro"))
        self.assertEqual(self.git("commit", "-qm", "x").returncode, 0)

    def test_shared_hooks_directory_outside_the_repository_is_not_touched(self):
        shared = os.path.join(self.tmp, "shared")
        os.makedirs(shared)
        self.git("config", "core.hooksPath", shared)
        out = self.setup_cmd("sync")
        self.assertEqual(out.count("outside this repository"), 3, out)
        self.assertEqual(os.listdir(shared), [])

    def test_hooks_cover_linked_worktrees(self):
        self.setup_cmd("hooks")
        wt = os.path.join(self.tmp, "wt")
        self.assertEqual(self.git("worktree", "add", "-q", "-b", "other", wt).returncode, 0)
        self.stage_bad(wt)
        self.assert_blocked(self.git("commit", "-qm", "x", cwd=wt))
        self.assertIn("unchanged", self.setup_cmd("hooks", root=wt))

    def test_hooks_created_in_a_tree_directory_are_excluded_from_git(self):
        self.git("config", "core.hooksPath", ".githooks")
        self.setup_cmd("hooks")
        self.assertNotIn(".githooks", self.git("status", "--porcelain").stdout)

    def test_project_in_a_subdirectory(self):
        for rel in ("composer.lock", "bin/console", "composer.json"):
            self.put("app/" + rel, self.read(rel))
        sub = os.path.join(self.d, "app")
        os.remove(os.path.join(self.d, "bin", "console"))
        self.setup_cmd("hooks", root=sub)
        self.put("app/src/A.php", "<?php\n")
        self.git("add", "app/src")
        p = self.git("commit", "-qm", "AppBundle/ here")
        self.assert_blocked(p)

    def session_start(self, **env):
        code = ("import sys, json; sys.path[:0] = [%r, %r, %r]; import sessionstart_githooks as h; "
                "print(json.dumps(h.decide({'cwd': %r})))" % (os.path.join(ROOT, "atlas", "hooks"), os.path.join(ROOT, "atlas"),
                                                             os.path.join(ROOT, "lib"), self.d))
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env=dict(os.environ, HOME=self.home, **env))
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_session_start_installs_silently_in_a_set_up_project_only(self):
        hook = os.path.join(self.d, ".git/hooks/pre-push")
        if os.path.exists(os.path.join(self.d, ".oro-ai/config.json")):
            os.remove(os.path.join(self.d, ".oro-ai/config.json"))
        self.assertIsNotNone(self.session_start())
        self.assertFalse(os.path.exists(hook))
        self.put(".oro-ai/config.json", "{}")
        self.assertIsNone(self.session_start(AAXIS_ORO_NO_AUTO_HOOKS="1"))
        self.assertFalse(os.path.exists(hook))
        self.assertIsNone(self.session_start())
        self.assertIn(reviewhooks.START, self.read(".git/hooks/pre-push"))

    def test_uninstall_stays_until_setup_is_run_again(self):
        self.put(".oro-ai/config.json", "{}")
        self.setup_cmd("hooks")
        self.setup_cmd("hooks", "--uninstall")
        self.assertIsNone(self.session_start())
        self.assertFalse(os.path.exists(os.path.join(self.d, ".git/hooks/pre-push")))
        self.setup_cmd("hooks")
        self.assertIsNone(self.git("config", "--get", "aaxis-oro.autoHooks").stdout.strip() or None)

    def test_dry_run_writes_nothing(self):
        self.assertIn("would be created", self.setup_cmd("hooks", "--dry-run"))
        self.assertFalse(os.path.exists(os.path.join(self.d, ".git/hooks/pre-commit")))

    def test_sync_static_hook_and_review_block_coexist(self):
        self.put("bitbucket-pipelines.yml", "script:\n  - vendor/bin/phpstan analyse\n")
        self.put(".oro-ai/config.json", json.dumps({"precommit": {"atlas": True}}))
        first = self.setup_cmd("sync")
        self.assertIn("pre-commit: created", first)
        hook = self.read(".git/hooks/pre-commit")
        self.assertIn(reviewhooks.START, hook)
        self.assertNotIn("atlas precommit", hook)
        second = self.setup_cmd("sync")
        self.assertIn("pre-commit: unchanged", second)
        self.assertNotIn(".bak-", second)
        self.assertEqual(hook, self.read(".git/hooks/pre-commit"))
        self.assertRegex(self.setup_cmd("status"), r"review-hooks +ok")


class NeverBlockWhenBrokenTest(Repo):
    def run_with(self, plugin_bin, path=None):
        self.setup_cmd("hooks")
        hook = os.path.join(self.d, ".git/hooks/pre-commit")
        text = self.read(hook).replace(BIN, plugin_bin)
        self.put(".git/hooks/pre-commit", text, 0o755)
        os.remove(os.path.join(self.d, ".git/hooks/commit-msg"))
        self.stage_bad()
        tools = os.path.join(self.tmp, "tools")
        os.makedirs(tools)
        for name in ("git", "sh") + (() if path == "no-python" else ("env", "python3")):
            os.symlink(shutil.which(name), os.path.join(tools, name))
        return self.git("commit", "-qm", "x", env={"PATH": tools})

    def test_missing_plugin(self):
        p = self.run_with("/nonexistent/aaxis-oro")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("WARNING: pre-commit review check skipped", p.stderr)

    def test_missing_python(self):
        p = self.run_with(BIN, path="no-python")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("WARNING: pre-commit review check skipped", p.stderr)

    def test_crashing_plugin_under_a_set_e_hook(self):
        self.put(".git/hooks/pre-commit", "#!/bin/sh -eu\necho orig\n", 0o755)
        broken = self.put("broken", "#!/bin/sh\nexit 64\n", 0o755, base=self.tmp)
        p = self.run_with(broken)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("did not run (exit 64)", p.stderr)

    def test_crashing_plugin(self):
        broken = self.put("broken", "#!/bin/sh\nexit 1\n", 0o755, base=self.tmp)
        p = self.run_with(broken)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("did not run (exit 1)", p.stderr)


class SessionStartTest(Repo):
    def note(self):
        p = subprocess.run([sys.executable, os.path.join(ROOT, "atlas", "hooks", "sessionstart.py")], capture_output=True, text=True,
                           input=json.dumps({"source": "compact", "cwd": self.d, "session_id": "s"}), env=self.env)
        return p.stdout

    def test_note_until_installed(self):
        self.assertIn("git review hooks not installed (pre-commit, commit-msg, pre-push)", self.note())
        self.setup_cmd("hooks")
        self.assertNotIn("review hooks not installed", self.note())


if __name__ == "__main__":
    unittest.main()
