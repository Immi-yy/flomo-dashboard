FROM python:3.12-slim

WORKDIR /app
COPY . .

ENV FLOMO_DATA_DIR=/data \
    PYTHONUNBUFFERED=1

VOLUME ["/data"]
EXPOSE 8770

CMD ["python3", "app.py", "serve", "--host", "0.0.0.0", "--port", "8770"]
