const labels={idle:['待机','Idle'],neutral:['平静','Neutral'],happy:['开心','Happy'],laughing:['大笑','Laughing'],shocked:['受惊','Shocked'],surprised:['惊讶','Surprised'],thinking:['思考','Thinking'],question:['疑问','Question'],confused:['困惑','Confused'],look_around:['张望','Look around'],listening:['聆听','Listening'],winking:['眨眼','Winking'],insert:['插入动画','Insert'],beat_swing:['摇摆','Swing'],funny:['搞怪','Playful'],silly:['俏皮','Mischievous'],loving:['喜爱','Affection'],embarrassed:['害羞','Shy'],delicious:['好吃','Delicious'],eat:['吃东西','Eating'],angry:['生气','Angry'],tried:['疲惫','Tired'],sleepy:['困倦','Sleepy'],relaxed:['放松','Relaxed'],confident:['得意','Confident'],sad:['难过','Sad'],crying:['哭泣','Crying'],look_left:['看左','Look left'],look_right:['看右','Look right']};
const $=id=>document.getElementById(id);
const copy={
  back:['回到表情工作台','Back to face lab'],eyebrow:['DESKBOT · 圆屏小剧场','DESKBOT · ROUND STAGE'],
  title:['吸血鬼 <em>× 牛仔</em>','Vampire <em>× Cowboy</em>'],
  lede:['绯夜爱捉弄人，偏要装无辜。流金沙丘越是出糗，越要摆出一副潇洒样。','Crimson Night plays innocent after every prank. Dust Trail turns even a fumble into a pose.'],
  talk:['模拟说话','Simulate speech'], notes:['表演提示','Acting notes'],
  performances:['套表演 / 角色','acts per character'],semantics:['个语义','expressions'],poses:['圆屏像素','round display'],
  stageLabel:['LIVE DUET','LIVE DUET'],stageTitle:['同台演出','Side by side'],loading:['载入中…','Loading…'],
  vampireTag:['吸血鬼','VAMPIRE'],vampireTitle:['绯夜','Crimson Night'],
  cowboyTag:['牛仔','COWBOY'],cowboyTitle:['流金沙丘','Dust Trail'],
  director:['PLAYBACK','PLAYBACK'],controlTitle:['动作控制','Playback'],semanticLabel:['选择表情','Expression'],play:['重播','Replay'],
  tour:['全套连播','Play all 27'],stop:['结束连播','Stop tour'],pause:['暂停','Pause'],resume:['继续','Resume'],frame:['前进一帧','+1 frame'],reset:['待机','Idle'],
  mirror:['镜像','Mirror'],speed:['速度','Speed'],hint:['在待机或聆听时拖动圆屏，让两双眼睛一起看过来。','Drag either face during Idle or Listening to guide both pairs of eyes.'],
  mapLabel:['EXPRESSION LIBRARY','EXPRESSION LIBRARY'],mapTitle:['全部表情','All expressions'],
  footer:['DeskBot 实时播放器 · 说话动作使用模拟语音节奏','DeskBot live player · Speech motion uses simulated audio cues'],
  ready:['同步播放','In sync'],held:['已暂停','Paused'],alias:['共用','Shared'],prev:['上一项','Previous'],next:['下一项','Next']
};
const phaseNames=[['待机','Idle'],['进入','Entry'],['表演','Act'],['收尾','Exit']];
let lang=Number(new URLSearchParams(location.search).get('lang')==='en'), chosen='idle', paused=false, speed=1, mirror=false, last, fraction=0, touring=false, age=0;
let data, names, currentTour=0, players=[];
// Both actors receive the same synthetic blocks. Reuse the production envelope
// at 40 ms intervals regardless of browser refresh rate and playback speed.
const phrase=[[0,0],[0,0],[76,22],[134,15],[117,35],[26,28],[0,0],[120,184],[187,191],
  [212,220],[133,212],[37,104],[0,0],[0,0],[0,0],[0,0],[0,0],[122,30],[234,38],[220,22],
  [145,32],[18,8],[32,15],[160,176],[175,213],[66,147],[0,0],[84,21],[199,70],[240,76],
  [179,42],[55,20],[0,0],[0,0]];
