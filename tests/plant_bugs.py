#!/usr/bin/env python3
"""
Tests the tests: plants small bugs in the game, one at a time, and lists those that the unit
and component tests don't notice.

  python3 tests/plant_bugs.py            300 bugs, chosen at random
  python3 tests/plant_bugs.py 1000       more
  python3 tests/plant_bugs.py 200 Game   only in functions or classes whose name has "Game"
"""
import ast
import contextlib
import io
import os
import random
import signal
import sys
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers
import run

GAME = os.path.join(helpers.ROOT, "songster.py")
OTHER = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq,
         ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot,
         ast.IsNot: ast.Is, ast.Add: ast.Sub, ast.Sub: ast.Add, ast.And: ast.Or, ast.Or: ast.And}
SKIP = {"main", "log_message"}


def places(tree, only=""):
    """(kind, node, where) for every small bug that can be planted."""
    found = []

    def walk(node, where):
        for child in ast.iter_child_nodes(node):
            name = where
            if isinstance(child, (ast.FunctionDef, ast.ClassDef)):
                if child.name in SKIP:
                    continue
                name = (where + "." + child.name).strip(".")
            if only.lower() in name.lower() and name:
                if isinstance(child, ast.Compare) and type(child.ops[0]) in OTHER:
                    found.append(("compare", child, name))
                elif isinstance(child, (ast.BinOp, ast.BoolOp)) and type(child.op) in OTHER:
                    found.append(("operator", child, name))
                elif isinstance(child, ast.UnaryOp) and isinstance(child.op, ast.Not):
                    found.append(("not", child, name))
                elif isinstance(child, ast.Constant) and type(child.value) in (int, float):
                    found.append(("number", child, name))
                elif isinstance(child, ast.Constant) and type(child.value) is bool:
                    found.append(("bool", child, name))
                elif isinstance(child, ast.Expr) and isinstance(child.value, ast.Call):
                    found.append(("call", child, name))
                elif isinstance(child, ast.Continue):
                    found.append(("continue", child, name))
            walk(child, name)
    walk(tree, "")
    return found


def plant(source, number, only):
    tree = ast.parse(source)
    kind, node, where = places(tree, only)[number]
    before = ast.unparse(node)
    if kind == "compare":
        node.ops[0] = OTHER[type(node.ops[0])]()
    elif kind == "operator":
        node.op = OTHER[type(node.op)]()
    elif kind == "not":
        node.operand = ast.UnaryOp(ast.Not(), node.operand)
    elif kind == "number":
        node.value += 1
    elif kind == "bool":
        node.value = not node.value
    elif kind == "call":
        node.value = ast.Constant(None)
    elif kind == "continue":
        node.__class__ = ast.Pass
    after = "(left out)" if kind == "call" else "pass" if kind == "continue" else ast.unparse(node)
    return ast.fix_missing_locations(tree), (node.lineno, where, before, after)


def suites():
    found = []
    for level in ("unit", "component"):
        folder = os.path.join(run.TESTS, level)
        for file in sorted(os.listdir(folder)):
            if file.startswith("test_") and file != "test_indexer.py" and file.endswith(".py"):
                found += [(os.path.join(folder, file), c.__name__)
                          for c in run.classes(os.path.join(folder, file))]
    return found


def lines_of(suite):
    """The lines of the game that this class of tests runs, and how long it takes."""
    path, name = suite
    seen = set()

    def follow(frame, event, arg):
        if frame.f_code.co_filename != GAME:
            return None
        seen.add(frame.f_lineno)
        return follow
    import threading
    threading.settrace(follow)
    sys.settrace(follow)
    began = time.time()
    try:
        noticed(path, name)
    finally:
        sys.settrace(None)
        threading.settrace(None)
    return suite, seen, time.time() - began


def noticed(path, name):
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(getattr(run.import_file(path), name))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        result = unittest.TextTestRunner(io.StringIO(), failfast=True).run(tests)
    return not result.wasSuccessful()


class Late(Exception):
    pass


def late(*a):
    raise Late


def try_bug(number, only, order):
    with open(GAME, encoding="utf-8") as f:
        source = f.read()
    tree, what = plant(source, number, only)
    signal.signal(signal.SIGALRM, late)
    signal.alarm(25)
    try:
        helpers.COMPILED[GAME] = compile(tree, GAME, "exec")
        for path, name in order:
            if noticed(path, name):
                return True, what
        return False, what
    except (Late, Exception):
        return True, what   # it hangs or crashes: that would be noticed
    finally:
        signal.alarm(0)
        helpers.COMPILED.pop(GAME, None)


def main():
    amount = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    only = sys.argv[2] if len(sys.argv) > 2 else ""
    with open(GAME, encoding="utf-8") as f:
        found = places(ast.parse(f.read()), only)
    began = time.time()
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        known = sorted(pool.map(lines_of, suites()), key=lambda s: s[2])
        chosen = random.Random(amount).sample(range(len(found)), min(amount, len(found)))
        jobs = []
        for n in chosen:
            line = found[n][1].lineno
            order = [suite for suite, lines, _ in known if line in lines]
            jobs.append(pool.submit(try_bug, n, only, order))
        missed = [what for ok, what in (j.result() for j in jobs) if not ok]
    for line, where, before, after in sorted(missed):
        print("NOT NOTICED line %d, %s: %s  ->  %s" % (line, where, before[:80], after[:80]))
    print("%d of %d planted bugs were noticed (%.0f%%), of %d possible ones, in %.0f s" % (
        len(chosen) - len(missed), len(chosen), 100 * (1 - len(missed) / len(chosen)), len(found),
        time.time() - began))


if __name__ == "__main__":
    main()
