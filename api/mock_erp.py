"""
mock_erp.py

A fake ERP/LMS system, standing in for the real institutional APIs that
aren't accessible during development. It behaves like a real backend: real
HTTP endpoints, realistic data, stable response shapes - so the tool-use
agent can be pointed at a real ERP later by changing ERP_BASE_URL in .env
(and mapping the real responses to these shapes).

Run standalone:
    uvicorn api.mock_erp:app --reload --port 8000
Then visit http://localhost:8000/docs for interactive API docs.

Demo students: STU001, STU002, STU003. Link a logged-in account to one of
these via the "Student ID" field (registration form, or Admin -> Users).
Subjects match data/raw/Final_Year_Computer_Engineering_Timetable.txt.
"""

from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException

app = FastAPI(title="Campus Mock ERP/LMS API", version="0.2")

SUBJECTS = {
    "CCS": "Cryptography & Cyber Security (PCCO401)",
    "NLP": "Natural Language Processing (PCCO403)",
    "AA": "Applied Algorithms (PCO405)",
    "AIOT": "AIoT & Smart Industrial Systems (MDC0421)",
    "PM": "Project Management (EEC0441)",
    "AAILLM": "PE-III: Agentic AI & LLM System (PCCO405-C)",
}

# Weekly lecture schedule (weekday 0 = Monday), taken from the timetable.
WEEKLY_SCHEDULE = {
    0: [("09:50", "10:45", "NLP", "Celebal Lab"), ("10:45", "11:40", "AIOT", "Room 208"),
        ("12:35", "13:15", "CCS", "Room 208")],
    1: [("14:10", "15:05", "PM", "Room 222"), ("15:25", "16:20", "AIOT", "Room 222")],
    2: [("09:50", "10:45", "CCS", "CL-II"), ("10:45", "11:40", "AA", "CL-II"),
        ("14:10", "15:05", "AIOT", "CL-I")],
    3: [("09:50", "10:45", "NLP", "Celebal Lab"), ("10:45", "11:40", "AIOT", "CL-II"),
        ("11:40", "12:35", "AA", "CL-II")],
    4: [("10:45", "11:40", "PM", "CL-I"), ("11:40", "12:35", "CCS", "CL-I"),
        ("12:35", "13:15", "NLP", "CL-I"), ("14:10", "15:05", "AAILLM", "Room 222")],
}

DEMO_STUDENTS = {
    "STU001": {
        "name": "Demo Student One",
        "attendance": {"CCS": 78.5, "NLP": 62.0, "AA": 91.0, "AIOT": 70.5, "PM": 88.0, "AAILLM": 84.0},
        "fees": {"total_fees": 145000, "total_paid": 145000, "total_due": 0,
                 "last_payment_date": "2026-07-10", "status": "Paid in full"},
        "results": {"CCS": 24, "NLP": 17, "AA": 27, "AIOT": 21, "PM": 26, "AAILLM": 25},
    },
    "STU002": {
        "name": "Demo Student Two",
        "attendance": {"CCS": 81.0, "NLP": 76.0, "AA": 79.5, "AIOT": 83.0, "PM": 92.0, "AAILLM": 77.0},
        "fees": {"total_fees": 145000, "total_paid": 95000, "total_due": 50000,
                 "last_payment_date": "2026-07-02", "due_date": "2026-11-30",
                 "status": "Partially paid - second instalment pending"},
        "results": {"CCS": 22, "NLP": 25, "AA": 19, "AIOT": 26, "PM": 28, "AAILLM": 23},
    },
    "STU003": {
        "name": "Demo Student Three",
        "attendance": {"CCS": 58.0, "NLP": 66.5, "AA": 72.0, "AIOT": 61.0, "PM": 74.0, "AAILLM": 69.0},
        "fees": {"total_fees": 145000, "total_paid": 145000, "total_due": 0,
                 "last_payment_date": "2026-06-28", "status": "Paid in full"},
        "results": {"CCS": 12, "NLP": 15, "AA": 18, "AIOT": 11, "PM": 20, "AAILLM": 16},
    },
}

IN_SEM_MAX_MARKS = 30
IN_SEM_PASS_MARKS = 12


def _student(student_id: str) -> dict:
    student = DEMO_STUDENTS.get(student_id.upper())
    if not student:
        raise HTTPException(status_code=404, detail=f"No student found with ID {student_id}")
    return student


def _named(per_subject: dict) -> dict:
    return {SUBJECTS[code]: value for code, value in per_subject.items()}


def _eligibility_status(pct: float) -> str:
    # 75% rule, with condonation possible for 65-74% (Student Handbook 4.2 / 4.5).
    if pct >= 75:
        return "Eligible"
    if pct >= 65:
        return "Eligible only if condonation is approved"
    return "Not eligible - detained"


@app.get("/")
def root():
    return {"message": "Campus Mock ERP/LMS API is running. See /docs for endpoints.",
            "demo_students": list(DEMO_STUDENTS)}


@app.get("/students/{student_id}")
def get_profile(student_id: str):
    student = _student(student_id)
    return {"student_id": student_id.upper(), "name": student["name"],
            "programme": "BTech Computer Engineering", "year": "Final Year", "semester": "VII"}


@app.get("/students/{student_id}/attendance")
def get_attendance(student_id: str):
    """Per-subject attendance percentages."""
    student = _student(student_id)
    values = student["attendance"].values()
    return {"student_id": student_id.upper(), "attendance": _named(student["attendance"]),
            "overall_percentage": round(sum(values) / len(values), 1),
            "minimum_required": 75}


@app.get("/students/{student_id}/fees")
def get_fees(student_id: str):
    """Fee payment status."""
    return {"student_id": student_id.upper(), "fees": _student(student_id)["fees"]}


@app.get("/students/{student_id}/results")
def get_results(student_id: str):
    """In-semester (internal) marks per subject."""
    student = _student(student_id)
    marks = {
        SUBJECTS[code]: {"marks": m, "out_of": IN_SEM_MAX_MARKS,
                         "status": "Pass" if m >= IN_SEM_PASS_MARKS else "Below passing"}
        for code, m in student["results"].items()
    }
    return {"student_id": student_id.upper(), "exam": "In-Semester Examination (Sem VII)",
            "results": marks}


@app.get("/students/{student_id}/next-class")
def get_next_class(student_id: str, now: str | None = None):
    """
    The next lecture after the current time (pass ?now=2026-10-19T09:00 to
    test a specific moment). All demo students share the same class timetable.
    """
    _student(student_id)
    current = datetime.fromisoformat(now) if now else datetime.now()
    for day_offset in range(8):
        day = current + timedelta(days=day_offset)
        for start, end, code, room in WEEKLY_SCHEDULE.get(day.weekday(), []):
            start_dt = datetime.combine(day.date(), datetime.strptime(start, "%H:%M").time())
            if start_dt > current:
                return {"student_id": student_id.upper(), "next_class": {
                    "subject": SUBJECTS[code], "day": start_dt.strftime("%A"),
                    "date": start_dt.strftime("%Y-%m-%d"), "time": f"{start}-{end}", "room": room,
                }}
    return {"student_id": student_id.upper(), "next_class": None}


@app.get("/students/{student_id}/eligibility")
def get_eligibility(student_id: str):
    """Exam eligibility per subject, from the 75% / 65% attendance rules."""
    student = _student(student_id)
    eligibility = {
        SUBJECTS[code]: {"attendance": pct, "status": _eligibility_status(pct)}
        for code, pct in student["attendance"].items()
    }
    return {"student_id": student_id.upper(), "eligibility": eligibility}
