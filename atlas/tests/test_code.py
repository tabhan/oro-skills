import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from atlas import build, cli  # noqa: E402
from atlas.common import Context  # noqa: E402

PHP = """<?php
namespace Acme\\Bundle\\DemoBundle\\Provider;

use Foo;

/**
 * Picks the warehouse of an order line.
 *
 * @internal
 */
#[AsThing(name: 'x')]
final class WarehousePicker
{
}
"""
PLAIN = "<?php\nnamespace Acme;\n\n/** @var int */\nconst X = 1;\n\ninterface Bare\n{\n}\n"
JS = """define(function(require) {
    'use strict';

    /**
     * Keeps the stock badge current.
     */
    return BaseComponent.extend({});
});
"""


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class CodeShardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(self.root, "bin/console", "")
        write(self.root, "composer.lock", '{"packages":[]}')
        write(self.root, "src/Acme/Bundle/DemoBundle/Provider/WarehousePicker.php", PHP)
        write(self.root, "src/Acme/Bare.php", PLAIN)
        write(self.root, "src/Acme/functions.php", "<?php\nfunction x() {}\n")
        write(self.root, "src/Acme/Tests/Unit/WarehousePickerTest.php", PHP.replace("WarehousePicker", "PickerTest"))
        write(self.root, "src/Acme/Bundle/DemoBundle/Resources/public/js/app/components/stock-component.js", JS)
        build.build(Context(self.root), ["code"], out=io.StringIO())

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        out = io.StringIO()
        return cli.main(list(argv) + ["--project", self.root], out=out), out.getvalue()

    def test_classes_and_components_of_src_with_their_first_comment_line(self):
        code, text = self.run_cli("code", "warehouse")
        self.assertEqual(code, 0)
        self.assertEqual(text.strip(), "Acme\\Bundle\\DemoBundle\\Provider\\WarehousePicker  class: Picks the warehouse of an "
                         "order line.  src/Acme/Bundle/DemoBundle/Provider/WarehousePicker.php:12")
        self.assertIn("demo/js/app/components/stock-component  component: Keeps the stock badge current.",
                      self.run_cli("code", "stock badge")[1])
        self.assertIn("Acme\\Bare  interface  src/Acme/Bare.php:7", self.run_cli("code", "Bare")[1])

    def test_tests_are_left_out_and_search_covers_the_shard(self):
        self.assertEqual(self.run_cli("code", "PickerTest")[0], 1)
        self.assertIn("[code] ", self.run_cli("search", "warehouse")[1])

    def test_limit_holds_although_every_record_is_in_src(self):
        for n in range(8):
            write(self.root, "src/Acme/Many/Widget%d.php" % n, "<?php\nnamespace Acme\\Many;\nclass Widget%d {}\n" % n)
        build.build(Context(self.root), ["code"], out=io.StringIO())
        text = self.run_cli("code", "Widget", "--limit", "3")[1]
        self.assertEqual(len(text.strip().splitlines()), 4)
        self.assertIn("5 more", text)


if __name__ == "__main__":
    unittest.main()
