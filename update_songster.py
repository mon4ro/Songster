#!/usr/bin/env python3
"""
Updates Songster to its newest version from GitHub.

Run:  ./update_songster.command      (on Windows: update_songster.bat)

Your games, players, settings and setup stay as they are: they aren't part of Songster's
own files. Files that are replaced are kept in the backups folder, and Songster's tests
are run at the end: if they fail, the update is undone.
"""
import io
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
URL = os.environ.get("SONGSTER_UPDATE_URL",
                     "https://github.com/mon4ro/songster/archive/refs/heads/main.zip")
PORT = int(os.environ.get("SONGSTER_PORT", "8766"))
OWN_FOLDERS = ("src/", "tests/")  # wholly Songster's: made to match the new version exactly
NEVER = (".git/", ".venv/", "lib/", "old/", "backups/")  # never touched
PRIVATE = {".python_path", "game_save.json", "game_history.json", "game_heard.json",
           "game_log.txt", "results.json", "players.json", "played.json", "last_settings.json",
           "phone_key.txt", "reports.json", "bad_songs.json", "not_found_songs.json",
           "extra_songs.json", "corrections.json", "games.csv", "songs_played.csv"}


def say(text=""):
    print(text, flush=True)


def build_of(data):
    for line in data.decode("utf-8", "replace").splitlines():
        if line.startswith("BUILD = "):
            return line.split('"')[1]
    return "?"


def running(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def download(url):
    """{path: (bytes, unix mode or 0)} of the new version, without its top folder."""
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read()
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RuntimeError("Couldn't download the new version (%s). Check the internet "
                           "connection and try again." % getattr(e, "reason", e))
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise RuntimeError("The download wasn't a Songster version. Nothing was changed.")
    files = {}
    for info in archive.infolist():
        if info.is_dir() or "/" not in info.filename:
            continue
        name = info.filename.split("/", 1)[1]  # "songster-main/songster.py" -> "songster.py"
        if name and not name.startswith(NEVER) and name not in PRIVATE:
            files[name] = (archive.read(info), (info.external_attr >> 16) & 0o777)
    if "songster.py" not in files or "setup_wizard.command" not in files:
        raise RuntimeError("The download wasn't a Songster version. Nothing was changed.")
    return files


def run_tests(folder):
    """(passed?, last line): Songster's fast tests, in the updated folder."""
    out = os.path.join(folder, "update_tests.txt")
    with open(out, "w", encoding="utf-8") as f:
        env = {k: v for k, v in os.environ.items() if not k.startswith("SONGSTER_")}  # not ours
        done = subprocess.run([sys.executable, os.path.join(folder, "tests", "run.py")],
                              cwd=folder, env=env, stdout=f, stderr=subprocess.STDOUT)
    with open(out, encoding="utf-8", errors="replace") as f:
        lines = [l.strip() for l in f if l.strip()]
    return done.returncode == 0, lines[-1] if lines else "no answer"


def write(path, data, mode):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    with open(tmp, "wb") as f:
        f.write(data)
    if mode:
        os.chmod(tmp, mode)
    os.replace(tmp, path)


def update(folder=HERE, url=URL, port=PORT, tests=run_tests):
    """0 updated or already newest, 1 not done. Says what happens."""
    if os.path.isdir(os.path.join(folder, ".git")):
        say("This folder is a git copy of Songster: update it with  git pull  instead.")
        return 1
    if running(port):
        say("Songster is running. Stop it first (Ctrl + C in its window), then update.")
        return 1
    say("Downloading the newest Songster...")
    try:
        new = download(url)
    except RuntimeError as e:
        say(str(e))
        return 1
    mine = os.path.join(folder, "songster.py")
    before = build_of(open(mine, "rb").read()) if os.path.exists(mine) else "?"
    changes, extra = [], []
    for name, (data, mode) in sorted(new.items()):
        path = os.path.join(folder, name)
        if not os.path.exists(path) or open(path, "rb").read() != data:
            changes.append(name)
    for own in OWN_FOLDERS:  # files that the new version no longer has
        for root, dirs, names in os.walk(os.path.join(folder, own)):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for n in names:
                rel = os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/")
                if rel not in new and not n.endswith(".pyc"):
                    extra.append(rel)
    if not changes and not extra:
        say("Songster is already the newest version (build %s)." % before)
        return 0

    backup = os.path.join(folder, "backups", "update-" + time.strftime("%Y%m%d-%H%M%S"))
    kept, added = [], []
    for name in changes + extra:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            target = os.path.join(backup, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(path, target)
            kept.append(name)
        else:
            added.append(name)
    for name in changes:
        write(os.path.join(folder, name), *new[name])
    for name in extra:
        os.remove(os.path.join(folder, name))
    os.utime(mine)  # newer than src/: the tests mustn't rebuild the songster.py that came
    after = build_of(new["songster.py"][0])
    say("Updated %d files (build %s -> %s). Checking with Songster's tests (about 15 s)..."
        % (len(changes) + len(extra), before, after))

    passed, last = tests(folder)
    if passed:
        say("  " + last)
        say("Songster is up to date. The replaced files are in %s" % os.path.relpath(backup, folder))
        return 0
    say("  " + last)
    for name in added:
        os.remove(os.path.join(folder, name))
    for name in kept:
        shutil.copy2(os.path.join(backup, name), os.path.join(folder, name))
    say("The new version's tests failed on this computer, so the update was undone: Songster")
    say("is as it was. Send update_tests.txt (in this folder) to whoever gave you Songster.")
    return 1


if __name__ == "__main__":
    sys.exit(update())
