"""Stands in for the click package: every song is found in the second row."""
import os
import re
import sys
import time

sys.path.insert(0, os.environ["SIM_CODE"])
import sim

assert os.environ["APPLEMUSIC_LEVEL"] == "music" and os.environ["APPLEMUSIC_ALLOW_UI"] == "1"
_SCROLL_AREA = "scroll area 2"
page = {"title": "", "artist": "", "hover": None}


def ui_search_catalog(query):
    time.sleep(0.2)
    game = sys.modules.get("songster") or sys.modules["__main__"]
    for s in game.SONGS.values():
        if game.Clicker.typeable(s["artist"] + " " + game.plain_title(s["title"])) == query:
            page.update(title=s["title"], artist=s["artist"], hover=None)
            sim.do("search", query)
            return True, _parse_top_results(""), ""
    raise AssertionError("unexpected search: " + query)


def _wait_for_top_results(timeout=5.0):
    return True, "raw"


def _parse_top_results(raw):
    return [{"name": page["title"], "type": "Album\u2004·\u2004" + page["artist"], "artist": "", "index": 1},
            {"name": page["title"], "type": "Song\u2004·\u2004" + page["artist"], "artist": "", "index": 2}]


def _ensure_music_frontmost():
    return True


def _hover_with_nudge(x, y):
    page["hover"] = y
    return True


def _jxa_mouse_click(x, y):
    assert (x, y) == (100, 200)
    sim.do("play", page["title"])
    return True


_jxa_mouse_double_click = _jxa_mouse_click


def run_applescript(code):
    if "whose frontmost is true" in code:
        return True, "Google Chrome\n"
    if "set frontmost" in code:
        sim.do("front", code.split('"')[-2])
        return True, ""
    if "set visible of process" in code:
        sim.do("hide")
        return True, ""
    row = int(re.search(r"if idx is (\d+) then", code)[1])
    if "checkbox 1 of e" in code:
        return True, "100|%d|%s" % (row * 100, page["title"]) if page["hover"] else "NOT_FOUND"
    return True, "300|%d|%s" % (row * 100, page["title"])
