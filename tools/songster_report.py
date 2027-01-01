#!/usr/bin/env python3
"""
Songster report: one text file that tells what's wrong, for whoever helps you.

Run:   ./tools/songster_report.command      (Windows: tools\\songster_report.bat)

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
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in tools/
RECORDS, RECORDS_SENT = "game_records", 3  # every action of a game, and how many games are sent
REPORTS, KEEP = "reports", 10  # the folder for reports made from the page, and how many stay
FILES = ["sound_test.txt", "mac_check.txt", "spotify_check.txt", "setup_tests.txt", "update_tests.txt",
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
    """A file of Songster's: from data/ (3.0.0 on), tools/ (3.1.0 on) or beside songster.py."""
    for where in (os.path.join(folder, "data", name), os.path.join(folder, "tools", name),
                  os.path.join(folder, name)):
        try:
            with open(where, "rb") as f:
                data = f.read()
            break
        except OSError:
            continue
    else:
        return None
    # PowerShell writes UTF-16: read as anything else, the names in it couldn't be found.
    utf16 = data.startswith((b"\xff\xfe", b"\xfe\xff"))
    text = data.decode("utf-16" if utf16 else "utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n")


def load(folder, name, kind):
    """The file's list or dict; an empty one if it is missing or damaged."""
    try:
        value = json.loads(read(folder, name) or "null")
    except ValueError:
        value = None
    return value if isinstance(value, kind) else kind()


def part(thing, key, kind):
    """thing[key], or an empty one if it isn't what it should be."""
    value = thing.get(key) if isinstance(thing, dict) else None
    return value if isinstance(value, kind) else kind()


def records(folder):
    """[(name, lines)] of the newest games' records, the newest first. Damaged lines are left out."""
    where = os.path.join(folder, "data", RECORDS)
    try:
        names = sorted((n for n in os.listdir(where) if re.fullmatch(r"game-\d+\.jsonl", n)),
                       key=lambda n: os.path.getmtime(os.path.join(where, n)), reverse=True)
    except OSError:
        return []
    found = []
    for name in names[:RECORDS_SENT]:
        lines = []
        for line in (read(folder, os.path.join(RECORDS, name)) or "").split("\n"):
            try:
                lines.append(json.loads(line))
            except ValueError:
                pass
        found.append((name, lines))
    return found


def cleaned(value, clean):
    """The same lists and dicts with every text in them cleaned: in JSON's own spelling a name
    with a quote mark in it wouldn't be recognised."""
    if isinstance(value, dict):
        return {clean(k): cleaned(v, clean) for k, v in value.items()}
    if isinstance(value, list):
        return [cleaned(v, clean) for v in value]
    return clean(value) if isinstance(value, str) else value


def player_names(folder):
    """Every name that this computer's games have seen. Damaged files are passed over."""
    names = []
    for g in load(folder, "results.json", list):
        names += [part(p, "name", str) for p in part(g, "players", list)]
    for p in load(folder, "played.json", list):
        names += [part(p, "player", str), part(p, "winner", str)] + part(p, "knew", list)
    fixes = load(folder, "players.json", dict)
    for old, new in part(fixes, "merged", dict).items():
        names += [old, new]
    names += part(fixes, "hidden", list)
    for heard in load(folder, "game_heard.json", dict).values():
        names += heard if isinstance(heard, (list, dict)) else []
    names += [part(t, "name", str) for t in part(load(folder, "game_save.json", dict), "teams", list)]
    names += part(load(folder, "last_settings.json", dict), "teams", list)
    for _, lines in records(folder):
        for line in lines:
            names += [part(t, "name", str) for t in part(part(line, "game", dict), "teams", list)]
    for line in (read(folder, "game_log.txt") or "").splitlines():
        if "NEW GAME | " in line:
            names += line.split(" | ")[1].split(",")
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


