#!/usr/bin/env python3
"""Claude Code runs this before each message (UserPromptSubmit): has the other computer
pushed to GitHub? Then the session is told to pull first, and to read CLAUDE.md again if
it changed. Says nothing when this copy is up to date; never stops a message."""
import json
import os
import subprocess
import sys
import time

HERE = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))
EVERY = 60  # seconds between asks to GitHub, so that messages stay quick


def git(*args, timeout=10):
    done = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True,
                          timeout=timeout)
    return done.stdout.strip() if done.returncode == 0 else None


def main():
    stamp = os.path.join(HERE, ".git", "songster_last_fetch")
    try:
        fresh = time.time() - os.path.getmtime(stamp) < EVERY
    except OSError:
        fresh = False
    if not fresh:
        git("fetch", "--quiet", "origin", timeout=8)
        with open(stamp, "w") as f:
            f.write(str(time.time()))
    behind = git("rev-list", "--count", "HEAD..origin/main")
    if not behind or behind == "0":
        return
    newest = git("log", "-1", "--format=%s", "origin/main") or ""
    changed = (git("diff", "--name-only", "HEAD...origin/main") or "").splitlines()
    text = ("GitHub has %s commit(s) from the other computer that aren't in this copy yet "
            "(newest: \"%s\"). Run git pull --rebase before changing files or committing."
            % (behind, newest))
    if ".claude/CLAUDE.md" in changed or "CLAUDE.md" in changed:
        text += (" CLAUDE.md changed in them: after pulling, read CLAUDE.md again, because "
                 "its rules may be new.")
    print(json.dumps({"systemMessage": "Songster: %s new commit(s) on GitHub, pull first." % behind,
                      "hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                             "additionalContext": text}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - a check must never stop a message
        pass
    sys.exit(0)
