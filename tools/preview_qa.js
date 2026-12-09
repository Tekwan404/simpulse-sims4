window.addEventListener('load', () => {
  const st = document.getElementById('qa-status');
  const postCfg = (o) => fetch('/api/qa/config', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(o)}).then(r=>r.json());
  const upd = () => {
    const app = window.__SimPulseApp;
    if (!app) return;
    const clk = app.state.game.clock || {};
    const bs = Array.from(document.querySelectorAll('.speech-bubble')).map(n => {
      const t = n.querySelector('.bubble-text-content');
      return (n.classList.contains('self-bubble')?'SELF':'NPC') + '(' + n.style.left + ',' + n.style.top + ',len=' + (t?t.textContent.length:0) + ')';
    });
    const hasMenu = !!document.querySelector('.sim-radial-stage');
    const ta = document.getElementById('say-textarea');
    const nativeMenu = !!(app.state.settings && app.state.settings.useNativeSimMenu);
    st.textContent = 'spd=' + clk.speed + ' paused=' + clk.isPaused + ' nativeMenu=' + nativeMenu + ' menu=' + hasMenu + ' ta=' + (ta ? ta.value.length : '-') + ' bubbles=[' + bs.join('; ') + ']';
  };
  setInterval(upd, 150);
  document.getElementById('qa-open-distant').onclick = (e) => { e.stopPropagation(); const a=window.__SimPulseApp; a.openSimMenu(a.state.game.contacts[1]); };
  document.getElementById('qa-cfg-blocked').onclick = async (e) => { e.stopPropagation(); await postCfg({approachMode:'route_blocked', speed:2, simMotion:false}); await window.__SimPulseApp.refreshState(); };
  document.getElementById('qa-push-stale').onclick = async (e) => { e.stopPropagation(); const a=window.__SimPulseApp; await postCfg({pushEvent:{id:'stale_'+Date.now(), type:'open_sim_menu', payload:{sim:a.state.game.contacts[0]}, ts:(Date.now()/1000)-5}}); };
  document.getElementById('qa-cfg-paused').onclick = async (e) => { e.stopPropagation(); await postCfg({speed:0, approachMode:'immediate', aiDelayMs:1200, simMotion:true}); await window.__SimPulseApp.refreshState(); };
  document.getElementById('qa-open-say-near').onclick = (e) => { e.stopPropagation(); const a=window.__SimPulseApp; a.openSayModal([a.state.game.contacts[0]], 'editor'); };
  document.getElementById('qa-cfg-dual').onclick = async (e) => { e.stopPropagation(); await postCfg({speed:2, approachMode:'immediate', aiDelayMs:1200, simMotion:true}); await window.__SimPulseApp.refreshState(); };
  document.getElementById('qa-call-confirm').onclick = async (e) => { e.stopPropagation(); await postCfg({callMode:'confirm'}); const a=window.__SimPulseApp; a.triggerIncomingCall(a.state.game.contacts[0]); };
  document.getElementById('qa-call-fail').onclick = async (e) => { e.stopPropagation(); await postCfg({callMode:'fail'}); const a=window.__SimPulseApp; a.triggerIncomingCall(a.state.game.contacts[0]); };
  document.getElementById('qa-open-settings').onclick = (e) => {
    e.stopPropagation();
    const a = window.__SimPulseApp;
    a.ui.settingsOpen = true;
    a.renderSettingsPanel();
  };
  document.getElementById('qa-open-slow-dm').onclick = async (e) => {
    e.stopPropagation();
    await postCfg({aiDelayMs: 1800});
    const a = window.__SimPulseApp;
    const c = a.state.game.contacts[0];
    const tid = 'dm_' + c.id;
    if (!a.state.threads[tid]) {
      a.state.threads[tid] = { id: tid, title: c.name, isGroup: false, participants: [c], unread: 0, messages: [] };
    }
    a.togglePhone(true);
    if (a.ui.phoneLockTimer) { clearTimeout(a.ui.phoneLockTimer); a.ui.phoneLockTimer = null; }
    a.ui.phoneStack = [{ screen: 'home' }, { screen: 'messages' }, { screen: 'thread', threadId: tid }];
    a.renderPhone();
  };
  document.getElementById('qa-open-profile-elena').onclick = (e) => {
    e.stopPropagation();
    const a = window.__SimPulseApp;
    a.openProfileModal(a.state.game.contacts[0]);
  };
  document.getElementById('qa-open-bank').onclick = (e) => {
    e.stopPropagation();
    const a = window.__SimPulseApp;
    a.togglePhone(true);
    if (a.ui.phoneLockTimer) { clearTimeout(a.ui.phoneLockTimer); a.ui.phoneLockTimer = null; }
    a.ui.phoneStack = [{ screen: 'home' }, { screen: 'bank' }];
    a.renderPhone();
  };
  document.getElementById('qa-open-camera').onclick = (e) => {
    e.stopPropagation();
    window.__SimPulseApp.openCameraViewfinder();
  };
});
