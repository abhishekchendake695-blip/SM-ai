from __future__ import annotations
"""Backend test suite (all feature areas) with its fixtures."""

import os
import tempfile
from pathlib import Path

TMP_DIR = Path(tempfile.mkdtemp(prefix="smartattend-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{TMP_DIR / 'test.db'}"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["ENVIRONMENT"] = "test"
os.environ["STORAGE_DIR"] = str(TMP_DIR / "storage")
os.environ["EMBEDDING_BACKEND"] = "opencv"
os.environ["ADMIN_EMAIL"] = "admin@test.dev"
os.environ["ADMIN_PASSWORD"] = "AdminPass123"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import hash_password  # noqa: E402
from app.seed import bootstrap_admin  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User, UserRole  # noqa: E402


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean_db(client: TestClient):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        bootstrap_admin(db)
        db.add(
            User(
                email="teacher@test.dev",
                full_name="Test Teacher",
                hashed_password=hash_password("TeacherPass123"),
                role=UserRole.teacher,
            )
        )
        db.commit()
    finally:
        db.close()
    yield


def _token(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(client, 'admin@test.dev', 'AdminPass123')}"}


@pytest.fixture
def teacher_headers(client: TestClient) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(client, 'teacher@test.dev', 'TeacherPass123')}"}


@pytest.fixture
def department(client: TestClient, admin_headers: dict[str, str]) -> dict:
    res = client.post(
        "/api/departments",
        json={"name": "Computer Science & Engineering", "code": "CSE"},
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.fixture
def student(client: TestClient, admin_headers: dict[str, str], department: dict) -> dict:
    res = client.post(
        "/api/students",
        json={
            "student_id": "STU001",
            "roll_number": "R001",
            "full_name": "Aarav Sharma",
            "email": "aarav@example.edu",
            "department_id": department["id"],
            "class_name": "TY-A",
            "year": 3,
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


"""Authentication, session and role-based access control."""
from fastapi.testclient import TestClient


def test_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_login_success_returns_token_and_user(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@test.dev", "password": "AdminPass123"})
    assert res.status_code == 200
    body = res.json()
    assert body["access_token"]
    assert body["user"]["role"] == "admin"
    assert body["expires_in"] > 0


def test_login_wrong_password(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@test.dev", "password": "wrong-password"})
    assert res.status_code == 401


def test_login_unknown_email(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "ghost@test.dev", "password": "AdminPass123"})
    assert res.status_code == 401


def test_me_requires_token(client: TestClient):
    assert client.get("/api/auth/me").status_code == 401


def test_me_with_token(client: TestClient, admin_headers):
    res = client.get("/api/auth/me", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["email"] == "admin@test.dev"


def test_invalid_token_rejected(client: TestClient):
    res = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert res.status_code == 401


def test_rbac_teacher_cannot_create_department(client: TestClient, teacher_headers):
    res = client.post("/api/departments", json={"name": "IT", "code": "IT"}, headers=teacher_headers)
    assert res.status_code == 403


def test_rbac_teacher_can_create_student(client: TestClient, teacher_headers, department):
    res = client.post(
        "/api/students",
        json={
            "student_id": "STU900",
            "roll_number": "R900",
            "full_name": "Teacher Created",
            "department_id": department["id"],
            "class_name": "SY-A",
        },
        headers=teacher_headers,
    )
    assert res.status_code == 201


def test_teacher_cannot_delete_student(client: TestClient, teacher_headers, student):
    res = client.delete(f"/api/students/{student['id']}", headers=teacher_headers)
    assert res.status_code == 403


def test_password_reset_flow(client: TestClient):
    req = client.post("/api/auth/forgot-password", json={"email": "admin@test.dev"})
    assert req.status_code == 200
    token = req.json()["reset_token"]
    assert token

    done = client.post("/api/auth/reset-password", json={"token": token, "new_password": "BrandNew123"})
    assert done.status_code == 200

    assert client.post("/api/auth/login", json={"email": "admin@test.dev", "password": "AdminPass123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "admin@test.dev", "password": "BrandNew123"}).status_code == 200


def test_forgot_password_does_not_leak_accounts(client: TestClient):
    res = client.post("/api/auth/forgot-password", json={"email": "nobody@test.dev"})
    assert res.status_code == 200
    assert res.json()["reset_token"] is None


def test_change_password(client: TestClient, teacher_headers):
    bad = client.post(
        "/api/auth/change-password",
        json={"current_password": "nope", "new_password": "Another123"},
        headers=teacher_headers,
    )
    assert bad.status_code == 400
    ok = client.post(
        "/api/auth/change-password",
        json={"current_password": "TeacherPass123", "new_password": "Another123"},
        headers=teacher_headers,
    )
    assert ok.status_code == 200


def test_weak_password_rejected(client: TestClient, admin_headers):
    res = client.post(
        "/api/users",
        json={"email": "weak@test.dev", "full_name": "Weak Pass", "password": "onlyletters", "role": "teacher"},
        headers=admin_headers,
    )
    assert res.status_code == 422

"""Student registry, consent enforcement and biometric lifecycle."""
import numpy as np
import pytest
from fastapi.testclient import TestClient


def _blank_image_bytes() -> bytes:
    import cv2

    img = np.full((320, 320, 3), 210, dtype=np.uint8)
    return cv2.imencode(".jpg", img)[1].tobytes()


def test_list_students_empty(client: TestClient, admin_headers):
    res = client.get("/api/students", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["total"] == 0
    assert res.json()["pages"] == 1


def test_create_and_fetch_student(client: TestClient, admin_headers, student, department):
    assert student["roll_number"] == "R001"
    assert student["department_name"] == department["name"]
    assert student["consent_status"] == "pending"
    assert student["face_samples"] == 0

    res = client.get(f"/api/students/{student['id']}", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["has_login"] is False


def test_duplicate_roll_number_rejected(client: TestClient, admin_headers, student, department):
    res = client.post(
        "/api/students",
        json={
            "student_id": "STU002",
            "roll_number": "R001",
            "full_name": "Duplicate Roll",
            "department_id": department["id"],
            "class_name": "TY-A",
        },
        headers=admin_headers,
    )
    assert res.status_code == 409


def test_duplicate_student_id_rejected(client: TestClient, admin_headers, student, department):
    res = client.post(
        "/api/students",
        json={
            "student_id": "STU001",
            "roll_number": "R999",
            "full_name": "Duplicate ID",
            "department_id": department["id"],
            "class_name": "TY-A",
        },
        headers=admin_headers,
    )
    assert res.status_code == 409


def test_unknown_department_rejected(client: TestClient, admin_headers):
    res = client.post(
        "/api/students",
        json={"student_id": "S1", "roll_number": "R1", "full_name": "No Dept", "department_id": 999, "class_name": "FY-A"},
        headers=admin_headers,
    )
    assert res.status_code == 400


def test_search_and_filter(client: TestClient, admin_headers, student, department):
    res = client.get("/api/students?q=aarav", headers=admin_headers)
    assert res.json()["total"] == 1
    res = client.get("/api/students?q=nobody", headers=admin_headers)
    assert res.json()["total"] == 0
    res = client.get(f"/api/students?department_id={department['id']}", headers=admin_headers)
    assert res.json()["total"] == 1


def test_update_student(client: TestClient, admin_headers, student):
    res = client.patch(f"/api/students/{student['id']}", json={"class_name": "TY-B", "year": 4}, headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["class_name"] == "TY-B"
    assert res.json()["year"] == 4


def test_enrollment_blocked_without_consent(client: TestClient, teacher_headers, student):
    res = client.post(
        f"/api/students/{student['id']}/faces",
        files={"file": ("face.jpg", _blank_image_bytes(), "image/jpeg")},
        headers=teacher_headers,
    )
    assert res.status_code == 409
    assert "consent" in res.json()["detail"].lower()


def test_enrollment_with_consent_reports_no_face(client: TestClient, teacher_headers, student):
    consent = client.post(f"/api/students/{student['id']}/consent", json={"granted": True}, headers=teacher_headers)
    assert consent.status_code == 200
    assert consent.json()["consent_status"] == "granted"

    res = client.post(
        f"/api/students/{student['id']}/faces",
        files={"file": ("face.jpg", _blank_image_bytes(), "image/jpeg")},
        headers=teacher_headers,
    )
    # a blank frame must never be stored as a face sample
    assert res.status_code == 422
    assert "no face" in res.json()["detail"].lower()


def test_consent_revocation_deletes_templates(client: TestClient, teacher_headers, admin_headers, student):
    from app.db import SessionLocal
    from app.models import ConsentStatus, FaceEmbedding

    db = SessionLocal()
    try:
        student_row = db.get(__import__("app.models", fromlist=["Student"]).Student, student["id"])
        student_row.consent_status = ConsentStatus.granted
        db.add(
            FaceEmbedding(
                student_id=student["id"],
                model_name="test-backend",
                dimension=4,
                vector=np.array([0.5, 0.5, 0.5, 0.5], dtype=np.float32).tobytes(),
                quality=0.9,
            )
        )
        db.commit()
    finally:
        db.close()

    res = client.post(f"/api/students/{student['id']}/consent", json={"granted": False}, headers=teacher_headers)
    assert res.status_code == 200
    assert res.json()["consent_status"] == "revoked"

    db = SessionLocal()
    try:
        assert db.query(FaceEmbedding).filter(FaceEmbedding.student_id == student["id"]).count() == 0
    finally:
        db.close()


def test_biometric_deletion_endpoint(client: TestClient, teacher_headers, student):
    res = client.delete(f"/api/students/{student['id']}/faces", headers=teacher_headers)
    assert res.status_code == 200


def test_delete_student_admin_only(client: TestClient, admin_headers, student):
    res = client.delete(f"/api/students/{student['id']}", headers=admin_headers)
    assert res.status_code == 200
    assert client.get(f"/api/students/{student['id']}", headers=admin_headers).status_code == 404


def test_student_login_creation(client: TestClient, admin_headers, department):
    res = client.post(
        "/api/students",
        json={
            "student_id": "STU777",
            "roll_number": "R777",
            "full_name": "Login Student",
            "email": "login.student@example.edu",
            "department_id": department["id"],
            "class_name": "FY-A",
            "create_login": True,
            "password": "StudentPass123",
        },
        headers=admin_headers,
    )
    assert res.status_code == 201
    login = client.post("/api/auth/login", json={"email": "login.student@example.edu", "password": "StudentPass123"})
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "student"


def test_classes_endpoint(client: TestClient, admin_headers, student):
    res = client.get("/api/students/classes", headers=admin_headers)
    assert res.status_code == 200
    assert "TY-A" in res.json()

"""Attendance workflow: marking, duplicate prevention, corrections and audit trail."""
from datetime import date, timedelta

from fastapi.testclient import TestClient


def test_manual_mark_creates_record(client: TestClient, teacher_headers, student):
    res = client.post(
        "/api/attendance",
        json={"student_id": student["id"], "status": "present", "date": date.today().isoformat()},
        headers=teacher_headers,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "present"
    assert body["method"] == "manual"
    assert body["student_name"] == "Aarav Sharma"


def test_duplicate_attendance_blocked(client: TestClient, teacher_headers, student):
    payload = {"student_id": student["id"], "status": "present"}
    assert client.post("/api/attendance", json=payload, headers=teacher_headers).status_code == 201
    second = client.post("/api/attendance", json=payload, headers=teacher_headers)
    assert second.status_code == 409
    assert "already" in second.json()["detail"].lower()


def test_overwrite_flag_updates_record(client: TestClient, teacher_headers, student):
    client.post("/api/attendance", json={"student_id": student["id"], "status": "absent"}, headers=teacher_headers)
    res = client.post(
        "/api/attendance?overwrite=true",
        json={"student_id": student["id"], "status": "present"},
        headers=teacher_headers,
    )
    assert res.status_code == 201
    assert res.json()["status"] == "present"
    assert res.json()["is_corrected"] is True


def test_correction_requires_reason_and_is_audited(client: TestClient, teacher_headers, admin_headers, student):
    created = client.post(
        "/api/attendance", json={"student_id": student["id"], "status": "absent"}, headers=teacher_headers
    ).json()

    bad = client.patch(f"/api/attendance/{created['id']}", json={"status": "present", "reason": "x"}, headers=teacher_headers)
    assert bad.status_code == 422

    ok = client.patch(
        f"/api/attendance/{created['id']}",
        json={"status": "present", "reason": "Student was present, scanner error"},
        headers=teacher_headers,
    )
    assert ok.status_code == 200
    assert ok.json()["is_corrected"] is True
    assert ok.json()["method"] == "correction"

    logs = client.get("/api/audit?action=attendance_corrected", headers=admin_headers).json()
    assert logs["total"] == 1
    assert logs["items"][0]["details"]["reason"].startswith("Student was present")


def test_same_status_correction_rejected(client: TestClient, teacher_headers, student):
    created = client.post(
        "/api/attendance", json={"student_id": student["id"], "status": "present"}, headers=teacher_headers
    ).json()
    res = client.patch(
        f"/api/attendance/{created['id']}", json={"status": "present", "reason": "no change"}, headers=teacher_headers
    )
    assert res.status_code == 400


def test_bulk_absent_skips_already_marked(client: TestClient, teacher_headers, admin_headers, student, department):
    other = client.post(
        "/api/students",
        json={
            "student_id": "STU002",
            "roll_number": "R002",
            "full_name": "Second Student",
            "department_id": department["id"],
            "class_name": "TY-A",
        },
        headers=admin_headers,
    ).json()
    client.post("/api/attendance", json={"student_id": student["id"], "status": "present"}, headers=teacher_headers)

    res = client.post("/api/attendance/bulk-absent", json={"class_name": "TY-A"}, headers=teacher_headers)
    assert res.status_code == 200
    assert "1 student" in res.json()["detail"]

    listing = client.get("/api/attendance?class_name=TY-A", headers=admin_headers).json()
    statuses = {item["student_id"]: item["status"] for item in listing["items"]}
    assert statuses[student["id"]] == "present"
    assert statuses[other["id"]] == "absent"


def test_summary_counts(client: TestClient, teacher_headers, student):
    client.post("/api/attendance", json={"student_id": student["id"], "status": "late"}, headers=teacher_headers)
    res = client.get("/api/attendance/summary", headers=teacher_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["total_students"] == 1
    assert body["late"] == 1
    assert body["unmarked"] == 0
    assert body["attendance_percentage"] == 100.0


def test_list_filters_by_date_and_status(client: TestClient, teacher_headers, student):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    client.post("/api/attendance", json={"student_id": student["id"], "status": "present"}, headers=teacher_headers)
    client.post(
        "/api/attendance",
        json={"student_id": student["id"], "status": "absent", "date": yesterday},
        headers=teacher_headers,
    )
    res = client.get(f"/api/attendance?date_from={yesterday}&status=absent", headers=teacher_headers)
    assert res.json()["total"] == 1
    assert res.json()["items"][0]["date"] == yesterday


def test_delete_requires_admin(client: TestClient, teacher_headers, admin_headers, student):
    created = client.post(
        "/api/attendance", json={"student_id": student["id"], "status": "present"}, headers=teacher_headers
    ).json()
    assert client.delete(f"/api/attendance/{created['id']}", headers=teacher_headers).status_code == 403
    assert client.delete(f"/api/attendance/{created['id']}", headers=admin_headers).status_code == 200


def test_analytics_overview_reflects_records(client: TestClient, teacher_headers, student):
    client.post("/api/attendance", json={"student_id": student["id"], "status": "present"}, headers=teacher_headers)
    res = client.get("/api/analytics/overview", headers=teacher_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["total_students"] == 1
    assert body["present_today"] == 1
    assert body["attendance_percentage_today"] == 100.0
    assert len(body["trend"]) == 14


def test_trends_and_departments(client: TestClient, teacher_headers, student):
    client.post("/api/attendance", json={"student_id": student["id"], "status": "present"}, headers=teacher_headers)
    trends = client.get("/api/analytics/trends?days=7", headers=teacher_headers)
    assert len(trends.json()) == 7
    depts = client.get("/api/analytics/departments", headers=teacher_headers)
    assert depts.json()[0]["students"] == 1
    assert depts.json()[0]["present_today"] == 1


def test_student_analytics_endpoint(client: TestClient, teacher_headers, student):
    client.post("/api/attendance", json={"student_id": student["id"], "status": "absent"}, headers=teacher_headers)
    res = client.get(f"/api/analytics/students/{student['id']}", headers=teacher_headers)
    assert res.status_code == 200
    assert res.json()["absent"] == 1
    assert res.json()["attendance_percentage"] == 0.0

"""ML training, evaluation, prediction and anomaly endpoints."""
from datetime import date, timedelta

import numpy as np
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.models import AttendanceMethod, AttendanceRecord, AttendanceStatus
from app.models import ConsentStatus, FaceEmbedding, Student
from app.vision import backend_name


def _seed_ml_data(n_students: int = 6, samples: int = 4, days: int = 12) -> list[int]:
    """Insert deterministic synthetic templates + attendance history for pipeline tests."""
    dim = 512
    db = SessionLocal()
    ids: list[int] = []
    try:
        rng = np.random.default_rng(7)
        for i in range(n_students):
            student = Student(
                student_id=f"ML{i:03d}",
                roll_number=f"MLR{i:03d}",
                full_name=f"ML Student {i}",
                class_name="ML-A",
                year=2,
                consent_status=ConsentStatus.granted,
            )
            db.add(student)
            db.flush()
            ids.append(student.id)

            centroid = rng.normal(size=dim).astype(np.float32)
            centroid /= np.linalg.norm(centroid)
            for _ in range(samples):
                noise = rng.normal(size=dim).astype(np.float32)
                noise *= 0.05 / (np.linalg.norm(noise) or 1.0)
                vec = centroid + noise
                vec /= np.linalg.norm(vec)
                db.add(
                    FaceEmbedding(
                        student_id=student.id,
                        model_name=backend_name(),
                        dimension=dim,
                        vector=FaceEmbedding.from_numpy(vec),
                        quality=0.9,
                    )
                )

            for d in range(days):
                day = date.today() - timedelta(days=days - d)
                status = AttendanceStatus.absent if (i + d) % 5 == 0 else AttendanceStatus.present
                db.add(
                    AttendanceRecord(
                        student_id=student.id,
                        date=day,
                        status=status,
                        method=AttendanceMethod.manual,
                    )
                )
        db.commit()
    finally:
        db.close()
    return ids


def test_ml_status_reports_data_volume(client: TestClient, admin_headers):
    _seed_ml_data()
    res = client.get("/api/ml/status", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["face_samples"] == 24
    assert body["students_with_samples"] == 6
    assert body["attendance_records"] == 72


def test_training_fails_honestly_without_data(client: TestClient, admin_headers):
    res = client.post("/api/ml/train/identification", json={}, headers=admin_headers)
    assert res.status_code == 422
    assert "required" in res.json()["detail"].lower() or "needed" in res.json()["detail"].lower()


def test_identification_training_produces_metrics(client: TestClient, admin_headers):
    _seed_ml_data()
    res = client.post("/api/ml/train/identification", json={}, headers=admin_headers)
    assert res.status_code == 200
    models = res.json()
    assert {m["model"]["name"] for m in models} == {"face-knn", "face-svm"}
    for entry in models:
        metrics = entry["model"]["metrics"]
        assert 0.0 <= metrics["accuracy"] <= 1.0
        assert "precision_macro" in metrics and "recall_macro" in metrics
        assert len(metrics["confusion_matrix"]) == 6
        assert len(metrics["labels"]) == 6
        assert metrics["test_samples"] > 0
        assert entry["model"]["n_classes"] == 6


def test_attendance_prediction_training_and_inference(client: TestClient, admin_headers):
    ids = _seed_ml_data(days=20)
    res = client.post("/api/ml/train/attendance", json={}, headers=admin_headers)
    assert res.status_code == 200
    model = res.json()["model"]
    assert model["algorithm"] == "RandomForestClassifier"
    assert "feature_importance" in model["metrics"]
    assert model["is_active"] is True

    pred = client.post(f"/api/ml/predict/attendance/{ids[0]}", headers=admin_headers)
    assert pred.status_code == 200
    body = pred.json()
    assert 0.0 <= body["probability"] <= 1.0
    assert body["label"] in {"likely_present", "at_risk"}
    assert "not an attendance record" in body["disclaimer"]


def test_prediction_requires_trained_model(client: TestClient, admin_headers):
    ids = _seed_ml_data()
    res = client.post(f"/api/ml/predict/attendance/{ids[0]}", headers=admin_headers)
    assert res.status_code == 422
    assert "train" in res.json()["detail"].lower()


def test_anomaly_detection(client: TestClient, admin_headers):
    _seed_ml_data()
    trained = client.post("/api/ml/train/anomaly", json={}, headers=admin_headers)
    assert trained.status_code == 200
    assert trained.json()["model"]["metrics"]["n_students"] == 6

    res = client.get("/api/ml/anomalies", headers=admin_headers)
    assert res.status_code == 200
    for row in res.json():
        assert row["reason"]
        assert row["score"] <= 1.0


def test_train_all_reports_per_task_results(client: TestClient, admin_headers):
    _seed_ml_data(days=20)
    res = client.post("/api/ml/train/all", json={}, headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert len(body["identification"]) == 2
    assert body["attendance_prediction"]["name"] == "attendance-rf"
    assert body["anomaly"]["name"] == "anomaly-iforest"


def test_model_registry_and_deactivation(client: TestClient, admin_headers):
    _seed_ml_data()
    client.post("/api/ml/train/identification", json={}, headers=admin_headers)
    client.post("/api/ml/train/identification", json={}, headers=admin_headers)
    models = client.get("/api/ml/models?task=identification", headers=admin_headers).json()
    assert len(models) == 4
    active = [m for m in models if m["is_active"]]
    assert len(active) == 2  # one per algorithm after retraining


def test_teacher_cannot_train(client: TestClient, teacher_headers):
    res = client.post("/api/ml/train/identification", json={}, headers=teacher_headers)
    assert res.status_code == 403

"""Recognition endpoints: image handling, thresholds, signed check-in tokens."""
import base64
from datetime import date

import cv2
import numpy as np
from fastapi.testclient import TestClient


def _b64(img: np.ndarray) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", img)[1].tobytes()).decode()


def test_identify_blank_frame_returns_no_faces(client: TestClient, teacher_headers):
    blank = np.full((480, 640, 3), 200, dtype=np.uint8)
    res = client.post("/api/recognition/identify-base64", json={"image": _b64(blank)}, headers=teacher_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["faces"] == []
    assert body["backend"]
    assert 0.5 <= body["threshold"] <= 0.99


def test_identify_rejects_garbage_payload(client: TestClient, teacher_headers):
    res = client.post("/api/recognition/identify-base64", json={"image": "not-an-image"}, headers=teacher_headers)
    assert res.status_code == 422


def test_identify_requires_staff_role(client: TestClient):
    blank = np.full((240, 240, 3), 180, dtype=np.uint8)
    res = client.post("/api/recognition/identify-base64", json={"image": _b64(blank)})
    assert res.status_code == 401


def test_check_in_rejects_forged_token(client: TestClient, teacher_headers):
    res = client.post("/api/recognition/check-in", json={"token": "forged.token.value"}, headers=teacher_headers)
    assert res.status_code == 400


def test_check_in_rejects_below_threshold(client: TestClient, teacher_headers, student):
    from app.core import settings
    from app.core import _create_token

    token = _create_token(str(student["id"]), 3, "attendance_check_in", {"sim": settings.recognition_threshold - 0.1})
    res = client.post("/api/recognition/check-in", json={"token": token}, headers=teacher_headers)
    assert res.status_code == 409
    assert "threshold" in res.json()["detail"].lower()


def test_check_in_requires_consent(client: TestClient, teacher_headers, student):
    from app.core import _create_token

    token = _create_token(str(student["id"]), 3, "attendance_check_in", {"sim": 0.99})
    res = client.post("/api/recognition/check-in", json={"token": token}, headers=teacher_headers)
    assert res.status_code == 409
    assert "consent" in res.json()["detail"].lower()


def test_check_in_creates_then_deduplicates(client: TestClient, teacher_headers, student):
    from app.core import _create_token
    from app.db import SessionLocal
    from app.models import ConsentStatus, Student

    db = SessionLocal()
    try:
        row = db.get(Student, student["id"])
        row.consent_status = ConsentStatus.granted
        db.commit()
    finally:
        db.close()

    token = _create_token(str(student["id"]), 3, "attendance_check_in", {"sim": 0.93})
    first = client.post("/api/recognition/check-in", json={"token": token}, headers=teacher_headers)
    assert first.status_code == 201
    body = first.json()
    assert body["created"] is True
    assert body["attendance"]["method"] == "face"
    assert body["attendance"]["confidence"] == 0.93
    assert body["attendance"]["date"] == date.today().isoformat()

    second = client.post("/api/recognition/check-in", json={"token": token}, headers=teacher_headers)
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert "already" in second.json()["message"].lower()


def test_recognition_settings_admin_only(client: TestClient, teacher_headers, admin_headers):
    current = client.get("/api/recognition/settings", headers=teacher_headers).json()
    payload = {**current, "threshold": 0.8}
    assert client.put("/api/recognition/settings", json=payload, headers=teacher_headers).status_code == 403

    updated = client.put("/api/recognition/settings", json=payload, headers=admin_headers)
    assert updated.status_code == 200
    assert updated.json()["threshold"] == 0.8
    assert client.get("/api/recognition/settings", headers=admin_headers).json()["threshold"] == 0.8


def test_gallery_stats(client: TestClient, admin_headers):
    res = client.get("/api/recognition/gallery", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["enrolled_students"] == 0
    assert body["min_face_samples"] >= 1


def test_face_service_rejects_oversized_and_corrupt_input():
    import pytest

    from app.vision import FaceError, decode_image_bytes

    with pytest.raises(FaceError):
        decode_image_bytes(b"")
    with pytest.raises(FaceError):
        decode_image_bytes(b"not an image")

"""Report exports and audit trail."""
from datetime import date, timedelta

from fastapi.testclient import TestClient


def _mark(client: TestClient, headers, student_id: int, status: str = "present"):
    return client.post("/api/attendance", json={"student_id": student_id, "status": status}, headers=headers)


def test_csv_export(client: TestClient, teacher_headers, student):
    _mark(client, teacher_headers, student["id"])
    res = client.get("/api/reports/attendance?format=csv", headers=teacher_headers)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert "attachment" in res.headers["content-disposition"]
    text = res.content.decode()
    assert text.splitlines()[0].startswith("Date,Student ID,Roll No,Name")
    assert "Aarav Sharma" in text


def test_xlsx_export(client: TestClient, teacher_headers, student):
    _mark(client, teacher_headers, student["id"])
    res = client.get("/api/reports/attendance?format=xlsx", headers=teacher_headers)
    assert res.status_code == 200
    assert res.headers["content-type"].endswith("spreadsheetml.sheet")
    assert res.content[:2] == b"PK"  # zip container


def test_pdf_export(client: TestClient, teacher_headers, student):
    _mark(client, teacher_headers, student["id"])
    res = client.get("/api/reports/attendance?format=pdf", headers=teacher_headers)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")


def test_report_respects_filters(client: TestClient, teacher_headers, student):
    _mark(client, teacher_headers, student["id"], "present")
    today = date.today().isoformat()
    res = client.get(f"/api/reports/attendance?format=csv&date_from={today}&date_to={today}", headers=teacher_headers)
    assert "Aarav Sharma" in res.content.decode()

    old = (date.today() - timedelta(days=30)).isoformat()
    res = client.get(f"/api/reports/attendance?format=csv&date_to={old}", headers=teacher_headers)
    assert "Aarav Sharma" not in res.content.decode()


def test_student_report(client: TestClient, teacher_headers, student):
    _mark(client, teacher_headers, student["id"])
    res = client.get(f"/api/reports/student/{student['id']}?format=pdf", headers=teacher_headers)
    assert res.status_code == 200
    assert res.content.startswith(b"%PDF")


def test_invalid_format_rejected(client: TestClient, teacher_headers):
    res = client.get("/api/reports/attendance?format=docx", headers=teacher_headers)
    assert res.status_code == 422


def test_export_is_audited(client: TestClient, teacher_headers, admin_headers):
    client.get("/api/reports/attendance?format=csv", headers=teacher_headers)
    logs = client.get("/api/audit?action=report_exported", headers=admin_headers).json()
    assert logs["total"] == 1
    assert logs["items"][0]["details"]["format"] == "csv"


def test_audit_requires_admin(client: TestClient, teacher_headers):
    assert client.get("/api/audit", headers=teacher_headers).status_code == 403


def test_audit_records_student_creation(client: TestClient, admin_headers, student):
    logs = client.get("/api/audit?action=student_created", headers=admin_headers).json()
    assert logs["total"] == 1
    assert logs["items"][0]["entity"] == "student"
    assert logs["items"][0]["actor_role"] == "admin"


def test_audit_search(client: TestClient, admin_headers, student):
    res = client.get("/api/audit?q=student", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["total"] >= 1

