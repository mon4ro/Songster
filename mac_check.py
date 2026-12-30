#!/usr/bin/env python3
"""
Checks the parts of Songster that only a real Mac can: the Music app, the clicking and the
cover for playing on one screen.

Run:   python3.13 mac_check.py --allow-clicking
Leave the mouse and keyboard alone for about a minute. Quit Songster first.
With --spotify it checks the Spotify app instead of Music (Spotify open and signed in).
With --anime it instead looks for every anime and J-pop song, about ten minutes, and
with --anime --only "Loser Girl,Totoro" only for those whose artist or title has those words.

It plays a few songs for some seconds each, and writes everything it saw to data/mac_check.txt.
It changes nothing in your library or in the game's own files.
"""
import os
import platform
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import songster as g

SONGS = [("a-ha", "Take On Me", 1985, "pop"), ("Bon Jovi", "It's My Life", 2000, "rock"),
         ("Käärijä", "Cha Cha Cha", 2023, "pop"),
         ("Antonio Vivaldi", "The Four Seasons: Spring", 1725, "classical")]
REPORT, FAILED = [], []

# Is there really a window above all others? Asks macOS for the list of windows.
WINDOWS = r"""
ObjC.import('CoreGraphics');
const list = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1, 0)));
JSON.stringify(list.filter(w => w.kCGWindowLayer === 1000).map(w =>
  [w.kCGWindowOwnerName, w.kCGWindowBounds.Width, w.kCGWindowBounds.Height, w.kCGWindowAlpha]));
"""


def note(text):
    REPORT.append(text)


def say(text):
    print(text, flush=True)
    note(text)


def check(name, test):
    began = time.time()
    try:
        good, details = test()
    except Exception as e:
        good, details = False, "%s: %s" % (type(e).__name__, e)
        note(traceback.format_exc())
    if good is False:
        FAILED.append(name)
    say("%-7s %-34s %4.1f s  %s" % ({True: "OK", False: "FAILED", None: "UNCLEAR"}[good], name,
                                    time.time() - began, details))
    return good


def music():
    version = g.PLAYER.app.version()
    return True, "%s %s, macOS %s, Python %s" % (g.PLAYER.app.name, version, platform.mac_ver()[0],
                                               platform.python_version())


def permission():
    g.PLAYER.clicker = g.PLAYER.app.searcher()
    return True, "Terminal may click" if g.PLAYER.app.name == "Music" else "Terminal may read Spotify's window"


def cover():
    with g.Curtain(g.PLAYER.clicker, "Test") as curtain:
        time.sleep(0.5)
        try:
            windows = g.PLAYER.script(WINDOWS, js=True)
        except RuntimeError as e:
            windows = "couldn't ask: %s" % e
        alive = curtain.process.poll() is None
        note("windows above all others: " + windows)
    if not alive:
        return False, "it closed by itself"
    if "[[" in windows:
        return True, "a window covers the screen"
    return None if "couldn't" in windows else False, "no covering window found: " + windows[:80]


def play(song, screens):
    def test():
        settings = {"screens": screens, "start": "beginning"}
        clicker, seen = g.PLAYER.clicker, []
        real = clicker.settled
        clicker.settled = lambda results: seen.append(real(results)) or seen[-1]
        try:
            g.PLAYER.wanted = song["id"]
            g.PLAYER.do_start(dict(song), settings)
        finally:
            clicker.settled = real
            for results in seen:
                note("results: " + "; ".join("%s [%s]" % (
                    r["name"], " / ".join(clicker.kind_and_artist(r))) for r in results))
        if g.PLAYER.loaded != song["id"]:
            return False, g.PLAYER.message or "it didn't start; see data/mac_check.txt"
        time.sleep(1.5)
        first = g.PLAYER.number("get player position")
        time.sleep(1)
        second = g.PLAYER.number("get player position")
        name = g.PLAYER.tell("get name of current track")
        g.PLAYER.stop_timer()
        g.PLAYER.tell("pause")
        moving = first is not None and second is not None and second > first
        return moving, "%s (%s)%s" % (name, clicker.label[1], "" if moving else
                                      ", but it doesn't move: %s, %s" % (first, second))
    return test


def controls():
    p = g.PLAYER
    p.tell("play")
    p.tell("set player position to 60")
    time.sleep(1)
    at = p.number("get player position")
    length = p.number("get duration of current track")
    p.tell("pause")
    good = at is not None and 59 < at < 65 and bool(length)
    return good, "position %s of %s" % (at, length)


def main():
    if "--allow-clicking" not in sys.argv[1:]:
        sys.exit("This check searches and clicks in your Music app. If that is fine, run:\n"
                 "  python3.13 mac_check.py --allow-clicking")
    g.write_json = lambda *a: None  # leave the game's own files alone
    spotify = "--spotify" in sys.argv[1:]
    if spotify:
        g.PLAYER = g.Player(g.MacSpotifyApp())
        if g.PLAYER.app.problem():
            sys.exit(g.PLAYER.app.problem())
    g.log = lambda *what: note("log: " + " | ".join(str(w) for w in what))
    say("Songster %s. Leave the mouse and keyboard alone for a minute.\n" % g.version_text())
    if "--anime" in sys.argv[1:]:
        if check("The Music app answers", music) and check("Permission to click", permission):
            only = sys.argv[sys.argv.index("--only") + 1].casefold().split(",") \
                if "--only" in sys.argv[1:-1] else [""]
            for song in [s for s in g.SONGS.values() if s["genre"] == g.ANIME and any(
                    w.strip() in (s["artist"] + " " + s["title"]).casefold() for w in only)]:
                g.PLAYER.misses, g.PLAYER.failures = [], 0  # each song on its own
                check("%s - %s" % (song["artist"][:14], song["title"][:18]), play(song, 2))
    elif check("The %s app answers" % g.PLAYER.app.name, music) and check("Permission", permission):
        if not spotify:
            check("Cover for one screen", cover)
        for n, (artist, title, year, genre) in enumerate(SONGS):
            song = {"id": artist + " - " + title, "artist": artist, "title": title, "year": year,
                    "genre": genre, "also_artists": [], "also_titles": []}
            g.SONGS.setdefault(song["id"], song)
            one = n % 2 == 0  # with and without the cover
            check("%s%s" % (title[:22], ", covered" if one else ""), play(song, 1 if one else 2))
        check("Pause and jump", controls)
    say("\n" + ("FAILED: " + ", ".join(FAILED) if FAILED else "ALL OK"))
    if not FAILED:
        try:
            pair = (g.short_version(platform.mac_ver()[0]), g.short_version(g.PLAYER.app.version()))
        except RuntimeError:
            pair = None
        table = "TESTED_SPOTIFY_MAC" if spotify else "TESTED"
        if pair and pair not in getattr(g, table):
            say("This macOS and %s weren't tested before. To mark them as tested, add\n"
                "this to %s in src/36_compat.py:  %r," % (g.PLAYER.app.name, table, pair))
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    with open(os.path.join(HERE, "data", "mac_check.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(REPORT) + "\n")
    print("Details are in data/mac_check.txt")
    sys.exit(bool(FAILED))


if __name__ == "__main__":
    main()
