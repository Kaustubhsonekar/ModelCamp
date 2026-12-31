// Conversations live in this tab. Only explicit notebook saves go to local storage.
const playground = (() => {
  const chats = new Map()
  const datasets = { apps: "Application security", fixes: "SecureCodePairs", practice: "Qwen practice", upload: "Uploaded data", huggingface: "Hugging Face dataset" }
  const names = { deepseek: "DeepSeek R1 · 1.5B", deepseek7: "DeepSeek R1 · 7B",
    qwen: "Qwen3.5 · 4B", qwen8: "Qwen3 · 8B", qwen14: "Qwen3 · 14B", qwen25coder7: "Qwen2.5 Coder · 7B", ollama: "Ollama" }
  let selected
  function displayName(model) {
    if (model.family === "ollama") return model.ollama_name || model.label || "Ollama"
    return model.label || names[model.family] || model.family
  }
  function label(model) {
    if (model.family === "ollama") return "Ollama · " + (model.ollama_name || "my-ai:latest")
    if (model.id === "security-lora") return "DeepSeek R1 · security-lora"
    const date = new Date(model.started * 1000).toLocaleString([], {
      month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
    })
    return displayName(model) + " · Rank " + model.rank + " · " + date
  }

  return async function ({ view, top, icon, slider, load, keep, toast, sample, esc }, requested) {
    const shared = document.documentElement.hasAttribute("data-public")
    view.innerHTML = `<div id="chatPage">${top(shared ? "Public access" : "Local inference", "Playground",
      shared ? "Messages go through Cloudflare to the host PC. Avoid sharing sensitive information." :
      "Chat with a saved adapter or your Ollama model. Each model has its own conversation.")}
      <div id="chatPanel" class="panel"><p>Finding local models…</p></div></div>`
    const panel = view.querySelector("#chatPanel")
    const $ = (id) => panel.querySelector("#" + id)
    const response = await fetch("/api/chat/models")
    if (!response.ok) throw new Error("Could not list local models")
    const models = await response.json()
    if (!panel.isConnected) return
    const chosen = models.find((m) => m.id === (requested || selected))
    if (requested && !chosen) {
      panel.innerHTML = '<p role="alert">This adapter is unavailable. Check the saved run or <a class="text" href="#playground">choose another model</a>.</p>'
      return
    }
    const model = chosen || models[0]
    selected = model.id
    const tempKey = "temperature." + selected
    if (!chats.has(selected)) {
      const saved = load(tempKey, 0.6)
      const temp = Number.isFinite(saved) && saved >= 0 && saved <= 1.5 ? saved : 0.6
      chats.set(selected, { turns: [], draft: "", temp, image: "", error: "" })
    }
    const chat = chats.get(selected)
    const vision = model.vision
    const ollama = model.family === "ollama"
    const modelName = displayName(model)
    panel.innerHTML = `
      <div class="chatTop">
        <div class="modelSelect"><label for="chatModel">Model</label>
          <select id="chatModel"></select>
          <small id="modelInfo"></small>
        </div>
        ${slider("temp", "Temperature", chat.temp, 0, 1.5, 0.1)}
        <div class="chatActions"><button id="newChat" class="secondary">${icon("plus", 16)} New chat</button>
          <label title="Allow up to 1,024 tokens for reasoning and a final answer. Replies may take longer."><input type="checkbox" id="reasoning"> Reasoning</label></div>
      </div>
      <div id="conversation" role="log" aria-label="Conversation" tabindex="0"></div>
      <div class="composer">
        <div id="retryBar" hidden>
          <div id="versions" hidden>
            <button id="previousReply" aria-label="Previous reply">${icon("back", 16)}</button>
            <small id="version" aria-live="polite"></small>
            <button id="nextReply" aria-label="Next reply">${icon("arrow", 16)}</button>
          </div>
          <button id="regenerate" class="text">Regenerate at <span id="retryTemp"></span></button>
        </div>
        <div id="chatError" class="danger" role="alert"></div>
        <div id="attachment"></div>
        <textarea id="prompt" rows="2" maxlength="4000" aria-label="Message" placeholder="Message ${esc(modelName)}…"></textarea>
        <div class="between">
          <label class="secondary file" ${vision ? "" : "hidden"}>${icon("image")} Attach image<input aria-label="Attach image" type="file" id="image" accept="image/png,image/jpeg"></label>
          <small class="keyHint">Enter to send · Shift + Enter for a new line</small>
          <button id="send" class="primary">Send ${icon("arrow")}</button>
        </div>
      </div>`
    panel.insertAdjacentHTML("afterend", `<p class="hint">Temperature affects the next reply. At 0 the model picks the most likely token each time. Higher values allow more variety, but answers can repeat. Regenerate retries the last prompt with the same context.</p>
      <p class="hint">Replies use up to 8 recent exchanges within the context limit. ${vision ? "Attach an image again to ask about it in another message. " : ""}Refreshing clears chats. Save replies to your notebook to keep them.</p>`)
    for (const m of models) $("chatModel").add(new Option(label(m), m.id, false, m.id === selected))
    $("chatModel").onchange = (e) => { location.hash = "playground/" + e.target.value }
    $("modelInfo").textContent = ollama ? "Checking Ollama…" :
      [datasets[model.dataset], vision ? "Text & images" : "Text only", model.id === "security-lora" ? model.id : "Run " + model.id.slice(-6)].join(" · ")
    $("chatModel").title = model.id
    if (ollama) {
      fetch("/api/status").then((r) => r.json()).then(({ ready }) => {
        $("modelInfo").textContent = ready ? "Ollama available · Text & images" : "Open Ollama to connect"
      }).catch(() => { $("modelInfo").textContent = "Server offline" })
    }
    const prompt = $("prompt"), log = $("conversation")
    $("reasoning").checked = !!chat.reasoning
    $("reasoning").onchange = () => {
      chat.reasoning = $("reasoning").checked
      if (chat.reasoning) toast("Reasoning can take longer. Only the final answer is shown.")
    }
    prompt.value = chat.draft
    prompt.oninput = () => { chat.draft = prompt.value }
    function syncTemperature() {
      chat.temp = $("temp").valueAsNumber
      $("tempval").value = $("retryTemp").textContent = chat.temp.toFixed(1)
      keep(tempKey, chat.temp)
    }
    $("temp").oninput = $("temp").onchange = syncTemperature
    syncTemperature()
    function selectReply(delta) {
      const turn = chat.turns.at(-1)
      turn.index += delta
      draw()
    }
    $("previousReply").onclick = () => selectReply(-1)
    $("nextReply").onclick = () => selectReply(1)
    $("regenerate").onclick = () => generate(true)
    $("newChat").onclick = () => {
      chat.turns = []
      chat.error = chat.image = chat.draft = prompt.value = ""
      draw()
      prompt.focus()
    }

    function draw() {
      if (!panel.isConnected) return
      const busy = chat.pending || chat.reading
      if (!busy && prompt.value !== chat.draft) prompt.value = chat.draft
      $("send").disabled = $("newChat").disabled = $("image").disabled = prompt.disabled = !!busy
      $("temp").disabled = $("reasoning").disabled = !!chat.pending
      const last = chat.turns.at(-1)
      $("retryBar").hidden = !last || !!busy
      if (last) {
        $("versions").hidden = last.replies.length < 2
        $("previousReply").disabled = last.index === 0
        $("nextReply").disabled = last.index === last.replies.length - 1
        $("version").textContent = `${last.index + 1} / ${last.replies.length}`
      }
      $("send").innerHTML = (chat.pending ? "Generating…" : "Send") + icon("arrow")
      $("chatError").textContent = chat.error
      $("attachment").innerHTML = chat.image && !chat.pending
        ? `<img alt="Attachment"><span>${esc(chat.filename)}</span><button aria-label="Remove image">${icon("close")}</button>` : ""
      if ($("attachment").firstChild) {
        $("attachment").querySelector("img").src = chat.image
        $("attachment").querySelector("button").onclick = () => {
          chat.image = ""
          draw()
        }
      }
      log.replaceChildren()
      if (!chat.turns.length && !chat.pending) {
        log.innerHTML = `<div class="chatWelcome"><img class="pixel" width="78" alt="" src="assets/3.png">
          <h3>Chat with ${esc(modelName)}</h3>
          <p>${ollama ? "Ask a question or attach a screenshot." : "Your adapter loads when you send the first message."}</p>
          <button class="text" id="example">Try a sample question ${icon("arrow", 16)}</button></div>`
        $("example").onclick = () => {
          prompt.value = chat.draft = sample
          prompt.focus()
        }
      }
      function bubble(user, text) {
        const el = document.createElement("div")
        el.className = "bubble" + (user ? " mine" : "")
        el.innerHTML = `<b>${user ? "You" : esc(modelName)}</b><div class="message"></div>`
        el.lastChild.textContent = text
        log.append(el)
        return el
      }
      for (const turn of chat.turns) {
        bubble(true, turn.question)
        if (chat.pending?.retry && turn === last) continue
        const result = turn.replies[turn.index]
        const reply = bubble(false, result.answer)
        reply.insertAdjacentHTML("beforeend", `<div class="between">
          <small>${result.reasoning ? "Reasoning · " : ""}Temp ${result.temperature.toFixed(1)} · ${esc(result.tokens ?? "–")} tokens${result.truncated ? " · Length limit reached" : ""}</small>
          <button class="text">${icon("notebook", 15)} Save to notebook</button></div>`)
        reply.querySelector("button").onclick = () => {
          const prev = load("noteGeneral", "")
          keep("noteGeneral", [prev, label(model) + " · Temp " + result.temperature.toFixed(1) + "\n" + turn.question + "\n\n" + result.answer].filter(Boolean).join("\n\n"))
          toast("Saved to General notes")
        }
      }
      if (chat.pending) {
        if (!chat.pending.retry) bubble(true, chat.pending.text)
        const live = bubble(false, chat.pending.stream || (shared ? "Generating on the host PC…" : "Generating locally…"))
        if (!chat.pending.stream) live.classList.add("waiting")
      }
      log.scrollTop = log.scrollHeight
      const latest = log.lastElementChild
      if (latest.offsetHeight > log.clientHeight - 36)
        log.scrollTop += latest.getBoundingClientRect().top - log.getBoundingClientRect().top - 16
    }
    chat.refresh = draw
    draw()
    $("image").onchange = (e) => {
      const file = e.target.files[0]
      if (!file) return
      e.target.value = ""
      if (file.size > 4194304 || !["image/jpeg", "image/png"].includes(file.type)) {
        toast("Choose a PNG or JPEG under 4 MB.")
        return
      }
      const reader = new FileReader()
      chat.reading = true
      draw()
      reader.onloadend = () => {
        chat.reading = false
        chat.image = reader.result || ""
        chat.filename = file.name
        if (!chat.image) chat.error = "Could not read this image."
        chat.refresh()
      }
      reader.readAsDataURL(file)
    }
    prompt.onkeydown = (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault()
        $("send").click()
      }
    }
    $("send").onclick = () => generate(false)
    async function generate(retry) {
      if (chat.pending || chat.reading) return
      const last = chat.turns.at(-1)
      const question = retry ? last.prompt : prompt.value.trim()
      if (!question) {
        toast("Enter a question first.")
        prompt.focus()
        return
      }
      const context = retry ? chat.turns.slice(0, -1) : chat.turns
      const history = context.slice(-8).flatMap((t) => [
        { role: "user", content: t.prompt }, { role: "assistant", content: t.replies[t.index].answer },
      ])
      const image = retry ? last.image : chat.image
      const text = retry ? last.question : question + (image ? "\nImage · " + chat.filename : "")
      syncTemperature()
      const temperature = chat.temp
      chat.pending = { text, retry, stream: "" }
      chat.error = ""
      if (!retry) chat.draft = prompt.value = ""
      draw()
      try {
        const reqBody = JSON.stringify({ model: model.id, prompt: question, history,
          image: image.split(",")[1], temperature, reasoning: !!chat.reasoning })
        let data
        const sr = await fetch("/api/chat/stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: reqBody,
        })
        if (sr.ok && sr.headers.get("content-type")?.includes("text/event-stream") && sr.body) {
          const reader = sr.body.getReader()
          const decoder = new TextDecoder()
          let buf = ""
          function processFrames(text) {
            for (const frame of text.split("\n\n")) {
              const line = frame.split("\n").find(l => l.startsWith("data: "))
              if (!line) continue
              const ev = JSON.parse(line.slice(6))
              if (ev.error) throw new Error(ev.error)
              if (ev.delta) {
                chat.pending.stream += ev.delta
                const lastMsg = log.isConnected && log.lastElementChild?.querySelector(".message")
                if (lastMsg) {
                  log.lastElementChild.classList.remove("waiting")
                  lastMsg.textContent = chat.pending.stream
                  log.scrollTop = log.scrollHeight
                }
              }
              if (ev.done && ev.result) data = ev.result
            }
          }
          while (true) {
            const { value, done } = await reader.read()
            if (done) break
            buf += decoder.decode(value, { stream: true })
            const splitAt = buf.lastIndexOf("\n\n")
            if (splitAt !== -1) {
              processFrames(buf.slice(0, splitAt))
              buf = buf.slice(splitAt + 2)
            }
          }
          buf += decoder.decode()
          if (buf.trim()) processFrames(buf)
        } else {
          const payload = await sr.json().catch(() => ({}))
          if (!sr.ok) throw new Error(payload.error || "Chat unavailable. Please retry.")
          data = payload
        }
        if (!data?.answer?.trim()) throw new Error("The model returned an empty reply. Try rephrasing the question.")
        const result = { temperature, ...data }
        if (retry) {
          last.index = last.replies.push(result) - 1
        } else {
          // Only the most recent turn can be regenerated. Keep its chosen version for follow-ups.
          if (last) {
            last.image = ""
            last.replies = [last.replies[last.index]]
            last.index = 0
          }
          chat.turns.push({ prompt: question, question: text, image, replies: [result], index: 0 })
          chat.image = ""
        }
      } catch (err) {
        chat.error = err.message
        if (!retry) chat.draft = question
      } finally {
        chat.pending = null
        chat.refresh()
        if (panel.isConnected && matchMedia("(pointer: fine)").matches) prompt.focus({ preventScroll: true })
      }
    }
  }
})()
