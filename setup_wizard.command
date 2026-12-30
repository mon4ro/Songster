#!/bin/bash
# Songster setup wizard.
#
# Run it in Terminal:   ./setup_wizard.command      (or double-click it in Finder)
#
# It checks this Mac one step at a time and says exactly what to do when something is
# missing. Running it again is always safe: steps that are already done are skipped.
#
# On its own, outside a Songster folder, it first downloads the newest Songster into a
# folder called Songster in the folder you are in (or the folder after --into), and sets
# that up. One line does it all:
#   bash <(curl -fsSL https://raw.githubusercontent.com/mon4ro/Songster/main/setup_wizard.command)

INTO="$PWD/Songster"  # where you are in Terminal (a double-click starts in the home folder)
if [ "$1" = "--into" ] && [ -n "$2" ]; then INTO="$2"; shift 2; fi
cd "$(dirname "$0")" 2>/dev/null || cd "$HOME" || exit 1

if [ ! -f songster.py ]; then  # ------------------------- not in a Songster folder: get one
  REPO="https://github.com/mon4ro/Songster"
  TAGS="${SONGSTER_UPDATE_TAGS:-https://api.github.com/repos/mon4ro/Songster/tags}"
  FEED="${SONGSTER_UPDATE_FEED:-$REPO/tags.atom}"
  echo "Songster isn't in this folder, so the newest Songster is downloaded first."
  if [ -f "$INTO/songster.py" ]; then
    echo "  Songster is already in $INTO: setting that one up."
    exec bash "$INTO/setup_wizard.command" "$@"
  fi
  if [ -e "$INTO" ] && [ -n "$(ls -A "$INTO" 2>/dev/null)" ]; then
    echo "  $INTO is there already, and isn't Songster. Move it away, or choose another"
    echo "  folder:  bash setup_wizard.command --into ~/SongsterGame"
    exit 1
  fi
  newest() {  # the newest tag like v1.2.3, from GitHub's API or else its feed
    { curl -fsSL "$TAGS" 2>/dev/null; curl -fsSL "$FEED" 2>/dev/null; } |
      grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+' | sed 's/^v//' | sort -u -t. -k1,1n -k2,2n -k3,3n | tail -1
  }
  VERSION=$(newest)
  if [ -z "$VERSION" ]; then
    echo "  Couldn't ask GitHub for the newest Songster. Check the internet connection and"
    echo "  try again."
    exit 1
  fi
  ZIP="$REPO/archive/refs/tags/{tag}.zip"
  [ -n "$SONGSTER_UPDATE_ZIP" ] && ZIP="$SONGSTER_UPDATE_ZIP"
  MARK="{tag}"; ZIP="${ZIP//"$MARK"/v$VERSION}"
  TMP=$(mktemp -d) || exit 1
  echo "  Downloading Songster $VERSION into $INTO ..."
  if ! curl -fsSL -o "$TMP/songster.zip" "$ZIP" || ! unzip -q "$TMP/songster.zip" -d "$TMP"; then
    rm -rf "$TMP"
    echo "  The download didn't work. Check the internet connection and try again."
    exit 1
  fi
  TOP=$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -1)
  if [ ! -f "$TOP/songster.py" ]; then
    rm -rf "$TMP"; echo "  What came from GitHub wasn't Songster. Try again later."; exit 1
  fi
  mkdir -p "$(dirname "$INTO")" && rm -rf "$INTO" && mv "$TOP" "$INTO" || exit 1
  rm -rf "$TMP"
  echo "  Done: Songster is in $INTO. To play later, double-click Songster.command there."
  exec bash "$INTO/setup_wizard.command" "$@"
fi
PACKAGE="applemusic-mcp==0.25.1"   # does the clicking in Music; MIT licence
SETTINGS="x-apple.systempreferences:com.apple.preference.security"
CHECK_ONLY=""
[ "$1" = "--check" ] && CHECK_ONLY=1   # only look, change nothing (for the tests)

if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; R=$'\e[31m'; Y=$'\e[33m'; N=$'\e[0m'; else B=; G=; R=; Y=; N=; fi
step() { echo; echo "${B}$1${N}"; }
ok() { echo "  ${G}✓${N} $1"; }
warn() { echo "  ${Y}!${N} $1"; }
bad() { echo "  ${R}✗${N} $1"; }
say() { echo "    $1"; }
wait_enter() { [ -n "$CHECK_ONLY" ] && return; read -r -p "    $1 Then press Enter. " _ </dev/tty; }
yes() { [ -n "$CHECK_ONLY" ] && return 1; local a; read -r -p "    $1 (y/n) " a </dev/tty; [[ "$a" == [yYkK]* ]]; }
stop() {
  echo; echo "  ${R}Setup stopped:${N} $1"
  echo "  When that is sorted, run ./setup_wizard.command again. Nothing is lost."
  [ -f tools/songster_report.command ] && echo "  If you need help: double-click songster_report.command in the tools folder, and send the file it makes."
  exit 1
}

