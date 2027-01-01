# ---------- statistics for each player: decades, genres, streaks and head to head ----------
# From PLAYED (every song that was played to its answer) and RESULTS (the games). Names are
# counted as on the leaderboard: merged names together, hidden ones left out. Nothing new is
# saved, except that points mode's songs tell since 2027-01-01 who placed them right ("placed")
# and who named them ("names").

ENOUGH = 5  # guesses of a decade or a genre before it can be somebody's strongest or weakest


def guesses(song):
    """[(player's name, was the place right)] for a played song. A bought tile isn't a guess."""
    if isinstance(song.get("placed"), dict):  # points mode: everybody places every song
        return list(song["placed"].items())
    if song.get("player") and song.get("right") is not None and not song.get("bought"):
        return [(song["player"], song["right"])]
    return []


def namings(song):
    """[(player's name, [typed something, artist right, song right])] for a played song."""
    if isinstance(song.get("names"), dict):  # points mode
        return list(song["names"].items())
    if song.get("player") and "typed" in song and not song.get("bought"):
        return [(song["player"], [song["typed"], song.get("artist_ok"), song.get("title_ok")])]
    return []


def longest_run(hits):
    """(the longest run of right ones, the run that is still on)"""
    best = run = 0
    for hit in hits:
        run = run + 1 if hit else 0
        best = max(best, run)
    return best, run


def extremes(rows):
    """The strongest and the weakest of [name, right, guesses], if there is a difference."""
    known = [r for r in rows if r[2] >= ENOUGH]
    if not known:
        return None, None
    strong = max(known, key=lambda r: (r[1] / r[2], r[2]))
    weak = min(known, key=lambda r: (r[1] / r[2], -r[2]))
    return (strong, weak) if strong[1] / strong[2] > weak[1] / weak[2] else (None, None)


def ranks(g):
    """{name as on the leaderboard: how they did} in a finished game; smaller is better."""
    score, found = "points" if g["game"] == "points" else "tiles", {}
    for p in g["players"]:
        if not hidden(p["name"]):
            name = board_name(p["name"])
            rank = (p.get("place") or (1 if is_winner(p, g) else 99), -p.get(score, 0))
            found[name] = min(rank, found.get(name, rank))  # two names of one player
    return found


def player_statistics():
    """[{name, turns, placed, best_run, run, best_wins, wins_run, eras, genres, strong, weak,
    naming: [songs, artist right, song right], steals: [tried, right], against}] of everybody who has guessed or finished a game, the most guesses first."""
    people = {}

    def person(name):
        return people.setdefault(name.casefold(), {"name": name, "hits": [], "won": [], "era": {},
                                                   "genre": {}, "against": {},
                                                   "naming": [0, 0, 0], "steals": [0, 0]})
    # Names are typed in most games, but not when they are said aloud or shown: those songs
    # would count as not known. A game where nobody typed anything is left out of the naming.
    with_names = {song.get("game") for song in PLAYED if any(n[0] for _, n in namings(song))}
    for song in PLAYED:
        for name, (_, artist, title) in namings(song) if song.get("game") in with_names else ():
            if not hidden(name):
                count = person(board_name(name))["naming"]
                count[:] = [count[0] + 1, count[1] + bool(artist), count[2] + bool(title)]
        for steal in song.get("steals") or []:
            if not hidden(steal["player"]):
                count = person(board_name(steal["player"]))["steals"]
                count[:] = [count[0] + 1, count[1] + bool(steal["right"])]
        for name, right in guesses(song):
            if hidden(name):
                continue
            who = person(board_name(name))
            who["hits"].append(bool(right))
            for what in ("era", "genre"):
                count = who[what].setdefault(song.get(what) or "?", [0, 0])
                count[0] += bool(right)
                count[1] += 1
    for g in RESULTS:
        if g.get("stopped") or g.get("solo") or g.get("trial"):
            continue
        found = ranks(g)
        if len(found) < 2:
            continue
        for name, rank in found.items():
            who = person(name)
            who["won"].append(rank[0] == 1)
            for other, theirs in found.items():
                if other != name:
                    row = who["against"].setdefault(other.casefold(), [other, 0, 0, 0, 0])
                    row[1] += 1
                    row[2 if rank < theirs else 3 if rank > theirs else 4] += 1
    order = {"era": [e[0] for e in ERAS], "genre": list(dict.fromkeys(list(GENRES) + list(FINNISH)))}
    out = []
    for who in people.values():
        rows = {what: [[n, *who[what][n]] for n in names + sorted(set(who[what]) - set(names))
                       if n in who[what]] for what, names in order.items()}
        rows["genre"].sort(key=lambda r: -r[2])
        best, run = longest_run(who["hits"])
        wins, wins_run = longest_run(who["won"])
        strong, weak = zip(*(extremes(rows[what]) for what in ("era", "genre")))
        out.append({"name": who["name"], "turns": len(who["hits"]), "placed": sum(who["hits"]),
                    "best_run": best, "run": run, "games": len(who["won"]), "wins": sum(who["won"]),
                    "best_wins": wins, "wins_run": wins_run, "eras": rows["era"],
                    "genres": rows["genre"], "strong": [s for s in strong if s],
                    "weak": [w for w in weak if w], "naming": who["naming"], "steals": who["steals"],
                    "against": sorted(who["against"].values(), key=lambda a: (-a[1], a[0].casefold()))})
    return sorted(out, key=lambda p: (-p["turns"], p["name"].casefold()))


