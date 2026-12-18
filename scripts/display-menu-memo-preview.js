'use strict';

function createMemoPreview(ctx, theme, scene, ui) {
  const notes = [];
  const face = theme.memo_face;
  const icon = new Path2D('M8 3h7l5 5v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z M14 3v6h6 M8 13h8 M8 17h6');
  const { sceneRect, contains } = ui;
  const list = sceneRect(scene.list);
  const empty = sceneRect(scene.empty);
  const detail = sceneRect(scene.detail);
  const cancel = sceneRect(scene.cancel);
  const remove = sceneRect(scene.remove);
  const lineHeight = 18;
  const ordered = () => [...notes].reverse().sort((a, b) => Number(a.done) - Number(b.done));
  let scroll = 0;
  let confirm = null;
  let status = '';

  function scrollTo(offset) {
    scroll = Math.max(0, Math.min(offset, notes.length * theme.row_height - list.h));
  }

  function rowAt(point) {
    if (confirm || !contains(list, point)) return undefined;
    return ordered()[Math.floor((point.y - list.y + scroll) / theme.row_height)];
  }

  function drawScrollArc() {
    const content = notes.length * theme.row_height;
    if (content <= list.h) return;
    const half = face.scroll_half_angle * Math.PI / 180;
    const length = Math.max(.16, list.h / content) * half * 2;
    const start = -half + scroll / (content - list.h) * (half * 2 - length);
    ctx.save();
    ctx.lineWidth = face.scroll_stroke;
    ctx.lineCap = 'round';
    for (const [from, to, color] of [[-half, half, face.track], [start, start + length, theme.memo]]) {
      ctx.strokeStyle = color;
      ctx.beginPath();
      ctx.arc(180, 180, face.scroll_radius, from, to);
      ctx.stroke();
    }
    ctx.restore();
  }

  function wrapText(text, width, maxLines, size) {
    ctx.font = size + 'px "Microsoft YaHei", sans-serif';
    const lines = [''];
    for (const char of text) {
      const last = lines.length - 1;
      if (ctx.measureText(lines[last] + char).width <= width) lines[last] += char;
      else if (lines.length < maxLines) lines.push(char);
      else {
        const tail = [...lines[last]];
        while (tail.length && ctx.measureText(tail.join('') + '…').width > width) tail.pop();
        lines[last] = tail.join('') + '…';
        break;
      }
    }
    return lines;
  }

  function drawNote(note, x, y, width) {
    const lines = wrapText(note.text, width, 2, face.body_px);
    lines.forEach((line, index) => {
      const baseline = y + (index - (lines.length - 1) / 2) * lineHeight;
      ui.text(line, x, baseline, note.done ? theme.muted : theme.text, face.body_px, 'left');
      if (note.done) {
        ctx.strokeStyle = theme.muted;
        ctx.beginPath();
        ctx.moveTo(x, baseline);
        ctx.lineTo(x + ctx.measureText(line).width, baseline);
        ctx.stroke();
      }
    });
  }

  function draw() {
    ctx.save();
    const size = face.title_icon_size;
    ctx.translate(180 - size / 2, face.title_y);
    ctx.scale(size / 24, size / 24);
    ctx.strokeStyle = theme.memo;
    ctx.lineWidth = 1.65;
    ctx.lineCap = ctx.lineJoin = 'round';
    ctx.stroke(icon);
    ctx.restore();
    ui.text('备忘录', 180, face.title_y + size + face.title_gap + 9, theme.text, 14);
    const remaining = notes.filter(note => !note.done).length;
    ui.text(remaining ? remaining + ' 项待办' : '暂无待办',
            180, face.summary_y + 7, theme.memo, face.caption_px);
    if (confirm) {
      const lines = wrapText(confirm.text, detail.w, Math.max(1, Math.floor(detail.h / lineHeight)), 14);
      lines.forEach((line, index) => {
        ui.text(line, detail.x + detail.w / 2, detail.y + (index + 0.5) * lineHeight,
                theme.text, 14, 'center', detail.w);
      });
      for (const [button, spec] of [[cancel, scene.cancel], [remove, scene.remove]]) {
        ui.pill(button, spec.text, spec.primary ? theme.memo : theme.track,
                spec.primary ? theme.surface : theme.text);
      }
      return;
    }
    if (notes.length === 0) {
      ui.text(scene.empty.text, empty.x + empty.w / 2, empty.y + empty.h / 2,
              theme.muted, face.caption_px, 'center', empty.w);
      return;
    }
    drawScrollArc();
    ctx.save();
    ctx.beginPath();
    ctx.rect(list.x, list.y, list.w, list.h);
    ctx.clip();
    ordered().forEach((note, index) => {
      const top = list.y + index * theme.row_height - scroll;
      const center = top + theme.row_height / 2;
      const marker = list.x + face.row_inset + face.check_size / 2;
      ctx.strokeStyle = '#ffffff26';
      ctx.beginPath();
      ctx.moveTo(list.x, top + theme.row_height - 1);
      ctx.lineTo(list.x + list.w, top + theme.row_height - 1);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(marker, center, face.check_size / 2 - .5, 0, Math.PI * 2);
      if (note.done) {
        ctx.fillStyle = theme.memo;
        ctx.fill();
        ui.text('✓', marker, center, theme.surface, 13);
      } else ctx.stroke();
      const left = face.row_inset + face.check_size + face.row_gap;
      drawNote(note, list.x + left, center, list.w - left - face.row_inset);
    });
    ctx.restore();
  }

  function tap(start, end, held) {
    if (confirm) {
      if (contains(remove, start) && contains(remove, end)) {
        notes.splice(notes.indexOf(confirm), 1);
        scrollTo(scroll);
        confirm = null;
        status = '已删除';
        return true;
      }
      if (contains(cancel, start) && contains(cancel, end)) {
        confirm = null;
        status = '已取消';
        return true;
      }
      return false;
    }
    const note = rowAt(start);
    if (!note || rowAt(end) !== note) return false;
    if (held) {
      confirm = note;
      status = '删除这条备忘录？';
    } else {
      note.done = !note.done;
      status = note.done ? '已完成' : '已撤销完成';
    }
    return true;
  }

  return {
    draw, tap, scrollTo,
    reset(entering) {
      if (entering) scroll = 0;
      confirm = null;
      status = '';
    },
    add(input) {
      const value = input.replace(/^[ \u3000]+|[ \u3000]+$/gu, '');
      if (!value || /[\p{Cc}\p{Cs}]/u.test(value)) return '请输入一条短笔记';
      if (new TextEncoder().encode(value).length > 128) return '笔记最多 128 字节';
      if (notes.some(note => note.text === value)) return '这条笔记已保存';
      if (notes.length === 8) {
        const oldest = notes.findIndex(note => note.done);
        if (oldest < 0) return '备忘录已满';
        if (notes[oldest] === confirm) confirm = null;
        notes.splice(oldest, 1);
      }
      notes.push({ text: value, done: false });
      return '已保存';
    },
    startScroll(point) { return !confirm && contains(list, point) ? scroll : null; },
    get controls() { return confirm ? [cancel, remove] : [list]; },
    get counter() { return notes.filter(note => !note.done).length + ' / ' + notes.length; },
    get text() { return confirm?.text ?? ordered().map(note => (note.done ? '✓ ' : '○ ') + note.text).join(' · '); },
    get offset() { return scroll; },
    get status() { return status; },
  };
}
