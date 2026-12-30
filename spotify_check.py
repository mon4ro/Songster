#!/usr/bin/env python3
"""
Checks the parts of Songster that only a real Windows PC can: finding and playing songs in
the Spotify app, and the cover for playing on one screen.

Run:   py spotify_check.py --allow-playing
Spotify must be open, signed in and paused. Leave it alone for about a minute. Quit
Songster first.

It plays a few songs for some seconds each, and writes everything it saw to
spotify_check.txt. If somebody else's music starts in Spotify meanwhile, it stops at once
and leaves that music alone. It changes nothing in your library or the game's own files.
"""
import os
import platform
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import songster as g

SONGS = [("Bon Jovi", "It's My Life", 2000, "rock"), ("a-ha", "Take On Me", 1985, "pop"),
         ("Käärijä", "Cha Cha Cha", 2023, "pop"),
         ("Antonio Vivaldi", "The Four Seasons: Spring", 1725, "classical")]
REPORT, FAILED = [], []


class Busy(Exception):
    """Somebody is listening to Spotify."""


def note(text):
    REPORT.append(text)


def say(text):
    print(text, flush=True)
    note(text)


def nobody_listens():
    """Between songs this check has always paused: whatever plays is somebody's own."""
    if g.PLAYER.app.is_playing():
        raise Busy


def check(name, test):
    nobody_listens()
    began = time.time()
    try:
        good, details = test()
    except Exception as e:
        good, details = False, "%s: %s" % (type(e).__name__, e)
        note(traceback.format_exc())
    if not good:
        FAILED.append(name)
    say("%-7s %-34s %4.1f s  %s" % ("OK" if good else "FAILED", name, time.time() - began, details))
    return good


def spotify():
    app = g.PLAYER.app
    if app.problem():
        return False, app.problem()
    trouble = app.trouble()
    if trouble:
        return False, trouble["text"]
    g.PLAYER.clicker = app.searcher()
    return True, "Spotify %s, Windows %s, Python %s" % (app.version(), platform.version(),
                                                        platform.python_version())


def cover():
    with g.PLAYER.app.cover(g.PLAYER.clicker, "Test") as c:
        time.sleep(1)
        alive = c.process.poll() is None
    return alive, "it was up for a second" if alive else "it closed by itself"


def ours():
    """Is it still the song this check started? If not, it isn't ours to pause or move."""
    now = g.PLAYER.app.now_playing()
    if g.plain(g.PLAYER.clicker.label[0]) not in g.plain(now):
        raise Busy
    return now


def play(song, screens):
    def test():
        p, searcher, seen = g.PLAYER, g.PLAYER.clicker, []
        real = searcher.look_up
        searcher.look_up = lambda query: seen.append(real(query)) or seen[-1]
        try:
            p.wanted = song["id"]
            p.do_start(dict(song), {"screens": screens, "start": "beginning"})
        finally:
            searcher.look_up = real
            for ok, results, why in seen:
                note("results: %s" % (why or "; ".join("%s [%s]%s" % (
                    r["name"], r["artist"], " video" * r["video"]) for r in results)))
        if p.loaded != song["id"]:
            return False, p.message or "it didn't start; see data/spotify_check.txt"
        p.stop_timer()
        first = p.app.position()
        time.sleep(2)
        second, name = p.app.position(), ours()
        p.app.pause()
        time.sleep(0.7)
        good = None not in (first, second) and second > first and first < 10
        return good, "%s (%s), from %s s to %s s" % (name, searcher.label[1], first, second)
    return test


def controls():
    """Jump, go on and pause, in the song that was played last."""
    app = g.PLAYER.app
    ours()
    app.seek(60)
    app.resume()
    time.sleep(1.5)
    at, length, on = app.position(), app.duration(), app.is_playing()
    ours()
    app.pause()
    time.sleep(0.7)
    off = not app.is_playing()
    good = at is not None and 59 < at < 65 and bool(length) and on and off
    return good, "position %s of %s, %s, then %s" % (
        at, length, "playing" if on else "not playing", "paused" if off else "still playing")


def main():
    if "--allow-playing" not in sys.argv[1:]:
        sys.exit("This check searches and plays songs in your Spotify app. If that is fine, run:\n"
                 "  py spotify_check.py --allow-playing")
    if sys.platform != "win32":
        sys.exit("This check is for Windows. On a Mac, use mac_check.py.")
    g.write_json = lambda *a: None  # leave the game's own files alone
    g.log = lambda *what: note("log: " + " | ".join(str(w) for w in what))
    say("Songster %s. Leave Spotify alone for a minute.\n" % g.version_text())
    try:
        if not g.PLAYER.app.problem():
            nobody_listens()
        if check("Spotify answers", spotify):
            check("Cover for one screen", cover)
            for n, (artist, title, year, genre) in enumerate(SONGS):
                song = {"id": artist + " - " + title, "artist": artist, "title": title,
                        "year": year, "genre": genre, "also_artists": [], "also_titles": []}
                g.SONGS.setdefault(song["id"], song)
                one = n % 2 == 0  # with and without the cover
                check("%s%s" % (title[:22], ", covered" if one else ""), play(song, 1 if one else 2))
            check("Pause and jump", controls)
    except Busy:
        FAILED.append("stopped")
        say("STOPPED: something else is playing in Spotify. Pause it and run this again.")
    say("\n" + ("FAILED: " + ", ".join(FAILED) if FAILED else "ALL OK"))
    if not FAILED:
        version = g.short_version(g.PLAYER.app.version())
        if version not in g.TESTED_SPOTIFY:
            say("This Spotify wasn't tested before. To mark it as tested, add this to\n"
                "TESTED_SPOTIFY in src/36_compat.py:  %r," % version)
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    with open(os.path.join(HERE, "data", "spotify_check.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(REPORT) + "\n")
    print("Details are in data/spotify_check.txt")
    sys.exit(bool(FAILED))


if __name__ == "__main__":
    main()
