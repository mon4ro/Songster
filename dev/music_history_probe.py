#!/usr/bin/env python3
"""Probe: can Songster turn Music's "Use Listening History" off and on?

Run it yourself in Terminal, with Music open and Songster closed (a process started
by Claude Code isn't allowed to click):

    python3 dev/music_history_probe.py            # only looks: opens Settings, reads, closes
    python3 dev/music_history_probe.py --change   # also turns it off and on, and reads it back

With --change the setting ends as it was at the start. Everything it sees goes into
dev/music_history_probe.txt, for Claude to read. Leave the mouse and keyboard alone
while it runs (about 20 seconds).

The window is read with macOS's accessibility functions called directly (as Songster
reads Spotify's window): System Events saw nothing inside Music's Settings window.
"""
import ctypes, ctypes.util, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(HERE, "music_history_probe.txt")
lines = []


def say(*parts):
    text = " ".join(str(p) for p in parts)
    print(text)
    lines.append(text)


def osa(code, timeout=30):
    try:
        r = subprocess.run(["osascript", "-e", code], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "timed out"
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr).strip()


class AX:
    def __init__(self):
        c = ctypes
        ax = c.cdll.LoadLibrary(c.util.find_library("ApplicationServices"))
        cf = c.cdll.LoadLibrary(c.util.find_library("CoreFoundation"))
        P = c.c_void_p
        for f, res, args in (
                (ax.AXUIElementCreateApplication, P, [c.c_int]),
                (ax.AXUIElementCopyAttributeValue, c.c_int, [P, P, c.POINTER(P)]),
                (ax.AXUIElementPerformAction, c.c_int, [P, P]),
                (ax.AXIsProcessTrusted, c.c_bool, []),
                (cf.CFStringCreateWithCString, P, [P, c.c_char_p, c.c_uint32]),
                (cf.CFStringGetCString, c.c_bool, [P, c.c_char_p, c.c_long, c.c_uint32]),
                (cf.CFGetTypeID, c.c_ulong, [P]), (cf.CFStringGetTypeID, c.c_ulong, []),
                (cf.CFArrayGetTypeID, c.c_ulong, []), (cf.CFNumberGetTypeID, c.c_ulong, []),
                (cf.CFBooleanGetTypeID, c.c_ulong, []), (cf.CFBooleanGetValue, c.c_bool, [P]),
                (cf.CFNumberGetValue, c.c_bool, [P, c.c_int, P]),
                (cf.CFArrayGetCount, c.c_long, [P]), (cf.CFArrayGetValueAtIndex, P, [P, c.c_long])):
            f.restype, f.argtypes = res, args
        self.ax, self.cf, self.names = ax, cf, {}

    def name(self, text):
        if text not in self.names:
            self.names[text] = self.cf.CFStringCreateWithCString(None, text.encode(), 0x08000100)
        return self.names[text]

    def get(self, element, attribute):
        value = ctypes.c_void_p()
        if self.ax.AXUIElementCopyAttributeValue(element, self.name(attribute), ctypes.byref(value)) != 0:
            return None
        return value.value

    def value(self, ref):
        """A string, a number or a true/false as text; "" for anything else."""
        cf = self.cf
        if not ref:
            return ""
        kind = cf.CFGetTypeID(ref)
        if kind == cf.CFStringGetTypeID():
            buf = ctypes.create_string_buffer(2048)
            return buf.value.decode("utf-8", "replace") if cf.CFStringGetCString(ref, buf, 2048, 0x08000100) else ""
        if kind == cf.CFNumberGetTypeID():
            n = ctypes.c_longlong()
            return str(n.value) if cf.CFNumberGetValue(ref, 4, ctypes.byref(n)) else ""
        if kind == cf.CFBooleanGetTypeID():
            return "1" if cf.CFBooleanGetValue(ref) else "0"
        return ""

    def kids(self, ref):
        cf = self.cf
        if not ref or cf.CFGetTypeID(ref) != cf.CFArrayGetTypeID():
            return []
        return [cf.CFArrayGetValueAtIndex(ref, i) for i in range(cf.CFArrayGetCount(ref))]

    def windows(self, pid):
        app = self.ax.AXUIElementCreateApplication(pid)
        return [(w, self.value(self.get(w, "AXTitle"))) for w in self.kids(self.get(app, "AXWindows"))]

    def walk(self, pid, only):
        """[(element, window title, role, subrole, title, description, identifier, value)] of
        the window titled only (Music's library window is far too big to read whole)."""
        out = []
        for w, wt in self.windows(pid):
            if wt != only:
                continue
            stack = [(w, 0)]
            while stack and len(out) < 5000:
                e, depth = stack.pop()
                g = lambda a: self.value(self.get(e, a))
                out.append((e, wt, g("AXRole"), g("AXSubrole"), g("AXTitle"), g("AXDescription"),
                            g("AXIdentifier"), g("AXValue")))
                if depth < 40:
                    stack.extend((k, depth + 1) for k in self.kids(self.get(e, "AXChildren"))[::-1])
        return out

    def press(self, element):
        return self.ax.AXUIElementPerformAction(element, self.name("AXPress"))


def music_pid():
    r = subprocess.run(["pgrep", "-x", "Music"], capture_output=True, text=True)
    return int(r.stdout.split()[0]) if r.stdout.split() else None


