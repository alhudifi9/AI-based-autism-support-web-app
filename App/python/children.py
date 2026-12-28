"""The children (table "learner"): who may see which child, choosing a child, and adding or deleting one.

  - One parent can have many children: learner.parent_id is the parent's number in the table "users".
  - A child account opens one child only: users.learner_id is that child's number.
  - A parent sees and changes only their own children. Only the admin sees every child, gives a child to a parent,
    links a child account and deletes a child.
Every page asks the_learner() which child it is about, so nobody reaches another family's child by typing a number.
"""
import sqlite3

from flask import session

from database import add_learner, delete_learner, get_db
from security import current_user, is_admin
from users import UserError

MAX_NAME_LENGTH = 30
PLAY_KEYS = ("path", "play_start", "play_last", "play_answers")   # the game streak and play time of one child


def my_children() -> list[sqlite3.Row]:
    """The children this account may open: all for an admin, their own for a parent, one for a child account."""
    db, user = get_db(), current_user()
    if user is None or user["role"] == "admin":            # user is None only when the login is off (tests, demo tool)
        return db.execute("SELECT * FROM learner ORDER BY learner_id").fetchall()
    if user["role"] == "parent":
        return db.execute("SELECT * FROM learner WHERE parent_id = ? ORDER BY learner_id", (user["user_id"],)).fetchall()
    return db.execute("SELECT * FROM learner WHERE learner_id = ?", (user["learner_id"],)).fetchall()


def the_learner() -> sqlite3.Row | None:
    """The chosen child, or the first one of this account. None when the account has no child yet."""
    children = my_children()
    chosen = [child for child in children if child["learner_id"] == session.get("learner_id")]
    return (chosen or children or [None])[0]


def choose_child(learner_id: int) -> sqlite3.Row:
    """Remember the child for the next pages. Raises UserError when the child is not one of this account's children."""
    child = next((child for child in my_children() if child["learner_id"] == learner_id), None)
    if child is None:
        raise UserError("This child is not in your list.")
    if session.get("learner_id") != learner_id:
        for key in PLAY_KEYS:                              # the streak of one child never counts for another
            session.pop(key, None)
    session["learner_id"] = learner_id
    return child


def check_name(name: str) -> str:
    name = " ".join(name.split())
    if not name or len(name) > MAX_NAME_LENGTH or not name.isprintable():
        raise UserError(f"Type a nickname of 1 to {MAX_NAME_LENGTH} letters.")
    return name


def add_child(name: str) -> sqlite3.Row:
    """A new child with the standard picture cards. A parent's new child is their own; the admin's has no parent yet."""
    db, user, name = get_db(), current_user(), check_name(name)
    if any(child["display_name"].casefold() == name.casefold() for child in my_children()):
        raise UserError(f"There is already a child with the nickname \"{name}\".")
    learner_id = add_learner(db, name, None if is_admin() else user["user_id"])
    db.commit()
    return choose_child(learner_id)


# ===== ADMIN ONLY =====
def set_parent(learner_id: int, parent_id: int | None) -> None:
    """Give a child to a parent account (None = no parent)."""
    db = get_db()
    if parent_id is not None and db.execute("SELECT 1 FROM users WHERE user_id = ? AND role = 'parent' AND is_approved = 1",
                                            (parent_id,)).fetchone() is None:
        raise UserError("Choose a parent account.")
    if db.execute("UPDATE learner SET parent_id = ? WHERE learner_id = ?", (parent_id, learner_id)).rowcount == 0:
        raise UserError("This child does not exist any more.")
    db.commit()


def delete_child(learner_id: int) -> str:
    """Delete a child with all answers and cards. A copy of the database is saved first. Returns the nickname."""
    child = choose_child(learner_id)
    delete_learner(get_db(), learner_id)
    session.pop("learner_id", None)
    return child["display_name"]
