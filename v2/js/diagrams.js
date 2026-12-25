let graph,
  zoom = 1,
  dx = 0,
  dy = 0,
  positions = {},
  manualPos = {},
  bounds = {},
  pathCache = {},
  diagramEditMode = false,
  saveLayoutTimer;
const getLayoutMap = () => {
  if (!db?.config?.diagram_layout || typeof db.config.diagram_layout !== "object") {
    if (db?.config) db.config.diagram_layout = { nodes: {}, wires: {} };
    else return { nodes: {}, wires: {} };
  }
  db.config.diagram_layout.nodes ||= {};
  db.config.diagram_layout.wires ||= {};
  return db.config.diagram_layout;
};
function saveCustomLayout() {
  clearTimeout(saveLayoutTimer);
  saveLayoutTimer = setTimeout(() => {
    api("config", { values: { diagram_layout: getLayoutMap() } }).catch(() => {});
  }, 200);
}
const areaNode = (
  name,
  sub,
  id = name,
  action = "go",
  ico = sections[name],
  cl = "orange",
) => ({ label: name, sub, id, action, ico, cl });
const item = (id, action = "select", sub) => {
  let n = find(id);
  return n
    ? {
        label: n.name,
        id,
        action,
        ico: sym(n),
        cl: tint(shade(n)),
        sub: sub || shade(n),
      }
    : null;
};
function diagram(levels, edges = [], rel = false) {
  levels = levels.map((l) => l.filter(Boolean)).filter((l) => l.length);
  if (!levels.length) return empty();
  graph = {
    edges,
    rel,
    key: [
      cur.page,
      currentMode(),
      brief(),
      cur.group,
      cur.offset,
      cur.root,
      cur.tab,
      cur.focus,
    ].join("|"),
  };
  const html = levels
    .map(
      (l) =>
        '<div class="layer">' +
        l
          .map(
            (n) =>
              '<button class="node ' +
              (n.id === cur.id ? "selected" : "") +
              '" data-n="' +
              E(n.id) +
              '"' +
              attr(n.action, n.id) +
              ">" +
              icon(n.ico, n.cl) +
              "<div><b>" +
              E(n.label) +
              "</b><small>" +
              E(n.sub) +
              "</small></div></button>",
          )
          .join("") +
        "</div>",
    )
    .join("");
  return (
    '<div id="viewport" class="' + (diagramEditMode ? "editMode" : "") + '"><div id="canvas"><svg id="wires"></svg>' +
    html +
    '</div></div><div class="zoom"><div class="buttons">' +
    btn("−", "minus") +
    btn("100 %", "fit", "", "", "scale") +
    btn("+", "plus") +
    btn("Modo edición", "toggleEditMode", "", "move", diagramEditMode ? "on" : "") +
    btn("Restablecer", "resetLayout", "", "rotate-ccw") +
    '</div><canvas id="mini" width="164" height="100" title="Minimapa"></canvas></div>'
  );
}
function transform() {
  if (!$("canvas")) return;
  $("canvas").style.transform =
    "translate(" + dx + "px," + dy + "px) scale(" + zoom + ")";
  document.querySelector(".scale").textContent = Math.round(zoom * 100) + " %";
  positions[graph.key] = { dx, dy, zoom };
  const c = $("mini").getContext("2d"),
    w = $("canvas").offsetWidth,
    h = $("canvas").offsetHeight;
  c.clearRect(0, 0, 164, 100);
  c.fillStyle = "#888f98";
  for (const b of document.querySelectorAll(".node"))
    c.fillRect(
      (b.offsetLeft / w) * 164,
      ((b.parentElement.offsetTop + b.offsetTop) / h) * 100,
      (b.offsetWidth / w) * 164,
      (b.offsetHeight / h) * 100,
    );
  c.strokeStyle = "#fb650f";
  c.lineWidth = 3;
  c.strokeRect(
    (-dx / zoom / w) * 164,
    (-dy / zoom / h) * 100,
    ($("viewport").clientWidth / zoom / w) * 164,
    ($("viewport").clientHeight / zoom / h) * 100,
  );
}
function fit(userAction = false) {
  const v = $("viewport"),
    c = $("canvas");
  if (!v || !c || !v.clientWidth || !v.clientHeight || !c.offsetWidth || !c.offsetHeight) return;
  zoom = Math.max(
    0.25,
    Math.min(
      1.85,
      (v.clientWidth - 24) / c.offsetWidth,
      (v.clientHeight - 24) / c.offsetHeight,
    ),
  );
  dx = (v.clientWidth - c.offsetWidth * zoom) / 2;
  dy = Math.max(10, (v.clientHeight - c.offsetHeight * zoom) / 2);
  if (userAction && graph) delete manualPos[graph.key];
  transform();
}
function scale(f, x, y) {
  const v = $("viewport");
  if (!v) return;
  x = x ?? v.clientWidth / 2;
  y = y ?? v.clientHeight / 2;
  const z = Math.max(0.18, Math.min(3, zoom * f));
  dx = x - ((x - dx) * z) / zoom;
  dy = y - ((y - dy) * z) / zoom;
  zoom = z;
  if (graph) manualPos[graph.key] = true;
  transform();
}
function orthoPath(pts, r = 8) {
  const clean = pts.filter(
    (pt, i) => !i || pt[0] !== pts[i - 1][0] || pt[1] !== pts[i - 1][1],
  );
  if (clean.length < 2) return "";
  let d = `M${clean[0][0]} ${clean[0][1]}`;
  for (let i = 1; i < clean.length - 1; i++) {
    const [ax, ay] = clean[i - 1],
      [bx, by] = clean[i],
      [cx, cy] = clean[i + 1];
    const d1 = Math.hypot(bx - ax, by - ay),
      d2 = Math.hypot(cx - bx, cy - by);
    const cr = Math.min(r, d1 / 2, d2 / 2);
    if (cr < 1) {
      d += ` L${bx} ${by}`;
      continue;
    }
    const sx = bx - ((bx - ax) / d1) * cr,
      sy = by - ((by - ay) / d1) * cr;
    const ex = bx + ((cx - bx) / d2) * cr,
      ey = by + ((cy - by) / d2) * cr;
    d += ` L${sx.toFixed(1)} ${sy.toFixed(1)} Q${bx} ${by} ${ex.toFixed(1)} ${ey.toFixed(1)}`;
  }
  const last = clean[clean.length - 1];
  return d + ` L${last[0]} ${last[1]}`;
}
function layout() {
  const v = $("viewport"),
    c = $("canvas"),
    layers = [...c.querySelectorAll(".layer")];
  const canvasW = Math.max(
    760,
    Math.min(5, layers.length ? Math.max(...layers.map((l) => l.children.length)) : 3) * 214 + 96,
  );
  c.style.width = canvasW + "px";
  const lay = getLayoutMap();
  const savedNodes = (lay.nodes[graph.key] ||= {});
  const savedWires = (lay.wires[graph.key] ||= {});
  const applyNodeOffset = (el) => {
    const off = savedNodes[el.dataset.n];
    const ox = Number(off?.dx || 0),
      oy = Number(off?.dy || 0);
    el.dataset.ox = String(ox);
    el.dataset.oy = String(oy);
    el.style.transform = ox || oy ? `translate(${ox}px, ${oy}px)` : "";
  };
  c.querySelectorAll(".node").forEach(applyNodeOffset);
  const relPos = (el) => {
    let x = el.offsetLeft, y = el.offsetTop, p = el.offsetParent;
    while (p && p !== c) {
      x += p.offsetLeft;
      y += p.offsetTop;
      p = p.offsetParent;
    }
    x += Number(el.dataset.ox || 0);
    y += Number(el.dataset.oy || 0);
    return { x: x + el.offsetWidth / 2, y, w: el.offsetWidth, h: el.offsetHeight };
  };
  const WIRE_PALETTE = [
    "#2563eb",
    "#16a34a",
    "#9333ea",
    "#0891b2",
    "#db2777",
    "#d97706",
    "#4f46e5",
    "#0d9488",
    "#dc2626",
    "#65a30d",
    "#0284c7",
    "#c026d3",
  ];
  const semanticColorIdx = (a, b, type, proof, fallbackIdx) => {
    const t = `${type || ""} ${proof || ""}`.toLowerCase();
    if (/error|fallo|alerta|crític/.test(t)) return [8, 5][fallbackIdx % 2];
    if (/ia|modelo|ollama|gemini|nvidia|ashley/.test(`${a} ${b} ${t}`.toLowerCase()) && graph.rel)
      return [2, 11][fallbackIdx % 2];
    if (/comprobada|ejecución|servicio/.test(t)) return [1, 7][fallbackIdx % 2];
    if (/utiliza|dependencia|lee|contiene|almacena/.test(t)) return [0, 10, 3, 6][fallbackIdx % 4];
    return fallbackIdx % WIRE_PALETTE.length;
  };
  const wiresEl = $("wires");
  let activeNodeDrag = null,
    activeWireDrag = null,
    drag = null;
  const focusWires = (nodeId, edgePair) => {
    const paths = [...wiresEl.querySelectorAll(".wirePath")];
    const active = Boolean(nodeId || edgePair);
    wiresEl.classList.toggle("wireFocus", active);
    for (const wp of paths) {
      const match = edgePair
        ? wp.dataset.a === edgePair[0] && wp.dataset.b === edgePair[1]
        : nodeId && (wp.dataset.a === nodeId || wp.dataset.b === nodeId);
      wp.classList.toggle("activeWire", Boolean(match));
    }
  };
  function drawWires() {
    const points = new Map(
      [...c.querySelectorAll(".node")].map((b) => [b.dataset.n, relPos(b)]),
    );
    let html =
      '<defs>' +
      '<marker id="arrow-accent" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6" fill="var(--accent)"/></marker>' +
      WIRE_PALETTE.map(
        (col, idx) =>
          `<marker id="arrow-c${idx}" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6" fill="${col}"/></marker>`,
      ).join("") +
      "</defs>";
    const validEdges = graph.edges.filter(([a, b]) => points.has(a) && points.has(b));
    const outTotals = new Map();
    for (const [a] of validEdges) outTotals.set(a, (outTotals.get(a) || 0) + 1);
    const outSeen = new Map();
    const hasHighlight = validEdges.some(([a, b]) => cur.id === a || cur.id === b);
    let edgeIdx = 0, leftIdx = 0, rightIdx = 0;
    for (const [a, b, type, proof] of validEdges) {
      const p = points.get(a),
        q = points.get(b),
        edgeKey = a + "->" + b,
        wOff = savedWires[edgeKey] || {};
      const wox = Number(wOff.ox || 0),
        woy = Number(wOff.oy || 0);
      const colorIdx = semanticColorIdx(a, b, type, proof, edgeIdx);
      const color = WIRE_PALETTE[colorIdx];
      const outRank = outSeen.get(a) || 0;
      outSeen.set(a, outRank + 1);
      const outTotal = outTotals.get(a) || 1;
      const spread = Math.min(12, 86 / Math.max(1, outTotal));
      const sx = Math.round(p.x + (outRank - (outTotal - 1) / 2) * spread);
      const y = p.y + p.h,
        sameCol = Math.abs(q.x - p.x) < 28 && q.y > y,
        direct = q.y > y && (q.y - y < 120 || !graph.rel),
        m = Math.round(y + Math.min(34, Math.max(14, (q.y - y) * 0.45))) + ((edgeIdx % 3) - 1) * 4 + woy,
        highlight = cur.id === a || cur.id === b;
      const goRight = q.x > p.x + 12;
      const lane = goRight ? rightIdx++ : leftIdx++;
      let pts;
      if (sameCol && q.y - y > 130) {
        const spineX = Math.round(p.x - (p.w || 180) / 2 - 14 - (outRank % 3) * 4) + wox;
        const qLeft = Math.round(q.x - (q.w || 180) / 2);
        const qMidY = Math.round(q.y + (q.h || 70) / 2);
        pts = [[p.x - (p.w || 180) / 4, y], [p.x - (p.w || 180) / 4, y + 12 + woy], [spineX, y + 12 + woy], [spineX, qMidY], [qLeft, qMidY]];
      } else if (direct) {
        const sxW = sx + wox;
        pts = [[sxW, y], [sxW, m], [q.x, m], [q.x, q.y]];
      } else {
        const gx = (goRight ? canvasW - 10 - (lane % 6) * 7 : 10 + (lane % 6) * 7) + wox;
        const yOut = 10 + (lane % 5) * 6 + woy;
        const yIn = 14 + (lane % 5) * 6;
        pts = [[sx, y], [sx, y + yOut], [gx, y + yOut], [gx, q.y - yIn], [q.x, q.y - yIn], [q.x, q.y]];
      }
      const path = orthoPath(pts);
      const dashed = proof && /Inferida|Pendiente/.test(proof);
      const stroke = highlight ? "var(--accent)" : color;
      const markerId = highlight ? "arrow-accent" : `arrow-c${colorIdx}`;
      const opacity = hasHighlight ? (highlight ? "1" : "0.45") : "0.9";
      html +=
        '<path class="' +
        (highlight ? "wirePath highlightWire" : "wirePath") +
        '" data-edge="' +
        E(edgeKey) +
        '" data-a="' +
        E(a) +
        '" data-b="' +
        E(b) +
        '" d="' +
        path +
        '" stroke="' +
        stroke +
        '" stroke-width="' +
        (highlight ? 2.5 : 1.9) +
        '" stroke-opacity="' +
        opacity +
        '" stroke-linecap="round" stroke-linejoin="round" fill="none" ' +
        (dashed ? 'stroke-dasharray="5 5"' : "") +
        (graph.rel ? ` marker-end="url(#${markerId})"` : "") +
        "></path>" +
        '<path class="wireHit" data-edge="' +
        E(edgeKey) +
        '" data-a="' +
        E(a) +
        '" data-b="' +
        E(b) +
        '" d="' +
        path +
        '"><title>' +
        E([a, "→", b, type, proof, "Arrastra para mover la línea"].filter(Boolean).join(" · ")) +
        "</title></path>";
      edgeIdx += 1;
      if (
        (graph.rel || graph.showEdgeLabels) &&
        type &&
        type !== "Conexiones" &&
        direct
      )
        html +=
          '<text x="' +
          q.x +
          '" y="' +
          (q.y - 12) +
          '" text-anchor="middle">' +
          E(type) +
          "</text>";
    }
    wiresEl.innerHTML = html;
    wiresEl.querySelectorAll(".wireHit").forEach((wh) => {
      wh.onpointerenter = () => {
        if (!activeWireDrag) focusWires(null, [wh.dataset.a, wh.dataset.b]);
      };
      wh.onpointerleave = () => {
        if (!activeWireDrag) focusWires(null, null);
      };
      wh.onpointerdown = (e) => {
        if (!diagramEditMode) return;
        e.stopPropagation();
        const ek = wh.dataset.edge;
        const curW = savedWires[ek] || { ox: 0, oy: 0 };
        activeWireDrag = {
          edgeKey: ek,
          a: wh.dataset.a,
          b: wh.dataset.b,
          startX: e.clientX,
          startY: e.clientY,
          origOx: Number(curW.ox || 0),
          origOy: Number(curW.oy || 0),
        };
        wiresEl.classList.add("wireDragging");
        focusWires(null, [wh.dataset.a, wh.dataset.b]);
        v.setPointerCapture(e.pointerId);
      };
    });
  }
  drawWires();
  let aiPopTimer, aiHideTimer;
  const getAiPop = () => {
    let pop = $("nodeAiPop");
    if (!pop) {
      pop = document.createElement("div");
      pop.id = "nodeAiPop";
      pop.hidden = true;
      pop.onpointerenter = () => clearTimeout(aiHideTimer);
      pop.onpointerleave = () => {
        clearTimeout(aiHideTimer);
        aiHideTimer = setTimeout(() => (pop.hidden = true), 180);
      };
      v.appendChild(pop);
    }
    return pop;
  };
  const hideAiPop = () => {
    clearTimeout(aiPopTimer);
    clearTimeout(aiHideTimer);
    const pop = $("nodeAiPop");
    if (pop) pop.hidden = true;
  };
  const getCustomAiQuestions = () =>
    Array.isArray(db?.config?.custom_ai_questions) ? db.config.custom_ai_questions : [];
  const saveCustomAiQuestions = (list) => {
    if (db?.config) db.config.custom_ai_questions = list;
    return api("config", { values: { custom_ai_questions: list } }).catch(() => {});
  };
  const openAddAiQuestionModal = (sampleLabel, clsMeta) => {
    hideAiPop();
    const catName = clsMeta?.category || "";
    const subName = clsMeta?.subcategory || "";
    modal(
      "Agregar pregunta común para IA",
      '<form id="aiQForm" class="fields">' +
        '<label class="wide">Pregunta con variables dinámicas<textarea id="customAiQInput" rows="2" required placeholder="Ej. ¿Cómo optimizar {nombre} ({subcategoria}, versión {version})?"></textarea></label>' +
        '<small class="wide">Variables: <code>{nombre}</code>, <code>{tipo}</code>, <code>{categoria}</code>, <code>{subcategoria}</code>, <code>{version}</code>, <code>{fabricante}</code>, <code>{capacidad}</code>, <code>{estado}</code>, <code>{ruta}</code>, <code>{dependencias}</code>, <code>{ultimo_error}</code>, <code>{uso_actual}</code>.</small>' +
        '<label class="wide">Dónde mostrarla<select id="customAiQScope">' +
        '<option value="all">En todos los elementos y secciones</option>' +
        '<option value="item">Solo en componentes concretos</option>' +
        '<option value="area">Solo en secciones del mapa</option>' +
        (catName ? `<option value="category:${E(catName)}">Solo en categoría: ${E(catName)}</option>` : "") +
        (subName ? `<option value="subcategory:${E(subName)}">Solo en subcategoría: ${E(subName)}</option>` : "") +
        "</select></label>" +
        '<div class="wide row between"><button type="button" data-do="close">Cancelar</button><button type="submit" class="on">Guardar pregunta</button></div>' +
      "</form>",
    );
    const form = $("aiQForm");
    if (form) {
      form.onsubmit = async (ev) => {
        ev.preventDefault();
        const text = $("customAiQInput").value.trim();
        const scopeVal = $("customAiQScope").value || "all";
        if (!text) return;
        const list = [...getCustomAiQuestions(), { text, scope: scopeVal }];
        await saveCustomAiQuestions(list);
        $("dlg").close();
        toast("Pregunta personalizada guardada.");
      };
      $("customAiQInput")?.focus();
    }
  };
  let rceDepth = "avanzado";
  let rceRedact = false;
  let rceReqSeq = 0;
  const openRceContextPreview = async (targetObj, questionText) => {
    hideAiPop();
    const prov = typeof $("provider") !== "undefined" && $("provider")?.value ? $("provider").value : "ollama";
    const isExt = !["ollama", "local", ""].includes(String(prov).toLowerCase());
    if (isExt && !rceRedact) rceRedact = true;
    const renderPreview = async (enabledGroups = null) => {
      const built = await api("rcePrompt", {
        target: targetObj,
        question: questionText || `Analiza ${targetObj.label || "este componente"}`,
        depth: rceDepth,
        redact: rceRedact,
        provider: prov,
        enabled_groups: enabledGroups,
      });
      const ctx = built.context || {};
      const val = ctx.validation || {};
      const tok = built.token_estimate || {};
      const cols = ctx.collectors_used || [];
      const excl = built.excluded_sensitive || [];
      const allCols = ["hardware", "performance", "storage", "artificial_intelligence", "networks", "security", "applications", "projects", "files", "containers", "incidents"];
      const chkHtml = allCols
        .map((g) => `<label class="rceGrpChk"><input type="checkbox" value="${E(g)}"${cols.includes(g) ? " checked" : ""}> ${E(g)}</label>`)
        .join("");
      modal(
        `Inspector de contexto RCE 2.0 · ${built.label}`,
        `<div class="fields">
          <div class="wide"><small><b>Clasificación:</b> ${E(built.classification.category)} → ${E(built.classification.subcategory)} (${E(built.classification.confidence)}) · <b>Intención:</b> ${E((ctx.intent?.intents || []).join(", "))}</small></div>
          <div class="wide"><small><b>Proveedor:</b> ${E(ctx.provider?.provider || prov)} (${ctx.provider?.is_external ? "Externo · Privacidad recomendada" : "Local"}) · <b>Tokens aprox.:</b> ~${tok.estimated_tokens || 0} (${tok.exact ? "exacto" : "estimado"})</small></div>
          <div class="wide"><small><b>Evidencias:</b> ${val.total || 0} (${val.observadas || 0} observadas, ${(val.faltantes || []).length} faltantes, ${(val.desactualizadas || []).length} desactualizadas) · <b>Sensibles excluidos:</b> ${excl.length ? E(excl.join(", ")) : "Ninguno"}</small></div>
          <div class="wide"><small><b>Recolectores activos:</b></small><div id="rceGrpBox" class="row wrap">${chkHtml}</div></div>
          <label class="wide">Prompt final estructurado<textarea id="rcePreviewTxt" rows="11" readonly>${E(built.prompt)}</textarea></label>
          <div class="wide row between">
            <button type="button" data-do="close">Cerrar</button>
            <div class="row">
              <button type="button" id="rceRebuildBtn">Actualizar contexto</button>
              <button type="button" id="rceCopyBtn">Copiar prompt</button>
              <button type="button" id="rceSendBtn" class="on">Enviar al Chat IA</button>
            </div>
          </div>
        </div>`,
      );
      $("rceRebuildBtn").onclick = () => {
        const picked = Array.from(document.querySelectorAll("#rceGrpBox input:checked")).map((x) => x.value);
        renderPreview(picked);
      };
      $("rceCopyBtn").onclick = () => {
        navigator.clipboard?.writeText($("rcePreviewTxt").value);
        toast("Prompt estructurado copiado.");
      };
      $("rceSendBtn").onclick = () => {
        const txt = $("rcePreviewTxt").value;
        $("dlg").close();
        openChat(true);
        const inp = $("question");
        if (inp) {
          inp.value = txt;
          inp.focus();
        }
      };
    };
    try {
      await renderPreview(null);
    } catch (err) {
      toast(err.message || "No se pudo generar la vista previa de contexto.");
    }
  };
  const renderCieRelevanceHtml = (rceData) => {
    const ci = rceData?.component_intelligence;
    if (!ci?.relevance?.visible || !Array.isArray(ci.findings) || !ci.findings.length) return "";
    const rows = ci.findings
      .slice(0, 4)
      .map(
        (f) =>
          `<div class="cieFindRow"><b>${E(f.title)}:</b> <span>${E(f.value)}</span> <small>(${E(f.source)})</small></div>`,
      )
      .join("");
    return (
      `<div class="cieRelBox">` +
      `<div class="cieRelHead">${icon("radar")}<strong>Relevancia detectada</strong><small>${E(ci.inspection_status || "verified")}</small></div>` +
      `<div class="cieRelList">${rows}</div>` +
      `</div>`
    );
  };
  window.openRceForTarget = async (targetObj) => {
    const label = targetObj?.label || targetObj?.id || "Elemento";
    try {
      const rceData = await api("rceQuestions", { target: targetObj, depth: rceDepth });
      const cls = rceData?.classification || { category: "Elemento", subcategory: "General", confidence: "Media" };
      const byPurpose = rceData?.by_purpose || {};
      const relHtml = renderCieRelevanceHtml(rceData);
      const groupsHtml = Object.entries(byPurpose)
        .map(
          ([purpose, list]) =>
            `<div class="aiPopGroup"><div class="aiPopGroupTitle">${E(purpose)}</div>` +
            list
              .slice(0, 4)
              .map(
                (q) =>
                  `<button type="button" class="aiPopQ rceModalQ" data-q="${E(q.text)}" data-depth="${E(q.suggested_depth || rceDepth)}">` +
                  icon(q.custom ? "star" : "message-circle-question") +
                  `<span>${q.adaptive ? '<span class="aiPopAdapt">⚡</span>' : ""}${E(q.text)}</span></button>`,
              )
              .join("") +
            "</div>",
        )
        .join("");
      modal(
        `CIE · RCE 2.0 · ${label}`,
        `<div class="fields">
          <div class="wide"><small><b>Clasificación:</b> ${E(cls.category)} → ${E(cls.subcategory)} (${E(cls.confidence || "Alta")})</small></div>
          ${relHtml ? `<div class="wide">${relHtml}</div>` : ""}
          <div class="wide row">
            <select id="rceModalDepth">
              <option value="basico"${rceDepth === "basico" ? " selected" : ""}>Contexto: Básico</option>
              <option value="avanzado"${rceDepth === "avanzado" ? " selected" : ""}>Contexto: Avanzado</option>
              <option value="completo"${rceDepth === "completo" ? " selected" : ""}>Contexto: Completo</option>
            </select>
            <label class="rceRedactLbl"><input type="checkbox" id="rceModalRedact"${rceRedact ? " checked" : ""}> Privado</label>
            <button type="button" id="rceModalPreviewBtn">Revisar contexto</button>
          </div>
          <div class="wide aiPopList">${groupsHtml}</div>
          <div class="wide row between">
            <button type="button" data-do="close">Cerrar</button>
            <button type="button" id="rceModalAddQBtn">+ Agregar pregunta</button>
          </div>
        </div>`,
      );
      $("rceModalDepth").onchange = (e) => {
        rceDepth = e.target.value;
        window.openRceForTarget(targetObj);
      };
      $("rceModalRedact").onchange = (e) => {
        rceRedact = e.target.checked;
      };
      $("rceModalPreviewBtn").onclick = () => {
        $("dlg").close();
        openRceContextPreview(targetObj, "");
      };
      $("rceModalAddQBtn").onclick = () => {
        $("dlg").close();
        openAddAiQuestionModal(label, cls);
      };
      document.querySelectorAll(".rceModalQ").forEach((qb) => {
        qb.onclick = async () => {
          const qText = qb.dataset.q;
          const qDepth = qb.dataset.depth || rceDepth;
          $("dlg").close();
          openChat(true);
          const inp = $("question");
          if (inp) {
            inp.value = `${qText}\n\nPreparando contexto verificado (RCE 2.0)…`;
            try {
              const built = await api("rcePrompt", {
                target: targetObj,
                question: qText,
                depth: qDepth,
                redact: rceRedact,
              });
              inp.value = built.prompt;
            } catch {
              inp.value = `${qText}\n\nComponente: ${label}`;
            }
            inp.focus();
          }
        };
      });
      if (typeof icons === "function") icons();
    } catch (err) {
      toast(err.message || "No se pudo consultar RCE 2.0.");
    }
  };
  const showAiPop = async (nodeEl) => {
    if (diagramEditMode) return;
    const reqId = ++rceReqSeq;
    const pop = getAiPop();
    const nid = nodeEl.dataset.n || "";
    const action = nodeEl.dataset.do || "";
    const label = nodeEl.querySelector("b")?.textContent?.trim() || nid;
    const sub = nodeEl.querySelector("small")?.textContent?.trim() || "";
    const iconEl = nodeEl.querySelector("[data-lucide], svg[class*='lucide-']");
    const nodeIcon =
      nodeEl.dataset.icon ||
      iconEl?.getAttribute("data-lucide") ||
      (iconEl?.getAttribute("class")?.match(/lucide-([a-z0-9-]+)/)?.[1] || "");
    const itemNode = find(nid);
    const targetObj = {
      id: nid,
      label,
      page: cur.page,
      action,
      icon: nodeIcon,
      path: itemNode?.path || (nid.startsWith("/") ? nid : ""),
    };
    pop.innerHTML =
      '<div class="aiPopHead">' +
      icon("sparkles") +
      '<div><strong>Pregúntale a la IA <span class="aiPopLvl">RCE</span></strong><small>' +
      E(label) +
      "</small></div></div>" +
      '<div class="aiPopList"><small class="muted">Analizando contexto real…</small></div>';
    if (typeof icons === "function") icons();
    pop.hidden = false;
    const positionPop = () => {
      const vr = v.getBoundingClientRect(),
        nr = nodeEl.getBoundingClientRect();
      const pw = pop.offsetWidth || 310,
        ph = pop.offsetHeight || 240;
      let left = nr.right - vr.left + 10;
      if (left + pw > vr.width - 10) left = Math.max(10, nr.left - vr.left - pw - 10);
      let top = nr.top - vr.top;
      if (top + ph > vr.height - 10) top = Math.max(10, vr.height - ph - 10);
      pop.style.left = Math.round(left) + "px";
      pop.style.top = Math.round(Math.max(10, top)) + "px";
    };
    positionPop();

    let rceData = null;
    try {
      rceData = await api("rceQuestions", { target: targetObj, depth: rceDepth });
    } catch {
      rceData = null;
    }
    if (pop.hidden || reqId !== rceReqSeq) return;
    const cls = rceData?.classification || {
      category: itemNode?.kind || "Área",
      subcategory: sub || "General",
      confidence: "Media",
      provisional: !itemNode,
    };
    const byPurpose = rceData?.by_purpose || {
      Conocimiento: [
        { text: `¿Qué función real cumple «${label}» en mi sistema?`, purpose: "Conocimiento" },
        { text: `¿Qué dependencias o estado actual tiene «${label}»?`, purpose: "Dependencias" },
      ],
    };
    const groupsHtml = Object.entries(byPurpose)
      .map(
        ([purpose, list]) =>
          `<div class="aiPopGroup"><div class="aiPopGroupTitle">${E(purpose)}</div>` +
          list
            .slice(0, 4)
            .map((q) => {
              const badge = q.adaptive ? '<span class="aiPopAdapt" title="' + E(q.adaptive_reason || "Adaptativa") + '">⚡</span>' : "";
              const delBtn = q.custom
                ? `<button type="button" class="aiPopDel" data-delq="${q.custom_index}" title="Eliminar pregunta" aria-label="Eliminar pregunta">✕</button>`
                : "";
              return (
                '<div class="aiPopCustomRow">' +
                '<button type="button" class="aiPopQ' +
                (q.custom ? " aiPopCustomQ" : "") +
                '" data-qid="' +
                E(q.id || "") +
                '" data-q="' +
                E(q.text) +
                '" data-depth="' +
                E(q.suggested_depth || rceDepth) +
                '">' +
                icon(q.custom ? "star" : "message-circle-question") +
                "<span>" +
                badge +
                E(q.text) +
                "</span></button>" +
                delBtn +
                "</div>"
              );
            })
            .join("") +
          "</div>",
      )
      .join("");

    const relPopHtml = renderCieRelevanceHtml(rceData);
    pop.innerHTML =
      '<div class="aiPopHead">' +
      icon("sparkles") +
      '<div><strong>RCE 2.0 · Pregúntale a la IA <span class="aiPopLvl">' +
      E(cls.subcategory || cls.category) +
      (cls.provisional ? " · Provisional" : ` · ${E(cls.confidence || "Alta")}`) +
      "</span></strong><small>" +
      E(label) +
      "</small></div></div>" +
      relPopHtml +
      '<div class="aiPopControls">' +
      '<select id="rceDepthSel" aria-label="Nivel de contexto">' +
      `<option value="basico"${rceDepth === "basico" ? " selected" : ""}>Contexto: Básico</option>` +
      `<option value="avanzado"${rceDepth === "avanzado" ? " selected" : ""}>Contexto: Avanzado</option>` +
      `<option value="completo"${rceDepth === "completo" ? " selected" : ""}>Contexto: Completo</option>` +
      "</select>" +
      `<label class="rceRedactLbl" title="Ocultar usuario, rutas personales e IPs antes de enviar a IA externa"><input type="checkbox" id="rceRedactChk"${rceRedact ? " checked" : ""}> Privado</label>` +
      "</div>" +
      '<div class="aiPopList">' +
      groupsHtml +
      '<div class="aiPopActions">' +
      '<button type="button" class="aiPopAddBtn" id="rcePreviewBtn">' +
      icon("eye") +
      "<span>Revisar contexto</span></button>" +
      '<button type="button" class="aiPopAddBtn" id="rceMoreAiBtn">' +
      icon("sparkles") +
      "<span>Más con IA</span></button>" +
      '<button type="button" class="aiPopAddBtn" id="aiPopAddBtn">' +
      icon("plus") +
      "<span>Agregar pregunta</span></button>" +
      "</div></div>";
    if (typeof icons === "function") icons();
    positionPop();

    $("rceDepthSel").onchange = (e) => {
      e.stopPropagation();
      rceDepth = e.target.value;
      showAiPop(nodeEl);
    };
    $("rceRedactChk").onchange = (e) => {
      e.stopPropagation();
      rceRedact = e.target.checked;
    };
    $("rcePreviewBtn").onclick = (e) => {
      e.stopPropagation();
      openRceContextPreview(targetObj, "");
    };
    $("rceMoreAiBtn").onclick = async (e) => {
      e.stopPropagation();
      const extraPrompt = await api("rcePrompt", {
        target: targetObj,
        question: `Genera 4 preguntas técnicas adicionales y prácticas (sin repetir las obvias) que debería hacer sobre «${label}» (${cls.subcategory}) considerando su estado real.`,
        depth: rceDepth,
        redact: rceRedact,
      });
      hideAiPop();
      openChat(true);
      const inp = $("question");
      if (inp) {
        inp.value = extraPrompt.prompt;
        inp.focus();
      }
    };

    pop.querySelectorAll(".aiPopQ").forEach((qb) => {
      qb.onclick = async (e) => {
        e.stopPropagation();
        const qText = qb.dataset.q;
        const qId = qb.dataset.qid || "";
        hideAiPop();
        openChat(true);
        const inp = $("question");
        if (inp) {
          inp.value = `${qText}\n\nPreparando contexto verificado (RCE)…`;
          try {
            const prov = typeof $("provider") !== "undefined" && $("provider")?.value ? $("provider").value : "ollama";
            const built = await api("rcePrompt", {
              target: targetObj,
              question: qText,
              question_id: qId,
              depth: rceDepth,
              redact: rceRedact,
              provider: prov,
            });
            inp.value = built.prompt;
          } catch {
            inp.value = `${qText}\n\nComponente: ${label} (${cls.category} → ${cls.subcategory})`;
          }
          inp.focus();
        }
      };
    });
    pop.querySelectorAll(".aiPopDel").forEach((dbtn) => {
      dbtn.onclick = async (e) => {
        e.stopPropagation();
        const delIdx = Number(dbtn.dataset.delq);
        const next = getCustomAiQuestions().filter((_, i) => i !== delIdx);
        await saveCustomAiQuestions(next);
        showAiPop(nodeEl);
      };
    });
    const addBtn = $("aiPopAddBtn");
    if (addBtn) {
      addBtn.onclick = (e) => {
        e.stopPropagation();
        openAddAiQuestionModal(label, cls);
      };
    }
  };
  c.querySelectorAll(".node").forEach((b) => {
    b.onpointerenter = () => {
      focusWires(b.dataset.n, null);
      if (!diagramEditMode) {
        clearTimeout(aiPopTimer);
        clearTimeout(aiHideTimer);
        aiPopTimer = setTimeout(() => showAiPop(b), 340);
      }
    };
    b.onpointerleave = () => {
      focusWires(null, null);
      clearTimeout(aiPopTimer);
      clearTimeout(aiHideTimer);
      aiHideTimer = setTimeout(() => {
        const pop = $("nodeAiPop");
        if (pop) pop.hidden = true;
      }, 220);
    };
    b.onpointerdown = (e) => {
      hideAiPop();
      if (!diagramEditMode || e.button !== 0) return;
      activeNodeDrag = {
        el: b,
        id: b.dataset.n,
        startX: e.clientX,
        startY: e.clientY,
        origOx: Number(b.dataset.ox || 0),
        origOy: Number(b.dataset.oy || 0),
        moved: false,
      };
      v.setPointerCapture(e.pointerId);
    };
  });
  if (manualPos[graph.key] && positions[graph.key]) {
    ({ dx, dy, zoom } = positions[graph.key]);
    transform();
  } else {
    fit();
    requestAnimationFrame(() => {
      if ($("viewport") && !manualPos[graph.key]) fit();
    });
  }
  v.onpointerdown = (e) => {
    if (e.target.closest("button") || e.target.closest(".wireHit")) return;
    drag = [e.clientX - dx, e.clientY - dy];
    v.setPointerCapture(e.pointerId);
  };
  v.onpointermove = (e) => {
    if (activeNodeDrag) {
      const dist = Math.hypot(e.clientX - activeNodeDrag.startX, e.clientY - activeNodeDrag.startY);
      if (!activeNodeDrag.moved && dist < 5) return;
      activeNodeDrag.moved = true;
      activeNodeDrag.el.classList.add("draggingNode");
      const nx = Math.round(activeNodeDrag.origOx + (e.clientX - activeNodeDrag.startX) / zoom);
      const ny = Math.round(activeNodeDrag.origOy + (e.clientY - activeNodeDrag.startY) / zoom);
      activeNodeDrag.el.dataset.ox = String(nx);
      activeNodeDrag.el.dataset.oy = String(ny);
      activeNodeDrag.el.style.transform = `translate(${nx}px, ${ny}px)`;
      savedNodes[activeNodeDrag.id] = { dx: nx, dy: ny };
      drawWires();
      return;
    }
    if (activeWireDrag) {
      const ox = Math.round(activeWireDrag.origOx + (e.clientX - activeWireDrag.startX) / zoom);
      const oy = Math.round(activeWireDrag.origOy + (e.clientY - activeWireDrag.startY) / zoom);
      savedWires[activeWireDrag.edgeKey] = { ox, oy };
      drawWires();
      focusWires(null, [activeWireDrag.a, activeWireDrag.b]);
      return;
    }
    if (drag) {
      dx = e.clientX - drag[0];
      dy = e.clientY - drag[1];
      if (graph) manualPos[graph.key] = true;
      transform();
    }
  };
  v.onpointerup = v.onpointercancel = () => {
    if (activeNodeDrag) {
      activeNodeDrag.el.classList.remove("draggingNode");
      if (activeNodeDrag.moved) {
        activeNodeDrag.el.dataset.justDragged = "1";
        saveCustomLayout();
      }
      activeNodeDrag = null;
    }
    if (activeWireDrag) {
      wiresEl.classList.remove("wireDragging");
      saveCustomLayout();
      activeWireDrag = null;
      focusWires(null, null);
    }
    drag = null;
  };
  v.onwheel = (e) => {
    if (!e.ctrlKey && !e.altKey) return;
    e.preventDefault();
    let r = v.getBoundingClientRect();
    scale(e.deltaY > 0 ? 0.9 : 1.1, e.clientX - r.x, e.clientY - r.y);
  };
  $("mini").onclick = (e) => {
    dx = v.clientWidth / 2 - (e.offsetX / 82) * c.offsetWidth * zoom;
    dy = v.clientHeight / 2 - (e.offsetY / 50) * c.offsetHeight * zoom;
    transform();
  };
}
