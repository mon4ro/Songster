# ---------- phones ----------

def qr_svg(text):
    """A QR code (version 3, level L, up to 53 characters) as SVG."""
    data = text.encode()
    if len(data) > 53:
        return ""
    bits = "0100" + format(len(data), "08b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, 440 - len(bits))
    bits += "0" * (-len(bits) % 8)
    code = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    code += [236, 17] * 55
    code = code[:55]
    exp, log, x = [0] * 512, [0] * 256, 1  # arithmetic for the error correction
    for i in range(255):
        exp[i] = exp[i + 255] = x
        log[x] = i
        x = x << 1 ^ (285 if x > 127 else 0)
    gen = [1]
    for i in range(15):
        gen = [(exp[log[a] + i] if a else 0) ^ b for a, b in zip([0] + gen, gen + [0])]
    rest = code + [0] * 15
    for i in range(55):
        if rest[i]:
            f = log[rest[i]]
            for j, g in enumerate(gen):
                if g:
                    rest[i + j] ^= exp[log[g] + f]
    stream = "".join(format(b, "08b") for b in code + rest[55:]) + "0" * 7

    n = 29
    grid = [[None] * n for _ in range(n)]

    def square(row, col, size, dark):
        for r in range(row, row + size):
            for c in range(col, col + size):
                if 0 <= r < n and 0 <= c < n:
                    grid[r][c] = dark
    for r, c in ((0, 0), (0, n - 7), (n - 7, 0)):
        square(r - 1, c - 1, 9, 0)
        square(r, c, 7, 1)
        square(r + 1, c + 1, 5, 0)
        square(r + 2, c + 2, 3, 1)
    square(20, 20, 5, 1)
    square(21, 21, 3, 0)
    square(22, 22, 1, 1)
    for i in range(8, n - 8):
        grid[6][i] = grid[i][6] = 1 - i % 2
    grid[n - 8][8] = 1
    form = "111011111000100"  # level L, mask 0
    near = [(8, i) for i in (0, 1, 2, 3, 4, 5, 7, 8)] + [(i, 8) for i in (7, 5, 4, 3, 2, 1, 0)]
    far = [(n - 1 - i, 8) for i in range(7)] + [(8, n - 8 + i) for i in range(8)]
    for spots in (near, far):
        for (r, c), bit in zip(spots, form):
            grid[r][c] = int(bit)
    k, up = 0, True
    for right in (28, 26, 24, 22, 20, 18, 16, 14, 12, 10, 8, 5, 3, 1):
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for c in (right, right - 1):
                if grid[r][c] is None:
                    grid[r][c] = int(stream[k]) ^ ((r + c) % 2 == 0)
                    k += 1
        up = not up
    path = "".join("M%d %dh1v1h-1z" % (c + 4, r + 4)
                   for r in range(n) for c in range(n) if grid[r][c])
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 37 37" role="img" '
            'aria-label="QR code for joining"><path fill="#fff" d="M0 0h37v37H0z"/>'
            '<path fill="#000" d="%s"/></svg>' % path)


def lan_address():
    """This computer's address on the home network."""
    for port in ("en0", "en1") if sys.platform == "darwin" else ():
        try:
            found = subprocess.run(["ipconfig", "getifaddr", port], capture_output=True,
                                   text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            break
        if re.fullmatch(r"[\d.]+", found):
            return found
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # sends nothing
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def refresh_join(address=None):
    """The QR code follows this computer's address: it changes when the computer joins a
    Wi-Fi after Songster was started (it was 127.0.0.1 then, which no phone can reach).
    True if it changed."""
    address = address or lan_address()
    offline = address.startswith("127.")
    url = "http://%s:%d/p?k=%s" % (address, PORT, KEY)
    if url == JOIN.get("url") and offline == JOIN.get("offline"):
        return False
    JOIN.update(url=url, qr=qr_svg(url), offline=offline)
    log("network", "phones join at %s" % ("nothing: not on a network" if offline else address))
    return True


def watch_network(every=5):
    """Every few seconds: has the computer joined or changed a network?"""
    while True:
        time.sleep(every)
        try:
            with LOCK:
                if refresh_join():
                    changed()
        except Exception as e:  # the game goes on; the address is tried again
            log("network check failed", repr(e))


def phone_key():
    try:
        with open(KEY_FILE, encoding="utf-8") as f:
            key = f.read().strip()
        if re.fullmatch(r"[a-z2-9]{6}", key):
            return key
    except OSError:
        pass
    key = "".join(RNG.choices("abcdefghjkmnpqrstuvwxyz23456789", k=6))
    with open(KEY_FILE, "w", encoding="utf-8") as f:
        f.write(key)
    return key


