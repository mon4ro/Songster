#!/usr/bin/env python3
"""
Updates Songster to its newest release from GitHub.

Run:  ./tools/update_songster.command      (on Windows: tools\\update_songster.bat)

Your games, players, settings and setup stay as they are: they aren't part of Songster's
own files. Files that are replaced are kept in the backups folder, and Songster's tests
are run at the end: if they fail, the update is undone.
"""
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(os.path.join(HERE, "songster.py")):  # in tools/ (3.1.0 on); fetched by
    HERE = os.path.dirname(HERE)                             # hand, it may be beside songster.py
# Releases are the tags v1.2.3. Work in progress on main never reaches players.
TAGS = os.environ.get("SONGSTER_UPDATE_TAGS",
                      "https://api.github.com/repos/mon4ro/Songster/tags?per_page=100")
# If GitHub's API says no (it allows 60 questions an hour from one network), its feed of the
# tags tells the same, without that limit.
FEED = os.environ.get("SONGSTER_UPDATE_FEED", "https://github.com/mon4ro/Songster/tags.atom")
# A release's own changelog, to tell what's new before anything is downloaded.
NOTES = os.environ.get("SONGSTER_UPDATE_NOTES",
                       "https://raw.githubusercontent.com/mon4ro/Songster/{tag}/tools/CHANGELOG.md")
ZIP = os.environ.get("SONGSTER_UPDATE_ZIP",
                     "https://github.com/mon4ro/Songster/archive/refs/tags/{tag}.zip")
PORT = int(os.environ.get("SONGSTER_PORT", "8766"))
OWN_FOLDERS = ("src/", "tests/", "tools/", "dev/")  # wholly Songster's: made to match the new version exactly
NEVER = (".git/", ".venv/", "lib/", "old/", "backups/", "reports/", "data/")  # never touched
PRIVATE = {".python_path", "update_result.json", "sound_test.txt", "game_save.json", "game_history.json", "game_heard.json",
           "game_log.txt", "results.json", "players.json", "played.json", "last_settings.json",
           "phone_key.txt", "reports.json", "bad_songs.json", "not_found_songs.json",
           "extra_songs.json", "corrections.json", "games.csv", "songs_played.csv",
           "sound_app.json"}


def say(text=""):
    print(text, flush=True)


def get_help():
    """The last line when something went wrong."""
    script = "songster_report.bat" if sys.platform == "win32" else "songster_report.command"
    if os.path.exists(os.path.join(HERE, "tools", "songster_report.py")):
        say("If you need help: double-click %s in Songster's tools folder, and send the file "
            "it makes." % script)


def numbers(version):
    """"v1.2.3" or "1.2.3" -> (1, 2, 3); anything else -> None."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (version or "").strip())
    return tuple(int(n) for n in m.groups()) if m else None


def installed(folder):
    """This folder's release; (0, 0, 0) for a Songster from before version numbers.
    VERSION is in tools/ from 3.1.0 on, beside songster.py before."""
    for where in (os.path.join(folder, "tools", "VERSION"), os.path.join(folder, "VERSION")):
        try:
            with open(where, encoding="utf-8") as f:
                return numbers(f.read()) or (0, 0, 0)
        except OSError:
            continue
    return (0, 0, 0)


def tag_names(tags_url, feed_url):
    """The names of GitHub's tags: from its API, or else from its feed of them."""
    try:
        with urllib.request.urlopen(tags_url, timeout=30) as r:
            tags = json.loads(r.read().decode("utf-8"))
        return [t.get("name") for t in tags if isinstance(t, dict)]
    except (urllib.error.URLError, OSError, ValueError) as e:
        first = e
    try:
        with urllib.request.urlopen(feed_url, timeout=30) as r:
            feed = ET.fromstring(r.read())
        atom = "{http://www.w3.org/2005/Atom}"
        return [(entry.findtext(atom + "title") or "").strip()
                for entry in feed.iter(atom + "entry")]
    except (urllib.error.URLError, OSError, ValueError, ET.ParseError):
        raise RuntimeError("Couldn't ask GitHub for the newest version (%s). Check the "
                           "internet connection and try again." % getattr(first, "reason", first))


