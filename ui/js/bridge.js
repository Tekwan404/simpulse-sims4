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

  // Send visible interactive bounding rects to C# host for click-through WS_EX_TRANSPARENT
  let _rectRaf = null;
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
        const pad = 6;
        const l = Math.max(0, Math.floor((r.left - pad) * dpr));
        const t = Math.max(0, Math.floor((r.top - pad) * dpr));
        const ri = Math.ceil((r.right + pad) * dpr);
        const b = Math.ceil((r.bottom + pad) * dpr);
        parts.push(`${l},${t},${ri},${b}`);
      }
      postHost('RECTS:' + parts.join(';'));
    });
  }

  function setInputFocus(focused) {
    postHost(focused ? 'FOCUS:1' : 'FOCUS:0');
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

  // Automatically track text input focus so Cyrillic typing works smoothly without stealing focus otherwise
  document.addEventListener('focusin', (e) => {
    const tag = (e.target && e.target.tagName) || '';
    if (tag === 'INPUT' || tag === 'TEXTAREA') {
      setInputFocus(true);
    }
  });
  document.addEventListener('focusout', (e) => {
    setTimeout(() => {
      const a = document.activeElement;
      const tag = (a && a.tagName) || '';
      if (tag !== 'INPUT' && tag !== 'TEXTAREA') {
        setInputFocus(false);
      }
    }, 30);
  });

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
