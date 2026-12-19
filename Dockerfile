FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .
COPY data ./data
RUN useradd --create-home app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')"
# Migrate, ingest (idempotent; needs Ollama), then serve. A missing Ollama must not stop the UI.
CMD ["sh", "-c", "pgswarm migrate && (pgswarm ingest || echo 'ingest failed: is Ollama reachable?'); exec pgswarm serve --host 0.0.0.0"]
