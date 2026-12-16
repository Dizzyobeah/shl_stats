FROM python:3.13-slim

# Non-root user. Its home directory is created; /app and /opt/venv stay read-only for it.
RUN useradd --create-home --uid 1000 app

# Dependencies go into a virtualenv (no root pip warning), owned by root and not writable by the app.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

WORKDIR /app
COPY . .

USER app
EXPOSE 8000
# Same image for both Python roles (see docker-compose.yml): the default command serves the read-only JSON API the frontend calls;
# the importer service overrides it with `python importer.py`. The frontend has its own image (web/Dockerfile).
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
