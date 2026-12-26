// The demo loads only bundled files. Training and inference stay on the local app.
const demoRepo = "https://github.com/Kaustubhsonekar/ModelCamp"
const demoSets = { apps: "Application security", practice: "Qwen practice", fixes: "SecureCodePairs" }

async function trainingPage({ view, top, icon, load }, initial) {
  const selected = Object.hasOwn(demoSets, initial) ? initial : "apps"
  view.innerHTML = top("Browser demo", "Plan a training run",
    "Explore how a dataset and training settings change the number of updates. Training runs on your PC.") +
    `<section class="demo-grid">
      <div class="panel form">
        <h3>Run settings</h3>
        <label>Training data<select id="set">${Object.entries(demoSets).map(([key,label]) =>
          `<option value="${key}" ${key === selected ? "selected" : ""}>${label}</option>`).join("")}</select></label>
        <div class="between"><small id="count"></small><a class="text" id="edit">Edit examples ↗</a></div>
        <label>Validation<select id="held"><option value="0">Off</option><option value="5">5%</option>
          <option value="10" selected>10%</option><option value="20">20%</option></select></label>
        <label>Rows per optimizer step<select id="batch"><option>1</option><option>2</option>
          <option>4</option><option selected>8</option><option>16</option></select></label>
        <label class="range">Epochs <output id="passes">1</output><input type="range" id="epochs" min="1" max="5" value="1"></label>
      </div>
      <div class="panel form">
        <div class="between"><h3>Estimated workload</h3><img class="pixel" width="54" src="assets/3.png" alt=""></div>
        <div id="estimate" role="status">Reading examples…</div>
        <a class="secondary" href="#lesson/6/1">Inspect a recorded run ${icon("arrow")}</a>
        <a class="primary" href="${demoRepo}#quick-start-on-windows">Train on your PC ↗</a>
      </div>
    </section>`
  const panel = view.querySelector(".demo-grid")
  const field = id => panel.querySelector("#" + id)
  let rows
  function estimate() {
    const epochs = Number(field("epochs").value)
    field("passes").value = epochs
    if (!rows) return
    const percent = Number(field("held").value), batch = Number(field("batch").value)
    const held = percent ? Math.max(1, Math.round(rows.length * percent / 100)) : 0
    const train = rows.length - held, steps = Math.ceil(train / batch)
    const output = field("estimate")
    if (rows.some(row => !row.question.trim() || !row.answer.trim())) {
      output.textContent = "Complete each question and answer in the dataset editor first."
      return
    }
    const unique = new Set(rows.map(row => row.question.toLowerCase().trim().replace(/\s+/g, " ")))
    if (percent && unique.size < 2) {
      output.textContent = "Add a second distinct question or turn off validation."
      return
    }
    output.innerHTML = `<div class="stats">
      <div class="stat"><strong>${train}</strong>Training</div>
      <div class="stat"><strong>${held}</strong>Validation</div>
      <div class="stat"><strong>${steps * epochs}</strong>Updates</div>
      </div><div class="split"><span style="width:${100 * train / rows.length}%"></span></div>
      <p>${train} training rows in groups of ${batch} give ${steps} updates per epoch. Over ${epochs} ${epochs === 1 ? "epoch" : "epochs"}, the model sees ${train * epochs} examples.</p>
      ${unique.size < rows.length && percent ? "<p>Repeated questions stay together in the local trainer, so actual counts can vary.</p>" : ""}`
  }
  async function select() {
    const name = field("set").value
    field("edit").href = "#datasets/" + name
    rows = null
    field("estimate").textContent = "Reading examples…"
    const saved = load("data." + name, null)
    const data = saved ?? await fetch(name + ".json").then(response => response.json())
    if (field("set").value !== name) return
    rows = data
    field("count").textContent = rows.length + (saved ? " examples · browser copy" : " examples")
    estimate()
  }
  panel.oninput = estimate
  field("set").onchange = () => select().catch(() => {
    field("estimate").textContent = "Could not load the examples. Refresh to retry."
  })
  await select()
}

async function playground({ view, top, icon, load, esc }) {
  view.innerHTML = top("Browser demo", "Sample playground",
    "Pick a prompt to reveal its reference answer. These examples come from the datasets. Live chat requires the local app.") +
    `<div class="columns" id="samples"><aside class="panel form"><h3>Explore prompts</h3>
      <select aria-label="Dataset" id="source">${Object.entries(demoSets).map(([key,label]) =>
        `<option value="${key}">${label}</option>`).join("")}</select>
      <a class="text" id="edit">Edit examples ↗</a><a class="secondary" href="${demoRepo}#quick-start-on-windows">Get local chat ↗</a></aside>
      <article class="panel form" aria-live="polite"></article></div>`
  const panel = view.querySelector("#samples"), select = panel.querySelector("select")
  const content = panel.querySelector("article")
  async function show() {
    const name = select.value
    panel.querySelector("#edit").href = "#datasets/" + name
    content.textContent = "Loading prompts…"
    const rows = load("data." + name, null) ?? await fetch(name + ".json").then(response => response.json())
    if (select.value !== name) return
    const examples = rows.filter(row => row.question.trim() && row.answer.trim())
    if (!examples.length) {
      content.textContent = "Add a complete example in the dataset editor first."
      return
    }
    function render(index) {
      const {question, answer, explanation} = examples[index]
      content.innerHTML = `<div class="tag">Prompt ${index+1} of ${examples.length}</div>
        <h3>${esc(question)}</h3><details><summary>Show reference answer</summary>
        <p>${esc(answer)}</p>${explanation ? `<h4>Explanation</h4><p>${esc(explanation)}</p>` : ""}</details>
        <div class="between"><button class="text" id="prev">${icon("back")} Previous</button>
        <button class="primary" id="next">Next prompt ${icon("arrow")}</button></div>`
      content.querySelector("#prev").onclick = () => render((index + examples.length - 1) % examples.length)
      content.querySelector("#next").onclick = () => render((index + 1) % examples.length)
    }
    render(0)
  }
  select.onchange = () => show().catch(() => { content.textContent = "Could not load prompts. Refresh to retry." })
  await show()
}

function reelPage({ view, icon }) {
  document.title = "ModelCamp · Watch the reel"
  view.innerHTML = `<section class="reel" aria-labelledby="reel-title">
    <div>
      <a class="text" href="#learn">${icon("back")} Back to the demo</a>
      <div class="eyebrow"><i class="bars"></i>ModelCamp · 36 seconds</div>
      <h1 id="reel-title">From example to adapter</h1>
      <p>See how to label support tickets, train a LoRA adapter on your PC, and compare its answers with the original model.</p>
      <div class="actions">
        <a class="primary" href="#lesson/1/1">Start learning ${icon("arrow")}</a>
        <a class="secondary" href="#train">Plan a run</a>
      </div>
    </div>
    <figure>
      <video controls playsinline preload="none" poster="assets/modelcamp-reel-cover.png" aria-label="ModelCamp walkthrough">
        <source src="assets/modelcamp-reel.mp4" type="video/mp4">
        <track kind="captions" srclang="en" label="English" src="assets/modelcamp-reel.vtt">
      </video>
      <figcaption><a class="text" href="assets/modelcamp-reel.mp4" download>Download video ${icon("download", 16)}</a></figcaption>
    </figure>
  </section>`
}

window.trainingPage = trainingPage
window.playground = playground
