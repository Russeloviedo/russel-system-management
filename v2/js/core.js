"use strict";
const $ = (id) => document.getElementById(id),
  esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";"),
  E = esc;
let secret = location.hash.slice(1) || sessionStorage.getItem("map-session");
if (location.hash) {
  history.replaceState({}, "", "/");
}
async function api(op, p = {}) {
  const r = await fetch("/api/" + op, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Map": secret },
    body: JSON.stringify(p),
  });
  const data = await r.json();
  if (!r.ok)
    throw Error(
      data.error || "Vuelve a abrir Russel System Management desde Aplicaciones.",
    );
  return data;
}
let timer;
function toast(s) {
  clearTimeout(timer);
  $("toast").textContent = s;
  $("toast").hidden = false;
  timer = setTimeout(() => ($("toast").hidden = true), 4500);
}
window.onunhandledrejection = (e) => {
  toast(e.reason.message);
  if ($("dlg").open) $("error").textContent = e.reason.message;
};
const icon = (name, cl = "") =>
  name ? '<i class="' + cl + '" data-lucide="' + E(name) + '"></i>' : "";
const icons = () => lucide.createIcons();
const attr = (action, id = "") =>
  ' data-do="' + E(action) + '" data-id="' + E(id) + '"';
const btn = (text, action, id = "", sym = "", cl = "") =>
  '<button type="button" class="' +
  cl +
  '"' +
  attr(action, id) +
  ">" +
  icon(sym) +
  E(text) +
  "</button>";
const opt = (list, sel) =>
  list
    .map(
      (s) =>
        "<option " + (sel === s ? "selected" : "") + ">" + E(s) + "</option>",
    )
    .join("");
const pair = (k, v) =>
  v == null || v === ""
    ? ""
    : '<div class="pair"><b>' +
      E(k) +
      "</b><span>" +
      E(Array.isArray(v) ? v.join(", ") : v) +
      "</span></div>";
const box = (title, body) =>
  '<div class="box">' +
  (title ? "<h3>" + E(title) + "</h3>" : "") +
  body +
  "</div>";
const empty = (s = "Sin registros en esta vista") =>
  '<div class="empty">' + E(s) + "</div>";
const bar = (v) =>
  v == null
    ? "<small>Avance no determinado</small>"
    : '<div class="row between"><b>Avance</b><b>' +
      v +
      ' %</b></div><progress max="100" value="' +
      v +
      '"></progress>';
