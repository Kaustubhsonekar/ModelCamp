"""Train a single ModelCamp run from its validated, local data snapshot."""
import json
import math
import random
import sys
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

from . import model_catalog
import r1


def apply_template(proc, question, family):
    """Build a model-agnostic prompt token sequence across DeepSeek, Qwen, and arbitrary HF models."""
    if family.startswith("deepseek") or "deepseek-r1" in family.lower():
        try:
            return r1.prompt_ids(proc, question), True
        except ValueError:
            pass
    if getattr(proc, "chat_template", None):
        messages = [{"role": "user", "content": question}]
        try:
            text = proc.apply_chat_template(
                messages, add_generation_prompt=True, enable_thinking=False, tokenize=False
            )
        except TypeError:
            text = proc.apply_chat_template(
                messages, add_generation_prompt=True, tokenize=False
            )
        return proc.encode(text, add_special_tokens=False), False
    # Fallback for unaligned / base checkpoints without a chat template.
    text = f"### Instruction:\n{question}\n\n### Response:\n"
    return proc.encode(text, add_special_tokens=True), False


def encode(proc, family, row, folder, limit):
    question, answer = row["question"], row["answer"]
    if family == "qwen":
        import qwen_lab
        picture = folder / row["image"] if row.get("image") else None
        return qwen_lab.encode(proc, question, picture, answer, context=limit)
    prefix, is_r1 = apply_template(proc, question, family)
    if is_r1:
        explanation = row.get("explanation")
        if explanation:
            answer = explanation + "\n</think>\n\n" + answer
        else:
            prefix = prefix + proc.encode("\n</think>\n\n", add_special_tokens=False)
    eos = proc.eos_token_id
    target = proc.encode(answer, add_special_tokens=False) + ([eos] if eos is not None else [])
    if len(prefix) + len(target) > limit:
        raise ValueError(f"Over {limit} tokens. Increase context or shorten the row.")
    ids = prefix + target
    return dict(
        input_ids=torch.tensor([ids], dtype=torch.long),
        attention_mask=torch.ones((1, len(ids)), dtype=torch.long),
        labels=torch.tensor([[-100] * len(prefix) + target], dtype=torch.long),
    )


def target_modules_for(family, scope="all-linear"):
    if family == "qwen":
        if scope == "attention":
            return r".*language_model\.layers\.\d+\.mlp\.(up_proj|down_proj)"
        return r".*language_model\.layers\.\d+\.(mlp\.(gate_proj|up_proj|down_proj)|self_attn\.(q_proj|k_proj|v_proj|o_proj))"
    if scope == "attention":
        return ["q_proj", "k_proj", "v_proj", "o_proj"]
    return "all-linear"


def build_adapter(job):
    model = model_catalog.load_base(job["model"], job["precision"], job["cached"])
    model.config.use_cache = False
    if job["precision"] == "nf4":
        model = prepare_model_for_kbit_training(
            model,
            use_gradient_checkpointing=True,
            gradient_checkpointing_kwargs={"use_reentrant": False},
        )
    else:
        model.requires_grad_(False)
        if hasattr(model, "enable_input_require_grads"):
            model.enable_input_require_grads()
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    targets = target_modules_for(job["model"], job.get("target_scope", "all-linear"))
    config = LoraConfig(
        task_type="CAUSAL_LM",
        r=job["rank"],
        lora_alpha=job["alpha"],
        lora_dropout=0.05,
        target_modules=targets,
    )
    return get_peft_model(model, config)


def build_scheduler(optimizer, total_steps, mode="cosine"):
    if mode != "cosine" or total_steps <= 1:
        return torch.optim.lr_scheduler.LambdaLR(optimizer, lambda _: 1.0)
    warmup = max(1, int(round(total_steps * 0.1)))

    def lr_lambda(step):
        if step < warmup:
            return float(step + 1) / float(warmup)
        progress = float(step - warmup) / float(max(1, total_steps - warmup))
        return max(0.05, 0.5 * (1.0 + math.cos(math.pi * progress)))

    return torch.optim.lr_scheduler.LambdaLR(optimizer, lr_lambda)


def target_token_count(batch_dict):
    labels = batch_dict["labels"]
    # Causal LM shifts labels left by 1 internally.
    return max(1, int((labels[:, 1:] != -100).sum().item()))


