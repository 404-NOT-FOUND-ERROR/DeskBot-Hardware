'use strict';

const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium, launchOptions } = require('../scripts/browser-runtime.cjs').browserRuntime();

const root = path.resolve(__dirname, '..');
const defaultPreview = path.join(root, 'tmp/agent-development/display-menu-preview/firmware.html');
const previewPath = path.resolve(process.argv[2] || defaultPreview);
const output = path.dirname(previewPath);
const memoOnly = process.argv.includes('--memo-only');
const scenePath = path.join(root, 'firmware/body/main/boards/esp_vocat/display-menu-layout.json');
const python = process.env.DESKBOT_PYTHON || 'python';

function generateVariant(folder) {
  const layout = JSON.parse(fs.readFileSync(scenePath, 'utf8'));
  layout.home.chat_width = 99;
  layout.home.chat_offset_x = 4;
  layout.swipe.min_distance = 36;
  Object.assign(layout.tool_ui.woodfish, { x: 102, y: 96, strike_ms: 420 });
  layout.tool_scenes.woodfish.strike.rect = [104, 96, 160, 140];
  layout.tool_scenes.shell_home.recognition.rect = [130, 267, 100, 48];
  Object.assign(layout.tool_ui.clock, { action_y: 250, action_width: 100 });
  layout.tool_ui.clock.timer.accent = '#8ff5ff';
  Object.assign(layout.tool_ui, { memo_top: 124, memo_height: 144, memo_width: 181, memo: '#ffbb88' });
  // Exercise an edited v7 layout saved before confirmation controls were added.
  delete layout.tool_scenes.memo;
  delete layout.tool_ui.memo_face.confirm_gap;
  delete layout.tool_ui.memo_face.confirm_inset;
  layout.shared.components.pill_button.style.pressed_opacity = 199;
  const scene = path.join(folder, 'layout.json');
  const header = path.join(folder, 'layout.h');
  const preview = path.join(folder, 'index.html');
  fs.writeFileSync(scene, JSON.stringify(layout));
  execFileSync(python, ['firmware/body/scripts/display_menu_layout.py', '--layout', scene, '--output', header], { cwd: root });
  execFileSync(python, ['scripts/dev-module.py', 'display-menu', 'preview', '--layout', scene, '--output', preview], { cwd: root });
  const code = fs.readFileSync(header, 'utf8');
  for (const line of [
    '#define DESKBOT_DISPLAY_HOME_CHAT_WIDTH 99',
    '#define DESKBOT_DISPLAY_HOME_CHAT_OFFSET_X 4',
    '#define DESKBOT_DISPLAY_SWIPE_MIN_DISTANCE 36',
    '#define DESKBOT_TOOL_WOODFISH_X 102',
    '#define DESKBOT_TOOL_WOODFISH_Y 96',
    '#define DESKBOT_TOOL_WOODFISH_STRIKE_MS 420',
    '#define DESKBOT_TOOL_CLOCK_ACTION_Y 250',
    '#define DESKBOT_TOOL_CLOCK_ACTION_WIDTH 100',
    '#define DESKBOT_TOOL_CLOCK_TIMER_ACCENT 0x8ff5ff',
    '#define DESKBOT_TOOL_MEMO_TOP 124',
    '#define DESKBOT_TOOL_MEMO_WIDTH 181',
    '#define DESKBOT_TOOL_MEMO 0xffbb88',
    '#define DESKBOT_TOOL_PILL_PRESSED_OPACITY 199',
  ]) assert.ok(code.includes(line + '\n'), line);
  assert.ok(code.includes('kWoodfishStrike = {104, 96, 160, 140,'));
  assert.ok(code.includes('kShellHomeRecognition = {130, 267, 100, 48,'));
  assert.ok(code.includes('kMemoList = {90, 124, 181, 144,'));
  assert.ok(code.includes('kMemoCancel = {101, 220, 74, 48,'));
  assert.ok(code.includes('kMemoRemove = {185, 220, 74, 48,'));
  assert.ok(code.includes('kReminderDismiss = {76, 250, 100, 48,'));
  return preview;
}

