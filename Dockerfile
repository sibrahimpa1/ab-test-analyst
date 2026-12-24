FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "fastapi==0.129.2" "uvicorn==0.39.0" && useradd --system --uid 10001 lift && install -d -o lift /app/var
COPY lift ./lift
COPY web ./web
USER lift
ENV LIFT_SERVICE=1 LIFT_DB=/app/var/service.db PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/ready', timeout=4)"]
CMD ["uvicorn", "lift.api:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "30"]
