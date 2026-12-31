"""Local LoRA chat with streaming support. One disposable inference process shares the training GPU."""
import io
import json
import multiprocessing
import os
import re
import threading
import urllib.request

from . import model_catalog, training

RUN_ID = re.compile(r"\d{8}-\d{6}-[a-z0-9][a-z0-9-]{0,40}-[0-9a-f]{6}")
IDLE_SECONDS = 300
_worker = None
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def adapter_path(key):
    if key == "security-lora":
        return training.ROOT / key
    if not RUN_ID.fullmatch(key):
        raise ValueError("Invalid adapter ID.")
    return training.RUNS / key / "adapter"


def ollama_models():
    """Discover all locally installed Ollama models (including exported GGUFs)."""
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        with _LOCAL_OPENER.open(req, timeout=1.5) as reply:
            data = json.load(reply)
        entries = []
        for item in data.get("models") or []:
            name = item.get("name")
            if not isinstance(name, str) or not name:
                continue
            entries.append(dict(
                id="ollama:" + name,
                ollama_name=name,
                family="ollama",
                label=name,
                vision=any(v in name.lower() for v in ("vl", "vision", "qwen3.5", "my-ai", "llava")),
            ))
        if entries:
            return entries
    except (OSError, ValueError, KeyError):
        pass
    return [dict(id="ollama", ollama_name="my-ai:latest", family="ollama", label="Qwen3.5 · Ollama / my-ai:latest", vision=True)]


def models():
    choices = []
    for folder in sorted(training.RUNS.glob("*/adapter"), reverse=True) + [training.ROOT / "security-lora"]:
        standalone = folder.name == "security-lora"
        key = folder.name if standalone else folder.parent.name
        try:
            if not standalone:
                if not RUN_ID.fullmatch(key):
                    continue
                job = json.loads((folder.parent / "status.json").read_text(encoding="utf-8"))
                if job["state"] != "completed" or job["id"] != key:
                    continue
            family = "deepseek" if standalone else job["model"]
            expected_repo = model_catalog.repo_for_key(family) if standalone else job.get("model_repo", model_catalog.repo_for_key(family))
            config = folder / "adapter_config.json"
            weights = folder / "adapter_model.safetensors"
            if any(not p.resolve().is_relative_to(training.ROOT) or not p.is_file()
                   for p in (config, weights)):
                continue
            cfg = json.loads(config.read_text(encoding="utf-8"))
            if cfg.get("base_model_name_or_path") != expected_repo or cfg.get("peft_type") != "LORA":
                continue
            vision = False if standalone else bool(job.get("vision", family == "qwen"))
            choices.append(dict(
                id=key,
                family=family,
                label="DeepSeek R1 · security-lora" if standalone else job.get("model_name", model_catalog.display_name_for_key(family)),
                vision=vision,
                rank=cfg["r"],
                precision="bf16" if standalone else job.get("precision", "bf16" if family == "deepseek" else "nf4"),
                dataset="fixes" if standalone else job["dataset"],
                started=None if standalone else job["started"],
            ))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return choices + ollama_models()


def _load(choice):
    from peft import PeftModel
    processor = model_catalog.tokenizer_for(choice["family"], offline=True)
    base = model_catalog.load_base(choice["family"], choice["precision"], offline=True)
    model = PeftModel.from_pretrained(base, str(adapter_path(choice["id"])), local_files_only=True)
    return model.eval(), processor


def _prepare_inputs(processor, messages, image, family, reasoning):
    vision = family == "qwen" or hasattr(processor, "image_processor")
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

    is_r1 = family.startswith("deepseek") or "deepseek-r1" in family.lower()
    # Trim whole exchanges, preserving the current question and the model's template.
    while True:
        if vision:
            try:
                inputs = processor.apply_chat_template(messages, add_generation_prompt=True,
                    enable_thinking=reasoning, tokenize=True, return_dict=True, return_tensors="pt")
            except TypeError:
                inputs = processor.apply_chat_template(messages, add_generation_prompt=True,
                    tokenize=True, return_dict=True, return_tensors="pt")
        elif getattr(tokenizer, "chat_template", None):
            try:
                prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                       enable_thinking=reasoning)
            except TypeError:
                prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            if is_r1 and not reasoning:
                prompt += "\n</think>\n\n"
            inputs = tokenizer(prompt, add_special_tokens=False, return_tensors="pt")
        else:
            prompt = "\n\n".join(
                f"### {'Instruction' if m['role'] == 'user' else 'Response'}:\n{m['content']}" for m in messages
            ) + "\n\n### Response:\n"
            inputs = tokenizer(prompt, add_special_tokens=True, return_tensors="pt")
        length = inputs["input_ids"].shape[1]
        if length <= 3584:
            break
        if len(messages) == 1:
            raise ValueError("Shorten the message to fit the model's context window.")
        messages = messages[2:]
    return inputs, tokenizer, length


