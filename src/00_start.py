#!/usr/bin/env python3
"""
Songster: place songs on a timeline by year.

Run:   python3.13 songster.py --allow-clicking      (on Windows: Songster.bat)
Stop:  Ctrl + C   (an unfinished game is kept)

The game runs on this computer: show its page on the TV and join with phones by
scanning the QR code (same Wi-Fi).

On Windows, sound comes from the Spotify app (Premium), with the "lib" folder made by
setup_wizard.bat. On a Mac it comes from your own Music app and Apple Music subscription. With
--allow-clicking the game searches songs in Music and clicks Play for you, so
any song can play; Terminal needs the Accessibility permission for that, and the
"lib" folder made by setup_wizard.command (Python 3.10 or newer). Without it, only songs
already in your library play.

Uses songs.json from build_songs.py if it is in the same folder, otherwise a
built-in list of 300 songs.
"""
import contextlib
import copy
import csv
import functools
import hashlib
import io
import json
import os
import platform
import queue
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")  # the players' own files: games, names, logs, settings
# What lived beside songster.py before 3.0.0, and moves into data/ when Songster starts.
DATA_NAMES = ("game_save.json", "game_history.json", "game_heard.json", "bad_songs.json",
              "not_found_songs.json", "extra_songs.json", "results.json", "players.json",
              "reports.json", "corrections.json", "played.json", "last_settings.json",
              "sound_app.json", "phone_key.txt", "game_log.txt", "games.csv", "songs_played.csv",
              "sound_test.txt", "update_result.json", "mac_check.txt", "spotify_check.txt",
              "setup_tests.txt", "update_tests.txt", "reports", "game_records", "language.json",
              "listening_history.json")


def move_to_data(here=HERE, data=DATA):
    """Moves the players' files from beside songster.py into data/, each once, with a copy in
    backups/ first. A file that is in both places stays where it is. Returns what moved."""
    moved = []
    os.makedirs(data, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for name in DATA_NAMES:
        old, new = os.path.join(here, name), os.path.join(data, name)
        if not os.path.exists(old) or os.path.exists(new):
            continue
        try:
            backup = os.path.join(data, "backups", "to-data-" + stamp, name)
            os.makedirs(os.path.dirname(backup), exist_ok=True)
            (shutil.copytree if os.path.isdir(old) else shutil.copy2)(old, backup)
            shutil.move(old, new)
            moved.append(name)
        except OSError:
            pass  # it stays where it was; the next start tries again
    return moved


# Files that moved out of the main folder in 3.1.0. An updater from before 3.1.0 leaves the
# old copy when it can't tell whether the player changed it: Songster tidies them once.
MOVED_OUT = {"start_songster.py": "tools", "update_songster.py": "tools",
             "update_songster.command": "tools", "update_songster.bat": "tools",
             "songster_report.py": "tools", "songster_report.command": "tools",
             "songster_report.bat": "tools", "mac_check.py": "tools", "spotify_check.py": "tools",
             "setup_wizard.bat": "tools", "setup_wizard.ps1": "tools", "VERSION": "tools",
             "CHANGELOG.md": "tools", "songster_files.json": "tools", "songs.json": "songs",
             "facts.json": "songs", "build_songs.py": "songs", "build_cache.json": "songs",
             "assemble.py": "dev", "release.py": "dev", "build_facts.py": "dev",
             "spotify_mac_probe.py": "dev", "spotify_probe.py": "dev", "play_test.py": "dev",
             "song_test.py": "dev", "CLAUDE.md": ".claude"}


def tidy_main_folder(here=HERE):
    """Moves the old copies of files that now live in a folder into backups/, so that the
    main folder has only what a player starts. Only those whose new place exists."""
    tidied = []
    if os.path.isdir(os.path.join(here, ".git")):
        return tidied  # a developer's copy: git keeps it tidy
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for name, folder in MOVED_OUT.items():
        old = os.path.join(here, name)
        if not os.path.isfile(old) or not os.path.exists(os.path.join(here, folder)):
            continue
        try:
            target = os.path.join(here, "data", "backups", "tidied-" + stamp, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(old, target)
            tidied.append(name)
        except OSError:
            pass
    for empty in ("docs",):  # left empty when an older updater took its files away
        try:
            os.rmdir(os.path.join(here, empty))
            tidied.append(empty)
        except OSError:
            pass
    old_backups = os.path.join(here, "backups")  # beside songster.py before 3.1.0
    pending = [os.path.join(here, p, "update_result.json") for p in ("", "data")]
    if os.path.isdir(old_backups) and not any(map(os.path.exists, pending)):
        try:
            for entry in os.listdir(old_backups):
                target = os.path.join(here, "data", "backups", entry)
                if not os.path.exists(target):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.move(os.path.join(old_backups, entry), target)
            os.rmdir(old_backups)
            tidied.append("backups")
        except OSError:
            pass
    return tidied


MOVED = move_to_data()
TIDIED = tidy_main_folder()
PORT = int(os.environ.get("SONGSTER_PORT", "8766"))
SAVE_FILE = os.path.join(DATA, "game_save.json")       # the game in progress
HISTORY_FILE = os.path.join(DATA, "game_history.json")  # when each song was played
BAD_FILE = os.path.join(DATA, "bad_songs.json")         # songs you threw out
MISSING_FILE = os.path.join(DATA, "not_found_songs.json")  # not found in Apple Music
KEY_FILE = os.path.join(DATA, "phone_key.txt")          # lets phones rejoin after a restart
HEARD_FILE = os.path.join(DATA, "game_heard.json")      # which players have heard which song
EXTRA_FILE = os.path.join(DATA, "extra_songs.json")     # songs of the artists you added
RESULTS_FILE = os.path.join(DATA, "results.json")       # finished games, for the leaderboard
NAMES_FILE = os.path.join(DATA, "players.json")         # names merged or hidden on the leaderboard
REPORTS_FILE = os.path.join(DATA, "reports.json")       # problems reported during games
CORRECTIONS_FILE = os.path.join(DATA, "corrections.json")  # fixes made from the reports
PLAYED_FILE = os.path.join(DATA, "played.json")         # every song that was played to its answer
SETTINGS_FILE = os.path.join(DATA, "last_settings.json")  # to fill the start page
SOUND_FILE = os.path.join(DATA, "sound_app.json")
LANG_FILE = os.path.join(DATA, "language.json")      # the pages' language: en or fi        # Music or Spotify, on a Mac with both
FACTS_FILE = os.path.join(HERE, "songs", "facts.json")  # from dev/build_facts.py
LOG_FILE = os.path.join(DATA, "game_log.txt")           # what was drawn and when
SPEED = float(os.environ.get("SONGSTER_SPEED", "1"))    # for testing: makes time limits shorter
RNG = random.SystemRandom()

