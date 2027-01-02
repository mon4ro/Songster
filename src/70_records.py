# ---------- the clock, reports, results and the log ----------

def log(*what):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " | ".join(str(w) for w in what) + "\n")
    except OSError:
        pass


def song_started(song_id, seconds, name="", credit=""):
    """The song can be heard now, so the turn begins."""
    with LOCK:
        if not GAME or GAME.d["song"]["id"] != song_id:
            return
        song = GAME.d["song"]
        for n in other_artists(song, name, credit):
            if n not in song["also_artists"]:
                song["also_artists"].append(n)
        GAME.d["seconds"] = max(20, seconds)
        song["wait"] = round(time.time() - PLAYER.asked, 1)
        if GAME.d.get("paused"):
            PLAYER.order("pause")
        elif GAME.d["phase"] == "guess" and GAME.d["deadline"] is None:
            GAME.start_clock(max(20, seconds))
        record("heard", GAME, seconds=GAME.d["seconds"], wait=song["wait"], also=song["also_artists"])
        write_json(SAVE_FILE, GAME.d)
        changed()


def clock():
    while True:
        time.sleep(0.2)
        check_time()


def check_time():
    """End the turn, or the stealing, when the time is up."""
    global GAME
    with LOCK:
        d = GAME.d if GAME else None
        # A moment's grace, so that a phone can send the last letters typed.
        if not d or not d["deadline"] or time.time() < d["deadline"] + 0.8 * min(1, SPEED * 5):
            return
        trial = open_game(copy.deepcopy(d))
        if d["phase"] == "guess":
            trial.lock({}, time_up=True)
        elif d["phase"] == "steal":
            trial.reveal({})
        GAME = trial
        record("time up", GAME)
        queue_next()
        write_json(SAVE_FILE, GAME.d)
        changed()


KINDS = {"year": "wrong year", "artist": "another artist should be accepted",
         "title": "another title should be accepted", "recording": "wrong song or version played",
         "unknown": "nobody knows it", "other": "other"}
ABOUT = ("Problems reported by players of Songster. To fix them, write corrections.json in the "
         "same folder: {song id: {\"year\": 1984, \"genre\": \"pop\", \"artists\": [\"other accepted "
         "artist\"], \"titles\": [\"other accepted title\"], \"remove\": true}}, with only the keys "
         "that change. Check reported years against a reliable source first. A song listed in "
         "bad_songs.json stays out until it is deleted from there.")


def report(r):
    song = SONGS[r["id"]]
    kind = r["kind"] if r["kind"] in KINDS else "other"
    saved = read_json(REPORTS_FILE, None) or {"about": ABOUT, "reports": []}
    entry = {"time": time.strftime("%Y-%m-%d %H:%M"), "problem": KINDS[kind],
             "details": str(r.get("text") or "").strip()[:300], "by": str(r.get("by") or "")[:30],
             "song": {k: song[k] for k in ("id", "artist", "title", "year", "genre", "region")},
             "fixed": False}
    if GAME and GAME.d["song"]["id"] == song["id"]:
        entry["typed"] = GAME.d["naming"] or GAME.d.get("scores")
        entry["also_accepted"] = GAME.d["song"]["also_artists"]
    if PLAYER.clicker and PLAYER.loaded == song["id"]:
        entry["music_app_label"] = " / ".join(PLAYER.clicker.label)
    saved["reports"].append(entry)
    write_json(REPORTS_FILE, saved)


ADDED = {"message": "", "busy": False}


def add_artist(name, genre, title):
    """Look up an artist like build_songs.py does, and add their best-known songs."""
    ADDED.update(message="Looking up %s. This can take a minute..." % name, busy=True)
    changed()
    try:
        message = find_songs(name, genre, title)
    except (Exception, SystemExit) as e:  # whatever happens, it must be possible to try again
        message = "Couldn't look up %s: %s" % (name, e)
    ADDED.update(message=message, busy=False)
    changed()