const fmt = (t) =>
  t
    ? new Date(
        typeof t === "string" && t.length === 10 ? t + "T12:00:00" : t,
      ).toLocaleString("es-MX", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Sin datos";
const line = (name, desc, action, id, sym = "chevron-right", cl = "orange") =>
  '<button class="line"' +
  attr(action, id) +
  ">" +
  icon(sym, cl) +
  '<div class="grow">' +
  E(name) +
  "<small>" +
  E(desc) +
  "</small></div>" +
  icon("chevron-right") +
  "</button>";
const hero = (title, sub, sym = "boxes", extra = "") =>
  '<div class="hero">' +
  icon(sym, "orange") +
  "<div><h1>" +
  E(title) +
  "</h1><small>" +
  E(sub) +
  "</small></div>" +
  extra +
  "</div>";
const tabs = (items, selected, op = "tab") =>
  '<div class="tabs">' +
  items.map((x) => btn(x, op, x, "", selected === x ? "on" : "")).join("") +
  "</div>";
const _navItem = (x) =>
  typeof x === "string" ? { id: x, label: x, icon: "", tone: "slate" } : x;
const PrimaryModuleNavigation = (items, selected, op = "bucket") =>
  '<nav class="primaryModuleNav" aria-label="Navegación del módulo">' +
  items
    .map((raw) => {
      const x = _navItem(raw),
        on = selected === x.id;
      return (
        '<button type="button" class="pmnBtn' +
        (on ? " on" : "") +
        '"' +
        attr(op, x.id) +
        ' aria-pressed="' +
        on +
        '">' +
        icon(x.icon, "pmnIco-" + (x.tone || "slate")) +
        "<span>" +
        E(x.label) +
        "</span></button>"
      );
    })
    .join("") +
  "</nav>";
const SecondaryNavigation = (label, items, selected, op = "tab") =>
  '<div class="secondaryNav" role="group" aria-label="' +
  E(label) +
  '">' +
  (label ? '<span class="navGroupLabel">' + E(label) + ":</span>" : "") +
  '<div class="navGroupBtns">' +
  items
    .map((raw) => {
      const x = _navItem(raw),
        on = selected === x.id;
      return btn(x.label, op, x.id, x.icon, "secNavBtn" + (on ? " on" : ""));
    })
    .join("") +
  "</div></div>";
const ContextualSelector = (label, items, selected, op = "tab") =>
  '<div class="contextualSelector" role="group" aria-label="' +
  E(label) +
  '">' +
  (label ? '<span class="navGroupLabel">' + E(label) + ":</span>" : "") +
  '<div class="navGroupBtns">' +
  items
    .map((raw) => {
      const x = _navItem(raw),
        on = selected === x.id;
      return btn(x.label, op, x.id, x.icon, "ctxSelBtn" + (on ? " on" : ""));
    })
    .join("") +
  "</div></div>";
const SegmentedControl = (items, selected, op = "tab") =>
  '<div class="segmentedControl" role="group">' +
  items
    .map((raw) => {
      const x = _navItem(raw),
        on = selected === x.id;
      return btn(x.label, op, x.id, x.icon, "segBtn" + (on ? " on" : ""));
    })
    .join("") +
  "</div>";
const FilterToolbar = (innerHtml) =>
  '<div class="toolbar filterToolbar">' + innerHtml + "</div>";
const table = (cols, rows) =>
  rows.length
    ? '<div class="table"><table><thead><tr>' +
      cols.map((x) => "<th>" + E(x) + "</th>").join("") +
      "</tr></thead><tbody>" +
      rows.join("") +
      "</tbody></table></div>"
    : empty();
const tr = (a, id, parts) =>
  "<tr" +
  (a ? ' tabindex="0"' + attr(a, id) : "") +
  (cur.id === id ? ' class="sel"' : "") +
  ">" +
  parts.map((p) => "<td>" + p + "</td>").join("") +
  "</tr>";
const sections = {
  "Vista general": "monitor",
  Arquitectura: "layers",
  Aplicaciones: "layout-grid",
  Hardware: "cpu",
  "Sistema operativo": "settings-2",
  "Inteligencia artificial": "brain",
  Proyectos: "folder-kanban",
  Servicios: "settings",
  Docker: "container",
  Archivos: "file",
  Redes: "wifi",
  Seguridad: "shield",
  Notificaciones: "bell",
  Historial: "clipboard-list",
  Diagnóstico: "activity",
  Mantenimiento: "wrench",
};
const menus = {
  Archivo: ["Nueva ficha", "Importar", "Exportar", "Respaldar"],
  Edición: ["Editar ficha", "Nueva tarea", "Nueva experiencia"],
  Ver: ["Panel izquierdo", "Panel derecho", "Ajustar"],
  Mapa: [
    "Vista general",
    "Arquitectura",
    "Relacional",
    "Explorador",
    "Mapas V1",
  ],
  Sistema: [
    "Hardware",
    "Sistema operativo",
    "Servicios",
    "Redes",
    "Seguridad",
    "Revisar inventario",
  ],
  Herramientas: [
    "Diagnóstico",
    "Mantenimiento",
    "Paquetes",
    "Informes",
    "Nueva sesión",
  ],
  Historial: ["Bitácora", "Sesiones", "Experiencias"],
  Configuración: ["Apariencia", "Recordatorios", "Supervisión de errores"],
  Ayuda: ["Guía", "Acerca de"],
};
const menuOps = {
  "Nueva ficha": "new",
  Importar: "import",
  Exportar: "export",
  Respaldar: "backup",
  "Editar ficha": "edit",
  "Nueva tarea": "task",
  "Nueva experiencia": "experience",
  "Panel izquierdo": "sidebar",
  "Panel derecho": "aside",
  Ajustar: "fit",
  Relacional: "rel",
  Explorador: "files",
  "Revisar inventario": "scan",
  "Nueva sesión": "session",
  Bitácora: "hist",
  Apariencia: "settings",
  Recordatorios: "settings",
  "Supervisión de errores": "errorSettings",
  Guía: "help",
  "Acerca de": "help",
};
$("menus").innerHTML = Object.entries(menus)
  .map(
    ([k, l]) =>
      "<details><summary>" +
      k +
      '</summary><div class="menu">' +
      l.map((t) => btn(t, menuOps[t] || "go", t)).join("") +
      "</div></details>",
  )
  .join("");
const closeTopMenus = (except = null) => {
  $("menus")
    .querySelectorAll("details[open]")
    .forEach((d) => {
      if (d !== except) d.open = false;
    });
};
$("menus")
  .querySelectorAll("details")
  .forEach((d) => {
    d.addEventListener("toggle", () => {
      if (d.open) closeTopMenus(d);
    });
  });
document.addEventListener("click", (e) => {
  if (!e.target.closest("#menus details") || e.target.closest("#menus .menu button")) {
    closeTopMenus();
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeTopMenus();
});
let db,
  byId = {},
  cur = { page: "Vista general" },
  past = [],
  future = [],
  epoch = 0,
  monitor = {},
  listing = [],
  extra = {},
  detailTab = "General",
  lastReport = "",
  fileItems = [],
  filters = {},
  interval,
  scanTimer,
  selectedBatch = new Set();
const find = (id) => byId[id] || extra[id],
  of = (k) => db.nodes.filter((n) => available(n) && n.kind === k),
  projects = () => of("Proyecto"),
  full = (n) => n?.folder || n?.path?.replace(/^~\//, db.home + "/") || "",
  appList = () =>
    db.nodes.filter(
      (n) =>
        available(n) &&
        (["Aplicación", "Herramienta"].includes(n.kind) ||
          n.launcher ||
          n.id === "vpn"),
    );
const mapsV1 = [
  "Escritorio y equipo",
  "Codex y desarrollo",
  "Proyecto A",
  "Proyecto B",
  "IA local",
  "Acceso remoto",
];
function legacyArea(n) {
  return (
    n.area ??
    [
      ["pc", "monitor", "gpu"],
      ["ide", "codex", "access"],
      ["desktop", "voice", "db", "cloud", "whisper", "piper", "backup"],
      ["web", "react", "api", "node"],
      ["ollama", ...of("Modelo").map((x) => x.id)],
      ["phone", "vpn"],
    ].findIndex((a) => a.includes(n.id))
  );
}
const symbols = {
  cpu: "cpu",
  ram: "memory-stick",
  gpu: "cpu",
  board: "circuit-board",
  desktop: "bot",
  web: "globe",
  map: "workflow",
  ollama: "bot",
  db: "database",
  vpn: "network",
  phone: "smartphone",
  voice: "mic",
  cloud: "cloud",
  api: "server",
  codex: "terminal",
  ide: "orbit",
  os: "monitor",
  piper: "audio-lines",
  whisper: "mic",
  backup: "archive",
  Modelo: "box",
  Proyecto: "folder",
  Servicio: "settings",
  Red: "wifi",
  Directorio: "folder",
  Módulo: "component",
  Respaldo: "archive",
  Hardware: "hard-drive",
  Sistema: "layers",
  Aplicación: "app-window",
};
const sym = (n) =>
  Object.hasOwn(symbols, n?.id)
    ? symbols[n.id]
    : Object.hasOwn(symbols, n?.kind)
      ? symbols[n.kind]
      : "box";
function technical(n) {
  if (["Eliminado", "Archivado"].includes(n.life)) return n.life;
  if (n.missing) return "No detectado";
  return (
    n.connection ||
    n.execution ||
    n.health ||
    n.install ||
    n.verification ||
    n.status ||
    "Por comprobar"
  );
}
function tint(s) {
  if (/Error|Crítica/.test(s)) return "red";
  if (/Desarrollo|desarrollo/.test(s)) return "purple";
  if (
    /Completada|Activo|Verificado|En ejecución|Operativo|Probado|Cargado|Uso reciente|Activa/.test(
      s,
    )
  )
    return "green";
  if (/Actualización|Alta/.test(s)) return "accent";
  if (
    /Pendiente|revisar|incompleta|Incompleta|En pruebas|comprobar|Media|Bloqueada/.test(
      s,
    )
  )
    return "yellow";
  if (/Modificado/.test(s)) return "turq";
  if (/Instalado|Presente|Disponible|Configurado/.test(s)) return "blue";
  return "mute";
}
function badge(s) {
  s = s || "Desconocido";
  let cl = tint(s);
  return (
    '<span class="pill" style="--state:var(--' +
    cl +
    ')">' +
    icon(
      {
        red: "circle-x",
        green: "circle-check",
        yellow: "clock",
        accent: "circle-arrow-up",
        mute: "circle-minus",
      }[cl] || "circle-dot",
    ) +
    E(s) +
    "</span>"
  );
}
function shade(n) {
  return (
    {
      "Ciclo de vida": n.life || "Descubierto",
      Prioridad: n.priority,
      Configuración: n.config,
      Actualizaciones: n.available ? "Actualización" : "Sin confirmar",
      "Uso reciente": n.recent,
    }[db.config.color] ??
    (db.config.color && db.config.color !== "Estado técnico"
      ? "Sin datos"
      : technical(n))
  );
}
const brief = () => db.config.density === "brief";
let fullPanelHidden = false;
function applyDensity() {
  document.body.classList.toggle("brief", brief());
  document.body.classList.toggle("rightOff", brief() || fullPanelHidden);
  for (const button of $("density").children) {
    const active = (button.dataset.id === "brief") === brief();
    button.classList.toggle("on", active);
    button.setAttribute("aria-pressed", String(active));
  }
}
function appearance() {
  const pref = db.config.theme || "Automático";
  document.body.classList.toggle(
    "dark",
    pref === "Oscuro" ||
      (pref === "Automático" &&
        matchMedia("(prefers-color-scheme:dark)").matches),
  );
  document.body.style.setProperty("--a", (db.config.opacity || 100) + "%");
  $("theme").innerHTML = icon(
    pref === "Oscuro" ? "moon" : pref === "Claro" ? "sun" : "sun-moon",
  );
  $("theme").title = pref + " · Cambiar tema";
  icons();
}
matchMedia("(prefers-color-scheme:dark)").onchange = () => db && appearance();
function go(page, options = {}, nextFilters = {}) {
  past.push({ ...cur, savedFilters: filters, scroll: $("center").scrollTop });
  future = [];
  cur = { page, ...options };
  if (page === "Relacional")
    Object.assign(cur, { page: "Vista general", mode: "rel" });
  if (brief()) document.body.classList.add("rightOff");
  filters = nextFilters;
  detailTab = "General";
  $("query").value = cur.q || "";
  render();
}
async function load(first = false) {
  db = await api("state");
  byId = Object.fromEntries(db.nodes.map((n) => [n.id, n]));
  extra = {};
  if (first) {
    cur.page = db.config.start || "Vista general";
    if (cur.page === "Relacional") cur = { page: "Vista general", mode: "rel" };
    applyDensity();
    appearance();
    if (db.job.busy) watch();
  }
  await render();
}
function watch() {
  clearInterval(scanTimer);
  $("sync").title = "Cancelar revisión";
  $("sync").innerHTML =
    icon("circle-stop", "orange") + "<span>Cancelar revisión</span>";
  icons();
  scanTimer = setInterval(async () => {
    const s = await api("status");
    if (s.busy) return;
    clearInterval(scanTimer);
    scanTimer = null;
    $("sync").innerHTML =
      icon("refresh-cw") + "<span>Revisar inventario</span>";
    $("sync").title = "Revisar inventario";
    await load();
    toast(s.error || s.phase);
  }, 900);
}
function modal(title, content) {
  $("dlg").innerHTML =
    '<div class="row between"><h2>' +
    E(title) +
    "</h2>" +
    btn("Cerrar", "close", "", "x") +
    '</div><p id="error" class="red"></p>' +
    content;
  if (!$("dlg").open) $("dlg").showModal();
  $("dlg").scrollTop = 0;
  icons();
}
function download(name, text, type = "application/json") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
function crumbs() {
  const page = cur.page;
  const path = [],
    seen = new Set();
  let root = cur.root;
  while (root && find(root) && !seen.has(root)) {
    seen.add(root);
    path.unshift(root);
    root = find(root).parent;
  }
  return (
    btn("Mi computadora", "go", "Vista general", "monitor") +
    " / " +
    btn(page, "go", page) +
    (path.length
      ? " / " + path.map((id) => btn(find(id).name, "drill", id)).join(" / ")
      : cur.tab
        ? " / " + E(cur.tab)
        : "")
  );
}
async function render() {
  const token = ++epoch,
    p = cur.page;
  renderCategories();
  $("modes").innerHTML = modesFor(p)
    .map((m) =>
      btn(
        { hier: "Jerárquico", rel: "Relacional", files: "Explorador" }[m],
        m,
        "",
        "",
        currentMode() === m ? "on" : "",
      ),
    )
    .join("");
  $("crumbs").innerHTML = crumbs();
  $("foot").innerHTML =
    "<span>Inventario local · " +
    (db.sync?.count || 0) +
    "</span><span>SQLite · V3</span><span>" +
    E(fmt(db.sync?.time)) +
    '</span><span id="metricStatus">Monitor local</span>' +
    '<button type="button" id="iconLegendBtn" data-do="toggleIconLegend" aria-controls="iconLegendDrawer" aria-expanded="' +
    String(!$("iconLegendDrawer")?.hidden) +
    '">' +
    icon("shapes") +
    "Guía de iconos" +
    icon($("iconLegendDrawer")?.hidden === false ? "chevron-down" : "chevron-up") +
    "</button>" +
    "<span>API de lectura local</span>";
  if (brief()) $("foot").textContent = "Última revisión · " + fmt(db.sync?.time);
  const content = await view();
  if (token !== epoch) return;
  const count = pendingNotices(p).length;
  $("center").innerHTML =
    (!brief() ? summary() : "") +
    (count && p !== "Notificaciones"
      ? '<div class="toolbar">' +
        btn(
          count + (count === 1 ? " cambio pendiente" : " cambios pendientes"),
          "notices",
          p === "Vista general" ? "" : p,
          "bell",
        ) +
        btn("Marcar como leído", "ackSection", p, "check-check") +
        "</div>"
      : "") +
    content;
  $("center").scrollTop = cur.scroll || 0;
  icons();
  if ($("viewport")) layout();
  if (p === "Mantenimiento" && cur.tab === "Centro de errores" && typeof bindErrorCenterEvents === "function") {
    bindErrorCenterEvents();
  }
  await inspect(token);
  icons();
}
function toggleIconLegend(force) {
  const drawer = $("iconLegendDrawer"),
    btnEl = $("iconLegendBtn");
  if (!drawer) return;
  const open = typeof force === "boolean" ? force : drawer.hidden;
  if (open && !drawer.childElementCount) {
    const groups = [
      [
        "Elementos y archivos",
        [
          ["folder", "orange", "Carpeta / Rama", "Agrupa archivos o sub-elementos"],
          ["file", "blue", "Archivo", "Documento o fichero individual"],
          ["folder-kanban", "orange", "Proyecto", "Carpeta de desarrollo con tareas"],
          ["app-window", "blue", "Aplicación", "Programa o lanzador instalado"],
          ["settings", "slate", "Servicio", "Proceso o demonio del sistema"],
          ["box", "purple", "Módulo / Modelo", "Componente, paquete o modelo IA"],
          ["component", "blue", "Módulo interno", "Submódulo de un proyecto"],
          ["archive", "green", "Respaldo", "Copia de seguridad"],
          ["database", "blue", "Base de datos", "Almacenamiento SQLite u otro motor"],
        ],
      ],
      [
        "Equipo, red y herramientas",
        [
          ["monitor", "orange", "Equipo / Sistema", "Computadora o sistema operativo"],
          ["cpu", "blue", "Hardware / CPU / GPU", "Procesador, placa o tarjeta gráfica"],
          ["memory-stick", "blue", "Memoria RAM", "Módulo de memoria principal"],
          ["hard-drive", "green", "Almacenamiento", "Discos y particiones"],
          ["wifi", "blue", "Redes", "Interfaces de red o conexión"],
          ["container", "blue", "Docker", "Contenedores e imágenes"],
          ["shield", "green", "Seguridad", "Protección, firewall o cifrado"],
          ["terminal", "slate", "Terminal", "Consola de comandos"],
          ["bot", "purple", "Asistente IA", "Ollama o proveedores IA"],
        ],
      ],
      [
        "Estados e indicadores",
        [
          ["circle-check", "green", "Activo / Verificado", "Operando bien o completado"],
          ["clock", "yellow", "Pendiente / Sin uso", "Por comprobar o sin uso reciente"],
          ["circle-arrow-up", "accent", "Actualización / Alta", "Nueva versión o prioridad alta"],
          ["circle-x", "red", "Error / Crítico", "Fallo o incidente detectado"],
          ["circle-dot", "blue", "Instalado", "Presente o disponible en el equipo"],
          ["circle-minus", "mute", "Sin datos", "No detectado o sin registro"],
        ],
      ],
    ];
    drawer.innerHTML =
      '<div class="legendHead">' +
      "<strong>" + icon("shapes", "orange") + " Guía de iconos de Russel System Management</strong>" +
      '<button type="button" data-do="toggleIconLegend" aria-label="Cerrar guía de iconos">✕</button>' +
      "</div>" +
      '<div class="legendGrid">' +
      groups
        .map(
          ([title, items]) =>
            '<div class="legendCol"><h4>' +
            E(title) +
            "</h4>" +
            items
              .map(
                ([ico, cl, name, desc]) =>
                  '<div class="legendItem">' +
                  icon(ico, cl) +
                  "<div><b>" +
                  E(name) +
                  "</b><small>" +
                  E(desc) +
                  "</small></div></div>",
              )
              .join("") +
            "</div>",
        )
        .join("") +
      "</div>";
  }
  drawer.hidden = !open;
  if (btnEl) {
    btnEl.setAttribute("aria-expanded", String(open));
    btnEl.classList.toggle("on", open);
    const chev = btnEl.querySelectorAll("svg")[1];
    if (chev) chev.setAttribute("data-lucide", open ? "chevron-down" : "chevron-up");
  }
  icons();
}
function actionTarget(e) {
  const el = e.target.closest("[data-do]");
  if (!e.target.closest("summary"))
    document
      .querySelectorAll("nav details[open]")
      .forEach((x) => (x.open = false));
  if (!el || el.disabled) return;
  if (el.dataset.justDragged) {
    delete el.dataset.justDragged;
    return;
  }
  if (
    el.closest("#canvas .node") &&
    typeof openChat === "function" &&
    typeof chatPanel !== "undefined" &&
    chatPanel.isConnected
  ) {
    openChat(false);
  }
  const a = el.dataset.do,
    id = el.dataset.id;
  if (el.tagName === "INPUT") return;
  handle(a, id, el);
}
document.addEventListener("click", actionTarget);
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.tagName === "TR") e.target.click();
  if (e.ctrlKey && e.key === "k") {
    e.preventDefault();
    $("query").focus();
  }
});
let delay;
$("query").oninput = () => {
  clearTimeout(delay);
  delay = setTimeout(() => {
    const q = $("query").value;
    if (cur.page === "Búsqueda") {
      cur.q = q;
      cur.offset = 0;
      render();
    } else if (q) go("Búsqueda", { q });
  }, 280);
};
window.addEventListener("resize", () => {
  icons();
  if ($("viewport")) layout();
});

