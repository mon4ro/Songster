#!/usr/bin/env python3
"""
Playback test: can this Mac start songs that are NOT in your Music library?

Run:   python3 play_test.py --allow-clicking
Stop:  Ctrl + C

It searches 8 songs in your own Music app and clicks Play, the way you would.
Don't touch the mouse or keyboard while it runs (1 to 2 minutes).

The clicking is done by the open-source package applemusic-mcp (MIT licence,
github.com/epheterson/applemusic-mcp), which is put in a "lib" folder next to
this script. It is limited here to the Music app: no login, no tokens, and no
internet requests of its own. Nothing is added to your library.
Clicking stays off unless you start it with --allow-clicking.
"""
import os
import platform
import re
import subprocess
import sys
import time
import unicodedata

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/
LIB = os.path.join(HERE, "lib")
REPORT = os.path.join(HERE, "play_test_result.txt")
PACKAGE = "applemusic-mcp==0.25.1"

SONGS = [
    ("Rick Astley", "Never Gonna Give You Up"),
    ("Dingo", "Autiotalo"),
    ("Sepultura", "Roots Bloody Roots"),
    ("Dave Brubeck", "Take Five"),
    ("Juice Leskinen", "Viidestoista yö"),
    ("Coolio", "Gangsta's Paradise"),
    ("a-ha", "Take On Me"),
    ("Käärijä", "Cha Cha Cha"),
]

# How the Music app labels songs in English, Finnish and Swedish.
SONG_WORDS = {"song", "kappale", "låt"}

os.environ["APPLEMUSIC_LEVEL"] = "music"  # the Music app only, no network
os.environ["APPLEMUSIC_ALLOW_UI"] = "0"   # no clicking, unless you allow it below

lines = []


def say(text=""):
    print(text, flush=True)
    lines.append(text)


def finish(text=None):
    if text:
        say(text)
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\nSaved in %s" % REPORT)
    sys.exit()


def plain(text):
    text = unicodedata.normalize("NFKD", re.split(r"\s[(\[]", text)[0]).casefold()
    return "".join(c for c in text if c.isalnum())


def typeable(text):
    """Keep Finnish letters; drop other accents that the keyboard may lack."""
    out = []
    for c in text:
        if c.lower() not in "åäö":
            c = "".join(x for x in unicodedata.normalize("NFKD", c)
                        if not unicodedata.combining(x))
        out.append(c)
    return "".join(out).replace("’", "'")


def load_package():
    if not os.path.isdir(os.path.join(LIB, "applemusic_mcp")):
        print("Getting %s..." % PACKAGE, flush=True)
        done = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps",
                               "--target", LIB, PACKAGE])
        if done.returncode:
            finish("Couldn't get the package. See the message above.")
    sys.path.insert(0, LIB)
    from applemusic_mcp import applescript, macperms
    return applescript, macperms


def ask(app, script):
    ok, out = app.run_applescript('tell application "Music" to ' + script)
    return out.strip() if ok else ""


def position(app):
    try:
        return float(ask(app, "get player position").replace(",", "."))
    except ValueError:
        return -1.0


# Versions to avoid when a normal one is available.
OTHER_VERSION = re.compile(r"\b(live|mix|remix|edit|edition|karaoke|instrumental|acoustic|demo|"
                           r"cover|tribute|rerecorded|re-recorded|unreleased|update|sped|slowed)\b",
                           re.I)


def kind_and_artist(result):
    """Music labels a row like "Song \u00b7 Rick Astley", with varying spaces."""
    label = "%s \u00b7 %s" % (result["type"], result.get("artist", ""))
    label = "".join(c for c in label if unicodedata.category(c) != "Cf")  # invisible marks
    parts = [p.strip(" ,\ufffc") for p in re.split(r"\s*[\u00b7\u2022\u2219\u2027\u30fb]\s*", label)]
    parts = [p for p in parts if p] + ["", ""]
    return parts[0], parts[1]


def choose(results, artist, title):
    """The search result that is this song by this artist."""
    options, seen = [], set()
    for order, r in enumerate(results):
        # The click goes to the first row with this name, so skip later ones.
        first = r["name"].casefold() not in seen
        seen.add(r["name"].casefold())
        kind, theirs = kind_and_artist(r)
        if (first and kind.casefold() in SONG_WORDS and theirs
                and plain(r["name"]) == plain(title)
                and (plain(artist) in plain(theirs) or plain(theirs) in plain(artist))):
            other = bool(OTHER_VERSION.search(r["name"])) and not OTHER_VERSION.search(title)
            options.append((other, r["name"].casefold() != title.casefold(), order, r))
    return min(options, key=lambda o: o[:3])[3] if options else None


def row_script(app, number, body):
    """AppleScript that runs `body` on search result `number`, called e there."""
    return """
tell application "System Events"
    tell process "Music"
        set topResults to list 1 of list 1 of %s
        set idx to 0
        repeat with e in (every UI element of topResults)
            try
                if (class of e as text) is "UI element" then
                    set d to description of e
                    if d is not "Top Results" and d is not "group" then
                        set idx to idx + 1
                        if idx is %d then
%s
                        end if
                    end if
                end if
            end try
        end repeat
        return "NOT_FOUND"
    end tell
end tell""" % (app._SCROLL_AREA, number, body)


