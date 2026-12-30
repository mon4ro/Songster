# Plan: updates and diagnostics inside Songster, then new folders

Agreed with the user on 2026-12-30. Order:

**Status (2026-12-30, Mac):** building steps 1-5 are done and pushed, not released. Left:
- the hand checks on both computers (below, under Tests), before Release A is released;
- the email extras (Apple Mail / Simple MAPI with the zip attached); only the plain link
  with the file shown beside it is built;
- `REPORT_TO`, once the user gives the alias;
- the songs and judging of `mac_check.py` / `spotify_check.py` are not yet shared with the
  page's sound test (`src/76_sound_test.py` has its own copy).


1. Spotify on a Mac is finished and released.
2. **Release A** (this plan): the buttons, the starter, an updater that can clean up.
3. **Release B**: the new folders, in one go, while the other computer pauses.

## What the player sees

A section "Help and updates" on the start page, on the computer only, never on phones.

### Update
1. When Songster starts, and when "Check for updates" is pressed, it asks GitHub for the
   newest release. No internet, no answer: it says nothing by itself, and "Couldn't check
   for updates" if the button was pressed.
2. If there is one: "Songster 2.11.0 is available (you have 2.10.0)" and the button "See
   what's new". Never a pop-up during a game.
3. The window "What's new" lists the changes of every release since the player's own, with
   **Update now** and **Not now**. Nothing is downloaded before "Update now".
4. After "Update now" the page says "Updating. This takes about a minute." Songster closes,
   updates, tests itself and opens again, and the same page comes back by itself.
5. Then "Songster is now 2.11.0", or "The update didn't work, so you still have 2.10.0.
   Nothing was lost." with the button "Make a report".

"Update now" is off while a game is on: "Finish or end the game first."
A git copy (the developers' own) says "use git pull" instead.

### Make a report
1. A box "What went wrong?" and the button "Make a report" (about 30 seconds; Songster
   stays open).
2. It makes a folder with the date and time, and a zip of it for sending:

       reports/2026-12-30 19.40/          report.txt, game_log.txt, test results
       reports/Songster report 2026-12-30 19.40.zip

3. Then "Your report is ready", with **Write an email** and **Show the file**.
   The player always presses Send themselves: Songster sends nothing.

### Test the sound
Plays 4 songs in the music app that is chosen, about a minute, only between games, after
"Don't touch the mouse or keyboard". The result shows on the page and goes in the report.

## How it works

### The starter: start_songster.py
`Songster.bat` and `Songster.command` only start this; it starts `songster.py` and waits.
When songster.py ends with exit code 75, the starter runs `update_songster.py` and starts
Songster again with `--no-browser` (the old page is still open and finds it).
- If the new version ends with an error in its first seconds, the starter puts back the
  files from `backups/` and starts the old one.
- Windows reads a .bat while it runs, so a .bat that is replaced meanwhile can break. The
  starter stays tiny and the .bat files must hardly ever change after this. Release A must
  not change `update_songster.bat`: it is running when players update to A.
- The updater still works alone (`update_songster.*`), for when Songster doesn't open.

### Update
- `newest_release()` and `news()` exist in `update_songster.py`: import them, don't copy.
  Before the download, the notes come from the new tag's `CHANGELOG.md` on GitHub.
- The check runs in its own thread, once per start. The API allows 60 questions an hour
  from one network, and the feed of the tags is the fallback.
- The updater writes how it went into `update_result.json`, which the page shows once.

### Report
- `report()` exists in `songster_report.py`: use it for the button and the script alike.
- It runs in a thread, not under `LOCK`: `do()` holds the lock, so a slow job there would
  stop the game for everybody.
- **Only cleaned copies go in the zip**, through the same `anonymizer()`: never the raw
  game_log.txt, results.json, players.json or phone_key.txt.
- `reports/` goes in `.gitignore` and in the updater's `NEVER`. The newest 10 are kept.

### Email
A plain email link can hold an address, a subject and text, but **not a file**.

| Computer | What happens |
|---|---|
| Mac, Apple Mail set up | A new message opens with the zip in it. To test on a real Mac. |
| Windows, classic Outlook or Thunderbird | May open with the zip in it (Simple MAPI). To test. |
| Anything else: new Outlook, Gmail in a browser | A new message opens with the address and text, and the folder opens beside it with the zip chosen: "Drag this file into the message." |

Build the last row first: it works everywhere. The others are extras, each kept only if it
works on a real computer.

**Where to send:** a separate alias made only for reports (decided with the user), visible in
this public repository and easy to close if spam comes. The user creates it and gives it when
building starts: until then, no address in the code, and never the user's own. It is the one
exception to "no e-mail addresses" in CLAUDE.md, so say so there when it's added. Keep it in
one place in the code, so that it's easy to change.

### Test the sound
The running Songster does it with its own `PLAYER`; a second copy would control the same app
at the same time. The songs and the judging come out of `mac_check.py` and
`spotify_check.py` into shared code, and those two stay for the developers. It stops if
somebody else's music plays, like `spotify_check.py` does now.

### Safety
All of these go in `ON_MAC_ONLY`: only the computer itself, not phones. POSTs already need
`application/json`, which keeps other websites out.

## Getting ready for Release B
Today's updater removes old files only from `src/` and `tests/`, and refuses a version that
has no `songster.py` and `setup_wizard.command` in the main folder.
- Those two stay where they are, for good.
- Release A brings a list of Songster's own files. The next update removes those that the
  new version no longer has, but only if the player hasn't changed them, with a backup.
- Whoever jumps from before A straight to B keeps some old files: harmless, and B removes
  them when it first starts.

## Tests
- Check: newer, same, no internet, API refuses, a strange answer; nothing during a game.
- Update: the notes match the versions skipped; "Not now" changes nothing; the page comes
  back; a failed update and a new version that crashes both end with the old one running.
- Phones get "not allowed" for every new action.
- Report: a made-up player's name, user name, phone key and local address are in no file of
  the zip, nor in the file names; a damaged log doesn't stop it; Songster answers meanwhile.
- Everything also with a terminal as input (2.9.0's update failed on just that).
- By hand on both computers, from the last release to a test release: the whole update from
  the button, the email, and the sound test.

## Building order
Each step works on its own and is pushed separately.
1. Report: folder, zip, button, "Show the file", then email.
2. Check for updates and "What's new" (with "Update now" telling to use update_songster).
3. The starter, then "Update now" for real.
4. The sound test.
5. The updater's clean-up, needed before Release B.
