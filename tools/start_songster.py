#!/usr/bin/env python3
"""Starts Songster and stays beside it: Songster.command and Songster.bat only start this.

When Songster ends with the code UPDATE (its page's "Update now"), this runs
update_songster.py and starts Songster again, without opening a new browser page: the old
page finds the new Songster by itself. If the new version stops with an error in its first
seconds, the files from before the update are put back and the old version starts.

Keep this file small and the launchers unchanged: Windows reads a .bat while it runs.
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in tools/
UPDATE = 75          # songster.py's exit code for "update me"
EARLY = 15           # seconds: a new version that stops with an error before this crashed
RESULT = "update_result.json"


def run_songster(folder, args):
    """Runs songster.py and waits: (exit code, seconds it ran)."""
    began = time.time()
    env = dict(os.environ, SONGSTER_STARTER="1")
    child = subprocess.Popen([sys.executable, os.path.join(folder, "songster.py")] + args,
                             cwd=folder, env=env)
    while True:
        try:
            return child.wait(), time.time() - began
        except KeyboardInterrupt:  # Ctrl + C reaches Songster too: let it stop the music
            continue


def run_update(folder):
    """Runs the updater: 0 when updated (or already the newest)."""
    return subprocess.call([sys.executable, os.path.join(folder, "tools", "update_songster.py")],
                           cwd=folder)


def read_result(folder):
    for where in (os.path.join(folder, "data", RESULT), os.path.join(folder, RESULT)):
        try:
            with open(where, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return {}


def write_result(folder, result):
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    with open(os.path.join(folder, "data", RESULT), "w", encoding="utf-8") as f:
        json.dump(result, f)


def undo(folder, result):
    """Puts back the files from before the update, as update_songster.py kept them."""
    backup = os.path.join(folder, result.get("backup", ""))
    for name in result.get("added", []):
        path = os.path.join(folder, name)
        if os.path.exists(path):
            os.remove(path)
    for name in result.get("kept", []):
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        shutil.copy2(os.path.join(backup, name), os.path.join(folder, name))
    os.utime(os.path.join(folder, "songster.py"))


def main(folder=HERE, args=None, songster=run_songster, update=run_update):
    args = list(sys.argv[1:] if args is None else args)
    just = None  # how the last update went, while its new version is starting
    while True:
        code, seconds = songster(folder, args)
        if just and code not in (0, UPDATE) and seconds < EARLY:
            print("\nThe new version stopped right away, so the old one is put back.\n")
            undo(folder, just)
            write_result(folder, dict(just, ok=False, crashed=True))
            just = None
            continue
        just = None
        if code != UPDATE:
            return code
        print("\nUpdating Songster. This takes about a minute...\n")
        update(folder)
        result = read_result(folder)
        args = [a for a in args if a != "--no-browser"] + ["--no-browser"]
        if result.get("ok") and result.get("backup"):
            just = result


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
