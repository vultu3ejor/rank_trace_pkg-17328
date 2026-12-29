# Pre-cached standard base image, pinned by digest. No pip or apt step
# below, so build and run need zero external downloads.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 appuser
WORKDIR /app
COPY environment/app/ /app/
USER appuser
CMD ["python3", "service.py", "--input", "data/seed_events.json", "--output", "/tmp/report.json"]
