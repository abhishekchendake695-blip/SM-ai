from __future__ import annotations
"""Face pipeline: decoding, detection, liveness, embeddings and matching."""
"""Image decoding, face detection and liveness heuristics (OpenCV)."""

import base64
import binascii
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from app.core import settings


class FaceError(Exception):
    """Raised when an image cannot be used for recognition."""


_CASCADE: cv2.CascadeClassifier | None = None


def _cascade() -> cv2.CascadeClassifier:
    global _CASCADE
    if _CASCADE is None:
        path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        clf = cv2.CascadeClassifier(path)
        if clf.empty():  # pragma: no cover - packaging issue
            raise FaceError("OpenCV frontal-face cascade could not be loaded")
        _CASCADE = clf
    return _CASCADE


def decode_image_bytes(data: bytes) -> np.ndarray:
    """Decode raw image bytes (JPEG/PNG/WebP) into a BGR ndarray."""
    if not data:
        raise FaceError("Empty image payload")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise FaceError(f"Image larger than {settings.max_upload_mb} MB")
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise FaceError("Unsupported or corrupted image data")
    return img


def decode_base64_image(payload: str) -> np.ndarray:
    """Decode a data-URL or bare base64 string produced by the browser camera."""
    if "," in payload and payload.strip().lower().startswith("data:"):
        payload = payload.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise FaceError("Invalid base64 image payload") from exc
    return decode_image_bytes(raw)


def shrink(img: np.ndarray, max_width: int = 960) -> np.ndarray:
    """Downscale large camera frames to keep detection fast on mobile devices."""
    h, w = img.shape[:2]
    if w <= max_width:
        return img
    scale = max_width / float(w)
    return cv2.resize(img, (max_width, int(h * scale)), interpolation=cv2.INTER_AREA)


@dataclass
class FaceDetection:
    index: int
    box: tuple[int, int, int, int]
    crop: np.ndarray
    quality: float
    meta: dict[str, Any] = field(default_factory=dict)


def _quality_score(gray_face: np.ndarray, face_ratio: float, brightness: float) -> float:
    """0..1 heuristic combining sharpness, size and exposure."""
    sharp = float(cv2.Laplacian(gray_face, cv2.CV_64F).var())
    sharp_score = min(sharp / 250.0, 1.0)
    size_score = min(face_ratio / 0.25, 1.0)
    exposure = 1.0 - min(abs(brightness - 128.0) / 128.0, 1.0)
    return round(0.5 * sharp_score + 0.3 * size_score + 0.2 * exposure, 4)


def detect_faces(img: np.ndarray, max_faces: int | None = None) -> list[FaceDetection]:
    """Detect frontal faces and return padded crops with quality scores."""
    max_faces = max_faces or settings.max_faces_per_request
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    boxes = _cascade().detectMultiScale(
        gray,
        scaleFactor=1.12,
        minNeighbors=6,
        minSize=(60, 60),
        flags=cv2.CASCADE_SCALE_IMAGE,
    )
    if len(boxes) == 0:
        return []

    h, w = img.shape[:2]
    frame_area = float(w * h)
    detections: list[FaceDetection] = []
    # largest faces first so the primary subject is index 0
    ordered = sorted(boxes, key=lambda b: int(b[2]) * int(b[3]), reverse=True)[:max_faces]

    for idx, (x, y, fw, fh) in enumerate(ordered):
        pad = int(0.18 * max(fw, fh))
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(w, x + fw + pad), min(h, y + fh + pad)
        crop = img[y0:y1, x0:x1].copy()
        if crop.size == 0:
            continue
        face_ratio = (fw * fh) / frame_area
        face_gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        brightness = float(np.mean(face_gray))
        detections.append(
            FaceDetection(
                index=idx,
                box=(int(x), int(y), int(fw), int(fh)),
                crop=crop,
                quality=_quality_score(face_gray, face_ratio, brightness),
                meta={
                    "face_ratio": round(face_ratio, 4),
                    "brightness": round(brightness, 2),
                    "sharpness": round(float(cv2.Laplacian(face_gray, cv2.CV_64F).var()), 2),
                },
            )
        )
    return detections


