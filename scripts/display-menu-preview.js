'use strict';

(() => {
  const get = id => document.getElementById(id);
  const canvas = get('scene');
  const ctx = canvas.getContext('2d');
  const overlay = get('show-bounds');
  const directions = { right: 1, up: 1, left: -1, down: -1 };
  const arrows = { right: '→', up: '↑', left: '←', down: '↓' };

  function imageFrom(encoded) {
    const image = new Image();
    image.src = 'data:image/png;base64,' + encoded;
    return image.decode().then(() => image);
  }

  async function decodeImages(images) {
    const entries = await Promise.all(Object.entries(images).map(async ([name, data]) => [name, await imageFrom(data)]));
    return Object.fromEntries(entries);
  }

  async function start() {
    const {
      layout, menu_images: menuImages, home_assets: homeAssets, sound,
      role_id: roleId, start_page: startPage, memo_background: memoImage, memo_wasm: memoWasm,
      clock_backgrounds: clockImages, tools_wasm: toolsWasm,
    } = JSON.parse(get('scene-data').textContent);
    const { width, height } = layout.screen;
    const theme = layout.tool_ui;
    const samples = layout.sample_pages.filter(item => item.id === startPage);
    const pages = [...layout.scenes, ...samples];
    const cycle = pages.filter(scene => scene.in_swipe_cycle).map(scene => scene.id);
    const labels = Object.fromEntries(pages.map(scene => [scene.id, scene.label]));
    const { min_distance: distance, edge_depth: depth, center_half_range: band } = layout.swipe;
    const home = layout.home;
    const fish = theme.woodfish;
    const embedded = homeAssets === null;
    document.body.classList.toggle('embedded', embedded);
    const [images, icons, listenAtlas, memoBackground, clockBackgrounds] = await Promise.all([
      decodeImages(menuImages), embedded ? null : decodeImages(homeAssets.images),
      embedded ? null : imageFrom(homeAssets.listen.image),
      imageFrom(memoImage), decodeImages(clockImages),
    ]);
    const player = embedded ? null : new DeskBotLayeredFace(Uint8Array.from(atob(homeAssets.face), char => char.charCodeAt(0)));
    const audio = new Audio('data:audio/ogg;base64,' + sound);
    const centerX = Math.floor(width / 2);
    const centerY = Math.floor(height / 2);
    const xCenter = size => centerX - Math.floor(size / 2);
    const yCenter = size => centerY - Math.floor(size / 2);
    const rectangle = (x, y, w, h) => ({ x, y, w, h });
    const homeHit = rectangle(xCenter(home.chat_width) + home.chat_offset_x,
                              yCenter(home.chat_height) + home.chat_offset_y,
                              home.chat_width, home.chat_height);
    const scenes = layout.compiled_scenes;
    const sceneRect = spec => ({ ...rectangle(...spec.rect), pressed_opacity: spec.pressed_opacity });
    const fishHit = sceneRect(scenes.woodfish.strike);
    const countKey = 'deskbot.displayMenu.strikes';
    function savedCount(key = countKey, max = 0xffffffff) {
      try {
        const stored = Number(localStorage.getItem(key));
        return Number.isInteger(stored) && stored >= 0 && stored <= max ? stored : 0;
      } catch {
        return 0;
      }
    }
    const edges = {
      right: rectangle(0, centerY - band, depth, 2 * band + 1),
      left: rectangle(width - depth + 1, centerY - band, depth - 1, 2 * band + 1),
      down: rectangle(centerX - band, 0, 2 * band + 1, depth),
      up: rectangle(centerX - band, height - depth + 1, 2 * band + 1, depth - 1),
    };
    let page = startPage;
    let homeMode = 'standby';
    let homeModeAt = performance.now();
    let count = embedded ? 0 : savedCount();
    const cupKey = 'deskbot.displayMenu.cups';
    const { instance } = await WebAssembly.instantiate(Uint8Array.from(atob(toolsWasm), c => c.charCodeAt(0)));
    const engine = instance.exports;
    engine._initialize?.();
    engine.cupInit(theme.sip.max_cups, theme.sip.tap_slop, embedded ? 0 : savedCount(cupKey, theme.sip.max_cups));
    const cupControls = Object.entries(scenes.sip).filter(([, spec]) => spec.type === 'button');
    let shellView = 'identity';
    let contact = null;
    let strikeAt = -Infinity;
    let faceFrame = player?.frame();
    let lastFaceAt = null;
    let animation = null;

    const contains = (rect, point) => point.x >= rect.x && point.x < rect.x + rect.w &&
                                      point.y >= rect.y && point.y < rect.y + rect.h;
    const inCircle = ({ x, y }) => Math.hypot(x + .5 - centerX, y + .5 - centerY) <= width / 2;
    const ui = {
      text, title, pill, sceneRect, contains,
      isPressed: rect => contact?.control && contains(rect, contact.start) &&
                         contains(rect, contact.current || contact.start),
      pressedOpacity: layout.shared.components.pill_button?.style.pressed_opacity ?? 178,
    };
    const clock = createClockPreview(ctx, layout, clockBackgrounds, ui, showReminder, engine);
    const isClockPage = id => ['POMODORO', 'SLEEP', 'TIME_UP'].includes(id);
    const memoStore = await createMemoStore(memoWasm);
    const memo = createMemoPreview(ctx, theme, scenes.memo, ui, memoStore);
    const drawHome = embedded ? null : createHomePreview(ctx, layout, homeAssets.objects, icons,
                                       { ...homeAssets.listen, atlas: listenAtlas }, engine);
    function showReminder(source) {
      releaseContact();
      if (page === 'MEMO') memo.reset(false);
      page = 'TIME_UP';
      update(source === 'POMODORO' ? '番茄钟到时' : '闹钟到时');
    }

    function setHomeMode(mode) {
      homeMode = mode;
      homeModeAt = performance.now();
      if (mode === 'listening') player.request('listening', false);
      else player.cancel();
    }

    function text(value, x, y, color, size, align = 'center', maxWidth) {
      ctx.fillStyle = color;
      ctx.textAlign = align;
      ctx.textBaseline = 'middle';
      ctx.font = size + 'px "Microsoft YaHei", sans-serif';
      if (maxWidth === undefined) ctx.fillText(value, x, y);
      else ctx.fillText(value, x, y, maxWidth);
    }

    function title(value, accent) {
      text(value, centerX, theme.title_y + 9, accent, 14);
    }

    function pill(rect, label, fill, color, { height = rect.h, border = null, offset = 0 } = {}) {
      const y = rect.y + Math.floor((rect.h - height) / 2);
      const opacity = ui.isPressed(rect) ? (rect.pressed_opacity ?? ui.pressedOpacity) / 255 : 1;
      ctx.save();
      ctx.globalAlpha = opacity;
      ctx.fillStyle = fill;
      ctx.beginPath();
      ctx.roundRect(rect.x + .5, y + .5, rect.w - 1, height - 1, height / 2);
      ctx.fill();
      if (border) {
        ctx.strokeStyle = border;
        ctx.lineWidth = 1;
        ctx.stroke();
      }
      ctx.restore();
      ctx.save();
      if (height === rect.h) ctx.globalAlpha = opacity;
      text(label, rect.x + rect.w / 2 + offset, y + height / 2, color, 14);
      ctx.restore();
    }

    function illustratedTitle(spec, icon, accent) {
      ctx.font = '14px "Microsoft YaHei", sans-serif';
      const gap = theme.clock.title_gap;
      const value = spec.text;
      const labelWidth = ctx.measureText(value).width;
      const x = spec.rect[0] + (spec.rect[2] - icon.width - gap - labelWidth) / 2;
      ctx.drawImage(icon, x, spec.rect[1]);
      text(value, x + icon.width + gap, spec.rect[1] + icon.height / 2, accent, 14, 'left');
    }

    function drawMuyu(now) {
      ctx.drawImage(images.WoodfishBackground, 0, 0, width, height);
      illustratedTitle(scenes.woodfish.title, images.WoodfishIcon, theme.fish);
      const remaining = Math.max(0, 1 - (now - strikeAt) / fish.strike_ms) ** 3;
      const scale = 1 - (1 - fish.press_scale / 256) * (contact?.control === 'strike' && !contact.drag ? 1 : remaining);
      if (remaining > 0) {
        const progress = 1 - remaining;
        ctx.save();
        ctx.globalAlpha = remaining * .6;
        ctx.strokeStyle = theme.fish;
        const rx = (26 + progress * 88) / 2;
        const ry = (10 + progress * 33) / 2;
        ctx.beginPath();
        ctx.ellipse(centerX, fish.pulse_y + ry, rx, ry, 0, 0, 2 * Math.PI);
        ctx.stroke();
        ctx.restore();
      }
      const body = images.Woodfish;
      ctx.drawImage(body, scenes.woodfish.body.rect[0], scenes.woodfish.body.rect[1] + body.height * (1 - scale) / 2,
                    body.width, body.height * scale);
      ctx.save();
      ctx.translate(scenes.woodfish.mallet.rect[0] + fish.pivot_x, scenes.woodfish.mallet.rect[1] + fish.pivot_y);
      ctx.rotate(-remaining * Math.PI / 10);
      ctx.drawImage(images.Mallet, -fish.pivot_x, -fish.pivot_y);
      ctx.restore();
      sceneText(scenes.woodfish.count, count, theme.text, 40);
      sceneText(scenes.woodfish.caption, scenes.woodfish.caption.text, theme.muted);
    }

    const shellScene = () => ({ identity: 'shell_home', recognition: 'shell_live', archive: 'shell_archive' })[shellView];
    const shellViewFor = scene => ({ shell_home: 'identity', shell_live: 'recognition', shell_archive: 'archive' })[scene];
    function shellControls() {
      return Object.entries(scenes[shellScene()]).filter(([, spec]) => spec.type === 'button').map(([name, spec]) => ({
        name, next: shellViewFor(spec.next), label: spec.text, rect: sceneRect(spec), primary: spec.primary,
      }));
    }

    function sceneText(spec, value, color, size = 14) {
      const [x, y, w, h] = spec.rect;
      text(value, x + w / 2, y + h / 2, color, size, 'center', w);
    }

    function drawCups() {
      const sip = scenes.sip;
      ctx.drawImage(clockBackgrounds.timer, 0, 0, width, height);
      sceneText(sip.title, sip.title.text, theme.clock.timer.accent);
      sceneText(sip.count, engine.cups(), theme.text, 68);
      sceneText(sip.unit, sip.unit.text, theme.muted);
      for (const [, spec] of cupControls) {
        pill(sceneRect(spec), spec.text, spec.primary ? theme.clock.timer.accent : theme.clock.track,
             spec.primary ? theme.clock.ink : theme.text);
      }
    }

    function cupHit(point) {
      return cupControls.find(([, spec]) => contains(sceneRect(spec), point))?.[0] || null;
    }

    function finishCup(control, end, held) {
      if (held || cupHit(end) !== control) engine.cupCancel();
      const changed = engine.cupClick(control === 'add', end.x, end.y);
      const cups = engine.cups();
      if (!changed) {
        if (control === 'undo' && !cups) return update('当前是 0 杯');
        if (control === 'add' && cups >= theme.sip.max_cups) return update('已到计数上限');
        return update('已取消，仍是 ' + cups + ' 杯');
      }
      if (!embedded) {
        try { localStorage.setItem(cupKey, String(cups)); }
        catch { return update('当前 ' + cups + ' 杯，浏览器存储不可用'); }
      }
      update((control === 'add' ? '记下了' : '已减一杯') + '，共 ' + cups + ' 杯');
    }

    function drawShell() {
      ctx.drawImage(images.ShellBackground, 0, 0, width, height);
      const scene = scenes[shellScene()];
      illustratedTitle(scene.title, images.ShellIcon, theme.shell);
      for (const [name, spec] of Object.entries(scene)) {
        if (name === 'title' || spec.type === 'button') continue;
        const [x, y, w, h] = spec.rect;
        if (spec.type === 'image') ctx.drawImage(images.ShellFigure, x, y, w, h);
        else if (spec.type === 'bar') {
          ctx.fillStyle = theme.track;
          ctx.fillRect(x, y, w, h);
        } else {
          const value = name === 'role' ? roleId || spec.text : name === 'state' ? '等待底座读数' :
            name === 'axes' ? 'X --     Y --     Z --' : name === 'status' ? '电脑档案请在电脑查看' : spec.text || '';
          const muted = ['intro', 'state', 'readings', 'status'].includes(name) || name.endsWith('_head');
          sceneText(spec, value, muted ? theme.muted : theme.text, name === 'score' ? 40 : 14);
        }
      }
      for (const { rect, label, primary } of shellControls()) {
        pill(rect, label, primary ? theme.text : theme.clock.ink,
             primary ? theme.clock.ink : theme.text,
             { height: theme.clock.surface_height, border: primary ? null : theme.clock.track });
      }
    }

    function drawRegion(rect, color) {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ctx.strokeRect(rect.x + .5, rect.y + .5, rect.w - 1, rect.h - 1);
    }

    function draw(now) {
      const scene = pages.find(item => item.id === page);
      ctx.fillStyle = layout[scene?.layout]?.background_color ?? theme.surface;
      ctx.fillRect(0, 0, width, height);
      if (page === 'DUMMY') {
        ctx.drawImage(faceFrame, 0, 0, width, height);
        drawHome(homeMode, Math.max(0, now - homeModeAt), get('charging').checked,
                 get('battery-unknown').checked ? null : get('battery-level').valueAsNumber);
      }
      else if (page === 'MUYU') drawMuyu(now);
      else if (page === 'SIP') drawCups();
      else if (isClockPage(page)) clock.draw(page);
      else if (page === 'MEMO') {
        ctx.drawImage(memoBackground, 0, 0, width, height);
        memo.draw();
      }
      else if (page === 'SHELL') drawShell();
      if (overlay.checked) {
        ctx.setLineDash([4, 3]);
        if (!embedded) Object.values(edges).forEach(rect => drawRegion(rect, '#d1f17b'));
        if (page === 'DUMMY') drawRegion(homeHit, '#8ff5ff');
        if (page === 'MUYU') drawRegion(fishHit, '#8ff5ff');
        if (page === 'SIP') cupControls.forEach(([, spec]) => drawRegion(sceneRect(spec), '#8ff5ff'));
        if (page === 'SHELL') shellControls().forEach(({ rect }) => drawRegion(rect, '#8ff5ff'));
        if (isClockPage(page)) clock.regions(page).forEach(rect => drawRegion(rect, '#8ff5ff'));
        if (page === 'MEMO') memo.controls.forEach(rect => drawRegion(rect, '#8ff5ff'));
        ctx.setLineDash([]);
      }
    }

    function scheduleDraw() {
      if (animation === null) animation = requestAnimationFrame(tick);
    }

    function tick(now) {
      animation = null;
      if (page === 'DUMMY' && (lastFaceAt === null || now - lastFaceAt >= 40)) {
        if (lastFaceAt !== null) player.advance(Math.min(now - lastFaceAt, 200));
        faceFrame = player.frame();
        lastFaceAt = now;
      }
      draw(now);
      if (page === 'DUMMY' || (page === 'MUYU' && now - strikeAt < fish.strike_ms)) scheduleDraw();
    }

    function update(message) {
      canvas.dataset.page = page;
      get('home').disabled = page === 'TIME_UP';
      get('page-name').textContent = labels[page];
      for (const item of get('cycle').children) {
        if (item.dataset.page === page) item.setAttribute('aria-current', 'page');
        else item.removeAttribute('aria-current');
      }
      get('home-mode').value = homeMode;
      get('chat').textContent = ['listening', 'caption'].includes(homeMode) ? '对话中' : '待机';
      get('count').textContent = count;
      get('cup-summary').hidden = !samples.length;
      get('cup-count').textContent = engine.cups();
      canvas.dataset.shellView = page === 'SHELL' ? shellView : '';
      const pomodoroReminder = page === 'TIME_UP' && clock.origin === '番茄钟';
      get('pomodoro-summary').hidden = page !== 'POMODORO' && !pomodoroReminder;
      get('pomodoro-status').textContent = clock.timerStatus;
      get('pomodoro-hint').hidden = page !== 'POMODORO';
      get('sleep-summary').hidden = page !== 'SLEEP';
      get('sleep-status').textContent = clock.alarmStatus;
      get('sleep-mode-row').hidden = page !== 'SLEEP';
      get('sleep-mode').textContent = clock.alarmMode;
      get('sleep-hint').hidden = page !== 'SLEEP';
      get('reminder-summary').hidden = page !== 'TIME_UP';
      get('reminder-origin').textContent = clock.origin;
      get('clock-scenario').hidden = !['SLEEP', 'POMODORO'].includes(page);
      refreshClock();
      const onMemo = page === 'MEMO';
      get('memo-scenario').hidden = !onMemo;
      get('memo-lab').hidden = !onMemo;
      get('memo-summary').hidden = !onMemo;
      get('memo-note-row').hidden = !onMemo;
      if (onMemo) {
        get('memo-position').textContent = memo.counter;
        get('memo-note').textContent = memo.text;
        canvas.dataset.memoScroll = memo.offset;
        get('memo-fault').value = String(memoStore.fault);
        get('memo-count').textContent = '模拟存储 · 本次开机提交 ' + memoStore.writes + ' 次';
        get('memo-change').textContent = get('memo-change').title = memo.receipt;
        for (const id of ['memo-fill', 'memo-ninth', 'memo-fault', 'memo-input']) {
          get(id).disabled = memo.storageStatus !== 'ok';
        }
        get('memo-scenario').querySelector('button').disabled = memo.storageStatus !== 'ok';
      }
      get('home-scenario').hidden = page !== 'DUMMY';
      get('status').textContent = message;
      scheduleDraw();
    }

    function navigate(direction) {
      if (embedded) {
        releaseContact();
        update('单页试用 · 可在完整预览中滑动切页');
        return;
      }
      const index = cycle.indexOf(page);
      if (index === -1) return;
      releaseContact();
      const next = cycle[(index + directions[direction] + cycle.length) % cycle.length];
      if (page === 'MEMO' || next === 'MEMO') memo.reset(next === 'MEMO');
      if (next === 'DUMMY') lastFaceAt = null;
      if (next === 'SHELL') shellView = 'identity';
      page = next;
      update(arrows[direction] + ' 滑动至' + labels[page]);
    }

    function swipeFor(first, last) {
      const dx = last.x - first.x;
      const dy = last.y - first.y;
      const horizontal = Math.abs(dx) >= distance;
      const vertical = Math.abs(dy) >= distance;
      if (horizontal === vertical) return null;
      const direction = horizontal ? (dx < 0 ? 'left' : 'right') : (dy < 0 ? 'up' : 'down');
      return contains(edges[direction], first) ? direction : null;
    }

    function pointFor(event) {
      const bounds = canvas.getBoundingClientRect();
      const pixel = (value, start, size, limit) =>
        Math.max(0, Math.min(limit - 1, Math.floor((value - start) * limit / size)));
      return { x: pixel(event.clientX, bounds.left, bounds.width, width),
               y: pixel(event.clientY, bounds.top, bounds.height, height) };
    }

    function strike(now) {
      if (count < 0xffffffff) {
        count += 1;
        try {
          if (!embedded) localStorage.setItem(countKey, count);
        } catch {
          // Embedded preview environments may disable local storage.
        }
      }
      strikeAt = now;
      audio.currentTime = 0;
      audio.play().catch(() => {
        if (page === 'MUYU' && strikeAt === now) get('status').textContent = '已敲击，音频播放暂不可用';
      });
      update('木鱼已敲击');
    }

    function returnHome(message) {
      releaseContact();
      if (page === 'MEMO') memo.reset(false);
      page = embedded ? startPage : 'DUMMY';
      lastFaceAt = null;
      update(message);
    }

    function releaseContact() {
      clock.cancel();
      engine.cupCancel();
      contact = null;
    }

    canvas.addEventListener('pointerdown', event => {
      if (contact || event.button !== 0) return;
      const start = pointFor(event);
      if (!inCircle(start)) return;
      canvas.setPointerCapture(event.pointerId);
      contact = { start, id: event.pointerId, time: performance.now(), control: null };
      if (page === 'SIP') {
        contact.control = cupHit(start);
        if (contact.control) engine.cupPress(contact.control === 'add', start.x, start.y);
      }
      if (page === 'MUYU' && contains(fishHit, start)) {
        contact.control = 'strike';
        strikeAt = -Infinity;
        scheduleDraw();
      }
      if (isClockPage(page)) {
        contact.control = clock.hit(page, start);
        clock.adjust(page, contact.control, start);
        update('正在操作' + labels[page]);
      } else if (page === 'MEMO') {
        contact.control = memo.hit(start);
        const offset = memo.startScroll(start);
        if (offset !== null) {
          contact.control = contact.control || 'memo-note';
          contact.scroll = offset;
        }
      } else if (page === 'SHELL') {
        contact.control = shellControls().find(({ rect }) => contains(rect, start))?.name || null;
      }
      if (contact.control) scheduleDraw();
    });
    canvas.addEventListener('pointermove', event => {
      if (event.pointerId !== contact?.id) return;
      const point = pointFor(event);
      contact.current = point;
      if (page === 'SIP' && contact.control) {
        engine.cupMove(point.x, point.y);
        if (cupHit(point) !== contact.control) engine.cupCancel();
      }
      if (contact.control) scheduleDraw();
      if (contact.control === 'strike' &&
          (Math.abs(point.x - contact.start.x) > fish.tap_slop || Math.abs(point.y - contact.start.y) > fish.tap_slop)) {
        contact.drag = true;
        scheduleDraw();
      }
      if (isClockPage(page)) {
        clock.move(point);
        scheduleDraw();
      } else if (contact.control === 'memo-note') {
        memo.scrollTo(contact.scroll + contact.start.y - point.y);
        update(memo.status);
      }
    });
    canvas.addEventListener('pointerup', event => {
      if (event.pointerId !== contact?.id) return;
      const { start, time, control, drag } = contact;
      contact = null;
      const end = pointFor(event);
      if (isClockPage(page) && clock.finish(end)) {
        update('已更新' + labels[page]);
        return;
      }
      const direction = swipeFor(start, end);
      if (direction) {
        navigate(direction);
        return;
      }
      if (page === 'SIP' && control) {
        finishCup(control, end, performance.now() - time >= 400);
        return;
      }
      if (control === 'memo-note' &&
          (Math.abs(end.x - start.x) > 8 || Math.abs(end.y - start.y) > 8)) return;
      if (embedded && control === 'strike' && (drag || !contains(fishHit, end) ||
          Math.abs(end.x - start.x) > fish.tap_slop || Math.abs(end.y - start.y) > fish.tap_slop)) {
        update('已取消敲击，计数保持不变');
        return;
      }
      if (Math.abs(end.x - start.x) >= distance || Math.abs(end.y - start.y) >= distance) {
        update('滑动未触发切页');
      } else if (page === 'DUMMY' && contains(homeHit, start)) {
        const startChat = homeMode !== 'listening' && homeMode !== 'caption';
        setHomeMode(startChat ? 'listening' : 'standby');
        update(startChat ? '主页点击，开始模拟对话' : '主页点击，结束模拟对话');
      } else if (page === 'MUYU' && control === 'strike' && !drag && contains(fishHit, end) &&
                 Math.abs(end.x - start.x) <= fish.tap_slop && Math.abs(end.y - start.y) <= fish.tap_slop &&
                 performance.now() - time < 400) {
        strike(performance.now());
      } else if (page === 'SHELL') {
        const selected = shellControls().find(({ name, rect }) =>
          name === control && contains(rect, start) && contains(rect, end));
        if (selected) shellView = selected.next;
        update(selected?.label || '点击落在交互区之外');
      } else if (isClockPage(page) && control && clock.hit(page, end) === control) {
        const next = clock.tap(page, control);
        if (next === 'DUMMY') returnHome(control === 'snooze' ? '已设为 5 分钟后提醒' : '已停止提醒');
        else {
          page = next;
          update('已更新' + labels[page]);
        }
      } else if (page === 'MEMO' && memo.tap(start, end, performance.now() - time >= 400)) {
        update(memo.status);
      } else {
        update('点击落在交互区之外');
      }
    });
    function cancelContact(event) {
      if (event.pointerId !== contact?.id) return;
      releaseContact();
      update('操作已结束');
    }
    canvas.addEventListener('lostpointercapture', cancelContact);
    canvas.addEventListener('pointercancel', cancelContact);
    overlay.addEventListener('change', scheduleDraw);
    for (const button of document.querySelectorAll('[data-swipe]')) {
      button.addEventListener('click', () => navigate(button.dataset.swipe));
      button.disabled = false;
    }
    get('home').addEventListener('click', () => returnHome('已回主页'));
    get('home-mode').addEventListener('change', event => {
      setHomeMode(event.target.value);
      update('已切换主页显示');
    });
    get('charging').addEventListener('change', scheduleDraw);
    get('battery-level').addEventListener('input', scheduleDraw);
    get('battery-unknown').addEventListener('change', event => {
      get('battery-level').disabled = get('charging').disabled = event.target.checked;
      scheduleDraw();
    });
    function refreshClock() {
      if (get('clock-scenario').hidden) return;
      get('clock-now').textContent = clock.localTime;
      get('clock-next').disabled = !clock.canJump;
      get('clock-readout').textContent = page === 'SLEEP' ? clock.nextStatus : clock.timerStatus;
    }
    for (const id of ['clock-minute', 'clock-next']) {
      get(id).addEventListener('click', () => {
        releaseContact();
        const message = clock.advance(id === 'clock-minute');
        if (page !== 'TIME_UP') update(message);
      });
    }
    function runMemo(action) {
      releaseContact();
      action();
      update(memo.status);
    }
    get('memo-scenario').addEventListener('submit', event => {
      event.preventDefault();
      const input = get('memo-input');
      runMemo(() => { if (memo.add(input.value) === 'ok') input.value = ''; });
    });
    get('memo-fill').addEventListener('click', () => runMemo(() => memo.fill()));
    get('memo-ninth').addEventListener('click', () => runMemo(() => memo.add('周六带充电线')));
    get('memo-reboot').addEventListener('click', () => runMemo(() => memo.restart()));
    get('memo-fault').addEventListener('change', event => {
      memoStore.fault = Number(event.target.value);
    });
    if (!embedded || isClockPage(page)) setInterval(() => {
      clock.poll();
      refreshClock();
      if (page === 'POMODORO') {
        get('pomodoro-status').textContent = clock.timerStatus;
        scheduleDraw();
      }
    }, 250);
    overlay.disabled = false;

    canvas.width = width;
    canvas.height = height;
    get('dimensions').textContent = width + ' × ' + height;
    get('home-size').textContent = home.chat_width + ' × ' + home.chat_height + ' px';
    get('swipe-distance').textContent = distance + ' px';
    get('muyu-hit').textContent = fishHit.w + ' × ' + fishHit.h + ' px';
    for (const id of cycle) {
      const item = document.createElement('li');
      item.dataset.page = id;
      item.textContent = labels[id];
      get('cycle').append(item);
    }
    update('可以开始操作圆屏');
  }

  start().catch(error => {
    console.error(error);
    get('status').textContent = '加载失败，重新生成预览后打开。';
  });
})();
