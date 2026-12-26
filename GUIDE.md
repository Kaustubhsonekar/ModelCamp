# ModelCamp guide

[README](README.md) · [Installation](#installation) · [First run](#first-run) · [Datasets](#prepare-your-data) · [Settings](#training-controls) · [Evaluation](#evaluate-the-adapter) · [Chat](#playground) · [Mobile](#mobile-access) · [Troubleshooting](#troubleshooting)

This walkthrough trains a small adapter to answer questions about application security. You will save the result, compare it with the original model, and decide whether another training run is worthwhile.

A **base model** is the original checkpoint. **LoRA** freezes that checkpoint and trains a small set of extra weights called an **adapter**. **QLoRA** also compresses the base weights to save GPU memory. You need the matching base model to use either kind of adapter.

## Installation

### Clone from GitHub

1. Install [Git for Windows](https://git-scm.com/download/win) and open a new PowerShell window. Run `git --version` to confirm Git is available.
2. On the repository's GitHub page, select **Code → HTTPS** and copy the clone URL. For a private repository, sign in with an account that has access if Git prompts you.
3. Open PowerShell in the parent folder where you want to create `ModelCamp`. Run the following commands, pasting the URL at the prompt.

~~~powershell
$repoUrl = Read-Host 'GitHub HTTPS URL'
git clone $repoUrl ModelCamp
Set-Location .\ModelCamp
.\modelcamp.cmd help
~~~

The last command should list the [local commands](README.md#command-reference). It works before you install Python dependencies. Stay in this folder for the steps below. Once setup is complete, [launch the site](#launch-and-check-the-server) with `.\modelcamp.cmd`.

### Check the project folder

If you already cloned the project or downloaded and extracted a ZIP, open the folder containing [modelcamp.py](modelcamp.py) and [modelcamp.cmd](modelcamp.cmd) in File Explorer. Type `powershell` in the address bar and press Enter. Run each block in this folder.

~~~powershell
Test-Path .\modelcamp.py
py -3.11 --version
nvidia-smi
~~~

Look for `True`, Python 3.11, and your GPU name. If Python is missing, install [Python for Windows](https://www.python.org/downloads/windows/) with the Windows launcher. If `nvidia-smi` fails, check your [NVIDIA driver](https://www.nvidia.com/Download/index.aspx). The lessons can run with Python alone. The training worker and local adapter inference require a CUDA GPU with BF16 support, even in 4-bit mode.

### Install the training environment

Follow [Set up Python](README.md#1-set-up-python) for the installation commands. Use the exact folder name `.venv` because [the training service](training.py) launches `.venv\Scripts\python.exe` directly. You can skip environment activation when using this full path.

~~~powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import torch; print(torch.__version__, torch.version.cuda); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'No CUDA device')"
~~~

Expect `No broken requirements found` and a GPU name. Check the BF16 result in the README before continuing.

### Plan disk space

The [catalog](README.md#model-catalog) shows approximate downloads. The standard Windows cache location is `%USERPROFILE%\.cache\huggingface\hub`. To use another drive, set `HF_HOME` before launching the server. For example, if you have a D drive, run the following in the same PowerShell window.

~~~powershell
$env:HF_HOME = 'D:\ModelCampCache'
~~~

An existing `HF_HUB_CACHE` overrides the hub location. Use the same cache when reopening an adapter. Changing the location leaves earlier downloads on the original drive.

### Launch and check the server

Open PowerShell in the folder containing [modelcamp.cmd](modelcamp.cmd). Close any earlier lessons-only server with **Ctrl+C** in its terminal first. Only one server can listen on port 8765.

~~~powershell
.\modelcamp.cmd
.\modelcamp.cmd status
~~~

The first command starts the server in the background and opens [ModelCamp](http://localhost:8765/). The second should report `Local ModelCamp: running`. Run `.\modelcamp.cmd train` to open training settings or `.\modelcamp.cmd chat` to open the Playground. See the [command reference](README.md#command-reference) for all options.

To see server logs in the terminal, launch the server in the foreground with `.\.venv\Scripts\python.exe .\modelcamp.py` instead. Keep that window open. To shut down a foreground server, let training finish or stop it in the run monitor, then press **Ctrl+C** in that terminal.

## First run

1. In [Datasets](http://localhost:8765/#datasets), inspect **Application security**. Read a few examples and write down a new test question elsewhere. Keep it out of the training data.
2. Open [Train](http://localhost:8765/#train). Select **DeepSeek R1 · 1.5B**, **BF16 · LoRA**, and **Application security**. Leave **Mix in more data** unchecked.
3. Use the starting values in [Training controls](#training-controls). For the original 32 rows you should see **29 train**, **3 validation**, **4 optimizer steps**, and **α 16**. If the count differs, look for browser edits or additional datasets.
4. Choose **Start training**. The worker checks sequence lengths, loads or downloads the checkpoint, scores the base, trains, scores the adapter, and saves it. During a first download, open **Training log** to check the current stage.
5. Wait for **Adapter saved**. Use **Base vs. trained model** on the same page, then choose **Chat with this model**. If you navigate away, return to **Recent runs**.

Training and inference share a GPU lock. Wait for a reply to finish before starting a run. Closing a browser tab leaves the server running. **Stop training** ends the job early and may leave an incomplete run folder.

## Prepare your data

| Training data | Bundled rows | Use |
| --- | ---: | --- |
| [Application security](examples.jsonl) | 32 | Short explanations and defensive practices |
| [Qwen practice](qwen-practice.jsonl) | 12 | Small text practice run |
| [SecureCodePairs](securecodepairs/README.md) | 311 | Issue impact and remediation summaries |

The **Datasets** editor works on a browser copy. Choose **Export JSONL** to save edits before clearing browser storage or switching devices. To bring your own file, choose **Upload JSONL** under **Training data**. Add bundled examples with **Mix in more data** if they teach the same task.

### Text examples

Save as UTF-8 with a `.jsonl` extension. Write one JSON object per line without an outer array or commas between lines. Each row needs a nonempty `question` and `answer`.

~~~jsonl
{"question":"What does HTTP 403 mean?","answer":"The server understood the request but denied access."}
{"question":"How should an app handle a missing required field?","answer":"Identify the missing field and tell the user how to correct it."}
~~~

The web trainer accepts an optional `explanation` on DeepSeek rows. The separate [r1.py](r1.py) command-line trainer requires it.

~~~json
{"question":"Why use a database transaction for an account transfer?","explanation":"The debit and credit must succeed together.","answer":"A transaction lets the database roll back both changes if either operation fails."}
~~~

### Image examples

Choose **Qwen3.5 · 4B** and upload a row like this one. Then use **Attach referenced images** to select the matching file. Use a real image you have permission to train on and check the answer against it.

~~~json
{"question":"What status does the banner show?","image":"banner.png","answer":"The banner says Saved."}
~~~

Use unique filenames. PNG and JPEG images can contain up to 16 megapixels each. The browser accepts up to 24 MB of JSONL and 18 MB of training images. The server caps the entire encoded request at 32 MB, so combining the maximum sizes will fail. Split large uploads or resize the images.

Across all sources, use 1 to 10,000 rows. Each text field can contain up to 16,000 characters. Token limits apply separately. Validation needs at least two distinct questions. A single example can test the file format with validation off.

## Training controls

| Control | Start with | How to adjust it |
| --- | --- | --- |
| Weight precision | BF16 · LoRA | Choose 4-bit NF4 · QLoRA to reduce base weight memory. Larger catalog models use NF4. |
| Context length | 1,024 | Choose 512, 1,024, 2,048, or 4,096 tokens. Include the template, prompt, image tokens, and target. Oversized rows stop the run. |
| LoRA rank | 8 | Try 4, 8, 16, or 32. A higher rank adds trainable parameters and costs memory. |
| LoRA alpha | Auto ×2 | Automatic alpha is twice the rank. Manual values are 4, 8, 16, 32, 64, and 128. Alpha divided by rank scales the update. |
| Learning rate | 0.00005 | The choices are 0.00001, 0.00005, 0.0001, and 0.0002. Lower it if updates are unstable. |
| Epochs | 1 | Each epoch passes over the training rows once. Try up to 5 if held-out performance keeps improving. |
| Rows / step | 8 | Accumulate gradients over 1, 2, 4, 8, or 16 examples per optimizer update. A final partial group still gets an update. |
| Validation | 10% | Choose Off, 5%, 10%, or 20%. Keep the same examples and split when comparing settings. |

For the first run, 29 rows form three groups of eight and one group of five. That gives four updates per epoch. Change one control at a time and record the run ID alongside your test answers.

## Evaluate the adapter

With validation enabled, the worker groups questions after case folding and collapsing whitespace. It shuffles groups with seed 42. Identical normalized questions stay together, so the actual percentage can vary. Check paraphrases manually to keep similar examples from leaking across the split.

The worker averages per-example loss on the held-out rows before training and after each epoch. Lower loss means the model assigned more probability to the reference answers. Three held-out examples give limited evidence about general ability. If training loss falls while validation loss rises, compare a shorter run. The worker saves the **final epoch**, so a shorter run needs a new job.

### Try a fresh question

In **Base vs. trained model**, choose your saved adapter and enter a question you kept aside. For example, try the following if it is absent from your data.

> A team member loses access to a shared folder while a file is open. What should the server check when they next try to save?

Click **Compare answers**. Both responses use the same question, temperature 0, and a limit of 160 generated tokens. Check whether each answer verifies current write access on the server before saving and explains how to handle denial. Record factual errors, missing steps, and unnecessary detail. Repeat with several new questions, including one outside the trained task. Keep the adapter only if the result helps your actual use case.

### Find a completed run

~~~text
runs/<run-id>/
  data.jsonl              Training snapshot
  validation.jsonl        Held-out examples, when enabled
  image-0.png             Example of an optional image file
  status.json             Settings, state, and loss history
  training.log            Worker output
  adapter/
    adapter_config.json   LoRA configuration and base model
    adapter_model.safetensors
~~~

Back up the full folder privately. Keep its original name and matching base checkpoint available. The Playground checks the run ID, completion state, base model, and adapter files. Historical metrics in the course come from a separate example run.

## Playground

Open [Playground](http://localhost:8765/#playground) and select the completed adapter. The first reply loads the model. An idle adapter worker unloads after five minutes, so the next reply can take longer.

- **Temperature** ranges from 0 to 1.5 and affects the next reply. At 0 the decoder picks the most likely token. Try 0.8 and **Regenerate** on an open-ended question to compare versions. Short factual answers can still repeat. Changing temperature leaves the weights unchanged.
- **Reasoning** raises the generation budget from 512 to 1,024 tokens. Only the final answer is displayed. If the budget runs out, shorten your prompt or switch reasoning off.
- **History** is separate per model. Up to eight previous exchanges fit within the context limit. Refreshing clears the conversation. **Save to notebook** keeps selected replies in this browser's local storage.
- **Images** for vision chat must be PNG or JPEG, up to 4 MB and 16 megapixels. Attach the image again when asking another question about it.
- **Ollama** is optional. The integration expects a separately configured `my-ai:latest` on `127.0.0.1:11434`. Saved adapters use the Python worker independently of Ollama.

## Mobile access

> [!WARNING]
> Sharing has no login. Anyone with the temporary address can use your GPU and chat with available models, including newly completed adapters. Requests travel through Cloudflare. Keep private prompts, sensitive images, and confidential models off a shared instance.

1. From the project folder, run `.\modelcamp.cmd public` or double-click [Share-ModelCamp.cmd](Share-ModelCamp.cmd) for a QR code. On first use the launcher downloads and verifies a pinned version of `cloudflared`.
2. Open the temporary HTTPS address on the phone. Mobile data works while the PC stays awake and online. The [gateway](share_modelcamp.py) serves the public interface, model list, status, and chat. It blocks training, comparison, datasets, source files, and logs. Chat has a shared limit of 12 requests per minute.
3. Run `.\modelcamp.cmd public-stop` or double-click [Stop-Sharing.cmd](Stop-Sharing.cmd). Check `.\modelcamp.cmd status` for `Public link: off`. The local server stays available.

Avoid forwarding port 8765 directly. Treat the URL, QR code, and status output as sensitive.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| PowerShell cannot find `.\.venv\Scripts\python.exe` | Run `Test-Path .\modelcamp.py` first. In the correct folder, check `Test-Path .\.venv\Scripts\python.exe`. If missing, follow [Set up Python](README.md#1-set-up-python). |
| `No module named pip` | Run `.\.venv\Scripts\python.exe -m ensurepip --upgrade` and retry the package commands. |
| CUDA or BF16 check fails | Check `nvidia-smi` and the PyTorch CUDA build in this environment. The card must support BF16. |
| Port 8765 is busy | Check `.\modelcamp.cmd status` and `Get-NetTCPConnection -LocalPort 8765 -State Listen`. Reuse a running ModelCamp server or close the conflicting application after identifying it. |
| Start button stays disabled | Check the dataset count, free cache space, and any active training or chat request. Review the message above the button. |
| GPU memory exhausted | Close other GPU workloads, select NF4, shorten sequences, lower rank, or choose a smaller checkpoint. |
| Row exceeds context | Check the file and row reported in **Training log**. Shorten the example or increase context if memory permits. |
| Adapter missing | Check `status.json` for `completed` and verify both files under `adapter/`. Restore the original run folder name and cache location. |
| Sharing fails | Inspect `%LOCALAPPDATA%\ModelCamp\sharing-errors.log`. Check connectivity, the pinned download, and the sharing status. Keep the temporary URL out of issue reports. |

## Before publishing

Review [the ignore rules](.gitignore) and [contribution checks](CONTRIBUTING.md). Keep custom data and its images in `private/`, outside the web assets. Never put private files under `camp/`. The course uses the bundled JSONL files, `security-lora-training.log`, and `security-lora-validation.json`. Review these explicitly, especially if you replaced any examples.

Inside a Git checkout, inspect what would be shared before committing.

~~~powershell
git status --short --untracked-files=all
git diff --cached --stat
git diff --cached --check
~~~

Ignore rules cannot remove files already tracked by Git. Check for private prompts, tokens, machine paths, training snapshots, model weights, and public links. Review [the license notices](README.md#project-files-and-licenses) before redistributing any material.
