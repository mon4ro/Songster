#!/usr/bin/env python3
"""
Runs Songster's tests.

  python3 tests/run.py                  unit + component tests (seconds)
  python3 tests/run.py all              also the pages and a real game in a browser
  python3 tests/run.py unit pages       only these levels
  python3 tests/run.py -k steal         only tests with "steal" in the name
  python3 tests/run.py --coverage       also show which lines were never run
"""
import argparse
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor, as_completed

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
LEVELS = ["unit", "component", "pages", "system"]
sys.path.insert(0, TESTS)
COVER = None


def import_file(path):
    name = os.path.relpath(path, TESTS)[:-3].replace(os.sep, ".")
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def classes(path):
    return [c for c in vars(import_file(path)).values() if isinstance(c, type)
            and issubclass(c, unittest.TestCase) and c.__module__ == import_file(path).__name__]


class Timed(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.times = []

    def startTest(self, test):
        super().startTest(test)
        self.began = time.perf_counter()

    def stopTest(self, test):
        super().stopTest(test)
        self.times.append((time.perf_counter() - self.began, test.id()))


def job(path, name, match, measure):
    """Run one class of tests in this process."""
    global COVER
    if measure and COVER is None:  # one for each process
        import coverage
        COVER = coverage.Coverage(data_file=os.path.join(ROOT, ".coverage"), data_suffix=True,
                                  include=["*/songster.py", "*/build_songs.py"])
        COVER.start()
    suite = unittest.TestSuite(
        t for t in unittest.defaultTestLoader.loadTestsFromTestCase(
            getattr(import_file(path), name)) if match.lower() in t.id().lower())
    out = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()):  # the program's own chatter
        result = unittest.TextTestRunner(out, verbosity=0, resultclass=Timed).run(suite)
    if COVER:
        COVER.save()
    bad = [(t.id(), text) for t, text in result.failures + result.errors]
    return result.testsRun, bad, [(t.id(), why) for t, why in result.skipped], result.times


def coverage_report():
    import coverage
    cover = coverage.Coverage(data_file=os.path.join(ROOT, ".coverage"))
    # Each test has its own copy in a folder of its own: count them as one file.
    cover.set_option("paths", {"game": [ROOT, os.path.join(tempfile.gettempdir(), "songster*", "game")]})
    cover.combine()
    print("\nCOVERAGE (lines that no test has run)")
    for name in ("songster.py", "build_songs.py"):
        try:
            _, lines, _, missed, text = cover.analysis2(os.path.join(ROOT, name))
        except coverage.exceptions.CoverageException:
            continue
        print("  %-15s %3.0f%%  not run: %s" % (
            name, 100 * (1 - len(missed) / len(lines)), text or "-"))
    os.remove(os.path.join(ROOT, ".coverage"))


def main():
    ask = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("levels", nargs="*", metavar="level")
    ask.add_argument("-k", default="", metavar="text")
    ask.add_argument("--coverage", action="store_true")
    ask.add_argument("--quiet", action="store_true")
    a = ask.parse_args()
    for stream in (sys.stdout, sys.stderr):  # Windows may lack letters that a failure shows
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    wanted = LEVELS if "all" in a.levels else a.levels or LEVELS[:2]
    if set(wanted) - set(LEVELS):
        ask.error("levels are: all " + " ".join(LEVELS))
    began = time.perf_counter()
    source, built = os.path.join(ROOT, "dev", "assemble.py"), os.path.join(ROOT, "songster.py")
    if os.path.exists(source):  # put the parts together first if one has changed
        folder = os.path.join(ROOT, "src")
        parts = [source] + [os.path.join(folder, n) for n in os.listdir(folder)]
        if not os.path.exists(built) or max(map(os.path.getmtime, parts)) > os.path.getmtime(built):
            subprocess.run([sys.executable, source], cwd=ROOT, check=True)
    jobs = []
    for level in wanted:
        folder = os.path.join(TESTS, level)
        for file in sorted(os.listdir(folder)):
            if file.startswith("test_") and file.endswith(".py"):
                path = os.path.join(folder, file)
                for c in classes(path):
                    names = unittest.defaultTestLoader.getTestCaseNames(c)
                    if any(a.k.lower() in ("%s.%s.%s" % (c.__module__, c.__name__, n)).lower()
                           for n in names):
                        jobs.append((level, path, c.__name__))
    count, failed, skipped, times = {}, [], [], []
    jobs.sort(key=lambda j: -LEVELS.index(j[0]))  # the slow ones first
    with ProcessPoolExecutor(max(2, os.cpu_count() or 2)) as pool:
        running = {pool.submit(job, p, n, a.k, a.coverage): lv for lv, p, n in jobs}
        for done in as_completed(running):
            ran, bad, skips, took = done.result()
            count[running[done]] = count.get(running[done], 0) + ran
            failed += bad
            skipped += skips
            times += took
    for name, text in failed:
        print("\nFAILED %s\n%s" % (name, text))
    for name, why in skipped:
        print("skipped %s: %s" % (name, why))
    if not a.quiet:
        print("Slowest: " + ", ".join("%s %.1f s" % (n.split(".")[-1], t)
                                       for t, n in sorted(times, reverse=True)[:4]))
    if a.coverage:
        coverage_report()
    print("%s: %d tests (%s), %d failed, %.1f s" % (
        "FAILED" if failed else "OK", sum(count.values()),
        ", ".join("%s %d" % (lv, count[lv]) for lv in LEVELS if lv in count),
        len(failed), time.perf_counter() - began))
    sys.exit(bool(failed) or not count)


if __name__ == "__main__":
    main()
