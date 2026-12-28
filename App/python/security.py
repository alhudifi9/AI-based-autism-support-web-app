"""Login, user levels, the lock of the parent and admin areas, and form protection (report Section 4.10).

  - The login page checks the name and password against the table "users" (python/users.py). The main admin
    account is the one in App/.env (APP_USERNAME / APP_PASSWORD, default admin / admin123).
  - A new account from the Create account page cannot log in until an admin approves it on the Users page.
  - The level of the account decides what it can open: a child account sees only the child's screens, a parent
    account also the parent area with their own children (python/children.py), and only an admin account opens the
    pages marked with @admin_required (users, giving a child to a parent, deleting a child, adding and deleting
    cards, reset, export, retraining and the practice page with the tables). A parent is not an admin.
  - Logging in opens the area of the account (parent area or admin area). It locks when the child's screens open and
    after 30 minutes, so a child cannot change settings on a tablet that a parent left logged in. To open it again,
    the person types their own login password. There is no shared password, so nobody needs the admin's password.
  - After 5 wrong passwords for one name, that device waits one minute.
  - A page whose PAGE_... switch is 0 in App/.env is turned off.
No page of the website can change the code or App/.env: that needs the project folder on this computer.
"""
import secrets
import threading
import time
from functools import wraps

from flask import abort, current_app, g, redirect, render_template, request, session, url_for

import users
from database import get_db
from settings import pages_turned_off, read_settings

PARENT_TIMEOUT_MIN = 30          # the area locks after 30 minutes without activity
OPEN_WITHOUT_LOGIN = ("login.login", "login.register", "static")   # these open before logging in
PARENT_PAGES = "/parent"         # child accounts cannot open these addresses
MAX_WRONG_LOGINS = 5             # wrong passwords for one name on one device ...
LOGIN_WAIT_SECONDS = 60          # ... before that device waits this long
LOGIN_LOCK = threading.Lock()    # wrong passwords are counted one at a time, also when many arrive together
PUBLIC_FILES = (".css", ".js", ".svg", ".woff2", ".txt", ".png", ".jpg")   # files of website/ a browser may load


def setting(name):
    """One value from App/.env (read again each time, so a change works without restarting the app)."""
    return read_settings(current_app.config["ENV_FILE"])[name]


def calm_page(code, message):
    return render_template("11_error_page.html", code=code, lang="en", message=message), code


# ===== LOGIN PAGE (the first screen) =====
def check_login(username: str, password: str) -> None:
    """Log in, or raise users.UserError with a message. The name ignores capitals; the password must match exactly."""
    db = get_db()
    users.sync_main_account(db, setting("APP_USERNAME"), setting("APP_PASSWORD"))   # App/.env may have changed
    user = users.find_by_name(db, username)
    if not password_is_right(user, username, password):
        raise users.UserError("The name or the password is not right. Try again.")
    if not user["is_approved"]:                        # said only after the right password
        raise users.UserError("Your account is waiting for the admin to approve it.")
    open_session(user)


def password_is_right(user, username: str, password: str) -> bool:
    """Check one password. After 5 wrong ones for a name, this device waits one minute (raises users.UserError)."""
    with LOGIN_LOCK:
        wrong = wrong_logins(username)
        if len(wrong) >= MAX_WRONG_LOGINS:
            raise users.UserError("Too many wrong passwords. Wait one minute and try again.")
        wrong.append(time.time())                      # counted before the check, removed after a right password
    is_right = users.password_matches(user, password.strip())
    if is_right:
        wrong.clear()
    return is_right


def wrong_logins(username: str) -> list:
    """The times of the last wrong passwords for this name on this device (kept in memory, for one minute)."""
    everyone = current_app.extensions.setdefault("wrong_logins", {})
    oldest = time.time() - LOGIN_WAIT_SECONDS
    for key in [key for key, times in everyone.items() if not times or times[-1] < oldest]:
        everyone.pop(key, None)                        # forget the old ones
    return everyone.setdefault((request.remote_addr, username.strip().lower()), [])


def open_session(user) -> None:
    session.clear()                                    # a new session for the new account
    session["user_id"] = user["user_id"]
    session["stamp"] = users.password_stamp(user)      # ties the session to this account and this password
    g.pop("user", None)                                # current_user() reads the new account
    if user["role"] != "child":
        open_parent_area()                             # the password was typed just now
    users.record_login(get_db(), user["user_id"])


