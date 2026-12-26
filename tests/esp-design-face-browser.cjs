"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium, launchOptions} = require("../scripts/browser-runtime.cjs").browserRuntime();

const pagePath = path.join(__dirname, "../artifacts/esp-design/index.html");
const candidatePath = path.join(__dirname, "../docs/esp-design/release-offline-20261224.json");

async function main() {
  const browser = await chromium.launch(launchOptions);
  try {
    const page = await browser.newPage({reducedMotion:"reduce"});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.goto(pathToFileURL(pagePath).href + "#motion-workbench");
    await page.locator("#motion-canvas").waitFor();
    const canvas = page.locator("#motion-canvas");
    assert.equal(await page.locator("#motion-quick button").count(), 6);
    const guide = JSON.parse(await page.locator("#guide-data").textContent());
    const current = guide.release_candidate, draft = guide.release_offline;
    const ui = id => page.locator("#motion-" + id);
    const release = id => page.locator("#release-" + id);
    const source = id => page.locator('[data-release-source="' + id + '"]');
    assert.equal(await ui("semantic").locator("option").count(), 29);
    assert.equal(await ui("pause").innerText(), "继续");
    assert.match(await ui("diff").innerText(), new RegExp("已对齐 " + current.build.run));
    // Exercise the actual deep link and animation clock, then step the player synchronously.
    await ui("quick").getByText("开心", {exact:true}).click();
    await page.waitForFunction(() => document.querySelector("#motion-canvas").dataset.phase === "2");
    assert.match(await ui("status").innerText(), /开心 · 动作主体/);
    const played = await page.evaluate(() => {
      const get = id => document.getElementById("motion-" + id);
      const {data} = JSON.parse(document.querySelector("#guide-data").textContent).motion_workbench;
      const image = () => get("canvas").toDataURL();
      const phase = () => +get("canvas").dataset.phase;
      const step = ms => { for (let t = 0; t < ms; t += 40) get("step").click(); };
      const select = name => {
        get("semantic").value = name;
        get("semantic").dispatchEvent(new Event("change"));
      };
      const quick = {};
      select("happy");
      step(160);
      const atCut = image();
      select("surprised");
      quick.continuous = atCut === image();
      step(120);
      quick.moved = atCut !== image();
      const atExit = image();
      get("cancel").click();
      quick.exit = phase();
      quick.exitName = get("status").textContent;
      quick.cancelContinuous = atExit === image();
      step(data.lifecycle.transitionMs);
      quick.idle = phase();
      const gazeChanges = () => {
        const c = get("canvas"), r = c.getBoundingClientRect(), before = image();
        c.dispatchEvent(new PointerEvent("pointermove", {clientX:r.left + 40,clientY:r.top + 160}));
        const changed = before !== image();
        c.dispatchEvent(new PointerEvent("pointerleave"));
        return changed && before === image();
      };
      quick.gazeIdle = gazeChanges();
      select("listening");
      step(data.lifecycle.transitionMs);
      quick.gazeListening = gazeChanges();
      const phases = [];
      for (const name of data.semanticOrder) {
        const id = data.aliases[name] || name;
        const clip = data.clips[id];
        select(name);
        const entry = phase();
        step(data.lifecycle.transitionMs);
        const body = phase();
        if (id === "idle") {
          phases.push([name,body]);
          continue;
        }
        const time = clip.keys.at(-1)[0];
        step(time);
        const last = phase();
        step(data.lifecycle.transitionMs);
        phases.push([name, entry, body, last, phase()]);
        get("cancel").click();
        step(data.lifecycle.transitionMs);
      }
      get("play-all").click();
      step(data.clips.idle.keys.at(-1)[0] + 2 * data.lifecycle.transitionMs + 200);
      quick.playlist = get("semantic").value;
      get("cancel").click();
      step(data.lifecycle.transitionMs);
      return {quick,phases};
    });
    assert.deepEqual(played.quick, {continuous:true,moved:true,exit:3,exitName:"惊讶 · 收尾 · 0 ms",
      cancelContinuous:true,idle:0,gazeIdle:true,gazeListening:true,playlist:guide.motion_workbench.data.semanticOrder[1]});
    const data = guide.motion_workbench.data;
    assert.equal(played.phases.length,data.semanticOrder.length);
    for (const [name,...sequence] of played.phases) {
      const id = data.aliases[name] || name;
      const loop = data.clips[id].loop || data.lifecycle.continuous.includes(name);
      assert.deepEqual(sequence, id === "idle" ? [0] : loop ? [1,2,2,2] : [1,2,3,0], name);
    }
    await ui("semantic").selectOption("sleepy");
    assert.match(await ui("source-summary").innerText(), /tried.*持续循环/);
    await ui("mirror").click();
    await ui("color").evaluate(el => { el.value = "#2486fa"; el.dispatchEvent(new Event("input")); });
    await ui("semantic").selectOption("tried");
    assert.match(await ui("source-summary").innerText(), /tried.*播完回待机/);
    assert.equal(await ui("color").inputValue(), "#2486fa");
    assert.equal(await ui("mirror").isChecked(), !data.clips.tried.mirror);
    const [download] = await Promise.all([page.waitForEvent("download"),ui("export").click()]);
    const exported = JSON.parse(fs.readFileSync(await download.path(),"utf8"));
    const expected = structuredClone(data);
    expected.clips.tried.mirror = !expected.clips.tried.mirror;
    expected.clips.tried.keys.forEach(([,pose]) => { pose.color = [36,134,250]; });
    assert.deepEqual(exported, expected);
    const {spawnSync} = require("node:child_process");
    const os = require("node:os");
    const scratch = fs.mkdtempSync(path.join(os.tmpdir(),"deskbot-motion-"));
    const header = path.join(scratch,"draft.h");
    try {
      const run = spawnSync(process.env.PYTHON || "python",["-B",path.join(__dirname,"../scripts/build-procedural-face.py"),
        "--input",await download.path(),"--output",header], {encoding:"utf-8"});
      assert.equal(run.status,0,run.stderr);
      assert.match(fs.readFileSync(header,"utf8"),/motion_tried/);
    } finally {
      if (fs.existsSync(header)) fs.unlinkSync(header);
      fs.rmdirSync(scratch);
    }
    await ui("reset").click();
    assert.match(await ui("diff").innerText(), /已对齐/);
    await source("offline").click();
    assert.match(await release("state").innerText(), /未装机/);
    assert.match(await ui("diff").innerText(), new RegExp(draft.build.run));
    assert.equal(await release("rollback-button").isVisible(),false);
    assert.equal(await release("gates").locator(".release-pill").count(),5);
    assert.equal(await release("chart-link").isHidden(),true);
    assert.doesNotMatch(await release("meta").innerText(), /SRAM|DMA|开机/);
    assert.match(await release("timeline").innerText(),/回环版用于电脑验证/);
    await source("installed").click();
    await release("rollback-button").click();
    assert.equal(await release("recovery-command").innerText(),current.recovery.command);
    await release("file").setInputFiles(candidatePath);
    await page.waitForFunction(() => document.querySelector("#release-origin").textContent.includes("本机文件"));
    assert.equal(await release("candidate-name").innerText(),draft.candidate_id);
    assert.equal(await release("recovery-command").textContent(),"");
    const load = async (record, pattern) => {
      await release("file").setInputFiles({name:"candidate.json",mimeType:"application/json",
        buffer:Buffer.from(JSON.stringify(record))});
      await page.waitForFunction(regex => new RegExp(regex).test(document.querySelector("#release-selection").textContent),
        pattern.source, {timeout:4000});
    };
    const recovery = structuredClone(draft);
    recovery.build.recipe = "diagnostic";
    recovery.status = "recovery-running";
    recovery.recovery = {result:"running",write_scope:"app-only",available:false,rollback_edition:"build-abcd1234"};
    await load(recovery,/恢复进行中/);
    recovery.status = "recovery-failed";
    recovery.recovery.result = "failed";
    await load(recovery,/恢复中断/);
    recovery.status = "restored";
    recovery.sources.recovery_journal_sha256 = "9".repeat(64);
    Object.assign(recovery.recovery, {result:"passed",boot_id:"boot-" + "8".repeat(32),app_sha256:"7".repeat(64),
      app_elf_sha256:"6".repeat(64),backup_sha256:"5".repeat(64),runtime_nvs_preserved:true,
      app_byte_equal:true,static_outside_app_equal:true});
    await load(recovery,/已恢复上一版/);
    assert.match(await release("meta").innerText(), /build-abcd1234.*boot-8888.*恢复前后一致/s);
    assert.equal(await release("recovery").isHidden(),true);
    await release("current-button").click();
    assert.doesNotMatch(await release("meta").innerText(), /SRAM|待机送屏/);
    recovery.recovery.runtime_nvs_preserved = false;
    await load(recovery,/请选择/);
    assert.match(await release("state").innerText(), /已恢复上一版/);
    await load(current,new RegExp("本机文件.*" + current.build.run));
    assert.equal(await release("chart-link").isHidden(),true);
    const wrong = structuredClone(current);
    wrong.recovery.command += " && bad";
    await load(wrong,/请选择/);
    for (const mutate of [
      r => r.target.flash_bytes /= 2,
      r => r.build.app_headroom_bytes++,
      r => delete r.sources.readback_sha256,
      r => r.performance.counts = {failed:1,passed:47},
      r => r.installation.plan_id = "",
    ]) {
      await source("offline").click();
      const edited = structuredClone(current);
      mutate(edited);
      await load(edited,/请选择/);
      assert.equal(await release("candidate-name").innerText(),draft.candidate_id);
    }
    await source("installed").click();
    await load({...draft,performance:current.performance},/请选择/);
    assert.equal(await release("candidate-name").innerText(),current.candidate_id);
    await page.locator('button[data-phase="build"]').click();
    assert.equal(await page.locator("#task-demo").isHidden(),true);
    await page.locator(".release-help summary").click();
    await page.locator('.release-help a[href="#task-report"]').click();
    assert.equal(await page.locator("#task-report-file").isVisible(),true);
    assert.equal(await page.locator('button[data-phase="modules"]').getAttribute("aria-pressed"),"true");
    await page.locator(".release-help summary").click();
    for (const width of [1366,768,390,320]) {
      await page.setViewportSize({width,height:860});
      for (const name of ["offline","installed"]) {
        await source(name).click();
        const overflow = await page.evaluate(() => [...document.querySelectorAll(
          "#motion-workbench .panel, #release-candidate .panel, .release-records")].filter(n => n.scrollWidth > n.clientWidth)
          .map(n => [n.className,n.scrollWidth,n.clientWidth]));
        assert.deepEqual(overflow,[],name + " width " + width + " " + JSON.stringify(overflow));
      }
    }
    assert.deepEqual(errors,[]);
    console.log("ESPDesign · 29 semantics, real frame continuity, gaze, alias edits, draft compilation, release records and recovery passed.");
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
