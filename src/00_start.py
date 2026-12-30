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
PORT = int(os.environ.get("SONGSTER_PORT", "8766"))
SAVE_FILE = os.path.join(HERE, "game_save.json")       # the game in progress
HISTORY_FILE = os.path.join(HERE, "game_history.json")  # when each song was played
BAD_FILE = os.path.join(HERE, "bad_songs.json")         # songs you threw out
MISSING_FILE = os.path.join(HERE, "not_found_songs.json")  # not found in Apple Music
KEY_FILE = os.path.join(HERE, "phone_key.txt")          # lets phones rejoin after a restart
HEARD_FILE = os.path.join(HERE, "game_heard.json")      # which players have heard which song
EXTRA_FILE = os.path.join(HERE, "extra_songs.json")     # songs of the artists you added
RESULTS_FILE = os.path.join(HERE, "results.json")       # finished games, for the leaderboard
NAMES_FILE = os.path.join(HERE, "players.json")         # names merged or hidden on the leaderboard
REPORTS_FILE = os.path.join(HERE, "reports.json")       # problems reported during games
CORRECTIONS_FILE = os.path.join(HERE, "corrections.json")  # fixes made from the reports
PLAYED_FILE = os.path.join(HERE, "played.json")         # every song that was played to its answer
SETTINGS_FILE = os.path.join(HERE, "last_settings.json")  # to fill the start page
SOUND_FILE = os.path.join(HERE, "sound_app.json")        # Music or Spotify, on a Mac with both
FACTS_FILE = os.path.join(HERE, "facts.json")           # from build_facts.py
LOG_FILE = os.path.join(HERE, "game_log.txt")           # what was drawn and when
SPEED = float(os.environ.get("SONGSTER_SPEED", "1"))    # for testing: makes time limits shorter
RNG = random.SystemRandom()

