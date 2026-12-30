# Songster

[![Tests](https://github.com/mon4ro/Songster/actions/workflows/tests.yml/badge.svg)](https://github.com/mon4ro/Songster/actions/workflows/tests.yml)

A music timeline game for a TV and phones. A song plays from Apple Music, and players
place it on their timeline by the year it came out. Get the place right and you keep
the card; name the artist and the song for a token. The first to the goal wins.

## What you need

- A Mac with the Music app, signed in to an **Apple Music** subscription
- A TV or a big screen for the game page (or just the Mac's own screen)
- Phones on the same Wi-Fi, for the players

## Setup (once, about 5 minutes)

In Terminal, in this folder:

```
./setup_wizard.command
```

Or double-click `setup_wizard.command` in Finder. It checks the Mac step by step and
says exactly what to do: install a newer Python if needed, allow Terminal to control
Music and to click in it, and finally plays a few songs as a test. Running it again is
always safe.

## Playing

Double-click `Songster.command`, or run `./Songster.command` in Terminal. The game page
opens in the browser: put it on the TV. Players scan the QR code with their phones.
Stop with Ctrl + C in Terminal; an unfinished game is kept for next time.

The first time, macOS may ask whether Python may accept incoming connections: choose
**Allow**, or the phones can't join.

## Updating

Double-click `update_songster.command` (Windows: `update_songster.bat`), or run
`./update_songster.command`. It downloads the newest release from GitHub (see
[CHANGELOG.md](CHANGELOG.md) for what each one brings) and replaces only
Songster's own files: your games, players, settings and setup stay. The files it replaces
are kept in the `backups` folder, and it runs Songster's tests at the end; if they fail,
the update is undone.

## Tested on

| macOS | Music app | Python | |
|---|---|---|---|
| 26.6 | 1.6 | 3.13 | all checks, all songs |
| 27.0 | 1.7 | 3.14 | fixed for Music 1.7's search results; waiting for a full check |

The game and the setup wizard tell when a Mac isn't in this list. If songs don't start
there, run the music check below and send `mac_check.txt`. Windows: see below.

## On Windows

Songster runs on Windows too, playing the music in the **Spotify app** (Premium). Sound
is new there: if songs don't start, run `py spotify_check.py --allow-playing` and send
`spotify_check.txt`, or play with the titles shown (More settings > Play with > Titles
shown, no sound). Setup: double-click `setup_wizard.bat`. It installs Python and Spotify if
needed and plays a few songs as a test; then start the game with `Songster.bat`.

## If something doesn't work

Double-click `songster_report.command` (Windows: `songster_report.bat`). It makes
**Songster report (date).txt** on the Desktop: send that file to whoever helps you. It
tells what Songster saw on this computer, with players' names replaced by Player 1,
Player 2... Running `./setup_wizard.command` again also finds most problems. For problems with songs,
run the music check and send the file `mac_check.txt` it writes:

```
"$(cat .python_path)" mac_check.py --allow-clicking
```

## Credits

Song facts are from Wikipedia (CC BY-SA 4.0). Song years and popularity are from
MusicBrainz and ListenBrainz. Clicking in Music is done by
[applemusic-mcp](https://github.com/epheterson/applemusic-mcp) (MIT), which the setup
wizard downloads.

## For developers

The game is written in `src/` and put together into `songster.py` by `assemble.py`.
Tests are in `tests/` (see `tests/README.md`). The song list `songs.json` comes from
`build_songs.py` (MusicBrainz and ListenBrainz), facts from `build_facts.py` (Wikipedia).
