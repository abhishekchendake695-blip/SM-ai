# Works with a FLAT repo (all files in the repo root, no frontend/ or backend/ folders).

# ---------- stage 1: build the React frontend ----------
FROM node:20-alpine AS web
WORKDIR /web
COPY package.json ./
RUN npm install
COPY index.html vite.config.js tailwind.config.js ./
COPY App.jsx main.jsx api.js ui.jsx components.jsx pages-home.jsx pages-attendance.jsx pages-insights.jsx index.css ./src/
RUN npm run build

# ---------- stage 2: python runtime ----------
FROM python:3.12-slim AS api
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    ENVIRONMENT=production

RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY __init__.py main.py api.py core.py db.py ml.py models.py schemas.py seed.py services.py vision.py ./app/
COPY --from=web /web/dist /frontend/dist

RUN mkdir -p /app/storage/models /app/storage/faces

ENV PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
