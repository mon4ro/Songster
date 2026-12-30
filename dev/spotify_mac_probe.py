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

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/
REPORT = os.path.join(HERE, "dev", "spotify_mac_probe.txt")
KNOWN = "spotify:track:4PTG3Z6ehGkBFwjybzWkR8"  # Rick Astley - Never Gonna Give You Up
SONGS = [("Rick Astley", "Never Gonna Give You Up"), ("a-ha", "Take On Me"),
         ("Käärijä", "Cha Cha Cha")]
LINES = []

# macOS's accessibility functions, called directly: thousands of elements in well under a
# second (System Events asks about one element at a time, which takes minutes). Chrome-based
# apps like Spotify show their page only after being asked (AXManualAccessibility).
import ctypes
import ctypes.util

AX = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
CF = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
P = ctypes.c_void_p
for f, res, args in ((AX.AXUIElementCreateApplication, P, [ctypes.c_int]),
                     (AX.AXUIElementCopyAttributeValue, ctypes.c_int, [P, P, ctypes.POINTER(P)]),
                     (AX.AXUIElementSetAttributeValue, ctypes.c_int, [P, P, P]),
                     (AX.AXIsProcessTrusted, ctypes.c_bool, []),
                     (CF.CFStringCreateWithCString, P, [P, ctypes.c_char_p, ctypes.c_uint32]),
                     (CF.CFStringGetCString, ctypes.c_bool, [P, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]),
                     (CF.CFGetTypeID, ctypes.c_ulong, [P]), (CF.CFStringGetTypeID, ctypes.c_ulong, []),
                     (CF.CFArrayGetTypeID, ctypes.c_ulong, []), (CF.CFURLGetTypeID, ctypes.c_ulong, []),
                     (CF.CFArrayGetCount, ctypes.c_long, [P]), (CF.CFArrayGetValueAtIndex, P, [P, ctypes.c_long]),
                     (CF.CFURLGetString, P, [P]), (CF.CFRelease, None, [P])):
    f.restype, f.argtypes = res, args
UTF8 = 0x08000100
NAMES = {}


def cfstr(text):
    if text not in NAMES:
        NAMES[text] = CF.CFStringCreateWithCString(None, text.encode(), UTF8)
    return NAMES[text]


def text_of(ref):
    if not ref:
        return ""
    kind = CF.CFGetTypeID(ref)
    if kind == CF.CFURLGetTypeID():
        ref = CF.CFURLGetString(ref)
        kind = CF.CFStringGetTypeID()
    if kind != CF.CFStringGetTypeID():
        return ""
    buf = ctypes.create_string_buffer(2048)
    return buf.value.decode("utf-8", "replace") if CF.CFStringGetCString(ref, buf, 2048, UTF8) else ""


def attribute(element, name):
    value = P()
    if AX.AXUIElementCopyAttributeValue(element, cfstr(name), ctypes.byref(value)) != 0:
        return None
    return value.value


def spotify_pid():
    done = subprocess.run(["pgrep", "-x", "Spotify"], capture_output=True, text=True)
    return int(done.stdout.split()[0]) if done.stdout.split() else None


def read(ask, limit=6000, seconds=6.0):
    """({ms, items: [depth, role, name, url]}, problem). In a Python of its own, so that a
    crash or a hang there becomes a line in the report instead of the end of the probe."""
    cmd = [sys.executable, os.path.abspath(__file__), "--read", "ask" if ask else "", str(limit),
           str(seconds)]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=seconds + 25)
    except subprocess.TimeoutExpired:
        return None, "reading the window didn't finish in %d s" % (seconds + 25)
    if done.returncode != 0:
        return None, "reading the window stopped (exit %s): %s" % (done.returncode, done.stderr[-400:])
    try:
        data = json.loads(done.stdout)
    except ValueError:
        return None, done.stdout[-300:]
    return (data, "") if "items" in data else (None, data.get("problem", "?"))


