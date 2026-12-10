FROM python:3.13-slim

# Non-root user for the app. Its home directory is created; /app and /opt/venv stay read-only for it.
RUN useradd --create-home --uid 1000 app

# Dependencies go into a virtualenv (no root pip warning), owned by root and not writable by the app.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

WORKDIR /app
COPY . .
# Streamlit's index.html has no manifest link; add the PWA tags while still root (site-packages is read-only for the app user).
RUN python pwa/patch_index.py

USER app
EXPOSE 8501
# Same image for both roles (see docker-compose.yml): the default command serves the web app;
# the importer service overrides it with `python importer.py`.
CMD ["streamlit", "run", "asgi.py", "--server.port", "8501", "--server.address", "0.0.0.0", "--server.headless", "true"]