echo "${B}Songster setup${N}"
echo "This takes about 5 minutes. Read each step; it tells you if you need to do something."

# ---------------------------------------------------------------- 1. the Mac
step "1/7  This Mac"
[ "$(uname)" = "Darwin" ] || stop "Songster needs a Mac with the Music app."
ok "macOS $(sw_vers -productVersion)"
[ -d /System/Applications/Music.app ] || stop "The Music app wasn't found."
ok "Music app"
# Files that came by AirDrop or a download are marked, and macOS then won't open
# Songster.command with a double-click. This folder is wanted, so the mark goes.
if [ -z "$CHECK_ONLY" ] && xattr -r . 2>/dev/null | grep -q com.apple.quarantine; then
  xattr -dr com.apple.quarantine . 2>/dev/null
  chmod +x setup_wizard.command Songster.command tools/*.command 2>/dev/null
  ok "Songster.command can be opened with a double-click"
fi

# ---------------------------------------------------------------- 2. Python
step "2/7  Python 3.10 or newer"
find_python() {
  local p path
  for p in python3.14 python3.13 python3.12 python3.11 python3.10 python3 \
           /Library/Frameworks/Python.framework/Versions/3.*/bin/python3 \
           /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    path=$(command -v "$p" 2>/dev/null) || continue
    if "$path" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      echo "$path"; return 0
    fi
  done
  return 1
}
PY=$(find_python)
while [ -z "$PY" ]; do
  bad "Not found. macOS comes with an older Python (3.9), which isn't enough."
  [ -n "$CHECK_ONLY" ] && stop "Python 3.10 or newer is needed."
  say "1. A web page opens: python.org's downloads for macOS."
  say "2. Download the newest \"Python 3.13\" (or newer) macOS 64-bit installer."
  say "3. Open the downloaded file and click through it (it asks for your Mac's password)."
  open "https://www.python.org/downloads/macos/"
  wait_enter "When the installer says it's done:"
  PY=$(find_python)
done
ok "$("$PY" --version) at $PY"
[ -z "$CHECK_ONLY" ] && echo "$PY" > .python_path   # for Songster.command; stays on this Mac

# Python from python.org can't open https pages until its certificates are installed.
if ! "$PY" -c 'import urllib.request; urllib.request.urlopen("https://pypi.org", timeout=15)' 2>/dev/null; then
  certs=$(ls /Applications/Python\ 3.*/Install\ Certificates.command 2>/dev/null | tail -1)
  if [ -n "$certs" ] && [ -z "$CHECK_ONLY" ]; then
    warn "Installing Python's certificates, so it can use the internet..."
    bash "$certs" >/dev/null 2>&1
  fi
  if "$PY" -c 'import urllib.request; urllib.request.urlopen("https://pypi.org", timeout=15)' 2>/dev/null; then
    :
  elif [ -n "$CHECK_ONLY" ]; then
    warn "Python can't reach the internet (only checking, so going on)"
  else
    stop "Python can't reach the internet. Check the Wi-Fi and try again."
  fi
fi
ok "Python can use the internet"

# ---------------------------------------------------------------- 3. the clicking package
step "3/7  The part that clicks Play in Music"
if [ -d lib/applemusic_mcp ]; then
  ok "Already installed"
elif [ -n "$CHECK_ONLY" ]; then
  bad "Not installed yet"
else
  say "Downloading $PACKAGE (open source, MIT licence) into the lib folder..."
  "$PY" -m pip install --quiet --disable-pip-version-check --no-deps --target lib "$PACKAGE" \
    || stop "The download didn't work. Check the internet connection."
  ok "Installed"
fi
if [ -d lib/applemusic_mcp ]; then
  "$PY" -c 'import sys; sys.path.insert(0, "lib"); from applemusic_mcp import applescript, macperms' 2>/dev/null \
    || stop "The lib folder is broken. Delete the lib folder and run this again."
fi

# ---------------------------------------------------------------- 4. Songster's own tests
step "4/7  Songster's own tests"
say "Over 400 small tests of the game's rules, songs, pages and saving (about 15 s)..."
mkdir -p data
if "$PY" tests/run.py > data/setup_tests.txt 2>&1; then
  ok "$(tail -1 data/setup_tests.txt)"
else
  bad "$(tail -1 data/setup_tests.txt)"
  stop "Some of Songster's tests failed on this Mac. Send data/setup_tests.txt
  to whoever gave you Songster."
