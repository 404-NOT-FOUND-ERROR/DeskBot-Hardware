'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');
const {readFileSync} = require('node:fs');
const {usb_trials:trials} = require('../contracts/ulemii-focus.v1.json');
const {pathToFileURL} = require('node:url');
const {chromium,launchOptions} = require('../scripts/browser-runtime.cjs').browserRuntime();

function checkFieldData(root) {
  for (const row of trials.cases) {
    const dir = path.join(root,row.id==='http'?'':row.id);
    const read = name => readFileSync(path.join(dir,name),'utf8').trim();
    const events = read('events.jsonl').split(/\r?\n/).map(line=>JSON.parse(line));
    const result = JSON.parse(read('result.json'));
    const summary = JSON.parse(read('summary.json'));
    assert.equal(summary.source,'usb');
    assert.equal(summary.pause,trials.pause_at);
    assert.equal(summary.starts,row.starts);
    assert.equal(summary.fault?.dropped||'http',row.id);
    assert.ok(summary.same_boot && summary.board_match && summary.boot_and_round_match && summary.expected_firmware);
    assert.deepEqual([row.start_ms,row.pause_ms,row.rejoin_ms],[result.ms.start,result.ms.pauseInApp,result.ms.rejoin]);
    assert.deepEqual(row.remaining_ms,['pause','open','pair'].map(action=>
      events.find(e=>e.phase==='paused'&&e.action===action).remaining_ms));
  }
}

(async()=>{
  if(process.env.ULEMII_USB_DEMO) checkFieldData(process.env.ULEMII_USB_DEMO);
  assert.equal(trials.pause_at,'app');
  assert.deepEqual(trials.cases.map(row=>row.id),['http','outbound','reply']);
  const browser = await chromium.launch(launchOptions);
  const file = pathToFileURL(path.join(__dirname,'../artifacts/esp-design/index.html')).href;
  try {
    for(const width of [320,390,1366]) {
      const page = await browser.newPage({viewport:{width,height:920}});
      const errors = [];
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto(file+'#ulemii-focus');
      const area = page.locator('#ulemii-focus');
      const act = name => area.locator('[data-focus-action="'+name+'"]').click();
      const start = name => area.locator('[data-focus-start="'+name+'"]').click();
      const info = name => area.locator('#uf-'+name).innerText();
      await start('phone');
      assert.equal(await info('body-label'),'专注中');
      await act('link');
      await act('pause');
      assert.equal(await info('phone-label'),'等待读回');
      await act('link');
      await act('retry');
      assert.equal(await info('computer-label'),'已暂停');
      assert.match(await info('stats'),/开始表情 1 次/);
      await act('reopen');
      assert.equal(await info('phone'),await info('body'));
      await act('pair');
      assert.equal(await info('computer-label'),'等待配对');
      await act('pair');
      await act('retry');
      assert.match(await info('event'),/旧配对已撤销/);
      assert.match(await info('stats'),/配对 2.*开始表情 1 次/);
      await act('town');
      await act('resume');
      await act('finish');
      assert.match(await info('town-label'),/25 分钟/);
      await start('computer');
      await act('cancel');
      assert.match(await info('town-label'),/25 分钟/);
      await act('reset');
      await act('talk');
      await start('computer');
      assert.equal(await info('from'),'等待桌宠就绪');
      await act('talk');
      await start('body');
      assert.equal(await info('phone-label'),'专注中');
      assert.match(await info('stats'),/开始表情 0 次/);
      assert.equal(await area.locator('#uf-sources a').count(),8);
      assert.equal(await area.locator('#uf-steps article').count(),5);
      await act('reset');
      const before=await info('stats');
      const otherTitle=await page.locator('#trial-title').textContent();
      for(const row of trials.cases) {
        await area.locator('[data-focus-trial="'+row.id+'"]').click();
        assert.equal(await page.locator('#trial-title').textContent(),otherTitle);
        assert.equal(await area.locator('#uf-trials [aria-pressed=true]').innerText(),row.label);
        assert.equal(await info('story'),row.story);
        const values=await area.locator('#uf-progress small').allTextContents();
        assert.deepEqual(values,row.remaining_ms.map(ms=>ms.toLocaleString('en-US')+' ms'));
        assert.equal(new Set(values).size,1);
        assert.equal(await info('once'),'设备启动计时 1 次');
        assert.ok((await info('latency')).includes(row.start_ms+' ms'));
        assert.equal(await info('stats'),before);
        const href=await area.locator('#uf-trace').getAttribute('href');
        assert.equal(href,'https://github.com/tongmd/ulemii/blob/'+trials.app_revision+
          '/examples/deskbot/demo/usb/'+(row.id==='http'?'':row.id+'/')+'events.jsonl');
        assert.equal(await area.locator('.uf-trial').evaluate(e=>e.scrollWidth<=e.clientWidth+1),true);
      }
      assert.equal(await area.evaluate(e=>e.scrollWidth<=e.clientWidth+1),true);
      assert.deepEqual(errors,[]);
      if(process.env.ULEMII_CAPTURE) await area.screenshot({path:path.join(process.env.ULEMII_CAPTURE,'guide-'+width+'.png')});
      await page.close();
    }
  } finally { await browser.close(); }
  console.log('Ulemii cross-device rehearsal and three desk records · 320 + 390 + 1366 passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
