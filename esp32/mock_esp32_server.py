"""FAUX ESP32 pour tester le client Python sans matériel.

Il ré-implémente le CONTRAT HTTP du firmware (status / mode / signal, interlock, TTL watchdog).
Il ne teste PAS le firmware réel : seulement le client Python. Les tests sur la vraie carte
sont décrits dans docs/tests_esp32.md.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VALID = {"red", "amber", "green"}


class MockEsp32:
    def __init__(self, port: int = 0):
        self.mode, self.road1, self.road2 = "fixed", "red", "red"
        self.ttl_ms, self.last_cmd = 3000, 0.0
        self.error = ""
        self.log: list[tuple[float, str, str]] = []
        self.lock = threading.Lock()
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def _send(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path == "/api/v1/status":
                    self._send(200, outer.status())
                else:
                    self._send(404, {"error": "Not found"})

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    return self._send(400, {"error": "JSON invalide"})
                with outer.lock:
                    if self.path == "/api/v1/mode":
                        if body.get("mode") not in ("fixed", "adaptive", "all_red", "night", "remote"):
                            return self._send(400, {"error": "Invalid mode"})
                        outer.mode = body["mode"]
                        outer.road1 = outer.road2 = "red"
                        outer.last_cmd = 0.0
                        return self._send(200, {"ok": True, "mode": outer.mode})
                    if self.path == "/api/v1/signal":
                        if outer.mode != "remote":
                            return self._send(409, {"error": "mode remote requis"})
                        r1, r2 = body.get("road1"), body.get("road2")
                        ttl = body.get("ttl_ms", 3000)
                        if r1 not in VALID or r2 not in VALID or not isinstance(ttl, int) or not 500 <= ttl <= 10000:
                            return self._send(400, {"error": "road1/road2 in red|amber|green, ttl_ms 500..10000"})
                        outer._expire()
                        # interlock : un vert exige que l'autre route soit actuellement rouge
                        if (r1 == "green" and outer.road2 != "red") or (r2 == "green" and outer.road1 != "red") \
                                or (r1 == "green" and r2 == "green"):
                            outer.road1 = outer.road2 = "red"
                            outer.error = "Interlock: conflit refusé, tout-rouge"
                            return self._send(409, {"error": outer.error})
                        outer.road1, outer.road2, outer.ttl_ms, outer.last_cmd = r1, r2, ttl, time.time()
                        outer.log.append((time.time(), r1, r2))
                        return self._send(200, {"ok": True, "road1": r1, "road2": r2})
                self._send(404, {"error": "Not found"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def _expire(self):
        if self.mode == "remote" and (self.last_cmd == 0.0 or (time.time() - self.last_cmd) * 1000 > self.ttl_ms):
            if (self.road1, self.road2) != ("red", "red"):
                self.error = "TTL expiré -> tout-rouge"
            self.road1 = self.road2 = "red"

    def status(self):
        with self.lock:
            self._expire()
            return {"api_version": 1, "mode": self.mode, "phase": "remote" if self.mode == "remote" else "x",
                    "road1": self.road1, "road2": self.road2, "error": self.error,
                    "remote_ttl_ms": self.ttl_ms}

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


if __name__ == "__main__":
    m = MockEsp32(8081).start()
    print("Faux ESP32 sur", m.url, "(Ctrl+C pour arrêter)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        m.stop()
