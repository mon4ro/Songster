# Plan: new ways to play, and fair play

Written 2026-12-31 on the Windows PC after releasing 3.3.0, for whoever continues. Nothing in
this plan is built yet. "Decided" is what the user has said; "proposed" is a suggestion that
the user hasn't answered: ask before building something that depends on it.

## Where things stand

- **3.3.0 is released** from the Windows PC: half tokens (`partial`), the classic token rule as
  the default (`earn` = "names"), "Rules: classic, except ..." on the start page, saving that
  tries again on Windows, and updates that work on Windows again.
- **On the Mac too** (2026-12-31): `tests/run.py all` passed with 3.3.0 and this plan, 719
  tests including the pages and the system tests.
- Windows updates: see "Windows checks" at the end.

## Order of work

**Decided (2026-12-31, on the Mac): fair play first**, then Cooperative, then Pro and Expert
as a level for each player. Pro and Expert change the same buttons and the same `bonus` action.

## Answers the user gave (2026-12-31)

- **Overrule button: on the main screen only.** No phone can give a token that way, also not
  another player's phone.
- **Phones: keep "one phone passed around"** as a choice on the start page ("each player has
  their own phone" / "one phone is passed around"; only the second offers "Everyone").
- **Not chosen**: several phones for one name, and "Let Aino use another phone" on the main
  screen. Ask again before building a way out for a flat battery or a wrong tap: without one,
  a phone that lost its tie can't play until a new game (or developer mode).
- **Cooperative: naming the artist and the song earns a token, up to 5**, as a choice on the
  start page.

## 1. Fair play, and a developer mode

**Built on the Mac on 2026-12-31** (src/85_fair_play.py; see CLAUDE.md). Not built from the
proposals below: several phones for one name, and "Let Aino use another phone" (not chosen).
"Report a song", "Reveal", "Next" and the pause stay open to every phone (question 3, as
proposed). What remains of this section is the plan as it was written.

Decided, in the user's words turned into rules:
- In a normal game, the button that overrules the answer check (gives the token) is **only on
  the main screen**, not on phones.
- In a normal game, **a phone is locked to its player**: it can't switch to another one.
- In **developer mode** both work as they do now.

How it is now: `phone.html` shows `bonuses()` on phones (search for `act("bonus"`), and the
name at the top of a phone opens the list of players again (`setWho(null)`). The server doesn't
know which phone is asking: every phone has the same key (`X-Key`), and `do(action, r)` takes
the player from the request (`r["team"]`), or takes the player whose turn it is. So hiding the
buttons isn't enough: the server has to check.

Proposed:
- Each phone makes a random id once, keeps it in localStorage and sends it with every request
  (a header, like `X-Key`). A new action `join` ties the id to a player for this game. Keep the
  ties in the game's data, so that they survive a restart and a rematch, but add them to
  `Game.SECRET`: another phone must never see an id.
- The server refuses what isn't that player's: `place`, `name`, `lock`, `skip`, `buy`, `swap`
  only in one's own turn, and stealing, `no_steal` and answers in points mode only for oneself.
  `bonus` only from the main screen (`on_mac()`). Go through both `ACTIONS` lists and decide for
  each action who may do it; one table in the code, and a test that every action is in it.
- **A way out is needed**: a phone runs out of battery, a browser forgets its id, somebody taps
  the wrong name. The main screen gets "Let Aino use another phone", which unties the player.
- Teams: one name can be several people with a phone each. Proposed: more than one phone may
  join a name, and the main screen shows how many there are.
- One phone passed around ("Everyone", `who.all`) has to stay possible: many play like that. It
  can answer for anybody, so proposed: a choice on the start page, "Phones: each player has
  their own / one is passed around", and "Everyone" is offered only with the second.
- Developer mode: proposed as a start option (`--dev`), not a setting on the page, so that
  nobody turns it on in the middle of a game. The screens should show that it is on.

Open questions for the user:
1. (Answered: the main screen only.)
2. (Answered: no, not chosen for now.)
3. Should `bad` / "report a song", "Reveal", "Next" and the pause stay open to every phone?
   (Proposed: yes; they don't give anybody anything.)

## 2. Cooperative

One shared timeline, everybody together against the tokens.
- Start: 1 card and 5 tokens. A song in the wrong place costs a token.
- Won: 10 cards before the tokens run out. Lost: no tokens left.
- Harder: fewer tokens or more cards.
- No steals. The classic rules also know a high score: as many cards as possible before the
  tokens run out.

Proposed:
- In the code: a flag like `solo` and `trial` (`settings.coop`), one team in `teams`, and the
  players' names kept beside it, so that "never the same song again" and the history still work.
- The end needs a new outcome, "lost". Look at everything that expects a winner: `places`,
  `phase` "won", `result()`, `store_result()`, the scoreboards and the CSV tables. Keep these
  games out of the leaderboard, like score runs.
- Tests: win, lose on the last token, saved and continued, never two tokens for one mistake.

Decided: naming the artist and song gives a token, up to 5, as a choice on the start page.

## 3. Pro and Expert, for each player

- **Pro**: a card is won or stolen only with the place, the artist and the song all right.
  5 tokens at the start, and no more can be earned.
- **Expert**: the exact year too. 3 tokens at the start, no more can be earned.
- **Original**: as now. Players of different levels can be in the same game: that is the point,
  a knower of music and a beginner get an even game.

Proposed:
- `level` is taken: it is how well known the songs are. Call this `skill`, saved with each team,
  not only in the settings, because it differs between players.
- The start page: a small choice beside each name, "Original" already chosen.
- Phones: a field for the year for Expert, also when stealing. A stealer now gives only a
  place; Pro and Expert stealers must name the song as well, within the steal time.
- `may_earn()` and `partial` don't concern Pro and Expert players. The main screen's overrule
  button decides about the **card** for them, not a token: it has to move the card, and undo it.
- "Said aloud" (`naming` = "aloud"): nothing is checked, so the players decide on the main
  screen whether the card is won.
- Tests: levels mixed in one game, a Pro stealing from an Original player and the other way.

## 4. Last: bingo

Proposed last, as the biggest job; the user hasn't asked for it yet. Everybody answers a drawn question (before 2000 or not, the decade, within 2,
3 or 4 years, the title, the artist, the exact year, a group or a solo artist), and a right
answer marks a square; the first full line wins. Points mode, where everybody answers at once,
is the closest thing to start from. "Group or solo" needs data that the song list doesn't have.

## Smaller differences from the classic rules

- The classic rules let a player trade 3 tokens for a card at any time; Songster only in one's
  own turn, before the answer, and it uses the turn. The start page says only "3 tokens buy a
  card". Not decided whether to change it.

## Windows checks

Done on Windows 11 on 2026-12-31:
- `update_songster.py` from each of the 16 earlier releases (2.4.0 to 3.2.0) to a trial copy
  of 3.3.0 on this computer: all updated, the tests passed, and the players' files stayed. The
  trial didn't have the last commit (saving that tries again).
- `Songster.bat` with 2.12.0, 3.0.0 and 3.2.0, and "Update now" to the real 3.3.0 on GitHub:
  the new version starts, the phone key moves into `data/`, a report is made.
- "Close Songster" ends the window. **Once only**, right after an update from 2.12.0 or 3.0.0,
  Songster starts again when it's closed: Windows reads a .bat while it runs, and that file
  changed in 3.1.0. Closing it a second time ends it. Harmless, and nothing to fix now, but
  it shows why `Songster.bat` must stay as it is.

Still not done on Windows: "Write an email" with a real email program, a whole evening's game
with phones and Spotify, and the sound test started from the page.

## Also waiting

- `REPORT_TO` in `src/75_help.py` is empty until the user gives the public alias for reports.
