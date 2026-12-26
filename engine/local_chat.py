"""Local LoRA chat. One disposable inference process shares the training GPU."""
import io
import json
import multiprocessing
import os
import re
import threading

from . import model_catalog, training

BASES = {key: model[1] for key, model in model_catalog.MODELS.items()}
RUN_ID = re.compile(r"\d{8}-\d{6}-(" + "|".join(BASES) + r")-[0-9a-f]{6}")
IDLE_SECONDS = 300
_worker = None


def adapter_path(key):
    if key == "security-lora":
        return training.ROOT / key
    if not RUN_ID.fullmatch(key):
        raise ValueError("Invalid adapter ID.")
    return training.RUNS / key / "adapter"


def models():
    choices = []
    for folder in sorted(training.RUNS.glob("*/adapter"), reverse=True) + [training.ROOT / "security-lora"]:
        standalone = folder.name == "security-lora"
        key = folder.name if standalone else folder.parent.name
        try:
            if not standalone:
                match = RUN_ID.fullmatch(key)
                if not match:
                    continue
                job = json.loads((folder.parent / "status.json").read_text(encoding="utf-8"))
                if job["state"] != "completed" or job["id"] != key or job["model"] != match[1]:
                    continue
            family = "deepseek" if standalone else job["model"]
            config = folder / "adapter_config.json"
            weights = folder / "adapter_model.safetensors"
            if any(not p.resolve().is_relative_to(training.ROOT) or not p.is_file()
                   for p in (config, weights)):
                continue
            cfg = json.loads(config.read_text(encoding="utf-8"))
            if cfg["base_model_name_or_path"] != BASES[family] or cfg["peft_type"] != "LORA":
                continue
            choices.append(dict(id=key, family=family, vision=family == "qwen", rank=cfg["r"],
                                precision="bf16" if standalone else job.get("precision", "bf16" if family == "deepseek" else "nf4"),
                                dataset="fixes" if standalone else job["dataset"],
                                started=None if standalone else job["started"]))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return choices + [dict(id="ollama", family="ollama", vision=True)]


def _load(choice):
    from peft import PeftModel
    processor = model_catalog.tokenizer_for(choice["family"], offline=True)
    base = model_catalog.load_base(choice["family"], choice["precision"], offline=True)
    model = PeftModel.from_pretrained(base, str(adapter_path(choice["id"])), local_files_only=True)
    return model.eval(), processor


def _generate(model, processor, messages, image, temperature, family, reasoning=False, limit=512):
    import torch
    vision = family == "qwen"
    if vision:
        tokenizer = processor.tokenizer
        messages = [{"role": m["role"], "content": [{"type": "text", "text": m["content"]}]}
                    for m in messages]
        if image:
            from PIL import Image, ImageOps
            with Image.open(io.BytesIO(image), formats=("PNG", "JPEG")) as src:
                picture = ImageOps.exif_transpose(src).convert("RGB")
            picture.thumbnail((768, 768))
            messages[-1]["content"].insert(0, {"type": "image", "image": picture})
    else:
        tokenizer = processor
    # Trim whole exchanges, preserving the current question and the model's template.
    while True:
        if vision:
            inputs = processor.apply_chat_template(messages, add_generation_prompt=True,
                enable_thinking=reasoning, tokenize=True, return_dict=True, return_tensors="pt")
        else:
            prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                   enable_thinking=reasoning)
            if family.startswith("deepseek") and not reasoning:
                prompt += "\n</think>\n\n"
            inputs = tokenizer(prompt, add_special_tokens=False, return_tensors="pt")
        length = inputs["input_ids"].shape[1]
        if length <= 3584:
            break
        if len(messages) == 1:
            raise ValueError("Shorten the message to fit the model's context window.")
        messages = messages[2:]

    stop = model.generation_config.eos_token_id
    stops = stop if isinstance(stop, list) else [stop]
    eos = sorted({i for i in [*stops, tokenizer.eos_token_id] if i is not None})
    options = dict(do_sample=temperature > 0, max_new_tokens=limit, eos_token_id=eos,
                   pad_token_id=tokenizer.eos_token_id)
    if temperature:
        options.update(temperature=temperature, top_p=0.95)
    with torch.inference_mode():
        output = model.generate(**inputs.to("cuda"), **options)
    ids = output[0, length:]
    text = tokenizer.decode(ids, skip_special_tokens=True)
    answer = text.rsplit("</think>", 1)[-1].strip()
    if reasoning and "</think>" not in text:
        answer = ""
    return dict(answer=answer, tokens=len(ids), truncated=len(ids) == limit and ids[-1].item() not in eos,
                temperature=options.get("temperature", 0), reasoning=reasoning)


def _serve(pipe, choice):
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
    with pipe:
        try:
            model, processor = _load(choice)
            while True:
                request = pipe.recv()
                if request is None:
                    return
                messages, image, temperature, reasoning, compare = request
                if compare:
                    args = (model, processor, messages, image, 0, choice["family"])
                    with model.disable_adapter():
                        base = _generate(*args, limit=160)
                    pipe.send(dict(base=base, adapter=_generate(*args, limit=160)))
                else:
                    pipe.send(_generate(model, processor, messages, image, temperature,
                                        choice["family"], reasoning, 1024 if reasoning else 512))
        except (EOFError, BrokenPipeError):
            return
        except (Exception, SystemExit) as exc:
            pipe.send({"error": f"Could not run this local adapter. {str(exc)[:350]}"})


# Called only while training.GPU is held, including from the idle timer.
def unload():
    global _worker
    if _worker is None:
        return
    key, child, pipe, timer = _worker
    _worker = None
    timer.cancel()
    pipe.close()
    child.join(timeout=3)
    if child.is_alive():
        child.terminate()
        child.join()
    child.close()


def _expire():
    with training.GPU:
        if _worker and _worker[3] is threading.current_thread():
            unload()


def answer(choice, messages, image, temperature, reasoning=False, compare=False):
    global _worker
    key = choice["id"]
    if _worker and (_worker[0] != key or not _worker[1].is_alive()):
        unload()
    if _worker:
        _, child, pipe, old_timer = _worker
        old_timer.cancel()
    else:
        ctx = multiprocessing.get_context("spawn")
        pipe, endpoint = ctx.Pipe()
        child = ctx.Process(target=_serve, args=(endpoint, choice), daemon=True)
        child.start()
        endpoint.close()
    timer = threading.Timer(IDLE_SECONDS, _expire)
    timer.daemon = True
    _worker = (key, child, pipe, timer)
    try:
        pipe.send((messages, image, temperature, reasoning, compare))
        if not pipe.poll(240):
            raise RuntimeError("The model timed out. Try a shorter question.")
        result = pipe.recv()
        if "error" in result:
            raise RuntimeError(result["error"])
        timer.start()
        return result
    except (EOFError, OSError) as exc:
        unload()
        raise RuntimeError("The chat worker stopped. Check available GPU memory and retry.") from exc
    except Exception:
        unload()
        raise
