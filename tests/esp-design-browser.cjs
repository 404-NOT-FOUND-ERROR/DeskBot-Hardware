"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium, launchOptions } = require("../scripts/browser-runtime.cjs").browserRuntime();

const pagePath = path.join(__dirname, "../artifacts/esp-design/index.html");
const manifestPath = process.env.DESKBOT_TASK_MANIFEST;
const fixtureId = "task-demo_123";
const fixtureRun = "tmp/agent-development/task-runs/" + fixtureId;
const fixture = {
  schema: "deskbot.agent_task/v1",
  run_id: fixtureId,
  module_id: "device-memo",
  device: {
    port: "COM4", device_id: "device-" + "a".repeat(32),
    candidate_app_elf_sha256: "b".repeat(64), observed_boot_id: "boot-" + "c".repeat(32),
    live_run: "tmp/e3c-live-20261220-wifi-demo-live",
    plan_run: "tmp/e3c-live-20261220-wifi-demo-plan",
    manual_acceptance: {screen:"pending",three_round_voice:"pending"},
  },
  stages: [
    { id: "module-check", state: "passed", attempts: [
      { log: fixtureRun + "/module-check-sample/checks.log" },
    ] },
    { id: "browser-check", state: "passed", attempts: [
      { log: fixtureRun + "/browser-check-sample/checks.log",
        report: fixtureRun + "/browser-check-sample/browser-results.json" },
    ] },
    { id: "doctor", state: "passed", attempts: [
      { log: fixtureRun + "/doctor-sample/checks.log", build_run: "doctor-ab123456",
        build_report: "tmp/agent-development/build-runs/doctor-ab123456/report.json" },
    ] },
    { id: "build", state: "passed", attempts: [
      { log: fixtureRun + "/build-sample/checks.log", build_run: "build-ab123456",
        build_report: "tmp/agent-development/build-runs/build-ab123456/report.json" },
    ] },
    { id: "artifact-check", state: "passed", attempts: [
      { log: fixtureRun + "/artifact-check-sample/checks.log",
        report: fixtureRun + "/artifact-check-sample/artifacts.json" },
    ] },
    ...["device-plan", "device-preflight", "device-install", "device-reconnect", "device-regression"].map(id => ({
      id, state: "pending", attempts: [],
    })),
  ],
};

async function checkCreator(page, plan, manifest, local, host) {
  const ui = id => page.locator("#creator-" + id);
  const frame = page.frameLocator("#creator-trial iframe");
  const canvas = id => frame.locator('#scene[data-page="' + plan.features[id].page + '"]');
  const jsonFile = data => ({name:"input.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(data))});
  const upload = async (data, pattern) => {
    await ui("report").setInputFiles(typeof data === "string" ? data : jsonFile(data));
    await page.waitForFunction(source => new RegExp(source).test(document.querySelector("#creator-result").textContent),
      pattern.source, {timeout:3500});
  };
  const tap = async (key, action) => {
    const screen = canvas(key);
    await screen.waitFor({timeout:4500});
    await screen.scrollIntoViewIfNeeded();
    const box = await screen.boundingBox();
    const [x,y,w,h] = plan.features[key].objects[action].rect;
    await screen.click({position:{x:(x+w/2)*box.width/360, y:(y+h/2)*box.height/360}});
  };
  await page.locator('[data-plan="07"]').click();
  await page.locator('#plan-example').click();
  assert.equal(new URL(page.url()).hash, "#creator-workbench");
  await ui("before").click();
  await tap("knock","strike");
  assert.equal(await frame.locator("#count").textContent(), "1");
  await ui("after").click();
  await tap("sip-counter","add");
  await tap("sip-counter","add");
  await tap("sip-counter","undo");
  assert.equal(await frame.locator("#cup-count").textContent(), "1");
  assert.equal(await frame.locator("#count").textContent(), "0");
  await ui("reset").click();
  await canvas("sip-counter").waitFor();
  assert.equal(await frame.locator("#cup-count").textContent(), "0");
  assert.match(await ui("diff").innerText(), /记杯数/);
  const sample = plan.creator_example.report;
  const current = {...sample, revision:plan.features["sip-counter"].revision, tests:plan.features["sip-counter"].checks};
  if (sample.revision === current.revision) assert.match(await ui("result").innerText(), /8 项测试/);
  await upload(process.env.DESKBOT_FEATURE_REPORT || current, /电脑专项通过.*个测试入口/);
  await upload({...current, feature:"timer"}, /其他功能/);
  await upload({...current, revision:"old"}, /版本或专项/);
  await upload({...current, result:"failed", exit_code:1}, /电脑专项失败/);
  await upload({...current, result:"passed", exit_code:1}, /请选择功能专项/);
  await upload({...host, module_id:"display-menu", recipe:{id:"daily",name:"日常"}}, /构建配置/);
  await upload(manifest.module_id === "display-menu" ? host : manifest, /这轮任务属于/);
  assert.ok(await ui("verify").isHidden());
  await ui("use").click();
  assert.ok(await ui("after").isHidden());
  const request = '跑一圈记一次，显示 "第 $1 圈"。\n<script>测试</script>';
  await ui("request").fill(request);
  assert.ok(await ui("save").isDisabled());
  await ui("copy").click();
  assert.match(await page.evaluate(() => window.copiedText), /补全空白/);
  await ui("name").fill("记圈");
  await ui("check").fill("两次点按再撤回，剩 1 圈。");
  for (const key of ["memo","touch","../x","com1","1","foo;test"]) {
    await ui("id").fill(key);
    assert.ok(await ui("save").isDisabled());
    assert.ok(await ui("copy").isDisabled());
  }
  await ui("id").fill("lap-counter");
  await ui("pick").locator("summary").click();
  const toggle = key => ui("capabilities").locator('[data-ability="' + key + '"]').click();
  await toggle("cup-count");
  await toggle("screen");
  assert.ok(await ui("save").isDisabled());
  await toggle("screen");
  await toggle("voice");
  assert.match(await ui("diff").locator('[data-delta="add"]').innerText(), /小智交流/);
  assert.match(await ui("diff").locator('[data-delta="remove"]').innerText(), /记杯数/);
  assert.equal(await ui("diff").locator("script").count(), 0);
  await ui("copy").click();
  const text = await page.evaluate(() => window.copiedText);
  const idea = JSON.parse(text.slice(text.indexOf("\n\n{") + 2));
  assert.equal(idea.request, request);
  assert.deepEqual(idea.capabilities, ["screen","voice"]);
  assert.equal(idea.base, "sip-counter");
  assert.equal(text.split("\n")[1], "python scripts/dev-feature.py --from-idea lap-counter.idea.json");
  const downloading = page.waitForEvent("download");
  await ui("save").click();
  const file = await downloading;
  assert.equal(file.suggestedFilename(), "lap-counter.idea.json");
  assert.deepEqual(JSON.parse(fs.readFileSync(await file.path(),"utf8")), idea);
  // Exercise the actual CLI parser with the browser file and a temporary draft directory.
  const created = require("node:child_process").execFileSync(process.env.DESKBOT_TEST_PYTHON || "python", [
    "-B", "-X", "utf8", "-c", [
      "import json, runpy, sys, tempfile",
      "from pathlib import Path",
      "from scripts import dev_features",
      "with tempfile.TemporaryDirectory() as folder:",
      "    dev_features.WORK = Path(folder)",
      "    sys.argv = ['scripts/dev-feature.py', '--from-idea', sys.argv[1]]",
      "    try: runpy.run_path(sys.argv[0], run_name='__main__')",
      "    except SystemExit as result: assert result.code == 0",
      "    draft = Path(folder) / 'feature-drafts/lap-counter'",
      "    assert json.loads((draft / 'reference.json').read_bytes())['id'] == 'sip-counter'",
      "    assert 'runtime' not in json.loads((draft / 'template.json').read_bytes())",
      "    print(json.dumps(json.loads((draft / 'idea.json').read_bytes())))",
    ].join("\n"), await file.path(),
  ], {cwd:path.resolve(__dirname, ".."), encoding:"utf8"});
  assert.deepEqual(JSON.parse(created.trim().split("\n").at(-1)), idea);
  await ui("base").selectOption("timer");
  assert.equal(await ui("capabilities").locator('[data-ability="voice"]').getAttribute("aria-pressed"), "true");
  await page.reload();
  await ui("file").setInputFiles(await file.path());
  await page.waitForFunction(() => document.querySelector("#creator-id").value === "lap-counter");
  assert.equal(await ui("request").inputValue(), request);
  assert.equal(await ui("check").inputValue(), idea.check);
  assert.equal(await ui("capabilities").locator('[data-ability="voice"]').getAttribute("aria-pressed"), "true");
  await ui("file").setInputFiles(jsonFile({...idea, capabilities:["unknown"]}));
  await page.waitForFunction(() => document.querySelector("#creator-open-status").textContent.includes("能力地图"));
  assert.equal(await ui("request").inputValue(), request);
  await ui("file").setInputFiles(jsonFile({...idea, id:"sip-counter", base:"knock"}));
  await ui("after").waitFor();
  assert.ok((await ui("diff").textContent()).includes(request));
  assert.match(await ui("diff").textContent(), /原定能力/);
  await ui("new").click();
  await ui("base").selectOption("memo");
  await canvas("memo").waitFor();
  await upload(host, /模块记录/);
  await ui("task").click();
  assert.match(await page.locator("#task-report-status").innerText(), new RegExp(host.run_id));
  await upload(local, /项待核对/);
  await ui("verify").click();
  assert.match(await page.locator("#verify-status").innerText(), /本机记录/);
  const bad = structuredClone(local);
  bad.device.verification.identity.boot_id = "boot-" + "0".repeat(32);
  await upload(bad, /检查点信息/);
  assert.ok(await ui("verify").isHidden());
  for (const key of Object.keys(plan.features)) {
    await ui("base").selectOption(key);
    await canvas(key).waitFor({timeout:4500});
    assert.equal(await ui("command").textContent(), plan.features[key].commands.check);
    assert.ok(await ui("task").isHidden());
  }
  await ui("base").selectOption("memo");
  await ui("pick").evaluate(el => {el.open = true;});
  for (const width of [1366,768,390,320]) {
    await page.setViewportSize({width,height:900});
    await canvas("memo").waitFor();
    assert.ok(await frame.locator("body").evaluate(el => el.scrollWidth <= innerWidth && el.offsetHeight <= innerHeight),
      "creator preview clipped at " + width);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth === document.documentElement.clientWidth),
      "creator overflow at " + width);
  }
}