def _build_gen_options(model, tokenizer, temperature, limit):
    stop = model.generation_config.eos_token_id
    stops = stop if isinstance(stop, list) else [stop]
    eos = sorted({i for i in [*stops, tokenizer.eos_token_id] if i is not None})
    options = dict(do_sample=temperature > 0, max_new_tokens=limit, eos_token_id=eos,
                   pad_token_id=tokenizer.eos_token_id)
    if temperature:
        options.update(temperature=temperature, top_p=0.95)
    return options, eos


def _generate(model, processor, messages, image, temperature, family, reasoning=False, limit=512):
    import torch
    inputs, tokenizer, length = _prepare_inputs(processor, messages, image, family, reasoning)
    options, eos = _build_gen_options(model, tokenizer, temperature, limit)
    with torch.inference_mode():
        output = model.generate(**inputs.to("cuda"), **options)
    ids = output[0, length:]
    text = tokenizer.decode(ids, skip_special_tokens=True)
    answer = text.rsplit("</think>", 1)[-1].strip() if "</think>" in text else text.strip()
    return dict(
        answer=answer,
        tokens=len(ids),
        truncated=len(ids) == limit and (len(ids) == 0 or ids[-1].item() not in eos),
        temperature=options.get("temperature", 0),
        reasoning=reasoning,
    )


def _generate_stream(pipe, model, processor, messages, image, temperature, family, reasoning=False, limit=512):
    import torch
    from transformers import TextIteratorStreamer

    inputs, tokenizer, _ = _prepare_inputs(processor, messages, image, family, reasoning)
    options, _ = _build_gen_options(model, tokenizer, temperature, limit)
    streamer = TextIteratorStreamer(tokenizer, skip_prompt=True, skip_special_tokens=True)
    error_holder = []

    def worker():
        try:
            with torch.inference_mode():
                model.generate(**inputs.to("cuda"), streamer=streamer, **options)
        except Exception as exc:
            error_holder.append(exc)
            streamer.end()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    chunks = []
    for piece in streamer:
        if piece:
            chunks.append(piece)
            pipe.send({"delta": piece})
    thread.join()
    if error_holder:
        raise error_holder[0]
    full_text = "".join(chunks)
    answer = full_text.rsplit("</think>", 1)[-1].strip() if "</think>" in full_text else full_text.strip()
    token_count = len(tokenizer.encode(full_text, add_special_tokens=False)) if full_text else 0
    pipe.send({
        "done": True,
        "result": dict(
            answer=answer,
            tokens=token_count,
            truncated=token_count >= limit,
            temperature=options.get("temperature", 0),
            reasoning=reasoning,
        ),
    })


def _serve(pipe, choice):
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
    with pipe:
        try:
            model, processor = _load(choice)
            while True:
                request = pipe.recv()
                if request is None:
                    return
                messages, image, temperature, reasoning, compare, stream = request
                if compare:
                    args = (model, processor, messages, image, 0, choice["family"])
                    with model.disable_adapter():
                        base = _generate(*args, limit=160)
                    pipe.send(dict(base=base, adapter=_generate(*args, limit=160)))
                elif stream:
                    _generate_stream(pipe, model, processor, messages, image, temperature,
                                     choice["family"], reasoning, 1024 if reasoning else 512)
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


def _ensure_worker(choice):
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
    return pipe, timer


def answer(choice, messages, image, temperature, reasoning=False, compare=False):
    pipe, timer = _ensure_worker(choice)
    try:
        pipe.send((messages, image, temperature, reasoning, compare, False))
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


def stream_answer(choice, messages, image, temperature, reasoning=False):
    """Yield incremental {'delta': ...} dicts followed by final {'done': True, 'result': ...}."""
    pipe, timer = _ensure_worker(choice)
    completed = False
    try:
        pipe.send((messages, image, temperature, reasoning, False, True))
        while True:
            if not pipe.poll(240):
                raise RuntimeError("The model timed out. Try a shorter question.")
            msg = pipe.recv()
            if "error" in msg:
                raise RuntimeError(msg["error"])
            if msg.get("done"):
                completed = True
                timer.start()
            yield msg
            if completed:
                return
    except (EOFError, OSError) as exc:
        raise RuntimeError("The chat worker stopped. Check available GPU memory and retry.") from exc
    finally:
        if not completed:
            unload()
