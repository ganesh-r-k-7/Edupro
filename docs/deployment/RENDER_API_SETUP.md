# Render API Setup Guide

**Date:** 2026-12-02  
**Phase:** R4.8-A Preparation  
**Repository:** `ganesh-r-k-7/Edupro` (Private)

---

## 1. Prerequisites

- Render account (https://render.com)
- GitHub account with access to `ganesh-r-k-7/Edupro` repository
- Render GitHub App installed on repository/organization

---

## 2. Dockerfile Compatibility Audit

### Current Dockerfile (`Dockerfile`)

```dockerfile
# Multi-stage build for EduPro API
FROM python:3.12-slim AS builder
# ... build dependencies, install from requirements.lock, install package
FROM python:3.12-slim AS runtime
# ... curl, non-root user, copy from builder
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ENVIRONMENT=production \
    API_HOST=0.0.0.0 \
    API_PORT=8000 \
    DATA_DIR=/app/data \
    MODELS_DIR=/app/models \
    REGISTRY_DIR=/app/models/registry \
    LOG_FORMAT=json \
    LOG_LEVEL=INFO
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health/live || exit 1
CMD ["uvicorn", "edup.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Render Compatibility Assessment

| Check | Status | Notes |
|-------|--------|-------|
| ASGI import path | ✅ `edup.api.main:app` | Correct |
| Port binding | ⚠️ Hardcoded 8000 | Render injects `PORT` env var; must use `$PORT` |
| Startup lifecycle | ✅ `lifespan` handler | Loads model on startup |
| Health endpoint | ✅ `/health/live` | Matches HEALTHCHECK |
| Readiness endpoint | ✅ `/health/ready` | Returns 503 if not ready |
| Environment config | ✅ Pydantic Settings | Reads from env vars |
| API authentication | ✅ Middleware | `AUTH_ENABLED`, `API_KEYS` |
| CORS configuration | ✅ Middleware | `CORS_ORIGINS`, `CORS_ENABLED` |
| Trusted hosts | ✅ Middleware | `TRUSTED_HOSTS`, `TRUSTED_HOSTS_ENABLED` |
| Model loading | ✅ Registry + fallback | Loads from `MODELS_DIR`/`REGISTRY_DIR` |
| Persistent paths | ✅ `/app/data`, `/app/models` | Mount Render disks here |
| Logging | ✅ JSON + correlation IDs | `LOG_FORMAT=json` |
| Graceful missing model | ✅ Degraded mode | Returns 503 on prediction endpoints |

### Critical Issue: Port Binding

**Current:** `CMD ["uvicorn", "edup.api.main:app", "--host", "0.0.0.0", "--port", "8000"]`

**Render requirement:** Must bind to `PORT` environment variable (injected by Render).

**Fix needed:** Modify CMD to use `$PORT` or create a startup script.

---

## 3. Required Dockerfile Modification

### Option A: Entrypoint Script (Recommended)

Create `docker-entrypoint.sh`:

```bash
#!/bin/bash
set -e

# Use PORT from Render, default to 8000
PORT=${PORT:-8000}

# Run migrations, checks, etc. if needed

exec uvicorn edup.api.main:app --host 0.0.0.0 --port "$PORT"
```

Update Dockerfile:
```dockerfile
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/docker-entrypoint.sh
ENTRYPOINT ["docker-entrypoint.sh"]
```

### Option B: Shell Form CMD

```dockerfile
CMD uvicorn edup.api.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

> **Note:** Shell form required for variable expansion. Exec form does not expand variables.

### Option C: Python Startup Script

Create `start.py`:
```python
import os
import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("edup.api.main:app", host="0.0.0.0", port=port)
```

Dockerfile:
```dockerfile
COPY start.py /app/
CMD ["python", "start.py"]
```

---

## 4. Render Service Configuration

### Service Type
- **Web Service** (not Background Worker, not Static Site)
- **Docker** runtime (not Native Python)

### Build Configuration
| Setting | Value |
|---------|-------|
| Repository | `ganesh-r-k-7/Edupro` |
| Branch | `main` |
| Runtime | Docker |
| Dockerfile Path | `./Dockerfile` |
| Build Command | (handled by Dockerfile) |
| Start Command | (handled by Dockerfile ENTRYPOINT/CMD) |

### Persistent Disks (Required for Staging)

| Mount Path | Size | Purpose |
|------------|------|---------|
| `/app/data` | 1 GB | Processed data (Parquet/CSV) |
| `/app/models` | 2 GB | Model artifacts + registry |

> **Cost:** ~$0.25/GB/month. Total ~$0.75/month for 3 GB.
> **Free tier:** No persistent disks. Staging REQUIRES paid disks.

### Environment Variables

Configure in Render Dashboard → Service → Environment:

| Variable | Value | Secret? |
|----------|-------|---------|
| `ENVIRONMENT` | `staging` | No |
| `AUTH_ENABLED` | `true` | No |
| `API_KEYS` | `key1,key2,key3` | **Yes** |
| `API_KEY_HEADER` | `X-API-Key` | No |
| `RATE_LIMIT_ENABLED` | `true` | No |
| `RATE_LIMIT_REQUESTS` | `100` | No |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | No |
| `CORS_ENABLED` | `true` | No |
| `CORS_ORIGINS` | `https://edupro-dashboard.streamlit.app` | No |
| `CORS_ALLOW_CREDENTIALS` | `false` | No |
| `CORS_ALLOW_METHODS` | `GET,POST,OPTIONS` | No |
| `CORS_ALLOW_HEADERS` | `*` | No |
| `TRUSTED_HOSTS_ENABLED` | `true` | No |
| `TRUSTED_HOSTS` | `edupro-api.onrender.com` | No |
| `MAX_REQUEST_SIZE_MB` | `10` | No |
| `DATA_DIR` | `/app/data` | No |
| `MODELS_DIR` | `/app/models` | No |
| `REGISTRY_DIR` | `/app/models/registry` | No |
| `LOG_LEVEL` | `INFO` | No |
| `LOG_FORMAT` | `json` | No |
| `LOG_REQUEST_TIMING` | `true` | No |
| `HEALTH_CHECK_DETAILED` | `true` | No |

> **Note:** `PORT` is automatically injected by Render. Do not set manually.

### Health Checks

Render uses the Docker `HEALTHCHECK` instruction:
- **Path:** `/health/live`
- **Interval:** 30s (matches Dockerfile)
- **Timeout:** 10s
- **Start period:** 10s

Readiness check (`/health/ready`) is for Kubernetes/orchestration; Render uses liveness.

---

## 5. Model & Data Population

### Initial Deployment (Empty Disks)

On first deploy, persistent disks are empty. The API will start in **degraded mode**:
- `/health` → `status: "degraded"`, `model_available: false`
- `/predict/enrollment` → 503
- `/model-info` → 503

### Populating Model Artifacts

**Option 1: GitHub Actions Retraining Workflow**
- Trigger manual retraining workflow
- Workflow produces model artifact in `models/registry/`
- Artifact must be synced to Render disk

**Option 2: Manual Upload (One-time)**
```bash
# From local machine with model artifacts
tar czf models.tar.gz models/
# Upload via Render shell or CI
```

**Option 3: Include in Docker Image (Not Recommended)**
- Increases image size
- Not versionable
- Violates immutable infrastructure

### Recommended: CI/CD Pipeline

1. GitHub Actions retraining workflow produces model
2. Artifact uploaded as workflow artifact
3. Separate deployment job downloads and syncs to Render disk (via SSH/SCP or Render API)

> **For R4.8-A:** Document the gap. R4.8-B will implement model sync.

---

## 6. Local Docker Testing (If Docker Available)

```bash
# Build
docker build -t edupro-api:test .

# Run with staging config
docker run --rm -p 8000:8000 \
  -e ENVIRONMENT=staging \
  -e AUTH_ENABLED=true \
  -e API_KEYS=test-key \
  -e RATE_LIMIT_ENABLED=true \
  -e CORS_ENABLED=true \
  -e CORS_ORIGINS="http://localhost:8501" \
  -e TRUSTED_HOSTS_ENABLED=true \
  -e TRUSTED_HOSTS=localhost \
  -e LOG_FORMAT=json \
  -e LOG_LEVEL=INFO \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/models:/app/models \
  edupro-api:test

# Test health
curl -f http://localhost:8000/health/live
curl -f http://localhost:8000/health/ready

# Test prediction
curl -X POST http://localhost:8000/predict/enrollment \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key" \
  -d '{"course_category":"Programming","course_level":"Beginner","course_price":99,"course_duration":20,"teacher_experience":5,"teacher_rating":4.0}'
```

---

## 7. CI/CD Integration

### Existing GitHub Actions (`.github/workflows/ci.yml`)

The `docker-build` job already:
- ✅ Builds Docker image (target: runtime)
- ✅ Verifies import (`python -c "import edup.api.main"`)
- ✅ Starts container and tests `/health/live`

**No changes needed for CI.** It validates the Docker image builds and starts.

### Render Auto-Deploy

Enable "Auto-Deploy" in Render settings to deploy on push to `main`.

---

## 8. Security Checklist for Render

- [ ] `AUTH_ENABLED=true`
- [ ] `API_KEYS` set as **Secret** (not plain env var)
- [ ] `RATE_LIMIT_ENABLED=true`
- [ ] `TRUSTED_HOSTS_ENABLED=true` with explicit hostname
- [ ] `CORS_ORIGINS` set to dashboard URL only (not `*`)
- [ ] `LOG_FORMAT=json` for production parsing
- [ ] Non-root user in Dockerfile (`USER edupro`) ✅
- [ ] No secrets in Docker image ✅
- [ ] `.dockerignore` excludes `.env`, `data/`, `models/`, `.github/` ✅

---

## 9. Render Free Tier Limitations

| Limitation | Impact on Staging |
|------------|-------------------|
| No persistent disks | **Blocker** - models/data not persisted |
| Spins down after 15 min inactivity | Cold starts (10-30s) |
| 512 MB RAM | May be tight with Prophet/XGBoost |
| No custom domain (free) | Use `*.onrender.com` |
| Shared CPU | Variable performance |

**Staging requires:** Paid Starter plan ($7/mo) + Persistent Disk add-on ($3/mo for 3 GB).

---

## 10. Deployment Steps (R4.8-B)

1. **Fix Dockerfile port binding** (create entrypoint script)
2. **Push updated Dockerfile** to main
3. **Create Render Web Service** from GitHub repo
4. **Add persistent disks** (`/app/data`, `/app/models`)
5. **Configure environment variables** (including secrets)
6. **Deploy** and verify `/health/live` passes
7. **Populate model artifacts** via retraining workflow or manual sync
8. **Verify `/health/ready`** returns ready
9. **Test prediction endpoint** with API key
10. **Note service URL** for Streamlit `API_BASE_URL` secret

---

## 11. Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Container crashes on start | Port binding to 8000 not $PORT | Fix entrypoint script |
| `/health/ready` returns 503 | Model not loaded | Check logs; populate models |
| CORS errors from dashboard | `CORS_ORIGINS` mismatch | Set to exact dashboard URL |
| 401 Unauthorized | Missing/invalid API key | Check `API_KEYS` secret; header name |
| 403 Forbidden | Trusted hosts mismatch | Set `TRUSTED_HOSTS` to Render hostname |
| 503 on prediction | Model not available | Check model loading logs |
| OOM kills | Memory limit exceeded | Upgrade plan; optimize model loading |

---

*End of Render API Setup Guide*