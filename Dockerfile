FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/environment/app
RUN useradd --create-home --uid 10001 appuser
WORKDIR /app
COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY environment/app/ /app/environment/app/
COPY db/init/ /app/db/init/
COPY fixtures/ /app/fixtures/
COPY instruction.md /app/instruction.md
USER appuser
CMD ["python3", "-B", "environment/app/main.py", "--serve"]
