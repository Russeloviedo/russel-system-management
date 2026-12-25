// Ejecutar en una copia de prueba con RSM_DATA aislado, nunca en la cuenta web de producción.
import puppeteer from "puppeteer-core";
import net from "node:net";
import assert from "node:assert/strict";

const base = process.env.RSM_DATA;
assert(base.startsWith("/tmp/rsm-test-"));
const token = await new Promise((ok) =>
  net.connect(base + "/test2.sock").on("data", (x) => ok(x.toString())),
);
const b = await puppeteer.launch({
  executablePath: "/usr/bin/google-chrome",
  headless: true,
});
try {
  const p = await b.newPage();
  p.setDefaultTimeout(4000);
  const errors = [];
  p.on("pageerror", (e) => {
    console.log(e.message);
    errors.push(e);
  });
  p.on("response", (r) => {
    if (r.status() > 399) errors.push(r.url());
  });
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const category = async name => {
    const i = await p.evaluate(name=>groups.findIndex(g=>g[2].includes(name)),name);
    await p.hover('[data-group="'+i+'"]');
    await p.waitForFunction(i=>activeGroup===i,{},i);
  };
  const click = async (sel) => {
    if (sel.startsWith("#rail")) {
      await p.hover("#aiButton");
      await p.waitForFunction(()=>$("rail").offsetWidth === 64);
      await p.hover("#rail");
      await p.waitForFunction(()=>$("rail").offsetWidth === 254);
      await category(sel.match(/data-id="([^"]+)"/)?.[1] || "Registrar");
      sel = sel.replace("#rail","#sectionMenu");
    }
    await p.waitForSelector(sel);
    await p.click(sel);
    if (sel.startsWith("#sectionMenu")) {
      await p.hover("#aiButton");
      await p.waitForFunction(()=>$("rail").offsetWidth === 64);
    } else await wait(150);
  };
  const act = (a, id) =>
    '[data-do="' + a + '"]' + (id ? '[data-id="' + id + '"]' : "");
  const submit = () => click("#editor [type=submit]");
  await p.setViewport({ width: 1440, height: 810, deviceScaleFactor: 0.65 });
  await p.goto("http://127.0.0.1:19764/#" + token);
  const density = (level) => click("#density " + act("density", level));
  await p.waitForSelector("#density .on");
  await p.hover("#aiButton");
  assert.equal(await p.$("#chatPanel"), null);
  const x = await p.$eval("#center", el=>el.getBoundingClientRect().left);
  await p.waitForFunction(()=>$("rail").offsetWidth === 64);
  assert(await p.evaluate(()=>[...document.querySelectorAll("#rail svg, #rail b")].every(el=>el.getBoundingClientRect().right <= 64)));
  await p.hover("#rail");
  await p.waitForFunction(()=>$("rail").offsetWidth === 254);
  assert(await p.evaluate(()=>getComputedStyle($("rail")).boxShadow !== "none"));
  for (const section of ["Hardware", "Aplicaciones", "Vista general"]) {
    await category(section);
    await p.click("#sectionMenu " + act("go", section));
    await p.waitForFunction(name => cur.page === name, {}, section);
    await wait(260);
    assert(await p.evaluate(()=>$("leftMenu").classList.contains("expanded") && $("rail").offsetWidth === 254));
  }
  assert.equal(await p.$eval("#center", el=>el.getBoundingClientRect().left), x);
  await p.hover("#aiButton");
  await p.waitForFunction(()=>$("rail").offsetWidth === 64);
  assert.equal(await p.$("#chatPanel"), null);
  assert(await p.evaluate(()=>[...$("rail").querySelectorAll("b")].reduce((sum,b)=>sum+Number(b.textContent),0)===db.notices.length));
  await p.hover("#rail");
  await p.waitForFunction(()=>$("rail").offsetWidth === 254);
  await category("Vista general");
  await p.click("#sectionMenu "+act("favorite","Arquitectura"));
  await p.reload();
  await p.waitForSelector("#rail .on");
  await p.hover("#rail");
  await p.waitForFunction(()=>$("rail").offsetWidth === 254);
  await p.hover('[data-group="0"]');
  await p.waitForSelector("#sectionMenu "+act("go","Arquitectura"));
  await p.click("#sectionMenu "+act("favorite","Arquitectura"));
  assert.equal(await p.$("#sectionMenu "+act("go","Arquitectura")),null);
  await p.hover("#aiButton");
  await p.waitForFunction(()=>$("rail").offsetWidth === 64);
  const centerBefore = await p.$eval("#center", e=>e.textContent);
  await p.evaluate(() => {
    window.realApi = api;
    api = async (op, payload) => {
      if (op === "aiModels") return ["demo"];
      if (op === "aiChat") return "<b>demo</b>";
      return realApi(op, payload);
    };
  });
  await click("#aiButton");
  assert.equal(await p.$eval("#center", e=>e.textContent), centerBefore);
  assert(await p.evaluate(()=>$("chatSide").getBoundingClientRect().left >= $("center").getBoundingClientRect().right));
  await p.type("#question","demo");
  await click("#sendChat");
  assert.equal(await p.$eval("#chatLog .assistant div", e=>e.textContent), "<b>demo</b>");
  await p.select("#provider","claude");
  assert.equal(await p.$("#chatLog article"),null);
  await click("#rail " + act("go","Vista general"));
  await click("#closeChat");
  await p.evaluate(()=>{api=realApi});
  await density("brief");
  await p.waitForSelector(".quickAreas");
  await p.reload();
  await p.waitForSelector(".brief.rightOff .quickAreas");
  await p.setViewport({ width: 390, height: 800 });
  assert(await p.evaluate(() => document.body.scrollWidth <= innerWidth));
  await p.setViewport({ width: 1440, height: 810, deviceScaleFactor: 0.65 });
  for (const section of await p.evaluate(() => Object.keys(sections))) {
    await click("#rail " + act("go", section));
    assert(await p.evaluate(() => brief() && $("center").innerText.length > 0));
  }
  await click("#rail " + act("go", "Vista general"));
  await click("#modes " + act("rel"));
  await p.waitForSelector(".node");
  await density("full");
  assert.equal(await p.evaluate(() => currentMode()), "rel");
  await density("brief");
  await click("#modes " + act("files"));
  await p.waitForSelector("main table");
  assert.equal(await p.$$eval("main th", els => els.length), 2);
  await p.type("#within", "Russel System Map");
  await p.keyboard.press("Tab");
  await click("main tr" + act("select", "map"));
  await density("full");
  assert.equal(await p.$eval("#within", el => el.value), "Russel System Map");
  assert.equal(await p.evaluate(() => cur.id), "map");
  await density("brief");
  await p.waitForSelector("main tr.sel" + act("select", "map"));
  await click("#rail " + act("go", "Proyectos"));
  await click("main " + act("project", "map"));
  await p.waitForSelector(".quickProject");
  await click("main " + act("density","full"));
  await p.waitForSelector("main .tabs");
  assert.equal(await p.evaluate(() => cur.root), "map");
  await click("#rail " + act("go", "Vista general"));
  console.log("OK V3 · persistencia, niveles, tres vistas y proyecto");
  await p.waitForSelector(".node");
  assert.deepEqual(errors, []);

  await click("main " + act("bucket", "En desarrollo"));
  await click("main tr" + act("select", "desktop"));
  await click("#inspector " + act("task", "desktop"));
  await p.type("[name=title]", "Paso de prueba");
  await p.type("[name=instructions]", "Repetir el procedimiento");
  await submit();
  const taskId = await p.evaluate(
    () => db.tasks.find((t) => t.title === "Paso de prueba").id,
  );
  const toggle = "#inspector " + act("toggleStep", taskId);
  await click(toggle);
  await p.waitForSelector(toggle + "[aria-checked=true]");
  assert(
    await p.evaluate(async () =>
      (await api("projectGuide", { node: "desktop" })).includes(
        "Repetir el procedimiento",
      ),
    ),
  );
  await p.reload();
  await p.waitForSelector(".node");
  assert.deepEqual(errors, []);

  await click("main " + act("bucket", "En desarrollo"));
  await click("main tr" + act("select", "desktop"));
  await p.waitForSelector(toggle + "[aria-checked=true]");
  await p.screenshot({ path: base + "/uiPlan.png" });
  await click(toggle);
  await p.waitForSelector(toggle + "[aria-checked=false]");
  await click("#rail " + act("go", "Vista general"));
  const before = await p.evaluate(() => db.notices.length);
  await click("#rail " + act("go", "Aplicaciones"));
  await click("main " + act("notices"));
  await click("main [data-do=ack]:not([data-id=''])");
  assert.equal(await p.evaluate(() => db.notices.length), before - 1);
  await click("main " + act("ack"));
  await p.reload();
  await p.waitForSelector(".node");
  assert.equal(
    await p.evaluate(() => pendingNotices("Aplicaciones").length),
    0,
  );
  assert(await p.evaluate(() => pendingNotices("Hardware").length));
  for (const [i, name] of Object.keys(
    await p.evaluate(() => sections),
  ).entries()) {
    await click("#rail " + act("go", name));
    if (name === "Proyectos") await click(act("project", "desktop"));
    await p.screenshot({ path: base + "/ui" + i + ".png" });
  }
  for (const section of await p.evaluate(() => mapPages)) {
    await click("#rail " + act("go", section));
    for (const mode of await p.evaluate(() => modesFor(cur.page))) {
      await click("#modes " + act(mode));
      assert.equal(await p.evaluate(() => cur.page), section);
      assert.equal(await p.$eval("#modes .on", (x) => x.dataset.do), mode);
      assert.equal(await p.$eval("#rail .on", (x) => groups[x.dataset.group][2].find(k=>k===cur.page)), section);
    }
  }
  await click("#rail " + act("go", "Vista general"));
  await click("#modes [data-do=rel]");
  assert(await p.$('[data-n="Hardware"]'));
  assert.equal(await p.$('[data-n="desktop"]'), null);
  await p.screenshot({ path: base + "/ui14.png" });
  for (const theme of ["Oscuro", "Claro", "Automático"]) {
    await p.evaluate(async (theme) => {
      db.config.theme = theme;
      appearance();
    }, theme);
    if (theme === "Oscuro") await p.screenshot({ path: base + "/ui15.png" });
  }
  await click("#rail " + act("go", "Vista general"));
  await click('[data-n="Hardware"]');
  await click('[data-n="cpu"]');
  assert.match(await p.$eval("#inspector", (e) => e.innerText), /Ryzen/);
  await click(".zoom [data-do=plus]");
  await click(".zoom " + act("fit"));
  await click(act("back"));
  await click(act("forward"));
  await click("#modes [data-do=rel]");
  await click("#modes [data-do=files]");
  assert.equal(await p.evaluate(() => cur.page), "Hardware");
  await click("#rail " + act("go", "Archivos"));
  await click("[data-path] summary");
  await click("#rail " + act("new"));
  const title = "Registro UI " + Date.now();
  await p.type("[name=name]", title);
  await p.type("[name=why]", "Motivo de revisión");
  await p.select("[name=kind]", "Proyecto");
  await p.select("[name=life]", "En pruebas");
  await submit();
  const id = await p.evaluate(() => cur.id);
  assert(id);
  await click("#rail " + act("go", "Proyectos"));
  await click(act("project", id));
  await click("#inspector " + act("task"));
  await p.type("[name=title]", "Prueba de tarea");
  await p.select("[name=state]", "Completada");
  await submit();
  await p.waitForFunction(() => detail.component.percent === 100);
  await click("#inspector " + act("edit"));
  await p.type("[name=notes]", "Revisión");
  await submit();
  await click("#inspector " + act("detailTab", "Seguimiento"));
  assert.match(
    await p.$eval("#inspector", (e) => e.innerText),
    /Motivo de revisión/,
  );
  await click("#inspector " + act("detailTab", "Conexiones"));
  await click("#inspector " + act("impact"));
  await click("#dlg [data-do=close]");
  await click("#theme");
  await click("#theme");
  const theme = await p.evaluate(() => db.config.theme);
  await p.reload();
  await p.waitForSelector(".node");
  assert.equal(await p.evaluate(() => db.config.theme), theme);
  await click("#theme");
  await p.type("#query", "Gemma");
  await wait(500);
  await click("tr[data-do=select]");
  await click("#rail " + act("go", "Servicios"));
  await click("#modes " + act("files"));
  await p.select("[data-filter=status]", "En ejecución");
  assert((await p.$$eval("tbody tr", (x) => x.length)) > 0);
  await click("#rail " + act("go", "Mantenimiento"));
  await click("main " + act("bucket", "Por documentar"));
  await click("input[data-batch]");
  await click(act("batch"));
  await p.type("[name=why]", "Prueba en copia");
  await submit();
  await click("header > [data-do=settings]");
  await submit();
  await p.setViewport({ width: 390, height: 800 });
  await click("#rail " + act("go", "Vista general"));
  console.log("ancho móvil", await p.evaluate(() => document.body.scrollWidth));
  assert.deepEqual(errors, []);
  console.log(
    "OK · navegación, proyectos, explorador, búsqueda, filtros, motivos, lote, seguimiento, tema y formularios",
  );
} finally {
  await b.close();
}
