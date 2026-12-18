#!/usr/bin/env python3
"""Stateless high-throughput ingestion API backed by a Redis job queue.

Exposes:
  - GET  /healthz : liveness/readiness check
  - POST /ingest  : enqueues job payload into Redis list `jobs` (RESP protocol)
  - GET  /metrics : Prometheus exposition metrics
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import signal
import socket
import threading

REDIS_HOST = os.getenv("REDIS_HOST", "demo-app-redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
QUEUE_NAME = os.getenv("QUEUE_NAME", "jobs")
PORT = int(os.getenv("PORT", "8080"))

_metrics_lock = threading.Lock()
HTTP_REQUESTS_TOTAL = 0
INGEST_JOBS_TOTAL = 0


def _encode_resp(*parts):
    """Encode a command tuple into Redis RESP array format."""
    chunks = [f"*{len(parts)}\r\n".encode("utf-8")]
    for part in parts:
        raw = part.encode("utf-8") if isinstance(part, str) else part
        chunks.append(f"${len(raw)}\r\n".encode("utf-8"))
        chunks.append(raw)
        chunks.append(b"\r\n")
    return b"".join(chunks)


def _redis_cmd(*parts, timeout=2.0):
    """Send a single Redis command via raw RESP socket and return the integer reply."""
    with socket.create_connection((REDIS_HOST, REDIS_PORT), timeout=timeout) as sock:
        sock.sendall(_encode_resp(*parts))
        data = b""
        while b"\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk:
                raise ConnectionError("Redis closed connection unexpectedly")
            data += chunk
    line = data.split(b"\r\n", 1)[0].decode("utf-8", errors="replace")
    if line.startswith(":"):
        return int(line[1:])
    raise RuntimeError(f"Unexpected Redis response: {line}")


def _redis_rpush(payload):
    return _redis_cmd("RPUSH", QUEUE_NAME, payload)


def _redis_llen():
    return _redis_cmd("LLEN", QUEUE_NAME)


def _inc_requests():
    global HTTP_REQUESTS_TOTAL
    with _metrics_lock:
        HTTP_REQUESTS_TOTAL += 1


def _inc_ingested():
    global INGEST_JOBS_TOTAL
    with _metrics_lock:
        INGEST_JOBS_TOTAL += 1


class IngestionHandler(BaseHTTPRequestHandler):
    """HTTP handler for /healthz, /ingest, and /metrics."""

    def _send_json(self, status_code, body):
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        _inc_requests()
        if self.path == "/healthz":
            self._send_json(200, {"status": "ok"})
            return

        if self.path == "/metrics":
            try:
                queue_depth = _redis_llen()
            except OSError:
                queue_depth = -1
            with _metrics_lock:
                req_total = HTTP_REQUESTS_TOTAL
                jobs_total = INGEST_JOBS_TOTAL
            lines = [
                "# HELP demo_app_http_requests_total Total HTTP requests handled.",
                "# TYPE demo_app_http_requests_total counter",
                f"demo_app_http_requests_total {req_total}",
                "# HELP demo_app_ingest_jobs_total Total jobs enqueued to Redis.",
                "# TYPE demo_app_ingest_jobs_total counter",
                f"demo_app_ingest_jobs_total {jobs_total}",
                "# HELP demo_app_redis_queue_depth Current depth of Redis jobs queue.",
                "# TYPE demo_app_redis_queue_depth gauge",
                f"demo_app_redis_queue_depth {queue_depth}",
                "",
            ]
            payload = "\n".join(lines).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        _inc_requests()
        if self.path != "/ingest":
            self._send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(length).decode("utf-8", errors="replace").strip() if length > 0 else ""
        job_payload = raw_body if raw_body else json.dumps({"event": "ping"})

        try:
            depth = _redis_rpush(job_payload)
        except (OSError, RuntimeError) as exc:
            self._send_json(503, {"error": f"queue unavailable: {exc}"})
            return

        _inc_ingested()
        self._send_json(202, {"queued": True, "queue_depth": depth})

    def log_message(self, fmt, *args):
        print(f"[api] {self.address_string()} - {fmt % args}", flush=True)


def _install_signal_handlers(server, drain_seconds=1.0):
    """Gracefully drain connections after Endpoint removal before shutting down."""
    shutdown_started = threading.Event()

    def _handle_signal(signum, _frame):
        if shutdown_started.is_set():
            return
        shutdown_started.set()
        sig_name = signal.Signals(signum).name
        print(f"[api] received {sig_name}, draining for {drain_seconds:.1f}s before shutdown", flush=True)

        def _drain_and_stop():
            threading.Event().wait(drain_seconds)
            server.shutdown()

        threading.Thread(target=_drain_and_stop, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)


def main():
    drain_seconds = float(os.getenv("SHUTDOWN_DRAIN_SECONDS", "1.0"))
    server = ThreadingHTTPServer(("0.0.0.0", PORT), IngestionHandler)
    _install_signal_handlers(server, drain_seconds=drain_seconds)
    print(f"[api] listening on :{PORT} (redis={REDIS_HOST}:{REDIS_PORT}, queue={QUEUE_NAME})", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        print("[api] server stopped cleanly", flush=True)


if __name__ == "__main__":
    main()
