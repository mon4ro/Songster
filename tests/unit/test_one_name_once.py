"""src/ is joined into one file: a name defined twice silently replaces the first one."""
import ast
import os
import unittest

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src")


class OneNameOnce(unittest.TestCase):
    def test_no_function_or_class_is_defined_twice(self):
        seen, twice = {}, []
        for name in sorted(os.listdir(SRC)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(SRC, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    if node.name in seen:
                        twice.append("%s: %s and %s" % (node.name, seen[node.name], name))
                    seen[node.name] = name
        self.assertEqual(twice, [])
