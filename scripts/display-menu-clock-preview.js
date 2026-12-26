'use strict';

function createClockPreview(ctx, layout, backgrounds, ui, onDue, engine) {
  const theme = layout.tool_ui;
  const grid = theme.clock;
  const center = layout.screen.width / 2;
  const { touch_size: touchSize } = grid;
  const scenes = layout.compiled_scenes;
  const rect = (scene, name) => {
    return ui.sceneRect(scenes[scene][name]);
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
  const available = spec => !spec.show || spec.show.includes(phase());
  const presets = [grid.focus_minutes, grid.rest_minutes];
  const alarms = Array.from({length: engine.alarmCount()}, (_, index) => ({
    index,
    get minute() { return engine.alarmMinute(index); },
    get once() { return Boolean(engine.alarmOnce(index)); },
    get enabled() { return Boolean(engine.alarmEnabled(index)); },
    get snoozeAt() { return engine.alarmLater(index); },
    get nextAt() { return engine.alarmNext(index); },
  }));
  const captions = { ready: '', running: '进行中', paused: '已暂停', done: '本轮完成' };
  const actions = { ready: '开始', running: '暂停', paused: '继续', done: '再来一次' };
  let mode = 0;
  let offset = 0;
  const ticks = () => Math.trunc(performance.now()) + offset;
  const wall = () => new Date(Date.now() + offset);
  const epoch = date => Math.floor(+date / 1000);
  const minuteOf = date => date.getHours() * 60 + date.getMinutes();
  const dayOf = date => Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000;
  const phase = () => ['ready', 'running', 'paused', 'done'][engine.timerPhase()];
  engine.timerPrepare(presets[mode]);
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
  const active = alarm => engine.alarmActive(alarm.index);
  const alarmMinute = () => edit?.page === 'SLEEP' ? edit.value : alarms[selected].minute;
  const remaining = () => engine.timerRemaining(ticks());
  const seconds = () => edit?.page === 'POMODORO' ? edit.value * 60 : Math.ceil(remaining() / 1000);
  const prepare = () => engine.timerPrepare(presets[mode]);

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

  function nextAt(date, minute, lastDay = -1, allowCurrent = false) {
    if (!engine.validTime(epoch(date))) return 0;
    const tomorrow = engine.nextDay(minute, minuteOf(date), dayOf(date), lastDay, allowCurrent);
    const next = new Date(date.getFullYear(), date.getMonth(), date.getDate() + tomorrow,
                          Math.floor(minute / 60), minute % 60);
    return epoch(next);
  }

  function saveAlarm(alarm, minute, enabled) {
    engine.alarmEdit(alarm.index, minute, enabled, nextAt(wall(), minute));
  }

  function nextRing(alarm, now) {
    const scheduled = !alarm.enabled ? 0 : alarm.once ? alarm.nextAt :
      nextAt(now, alarm.minute, engine.alarmLastDay(alarm.index), true);
    return Math.min(scheduled || Infinity, alarm.snoozeAt || Infinity);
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
      saveAlarm(alarms[selected], value, alarms[selected].enabled);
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
    if (engine.timerDue(ticks())) enqueue('POMODORO', -1, 0);
    const now = wall();
    const minute = minuteOf(now);
    alarms.forEach((alarm, index) => {
      const next = alarm.enabled && alarm.once && !alarm.nextAt ? nextAt(now, alarm.minute) : 0;
      const due = engine.alarmPoll(index, epoch(now), dayOf(now), minute, next);
      if (due) enqueue('SLEEP', index, due === 2 ? minute : alarm.minute, due === 2);
    });
  }

  // Advance both clocks together, stopping at the first event even across midnight.
  function advance(oneMinute) {
    const now = wall();
    const timer = phase() === 'running' ? remaining() : Infinity;
    const alarm = Math.min(...alarms.map(item => nextRing(item, now))) * 1000 - +now;
    const jump = Math.min(oneMinute ? 60000 : Infinity, timer, alarm);
    if (!Number.isFinite(jump)) return '请先启动计时或开启闹钟';
    offset += Math.max(0, jump);
    poll();
    return reminder ? '已到提醒时间' : '模拟时间已前进 1 分钟';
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
      if (control === 'run' || control === 'reset') {
        if (engine.timerControl(ticks(), presets[mode], control === 'reset')) {
          enqueue('POMODORO', -1, 0);
          return 'TIME_UP';
        }
      } else if (control?.startsWith('mode') && (phase() === 'ready' || phase() === 'done')) {
        mode = Number(control.at(-1));
        prepare();
      }
    } else if (page === 'SLEEP') {
      const alarm = alarms[selected];
      if (control?.startsWith('alarm')) selected = Number(control.at(-1));
      else if (control === 'toggle') saveAlarm(alarm, alarm.minute, !active(alarm));
      else if (control?.startsWith('mode')) {
        engine.alarmRepeat(selected, control === 'mode1', nextAt(wall(), alarm.minute));
      }
    } else if (page === 'TIME_UP' && reminder && (control === 'dismiss' || control === 'snooze')) {
      if (control === 'snooze') {
        if (reminder.source === 'SLEEP') {
          if (!engine.alarmSnooze(reminder.index, epoch(wall()))) return page;
        } else engine.timerSnooze(ticks());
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
    const middle = y + h / 2;
    const x = rect.x + rect.w / 2 + (icon ? 9 : 0);
    const ink = primary ? grid.ink : color;
    ui.pill(rect, label, primary ? theme.text : grid.ink, ink,
            { height: h, border: primary ? null : stroke, offset: icon ? 9 : 0 });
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
      if (phase() === 'ready') [-angle, angle].forEach(angle => circle(polar(angle, grid.radius), 5, accent));
      title('番茄钟', accent, false, false);
      digits(timeText(Math.floor(time / 60), time % 60), colors, page);
      status(captions[phase()]);
      ['mode_left', 'mode_right'].forEach((name, i) => pill(modeRects('timer')[i], scenes.timer[name].text, i === mode ? accent : theme.muted,
                                                i === mode ? accent : grid.track));
      pill(run, actions[phase()], theme.text, grid.track, true, phase() === 'running' ? 'pause' : 'play');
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
        page === 'POMODORO' && phase() === 'ready' ? [readout] : []);
    },
    advance,
    get canJump() { return phase() === 'running' || alarms.some(active); },
    get localTime() {
      const now = wall();
      return '模拟时间 ' + (now.getMonth() + 1) + ' 月 ' + now.getDate() + ' 日 ' + clockText(minuteOf(now));
    },
    get nextStatus() {
      const now = wall();
      const next = nextRing(alarms[selected], now);
      if (!Number.isFinite(next)) return '打开圆屏开关，试一次提醒';
      const date = new Date(next * 1000);
      return '下次提醒 · ' + (dayOf(now) === dayOf(date) ? '今天 ' : '明天 ') + clockText(minuteOf(date));
    },
    get timerStatus() {
      const time = seconds();
      return timeText(Math.floor(time / 60), time % 60) + ' · ' + (captions[phase()] || '待机');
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
