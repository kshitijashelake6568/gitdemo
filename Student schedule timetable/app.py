
import sqlite3
import re
import os
from functools import wraps
from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")

DATABASE = "database.db"

MAX_SUBJECTS = 7
DAYS = ["Monday", "Tuesday", "Wednesday",
        "Thursday", "Friday", "Saturday"]


# DATABASE CONNECTION
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# CREATE DATABASE TABLES
def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                mobile TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
                    ON DELETE CASCADE,
                UNIQUE(user_id, name)
            )
        """)


# LOGIN REQUIRED DECORATOR
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


# HOME PAGE
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("index.html")


# REGISTRATION
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        mobile = request.form.get("mobile", "").strip()
        password = request.form.get("password", "")

        if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", username):
            flash("Username must contain 3-30 letters, numbers or underscores.", "error")
            return render_template("register.html")

        if not re.fullmatch(r"[^@\s]+@gmail\.com", email):
            flash("Enter a valid Gmail address.", "error")
            return render_template("register.html")

        if not re.fullmatch(r"[7-9][0-9]{9}", mobile):
            flash("Enter a valid 10-digit mobile number.", "error")
            return render_template("register.html")

        if len(password) < 6 or not re.search(r"[^a-zA-Z0-9]", password):
            flash("Password must contain 6 characters and one special character.", "error")
            return render_template("register.html")

        hashed_password = generate_password_hash(password)

        try:
            with get_db() as conn:
                cursor = conn.execute("""
                    INSERT INTO users (username, password, email, mobile)
                    VALUES (?, ?, ?, ?)
                """, (username, hashed_password, email, mobile))

            # Log the new user in directly
            session.clear()
            session["user_id"] = cursor.lastrowid
            session["username"] = username
            flash("Account created. Add your subjects to begin.", "success")
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            flash("Username or email already registered.", "error")

    return render_template("register.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        with get_db() as conn:
            user = conn.execute("""
                SELECT * FROM users WHERE username = ?
            """, (username,)).fetchone()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]

            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


# LOGOUT
@app.route("/logout")
@login_required
def logout():
    session.clear()
    flash("You have logged out successfully.", "success")
    return redirect(url_for("index"))


# DASHBOARD
@app.route("/dashboard")
@login_required
def dashboard():

    with get_db() as conn:
        count = conn.execute("""
            SELECT COUNT(*) FROM subjects WHERE user_id = ?
        """, (session["user_id"],)).fetchone()[0]

    return render_template(
        "dashboard.html",
        username=session["username"],
        subject_count=count
    )


# DISPLAY SUBJECTS
@app.route("/subjects")
@login_required
def subjects():

    with get_db() as conn:
        subject_list = conn.execute("""
            SELECT * FROM subjects
            WHERE user_id = ?
            ORDER BY id
        """, (session["user_id"],)).fetchall()

    return render_template("subjects.html", subjects=subject_list)


# ADD SUBJECT
@app.route("/add_subject", methods=["POST"])
@login_required
def add_subject():

    name = request.form.get("name", "").strip()
    difficulty = request.form.get("difficulty", "").lower()

    if not name or len(name) > 50:
        flash("Enter a valid subject name (maximum 50 characters).", "error")
        return redirect(url_for("subjects"))

    if difficulty not in ["hard", "moderate", "easy"]:
        flash("Invalid difficulty.", "error")
        return redirect(url_for("subjects"))

    with get_db() as conn:

        count = conn.execute("""
            SELECT COUNT(*) FROM subjects WHERE user_id = ?
        """, (session["user_id"],)).fetchone()[0]

        if count >= MAX_SUBJECTS:
            flash("Maximum 7 subjects allowed.", "error")
            return redirect(url_for("subjects"))

        try:
            conn.execute("""
                INSERT INTO subjects (user_id, name, difficulty)
                VALUES (?, ?, ?)
            """, (session["user_id"], name, difficulty))

            session.pop("plan", None)
            flash("Subject added successfully.", "success")

        except sqlite3.IntegrityError:
            flash("Subject already exists.", "error")

    return redirect(url_for("subjects"))


# UPDATE SUBJECT
@app.route("/update_subject/<int:subject_id>", methods=["POST"])
@login_required
def update_subject(subject_id):

    name = request.form.get("name", "").strip()
    difficulty = request.form.get("difficulty", "").lower()

    if not name or len(name) > 50 or difficulty not in ["hard", "moderate", "easy"]:
        flash("Enter valid subject details.", "error")
        return redirect(url_for("subjects"))

    try:
        with get_db() as conn:
            result = conn.execute("""
                UPDATE subjects
                SET name = ?, difficulty = ?
                WHERE id = ? AND user_id = ?
            """, (name, difficulty, subject_id, session["user_id"]))

            if result.rowcount == 0:
                flash("Subject not found.", "error")
            else:
                session.pop("plan", None)
                flash("Subject updated successfully.", "success")

    except sqlite3.IntegrityError:
        flash("Subject name already exists.", "error")

    return redirect(url_for("subjects"))


# DELETE SUBJECT
@app.route("/delete_subject/<int:subject_id>", methods=["POST"])
@login_required
def delete_subject(subject_id):

    with get_db() as conn:
        result = conn.execute("""
            DELETE FROM subjects
            WHERE id = ? AND user_id = ?
        """, (subject_id, session["user_id"]))

    if result.rowcount:
        session.pop("plan", None)
        flash("Subject deleted successfully.", "success")
    else:
        flash("Subject not found.", "error")

    return redirect(url_for("subjects"))


# DIFFICULTY WEIGHT (harder subjects get more time)
WEIGHTS = {"hard": 3, "moderate": 2, "easy": 1}


def format_time(minutes):
    hours, mins = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hr")
    if mins:
        parts.append(f"{mins} min")
    return " ".join(parts)


def split_time(daily_hours, subjects):
    """Split a day's hours by difficulty, in 15-minute blocks."""
    spare = round(daily_hours * 4) - len(subjects)
    total = sum(WEIGHTS[s["difficulty"]] for s in subjects)
    shares = [spare * WEIGHTS[s["difficulty"]] / total for s in subjects]
    blocks = [int(x) for x in shares]
    order = sorted(range(len(subjects)),
                   key=lambda i: shares[i] - blocks[i], reverse=True)
    for i in order[:spare - sum(blocks)]:
        blocks[i] += 1
    return [(b + 1) * 15 for b in blocks]


