// Zero-dependency WebAudio UI Sound Synthesizer for SimPulse
window.SimPulseSounds = (function () {
  let ctx = null;
  let ringInterval = null;
  let enabled = true;

  function ensureCtx() {
    if (!enabled) return null;
    try {
      if (!ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        ctx = new AC();
      }
      if (ctx.state === 'suspended') ctx.resume();
      return ctx;
    } catch (e) {
      return null;
    }
  }

  function tone(freq, dur, type, vol, delay, endFreq) {
    const c = ensureCtx();
    if (!c) return;
    const t0 = c.currentTime + (delay || 0);
    const osc = c.createOscillator();
    const gain = c.createGain();
    osc.type = type || 'sine';
    osc.frequency.setValueAtTime(freq, t0);
    if (endFreq) osc.frequency.exponentialRampToValueAtTime(endFreq, t0 + dur);
    gain.gain.setValueAtTime(0.0001, t0);
    gain.gain.linearRampToValueAtTime(vol || 0.06, t0 + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.connect(gain);
    gain.connect(c.destination);
    osc.start(t0);
    osc.stop(t0 + dur + 0.02);
  }

  function setEnabled(v) {
    enabled = !!v;
    if (!enabled) stopRingtone();
  }

  function tap() {
    tone(680, 0.045, 'triangle', 0.035, 0, 420);
  }

  function unlock() {
    tone(523.25, 0.11, 'sine', 0.045, 0);
    tone(659.25, 0.14, 'sine', 0.045, 0.06);
  }

  function msgSend() {
    tone(460, 0.09, 'sine', 0.05, 0, 760);
  }

  function msgRecv() {
    tone(587.33, 0.11, 'sine', 0.055, 0);
    tone(880.0, 0.16, 'sine', 0.05, 0.075);
  }

  function shutter() {
    tone(1400, 0.03, 'square', 0.03, 0, 260);
    tone(900, 0.04, 'triangle', 0.04, 0.035, 180);
  }

  function startRingtone() {
    stopRingtone();
    if (!enabled) return;
    const playPhrase = () => {
      if (!enabled) { stopRingtone(); return; }
      tone(523.25, 0.18, 'sine', 0.06, 0.00);
      tone(659.25, 0.18, 'sine', 0.06, 0.16);
      tone(783.99, 0.22, 'sine', 0.06, 0.32);
      tone(1046.5, 0.34, 'sine', 0.055, 0.48);
    };
    playPhrase();
    ringInterval = setInterval(playPhrase, 2200);
  }

  function stopRingtone() {
    if (ringInterval) {
      clearInterval(ringInterval);
      ringInterval = null;
    }
  }

  return { setEnabled, tap, unlock, msgSend, msgRecv, shutter, startRingtone, stopRingtone };
})();
