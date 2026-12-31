<p align="center">
  <a href="https://kaustubhsonekar.github.io/ModelCamp/#lesson/1/1"><img src="web/assets/readme-learn.png" alt="Start learning" width="20%"></a><a href="https://kaustubhsonekar.github.io/ModelCamp/#train"><img src="web/assets/readme-plan.png" alt="Plan a run" width="15%"></a><a href="https://kaustubhsonekar.github.io/ModelCamp/#learn"><img src="web/assets/readme-demo.png" alt="ModelCamp browser demo" width="65%"></a>
</p>

# ModelCamp

Learn to fine-tune a language model on your Windows PC. Start with a few examples, train a small adapter, then ask the original and trained models the same question side by side.

**[Start learning](https://kaustubhsonekar.github.io/ModelCamp/#lesson/1/1)** · **[Plan a run](https://kaustubhsonekar.github.io/ModelCamp/#train)** · [First-run guide](docs/GUIDE.md) · [Model catalog](#model-catalog) · [Command reference](#command-reference) · [Contributing](CONTRIBUTING.md)

In the browser demo, explore **27 lessons across nine modules**, edit or upload JSONL datasets, plan runs, and browse [sample answers](https://kaustubhsonekar.github.io/ModelCamp/#playground). Your edits and notes stay in the browser. Install ModelCamp locally for GPU training, Hugging Face imports, GGUF export, and live streaming chat.

## What you can do

- **Learn** through nine interactive modules (27 lessons with quizzes, VRAM/LR calculators, and practice datasets) covering LoRA/QLoRA, Hugging Face Hub discovery, coding & reasoning tuning, and GGUF serving.
- **Prepare examples** in the browser, upload JSONL (`question/answer`, Alpaca `instruction/output`, or ShareGPT/OpenAI `messages`), import samples directly from Hugging Face datasets, or attach images for Qwen3.5.
- **Train** a LoRA or 4-bit QLoRA adapter on built-in presets or any open-source Hugging Face text model with all-linear targeting, cosine LR warmup, token-weighted loss, and automatic best validation checkpoint saving.
- **Evaluate, stream & export**: compare the adapter against the base model on a fresh question, stream replies live in the Playground across local PyTorch adapters and all installed Ollama models, or merge and export to Ollama GGUF (`Q4_K_M`) in one click.

The server listens on `127.0.0.1:8765`. Training uses your GPU. Base weights stay in the Hugging Face cache, and each run saves its own data, settings, logs, and adapter under `runs/`.

## Quick start on Windows

### Clone from GitHub

Install [Git for Windows](https://git-scm.com/download/win). Open PowerShell in the folder where you keep projects.

~~~powershell
git clone https://github.com/Kaustubhsonekar/ModelCamp.git
Set-Location .\ModelCamp
Set-Alias modelcamp "$PWD\modelcamp"
modelcamp help
~~~

The alias points to this checkout for the current PowerShell session. If you already cloned the project, open PowerShell in the project folder and run just the last two lines. In Windows Command Prompt, `modelcamp help` works directly from the project folder.

**Just exploring the lessons?** With Python 3.11 installed, run `py -3.11 .\modelcamp.py`. Open [ModelCamp](http://localhost:8765/) and press **Ctrl+C** in the terminal when finished.

**For training and adapter chat**, use Python 3.11, an NVIDIA GPU with CUDA and BF16 support, and a compatible driver. The first model download needs internet access. DeepSeek 1.5B has completed training on an RTX 3060 with 12 GB of VRAM. The larger catalog entries have yet to complete a training run on that machine.

### 1. Set up Python

From the folder containing [modelcamp.py](modelcamp.py), create the environment used by the training worker.

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m ensurepip --upgrade
.\.venv\Scripts\python.exe -m pip install --upgrade pip
~~~

The commands below match the CUDA 12.8 environment used here. For a different driver, use the [PyTorch installer](https://pytorch.org/get-started/locally/) to choose a compatible CUDA build of `torch` and `torchvision`. Run its install command with `.\.venv\Scripts\python.exe -m pip`.

~~~powershell
.\.venv\Scripts\python.exe -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
.\.venv\Scripts\python.exe -c "import torch; print('CUDA and BF16 ready:', torch.cuda.is_available() and torch.cuda.is_bf16_supported())"
~~~

Check for `CUDA and BF16 ready: True` before training. See the [setup guide](docs/GUIDE.md#installation) for driver, cache, and environment checks.

### 2. Start ModelCamp

After setup, use the same PowerShell window. In a new window, open the `ModelCamp` folder and run `Set-Alias modelcamp "$PWD\modelcamp"` first.

~~~powershell
modelcamp
modelcamp status
~~~

The first command starts the server in the background and opens [localhost:8765](http://localhost:8765/). The second should report `Local ModelCamp: running`. You can also double-click [Open-ModelCamp.cmd](scripts/Open-ModelCamp.cmd) in File Explorer.

### 3. Train your first adapter

1. Open [Train](http://localhost:8765/#train). Select **DeepSeek R1 · 1.5B**, **BF16 · LoRA**, and **Application security**.
2. Keep **1,024 tokens**, **rank 8**, **Auto ×2**, **0.00005** learning rate, **1 epoch**, **8 rows per step**, **10% validation**, **All linear (attn + MLP)**, and **Cosine + warmup**. Leave the dataset mix empty.
3. Confirm the estimate of **29 training rows, 3 validation rows, and 4 optimizer steps** for the unedited dataset. Click **Start training**.
4. Once the run completes, use **Compare answers** with a new question, click **Chat with this model** to stream replies in the [Playground](http://localhost:8765/#playground), or use **Merge & Export to Ollama (Q4_K_M)** to register a quantized GGUF build in Ollama.

Use [your own JSONL](docs/GUIDE.md#prepare-your-data) or click **Import dataset** in [Datasets](http://localhost:8765/#datasets) to upload JSONL or fetch a sample from Hugging Face. Each JSONL line contains one example.

~~~json
{"question":"What does HTTP 403 mean?","answer":"The server understood the request but denied access."}
~~~

## Model catalog

| Checkpoint and model card | Inputs | Base precision | Estimated download |
| --- | --- | --- | ---: |
| [DeepSeek-R1-Distill-Qwen-1.5B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B) | Text | BF16 or NF4 | 3.6 GB |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) | Text and images | NF4 | 9.3 GB |
| [Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct) | Text | NF4 or BF16 | 15.2 GB |
| [DeepSeek-R1-Distill-Qwen-7B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B) | Text | NF4 or BF16 | 15.3 GB |
| [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) | Text | NF4 or BF16 | 16.5 GB |
| [Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B) | Text | NF4 or BF16 | 30.0 GB |

**Any Hugging Face text model:** Open **Load any Hugging Face open-source model** on the [Train](http://localhost:8765/#train) tab to search the Hub or inspect any `owner/repo` checkpoint. [The catalog](engine/model_catalog.py) estimates download size, BF16 vs. 4-bit NF4 VRAM, and checks for download size plus 2 GB of free disk space. Set `HF_TOKEN` in your environment for gated repositories. GPU memory needs also depend on context length, images, and rank; Qwen3-14B and 7B+ BF16 runs can exceed a 12 GB card.

## Command reference

Use these commands in Command Prompt from the project folder, or in PowerShell with the [session alias](#clone-from-github). Neither option changes PATH.

| Command | Action |
| --- | --- |
| `modelcamp` | Start the server and open the site |
| `modelcamp start` | Start the server without opening a browser |
| `modelcamp train` | Open training settings |
| `modelcamp chat` | Open the Playground |
| `modelcamp status` | Check the server, active run, and public link |
| `modelcamp public` | Create or show a temporary public chat link |
| `modelcamp public-stop` | Turn off sharing and keep the local server running |
| `modelcamp help` | List commands |
| `py -3.11 -m engine.export_gguf <run-id> --ollama-name <name> --quant q4_k_m` | Merge a saved LoRA adapter and register a GGUF model in Ollama |
| `py -3.11 -m unittest discover -s tests -v` | Run the automated unit test suite |

> [!WARNING]
> [Mobile sharing](docs/GUIDE.md#mobile-access) uses an unauthenticated Cloudflare Quick Tunnel. Anyone with the URL can chat with available models and use your GPU. Keep sensitive adapters private and close the tunnel when finished. Keep port 8765 on loopback.

## Repository layout

| Folder | Contents |
| --- | --- |
| [web/](web/) | Browser interface, 9-module interactive course, and artwork |
| [engine/](engine/) | Model catalog, HF Hub discovery, LoRA/QLoRA trainer, GGUF exporter, and streaming chat |
| [datasets/](datasets/) | Course examples, dataset license, and historical metrics |
| [configs/](configs/) | Optional experiment configurations |
| [docs/](docs/) | Guides and GitHub Pages demo source |
| [tests/](tests/) | Unit tests for catalog, dataset parsing, validation splits, export, and streaming |
| [scripts/](scripts/) | Windows shortcuts for opening and sharing the local site |

The `modelcamp` launcher and Python entry points stay at the project root. Generated `runs/` folders are excluded from Git.

### Branch workflow

- **`test`** — Active development and staging branch. Pushes run automated checks via [Test ModelCamp](.github/workflows/ci.yml) without changing the live demo.
- **`main`** — Finalized stable releases. Merges to `main` run CI and automatically publish the GitHub Pages demo via [Publish ModelCamp demo](.github/workflows/pages.yml).

## Project files and licenses

See [the code map and checks](CONTRIBUTING.md), [Qwen lab notes](docs/QWEN-LAB.md), and [what to keep out of Git](docs/GUIDE.md#before-publishing). Model weights and trained adapters are local artifacts. A fresh checkout starts without your saved runs.

No project-wide software license has been selected. Review the model cards above before redistributing weights or adapters. The [SecureCodePairs subset](datasets/securecodepairs/README.md) includes its [MIT license](datasets/securecodepairs/LICENSE). The bundled fonts include separate notices for [DM Sans](web/assets/OFL.txt) and [Space Grotesk](web/assets/OFL-space.txt).
