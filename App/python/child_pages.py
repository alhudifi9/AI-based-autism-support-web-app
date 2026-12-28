"""The children page: "My children" for a parent, "Children" (every child) for the admin.

Address: http://127.0.0.1:5000/parent/children. It is the first page after a parent logs in.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for

import ai_scoring
import children
import users
from children import the_learner
from database import get_db
from security import admin_required, calm_page, close_parent_area, current_user, is_admin, parent_required
from texts import current_lang

bp = Blueprint("children", __name__, url_prefix="/parent/children")

# Pages about one child. Without a child they cannot show anything (see need_a_child below).
ONE_CHILD_PAGES = ("learner.home", "learner.board", "learner.board_tap", "learner.play", "learner.matching",
                   "learner.odd_one_out", "learner.listen", "learner.memory", "learner.answer", "learner.easier",
                   "parent.dashboard", "parent.insights_report", "parent.reset", "parent.profile", "parent.board_settings",
                   "parent.add_card", "parent.delete_card", "parent.data", "parent.what_if")


def need_a_child():
    """Runs before every page: an account with no child yet goes to the children page instead of an error."""
    if request.endpoint not in ONE_CHILD_PAGES or the_learner() is not None:
        return None
    user = current_user()
    if user is not None and user["role"] == "child":
        return calm_page(403, "Your account has no child profile yet. Ask the admin.")
    flash("Add a child first.")
    return redirect(url_for("children.child_list"))


@bp.route("")
@parent_required
def child_list():
    db = get_db()
    summary = {row["learner_id"]: row for row in db.execute(
        "SELECT learner_id, COUNT(*) AS answers, MAX(timestamp) AS last_played FROM attempts GROUP BY learner_id")}
    stars = {}
    for row in db.execute("SELECT learner_id, elo_rating FROM skill_ratings WHERE attempt_count > 0"):
        stars[row["learner_id"]] = stars.get(row["learner_id"], 0) + ai_scoring.stars_for_rating(row["elo_rating"])
    chosen = the_learner()
    return render_template("19_children.html", lang=current_lang(), children=children.my_children(), summary=summary,
                           stars=stars, chosen_id=chosen["learner_id"] if chosen else None,
                           parents=users.list_parents(db) if is_admin() else [])


@bp.post("/add")
@parent_required
def add():
    try:
        child = children.add_child(request.form.get("display_name", ""))
        flash(f"{child['display_name']} was added.")
    except users.UserError as problem:
        flash(f"The child was not added: {problem}")
    return redirect(url_for("children.child_list"))


@bp.post("/<int:learner_id>/open")
@parent_required
def open_child(learner_id):
    """Choose this child, then open the child's screens (this closes the parent area) or the progress pages."""
    try:
        children.choose_child(learner_id)
    except users.UserError:
        return calm_page(403, "This child is not in your list.")
    if request.form.get("go") == "screens":
        close_parent_area()
        return redirect(url_for("learner.home"))
    return redirect(url_for("parent.dashboard"))


@bp.post("/<int:learner_id>/parent")
@admin_required
@parent_required
def change_parent(learner_id):
    try:
        children.set_parent(learner_id, request.form.get("parent_id", type=int))
        flash("The parent was saved.")
    except users.UserError as problem:
        flash(f"The parent was not saved: {problem}")
    return redirect(url_for("children.child_list"))


@bp.post("/<int:learner_id>/delete")
@admin_required
@parent_required
def delete(learner_id):
    try:
        name = children.delete_child(learner_id)
        flash(f"{name} was deleted. A copy of all data was saved first.")
    except users.UserError as problem:
        flash(f"The child was not deleted: {problem}")
    return redirect(url_for("children.child_list"))
