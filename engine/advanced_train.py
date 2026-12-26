"""Train a single ModelCamp run from its validated, local data snapshot."""
import json
import random
import sys
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model

from . import model_catalog
import r1


def encode(proc, family, row, folder, limit):
    question, answer = row["question"], row["answer"]
    if family == "qwen":
        import qwen_lab
        picture = folder / row["image"] if row.get("image") else None
        return qwen_lab.encode(proc, question, picture, answer, context=limit)
    if family.startswith("deepseek"):
        prefix = r1.prompt_ids(proc, question)
        explanation = row.get("explanation")
        if explanation:
            answer = explanation + "\n</think>\n\n" + answer
        else:
            prefix += proc.encode("\n</think>\n\n", add_special_tokens=False)
    else:
        text = proc.apply_chat_template([{"role": "user", "content": question}],
            add_generation_prompt=True, enable_thinking=False, tokenize=False)
        prefix = proc.encode(text, add_special_tokens=False)
    target = proc.encode(answer, add_special_tokens=False) + [proc.eos_token_id]
    if len(prefix) + len(target) > limit:
        raise ValueError(f"Over {limit} tokens. Increase context or shorten the row.")
    return dict(input_ids=torch.tensor([prefix + target]), labels=torch.tensor([[-100] * len(prefix) + target]))


def build_adapter(job):
    model = model_catalog.load_base(job["model"], job["precision"], job["cached"])
    model.config.use_cache = False
    # Preserve frozen embedding and output weights in BF16 on the 12 GB card.
    model.requires_grad_(False)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    targets = (r".*language_model\.layers\.\d+\.mlp\.(up_proj|down_proj)" if job["model"] == "qwen"
               else ["q_proj", "k_proj", "v_proj", "o_proj"])
    config = LoraConfig(task_type="CAUSAL_LM", r=job["rank"], lora_alpha=job["alpha"],
                        lora_dropout=0.05, target_modules=targets)
    return get_peft_model(model, config)


def run(folder):
    job = json.loads((folder / "status.json").read_text(encoding="utf-8"))
    family = job["model"]
    rng = random.Random(42)
    torch.manual_seed(42)
    print("Checking templates and sequence lengths...")
    proc = model_catalog.tokenizer_for(family, job["cached"])

    def batch(row):
        return encode(proc, family, row, folder, job["context"])

    def read(name):
        rows = []
        for n, line in enumerate((folder / name).read_text(encoding="utf-8").splitlines(), 1):
            row = json.loads(line)
            try:
                batch(row)
            except ValueError as exc:
                raise ValueError(f"{name} row {n}. {exc}") from exc
            rows.append(row)
        return rows

    rows = read("data.jsonl")
    held = read("validation.jsonl") if job["held"] else []
    print("Loading " + model_catalog.MODELS[family][1] + (" from disk..." if job["cached"] else " from Hugging Face..."))
    model = build_adapter(job)
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=job["lr"])

    def loss_for(row):
        inputs = {k: v.to("cuda") for k, v in batch(row).items()}
        with torch.autocast("cuda", dtype=torch.bfloat16):
            loss = model(**inputs, use_cache=False).loss
        if not torch.isfinite(loss):
            raise RuntimeError("Nonfinite loss. Try a lower learning rate.")
        return loss

    @torch.no_grad()
    def evaluate(epoch):
        if held:
            print("Checking validation loss " + ("after epoch " + str(epoch) if epoch else "on the base model"))
            model.eval()
            score = sum(loss_for(row).item() for row in held) / len(held)
            print(f"VALIDATION {epoch} {score:.6f}")

    if held:
        with model.disable_adapter():
            evaluate(0)
    step_size = job["accum"]
    for epoch in range(job["epochs"]):
        model.train()
        rng.shuffle(rows)
        for start in range(0, len(rows), step_size):
            group = rows[start:start + step_size]
            opt.zero_grad(set_to_none=True)
            total = 0.0
            for row in group:
                loss = loss_for(row)
                (loss / len(group)).backward()
                total += loss.item()
            torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            opt.step()
            done = epoch * len(rows) + start + len(group)
            print(f"{done}/{job['total']} mean loss {total / len(group):.6f}")
        evaluate(epoch + 1)
    print("Saving adapter...")
    out = folder / "adapter"
    out.mkdir(exist_ok=False)
    model.save_pretrained(str(out), save_embedding_layers=False)


if __name__ == "__main__":
    try:
        run(Path(sys.argv[1]))
    except torch.cuda.OutOfMemoryError:
        raise SystemExit("GPU memory exhausted. Reduce context or rank, close other GPU apps, or choose a smaller base.")
