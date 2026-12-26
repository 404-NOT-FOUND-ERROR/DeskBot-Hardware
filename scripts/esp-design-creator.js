// Inlined in the offline guide. Only registered features can mount a working preview.
function renderCreator(tasks, verification) {
  const {features, templates, capabilities, idea} = guide.capability_plan;
  const get = id => byId('creator-' + id);
  const catalog = new Map(templates.map(t => [t.id, t]));
  const caps = new Map(capabilities.map(c => [c.id, c]));
  const slug = new RegExp('^' + idea.pattern + '$');
  const reserved = new RegExp('^' + idea.reserved + '$');
  const fields = ['id', 'name', 'request', 'check'];
  const drafts = new Map();
  const example = guide.capability_plan.creator_example;
  let base, target, selected, preview, report, original;
  const feature = id => Object.hasOwn(features, id) ? features[id] : null;
  const values = () => Object.fromEntries(fields.map(k => [k, get(k).value.trim()]));
  const read = () => ({schema:idea.schema, base:base.id, ...values(), capabilities:[...selected]});

  function problem(item, review = false) {
    if (item?.schema !== idea.schema || typeof item.base !== 'string' || !feature(item.base) ||
        !fields.every(k => typeof item[k] === 'string') || !Object.hasOwn(item, 'capabilities') ||
        Object.keys(item).length !== fields.length + 3)
      return '请选择创作工作台保存的想法 JSON。';
    if (!item.request.trim()) return '写下你希望它怎样回应。';
    if (!item.name.trim()) return '给这个功能取个名字。';
    if (!slug.test(item.id) || reserved.test(item.id))
      return '短 ID 用小写字母开头，可加数字和连字符，最多 64 位。';
    if (catalog.has(item.id) && !(review && item.id !== item.base && feature(item.id)))
      return '这个 ID 已有功能在用，请换一个。';
    const ids = item.capabilities;
    if (!Array.isArray(ids) || !ids.length || !ids.every(id => caps.has(id)) || ids.length !== new Set(ids).size)
      return '请从能力地图中选择至少一项本领，每项只选一次。';
    return '';
  }

  function showTrial(item) {
    preview = item;
    get('before').setAttribute('aria-pressed', String(item === base));
    get('after').setAttribute('aria-pressed', String(item === target));
    get('try').textContent = item.try;
    get('source').href = '#feature-templates/' + item.id;
    get('source').textContent = item.name + ' · 查看实现';
    get('scope').textContent = '电脑模拟 · ' + (item.sample_page ? '回环样板' : '日常工具');
    mountTrial(get('trial'), item);
  }

  function row(title, ...content) {
    const block = document.createElement('div');
    const term = document.createElement('dt'), value = document.createElement('dd');
    term.textContent = title;
    value.append(...content);
    block.append(term, value);
    get('diff').append(block);
    return block;
  }

  function delta(name, kind, ids) {
    if (!ids.length) return;
    const links = ids.map(id => {
      const c = caps.get(id);
      const a = document.createElement('a');
      a.textContent = c.name;
      a.href = '#capabilities/' + id;
      a.title = c.owner;
      return a;
    });
    const block = row(name, ...links);
    block.dataset.delta = kind;
    if (kind === 'add') {
      for (const id of ids) {
        const note = document.createElement('p');
        note.textContent = caps.get(id).owner;
        block.lastChild.append(note);
      }
    }
  }

  function compare() {
    const item = target || read();
    const before = base.capabilities, after = item.capabilities;
    get('change').textContent = target ? '改了什么' : '打算怎么改';
    get('diff').replaceChildren();
    delta('沿用', 'keep', before.filter(c => after.includes(c)));
    delta(target ? '新增' : '想加入', 'add', after.filter(c => !before.includes(c)));
    delta(target ? '移出' : '准备移出', 'remove', before.filter(c => !after.includes(c)));
    if (target) {
      const actions = f => catalog.get(f.id).steps[0];
      row('触发动作', actions(base) + ' → ' + actions(target));
      row('谁记住变化', target.state);
      row('改变主意时', target.cancel);
      row('验收动作', target.acceptance);
      if (original) {
        row('最初的想法', original.request);
        if (original.check) row('最初想怎么试', original.check);
        if (original.name !== target.name) row('原定名称', original.name);
        if (original.capabilities.length !== after.length || after.some(c => !original.capabilities.includes(c)))
          row('原定能力', original.capabilities.map(c => caps.get(c).name).join('、'));
      }
    } else {
      row('原来的动作', base.request);
      row(item.name || '希望的变化', item.request || '写下想法后，在这里对照样板。');
      row('验收动作', item.check || '可以留给 Agent 结合需求补齐。');
      row('参考样板的状态', base.state);
      const error = problem(item);
      get('save').disabled = Boolean(error);
      get('copy').disabled = !item.request || !selected.size ||
        Boolean(item.id && (!slug.test(item.id) || reserved.test(item.id) || catalog.has(item.id)));
      get('feedback').textContent = !selected.size ? '请先选一项本领。'
        : error && !get('copy').disabled ? 'Agent 可以根据想法补全名称与 ID。' : error || '保存后可用「打开想法」接着改。';
      get('brief').hidden = true;
      get('brief').textContent = '';
      get('count').textContent = '调整能力 · 已选 ' + selected.size + ' 项';
      for (const b of get('capabilities').children) b.setAttribute('aria-pressed', String(selected.has(b.dataset.ability)));
      drafts.set(base.id, item);
    }
    get('module').onclick = () => showModule((target || base).module);
    get('module').textContent = target ? '查看负责模块' : '查看参考模块';
  }

  function evidence() {
    const checked = target || base;
    const sample = report === example.report;
    const scope = (sample ? '随附记录 · ' : target ? '' : '参考样板 · ') + checked.name;
    const message = text => { get('result').textContent = text; };
    get('task').hidden = get('verify').hidden = true;
    get('task').onclick = get('verify').onclick = null;
    const cases = get('cases');
    cases.hidden = true;
    cases.replaceChildren();
    get('command').textContent = checked.commands.check;
    if (!report) {
      message(scope + ' · 运行下方命令，打开生成的 report.json。' +
        (target ? '模块任务的 manifest.json 可以接着看构建与实机记录。' : '新功能登记后，重新生成指南并打开原来的想法，就能对照两版。'));
      return;
    }
    if (report.schema === 'deskbot.dev_module_check/v1') {
      if (report.feature !== checked.id || report.module !== checked.module) {
        message('这份报告对应其他功能。当前查看「' + checked.name + '」，请选它的专项报告。');
        return;
      }
      if (report.revision !== checked.revision || JSON.stringify(report.tests) !== JSON.stringify(checked.checks)) {
        message((sample ? '随附记录来自早期版本。' : '功能版本或专项清单与指南有差异。') + '运行下方命令，打开当前版本的报告。');
        return;
      }
      if (report.scope === 'host' && Number.isInteger(report.exit_code) &&
          report.result === (report.exit_code === 0 ? 'passed' : 'failed')) {
        const count = sample ? report.cases.length + ' 项测试' : report.tests.length + ' 个测试入口';
        message(scope + ' · 电脑专项' + (report.exit_code === 0 ? '通过' : '失败') + ' · ' +
          count + ' · 版本 ' + checked.revision.slice(0, 10) +
          (target ? '。' + (sample ? catalog.get(target.id).next : '实机体验按装机记录核对。') : '。新想法待实现。'));
        cases.hidden = false;
        const links = checked.checks.map(c => c.split('::')[0]).map(path => [path.split('/').pop(), path]);
        if (sample) links.unshift(['查看本次测试记录', 'docs/esp-design/sip-counter-check.json']);
        renderLinks(cases, links);
        return;
      }
    } else if (tasks.valid(report)) {
      if (report.module_id !== checked.module || (report.recipe && !checked.build_recipes.includes(report.recipe.id))) {
        message('这轮任务属于「' + modules.get(report.module_id).name + '」' +
          (report.recipe?.name ? ' · ' + report.recipe.name : '') + '。请选与「' + checked.name + '」相符的模块和构建配置。');
        return;
      }
      const task = report;
      const completed = task.stages.filter(s => s.state === 'passed').length;
      get('task').hidden = false;
      get('task').onclick = event => { event.preventDefault(); tasks.open(task); };
      const valid = verification.valid(task);
      get('verify').hidden = !valid;
      get('verify').onclick = valid ? () => verification.open(task) : null;
      const details = valid ? task.device.verification.retest?.actions?.map(a =>
        a.title + ' · ' + a.metrics.filter(m => m.status !== 'passed').length + ' 项待核对') : null;
      message('模块记录 · ' + modules.get(task.module_id).name + ' · ' + task.run_id + ' · ' +
        completed + '/' + task.stages.length + ' 个阶段通过。' +
        (task.stages.some(s => s.state === 'failed') ? '有失败阶段，请查看日志。' : '') +
        (task.device?.verification && !valid ? '设备与检查点信息需要核对。' : '') +
        (details?.length ? details.join('，') + '。' : '') + '功能专项另看 report.json。');
      return;
    }
    message('请选择功能专项生成的 report.json 或本机任务的 manifest.json。');
  }

  function view(ref, result = null, saved = null) {
    base = feature(ref);
    target = result && feature(result);
    original = target && saved;
    get('open-status').textContent = target ? (original ? '与同 ID 功能对照' : '可操作示例') : '本页暂存 · 刷新前请保存';
    get('example').setAttribute('aria-pressed', String(Boolean(target && !original)));
    get('new').setAttribute('aria-pressed', String(!target));
    get('story').hidden = !target;
    get('editor').hidden = get('export').hidden = Boolean(target);
    get('after').hidden = !target;
    get('before').textContent = (target ? '' : '参考 · ') + base.name;
    if (target) {
      const info = catalog.get(target.id);
      get('after').textContent = target.name;
      get('quote').textContent = '「' + info.request + '」';
      get('background').textContent = info.story;
      get('existing').textContent = info.existing;
      get('steps').replaceChildren(...info.steps.map(label => {
        const step = document.createElement('span');
        step.textContent = label;
        return step;
      }));
      get('use').onclick = () => edit(target.id);
      get('send').href = '#feature-share/' + target.id;
    } else {
      const draft = saved || drafts.get(ref);
      get('base').value = ref;
      for (const k of fields) get(k).value = draft?.[k] || '';
      selected = new Set(draft?.capabilities || base.capabilities);
    }
    report = target && !original ? example.report : null;
    get('report').value = '';
    compare();
    showTrial(target || base);
    evidence();
  }

  function edit(id, saved) {
    history.replaceState(null, '', '#creator-workbench/' + id);
    view(id, null, saved);
  }
  function openRoute() {
    const [section, ref] = location.hash.slice(1).split('/');
    if (section !== 'creator-workbench' || !feature(ref)) return;
    const wish = byId('feature-create').hash === location.hash ? byId('feature-wish').value.trim() : '';
    const saved = drafts.get(ref);
    view(ref, null, wish && !saved?.request ? {...saved, request:wish} : saved);
    get('workbench').scrollIntoView();
  }
  get('base').replaceChildren(...Object.values(features).map(f => new Option(f.name, f.id)));
  get('base').onchange = () => {
    const ref = get('base').value;
    // Preserve deliberate additions and removals while browsing reference behaviours.
    const choice = new Set(feature(ref).capabilities);
    for (const c of base.capabilities) if (!selected.has(c)) choice.delete(c);
    for (const c of selected) if (!base.capabilities.includes(c)) choice.add(c);
    edit(ref, {...values(), capabilities:[...choice]});
  };
  for (const c of capabilities) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button';
    button.textContent = c.name;
    button.title = c.output;
    button.dataset.ability = c.id;
    button.onclick = () => {
      if (selected.has(c.id)) selected.delete(c.id);
      else selected.add(c.id);
      compare();
    };
    get('capabilities').append(button);
  }
  for (const k of fields) get(k).oninput = compare;
  get('before').onclick = () => showTrial(base);
  get('after').onclick = () => showTrial(target);
  get('reset').onclick = () => showTrial(preview);
  get('example').onclick = () => {
    history.replaceState(null, '', '#creator-workbench');
    view(example.base, example.report.feature);
  };
  get('new').onclick = () => edit(target?.id || base.id);
  get('open').onclick = () => get('file').click();
  get('file').onchange = async () => {
    const file = get('file').files[0];
    if (!file) return;
    let item;
    try { item = JSON.parse(await file.text()); } catch { item = null; }
    if (file !== get('file').files[0]) return;
    get('file').value = '';
    const error = problem(item, true);
    if (error) { get('open-status').textContent = error; return; }
    if (feature(item.id)) {
      history.replaceState(null, '', '#creator-workbench');
      view(item.base, item.id, item);
    } else edit(item.base, item);
  };
  get('copy').onclick = () => {
    const output = get('brief'), item = read();
    if (get('copy').disabled) return;
    const filename = (item.id || 'feature') + '.idea.json';
    output.textContent = [
      '请按 ESPDesign.md 实现这项功能。' + (problem(item) ? '根据想法补全空白的名称或短 ID。' : '') +
        '将下面的 JSON 保存为 ' + filename + '，运行',
      'python scripts/dev-feature.py --from-idea ' + filename,
      '沿草稿 README.md 核对状态、取消、存储和验收，登记后生成指南，交回电脑专项报告和可用的同版记录。',
      '', JSON.stringify(item, null, 2)
    ].join('\n');
    output.hidden = false;
    copyText(output.textContent, output, get('feedback'));
  };
  get('save').onclick = () => {
    const item = read();
    if (problem(item)) return;
    const name = item.id + '.idea.json';
    downloadJson(item, name);
    get('feedback').textContent = '可用「打开想法」继续编辑 ' + name;
  };
  get('report').onchange = async () => {
    const file = get('report').files[0];
    if (!file) return;
    let record;
    try { record = JSON.parse(await file.text()); } catch { record = null; }
    if (file !== get('report').files[0]) return;
    report = record || {};
    evidence();
  };
  window.addEventListener('hashchange', openRoute);
  if (location.hash.startsWith('#creator-workbench/') && feature(location.hash.split('/')[1])) openRoute();
  else view(example.base, example.report.feature);
}
