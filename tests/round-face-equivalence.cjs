// Compare two builds of a character raster using identical events.
// node tests/round-face-equivalence.cjs <before-wasm-dir> <after-wasm-dir>
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const [before, after] = process.argv.slice(2);
assert.ok(before && after && path.resolve(before) !== path.resolve(after), 'Pass separate before/after WASM directories');
function instance(dir, name) {
  const wasm = fs.readFileSync(path.join(dir, name + '.wasm'));
  const api = new WebAssembly.Instance(new WebAssembly.Module(wasm), {
    wasi_snapshot_preview1: {fd_close:()=>8, fd_seek:()=>8, fd_write:()=>8}
  }).exports;
  api._initialize?.();
  return api;
}

for (const name of ['cowboy','vampire']) {
  const spec = require('../assets/procedural-face/themes/' + name + '.json');
  const a = instance(before, name), b = instance(after, name);
  const pixels = api => Buffer.from(api.memory.buffer, api.draw(), 360 * 360 * 2);
  let count = 0;
  for (const dt of [25, 40, 60, 80]) {
    for (const [id, cue] of spec.semanticOrder.entries()) {
      for (const api of [a,b]) assert.ok(api.init() && api.request(id));
      const duration = spec.clips[spec.aliases[cue] || cue].keys.at(-1)[0] + 2*spec.lifecycle.transitionMs;
      for (let t=0; t<=duration; t+=dt) {
        for (const api of [a,b]) {
          if (t) api.advance(dt);
          if (dt!==25) {
            api.gaze(Math.round(25*Math.sin(t/180)), Math.round(16*Math.cos(t/240)));
            api.speech_block((t*11+id)%256, (t*17+id)%256, t%800<560, dt);
          }
        }
        const p = pixels(a), q = pixels(b);
        if (!p.equals(q)) {
          const byte = p.findIndex((v,i)=>q[i]!==v), index = byte>>1;
          assert.fail([name, cue, dt+'ms', 't='+t, 'x='+index%360, 'y='+Math.floor(index/360)].join(' '));
        }
        count++;
      }
    }
  }
  console.log(name, count, 'matching RGB565 frames');
}
