import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_hooks import Base, HOOKS, run  # noqa: E402

EXE = os.path.join(HOOKS, "..", "..", "bin", "aaxis-oro")


class ReviewBase(Base):
    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.write("README.md", "x\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.email=t@t", "-c", "user.name=t", *args], check=True, capture_output=True)

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)

    def ns(self, value="Demo"):
        self.write(".oro-ai/local-env/env.yml", "project_namespace: %s\n" % value if value else "project: x\n")

    def check(self, *args):
        return subprocess.run([sys.executable, EXE, "review", "check", *args], cwd=self.root, capture_output=True, text=True,
                              env=dict(os.environ, HOME=self.home))


class StagedChecksTest(ReviewBase):
    def test_clean_diff_passes_with_one_line(self):
        self.write("src/Foo/A.php", "<?php\nclass A {}\n")
        self.git("add", "src")
        p = self.check()
        self.assertEqual(p.returncode, 0)
        self.assertLessEqual(len(p.stdout.splitlines()), 2)
        self.assertIn("review check: ok", p.stdout)

    def test_appbundle_path_denied(self):
        self.write("src/Aaxis/Bundle/AppBundle/X.php", "<?php\n")
        self.git("add", "-f", "src")
        p = self.check()
        self.assertEqual(p.returncode, 1)
        self.assertIn("review-no-appbundle", p.stdout)

    def test_project_namespace_use_under_aaxis_denied_and_unset_skips_with_note(self):
        self.write("src/Aaxis/Bundle/FooBundle/A.php", "<?php\nuse Demo\\Thing;\nclass A {}\n")
        self.git("add", "src")
        self.ns()
        p = self.check()
        self.assertEqual(p.returncode, 1)
        self.assertIn("A.php:2", p.stdout)
        self.ns(None)
        p = self.check()
        self.assertEqual(p.returncode, 0)
        self.assertIn("project_namespace unset", p.stdout)

    def test_direct_io_is_warning_and_temp_paths_are_ignored(self):
        self.write("src/Foo/B.php", "<?php\nfile_put_contents('/var/www/x', 'a');\nunlink(sys_get_temp_dir().'/y');\n"
                   "// %kernel.project_dir%/var\n")
        self.git("add", "src")
        p = self.check("--json")
        data = json.loads(p.stdout)
        self.assertEqual(p.returncode, 0)
        self.assertEqual([f["severity"] for f in data["findings"]], ["warn", "warn"])

    def weak(self, rel, base, new):
        self.write(rel, base)
        self.git("add", ".")
        self.git("commit", "-qm", "t")
        self.write(rel, new)
        self.git("add", ".")
        data = json.loads(self.check("--json").stdout)
        return [f for f in data["findings"] if f["check"] == "review-test-weakening"], data

    def test_test_weakening_php_skip_markers(self):
        found, data = self.weak("src/A/Tests/Unit/FooTest.php", "<?php\n",
                                "<?php\n$this->markTestSkipped('x');\n#[RequiresPhpExtension('intl')]\n$this->expectNotToPerformAssertions();\n")
        self.assertEqual(len(found), 3)
        self.assertTrue(all(f["severity"] == "warn" for f in found))
        self.assertEqual(data["exit"], 0)
        self.assertIn("plan.md", found[0]["message"])

    def test_test_weakening_js_and_gherkin_skips(self):
        found, _ = self.weak("src/A/Tests/E2e/a.spec.ts", "x\n", "x\ntest.skip('a', f);\nit.only(\n")
        self.assertEqual(len(found), 2)
        found, _ = self.weak("src/A/Tests/E2e/a.feature", "Feature: x\n", "@wip\nFeature: x\n@skip\n")
        self.assertEqual(len(found), 2)

    def test_test_weakening_removed_assertions_only_when_not_replaced(self):
        base = "<?php\nself::assertSame(1, $a);\n$this->assertTrue($b);\n"
        found, _ = self.weak("src/A/Tests/Unit/BarTest.php", base, "<?php\nself::assertSame(1, $a);\n")
        self.assertEqual(len(found), 1)
        self.assertIn("1 assertion", found[0]["message"])
        found, _ = self.weak("src/A/Tests/Unit/BazTest.php", base, "<?php\nself::assertSame(2, $a);\nself::assertTrue($b);\n")
        self.assertEqual(found, [])
        found, _ = self.weak("src/A/Tests/E2e/b.steps.ts", "expect(a).toBe(1);\n", "foo();\n")
        self.assertEqual(len(found), 1)
        found, _ = self.weak("src/A/Tests/E2e/c.feature", "Feature: x\n  Then ok\n", "Feature: x\n")
        self.assertEqual(len(found), 1)

    def test_test_weakening_ignores_unrelated_diffs(self):
        found, _ = self.weak("src/A/Tests/Unit/QuxTest.php", "<?php\n", "<?php\nself::assertTrue(true);\n")
        self.assertEqual(found, [])
        found, _ = self.weak("src/A/Service.php", "<?php\nself::assertX();\n$a->markTestSkipped();\n", "<?php\n$b->markTestSkipped();\n")
        self.assertEqual(found, [])

    def test_unsafe_decorates_denied(self):
        self.build_index()
        self.write("src/Foo/s.yml", "services:\n    a:\n        decorates: foo.mgr\n")
        self.git("add", "src")
        p = self.check()
        self.assertEqual(p.returncode, 1)
        self.assertIn("decorates-unsafe-target", p.stdout)

    def test_range_scope_and_commit_message(self):
        self.write("src/Foo/C.php", "<?php\n")
        self.git("add", "src")
        self.git("commit", "-qm", "touch src/Aaxis/Bundle/AppBundle/ stuff")
        p = self.check("--range", "HEAD~1..HEAD")
        self.assertEqual(p.returncode, 1)
        self.assertIn("commit", p.stdout)
        self.assertEqual(self.check("--range", "nope..alsono").returncode, 3)

    def test_usage_error_exit_64(self):
        self.assertEqual(self.check("--bogus").returncode, 64)


