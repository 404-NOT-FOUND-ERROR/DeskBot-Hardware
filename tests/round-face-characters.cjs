// Validate the self-contained preview with Node, without a browser or SDK.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');

const root = path.resolve(__dirname, '..');
const load = name => fs.readFileSync(path.join(root, name), 'utf8').replace(/\r\n/g,'\n');
const html = load('artifacts/round-face-v2/characters.html');
const raster = load('firmware/body/main/boards/esp_vocat/character_raster.inc');
assert.doesNotMatch(raster, /Tint\(|Color top,\s*Color bottom/);
assert.match(raster, /void Bat\(/);
assert.match(raster, /void Cigar\(/);
const cast = JSON.parse(html.split('window.cast=')[1].split(';</script>')[0]);
const base = JSON.parse(load('assets/procedural-face/motion.json'));
assert.deepEqual(Object.keys(cast).sort(), ['cowboy','vampire']);
for (const ext of ['css','js']) assert.ok(html.includes(load('artifacts/round-face-v2/theme-lab.' + ext)));

for (const [name, meta] of Object.entries(cast)) {
  const source = JSON.parse(load('assets/procedural-face/themes/' + name + '.json'));
  for (const key of ['semanticOrder','lifecycle']) {
    assert.deepEqual(meta[key], base[key]);
    assert.deepEqual(meta[key], source[key]);
  }
  assert.deepEqual(source.aliases, {neutral:'idle',sleepy:'tried'});
  assert.deepEqual(meta.aliases,source.aliases);
  assert.equal(source.character, name);
  const other=JSON.parse(load('assets/procedural-face/themes/'+(name==='cowboy'?'vampire':'cowboy')+'.json'));
  const direction=JSON.parse(load('artifacts/round-face-v2/direction.json'));
  for (const [act,clip] of Object.entries(source.clips)) {
    assert.deepEqual(meta.notes[act],direction[act][name]);
    const allowed=name==='vampire'?['funny']:['confident','funny'];
    assert.equal(clip.keys.some(([,p])=>p.features.prop>.02),allowed.includes(act), name+' prop '+act);
    assert.notDeepEqual(clip.keys.map(([t])=>t),other.clips[act].keys.map(([t])=>t),act+' separate beats');
  }
  for (const act of ['happy','relaxed']) {
    assert.ok(source.clips[act].keys.every(([,p])=>p.features.grin<.7));
    assert.ok(source.clips[act].keys.some(([,p])=>p.eyes.every(e=>e.h>65)));
  }
  assert.match(source.source, new RegExp(name,'i'));
  if (name === 'vampire') {
    const flight = source.clips.funny.keys.map(([ms,pose]) => [ms,pose.features]);
    assert.ok(flight.some(([,f]) => f.prop > .95));
    assert.ok(Math.max(...flight.map(([,f]) => f.propX))-Math.min(...flight.map(([,f]) => f.propX)) > 110);
    assert.ok(Math.max(...flight.map(([,f]) => f.propY))-Math.min(...flight.map(([,f]) => f.propY)) > 55);
    const threat=source.clips.angry.keys.map(([,pose])=>pose.features.fang);
    assert.equal(threat[0],0); assert.equal(threat.at(-1),0);
    assert.ok(Math.max(...threat) >= .25 && Math.max(...threat) <= .35, 'angry fangs stay a small threat');
    assert.ok(source.clips.happy.keys.some(([,pose])=>pose.features.fang>.6), 'happy ends in a fang-peek grin');
  } else {
    for (const [clip,value] of Object.entries(source.clips)) {
      assert.ok(value.keys.every(([,pose])=>Number.isFinite(pose.features.whiskerL) && Number.isFinite(pose.features.whiskerR)), clip+' independent moustache curls');
    }
    assert.ok(source.clips.sad.keys.some(([,pose])=>pose.features.whiskerL<-.4 && pose.features.whiskerR<-.4));
    assert.ok(source.clips.happy.keys.some(([,pose])=>pose.features.whiskerL>.5 && pose.features.whiskerR>.3));
    for (const act of ['confident','funny']) {
      const take=source.clips[act].keys.map(([ms,pose]) => [ms,pose.features]);
      assert.ok(take.some(([,f]) => f.prop > .95), act+' cigar pop');
      assert.ok(take.some(([,f]) => f.propAngle < (act === 'funny' ? -45 : -10)), act+' cigar flick');
    }
    assert.ok(source.clips.funny.keys.some(([,p])=>p.features.propAngle===-360));
    assert.ok(source.clips.funny.keys.some(([,pose]) => Math.abs(pose.eyes[0].px) > 18), 'cowboy follows the prop');
  }
  assert.deepEqual(Object.keys(source.clips).sort(),base.semanticOrder.filter(k=>!(k in meta.aliases)).sort());
  const asymmetric = Object.values(source.clips).flatMap(c=>c.keys.map(([,p])=>p.features))
    .find(f=>f.whiskerL!==f.whiskerR || f.propX!==180 || f.propAngle!==0);
  assert.ok(asymmetric,name+' preserves independent left/right detail');
  assert.equal(Object.values(source.clips).reduce((n,c) => n+c.keys.length,0),meta.count);
  const bytes = Buffer.from(meta.bytes,'base64');
  assert.equal(createHash('sha256').update(bytes).digest('hex'), meta.sha256);
  assert.match(meta.fingerprint,/^[a-f0-9]{64}$/);
  assert.deepEqual(Object.keys(meta.fingerprint_components),[
    'motion_source','action_table_generator','compiled_action_table','production_render_sources',
    'semantic_mapping','speech_adapter','preview_driver','preview_builder','compiler','preview_wasm'
  ]);
  assert.equal(meta.fingerprint_components.motion_source.path,'assets/procedural-face/themes/'+name+'.json');
  assert.ok(meta.fingerprint_components.compiled_action_table.path.endsWith('/studio_procedural_motion.h'));
  assert.equal(meta.fingerprint_components.preview_wasm.sha256,meta.sha256);
  assert.ok(meta.fingerprint_components.production_render_sources.character_raster);
  const temp = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'deskbot-pose-'));
  try {
    const actionTable = path.join(temp, 'studio_procedural_motion.h');
    execFileSync(process.env.DESKBOT_PYTHON || 'python', [
      '-B', 'scripts/build-procedural-face.py', '--input', meta.fingerprint_components.motion_source.path,
      '--output', actionTable
    ], {cwd:root, timeout:30000});
    assert.equal(createHash('sha256').update(fs.readFileSync(actionTable)).digest('hex'),
      meta.fingerprint_components.compiled_action_table.sha256,name+' compiled action table fingerprint');
  } finally {
    fs.rmSync(temp, {recursive:true,force:true});
  }
  for(const record of [meta.fingerprint_components.motion_source,
                       ...Object.values(meta.fingerprint_components.production_render_sources)]) {
    assert.match(record.sha256,/^[a-f0-9]{64}$/);
    assert.equal(createHash('sha256').update(fs.readFileSync(path.join(root,record.path))).digest('hex'),record.sha256,
      name+' fingerprint source '+record.path);
  }
  const makeApi = () => new WebAssembly.Instance(new WebAssembly.Module(bytes), {
    wasi_snapshot_preview1: {fd_close:()=>8, fd_seek:()=>8, fd_write:()=>8}
  }).exports;
  const api = makeApi();
  api._initialize?.();
  const request = key => assert.ok(api.request(meta.semanticOrder.indexOf(key)), key);
  const pixels = () => new Uint16Array(api.memory.buffer, api.draw(), 360*360);
  const stamp = () => createHash('sha256').update(pixels()).digest('hex');
  const capture = (semantic, mirrored, speaking=false) => {
    const sample = makeApi();
    sample._initialize?.();
    assert.ok(sample.init());
    const id = meta.semanticOrder.indexOf(semantic);
    if (mirrored) {
      const idle = meta.semanticOrder.indexOf('idle');
      assert.ok(sample.edit(idle, true, -1));
      if ((meta.aliases[semantic] || semantic) !== 'idle') assert.ok(sample.edit(id, true, -1));
    } else {
      assert.ok(sample.request(id));
    }
    if (speaking) sample.speech_block(170, 245, true, 40);
    sample.advance(925);
    return new Uint16Array(sample.memory.buffer, sample.draw(), 360*360).slice();
  };
  let mirrorQuantizationPixels = 0;
  for (const semantic of meta.semanticOrder) {
    const speaking = ['happy','funny','loving'].includes(semantic);
    const normal = capture(semantic, false, speaking);
    const reflected = capture(semantic, true, speaking);
    let semanticQuantizationPixels = 0;
    for (let y=0; y<360; y++) for (let x=0; x<360; x++) {
      const actual = reflected[y*360+x], expected = normal[y*360+(359-x)];
      if (actual === expected) continue;
      const distance = Math.max(
        Math.abs((actual >> 11) - (expected >> 11)),
        Math.abs(((actual >> 5) & 63) - ((expected >> 5) & 63)),
        Math.abs((actual & 31) - (expected & 31)));
      assert.ok(distance <= 1,
        name+' full-character mirror '+semantic+' at '+x+','+y+' exceeded one RGB565 level');
      semanticQuantizationPixels++;
    }
    assert.ok(semanticQuantizationPixels <= 4,
      name+' '+semantic+' mirror has '+semanticQuantizationPixels+' quantized edge pixels');
    mirrorQuantizationPixels += semanticQuantizationPixels;
  }
  assert.ok(mirrorQuantizationPixels <= 20,
    name+' mirror quantization exceeded the round-screen edge budget: '+mirrorQuantizationPixels);
  assert.ok(api.init());
  const rest=stamp();
  api.speech_block(170,10,true,40);
  const round=stamp();
  assert.notEqual(round,rest);
  api.speech_reset();
  api.speech_block(170,245,true,40);
  assert.notEqual(stamp(),round);
  for(let n=0;n<20;n++)api.speech_block(0,0,false,40);
  assert.equal(stamp(),rest);
  const transition = meta.lifecycle.transitionMs;
  let frames = 0, radius2 = 0, worst = '';
  for (const key of meta.semanticOrder) {
    const clip = meta.aliases[key] || key;
    const {keys, loop} = source.clips[clip];
    assert.equal(meta.clips[clip], keys.at(-1)[0]);
    if (loop) assert.deepEqual(keys[0][1], keys.at(-1)[1]);
    assert.ok(api.init());
    request(key);
    for (let ms=0; ms<meta.clips[clip]+2*transition+30; ms+=25) {
      if (ms) api.advance(25);
      let ink = 0;
      const px = pixels();
      for (let i=0; i<px.length; i++) {
        if (!px[i]) continue;
        ink++;
        const x = i%360-179.5, y = Math.floor(i/360)-179.5;
        const r2=x*x+y*y;
        if(r2>radius2){radius2=r2;worst=key+' @ '+ms+'ms'}
      }
      assert.ok(ink && radius2 < 175*175, [name,key,ms].join(' '));
      frames++;
    }
  }
  api.init();
  const idle = stamp();
  assert.ok(api.gaze(24,-11));
  assert.notEqual(stamp(), idle);
  assert.ok(api.gaze(0,0));
  assert.equal(stamp(), idle);
  request('happy');
  api.advance(transition+280);
  assert.equal(api.gaze(22,0),0);
  const laughing = stamp();
  request('surprised');
  assert.equal(stamp(), laughing);
  api.advance(transition+165);
  assert.notEqual(stamp(), laughing);
  api.cancel();
  api.advance(transition);
  assert.equal(stamp(), idle);
  request('listening');
  api.advance(transition+215);
  assert.ok(api.gaze(-20,8));
  console.log(name, frames, 'frames, max radius', Math.sqrt(radius2).toFixed(2), worst,
    'mirror edge pixels', mirrorQuantizationPixels);
}
