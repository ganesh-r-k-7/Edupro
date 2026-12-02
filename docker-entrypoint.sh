#!/bin/bash
# Docker entrypoint script for EduPro API
# Handles Render's dynamic PORT assignment

set -e

# Use PORT from Render environment, default to 8000 for local development
PORT=${PORT:-8000}

echo "Starting EduPro API on port $PORT"
echo "Environment: ${ENVIRONMENT:-development}"

# Optional: Run any startup checks here
# python -m edup.api.pre_start_checks 2>/dev/null || true

# Execute uvicorn with the dynamic port
exec uvicorn edup.api.main:app --host 0.0.0.0 --port "$PORT"