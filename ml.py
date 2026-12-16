from __future__ import annotations
"""Machine-learning engine: identification, attendance forecasting, anomalies."""
"""Machine-learning engine: identification (KNN/SVM), attendance prediction (RandomForest)
and anomaly detection (IsolationForest).

Every model is trained on data that is actually present in the database. Metrics come
from a held-out split; nothing is pre-filled or simulated. If there is not enough data
the trainer raises `NotEnoughData` and the API reports that honestly.
"""

import json
import logging
from datetime import date as date_type, datetime, timedelta
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.svm import SVC
from sqlalchemy.orm import Session

from app.core import settings
from app.models import AttendanceRecord, AttendanceStatus
from app.models import MLModel
from app.models import ConsentStatus, FaceEmbedding, Student

log = logging.getLogger("smartattend.ml")


class NotEnoughData(Exception):
    """Raised when the database does not hold enough labelled rows to train."""


# --------------------------------------------------------------------------- helpers
def _version() -> str:
    return datetime.utcnow().strftime("%Y%m%d-%H%M%S")


def _save_artifact(name: str, version: str, payload: dict[str, Any]) -> str:
    """Store artifacts relative to the storage dir so the database stays portable."""
    path = settings.models_dir / f"{name}-{version}.joblib"
    joblib.dump(payload, path)
    return f"models/{path.name}"


def _artifact_file(artifact_path: str):
    path = Path(artifact_path)
    return path if path.is_absolute() else settings.storage_dir / path


def _register(
    db: Session,
    *,
    name: str,
    algorithm: str,
    task: str,
    metrics: dict[str, Any],
    params: dict[str, Any],
    n_samples: int,
    n_classes: int,
    artifact_path: str | None,
    backend: str | None = None,
    activate: bool = True,
) -> MLModel:
    if activate:
        for old in (
            db.query(MLModel)
            .filter(MLModel.task == task, MLModel.name == name, MLModel.is_active.is_(True))
            .all()
        ):
            old.is_active = False
    model = MLModel(
        name=name,
        version=_version(),
        algorithm=algorithm,
        task=task,
        metrics=metrics,
        params=params,
        n_samples=n_samples,
        n_classes=n_classes,
        artifact_path=artifact_path,
        embedding_backend=backend,
        is_active=activate,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return model


def _classification_metrics(y_true, y_pred, labels: list[int], label_names: list[str]) -> dict[str, Any]:
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    report = classification_report(
        y_true,
        y_pred,
        labels=labels,
        target_names=label_names,
        output_dict=True,
        zero_division=0,
    )
    per_class = {
        name: {
            "precision": round(float(report[name]["precision"]), 4),
            "recall": round(float(report[name]["recall"]), 4),
            "f1_score": round(float(report[name]["f1-score"]), 4),
            "support": int(report[name]["support"]),
        }
        for name in label_names
        if name in report
    }
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_macro": round(float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "recall_macro": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "confusion_matrix": cm.tolist(),
        "labels": label_names,
        "per_class": per_class,
        "support": int(len(y_true)),
    }


def active_model(db: Session, task: str) -> MLModel | None:
    return (
        db.query(MLModel)
        .filter(MLModel.task == task, MLModel.is_active.is_(True))
        .order_by(MLModel.trained_at.desc())
        .first()
    )


# --------------------------------------------------------------------------- identification
def _embedding_dataset(db: Session, backend: str) -> tuple[np.ndarray, np.ndarray, list[int], dict[int, Student]]:
    rows = (
        db.query(FaceEmbedding, Student)
        .join(Student, FaceEmbedding.student_id == Student.id)
        .filter(
            Student.is_active.is_(True),
            Student.consent_status == ConsentStatus.granted,
            FaceEmbedding.model_name == backend,
        )
        .all()
    )
    by_student: dict[int, list[np.ndarray]] = {}
    students: dict[int, Student] = {}
    dim: int | None = None
    for emb, student in rows:
        vec = emb.to_numpy()
        if dim is None:
            dim = vec.shape[0]
        if vec.shape[0] != dim:
            continue
        by_student.setdefault(student.id, []).append(vec)
        students[student.id] = student

    # a class needs at least 2 samples to be evaluable
    usable = {sid: vecs for sid, vecs in by_student.items() if len(vecs) >= 2}
    if len(usable) < 2:
        raise NotEnoughData(
            "At least 2 students with 2+ face samples each are required to train an identification model. "
            f"Found {len(usable)}."
        )

    X = np.vstack([v for vecs in usable.values() for v in vecs]).astype(np.float32)
    y = np.concatenate([[sid] * len(vecs) for sid, vecs in usable.items()]).astype(np.int64)
    if len(y) < 6:
        raise NotEnoughData(f"Only {len(y)} face samples available; at least 6 are needed.")
    return X, y, sorted(usable.keys()), students