# Whole numbers only: with Finnish settings macOS writes 512.5 as "512,5".
CENTER = """
                            set {x, y} to position of %s
                            set {w, h} to size of %s
                            set cx to (x + w / 2) div 1
                            set cy to (y + h / 2) div 1
                            return (cx as text) & "|" & (cy as text)"""

PARTS = """
                            set found to ""
                            repeat with c in (every UI element of e)
                                try
                                    set found to found & (class of c as text) & " '" & (description of c as text) & "', "
                                end try
                            end repeat
                            return found"""


def point(answer):
    ok, text = answer
    numbers = re.fullmatch(r"\s*(-?\d+)\|(-?\d+)\s*", text or "")
    return (int(numbers[1]), int(numbers[2])) if ok and numbers else None


def click_play(app, target):
    """Point at a search result, wait for its Play button and click it."""
    number = target["index"]
    app._ensure_music_frontmost()
    row = point(app.run_applescript(row_script(app, number, CENTER % ("e", "e"))))
    if not row:
        return False, "couldn't get the position of result %d" % number
    button = None
    for attempt in range(3):
        app._hover_with_nudge(*row)
        until = time.time() + 1.2
        while not button and time.time() < until:
            time.sleep(0.1)
            button = point(app.run_applescript(
                row_script(app, number, CENTER % ("checkbox 1 of e", "checkbox 1 of e"))))
        if button:
            break
    if not button:
        ok, parts = app.run_applescript(row_script(app, number, PARTS))
        return False, "no Play button at row %s; the row has: %s" % (row, (parts or "?").strip())
    if not app._jxa_mouse_click(*button):
        return False, "the click wasn't sent"
    name = re.split(r"\s[(\[]", target["name"])[0]
    playing, now = app._verify_track_playing(name, timeout=5.0)
    return playing, "clicked Play at %s (row at %s)" % (button, row)


def try_song(app, artist, title):
    """Returns (worked, seconds, note)."""
    ask(app, "pause")
    began = time.time()
    ok, results, why = app.ui_search_catalog(typeable(artist + " " + title))
    if not ok:
        return False, time.time() - began, "search failed: " + why
    target = choose(results, artist, title)
    if not target:
        shown = "; ".join("%s [%s]" % (r["name"], ascii(r["type"])) for r in results[:4])
        return False, time.time() - began, "not among the results: " + (shown or "none")
    say("     clicking: %s [%s]" % (target["name"], " \u00b7 ".join(kind_and_artist(target))))
    if target.get("id"):
        ok, why = app._play_search_card(target)
    else:
        ok, why = click_play(app, target)
    seconds = time.time() - began
    # Don't trust the click: check that the right song is moving forward.
    first = position(app)
    time.sleep(3)
    moved = position(app) - first
    now = ask(app, "get (name of current track) & \" - \" & (artist of current track)")
    if moved > 1:
        right = plain(title) in plain(now) or not now
        return right, seconds, "playing: " + (now or "(name not readable)")
    return False, seconds, "no sound: %s; Music shows: %s" % (why, now or "nothing")


def main():
    if sys.platform != "darwin":
        sys.exit("This test needs a Mac.")
    if sys.version_info < (3, 10):
        sys.exit("This test needs Python 3.10 or newer; this is %s." % platform.python_version())
    if "--allow-clicking" not in sys.argv[1:]:
        sys.exit("This test types and clicks in your Music app. If that's OK, run:\n"
                 "python3 play_test.py --allow-clicking")
    os.environ["APPLEMUSIC_ALLOW_UI"] = "1"  # your choice, for this run only
    app, permissions = load_package()
    say("macOS %s, Python %s, Music %s" % (
        platform.mac_ver()[0], platform.python_version(), ask(app, "get version") or "?"))
    say("Number format: " + app.run_applescript("return (1 / 2) as text")[1].strip())
    if permissions.accessibility() is False:
        pane = permissions.ui_permission()
        subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security"
                                "?Privacy_Accessibility"])
        finish("Terminal isn't allowed to click in other apps yet.\n"
               "1. Open System Settings > Privacy & Security > %s\n"
               "2. Turn on Terminal\n"
               "3. Run this test again\n"
               "Still the same message? Then quit Terminal (Cmd + Q) and reopen it. That also\n"
               "stops the indexer, which continues when you start it again." % pane)

    subprocess.run(["open", "-a", "Music"])
    print("\nHands off the mouse and keyboard. Starting in 5 seconds...\n", flush=True)
    time.sleep(5)

    passed, times = 0, []
    try:
        for artist, title in SONGS:
            own = ask(app, 'get count of (every track of library playlist 1 whose name is '
                           '"%s" and artist contains "%s")' % (title, artist))
            worked, seconds, note = False, 0.0, ""
            try:
                worked, seconds, note = try_song(app, artist, title)
            except Exception as e:  # report it and carry on with the next song
                note = "error: %r" % e
            passed += worked
            if worked:
                times.append(seconds)
            say("%s %4.1f s  %s - %s%s\n          %s" % (
                "OK  " if worked else "FAIL", seconds, artist, title,
                "" if own in ("0", "") else "  (already in your library)", note))
    except KeyboardInterrupt:
        say("Stopped early.")
    ask(app, "pause")
    app.ui_clear_search()
    say("\nRESULT: %d of %d songs played" % (passed, len(SONGS)))
    if times:
        say("Time to start: %.1f s on average, %.1f s at worst"
            % (sum(times) / len(times), max(times)))
    finish()


if __name__ == "__main__":
    main()
