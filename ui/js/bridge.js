// Bridge between SimPulse WebView2 UI, C# Overlay Host, and Python TS4 HTTP API
window.SimPulseBridge = (function () {
  const API_BASE = 'http://127.0.0.1:41937';
  const hasHost = !!(window.chrome && window.chrome.webview);

  function postHost(msg) {
    if (hasHost) {
      try { window.chrome.webview.postMessage(msg); } catch (e) {}
    }
  }

  async function apiGet(path) {
    const res = await fetch(API_BASE + path, { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  async function apiPost(path, body) {
    const res = await fetch(API_BASE + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  // Send visible interactive bounding rects to C# host for SetWindowRgn hit-testing
  let _rectRaf = null;
  let _lastRectsPayload = null;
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
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden' || style.pointerEvents === 'none' || parseFloat(style.opacity) < 0.05) {
          continue;
        }
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) continue;
        let shape = 'R';
        let padL = 2, padT = 2, padR = 2, padB = 2;
        if (el.classList.contains('sim-radial-hub') || el.classList.contains('hud-settings-btn')) {
          shape = 'E';
          padL = padT = padR = padB = 3;
        } else if (el.classList.contains('sim-radial-close')) {
          shape = 'E';
          padL = padT = padR = padB = 2;
        } else if (el.classList.contains('sim-petal')) {
          shape = 'P';
          padL = padT = padR = padB = 3;
        } else if (el.classList.contains('modal-backdrop')) {
          shape = 'F';
          padL = padT = padR = padB = 0;
        } else if (el.classList.contains('speech-bubble')) {
          shape = 'R';
          padL = 8; padR = 8; padT = 28; padB = 12;
        } else if (el.classList.contains('phone-shell')) {
          shape = 'R';
          padL = padT = padR = padB = 4;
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

  function setInputFocus(active) {
    if (active === true) {
      postHost('FOCUS_OVERLAY');
    }
  }

  function refocusGame() {
    postHost('REFOCUS_GAME');
  }

  const _captureWaiters = {};
  function requestCapture(fileName) {
    if (!hasHost) return Promise.resolve(null);
    return new Promise((resolve) => {
      const timer = setTimeout(() => { delete _captureWaiters[fileName]; resolve(null); }, 2200);
      _captureWaiters[fileName] = (ok) => { clearTimeout(timer); resolve(ok ? fileName : null); };
      postHost('CAPTURE:' + fileName);
    });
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
      cb(msg);
    });
  }

  // Native WebView2 focus is preserved cleanly without Win32 focus fighting.

  return {
    hasHost,
    apiGet,
    apiPost,
    syncHitRects,
    setInputFocus,
    refocusGame,
    requestCapture,
    onHostMessage,
  };
})();