def train_identification(db: Session, *, test_size: float | None = None, activate: bool = True) -> list[MLModel]:
    from app.vision import backend_name

    backend = backend_name()
    X, y, class_ids, students = _embedding_dataset(db, backend)
    test_size = test_size or settings.ml_test_size
    label_names = [students[cid].roll_number for cid in class_ids]

    counts = pd.Series(y).value_counts()
    stratify = y if int(counts.min()) >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=settings.ml_random_state, stratify=stratify
    )

    models: list[MLModel] = []
    candidates = {
        # embeddings are already L2-normalised: no feature scaling, cosine geometry is meaningful
        "face-knn": (
            "KNN (cosine)",
            Pipeline(
                [
                    ("clf", KNeighborsClassifier(n_neighbors=min(3, max(1, len(X_train))), metric="cosine", weights="distance")),
                ]
            ),
            {"n_neighbors": min(3, max(1, len(X_train))), "metric": "cosine", "weights": "distance"},
        ),
        "face-svm": (
            "SVM (RBF)",
            Pipeline(
                [
                    ("clf", SVC(kernel="rbf", C=10.0, gamma="scale", random_state=settings.ml_random_state)),
                ]
            ),
            {"kernel": "rbf", "C": 10.0, "gamma": "scale"},
        ),
    }

    for name, (algorithm, pipeline, params) in candidates.items():
        try:
            pipeline.fit(X_train, y_train)
            pred = pipeline.predict(X_test)
            metrics = _classification_metrics(y_test, pred, class_ids, label_names)
        except Exception as exc:  # noqa: BLE001 - one model failing must not abort the other
            log.exception("Training %s failed", name)
            metrics = {"error": str(exc)}
            pipeline = None  # type: ignore[assignment]

        artifact = None
        if pipeline is not None:
            artifact = _save_artifact(name, _version(), {"model": pipeline, "class_ids": class_ids, "backend": backend})
        metrics["test_size"] = test_size
        metrics["train_samples"] = int(len(X_train))
        metrics["test_samples"] = int(len(X_test))
        models.append(
            _register(
                db,
                name=name,
                algorithm=algorithm,
                task="identification",
                metrics=metrics,
                params={**params, "embedding_backend": backend, "dimension": int(X.shape[1])},
                n_samples=int(len(X)),
                n_classes=len(class_ids),
                artifact_path=artifact,
                backend=backend,
                activate=activate,
            )
        )
    return models


# --------------------------------------------------------------------------- attendance prediction
def _attendance_frame(db: Session) -> pd.DataFrame:
    rows = (
        db.query(
            AttendanceRecord.student_id,
            AttendanceRecord.date,
            AttendanceRecord.status,
            Student.department_id,
            Student.year,
            Student.class_name,
        )
        .join(Student, AttendanceRecord.student_id == Student.id)
        .filter(Student.is_active.is_(True))
        .order_by(AttendanceRecord.date.asc())
        .all()
    )
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["student_id", "date", "status", "department_id", "year", "class_name"])
    df["date"] = pd.to_datetime(df["date"])
    return df


def _build_prediction_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["student_id", "date"]).copy()
    # pandas may hold enum members or plain strings depending on the driver
    status = df["status"].map(lambda s: s.value if hasattr(s, "value") else str(s))
    df["is_present"] = (status != AttendanceStatus.absent.value).astype(int)
    df["day_of_week"] = df["date"].dt.dayofweek
    df["day_of_month"] = df["date"].dt.day
    df["month"] = df["date"].dt.month
    df["is_month_boundary"] = ((df["day_of_month"] <= 3) | (df["day_of_month"] >= 28)).astype(int)
    # expanding history only (no leakage from the current day's label)
    grp = df.groupby("student_id")["is_present"]
    df["prior_rate"] = grp.transform(lambda s: s.shift(1).expanding().mean()).fillna(0.75)
    df["prior_count"] = grp.transform(lambda s: s.shift(1).expanding().count()).fillna(0)
    df["prior_late_rate"] = (
        df.assign(is_late=(status == AttendanceStatus.late.value).astype(int))
        .groupby("student_id")["is_late"]
        .transform(lambda s: s.shift(1).expanding().mean())
        .fillna(0.0)
    )
    df["dept_code"] = df["department_id"].fillna(-1).astype(int)
    return df


PREDICTION_FEATURES = [
    "day_of_week",
    "day_of_month",
    "month",
    "is_month_boundary",
    "prior_rate",
    "prior_count",
    "prior_late_rate",
    "year",
]


