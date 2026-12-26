"""Build the public Pages site from a fixed set of course files, using only Python."""
import json
import re
from pathlib import Path
from shutil import copyfile

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
WEB = ROOT / "web"
DATA = ROOT / "datasets"
SITE = ROOT / "_site"


def build():
    SITE.mkdir(exist_ok=True)
    if any(SITE.iterdir()):
        raise SystemExit("Use an empty _site directory to avoid publishing stale files.")
    assets = SITE / "assets"
    assets.mkdir()
    for filename in ["dm-sans.woff2", "space.woff2", "OFL.txt", "OFL-space.txt",
                     "logo.png", "alpine.png", "modelcamp-reel.mp4",
                     "modelcamp-reel-cover.png", "modelcamp-reel.vtt",
                     *(f"{i}.png" for i in range(1, 7))]:
        copyfile(WEB / "assets" / filename, assets / filename)
    for filename in ["style.css", "app.js", "course.js"]:
        copyfile(WEB / filename, SITE / filename)
    for filename in ["index.html", "demo.js", "demo.css"]:
        copyfile(DOCS / "demo" / filename, SITE / filename)

    copyfile(DATA / "securecodepairs/LICENSE", SITE / "SecureCodePairs-LICENSE.txt")
    for name, path in {"apps": "examples.jsonl", "practice": "qwen-practice.jsonl",
                       "fixes": "securecodepairs/remediation.jsonl"}.items():
        rows = [json.loads(line) for line in (DATA / path).read_text(encoding="utf-8-sig").splitlines()
                if line.strip()]
        if not rows or not all(row["question"] and row["answer"] for row in rows):
            raise ValueError(f"Invalid course dataset {name}")
        (SITE / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")

    metrics = DATA / "metrics"
    log = (metrics / "security-lora-training.log").read_text(encoding="utf-16")
    history = [[int(n), float(loss)] for n, loss in re.findall(r"(\d+)/\d+ mean loss ([\d.]+)", log)]
    validation = json.loads((metrics / "security-lora-validation.json").read_text(encoding="utf-8"))
    (SITE / "metrics.json").write_text(json.dumps(dict(history=history, validation=validation)),
                                       encoding="utf-8")


if __name__ == "__main__":
    build()
