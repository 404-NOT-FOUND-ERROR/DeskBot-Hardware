// The V2 browser study is separate from the current LVGL layout.
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium, launchOptions} = require('../scripts/browser-runtime.cjs').browserRuntime();
const url = pathToFileURL(path.resolve(__dirname, '../docs/round-ui/index.html')).href;

async function run() {
  const browser = await chromium.launch(launchOptions);
  try {
    const page = await browser.newPage({viewport:{width:1360, height:1480},reducedMotion:'reduce'});
    page.setDefaultTimeout(4500);
    const errors = [];
    page.on('pageerror', e=>errors.push(e.message));
    const el = key => page.locator(key);
    const act = (screen, action) => el('#'+screen+' [data-act="'+action+'"]');
    const drag = async (locator,dx,dy) => {
      const {x,y,width,height}=await locator.boundingBox();
      await page.mouse.move(x+width/2,y+height/2);
      await page.mouse.down();
      await page.mouse.move(x+width/2+dx,y+height/2+dy,{steps:5});
      await page.mouse.up();
    };
    await page.goto(url);
    assert.equal(await el('.face').count(),6);
    for (const r of await el('.glass').evaluateAll(list=>list.map(e=>e.getBoundingClientRect().width))) {
      assert.equal(r,360);
    }
    assert.deepEqual(await el('.face button').evaluateAll(list=>list.filter(b=>{
      const {offsetWidth:w,offsetHeight:h,offsetLeft:x,offsetTop:y}=b;
      return Math.min(w,h)<48 || Math.hypot(x+w/2-180,y+h/2-180)>157;
    }).map(b=>b.dataset.act)),[]);
    await el('#guides').click();
    assert.equal(await el('.guide:visible').count(),6);
    await el('#guides').click();
    await drag(act('timer','duration'),0,-24);
    assert.equal(await act('timer','duration').getAttribute('aria-label'),'27:00');
    await act('timer','run').click();
    assert.ok(await act('timer','mode1').isDisabled());
    await act('timer','run').click();
    assert.match(await act('timer','run').innerText(),/继续/);
    await act('timer','clear').click();
    await act('timer','mode1').click();
    assert.equal(await act('timer','duration').getAttribute('aria-label'),'05:00');
    await el('#finish').click();await act('timer','stop').click();
    await act('alarm','alarm1').click();
    assert.equal(await act('alarm','alarm1').getAttribute('aria-pressed'),'true');
    await act('alarm','toggle').click();
    await act('alarm','mode0').click();
    await drag(act('alarm','mins'),0,-12);
    assert.equal(await act('alarm','alarm1').getAttribute('aria-label'),'12:31');
    assert.equal(await act('alarm','toggle').getAttribute('aria-checked'),'true');
    const gap=await page.evaluate(()=>{
      S.alarms[0].min=1439;S.alarms[1].min=1;refresh('alarm');
      const [a,b]=alarmPositions();
      return (b-a+1440)%1440;
    });
    assert.equal(gap,96);
    await act('alarm','alarm0').click();
    await act('alarm','alarm1').click();
    await act('memo','task0').click();
    assert.match(await el('#memo .face').innerText(),/3 条/);
    await drag(act('memo','task1'),0,-45);
    await act('memo','task2').click({delay:680});
    await act('memo','cancel').click();
    await act('memo','task2').click({delay:680});
    await act('memo','delete').click();
    assert.equal(await act('memo','task2').count(),0);
    await act('woodfish','strike').click();
    assert.equal(await page.evaluate(()=>S.count),129);
    await act('shell','scan').click();await act('shell','archive').click();
    assert.match(await el('#shell .face').innerText(),/52\.1/);
    await act('shell','scan').click();await act('shell','back').click();
    await act('ring','snooze').click();
    assert.match(await el('#ring .face').innerText(),/5 分钟/);
    await act('ring','rerun').click();await act('ring','stop').click();
    await el('#v1').click();
    assert.equal(await el('iframe').count(),5);
    await page.frameLocator('#timer iframe').locator('.dial').waitFor();
    await el('#v2').click();
    await page.goto(url+'?screen=timer&lang=en');
    await page.setViewportSize({width:360,height:360});
    await el('#timer .face').waitFor();
    await drag(act('timer','duration'),90,0);
    await el('#shell .face').waitFor();
    assert.match(await el('#shell .face').innerText(),/Cowboy/);
    await page.goto(url+'?lang=en');
    for(const width of [320,390,810,1024,1400]){
      await page.setViewportSize({width,height:850});
      await page.waitForTimeout(80);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'viewport '+width);
      assert.deepEqual(await el('.face .task, .face .major, .face .pick').evaluateAll(list=>list.filter(n=>n.scrollWidth>n.clientWidth+1).map(n=>n.innerText)),[]);
    }
    assert.deepEqual(errors,[]);
    console.log('Round UI · 6 V2 scenes, V1 gallery, touch, midnight, EN and 5 viewport widths passed.');
  } finally { await browser.close(); }
}
run().catch(e=>{console.error(e);process.exitCode=1});
