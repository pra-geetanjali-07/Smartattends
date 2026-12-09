from flask import Flask, render_template, request, redirect, session
import sqlite3
import hashlib
import secrets
import json
import os
import calendar
from datetime import date, datetime, timedelta, timezone

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(16))


def init_db():
    conn = sqlite3.connect("smartattend_web.db")

    # Assignments Table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            due_date TEXT NOT NULL
        )
    """)

    # Check Joining Code Column
    columns = [
        row[1] for row in conn.execute(
            "PRAGMA table_info(assignments)"
        ).fetchall()
    ]

    if "joining_code" not in columns:
        conn.execute(
            "ALTER TABLE assignments ADD COLUMN joining_code TEXT DEFAULT ''"
        )

    # Teachers Table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL
        )
    """)

    # Assignments Created Date
    columns = [
        row[1] for row in conn.execute(
            "PRAGMA table_info(assignments)"
        ).fetchall()
    ]

    if "created_at" not in columns:
        conn.execute(
            "ALTER TABLE assignments ADD COLUMN created_at TEXT"
        )

    # Attendance Table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            attendance_date TEXT NOT NULL,
            status TEXT NOT NULL
        )
    """)
        # Excel Class Sheet Table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS class_sheets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            joining_code TEXT UNIQUE NOT NULL,
            sheet_data TEXT NOT NULL DEFAULT '[]'
        )
    """)

    conn.commit()
    conn.close()

# Initialize Database
init_db()
@app.route("/")
def home():
    return render_template("index.html")

@app.route("/login")
def login():
    return render_template("login.html")
@app.route("/teacher-login", methods=["GET", "POST"])
def teacher_login():

    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("smartattend_web.db")
        conn.row_factory = sqlite3.Row

        teacher = conn.execute(
            "SELECT * FROM teachers WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if teacher:
            entered_hash = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode(),
                teacher["salt"].encode(),
                100000
            ).hex()

            if entered_hash == teacher["password_hash"]:
                session["teacher_id"] = teacher["id"]
                return redirect("/teacher-dashboard")

        return "Invalid Email or Password!"

    return render_template("teacher_login.html")

@app.route("/teacher-dashboard")
def teacher_dashboard():
    return render_template("teacher_dashboard.html")
@app.route("/student-login", methods=["GET", "POST"])
def student_login():

    if request.method == "POST":
        joining_code = request.form["joining_code"].strip().upper()
        roll_number = request.form["roll_number"]
        password = request.form["password"]

        conn = sqlite3.connect("smartattend_web.db")
        conn.row_factory = sqlite3.Row

        student = conn.execute("""
            SELECT * FROM students
            WHERE joining_code = ? AND roll_number = ?
        """, (joining_code, roll_number)).fetchone()

        conn.close()

        if student:
            entered_hash = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode(),
                student["salt"].encode(),
                100000
            ).hex()

            if entered_hash == student["password_hash"]:
                    session["student_id"] = student["id"]
                    session["student_name"] = student["name"]
                    return redirect("/student-dashboard")

            return "Invalid Joining Code, Roll Number or Password!"

    return render_template("student_login.html")

@app.route("/teacher-register", methods=["GET", "POST"])
def teacher_register():

    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            return "Passwords do not match!"

        salt = secrets.token_hex(16)

        password_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            100000
        ).hex()

        try:
            conn = sqlite3.connect("smartattend_web.db")

            conn.execute(
                "INSERT INTO teachers (name, email, password_hash, salt) VALUES (?, ?, ?, ?)",
                (name, email, password_hash, salt)
            )

            conn.commit()
            conn.close()

            return "Teacher account created successfully!"

        except sqlite3.IntegrityError:
            return "This email is already registered!"

    return render_template("teacher_register.html")

