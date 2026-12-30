#!/usr/bin/env python3
"""
Songster report: one text file that tells what's wrong, for whoever helps you.

Run:   ./songster_report.command      (Windows: songster_report.bat)

It looks at this computer and at Songster's own files, runs Songster's tests, and can
play a few songs as a test. Everything goes into "Songster report <date>.txt" on the
Desktop: mail or AirDrop that file. Players' names are replaced with Player 1, Player 2...,
and the computer's user name and the phone key are left out. Nothing is changed.
"""
import getpass
import glob
import json
import os
import platform
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["mac_check.txt", "spotify_check.txt", "setup_tests.txt", "update_tests.txt",
         "spotify_probe.txt",
         "not_found_songs.json", "bad_songs.json", "reports.json"]
ABOUT = """Songster is a music timeline party game (github.com/mon4ro/Songster). This report
was made by songster_report.py on the player's computer, for someone helping them. The
sections: the computer and its versions; Songster's setup and permissions; Songster's own
tests; the music check if it was run; the end of game_log.txt (what each game drew, played,
couldn't find or click); and other files that Songster writes when something goes wrong.
Players' names are replaced with Player 1, Player 2..., the user name with <user>."""


def run(cmd, timeout=120, cwd=HERE):
    """(exit code, output) of a command; never raises."""
    try:
        done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                              errors="replace")
        return done.returncode, (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        return None, "(no answer in %d s)" % timeout
    except OSError as e:
        return None, "(couldn't run: %s)" % e


def read(folder, name):
    try:
        with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def load(folder, name, default):
    text = read(folder, name)
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def player_names(folder):
    """Every name that this computer's games have seen."""
    names = set()
    for g in load(folder, "results.json", []):
        names.update(p.get("name", "") for p in g.get("players", []) if isinstance(p, dict))
    for p in load(folder, "played.json", []):
        if isinstance(p, dict):
            names.update(n for n in [p.get("player"), p.get("winner")] + list(p.get("knew") or [])
                         if isinstance(n, str))
    fixes = load(folder, "players.json", {})
    names.update((fixes.get("merged") or {}).keys())
    names.update((fixes.get("merged") or {}).values())
    names.update(fixes.get("hidden") or [])
    for heard in load(folder, "game_heard.json", {}).values():
        names.update(n for n in heard if isinstance(n, str))
    save = load(folder, "game_save.json", None) or {}
    names.update(t.get("name", "") for t in save.get("teams", []) if isinstance(t, dict))
    names.update((load(folder, "last_settings.json", {}) or {}).get("teams", []))
    for line in (read(folder, "game_log.txt") or "").splitlines():
        if "NEW GAME | " in line:
            names.update(n.strip() for n in line.split(" | ")[1].split(","))
    return {n.strip() for n in names if isinstance(n, str) and n.strip()}


def anonymizer(folder):
    """A function that takes out names, the user name, the home folder and the phone key."""
    names = sorted(player_names(folder), key=lambda n: (-len(n), n.casefold()))
    by_name, plain = {}, []
    for n in names:
        if len(n) < 3:  # "A" or "Jo" would hit ordinary words: those stay
            continue
        by_name.setdefault(n.casefold(), "Player %d" % (len(by_name) + 1))
        plain.append(n)
    patterns = [(re.compile(r"(?<!\w)%s(?!\w)" % re.escape(n), re.I), by_name[n.casefold()])
                for n in plain]
    home, user = os.path.expanduser("~"), getpass.getuser()
    key = (read(folder, "phone_key.txt") or "").strip()

    def clean(text):
        text = text.replace(home, "~")
        if len(user) >= 3:
            text = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(user), "<user>", text)
        if len(key) >= 4:
            text = text.replace(key, "<key>")
        text = re.sub(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
                      "<local address>", text)
        for pattern, alias in patterns:
            text = pattern.sub(alias, text)
        return text
    return clean, len(by_name)


def python_for(folder):
    path = (read(folder, ".python_path") or "").strip()
    return path if path and os.path.exists(path) else sys.executable