def liveness_checks(det: FaceDetection, n_faces: int) -> dict[str, Any]:
    """Basic presentation-attack heuristics.

    These checks reject obvious spoofs (tiny, blurred, over/under-exposed or
    multi-person frames). They are *heuristics*, not a certified anti-spoofing
    model: high-confidence biometric decisions still require a human review
    when `passed` is False.
    """
    meta = det.meta
    reasons: list[str] = []
    if meta["sharpness"] < settings.liveness_min_sharpness:
        reasons.append("Image is too blurred to trust")
    if meta["brightness"] < settings.liveness_min_brightness:
        reasons.append("Face is under-exposed")
    if meta["brightness"] > settings.liveness_max_brightness:
        reasons.append("Face is over-exposed")
    if meta["face_ratio"] < settings.liveness_min_face_ratio:
        reasons.append("Face is too small in the frame")
    if n_faces > 1:
        reasons.append("Multiple faces detected; only single-subject frames are auto-marked")

    passed = not reasons
    return {
        "passed": passed,
        "enabled": settings.liveness_enabled,
        "score": round(det.quality if passed else det.quality * 0.5, 4),
        "reasons": reasons,
        "signals": meta,
    }


def to_jpeg(img: np.ndarray, quality: int = 88) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:  # pragma: no cover
        raise FaceError("Could not encode image")
    return buf.tobytes()

"""Pluggable face-embedding backends.

Resolution order for `EMBEDDING_BACKEND=auto`:
  1. keras-facenet  -> real FaceNet (InceptionResnetV1, 512-d) weights
  2. deepface       -> FaceNet512 through DeepFace
  3. opencv-hog     -> classical HOG descriptor, deterministic and offline

The classical descriptor keeps the platform fully runnable without a GPU or a
multi-hundred-megabyte weight download. It is *not* biometric-grade; for
production deployments install `keras-facenet` (or `deepface`) so real FaceNet
embeddings are used. The active backend is reported by every API response and
stored with each trained model, so results are never misattributed.
"""

import logging
from functools import lru_cache
from typing import Protocol

import cv2
import numpy as np

from app.core import settings

log = logging.getLogger("smartattend.face")


class EmbeddingProvider(Protocol):
    name: str
    dimension: int

    def embed(self, face_bgr: np.ndarray) -> np.ndarray: ...