fi
compat=$("$PY" songster.py --compat 2>&1); level=$?
case $level in
  0) ok "$compat" ;;
  1) warn "$compat" ;;
  *) stop "$compat" ;;
esac

# ---------------------------------------------------------------- 5. Music and Apple Music
step "5/7  Music and Apple Music"
say "If macOS asks whether Terminal may control Music, choose OK (or Allow)."
answer=$(osascript -e 'tell application "Music" to get version' 2>&1)
while [[ "$answer" == *"-1743"* || "$answer" == *"ot allowed"* || "$answer" == *"rror"* ]]; do
  bad "Terminal isn't allowed to control Music."
  [ -n "$CHECK_ONLY" ] && stop "Terminal needs permission to control Music."
  say "In System Settings > Privacy & Security > Automation, find Terminal and turn on Music."
  open "$SETTINGS?Privacy_Automation"
  wait_enter "When Music is turned on for Terminal:"
  answer=$(osascript -e 'tell application "Music" to get version' 2>&1)
done
ok "Terminal may control Music (version $answer)"
if [ -z "$CHECK_ONLY" ]; then
  say "Songster plays songs from Apple Music, so Music must be signed in to a subscription."
  if ! yes "Can you play any song in Music that isn't in your own library?"; then
    open -a Music
    say "Sign in to Music with your Apple Account (Account menu > Sign In) and check that"
    say "Apple Music works: search for any song and play it."
    wait_enter "When a song plays:"
  fi
  ok "Apple Music"
fi

# ---------------------------------------------------------------- 5. clicking permission
step "6/7  Permission to click"
clicking() { "$PY" -c 'import sys; sys.path.insert(0, "lib"); from applemusic_mcp import macperms; sys.exit(0 if macperms.accessibility() else 1)' 2>/dev/null; }
name=$("$PY" -c 'import sys; sys.path.insert(0, "lib"); from applemusic_mcp import macperms; print(macperms.ui_permission())' 2>/dev/null)
name=${name:-Accessibility}
tries=0
until clicking; do
  bad "Terminal isn't allowed to click yet."
  [ -n "$CHECK_ONLY" ] && stop "Terminal needs the $name permission."
  tries=$((tries + 1))
  if [ $tries -gt 1 ]; then
    say "macOS sometimes notices this only after Terminal is restarted:"
    say "quit Terminal (Cmd + Q), open it again and run ./setup_wizard.command again."
    stop "Terminal needs to be restarted."
  fi
  say "In System Settings > Privacy & Security > $name, turn on Terminal."
  say "If Terminal isn't in the list, press +, choose Applications > Utilities > Terminal."
  open "$SETTINGS?Privacy_Accessibility"
  wait_enter "When Terminal is turned on:"
done
ok "Terminal may click ($name)"

# ---------------------------------------------------------------- 7. a real test
step "7/7  A real test with songs"
checked=""
if [ -n "$CHECK_ONLY" ]; then
  ok "Skipped (only checking)"
elif yes "Play 4 songs as a test? Takes a minute: don't touch the mouse or keyboard."; then
  if "$PY" tools/mac_check.py --allow-clicking; then
    checked=1
    ok "Music, searching and clicking all work"
  else
    bad "Some songs didn't start."
    stop "Send mac_check.txt (in this folder) to whoever gave you Songster: it tells why."
  fi
else
  warn "Skipped. Run it later with:  \"\$(cat .python_path)\" tools/mac_check.py --allow-clicking"
fi

echo
if [ -n "$checked" ] && [ "$level" = 0 ]; then
  echo "${G}${B}Songster should work on this Mac:${N} its tests pass, and songs started for real."
elif [ -n "$checked" ]; then
  echo "${G}${B}Songster should work on this Mac:${N} its tests pass and songs started for real,"
  echo "  though this macOS and Music weren't tested before."
else
  echo "${Y}${B}Songster is set up,${N} and its tests pass. Songs weren't tried for real yet."
fi
echo "  To play: double-click Songster.command in this folder, or run ./Songster.command"
echo "  - The first time, macOS may ask whether Python may accept incoming connections:"
echo "    choose Allow, so phones can join."
echo "  - Open the page it shows on the TV or this Mac; players scan the QR code with"
echo "    their phones (same Wi-Fi)."
echo "  - Stop with Ctrl + C in Terminal. An unfinished game is kept."
echo "  - To get a newer Songster later: press Update now on Songster's start page"
if [ -n "$SONGSTER_FROM_START" ]; then
  exit 0  # Songster.command started this, and starts Songster next
fi
if yes "Start Songster now?"; then
  exec ./Songster.command
fi