async function checkFeatureShare(page, plan) {
  const ui = id => page.locator("#share-" + id);
  const frame = page.frameLocator("#share-trial iframe");
  const canvas = key => frame.locator('#scene[data-page="' + plan.features[key].page + '"]');
  const open = async (data, pattern) => {
    const file = typeof data === "string" ? data : {
      name:"received.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(data)),
    };
    await ui("file").setInputFiles(file);
    await page.waitForFunction(source => !document.querySelector("#share-file").files.length &&
      new RegExp(source).test(document.querySelector("#share-result").textContent), pattern.source, {timeout:4000});
  };
  await page.setViewportSize({width:1366,height:930});
  await page.locator('[data-plan="08"]').click();
  await page.locator("#plan-example").click();
  assert.equal(new URL(page.url()).hash, "#feature-share/sip-counter");
  const sip = canvas("sip-counter");
  await sip.waitFor({timeout:5000});
  const [x,y,w,h] = plan.features["sip-counter"].objects.add.rect;
  const box = await sip.boundingBox();
  await sip.click({position:{x:(x+w/2)*box.width/360, y:(y+h/2)*box.height/360}});
  assert.equal(await frame.locator("#cup-count").textContent(), "1");
  const pending = page.waitForEvent("download");
  await ui("save").click();
  const download = await pending;
  assert.equal(download.suggestedFilename(), "sip-counter.share.json");
  const filePath = await download.path();
  const share = JSON.parse(fs.readFileSync(filePath, "utf8"));
  assert.deepEqual(share, plan.share.manifests["sip-counter"]);
  assert.equal(share.schema, "deskbot.feature_share/v2");
  assert.match(await ui("facts").innerText(), /DFM1 · 29 种/);
  assert.match(await ui("shape-name").innerText(), /480 × 480 → 360 × 360/);
  assert.equal(await ui("shape-usage").evaluate(el => el.value), share.shape.package_bytes);
  assert.equal(await ui("shape-usage").evaluate(el => el.max), share.assets.bytes);
  assert.match(await ui("scope").innerText(), /全实时表情/);
  const cli = (...args) => JSON.parse(require("node:child_process").execFileSync(
    process.env.DESKBOT_TEST_PYTHON || "python", ["-B", "scripts/dev-feature.py", ...args, "--json"],
    {cwd:path.resolve(__dirname, ".."), encoding:"utf8"}));
  assert.equal(cli("--validate-share", filePath, "--recipe", "offline-ci").compatible, true);
  // A second guide uses its own preview state and the recipient's selected recipe.
  const receiverContext = await page.context().browser().newContext({reducedMotion:"reduce"});
  try {
    const receiver = await receiverContext.newPage();
    await receiver.goto(pathToFileURL(pagePath).href + "#feature-share/memo");
    const receivingFrame = receiver.frameLocator("#share-trial iframe");
    await receiver.locator("#feature-share").scrollIntoViewIfNeeded();
    await receivingFrame.locator('#scene[data-page="MEMO"]').waitFor({timeout:5000});
    await receiver.locator("#share-file").setInputFiles(filePath);
    await receivingFrame.locator('#scene[data-page="SIP"]').waitFor({timeout:5000});
    assert.equal(await receivingFrame.locator("#cup-count").textContent(), "0");
    assert.equal(await frame.locator("#cup-count").textContent(), "1");
    assert.equal(await receiver.locator("#share-recipe").inputValue(), "daily");
    assert.equal(await receiver.locator("#share-result").getAttribute("data-state"), "unavailable");
    assert.ok(await receiver.locator("#share-with-shape").isDisabled());
    assert.match(await receiver.locator("#share-facts").innerText(), /airboat-face-v1/);
    const faceReady = receiverContext.waitForEvent("page", {timeout:6000});
    await receiver.locator("#share-shape-preview").click();
    const face = await faceReady;
    await face.waitForFunction(() => window.facePlayer?.names.length > 0, null, {timeout:5000});
    const playback = await face.evaluate(async () => {
      const hash = await crypto.subtle.digest("SHA-256", window.facePlayer.bytes);
      return {count:window.facePlayer.names.length, side:document.querySelector("#face").width,
        digest:Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2,"0")).join("")};
    });
    assert.deepEqual(playback, {count:share.shape.semantics, side:share.shape.canvas.width,
      digest:share.shape.binary_sha256});
    await face.locator('[data-expression="happy"]').click();
    await face.locator('[data-expression="sad"]').click();
    await face.locator("#cancel").click();
    await face.close();
    assert.equal(await receivingFrame.locator("#cup-count").textContent(), "0");
  } finally {
    await receiverContext.close();
  }
  await ui("recipe").selectOption("daily");
  await open(filePath, /还没收录/);
  await sip.waitFor({timeout:4500});
  assert.equal(await frame.locator("#cup-count").textContent(), "0");
  assert.equal(await ui("recipe").inputValue(), "daily");
  assert.ok(await ui("feature").isDisabled());
  await ui("recipe").selectOption("offline-ci");
  assert.match(await ui("result").innerText(), /回环构建已收录/);
  assert.match(await ui("command").innerText(), /--recipe offline-ci/);
  assert.equal(await ui("caps").locator('a[href="#capabilities/cup-count"]').count(), 1);
  const badRecipes = structuredClone(share.recipes);
  badRecipes["offline-ci"].features.sample_pages = 1;
  await open({...share, revision:"a".repeat(64), capabilities:["screen","voice","new-sensor"]}, /功能版本、能力依赖/);
  const details = await ui("empty").innerText();
  assert.ok(details.includes("收到的版本 aaaaaaaaaa") && details.includes("本机版本 " + share.revision.slice(0,10)));
  assert.match(details, /收到的作品多用到.*小智交流.*new-sensor（本机未登记）/);
  assert.match(details, /本机作品多用到.*记杯数/);
  await open({...share, shape:{...share.shape, package_bytes:9000000, binary_sha256:"a".repeat(64)}}, /配套形态/);
  assert.match(await ui("empty").innerText(), /形态差异.*动作内容.*资源包大小/);
  assert.equal(await ui("trial").locator("iframe").count(), 0);
  assert.ok(await ui("shape-preview").isHidden());
  const {shape, ...withoutShape} = share;
  for (const [data, problem] of [
    [withoutShape, /清单字段/],
    [{...share, schema:plan.share.feature_schema}, /清单字段/],
    [{...share, shape:null}, /配套形态/],
    [{...share, shape:{...shape, commands:["foreign"]}}, /配套形态/],
    [{...share, revision:"old", capabilities:[]}, /功能版本、能力依赖/],
    [{...share, assets:{...share.assets, bytes:1}}, /资源分区/],
    [{...share, recipes:badRecipes}, /构建配置/],
    [{...share, feature:"constructor"}, /尚未登记/],
    [{...share, commands:{preview:"foreign"}}, /清单字段/],
    [plan.creator_example.report, /请选择/],
  ]) {
    await open(data, problem);
    assert.equal(await ui("trial").locator("iframe").count(), 0);
    assert.ok(await ui("save").isDisabled());
    assert.equal(await ui("command").textContent(), "");
  }
  await open(cli("memo", "share"), /已收录/);
  await canvas("memo").waitFor();
  assert.equal(await ui("feature").inputValue(), "memo");
  await ui("local").click();
  await ui("feature").selectOption("sip-counter");
  await ui("with-shape").uncheck();
  assert.ok(await ui("shape-info").isHidden());
  assert.doesNotMatch(await ui("facts").innerText(), /DFM1/);
  const toolReady = page.waitForEvent("download");
  await ui("save").click();
  const toolFile = await (await toolReady).path();
  assert.deepEqual(JSON.parse(fs.readFileSync(toolFile, "utf8")), cli("sip-counter", "share", "--feature-only"));
  assert.equal(cli("--validate-share", toolFile, "--recipe", "offline-ci").compatible, true);
  await ui("with-shape").check();
  await open(toolFile, /回环构建已收录/);
  await sip.waitFor({timeout:4500});
  assert.ok(await ui("with-shape").isDisabled());
  assert.ok(await ui("shape-info").isHidden());
  assert.match(await ui("scope").innerText(), /只分享功能/);
  await ui("local").click();
  assert.ok(await ui("with-shape").isChecked());
  for (const key of Object.keys(plan.features)) {
    await ui("feature").selectOption(key);
    await canvas(key).waitFor({timeout:4500});
    assert.equal(await ui("source").getAttribute("href"), "#feature-templates/" + key);
    assert.deepEqual(JSON.parse(await ui("json").textContent()), plan.share.manifests[key]);
  }
  await ui("feature").selectOption("memo");
  await ui("details").evaluate(el => {el.open = true;});
  for (const width of [1366,768,390,320]) {
    await page.setViewportSize({width,height:900});
    await canvas("memo").waitFor();
    assert.ok(await frame.locator("body").evaluate(el => el.scrollWidth <= innerWidth && el.offsetHeight <= innerHeight),
      "share preview clipped at " + width);
    assert.ok(await page.locator("#feature-share .panel").evaluate(el => el.scrollWidth <= el.clientWidth),
      "share panel overflow at " + width);
  }
}

