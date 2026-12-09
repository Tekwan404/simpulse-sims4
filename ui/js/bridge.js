// Bridge between SimPulse WebView2 UI, C# Overlay Host, and Python TS4 HTTP API
window.SimPulseBridge = (function () {
  const hasHost = !!(window.chrome && window.chrome.webview);

  function postHost(msg) {
    if (hasHost) {
      try { window.chrome.webview.postMessage(msg); } catch (e) {}
    }
  }

  // Same origin in game and preview; the native host adds bridge auth, never JS.
  let expected = {};
  function setSaveSlot(slot, actor, scene) {
    expected = slot ? {expectedSaveSlot: slot, expectedActorId: String(actor || ''), expectedSceneId: String(scene || '')} : {};
  }
  async function request(path, body) {
    if (!path.startsWith('/api/')) throw new Error('Invalid API path');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), body ? 65000 : 10000);
    try {
      const opts = { cache: 'no-store', signal: controller.signal, redirect: 'error' };
      if (body) Object.assign(opts, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.assign({}, expected, body)),
      });
      const res = await fetch(path, opts);
      const data = await res.json();
      if (!res.ok) {
        const err = new Error(data.error || data.message || ('HTTP ' + res.status));
        err.code = data.reasonCode || data.code || '';
        err.status = res.status;
        throw err;
      }
      return data;
    } finally { clearTimeout(timer); }
  }
  const apiGet = path => request(path);
  const apiPost = (path, body) => request(path, body || {});
  // Send visible interactive bounding rects to C# host for SetWindowRgn hit-testing
  let _rectRaf = null;
  let _lastRectsPayload = null;
  const _syncTimers = [];
  function syncHitRects() {
    if (!hasHost) return;
    if (_rectRaf) return;
    _rectRaf = requestAnimationFrame(() => {
      _rectRaf = null;
      const dpr = window.devicePixelRatio || 1;
      const els = document.querySelectorAll('.hit-target');
      const parts = [];
      for (const el of els) {
        if (el.classList.contains('hidden')) continue;
        if (el.closest('.hidden') || el.closest('.closed')) continue;
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden' || style.pointerEvents === 'none') {
          continue;
        }
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) continue;
        let shape = 'R';
        let padL = 4, padT = 4, padR = 4, padB = 4;
        if (el.classList.contains('sim-radial-hub')) {
          shape = 'E';
          padL = padT = padR = padB = 10;
        } else if (el.classList.contains('hud-settings-btn')) {
          shape = 'E';
          padL = padT = padR = padB = 4;
        } else if (el.classList.contains('sim-radial-close')) {
          shape = 'E';
          padL = padT = padR = padB = 6;
        } else if (el.classList.contains('sim-petal')) {
          shape = 'P';
          padL = padT = padR = padB = 8;
        } else if (el.classList.contains('modal-backdrop')) {
          shape = 'F';
          padL = padT = padR = padB = 0;
        } else if (el.classList.contains('speech-bubble')) {
          shape = 'R';
          padL = 12; padR = 12; padT = 32; padB = 18;
        } else if (el.classList.contains('phone-shell')) {
          shape = 'R';
          padL = padT = padR = padB = 6;
        }
        const l = Math.max(0, Math.floor(((r.left - padL) * dpr) / 2) * 2);
        const t = Math.max(0, Math.floor(((r.top - padT) * dpr) / 2) * 2);
        const ri = Math.ceil(((r.right + padR) * dpr) / 2) * 2;
        const b = Math.ceil(((r.bottom + padB) * dpr) / 2) * 2;
        parts.push(`${shape}:${l},${t},${ri},${b}`);
      }
      const payload = parts.join(';');
      if (payload !== _lastRectsPayload) {
        _lastRectsPayload = payload;
        postHost('RECTS:' + payload);
      }
    });
  }

  function scheduleHitRectsSync() {
    syncHitRects();
    if (!hasHost) return;
    while (_syncTimers.length) clearTimeout(_syncTimers.pop());
    _syncTimers.push(setTimeout(() => syncHitRects(), 60));
    _syncTimers.push(setTimeout(() => syncHitRects(), 210));
    _syncTimers.push(setTimeout(() => syncHitRects(), 380));
  }

  function setSimMenuOpen(isOpen) {
    postHost(isOpen ? 'SIM_MENU_OPEN:1' : 'SIM_MENU_OPEN:0');
  }

  function setInputFocus(active) {
    if (active === true) {
      postHost('FOCUS_OVERLAY');
    }
  }

  function refocusGame() {
    postHost('REFOCUS_GAME');
  }

  const _captureWaiters = {};
  function requestCapture(fileName, cropRect) {
    if (!hasHost) return Promise.resolve(null);
    return new Promise((resolve) => {
      const timer = setTimeout(() => { delete _captureWaiters[fileName]; resolve(null); }, 2600);
      _captureWaiters[fileName] = (ok) => { clearTimeout(timer); resolve(ok ? fileName : null); };
      if (cropRect && typeof cropRect.rx === 'number') {
        const payload = `${fileName}|${cropRect.rx.toFixed(4)}|${cropRect.ry.toFixed(4)}|${cropRect.rw.toFixed(4)}|${cropRect.rh.toFixed(4)}`;
        postHost('CAPTURE:' + payload);
      } else {
        postHost('CAPTURE:' + fileName);
      }
    });
  }

  function toggleFreeCamera() {
    postHost('TOGGLE_TS4_TAB_CAM');
  }

  function onHostMessage(cb) {
    if (!hasHost) return;
    window.chrome.webview.addEventListener('message', (ev) => {
      const msg = String(ev.data || '');
      if (msg.startsWith('CAPTURED:')) {
        const fn = msg.slice(9).trim();
        if (_captureWaiters[fn]) { _captureWaiters[fn](true); delete _captureWaiters[fn]; }
        return;
      }
      if (msg.startsWith('CAPTURED_ERR:')) {
        Object.keys(_captureWaiters).forEach(k => { _captureWaiters[k](false); delete _captureWaiters[k]; });
        return;
      }
      // DOM may have posted rectangles before initial navigation was committed.
      // Report even identical geometry when native navigation completes.
      if (msg === 'HOST_READY') { _lastRectsPayload = null; scheduleHitRectsSync(); }
      cb(msg);
    });
  }

  // Native WebView2 focus is preserved cleanly without Win32 focus fighting.

  return {
    hasHost,
    setSaveSlot,
    apiGet,
    apiPost,
    syncHitRects,
    scheduleHitRectsSync,
    setSimMenuOpen,
    setInputFocus,
    refocusGame,
    requestCapture,
    toggleFreeCamera,
    onHostMessage,
  };
})();
