#!/usr/bin/env python3
"""Resilient Redis queue worker using raw RESP protocol (stdlib only)."""

import os
import signal
import socket
import sys
import time

REDIS_HOST = os.getenv("REDIS_HOST", "demo-app-redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
QUEUE_NAME = os.getenv("QUEUE_NAME", "jobs")
WORK_MS = int(os.getenv("WORK_MS", "100"))

_running = True


def _handle_stop(signum, _frame):
    global _running
    print(f"[worker] received signal {signum}, shutting down cleanly...", flush=True)
    _running = False


def _encode_resp(*parts):
    chunks = [f"*{len(parts)}\r\n".encode("utf-8")]
    for part in parts:
        raw = part.encode("utf-8") if isinstance(part, str) else part
        chunks.append(f"${len(raw)}\r\n".encode("utf-8"))
        chunks.append(raw)
        chunks.append(b"\r\n")
    return b"".join(chunks)


def _read_line(reader):
    line = reader.readline()
    if not line:
        raise ConnectionError("Redis closed connection")
    return line.rstrip(b"\r\n")


def _read_resp(reader):
    header = _read_line(reader)
    prefix = header[:1]
    body = header[1:]
    if prefix == b"*":
        count = int(body)
        if count < 0:
            return None
        return [_read_resp(reader) for _ in range(count)]
    if prefix == b"$":
        length = int(body)
        if length < 0:
            return None
        data = reader.read(length)
        if len(data) != length:
            raise ConnectionError("Incomplete bulk string from Redis")
        reader.read(2)  # trailing CRLF
        return data.decode("utf-8", errors="replace")
    return body.decode("utf-8", errors="replace")


def main():
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    processed = 0
    print(
        f"[worker] started (redis={REDIS_HOST}:{REDIS_PORT}, queue={QUEUE_NAME}, work_ms={WORK_MS})",
        flush=True,
    )

    while _running:
        sock = None
        try:
            sock = socket.create_connection((REDIS_HOST, REDIS_PORT), timeout=10.0)
            reader = sock.makefile("rb")
            while _running:
                sock.sendall(_encode_resp("BLPOP", QUEUE_NAME, "5"))
                reply = _read_resp(reader)
                if reply is None:
                    continue
                if isinstance(reply, list) and len(reply) == 2:
                    job_payload = reply[1]
                    if WORK_MS > 0:
                        time.sleep(WORK_MS / 1000.0)
                    processed += 1
                    print(f"[worker] Processed job #{processed}: {job_payload}", flush=True)
        except (OSError, ValueError) as exc:
            if _running:
                print(f"[worker] redis connection error ({exc}), retrying in 2s...", flush=True)
                time.sleep(2)
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    print(f"[worker] exited cleanly after processing {processed} job(s).", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
