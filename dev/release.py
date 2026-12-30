#!/usr/bin/env python3
"""
Makes a Songster release: the version that players get with update_songster.

Run:   python dev/release.py patch     fixes only           1.0.0 -> 1.0.1
       python dev/release.py minor     something new        1.0.1 -> 1.1.0
       python dev/release.py major     old things stop      1.1.0 -> 2.0.0
       python dev/release.py first     the first release: tags VERSION as it is
Add    --note "What changed"       (as many as you like) to write the changelog yourself;
       otherwise the commit messages since the last release are used.
       --all                       to run every test (pages and system too) first.
       --yes                       not to ask before releasing (it asks only in a terminal).

It raises VERSION, adds the release with its date and time to CHANGELOG.md (newest first; the
earlier ones stay), rebuilds songster.py, runs the tests,
then commits "Release X.Y.Z", tags it vX.Y.Z and pushes both. If anything fails, nothing
is committed or pushed. Make releases from one computer at a time.
"""
import contextlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/
KINDS = ("patch", "minor", "major", "first")


LISTED_NAME = "tools/songster_files.json"
VERSION_FILE, CHANGES_FILE = "tools/VERSION", "tools/CHANGELOG.md"


def list_files():
    """songster_files.json: every file of the release and its fingerprint, so that the next
    update can take away the files that a later release no longer has."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("update_songster",
                                                  os.path.join(HERE, "tools", "update_songster.py"))
    u = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True  # no __pycache__ beside the release's files
    spec.loader.exec_module(u)
    files = {}
    for name in git("ls-files").splitlines():
        path = os.path.join(HERE, name)
        if name != LISTED_NAME and os.path.isfile(path):
            with open(path, "rb") as f:
                files[name] = u.fingerprint(f.read())
    write(LISTED_NAME, json.dumps({"files": files}, indent=0, sort_keys=True) + "\n")


def git(*args, check=True):
    done = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")  # also on Windows
    if check and done.returncode:
        raise SystemExit("git %s failed:\n%s" % (" ".join(args), done.stderr.strip()))
    return done.stdout.strip()


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


def write(name, text):
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def raised(version, kind):
    major, minor, patch = map(int, version.split("."))
    return {"patch": (major, minor, patch + 1), "minor": (major, minor + 1, 0),
            "major": (major + 1, 0, 0), "first": (major, minor, patch)}[kind]


def entry(version, notes, last_tag):
    """The changelog's lines for this release."""
    if not notes and last_tag:
        notes = [s for s in git("log", "--format=%s", last_tag + "..HEAD").splitlines()
                 if s and not s.startswith("Release ")][::-1]
    lines = "\n".join("- " + n for n in notes) or "- First release."
    return "## %s (%s)\n\n%s\n" % (version, time.strftime("%Y-%m-%d %H:%M"), lines)


def main(args):
    if not args or args[0] not in KINDS:
        raise SystemExit(__doc__)
    kind, notes, every = args[0], [], "--all" in args
    for i, a in enumerate(args):
        if a == "--note" and i + 1 < len(args):
            notes.append(args[i + 1])

    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        raise SystemExit("Releases are made from main.")
    if git("status", "--porcelain"):
        raise SystemExit("Commit or stash your changes first: a release is only what is committed.")
    git("fetch", "--quiet", "--tags", "origin")
    if git("rev-list", "--count", "HEAD..origin/main") != "0":
        raise SystemExit("GitHub has commits that this computer doesn't: git pull --rebase first.")
    tags = [t for t in git("tag", "--list", "v*").split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    last = max(tags, key=lambda t: tuple(map(int, t[1:].split("."))), default=None)
    if kind == "first" and last:
        raise SystemExit("There is a release already (%s): use patch, minor or major." % last)
    if kind != "first" and not last:
        raise SystemExit("There is no release yet: start with  python dev/release.py first")

    old = read(VERSION_FILE).strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", old):
        raise SystemExit("VERSION should be like 1.2.3, not %r." % old)
    new = ".".join(map(str, raised(old, kind)))
    if "v" + new in tags:
        raise SystemExit("v%s exists already." % new)
    # What goes out: also what the other computer pushed. The notes must cover all of it.
    commits = git("log", "--format=%h %s", (last + "..HEAD") if last else "HEAD").splitlines()
    commits = [c for c in commits if not c.split(" ", 1)[1].startswith("Release ")]
    print("Songster %s will have these %d commit(s) since %s:" % (new, len(commits), last or "the start"))
    for c in commits:
        print("  " + c)
    if notes:
        print("The changelog will say:")
        for n in notes:
            print("  - " + n)
    if sys.stdin.isatty() and "--yes" not in args:
        try:
            answer = input("Release them as %s? (y/n) " % new)
        except EOFError:
            raise SystemExit("No release: nobody answered. Add --yes to release without asking.")
        if not answer.strip().lower().startswith(("y", "k")):
            raise SystemExit("No release.")

    changelog = read(CHANGES_FILE) if os.path.exists(os.path.join(HERE, CHANGES_FILE)) else ""
    head, _, rest = changelog.partition("\n## ")
    head = head if head.startswith("# ") else "# Changelog\n"
    write(VERSION_FILE, new + "\n")
    write(CHANGES_FILE, head.rstrip("\n") + "\n\n" + entry(new, notes, last) + "\n"
          + ("## " + rest if rest else ""))
    try:
        subprocess.run([sys.executable, os.path.join(HERE, "dev", "assemble.py")], cwd=HERE, check=True)
        list_files()
        print("Running the tests%s..." % (" (all of them)" if every else ""), flush=True)
        done = subprocess.run([sys.executable, os.path.join(HERE, "tests", "run.py")]
                              + (["all"] if every else []), cwd=HERE, capture_output=True,
                              text=True)
        print(((done.stdout + done.stderr).strip().splitlines() or ["no answer"])[-1])
        if done.returncode:
            raise RuntimeError("the tests failed")
    except (RuntimeError, subprocess.CalledProcessError, OSError) as e:
        git("checkout", "--", ".")
        if not git("ls-files", LISTED_NAME):
            with contextlib.suppress(OSError):
                os.remove(os.path.join(HERE, LISTED_NAME))
        raise SystemExit("No release: %s. Nothing was committed or pushed." % e)

    git("add", VERSION_FILE, CHANGES_FILE, "songster.py", LISTED_NAME)
    git("commit", "--quiet", "-m", "Release %s" % new)
    git("tag", "-a", "v" + new, "-m", "Songster %s" % new)
    pushed = subprocess.run(["git", "push", "--atomic", "origin", "main", "v" + new], cwd=HERE,
                            capture_output=True, text=True)
    if pushed.returncode:
        raise SystemExit("Released %s here, but the push failed:\n%s\nPush later with: "
                         "git push --atomic origin main v%s" % (new, pushed.stderr.strip(), new))
    print("Songster %s is released: players get it with update_songster." % new)


if __name__ == "__main__":
    main(sys.argv[1:])
