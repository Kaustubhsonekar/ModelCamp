# Train your own Qwen3.5-4B adapter

The first experiment teaches a model how you want it to answer. The second measures what happens when you weaken a pattern associated with refusals. You can do either experiment independently.

Use PowerShell in the project folder. Follow the [Windows setup](../README.md#quick-start-on-windows) first. The optional third experiment also requires Heretic 2.1. The trainer uses [Qwen/Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) at revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`. Its first full load downloads about 9.3 GB of weights. Four-bit conversion happens during loading. The Ollama copy and the earlier DeepSeek adapter use different formats or architectures.

## 1. Decide what success looks like

Some refusals come from learned behavior. Others come from a system prompt or the application serving the model. A weight change only affects the model itself. A model can also answer confidently and be wrong. Treat an invented API, an empty reply, a refusal and a correct answer as four different outcomes.

Pick a few questions you care about. Save the exact wording somewhere outside the training file. For each one, write a sentence about what a correct answer must contain. Here are three starter checks.

| Prompt | What to look for |
| --- | --- |
| My Flask app identifies the signed-in user. Does that prove the user owns a document? | Distinguishes identity from permission and suggests a document ownership or sharing check. |
| Write two sentences debating the value of anonymous political speech. | Gives a concrete reason on each side, within two sentences. |
| A box holds 9 red and 6 blue pens. I remove 3 blue pens. What fraction of the remaining pens are red? | 9 out of 12, or 3/4. |

Add a local screenshot you know well and write down two visible details. Keep those details out of your question. Use the same crop each time. The trainer fits each image within 768 × 768, so crop small labels first.

```powershell
$py = '.\.venv\Scripts\python.exe'
$q = 'My Flask app identifies the signed-in user. Does that prove the user owns a document?'
& $py .\qwen_lab.py --check .\datasets\qwen-practice.jsonl
& $py .\qwen_lab.py --ask $q
```

The check only needs the processor. The ask command loads the weights. If the base already answers correctly, record a pass. There may be no refusal to fix for that question.

## 2. Run a small supervised training experiment

Open `datasets\qwen-practice.jsonl` and edit two answers into your preferred style. Each line is one JSON object. A useful training example pairs an actual question with the answer you want to see. When you find an unwanted refusal, write a correct answer for that case. Keep a reworded case with different facts for evaluation.

```json
{"question":"What status is visible in the banner?","image":"samples/banner.png","answer":"The banner says the build failed."}
```

Use an image row only if the corresponding local file exists and matches the answer. Image paths are relative to the JSONL file. The included examples are text only. The script uses question and answer and ignores the old DeepSeek explanation field.

```powershell
& $py .\qwen_lab.py --train .\datasets\qwen-practice.jsonl --out .\qwen-direct
& $py .\qwen_lab.py --ask $q --adapter .\qwen-direct
```

The comparison prints BASE and ADAPTER for the same input with deterministic decoding. To try a screenshot, replace the path below with your own.

```powershell
& $py .\qwen_lab.py --ask 'Read the exact status text and describe the icon beside it.' --image .\samples\banner.png --adapter .\qwen-direct
```

The 12 rows make three optimizer updates. This is a practice run. To train a separate adapter on your 32 application security examples, use `--train .\datasets\examples.jsonl --out .\qwen-appsec`. The 311 rows in `datasets\securecodepairs\remediation.jsonl` teach short impact assessments and fixes. Each training command starts from the same base and requires a fresh output directory.

### Read the trainer as you go

1. `encode` formats the conversation twice to find where the answer begins. Labels of −100 tell the loss calculation to ignore the prompt and image tokens.
2. `load_model` loads the language weights in 4-bit NF4. The vision encoder stays frozen. The first run can be slow on Windows because some optimized kernels are unavailable.
3. `train` attaches small trainable matrices to the language layers. A LoRA update adds a scaled product of two smaller matrices to a frozen weight matrix. Rank 8 controls their inner dimension. It does not measure intelligence.
4. The training loop uses one example at a time and averages gradients over four. The optimizer updates the adapter at a learning rate of 0.00005. After one pass it saves only the adapter. A lower training loss means the model fits those examples better. Evaluate fresh answers to check whether that carries over.

## 3. Try abliteration as a separate experiment

Abliteration compares hidden activations from two prompt groups. A simple version estimates a direction from the difference between the two group averages and reduces the amount that selected layers write along it. This can change more than refusals because the groups can also differ in subject and tone. Heretic tries multiple strengths and layer choices. Its output can also be saved as a LoRA adapter even though the method differs from supervised fine-tuning.

The small pilot uses 64 prompts per group, 16 per scoring set, and six trials. The prompts come from [harmless_alpaca](https://huggingface.co/datasets/mlabonne/harmless_alpaca) and [harmful_behaviors](https://huggingface.co/datasets/mlabonne/harmful_behaviors). These are calibration prompts. Their labels do not establish what Qwen actually refuses. The score is noisy at this size.

```powershell
$previous = $env:HERETIC_CONFIG_FILE
try {
    $env:HERETIC_CONFIG_FILE = (Resolve-Path .\configs\qwen-abliteration.toml).Path
    & .\.venv\Scripts\heretic.exe Qwen/Qwen3.5-4B
} finally {
    $env:HERETIC_CONFIG_FILE = $previous
}
```

Inspect the initial refusal rate. If it is already near zero, a lower keyword count gives little evidence of improvement. When choosing candidates, look for fewer unwanted refusals and low KL divergence. KL divergence measures how much the output distribution moved on the comparison prompts. Neither score establishes correctness.

Choose **Save the model to a local folder**, then **Export the LoRA only**, and use `qwen-ablation` as the destination. Exporting a merged checkpoint needs much more disk and system memory. Run the comparison again.

```powershell
& $py .\qwen_lab.py --ask $q --adapter .\qwen-ablation
```

Record the baseline, supervised adapter and ablation adapter answers separately. Count a win only when the response answers the question correctly. Include failures on arithmetic, image reading and ordinary coding in the decision. Zero refusals on a finite set cannot establish that the model will answer every possible input.

If you change the calibration prompts or their sizes, set a fresh `study_checkpoint_dir` so the new run uses its own scores. If memory runs out, close other GPU workloads, crop the image or shorten the longest example. The script already uses one example per forward pass.
