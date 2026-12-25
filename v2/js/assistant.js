"use strict";

const CMD_KB = {
  pwd: {
    tech: "Imprime la ruta absoluta del directorio de trabajo actual.",
    simple: "Te dice exactamente en qué carpeta estás parado en este momento.",
    why: "Confirmar tu ubicación antes de crear, mover o borrar archivos.",
    change: "Sin pwd seguirías en el mismo lugar, pero no verías la ruta completa.",
  },
  ls: {
    tech: "Lista el contenido de un directorio.",
    simple: "Muestra los archivos y carpetas que hay dentro del lugar actual.",
    why: "Ver qué existe antes de entrar a una carpeta o abrir un archivo.",
    change: "Si lo quitas o cambias, no verás el listado en pantalla.",
  },
  cd: {
    tech: "Cambia el directorio de trabajo actual del shell.",
    simple: "Te mueve de una carpeta a otra, como abrir una puerta.",
    why: "Desplazarse por el sistema de archivos.",
    change: "Sin cd ejecutarías todos los comandos en la misma carpeta.",
  },
  mkdir: {
    tech: "Crea uno o más directorios nuevos.",
    simple: "Crea una carpeta nueva vacía.",
    why: "Organizar archivos o preparar un espacio de trabajo.",
    change: "Si lo quitas, la carpeta no se creará y el siguiente paso puede fallar.",
  },
  touch: {
    tech: "Crea un archivo vacío o actualiza su fecha de modificación.",
    simple: "Crea un archivo en blanco listo para usarse.",
    why: "Generar un archivo rápido sin abrir un editor.",
    change: "No se creará el archivo nuevo.",
  },
  cat: {
    tech: "Concatena y muestra el contenido completo de un archivo.",
    simple: "Imprime todo lo que tiene escrito un archivo.",
    why: "Leer archivos cortos rápidamente.",
    change: "Si lo cambias por head, solo verás el inicio del archivo.",
  },
  head: {
    tech: "Muestra las primeras líneas de un archivo (10 por defecto).",
    simple: "Te deja asomarte solo al principio de un archivo sin llenarte la pantalla.",
    why: "Inspeccionar archivos largos de forma cómoda.",
    change: "Si lo quitas y usas cat, saldrá el archivo entero.",
  },
  grep: {
    tech: "Filtra líneas que coinciden con un patrón de texto.",
    simple: "Busca una palabra o frase dentro de archivos y te muestra dónde aparece.",
    why: "Encontrar texto sin leer archivo por archivo.",
    change: "Sin el patrón o sin grep, no filtrará los resultados.",
  },
  find: {
    tech: "Busca archivos y directorios por nombre, tipo o criterios.",
    simple: "Recorre carpetas buscando un archivo o carpeta por su nombre.",
    why: "Localizar elementos cuando no sabes en qué subcarpeta están.",
    change: "Si cambias el nombre buscado, encontrará otros archivos.",
  },
  echo: {
    tech: "Escribe texto en la salida estándar.",
    simple: "Imprime un mensaje o lo envía a un archivo si usas >.",
    why: "Escribir texto rápido desde la consola.",
    change: "Si cambias el texto, cambiará el contenido escrito.",
  },
  cp: {
    tech: "Copia archivos o directorios de un origen a un destino.",
    simple: "Hace un duplicado del archivo sin borrar el original.",
    why: "Respaldar o duplicar archivos antes de editarlos.",
    change: "Si lo cambias por mv, moverás el original en vez de copiarlo.",
  },
  mv: {
    tech: "Mueve o renombra archivos y directorios.",
    simple: "Cambia un archivo de lugar o le cambia el nombre.",
    why: "Reorganizar carpetas o renombrar elementos.",
    change: "A diferencia de cp, el archivo deja de estar en el origen.",
  },
  rm: {
    tech: "Elimina archivos o directorios permanentemente.",
    simple: "Borra archivos o carpetas (sin pasar por la papelera).",
    why: "Limpiar archivos temporales o innecesarios.",
    change: "Si quitas -r no borrará carpetas; ten cuidado fuera de /tmp.",
  },
  df: {
    tech: "Muestra el espacio libre y usado en los sistemas de archivos.",
    simple: "Revisa cuánto espacio disponible queda en tu disco.",
    why: "Comprobar si hay almacenamiento suficiente.",
    change: "Sin -h los números salen en bloques difíciles de leer.",
  },
  free: {
    tech: "Muestra la memoria RAM y swap disponible y en uso.",
    simple: "Enseña cuánta memoria RAM está ocupando tu computadora.",
    why: "Diagnosticar si el equipo está justo de memoria.",
    change: "Sin -h los valores aparecen en kibibytes.",
  },
  ps: {
    tech: "Informa sobre los procesos activos en el sistema.",
    simple: "Muestra qué programas están corriendo ahorita.",
    why: "Detectar procesos activos o que consumen mucha memoria.",
    change: "Sin opciones solo muestra procesos de la sesión actual.",
  },
  ss: {
    tech: "Muestra sockets y puertos de red activos.",
    simple: "Enseña qué puertos de comunicación tiene abiertos tu computadora.",
    why: "Verificar qué servicios locales están escuchando.",
    change: "Si cambias las opciones verás más o menos tipos de conexión.",
  },
  ip: {
    tech: "Muestra y configura interfaces y rutas de red.",
    simple: "Muestra la dirección IP de tu Wi-Fi o cable de red.",
    why: "Consultar tu IP local y estado de red.",
    change: "Sin argumentos válidos muestra ayuda.",
  },
  systemctl: {
    tech: "Controla e inspecciona servicios de systemd.",
    simple: "Revisa si un servicio en segundo plano está encendido o apagado.",
    why: "Diagnosticar servicios como russel-map-web.service.",
    change: "Sin --user consulta servicios del sistema y no de tu usuario.",
  },
  "./rsm": {
    tech: "Cliente de terminal local de Russel System Management.",
    simple: "Consulta el estado, tareas o alertas de System Map desde la consola.",
    why: "Automatizar consultas y revisiones de tu mapa.",
    change: "Cambia el subcomando (check, alerts, context) para otra consulta.",
  },
};

