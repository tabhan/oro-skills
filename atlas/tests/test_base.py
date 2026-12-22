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