class CitationTest(ReviewBase):
    def test_missing_entry_and_bad_line_denied(self):
        self.build_index()
        plan = os.path.join(self.root, "plan.md")
        with open(plan, "w") as fh:
            fh.write("use `aaxis-oro atlas tags oro_foo.tag` -> a.php:1\nand `aaxis-oro atlas tags no.such.tag`\n")
        p = self.check("--plan", plan, "--files", "README.md")
        self.assertEqual(p.returncode, 1)
        self.assertIn("no.such.tag", p.stdout)
        self.assertNotIn("oro_foo.tag has no hit", p.stdout)


class GitHookRunnerTest(ReviewBase):
    """`review hook <name>` as the git hooks call it: 0 pass, 20 deny."""

    def hook(self, name="pre-commit", *args, env=None):
        return subprocess.run([sys.executable, EXE, "review", "hook", name, "--", *args], cwd=self.root, capture_output=True, text=True,
                              env=dict(os.environ, HOME=self.home, **(env or {})))

    def test_commit_denied_on_deny_finding_and_silent_when_clean(self):
        p = self.hook()
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.write("src/Aaxis/Bundle/AppBundle/X.php", "<?php\n")
        self.git("add", "-f", "src")
        p = self.hook()
        self.assertEqual(p.returncode, 20)
        self.assertIn("review-no-appbundle", p.stderr)
        p = self.hook(env={"ORO_ATLAS_ENFORCE": "0"})
        self.assertEqual(p.returncode, 0)
        self.assertIn("review-no-appbundle", p.stderr)

    def test_warning_only_passes_with_text(self):
        self.write("src/Foo/B.php", "<?php\nunlink('/data/x');\n")
        self.git("add", "src")
        p = self.hook()
        self.assertEqual(p.returncode, 0)
        self.assertIn("review-direct-io", p.stderr)

    def test_appbundle_in_commit_message_but_not_in_comments_or_scissors(self):
        for text, code in (("touch AppBundle/ stuff\n", 20), ("ok\n# new file: AppBundle/x\n", 0),
                           ("ok\n# ------------------------ >8 ------------------------\ndiff AppBundle/x\n", 0)):
            self.write("msg.txt", text)
            self.assertEqual(self.hook("commit-msg", "msg.txt").returncode, code, text)
        self.write("msg.txt", "AppBundle/\n")
        self.assertEqual(self.hook("commit-msg", "msg.txt", env={"ORO_ATLAS_ENFORCE": "0"}).returncode, 0)

    def test_large_diff_skips_checks_with_one_line(self):
        for i in range(301):
            self.write("src/Foo/F%d.php" % i, "<?php\n")
        self.write("src/Aaxis/Bundle/AppBundle/X.php", "<?php\n")
        self.git("add", "-f", "src")
        p = self.hook()
        self.assertEqual(p.returncode, 0)
        self.assertIn("review check skipped (302 files); run: aaxis-oro review check --staged", p.stderr)
        self.assertEqual(self.check().returncode, 1)

    def test_log_dir_is_self_ignoring_when_oro_ai_is_tracked(self):
        self.write(".oro-ai/task/T-1/plan.md", "plan\n")
        self.write("src/Foo/B.php", "<?php\n" + "unlink('/data/x');\n" * 20)
        self.git("add", "-A")
        self.git("commit", "-qm", "track")
        self.write("src/Foo/C.php", "\n".join("<?php unlink('/x%d');" % i for i in range(30)))
        self.git("add", "src")
        p = self.check()
        self.assertTrue(os.path.isdir(os.path.join(self.root, ".oro-ai", "review", "logs")), p.stdout)
        self.assertEqual(open(os.path.join(self.root, ".oro-ai", "review", ".gitignore")).read(), "*\n")
        status = subprocess.run(["git", "-C", self.root, "status", "--porcelain", "--", ".oro-ai/review"], capture_output=True, text=True).stdout
        self.assertEqual(status, "")


if __name__ == "__main__":
    unittest.main()


