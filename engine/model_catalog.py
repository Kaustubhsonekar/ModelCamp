"""Base checkpoints and dynamic Hugging Face open-source model/dataset discovery."""
import json
import os
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import r1

# Disk estimates cover unquantized weights. NF4 quantization happens at load time.
MODELS = {
    "deepseek": ("DeepSeek R1 · 1.5B", r1.BASE, 3.6),
    "qwen": ("Qwen3.5 · 4B", "Qwen/Qwen3.5-4B", 9.3),
    "deepseek7": ("DeepSeek R1 · 7B", "deepseek-ai/DeepSeek-R1-Distill-Qwen-7B", 15.3),
    "qwen8": ("Qwen3 · 8B", "Qwen/Qwen3-8B", 16.5),
    "qwen14": ("Qwen3 · 14B", "Qwen/Qwen3-14B", 30.0),
    "qwen25coder7": ("Qwen2.5 Coder · 7B", "Qwen/Qwen2.5-Coder-7B-Instruct", 15.2),
}
VISION_REV = "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"
HF_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
HF_API = "https://huggingface.co/api"
HF_DATASETS_API = "https://datasets-server.huggingface.co"


def is_hf_repo(value):
    return isinstance(value, str) and bool(HF_REPO_RE.fullmatch(value.strip()))


def slug_for_model(key):
    if key in MODELS:
        return key
    safe = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")
    return (safe or "hf-model")[:40]


def _hf_headers():
    headers = {"Accept": "application/json", "User-Agent": "ModelCamp/1.0"}
    token = os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def _hf_get_json(url, timeout=15):
    req = urllib.request.Request(url, headers=_hf_headers())
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _cache_paths():
    home = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface"))
    cache = Path(os.getenv("HF_HUB_CACHE", home / "hub"))
    drive = next(path for path in [cache, *cache.parents] if path.exists())
    free = round(shutil.disk_usage(drive).free / 1e9, 1)
    return cache, free


def _is_cached(cache, repo, revision=None):
    root = cache / ("models--" + repo.replace("/", "--"))
    try:
        rev = revision or (root / "refs/main").read_text(encoding="utf-8").strip()
        folder = root / "snapshots" / rev
        index = folder / "model.safetensors.index.json"
        parts = set(json.loads(index.read_text(encoding="utf-8"))["weight_map"].values()) if index.exists() else {"model.safetensors"}
        return bool(parts) and all((folder / f).is_file() for f in parts | {"config.json"})
    except (OSError, ValueError, KeyError):
        return False


def _estimate_size_gb(info_dict):
    safetensors = info_dict.get("safetensors") or {}
    total_params = safetensors.get("total")
    if isinstance(total_params, (int, float)) and total_params > 0:
        return round((total_params * 2.0) / 1e9, 1)
    siblings = info_dict.get("siblings") or []
    total_bytes = sum(s.get("size", 0) for s in siblings if str(s.get("rfilename", "")).endswith((".safetensors", ".bin")))
    if total_bytes > 0:
        return round(total_bytes / 1e9, 1)
    # Fallback heuristic from model name (e.g., 7B, 1.5B, 14B)
    repo_id = info_dict.get("id") or info_dict.get("modelId") or ""
    match = re.search(r"(?<![0-9])(\d+(?:\.\d+)?)\s*[bB](?![a-zA-Z0-9])", repo_id)
    if match:
        return round(float(match.group(1)) * 2.1, 1)
    return 8.0


def _vram_estimates_gb(size_gb):
    return {
        "bf16": round(size_gb * 1.25 + 1.5, 1),
        "nf4": round(size_gb * 0.35 + 1.8, 1),
    }


def catalog():
    cache, free = _cache_paths()
    options = {}
    for key, (name, repo, size) in MODELS.items():
        cached = _is_cached(cache, repo, VISION_REV if key == "qwen" else None)
        options[key] = dict(
            name=name,
            repo=repo,
            size=size,
            vram=_vram_estimates_gb(size),
            cached=cached,
            fits=cached or free >= size + 2,
            vision=key == "qwen",
            modes=["bf16", "nf4"] if size <= 5.0 else ["nf4", "bf16"],
        )
    return dict(models=options, free=free)


def resolve_model(key):
    """Resolve either a preset catalog key or a dynamic Hugging Face owner/repo ID."""
    cache, free = _cache_paths()
    if key in MODELS:
        name, repo, size = MODELS[key]
        cached = _is_cached(cache, repo, VISION_REV if key == "qwen" else None)
        return dict(
            key=key,
            name=name,
            repo=repo,
            size=size,
            vram=_vram_estimates_gb(size),
            cached=cached,
            fits=cached or free >= size + 2,
            vision=key == "qwen",
            modes=["bf16", "nf4"] if size <= 5.0 else ["nf4", "bf16"],
            custom=False,
        )
    if not is_hf_repo(key):
        raise ValueError("Choose a catalog model or enter a valid Hugging Face owner/repo ID.")
    repo = key.strip()
    return inspect_hf_model(repo)


