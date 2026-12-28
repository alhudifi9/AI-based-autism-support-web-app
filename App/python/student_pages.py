"""STUDENT PRACTICE PAGES: the one Python file to edit when adding a new page.

The app's own pages are not linked to these pages, so a mistake here does not break them.
Open http://127.0.0.1:5000/my-page after logging in as the admin (@admin_required: it shows database tables).

To add a new page, copy the 7 lines of "PAGE 1" below, then change:
  1. the address        "/my-page"         ->  "/my-second-page"
  2. the function name   my_page            ->  my_second_page   (every page needs a different name)
  3. the HTML file       "16_my_page.html"  ->  "20_my_second_page.html"  (make it in App/website/)
Save, close the black window and start Start_App.bat again (Python files are read only when the app starts).
"""
from flask import Blueprint, render_template

from database import get_db
from security import admin_required

bp = Blueprint("student", __name__)


# ===== PAGE 1: shows two database tables, so a change made in DBeaver can be seen here =====
@bp.route("/my-page")
@admin_required
def my_page():
    db = get_db()
    child = db.execute("SELECT * FROM learner ORDER BY learner_id LIMIT 1").fetchone()
    cards = db.execute("SELECT * FROM board_cards ORDER BY sort_order").fetchall()
    return render_template("16_my_page.html", child=child, cards=cards)
