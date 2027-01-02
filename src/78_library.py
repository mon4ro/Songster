# ---------- the menu's Songs and library: every song the game can draw, searched ----------
# Only the main screen may read it (a phone would see every year). "Leave out" keeps a song
# out of games, as "Report this song" does (BAD); songs added with "Add an artist" can be
# removed again. Decided with the user on 2027-01-02, from dev/docs/mockups/library.html.

LEFT_OUT = "left out"   # BAD's reason for a song left out in Songs and library


def song_list():
    """What the search shows: one short row per song, and the counts."""
    rows = []
    for s in SONGS.values():
        state = "out" if s["id"] in BAD else "missing" if s["id"] in MISSING else ""
        rows.append([s["id"], s["year"], s["title"], s["artist"], s["genre"], s["region"],
                     s.get("from", "built"), int(HISTORY.get(s["id"], 0)), state,
                     BAD.get(s["id"], "") if state == "out" else ""])
    used = [s for s in SONGS.values() if s["id"] not in BAD]
    return {"rows": rows, "songs": len(used), "finnish": sum(s["region"] == "FI" for s in used),
            "added": sum(s.get("from") == "added" for s in SONGS.values()), "now": int(time.time())}


def leave_out(song_id, out):
    """Keeps a song out of games, or puts it back (also one reported during a game)."""
    if song_id not in SONGS:
        raise Oops("That song isn't in the list any more. Reload the page.")
    if out:
        BAD.setdefault(song_id, LEFT_OUT)
    else:
        BAD.pop(song_id, None)
    write_json(BAD_FILE, BAD)
    log("library", "left out" if out else "put back", song_id)


def remove_added(song_id):
    """A song added with "Add an artist" goes away again, from this computer's list."""
    song = SONGS.get(song_id)
    if not song or song.get("from") != "added":
        raise Oops("Only songs added with Add an artist can be removed.")
    if GAME and GAME.d.get("song", {}).get("id") == song_id and GAME.d["phase"] != "won":
        raise Oops("This song is playing in the game now. Remove it after it.")
    kept = [s for s in read_json(EXTRA_FILE, []) if s["artist"] + " - " + s["title"] != song_id]
    write_json(EXTRA_FILE, kept)
    SONGS.pop(song_id, None)
    BAD.pop(song_id, None)
    write_json(BAD_FILE, BAD)
    log("library", "removed", song_id)


def ask_for_songs(artist, title, genre):
    """Add an artist's "Ask for these songs": an email to the developers, with the songs typed
    in the panel and those added on this computer, so that they can come into everyone's
    Songster with a new version. Songster sends nothing: the player presses Send."""
    artist, title = " ".join(artist.split())[:80], " ".join(title.split())[:80]
    added = [s for s in SONGS.values() if s.get("from") == "added"]
    if not artist and not added:
        raise Oops("Type an artist, and a song if you like, then ask.")
    lines = ["Hello,", "", "Please add these to Songster:", ""]
    if artist:
        lines.append("- %s%s (%s)" % (artist, " - " + title if title else ", the best-known songs", genre))
    if added:
        lines += ["", "Added with Add an artist on this computer:"]
        lines += ["- %s - %s (%d, %s)" % (s["artist"], s["title"], s["year"], s["genre"])
                  for s in sorted(added, key=lambda s: (s["artist"], s["year"]))[:60]]
    lines += ["", "From Songster %s" % version_text()]
    OPEN["it"]("mailto:%s?subject=%s&body=%s" % (REPORT_TO, urllib.parse.quote("Songster: songs to add"),
                                                 urllib.parse.quote("\n".join(lines) + "\n")))
    log("library", "asked for songs", artist or "-", len(added))
