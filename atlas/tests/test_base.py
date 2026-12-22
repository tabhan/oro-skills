"""The recorded base branch: asked, never guessed; unknown is never "no changes"."""
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_review import EXE, TicketBranchBase  # noqa: E402

from atlas import task  # noqa: E402


class BaseBranchTest(TicketBranchBase):
    """feature/BUC-9 cut from release/6.1, which is one commit ahead of the initial branch; no record yet."""

    def setUp(self):
        super().setUp()
        self.git("config", "--unset", "branch.feature/BUC-9.aaxisBase")
        self.git("branch", "-m", "master", "trunk")
        self.git("branch", "release/6.1", "trunk")

    def cli(self, *args, root=None):
        return subprocess.run([sys.executable, EXE, "task", *args], cwd=root or self.root, capture_output=True, text=True,
                              env=dict(os.environ, HOME=self.home))

    def test_record_and_show(self):
        for name in ("release/6.1", "trunk"):
            self.assertEqual(self.cli("base", name).returncode, 0)
            shown = self.cli("base")
            self.assertEqual((shown.returncode, shown.stdout.strip()), (0, name))
            self.assertIn("src/Foo/A.php", task.branch_files(self.root))

    def test_remote_copy_preferred_for_a_bare_name(self):
        self.git("update-ref", "refs/remotes/origin/release/6.1", "trunk")
        self.cli("base", "release/6.1")
        self.assertEqual(self.cli("base").stdout.strip(), "origin/release/6.1")

    def test_bad_base_is_refused(self):
        self.git("update-ref", "refs/remotes/origin/feature/BUC-9", "HEAD")
        for name in ("nope", "feature/BUC-9", "origin/feature/BUC-9", "HEAD", self.sha("trunk")):
            self.assertEqual(self.cli("base", name).returncode, 64, name)
        self.assertIsNone(task.recorded_base(self.root))

    def assert_blocked(self, why):
        self.assertIsNone(task.branch_files(self.root))
        check = self.task_check()
        self.assertEqual(check.returncode, 1, check.stdout)
        self.assertIn(why, check.stdout)
        self.assertIn("aaxis-oro task base <branch>", check.stdout)
        push = self.push()
        self.assertNotEqual(push.returncode, 0)
        self.assertIn(why, push.stderr)
        small = self.cli("small")
        self.assertEqual(small.returncode, 1)
        self.assertIn(why, small.stdout)

    def test_unrecorded_blocks_even_though_a_guessable_branch_exists(self):
        self.git("branch", "main", "trunk")
        self.assert_blocked("no base branch recorded")
        self.assertIn("suggest main", self.task_check().stdout)
        self.assertIn("no base branch recorded", self.cli("init").stdout)

    def test_nothing_to_suggest(self):
        self.assert_blocked("no base branch recorded")
        self.assertNotIn("suggest", self.task_check().stdout)

    def test_deleted_recorded_base_is_reported_not_replaced(self):
        self.git("branch", "main", "trunk")
        self.cli("base", "release/6.1")
        self.git("branch", "-D", "release/6.1")
        self.assert_blocked("recorded base release/6.1")

    def test_branch_without_own_commits_pushes_without_a_record(self):
        self.git("checkout", "-qb", "feature/BUC-11", "release/6.1")
        self.assertNotEqual(self.push().returncode, 0)  # nothing on a remote says so yet
        self.git("update-ref", "refs/remotes/origin/feature/BUC-11", "HEAD")
        self.assertNotEqual(self.push().returncode, 0)  # its own remote copy proves nothing
        self.git("update-ref", "refs/remotes/origin/release/6.1", "release/6.1")
        self.assertEqual(self.push().returncode, 0, self.push().stderr)
        self.assertEqual(self.task_check().returncode, 1)

    def test_unrecorded_push_message_is_for_a_person(self):
        err = self.push().stderr
        self.assertIn("record the branch it was cut from: aaxis-oro task base <branch>", err)
        self.assertIn("only if the branch has code commits", err)

    def test_base_warns_when_the_branch_has_no_commits_beyond_it(self):
        self.assertNotIn("warning", self.cli("base", "trunk").stdout)
        self.git("branch", "same", "HEAD")
        self.assertIn("no commits beyond same", self.cli("base", "same").stdout)

    def test_range_and_base_values_are_never_git_options(self):
        victim = os.path.join(self.tmp.name, "victim")
        with open(victim, "w") as fh:
            fh.write("keep")
        for value in ("--output=" + victim, "HEAD..--output=" + victim, "--output=%s...HEAD" % victim, ""):
            p = subprocess.run([sys.executable, EXE, "review", "check", "--range=" + value], cwd=self.root,
                               capture_output=True, text=True, env=dict(os.environ, HOME=self.home))
            self.assertEqual(p.returncode, 64, value)
        self.git("config", "branch.feature/BUC-9.aaxisBase", "--output=" + victim)
        self.assertIsNone(task.branch_files(self.root))
        self.assertEqual(self.cli("base", "--", "--output=" + victim).returncode, 64)
        with open(victim) as fh:
            self.assertEqual(fh.read(), "keep")

    def test_covering_review_still_allows_the_push(self):
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("trunk"), self.sha()))
        self.assertEqual(self.push().returncode, 0)
        self.assertEqual(self.task_check().returncode, 1)
        self.cli("base", "trunk")
        self.assertEqual(self.task_check().returncode, 0, self.task_check().stdout)

    def test_record_is_shared_by_worktrees_and_is_per_branch(self):
        self.cli("base", "trunk")
        wt = os.path.join(self.tmp.name, "wt")
        self.git("checkout", "-q", "trunk")
        self.assertIsNone(task.recorded_base(self.root))
        self.git("worktree", "add", "-q", wt, "feature/BUC-9")
        self.assertEqual(task.resolve_base(wt), ("trunk", ""))


if __name__ == "__main__":
    unittest.main()
