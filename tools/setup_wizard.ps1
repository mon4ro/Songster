# Songster setup wizard for Windows. Start it with setup_wizard.bat (double-click it).
#
# It checks this PC one step at a time and says exactly what to do when something is
# missing. Running it again is always safe: steps that are already done are skipped.
# (Plain ASCII on purpose: Windows PowerShell 5 reads files without a BOM as ANSI.)

param([switch]$Check, [switch]$FromStart)  # only look; started by Songster.bat
$Root = Split-Path -Parent $PSScriptRoot  # the Songster folder: this is in tools\
Set-Location -LiteralPath $Root

function Step($text) { Write-Host ""; Write-Host $text -ForegroundColor White }
function Ok($text) { Write-Host "  [ok] $text" -ForegroundColor Green }
function Warn($text) { Write-Host "  [!]  $text" -ForegroundColor Yellow }
function Bad($text) { Write-Host "  [x]  $text" -ForegroundColor Red }
function Say($text) { Write-Host "       $text" }
function WaitEnter($text) { if (-not $Check) { [void](Read-Host "       $text Then press Enter") } }
function Yes($text) {
    if ($Check) { return $false }
    $a = Read-Host "       $text (y/n)"
    return $a -match '^[yYkK]'
}
function Stop-Setup($text) {
    Write-Host ""
    Write-Host "  Setup stopped: $text" -ForegroundColor Red
    Write-Host "  When that is sorted, run setup_wizard.bat again. Nothing is lost."
    if (Test-Path -LiteralPath "tools\songster_report.bat") { Write-Host "  If you need help: double-click songster_report.bat in the tools folder, and send the file it makes." }
    exit 1
}

Write-Host "Songster setup" -ForegroundColor White
Write-Host "This takes about 5 minutes. Read each step; it tells you if you need to do something."

# ---------------------------------------------------------------- 1. this PC
Step "1/6  This PC"
if ($env:OS -ne "Windows_NT") { Stop-Setup "This wizard is for Windows. On a Mac, use setup_wizard.command." }
Ok ("Windows " + [Environment]::OSVersion.Version.ToString())
if (-not (Test-Path -LiteralPath "songster.py")) { Stop-Setup "songster.py is missing. Keep the tools folder in the Songster folder." }
# Files from a download or a zip are marked, and Windows then warns before running them.
if (-not $Check) {
    Get-ChildItem -LiteralPath . -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue
    Ok "Songster's files are allowed to run"
}

# ---------------------------------------------------------------- 2. Python
Step "2/6  Python 3.10 or newer"
function Test-Python($exe) {
    if (-not $exe -or -not (Test-Path -LiteralPath $exe)) { return $false }
    & $exe -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>$null
    return $LASTEXITCODE -eq 0
}
function Find-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $exe = & py -3 -c "import sys; print(sys.executable)" 2>$null
        $exe = "$exe".Trim()
        if ($LASTEXITCODE -eq 0 -and (Test-Python $exe)) { return $exe }
    }
    foreach ($name in "python3", "python") {
        $c = Get-Command $name -ErrorAction SilentlyContinue
        # The "python" in WindowsApps only opens the Microsoft Store: not a real Python.
        if ($c -and $c.Source -notlike "*WindowsApps*" -and (Test-Python $c.Source)) { return $c.Source }
    }
    $places = @("$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe")
    foreach ($p in $places) {
        $found = Get-ChildItem -Path $p -ErrorAction SilentlyContinue | Sort-Object FullName -Descending
        foreach ($f in $found) { if (Test-Python $f.FullName) { return $f.FullName } }
    }
    return $null
}
$py = Find-Python
while (-not $py) {
    Bad "Not found."
    if ($Check) { Stop-Setup "Python 3.10 or newer is needed." }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Say "Installing Python 3.13 for this user (a few minutes)..."
        winget install --id Python.Python.3.13 --exact --scope user --silent --accept-package-agreements --accept-source-agreements
    } else {
        Say "1. A web page opens: python.org's downloads for Windows."
        Say "2. Download the newest Python 3.13 (or newer) Windows installer (64-bit)."
        Say "3. Open it, tick 'Add python.exe to PATH', and click Install Now."
        Start-Process "https://www.python.org/downloads/windows/"
        WaitEnter "When the installer says it's done:"
    }
    $py = Find-Python
    if (-not $py -and -not (Yes "Python still isn't found. Try again?")) { Stop-Setup "Python 3.10 or newer is needed." }
}
Ok ((& $py --version) + " at $py")
if (-not $Check) {
    # The short form of the path has no letters like a or o with dots, which a .bat can't read.
    $short = $py
    try { $short = (New-Object -ComObject Scripting.FileSystemObject).GetFile($py).ShortPath } catch { }
    [IO.File]::WriteAllText((Join-Path $Root ".python_path"), $short)  # for Songster.bat
}
& $py -c "import urllib.request; urllib.request.urlopen('https://pypi.org', timeout=15)" 2>$null
if ($LASTEXITCODE -ne 0) { Stop-Setup "Python can't reach the internet. Check the connection and try again." }
Ok "Python can use the internet"