async function run(browser, variantFolder) {
  const page = await browser.newPage({ viewport: { width: 1200, height: 820 }, timezoneId: 'UTC' });
  const checks = [];
  const errors = [];
  let clockInstalled = false;
  page.on('pageerror', error => errors.push(error.message));
  await page.addInitScript(() => {
    addEventListener('pointerdown', event => { window.previewPointerId = event.pointerId; }, true);
    const context = CanvasRenderingContext2D.prototype;
    const { beginPath, roundRect, fill } = context;
    context.beginPath = function(...args) {
      this.previewPillRect = null;
      return beginPath.apply(this, args);
    };
    context.roundRect = function(x, y, w, h, ...args) {
      this.previewPillRect = { x, y, w, h };
      return roundRect.call(this, x, y, w, h, ...args);
    };
    context.fill = function(...args) {
      if (this.canvas.id === 'scene' && this.previewPillRect) {
        const fills = window.previewPillFills ||= [];
        fills.push({ ...this.previewPillRect, alpha: this.globalAlpha });
        if (fills.length > 100) fills.shift();
      }
      return fill.apply(this, args);
    };
  });

  async function load(file) {
    await page.goto(pathToFileURL(file).href);
    await page.waitForSelector('#scene[data-page="DUMMY"]', { timeout: 10000 });
  }

  async function equals(selector, expected, label) {
    assert.equal(await page.locator(selector).textContent(), expected, label);
    checks.push(label);
  }

  async function onPage(expected, label) {
    assert.equal(await page.locator('#scene').getAttribute('data-page'), expected, label);
    checks.push(label);
  }

  async function touch(from, to = from, { cancel = false, hold = 0 } = {}) {
    const bounds = await page.locator('#scene').boundingBox();
    const x = px => bounds.x + (px + 0.5) * bounds.width / 360;
    const y = px => bounds.y + (px + 0.5) * bounds.height / 360;
    await page.mouse.move(x(from[0]), y(from[1]));
    await page.mouse.down();
    if (hold) await page.waitForTimeout(hold);
    if (to !== from) await page.mouse.move(x(to[0]), y(to[1]));
    if (cancel) {
      await page.locator('#scene').evaluate(canvas => {
        canvas.dispatchEvent(new PointerEvent('pointercancel', { pointerId: window.previewPointerId }));
      });
    }
    await page.mouse.up();
  }

  async function drawing() {
    await page.clock.runFor(50);
    return page.evaluate(() => window.previewDrawing);
  }

  async function verifyButtonPress(point, rect, opacity, label) {
    const canvas = page.locator('#scene');
    const bounds = await canvas.boundingBox();
    const x = bounds.x + (point[0] + 0.5) * bounds.width / 360;
    const y = bounds.y + (point[1] + 0.5) * bounds.height / 360;
    await page.mouse.move(x, y);
    await page.mouse.down();
    async function lastFill() {
      if (clockInstalled) await page.clock.runFor(50);
      else await page.waitForTimeout(50);
      return page.evaluate(([x, y, w, h]) => window.previewPillFills.filter(fill =>
        fill.x === x + .5 && fill.y === y + .5 && fill.w === w - 1 && fill.h === h - 1).at(-1), rect);
    }
    const pressed = await lastFill();
    assert.ok(pressed && Math.abs(pressed.alpha - opacity / 255) < 1e-6, label);
    await canvas.evaluate(element => element.dispatchEvent(
      new PointerEvent('pointercancel', { pointerId: window.previewPointerId })));
    await page.mouse.up();
    assert.equal((await lastFill()).alpha, 1, label + ' restores after cancellation');
    checks.push(label);
  }

  async function verifyMemo() {
    const forward = () => touch([29, 180], [75, 180]);
    const memoCanvas = page.locator('#scene');
    async function save(text, expected) {
      await page.locator('#memo-input').fill(text);
      await page.locator('#memo-scenario button').click();
      await equals('#status', expected, 'simulated voice save result');
    }

    await load(previewPath);
    await forward();
    await onPage('MUYU', 'home opens the wooden fish first');
    await forward();
    await onPage('MEMO', 'memo follows the wooden fish');
    await equals('#memo-position', '0 / 0', 'empty list');
    await memoCanvas.screenshot({ path: path.join(output, 'memo-empty.png') });
    await save(' 　', '请输入一条短笔记');
    await save('汉'.repeat(43), '笔记最多 128 字节');
    await save(' 周六带充电线 ', '已保存');
    await save('周六带充电线', '这条笔记已保存');
    for (let i = 2; i <= 8; i++) await save('任务 ' + i, '已保存');
    await save('第九条', '备忘录已满');
    await equals('#memo-position', '8 / 8', 'full list preserves all pending tasks');
    await memoCanvas.screenshot({ path: path.join(output, 'memo-full.png') });

    await touch([180, 180], [180, 119]);
    assert.ok(Number(await memoCanvas.getAttribute('data-memo-scroll')) > 0);
    await onPage('MEMO', 'scrolling the list keeps the page open');
    await touch([180, 285], [180, 119]);
    await touch([180, 279]);
    await equals('#status', '已完成', 'tap completes the oldest row');
    await equals('#memo-position', '7 / 8', 'completion updates the pending count');
    await touch([180, 279]);
    await equals('#status', '已撤销完成', 'tap again restores a completed row');
    await touch([180, 279]);
    await touch([180, 231]);
    await equals('#memo-position', '6 / 8', 'two rows are completed');
    await save('第九条', '已保存');
    const list = await page.locator('#memo-note').textContent();
    assert.ok(list.startsWith('○ 第九条'));
    assert.ok(list.endsWith('✓ 任务 2'));
    assert.ok(!list.includes('周六带充电线'));
    checks.push('full list evicts the oldest completed item and retains the newer one');
    await equals('#memo-change', '已替换「周六带充电线」', 'the receipt identifies the exact discarded item');
    await touch([180, 279], [180, 279], { hold: 440 });
    await equals('#status', '删除这条备忘录？', 'holding a completed row opens confirmation');
    await verifyButtonPress([120, 280], [75, 256, 100, 48], 178,
      'memo confirmation uses the shared pressed opacity');
    await memoCanvas.screenshot({ path: path.join(output, 'memo-delete.png') });
    await touch([120, 280]);
    await equals('#memo-position', '7 / 8', 'cancel preserves the task');
    await touch([180, 279], [180, 279], { hold: 440 });
    await touch([235, 280]);
    await equals('#memo-position', '7 / 7', 'confirm removes the selected task');
    await equals('#status', '已删除', 'deletion reports its own result');
    await page.locator('#memo-fault').selectOption('1');
    await save('要带雨伞', '备忘录存储空间不足');
    await equals('#memo-position', '7 / 7', 'out of space retains all seven notes');
    assert.equal(await page.locator('#memo-fault').inputValue(), '0');
    await page.locator('#memo-reboot').click();
    await equals('#memo-position', '7 / 7', 'reboot sees deletion and discards the failed write');
    await page.locator('#memo-fault').selectOption('2');
    await save('要带雨伞', '保存结果待确认，请模拟重启后查看');
    await equals('#memo-position', '待读回', 'unknown result has no misleading empty count');
    assert.ok(await page.locator('#memo-scenario button').isDisabled());
    await page.locator('#memo-reboot').click();
    await equals('#memo-position', '8 / 8', 'late commit recovered after restart');
    assert.match(await page.locator('#memo-note').textContent(), /^○ 要带雨伞/);
    await save('要带雨伞', '这条笔记已保存');
    await equals('#memo-count', '模拟存储 · 本次开机提交 0 次', 'duplicate performs no write');
    await touch([180, 135]);
    await equals('#memo-position', '7 / 8', 'complete the recovered row');
    await touch([180, 180], [180, 119]);
    await touch([180, 285], [180, 119]);
    await touch([180, 279], [180, 279], { hold: 440 });
    await equals('#memo-note', '要带雨伞', 'hold the completed row');
    await save('替换已选行', '已保存');
    assert.match(await page.locator('#memo-note').textContent(), /^○ 替换已选行/);
    assert.doesNotMatch(await page.locator('#memo-note').textContent(), /要带雨伞/);
    checks.push('a replaced row clears its deletion confirmation');

    await load(generateVariant(variantFolder));
    await forward();
    await forward();
    await save('检查列表位置', '已保存');
    await touch([180, 115]);
    await equals('#memo-position', '1 / 1', 'old row location is outside the moved list');
    await touch([89, 127]);
    await equals('#memo-position', '1 / 1', 'one pixel before the odd-width list is outside the row');
    await touch([90, 127]);
    await equals('#memo-position', '0 / 1', 'the first pixel of the generated list completes the row');
    await touch([180, 127], [180, 127], { hold: 440 });
    await equals('#memo-note', '检查列表位置', 'long press opens the narrow confirmation view');
    await verifyButtonPress([110, 230], [101, 220, 74, 48], 199,
      'edited shared opacity follows the relocated memo confirmation');
    await touch([125, 280]);
    await equals('#memo-note', '检查列表位置', 'old cancel control no longer closes confirmation');
    await touch([235, 280]);
    await equals('#memo-position', '0 / 1', 'old delete control leaves the note intact');
    await touch([180, 220]);
    await equals('#memo-note', '检查列表位置', 'the gap between controls leaves confirmation open');
    await touch([101, 220]);
    await equals('#status', '已取消', 'first pixel of the relocated cancel control preserves the note');
    await touch([180, 127], [180, 127], { hold: 440 });
    await touch([259, 220]);
    await equals('#memo-position', '0 / 1', 'one pixel after the delete control leaves the note intact');
    await touch([258, 220]);
    await equals('#memo-position', '0 / 0', 'last pixel of the relocated delete control removes the note');
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    checks.push('memo preview fits a narrow viewport');
  }

  if (memoOnly) {
    await verifyMemo();
    assert.deepEqual(errors, []);
    await page.close();
    return checks;
  }

  await load(previewPath);
  await equals('#dimensions', '360 × 360', 'firmware board dimensions');
  await equals('#muyu-hit', '162 × 150 px', 'fixed wooden-fish touch area');
  await touch([129, 180]);
  await equals('#chat', '待机', 'pixel before chat area');
  await touch([130, 180]);
  await equals('#chat', '对话中', 'first chat pixel');
  await touch([229, 180]);
  await equals('#chat', '待机', 'last chat pixel');
  await touch([230, 180]);
  await equals('#chat', '待机', 'pixel after chat area');
  await touch([180, 180], [210, 210]);
  await equals('#chat', '待机', 'diagonal drag does not toggle chat');
  await touch([29, 180], [58, 180]);
  await onPage('DUMMY', '29 pixel displacement rejected');
  await touch([30, 180], [60, 180]);
  await onPage('DUMMY', 'left-edge depth boundary');
  await touch([330, 180], [300, 180]);
  await onPage('DUMMY', 'right-edge depth boundary');
  await touch([29, 231], [59, 231]);
  await onPage('DUMMY', 'start outside central band');
  await touch([29, 230], [59, 230]);
  await onPage('MUYU', '30 pixel displacement at the inclusive band boundary');
  await touch([99, 90]);
  await touch([98, 220]);
  await touch([261, 220]);
  await touch([260, 241]);
  await equals('#count', '0', 'outside four edges of the wooden-fish button');
  await touch([99, 91]);
  await equals('#count', '1', 'first pixel of the wooden-fish button');
  await touch([260, 240]);
  await equals('#count', '2', 'last pixel of the wooden-fish button during animation');
  await touch([180, 169], [191, 169]);
  await equals('#count', '2', 'drag inside the artwork does not strike');
  for (let index = 0; index < 51; index += 1) await touch([180, 169]);
  await equals('#count', '53', 'repeated strikes keep counting beyond 50');
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(output, 'muyu-preview.png') });
  await touch([331, 180], [301, 180]);
  await onPage('DUMMY', 'opposite edge gesture returns to home');
  await load(previewPath);
  await equals('#count', '53', 'wooden-fish count survives a preview reload');
  await page.screenshot({ path: path.join(output, 'home-preview.png') });
  await touch([180, 0], [180, 30]);
  await onPage('SHELL', 'top-edge reverse navigation opens the new role page');
  await page.locator('#scene').screenshot({ path: path.join(output, 'shell-preview.png') });
  await touch([180, 292]);
  assert.equal(await page.locator('#scene').getAttribute('data-shell-view'), 'recognition');
  await page.locator('#scene').screenshot({ path: path.join(output, 'shell-recognition-preview.png') });
  await touch([235, 285]);
  assert.equal(await page.locator('#scene').getAttribute('data-shell-view'), 'archive');
  await page.locator('#scene').screenshot({ path: path.join(output, 'shell-archive-preview.png') });
  await touch([180, 285]);
  assert.equal(await page.locator('#scene').getAttribute('data-shell-view'), 'recognition');
  await touch([125, 285]);
  assert.equal(await page.locator('#scene').getAttribute('data-shell-view'), 'identity');
  checks.push('shell identification and archive open and return with the base disconnected');
  await touch([180, 0], [180, 30]);
  await onPage('POMODORO', 'role page leads back to the timer');
  await touch([180, 0], [180, 30]);
  await onPage('SLEEP', 'sleep stays in the firmware page cycle');
  await touch([180, 359], [180, 329]);
  await onPage('POMODORO', 'bottom-edge forward navigation');
  await page.locator('#home').click();
  await onPage('DUMMY', 'preview return shortcut');

  const timerTime = new Date('2026-12-07T07:59:00Z');
  await page.addInitScript(() => {
    addEventListener('pointerdown', event => { window.previewPointerId = event.pointerId; }, true);
    const context = CanvasRenderingContext2D.prototype;
    const { fillRect, fillText, drawImage, arc } = context;
    context.fillRect = function(x, y, w, h) {
      if (this.canvas.id === 'scene' && x === 0 && y === 0 && w === 360 && h === 360) {
        window.previewDrawing = { text: [], images: [], arcs: [] };
      }
      return fillRect.call(this, x, y, w, h);
    };
    context.fillText = function(value, x, y, ...rest) {
      if (this.canvas.id === 'scene') {
        const metrics = this.measureText(value);
        window.previewDrawing.text.push({ value, x, y, left: x - metrics.actualBoundingBoxLeft,
          right: x + metrics.actualBoundingBoxRight, top: y - metrics.actualBoundingBoxAscent,
          bottom: y + metrics.actualBoundingBoxDescent });
      }
      return fillText.call(this, value, x, y, ...rest);
    };
    context.drawImage = function(source, ...coordinates) {
      if (this.canvas.id === 'scene') {
        const box = coordinates.length === 8 ? coordinates.slice(4) :
          coordinates.length === 4 ? coordinates : [...coordinates, source.width, source.height];
        window.previewDrawing.images.push(box);
      }
      return drawImage.call(this, source, ...coordinates);
    };
    context.arc = function(x, y, radius, start, end, ...rest) {
      if (this.canvas.id === 'scene') window.previewDrawing.arcs.push({ x, y, radius });
      return arc.call(this, x, y, radius, start, end, ...rest);
    };
  });
  await page.clock.install({ time: timerTime });
  clockInstalled = true;
  await page.clock.pauseAt(new Date(timerTime.getTime() + 1000));
  await load(previewPath);
  await page.locator('#charging').check();
  let frame = await drawing();
  assert.ok(frame.text.some(item => item.value === '07:59' && item.y === 60));
  assert.ok(frame.text.some(item => item.value === '74' && item.x === 78));
  assert.deepEqual(frame.images.slice(-2), [[62, 38, 36, 36], [100, 48, 16, 16]]);
  checks.push('standby clock, battery and charging icon follow the packaged GFX layout');
  for (const level of ['0', '100']) {
    await page.locator('#battery-level').fill(level);
    frame = await drawing();
    const number = frame.text.find(item => item.value === level);
    assert.ok(number && number.left >= 67 && number.right <= 91 && number.top >= 49 && number.bottom <= 64,
              'digits stay inside the battery outline at ' + level);
    assert.equal(frame.images.some(([x,y]) => x === 100 && y === 48), level !== '100');
  }
  await page.locator('#battery-unknown').check();
  frame = await drawing();
  assert.ok(frame.text.some(item => item.value === '--'));
  assert.ok(!frame.images.some(([x,y]) => (x === 62 && y === 38) || (x === 100 && y === 48)));
  await page.locator('#battery-unknown').uncheck();
  frame = await drawing();
  assert.ok(frame.text.some(item => item.value === '100'));
  assert.deepEqual(frame.images.at(-1), [62, 38, 36, 36]);
  await page.locator('#battery-level').fill('74');
  frame = await drawing();
  assert.deepEqual(frame.images.slice(-2), [[62, 38, 36, 36], [100, 48, 16, 16]]);
  checks.push('empty, full, unavailable and restored battery states are distinct');
  await touch([180, 180]);
  frame = await drawing();
  assert.deepEqual(frame.images.slice(-2), [[130, 25, 100, 46], [65, 38, 30, 30]]);
  assert.deepEqual(frame.text, []);
  checks.push('home tap switches from the status bar to the listening animation and mic');
  await page.screenshot({ path: path.join(output, 'listening-preview.png') });
  for (const [mode, content] of [
    ['caption', '你好呀，今天过得怎么样？'],
    ['notification', '网络已连接'],
    ['wifi_setup', '手机连接热点 Xiaozhi-XXXX，浏览器访问 192.168.4.1'],
  ]) {
    await page.locator('#home-mode').selectOption(mode);
    frame = await drawing();
    assert.ok(frame.text.some(item => item.value === content && item.y === 60));
    assert.deepEqual(frame.images.at(-1), [65, 38, 30, 30]);
    checks.push(mode + ' text uses the packaged toast label and status icon');
  }
  await page.locator('#home-mode').selectOption('standby');
  await touch([180, 0], [180, 30]);
  await touch([180, 0], [180, 30]);
  await equals('#pomodoro-status', '25:00 · 待机', 'focus starts at the saved default');
  const timerFrame = await drawing();
  assert.ok(timerFrame.text.some(item => item.value === '25' && item.x === 130 && item.y === 148));
  assert.ok(timerFrame.text.some(item => item.value === ':' && item.x === 180 && item.y === 148));
  assert.ok(timerFrame.text.some(item => item.value === '开始' && item.x === 189 && item.y === 266));
  checks.push('timer uses the shared readout columns and action row');
  await page.locator('#scene').screenshot({ path: path.join(output, 'pomodoro-preview.png') });
  await touch([180, 145], [180, 133]);
  await equals('#pomodoro-status', '26:00 · 待机', 'vertical adjustment saves one minute');
  await touch([224, 218]);
  await equals('#pomodoro-status', '05:00 · 待机', 'rest has a separate preset');
  await touch([180, 145], [180, 115], { cancel: true });
  await equals('#pomodoro-status', '05:00 · 待机', 'cancelled contact restores the preset');
  await touch([80, 60], [180, 340]);
  await equals('#pomodoro-status', '60:00 · 待机', 'ring reaches the full sixty-minute scale');
  await touch([180, 36]);
  await equals('#pomodoro-status', '01:00 · 待机', 'ring can select one minute');
  await touch([136, 218]);
  await equals('#pomodoro-status', '26:00 · 待机', 'rest adjustment leaves focus intact');
  await touch([224, 218]);
  await touch([127, 242]);
  await equals('#pomodoro-status', '01:00 · 待机', 'pixel outside the action leaves the timer ready');
  await touch([128, 242]);
  await equals('#pomodoro-status', '01:00 · 进行中', 'first action pixel starts the countdown');
  await touch([136, 218]);
  await equals('#pomodoro-status', '01:00 · 进行中', 'mode buttons are locked while running');
  await touch([180, 266]);
  await page.clock.runFor(1000);
  await equals('#pomodoro-status', '01:00 · 已暂停', 'paused countdown stays fixed');
  await touch([264, 266]);
  await equals('#pomodoro-status', '01:00 · 待机', 'reset returns to the selected preset');
  await touch([180, 266]);
  await page.locator('#home').click();
  await page.clock.runFor(1000);
  await touch([180, 0], [180, 30]);
  await touch([180, 0], [180, 30]);
  await equals('#pomodoro-status', '00:59 · 进行中', 'timer advances on the home page');
  await page.locator('#home').click();
  await page.clock.fastForward(59000);
  await onPage('TIME_UP', 'background timer opens its reminder');
  await equals('#reminder-origin', '番茄钟', 'reminder identifies the timer');
  await equals('#pomodoro-status', '00:00 · 本轮完成', 'completion holds the zero state');
  await touch([29, 180], [59, 180]);
  await onPage('TIME_UP', 'reminders stay outside the swipe cycle');
  await touch([236, 266]);
  await onPage('DUMMY', 'timer snooze closes the reminder');
  await touch([180, 0], [180, 30]);
  await touch([180, 0], [180, 30]);
  await equals('#pomodoro-status', '05:00 · 进行中', 'snooze starts a five-minute timer');
  await touch([264, 266]);

  await load(previewPath);
  const forward = () => touch([29, 180], [59, 180]);
  await forward();
  await forward();
  await forward();
  await onPage('SLEEP', 'alarm is reached in the existing screen order');
  await equals('#sleep-status', '08:00 · 已关闭', 'an unconfigured device has no active daily alarm');
  await equals('#sleep-mode', '1 / 2 · 每天', 'first alarm exposes the daily mode');
  const markerPositions = async () => {
    const { arcs } = await drawing();
    return arcs.filter(({ radius }) => radius === 5.5 || radius === 4).map(({ x, y }) => [x, y]);
  };
  const atTime = minute => {
    const angle = minute * Math.PI / 720;
    return [180 + Math.round(164 * Math.sin(angle)), 180 - Math.round(164 * Math.cos(angle))];
  };
  assert.deepEqual(await markerPositions(), [atTime(480), atTime(750)]);
  checks.push('08:00 and 12:30 markers are centered on the outer track at their 24-hour angles');
  await touch(atTime(750));
  await equals('#sleep-mode', '2 / 2 · 单次', 'second alarm can be selected on its visible outer marker');
  await touch(atTime(480));
  await equals('#sleep-mode', '1 / 2 · 每天', 'first alarm can be selected on its visible outer marker');
  await touch([130, 138], [130, 126], { cancel: true });
  await equals('#sleep-status', '08:00 · 已关闭', 'interrupted hour edit restores the existing time');
  await touch([130, 138], [130, 126]);
  await equals('#sleep-status', '09:00 · 已关闭', 'changing the time leaves the alarm disabled');
  await touch([230, 138], [230, 150]);
  await equals('#sleep-status', '09:59 · 已关闭', 'minutes wrap without changing the hour');
  assert.deepEqual(await markerPositions(), [atTime(599), atTime(750)]);
  checks.push('outer marker keeps minute precision when the time is edited');
  await touch([230, 138], [230, 126]);
  await touch([180, 266]);
  await equals('#sleep-status', '09:00 · 已开启', 'first record is explicitly enabled');
  await drawing();
  await page.locator('#scene').screenshot({ path: path.join(output, 'sleep-preview.png') });
  await touch([163, 326]);
  await equals('#sleep-mode', '2 / 2 · 单次', 'outer point selects second record');
  await equals('#sleep-status', '12:30 · 已关闭', 'second record keeps its own time and switch');
  await touch([130, 138], [130, 174]);
  await touch([230, 138]);
  await touch([180, 36]);
  await equals('#sleep-status', '09:00 · 已关闭', 'ring adjusts the selected minute field');
  await page.clock.setSystemTime(new Date('2026-12-07T08:59:00Z'));
  await touch([180, 266]);
  assert.deepEqual(await markerPositions(), [atTime(540 - 48), atTime(540 + 48)]);
  checks.push('coincident markers spread symmetrically along the outer track');
  await touch([303, 260]);
  await equals('#sleep-mode', '1 / 2 · 每天', 'coincident alarms keep the first point selectable');
  await touch([260, 303]);
  await equals('#sleep-mode', '2 / 2 · 单次', 'coincident alarms keep the second point selectable');
  await page.locator('#home').click();
  await page.clock.setSystemTime(new Date('2026-12-07T09:00:00Z'));
  await page.clock.runFor(300);
  await onPage('TIME_UP', 'alarms ring from the home page');
  await equals('#reminder-origin', '闹钟 1 · 09:00', 'simultaneous arrivals are shown in record order');
  const alarmFrame = await drawing();
  assert.ok(alarmFrame.text.some(item => item.value === '09' && item.x === 130 && item.y === 148));
  assert.ok(alarmFrame.text.some(item => item.value === '停止' && item.x === 124 && item.y === 266));
  checks.push('alarm and timer share the readout and action anchors');
  await page.locator('#scene').screenshot({ path: path.join(output, 'sleep-reminder-preview.png') });
  await touch([124, 266]);
  await equals('#reminder-origin', '闹钟 2 · 09:00', 'stop exposes the next due record');
  await touch([236, 266]);
  await onPage('DUMMY', 'snooze dismisses the active alarm');
  await page.clock.fastForward(300000);
  await equals('#reminder-origin', '稍后提醒 · 09:05', 'one-time alarm can snooze after its schedule is consumed');
  await touch([124, 266]);
  await onPage('DUMMY', 'stopping the snoozed alarm returns to the home page');
  await forward();
  await forward();
  await forward();
  await equals('#sleep-status', '09:00 · 已关闭', 'snooze leaves the original one-time record disabled');
  await touch([303, 260]);
  await equals('#sleep-status', '09:00 · 已开启', 'the original daily schedule stays armed');
  await touch([180, 266]);
  await touch([130, 138], [130, 258]);
  await touch([230, 138], [230, 150]);
  await equals('#sleep-status', '23:59 · 已关闭', 'first alarm can be moved just before midnight');
  await touch(atTime(540));
  await touch([130, 138], [130, 246]);
  await equals('#sleep-status', '00:00 · 已关闭', 'second alarm can be moved to midnight');
  const midnightMarkers = [atTime(1439 - 47.5), atTime(47.5)];
  assert.deepEqual(await markerPositions(), midnightMarkers);
  checks.push('markers keep their order and stay on the track across midnight');
  await touch(midnightMarkers[0]);
  await equals('#sleep-status', '23:59 · 已关闭', 'near-midnight first marker stays selectable');
  await touch(midnightMarkers[1]);
  await equals('#sleep-status', '00:00 · 已关闭', 'near-midnight second marker stays selectable');
  await touch(midnightMarkers[1], [midnightMarkers[1][0], midnightMarkers[1][1] + 40]);
  await onPage('MEMO', 'an edge swipe starting at a midnight marker still navigates');

  await load(generateVariant(variantFolder));
  await equals('#home-size', '99 × 100 px', 'edited scene feeds the preview and generated header');
  await touch([134, 180]);
  await equals('#chat', '待机', 'odd-size hit box uses LVGL center rounding');
  await touch([135, 180]);
  await equals('#chat', '对话中', 'edited home region starts at the new boundary');
  await touch([29, 180], [64, 180]);
  await onPage('DUMMY', 'edited swipe threshold rejects shorter drag');
  await touch([29, 180], [65, 180]);
  await onPage('MUYU', 'edited swipe threshold accepts new boundary');
  await touch([104, 95]);
  await equals('#count', '53', 'edited fish position rejects the old boundary');
  await touch([104, 96]);
  await equals('#count', '54', 'edited fish position accepts the new boundary');
  await touch([104, 96]);
  await equals('#count', '55', 'the hit area remains fixed during the strike');
  await page.locator('#home').click();
  await equals('#chat', '对话中', 'menu navigation preserves simulated chat state');
  await touch([180, 0], [180, 36]);
  await onPage('SHELL', 'shape page is listed for the revised layout');
  await touch([129, 267]);
  assert.equal(await page.locator('#scene').getAttribute('data-shell-view'), 'identity');
  await touch([130, 267]);
  assert.equal(await page.locator('#scene').getAttribute('data-shell-view'), 'recognition');
  await touch([125, 280]);
  assert.equal(await page.locator('#scene').getAttribute('data-shell-view'), 'identity');
  checks.push('direct scene object edits move firmware geometry and preview event boundaries together');
  await touch([180, 0], [180, 36]);
  await onPage('POMODORO', 'Pomodoro still opens after editing the scene');
  await touch([180, 249]);
  await equals('#pomodoro-status', '25:00 · 待机', 'old action coordinate is outside the relocated control');
  await verifyButtonPress([180, 250], [130, 257, 100, 34], 199,
    'edited shared opacity reaches the timer through its full generated touch area');
  await equals('#pomodoro-status', '25:00 · 待机', 'cancelled shared button keeps the timer ready');
  await touch([180, 250]);
  await equals('#pomodoro-status', '25:00 · 进行中', 'new action coordinate starts countdown');
  await page.locator('#show-bounds').check();
  const movedTimerFrame = await drawing();
  assert.ok(movedTimerFrame.text.some(item => item.value === '暂停' && item.x === 189 && item.y === 274));
  checks.push('the preview renders the moved action at the generated coordinate');
  await page.locator('#scene').screenshot({ path: path.join(output, 'pomodoro-layout-variant.png') });
  await touch([180, 0], [180, 36]);
  await onPage('SLEEP', 'edited layout reaches the alarm in the same order');
  await page.clock.fastForward(25 * 60_000);
  await onPage('TIME_UP', 'the edited timer reaches its reminder while on another page');
  await equals('#reminder-origin', '番茄钟', 'the relocated stop control belongs to the timer reminder');
  await touch([126, 249]);
  await onPage('TIME_UP', 'the old stop center leaves the relocated timer reminder open');
  const movedReminderFrame = await drawing();
  assert.ok(movedReminderFrame.text.some(item => item.value === '停止' && item.x === 126 && item.y === 274));
  checks.push('the timer reminder draws stop at the generated diagnostic touch point');
  await touch([126, 250]);
  await onPage('DUMMY', 'the generated diagnostic touch point stops the timer reminder');
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  checks.push('no horizontal overflow on a narrow viewport');
  assert.deepEqual(errors, []);
  checks.push('no browser exceptions');
  await page.close();
  return checks;
}

