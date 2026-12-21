# Minimal production Dockerfile for the Nexus Cycle AI / BuildCycle API.
# Build: docker build -t nexus-cycle-ai-backend .
# Run:   docker run -p 8000:8000 -e BACKEND_SHARED_SECRET=... -e BUILDCYCLE_DB_PATH=/data/buildcycle_app.db nexus-cycle-ai-backend
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# Install runtime dependencies first (better layer caching).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application source. Both src/ and backend/ are required at runtime:
# src/buildcycle/api/main.py inserts the backend/ directory onto sys.path.
COPY src ./src
COPY backend ./backend

EXPOSE 8000

# The Render/Procfile start command is equivalent. Override PORT via -e PORT=...
CMD uvicorn src.buildcycle.api.main:app --host 0.0.0.0 --port $PORT
