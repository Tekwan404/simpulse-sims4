// WebView-local, save-scoped state. The runtime alone names the active save.
window.SimPulseSession = (() => {
  const clean = v => typeof v === 'string' || typeof v === 'number' ? String(v).trim() : '';
  const key = (scope, kind) => 'simpulse.v2.' + encodeURIComponent(scope) + '.' + kind;
  function read(scope, kind, fallback) {
    if (!scope) return fallback;
    try {
      const v = JSON.parse(localStorage.getItem(key(scope, kind)));
      return v && typeof v === 'object' && !Array.isArray(v) ? v : fallback;
    } catch (_) { return fallback; }
  }
  function write(scope, kind, value) {
    if (!scope) return false;
    try {
      if (value == null) localStorage.removeItem(key(scope, kind));
      else localStorage.setItem(key(scope, kind), JSON.stringify(value));
      return true;
    } catch (_) { return false; }
  }
  function remaining(timer, now = Date.now()) {
    if (!timer.active || timer.firedAt) return 0;
    const end = Number(timer.endsAt);
    if (!Number.isFinite(end) || end <= 0) return Math.max(0, Number(timer.remainingSec) || 0);
    return Math.max(0, Math.ceil(end - now / 1000));
  }
  function keyForConfig(old, next, input, previousBackend) {
    if (input) return input;
    const endpoint = v => { try { return new URL(v).href.replace(/\/+$/, ''); } catch (_) { return null; } };
    const previous = old && endpoint(old.baseUrl);
    const bridge = endpoint(previousBackend);
    return previous && previous === endpoint(next.baseUrl) && old.provider === next.provider &&
      bridge && bridge === endpoint(next.backendUrl) ? '__KEEP__' : '';
  }
  function ledgerState(res) {
    if (!res || res.reviewRequired) return res && res.reviewRequired ? 'review' : 'pending';
    if (res.pending || res.status === 'pending') return 'pending';
    if (res.ok === true) return 'done';
    if (res.rolledBack || res.ok === false) return 'rejected';
    return 'pending';
  }
  return { scope: clean, read, write, remaining, keyForConfig, ledgerState };
})();
