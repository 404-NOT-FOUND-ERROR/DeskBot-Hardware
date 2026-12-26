'use strict';

const MEMO_STATUS_TEXT = {
  exists: '这条笔记已保存',
  empty: '请输入一条短笔记',
  invalid_text: '请输入一条短笔记',
  full: '备忘录已满',
  missing: '这条记录已经不在了',
  no_space: '备忘录存储空间不足',
  storage_error: '备忘录暂不可用',
  save_uncertain: '保存结果待确认，请模拟重启后查看',
};

async function createMemoStore(encoded) {
  if (!encoded) throw new Error('Memo preview is missing the production store module.');
  const bytes = Uint8Array.from(atob(encoded), char => char.charCodeAt(0));
  const module = await WebAssembly.compile(bytes);
  const decoder = new TextDecoder();
  let instance;

  function textAt(pointer) {
    const bytes = new Uint8Array(instance.exports.memory.buffer);
    let end = pointer;
    while (bytes[end]) end += 1;
    return decoder.decode(bytes.subarray(pointer, end));
  }

  function copyIntoMemory(value) {
    const bytes = new TextEncoder().encode(value);
    const pointer = instance.exports.allocate(bytes.length || 1);
    new Uint8Array(instance.exports.memory.buffer, pointer, bytes.length).set(bytes);
    return { pointer, length: bytes.length };
  }

  function load(snapshot) {
    instance = new WebAssembly.Instance(module);
    instance.exports._initialize?.();
    if (snapshot?.length) {
      const pointer = instance.exports.allocate(snapshot.length);
      new Uint8Array(instance.exports.memory.buffer, pointer, snapshot.length).set(snapshot);
      const restored = instance.exports.restore(pointer, snapshot.length);
      instance.exports.deallocate(pointer);
      if (!restored) throw new Error('Memo preview could not restore its saved snapshot.');
    }
  }

  load();
  return {
    list() {
      const status = textAt(instance.exports.list());
      const rows = [];
      for (let index = 0; index < instance.exports.count(); index += 1) {
        rows.push({
          id: instance.exports.noteId(index),
          text: textAt(instance.exports.noteText(index)),
          done: Boolean(instance.exports.noteDone(index)),
        });
      }
      return { status, rows };
    },
    add(value) {
      const input = copyIntoMemory(value);
      return { status: textAt(instance.exports.add(input.pointer, input.length)), id: instance.exports.addedId() };
    },
    done(id, value) {
      return { status: textAt(instance.exports.done(id, value)) };
    },
    remove(id) {
      return { status: textAt(instance.exports.removeNote(id)) };
    },
    snapshot() {
      const size = instance.exports.blobSize();
      const pointer = instance.exports.blob();
      return new Uint8Array(instance.exports.memory.buffer, pointer, size).slice();
    },
    restart() { load(this.snapshot()); },
    get limit() { return instance.exports.limit(); },
    get capacity() { return instance.exports.capacity(); },
    get writes() { return instance.exports.commits(); },
    get fault() { return instance.exports.getFault(); },
    set fault(value) { instance.exports.setFault(value); },
  };
}

if (typeof module !== 'undefined' && module.exports) module.exports = { createMemoStore };

