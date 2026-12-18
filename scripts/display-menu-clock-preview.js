'use strict';

function createClockPreview(ctx, layout, backgrounds, ui, onDue) {
  const theme = layout.tool_ui;
  const grid = theme.clock;
  const center = layout.screen.width / 2;
  const { touch_size: touchSize } = grid;
  const scenes = layout.compiled_scenes;
  const rect = (scene, name) => {
    const [x, y, w, h] = scenes[scene][name].rect;
    return { x, y, w, h };
  };
  const readout = rect('timer', 'readout');
  const left = rect('alarm', 'hour');
  const right = rect('alarm', 'minute');
  const run = rect('timer', 'run');
  const reset = rect('timer', 'reset');
  const toggle = rect('alarm', 'toggle');
  const dismiss = rect('reminder', 'dismiss');
  const snooze = rect('reminder', 'snooze');
  const modeRects = scene => ['mode_left', 'mode_right'].map(name => rect(scene, name));
  const sceneFor = page => page === 'POMODORO' ? 'timer' : page === 'SLEEP' ? 'alarm' : 'reminder';
  const available = spec => !spec.show || spec.show.includes(phase);
  const presets = [grid.focus_minutes, grid.rest_minutes];
  const alarms = [
    { minute: 480, once: false, enabled: false },
    { minute: 750, once: true, enabled: false },
  ].map(alarm => ({ ...alarm, lastDay: '', nextAt: 0, snoozeAt: 0 }));
  const captions = { ready: '', running: '进行中', paused: '已暂停', done: '本轮完成' };
  const actions = { ready: '开始', running: '暂停', paused: '继续', done: '再来一次' };
  let mode = 0;
  let phase = 'ready';
  let stored = presets[0] * 60_000;
  let started = 0;
  let selected = 0;
  let minuteField = false;
  let edit = null;
  const queue = [];
  let reminder = null;

  const within = (rect, p) => p.x >= rect.x && p.x < rect.x + rect.w &&
                               p.y >= rect.y && p.y < rect.y + rect.h;
  const rad = degrees => degrees * Math.PI / 180;
  const wrap = (value, modulus) => (value % modulus + modulus) % modulus;
  const clampMinutes = value => Math.min(grid.max_minutes, Math.max(1, value));
  const timeText = (first, second) => [first, second].map(value => String(value).padStart(2, '0')).join(':');
  const clockText = minute => timeText(Math.floor(minute / 60), minute % 60);
  const angleAt = p => wrap(Math.round(Math.atan2(p.x - center, center - p.y) / rad(1)), 360);
  const polar = (angle, radius) => ({
    x: center + Math.trunc(Math.sin(rad(angle)) * radius),
    y: center - Math.trunc(Math.cos(rad(angle)) * radius),
  });
  const active = alarm => alarm.enabled || alarm.snoozeAt !== 0;
  const alarmMinute = () => edit?.page === 'SLEEP' ? edit.value : alarms[selected].minute;
  const remaining = () => phase === 'running' ? Math.max(0, stored - (performance.now() - started)) : stored;
  const seconds = () => edit?.page === 'POMODORO' ? edit.value * 60 : Math.ceil(remaining() / 1000);

  function prepare() {
    phase = 'ready';
    stored = presets[mode] * 60_000;
  }

  function beginTimer() {
    if (phase === 'done') prepare();
    started = performance.now();
    phase = 'running';
  }

  function alarmPoints() {
    const angles = alarms.map((alarm, i) => (i === selected ? alarmMinute() : alarm.minute) / 4);
    const difference = wrap(angles[1] - angles[0] + 180, 360) - 180;
    if (Math.abs(difference) < 24) {
      const sign = difference < 0 ? -1 : 1;
      const offset = sign * (24 - Math.abs(difference)) / 2;
      angles[0] -= offset;
      angles[1] += offset;
    }
    return angles.map(angle => {
      const x = Math.sin(rad(angle)), y = -Math.cos(rad(angle));
      const at = radius => ({
        x: center + Math.sign(x) * Math.round(Math.abs(x) * radius),
        y: center + Math.sign(y) * Math.round(Math.abs(y) * radius),
      });
      return { touch: at(grid.point_radius), marker: at(grid.radius) };
    });
  }

  function inRing(point) {
    const x = Math.abs(point.x - center);
    const y = Math.abs(point.y - center);
    const edge = center - layout.swipe.edge_depth;
    const band = layout.swipe.center_half_range;
    if ((x >= edge && y <= band) || (y >= edge && x <= band)) return false;
    const distance = Math.hypot(x, y);
    return distance >= grid.ring_inner && distance <= grid.ring_outer;
  }

  function controls(page) {
    const scene = sceneFor(page);
    return Object.entries(scenes[scene]).filter(([, spec]) => spec.type === 'button' && available(spec))
      .map(([name]) => [rect(scene, name), name]);
  }

  function hit(page, point) {
    if (page === 'SLEEP') {
      const index = alarmPoints().findIndex(({ touch }) =>
        Math.hypot(touch.x - point.x, touch.y - point.y) <= touchSize / 2);
      if (index >= 0) return 'alarm' + index;
    }
    for (const [rect, name] of controls(page)) {
      if (within(rect, point)) return name;
    }
    if (page === 'POMODORO' && available(scenes.timer.readout) && within(readout, point)) return 'duration';
    if (page === 'SLEEP' && within(left, point)) return 'hour';
    if (page === 'SLEEP' && within(right, point)) return 'minute';
    if ((page === 'SLEEP' || (page === 'POMODORO' && available(scenes.timer.ring))) &&
        within(rect(sceneFor(page), 'ring'), point) && inRing(point)) return 'ring';
    return null;
  }

  function adjust(page, control, point) {
    if (!['ring', 'duration', 'hour', 'minute'].includes(control)) return;
    const initial = page === 'POMODORO' ? presets[mode] : alarms[selected].minute;
    const minutes = control === 'ring' ? minuteField : control === 'minute';
    edit = { page, control, start: point, initial, value: initial, minutes, vertical: false };
    if (page === 'SLEEP') minuteField = minutes;
    move(point);
  }

  function move(point) {
    if (!edit) return;
    const { page, control, start, initial, minutes } = edit;
    const dy = start.y - point.y;
    const angle = angleAt(point);
    if (Math.abs(dy) >= 8 && Math.abs(dy) * 5 > Math.abs(point.x - start.x) * 6) edit.vertical = true;
    const steps = edit.vertical ? Math.trunc(dy / grid.drag_step) : 0;
    if (page === 'POMODORO') {
      edit.value = clampMinutes(control === 'ring' ?
        Math.round(Math.min(angle, 360 - angle) * grid.max_minutes / grid.half_angle) : initial + steps);
    } else {
      const range = minutes ? 60 : 24;
      const previous = minutes ? initial % 60 : Math.floor(initial / 60);
      const next = wrap(control === 'ring' ? Math.round(angle * range / 360) : previous + steps, range);
      edit.value = minutes ? initial - previous + next : next * 60 + initial % 60;
    }
  }

  function saveAlarm(alarm, updates) {
    Object.assign(alarm, updates, { lastDay: '', snoozeAt: 0, nextAt: 0 });
    if (!alarm.enabled || !alarm.once) return;
    const next = new Date();
    next.setHours(Math.floor(alarm.minute / 60), alarm.minute % 60, 0, 0);
    if (+next <= Date.now()) next.setDate(next.getDate() + 1);
    alarm.nextAt = +next;
  }

  function finish(point) {
    if (!edit) return false;
    move(point);
    const { page, value, initial } = edit;
    edit = null;
    if (value === initial) return true;
    if (page === 'POMODORO') {
      presets[mode] = value;
      prepare();
    } else {
      saveAlarm(alarms[selected], { minute: value });
    }
    return true;
  }

  function enqueue(source, index, minute, snoozed = false) {
    if (reminder?.index === index || queue.some(item => item.index === index)) return;
    queue.push({ source, index, minute, snoozed });
    if (!reminder) {
      reminder = queue.shift();
      onDue(reminder.source);
    }
  }

  function poll() {
    if (phase === 'running' && remaining() === 0) {
      stored = 0;
      phase = 'done';
      enqueue('POMODORO', -1, 0);
    }
    const now = new Date();
    const day = now.toDateString();
    const minute = now.getHours() * 60 + now.getMinutes();
    alarms.forEach((alarm, index) => {
      const snoozed = alarm.snoozeAt && +now >= alarm.snoozeAt;
      const scheduled = alarm.enabled && (alarm.once ? +now >= alarm.nextAt :
        minute === alarm.minute && day !== alarm.lastDay);
      if (scheduled) {
        alarm.lastDay = day;
        if (alarm.once) alarm.enabled = false;
      }
      if (snoozed) alarm.snoozeAt = 0;
      if (scheduled || snoozed) enqueue('SLEEP', index, snoozed ? minute : alarm.minute, snoozed);
    });
  }

  function tap(page, control) {
    const spec = scenes[sceneFor(page)][control];
    const handler = spec?.event?.handler;
    if (handler === 'Mode' || handler === 'Repeat') {
      control = spec.event.user === 'page' ? 'mode1' : 'mode0';
    } else if (handler === 'Control') control = spec.event.user === 'page' ? 'reset' : 'run';
    else if (handler === 'Toggle') control = 'toggle';
    else if (handler === 'Stop') control = 'dismiss';
    else if (handler === 'Snooze') control = 'snooze';
    if (page === 'POMODORO') {
      if (control === 'run') {
        if (phase === 'running') {
          poll();
          if (phase === 'running') {
            stored = remaining();
            phase = 'paused';
          }
        } else beginTimer();
      } else if (control === 'reset') prepare();
      else if (control?.startsWith('mode') && (phase === 'ready' || phase === 'done')) {
        mode = Number(control.at(-1));
        prepare();
      }
    } else if (page === 'SLEEP') {
      const alarm = alarms[selected];
      if (control?.startsWith('alarm')) selected = Number(control.at(-1));
      else if (control === 'toggle') saveAlarm(alarm, { enabled: !active(alarm) });
      else if (control?.startsWith('mode')) {
        const once = control === 'mode1';
        if (once !== alarm.once) saveAlarm(alarm, { once });
      }
    } else if (page === 'TIME_UP' && reminder && (control === 'dismiss' || control === 'snooze')) {
      if (control === 'snooze') {
        if (reminder.source === 'SLEEP') alarms[reminder.index].snoozeAt = Date.now() + 300_000;
        else {
          stored = 300_000;
          phase = 'paused';
          beginTimer();
        }
      }
      reminder = queue.shift() ?? null;
      return reminder ? 'TIME_UP' : 'DUMMY';
    }
    return page;
  }

  function arc(from, to, color, width = grid.arc_width) {
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.arc(center, center, grid.radius, rad(from - 90), rad(to - 90));
    ctx.stroke();
  }

  function line(a, b, color, width = 1) {
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }

  function circle(point, radius, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(point.x, point.y, radius, 0, Math.PI * 2);
    ctx.fill();
  }

  function title(value, accent, compact, alarm) {
    const size = grid.title_icon;
    const x = compact ? center - (size + grid.title_gap + 28) / 2 : center - size / 2;
    const y = compact ? grid.compact_title_y : grid.title_y;
    const p = (a, b) => ({ x: x + Math.floor(a * size / 24), y: y + Math.floor(b * size / 24) });
    const point = p(12, 13);
    ctx.beginPath();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1;
    ctx.arc(point.x, point.y, Math.floor(size * 9 / 24), 0, Math.PI * 2);
    ctx.stroke();
    const segments = [[12, 9, 12, 13], [12, 13, 14, 15],
      ...(alarm ? [[3, 6, 7, 3], [17, 3, 21, 6], [7, 19, 5, 22], [17, 19, 19, 22]] :
                   [[9, 2, 15, 2], [12, 2, 12, 5], [18, 7, 21, 4]])];
    segments.forEach(([a, b, c, d]) => line(p(a, b), p(c, d), accent));
    ui.text(value, compact ? x + size + grid.title_gap + 14 : center,
      compact ? y + 9 : y + size + grid.title_gap + 8, theme.text, 14);
  }

  function digits(value, colors, page) {
    [value.slice(0, 2), scenes.clock.colon.text, value.slice(3)].forEach((text, i) => {
      const box = page === 'SLEEP' && i !== 1 ? rect('alarm', i === 0 ? 'hour' : 'minute') :
        rect('clock', ['left', 'colon', 'right'][i]);
      ui.text(text, box.x + box.w / 2, box.y + box.h / 2 + 8, colors[i], 72);
    });
  }

  function status(value) {
    const box = rect('clock', 'status');
    ui.text(value, box.x + box.w / 2, box.y + box.h / 2, theme.muted, 14);
  }

  function pill(rect, label, color = theme.text, stroke = grid.track, primary = false, icon = '') {
    const h = grid.surface_height;
    const y = rect.y + Math.floor((rect.h - h) / 2);
    ctx.beginPath();
    ctx.roundRect(rect.x + .5, y + .5, rect.w - 1, h - 1, h / 2);
    ctx.fillStyle = primary ? theme.text : grid.ink;
    ctx.fill();
    if (!primary) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    const middle = y + h / 2;
    const x = rect.x + rect.w / 2 + (icon ? 9 : 0);
    const ink = primary ? grid.ink : color;
    ui.text(label, x, middle, ink, 14);
    if (icon) {
      const start = x - ctx.measureText(label).width / 2 - 14;
      if (icon === 'pause') {
        ctx.fillStyle = ink;
        ctx.fillRect(start, middle - 4, 2, 8);
        ctx.fillRect(start + 4, middle - 4, 2, 8);
      } else {
        line({ x: start, y: middle - 4 }, { x: start, y: middle + 4 }, ink);
        line({ x: start, y: middle + 4 }, { x: start + 6, y: middle }, ink);
        line({ x: start + 6, y: middle }, { x: start, y: middle - 4 }, ink);
      }
    }
  }

  function draw(page) {
    const timer = page === 'POMODORO';
    const clock = page === 'SLEEP';
    const accent = timer ? grid.timer.accent : grid.alarm.accent;
    ctx.drawImage(timer ? backgrounds.timer : backgrounds.alarm, 0, 0, center * 2, center * 2);
    if (timer || clock) {
      for (let angle = 0; angle < 360; angle += 6) {
        line(polar(angle, grid.radius - (angle % 30 ? 14 : 17)), polar(angle, grid.radius - 10),
             grid.track, angle % 30 ? 1 : 2);
      }
      if (timer) arc(-grid.half_angle, grid.half_angle, grid.track);
      else arc(0, 360, grid.track, 2);
    }
    const colors = [theme.text, theme.text, theme.text];
    if (timer) {
      const time = seconds();
      const angle = Math.round(time * grid.half_angle / (grid.max_minutes * 60));
      if (angle > 0) {
        arc(-angle, 0, accent);
        arc(0, angle, accent);
      }
      if (phase === 'ready') [-angle, angle].forEach(angle => circle(polar(angle, grid.radius), 5, accent));
      title('番茄钟', accent, false, false);
      digits(timeText(Math.floor(time / 60), time % 60), colors, page);
      status(captions[phase]);
      ['mode_left', 'mode_right'].forEach((name, i) => pill(modeRects('timer')[i], scenes.timer[name].text, i === mode ? accent : theme.muted,
                                                i === mode ? accent : grid.track));
      pill(run, actions[phase], theme.text, grid.track, true, phase === 'running' ? 'pause' : 'play');
      if (available(scenes.timer.reset)) pill(reset, '↻');
    } else if (clock) {
      const alarm = alarms[selected];
      colors[minuteField ? 2 : 0] = accent;
      title('闹钟', accent, true, true);
      digits(clockText(alarmMinute()), colors, page);
      status(alarm.snoozeAt ? '稍后提醒已设置' : '');
      ['mode_left', 'mode_right'].forEach((name, i) => {
        const chosen = i === Number(alarm.once);
        pill(modeRects('alarm')[i], scenes.alarm[name].text, chosen ? accent : theme.muted, chosen ? accent : grid.track);
      });
      const middle = toggle.y + toggle.h / 2;
      ctx.fillStyle = active(alarm) ? accent : grid.track;
      ctx.beginPath();
      ctx.roundRect(toggle.x, middle - 11, 39, 22, 11);
      ctx.fill();
      circle({ x: toggle.x + (active(alarm) ? 28 : 11), y: middle }, 8, active(alarm) ? grid.ink : theme.text);
      ui.text(active(alarm) ? '已开启' : '已关闭', toggle.x + toggle.w, middle, theme.text, 14, 'right');
      alarmPoints().forEach(({ marker }, i) => {
        const current = i === selected;
        if (current) circle(marker, 10, grid.track);
        circle(marker, current ? 8 : 7, theme.surface);
        circle(marker, current ? 5.5 : 4, active(alarms[i]) ? accent : theme.muted);
      });
    } else if (reminder) {
      title('闹钟', accent, false, true);
      const fromTimer = reminder.source === 'POMODORO';
      digits(clockText(reminder.minute), Array(3).fill(fromTimer ? grid.timer.accent : accent), page);
      status(reminder.snoozed ? '稍后提醒时间到' : fromTimer ? '番茄钟时间到' : '时间到');
      pill(dismiss, scenes.reminder.dismiss.text, theme.text, grid.track, true);
      pill(snooze, scenes.reminder.snooze.text);
    }
  }

  return {
    adjust, move, finish, tap, hit, poll, draw,
    cancel() { edit = null; },
    regions(page) {
      return controls(page).map(([rect]) => rect).concat(page === 'SLEEP' ? [left, right] :
        page === 'POMODORO' && phase === 'ready' ? [readout] : []);
    },
    simulateAlarm() { enqueue('SLEEP', selected, alarms[selected].minute); },
    get timerStatus() {
      const time = seconds();
      return timeText(Math.floor(time / 60), time % 60) + ' · ' + (captions[phase] || '待机');
    },
    get alarmStatus() {
      return clockText(alarmMinute()) + ' · ' + (active(alarms[selected]) ? '已开启' : '已关闭');
    },
    get alarmMode() { return (selected + 1) + ' / 2 · ' + (alarms[selected].once ? '单次' : '每天'); },
    get origin() {
      if (!reminder) return '';
      if (reminder.source === 'POMODORO') return '番茄钟';
      return (reminder.snoozed ? '稍后提醒' : '闹钟 ' + (reminder.index + 1)) + ' · ' + clockText(reminder.minute);
    },
  };
}