def _l2(vec: np.ndarray) -> np.ndarray:
    vec = np.asarray(vec, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 1e-9 else vec


class OpenCVHOGProvider:
    """Classical HOG descriptor on a 128x128 equalised grayscale crop."""

    name = "opencv-hog-v1"
    dimension = 8100

    def __init__(self) -> None:
        self._hog = cv2.HOGDescriptor(
            _winSize=(128, 128),
            _blockSize=(16, 16),
            _blockStride=(8, 8),
            _cellSize=(8, 8),
            _nbins=9,
        )

    def embed(self, face_bgr: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY) if face_bgr.ndim == 3 else face_bgr
        gray = cv2.resize(gray, (128, 128), interpolation=cv2.INTER_AREA)
        gray = cv2.equalizeHist(gray)
        descriptor = self._hog.compute(gray).ravel()
        return _l2(descriptor)


class KerasFacenetProvider:
    """Real FaceNet embeddings via keras-facenet (pip install keras-facenet)."""

    name = "facenet-keras"
    dimension = 512

    def __init__(self) -> None:
        from keras_facenet import FaceNet  # type: ignore

        self._model = FaceNet()
        log.info("FaceNet (keras-facenet) embedding backend ready")

    def embed(self, face_bgr: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (160, 160), interpolation=cv2.INTER_AREA)
        batch = np.expand_dims(rgb.astype(np.float32), axis=0)
        vec = self._model.embeddings(batch)[0]
        return _l2(vec)


class DeepFaceProvider:
    """Real FaceNet512 embeddings via DeepFace (pip install deepface)."""

    name = "deepface-facenet512"
    dimension = 512

    def __init__(self) -> None:
        import deepface  # type: ignore  # noqa: F401

        self._represent = None
        log.info("DeepFace embedding backend ready (model loaded on first use)")

    def embed(self, face_bgr: np.ndarray) -> np.ndarray:
        from deepface import DeepFace  # type: ignore

        reps = DeepFace.represent(
            img_path=face_bgr,
            model_name="Facenet512",
            enforce_detection=False,
            detector_backend="skip",
        )
        return _l2(np.asarray(reps[0]["embedding"], dtype=np.float32))


def _build_provider(backend: str) -> EmbeddingProvider:
    backend = (backend or "auto").lower()

    if backend in ("auto", "facenet"):
        try:
            return KerasFacenetProvider()
        except Exception as exc:  # noqa: BLE001 - optional dependency
            if backend == "facenet":
                log.warning("keras-facenet unavailable (%s); install it to use real FaceNet", exc)

    if backend in ("auto", "deepface"):
        try:
            return DeepFaceProvider()
        except Exception as exc:  # noqa: BLE001
            if backend == "deepface":
                log.warning("deepface unavailable (%s); install it to use FaceNet512", exc)

    if backend not in ("auto", "opencv", "facenet", "deepface"):
        log.warning("Unknown EMBEDDING_BACKEND=%s, falling back to opencv-hog", backend)

    log.info("Using offline classical HOG descriptor (install keras-facenet for FaceNet)")
    return OpenCVHOGProvider()


@lru_cache(maxsize=1)
def get_provider() -> EmbeddingProvider:
    return _build_provider(settings.embedding_backend)


def backend_name() -> str:
    return get_provider().name


def embed_face(face_bgr: np.ndarray) -> np.ndarray:
    return get_provider().embed(face_bgr)

"""Face identification: gallery loading, cosine similarity and decision policy."""

import time
from dataclasses import dataclass
from datetime import date as date_type

import numpy as np
from sqlalchemy.orm import Session

from app.models import AttendanceRecord
from app.models import ConsentStatus, FaceEmbedding, Student
from app.schemas import DetectedFace, FaceMatch, RecognizeResponse
from app import vision as embedding_service
from app import vision as face_service
from app.services import settings_store


@dataclass
class Gallery:
    matrix: np.ndarray  # (n_samples, dim), L2-normalised
    student_ids: np.ndarray  # (n_samples,) index into students
    students: list[Student]
    backend: str

    @property
    def is_empty(self) -> bool:
        return self.matrix.size == 0


def load_gallery(db: Session, backend: str | None = None) -> Gallery:
    backend = backend or embedding_service.backend_name()
    rows = (
        db.query(FaceEmbedding, Student)
        .join(Student, FaceEmbedding.student_id == Student.id)
        .filter(Student.is_active.is_(True), Student.consent_status == ConsentStatus.granted)
        .filter(FaceEmbedding.model_name == backend)
        .all()
    )
    if not rows:
        return Gallery(np.zeros((0, 0), dtype=np.float32), np.zeros((0,), dtype=np.int64), [], backend)

    dim = rows[0][0].dimension
    vectors: list[np.ndarray] = []
    owner: list[int] = []
    students: list[Student] = []
    index_by_student: dict[int, int] = {}

    for emb, student in rows:
        vec = emb.to_numpy()
        if vec.shape[0] != dim:
            continue  # skip corrupt / mismatched template
        if student.id not in index_by_student:
            index_by_student[student.id] = len(students)
            students.append(student)
        vectors.append(vec)
        owner.append(index_by_student[student.id])

    if not vectors:
        return Gallery(np.zeros((0, 0), dtype=np.float32), np.zeros((0,), dtype=np.int64), [], backend)

    matrix = np.vstack(vectors).astype(np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    matrix = matrix / norms
    return Gallery(matrix, np.asarray(owner, dtype=np.int64), students, backend)


def _marked_student_ids(db: Session, day: date_type, session_label: str) -> set[int]:
    rows = (
        db.query(AttendanceRecord.student_id)
        .filter(AttendanceRecord.date == day, AttendanceRecord.session_label == session_label)
        .all()
    )
    return {r[0] for r in rows}


def _to_match(student: Student, similarity: float, marked: bool) -> FaceMatch:
    return FaceMatch(
        student_id=student.id,
        student_code=student.student_id,
        full_name=student.full_name,
        roll_number=student.roll_number,
        class_name=student.class_name,
        department_name=student.department.name if student.department else None,
        similarity=round(float(similarity), 4),
        already_marked=marked,
    )


def identify(
    db: Session,
    image_bgr: np.ndarray,
    *,
    day: date_type | None = None,
    session_label: str = "daily",
) -> RecognizeResponse:
    started = time.perf_counter()
    day = day or date_type.today()
    cfg = settings_store.recognition_config(db)
    threshold = cfg["threshold"]
    margin = cfg["margin"]
    liveness_enabled = cfg["liveness_enabled"]

    detections = face_service.detect_faces(image_bgr)
    gallery = load_gallery(db)
    marked = _marked_student_ids(db, day, session_label)

    faces: list[DetectedFace] = []
    for det in detections:
        live = face_service.liveness_checks(det, len(detections))
        candidates: list[FaceMatch] = []
        best: FaceMatch | None = None

        if gallery.is_empty:
            decision, message = "unknown", "No enrolled face templates are available for this backend"
        else:
            query = embedding_service.embed_face(det.crop)
            if query.shape[0] != gallery.matrix.shape[1]:
                decision, message = "unknown", "Embedding dimension mismatch; re-enroll this student"
            else:
                q = query / (np.linalg.norm(query) or 1.0)
                sims = gallery.matrix @ q
                per_student: dict[int, float] = {}
                for owner_idx, sim in zip(gallery.student_ids, sims, strict=True):
                    sid = gallery.students[int(owner_idx)].id
                    if sim > per_student.get(sid, -1.0):
                        per_student[sid] = float(sim)
                ranked = sorted(per_student.items(), key=lambda kv: kv[1], reverse=True)
                top = ranked[:3]
                id_to_student = {s.id: s for s in gallery.students}
                candidates = [_to_match(id_to_student[sid], sim, sid in marked) for sid, sim in top]

                best_score = top[0][1]
                runner_up = top[1][1] if len(top) > 1 else -1.0
                best = candidates[0]

                if best_score < threshold:
                    decision = "unknown"
                    message = f"Best similarity {best_score:.3f} is below the {threshold:.2f} threshold"
                elif len(top) > 1 and (best_score - runner_up) < margin:
                    decision = "uncertain"
                    message = "Two students score within the safety margin; manual verification required"
                elif not live["passed"] and liveness_enabled:
                    decision = "low_quality"
                    message = "; ".join(live["reasons"]) or "Liveness checks failed"
                else:
                    decision = "matched"
                    message = "Identity verified above threshold"

        faces.append(
            DetectedFace(
                index=det.index,
                box=[det.box[0], det.box[1], det.box[2], det.box[3]],
                quality=det.quality,
                liveness=live,
                decision=decision,
                match=best if decision in ("matched", "uncertain", "low_quality") else None,
                candidates=candidates,
                message=message,
            )
        )

    elapsed = (time.perf_counter() - started) * 1000.0
    return RecognizeResponse(
        faces=faces,
        threshold=threshold,
        margin=margin,
        backend=gallery.backend,
        image_width=int(image_bgr.shape[1]),
        image_height=int(image_bgr.shape[0]),
        processing_ms=round(elapsed, 2),
        liveness_enabled=liveness_enabled,
    )


# The recognition code refers to the face/embedding helpers through these aliases;
# after consolidation they all live in this module.
import sys as _sys

face_service = _sys.modules[__name__]
embedding_service = _sys.modules[__name__]