async function checkImpact(page, guide) {
  const ui = id => page.locator("#impact-" + id);
  const example = key => page.locator('[data-impact="' + key + '"]');
  const paths = Object.keys(guide.impact.files);
  const policy = paths.find(p => p.endsWith("/interaction_policy.h"));
  await page.goto(pathToFileURL(pagePath).href + "#impact");
  assert.equal(await ui("select").locator("option").count(),
    paths.length + guide.capability_plan.capabilities.length);
  assert.match(await ui("source").innerText(), /touch_sensor\.cc/);
  await ui("select").selectOption("file/scripts/dev_impact.py");
  assert.match(await ui("scenes").innerText(), /模块索引与任务计划.*ESPDesign 离线指南/s);
  assert.match(await ui("commands").innerText(), /node tests\/esp-design-browser.cjs/);
  await example("head_touch").click();
  assert.equal(await ui("refs").isVisible(), false);
  assert.match(await ui("scenes").innerText(), /摸一下.*三连触/s);
  assert.equal(await ui("templates").locator("details").count(), 2);
  await example("interaction_policy").click();
  assert.equal(new URL(page.url()).hash, "#impact/file/" + policy);
  await page.reload();
  assert.equal(await example("interaction_policy").getAttribute("aria-pressed"), "true");
  assert.match(await ui("track").innerText(), /计时与提醒.*摸头与手势/s);
  assert.match(await ui("edges").innerText(), /alarm_end\.cc 第 \d+ 行 → interaction_ticket\.h/);
  assert.equal(await ui("edges").locator("p").count(), guide.impact.files[policy].references.length);
  assert.equal(await ui("source").locator("a").getAttribute("href"), guide.root + policy);
  assert.equal(await ui("templates").locator("details").count(), 4);
  await ui("copy").click();
  const brief = await page.evaluate(() => window.copiedText);
  assert.match(brief, /--file "interaction_policy.h" --json/);
  for (const cmd of guide.impact.files[policy].commands) assert.ok(brief.includes(cmd));
  assert.match(brief, /trace --scenario touch-chat/);
  assert.match(brief, /功能样板 · 只响一次的闹钟/);
  assert.match(brief, /组合建议 · 安静陪我专注/);
  await ui("templates").getByText("只响一次的闹钟", {exact:false}).first().click();
  await ui("templates").locator('a[href="#feature-templates/alarm"]').click();
  await page.locator('[data-feature="alarm"][aria-pressed=true]').waitFor();
  await page.goBack();
  await example("interaction_policy").waitFor();
  await ui("select").selectOption("capability/touch");
  assert.match(await ui("commands").innerText(), /--capability touch --json/);
  await ui("track").locator('a[href$="/touch_sensor.cc"]').click();
  await example("head_touch").and(page.locator('[aria-pressed="true"]')).waitFor();
  await ui("track").locator('a[href="#capabilities/touch"]').click();
  await page.locator('#cap-impact[href="#impact/capability/touch"]').click();
  await page.waitForFunction(() => document.querySelector("#impact-select").value === "capability/touch");
  await ui("track").locator('a[href="#module-detail"]').first().click();
  await page.locator("#module-registry summary").click();
  const moduleLink = page.locator('#module-index a[href="#impact/file/' + policy + '"]').first();
  await moduleLink.click();
  await page.waitForFunction(p => document.querySelector("#impact-select").value === "file/" + p, policy);
  await ui("select").selectOption("file/tests/cpp/memo_stubs/nvs.h");
  assert.equal(await ui("empty").isVisible(), true);
  assert.equal(await ui("templates").locator("details").count(), 0);
  assert.match(await ui("track").innerText(), /检查与预览/);
  await example("storage").click();
  assert.match(await ui("scenes").innerText(), /备忘录已满/);
  await example("clock_state").click();
  assert.match(await ui("templates").innerText(), /专注一小会儿.*只响一次的闹钟/s);
  for (const width of [1366, 768, 390, 320]) {
    await page.setViewportSize({width, height:900});
    await example("interaction_policy").click();
    await ui("roles").locator("summary").click();
    await ui("brief").locator("summary").click();
    const fits = await page.locator("#impact").evaluate(el => el.scrollWidth <= el.clientWidth);
    assert.ok(fits, "impact panel at " + width);
  }
}

