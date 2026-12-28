"""User accounts and their levels (roles), stored in the database table "users".

Three levels:
  admin   everything, and the only one who manages accounts, gives a child to a parent, deletes a child, adds or
          deletes cards, resets, exports and retrains
  parent  not an admin: only their own children (one or more) - add a child, the child's screens, the reports,
          the child settings, and showing or hiding cards
  child   the child's screens only (Home, Talk, Games), for the one child in users.learner_id

An account made on the Create account page waits (is_approved = 0) until an admin approves it on the Users page.

Passwords are never stored as text, only as a salted hash (werkzeug.security), so DBeaver shows no password.
The main admin account is the one in App/.env (APP_USERNAME / APP_PASSWORD, default admin / admin123): it is always an active admin and follows that
file, so a forgotten password can always be reset there.
"""
import re
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

ROLES = {"admin": "Admin", "parent": "Parent", "child": "Child"}
NAME_PATTERN = re.compile(r"^[\w.-]{3,30}$")      # letters (also Arabic), digits, _ . - and 3 to 30 of them
MIN_PASSWORD_LENGTH = 4                           # enough for a child account, which opens only the child's screens
MIN_STRONG_LENGTH = 8                             # adult accounts need a strong one
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")   # name@example.com
REGISTERED_ROLE = "parent"                        # the level of an account made on the Create account page
APPROVED_ROLES = ("parent", "child")              # the levels an admin can choose when approving an account
DEMO_ACCOUNTS = [("parent", "parent", "parent"), ("child", "child", "child")]   # name, password, role
# Checked when the name does not exist, so a wrong name takes as long as a wrong password
_DUMMY_HASH = generate_password_hash("not a real password")


class UserError(ValueError):
    """A problem the person can fix (shown on the Users page as a message)."""


def find_by_name(db: sqlite3.Connection, username: str):
    return db.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()


def find_by_id(db: sqlite3.Connection, user_id: int):
    return db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def list_users(db: sqlite3.Connection):
    return db.execute("SELECT * FROM users WHERE is_approved = 1 ORDER BY is_main DESC, role, username").fetchall()


def list_parents(db: sqlite3.Connection):
    return db.execute("SELECT user_id, username FROM users WHERE role = 'parent' AND is_approved = 1 ORDER BY username").fetchall()


def list_waiting(db: sqlite3.Connection):
    """The registered accounts that an admin has not approved yet, the oldest first."""
    return db.execute("SELECT * FROM users WHERE is_approved = 0 ORDER BY created_at, user_id").fetchall()


def password_matches(user, password: str) -> bool:
    """True only for an existing, active account with this password."""
    if user is None:
        check_password_hash(_DUMMY_HASH, password)
        return False
    return bool(user["is_active"]) and check_password_hash(user["password_hash"], password)


def password_stamp(user) -> str:
    """The random salt inside the saved hash: it changes with every new password and differs for every account."""
    return user["password_hash"].split("$")[1]


def record_login(db: sqlite3.Connection, user_id: int) -> None:
    db.execute("UPDATE users SET last_login = datetime('now', 'localtime') WHERE user_id = ?", (user_id,))
    db.commit()


# ===== THE MAIN ACCOUNT (from App/.env) =====
def sync_main_account(db: sqlite3.Connection, username: str, password: str) -> None:
    """Make the database match App/.env: one main admin account with that name and password."""
    main = db.execute("SELECT * FROM users WHERE is_main = 1").fetchone()
    same_name = find_by_name(db, username)
    if same_name is not None and (main is None or same_name["user_id"] != main["user_id"]):
        if main is not None:                                   # another account already has the new name:
            db.execute("UPDATE users SET is_main = 0 WHERE user_id = ?", (main["user_id"],))
        main = same_name                                       # it becomes the main account
    if main is None:
        db.execute("INSERT OR IGNORE INTO users (username, password_hash, role, is_main) VALUES (?, ?, 'admin', 1)",
                   (username, generate_password_hash(password)))
    else:
        new_hash = main["password_hash"] if check_password_hash(main["password_hash"], password) \
            else generate_password_hash(password)              # hash again only when the password changed
        db.execute("UPDATE users SET username = ?, password_hash = ?, role = 'admin', is_active = 1, "
                   "is_approved = 1, is_main = 1 WHERE user_id = ?", (username, new_hash, main["user_id"]))
    db.commit()


