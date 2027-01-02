
# ---------- the start page's "Help and updates" ----------
# On the computer only, never on phones (ON_MAC_ONLY). Slow jobs run in threads of their own:
# do() holds LOCK, so a job under it would stop the game for everybody.

REPORT_TO = ""  # the address for reports, an alias that the user gives: only here, nowhere else
HELP = {"report": {"busy": False, "zip": "", "error": ""},
        "update": {"checking": False, "newest": "", "news": [], "error": "", "checked": False,
                   "result": None, "updating": False}}
UPDATE_CODE = 75  # songster.py's exit code for start_songster.py: "update me, then start me again"


def stop_songster(code):
    """Stops Songster with this exit code. Replaced in the tests."""
    try:
        PLAYER.close()
    except (RuntimeError, OSError):
        pass
    os._exit(code)


EXIT = {"it": stop_songster}


def last_update():
    """How the update before this start went, from update_result.json: shown once."""
    for path in (os.path.join(DATA, "update_result.json"),  # an updater from before 3.0.0
                 os.path.join(HERE, "update_result.json")):  # wrote it here
        try:
            with open(path, encoding="utf-8") as f:
                result = json.load(f)
            os.remove(path)
            break
        except (OSError, ValueError):
            continue
    else:
        return None
    if not isinstance(result, dict):
        return None
    if result.get("ok") and result.get("before") == result.get("after"):
        return None
    news = result.get("news") if result.get("ok") else None  # of every version it brought
    return {"ok": bool(result.get("ok")), "version": RELEASE,
            "news": [str(line) for line in news] if isinstance(news, list) else [],
            "crashed": bool(result.get("crashed"))}


def helper_script(name):
    """One of Songster's own scripts beside songster.py, loaded as a module."""
    import importlib.util
    path = os.path.join(HERE, "tools", name + ".py")
    if not os.path.exists(path):
        raise Oops("%s.py is missing in Songster's folder. Update Songster, or set it up again."
                   % name)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def opener(target, reveal=False):
    """Opens a file, folder or link the way a double-click would; reveal: shows a file in
    its folder. Replaced in the tests, so that nothing opens on the computer that tests."""
    if sys.platform == "darwin":
        subprocess.run(["open"] + (["-R"] if reveal else []) + [target], capture_output=True,
                       timeout=30)
    elif sys.platform == "win32":
        if reveal:
            subprocess.run(["explorer", "/select,", target], capture_output=True, timeout=30)
        else:
            os.startfile(target)
    else:
        subprocess.run(["xdg-open", os.path.dirname(target) if reveal else target],
                       capture_output=True, timeout=30)


OPEN = {"it": opener}


def start_report(said):
    """Makes a report in a thread: the page shows when it's ready."""
    state = HELP["report"]
    if state["busy"]:
        raise Oops("A report is being made already.")
    module = helper_script("songster_report")
    state.update(busy=True, zip="", error="")
    said = str(said or "")[:4000]

    def work():
        try:
            _, packed = module.make_report(HERE, said=said)
            state["zip"] = packed
            log("report made", os.path.basename(packed))
        except Exception as e:  # the page tells; the game goes on
            state["error"] = "The report couldn't be made: %s" % (str(e) or repr(e))
            log("report failed", repr(e))
        finally:
            state["busy"] = False
            changed()
    threading.Thread(target=work, daemon=True).start()


def report_file():
    path = HELP["report"]["zip"]
    if not path or not os.path.exists(path):
        raise Oops("Make a report first.")
    return path


def show_report():
    OPEN["it"](report_file(), reveal=True)


def mail_app_handles_links(run=None):
    """Is Apple Mail the Mac's app for email links (also when none was chosen)?"""
    done = (run or subprocess.run)(["defaults", "read", "com.apple.LaunchServices/"
                           "com.apple.launchservices.secure", "LSHandlers"],
                          capture_output=True, text=True, timeout=10)
    found = re.search(r'LSHandlerRoleAll = "([^"]+)";\s*LSHandlerURLScheme = mailto;',
                      done.stdout or "")
    return not found or found.group(1).lower() == "com.apple.mail"


def as_text(value):
    """A string for AppleScript."""
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


def mail_on_mac(path, subject, body, run=None):
    """A new message in Apple Mail with the file in it. False if Mail isn't the email app or
    has no account: then the link and the folder are used."""
    run = run or subprocess.run
    if not mail_app_handles_links(run):
        return False
    accounts = run(["osascript", "-e", 'tell application "Mail" to count of accounts'],
                              capture_output=True, text=True, timeout=60)
    if accounts.returncode or not accounts.stdout.strip().isdigit() or not int(accounts.stdout):
        return False
    to = ("\n    make new to recipient at end of to recipients with properties {address:%s}"
          % as_text(REPORT_TO)) if REPORT_TO else ""
    script = """tell application "Mail"
  set m to make new outgoing message with properties {subject:%s, content:%s, visible:true}
  tell m%s
    make new attachment with properties {file name:(POSIX file %s)} at after the last paragraph
  end tell
  activate
end tell""" % (as_text(subject), as_text(body), to, as_text(path))
    done = run(["osascript", "-e", script], capture_output=True, text=True, timeout=60)
    return done.returncode == 0


