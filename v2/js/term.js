"use strict";
const termPanel = document.createElement("section");
termPanel.id = "termPanel";
const termState = {
  cwd: "",
  prevCwd: "",
  user: "",
  host: "",
  home: "",
  ctx: null,
  history: [],
  index: -1,
  busy: false,
  ready: false,
  mode: "real",
  edu: false,
  eduTab: "lessons",
  assistMode: "guided",
  colloquial: false,
  step: 0,
  done: new Set(),
  mission: 0,
  missionDone: new Set(),
  hintOpen: false,
  selectedTok: -1,
  lastExec: null,
  previewOpen: false,
};

const eduMissions = [
  {
    title: "Misión 1 · Tu primera base",
    goal: "Crea la carpeta /tmp/mision-rsm y entra dentro de ella.",
    hint: "mkdir -p /tmp/mision-rsm && cd /tmp/mision-rsm",
    explain: "Usa mkdir para crear la carpeta y cd para moverte adentro.",
    checkCmd: "test -d /tmp/mision-rsm",
    needCwd: "/tmp/mision-rsm",
  },
  {
    title: "Misión 2 · Dos habitaciones",
    goal: "Dentro de /tmp/mision-rsm, crea las carpetas 'notas' y 'respaldo'.",
    hint: "mkdir notas respaldo",
    explain: "Puedes crear varias carpetas a la vez separando sus nombres con espacio.",
    checkCmd: "test -d /tmp/mision-rsm/notas && test -d /tmp/mision-rsm/respaldo",
  },
  {
    title: "Misión 3 · Deja un mensaje",
    goal: "Entra a /tmp/mision-rsm/notas y crea el archivo hola.txt con algún texto.",
    hint: 'cd /tmp/mision-rsm/notas && echo "hola" > hola.txt',
    explain: "Entra con cd y usa echo \"texto\" > hola.txt para guardar contenido.",
    checkCmd: "test -s /tmp/mision-rsm/notas/hola.txt",
    needCwd: "/tmp/mision-rsm/notas",
  },
  {
    title: "Misión 4 · Copia de seguridad",
    goal: "Copia hola.txt hacia la carpeta /tmp/mision-rsm/respaldo/.",
    hint: "cp /tmp/mision-rsm/notas/hola.txt /tmp/mision-rsm/respaldo/",
    explain: "El comando cp <origen> <destino> duplica un archivo sin borrar el original.",
    checkCmd: "test -f /tmp/mision-rsm/respaldo/hola.txt",
  },
  {
    title: "Misión 5 · Da un paso atrás",
    goal: "Regresa a la carpeta padre /tmp/mision-rsm usando cd ..",
    hint: "cd ..",
    explain: "Dos puntos (..) siempre significan 'la carpeta de arriba'.",
    needCwd: "/tmp/mision-rsm",
  },
  {
    title: "Misión 6 · Misión limpia",
    goal: "Elimina /tmp/mision-rsm y vuelve a tu proyecto ~/Russel-System-Map.",
    hint: "rm -rf /tmp/mision-rsm && cd ~/Russel-System-Map",
    explain: "Borra la carpeta de práctica en /tmp y regresa a tu carpeta de trabajo.",
    checkCmd: "test ! -e /tmp/mision-rsm",
    needCwdSuffix: "/Russel-System-Map",
  },
];

