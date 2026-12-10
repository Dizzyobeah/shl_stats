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

USER app
EXPOSE 8501
# Config comes from DATABASE_URL. Streamlit's health endpoint: /_stcore/health
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')"
CMD ["sh", "-c", "python fetch_seasons.py; exec streamlit run app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true"]
