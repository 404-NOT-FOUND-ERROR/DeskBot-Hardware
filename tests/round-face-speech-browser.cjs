// Offline interaction checks. The runtime uses the locally configured Playwright.
const path = require('node:path');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const {chromium,launchOptions} = require('../scripts/browser-runtime.cjs').browserRuntime();
(async()=>{
  const browser=await chromium.launch({...launchOptions,headless:true});
  try {
    const p=await browser.newPage({viewport:{width:1300,height:900}});
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    const link=pathToFileURL(path.resolve(__dirname,'../artifacts/round-face-v2/characters.html'));
    await p.goto(link.href+'#funny');
    await p.waitForSelector('.ready',{timeout:7000});
    assert.equal(await p.inputValue('#semantic'),'funny');
    await p.click('#pause');
    await p.locator('label:has(#notes)').click();
    assert.match(await p.innerText('#cowboy-caption'),/雪茄/);
    await p.locator('label:has(#talk)').click();
    await p.click('#language');
    assert.equal(await p.innerText('label[for=talk]'),'Simulate speech');
    for(let i=0;i<8;i++)await p.click('#frame');
    const changed=await p.evaluate(()=>{
      const stamps=()=>players.map(p=>p.canvas.toDataURL());
      const before=stamps();
      stopSpeech();draw();
      return stamps().map((v,i)=>v!==before[i]);
    });
    assert.deepEqual(changed,[true,true]);
    await p.locator('label:has(#mirror)').click();
    await p.click('#reset');
    assert.equal(await p.isChecked('#talk'),false);
    await p.click('#tour');
    await p.setViewportSize({width:390,height:900});
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390);
    assert.equal(await p.locator('.semantic').count(),29);
    await p.goto(link.href+'?lang=en#angry');
    await p.waitForSelector('.ready',{timeout:7000});
    assert.equal(await p.getAttribute('html','lang'),'en');
    assert.equal(await p.inputValue('#semantic'),'angry');
    assert.equal(await p.innerText('label[for=talk]'),'Simulate speech');
    assert.deepEqual(errors,[]);
    console.log('offline bilingual speech, notes, frame, reset, mirror, tour and mobile checks passed');
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
