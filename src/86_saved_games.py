
# ---------- games saved for later ----------
# "End game" on the main screen offers "Save it for later": the game is put aside in
# data/saved_games/ and isn't counted on the leaderboard. The start page lists the saved games
# with Continue and Delete; the newest KEEP_SAVED stay. On Continue the phones choose their
# names again (a day later they may be other phones).

SAVED_DIR = os.path.join(DATA, "saved_games")
KEEP_SAVED = 10


def saved_path(name):
    name = os.path.basename(str(name or ""))
    if not re.fullmatch(r"[0-9-]+\.json", name):
        raise Oops("No such saved game.")
    return os.path.join(SAVED_DIR, name)


def save_for_later():
    """The game in progress goes aside; nothing is counted yet."""
    if not GAME or GAME.d["phase"] == "won":
        raise Oops("There is no game in progress to save.")
    os.makedirs(SAVED_DIR, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + ".json"
    d = copy.deepcopy(GAME.d)
    d["deadline"], d["paused"] = None, None
    write_json(os.path.join(SAVED_DIR, name), {"saved": int(time.time()), "game": d})
    log("saved for later", ", ".join(t["name"] for t in d["teams"]))
    for old in sorted(f for f in os.listdir(SAVED_DIR) if f.endswith(".json"))[:-KEEP_SAVED]:
        os.remove(os.path.join(SAVED_DIR, old))


def saved_games():
    """For the start page: the saved games, newest first."""
    found = []
    if os.path.isdir(SAVED_DIR):
        for name in sorted(os.listdir(SAVED_DIR), reverse=True):
            entry = read_json(os.path.join(SAVED_DIR, name), None) if name.endswith(".json") else None
            if not entry or "game" not in entry:
                continue
            d, s = entry["game"], entry["game"]["settings"]
            if s.get("game") == "points":
                how_far = "song %d of %d" % (d.get("number", 1), s["goal"])
            else:
                how_far = "%d of %d tiles" % (max((len(t["cards"]) for t in d["teams"]), default=0),
                                              s["goal"])
            found.append({"id": name, "players": [t["name"] for t in d["teams"]],
                          "how_far": how_far, "saved": entry.get("saved", 0)})
    return found


def continue_saved(name):
    """A saved game is the game again, where it was left."""
    global GAME
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first.")
    path = saved_path(name)
    entry = read_json(path, None)
    if not entry or "game" not in entry:
        raise Oops("No such saved game.")
    store_result()  # a finished game on the screen goes on the leaderboard first
    game = open_game(entry["game"])
    game.d["phones_tied"] = {}  # the phones choose their names again
    lobby_to_game(game)
    GAME = game
    os.remove(path)
    log("continued", ", ".join(t["name"] for t in game.d["teams"]))


def delete_saved(name):
    path = saved_path(name)
    if os.path.exists(path):
        forget_songs((read_json(path, None) or {}).get("game") or {})
        os.remove(path)
