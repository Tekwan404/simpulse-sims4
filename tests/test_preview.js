'use strict';

const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { resolve } = require('node:path');

(async () => {
  const child = spawn(process.execPath, [resolve(__dirname, '../tools/preview_server.js')], {
    env: { ...process.env, SIMPULSE_PREVIEW_PORT: '0' },
    stdio: ['ignore', 'pipe', 'inherit'],
  });
  const done = once(child, 'close');
  try {
    const base = await new Promise((ok, fail) => {
      const timeout = setTimeout(() => fail(new Error('Preview did not report readiness')), 5000);
      child.once('error', e => { clearTimeout(timeout); fail(e); });
      child.once('exit', code => { clearTimeout(timeout); fail(new Error('Preview exited: ' + code)); });
      let log = '';
      child.stdout.on('data', data => {
        log += data;
        const match = log.match(/http:\/\/127\.0\.0\.1:(\d+)\/qa/);
        if (match) { clearTimeout(timeout); ok('http://127.0.0.1:' + match[1]); }
      });
    });
    const text = async path => {
      const res = await fetch(base + path, { signal: AbortSignal.timeout(3000) });
      assert.equal(res.status, 200);
      return res.text();
    };
    const html = await text('/qa');
    assert.match(html, /<script src="\/qa\.js"><\/script>/);
    assert.doesNotMatch(html, /<script\s*>/);
    assert.match(await text('/qa.js'), /qa-open-settings/);
    const state = JSON.parse(await text('/api/state'));
    assert.equal(state.saveSlot, 'qa-preview');
    assert.equal(state.preview, true);
    assert.equal(state.sceneId, 'qa-scene');
    assert.ok(Array.isArray(state.events));
    console.log('Preview smoke passed: external QA script and isolated mock state.');
  } finally {
    child.kill();
    await done;
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
