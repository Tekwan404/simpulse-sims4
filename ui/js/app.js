// Main SimPulse UI Controller: state sync, navigation stack, rapid-click animation guard, Escape layers, event routing
(function () {
  const I = window.SimPulseIcons;
  const B = window.SimPulseBridge;
  const S = window.SimPulseSounds || { setEnabled(){}, tap(){}, unlock(){}, msgSend(){}, msgRecv(){}, shutter(){}, startRingtone(){}, stopRingtone(){} };
  const PhoneApps = window.SimPulsePhoneApps;
  const WorldUI = window.SimPulseWorldUI;

  const app = {
    state: {
      game: {
        inGame: false,
        inLiveMode: true,
        clock: { dayShort: 'Вс', dayFull: 'Воскресенье', timeStr: '19:42', isPaused: false },
        lot: { name: 'Виллоу Крик', world: 'Виллоу Крик' },
        activeSim: { id: 'demo_active', name: 'София Морозова', firstName: 'София', mood: 'Вдохновение', funds: 21450, traits: ['Творческая', 'Дружелюбная'], bio: '', accent: '#5b8def' },
        contacts: [],
      },
      settings: { animations: true, bubbleSize: 'medium', phoneTheme: 'midnight', phoneCase: 'titanium', bubbleOpacity: 0.94, topNotifications: true, backendUrl: 'http://127.0.0.1:41938' },
      backend: { connected: false, aiReady: false, provider: '', model: '', url: 'http://127.0.0.1:41938' },
      threads: {},
      diary: [],
      photos: [],
      notes: {},
      bios: {},
      rooms: [],
      timers: [],
      socialPosts: [],
      feedTrends: [],
      feedNotifications: [],
      rumors: [],
      promises: [],
      bank: { balance: 14850, transactions: [], loans: [] },
    },
    ui: {
      phoneOpen: false,
      phoneLockTimer: null,
      phoneStack: [{ screen: 'lock' }],
      phoneSheet: null,
      incomingCall: null,
      activeCall: null,
      activeCallTimer: null,
      activeRoomId: null,
      settingsOpen: false,
      simMenuTarget: null,
      simMenuPreview: null,
      sayModal: null,
      sayDrafts: {},
      pendingApproach: null,
      profileModal: null,
      bubbles: [],
      toast: null,
      toastTimer: null,
      // App sub-state
      chatDrafts: {},
      chatErrors: {},
      chatTyping: {},
      contactSearch: '',
      groupCreateMode: false,
      groupSelected: [],
      groupTitle: '',
      cameraMode: 'photo',
      cameraGrid: true,
      cameraTimer: 0,
      cameraZoom: '1x',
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
        <span class="island-live-text">${text}</span>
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

    animateBubblesTypewriter(bubbles) {
      const animOn = this.state.settings.animations !== false;
      if (!animOn || !bubbles || !bubbles.length) return;
      const speed = Math.max(0.5, Number(this.state.settings.textSpeed || 1.0));
      const msPerChar = Math.max(10, Math.round(24 / speed));
      for (const b of bubbles) {
        const full = String(b.text || '');
        if (full.length <= 2) continue;
        b._typedText = '';
        let pos = 0;
        const step = () => {
          pos += 2;
          b._typedText = full.slice(0, pos);
          const node = document.querySelector(`.bubble-text-content[data-bubble-id="${b.id}"]`);
          if (node) node.textContent = b._typedText;
          if (pos < full.length && this.ui.bubbles.some(x => x.id === b.id)) {
            setTimeout(step, msPerChar);
          } else {
            b._typedText = full;
          }
        };
        setTimeout(step, msPerChar);
      }
    },

    updateViewportScale() {
      const h = window.innerHeight || 864;
      const scale = Math.max(0.75, Math.min(1.22, h / 864));
      document.documentElement.style.setProperty('--ui-scale', scale.toFixed(3));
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
        if (this.ui.simMenuTarget) { this.ui.simMenuTarget = null; this.renderSimMenu(); }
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
        this.ui.phoneSheet = null;
        this.ui.incomingCall = null;
        anchor.classList.add('closed');
        if (btn) btn.classList.remove('active');
        document.getElementById('phone-shell').classList.remove('landscape');
        B.refocusGame();
      }
      setTimeout(() => B.syncHitRects(), 40);
      setTimeout(() => B.syncHitRects(), 280);
    },

    openApp(appId) {
      if (appId === 'incoming_demo') {
        this.triggerIncomingCall();
        return;
      }
      if (appId === 'profile_link') {
        this.openProfileModal(this.state.game.activeSim);
        return;
      }
      this.ui.phoneSheet = null;
      this.ui.selectedPhotoId = null;
      this.ui.feedSub = 'list';
      this.ui.groupCreateMode = false;
      this.ui.phoneStack.push({ screen: appId });
      this.renderPhone();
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
        case 'more':       html = PhoneApps.renderMore(this); break;
        case 'messages':   html = PhoneApps.renderMessagesInbox(this); break;
        case 'thread':     html = PhoneApps.renderChatThread(this, route.threadId); break;
        case 'contacts':   html = PhoneApps.renderContacts(this); break;
        case 'camera':     html = PhoneApps.renderCamera(this); break;
        case 'photos':     html = PhoneApps.renderPhotos(this); break;
        case 'feed':       html = PhoneApps.renderFeed(this); break;
        case 'bank':       html = PhoneApps.renderBank(this); break;
        case 'rooms':      html = PhoneApps.renderRooms(this); break;
        case 'timers':     html = PhoneApps.renderTimers(this); break;
        case 'settings':   html = PhoneApps.renderPhoneSettings(this); break;
        default:           html = PhoneApps.renderCategoryStub(this, route.screen); break;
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
            <div class="list-row" data-act="attach-photo" data-id="${p.id}">
              <div style="width:44px;height:30px;border-radius:6px;overflow:hidden;">${I.photoCanvasSvg(p)}</div>
              <div class="row-main"><div class="row-title">${p.title}</div><div class="row-sub">${p.lotName}</div></div>
            </div>`).join('')}`;
      } else if (type === 'gift') {
        sh.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;"><b>Подарок / перевод</b><span class="demo-pill">Демо</span><button class="icon-btn" data-act="close-sheet">${I.NAV.close}</button></div>
          <div style="font-size:11.5px;color:var(--text-dim);">Демонстрационная форма — бюджет семьи в игре не меняется.</div>
          <button class="btn btn-primary" data-act="send-demo-gift" data-val="Кофе и круассан (§25)">☕ Отправить кофе (§25)</button>
          <button class="btn" data-act="send-demo-gift" data-val="Перевод §150 (Демо)">💸 Перевести §150 (Демо)</button>`;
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
      B.syncHitRects();
    },

    renderSayModal() {
      const bg = document.getElementById('say-modal-backdrop');
      const box = document.getElementById('say-modal');
      if (!this.ui.sayModal) {
        bg.classList.add('hidden');
        box.innerHTML = '';
        B.syncHitRects();
        return;
      }
      bg.classList.remove('hidden');
      box.innerHTML = WorldUI.renderSayModal(this);
      const ta = document.getElementById('say-textarea');
      if (ta) {
        setTimeout(() => { ta.focus(); B.setInputFocus(true); }, 30);
      }
      B.syncHitRects();
    },

    renderProfileModal() {
      const bg = document.getElementById('profile-modal-backdrop');
      const box = document.getElementById('profile-modal');
      if (!this.ui.profileModal) {
        bg.classList.add('hidden');
        box.innerHTML = '';
        B.syncHitRects();
        return;
      }
      bg.classList.remove('hidden');
      box.innerHTML = WorldUI.renderProfileModal(this);
      B.syncHitRects();
    },

    renderBubbles() {
      const el = document.getElementById('bubbles-layer');
      el.innerHTML = WorldUI.renderBubbles(this);
      B.syncHitRects();
    },

    updateBubblePositions() {
      const bubbles = this.ui.bubbles || [];
      if (!bubbles.length) return;
      const contacts = this.state.game.contacts || [];
      let moved = false;
      bubbles.forEach((b, idx) => {
        const node = document.querySelector(`.speech-bubble[data-bubble-id="${b.id}"]`);
        if (!node) return;
        const sim = contacts.find(c => c.id === b.simId);
        let leftPct = sim ? (sim.screenX || 0.5) * 100 : 50;
        let topPct = sim ? (sim.screenY || 0.36) * 100 : 36;
        if (bubbles.length > 1) {
          leftPct += (idx === 0 ? -13 : 13);
          topPct += (idx === 0 ? 0 : 4);
        }
        leftPct = Math.max(16, Math.min(84, leftPct));
        topPct = Math.max(18, Math.min(68, topPct));
        const prevL = parseFloat(node.style.left || '50');
        const prevT = parseFloat(node.style.top || '36');
        if (Math.abs(leftPct - prevL) >= 2.0 || Math.abs(topPct - prevT) >= 2.0) {
          node.style.left = leftPct + '%';
          node.style.top = topPct + '%';
          moved = true;
        }
      });
      if (moved) B.syncHitRects();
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
          const leftName = cur.name || this.ui.simMenuTarget.name;
          this.ui.simMenuTarget = null;
          this.renderSimMenu();
          this.showToast('Разговор завершён', `${leftName} ушёл(ла) с участка.`);
        }
      }

      // While Sim is approaching, never interfere with pending approach; clean up stale bubbles after conversation ends
      if (this.ui.bubbles.length && !this.ui.pendingApproach) {
        let departedName = null;
        const kept = this.ui.bubbles.filter(b => {
          const cur = contacts.find(c => c.id === b.simId);
          if (cur && (!cur.onLot || (!cur.inChatGroup && typeof cur.distance === 'number' && cur.distance > 16))) {
            departedName = cur.name || b.simName;
            return false;
          }
          return true;
        });
        if (kept.length !== this.ui.bubbles.length) {
          this.ui.bubbles = kept;
          this.renderBubbles();
          if (departedName) {
            this.showToast('Разговор завершён', `${departedName} ушёл(ла) — разговор на участке завершён.`);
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
            <div style="font-size:12px;font-weight:700;">${this.ui.toast.title}</div>
            <div style="font-size:11px;color:var(--text-dim);">${this.ui.toast.body || ''}</div>
          </div>
        </div>`;
      B.syncHitRects();
    },

    // ==================== ACTIONS ====================
    async refreshState() {
      if (this.ui._refreshing) return;
      this.ui._refreshing = true;
      try {
        const data = await B.apiGet('/api/state');
        this.state.game = data.game || this.state.game;
        this.state.backend = data.backend || this.state.backend;
        this.state.settings = data.settings || this.state.settings;
        // Preserve any thread currently awaiting an AI response so optimistic bubbles never vanish
        const incomingThreads = data.threads || {};
        for (const tid of Object.keys(this.ui.chatTyping || {})) {
          if (this.ui.chatTyping[tid] && this.state.threads[tid]) {
            incomingThreads[tid] = this.state.threads[tid];
          }
        }
        this.state.threads = incomingThreads;
        this.state.diary = data.diary || [];
        this.state.photos = data.photos || [];
        this.state.notes = data.notes || {};
        this.state.bios = data.bios || {};
        this.state.rooms = data.rooms || [];
        this.state.timers = data.timers || [];
        this.state.socialPosts = data.socialPosts || [];
        this.state.feedTrends = data.feedTrends || this.state.feedTrends;
        this.state.feedNotifications = data.feedNotifications || this.state.feedNotifications;
        this.state.rumors = data.rumors || this.state.rumors;
        this.state.promises = data.promises || this.state.promises;
        this.state.bank = data.bank || this.state.bank;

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
              this.ui.bubbles = [];
              this.renderBubbles();
              this.ui.simMenuTarget = ev.payload.sim;
              this.ui.simMenuPreview = null;
              this.renderSimMenu();
            } else if (ev.type === 'incoming_call' && ev.payload && ev.payload.caller) {
              this.triggerIncomingCall(ev.payload.caller);
            } else if (ev.type === 'autonomous_sms' && ev.payload) {
              S.msgRecv();
              this.showIsland('📩 ' + ev.payload.senderName, { duration: 3400 });
              this.showToast('Новое сообщение · ' + ev.payload.senderName, ev.payload.text);
              if (this.ui.phoneOpen && !isTyping) this.renderPhone();
            } else if (ev.type === 'autonomous_bubble' && ev.payload && ev.payload.bubble) {
              const b = ev.payload.bubble;
              if (this.ui.simMenuTarget || this.ui.sayModal) {
                if (this.state.settings.topNotifications) this.showToast(b.simName, b.text);
              } else {
                this.ui.bubbles.push(b);
                this.renderBubbles();
                this.animateBubblesTypewriter([b]);
                if (this.state.settings.topNotifications) {
                  this.showToast(b.simName, b.text);
                }
                const dur = (this.state.settings.bubbleDuration || 7) * 1000;
                setTimeout(() => {
                  this.ui.bubbles = this.ui.bubbles.filter(x => x.id !== b.id);
                  this.renderBubbles();
                }, dur);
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
            try { B.apiPost('/api/lot/approach/clear', { approachId: pa.id }); } catch (e) {}
          }
        }

        // End on-lot dialogue if target Sim walked far away or left the lot
        this.checkDepartedDialogueTargets();

        // Update bubble coordinates in-place (NEVER destroy/recreate DOM on poll!)
        if (this.ui.bubbles.length && !isTyping) {
          this.updateBubblePositions();
        }
      } catch (e) {
        // Standalone fallback if HTTP server is not running
      } finally {
        this.ui._refreshing = false;
      }
    },

    async updateSetting(patch) {
      Object.assign(this.state.settings, patch);
      this.applySettingsToDOM();
      if (this.ui.settingsOpen) this.renderSettingsPanel();
      if (this.ui.phoneOpen) this.renderPhone();
      if (this.ui.bubbles.length) this.renderBubbles();
      try { await B.apiPost('/api/settings', patch); } catch (e) {}
    },

    openProfileModal(sim, opts) {
      const o = opts || {};
      this.ui.simMenuTarget = null;
      this.renderSimMenu();
      this.ui.profileModal = {
        sim: sim || this.state.game.activeSim,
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
      };
      this.renderProfileModal();
    },

    async openSayModal(targets, step) {
      this.ui.simMenuTarget = null;
      this.renderSimMenu();
      this.ui.bubbles = [];
      this.renderBubbles();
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
      // Queue real TS4 social interaction immediately on choosing "Поговорить"
      try { B.apiPost('/api/lot/start_chat', { targets: list }); } catch (e) {}
      try { await B.apiPost('/api/game/pause', {}); } catch (e) {}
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
      if (restoreSpeed) {
        try { await B.apiPost('/api/game/restore_speed', {}); } catch (e) {}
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
      try {
        const res = await B.apiPost('/api/lot/say', { targets, text, topic, tone });
        if (approachId) {
          try { B.apiPost('/api/lot/approach/clear', { approachId }); } catch (e) {}
        }
        if (res && res.ended) {
          this.ui.bubbles = [];
          this.renderBubbles();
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
          if (primaryId) delete this.ui.sayDrafts[primaryId];
          this.ui.pendingApproach = null;
          this.renderApproachBanner();
          this.ui.bubbles = res.bubbles;
          this.renderBubbles();
          this.animateBubblesTypewriter(res.bubbles);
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
          const dur = (this.state.settings.bubbleDuration || 7) * 1000;
          const ids = new Set(res.bubbles.map(b => b.id));
          setTimeout(() => {
            this.ui.bubbles = this.ui.bubbles.filter(b => !ids.has(b.id));
            this.renderBubbles();
          }, dur);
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

    async sendChat(threadId, opts) {
      const o = opts || {};
      const th = this.state.threads[threadId];
      if (!th) return;
      const inp = document.getElementById('chat-input');
      const text = (o.text !== undefined ? o.text : (inp ? inp.value : this.ui.chatDrafts[threadId] || '')).trim();
      if (!text && !o.inviteCard && !o.attachment) return;

      // Optimistic UI: clear input immediately & append user's bubble right away while AI thinks!
      const finalMsgText = text || (o.inviteCard ? 'Приглашаю тебя на участок!' : 'Отправлено фото');
      this.ui.chatDrafts[threadId] = '';
      if (inp) { inp.value = ''; inp.style.height = 'auto'; }
      this.ui.chatErrors[threadId] = '';
      this.ui.chatTyping[threadId] = true;

      const tempId = 'tmp-' + Date.now();
      th.messages = th.messages || [];
      th.messages.push({
        id: tempId,
        senderId: 'active',
        senderName: this.state.game.activeSim.name || 'Вы',
        text: finalMsgText,
        timeLabel: (this.state.game.clock && this.state.game.clock.timeStr) || '',
        ts: Math.floor(Date.now() / 1000),
        status: 'sent',
        inviteCard: o.inviteCard || null,
        attachment: o.attachment || null,
      });

      S.msgSend();
      this.showIsland('✦ AI думает…', { eq: true, sticky: true });
      this.renderPhone();

      try {
        const res = await B.apiPost('/api/chat/send', {
          threadId,
          participants: th.participants,
          title: th.title,
          isGroup: th.isGroup,
          text: finalMsgText,
          inviteCard: o.inviteCard || null,
          attachment: o.attachment || null,
          simulateError: !!o.simulateError,
        });
        this.ui.chatTyping[threadId] = false;
        this.hideIsland();
        if (!res.ok) {
          // Restore input only on failure
          th.messages = th.messages.filter(m => m.id !== tempId);
          this.ui.chatDrafts[threadId] = text;
          this.ui.chatErrors[threadId] = res.error || 'Ошибка отправки';
          this.renderPhone();
          return;
        }
        S.msgRecv();
        this.state.threads[threadId] = res.thread;
        if (res.replies && res.replies[0] && res.replies[0].newFact) {
          this.showToast('🧠 Запомнил факт', res.replies[0].newFact);
        }
        await this.refreshState();
        this.renderPhone();
      } catch (e) {
        this.ui.chatTyping[threadId] = false;
        this.hideIsland();
        th.messages = th.messages.filter(m => m.id !== tempId);
        this.ui.chatDrafts[threadId] = text;
        this.ui.chatErrors[threadId] = 'Нет связи с локальным мостом.';
        this.renderPhone();
      }
    },

    triggerIncomingCall(caller) {
      const c = caller || (this.state.game.contacts && this.state.game.contacts[0]) || { id: 'demo_elena', name: 'Елена Соколова', accent: '#ec6b8a' };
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

    handleEscape() {
      if (this.ui.sayModal) { this.closeSayModal(true); return; }
      if (this.ui.profileModal) { this.ui.profileModal = null; this.renderProfileModal(); B.refocusGame(); return; }
      if (this.ui.simMenuTarget) { this.ui.simMenuTarget = null; this.renderSimMenu(); B.refocusGame(); return; }
      if (this.ui.incomingCall) { this.ui.incomingCall = null; this.renderIncomingCall(); return; }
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
      }
      return;
    }

    const act = btn.getAttribute('data-act');
    e.stopPropagation();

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
          text: 'Приглашаю тебя заглянуть ко мне!',
          inviteCard: { lot: app.state.game.lot.name || 'Текущий участок' },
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
          app.ui.chatDrafts[route.threadId] = cur;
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
      case 'send-demo-gift': {
        const route = app.currentPhoneRoute();
        app.ui.phoneSheet = null;
        if (route.threadId) {
          app.sendChat(route.threadId, { text: '🎁 Подарок (Демо): ' + btn.getAttribute('data-val') });
        }
        break;
      }
      // Camera & Photos
      case 'cam-toggle-grid':
        app.ui.cameraGrid = !app.ui.cameraGrid;
        app.renderPhone();
        break;
      case 'cam-cycle-timer':
        app.ui.cameraTimer = app.ui.cameraTimer === 0 ? 3 : (app.ui.cameraTimer === 3 ? 10 : 0);
        app.renderPhone();
        break;
      case 'cam-zoom':
        app.ui.cameraZoom = btn.getAttribute('data-val');
        app.renderPhone();
        break;
      case 'cam-mode':
        app.ui.cameraMode = btn.getAttribute('data-val');
        app.renderPhone();
        break;
      case 'cam-shutter': {
        S.shutter();
        const fname = 'shot_' + Date.now() + '.jpg';
        const captured = await B.requestCapture(fname);
        const res = await B.apiPost('/api/photos/capture', { mode: app.ui.cameraMode, imageFile: captured });
        if (res && res.photo) {
          app.state.photos.unshift(res.photo);
          app.showIsland('📸 Снимок сохранён', { duration: 2200 });
          app.showToast('Камера SimPulse', (captured ? 'Сохранён игровой кадр: ' : 'Создан снимок: ') + res.photo.title);
          app.renderPhone();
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
          await B.apiPost('/api/social/post', { text: photo.title + ' — ' + (photo.caption || 'Новый кадр! #SimPulse'), imageUrl: photo.imageUrl || null });
          await app.refreshState();
          app.showToast('Городская лента', 'Снимок опубликован в ленту!');
        } else {
          app.showToast('Фото', 'Действие «' + btn.textContent + '» выполнено.');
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
        await B.apiPost('/api/social/post', { text: txt });
        app.ui.feedDraft = '';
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
        await B.apiPost('/api/promises/status', { promiseId: pid, simId: sid, status: val });
        await app.refreshState();
        app.showToast('Обещание', val === 'kept' ? 'Выполнено! (+5 к дружбе)' : 'Нарушено (-5 к дружбе)');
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
        app.ui.simMenuTarget = null;
        app.renderSimMenu();
        app.showToast('Разговор на участке', (res && res.message) || 'Персонаж приглашён ближе.');
        B.refocusGame();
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
          apiKey: (keyEl && keyEl.value.trim()) ? keyEl.value.trim() : '__KEEP__',
          stylePreset: stPres ? stPres.value : 'realism',
          stylePrompt: stProm ? stProm.value.trim() : undefined,
        };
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
        const th = (res && res.thoughts) || {};
        app.ui.simMenuPreview = {
          title: 'Мысли · ' + target.name + (th.mode === 'ai' ? ' (AI)' : ''),
          desc: (th.innerThought || '') + (th.topics && th.topics.length ? '\nТемы: ' + th.topics.join(', ') : ''),
        };
        app.renderSimMenu();
        break;
      }
      case 'bank-tab': app.ui.bankTab = btn.getAttribute('data-val'); app.renderPhone(); break;
      case 'bank-filter': app.ui.bankFilter = btn.getAttribute('data-val'); app.renderPhone(); break;
      case 'bank-send': {
        const rec = document.getElementById('bank-recipient');
        const amt = document.getElementById('bank-amount');
        const rawVal = rec ? rec.value : '|Сим';
        const parts = rawVal.split('|');
        const simId = parts.length > 1 ? parts[0] : null;
        const person = parts.length > 1 ? parts[1] : rawVal;
        const res = await B.apiPost('/api/bank/transfer', { simId, person, amount: amt ? amt.value : 100 });
        if (res && !res.ok) {
          app.showToast('СимБанк · Ошибка', res.error || 'Не удалось выполнить перевод.');
          break;
        }
        await app.refreshState();
        app.ui.bankTab = 'summary';
        app.showToast('СимБанк', (res && res.live) ? 'Перевод выполнен из бюджета семьи (+3 дружбы)!' : 'Демо-перевод добавлен в историю.');
        app.renderPhone();
        break;
      }
      case 'bank-loan-take': {
        const amt = parseInt(btn.getAttribute('data-amt') || '1000', 10);
        const res = await B.apiPost('/api/bank/loan_take', { amount: amt, title: 'Займ SimBank §' + amt });
        await app.refreshState();
        app.showToast('СимБанк', (res && res.live) ? 'На счёт семьи зачислено §' + amt : 'Демо-займ оформлен на §' + amt);
        app.renderPhone();
        break;
      }
      case 'bank-loan-pay': {
        const lid = btn.getAttribute('data-id');
        const amt = parseInt(btn.getAttribute('data-amt') || '250', 10);
        const res = await B.apiPost('/api/bank/loan_pay', { loanId: lid, amount: amt });
        if (res && !res.ok) {
          app.showToast('СимБанк · Ошибка', res.error || 'Недостаточно средств.');
          break;
        }
        await app.refreshState();
        app.showToast('СимБанк', 'Внесён платёж по займу: §' + amt);
        app.renderPhone();
        break;
      }
      case 'room-create': {
        const n = document.getElementById('room-name-input');
        const t = document.getElementById('room-topic-input');
        await B.apiPost('/api/rooms/create', { name: n ? n.value : '', topic: t ? t.value : '' });
        await app.refreshState();
        app.renderPhone();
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
          app.ui.bubbles = [];
          app.renderBubbles();
          app.ui.simMenuTarget = sim;
          app.ui.simMenuPreview = null;
          app.renderSimMenu();
        }
        break;
      }
      case 'open-sim-radial-first': {
        const sim = (app.state.game.contacts || []).find(c => c.onLot) || (app.state.game.contacts || [])[0];
        if (sim) {
          app.togglePhone(false);
          app.ui.bubbles = [];
          app.renderBubbles();
          app.ui.simMenuTarget = sim;
          app.ui.simMenuPreview = null;
          app.renderSimMenu();
        }
        break;
      }
      case 'sim-native-menu': {
        app.ui.simMenuTarget = null;
        app.renderSimMenu();
        await B.apiPost('/api/game/native_sim_menu', {});
        app.showToast('Обычное меню игры', 'Кликните по симу в течение 10 сек — откроется штатное меню The Sims 4.');
        B.refocusGame();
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
      case 'room-open': {
        const rid = btn.getAttribute('data-id');
        app.ui.activeRoomId = rid;
        await B.apiPost('/api/rooms/join', { roomId: rid });
        await app.refreshState();
        app.renderPhone();
        break;
      }
      case 'room-leave':
        app.ui.activeRoomId = null;
        app.renderPhone();
        break;
      case 'room-send': {
        const rid = btn.getAttribute('data-id');
        const inp = document.getElementById('room-msg-input');
        const txt = (inp ? inp.value : '').trim();
        if (!txt) break;
        await B.apiPost('/api/rooms/message', { roomId: rid, text: txt });
        await app.refreshState();
        app.renderPhone();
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
        break;
      case 'call-accept': {
        S.stopRingtone();
        const caller = app.ui.incomingCall;
        app.ui.incomingCall = null;
        app.ui.activeCall = {
          caller,
          sec: 0,
          timerStr: '00:00',
          lines: [{ who: caller ? caller.name : 'Сим', text: 'Алло! Привет, так рад(а), что ты взял(а) трубку. Как ты?' }],
        };
        if (app.ui.activeCallTimer) clearInterval(app.ui.activeCallTimer);
        app.ui.activeCallTimer = setInterval(() => {
          if (!app.ui.activeCall) return;
          app.ui.activeCall.sec += 1;
          const m = Math.floor(app.ui.activeCall.sec / 60);
          const s = app.ui.activeCall.sec % 60;
          app.ui.activeCall.timerStr = `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
          const tEl = document.getElementById('call-timer-text');
          if (tEl) tEl.textContent = app.ui.activeCall.timerStr;
        }, 1000);
        app.showIsland('📞 ' + (caller ? caller.name : 'Звонок'), { eq: true, sticky: true });
        if (app.state.settings.voiceEnabled) {
          app.speakText(app.ui.activeCall.lines[0].text, app.state.settings.selectedVoice);
        }
        app.renderIncomingCall();
        break;
      }
      case 'call-say': {
        if (!app.ui.activeCall) break;
        const inp = document.getElementById('call-reply-input');
        const txt = (inp ? inp.value : '').trim();
        if (!txt) break;
        const caller = app.ui.activeCall.caller;
        app.ui.activeCall.lines.push({ who: app.state.game.activeSim.firstName || 'Вы', text: txt });
        app.renderIncomingCall();
        const res = await B.apiPost('/api/chat/send', {
          threadId: 'dm_' + caller.id,
          participants: [caller],
          title: caller.name,
          isGroup: false,
          text: txt,
        });
        if (app.ui.activeCall && res && res.replies && res.replies[0]) {
          const replyText = res.replies[0].text;
          app.ui.activeCall.lines.push({ who: caller.name, text: replyText });
          if (app.state.settings.voiceEnabled) app.speakText(replyText, app.state.settings.selectedVoice);
          app.renderIncomingCall();
        }
        break;
      }
      case 'call-hangup':
        if (app.ui.activeCallTimer) { clearInterval(app.ui.activeCallTimer); app.ui.activeCallTimer = null; }
        app.ui.activeCall = null;
        app.hideIsland();
        app.renderIncomingCall();
        break;
      case 'clear-history':
        await B.apiPost('/api/history/clear', {});
        await app.refreshState();
        app.showToast('История очищена', 'Локальные переписки сброшены.');
        if (app.ui.phoneOpen) app.renderPhone();
        break;
      case 'demo-open-sim-menu': {
        const first = (app.state.game.contacts || [])[0];
        if (first) {
          app.ui.settingsOpen = false;
          app.renderSettingsPanel();
          app.ui.bubbles = [];
          app.renderBubbles();
          app.ui.simMenuTarget = first;
          app.ui.simMenuPreview = null;
          app.renderSimMenu();
        }
        break;
      }
      // Sim Menu & Say Modal
      case 'sim-menu-close':
        app.ui.simMenuTarget = null;
        app.renderSimMenu();
        B.refocusGame();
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
          app.ui.sayModal.tone = btn.getAttribute('data-val');
          app.renderSayModal();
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
        app.ui.bubbles = app.ui.bubbles.filter(b => b.id !== bid);
        app.renderBubbles();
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
          app.ui.profileModal.tab = btn.getAttribute('data-val');
          app.ui.profileModal.subView = null;
          app.ui.profileModal.selectedDiaryId = null;
          app.ui.profileModal.selectedThought = null;
          app.renderProfileModal();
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
          app.ui.profileModal.storyData = { title: 'Создаём сюжетный момент…', prompt: 'Подбираем сцену на основе характера и дневника персонажа…', choices: [] };
          app.renderProfileModal();
          const stRes = await B.apiPost('/api/ai/story', { targetSim: app.ui.profileModal.sim });
          if (app.ui.profileModal && stRes && stRes.moment) {
            app.ui.profileModal.storyData = stRes.moment;
            app.renderProfileModal();
          }
        }
        break;
      case 'story-pick':
        if (app.ui.profileModal) { app.ui.profileModal.storyChosen = btn.getAttribute('data-val'); app.renderProfileModal(); }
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
  });

  // Live input handlers (auto-growing chat input, counters, search)
  document.addEventListener('input', (e) => {
    const el = e.target;
    if (el.id === 'chat-input') {
      const tid = el.getAttribute('data-thread');
      if (tid) app.ui.chatDrafts[tid] = el.value;
      el.style.height = 'auto';
      el.style.height = Math.min(78, el.scrollHeight) + 'px';
    } else if (el.id === 'contact-search-input') {
      app.ui.contactSearch = el.value;
      app.renderPhone();
      const again = document.getElementById('contact-search-input');
      if (again) { again.focus(); again.setSelectionRange(el.value.length, el.value.length); }
    } else if (el.id === 'group-title-input') {
      app.ui.groupTitle = el.value;
    } else if (el.id === 'say-textarea') {
      if (app.ui.sayModal) app.ui.sayModal.text = el.value;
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
        const b = document.getElementById('bk-base-url');
        const m = document.getElementById('bk-model');
        if (b) b.value = p.baseUrl;
        if (m) m.value = p.model;
      }
    }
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
    app.ui.settingsOpen = !app.ui.settingsOpen;
    if (app.ui.settingsOpen && app.ui.simMenuTarget) {
      app.ui.simMenuTarget = null;
      app.renderSimMenu();
    }
    app.renderSettingsPanel();
    if (app.ui.settingsOpen) {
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

  // Host messages (Escape, Viewport resize)
  B.onHostMessage((msg) => {
    if (msg === 'KEY:Escape') app.handleEscape();
    else if (msg.startsWith('VIEWPORT:')) app.updateViewportScale();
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

  // Init + responsive polling (600ms, guarded against overlap; event-driven hit-rects)
  app.applySettingsToDOM();
  app.updateViewportScale();
  app.refreshState();
  setInterval(() => app.refreshState(), 600);
  setInterval(() => {
    const activeTag = (document.activeElement && document.activeElement.tagName) || '';
    if (activeTag !== 'INPUT' && activeTag !== 'TEXTAREA') {
      B.syncHitRects();
    }
  }, 2500);
  setInterval(() => {
    let changed = false;
    for (const t of (app.state.timers || [])) {
      if (t.active && t.remainingSec > 0) {
        t.remainingSec -= 1;
        changed = true;
        if (t.remainingSec === 0) {
          t.active = false;
          S.msgRecv();
          app.showIsland('⏱ ' + t.title, { duration: 4000 });
          app.showToast('Таймер завершён', t.notifyText || t.title);
        }
      }
    }
    const activeTag = (document.activeElement && document.activeElement.tagName) || '';
    if (changed && app.ui.phoneOpen && app.currentPhoneRoute().screen === 'timers' && activeTag !== 'INPUT' && activeTag !== 'TEXTAREA') {
      app.renderPhone();
    }
  }, 1000);

  window.__SimPulseApp = app;
})();
