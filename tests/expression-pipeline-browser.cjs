'use strict';

const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs/promises');
const { setTimeout: delay } = require('node:timers/promises');

const args = process.argv.slice(2);
const isolated = args[0] === '--fixture';
const origin = isolated ? args[1] : 'http://127.0.0.1:8782';
const gif = args[2];
const { chromium, launchOptions } = require('../scripts/browser-runtime.cjs').browserRuntime({
  env: isolated ? process.env : {
    ...process.env,
    ...(args[0] ? { DESKBOT_PLAYWRIGHT_MODULE: args[0] } : {}),
    ...(args[1] ? { DESKBOT_BROWSER_EXECUTABLE: args[1] } : {}),
  },
});
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');

async function completedProject(page, request) {
  for (let attempt = 0; attempt < 450; attempt++) {
    const state = await (await page.request.get(origin + '/api/expressions/state')).json();
    const job = state.job;
    if (job?.project === request.project && job.revision === request.revision) {
      if (job.status === 'failed') throw Error(JSON.stringify(job));
      if (job.status === 'completed') return state.projects.find(project => project.id === job.project);
    }
    await delay(200);
  }
  throw Error('Timed out waiting for the expression build');
}

async function verifyPlayback(page, url, curve) {
  const timeline = await page.evaluate(async ({ url, curve }) => {
    const response = await fetch(url, { cache: 'no-store' });
    if (!response.ok) throw Error('Could not load the compiled DFM');
    const player = new window.DeskBotLayeredFace(new Uint8Array(await response.arrayBuffer()), curve);
    const frame = () => player.frame().getContext('2d').getImageData(0, 0, 360, 360).data;
    const pixel = (data, x) => Array.from(data.slice((180 * 360 + x) * 4, (180 * 360 + x) * 4 + 3));
    const same = (a, b) => a.every((channel, index) => channel === b[index]);
    const samples = () => {
      const data = frame();
      return [pixel(data, 60), pixel(data, 299)];
    };
    const before = frame();
    player.request('happy');
    const entry = player.phase === 'entry' && same(before, frame());
    player.advance(180);
    const entering = player.phase === 'entry' && !same(before, frame());
    player.advance(180);
    const body = player.phase === 'body';
    const originalFirst = samples();
    player.advance(239);
    const completeBody = player.phase === 'body';
    const originalLast = samples();
    player.advance(1);
    const exit = player.phase === 'exit';
    player.advance(360);
    const settled = player.phase === 'idle' && same(before, frame());

    player.request('happy');
    player.advance(440);
    const interrupted = frame();
    player.request('sad');
    const switchContinuous = player.phase === 'entry' && same(interrupted, frame());
    player.advance(360);
    const mirroredFirst = samples();
    player.advance(200);
    const mirroredLast = samples();
    const cancelled = frame();
    player.cancel();
    const cancelContinuous = player.phase === 'exit' && same(cancelled, frame());
    player.advance(360);
    return {
      entry, entering, body, completeBody, exit, settled, switchContinuous, cancelContinuous,
      idleAfterCancel: player.phase === 'idle' && same(before, frame()),
      originalFirst, originalLast, mirroredFirst, mirroredLast
    };
  }, { url, curve });
  for (const key of ['entry', 'entering', 'body', 'completeBody', 'exit', 'settled',
    'switchContinuous', 'cancelContinuous', 'idleAfterCancel']) {
    assert.equal(timeline[key], true, key);
  }
  const red = [255, 40, 58];
  const blue = [41, 81, 255];
  // Interior pixels avoid image smoothing at the rectangle edges.
  assert.deepEqual(timeline.originalFirst[0], red);
  assert.deepEqual(timeline.originalLast[1], blue);
  assert.deepEqual(timeline.mirroredFirst[1], red);
  assert.deepEqual(timeline.mirroredLast[0], blue);
  return timeline;
}

