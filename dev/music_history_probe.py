#!/usr/bin/env python3
"""Probe: can Songster turn Music's "Use Listening History" off and on?

Run it yourself in Terminal, with Music open and Songster closed (a process started
by Claude Code isn't allowed to click):

    python3 dev/music_history_probe.py            # only looks: opens Settings, reads, closes
    python3 dev/music_history_probe.py --change   # also turns it off and on, and reads it back

With --change the setting ends as it was at the start. Everything it sees goes into
dev/music_history_probe.txt, for Claude to read. Leave the mouse and keyboard alone
while it runs (about 20 seconds).
"""
import os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(HERE, "music_history_probe.txt")
lines = []


def say(*parts):
    text = " ".join(str(p) for p in parts)
    print(text)
    lines.append(text)


def osa(code, timeout=30):
    """(ok, output) of an AppleScript."""
    try:
        r = subprocess.run(["osascript", "-e", code], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "timed out after %d s" % timeout
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr).strip()


SE = 'tell application "System Events" to tell process "Music"\n%s\nend tell'

LIST = SE % '''
set w to front window
set out to "window" & tab & (name of w as text) & linefeed
repeat with e in (entire contents of w)
  try
    set r to role of e
    if r is in {"AXCheckBox", "AXButton", "AXRadioButton", "AXToolbar", "AXTabGroup"} then
      set n to ""
      try
        set n to name of e as text
      end try
      set idt to ""
      try
        set idt to value of attribute "AXIdentifier" of e as text
      end try
      set v to ""
      try
        set v to value of e as text
      end try
      set out to out & r & tab & n & tab & idt & tab & v & linefeed
    end if
  end try
end repeat
return out'''


def elements():
    """[(role, name, identifier, value)] of the front Music window, and its name."""
    ok, out = osa(LIST, timeout=40)
    if not ok:
        return None, [], out
    rows = [l.split("\t") + [""] * 4 for l in out.splitlines()]
    window = rows[0][1] if rows and rows[0][0] == "window" else ""
    return window, [tuple(r[:4]) for r in rows[1:]], ""


def find(rows, role, words, ident_words=()):
    for r in rows:
        if r[0] != role:
            continue
        if any(w in r[2].lower() for w in ident_words) or any(w == r[1].lower() for w in words):
            return r
    return None


def click(role, r):
    """Click the element found: by its identifier when it has one, else by its name."""
    kind = {"AXCheckBox": "checkbox", "AXButton": "button", "AXRadioButton": "radio button"}[role]
    if r[2]:
        test = 'value of attribute "AXIdentifier" of e as text is "%s"' % r[2]
    else:
        test = 'name of e as text is "%s"' % r[1].replace('"', '\\"')
    return osa(SE % '''
repeat with e in (entire contents of front window)
  try
    if role of e is "%s" and (%s) then
      click e
      return "clicked %s"
    end if
  end try
end repeat
error "not found"''' % (role, test, kind))


def open_settings():
    osa('tell application "Music" to activate')
    time.sleep(1.0)
    osa('tell application "System Events" to keystroke "," using command down')
    for _ in range(20):
        time.sleep(0.5)
        window, rows, err = elements()
        if rows and any(r[0] == "AXToolbar" for r in rows):
            return window, rows
    return window, rows


def general_tab(rows):
    tab = find(rows, "AXButton", ("general", "yleiset")) or find(rows, "AXRadioButton", ("general", "yleiset"))
    if tab:
        say("General tab:", tab)
        ok, out = click(tab[0], tab)
        say("  click:", ok, out)
        time.sleep(1.0)
    else:
        say("No tab named General was found: see the list above.")
    return elements()


def history_box(rows):
    return find(rows, "AXCheckBox", ("use listening history", "käytä kuunteluhistoriaa"), ("listening", "history"))


def save_and_close(rows):
    ok_button = find(rows, "AXButton", ("ok",))
    if ok_button:
        say("OK button:", ok_button)
        say("  click:", *click("AXButton", ok_button))
    else:
        say("No OK button: closing the window with Cmd + W")
        osa('tell application "System Events" to keystroke "w" using command down')
    time.sleep(1.0)


def state():
    window, rows = open_settings()
    window, rows, err = general_tab(rows)
    box = history_box(rows)
    return window, rows, box


def main():
    change = "--change" in sys.argv[1:]
    say("Music listening history probe,", time.strftime("%Y-%m-%d %H:%M"), "| change:", change)
    ok, v = osa('tell application "Music" to version')
    say("Music version:", v if ok else "? " + v)
    ok, mac = osa("system version of (system info)")
    say("macOS:", mac)
    ok, front = osa('tell application "System Events" to name of first process whose frontmost is true')
    say("in front at the start:", front)

    say("\n1. Open Music's Settings, General tab")
    window, rows, box = state()
    say("window:", window)
    for r in rows:
        say("  ", "\t".join(r))
    if not box:
        say("\nRESULT: the Use Listening History tick box was NOT found. Stop here.")
        save_and_close(rows)
        return finish(front)
    say("\nfound the tick box:", box)
    start = box[3]
    say("its value at the start:", start, "(1 = on, 0 = off)")

    if change:
        for step, want in (("2. Turn it", None), ("3. Turn it back", None)):
            say("\n%s %s" % (step, "off" if box[3] == "1" else "on"))
            before = box[3]
            say("  click:", *click("AXCheckBox", box))
            time.sleep(0.5)
            _, rows_now, _ = elements()
            b = history_box(rows_now)
            say("  value in the open window:", b and b[3])
            save_and_close(rows_now)
            window, rows, box = state()
            say("  read back after saving and opening again:", box and box[3],
                "-> changed" if box and box[3] != before else "-> NOT changed")
            if not box:
                break
        say("\nRESULT: at the start %s, now %s %s" % (start, box and box[3],
            "(as it was)" if box and box[3] == start else "(NOT as it was: check it by hand!)"))
    else:
        say("\nRESULT: found and read. Run again with --change to try turning it off and on.")
    save_and_close(rows)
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
