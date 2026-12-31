"""Merge a finished ModelCamp LoRA adapter with its base weights and register in Ollama (GGUF Q4_K_M)."""
import argparse
import json
import re
import shutil
import subprocess

from . import local_chat, model_catalog

OLLAMA_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._:-]{0,63}$")
QUANT_CHOICES = ("q4_k_m", "q5_k_m", "q8_0", "f16")


def sanitize_ollama_name(name):
    cleaned = re.sub(r"[^a-z0-9._:-]+", "-", str(name or "").lower()).strip("-._:")
    if not cleaned or not OLLAMA_NAME_RE.fullmatch(cleaned):
        raise ValueError("Choose an Ollama model name using lowercase letters, digits, dashes, or colons.")
    return cleaned


def write_modelfile(merged_dir, system_prompt="", temperature=0.6):
    lines = [
        f'FROM "{merged_dir.resolve()}"',
        f"PARAMETER temperature {float(temperature):.2f}",
        "PARAMETER num_ctx 4096",
    ]
    if system_prompt:
        escaped = system_prompt.replace('"""', '\\"\\"\\"')
        lines.append(f'SYSTEM """{escaped}"""')
    modelfile = merged_dir.parent / "Modelfile"
    modelfile.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return modelfile


def merge_adapter(run_id):
    adapter_dir = local_chat.adapter_path(run_id)
    if not (adapter_dir / "adapter_config.json").is_file():
        raise ValueError("Adapter files were not found for this run.")
    cfg = json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))
    base_repo = cfg.get("base_model_name_or_path")
    if not base_repo:
        raise ValueError("adapter_config.json is missing base_model_name_or_path.")
    merged_dir = adapter_dir.parent / "merged"
    if (merged_dir / "config.json").is_file() and any(merged_dir.glob("*.safetensors")):
        return merged_dir

    import torch
    from peft import PeftModel
    from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

    print(f"Loading base weights ({base_repo}) in BF16 for clean LoRA merge...", flush=True)
    rev_kwargs = {"revision": model_catalog.VISION_REV} if base_repo == model_catalog.MODELS["qwen"][1] else {}
    model_cfg = AutoConfig.from_pretrained(base_repo, **rev_kwargs)
    archs = " ".join(getattr(model_cfg, "architectures", None) or [])
    if any(tag in archs for tag in ("ForConditionalGeneration", "ImageTextToText", "VL")):
        from transformers import AutoModelForImageTextToText, AutoProcessor
        base = AutoModelForImageTextToText.from_pretrained(
            base_repo, dtype=torch.bfloat16, device_map="cpu", **rev_kwargs
        )
        proc = AutoProcessor.from_pretrained(base_repo, **rev_kwargs)
    else:
        base = AutoModelForCausalLM.from_pretrained(
            base_repo, dtype=torch.bfloat16, device_map="cpu", **rev_kwargs
        )
        proc = AutoTokenizer.from_pretrained(base_repo, **rev_kwargs)

    print("Applying and merging LoRA adapter...", flush=True)
    merged = PeftModel.from_pretrained(base, str(adapter_dir)).merge_and_unload()
    merged_dir.mkdir(parents=True, exist_ok=True)
    print(f"Saving merged safetensors checkpoint to {merged_dir}...", flush=True)
    merged.save_pretrained(str(merged_dir), safe_serialization=True)
    proc.save_pretrained(str(merged_dir))
    return merged_dir


def export_to_ollama(run_id, ollama_name, quant="q4_k_m", system_prompt=""):
    name = sanitize_ollama_name(ollama_name)
    quant = str(quant or "q4_k_m").lower()
    if quant not in QUANT_CHOICES:
        raise ValueError(f"Quantization must be one of: {', '.join(QUANT_CHOICES)}.")
    merged_dir = merge_adapter(run_id)
    modelfile = write_modelfile(merged_dir, system_prompt=system_prompt)
    ollama_bin = shutil.which("ollama")
    if not ollama_bin:
        return {
            "merged": str(merged_dir),
            "modelfile": str(modelfile),
            "ollama_name": name,
            "registered": False,
            "note": f"Merged checkpoint saved. Install Ollama and run: ollama create {name} -f \"{modelfile}\" --quantize {quant}",
        }
    cmd = [ollama_bin, "create", name, "-f", str(modelfile), "--quantize", quant]
    print(f"Registering {name} in Ollama ({quant})...", flush=True)
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "ollama create failed.")
    return {
        "merged": str(merged_dir),
        "modelfile": str(modelfile),
        "ollama_name": name,
        "quant": quant,
        "registered": True,
        "note": f"Registered '{name}' ({quant}) in Ollama. Refresh Playground to chat at full GGUF speed.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", help="Completed ModelCamp run ID or 'security-lora'")
    parser.add_argument("--ollama-name", required=True, help="Target Ollama model name (e.g. modelcamp-coder:latest)")
    parser.add_argument("--quant", default="q4_k_m", choices=QUANT_CHOICES)
    parser.add_argument("--system", default="")
    args = parser.parse_args()
    out = export_to_ollama(args.run_id, args.ollama_name, quant=args.quant, system_prompt=args.system)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
