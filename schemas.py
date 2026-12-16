from __future__ import annotations
"""Pydantic request/response contracts."""
"""Shared response schemas."""
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    detail: str


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

"""Authentication and user schemas."""
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models import UserRole
from app.schemas import ORMModel


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserOut"


class UserOut(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.teacher
    employee_id: str | None = Field(default=None, max_length=40)
    department_id: int | None = None
    designation: str | None = None
    phone: str | None = None

    @field_validator("password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    role: UserRole | None = None
    is_active: bool | None = None
    designation: str | None = None
    phone: str | None = None
    department_id: int | None = None


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetRequestOut(BaseModel):
    detail: str
    # In development the token is returned so the flow is testable without email delivery.
    reset_token: str | None = None
    expires_in_minutes: int | None = None


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


class ChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


TokenResponse.model_rebuild()

"""Student, department and biometric enrollment schemas."""
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models import ConsentStatus
from app.schemas import ORMModel


class DepartmentBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=1, max_length=20)
    head_of_department: str | None = Field(default=None, max_length=160)

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()


class DepartmentCreate(DepartmentBase):
    pass


class DepartmentUpdate(BaseModel):
    name: str | None = None
    code: str | None = None
    head_of_department: str | None = None


class DepartmentOut(ORMModel):
    id: int
    name: str
    code: str
    head_of_department: str | None = None
    student_count: int = 0


class StudentBase(BaseModel):
    student_id: str = Field(min_length=2, max_length=40)
    roll_number: str = Field(min_length=1, max_length=40)
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    department_id: int | None = None
    class_name: str = Field(min_length=1, max_length=80)
    year: int = Field(default=1, ge=1, le=6)
    is_active: bool = True


class StudentCreate(StudentBase):
    create_login: bool = False
    password: str | None = Field(default=None, min_length=8, max_length=128)


class StudentUpdate(BaseModel):
    roll_number: str | None = None
    full_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    department_id: int | None = None
    class_name: str | None = None
    year: int | None = Field(default=None, ge=1, le=6)
    is_active: bool | None = None


class StudentOut(ORMModel):
    id: int
    student_id: str
    roll_number: str
    full_name: str
    email: EmailStr | None = None
    phone: str | None = None
    department_id: int | None = None
    department_name: str | None = None
    class_name: str
    year: int
    is_active: bool
    consent_status: ConsentStatus
    consent_at: datetime | None = None
    face_samples: int = 0
    attendance_percentage: float | None = None
    created_at: datetime


class StudentDetail(StudentOut):
    consent_reference: str | None = None
    consent_notes: str | None = None
    has_login: bool = False
    present_days: int = 0
    total_days: int = 0


class ConsentRequest(BaseModel):
    granted: bool = True
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


class FaceSampleOut(BaseModel):
    id: int
    model_name: str
    dimension: int
    quality: float
    source: str
    created_at: datetime


class EnrollmentResult(BaseModel):
    added: int
    rejected: int
    face_samples: int
    messages: list[str] = []

"""Attendance, recognition, analytics and ML schemas."""
from datetime import date as date_type, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models import AttendanceMethod, AttendanceStatus
from app.schemas import ORMModel


# --------------------------------------------------------------------------- attendance
class AttendanceOut(ORMModel):
    id: int
    student_id: int
    student_name: str | None = None
    roll_number: str | None = None
    class_name: str | None = None
    department_name: str | None = None
    date: date_type
    session_label: str
    status: AttendanceStatus
    method: AttendanceMethod
    marked_at: datetime
    confidence: float | None = None
    is_corrected: bool
    correction_reason: str | None = None
    notes: str | None = None


class ManualAttendanceIn(BaseModel):
    student_id: int
    date: date_type | None = None
    status: AttendanceStatus = AttendanceStatus.present
    session_label: str = Field(default="daily", max_length=60)
    notes: str | None = None


class AttendanceCorrectionIn(BaseModel):
    status: AttendanceStatus
    reason: str = Field(min_length=3, max_length=500)
    notes: str | None = None


class BulkAbsentIn(BaseModel):
    date: date_type | None = None
    class_name: str | None = None
    department_id: int | None = None
    session_label: str = "daily"


class AttendanceSummary(BaseModel):
    date: date_type
    total_students: int
    present: int
    absent: int
    late: int
    unmarked: int
    attendance_percentage: float


# --------------------------------------------------------------------------- recognition
class FaceMatch(BaseModel):
    student_id: int
    student_code: str
    full_name: str
    roll_number: str
    class_name: str
    department_name: str | None = None
    similarity: float
    already_marked: bool = False


class DetectedFace(BaseModel):
    index: int
    box: list[int]
    quality: float
    liveness: dict[str, Any]
    decision: str  # matched | uncertain | unknown | low_quality
    match: FaceMatch | None = None
    candidates: list[FaceMatch] = []
    message: str | None = None
    # short-lived, server-signed proof of a verified match; required to check in
    check_in_token: str | None = None


class RecognizeResponse(BaseModel):
    faces: list[DetectedFace]
    threshold: float
    margin: float
    backend: str
    image_width: int
    image_height: int
    processing_ms: float
    liveness_enabled: bool


class CheckInRequest(BaseModel):
    token: str = Field(description="Signed check-in token returned by /recognition/identify for a matched face")
    session_label: str = "daily"
    date: date_type | None = None


class CheckInResponse(BaseModel):
    attendance: AttendanceOut
    created: bool
    message: str


class RecognitionSettings(BaseModel):
    threshold: float = Field(ge=0.5, le=0.99)
    margin: float = Field(ge=0.0, le=0.3)
    liveness_enabled: bool
    backend: str
    min_face_samples: int


# --------------------------------------------------------------------------- analytics
class TrendPoint(BaseModel):
    date: date_type
    present: int
    absent: int
    late: int
    percentage: float


class DepartmentStat(BaseModel):
    department_id: int | None
    department: str
    students: int
    present_today: int
    attendance_percentage: float


class RecentActivity(BaseModel):
    id: int
    student_name: str
    roll_number: str
    status: AttendanceStatus
    method: AttendanceMethod
    marked_at: datetime
    confidence: float | None = None


class ModelMetricSummary(BaseModel):
    id: int
    name: str
    algorithm: str
    task: str
    accuracy: float | None = None
    f1_score: float | None = None
    trained_at: datetime
    n_samples: int


class Overview(BaseModel):
    total_students: int
    active_students: int
    present_today: int
    absent_today: int
    late_today: int
    unmarked_today: int
    attendance_percentage_today: float
    attendance_percentage_30d: float
    total_teachers: int
    total_departments: int
    enrolled_faces: int
    students_without_faces: int
    trend: list[TrendPoint]
    departments: list[DepartmentStat]
    recent_activity: list[RecentActivity]
    model_metrics: list[ModelMetricSummary]
    low_attendance_count: int
    anomalies_open: int


class LowAttendanceStudent(BaseModel):
    student_id: int
    student_code: str
    full_name: str
    roll_number: str
    class_name: str
    department_name: str | None = None
    total_sessions: int
    present_sessions: int
    attendance_percentage: float
    risk_level: str


class StudentAnalytics(BaseModel):
    student_id: int
    full_name: str
    attendance_percentage: float
    present: int
    absent: int
    late: int
    trend: list[TrendPoint]
    predicted_next_attendance: float | None = None
    predicted_label: str | None = None


# --------------------------------------------------------------------------- ML
class TrainRequest(BaseModel):
    test_size: float | None = Field(default=None, gt=0.1, lt=0.6)
    activate: bool = True


class TrainResult(BaseModel):
    model: "MLModelOut"
    summary: str


class MLModelOut(ORMModel):
    id: int
    name: str
    version: str
    algorithm: str
    task: str
    metrics: dict[str, Any]
    params: dict[str, Any]
    n_samples: int
    n_classes: int
    embedding_backend: str | None = None
    is_active: bool
    trained_at: datetime
    artifact_path: str | None = None


class PredictionOut(ORMModel):
    id: int
    student_id: int | None
    model_id: int | None
    kind: str
    value: float
    label: str | None
    horizon: str | None
    features: dict[str, Any]
    created_at: datetime


class AnomalyOut(BaseModel):
    student_id: int
    student_code: str
    full_name: str
    roll_number: str
    score: float
    reason: str
    window_start: date_type
    window_end: date_type


class AuditOut(ORMModel):
    id: int
    actor_email: str | None
    actor_role: str | None
    action: str
    entity: str
    entity_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    created_at: datetime


TrainResult.model_rebuild()

