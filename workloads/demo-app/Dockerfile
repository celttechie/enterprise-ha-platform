FROM python:3.12-alpine

RUN adduser -D -u 10001 -H appuser

WORKDIR /app
COPY src/api.py src/worker.py /app/

USER 10001
EXPOSE 8080

CMD ["python3", "/app/api.py"]
