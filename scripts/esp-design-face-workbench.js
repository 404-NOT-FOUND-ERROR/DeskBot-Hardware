function motionMatches(record, theme = record.motion.character) {
  const w = guide.motion_workbench, release = record.motion, preview = w.themes[theme];
  return Boolean(preview && release.schema === 'deskbot.procedural_motion/v3' && theme === release.character &&
    preview.source_sha256 === release.input_sha256 && preview.generator_sha256 === release.generator_sha256 &&
    preview.compiled_header_sha256 === release.compiled_header_sha256 && w.renderer_sha256 === release.renderer_sha256 &&
    w.character_raster_sha256 === release.character_raster_sha256 &&
    w.speech_adapter_sha256 === release.speech_adapter_sha256 && w.mapping_sha256 === release.mapping_sha256);
}

function renderMotionWorkbench() {
  const source = guide.motion_workbench, labels = source.labels, actions = source.actions;
  let theme = source.character || 'cowboy';
  let data = source.data;
  let names = data.semanticOrder, rules = data.lifecycle;
  const canvas = byId('motion-canvas'), context = canvas.getContext('2d', {alpha:false});
  const image = context.createImageData(360, 360), select = byId('motion-semantic');
  const themeSelect = byId('motion-theme'), speechButton = byId('motion-speak');
  const mirror = byId('motion-mirror'), color = byId('motion-color');
  let runtime;
  const base = {LOOK_AROUND:'张望', CAT_NUZZLE:'蹭蹭', SHARK_HEAD:'摇头', SHARK_HEAD_DECAY:'轻摇头', BEAT_SWING:'摇摆'};
  const clipId = name => data.aliases[name] || name;
  const themeDrafts = new Map(Object.keys(source.themes).map(name => [name, new Map()]));
  let drafts = themeDrafts.get(theme);
  let candidate = guide.release_candidate;
  const current = () => clipId(select.value);
  const firstColor = clip => '#' + clip.keys[0][1].eyeColor.map(n => Math.round(n).toString(16).padStart(2, '0')).join('');
  let paused = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let visible = false, ticket = null, previous = 0, playlist = null;
  let pointer = null, lastActive = rules.idle, speechPreview = false, speechClock = 0;
  function playerFor(selectedTheme) {
    const bytes = Uint8Array.from(atob(source.themes[selectedTheme].wasm), ch => ch.charCodeAt(0));
    const player = new WebAssembly.Instance(new WebAssembly.Module(bytes), {
      wasi_snapshot_preview1: {fd_close:()=>8, fd_seek:()=>8, fd_write:()=>8},
    }).exports;
    player._initialize();
    if (!player.init()) throw Error(selectedTheme + ' 表情播放器初始化失败');
    return player;
  }
  runtime = playerFor(theme);
  function paint() {
    const address = runtime.draw();
    if (!address) throw Error('RGB565 帧绘制失败');
    const pixels = new Uint16Array(runtime.memory.buffer, address, 360 * 360);
    for (let i = 0; i < pixels.length; ++i) {
      const p = pixels[i], at = i * 4;
      image.data[at] = (p >> 11) * 255 / 31;
      image.data[at+1] = ((p >> 5) & 63) * 255 / 63;
      image.data[at+2] = (p & 31) * 255 / 31;
      image.data[at+3] = 255;
    }
    context.putImageData(image, 0, 0);
    const phase = ['待机', '进入', '动作主体', '收尾'][runtime.phase()];
    if (runtime.phase() !== 3) lastActive = names[runtime.current()];
    const name = lastActive;
    const mouth = runtime.speech_open();
    canvas.dataset.mouth = mouth.toFixed(3);
    byId('motion-status').textContent = (phase === '待机' ? '' : labels[name] + ' · ') + phase + ' · ' + runtime.elapsed() + ' ms' +
      (speechPreview ? ' · 扬声器口型模拟' : '');
    canvas.dataset.phase = String(runtime.phase());
  }
  function describe() {
    const name = select.value, id = current(), clip = data.clips[id], edit = drafts.get(id);
    mirror.checked = edit?.mirror ?? clip.mirror;
    color.value = edit?.color ?? firstColor(clip);
    const loop = rules.continuous.includes(name) || clip.loop;
    const where = actions[name] ? '底座' + base[actions[name]] : name === 'insert' ? '底座重新接入时触发' : '单独播放';
    const refs = names.filter(n => n !== name && clipId(n) === id).map(n => labels[n]);
    byId('motion-source').href = guide.root + 'assets/procedural-face/themes/' + theme + '.json';
    byId('motion-source-summary').textContent = [
      labels[name] + ' → ' + id, clip.keys.length + ' 个姿态点', clip.keys.at(-1)[0] + ' ms 主体',
      loop ? '持续循环' : '播完回待机', where, refs.length ? '与' + refs.join('、') + '共用动作' : '',
    ].filter(Boolean).join(' · ');
    byId('motion-diff').textContent = drafts.size ?
      '草稿变更 ' + [...drafts.keys()].map(key => labels[key]).join('、') + '。共用动作的语义一起更新。' :
      (motionMatches(candidate, theme) ? '已对齐 ' + candidate.build.run + ' · v3 动作表' :
        labels[select.value] + ' · v3 动作表 · ' + source.themes[theme].source_sha256.slice(0,12)) +
      ' · ' + Object.keys(data.clips).length + ' 段表演 · ' + names.length + ' 个语义 · ' +
      Object.values(data.clips).reduce((sum, clip) => sum + clip.keys.length, 0) + ' 个姿态点 · ' + rules.transitionMs + ' ms 过渡' +
      ' · 构建指纹 ' + source.themes[theme].fingerprint_sha256.slice(0,12);
    canvas.dataset.buildFingerprint = source.themes[theme].fingerprint_sha256;
  }
  function start() {
    if (ticket === null && !paused && visible && !document.hidden) ticket = requestAnimationFrame(frame);
  }
  function setPaused(value) {
    paused = value;
    previous = 0;
    byId('motion-pause').textContent = value ? '继续' : '暂停';
    if (value && ticket !== null) { cancelAnimationFrame(ticket); ticket = null; }
    refreshVisibility();
  }
  function play(name, all = false) {
    select.value = name;
    const id = names.indexOf(name);
    if (!runtime.request(id)) throw Error('未找到表情 ' + name);
    playlist = all ? {id, remaining: data.clips[current()].keys.at(-1)[0] + 2 * rules.transitionMs + 180} : null;
    describe();
    paint();
    setPaused(false);
  }
  function advance(ms) {
    if (pointer) runtime.gaze(...pointer);
    if (speechPreview) {
      speechClock += ms;
      const at = speechClock % 2380;
      const pause = (at >= 690 && at < 820) || (at >= 1490 && at < 1760) || at >= 2180;
      const pulse = Math.max(0, Math.sin(at * .039) * .55 + Math.sin(at * .012 + 1.2) * .35 + .4);
      runtime.speech_block(pause ? 0 : Math.round(80 + 150 * pulse), pause ? 0 : Math.round((at % 310) < 95 ? 228 : 65), true, ms);
    }
    runtime.advance(ms);
    if (playlist && (playlist.remaining -= ms) <= 0) {
      if (playlist.id + 1 < names.length) play(names[playlist.id + 1], true);
      else { playlist = null; runtime.cancel(); }
    }
    paint();
  }
  function frame(now) {
    ticket = null;
    if (!visible || paused || document.hidden) { previous = 0; return; }
    if (!previous) previous = now;
    const difference = Math.round(now - previous);
    if (difference >= 24) { previous = now; advance(Math.min(120, difference)); }
    start();
  }
  function edit(kind) {
    playlist = null;
    const id = current(), source = data.clips[id];
    const draft = {...(drafts.get(id) || {mirror: source.mirror})};
    if (kind === 'reset') { draft.mirror = source.mirror; delete draft.color; }
    if (kind === 'color') draft.color = color.value;
    if (kind === 'mirror') draft.mirror = mirror.checked;
    if (draft.color === undefined && draft.mirror === source.mirror) drafts.delete(id);
    else drafts.set(id, draft);
    // The compiled table already incorporates source.mirror.
    if (!runtime.edit(names.indexOf(select.value), draft.mirror !== source.mirror,
        draft.color ? parseInt(draft.color.slice(1),16) : -1)) throw Error('动作无法加载');
    describe();
    paint();
    setPaused(false);
  }
  function installTheme(nextTheme) {
    if (!source.themes[nextTheme]) throw Error('找不到角色主题 ' + nextTheme);
    const semantic = select.value || 'idle';
    playlist = null;
    drafts = themeDrafts.get(nextTheme);
    speechClock = 0;
    theme = nextTheme;
    data = source.themes[theme].data || source.data;
    if (JSON.stringify(data.semanticOrder) !== JSON.stringify(source.data.semanticOrder)) {
      throw Error('角色主题的语义顺序需要与共用映射一致');
    }
    names = data.semanticOrder;
    rules = data.lifecycle;
    runtime = playerFor(theme);
    for (const [id, draft] of drafts) {
      if (!runtime.edit(names.indexOf(id), draft.mirror !== data.clips[id].mirror,
          draft.color ? parseInt(draft.color.slice(1),16) : -1)) throw Error('动作无法加载');
    }
    runtime.init();
    select.value = names.includes(semantic) ? semantic : 'idle';
    runtime.request(names.indexOf(select.value));
    describe();
    paint();
    setPaused(false);
  }
  function setSpeechPreview(value) {
    speechPreview = value;
    speechClock = 0;
    speechButton.setAttribute('aria-pressed', String(value));
    speechButton.textContent = value ? '停止口型模拟' : '模拟扬声器口型';
    if (!value) runtime.speech_reset();
    paint();
  }
  names.forEach(name => select.add(new Option(labels[name] + ' · ' + name, name)));
  for (const name of ['happy', 'surprised', 'thinking', 'listening', 'sleepy', 'tried']) {
    const b = document.createElement('button');
    b.className = 'button';
    b.type = 'button';
    b.textContent = labels[name];
    b.onclick = () => play(name);
    byId('motion-quick').append(b);
  }
  select.onchange = () => play(select.value);
  themeSelect.value = theme;
  themeSelect.onchange = () => installTheme(themeSelect.value);
  byId('motion-play').onclick = () => play(select.value);
  byId('motion-play-all').onclick = () => play(names[0], true);
  byId('motion-cancel').onclick = () => { playlist = null; runtime.cancel(); paint(); setPaused(false); };
  speechButton.onclick = () => setSpeechPreview(!speechPreview);
  byId('motion-pause').onclick = () => setPaused(!paused);
  byId('motion-step').onclick = () => { setPaused(true); advance(40); };
  mirror.onchange = () => edit('mirror');
  color.oninput = () => edit('color');
  byId('motion-reset').onclick = () => edit('reset');
  byId('motion-export').onclick = () => {
    const result = JSON.parse(JSON.stringify(data));
    for (const [id, draft] of drafts) {
      result.clips[id].mirror = draft.mirror;
      if (draft.color) {
        const rgb = draft.color.slice(1).match(/../g).map(pair => parseInt(pair,16));
        for (const [, pose] of result.clips[id].keys) pose.eyeColor = rgb;
      }
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2) + '\n'], {type:'application/json'}));
    link.download = `deskbot-${theme}-motion.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  canvas.onpointermove = event => {
    const rect = canvas.getBoundingClientRect();
    pointer = [Math.round((event.clientX - rect.left) / rect.width * 56 - 28),
               Math.round((event.clientY - rect.top) / rect.height * 40 - 20)];
    if (runtime.gaze(...pointer)) paint();
  };
  canvas.onpointerleave = () => { pointer = null; if (runtime.gaze(0,0)) paint(); };
  function refreshVisibility() {
    const rect = canvas.getBoundingClientRect();
    const next = !document.hidden && rect.bottom > 0 && rect.top < innerHeight;
    if (next !== visible) previous = 0;
    visible = next;
    start();
  }
  const observer = new IntersectionObserver(refreshVisibility);
  observer.observe(canvas);
  for (const event of ['pageshow', 'scroll', 'resize', 'hashchange']) {
    window.addEventListener(event, refreshVisibility, {passive:true});
  }
  document.addEventListener('visibilitychange', refreshVisibility);
  describe();
  paint();
  setPaused(paused);
  return record => { candidate = record; describe(); };
}