async function verifyCupSample(browser, checks) {
  const file = execFileSync(python, ['scripts/dev-feature.py', 'sip-counter', 'preview'],
    {cwd: root, encoding: 'utf8'}).trim();
  const tab = await browser.newPage({viewport: {width: 1200, height: 820}});
  const errors = [];
  tab.on('pageerror', error => errors.push(error.message));
  try {
    await tab.goto(pathToFileURL(file).href);
    const screen = tab.locator('#scene');
    const at = id => tab.locator('#scene[data-page="' + id + '"]').waitFor({timeout: 10000});
    await at('SIP');
    const layout = await tab.locator('#scene-data').evaluate(node => JSON.parse(node.textContent).layout);
    const {sip, woodfish} = layout.compiled_scenes;
    const {width, height} = layout.screen;
    const box = await screen.boundingBox();
    const point = (x, y) => [box.x + x * box.width / width, box.y + y * box.height / height];
    const center = ({rect: [x, y, w, h]}) => point(x + w/2, y + h/2);
    const tap = spec => tab.mouse.click(...center(spec));
    const counts = async (cups, strikes, message) => {
      assert.equal(await tab.locator('#cup-count').textContent(), String(cups), message);
      assert.equal(await tab.locator('#count').textContent(), String(strikes), message);
      checks.push(message);
    };
    const move = async direction => {
      const [start, end] = direction === 'next' ? [14, 108] : [346, 252];
      await tab.mouse.move(...point(start, height/2));
      await tab.mouse.down();
      await tab.mouse.move(...point(end, height/2), {steps: 4});
      await tab.mouse.up();
    };
    await move('back');
    await at('SHELL');
    await move('next');
    await at('SIP');
    await counts(0, 0, 'the sample follows the shell workbench in the swipe cycle');
    await tap(sip.add);
    await tap(sip.add);
    await tap(sip.undo);
    await counts(1, 0, 'two cups minus one leave fish strikes untouched');
    const [x, y] = center(sip.add);
    await tab.mouse.move(x, y);
    await tab.mouse.down();
    await tab.mouse.move(x + (layout.tool_ui.sip.tap_slop + 10) * box.width / width, y);
    await tab.mouse.move(x, y);
    await tab.mouse.up();
    await counts(1, 0, 'moving out of tolerance and back cancels the whole press');
    await screen.evaluate(node => node.addEventListener('pointerdown', e => {
      node.dataset.cupPointer = String(e.pointerId);
    }, {once: true}));
    await tab.mouse.down();
    await screen.evaluate(node => node.dispatchEvent(new PointerEvent('pointercancel',
      {pointerId: Number(node.dataset.cupPointer)})));
    await tab.mouse.up();
    await counts(1, 0, 'cancelled contact keeps the cup count');
    await move('next');
    await at('DUMMY');
    await move('next');
    await at('MUYU');
    await tap(woodfish.strike);
    await counts(1, 1, 'an actual woodfish strike leaves the cups unchanged');
    await move('back');
    await at('DUMMY');
    await move('back');
    await at('SIP');
    await counts(1, 1, 'edge swipes leave and re-enter the sample without changing either count');
    await tap(sip.add);
    await tab.reload();
    await at('SIP');
    await counts(2, 1, 'a fresh preview restores two separate counters');
    await screen.screenshot({path: path.join(output, 'sip-counter.png')});
    assert.deepEqual(errors, []);
  } finally {
    await tab.close();
  }
}

async function main() {
  const variantFolder = fs.mkdtempSync(path.join(output, 'layout-delta-'));
  const files = ['layout.json', 'layout.h', 'index.html'];
  let browser;
  try {
    browser = await chromium.launch({ headless: true, ...launchOptions });
    const checks = await run(browser, variantFolder);
    if (!memoOnly) await verifyCupSample(browser, checks);
    fs.writeFileSync(path.join(output, 'browser-results.json'),
      JSON.stringify({ result: 'passed', checks, device_accessed: false }, null, 2));
    console.log('Passed ' + checks.length + ' browser checks');
  } finally {
    if (browser) await browser.close();
    for (const file of files) fs.rmSync(path.join(variantFolder, file), { force: true });
    fs.rmdirSync(variantFolder);
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
