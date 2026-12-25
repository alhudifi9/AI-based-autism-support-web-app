"""Reads the settings file App/.env: the login name, the passwords and which pages are on or off.

The file is read again on every page, so a value changed in Notepad++ works without restarting the app.
"""
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# Pages that can be turned off in App/.env (1 = on, 0 = off). An address also covers the pages under it:
# "/play" turns off every game, "/parent" every parent page. The home page and the login page are always on.
PAGE_SWITCHES = {
    "PAGE_TALK": "/board",
    "PAGE_GAMES": "/play",
    "PAGE_PARENT": "/parent",
    "PAGE_CREDITS": "/credits",
    "PAGE_MY_PAGE": "/my-page",
    "PAGE_REGISTER": "/register",
}
DEFAULTS = {"APP_USERNAME": "user", "APP_PASSWORD": "user", "PARENT_PASSWORD": ""} | {
    name: "1" for name in PAGE_SWITCHES}

# Written only when App/.env is missing (for example if it was deleted by mistake)
DEFAULT_FILE_TEXT = "# Settings of the app. Change the text after the = sign, save, then press F5.\n" + "".join(
    f"{name}={value}\n" for name, value in DEFAULTS.items())


def read_settings(path=ENV_FILE):
    """Returns every setting. A missing or empty value falls back to its default, so nobody is locked out."""
    path = Path(path)
    if not path.exists():
        path.write_text(DEFAULT_FILE_TEXT, encoding="utf-8")
    values = dict(DEFAULTS)
    # utf-8-sig also accepts a file that Notepad saved "with BOM"
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name, value = name.strip().upper(), value.strip().strip('"').strip("'")
        if name in DEFAULTS and value:
            values[name] = value
    return values


def pages_turned_off(path=ENV_FILE):
    """The addresses whose switch is 0 in App/.env."""
    values = read_settings(path)
    return [address for name, address in PAGE_SWITCHES.items() if values[name] == "0"]