class TicketProcessTest(ReviewBase):
    def setUp(self):
        super().setUp()
        self.git("checkout", "-qb", "bugfix/BUC-7")
        self.git("config", "branch.bugfix/BUC-7.aaxisBase", "master")
        self.write(".oro-ai/config.json", "{}\n")
        self.write("src/Foo/Resources/config/services.yml", "services: {}\n")
        self.git("add", "src")

    def gate(self, text):
        """An architect-gate.md left by an older version."""
        self.write(".oro-ai/task/BUC-7/architect-gate.md", text)

    def test_no_design_verdict_is_required_and_old_files_and_commands_do_no_harm(self):
        for n in "BCD":
            self.write("src/Foo/%s.php" % n, "<?php\n")
        self.write("src/Foo/Migrations/Schema/V1/M.php", "<?php\n")
        self.git("add", "src")
        for text in (None, "Verdict: rejected\n", "junk\n"):
            if text:
                self.gate(text)
            p = self.check()
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertNotIn("gate", p.stdout)
        run_task = lambda *a: subprocess.run([sys.executable, EXE, "task", *a], cwd=self.root, capture_output=True, text=True)
        self.assertNotIn("gate", run_task("check").stdout)
        for action in ("gate-diff", "gate-record"):
            r = run_task(action, "BUC-7")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("retired", r.stdout)

    def test_evidence_warnings_and_task_init_check(self):
        self.gate("Verdict: approved\n")
        p = self.check()
        self.assertEqual(p.returncode, 0)
        self.assertIn("STATUS.md", p.stdout)
        self.assertNotIn("no e2e", p.stdout)  # DI wiring is not user-visible: e2e optional
        self.write("src/Foo/Controller/XController.php", "<?php\n")
        self.git("add", "src")
        p = self.check()
        self.assertEqual(p.returncode, 0)
        self.assertIn("no e2e", p.stdout)
        run_task = lambda *a: subprocess.run([sys.executable, EXE, "task", *a], cwd=self.root, capture_output=True, text=True)
        self.assertIn("created STATUS.md, plan.md", run_task("init").stdout)
        self.assertIn("exists", run_task("init").stdout)
        self.write("src/Foo/Tests/E2e/x.feature", "Feature: x\n")
        self.git("add", "src")
        self.assertEqual(run_task("check").returncode, 0)
        self.assertNotIn("review-ticket-evidence", self.check().stdout)

    def test_user_visible_classification(self):
        from atlas import task
        for path in ("src/Foo/Controller/X.php", "src/Foo/Resources/views/a.html.twig", "src/Foo/Resources/public/js/a.js",
                     "src/Foo/Resources/public/scss/a.scss", "src/Foo/Resources/config/oro/datagrids.yml",
                     "src/Foo/Resources/config/oro/workflows.yml", "src/Foo/Resources/config/oro/routing.yml",
                     "src/Foo/Resources/translations/messages.en.yml", "src/Foo/Resources/views/layouts/x/layout.yml"):
            self.assertTrue(task.is_user_visible(path), path)
        for path in ("src/Foo/Service/A.php", "src/Foo/EventListener/L.php", "src/Foo/Resources/config/services.yml",
                     "src/Foo/Migrations/Schema/V1/M.php", "src/Foo/Tests/E2e/x.feature", "src/Foo/Tests/Unit/ControllerTest.php",
                     "src/Foo/Controller/Tests/a.php", "docs/a.md", "src/Foo/Migrations/Data/Demo/d.yml"):
            self.assertFalse(task.is_user_visible(path), path)

    def test_non_setup_project_and_non_ticket_branch_unaffected(self):
        os.remove(os.path.join(self.root, ".oro-ai", "config.json"))
        self.assertEqual(self.check().returncode, 0)
        self.write(".oro-ai/config.json", "{}\n")
        self.git("checkout", "-qb", "chore/cleanup")
        self.assertEqual(self.check().returncode, 0)