async function main() {
  const manifest = manifestPath ? JSON.parse(fs.readFileSync(manifestPath, "utf8")) : fixture;
  const browser = await chromium.launch(launchOptions);
  try {
    const page = await browser.newPage({ reducedMotion: "reduce" });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "clipboard", {
        configurable: true,
        value: { writeText: async value => { window.copiedText = value; } },
      });
    });
    await page.goto(pathToFileURL(pagePath).href + "#workflow");
    await page.locator("#task-demo").waitFor();
    const guide = JSON.parse(await page.locator("#guide-data").textContent());
    const candidate = guide.release_candidate;
    assert.equal(await page.locator("#release-candidate-name").innerText(), candidate.candidate_id);
    assert.match(await page.locator("#release-candidate-summary").innerText(), new RegExp(candidate.shape.role_id));
    assert.equal(await page.locator("#release-gates .release-pill").count(), Object.keys(candidate.gates).length);
    assert.match(await page.locator("#release-gates").innerText(), /实屏 · 通过.*三轮问答 · 通过/s);
    const performancePill = page.locator("#release-gates .release-pill").filter({ hasText: /^性能 · 关注$/ });
    assert.equal(await performancePill.getAttribute("data-state"), candidate.gates.performance);
    assert.equal(await page.locator("#release-candidate-report").getAttribute("href"),
      guide.root + guide.install_sample.source);
    assert.equal(await page.locator("#release-candidate-shape").getAttribute("href"),
      guide.root + candidate.shape.preview);
    await page.locator("#release-rollback-button").click();
    assert.equal(await page.locator("#release-rollback-button").getAttribute("aria-pressed"), "true");
    assert.equal(await page.locator("#release-current-button").getAttribute("aria-pressed"), "false");
    assert.equal(await page.locator("#release-recovery-command").innerText(), candidate.recovery.command);
    assert.equal(await page.locator("#release-recovery").isVisible(), true);
    assert.match(await page.locator("#release-meta").innerText(), new RegExp(candidate.recovery.baseline_run));
    await page.locator("#release-current-button").click();
    assert.equal(await page.locator("#release-recovery").isHidden(), true);
    assert.match(await page.locator("#release-meta").innerText(), new RegExp(candidate.build.run));
    assert.equal(await page.locator("#task-acceptance li").count(), 3);
    assert.match(await page.locator("#task-command").innerText(), /^python scripts\/dev-task\.py start /);

    await page.locator("#copy-task-plan").click();
    assert.match(await page.locator("#task-command").innerText(), /^python scripts\/dev-task\.py plan /);

    await page.locator("#copy-task-start").click();
    await page.locator("#task-command-status").waitFor();
    assert.match(await page.locator("#task-command").innerText(), /^python scripts\/dev-task\.py start /);

    const input = page.locator("#task-run-id");
    await input.fill("../manifest.json");
    await input.press("Enter");
    assert.equal(await page.locator("#task-resume").isHidden(), true);
    assert.match(await page.locator("#task-handoff-status").innerText(), /运行编号/);

    await input.fill(manifest.run_id);
    await input.press("Enter");
    assert.equal(await page.locator("#resume-command").innerText(),
      "python scripts/dev-task.py show " + manifest.run_id);
    await page.locator("#copy-task-batch").click();
    assert.equal(await page.locator("#resume-command").innerText(),
      "python scripts/dev-task.py check " + manifest.run_id + " --batch");
    await page.locator("#copy-task-resume").click();
    assert.equal(await page.evaluate(() => window.copiedText), "python scripts/dev-task.py show " + manifest.run_id);
    assert.ok((await page.locator("#task-manifest-link").getAttribute("href"))
      .endsWith("/" + manifest.run_id + "/manifest.json"));

    await page.locator(".task-report summary").click();
    const file = page.locator("#task-report-file");
    await file.setInputFiles(manifestPath || {
      name: "manifest.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(fixture)),
    });
    await page.locator("#task-report-stages").waitFor();
    assert.match(await page.locator("#task-report-status").innerText(), new RegExp(manifest.run_id));
    assert.equal(await page.locator("#copy-task-batch").isHidden(),
      Object.hasOwn(manifest, "device") || manifest.scope === "device" ||
        manifest.stages.some(stage => stage.id.startsWith("device-")));
    const rows = page.locator("#task-report-stages dd");
    assert.equal(await rows.count(), manifest.stages.length);
    const stateNames = {passed:"通过",pending:"待检查",failed:"失败",running:"记录停在执行中"};
    for (const [index, row] of (await rows.all()).entries()) {
      assert.ok((await row.innerText()).startsWith(stateNames[manifest.stages[index].state]));
    }
    const expectedLinks = manifest.stages.reduce((count, stage) => {
      const attempt = stage.attempts.at(-1) || {};
      return count + Number(Boolean(attempt.log)) + Number(Boolean(attempt.report)) + Number(Boolean(attempt.build_report));
    }, 0);
    assert.equal(await page.locator("#task-report-stages dd a").count(), expectedLinks);
    if (manifest.device) {
      await page.locator("#task-device-result").waitFor();
      assert.match(await page.locator("#task-device-identity").innerText(), /device-/);
      const manual = manifest.device.manual_acceptance || {};
      assert.equal(await page.locator("#task-device-acceptance").innerText(),
        "现场画面" + (stateNames[manual.screen] ?? "待确认") +
        " · 三轮有声问答" + (stateNames[manual.three_round_voice] ?? "待确认"));
    }

    if (manifest.device?.verification) {
      await page.locator('#task-verify-link').click();
      assert.match(await page.locator('#verify-status').innerText(), /本机记录/);
      assert.ok((await page.locator('#verify-links a').allTextContents()).includes("本次检查点"));
      if (manifest.device.verification.retest) {
        assert.equal(await page.locator('#retest-tabs button').count(), manifest.device.verification.retest.actions.length);
      }
      await page.locator('#verify-reset').click();
      await page.locator('[data-phase="modules"]').click();
    }
    const restoredManifest = structuredClone(fixture);
    restoredManifest.device.baseline_app_elf_sha256 = "d".repeat(64);
    restoredManifest.device.rollback_edition = "build-1234abcd";
    restoredManifest.device.installation = {plan_id:"f".repeat(64),boot_id:restoredManifest.device.observed_boot_id};
    restoredManifest.device.recovery = {
      run:restoredManifest.device.live_run, plan_id:restoredManifest.device.installation.plan_id,
      report:fixtureRun + "/device-recovery-1234abcd/report.json",
      result: "passed", write_scope: "app-only", runtime_nvs_preserved: true,
      app_byte_equal: true, static_outside_app_equal: true,
      boot_id: "boot-" + "d".repeat(32),
      app_elf_sha256: restoredManifest.device.baseline_app_elf_sha256,
    };
    await file.setInputFiles({
      name: "restored-manifest.json", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(restoredManifest)),
    });
    await page.waitForFunction(() => document.querySelector("#task-device-identity").textContent.includes("已恢复"));
    assert.match(await page.locator("#task-device-acceptance").innerText(), /原 App 已启动/);
    assert.equal(await page.locator("#task-verify-link").isHidden(), true);
    assert.equal(await page.locator("#task-device-links").innerText(),"恢复记录");
    restoredManifest.device.recovery.boot_id = restoredManifest.device.installation.boot_id;
    await file.setInputFiles({
      name: "stale-boot.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(restoredManifest)),
    });
    await page.waitForFunction(() => document.querySelector("#task-device-identity").textContent.includes("恢复待核对"));
    const hostFixture = {
      ...fixture, scope: "host",
      stages: fixture.stages.filter(stage => ["module-check", "browser-check"].includes(stage.id)),
    };
    delete hostFixture.device;
    await file.setInputFiles({
      name: "host.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(hostFixture)),
    });
    await page.waitForFunction(id => document.querySelector("#task-report-status").textContent.includes(id)
      && !document.querySelector("#copy-task-batch").hidden, hostFixture.run_id);
    assert.equal(await page.locator("#task-device-result").isHidden(), true);
    await page.locator("#copy-task-batch").click();
    assert.equal(await page.locator("#resume-command").innerText(),
      "python scripts/dev-task.py check " + hostFixture.run_id + " --batch");

    await file.setInputFiles({
      name: "invalid.json", mimeType: "application/json", buffer: Buffer.from("{}"),
    });
    await page.waitForFunction(() => document.querySelector("#task-report-status").textContent.includes("请选择"));
    assert.equal(await page.locator("#task-report-stages").isHidden(), true);

    await page.locator('[data-phase="build"]').click();
    assert.equal(await page.locator("#build-recipe option").count(), 3);
    await page.locator("#build-recipe").selectOption("offline-ci");
    assert.match(await page.locator("#recipe-command").innerText(), /--recipe offline-ci$/);
    await page.locator("#build-recipe").selectOption("diagnostic");
    assert.match(await page.locator("#recipe-command").innerText(), /--recipe diagnostic --wifi-profile/);
    await page.locator("#build-query").fill("sample_time");
    assert.match(await page.locator("#build-matches").innerText(), /sample_time/);
    await page.locator("#ci-diagnose").click();
    assert.equal(await page.locator('[data-log-case="dependency"]').getAttribute("aria-pressed"), "true");
    assert.equal(await page.locator("#build-query").inputValue(), "");
    assert.ok(await page.locator("#build-matches").isHidden());
    assert.match(await page.locator("#build-excerpt .hit").innerText(), /requirements are not satisfied/);
    assert.match(await page.locator("#build-action a").getAttribute("href"), /requirements-firmware-build\.txt$/);
    await page.locator("#build-query").fill("ESPTOOL");
    assert.match(await page.locator("#build-matches").innerText(), /esptool~=4\.14/);
    await page.locator('[data-log-case="verification"]').click();
    assert.match(await page.locator("#build-excerpt .hit").innerText(), /bootloader\/bootloader\.bin/);
    assert.match(await page.locator("#build-action a").first().getAttribute("href"), /deskbot_release\/CMakeLists\.txt$/);
    assert.match(await page.locator("#build-action a").last().getAttribute("href"), /firmware-build-report\.json$/);
    assert.equal(await page.locator("#build-query").inputValue(), "");
    await page.locator("#build-query").fill("sha-256");
    assert.match(await page.locator("#build-matches").innerText(), /1b21ce72/);
    await page.locator('[data-log-case="compiler"]').click();
    assert.match(await page.locator("#build-excerpt .hit").innerText(), /sample_time/);
    assert.equal(await page.locator("#build-action a").count(), 0);
    assert.ok(await page.locator("#build-matches").isHidden());
    assert.equal(await page.locator("#task-demo").isHidden(), true);
    await page.locator('[data-phase="device"]').click();
    assert.equal(await page.locator("#task-demo").isHidden(), false);

    const {groups, capabilities, templates, roadmap} = guide.capability_plan;
    for (const group of groups) {
      await page.locator('button[data-group="' + group.id + '"]').click();
      for (const ability of capabilities.filter(c => c.group === group.id)) {
        await page.locator('button[data-cap="' + ability.id + '"]').click();
        const record = guide.modules.find(m => m.id === ability.module);
        const files = await page.locator("#cap-files a").evaluateAll(nodes => nodes.map(a => a.getAttribute("href")));
        for (const key of ability.sources) assert.ok(files.includes(guide.root + record.sources[key]));
        for (const [index, [name, result]] of ability.demos.entries()) {
          await page.getByRole("group", { name: "切换情境" }).getByRole("button", { name, exact: true }).click();
          assert.equal(await page.locator("#cap-result").innerText(), result);
          assert.equal(new URL(page.url()).hash, "#capabilities/" + ability.id + "/" + index);
        }
        await page.locator("#cap-module").click();
        assert.equal(await page.locator("#module-title").innerText(), record.name);
        const examples = templates.filter(t => t.capabilities.includes(ability.id));
        assert.ok(examples.length, "Missing example for " + ability.id);
        for (const example of examples) {
          const link = page.locator('#cap-use [data-template="' + example.id + '"]');
          await link.evaluate(el => el.scrollIntoView({block:"center", behavior:"instant"}));
          await link.click();
          await page.locator('[data-feature="' + example.id + '"][aria-pressed=true]').waitFor();
          assert.equal(await page.locator("#feature-check").innerText(), example.check);
          const back = page.locator('#feature-parts [data-part="' + ability.id + '"]');
          await back.evaluate(el => el.scrollIntoView({block:"center", behavior:"instant"}));
          await back.click();
          await page.locator('button[data-cap="' + ability.id + '"][aria-pressed=true]').waitFor();
          assert.equal(await page.locator("#cap-name").innerText(), ability.name);
        }
      }
    }
    const live = guide.capability_plan.features;
    assert.ok(live.memo && live.knock && live["sip-counter"] && live.timer && live.alarm);
    const trial = page.frameLocator("#feature-trial iframe");
    for (const example of templates) {
      await page.locator('button[data-feature="' + example.id + '"]').click();
      await page.locator("#feature-copy").click();
      const brief = await page.evaluate(() => window.copiedText);
      assert.ok(brief.includes(example.request) && brief.includes(example.check));
      assert.ok(brief.includes("python scripts/dev-module.py " + example.module));
      const feature = live[example.id];
      assert.equal(await page.locator("#feature-live").isVisible(), Boolean(feature));
      if (feature) {
        const title = await page.locator("#feature-check-title").innerText();
        assert.equal(title, feature.page === "SIP" ? "实机验收计划" : "在桌宠上再试一次");
      }
      if (!feature) {
        assert.equal(await page.locator("#feature-trial iframe").count(), 0);
        continue;
      }
      assert.equal(brief, feature.brief);
      assert.ok(brief.includes(feature.commands.check) && brief.includes(feature.cancel));
      await page.locator("#feature-runtime details:first-of-type summary").click();
      assert.ok((await page.locator("#feature-events").textContent()).includes(feature.scene + "."));
      const files = await page.locator("#feature-files a").evaluateAll(links => links.map(a => a.getAttribute("href")));
      assert.ok(files.includes(guide.root + feature.files[feature.owner]));
      await page.locator("#feature-runtime details:first-of-type summary").click();
      await page.locator("#feature-start summary").click();
      assert.equal(await page.locator("#feature-handoff").isEnabled(), false);
      const wish = "测试一个新想法 · " + feature.id;
      await page.locator("#feature-wish").fill(wish);
      await page.locator("#feature-handoff").click();
      const newBrief = await page.evaluate(() => window.copiedText);
      assert.ok(newBrief.includes(wish) && newBrief.includes(feature.commands.draft) && newBrief.includes(feature.brief));
      await page.locator("#feature-start summary").click();
      const canvas = trial.locator('#scene[data-page="' + feature.page + '"]');
      await canvas.waitFor({ timeout: 5000 });
      await canvas.scrollIntoViewIfNeeded();
      await trial.locator("#show-bounds").check();
      const {width, height} = feature.screen;
      const press = async (name, {row, delay = 0, dx = 0} = {}) => {
        await canvas.scrollIntoViewIfNeeded();
        const box = await canvas.boundingBox();
        const [x,y,w,h] = feature.objects[name].rect;
        const position = {x: (x+w/2) * box.width/width, y: (y + (row ?? h)/2) * box.height/height};
        if (!dx) return canvas.click({position, delay, timeout: 3500});
        const px = box.x + position.x, py = box.y + position.y;
        await page.mouse.move(px, py);
        await page.mouse.down();
        await page.mouse.move(px + dx * box.width/width, py, { steps: 3 });
        await page.mouse.up();
      };
      const value = selector => trial.locator(selector).textContent();
      const jump = async () => {
        await trial.locator("#clock-next").click({ timeout: 3500 });
        await trial.locator('#scene[data-page="TIME_UP"]').waitFor({timeout: 3500});
      };
      const acknowledge = async name => {
        const target = trial.locator('#scene[data-page="TIME_UP"]');
        const box = await target.boundingBox();
        const [x,y,w,h] = guide.scene_contract.scenes.reminder[name].rect;
        await target.click({position:{x:(x+w/2)*box.width/width, y:(y+h/2)*box.height/height}});
        await canvas.waitFor({timeout:3500});
      };
      if (feature.page === "POMODORO") {
        assert.ok(await trial.locator("#clock-next").isDisabled());
        await press("run");
        await press("run");
        const paused = await value("#pomodoro-status");
        assert.match(paused, /已暂停/);
        await trial.locator("#clock-minute").click();
        assert.equal(await value("#pomodoro-status"), paused);
        await press("run");
        await jump();
        assert.equal(await value("#reminder-origin"), "番茄钟");
        await acknowledge("snooze");
        assert.match(await value("#pomodoro-status"), /^(05:00|04:59) · 进行中/);
        await jump();
        await acknowledge("dismiss");
        assert.match(await value("#pomodoro-status"), /本轮完成/);
        await press("run");
        await press("reset");
        assert.ok(await trial.locator("#clock-next").isDisabled());
      } else if (feature.page === "SLEEP") {
        await press("mode_right");
        await press("toggle");
        assert.match(await value("#clock-readout"), /下次提醒 · (今天|明天) 08:00/);
        await jump();
        await acknowledge("dismiss");
        assert.equal(await value("#sleep-status"), "08:00 · 已关闭");
        assert.ok(await trial.locator("#clock-next").isDisabled());
        // Move out of the minute that just rang before arming a daily alarm.
        await trial.locator("#clock-minute").click();
        await press("mode_left");
        await press("toggle");
        assert.match(await value("#clock-readout"), /明天 08:00/);
        await jump();
        await acknowledge("snooze");
        await press("mode_right");
        assert.match(await value("#clock-readout"), /今天 08:05/);
        await jump();
        assert.equal(await value("#reminder-origin"), "稍后提醒 · 08:05");
        await acknowledge("dismiss");
        assert.match(await value("#clock-readout"), /明天 08:00/);
        await press("toggle");
        assert.ok(await trial.locator("#clock-next").isDisabled());
      } else if (feature.page === "MEMO") {
        const row = await trial.locator("#scene-data").evaluate(el => JSON.parse(el.textContent).layout.tool_ui.row_height);
        const save = async note => {
          await trial.locator("#memo-input").fill(note);
          await trial.locator("#memo-scenario button").click();
        };
        await save("周六带充电线");
        assert.equal(await value("#memo-position"), "1 / 1");
        await press("list", {row});
        assert.equal(await value("#memo-position"), "0 / 1");
        await press("list", {row, delay:450});
        await press("cancel");
        assert.equal(await value("#status"), "已取消");
        assert.match(await value("#memo-note"), /充电线/);
        await press("list", {row, delay:450});
        await press("remove");
        assert.equal(await value("#memo-position"), "0 / 0");
        for (let i = 1; i <= 8; i++) await save("待办" + i);
        await save("第九条");
        assert.equal(await value("#status"), "备忘录已满");
        await press("list", {row});
        await save("第九条");
        assert.equal(await value("#memo-position"), "8 / 8");
        assert.match(await value("#memo-note"), /第九条/);
        assert.doesNotMatch(await value("#memo-note"), /待办8/);
      } else if (feature.page === "SIP") {
        await press("undo");
        assert.equal(await value("#cup-count"), "0");
        await press("add");
        await press("add");
        assert.equal(await value("#cup-count"), "2");
        await press("add", {dx: 24});
        assert.match(await value("#status"), /已取消/);
        await press("undo", {delay: 460});
        assert.equal(await value("#cup-count"), "2");
        await press("undo");
        assert.equal(await value("#cup-count"), "1");
        assert.equal(await value("#count"), "0");
        await page.locator("#feature-reset").click();
        await trial.locator('#scene[data-page="SIP"]').waitFor();
        assert.equal(await value("#cup-count"), "0");
      } else if (feature.page === "MUYU") {
        await press("strike");
        assert.equal(await value("#count"), "1");
        await press("strike", {dx: 20});
        assert.equal(await value("#count"), "1");
        assert.equal(await value("#status"), "已取消敲击，计数保持不变");
        await page.locator("#feature-reset").click();
        await trial.locator('#scene[data-page="MUYU"]').waitFor();
        assert.equal(await value("#count"), "0");
      }
    }
    const pick = (name, value) => page.locator('#handoff-' + name).selectOption(value);
    const handoff = page.locator('#handoff-stage');
    const note = () => page.locator('#handoff-note').innerText();
    assert.match(await note(), /提示音 1 次.*唤醒请求 0 次/);
    await pick('session', 'idle');
    assert.equal(await handoff.getAttribute('data-sent'), 'true');
    await pick('change', 'dismiss');
    assert.match(await note(), /提示音 1 次.*唤醒请求 0 次/);
    await pick('change', 'stop');
    assert.match(await note(), /提示音 0 次.*唤醒请求 0 次/);
    await pick('event', '1');
    await pick('change', 'leave');
    assert.match(await note(), /唤醒请求 0 次.*摸头上报 1 次/);
    await pick('change', 'none');
    assert.match(await note(), /唤醒请求 1 次.*摸头上报 1 次/);
    assert.equal(await page.locator('#handoff-level').textContent(), '');
    await page.locator('#handoff-reset').click();
    assert.equal(await handoff.getAttribute('data-action'), '1');
    for (const [key, level, bolt] of [['full','100',false],['stale','--',false],['empty','0',false],['charging','74',true]]) {
      await pick('power', key);
      assert.equal(await page.locator('#handoff-level').textContent(), level);
      assert.equal(await page.locator('#handoff-bolt').isVisible(), bolt);
    }
    await pick('event', '3');
    await pick('change', 'slow');
    assert.match(await note(), /提示音 1 次.*唤醒请求 0 次/);
    await pick('change', 'none');
    await pick('session', 'busy');
    await page.locator('button[data-feature="standby"]').click();
    await page.locator('#feature-power').click();
    await page.locator('#handoff-stage[data-action="battery"]').waitFor();
    assert.equal(await page.locator('#handoff-event').inputValue(), '4');
    assert.equal(await page.locator('#handoff-change').inputValue(), 'finish');
    assert.equal(await page.locator('#handoff-level').textContent(), '74');
    assert.equal(await page.locator('#handoff-bolt').isVisible(), true);
    const toggle = page.locator('#handoff-toggle');
    assert.equal(await toggle.innerText(), '点脸开聊');
    await toggle.click();
    assert.equal(await page.locator('#handoff-change').inputValue(), 'none');
    assert.equal(await toggle.innerText(), '回到主页待机');
    await pick('power', 'battery');
    assert.equal(await page.locator('#handoff-level').textContent(), '');
    assert.equal(await page.locator('#handoff-frame').isVisible(), false);
    assert.equal(await page.locator('#handoff-bolt').isVisible(), false);
    await toggle.click();
    assert.equal(await page.locator('#handoff-change').inputValue(), 'finish');
    assert.equal(await page.locator('#handoff-level').textContent(), '73');
    assert.equal(await page.locator('#handoff-frame').isVisible(), true);
    await pick('power', 'stale');
    assert.equal(await page.locator('#handoff-level').textContent(), '--');
    assert.equal(await page.locator('#handoff-frame').isVisible(), false);
    await pick('power', 'full');
    assert.equal(await page.locator('#handoff-level').textContent(), '100');
    assert.equal(await page.locator('#handoff-bolt').isVisible(), false);
    await page.evaluate(() => { location.hash = '#interaction-policy'; });
    await page.locator('#handoff-stage[data-action="3"]').waitFor();
    assert.equal(await page.locator('#handoff-event').inputValue(), '2');
    assert.equal(await toggle.isVisible(), false);
    assert.equal(await page.locator('#handoff-reset').isVisible(), true);
    assert.match(await note(), /提示音 1 次.*唤醒请求 0 次/);
    for (const stage of roadmap) {
      await page.locator('button[data-plan="' + stage.id + '"]').click();
      assert.equal(await page.locator("#plan-story").innerText(), stage.story);
      const target = await page.locator("#plan-example").getAttribute("href");
      assert.equal(await page.locator(target.split("/")[0]).count(), 1);
      assert.equal(await page.locator("#plan-release").isHidden(), stage.id !== "08");
      if (stage.id === "03") {
        assert.equal(target, "#feature-templates/memo");
        await page.locator("#plan-example").click();
        await trial.locator('#scene[data-page="MEMO"]').waitFor();
        await trial.locator("#memo-fill").click();
        await trial.locator("#memo-ninth").click();
        assert.equal(await trial.locator("#memo-change").textContent(), "8 条待办都在，先勾掉一条再试");
        const note = trial.locator("#memo-note");
        const first = (await note.textContent()).split(" · ")[0].slice(2);
        const [x,y,w] = live.memo.objects.list.rect;
        const canvas = trial.locator("#scene");
        const box = await canvas.boundingBox();
        await canvas.click({position:{x:(x+w/2)*box.width/360, y:(y+20)*box.height/360}});
        await trial.locator("#memo-ninth").click();
        assert.equal(await trial.locator("#memo-change").textContent(), "已替换「" + first + "」");
        await trial.locator("#memo-reboot").click();
        assert.match(await note.textContent(), /^○ 周六带充电线/);
        assert.ok(!(await note.textContent()).includes(first));
      }
    }
    await page.locator('button[data-plan="08"]').click();
    assert.equal(await page.locator("#plan-release a").count(), 3);
    assert.deepEqual(await page.locator("#plan-release a").evaluateAll(nodes => nodes.map(node => node.getAttribute("href"))),
      ["#motion-workbench", "#release-candidate", "#release-candidate"]);
    await page.locator('#plan-rollback').click();
    assert.equal(new URL(page.url()).hash, "#release-candidate");
    assert.equal(await page.locator('#release-recovery-command').innerText(),candidate.recovery.command);
    assert.equal(await page.locator('#release-recovery').isVisible(),true);
    await page.locator('#release-current-button').click();
    for (const mode of guide.execution_guide) {
      await page.locator('[data-execution="' + mode.id + '"]').click();
      assert.equal(await page.locator("#execution-work").innerText(), mode.work);
      assert.equal(await page.locator("#execution-proof").innerText(), mode.evidence);
      assert.equal(await page.locator('[data-execution="' + mode.id + '"]').getAttribute("aria-pressed"), "true");
    }
    const remove = guide.shared_button_guide.buttons.remove;
    await page.locator('[data-memo="remove"]').click();
    assert.equal(await page.locator('[data-memo="remove"]').getAttribute("aria-pressed"), "true");
    assert.equal(await page.locator("#memo-rect").innerText(), "[" + remove.rect.join(", ") + "] px");
    assert.equal(await page.locator("#memo-event").innerText(), remove.event.handler + " · " + remove.event.code);
    await page.locator("#memo-contract-link").click();
    const contract = guide.scene_contract;
    const explorer = page.locator("#scene-contract");
    assert.equal(await explorer.evaluate(element => element.open), true);
    assert.equal(await page.locator("#contract-scene").inputValue(), "memo");
    assert.equal(await page.locator("#contract-object").inputValue(), "remove");
    assert.deepEqual(JSON.parse(await page.locator("#contract-output").innerText()), remove);
    assert.equal(await page.locator("#contract-scene option").count(), Object.keys(contract.scenes).length);
    for (const [scene, objects] of Object.entries(contract.scenes)) {
      await page.locator("#contract-scene").selectOption(scene);
      assert.equal(await page.locator("#contract-object option").count(), Object.keys(objects).length);
      for (const [name, spec] of Object.entries(objects)) {
        await page.locator("#contract-object").selectOption(name);
        assert.deepEqual(JSON.parse(await page.locator("#contract-output").innerText()), spec);
        assert.equal(await page.locator("#contract-origin").innerText(), "tool_scenes." + scene + "." + name);
        assert.equal(await page.locator("#contract-command").innerText(),
          "python scripts/dev-module.py display-menu contract --scene " + scene + " --object " + name);
        const component = contract.components[spec.component];
        assert.equal(await page.locator("#contract-uses").isVisible(), Boolean(component));
        if (component) {
          assert.equal(await page.locator("#contract-uses").innerText(),
            spec.component + " 共用位置（" + component.uses.length + "） " + component.uses.join(" · "));
        }
      }
    }
    await page.locator("#contract-scene").selectOption("timer");
    await page.locator("#contract-object").selectOption("run");
    await page.locator("#copy-contract-command").click();
    await page.waitForFunction(() => document.querySelector("#contract-status").textContent === "已复制");
    assert.equal(await page.evaluate(() => window.copiedText),
      "python scripts/dev-module.py display-menu contract --scene timer --object run");
    await page.locator('[data-route="face"]').click();
    assert.equal(await explorer.isHidden(), true);
    await page.locator('[data-route="screen"]').click();
    assert.equal(await explorer.isVisible(), true);
    const cancel = page.locator('[data-memo="cancel"]');
    await cancel.press("Enter");
    const opacity = guide.shared_button_guide.buttons.cancel.pressed_opacity;
    assert.equal(await page.locator("#memo-opacity").innerText(), opacity + " / 255");
    assert.equal(await cancel.evaluate(button => button.style.getPropertyValue("--pressed-opacity")), String(opacity / 255));

    const traceData = guide.interaction_trace;
    const traceSelector = page.locator('#trace-example');
    for (const example of traceData.examples) {
      await traceSelector.selectOption(example.id);
      const report = example.report;
      assert.equal(await page.locator('#trace-steps li').count(), report.steps.length);
      assert.match(await page.locator('#trace-origin').innerText(), /固定输入/);
      const selected = page.locator('[data-trace-step="' + report.first_missing_step + '"]');
      assert.equal(await selected.getAttribute('aria-pressed'), 'true');
      assert.equal(await selected.getAttribute('data-status'), report.steps.find(row => row.id === report.first_missing_step).status);
      const observed = report.steps.find(row => row.events.length);
      await page.locator('[data-trace-step="' + observed.id + '"]').click();
      assert.deepEqual(JSON.parse(await page.locator('#trace-events').innerText()), observed.events);
      assert.match(await page.locator('#trace-step-source a').getAttribute('href'), /firmware\/body/);
    }
    const savedTouch = traceData.examples.find(row => row.id === 'touch-saved').report;
    assert.equal(savedTouch.steps.find(row => row.id === 'client_queue').status, 'observed');
    assert.equal(savedTouch.steps.find(row => row.id === 'network_receipt').reason, 'idempotent_receipt_matched');
    await traceSelector.selectOption('touch-saved');
    await page.locator('[data-trace-step="network_receipt"]').click();
    assert.match(await page.locator('#trace-step-owner').innerText(), /接收端回执与事件编号一致/);
    assert.match(await page.locator('#trace-step-source a').getAttribute('href'), /body-touch-wifi\.md$/);
    const importedTrace = structuredClone(traceData.examples.find(row => row.id === 'touch-waiting').report);
    importedTrace.steps[0].source = 'javascript:alert(1)';
    const traceFile = page.locator('#trace-report-file');
    await traceFile.setInputFiles({
      name: 'interaction-trace.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(importedTrace)),
    });
    await page.locator('#trace-restore').waitFor();
    assert.match(await page.locator('#trace-origin').innerText(), /本机报告/);
    assert.match(await page.locator('#trace-command').innerText(), /--log "<本体 serial.log>" --app [a-f0-9]{64} --step listening$/);
    await page.locator('[data-trace-step="device_observation"]').click();
    assert.match(await page.locator('#trace-step-source a').getAttribute('href'), /studio_device_link\.h$/);
    await page.locator('#copy-trace-command').click();
    await page.waitForFunction(() => document.querySelector('#trace-copy-status').textContent === '已复制');
    assert.equal(await page.evaluate(() => window.copiedText), await page.locator('#trace-command').innerText());
    const importedJoined = structuredClone(savedTouch);
    importedJoined.source_sha256.outbox = 'f'.repeat(64);
    importedJoined.evidence.outbox_report = 'outbox.json';
    await traceFile.setInputFiles({
      name: 'interaction-trace-with-outbox.json', mimeType: 'application/json',
      buffer: Buffer.from(JSON.stringify(importedJoined)),
    });
    await page.waitForFunction(() => document.querySelector('#trace-origin').textContent.includes('outbox'));
    assert.match(await page.locator('#trace-command').innerText(), /--outbox "<客户端 outbox 导出\.json>"/);
    for (const invalid of [{}, {...importedTrace, steps: importedTrace.steps.slice(0, 1)}]) {
      await traceFile.setInputFiles({
        name: 'invalid-trace.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(invalid)),
      });
      await page.waitForFunction(() => document.querySelector('#trace-file-status').textContent.includes('请选择'));
      assert.equal(await page.locator('#trace-steps li').count(), importedTrace.steps.length);
    }
    await page.locator('#trace-restore').click();
    assert.equal(await page.locator('#trace-restore').isHidden(), true);
    assert.match(await page.locator('#trace-origin').innerText(), /固定输入/);
    await page.locator('[data-journey="touch"]').click();
    await page.locator('#journey-links a[href="#interaction-trace"]').click();
    assert.equal(await traceSelector.inputValue(), 'touch-listening');
    await page.locator('[data-journey="gaze"]').click();
    await page.locator('#journey-links a[href="#interaction-trace"]').click();
    assert.equal(await traceSelector.inputValue(), 'gaze-turn');

    assert.equal(await page.locator("#release-build").innerText(), guide.install_sample.build);
    assert.match(await page.locator("#release-manual").innerText(), /表情快切、眼神、底座和状态栏恢复 通过 · 三轮有声问答 通过/);
    assert.equal(await page.locator("#release-rollback").innerText(), guide.install_sample.rollback);

    const current = guide.performance_current;
    const retestPlan = guide.verification.sample.retest;
    const installed = guide.install_sample;
    assert.equal(current.candidate.boot_id, installed.boot_id);
    assert.equal(current.candidate.app_elf_sha256, installed.app_elf_sha256);
    assert.match(await page.locator("#release-evidence").innerText(), /BQ27220.*99%/);
    await page.locator("#release-verify").click();
    const steps = page.locator('#verify-steps li');
    const activeMode = page.locator('[data-verify-mode][aria-pressed="true"]');
    assert.equal(await activeMode.getAttribute("data-verify-mode"), "record");
    assert.equal(await steps.count(), 5);
    const written = current.budget.checks.find(row => row.group === "voice" && row.metric === "written");
    assert.match(await steps.nth(3).innerText(), new RegExp(`${written.samples} \/ ${written.required}`));
    assert.match(await steps.nth(4).innerText(), new RegExp(`${current.budget.counts.passed} 通过.*${current.budget.counts.warning} 需复查`));
    const retestTabs = page.locator('#retest-tabs button');
    assert.equal(await retestTabs.count(), retestPlan.actions.length);
    const stopAction = retestPlan.actions.find(action => action.id === 'reminder-stop');
    await retestTabs.filter({hasText: '停止提醒'}).click();
    assert.equal(await page.locator('#retest-metric option').count(), stopAction.metrics.length);
    assert.match(await page.locator('#retest-state').innerText(), /目标条件为说话 · 触摸松开/);
    const segment = current.page_steps['reminder-stop'].candidate;
    assert.ok((await page.locator('#retest-readings').innerText()).includes((segment.first_delay_us / 1000).toFixed(3) + ' ms'));
    await page.locator('#retest-metric').selectOption('1');
    assert.ok((await page.locator('#retest-readings').innerText()).includes((segment.frame_delay_us / 1000).toFixed(3) + ' ms'));
    assert.match(await page.locator('#retest-result').innerText(), /预算内/);
    await retestTabs.filter({hasText: '听小智回答'}).click();
    assert.match(await page.locator('#retest-result').innerText(), /超过上限/);
    await page.locator('#copy-retest').click();
    assert.equal(await page.evaluate(() => window.copiedText),
      "python scripts/dev-task.py verify " + installed.task + " --live --listen 300");
    await page.locator('#verification summary').click();
    assert.match(await page.locator('#verify-issue').innerText(), /打开木鱼/);
    await page.locator('#copy-verify').click();
    assert.equal(await page.evaluate(() => window.copiedText), "python scripts/dev-task.py show " + installed.task);
    await page.locator('[data-verify-mode="reboot"]').click();
    assert.equal(await activeMode.getAttribute("data-verify-mode"), "reboot");
    assert.ok(await page.locator('#verify-issue').isHidden());
    assert.ok(await page.locator('#retest').isHidden());
    assert.match(await steps.nth(0).innerText(), /沿用/);
    assert.match(await steps.nth(2).innerText(), /重新采集/);
    assert.doesNotMatch(await steps.nth(4).innerText(), /29/);
    assert.match(await page.locator('#verify-command').innerText(), / --live$/);
    await page.locator('[data-verify-mode="record"]').click();
    assert.equal(await activeMode.getAttribute("data-verify-mode"), "record");
    assert.match(await steps.nth(2).innerText(), /16 步通过/);
    const local = structuredClone(fixture);
    const dev = local.device;
    const directory = fixtureRun + "/verification-vvvv1234/";
    dev.installation = {plan_id:"f".repeat(64)};
    dev.automatic_result = "passed";
    dev.regression_report = dev.live_run + "/display-regression/run-test/report.json";
    dev.verification = {...guide.verification.sample, replies:2, basic:dev.regression_report,
      report:directory + "report.json", comparison:directory + "performance-comparison.json",
      identity:{port:dev.port, device_id:dev.device_id, app_elf_sha256:dev.candidate_app_elf_sha256,
        boot_id:dev.observed_boot_id, plan_id:dev.installation.plan_id}};
    const loadTask = () => page.locator('#verify-file').setInputFiles({
      name:"manifest.json", mimeType:"application/json", buffer: Buffer.from(JSON.stringify(local)),
    });
    await loadTask();
    await page.waitForFunction(() => document.querySelector('#verify-status').textContent.includes('本机记录'));
    assert.match(await steps.nth(3).innerText(), /2 \/ 3/);
    await retestTabs.filter({hasText: '听小智回答'}).click();
    assert.match(await page.locator('#retest-command').innerText(), /task-demo_123 --live --listen 300/);
    assert.ok((await page.locator('#verify-links a').last().getAttribute('href')).endsWith(dev.verification.comparison));
    dev.verification.identity.boot_id = 'boot-' + 'd'.repeat(32);
    await loadTask();
    await page.waitForFunction(() => document.querySelector('#verify-status').textContent.includes('请选择'));
    assert.match(await steps.nth(3).innerText(), new RegExp(`${written.samples} \/ ${written.required}`));
    assert.equal(await page.locator('#verify-links a[href*="task-demo"]').count(), 0);
    assert.equal(await page.locator('[data-record="current"]').getAttribute('aria-pressed'), 'true');
    assert.match(await page.locator("#budget-counts").innerText(), new RegExp(`通过 ${current.budget.counts.passed}`));
    assert.match(await page.locator("#budget-counts").innerText(), new RegExp(`关注 ${current.budget.counts.warning}`));
    assert.match(await page.locator("#budget-gaps").innerText(), /停止提醒 2 项/);
    assert.doesNotMatch(await page.locator("#budget-gaps").innerText(), /基线在说话，本版在聆听/);
    await page.locator("#budget-details > summary").click();
    assert.equal(await page.locator("#budget-checks li").count(), current.budget.counts.warning);
    await page.locator('#budget-filters button[data-group="voice"]').click();
    assert.equal(await page.locator("#budget-checks li").count(), current.budget.checks.filter(row => row.group === "voice").length);
    await page.locator('#budget-filters button[data-group="issue"]').click();
    const menu = page.locator('#budget-checks details').filter({hasText: '打开木鱼 · 整屏'});
    await menu.locator('summary').click();
    assert.match(await menu.innerText(), /耗时增加/);
    assert.match(await menu.locator('code').innerText(), /menu-open\/report.json/);
    await page.locator('[data-record="history"]').click();
    assert.equal(await page.locator("#budget-summary").isVisible(), false);
    const performance = guide.performance_example;
    const memo = performance.page_presentations[0];
    const chart = page.locator("#comparison-chart");
    const row = chart.locator("li").first();
    const candidateValue = row.locator(".candidate .chart-value");
    assert.match(await row.innerText(), /进入备忘录 · 首次创建/);
    assert.equal(await candidateValue.innerText(), (memo.timings_us.frame_delay_us.candidate.p95 / 1000).toFixed(1) + " ms · n=1");
    await page.locator('[data-metric="first_delay_us"]').click();
    assert.equal(await candidateValue.innerText(), (memo.timings_us.first_delay_us.candidate.p95 / 1000).toFixed(1) + " ms · n=1");
    const repeat = guide.performance_repeat_current;
    await page.locator('[data-record="repeat"]').click();
    assert.equal(await page.locator("#budget-summary").isVisible(), false);
    assert.match(await page.locator("#comparison-title").innerText(), /同版重复测量/);
    assert.match(await page.locator("#comparison-source").innerText(), /33 个去重后的动作样本/);
    const repeatMenu = chart.locator("li").filter({hasText:"打开木鱼 · 待机 · 触摸松开"});
    assert.equal(await repeatMenu.count(), 1);
    await page.locator('[data-metric="frame_delay_us"]').click();
    assert.match(await repeatMenu.innerText(), /P50 84\.1 ms · P95 110\.4 ms · 最大 110\.4 ms · n=5/);
    await repeatMenu.locator("details > summary").click();
    assert.match(await repeatMenu.innerText(), /run-wrh7itaf\/menu-open\/report\.json/);
    await page.locator('[data-metric="first_delay_us"]').click();
    assert.match(await repeatMenu.innerText(), /P50 14\.9 ms · P95 31\.9 ms · 最大 31\.9 ms · n=5/);
    await page.locator('[data-record="history"]').click();
    await page.locator(".benchmark-import summary").click();
    const comparisonFile = page.locator("#comparison-file");
    const report = JSON.parse(JSON.stringify(performance));
    report.page_presentations = [report.page_presentations[0]];
    report.page_presentations[0].timings_us.first_delay_us.candidate = null;
    report.suite = "tools";
    report.budget = {
      schema: "deskbot.performance_result/v1", status: "warning", counts: {passed: 1, warning: 1, pending: 1},
      first_issue: {metric: "internal_min", label: "内部 SRAM", reason: "余量下降"},
      checks: [
        {group: "page", metric: "memo-open.first_delay_us", label: "进入备忘录",
          baseline: 80000, candidate: null, limit: 120000, operator: "<=", unit: "us",
          samples: 0, required: 1, status: "pending", reason: "补采候选", source: "tmp/demo/memo-open/report.json"},
        {group: "memory", metric: "internal_min", label: "内部 SRAM",
          baseline: 18000, candidate: 13000, limit: 12288, operator: ">=", unit: "B",
          samples: 16, required: 16, status: "warning", reason: "余量下降", source: "tmp/demo/memory/report.json"},
        {group: "voice", metric: "decode_errors", label: "解码错误",
          baseline: 0, candidate: 0, limit: 0, operator: "<=", unit: "次",
          samples: 3, required: 3, status: "passed", reason: "预算内", source: "tmp/demo/voice/report.json"},
      ],
    };
    await comparisonFile.setInputFiles({
      name: "performance-comparison.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(report)),
    });
    await page.locator("#restore-comparison").waitFor();
    assert.equal(await candidateValue.innerText(), "待采集");
    const budget = page.locator("#budget-summary");
    assert.match(await budget.locator("#budget-outcome").innerText(), /16 步实测 · 3 项预算/);
    assert.match(await budget.locator("#budget-first").innerText(), /余量下降/);
    await budget.locator("#budget-details > summary").click();
    assert.equal(await budget.locator("#budget-checks li").count(), 2);
    assert.match(await budget.locator("#budget-checks").innerText(), /进入备忘录/);
    await budget.locator('button[data-group="memory"]').click();
    assert.match(await budget.locator("#budget-checks").innerText(), /内部 SRAM/);
    await budget.locator("#budget-checks summary").click();
    assert.match(await budget.locator("#budget-checks code").innerText(), /memory\/report.json/);
    await budget.locator("#budget-details > summary").click();
    assert.equal(await chart.locator("li").count(), 1);
    await comparisonFile.setInputFiles({
      name: "invalid.json", mimeType: "application/json", buffer: Buffer.from("{}"),
    });
    await page.waitForFunction(() => document.querySelector("#comparison-status").textContent.includes("请选择"));
    assert.equal(await chart.locator("li").count(), 1);
    await page.locator("#restore-comparison").click();
    assert.equal(await chart.locator("li").count(), performance.page_presentations.length);
    await comparisonFile.setInputFiles({
      name: "performance-repeat.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(repeat)),
    });
    await page.waitForFunction(() => document.querySelector("#comparison-title").textContent.includes("同版重复测量"));
    await page.locator('[data-metric="frame_delay_us"]').click();
    assert.match(await chart.innerText(), /P50 84\.1 ms · P95 110\.4 ms · 最大 110\.4 ms · n=5/);
    await page.locator('#release-performance').click();
    assert.equal(await chart.locator("li").count(), current.page_presentations.length);
    assert.equal(await page.locator("#budget-summary").isVisible(), true);
    assert.match(await page.locator("#comparison-legend").innerText(), new RegExp(installed.app_elf_sha256.slice(0, 10)));

    await page.locator('[data-phase="modules"]').click();
    const switchTrial = async key => {
      // On narrow screens the previous frame occupies the click point until the
      // browser has presented the scroll from the trial back to the selector.
      const button = page.locator('button[data-feature="' + key + '"]');
      await button.evaluate(el => el.scrollIntoView({block:"center", behavior:"instant"}));
      await button.click();
      assert.equal(await button.getAttribute("aria-pressed"), "true", "Selected trial " + key);
      assert.equal(new URL(page.url()).hash, "#feature-templates/" + key);
      await page.locator("#feature-live").evaluate(el => el.scrollIntoView({block:"center", behavior:"instant"}));
      await trial.locator('#scene[data-page="' + live[key].page + '"]').waitFor({timeout:3500});
    };
    for (const width of [1366, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 900 });
      await switchTrial("memo");
      await trial.locator("#memo-fault").selectOption("2");
      await trial.locator("#memo-fill").click();
      assert.match(await trial.locator("#status").textContent(), /待确认/);
      const size = await trial.locator("body").evaluate(el => [el.scrollWidth, innerWidth, el.offsetHeight, innerHeight]);
      assert.ok(size[0] <= size[1] && size[2] <= size[3], "memo frame at " + width + ": " + size);
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      const fits = await page.evaluate(() => document.documentElement.scrollWidth === document.documentElement.clientWidth);
      assert.equal(fits, true, "Unexpected horizontal scroll at width " + width);
      for (const key of ["timer", "alarm"]) {
        await switchTrial(key);
        const fitsClock = await trial.locator("body").evaluate(el =>
          el.scrollWidth <= innerWidth && el.offsetHeight <= innerHeight);
        assert.ok(fitsClock, key + " trial at " + width);
      }
    }
    await page.goto("about:blank");
    await page.goto(pathToFileURL(pagePath).href + "#capabilities/timers/1");
    assert.match(await page.locator("#cap-result").innerText(), /提示音.*对话/);
    await page.locator('#cap-use [data-template="focus"]').click();
    await page.locator('button[data-feature="focus"][aria-pressed=true]').waitFor();
    await page.reload();
    assert.match(await page.locator("#feature-request").innerText(), /工作时安静/);
    await page.goBack();
    await page.locator('button[data-situation="1"][aria-pressed=true]').waitFor();
    assert.match(await page.locator("#cap-result").innerText(), /提示音.*对话/);
    dev.verification.identity.boot_id = dev.observed_boot_id;
    await checkCreator(page, guide.capability_plan, manifest, local, hostFixture);
    await checkFeatureShare(page, guide.capability_plan);
    await checkImpact(page, guide);
    await page.goto("about:blank");
    await page.goto(pathToFileURL(pagePath).href + "#scene-contract");
    assert.equal(await explorer.isVisible(), true);
    assert.equal(await explorer.evaluate(element => element.open), true);
    assert.equal(await page.locator("#contract-scene").inputValue(), "memo");
    assert.equal(await page.locator("#contract-object").inputValue(), "cancel");
    assert.deepEqual(errors, []);
    console.log("ESPDesign passed with", capabilities.length, "capabilities,", templates.length, "templates,",
      Object.keys(live).length, "interactive features, creator export, v1/v2 share round trips, DFM1 playback, CLI import, evidence,",
      Object.keys(guide.impact.files).length, "impact sources,", roadmap.length,
      "roadmap stages, deep links, workflow, scene contracts, traces, evidence, imports and responsive layout.");
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
