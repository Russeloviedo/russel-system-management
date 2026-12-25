"use strict";
const chatPanel = document.createElement("section");
chatPanel.id = "chatPanel";
function openChat(open = $("chatSide").hidden || !chatPanel.isConnected) {
  if (open && typeof termPanel !== "undefined" && termPanel.isConnected) {
    termPanel.remove();
    $("termButton").setAttribute("aria-expanded", "false");
  }
  $("chatSide").hidden = !open;
  $("aiButton").setAttribute("aria-expanded", String(open));
  document.body.classList.toggle("chatOpen", open);
  if (open) {
    $("chatSide").replaceChildren(chatPanel);
    if (!chatPanel.childElementCount) setupChat();
    $("question").focus();
  } else {
    $("aiButton").focus();
  }
  if ($("viewport")) layout();
}
function setupChat() {
  chatPanel.innerHTML = `
    <div class="chatHeader">
      <h2><i data-lucide="bot"></i> Chat de IA</h2>
      <button id="closeChat" aria-label="Cerrar chat">✕</button>
    </div>
    <div class="chatBody">
      <div class="chatControls">
        <div class="chatRow">
          <select id="provider" aria-label="Proveedor">
            <option value="local">Ollama · Local</option>
            <option value="openai">OpenAI · API</option>
            <option value="codex">Codex · API de OpenAI</option>
            <option value="claude">Claude · API de Anthropic</option>
            <option value="nvidia">NVIDIA · API</option>
            <option value="gemini">Gemini · API de Google</option>
          </select>
          <button id="resetChat">Nuevo chat</button>
        </div>
        <div class="chatRow" id="localRow">
          <select id="localModels" aria-label="Modelo local"></select>
          <button id="refreshModels">Actualizar</button>
        </div>
      </div>
      <div id="remoteConfig" hidden>
        <label>Modelo <input id="remoteModel" autocomplete="off"></label>
        <div id="apiKeySavedWrap" hidden style="display:none;align-items:center;justify-content:space-between;gap:8px;margin:6px 0;">
          <span style="font-size:12px;color:var(--green,#16A34A);font-weight:600;">✓ API key guardada en este equipo</span>
          <button type="button" id="newApiKeyBtn">Nueva API key</button>
        </div>
        <label id="apiKeyInputWrap">Clave API
          <span style="display:flex;gap:6px;align-items:center;">
            <input type="password" id="apiKey" autocomplete="off" placeholder="Ingresa tu clave API" style="flex:1;">
            <button type="button" id="saveApiKey">Guardar clave</button>
          </span>
        </label>
        <p id="destination"></p>
      </div>
      <div id="chatLog" role="log" aria-label="Mensajes"></div>
      <div id="chatStatus" role="status"></div>
      <div class="chatFooter">
        <div class="chatToneBar">
          <span>Estilo:</span>
          <button type="button" class="toneBtn on" data-tone="coloquial">Coloquial</button>
          <button type="button" class="toneBtn" data-tone="tecnica">Técnica</button>
          <button type="button" class="toneBtn" data-tone="ambas">Ambas</button>
        </div>
        <div class="compose"><textarea rows="2" id="question" maxlength="16000" aria-label="Mensaje" placeholder="Escribe un mensaje…"></textarea>
        <button class="on" id="sendChat">Enviar</button></div>
        <small>Enter para enviar · Mayús + Enter para otra línea · Chat temporal</small>
      </div>
    </div>`;
  if (typeof icons === "function") icons();
  const field = id => chatPanel.querySelector("#" + id);
  field("closeChat").onclick = () => openChat(false);
  const provider = field("provider"), local = field("localModels"), model = field("remoteModel"),
    key = field("apiKey"), question = field("question"), log = field("chatLog"),
    status = field("chatStatus"), send = field("sendChat"), refresh = field("refreshModels");
  const defaults = {
    openai:"gpt-4.1-mini", codex:"gpt-5.3-codex", claude:"claude-sonnet-4-6",
    nvidia:"meta/llama-3.3-70b-instruct", gemini:"gemini-3.1-flash-lite-preview"
  };
  const threads = new Map();
  let savedProviders = new Set();
  let editingKey = false;
  let toneMode = "coloquial";
  const expandedTech = new Set();
  const formatChatHtml = (raw) => {
    const blocks = [];
    let txt = String(raw || "").replace(/```([\w-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
      const idx = blocks.length;
      blocks.push(`<pre class="chatCode"><code>${E(code.trimEnd())}</code></pre>`);
      return `@@CODEBLOCK_${idx}@@`;
    });
    txt = E(txt)
      .replace(/^###\s+(.+)$/gm, '<h4 class="chatH">$1</h4>')
      .replace(/^##\s+(.+)$/gm, '<h4 class="chatH">$1</h4>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[\s(])\*([^*\n]+)\*/g, '$1<em>$2</em>')
      .replace(/`([^`\n]+)`/g, '<code class="chatInline">$1</code>')
      .replace(/^\s*[-*]\s+(.+)$/gm, '<li>$1</li>')
      .replace(/(<li>[\s\S]*?<\/li>)/g, '<ul class="chatList">$1</ul>')
      .replace(/<\/ul>\s*<ul class="chatList">/g, '')
      .replace(/\n{2,}/g, '<br><br>')
      .replace(/\n/g, '<br>');
    return txt.replace(/@@CODEBLOCK_(\d+)@@/g, (_, i) => blocks[Number(i)] || "");
  };
  const splitToneSections = (raw) => {
    const s = String(raw || "");
    const mCol = s.match(/###\s*(?:En palabras simples|Coloquial)[^\n]*\n([\s\S]*?)(?=###\s*(?:Detalle técnico|Técnica)|$)/i);
    const mTec = s.match(/###\s*(?:Detalle técnico|Técnica)[^\n]*\n([\s\S]*)$/i);
    if (!mCol && !mTec) return null;
    return { coloquial: mCol ? mCol[1].trim() : "", tecnica: mTec ? mTec[1].trim() : "" };
  };
  const normProv = (v) => (v === "codex" ? "openai" : v);
  const refreshKeyPlaceholder = () => {
    const has = savedProviders.has(normProv(provider.value));
    const showSaved = has && !editingKey;
    field("apiKeySavedWrap").hidden = !showSaved;
    field("apiKeySavedWrap").style.display = showSaved ? "flex" : "none";
    field("apiKeyInputWrap").hidden = showSaved;
    field("apiKeyInputWrap").style.display = showSaved ? "none" : "";
    key.placeholder = has
      ? "Ingresa tu nueva API key"
      : "Ingresa tu clave API y pulsa Guardar clave";
  };
  field("newApiKeyBtn").onclick = () => {
    editingKey = true;
    refreshKeyPlaceholder();
    key.focus();
  };
  api("aiKeyStatus").then((res) => {
    savedProviders = new Set(res?.saved || []);
    refreshKeyPlaceholder();
  }).catch(() => {});
  let busy = false, loading = false, issue = "";
  const isLocal = () => provider.value === "local";
  const selected = () => isLocal() ? local.value : model.value.trim();
  const thread = () => provider.value + "/" + selected();
  function paint() {
    const messages = threads.get(thread()) || [];
    log.innerHTML = messages.map((m, idx) => {
      if (m.role === "user") return `<article class="user"><div class="chatMsgHead"><span class="chatAv usr"><i data-lucide="user"></i></span><b>Tú</b></div><div class="chatMsgTxt">${E(m.content)}</div></article>`;
      const parts = splitToneSections(m.content);
      const msgKey = `${thread()}:${idx}`;
      const showTech = expandedTech.has(msgKey);
      let bodyHtml = "";
      if (parts && (parts.coloquial || parts.tecnica)) {
        if (toneMode === "tecnica") {
          bodyHtml = `<div class="chatToneBox"><span class="chatToneTag">Técnica</span>${formatChatHtml(parts.tecnica || m.content)}</div>`;
        } else if (toneMode === "ambas") {
          bodyHtml = `${parts.coloquial ? `<div class="chatToneBox"><span class="chatToneTag">Coloquial</span>${formatChatHtml(parts.coloquial)}</div>` : ""}${parts.tecnica ? `<div class="chatToneBox"><span class="chatToneTag">Técnica</span>${formatChatHtml(parts.tecnica)}</div>` : ""}`;
        } else {
          bodyHtml = `<div class="chatToneBox"><span class="chatToneTag">En palabras simples</span>${formatChatHtml(parts.coloquial || m.content)}</div>`;
          if (parts.tecnica) {
            bodyHtml += `<div style="margin-top:6px;"><button type="button" class="techToggleBtn" data-msg="${E(msgKey)}">${showTech ? "Ocultar explicación técnica" : "Ver explicación técnica"}</button></div>`;
            if (showTech) {
              bodyHtml += `<div class="chatToneBox" style="margin-top:6px;"><span class="chatToneTag">Explicación técnica</span>${formatChatHtml(parts.tecnica)}</div>`;
            }
          }
        }
      } else {
        bodyHtml = formatChatHtml(m.content);
      }
      return `<article class="assistant"><div class="chatMsgHead"><span class="chatAv ai"><i data-lucide="bot"></i></span><b>${E(selected())}</b></div><div class="chatFormatted">${bodyHtml}</div></article>`;
    }).join("") ||
      "<p>¿En qué te puedo ayudar?</p>";
    if (typeof icons === "function") icons();
    log.querySelectorAll(".techToggleBtn").forEach((b) => {
      b.onclick = () => {
        const k = b.dataset.msg;
        if (expandedTech.has(k)) expandedTech.delete(k);
        else expandedTech.add(k);
        paint();
      };
    });
    log.scrollTop = log.scrollHeight;
    status.textContent = busy ? "Esperando respuesta…" : isLocal() ? issue : "";
    for (const el of [provider, local, model, key, field("resetChat"), question]) el.disabled = busy;
    refresh.disabled = loading || busy;
    send.disabled = busy || !selected() || (isLocal() && loading);
  }
  chatPanel.querySelectorAll(".toneBtn").forEach((b) => {
    b.onclick = () => {
      toneMode = b.dataset.tone;
      chatPanel.querySelectorAll(".toneBtn").forEach((x) => x.classList.toggle("on", x === b));
      paint();
    };
  });
  async function discover() {
    const old = local.value;
    loading = true;
    issue = "Buscando modelos en Ollama…";
    paint();
    try {
      const names = await api("aiModels");
      local.replaceChildren(...names.map(n => new Option(n, n)));
      if (names.includes(old)) local.value = old;
      issue = names.length ? "" : "Ollama no tiene modelos locales disponibles.";
    } catch {
      local.replaceChildren();
      issue = "No se pudo consultar Ollama. Inícialo y pulsa Actualizar modelos.";
    } finally {
      loading = false;
      paint();
    }
  }
  provider.onchange = () => {
    const lr = field("localRow");
    if (lr) lr.style.display = isLocal() ? "flex" : "none";
    local.hidden = refresh.hidden = !isLocal();
    field("remoteConfig").hidden = isLocal();
    model.value = defaults[provider.value] || "";
    key.value = "";
    editingKey = false;
    refreshKeyPlaceholder();
    const targets = {claude:"Anthropic", nvidia:"NVIDIA", gemini:"Google"};
    field("destination").textContent = "El mensaje y su contexto se enviarán a " +
      (targets[provider.value] || "OpenAI") + ". Puede generar cargos." +
      (provider.value === "codex" ? " GPT-5.3-Codex está en retirada. Usa un modelo disponible en tu cuenta." : "");
    paint();
  };
  field("saveApiKey").onclick = async () => {
    const prov = normProv(provider.value);
    const val = key.value.trim();
    if (!val) {
      status.textContent = "Escribe la clave API antes de guardarla.";
      return key.focus();
    }
    try {
      const res = await api("aiKeySave", { provider: prov, key: val });
      savedProviders = new Set(res?.saved || []);
      key.value = "";
      editingKey = false;
      refreshKeyPlaceholder();
      status.textContent = "Clave API guardada de forma segura en este equipo.";
      if (typeof toast === "function") toast("Clave API guardada.");
    } catch (e) {
      status.textContent = e.message;
    }
  };
  local.onchange = model.oninput = () => { paint(); };
  refresh.onclick = discover;
  field("resetChat").onclick = () => {
    threads.delete(thread());
    question.value = "";
    paint();
    question.focus();
  };
  send.onclick = async () => {
    let content = question.value.trim();
    if (!content || send.disabled) return;
    const prov = normProv(provider.value);
    if (!isLocal() && !key.value.trim() && !savedProviders.has(prov)) return key.focus();
    const id = thread(), previous = threads.get(id) || [];
    let contextNote = "";
    if (/actualiz\w*.*avanc|revis\w*.*avanc|detect\w*.*avanc/i.test(content)) {
      try {
        const projs = (typeof db !== "undefined" && db?.nodes || []).filter((n) => n.kind === "Proyecto");
        const target = projs.find((p) => content.toLowerCase().includes((p.name || "").toLowerCase()));
        const res = await api("projectProgress", { node: target ? target.id : undefined, auto_apply: false });
        const summary = (res.projects || [])
          .map((p) => `- ${p.name}: ${p.matched_task_ids.length} posibles tareas con evidencia; pendientes: ${p.pending_count}; commits recientes: ${(p.commits || []).slice(0, 3).join(" | ") || "N/D"}; archivos recientes: ${(p.recent_files || []).slice(0, 4).join(", ") || "N/D"}`)
          .join("\n");
        if (summary) {
          contextNote = `\n\n[Evidencias de avance detectadas en modo solo lectura (requiere confirmación del usuario antes de marcar tareas):\n${summary}]`;
        }
      } catch {}
    }
    const messages = [...previous, {role:"user", content}];
    const hasRceFormat = /FORMATO DE RESPUESTA:/i.test(content);
    const formatInstr = hasRceFormat
      ? ""
      : "\n\n[Responde SIEMPRE en español con exactamente estas dos secciones:\n### En palabras simples (coloquial)\n(Explicación muy clara y cotidiana para cualquier persona, en 2-4 líneas.)\n### Detalle técnico\n(Explicación técnica precisa y comprobaciones seguras.)]";
    const apiMessages = [
      ...previous,
      {role:"user", content: content + contextNote + formatInstr},
    ];
    threads.set(id, messages);
    busy = true;
    paint();
    let error = "";
    try {
      const answer = await api("aiChat", {
        provider: provider.value === "codex" ? "openai" : provider.value,
        model: selected(), messages: apiMessages.slice(-21), key: isLocal() ? "" : key.value.trim()
      });
      messages.push({role:"assistant", content:answer});
      question.value = "";
    } catch (e) {
      threads.set(id, previous);
      error = e.message;
    } finally {
      busy = false;
      paint();
      if (error) status.textContent = error;
      if (chatPanel.isConnected) question.focus();
    }
  };
  question.onkeydown = e => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      send.click();
    }
  };
  discover();
}
