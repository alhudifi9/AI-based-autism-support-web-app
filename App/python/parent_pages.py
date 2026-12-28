"""Parent pages: the parent password, progress dashboard, AI insights report, child profile, board cards, AI model.

A parent account can look at the reports, change the child settings and show or hide cards. The routes marked with
@admin_required (reset, add and delete cards, export, retrain) work only for an admin account.
"""
import csv
import io

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, session, url_for

import ai_board
import ai_insights
import ai_model
import ai_scoring
import games
import users
from database import BASE_DIR, DATASET_DIR, SYMBOLS_DIR, get_db, reset_progress
from learner_pages import the_learner
from security import (admin_required, calm_page, check_parent_password, close_parent_area, is_admin, open_parent_area,
                      parent_is_in, parent_password_is_set, parent_required)
from texts import CATEGORY_NAMES, SKILL_TITLES, current_lang

bp = Blueprint("parent", __name__, url_prefix="/parent")
SYNTHETIC_CSV = DATASET_DIR / "synthetic_attempts.csv"
REAL_CSV = DATASET_DIR / "ASSISTments_2009_2010" / "prepared_attempts.csv"
MODEL_FOLDER = BASE_DIR / "instance" / "models"


def training_file():
    """Train on real student answers when they are available, otherwise on the simulated learners."""
    return REAL_CSV if REAL_CSV.exists() else SYNTHETIC_CSV


def active_model_row(db):
    return db.execute("SELECT * FROM model_versions WHERE is_active = 1 ORDER BY model_id DESC LIMIT 1").fetchone()


# ===== PARENT PASSWORD (asked again inside the app, so a child cannot change settings by accident) =====
@bp.route("", methods=["GET", "POST"])
def check():
    next_page = request.args.get("next", "")
    target = next_page if next_page.startswith("/parent/") else url_for("parent.dashboard")
    if parent_is_in():
        return redirect(target)
    if not parent_password_is_set():                          # the first time: the admin chooses the password
        if not is_admin():
            return calm_page(403, "The admin has not chosen the parent password yet.")
        if request.method == "POST":
            try:
                users.save_parent_password(get_db(), request.form.get("password", ""), request.form.get("password_again", ""))
                open_parent_area()
                return redirect(target)
            except users.UserError as problem:
                flash(str(problem))
        return render_template("06_parent_check.html", lang=current_lang(), first_time=True)
    if request.method == "POST":
        is_right = check_parent_password(request.form.get("password", ""))
        if request.headers.get("X-Live-Check") == "1":   # checked while typing: opens as soon as it is right
            return jsonify(ok=is_right, next=target if is_right else "")
        if is_right:
            return redirect(target)
        flash("That is not the parent password. Try again.")
    return render_template("06_parent_check.html", lang=current_lang(), first_time=False)


@bp.route("/close")
def close():
    close_parent_area()
    return redirect(url_for("learner.home"))


# ===== PROGRESS DASHBOARD =====
@bp.route("/dashboard")
@parent_required
def dashboard():
    db, learner = get_db(), the_learner()
    lid = learner["learner_id"]
    totals = db.execute("SELECT COUNT(*) AS answers, COALESCE(AVG(correct), 0) AS accuracy, "
                        "COUNT(DISTINCT date(timestamp)) AS days FROM attempts WHERE learner_id = ?", (lid,)).fetchone()
    skills = [dict(r) | {"stars": ai_scoring.stars_for_rating(r["elo_rating"])} for r in db.execute(
        "SELECT * FROM skill_ratings WHERE learner_id = ? ORDER BY skill", (lid,))]
    played = [s for s in skills if s["attempt_count"] > 0]
    summary = ai_insights.decisions_summary(db, lid, active_model_row(db))
    summary |= {"strongest": max(played, key=lambda s: s["elo_rating"])["skill"] if played else None,
                "practice": min(played, key=lambda s: s["elo_rating"])["skill"] if played else None}
    week = ai_insights.report(db, lid, 7, active_model_row(db))
    top_cards = db.execute("SELECT c.image, c.label_en, COUNT(*) AS taps FROM communication_log l JOIN board_cards c "
                           "ON c.card_id = l.card_id WHERE l.learner_id = ? AND l.created_at >= date('now', 'localtime', '-7 days') "
                           "GROUP BY c.card_id ORDER BY taps DESC LIMIT 3", (lid,)).fetchall()
    return render_template("07_progress_dashboard.html", lang=current_lang(), learner=learner, totals=totals,
                           skills=skills, insights=summary, week=week, top_cards=top_cards,
                           headline=ai_insights.headline(week),
                           trend={t["skill"]: t["change"] for t in week["trends"]})




