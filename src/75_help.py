
# ---------- the start page's "Help and updates" ----------
# On the computer only, never on phones (ON_MAC_ONLY). Slow jobs run in threads of their own:
# do() holds LOCK, so a job under it would stop the game for everybody.

REPORT_TO = ""  # the address for reports, an alias that the user gives: only here, nowhere else
HELP = {"report": {"busy": False, "zip": "", "error": ""}}


def helper_script(name):
    """One of Songster's own scripts beside songster.py, loaded as a module."""
    import importlib.util
    path = os.path.join(HERE, name + ".py")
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


def email_report():
    """A new message with a subject and text; the file is shown beside it to drag in. An
    email link can't hold a file, and Songster sends nothing: the player presses Send."""
    path = report_file()
    name = os.path.basename(path)
    body = ("Hello,\n\nHere is a report from Songster. The file is %s: it is in the folder "
            "that opened beside this message. Please drag it into this message.\n\n" % name)
    OPEN["it"]("mailto:%s?subject=%s&body=%s" % (
        REPORT_TO, urllib.parse.quote(name[:-4]), urllib.parse.quote(body)))
    OPEN["it"](path, reveal=True)


def help_info():
    """What the start page shows: never whole paths, which hold the user's name."""
    r = HELP["report"]
    return {"report": {"busy": r["busy"], "error": r["error"],
                       "zip": os.path.basename(r["zip"]) if r["zip"] else ""}}