def run(folder):
    job = json.loads((folder / "status.json").read_text(encoding="utf-8"))
    family = job["model"]
    rng = random.Random(42)
    torch.manual_seed(42)
    print("Checking templates and sequence lengths...")
    proc = model_catalog.tokenizer_for(family, job["cached"])

    def encode_row(row):
        return encode(proc, family, row, folder, job["context"])

    def read(name):
        items = []
        for n, line in enumerate((folder / name).read_text(encoding="utf-8").splitlines(), 1):
            row = json.loads(line)
            try:
                encoded = encode_row(row)
            except ValueError as exc:
                raise ValueError(f"{name} row {n}. {exc}") from exc
            # Cache text batches in RAM to avoid re-tokenizing every epoch; keep image rows lazy to cap RAM.
            items.append((row, None if row.get("image") else encoded))
        return items

    rows = read("data.jsonl")
    held = read("validation.jsonl") if job["held"] else []
    print("Loading " + model_catalog.display_name_for_key(family) + (" from disk..." if job["cached"] else " from Hugging Face..."))
    model = build_adapter(job)
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=job["lr"])
    step_size = job["accum"]
    total_steps = math.ceil(len(rows) / step_size) * job["epochs"]
    scheduler = build_scheduler(opt, total_steps, job.get("scheduler", "cosine"))

    def get_batch(item):
        row, cached_batch = item
        return cached_batch if cached_batch is not None else encode_row(row)

    def loss_for(item):
        b = get_batch(item)
        tokens = target_token_count(b)
        inputs = {k: v.to("cuda") for k, v in b.items()}
        with torch.autocast("cuda", dtype=torch.bfloat16):
            loss = model(**inputs, use_cache=False).loss
        if not torch.isfinite(loss):
            raise RuntimeError("Nonfinite loss. Try a lower learning rate.")
        return loss, tokens

    @torch.no_grad()
    def evaluate(epoch):
        if not held:
            return None
        print("Checking validation loss " + ("after epoch " + str(epoch) if epoch else "on the base model"))
        model.eval()
        weighted_sum = 0.0
        total_tokens = 0
        for item in held:
            loss, tokens = loss_for(item)
            weighted_sum += loss.item() * tokens
            total_tokens += tokens
        score = weighted_sum / max(1, total_tokens)
        print(f"VALIDATION {epoch} {score:.6f}")
        return score

    best_val = None
    best_state = None
    if held:
        with model.disable_adapter():
            evaluate(0)
    for epoch in range(job["epochs"]):
        model.train()
        rng.shuffle(rows)
        for start in range(0, len(rows), step_size):
            group = rows[start:start + step_size]
            opt.zero_grad(set_to_none=True)
            group_batches = [(item, target_token_count(get_batch(item))) for item in group]
            total_group_tokens = sum(t for _, t in group_batches)
            weighted_loss = 0.0
            for item, tokens in group_batches:
                loss, _ = loss_for(item)
                weight = tokens / max(1, total_group_tokens)
                (loss * weight).backward()
                weighted_loss += loss.item() * weight
            torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            opt.step()
            scheduler.step()
            done = epoch * len(rows) + start + len(group)
            print(f"{done}/{job['total']} mean loss {weighted_loss:.6f}")
        val_score = evaluate(epoch + 1)
        if val_score is not None and (best_val is None or val_score < best_val):
            best_val = val_score
            best_state = {name: p.detach().cpu().clone() for name, p in model.named_parameters() if p.requires_grad}
    if best_state is not None:
        print(f"Restoring best validation checkpoint (loss {best_val:.6f})...")
        with torch.no_grad():
            for name, p in model.named_parameters():
                if name in best_state:
                    p.copy_(best_state[name].to(p.device))
    print("Saving adapter...")
    out = folder / "adapter"
    out.mkdir(exist_ok=False)
    model.save_pretrained(str(out), save_embedding_layers=False)


if __name__ == "__main__":
    try:
        run(Path(sys.argv[1]))
    except torch.cuda.OutOfMemoryError:
        raise SystemExit("GPU memory exhausted. Reduce context or rank, close other GPU apps, or choose a smaller base.")