@app.route("/create-class", methods=["GET", "POST"])
def create_class():

    if request.method == "POST":
        class_name = request.form["class_name"]
        subject = request.form["subject"]

        conn = sqlite3.connect("smartattend_web.db")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS classes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                class_name TEXT NOT NULL,
                subject TEXT NOT NULL
            )
        """)

        conn.execute(
            "INSERT INTO classes (class_name, subject) VALUES (?, ?)",
            (class_name, subject)
        )

        conn.commit()
        conn.close()

        return "Class created successfully!"

    return render_template("create_class.html")
@app.route("/generate-code", methods=["GET", "POST"])
def generate_code():

    if request.method == "POST":
        class_name = request.form["class_name"]

        conn = sqlite3.connect("smartattend_web.db")
        conn.row_factory = sqlite3.Row

        # Joining code column check
        columns = [
            row["name"] for row in
            conn.execute("PRAGMA table_info(classes)").fetchall()
        ]

        if "joining_code" not in columns:
            conn.execute(
                "ALTER TABLE classes ADD COLUMN joining_code TEXT"
            )

        # Find class
        class_data = conn.execute(
            "SELECT * FROM classes WHERE class_name = ?",
            (class_name,)
        ).fetchone()

        if class_data is None:
            conn.close()
            return "Class not found! Please create the class first."

        # Generate unique code
        code = secrets.token_hex(3).upper()

        conn.execute(
            "UPDATE classes SET joining_code = ? WHERE id = ?",
            (code, class_data["id"])
        )

        conn.commit()
        conn.close()

        return f"Joining Code Generated: {code}"

    return render_template("generate_code.html")
@app.route("/view-students")
def view_students():

    if "teacher_id" not in session:
        return redirect("/teacher-login")

    conn = sqlite3.connect("smartattend_web.db")
    conn.row_factory = sqlite3.Row

    classes = conn.execute(
        "SELECT * FROM classes"
    ).fetchall()

    joining_code = request.args.get("joining_code")

    students = []

    if joining_code:
        students = conn.execute(
            "SELECT * FROM students WHERE joining_code = ?",
            (joining_code,)
        ).fetchall()

    conn.close()

    return render_template(
        "view_students.html",
        students=students,
        classes=classes,
        selected_code=joining_code
    )
@app.route("/student-register", methods=["GET", "POST"])
def student_register():

    if request.method == "POST":
        name = request.form["name"]
        joining_code = request.form["joining_code"].upper()
        roll_number = request.form["roll_number"]
        password = request.form["password"]

        conn = sqlite3.connect("smartattend_web.db")
        conn.row_factory = sqlite3.Row

        # Check whether joining code exists
        class_data = conn.execute(
            "SELECT * FROM classes WHERE joining_code = ?",
            (joining_code,)
        ).fetchone()

        if class_data is None:
            conn.close()
            return "Invalid Joining Code!"

        # Create students table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                joining_code TEXT NOT NULL,
                roll_number TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                UNIQUE(joining_code, roll_number)
            )
        """)

        salt = secrets.token_hex(16)

        password_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            100000
        ).hex()

        try:
            conn.execute("""
                INSERT INTO students
                (name, joining_code, roll_number, password_hash, salt)
                VALUES (?, ?, ?, ?, ?)
            """, (
                name, joining_code, roll_number,
                password_hash, salt
            ))

            conn.commit()
            conn.close()

            return "Student Registered Successfully!"

        except sqlite3.IntegrityError:
            conn.close()
            return "This roll number is already registered!"

    return render_template("student_register.html")
@app.route("/student-dashboard")
def student_dashboard():

    if "student_id" not in session:
        return redirect("/student-login")

    return render_template("student_dashboard.html")

@app.route("/my-attendance")
def my_attendance():

    if "student_id" not in session:
        return redirect("/student-login")

    conn = sqlite3.connect("smartattend_web.db")
    conn.row_factory = sqlite3.Row

    records = conn.execute("""
        SELECT attendance_date, status
        FROM attendance
        WHERE id IN (
            SELECT MAX(id)
            FROM attendance
            WHERE student_id = ?
            GROUP BY attendance_date
        )
        ORDER BY attendance_date DESC
    """, (session["student_id"],)).fetchall()

    conn.close()

    return render_template(
        "my_attendance.html",
        records=records
    )