def shown(row):
    return "%s | %s | title=%r desc=%r id=%r value=%r" % (row[2], row[3], row[4], row[5], row[6], row[7])


def is_general(r):
    return r[2] in ("AXButton", "AXRadioButton", "AXTab") and (
        "general" in r[6].lower() or r[4].lower() in ("general", "yleiset") or r[5].lower() in ("general", "yleiset"))


def is_history(r):
    words = (r[4] + " " + r[5]).lower()
    return r[2] == "AXCheckBox" and ("listening" in r[6].lower() or "history" in r[6].lower()
                                     or "listening history" in words or "kuunteluhistoria" in words)


def is_ok(r):
    return r[2] == "AXButton" and (r[4] == "OK" or r[5] == "OK")


def settings_rows(ax, pid, window):
    return ax.walk(pid, window)


def titles(ax, pid):
    return [t for _, t in ax.windows(pid)]


def open_settings(ax, pid):
    """The Settings window's title and its rows, on the General tab."""
    osa('tell application "Music" to activate')
    time.sleep(1.0)
    before = set(titles(ax, pid))
    say("windows before:", sorted(before))
    osa('tell application "System Events" to keystroke "," using command down')
    window = None
    for _ in range(20):
        time.sleep(0.5)
        now = titles(ax, pid)
        new = [t for t in now if t not in before]
        if new or (now and now[0] in ("General", "Yleiset", "Playback", "Files", "Restrictions", "Advanced")):
            window = (new or now)[0]
            break
    if not window:
        return None, []
    rows = settings_rows(ax, pid, window)
    tab = next((r for r in rows if is_general(r)), None)
    if tab and not any(is_history(r) for r in rows):
        say("General tab:", shown(tab), "| press:", ax.press(tab[0]))
        time.sleep(1.0)
        now = titles(ax, pid)
        window = now[0] if now else window
        rows = settings_rows(ax, pid, window)
    return window, rows


def close_settings(ax, pid, rows):
    ok = next((r for r in rows if is_ok(r)), None)
    if ok:
        say("OK button:", shown(ok), "| press:", ax.press(ok[0]))
    else:
        say("No OK button: closing the window with Cmd + W")
        osa('tell application "System Events" to keystroke "w" using command down')
    time.sleep(1.0)


def main():
    change = "--change" in sys.argv[1:]
    say("Music listening history probe (direct reading),", time.strftime("%Y-%m-%d %H:%M"), "| change:", change)
    ok, v = osa('tell application "Music" to version')
    say("Music version:", v)
    ok, mac = osa("system version of (system info)")
    say("macOS:", mac)
    ok, front = osa('tell application "System Events" to name of first process whose frontmost is true')
    say("in front at the start:", front)
    ax = AX()
    say("accessibility allowed:", bool(ax.ax.AXIsProcessTrusted()))
    pid = music_pid()
    if not pid:
        say("Music isn't running: open it and try again.")
        return finish(front)

    say("\n1. Open Music's Settings, General tab")
    began = time.time()
    window, rows = open_settings(ax, pid)
    say("window:", window, "| elements:", len(rows), "| %.1f s" % (time.time() - began))
    for r in rows:
        if r[2] in ("AXCheckBox", "AXButton", "AXRadioButton", "AXTab", "AXToolbar", "AXTabGroup", "AXPopUpButton", "AXStaticText"):
            say("  ", shown(r))
    box = next((r for r in rows if is_history(r)), None)
    if not box:
        say("\nRESULT: the Use Listening History tick box was NOT found. Stop here.")
        close_settings(ax, pid, rows)
        return finish(front)
    say("\nfound the tick box:", shown(box))
    start = box[7]
    say("its value at the start:", start, "(1 = on, 0 = off)")

    if change:
        for step in ("2. Turn it", "3. Turn it back"):
            before = box[7]
            say("\n%s %s" % (step, "off" if before == "1" else "on"))
            say("  press:", ax.press(box[0]), "(0 = done)")
            time.sleep(0.5)
            rows = settings_rows(ax, pid, window)
            b = next((r for r in rows if is_history(r)), None)
            say("  value in the open window:", b and b[7])
            close_settings(ax, pid, rows)
            began = time.time()
            window, rows = open_settings(ax, pid)
            box = next((r for r in rows if is_history(r)), None)
            say("  read back after saving and opening again:", box and box[7],
                "-> changed" if box and box[7] != before else "-> NOT changed", "| %.1f s" % (time.time() - began))
            if not box:
                break
        say("\nRESULT: at the start %s, now %s %s" % (start, box and box[7],
            "(as it was)" if box and box[7] == start else "(NOT as it was: check it by hand!)"))
    else:
        say("\nRESULT: found and read. Run again with --change to try turning it off and on.")
    close_settings(ax, pid, rows)
    finish(front)


def finish(front):
    if front and front != "Music":
        osa('tell application "System Events" to set frontmost of process "%s" to true' % front.replace('"', ''))
        time.sleep(0.5)
    ok, now = osa('tell application "System Events" to name of first process whose frontmost is true')
    say("in front at the end:", now, "(was %s)" % front)
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\nWritten to", REPORT)


if __name__ == "__main__":
    main()
