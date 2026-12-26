'use strict';

const fs = require('node:fs');
const {createMemoStore} = require('../scripts/display-menu-memo-preview.js');

async function main() {
  const wasm = fs.readFileSync(process.argv[2]);
  const store = await createMemoStore(wasm.toString('base64'));
  const boots = JSON.parse(fs.readFileSync(0, 'utf8'));
  for (const [boot, operations] of boots.entries()) {
    if (boot) store.restart();
    for (const op of operations) {
      if (op[0] === '!') {
        store.fault = Number(op[1]);
        continue;
      }
      let result;
      switch (op[0]) {
        case '+': result = store.add(op.slice(1)); break;
        case '-': result = store.remove(Number(op.slice(1))); break;
        case '=': result = store.done(Number(op.slice(2)), op[1] === '1'); break;
        case '?': result = store.list(); break;
        default: throw new Error(op);
      }
      const {status, rows} = store.list();
      const order = rows.map(r => r.id + (r.done ? 'x' : 'o') + r.text + '|').join('');
      console.log([result.status, result.id || 0, store.writes, status, order,
                   Buffer.from(store.snapshot()).toString('hex')].join(':'));
    }
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
