"""The Users page (admin only): approve, see, add, change and delete the accounts in the table "users".

Address: http://127.0.0.1:5000/parent/users (it opens after logging in with an admin account).
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for

import users
from children import my_children
from database import get_db
from security import admin_required, current_user, parent_required
from texts import current_lang

bp = Blueprint("users", __name__, url_prefix="/parent/users")


@bp.route("")
@admin_required
@parent_required
def user_list():
    return render_template("17_user_accounts.html", lang=current_lang(), accounts=users.list_users(get_db()),
                           waiting=users.list_waiting(get_db()), approved_roles=users.APPROVED_ROLES,
                           roles=users.ROLES, children=my_children(), me=current_user()["user_id"])


@bp.post("/add")
@admin_required
@parent_required
def add():
    form = request.form
    try:
        user_id = users.add_user(get_db(), form.get("username", ""), form.get("password", ""), form.get("role", ""))
        users.link_child(get_db(), user_id, form.get("learner_id", type=int))
        flash(f"The account \"{form.get('username', '').strip()}\" was added.")
    except users.UserError as problem:
        flash(f"The account was not added: {problem}")
    return redirect(url_for("users.user_list"))


@bp.post("/<int:user_id>/approve")
@admin_required
@parent_required
def approve(user_id):
    """A registered account can log in from now on (to refuse it, the admin deletes it)."""
    try:
        name = users.approve_user(get_db(), user_id, request.form.get("role", ""))
        users.link_child(get_db(), user_id, request.form.get("learner_id", type=int))
        flash(f"The account \"{name}\" was approved.")
    except users.UserError as problem:
        flash(f"The account was not approved: {problem}")
    return redirect(url_for("users.user_list"))


@bp.post("/<int:user_id>/change")
@admin_required
@parent_required
def change(user_id):
    form = request.form
    try:
        users.change_user(get_db(), user_id, form.get("role", ""), form.get("is_active") == "1",
                          form.get("new_password", ""), current_user()["user_id"])
        if "learner_id" in form or form.get("role") != "child":
            users.link_child(get_db(), user_id, form.get("learner_id", type=int))
        flash("The account was saved.")
    except users.UserError as problem:
        flash(f"The account was not saved: {problem}")
    return redirect(url_for("users.user_list"))


@bp.post("/<int:user_id>/delete")
@admin_required
@parent_required
def delete(user_id):
    try:
        name = users.delete_user(get_db(), user_id, current_user()["user_id"])
        flash(f"The account \"{name}\" was deleted.")
    except users.UserError as problem:
        flash(f"The account was not deleted: {problem}")
    return redirect(url_for("users.user_list"))
