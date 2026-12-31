"""Serve ModelCamp's public pages and chat through an outbound Cloudflare Quick Tunnel."""
import http.client
import json
import mimetypes
import os
import re
import subprocess
import threading
import time
from collections import deque
from http.server import ThreadingHTTPServer
from pathlib import Path

from modelcamp import Handler, PORT, SITE

STATE = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share")) / "ModelCamp"
TUNNEL = STATE / "cloudflared-2026.12.2.exe"
STATIC = {"/app.js", "/course.js", "/chat.js", "/style.css", "/chat.css", "/train.css",
          "/assets/logo.png", "/assets/alpine.png", "/assets/dm-sans.woff2", "/assets/space.woff2",
          "/assets/OFL.txt", "/assets/OFL-space.txt", *(f"/assets/{n}.png" for n in range(1, 7))}
requests = deque()
request_lock = threading.Lock()
chat_slot = threading.BoundedSemaphore(1)


class PublicHandler(Handler):
    # Only the fixed endpoints below can reach the private ModelCamp process.
    server_version = "ModelCamp"
    sys_version = ""
    timeout = 30

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("X-Robots-Tag", "noindex, nofollow, noarchive")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def allowed(self):
        return self.server.host and self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.allowed():
            return self.reply({}, code=403)
        path = self.path.partition("?")[0]
        if path in ("/", "/index.html"):
            page = (SITE / "index.html").read_text(encoding="utf-8")
            page = page.replace('{{PROJECT_ROOT}}', '').replace('<html lang="en">', '<html lang="en" data-public>')
            page = page.replace('<script defer src="/train.js"></script>', '')
            return self.reply(page.encode(), "text/html; charset=utf-8")
        if path in STATIC:
            f = SITE / path[1:]
            mime = {".js": "text/javascript", ".woff2": "font/woff2"}.get(f.suffix)
            return self.reply(f.read_bytes(), mime or mimetypes.guess_type(f.name)[0])
        if path in ("/api/chat/models", "/api/status", "/api/metrics"):
            return self.forward(path)
        return self.reply({"error": "Unavailable on the public site."}, code=404)

    def do_POST(self):
        if (not self.allowed() or self.path not in ("/api/chat", "/api/chat/stream")
                or self.headers.get("Origin") != "https://" + self.server.host
                or self.headers.get_content_type() != "application/json"):
            return self.reply({"error": "Unavailable on the public site."}, code=403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size < 6_000_000 or "Transfer-Encoding" in self.headers:
            return self.reply({"error": "Check the message and image size."}, code=413)
        with request_lock:
            now = time.monotonic()
            while requests and requests[0] < now - 60:
                requests.popleft()
            limited = len(requests) >= 12
            if not limited:
                requests.append(now)
        if limited:
            return self.reply({"error": "Public chat is busy. Retry in one minute."}, code=429)
        if not chat_slot.acquire(blocking=False):
            return self.reply({"error": "Another reply is in progress. Try again shortly."}, code=409)
        try:
            body = self.rfile.read(size)
            if len(body) != size:
                return self.reply({"error": "Incomplete message."}, code=400)
            if self.path == "/api/chat/stream":
                self.forward_stream(self.path, body)
            else:
                self.forward("/api/chat", body)
        finally:
            chat_slot.release()

    def forward_stream(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=245)
        started_sse = False
        try:
            conn.request("POST", path, body, {
                "Origin": f"http://127.0.0.1:{PORT}", "Content-Type": "application/json"})
            response = conn.getresponse()
            ctype = response.getheader("Content-Type") or ""
            if response.status != 200 or "text/event-stream" not in ctype:
                raw = response.read()
                try:
                    data = json.loads(raw)
                except ValueError:
                    data = {"error": "The model is unavailable. Please try again later."}
                if response.status >= 500:
                    return self.reply({"error": "The model is unavailable. Please try again later."}, code=503)
                return self.reply(data, code=response.status)
            started_sse = True
            self._begin_sse()
            while True:
                line = response.readline()
                if not line:
                    break
                self.wfile.write(line)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except (OSError, http.client.HTTPException):
            if started_sse:
                try:
                    self._send_sse({"error": "The model is unavailable. Please try again later."})
                except OSError:
                    pass
                return
            return self.reply({"error": "The model is unavailable. Please try again later."}, code=503)
        finally:
            conn.close()

    def forward(self, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=245 if body else 6)
        try:
            conn.request("POST" if body else "GET", path, body, {
                "Origin": f"http://127.0.0.1:{PORT}", "Content-Type": "application/json"})
            response = conn.getresponse()
            data = json.load(response)
            status = response.status
        except (OSError, http.client.HTTPException, ValueError):
            status = 503
        finally:
            conn.close()
        if status >= 500:
            return self.reply({"error": "The model is unavailable. Please try again later."}, code=503)
        self.reply(data, code=status)


def main():
    link = STATE / "public-url.txt"
    stop = STATE / "stop"
    link.unlink(missing_ok=True)
    stop.unlink(missing_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), PublicHandler) as server:
        server.host = ""
        address = f"http://127.0.0.1:{server.server_port}"
        with (STATE / "tunnel.log").open("w", encoding="utf-8") as log:
            child = subprocess.Popen([str(TUNNEL), "tunnel", "--no-autoupdate", "--protocol", "http2",
                                      "--url", address], stdout=log, stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                deadline = time.monotonic() + 60
                while child.poll() is None and not stop.exists():
                    if not server.host:
                        output = (STATE / "tunnel.log").read_text(encoding="utf-8", errors="replace")
                        match = re.search(r"https://([a-z0-9-]+\.trycloudflare\.com)\s", output)
                        if match and "Registered tunnel connection" in output:
                            server.host = match[1]
                            threading.Thread(target=server.serve_forever, daemon=True).start()
                            url = "https://" + server.host + "/"
                            link.write_text(url, encoding="ascii")
                            try:
                                import segno
                                segno.make_qr(url).save(str(STATE / "mobile.png"), scale=8)
                            except (ImportError, OSError):
                                pass
                        elif time.monotonic() > deadline:
                            break
                    time.sleep(0.4)
            finally:
                child.terminate()
                child.wait(timeout=10)
                link.unlink(missing_ok=True)
                (STATE / "mobile.png").unlink(missing_ok=True)
                if server.host:
                    server.shutdown()


if __name__ == "__main__":
    main()
