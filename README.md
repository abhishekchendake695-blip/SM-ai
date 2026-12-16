# SmartAttend AI

AI-powered attendance management platform — React dashboard, FastAPI backend, real face recognition and
inspectable machine-learning models. Runs on a laptop in one command; deploys to PostgreSQL + Docker behind HTTPS.

Everything lives in **~30 files**: one module per concern on the backend, one bundle per area on the frontend.

---

## 1. Run it (no configuration needed)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

Open <http://127.0.0.1:8000> and sign in:

| | |
| --- | --- |
| Email | `admin@smartattend.dev` |
| Password | `SmartAttend@123` |

On first start the app creates the SQLite database, generates a signing key in `storage/.secret_key` and
bootstraps that admin account. **Change the password from Settings immediately.**

* API docs: <http://127.0.0.1:8000/api/docs>
* Health: <http://127.0.0.1:8000/api/health>

### Frontend development

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, proxies /api to :8000
npm run build        # writes frontend/dist, which the backend then serves at /
```

### Optional demo dataset

```bash
cd backend
python -m app.seed --demo --synthetic-templates
```

Creates 4 departments, 2 teachers, 24 students, 30 days of attendance and synthetic face templates so the ML
pipeline can be trained. Every seeded row is marked `DEMO DATA (seed script)`; synthetic templates use
`source="synthetic-demo"` and will never match a real face.

Demo logins: `principal@smartattend.dev` / `teacher@smartattend.dev`, password `SmartAttend@123`.

---

## 2. File map

```
smartattend-ai/
├── backend/
│   ├── app/
│   │   ├── core.py        settings + password/JWT helpers + FastAPI dependencies
│   │   ├── db.py          engine, session factory, declarative base
│   │   ├── models.py      users, teachers, departments, students, face embeddings,
│   │   │                  attendance, ML models, predictions, audit log, settings
│   │   ├── schemas.py     every Pydantic request/response contract
│   │   ├── vision.py      image decode, face detection, liveness, embeddings, matching
│   │   ├── ml.py          KNN/SVM identification, Random Forest forecast, Isolation Forest
│   │   ├── services.py    analytics, report rendering (CSV/XLSX/PDF), audit, runtime settings
│   │   ├── api.py         all HTTP routes (auth, admin, students, attendance, recognition,
│   │   │                  analytics, ml, reports)
│   │   ├── seed.py        table creation, admin bootstrap, demo dataset
│   │   └── main.py        app factory, CORS, error handling, SPA mount
│   ├── tests/
│   │   ├── conftest.py    isolated database + auth fixtures
│   │   └── test_all.py    69 tests across auth, students, attendance, ML, recognition, reports
│   ├── requirements.txt   runtime + test dependencies
│   ├── pytest.ini
│   └── .env.example       all optional overrides
├── frontend/
│   ├── src/
│   │   ├── api.js             fetch wrapper + formatters
│   │   ├── ui.jsx             auth/theme/toast providers + UI kit
│   │   ├── components.jsx     layout shell, camera capture, student dialog
│   │   ├── pages-home.jsx     login, dashboard, students
│   │   ├── pages-attendance.jsx  face attendance, attendance register
│   │   ├── pages-insights.jsx    analytics, ML Studio, reports, audit, settings
│   │   ├── App.jsx            routes + access guards
│   │   ├── main.jsx           entry point
│   │   └── index.css          Tailwind layers + design tokens
│   ├── index.html, package.json, vite.config.js (PostCSS inline), tailwind.config.js
├── Dockerfile, docker-compose.yml, .gitignore, README.md
```

---

## 3. Features

**Auth & roles** — JWT sessions, bcrypt hashing, forgot/reset password, admin / teacher / student scopes,
account disable.

**Students** — search, filters, pagination, class + department, optional student login, consent tracking.

**Face attendance** — browser camera, OpenCV detection, quality scoring, embedding + cosine similarity,
configurable threshold and safety margin, liveness heuristics, duplicate prevention, signed check-in tokens.

**Attendance** — manual marking, bulk "mark unmarked absent", corrections with mandatory reason, per-day
history, full audit trail.

**Analytics** — KPIs, 14/30/60/90-day trends, department comparison, at-risk list, student drill-down,
anomaly review.

**ML Studio** — train and inspect four models with accuracy, macro precision/recall/F1, confusion matrix,
per-class table and feature importance.

**Reports** — CSV, Excel and PDF exports for any date range, department or class; per-student reports.

**UX** — dark/light themes with persistence, responsive sidebar + mobile bottom nav, skeletons, toasts,
empty states, keyboard-friendly modals.

---

## 4. Face recognition: what is real

Frames are decoded, faces detected (OpenCV Haar cascade), padded, quality-scored, embedded, and compared with
stored templates by cosine similarity; the decision uses threshold + safety margin + liveness.

| Backend | How to get it | Use |
| --- | --- | --- |
| `facenet` | `pip install keras-facenet` | Production, 512-d FaceNet embeddings |
| `deepface` | `pip install deepface` | Alternative FaceNet512 |
| `opencv-hog` | built in, no download | Default fallback so the app runs offline. Classical descriptor, **not biometric-grade** |

`EMBEDDING_BACKEND=auto` picks the best available. The active backend is shown in the UI, returned by every
response and stored with each trained model. Templates are scoped per backend, so installing FaceNet means
re-enrolling faces.

Safety rules in code:

* No attendance is written on a low-confidence or uncertain match.
* Two students within the safety margin → `uncertain`, needs human verification.
* Liveness failure → `low_quality`, never auto-marked.
* Check-in requires a server-signed 3-minute token issued only for a verified match — the browser cannot
  invent a confidence score.
* Duplicate prevention is a database constraint on `(student, date, session)`.
* Manual entries are always labelled `method = manual`.

---

## 5. Machine learning

| Model | Algorithm | Metrics |
| --- | --- | --- |
| `face-knn` | KNN, cosine metric | accuracy, macro P/R/F1, confusion matrix, per-class |
| `face-svm` | SVM, RBF | same |
| `attendance-rf` | RandomForestClassifier (250 trees) | accuracy, macro P/R/F1, feature importance |
| `anomaly-iforest` | IsolationForest | flagged count, anomaly ratio |

Training on insufficient data returns HTTP 422 with the exact shortfall — nothing is faked. Metrics come from
a held-out split; feature engineering uses expanding history only (no leakage). Forecasts carry a disclaimer
and are never written into attendance records.

---

## 6. Configuration (all optional)

`backend/.env` — every value has a working default.

| Variable | Default | Meaning |
| --- | --- | --- |
| `SECRET_KEY` | auto-generated | JWT signing key, persisted in `storage/.secret_key` |
| `DATABASE_URL` | `sqlite:///./smartattend.db` | Use `postgresql+psycopg2://user:pass@host:5432/db` in production |
| `CORS_ORIGINS` | `*` | Any origin; set a list only to restrict domains |
| `EMBEDDING_BACKEND` | `auto` | `auto`, `facenet`, `deepface`, `opencv` |
| `RECOGNITION_THRESHOLD` | `0.72` | Minimum cosine similarity (also editable in Settings) |
| `RECOGNITION_MARGIN` | `0.04` | Top-two gap below which a match is *uncertain* |
| `LIVENESS_ENABLED` | `true` | Reject blurred / badly exposed / multi-face frames |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | `admin@smartattend.dev` / `SmartAttend@123` | First admin, created when the user table is empty |

