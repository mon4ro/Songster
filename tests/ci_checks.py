#!/usr/bin/env python3
"""Checks for GitHub's CI that aren't tests of the game: run from the project folder.

  python tests/ci_checks.py

1. songster.py is what src/ puts together (only the build time may differ): src/ was edited
   and songster.py rebuilt and committed with it.
2. The Windows setup script is plain ASCII (Windows PowerShell 5 reads it as ANSI).
3. No file in git holds a home folder's path, such as /Users/<name>/ or C:\\Users\\<name>\\.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def built_matches(root=ROOT):
    tmp = tempfile.mkdtemp(prefix="songster")
    try:
        for name in ("assemble.py", "VERSION"):
            shutil.copy2(os.path.join(root, name), tmp)
        shutil.copytree(os.path.join(root, "src"), os.path.join(tmp, "src"))
        subprocess.run([sys.executable, os.path.join(tmp, "assemble.py")], check=True)
        lines = []
        for folder in (root, tmp):
            with open(os.path.join(folder, "songster.py"), encoding="utf-8") as f:
                lines.append([l for l in f.read().splitlines() if not l.startswith("BUILD = ")])
        if lines[0] != lines[1]:
            return ["songster.py isn't what src/ makes: run python assemble.py and commit it"]
        return []
    finally:
        shutil.rmtree(tmp, True)


def ascii_wizard(root=ROOT):
    with open(os.path.join(root, "setup_wizard.ps1"), "rb") as f:
        data = f.read()
    bad = [i for i, b in enumerate(data) if b > 127]
    return ["setup_wizard.ps1 has a non-ASCII character at byte %d" % bad[0]] if bad else []


HOME = re.compile(r"(/Users/|/home/|[A-Za-z]:\\\\?Users\\\\?)(?!<|\{|\$|%|Shared)[A-Za-z0-9._-]+")


def no_home_paths(root=ROOT):
    if not os.path.isdir(os.path.join(root, ".git")):
        print("(no git folder here: the home folder check is skipped)")
        return []
    names = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True,
                           check=True).stdout.splitlines()
    found = []
    for name in names:
        if name in ("tests/ci_checks.py", "tests/unit/test_ci_checks.py"):  # their examples
            continue
        try:
            with open(os.path.join(root, name), encoding="utf-8") as f:
                text = f.read()
        except (UnicodeDecodeError, OSError):
            continue
        for m in HOME.finditer(text):
            found.append("%s: a home folder's path: %s" % (name, m.group(0)))
    return found


def main():
    problems = built_matches() + ascii_wizard() + no_home_paths()
    for p in problems:
        print("FAILED " + p)
    print("OK: all checks" if not problems else "FAILED: %d problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