const eduSteps = [
  {
    title: "1. Ver dónde estás",
    cmd: "pwd",
    match: /^pwd(\s|$)/,
    desc: "Muestra la ruta completa de la carpeta actual (Print Working Directory).",
    colloquial: "Es como preguntarle a la computadora: '¿en qué carpeta estoy parado ahorita?' y que te dé la dirección exacta.",
  },
  {
    title: "2. Listar archivos y ocultos",
    cmd: "ls -la",
    match: /^ls(\s|$)/,
    desc: "Lista archivos y carpetas, incluyendo ocultos (.), permisos, tamaño y fecha.",
    colloquial: "Prende la luz del cuarto y te enseña todo lo que hay adentro, hasta las cosas escondidas que empiezan con un punto.",
  },
  {
    title: "3. Entrar y regresar de una carpeta",
    cmd: "cd v2 && pwd && cd ..",
    match: /\bcd\b/,
    desc: "Cambia de directorio con cd, confirma con pwd y regresa con cd ..",
    colloquial: "Te mete un momento a la carpeta 'v2', te confirma que ya estás ahí y luego da un paso atrás para volver a donde estabas.",
  },
  {
    title: "4. Ver tamaño legible de archivos",
    cmd: "ls -lh *.py",
    match: /^ls\s+.*-h/,
    desc: "Muestra solo archivos Python con tamaños en KB/MB fáciles de leer (-h).",
    colloquial: "En lugar de darte tamaños en números gigantes de bytes, te los traduce a KB o MB para que los entiendas de volada.",
  },
  {
    title: "5. Crear una carpeta temporal",
    cmd: "mkdir -p /tmp/prueba-rsm && ls -ld /tmp/prueba-rsm",
    match: /\bmkdir\b/,
    desc: "Crea una carpeta de prueba en /tmp y verifica que existe.",
    colloquial: "Arma una cajita nueva en la zona temporal (/tmp) para practicar sin riesgo de desordenar tus archivos reales.",
  },
  {
    title: "6. Crear un archivo y escribir dentro",
    cmd: 'echo "hola terminal" > /tmp/prueba-rsm/nota.txt && cat /tmp/prueba-rsm/nota.txt',
    match: /\b(echo|cat|touch)\b/,
    desc: "Guarda texto en un archivo con > y muestra su contenido con cat.",
    colloquial: "Escribe 'hola terminal' en una hoja nueva y enseguida te la lee en voz alta en la pantalla.",
  },
  {
    title: "7. Leer solo el inicio de un archivo",
    cmd: "head -n 6 LEEME.md",
    match: /\bhead\b/,
    desc: "Muestra únicamente las primeras 6 líneas de LEEME.md.",
    colloquial: "Como hojear solo la primera página de un manual sin tener que leerte todo el libro completo.",
  },
  {
    title: "8. Contar líneas de código",
    cmd: "wc -l *.py",
    match: /\bwc\b/,
    desc: "Cuenta cuántas líneas tiene cada archivo .py del proyecto.",
    colloquial: "Cuenta renglón por renglón qué tan largo es cada archivo de programa, de un solo jalón.",
  },
  {
    title: "9. Buscar texto dentro de archivos",
    cmd: 'grep -n "def " api.py | head -n 8',
    match: /\bgrep\b/,
    desc: "Busca todas las líneas donde aparece 'def ' en api.py con su número de línea.",
    colloquial: "Es como usar Ctrl+F pero súper rápido: busca una palabra exacta y te dice en qué renglón está.",
  },
  {
    title: "10. Limpiar la carpeta de prueba",
    cmd: "rm -rf /tmp/prueba-rsm",
    match: /\brm\b/,
    desc: "Elimina la carpeta temporal de prueba en /tmp y su contenido.",
    colloquial: "Tira a la basura la cajita temporal de /tmp que creamos hace rato para dejar todo limpiecito.",
  },
  {
    title: "11. Ver usuario y versión de Linux",
    cmd: "whoami && uname -sr",
    match: /\b(whoami|uname)\b/,
    desc: "Muestra tu usuario activo y la versión del kernel de Ubuntu.",
    colloquial: "Te recuerda con qué nombre de usuario entraste y qué motor de Linux está moviendo tu computadora.",
  },
  {
    title: "12. Espacio en disco y memoria RAM",
    cmd: "df -h . && free -h",
    match: /\b(df|free)\b/,
    desc: "Consulta el espacio libre en disco y el uso actual de memoria RAM.",
    colloquial: "Revisa cuánto espacio libre te queda en el disco duro y cuánta memoria RAM estás gastando ahorita.",
  },
  {
    title: "13. Programas que usan más memoria",
    cmd: "ps aux --sort=-%mem | head -n 6",
    match: /\bps\b/,
    desc: "Lista los procesos activos ordenados del que más memoria consume al menor.",
    colloquial: "Saca el top 5 de los programas más 'glotones' de memoria RAM que están corriendo en este instante.",
  },
  {
    title: "14. Puertos abiertos en el equipo",
    cmd: "ss -tuln | head -n 10",
    match: /\bss\b/,
    desc: "Muestra los puertos TCP/UDP locales que están escuchando conexiones.",
    colloquial: "Te enseña qué 'puertas' de red tiene abiertas tu computadora esperando que algún programa local se conecte.",
  },
  {
    title: "15. Ver direcciones de red (IP)",
    cmd: "ip -br a",
    match: /\bip\b/,
    desc: "Muestra de forma resumida tus interfaces de red y sus direcciones IP.",
    colloquial: "Te da la tarjeta de presentación de tu Wi-Fi o cable de red, mostrando qué número IP tiene tu equipo.",
  },
  {
    title: "16. Estado del servicio de System Map",
    cmd: "systemctl --user status russel-map-web.service --no-pager",
    match: /\bsystemctl\b/,
    desc: "Consulta si el servidor en segundo plano de Russel System Management está activo.",
    colloquial: "Pregunta si el motor invisible que mantiene vivo a Russel System Management está trabajando bien o se detuvo.",
  },
  {
    title: "17. Comprobar base de datos SQLite",
    cmd: "./rsm check",
    match: /rsm\s+check/,
    desc: "Comprueba la integridad de SQLite y las claves foráneas sin modificar datos.",
    colloquial: "Le hace un chequeo médico rápido al archivo donde se guardan tus notas y mapas para confirmar que no esté dañado.",
  },
  {
    title: "18. Ver avisos pendientes del mapa",
    cmd: "./rsm alerts",
    match: /rsm\s+alerts/,
    desc: "Consulta desde la terminal las alertas o revisiones pendientes en System Map.",
    colloquial: "Pide la lista de pendientes que tienes en el mapa directamente aquí en la consola, sin tener que buscarlos a mano.",
  },
];