def windows_mail_ready(reg=None):
    """Is there an email program that can take the file? Outlook that was never set up (it
    comes with Office) and no program at all would only show a confusing message."""
    if reg is None:
        import winreg as reg
    client = ""
    for root in (reg.HKEY_CURRENT_USER, reg.HKEY_LOCAL_MACHINE):  # the user's choice first
        with contextlib.suppress(OSError):
            client = client or str(reg.QueryValue(root, r"Software\Clients\Mail") or "")
    if client != "Microsoft Outlook":
        return bool(client)
    for place in [r"Software\Microsoft\Office\%s\Outlook\Profiles" % v for v in ("16.0", "15.0")] + [
            r"Software\Microsoft\Windows NT\CurrentVersion\Windows Messaging Subsystem\Profiles"]:
        with contextlib.suppress(OSError):
            with reg.OpenKey(reg.HKEY_CURRENT_USER, place) as key:
                if reg.QueryInfoKey(key)[0]:  # the key can be there with no profile in it
                    return True
    return False


def mail_on_windows(path, subject, body):
    """Simple MAPI: classic Outlook or Thunderbird opens a new message with the file in it.
    False where no such email program is set up (new Outlook, email in a browser)."""
    import ctypes
    from ctypes import wintypes

    class Recipient(ctypes.Structure):
        _fields_ = [("reserved", wintypes.ULONG), ("kind", wintypes.ULONG),
                    ("name", ctypes.c_char_p), ("address", ctypes.c_char_p),
                    ("id_size", wintypes.ULONG), ("id", ctypes.c_void_p)]

    class Attachment(ctypes.Structure):
        _fields_ = [("reserved", wintypes.ULONG), ("flags", wintypes.ULONG),
                    ("position", wintypes.ULONG), ("path", ctypes.c_char_p),
                    ("name", ctypes.c_char_p), ("kind", ctypes.c_void_p)]

    class Message(ctypes.Structure):
        _fields_ = [("reserved", wintypes.ULONG), ("subject", ctypes.c_char_p),
                    ("text", ctypes.c_char_p), ("kind", ctypes.c_char_p),
                    ("date", ctypes.c_char_p), ("thread", ctypes.c_char_p),
                    ("flags", wintypes.ULONG), ("sender", ctypes.c_void_p),
                    ("recipient_count", wintypes.ULONG), ("recipients", ctypes.c_void_p),
                    ("file_count", wintypes.ULONG), ("files", ctypes.c_void_p)]

    code = "mbcs"
    try:
        mapi = ctypes.windll.LoadLibrary("mapi32.dll")
        attachment = Attachment(0, 0, 0xFFFFFFFF, path.encode(code), os.path.basename(path).encode(code), None)
        to = Recipient(0, 1, REPORT_TO.encode(code), ("SMTP:" + REPORT_TO).encode(code), 0, None)
        message = Message(0, subject.encode(code, "replace"), body.encode(code, "replace"), None,
                          None, None, 0, None, 1 if REPORT_TO else 0,
                          ctypes.cast(ctypes.pointer(to), ctypes.c_void_p) if REPORT_TO else None,
                          1, ctypes.cast(ctypes.pointer(attachment), ctypes.c_void_p))
        MAPI_LOGON_UI, MAPI_DIALOG = 0x1, 0x8
        result = mapi.MAPISendMail(0, 0, ctypes.byref(message), MAPI_LOGON_UI | MAPI_DIALOG, 0)
    except (OSError, AttributeError, ValueError):
        return False
    return result in (0, 1)  # 0 sent or saved, 1 the player closed it: either way it opened


def mail_with_file(path, subject, body):
    """Opens a new message with the file in it where the computer's email program allows."""
    try:
        if sys.platform == "darwin":
            return mail_on_mac(path, subject, body)
        if sys.platform == "win32":
            return windows_mail_ready() and mail_on_windows(path, subject, body)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return False


MAIL = {"it": mail_with_file}


MAILING = {"open": False}


def email_report():
    """A new message with the report in it, where the email program lets Songster add it;
    otherwise with a subject and text, and the file shown beside it to drag in (an email
    link can't hold a file). Songster sends nothing: the player presses Send. In a thread:
    Outlook answers only when its window is closed, and the game goes on meanwhile."""
    path = report_file()
    if MAILING["open"]:
        raise Oops("The email is open already: look for its window behind the others.")
    MAILING["open"] = True

    def work():
        try:
            open_email(path)
        except Exception as e:  # the game goes on, and the button can be pressed again
            log("report email failed", repr(e))
        finally:
            MAILING["open"] = False
    threading.Thread(target=work, daemon=True).start()


