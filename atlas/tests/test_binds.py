import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from atlas import cli, records  # noqa: E402

ADR = "# ADR-%d: %s\n\nStatus: %s\n\n## Context\n\nx\n\n## Decision\n\n%s\n"
NOTE = "---\ntitle: %s\nkind: %s\nsurface: always\n%s---\nbody\n"
TEMPLATES = os.path.join(os.path.dirname(__file__), "..", "..", "templates", "claude-project")


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class BindsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(self.root, "bin/console", "")
        write(self.root, "composer.lock", '{"packages":[]}')

    def tearDown(self):
        self.tmp.cleanup()

    def binds(self, *argv):
        out = io.StringIO()
        code = cli.main(["binds", *argv, "--project", self.root], out=out)
        self.assertEqual(code, 0)
        return out.getvalue().splitlines()

    def test_a_project_without_records_says_so_in_one_line(self):
        self.assertEqual(self.binds(), [records.NONE_LINE])

    def test_the_list_equals_the_sources(self):
        write(self.root, "docs/adr/0001-queue.md", ADR % (1, "Queue", "Accepted", "Use the Oro message queue."))
        write(self.root, "docs/adr/0002-old.md", ADR % (2, "Old", "Superseded by ADR-1", "Cron."))
        write(self.root, "docs/adr/README.md", "# index\n")
        write(self.root, ".oro-ai/notes/prices.md", NOTE % ("Prices come from ERP | never edit", "decision", ""))
        write(self.root, ".oro-ai/notes/pending.md", NOTE % ("Which search engine", "decision", "status: open\n"))
        write(self.root, ".oro-ai/notes/howto.md", NOTE % ("How to reindex", "recipe", ""))
        with open(os.path.join(TEMPLATES, "plan-rules.md"), encoding="utf-8") as fh:
            plan = fh.read()
        with open(os.path.join(TEMPLATES, "review-rules.md"), encoding="utf-8") as fh:
            review = fh.read()
        write(self.root, "CLAUDE_project.md", "# Project\n\n- a fact, no rule\n\n%s\n%s\n"
              "<!-- aaxis-oro:migrated-rules:start -->\n## Catalog rules\n\nSKUs are upper case.\n<!-- aaxis-oro:migrated-rules:end -->\n"
              % (plan, review))
        write(self.root, ".claude/rules/naming.md", "# Name bundles after the business domain\n")
        lines = self.binds()
        self.assertEqual([l.split(" | ")[0] for l in lines],
                         ["ADR-0001"] + ["REVIEW-%d" % n for n in range(1, 8)] + ["RULE-skus-are-upper-case", "RULE-naming", "pending", "prices"])
        self.assertEqual(lines[0], "ADR-0001 | accepted | Queue: Use the Oro message queue. | docs/adr/0001-queue.md")
        self.assertEqual(lines[-2], "pending | open | Which search engine | .oro-ai/notes/pending.md")
        self.assertEqual(lines[-1], "prices | accepted | Prices come from ERP / never edit | .oro-ai/notes/prices.md")
        self.assertTrue(all(len(l) < 300 and l.count(" | ") == 3 for l in lines), lines)

    def test_ids_hold_no_space_stay_put_and_are_citable(self):
        write(self.root, "CLAUDE.md", "## Rules\n\n- Never edit vendor code.\n- Never edit vendor code.\n")
        write(self.root, ".claude/rules/code style.md", "# Keep it short\n")
        write(self.root, ".oro-ai/notes/price source.md", NOTE % ("ERP", "decision", ""))
        write(self.root, "docs/specs/Order Export/spec.md", "- BR-1: Nightly only.\n")
        ids = [l.split(" | ")[0] for l in self.binds("Order Export")]
        self.assertEqual(ids, ["RULE-never-edit-vendor-code", "RULE-never-edit-vendor-code-2", "RULE-code-style",
                               "price-source", "Order-Export/BR-1"])
        write(self.root, "CLAUDE.md", "## Rules\n\n- A new first rule.\n- Never edit vendor code.\n")
        self.assertIn("RULE-never-edit-vendor-code", [l.split(" | ")[0] for l in self.binds()])
        plan = os.path.join(self.root, "plan.md")
        write(self.root, "plan.md", "## Binding records\n\n" + "".join("- %s: x\n" % i for i in ids if "vendor-code-2" not in i))
        self.assertEqual(cli.main(["check-doc", plan, "--project", self.root], out=io.StringIO()), 0)

    def test_a_module_adds_its_business_rules(self):
        write(self.root, "docs/specs/quoting.md", "# Quoting\n\n- BR-1: A quote expires after 30 days.\n| BR-2 | No zero price |\n")
        write(self.root, "docs/specs/shipping.md", "- BR-1: Free above 100.\n")
        self.assertEqual(self.binds(), [records.NONE_LINE])
        self.assertEqual(self.binds("QuotingBundle"),
                         ["quoting/BR-1 | accepted | A quote expires after 30 days. | docs/specs/quoting.md:3",
                          "quoting/BR-2 | accepted | No zero price | docs/specs/quoting.md:4"])
        self.assertIn("no business rules", self.binds("billing")[-1])


if __name__ == "__main__":
    unittest.main()