def find_songs(name, genre, title):
    if os.path.join(HERE, "songs") not in sys.path:
        sys.path.insert(0, os.path.join(HERE, "songs"))
    try:
        import build_songs as index
    except ImportError:
        return "songs/build_songs.py is missing. Update Songster, or set it up again."
    index.save_cache = lambda: None  # leave the indexer's own files alone
    ask, until = getattr(index, "_ask", index.raw_request), time.time() + 180
    index._ask = ask

    def ask_in_time(url, body):
        if time.time() > until:
            raise RuntimeError("the music database is too busy, try again later.")
        return ask(url, body)
    index.raw_request = ask_in_time
    artist = index.find_artist(name, False)
    if not artist:
        return "MusicBrainz doesn't know %s. Check the spelling." % name
    rows = [[title, 0]] if title else index.top_songs(artist)[:12]
    if not rows:  # ListenBrainz gives the best-known songs; since 2027 it may ask for a login
        return ("Couldn't get %s's best-known songs: ListenBrainz didn't answer. Name a song in the "
                "second box to add just that one." % name)
    years = index.first_years(artist, [t for t, _ in rows]) if rows else []
    if genre == "iskelmä" and artist["country"] != "FI":
        genre = "pop"
    found = [{"artist": name, "title": t, "year": y, "genre": genre,
              "country": artist["country"], "listeners": n}
             for (t, n), y in zip(rows, years) if y]
    with LOCK:
        have = {(short_name(s["artist"]), title_key(s["title"])) for s in SONGS.values()}
        new = [s for s in found if (short_name(name), title_key(s["title"])) not in have]
        write_json(EXTRA_FILE, read_json(EXTRA_FILE, []) + new)
        for s in new:
            s = dict(s, id=s["artist"] + " - " + s["title"], era=era_of(s["year"]), fame=0.8,
                     region=region_of(s), kids=genre == KIDS, also_artists=[], also_titles=[],
                     **{"from": "added"})
            SONGS[s["id"]] = s
            TITLES.update("".join(answer_words(f)) for f in title_forms(s["title"])[:2])
        ARTISTS["".join(artist_words(name))] = artist_words(name)
    log("added", name, genre, len(new))
    if not new:
        return "No new songs found for %s." % name + (" The list already has them." if found else "")
    return "Added %d song%s by %s: %s. They can come up from the next game on." % (
        len(new), "s" * (len(new) > 1), name, ", ".join("%s (%d)" % (s["title"], s["year"]) for s in new))


def is_winner(p, g):
    return p.get("place") == 1 or p["name"] == g["winner"]


def board_name(name):
    """The name that a player is counted under: a merged name goes where it was merged."""
    merged, seen = {k.casefold(): v for k, v in NAMES["merged"].items()}, set()
    while name.casefold() in merged and name.casefold() not in seen:
        seen.add(name.casefold())
        name = merged[name.casefold()]
    return name


def hidden(name):
    return board_name(name).casefold() in {n.casefold() for n in NAMES["hidden"]}


def leaderboard():
    """The players of all games, with merged names together and hidden ones left out.
    The games themselves stay as they were played, so all of it can be undone."""
    games = RESULTS + ([GAME.result()] if GAME and GAME.d["places"] else [])
    counted = ("turns", "placed", "named", "stolen", "knew")
    table, shown, stopped = {}, 0, 0
    for g in games:
        if g.get("solo") or g.get("trial"):  # solo games have their own table: one player
            continue                         # always "wins" them
        won = {}  # the names in this game, and whether they won it
        for p in g["players"]:
            if hidden(p["name"]):
                continue
            name = board_name(p["name"])
            row = table.setdefault(name.casefold(), dict.fromkeys(
                ("games", "wins", "stopped") + counted, 0))
            row["name"] = name
            if name.casefold() not in won:  # two aliases in one game count once
                row["stopped" if g.get("stopped") else "games"] += 1
            if is_winner(p, g) and not won.get(name.casefold()):
                row["wins"] += 1
            won[name.casefold()] = won.get(name.casefold()) or is_winner(p, g)
            for k in counted:
                row[k] += p.get(k, 0)
        shown += bool(won)
        stopped += bool(won) and bool(g.get("stopped"))
    rows = sorted(table.values(), key=lambda x: (-x["wins"], -x["wins"] / max(1, x["games"]),
                                                 -x["placed"] / max(1, x["turns"])))
    return {"rows": rows, "games": shown, "stopped": stopped, "solo": solo_table(),
            "hidden": sorted(NAMES["hidden"], key=str.casefold),
            "merged": sorted([[old, new] for old, new in NAMES["merged"].items()],
                             key=lambda m: m[0].casefold())}


