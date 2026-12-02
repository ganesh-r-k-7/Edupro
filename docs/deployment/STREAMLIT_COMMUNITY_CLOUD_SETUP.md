# Streamlit Community Cloud Setup Guide

**Date:** 2026-12-02  
**Phase:** R4.8-A Preparation  
**Repository:** `ganesh-r-k-7/Edupro` (Private)

---

## 1. Prerequisites

- Streamlit Community Cloud account (https://share.streamlit.io)
- GitHub account with access to `ganesh-r-k-7/Edupro` repository
- Repository must be accessible to Streamlit Community Cloud (see Section 3)

---

## 2. Repository Access Configuration

### Private Repository Access

Streamlit Community Cloud can deploy from private GitHub repositories, but requires explicit authorization:

1. **Install Streamlit GitHub App** on the repository/organization:
   - Go to https://github.com/apps/streamlit
   - Click "Configure" → Select `ganesh-r-k-7` account/organization
   - Grant access to `Edupro` repository (or all repositories)

2. **Alternative: Deploy from fork** (if organization policy restricts app installs):
   - Fork to personal account
   - Deploy from fork
   - Keep fork synchronized with upstream

> **Note:** The repository contains model artifacts in `models/registry/` (~200 MB). These are tracked in Git history. For Community Cloud, consider:
> - Using Git LFS for large artifacts
> - Or excluding `models/` from deployment (dashboard delegates to API)

---

## 3. App Configuration

### Entrypoint
- **Main file path:** `app/app.py`
- **Python version:** 3.12 (automatically detected from `pyproject.toml`)

### Dependencies

Streamlit Community Cloud installs dependencies from:
1. `requirements.txt` (preferred)
2. `pyproject.toml` (via `pip install -e .`)

**Current state:** Repository has `requirements.lock` (pinned versions) and `pyproject.toml`.

**Required action:** Create a `requirements.txt` compatible with Community Cloud:

```bash
# From repository root
cp requirements.lock requirements.txt
```

Or generate from `pyproject.toml`:
```bash
pip install -e . && pip freeze > requirements.txt
```

**Dependencies included (19 packages):**
```
fastapi==0.116.0
httpx==0.28.1
joblib==1.6.0
matplotlib==3.11.2
nbformat==5.11.1
numpy==2.5.4
openpyxl==3.1.5
pandas==2.3.3
plotly==7.1.0
prophet==1.5.0
pydantic==2.14.4
pytest==9.1.1
scikit-learn==1.9.1
seaborn==0.13.2
shap==0.54.1
statsmodels==0.15.0
streamlit==1.65.0
uvicorn==0.32.0
xgboost==3.4.1
```

> **Compatibility Note:** All dependencies are pure Python or have manylinux wheels. No system dependencies required beyond what Community Cloud provides. `prophet` may require `cmdstan` but wheels are available.

### Environment Variables (Streamlit Secrets)

Configure in Streamlit Community Cloud dashboard → App → Settings → Secrets:

```toml
# .streamlit/secrets.toml (local equivalent)
API_BASE_URL = "https://edupro-api.onrender.com"
ENVIRONMENT = "staging"
```

> **Do NOT add:** API keys, database credentials, or model artifacts to secrets.

---

## 4. Dashboard Compatibility Audit

### Entrypoint Verification ✅
- **File:** `app/app.py`
- **Pattern:** Standard `streamlit run app/app.py`
- **Page config:** `st.set_page_config()` called at top level ✅

### Python 3.12 Compatibility ✅
- All dependencies support Python 3.12
- `pyproject.toml` specifies `requires-python = ">=3.12"`

### Imports from `src/edup` ✅
- `app/utils.py` adds project root to `sys.path`:
  ```python
  BASE_DIR = os.path.dirname(os.path.abspath(__file__))
  ROOT_DIR = os.path.dirname(BASE_DIR)
  if ROOT_DIR not in sys.path:
      sys.path.insert(0, ROOT_DIR)
  ```
- Imports: `from edup.config import ...`, `from edup.data import ...`, etc.
- Works because repository root is in Python path

### Relative File Paths ⚠️
**Current assumptions in `app/utils.py`:**
```python
_DATA_CSV = os.path.join(BASE_DIR, '..', 'data', 'processed_data.csv')
_DATA_PARQUET = os.path.join(BASE_DIR, '..', 'data', 'processed_data.parquet')
DATA_PATH = _DATA_PARQUET if os.path.exists(_DATA_PARQUET) else _DATA_CSV
MODELS_DIR = os.path.join(BASE_DIR, '..', 'models')
```

**Issue:** Community Cloud has ephemeral filesystem. `data/` and `models/` directories from repo are NOT available at runtime.

**Resolution:** Dashboard MUST delegate all data/model operations to API.
- ✅ Current code already handles missing data gracefully (`DataUnavailableError` → `st.stop()`)
- ✅ Forecast loading fails gracefully with info message
- ⚠️ Dashboard will show "Processed data is unavailable" on Community Cloud unless data is provided

**Recommendation:** Accept that dashboard on Community Cloud is read-only visualization; predictions go to API.

### Model & Processed Data Availability ⚠️
| Artifact | Local Path | Community Cloud | Resolution |
|----------|------------|-----------------|------------|
| `processed_data.parquet` | `data/` | ❌ Not available | Dashboard shows error; API serves data |
| `forecast_results.pkl` | `models/` | ❌ Not available | Dashboard shows info message |
| Enrollment models | `models/` + `models/registry/` | ❌ Not available | API serves predictions |

### Streamlit Secrets Compatibility ✅
- `st.secrets` API used for configuration
- No secrets in source code
- `API_BASE_URL` read via `st.secrets.get("API_BASE_URL", "default")` pattern needed

**Current code:** Does not yet read `API_BASE_URL` from secrets. **Action required:** Update `app/utils.py` to support API base URL configuration.

### API Base URL Configuration ⚠️
**Current state:** No API integration in dashboard (dashboard is standalone with cached computations).

**Required for staging:** Dashboard must call Render API for predictions.
- Add `API_BASE_URL` secret
- Create API client in `app/utils.py`
- Update prediction page to call `/predict/enrollment` endpoint

### All Five Dashboard Pages ✅
1. **Executive Dashboard** - KPIs, trends, top courses
2. **Course Demand Prediction** - Reference estimate + price scenarios
3. **Revenue Forecasting** - Historical + cached Prophet forecast
4. **Feature Importance Explorer** - Model validity + data drivers
5. **Category Analytics** - Deep-dive by category

All pages render without errors locally.

### Community Cloud Incompatibilities ❌

| Issue | Impact | Mitigation |
|-------|--------|------------|
| Ephemeral filesystem | No persistent `data/` or `models/` | Delegate to API; accept read-only mode |
| No background processes | Cannot run retraining | Retraining via GitHub Actions (separate) |
| Memory limit (1 GB free) | Large data loading may OOM | Parquet format + API delegation helps |
| App sleeping | Cold starts after inactivity | Acceptable for staging |
| `prophet` compilation | May need build tools | Wheel available; test required |

---

## 5. Deployment Steps (R4.8-B)

1. **Prepare repository:**
   ```bash
   cp requirements.lock requirements.txt
   git add requirements.txt
   git commit -m "chore: add requirements.txt for Streamlit Community Cloud"
   git push origin main
   ```

2. **Create Streamlit app:**
   - Go to https://share.streamlit.io
   - "New app" → Select `ganesh-r-k-7/Edupro`
   - Branch: `main`
   - Main file path: `app/app.py`
   - Advanced settings → Python version: 3.12

3. **Configure secrets:**
   - App → Settings → Secrets
   - Add `API_BASE_URL` (after Render deployment)
   - Add `ENVIRONMENT = "staging"`

4. **Deploy and verify:**
   - Wait for build (3-5 minutes)
   - Check logs for import errors
   - Verify all 5 pages load

5. **Update API base URL** once Render service is live.

---

## 6. Local Testing for Community Cloud

```bash
# Simulate Community Cloud environment
cd /home/ganesh/projects/EDUPRO
cp requirements.lock requirements.txt
pip install -r requirements.txt

# Test import
python -c "import app.app; print('Import OK')"

# Test with streamlit (headless)
streamlit run app/app.py --server.headless=true --server.port=8501 &
sleep 10
curl -f http://localhost:8501/_stcore/health
kill %1
```

---

## 7. Known Limitations for Staging

1. **No local data/model access** - Dashboard shows "Processed data unavailable" until API integration complete
2. **No authentication on dashboard** - Public read-only access
3. **Free tier sleeping** - App spins down after ~7 days inactivity
4. **Prophet forecast not available** - Requires `models/forecast_results.pkl` locally

---

*End of Streamlit Community Cloud Setup Guide*