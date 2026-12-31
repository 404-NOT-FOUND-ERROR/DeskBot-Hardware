// The browser reads exported receipts. Only the original local task can access hardware.
function renderReleaseCandidate(selectPreview) {
  const ui = id => byId('release-' + id);
  const sources = {installed: guide.release_candidate, offline: guide.release_offline};
  const labels = guide.motion_workbench.labels;
  const names = values => values.map(key => labels[key] || key).join('、') || '无';
  const size = bytes => bytes.toLocaleString('zh-CN') + ' B';
  const short = hash => hash.slice(0, 12) + '…';
  const gateNames = {face_checks:'表情专项', voice_checks:'语音代码', doctor:'环境预检', build:'构建',
    artifact_check:'产物核对', install:'安装回读', reconnect:'重连', automatic_regression:'自动回归',
    performance:'性能', manual_screen:'实屏', manual_three_round_voice:'三轮问答'};
  const state = {passed:'通过', failed:'需复测', warning:'关注', pending:'待确认'};
  const stages = {built:'已构建 · 未装机', 'installed-awaiting-validation':'已装机 · 待验收',
    'installed-accepted':'同版验收通过', 'installed-needs-review':'已装机 · 需要复测',
    restored:'已恢复上一版 · 待复测', 'recovery-running':'恢复进行中', 'recovery-failed':'恢复中断 · 待核对'};
  const recoveryState = {passed:'restored', running:'recovery-running', failed:'recovery-failed'};
  const validHash = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
  const validBoot = value => typeof value === 'string' && /^boot-[0-9a-f]{32}$/.test(value);
  const positive = n => Number.isSafeInteger(n) && n > 0;
  const validNames = array => Array.isArray(array) && array.every(k => typeof k === 'string' && /^[a-z][a-z0-9_]*$/.test(k));
  const appBytes = guide.board.partitions.find(part => part.name === 'ota_0').bytes;
  const budgetOrder = ['failed','warning','pending','passed'];
  const host = ['face_checks','voice_checks','doctor','build','artifact_check'];
  const file = ui('file');
  const commandFor = r => 'python scripts/dev-task.py recover ' + r.task_run;

  function valid(r) {
    const {build:b, motion:m, target:t, shape:s, voice:v, installation:d, gates:g, performance:p, recovery:a} = r;
    if (r.schema !== sources.installed.schema || !Object.hasOwn(stages, r.status) ||
        typeof r.task_run !== 'string' || !/^task-[a-z0-9_]{8}$/.test(r.task_run) ||
        !/^build-[a-z0-9_]{8}$/.test(b.run) || b.profile !== 'body-n32r16' ||
        !guide.build_recipes.some(x => x.id === b.recipe) || b.frame_deadline !== true ||
        !positive(b.artifact_count) || !positive(b.app_bytes) || !positive(b.app_headroom_bytes) ||
        !['id','chip','board','flash_bytes','psram_bytes','minimum_app_headroom_bytes'].every(k => t[k] === guide.board[k]) ||
        !Object.keys(guide.board.assets).every(k => t.assets[k] === guide.board.assets[k]) ||
        b.app_headroom_bytes < guide.board.minimum_app_headroom_bytes || b.app_bytes + b.app_headroom_bytes !== appBytes ||
        s.format !== 'DFM1' || s.canvas !== 360 || s.semantics !== m.semantic_count ||
        !positive(s.package_bytes) || s.package_bytes + s.partition_free_bytes !== guide.board.assets.bytes ||
        s.partition_free_bytes < 0 || typeof s.role_id !== 'string' ||
        r.candidate_id !== 'candidate-' + b.run + '-' + s.binary_sha256.slice(0,10) ||
        !['deskbot.procedural_motion/v2','deskbot.procedural_motion/v3'].includes(m.schema) ||
        (m.schema === 'deskbot.procedural_motion/v3' && (!['cowboy','vampire'].includes(m.character) ||
          !validHash(m.character_raster_sha256) || !validHash(m.speech_adapter_sha256) ||
          m.aliases !== 2 || m.index.aliases.neutral !== 'idle' || m.index.aliases.sleepy !== 'tried')) ||
        m.screen.width !== 360 || m.screen.height !== 360 || !positive(m.transition_ms) ||
        !positive(m.performances) || m.performances !== Object.keys(m.index.clips).length ||
        m.aliases !== Object.keys(m.index.aliases).length || m.performances + m.aliases !== s.semantics ||
        m.index.aliases.sleepy !== 'tried' || !positive(m.sparse_poses) || m.sparse_poses < 2 * m.performances ||
        Object.keys(m.index.aliases).some(key => Object.hasOwn(m.index.clips,key)) ||
        !Object.values(m.index.aliases).every(id => Object.hasOwn(m.index.clips, id)) ||
        v.transport_component !== 'deskbot-display/esp_udp.cc' || v.session_cleanup !== true ||
        v.session_watchdog !== true || ![b.app_sha256,b.app_elf_sha256,v.transport_sha256,v.application_sha256,
          s.image_sha256,s.binary_sha256,s.graph_sha256,m.input_sha256,m.generator_sha256,m.compiled_header_sha256,
          m.renderer_sha256,m.mapping_sha256,m.semantic_sha256,r.sources.build_report_sha256,r.sources.package_report_sha256,
          r.sources.task_manifest_sha256,r.sources.shape_report_sha256,...Object.values(m.index.clips)].every(validHash) ||
        !host.every(k => g[k] === 'passed') || Object.keys(g).length !== Object.keys(gateNames).length) return false;
    if (d === null) {
      if (p !== null || m.differences !== null || !Object.keys(gateNames).every(k => host.includes(k) || g[k] === 'pending') ||
          'readback_sha256' in r.sources || 'sequence_sha256' in r.sources) return false;
      if (r.status === 'built') return a === null && !('recovery_journal_sha256' in r.sources);
      if (a.available !== false || 'command' in a || a.write_scope !== 'app-only' ||
          typeof a.rollback_edition !== 'string' || b.recipe === 'offline-ci' || recoveryState[a.result] !== r.status) return false;
      return a.result === 'passed' ? validBoot(a.boot_id) && a.runtime_nvs_preserved === true &&
        a.app_byte_equal === true && a.static_outside_app_equal === true &&
        [a.app_sha256,a.app_elf_sha256,a.backup_sha256,r.sources.recovery_journal_sha256].every(validHash)
        : !('boot_id' in a) && !('recovery_journal_sha256' in r.sources);
    }
    const delta = m.differences;
    const manual = [g.manual_screen,g.manual_three_round_voice];
    const expected = manual.includes('failed') || g.performance === 'failed' ? 'installed-needs-review' :
      manual.every(k => k === 'passed') && g.performance === 'passed' ? 'installed-accepted' : 'installed-awaiting-validation';
    return b.recipe !== 'offline-ci' && r.status === expected && d.task_run === r.task_run &&
      manual.every(k => ['pending','passed','failed'].includes(k)) && validBoot(d.boot_id) && validBoot(d.install_boot_id) &&
      validHash(d.plan_id) && !('recovery_journal_sha256' in r.sources) && /^build-[a-z0-9_]{8}$/.test(a.rollback_edition) &&
      d.write_scope === 'app-only' && d.nvs_preserved === true && d.resource_partition_preserved === true &&
      d.installed_app_matches_candidate === true && d.candidate_app_matches_build === true &&
      d.app_sha256 === b.app_sha256 && d.app_elf_sha256 === b.app_elf_sha256 &&
      d.resource_image_sha256 === s.image_sha256 && d.resource_graph_sha256 === s.graph_sha256 &&
      d.pinned_package_report_sha256 === r.sources.package_report_sha256 &&
      ['install','reconnect','automatic_regression'].every(k => g[k] === 'passed') &&
      d.basic_steps === 5 && d.tool_steps === 16 && positive(d.dispatches) && positive(d.readback_bytes) &&
      d.readback_bytes >= b.app_bytes && Number.isSafeInteger(d.replies) && d.replies >= 0 &&
      Number.isFinite(Date.parse(d.finished_at)) && g.performance === p.status && Object.hasOwn(state,p.status) &&
      positive(p.checks) && validHash(p.policy_sha256) && Object.keys(p.counts).every(k => Object.hasOwn(state,k)) &&
      Object.values(p.counts).every(n => Number.isSafeInteger(n) && n >= 0) &&
      budgetOrder.find(key => p.counts[key]) === p.status &&
      Object.values(p.counts).reduce((total,n) => total + n,0) === p.checks &&
      (p.status !== 'passed' || (d.replies >= 3 && p.counts.passed === p.checks)) &&
      [p.memory.internal_min,p.memory.dma_largest,p.memory.psram_free].every(Number.isSafeInteger) &&
      a.available === true && a.write_scope === 'app-only' && a.command === commandFor(r) && !('result' in a) &&
      [a.app_sha256,a.app_elf_sha256,a.backup_sha256,r.sources.sequence_sha256,r.sources.readback_sha256].every(validHash) &&
      [delta.added,delta.removed,delta.replaced].every(validNames) && Array.isArray(delta.remapped) &&
      delta.remapped.every(x => x && typeof x.semantic === 'string') && Number.isSafeInteger(delta.app_bytes);
  }

  function display(source) {
    const record = sources[source];
    const {build, shape, gates, motion, voice, installation:device, performance:perf, recovery} = record;
    const installed = source === 'installed', imported = source === 'local';
    const returned = record.status === 'restored';
    const rows = [];
    const current = [['版本',build.run], ['任务',record.task_run + (device ? ' · ' + device.port : '')],
      ['App / ELF', short(build.app_sha256) + ' / ' + short(build.app_elf_sha256)],
      ['App',size(build.app_bytes) + ' · 余 ' + formatCapacity(build.app_headroom_bytes)],
      ['DFM1',formatCapacity(shape.package_bytes) + ' · 余 ' + formatCapacity(shape.partition_free_bytes)],
      ['资源镜像',short(shape.image_sha256) + (device ? ' · 保留原分区' : '')]];
    const rollback = [];
    if (device) {
      const delta = motion.differences, ram = perf.memory;
      rows.push(['上版 → 本版', recovery.rollback_edition + ' → ' + build.run + ' · App ' +
        (delta.app_bytes > 0 ? '+' : '') + size(delta.app_bytes)],
        ['表演差异', '新增 ' + names(delta.added) + ' · 替换 ' + names(delta.replaced) +
          ' · 移除 ' + names(delta.removed) + (delta.renderer_changed ? ' · 播放器已更新' : ' · 播放器沿用')],
        ['语义映射', (delta.remapped.map(x => (labels[x.semantic] || x.semantic) + ' ' + (x.before || '独立') +
          ' → ' + (x.after || '独立')).join('、') || '别名沿用，困倦和疲惫共用动作') +
          (delta.routing_changed ? ' · 情绪与底座联动源码有更新' : '')]);
      current.push(['安装开机',device.install_boot_id], ['观测开机',device.boot_id],
        ['SRAM 最低',size(ram.internal_min)], ['连续 DMA',size(ram.dma_largest)], ['PSRAM 空闲',size(ram.psram_free)],
        ['待机送屏',perf.idle_lcd ? '最慢窗口 P95 ' + perf.idle_lcd.max_window_p95_us / 1000 + ' ms' : '待采集']);
      rollback.push(['版本',recovery.rollback_edition], ['基线记录',recovery.baseline_run],
        ['App / ELF',short(recovery.app_sha256) + ' / ' + short(recovery.app_elf_sha256)],
        ['回退备份',short(recovery.backup_sha256)], ['资源镜像',short(shape.image_sha256) + ' · 两版共用']);
    } else if (returned) {
      rollback.push(['已恢复',recovery.rollback_edition], ['新开机',recovery.boot_id],
        ['App / ELF',short(recovery.app_sha256) + ' / ' + short(recovery.app_elf_sha256)],
        ['回退备份',short(recovery.backup_sha256)], ['运行存档','恢复前后一致'], ['配套资源','沿用原分区']);
    }
    rows.push(['构建',build.recipe + ' · ' + build.artifact_count + ' 项归档产物核对通过'],
      ['实时预览',motionMatches(record) ? '动作表、生成器、播放器、轮廓、口型与情绪映射均和预览一致' : '这份候选和当前预览有差异，请按构建编号核对动作源与播放器。'],
      ['小智语音',voice.transport_component + ' · ' + short(voice.transport_sha256) + ' · 会话清理与看门狗已核对']);
    if (device) {
      const when = new Date(device.finished_at).toLocaleString('zh-CN', {hour12:false});
      rows.push(['安装回读',when + ' · 备份上一版后写入 App，逐字节核对 ' + size(device.readback_bytes) + '（含扇区尾部）。NVS 和资源区与写入前一致。'],
        ['同版验证',device.basic_steps + ' 步基础检查 · ' + device.tool_steps + ' 步工具回归 · ' + device.dispatches +
          ' 次表情派发 · 已采集 ' + device.replies + ' 轮问答'],
        ['性能预算',Object.entries(perf.counts).map(([k,n]) => n + ' 项' + (k === 'pending' ? '待采' : state[k])).join(' · ')]);
    } else if (returned) {
      rows.push(['恢复结果',recovery.rollback_edition + ' 已启动。App 回读通过，配套资源和恢复前的存档保持一致。'],
        ['下一步','按新开机编号核对角色、菜单、闹钟和备忘录，再试三轮小智问答与底座转向。']);
    } else if (recovery) {
      rows.push(['恢复目标',recovery.rollback_edition + ' · 仅恢复 App'],
        ['下一步','先查看原任务的恢复日志与设备状态，按回读结果接续。当前版本待核对。']);
    } else {
      const before = sources.installed.motion.index.clips, after = motion.index.clips;
      const edits = Object.keys(after).filter(k => before[k] !== after[k]).concat(Object.keys(before).filter(k => !after[k]));
      rows.push(['对照装机版', sources.installed.build.run + ' · ' + (edits.length ? '动作变化 ' + names(edits) : '各段动作一致')],
        ['下一步',build.recipe === 'offline-ci' ? '回环版用于电脑验证。准备装机时，沿用这套动作，用本机配对生成诊断版。' :
          '接入原安装任务，核对设备、配对、资源镜像和回退点。装机后采集画面、内存与问答。']);
    }
    selectButtons('release-source',source);
    selectPreview(record);
    ui('state').textContent = stages[record.status];
    ui('origin').textContent = (imported ? '本机文件' : installed ? '装机归档' : '回环构建') + ' · ' + build.run;
    ui('file-status').textContent = '';
    ui('candidate-name').textContent = record.candidate_id;
    const character = {cowboy:'流金沙丘 · Cowboy', vampire:'绯夜 · Vampire'}[motion.character];
    ui('candidate-summary').textContent = (character || shape.role_id) + ' · ' + motion.performances + ' 段动作 · ' +
      motion.semantic_count + ' 个语义 · ' + motion.sparse_poses + ' 个姿态点 · ' + motion.transition_ms + ' ms 过渡';
    ui('gates').replaceChildren(...Object.entries(gateNames).filter(([k]) => device || host.includes(k)).map(([k,label]) => {
      const pill = document.createElement('span');
      pill.className='release-pill';
      pill.dataset.state=gates[k];
      pill.textContent=label + ' · ' + state[gates[k]];
      return pill;
    }));
    ui('timeline').replaceChildren(...rows.map(([title,detail]) => {
      const li=document.createElement('li'), strong=document.createElement('strong'), span=document.createElement('span');
      strong.textContent=title;
      span.textContent=detail;
      li.append(strong,span);
      return li;
    }));
    ui('candidate-report').hidden = imported;
    ui('candidate-report').href = guide.root + (installed ? installSample.source : guide.release_offline_path);
    ui('candidate-shape').hidden = shape.image_sha256 !== sources.installed.shape.image_sha256;
    ui('candidate-shape').href = guide.root + sources.installed.shape.preview;
    ui('chart-link').hidden = ui('check-link').hidden = !installed;
    ui('chart-link').onclick = () => ui('performance').click();
    ui('check-link').onclick = () => ui('verify').click();
    ui('detail-heading').textContent = device ? '候选与回退点' : returned ? '恢复后的版本' : '构建信息';
    ui('current-button').parentElement.hidden = !rollback.length;
    ui('rollback-button').textContent = returned ? '恢复结果' : '查看回退点';
    ui('current-button').textContent = recovery && !device ? '原候选' : '当前候选';
    const command = device ? commandFor(record) : '';
    ui('recovery-command').textContent = command;
    ui('copy-status').textContent = '';
    ui('copy-recovery').onclick = command ? () => copyText(command,ui('recovery-command'),ui('copy-status')) : null;
    function setMode(active) {
      ui('meta').replaceChildren(...(active ? current : rollback).map(([key,value]) => {
        const row=document.createElement('div'), dt=document.createElement('dt'), dd=document.createElement('dd');
        dt.textContent=key;
        dd.textContent=value;
        row.append(dt,dd);
        return row;
      }));
      ui('current-button').setAttribute('aria-pressed',String(active));
      ui('rollback-button').setAttribute('aria-pressed',String(!active));
      ui('recovery').hidden = active || !command;
    }
    ui('current-button').onclick = () => setMode(true);
    ui('rollback-button').onclick = () => setMode(false);
    setMode(!returned);
    animateContent(ui('timeline'));
  }
  for (const button of document.querySelectorAll('[data-release-source]')) {
    button.onclick = () => display(button.dataset.releaseSource);
  }
  byId('plan-rollback').onclick = () => {
    display('installed');
    ui('rollback-button').click();
  };
  file.onchange = async () => {
    const selected = file.files[0];
    if (!selected) return;
    try {
      if (selected.size > 1024 * 1024) throw Error();
      const record = JSON.parse(await selected.text());
      if (file.files[0] !== selected) return;
      if (!valid(record)) throw Error();
      sources.local = record;
      document.querySelector('[data-release-source="local"]').hidden = false;
      display('local');
    } catch {
      if (file.files[0] === selected) ui('file-status').textContent = '请选择由 release_candidate.py 导出的同版记录。保留上一次查看的内容。';
    }
  };
  display('installed');
}
