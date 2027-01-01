// Local teaching model. It never sends commands to a connected device.
(() => {
  const spec = guide.ulemii;
  const area = byId('ulemii-focus');
  const local = id => byId('uf-' + id);
  const commands = [...area.querySelectorAll('[data-focus-action]')];
  const starts = [...area.querySelectorAll('[data-focus-start]')];
  const format = n => [Math.floor(n/60),n%60].map(v => String(v).padStart(2,'0')).join(':');
  let round, revision, minutes, remaining, phase, cues, connected, sharing, shared, speaking, old;
  let mark, last, route, paired, generation, original, witnessed;
  function tick() {
    if (phase !== 'running') return;
    const now = performance.now();
    remaining = Math.max(0, remaining - (now - mark)/1000);
    mark = now;
    if (remaining === 0) finish();
  }
  function finish() {
    phase = 'finished';
    remaining = 0;
    revision++;
    const stored = paired && connected && sharing && witnessed;
    if (stored) shared += minutes;
    if (stored) witnessed=false;
    log('圆屏计时归零',stored ? '洄水镇收到本轮时长。' : '桌上的提醒响起。');
  }
  function log(from, text) {
    last = from;
    local('event').textContent = text;
  }
  function reset() {
    round = revision = cues = shared = 0;
    connected = paired = true;
    generation = 1; original = 0; witnessed = false;
    speaking = sharing = old = false;
    minutes = 25; remaining = minutes * 60;
    phase = 'ready'; route = '';
    log('等待开始','任选一个入口，观察另外两端。');
  }
  function run(action) {
    tick();
    const source = spec.scenarios.find(s => s.id === action);
    if (source) {
      if (['running','paused'].includes(phase)) return paint();
      if (action !== 'body' && !paired) {
        log('等待配对','在当前应用确认连接，或者从圆屏直接开始。');
        return paint();
      }
      if (action !== 'body' && (!connected || speaking)) {
        log('等待桌宠就绪',speaking ? '等小智说完再开始，原来的对话照常继续。' : '连接恢复后，先从设备读回进度。');
        return paint();
      }
      round++; revision+=2; remaining=minutes*60; mark=performance.now();
      route=action; phase='running'; old=action!=='body'; original=generation;
      witnessed=connected && paired && sharing;
      if (route!=='body') cues++;
      log(source.name, source.text);
    } else if (action === 'pause' && phase==='running') {
      phase='paused'; revision++;
      log('圆屏暂停',connected&&paired?'手机和电脑收到同一轮的新进度。':'圆屏保留进度，等重连后再同步。');
    } else if (action === 'resume' && phase==='paused') {
      phase='running'; mark=performance.now(); revision++;
      log('继续专注','沿用原轮次，剩余时间从暂停处往下走。');
    } else if (action === 'cancel' && ['running','paused'].includes(phase)) {
      phase='ready'; revision++; remaining=minutes*60; witnessed=false;
      log('留到下次','这轮提前结束，洄水镇的累计时长保持原值。');
    } else if (action === 'finish' && phase==='running') finish();
    else if (action === 'pair') {
      paired=!paired;
      if(paired) { generation++; connected=true; }
      witnessed=paired && connected && sharing && ['running','paused'].includes(phase);
      log(paired?'新配对已建立':'已断开配对',paired?'同一份应用从圆屏读回进度，旧操作只能留在上一次连接里。':'控制权已收回。桌上的计时继续，手机和电脑等待重新配对。');
    } else if (action === 'reopen') {
      log('重开手机应用', !paired?'应用仍在，重新配对后接续。':connected?'从工作区找回应用，再从桌宠读回当前轮次。':'计时留在桌上，手机等连接恢复。');
    }
    else if (action === 'link') {
      connected=!connected;
      if (connected && sharing && paired) {
        if (witnessed && phase==='finished') { shared+=minutes; witnessed=false; }
        else if (['running','paused'].includes(phase)) witnessed=true;
      }
      log(connected?'重新连接':'连接中断',connected?'先读回圆屏进度，手机和电脑接着这一轮。':'桌上的计时照常继续。现在试试在圆屏上暂停。');
    } else if (action === 'retry' && old) {
      log('旧请求重发',!paired || original!==generation?'旧配对已撤销，当前轮次保持原样。':connected?'操作号已经用过。读回最新进度，表情次数保持原值。':'离线时没有新的动作排队。');
    } else if (action === 'talk') {
      speaking=!speaking;
      log(speaking?'小智在说话':'回到待机',speaking?'尝试从手机开始，看看谁先回应。':'桌宠可以回应新一轮专注。');
    } else if (action === 'town') {
      sharing=!sharing;
      witnessed=sharing && connected && paired && ['running','paused'].includes(phase);
      log('洄水镇', sharing?'本轮自然结束后，镇里会记得一起专注了多久。':'以后完成的时长只留在桌边。');
    } else if (action === 'reset') reset();
    paint();
  }
  function paint() {
    local('from').textContent=last;
    local('stats').textContent=(paired?'配对 '+generation:'已断开')+'  ·  轮次 '+round+'  ·  版本 '+revision+'  ·  开始表情 '+cues+' 次';
    const value = format(Math.ceil(remaining));
    const active = ['running','paused'].includes(phase);
    const word = ({ready:'等你开始',running:'专注中',paused:'已暂停',finished:'本轮完成'})[phase];
    for (const node of ['phone','computer','body']) {
      const online = node==='body'||connected&&paired;
      local(node).textContent=online?value:'−−:−−';
      local(node+'-label').textContent=!online?(paired?'等待读回':'等待配对'):node==='body'&&speaking?'小智在说话':word;
      local(node).parentElement.dataset.lit=String(route===node && online);
    }
    local('town-label').textContent=sharing?'已关联 · 累计 '+shared+' 分钟':'关联已关闭';
    starts.forEach(button => button.disabled=active);
    commands.forEach(button=>{
      const name=button.dataset.focusAction;
      button.disabled=({pause:phase!=='running',resume:phase!=='paused',finish:phase!=='running',cancel:!active,retry:!old,link:!paired})[name]||false;
      const label=({pair:paired?'断开配对':'重新配对',link:connected?'模拟掉线':'重新连接',town:sharing?'关闭关联':'关联洄水镇',talk:speaking?'回待机':'让小智说话'})[name];
      if (label) button.textContent=label;
    });
  }
  starts.forEach(button=>{
    const scenario=spec.scenarios.find(s=>s.id===button.dataset.focusStart);
    button.textContent=scenario.name;
    button.onclick=()=>run(scenario.id);
  });
  commands.forEach(button=>button.onclick=()=>run(button.dataset.focusAction));
  for (const step of spec.handoff) {
    const article=document.createElement('article');
    for (const [tag,text] of [['strong',step.name+' · '+step.owner],['p',step.event],['small',step.proof]]) {
      const node=document.createElement(tag);
      node.textContent=text;
      article.append(node);
    }
    local('steps').append(article);
  }
  // Field results are immutable. Selecting a trace never touches the rehearsal clock.
  const trials=spec.usb_trials;
  const traceRoot='https://github.com/tongmd/ulemii/blob/'+trials.app_revision+'/examples/deskbot/demo/usb/';
  function showTrial(row) {
    for (const button of local('trials').children)
      button.setAttribute('aria-pressed',String(row.id===button.dataset.focusTrial));
    local('story').textContent=row.story;
    local('progress').replaceChildren(...row.remaining_ms.map((ms,i)=>{
      const point=document.createElement('li');
      const label=['电脑暂停','重开应用','重新配对'][i];
      for (const [tag,value] of [['span',label],['b',format(Math.ceil(ms/1000))],['small',ms.toLocaleString('en-US')+' ms']]) {
        const item=document.createElement(tag);
        item.textContent=value;
        point.append(item);
      }
      return point;
    }));
    local('once').textContent='设备启动计时 '+row.starts+' 次';
    local('latency').textContent='开始 '+row.start_ms+' ms · 暂停 '+row.pause_ms+' ms · 重新配对 '+(row.rejoin_ms/1000).toFixed(2)+' 秒';
    local('version').textContent=trials.build+' · Windows / Chromium · USB';
    local('trace').href=traceRoot+(row.id==='http'?'':row.id+'/')+'events.jsonl';
  }
  for (const trial of trials.cases) {
    const button=document.createElement('button');
    button.type='button';
    button.className='button';
    button.dataset.focusTrial=trial.id;
    button.textContent=trial.label;
    button.onclick=()=>showTrial(trial);
    local('trials').append(button);
  }
  showTrial(trials.cases[0]);
  renderLinks(local('sources'),spec.sources.map(row=>[row.title,row.path]));
  reset(); paint();
  setInterval(()=>{if(phase==='running' && !document.hidden){tick();paint();}},500);
})();
