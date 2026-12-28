"""The login page (the first screen of the app) and the Create account page (/register).

Everyone logs in here with their own name and password. The main admin account is in App/.env (default admin / admin123);
every other account is in the table "users".
"""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from security import check_login, current_user, is_admin, is_logged_in, parent_area_is_on, register_account, register_is_on
from users import UserError

bp = Blueprint("login", __name__)


def first_page():
    """The first page after logging in: Users for an admin, My children for a parent, the home page for a child."""
    if not parent_area_is_on() or current_user()["role"] == "child":
        return url_for("learner.home")
    return url_for("users.user_list" if is_admin() else "children.child_list")


def safe_next_page():
    """After logging in, go back to the page that was asked for, but only a page of this app."""
    next_page = request.args.get("next", "")
    is_own_page = next_page.startswith("/") and not next_page.startswith("//") and next_page.isprintable()
    return next_page if is_own_page and next_page not in ("/", url_for("login.login")) else first_page()


@bp.route("/login", methods=["GET", "POST"])
def login():
    if is_logged_in():
        return redirect(safe_next_page())
    if request.method == "POST":
        try:
            check_login(request.form.get("username", ""), request.form.get("password", ""))
            return redirect(safe_next_page())
        except UserError as problem:
            flash(str(problem))
    return render_template("15_login.html", lang="en", can_register=register_is_on())


@bp.route("/register", methods=["GET", "POST"])
def register():
    """Create account: email, name and password. The new account waits until an admin approves it."""
    if is_logged_in():
        return redirect(first_page())
    form = request.form
    if request.method == "POST":
        try:
            register_account(form.get("email", ""), form.get("username", ""), form.get("password", ""),
                             form.get("password_again", ""))
            flash("Your account was sent to the admin. You can log in after the admin approves it.", "good")
            return redirect(url_for("login.login"))
        except UserError as problem:
            flash(str(problem))
    return render_template("18_register.html", lang="en", email=form.get("email", ""), username=form.get("username", ""))


@bp.route("/logout")
def logout():
    session.clear()                                   # also closes the parent or admin area
    return redirect(url_for("login.login"))