@app.route("/post-notices", methods=["GET", "POST"])
def post_notices():

    if "teacher_id" not in session:
        return redirect("/teacher-login")

    conn = sqlite3.connect("smartattend_web.db")
    conn.row_factory = sqlite3.Row

    conn.execute("""
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            joining_code TEXT DEFAULT '',
            created_at TEXT
        )
    """)

    columns = [
        row[1] for row in conn.execute(
            "PRAGMA table_info(notices)"
        ).fetchall()
    ]

    if "joining_code" not in columns:
        conn.execute(
            "ALTER TABLE notices ADD COLUMN joining_code TEXT DEFAULT ''"
        )

    if "created_at" not in columns:
        conn.execute(
            "ALTER TABLE notices ADD COLUMN created_at TEXT"
        )

    if request.method == "POST":

        title = request.form["title"]
        message = request.form["message"]
        joining_code = request.form["joining_code"]

        conn.execute("""
            INSERT INTO notices
            (title, message, joining_code, created_at)
            VALUES (?, ?, ?, datetime('now', '+5 hours', '+30 minutes'))
        """, (title, message, joining_code))

        conn.commit()
        conn.close()

        return "Notice Published Successfully!"

    classes = conn.execute(
        "SELECT * FROM classes"
    ).fetchall()

    conn.close()

    return render_template(
        "post_notices.html",
        classes=classes
    )
@app.route("/my-notices")
def my_notices():

    if "student_id" not in session:
        return redirect("/student-login")

    conn = sqlite3.connect("smartattend_web.db")
    conn.row_factory = sqlite3.Row

    # Student ki class ka joining code
    student = conn.execute(
        "SELECT joining_code FROM students WHERE id = ?",
        (session["student_id"],)
    ).fetchone()

    if student is None:
        conn.close()
        return redirect("/student-login")

    # Sirf apni class ke notices
    notices = conn.execute("""
        SELECT * FROM notices
        WHERE joining_code = ? OR joining_code = ''
        ORDER BY id DESC
    """, (student["joining_code"],)).fetchall()

    conn.close()

    return render_template(
        "my_notices.html",
        notices=notices
    )
@app.route("/take-attendance", methods=["GET", "POST"])
def take_attendance():

    if "teacher_id" not in session:
        return redirect("/teacher-login")

    if request.method == "POST":
        joining_code = request.form["joining_code"].strip().upper()
        attendance_date = request.form["attendance_date"]

        conn = sqlite3.connect("smartattend_web.db")
        conn.row_factory = sqlite3.Row

        class_data = conn.execute(
            "SELECT * FROM classes WHERE joining_code = ?",
            (joining_code,)
        ).fetchone()

        if class_data is None:
            conn.close()
            return "Invalid Joining Code!"

        students = conn.execute(
            "SELECT * FROM students WHERE joining_code = ?",
            (joining_code,)
        ).fetchall()

        conn.close()

        return render_template(
            "take_attendance.html",
            students=students,
            joining_code=joining_code,
            attendance_date=attendance_date
        )

    return render_template("take_attendance.html")

@app.route("/save-attendance", methods=["POST"])
def save_attendance():

    if "teacher_id" not in session:
        return redirect("/teacher-login")

    joining_code = request.form["joining_code"]
    attendance_date = request.form["attendance_date"]

    conn = sqlite3.connect("smartattend_web.db")

    students = conn.execute(
        "SELECT id FROM students WHERE joining_code = ?",
        (joining_code,)
    ).fetchall()

    for student in students:
        student_id = student[0]
        status = request.form.get(f"status_{student_id}")

        if status in ["Present", "Absent"]:

            conn.execute(
                """DELETE FROM attendance
                WHERE student_id = ? AND attendance_date = ?""",
                (student_id, attendance_date)
            )

            conn.execute(
                """INSERT INTO attendance
                (student_id, attendance_date, status)
                VALUES (?, ?, ?)""",
                (student_id, attendance_date, status)
            )

    conn.commit()
    conn.close()

    return "Attendance Saved Successfully!"
