async function maintain() {
  if (cur.tab === "Errores") cur.tab = "Centro de errores";
  db.incidents = await api("incidentsSummary");
  const t = cur.tab || "Panel",
    b = buckets();
  const intro = "";
  if (t === "Centro de errores") {
    return intro + (await renderErrorCenter());
  }
  if (t === "En desarrollo") {
    const list = b[t];
    return (
      intro +
      hero(
        t,
        "Todos los proyectos de desarrollo del usuario. Selecciona uno para revisar sus pasos o detecta avances.",
        "folder-kanban",
        btn("Nuevo proyecto", "new", "Proyecto", "plus") +
          btn("Detectar avances (IA)", "detectProgress", "", "sparkles"),
      ) +
      table(
        ["Proyecto", "Pendientes", "Completadas", "Avance"],
        list.map((n) =>
          tr("select", n.id, [
            E(n.name),
            taskList(n.id).length,
            taskList(n.id, true).length,
            bar(n.percent),
          ]),
        ),
      )
    );
  }
  if (t === "Panel")
    return (
      intro +
      '<div class="tiles">' +
      Object.entries(b)
        .map(
          ([k, v]) =>
            "<button" +
            attr("bucket", k) +
            '><strong class="orange" style="font-size:23px">' +
            v.length +
            "</strong>" +
            E(k) +
            "</button>",
        )
        .join("") +
      "</div>" +
      box("Requieren mi atención", taskLines(pending().slice(0, 4))) +
      box("Actividad reciente", historyHtml(db.logs.slice(0, 5)))
    );
  if (t === "Pendientes" || t === "Todas las tareas") {
    const rank = ["Crítica", "Alta", "Media", "Baja"];
    const tasks = [...(t === "Pendientes" ? pending() : db.tasks)].sort(
      (a, b) =>
        cur.order === "Fecha"
          ? (a.due || "9999").localeCompare(b.due || "9999")
          : rank.indexOf(a.priority) - rank.indexOf(b.priority),
    );
    const todayIso = new Date().toISOString().slice(0, 10);
    return (
      intro +
      '<div class="toolbar">' +
      btn("Nueva tarea", "task", "", "plus", "on") +
      btn("Por fecha", "order", "Fecha") +
      btn("Por prioridad", "order", "Prioridad") +
      "</div>" +
      table(
        ["Componente", "Próxima acción", "Iniciado", "Terminado", "Prioridad", "Estado"],
        tasks.map((a) => {
          const startedTxt = fmt(a.started || a.time);
          const done = a.state === "Completada";
          const overdue = !done && a.due && a.due <= todayIso;
          const termColor = done ? "var(--green)" : overdue ? "var(--red)" : "var(--mute)";
          const termLabel = done
            ? (fmt(a.finished || a.due) + " · Terminado")
            : overdue
              ? (a.due + " · Vencida")
              : (a.due ? a.due + " · En curso" : "En curso");
          return tr("taskEdit", a.id, [
            E(find(a.node)?.name || a.node),
            E(a.title) + "<br><small>" + E(a.next || a.due || "") + "</small>",
            "<small>" + E(startedTxt) + "</small>",
            '<span class="pill" style="--state:' + termColor + '">' + E(termLabel) + "</span>",
            badge(a.priority),
            badge(a.state),
          ]);
        }),
      )
    );
  }
  if (t === "Revisiones")
    return (
      intro +
      btn("Configurar reglas", "settings") +
      db.alerts
        .map((a, i) => line(a.title, a.reason, "alert", i, "bell"))
        .join("") +
      (db.alerts.length ? "" : empty("Sin recordatorios activos"))
    );
  if (t === "Por documentar")
    return (
      intro +
      '<div class="toolbar">' +
      btn("Documentar selección", "batch", "", "pencil") +
      btn("Seleccionar todas", "batchAll") +
      "</div>" +
      box(
        "",
        b[t]
          .map(
            (n) =>
              '<div class="row"><input type="checkbox" data-batch="' +
              E(n.id) +
              '" ' +
              (selectedBatch.has(n.id) ? "checked" : "") +
              ">" +
              btn(n.name, "select", n.id, sym(n), "flat") +
              "</div>",
          )
          .join("") || empty(),
      )
    );
  if (t === "Sin uso reciente") {
    const section = cur.unusedSection || "Aplicaciones";
    const sections =
      '<div class="navTierRow">' +
      SecondaryNavigation(
        "Tipo de contenido",
        [
          { id: "Aplicaciones", label: "Aplicaciones", icon: "layout-grid" },
          { id: "Archivos generales", label: "Archivos generales", icon: "folder" },
        ],
        section,
        "unusedSection",
      ) +
      '<span class="navTierDivider" aria-hidden="true"></span>' +
      ContextualSelector(
        "Periodo de inactividad",
        [
          { id: "Ver todo", label: "Ver todo", icon: "calendar" },
          { id: "Sin uso · 30 días o más", label: "Sin uso · 30 días o más", icon: "calendar-clock" },
        ],
        cur.onlyInactive ? "Sin uso · 30 días o más" : "Ver todo",
        "activityPeriod",
      ) +
      "</div>";
    if (section === "Archivos generales")
      return intro + sections + await inactiveFileList(false);
    const scopeMode = cur.unusedScope || "Todas";
    const allUnused = cur.onlyInactive ? b[t] : db.nodes.filter(listedApplication).sort((a,b)=>a.name.localeCompare(b.name));
    const userItems = allUnused.filter((n) => !isSystemUnused(n));
    const sysItems = allUnused.filter((n) => isSystemUnused(n));
    const shownItems =
      scopeMode === "Del usuario"
        ? userItems
        : scopeMode === "Del sistema"
          ? sysItems
          : allUnused;
    const scopeTabs = SegmentedControl(
      ["Todas", "Del sistema", "Del usuario"],
      scopeMode,
      "unusedScope",
    );
    if (cur.impactId && find(cur.impactId)) {
      const target = find(cur.impactId);
      const imp = cur.impactData || {};
      const parents = db.edges
        .filter(([a, b]) => b === target.id && find(a))
        .map(([a, , k, proof]) => ({ node: find(a), kind: k, proof }));
      const children = db.edges
        .filter(([a, b]) => a === target.id && find(b))
        .map(([, b, k, proof]) => ({ node: find(b), kind: k, proof }));
      const realRdeps = imp.reverse_deps || [];
      const belongsLayer = parents.length
        ? parents.slice(0, 8).map((x) => areaNode(x.node.name, "Pertenece a · " + (x.kind || "Relación"), x.node.id, "select", sym(x.node), "blue"))
        : [areaNode(target.category || areaOf(target), "Categoría / Área", "Vista general", "go", "layers", "blue")];
      const centerNode = areaNode(
        target.name,
        `Riesgo: ${imp.risk_level || "Indeterminado"} · Confianza: ${imp.confidence || "Baja"}`,
        target.id,
        "select",
        sym(target),
        imp.risk_level === "Bajo" ? "green" : imp.risk_level === "Crítico" || imp.risk_level === "Alto" ? "red" : "orange",
      );
      const impactNodes = [
        ...children.slice(0, 8).map((x) => ({
          id: x.node.id,
          node: areaNode(x.node.name, "Afectaría si se elimina · " + (x.kind || "Depende"), x.node.id, "select", sym(x.node), "red"),
          label: x.kind || "Afecta",
          proof: x.proof || "Comprobada",
        })),
        ...realRdeps.slice(0, 8).map((depName, idx) => ({
          id: "rdep:" + idx + ":" + depName,
          node: areaNode(depName, "Dependencia inversa real (sistema)", "rdep:" + idx + ":" + depName, "copy", "package", "red"),
          label: "Dependencia real",
          proof: "Comprobada",
        })),
      ];
      const impactLayer = impactNodes.length
        ? impactNodes.slice(0, 8).map((x) => x.node)
        : [
            areaNode(
              imp.protected ? "Componente protegido" : "Comprobación pendiente / sin dependientes",
              imp.limitations || "No eliminar sin verificar antes",
              "none:" + target.id,
              "select",
              imp.protected ? "shield" : "triangle-alert",
              "orange",
            ),
          ];
      const edges = [
        ...(parents.length
          ? parents.slice(0, 8).map((x) => [x.node.id, target.id, x.kind || "Usa", x.proof || "Comprobada"])
          : [["Vista general", target.id, "Pertenece", "Inventario"]]),
        ...(impactNodes.length
          ? impactNodes.slice(0, 8).map((x) => [target.id, x.id, x.label, x.proof])
          : [[target.id, "none:" + target.id, imp.protected ? "Protegido" : "Por determinar", "Conservador"]]),
      ];
      const sim = imp.simulation || {};
      const simText = sim.pending
        ? "Simulación pendiente (pulsa «Simular desinstalación»)."
        : sim.supported && sim.ok
          ? `Simulación APT: se eliminarían ${(sim.removed || []).length} paquete(s): ${(sim.removed || []).join(", ") || "ninguno"}`
          : (sim.error || "Simulación no disponible.");
      const extraInfo = realRdeps.length > 8 ? ` · Mostrando 8 de ${realRdeps.length} dependientes reales` : "";
      return (
        intro +
        scopeTabs +
        hero(
          target.name + " · Evaluación de impacto",
          `Paquete: ${imp.package_name || "No identificado"} · ${imp.usage_origin || "Sin registro"}${extraInfo} · Riesgo: ${imp.risk_score ?? 35}/100 (${imp.risk_level || "Indeterminado"})`,
          "shield-alert",
          btn("Volver", "unusedBack", "", "arrow-left") +
            btn(cur.impactDetails ? "Ocultar detalles" : "Detalles", "toggleImpactDetails", target.id, "info", cur.impactDetails ? "on" : "") +
            btn("Simular desinstalación", "simulateRemove", target.id, "play", "on") +
            btn(imp.manual_protected ? "Quitar protección" : "Proteger", "protectComponent", target.id, "shield") +
            btn("Sí lo uso", "markUsed", target.id, "circle-check") +
            (imp.verify_cmd ? btn("Terminal", "unusedVerifyCmd", target.id, "terminal") : "") +
            btn("Analizar con IA", "analyzeUnusedAi", target.id, "sparkles"),
        ) +
        (cur.impactDetails
          ? '<div class="errKpis" style="margin-bottom:10px">' +
              `<div class="card"><span>Frecuencia de uso</span><b>${E(imp.usage_freq || "Sin registro")}</b></div>` +
              `<div class="card"><span>Importancia funcional</span><b>${E(imp.functional_importance || "Por determinar")}</b></div>` +
              `<div class="card"><span>Riesgo (0–100)</span><b>${riskBadgeHtml(imp.risk_score ?? 35, imp.risk_level || "Indeterminado")}</b></div>` +
              `<div class="card"><span>Nivel de confianza</span><b>${E(imp.confidence || "Baja")}</b></div>` +
              `<div class="card"><span>Verificación</span><b>${E(imp.verification_status || "Pendiente")}</b></div>` +
              `<div class="card"><span>Protegido</span><b>${imp.protected ? "Sí" : "No"}</b></div>` +
            '</div>' +
            box("Resultado de simulación y evidencia", `<p>${E(simText)}</p>` + (imp.reasons || []).map((r) => `<p><small>• ${E(r)}</small></p>`).join(""))
          : "") +
        diagram([belongsLayer, [centerNode], impactLayer], edges, true)
      );
    }
    return (
      intro + sections +
      hero(
        cur.onlyInactive ? "Aplicaciones sin uso observado en 30 días" : "Aplicaciones y herramientas",
        `Del usuario: ${userItems.length} · Del sistema / protegidos: ${sysItems.length}. Sin uso registrado, el plazo comienza al entrar en el mapa. Selecciona una aplicación para revisar el impacto de quitarla.`,
        "clock",
      ) +
      scopeTabs +
      (shownItems.length ? nodeTable(shownItems) : "<p>No hay aplicaciones que cumplan el plazo de 30 días en este filtro.</p>") +
      (scopeMode !== "Del sistema" ? await inactiveFileList(true) : "")
    );
  }
  return (
    intro +
    hero(t, b[t]?.length + " fichas", "clipboard-list") +
    (t === "Actualizaciones"
      ? box(
          "Fuentes",
          "Candidatos según el índice APT disponible, Snap y Flatpak si responden. La compatibilidad final requiere comprobación. No se instala nada. " +
            btn("Revisar", "scan"),
        )
      : "") +
    nodeTable(b[t] || [])
  );
}