let speechMs=0;
function animateSpeech(ms){
  if(!$('talk').checked)return;
  const end=speechMs+ms;
  for(let k=Math.floor(speechMs/40)+1;k<=Math.floor(end/40);k++){
    const block=phrase[(k-1)%54];
    for(const {api} of players)api.speech_block(block?.[0]||0,block?.[1]||0,!!block,40);
  }
  speechMs=end%2160;
}
function stopSpeech(){
  speechMs=0;
  for(const {api} of players)api.speech_reset();
}
const t=key=>copy[key][lang], source=name=>data.aliases[name]||name;
async function load(name){
  let meta=window.cast?.[name],binary;
  if(meta)binary=Uint8Array.from(atob(meta.bytes),ch=>ch.charCodeAt(0));
  else{
    const [json,wasm]=await Promise.all([fetch('../../assets/procedural-face/themes/'+name+'.json',{cache:'no-store'}),fetch('../../tmp/round-face-v2/'+name+'.wasm',{cache:'no-store'})]);
    if(!json.ok||!wasm.ok)throw Error(name+' · build-theme-previews.py');
    meta=await json.json();binary=await wasm.arrayBuffer();
    const notes=await (await fetch('direction.json')).json();
    meta.notes=Object.fromEntries(Object.entries(notes).map(([k,v])=>[k,v[name]]));
    meta.clips=Object.fromEntries(Object.entries(meta.clips).map(([k,c])=>[k,c.keys.at(-1)[0]]));
  }
  const {instance}=await WebAssembly.instantiate(binary,{wasi_snapshot_preview1:{fd_close:()=>8,fd_seek:()=>8,fd_write:()=>8}});
  const api=instance.exports;api._initialize?.();
  if(!api.init())throw Error(name+' init');
  const canvas=$(name),ctx=canvas.getContext('2d',{alpha:false});
  const frame=ctx.createImageData(360,360);
  return {api,canvas,ctx,frame,meta,state:$(name+'-state')};
}
function draw(){
  for(const {api,ctx,frame,meta,state} of players){
    const ptr=api.draw(),pixels=new Uint16Array(api.memory.buffer,ptr,129600),out=frame.data;
    for(let i=0,j=0;i<pixels.length;i++,j+=4){
      const p=pixels[i];out[j]=(p>>11)*255/31;out[j+1]=((p>>5)&63)*255/63;out[j+2]=(p&31)*255/31;out[j+3]=255;
    }
    ctx.putImageData(frame,0,0);
    const phase=api.phase(), elapsed=api.elapsed(),entry=meta.semanticOrder[api.current()];
    const duration=phase===1||phase===3?meta.lifecycle.transitionMs:meta.clips[source(entry)];
    state.textContent=phaseNames[phase][lang]+' · '+(elapsed/1000).toFixed(2)+' / '+(duration/1000).toFixed(2)+'s';
  }
}
function controls(){
  $('semantic').value=chosen;
  for(const {canvas,meta} of players){
    const note=$(canvas.id+'-caption');
    note.textContent=meta.notes[source(chosen)][lang];
    note.hidden=!$('notes').checked;
  }
  $('current').textContent=chosen===source(chosen)?chosen:chosen+' → '+source(chosen);

  $('pause').textContent=t(paused?'resume':'pause');
  $('tour').querySelector('span').textContent=t(touring?'stop':'tour')+(touring?'  '+(currentTour+1)+' / '+names.length:'');
  $('status').querySelector('span').textContent=t(paused?'held':'ready');
  for(const b of document.querySelectorAll('.semantic')){
    const active=b.dataset.name===chosen;
    b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active));
  }
}
function language(){
  $('back').href='../../demo/?lang='+(lang?'en':'zh-CN');
  document.documentElement.lang=lang?'en':'zh-CN';document.title=lang?'DeskBot · Vampire × Cowboy':'DeskBot · 吸血鬼 × 牛仔';
  for(const el of document.querySelectorAll('[data-i18n]'))el.innerHTML=t(el.dataset.i18n);
  $('previous').ariaLabel=t('prev');$('next').ariaLabel=t('next');$('language').textContent=lang?'中文':'EN';
  if(!data)return;
  const select=$('semantic'), grid=$('semantic-grid');
  select.replaceChildren();grid.replaceChildren();
  for(const name of data.semanticOrder){
    const label=labels[name][lang],clip=source(name);
    select.add(new Option(label+' · '+name,name));
    const b=document.createElement('button');b.type='button';b.className='semantic';b.dataset.name=name;
    b.innerHTML='<i></i><span><strong>'+label+'</strong><small>'+name+(name===clip?'':' → '+clip)+'</small></span>'+(name===clip?'':'<b>'+t('alias')+'</b>');
    b.onclick=()=>choose(name);grid.append(b);
  }
  controls();draw();
}
function choose(name,auto=false){
  const id=data.semanticOrder.indexOf(name);
  for(const {api} of players){
    if(name==='idle'&&api.phase()===0)api.init();
    else if(!api.request(id))throw Error(name);
  }
  chosen=name;age=0;touring=auto;paused=false;last=undefined;controls();draw();
}
function cancel(){
  touring=false;paused=false;chosen='idle';
  $('talk').checked=false;stopSpeech();
  for(const {api} of players)api.cancel();
  controls();draw();
}
function step(ms){
  for(const {api} of players)api.advance(ms);
  animateSpeech(ms);
  age+=ms;
  if(touring){
    const duration=Math.max(...players.map(({meta})=>meta.clips[source(chosen)]));
    if(age>=duration+(chosen==='idle'?0:2*data.lifecycle.transitionMs)+100){
      if(++currentTour<names.length)choose(names[currentTour],true);else cancel();
    }
  }
  draw();
}
function tick(now){
  const delta=last===undefined?0:Math.min(100,now-last);last=now;
  if(!paused&&delta>0){fraction+=delta*speed;const ms=Math.floor(fraction);fraction-=ms;if(ms)step(ms)}
  requestAnimationFrame(tick);
}
function gaze(canvas){
  let pointer=null;
  function point(e){
    if(pointer!==e.pointerId)return;
    const rect=canvas.getBoundingClientRect();
    const x=Math.round(((e.clientX-rect.left)/rect.width-.5)*56)*(mirror?-1:1),y=Math.round(((e.clientY-rect.top)/rect.height-.5)*40);
    for(const {api} of players)api.gaze(x,y);draw();
  }
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pointer=e.pointerId;point(e)};
  canvas.onpointermove=point;
  canvas.onlostpointercapture=canvas.onpointercancel=()=>{pointer=null;for(const {api} of players)api.gaze(0,0);draw()};
}
async function boot(){
  language();
  players=await Promise.all(['vampire','cowboy'].map(load));data=players[0].meta;names=Object.keys(data.notes);
  for(const {canvas} of players)gaze(canvas);
  $('talk').onchange=()=>{stopSpeech();draw()};
  $('notes').onchange=controls;
  $('language').onclick=()=>{lang=1-lang;language()};
  $('semantic').onchange=e=>choose(e.target.value);
  window.onhashchange=()=>{const key=location.hash.slice(1);if(data.semanticOrder.includes(key))choose(key)};
  const change=n=>choose(data.semanticOrder[(data.semanticOrder.indexOf(chosen)+n+data.semanticOrder.length)%data.semanticOrder.length]);
  $('next').onclick=()=>change(1);$('previous').onclick=()=>change(-1);
  $('play').onclick=()=>choose(chosen);$('reset').onclick=cancel;
  $('pause').onclick=()=>{paused=!paused;controls()};
  $('frame').onclick=()=>{paused=true;step(33);controls()};
  $('tour').onclick=()=>{if(touring)cancel();else{currentTour=0;choose(names[0],true)}};
  $('speed').oninput=e=>{speed=Number(e.target.value);$('speed-value').value=speed.toFixed(2)+'×'};
  $('mirror').onchange=e=>{mirror=e.target.checked;for(const {canvas} of players)canvas.style.transform=mirror?'scaleX(-1)':''};
  if(location.protocol==='file:')$('back').style.visibility='hidden';
  document.querySelector('.controls').disabled=false;
  language();$('status').classList.add('ready');
  const start=location.hash.slice(1);
  if(start==='tour'){currentTour=0;choose(names[0],true)}
  else if(data.semanticOrder.includes(start))choose(start);
  requestAnimationFrame(tick);
}
boot().catch(e=>{$('status').querySelector('span').textContent=e.message;console.error(e)});