def newest_release(tags_url, feed_url=FEED):
    """(numbers, tag) of the newest tag like v1.2.3 on GitHub."""
    found = [(numbers(n), n) for n in tag_names(tags_url, feed_url) if numbers(n)]
    if not found:
        raise RuntimeError("GitHub has no Songster release yet.")
    return max(found)


def shown(version):
    return ".".join(map(str, version))


def news(changelog, before, newest, at_most=3):
    """The changelog's lines for the releases after `before`, up to `newest`, newest first.
    A Songster from before version numbers gets only the newest few."""
    found, keep = [], False
    for line in changelog.splitlines():
        head = re.match(r"## (\d+\.\d+\.\d+)\b", line)
        if head:
            version = numbers(head.group(1))
            keep = before < version <= newest and (before > (0, 0, 0) or
                                                    sum(l.startswith("## ") for l in found) < at_most)
            if keep:
                found.append("## " + head.group(1))
        elif keep and line.startswith("- "):
            found.append(line)
    if before == (0, 0, 0) and found:
        found.append("(Earlier changes are in tools/CHANGELOG.md in the Songster folder.)")
    return found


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
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    out = os.path.join(folder, "data", "update_tests.txt")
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


RESULT = "update_result.json"  # how it went, for Songster's page and start_songster.py


def tell(folder, **result):
    try:
        os.makedirs(os.path.join(folder, "data"), exist_ok=True)
        with open(os.path.join(folder, "data", RESULT), "w", encoding="utf-8") as f:
            json.dump(result, f)
    except OSError:
        pass


LISTED = "songster_files.json"  # a release's own files: {"files": {path: fingerprint}}
KEEP_ALWAYS = ("songster.py", "setup_wizard.command")  # never removed by the clean-up


def fingerprint(data):
    """Of a file's bytes, the same on a Mac and on Windows (whose .bat files have CRLF)."""
    import hashlib
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def no_longer_listed(folder, new):
    """The previous release's own files that the new one doesn't have, and that the player
    hasn't changed: those the clean-up may take away (with a backup)."""
    listed, gone = {}, []
    for where in (LISTED, "tools/" + LISTED):  # beside songster.py before 3.1.0, then in tools/
        try:
            with open(os.path.join(folder, where), encoding="utf-8") as f:
                listed.update(json.load(f).get("files", {}))
        except (OSError, ValueError, AttributeError):
            continue
    if "tools/" + LISTED in new and os.path.isfile(os.path.join(folder, LISTED)):
        gone.append(LISTED)  # the old list itself, which no list has
    for name, print_ in sorted(listed.items()):
        path = os.path.join(folder, name)
        if (name in new or name in PRIVATE or name in KEEP_ALWAYS or ".." in name
                or os.path.isabs(name) or name.startswith(NEVER) or not os.path.isfile(path)):
            continue
        with open(path, "rb") as f:
            if fingerprint(f.read()) == print_:
                gone.append(name)
    return gone


WANTED = "update_wanted.json"  # in data/: an earlier release chosen on the start page
OLDEST_BACK = (3, 1, 0)       # going back further would leave folders that version doesn't know
BACK = 5                      # how many earlier releases the start page offers


def earlier_releases(tags_url=TAGS, feed_url=FEED, have=None):
    """Up to BACK releases before `have`, newest first, none older than OLDEST_BACK."""
    found = sorted({numbers(n) for n in tag_names(tags_url, feed_url) if numbers(n)}, reverse=True)
    return [v for v in found if OLDEST_BACK <= v < have][:BACK]


