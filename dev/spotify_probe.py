#!/usr/bin/env python3
"""
Spotify probe for Windows: how can Songster start a song in the Spotify app, the way a
person would, and know that the right song really plays?

Run on the Windows machine, with Spotify open and signed in:
    py spotify_probe.py --allow-typing

It opens Spotify's search for a few well-known songs and tries several ways to start the
top result: pressing keys as a person would. After each try it looks at what Windows says
is playing. Leave the mouse and keyboard alone for about three minutes.

Optional, for the playing position as well (Songster needs it to skip ahead and to
notice a song that doesn't start), install Windows' media controls for Python first:
    py -m pip install winrt-runtime winrt-Windows.Media.Control

Everything it sees goes into spotify_probe.txt next to this script: send that file back.
It changes nothing in Spotify: no playlists, no likes, no settings.
"""
import ctypes
import json
import os
import platform
import subprocess
import sys
import time
import traceback
import urllib.parse

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/
REPORT = os.path.join(HERE, "spotify_probe.txt")
SONGS = [("Rick Astley", "Never Gonna Give You Up"), ("a-ha", "Take On Me"),
         ("Queen", "Bohemian Rhapsody")]
LINES = []


def say(text=""):
    print(text, flush=True)
    LINES.append(str(text))


def finish(code=0):
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    print("\nSaved in %s - send that file back." % REPORT)
    sys.exit(code)


# ---------------------------------------------------------------- Windows, by ctypes only
if sys.platform != "win32":
    sys.exit("This probe is for Windows. On a Mac, use mac_check.py.")
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
VK = {"enter": 0x0D, "tab": 0x09, "space": 0x20, "down": 0x28, "esc": 0x1B,
      "play_pause": 0xB3, "next": 0xB0, "ctrl": 0x11, "shift": 0x10, "l": 0x4C, "k": 0x4B}


def process_name(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(512), ctypes.c_ulong(512)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def spotify_windows():
    """[(window handle, title)] of Spotify's visible windows."""
    found = []

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if process_name(pid.value) == "spotify.exe":
                n = user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value:
                    found.append((hwnd, buf.value))
        return True
    user32.EnumWindows(WNDENUMPROC(each), 0)
    return found


def title():
    """Spotify's window title: "Artist - Song" while it plays, "Spotify ..." when paused."""
    wins = spotify_windows()
    return wins[0][1] if wins else ""


def to_front():
    wins = spotify_windows()
    if not wins:
        return False
    hwnd = wins[0][0]
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    # Windows lets only the active program bring another to the front: press Alt first.
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    return user32.GetForegroundWindow() == hwnd


def press(*keys):
    """One key, or a combination like press("ctrl", "l")."""
    for k in keys:
        user32.keybd_event(VK[k], 0, 0, 0)
    for k in reversed(keys):
        user32.keybd_event(VK[k], 0, 2, 0)
    time.sleep(0.15)


def media_state():
    """What Windows' media controls say, if the winrt packages are there; else None."""
    try:
        import asyncio
        from winrt.windows.media.control import \
            GlobalSystemMediaTransportControlsSessionManager as Manager
    except ImportError:
        return None

    async def read():
        manager = await Manager.request_async()
        out = []
        for s in manager.get_sessions():
            info = await s.try_get_media_properties_async()
            line = s.get_timeline_properties()
            out.append({"app": s.source_app_user_model_id, "title": info.title,
                        "artist": info.artist, "status": int(s.get_playback_info().playback_status),
                        "position": line.position.total_seconds() if line.position else None,
                        "end": line.end_time.total_seconds() if line.end_time else None})
        return out
    try:
        return asyncio.run(read())
    except Exception as e:  # noqa: BLE001 - everything goes in the report
        return "error: %r" % e


def plays(artist, song):
    t = title().casefold()
    return artist.casefold() in t and song.casefold().split(" (")[0] in t


def pause():
    if " - " in title():  # playing
        press("play_pause")
        time.sleep(1)


# ---------------------------------------------------------------- the tries
TRIES = {
    "Enter": [("enter",)],
    "Tab, Enter": [("tab",), ("enter",)],
    "2 x Tab, Enter": [("tab",), ("tab",), ("enter",)],
    "3 x Tab, Enter": [("tab",)] * 3 + [("enter",)],
    "Down, Enter": [("down",), ("enter",)],
    "Tab, Down, Enter": [("tab",), ("down",), ("enter",)],
}


def try_song(artist, song, name, keys):
    pause()
    query = "%s %s" % (artist, song)
    os.startfile("spotify:search:" + urllib.parse.quote(query))
    time.sleep(3.5)  # the results load
    front = to_front()
    for k in keys:
        press(*k)
        time.sleep(0.4)
    began = time.time()
    while time.time() - began < 6 and not plays(artist, song):
        time.sleep(0.5)
    good = plays(artist, song)
    say("  %-18s front=%-5s %s  title now: %r" % (name, front, "PLAYS" if good else "no   ", title()))
    if good:
        state = media_state()
        if state is not None:
            say("    media controls: %s" % json.dumps(state, ensure_ascii=False)[:400])
    return good


def main():
    if "--allow-typing" not in sys.argv[1:]:
        sys.exit("This probe opens Spotify and presses keys in it. If that is fine, run:\n"
                 "  py spotify_probe.py --allow-typing")
    say("Spotify probe, %s" % time.strftime("%Y-%m-%d %H:%M"))
    say("Windows %s, Python %s" % (platform.version(), platform.python_version()))
    wins = spotify_windows()
    if not wins:
        say("Spotify isn't running (no window of Spotify.exe). Open it, sign in, and run again.")
        finish(1)
    say("Spotify window: %r" % wins[0][1])
    try:
        version = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-Process Spotify | Select-Object -First 1).Path"],
                                 capture_output=True, text=True, timeout=15).stdout.strip()
        say("Spotify program: %s" % ("Microsoft Store version" if "WindowsApps" in version
                                     else "installed from spotify.com" if version else "?"))
    except (OSError, subprocess.TimeoutExpired):
        pass
    state = media_state()
    say("Windows media controls readable: %s" % (
        "no (winrt packages not installed - optional)" if state is None else "yes"))

    say("\nMedia key play/pause:")
    before = title()
    press("play_pause")
    time.sleep(1.5)
    say("  before %r, after %r" % (before, title()))
    press("play_pause")
    time.sleep(1.5)
    say("  and again %r" % title())

    say("\nStarting songs from Spotify's search:")
    worked = {}
    for artist, song in SONGS:
        say("%s - %s" % (artist, song))
        for name, keys in TRIES.items():
            try:
                if try_song(artist, song, name, keys):
                    worked[name] = worked.get(name, 0) + 1
            except Exception:  # noqa: BLE001
                say("  %s failed:\n%s" % (name, traceback.format_exc()))
    pause()
    say("\nWorked (out of %d songs): %s" % (len(SONGS), json.dumps(worked) if worked else "none"))
    finish(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        say("Stopped with Ctrl + C.")
        finish(1)
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        say(traceback.format_exc())
        finish(1)