def train_attendance_predictor(db: Session, *, test_size: float | None = None, activate: bool = True) -> MLModel:
    df = _attendance_frame(db)
    if df.empty or len(df) < 30:
        raise NotEnoughData(
            f"At least 30 attendance records are required to train the predictor; found {len(df)}."
        )
    feat = _build_prediction_features(df)
    feat = feat[feat["prior_count"] >= 1]  # first record of a student carries no history
    if len(feat) < 25:
        raise NotEnoughData(f"Only {len(feat)} usable rows after history features; at least 25 are needed.")

    X = feat[PREDICTION_FEATURES].astype(float).values
    y = feat["is_present"].values
    if len(set(y.tolist())) < 2:
        raise NotEnoughData("Attendance history contains only one class label; cannot train a classifier.")

    test_size = test_size or settings.ml_test_size
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=settings.ml_random_state, stratify=y
    )
    clf = RandomForestClassifier(
        n_estimators=250,
        max_depth=8,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=settings.ml_random_state,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)
    pred = clf.predict(X_test)

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, pred)), 4),
        "precision_macro": round(float(precision_score(y_test, pred, average="macro", zero_division=0)), 4),
        "recall_macro": round(float(recall_score(y_test, pred, average="macro", zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, pred, average="macro", zero_division=0)), 4),
        "confusion_matrix": confusion_matrix(y_test, pred, labels=[0, 1]).tolist(),
        "labels": ["absent", "present"],
        "feature_importance": {
            name: round(float(imp), 4)
            for name, imp in sorted(
                zip(PREDICTION_FEATURES, clf.feature_importances_, strict=True), key=lambda kv: kv[1], reverse=True
            )
        },
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "test_size": test_size,
        "note": "Predictions are forecasts, not attendance records.",
    }
    artifact = _save_artifact("attendance-rf", _version(), {"model": clf, "features": PREDICTION_FEATURES})
    return _register(
        db,
        name="attendance-rf",
        algorithm="RandomForestClassifier",
        task="attendance_prediction",
        metrics=metrics,
        params={"n_estimators": 250, "max_depth": 8, "features": PREDICTION_FEATURES},
        n_samples=int(len(feat)),
        n_classes=2,
        artifact_path=artifact,
        activate=activate,
    )


def predict_attendance(db: Session, student_id: int, on_date: date_type | None = None) -> dict[str, Any]:
    model = active_model(db, "attendance_prediction")
    if model is None or not model.artifact_path:
        raise NotEnoughData("No trained attendance-prediction model is active. Train one from the ML Studio first.")
    payload = joblib.load(_artifact_file(model.artifact_path))
    clf = payload["model"]

    student = db.get(Student, student_id)
    if student is None:
        raise ValueError("Student not found")

    df = _attendance_frame(db)
    if df.empty:
        raise NotEnoughData("No attendance history available to build features.")
    feat = _build_prediction_features(df[df["student_id"] == student_id])
    if feat.empty:
        raise NotEnoughData("This student has no attendance history yet.")

    last = feat.iloc[-1]
    target = on_date or (last["date"].date() + timedelta(days=1))
    target_ts = pd.Timestamp(target)
    row = {
        "day_of_week": target_ts.dayofweek,
        "day_of_month": target_ts.day,
        "month": target_ts.month,
        "is_month_boundary": int(target_ts.day <= 3 or target_ts.day >= 28),
        "prior_rate": float(last["prior_rate"]),
        "prior_count": float(last["prior_count"]) + 1,
        "prior_late_rate": float(last["prior_late_rate"]),
        "year": float(student.year),
    }
    X = np.array([[row[f] for f in payload["features"]]], dtype=float)
    proba = float(clf.predict_proba(X)[0][1])
    label = "likely_present" if proba >= 0.5 else "at_risk"
    return {
        "student_id": student_id,
        "date": target.isoformat(),
        "probability": round(proba, 4),
        "label": label,
        "model_id": model.id,
        "features": row,
    }


# --------------------------------------------------------------------------- anomaly detection
def _student_windows(db: Session, days: int = 60) -> pd.DataFrame:
    since = date_type.today() - timedelta(days=days)
    rows = (
        db.query(AttendanceRecord.student_id, AttendanceRecord.date, AttendanceRecord.status)
        .filter(AttendanceRecord.date >= since)
        .all()
    )
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["student_id", "date", "status"])
    df["date"] = pd.to_datetime(df["date"])
    status = df["status"].map(lambda s: s.value if hasattr(s, "value") else str(s))
    df["is_absent"] = (status == AttendanceStatus.absent.value).astype(int)
    df["is_late"] = (status == AttendanceStatus.late.value).astype(int)
    agg = (
        df.groupby("student_id")
        .agg(
            sessions=("date", "count"),
            absent_rate=("is_absent", "mean"),
            late_rate=("is_late", "mean"),
            last_date=("date", "max"),
        )
        .reset_index()
    )
    agg["recency_days"] = (pd.Timestamp(date_type.today()) - agg["last_date"]).dt.days
    return agg


