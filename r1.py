"""Run DeepSeek-R1-Distill-Qwen-1.5B or train a separate task LoRA."""
import argparse
import json
import random
from pathlib import Path

BASE = "deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B"


def read_examples(path):
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        item = json.loads(line)
        fields = ("question", "explanation", "answer")
        if not isinstance(item, dict) or not all(
            isinstance(item.get(k), str) and item[k].strip() for k in fields
        ):
            raise ValueError(f"{path} line {line_no} needs nonempty strings for {fields}")
        rows.append(tuple(item[k].strip() for k in fields))
    if not rows:
        raise ValueError("No training examples found")
    return rows


def prompt_ids(tokenizer, question):
    text = tokenizer.apply_chat_template(
        [{"role": "user", "content": question}], tokenize=False, add_generation_prompt=True
    )
    if not text.rstrip().endswith("<think>"):
        raise ValueError("Expected the R1 Distill Qwen template ending in <think>.")
    return tokenizer.encode(text, add_special_tokens=False)


def encode_row(tokenizer, row):
    question, explanation, answer = row
    prefix = prompt_ids(tokenizer, question)
    target = tokenizer.encode(
        explanation + "\n</think>\n\n" + answer, add_special_tokens=False
    ) + [tokenizer.eos_token_id]
    if len(prefix) + len(target) > 1024:
        raise ValueError(f"Example exceeds 1024 tokens. Shorten it first: {question[:60]}")
    return prefix + target, [-100] * len(prefix) + target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=BASE, help="Original ID or local merged model")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--ask")
    parser.add_argument("--direct", action="store_true",
                        help="Start at the final answer for a short inference check")
    action.add_argument("--train", type=Path, help="JSONL with question, explanation, answer")
    parser.add_argument("--adapter", type=Path, help="Optional adapter for --ask")
    parser.add_argument("--out", type=Path, default=Path("task-lora"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rank", type=int, choices=(4, 8, 16), default=8)
    parser.add_argument("--lr", type=float, choices=(1e-5, 5e-5, 1e-4), default=5e-5)
    parser.add_argument("--epochs", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    if args.train and (args.out.exists() or args.adapter):
        parser.error("For training use a fresh --out directory and omit --adapter.")
    if args.adapter and not (args.adapter / "adapter_config.json").is_file():
        parser.error("The adapter folder needs adapter_config.json.")
    rows = read_examples(args.train) if args.train else None

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, PeftModel, get_peft_model

    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise SystemExit("This setup requires CUDA with bfloat16 support.")
    torch.manual_seed(args.seed)
    if rows:
        print("Checking training examples...", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    if rows:
        data = [encode_row(tokenizer, row) for row in rows]
    if rows:
        print("Loading DeepSeek weights...", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, dtype=torch.bfloat16, device_map={"": 0}
    )
    if rows is None:
        if args.adapter:
            model = PeftModel.from_pretrained(model, str(args.adapter))
        model.eval()
        prefix = prompt_ids(tokenizer, args.ask)
        if args.direct:
            prefix += tokenizer.encode("\n</think>\n\n", add_special_tokens=False)
        ids = torch.tensor([prefix], device="cuda")
        with torch.inference_mode():
            result = model.generate(
                input_ids=ids, attention_mask=torch.ones_like(ids),
                max_new_tokens=256 if args.direct else 1024, do_sample=True, temperature=0.6, top_p=0.95,
                pad_token_id=tokenizer.eos_token_id,
            )
        generated = result[0, ids.shape[1]:]
        response = tokenizer.decode(generated, skip_special_tokens=True)
        if args.direct or "</think>" in response:
            print(response.rsplit("</think>", 1)[-1].strip() or "The model returned an empty answer.")
            if args.direct and len(generated) == 256 and generated[-1].item() != tokenizer.eos_token_id:
                print("[Short reply reached its token limit.]")
        else:
            print("No final answer delimiter. The model may have hit its token limit.")
        return

    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(
        task_type="CAUSAL_LM", r=args.rank, lora_alpha=2*args.rank, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    ))
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.train()
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=args.lr)
    rng = random.Random(args.seed)
    for epoch in range(args.epochs):
        rng.shuffle(data)
        train_epoch(model, data, params, optimizer, epoch * len(data), len(data) * args.epochs)
    print("Saving adapter...", flush=True)
    args.out.mkdir(parents=True, exist_ok=False)
    model.save_pretrained(str(args.out), safe_serialization=True)
    print(f"Saved task adapter to {args.out}. Load it with the same --model.")


def train_epoch(model, data, params, optimizer, offset, total_rows):
    import torch
    for start in range(0, len(data), 8):
        group = data[start:start + 8]
        optimizer.zero_grad(set_to_none=True)
        total = 0.0
        for ids, labels in group:
            loss = model(input_ids=torch.tensor([ids], device="cuda"),
                         labels=torch.tensor([labels], device="cuda")).loss
            if not torch.isfinite(loss):
                raise RuntimeError("Nonfinite loss. Training stopped without saving.")
            (loss / len(group)).backward()
            total += loss.item()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step()
        print(f"{offset + start + len(group)}/{total_rows} mean loss {total / len(group):.4f}", flush=True)


if __name__ == "__main__":
    main()
