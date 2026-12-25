const priorities = ["Alta", "Media", "Baja", "Crítica"],
  life = [
    "Descubierto",
    "Planeado",
    "Instalado",
    "En configuración",
    "En pruebas",
    "Operativo",
    "En mantenimiento",
    "Pausado",
    "Archivado",
    "Eliminado",
  ];
const categories = [
  "Inteligencia artificial",
  "Desarrollo",
  "Bases de datos",
  "Ofimática",
  "Navegadores",
  "Diseño gráfico",
  "Modelado 3D",
  "Multimedia",
  "Videojuegos",
  "Productividad",
  "Comunicación",
  "Administración",
  "Seguridad",
  "Virtualización",
  "Otras aplicaciones",
];
const kinds = [
  "Aplicación",
  "Proyecto",
  "Modelo",
  "Servicio",
  "Directorio",
  "Herramienta",
  "Configuración",
  "Hardware",
  "Red",
  "Sistema",
  "Seguridad",
  "Componente",
  "Módulo",
];
const relationTypes = [
  "Genera aplicación",
  "Depende de",
  "Utiliza",
  "Ejecuta",
  "Contiene",
  "Se comunica con",
  "Está instalado en",
  "Almacena información en",
  "Proporciona servicios a",
  "Está configurado mediante",
];
const validation = [
  "Por comprobar",
  "Implementado",
  "Prueba pendiente",
  "Verificado",
  "Error",
];
function picker(nodes, sel) {
  return (
    '<option value="">Sin asignar</option>' +
    nodes
      .map(
        (n) =>
          '<option value="' +
          E(n.id) +
          '" ' +
          (sel === n.id ? "selected" : "") +
          ">" +
          E(n.name) +
          "</option>",
      )
      .join("")
  );
}
function field(k, label, type, value) {
  let html;
  if (Array.isArray(type))
    html = '<select name="' + k + '">' + opt(type, value) + "</select>";
  else if (type === "nodes" || type === "projects") {
    let nodes =
      type === "projects"
        ? projects()
        : db.nodes.filter((n) => n.kind !== "Respaldo");
    if (value && !nodes.some((n) => n.id === value) && find(value))
      nodes = [find(value), ...nodes];
    html = '<select name="' + k + '">' + picker(nodes, value) + "</select>";
  } else if (type === "area")
    html = '<textarea name="' + k + '">' + E(value) + "</textarea>";
  else
    html =
      '<input name="' +
      k +
      '" type="' +
      (type || "text") +
      '" ' +
      (type === "checkbox" && value ? "checked" : "") +
      ' value="' +
      E(value) +
      '" ' +
      (k === "title" || k === "name" ? "required" : "") +
      ">";
  return (
    '<label class="' +
    (type === "area" ? "wide" : "") +
    '">' +
    E(label) +
    html +
    "</label>"
  );
}
function editor(title, n, defs, submit, extraHtml = "") {
  modal(
    title,
    '<form id="editor">' +
      defs.map(([k, l, t]) => field(k, l, t, n[k])).join("") +
      extraHtml +
      '<div class="wide toolbar"><button class="on" type="submit">Guardar</button>' +
      btn("Cancelar", "close") +
      "</div></form>",
  );
  $("editor").onsubmit = async (e) => {
    e.preventDefault();
    const form = e.target,
      v = Object.fromEntries(new FormData(form));
    for (const c of form.querySelectorAll("[type=checkbox]"))
      if (c.name) v[c.name] = c.checked;
    const button = form.querySelector("[type=submit]");
    button.disabled = true;
    try {
      await submit(v);
      $("dlg").close();
      await load();
      toast("Registro guardado en SQLite");
    } finally {
      button.disabled = false;
    }
  };
}
const batchFields = [
  ["why", "¿Por qué lo instalé?", "area"],
  ["objective", "Objetivo o problema que quiero resolver", "area"],
  ["project", "Proyecto asociado", "projects"],
  ["priority", "Prioridad", ["", ...priorities]],
  [
    "config",
    "Configuración",
    ["", "Incompleta", "Configurado", "No requiere", "Por comprobar"],
  ],
  ["review", "Próxima revisión", "date"],
];
function addEdge(target = "", type = "Utiliza", proof = "Manual") {
  let d = document.createElement("div");
  d.className = "toolbar";
  d.innerHTML =
    '<select aria-label="Tipo">' +
    opt(relationTypes, type) +
    '</select><select aria-label="Destino" style="max-width:230px">' +
    picker(db.nodes, target) +
    '</select><select aria-label="Evidencia">' +
    opt(["Manual", "Comprobada", "Inferida", "Pendiente", "Manual V1"], proof) +
    "</select>" +
    btn("Quitar", "unlink");
  $("edgeList").append(d);
}
async function edit(id, newkind) {
  let d = id ? await api("detail", { node: id }) : null;
  const n = d?.component || {
    kind: newkind || "Aplicación",
    stage:
      newkind === "Proyecto" && cur.tab === "En desarrollo"
        ? "En desarrollo"
        : "",
    priority: "Media",
    life: "Planeado",
    parent: cur.root,
  };
  if (!id && n.kind==="Proyecto" && cur.family && cur.family!=="Por confirmar") n.family=cur.family;
  const defs = [
    ["name", "Nombre"],
    ["kind", "Tipo", [...new Set([n.kind, ...kinds])]],
    ["category", "Categoría"],
    ...(n.kind==="Proyecto" ? [["family","Familia",["",...familyNames().filter(f=>f!=="Por confirmar")]]] : []),
    ["parent", "Dentro de", "nodes"],
    ["desc", "Descripción y función técnica", "area"],
    ...batchFields,
    ["life", "Ciclo de vida", life],
    ["importance", "Importancia", ["", ...priorities]],
    [
      "stage",
      "Estado del proyecto",
      ["", "En desarrollo", "Activo", "Pausado", "Finalizado", "Archivado"],
    ],
    ["technologies", "Tecnologías"],
    ["path", "Ruta"],
    ["version", "Versión documentada"],
    ["installed", "Fecha de instalación con evidencia", "date"],
    [
      "install",
      "Instalación",
      ["", "Instalado", "Presente", "Planeado", "No detectado", "Eliminado"],
    ],
    ["verification", "Verificación", validation],
    [
      "health",
      "Funcionamiento",
      ["", "Verificado", "Error", "En pruebas", "Desconocido"],
    ],
    ["reviewed", "Última revisión", "date"],
    ["next", "Próxima acción"],
    ["problems", "Problemas"],
    ["solution", "Solución"],
    ["url", "Documentación o sitio oficial"],
    ["evidence", "Evidencia"],
    ["removed", "Motivo de eliminación"],
    ["notes", "Notas", "area"],
    ["note", "Resumen del cambio"],
    ["exclude", "Excluir del seguimiento de uso", "checkbox"],
  ];
  editor(
    id ? "Editar ficha" : "Registrar componente",
    n,
    defs,
    async (v) => {
      const edges = [...$("edgeList").children]
        .map((el) => {
          const [type, target, proof] = [...el.querySelectorAll("select")].map(
            (s) => s.value,
          );
          return [target, type, proof];
        })
        .filter((x) => x[0]);
      for (const k of Object.keys(v))
        if (
          (!v[k] && !(k in (n.manual || {}))) ||
          (id &&
            String(v[k]) === String(n[k]) &&
            !(k in n.manual) &&
            k !== "name")
        )
          delete v[k];
      v.days = { ...n.days };
      for (const el of $("editor").querySelectorAll("[data-days]")) {
        if (el.value === "") delete v.days[el.dataset.days];
        else v.days[el.dataset.days] = Number(el.value);
      }
      cur.id = await api("save", { node: id || null, values: v, edges });
      detailTab = "General";
    },
    '<datalist id="cats">' +
      opt(categories) +
      '</datalist><details class="wide"><summary>Periodos por ficha en días</summary><div class="fields">' +
      Object.entries(db.rules)
        .map(
          ([k, v]) =>
            "<label>" +
            E(k) +
            '<input type="number" min="0" max="3650" data-days="' +
            E(k) +
            '" placeholder="' +
            v +
            '" value="' +
            E(n.days?.[k]) +
            '"></label>',
        )
        .join("") +
      '</div></details><div class="wide"><b>Conexiones documentadas</b><div id="edgeList"></div>' +
      btn("Añadir relación", "link", "", "plus") +
      "</div>",
  );
  $("editor").elements.category.setAttribute("list", "cats");
  for (const e of d?.links || [])
    if (e.a === id && !["Detectada", "Jerarquía manual"].includes(e.proof))
      addEdge(e.b, e.kind, e.proof);
}
function entry(kind, node, old = {}) {
  const v = {
    node: node || cur.id || cur.root || "map",
    priority: "Media",
    weight: 1,
    origin: "Manual",
    ...old,
  };
  if (kind === "Tarea" && !v.step) {
    const list = db.tasks
      .filter((t) => t.node === v.node || t.project === v.node)
      .sort((a, b) => a.time.localeCompare(b.time) || a.id.localeCompare(b.id));
    v.step = old.id
      ? list.findIndex((t) => t.id === old.id) + 1
      : Math.max(list.length, ...list.map((t) => Number(t.step) || 0)) + 1;
  }
  const common = [
    ["title", "Título breve"],
    ["node", "Componente", "nodes"],
    ["detail", "Resumen", "area"],
  ];
  const defs =
    kind === "Tarea"
      ? [
          [
            "type",
            "Tipo",
            [
              "Configuración",
              "Verificación",
              "Desarrollo",
              "Corrección",
              "Investigación",
              "Actualización",
              "Optimización",
              "Mantenimiento",
              "Documentación",
              "Seguridad",
            ],
          ],
          ["project", "Proyecto", "projects"],
          ["priority", "Prioridad", priorities],
          ["step", "Orden del paso", "number"],
          ["weight", "Peso de 1 a 100", "number"],
          [
            "instructions",
            "Cómo reproducir este paso en otro equipo (sin secretos)",
            "area",
          ],
          [
            "state",
            "Estado",
            [
              "Pendiente",
              "En progreso",
              "Bloqueada",
              "Completada",
              "Cancelada",
            ],
          ],
          ["started", "Iniciado (fecha/hora)"],
          ["due", "Terminado / Fecha promesa", "date"],
          ["review", "Próxima revisión", "date"],
        ]
      : [
          ["objective", "Objetivo"],
          ["reason", "Motivo"],
          ["origin", "Origen"],
          ["changes", "Cambios o intentos", "area"],
          ["tests", "Pruebas realizadas"],
          ["issues", "Problemas o errores"],
          ["solution", "Soluciones aplicadas"],
          ["pending", "Pendientes generados"],
        ];
  if (kind === "Experiencia")
    defs.push(
      ["versions", "Contexto y versiones"],
      ["action", "Acción sin secretos"],
      ["exit", "Código de salida"],
      ["verified", "Solución verificada"],
    );
  editor(
    kind,
    v,
    [
      ...common,
      ...defs,
      ["result", "Resultado"],
      ["verification", "Verificación", validation],
      ["next", "Próxima acción"],
      ["evidence", "Evidencia o referencia"],
      ["notes", "Notas", "area"],
    ],
    async (values) => {
      const node = values.node;
      delete values.node;
      if (!node) throw Error("Selecciona un componente.");
      if (kind === "Tarea") values.origin = "Manual";
      await api("entry", {
        kind,
        node,
        values,
        id: old.id,
        revision: old.id && kind === "Tarea" ? old.revision || 0 : undefined,
      });
    },
  );
}
function settings() {
  const defs = [
    ["theme", "Apariencia", ["Automático", "Claro", "Oscuro"]],
    ["start", "Página inicial", ["Vista general", "Mantenimiento"]],
    [
      "color",
      "Colorear por",
      [
        "Estado técnico",
        "Ciclo de vida",
        "Prioridad",
        "Configuración",
        "Actualizaciones",
        "Uso reciente",
      ],
    ],
    ["opacity", "Opacidad de paneles (70–100)", "number"],
    ["quietStart", "Silencio desde", "time"],
    ["quietEnd", "Silencio hasta", "time"],
    ["reports", "Informes al abrir", ["Manual", "Día", "Semana", "Mes"]],
    ["notify", "Notificación de escritorio al abrir", "checkbox"],
  ];
  const n = {
    opacity: 100,
    quietStart: "22:00",
    quietEnd: "08:00",
    ...db.config,
  };
  Object.entries(db.rules).forEach(([k, v], i) => {
    defs.push(["day" + i, k + " · días", "number"]);
    n["day" + i] = v;
  });
  editor(
    "Configuración y apariencia",
    n,
    defs,
    async (v) => {
      v.rules = {};
      Object.keys(db.rules).forEach((k, i) => {
        v.rules[k] = Number(v["day" + i]);
        delete v["day" + i];
      });
      v.opacity = Math.max(70, Math.min(100, Number(v.opacity)));
      if (
        v.notify &&
        "Notification" in window &&
        Notification.permission === "default"
      )
        await Notification.requestPermission();
      await api("config", { values: v });
      db.config = { ...db.config, ...v };
      appearance();
    },
    '<div class="wide">' +
      btn("Restablecer avisos silenciados", "unhide") +
      "</div>",
  );
}
async function handle(a, id, el) {
  if (a === "openChat") return openChat();
  if (a === "openTerm") return openTerm();
  if (a === "errorSettings") return openErrorSettingsModal();
  if (a === "go" && id === aiPage && el?.closest("#sectionMenu")) return go(aiPage, {mode:"files",tab:"Modelos"});
  if (a === "shortcut") return go(shortcuts[id][0], shortcuts[id][1]);
  if (a === "favorite") return toggleFavorite(id);
  let n = find(id) || detail.component;
  switch (a) {
    case "familyFilter":
      return go("Proyectos",{family:id});
    case "familyNew":
      return editor("Nueva familia",{},[["name","Nombre"]],async v=>{
        const f=v.name.trim();
        if(!f || f==="Por confirmar" || f.length>60 || familyNames().some(x=>x.toLowerCase()===f.toLowerCase()))
          throw Error("Elige un nombre único de hasta 60 caracteres.");
        await api("config",{values:{projectFamilies:[...(db.config.projectFamilies||["Personal","Trabajo"]),f]}});
        cur.family=f;
      });
    case "familyRoots":
      return editor("Detección de proyectos",{projectRoots:db.config.projectRoots??"~/Proyectos\n~/Projects\n~/Documentos/Proyectos"},
        [["projectRoots","Carpetas de trabajo dentro de tu carpeta personal, una por línea","area"]],
        v=>api("config",{values:v}),'<p>Revisar inventario examina las subcarpetas directas de hasta 24 rutas. Git y un manifiesto confirman un proyecto. Una sola señal queda por confirmar. El nombre de la familia al inicio de la carpeta permite asignarla.</p>');
    case "familyAssign":
      return editor("Familia de "+n.name,{family:n.family||"Otros proyectos"},
        [["family","Familia",familyNames().filter(f=>f!=="Por confirmar")]],
        v=>api("save",{node:id,values:{name:n.name,family:v.family}}));
    case "density": {
      if (brief() === (id === "brief")) return;
      if (!brief()) fullPanelHidden = document.body.classList.contains("rightOff");
      await api("config", { values: { density: id } });
      db.config.density = id;
      applyDensity();
      return render();
    }
    case "go":
      return go(id);
    case "homeRoot":
      return go("Arquitectura");
    case "osview":
      return go(id === "Extensiones" ? "Sistema operativo" : id, {
        mode: "files",
      });
    case "appcat":
      return go("Aplicaciones", {
        mode: "files",
        tab: id,
        group: id === "Todas" ? null : id,
      });
    case "bucket":
      if (id === "Errores" || id === "Centro de errores") {
        Object.assign(errState, { sub:"Vista general", q:"", severity:"", state:"", source:"", since:"" });
        return go("Mantenimiento", {tab:"Centro de errores"});
      }
      return go("Mantenimiento", { tab: id });
    case "side":
      cur.side = id;
      return inspect();
    case "project":
      return go("Proyectos", { root: id, id });
    case "projectLogs":
      return go("Historial", { root: id });
    case "back":
    case "forward": {
      const src = a === "back" ? past : future,
        dst = a === "back" ? future : past;
      if (src.length) {
        dst.push({
          ...cur,
          savedFilters: filters,
          scroll: $("center").scrollTop,
        });
        cur = src.pop();
        filters = cur.savedFilters || {};
        detailTab = "General";
        $("query").value = cur.q || "";
        render();
      }
      return;
    }
    case "up":
      if (cur.path) return handle("parent");
      if (cur.root && find(cur.root)?.parent)
        return handle("drill", find(cur.root).parent);
      return go(cur.root ? cur.page : "Vista general");
    case "ack":
    case "ackSection": {
      const list = pendingNotices(
        a === "ackSection" ? id : cur.area || "Notificaciones",
      );
      await api("ackInventory", {
        ids: list
          .filter((n) => a === "ackSection" || !id || n.id === id)
          .map((n) => n.id),
      });
      await load();
      return toast("Lectura registrada");
    }
    case "notices":
      return go("Notificaciones", { area: id });
    case "architectureGroup":
      return go("Arquitectura", { branch: cur.branch === id ? null : id });
    case "treeRoot":
    case "group":
      return go(cur.page, { mode: "hier", group: a === "group" ? id : null });
    case "relArea":
      return go(id, { mode: "rel" });
    case "hier":
    case "files":
    case "rel": {
      const page = modesFor(cur.page).includes(a) ? cur.page : "Vista general";
      const focus =
        a === "rel" ? (find(id) ? id : cur.id || cur.root) : undefined;
      const state = page === cur.page ? { ...cur } : {};
      if (page === "Aplicaciones" && state.group) state.tab = state.group;
      if (page === "Aplicaciones" && state.tab === "Todas") state.group = null;
      return go(
        page,
        {
          ...state,
          mode: a,
          focus,
          id: focus || state.id,
          offset: 0,
          scroll: 0,
        },
        page === cur.page ? filters : {},
      );
    }
    case "allLinks":
      return go(cur.page, {
        ...cur,
        mode: "rel",
        root: null,
        id: null,
        focus: null,
        offset: 0,
      });
    case "tab":
      return go(cur.page, { ...cur, tab: id, offset: 0, scroll: 0 });
    case "offset":
      cur.offset = Number(id);
      return render();
    case "refresh":
      return render();
    case "source":
      cur.source = id === "Todos" ? "" : id;
      cur.offset = 0;
      return render();
    case "order":
      cur.order = id;
      return render();
    case "detailTab":
      detailTab = id;
      return inspect();
    case "close":
      return $("dlg").close();
    case "sidebar":
      showSections(!$("leftMenu").classList.contains("expanded"));
      if ($("leftMenu").classList.contains("expanded")) $("rail").querySelector("button")?.focus();
      return;
    case "aside":
      if (!$("chatSide").hidden) return openChat(false);
      document.body.classList.toggle("rightOff");
      if ($("viewport")) layout();
      return;
    case "theme": {
      const theme = {
        Automático: "Claro",
        Claro: "Oscuro",
        Oscuro: "Automático",
      }[db.config.theme || "Automático"];
      await api("config", { values: { theme } });
      db.config.theme = theme;
      appearance();
      toast(theme);
      return;
    }
    case "settings":
      return settings();
    case "clear":
      filters = {};
      cur.offset = 0;
      return render();
    case "toggleIconLegend":
      return toggleIconLegend();
    case "fit":
      return fit(true);
    case "toggleEditMode": {
      diagramEditMode = !diagramEditMode;
      const vp = $("viewport");
      if (vp) vp.classList.toggle("editMode", diagramEditMode);
      const btnEl = document.querySelector('[data-do="toggleEditMode"]');
      if (btnEl) btnEl.classList.toggle("on", diagramEditMode);
      toast(
        diagramEditMode
          ? "Modo edición activado: arrastra tarjetas y líneas."
          : "Modo edición desactivado: haz clic para navegar.",
      );
      return;
    }
    case "resetLayout": {
      if (graph) {
        const lay = getLayoutMap();
        delete lay.nodes[graph.key];
        delete lay.wires[graph.key];
        delete manualPos[graph.key];
        api("config", { values: { diagram_layout: lay } }).catch(() => {});
        toast("Diseño del diagrama restablecido.");
      }
      return render();
    }
    case "plus":
    case "minus":
      return scale(a === "plus" ? 1.2 : 1 / 1.2);
    case "collapse":
      cur.collapsed = !cur.collapsed;
      return render();
    case "select":
      cur.id = id;
      detailTab = "General";
      document.body.classList.remove("rightOff");
      for (const b of document.querySelectorAll("[data-n],tr[data-do]"))
        b.classList.toggle(
          b.tagName === "TR" ? "sel" : "selected",
          (b.dataset.n || b.dataset.id) === id,
        );
      if (cur.tab === "En desarrollo" && find(id)?.kind === "Proyecto")
        await load();
      else await inspect();
      if ($("viewport")) layout();
      if (innerWidth <= 880) $("inspector").scrollIntoView();
      return;
    case "drill":
      if (!byId[id]) {
        detailTab = "Conexiones";
        return inspect();
      }
      return go("Proyectos", { root: id, id });
    case "new":
      return edit(null, id === "Proyecto" ? id : null);
    case "edit":
      return edit(
        find(id) ? id : cur.id || cur.root || detail.component?.id || "map",
      );
    case "link":
      return addEdge();
    case "unlink":
      return el.parentElement.remove();
    case "reloadSteps":
      await load();
      return toast("Plan actualizado");
    case "guide":
      return download(
        "Guia-" + n.name.replace(/[^a-zA-Z0-9_-]/g, "-") + ".md",
        await api("projectGuide", { node: id }),
        "text/markdown;charset=utf-8",
      );
    case "toggleStep": {
      const t = db.tasks.find((x) => x.id === id);
      const state = t.state === "Completada" ? "Pendiente" : "Completada";
      el.disabled = true;
      try {
        await api("entry", {
          kind: "Tarea",
          node: t.node,
          id,
          revision: t.revision || 0,
          values: { state, origin: "Manual", step: Number(el.dataset.step) },
        });
        await load();
        return toast(
          state === "Completada"
            ? "Paso completado y registrado"
            : "Paso reabierto",
        );
      } finally {
        el.disabled = false;
      }
    }
    case "detectProgress": {
      const res = await api("projectProgress", { auto_apply: true });
      db = await api("state");
      const doneCount = (res.projects || []).reduce((s, p) => s + (p.matched_task_ids?.length || 0), 0);
      toast(`Avances revisados en ${(res.projects || []).length} proyectos (${doneCount} tareas completadas).`);
      return render();
    }
    case "fileOffset":
      cur.fileOffset = Number(id);
      return render();
    case "activityPeriod":
      return go("Mantenimiento", {tab:"Sin uso reciente", unusedSection:cur.unusedSection, unusedScope:cur.unusedScope, onlyInactive:id !== "Ver todo"});
    case "unusedSection":
      return go("Mantenimiento", { tab: "Sin uso reciente", unusedSection: id });
    case "unusedScope":
      return go("Mantenimiento", { tab: "Sin uso reciente", onlyInactive:cur.onlyInactive, unusedScope: id });
    case "unusedImpact": {
      const imp = await api("unusedImpact", { node: id }).catch(() => null);
      db = await api("state");
      return go("Mantenimiento", { tab: "Sin uso reciente", onlyInactive:cur.onlyInactive, unusedScope: cur.unusedScope, impactId: id, id, impactData: imp, impactDetails: false });
    }
    case "toggleImpactDetails":
      return go("Mantenimiento", { ...cur, impactDetails: !cur.impactDetails });
    case "simulateRemove": {
      toast("Simulando desinstalación (solo lectura)…");
      const imp = await api("unusedImpact", { node: id, simulate: true }).catch(() => null);
      db = await api("state");
      return go("Mantenimiento", { tab: "Sin uso reciente", onlyInactive:cur.onlyInactive, unusedScope: cur.unusedScope, impactId: id, id, impactData: imp, impactDetails: true });
    }
    case "protectComponent": {
      const nextProt = !(cur.impactData?.manual_protected);
      const imp = await api("protectComponent", { node: id, protected: nextProt });
      db = await api("state");
      toast(nextProt ? "Componente marcado como protegido." : "Protección manual retirada.");
      return go("Mantenimiento", { tab: "Sin uso reciente", onlyInactive:cur.onlyInactive, unusedScope: cur.unusedScope, impactId: id, id, impactData: imp });
    }
    case "analyzeUnusedAi": {
      const imp = cur.impactData || {};
      const n = find(id);
      if (!n) return;
      openChat(true);
      const q = $("question");
      if (q) {
        q.value =
          "Evalúa de forma conservadora el impacto de eliminar este componente (NO reduzcas el riesgo ni autorices desinstalación automática):\n" +
          `Componente: ${n.name}\nPaquete: ${imp.package_name || "No identificado"} (${imp.package_version || "N/D"})\n` +
          `Riesgo: ${imp.risk_level || "Indeterminado"} · Importancia: ${imp.functional_importance || "Por determinar"} · Confianza: ${imp.confidence || "Baja"}\n` +
          `Dependientes reales: ${(imp.reverse_deps || []).join(", ") || "Ninguno detectado"}\n` +
          `Simulación APT: ${JSON.stringify(imp.simulation || {})}\n` +
          "Explica qué hace este componente, qué consecuencias tendría quitarlo y qué comprobación segura recomiendas.";
        q.focus();
      }
      return;
    }
    case "unusedBack":
      return go("Mantenimiento", { tab: "Sin uso reciente", onlyInactive:cur.onlyInactive, unusedScope: cur.unusedScope });
    case "markUsed":
      await api("markUsed", { node: id });
      db = await api("state");
      toast("Marcado como en uso reciente.");
      return go("Mantenimiento", { tab: "Sin uso reciente" });
    case "unusedVerifyCmd": {
      const cmd = cur.impactData?.verify_cmd;
      if (!cmd) return toast("Sin comando disponible para este elemento.");
      if (typeof openTerm === "function") {
        openTerm(true);
        const ti = $("termInput");
        if (ti) { ti.value = cmd; ti.focus(); }
      } else {
        modal("Comando de comprobación", `<pre>${E(cmd)}</pre>`);
      }
      return;
    }
    case "task":
      return entry("Tarea", find(id) ? id : null);
    case "taskEdit":
      return entry(
        "Tarea",
        null,
        db.tasks.find((x) => x.id === id),
      );
    case "experience":
      return entry("Experiencia", find(id) ? id : null);
    case "session":
      return entry("Sesión", find(id) ? id : null);
    case "entry":
      return entry(
        [
          "Tarea",
          "Experiencia",
          "Sesión",
          "Decisión",
          "Nota",
          "Revisión",
          "Avance",
        ].includes(id)
          ? id
          : "Avance",
      );
    case "hist":
      return go("Historial");
    case "log": {
      let r = [
        ...db.logs,
        ...db.tasks,
        ...listing,
        ...(detail.logs || []),
      ].find((x) => x.id === id);
      if (!r) return;
      modal(
        r.title,
        "<pre>" +
          E(
            [
              fmt(r.time),
              ...Object.entries(r)
                .filter(
                  ([k, v]) =>
                    !["id", "legacy", "title", "time"].includes(k) && v,
                )
                .map(([k, v]) => k + " · " + v),
            ].join("\n"),
          ) +
          "</pre>" +
          ([
            "Sesión",
            "Experiencia",
            "Tarea",
            "Avance",
            "Nota",
            "Revisión",
            "Decisión",
          ].includes(r.kind)
            ? btn("Corregir registro", "correct")
            : "") +
          (r.node ? btn("Ver ficha", "fromlog", r.node) : ""),
      );
      if ($("dlg").querySelector("[data-do=correct]"))
        $("dlg").querySelector("[data-do=correct]").onclick = () =>
          entry(r.kind, r.node, r);
      return;
    }
    case "fromlog":
      $("dlg").close();
      return handle("select", id);
    case "folderMap":
      return go("Archivos", { path: id });
    case "parent":
      return go("Archivos", {
        mode: currentMode(),
        path: (cur.path || db.home).split("/").slice(0, -1).join("/") || "/",
      });
    case "file": {
      const f = fileItems[Number(id)];
      if (f.kind === "Carpeta")
        return go("Archivos", { mode: currentMode(), path: f.path });
      cur.file = f;
      return inspect();
    }
    case "folder":
      return api("folder", { path: id });
    case "rceNode": {
      const nodeObj = find(id);
      if (nodeObj && typeof window.openRceForTarget === "function") {
        return window.openRceForTarget({
          id: nodeObj.id,
          label: nodeObj.name,
          page: cur.page,
          path: nodeObj.path || "",
        });
      }
      return;
    }
    case "rceFile": {
      const f = fileItems[Number(id)];
      if (f && typeof window.openRceForTarget === "function") {
        return window.openRceForTarget({
          id: f.path,
          label: f.name,
          page: "Archivos",
          action: f.kind === "Carpeta" ? "folder" : "file",
          path: f.path,
        });
      }
      return;
    }
    case "rceDir": {
      if (typeof window.openRceForTarget === "function") {
        return window.openRceForTarget({
          id,
          label: id.split("/").at(-1) || "/",
          page: "Archivos",
          action: "folder",
          path: id,
        });
      }
      return;
    }
    case "exploreNode": {
      let path = full(n);
      try {
        await api("files", { path });
      } catch {
        path = path.split("/").slice(0, -1).join("/") || "/";
      }
      return go("Archivos", { path });
    }
    case "copy":
      await navigator.clipboard.writeText(id);
      return toast("Ruta copiada");
    case "launch":
      if (confirm("¿Abrir " + n.name + " mediante el lanzador de Ubuntu?"))
        await api("launch", { node: id });
      return;
    case "relatedFiles":
      return modal(
        "Archivos del paquete",
        "<pre>" +
          E((await api("relatedFiles", { node: id })).join("\n")) +
          "</pre>",
      );
    case "version":
      if (
        confirm(
          "¿Consultar en el registro público el nombre de " +
            n.name +
            "? Se enviará solo el nombre o etiqueta.",
        )
      ) {
        const version = await api("version", { node: id });
        await load();
        toast("Publicado · " + version + " · Compatibilidad por comprobar");
      }
      return;
    case "scan":
      if (scanTimer) return api("cancel");
      await api("scan");
      return watch();
    case "backup":
      return modal(
        "Respaldo verificado",
        "<p>" + E(await api("backup")) + "</p>",
      );
    case "export":
      return download(
        "Russel-System-Map-V3.json",
        JSON.stringify(await api("export")),
      );
    case "import":
      return $("load").click();
    case "batchAll":
      selectedBatch = new Set(buckets()["Por documentar"].map((x) => x.id));
      return render();
    case "batch":
      if (!selectedBatch.size) return toast("Selecciona fichas primero.");
      return editor(
        "Documentar " + selectedBatch.size + " fichas",
        {},
        batchFields,
        async (values) => {
          await api("batch", { ids: [...selectedBatch], values });
          selectedBatch.clear();
        },
      );
    case "alert": {
      const r = db.alerts[Number(id)];
      modal(
        r.title,
        "<p>" +
          E(r.reason) +
          '</p><div class="toolbar">' +
          [
            "Revisado",
            "Posponer 7 días",
            "Completado",
            "Silenciar",
            "Descartar",
            "Crear tarea",
          ]
            .map((x) => btn(x, "remind", id))
            .join("") +
          "</div>",
      );
      return;
    }
    case "remind": {
      const r = db.alerts[Number(id)],
        action = el.textContent;
      if (action === "Crear tarea") {
        const title = r.reason + " · " + r.title;
        const existing = pending().find(
          (x) => x.node === r.node && x.title === title,
        );
        return entry("Tarea", r.node, existing || { title });
      }
      const days =
        action === "Revisado" ? 1 : action === "Posponer 7 días" ? 7 : 0;
      await api("snooze", {
        node: r.node,
        id: r.key,
        action,
        until: days
          ? new Date(Date.now() + days * 86400000).toLocaleDateString("sv-SE")
          : "9999-12-31",
      });
      $("dlg").close();
      return load();
    }
    case "unhide":
      await api("unhide");
      $("dlg").close();
      return load();
    case "context": {
      const text = JSON.stringify(await api("context", { node: id }), null, 2);
      modal(
        "Contexto técnico para asistente local",
        "<pre>" + E(text) + "</pre>" + btn("Copiar contexto", "copyContext"),
      );
      return;
    }
    case "copyContext":
      await navigator.clipboard.writeText(
        $("dlg").querySelector("pre").textContent,
      );
      return $("dlg").close();
    case "impact": {
      const list = await api("impact", { node: id });
      modal(
        "Impacto potencial",
        "<p>Relaciones entrantes hasta cuatro saltos. Una relación documentada no demuestra que el componente vaya a fallar.</p>" +
          list
            .map((x) => line(x.name, "Nivel " + x.level, "fromlog", x.id))
            .join(""),
      );
      return;
    }
    case "saveReport":
      await api("saveReport", { period: cur.tab || "Semana", end: cur.end });
      return toast("Informe guardado");
    case "reports":
      return go("Historial", { kind: "Informe" });
    case "reportDownload":
      return download("Informe-Russel.txt", lastReport, "text/plain");
    case "help":
      return modal(
        "Russel System Management (RSM) · v3.0.0-beta.1",
        "<p>Resumido muestra lo esencial. Pulsa Completo para ver la misma selección con todos sus detalles. El nivel se guarda automáticamente.</p><p>Usa Ctrl + K para buscar. Selecciona una ficha, arrastra el fondo del mapa y usa Ctrl + rueda para ampliar. Pulsa Arquitectura para navegar por categorías.</p><p>Las líneas discontinuas son relaciones inferidas o pendientes. Abre Conexiones para consultar su origen. La detección no prueba que una herramienta funcione.</p><p>Los datos son locales. Exporta antes de modificar o restaurar. No escribas credenciales.</p>" +
          btn("Abrir documentación", "folder", find("map").folder),
      );
  }
}
$("load").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (
    !file ||
    !confirm(
      "V1 se integra sin borrar fichas. Una copia de formato V2 (incluida V3) reemplaza los datos actuales después de crear un respaldo. ¿Continuar?",
    )
  )
    return;
  await api("restore", JSON.parse(await file.text()));
  cur = { page: "Vista general" };
  await load();
};
document.addEventListener("change", (e) => {
  const x = e.target;
  if (x.dataset.batch) {
    if (x.checked) selectedBatch.add(x.dataset.batch);
    else selectedBatch.delete(x.dataset.batch);
    return;
  }
  if (x.dataset.filter) filters[x.dataset.filter] = x.value;
  else if (x.id === "within") filters.q = x.value;
  else if (x.id === "proof") cur.proof = x.value;
  else if (x.id === "since") cur.since = x.value;
  else if (x.id === "end") cur.end = x.value;
  else if (x.id === "logKind") {
    cur.page = "Historial";
    cur.kind = x.value;
  } else if (["pkgq", "logsQ"].includes(x.id)) cur.q = x.value;
  else return;
  cur.offset = 0;
  render();
});
async function start() {
  if (secret?.startsWith("open-")) {
    secret = secret.slice(5);
    secret = (await api("login")).access;
  }
  if (secret) sessionStorage.setItem("map-session", secret);
  await load(true);
  await refreshMeter();
  setInterval(refreshMeter, 8000);
  setInterval(() => refreshIncidentCounts().catch(console.warn), 30000);
  setInterval(() => {
    if (!document.hidden) api("observe").then(() => {
      if (cur.page==="Proyectos" && !cur.root && !$("dlg").open &&
          !document.querySelector("textarea:focus,input:focus")) {
        cur.scroll=$("center").scrollTop;
        return load();
      }
    }).catch(console.warn);
  }, 120000);
  const c = db.config,
    t = new Date().toTimeString().slice(0, 5),
    a = c.quietStart || "22:00",
    b = c.quietEnd || "08:00",
    quiet = a > b ? t >= a || t < b : t >= a && t < b;
  if (
    c.notify &&
    !quiet &&
    db.alerts.length &&
    "Notification" in window &&
    Notification.permission === "granted" &&
    c.lastNotify !== new Date().toDateString()
  ) {
    new Notification("Russel System Management (RSM)", {
      body: db.alerts.length + " revisiones pendientes",
      tag: "rsm",
    });
    await api("config", { values: { lastNotify: new Date().toDateString() } });
  }
}
start().catch(error => {
  $("center").innerHTML = "<section><h2>No se pudo abrir el mapa</h2><p></p></section>";
  $("center").querySelector("p").textContent = error.message + " Si reiniciaste el servicio, abre Aplicaciones → Russel System Management y usa la pestaña nueva.";
});
window.addEventListener("focus", () => {
  if (
    db &&
    !$("dlg").open &&
    document.querySelector(".projectSteps") &&
    !scanTimer
  )
    load();
});
