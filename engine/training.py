"""Single local GPU worker for ModelCamp. Browser values never select executables or paths."""
import base64
import io
import json
import os
import random
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path
from .model_catalog import catalog

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
SOURCES = {"practice", "apps", "fixes", "upload"}
PROGRESS = re.compile(r"^(\d+)/(\d+)\s+(?:mean )?loss ([0-9.]+)$")
GPU = threading.Lock()
LOCK = threading.RLock()
active = None
process = None


def snapshot(body):
    from PIL import Image
    rows, images = body.get("rows"), body.get("images", {})
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10000 or not isinstance(images, dict):
        raise ValueError("Choose 1 to 10,000 total rows.")
    fields = ["question", "answer"]
    cleaned, files, names = [], {}, {}
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Row {number} must be a JSON object.")
        record = {}
        for field in fields:
            val = row.get(field)
            if not isinstance(val, str) or not val.strip() or len(val) > 16000:
                raise ValueError(f"Row {number} needs a nonempty {field} up to 16,000 characters.")
            record[field] = val.strip()
        if body["model"].startswith("deepseek") and row.get("explanation"):
            explanation = row["explanation"]
            if not isinstance(explanation, str) or len(explanation) > 16000:
                raise ValueError(f"Invalid explanation on row {number}.")
            record["explanation"] = explanation.strip()
        if row.get("image"):
            if body["model"] != "qwen":
                raise ValueError("Image examples require Qwen3.5-4B.")
            if not isinstance(row["image"], str):
                raise ValueError(f"Invalid image name on row {number}.")
            name = row["image"].replace("\\", "/").split("/")[-1]
            if not name or not isinstance(images.get(name), str):
                raise ValueError(f"Attach the image for row {number}.")
            if name not in names:
                try:
                    raw = base64.b64decode(images[name], validate=True)
                    with Image.open(io.BytesIO(raw), formats=("PNG", "JPEG")) as picture:
                        if picture.width * picture.height > 16_000_000:
                            raise ValueError()
                        picture.verify()
                        suffix = ".png" if picture.format == "PNG" else ".jpg"
                except (ValueError, OSError, Image.DecompressionBombError, SyntaxError):
                    raise ValueError(f"Row {number} needs a PNG or JPEG up to 16 megapixels.") from None
                names[name] = (row["image"], f"image-{len(files)}{suffix}")
                files[names[name][1]] = raw
            elif names[name][0] != row.get("image"):
                raise ValueError("Use distinct filenames for different image paths.")
            record["image"] = names[name][1]
        cleaned.append(record)
    return cleaned, files


