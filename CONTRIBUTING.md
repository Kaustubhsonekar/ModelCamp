# Contributing to ModelCamp

Follow the [Windows setup](README.md#quick-start-on-windows). The browser uses plain JavaScript, HTML, and CSS. There is no frontend build step.

## Code map

| Area | Start here |
| --- | --- |
| Web app and local API | [modelcamp.py](modelcamp.py), [camp/index.html](camp/index.html), [camp/app.js](camp/app.js) |
| Lessons and quizzes | [camp/course.js](camp/course.js) |
| Model choices, cache checks, and loading | [model_catalog.py](model_catalog.py) |
| Training form, snapshots, and GPU lock | [camp/train.js](camp/train.js), [training.py](training.py) |
| Adapter training and validation | [advanced_train.py](advanced_train.py) |
| Playground and inference | [camp/chat.js](camp/chat.js), [local_chat.py](local_chat.py) |
| Command-line experiments | [r1.py](r1.py), [qwen_lab.py](qwen_lab.py) |
| Windows launcher and optional sharing | [modelcamp.cmd](modelcamp.cmd), [Start-ModelCamp.ps1](Start-ModelCamp.ps1), [Public-ModelCamp.ps1](Public-ModelCamp.ps1), [share_modelcamp.py](share_modelcamp.py) |

## Local checks

From the project folder in PowerShell, run these checks without loading a checkpoint.

~~~powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q modelcamp.py training.py advanced_train.py local_chat.py model_catalog.py r1.py qwen_lab.py share_modelcamp.py
Set-Alias modelcamp "$PWD\modelcamp"
modelcamp help
~~~

Check the PowerShell scripts for parse errors.

~~~powershell
Get-ChildItem -File -Filter *.ps1 | ForEach-Object {
    $errors = $null
    [System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$null, [ref]$errors) | Out-Null
    if ($errors) { throw ($errors -join [Environment]::NewLine) }
}
~~~

With a [local server running](README.md#2-start-modelcamp), use a second terminal to check the catalog and example dataset.

~~~powershell
$root = 'http://127.0.0.1:8765'
(Invoke-RestMethod "$root/api/training/catalog").models.PSObject.Properties.Name
(Invoke-RestMethod "$root/api/data/apps").Count
~~~

Expect five catalog keys and 32 bundled application security rows. The API returns the file on disk. The editor can also contain browser-local edits.

For UI changes, exercise the affected route and check a narrow screen. For training changes, compare the snapshot and validation counts with the [first run](GUIDE.md#first-run). State which GPU and checkpoint you used, or say if you only checked the code. Keep the local API bound to loopback. Review changes to the public gateway's allowlist separately.

## Before opening a pull request

- Explain the user-visible change and how to reproduce or verify it.
- Run `git diff --check` and review [what to keep private](GUIDE.md#before-publishing).
- Remove local paths, public links, and private prompts from screenshots and logs.
- Include the source and distribution terms for any new dataset or asset.
