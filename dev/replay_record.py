#!/usr/bin/env python3
"""
Plays a game again from its record, with the real rules, and says where it goes differently.

Run:   python dev/replay_record.py data/game_records/game-1798800000.jsonl

Records come from data/game_records/ or from a player's report (see src/62_record.py). Use the
Songster version that the record names. Nothing plays, and no file of this Songster changes: it
runs in a folder of its own.
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/


def read_record(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def replay(g, lines):
    """(the game after the last line, [what went differently]). g: a songster.py loaded for
    this only, because its clock, its songs and its player are replaced."""
    now, song = {"t": 0.0}, {"next": None}
    g.time = types.SimpleNamespace(time=lambda: now["t"], sleep=lambda s: None,
                                   strftime=time.strftime, localtime=time.localtime)
    g.PLAYER = types.SimpleNamespace(state="idle", loaded=None, order=lambda *a: None)
    g.write_json = g.log = lambda *a: None

    def draw(self):
        if not song["next"]:
            raise g.Oops("the record has no song here")
        drawn, song["next"] = song["next"], None
        return copy.deepcopy(drawn)
    g.Game.draw = draw

    game, different = None, []
    for number, line in enumerate(lines, 1):
        do, r = line["do"], line.get("with") or {}
        now["t"], song["next"] = line["t"], line.get("song")
        if "game" in line:  # new, rematch, or opened again after a restart
            game = g.open_game(copy.deepcopy(line["game"]))
            continue
        if do in ("quit", "saved", "thrown away", "join", "free_phone") or game is None:
            continue
        trial = g.open_game(copy.deepcopy(game.d))
        d = trial.d
        g.PLAYER.state = "playing" if line.get("music") else "idle"
        g.PLAYER.loaded = d["song"]["id"] if line.get("deadline") else None
        try:
            if do == "heard":
                d["song"].update(wait=line["wait"], also_artists=list(line["also"]))
                d["seconds"] = line["seconds"]
                if not d.get("paused") and d["phase"] == "guess" and d["deadline"] is None:
                    trial.start_clock(line["seconds"])
            elif do == "time up":
                if d["phase"] == "guess":
                    trial.lock({}, time_up=True)
                else:
                    trial.reveal({})
            elif do == "missing":  # another song for the same turn
                trial.next_song()
                trial.d.update(round=d["round"] - 1, paused=game.d.get("paused"))
            elif do in trial.ACTIONS:
                getattr(trial, do)(dict(r))
            else:
                different.append("line %d: unknown action %r" % (number, do))
                continue
        except (g.Oops, ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            different.append("line %d: %s was refused: %r" % (number, do, e))
            continue
        game = trial
        if game.d.get("deadline") and line.get("deadline"):
            game.d["deadline"] = line["deadline"]  # to the millisecond as it was
        after = json.loads(json.dumps(g.stands(game.d)))
        for k, was in line["after"].items():
            if after.get(k) != was:
                different.append("line %d: after %s, %s is %r, it was %r" % (
                    number, do, k, after.get(k), was))
    return game, different


def load_game():
    """This Songster's rules and songs, in a folder of their own."""
    folder = tempfile.mkdtemp(prefix="songster")
    try:
        shutil.copy(os.path.join(HERE, "songster.py"), folder)
        shutil.copytree(os.path.join(HERE, "songs"), os.path.join(folder, "songs"))
        g = types.ModuleType("songster")
        g.__file__ = os.path.join(folder, "songster.py")
        with open(g.__file__, encoding="utf-8") as f:
            exec(compile(f.read(), g.__file__, "exec"), g.__dict__)
        return g
    finally:
        shutil.rmtree(folder, True)


def main(args):
    if len(args) != 1:
        raise SystemExit(__doc__)
    lines = read_record(args[0])
    g = load_game()
    made = next((x["version"] for x in lines if "version" in x), "?")
    print("%d lines, recorded with Songster %s, played again with %s" % (len(lines), made, g.version_text()))
    game, different = replay(g, lines)
    if game:
        print("It ends at: %s" % json.dumps(g.stands(game.d), ensure_ascii=False))
    print("\n".join(different[:20]) or "The same game, all the way.")
    return bool(different)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