# ---------------------------------------------------------------- 2b. Songster's own tests
Step "     Songster's own tests"
Say "Over 400 small tests of the game's rules, songs, pages and saving (about 15 s)..."
New-Item -ItemType Directory -Force -Path data | Out-Null
& $py tests\run.py *> data\setup_tests.txt
$last = (Get-Content -LiteralPath data\setup_tests.txt -Tail 1)
# A failure is reported, but doesn't stop the setup.
if ($LASTEXITCODE -eq 0) { Ok $last } else {
    Warn $last
    Say "Send data\setup_tests.txt to whoever gave you Songster."
}

# ---------------------------------------------------------------- 3. media controls
Step "3/6  The parts that find and play songs in Spotify"
# All of them, not only the folder: the first version of this wizard left one out.
$parts = "lib\comtypes", "lib\winrt\windows\media\control", "lib\winrt\windows\foundation\collections"
$have = -not ($parts | Where-Object { -not (Test-Path -LiteralPath $_) })
if ($have) { Ok "Already installed" }
elseif ($Check) { Bad "Not installed yet" }
else {
    Say "Downloading them into the lib folder..."
    & $py -m pip install --quiet --disable-pip-version-check --upgrade --target lib winrt-runtime winrt-Windows.Media.Control winrt-Windows.Foundation winrt-Windows.Foundation.Collections comtypes
    if ($LASTEXITCODE -ne 0) { Stop-Setup "The download didn't work. Check the internet connection." }
    Ok "Installed"
}

# ---------------------------------------------------------------- 4. Spotify
Step "4/6  Spotify"
function Find-Spotify {
    if (Test-Path -LiteralPath "$env:APPDATA\Spotify\Spotify.exe") { return "installed from spotify.com" }
    if (Get-AppxPackage -Name "SpotifyAB.SpotifyMusic" -ErrorAction SilentlyContinue) { return "from the Microsoft Store" }
    return $null
}
$spotify = Find-Spotify
while (-not $spotify) {
    Bad "The Spotify app isn't installed."
    if ($Check) { Stop-Setup "Songster plays music in the Spotify app." }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Say "Installing Spotify..."
        winget install --id Spotify.Spotify --exact --silent --accept-package-agreements --accept-source-agreements
    } else {
        Start-Process "https://www.spotify.com/download/windows/"
        WaitEnter "Install Spotify from the page that opened."
    }
    $spotify = Find-Spotify
    if (-not $spotify -and -not (Yes "Spotify still isn't found. Try again?")) { Stop-Setup "Songster plays music in the Spotify app." }
}
Ok "Spotify app ($spotify)"
if (-not $Check) {
    if (-not (Get-Process -Name Spotify -ErrorAction SilentlyContinue)) { Start-Process "spotify:" }
    Say "Songster plays songs in the Spotify app, so it must be open and signed in to an"
    Say "account with Spotify Premium."
    WaitEnter "When Spotify is open and signed in:"
    Ok "Spotify"
}

# ---------------------------------------------------------------- 5. the firewall
Step "5/6  Phones on the same Wi-Fi"
Say "The first time Songster starts, Windows asks whether Python may use the network."
Say "Tick 'Private networks' and choose Allow access, or the phones can't join."
$net = Get-NetConnectionProfile -ErrorAction SilentlyContinue | Select-Object -First 1
if ($net -and "$($net.NetworkCategory)" -eq "Public") {
    Warn "This Wi-Fi is set as a public network, so Windows keeps phones out."
    Say "Change it: Settings > Network & internet > Wi-Fi > this network > Private network."
} else {
    Ok "Network"
}

# ---------------------------------------------------------------- 6. a real test
Step "6/6  A real test"
if ($Check) {
    Ok "Skipped (only checking)"
} elseif (Yes "Play a few songs in Spotify for some seconds each? About a minute. Pause Spotify first.") {
    & $py tools\spotify_check.py --allow-playing
    if ($LASTEXITCODE -eq 0) { Ok "Songs play in Spotify" } else {
        Warn "Something didn't work. Send data\spotify_check.txt to whoever gave you Songster."
    }
} else {
    Warn "Skipped. Run it later with: py tools\spotify_check.py --allow-playing"
}

Write-Host ""
Write-Host "Songster is ready." -ForegroundColor Green
Write-Host "  To play: double-click Songster.bat in this folder."
Write-Host "  - Open the page it shows on the TV or this PC; players scan the QR code with"
Write-Host "    their phones (same Wi-Fi)."
Write-Host "  - Stop with Ctrl + C in its window. An unfinished game is kept."
if (-not $FromStart -and (Yes "Start Songster now?")) { Start-Process -FilePath (Join-Path $Root "Songster.bat") }