def open_email(path):
    name = os.path.basename(path)
    subject = name[:-4]
    if MAIL["it"](path, subject, "Hello,\n\nHere is a report from Songster.\n\n"):
        log("report email", "opened with the file in it")
        return
    body = ("Hello,\n\nHere is a report from Songster. The file is %s: it is in the folder "
            "that opened beside this message. Please drag it into this message.\n\n" % name)
    OPEN["it"]("mailto:%s?subject=%s&body=%s" % (
        REPORT_TO, urllib.parse.quote(subject), urllib.parse.quote(body)))
    OPEN["it"](path, reveal=True)


def git_copy():
    """The developers' own copy: it is updated with git pull."""
    return os.path.isdir(os.path.join(HERE, ".git"))


def check_updates(pressed=False):
    """Asks GitHub for the newest release, in a thread. Without an answer it says nothing,
    unless "Check for updates" was pressed."""
    state = HELP["update"]
    if state["checking"]:
        return
    state.update(checking=True, error="")

    def work():
        try:
            u = helper_script("update_songster")
            have = u.installed(HERE)
            newest, tag = u.newest_release(u.TAGS, u.FEED)
            news = []
            if newest > have:
                try:
                    with urllib.request.urlopen(u.NOTES.format(tag=tag), timeout=30) as r:
                        news = u.news(r.read().decode("utf-8", "replace"), have, newest)
                except (OSError, ValueError):
                    news = ["(What's new couldn't be read from GitHub.)"]
            older = []
            if hasattr(u, "earlier_releases"):
                older = [u.shown(v) for v in u.earlier_releases(u.TAGS, u.FEED, have)]
            state.update(newest=u.shown(newest) if newest > have else "", news=news, checked=True,
                         have=u.shown(have) if have > (0, 0, 0) else "", older=older)
            log("update check", "newest %s, here %s" % (u.shown(newest), RELEASE))
        except (Oops, RuntimeError, OSError, ValueError) as e:
            state["error"] = "Couldn't check for updates." if pressed else ""
            log("update check failed", str(e))
        finally:
            state["checking"] = False
            changed()
    threading.Thread(target=work, daemon=True).start()


def go_back(version):
    """Back to an earlier release, chosen on the start page: as "Update now", but the
    updater is told which release to install (data/update_wanted.json)."""
    version = str(version or "")
    if version not in HELP["update"].get("older", []):
        raise Oops("Check for updates first, then choose the version to go back to.")
    if git_copy() or GAME and GAME.d["phase"] != "won" or os.environ.get("SONGSTER_STARTER") != "1":
        return update_now()  # says why not
    os.makedirs(DATA, exist_ok=True)
    write_json(os.path.join(DATA, "update_wanted.json"), {"version": version})
    log("update", "going back to %s" % version)
    update_now()


def update_now():
    """Under start_songster.py: Songster stops with UPDATE_CODE right after this answer, and
    the starter updates and starts it again. Started otherwise, it says how to update."""
    if git_copy():
        raise Oops("This is a git copy of Songster: update it with git pull.")
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first.")
    if os.environ.get("SONGSTER_STARTER") != "1":
        script = "update_songster.bat" if sys.platform == "win32" else "update_songster.command"
        raise Oops("To update: close Songster (Ctrl + C in its window), then double-click %s "
                   "in Songster's tools folder." % script)
    HELP["update"]["updating"] = True
    log("update", "Update now pressed: stopping for start_songster.py")

    def go():
        time.sleep(0.5)  # the answer reaches the page first
        history_back_on()
        EXIT["it"](UPDATE_CODE)
    threading.Thread(target=go, daemon=True).start()


def close_songster():
    """"Close Songster" at the bottom of the start page: the music stops, a game that is on
    stays saved for next time, and Songster ends as with Ctrl + C."""
    log("closed", "from the start page")
    if GAME:
        write_json(SAVE_FILE, GAME.d)

    def go():
        time.sleep(0.5)  # the answer reaches the page first
        history_back_on()
        EXIT["it"](0)
    threading.Thread(target=go, daemon=True).start()


def help_info():
    """What the start page shows: never whole paths, which hold the user's name."""
    r, u = HELP["report"], HELP["update"]
    return {"report": {"busy": r["busy"], "error": r["error"],
                       "zip": os.path.basename(r["zip"]) if r["zip"] else ""},
            "update": {"checking": u["checking"], "error": u["error"], "checked": u["checked"],
                       "older": u.get("older", []),
                       "newest": u["newest"], "news": u["news"],
                       "have": u.get("have") or RELEASE,  # the installed one, as updates see it
                       "git": git_copy(), "result": u["result"], "updating": u["updating"]},
            "sound": HELP.get("sound")}
