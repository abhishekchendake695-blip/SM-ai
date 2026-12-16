from __future__ import annotations
"""Table creation, admin bootstrap and the optional demo dataset."""
"""Create tables and bootstrap the first admin account.

Usage:
    python -m app.seed --demo
Environment:
    ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME
"""

import os

from sqlalchemy.orm import Session

from app.core import hash_password
from app.db import Base, SessionLocal, engine
from app.models import *  # noqa: F401,F403
from app.models import User, UserRole


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def bootstrap_admin(db: Session) -> User:
    email = os.getenv("ADMIN_EMAIL", "admin@smartattend.dev").lower()
    password = os.getenv("ADMIN_PASSWORD", "SmartAttend@123")
    name = os.getenv("ADMIN_NAME", "System Administrator")

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return existing

    admin = User(
        email=email,
        full_name=name,
        hashed_password=hash_password(password),
        role=UserRole.admin,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    print(f"Created admin account: {email} (change the password after first login)")
    return admin



"""Optional demo data loader.

    python -m app.seed --demo                  # departments, staff, students, 30 days of attendance
    python -m app.seed --demo --synthetic-templates
                                                 # ALSO creates clearly-labelled synthetic face templates
                                                   so the ML pipeline can be exercised without real faces

Every attendance row created here carries the note "DEMO DATA (seed script)" and every
synthetic template has source="synthetic-demo", so demo content can never be mistaken
for real attendance or real biometrics. Real face enrollment happens through the app.
"""

import argparse
import random
from datetime import date as date_type, timedelta

import numpy as np
from sqlalchemy.orm import Session

from app.core import settings
from app.core import hash_password
from app.db import SessionLocal
from app.models import AttendanceMethod, AttendanceRecord, AttendanceStatus
from app.models import ConsentStatus, FaceEmbedding, Student
from app.models import Department, Teacher, User, UserRole

DEMO_NOTE = "DEMO DATA (seed script)"

DEPARTMENTS = [
    ("Computer Science & Engineering", "CSE"),
    ("Information Technology", "IT"),
    ("Electronics & Telecommunication", "EXTC"),
    ("Mechanical Engineering", "MECH"),
]

FIRST_NAMES = [
    "Aarav", "Ananya", "Ishaan", "Diya", "Vivaan", "Aadhya", "Reyansh", "Saanvi",
    "Krishna", "Meera", "Arjun", "Riya", "Kabir", "Neha", "Rohan", "Tanvi",
    "Aditya", "Pooja", "Siddharth", "Shreya", "Nikhil", "Sneha", "Yash", "Kavya",
]
LAST_NAMES = [
    "Sharma", "Patil", "Iyer", "Deshmukh", "Nair", "Kulkarni", "Reddy", "Bhosale",
    "Menon", "Joshi", "Gupta", "Chavan", "Rao", "Mehta", "Pawar", "Verma",
]
CLASSES = ["FY-A", "SY-A", "TY-A", "TY-B"]


def seed(db: Session, *, synthetic_templates: bool = False) -> None:
    rng = random.Random(2026)

    departments = []
    for name, code in DEPARTMENTS:
        dept = db.query(Department).filter(Department.code == code).first()
        if not dept:
            dept = Department(name=name, code=code, head_of_department=f"Dr. {rng.choice(LAST_NAMES)}")
            db.add(dept)
        departments.append(dept)
    db.commit()

    # ---- staff accounts
    staff = [
        ("principal@smartattend.dev", "Dr. Ramesh Kulkarni", UserRole.admin, "ADM001", "Principal"),
        ("teacher@smartattend.dev", "Prof. Sunita Patil", UserRole.teacher, "EMP1001", "Assistant Professor"),
        ("teacher2@smartattend.dev", "Prof. Imran Sheikh", UserRole.teacher, "EMP1002", "Associate Professor"),
    ]
    for email, name, role, emp_id, designation in staff:
        if db.query(User).filter(User.email == email).first():
            continue
        user = User(
            email=email,
            full_name=name,
            hashed_password=hash_password(settings.demo_password),
            role=role,
        )
        db.add(user)
        db.flush()
        if role == UserRole.teacher:
            db.add(
                Teacher(
                    user_id=user.id,
                    employee_id=emp_id,
                    department_id=departments[0].id,
                    designation=designation,
                )
            )
    db.commit()

    # ---- students
    students: list[Student] = []
    for idx in range(24):
        roll = f"22{100 + idx}"
        if db.query(Student).filter(Student.roll_number == roll).first():
            continue
        first = FIRST_NAMES[idx % len(FIRST_NAMES)]
        last = LAST_NAMES[(idx * 3) % len(LAST_NAMES)]
        dept = departments[idx % len(departments)]
        student = Student(
            student_id=f"STU{roll}",
            roll_number=roll,
            full_name=f"{first} {last}",
            email=f"{first.lower()}.{last.lower()}{idx}@example.edu",
            phone=f"9{rng.randint(100000000, 999999999)}",
            department_id=dept.id,
            class_name=CLASSES[idx % len(CLASSES)],
            year=rng.choice([2, 3, 4]),
            consent_status=ConsentStatus.granted,
            consent_at=None,
        )
        db.add(student)
        students.append(student)
    db.commit()
    for s in students:
        db.refresh(s)

    all_students = db.query(Student).all()

    # ---- attendance history (last 30 days, weekdays only)
    today = date_type.today()
    propensities = {s.id: rng.uniform(0.62, 0.98) for s in all_students}
    created = 0
    for offset in range(29, -1, -1):
        day = today - timedelta(days=offset)
        if day.weekday() >= 5:  # skip weekends
            continue
        for student in all_students:
            if db.query(AttendanceRecord).filter(
                AttendanceRecord.student_id == student.id, AttendanceRecord.date == day
            ).first():
                continue
            roll = rng.random()
            if roll < propensities[student.id]:
                status = AttendanceStatus.present
            elif roll < propensities[student.id] + 0.07:
                status = AttendanceStatus.late
            else:
                status = AttendanceStatus.absent
            method = AttendanceMethod.face if status != AttendanceStatus.absent and rng.random() < 0.65 else AttendanceMethod.manual
            db.add(
                AttendanceRecord(
                    student_id=student.id,
                    date=day,
                    session_label="daily",
                    status=status,
                    method=method,
                    confidence=round(rng.uniform(0.76, 0.97), 4) if method == AttendanceMethod.face else None,
                    notes=DEMO_NOTE,
                )
            )
            created += 1
    db.commit()

    templates = 0
    if synthetic_templates:
        from app.vision import get_provider

        provider = get_provider()
        dim = provider.dimension
        for student in all_students:
            existing = db.query(FaceEmbedding).filter(FaceEmbedding.student_id == student.id).count()
            if existing:
                continue
            centroid = np.random.default_rng(student.id).normal(size=dim).astype(np.float32)
            centroid /= np.linalg.norm(centroid) or 1.0
            for sample_idx in range(4):
                noise = np.random.default_rng(student.id * 7 + sample_idx).normal(size=dim).astype(np.float32)
                noise *= 0.08 / (np.linalg.norm(noise) or 1.0)  # keep noise small relative to the centroid
                vec = centroid + noise
                vec /= np.linalg.norm(vec) or 1.0
                db.add(
                    FaceEmbedding(
                        student_id=student.id,
                        model_name=provider.name,
                        dimension=dim,
                        vector=FaceEmbedding.from_numpy(vec),
                        quality=0.9,
                        source="synthetic-demo",
                    )
                )
                templates += 1
        db.commit()

    print(f"Seeded {len(all_students)} students, {created} attendance rows, {templates} synthetic templates.")
    if templates:
        print("NOTE: synthetic templates exercise the ML pipeline only. They will not match real faces.")
    print("Demo logins (password: %s):" % settings.demo_password)
    print("  admin   principal@smartattend.dev")
    print("  teacher teacher@smartattend.dev")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load demo data into SmartAttend AI")
    parser.add_argument("--demo", action="store_true", help="create departments, staff, students and attendance")
    parser.add_argument("--synthetic-templates", action="store_true", help="also create synthetic face templates (labelled)")
    args = parser.parse_args()

    if not args.demo:
        parser.error("nothing to do: pass --demo")

    create_tables()
    db = SessionLocal()
    try:
        seed(db, synthetic_templates=args.synthetic_templates)
    finally:
        db.close()


if __name__ == "__main__":
    main()