// Cada destino conserva el nombre de sección y, si procede, su pestaña.
const aiPage = "Inteligencia artificial";
const groups = [
  ["Inicio", "house", ["Vista general", "Arquitectura", "Registrar", "Mapas V1"]],
  ["Favoritos", "star", []],
  ["Espacio de trabajo", "folder-kanban", ["Aplicaciones", "Archivos", "Proyectos"]],
  ["Sistema", "monitor", ["Hardware", "Sistema operativo", "Servicios"]],
  ["Infraestructura", "network", ["Redes", "Docker"]],
  [aiPage, "brain", [aiPage, "Proveedores", "Configuración de IA"]],
  ["Seguridad", "shield", ["Seguridad", "Notificaciones"]],
  ["Mantenimiento", "wrench", ["Mantenimiento", "Centro de errores", "Sin uso reciente", "Diagnóstico", "Actualizaciones", "Tareas", "Revisiones"]],
  ["Actividad", "history", ["Historial", "Registro de cambios"]],
];
const shortcuts = {
  "Centro de errores": ["Mantenimiento", {tab:"Centro de errores"}, "shield-alert"],
  "Sin uso reciente": ["Mantenimiento", {tab:"Sin uso reciente"}, "clock"],
  Proveedores: [aiPage, {mode:"files", tab:"Proveedores"}, "server"],
  "Configuración de IA": [aiPage, {mode:"files", tab:"Configuración"}, "settings"],
  Actualizaciones: ["Mantenimiento", {tab:"Actualizaciones"}, "refresh-cw"],
  Tareas: ["Mantenimiento", {tab:"Todas las tareas"}, "list-checks"],
  Revisiones: ["Mantenimiento", {tab:"Revisiones"}, "clipboard-check"],
  "Registro de cambios": ["Historial", {kind:"Inventario"}, "history"],
};
const navNames = groups.flatMap(g => g[2]);
const favoriteKey = "rsm-v3-favorites";
let favorites = new Set(["Proyectos", aiPage, "Hardware", "Actualizaciones"]);
try {
  const saved = JSON.parse(localStorage.getItem(favoriteKey));
  if (Array.isArray(saved)) favorites = new Set(saved.filter(k=>navNames.includes(k)));
} catch {}
let activeGroup = null, groupTimer;
const groupButtons = () => [...$("rail").querySelectorAll("button[data-group]")];
const navLabel = k => k === aiPage ? "Modelos" : k;
function activeSection() {
  return Object.keys(shortcuts).find(k => {
    const [page, options] = shortcuts[k];
    return page === cur.page && Object.entries(options).every(([key,value])=>cur[key]===value);
  }) || cur.page;
}
function noticeCount(keys) {
  let count = db.notices.filter(n => keys.includes(navNames.includes(n.section) ? n.section : "Notificaciones")).length;
  if (keys.includes("Centro de errores") || keys.includes("Mantenimiento")) {
    count += db.incidents?.counts?.unread || 0;
  }
  return count;
}
function navBadge(count) {
  return count ? '<b aria-label="' + count + ' avisos">' + count + '</b>' : "";
}
function renderCategories() {
  const current = activeSection();
  if (!$("rail").childElementCount) {
    $("rail").innerHTML = groups.map(([label,sym],i) =>
      '<button class="' + (label === "Favoritos" ? "railFav" : "") + '" aria-controls="sectionMenu" aria-expanded="false" data-group="'+i+'">'+
      icon(sym)+'<span>'+E(label)+'</span><i class="arrow" aria-hidden="true">›</i></button>'
    ).join("") +
    '<button class="railSettings" data-do="settings" title="Configuración" aria-label="Configuración">' +
    icon("settings") + '<span>Configuración</span></button>';
    groupButtons().forEach((button,i)=>{
      button.onpointerenter = e => {
        if (e.pointerType !== "mouse") return;
        clearTimeout(groupTimer);
        groupTimer = setTimeout(()=>openGroup(i),200);
      };
      button.onpointerleave = ()=>clearTimeout(groupTimer);
      button.onclick = ()=>openGroup(i);
      button.onkeydown = e=>{
        if (e.key === "ArrowRight" || e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openGroup(i);
          $("sectionMenu").querySelector("button")?.focus();
        }
      };
    });
  }
  groupButtons().forEach((button,i)=>{
    const [label,,keys] = groups[i], count = noticeCount(keys);
    button.classList.toggle("on", keys.includes(current));
    button.setAttribute("aria-label", label + (count ? ", avisos "+count : ""));
    button.querySelector("b")?.remove();
    button.insertAdjacentHTML("beforeend",navBadge(count));
  });
  if (activeGroup !== null) fillGroup();
}
function drawNavWire(targetRow) {
  const left = $("leftMenu"),
    menu = $("sectionMenu");
  if (!left || activeGroup === null || menu.hidden) return;
  let svg = $("navWire");
  if (!svg) {
    svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.id = "navWire";
    left.appendChild(svg);
  }
  const srcBtn = groupButtons()[activeGroup];
  const row =
    targetRow ||
    menu.querySelector(".sectionRow button.on")?.closest(".sectionRow") ||
    menu.querySelector(".sectionRow");
  if (!srcBtn || !row) {
    svg.innerHTML = "";
    return;
  }
  const lr = left.getBoundingClientRect(),
    sr = srcBtn.getBoundingClientRect(),
    rr = row.getBoundingClientRect();
  const x1 = Math.max(Math.round(sr.right - lr.left), menu.offsetLeft || 247) - 3,
    y1 = Math.round(sr.top - lr.top + sr.height / 2),
    x2 = Math.round(rr.left - lr.left) - 2,
    y2 = Math.round(rr.top - lr.top + rr.height / 2),
    mx = Math.round((x1 + x2) / 2);
  svg.setAttribute("viewBox", `0 0 ${Math.max(1, lr.width)} ${Math.max(1, lr.height)}`);
  svg.innerHTML =
    `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" fill="none" stroke="#F97316" stroke-width="2" stroke-linecap="round"/>` +
    `<circle cx="${x1}" cy="${y1}" r="3.5" fill="#F97316"/>` +
    `<circle cx="${x2}" cy="${y2}" r="3.5" fill="#F97316"/>`;
}
function clearNavWire() {
  if ($("navWire")) $("navWire").innerHTML = "";
}
function fillGroup() {
  const [label,,keys] = groups[activeGroup], menu = $("sectionMenu");
  const items = label === "Favoritos" ? [...favorites] : keys;
  menu.innerHTML = '<div class="sectionMenuBox"><strong>'+E(label)+'</strong>' + (items.map(k=>{
    const action = k === "Registrar" ? "new" : shortcuts[k] ? "shortcut" : "go";
    const sym = sections[k] || shortcuts[k]?.[2] || (k==="Registrar"?"plus":"network");
    const star = favorites.has(k), title = (star?"Quitar de favoritos":"Añadir a favoritos")+" · "+navLabel(k);
    return '<div class="sectionRow">'+btn(navLabel(k), action, k==="Registrar"?"":k, sym, activeSection()===k?"on":"")
      .replace("</button>",navBadge(noticeCount([k]))+"</button>")+
      '<button class="favorite" data-do="favorite" data-id="'+E(k)+'" aria-pressed="'+star+'" title="'+E(title)+'" aria-label="'+E(title)+'">'+icon("star")+'</button></div>';
  }).join("") || "<p>Marca la estrella de una sección para verla aquí.</p>") + "</div>";
  menu.querySelectorAll(".sectionRow").forEach((row) => {
    row.addEventListener("pointerenter", () => drawNavWire(row));
  });
  positionGroup();
}
function positionGroup() {
  if (activeGroup === null) return;
  const parent = $("leftMenu").getBoundingClientRect(),
    menu = $("sectionMenu"),
    box = menu.querySelector(".sectionMenuBox"),
    btnRect = groupButtons()[activeGroup].getBoundingClientRect();
  if (!box) return;
  const btnCenterY = btnRect.top - parent.top + btnRect.height / 2;
  const rows = [...box.querySelectorAll(".sectionRow")];
  let anchorOffset = box.offsetHeight / 2;
  if (rows.length) {
    const firstTop = rows[0].offsetTop;
    const lastBottom = rows[rows.length - 1].offsetTop + rows[rows.length - 1].offsetHeight;
    anchorOffset = (firstTop + lastBottom) / 2;
  }
  const top = btnCenterY - anchorOffset;
  box.style.marginTop = Math.max(0, Math.min(top - 8, parent.height - box.offsetHeight - 16)) + "px";
  drawNavWire();
}
function openGroup(i) {
  clearTimeout(groupTimer);
  showSections(true);
  activeGroup = i;
  groupButtons().forEach((b,j)=>b.setAttribute("aria-expanded",String(i===j)));
  $("sectionMenu").hidden = false;
  fillGroup();
  icons();
}
function closeGroup() {
  clearTimeout(groupTimer);
  activeGroup = null;
  $("sectionMenu").hidden = true;
  $("sectionMenu").replaceChildren();
  clearNavWire();
  groupButtons().forEach(b=>b.setAttribute("aria-expanded","false"));
}
function toggleFavorite(k) {
  if (!navNames.includes(k)) return;
  if (favorites.has(k)) favorites.delete(k);
  else favorites.add(k);
  try { localStorage.setItem(favoriteKey, JSON.stringify([...favorites])); }
  catch { toast("Favoritos disponibles solo en esta pestaña."); }
  if (groups[activeGroup]?.[0] === "Favoritos") {
    fillGroup();
    icons();
  } else {
    const button = [...$("sectionMenu").querySelectorAll(".favorite")].find(b=>b.dataset.id===k);
    button.setAttribute("aria-pressed",String(favorites.has(k)));
    button.title = (favorites.has(k)?"Quitar de favoritos":"Añadir a favoritos")+" · "+navLabel(k);
    button.setAttribute("aria-label",button.title);
  }
}
function showSections(open) {
  $("leftMenu").classList.toggle("expanded", open);
  document.querySelector("[data-do=sidebar]").setAttribute("aria-expanded", String(open));
  if (!open) closeGroup();
}
$("leftMenu").onpointerenter = e => {
  if (e.pointerType === "mouse") showSections(true);
};
$("leftMenu").onpointerleave = e => {
  if (e.pointerType === "mouse") showSections(false);
};
$("leftMenu").onfocusin = e => {
  if (e.target.matches(":focus-visible")) showSections(true);
};
$("leftMenu").onfocusout = e => {
  if (e.relatedTarget && !$("leftMenu").contains(e.relatedTarget) && !$("leftMenu").matches(":hover")) showSections(false);
};
$("rail").onscroll = positionGroup;
window.addEventListener("resize",positionGroup);
document.addEventListener("pointerdown", e => {
  if (!e.target.closest("#leftMenu,[data-do=sidebar]")) showSections(false);
});
document.addEventListener("keydown", e => {
  if ($("dlg").open) return;
  if (activeGroup !== null && (e.key === "Escape" || (e.key === "ArrowLeft" && $("sectionMenu").contains(e.target)))) {
    groupButtons()[activeGroup].focus();
    closeGroup();
  } else if (e.key === "Escape") {
    if ($("leftMenu").classList.contains("expanded")) showSections(false);
    else if (!$("chatSide").hidden) {
      if (typeof termPanel !== "undefined" && termPanel.isConnected) openTerm(false);
      else openChat(false);
    }
    else if (e.target.matches("input,textarea,select")) e.target.blur();
    else if (past.length) handle("back");
    else if (cur.page !== "Vista general" || cur.root || cur.id) handle("up");
  }
});
(() => {
  const side = $("chatSide");
  let resizing = false;
  side.addEventListener("pointerdown", e => {
    if (e.offsetX > 8) return;
    resizing = true;
    side.classList.add("resizing");
    side.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  side.addEventListener("pointermove", e => {
    if (!resizing) return;
    const w = Math.max(260, Math.min(window.innerWidth - 220, window.innerWidth - e.clientX));
    document.body.style.setProperty("--sideW", w + "px");
    if ($("viewport")) layout();
  });
  const stop = () => {
    if (!resizing) return;
    resizing = false;
    side.classList.remove("resizing");
  };
  side.addEventListener("pointerup", stop);
  side.addEventListener("pointercancel", stop);
})();
