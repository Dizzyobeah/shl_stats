FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 8501
# Config comes from DATABASE_URL. Streamlit's health endpoint: /_stcore/health
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')"
CMD ["sh", "-c", "python fetch_seasons.py; exec streamlit run app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true"]
