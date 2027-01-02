# Plan: what comes next (from 2027-01-01)

Agreed with the user on 2027-01-01. Both computers work from this file; `git pull --rebase`
before starting, and keep to your own area.

## Who does what

| | Mac | Windows PC |
|---|---|---|
| Area | the screens: `src/tv.html`, `src/phone.html`, `src/shared.*`, the Finnish texts | Windows checks, and the game's record of actions (a new `src/` file, small hooks in `src/90_server.py`) |
| Now | 3.5.3 (fixes), then 3.6.0 (the host screen) | **W1** |
| Later | Finnish, then the card turning | statistics (see below) |

`songster.py` clashes whenever both change `src/`: rebuild it with `python dev/assemble.py`
(see CLAUDE.md). **Only the Mac releases**, when the user asks; the Windows PC pushes finished
work to `main`.

**Waiting for the Mac's next release**: work pushed from the Windows PC that players don't
have yet. The Mac lists it here in the release notes and empties the list after releasing.
- (nothing: 3.11.0 carried the last of it)

**Version numbers aren't planned ahead**: a release gets its number when it is made (patch:
fixes only; minor: anything new). The order of the work is below.

## Mac

1. **3.5.3, fixes** from the deep testing of 2027-01-01 (built on the Mac on 2027-01-01):
   - An earned token shows at once ("3 (+1)"), also on a winning turn, where it never showed.
   - The main screen can free the name of a player whose phone is lost (its browser forgot
     its id): the player can't rejoin and can't name the song anywhere now.
   - Actions with missing fields are refused in plain words, not "Something went wrong:
     KeyError".
   - Tests for buying a tile, the winning turn's token in the results, the timing guards
     (bonus, no_steal, points mode's answer and next), points mode's song count and places;
     the random-action games and the phones-only games become project tests.
2. **3.6.0, the host screen** (the start page built on 2027-01-01; the in-game screens next): the start page fits one screen (it is 3,625 px at 1440 wide, 35
   buttons and menus). Left: names, three main choices, a one-line summary of the rules with
   "Change", a big Start. Right: the QR code, large, and the Sound line. A Settings panel with
   tabs (Rules, Music mix, Phones and screens). A menu in the top corner: Statistics, Add an
   artist, Help and updates (a dot when there is one), Test the sound, Report a problem, Close
   Songster. "Play again" with the same players. The in-game screens get the same check.
   **3.8.0: the lobby** (built on 2027-01-01): phones choose their names before the game,
   and the main screen shows who has joined (see CLAUDE.md).
   **Then 3.9.0: end a game early** (built on 2027-01-01, with "Defaults" and the new defaults) (asked on 2027-01-01): "End the game" offers "End and
   count it" (as now, unfinished on the leaderboard), "Save it for later" (kept aside, not
   counted; the start page lists saved games with Continue and Delete, the newest 10 stay;
   phones join again on Continue) and "Keep playing".
3. **Finnish** (built on 2027-01-01; see CLAUDE.md): every text players see in one table, English and Finnish; chosen in the
   menu; phones follow. Layout tests in both languages.
4. **The card turning** at the reveal (built on the main screen on 2027-01-02): the year turns
   over, a right card lands in its place, a wrong place shakes, changed counts bump; once per
   reveal (`revealMoves()` in tv.html), off for "reduce motion". Not on the phones yet.
5. **Statistics** for players: strongest and weakest decades and genres, head to head,
   streaks. A page in the menu, from `played.json`.
   **Built on the Windows PC** on 2027-01-01, waiting for a release, with a leaderboard that can be sorted
   by column: `src/72_player_stats.py`, and in `src/tv.html` a panel of its own and `board()`.

6. **Songs and library as a search** (asked by the user on 2027-01-02): the menu's "Songs and
   library" becomes an interactive list of every song the game can draw, searched by typing an
   artist or a title, and narrowed by era, genre and region; it shows each song's year and
   where it comes from (built in, the big list, or added with "Add an artist"). Added songs
   could be taken out there. Mockup: `dev/docs/mockups/library.html`; **built on 2027-01-02**
   with Leave out, Remove and artist links; a preview to play a song is left for later.

**Words used with the user:** "the menu" is ☰ in the top corner (this computer's things);
"game settings" is the panel that "Change" opens (the tabs Rules, Music mix, Phones and
screens). A choice that belongs to the computer, not to a game, goes in the menu.

**On hold** (the user, 2027-01-01): Cooperative, Pro and Expert
(`plan_modes_and_fair_play.md`). Don't build them until the user asks.

## Windows PC

**W1** (the tests are done, 2027-01-01; the email and a whole game are left)
- `python tests/run.py all` with 3.5.2 (3.4.0 to 3.5.2 haven't run on Windows). Fix what
  fails only on Windows, in tests or in Windows code; don't change the pages' behaviour (that
  is the Mac's area now).
- "Write an email" with a real Outlook or Thunderbird (Simple MAPI, `mail_on_windows()` in
  `src/75_help.py`): does the report come attached?
- A whole game with phones and Spotify, if the user has time for it. Afterwards read its
  `game_log.txt`: each reveal line now says what was named, the steals and the tokens.
- Write what was found into the "Windows" part of CLAUDE.md's Open section.

**W2: a record of every action** (built on the Windows PC on 2027-01-01, released as 3.7.0)
- Every action that changes a game (`do()` in `src/90_server.py`: the action, its fields, the
  phone's player, the time) goes to a file beside the game in `data/`, and the report takes it
  in. With it, a game that went wrong can be played again exactly: a test that replays a
  record and gets the same game.
- No names in it beyond the players' (the report already replaces those), no phone ids.
- In a new file of its own (like `src/62_record.py`), with only small hooks in the server, so
  that the Mac's work on the screens doesn't clash with it.
