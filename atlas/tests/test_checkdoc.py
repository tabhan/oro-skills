import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from atlas import checkdoc, cli, task  # noqa: E402

ADR = "# ADR-%d: T\n\nStatus: %s\n"
GOOD = """# Plan

## Binding records

- ADR-1: queue only
- prices - never edit
  - a detail under it
    continued here

| ID | What it means here |
|----|--------------------|
| ADR-1 | queue |

## Tasks
"""


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


class CheckDocTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(self.root, "bin/console", "")
        write(self.root, "composer.lock", '{"packages":[]}')
        write(self.root, "docs/adr/0001-a.md", ADR % (1, "Accepted"))
        write(self.root, "docs/adr/0002-b.md", ADR % (2, "Superseded"))
        write(self.root, ".oro-ai/notes/prices.md", "---\ntitle: P\nkind: decision\nsurface: always\n---\nx\n")
        write(self.root, "src/Foo/Bar.php", "<?php\nclass Bar {}\n")

    def tearDown(self):
        self.tmp.cleanup()

    def faults(self, text):
        return checkdoc.faults(self.root, write(self.root, "plan.md", text))

    def test_cited_records_and_files_that_exist_pass(self):
        text = GOOD + "- T1: reuses `src/Foo/Bar.php:2`; new: `code Qux` found nothing\n"
        self.assertEqual(self.faults(text), [])
        self.assertEqual(self.faults("## Binding records\n\nread 3, none applies\n"), [])

    def test_an_open_record_may_be_cited(self):
        write(self.root, ".oro-ai/notes/engine.md", "---\ntitle: E\nkind: decision\nsurface: always\nstatus: open\n---\nx\n")
        self.assertEqual(self.faults("## Binding records\n\n- engine: still undecided, keep it swappable\n"), [])

    def test_one_line_per_fault(self):
        self.assertIn("missing section", self.faults("# Plan\n")[0])
        self.assertIn("names no record", self.faults("## Binding records\n\n<!-- ADR-1 -->\n\n## Tasks\n")[0])
        found = self.faults("## Binding records\n\n- ADR-2: old\n- nosuch: x\n\n## Tasks\n- reuses `src/Foo/Gone.php:1`, "
                            "`src/Foo/Bar.php:9`, see ADR-7\n")
        self.assertEqual([f.split(": ")[0] for f in found],
                         ["ADR-0002", "nosuch", "ADR-0007", "src/Foo/Gone.php:1", "src/Foo/Bar.php:9"])
        self.assertIn("is superseded", found[0])

    def test_cli_exit_status(self):
        path = write(self.root, "d.md", "## Binding records\n\n- ADR-1: ok\n")
        out = io.StringIO()
        self.assertEqual(cli.main(["check-doc", path, "--project", self.root], out=out), 0)
        self.assertEqual(out.getvalue(), "check-doc: ok\n")
        write(self.root, "d.md", "no section\n")
        self.assertEqual(cli.main(["check-doc", path, "--project", self.root], out=io.StringIO()), 1)

    def test_ticket_plan_faults_fail_but_an_unwritten_section_only_warns(self):
        task.init(self.root, "AB-1")
        problems, warnings = task.binding_records(self.root, "AB-1")
        self.assertEqual(problems, [])
        self.assertIn("an empty '## Binding records' section", warnings[0])
        write(self.root, ".oro-ai/task/AB-1/plan.md", "## Binding records\n\n- nosuch: x\n")
        self.assertEqual(task.binding_records(self.root, "AB-1"),
                         ([".oro-ai/task/AB-1/plan.md: nosuch: no such record (see `atlas binds`)"], []))
        write(self.root, ".oro-ai/task/AB-1/plan.md", "# old plan\n")
        problems, warnings = task.binding_records(self.root, "AB-1")
        self.assertEqual(problems, [])
        self.assertIn("no '## Binding records' section", warnings[0])


if __name__ == "__main__":
    unittest.main()
