#!/usr/bin/env python3
"""Like plant_bugs.py, for the two pages: these bugs must be noticed by the page tests."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = os.path.join(ROOT, "songster.py")
BUGS = [  # what goes wrong, the right text, the planted text
    ("no compact layout for laptops", "@media(max-height:900px)", "@media(max-height:1px)"),
    ("the history setting isn't sent", '["naming", "earn", "history",', '["naming", "earn",'),
    ("one press ends the game", "let timer = null;", "let timer = 1;"),
    ("missed songs aren't shown", "missedBox.hidden = !all.length", "missedBox.hidden = true"),
    ("no reload after an update", "location.reload(); return", "return"),
    ("the phone can guess for others", "g.disabled = !(guess ? mine :", "g.disabled = !(guess ? true :"),
    ("typed text is lost when time runs out", "if (n === 0 && typing()", "if (n === -1 && typing()"),
    ("the build number is missing in a game", '$("build2").textContent = "Build " + S.build;\n  if (G)', "if (G)"),
    ("steals of others aren't shown", 'G.teams[s.team].name + " steals"', '"taken"'),
    ("the phone forgets its player", "localStorage.songsterWho = JSON.stringify(w)", "0"),
    ("the children's game isn't sent", 'kids: special() === "kids", ', ""),
    ("the pause box doesn't open", '$("paused").hidden = !on', '$("paused").hidden = true'),
    ("tokens have no number", 'el("b", "", "Tokens: "', 'el("b", "", "" && "Tokens: "'),
    ("half tokens aren't shown", 't.half ? (t.tokens || "") + "½" : t.tokens', "t.tokens"),
    ("neighbouring eras stay where they were", "step * part", "0"),
    ("the last game's settings aren't filled in", "if (last.game) {", "if (false) {"),
    ("points: the answer goes to the first player", 'act("place", {team: i, gap: n})', 'act("place", {team: 0, gap: n})'),
    ("points: names are sent for nobody", "return who == null ? t : {team: who, ...t}", "return t"),
    ("points: my place is forgotten when the page reloads", "if (old.id === id) places = old.places", ""),
    ("the fact lies on the buttons", 'replaceChildren(box, open ? "" : factBox())', 'replaceChildren(box); box.append(open ? "" : factBox())'),
    ("extra songs aren't explained", "if (G.tied && G.tied.length)", "if (false)"),
    ("film music asks for an artist", 'G.settings.film ? ["Composer", "Film"]', 'false ? ["Composer", "Film"]'),
    ("the preview is never fetched", "previewTimer = setTimeout(showMix, 200)", ""),
]


def main():
    with open(GAME, encoding="utf-8") as f:
        good = f.read()
    missed = 0
    try:
        for name, right, wrong in BUGS:
            if right not in good:
                print("OUTDATED  %s: its text is no longer in the page" % name)
                missed += 1
                continue
            with open(GAME, "w", encoding="utf-8") as f:
                f.write(good.replace(right, wrong))
            failed = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "run.py"), "pages",
                                     "--quiet"], capture_output=True).returncode
            missed += not failed
            print("%s %s" % ("noticed    " if failed else "NOT NOTICED", name), flush=True)
    finally:
        with open(GAME, "w", encoding="utf-8") as f:
            f.write(good)
    print("%d of %d noticed" % (len(BUGS) - missed, len(BUGS)))


if __name__ == "__main__":
    main()