def split_rows(rows, percent):
    if not percent:
        return rows, []
    # Repeated or rephrased formatting of the same question stays on one side.
    groups = {}
    for row in rows:
        key = " ".join(row["question"].casefold().split())
        groups.setdefault(key, []).append(row)
    if len(groups) < 2:
        raise ValueError("Validation needs two distinct questions. Add more data or turn validation off.")
    keys = sorted(groups)
    random.Random(42).shuffle(keys)
    target = max(1, (len(rows) * percent + 50) // 100)
    train, held = [], []
    for key in keys:
        (held if len(held) < target and key != keys[-1] else train).extend(groups[key])
    return train, held


def persist(job):
    folder = RUNS / job["id"]
    tmp = folder / "status.tmp"
    tmp.write_text(json.dumps(job), encoding="utf-8")
    tmp.replace(folder / "status.json")


def status():
    with LOCK:
        jobs = []
        if active:
            jobs.append(dict(active))
        for path in sorted(RUNS.glob("*/status.json"), reverse=True):
            if active and path.parent.name == active["id"]:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                log = path.parent / "training.log"
                if "trainLoss" not in data and log.is_file():
                    data["trainLoss"] = [[int(m[1]), float(m[3])] for line in
                                         log.read_text(encoding="utf-8", errors="replace").splitlines()
                                         if (m := PROGRESS.match(line.strip()))]
                if data["state"] in {"running", "stopping"}:
                    data["state"] = "interrupted"
                    data["stage"] = "The server restarted during this run."
                jobs.append(data)
            except (KeyError, ValueError, OSError):
                continue
            if len(jobs) >= 20:
                break
        return {"jobs": jobs, "active": active["id"] if active else None}


def start(body, before_launch=None):
    global active, process
    if not isinstance(body, dict):
        raise ValueError("Expected a training request.")
    model = body.get("model")
    dataset = body.get("dataset")
    info = catalog()
    if not isinstance(model, str) or model not in info["models"] or not isinstance(dataset, str) or dataset not in SOURCES:
        raise ValueError("Choose a model and a dataset.")
    spec = info["models"][model]
    sources = body.get("sources", [dataset])
    if (not isinstance(sources, list) or not sources or sources[0] != dataset
            or any(not isinstance(s, str) or s not in SOURCES for s in sources)
            or len(set(sources)) != len(sources)):
        raise ValueError("Choose distinct data sources.")
    precision = body.get("precision", spec["modes"][0])
    if precision not in spec["modes"]:
        raise ValueError("Unsupported precision for this base.")
    rank, lr, epochs = body.get("rank"), body.get("lr"), body.get("epochs")
    if (type(rank) is not int or rank not in (4, 8, 16, 32) or type(epochs) is not int
            or not 1 <= epochs <= 5 or lr not in (1e-5, 5e-5, 1e-4, 2e-4)):
        raise ValueError("Unsupported training settings.")
    settings = {}
    for key, default, choices in [
        ("alpha", 2 * rank, (4, 8, 16, 32, 64, 128)),
        ("context", 1024, (512, 1024, 2048, 4096)),
        ("accum", 8 if model.startswith("deepseek") else 4, (1, 2, 4, 8, 16)),
        ("validation", 0, (0, 5, 10, 20))]:
        value = body.get(key, default)
        if type(value) is not int or value not in choices:
            raise ValueError(f"Unsupported {key} setting.")
        settings[key] = value
    if not spec["fits"]:
        raise ValueError(f"Free at least {spec['size'] + 2:g} GB on the model cache drive before starting.")
    if not GPU.acquire(blocking=False):
        raise RuntimeError("A local model is busy. Wait for the current request or run to finish.")
    try:
        data, images = snapshot(body)
        rows, held = split_rows(data, settings["validation"])
        if before_launch:
            before_launch()
        key = time.strftime("%Y%m%d-%H%M%S") + "-" + model + "-" + uuid.uuid4().hex[:6]
        folder = RUNS / key
        folder.mkdir(parents=True)
        for filename, records in (("data.jsonl", rows), ("validation.jsonl", held)):
            if records:
                (folder / filename).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n"
                                                      for r in records), encoding="utf-8")
        for name, raw in images.items():
            (folder / name).write_bytes(raw)
        job = dict(id=key, model=model, dataset=dataset, rank=rank, lr=lr, epochs=epochs,
                   started=time.time(), state="running", stage="Starting Python and checking CUDA…",
                   count=len(rows), done=0, total=len(rows)*epochs, loss=None, steps=0,
                   images=len(images), log=[], held=len(held), precision=precision, sources=sources,
                   cached=spec["cached"], trainLoss=[], valLoss=[], **settings)
        args = [str(PYTHON), "-u", "-m", "engine.advanced_train", str(folder)]
        env = dict(os.environ, PYTHONUTF8="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
        with LOCK:
            persist(job)
            try:
                process = subprocess.Popen(args, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                    errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError as exc:
                job.update(state="failed", stage=str(exc), ended=time.time())
                persist(job)
                raise
            active = job
            threading.Thread(target=watch, args=(process, job, folder), daemon=True).start()
        return key
    except Exception:
        GPU.release()
        raise


def watch(child, job, folder):
    global active, process
    try:
        with (folder / "training.log").open("w", encoding="utf-8", buffering=1) as stream:
            for line in child.stdout:
                stream.write(line)
                line = line.strip()
                if not line:
                    continue
                with LOCK:
                    job["log"] = (job["log"] + [line[:600]])[-12:]
                    if job["state"] == "stopping":
                        continue
                    match = PROGRESS.match(line)
                    if line.startswith("VALIDATION "):
                        _, epoch, loss = line.split()
                        job["valLoss"].append([int(epoch), float(loss)])
                    elif match:
                        job.update(stage="Training adapter", done=int(match[1]), loss=float(match[3]),
                                   steps=job["steps"]+1)
                        job["trainLoss"].append([job["done"], job["loss"]])
                    elif line.startswith(("Checking ", "Loading ", "Saving ")):
                        job["stage"] = line
                    elif line.startswith("trainable params:"):
                        job["stage"] = "Training the first batch…"
        result = child.wait()
        with LOCK:
            if job["state"] == "stopping":
                job.update(state="stopped", stage="Training stopped")
            elif result == 0 and all((folder / "adapter" / f).is_file()
                                    for f in ("adapter_config.json", "adapter_model.safetensors")):
                job.update(state="completed", stage="Adapter saved", done=job["total"])
            else:
                job.update(state="failed", stage=job["log"][-1] if job["log"] else f"Trainer exited with code {result}")
    except Exception as exc:
        terminate(child)
        child.wait()
        job.update(state="failed", stage=str(exc))
    finally:
        with LOCK:
            job["ended"] = time.time()
            try:
                persist(job)
            finally:
                active = process = None
                GPU.release()


def terminate(child):
    if child.poll() is not None:
        return
    if os.name == "nt":
        # A Windows virtual environment starts a launcher and a child interpreter.
        result = subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"),
                                 "/PID", str(child.pid), "/T", "/F"],
                                capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode and child.poll() is None:
            raise RuntimeError("Windows could not stop this run. Check the monitor and retry.")
    else:
        child.terminate()


def stop(key):
    with LOCK:
        if not active or active["id"] != key or process.poll() is not None:
            raise RuntimeError("That run has already ended.")
        terminate(process)
        active.update(state="stopping", stage="Stopping training…")
