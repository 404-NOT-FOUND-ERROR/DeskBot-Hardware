'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium,launchOptions} = require('../scripts/browser-runtime.cjs').browserRuntime();

(async()=>{
  const browser = await chromium.launch(launchOptions);
  const file = pathToFileURL(path.join(__dirname,'../artifacts/esp-design/index.html')).href;
  try {
    for(const width of [390,1366]) {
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
      assert.equal(await area.evaluate(e=>e.scrollWidth<=e.clientWidth+1),true);
      assert.deepEqual(errors,[]);
      if(process.env.ULEMII_CAPTURE) await area.screenshot({path:path.join(process.env.ULEMII_CAPTURE,'guide-'+width+'.png')});
      await page.close();
    }
  } finally { await browser.close(); }
  console.log('Ulemii cross-device rehearsal · 390 + 1366 passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