def train_anomaly_detector(db: Session, *, activate: bool = True) -> MLModel:
    agg = _student_windows(db)
    if agg.empty or len(agg) < 5:
        raise NotEnoughData(
            f"At least 5 students with attendance history are needed for anomaly detection; found {len(agg)}."
        )
    features = ["absent_rate", "late_rate", "recency_days"]
    X = agg[features].astype(float).values
    model = IsolationForest(
        n_estimators=200,
        contamination="auto",
        random_state=settings.ml_random_state,
    )
    model.fit(X)
    scores = model.decision_function(X)
    preds = model.predict(X)
    n_anom = int((preds == -1).sum())

    metrics = {
        "n_students": int(len(agg)),
        "n_anomalies": n_anom,
        "anomaly_ratio": round(n_anom / len(agg), 4),
        "mean_score": round(float(np.mean(scores)), 4),
        "min_score": round(float(np.min(scores)), 4),
        "features": features,
        "note": "IsolationForest flags unusual attendance behaviour for review; it does not label misconduct.",
    }
    artifact = _save_artifact("anomaly-iforest", _version(), {"model": model, "features": features})
    return _register(
        db,
        name="anomaly-iforest",
        algorithm="IsolationForest",
        task="anomaly",
        metrics=metrics,
        params={"n_estimators": 200, "contamination": "auto"},
        n_samples=int(len(agg)),
        n_classes=2,
        artifact_path=artifact,
        activate=activate,
    )


def detect_anomalies(db: Session, limit: int = 20) -> list[dict[str, Any]]:
    model = active_model(db, "anomaly")
    if model is None or not model.artifact_path:
        raise NotEnoughData("No trained anomaly-detection model is active. Train one from the ML Studio first.")
    payload = joblib.load(_artifact_file(model.artifact_path))
    clf = payload["model"]
    agg = _student_windows(db)
    if agg.empty:
        return []

    X = agg[payload["features"]].astype(float).values
    scores = clf.decision_function(X)
    preds = clf.predict(X)
    agg["score"] = scores
    agg["is_anomaly"] = preds == -1

    flagged = agg[agg["is_anomaly"]].sort_values("score").head(limit)
    out: list[dict[str, Any]] = []
    for _, row in flagged.iterrows():
        student = db.get(Student, int(row["student_id"]))
        if student is None:
            continue
        reasons = []
        if row["absent_rate"] >= 0.5:
            reasons.append(f"{row['absent_rate'] * 100:.0f}% absences in the last 60 days")
        if row["late_rate"] >= 0.3:
            reasons.append(f"{row['late_rate'] * 100:.0f}% late arrivals")
        if row["recency_days"] >= 14:
            reasons.append(f"no attendance recorded for {int(row['recency_days'])} days")
        out.append(
            {
                "student_id": student.id,
                "student_code": student.student_id,
                "full_name": student.full_name,
                "roll_number": student.roll_number,
                "score": round(float(row["score"]), 4),
                "reason": "; ".join(reasons) or "Unusual attendance pattern compared with the cohort",
                "window_start": (date_type.today() - timedelta(days=60)),
                "window_end": date_type.today(),
            }
        )
    return out


def train_all(db: Session, *, test_size: float | None = None, activate: bool = True) -> dict[str, Any]:
    results: dict[str, Any] = {"identification": [], "attendance_prediction": None, "anomaly": None, "errors": []}
    try:
        results["identification"] = [
            {"id": m.id, "name": m.name, "algorithm": m.algorithm, "metrics": m.metrics}
            for m in train_identification(db, test_size=test_size, activate=activate)
        ]
    except NotEnoughData as exc:
        results["errors"].append(f"identification: {exc}")
    try:
        m = train_attendance_predictor(db, test_size=test_size, activate=activate)
        results["attendance_prediction"] = {"id": m.id, "name": m.name, "metrics": m.metrics}
    except NotEnoughData as exc:
        results["errors"].append(f"attendance_prediction: {exc}")
    try:
        m = train_anomaly_detector(db, activate=activate)
        results["anomaly"] = {"id": m.id, "name": m.name, "metrics": m.metrics}
    except NotEnoughData as exc:
        results["errors"].append(f"anomaly: {exc}")
    return results


def metrics_json(model: MLModel) -> str:  # pragma: no cover - debugging helper
    return json.dumps(model.metrics, indent=2)

