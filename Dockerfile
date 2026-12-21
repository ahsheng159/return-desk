FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    ANONYMIZED_TELEMETRY=False \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && python -m pip check \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/runtime /app/.chroma \
    && chown appuser:appuser /app/runtime /app/.chroma

COPY *.py parcel.svg style.css ./
COPY data/ ./data/
COPY eval/ ./eval/
COPY docs/evidence/before.json docs/evidence/after.json docs/evidence/agent-A1001.json ./docs/evidence/
COPY .streamlit/config.toml ./.streamlit/config.toml
USER appuser
EXPOSE 8501
HEALTHCHECK --interval=5s --timeout=4s --start-period=20s --retries=12 \
    CMD ["python", "-c", "import urllib.request as r; assert r.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3).status == 200"]
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