---

## 7. Testing

```bash
cd backend
pytest -q            # 69 tests, ~55 s
```

Covers auth + RBAC, password reset, student CRUD and duplicates, consent enforcement, blank-frame rejection,
biometric deletion, attendance duplicates/corrections/bulk absent, audit assertions, ML training with real
metrics, prediction guardrails, signed check-in tokens (forged, below threshold, no consent, duplicate), and
CSV/XLSX/PDF contents.

---

## 8. Deployment

```bash
cp backend/.env.example .env     # then set a strong ADMIN_PASSWORD (required)
docker compose up --build                # PostgreSQL + app on :8000
```

Manual: install requirements → point `DATABASE_URL` at PostgreSQL → `cd frontend && npm ci && npm run build`
→ run Uvicorn behind a reverse proxy with **HTTPS** (browsers only allow camera access on HTTPS or localhost).

Render / Railway: connect the repo, Dockerfile is detected, deploy. Set `DATABASE_URL` to the managed
Postgres URL if you want data to survive redeploys. Nothing else is required.

---

## 9. Security & privacy

* bcrypt (12 rounds), explicit 72-byte truncation.
* JWT `type` claim separates `access`, `password_reset` and `attendance_check_in` tokens.
* Password reset never reveals whether an account exists.
* Consent is recorded before any template can be stored; revoking consent deletes every template.
* Embedding vectors are stored as float32 blobs and never serialised by any endpoint.
* Every privileged action writes an audit row (actor, role, entity, details, IP, timestamp).

**Known limitations:** liveness is a set of image-quality heuristics, not a certified anti-spoofing model; the
`opencv-hog` backend is for development (install `keras-facenet` for real embeddings); no email delivery for
reset tokens outside development; no refresh-token rotation yet.

---

## Deploy on Render (Docker)

1. Push this folder so that `Dockerfile`, `frontend/`, `backend/` and `render.yaml` are at the **repo root**.
2. Render dashboard → **New → Blueprint** → pick the repo. It creates the web service and a PostgreSQL database.
3. When asked, enter `ADMIN_PASSWORD`. Deploy, then sign in with `admin@smartattend.dev` and that password.

Manual setup instead of a Blueprint: New → Web Service → Runtime **Docker**, Root Directory blank,
and set env vars `DATABASE_URL`, `ADMIN_PASSWORD`, `ENVIRONMENT=production`.
Note: free Render services have no persistent disk, so uploaded face images in `storage/` are lost on
redeploy; use a paid plan with a disk mounted at `/app/storage` for permanent storage.
