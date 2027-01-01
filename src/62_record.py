# ---------- a record of every action, so that a game can be played again exactly ----------
# data/game_records/ has a file for each game: first the game as it began, then a line for
# every action that changed it: when, what, its fields, whose phone, the song that was drawn
# and how the game stood after it. dev/replay_record.py plays a record again with the real
# rules and says where it goes differently. The report takes the newest ones in, with the
# players' names replaced. Never in it: the phones' ids and the key.

RECORDS, RECORDS_KEPT = os.path.join(DATA, "game_records"), 10
RECORD = {"file": None}  # the record of the game being played
RECORD_FIELDS = {"gap": None, "team": 80, "artist": 80, "title": 80, "half": None, "reason": 40}
NOT_RECORDED = ("picker", "queued", "phones_tied")  # who heard what, what comes next, phone ids


def stands(d):
    """How the game stands, short enough to read and to compare with a replay."""
    return {"round": d["round"], "phase": d["phase"], "turn": d["turn"], "song": d["song"]["id"],
            "gap": d.get("gap"), "bonus": d.get("bonus"), "places": list(d["places"]),
            "teams": [[len(t["cards"]), t["tokens"], t.get("half", 0), t["points"]]
                      for t in d["teams"]]}


def record_begins(game, what="new"):
    """A new game gets a new file. "open": a saved game goes on in its own file, after a
    restart; the whole game is written again, because a restart may change it."""
    RECORD["file"] = os.path.join(RECORDS, "game-%d.jsonl" % int(game.d.get("began") or 0))
    try:
        os.makedirs(RECORDS, exist_ok=True)
        if what != "open":
            with open(RECORD["file"], "w", encoding="utf-8"):
                pass
            kept = sorted((n for n in os.listdir(RECORDS) if n.startswith("game-")),
                          key=lambda n: os.path.getmtime(os.path.join(RECORDS, n)))
            for old in kept[:-RECORDS_KEPT]:
                os.remove(os.path.join(RECORDS, old))
    except OSError:
        pass  # the game matters more than its record
    write_record({"do": what, "version": version_text(),
                  "game": {k: v for k, v in game.d.items() if k not in NOT_RECORDED}})


def record(what, game=None, fields=None, by=None, **more):
    """One line: this changed the game. by: "screen", "phone" or the number of its player."""
    line = {"do": what}
    if by is not None:
        line["by"] = by
    if isinstance(fields, dict):
        line["with"] = {k: v.strip()[:RECORD_FIELDS[k] or 80] if isinstance(v, str) else v
                        for k, v in fields.items()
                        if k in RECORD_FIELDS and isinstance(v, (str, int, float, type(None)))}
    line.update(more)
    if game:
        if what in Game.NEW_SONG or what == "missing":
            line["song"] = game.d["song"]
        line.update(deadline=game.d.get("deadline"), after=stands(game.d))
    write_record(line)


def write_record(line):
    if not RECORD["file"]:
        return
    try:
        with open(RECORD["file"], "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(dict({"t": time.time()}, **line), ensure_ascii=False) + "\n")
    except (OSError, TypeError, ValueError):
        pass


def record_action(action, r, game, phone):
    """What do() in the server carried out. phone: its id, or None on the main screen."""
    if action in ("new", "rematch"):
        record_begins(game, action)
    elif action == "continue_game":  # saved for later: it goes on in its own file
        record_begins(game, "open")
    elif action in ("quit", "save_game", "discard_game"):
        record({"save_game": "saved", "discard_game": "thrown away"}.get(action, action))
        RECORD["file"] = None
    elif game and action in game.ACTIONS | {"join", "free_phone"}:
        player = None if phone is None else phone_player(game, phone)
        more = {"music": bool((game.d.get("paused") or {}).get("music"))} if action == "freeze" else {}
        record(action, game, r, "screen" if phone is None else "phone" if player is None else player,
               **more)