def forget(name):
    """Undo what was done to this name: it counts on its own again."""
    NAMES["merged"] = {k: v for k, v in NAMES["merged"].items() if k.casefold() != name.casefold()}
    NAMES["hidden"] = [n for n in NAMES["hidden"] if n.casefold() != name.casefold()]


def spelled(name):
    """The name as the games have it, for a name typed in another case."""
    for g in RESULTS[::-1]:
        for p in g["players"]:
            if board_name(p["name"]).casefold() == name.casefold():
                return board_name(p["name"])
    return name


def solo_runs(trial=False):
    """(player's name, length, score, when) of every finished score run, or time trial (its
    seconds), with merged names joined."""
    for g in RESULTS:
        if (g.get("trial") if trial else g.get("solo")) and not g.get("stopped") and g["players"]:
            p = g["players"][0]
            if not hidden(p["name"]):
                yield (board_name(p["name"]), g["goal"],
                       g.get("seconds", 0) if trial else p.get("points", 0), g.get("time", 0))


def solo_best(name, goal, trial=False):
    """This player's best earlier run of this length: {points or seconds, date} or None.
    A score run's best is the most points, a time trial's the fewest seconds."""
    mine = [(score, when) for who, length, score, when in solo_runs(trial)
            if who.casefold() == board_name(name).casefold() and length == goal]
    if not mine:
        return None
    score, when = min(mine, key=lambda m: (m[0] if trial else -m[0], m[1]))  # first reached
    return {"seconds" if trial else "points": score,
            "date": time.strftime("%Y-%m-%d", time.localtime(when))}


def solo_table():
    """[{name, best: {songs: {points, runs}}, trial: {tiles: {seconds, runs}}}]."""
    table = {}
    for trial, key, better in ((False, "best", max), (True, "trial", min)):
        for who, length, score, when in solo_runs(trial):
            row = table.setdefault(who.casefold(), {"name": who, "best": {}, "trial": {}})
            unit = "seconds" if trial else "points"
            best = row[key].setdefault(str(length), {unit: score, "runs": 0})
            best[unit], best["runs"] = better(best[unit], score), best["runs"] + 1
    return sorted(table.values(), key=lambda r: r["name"].casefold())


def change_names(r):
    """Merge two names of one player, rename one, hide one, or undo any of it."""
    if "rename" in r:
        old, new = str(r["rename"]).strip()[:40], " ".join(str(r["to"]).split())[:40]
        if not old or not new or old == new:
            raise Oops("Choose a name and type the new one.")
        if new.casefold() != old.casefold():
            if board_name(new).casefold() == old.casefold():
                forget(new)  # an alias of this player becomes the name
            new = spelled(board_name(new))
        forget(old)
        NAMES["merged"][old] = new
    elif "merge" in r:
        old, new = str(r["merge"]).strip()[:40], str(r["into"]).strip()[:40]
        if not old or not new or old.casefold() == new.casefold():
            raise Oops("Choose two different names.")
        if board_name(new).casefold() == old.casefold():
            raise Oops("%s is already merged into %s." % (new, old))
        new = spelled(board_name(new))
        forget(old)
        NAMES["merged"][old] = new
    elif "hide" in r:
        name = spelled(board_name(str(r["hide"]).strip()[:40]))
        if not name:
            raise Oops("Choose a name.")
        if not hidden(name):
            NAMES["hidden"].append(name)
    elif "restore" in r:
        forget(str(r["restore"]))
    else:
        raise Oops("Not found")
    write_json(NAMES_FILE, NAMES)


