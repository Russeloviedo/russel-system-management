function metricBox() {
  return box(
    "Recursos actuales",
    ["CPU", "RAM", "GPU", "VRAM", "Swap", "Disco"]
      .map(
        (k) =>
          '<div class="row between"><b>' +
          k +
          "</b><small>" +
          ((monitor[k] ?? -1) < 0 ? "N/D" : monitor[k] + " %") +
          "</small></div>" +
          (monitor[k] >= 0
            ? '<progress value="' + monitor[k] + '" max="100"></progress>'
            : ""),
      )
      .join("") +
      ["MHz", "VRAM GiB", "RAM GiB", "Libre GiB", "Horas"]
        .map((k) => pair(k, monitor[k] ?? "N/D"))
        .join("") +
      Object.entries(monitor.Temperaturas || {})
        .map(([k, v]) => pair(k, v.length ? Math.max(...v) + " °C" : "N/D"))
        .join(""),
  );
}
async function refreshMeter() {
  if (document.hidden) return;
  try {
    monitor = await api("metrics");
    if ($("metrics")) $("metrics").innerHTML = metricBox();
    if ($("metricStatus")) {
      const cpuTxt = monitor.CPU != null && monitor.CPU >= 0 ? monitor.CPU + " %" : "—";
      const ramTxt = monitor.RAM != null && monitor.RAM >= 0 ? monitor.RAM + " %" : "—";
      $("metricStatus").textContent = "CPU " + cpuTxt + " · RAM " + ramTxt;
    }
  } catch {
    // Reconexión silenciosa en el siguiente ciclo del monitor
  }
}
let detail = {};
function right(t, x) {
  $("inspector").innerHTML =
    '<div class="rightTitle">' + icon("wrench") + E(t) + "</div>" + x;
  icons();
}
function fields(n, keys) {
  return Object.entries(keys)
    .map(([k, l]) => pair(l, n[k]))
    .join("");
}
function linksHtml(links, id) {
  return (
    links
      .map((l) =>
        line(
          (l.a === id ? "→ " : "← ") + (l.a === id ? l.dst : l.src),
          l.kind + " · " + l.proof,
          "select",
          l.a === id ? l.b : l.a,
          "link",
        ),
      )
      .join("") || empty("Sin conexiones registradas")
  );
}
async function inspect(token = epoch) {
  let p = cur.page,
    id = cur.id || cur.root;
  if (p === "Archivos") {
    const f = cur.file || {
      name: (cur.path || db.home).split("/").at(-1),
      path: cur.path || db.home,
      kind: "Carpeta",
    };
    const owner = db.nodes
      .filter(
        (n) =>
          full(n) &&
          full(n).startsWith("/") &&
          (full(n) === f.path || f.path.startsWith(full(n) + "/")),
      )
      .sort((a, b) => full(b).length - full(a).length)[0];
    return right(
      "Detalle del elemento",
      hero(f.name, f.kind, f.kind === "Carpeta" ? "folder" : "file") +
        fields(f, {
          path: "Ubicación",
          permissions: "Permisos",
          size: "Bytes",
          modified: "Modificado",
        }) +
        pair("Ruta relacionada", owner?.name) +
        btn("Copiar ruta", "copy", f.path, "copy") +
        btn(
          "Abrir carpeta",
          "folder",
          f.kind === "Carpeta" ? f.path : cur.path || db.home,
          "folder",
        ),
    );
  }
  if (!id && currentMode() === "rel")
    return right(
      "Dependencias del sistema",
      listing
        .map(([a, b, k, proof]) =>
          line(
            find(a)?.name + " → " + find(b)?.name,
            k + " · " + proof,
            "select",
            a,
            "link",
            /Inferida|Pendiente/.test(proof)
              ? "orange"
              : proof === "Comprobada"
                ? "green"
                : "blue",
          ),
        )
        .join("") || empty(),
    );
  if (!id && p === "Seguridad")
    return right(
      "Revisión de seguridad",
      box(
        "Controles locales",
        line(
          "Permisos de Codex",
          find("access")?.sandbox || "Revisar",
          "select",
          "access",
          "shield",
        ) +
          line(
            "Usuarios y grupos",
            "Identidades locales",
            "select",
            "users",
            "users",
          ) +
          line(
            "Comprobar VPN",
            find("vpn")?.connection || "Revisar",
            "select",
            "vpn",
            "network",
          ) +
          line(
            "Verificar copias",
            "Restaurar en una carpeta aislada",
            "select",
            "backup",
            "archive",
          ),
      ) + btn("Ejecutar revisión", "go", "Diagnóstico", "shield-check", "on"),
    );
  if (p === "Mantenimiento" && cur.tab === "Centro de errores") {
    if (errState.detail) {
      $("inspector").innerHTML = renderIncidentInspector(errState.detail);
      bindIncidentInspectorEvents(errState.detail);
      return;
    }
  }
  if (!id && ["Vista general", "Arquitectura", "Mantenimiento"].includes(p)) {
    const task = pending()[0];
    return right(
      "Mantenimiento y seguimiento",
      tabs(
        ["Pendientes", "Revisiones", "Historial"],
        cur.side || "Pendientes",
        "side",
      ) +
        (cur.side === "Historial"
          ? historyHtml(db.logs.slice(0, 7))
          : cur.side === "Revisiones"
            ? db.alerts
                .slice(0, 8)
                .map((a, i) => line(a.title, a.reason, "alert", i, "clock"))
                .join("") || empty("Sin revisiones vencidas")
            : box(
                "",
                pending()
                  .slice(0, 5)
                  .map((t) =>
                    line(
                      find(t.node)?.name || t.node,
                      t.title,
                      "select",
                      t.node,
                      "clipboard-check",
                    ),
                  )
                  .join("") || empty("Sin tareas pendientes"),
              )) +
        (task
          ? box(
              "Siguiente acción",
              pair("Componente", find(task.node)?.name) +
                pair("Prioridad", task.priority) +
                pair("Acción", task.next || task.title) +
                btn("Ver ficha", "select", task.node, "arrow-right", "on"),
            )
          : "") +
        btn("Nueva tarea", "task", "", "plus"),
    );
  }
  if (!id) {
    right(
      "Diagnóstico del sistema",
      '<div id="metrics">' + metricBox() + "</div>",
    );
    return;
  }
  const d = await api("detail", { node: id });
  if (token !== epoch) return;
  detail = d;
  const n = (d.component = Object.assign({}, find(id) || {}, d.component));
  extra[id] = n;
  const pro = n.kind === "Proyecto";
  let html =
    hero(n.name, n.kind, sym(n)) +
    tabs(
      [
        "General",
        "Seguimiento",
        "Conexiones",
        "Tareas",
        "Historial",
        "Detalles",
      ],
      detailTab,
      "detailTab",
    );
  const status = badge(technical(n));
  if (detailTab === "General") {
    for (const owner of projects().filter(x=>x.id!==id && projectApps(x).some(a=>a.id===id)))
      html += btn("Proyecto · "+owner.name,"project",owner.id,"folder");
    if (n.source === "dpkg")
      html += btn("Archivos del paquete", "relatedFiles", id, "files");
    if (["Motor", "Ollama", "pip", "npm"].includes(n.source))
      html += btn("Consultar versión publicada", "version", id, "refresh-cw");
    if (n.published)
      html +=
        pair("Versión publicada", n.published) +
        pair("Compatibilidad", "Sin verificar");

    if (pro)
      html +=
        projectSteps(id) +
        btn("Abrir arquitectura", "project", id, "network") +
        "<h3>Historial resumido</h3>" +
        historyHtml(d.logs.slice(0, 3));
    const purpose =
      n.why ||
      n.desc ||
      n.objective ||
      [
        n.kind || "Componente",
        n.category ? `de ${n.category}` : "",
        n.source ? `(origen: ${n.source})` : "",
        n.available ? "— tiene una actualización/revisión disponible para verificar." : "",
      ]
        .filter(Boolean)
        .join(" ");
    html +=
      box("¿Para qué sirve?", "<p>" + E(purpose) + "</p>") +
      fields(n, {
        why: "Motivo",
        next: "Próxima acción",
        version: "Versión actual",
        available: "Revisión / Disponible",
        installed: "Instalación registrada",
        dateSource: "Evidencia de fecha",
        checked: "Comprobación",
        updateSource: "Fuente de versión",
        connection: "Conexión",
        port: "Puerto",
        boot: "Arranque",
        driver: "Controlador",
        vram: "VRAM",
        params: "Parámetros",
        family: "Familia",
        quant: "Cuantización",
        capabilities: "Capacidades",
        size: "GiB",
        category: "Categoría",
        source: "Fuente",
        path: "Ruta",
      }) +
      pair("Ejecución", n.execution || "Desconocida") +
      "<p>" +
      status +
      "</p>";
    if (n.kind === "Hardware")
      html += '<div id="metrics">' + metricBox() + "</div>";
  } else if (detailTab === "Seguimiento") {
    html +=
      fields(n, {
        why: "Motivo",
        objective: "Objetivo",
        life: "Ciclo de vida",
        priority: "Prioridad",
        importance: "Importancia",
        config: "Configuración",
        install: "Instalación",
        health: "Funcionamiento",
        verification: "Verificación",
        reviewed: "Última revisión",
        review: "Próxima revisión",
        next: "Acción",
        problems: "Problemas",
        solution: "Solución",
        removed: "Baja",
        notes: "Notas",
        recent: "Uso",
      }) +
      pair("Proyecto", find(n.project)?.name) +
      pair(
        "Último uso observado",
        n.usage ? fmt(n.usage.last * 1000) : "Sin datos",
      ) +
      pair("Sesiones observadas", n.usage?.n) +
      pair("Último avance", n.last ? fmt(n.last) : "Sin registro") +
      pair("Duración aprox. (s)", n.usage?.seconds) +
      btn("Añadir experiencia", "experience", id);
  } else if (detailTab === "Conexiones")
    html +=
      btn("Mapa relacional", "rel", id, "network") +
      btn("Posible impacto", "impact", id, "workflow") +
      linksHtml(d.links, id);
  else if (detailTab === "Tareas" && pro) html += projectSteps(id);
  else if (detailTab === "Tareas")
    html +=
      btn("Nueva tarea", "task", id, "plus") +
      taskLines(taskList(id)) +
      "<h3>Completadas</h3>" +
      taskLines(taskList(id, true));
  else if (detailTab === "Historial")
    html += btn("Documentar sesión", "session", id) + historyHtml(d.logs);
  else
    html += Object.entries(n)
      .filter(([k, v]) => k !== "manual" && k !== "usage" && v != null)
      .map(([k, v]) => pair(k, v))
      .join("");
  html +=
    '<div class="toolbar">' +
    btn("Submapa", "drill", id, "network") +
    btn("Editar ficha", "edit", id, "pencil", "on") +
    btn("Contexto", "context", id, "copy") +
    btn("Tarea", "task", id, "plus") +
    (full(n).startsWith("/")
      ? btn("Ruta", "copy", full(n), "copy") +
        btn("Archivos", "exploreNode", id, "folder-open")
      : "") +
    (n.launcher ? btn("Abrir aplicación", "launch", id, "play") : "") +
    btn("Revisar", "scan", "", "refresh-cw") +
    "</div>";
  right(pro ? "Seguimiento del proyecto" : "Información del componente", html);
}