# ===== AI INSIGHTS REPORT (printable) =====
@bp.route("/report")
@parent_required
def insights_report():
    days = 30 if request.args.get("days") == "30" else 7
    db, learner = get_db(), the_learner()
    return render_template("12_insights_report.html", lang=current_lang(), learner=learner,
                           report=ai_insights.report(db, learner["learner_id"], days, active_model_row(db)))


# ===== RESET PROGRESS (start the levels again, or delete everything) =====
@bp.route("/reset", methods=["GET", "POST"])
@admin_required
@parent_required
def reset():
    db, learner = get_db(), the_learner()
    if request.method == "POST":
        everything = request.form.get("what") == "everything"
        if request.form.get("confirm") != "yes":
            flash("Nothing was changed: tick the box to confirm.")
            return redirect(url_for("parent.reset"))
        backup = reset_progress(db, learner["learner_id"], everything)
        session.pop("path", None)                                   # the game streak starts again too
        flash(("All progress was deleted." if everything else "All games start again at level 1; the answers are kept.")
              + f" A copy was saved first ({backup.name}).")
        return redirect(url_for("parent.dashboard"))
    counts = db.execute("SELECT (SELECT COUNT(*) FROM attempts WHERE learner_id = ?), "
                        "(SELECT COUNT(*) FROM communication_log WHERE learner_id = ?)",
                        (learner["learner_id"], learner["learner_id"])).fetchone()
    return render_template("14_reset_progress.html", lang=current_lang(), answers=counts[0], taps=counts[1])


# ===== CHILD PROFILE =====
@bp.route("/profile", methods=["GET", "POST"])
@parent_required
def profile():
    db, learner = get_db(), the_learner()
    if request.method == "POST":
        language = "ar" if request.form.get("language") == "ar" else "en"
        skills = ",".join(s for s in request.form.getlist("skills") if s in SKILL_TITLES)
        calm = 1 if request.form.get("calm_mode") == "1" else 0
        style = "photos" if request.form.get("picture_style") == "photos" else "symbols"
        db.execute("UPDATE learner SET language = ?, preferred_activities = ?, calm_mode = ?, picture_style = ? "
                   "WHERE learner_id = ?", (language, skills, calm, style, learner["learner_id"]))
        db.commit()
        flash("The child profile was saved.")
        return redirect(url_for("parent.profile"))
    return render_template("08_learner_profile.html", lang=current_lang(), learner=learner,
                           chosen=learner["preferred_activities"].split(","))


# ===== BOARD CARDS: show and hide (parent), add and delete (admin only) =====
@bp.route("/board", methods=["GET", "POST"])
@parent_required
def board_settings():
    db, learner = get_db(), the_learner()
    if request.method == "POST":
        db.execute("UPDATE board_cards SET is_visible = 1 - is_visible WHERE card_id = ? AND learner_id = ?",
                   (request.form.get("card_id", type=int), learner["learner_id"]))
        db.commit()
        return redirect(url_for("parent.board_settings"))
    cards = db.execute("SELECT * FROM board_cards WHERE learner_id = ? ORDER BY sort_order",
                       (learner["learner_id"],)).fetchall()
    return render_template("09_board_settings.html", lang=current_lang(), cards=cards,
                           patterns=ai_board.board_patterns(db, learner["learner_id"]),
                           pictures=sorted(f.name for f in SYMBOLS_DIR.glob("*.png")))