const TOKEN_META = {
  cmd: { label: "Comando principal", color: "#ff9d5c" },
  opt: { label: "Opción / bandera", color: "#79c0ff" },
  path: { label: "Ruta", color: "#7ee787" },
  arg: { label: "Argumento", color: "#d2a8ff" },
  var: { label: "Variable", color: "#ffa657" },
  op: { label: "Operador", color: "#ff7b72" },
  pipe: { label: "Tubería", color: "#56d4dd" },
  redir: { label: "Redirección", color: "#f2cc60" },
};

function parseCommandTokens(cmd) {
  const re = /&&|\|\||>>|2>|<<|[|;><]|"(?:\\.|[^"])*"|'(?:\\.|[^'])*'|\S+/g;
  const raw = cmd.match(re) || [];
  const out = [];
  let expectCmd = true;
  for (const text of raw) {
    let type = "arg";
    if (text === "|") {
      type = "pipe";
      expectCmd = true;
    } else if (text === "&&" || text === "||" || text === ";") {
      type = "op";
      expectCmd = true;
    } else if (/^(>>|2>|<<|>|<)$/.test(text)) {
      type = "redir";
    } else if (expectCmd) {
      type = "cmd";
      expectCmd = false;
    } else if (/^\$[A-Za-z_]\w*$/.test(text)) {
      type = "var";
    } else if (text.startsWith("-")) {
      type = "opt";
    } else if (/^([.~\/]|.*\/)/.test(text) || text === "..") {
      type = "path";
    }
    out.push({ text, type });
  }
  return out;
}

