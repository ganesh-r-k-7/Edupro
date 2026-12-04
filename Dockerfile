# Dockerfile — Multi-stage build for EduPro API

# ─── Build Stage ────────────────────────────────────────────────────────────────
FROM python:3.12-slim AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy dependency files
COPY pyproject.toml requirements.lock* ./

# Install dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.lock

# Copy source code
COPY src/ ./src/

# Install package in development mode
RUN pip install --no-cache-dir -e .


# ─── Runtime Stage ──────────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r edupro && useradd -r -g edupro -d /app -s /sbin/nologin edupro

# Set working directory
WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY --from=builder /app/src ./src
COPY --from=builder /app/models ./models

# Copy entrypoint script
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

# Create directories for persistent storage with correct permissions
RUN mkdir -p /app/persistent/data /app/persistent/models/registry && \
    chown -R edupro:edupro /app/persistent

# Switch to non-root user
USER edupro

# Environment variables (can be overridden at runtime)
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ENVIRONMENT=production \
    API_HOST=0.0.0.0 \
    API_PORT=8000 \
    DATA_DIR=/app/persistent/data \
    MODELS_DIR=/app/persistent/models \
    REGISTRY_DIR=/app/persistent/models/registry \
    LOG_FORMAT=json \
    LOG_LEVEL=INFO

# Expose port (Render overrides with PORT env var)
EXPOSE 8000

# Health check (uses dynamic PORT from environment, defaults to 8000)
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health/live || exit 1

# Run the API server via entrypoint (handles Render's dynamic PORT)
ENTRYPOINT ["docker-entrypoint.sh"]