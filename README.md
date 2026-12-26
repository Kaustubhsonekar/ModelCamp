<p align="center">
  <a href="https://kaustubhsonekar.github.io/ModelCamp/#lesson/1/1"><img src="web/assets/readme-learn.png" alt="Start learning" width="20%"></a><a href="https://kaustubhsonekar.github.io/ModelCamp/#train"><img src="web/assets/readme-plan.png" alt="Plan a run" width="15%"></a><a href="https://kaustubhsonekar.github.io/ModelCamp/#reel"><img src="web/assets/readme-demo.png" alt="Watch the 36-second ModelCamp reel" width="65%"></a>
</p>

# ModelCamp

Learn to fine-tune a language model on your Windows PC. Start with a few examples, train a small adapter, then ask the original and trained models the same question side by side.

**[▶ Watch the 36-second reel](https://kaustubhsonekar.github.io/ModelCamp/#reel)** · [Download MP4](https://kaustubhsonekar.github.io/ModelCamp/assets/modelcamp-reel.mp4) · [Open the demo](https://kaustubhsonekar.github.io/ModelCamp/)

<video controls preload="metadata" width="100%" poster="https://raw.githubusercontent.com/Kaustubhsonekar/ModelCamp/main/web/assets/modelcamp-reel-cover.png">
  <source src="https://github.com/Kaustubhsonekar/ModelCamp/raw/refs/heads/main/web/assets/modelcamp-reel.mp4" type="video/mp4">
</video>

**[Start learning](https://kaustubhsonekar.github.io/ModelCamp/#lesson/1/1)** · **[Plan a run](https://kaustubhsonekar.github.io/ModelCamp/#train)** · [First-run guide](docs/GUIDE.md) · [Model catalog](#model-catalog) · [Command reference](#command-reference) · [Contributing](CONTRIBUTING.md)

In the browser demo, explore 18 lessons, edit and export datasets, and browse [sample answers](https://kaustubhsonekar.github.io/ModelCamp/#playground). Your edits and notes stay in the browser. Install ModelCamp locally for GPU training and live chat.

## What you can do

- **Learn** through six interactive modules with quizzes and practice datasets.
- **Prepare examples** in the browser, import JSONL, or attach images for Qwen3.5.
- **Train** a LoRA or 4-bit QLoRA adapter and follow training and validation loss as it runs.
- **Evaluate** the result against the base model on a fresh question. Chat with the adapter in the Playground and save useful replies to your notebook.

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
2. Set **1,024 tokens**, **rank 8**, **Auto ×2**, **0.00005** learning rate, **1 epoch**, **8 rows per step**, and **10% validation**. Leave the dataset mix empty.
3. Confirm the estimate of **29 training rows, 3 validation rows, and 4 optimizer steps** for the unedited dataset. Click **Start training**.
4. Once the run completes, use **Compare answers** with a new question. Choose **Chat with this model** to continue in the [Playground](http://localhost:8765/#playground).

Use [your own JSONL](docs/GUIDE.md#prepare-your-data) for the next run. Each line contains one example.

~~~json
{"question":"What does HTTP 403 mean?","answer":"The server understood the request but denied access."}
~~~

## Model catalog

| Checkpoint and model card | Inputs | Base precision | Estimated download |
| --- | --- | --- | ---: |
| [DeepSeek-R1-Distill-Qwen-1.5B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B) | Text | BF16 or NF4 | 3.6 GB |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) | Text and images | NF4 | 9.3 GB |
| [DeepSeek-R1-Distill-Qwen-7B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B) | Text | NF4 | 15.3 GB |
| [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) | Text | NF4 | 16.5 GB |
| [Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B) | Text | NF4 | 30 GB |

NF4 compresses the weights when loading them onto the GPU. For an uncached model, [the catalog](engine/model_catalog.py) checks for the estimated download plus 2 GB of free disk space. GPU memory needs also depend on context length, images, and rank. Qwen3-14B can exhaust a 12 GB card.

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

> [!WARNING]
> [Mobile sharing](docs/GUIDE.md#mobile-access) uses an unauthenticated Cloudflare Quick Tunnel. Anyone with the URL can chat with available models and use your GPU. Keep sensitive adapters private and close the tunnel when finished. Keep port 8765 on loopback.

## Repository layout

| Folder | Contents |
| --- | --- |
| [web/](web/) | Browser interface, interactive lessons, and artwork |
| [engine/](engine/) | Model catalog, training, and adapter inference |
| [datasets/](datasets/) | Course examples, dataset license, and historical metrics |
| [configs/](configs/) | Optional experiment configurations |
| [docs/](docs/) | Guides and GitHub Pages demo source |
| [scripts/](scripts/) | Windows shortcuts for opening and sharing the local site |

The `modelcamp` launcher and Python entry points stay at the project root. Generated `runs/` folders are excluded from Git.

## Project files and licenses

See [the code map and checks](CONTRIBUTING.md), [Qwen lab notes](docs/QWEN-LAB.md), and [what to keep out of Git](docs/GUIDE.md#before-publishing). Model weights and trained adapters are local artifacts. A fresh checkout starts without your saved runs.

No project-wide software license has been selected. Review the model cards above before redistributing weights or adapters. The [SecureCodePairs subset](datasets/securecodepairs/README.md) includes its [MIT license](datasets/securecodepairs/LICENSE). The bundled fonts include separate notices for [DM Sans](web/assets/OFL.txt) and [Space Grotesk](web/assets/OFL-space.txt).
