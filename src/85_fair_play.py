
# ---------- fair play: each phone plays for one player ----------
# Every phone has the same key from the QR code, so a request alone doesn't say who sent it.
# Each phone makes a random id once and sends it as X-Phone; "join" ties it to a player. In a
# game where each player has their own phone (settings "phones" = "own", the default), the
# server lets a phone do only what its own player may. The main screen may do everything.
# Developer mode (start with --dev) lets phones do everything, as before.

DEV = {"on": False}

# Who may do each game action from a phone. Every action of Game.ACTIONS and
# PointsGame.ACTIONS is here (a test checks it):
#   "turn"   only the player whose turn it is
#   "self"   only for oneself (the action's "team")
#   "any"    anybody: it gives nobody anything
#   "screen" only the main screen
PHONE_RULES = {
    "classic": {"place": "turn or self", "name": "turn or self", "lock": "turn", "skip": "turn",
                "buy": "turn", "swap": "turn", "unsteal": "self", "no_steal": "self",
                "bonus": "screen", "award": "screen", "freeze": "any", "unfreeze": "any", "reveal": "any",
                "next": "any", "go_on": "any", "bad": "any"},
    "points": {"place": "self", "name": "self", "lock": "self", "unlock": "self",
               "swap": "any", "freeze": "any", "unfreeze": "any", "reveal": "any",
               "next": "any", "bad": "any"},
}


def tied(game):
    return game.d.setdefault("phones_tied", {})  # phone id -> player name; in Game.SECRET


def phone_player(game, phone):
    """The index of the player this phone is tied to, or None."""
    name = tied(game).get(phone or "")
    names = [t["name"] for t in game.d["teams"]]
    return names.index(name) if name in names else None


def locked_phones(game):
    return not DEV["on"] and game.d["settings"].get("phones", "own") == "own"


def may_change_player(game):
    """A wrong tap can be put right until the first song of the game is over."""
    return game.d.get("round", 1) <= 1 and game.d["phase"] in ("guess", "steal")


def join(game, phone, r):
    """A phone says which player holds it."""
    if not locked_phones(game):
        return
    if not phone:
        raise Oops("This phone couldn't be told apart from the others. Reload the page.")
    names = [t["name"] for t in game.d["teams"]]
    name = str(r.get("team") or "")
    if name not in names:
        raise Oops("No such player.")
    ties = tied(game)
    mine = ties.get(phone)
    if mine == name:
        return
    if mine in names and not may_change_player(game):
        raise Oops("This phone plays as %s in this game." % mine)
    if name in ties.values():
        raise Oops("Another phone plays as %s already." % name)
    ties[phone] = name


def check_phone(game, phone, action, r):
    """Refuses what this phone's player may not do. Only for requests from phones."""
    rules = PHONE_RULES["points" if isinstance(game, PointsGame) else "classic"]
    rule = rules.get(action)
    if rule == "screen" and not DEV["on"]:
        raise Oops("That is done on the main screen.")
    if not locked_phones(game) or rule in (None, "any", "screen"):
        return
    me = phone_player(game, phone)
    if me is None:
        raise Oops("Choose your name on this phone first.")
    who = r.get("team")
    for part in rule.split(" or "):
        if part == "turn" and who is None and me == game.d["turn"]:
            return
        if part == "turn" and who is not None and int(who) == me == game.d["turn"]:
            return
        if part == "self" and who is not None and int(who) == me:
            return
    raise Oops("That is for %s's phone." % (
        game.d["teams"][game.d["turn"]]["name"]
        if "turn" in rule and who is None and game.d.get("turn") is not None
        else "another player"))


def free_player(game, name):
    """The main screen frees a player whose phone is lost (its browser forgot its id, or the
    battery ran out): another phone can then join as them."""
    ties = tied(game)
    if name not in ties.values():
        raise Oops("%s has no phone to free." % name)
    for phone in [p for p, n in ties.items() if n == name]:
        del ties[phone]
    log("phone freed", name)


def keep_ties(old, new):
    """A rematch or a new game with the same names keeps the phones as they were."""
    if old and new:
        names = {t["name"] for t in new.d["teams"]}
        tied(new).update({p: n for p, n in tied(old).items() if n in names})
