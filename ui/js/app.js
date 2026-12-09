// Main SimPulse UI Controller: state sync, navigation stack, rapid-click animation guard, Escape layers, event routing
(function () {
  const I = window.SimPulseIcons;
  const B = window.SimPulseBridge;
  const Session = window.SimPulseSession;
  const esc = I.esc;
  const terminalAi = r => !!r && r.ok === false && r.mode === 'error' && ['ai_invalid_reply','ai_timeout','ai_unavailable','ai_limit','ai_changed'].includes(r.code);
  const uid = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
  const Ru = window.SimPulseRu || { simLeftLot: (s) => 'Собеседник ушёл с участка.', simDepartedTalk: (s) => 'Собеседник ушёл — разговор на участке завершён.', callGreeting: () => 'Алло! Привет, здорово, что удалось дозвониться. Как ты?' };
  const S = window.SimPulseSounds || { setEnabled(){}, tap(){}, unlock(){}, msgSend(){}, msgRecv(){}, shutter(){}, startRingtone(){}, stopRingtone(){} };
  const PhoneApps = window.SimPulsePhoneApps;
  const WorldUI = window.SimPulseWorldUI;

  const app = {
    state: {
      game: {
        inGame: false,
        inLiveMode: false,
        clock: { dayShort: '', dayFull: '', timeStr: '—', isPaused: false },
        lot: { name: 'Ожидание игры', world: '' },
        activeSim: { id: '', name: '', funds: 0, traits: [] },
        contacts: [],
      },
      settings: { animations: true, bubbleSize: 'medium', phoneTheme: 'midnight', phoneCase: 'titanium', bubbleOpacity: 0.94, topNotifications: true, backendUrl: 'http://127.0.0.1:41938' },
      backend: { connected: false, aiReady: false, provider: '', model: '', url: 'http://127.0.0.1:41938' },
      threads: {},
      diary: [],
      photos: [],
      notes: {},
      bios: {},
      timers: [],
      socialPosts: [],
      feedTrends: [],
      feedNotifications: [],
      rumors: [],
      promises: [],
      bank: { balance: 0, transactions: [], loans: [] },
    },
    ui: {
      phoneOpen: false,
      phoneLockTimer: null,
      phoneStack: [{ screen: 'lock' }],
      phoneSheet: null,
      incomingCall: null,
      activeCall: null,
      activeCallTimer: null,
      settingsOpen: false,
      simMenuTarget: null,
      simMenuPreview: null,
      _simMenuOpenedAt: 0,
      _simMenuClosedAt: 0,
      _inputPauseActive: false,
      _inputPauseSource: null,
      _anchorPolling: false,
      sayModal: null,
      sayDrafts: {},
      pendingApproach: null,
      profileModal: null,
      bubbles: [],
      _bubbleTimers: {},
      toast: null,
      toastTimer: null,
      // App sub-state
      chatDrafts: {}, draftThreads: Object.create(null),
      chatErrors: {},
      chatTyping: {},
      chatPending: {},
      contactSearch: '',
      groupCreateMode: false,
      groupSelected: [],
      groupTitle: '',
      cameraMode: 'photo',
      cameraGrid: true,
      cameraTimer: 0,
      cameraZoom: '1x',
      cameraViewfinder: false,
      cameraCountdown: 0,
      cameraCapturing: false,
      cameraFlash: false,
      bankTransferBusy: false,
      scope: '', bridgeMode: 'loading', sceneId: '', lastSnapshotAt: 0,
      bankIntent: null, clearHistoryArmed: false, clearHistoryBusy: false,
      pendingTurns: Object.create(null), streamEnabled: false, streamDrafts: Object.create(null),
      bankRecipientId: null,
      bankAmountDraft: '250',
      photoTab: 'all',
      selectedPhotoId: null,
      feedTab: 'for_you',
      feedSub: 'list',
      feedPostId: null,
      activeStorySimId: null,
      feedDraft: '',
      islandTimer: null,
      lastWpKey: '',
      bankTab: 'summary',
      bankFilter: 'all',
      backendConfig: null,
      backendUsage: null,
      backendTestMsg: '',
      _refreshing: false,
    },

    persistDrafts() {
      const descriptors = Object.create(null);
      for (const [id, text] of Object.entries(this.ui.chatDrafts)) {
        const th = this.state.threads[id] || this.ui.draftThreads[id];
        if (!text || !th) continue;
        descriptors[id] = {id, title:th.title, isGroup:!!th.isGroup,
          participants:(th.participants || []).map(p=>({id:p.id,name:p.name,accent:p.accent})), unread:0,messages:[]};
      }
      this.ui.draftThreads = descriptors;
      return Session.write(this.ui.scope, 'drafts:' + String((this.state.game.activeSim || {}).id || ''), {
        chat: this.ui.chatDrafts, threads:descriptors, say: this.ui.sayDrafts, feed: this.ui.feedDraft,
        pending: this.ui.chatPending, pendingTurns: this.ui.pendingTurns, streamEnabled: this.ui.streamEnabled === true
      });
    },
    turnId(kind, parts) {
      const key = JSON.stringify([kind, this.ui.sceneId, this.state.game.activeSim && this.state.game.activeSim.id, parts]);
      if (!this.ui.pendingTurns[key]) { this.ui.pendingTurns[key] = uid(); this.persistDrafts(); }
      return this.ui.pendingTurns[key];
    },
    finishTurn(id) {
      for (const key of Object.keys(this.ui.pendingTurns)) if (this.ui.pendingTurns[key] === id) delete this.ui.pendingTurns[key];
      this.persistDrafts();
    },
    setBankIntent(intent) {
      if (!Session.write(this.ui.scope, 'bank', intent)) return false;
      this.ui.bankIntent = intent;
      return true;
    },
    getTotalUnread() {
      let n = 0;
      for (const th of Object.values(this.state.threads || {})) {
        n += (th.unread || 0);
      }
      return n;
    },

    currentPhoneRoute() {
      const st = this.ui.phoneStack;
      return st[st.length - 1] || { screen: 'home' };
    },

    isLandscapeRoute(route) {
      return route && (route.screen === 'camera' || route.screen === 'photos');
    },

    showToast(title, body) {
      if (this.ui.toastTimer) clearTimeout(this.ui.toastTimer);
      this.ui.toast = { title, body };
      this.renderToast();
      this.ui.toastTimer = setTimeout(() => {
        this.ui.toast = null;
        this.renderToast();
      }, 3600);
    },

    applySettingsToDOM() {
      const s = this.state.settings || {};
      document.body.setAttribute('data-anim', s.animations === false ? 'off' : 'on');
      document.body.setAttribute('data-bubble-size', s.bubbleSize || 'medium');
      document.body.setAttribute('data-theme', s.phoneTheme || 'auto');
      document.body.setAttribute('data-case', s.phoneCase || 'titanium');
      S.setEnabled(s.soundEnabled !== false);
      const hour = (this.state.game && this.state.game.clock && typeof this.state.game.clock.hour === 'number')
        ? this.state.game.clock.hour
        : 20;
      const wpKey = (s.phoneTheme || 'auto') + '_' + hour;
      if (wpKey !== this.ui.lastWpKey) {
        this.ui.lastWpKey = wpKey;
        const wp = document.getElementById('phone-wallpaper');
        if (wp) wp.innerHTML = I.twilightWallpaper(s.phoneTheme || 'auto', hour);
      }
    },

    showIsland(text, opts) {
      const o = opts || {};
      const el = document.getElementById('dynamic-island');
      if (!el) return;
      if (this.ui.islandTimer) { clearTimeout(this.ui.islandTimer); this.ui.islandTimer = null; }
      el.classList.add('expanded');
      el.innerHTML = `
        <span class="island-live-text">${esc(text)}</span>
        ${o.eq ? '<span class="island-eq"><i></i><i></i><i></i></span>' : '<span class="island-lens"></span>'}`;
      if (!o.sticky) {
        this.ui.islandTimer = setTimeout(() => this.hideIsland(), o.duration || 2800);
      }
    },

    hideIsland() {
      const el = document.getElementById('dynamic-island');
      if (!el) return;
      if (this.ui.islandTimer) { clearTimeout(this.ui.islandTimer); this.ui.islandTimer = null; }
      el.classList.remove('expanded');
      el.innerHTML = '<div class="island-speaker"></div><div class="island-lens"></div>';
    },

    beginInputPause(source) {
      if (this.ui._inputPauseActive) return;
      this.ui._inputPauseActive = true;
      this.ui._inputPauseSource = source || 'input';
      B.apiPost('/api/game/pause', {}).catch(() => {});
    },

    endInputPause() {
      if (!this.ui._inputPauseActive) return;
      this.ui._inputPauseActive = false;
      this.ui._inputPauseSource = null;
      B.apiPost('/api/game/restore_speed', {}).catch(() => {});
    },

    openSimMenu(sim, eventTs) {
      if (!sim) return;
      if (this.ui.sayModal || this.ui.profileModal) return;
      if (eventTs && (eventTs * 1000) < (this.ui._simMenuClosedAt - 50)) return;
      this.ui.simMenuTarget = sim;
      this.ui.simMenuPreview = null;
      this.ui._simMenuOpenedAt = Date.now();
      this.renderSimMenu();
      B.setSimMenuOpen(true);
      B.scheduleHitRectsSync();
      B.refocusGame();
    },

    closeSimMenu(refocus) {
      if (!this.ui.simMenuTarget && !this.ui.simMenuPreview) return;
      this.ui.simMenuTarget = null;
      this.ui.simMenuPreview = null;
      this.ui._simMenuClosedAt = Date.now();
      this.renderSimMenu();
      B.setSimMenuOpen(false);
      B.scheduleHitRectsSync();
      if (refocus !== false) B.refocusGame();
    },

    startBubbleTypewriter(b) {
      if (!b || b._typewriterStarted) return;
      b._typewriterStarted = true;
      const full = String(b.text || '');
      const animOn = this.state.settings.animations !== false;
      if (!animOn || full.length <= 2) {
        b._typedText = full;
        b._typewriterDone = true;
        const node = document.querySelector(`.bubble-text-content[data-bubble-id="${b.id}"]`);
        if (node) node.textContent = full;
        return;
      }
      const speed = Math.max(0.5, Number(this.state.settings.textSpeed || 1.0));
      const msPerChar = Math.max(12, Math.round(28 / speed));
      b._typedText = '';
      b._typewriterDone = false;
      const initialNode = document.querySelector(`.bubble-text-content[data-bubble-id="${b.id}"]`);
      if (initialNode) initialNode.textContent = '';
      let pos = 0;
      const step = () => {
        if (!this.ui.bubbles.some(x => x.id === b.id)) return;
        pos = Math.min(full.length, pos + 2);
        b._typedText = full.slice(0, pos);
        const node = document.querySelector(`.bubble-text-content[data-bubble-id="${b.id}"]`);
        if (node) node.textContent = b._typedText;
        if (pos < full.length) {
          setTimeout(step, msPerChar);
        } else {
          b._typedText = full;
          b._typewriterDone = true;
          B.syncHitRects();
        }
      };
      setTimeout(step, msPerChar);
    },

    animateBubblesTypewriter(bubbles) {
      if (!bubbles || !bubbles.length) return;
      for (const b of bubbles) {
        this.startBubbleTypewriter(b);
      }
    },

    upsertSpeechBubble(bubble) {
      if (!bubble || !bubble.id) return;
      const sid = String(bubble.simId || '');
      // Replace any previous bubble belonging to the SAME Sim, while preserving all OTHER Sims' bubbles
      for (const old of this.ui.bubbles) {
        if (String(old.simId || '') === sid) {
          if (this.ui._bubbleTimers[old.id]) {
            clearTimeout(this.ui._bubbleTimers[old.id]);
            delete this.ui._bubbleTimers[old.id];
          }
        }
      }
      this.ui.bubbles = this.ui.bubbles.filter(x => String(x.simId || '') !== sid);
      this.ui.bubbles.push(bubble);
      this.syncBubblesDom();

      const baseDur = (this.state.settings.bubbleDuration || 7) * 1000;
      const speed = Math.max(0.5, Number(this.state.settings.textSpeed || 1.0));
      const estTypingMs = Math.ceil(String(bubble.text || '').length / 2) * Math.max(12, Math.round(28 / speed));
      const totalDur = Math.max(baseDur, estTypingMs + 4200);
      this.ui._bubbleTimers[bubble.id] = setTimeout(() => {
        delete this.ui._bubbleTimers[bubble.id];
        this.removeBubbleById(bubble.id);
      }, totalDur);
    },

    removeBubbleById(id) {
      if (this.ui._bubbleTimers[id]) {
        clearTimeout(this.ui._bubbleTimers[id]);
        delete this.ui._bubbleTimers[id];
      }
      const next = this.ui.bubbles.filter(b => b.id !== id);
      if (next.length !== this.ui.bubbles.length) {
        this.ui.bubbles = next;
        this.syncBubblesDom();
      }
    },

    clearAllBubbles() {
      for (const id of Object.keys(this.ui._bubbleTimers || {})) {
        clearTimeout(this.ui._bubbleTimers[id]);
      }
      this.ui._bubbleTimers = {};
      if (this.ui.bubbles.length) {
        this.ui.bubbles = [];
        this.syncBubblesDom();
      }
    },

    updateViewportScale() {
      const w = window.innerWidth || 1536;
      const h = window.innerHeight || 864;
      const scale = Math.max(0.75, Math.min(1.22, h / 864));
      document.documentElement.style.setProperty('--ui-scale', scale.toFixed(3));
      B.apiPost('/api/viewport', { width: w, height: h }).catch(() => {});
      B.syncHitRects();
    },

    // ==================== PHONE OPEN / CLOSE (Rapid-click safe) ====================
    togglePhone(forceState) {
      const next = (typeof forceState === 'boolean') ? forceState : !this.ui.phoneOpen;
      if (this.ui.phoneLockTimer) {
        clearTimeout(this.ui.phoneLockTimer);
        this.ui.phoneLockTimer = null;
      }
      this.ui.phoneOpen = next;
      const anchor = document.getElementById('phone-anchor');
      const btn = document.getElementById('hud-phone-btn');
      if (next) {
        if (this.ui.simMenuTarget) { this.closeSimMenu(false); }
        this.ui.phoneSheet = null;
        this.ui.phoneStack = [{ screen: 'lock' }];
        anchor.classList.remove('closed');
        if (btn) btn.classList.add('active');
        S.unlock();
        this.renderPhone();
        const animOn = this.state.settings.animations !== false;
        if (animOn) {
          this.ui.phoneLockTimer = setTimeout(() => {
            if (this.ui.phoneOpen && this.currentPhoneRoute().screen === 'lock') {
              this.ui.phoneStack = [{ screen: 'home' }];
              this.renderPhone();
            }
          }, 520);
        } else {
          this.ui.phoneStack = [{ screen: 'home' }];
          this.renderPhone();
        }
      } else {
        this.endInputPause();
        this.ui.phoneSheet = null;
        this.ui.incomingCall = null;
        anchor.classList.add('closed');
        if (btn) btn.classList.remove('active');
        document.getElementById('phone-shell').classList.remove('landscape');
        B.refocusGame();
      }
      B.scheduleHitRectsSync();
    },

    openApp(appId) {
      if (!['messages','contacts','feed','camera','photos','settings','bank','timers'].includes(appId)) return;
      if (appId === 'camera') {
        this.openCameraViewfinder();
        return;
      }
      this.ui.phoneSheet = null;
      this.ui.selectedPhotoId = null;
      this.ui.feedSub = 'list';
      this.ui.groupCreateMode = false;
      this.ui.phoneStack.push({ screen: appId });
      this.renderPhone();
    },

    renderCameraViewfinder() {
      const layer = document.getElementById('camera-viewfinder-layer');
      const settingsBtn = document.getElementById('hud-settings-btn');
      if (!layer) return;
      if (!this.ui.cameraViewfinder) {
        layer.classList.add('hidden');
        layer.innerHTML = '';
        if (settingsBtn) settingsBtn.classList.remove('hidden');
      } else {
        layer.classList.remove('hidden');
        layer.innerHTML = WorldUI.renderCameraViewfinder(this);
        if (settingsBtn) settingsBtn.classList.add('hidden');
      }
      B.scheduleHitRectsSync();
    },

    openCameraViewfinder() {
      this.ui.cameraViewfinder = true;
      this.ui.cameraCountdown = 0;
      this.ui.cameraCapturing = false;
      this.ui.cameraFlash = false;
      const phoneAnchor = document.getElementById('phone-anchor');
      if (phoneAnchor) phoneAnchor.classList.add('closed');
      if (this.ui.simMenuTarget) this.closeSimMenu(false);
      this.renderCameraViewfinder();
      B.refocusGame();
    },

    closeCameraViewfinder(reopenPhone, targetScreen) {
      this.ui.cameraViewfinder = false;
      this.ui.cameraCountdown = 0;
      this.ui.cameraCapturing = false;
      this.ui.cameraFlash = false;
      this.renderCameraViewfinder();
      if (reopenPhone) {
        this.ui.phoneOpen = true;
        const phoneAnchor = document.getElementById('phone-anchor');
        if (phoneAnchor) phoneAnchor.classList.remove('closed');
        if (targetScreen) {
          this.ui.phoneStack = [{ screen: 'home' }, { screen: targetScreen }];
        }
        this.renderPhone();
      } else {
        this.togglePhone(false);
      }
      B.scheduleHitRectsSync();
    },

    phoneBack() {
      if (this.ui.phoneSheet) {
        this.ui.phoneSheet = null;
        this.renderPhoneSheet();
        return;
      }
      const cur = this.currentPhoneRoute();
      if (cur.screen === 'photos' && this.ui.selectedPhotoId) {
        this.ui.selectedPhotoId = null;
        this.renderPhone();
        return;
      }
      if (cur.screen === 'feed' && this.ui.feedSub !== 'list') {
        this.ui.feedSub = 'list';
        this.renderPhone();
        return;
      }
      if (cur.screen === 'contacts' && this.ui.groupCreateMode) {
        this.ui.groupCreateMode = false;
        this.renderPhone();
        return;
      }
      if (this.ui.phoneStack.length > 1) {
        this.ui.phoneStack.pop();
        this.renderPhone();
      } else {
        this.togglePhone(false);
      }
    },

    phoneGoHome() {
      this.ui.phoneSheet = null;
      this.ui.selectedPhotoId = null;
      this.ui.phoneStack = [{ screen: 'home' }];
      this.renderPhone();
    },

    // ==================== RENDERERS ====================
    renderHud() {
      const badge = document.getElementById('hud-phone-badge');
      if (!badge) return;
      const unread = this.getTotalUnread();
      if (unread > 0) {
        badge.textContent = String(unread);
        badge.classList.remove('hidden');
      } else {
        badge.classList.add('hidden');
      }
    },

    renderPhone() {
      const shell = document.getElementById('phone-shell');
      const content = document.getElementById('phone-content');
      if (!this.ui.phoneOpen) return;

      const route = this.currentPhoneRoute();
      shell.classList.toggle('landscape', this.isLandscapeRoute(route));

      // Preserve chat scroll if user is reading older messages
      const prevChatBox = document.getElementById('chat-scroll-box');
      const wasAtBottom = prevChatBox ? (prevChatBox.scrollHeight - prevChatBox.scrollTop - prevChatBox.clientHeight < 36) : true;
      const prevScrollTop = prevChatBox ? prevChatBox.scrollTop : 0;

      let html = '';
      switch (route.screen) {
        case 'lock':       html = PhoneApps.renderLock(this); break;
        case 'home':       html = PhoneApps.renderHome(this); break;
        case 'messages':   html = PhoneApps.renderMessagesInbox(this); break;
        case 'thread':     html = PhoneApps.renderChatThread(this, route.threadId); break;
        case 'contacts':   html = PhoneApps.renderContacts(this); break;
        case 'camera':     html = PhoneApps.renderCamera(this); break;
        case 'photos':     html = PhoneApps.renderPhotos(this); break;
        case 'feed':       html = PhoneApps.renderFeed(this); break;
        case 'bank':       html = PhoneApps.renderBank(this); break;
        case 'timers':     html = PhoneApps.renderTimers(this); break;
        case 'settings':   html = PhoneApps.renderPhoneSettings(this); break;
        default:           html = PhoneApps.renderHome(this); break;
      }

      content.innerHTML = html;

      const newChatBox = document.getElementById('chat-scroll-box');
      if (newChatBox) {
        if (wasAtBottom) newChatBox.scrollTop = newChatBox.scrollHeight;
        else newChatBox.scrollTop = prevScrollTop;
      }

      this.renderPhoneSheet();
      this.renderIncomingCall();
      setTimeout(() => B.syncHitRects(), 20);
      setTimeout(() => B.syncHitRects(), 290);
    },

    renderPhoneSheet() {
      const bg = document.getElementById('phone-sheet-backdrop');
      const sh = document.getElementById('phone-sheet');
      const type = this.ui.phoneSheet;
      if (!type) {
        bg.classList.add('hidden');
        sh.classList.add('hidden');
        sh.innerHTML = '';
        return;
      }
      bg.classList.remove('hidden');
      sh.classList.remove('hidden');

      if (type === 'emoji') {
        const emojis = ['😊','😂','❤️','🔥','✨','☕','🎉','👍','😍','🤔','🌙','🎶'];
        sh.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;"><b>Эмодзи</b><button class="icon-btn" data-act="close-sheet">${I.NAV.close}</button></div>
          <div style="display:grid;grid-template-columns:repeat(6,1fr);gap:6px;">
            ${emojis.map(e => `<button class="btn" style="font-size:18px;padding:6px;" data-act="insert-emoji" data-val="${e}">${e}</button>`).join('')}
          </div>`;
      } else if (type === 'attach') {
        const photos = this.state.photos || [];
        sh.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;"><b>Вложить фото</b><button class="icon-btn" data-act="close-sheet">${I.NAV.close}</button></div>
          ${photos.map(p => `
            <div class="list-row" data-act="attach-photo" data-id="${esc(p.id)}">
              <div style="width:44px;height:30px;border-radius:6px;overflow:hidden;">${I.photoCanvasSvg(p)}</div>
              <div class="row-main"><div class="row-title">${esc(p.title)}</div><div class="row-sub">${esc(p.lotName)}</div></div>
            </div>`).join('')}`;
      }
      B.syncHitRects();
    },

    speakText(text, voiceLabel) {
      if (!window.speechSynthesis || !text) return;
      try {
        window.speechSynthesis.cancel();
        const u = new SpeechSynthesisUtterance(String(text));
        u.lang = (this.state.settings.language === 'en') ? 'en-US' : 'ru-RU';
        u.volume = Math.max(0.1, Math.min(1, Number(this.state.settings.voiceVolume || 75) / 100));
        u.pitch = (voiceLabel && /Максим|Даниил/.test(voiceLabel)) ? 0.85 : 1.08;
        window.speechSynthesis.speak(u);
      } catch (e) {}
    },

    renderIncomingCall() {
      const el = document.getElementById('phone-call-overlay');
      if (!this.ui.incomingCall && !this.ui.activeCall) {
        el.classList.add('hidden');
        el.innerHTML = '';
        return;
      }
      el.classList.remove('hidden');
      const caller = this.ui.incomingCall || (this.ui.activeCall && this.ui.activeCall.caller);
      el.innerHTML = PhoneApps.renderIncomingCall(caller, this.ui.activeCall);
      B.syncHitRects();
    },

    renderSettingsPanel() {
      const anchor = document.getElementById('settings-panel-anchor');
      const panel = document.getElementById('settings-panel');
      const btn = document.getElementById('hud-settings-btn');
      if (!this.ui.settingsOpen) {
        anchor.classList.add('closed');
        btn.classList.remove('active');
      } else {
        panel.innerHTML = WorldUI.renderModSettingsPanel(this);
        anchor.classList.remove('closed');
        btn.classList.add('active');
      }
      setTimeout(() => B.syncHitRects(), 40);
      setTimeout(() => B.syncHitRects(), 260);
    },

    renderSimMenu() {
      const el = document.getElementById('sim-menu-layer');
      el.innerHTML = WorldUI.renderSimMenu(this);
      B.scheduleHitRectsSync();
    },

    renderSayModal() {
      const bg = document.getElementById('say-modal-backdrop');
      const box = document.getElementById('say-modal');
      if (!this.ui.sayModal) {
        bg.classList.add('hidden');
        box.innerHTML = '';
        B.scheduleHitRectsSync();
        return;
      }
      bg.classList.remove('hidden');
      box.innerHTML = WorldUI.renderSayModal(this);
      const ta = document.getElementById('say-textarea');
      if (ta) {
        setTimeout(() => { ta.focus(); B.setInputFocus(true); }, 30);
      }
      B.scheduleHitRectsSync();
    },

    renderProfileModal() {
      const bg = document.getElementById('profile-modal-backdrop');
      const box = document.getElementById('profile-modal');
      if (!this.ui.profileModal) {
        bg.classList.add('hidden');
        box.innerHTML = '';
        B.scheduleHitRectsSync();
        return;
      }
      bg.classList.remove('hidden');
      box.innerHTML = WorldUI.renderProfileModal(this);
      B.scheduleHitRectsSync();
    },

    syncBubblesDom() {
      const layer = document.getElementById('bubbles-layer');
      if (!layer) return;
      const bubbles = this.ui.bubbles || [];
      const activeIds = new Set(bubbles.map(b => b.id));

      // Remove only bubbles that are no longer active
      for (const node of Array.from(layer.querySelectorAll('.speech-bubble'))) {
        const bid = node.getAttribute('data-bubble-id');
        if (!activeIds.has(bid)) {
          node.remove();
        }
      }

      // Append only brand-new bubbles (NEVER recreate existing DOM nodes!)
      const newlyAdded = [];
      for (const b of bubbles) {
        const existing = layer.querySelector(`.speech-bubble[data-bubble-id="${b.id}"]`);
        if (!existing) {
          const coords = WorldUI.computeBubbleAnchor(this, b);
          const wrap = document.createElement('div');
          wrap.innerHTML = WorldUI.renderSingleBubbleHtml(this, b, coords).trim();
          const el = wrap.firstElementChild;
          if (el) {
            layer.appendChild(el);
            newlyAdded.push(b);
          }
        }
      }

      for (const b of newlyAdded) {
        this.startBubbleTypewriter(b);
      }
      this.updateBubblePositions();
      B.scheduleHitRectsSync();
    },

    renderBubbles() {
      this.syncBubblesDom();
    },

    updateBubblePositions() {
      const bubbles = this.ui.bubbles || [];
      if (!bubbles.length) return;
      const opacity = (this.state.settings && this.state.settings.bubbleOpacity) || 0.94;
      const positions = bubbles.map(b => ({ b, pos: WorldUI.computeBubbleAnchor(this, b) }));

      // Minimal pixel-aware separation nudge ONLY when two visible bubbles would actually overlap
      const vw = Math.max(480, window.innerWidth || 1536);
      const vh = Math.max(360, window.innerHeight || 864);
      if (positions.length >= 2) {
        for (let i = 0; i < positions.length; i++) {
          for (let j = i + 1; j < positions.length; j++) {
            const p1 = positions[i].pos;
            const p2 = positions[j].pos;
            const n1 = document.querySelector(`.speech-bubble[data-bubble-id="${positions[i].b.id}"]`);
            const n2 = document.querySelector(`.speech-bubble[data-bubble-id="${positions[j].b.id}"]`);
            const w1 = (n1 && n1.offsetWidth) || 260;
            const w2 = (n2 && n2.offsetWidth) || 260;
            const h1 = (n1 && n1.offsetHeight) || 120;
            const h2 = (n2 && n2.offsetHeight) || 120;
            const minSepX = Math.min(44, (((w1 + w2) / 2 + 14) / vw) * 100);
            const minSepY = Math.min(28, (((h1 + h2) / 2 + 8) / vh) * 100);
            const dx = p2.leftPct - p1.leftPct;
            const dy = p2.topPct - p1.topPct;
            if (Math.abs(dx) < minSepX && Math.abs(dy) < minSepY) {
              const push = (minSepX - Math.abs(dx)) / 2 + 1.0;
              const dir = dx >= 0 ? 1 : -1;
              p1.leftPct = Math.max(12, Math.min(88, p1.leftPct - dir * push));
              p2.leftPct = Math.max(12, Math.min(88, p2.leftPct + dir * push));
            }
          }
        }
      }

      let syncNeeded = false;
      for (const item of positions) {
        const node = document.querySelector(`.speech-bubble[data-bubble-id="${item.b.id}"]`);
        if (!node) continue;
        const leftPct = item.pos.leftPct;
        const topPct = item.pos.topPct;
        const prevL = parseFloat(node.style.left || String(leftPct));
        const prevT = parseFloat(node.style.top || String(topPct));
        const dl = Math.abs(leftPct - prevL);
        const dt = Math.abs(topPct - prevT);
        if (dl >= 0.25 || dt >= 0.25) {
          node.style.left = leftPct.toFixed(2) + '%';
          node.style.top = topPct.toFixed(2) + '%';
          if (dl >= 1.0 || dt >= 1.0) syncNeeded = true;
        }
        node.style.opacity = String(opacity);
      }
      if (syncNeeded) B.syncHitRects();
    },

    async refreshAnchors() {
      if (this.ui._anchorPolling || !this.ui.bubbles.length) return;
      this.ui._anchorPolling = true;
      try {
        const data = await B.apiGet('/api/anchors');
        if (data && data.activeSim && this.state.game && this.state.game.activeSim) {
          this.state.game.activeSim.screenX = data.activeSim.screenX;
          this.state.game.activeSim.screenY = data.activeSim.screenY;
          this.state.game.activeSim.onScreen = data.activeSim.onScreen;
        }
        if (data && data.contacts && this.state.game && Array.isArray(this.state.game.contacts)) {
          for (const c of this.state.game.contacts) {
            const a = data.contacts[String(c.id)];
            if (a) {
              c.screenX = a.screenX;
              c.screenY = a.screenY;
              c.onScreen = a.onScreen;
              if (typeof a.distance === 'number') c.distance = a.distance;
              if (typeof a.inChatGroup === 'boolean') c.inChatGroup = a.inChatGroup;
            }
          }
        }
        this.updateBubblePositions();
      } catch (e) {
      } finally {
        this.ui._anchorPolling = false;
      }
    },

    renderApproachBanner() {
      const el = document.getElementById('approach-layer');
      if (!el) return;
      el.innerHTML = WorldUI.renderApproachBanner(this);
      B.syncHitRects();
    },

    checkDepartedDialogueTargets() {
      const contacts = this.state.game.contacts || [];
      if (!contacts.length) return;

      // Radial menu stays open at any distance on the lot; close ONLY if target actually left the lot
      if (this.ui.simMenuTarget) {
        const cur = contacts.find(c => c.id === this.ui.simMenuTarget.id);
        if (cur && !cur.onLot) {
          this.closeSimMenu(false);
          this.showToast('Разговор завершён', Ru.simLeftLot(cur));
        }
      }

      // While Sim is approaching, never interfere with pending approach; clean up stale NPC bubbles after conversation ends
      if (this.ui.bubbles.length && !this.ui.pendingApproach) {
        let departedSim = null;
        const toRemove = [];
        for (const b of this.ui.bubbles) {
          if (b.isSelf) continue;
          const cur = contacts.find(c => c.id === b.simId);
          if (cur && (!cur.onLot || (!cur.inChatGroup && typeof cur.distance === 'number' && cur.distance > 16))) {
            departedSim = cur;
            toRemove.push(b.id);
          }
        }
        if (toRemove.length) {
          for (const id of toRemove) this.removeBubbleById(id);
          if (departedSim) {
            this.showToast('Разговор завершён', Ru.simDepartedTalk(departedSim));
          }
        }
      }
    },

    renderToast() {
      const el = document.getElementById('top-toast-layer');
      if (!this.ui.toast) {
        el.innerHTML = '';
        B.syncHitRects();
        return;
      }
      el.innerHTML = `
        <div class="top-toast hit-target">
          <div style="font-size:18px;">✦</div>
          <div style="flex:1;">
            <div style="font-size:12px;font-weight:700;">${esc(this.ui.toast.title)}</div>
            <div style="font-size:11px;color:var(--text-dim);">${esc(this.ui.toast.body)}</div>
          </div>
        </div>`;
      B.syncHitRects();
    },

    // ==================== ACTIONS ====================
    async refreshState() {
      if (this.ui._refreshing) return;
      this.ui._refreshing = true;
      try {
        const query = new URLSearchParams();
        if (this.ui.stateVersion != null) query.set('since', this.ui.stateVersion);
        if (this.ui.feedVersion != null) query.set('sinceFeed', this.ui.feedVersion);
        const data = await B.apiGet('/api/state' + (query.toString() ? '?' + query.toString() : ''));
        if (!data || !data.game) throw new Error('Нет состояния игры');
        const scope = Session.scope(data.saveSlot);
        const oldActor = String((this.state.game.activeSim || {}).id || '');
        const newActor = String((data.game.activeSim || {}).id || '');
        if (this.ui.scope && (scope !== this.ui.scope || newActor !== oldActor || String(data.sceneId || '') !== this.ui.sceneId)) {
          // Recreate all transient panels, callbacks and in-flight requests. Never merge saves.
          this.ui.lastSnapshotAt = 0;
          window.location.reload();
          return;
        }
        if (scope && this.ui.scope !== scope) {
          const drafts = Session.read(scope, 'drafts:' + newActor, {});
          this.ui.streamEnabled = drafts.streamEnabled === true;
          this.ui.pendingTurns = Object.assign(Object.create(null), drafts.pendingTurns || {});
          this.ui.chatPending = Object.assign(Object.create(null), drafts.pending || {});
          // A restart is not proof of failure. Keep the original request receipt for manual retry.
          for (const list of Object.values(this.ui.chatPending)) for (const item of list) {
            if (item.status === 'pending') { item.status = 'failed'; item.errorText = 'Нет подтверждения. Можно проверить тот же запрос.'; }
          }
          this.ui.draftThreads = Object.assign(Object.create(null), drafts.threads || {});
          this.ui.chatDrafts = Object.assign(Object.create(null), drafts.chat || {});
          this.ui.sayDrafts = Object.assign(Object.create(null), drafts.say || {});
          this.ui.feedDraft = String(drafts.feed || '');
          this.ui.scope = scope;
          this.ui.bankIntent = Session.read(scope, 'bank', null);
        }
        this.ui.sceneId = String(data.sceneId || '');
        this.ui.bridgeMode = data.preview === true ? 'preview' : B.hasHost && data.game.inGame && scope ? 'live' : 'waiting';
        this.state.wickedWhimsInstalled = data.wickedWhimsInstalled === true || data.game.wickedWhimsInstalled === true;
        B.setSaveSlot(scope, data.game.activeSim && data.game.activeSim.id, this.ui.sceneId);
        this.state.game = data.game;
        this.state.backend = data.backend || this.state.backend;
        this.state.settings = data.settings || this.state.settings;
        // Preserve any thread currently awaiting an AI response so optimistic bubbles never vanish
        const incomingThreads = data.threads || this.state.threads;
        for (const [tid, th] of Object.entries(this.ui.draftThreads)) {
          if (!incomingThreads[tid] && this.ui.chatDrafts[tid]) incomingThreads[tid] = th;
        }
        for (const tid of Object.keys(this.ui.chatTyping || {})) {
          if (this.ui.chatTyping[tid] && this.state.threads[tid]) {
            incomingThreads[tid] = this.state.threads[tid];
          }
        }
        // Preserve newly opened local threads (before first message is saved on server) and threads with pending/failed messages
        const curRoute = this.currentPhoneRoute();
        if (curRoute && curRoute.threadId && !incomingThreads[curRoute.threadId] && this.state.threads[curRoute.threadId]) {
          incomingThreads[curRoute.threadId] = this.state.threads[curRoute.threadId];
        }
        for (const tid of Object.keys(this.ui.chatPending || {})) {
          const queued = this.ui.chatPending[tid] || [];
          if (queued.length && !incomingThreads[tid]) {
            const packet = queued[0].packet;
            if (this.state.threads[tid]) incomingThreads[tid] = this.state.threads[tid];
            else if (packet) incomingThreads[tid] = {id:tid, title:packet.title, isGroup:packet.isGroup, participants:packet.participants, unread:0, messages:[]};
          }
        }
        this.state.threads = incomingThreads;
        for (const k of ['diary','photos','notes','bios','timers','socialPosts']) {
          if (Object.prototype.hasOwnProperty.call(data,k)) this.state[k] = data[k];
        }
        this.state.feedTrends = data.feedTrends || this.state.feedTrends;
        this.state.feedNotifications = data.feedNotifications || this.state.feedNotifications;
        this.state.rumors = data.rumors || this.state.rumors;
        this.state.promises = data.promises || this.state.promises;
        this.state.bank = data.bank || this.state.bank;

        if (this.ui.bankIntent && (this.state.bank.transactions || []).some(tx => tx.transferKey === this.ui.bankIntent.transferId)) {
          this.setBankIntent(null);
          if (this.ui.phoneOpen && this.currentPhoneRoute().screen === 'bank') this.renderPhone();
        }
        this.applySettingsToDOM();
        this.renderHud();

        const activeTag = (document.activeElement && document.activeElement.tagName) || '';
        const isTyping = (activeTag === 'INPUT' || activeTag === 'TEXTAREA');

        // Process pending game events (e.g., native phone click, Sim pie menu, autonomous SMS/bubbles, calls)
        if (data.events && data.events.length) {
          for (const ev of data.events) {
            if (ev.type === 'toggle_phone') {
              this.togglePhone();
            } else if (ev.type === 'open_sim_menu' && ev.payload && ev.payload.sim) {
              this.openSimMenu(ev.payload.sim, ev.ts);
            } else if (ev.type === 'close_sim_menu') {
              if (this.ui.simMenuTarget && (!ev.ts || (ev.ts * 1000) >= (this.ui._simMenuOpenedAt - 50))) {
                this.closeSimMenu(false);
              }
            } else if (ev.type === 'incoming_call' && ev.payload && ev.payload.caller) {
              const callerObj = Object.assign({}, ev.payload.caller);
              if (ev.payload.greeting) callerObj._greeting = ev.payload.greeting;
              this.triggerIncomingCall(callerObj);
            } else if (ev.type === 'autonomous_sms' && ev.payload) {
              S.msgRecv();
              this.showIsland('📩 ' + ev.payload.senderName, { duration: 3400 });
              this.showToast('Новое сообщение · ' + ev.payload.senderName, ev.payload.text);
              if (this.ui.phoneOpen && !isTyping) this.renderPhone();
            } else if ((ev.type === 'autonomous_bubble' || ev.type === 'lot_bubble') && ev.payload) {
              const b = ev.payload.bubble || ev.payload;
              if (!b.simId || !b.text) continue;
              if (this.ui.simMenuTarget || this.ui.sayModal) {
                if (this.state.settings.topNotifications) this.showToast(b.simName, b.text);
              } else {
                this.upsertSpeechBubble(b);
                if (this.state.settings.topNotifications) {
                  this.showToast(b.simName, b.text);
                }
              }
            } else if (ev.type === 'toast' && ev.payload) {
              this.showToast(ev.payload.title || 'SimPulse', ev.payload.body || '');
            }
          }
        }

        // Observe pending Sim approach confirmation / cancellation from TS4 main thread
        if (this.ui.pendingApproach && data.approach && data.approach.id === this.ui.pendingApproach.id) {
          const pa = this.ui.pendingApproach;
          const ap = data.approach;
          if (ap.status === 'approaching') {
            pa.distance = ap.distance;
            const dEl = document.getElementById('approach-dist-text');
            if (dEl && typeof ap.distance === 'number') {
              dEl.textContent = `· ${ap.distance.toFixed(1)} м`;
            }
          } else if (ap.status === 'started' && !pa._dispatched) {
            pa._dispatched = true;
            pa.status = 'sending';
            this.renderApproachBanner();
            this.dispatchLotSay(pa.targets, pa.text, pa.topic, pa.tone, pa.id);
          } else if (ap.status === 'failed' && pa.status !== 'failed') {
            pa.status = 'failed';
            pa.failedReason = ap.reasonText || 'Действие «Поговорить» отменено.';
            this.renderApproachBanner();
            B.apiPost('/api/lot/approach/clear', { approachId: pa.id }).catch(() => {});
          }
        }

        // Observe TS4 phone call confirmation / cancellation / end
        if (this.ui.activeCall && data.phoneCall && data.phoneCall.id === this.ui.activeCall.callId) {
          const ac = this.ui.activeCall;
          const pc = data.phoneCall;
          if (pc.status === 'active' && ac.status === 'connecting') {
            this.activatePhoneCallUI();
          } else if (pc.status === 'failed' && ac.status !== 'failed') {
            if (this.ui.activeCallTimer) { clearInterval(this.ui.activeCallTimer); this.ui.activeCallTimer = null; }
            this.endInputPause();
            ac.status = 'failed';
            ac.statusText = pc.reasonText || 'Звонок не начался или был отменён.';
            this.hideIsland();
            this.renderIncomingCall();
            this.showToast('Звонок не начался', ac.statusText);
            B.apiPost('/api/call/clear', { callId: pc.id }).catch(() => {});
          } else if (pc.status === 'ended' && ac.status === 'active') {
            if (this.ui.activeCallTimer) { clearInterval(this.ui.activeCallTimer); this.ui.activeCallTimer = null; }
            this.endInputPause();
            ac.status = 'ended';
            ac.statusText = pc.reasonText || 'Звонок завершён в игре.';
            this.hideIsland();
            this.renderIncomingCall();
            this.showToast('Звонок завершён', ac.statusText);
            B.apiPost('/api/call/clear', { callId: pc.id }).catch(() => {});
          }
        }

        // End on-lot dialogue if target Sim walked far away or left the lot
        this.checkDepartedDialogueTargets();

        // Update bubble coordinates in-place (NEVER destroy/recreate DOM or skip while typing!)
        if (this.ui.bubbles.length) {
          this.updateBubblePositions();
        }
        this.ui.stateVersion = data.stateVersion; this.ui.feedVersion = data.feedVersion;
        this.ui.lastSnapshotAt = Date.now();
      } catch (e) {
        this.ui.stateVersion = this.ui.feedVersion = null;
        this.ui.bridgeMode = e.code === 'scene_unavailable' ? 'waiting' : 'offline';
        this.ui.lastSnapshotAt = 0;
        this.state.backend = Object.assign({}, this.state.backend, {connected: false, aiReady: false});
        this.ui.backendUsage = null;
      } finally {
        this.ui._refreshing = false;
      }
    },

    async updateSetting(patch) {
      Object.assign(this.state.settings, patch);
      this.applySettingsToDOM();
      if (patch && patch.useNativeSimMenu === true && this.ui.simMenuTarget) {
        this.closeSimMenu(false);
      }
      if (this.ui.settingsOpen) this.renderSettingsPanel();
      if (this.ui.phoneOpen) this.renderPhone();
      if (this.ui.bubbles.length) this.renderBubbles();
      try {
        const res = await B.apiPost('/api/settings', patch);
        if (!res || !res.ok) throw new Error((res && res.error) || 'Настройки не сохранены.');
      } catch (e) {
        if (patch.bankTransfersEnabled !== undefined) this.state.settings.bankTransfersEnabled = false;
        this.showToast('Настройки', e.message || 'Не удалось сохранить.');
        await this.refreshState();
        if (this.ui.settingsOpen) this.renderSettingsPanel();
      }
    },

    openProfileModal(sim, opts) {
      const o = opts || {};
      this.closeSimMenu(false);
      const targetSim = sim || this.state.game.activeSim;
      this.ui.profileModal = {
        sim: targetSim,
        tab: o.tab || 'thoughts',
        selectedLinkSimId: null,
        diaryPairSimId: null,
        diaryFilter: 'all',
        diarySortAsc: false,
        selectedDiaryId: null,
        selectedThought: null,
        editingBio: false,
        editingNoteScope: null,
        subView: o.subView || null,
        photoMemory: o.photoMemory || null,
        storyChosen: null,
        storyResultText: '',
        profileData: null,
        profileRelations: null,
        relationsLoading: false,
      };
      this.renderProfileModal();
      if (targetSim && targetSim.id) {
        this.loadProfileData(targetSim.id);
        this.loadProfileRelations(targetSim.id);
      }
    },

    async loadProfileData(simId) {
      const sid = String(simId || '');
      if (!sid || !this.ui.profileModal) return;
      try {
        const res = await B.apiGet('/api/sim/profile?simId=' + encodeURIComponent(sid));
        if (this.ui.profileModal && String((this.ui.profileModal.sim || {}).id || '') === sid && res && res.ok && res.profile) {
          this.ui.profileModal.profileData = res.profile;
          this.renderProfileModal();
        }
      } catch (e) {}
    },

    async loadProfileRelations(simId) {
      const sid = String(simId || '');
      if (!sid || !this.ui.profileModal) return;
      this.ui.profileModal.relationsLoading = true;
      if (this.ui.profileModal.tab === 'links') this.renderProfileModal();
      try {
        const res = await B.apiGet('/api/sim/relations?simId=' + encodeURIComponent(sid));
        if (this.ui.profileModal && String((this.ui.profileModal.sim || {}).id || '') === sid) {
          this.ui.profileModal.relationsLoading = false;
          if (res && res.ok) {
            this.ui.profileModal.profileRelations = { simId: sid, subject: res.subject, links: res.links || [] };
          } else {
            this.ui.profileModal.profileRelations = { simId: sid, links: [] };
          }
          if (this.ui.profileModal.tab === 'links') this.renderProfileModal();
        }
      } catch (e) {
        if (this.ui.profileModal) {
          this.ui.profileModal.relationsLoading = false;
          if (this.ui.profileModal.tab === 'links') this.renderProfileModal();
        }
      }
    },

    async openSayModal(targets, step) {
      this.closeSimMenu(false);
      const list = targets || [];
      const primary = list[0] || null;
      const savedDraft = primary ? this.ui.sayDrafts[primary.id] : null;
      this.ui.sayModal = {
        targets: list,
        step: step || 'editor',
        text: (savedDraft && savedDraft.text) ? savedDraft.text : '',
        tone: (savedDraft && savedDraft.tone) ? savedDraft.tone : 'friendly',
        topic: (savedDraft && savedDraft.topic) ? savedDraft.topic : '',
        restoredDraft: !!(savedDraft && savedDraft.text),
      };
      this.renderSayModal();
      this.beginInputPause('say');
    },

    async closeSayModal(restoreSpeed) {
      if (this.ui.sayModal) {
        const ta = document.getElementById('say-textarea');
        const curText = (ta ? ta.value : (this.ui.sayModal.text || '')).trim();
        const primary = (this.ui.sayModal.targets || [])[0];
        if (primary && curText) {
          this.ui.sayDrafts[primary.id] = {
            text: curText,
            tone: this.ui.sayModal.tone || 'friendly',
            topic: this.ui.sayModal.topic || '',
          };
        }
      }
      this.ui.sayModal = null;
      this.renderSayModal();
      B.setInputFocus(false);
      if (restoreSpeed !== false) {
        this.endInputPause();
      }
      B.refocusGame();
    },

    async submitSayModal() {
      const say = this.ui.sayModal;
      if (!say) return;
      const ta = document.getElementById('say-textarea');
      const text = (ta ? ta.value : say.text || '').trim();
      if (!text) return;
      const targets = say.targets || [];
      const primary = targets[0] || { id: '', name: 'Персонаж' };
      const primaryId = primary.id || '';
      const primaryName = primary.name || primary.firstName || 'Персонаж';
      const topic = say.topic || '';
      const tone = say.tone || 'friendly';

      // Always preserve draft until conversation is confirmed AND AI reply succeeds
      if (primaryId) {
        this.ui.sayDrafts[primaryId] = { text, tone, topic };
      }

      // Close modal and unpause game so the Sim actually walks over
      await this.closeSayModal(true);

      try {
        const apRes = await B.apiPost('/api/lot/approach', { targets, text, topic, tone });
        if (apRes && apRes.status === 'started') {
          await this.dispatchLotSay(targets, text, topic, tone, null);
        } else if (apRes && apRes.status === 'approaching') {
          this.ui.pendingApproach = {
            id: apRes.approachId,
            targets,
            primarySimId: primaryId,
            primaryName,
            text,
            topic,
            tone,
            distance: apRes.distance,
            status: 'approaching',
            failedReason: null,
            _dispatched: false,
          };
          this.renderApproachBanner();
        } else {
          this.ui.pendingApproach = {
            id: 'fail_' + Date.now(),
            targets,
            primarySimId: primaryId,
            primaryName,
            text,
            topic,
            tone,
            distance: null,
            status: 'failed',
            failedReason: (apRes && apRes.reasonText) || 'Не удалось начать разговор.',
            _dispatched: false,
          };
          this.renderApproachBanner();
        }
      } catch (e) {
        this.ui.pendingApproach = {
          id: 'fail_' + Date.now(),
          targets,
          primarySimId: primaryId,
          primaryName,
          text,
          topic,
          tone,
          distance: null,
          status: 'failed',
          failedReason: 'Нет связи с игрой — реплика сохранена в черновике.',
          _dispatched: false,
        };
        this.renderApproachBanner();
      }
    },

    async dispatchLotSay(targets, text, topic, tone, approachId) {
      const primary = (targets && targets[0]) || { id: '', name: 'Персонаж' };
      const primaryId = primary.id || '';
      const primaryName = primary.name || primary.firstName || 'Персонаж';

      // Prepare the player's line; only show it once the bridge confirms the speech. in a dedicated bubble above activeSim!
      const activeSim = (this.state.game && this.state.game.activeSim) || { id: 'active', name: 'Вы' };
      const toneEmotion = { friendly: 'happy', flirty: 'flirty', funny: 'playful', serious: 'focused', conflict: 'angry' }[tone] || 'happy';
      const selfBubble = {
        id: 'b-self-' + Date.now() + '-' + Math.floor(Math.random() * 1000),
        simId: String(activeSim.id || 'active'),
        simName: activeSim.name || 'Вы',
        isSelf: true,
        emotion: toneEmotion,
        text: text,
        createdAt: Date.now(),
      };
      S.msgSend();

      try {
        const turnId = this.turnId('lot', [targets.map(t => t.id), text, topic, tone]);
        const res = await B.apiPost('/api/lot/say', { targets, text, topic, tone, turnId });
        if (res && (res.pending || res.status === 'pending')) throw new Error('Ответ ещё не подтверждён');
        if (res && (res.ok || terminalAi(res))) this.finishTurn(turnId);
        if (approachId) {
          B.apiPost('/api/lot/approach/clear', { approachId }).catch(() => {});
        }
        if (res && res.ended) {
          this.clearAllBubbles();
          this.ui.pendingApproach = {
            id: 'fail_' + Date.now(),
            targets,
            primarySimId: primaryId,
            primaryName,
            text,
            topic,
            tone,
            status: 'failed',
            failedReason: res.error || 'Персонаж ушёл с участка.',
          };
          this.renderApproachBanner();
        } else if (res && res.ok === false && res.error) {
          this.ui.pendingApproach = {
            id: 'fail_' + Date.now(),
            targets,
            primarySimId: primaryId,
            primaryName,
            text,
            topic,
            tone,
            status: 'failed',
            failedReason: res.error,
          };
          this.renderApproachBanner();
        } else if (res && res.bubbles) {
          if (primaryId) { delete this.ui.sayDrafts[primaryId]; this.persistDrafts(); }
          this.ui.pendingApproach = null;
          this.renderApproachBanner();
          this.upsertSpeechBubble(selfBubble);
          for (const b of res.bubbles) {
            this.upsertSpeechBubble(b);
          }
          S.msgRecv();
          const b0 = res.bubbles[0];
          if (b0 && this.state.settings.voiceEnabled) {
            this.speakText(b0.text, this.state.settings.selectedVoice);
          }
          if (b0 && b0.promise) {
            this.showToast('📅 Новое обещание', b0.promise);
          } else if (b0 && b0.newFact) {
            this.showToast('🧠 Запомнил факт', b0.newFact);
          } else if (this.state.settings.topNotifications && b0) {
            this.showToast(b0.simName, b0.text);
          }
        }
        await this.refreshState();
      } catch (e) {
        this.ui.pendingApproach = {
          id: 'fail_' + Date.now(),
          targets,
          primarySimId: primaryId,
          primaryName,
          text,
          topic,
          tone,
          status: 'failed',
          failedReason: 'Ошибка отправки реплики — черновик сохранён.',
        };
        this.renderApproachBanner();
      }
    },

    updateChatMessagesInPlace(threadId) {
      const route = this.currentPhoneRoute();
      if (!this.ui.phoneOpen || route.screen !== 'thread' || route.threadId !== threadId) return false;
      const box = document.getElementById('chat-scroll-box');
      if (!box) return false;
      const wasAtBottom = (box.scrollHeight - box.scrollTop - box.clientHeight < 48);
      const prevTop = box.scrollTop;
      box.innerHTML = PhoneApps.renderChatMessagesHtml(this, threadId);
      if (wasAtBottom) box.scrollTop = box.scrollHeight;
      else box.scrollTop = prevTop;
      B.syncHitRects();
      return true;
    },

    watchStream(threadId, turnId) {
      const current = {turnId, text:''}, scope = this.ui.scope, scene = this.ui.sceneId;
      this.ui.streamDrafts[threadId] = current;
      let stopped = false, busy = false;
      const isCurrent = () => !stopped && this.ui.streamDrafts[threadId] === current && this.ui.scope === scope && this.ui.sceneId === scene;
      const timer = setInterval(async () => {
        if (busy || !isCurrent()) return;
        busy = true;
        try {
          const result = await B.apiGet('/api/chat/stream?turnId=' + encodeURIComponent(turnId) + '&expectedSaveSlot=' + encodeURIComponent(scope));
          // Only validated plain text from the bridge; raw SSE fragments are never inspected.
          if (isCurrent() && result && result.ok && result.status === 'streaming' && typeof result.text === 'string') {
            current.text = result.text.slice(0, 1000);
            this.updateChatMessagesInPlace(threadId);
          }
        } catch (_) { /* Missing preview doesn't invalidate the final answer. */ }
        finally { busy = false; }
      }, 450);
      return () => {
        stopped = true; clearInterval(timer);
        if (this.ui.streamDrafts[threadId] === current) delete this.ui.streamDrafts[threadId];
      };
    },
    async sendChat(threadId, opts) {
      const o = opts || {};
      let th = this.state.threads[threadId];
      if (!th && threadId && threadId.startsWith('dm_')) {
        const sid = threadId.slice(3);
        const sim = (this.state.game.contacts || []).find(c => String(c.id) === String(sid));
        if (sim) {
          th = { id: threadId, title: sim.name, isGroup: false, participants: [sim], unread: 0, messages: [] };
          this.state.threads[threadId] = th;
        }
      }
      if (!th) return;
      const inp = document.getElementById('chat-input');
      const isRetryMsg = !!o.retryMsgId;
      const pendingList = this.ui.chatPending[threadId] || (this.ui.chatPending[threadId] = []);

      let pendingItem = null;
      let finalMsgText = '';
      let inviteCard = o.inviteCard || null;
      let attachment = o.attachment || null;

      if (isRetryMsg) {
        pendingItem = pendingList.find(m => m.id === o.retryMsgId);
        if (!pendingItem || pendingItem.status === 'pending') return;
        // Only a known terminal provider failure permits a new request ID on a user-initiated retry.
        if (pendingItem.terminal) { pendingItem.requestId = uid(); pendingItem.terminal = false; }
        if (this.ui.chatDrafts[threadId] === pendingItem.text) {
          this.ui.chatDrafts[threadId] = ''; if (inp && inp.value === pendingItem.text) inp.value = '';
        }
        finalMsgText = pendingItem.text;
        inviteCard = pendingItem.inviteCard || null;
        attachment = pendingItem.attachment || null;
        pendingItem.status = 'pending';
        pendingItem.errorText = '';
      } else {
        const text = (o.text !== undefined ? o.text : (inp ? inp.value : this.ui.chatDrafts[threadId] || '')).trim();
        if (!text && !inviteCard && !attachment) return;
        const matching = pendingList.find(m => m.status === 'failed' && m.text === text && !inviteCard && !attachment && !m.inviteCard && !m.attachment);
        if (matching) return this.sendChat(threadId, {retryMsgId: matching.id});
        finalMsgText = text || (inviteCard ? 'Приглашаю тебя на участок!' : 'Отправлено фото');
        // Clear input immediately so user can start writing the NEXT draft while AI responds!
        this.ui.chatDrafts[threadId] = ''; this.persistDrafts();
        if (inp) { inp.value = ''; inp.style.height = 'auto'; }
        pendingItem = {
          id: 'tmp-' + uid(),
          senderId: 'active',
          senderName: (this.state.game.activeSim && this.state.game.activeSim.name) || 'Вы',
          text: finalMsgText,
          timeLabel: (this.state.game.clock && this.state.game.clock.timeStr) || '',
          ts: Math.floor(Date.now() / 1000),
          status: 'pending',
          errorText: '',
          inviteCard,
          attachment,
        };
        pendingList.push(pendingItem);
      }

      // Immediately resume game speed on send (even while AI is still generating reply!)
      this.endInputPause();
      this.ui.chatErrors[threadId] = '';
      this.ui.chatTyping[threadId] = true;

      S.msgSend();
      this.showIsland('✦ Ожидание ответа…', { eq: true, sticky: true });
      if (!this.updateChatMessagesInPlace(threadId)) {
        this.renderPhone();
      }

      if (!pendingItem.packet) pendingItem.packet = JSON.parse(JSON.stringify({
        threadId, participants: th.participants, title: th.title, isGroup: th.isGroup,
        text: finalMsgText, inviteCard, attachment, stream: !th.isGroup && this.ui.streamEnabled === true,
      }));
      this.persistDrafts();
      const rememberFailed = (reason, terminal) => {
        pendingItem.status = 'failed'; pendingItem.errorText = reason; pendingItem.terminal = terminal;
        if (!this.ui.chatDrafts[threadId] && !inviteCard && !attachment) {
          this.ui.chatDrafts[threadId] = finalMsgText;
          const current = document.getElementById('chat-input');
          if (current && current.getAttribute('data-thread') === threadId && !current.value) current.value = finalMsgText;
        }
        this.persistDrafts();
      };
      const id = pendingItem.requestId || pendingItem.id;
      const stopStream = pendingItem.packet.stream && !th.isGroup ? this.watchStream(threadId, id) : () => {};
      try {
        const res = await B.apiPost('/api/chat/send', Object.assign({}, pendingItem.packet, {turnId:id}));
        stopStream();
        const stillPending = (this.ui.chatPending[threadId] || []).filter(m => m.id !== pendingItem.id && m.status === 'pending').length;
        this.ui.chatTyping[threadId] = stillPending > 0;
        if (stillPending === 0) this.hideIsland();

        if (!res || !res.ok || !res.thread || res.pending || !Array.isArray(res.replies) || !res.replies.some(r => r && typeof r.text === 'string' && r.text.trim())) {
          rememberFailed((res && res.error) || 'Ответ не подтверждён. Можно проверить тот же запрос.', terminalAi(res));
          if (!this.updateChatMessagesInPlace(threadId)) {
            this.renderPhone();
          }
          return;
        }
        S.msgRecv();
        this.ui.chatPending[threadId] = (this.ui.chatPending[threadId] || []).filter(m => m.id !== pendingItem.id);
        this.persistDrafts();
        this.state.threads[threadId] = res.thread;
        if (res.replies && res.replies[0] && res.replies[0].newFact) {
          this.showToast('🧠 Запомнил факт', res.replies[0].newFact);
        }
        // Update ONLY #chat-scroll-box in-place so the user's next draft & cursor in #chat-input are never interrupted!
        if (!this.updateChatMessagesInPlace(threadId)) {
          this.renderPhone();
        }
        this.refreshState();
      } catch (e) {
        stopStream();
        rememberFailed(e.message || 'Нет связи с игрой. Ответ не подтверждён.', false);
        const stillPending = (this.ui.chatPending[threadId] || []).filter(m => m.status === 'pending').length;
        this.ui.chatTyping[threadId] = stillPending > 0;
        if (stillPending === 0) this.hideIsland();
        if (!this.updateChatMessagesInPlace(threadId)) {
          this.renderPhone();
        }
      }
    },

    triggerIncomingCall(caller) {
      const c = caller || (this.state.game.contacts && this.state.game.contacts[0]);
      if (!c) { this.showToast('Звонок', 'В телефонной книге пока нет контактов.'); return; }
      if (!this.ui.phoneOpen) {
        this.ui.phoneOpen = true;
        document.getElementById('phone-anchor').classList.remove('closed');
        const pbtn = document.getElementById('hud-phone-btn');
        if (pbtn) pbtn.classList.add('active');
        this.ui.phoneStack = [{ screen: 'home' }];
      }
      this.ui.incomingCall = c;
      S.startRingtone();
      this.showIsland('📞 ' + c.name, { eq: true, sticky: true });
      this.renderPhone();
    },

    activatePhoneCallUI() {
      const ac = this.ui.activeCall;
      if (!ac || ac.status === 'active') return;
      ac.status = 'active';
      ac.sec = 0;
      ac.timerStr = '00:00';
      const caller = ac.caller;
      const greeting = String(ac.greeting || '').trim();
      if (greeting && (!ac.lines || !ac.lines.length)) {
        ac.lines = [{ who: caller ? caller.name : 'Сим', text: greeting }];
      }
      if (this.ui.activeCallTimer) clearInterval(this.ui.activeCallTimer);
      this.ui.activeCallTimer = setInterval(() => {
        if (!this.ui.activeCall || this.ui.activeCall.status !== 'active') return;
        this.ui.activeCall.sec += 1;
        const m = Math.floor(this.ui.activeCall.sec / 60);
        const s = this.ui.activeCall.sec % 60;
        this.ui.activeCall.timerStr = `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
        const tEl = document.getElementById('call-timer-text');
        if (tEl) tEl.textContent = this.ui.activeCall.timerStr;
      }, 1000);
      this.showIsland('📞 ' + (caller ? caller.name : 'Звонок'), { eq: true, sticky: true });
      if (this.state.settings.voiceEnabled && ac.lines[0]) {
        this.speakText(ac.lines[0].text, this.state.settings.selectedVoice);
      }
      this.renderIncomingCall();
    },

    handleEscape() {
      if (this.ui.cameraViewfinder) { this.closeCameraViewfinder(true); return; }
      if (this.ui.sayModal) { this.closeSayModal(true); return; }
      if (this.ui.profileModal) { this.ui.profileModal = null; this.renderProfileModal(); B.refocusGame(); return; }
      if (this.ui.simMenuTarget) { this.closeSimMenu(true); return; }
      if (this.ui.incomingCall) {
        S.stopRingtone();
        this.hideIsland();
        this.ui.incomingCall = null;
        this.renderIncomingCall();
        B.apiPost('/api/call/decline', {}).catch(() => {});
        return;
      }
      if (this.ui.phoneSheet) { this.ui.phoneSheet = null; this.renderPhoneSheet(); return; }
      if (this.ui.settingsOpen) { this.ui.settingsOpen = false; this.renderSettingsPanel(); B.refocusGame(); return; }
      if (this.ui.phoneOpen) { this.phoneBack(); }
    },
  };

  // ==================== GLOBAL CLICK & INPUT HANDLERS ====================
  document.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-act]');
    if (!btn) {
      if (e.target.id === 'phone-sheet-backdrop') {
        app.ui.phoneSheet = null;
        app.renderPhoneSheet();
      } else if (e.target.id === 'say-modal-backdrop') {
        app.closeSayModal(true);
      } else if (e.target.id === 'profile-modal-backdrop') {
        app.ui.profileModal = null;
        app.renderProfileModal();
        B.refocusGame();
      } else if (app.ui.simMenuTarget && !e.target.closest('.sim-radial-stage, .sim-menu-ring')) {
        if (Date.now() - app.ui._simMenuOpenedAt > 120) {
          app.closeSimMenu(false);
        }
      }
      return;
    }

    const act = btn.getAttribute('data-act');
    e.stopPropagation();

    try {
    switch (act) {
      case 'unlock-phone':
        app.ui.phoneStack = [{ screen: 'home' }];
        app.renderPhone();
        break;
      case 'phone-close':
        app.togglePhone(false);
        break;
      case 'phone-back':
        app.phoneBack();
        break;
      case 'open-app':
        app.openApp(btn.getAttribute('data-app'));
        break;
      case 'open-thread': {
        const tid = btn.getAttribute('data-thread');
        if (app.state.threads[tid]) app.state.threads[tid].unread = 0;
        app.ui.phoneStack.push({ screen: 'thread', threadId: tid });
        app.renderHud();
        app.renderPhone();
        break;
      }
      case 'start-dm': {
        const sid = btn.getAttribute('data-sim');
        const sim = (app.state.game.contacts || []).find(c => c.id === sid);
        if (!sim) break;
        const tid = 'dm_' + sim.id;
        if (!app.state.threads[tid]) {
          app.state.threads[tid] = { id: tid, title: sim.name, isGroup: false, participants: [sim], unread: 0, messages: [] };
        }
        app.ui.phoneStack.push({ screen: 'thread', threadId: tid });
        app.renderPhone();
        break;
      }
      case 'open-new-group':
        app.ui.groupCreateMode = true;
        app.ui.groupSelected = [];
        app.ui.groupTitle = '';
        if (app.currentPhoneRoute().screen !== 'contacts') {
          app.ui.phoneStack.push({ screen: 'contacts' });
        }
        app.renderPhone();
        break;
      case 'cancel-new-group':
        app.ui.groupCreateMode = false;
        app.renderPhone();
        break;
      case 'toggle-group-member': {
        const sid = btn.getAttribute('data-sim');
        const idx = app.ui.groupSelected.indexOf(sid);
        if (idx >= 0) app.ui.groupSelected.splice(idx, 1);
        else app.ui.groupSelected.push(sid);
        app.renderPhone();
        break;
      }
      case 'confirm-new-group': {
        const picked = (app.state.game.contacts || []).filter(c => app.ui.groupSelected.includes(c.id));
        if (picked.length < 2) break;
        const titleEl = document.getElementById('group-title-input');
        const title = titleEl ? titleEl.value : app.ui.groupTitle;
        const res = await B.apiPost('/api/chat/create_group', { title, participants: picked });
        if (res && res.thread) {
          app.state.threads[res.thread.id] = res.thread;
          app.ui.groupCreateMode = false;
          app.ui.phoneStack.push({ screen: 'thread', threadId: res.thread.id });
          app.renderPhone();
        }
        break;
      }
      case 'chat-send':
        app.sendChat(btn.getAttribute('data-thread'));
        break;
      case 'chat-retry':
        app.sendChat(btn.getAttribute('data-thread'));
        break;
      case 'chat-retry-msg':
        app.sendChat(btn.getAttribute('data-thread'), { retryMsgId: btn.getAttribute('data-msg-id') });
        break;
      case 'chat-sim-error':
        app.sendChat(btn.getAttribute('data-thread'), { simulateError: true });
        break;
      case 'chat-quick': {
        const route = app.currentPhoneRoute();
        if (route.threadId) app.sendChat(route.threadId, { text: btn.getAttribute('data-text') });
        break;
      }
      case 'chat-invite':
        app.sendChat(btn.getAttribute('data-thread'), {
          text: 'Приглашаю тебя на участок прямо сейчас!',
          inviteCard: { lot: app.state.game.lot.name || 'Текущий участок', immediate: true },
        });
        break;
      case 'open-sheet':
        app.ui.phoneSheet = btn.getAttribute('data-sheet');
        app.renderPhoneSheet();
        break;
      case 'close-sheet':
        app.ui.phoneSheet = null;
        app.renderPhoneSheet();
        break;
      case 'insert-emoji': {
        const route = app.currentPhoneRoute();
        if (route.threadId) {
          const inp = document.getElementById('chat-input');
          const cur = (inp ? inp.value : app.ui.chatDrafts[route.threadId] || '') + btn.getAttribute('data-val');
          app.ui.chatDrafts[route.threadId] = cur; app.persistDrafts();
          if (inp) inp.value = cur;
        }
        app.ui.phoneSheet = null;
        app.renderPhoneSheet();
        break;
      }
      case 'attach-photo': {
        const pid = btn.getAttribute('data-id');
        const photo = (app.state.photos || []).find(p => p.id === pid);
        const route = app.currentPhoneRoute();
        app.ui.phoneSheet = null;
        if (photo && route.threadId) {
          app.sendChat(route.threadId, { text: 'Смотри, какой кадр!', attachment: { id: photo.id, title: photo.title } });
        }
        break;
      }
      // Camera & Photos
      case 'cam-toggle-grid':
        app.ui.cameraGrid = !app.ui.cameraGrid;
        app.renderPhone();
        break;
      case 'cam-cycle-timer': {
        const seq = [0, 3, 5];
        const nextIdx = (seq.indexOf(app.ui.cameraTimer || 0) + 1) % seq.length;
        app.ui.cameraTimer = seq[nextIdx];
        if (app.ui.cameraViewfinder) app.renderCameraViewfinder();
        else app.renderPhone();
        break;
      }
      case 'cam-zoom':
        app.ui.cameraZoom = btn.getAttribute('data-val');
        if (app.ui.cameraViewfinder) app.renderCameraViewfinder();
        else app.renderPhone();
        break;
      case 'cam-mode':
        app.ui.cameraMode = btn.getAttribute('data-val');
        if (app.ui.cameraViewfinder) app.renderCameraViewfinder();
        else app.renderPhone();
        break;
      case 'cam-focus-sim': {
        const sid = btn.getAttribute('data-sim') || 'active';
        try {
          const res = await B.apiPost('/api/camera/focus', { simId: sid });
          if (res && res.ok) {
            app.showToast('Камера', res.name ? ('Камера наведена: ' + res.name) : 'Камера наведена на сима');
          }
        } catch (e) {}
        B.refocusGame();
        break;
      }
      case 'cam-toggle-tab':
        B.toggleFreeCamera();
        break;
      case 'cam-exit':
        app.closeCameraViewfinder(true);
        break;
      case 'cam-open-gallery':
        app.closeCameraViewfinder(true, 'photos');
        break;
      case 'cam-shutter': {
        if (app.ui.cameraCapturing) break;
        const captureScope = app.ui.scope, captureActor = String((app.state.game.activeSim || {}).id || ''), captureScene = app.ui.sceneId;
        app.ui.cameraCapturing = true;
        const timerSec = app.ui.cameraTimer || 0;
        if (timerSec > 0) {
          for (let sec = timerSec; sec > 0; sec--) {
            if (!app.ui.cameraViewfinder) { app.ui.cameraCapturing = false; break; }
            app.ui.cameraCountdown = sec;
            app.renderCameraViewfinder();
            await new Promise(r => setTimeout(r, 1000));
          }
          app.ui.cameraCountdown = 0;
        }
        if (!app.ui.cameraViewfinder) { app.ui.cameraCapturing = false; break; }
        try {
          const frame = WorldUI.computeViewfinderFrame(app);
          const cropRect = { rx: frame.rx, ry: frame.ry, rw: frame.rw, rh: frame.rh };
          // Determine which Sims are currently inside the framed shot
          const participants = [];
          const activeSim = app.state.game.activeSim;
          if (activeSim && activeSim.name) participants.push(activeSim.name);
          for (const c of (app.state.game.contacts || [])) {
            if (c.onLot && c.onScreen && typeof c.screenX === 'number' && typeof c.screenY === 'number') {
              if (c.screenX >= frame.rx && c.screenX <= (frame.rx + frame.rw) && c.screenY >= frame.ry && c.screenY <= (frame.ry + frame.rh)) {
                if (participants.indexOf(c.name) === -1) participants.push(c.name);
              }
            }
          }
          S.shutter();
          app.ui.cameraFlash = true;
          app.renderCameraViewfinder();
          const fname = 'cap_' + uid() + '.jpg';
          const captured = await B.requestCapture(fname, cropRect);
          if (!captured) throw new Error('Игра не вернула кадр. Фото не сохранено.');
          const res = await B.apiPost('/api/photos/capture', {
            expectedSaveSlot: captureScope, expectedActorId: captureActor, expectedSceneId: captureScene,
            mode: app.ui.cameraMode,
            imageFile: captured,
            participants,
          });
          if (res && res.ok && res.photo) {
            app.state.photos.unshift(res.photo);
            app.showIsland('📸 Кадр сохранён в галерею', { duration: 2200 });
            app.showToast('Камера SimPulse', 'Кадр сохранён в галерею: ' + res.photo.title);
          } else throw new Error((res && res.error) || 'Снимок не сохранён.');
        } catch (err) { app.showToast('Камера SimPulse', err.message || 'Снимок не сохранён.');
        } finally {
          app.ui.cameraCapturing = false;
          setTimeout(() => {
            app.ui.cameraFlash = false;
            if (app.ui.cameraViewfinder) app.renderCameraViewfinder();
          }, 180);
        }
        break;
      }
      case 'photo-tab':
        app.ui.photoTab = btn.getAttribute('data-val');
        app.renderPhone();
        break;
      case 'open-photo':
        app.ui.selectedPhotoId = btn.getAttribute('data-id');
        app.renderPhone();
        break;
      case 'photo-act': {
        const pid = btn.getAttribute('data-id');
        const op = btn.getAttribute('data-op');
        const photo = (app.state.photos || []).find(p => p.id === pid);
        if (op === 'favorite' || op === 'memory' || op === 'delete') {
          await B.apiPost('/api/photos/action', { photoId: pid, action: op });
          await app.refreshState();
          if (op === 'delete') app.ui.selectedPhotoId = null;
          if (op === 'memory' && photo) {
            app.openProfileModal(app.state.game.activeSim, { subView: 'photo_memory', photoMemory: photo });
          }
          app.renderPhone();
        } else if (op === 'feed' && photo) {
          const turnId = app.turnId('photo-feed', [pid]);
          const posted = await B.apiPost('/api/social/post', {turnId, text: photo.title + ' — ' + (photo.caption || 'Новый кадр! #SimPulse'), imageUrl: photo.imageUrl || null});
          if (terminalAi(posted)) app.finishTurn(turnId);
          if (!posted || !posted.ok || posted.pending) throw new Error('Публикация ещё не подтверждена.');
          app.finishTurn(turnId);
          await app.refreshState();
          app.showToast('Городская лента', 'Снимок опубликован в ленту!');
        } else {
          app.showToast('Фото', 'Действие недоступно.');
        }
        break;
      }
      // Feed / Bank / Rooms / Timers
      case 'feed-tab': app.ui.feedTab = btn.getAttribute('data-val'); app.renderPhone(); break;
      case 'feed-sub': app.ui.feedSub = btn.getAttribute('data-val'); app.renderPhone(); break;
      case 'feed-save-draft': {
        const ta = document.getElementById('feed-post-text');
        app.ui.feedDraft = ta ? ta.value : '';
        app.showToast('Черновик', 'Текст поста сохранён в черновик.');
        app.ui.feedSub = 'list';
        app.renderPhone();
        break;
      }
      case 'feed-publish': {
        const ta = document.getElementById('feed-post-text');
        const txt = (ta ? ta.value : '').trim();
        if (!txt) break;
        const turnId = app.turnId('feed', [txt]);
        const posted = await B.apiPost('/api/social/post', {text: txt, turnId});
        if (terminalAi(posted)) app.finishTurn(turnId);
        if (!posted || !posted.ok || posted.pending) throw new Error((posted && posted.error) || 'Публикация ещё не подтверждена.');
        app.finishTurn(turnId);
        app.ui.feedDraft = ''; app.persistDrafts();
        app.ui.feedSub = 'list';
        await app.refreshState();
        app.renderPhone();
        break;
      }
      case 'feed-like': {
        await B.apiPost('/api/social/like', { postId: btn.getAttribute('data-id') });
        await app.refreshState();
        app.renderPhone();
        break;
      }
      case 'feed-open-story': {
        app.ui.activeStorySimId = btn.getAttribute('data-sim');
        app.ui.feedSub = 'story';
        app.renderPhone();
        break;
      }
      case 'feed-open-comments': {
        app.ui.feedPostId = btn.getAttribute('data-id');
        app.ui.feedSub = 'comments';
        app.renderPhone();
        break;
      }
      case 'feed-send-comment': {
        const pid = btn.getAttribute('data-id');
        const inp = document.getElementById('feed-comment-input');
        const txt = (inp ? inp.value : '').trim();
        if (!txt) break;
        await B.apiPost('/api/social/comment', { postId: pid, text: txt });
        await app.refreshState();
        app.renderPhone();
        break;
      }
      case 'feed-gen-post': {
        app.showToast('Городская лента', 'Сосед пишет новый пост…');
        await B.apiPost('/api/autonomy/trigger', { kind: 'feed_post' });
        setTimeout(async () => { await app.refreshState(); if (app.ui.phoneOpen) app.renderPhone(); }, 1800);
        break;
      }
      case 'promise-status': {
        const pid = btn.getAttribute('data-id');
        const sid = btn.getAttribute('data-sim');
        const val = btn.getAttribute('data-val');
        const pRes = await B.apiPost('/api/promises/status', { promiseId: pid, simId: sid, status: val });
        await app.refreshState();
        const appliedD = (pRes && typeof pRes.appliedFriendshipDelta === 'number') ? pRes.appliedFriendshipDelta : 0;
        const deltaHint = appliedD ? ` (${appliedD > 0 ? '+' : ''}${appliedD} к дружбе)` : '';
        const msg = val === 'kept' ? `Отмечено выполненным${deltaHint}` : (val === 'cancelled' ? 'План отменён' : `Статус обновлён${deltaHint}`);
        app.showToast('Обещания и планы', msg);
        if (app.ui.profileModal) app.renderProfileModal();
        break;
      }
      case 'autonomy-trigger': {
        const kind = btn.getAttribute('data-kind') || 'auto';
        await B.apiPost('/api/autonomy/trigger', { kind });
        app.showToast('Автономность SimPulse', 'Запущено событие (' + kind + ')…');
        break;
      }
      case 'sim-act-bring-closer': {
        const sid = btn.getAttribute('data-sim');
        const res = await B.apiPost('/api/sim/bring_closer', { simId: sid });
        app.closeSimMenu(true);
        app.showToast('Разговор на участке', (res && res.message) || 'Персонаж приглашён ближе.');
        break;
      }
      case 'sim-act-topic': {
        const topic = btn.getAttribute('data-topic') || '';
        if (app.ui.simMenuTarget) {
          await app.openSayModal([app.ui.simMenuTarget], 'editor');
          if (app.ui.sayModal) {
            app.ui.sayModal.topic = topic;
            app.ui.sayModal.text = 'Давай поговорим про: ' + topic.toLowerCase() + '. ';
            app.renderSayModal();
          }
        }
        break;
      }
      case 'bridge-diagnostics': {
        app.ui.diagnosticText = 'Проверяем мост игры…'; app.renderSettingsPanel();
        try {
          const info = await B.apiGet('/api/health');
          if (!info || !info.ok) throw new Error();
          const last = (info.recentDiagnostics || []).slice(-1)[0] || {};
          app.ui.diagnosticText = 'Мост отвечает. Взаимодействия: ' + (info.interactionInjected ? 'подключены' : 'не подтверждены') + '. ' +
            (last.code || last.status ? 'Последний статус: ' + String(last.code || last.status).slice(0,120) : '');
        } catch (_) { app.ui.diagnosticText = 'Мост не ответил. Обычное меню игры должно оставаться доступным.'; }
        app.renderSettingsPanel(); break;
      }
      case 'backend-save': {
        const urlEl = document.getElementById('bk-url');
        const provEl = document.getElementById('bk-provider');
        const baseEl = document.getElementById('bk-base-url');
        const modEl = document.getElementById('bk-model');
        const keyEl = document.getElementById('bk-api-key');
        const stPres = document.getElementById('bk-style-preset');
        const stProm = document.getElementById('bk-style-prompt');
        const payload = {
          backendUrl: urlEl ? urlEl.value.trim() : 'http://127.0.0.1:41938',
          provider: provEl ? provEl.value : 'openrouter',
          baseUrl: baseEl ? baseEl.value.trim() : '',
          model: modEl ? modEl.value.trim() : '',
          apiKey: '',
          stylePreset: stPres ? stPres.value : 'realism',
          stylePrompt: stProm ? stProm.value.trim() : undefined,
        };
        payload.apiKey = Session.keyForConfig(app.ui.backendConfig, payload, keyEl && keyEl.value.trim(), app.state.settings.backendUrl);
        const res = await B.apiPost('/api/backend/config', payload);
        if (res && res.ok) {
          app.ui.backendConfig = res.config;
          app.ui.backendUsage = res.usage;
          app.ui.backendTestMsg = 'Настройки AI сохранены на сервере.';
        } else {
          app.ui.backendTestMsg = (res && res.error) || 'Не удалось сохранить настройки на сервере.';
        }
        await app.refreshState();
        app.renderSettingsPanel();
        break;
      }
      case 'backend-test': {
        app.ui.backendTestMsg = 'Проверка подключения…';
        app.renderSettingsPanel();
        const res = await B.apiPost('/api/backend/test', {});
        app.ui.backendTestMsg = (res && res.message) || 'Нет ответа от сервера.';
        await app.refreshState();
        app.renderSettingsPanel();
        break;
      }
      case 'sim-act-read-thoughts': {
        const target = app.ui.simMenuTarget;
        if (!target) break;
        app.ui.simMenuPreview = { title: 'Мысли · ' + target.name, desc: 'Считываем мысли персонажа…' };
        app.renderSimMenu();
        const res = await B.apiPost('/api/ai/thoughts', { targetSim: target });
        if (!res || !res.ok || !res.thoughts || !res.thoughts.innerThought) {
          app.ui.simMenuPreview = {title:'Мысли · ' + target.name, desc:(res && res.error) || 'Ответ модели недоступен.'};
          app.renderSimMenu(); break;
        }
        const th = res.thoughts;
        app.ui.simMenuPreview = {
          title: 'Мысли · ' + target.name,
          desc: (th.innerThought || '') + (th.topics && th.topics.length ? '\nТемы: ' + th.topics.join(', ') : ''),
        };
        app.renderSimMenu();
        break;
      }
      case 'stream-toggle':
        app.ui.streamEnabled = !app.ui.streamEnabled;
        app.persistDrafts();
        app.renderPhone();
        break;
      case 'first-connection':
        document.getElementById('hud-settings-btn').click();
        break;
      case 'bank-open-for-sim': {
        const sid = btn.getAttribute('data-sim') || '';
        app.ui.bankRecipientId = sid;
        app.ui.bankTab = 'transfer';
        app.openApp('bank');
        break;
      }
      case 'bank-tab': app.ui.bankTab = btn.getAttribute('data-val'); app.renderPhone(); break;
      case 'bank-filter': app.ui.bankFilter = btn.getAttribute('data-val'); app.renderPhone(); break;
      case 'bank-send':
      case 'bank-retry-same':
      case 'bank-reconcile': {
        if (app.ui.bankTransferBusy || !app.ui.scope || !['live','preview'].includes(app.ui.bridgeMode)) break;
        let intent = app.ui.bankIntent;
        if (act === 'bank-send') {
          if (intent || app.state.settings.bankTransfersEnabled !== true) break;
          const rec = document.getElementById('bank-recipient'), amt = document.getElementById('bank-amount');
          const simId = rec && rec.value, amount = Number(amt && amt.value);
          const target = (app.state.game.contacts || []).find(c => String(c.id) === simId && c.isAcquaintance);
          const funds = Number((app.state.game.activeSim || {}).funds);
          if (!target || !Number.isSafeInteger(amount) || amount <= 0 || !Number.isFinite(funds) || amount > funds) {
            app.showToast('СимБанк', 'Проверь получателя, сумму и доступный бюджет семьи.');
            break;
          }
          intent = {transferId: 'tr_' + uid(), simId, person: target.name, amount, actor: String(app.state.game.activeSim.id), scene: app.ui.sceneId};
          if (!app.setBankIntent(intent)) {
            app.showToast('СимБанк', 'Не удалось сохранить номер операции. Деньги не отправлены.');
            break;
          }
        }
        if (!intent || (intent.review && act !== 'bank-reconcile') || intent.actor !== String((app.state.game.activeSim || {}).id)) break;
        if (act === 'bank-retry-same' && !intent.notFound) break;
        app.ui.bankTransferBusy = true;
        app.renderPhone();
        try {
          if (act === 'bank-reconcile') {
            const result = await B.apiGet('/api/bank/status?transferId=' + encodeURIComponent(intent.transferId) + '&expectedSaveSlot=' + encodeURIComponent(app.ui.scope));
            if (!result || !result.ok || result.transferId !== intent.transferId) throw new Error('Нет подтверждения операции.');
            if (['confirmed', 'rolled_back', 'rejected'].includes(result.status)) {
              app.setBankIntent(null);
              app.showToast('СимБанк', result.status === 'confirmed' ? 'Перевод подтверждён журналом.' : 'Перевод отклонён или средства возвращены.');
              await app.refreshState();
            } else {
              app.setBankIntent(Object.assign({}, intent, {review: result.status === 'held', notFound: result.status === 'not_found'}));
              app.showToast('СимБанк', result.status === 'held' ? 'Нужна ручная сверка бюджетов; повтор заблокирован.' :
                result.status === 'not_found' ? 'Операции в журнале нет. При необходимости повтори с тем же номером.' : 'Перевод ещё обрабатывается.');
            }
            break;
          }
          if (act === 'bank-retry-same' && !app.setBankIntent(Object.assign({}, intent, {notFound: false}))) throw new Error('Нет доступа к хранилищу.');
          const res = await B.apiPost('/api/bank/transfer', {
            transferId: intent.transferId, simId: intent.simId, person: intent.person, amount: intent.amount,
            expectedActorId: intent.actor, expectedSceneId: act === 'bank-send' ? intent.scene : app.ui.sceneId
          });
          const status = Session.ledgerState(res);
          if (status === 'done') {
            app.setBankIntent(null);
            app.ui.bankTab = 'summary';
            app.showToast('СимБанк', 'Перевод подтверждён: §' + intent.amount + ' → ' + intent.person);
          } else if (status === 'rejected') {
            app.setBankIntent(null);
            app.showToast('СимБанк', res.error || 'Перевод отклонён.');
          } else if (status === 'review') {
            app.setBankIntent(Object.assign({}, intent, {review: true}));
            app.showToast('СимБанк', 'Бюджет требует ручной сверки. Новый перевод заблокирован.');
          } else app.showToast('СимБанк', 'Перевод ожидает подтверждения. Не отправляй деньги заново.');
          await app.refreshState();
        } catch (err) {
          app.showToast('СимБанк', 'Ответ не получен. Номер операции сохранён для сверки.');
        } finally {
          app.ui.bankTransferBusy = false;
          app.renderPhone();
        }
        break;
      }
      case 'timer-create': {
        const n = document.getElementById('timer-title-input');
        const m = document.getElementById('timer-min-input');
        await B.apiPost('/api/timers/create', { title: n ? n.value : '', minutes: m ? m.value : 5 });
        await app.refreshState();
        app.renderPhone();
        break;
      }
      case 'stub-toast':
        app.showToast('SimPulse', btn.getAttribute('data-msg'));
        break;
      // Settings & Incoming call
      case 'toggle-setting': {
        const k = btn.getAttribute('data-key');
        app.updateSetting({ [k]: !app.state.settings[k] });
        break;
      }
      case 'set-setting': {
        const k = btn.getAttribute('data-key');
        const v = btn.getAttribute('data-val');
        app.updateSetting({ [k]: v });
        break;
      }
      case 'settings-close':
        app.ui.settingsOpen = false;
        app.renderSettingsPanel();
        B.refocusGame();
        break;
      case 'trigger-incoming-call':
        app.triggerIncomingCall();
        break;
      case 'open-sim-radial': {
        const sid = btn.getAttribute('data-sim');
        const sim = (app.state.game.contacts || []).find(c => c.id === sid);
        if (sim) {
          app.togglePhone(false);
          app.openSimMenu(sim);
        }
        break;
      }
      case 'open-sim-radial-first': {
        const sim = (app.state.game.contacts || []).find(c => c.onLot) || (app.state.game.contacts || [])[0];
        if (sim) {
          app.togglePhone(false);
          app.openSimMenu(sim);
        }
        break;
      }
      case 'sim-native-menu': {
        const sid = btn.getAttribute('data-sim') || (app.ui.simMenuTarget && app.ui.simMenuTarget.id) || null;
        app.closeSimMenu(true);
        const res = await B.apiPost('/api/game/native_sim_menu', { simId: sid });
        if (!res || !res.replayed) {
          app.showToast('Обычное меню игры', 'Кликните по симу в течение 10 сек — откроется штатное меню The Sims 4.');
        }
        break;
      }
      case 'open-profile-world':
        app.openProfileModal(app.state.game.activeSim, { tab: 'world' });
        break;
      case 'open-profile-diary':
        app.openProfileModal(app.state.game.activeSim, { tab: 'diary' });
        break;
      case 'open-profile-story':
        app.openProfileModal(app.state.game.activeSim, { tab: 'thoughts' });
        break;
      case 'reveal-native-phone': {
        app.togglePhone(false);
        await B.apiPost('/api/game/native_phone', {});
        app.showToast('Обычный телефон', 'Нажмите на телефон в HUD в течение 12 сек — откроется штатный телефон игры.');
        break;
      }
      case 'set-setting-num': {
        const k = btn.getAttribute('data-key');
        const v = Number(btn.getAttribute('data-val'));
        app.updateSetting({ [k]: v });
        break;
      }
      case 'voice-preview': {
        const vl = btn.getAttribute('data-val') || 'Алиса';
        app.speakText('Привет! Это проверка голоса SimPulse в The Sims 4.', vl);
        app.showToast('Озвучка', 'Прослушивание: ' + vl);
        break;
      }
      case 'call-decline':
        S.stopRingtone();
        app.hideIsland();
        app.ui.incomingCall = null;
        app.renderIncomingCall();
        try { await B.apiPost('/api/call/decline', {}); } catch (e) {}
        break;
      case 'call-accept': {
        S.stopRingtone();
        const caller = app.ui.incomingCall;
        app.ui.incomingCall = null;
        // Accepting a call suspends/ends face-to-face UI
        app.closeSimMenu(false);
        app.clearAllBubbles();
        if (app.ui.pendingApproach) {
          app.ui.pendingApproach = null;
          app.renderApproachBanner();
        }
        app.ui.activeCall = {
          callId: null,
          caller,
          status: 'connecting',
          statusText: 'Ожидание начала звонка в игре…',
          sec: 0,
          timerStr: '00:00',
          greeting: (caller && caller._greeting) || '',
          lines: [],
        };
        app.showIsland('◌ Соединение…', { sticky: true });
        app.renderIncomingCall();
        try {
          const res = await B.apiPost('/api/call/accept', { caller });
          if (!app.ui.activeCall) break;
          if (res && res.status === 'active') {
            app.ui.activeCall.callId = res.callId || null;
            app.activatePhoneCallUI();
          } else if (res && res.status === 'starting') {
            app.ui.activeCall.callId = res.callId || null;
          } else {
            app.ui.activeCall.status = 'failed';
            app.ui.activeCall.statusText = (res && res.reasonText) || 'Не удалось начать звонок в игре.';
            app.hideIsland();
            app.renderIncomingCall();
            app.showToast('Звонок не начался', app.ui.activeCall.statusText);
          }
        } catch (e) {
          if (app.ui.activeCall) {
            app.ui.activeCall.status = 'failed';
            app.ui.activeCall.statusText = 'Нет связи с игрой — звонок не начался.';
            app.hideIsland();
            app.renderIncomingCall();
          }
        }
        break;
      }
      case 'call-say': {
        if (!app.ui.activeCall || app.ui.activeCall.status !== 'active') break;
        const inp = document.getElementById('call-reply-input');
        const txt = (inp ? inp.value : '').trim();
        if (!txt) break;
        // Immediately resume game speed on send (even while AI prepares reply!)
        app.endInputPause();
        const call = app.ui.activeCall, caller = call.caller;
        if (call.sending) break;
        call.sending = true;
        const turnId = app.turnId('call', [call.callId, caller.id, txt]);
        try {
          const res = await B.apiPost('/api/chat/send', {
            threadId: 'dm_' + caller.id, turnId, participants: [caller], title: caller.name, isGroup:false, text:txt
          });
          if (terminalAi(res)) app.finishTurn(turnId);
          if (!res || !res.ok || !res.replies || !res.replies[0] || !String(res.replies[0].text || '').trim()) {
            throw new Error((res && res.error) || 'Ответ не подтверждён. Текст сохранён.');
          }
          app.finishTurn(turnId);
          if (app.ui.activeCall !== call) break;
          const replyText = res.replies[0].text;
          call.lines.push({who: app.state.game.activeSim.firstName || 'Вы', text:txt}, {who:caller.name, text:replyText});
          if (app.state.settings.voiceEnabled) app.speakText(replyText, app.state.settings.selectedVoice);
          app.renderIncomingCall();
        } finally { call.sending = false; }
        break;
      }
      case 'call-hangup': {
        app.endInputPause();
        if (app.ui.activeCallTimer) { clearInterval(app.ui.activeCallTimer); app.ui.activeCallTimer = null; }
        app.ui.activeCall = null;
        app.hideIsland();
        app.renderIncomingCall();
        try { await B.apiPost('/api/call/end', {}); } catch (e) {}
        break;
      }
      case 'call-close-ended': {
        app.endInputPause();
        if (app.ui.activeCallTimer) { clearInterval(app.ui.activeCallTimer); app.ui.activeCallTimer = null; }
        const cid = app.ui.activeCall && app.ui.activeCall.callId;
        app.ui.activeCall = null;
        app.hideIsland();
        app.renderIncomingCall();
        try { await B.apiPost('/api/call/clear', { callId: cid }); } catch (e) {}
        break;
      }
      case 'clear-history':
      case 'clear-history-cancel':
        app.ui.clearHistoryArmed = act === 'clear-history';
        app.renderSettingsPanel();
        break;
      case 'clear-history-confirm': {
        if (!app.ui.clearHistoryArmed || app.ui.clearHistoryBusy || !app.ui.scope) break;
        app.ui.clearHistoryArmed = false;
        app.ui.clearHistoryBusy = true;
        app.renderSettingsPanel();
        try {
          const result = await B.apiPost('/api/history/clear', {confirmed: true});
          if (!result || !result.ok) throw new Error('История не очищена');
          app.state.threads = {};
          app.ui.chatPending = {}; app.ui.chatTyping = {};
          await app.refreshState();
          app.showToast('История очищена', 'Переписки и дневник этого сохранения удалены.');
          if (app.ui.phoneOpen) app.renderPhone();
        } finally { app.ui.clearHistoryBusy = false; app.renderSettingsPanel(); }
        break;
      }
      case 'demo-open-sim-menu': {
        const first = (app.state.game.contacts || [])[0];
        if (first) {
          app.ui.settingsOpen = false;
          app.renderSettingsPanel();
          app.openSimMenu(first);
        }
        break;
      }
      // Sim Menu & Say Modal
      case 'sim-menu-close':
        app.closeSimMenu(true);
        break;
      case 'sim-menu-preview-back':
        app.ui.simMenuPreview = null;
        app.renderSimMenu();
        break;
      case 'sim-act-preview':
        app.ui.simMenuPreview = { title: btn.getAttribute('data-title'), desc: btn.getAttribute('data-desc') };
        app.renderSimMenu();
        break;
      case 'sim-act-say':
        if (app.ui.simMenuTarget) app.openSayModal([app.ui.simMenuTarget], 'editor');
        break;
      case 'sim-act-group':
        if (app.ui.simMenuTarget) app.openSayModal([app.ui.simMenuTarget], 'pick_group');
        break;
      case 'say-toggle-target': {
        if (!app.ui.sayModal) break;
        const sid = btn.getAttribute('data-sim');
        const sim = (app.state.game.contacts || []).find(c => c.id === sid);
        if (!sim) break;
        const idx = app.ui.sayModal.targets.findIndex(t => t.id === sid);
        if (idx >= 0) app.ui.sayModal.targets.splice(idx, 1);
        else if (app.ui.sayModal.targets.length < 3) app.ui.sayModal.targets.push(sim);
        app.renderSayModal();
        break;
      }
      case 'say-next-editor':
        if (app.ui.sayModal && app.ui.sayModal.targets.length) {
          app.ui.sayModal.step = 'editor';
          app.renderSayModal();
        }
        break;
      case 'say-tone':
        if (app.ui.sayModal) {
          const newTone = btn.getAttribute('data-val');
          app.ui.sayModal.tone = newTone;
          // Update active chip styling IN-PLACE without destroying/recreating #say-textarea!
          const box = document.getElementById('say-modal');
          if (box) {
            for (const ch of box.querySelectorAll('[data-act="say-tone"]')) {
              ch.classList.toggle('btn-primary', ch.getAttribute('data-val') === newTone);
            }
          }
        }
        break;
      case 'say-cancel':
        app.closeSayModal(true);
        break;
      case 'say-send':
        app.submitSayModal();
        break;
      case 'approach-cancel':
        try { await B.apiPost('/api/lot/approach/cancel', {}); } catch (e) {}
        app.ui.pendingApproach = null;
        app.renderApproachBanner();
        app.showToast('Подход отменён', 'Реплика сохранена в черновике — можно повторить.');
        B.refocusGame();
        break;
      case 'approach-retry': {
        const pa = app.ui.pendingApproach;
        app.ui.pendingApproach = null;
        app.renderApproachBanner();
        if (pa && pa.targets && pa.targets.length) {
          await app.openSayModal(pa.targets, 'editor');
        }
        break;
      }
      case 'approach-dismiss':
        app.ui.pendingApproach = null;
        app.renderApproachBanner();
        B.refocusGame();
        break;
      // Speech Bubbles
      case 'bubble-dismiss': {
        const bid = btn.getAttribute('data-id');
        app.removeBubbleById(bid);
        break;
      }
      case 'bubble-followup': {
        const sid = btn.getAttribute('data-sim');
        const ftext = btn.getAttribute('data-text') || '';
        const sim = (app.state.game.contacts || []).find(c => c.id === sid);
        if (sim && ftext) {
          await app.openSayModal([sim], 'editor');
          if (app.ui.sayModal) {
            app.ui.sayModal.text = ftext;
            app.renderSayModal();
          }
        }
        break;
      }
      case 'bubble-continue': {
        const sid = btn.getAttribute('data-sim');
        const sim = (app.state.game.contacts || []).find(c => c.id === sid);
        if (sim) app.openSayModal([sim], 'editor');
        break;
      }
      // Profile / Relationships / Memory Modal
      case 'open-profile-active':
        app.ui.settingsOpen = false;
        app.renderSettingsPanel();
        app.openProfileModal(app.state.game.activeSim);
        break;
      case 'open-profile-sim': {
        const sid = btn.getAttribute('data-sim');
        const sim = (app.state.game.contacts || []).find(c => c.id === sid) || app.state.game.activeSim;
        app.openProfileModal(sim);
        break;
      }
      case 'profile-close':
        app.ui.profileModal = null;
        app.renderProfileModal();
        B.refocusGame();
        break;
      case 'profile-tab':
        if (app.ui.profileModal) {
          const newTab = btn.getAttribute('data-val');
          app.ui.profileModal.tab = newTab;
          app.ui.profileModal.subView = null;
          app.ui.profileModal.selectedDiaryId = null;
          app.ui.profileModal.selectedThought = null;
          app.ui.profileModal.selectedLinkSimId = null;
          app.renderProfileModal();
          if (newTab === 'links' && app.ui.profileModal.sim && app.ui.profileModal.sim.id) {
            app.loadProfileRelations(app.ui.profileModal.sim.id);
          }
        }
        break;
      case 'profile-sub-back':
        if (app.ui.profileModal) { app.ui.profileModal.subView = null; app.renderProfileModal(); }
        break;
      case 'profile-thought-open':
        if (app.ui.profileModal) { app.ui.profileModal.selectedThought = btn.getAttribute('data-id'); app.renderProfileModal(); }
        break;
      case 'profile-thought-close':
        if (app.ui.profileModal) { app.ui.profileModal.selectedThought = null; app.renderProfileModal(); }
        break;
      case 'profile-open-story':
      case 'profile-regen-story':
        if (app.ui.profileModal) {
          app.ui.profileModal.subView = 'story_choice';
          app.ui.profileModal.storyChosen = null;
          app.ui.profileModal.storyResultText = '';
          app.ui.profileModal.storyData = { title: 'Создаём сюжетный момент…', proposal: 'Подбираем сцену на основе характера, отношений и контекста…', choices: [] };
          app.renderProfileModal();
          const stRes = await B.apiPost('/api/ai/story', { targetSim: app.ui.profileModal.sim });
          if (app.ui.profileModal) {
            app.ui.profileModal.storyData = stRes && stRes.ok && stRes.moment ? stRes.moment :
              {title:'Сцена не создана', proposal:(stRes && stRes.error) || 'Ответ модели недоступен.', choices:[]};
            app.renderProfileModal();
          }
        }
        break;
      case 'story-pick':
        if (app.ui.profileModal && app.ui.profileModal.storyData) {
          const idx = parseInt(btn.getAttribute('data-idx') || '0', 10);
          const st = app.ui.profileModal.storyData;
          const ch = Array.isArray(st.choices) ? st.choices[idx] : null;
          const lbl = ch ? (typeof ch === 'string' ? ch : (ch.label || 'Выбор')) : (btn.getAttribute('data-val') || 'Выбор');
          app.ui.profileModal.storyChosen = lbl;
          app.ui.profileModal.storyResultText = 'Применяем выбор в игре…';
          app.renderProfileModal();
          try {
            const cRes = await B.apiPost('/api/story/choose', {
              choice: (typeof ch === 'object' && ch) ? ch : { label: lbl, effectType: 'decline' },
              moment: st,
              simId: st.proposerId || (app.ui.profileModal.sim && app.ui.profileModal.sim.id) || '',
              simName: st.proposerName || (app.ui.profileModal.sim && app.ui.profileModal.sim.name) || '',
            });
            if (app.ui.profileModal) {
              app.ui.profileModal.storyResultText = (cRes && cRes.resultText) || 'Выбор применён.';
              app.renderProfileModal();
            }
            await app.refreshState();
          } catch (e) {
            if (app.ui.profileModal) {
              app.ui.profileModal.storyResultText = 'Выбор сохранён локально.';
              app.renderProfileModal();
            }
          }
        }
        break;
      case 'profile-open-photo-mem': {
        const ph = (app.state.photos || []).find(p => p.inMemory) || (app.state.photos || [])[0];
        if (app.ui.profileModal && ph) {
          app.ui.profileModal.subView = 'photo_memory';
          app.ui.profileModal.photoMemory = ph;
          app.renderProfileModal();
        }
        break;
      }
      case 'profile-link-select':
        if (app.ui.profileModal) {
          const sid = btn.getAttribute('data-sim');
          app.ui.profileModal.selectedLinkSimId = sid;
          app.renderProfileModal();
          try {
            const mRes = await B.apiGet('/api/memory?simId=' + encodeURIComponent(sid));
            if (app.ui.profileModal && mRes && mRes.ok) {
              app.ui.profileModal.pairMemory = mRes.memory;
              app.renderProfileModal();
            }
          } catch (e) {}
        }
        break;
      case 'memory-refresh':
        if (app.ui.profileModal) {
          const sid = btn.getAttribute('data-sim');
          const sim = (app.state.game.contacts || []).find(c => c.id === sid) || { id: sid, name: 'Сим' };
          app.ui.profileModal.memoryLoading = true;
          app.renderProfileModal();
          try {
            const mRes = await B.apiPost('/api/ai/relationship', { targetSim: sim });
            if (app.ui.profileModal && mRes && mRes.ok) {
              app.ui.profileModal.pairMemory = mRes.memory;
            }
          } catch (e) {}
          if (app.ui.profileModal) {
            app.ui.profileModal.memoryLoading = false;
            app.renderProfileModal();
          }
        }
        break;
      case 'memory-fact-add': {
        const sid = btn.getAttribute('data-sim');
        const inp = document.getElementById('memory-fact-input');
        const txt = (inp ? inp.value : '').trim();
        if (!txt) break;
        const mRes = await B.apiPost('/api/memory/fact', { simId: sid, text: txt });
        if (app.ui.profileModal && mRes && mRes.ok && mRes.memory) {
          app.ui.profileModal.pairMemory = mRes.memory;
          app.renderProfileModal();
        }
        break;
      }
      case 'memory-fact-del': {
        const fid = btn.getAttribute('data-id');
        const sid = btn.getAttribute('data-sim');
        const mRes = await B.apiPost('/api/memory/fact/delete', { factId: fid, simId: sid });
        if (app.ui.profileModal && mRes && mRes.ok && mRes.memory) {
          app.ui.profileModal.pairMemory = mRes.memory;
          app.renderProfileModal();
        }
        break;
      }
      case 'profile-link-close':
        if (app.ui.profileModal) {
          app.ui.profileModal.selectedLinkSimId = null;
          app.renderProfileModal();
        }
        break;
      case 'profile-open-pair-diary':
        if (app.ui.profileModal) {
          app.ui.profileModal.diaryPairSimId = btn.getAttribute('data-sim');
          app.ui.profileModal.tab = 'diary';
          app.ui.profileModal.selectedDiaryId = null;
          app.renderProfileModal();
        }
        break;
      case 'profile-back-to-link':
        if (app.ui.profileModal) {
          app.ui.profileModal.selectedLinkSimId = app.ui.profileModal.diaryPairSimId;
          app.ui.profileModal.tab = 'links';
          app.renderProfileModal();
        }
        break;
      case 'diary-filter':
        if (app.ui.profileModal) { app.ui.profileModal.diaryFilter = btn.getAttribute('data-val'); app.renderProfileModal(); }
        break;
      case 'diary-sort':
        if (app.ui.profileModal) { app.ui.profileModal.diarySortAsc = !app.ui.profileModal.diarySortAsc; app.renderProfileModal(); }
        break;
      case 'diary-open-detail':
        if (app.ui.profileModal) { app.ui.profileModal.selectedDiaryId = btn.getAttribute('data-id'); app.renderProfileModal(); }
        break;
      case 'profile-diary-detail-back':
        if (app.ui.profileModal) { app.ui.profileModal.selectedDiaryId = null; app.renderProfileModal(); }
        break;
      case 'bio-edit-start':
        if (app.ui.profileModal) { app.ui.profileModal.editingBio = true; app.renderProfileModal(); }
        break;
      case 'bio-edit-cancel':
        if (app.ui.profileModal) { app.ui.profileModal.editingBio = false; app.renderProfileModal(); }
        break;
      case 'bio-edit-save': {
        const ta = document.getElementById('bio-textarea');
        const sid = btn.getAttribute('data-sim');
        if (ta) {
          await B.apiPost('/api/profile/bio', { simId: sid, bio: ta.value });
          app.state.bios[sid] = ta.value;
          app.ui.profileModal.editingBio = false;
          app.renderProfileModal();
        }
        break;
      }
      case 'note-edit':
        if (app.ui.profileModal) { app.ui.profileModal.editingNoteScope = btn.getAttribute('data-scope'); app.renderProfileModal(); }
        break;
      case 'note-cancel':
        if (app.ui.profileModal) { app.ui.profileModal.editingNoteScope = null; app.renderProfileModal(); }
        break;
      case 'note-save': {
        const ta = document.getElementById('world-note-textarea');
        const sc = btn.getAttribute('data-scope');
        if (ta) {
          await B.apiPost('/api/notes/save', { scope: sc, text: ta.value });
          app.state.notes[sc] = ta.value;
          app.ui.profileModal.editingNoteScope = null;
          app.renderProfileModal();
        }
        break;
      }
    }
    } catch (err) { app.showToast('Не удалось выполнить действие', err.message || 'Нет ответа от моста игры.'); }
  });

  // Live input handlers (auto-growing chat input, counters, search)
  document.addEventListener('input', (e) => {
    const el = e.target;
    if (el.id === 'chat-input') {
      const tid = el.getAttribute('data-thread');
      if (tid) { app.ui.chatDrafts[tid] = el.value; app.persistDrafts(); }
      el.style.height = 'auto';
      el.style.height = Math.min(78, el.scrollHeight) + 'px';
    } else if (el.id === 'feed-post-text') { app.ui.feedDraft = el.value; app.persistDrafts();
    } else if (el.id === 'contact-search-input') {
      app.ui.contactSearch = el.value;
      app.renderPhone();
      const again = document.getElementById('contact-search-input');
      if (again) { again.focus(); again.setSelectionRange(el.value.length, el.value.length); }
    } else if (el.id === 'group-title-input') {
      app.ui.groupTitle = el.value;
    } else if (el.id === 'say-textarea') {
      if (app.ui.sayModal) {
        const m = app.ui.sayModal, target = m.targets && m.targets[0]; m.text = el.value;
        if (target) { app.ui.sayDrafts[target.id] = {text: el.value, tone: m.tone, topic: m.topic}; app.persistDrafts(); }
      }
      const c = document.getElementById('say-counter');
      if (c) c.textContent = el.value.length + ' / 400';
    } else if (el.id === 'world-note-textarea') {
      const c = document.getElementById('note-counter');
      if (c) c.textContent = el.value.length + ' / 600';
    }
  });

  // Provider preset auto-fill in Settings panel
  document.addEventListener('change', (e) => {
    if (e.target && e.target.id === 'bk-provider') {
      const presets = {
        tooken:     { baseUrl: 'https://tooken.club/v1',       model: 'deepseek-v4.1-flash-1017' },
        openrouter: { baseUrl: 'https://openrouter.ai/api/v1', model: 'openai/gpt-4o-mini' },
        openai:     { baseUrl: 'https://api.openai.com/v1',    model: 'gpt-4o-mini' },
        deepseek:   { baseUrl: 'https://api.deepseek.com/v1',  model: 'deepseek-chat' },
        ollama:     { baseUrl: 'http://127.0.0.1:11434/v1',    model: 'llama3.1:8b' },
        lmstudio:   { baseUrl: 'http://127.0.0.1:1234/v1',     model: 'local-model' },
        custom:     { baseUrl: 'http://127.0.0.1:8000/v1',     model: 'gpt-4o-mini' },
      };
      const p = presets[e.target.value];
      if (p) {
        const key = document.getElementById('bk-api-key');
        if (key) { key.value = ''; key.placeholder = 'Для нового провайдера введите отдельный ключ'; }
        const b = document.getElementById('bk-base-url');
        const m = document.getElementById('bk-model');
        if (b) b.value = p.baseUrl;
        if (m) m.value = p.model;
      }
    }
  });

  // Pause-while-typing for all dialogue inputs (say-textarea, chat-input, call-reply-input, etc.)
  const DIALOGUE_INPUT_IDS = new Set([
    'say-textarea', 'chat-input', 'call-reply-input',
    'feed-post-text', 'feed-comment-input'
  ]);
  document.addEventListener('focusin', (e) => {
    const el = e.target;
    if (el && el.id && DIALOGUE_INPUT_IDS.has(el.id)) {
      app.beginInputPause(el.id);
    }
  });
  document.addEventListener('focusout', (e) => {
    const el = e.target;
    if (!el || !el.id || !DIALOGUE_INPUT_IDS.has(el.id)) return;
    // Stay paused while sayModal itself remains open (clicking tone buttons etc.)
    if (el.id === 'say-textarea' && app.ui.sayModal) return;
    setTimeout(() => {
      const ae = document.activeElement;
      if (ae && ae.id && DIALOGUE_INPUT_IDS.has(ae.id)) return;
      if (app.ui.sayModal) return;
      app.endInputPause();
    }, 60);
  });

  // Keyboard shortcuts (Enter / Shift+Enter / Escape)
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      app.handleEscape();
      return;
    }
    if (e.target && e.target.id === 'say-textarea' && e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      app.submitSayModal();
    } else if (e.target && e.target.id === 'chat-input' && e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      app.sendChat(e.target.getAttribute('data-thread'));
    } else if (e.target && e.target.id === 'call-reply-input' && e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      const sendBtn = document.querySelector('[data-act="call-say"]');
      if (sendBtn) sendBtn.click();
    }
  });

  // Static HUD buttons & Home Bar
  const phoneIconEl = document.getElementById('hud-phone-icon');
  if (phoneIconEl) phoneIconEl.innerHTML = I.NAV.hudPhone;
  document.getElementById('hud-settings-icon').innerHTML = I.NAV.hudSettings;

  const phoneBtnEl = document.getElementById('hud-phone-btn');
  if (phoneBtnEl) {
    phoneBtnEl.addEventListener('click', () => {
      app.togglePhone();
    });
  }
  document.getElementById('hud-settings-btn').addEventListener('click', async () => {
    app.ui.clearHistoryArmed = false;
    app.ui.settingsOpen = !app.ui.settingsOpen;
    if (app.ui.settingsOpen && app.ui.simMenuTarget) {
      app.closeSimMenu(false);
    }
    app.renderSettingsPanel();
    if (app.ui.settingsOpen) {
      app.ui.backendUsage = null; app.ui.backendConfig = null; app.ui.diagnosticText = ''; app.ui.backendTestMsg = '';
      app.renderSettingsPanel();
      try {
        const cfgRes = await B.apiGet('/api/backend/config');
        if (cfgRes && cfgRes.ok) {
          app.ui.backendConfig = cfgRes.config;
          app.ui.backendUsage = cfgRes.usage;
          app.renderSettingsPanel();
        }
      } catch (e) {}
    }
  });
  document.getElementById('phone-home-bar').addEventListener('click', () => {
    if (app.ui.phoneOpen) app.phoneGoHome();
  });

  // Host messages (Escape, Viewport resize, Outside radial menu click)
  B.onHostMessage((msg) => {
    if (msg === 'KEY:Escape') app.handleEscape();
    else if (msg.startsWith('VIEWPORT:')) app.updateViewportScale();
    else if (msg === 'WORLD_CLICK_OUTSIDE') {
      if (app.ui.simMenuTarget && (Date.now() - app.ui._simMenuOpenedAt > 140)) {
        app.closeSimMenu(false);
      }
    }
  });

  window.addEventListener('resize', () => app.updateViewportScale());

  // Subtle cursor parallax for phone wallpaper + tactile tap sound
  document.addEventListener('mousemove', (e) => {
    if (!app.ui.phoneOpen || app.state.settings.animations === false) return;
    const shell = document.getElementById('phone-shell');
    const wp = document.getElementById('phone-wallpaper');
    if (!shell || !wp) return;
    const r = shell.getBoundingClientRect();
    if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) {
      const dx = ((e.clientX - r.left) / r.width - 0.5) * -8;
      const dy = ((e.clientY - r.top) / r.height - 0.5) * -8;
      wp.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) scale(1.03)`;
    }
  });
  document.addEventListener('pointerdown', (e) => {
    if (e.target && e.target.closest('button, .list-row, .card-click, .rel-node')) {
      S.tap();
    }
  });

  // Init + responsive polling (600ms state, 120ms lightweight anchors when bubbles visible, periodic hit-rect sync)
  app.applySettingsToDOM();
  app.updateViewportScale();
  app.refreshState();
  setInterval(() => app.refreshState(), 600);
  let heartbeatPending = false;
  setInterval(async () => {
    if (!B.hasHost || heartbeatPending || !app.ui.lastSnapshotAt || Date.now() - app.ui.lastSnapshotAt > 4000) return;
    heartbeatPending = true;
    try { await B.apiPost('/api/overlay/heartbeat', {}); } catch (_) { /* Game retains native input when lease expires. */ }
    finally { heartbeatPending = false; }
  }, 2000);
  setInterval(() => app.refreshAnchors(), 120);
  setInterval(() => {
    B.syncHitRects();
  }, 1500);
  setInterval(() => {
    if (!app.ui.phoneOpen || app.currentPhoneRoute().screen !== 'timers') return;
    const timers = new Map((app.state.timers || []).map(t => [String(t.id), t]));
    for (const label of document.querySelectorAll('[data-timer-countdown]')) {
      const t = timers.get(label.getAttribute('data-timer-countdown')); if (!t) continue;
      const sec = Session.remaining(t);
      label.textContent = t.active ? String(Math.floor(sec/60)).padStart(2,'0') + ':' + String(sec%60).padStart(2,'0') : 'Завершён';
    }
  }, 1000);

  window.__SimPulseApp = app;
})();
