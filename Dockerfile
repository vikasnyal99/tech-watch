FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir pip==26.3 && \
    python -m pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY web web
COPY fixtures fixtures
COPY migrations migrations
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