def add_demo_accounts(db: sqlite3.Connection) -> None:
    """One parent and one child account for the demo (change or delete them on the Users page)."""
    for username, password, role in DEMO_ACCOUNTS:
        db.execute("INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                   (username, generate_password_hash(password), role))


# ===== ADD, CHANGE, DELETE (the Users page) =====
def check_values(username: str, password: str, role: str, password_needed: bool = True) -> None:
    if not NAME_PATTERN.match(username):
        raise UserError("The name needs 3 to 30 letters or digits (no spaces).")
    if role not in ROLES:
        raise UserError("Choose a level: Admin, Parent or Child.")
    if not password and not password_needed:
        return
    if role == "child" and len(password) < MIN_PASSWORD_LENGTH:
        raise UserError(f"The password needs at least {MIN_PASSWORD_LENGTH} characters.")
    if role != "child" and not is_strong(password):
        raise UserError(f"The password needs at least {MIN_STRONG_LENGTH} characters, with a letter and a number.")


def is_strong(password: str) -> bool:
    """At least 8 characters, with a letter and a number (Arabic letters also count)."""
    return (len(password) >= MIN_STRONG_LENGTH and any(c.isalpha() for c in password)
            and any(c.isdigit() for c in password))


def register(db: sqlite3.Connection, email: str, username: str, password: str, password_again: str) -> int:
    """The Create account page: check the values, add the account (it waits for approval) and return its number."""
    email, username, password = email.strip().lower(), username.strip(), password.strip()
    if len(email) > 254 or not EMAIL_PATTERN.match(email):
        raise UserError("Type a full email address, like name@example.com.")
    check_values(username, password, REGISTERED_ROLE)
    if password != password_again.strip():
        raise UserError("The two passwords are not the same.")
    if find_by_name(db, username) is not None:
        raise UserError(f"The name \"{username}\" is already used.")
    try:
        user_id = db.execute("INSERT INTO users (username, email, password_hash, role, is_approved) VALUES (?, ?, ?, ?, 0)",
                             (username, email, generate_password_hash(password), REGISTERED_ROLE)).lastrowid
    except sqlite3.IntegrityError as error:                    # the email is UNIQUE in the table
        raise UserError("This email already has an account. Log in instead.") from error
    db.commit()
    return user_id


def add_user(db: sqlite3.Connection, username: str, password: str, role: str) -> int:
    username = username.strip()
    check_values(username, password, role)
    try:
        user_id = db.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                             (username, generate_password_hash(password), role)).lastrowid
    except sqlite3.IntegrityError as error:                    # the name is UNIQUE in the table
        raise UserError(f"The name \"{username}\" is already used.") from error
    db.commit()
    return user_id


def approve_user(db: sqlite3.Connection, user_id: int, role: str) -> str:
    """Let a registered account log in, at the level the admin chose. Returns its name."""
    user = find_by_id(db, user_id)
    if user is None:
        raise UserError("This account does not exist any more.")
    if user["is_approved"]:
        raise UserError("This account is already approved.")
    if role not in APPROVED_ROLES:
        raise UserError("Choose a level: Parent or Child.")
    db.execute("UPDATE users SET is_approved = 1, role = ? WHERE user_id = ?", (role, user_id))
    db.commit()
    return user["username"]


def link_child(db: sqlite3.Connection, user_id: int, learner_id: int | None) -> None:
    """Choose which child a child-level account opens. None = no child yet."""
    if learner_id is not None and db.execute("SELECT 1 FROM learner WHERE learner_id = ?", (learner_id,)).fetchone() is None:
        raise UserError("Choose a child that exists.")
    db.execute("UPDATE users SET learner_id = CASE WHEN role = 'child' THEN ? END WHERE user_id = ?", (learner_id, user_id))
    db.commit()


def change_user(db: sqlite3.Connection, user_id: int, role: str, is_active: bool, new_password: str,
                acting_user_id: int) -> None:
    """Change the level, turn the account on or off, and (when typed) set a new password."""
    user = find_by_id(db, user_id)
    if user is None:
        raise UserError("This account does not exist any more.")
    if user["is_main"]:
        raise UserError("The main account is changed in App/.env.")
    check_values(user["username"], new_password, role, password_needed=False)
    if user_id == acting_user_id and (role != "admin" or not is_active):
        raise UserError("You cannot remove your own admin level or turn off your own account.")
    db.execute("UPDATE users SET role = ?, is_active = ? WHERE user_id = ?", (role, int(is_active), user_id))
    if role != "parent":                                       # no longer a parent: the admin gives the children to another one
        db.execute("UPDATE learner SET parent_id = NULL WHERE parent_id = ?", (user_id,))
    if new_password:
        db.execute("UPDATE users SET password_hash = ? WHERE user_id = ?", (generate_password_hash(new_password), user_id))
    db.commit()


def delete_user(db: sqlite3.Connection, user_id: int, acting_user_id: int) -> str:
    """Delete one account and return its name. The main account and your own account cannot be deleted."""
    user = find_by_id(db, user_id)
    if user is None:
        raise UserError("This account does not exist any more.")
    if user["is_main"]:
        raise UserError("The main account cannot be deleted (it comes from App/.env).")
    if user_id == acting_user_id:
        raise UserError("You cannot delete the account you are using.")
    db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
    db.commit()
    return user["username"]
