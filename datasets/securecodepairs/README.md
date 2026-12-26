# SecureCodePairs remediation examples

Adapted from [İsmail Taşdelen's SecureCodePairs 1.2.0](https://huggingface.co/datasets/ismailtasdelen/SecureCodePairs/tree/e3cddcbd47ab944b33a23f480d1c0dffe5b76a17) under the [MIT license](LICENSE). Only the 311 records in the default training split are included. Keep the upstream validation and test splits separate for evaluation.

Each question supplies a reported issue and asks for its impact and a fix. The question uses the language, framework and description. The explanation uses the root cause. The answer combines the impact and fix. The source ID links the row to its upstream record. Code snippets, patches and attack scenarios are omitted. These are brief remediation summaries. Some fixes are terse and need review against the actual application.

Run from the project root with the training dependencies installed. This creates a new LoRA adapter for the original DeepSeek-R1-Distill-Qwen-1.5B checkpoint.

```powershell
.\.venv\Scripts\python.exe .\r1.py --train .\datasets\securecodepairs\remediation.jsonl --out .\remediation-lora
```

To train against a local merged checkpoint, add `--model .\deepseek-modified` and use the same checkpoint when loading that adapter.