def store_result():
    """The game ends now, also when the others play on and stop halfway."""
    leave(played_song(GAME) if GAME else None)
    if GAME and (GAME.d["places"] or GAME.d.get("songs")):  # stopped early: kept, but marked
        RESULTS.append(dict(GAME.result(), **{"stopped": True} if not GAME.d["places"] else {}))
        write_json(RESULTS_FILE, RESULTS)
    if GAME and GAME.d.get("songs"):
        write_tables()


# Every song that was played to its answer, and what became of it.

def played_song(game):
    """What to remember of the song on the screen. None before its answer."""
    d = game.d
    if d["phase"] not in ("revealed", "won") or not d.get("result"):
        return None
    song, result, names = d["song"], d["result"], [t["name"] for t in d["teams"]]
    entry = {"game": d.get("began", 0), "time": int(time.time()), "round": d["round"],
             "wait": song.get("wait"), "region": SONGS.get(song["id"], {}).get("region", ""),
             "era": era_of(song["year"])}
    entry.update({k: song[k] for k in ("id", "artist", "title", "year", "genre")})
    if d["turn"] is None:
        entry["points"] = {n: x["points"] for n, x in zip(names, d["scores"])}
        entry["placed"] = {n: x["place"] == game.PLACE for n, x in zip(names, d["scores"])}
        entry["names"] = {n: [bool(x["artist"] or x["title"]), x["artist_ok"], x["title_ok"]]
                          for n, x in zip(names, d["scores"])}  # typed, artist right, song right
    else:
        entry.update(player=names[d["turn"]], right=result["right"], bought=result["bought"],
                     counted=bool(result.get("awarded")),  # the players counted the place as right
                     winner="" if result["winner"] is None else names[result["winner"]],
                     named=d["bonus"] is True, knew=[names[x["team"]] for x in d.get("others", [])
                                             if x["artist_ok"] and x["title_ok"]])
        naming = d.get("naming")
        entry.update(typed=bool(naming), artist_ok=bool(naming and naming["artist_ok"]),
                     title_ok=bool(naming and naming["title_ok"]),
                     steals=[{"player": names[s["team"]], "right": s["right"]}
                             for s in d.get("stolen_by") or []],
                     tokens={t["name"]: t["tokens"] for t in d["teams"]})
    return entry


def leave(entry):
    """The game goes on to something else: this song's story is over."""
    if entry and (entry["game"], entry["round"]) not in {
            (p["game"], p["round"]) for p in PLAYED[-3:]}:
        PLAYED.append(entry)
        write_json(PLAYED_FILE, PLAYED)


def forget_songs(d):
    """A game that was thrown away isn't counted: its songs go from the statistics too. (They
    still count as heard, which is kept elsewhere.)"""
    began = d.get("began")
    left = [p for p in PLAYED if not began or p.get("game") != began]
    if len(left) < len(PLAYED):
        PLAYED[:] = left
        write_json(PLAYED_FILE, PLAYED)


def read_old_log():
    """Games from before there was a list of songs: the log has most of it."""
    games, played, drawn = [], [], {}
    try:
        with open(LOG_FILE, encoding="utf-8") as f:
            lines = [x.rstrip("\n") for x in f]
    except OSError:
        return games, played
    for line in lines:
        try:
            when = int(time.mktime(time.strptime(line[:19], "%Y-%m-%d %H:%M:%S")))
        except ValueError:
            continue
        what = line[20:].split(" | ")
        if what[0] == "NEW GAME" and len(what) > 3:
            games.append({"began": when, "names": sorted(what[1].split(", ")), "songs": 0})
        elif what[0] == "song" and len(what) == 4 and what[2].isdigit():
            artist, _, title = what[1].partition(" - ")
            year = int(what[2])
            drawn[what[1]] = {"id": what[1], "artist": artist, "title": title, "year": year,
                              "genre": what[3], "era": era_of(year), "region": SONGS.get(
                                  what[1], {}).get("region", "")}
        elif what[0] == "reveal" and len(what) > 1 and what[1] in drawn and games:
            games[-1]["songs"] += 1
            played.append(dict(drawn[what[1]], game=games[-1]["began"], time=when,
                               round=games[-1]["songs"],
                               winner="" if what[-1] == "-" else what[-1]))
    return games, played


