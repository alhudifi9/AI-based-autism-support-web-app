"""AI-Based Autism Support Web Application - main file: settings, page groups and starting the server.

Start with:   python app.py        (or double-click Start_App.bat on Windows)
Then open:    http://127.0.0.1:5000 on this computer, or the Wi-Fi address shown, on a tablet or phone.
Log in with:  the admin name and password in App/.env (default: admin / admin123).
"""
import logging
import secrets
import socket
import sys
import threading
import webbrowser
from datetime import timedelta
from pathlib import Path

import flask.cli
from flask import Flask, render_template

# All Python files of the application are in the python/ folder.
sys.path.insert(0, str(Path(__file__).resolve().parent / "python"))
import child_pages  # noqa: E402
import database  # noqa: E402
import games  # noqa: E402
import learner_pages  # noqa: E402
import login_page  # noqa: E402
import parent_pages  # noqa: E402
import texts  # noqa: E402
import settings  # noqa: E402
import student_pages  # noqa: E402
import user_pages  # noqa: E402
import users  # noqa: E402
from children import my_children, the_learner  # noqa: E402
from security import (block_page_sources, block_pages_turned_off, check_csrf, check_user_level, csrf_token,  # noqa: E402
                      current_user, is_admin, require_login)

PORT = 5000


def load_secret_key():
    """A random key that signs the session cookie. Created once and kept in instance/."""
    key_file = database.BASE_DIR / "instance" / "secret_key.txt"
    key_file.parent.mkdir(exist_ok=True)
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32), encoding="utf-8")
    return key_file.read_text(encoding="utf-8").strip()


def create_app(test_settings=None):
    # website/ holds the HTML pages; each page has its own CSS and script inside
    app = Flask(__name__, template_folder="website", static_folder="website")
    app.config.update(
        SECRET_KEY=load_secret_key(),
        DATABASE=str(database.DATABASE_PATH),
        DEMO_DATA=True,                          # the child's profile, picture cards and games on the first run
        CSRF_ENABLED=True,
        TEMPLATES_AUTO_RELOAD=True,              # a saved HTML page shows after F5, with no restart
        LOGIN_REQUIRED=True,                     # the login page opens first (accounts in the table users)
        ENV_FILE=str(settings.ENV_FILE),         # the settings file: main admin account and page switches
        SESSION_COOKIE_HTTPONLY=True,            # the session cookie is hidden from JavaScript
        SESSION_COOKIE_SAMESITE="Lax",           # and is not sent from other websites
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    app.config.update(test_settings or {})
    database.setup_database(app.config["DATABASE"], app.config["DEMO_DATA"])
    database.backup_database(app.config["DATABASE"])

    app.teardown_appcontext(database.close_db)
    app.before_request(check_csrf)
    app.before_request(block_page_sources)       # the HTML files are never sent as source code
    app.before_request(require_login)
    app.before_request(check_user_level)         # a child account cannot open the parent area
    app.before_request(block_pages_turned_off)   # pages switched off in App/.env
    app.before_request(child_pages.need_a_child)   # an account without a child adds one first
    app.register_blueprint(login_page.bp)
    app.register_blueprint(learner_pages.bp)
    app.register_blueprint(parent_pages.bp)
    app.register_blueprint(child_pages.bp)      # My children (parent) / Children (admin)
    app.register_blueprint(user_pages.bp)       # the Users page (admin only)
    app.register_blueprint(student_pages.bp)    # practice pages for students (App/python/student_pages.py)
    app.jinja_env.globals.update(csrf_token=csrf_token, t=texts.t, picture=games.picture, levels_of=games.levels_of, pick=texts.pick, SKILL_TITLES=texts.SKILL_TITLES,
                                 SKILL_NAMES=texts.SKILL_NAMES, CATEGORY_NAMES=texts.CATEGORY_NAMES,
                                 digits=texts.arabic_digits, current_user=current_user, is_admin=is_admin,
                                 the_child=the_learner, child_count=lambda: len(my_children()),
                                 waiting_count=lambda: len(users.list_waiting(database.get_db())))

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("11_error_page.html", code=404, lang="en", message="This page does not exist."), 404

    return app


def wifi_address():
    """The address that tablets and phones on the same Wi-Fi use to open the application."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no data is sent; this only finds the local network address
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    application = create_app()
    # A quiet window: only these lines, and the details of an error if one happens
    logging.getLogger("werkzeug").setLevel(logging.ERROR)     # no line for every page and picture loaded
    flask.cli.show_server_banner = lambda *args, **kwargs: None
    print("\n  The app is running.")
    print(f"  Open:          http://127.0.0.1:{PORT}")
    print(f"  Tablet/phone:  http://{wifi_address()}:{PORT}  (same Wi-Fi)")
    print("  Settings:      App\\.env")
    print("  To stop:       close this window\n")
    if "--open-browser" in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    application.run(host="0.0.0.0", port=PORT, debug=False, load_dotenv=False)   # App/.env is read by settings.py
