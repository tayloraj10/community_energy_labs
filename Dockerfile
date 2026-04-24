FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY config.json .

# Data directory for SQLite — override with a volume in production
RUN mkdir -p /app/data

ENV DATABASE_URL=sqlite:////app/data/forecasts.db \
    POLL_INTERVAL_MINUTES=60

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