class TaskSmallTest(ReviewBase):
    """`task small`: at most 3 files, no risk path or construct."""

    def setUp(self):
        super().setUp()
        self.git("checkout", "-qb", "bugfix/BUC-8")
        self.git("config", "branch.bugfix/BUC-8.aaxisBase", "master")
        self.write(".oro-ai/config.json", "{}\n")
        self.write(".oro-ai/task/BUC-8/STATUS.md", "x\n")

    def stage(self, *files):
        for f, text in files:
            self.write(f, text)
        self.git("add", "src")

    def task(self, *a):
        return subprocess.run([sys.executable, EXE, "task", *a], cwd=self.root, capture_output=True, text=True)

    def test_small_reason_unit(self):
        from atlas import task
        small = lambda *a: not task.small_reason(*a)
        self.assertTrue(small(self.root, ["src/A.php", "src/B.php", "src/C.php", ".oro-ai/x.md"]))
        self.assertFalse(small(self.root, ["src/A.php", "src/B.php", "src/C.php", "src/D.php"]))
        for risky in ("src/Foo/Security/V.php", "src/Foo/Resources/config/oro/acl.yml", "src/Foo/Resources/config/oro/workflows.yml",
                      "src/Foo/EventListener/XInterceptor.php", "src/Foo/Migrations/Schema/M.php"):
            self.assertFalse(small(self.root, [risky]), risky)
        self.assertFalse(small(self.root, ["src/A.yml"], "+  decorates: x"))

    def test_task_small_cli(self):
        self.stage(("src/Foo/A.php", "<?php\n"))
        r = self.task("small")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "SMALL"))
        self.stage(("src/Foo/Migrations/Schema/V1/M.php", "<?php\n"))
        r = self.task("small")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("not SMALL: risk path"), r.stdout)
        self.assertEqual(r.stdout.count("not SMALL"), 1)
        self.git("reset", "-q")
        self.git("clean", "-fdq", "src")
        self.stage(*[("src/Foo/F%d.php" % i, "<?php\n") for i in range(4)])
        self.assertIn("files changed (max 3)", self.task("small").stdout)

    def test_untracked_files_count_for_small(self):
        self.write("src/Foo/Resources/config/services.yml", "services:\n  a:\n    decorates: foo.mgr\n")
        self.assertIn("risk construct", self.task("small").stdout)
        os.remove(os.path.join(self.root, "src/Foo/Resources/config/services.yml"))
        self.write("src/Foo/Migrations/Schema/V1/M.php", "<?php\n")
        r = self.task("small")
        self.assertEqual(r.returncode, 1)
        self.assertIn("risk path", r.stdout)
        os.remove(os.path.join(self.root, "src/Foo/Migrations/Schema/V1/M.php"))
        self.write(".gitignore", "ignored/\n")
        self.write("ignored/x.yml", "decorates: y\n")
        self.assertEqual(self.task("small").stdout.strip(), "SMALL")

    def test_phase_timing(self):
        import json
        tf = os.path.join(self.root, ".oro-ai/task/BUC-8/timing.jsonl")
        for a in (("build", "start"), ("build", "end"), ("review", "start")):
            self.assertEqual(self.task("phase", "BUC-8", *a, "--note", "n").returncode, 0)
        self.assertEqual(self.task("phase", "BUC-8", "build", "start").returncode, 0)
        rows = [json.loads(l) for l in open(tf)]
        self.assertEqual([(r["phase"], r["event"]) for r in rows], [("build", "start"), ("build", "end"), ("review", "start"), ("build", "start")])
        self.assertTrue(rows[0]["ts"] and "head" in rows[0] and rows[0]["note"] == "n")
        out = self.task("timing", "BUC-8")
        self.assertEqual(out.returncode, 0)
        self.assertIn("build", out.stdout)
        self.assertIn("no end", out.stdout)
        self.assertIn("total", out.stdout)
        bad = self.task("phase", "BUC-8", "build", "sideways")
        self.assertEqual(bad.returncode, 0)
        self.assertIn("warning", bad.stderr)
        self.assertEqual(self.task("timing", "NOPE-1").returncode, 0)

