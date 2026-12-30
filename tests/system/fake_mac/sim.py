"""The Music app of the stand-in Mac: one small file that all processes share."""
import json
import os
import time

FILE = os.environ["SIM_FILE"]


def get():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"now": "", "playing": False, "at": 0.0, "since": 0.0, "log": []}


def position(s):
    return s["at"] + (time.time() - s["since"] if s["playing"] else 0)


def do(what, value=None):
    s = get()
    if what == "play":
        s.update(now=value, playing=True, at=0.0, since=time.time())
    elif what == "pause":
        s.update(at=position(s), playing=False)
    elif what == "resume":
        s.update(playing=True, since=time.time())
    elif what == "seek":
        s.update(at=value, since=time.time())
    s["log"].append([what, value])
    own = "%s.%d" % (FILE, os.getpid())
    with open(own, "w", encoding="utf-8") as f:
        json.dump(s, f)
    os.replace(own, FILE)