def report(folder=HERE, tests=True, music_check=False, said=""):
    """The report's text. said: what the player wrote about what went wrong."""
    clean, players = anonymizer(folder)
    parts = [("What the player says", said.strip() or "(nothing written)"),
             ("About this report", ABOUT),
             ("Made", time.strftime("%Y-%m-%d %H:%M") + ", %d player names replaced" % players),
             ("Computer", "\n".join(computer(folder))),
             ("Setup", "\n".join(setup(folder)))]
    if tests:
        code, out = run([python_for(folder), os.path.join(folder, "tests", "run.py")], timeout=600)
        tail = out.splitlines()
        failed = [l for l in tail if l.startswith(("FAILED", "ERROR", "skipped"))]
        parts.append(("Songster's tests", "\n".join(failed[:60] + tail[-40:] if code else tail[-3:])))
    if music_check:
        code, out = run([python_for(folder), os.path.join(folder, "tools", "mac_check.py"),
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


def make_report(folder=HERE, said="", tests=True):
    """reports/<date time>/ with cleaned copies only, and a zip of it to send:
    (the folder, the zip). Never the raw log, results, players or phone key."""
    clean, _ = anonymizer(folder)
    base = os.path.join(folder, "data", REPORTS)
    stamp = time.strftime("%Y-%m-%d %H.%M")
    where, n = os.path.join(base, stamp), 2
    while os.path.exists(where):
        where, n = os.path.join(base, "%s (%d)" % (stamp, n)), n + 1
    os.makedirs(where)
    files = {"report.txt": report(folder, tests=tests, said=said)}
    for name in ["game_log.txt"] + [f for f in FILES if f.endswith(".txt")]:
        text = read(folder, name)
        if text:
            files[name] = clean(text)
    for name, lines in records(folder):
        files[name] = "".join(json.dumps(cleaned(line, clean), ensure_ascii=False) + "\n"
                              for line in lines)
    for name, text in files.items():
        with open(os.path.join(where, name), "w", encoding="utf-8") as f:
            f.write(text)
    name = os.path.basename(where)
    packed = os.path.join(base, "Songster report %s.zip" % name)
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
        for file in files:
            z.write(os.path.join(where, file), "%s/%s" % (name, file))
    for kind in (lambda e: os.path.isdir(os.path.join(base, e)), lambda e: e.endswith(".zip")):
        made = sorted(e for e in os.listdir(base) if kind(e))
        for old in made[:-KEEP]:
            path = os.path.join(base, old)
            if os.path.isdir(path):
                for f in os.listdir(path):
                    os.remove(os.path.join(path, f))
                os.rmdir(path)
            else:
                os.remove(path)
    return where, packed


def where_to_save():
    for place in (os.path.join(os.path.expanduser("~"), "Desktop"),
                  os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop"), HERE):
        if os.path.isdir(place):
            return place
    return HERE


def ask_what_happened():
    """A few lines from the player, ended by an empty line."""
    print("What went wrong? Write what you did and what happened, in your own words.")
    print("Press Enter on an empty line when you're done (or right away to skip).")
    lines = []
    while True:
        try:
            line = input("> " if not lines else "  ")
        except EOFError:
            break
        if not line.strip():
            break
        lines.append(line.rstrip())
    return "\n".join(lines)


def main(args):
    print("Songster report: one file that tells what's wrong, for whoever helps you.\n")
    said = ask_what_happened() if sys.stdin.isatty() and "--no-questions" not in args else ""
    music = False
    if sys.platform == "darwin" and "--no-music" not in args and "--no-questions" not in args \
            and sys.stdin.isatty():
        answer = input("Also play 4 songs as a test? Takes a minute: don't touch the mouse "
                       "or keyboard. Quit Songster first. (y/n) ")
        music = answer.strip().lower().startswith(("y", "k"))
    print("Looking at this computer and Songster (about 30 seconds)...")
    text = report(HERE, tests="--no-tests" not in args, music_check=music, said=said)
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