function explainToken(tok) {
  const { text, type } = tok;
  if (type === "cmd") {
    const k = CMD_KB[text];
    if (k) return k;
    return {
      tech: `Ejecuta el programa o comando '${text}'.`,
      simple: `Le pide a Linux que ejecute la acción '${text}'.`,
      why: "Es la acción principal de esta instrucción.",
      change: "Si lo cambias o eliminas, se ejecutará otro programa o fallará.",
    };
  }
  if (type === "opt") {
    const hints = {
      "-l": "formato detallado (permisos, dueño, tamaño y fecha)",
      "-a": "incluye archivos ocultos que empiezan con punto (.)",
      "-la": "lista detallada incluyendo archivos ocultos",
      "-lh": "lista detallada con tamaños legibles (KB/MB)",
      "-h": "tamaños legibles para humanos (KB, MB, GB)",
      "-p": "crea carpetas intermedias si faltan y no falla si ya existe",
      "-n": "indica número de líneas o numeración",
      "-rn": "busca de forma recursiva mostrando número de línea",
      "-rf": "borra carpetas completas de forma recursiva y sin preguntar",
      "--user": "consulta unidades de tu usuario actual",
      "--no-pager": "imprime todo directo sin pausar por páginas",
    };
    const detail = hints[text] || `modifica el comportamiento del comando con '${text}'`;
    return {
      tech: `Opción ${text}: ${detail}.`,
      simple: `Modificador ${text}: le dice al comando cómo mostrar o hacer el trabajo (${detail}).`,
      why: "Ajusta la salida o el alcance del comando.",
      change: "Si la quitas, el comando usará su comportamiento básico por defecto.",
    };
  }
  if (type === "path") {
    const meaning =
      text === ".."
        ? "la carpeta padre (un nivel arriba)"
        : text === "."
          ? "la carpeta actual donde estás"
          : text === "~" || text.startsWith("~/")
            ? "ruta dentro de tu carpeta personal ($HOME)"
            : text.startsWith("/tmp")
              ? "carpeta temporal de práctica segura (/tmp)"
              : `ubicación '${text}'`;
    return {
      tech: `Ruta del sistema de archivos que apunta a ${meaning}.`,
      simple: `Dirección hacia ${meaning}.`,
      why: "Indica sobre qué carpeta o archivo exacto actúa el comando.",
      change: "Si cambias la ruta, el comando actuará en otra carpeta o dará error si no existe.",
    };
  }
  if (type === "var") {
    return {
      tech: `Variable de entorno ${text} expandida por bash antes de ejecutar.`,
      simple: `Atajo dinámico (${text}) que la terminal reemplaza automáticamente por su valor real.`,
      why: "Evita escribir rutas largas o datos cambiantes a mano.",
      change: "Si la eliminas o escribes mal su nombre, quedará vacía.",
    };
  }
  if (type === "pipe") {
    return {
      tech: "Tubería (|): conecta la salida estándar del comando izquierdo con la entrada del derecho.",
      simple: "Toma el resultado del primer comando y se lo pasa directo al segundo para filtrarlo.",
      why: "Combinar herramientas simples en cadena.",
      change: "Sin la tubería verías toda la salida sin filtrar.",
    };
  }
  if (type === "op") {
    const desc =
      text === "&&"
        ? "ejecuta el siguiente comando solo si el anterior tuvo éxito"
        : text === "||"
          ? "ejecuta el siguiente comando solo si el anterior falló"
          : "ejecuta el siguiente comando sin importar si el anterior falló";
    return {
      tech: `Operador de control '${text}': ${desc}.`,
      simple: `Conector '${text}': ${desc}.`,
      why: "Encadenar pasos de forma segura en una sola línea.",
      change: "Si lo quitas, tendrías que ejecutar cada comando por separado.",
    };
  }
  if (type === "redir") {
    const desc =
      text === ">>"
        ? "agrega la salida al final del archivo sin borrar lo anterior"
        : text === ">"
          ? "guarda la salida en un archivo (sobrescribe si ya existe)"
          : "redirige entrada/salida";
    return {
      tech: `Redirección '${text}': ${desc}.`,
      simple: `Envía el resultado hacia un archivo en vez de mostrarlo solo en pantalla (${desc}).`,
      why: "Guardar texto o resultados en un archivo real.",
      change: "Sin redirección el texto solo aparecería en la consola.",
    };
  }
  return {
    tech: `Argumento '${text}' pasado al comando.`,
    simple: `Dato o nombre ('${text}') sobre el que trabaja el comando.`,
    why: "Especifica el objetivo o texto a usar.",
    change: "Si lo cambias, cambiará el archivo, carpeta o texto afectado.",
  };
}

