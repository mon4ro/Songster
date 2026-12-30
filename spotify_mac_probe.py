#!/usr/bin/env python3
"""
Spotify probe for a Mac: can Songster find and play a song in the Spotify app, the way a
person would, and know what plays?

Run in Terminal, with Spotify open and signed in, Songster closed:
    python3 spotify_mac_probe.py --allow-playing

It plays a few seconds of three well-known songs and looks at Spotify's search results.
Leave the mouse and keyboard alone for about two minutes. macOS may ask whether Terminal
may control Spotify: choose OK. Everything it sees goes into spotify_mac_probe.txt next to
this script: send that file back. It changes nothing in Spotify: no playlists, no likes.
"""
import json
import os
import platform
import re
import subprocess
import sys
import time
import traceback
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(HERE, "spotify_mac_probe.txt")
KNOWN = "spotify:track:4PTG3Z6ehGkBFwjybzWkR8"  # Rick Astley - Never Gonna Give You Up
SONGS = [("Rick Astley", "Never Gonna Give You Up"), ("a-ha", "Take On Me"),
         ("Käärijä", "Cha Cha Cha")]
LINES = []

# Reads the accessibility tree of Spotify's window: role, name, link address. Chrome-based
# apps show their page only after being asked for it (AXManualAccessibility).
READ = r"""
function run(argv) {
  const se = Application("System Events"), limit = parseInt(argv[0]);
  const p = se.processes.byName("Spotify");
  if (argv[1] === "ask") {
    for (const a of ["AXManualAccessibility", "AXEnhancedUserInterface"]) {
      try { p.attributes.byName(a).value = true } catch (e) {}
    }
  }
  const out = [], start = Date.now();
  function walk(e, depth) {
    if (out.length >= limit || depth > 40) return;
    let role = "", name = "", url = "";
    try { role = e.role() } catch (x) {}
    try { name = e.description() || "" } catch (x) {}
    if (!name) try { name = e.title() || "" } catch (x) {}
    if (!name) try { name = String(e.value() || "") } catch (x) {}
    try { url = String(e.attributes.byName("AXURL").value() || "") } catch (x) {}
    out.push([depth, role, name.slice(0, 120), url.slice(0, 160)]);
    let kids = [];
    try { kids = e.uiElements() } catch (x) {}
    for (const k of kids) walk(k, depth + 1);
  }
  try { walk(p.windows[0], 0) } catch (x) { out.push([0, "error", String(x), ""]) }
  return JSON.stringify({ms: Date.now() - start, items: out});
}
"""


def say(text=""):
    print(text, flush=True)
    LINES.append(str(text))


def finish(code=0):
    home = os.path.expanduser("~")
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES).replace(home, "~") + "\n")
    print("\nSaved in %s - send that file back." % REPORT)
    sys.exit(code)


def osa(code, *args, js=False, timeout=60):
    cmd = ["osascript"] + (["-l", "JavaScript"] if js else []) + ["-e", code] + list(args)
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "(no answer in %d s)" % timeout
    return done.returncode, (done.stdout.strip() or done.stderr.strip())


def tell(words, timeout=20):
    return osa('tell application "Spotify" to ' + words, timeout=timeout)


def now():
    """What Spotify says plays: (name, artist, id, state, position)."""
    code, out = tell('get {name, artist, id} of current track & {player state as text, player position}')
    return out if code == 0 else "(%s)" % out


def read(ask, limit=4000):
    code, out = osa(READ, str(limit), "ask" if ask else "", js=True, timeout=120)
    if code != 0:
        return None, out
    try:
        return json.loads(out), ""
    except ValueError:
        return None, out[:300]


def track_rows(items):
    """[(button name, link name, track id)]: a Play button followed by a link to a track."""
    rows, button = [], None
    for depth, role, name, url in items:
        if role == "AXButton" and name:
            button = name
        elif role == "AXLink" and "/track/" in url:
            tid = url.split("/track/")[1].split("?")[0]
            rows.append((button or "", name, tid))
            button = None
    return rows


def main():
    if "--allow-playing" not in sys.argv[1:]:
        sys.exit("This probe plays songs in Spotify and reads its window. If that is fine, run:\n"
                 "  python3 spotify_mac_probe.py --allow-playing")
    say("Spotify probe for a Mac, %s" % time.strftime("%Y-%m-%d %H:%M"))
    say("macOS %s, Python %s" % (platform.mac_ver()[0], platform.python_version()))
    if not os.path.isdir("/Applications/Spotify.app") and not os.path.isdir(
            os.path.expanduser("~/Applications/Spotify.app")):
        say("Spotify.app isn't in Applications. Install it from spotify.com and sign in.")
        finish(1)

    say("\n1. Spotify answers")
    for words in ("get version", "get player state as text", "get sound volume"):
        say("  %-28s %s" % (words, tell(words)))
    say("  current track: %s" % now())

    say("\n2. Play a known track by its id")
    say("  play track: %s" % (tell('play track "%s"' % KNOWN),))
    time.sleep(3)
    a = now()
    time.sleep(2)
    b = now()
    say("  after 3 s: %s" % a)
    say("  after 5 s: %s" % b)
    say("  pause: %s" % (tell("pause"),))
    say("  set position 60: %s" % (tell("set player position to 60"),))
    say("  now: %s" % now())

    say("\n3. Spotify's window, read with macOS accessibility")
    for ask in (False, True):
        data, problem = read(ask)
        if not data:
            say("  %s asking: couldn't read: %s" % ("after" if ask else "before", problem))
            continue
        roles = {}
        for _, role, *_ in data["items"]:
            roles[role] = roles.get(role, 0) + 1
        say("  %s asking: %d elements in %d ms; roles: %s" % (
            "after" if ask else "before", len(data["items"]), data["ms"],
            ", ".join("%s %d" % kv for kv in sorted(roles.items(), key=lambda kv: -kv[1])[:10])))

    say("\n4. Search, read the results, play the right one")
    for artist, song in SONGS:
        query = "%s %s" % (artist, song)
        say("%s - %s" % (artist, song))
        code, out = osa('open location "spotify:search:%s"' % urllib.parse.quote(query, safe=""))
        say("  open search: %s" % (code if code == 0 else out))
        time.sleep(4)
        data, problem = read(True)
        if not data:
            say("  couldn't read the window: %s" % problem)
            continue
        rows = track_rows(data["items"])
        say("  %d elements in %d ms, %d track rows" % (len(data["items"]), data["ms"], len(rows)))
        for row in rows[:6]:
            say("    button %r | link %r | id %s" % row)
        links = [i for i in data["items"] if "/track/" in i[3]][:3]
        if not rows:
            say("    sample of the tree: %s" % json.dumps(data["items"][:60], ensure_ascii=False)[:3000])
        elif links:
            say("    track links: %s" % json.dumps(links, ensure_ascii=False)[:600])
        match = next((r for r in rows if song.casefold() in r[1].casefold()), None)
        if match:
            say("  play track spotify:track:%s: %s" % (match[2], tell('play track "spotify:track:%s"' % match[2])))
            time.sleep(4)
            say("  now: %s" % now())
        else:
            say("  no row named like the song")
    say("  pause: %s" % (tell("pause"),))
    finish(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        say("Stopped with Ctrl + C.")
        finish(1)
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - everything goes in the report
        say(traceback.format_exc())
        finish(1)