function createMemoPreview(ctx, theme, scene, ui, store) {
  if (!store) throw new Error('Memo preview needs the production store runtime.');
  let notes = [];
  let storeStatus = 'ok';
  const face = theme.memo_face;
  const icon = new Path2D('M8 3h7l5 5v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z M14 3v6h6 M8 13h8 M8 17h6');
  const { sceneRect, contains } = ui;
  const list = sceneRect(scene.list);
  const empty = sceneRect(scene.empty);
  const detail = sceneRect(scene.detail);
  const cancel = sceneRect(scene.cancel);
  const remove = sceneRect(scene.remove);
  const lineHeight = 18;
  let scroll = 0;
  let confirm = null;
  let status = '';
  let receipt = '';

  function memoMessage(code, success) {
    if (code === 'ok') return success;
    if (code === 'too_long') return '笔记最多 ' + store.limit + ' 字节';
    return MEMO_STATUS_TEXT[code] || MEMO_STATUS_TEXT.storage_error;
  }

  function sync() {
    const result = store.list();
    notes = result.rows;
    storeStatus = result.status;
    if (confirm) confirm = notes.find(note => note.id === confirm.id) ?? null;
    scrollTo(scroll);
  }

  sync();

  function scrollTo(offset) {
    scroll = Math.max(0, Math.min(offset, notes.length * theme.row_height - list.h));
  }

  function rowAt(point) {
    if (confirm || !contains(list, point)) return undefined;
    return notes[Math.floor((point.y - list.y + scroll) / theme.row_height)];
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
    if (storeStatus !== 'ok') {
      ui.text('备忘录暂不可用', 180, face.summary_y + 7, theme.memo, face.caption_px);
      ui.text('请重启后查看', 180, empty.y + empty.h / 2, theme.muted, face.caption_px);
      return;
    }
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
    notes.forEach((note, index) => {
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
        const result = store.remove(confirm.id);
        sync();
        receipt = result.status;
        confirm = null;
        status = memoMessage(result.status, '已删除');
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
      const next = !note.done;
      const result = store.done(note.id, next);
      sync();
      receipt = result.status;
      status = result.status === 'ok' ? (next ? '已完成' : '已撤销完成') : memoMessage(result.status);
    }
    return true;
  }

  return {
    draw, tap, scrollTo,
    reset(entering) {
      if (entering) scroll = 0;
      confirm = null;
      status = '';
      sync();
    },
    add(input) {
      const previous = notes;
      const result = store.add(input);
      sync();
      const replaced = result.status === 'ok' && previous.find(old => !notes.some(n => n.id === old.id));
      receipt = replaced ? '已替换「' + replaced.text + '」' : result.status;
      status = memoMessage(result.status, '已保存');
      return result.status;
    },
    fill() {
      const examples = ['给花浇水', '取快递', '修台灯', '还书', '买牛奶', '洗杯子', '寄明信片', '带相机'];
      let added = 0;
      for (let i = 0; notes.length < store.capacity; i++) {
        const code = this.add(examples[i] ?? '示例 ' + (i + 1));
        if (code === 'ok') added++;
        else if (code !== 'exists') return;
      }
      status = added ? '已补入 ' + added + ' 条示例' : '已装满，可试存新待办';
    },
    restart() {
      store.restart();
      confirm = null;
      scroll = 0;
      sync();
      receipt = storeStatus;
      status = memoMessage(storeStatus, '已重启，读回 ' + notes.length + ' 条');
    },
    startScroll(point) { return !confirm && contains(list, point) ? scroll : null; },
    hit(point) {
      if (!confirm) return rowAt(point) ? 'memo-note' : null;
      if (contains(cancel, point)) return 'memo-cancel';
      return contains(remove, point) ? 'memo-remove' : null;
    },
    get controls() { return confirm ? [cancel, remove] : [list]; },
    get receipt() {
      if (receipt === 'ok') return '已核对当前清单';
      if (receipt === 'full') return '8 条待办都在，先勾掉一条再试';
      if (receipt === 'save_uncertain') return '这次写入需要重新读回';
      if (receipt === 'no_space') return '原有记录已保留';
      return MEMO_STATUS_TEXT[receipt] || receipt;
    },
    get counter() { return storeStatus !== 'ok' ? '待读回' : notes.filter(note => !note.done).length + ' / ' + notes.length; },
    get text() { return storeStatus !== 'ok' ? memoMessage(storeStatus) : confirm?.text ?? notes.map(note => (note.done ? '✓ ' : '○ ') + note.text).join(' · '); },
    get offset() { return scroll; },
    get status() { return status; },
    get storageStatus() { return storeStatus; },
  };
}
