import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENV_PY = os.path.join(ROOT, "scripts", "local-env", "lib", "env.py")
FIX = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, os.path.dirname(ENV_PY))
import env  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, ENV_PY, *args], capture_output=True, text=True)


class PrefixTest(unittest.TestCase):
    def test_underscore_required_where_a_prefix_is_meant(self):
        data = env.load(os.path.join(FIX, "env-ok.yml"))
        data["local_test"]["es_prefix"] = "oro_test"
        data["local_test"]["db_baseline"] = "oro_test"
        errs = "\n".join(env.guard_errors(data))
        self.assertIn("es_prefix: prefix must start with oro_test_", errs)
        self.assertIn("db_baseline: prefix must start with oro_test_", errs)


class ValidateTest(unittest.TestCase):
    def test_ok(self):
        p = run("validate", os.path.join(FIX, "env-ok.yml"))
        self.assertEqual((p.returncode, p.stderr), (0, ""))

    def test_bad_prefix(self):
        p = run("validate", os.path.join(FIX, "env-bad-prefix.yml"))
        self.assertEqual(p.returncode, 1)
        self.assertIn("prefix must start with oro_test", p.stderr)

    def test_schema_errors(self):
        data = env.load(os.path.join(FIX, "env-ok.yml"))
        data["local_test"]["redis_dbs"] = ["x"]
        data["local_test"]["workers_source"] = "magic"
        del data["project"]
        errs = "\n".join(env.validate(data))
        self.assertIn("redis_dbs[0]", errs)
        self.assertIn("workers_source", errs)
        self.assertIn("missing required key 'project'", errs)

    def test_same_db_rejected(self):
        data = env.load(os.path.join(FIX, "env-ok.yml"))
        data["local"]["db"] = "oro_test"
        self.assertTrue(any("must differ" in e for e in env.validate(data)))

    def test_missing_domains_are_asks_not_errors(self):
        data = env.with_defaults({"project": "demo"})
        self.assertEqual(env.validate(data), [])
        self.assertIn("local_test.domain", env.missing_asks(data))
        self.assertNotIn("domain", str(env.DEFAULTS))


class MigrateTest(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.proj, True)
        os.makedirs(os.path.join(self.proj, "bin"))
        open(os.path.join(self.proj, "bin", "console"), "w").close()
        open(os.path.join(self.proj, "composer.lock"), "w").write("{}")
        os.makedirs(os.path.dirname(env.old_path(self.proj)))
        shutil.copy(os.path.join(FIX, "env-legacy.yml"), env.old_path(self.proj))

    def test_moves_converts_and_is_idempotent(self):
        p = run("migrate", "--project", self.proj)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(os.path.exists(env.old_path(self.proj)))
        data = env.load(env.new_path(self.proj))
        self.assertEqual(data["local_test"]["baseline_key"], "abc123")
        self.assertEqual(data["local_test"]["es_prefix"], "oro_test_")
        self.assertEqual(data["local"]["domain"], "local.example.test")
        self.assertEqual(env.validate(data), [])
        before = open(env.new_path(self.proj)).read()
        self.assertEqual(run("migrate", "--project", self.proj).returncode, 0)
        self.assertEqual(open(env.new_path(self.proj)).read(), before)

    def test_conflict_exit_2(self):
        os.makedirs(os.path.dirname(env.new_path(self.proj)))
        with open(env.new_path(self.proj), "w") as fh:
            fh.write("project: other\n")
        p = run("migrate", "--project", self.proj)
        self.assertEqual(p.returncode, 2)
        self.assertTrue(os.path.exists(env.old_path(self.proj)))

    def test_identical_both_files_cleans_old(self):
        run("migrate", "--project", self.proj)
        os.makedirs(os.path.dirname(env.old_path(self.proj)))
        shutil.copy(os.path.join(FIX, "env-legacy.yml"), env.old_path(self.proj))
        self.assertEqual(run("migrate", "--project", self.proj).returncode, 0)
        self.assertFalse(os.path.exists(env.old_path(self.proj)))

    def test_invalid_legacy_is_kept(self):
        with open(env.old_path(self.proj), "a") as fh:
            fh.write("  es_prefix: oro_\n")
        p = run("migrate", "--project", self.proj)
        self.assertEqual(p.returncode, 2)
        self.assertIn("prefix must start with oro_test", p.stderr)
        self.assertTrue(os.path.exists(env.old_path(self.proj)))
        self.assertFalse(os.path.exists(env.new_path(self.proj)))

    def test_backup_kept_and_lists_of_mappings_rejected(self):
        run("migrate", "--project", self.proj)
        self.assertTrue(os.path.exists(env.new_path(self.proj) + ".legacy.bak"))
        with self.assertRaises(ValueError):
            env.dump({"x": [{"a": 1}]})

    def test_get(self):
        run("migrate", "--project", self.proj)
        p = run("get", "--project", self.proj, "local_test.redis_dbs")
        self.assertEqual(p.stdout.strip(), "4,5,6,7")


class SwitchRootGateTest(unittest.TestCase):
    def test_switch_target_must_be_an_oro_root(self):
        import tempfile
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts", "local-env", "switch.sh")
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "notoro"))
            r = subprocess.run(["bash", script, "notoro"], capture_output=True, text=True,
                               env=dict(os.environ, ORO_PROJECTS_DIR=d, CLAUDECODE="1"))
            self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
            self.assertIn("is not an Oro application root", r.stderr)


if __name__ == "__main__":
    unittest.main()
