"""Serve ModelCamp and its local training and inference endpoints."""
import base64
import html
import io
import json
from engine import local_chat, model_catalog, training
import mimetypes
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "web"
PORT = 8765
ORIGINS = {f"{host}:{PORT}" for host in ("127.0.0.1", "localhost")}
FILES = {"practice": "qwen-practice.jsonl", "apps": "examples.jsonl",
         "fixes": "securecodepairs/remediation.jsonl"}
SOURCES = {"lab": "qwen_lab.py", "config": "configs/qwen-abliteration.toml", "guide": "docs/QWEN-LAB.md",
           "deepseek": "r1.py", "log": "datasets/metrics/security-lora-training.log"}
BUSY = training.GPU
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ollama(endpoint, body=None, timeout=2):
    req = urllib.request.Request("http://127.0.0.1:11434/api/" + endpoint,
        data=json.dumps(body).encode() if body else None, headers={"Content-Type": "application/json"})
    with LOCAL.open(req, timeout=timeout) as reply:
        return json.load(reply)


def chat(obj, compare=False):
    from PIL import Image
    choice = next((m for m in local_chat.models() if m["id"] == obj.get("model", "ollama")), None)
    if not choice:
        raise ValueError("This model is unavailable. Reload the Playground and choose a saved adapter.")
    question = obj.get("prompt")
    if not isinstance(question, str) or not 0 < len(question.strip()) <= 4000:
        raise ValueError("Enter a question up to 4,000 characters.")
    history = obj.get("history", [])
    if not isinstance(history, list) or len(history) > 16 or len(history) % 2:
        raise ValueError("Send up to eight previous exchanges.")
    messages = []
    for i, turn in enumerate(history):
        role = "assistant" if i % 2 else "user"
        if (not isinstance(turn, dict) or turn.get("role") != role
                or not isinstance(turn.get("content"), str) or not 0 < len(turn["content"]) <= 16000):
            raise ValueError("Invalid chat history. Start a new chat.")
        messages.append({"role": role, "content": turn["content"]})
    messages.append({"role": "user", "content": question.strip()})
    temperature = float(obj.get("temperature", 0.6))
    reasoning = obj.get("reasoning", False)
    if type(reasoning) is not bool:
        raise ValueError("Invalid reasoning setting.")
    if compare and (history or reasoning or choice["id"] == "ollama"):
        raise ValueError("Compare a saved adapter with a single direct question.")
    if not 0 <= temperature <= 1.5:
        raise ValueError("Choose a temperature between 0 and 1.5.")
    image = None
    if obj.get("image"):
        if not choice["vision"]:
            raise ValueError("This model only supports text.")
        try:
            image = base64.b64decode(obj["image"], validate=True)
            with Image.open(io.BytesIO(image), formats=("PNG", "JPEG")) as picture:
                if len(image) > 4194304 or picture.width * picture.height > 16_000_000:
                    raise ValueError()
                picture.verify()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise ValueError("Use a PNG or JPEG up to 4 MB and 16 megapixels.") from None
    if choice["id"] != "ollama":
        result = local_chat.answer(choice, messages, image, temperature, reasoning, compare)
        if reasoning and not result["answer"]:
            raise RuntimeError("Reasoning ended without a final answer. Shorten the question or turn reasoning off.")
        return result
    local_chat.unload()
    if image:
        messages[-1]["images"] = [obj["image"]]
    opts = dict(temperature=temperature, num_ctx=4096, num_predict=1024 if reasoning else 512)
    result = ollama("chat", dict(model="my-ai:latest", messages=messages, options=opts,
                                 think=reasoning, stream=False, keep_alive=0), 180)
    return dict(answer=result["message"]["content"], tokens=result.get("eval_count"), reasoning=reasoning, temperature=opts["temperature"],
                truncated=result.get("done_reason") == "length")


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, content="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") not in ORIGINS:
            return self.reply({}, code=403)
        path = urlsplit(self.path).path
        key = path.split("/")[-1]
        if path in ("/", "/index.html"):
            page = (SITE / "index.html").read_text(encoding="utf-8")
            page = page.replace("{{PROJECT_ROOT}}", html.escape(str(ROOT), quote=True))
            return self.reply(page.encode("utf-8"), "text/html; charset=utf-8")
        if path == "/api/training":
            return self.reply(training.status())
        if path == "/api/training/catalog":
            return self.reply(model_catalog.catalog())
        if path == "/api/chat/models":
            return self.reply(local_chat.models())
        if path == "/api/status":
            try:
                available = {m["name"] for m in ollama("tags")["models"]}
                return self.reply({"ready": "my-ai:latest" in available})
            except (OSError, ValueError, KeyError):
                return self.reply({"ready": False})
        if path == "/api/data/" + key and key in FILES:
            lines = (ROOT / "datasets" / FILES[key]).read_text(encoding="utf-8-sig").splitlines()
            return self.reply([json.loads(line) for line in lines if line.strip()])
        if path == "/api/metrics":
            validation = json.loads((ROOT / "datasets/metrics/security-lora-validation.json").read_text())
            log = (ROOT / SOURCES["log"]).read_text(encoding="utf-16")
            history = re.findall(r"(\d+)/\d+ mean loss ([\d.]+)", log)
            return self.reply(dict(validation=validation, history=[[int(n),float(loss)] for n,loss in history]))
        if path == "/source/" + key and key in SOURCES:
            text = (ROOT / SOURCES[key]).read_text(encoding="utf-16" if key == "log" else "utf-8")
            return self.reply(text.encode(), "text/plain; charset=utf-8")
        f = SITE / ("index.html" if path == "/" else path.lstrip("/"))
        if not f.resolve().is_relative_to(SITE) or not f.is_file():
            return self.reply({"error": "Missing file"}, code=404)
        mime = {".js": "text/javascript", ".woff2": "font/woff2"}.get(f.suffix) or mimetypes.guess_type(f.name)[0]
        self.reply(f.read_bytes(), mime or "application/octet-stream")

    def do_POST(self):
        host = self.headers.get("Host")
        if (host not in ORIGINS or self.headers.get("Origin") != "http://" + host
                or self.path not in {"/api/chat", "/api/compare", "/api/training/start", "/api/training/stop"}
                or self.headers.get_content_type() != "application/json"):
            return self.reply({}, code=403)
        if self.path.startswith("/api/training/"):
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 32 * 1024 * 1024:
                    return self.reply({"error": "The training request must fit within 32 MB."}, code=413)
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError("Invalid training request.")
                if self.path.endswith("/start"):
                    return self.reply({"id": training.start(body, before_launch=local_chat.unload)}, code=202)
                training.stop(body.get("id"))
                return self.reply({"stopping": True}, code=202)
            except ValueError as exc:
                return self.reply({"error": str(exc)}, code=400)
            except RuntimeError as exc:
                return self.reply({"error": str(exc)}, code=409)
            except OSError as exc:
                return self.reply({"error": f"Local training error: {exc}"}, code=500)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size < 6000000:
                return self.reply({"error": "Chat request too large or empty."}, code=413)
            obj = json.loads(self.rfile.read(size))
            if not isinstance(obj, dict):
                raise ValueError("Invalid chat request.")
            if not BUSY.acquire(blocking=False):
                return self.reply({"error": "A training run or response is active. Try again when it finishes."}, code=409)
            try:
                result = chat(obj, compare=self.path == "/api/compare")
            finally:
                BUSY.release()
        except ValueError as exc:
            return self.reply({"error": str(exc)}, code=400)
        except (AttributeError, TypeError, KeyError, OverflowError):
            return self.reply({"error": "Check the chat request and try again."}, code=400)
        except RuntimeError as exc:
            return self.reply({"error": str(exc)}, code=503)
        except OSError:
            return self.reply({"error": "Local inference failed. For Ollama, check that my-ai:latest is available."}, code=503)
        self.reply(result)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"ModelCamp is running at http://localhost:{PORT}", flush=True)
    server.serve_forever()