@bp.post("/board/add")
@admin_required
@parent_required
def add_card():
    """A new picture card: the admin types the words and chooses one of the symbol pictures."""
    db, learner, form = get_db(), the_learner(), request.form
    english, arabic = form.get("label_en", "").strip()[:40], form.get("label_ar", "").strip()[:40]
    category, picture = form.get("category", ""), form.get("image", "")
    if not english or not arabic or category not in CATEGORY_NAMES or not (SYMBOLS_DIR / picture).is_file():
        flash("The card was not added: type both words and choose a group and a picture.")
        return redirect(url_for("parent.board_settings"))
    last = db.execute("SELECT COALESCE(MAX(sort_order), -1) FROM board_cards WHERE learner_id = ?",
                      (learner["learner_id"],)).fetchone()[0]
    db.execute("INSERT INTO board_cards (learner_id, category, label_en, label_ar, image, sort_order) "
               "VALUES (?, ?, ?, ?, ?, ?)", (learner["learner_id"], category, english, arabic, picture, last + 1))
    db.commit()
    flash(f"The card \"{english}\" was added.")
    return redirect(url_for("parent.board_settings"))


@bp.post("/board/<int:card_id>/delete")
@admin_required
@parent_required
def delete_card(card_id):
    """Delete one card and the taps saved for it (hiding a card keeps its history instead)."""
    db, learner = get_db(), the_learner()
    card = db.execute("SELECT * FROM board_cards WHERE card_id = ? AND learner_id = ?",
                      (card_id, learner["learner_id"])).fetchone()
    if card is None:
        flash("The card was not deleted: it does not exist any more.")
        return redirect(url_for("parent.board_settings"))
    db.execute("DELETE FROM communication_log WHERE card_id = ?", (card_id,))
    db.execute("DELETE FROM board_cards WHERE card_id = ?", (card_id,))
    db.commit()
    flash(f"The card \"{card['label_en']}\" was deleted.")
    return redirect(url_for("parent.board_settings"))


# ===== HOW THE AI WORKS: three steps, try it, the last choices, the data =====
@bp.route("/data")
@parent_required
def data():
    db, learner = get_db(), the_learner()
    counts = {"attempts": db.execute("SELECT COUNT(*) FROM attempts WHERE learner_id = ?",
                                     (learner["learner_id"],)).fetchone()[0]}
    decisions = db.execute("SELECT r.*, a.skill, a.activity_type, a.difficulty_level FROM recommendations r JOIN "
                           "activities a ON a.activity_id = r.activity_id WHERE r.learner_id = ? ORDER BY r.rec_id DESC "
                           "LIMIT 5", (learner["learner_id"],)).fetchall()
    return render_template("10_data_and_ai_model.html", lang=current_lang(), counts=counts, decisions=decisions,
                           active=active_model_row(db), games=games.CHOICE_GAMES + ("memory",))


@bp.post("/data/what-if")
@parent_required
def what_if():
    """Try the AI: the predicted chance of success for one game, skill and level (nothing is saved)."""
    data = request.get_json(force=True)
    game, skill, level = data.get("game"), data.get("skill"), int(data.get("level", 1))
    if game not in games.CHOICE_GAMES + ("memory",) or skill not in SKILL_TITLES or not 1 <= level <= games.levels_of(game):
        return jsonify(error="Choose a game, a skill and a level that exist."), 400
    return jsonify(ai_model.what_if(get_db(), the_learner()["learner_id"], game, skill, level))


@bp.route("/data/export.csv")
@admin_required
@parent_required
def export_csv():
    rows = get_db().execute("SELECT a.*, t.activity_type, t.skill, t.item_id, t.difficulty_level FROM attempts a "
                            "JOIN activities t ON t.activity_id = a.activity_id ORDER BY a.attempt_id").fetchall()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(rows[0].keys() if rows else ["attempt_id"])
    writer.writerows([tuple(r) for r in rows])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=activity_dataset.csv"})


@bp.post("/data/retrain")
@admin_required
@parent_required
def retrain():
    try:
        result = ai_model.train_and_save(get_db(), MODEL_FOLDER, training_file())
    except ValueError as error:
        flash(str(error))
        return redirect(url_for("parent.data"))
    flash("The AI was trained again. " + (f"Model {result['model_id']} is now in use." if result["is_active"]
          else "The new model was not better, so the app does not use it."))
    return redirect(url_for("parent.data"))