@app.route("/update-attendance", methods=["POST"])
def update_attendance():

    if "teacher_id" not in session:
        return {"success": False, "message": "Please login first"}, 401

    data = request.get_json()

    if not data:
        return {"success": False, "message": "Invalid data"}, 400

    student_id = data.get("student_id")
    joining_code = data.get("joining_code", "").strip().upper()
    attendance_date = data.get("attendance_date")
    status = data.get("status")

    if not student_id or not joining_code or not attendance_date:
        return {"success": False, "message": "Missing information"}, 400

    if status not in ["Present", "Absent"]:
        return {"success": False, "message": "Invalid status"}, 400

    conn = sqlite3.connect("smartattend_web.db")

    student = conn.execute("""
        SELECT id FROM students
        WHERE id = ? AND joining_code = ?
    """, (student_id, joining_code)).fetchone()

    if not student:
        conn.close()
        return {"success": False, "message": "Student not found"}, 404

    conn.execute("""
        DELETE FROM attendance
        WHERE student_id = ? AND attendance_date = ?
    """, (student_id, attendance_date))

    conn.execute("""
        INSERT INTO attendance
        (student_id, attendance_date, status)
        VALUES (?, ?, ?)
    """, (student_id, attendance_date, status))

    conn.commit()
    conn.close()

    return {"success": True, "message": "Attendance saved!"}
@app.route("/view-attendance")
def view_attendance():

    if "teacher_id" not in session:
        return redirect("/teacher-login")

    joining_code = request.args.get("joining_code", "").strip().upper()
    month = request.args.get("month", date.today().strftime("%Y-%m"))

    try:
        year, month_number = map(int, month.split("-"))
        days_in_month = calendar.monthrange(year, month_number)[1]
    except ValueError:
        return "Invalid month"

    conn = sqlite3.connect("smartattend_web.db")
    conn.row_factory = sqlite3.Row

    classes = conn.execute(
        "SELECT * FROM classes"
    ).fetchall()

    students = []
    attendance_data = {}

    if joining_code:
        students = conn.execute("""
            SELECT id, name, roll_number
            FROM students
            WHERE joining_code = ?
            ORDER BY roll_number
        """, (joining_code,)).fetchall()

        records = conn.execute("""
            SELECT a.student_id, a.attendance_date, a.status
            FROM attendance a
            JOIN students s ON s.id = a.student_id
            WHERE s.joining_code = ?
            AND strftime('%Y-%m', a.attendance_date) = ?
        """, (joining_code, month)).fetchall()

        for record in records:
            attendance_data[
                (record["student_id"], int(record["attendance_date"].split("-")[2]))
            ] = record["status"]

    conn.close()

    return render_template(
        "view_attendance.html",
        classes=classes,
        students=students,
        joining_code=joining_code,
        month=month,
        days=range(1, days_in_month + 1),
        attendance_data=attendance_data
    )
@app.route("/post-assignment", methods=["GET", "POST"])
def post_assignment():
    if "teacher_id" not in session:
        return redirect("/teacher-login")

    if request.method == "POST":
        title = request.form["title"]
        description = request.form["description"]
        due_date = request.form["due_date"]
        joining_code = request.form["joining_code"]

        conn = sqlite3.connect("smartattend_web.db")
        conn.execute("""
    INSERT INTO assignments
    (teacher_id, title, description, due_date, joining_code, created_at)
    VALUES (?, ?, ?, ?, ?, datetime('now', '+5 hours', '+30 minutes'))
""", (
    session["teacher_id"],
    title,
    description,
    due_date,
    joining_code
))
        conn.commit()
        conn.close()

        return "Assignment Posted Successfully!"

    return render_template("post_assignment.html")
