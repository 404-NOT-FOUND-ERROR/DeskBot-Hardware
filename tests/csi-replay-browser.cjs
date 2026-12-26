'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium, launchOptions } = require('../scripts/browser-runtime.cjs').browserRuntime();

async function main() {
  const [origin, output] = process.argv.slice(2);
  const browser = await chromium.launch({
    headless: true,
    ...launchOptions,
  });
  const errors = [], mutations = [], checks = [];
  const check = (value, description) => {assert.ok(value, description);checks.push(description);};
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 1000 }, reducedMotion: 'reduce' });
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => {if (request.method() !== 'GET') mutations.push(request.url());});
    await page.goto(origin + '/sensors/csi/');
    await page.waitForSelector('#metrics tr');
    const response = await page.request.get(origin + '/sensors/csi/report.json');
    const data = await response.json();
    check(response.ok() && data.schema === 'deskbot.csi_replay/v1', 'production report route');
    const embedded = await page.locator('#replay-data').textContent();
    assert.deepEqual(JSON.parse(embedded), data);
    checks.push('page and JSON carry the same results');
    check((await page.locator('#summary').innerText()).includes(data.summary.frames.toLocaleString()), 'capture and frame summary');
    check(await page.locator('#metrics tr').count() === 5, 'five methods for the selected layout');
    const counts = row => ['hit','miss','false_alert','clear','unscorable'].map(key => String(row[key]));
    const labels = {near_hand:'手靠近',desk_pass:'走过桌边',crossing:'穿过热点与桌宠之间',pass:'穿行',quiet:'静置',seated:'就坐静止'};
    const desk = data.sessions.findIndex(item => item.id === 'general_desk');
    if (desk >= 0) {
      check(await page.inputValue('#session') === String(desk), 'desk layout first');
      await page.locator('#metrics button').first().click();
      check(await page.inputValue('#method') === 'fixed', 'method comparison controls the replay');
      await page.selectOption('#method','median_local');
      await page.selectOption('#capture','3');
      check((await page.innerText('#verdict')).includes('前后对照覆盖不足') &&
        (await page.innerText('#segments')).includes('0/5'), 'low coverage visible for hand approach');
      await page.selectOption('#capture','7');
      check((await page.innerText('#verdict')).includes('0.6%'), 'borderline desk pass shows peak margin');
    }
    for (let session = 0; session < data.sessions.length; session++) {
      await page.selectOption('#session', String(session));
      const item = data.sessions[session];
      for (const method of Object.keys(item.thresholds)) {
        await page.selectOption('#method', method);
        const name = session + '/' + method;
        const selected = await page.locator('#metrics tr.selected td').allTextContents();
        const stats = item.counts[method];
        assert.deepEqual(selected.slice(1), stats.excluded_from_evaluation === item.records.length
          ? ['固定阈值选取轮'] : counts(stats), name);
        check(selected[0] === await page.locator('#method option:checked').textContent(), 'method and counts ' + name);
        check(await page.isHidden('#sensitivity') === (method === 'fixed'), 'applicable calibration ' + name);
        if (method !== 'fixed') {
          const rotations = await page.locator('#rotations tr').evaluateAll(rows =>
            rows.map(row => [...row.cells].map(cell => cell.textContent)));
          assert.deepEqual(rotations, item.calibration_checks.map(row => {
            const trial = row.methods[method];
            return [String(row.capture_index + 1) + (row.primary ? ' · 原选' : ''),
              ...(trial ? [trial.enter.toFixed(4),...counts(trial.counts)] : ['—','校准覆盖不足'])];
          }), name);
          check(await page.locator('#rotations tr.selected').count() === 1, 'primary and alternate baselines ' + name);
        }
        const cards = await page.locator('#activities .readout').evaluateAll(elements =>
          Object.fromEntries(elements.map(el => [el.querySelector('span').textContent,el.querySelector('strong').textContent])));
        const expected = {};
        for (const [key,group] of Object.entries(item.by_activity[method])) {
          const total = group.hit + group.miss + group.clear + group.false_alert;
          if (total || group.unscorable) expected[labels[key]] = total ? (group.hit + group.false_alert) + ' / ' + total : '—';
        }
        assert.deepEqual(cards,expected,name);
        checks.push('action and control denominators ' + name);
        const field = data.method_config[method].score_field;
        check(await page.innerText('#metric-label') === (field === 'score' ? '相邻谱形变化 P90' : '相邻谱形变化中位数'), 'selected feature ' + name);
        for (const [number,record] of item.records.entries()) {
          await page.selectOption('#capture', String(number));
          const round = name + '/' + number;
          const view = await page.evaluate(() => ({
            interval:document.getElementById('interval').hidden ? null : document.getElementById('interval').textContent,
            scores:[...document.querySelectorAll('#windows tr')].map(row => row.cells[1].textContent),
            segments:[...document.querySelectorAll('#segments .readout')].map(card => card.querySelector('small').textContent)
          }));
          assert.deepEqual(view.scores,record.windows.map(w => w[field] === null ? '—' : w[field].toFixed(4)),round);
          assert.deepEqual(view.segments,Object.values(record.methods[method].segments).map(s => '有效窗口 ' + s.ready + '/' + s.windows),round);
          const {basis,interval_ms} = record.timing;
          check(basis === 'control' ? view.interval === null : view.interval?.includes(interval_ms.map(ms => ms/1000).join('–')),
            'window scores, coverage and interval ' + round);
        }
      }
    }
    await page.locator('#language').click();
    check(await page.locator('h1').innerText() === 'CSI capture replay', 'English switch');
    await page.reload();
    check(await page.locator('h1').innerText() === 'CSI capture replay', 'shared language survives reload');
    const downloadEvent = page.waitForEvent('download');
    await page.locator('#download').click();
    const download = await downloadEvent;
    const downloadPath = await download.path();
    assert.deepEqual(JSON.parse(await fs.readFile(downloadPath, 'utf8')), data);
    checks.push('download contains complete source and window results');
    for (const width of [1360, 390, 320]) {
      await page.setViewportSize({ width, height: 1000 });
      const dimensions = await page.evaluate(() => ({width: innerWidth, scroll: document.documentElement.scrollWidth}));
      check(dimensions.scroll <= dimensions.width + 1, `responsive layout ${width}px`);
    }
    await page.setViewportSize({ width: 1360, height: 1100 });
    await page.locator('#language').click();
    await fs.mkdir(path.dirname(output), { recursive: true });
    await page.screenshot({ path: path.join(path.dirname(output), 'csi-replay.png'), fullPage: true });
    check(errors.length === 0, JSON.stringify(errors));
    check(mutations.length === 0, 'replay issues read-only requests');
    await fs.writeFile(output, JSON.stringify({result:'passed',checks,hardware_accessed:false,errors}, null, 2) + '\n');
    console.log(`CSI replay browser passed · ${checks.length} checks · ${output}`);
  } finally {
    await browser.close();
  }
}

main().catch(error => {console.error(error);process.exitCode = 1;});
