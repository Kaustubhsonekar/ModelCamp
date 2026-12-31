<p align="center">
  <a href="https://kaustubhsonekar.github.io/ModelCamp/#lesson/1/1"><img src="web/assets/readme-learn.png" alt="Start learning" width="20%"></a><a href="https://kaustubhsonekar.github.io/ModelCamp/#train"><img src="web/assets/readme-plan.png" alt="Plan a run" width="15%"></a><a href="https://kaustubhsonekar.github.io/ModelCamp/#learn"><img src="web/assets/readme-demo.png" alt="ModelCamp browser demo" width="65%"></a>
</p>

# ModelCamp

Learn and run local LLM fine-tuning on your PC — from your first dataset to a trained adapter and GGUF export, all in one browser workspace.

**[Live demo](https://kaustubhsonekar.github.io/ModelCamp/)** · **[First-run guide](docs/GUIDE.md)** · **[Model catalog](#model-catalog)** · **[Commands](#commands)** · **[Contributing](CONTRIBUTING.md)**

## Features

- **Learn** — 9 interactive modules (27 lessons, quizzes, VRAM & LR calculators).
- **Datasets** — Edit in the browser, upload JSONL, or import samples directly from Hugging Face.
- **Train** — LoRA & 4-bit QLoRA on built-in presets or any Hugging Face text model, with all-linear targets, cosine warmup, token-weighted loss, and best-checkpoint saving.
- **Evaluate & export** — Compare base vs. trained replies, stream chat live across local adapters and Ollama models, or merge and export to Ollama (`Q4_K_M`).

Everything runs locally on `127.0.0.1:8765` with runs saved under `runs/`.

## Quick start on Windows

Requires **Python 3.11** (plus an NVIDIA CUDA GPU with BF16 support for training and local chat).

~~~powershell
git clone https://github.com/Kaustubhsonekar/ModelCamp.git
Set-Location .\ModelCamp
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
~~~

Start ModelCamp:

~~~powershell
Set-Alias modelcamp "$PWD\modelcamp"
modelcamp
~~~

- **Lessons only (no GPU install):** run `py -3.11 .\modelcamp.py` and open [localhost:8765](http://localhost:8765/).
- **Different CUDA driver:** see the [PyTorch installer](https://pytorch.org/get-started/locally/) and [setup guide](docs/GUIDE.md#installation).

## Model catalog

| Model | Inputs | Precision | Est. download |
| --- | --- | --- | ---: |
| [DeepSeek-R1-Distill-Qwen-1.5B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B) | Text | BF16 / NF4 | 3.6 GB |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) | Text + images | NF4 | 9.3 GB |
| [Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct) | Text | NF4 / BF16 | 15.2 GB |
| [DeepSeek-R1-Distill-Qwen-7B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B) | Text | NF4 / BF16 | 15.3 GB |
| [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) | Text | NF4 / BF16 | 16.5 GB |
| [Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B) | Text | NF4 / BF16 | 30.0 GB |

You can also search or load **any Hugging Face text model** (`owner/repo`) directly in **Train** with automatic size and VRAM estimates (set `HF_TOKEN` for gated repos).

## Commands

| Command | Action |
| --- | --- |
| `modelcamp` / `modelcamp start` | Start the local server (with or without opening a browser) |
| `modelcamp train` / `modelcamp chat` | Open Train or Playground |
| `modelcamp status` | Check server, active run, and sharing link |
| `modelcamp public` / `modelcamp public-stop` | Toggle a temporary public chat link |
| `py -3.11 -m engine.export_gguf <run-id> --ollama-name <name> --quant q4_k_m` | Merge an adapter and register GGUF in Ollama |
| `py -3.11 -m unittest discover -s tests -v` | Run unit tests |

> [!WARNING]
> `modelcamp public` creates an unauthenticated Cloudflare Quick Tunnel. Keep private adapters local and stop the tunnel when done.

## Project structure & branches

- [`web/`](web/) — UI & 9-module course · [`engine/`](engine/) — catalog, trainer, GGUF exporter & streaming chat · [`datasets/`](datasets/) — bundled data & metrics · [`docs/`](docs/) — guides & Pages demo · [`tests/`](tests/) — unit tests · [`configs/`](configs/) & [`scripts/`](scripts/) — configs & Windows shortcuts.
- **Branches:** [`test`](https://github.com/Kaustubhsonekar/ModelCamp/tree/test) runs CI for active work; **`main`** holds stable releases and publishes the GitHub Pages demo.

## Licenses

No project-wide software license is selected. Review model cards before redistributing weights or adapters. [SecureCodePairs](datasets/securecodepairs/LICENSE) is MIT-licensed; bundled fonts include notices for [DM Sans](web/assets/OFL.txt) and [Space Grotesk](web/assets/OFL-space.txt).