async function run() {
  const browser = await chromium.launch({
    ...launchOptions,
    headless: true
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1024 } });
    const errors = [];
    let previewResponse;
    page.on('pageerror', error => errors.push(error.message));
    page.on('requestfailed', request => errors.push(request.url() + ': ' + request.failure()?.errorText));
    page.on('response', response => {
      const url = new URL(response.url());
      if (url.pathname === '/api/expressions/file' && url.searchParams.get('name') === 'face-motion.dfm'
          && response.request().resourceType() === 'fetch') previewResponse = response;
    });
    const response = await page.goto(origin + '/expressions/');
    assert.equal(response.status(), 200);
    await page.waitForFunction(() => document.querySelector('#connection')?.textContent.includes('360 圆屏'));
    assert.equal(await page.locator('.node.semantic').count(), 27);
    await page.locator('#new-project').click();
    await page.waitForFunction(() => document.querySelector('#projects').options.length >= 1);
    await page.waitForFunction(() => !document.querySelector('#upload').disabled);
    await page.locator('#upload').setInputFiles(gif);
    await page.waitForFunction(() => document.querySelector('#assets').options.length === 2);
    const asset = await page.locator('#assets').inputValue();
    assert.ok(asset, 'Uploaded GIF is selected');
    if (isolated) assert.equal(await page.locator('#mirror').isChecked(), false);
    await page.locator('#bind').click();
    await page.waitForFunction(() => document.querySelector('#binding-tag').textContent === '新素材绑定');
    assert.equal(await page.locator('#assets').inputValue(), asset);
    if (isolated) {
      await page.locator('#search').fill('sad');
      await page.locator('.node.semantic[data-semantic="sad"]').click();
      await page.locator('#assets').selectOption(asset);
      await page.locator('#mirror').check();
      const saved = page.waitForResponse(r => r.url().endsWith('/api/expressions/bind') && r.ok());
      await page.locator('#bind').click();
      assert.equal((await (await saved).json()).bindings.sad.mirror, true);
    }

    const started = page.waitForResponse(r => r.url().endsWith('/api/expressions/build') && r.request().method() === 'POST');
    await page.locator('#build').click();
    const active = await completedProject(page, await (await started).json());
    const build = active.build;
    assert.equal(build.status, 'ready');
    assert.equal(build.native.valid, true);
    assert.equal(build.report.canvas, 360);
    const file = name => origin + '/api/expressions/file?' + new URLSearchParams({
      project: active.id, revision: active.revision, name
    });
    const manifest = await (await page.request.get(file('delivery.json'))).json();
    assert.equal(manifest.app_sha256, build.manifest.app_sha256);
    assert.equal(manifest.resource_sha256, build.report.image_sha256);
    await page.waitForFunction(() => document.querySelector('#preview-tag').textContent.includes('已编译资源'));
    await page.locator('#download').waitFor({ state: 'visible' });
    const download = await page.request.get(new URL(await page.locator('#download').getAttribute('href'), origin).href);
    assert.equal(download.status(), 200);
    const archive = await download.body();
    assert.ok(archive.length > 100000);

    let timeline;
    if (isolated) {
      assert.equal(manifest.edits.happy.mirror, false);
      assert.equal(manifest.edits.sad.mirror, true);
      assert.equal(previewResponse?.url(), file('face-motion.dfm'));
      assert.equal(sha256(await previewResponse.body()), build.report.binary_sha256);
      timeline = await verifyPlayback(page, file('face-motion.dfm'), build.report.face_background_curve);
      await page.reload();
      await page.waitForFunction(() => document.querySelector('#preview-tag').textContent.includes('已编译资源'));
      await page.locator('#search').fill('sad');
      await page.locator('.node.semantic[data-semantic="sad"]').click();
      assert.equal(await page.locator('#mirror').isChecked(), true);
    } else {
      await page.screenshot({ path: args[3], fullPage: true });
    }
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    assert.deepEqual(errors, []);
    const result = {
      result: 'passed', uploaded: true, bound_without_selection_loss: true, built: true,
      production_validation: build.native.valid, package_bytes: build.report.package_bytes,
      free_bytes: build.report.partition_free_bytes, download: true, mobile: true, errors,
    };
    if (isolated) {
      result.device_accessed = false;
      result.timeline = timeline;
      result.source_gif_sha256 = sha256(await fs.readFile(gif));
      result.dfm_sha256 = build.report.binary_sha256;
      await fs.writeFile(args[3], JSON.stringify(result, null, 2) + '\n');
      await fs.writeFile(args[4], archive);
    } else {
      await page.screenshot({ path: args[4], fullPage: true });
      console.log(JSON.stringify(result));
    }
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error('Error: ' + (error.stack || error.message));
  process.exitCode = 1;
});
