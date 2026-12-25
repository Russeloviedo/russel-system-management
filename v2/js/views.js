function tiles(nodes, act = "select") {
  return (
    '<div class="tiles">' +
    nodes
      .filter(Boolean)
      .map(
        (n) =>
          "<button" +
          attr(act, n.id) +
          ">" +
          icon(sym(n), "orange") +
          "<div><b>" +
          E(n.name) +
          "</b><small>" +
          E(n.stage || technical(n)) +
          (brief() && n.kind === "Proyecto" && n.percent != null ? " · " + E(n.percent) + "%" : "") +
          "</small></div></button>",
      )
      .join("") +
    "</div>"
  );
}
const pending = () =>
  db.tasks
    .filter((t) => !["Completada", "Cancelada"].includes(t.state))
    .sort(
      (a, b) =>
        ["Crítica", "Alta", "Media", "Baja"].indexOf(a.priority) -
          ["Crítica", "Alta", "Media", "Baja"].indexOf(b.priority) ||
        (a.due || "9999").localeCompare(b.due || "9999"),
    );
const taskList = (id, done = false) =>
  db.tasks.filter(
    (t) =>
      (!id || t.node === id || t.project === id) &&
      (done
        ? t.state === "Completada"
        : !["Completada", "Cancelada"].includes(t.state)),
  );
const taskLines = (tasks) =>
  tasks
    .map((t) =>
      line(
        t.title,
        [t.priority, t.state, t.due, t.next].filter(Boolean).join(" · "),
        "taskEdit",
        t.id,
        t.state === "Completada" ? "circle-check" : "square",
        t.state === "Completada" ? "green" : "orange",
      ),
    )
    .join("") || empty("Sin tareas");