def wanted(folder):
    """The earlier release chosen on the start page, once; None for the newest."""
    path = os.path.join(folder, "data", WANTED)
    try:
        with open(path, encoding="utf-8") as f:
            version = numbers(json.load(f).get("version"))
    except (OSError, ValueError, AttributeError):
        return None
    try:
        os.remove(path)
    except OSError:
        pass
    return version


def update(folder=HERE, tags_url=TAGS, zip_url=ZIP, port=PORT, tests=run_tests, feed_url=FEED,
           back_to=None):
    """0 updated or already newest, 1 not done. Says what happens, and writes it in RESULT.
    back_to: an earlier release to go back to instead (from the start page)."""
    if os.path.isdir(os.path.join(folder, ".git")):
        say("This folder is a git copy of Songster: update it with  git pull  instead.")
        return 1
    if running(port):
        say("Songster is running. Stop it first (Ctrl + C in its window), then update.")
        return 1
    before = installed(folder)
    back_to = back_to or wanted(folder)
    try:
        if back_to:
            if back_to not in earlier_releases(tags_url, feed_url, before):
                raise RuntimeError("Songster %s can't be chosen to go back to." % shown(back_to))
            newest, tag = back_to, "v" + shown(back_to)
            say("Going back to Songster %s..." % shown(newest))
        else:
            newest, tag = newest_release(tags_url, feed_url)
        if not back_to and newest <= before:
            say("Songster is already the newest version (%s)." % shown(before))
            tell(folder, ok=True, before=shown(before), after=shown(before))
            return 0
        say("Downloading Songster %s..." % shown(newest))
        new = download(zip_url.format(tag=tag))
    except RuntimeError as e:
        say(str(e))
        get_help()
        tell(folder, ok=False, before=shown(before), why=str(e))
        return 1
    mine = os.path.join(folder, "songster.py")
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
    extra += [n for n in no_longer_listed(folder, new) if n not in extra]
    if not changes and not extra:
        say("Songster is already the newest version (%s)." % shown(newest))
        tell(folder, ok=True, before=shown(before), after=shown(newest))
        return 0

    backup = os.path.join(folder, "data", "backups", "update-" + time.strftime("%Y%m%d-%H%M%S"))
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
        parent = os.path.dirname(os.path.join(folder, name))
        while os.path.abspath(parent) != os.path.abspath(folder):  # folders left empty go too
            try:
                os.rmdir(parent)
            except OSError:
                break
            parent = os.path.dirname(parent)
    os.utime(mine)  # newer than src/: the tests mustn't rebuild the songster.py that came
    say("Updated %d files (%s -> %s). Checking with Songster's tests (about 15 s)..."
        % (len(changes) + len(extra), shown(before) if before > (0, 0, 0) else "older",
           shown(newest)))

    passed, last = tests(folder)
    if passed:
        say("  " + last)
        say("Songster %s is ready. The replaced files are in %s"
            % (shown(newest), os.path.relpath(backup, folder)))
        changelog = new.get("tools/CHANGELOG.md", new.get("CHANGELOG.md", (b"", 0)))[0].decode(
            "utf-8", "replace")
        lines = news(changelog, before, newest)
        tell(folder, ok=True, before=shown(before), after=shown(newest), news=lines,
             backup=os.path.relpath(backup, folder).replace(os.sep, "/"), kept=kept, added=added)
        if lines:
            say("\nWhat's new:")
            for line in lines:
                say(("\n" + line[3:] + ":") if line.startswith("## ") else "  " + line)
        return 0
    say("  " + last)
    for name in added:
        os.remove(os.path.join(folder, name))
    for name in kept:
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        shutil.copy2(os.path.join(backup, name), os.path.join(folder, name))
    say("The new version's tests failed on this computer, so the update was undone: Songster")
    say("is as it was. Send data/update_tests.txt to whoever gave you Songster.")
    get_help()
    tell(folder, ok=False, before=shown(before), why="The new version's tests failed here.")
    return 1


if __name__ == "__main__":
    sys.exit(update())