def read_here(ask, limit, seconds):
    """The reading itself."""
    pid = spotify_pid()
    if not pid:
        return {"problem": "Spotify isn't running"}
    if not AX.AXIsProcessTrusted():
        return {"problem": "this Terminal may not read other apps' windows (Accessibility)"}
    app = AX.AXUIElementCreateApplication(pid)
    if ask:
        for name in ("AXManualAccessibility", "AXEnhancedUserInterface"):
            true = ctypes.c_void_p.in_dll(CF, "kCFBooleanTrue")
            AX.AXUIElementSetAttributeValue(app, cfstr(name), true)
        time.sleep(1.5)  # the page is built for the reader
    began, out, stack = time.time(), [], []
    windows = attribute(app, "AXWindows")
    if windows and CF.CFGetTypeID(windows) == CF.CFArrayGetTypeID():
        stack = [(CF.CFArrayGetValueAtIndex(windows, i), 0) for i in range(CF.CFArrayGetCount(windows))][::-1]
    while stack and len(out) < limit and time.time() - began < seconds:
        element, depth = stack.pop()
        role = text_of(attribute(element, "AXRole"))
        name = (text_of(attribute(element, "AXDescription")) or text_of(attribute(element, "AXTitle"))
                or text_of(attribute(element, "AXValue")))
        out.append([depth, role, name[:120], text_of(attribute(element, "AXURL"))[:160]])
        kids = attribute(element, "AXChildren")
        if kids and CF.CFGetTypeID(kids) == CF.CFArrayGetTypeID() and depth < 60:
            stack.extend((CF.CFArrayGetValueAtIndex(kids, i), depth + 1)
                         for i in range(CF.CFArrayGetCount(kids) - 1, -1, -1))
    return {"ms": int((time.time() - began) * 1000), "items": out, "cut": bool(stack)}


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
        print("  reading the window%s..." % (" after asking" if ask else ""), flush=True)
        data, problem = read(ask)
        if not data:
            say("  %s asking: couldn't read: %s" % ("after" if ask else "before", problem))
            continue
        roles = {}
        for _, role, *_ in data["items"]:
            roles[role] = roles.get(role, 0) + 1
        say("  %s asking: %d elements in %d ms%s; roles: %s" % (
            "after" if ask else "before", len(data["items"]), data["ms"],
            " (stopped early)" if data["cut"] else "",
            ", ".join("%s %d" % kv for kv in sorted(roles.items(), key=lambda kv: -kv[1])[:10])))

    say("\n4. Search, read the results, play the right one")
    for artist, song in SONGS:
        query = "%s %s" % (artist, song)
        say("%s - %s" % (artist, song))
        code, out = osa('open location "spotify:search:%s"' % urllib.parse.quote(query, safe=""))
        say("  open search: %s" % (code if code == 0 else out))
        time.sleep(4)
        print("  reading the results...", flush=True)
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


def ask_test():
    """Which way of asking makes Spotify show its page to a reader? About 20 seconds."""
    say("Spotify ask test, %s, macOS %s" % (time.strftime("%Y-%m-%d %H:%M"), platform.mac_ver()[0]))
    pid = spotify_pid()
    if not pid or not AX.AXIsProcessTrusted():
        say("Spotify isn't running, or this Terminal may not read other apps' windows.")
        finish(1)
    app = AX.AXUIElementCreateApplication(pid)

    def count(label):
        items = read_here(False, 6000, 6.0)["items"]
        links = sum(1 for i in items if "/track/" in i[3])
        say("  %-44s %5d elements, %d track links" % (label, len(items), links))

    windows = attribute(app, "AXWindows")
    n = CF.CFArrayGetCount(windows) if windows and CF.CFGetTypeID(windows) == CF.CFArrayGetTypeID() else 0
    titles = [text_of(attribute(CF.CFArrayGetValueAtIndex(windows, i), "AXTitle")) for i in range(n)]
    say("  windows: %d %r" % (n, titles))
    for name in ("AXManualAccessibility", "AXEnhancedUserInterface"):
        value = P()
        code = AX.AXUIElementCopyAttributeValue(app, cfstr(name), ctypes.byref(value))
        say("  %s now: code %d, value %r" % (name, code, value.value))
    count("before asking")
    true = ctypes.c_void_p.in_dll(CF, "kCFBooleanTrue")
    for name in ("AXManualAccessibility", "AXEnhancedUserInterface"):
        code = AX.AXUIElementSetAttributeValue(app, cfstr(name), true)
        time.sleep(2)
        count("after setting %s (code %d)" % (name, code))
    code, out = osa('''tell application "System Events" to tell process "Spotify"
  try
    set value of attribute "AXManualAccessibility" to true
  end try
  try
    set value of attribute "AXEnhancedUserInterface" to true
  end try
end tell''')
    time.sleep(2)
    count("after asking through System Events (%s)" % (code if code == 0 else out))
    code, out = osa('open location "spotify:search:%s"' % urllib.parse.quote("a-ha Take On Me", safe=""))
    time.sleep(4)
    count("after a search for a-ha Take On Me")
    finish(0)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--ask-test"]:
        ask_test()
    if sys.argv[1:2] == ["--read"]:  # one reading, for read() above
        print(json.dumps(read_here(sys.argv[2] == "ask", int(sys.argv[3]), float(sys.argv[4]))))
        sys.exit(0)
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