const quickRiskInfo = (n) => {
  if (n && n.risk_score !== undefined && n.risk_score !== null) {
    const score = Number(n.risk_score);
    const label = n.risk_level || "Indeterminado";
    const cls = score >= 85 ? "risk-black" : score >= 65 ? "risk-red" : score >= 40 ? "risk-orange" : score >= 20 ? "risk-yellow" : "risk-green";
    return { score, label, cls };
  }
  const ident = `${n.package || ""} ${n.path || ""} ${n.name || ""}`.toLowerCase();
  const hasProj = db.edges.some(([a, b]) => (a === n.id && find(b)?.kind === "Proyecto") || (b === n.id && find(a)?.kind === "Proyecto"));
  const edgeCount = db.edges.filter(([a, b]) => a === n.id || b === n.id).length;
  let score = 28;
  let label = "Por verificar";
  if (n.protected) {
    score = 88; label = "Protegido";
  } else if (/update-manager|systemd|apt|dpkg|grub|linux-|cryptsetup/.test(ident)) {
    score = 92; label = "Crítico";
  } else if (/gnome-disks|gnome-disk-utility|ubuntu-desktop|network-manager/.test(ident) || ["Seguridad", "Redes", "Hardware", "Sistema operativo"].includes(n.category || n.kind) || hasProj) {
    score = hasProj ? 78 : 74; label = "Alto";
  } else if (/^(Administración|Sistema|Desarrollo)$/i.test(n.category || "") || edgeCount > 0) {
    score = Math.min(62, 46 + edgeCount * 4); label = "Moderado";
  } else if (n.package || n.version) {
    score = 26; label = "Por verificar";
  } else {
    score = 34; label = "Indeterminado";
  }
  const cls = score >= 85 ? "risk-black" : score >= 65 ? "risk-red" : score >= 40 ? "risk-orange" : score >= 20 ? "risk-yellow" : "risk-green";
  return { score, label, cls };
};
const riskBadgeHtml = (score, label) => {
  const s = Number(score ?? 35);
  const cls = s >= 85 ? "risk-black" : s >= 65 ? "risk-red" : s >= 40 ? "risk-orange" : s >= 20 ? "risk-yellow" : "risk-green";
  return `<span class="riskPill ${cls}">${s}/100 · ${E(label || "Indeterminado")}</span>`;
};
const isSystemUnused = (n) => {
  if (!n) return true;
  if (n.protected || n.risk_protected || n.origin_kind === "sistema") return true;
  if (n.origin_kind === "usuario") return false;
  if (["Hardware", "Sistema operativo", "Servicio", "Red", "Seguridad"].includes(n.kind)) return true;
  if (/^(Administración|Sistema|Sistema operativo|Seguridad|Redes|Hardware)$/i.test(n.category || "")) return true;
  const ident = `${n.package || ""} ${n.path || ""} ${n.name || ""}`.toLowerCase();
  return /update-manager|gnome-disks|gnome-disk-utility|ubuntu-desktop|systemd|apt|dpkg|grub|cryptsetup|network-manager|\/sbin\//.test(ident);
};
function observedSince(n) {
  return n.usage?.last ? Number(n.usage.last) * 1000 : Date.parse(n.created);
}
function listedApplication(n) {
  return ["Aplicación","Herramienta"].includes(n.kind) && available(n) &&
    !n.exclude && n.install !== "No instalado";
}
function inactiveApplication(n) {
  return listedApplication(n) && !n.usage?.active && n.execution !== "En ejecución" &&
    observedSince(n) <= Date.now() - 30 * 86400000;
}
async function inactiveFileList(scripts) {
  let result;
  try {
    result = await api("inactiveFiles", {scripts, includeRecent: !cur.onlyInactive});
    if (!Array.isArray(result?.rows)) throw Error();
  } catch {
    return box(scripts ? "Scripts locales" : "Archivos generales",
      "No se pudo consultar la carpeta personal. Si acabas de actualizar, vuelve a abrir Russel System Management.");
  }
  const known = new Set(db.nodes.flatMap(n => [n.path, n.exe]).filter(Boolean));
  const items = result.rows.filter(r => !scripts || !known.has(r.path));
  const offset = cur.fileOffset || 0;
  const rows = items.slice(offset, offset + 60).map(r =>
    "<tr><td><b>" + E(r.name) + "</b><br><small>" + E(r.path) +
    "</small></td><td>" + E(fmt(new Date(r.last * 1000).toISOString())) +
    "</td><td>" + Math.max(0,Math.floor((Date.now()/1000-r.last)/86400)) +
    " días</td><td>" + E(r.size.toLocaleString("es-MX")) +
    " B</td><td>" + btn("Copiar ruta", "copy", r.path, "copy") + "</td></tr>");
  return box((scripts ? "Scripts y herramientas locales" : "Archivos generales") + " · " + items.length,
    "<p>" + (cur.onlyInactive ? "Al menos 30 días sin accesos ni cambios registrados. " : "") + "Un acceso puede ser automático. " +
    (scripts ? "La fecha no confirma una ejecución. Incluye posibles módulos de otros programas." :
      "Se revisan carpetas personales comunes. Los scripts se muestran en Aplicaciones.") +
    "</p>" + (result.partial ? "<p>Revisión parcial por límites de exploración o permisos.</p>" : "") +
    (rows.length ? table(["Nombre y ubicación","Último acceso o cambio","Tiempo","Tamaño","Acción"], rows)
      : "<p>Sin coincidencias en las carpetas revisadas.</p>") +
    (offset ? btn("Anterior", "fileOffset", offset - 60) : "") +
    (offset + 60 < items.length ? btn("Siguiente", "fileOffset", offset + 60) : ""));
}
function buckets() {
  const a = appList(),
    n = db.nodes.filter(available);
  return {
    Pendientes: pending(),
    Actualizaciones: n.filter((x) => x.available && !x.package),
    Errores: {
      length:
        ((db.incidents?.counts?.active || 0) +
          (db.incidents?.counts?.recurrent || 0)) ||
        (db.incidents?.counts?.unread || 0),
    },
    "En desarrollo": projects().filter(
      (x) => !["Completado", "Archivado", "Eliminado"].includes(x.stage) && !x.missing,
    ),
    "Sin uso reciente": n.filter(inactiveApplication)
      .sort((a,b) => observedSince(a) - observedSince(b)),
    "Por documentar": n.filter(
      (x) =>
        x.doc &&
        !x.why &&
        !x.missing &&
        !["Eliminado", "Archivado"].includes(x.life),
    ),
    Instaladas: a.filter((x) => x.install === "Instalado" && !x.missing),
    Operativas: a.filter((x) => x.health === "Verificado"),
    "Sin probar": a.filter(
      (x) =>
        !x.missing &&
        x.life !== "Eliminado" &&
        (!x.verification || x.verification === "Por comprobar") &&
        x.status !== "Probado",
    ),
    "Configuración incompleta": n.filter((x) => x.config === "Incompleta"),
    "En pausa": projects().filter((x) => x.stage === "Pausado"),
    "Sin avance": projects().filter((x) =>
      db.alerts.some(
        (a) => a.reason === "Proyecto sin avance" && a.node === x.id,
      ),
    ),
    Revisiones: db.alerts,
    "Respaldos pendientes": of("Respaldo").filter(
      (n) => n.verification !== "Verificado",
    ),
    "Próximas revisiones": n
      .filter((x) => x.review)
      .sort((a, b) => a.review.localeCompare(b.review)),
  };
}
function summary() {
  const b = buckets();
  const activeTab = cur.page === "Mantenimiento" ? (cur.tab || "Panel") : "";
  const items = [
    { id: "Actualizaciones", label: "Actualizaciones", count: b.Actualizaciones.length, ico: "refresh-cw", tone: "green" },
    { id: "En desarrollo", label: "En desarrollo", count: b["En desarrollo"].length, ico: "code-2", tone: "blue" },
    { id: "Centro de errores", label: "Centro de errores", count: b.Errores.length, ico: "triangle-alert", tone: "red" },
    { id: "Pendientes", label: "Pendientes", count: b.Pendientes.length, ico: "clipboard-list", tone: "orange" },
    { id: "Revisiones", label: "Revisiones", count: b.Revisiones.length, ico: "clipboard-check", tone: "amber" },
    { id: "Por documentar", label: "Por documentar", count: b["Por documentar"].length, ico: "file-text", tone: "purple" },
    { id: "Todas las tareas", label: "Todas las tareas", count: db.tasks.length, ico: "layers", tone: "turq" },
  ];
  return (
    '<nav class="summary" aria-label="Accesos rápidos de mantenimiento">' +
    items
      .map(
        (x) =>
          '<button type="button" class="sumBtn sum-' +
          x.tone +
          (activeTab === x.id ? " on" : "") +
          '"' +
          attr("bucket", x.id) +
          ">" +
          icon(x.ico) +
          "<b>" +
          x.count +
          "</b><span>" +
          E(x.label) +
          "</span></button>",
      )
      .join("") +
    "</nav>"
  );
}
function quickDashboard() {
  const cards = areas.map((area) => {
    const nodes = area === "Archivos" ? [] :
      area === "Proyectos" ? projects() :
      area === "Inteligencia artificial" ? of("Modelo") : scope(area);
    const errors = nodes.filter(n => n.execution === "Error" || n.health === "Error").length;
    const label = area === "Archivos" ? "Explorar carpetas" :
      area === "Inteligencia artificial" ? nodes.length + (nodes.length === 1 ? " modelo" : " modelos") :
      nodes.length + (nodes.length === 1 ? " elemento" : " elementos");
    return "<button" + attr("go", area) + ">" + icon(sections[area], errors ? "red" : "orange") +
      "<span><b>" + E(area) + "</b><small>" + label +
      (errors ? " · " + errors + " con error" : "") + "</small></span></button>";
  });
  const alerts = db.alerts.length ? btn("Revisiones (" + db.alerts.length + ")", "bucket", "Revisiones", "bell") : "";
  return hero("Mi computadora", find("os")?.name || "Inventario local", "monitor", alerts) +
    summary() + '<div class="quickAreas">' + cards.join("") + "</div>";
}
async function quickProject(n) {
  const d = await api("detail", { node: n.id });
  const last = d.logs[0];
  const waiting = pending().filter(t => t.node === n.id || t.project === n.id);
  const next = waiting[0]?.title || d.component.next || "Sin próximo paso registrado";
  return hero(n.name, d.component.objective || n.desc || n.stage, sym(n), proProgress(n)) +
    '<div class="quickProject">' +
    box("Próximo paso", "<b>" + E(next) + "</b><p>" + waiting.length + " pendientes</p>") +
    box("Último cambio", last ? historyHtml([last]) : "Sin actividad registrada") +
    "</div>" + btn("Ver información completa", "density", "full", "maximize-2");
}
function dashboard() {
  if (brief()) return quickDashboard();
  const main = areaNode(
    "PC de Russel",
    [
      find("os")?.name,
      find("cpu")?.desc?.split(" with")[0],
      find("ram")?.desc,
      find("gpu")?.name,
    ]
      .filter(Boolean)
      .join(" · "),
    "Hardware",
    "go",
    "monitor",
  );
  main.id = "PC";
  main.label = "Mi computadora";
  main.action = "homeRoot";
  const cards = areas.map((k) =>
    areaNode(
      k,
      k === "Archivos" ? "Explorar carpetas" : scope(k).length + " elementos",
      k,
      "go",
      sections[k],
      "blue",
    ),
  );
  return (
    diagram(
      [[main], cards.slice(0, 4), cards.slice(4, 7), cards.slice(7)],
      cards.map((n) => ["PC", n.id]),
    )
  );
}
function relations(nodes, focus, subset = db.edges) {
  let links = subset.filter(([a, b]) => find(a) && find(b));
  if (focus) links = links.filter(([a, b]) => a === focus || b === focus);
  if (nodes)
    links = links.filter(([a, b]) => nodes.includes(a) && nodes.includes(b));
  if (cur.proof) links = links.filter((e) => e[3] === cur.proof);
  if (!cur.proof)
    links = links.filter(
      (e, i, l) => l.findIndex((x) => x[0] === e[0] && x[1] === e[1]) === i,
    );
  const ids = [
    ...new Set([
      ...(nodes || []),
      ...(focus ? [focus] : []),
      ...links.flatMap((l) => l.slice(0, 2)),
    ]),
  ].filter(find);
  let levels = [],
    remaining = new Set(ids);
  while (remaining.size) {
    let layer = [...remaining].filter(
      (id) => !links.some(([a, b]) => b === id && remaining.has(a)),
    );
    if (!layer.length) layer = [[...remaining][0]];
    levels.push(layer.map((id) => item(id)));
    for (const id of layer) remaining.delete(id);
  }
  listing = links;
  return diagram(levels, links, true);
}
function proProgress(n) {
  return n.kind === "Proyecto"
    ? "<div>" +
        bar(n.percent) +
        "<small>" +
        (n.done || 0) +
        " de " +
        (n.total || 0) +
        " tareas</small></div>"
    : badge(technical(n));
}
function projectView(n) {
  const p = n.id,
    kids = db.nodes.filter(
      (x) =>
        available(x) &&
        (x.parent === p || x.project === p) &&
        x.id !== p &&
        !["Dependencia", "Paquete"].includes(x.kind),
    );
  let list = kids.length
    ? kids
    : db.edges
        .filter((e) => e[0] === p)
        .map((e) => find(e[1]))
        .filter(Boolean);
  const t = cur.tab || "Estructura interna";
  const intro =
    hero(
      n.name,
      n.objective || n.desc?.split(". ")[0] || full(n),
      sym(n),
      proProgress(n),
    ) +
    tabs(
      ["Estructura interna", "Archivos", "Dependencias", "Tareas", "Historial"],
      t,
    );
  if (t === "Archivos")
    return (
      intro +
      (full(n).startsWith("/")
        ? btn("Explorar ruta asociada", "exploreNode", n.id, "folder-open")
        : empty("Registra una ruta en la ficha."))
    );
  if (t === "Tareas") return intro + projectSteps(p);
  if (t === "Historial")
    return (
      intro +
      btn("Consultar bitácora del proyecto", "projectLogs", p, "history")
    );
  if (t === "Dependencias")
    return (
      intro +
      relations([p, ...db.edges.filter((e) => e[0] === p).map((e) => e[1])]) +
      (detail.component?.id === p ? linksHtml(detail.links, p) : "")
    );
  list.sort(
    (a, b) => Number(a.kind === "Entorno") - Number(b.kind === "Entorno"),
  );
  const names = {
    ui: "Interfaz GTK",
    core: "Motor principal",
    providers: "Proveedores",
    database: "Base de datos",
    memory: "Memoria",
    hardware: "Hardware",
    learning: "Aprendizaje",
    voice: "Voz",
    profile: "Perfil",
  };
  const levels = [[item(p, "select", n.stage || "Proyecto")]],
    edges = [];
  if (!cur.collapsed)
    for (let i = 0; i < list.length; i += 4) {
      const group = list.slice(i, i + 4);
      levels.push(
        group.map((k) => ({
          ...item(k.id, "drill", k.kind),
          label: names[k.name] || k.name,
        })),
      );
      edges.push(...group.map((x) => [p, x.id]));
    }
  return (
    intro +
    btn(
      cur.collapsed ? "Expandir" : "Contraer",
      "collapse",
      "",
      "chevrons-up-down",
      "flat",
    ) +
    diagram(levels, edges)
  );
}
function filterBox(nodes) {
  const options = (k, title) =>
    '<select data-filter="' +
    k +
    '" aria-label="' +
    title +
    '"><option value="">' +
    title +
    "</option>" +
    opt(
      [
        ...new Set(
          nodes
            .map((n) => (k === "status" ? technical(n) : n[k]))
            .filter(Boolean),
        ),
      ].sort(),
      filters[k],
    ) +
    "</select>";
  return FilterToolbar(
    '<label class="filterSearch">' +
      icon("search") +
      '<input id="within" placeholder="Buscar aquí…" aria-label="Buscar aquí" value="' +
      E(filters.q) +
      '" size="16"></label>' +
      options("status", "Estado") +
      options("source", "Método") +
      options("kind", "Tipo") +
      btn("Limpiar", "clear", "", "eraser", "filterClearBtn"),
  );
}
function filtered(n) {
  return (
    ["kind", "source", "status"].every(
      (k) =>
        !filters[k] || filters[k] === (k === "status" ? technical(n) : n[k]),
    ) &&
    (!filters.q || n.name.toLowerCase().includes(filters.q.toLowerCase()))
  );
}
function paged(total) {
  const offset = cur.offset || 0;
  return (
    '<div class="toolbar">' +
    (offset
      ? btn("Anterior", "offset", Math.max(0, offset - 60), "arrow-left")
      : "") +
    "<small>" +
    Math.min(offset + 1, total) +
    "–" +
    Math.min(offset + 60, total) +
    " de " +
    total +
    "</small>" +
    (offset + 60 < total
      ? btn("Siguiente", "offset", offset + 60, "arrow-right")
      : "") +
    "</div>"
  );
}
function nodeTable(nodes, paginate = true, filter = true) {
  const entries = filter ? nodes.filter(filtered) : nodes;
  const offset = paginate ? cur.offset || 0 : 0;
  if (brief() && cur.tab !== "Sin uso reciente") {
    const rows = entries.slice(offset, offset + 60).map(n => tr("select", n.id, [
      icon(sym(n), "orange") + E(n.name),
      n.kind === "Proyecto" ? proProgress(n) : badge(shade(n)),
      `<button type="button" class="miniAiBtn" data-do="rceNode" data-id="${E(n.id)}" title="Analizar con IA (RCE 2.0)">✨ IA</button>`,
    ]));
    return (filter ? filterBox(nodes) : "") + table(["Nombre", "Estado", "IA"], rows) +
      (paginate && entries.length > 60 ? paged(entries.length) : "");
  }
  const s = cur.page === "Servicios",
    models = cur.page === "Inteligencia artificial",
    updates = cur.page === "Mantenimiento" && cur.tab === "Actualizaciones",
    unused = cur.page === "Mantenimiento" && cur.tab === "Sin uso reciente";
  const idleSince = (raw) => {
    if (!raw) return "Sin registro";
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return "Sin registro";
    const mins = Math.max(0, Math.floor((Date.now() - d.getTime()) / 60000));
    if (mins < 60) return mins + " min";
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return hrs + " h";
    const days = Math.floor(hrs / 24);
    if (days < 30) return days + (days === 1 ? " día" : " días");
    const months = Math.floor(days / 30);
    return months + (months === 1 ? " mes" : " meses");
  };
  const rows = entries
    .slice(offset, offset + 60)
    .map((n) => {
      const lastRaw = unused && n.usage?.last ? new Date(Number(n.usage.last)*1000).toISOString() : "";
      const dateTxt = n.usage?.active || n.execution === "En ejecución" ? "En ejecución" : lastRaw ? fmt(lastRaw) : "Sin uso registrado";
      return tr(unused ? "unusedImpact" : "select", n.id, [
        icon(sym(n), "orange") + E(n.name),
        ...(s
          ? [E(n.category), badge(n.execution), E(n.boot || "—")]
          : models
            ? [
                E(n.params || "—"),
                E(n.size == null ? "—" : n.size + " GiB"),
                badge(n.execution),
              ]
            : updates
              ? [
                  E(n.version || "—"),
                  n.available ? badge(n.available) : E(n.review || "—"),
                  E(n.source),
                  badge(shade(n)),
                ]
              : unused
                ? (() => {
                    const qr = quickRiskInfo(n);
                    const simHtml = n.simulated
                      ? '<span class="riskPill risk-green">Sí</span>'
                      : '<span class="riskPill risk-red">No</span>';
                    return [
                      E(dateTxt),
                      badge(n.usage?.active || n.execution === "En ejecución" ? "Ahora" : lastRaw ? idleSince(lastRaw) : "En el mapa desde " + fmt(n.created)),
                      `<span class="riskPill ${qr.cls}">${qr.score}/100 · ${E(qr.label)}</span>`,
                      E(n.source),
                      simHtml,
                    ];
                  })()
                : [
                    E(
                      n.available
                        ? n.version + " → " + n.available
                        : n.version || n.review || "—",
                    ),
                    E(n.source),
                    badge(shade(n)),
                  ]),
        `<button type="button" class="miniAiBtn" data-do="rceNode" data-id="${E(n.id)}" title="Analizar con IA (RCE 2.0)">✨ IA</button>`,
      ]);
    });
  return (
    (filter ? filterBox(nodes) : "") +
    table(
      [
        ...(s
          ? ["Servicio", "Ámbito", "Estado", "Arranque"]
          : models
            ? ["Modelo", "Tamaño", "En disco", "Estado"]
            : updates
              ? ["Componente", "Versión actual", "Revisión / Disponible", "Origen", "Estado"]
              : unused
                ? ["Componente", "Último uso observado", "Tiempo o inicio del seguimiento", "Clasificación", "Origen", "Simulación"]
                : ["Componente", "Versión / Revisión", "Origen", "Estado"]),
        "IA",
      ],
      rows,
    ) +
    (paginate && entries.length > 60 ? paged(entries.length) : "")
  );
}
function historyHtml(logs) {
  return (
    logs
      .map((r, i) =>
        line(
          r.title,
          fmt(r.time) + " · " + r.kind,
          "log",
          r.id,
          "circle-check",
          r.kind === "Experiencia" ? "orange" : "blue",
        ),
      )
      .join("") || empty()
  );
}
async function view() {
  const p = cur.page,
    t = cur.tab,
    id = cur.root;
  if (p === "Notificaciones") return noticesView();
  if (p === "Docker" && !scope(p).length) {
    listing = [];
    return (
      hero("Docker", "Inventario local", "container") +
      empty(
        db.sync?.warnings?.docker
          ? "No se pudo consultar el motor local. Revisa Diagnóstico."
          : "Sin Docker detectado. Tras instalarlo, pulsa Revisar inventario.",
      )
    );
  }
  if (currentMode() === "rel") return scopedRelations(p);
  if (currentMode() === "hier") {
    if (p === "Vista general") return dashboard();
    if (p === "Arquitectura") {
      const groups = [
        ["Equipo", "Hardware", "Sistema operativo", "Redes", "Seguridad"],
        ["Software", "Aplicaciones", "Servicios", "Docker"],
        ["Trabajo", "Proyectos", "Inteligencia artificial", "Archivos"],
      ];
      const edges = groups.flatMap(([name, ...children]) => [
        ["Vista general", name],
        ...children.map((k) => [name, k]),
      ]);
      graph = { key: "Arquitectura:hier", edges, rel: false, showEdgeLabels: false };
      listing = [];
      const nodeBtn = (n) =>
        '<button class="node ' +
        (n.id === cur.id ? "selected" : "") +
        '" data-n="' + E(n.id) + '"' + attr(n.action, n.id) + ">" +
        icon(n.ico, n.cl) +
        "<div><b>" + E(n.label) + "</b><small>" + E(n.sub) + "</small></div></button>";
      const rootHtml = '<div class="layer">' + nodeBtn(areaNode("Mi computadora", "Vista general", "Vista general", "go", "monitor")) + '</div>';
      const colsHtml =
        '<div class="archCols">' +
        groups
          .filter(([name]) => !cur.branch || name === cur.branch)
          .map(([name, ...children]) =>
            '<div class="archCol">' +
              nodeBtn(areaNode(name, children.length + " áreas", name, "architectureGroup", "layers", "blue")) +
              children.map((k) => nodeBtn(areaNode(k, "Abrir sección", k, "go", sections[k], "green"))).join("") +
            '</div>',
          )
          .join("") +
        '</div>';
      return (
        hero(
          "Arquitectura",
          "Cada rama muestra sus áreas directamente debajo en su propia columna.",
          "layers",
        ) +
        '<div id="viewport" class="' + (diagramEditMode ? "editMode" : "") + '"><div id="canvas">' +
          '<svg id="wires"></svg>' + rootHtml + colsHtml +
        '</div></div>' +
        '<div class="zoom"><div class="buttons">' +
          btn("−", "minus") + btn("100 %", "fit", "", "", "scale") + btn("+", "plus") + btn("Modo edición", "toggleEditMode", "", "move", diagramEditMode ? "on" : "") + btn("Restablecer", "resetLayout", "", "rotate-ccw") +
        '</div><canvas id="mini" width="164" height="100" title="Minimapa"></canvas></div>'
      );
    }
    if (p === "Proyectos" && !id) return familyBoard();
    if (p === "Proyectos" && id && find(id)) return brief() ? quickProject(find(id)) : projectView(find(id));
    if (p === "Archivos") {
      const path = cur.path || db.home;
      try {
        const data = await api("files", { path, offset: cur.offset || 0 });
        fileItems = data.items;
        const termCwd = typeof termState !== "undefined" ? termState.cwd : "";
        const termHere = Boolean(termCwd && termCwd === path);
        const qName = (s) => (/[\s"'$`\\]/.test(s) ? `'${s}'` : s);
        const children = fileItems
          .slice(0, 60)
          .map((f, i) =>
            areaNode(
              f.name,
              f.kind,
              String(i),
              "file",
              f.kind === "Carpeta" ? "folder" : "file",
              termCwd && f.path === termCwd ? "orange" : "blue",
            ),
          );
        const edges = children.map((n, i) => {
          const f = fileItems[i];
          const cmd =
            f.kind === "Carpeta"
              ? "cd " + qName(termHere ? f.name : f.path)
              : "";
          return ["root", n.id, cmd, ""];
        });
        const rootLabel = termHere ? "Estás aquí · " + path : path;
        const diag = diagram(
          [
            [areaNode(rootLabel, termHere ? "Ubicación actual de la terminal" : "Abrir explorador", "root", "files", "folder", termHere ? "orange" : "blue")],
            children,
          ],
          edges,
        );
        if (graph) graph.showEdgeLabels = true;
        return (
          btn("Subir (cd ..)", "parent", "", "arrow-up") +
          (data.total > 60 ? paged(data.total) : "") +
          diag
        );
      } catch (e) {
        return empty(E(e.message)) + btn("Volver", "back");
      }
    }
    if (p !== "Hardware" && p !== "Redes") return treePage(p);
  } else if (
    [
      "Vista general",
      "Arquitectura",
      "Hardware",
      "Redes",
      "Docker",
      "Proyectos",
    ].includes(p)
  ) {
    return (
      hero(
        p,
        "Inventario activo",
        sections[p],
        p === "Proyectos"
          ? btn("Nuevo proyecto", "new", "Proyecto", "plus")
          : "",
      ) + nodeTable(scope(p))
    );
  }
  if (p === "Mapas V1") {
    const i = mapsV1.indexOf(t || mapsV1[0]);
    return (
      tabs(mapsV1, mapsV1[i]) +
      relations(db.nodes.filter((n) => legacyArea(n) === i).map((n) => n.id))
    );
  }
  if (p === "Hardware" || p === "Redes") {
    const hw = p === "Hardware",
      a = hw ? of("Hardware") : of("Red"),
      base = hw ? "Hardware de mi PC" : "Redes de mi PC";

    const root = areaNode(
      base,
      a.length + " componentes",
      "root",
      "collapse",
      hw ? "cpu" : "network",
    );
    const list = hw
      ? [
          item("cpu", "select", find("cpu")?.desc?.split(" with")[0]),
          item("gpu", "select", find("gpu")?.vram),
          item("ram", "select", find("ram")?.desc),
          areaNode(
            "Almacenamiento",
            "Discos y particiones",
            "Inventario",
            "files",
            "hard-drive",
            "green",
          ),
          item("board", "select", "Placa base"),
          areaNode(
            "Periféricos",
            "Dispositivos USB",
            "Inventario",
            "files",
            "usb",
            "purple",
          ),
        ]
      : a
          .map((n) => item(n.id))

          .filter(Boolean);
    return (
      btn("Ver inventario", "files", "", "list") +
      diagram(
        [
          [areaNode("Mi computadora", find("os")?.name || "Vista general", "Vista general", "go", "monitor")],
          [root],
          ...(cur.collapsed ? [] : [list.slice(0, 3), list.slice(3)]),
        ],
        [
          ["Vista general", "root"],
          ...list.filter(Boolean).map((n) => ["root", n.id]),
        ],
      )
    );
  }
  if (p === "Inteligencia artificial") {
    const models = of("Modelo"),
      others = [
        "ollama",
        "gemini",
        "nvidia",
        "cloud",
        "voice",
        "whisper",
        "piper",
        "db",
        "gpu",
      ].map(find);
    return (
      hero(
        "Modelos de IA",
        "Inventario, proveedores y estado de carga",
        "brain",
        badge(models.length + " modelos"),
      ) +
      tabs(["Modelos", "Proveedores", "Configuración"], t || "Modelos") +
      (t === "Proveedores"
        ? tiles(others)
        : t === "Configuración"
          ? box(
              "Motor local",
              line(
                "Ollama",
                "API local · 127.0.0.1:11434",
                "select",
                "ollama",
              ) + btn("Consultar dependencias", "rel", "ollama"),
            )
          : nodeTable(models, true, false) +
            "<h3>Proveedores de modelos</h3>" +
            tiles(["ollama", "gemini", "nvidia"].map(find)))
    );
  }
  if (p === "Aplicaciones") {
    const a = appList(),
      cats = [
        "Todas",
        ...new Set(a.map((n) => n.category || "Otras aplicaciones")),
      ];
    return (
      hero(
        "Aplicaciones",
        a.length + " fichas · dependencias agrupadas",
        "layout-grid",
        btn("Paquetes", "go", "Paquetes", "package"),
      ) +
      filterBox(a) +
      '<div class="split"><div class="tree box"><b>Categorías</b>' +
      cats
        .map((x) =>
          btn(x, "appcat", x, "folder", (t || "Todas") === x ? "current" : ""),
        )
        .join("") +
      "</div><div>" +
      nodeTable(
        a
          .filter(
            (x) =>
              !t || t === "Todas" || (x.category || "Otras aplicaciones") === t,
          )
          .filter(filtered),
        true,
        false,
      ) +
      "</div></div>"
    );
  }
  if (p === "Sistema operativo")
    return (
      hero(
        find("os")?.name,
        "Kernel " + find("os")?.version + " · " + find("os")?.desc,
        "monitor",
      ) +
      tabs(
        ["Extensiones", "Paquetes", "Servicios"],
        t || "Extensiones",
        "osview",
      ) +
      nodeTable(of("Sistema"))
    );
  if (p === "Servicios") {
    const a = of("Servicio");
    const intro =
      hero(
        "Servicios y procesos",
        a.length +
          " servicios · " +
          a.filter((n) => n.execution === "En ejecución").length +
          " en ejecución · " +
          a.filter((n) => n.execution === "Error").length +
          " errores",
        "settings",
      ) + tabs(["Servicios", "Procesos", "Puertos"], t || "Servicios");
    if (t && t !== "Servicios") {
      const l = await api("live"),
        ps = t === "Procesos",
        list = ps ? l.processes : l.ports;
      return (
        intro +
        table(
          ps
            ? ["Proceso", "PID", "RAM MiB"]
            : ["Dirección", "Puerto TCP", "PID"],
          list
            .slice(cur.offset || 0, (cur.offset || 0) + 60)
            .map((n) =>
              tr(
                "",
                null,
                ps
                  ? [E(n.name), n.pid, n.mb]
                  : [E(n.address), n.port, n.pid || "—"],
              ),
            ),
        ) +
        paged(list.length)
      );
    }
    return intro + nodeTable(a);
  }
  if (p === "Seguridad")
    return (
      hero(
        "Seguridad del sistema",
        "Comprobaciones locales de solo lectura",
        "shield-check",
        btn("Revisar", "go", "Diagnóstico", "shield"),
      ) +
      tiles(["access", "users", "firewall", "vpn", "backup"].map(find)) +
      "<h3>Respaldos localizados</h3>" +
      btn("Nueva copia de SQLite", "backup", "", "database-backup") +
      nodeTable(of("Respaldo"), true, false)
    );
  if (p === "Búsqueda" || p === "Paquetes") {
    const r = await api("lookup", {
      q: cur.q,
      offset: cur.offset,
      pkg: p === "Paquetes",
      source: cur.source,
    });
    r.items.forEach((n) => (extra[n.id] = n));
    return (
      hero(p, cur.q || "Inventario técnico", "search") +
      (p === "Paquetes"
        ? '<div class="toolbar"><input id="pkgq" placeholder="Nombre del paquete" value="' +
          E(cur.q) +
          '">' +
          ["Todos", "dpkg", "pip", "npm"]
            .map((s) => btn(s, "source", s))
            .join("") +
          "</div>"
        : "") +
      nodeTable(r.items, false, false) +
      paged(r.total)
    );
  }
  if (p === "Archivos") {
    try {
      return await explorer();
    } catch (e) {
      return box(
        "No se pudo abrir la ruta",
        E(e.message) + btn("Volver", "back"),
      );
    }
  }
  if (p === "Diagnóstico") {
    listing = await api("diagnosis");
    return (
      hero(
        "Diagnóstico",
        "Lectura local · sin reparaciones automáticas",
        "activity",
        btn("Revisar", "go", "Diagnóstico", "refresh-cw"),
      ) +
      box(
        "Comprobaciones",
        listing
          .map((x) =>
            line(
              x.title,
              find(x.node)?.name,
              "select",
              x.node,
              "triangle-alert",
            ),
          )
          .join("") || empty("Sin alertas en las reglas evaluadas."),
      ) +
      box(
        "Estado de los recolectores",
        Object.entries(db.sync?.warnings || {})
          .map(([k, v]) => pair(k, v))
          .join("") || "Sin incidencias comunicadas",
      ) +
      '<div class="tiles">' +
      of("Servicio")
        .filter((n) => /ashley|ollama/.test(n.name))
        .map((n) =>
          btn(n.name + " · " + technical(n), "select", n.id, "settings"),
        )
        .join("") +
      "</div>"
    );
  }
  if (p === "Mantenimiento") return maintain();
  if (p === "Informes") {
    const range = t || "Semana";
    lastReport = await api("report", { period: range, end: cur.end });
    return (
      hero(
        "Informes",
        "Actividad del periodo y situación actual",
        "file-chart-column",
      ) +
      tabs(["Día", "Semana", "Mes"], range) +
      '<div class="toolbar"><input type="date" id="end" value="' +
      E(cur.end) +
      '">' +
      btn("Guardar informe", "saveReport") +
      btn("Exportar", "reportDownload") +
      btn("Guardados", "reports") +
      "</div>" +
      box("", "<pre>" + E(lastReport) + "</pre>")
    );
  }
  const kind =
    p === "Sesiones"
      ? "Sesión"
      : p === "Experiencias"
        ? "Experiencia"
        : cur.kind;
  listing = await api("logs", {
    node: id,
    kind,
    q: cur.q,
    since: cur.since,
    offset: cur.offset,
  });
  return (
    hero(
      p,
      "Cambios significativos y contexto",
      "history",
      btn("Registrar", "entry", kind || "Avance", "plus"),
    ) +
    '<div class="toolbar"><select id="logKind"><option value="">Todos los tipos</option>' +
    opt(
      [
        "Avance",
        "Sesión",
        "Experiencia",
        "Tarea",
        "Decisión",
        "Informe",
        "Inventario",
        "V1",
        "Ficha",
        "Respaldo",
        "Seguimiento",
        "Tarea completada",
      ],
      kind,
    ) +
    '</select><input id="logsQ" value="' +
    E(cur.q) +
    '" placeholder="Filtrar bitácora"><input type="date" id="since" value="' +
    E(cur.since) +
    '">' +
    btn("Informes", "go", "Informes") +
    "</div>" +
    box("", historyHtml(brief() ? listing.slice(0, 1) : listing)) +
    (brief() && listing.length > 1 ? btn("Ver historial completo", "density", "full", "history") : "") +
    (!brief() && (cur.offset || listing.length === 60)
      ? paged(
          (cur.offset || 0) + listing.length + (listing.length === 60 ? 1 : 0),
        )
      : "")
  );
}

async function explorer() {
  const path = cur.path || db.home,
    offset = cur.offset || 0;
  const r = await api("files", { path, offset });
  fileItems = r.items;
  const dirs = [
    db.home,
    db.home + "/Documentos",
    db.home + "/Descargas",
    ...projects().map(full),
    "/",
    "/etc",
    "/usr",
    "/opt",
  ].filter(Boolean);
  const list = dirs
    .map(
      (x) =>
        '<details data-path="' +
        E(x) +
        '"><summary>' +
        icon("folder", "orange") +
        " " +
        E(x === db.home ? "Carpeta personal" : x.split("/").at(-1) || "/") +
        "</summary><div></div></details>",
    )
    .join("");
  return (
    '<div class="toolbar">' +
    btn("Subir", "parent", "", "arrow-up") +
    btn("Abrir carpeta", "folder", path, "folder-open") +
    btn("Copiar ruta", "copy", path, "copy") +
    btn("Analizar carpeta con IA", "rceDir", path, "sparkles") +
    btn("Actualizar", "refresh", "", "refresh-cw") +
    "</div><p>" +
    E(path) +
    '</p><div class="split"><div class="tree box">' +
    list +
    "</div><div>" +
    table(
      ["Nombre", "Tipo", "Tamaño", "Modificado", "IA"],
      r.items.map((n, i) =>
        tr("file", i, [
          icon(n.kind === "Carpeta" ? "folder" : "file", "orange") + E(n.name),
          n.kind,
          n.kind === "Carpeta" ? "—" : Math.ceil(n.size / 1024) + " KiB",
          E(n.modified.slice(0, 10)),
          `<button type="button" class="miniAiBtn" data-do="rceFile" data-id="${i}" title="Analizar con IA (RCE 2.0)">✨ IA</button>`,
        ]),
      ),
    ) +
    '<div class="toolbar">' +
    (offset ? btn("Anterior", "offset", offset - 100) : "") +
    (offset + 100 < r.total ? btn("Siguiente", "offset", offset + 100) : "") +
    r.total +
    " elementos</div></div></div>"
  );
}
document.addEventListener(
  "toggle",
  async (e) => {
    const path = e.target.dataset.path;
    if (!path || !e.target.open || e.target.lastChild.children.length) return;
    const r = await api("files", { path });
    e.target.lastChild.innerHTML =
      btn("Abrir", "folderMap", path, "folder-open") +
      r.items
        .filter((f) => f.kind === "Carpeta")
        .map(
          (n) =>
            '<details data-path="' +
            E(n.path) +
            '"><summary>' +
            icon("folder", "orange") +
            E(n.name) +
            "</summary><div></div></details>",
        )
        .join("");
  },
  true,
);
// La sección delimita los datos. El modo solo cambia su representación.
const areas = [
  "Hardware",
  "Sistema operativo",
  "Aplicaciones",
  "Servicios",
  "Inteligencia artificial",
  "Proyectos",
  "Archivos",
  "Redes",
  "Seguridad",
  "Docker",
];
const mapPages = ["Vista general", "Arquitectura", ...areas];
const available = (n) =>
  n && !n.missing && n.life !== "Eliminado" && n.life !== "Archivado";
function modesFor(p) {
  if (p === "Archivos") return ["hier", "files"];
  if (mapPages.includes(p)) return ["hier", "rel", "files"];
  if (["Historial", "Paquetes", "Búsqueda"].includes(p)) return ["files"];
  return [];
}
function currentMode() {
  const modes = modesFor(cur.page);
  if (modes.includes(cur.mode)) return cur.mode;
  return cur.page === "Archivos" || (cur.page === "Aplicaciones" && cur.tab)
    ? "files"
    : modes[0];
}
function areaOf(n) {
  if (n.source?.startsWith("Docker")) return "Docker";
  if (n.id === "ollama" || ["Proveedor", "Modelo"].includes(n.kind))
    return "Inteligencia artificial";
  if (n.launcher) return "Aplicaciones";
  return (
    {
      Hardware: "Hardware",
      Red: "Redes",
      Servicio: "Servicios",
      Proyecto: "Proyectos",
      Módulo: "Proyectos",
      Entorno: "Proyectos",
      Componente: "Proyectos",
      Aplicación: "Aplicaciones",
      Herramienta: "Aplicaciones",
      Directorio: "Archivos",
      Seguridad: "Seguridad",
      Respaldo: "Seguridad",
    }[n.kind] || "Sistema operativo"
  );
}
function scope(p) {
  if (p === "Aplicaciones")
    return appList().filter(
      (n) =>
        !cur.tab ||
        cur.tab === "Todas" ||
        (n.category || "Otras aplicaciones") === cur.tab,
    );
  return db.nodes.filter(
    (n) =>
      available(n) &&
      (!areas.includes(p) ||
        areaOf(n) === p ||
        (p === "Proyectos" && n.kind === "Proyecto")),
  );
}
function treePage(p) {
  const nodes = p === "Proyectos" ? projects() : scope(p);
  const category = (n) =>
    n.category || (p === "Aplicaciones" ? "Otras aplicaciones" : n.kind);
  const groups = [...new Set(nodes.map(category))].sort();
  const pcNode = areaNode(
    "Mi computadora",
    find("os")?.name || "Vista general",
    "Vista general",
    "go",
    "monitor",
  );
  const root = areaNode(
    p,
    nodes.length + " elementos",
    "root",
    "treeRoot",
    sections[p],
  );
  const toolbar = hero(
    p,
    "Selecciona una rama para explorar sus elementos.",
    sections[p],
    p === "Proyectos"
      ? btn("Nuevo proyecto", "new", "Proyecto", "plus")
      : btn("Ver lista", "files", "", "list"),
  );
  if (!nodes.length)
    return toolbar + empty("Sin elementos detectados en el último inventario.");
  if (!cur.group && groups.length > 1 && nodes.length > 12) {
    const groupNodes = groups.map((g) => {
      const count = nodes.filter((n) => category(n) === g).length;
      return areaNode(
        g,
        count + (count === 1 ? " elemento" : " elementos"),
        g,
        "group",
        "folder",
        "blue",
      );
    });
    return (
      toolbar +
      diagram(
        [[pcNode], [root], groupNodes],
        [
          ["Vista general", "root"],
          ...groups.map((g) => ["root", g]),
        ],
      )
    );
  }
  const rows = nodes.filter((n) => !cur.group || category(n) === cur.group);
  const offset = cur.offset || 0;
  if (brief()) {
    return toolbar + (cur.group ? btn("Todas las ramas", "treeRoot", "", "arrow-left") : "") +
      tiles(rows.slice(offset, offset + 60), p === "Proyectos" ? "project" : "select") +
      (rows.length > 60 ? paged(rows.length) : "");
  }
  const children = rows
    .slice(offset, offset + 60)
    .map((n) => item(n.id, n.kind === "Proyecto" ? "project" : "select"));
  if (cur.group) {
    root.sub = "Volver a " + p;
    const grpId = "grp:" + cur.group;
    const grpNode = areaNode(
      cur.group,
      rows.length + (rows.length === 1 ? " elemento" : " elementos"),
      grpId,
      "treeRoot",
      "folder-open",
      "blue",
    );
    return (
      toolbar +
      btn("Todas las ramas", "treeRoot", "", "arrow-left") +
      (rows.length > 60 ? paged(rows.length) : "") +
      diagram(
        [[pcNode], [root], [grpNode], children],
        [
          ["Vista general", "root"],
          ["root", grpId],
          ...children.map((n) => [grpId, n.id]),
        ],
      )
    );
  }
  return (
    toolbar +
    (rows.length > 60 ? paged(rows.length) : "") +
    diagram(
      [[pcNode], [root], children],
      [
        ["Vista general", "root"],
        ...children.map((n) => ["root", n.id]),
      ],
    )
  );
}
function scopedRelations(p) {
  const global = !areas.includes(p);
  const members = new Set(scope(p).map((n) => n.id));
  const focus = cur.focus;
  const links = db.edges.filter(
    ([a, b, , proof]) =>
      available(find(a)) &&
      available(find(b)) &&
      (!cur.proof || cur.proof === proof) &&
      (focus ? a === focus || b === focus : members.has(a) || members.has(b)),
  );
  const tools =
    '<div class="toolbar">' +
    (focus ? btn("Volver a " + p, "allLinks", "", "arrow-left") : "") +
    '<select id="proof" aria-label="Evidencia"><option value="">Todas las evidencias</option>' +
    opt([...new Set(db.edges.map((e) => e[3]))], cur.proof) +
    "</select>" +
    (cur.id ? btn("Nueva relación", "edit", cur.id, "link") : "") +
    "</div>";
  const intro =
    hero(
      focus ? find(focus)?.name : p,
      links.length +
        " relaciones · " +
        (focus
          ? "Conexiones directas"
          : global
            ? "Selecciona un área para ver sus relaciones"
            : "Selecciona un elemento para consultar sus conexiones"),
      "network",
    ) + tools;
  if (global && !focus) {
    listing = links;
    const frequency = new Map(), pairs = new Map(),
      counts = new Map();
    for (const [a, b] of links) {
      const x = areaOf(find(a)),
        y = areaOf(find(b));
      for (const k of new Set([x, y])) counts.set(k, (counts.get(k) || 0) + 1);
      if (x !== y) {
        const key = x + "|" + y;
        frequency.set(key, (frequency.get(key) || 0) + 1);
        pairs.set(key, [x, y, "Conexiones"]);
      }
    }
    const strongest = [...frequency.keys()].sort((a,b) => frequency.get(b) - frequency.get(a)).slice(0, 6);
    const cards = areas.map((k) =>
      areaNode(
        k,
        (counts.get(k) || 0) + " relaciones",
        k,
        "relArea",
        sections[k],
        "blue",
      ),
    );
    return (
      intro +
      (brief() && pairs.size > 6 ? "<small>Se muestran los 6 vínculos más frecuentes entre áreas.</small>" : "") +
      diagram(
        [cards.slice(0, 2), cards.slice(2, 6), cards.slice(6)],
        brief() ? strongest.map(key => pairs.get(key)) : [...pairs.values()],
        true,
      )
    );
  }
  const start = cur.offset || 0;
  const slice = links.slice(start, start + 60);
  if (brief() && slice.length) {
    const direct = links.filter(e => e[0] === cur.id || e[1] === cur.id);
    const sample = (direct.length ? direct : slice).slice(0, 5);
    return intro + "<small>Vista rápida · hasta 5 conexiones</small>" + relations(null, focus, sample) +
      (links.length > sample.length ? btn("Ver todas las relaciones", "density", "full", "network") : "");
  }
  if (!slice.length) {
    listing = [];
    return (
      intro +
      empty("Sin relaciones registradas para esta selección.") +
      btn("Explorar elementos", "files", "", "list")
    );
  }
  return (
    intro +
    (links.length > 60 ? paged(links.length) : "") +
    relations(null, focus, slice)
  );
}
function pendingNotices(page) {
  return db.notices.filter(
    (n) =>
      page === "Vista general" ||
      page === "Notificaciones" ||
      n.section === page,
  );
}
function noticesView() {
  const list = pendingNotices(cur.area || "Notificaciones");
  return (
    hero(
      "Notificaciones",
      list.length +
        (list.length === 1 ? " cambio pendiente" : " cambios pendientes"),
      "bell",
      list.length
        ? btn("Marcar todos como leídos", "ack", "", "check-check")
        : "",
    ) +
    '<div class="toolbar">' +
    btn("Todas las secciones", "notices") +
    [...new Set(db.notices.map((n) => n.section))]
      .map((k) => btn(k, "notices", k, "", cur.area === k ? "on" : ""))
      .join("") +
    "</div>" +
    (list.length
      ? list
          .map((n) =>
            box(
              n.title,
              "<small>" +
                E(n.section) +
                " · " +
                E(fmt(n.time)) +
                "</small><p>" +
                E(n.detail) +
                "</p>" +
                btn("Marcar como leído", "ack", n.id, "check") +
                btn("Abrir sección", "go", n.section, "arrow-right"),
            ),
          )
          .join("")
      : empty("No hay cambios pendientes.")) +
    btn("Ver historial", "go", "Historial", "history")
  );
}

function projectSteps(id) {
  const all = db.tasks
    .filter((t) => t.node === id || t.project === id)
    .sort((a, b) => a.time.localeCompare(b.time) || a.id.localeCompare(b.id))
    .map((t, i) => ({ ...t, step: t.step || i + 1 }))
    .sort((a, b) => a.step - b.step);
  const done = all.filter((t) => t.state === "Completada"),
    waiting = all.filter((t) => !["Cancelada", "Completada"].includes(t.state)),
    cancelled = all.filter((t) => t.state === "Cancelada");
  const row = (t) => {
    const checked = t.state === "Completada",
      inactive = t.state === "Cancelada";
    const meta = [t.state, t.origin, t.finished ? fmt(t.finished) : t.due]
      .filter(Boolean)
      .join(" · ");
    return (
      '<div class="stepRow ' +
      (checked ? "finished" : "") +
      '">' +
      (inactive
        ? icon("circle-minus")
        : '<button type="button" role="checkbox" aria-checked="' +
          checked +
          '" aria-label="' +
          E((checked ? "Reabrir " : "Completar ") + t.title) +
          '" data-step="' +
          E(t.step) +
          '" class="stepCheck"' +
          attr("toggleStep", t.id) +
          ">" +
          icon(checked ? "square-check" : "square") +
          "</button>") +
      '<button type="button" class="stepBody"' +
      attr("taskEdit", t.id) +
      "><strong>" +
      E(t.step + ". " + t.title) +
      "</strong><small>" +
      E(meta) +
      "</small><small>" +
      E(checked ? t.result : t.next || t.detail) +
      "</small></button></div>"
    );
  };
  return (
    '<section class="projectSteps"><div class="row between"><b>Plan de trabajo</b>' +
    btn("Actualizar", "reloadSteps", id, "refresh-cw") +
    "</div>" +
    bar(find(id)?.percent) +
    "<small>" +
    done.length +
    " de " +
    (done.length + waiting.length) +
    " pasos completados · Avance por peso</small>" +
    '<div class="toolbar">' +
    btn("Añadir paso", "task", id, "plus", "on") +
    btn("Exportar guía", "guide", id, "download") +
    "</div>" +
    "<h3>Tareas pendientes · " +
    waiting.length +
    "</h3>" +
    (waiting.map(row).join("") ||
      empty(
        all.length ? "Sin pendientes" : "Añade el primer paso del proyecto.",
      )) +
    "<h3>Completadas · " +
    done.length +
    "</h3>" +
    done.map(row).join("") +
    (cancelled.length
      ? "<h3>Canceladas</h3>" + cancelled.map(row).join("")
      : "") +
    "</section>"
  );
}

function familyOf(n) {
  if (n.candidate && !n.manual?.family) return "Por confirmar";
  return n.family || (n.life === "Planeado" ? "Planificados" : "Otros proyectos");
}
function familyNames() {
  return [...new Set([...(db.config.projectFamilies || ["Personal","Trabajo"]),
    ...projects().map(familyOf), "Planificados", "Otros proyectos"])];
}
function projectApps(n) {
  const ids = new Set(db.edges.filter(([a,b,k])=>a===n.id && k==="Genera aplicación").map(e=>e[1]));
  return appList().filter(a=>a.id===n.id || (a.project ? a.project===n.id : ids.has(a.id)));
}
function familyBoard() {
  const all = projects();
  const groups = familyNames();
  const active = cur.family || "";
  const toolbar = btn("Nueva familia","familyNew","","folder-plus") +
    btn("Detección","familyRoots","","settings") +
    btn("Nuevo proyecto","new","Proyecto","plus","on");
  return hero("Proyectos", all.length+" fichas · "+new Set(all.map(familyOf)).size+" grupos con proyectos","folder-kanban",
    '<div class="toolbar">'+toolbar+'</div>') +
    '<div class="tabs">'+btn("Todos","familyFilter","","",active?"":"on")+
    groups.map(f=>btn(f,"familyFilter",f,"",f===active?"on":"")).join("")+'</div>'+
    groups.filter(f=>!active||active===f).map(f=>{
      const rows=all.filter(n=>familyOf(n)===f);
      if(!rows.length && !active) return "";
      return '<section class="familyPanel"><h2>'+icon("folder",f==="Personal"?"purple":"orange")+E(f)+
        ' <small>'+rows.length+'</small></h2><div class="familyGrid">'+
        (rows.map(n=>{
          const apps=projectApps(n), ids=new Set([n.id,...apps.map(x=>x.id)]);
          const errors=(db.projectErrors||[]).filter(pair=>pair.some(x=>ids.has(x))).length;
          const pendingCount=(n.total||0)-(n.done||0);
          const label=n.total ? n.percent+" % · "+pendingCount+" pendientes":"Sin plan de tareas";
          return '<article><button class="familyTitle"'+attr("project",n.id)+'>'+icon(sym(n),"blue")+
            '<strong>'+E(n.name)+'</strong>'+icon("chevron-right")+'</button><small>'+
            E([n.version,n.stage || n.life || n.install,errors?errors+" incidentes":""].filter(Boolean).join(" · "))+
            '</small><div class="familyProgress">'+E(label)+(n.total?'<progress max="100" value="'+Number(n.percent)+'"></progress>':'')+'</div>'+
            (brief()?"":'<small>'+E(n.next||n.objective||n.path||"")+'</small>')+
            '<div class="toolbar">'+btn("Familia","familyAssign",n.id,"folder")+
            (brief()?"":btn("Guía","guide",n.id,"download"))+
            apps.map(a=>btn(apps.length===1?"Aplicación":a.name,"select",a.id,"app-window")).join("")+
            '</div></article>';
        }).join("")||empty("Usa Familia en una ficha para asignarla a este grupo."))+'</div></section>';
    }).join("");
}