def computer(folder):
    lines = ["System: %s %s" % (platform.system(), platform.mac_ver()[0] or platform.release()),
             "Machine: %s" % platform.machine(),
             "Python running this report: %s" % platform.python_version(),
             "Python that Songster uses: %s" % python_for(folder)]
    code, out = run([python_for(folder), "--version"], timeout=20)
    lines.append("  its version: %s" % out)
    version = (read(folder, "VERSION") or "").strip() or "(no VERSION file: older than 2.4.0)"
    build = re.search(r'^BUILD = "([^"]+)"', read(folder, "songster.py") or "", re.M)
    lines.append("Songster: %s, build %s" % (version, build.group(1) if build else "?"))
    if sys.platform == "darwin":
        code, out = run(["osascript", "-e", 'tell application "Music" to get version'], timeout=30)
        lines.append("Music app: %s" % (out if code == 0 else "didn't answer: " + out))
    code, out = run([python_for(folder), os.path.join(folder, "songster.py"), "--compat"], timeout=60)
    lines.append("Compatibility (%s): %s" % ({0: "tested", 1: "not tested yet", 2: "won't work"}
                                             .get(code, "?"), out))
    return lines


def setup(folder):
    lines = []
    pkg = glob.glob(os.path.join(folder, "lib", "applemusic_mcp-*.dist-info"))
    lines.append("Clicking package (lib): %s" % (os.path.basename(pkg[0]) if pkg else
                                                "missing: run the setup wizard"))
    if os.path.isdir(os.path.join(folder, "lib", "winrt")):
        lines.append("Windows media controls (lib): installed")
    check = ("import sys; sys.path.insert(0, 'lib'); from applemusic_mcp import macperms; "
             "print(macperms.ui_permission(), macperms.accessibility())")
    if pkg:
        code, out = run([python_for(folder), "-c", check], timeout=30)
        lines.append("Permission to click (name, allowed): %s" % out)
    lines.append("Setup files: .python_path %s, Songster.command %s" % (
        "there" if os.path.exists(os.path.join(folder, ".python_path")) else "missing",
        "there" if os.path.exists(os.path.join(folder, "Songster.command")) else "missing"))
    return lines


def report(folder=HERE, tests=True, music_check=False):
    """The report's text."""
    clean, players = anonymizer(folder)
    parts = [("About this report", ABOUT),
             ("Made", time.strftime("%Y-%m-%d %H:%M") + ", %d player names replaced" % players),
             ("Computer", "\n".join(computer(folder))),
             ("Setup", "\n".join(setup(folder)))]
    if tests:
        code, out = run([python_for(folder), os.path.join(folder, "tests", "run.py")], timeout=600)
        tail = out.splitlines()
        failed = [l for l in tail if l.startswith(("FAILED", "ERROR", "skipped"))]
        parts.append(("Songster's tests", "\n".join(failed[:60] + tail[-40:] if code else tail[-3:])))
    if music_check:
        code, out = run([python_for(folder), os.path.join(folder, "mac_check.py"),
                         "--allow-clicking"], timeout=300)
        parts.append(("Music check, run now", out[-6000:]))
    log = (read(folder, "game_log.txt") or "").splitlines()
    parts.append(("game_log.txt, last %d of %d lines" % (min(250, len(log)), len(log)),
                  "\n".join(log[-250:]) or "(none)"))
    for name in FILES:
        text = read(folder, name)
        if text and not (music_check and name == "mac_check.txt"):
            parts.append((name, text[-8000:]))
    body = "\n\n".join("===== %s =====\n%s" % (title, text) for title, text in parts)
    return clean(body) + "\n"


def where_to_save():
    for place in (os.path.join(os.path.expanduser("~"), "Desktop"),
                  os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop"), HERE):
        if os.path.isdir(place):
            return place
    return HERE


def main(args):
    print("Songster report: looking at this computer and Songster (about 30 seconds)...")
    music = False
    if sys.platform == "darwin" and "--no-music" not in args and sys.stdin.isatty():
        answer = input("Also play 4 songs as a test? Takes a minute: don't touch the mouse "
                       "or keyboard. Quit Songster first. (y/n) ")
        music = answer.strip().lower().startswith(("y", "k"))
    text = report(HERE, tests="--no-tests" not in args, music_check=music)
    folder = os.environ.get("SONGSTER_REPORT_DIR") or where_to_save()
    path = os.path.join(folder, "Songster report %s.txt" % time.strftime("%Y-%m-%d %H%M"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("\nSaved: %s" % path)
    print("Send that file to whoever helps you with Songster (by mail or AirDrop).")
    if "--no-show" not in args:
        if sys.platform == "darwin":
            run(["open", "-R", path], timeout=10)
        elif sys.platform == "win32":
            run(["explorer", "/select,", path], timeout=10)
    return path


if __name__ == "__main__":
    main(sys.argv[1:])
