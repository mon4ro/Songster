"""Puts the parts in src/ together into songster.py, the one file that is installed."""
import datetime
import glob
import os
import re
import zoneinfo

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/


def read(*path):
    with open(os.path.join(HERE, *path), encoding="utf-8") as f:
        return f.read()


def build():
    code = "".join(read(p) for p in sorted(glob.glob(os.path.join(HERE, "src", "*.py"))))
    songs = read("src", "built_in_songs.txt").strip()
    pages = {}
    for name in ("tv", "phone"):
        page = read("src", name + ".html").strip()
        for mark, part in (("/*@@SHARED_CSS@@*/", "shared.css"), ("/*@@SHARED@@*/", "shared.js"),
                           ("<!--@@SHARED_NAME@@-->", "shared_name.html"),
                           ("<!--@@SHARED_BOXES@@-->", "shared_boxes.html")):
            assert page.count(mark) == 1, (name, mark)
            text = read("src", part).strip()
            if part == "shared.js":  # the Finnish texts come with the shared code
                text += "\n" + read("src", "shared_fi.js").strip()
            page = page.replace(mark, text)
        pages[name] = page
    assert '"""' not in "".join(pages.values())
    try:
        zone = zoneinfo.ZoneInfo("Europe/Helsinki")
    except zoneinfo.ZoneInfoNotFoundError:  # Windows has no time zones without tzdata
        zone = None
    stamp = datetime.datetime.now(zone).strftime("%Y%m%d-%H%M%S")
    release = read("tools", "VERSION").strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+", release), "VERSION must be like 1.2.3"
    for mark, text in (("@@BUILD@@", stamp), ("@@RELEASE@@", release), ("@@SONGS@@", songs),
                       ("@@PAGE@@", pages["tv"]),
                       ("@@PHONE@@", pages["phone"])):
        assert code.count(mark) == 1, mark
        code = code.replace(mark, text)
    with open(os.path.join(HERE, "songster.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(code)


if __name__ == "__main__":
    build()
