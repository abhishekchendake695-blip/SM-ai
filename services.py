from __future__ import annotations
"""Analytics, report rendering, audit trail and runtime settings."""
"""Audit trail helper."""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog
from app.models import User


def record(
    db: Session,
    *,
    action: str,
    entity: str,
    entity_id: str | int | None = None,
    actor: User | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> AuditLog:
    log = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else None,
        actor_role=actor.role.value if actor else None,
        action=action,
        entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(log)
    if commit:
        db.commit()
    return log

"""Runtime-editable settings persisted in the database (admin panel)."""

from sqlalchemy.orm import Session

from app.core import settings as env_settings
from app.models import SystemSetting

DEFAULTS: dict[str, str] = {
    "recognition_threshold": str(env_settings.recognition_threshold),
    "recognition_margin": str(env_settings.recognition_margin),
    "liveness_enabled": "true" if env_settings.liveness_enabled else "false",
    "min_face_samples": str(env_settings.min_face_samples),
}


def get_value(db: Session, key: str) -> str:
    row = db.get(SystemSetting, key)
    return row.value if row else DEFAULTS.get(key, "")


def get_float(db: Session, key: str, fallback: float) -> float:
    try:
        return float(get_value(db, key) or fallback)
    except (TypeError, ValueError):
        return fallback


def get_bool(db: Session, key: str, fallback: bool) -> bool:
    raw = (get_value(db, key) or "").strip().lower()
    if raw in ("true", "1", "yes", "on"):
        return True
    if raw in ("false", "0", "no", "off"):
        return False
    return fallback


def get_int(db: Session, key: str, fallback: int) -> int:
    try:
        return int(float(get_value(db, key) or fallback))
    except (TypeError, ValueError):
        return fallback


def set_value(db: Session, key: str, value: str) -> None:
    row = db.get(SystemSetting, key)
    if row:
        row.value = str(value)
    else:
        db.add(SystemSetting(key=key, value=str(value)))
    db.commit()


def recognition_config(db: Session) -> dict:
    return {
        "threshold": get_float(db, "recognition_threshold", env_settings.recognition_threshold),
        "margin": get_float(db, "recognition_margin", env_settings.recognition_margin),
        "liveness_enabled": get_bool(db, "liveness_enabled", env_settings.liveness_enabled),
        "min_face_samples": get_int(db, "min_face_samples", env_settings.min_face_samples),
    }

"""Analytics aggregations used by the dashboard, charts and alerts."""

from datetime import date as date_type, timedelta

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models import AttendanceMethod, AttendanceRecord, AttendanceStatus
from app.models import MLModel
from app.models import ConsentStatus, FaceEmbedding, Student
from app.models import Department, Teacher
from app.schemas import (
    DepartmentStat,
    LowAttendanceStudent,
    ModelMetricSummary,
    Overview,
    RecentActivity,
    StudentAnalytics,
    TrendPoint,
)

PRESENT_STATUSES = (AttendanceStatus.present, AttendanceStatus.late)


def _attended(status_counts: dict[str, int]) -> int:
    return status_counts.get("present", 0) + status_counts.get("late", 0)


def _pct(attended: int, total: int) -> float:
    return round((attended / total) * 100, 2) if total else 0.0


def _daily_counts(
    db: Session,
    since: date_type,
    until: date_type,
    *,
    department_id: int | None = None,
    class_name: str | None = None,
    student_id: int | None = None,
) -> dict[date_type, dict[str, int]]:
    q = (
        db.query(AttendanceRecord.date, AttendanceRecord.status, func.count(AttendanceRecord.id))
        .join(Student, AttendanceRecord.student_id == Student.id)
        .filter(AttendanceRecord.date >= since, AttendanceRecord.date <= until)
    )
    if department_id is not None:
        q = q.filter(Student.department_id == department_id)
    if class_name:
        q = q.filter(Student.class_name == class_name)
    if student_id is not None:
        q = q.filter(Student.id == student_id)

    out: dict[date_type, dict[str, int]] = {}
    for day, status, count in q.group_by(AttendanceRecord.date, AttendanceRecord.status).all():
        out.setdefault(day, {})[status.value if hasattr(status, "value") else str(status)] = int(count)
    return out


def trend(
    db: Session,
    days: int = 14,
    *,
    department_id: int | None = None,
    class_name: str | None = None,
    student_id: int | None = None,
) -> list[TrendPoint]:
    until = date_type.today()
    since = until - timedelta(days=days - 1)
    counts = _daily_counts(
        db, since, until, department_id=department_id, class_name=class_name, student_id=student_id
    )
    points: list[TrendPoint] = []
    for i in range(days):
        day = since + timedelta(days=i)
        c = counts.get(day, {})
        present = c.get("present", 0)
        absent = c.get("absent", 0)
        late = c.get("late", 0)
        total = present + absent + late
        points.append(
            TrendPoint(
                date=day,
                present=present,
                absent=absent,
                late=late,
                percentage=_pct(_attended(c), total),
            )
        )
    return points


def attendance_summary(
    db: Session,
    day: date_type | None = None,
    *,
    department_id: int | None = None,
    class_name: str | None = None,
) -> dict:
    day = day or date_type.today()
    sq = db.query(Student.id).filter(Student.is_active.is_(True))
    if department_id is not None:
        sq = sq.filter(Student.department_id == department_id)
    if class_name:
        sq = sq.filter(Student.class_name == class_name)
    total_students = sq.count()

    q = (
        db.query(AttendanceRecord.status, func.count(AttendanceRecord.id))
        .join(Student, AttendanceRecord.student_id == Student.id)
        .filter(AttendanceRecord.date == day, Student.is_active.is_(True))
    )
    if department_id is not None:
        q = q.filter(Student.department_id == department_id)
    if class_name:
        q = q.filter(Student.class_name == class_name)
    counts = {s.value: int(c) for s, c in q.group_by(AttendanceRecord.status).all()}

    present = counts.get("present", 0)
    absent = counts.get("absent", 0)
    late = counts.get("late", 0)
    marked = present + absent + late
    return {
        "date": day,
        "total_students": total_students,
        "present": present,
        "absent": absent,
        "late": late,
        "unmarked": max(total_students - marked, 0),
        "attendance_percentage": _pct(present + late, total_students),
    }


def department_stats(db: Session, day: date_type | None = None) -> list[DepartmentStat]:
    day = day or date_type.today()
    rows = (
        db.query(
            Department.id,
            Department.name,
            func.count(func.distinct(Student.id)),
        )
        .outerjoin(Student, (Student.department_id == Department.id) & (Student.is_active.is_(True)))
        .group_by(Department.id, Department.name)
        .order_by(Department.name)
        .all()
    )
    present_rows = (
        db.query(Student.department_id, func.count(AttendanceRecord.id))
        .join(AttendanceRecord, AttendanceRecord.student_id == Student.id)
        .filter(AttendanceRecord.date == day, AttendanceRecord.status.in_([s.value for s in PRESENT_STATUSES]))
        .group_by(Student.department_id)
        .all()
    )
    present_map = {dept_id: int(c) for dept_id, c in present_rows}

    out = [
        DepartmentStat(
            department_id=dept_id,
            department=name,
            students=int(students),
            present_today=present_map.get(dept_id, 0),
            attendance_percentage=_pct(present_map.get(dept_id, 0), int(students)),
        )
        for dept_id, name, students in rows
    ]

    unassigned = (
        db.query(func.count(Student.id))
        .filter(Student.is_active.is_(True), Student.department_id.is_(None))
        .scalar()
        or 0
    )
    if unassigned:
        out.append(
            DepartmentStat(
                department_id=None,
                department="Unassigned",
                students=int(unassigned),
                present_today=0,
                attendance_percentage=0.0,
            )
        )
    return out


def _model_summaries(db: Session) -> list[ModelMetricSummary]:
    models = db.query(MLModel).order_by(MLModel.trained_at.desc()).limit(12).all()
    out: list[ModelMetricSummary] = []
    for m in models:
        metrics = m.metrics or {}
        out.append(
            ModelMetricSummary(
                id=m.id,
                name=m.name,
                algorithm=m.algorithm,
                task=m.task,
                accuracy=metrics.get("accuracy"),
                f1_score=metrics.get("f1_score"),
                trained_at=m.trained_at,
                n_samples=m.n_samples,
            )
        )
    return out


def overview(db: Session, days: int = 14) -> Overview:
    today = date_type.today()
    summary = attendance_summary(db, today)

    total_students = db.query(func.count(Student.id)).scalar() or 0
    active_students = db.query(func.count(Student.id)).filter(Student.is_active.is_(True)).scalar() or 0
    total_teachers = db.query(func.count(Teacher.id)).scalar() or 0
    total_departments = db.query(func.count(Department.id)).scalar() or 0

    enrolled = (
        db.query(func.count(func.distinct(FaceEmbedding.student_id)))
        .join(Student, FaceEmbedding.student_id == Student.id)
        .filter(Student.is_active.is_(True))
        .scalar()
        or 0
    )

    since30 = today - timedelta(days=29)
    counts30 = _daily_counts(db, since30, today)
    attended30 = sum(_attended(c) for c in counts30.values())
    total30 = sum(sum(c.values()) for c in counts30.values())

    recent_rows = (
        db.query(AttendanceRecord, Student)
        .join(Student, AttendanceRecord.student_id == Student.id)
        .order_by(AttendanceRecord.marked_at.desc())
        .limit(8)
        .all()
    )
    recent = [
        RecentActivity(
            id=rec.id,
            student_name=stu.full_name,
            roll_number=stu.roll_number,
            status=rec.status,
            method=rec.method,
            marked_at=rec.marked_at,
            confidence=rec.confidence,
        )
        for rec, stu in recent_rows
    ]

    low = low_attendance(db, threshold=75.0, limit=1000)
    anomalies = db.query(MLModel).filter(MLModel.task == "anomaly", MLModel.is_active.is_(True)).first()

    return Overview(
        total_students=int(total_students),
        active_students=int(active_students),
        present_today=summary["present"],
        absent_today=summary["absent"],
        late_today=summary["late"],
        unmarked_today=summary["unmarked"],
        attendance_percentage_today=summary["attendance_percentage"],
        attendance_percentage_30d=_pct(attended30, total30),
        total_teachers=int(total_teachers),
        total_departments=int(total_departments),
        enrolled_faces=int(enrolled),
        students_without_faces=max(int(active_students) - int(enrolled), 0),
        trend=trend(db, days),
        departments=department_stats(db, today),
        recent_activity=recent,
        model_metrics=_model_summaries(db),
        low_attendance_count=len(low),
        anomalies_open=int((anomalies.metrics or {}).get("n_anomalies", 0)) if anomalies else 0,
    )


def low_attendance(db: Session, threshold: float = 75.0, limit: int = 50, days: int = 30) -> list[LowAttendanceStudent]:
    since = date_type.today() - timedelta(days=days)
    rows = (
        db.query(
            Student.id,
            Student.student_id,
            Student.full_name,
            Student.roll_number,
            Student.class_name,
            Department.name,
            func.count(AttendanceRecord.id),
            func.sum(case((AttendanceRecord.status.in_([s.value for s in PRESENT_STATUSES]), 1), else_=0)),
        )
        .outerjoin(AttendanceRecord, (AttendanceRecord.student_id == Student.id) & (AttendanceRecord.date >= since))
        .outerjoin(Department, Student.department_id == Department.id)
        .filter(Student.is_active.is_(True))
        .group_by(
            Student.id, Student.student_id, Student.full_name, Student.roll_number, Student.class_name, Department.name
        )
        .all()
    )
    out: list[LowAttendanceStudent] = []
    for sid, code, name, roll, cls, dept, total, present in rows:
        total = int(total or 0)
        present = int(present or 0)
        pct = _pct(present, total)
        if total == 0:
            risk = "no_data"
        elif pct < threshold - 15:
            risk = "critical"
        elif pct < threshold:
            risk = "high"
        elif pct < threshold + 5:
            risk = "watch"
        else:
            continue
        out.append(
            LowAttendanceStudent(
                student_id=sid,
                student_code=code,
                full_name=name,
                roll_number=roll,
                class_name=cls,
                department_name=dept,
                total_sessions=total,
                present_sessions=present,
                attendance_percentage=pct,
                risk_level=risk,
            )
        )
    out.sort(key=lambda s: (s.risk_level != "critical", s.attendance_percentage))
    return out[:limit]


def student_analytics(db: Session, student_id: int, days: int = 30) -> StudentAnalytics:
    student = db.get(Student, student_id)
    if student is None:
        raise ValueError("Student not found")

    since = date_type.today() - timedelta(days=days - 1)
    rows = (
        db.query(AttendanceRecord.status, func.count(AttendanceRecord.id))
        .filter(AttendanceRecord.student_id == student_id, AttendanceRecord.date >= since)
        .group_by(AttendanceRecord.status)
        .all()
    )
    counts = {s.value: int(c) for s, c in rows}
    present = counts.get("present", 0)
    absent = counts.get("absent", 0)
    late = counts.get("late", 0)
    total = present + absent + late

    predicted = None
    predicted_label = None
    try:
        from app import ml as ml_engine

        result = ml_engine.predict_attendance(db, student_id)
        predicted = result["probability"]
        predicted_label = result["label"]
    except Exception:  # noqa: BLE001 - prediction is optional
        predicted = None

    return StudentAnalytics(
        student_id=student_id,
        full_name=student.full_name,
        attendance_percentage=_pct(present + late, total),
        present=present,
        absent=absent,
        late=late,
        trend=trend(db, days=min(days, 30), student_id=student_id),
        predicted_next_attendance=predicted,
        predicted_label=predicted_label,
    )

"""Report generation: CSV, Excel and PDF exports built from real attendance rows."""

import csv
import io
from datetime import date as date_type
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models import AttendanceRecord
from app.models import Student
from app.models import Department

COLUMNS = [
    ("Date", "date"),
    ("Student ID", "student_code"),
    ("Roll No", "roll_number"),
    ("Name", "student_name"),
    ("Department", "department"),
    ("Class", "class_name"),
    ("Status", "status"),
    ("Method", "method"),
    ("Marked At", "marked_at"),
    ("Confidence", "confidence"),
    ("Corrected", "is_corrected"),
    ("Notes", "notes"),
]


def fetch_rows(
    db: Session,
    *,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    student_id: int | None = None,
    department_id: int | None = None,
    class_name: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    q = (
        db.query(AttendanceRecord, Student, Department)
        .join(Student, AttendanceRecord.student_id == Student.id)
        .outerjoin(Department, Student.department_id == Department.id)
    )
    if date_from:
        q = q.filter(AttendanceRecord.date >= date_from)
    if date_to:
        q = q.filter(AttendanceRecord.date <= date_to)
    if student_id is not None:
        q = q.filter(Student.id == student_id)
    if department_id is not None:
        q = q.filter(Student.department_id == department_id)
    if class_name:
        q = q.filter(Student.class_name == class_name)
    if status:
        q = q.filter(AttendanceRecord.status == status)

    rows: list[dict[str, Any]] = []
    for rec, stu, dept in q.order_by(AttendanceRecord.date.desc(), Student.roll_number).all():
        rows.append(
            {
                "date": rec.date.isoformat(),
                "student_code": stu.student_id,
                "roll_number": stu.roll_number,
                "student_name": stu.full_name,
                "department": dept.name if dept else "",
                "class_name": stu.class_name,
                "status": rec.status.value,
                "method": rec.method.value,
                "marked_at": rec.marked_at.strftime("%Y-%m-%d %H:%M"),
                "confidence": "" if rec.confidence is None else f"{rec.confidence:.3f}",
                "is_corrected": "yes" if rec.is_corrected else "no",
                "notes": rec.notes or "",
            }
        )
    return rows


def to_csv(rows: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([label for label, _ in COLUMNS])
    for row in rows:
        writer.writerow([row.get(key, "") for _, key in COLUMNS])
    return buf.getvalue().encode("utf-8")


def to_xlsx(rows: list[dict[str, Any]], title: str = "Attendance Report") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    header_fill = PatternFill("solid", fgColor="1E293B")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    ws.append([label for label, _ in COLUMNS])
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in rows:
        ws.append([row.get(k, "") for _, k in COLUMNS])

    widths = [12, 14, 12, 26, 20, 12, 10, 10, 17, 11, 10, 28]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{max(len(rows) + 1, 2)}"

    meta = wb.create_sheet("Report Info")
    meta.append(["Report", title])
    meta.append(["Generated", date_type.today().isoformat()])
    meta.append(["Rows", len(rows)])
    meta.append(["Source", "SmartAttend AI attendance database"])
    meta.column_dimensions["A"].width = 18
    meta.column_dimensions["B"].width = 46

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_pdf(
    rows: list[dict[str, Any]],
    *,
    title: str = "Attendance Report",
    subtitle: str = "",
    summary: dict[str, Any] | None = None,
    max_rows: int = 600,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=title,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=17, textColor=colors.HexColor("#0f172a"))
    small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#475569"))
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=7.5, leading=9)

    story: list[Any] = [Paragraph(title, h1)]
    if subtitle:
        story.append(Paragraph(subtitle, small))
    story.append(Paragraph(f"Generated {date_type.today().strftime('%d %b %Y')} · {len(rows)} record(s)", small))
    story.append(Spacer(1, 6 * mm))

    if summary:
        pairs = [[Paragraph(f"<b>{k}</b>", cell), Paragraph(str(v), cell)] for k, v in summary.items()]
        summary_table = Table(pairs, colWidths=[45 * mm, 35 * mm])
        summary_table.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        story.append(summary_table)
        story.append(Spacer(1, 6 * mm))

    headers = ["Date", "Roll No", "Name", "Department", "Class", "Status", "Method", "Marked At"]
    keys = ["date", "roll_number", "student_name", "department", "class_name", "status", "method", "marked_at"]
    data = [[Paragraph(f"<b>{h}</b>", cell) for h in headers]]
    for row in rows[:max_rows]:
        data.append([Paragraph(str(row.get(k, "")), cell) for k in keys])

    table = Table(
        data,
        repeatRows=1,
        colWidths=[22 * mm, 22 * mm, 48 * mm, 42 * mm, 22 * mm, 18 * mm, 18 * mm, 30 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(table)
    if len(rows) > max_rows:
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph(f"Showing the first {max_rows} rows of {len(rows)}. Export CSV or Excel for the full set.", small))
    doc.build(story)
    return buf.getvalue()


# Module-style aliases so routes can keep using `audit.record(...)`, `analytics.overview(...)` etc.
import sys as _sys

audit = _sys.modules[__name__]
settings_store = _sys.modules[__name__]
analytics = _sys.modules[__name__]
reports = _sys.modules[__name__]