def build_schedule(subjects, per_day, daily_hours):
    # Every subject appears at least once; hard ones appear more often
    count = [1] * len(subjects)
    for _ in range(len(DAYS) * per_day - len(subjects)):
        i = max((i for i in range(len(subjects)) if count[i] < len(DAYS)),
                key=lambda i: WEIGHTS[subjects[i]["difficulty"]] / (count[i] + 1))
        count[i] += 1

    schedule = []
    for day in DAYS:
        picked = sorted(range(len(subjects)),
                        key=lambda i: count[i], reverse=True)[:per_day]
        for i in picked:
            count[i] -= 1
        today = sorted((subjects[i] for i in picked),
                       key=lambda s: WEIGHTS[s["difficulty"]], reverse=True)
        schedule.append({"day": day, "subjects": [
            {"name": s["name"], "level": s["difficulty"], "time": format_time(m)}
            for s, m in zip(today, split_time(daily_hours, today))
        ]})
    return schedule


# GENERATE TIMETABLE
@app.route("/generate_timetable", methods=["GET", "POST"])
@login_required
def generate_timetable():

    if request.method == "POST":

        try:
            per_day = int(request.form.get("subjects_per_day", 2))
            daily_hours = float(request.form.get("daily_hours", 0))
        except (ValueError, TypeError):
            flash("Enter valid timetable settings.", "error")
            return redirect(url_for("generate_timetable"))

        if per_day not in [2, 3] or not 1 <= daily_hours <= 16:
            flash("Select 2 or 3 subjects and study hours between 1 and 16.", "error")
            return redirect(url_for("generate_timetable"))

        # Use quarter-hour steps
        daily_hours = round(daily_hours * 4) / 4

        with get_db() as conn:
            subjects_list = conn.execute("""
                SELECT name, difficulty FROM subjects
                WHERE user_id = ?
            """, (session["user_id"],)).fetchall()

        if len(subjects_list) < 2:
            flash("Add at least 2 subjects first.", "error")
            return redirect(url_for("subjects"))

        if len(subjects_list) < 3:
            per_day = 2

        schedule = build_schedule(subjects_list, per_day, daily_hours)

        session["plan"] = schedule
        session["daily_hours"] = daily_hours

        return redirect(url_for("timetable"))

    return render_template("timetable.html", schedule=None)


# DISPLAY TIMETABLE
@app.route("/timetable")
@login_required
def timetable():

    schedule = session.get("plan")

    if schedule is None:
        return render_template("timetable.html", schedule=None)

    return render_template(
        "timetable.html",
        schedule=schedule,
        daily_hours=session.get("daily_hours")
    )


# RUN APPLICATION
init_db()

if __name__ == "__main__":
    app.run(debug=True)
