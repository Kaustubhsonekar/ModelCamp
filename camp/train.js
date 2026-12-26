async function trainingPage({ view, top, icon, load, keep, esc, cmd }, initial) {
  const sets = {
    practice: "Qwen practice",
    apps: "Application security",
    fixes: "SecureCodePairs",
    upload: "Upload JSONL",
  }
  view.innerHTML = "<p>Checking model files and disk space…</p>"
  const loadingPage = view.firstChild
  const catalog = await api("/catalog")
  if (!loadingPage.isConnected) return
  const models = Object.fromEntries(Object.entries(catalog.models).map(([id, m]) => [id, m.name]))
  const source = Object.hasOwn(sets, initial) ? initial : load("trainSource", "apps")
  const model = initial === "practice" ? "qwen" : load("trainModel", "deepseek")
  const mixKeys = ["apps", "fixes", "practice"]
  view.innerHTML =
    top(
      "Local GPU · LoRA & QLoRA",
      "Advanced training",
      "Train a new adapter, check it against unseen examples and compare its answers with the base model.",
    ) +
    `<div id="trainer">
 <div class="duo">
 <section class="panel form setup">
 <div class="between"><h3>Run settings</h3><span class="chip" id="method"></span></div>
 <fieldset id="settings">
 <label>Base model<select id="base">${options(models, model)}</select></label>
 <small id="modelTip"></small>
 <div class="pair"><label>Weight precision<select id="precision"></select></label>
 <label>Context length<select id="context">${options({512:"512 tokens",1024:"1,024 tokens",2048:"2,048 tokens",4096:"4,096 tokens"},1024)}</select></label></div>
 <label>Training data<select id="dataSelect">${options(sets, source)}</select></label>
 <label hidden id="uploadLabel">Choose a JSONL file<input type="file" id="upload" accept=".jsonl,.ndjson,.txt"></label>
 <div class="between"><small id="datasetInfo">Loading…</small><a class="text" id="edit" href="#datasets">Edit data ↗</a></div>
 <div id="mix"><b>Mix in more data</b>
 ${mixKeys.map(key => `<label><input type="checkbox" value="${key}"> ${sets[key]}</label>`).join("")}
 <small id="mixInfo"></small></div>
 <small id="schema">Use JSONL rows with question and answer. DeepSeek also accepts an optional explanation. Select Upload JSONL first to mix your own file with built-in data.</small>
 <label id="imagesLabel" hidden>Attach referenced images<input type="file" id="images" multiple accept="image/png,image/jpeg"><small id="filenames"></small></label>
 <div class="knobs"><label>LoRA rank<select id="rank">${options({4:4,8:8,16:16,32:32},8)}</select></label>
 <label>LoRA alpha<select id="alpha">${options({auto:"Auto ×2",4:4,8:8,16:16,32:32,64:64,128:128},"auto")}</select></label>
 <label>Learning rate<select id="lr">${options({0.00001:"0.00001",0.00005:"0.00005",0.0001:"0.0001",0.0002:"0.0002"},"0.00005")}</select></label>
 <label>Epochs<select id="epochs">${options({1:1,2:2,3:3,4:4,5:5},1)}</select></label>
 <label>Rows / step<select id="accum">${options({1:1,2:2,4:4,8:8,16:16},4)}</select></label>
 <label>Validation<select id="validation">${options({0:"Off",5:"5%",10:"10%",20:"20%"},10)}</select></label></div>
 <small id="evalTip"></small>
 <details class="guide"><summary>How to choose settings</summary>
 <p>Rank sets the size of the adapter. Alpha divided by rank scales its updates. Start with automatic alpha and change one setting at a time.</p>
 <p>Context includes the prompt and answer. Oversized examples stop the run. Longer sequences need more memory. Rows per step accumulates gradients one example at a time.</p>
 <p>Validation uses the same split for the same questions. Watch for training loss falling while validation loss rises. Try fewer epochs if that happens.</p></details>
 <div class="estimate" id="estimate"></div>
 <small>While public sharing is on, anyone with the link can chat with completed adapters. Keep private information out of shared models.</small>
 </fieldset>
 <div role="alert" id="bad"></div>
 <button class="primary" id="launch" disabled>${icon("play", 17)} Start training</button>
 </section>
 <section class="panel form monitor">
 <div class="between"><h3>Run monitor</h3><span id="state" class="chip">Idle</span></div>
 <div id="empty"><img src="/assets/3.png" width="90" alt=""><h3>Ready for your first run</h3><p>Start training to see live progress, loss, and the saved adapter location here.</p></div>
 <div id="run" hidden>
 <strong id="runTitle"></strong><p id="runtext"></p>
 <div class="between" id="percent"></div>
 <progress id="progress" max="1" value="0" aria-label="Training progress"></progress>
 <div class="between readings" id="readings"></div>
 <div id="curves"></div>
 <div id="stage" role="status"></div>
 <button id="stop" class="secondary danger" hidden>${icon("close")} Stop training</button>
 <details id="details"><summary>Training log</summary><pre id="log"></pre></details>
 <div id="savedRun"></div>
 </div>
 <p id="connection" role="status"></p>
 </section></div>
 <section id="compare" class="panel form">
 <div class="between"><h3>Base vs. trained model</h3><small>Same prompt · Temperature 0 · 160 tokens each</small></div>
 <label>Saved adapter<select id="compareModel"></select></label>
 <label>Test question<textarea id="testPrompt" rows="2" maxlength="4000" placeholder="Use a question outside your training data."></textarea></label>
 <div class="between"><button id="compareButton" class="secondary" disabled>Compare answers ${icon("arrow")}</button><small role="status" id="compareStatus"></small></div>
 <div id="answers" hidden><article><b>Base model</b><p id="baseReply"></p></article><article><b>Trained adapter</b><p id="adaptedReply"></p></article></div>
 </section>
 <section id="history" hidden><h2>Recent runs</h2><div class="panel" id="records"></div></section>
 <p class="hint">Data snapshots, logs, and adapters stay in the project’s runs folder. Open a completed run to chat with its adapter in the Playground. <a href="#lesson/3/3">Training lesson →</a></p></div>`
  const panel = view.querySelector("#trainer"),
    $ = (id) => panel.querySelector("#" + id)
  let rows = [],
    sources = [],
    comparing = false,
    registry = "",
    adapters = [],
    imgNames = [],
    loading = false,
    busy = false,
    saving = false,
    online = false,
    jobs = [],
    selected = null,
    version = 0,
    timer,
    pollSeq = 0,
    lastRun = "",
    invalid = false
  function options(items, sel) {
    return Object.entries(items)
      .map(([id, title]) => `<option value="${id}" ${String(sel) === id ? "selected" : ""}>${title}</option>`)
      .join("")
  }
  async function api(endpoint, data) {
    const r = await fetch(
      "/api/training" + endpoint,
      data
        ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }
        : {},
    )
    const payload = await r.json()
    if (!r.ok) throw new Error(payload.error || "Could not reach training service.")
    return payload
  }
  function buttons() {
    $("launch").disabled = !online || loading || saving || !!busy || !rows.length || invalid || comparing
    $("compareButton").disabled = !online || comparing || !!busy || saving || !$("compareModel").value
    $("testPrompt").disabled = $("compareModel").disabled = comparing
    $("settings").disabled = saving || !!busy
    $("launch").innerHTML =
      icon("play", 17) + (saving ? "Submitting…" : busy ? "Training in progress" : "Start training")
  }
  const number = (key) => Number($(key).value)
  const alpha = () => $("alpha").value === "auto" ? 2 * number("rank") : number("alpha")
  const mixes = [...$("mix").querySelectorAll("input")]
  function baseChanged() {
    const key = $("base").value, spec = catalog.models[key]
    keep("trainModel", key)
    $("precision").innerHTML = spec.modes.map(m =>
      `<option value="${m}">${m === "bf16" ? "BF16 · LoRA" : "4-bit NF4 · QLoRA"}</option>`).join("")
    $("accum").value = key.startsWith("deepseek") ? "8" : "4"
    $("modelTip").textContent = (spec.vision ? "Text and images" : "Text only") +
      (spec.cached ? " · Weights cached" : " · First use downloads about " + spec.size + " GB") +
      " · " + catalog.free + " GB free on cache drive." +
      (key === "qwen14" ? " High risk of running out of GPU memory on a 12 GB card." : "")
    describe()
  }
  function describe() {
    const spec = catalog.models[$("base").value]
    $("method").textContent = $("precision").value === "bf16" ? "LoRA · BF16" : "QLoRA · 4-bit"
    const pct = number("validation")
    const held = pct && rows.length ? Math.max(1, Math.round(rows.length * pct / 100)) : 0
    const train = rows.length - held
    $("datasetInfo").textContent = loading ? "Loading…" : rows.length + " total rows" +
      (imgNames.length ? " · " + imgNames.length + " images" : "")
    $("estimate").textContent = "Estimate · " + train + " train · " + held + " validation · " +
      Math.ceil(train / number("accum")) * number("epochs") + " optimizer steps · α " + alpha()
    $("evalTip").textContent = pct
      ? "Automatically score the base and each epoch on held-out rows. Repeated questions stay together, so counts can vary."
      : "All examples will be used for training. Validation scoring is off."
    $("imagesLabel").hidden = !spec.vision || !imgNames.length
    $("filenames").textContent = imgNames.join(", ")
    const ix = rows.findIndex(row => !row || ["question", "answer"].some(k =>
      typeof row[k] !== "string" || !row[k].trim()))
    $("bad").textContent = !spec.fits ? "This download needs about " + (spec.size + 2) + " GB free including working space. Choose a smaller model or free disk space."
      : !spec.vision && imgNames.length ? "Switch to Qwen3.5-4B to train with images."
      : ix >= 0 ? "Row " + (ix + 1) + " needs a question and answer."
      : rows.length && pct && train < 1 ? "Add another question or turn validation off."
      : ""
    invalid = !!$("bad").textContent
    buttons()
  }
  async function readData(key) {
    if (key !== "upload") {
      const edits = load("data." + key, null)
      if (edits) return edits
      const response = await fetch("/api/data/" + key)
      if (!response.ok) throw Error("Could not read " + sets[key])
      return response.json()
    }
    const file = $("upload").files[0]
    if (!file) return []
    if (file.size > 24 * 1024 * 1024) throw Error("Upload up to 24 MB of JSONL.")
    return (await file.text()).split(/\r?\n/).flatMap((line, n) => {
      if (!line.trim()) return []
      try {
        const row = JSON.parse(line)
        if (!row || Array.isArray(row) || typeof row !== "object") throw Error()
        return [row]
      } catch {
        throw Error("Invalid JSON object on line " + (n + 1) + ".")
      }
    })
  }
  async function selectData() {
    const ticket = ++version, key = $("dataSelect").value
    const uploaded = key === "upload"
    if (!uploaded) keep("trainSource", key)
    $("uploadLabel").hidden = !uploaded
    $("edit").hidden = uploaded
    $("edit").href = "#datasets/" + key
    for (const box of mixes) {
      box.parentNode.hidden = box.value === key
      if (box.value === key) box.checked = false
    }
    sources = [key, ...mixes.filter(b => b.checked).map(b => b.value)]
    $("images").value = ""
    $("mixInfo").textContent = ""
    rows = []
    imgNames = []
    loading = true
    describe()
    try {
      const groups = await Promise.all(sources.map(readData))
      if (ticket !== version) return
      if (groups.some(g => !Array.isArray(g) || !g.length))
        throw Error(uploaded ? "Choose a nonempty JSONL file." : "A selected dataset is empty.")
      if (groups.reduce((n, g) => n + g.length, 0) > 10000) throw Error("Choose up to 10,000 rows in total.")
      $("mixInfo").textContent = groups.map((g, i) => sets[sources[i]] + " · " + g.length +
        (sources[i] !== "upload" && load("data." + sources[i], null) ? " (edited)" : "")).join("  +  ")
      rows = groups.flat()
      imgNames = [...new Set(rows.filter(x => x?.image).map(x => String(x.image).split(/[\\/]/).pop()))]
    } catch (e) {
      if (ticket === version) $("bad").textContent = e.message
    } finally {
      if (ticket === version) {
        loading = false
        if (rows.length) describe()
        else {
          $("datasetInfo").textContent = "No data loaded"
          buttons()
        }
      }
    }
  }
  $("base").onchange = baseChanged
  $("dataSelect").onchange = $("upload").onchange = selectData
  for (const box of mixes) box.onchange = selectData
  for (const x of ["images", "rank", "alpha", "lr", "epochs", "accum", "context", "validation", "precision"])
    $(x).onchange = describe
  baseChanged()
  function imageBytes(file) {
    return new Promise((ok, fail) => {
      const reader = new FileReader()
      reader.onload = () => ok(reader.result.split(",")[1])
      reader.onerror = () => fail(Error("Cannot read " + file.name))
      reader.readAsDataURL(file)
    })
  }
  $("launch").onclick = async () => {
    saving = true
    $("bad").textContent = ""
    buttons()
    try {
      const files = [...$("images").files]
      if (files.reduce((s, f) => s + f.size, 0) > 18 * 1024 * 1024)
        throw Error("Attach up to 18 MB of images per run.")
      const images = Object.create(null)
      for (const name of imgNames) {
        const matches = files.filter((f) => f.name === name)
        if (matches.length !== 1) throw Error("Choose exactly one file named " + name + ".")
        images[name] = await imageBytes(matches[0])
      }
      const result = await api("/start", {
        model: $("base").value,
        dataset: $("dataSelect").value,
        sources,
        precision: $("precision").value,
        context: number("context"),
        alpha: alpha(),
        accum: number("accum"),
        validation: number("validation"),
        rank: Number($("rank").value),
        epochs: Number($("epochs").value),
        lr: Number($("lr").value),
        rows,
        images,
      })
      selected = result.id
      busy = result.id
      await update()
      if (window.innerWidth < 900) $("state").scrollIntoView({ block: "center" })
    } catch (e) {
      $("bad").textContent = e.message
    } finally {
      saving = false
      buttons()
    }
  }
  $("stop").onclick = async () => {
    const id = busy
    if (!id || !confirm("Stop this run? Partial updates will not be saved as a finished adapter.")) return
    $("stop").disabled = true
    try {
      await api("/stop", { id })
    } catch (e) {
      $("bad").textContent = e.message
    }
    await update()
  }
  function lossChart(job) {
    const train = job.trainLoss || [], validation = job.valLoss || []
    if (!train.length && !validation.length) return ""
    const series = [train, validation.map(([epoch, loss]) => [epoch * job.count, loss])]
    const values = series.flat().map(p => p[1])
    const low = Math.min(...values), high = Math.max(...values)
    const x = n => 49 + 375 * n / job.total
    const y = v => high === low ? 70 : 126 - 110 * (v - low) / (high - low)
    const line = (points, color) => {
      if (!points.length) return ""
      const stride = Math.max(1, Math.ceil(points.length / 450))
      const shown = points.filter((_, i) => i % stride === 0 || i === points.length - 1)
      return `<polyline points="${shown.map(([n,v]) => x(n) + "," + y(v)).join(" ")}" stroke="${color}" stroke-width="2" fill="none"/>
        ${shown.map(([n,v]) => `<circle cx="${x(n)}" cy="${y(v)}" r="${shown.length > 60 ? 1 : 3.5}" fill="${color}"><title>${n} examples · ${v.toFixed(5)}</title></circle>`).join("")}`
    }
    return `<div class="between"><b>Loss</b><small><span>● Training</span> ${validation.length ? "<em>● Validation</em>" : ""}</small></div>
      <svg viewBox="0 0 438 155" role="img" aria-label="Loss by training examples processed">
       <path d="M49 16V126H424 M49 16H424 M49 71H424" fill="none" stroke="var(--soft)"/>
       <g fill="currentColor" font-size="12"><text x="1" y="20">${high.toFixed(3)}</text>
       <text x="1" y="128">${low.toFixed(3)}</text><text x="48" y="148">0</text>
       <text x="424" y="148" text-anchor="end">${job.total} examples</text></g>
       ${line(series[0], "var(--green)")}${line(series[1], "var(--orange)")}</svg>
       ${validation.length ? `<small>Held-out loss · ${validation.map(([n,v]) => (n ? "Epoch " + n : "Base") + " " + v.toFixed(5)).join(" → ")}. Lower is better on these examples.</small>` : ""}`
  }
  const sourceNames = job => (job.sources || [job.dataset]).map(k => sets[k]).join(" + ")
  function draw() {
    const job = jobs.find((j) => j.id === selected) || jobs[0]
    if (!job) return
    $("empty").hidden = true
    $("run").hidden = false
    $("state").textContent = job.state
    $("state").className = "chip " + job.state
    $("runTitle").textContent = models[job.model] + " · " + sourceNames(job)
    $("runtext").textContent =
      job.count +
      (job.count === 1 ? " row" : " rows") +
      " · " +
      job.epochs +
      " epoch" +
      (job.epochs > 1 ? "s" : "") +
      " · rank " +
      job.rank +
      " · LR " +
      job.lr + (job.alpha ? " · α " + job.alpha + " · " + job.context + " tokens · " +
        job.precision.toUpperCase() + " · " + job.accum + " rows/step · " + job.held + " held out" : "")
    $("curves").innerHTML = lossChart(job)
    $("progress").value = job.done / job.total
    $("percent").innerHTML =
      `<span>${job.done} / ${job.total} examples</span><b>${Math.floor((100 * job.done) / job.total)}%</b>`
    const duration = Math.max(0, Math.round((job.ended || Date.now() / 1000) - job.started))
    const metric = (v, k) => `<div><b>${v}</b><small>${k}</small></div>`
    $("readings").innerHTML =
      metric(job.steps, "Steps") +
      metric(job.loss?.toFixed(4) ?? "—", "Batch loss") +
      metric(Math.floor(duration / 60) + "m " + (duration % 60) + "s", "Elapsed")
    $("stage").textContent = job.stage
    $("log").textContent = job.log.join("\n") || "Waiting for the trainer…"
    $("stop").hidden = job.id !== busy
    $("stop").disabled = job.state === "stopping"
    const signature = job.id + job.state
    if (signature !== lastRun) {
      lastRun = signature
      const path = "runs\\" + job.id + "\\adapter"
      const script = job.model === "deepseek" ? "r1.py" : "qwen_lab.py"
      const adapter = path.replaceAll("'", "''")
      $("savedRun").innerHTML = ""
      if (job.state === "completed") {
        $("savedRun").innerHTML = `<h4>Saved adapter</h4><p>${esc(path)}</p>
          <div class="between"><a class="primary" href="#playground/${esc(job.id)}">Chat with this model ${icon("arrow")}</a>
          <button id="compareRun" class="text">Compare with base ↓</button></div>`
        if (["deepseek","qwen"].includes(job.model) && !(job.model === "deepseek" && job.precision === "nf4"))
          $("savedRun").innerHTML += `<details><summary>Try it in PowerShell</summary>${cmd(`.\\.venv\\Scripts\\python.exe .\\${script} --adapter '.\\${adapter}'${job.model === "deepseek" ? " --direct" : ""} --ask "What is the purpose of checking document ownership?"`)}</details>`
        $("compareRun").onclick = () => {
          if (comparing) return
          chooseAdapter(job.id)
          $("compare").scrollIntoView({ block: "center" })
          $("testPrompt").focus({ preventScroll: true })
        }
      }
      $("details").open = job.state === "failed"
      $("history").hidden = false
      $("records").innerHTML = jobs
        .map(
          (j) =>
            `<button class="record ${j.id === job.id ? "chosen" : ""}"><span>${esc(models[j.model])} · ${esc(sourceNames(j))}</span><small>${new Date(j.started * 1000).toLocaleString()}</small><b>${esc(j.state)}</b></button>`,
        )
        .join("")
      $("records")
        .querySelectorAll("button")
        .forEach(
          (b, i) =>
            (b.onclick = () => {
              selected = jobs[i].id
              draw()
              $("state").scrollIntoView({ block: "center" })
            }),
        )
    }
  }
  function chooseAdapter(id) {
    if (comparing || !adapters.some(m => m.id === id)) return
    $("compareModel").value = id
    $("answers").hidden = true
    $("compareStatus").textContent = ""
  }
  async function refreshAdapters() {
    const signature = jobs.filter(j => j.state === "completed").map(j => j.id).join(",") || "none"
    if (signature === registry || comparing) return
    const response = await fetch("/api/chat/models")
    if (!response.ok) return
    adapters = (await response.json()).filter(m => m.id !== "ollama")
    registry = signature
    const menu = $("compareModel")
    menu.replaceChildren()
    for (const m of adapters) menu.add(new Option(models[m.family] + " · " + m.id, m.id))
    chooseAdapter(selected || menu.value)
    if (!adapters.length) $("compareStatus").textContent = "Finish a run to compare answers."
  }
  $("compareModel").onchange = () => chooseAdapter($("compareModel").value)
  $("testPrompt").oninput = () => { $("answers").hidden = true }
  $("compareButton").onclick = async () => {
    const prompt = $("testPrompt").value.trim()
    if (!prompt) {
      $("compareStatus").textContent = "Enter a test question."
      $("testPrompt").focus()
      return
    }
    comparing = true
    buttons()
    $("answers").hidden = true
    $("compareStatus").textContent = "Generating both answers on the GPU…"
    try {
      const response = await fetch("/api/compare", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: $("compareModel").value, prompt, temperature: 0 }),
      })
      const result = await response.json()
      if (!response.ok) throw Error(result.error || "Comparison failed.")
      function format(item) {
        return (item.answer || "No final answer.") + (item.truncated ? "\n[Length limit reached]" : "")
      }
      $("baseReply").textContent = format(result.base)
      $("adaptedReply").textContent = format(result.adapter)
      $("answers").hidden = false
      $("compareStatus").textContent = result.base.answer === result.adapter.answer
        ? "Both models gave the same answer. Try another question or check validation loss."
        : "Check both answers against your reference."
    } catch (e) {
      $("compareStatus").textContent = e.message
    } finally {
      comparing = false
      buttons()
    }
  }
  async function update() {
    if (!panel.isConnected) return
    clearTimeout(timer)
    const ticket = ++pollSeq
    try {
      const result = await api("")
      if (ticket !== pollSeq) return
      online = true
      $("connection").textContent = ""
      if (result.active && result.active !== busy) selected = result.active
      busy = result.active
      jobs = result.jobs
      draw()
      await refreshAdapters()
    } catch {
      online = false
      $("connection").textContent = "Training service unavailable. Reconnecting…"
    } finally {
      if (ticket === pollSeq && panel.isConnected) {
        buttons()
        timer = setTimeout(update, busy ? 1250 : 5500)
      }
    }
  }
  selectData()
  await update()
}
