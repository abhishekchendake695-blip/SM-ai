from __future__ import annotations
"""HTTP layer: auth dependencies and all routes, grouped per feature area."""
"""FastAPI dependencies: current user, role guards, request context."""
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core import decode_token
from app.db import get_db
from app.models import Teacher, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", {"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except JWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token", {"WWW-Authenticate": "Bearer"})

    user = db.get(User, int(payload.get("sub", 0)))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")
    return user


def require_roles(*roles: UserRole) -> Callable[[User], User]:
    allowed = {r.value for r in roles}

    def _guard(user: User = Depends(get_current_user)) -> User:
        if user.role.value not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
        return user

    return _guard


require_admin = require_roles(UserRole.admin)
require_staff = require_roles(UserRole.admin, UserRole.teacher)


def get_current_teacher(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Teacher | None:
    if user.role != UserRole.teacher:
        return None
    return db.query(Teacher).filter(Teacher.user_id == user.id).first()


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


"""Authentication endpoints: login, session identity, password reset/change."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jose import JWTError
from sqlalchemy.orm import Session

from app.core import settings

from app.core import (
    create_access_token,
    create_reset_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db import get_db
from app.models import utcnow
from app.models import User
from app.schemas import (
    ChangePassword,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetRequestOut,
    TokenResponse,
    UserOut,
)
from app.schemas import Message
from app.services import audit

r_auth = APIRouter(prefix="/auth", tags=["auth"])


@r_auth.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        audit.record(
            db,
            action="login_failed",
            entity="user",
            entity_id=payload.email,
            details={"email": payload.email},
            ip_address=client_ip(request),
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled")

    user.last_login_at = utcnow()
    db.commit()
    audit.record(
        db,
        action="login",
        entity="user",
        entity_id=user.id,
        actor=user,
        ip_address=client_ip(request),
        details={"role": user.role.value},
    )
    return TokenResponse(
        access_token=create_access_token(str(user.id), user.role.value),
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserOut.model_validate(user),
    )


@r_auth.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


@r_auth.post("/logout", response_model=Message)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    # Tokens are stateless; the client discards them. The event is audited either way.
    audit.record(db, action="logout", entity="user", entity_id=user.id, actor=user, ip_address=client_ip(request))
    return Message(detail="Signed out")


@r_auth.post("/forgot-password", response_model=PasswordResetRequestOut)
def forgot_password(payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)) -> PasswordResetRequestOut:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    generic = "If that email belongs to an account, a reset link has been issued."
    if user is None or not user.is_active:
        # Do not leak account existence.
        return PasswordResetRequestOut(detail=generic)

    token = create_reset_token(user.email)
    audit.record(
        db,
        action="password_reset_requested",
        entity="user",
        entity_id=user.id,
        details={"email": user.email},
        ip_address=client_ip(request),
    )
    return PasswordResetRequestOut(
        detail=generic,
        reset_token=token if settings.environment != "production" else None,
        expires_in_minutes=settings.reset_token_expire_minutes,
    )


@r_auth.post("/reset-password", response_model=Message)
def reset_password(payload: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)) -> Message:
    try:
        data = decode_token(payload.token, expected_type="password_reset")
    except JWTError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired")

    user = db.query(User).filter(User.email == data.get("sub", "")).first()
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired")

    user.hashed_password = hash_password(payload.new_password)
    user.must_change_password = False
    db.commit()
    audit.record(
        db,
        action="password_reset",
        entity="user",
        entity_id=user.id,
        actor=user,
        ip_address=client_ip(request),
    )
    return Message(detail="Password updated. You can sign in now.")


@r_auth.post("/change-password", response_model=Message)
def change_password(
    payload: ChangePassword,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Message:
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.hashed_password = hash_password(payload.new_password)
    db.commit()
    audit.record(db, action="password_changed", entity="user", entity_id=user.id, actor=user, ip_address=client_ip(request))
    return Message(detail="Password changed")

"""Staff/user management (admin) and department CRUD."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session


from app.core import hash_password
from app.db import get_db
from app.models import Student
from app.models import Department, Teacher, User, UserRole
from app.schemas import UserCreate, UserOut, UserUpdate
from app.schemas import Message
from app.schemas import DepartmentCreate, DepartmentOut, DepartmentUpdate
from app.services import audit

r_admin = APIRouter(tags=["admin"])


# --------------------------------------------------------------------------- users
@r_admin.get("/users", response_model=list[UserOut])
def list_users(
    role: UserRole | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[UserOut]:
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(func.lower(User.full_name).like(like) | func.lower(User.email).like(like))
    return [UserOut.model_validate(u) for u in query.order_by(User.created_at.desc()).all()]


@r_admin.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists")

    user = User(
        email=email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    if payload.role == UserRole.teacher:
        employee_id = payload.employee_id or f"EMP{user.id:04d}"
        if db.query(Teacher).filter(Teacher.employee_id == employee_id).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "Employee ID already in use")
        db.add(
            Teacher(
                user_id=user.id,
                employee_id=employee_id,
                department_id=payload.department_id,
                designation=payload.designation,
                phone=payload.phone,
            )
        )

    db.commit()
    db.refresh(user)
    audit.record(
        db,
        action="user_created",
        entity="user",
        entity_id=user.id,
        actor=admin,
        details={"email": user.email, "role": user.role.value},
        ip_address=client_ip(request),
    )
    return UserOut.model_validate(user)


@r_admin.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if field in {"designation", "phone", "department_id"}:
            continue
        setattr(user, field, value)
    teacher = db.query(Teacher).filter(Teacher.user_id == user.id).first()
    if teacher:
        for field in ("designation", "phone", "department_id"):
            if field in data:
                setattr(teacher, field, data[field])
    db.commit()
    db.refresh(user)
    audit.record(
        db,
        action="user_updated",
        entity="user",
        entity_id=user.id,
        actor=admin,
        details={"fields": list(data.keys())},
        ip_address=client_ip(request),
    )
    return UserOut.model_validate(user)


@r_admin.delete("/users/{user_id}", response_model=Message)
def delete_user(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Message:
    if user_id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    db.query(Student).filter(Student.user_id == user.id).update({Student.user_id: None})
    db.delete(user)
    db.commit()
    audit.record(
        db,
        action="user_deleted",
        entity="user",
        entity_id=user_id,
        actor=admin,
        details={"email": user.email},
        ip_address=client_ip(request),
    )
    return Message(detail="User deleted")


# --------------------------------------------------------------------------- departments
@r_admin.get("/departments", response_model=list[DepartmentOut])
def list_departments(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> list[DepartmentOut]:
    counts = dict(
        db.query(Student.department_id, func.count(Student.id))
        .filter(Student.is_active.is_(True))
        .group_by(Student.department_id)
        .all()
    )
    out: list[DepartmentOut] = []
    for dept in db.query(Department).order_by(Department.name).all():
        item = DepartmentOut.model_validate(dept)
        item.student_count = int(counts.get(dept.id, 0))
        out.append(item)
    return out


@r_admin.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> DepartmentOut:
    if db.query(Department).filter((Department.code == payload.code) | (Department.name == payload.name)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "A department with this name or code already exists")
    dept = Department(**payload.model_dump())
    db.add(dept)
    db.commit()
    db.refresh(dept)
    audit.record(db, action="department_created", entity="department", entity_id=dept.id, actor=admin, details={"code": dept.code}, ip_address=client_ip(request))
    return DepartmentOut.model_validate(dept)


@r_admin.patch("/departments/{dept_id}", response_model=DepartmentOut)
def update_department(
    dept_id: int,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> DepartmentOut:
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(dept, field, value)
    db.commit()
    db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@r_admin.delete("/departments/{dept_id}", response_model=Message)
def delete_department(
    dept_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Message:
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    in_use = db.query(Student).filter(Student.department_id == dept_id).count()
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{in_use} student(s) still belong to this department")
    db.delete(dept)
    db.commit()
    return Message(detail="Department deleted")

"""Student registry, biometric consent and face enrollment."""

import math
import uuid
from datetime import date as date_type, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app.core import settings

from app.core import hash_password
from app.db import get_db
from app.models import AttendanceRecord, AttendanceStatus
from app.models import utcnow
from app.models import ConsentStatus, FaceEmbedding, Student
from app.models import Department, User, UserRole
from app.schemas import AttendanceOut
from app.schemas import Message, Page
from app.schemas import (
    ConsentRequest,
    EnrollmentResult,
    FaceSampleOut,
    StudentCreate,
    StudentDetail,
    StudentOut,
    StudentUpdate,
)
from app.services import audit, settings_store
from app import vision as face_service
from app import vision as embedding_service

r_students = APIRouter(prefix="/students", tags=["students"])


# --------------------------------------------------------------------------- serialisation helpers
def _face_counts(db: Session) -> dict[int, int]:
    rows = db.query(FaceEmbedding.student_id, func.count(FaceEmbedding.id)).group_by(FaceEmbedding.student_id).all()
    return {sid: int(c) for sid, c in rows}


def _attendance_rates(db: Session) -> dict[int, float]:
    rows = (
        db.query(
            AttendanceRecord.student_id,
            func.count(AttendanceRecord.id),
            func.sum(case((AttendanceRecord.status.in_(["present", "late"]), 1), else_=0)),
        )
        .group_by(AttendanceRecord.student_id)
        .all()
    )
    out: dict[int, float] = {}
    for sid, total, present in rows:
        total = int(total or 0)
        out[sid] = round((int(present or 0) / total) * 100, 2) if total else 0.0
    return out


def _serialize(student: Student, faces: int, rate: float | None) -> StudentOut:
    return StudentOut(
        id=student.id,
        student_id=student.student_id,
        roll_number=student.roll_number,
        full_name=student.full_name,
        email=student.email,
        phone=student.phone,
        department_id=student.department_id,
        department_name=student.department.name if student.department else None,
        class_name=student.class_name,
        year=student.year,
        is_active=student.is_active,
        consent_status=student.consent_status,
        consent_at=student.consent_at,
        face_samples=faces,
        attendance_percentage=rate,
        created_at=student.created_at,
    )


def _get_or_404(db: Session, student_id: int) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return student


# --------------------------------------------------------------------------- CRUD
@r_students.get("", response_model=Page[StudentOut])
def list_students(
    q: str | None = Query(default=None, description="Search name, roll number, student ID or email"),
    department_id: int | None = None,
    class_name: str | None = None,
    consent: ConsentStatus | None = None,
    is_active: bool | None = True,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[StudentOut]:
    query = db.query(Student)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.filter(
            or_(
                func.lower(Student.full_name).like(like),
                func.lower(Student.roll_number).like(like),
                func.lower(Student.student_id).like(like),
                func.lower(func.coalesce(Student.email, "")).like(like),
            )
        )
    if department_id is not None:
        query = query.filter(Student.department_id == department_id)
    if class_name:
        query = query.filter(Student.class_name == class_name)
    if consent is not None:
        query = query.filter(Student.consent_status == consent)
    if is_active is not None:
        query = query.filter(Student.is_active.is_(is_active))

    total = query.count()
    rows = query.order_by(Student.full_name).offset((page - 1) * page_size).limit(page_size).all()
    faces = _face_counts(db)
    rates = _attendance_rates(db)
    return Page[StudentOut](
        items=[_serialize(s, faces.get(s.id, 0), rates.get(s.id)) for s in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(math.ceil(total / page_size), 1),
    )


@r_students.post("", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> StudentOut:
    if db.query(Student).filter(Student.student_id == payload.student_id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Student ID already exists")
    if db.query(Student).filter(Student.roll_number == payload.roll_number).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Roll number already exists")
    if payload.email and db.query(Student).filter(func.lower(Student.email) == payload.email.lower()).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "A student with this email already exists")
    if payload.department_id and db.get(Department, payload.department_id) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Department not found")

    student = Student(
        student_id=payload.student_id.strip(),
        roll_number=payload.roll_number.strip(),
        full_name=payload.full_name.strip(),
        email=payload.email.lower() if payload.email else None,
        phone=payload.phone,
        department_id=payload.department_id,
        class_name=payload.class_name.strip(),
        year=payload.year,
        is_active=payload.is_active,
    )
    db.add(student)
    db.flush()

    if payload.create_login:
        email = payload.email
        if not email:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "An email is required to create a student login")
        if db.query(User).filter(User.email == email.lower()).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "A login with this email already exists")
        user = User(
            email=email.lower(),
            full_name=student.full_name,
            hashed_password=hash_password(payload.password or settings.demo_password),
            role=UserRole.student,
            must_change_password=payload.password is None,
        )
        db.add(user)
        db.flush()
        student.user_id = user.id

    db.commit()
    db.refresh(student)
    audit.record(
        db,
        action="student_created",
        entity="student",
        entity_id=student.id,
        actor=actor,
        details={"roll_number": student.roll_number, "class_name": student.class_name},
        ip_address=client_ip(request),
    )
    return _serialize(student, 0, None)


@r_students.get("/classes", response_model=list[str])
def list_classes(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> list[str]:
    rows = db.query(Student.class_name).filter(Student.is_active.is_(True)).distinct().order_by(Student.class_name).all()
    return [r[0] for r in rows]


@r_students.get("/{student_id}", response_model=StudentDetail)
def get_student(
    student_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> StudentDetail:
    student = _get_or_404(db, student_id)
    faces = _face_counts(db).get(student.id, 0)
    rates = _attendance_rates(db).get(student.id)
    total = db.query(func.count(AttendanceRecord.id)).filter(AttendanceRecord.student_id == student.id).scalar() or 0
    present = (
        db.query(func.count(AttendanceRecord.id))
        .filter(
            AttendanceRecord.student_id == student.id,
            AttendanceRecord.status.in_([AttendanceStatus.present.value, AttendanceStatus.late.value]),
        )
        .scalar()
        or 0
    )
    base = _serialize(student, faces, rates)
    return StudentDetail(
        **base.model_dump(),
        consent_reference=student.consent_reference,
        consent_notes=student.consent_notes,
        has_login=student.user_id is not None,
        present_days=int(present),
        total_days=int(total),
    )


@r_students.patch("/{student_id}", response_model=StudentOut)
def update_student(
    student_id: int,
    payload: StudentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> StudentOut:
    student = _get_or_404(db, student_id)
    data = payload.model_dump(exclude_unset=True)

    if "roll_number" in data and data["roll_number"] != student.roll_number:
        if db.query(Student).filter(Student.roll_number == data["roll_number"], Student.id != student.id).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "Roll number already exists")
    if "email" in data and data["email"]:
        data["email"] = data["email"].lower()
        if db.query(Student).filter(Student.email == data["email"], Student.id != student.id).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "A student with this email already exists")
    if data.get("department_id") and db.get(Department, data["department_id"]) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Department not found")

    for field, value in data.items():
        setattr(student, field, value)
    db.commit()
    db.refresh(student)
    audit.record(
        db,
        action="student_updated",
        entity="student",
        entity_id=student.id,
        actor=actor,
        details={"fields": list(data.keys())},
        ip_address=client_ip(request),
    )
    return _serialize(student, _face_counts(db).get(student.id, 0), _attendance_rates(db).get(student.id))


@r_students.delete("/{student_id}", response_model=Message)
def delete_student(
    student_id: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> Message:
    student = _get_or_404(db, student_id)
    name = student.full_name
    photo = student.photo_path
    db.delete(student)
    db.commit()
    if photo:
        Path(photo).unlink(missing_ok=True)
    audit.record(
        db,
        action="student_deleted",
        entity="student",
        entity_id=student_id,
        actor=actor,
        details={"name": name, "biometric_templates_deleted": True},
        ip_address=client_ip(request),
    )
    return Message(detail=f"{name} and all biometric templates were deleted")


# --------------------------------------------------------------------------- consent
@r_students.post("/{student_id}/consent", response_model=StudentDetail)
def set_consent(
    student_id: int,
    payload: ConsentRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> StudentDetail:
    student = _get_or_404(db, student_id)
    if payload.granted:
        student.consent_status = ConsentStatus.granted
        student.consent_at = utcnow()
        student.consent_reference = payload.reference
        student.consent_notes = payload.notes
        action = "biometric_consent_granted"
    else:
        student.consent_status = ConsentStatus.revoked
        student.consent_at = None
        deleted = db.query(FaceEmbedding).filter(FaceEmbedding.student_id == student.id).delete()
        action = "biometric_consent_revoked"
        if deleted:
            audit.record(
                db,
                action="biometric_templates_deleted",
                entity="student",
                entity_id=student.id,
                actor=actor,
                details={"count": int(deleted), "reason": "consent revoked"},
                ip_address=client_ip(request),
                commit=False,
            )
    db.commit()
    db.refresh(student)
    audit.record(
        db,
        action=action,
        entity="student",
        entity_id=student.id,
        actor=actor,
        details={"reference": payload.reference},
        ip_address=client_ip(request),
    )
    return get_student(student.id, db, actor)


# --------------------------------------------------------------------------- face enrollment
@r_students.post("/{student_id}/faces", response_model=EnrollmentResult)
def enroll_face(
    student_id: int,
    request: Request,
    file: UploadFile | None = File(default=None),
    image_base64: str | None = Form(default=None),
    source: str = Form(default="enrollment"),
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> EnrollmentResult:
    student = _get_or_404(db, student_id)
    if student.consent_status != ConsentStatus.granted:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Consent must be recorded before any face sample is captured",
        )

    if file is not None:
        payload = file.file.read()
    elif image_base64:
        payload = None
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Provide a 'file' upload or an 'image_base64' field")

    try:
        img = (
            face_service.decode_image_bytes(payload)
            if payload is not None
            else face_service.decode_base64_image(image_base64 or "")
        )
    except face_service.FaceError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    img = face_service.shrink(img)
    detections = face_service.detect_faces(img, max_faces=2)
    messages: list[str] = []

    if not detections:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "No face detected. Move closer and use even lighting.")
    if len(detections) > 1:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Multiple faces detected. Capture one student at a time.")

    det = detections[0]
    if det.quality < 0.25:
        messages.append("Low-quality sample stored; capture again in better light for accuracy")

    vec = embedding_service.embed_face(det.crop)
    backend = embedding_service.backend_name()
    existing = (
        db.query(FaceEmbedding)
        .filter(FaceEmbedding.student_id == student.id, FaceEmbedding.model_name == backend)
        .count()
    )
    max_samples = 8
    if existing >= max_samples:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This student already has {existing} samples (maximum {max_samples}). Delete old samples first.",
        )

    db.add(
        FaceEmbedding(
            student_id=student.id,
            model_name=backend,
            dimension=int(vec.shape[0]),
            vector=FaceEmbedding.from_numpy(vec),
            quality=det.quality,
            source=source,
        )
    )

    if not student.photo_path:
        path = settings.faces_dir / f"student-{student.id}-{uuid.uuid4().hex[:8]}.jpg"
        path.write_bytes(face_service.to_jpeg(det.crop))
        student.photo_path = str(path)

    db.commit()
    total = existing + 1
    audit.record(
        db,
        action="face_sample_enrolled",
        entity="student",
        entity_id=student.id,
        actor=actor,
        details={"backend": backend, "quality": det.quality, "samples": total},
        ip_address=client_ip(request),
    )
    if total < settings_store.get_int(db, "min_face_samples", settings.min_face_samples):
        messages.append(f"{total} sample(s) stored. At least {settings.min_face_samples} are recommended for reliable matching.")

    return EnrollmentResult(added=1, rejected=0, face_samples=total, messages=messages)


@r_students.get("/{student_id}/faces", response_model=list[FaceSampleOut])
def list_faces(
    student_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
) -> list[FaceSampleOut]:
    _get_or_404(db, student_id)
    rows = (
        db.query(FaceEmbedding)
        .filter(FaceEmbedding.student_id == student_id)
        .order_by(FaceEmbedding.created_at.desc())
        .all()
    )
    # vectors are never serialised
    return [
        FaceSampleOut(
            id=r.id,
            model_name=r.model_name,
            dimension=r.dimension,
            quality=r.quality,
            source=r.source,
            created_at=r.created_at,
        )
        for r in rows
    ]


@r_students.delete("/{student_id}/faces", response_model=Message)
def delete_all_faces(
    student_id: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> Message:
    student = _get_or_404(db, student_id)
    deleted = db.query(FaceEmbedding).filter(FaceEmbedding.student_id == student.id).delete()
    if student.photo_path:
        Path(student.photo_path).unlink(missing_ok=True)
        student.photo_path = None
    db.commit()
    audit.record(
        db,
        action="biometric_templates_deleted",
        entity="student",
        entity_id=student.id,
        actor=actor,
        details={"count": int(deleted)},
        ip_address=client_ip(request),
    )
    return Message(detail=f"{deleted} face template(s) deleted")


@r_students.delete("/{student_id}/faces/{face_id}", response_model=Message)
def delete_face(
    student_id: int,
    face_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> Message:
    row = db.query(FaceEmbedding).filter(FaceEmbedding.id == face_id, FaceEmbedding.student_id == student_id).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Face sample not found")
    db.delete(row)
    db.commit()
    return Message(detail="Face sample deleted")


# --------------------------------------------------------------------------- attendance history
@r_students.get("/{student_id}/attendance", response_model=list[AttendanceOut])
def student_attendance(
    student_id: int,
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[AttendanceOut]:
    student = _get_or_404(db, student_id)
    since = date_type.today() - timedelta(days=days)
    rows = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.student_id == student.id, AttendanceRecord.date >= since)
        .order_by(AttendanceRecord.date.desc())
        .all()
    )
    return [
        AttendanceOut(
            id=r.id,
            student_id=r.student_id,
            student_name=student.full_name,
            roll_number=student.roll_number,
            class_name=student.class_name,
            department_name=student.department.name if student.department else None,
            date=r.date,
            session_label=r.session_label,
            status=r.status,
            method=r.method,
            marked_at=r.marked_at,
            confidence=r.confidence,
            is_corrected=r.is_corrected,
            correction_reason=r.correction_reason,
            notes=r.notes,
        )
        for r in rows
    ]

"""Attendance records: listing, manual marking, corrections, bulk operations."""

import math
from datetime import date as date_type, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


from app.db import get_db
from app.models import AttendanceMethod, AttendanceRecord, AttendanceStatus
from app.models import Student
from app.models import Department, Teacher, User
from app.schemas import (
    AttendanceCorrectionIn,
    AttendanceOut,
    AttendanceSummary,
    BulkAbsentIn,
    ManualAttendanceIn,
)
from app.schemas import Message, Page
from app.services import analytics, audit

r_attendance = APIRouter(prefix="/attendance", tags=["attendance"])


def serialize(rec: AttendanceRecord, student: Student | None = None, dept: Department | None = None) -> AttendanceOut:
    student = student or rec.student
    dept = dept or (student.department if student else None)
    return AttendanceOut(
        id=rec.id,
        student_id=rec.student_id,
        student_name=student.full_name if student else None,
        roll_number=student.roll_number if student else None,
        class_name=student.class_name if student else None,
        department_name=dept.name if dept else None,
        date=rec.date,
        session_label=rec.session_label,
        status=rec.status,
        method=rec.method,
        marked_at=rec.marked_at,
        confidence=rec.confidence,
        is_corrected=rec.is_corrected,
        correction_reason=rec.correction_reason,
        notes=rec.notes,
    )


@r_attendance.get("", response_model=Page[AttendanceOut])
def list_attendance(
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    student_id: int | None = None,
    department_id: int | None = None,
    class_name: str | None = None,
    status_filter: AttendanceStatus | None = Query(default=None, alias="status"),
    method: AttendanceMethod | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[AttendanceOut]:
    query = (
        db.query(AttendanceRecord, Student, Department)
        .join(Student, AttendanceRecord.student_id == Student.id)
        .outerjoin(Department, Student.department_id == Department.id)
    )
    if date_from:
        query = query.filter(AttendanceRecord.date >= date_from)
    if date_to:
        query = query.filter(AttendanceRecord.date <= date_to)
    if student_id is not None:
        query = query.filter(Student.id == student_id)
    if department_id is not None:
        query = query.filter(Student.department_id == department_id)
    if class_name:
        query = query.filter(Student.class_name == class_name)
    if status_filter:
        query = query.filter(AttendanceRecord.status == status_filter)
    if method:
        query = query.filter(AttendanceRecord.method == method)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(
            or_(func.lower(Student.full_name).like(like), func.lower(Student.roll_number).like(like))
        )

    total = query.count()
    rows = (
        query.order_by(AttendanceRecord.date.desc(), Student.roll_number)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return Page[AttendanceOut](
        items=[serialize(rec, stu, dept) for rec, stu, dept in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(math.ceil(total / page_size), 1),
    )


@r_attendance.get("/summary", response_model=AttendanceSummary)
def summary(
    day: date_type | None = Query(default=None, alias="date"),
    department_id: int | None = None,
    class_name: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AttendanceSummary:
    data = analytics.attendance_summary(db, day, department_id=department_id, class_name=class_name)
    return AttendanceSummary(**data)


@r_attendance.post("", response_model=AttendanceOut, status_code=status.HTTP_201_CREATED)
def mark_manual(
    payload: ManualAttendanceIn,
    request: Request,
    overwrite: bool = False,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> AttendanceOut:
    student = db.get(Student, payload.student_id)
    if student is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    day = payload.date or date_type.today()

    existing = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.student_id == student.id,
            AttendanceRecord.date == day,
            AttendanceRecord.session_label == payload.session_label,
        )
        .first()
    )
    if existing and not overwrite:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attendance already recorded for {student.full_name} on {day.isoformat()} ({existing.status.value}). "
            "Use the correction endpoint to change it.",
        )

    teacher = db.query(Teacher).filter(Teacher.user_id == actor.id).first()
    if existing:
        previous = existing.status.value
        existing.status = payload.status
        existing.method = AttendanceMethod.manual
        existing.notes = payload.notes
        existing.is_corrected = True
        existing.correction_reason = "Overwritten by manual entry"
        db.commit()
        db.refresh(existing)
        audit.record(
            db,
            action="attendance_overwritten",
            entity="attendance",
            entity_id=existing.id,
            actor=actor,
            details={"student": student.roll_number, "from": previous, "to": payload.status.value},
            ip_address=client_ip(request),
        )
        return serialize(existing, student)

    record = AttendanceRecord(
        student_id=student.id,
        date=day,
        session_label=payload.session_label,
        status=payload.status,
        method=AttendanceMethod.manual,
        marked_by_id=teacher.id if teacher else None,
        notes=payload.notes,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Attendance already recorded for this student, date and session")
    db.refresh(record)
    audit.record(
        db,
        action="attendance_marked_manual",
        entity="attendance",
        entity_id=record.id,
        actor=actor,
        details={"student": student.roll_number, "status": payload.status.value, "date": day.isoformat()},
        ip_address=client_ip(request),
    )
    return serialize(record, student)


@r_attendance.post("/bulk-absent", response_model=Message)
def bulk_absent(
    payload: BulkAbsentIn,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> Message:
    day = payload.date or date_type.today()
    query = db.query(Student).filter(Student.is_active.is_(True))
    if payload.class_name:
        query = query.filter(Student.class_name == payload.class_name)
    if payload.department_id is not None:
        query = query.filter(Student.department_id == payload.department_id)
    students = query.all()

    marked = {
        row[0]
        for row in db.query(AttendanceRecord.student_id)
        .filter(AttendanceRecord.date == day, AttendanceRecord.session_label == payload.session_label)
        .all()
    }
    created = 0
    for student in students:
        if student.id in marked:
            continue
        db.add(
            AttendanceRecord(
                student_id=student.id,
                date=day,
                session_label=payload.session_label,
                status=AttendanceStatus.absent,
                method=AttendanceMethod.bulk,
                notes="Auto-marked absent (no check-in recorded)",
            )
        )
        created += 1
    db.commit()
    audit.record(
        db,
        action="attendance_bulk_absent",
        entity="attendance",
        entity_id=day.isoformat(),
        actor=actor,
        details={"created": created, "class_name": payload.class_name, "department_id": payload.department_id},
        ip_address=client_ip(request),
    )
    return Message(detail=f"{created} student(s) marked absent for {day.isoformat()}")


@r_attendance.patch("/{record_id}", response_model=AttendanceOut)
def correct_attendance(
    record_id: int,
    payload: AttendanceCorrectionIn,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> AttendanceOut:
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attendance record not found")
    if record.status == payload.status:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Record already has this status")

    previous = record.status.value
    record.status = payload.status
    record.method = AttendanceMethod.correction
    record.is_corrected = True
    record.correction_reason = payload.reason
    if payload.notes is not None:
        record.notes = payload.notes
    db.commit()
    db.refresh(record)
    audit.record(
        db,
        action="attendance_corrected",
        entity="attendance",
        entity_id=record.id,
        actor=actor,
        details={
            "student_id": record.student_id,
            "date": record.date.isoformat(),
            "from": previous,
            "to": payload.status.value,
            "reason": payload.reason,
        },
        ip_address=client_ip(request),
    )
    return serialize(record)


@r_attendance.delete("/{record_id}", response_model=Message)
def delete_attendance(
    record_id: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> Message:
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attendance record not found")
    details = {"student_id": record.student_id, "date": record.date.isoformat(), "status": record.status.value}
    db.delete(record)
    db.commit()
    audit.record(
        db,
        action="attendance_deleted",
        entity="attendance",
        entity_id=record_id,
        actor=actor,
        details=details,
        ip_address=client_ip(request),
    )
    return Message(detail="Attendance record deleted")

"""Face recognition and check-in endpoints."""

from datetime import date as date_type, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status
from jose import JWTError, jwt
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import settings

from app.core import decode_token
from app.db import get_db
from app.models import AttendanceMethod, AttendanceRecord, AttendanceStatus
from app.models import ConsentStatus, FaceEmbedding, Student
from app.models import Teacher, User
from app.schemas import CheckInRequest, CheckInResponse, RecognitionSettings, RecognizeResponse
from app.services import audit, settings_store
from app import vision as face_service
from app import vision as recognition_service
from app import vision as embedding_service

r_recognition = APIRouter(prefix="/recognition", tags=["recognition"])

CHECKIN_TOKEN_MINUTES = 3


class IdentifyBase64Request(BaseModel):
    image: str = Field(description="Data-URL or bare base64 JPEG/PNG frame from the browser camera")
    session_label: str = "daily"
    date: date_type | None = None


class GalleryStats(BaseModel):
    backend: str
    enrolled_students: int
    total_templates: int
    students_with_consent: int
    min_face_samples: int
    threshold: float
    margin: float
    liveness_enabled: bool


def _issue_checkin_token(student_id: int, similarity: float) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(student_id),
        "sim": round(float(similarity), 4),
        "type": "attendance_check_in",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=CHECKIN_TOKEN_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def _attach_tokens(result: RecognizeResponse) -> RecognizeResponse:
    for face in result.faces:
        if face.decision == "matched" and face.match is not None:
            face.check_in_token = _issue_checkin_token(face.match.student_id, face.match.similarity)
    return result


def _run(db: Session, image_bgr, day: date_type | None, session_label: str) -> RecognizeResponse:
    result = recognition_service.identify(db, image_bgr, day=day, session_label=session_label)
    return _attach_tokens(result)


@r_recognition.post("/identify", response_model=RecognizeResponse)
async def identify_upload(
    file: UploadFile = File(...),
    session_label: str = Form(default="daily"),
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
) -> RecognizeResponse:
    raw = await file.read()
    try:
        img = face_service.decode_image_bytes(raw)
    except face_service.FaceError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return _run(db, face_service.shrink(img), None, session_label)


@r_recognition.post("/identify-base64", response_model=RecognizeResponse)
def identify_base64(
    payload: IdentifyBase64Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
) -> RecognizeResponse:
    try:
        img = face_service.decode_base64_image(payload.image)
    except face_service.FaceError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return _run(db, face_service.shrink(img), payload.date, payload.session_label)


@r_recognition.post("/check-in", response_model=CheckInResponse)
def check_in(
    payload: CheckInRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    actor: User = Depends(require_staff),
) -> CheckInResponse:
    try:
        data = decode_token(payload.token, expected_type="attendance_check_in")
    except JWTError:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This verification has expired or is invalid. Capture the face again.",
        )

    student_id = int(data.get("sub", 0))
    similarity = float(data.get("sim", 0.0))
    cfg = settings_store.recognition_config(db)
    if similarity < cfg["threshold"]:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Similarity {similarity:.3f} is below the {cfg['threshold']:.2f} threshold. "
            "Verify the student manually instead.",
        )

    student = db.get(Student, student_id)
    if student is None or not student.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found or inactive")
    if student.consent_status != ConsentStatus.granted:
        raise HTTPException(status.HTTP_409_CONFLICT, "This student has not consented to biometric attendance")

    day = payload.date or date_type.today()
    existing = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.student_id == student.id,
            AttendanceRecord.date == day,
            AttendanceRecord.session_label == payload.session_label,
        )
        .first()
    )
    if existing:
        return CheckInResponse(
            attendance=serialize(existing, student),
            created=False,
            message=f"Already marked {existing.status.value} for {day.isoformat()}",
        )

    teacher = db.query(Teacher).filter(Teacher.user_id == actor.id).first()
    record = AttendanceRecord(
        student_id=student.id,
        date=day,
        session_label=payload.session_label,
        status=AttendanceStatus.present,
        method=AttendanceMethod.face,
        confidence=similarity,
        marked_by_id=teacher.id if teacher else None,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Attendance was recorded concurrently for this student")
    db.refresh(record)
    response.status_code = status.HTTP_201_CREATED

    audit.record(
        db,
        action="attendance_marked_face",
        entity="attendance",
        entity_id=record.id,
        actor=actor,
        details={"student": student.roll_number, "similarity": similarity, "date": day.isoformat()},
        ip_address=client_ip(request),
    )
    return CheckInResponse(
        attendance=serialize(record, student),
        created=True,
        message=f"{student.full_name} marked present ({similarity * 100:.1f}% match)",
    )


@r_recognition.get("/gallery", response_model=GalleryStats)
def gallery_stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> GalleryStats:
    backend = embedding_service.backend_name()
    cfg = settings_store.recognition_config(db)
    enrolled = (
        db.query(func.count(func.distinct(FaceEmbedding.student_id)))
        .join(Student, FaceEmbedding.student_id == Student.id)
        .filter(Student.is_active.is_(True), FaceEmbedding.model_name == backend)
        .scalar()
        or 0
    )
    templates = db.query(func.count(FaceEmbedding.id)).filter(FaceEmbedding.model_name == backend).scalar() or 0
    consented = (
        db.query(func.count(Student.id))
        .filter(Student.is_active.is_(True), Student.consent_status == ConsentStatus.granted)
        .scalar()
        or 0
    )
    return GalleryStats(
        backend=backend,
        enrolled_students=int(enrolled),
        total_templates=int(templates),
        students_with_consent=int(consented),
        min_face_samples=cfg["min_face_samples"],
        threshold=cfg["threshold"],
        margin=cfg["margin"],
        liveness_enabled=cfg["liveness_enabled"],
    )


@r_recognition.get("/settings", response_model=RecognitionSettings)
def get_settings(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> RecognitionSettings:
    cfg = settings_store.recognition_config(db)
    return RecognitionSettings(
        threshold=cfg["threshold"],
        margin=cfg["margin"],
        liveness_enabled=cfg["liveness_enabled"],
        backend=embedding_service.backend_name(),
        min_face_samples=cfg["min_face_samples"],
    )


@r_recognition.put("/settings", response_model=RecognitionSettings)
def update_settings(
    payload: RecognitionSettings,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> RecognitionSettings:
    settings_store.set_value(db, "recognition_threshold", payload.threshold)
    settings_store.set_value(db, "recognition_margin", payload.margin)
    settings_store.set_value(db, "liveness_enabled", "true" if payload.liveness_enabled else "false")
    settings_store.set_value(db, "min_face_samples", payload.min_face_samples)
    audit.record(
        db,
        action="recognition_settings_updated",
        entity="settings",
        entity_id="recognition",
        actor=actor,
        details=payload.model_dump(),
        ip_address=client_ip(request),
    )
    return get_settings(db, actor)

"""Analytics endpoints for dashboards, charts and alerts."""
from datetime import date as date_type

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session


from app.db import get_db
from app.models import Student
from app.models import User
from app.schemas import (
    DepartmentStat,
    LowAttendanceStudent,
    Overview,
    StudentAnalytics,
    TrendPoint,
)
from app.services import analytics

r_analytics = APIRouter(prefix="/analytics", tags=["analytics"])


@r_analytics.get("/overview", response_model=Overview)
def overview(
    days: int = Query(default=14, ge=7, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Overview:
    return analytics.overview(db, days=days)


@r_analytics.get("/trends", response_model=list[TrendPoint])
def trends(
    days: int = Query(default=30, ge=7, le=180),
    department_id: int | None = None,
    class_name: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[TrendPoint]:
    return analytics.trend(db, days=days, department_id=department_id, class_name=class_name)


@r_analytics.get("/departments", response_model=list[DepartmentStat])
def departments(
    day: date_type | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[DepartmentStat]:
    return analytics.department_stats(db, day)


@r_analytics.get("/low-attendance", response_model=list[LowAttendanceStudent])
def low_attendance(
    threshold: float = Query(default=75.0, ge=0, le=100),
    days: int = Query(default=30, ge=7, le=180),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[LowAttendanceStudent]:
    return analytics.low_attendance(db, threshold=threshold, limit=limit, days=days)


@r_analytics.get("/students/{student_id}", response_model=StudentAnalytics)
def student_analytics(
    student_id: int,
    days: int = Query(default=30, ge=7, le=180),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> StudentAnalytics:
    if db.get(Student, student_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return analytics.student_analytics(db, student_id, days=days)

"""Machine-learning endpoints: training, model registry, predictions, anomalies."""

from datetime import date as date_type

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session


from app.db import get_db
from app.models import AttendanceRecord
from app.models import MLModel
from app.models import ConsentStatus, FaceEmbedding, Student
from app.models import User
from app.schemas import AnomalyOut, MLModelOut, TrainRequest, TrainResult
from app.schemas import Message
from app.services import audit
from app import ml as ml_engine
from app import vision as embedding_service

r_ml = APIRouter(prefix="/ml", tags=["machine-learning"])


def _handle_not_enough_data(exc: ml_engine.NotEnoughData) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@r_ml.get("/status")
def ml_status(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> dict:
    backend = embedding_service.backend_name()
    samples = (
        db.query(func.count(FaceEmbedding.id))
        .join(Student, FaceEmbedding.student_id == Student.id)
        .filter(Student.is_active.is_(True), Student.consent_status == ConsentStatus.granted, FaceEmbedding.model_name == backend)
        .scalar()
        or 0
    )
    students_with_samples = (
        db.query(func.count(func.distinct(FaceEmbedding.student_id)))
        .join(Student, FaceEmbedding.student_id == Student.id)
        .filter(Student.is_active.is_(True), FaceEmbedding.model_name == backend)
        .scalar()
        or 0
    )
    records = db.query(func.count(AttendanceRecord.id)).scalar() or 0
    active = {m.task: MLModelOut.model_validate(m).model_dump(mode="json") for m in db.query(MLModel).filter(MLModel.is_active.is_(True)).all()}
    return {
        "backend": backend,
        "face_samples": int(samples),
        "students_with_samples": int(students_with_samples),
        "attendance_records": int(records),
        "requirements": {
            "identification": ">=2 students with >=2 samples each and >=6 samples total",
            "attendance_prediction": ">=30 attendance records",
            "anomaly": ">=5 students with attendance history",
        },
        "active_models": active,
    }


@r_ml.get("/models", response_model=list[MLModelOut])
def list_models(
    task: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[MLModelOut]:
    query = db.query(MLModel)
    if task:
        query = query.filter(MLModel.task == task)
    return [MLModelOut.model_validate(m) for m in query.order_by(MLModel.trained_at.desc()).all()]


@r_ml.get("/models/{model_id}", response_model=MLModelOut)
def get_model(model_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> MLModelOut:
    model = db.get(MLModel, model_id)
    if model is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Model not found")
    return MLModelOut.model_validate(model)


@r_ml.delete("/models/{model_id}", response_model=Message)
def delete_model(
    model_id: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> Message:
    model = db.get(MLModel, model_id)
    if model is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Model not found")
    db.delete(model)
    db.commit()
    audit.record(
        db,
        action="ml_model_deleted",
        entity="ml_model",
        entity_id=model_id,
        actor=actor,
        details={"name": model.name, "version": model.version},
        ip_address=client_ip(request),
    )
    return Message(detail="Model removed from the registry")


@r_ml.post("/train/identification", response_model=list[TrainResult])
def train_identification(
    payload: TrainRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> list[TrainResult]:
    try:
        models = ml_engine.train_identification(db, test_size=payload.test_size, activate=payload.activate)
    except ml_engine.NotEnoughData as exc:
        raise _handle_not_enough_data(exc) from exc
    audit.record(
        db,
        action="ml_trained",
        entity="ml_model",
        entity_id="identification",
        actor=actor,
        details={"models": [m.name for m in models], "backend": embedding_service.backend_name()},
        ip_address=client_ip(request),
    )
    return [
        TrainResult(
            model=MLModelOut.model_validate(m),
            summary=f"{m.algorithm} trained on {m.n_samples} samples across {m.n_classes} students "
            f"(accuracy {(m.metrics or {}).get('accuracy', 'n/a')})",
        )
        for m in models
    ]


@r_ml.post("/train/attendance", response_model=TrainResult)
def train_attendance(
    payload: TrainRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> TrainResult:
    try:
        model = ml_engine.train_attendance_predictor(db, test_size=payload.test_size, activate=payload.activate)
    except ml_engine.NotEnoughData as exc:
        raise _handle_not_enough_data(exc) from exc
    audit.record(
        db,
        action="ml_trained",
        entity="ml_model",
        entity_id=model.id,
        actor=actor,
        details={"name": model.name, "accuracy": (model.metrics or {}).get("accuracy")},
        ip_address=client_ip(request),
    )
    return TrainResult(
        model=MLModelOut.model_validate(model),
        summary=f"Random Forest trained on {model.n_samples} attendance rows "
        f"(accuracy {(model.metrics or {}).get('accuracy', 'n/a')})",
    )


@r_ml.post("/train/anomaly", response_model=TrainResult)
def train_anomaly(
    payload: TrainRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> TrainResult:
    try:
        model = ml_engine.train_anomaly_detector(db, activate=payload.activate)
    except ml_engine.NotEnoughData as exc:
        raise _handle_not_enough_data(exc) from exc
    audit.record(
        db,
        action="ml_trained",
        entity="ml_model",
        entity_id=model.id,
        actor=actor,
        details={"name": model.name, "flagged": (model.metrics or {}).get("n_anomalies")},
        ip_address=client_ip(request),
    )
    return TrainResult(
        model=MLModelOut.model_validate(model),
        summary=f"Isolation Forest scored {model.n_samples} students and flagged "
        f"{(model.metrics or {}).get('n_anomalies', 0)} for review",
    )


@r_ml.post("/train/all")
def train_all(
    payload: TrainRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
) -> dict:
    results = ml_engine.train_all(db, test_size=payload.test_size, activate=payload.activate)
    audit.record(
        db,
        action="ml_trained",
        entity="ml_model",
        entity_id="all",
        actor=actor,
        details={"errors": results.get("errors", [])},
        ip_address=client_ip(request),
    )
    return results


@r_ml.post("/predict/attendance/{student_id}")
def predict_attendance(
    student_id: int,
    on_date: date_type | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    try:
        result = ml_engine.predict_attendance(db, student_id, on_date)
    except ml_engine.NotEnoughData as exc:
        raise _handle_not_enough_data(exc) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    result["disclaimer"] = "Prediction only. It is not an attendance record and never marks anyone present."
    return result


@r_ml.get("/anomalies", response_model=list[AnomalyOut])
def anomalies(
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_staff),
) -> list[AnomalyOut]:
    try:
        rows = ml_engine.detect_anomalies(db, limit=limit)
    except ml_engine.NotEnoughData as exc:
        raise _handle_not_enough_data(exc) from exc
    return [AnomalyOut(**row) for row in rows]

"""Report downloads (CSV / Excel / PDF) and audit log access."""

from datetime import date as date_type

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session


from app.db import get_db
from app.models import AttendanceStatus
from app.models import AuditLog
from app.models import Student
from app.models import User
from app.schemas import AuditOut
from app.schemas import Page
from app.services import analytics, audit, reports

r_reports = APIRouter(tags=["reports"])

MEDIA = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


@r_reports.get("/reports/attendance")
def attendance_report(
    request: Request,
    format: str = Query(default="csv", pattern="^(csv|xlsx|pdf)$"),
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    student_id: int | None = None,
    department_id: int | None = None,
    class_name: str | None = None,
    status_filter: AttendanceStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> Response:
    rows = reports.fetch_rows(
        db,
        date_from=date_from,
        date_to=date_to,
        student_id=student_id,
        department_id=department_id,
        class_name=class_name,
        status=status_filter.value if status_filter else None,
    )
    stamp = date_type.today().isoformat()
    title = "SmartAttend AI — Attendance Report"
    subtitle = f"Range: {date_from or 'all'} to {date_to or 'all'}" + (f" · Class: {class_name}" if class_name else "")

    if format == "csv":
        body, media, filename = reports.to_csv(rows), MEDIA["csv"], f"attendance-{stamp}.csv"
    elif format == "xlsx":
        body, media, filename = reports.to_xlsx(rows, title), MEDIA["xlsx"], f"attendance-{stamp}.xlsx"
    else:
        summary = {
            "Total records": len(rows),
            "Present": sum(1 for r in rows if r["status"] == "present"),
            "Absent": sum(1 for r in rows if r["status"] == "absent"),
            "Late": sum(1 for r in rows if r["status"] == "late"),
            "Corrected": sum(1 for r in rows if r["is_corrected"] == "yes"),
        }
        body, media, filename = (
            reports.to_pdf(rows, title=title, subtitle=subtitle, summary=summary),
            MEDIA["pdf"],
            f"attendance-{stamp}.pdf",
        )

    audit.record(
        db,
        action="report_exported",
        entity="report",
        entity_id="attendance",
        actor=actor,
        details={"format": format, "rows": len(rows)},
        ip_address=client_ip(request),
    )
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@r_reports.get("/reports/student/{student_id}")
def student_report(
    student_id: int,
    request: Request,
    format: str = Query(default="pdf", pattern="^(csv|xlsx|pdf)$"),
    days: int = Query(default=90, ge=7, le=365),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> Response:
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")

    since = date_type.today() - __import__("datetime").timedelta(days=days)
    rows = reports.fetch_rows(db, date_from=since, student_id=student_id)
    stats = analytics.student_analytics(db, student_id, days=days)
    stamp = date_type.today().isoformat()
    title = f"Attendance Report — {student.full_name}"

    if format == "csv":
        body, media, filename = reports.to_csv(rows), MEDIA["csv"], f"{student.roll_number}-attendance.csv"
    elif format == "xlsx":
        body, media, filename = reports.to_xlsx(rows, title), MEDIA["xlsx"], f"{student.roll_number}-attendance.xlsx"
    else:
        summary = {
            "Roll number": student.roll_number,
            "Class": student.class_name,
            "Department": student.department.name if student.department else "—",
            "Attendance %": f"{stats.attendance_percentage:.1f}%",
            "Present": stats.present,
            "Absent": stats.absent,
            "Late": stats.late,
        }
        body, media, filename = (
            reports.to_pdf(rows, title=title, subtitle=f"Last {days} days", summary=summary),
            MEDIA["pdf"],
            f"{student.roll_number}-attendance.pdf",
        )

    audit.record(
        db,
        action="report_exported",
        entity="report",
        entity_id=f"student:{student_id}",
        actor=actor,
        details={"format": format, "rows": len(rows)},
        ip_address=client_ip(request),
    )
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@r_reports.get("/audit", response_model=Page[AuditOut])
def audit_logs(
    action: str | None = None,
    entity: str | None = None,
    actor_email: str | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Page[AuditOut]:
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if entity:
        query = query.filter(AuditLog.entity == entity)
    if actor_email:
        query = query.filter(func.lower(AuditLog.actor_email) == actor_email.lower())
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(
            or_(
                func.lower(func.coalesce(AuditLog.action, "")).like(like),
                func.lower(func.coalesce(AuditLog.entity, "")).like(like),
                func.lower(func.coalesce(AuditLog.actor_email, "")).like(like),
            )
        )
    total = query.count()
    rows = query.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    import math

    return Page[AuditOut](
        items=[AuditOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(math.ceil(total / page_size), 1),
    )


serialize_attendance = serialize  # alias kept for readability in the recognition routes

api_router = APIRouter()
api_router.include_router(r_auth)
api_router.include_router(r_admin)
api_router.include_router(r_students)
api_router.include_router(r_attendance)
api_router.include_router(r_recognition)
api_router.include_router(r_analytics)
api_router.include_router(r_ml)
api_router.include_router(r_reports)
