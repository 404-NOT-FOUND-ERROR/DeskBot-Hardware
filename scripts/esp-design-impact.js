    function renderImpact() {
      const ui = key => byId('impact-' + key);
      const {files, capabilities} = guide.impact;
      const caps = new Map(guide.capability_plan.capabilities.map(item => [item.id, item]));
      const hostNames = new Map(Object.values(files).flatMap(report => report.host_checks.map(h => [h.id, h.name])));
      const examples = {
        head_touch: modules.get('daily-interaction').sources.head_touch,
        interaction_policy: modules.get('daily-interaction').sources.interaction_policy,
        clock_state: modules.get('display-menu').sources.clock_state,
        storage: modules.get('device-memo').sources.storage,
      };
      const notes = {
        head_touch: '先试轻触一次，再试连续三次。看它能否分清，你是想摸摸它，还是想和它说话。',
        interaction_policy: '摸头能否唤醒小智、到点能否开口，都在这里判断。改完手势，还要听一听待机和聊天时的两种提醒。',
        clock_state: '番茄钟和闹钟共用计时状态。一个暂停、另一个响起时，两边都应记得原来的约定。',
        storage: '语音和圆屏读写同一份备忘录。把第九条说给它听，再看列表里留下了哪八条。',
      };
      const basename = path => path.split('/').pop();
      function node(tag, text) {
        const el = document.createElement(tag);
        if (text) el.textContent = text;
        return el;
      }
      function link(text, hash) {
        const a = node('a', text);
        a.href = '#' + hash;
        return a;
      }
      function fileLink(path, suffix = '') {
        const a = sourceLink(basename(path) + suffix, path);
        a.title = path;
        return a;
      }
      function moduleLink(id) {
        if (hostNames.has(id)) return sourceLink(hostNames.get(id), 'contracts/dev-modules.v1.json');
        const a = link(modules.get(id).name, 'module-detail');
        a.addEventListener('click', () => showModule(id));
        return a;
      }
      function group(label, options) {
        const el = node('optgroup');
        el.label = label;
        for (const [value, name] of options) el.append(new Option(name, value));
        ui('select').append(el);
      }
      group('按能力查全部来源', [...caps].map(([id, item]) => ['capability/' + id, item.name]));
      const paths = Object.keys(files).sort((a,b) => basename(a).localeCompare(basename(b)));
      const names = paths.map(basename);
      group('按文件查影响', paths.map((p,i) => ['file/' + p,
        names.indexOf(names[i]) === names.lastIndexOf(names[i]) ? names[i] : p]));

      function track(label, items) {
        if (!items.length) return;
        const entry = node('div'), content = node('dd');
        content.append(...items);
        entry.append(node('dt', label), content);
        ui('track').append(entry);
      }
      function action(section, title, kind, text, why, links, opened) {
        const row = node('details'), summary = node('summary', title);
        summary.append(node('small', kind));
        const reason = node('p', why);
        reason.className = 'quiet';
        const sources = node('div');
        sources.className = 'links';
        sources.append(...links);
        row.append(summary, node('p', text));
        if (why) row.append(reason);
        row.append(sources);
        row.open = opened;
        ui(section).append(row);
      }
      function show(key) {
        const cap = key.startsWith('capability/') ? key.slice(11) : '';
        const path = key.startsWith('file/') ? key.slice(5) : '';
        const report = caps.has(cap) ? capabilities[cap] : Object.hasOwn(files, path) ? files[path] : null;
        if (!report) return;
        ui('select').value = key;
        const example = Object.keys(examples).find(id => examples[id] === path);
        selectButtons('impact', example || '');
        ui('note').hidden = !example;
        ui('note').textContent = notes[example] || '';
        for (const id of ['source','track','edges','paths','scenes','templates','status']) ui(id).replaceChildren();
        const inputs = Object.keys(report.registrations);
        ui('kind').textContent = cap ? '能力来源 · ' + inputs.length + ' 份文件' : '拟改文件';
        ui('source').append(cap ? caps.get(cap).name : fileLink(path));
        if (cap) track('选一份单独查看', inputs.map(p => link(basename(p), 'impact/file/' + p)));
        const names = ids => ids.map(id => caps.get(id).name).join('、');
        const capabilityLink = id => link(caps.get(id).name, 'capabilities/' + id);
        const groups = report.modules;
        track('电脑工具', report.host_checks.map(item => moduleLink(item.id)));
        track('实现与接口', groups.direct.map(moduleLink));
        track('引用方', groups.consumers.map(moduleLink));
        track('检查与预览', groups.supporting.map(moduleLink));
        track('直接关联的能力', report.capabilities.map(capabilityLink));
        const indirect = Object.keys(report.via_includes);
        track('引用这些文件的能力', indirect.map(capabilityLink));
        track('沿场景一起试', report.related.map(capabilityLink));
        const refs = report.references;
        ui('refs').hidden = refs.length === 0;
        ui('refs').open = refs.length <= 4;
        ui('refs').querySelector('summary').textContent = '源码引用 · ' + refs.length + ' 处';
        for (const edge of refs) {
          const row = node('p');
          row.append(fileLink(edge.path, ' 第 ' + edge.line + ' 行'), ' → ', fileLink(edge.includes));
          ui('edges').append(row);
        }
        ui('roles').open = false;
        for (const [file, owners] of Object.entries(report.registrations)) {
          const row = node('p');
          row.append(sourceLink(file, file));
          for (const [id, roles] of Object.entries(owners)) {
            row.append(node('br'), moduleLink(id), ' · ', node('code', roles.join('、')));
          }
          ui('paths').append(row);
        }
        const filename = ui('select').selectedOptions[0].text;
        const query = 'python scripts/dev-impact.py ' + (cap ? '--capability ' + cap : '--file "' + filename + '"') + ' --json';
        const commands = [query, ...report.commands];
        const brief = ['改动范围', ...inputs];
        if (report.capabilities.length) brief.push('直接关联 · ' + names(report.capabilities));
        if (indirect.length) brief.push('引用方能力 · ' + names(indirect));
        if (report.related.length) brief.push('一起复测 · ' + names(report.related));
        for (const edge of refs) brief.push(edge.path + ':' + edge.line + ' → ' + edge.includes);
        brief.push('', '建议运行', ...commands);
        for (const check of report.host_checks) {
          action('scenes', check.name, '电脑检查', check.expectation, '',
            [sourceLink('检查入口', 'contracts/dev-modules.v1.json')], true);
          brief.push(check.name + ' · ' + check.expectation);
        }
        if (report.scenarios.length) brief.push('', '场景复测');
        for (const item of report.scenarios) {
          const scenario = modules.get(item.module).scenarios[item.id];
          const details = [scenario.precondition, ...item.expectations].filter(Boolean).join(' ');
          const steps = (scenario.trace_steps || []).map(step => step.label).join(' → ');
          const why = steps || '复测来源';
          action('scenes', item.title, '场景', details, why, item.files.map(p => fileLink(p)), true);
          brief.push(item.title + ' · ' + details);
          if (steps) brief.push('python scripts/dev-module.py ' + item.module + ' trace --scenario ' + item.id);
        }
        if (report.templates.length) brief.push('', '结合使用场景选测');
        for (const [i,item] of report.templates.entries()) {
          const via = item.via.length ? '用到' + names(item.via) : '';
          const role = item.runnable ? '功能样板' : '组合建议';
          const why = [via, item.files.length ? '共用或引用下方文件' : ''].filter(Boolean).join('，');
          const links = [link(item.runnable ? '打开样板' : '看场景组合', 'feature-templates/' + item.id)];
          links.push(...item.files.map(p => fileLink(p)));
          action('templates', item.name, role, item.check, why, links, !i && !report.scenarios.length);
          brief.push(role + ' · ' + item.name + ' · ' + item.check);
        }
        ui('empty').hidden = !!(report.scenarios.length || report.templates.length || report.host_checks.length);
        ui('commands').textContent = commands.join('\n');
        ui('text').textContent = brief.join('\n');
        ui('brief').open = false;
        animateContent(ui('map'));
      }
      function select(key) {
        const hash = '#impact/' + key;
        if (location.hash !== hash) history.pushState(null, '', hash);
        show(key);
      }
      function open() {
        if (!/^#impact(\/|$)/.test(location.hash)) return;
        show(location.hash.slice(8) || 'file/' + examples.head_touch);
        byId('impact').scrollIntoView();
      }
      for (const button of ui('options').querySelectorAll('[data-impact]')) {
        button.addEventListener('click', () => select('file/' + examples[button.dataset.impact]));
      }
      ui('select').addEventListener('change', event => select(event.target.value));
      ui('copy').addEventListener('click', () => copyText(ui('text').textContent, ui('text'), ui('status')));
      window.addEventListener('hashchange', open);
      show('file/' + examples.head_touch);
      open();
    }