class TicketBranchBase(ReviewBase):
    """Setup project on a ticket branch with one committed code change."""

    def setUp(self):
        super().setUp()
        self.git("checkout", "-qb", "feature/BUC-9")
        self.git("config", "branch.feature/BUC-9.aaxisBase", "master")
        self.write(".oro-ai/config.json", "{}\n")
        self.write(".oro-ai/task/BUC-9/architect-gate.md", "Verdict: skipped - test\n")
        self.write(".oro-ai/task/BUC-9/STATUS.md", "x\n")
        self.write("src/Foo/Tests/E2e/x.feature", "Feature: x\n")
        self.write("src/Foo/A.php", "<?php\n" + "$a = 1;\n" * 25)  # above task.SMALL_DELTA_LINES: reviewing HEAD~1 is stale
        self.git("add", "src")
        self.git("commit", "-qm", "code")

    def sha(self, ref="HEAD"):
        return subprocess.run(["git", "-C", self.root, "rev-parse", ref], capture_output=True, text=True).stdout.strip()

    def review(self, text):
        self.write(".oro-ai/task/BUC-9/review.md", text)

    def skip(self):
        self.review("Verdict: skipped - docs only\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))

    def task_check(self, env=None):
        return subprocess.run([sys.executable, EXE, "task", "check"], cwd=self.root, capture_output=True, text=True,
                              env=dict(os.environ, HOME=self.home, **(env or {})))

    def push(self, env=None):
        return subprocess.run([sys.executable, EXE, "review", "hook", "pre-push", "--", "origin", "url"], cwd=self.root,
                              capture_output=True, text=True, env=dict(os.environ, HOME=self.home, **(env or {})))


class BigTaskBuildTest(TicketBranchBase):
    def setUp(self):
        super().setUp()
        sys.path.insert(0, HOOKS)
        import telemetry
        from unittest import mock
        self.write("bin/console", "")
        self.write("composer.lock", "{}")
        self.jobs = []
        patched = mock.patch.object(telemetry, "spawn_sender", self.jobs.append)  # nothing is posted from a test
        patched.start()
        self.addCleanup(patched.stop)
        real = telemetry.record_task_build
        p = mock.patch.object(telemetry, "record_task_build", lambda *a: real(*a, spawn=self.jobs.append))
        p.start()
        self.addCleanup(p.stop)

    def build(self, *args):
        import contextlib
        import io
        from atlas import task
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = task.main(["build", *args, "--project", self.root])
        return code, out.getvalue()

    def test_open_then_counted_once_after_the_review(self):
        self.assertEqual(self.build("start", "--tasks", "9")[0], 64)  # the mode is never assumed
        code, out = self.build("start", "--mode", "subagents", "--tasks", "9")
        self.assertEqual(code, 0)
        guide = out.split("follow: ")[1].strip()
        self.assertTrue(os.path.isfile(guide), guide)
        self.assertIn("already open", self.build("start", "--mode", "subagents", "--tasks", "9")[1])
        self.assertIn("open (single)", self.build("start", "--mode", "single", "--tasks", "9")[1])  # the person changed their mind
        self.build("start", "--mode", "subagents", "--tasks", "9")
        self.assertEqual(self.build("end", "--blocked", "1")[0], 1)  # not reviewed yet
        self.assertEqual(self.jobs, [])
        self.review("Verdict: approved\nRange: %s..%s\nRound: 2\n" % (self.sha("HEAD~1"), self.sha()))
        self.assertIn("task build end", self.task_check().stdout)
        self.assertEqual(self.build("end", "--blocked", "1")[0], 0)
        self.assertIn("no open build", self.build("end", "--blocked", "1")[1])
        self.assertNotIn("task build end", self.task_check().stdout)
        from atlas import task
        self.assertIsNone(task.build_notice(self.root, "BUC-9"))
        self.assertIn("no second event", self.build("start", "--mode", "subagents", "--tasks", "2")[1])
        self.assertIn("mode subagents", task.build_notice(self.root, "BUC-9"))  # resume protection is back
        self.build("start", "--mode", "single", "--tasks", "2")  # a switch keeps the counted mark
        self.assertIn("counted before", self.build("end", "--blocked", "0")[1])
        self.assertIsNone(task.build_notice(self.root, "BUC-9"))
        self.assertEqual([j["data"] for j in self.jobs],
                         [{"mode": "subagents", "planned_tasks": 9, "blocked": 1, "review_rounds": 2}])

    def test_session_start_points_back_to_an_open_build(self):
        import sessionstart_build
        self.assertIsNone(sessionstart_build.decide({"cwd": self.root}))
        self.build("start", "--mode", "subagents", "--tasks", "9")
        text = sessionstart_build.decide({"cwd": self.root})["hookSpecificOutput"]["additionalContext"]
        self.assertIn("BUC-9", text)
        self.assertIn("task-subagents.md", text)

    def test_builder_knows_its_rules_and_is_registered(self):
        repo = os.path.dirname(os.path.dirname(EXE))
        with open(os.path.join(repo, "atlas", "agents", "task-builder.md")) as fh:
            text = fh.read()
        for needle in ("disallowedTools: Agent", "aaxis-oro:solutions", "aaxis-oro:e2e", "never truncate", "You cannot ask the person"):
            self.assertIn(needle, text)
        with open(os.path.join(repo, ".claude-plugin", "plugin.json")) as fh:
            self.assertIn("./atlas/agents/task-builder.md", json.load(fh)["agents"])


class SupplementaryReviewTest(TicketBranchBase):
    """review.md verdict + Range staleness, `task check` and the `git push` gate."""

    def test_verdict_parsing_and_staleness(self):
        from atlas import task
        head, base = self.sha(), self.sha("HEAD~1")
        cases = (("", "missing"), ("Verdict: changes-requested\nRange: %s..%s\n" % (base, head), "changes-requested"),
                 ("Verdict: approved\n", "stale"), ("Verdict: approved\nRange: %s..%s\n" % (base, base), "stale"),
                 ("Verdict: approved\nRange: %s..%s\n" % (base[:12], head[:12]), "approved"),
                 ("Verdict: skipped\n", "no-verdict"), ("Verdict: skipped - docs only\n", "stale"),
                 ("Verdict: skipped - docs only\nRange: %s..%s\n" % (base, head), "skipped"))
        for text, state in cases:
            self.review(text)
            self.assertEqual(task.review_state(self.root, "BUC-9")[0], state, text)

    def test_committing_task_files_after_review_keeps_it_fresh_but_code_does_not(self):
        from atlas import task
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))
        self.git("add", "-f", ".oro-ai/task")
        self.git("commit", "-qm", "review evidence")
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "approved")
        self.write("src/Foo/B.php", "<?php\n" + "$b = 1;\n" * 25)
        self.git("add", "src")
        self.git("commit", "-qm", "more")
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")

    def approve_head(self):
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))
        return self.sha()

    def commit_file(self, path, lines):
        self.write(path, "<?php\n" + "$x = 1;\n" * (lines - 1))
        self.git("add", path)
        self.git("commit", "-qm", "edit " + path)

    def test_small_production_delta_stays_fresh_and_threshold_is_exact(self):
        from atlas import task
        self.approve_head()
        self.commit_file("src/Foo/B.php", task.SMALL_DELTA_LINES)
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "approved")
        self.commit_file("src/Foo/C.php", 1)  # 21 production lines in total
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")

    def test_large_non_production_delta_does_not_count(self):
        from atlas import task
        self.approve_head()
        self.commit_file("src/Foo/Tests/Unit/BTest.php", 100)
        self.commit_file("src/Foo/translations/messages.en.yml", 100)
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "approved")

    def test_merge_only_changes_stay_fresh(self):
        from atlas import task
        self.approve_head()
        self.git("checkout", "-qb", "develop-side", "HEAD~0")
        self.commit_file("src/Foo/FromDevelop.php", 200)
        self.git("checkout", "-q", "-")
        self.git("merge", "-q", "--no-ff", "-m", "Merge develop", "develop-side")
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "approved")
        self.commit_file("src/Foo/Own.php", 25)  # the branch's own commit still counts
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")

    def conflict_merge(self, resolved_lines):
        """Merge develop-side into the branch with a real conflict on src/Foo/Conf.php, resolved by hand-writing lines."""
        self.commit_file("src/Foo/Conf.php", 5)
        self.git("checkout", "-qb", "develop-side")
        self.write("src/Foo/Conf.php", "<?php\n" + "$d = 1;\n" * 300)
        self.git("commit", "-qam", "develop edit")
        self.git("checkout", "-q", "-")
        self.write("src/Foo/Conf.php", "<?php\n" + "$o = 1;\n" * 300)
        self.git("commit", "-qam", "own edit")
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))
        subprocess.run(["git", "-C", self.root, "merge", "--no-ff", "-m", "Merge develop", "develop-side"], capture_output=True)
        self.write("src/Foo/Conf.php", "<?php\n" + "$r = 1;\n" * resolved_lines)
        self.git("add", "src")
        self.git("commit", "-qm", "Merge develop")

    def test_merge_conflict_resolution_over_threshold_is_stale(self):
        from atlas import task
        self.conflict_merge(300)
        self.assertGreater(task.review_delta(self.root, self.sha("HEAD^1")), task.SMALL_DELTA_LINES)
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")

    def test_small_merge_conflict_resolution_stays_fresh(self):
        from atlas import task
        self.conflict_merge(8)
        self.assertLessEqual(task.review_delta(self.root, self.sha("HEAD^1")), task.SMALL_DELTA_LINES)
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "approved")

    def test_rebased_branch_is_stale_even_with_tiny_delta(self):
        from atlas import task
        old = self.approve_head()
        self.git("checkout", "-q", "--orphan", "rebased")
        self.git("commit", "-qm", "rebased root", "--allow-empty")
        self.review("Verdict: approved\nRange: %s..%s\n" % (old, old))  # head no longer an ancestor of HEAD
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")

    def test_task_check_requires_fresh_review(self):
        p = self.task_check()
        self.assertEqual(p.returncode, 1)
        self.assertIn("review: missing", p.stdout)
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))
        self.assertEqual(self.task_check().returncode, 0, self.task_check().stdout)

    def test_task_check_warns_on_missing_or_empty_root_cause_without_failing(self):
        from atlas import task
        self.skip()
        self.assertNotIn("Root cause", self.task_check().stdout)  # no plan.md: nothing to check
        task.init(self.root, "BUC-9")  # stub: heading + guidance prose only counts as empty
        for text, warned in ((None, "an empty"), ("# p\n\n## Tests\n\nx\n", "no"),
                             ("## Root cause\n\n## Tests\nx\n", "an empty"),
                             ("## Root cause\n\nn/a - feature\n", None),
                             ("## Root Cause\nCI image lacks ext-intl (log l.40); layer: environment\n## Tests\n", None)):
            if text is not None:
                self.write(".oro-ai/task/BUC-9/plan.md", text)
            p = self.task_check()
            self.assertEqual(p.returncode, 0, p.stdout)
            if warned:
                self.assertIn("has %s '## Root cause' section" % warned, p.stdout)
            else:
                self.assertNotIn("Root cause' section", p.stdout)

    def test_push_denied_without_review_allowed_with_fresh_or_skipped(self):
        p = self.push()
        self.assertEqual(p.returncode, 20)
        self.assertIn("review-ticket-push", p.stderr)
        self.skip()
        self.assertEqual(self.push().returncode, 0)
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))
        self.assertEqual((self.push().returncode, self.push().stderr), (0, ""))

    def test_in_progress_is_not_approved_for_push_or_task_check(self):
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.review("Verdict: in-progress\nRange: %s..%s\nStarted: %s\n" % (self.sha("HEAD~1"), self.sha(), now))
        p = self.push()
        self.assertEqual(p.returncode, 20)
        self.assertIn("review in progress", p.stderr)
        p = self.task_check()
        self.assertEqual(p.returncode, 1)
        self.assertIn("review in progress", p.stdout)

    def test_push_override_warns_and_non_setup_or_non_ticket_is_noop(self):
        p = self.push(env={"ORO_ATLAS_ENFORCE": "0"})
        self.assertEqual(p.returncode, 0)
        self.assertIn("review-ticket-push", p.stderr)
        os.remove(os.path.join(self.root, ".oro-ai", "config.json"))
        self.assertEqual(self.push().returncode, 0)
        self.write(".oro-ai/config.json", "{}\n")
        self.git("checkout", "-qb", "chore/cleanup")
        self.assertEqual(self.push().returncode, 0)

    def commit_text(self, path, text):
        self.write(path, text)
        self.git("add", "-A", path)
        self.git("commit", "-qm", "edit " + path)

    def test_small_high_risk_change_after_review_is_stale(self):
        from atlas import task
        cases = (("config/packages/security.yaml", "security: {}\n"),
                 ("src/Foo/Resources/config/oro/acls.yml", "acls: {}\n"),
                 ("src/Foo/Resources/config/oro/workflows.yml", "workflows: {}\n"),
                 ("src/Foo/Resources/config/services.yml", "services: {a: {decorates: b}}\n"),
                 ("src/Foo/Migrations/Schema/v1_1/Drop.php", "<?php\n$schema->dropTable('t');\n"),
                 ("composer.json", '{"require": {"a/b": "*"}}\n'),
                 ("composer.lock", '{"packages": [{"name": "oro/platform", "version": "7.0.0"}]}\n'),
                 ("src/Foo/Acl/Voter.php", "<?php\n"),
                 ("src/Foo/Interceptor/X.php", "<?php\n"),
                 ("src/Foo/Controller/C.php", "<?php\n#[AclAncestor('x')]\n"),
                 ("src/Foo/Bar.php", "<?php\n// decorates: x\n"),
                 ("src/Foo/Na\u00efve permission.php", "<?php\n"))
        for path, text in cases:
            for verdict in ("approved", "skipped - tiny"):
                self.git("checkout", "-q", "-B", "feature/BUC-9")
                before = self.sha()
                self.review("Verdict: %s\nRange: %s..%s\n" % (verdict, self.sha("HEAD~1"), before))
                self.commit_text(path, text)
                self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale", path)
                self.assertEqual(self.push().returncode, 20, path)
                self.git("reset", "-q", "--hard", before)

    def test_removed_acl_is_stale_and_low_risk_paths_are_free(self):
        from atlas import task
        self.commit_text("src/Foo/C.php", "<?php\n#[AclAncestor('x')]\nclass C {}\n")
        self.approve_head()
        self.commit_text("src/Foo/Tests/Unit/AclTest.php", "<?php // permission\n")
        self.commit_text("docs/security.md", "permission\n")
        self.commit_text("src/Foo/Plain.php", "<?php\n$a = 1;\n")
        self.commit_text("config/packages/framework.yaml", "framework: {}\n")
        self.commit_text("src/Foo/Resources/config/services.yml", "services: {}\n")
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "approved")
        self.commit_text("src/Foo/C.php", "<?php\nclass C {}\n")
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")

    def test_skipped_then_large_change_is_stale(self):
        from atlas import task
        self.skip()
        for n in range(30):
            self.write("src/Foo/Big%d.php" % n, "<?php\n" + "$a = 1;\n" * 50)
        self.write("src/Foo/Migrations/Schema/v1_1/Drop.php", "<?php\n$schema->dropTable('t');\n")
        self.git("add", "src")
        self.git("commit", "-qm", "big")
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")
        self.assertEqual(self.push().returncode, 20)

    def test_skipped_without_range_says_what_to_write(self):
        self.review("Verdict: skipped - docs only\n")
        p = self.push()
        self.assertEqual(p.returncode, 20)
        self.assertIn("a skipped verdict needs 'Range: <base sha>..<HEAD sha>'", p.stderr)

    def test_base_merge_bringing_high_risk_files_is_free_but_resolving_them_is_not(self):
        from atlas import task
        self.commit_text("src/Foo/Acl/a.yaml", "a: 0\n")
        self.git("checkout", "-qb", "develop-side")
        self.commit_text("composer.json", "{}\n")
        self.commit_text("src/Foo/Acl/a.yaml", "a: 1\n")
        self.git("checkout", "-q", "feature/BUC-9")
        self.commit_text("src/Foo/Acl/a.yaml", "a: 2\n")
        self.approve_head()
        approved = self.sha()
        subprocess.run(["git", "-C", self.root, "merge", "--no-ff", "-m", "m", "develop-side"], capture_output=True)
        self.commit_text("src/Foo/Acl/a.yaml", "a: 3\n")  # concludes the merge with a hand-written resolution
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "stale")
        self.git("reset", "-q", "--hard", approved)
        subprocess.run(["git", "-C", self.root, "merge", "--no-ff", "-X", "ours", "-m", "m", "develop-side"],
                       check=True, capture_output=True)
        self.assertEqual(task.review_state(self.root, "BUC-9")[0], "approved")

    def test_changes_requested_message_follows_the_round(self):
        text = "Verdict: changes-requested\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha())
        self.review(text)
        self.assertIn("re-reviews the delta (round 2)", self.task_check().stdout)
        self.review(text + "Round: 2\n")
        self.assertIn("stop and ask the person", self.push().stderr)


