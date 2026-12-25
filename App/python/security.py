"""Login, user levels, parent area check and form protection (report Section 5.3.8).

  - The login page checks the name and password against the table "users" (python/users.py). The main admin
    account is the one in App/.env (APP_USERNAME / APP_PASSWORD, default user / user).
  - The level of the account decides what it can open: a child account sees only the child's screens, a parent
    account also the parent area, and an admin account also the Users page.
  - The parent area asks a second password, so a child does not change settings on a tablet that a parent left
    logged in. There is no default: the parent chooses a strong one the first time, and only its hash is saved.
    PARENT_PASSWORD in App/.env is for a forgotten password: a strong value there is used instead.
  - A page whose PAGE_... switch is 0 in App/.env is turned off.
"""
import secrets
import time
from functools import wraps

from flask import abort, current_app, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

import users
from database import get_db
from settings import pages_turned_off, read_settings

PARENT_TIMEOUT_MIN = 30          # the parent area closes after 30 minutes without activity
OPEN_WITHOUT_LOGIN = ("login.login", "login.register", "static")   # these open before logging in
PARENT_PAGES = "/parent"         # child accounts cannot open these addresses


def setting(name):
    """One value from App/.env (read again each time, so a change works without restarting the app)."""
    return read_settings(current_app.config["ENV_FILE"])[name]


def same_text(typed, expected):
    """Compares two texts in constant time (bytes, so Arabic letters also work)."""
    return secrets.compare_digest(typed.encode("utf-8"), expected.encode("utf-8"))


def calm_page(code, message):
    return render_template("11_error_page.html", code=code, lang="en", message=message), code


# ===== LOGIN PAGE (the first screen) =====
def check_login(username: str, password: str) -> bool:
    """The name ignores capitals and spaces around it; the password must match exactly."""
    db = get_db()
    users.sync_main_account(db, setting("APP_USERNAME"), setting("APP_PASSWORD"))   # App/.env may have changed
    user = users.find_by_name(db, username)
    if not users.password_matches(user, password.strip()):
        return False
    open_session(user["user_id"])
    return True


def open_session(user_id: int) -> None:
    session.clear()                                    # a new session for the new account
    session["user_id"] = user_id
    users.record_login(get_db(), user_id)


def register_account(email: str, username: str, password: str, password_again: str) -> None:
    """Add the account and log it in. Raises users.UserError with a message when a value is not right."""
    db = get_db()
    # First, so nobody can register the name of the main admin account before its first login
    users.sync_main_account(db, setting("APP_USERNAME"), setting("APP_PASSWORD"))
    open_session(users.register(db, email, username, password, password_again))


def register_is_on() -> bool:
    return "/register" not in pages_turned_off(current_app.config["ENV_FILE"])


def current_user():
    """The account that is logged in, read again on every page (so a change on the Users page works at once)."""
    if "user" not in g:
        user_id = session.get("user_id")
        user = users.find_by_id(get_db(), user_id) if user_id is not None else None
        if user is not None and not user["is_active"]:
            user = None
        if user is None:
            session.pop("user_id", None)               # a deleted or turned-off account is logged out
        g.user = user
    return g.user


def is_logged_in():
    return current_user() is not None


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
        return calm_page(403, "This page is for parents.")
    return None


def admin_required(view):
    """Page decorator: only an admin account opens the page (the Users page)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None or user["role"] != "admin":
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


# ===== PARENT AREA =====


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


def check_parent_password(typed: str) -> bool:
    """Spaces around the password do not matter; capital letters do."""
    typed, from_env = typed.strip(), setting("PARENT_PASSWORD")
    if users.is_strong(from_env):
        is_right = same_text(typed, from_env)
    else:
        saved = users.parent_password_hash(get_db())
        is_right = bool(saved) and check_password_hash(saved, typed)
    if is_right:
        open_parent_area()
    return is_right


def parent_password_is_set() -> bool:
    """A weak PARENT_PASSWORD in App/.env (for example an old "admin") does not count."""
    return users.is_strong(setting("PARENT_PASSWORD")) or bool(users.parent_password_hash(get_db()))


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
    """Page decorator: parent pages first ask the parent password."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not parent_is_in():
            return redirect(url_for("parent.check", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def close_parent_area():
    session.pop("parent_since", None)