function previewCommand(cmd) {
  const tokens = parseCommandTokens(cmd);
  if (!tokens.length) return null;
  const first = tokens[0].text;
  const hasRm = tokens.some((t) => t.type === "cmd" && t.text === "rm");
  const outsideTmp = tokens.some(
    (t) => t.type === "path" && !t.text.startsWith("/tmp") && t.text !== "." && t.text !== "..",
  );
  let level = "Solo lectura";
  let levelCls = "safe";
  if (hasRm && outsideTmp) {
    level = "Precaución";
    levelCls = "warn";
  } else if (tokens.some((t) => t.type === "cmd" && /^(mkdir|touch|cp|mv|rm|echo)$/.test(t.text)) || tokens.some((t) => t.type === "redir")) {
    level = "Modifica archivos";
    levelCls = "mid";
  }
  const kb = CMD_KB[first];
  const summary = kb ? kb.simple : `Ejecutará '${first}' con ${tokens.length - 1} elemento(s) adicionales.`;
  return { level, levelCls, summary, tokens };
}

function translateError(err, code) {
  if (code === 127) return "El comando no existe o está mal escrito.";
  if (/No existe el archivo o el directorio|No such file or directory/i.test(err))
    return "Ese archivo o carpeta no está en tu ubicación actual. Revisa con ls o prueba una sugerencia.";
  if (/Permiso denegado|Permission denied/i.test(err))
    return "No tienes permiso sobre ese archivo o carpeta.";
  if (/Es un directorio|Is a directory/i.test(err))
    return "Intentaste leer una carpeta como archivo; usa cd o ls para ver su interior.";
  return "El comando terminó con código " + code + ". Revisa los argumentos o la ruta.";
}

function summarizeExecution(cmd, prevCwd, res) {
  const moved = res.cwd && res.cwd !== prevCwd;
  const added = res.added || [];
  const removed = res.removed || [];
  const lines = [];
  if (res.code === 0) {
    lines.push("Operación completada correctamente (código 0).");
  } else {
    lines.push(translateError(res.err || "", res.code));
  }
  if (moved) lines.push(`Ubicación actualizada: ${shortCwd(prevCwd)} → ${shortCwd(res.cwd)}.`);
  else if (res.cwd) lines.push(`Ubicación actual: ${shortCwd(res.cwd)}.`);
  if (added.length) lines.push("Creados aquí: " + added.join(", "));
  if (removed.length) lines.push("Eliminados aquí: " + removed.join(", "));
  if (!added.length && !removed.length && !moved && res.code === 0) {
    lines.push("No se crearon ni eliminaron archivos en la carpeta actual.");
  }
  const next = [];
  if (moved) next.push("ls -la", "pwd");
  if (added.length) next.push("ls -la");
  if (res.code !== 0 && res.suggestions && res.suggestions.length) {
    next.push(...res.suggestions.slice(0, 3));
  }
  return { lines, next: [...new Set(next)].slice(0, 4), ok: res.code === 0 };
}

function quoteShell(name) {
  return /[\s"'$`\\]/.test(name) ? `'${name.replace(/'/g, "'\\''")}'` : name;
}

function buildContextualCommands(ctx) {
  if (!ctx) return [];
  const items = [];
  if (ctx.dirs && ctx.dirs.length) {
    items.push({ label: `Entrar a ${ctx.dirs[0]}`, cmd: `cd ${quoteShell(ctx.dirs[0])}` });
    if (ctx.dirs[1]) items.push({ label: `Entrar a ${ctx.dirs[1]}`, cmd: `cd ${quoteShell(ctx.dirs[1])}` });
  }
  if (ctx.prevCwd && ctx.prevCwd !== ctx.cwd) items.push({ label: "Dir. anterior", cmd: "cd -" });
  if (ctx.parent) items.push({ label: "Subir nivel", cmd: "cd .." });
  if (ctx.home && ctx.cwd !== ctx.home) items.push({ label: "Carpeta personal", cmd: "cd ~" });
  items.push({ label: "Ver ubicación", cmd: "pwd" });
  items.push({ label: "Listar archivos", cmd: "ls -la" });
  items.push({
    label: "Crear en práctica",
    cmd: "mkdir -p /tmp/practica-rsm && touch /tmp/practica-rsm/nota.txt",
  });
  if (ctx.files && ctx.files.length) {
    items.push({ label: `Leer ${ctx.files[0]}`, cmd: `head -n 10 ${quoteShell(ctx.files[0])}` });
  }
  items.push({ label: "Buscar aquí", cmd: 'find . -maxdepth 2 -name "*"' });
  return items;
}