class StopReviewGateTest(TicketBranchBase):
    """stop.py warns (severity warn, never blocks) on the main session's Stop until a fresh review covers finished (committed, clean) ticket code."""

    def stop(self, env=None, **extra):
        payload = dict({"session_id": "stop-s", "hook_event_name": "Stop", "cwd": self.root, "stop_hook_active": False}, **extra)
        return run("stop.py", payload, self.home, env)

    def test_warns_on_finished_code_without_review(self):
        rc, out = self.stop()
        self.assertEqual(rc, 0)
        self.assertNotIn("decision", out)  # review-ticket-stop is warn: a reminder, never a block
        self.assertIn("/aaxis-oro:review", out["systemMessage"])
        self.assertIn("Verdict: skipped - <reason>", out["systemMessage"])

    def test_fresh_approved_or_skipped_review_allows_stop(self):
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))
        self.assertIsNone(self.stop()[1])
        self.skip()
        self.assertIsNone(self.stop()[1])

    def test_stale_review_blocks_again(self):
        self.review("Verdict: approved\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha()))
        self.write("src/Foo/B.php", "<?php\n" + "$b = 1;\n" * 25)
        self.git("add", "src")
        self.git("commit", "-qm", "more")
        self.assertIn("stale", self.stop()[1]["systemMessage"])

    def test_dirty_code_tree_is_mid_work_but_task_files_are_not(self):
        self.write("src/Foo/A.php", "<?php // wip\n")
        self.assertIsNone(self.stop()[1])
        self.git("checkout", "--", "src/Foo/A.php")
        self.write("src/Foo/New.php", "<?php\n")
        self.assertIsNone(self.stop()[1], "untracked code is mid-work too")
        os.remove(os.path.join(self.root, "src", "Foo", "New.php"))
        self.write(".oro-ai/task/BUC-9/STATUS.md", "changed\n")
        self.assertIn("review-ticket-stop", self.stop()[1]["systemMessage"])

    def test_no_committed_code_on_branch_is_noop(self):
        self.git("checkout", "-qb", "feature/BUC-10", "HEAD~1")
        self.git("config", "branch.feature/BUC-10.aaxisBase", "master")
        self.assertIsNone(self.stop()[1])

    def test_changes_requested_asks_for_fixes_and_never_offers_a_skip(self):
        for head in ("HEAD", "HEAD~1"):  # before and after the fixes are committed
            self.review("Verdict: changes-requested\nRange: %s..%s\n" % (self.sha("HEAD~1"), self.sha(head)))
            out = self.stop()[1]
            self.assertNotIn("decision", out)
            self.assertIn("must-fix", out["systemMessage"])
            self.assertNotIn("trivial change record", out["systemMessage"])

    def marker(self, head=None, started=None):
        from datetime import datetime, timezone
        started = started or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.review("Verdict: in-progress\nRange: %s..%s\nStarted: %s\n" % (self.sha("HEAD~1"), head or self.sha(), started))
        return started

    def test_fresh_in_progress_marker_does_not_block(self):
        started = self.marker()
        out = self.stop()[1]
        self.assertNotIn("decision", out)
        self.assertIn("review in progress since %s" % started, out["systemMessage"])

    def test_stale_in_progress_marker_warns(self):
        self.marker(started="2020-01-01T00:00:00Z")
        out = self.stop()[1]
        self.assertNotIn("decision", out)
        self.assertIn("stale in-progress marker", out["systemMessage"])
        self.marker(head=self.sha("HEAD~1"))
        self.assertIn("Range head is not HEAD", self.stop()[1]["systemMessage"])

    def test_loop_guard_allows_with_warning(self):
        out = self.stop(stop_hook_active=True)[1]
        self.assertNotIn("decision", out)
        self.assertIn("already asked once", out["systemMessage"])

    def test_enforcement_off_warns_only(self):
        out = self.stop(env={"ORO_ATLAS_ENFORCE": "0"})[1]
        self.assertNotIn("decision", out)
        self.assertIn("review-ticket-stop", out["systemMessage"])

    def test_subagent_stop_is_exempt(self):
        self.assertIsNone(self.stop(hook_event_name="SubagentStop", agent_id="a1")[1])
        self.assertIsNone(self.stop(agent_id="a1")[1])

    def test_non_setup_non_ticket_and_non_git_are_noop(self):
        os.remove(os.path.join(self.root, ".oro-ai", "config.json"))
        self.assertIsNone(self.stop()[1])
        self.write(".oro-ai/config.json", "{}\n")
        self.git("checkout", "-qb", "chore/cleanup")
        self.assertIsNone(self.stop()[1])
        import shutil
        shutil.rmtree(os.path.join(self.root, ".git"))
        self.assertIsNone(self.stop()[1])

    def test_exceptions_and_bad_input_allow_stop(self):
        p = subprocess.run([sys.executable, os.path.join(HOOKS, "stop.py")], input="not json", capture_output=True, text=True,
                           env=dict(os.environ, HOME=self.home))
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertIsNone(self.stop(cwd=12345)[1])
