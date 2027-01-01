
# ---------- the lobby: phones join before the game starts ----------
# A phone that scans the QR code before "Start game" chooses its name: one of the recent
# players, or someone new. The name appears in "Who's playing?" on the main screen, and when
# the game starts the phone is already tied to that player (see src/85_fair_play.py).

LANG = {"now": (read_json(LANG_FILE, {}) or {}).get("lang", "en")}  # the pages' language
LOBBY = {"phones": {}}  # phone id -> name, in the order they joined; only before a game
RECENT = 8              # how many recent players a phone is offered


def recent_players():
    """The players of the newest games, newest first, as the leaderboard names them;
    never a name hidden on the leaderboard."""
    found = []
    for game in reversed(RESULTS):
        for p in game.get("players", []):
            name = board_name(p["name"])
            if not hidden(name) and name.casefold() not in {f.casefold() for f in found}:
                found.append(name)
    return found[:RECENT]


def lobby_open():
    return GAME is None


def lobby_join(phone, name):
    if not lobby_open():
        raise Oops("The game has started: choose your name in the game.")
    if not phone:
        raise Oops("This phone couldn't be told apart from the others. Reload the page.")
    name = " ".join(str(name or "").split())[:18]
    if not name:
        raise Oops("Write your name first.")
    for other, taken in LOBBY["phones"].items():
        if other != phone and taken.casefold() == name.casefold():
            raise Oops("Another phone is %s already." % taken)
    LOBBY["phones"][phone] = name
    log("lobby", "a phone joined")


def lobby_leave(phone):
    LOBBY["phones"].pop(phone or "", None)


def lobby_remove(name):
    """The main screen takes a name away: its phone chooses again."""
    for phone in [p for p, n in LOBBY["phones"].items() if n.casefold() == str(name).casefold()]:
        del LOBBY["phones"][phone]


def lobby_to_game(game):
    """At "Start game": the phones that joined are tied to their players."""
    names = {t["name"].casefold(): t["name"] for t in game.d["teams"]}
    for phone, name in LOBBY["phones"].items():
        if name.casefold() in names:
            tied(game)[phone] = names[name.casefold()]
    LOBBY["phones"].clear()


def game_to_lobby(game):
    """When a game ends, its phones stay in as their players for the next one."""
    if game:
        for phone, name in tied(game).items():
            LOBBY["phones"][phone] = name


def lobby_for_phone(phone):
    taken = [n for p, n in LOBBY["phones"].items() if p != phone]
    return {"me": LOBBY["phones"].get(phone or ""), "taken": taken,
            "recent": [n for n in recent_players()
                       if n.casefold() not in {t.casefold() for t in taken}]}


def lobby_for_screen():
    return {"joined": list(LOBBY["phones"].values())}
