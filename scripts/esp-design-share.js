// Imported data only selects a known local feature after a full manifest comparison.
function renderFeatureShare() {
  const {features, capabilities, creator_example, share} = guide.capability_plan;
  const {manifests, fields} = share;
  const caps = new Map(capabilities.map(c => [c.id, c.name]));
  const recipes = new Map(guide.build_recipes.map(r => [r.id, r]));
  const get = id => byId('share-' + id);
  const picker = get('feature'), config = get('recipe'), file = get('file');
  const result = get('result'), trial = get('trial');
  const includeShape = get('with-shape');
  const filename = id => id + '.share.json';
  let current, manifest, visible = false, localChoice = true;

  function selection(id, withShape) {
    const {shape, ...tool} = manifests[id];
    return withShape ? manifests[id] : {...tool, schema:share.feature_schema};
  }

  function sameKeys(input, expected) {
    return input !== null && typeof input === 'object' && Array.isArray(input) === Array.isArray(expected)
      && Object.keys(input).length === Object.keys(expected).length
      && Object.keys(expected).every(k => Object.hasOwn(input, k));
  }
  function matches(input, expected) {
    if (typeof expected !== 'object') return input === expected;
    return sameKeys(input, expected) && Object.keys(expected).every(k => matches(input[k], expected[k]));
  }

  function facts(manifest) {
    const {screen, target, flash_bytes, psram_bytes, assets, app, revision, shape} = manifest;
    const rows = [
      ['功能版本', revision.slice(0,10)], ['圆屏', screen.width + ' × ' + screen.height],
      ['芯片', target.chip.toUpperCase().replace('32S','32-S')],
      ['Flash / PSRAM', formatCapacity(flash_bytes) + ' / ' + formatCapacity(psram_bytes)],
      ['资源分区', formatCapacity(assets.bytes) + ' · 建议 ' + formatCapacity(assets.soft_limit_bytes) + ' 内'],
      ['应用分区', formatCapacity(app.bytes) + ' · 预留 ' + formatCapacity(app.minimum_headroom_bytes)]
    ];
    if (shape) rows.splice(2, 0,
      ['配套形态', shape.role_id],
      ['分层表情', shape.format + ' · ' + shape.semantics + ' 种'],
      ['资源包', formatCapacity(shape.package_bytes) + ' · 余 ' + formatCapacity(assets.bytes - shape.package_bytes)]);
    get('facts').replaceChildren(...rows.map(([label, text]) => {
      const row = document.createElement('div');
      const dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = label;
      dd.textContent = text;
      row.append(dt, dd);
      return row;
    }));
  }

  function checkRecipe() {
    if (!current) return;
    const {shape} = manifest;
    const available = Object.keys(manifest.recipes).filter(id => !shape || shape.build_recipes.includes(id));
    const realtime = recipes.get(config.value).features.procedural_face;
    get('scope').textContent = shape
      ? (realtime ? '所选配置的主页使用全实时表情。' : '') + '分层形态可在本机单独试播。'
      : '这份清单只分享功能，表情沿用接收方的选择。';
    const ok = available.includes(config.value);
    result.dataset.state = ok ? 'matched' : 'unavailable';
    result.textContent = ok ? (recipes.get(config.value).pairing === 'loopback'
      ? '电脑可试用。回环构建已收录这页，用于核对固件产物。'
      : '电脑可试用。所选配置已收录这页，可用本机配对继续构建。')
      : (available.length ? '电脑可试用。当前配置还没收录这页，可选' +
        available.map(id => '「' + recipes.get(id).name + '」').join('、') + '。' : '目前可在电脑上试用。');
    get('command').textContent = 'python scripts/dev-feature.py --validate-share ' +
      filename(current.id) + ' --recipe ' + config.value + '\n' + current.commands.check;
  }

  function refreshManifest() {
    manifest = selection(current.id, includeShape.checked);
    const {shape, assets} = manifest;
    get('shape-info').hidden = !shape;
    if (shape) {
      const side = size => size.width + ' × ' + size.height;
      get('shape-name').textContent = '高清分层 · ' + side(shape.master_canvas) + ' → ' + side(shape.canvas);
      get('shape-usage').max = assets.bytes;
      get('shape-usage').value = shape.package_bytes;
      get('shape-size').textContent = '资源包占用 ' + formatCapacity(shape.package_bytes) + ' / ' +
        formatCapacity(assets.bytes) + (shape.package_bytes > assets.soft_limit_bytes ? ' · 超出建议容量' : '');
      get('shape-preview').href = guide.root + share.shape_preview;
      get('shape-report').href = guide.root + share.shape_report;
    }
    get('json').textContent = JSON.stringify(manifest, null, 2);
    facts(manifest);
    checkRecipe();
  }

  function resetTrial() {
    if (current && visible) mountTrial(trial, current);
  }

  function render(item, received, message = '', withShape = localChoice) {
    file.value = '';
    current = item;
    manifest = null;
    includeShape.checked = withShape;
    includeShape.disabled = received;
    get('local').hidden = !received;
    picker.disabled = received;
    config.disabled = get('save').disabled = !item;
    get('info').hidden = get('reset').hidden = get('facts').hidden = !item;
    get('empty').hidden = Boolean(item);
    get('details').open = false;
    trial.replaceChildren();
    if (!item) {
      delete trial.dataset.page;
      picker.selectedIndex = -1;
      get('status').textContent = '收到的清单 · 待核对';
      get('try').textContent = get('command').textContent = get('json').textContent = '';
      get('facts').replaceChildren();
      get('empty').textContent = '打开同版清单后，圆屏会显示对应的本机作品。';
      result.dataset.state = 'mismatch';
      result.textContent = message;
      return;
    }
    picker.value = item.id;
    // Reserve the same height before and after lazy mounting, including on anchor jumps.
    trial.dataset.page = item.page;
    const local = manifests[item.id];
    if (!received) config.value = Object.keys(local.recipes)[0] || config.options[0].value;
    get('status').textContent = (received ? '收到的清单 · 本机同版 · ' : '本机作品 · ') + item.name;
    get('story').textContent = item.request;
    get('caps').replaceChildren(...item.capabilities.map(id => {
      const a = document.createElement('a');
      a.href = '#capabilities/' + id;
      a.textContent = caps.get(id);
      return a;
    }));
    get('owner').textContent = item.state;
    get('source').href = '#feature-templates/' + item.id;
    get('create').href = '#creator-workbench/' + item.id;
    get('try').textContent = item.try;
    refreshManifest();
    resetTrial();
  }

  function receive(data) {
    const reject = message => render(null, true, message);
    if (![share.schema, share.feature_schema].includes(data?.schema) || typeof data.feature !== 'string')
      return reject('请选择「下载作品清单」保存的 JSON 文件。');
    if (!Object.hasOwn(manifests, data.feature))
      return reject('本机尚未登记这个功能，请同步作品对应的项目版本。');
    const withShape = data.schema === share.schema;
    const expected = selection(data.feature, withShape);
    if (!sameKeys(data, expected)) return reject('清单字段有变化，请从分享页重新导出。');
    const diff = Object.keys(fields).filter(k => Object.hasOwn(expected,k) && !matches(data[k], expected[k]));
    if (diff.length) {
      reject('与本机有差异 · ' + diff.map(k => fields[k]).join('、') +
        '。请同步作品对应的项目版本，再打开清单。');
      const detail = [features[expected.feature].name + ' · 待核对'];
      if (diff.includes('shape')) {
        const changed = Object.entries(share.shape_fields)
          .filter(([k]) => !matches(data.shape?.[k], expected.shape[k])).map(([,label]) => label);
        if (!sameKeys(data.shape, expected.shape)) changed.push('清单字段');
        detail.push('形态差异 · ' + changed.join('、'));
      }
      if (diff.includes('revision') && typeof data.revision === 'string' && /^[0-9a-f]{64}$/.test(data.revision)) {
        detail.push('收到的版本 ' + data.revision.slice(0,10), '本机版本 ' + expected.revision.slice(0,10));
      }
      const ids = data.capabilities;
      if (diff.includes('capabilities') && Array.isArray(ids) && new Set(ids).size === ids.length &&
          ids.every(c => typeof c === 'string' && /^[a-z][a-z0-9-]{0,63}$/.test(c))) {
        const describe = (label, a, b) => {
          const names = a.filter(id => !b.includes(id)).map(id => caps.get(id) || id + '（本机未登记）');
          if (names.length) detail.push(label + ' · ' + names.join('、'));
        };
        describe('收到的作品多用到', ids, expected.capabilities);
        describe('本机作品多用到', expected.capabilities, ids);
      }
      get('empty').textContent = detail.join('\n');
      return;
    }
    render(features[expected.feature], true, '', withShape);
  }

  picker.replaceChildren(...Object.values(features).map(f => new Option(f.name, f.id)));
  config.replaceChildren(...Array.from(recipes, ([id, r]) => new Option(r.name + ' · ' + id, id)));
  config.onchange = checkRecipe;
  includeShape.onchange = () => {
    localChoice = includeShape.checked;
    get('status').textContent = '本机作品 · ' + current.name;
    refreshManifest();
  };
  picker.onchange = () => {
    history.replaceState(null, '', '#feature-share/' + picker.value);
    render(features[picker.value], false);
  };
  get('save').onclick = () => {
    if (!current) return;
    downloadJson(manifest, filename(current.id));
    get('status').textContent = '可在另一份指南打开 ' + filename(current.id);
  };
  get('open').onclick = () => file.click();
  file.onchange = async () => {
    const chosen = file.files[0];
    if (!chosen) return;
    let data;
    try { data = JSON.parse(await chosen.text()); } catch { data = null; }
    if (file.files[0] === chosen) receive(data);
  };
  get('reset').onclick = resetTrial;
  get('shell').onclick = () => showJourney('shell');
  function openLocal() {
    const [section, key] = location.hash.slice(1).split('/');
    const id = section === 'feature-share' && Object.hasOwn(manifests, key) ? key : creator_example.report.feature;
    render(features[id], false);
    if (section === 'feature-share' && key) byId(section).scrollIntoView();
  }
  get('local').onclick = openLocal;
  window.addEventListener('hashchange', () => { if (location.hash.startsWith('#feature-share/')) openLocal(); });
  openLocal();
  // Start the extra simulator only when the share panel comes into view.
  const observer = new IntersectionObserver(entries => {
    if (!entries.some(e => e.isIntersecting)) return;
    visible = true;
    observer.disconnect();
    resetTrial();
  });
  observer.observe(byId('feature-share'));
}
