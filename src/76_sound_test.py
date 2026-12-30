
# ---------- "Test the sound": the start page's, mac_check.py's and spotify_check.py's ----------
# One list of songs and one way of judging. The page's test plays them with the running
# Songster's own PLAYER, the way a game does (a second program would control the same app at
# the same time), between games only; the two checks are for the developers.

SOUND_SONGS = [("a-ha", "Take On Me", 1985, "pop"), ("Bon Jovi", "It's My Life", 2000, "rock"),
               ("Käärijä", "Cha Cha Cha", 2023, "pop"),
               ("Antonio Vivaldi", "The Four Seasons: Spring", 1725, "classical")]
SOUND_FILE_NAME = "sound_test.txt"  # the last result, for the report
HELP["sound"] = {"busy": False, "results": [], "done": "", "error": ""}


def sound_song(artist, title, year, genre):
    return {"id": artist + " - " + title, "artist": artist, "title": title, "year": year,
            "genre": genre, "also_artists": [], "also_titles": [], "kids": False,
            "region": "FI" if artist == "Käärijä" else "INT"}


def judge(first, second):
    """Did the song really play from its start? Two positions a little apart."""
    return None not in (first, second) and second > first and first < 10


def try_song(song, screens, wait=None, playing=None):
    """(played, what happened, the name the app shows) for one song, played like a game's
    would be. playing(name): a check's own look at what plays, before it is paused."""
    wait = wait or time.sleep
    app = PLAYER.app
    PLAYER.misses, PLAYER.failures = [], 0  # each song on its own
    PLAYER.wanted = song["id"]
    PLAYER.do_start(dict(song), {"screens": screens, "start": "beginning"})
    if PLAYER.loaded != song["id"]:
        return False, PLAYER.message or "it didn't start", ""
    PLAYER.stop_timer()
    first = app.position()
    wait(2)
    second = app.position()
    name = app.now_playing() or ""
    if playing:
        playing(name)
    app.pause()
    if not judge(first, second):
        return False, "it started but doesn't play from the start (%s s, then %s s)" % (
            first, second), name
    return True, "plays: %s" % (name or song["title"]), name


def start_sound_test(wait=None):
    state = HELP["sound"]
    if state["busy"]:
        raise Oops("The sound is being tested already.")
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first.")
    if COMPAT.get("ok") is False or PLAYER.app.problem():
        raise Oops(PLAYER.app.problem() or COMPAT.get("text") or "Sound doesn't work here.")
    if PLAYER.clicker is None:
        raise Oops("Songster was started without --allow-clicking, so only songs in your "
                   "library can play. Start it with Songster.command or Songster.bat.")
    if PLAYER.app.is_playing():
        raise Oops("Something is playing in the music app. Pause it first, then test.")
    state.update(busy=True, results=[], done="", error="")
    changed()

    def work():
        lines = ["Sound test, Songster %s, %s, %s" % (version_text(), PLAYER.app.name,
                                                     time.strftime("%Y-%m-%d %H:%M"))]
        try:
            for n, row in enumerate(SOUND_SONGS):
                song = sound_song(*row)
                ours = song["id"] not in SONGS  # only for the test: not one of the game's
                SONGS.setdefault(song["id"], song)
                try:
                    ok, said, _ = try_song(song, 1 if n % 2 == 0 else 2, wait)
                except Exception as e:  # one song's trouble is that song's result
                    ok, said = False, "error: %s" % (str(e) or repr(e))
                finally:
                    if ours:
                        SONGS.pop(song["id"], None)
                state["results"].append({"song": "%s - %s" % (row[0], row[1]), "ok": ok,
                                         "said": said})
                lines.append("%s  %s - %s: %s" % ("OK    " if ok else "FAILED", row[0], row[1], said))
                changed()
            good = sum(r["ok"] for r in state["results"])
            state["done"] = ("The sound works: all %d songs played." % good
                             if good == len(SOUND_SONGS) else
                             "%d of %d songs played. Make a report, so that it can be fixed."
                             % (good, len(SOUND_SONGS)))
        finally:
            lines.append(state["done"] or "stopped")
            try:
                with open(os.path.join(DATA, SOUND_FILE_NAME), "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                pass
            state["busy"] = False
            changed()
    threading.Thread(target=work, daemon=True).start()