function shortCwd(cwd) {
  if (!cwd) return "~";
  if (termState.home && cwd === termState.home) return "~";
  if (termState.home && cwd.startsWith(termState.home + "/"))
    return "~" + cwd.slice(termState.home.length);
  return cwd;
}

function promptLabel() {
  const who = termState.user
    ? termState.user + (termState.host ? "@" + termState.host : "")
    : "usuario";
  return who + ":" + shortCwd(termState.cwd) + "$";
}

function openTerm(open = $("chatSide").hidden || !termPanel.isConnected) {
  if (open && typeof chatPanel !== "undefined" && chatPanel.isConnected) {
    chatPanel.remove();
    $("aiButton").setAttribute("aria-expanded", "false");
  }
  $("chatSide").hidden = !open;
  $("termButton").setAttribute("aria-expanded", String(open));
  document.body.classList.toggle("chatOpen", open);
  if (open) {
    $("chatSide").replaceChildren(termPanel);
    if (!termState.ready) setupTerm();
    $("termCmd").focus();
  } else {
    $("termButton").focus();
  }
  if ($("viewport")) layout();
}

function setupTerm() {
  termState.ready = true;
  termPanel.innerHTML = `
    <div class="termBar">
      <b>Terminal</b>
      <small id="termCwd">~</small>
      <div class="termBtns">
        <select id="termMode" aria-label="Modo de terminal">
          <option value="real">Terminal real</option>
          <option value="edu">Educativa (aislada)</option>
          <option value="sandbox">Práctica aislada</option>
        </select>
        <button type="button" id="termEdu" aria-pressed="false" hidden>Modo educativo</button>
        <button type="button" id="termResetSb" hidden title="Reiniciar directorio temporal de práctica">Reiniciar sandbox</button>
        <button type="button" id="termClear">Limpiar</button>
        <button type="button" id="termClose" aria-label="Cerrar terminal">✕</button>
      </div>
    </div>
    <div id="termEduBox" hidden></div>
    <div id="termAssistBox" hidden></div>
    <div id="termBody">
      <pre id="termOut" role="log" aria-label="Salida de terminal"></pre>
      <div class="termLine">
        <span id="termPrompt">$</span>
        <input id="termCmd" autocomplete="off" spellcheck="false" placeholder="Escribe un comando (Tab autocompleta)…">
      </div>
      <div id="termSuggest" hidden></div>
    </div>`;

  const body = $("termBody"),
    out = $("termOut"),
    input = $("termCmd"),
    cwdEl = $("termCwd"),
    promptEl = $("termPrompt"),
    suggestEl = $("termSuggest"),
    eduBtn = $("termEdu"),
    eduBox = $("termEduBox"),
    assistBox = $("termAssistBox");

  body.onclick = (e) => {
    if (!e.target.closest("input,button")) input.focus();
  };

  function showSuggestions(items, mode = "run") {
    if (!items || !items.length) {
      suggestEl.hidden = true;
      suggestEl.innerHTML = "";
      return;
    }
    suggestEl.hidden = false;
    const label = mode === "run" ? "¿Quisiste decir?:" : "Coincidencias:";
    suggestEl.innerHTML =
      "<span>" + label + "</span>" +
      items
        .map(
          (item) =>
            '<button type="button" class="sugBtn" data-val="' +
            E(item) +
            '">' +
            E(item) +
            "</button>",
        )
        .join("");
    suggestEl.querySelectorAll(".sugBtn").forEach((b) => {
      b.onclick = () => {
        const val = b.dataset.val;
        showSuggestions([]);
        if (mode === "run") {
          runCommand(val);
        } else {
          const idx = input.value.lastIndexOf(" ");
          input.value = (idx === -1 ? "" : input.value.slice(0, idx + 1)) + val;
          input.focus();
        }
      };
    });
  }

  const syncPrompt = () => {
    const label = promptLabel();
    promptEl.textContent = label;
    cwdEl.textContent = shortCwd(termState.cwd);
  };

  const append = (text, cls = "") => {
    if (!text) return;
    const span = document.createElement("span");
    if (cls) span.className = cls;
    span.textContent = text;
    out.append(span);
    body.scrollTop = body.scrollHeight;
  };

  function insertCmd(cmd) {
    input.value = cmd;
    termState.selectedTok = -1;
    termState.previewOpen = false;
    paintAssist();
    input.focus();
  }

  function paintAssist() {
    const mode = termState.assistMode;
    if (!termState.edu || mode === "free") {
      assistBox.hidden = true;
      assistBox.innerHTML = "";
      return;
    }
    assistBox.hidden = false;
    const modesHtml = `
      <div class="assistModes" role="group" aria-label="Modo de asistencia">
        ${[
          ["guided", "Guiado"],
          ["assisted", "Asistido"],
          ["practice", "Práctica"],
          ["free", "Libre"],
        ]
          .map(
            ([id, label]) =>
              `<button type="button" data-amode="${id}" class="${mode === id ? "on" : ""}">${label}</button>`,
          )
          .join("")}
        <button type="button" id="assistMeaning" class="${termState.colloquial ? "colActive" : ""}" title="Alternar explicación técnica/cotidiana">Significado</button>
      </div>`;

    if (mode === "practice") {
      assistBox.innerHTML =
        modesHtml +
        `<p class="assistNote">Modo Práctica: usa solo las pistas de la misión o lección para resolver por tu cuenta.</p>`;
      bindAssistEvents();
      return;
    }

    const activeCmd = input.value.trim() || termState.lastExec?.cmd || "";
    const ctxCmds = buildContextualCommands(termState.ctx);
    const showCtx = mode === "guided" || (mode === "assisted" && termState.lastExec && !termState.lastExec.ok);
    const ctxHtml = showCtx && ctxCmds.length
      ? `<div class="assistSec"><b>Comandos en esta carpeta (clic para insertar):</b><div class="ctxChips">${ctxCmds
          .map((c) => `<button type="button" data-ins="${E(c.cmd)}" title="${E(c.cmd)}">${E(c.label)}</button>`)
          .join("")}</div></div>`
      : "";

    const tokens = activeCmd ? parseCommandTokens(activeCmd) : [];
    const showAnat = mode === "guided" && tokens.length;
    let tokDetailHtml = "";
    if (showAnat && termState.selectedTok >= 0 && tokens[termState.selectedTok]) {
      const tok = tokens[termState.selectedTok];
      const meta = TOKEN_META[tok.type];
      const exp = explainToken(tok);
      tokDetailHtml = `<div class="tokDetail">
        <strong style="color:${meta.color}">${E(tok.text)} · ${E(meta.label)}</strong>
        <p>${E(termState.colloquial ? exp.simple : exp.tech)}</p>
        <small><b>Por qué se usa:</b> ${E(exp.why)} · <b>Si cambia o se quita:</b> ${E(exp.change)}</small>
      </div>`;
    }
    const anatHtml = showAnat
      ? `<div class="assistSec"><b>Comprender el comando (clic en cada parte):</b><div class="tokRow">${tokens
          .map(
            (t, i) =>
              `<button type="button" class="tokPill tok-${t.type}${termState.selectedTok === i ? " sel" : ""}" data-tok="${i}">${E(t.text)}</button>`,
          )
          .join("")}</div>${tokDetailHtml}</div>`
      : "";

    const pre = input.value.trim() ? previewCommand(input.value.trim()) : null;
    const preHtml = pre
      ? `<div class="assistRow"><button type="button" id="btnPreview">${termState.previewOpen ? "Ocultar qué hará" : "Qué hará antes de ejecutar"}</button><span class="lvl ${pre.levelCls}">${E(pre.level)}</span></div>` +
        (termState.previewOpen ? `<p class="assistNote">${E(pre.summary)}</p>` : "")
      : "";

    let postHtml = "";
    if (termState.lastExec && (mode === "guided" || !termState.lastExec.ok)) {
      const s = summarizeExecution(termState.lastExec.cmd, termState.lastExec.prevCwd, termState.lastExec.res);
      postHtml = `<div class="assistSec postBox ${s.ok ? "ok" : "err"}">
        <b>Resultado real:</b>
        <ul>${s.lines.map((l) => `<li>${E(l)}</li>`).join("")}</ul>
        ${s.next.length ? `<div class="ctxChips">${s.next.map((n) => `<button type="button" data-ins="${E(n)}">→ ${E(n)}</button>`).join("")}</div>` : ""}
      </div>`;
    }

    assistBox.innerHTML = modesHtml + ctxHtml + anatHtml + preHtml + postHtml;
    bindAssistEvents();
  }

  function bindAssistEvents() {
    assistBox.querySelectorAll("[data-amode]").forEach((b) => {
      b.onclick = () => {
        termState.assistMode = b.dataset.amode;
        paintEdu();
        paintAssist();
      };
    });
    const mBtn = $("assistMeaning");
    if (mBtn) {
      mBtn.onclick = () => {
        termState.colloquial = !termState.colloquial;
        paintEdu();
        paintAssist();
      };
    }
    assistBox.querySelectorAll("[data-ins]").forEach((b) => {
      b.onclick = () => insertCmd(b.dataset.ins);
    });
    assistBox.querySelectorAll("[data-tok]").forEach((b) => {
      b.onclick = () => {
        const idx = Number(b.dataset.tok);
        termState.selectedTok = termState.selectedTok === idx ? -1 : idx;
        paintAssist();
      };
    });
    const pBtn = $("btnPreview");
    if (pBtn) {
      pBtn.onclick = () => {
        termState.previewOpen = !termState.previewOpen;
        paintAssist();
      };
    }
  }

  async function refreshContext() {
    try {
      termState.ctx = await api("termContext", { cwd: termState.cwd, prevCwd: termState.prevCwd });
      paintAssist();
    } catch {}
  }

  function paintEdu(tip = "") {
    eduBox.hidden = !termState.edu;
    eduBtn.setAttribute("aria-pressed", String(termState.edu));
    eduBtn.classList.toggle("on", termState.edu);
    if (!termState.edu) return;
    const isMission = termState.eduTab === "missions";
    const tabsHtml = `
      <div class="eduTabs">
        <button type="button" id="tabLessons" class="${!isMission ? "on" : ""}">Lecciones (${eduSteps.length})</button>
        <button type="button" id="tabMissions" class="${isMission ? "on" : ""}">Misiones (${eduMissions.length})</button>
      </div>`;
    if (isMission) {
      const m = eduMissions[termState.mission];
      const progress = termState.missionDone.size + "/" + eduMissions.length + " misiones";
      eduBox.innerHTML = tabsHtml + `
        <div class="eduHead">
          <strong>${E(m.title)}</strong>
          <span>${progress}</span>
        </div>
        <p>${E(m.goal)}</p>
        <p class="eduColText">${E(m.explain)}</p>` +
        (termState.hintOpen ? `<code>${E(m.hint)}</code>` : "") + `
        <div class="eduActions">
          <button type="button" id="mHint">${termState.hintOpen ? "Ocultar pista" : "Ver pista"}</button>` +
          (termState.hintOpen ? `<button type="button" id="mCopy">Copiar pista</button>` : "") + `
          <button type="button" id="mHome">Ir al proyecto</button>
          <button type="button" id="mPrev" ${termState.mission === 0 ? "disabled" : ""}>←</button>
          <button type="button" id="mNext" ${termState.mission === eduMissions.length - 1 ? "disabled" : ""}>→</button>
        </div>
        <div class="eduDots">${eduMissions.map((ms, i) =>
          '<button type="button" data-mission="' + i + '" class="' +
          (i === termState.mission ? "cur " : "") + (termState.missionDone.has(i) ? "ok" : "") +
          '" title="' + E(ms.title) + '">' + (termState.missionDone.has(i) ? "✓" : i + 1) + "</button>"
        ).join("")}</div>` +
        (tip ? `<p class="eduTip">${E(tip)}</p>` : "");

      $("tabLessons").onclick = () => { termState.eduTab = "lessons"; paintEdu(); };
      $("tabMissions").onclick = () => { termState.eduTab = "missions"; paintEdu(); };
      $("mHint").onclick = () => { termState.hintOpen = !termState.hintOpen; paintEdu(tip); };
      if ($("mCopy")) $("mCopy").onclick = () => { input.value = m.hint; input.focus(); };
      $("mHome").onclick = () => runCommand("cd ~/Russel-System-Map");
      $("mPrev").onclick = () => { termState.mission = Math.max(0, termState.mission - 1); termState.hintOpen = false; paintEdu(); };
      $("mNext").onclick = () => { termState.mission = Math.min(eduMissions.length - 1, termState.mission + 1); termState.hintOpen = false; paintEdu(); };
      eduBox.querySelectorAll("[data-mission]").forEach((b) => {
        b.onclick = () => { termState.mission = Number(b.dataset.mission); termState.hintOpen = false; paintEdu(); };
      });
      return;
    }

    const s = eduSteps[termState.step];
    const progress = termState.done.size + "/" + eduSteps.length + " completados";
    const text = termState.colloquial ? s.colloquial : s.desc;
    eduBox.innerHTML = tabsHtml + `
      <div class="eduHead">
        <strong>${E(s.title)}</strong>
        <span>${progress}</span>
      </div>
      <p class="${termState.colloquial ? "eduColText" : ""}">${E(text)}</p>
      <code>${E(s.cmd)}</code>
      <div class="eduActions">
        <button type="button" id="eduRun" class="on">Ejecutar paso</button>
        <button type="button" id="eduCopy">Copiar al prompt</button>
        <button type="button" id="eduColloquial" class="${termState.colloquial ? "colActive" : ""}" aria-pressed="${termState.colloquial}">Significado</button>
        <button type="button" id="eduPrev" ${termState.step === 0 ? "disabled" : ""}>←</button>
        <button type="button" id="eduNext" ${termState.step === eduSteps.length - 1 ? "disabled" : ""}>→</button>
      </div>
      <div class="eduDots">${eduSteps.map((st, i) =>
        '<button type="button" data-step="' + i + '" class="' +
        (i === termState.step ? "cur " : "") + (termState.done.has(i) ? "ok" : "") +
        '" title="' + E(st.title) + '">' + (termState.done.has(i) ? "✓" : i + 1) + "</button>"
      ).join("")}</div>` +
      (tip ? `<p class="eduTip">${E(tip)}</p>` : "");

    $("tabLessons").onclick = () => { termState.eduTab = "lessons"; paintEdu(); };
    $("tabMissions").onclick = () => { termState.eduTab = "missions"; paintEdu(); };
    $("eduRun").onclick = () => runCommand(s.cmd);
    $("eduCopy").onclick = () => {
      input.value = s.cmd;
      input.focus();
    };
    $("eduColloquial").onclick = () => {
      termState.colloquial = !termState.colloquial;
      paintEdu(tip);
    };
    $("eduPrev").onclick = () => {
      termState.step = Math.max(0, termState.step - 1);
      paintEdu();
    };
    $("eduNext").onclick = () => {
      termState.step = Math.min(eduSteps.length - 1, termState.step + 1);
      paintEdu();
    };
    eduBox.querySelectorAll("[data-step]").forEach((b) => {
      b.onclick = () => {
        termState.step = Number(b.dataset.step);
        paintEdu();
      };
    });
  }

  async function switchTermMode(nextMode) {
    termState.mode = nextMode;
    termState.edu = nextMode === "edu";
    if (termState.edu && termState.assistMode === "free") termState.assistMode = "guided";
    const modeSel = $("termMode");
    if (modeSel) modeSel.value = nextMode;
    const resetBtn = $("termResetSb");
    if (resetBtn) resetBtn.hidden = nextMode === "real";
    paintEdu();
    paintAssist();
    try {
      const res = await api("termExec", { cmd: ":", mode: termState.mode });
      if (res.user) termState.user = res.user;
      if (res.host) termState.host = res.host;
      if (res.home) termState.home = res.home;
      if (res.cwd) termState.cwd = res.cwd;
      syncPrompt();
    } catch {}
    refreshContext();
    input.focus();
  }

  $("termMode").onchange = (e) => switchTermMode(e.target.value);
  $("termResetSb").onclick = async () => {
    try {
      const r = await api("termSandboxReset", {});
      termState.cwd = r.cwd;
      termState.home = r.home;
      syncPrompt();
      append("Entorno de práctica reiniciado.\n");
    } catch (err) {
      append(err.message + "\n", "termErr");
    }
  };
  eduBtn.onclick = () => switchTermMode(termState.edu ? "real" : "edu");
  $("termClose").onclick = () => openTerm(false);
  $("termClear").onclick = () => {
    out.textContent = "";
    input.focus();
  };

  api("termExec", { cmd: ":", mode: termState.mode })
    .then((res) => {
      termState.user = res.user || "";
      termState.host = res.host || "";
      termState.home = res.home || "";
      if (res.cwd) termState.cwd = res.cwd;
      syncPrompt();
      refreshContext();
    })
    .catch(() => {});

  async function mirrorCenter(cmd, prevCwd, res) {
    if (res.code || termState.mode !== "real") return;
    if (/(\.\/rsm\b|\bmkdir\b|\brmdir\b|\btouch\b|\brm\b|\bmv\b|\bcp\b)/.test(cmd)) {
      db = await api("state");
      byId = Object.fromEntries(db.nodes.map((n) => [n.id, n]));
    }
    const showDir = (dir) => {
      if (!dir) return;
      if (cur.page === "Archivos" && cur.path === dir) return render();
      go("Archivos", { path: dir, mode: cur.page === "Archivos" ? cur.mode : "hier" });
    };
    if (res.cwd && res.cwd !== prevCwd) return showDir(res.cwd);
    if (/\b(cd|pwd|ls|mkdir|rmdir|touch|cat|head|wc|grep|rm|echo)\b/.test(cmd)) {
      return showDir(res.cwd);
    }
    if (/\bsystemctl\b/.test(cmd)) return cur.page === "Servicios" ? render() : go("Servicios");
    if (/\b(ss|ip)\b/.test(cmd)) return cur.page === "Redes" ? render() : go("Redes");
    if (/\b(df|free|ps|whoami|uname)\b/.test(cmd))
      return cur.page === "Diagnóstico" ? render() : go("Diagnóstico");
    if (/rsm\s+alerts/.test(cmd))
      return cur.page === "Notificaciones" ? render() : go("Notificaciones");
    if (/rsm\s+check/.test(cmd))
      return cur.page === "Vista general" ? render() : go("Vista general");
  }

  async function runCommand(raw) {
    const cmd = raw.trim();
    if (!cmd || termState.busy) return;
    termState.history.push(cmd);
    if (termState.history.length > 100) termState.history.shift();
    termState.index = -1;
    input.value = "";
    if (cmd === "clear") {
      out.textContent = "";
      return;
    }
    const prevCwd = termState.cwd;
    showSuggestions([]);
    append(promptLabel() + " " + cmd + "\n", "termPrompt");
    termState.busy = true;
    input.disabled = true;
    let tip = "";
    try {
      let res = await api("termExec", { cmd, cwd: termState.cwd, mode: termState.mode });
      if (res.needs_confirm) {
        const ok = confirm(
          `${res.warning}\n\nMotivo: ${res.explanation}\n\nComando:\n${cmd}\n\n¿Deseas ejecutarlo en la terminal real?`,
        );
        if (!ok) {
          append("Ejecución cancelada por seguridad.\n", "termErr");
          return;
        }
        res = await api("termExec", {
          cmd,
          cwd: termState.cwd,
          mode: termState.mode,
          confirm_destructive: true,
        });
      }
      if (res.user) termState.user = res.user;
      if (res.host) termState.host = res.host;
      if (res.home) termState.home = res.home;
      if (res.cwd && res.cwd !== prevCwd) termState.prevCwd = prevCwd;
      if (res.cwd) termState.cwd = res.cwd;
      termState.lastExec = { cmd, prevCwd, res, ok: res.code === 0 };
      termState.selectedTok = -1;
      termState.previewOpen = false;
      syncPrompt();
      if (res.out) append(res.out.endsWith("\n") ? res.out : res.out + "\n");
      if (res.err) append(res.err.endsWith("\n") ? res.err : res.err + "\n", "termErr");
      if (res.code) {
        append("[código " + res.code + "]\n", "termErr");
        if (res.suggestions && res.suggestions.length) showSuggestions(res.suggestions, "run");
        if (res.code === 127) tip = "Comando no encontrado. Elige una coincidencia abajo o escribe ls / pwd.";
        else tip = "No se encontró esa ruta o hubo un error. Prueba una sugerencia o pulsa Tab para autocompletar.";
      } else if (termState.edu && termState.eduTab === "missions") {
        const m = eduMissions[termState.mission];
        let ok = true;
        if (m.needCwd && res.cwd !== m.needCwd) ok = false;
        if (m.needCwdSuffix && !res.cwd.endsWith(m.needCwdSuffix)) ok = false;
        if (ok && m.checkCmd) {
          const chk = await api("termExec", { cmd: m.checkCmd, cwd: res.cwd, mode: termState.mode });
          if (chk.code !== 0) ok = false;
        }
        if (ok) {
          termState.missionDone.add(termState.mission);
          termState.hintOpen = false;
          tip = "¡Misión completada! Pasando a la siguiente.";
          if (termState.mission < eduMissions.length - 1) termState.mission++;
          else tip = "¡Excelente! Completaste todas las misiones.";
        } else {
          tip = "Aún falta completar el objetivo de esta misión. Usa 'Ver pista' si lo necesitas.";
        }
      } else if (termState.edu) {
        const curStep = eduSteps[termState.step];
        if (curStep && curStep.match.test(cmd)) {
          termState.done.add(termState.step);
          tip = "¡Bien! Paso completado.";
          if (termState.step < eduSteps.length - 1) termState.step++;
        }
      }
      await mirrorCenter(cmd, prevCwd, res);
    } catch (err) {
      append(err.message + "\n", "termErr");
    } finally {
      termState.busy = false;
      input.disabled = false;
      if (termState.edu) paintEdu(tip);
      await refreshContext();
      body.scrollTop = body.scrollHeight;
      if (termPanel.isConnected) input.focus();
    }
  }

  input.oninput = () => {
    termState.selectedTok = -1;
    if (termState.edu && termState.assistMode === "guided") paintAssist();
  };

  input.onkeydown = async (e) => {
    if (e.key === "ArrowUp") {
      if (!termState.history.length) return;
      e.preventDefault();
      termState.index = Math.min(termState.history.length - 1, termState.index + 1);
      input.value = termState.history[termState.history.length - 1 - termState.index];
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      termState.index = Math.max(-1, termState.index - 1);
      input.value = termState.index === -1 ? "" : termState.history[termState.history.length - 1 - termState.index];
      return;
    }
    if (e.key === "Tab") {
      e.preventDefault();
      if (termState.busy) return;
      try {
        const res = await api("termComplete", { text: input.value, cwd: termState.cwd, mode: termState.mode });
        if (res.matches.length === 1) {
          input.value = res.head + res.matches[0];
          showSuggestions([]);
        } else if (res.matches.length > 1) {
          showSuggestions(res.matches.slice(0, 12), "fill");
        } else {
          showSuggestions([]);
        }
      } catch {}
      return;
    }
    if (e.key === "Escape") {
      openTerm(false);
      return;
    }
    if (e.key === "Enter") await runCommand(input.value);
  };
}