def load_played():
    """All played songs. The first time, also fill in when the earlier games began."""
    if os.path.exists(PLAYED_FILE):
        return read_json(PLAYED_FILE, [])
    games, played = read_old_log()
    for r in RESULTS:
        mine = [g for g in games if g["began"] <= r["time"]
                and g["names"] == sorted(p["name"] for p in r["players"])]
        if mine and not r.get("began"):
            r.update(began=mine[-1]["began"], songs=mine[-1]["songs"])
    if played:
        write_json(PLAYED_FILE, played)
        write_json(RESULTS_FILE, RESULTS)
    return played


def kind_of(g):
    if g.get("solo"):
        name = "Score run, %d songs" % g["goal"]
    elif g.get("trial"):
        name = "Time trial, %d tiles" % g["goal"]
    elif g["game"] == "points":
        name = "Points, %d songs" % g["goal"]
    else:
        name = "%s, %d tiles" % (g["game"].capitalize(), g["goal"])
    return (name + " (children)" * bool(g.get("kids")) + " (film music)" * bool(g.get("film"))
            + " (stopped)" * bool(g.get("stopped")))


def games_list():
    """Finished games, the latest first."""
    out = []
    for g in RESULTS[::-1]:
        began = g.get("began")
        players = sorted(g["players"], key=lambda p: (
            p.get("place") or 99, -p.get("points", 0), -p.get("tiles", 0)))
        score = "points" if g["game"] == "points" else "tiles"
        out.append({"date": time.strftime("%Y-%m-%d", time.localtime(began or g["time"])),
                    "start": time.strftime("%H:%M", time.localtime(began)) if began else "",
                    "minutes": round((g["time"] - began) / 60) if began else None,
                    "kind": kind_of(g), "songs": g.get("songs") or None, "winner": g["winner"],
                    "stopped": bool(g.get("stopped")),
                    "players": [{"name": p["name"], "score": p.get(score, 0),
                                 "place": p.get("place")} for p in players]})
    return out


def played_mix():
    """What was chosen and what was played, in games where the settings are known."""
    known = [g for g in RESULTS if g.get("mix") and not g.get("kids") and not g.get("film")]
    if GAME and GAME.d.get("mix") and not (GAME.d["settings"]["kids"]
                                           or GAME.d["settings"].get("film")):
        known = known + [GAME.d]
    chosen, played = {}, {}
    began = {g.get("began"): g for g in known}
    songs = [p for p in PLAYED if p["game"] in began]
    for p in songs:
        for what in ("genre", "era", "region"):
            count = played.setdefault(what, {})
            count[p[what]] = count.get(p[what], 0) + 1
            for name, part in began[p["game"]]["mix"][what].items():
                total = chosen.setdefault(what, {})
                total[name] = total.get(name, 0) + part
    order = {"genre": list(dict.fromkeys(list(GENRES) + list(FINNISH))),
             "era": [e[0] for e in ERAS], "region": ["INT", "FI"]}
    return {"songs": len(songs), "all": len(PLAYED), "rows": {
        what: [[n, round(chosen[what].get(n, 0), 1), played[what].get(n, 0)] for n in names
               if n in chosen[what] or n in played[what]]
        for what, names in order.items() if songs}}


def statistics():
    waits = [p["wait"] for p in PLAYED[-100:] if p.get("wait") is not None]
    return {"board": leaderboard(), "games": games_list(), "mix": played_mix(),
            "players": player_statistics(),
            "wait": round(sum(waits) / len(waits), 1) if waits else None}


