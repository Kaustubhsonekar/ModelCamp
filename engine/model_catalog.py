"""The fixed set of base checkpoints supported by the training and chat workers."""
import json
import os
import shutil
from pathlib import Path

import r1

# Disk estimates cover unquantized weights. NF4 quantization happens at load time.
MODELS = {
    "deepseek": ("DeepSeek R1 · 1.5B", r1.BASE, 3.6),
    "qwen": ("Qwen3.5 · 4B", "Qwen/Qwen3.5-4B", 9.3),
    "deepseek7": ("DeepSeek R1 · 7B", "deepseek-ai/DeepSeek-R1-Distill-Qwen-7B", 15.3),
    "qwen8": ("Qwen3 · 8B", "Qwen/Qwen3-8B", 16.5),
    "qwen14": ("Qwen3 · 14B", "Qwen/Qwen3-14B", 30.0),
}
VISION_REV = "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"


def catalog():
    home = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface"))
    cache = Path(os.getenv("HF_HUB_CACHE", home / "hub"))
    drive = next(path for path in [cache, *cache.parents] if path.exists())
    free = round(shutil.disk_usage(drive).free / 1e9, 1)
    options = {}
    for key, (name, repo, size) in MODELS.items():
        root = cache / ("models--" + repo.replace("/", "--"))
        cached = False
        try:
            revision = VISION_REV if key == "qwen" else (root / "refs/main").read_text().strip()
            folder = root / "snapshots" / revision
            index = folder / "model.safetensors.index.json"
            parts = set(json.loads(index.read_text())["weight_map"].values()) if index.exists() else {"model.safetensors"}
            cached = bool(parts) and all((folder / f).is_file() for f in parts | {"config.json", "tokenizer.json"})
        except (OSError, ValueError, KeyError):
            pass
        options[key] = dict(name=name, repo=repo, size=size, cached=cached,
                            fits=cached or free >= size + 2, vision=key == "qwen",
                            modes=["bf16", "nf4"] if key == "deepseek" else ["nf4"])
    return dict(models=options, free=free)


def tokenizer_for(key, offline=False):
    from transformers import AutoProcessor, AutoTokenizer
    repo = MODELS[key][1]
    if key == "qwen":
        return AutoProcessor.from_pretrained(repo, revision=VISION_REV, local_files_only=offline)
    return AutoTokenizer.from_pretrained(repo, local_files_only=offline)


def load_base(key, precision, offline=False):
    import torch
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("This setup needs a CUDA GPU with BF16 support.")
    if key == "qwen":
        import qwen_lab
        return qwen_lab.load_model()
    kwargs = {}
    if precision == "nf4":
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    return AutoModelForCausalLM.from_pretrained(
        MODELS[key][1], dtype=torch.bfloat16, device_map={"": 0}, local_files_only=offline, **kwargs)
