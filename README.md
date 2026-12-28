<p align="center">
  <img src="App/website/logo.svg" alt="Autism Support logo" width="96">
</p>

<h1 align="center">AI-Based Autism Support</h1>

<p align="center">
  A web app in English and Arabic that helps autistic children learn and communicate,<br>
  and lets parents follow their progress. It runs offline on one Windows computer.
</p>

---

## What it does

| For the child | For the parent |
| --- | --- |
| **Talk board**: picture cards that speak a word when tapped | **Dashboard**: progress and a weekly report |
| **Games**: learning games that get easier or harder with an AI model | **Picture cards**: show or hide cards (the admin also adds and deletes them) |
| **Calm mode**: softer colors and no animations | **Users**: approve, add, change or delete accounts (admin) |

## Start the app

Nothing needs to be installed: Python and all the libraries are inside `App/runtime/`.

1. Download the project (**Code → Download ZIP**), then right-click the ZIP and choose **Extract All**.
2. Open the extracted folder and double-click **`Start_App.bat`**.
3. The browser opens <http://127.0.0.1:5000>. Keep the black window open while you use the app.
4. To stop the app, close the black window.

## Log in

| Name | Password | Level | Can open |
| --- | --- | --- | --- |
| `user` | `user` | Admin | Everything. Only the admin can approve and manage users, add or delete picture cards, reset the progress, export the data and retrain the AI |
| `parent` | `parent` | Parent | The child's screens, the reports, the child settings, and showing or hiding picture cards |
| `child` | `child` | Child | The child's screens only (Home, Talk, Games) |

New users click **Create an account** on the login page and type an email, a name and a password (at least 8
characters, with a letter and a number). The account **cannot log in until the admin approves it**:

1. Log in as the admin. The app opens the **Users** page (after the parent password).
2. Under **Waiting for approval**, choose the level (Parent or Child) and click **Approve**, or click **Reject**.
3. The new user can now log in.

The **Parent** button (**Admin** for the admin) asks for a second password. The admin chooses it the first time.
After five wrong login passwords, that name must wait one minute.

Before other people use the app, change the three passwords above: `user` in `App/.env`, the others on the **Users**
page. Users only see web pages, so they cannot change the code. Whoever can open this folder in Windows can, so keep
the admin computer locked.

## Settings

Open [`App/.env`](App/.env) with Notepad++, change the text after `=`, save and press F5 (no restart needed). A new name or password works at the next login.

| Setting | What it changes |
| --- | --- |
| `APP_USERNAME`, `APP_PASSWORD` | The main admin account |
| `PARENT_PASSWORD` | Only for a forgotten parent password: type a new strong one |
| `PAGE_TALK`, `PAGE_GAMES`, `PAGE_PARENT`, `PAGE_CREDITS`, `PAGE_REGISTER`, `PAGE_MY_PAGE` | `1` = page on, `0` = page off |

## Database

One SQLite file, `App/instance/autism_app.db`, made automatically on the first start. It has 10 tables.
Open it with [DBeaver Community](https://dbeaver.io/) to see or change the data.

| File | What it shows |
| --- | --- |
| [`App/sql/tables.md`](App/sql/tables.md) | Every table, its columns and links |
| [`App/sql/schema.sql`](App/sql/schema.sql) | The `CREATE TABLE` code |
| [`App/sql/queries.sql`](App/sql/queries.sql) | The SQL the app runs, with file and line |
| [`App/sql/student_practice.sql`](App/sql/student_practice.sql) | Practice changes, each with an UNDO line |

## Folders

```
Start_App.bat        double-click to start
README.md            this page
App/
  app.py             main file
  .env               settings (accounts, parent password, page switches)
  python/            application code
  website/           web pages, styles and the logo
  sql/               table docs and SQL files
  data/              pictures, sounds and datasets
  runtime/           built-in Python 3.10, so nothing needs to be installed
  instance/          database and backups, made on the first start
```

Runs on 64-bit Windows 10 or 11.