@app.route("/view-assignments")
def view_assignments():
    if "student_id" not in session:
        return redirect("/student-login")

    conn = sqlite3.connect("smartattend_web.db")
    conn.row_factory = sqlite3.Row

    student = conn.execute(
        "SELECT joining_code FROM students WHERE id = ?",
        (session["student_id"],)
    ).fetchone()

    if student is None:
        conn.close()
        return redirect("/student-login")

    assignments = conn.execute(
        "SELECT * FROM assignments WHERE joining_code = ?",
        (student["joining_code"],)
    ).fetchall()

    conn.close()

    return render_template(
        "view_assignments.html",
        assignments=assignments
    )
@app.route("/class-sheet")
def class_sheet():

    if "teacher_id" not in session:
        return redirect("/teacher-login")

    conn = sqlite3.connect("smartattend_web.db")
    conn.row_factory = sqlite3.Row

    classes = conn.execute(
        "SELECT * FROM classes"
    ).fetchall()

    joining_code = request.args.get(
        "joining_code", ""
    ).strip().upper()

    students = []
    sheet_data = []

    if joining_code:

        students = conn.execute("""
            SELECT id, name, roll_number
            FROM students
            WHERE joining_code = ?
            ORDER BY roll_number
        """, (joining_code,)).fetchall()

        saved_sheet = conn.execute("""
            SELECT sheet_data FROM class_sheets
            WHERE joining_code = ?
        """, (joining_code,)).fetchone()

        if saved_sheet:
            sheet_data = json.loads(saved_sheet["sheet_data"])

        if not sheet_data:
            sheet_data = [
                ["Roll Number", "Student Name", "Attendance",
                 "Marks", "Assignment Submitted"]
            ]

        headers = sheet_data[0]

        existing_rows = {
            str(row[0]): row
            for row in sheet_data[1:]
            if row and row[0] is not None
        }

        for student in students:

            roll = str(student["roll_number"])

            if roll not in existing_rows:

                new_row = [""] * len(headers)

                new_row[0] = roll

                if len(new_row) > 1:
                    new_row[1] = student["name"]

                existing_rows[roll] = new_row

        sheet_data = [headers] + list(existing_rows.values())
        print("JOINING CODE:", joining_code)
        print("STUDENTS FOUND:", len(students))
        print("STUDENT DATA:", [dict(s) for s in students])
        print("FINAL SHEET DATA:", sheet_data)

    conn.close()

    return render_template(
        "class_sheet.html",
        classes=classes,
        students=students,
        selected_code=joining_code,
        sheet_data=sheet_data
    )
@app.route("/save-class-sheet", methods=["POST"])
def save_class_sheet():

    if "teacher_id" not in session:
        return {"success": False, "message": "Please login first"}, 401

    data = request.get_json()

    if not data or "joining_code" not in data or "sheet_data" not in data:
        return {"success": False, "message": "Invalid data"}, 400

    joining_code = data["joining_code"].strip().upper()
    sheet_data = data["sheet_data"]

    if not isinstance(sheet_data, list):
        return {"success": False, "message": "Invalid sheet format"}, 400

    conn = sqlite3.connect("smartattend_web.db")

    class_exists = conn.execute(
        "SELECT id FROM classes WHERE joining_code = ?",
        (joining_code,)
    ).fetchone()

    if not class_exists:
        conn.close()
        return {"success": False, "message": "Class not found"}, 404

    conn.execute("""
        INSERT INTO class_sheets (joining_code, sheet_data)
        VALUES (?, ?)
        ON CONFLICT(joining_code)
        DO UPDATE SET sheet_data = excluded.sheet_data
    """, (joining_code, json.dumps(sheet_data)))

    conn.commit()
    print("SAVED SHEET DATA:", json.dumps(sheet_data))
    conn.close()

    return {"success": True, "message": "Sheet saved successfully"}
if __name__ == "__main__":
    app.run(debug=True)