def register_account(email: str, username: str, password: str, password_again: str) -> None:
    """Add the account; it waits for the admin. Raises users.UserError with a message when a value is not right."""
    db = get_db()
    # First, so nobody can register the name of the main admin account before its first login
    users.sync_main_account(db, setting("APP_USERNAME"), setting("APP_PASSWORD"))
    users.register(db, email, username, password, password_again)


def register_is_on() -> bool:
    return "/register" not in pages_turned_off(current_app.config["ENV_FILE"])


def parent_area_is_on() -> bool:
    return PARENT_PAGES not in pages_turned_off(current_app.config["ENV_FILE"])


def current_user():
    """The account that is logged in, read again on every page (so a change on the Users page works at once)."""
    if "user" not in g:
        user_id = session.get("user_id")
        user = users.find_by_id(get_db(), user_id) if user_id is not None else None
        if user is not None and not (user["is_active"] and user["is_approved"]
                                     and session.get("stamp") == users.password_stamp(user)):
            user = None
        if user is None:
            session.pop("user_id", None)               # deleted, turned off or new password: logged out
        g.user = user
    return g.user


def is_logged_in():
    return current_user() is not None


def is_admin():
    user = current_user()
    return user is not None and user["role"] == "admin"


def require_login():
    """Runs before every page: anyone who has not logged in is sent to the login page."""
    if not current_app.config.get("LOGIN_REQUIRED", True) or request.endpoint in OPEN_WITHOUT_LOGIN:
        return None
    if is_logged_in():
        return None
    if request.method == "GET":
        return redirect(url_for("login.login", next=request.path))
    abort(401)                                         # a game answer sent after logging out is refused


def check_user_level():
    """Runs before every page: a child account cannot open the parent area."""
    user = current_user()
    is_parent_page = request.path == PARENT_PAGES or request.path.startswith(PARENT_PAGES + "/")
    if user is not None and user["role"] == "child" and is_parent_page:
        return calm_page(403, "This page is for parents and the admin.")
    return None


def admin_required(view):
    """Page decorator: only an admin account opens the page; everyone else is refused by the server (403)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_admin():
            return calm_page(403, "This page is for the admin.")
        return view(*args, **kwargs)
    return wrapped


def block_pages_turned_off():
    """Runs before every page: a page switched off in App/.env (PAGE_...=0) shows "This page is turned off"."""
    path = request.path
    for address in pages_turned_off(current_app.config["ENV_FILE"]):
        if path == address or path.startswith(address + "/"):
            return calm_page(404, "This page is turned off.")
    return None


def block_page_sources():
    """Runs before every page: the HTML files in website/ are shown as pages, never sent as source code."""
    if request.endpoint == "static" and not request.path.lower().endswith(PUBLIC_FILES):
        return calm_page(404, "This page does not exist.")
    return None


# ===== FORM PROTECTION =====
def csrf_token():
    """A secret number placed in every form; a form without it is refused (stops fake forms from other sites)."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def check_csrf():
    if request.method != "POST" or not current_app.config.get("CSRF_ENABLED", True):
        return
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    expected = session.get("csrf", "")
    if not sent or not expected or not secrets.compare_digest(sent, expected):  # empty never counts as a match
        abort(400)


# ===== PARENT AREA AND ADMIN AREA (the same pages; the level decides what each account can do in them) =====
def unlock_area(password: str) -> bool:
    """Open the area again with the password of the account that is logged in."""
    user = current_user()
    if user is None or not password_is_right(user, user["username"], password):
        return False
    open_parent_area()
    return True


def open_parent_area() -> None:
    session["parent_since"] = time.time()


def parent_is_in():
    since = session.get("parent_since")
    if since is None or time.time() - since > PARENT_TIMEOUT_MIN * 60:
        session.pop("parent_since", None)
        return False
    session["parent_since"] = time.time()            # activity keeps the parent area open
    return True


def parent_required(view):
    """Page decorator: a page of the parent or admin area. When the area is locked, it first asks the password."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not parent_is_in():
            return redirect(url_for("parent.check", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def close_parent_area():
    session.pop("parent_since", None)
