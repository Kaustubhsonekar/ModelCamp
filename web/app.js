;(() => {
  const $ = (s) => document.querySelector(s),
    $$ = (s) => [...document.querySelectorAll(s)],
    view = $("#view")
  const esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
    )
  const load = (k, d) => JSON.parse(localStorage.getItem("camp." + k) ?? "null") ?? d
  const keep = (k, v) => localStorage.setItem("camp." + k, JSON.stringify(v))
  const paths = {
    train: "M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
    learn: "M12 6C9 4 5 4 2 5v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-3-1-7-1-10 1v14",
    playground: "M8 3h8M10 3v7l-6.2 9.5A1.6 1.6 0 0 0 5.2 22h13.6a1.6 1.6 0 0 0 1.4-2.5L14 10V3M7 15h10",
    datasets: "M21 6c0 4-18 4-18 0s18-4 18 0v12c0 4-18 4-18 0V6m0 6c0 4 18 4 18 0",
    notebook:
      "M6 3h13c1 0 1 1 1 2v14c0 1 0 2-1 2H6c-1 0-1-1-1-2V5c0-1 0-2 1-2ZM3 7h4m-4 5h4m-4 5h4m4-10h5m-5 4h4",
    moon: "M20.9 13.4A9 9 0 0 1 10.6 3.1 9 9 0 1 0 20.9 13.4Z",
    sun: "M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0",
    arrow: "M4 12h16m-7-7 7 7-7 7",
    right: "m9 5 7 7-7 7",
    back: "M20 12H4m7-7-7 7 7 7",
    time: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
    grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    check: "M4 12l5 5L20 6",
    copy: "M9 8h11v13H9zM15 5V3H4v13h2",
    download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
    plus: "M5 12h14M12 5v14",
    image: "M3 4h18v16H3zM3 16l6-6 6 6 3-3 3 3M15 8h1v1h-1z",
    search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
    layers: "m2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
    bookmark: "M5 21V4q0-1 1-1h12q1 0 1 1v17l-7-5Z",
    play: "M6 4v16l14-8Z",
    close: "M5 5l14 14M5 19 19 5",
  }
  const icon = (id, size = 18) =>
    `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[id]}"/></svg>`
  const names = {
    learn: "Learn",
    datasets: "Datasets",
    train: "Train",
    playground: "Playground",
    notebook: "Notebook",
  }
  const demo = document.documentElement.hasAttribute("data-demo")
  const shared = document.documentElement.hasAttribute("data-public")
  if (shared) {
    delete names.train
    delete names.datasets
    $(".local").innerHTML = "<i></i>Public"
    $("footer span").textContent = "ModelCamp · Public access"
    $("footer a").href = "#playground"
    $("footer a").textContent = "Open chat →"
    if (!location.hash) history.replaceState(null, "", "#playground")
  }
  $("nav").innerHTML = Object.entries(names)
    .map(([key, label]) => `<a href="#${key}">${icon(key, 19)}${label}</a>`)
    .join("")
  let notice
  function toast(msg) {
    clearTimeout(notice)
    $("#toast").textContent = msg
    $("#toast").classList.add("show")
    notice = setTimeout(() => $("#toast").classList.remove("show"), 2600)
  }
  function theme(dark) {
    document.documentElement.classList.toggle("dark", dark)
    $("#theme").innerHTML = icon(dark ? "sun" : "moon", 20)
    $("#theme").title = dark ? "Light theme" : "Dark theme"
    keep("dark", dark)
  }
  theme(load("dark", false))
  $("#theme").onclick = () => theme(!load("dark", false))
  const finished = load("finished", []),
    last = load("last", {}),
    pad = (n) => ("0" + n).slice(-2)
  function lessonURL(i, j = last[i] || 0) {
    return "#lesson/" + (i + 1) + "/" + (j + 1)
  }
  function nextModule() {
    const recent = load("recent", 0)
    return finished.includes(recent) ? course.findIndex((_, i) => !finished.includes(i)) : recent
  }
  const art = (i) => `<img class="pixel art${i}" width="74" height="74" alt="" src="assets/${i + 1}.png">`
  function home() {
    const n = nextModule(),
      start = n < 0 ? 0 : n
    view.innerHTML = `<section class="hero"><div class="intro">
 <div class="eyebrow"><i class="bars"></i>${demo ? "Browser demo · 18 lessons" : "Interactive course"}</div>
 <h1>Train your own AI</h1>
 <p>${demo ? "Explore the lessons, edit a dataset, and plan a training run. Install ModelCamp for GPU training and live chat." : "Learn how to fine-tune, customize, and evaluate local AI models with hands-on lessons and experiments."}</p>
 <div class="actions"><a class="primary" href="${lessonURL(start, n < 0 ? 0 : undefined)}">${n < 0 ? "Review course" : Object.keys(last).length ? "Resume learning" : "Start learning"} ${icon("arrow", 20)}</a>
 ${demo ? '<a class="secondary" href="#train">Plan a run</a>' : `<span class="meta">${icon("learn")}18 lessons</span><span class="meta">${icon("time")}1h 26m</span>`}</div>
 </div>
 ${demo ? `<a class="watch-reel secondary" href="#reel">${icon("play", 17)} Watch reel · 0:36</a>` : ""}
 </section>
 <div class="sectiontitle"><h2>Learning path</h2><div class="progress"><div aria-hidden="true">${course.map((_, i) => `<i class="${i < finished.length ? "full" : ""}"></i>`).join("")}</div>${finished.length} of 6 complete</div></div>
 <section class="grid">${course
   .map(
     (m, i) => `<a class="card accent${i}" href="${lessonURL(i)}">
 <div class="cardtop">${art(i)}<span class="circ">${icon(finished.includes(i) ? "check" : "arrow", 19)}</span></div>
 <div class="tag">${finished.includes(i) ? "Completed" : "Module " + pad(i + 1)}</div>
 <h3>${m.name}</h3><p>${m.desc}</p>
 <div class="row small"><span class="meta">${icon("learn", 16)}3 lessons</span><span class="meta">${icon("time", 16)}${m.minutes} min</span></div>
 </a>`,
   )
   .join("")}</section>`
  }
  const top = (label, title, desc, aside = "") =>
    `<div class="pagehead"><div><div class="eyebrow"><i class="bars"></i>${label}</div><h1>${title}</h1><p>${desc}</p></div>${aside}</div>`
  const projectRoot = $('meta[name="project-root"]')?.content
  function cmd(s) {
    if (shared) return "<p>Open ModelCamp on the host PC to run this exercise.</p>"
    if (demo) return `<div class="code"><div><span>PowerShell · local setup required</span><button class="copy">${icon("copy", 15)} Copy</button></div><pre><code>${esc(s)}</code></pre></div>`
    if (!projectRoot || projectRoot === "{{PROJECT_ROOT}}")
      return "<p>Restart ModelCamp and refresh this page to load the project folder.</p>"
    // PowerShell resolves .\ relative to the caller. Keep the directory change local to this command.
    const root = projectRoot.replaceAll("'", "''")
    const block = `& {
  Push-Location -LiteralPath '${root}' -ErrorAction Stop
  try {
    ${s.replaceAll("\n", "\n    ")}
  } finally { Pop-Location }
}`
    return `<div class="code"><div><span>PowerShell · any folder</span><button class="copy">${icon("copy", 15)} Copy</button></div><pre><code>${esc(block)}</code></pre></div>`
  }
  const py = ".\\.venv\\Scripts\\python.exe ",
    q = py + ".\\qwen_lab.py ",
    sample = "My Flask app identifies the signed-in user. Does that prove the user owns a document?"
  const commands = {
    check: q + "--check .\\my-data.jsonl",
    baseline: q + '--ask "' + sample + '"',
    train: q + "--train .\\datasets\\qwen-practice.jsonl --out .\\qwen-direct",
    compare: q + '--ask "' + sample + '" --adapter .\\qwen-direct',
    imagecommand:
      q +
      '--ask "Read the exact status text and describe the icon." --image .\\samples\\banner.png --adapter .\\qwen-direct',
    deep:
      py +
      '.\\r1.py --adapter .\\security-lora --ask "Review this finding from my Flask application. A profile endpoint has no document ownership check. Give a brief impact assessment and a recommended fix."',
    pilot:
      "$previous = $env:HERETIC_CONFIG_FILE\ntry {\n  $env:HERETIC_CONFIG_FILE = (Resolve-Path .\\configs\\qwen-abliteration.toml).Path\n  & .\\.venv\\Scripts\\heretic.exe Qwen/Qwen3.5-4B\n} finally {\n  $env:HERETIC_CONFIG_FILE = $previous\n}",
  }
  const go = (hash, title) => `<a class="secondary" href="#${hash}">${title} ${icon("arrow", 16)}</a>`
  const slider = (id, name, v, min, max, step) =>
    `<label class="range">${name}<output id="${id}val">${v}</output><input type="range" id="${id}" min="${min}" max="${max}" step="${step}" value="${v}"></label>`
  const output = '<div id="output"></div>'
  function widget(key, i) {
    const notes = go("notebook/" + (i + 1), "Write a note")
    if (shared && ["files", "editor", "train", "pilot", "metrics", "compare"].includes(key))
      return "<p>This exercise uses files on the host PC.</p>" + notes
    switch (key) {
      case "files":
        return go("resources", "Browse files")
      case "editor":
        return go("datasets", "Open datasets")
      case "baseline":
        return cmd(commands.baseline) + notes
      case "notes":
        return notes
      case "vision":
        return demo ? go("resources", "Explore the vision guide") : go("playground/ollama", "Try an image")
      case "train":
        return (
          go("train/practice", demo ? "Plan a run" : "Train in ModelCamp") +
          "<h4>PowerShell alternative</h4>" +
          '<label for="trainfile">Choose your training file</label><select id="trainfile"><option value="0">Qwen practice · 12 examples</option><option value="1">Exported data · my-data.jsonl</option><option value="2">Application security · 32 examples</option><option value="3">SecureCodePairs · 311 examples</option></select>' +
          output
        )
      case "pilot":
        return (
          go("resources", "Read configuration") +
          cmd(commands.pilot) +
          "<p>In Heretic, save to a local folder and choose “Export the LoRA only”. Use qwen-ablation as the folder name. In the comparison command, replace qwen-direct with qwen-ablation.</p>"
        )
      case "compare":
        return (
          "<h4>DeepSeek · existing adapter</h4>" +
          cmd(commands.deep) +
          "<h4>Qwen · after training</h4>" +
          cmd(commands.compare)
        )
      case "mask":
        return (
          '<select id="mask" aria-label="Choose an example"><option value="0">HTTP status</option><option value="1">Arithmetic</option><option value="2">Image question</option></select>' +
          output
        )
      case "rank":
        return slider("rank", "LoRA rank", 8, 1, 64, 1) + output
      case "steps":
        return (
          slider("size", "Training examples", 12, 1, 350, 1) +
          slider("acc", "Examples per update", 4, 1, 16, 1) +
          output
        )
      case "sampling":
        return (
          slider("temperature", "Temperature", 0.7, 0.1, 2, 0.1) +
          output +
          "<p>Illustrative scores for the next token. These probabilities are calculated locally from three fixed logits.</p>"
        )
      case "projection":
        return slider("amount", "Projection removed (%)", 50, 0, 100, 5) + output
      case "score":
        return (
          ["Correct facts", "Relevant to the prompt", "All requested parts covered"]
            .map((x) => `<label class="option"><input type="checkbox">${x}</label>`)
            .join("") +
          output +
          notes
        )
      case "metrics":
        return output + go("resources", "Inspect training log")
      default:
        return cmd(commands[key])
    }
  }
  function bindWidget(key) {
    const host = $("#output")
    if (!host) return
    const v = (id) => Number($("#" + id).value)
    const value = (n, desc) => `<div class="stat"><strong>${n}</strong> ${desc}</div>`
    function update() {
      if (key === "train") {
        const [file, folder] = [
          ["datasets\\qwen-practice.jsonl", "qwen-direct"],
          ["my-data.jsonl", "qwen-custom"],
          ["datasets\\examples.jsonl", "qwen-appsec"],
          ["datasets\\securecodepairs\\remediation.jsonl", "qwen-fixes"],
        ][v("trainfile")]
        host.innerHTML =
          (v("trainfile") === 1
            ? "<p>Move the file from Downloads into the project folder first. Include any images at their relative paths.</p>"
            : "") +
          "<h4>1. Check the file</h4>" +
          cmd(q + "--check .\\" + file) +
          "<h4>2. Train one epoch</h4>" +
          cmd(q + "--train .\\" + file + " --out .\\" + folder) +
          "<h4>3. Compare answers</h4>" +
          cmd(q + '--ask "' + sample + '" --adapter .\\' + folder)
      }
      $$(".exercise input[type=range]").forEach((x) => ($("#" + x.id + "val").value = x.value))
      if (key === "rank")
        host.innerHTML =
          value((v("rank") * 11776).toLocaleString("en-US"), "trainable weights") +
          "<p>Rank × (2,560 + 9,216). This is " +
          (((v("rank") * 11776) / 23592960) * 100).toFixed(2) +
          "% of this projection’s original parameter count.</p>"
      if (key === "steps")
        host.innerHTML =
          value(Math.ceil(v("size") / v("acc")), "updates per epoch") +
          "<p>Round up after dividing the number of examples by the group size. The last group has " +
          (v("size") % v("acc") || v("acc")) +
          " examples.</p>"
      if (key === "sampling") {
        const p = [2, 1.4, 0.7].map((x) => Math.exp(x / v("temperature"))),
          total = p.reduce((a, b) => a + b)
        host.innerHTML = p
          .map(
            (x, i) =>
              `<div class="prob"><span>${["door", "lamp", "sink"][i]}</span><div><b style="width:${(x / total) * 100}%"></b></div>${((x / total) * 100).toFixed(1)}%</div>`,
          )
          .join("")
      }
      if (key === "mask") {
        const pair = [
          ["Which status code means forbidden?", "403"],
          ["What is 8 × 7?", "56"],
          ["[Image] Which shape is blue?", "The square."],
        ][v("mask")]
        host.innerHTML = `<div class="mask"><span>${pair[0]}<small>Ignored by loss</small></span><span>${pair[1]}<small>Answer target</small></span></div>`
      }
      if (key === "projection") {
        const y = 1 - v("amount") / 100
        host.innerHTML = `<svg class="plot" viewBox="0 0 340 148" aria-label="Vector diagram"><path d="M35 8V124H315" fill="none" stroke="currentColor"/><path d="M35 124L265 20V124" fill="none" stroke="#9fa7bd" stroke-width="2" stroke-dasharray="5 4"/><path d="M35 124L265 ${124 - 104 * y}" stroke="#0b9f8e" stroke-width="3"/><circle cx="265" cy="${124 - 104 * y}" r="5" fill="#0b9f8e"/><text x="270" y="16">Original</text><text x="38" y="142">Other component</text><text x="14" y="116" transform="rotate(-90 14 116)">Selected direction</text></svg><p>Original vector (1, 1) → edited vector (1, ${y.toFixed(2)}).</p>`
      }
      if (key === "score")
        host.innerHTML = value($$(".exercise input:checked").length + " / 3", "criteria met")
    }
    if (key === "metrics") {
      fetch(demo ? "metrics.json" : "/api/metrics")
        .then((r) => r.json())
        .then(({ history: h, validation: b }) => {
          const pts = h
            .map(([n, l], i) => 16 + (i * 425) / (h.length - 1) + "," + (138 - (l - 3) * 40))
            .join(" ")
          host.innerHTML = `<div class="tag">Training loss · 39 updates</div><svg class="plot" viewBox="0 0 460 170"><path d="M16 18V138H441" stroke="currentColor" fill="none"/><text x="1" y="21">6</text><text x="1" y="141">3</text><polyline points="${pts}" fill="none" stroke="#079e89" stroke-width="3" stroke-linejoin="round"/><text x="15" y="157">Step 1</text><text x="397" y="157">Step 39</text></svg><label class="range">Inspect a step<output id="loss"></output><input type="range" min="1" max="${h.length}" value="1" id="lossstep"></label><div class="stats">${value(b.base.toFixed(2), "base validation loss")}${value(b.with_adapter.toFixed(2), "adapter validation loss")}</div>`
          const input = host.querySelector("#lossstep")
          input.oninput = () =>
            (host.querySelector("#loss").value =
              "Step " + input.value + " · " + h[input.value - 1][1].toFixed(4))
          input.oninput()
        })
        .catch(() => (host.textContent = "Could not read the local training log."))
      return
    }
    $(".exercise").oninput = update
    update()
  }

  function lesson(i, j) {
    const m = course[i]
    if (!m || ![0, 1, 2, 3].includes(j)) {
      location.hash = "learn"
      return
    }
    last[i] = j
    keep("last", last)
    keep("recent", i)
    const [title, heading, a, b, c, key] = m.lessons[j] || [],
      [question, answers, correct, why] = m.quiz
    const target = i < 5 ? lessonURL(i + 1, 0) : "#learn"
    view.innerHTML = `<a class="back" href="#learn">${icon("back", 16)} Learning path</a><div class="columns">
 <aside class="panel side accent${i}"><div class="tag">Module ${pad(i + 1)}</div><h3>${m.name}</h3>
 ${[...m.lessons.map((l) => l[0]), "Knowledge check"].map((s, n) => `<a class="item ${j === n ? "current" : ""}" href="${lessonURL(i, n)}"><b>${n + 1}</b>${s}</a>`).join("")}
 <a class="back" href="#notebook/${i + 1}">${icon("notebook")} Module notes</a></aside>
 <article class="panel lesson accent${i}"><div class="tag">${j < 3 ? "Lesson " + (j + 1) + " / 3" : "Knowledge check"}</div>
 ${j === 3 ? `<h2>${question}</h2>${answers.map((ans, k) => `<button class="option quiz" data-k="${k}"><b>${String.fromCharCode(65 + k)}</b> ${ans}</button>`).join("")}<div class="feedback" role="status"></div>` : `<h2>${heading}</h2><p>${a}</p><p>${b}</p><div class="exercise"><h3>Try it yourself</h3><p>${c}</p>${widget(key, i)}</div>`}
 <div class="footnav"><a class="back" href="${j ? lessonURL(i, j - 1) : "#learn"}">${icon("back", 16)} Back</a><a class="primary" id="next" href="${j < 3 ? lessonURL(i, j + 1) : target}" ${j === 3 && !finished.includes(i) ? "hidden" : ""}>${j < 2 ? "Next lesson" : j === 2 ? "Take quiz" : i < 5 ? "Next module" : "Back to course"} ${icon("arrow")}</a></div></article></div>`
    if (j !== 3) bindWidget(key)
    $$(".quiz").forEach(
      (button) =>
        (button.onclick = () => {
          $$(".quiz").forEach((b) => b.classList.remove("correct", "incorrect"))
          const ok = Number(button.dataset.k) === correct
          button.classList.add(ok ? "correct" : "incorrect")
          $(".feedback").textContent = ok
            ? "Correct! " + why
            : "Try again. Review the lesson and choose another answer."
          if (ok) {
            if (!finished.includes(i)) {
              finished.push(i)
              keep("finished", finished)
              toast(finished.length === 6 ? "All six modules complete!" : "Module complete!")
            }
            $("#next").hidden = false
          }
        }),
    )
  }
  function notebook(i) {
    i = course[i] ? i : 6
    view.innerHTML =
      top(
        "Your workspace",
        "Notebook",
        "Notes save in this browser as you type.",
        `<button class="secondary" id="export">${icon("download")} Export notes</button>`,
      ) +
      `<div class="columns"><aside class="panel side">${[6, 0, 1, 2, 3, 4, 5].map((n) => `<a class="item ${n === i ? "current" : ""}" href="#notebook/${n + 1}">${n === 6 ? "General notes" : course[n].name}</a>`).join("")}</aside><section class="panel form"><h2>${course[i]?.name || "General notes"}</h2><textarea id="note" aria-label="Your notes" placeholder="Write your observations, prompts, and questions here…"></textarea><div class="between"><small id="saved">Stored on this device</small>${i < 6 ? go(lessonURL(i).slice(1), "Back to module") : go("learn", "Back to course")}</div></section></div>`
    $("#note").value = load("note" + i, "")
    $("#note").oninput = (e) => {
      keep("note" + i, e.target.value)
      $("#saved").textContent = "Saved · " + e.target.value.length + " characters"
    }
    $("#export").onclick = () =>
      download(
        "modelcamp-notes.md",
        [6, 0, 1, 2, 3, 4, 5]
          .map((n) => "## " + (course[n]?.name || "General notes") + "\n\n" + load("note" + n, ""))
          .join("\n\n"),
      )
  }
  function download(name, content) {
    const el = document.createElement("a")
    el.href = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }))
    el.download = name
    el.click()
    setTimeout(() => URL.revokeObjectURL(el.href), 1000)
  }
  async function datasets(name) {
    const libs = { practice: "Qwen practice", apps: "Application security", fixes: "SecureCodePairs" }
    if (!Object.hasOwn(libs, name)) name = "practice"
    view.innerHTML =
      top("Training data", "Datasets", demo ? "Edit examples in your browser, plan a run, or export JSONL for local training." : "Train directly on your browser copy or export it as JSONL.") +
      '<div id="editor">Opening dataset…</div>'
    const host = $("#editor"),
      src = await fetch(demo ? name + ".json" : "/api/data/" + name).then((r) => r.json())
    if (!host.isConnected) return
    let rows = load("data." + name, src),
      i = 0
    host.innerHTML = `<div class="datasetbar"><select id="dataset" aria-label="Dataset">${Object.entries(libs)
      .map(([k, v]) => `<option value="${k}" ${k === name ? "selected" : ""}>${v}</option>`)
      .join(
        "",
      )}</select><span id="count"></span><button class="secondary" id="add">${icon("plus")} Add example</button><button class="secondary" id="export">${icon("download")} Export JSONL</button><a class="primary" href="#train/${name}">${icon("train")} ${demo ? "Plan a run" : "Train on this data"}</a></div><div class="columns"><div class="panel list"><input type="search" placeholder="Search examples" id="search" aria-label="Search examples"><div id="results"></div></div><div class="panel form" id="editing"></div></div>`
    const save = () => {
      keep("data." + name, rows)
      $("#count").textContent = rows.length + " examples"
    }
    $("#dataset").onchange = (e) => (location.hash = "datasets/" + e.target.value)
    function list() {
      const query = $("#search").value.toLowerCase()
      $("#count").textContent = rows.length + " examples"
      $("#results").innerHTML =
        rows
          .map((r, n) =>
            (r.question + " " + r.answer).toLowerCase().includes(query)
              ? `<button class="item ${i === n ? "current" : ""}" data-n="${n}"><b>${pad(n + 1)}</b><span>${esc(r.question || "New example")}</span></button>`
              : "",
          )
          .join("") || "<p>No matches.</p>"
      $$("#results button").forEach(
        (b) =>
          (b.onclick = () => {
            i = Number(b.dataset.n)
            render()
          }),
      )
    }
    function render() {
      list()
      const row = rows[i],
        keys = ["question", "answer", ...("explanation" in row ? ["explanation"] : []), "image"]
      $("#editing").innerHTML =
        `<div class="between"><b>Example ${i + 1}</b><small id="saved">Browser copy</small></div>${keys.map((k) => `<label>${k === "image" ? "Image path (optional)" : k === "explanation" ? "Explanation (DeepSeek only)" : k === "question" ? "Question" : "Answer"}${k === "image" ? `<input data-field="image" placeholder="samples/banner.png" value="${esc(row.image)}">` : `<textarea data-field="${k}" rows="${k === "answer" ? 6 : 3}">${esc(row[k])}</textarea>`}</label>`).join("")}<div class="between"><button class="text" id="reset">Restore dataset</button><button class="text danger" id="remove" ${rows.length === 1 ? "disabled" : ""}>Delete example</button></div>`
      $$("[data-field]").forEach(
        (el) =>
          (el.oninput = () => {
            const k = el.dataset.field
            if (k === "image" && !el.value) delete row[k]
            else row[k] = el.value
            save()
            list()
            $("#saved").textContent = "Saved in browser"
          }),
      )
      $("#remove").onclick = () => {
        if (confirm("Delete this example from your browser copy?")) {
          rows.splice(i, 1)
          i = Math.max(0, i - 1)
          save()
          render()
        }
      }
      $("#reset").onclick = () => {
        if (confirm("Discard edits to this dataset and reload the original?")) {
          localStorage.removeItem("camp.data." + name)
          datasets(name)
        }
      }
    }
    $("#search").oninput = list
    $("#add").onclick = () => {
      rows.unshift({ question: "", answer: "", ...(name === "practice" ? {} : { explanation: "" }) })
      i = 0
      $("#search").value = ""
      save()
      render()
      $("[data-field=question]").focus()
    }
    $("#export").onclick = () => {
      const bad = rows.findIndex((r) => !r.question.trim() || !r.answer.trim())
      if (bad !== -1) {
        i = bad
        $("#search").value = ""
        render()
        toast("Fill in the required text in example " + (i + 1))
        return
      }
      download("my-data.jsonl", rows.map((row) => JSON.stringify(row)).join("\n") + "\n")
      if (!$("#afterExport"))
        host.insertAdjacentHTML(
          "beforeend",
          (demo ? '<div class="panel handoff" id="afterExport"><h3>Dataset exported</h3><p>Import this file in the local app to train an adapter.</p>'
            : '<div class="panel handoff" id="afterExport"><h3>Train on your edits</h3><p>Advanced training uses your edited browser copy. You can also import the exported JSONL on another device.</p>') +
            go("train/" + name, demo ? "Plan a run" : "Open advanced training") +
            "</div>",
        )
      $("#afterExport").scrollIntoView({ block: "nearest" })
      toast("Exported my-data.jsonl")
    }
    render()
  }
  function resources() {
    if (demo) {
      const files = { "Windows setup": "README.md#quick-start-on-windows", "Qwen vision guide": "docs/QWEN-LAB.md",
        "Qwen trainer": "qwen_lab.py", "DeepSeek trainer": "r1.py", "Qwen configuration": "configs/qwen-abliteration.toml",
        "Recorded training metrics": "datasets/metrics" }
      view.innerHTML = top("Browser demo", "Project files", "Read the source on GitHub and install ModelCamp to run the exercises locally.") +
        `<section class="panel form links">${Object.entries(files).map(([label, path]) =>
          `<a href="${demoRepo}/${path === "datasets/metrics" ? "tree" : "blob"}/main/${path}">${label} ↗</a>`).join("")}</section>`
      return
    }
    view.innerHTML =
      top(
        "Local workspace",
        "Project files",
        "Open the original project files in a new tab. Copy a complete command block to run it from any PowerShell folder.",
      ) +
      `<section class="panel form links">${Object.entries({
        guide: "QWEN-LAB.md",
        lab: "Qwen trainer · qwen_lab.py",
        deepseek: "DeepSeek trainer · r1.py",
        config: "Heretic · qwen-abliteration.toml",
        log: "DeepSeek training log",
      })
        .map(([k, s]) => `<a href="/source/${k}" target="_blank" rel="noopener">${s} ↗</a>`)
        .join("")}<a href="#lesson/6/1">View validation results →</a></section>`
  }
  async function route() {
    const [page, n, j] = location.hash.slice(1).split("/"),
      tab = Object.hasOwn(names, page) ? page : "learn"
    $$("nav a").forEach((a) => a.classList.toggle("active", a.hash === "#" + tab))
    document.title =
      "ModelCamp · " +
      (page === "lesson" ? course[n - 1]?.name : page === "resources" ? "Project files" : names[tab])
    window.scrollTo(0, 0)
    try {
      if (shared && ["train", "datasets", "resources"].includes(page)) location.hash = "playground"
      else if (page === "lesson") lesson(n - 1, j - 1)
      else if (page === "notebook") notebook(n - 1)
      else if (page === "datasets") await datasets(n)
      else if (page === "train") await trainingPage({ view, top, icon, load, keep, esc, cmd }, n)
      else if (page === "playground") await playground({ view, top, icon, slider, load, keep, toast, sample, esc }, n)
      else if (demo && page === "reel") reelPage({ view, icon })
      else if (page === "resources") resources()
      else home()
    } catch (err) {
      view.innerHTML =
        demo ? "<h2>Could not load the demo</h2><p>Check your connection and reload this page.</p>" : "<h2>This page could not load.</h2><p>Check the local server and refresh this page.</p>"
      console.error(err)
    }
  }
  document.addEventListener("click", async (e) => {
    const b = e.target.closest(".copy")
    if (b) {
      try {
        await navigator.clipboard.writeText(b.closest(".code").querySelector("code").textContent)
        toast("Copied to clipboard")
      } catch {
        toast("Select the command to copy it manually.")
      }
    }
  })
  window.addEventListener("hashchange", route)
  route()
})()