def table(rows):
    """For Excel with Finnish settings: semicolons, and a mark that says UTF-8."""
    out = io.StringIO()
    csv.writer(out, delimiter=";", lineterminator="\r\n").writerows(rows)
    return "\ufeff" + out.getvalue()


def games_table():
    rows = [["date", "start", "minutes", "game", "songs", "winner", "player", "place", "score",
             "turns", "right place", "songs named", "steals", "knew on others' turns"]]
    for g, shown in zip(RESULTS[::-1], games_list()):
        for p in g["players"]:
            score = p.get("points", 0) if g["game"] == "points" else p.get("tiles", 0)
            rows.append([shown["date"], shown["start"], shown["minutes"], shown["kind"],
                         shown["songs"], g["winner"], p["name"], p.get("place"), score,
                         p["turns"], p["placed"], p["named"], p["stolen"], p.get("knew", 0)])
    return table(rows)


def songs_table():
    rows = [["game", "round", "time", "artist", "song", "year", "era", "genre", "region", "player",
             "right place", "tile went to", "named", "knew too", "points", "seconds to start"]]
    for p in PLAYED:
        at = time.localtime(p["time"])
        rows.append([time.strftime("%Y-%m-%d %H:%M", time.localtime(p["game"])), p["round"],
                     time.strftime("%H:%M:%S", at), p["artist"], p["title"], p["year"], p["era"],
                     p["genre"], p["region"], p.get("player", ""),
                     {True: "yes", False: "no"}.get(p.get("right"), ""), p.get("winner", ""),
                     {True: "yes", False: "no"}.get(p.get("named"), ""),
                     ", ".join(p.get("knew", [])),
                     ", ".join("%s %d" % x for x in p.get("points", {}).items()),
                     "" if p.get("wait") is None else str(p["wait"]).replace(".", ",")])
    return table(rows)


TABLES = {"games.csv": games_table, "songs_played.csv": songs_table}


def write_tables():
    for name, make in TABLES.items():
        try:
            with open(os.path.join(DATA, name), "w", encoding="utf-8", newline="") as f:
                f.write(make())
        except OSError as e:  # Excel may have it open; the next game writes it again
            log("could not write", name, e)


def setup_info():
    stopped = TROUBLE["now"] and TROUBLE["now"]["stops"]  # told instead of an unknown version
    playable = [s for i, s in SONGS.items() if i not in BAD and PLAYER.can_play(i)]
    return {"source": SOURCE, "songs": len(SONGS), "playable": len(playable),
            "finnish": sum(s["region"] == "FI" for s in playable),
            "clicking": PLAYER.clicker is not None, "app": PLAYER.app.name, "apps": player_apps(), "message": PLAYER.setup_message,
            "scanning": PLAYER.scanning, "join": JOIN, "board": leaderboard(), "added": ADDED,
            "last": LAST,
            "build": BUILD, "version": version_text(), "help": help_info(), "history": history_info(), "lobby": lobby_for_screen(), "saved": saved_games(), "trouble": TROUBLE["now"],
            "compat": "" if COMPAT["ok"] or stopped else COMPAT["text"],
            "kids": sum(s["kids"] for s in SONGS.values()),
            "films": sum(s["genre"] == FILM for s in SONGS.values()), "facts": len(FACTS),
            "genres": GENRES, "eras": {e[0]: e[3] for e in ERAS}}


def shopping_list(raw):
    """A balanced list of songs that are not in the library yet."""
    settings = dict(clean_settings(dict(raw, teams=["x"])), sound=False)
    picker = Picker(settings)
    allowed = [s for s in picker.allowed() if s["id"] not in PLAYER.tracks]
    lines = []
    while len(lines) < 200:
        song = picker.pick(allowed) if allowed else None
        if not song:
            break
        lines.append(song["artist"] + " - " + song["title"])
    return "\n".join(lines)