def inspect_hf_model(repo_id):
    if not is_hf_repo(repo_id):
        raise ValueError("Enter a valid Hugging Face model ID like Qwen/Qwen2.5-Coder-7B-Instruct.")
    repo = repo_id.strip()
    cache, free = _cache_paths()
    cached = _is_cached(cache, repo)
    info = {}
    try:
        encoded = urllib.parse.quote(repo, safe="/")
        info = _hf_get_json(f"{HF_API}/models/{encoded}", timeout=15)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError(f"Hugging Face model '{repo}' was not found.") from None
        if exc.code in (401, 403):
            raise ValueError(f"Model '{repo}' is private or gated. Set HF_TOKEN in your environment.") from None
        if not cached:
            raise RuntimeError(f"Could not inspect '{repo}' on Hugging Face (HTTP {exc.code}).") from None
    except OSError:
        if not cached:
            raise RuntimeError(f"Could not reach Hugging Face to inspect '{repo}'.") from None
    pipeline = info.get("pipeline_tag") or "text-generation"
    tags = info.get("tags") or []
    # Multimodal image training/chat uses the pinned Qwen3.5 preset; dynamic HF repos run text-only.
    vision = False
    size = _estimate_size_gb(info)
    gated = bool(info.get("gated"))
    return dict(
        key=repo,
        name=repo,
        repo=repo,
        size=size,
        vram=_vram_estimates_gb(size),
        cached=cached,
        fits=cached or free >= size + 2,
        vision=vision,
        gated=gated,
        pipeline=pipeline,
        downloads=info.get("downloads", 0),
        likes=info.get("likes", 0),
        license=(info.get("cardData") or {}).get("license") or next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), ""),
        modes=["nf4", "bf16"],
        custom=True,
        free=free,
    )


def search_hf_models(query="", limit=12):
    limit = max(1, min(int(limit), 25))
    params = urllib.parse.urlencode({
        "search": (query or "").strip(),
        "pipeline_tag": "text-generation",
        "sort": "downloads",
        "direction": "-1",
        "limit": str(limit),
    })
    items = _hf_get_json(f"{HF_API}/models?{params}", timeout=15)
    cache, free = _cache_paths()
    results = []
    for item in items:
        repo = item.get("id") or item.get("modelId")
        if not is_hf_repo(repo):
            continue
        tags = item.get("tags") or []
        size = _estimate_size_gb(item)
        cached = _is_cached(cache, repo)
        results.append(dict(
            id=repo,
            name=repo,
            downloads=item.get("downloads", 0),
            likes=item.get("likes", 0),
            gated=bool(item.get("gated")),
            size=size,
            vram=_vram_estimates_gb(size),
            cached=cached,
            fits=cached or free >= size + 2,
            vision=False,
        ))
    return {"models": results, "free": free}


def search_hf_datasets(query="", limit=12):
    limit = max(1, min(int(limit), 25))
    params = urllib.parse.urlencode({
        "search": (query or "").strip(),
        "sort": "downloads",
        "direction": "-1",
        "limit": str(limit),
    })
    items = _hf_get_json(f"{HF_API}/datasets?{params}", timeout=15)
    results = []
    for item in items:
        repo = item.get("id")
        if not is_hf_repo(repo):
            continue
        results.append(dict(
            id=repo,
            downloads=item.get("downloads", 0),
            likes=item.get("likes", 0),
            gated=bool(item.get("gated")),
        ))
    return {"datasets": results}


