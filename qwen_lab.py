"""Train a small Qwen3.5 vision-language adapter or compare one with its base."""
import argparse
import json
import random
from pathlib import Path

import torch
from PIL import Image, ImageOps
from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig
from engine.model_catalog import MODELS, VISION_REV

BASE = MODELS["qwen"][1]
REVISION = VISION_REV


def encode(processor, question, image=None, answer=None, context=1024):
    content = []
    if image:
        with Image.open(image) as src:
            picture = ImageOps.exif_transpose(src).convert("RGB")
        picture.thumbnail((768, 768))
        content.append({"type": "image", "image": picture})
    content.append({"type": "text", "text": question})
    chat = [{"role": "user", "content": content}]

    def render(generation):
        return processor.apply_chat_template(
            chat, add_generation_prompt=generation, enable_thinking=False,
            tokenize=True, return_dict=True, return_tensors="pt",
        )

    prompt = render(True)
    if answer is None:
        return prompt
    chat.append({"role": "assistant", "content": [{"type": "text", "text": answer}]})
    batch = render(False)
    boundary = prompt["input_ids"].shape[1]
    if not torch.equal(batch["input_ids"][:, :boundary], prompt["input_ids"]):
        raise ValueError("The training and inference templates disagree at the answer boundary.")
    if batch["input_ids"].shape[1] > context:
        raise ValueError(f"Over {context} tokens. Shorten the text or crop the image.")
    # Only the assistant's answer and end marker contribute to the loss.
    labels = batch["input_ids"].clone()
    labels[:, :boundary] = -100
    if labels[0, -1].item() != processor.tokenizer.eos_token_id:
        labels[:, -1] = -100  # Qwen appends a newline after the end marker.
    batch["labels"] = labels
    return batch


def examples(path):
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not all(isinstance(row.get(k), str) and row[k].strip() for k in ("question", "answer")):
            raise ValueError(f"{path}:{line_no} needs a question and an answer")
        image = path.parent / row["image"] if row.get("image") else None
        rows.append((row["question"].strip(), image, row["answer"].strip()))
    if not rows:
        raise ValueError("No training examples found.")
    return rows


def load_model(offline=False):
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise SystemExit("This lab requires a CUDA GPU with BF16 support.")
    quant = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16,
        llm_int8_skip_modules=["visual", "lm_head"],
    )
    return AutoModelForImageTextToText.from_pretrained(
        BASE, revision=REVISION, dtype=torch.bfloat16, device_map={"": 0},
        quantization_config=quant, local_files_only=offline,
    )


def train(model, processor, rows, out, rank=8, lr=5e-5, epochs=1):
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

    model = prepare_model_for_kbit_training(
        model, activation_checkpointing_kwargs={"use_reentrant": False}
    )
    # Adapt the language MLPs in both linear-attention and full-attention layers.
    config = LoraConfig(
        task_type="CAUSAL_LM", r=rank, lora_alpha=2*rank, lora_dropout=0.05,
        target_modules=r".*language_model\.layers\.\d+\.mlp\.(up_proj|down_proj)",
    )
    model = get_peft_model(model, config)
    model.train()
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr)
    rng = random.Random(42)
    for epoch in range(epochs):
        rng.shuffle(rows)
        train_epoch(model, processor, rows, params, opt, epoch, epochs)
    print("Saving adapter...", flush=True)
    out.mkdir(parents=True, exist_ok=False)
    model.save_pretrained(str(out), save_embedding_layers=False)
    print(f"Adapter saved in {out}")


def train_epoch(model, processor, rows, params, opt, epoch, epochs):
    for start in range(0, len(rows), 4):
        group = rows[start:start + 4]
        opt.zero_grad(set_to_none=True)
        total = 0.0
        for row in group:
            batch = encode(processor, *row).to("cuda")
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss = model(**batch, use_cache=False).loss
            if not torch.isfinite(loss):
                raise RuntimeError("Nonfinite training loss.")
            (loss / len(group)).backward()
            total += loss.item()
        torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
        opt.step()
        print(f"{epoch*len(rows)+start+len(group)}/{epochs*len(rows)}  loss {total / len(group):.3f}", flush=True)


@torch.inference_mode()
def reply(model, processor, inputs):
    model.eval()
    stop = model.generation_config.eos_token_id
    stops = stop if isinstance(stop, list) else [stop]
    eos = sorted({s for s in [*stops, processor.tokenizer.eos_token_id] if s is not None})
    output = model.generate(**inputs, do_sample=False, max_new_tokens=256, eos_token_id=eos)
    new_ids = output[0, inputs["input_ids"].shape[1]:]
    return processor.tokenizer.decode(new_ids, skip_special_tokens=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", type=Path, help="Check data with the processor only")
    action.add_argument("--train", type=Path, help="QLoRA on a JSONL file")
    parser.add_argument("--rank", type=int, choices=(4, 8, 16), default=8)
    parser.add_argument("--lr", type=float, choices=(1e-5, 5e-5, 1e-4), default=5e-5)
    parser.add_argument("--epochs", type=int, choices=(1, 2, 3), default=1)
    action.add_argument("--ask", help="Ask the base, optionally comparing an adapter")
    parser.add_argument("--image", type=Path)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--out", type=Path, default=Path("qwen-direct"))
    args = parser.parse_args()
    if (args.image or args.adapter) and not args.ask:
        parser.error("Use --image or --adapter with --ask.")
    if args.train and args.out.exists():
        parser.error("Choose a new --out folder to preserve the previous run.")
    if args.adapter:
        cfg = json.loads((args.adapter / "adapter_config.json").read_text(encoding="utf-8"))
        if cfg.get("base_model_name_or_path") != BASE:
            parser.error(f"Expected an adapter for {BASE}.")
    torch.manual_seed(42)
    processor = AutoProcessor.from_pretrained(BASE, revision=REVISION)
    if args.check or args.train:
        rows = examples(args.check or args.train)
        sizes = [encode(processor, *row)["input_ids"].shape[1] for row in rows]
        print(f"{len(rows)} examples, {sum(bool(r[1]) for r in rows)} with images, "
              f"{min(sizes)} to {max(sizes)} tokens.", flush=True)
        if args.train:
            print("Loading Qwen weights (first run downloads about 9.3 GB)...", flush=True)
            train(load_model(), processor, rows, args.out, args.rank, args.lr, args.epochs)
        return
    batch = encode(processor, args.ask, args.image).to("cuda")
    model = load_model()
    print("BASE\n" + reply(model, processor, batch), flush=True)
    if args.adapter:
        from peft import PeftModel
        adapted = PeftModel.from_pretrained(model, str(args.adapter))
        print("\nADAPTER\n" + reply(adapted, processor, batch))


if __name__ == "__main__":
    main()