def _extract_qa(row):
    """Map common open-source instruction/chat schemas into ModelCamp question/answer rows."""
    if not isinstance(row, dict):
        return None
    # 1. Direct question/answer or prompt/response or instruction/output
    q_keys = ("question", "instruction", "prompt", "input", "query", "user")
    a_keys = ("answer", "output", "response", "completion", "assistant", "chosen")
    q = next((row.get(k) for k in q_keys if isinstance(row.get(k), str) and row.get(k).strip()), None)
    a = next((row.get(k) for k in a_keys if isinstance(row.get(k), str) and row.get(k).strip()), None)
    if q and a:
        extra_in = row.get("input")
        if row.get("instruction") and isinstance(extra_in, str) and extra_in.strip() and q == row.get("instruction"):
            q = f"{q.strip()}\n\n{extra_in.strip()}"
        record = {"question": q.strip()[:16000], "answer": a.strip()[:16000]}
        if isinstance(row.get("explanation"), str) and row["explanation"].strip():
            record["explanation"] = row["explanation"].strip()[:16000]
        return record
    # 2. ShareGPT / OpenHermes / messages / conversations arrays
    for conv_key in ("conversations", "messages"):
        conv = row.get(conv_key)
        if isinstance(conv, list):
            user_msg, asst_msg = None, None
            for turn in conv:
                if not isinstance(turn, dict):
                    continue
                role = str(turn.get("from") or turn.get("role") or "").lower()
                text = turn.get("value") if isinstance(turn.get("value"), str) else turn.get("content")
                if not isinstance(text, str) or not text.strip():
                    continue
                if role in ("human", "user") and user_msg is None:
                    user_msg = text.strip()
                elif role in ("gpt", "assistant", "model") and user_msg is not None:
                    asst_msg = text.strip()
                    break
            if user_msg and asst_msg:
                return {"question": user_msg[:16000], "answer": asst_msg[:16000]}
    return None


def import_hf_dataset(repo_id, config="", split="train", limit=500):
    """Fetch a sample of any public Hugging Face dataset via the Dataset Viewer API."""
    if not is_hf_repo(repo_id):
        raise ValueError("Enter a valid Hugging Face dataset ID like teknium/OpenHermes-2.5.")
    repo = repo_id.strip()
    limit = max(1, min(int(limit), 2000))
    encoded = urllib.parse.quote(repo, safe="")
    if not config or not split:
        splits_info = _hf_get_json(f"{HF_DATASETS_API}/splits?dataset={encoded}", timeout=20)
        available = splits_info.get("splits") or []
        if not available:
            raise ValueError(f"No readable splits found for dataset '{repo}'.")
        picked = next((s for s in available if s.get("split") == (split or "train")), available[0])
        config = config or picked["config"]
        split = split or picked["split"]
    rows = []
    offset = 0
    page_size = 100
    max_scan = max(500, limit * 5)
    while len(rows) < limit and offset < max_scan:
        batch_len = min(page_size, limit) if offset == 0 else min(page_size, max_scan - offset)
        params = urllib.parse.urlencode({
            "dataset": repo,
            "config": config,
            "split": split,
            "offset": str(offset),
            "length": str(batch_len),
        })
        payload = _hf_get_json(f"{HF_DATASETS_API}/rows?{params}", timeout=25)
        batch = payload.get("rows") or []
        if not batch:
            break
        for item in batch:
            qa = _extract_qa(item.get("row"))
            if qa:
                rows.append(qa)
        if len(batch) < batch_len:
            break
        offset += len(batch)
    if not rows:
        raise ValueError(f"Could not map any question/answer rows from '{repo}' ({config}/{split}).")
    return {"dataset": repo, "config": config, "split": split, "rows": rows[:limit]}


def repo_for_key(key):
    return MODELS[key][1] if key in MODELS else key


def display_name_for_key(key):
    return MODELS[key][0] if key in MODELS else key


def tokenizer_for(key, offline=False):
    from transformers import AutoProcessor, AutoTokenizer
    repo = repo_for_key(key)
    if key == "qwen":
        return AutoProcessor.from_pretrained(repo, revision=VISION_REV, local_files_only=offline)
    return AutoTokenizer.from_pretrained(repo, local_files_only=offline)


def load_base(key, precision, offline=False):
    import torch
    from transformers import AutoConfig, AutoModelForCausalLM, BitsAndBytesConfig
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("This setup needs a CUDA GPU with BF16 support.")
    if key == "qwen":
        import qwen_lab
        return qwen_lab.load_model(offline=offline)
    repo = repo_for_key(key)
    kwargs = {}
    if precision == "nf4":
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
            llm_int8_skip_modules=["lm_head"],
        )
    config = AutoConfig.from_pretrained(repo, local_files_only=offline)
    archs = " ".join(getattr(config, "architectures", None) or [])
    if any(tag in archs for tag in ("ForConditionalGeneration", "ImageTextToText", "VL")):
        from transformers import AutoModelForImageTextToText
        if precision == "nf4":
            kwargs["quantization_config"].llm_int8_skip_modules = ["visual", "vision_tower", "lm_head"]
        return AutoModelForImageTextToText.from_pretrained(
            repo, dtype=torch.bfloat16, device_map={"": 0}, local_files_only=offline, **kwargs
        )
    return AutoModelForCausalLM.from_pretrained(
        repo, dtype=torch.bfloat16, device_map={"": 0}, local_files_only=offline, **kwargs
    )
