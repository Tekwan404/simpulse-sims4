// All Phone Screens: Lock, Home, More Folder, Messages, Contacts, Camera, Photos, Feed, Bank, Categories, Rooms, Timers, Settings, Incoming Call
window.SimPulsePhoneApps = (function () {
  const I = window.SimPulseIcons;

  function esc(s) {
    return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function statusBar(app) {
    const clk = app.state.game.clock || { timeStr: '19:42' };
    return `
      <div class="status-bar">
        <span>${esc(clk.timeStr)}</span>
        <span class="status-right">
          <span>5G</span>
          <span class="battery-pill"><span></span></span>
        </span>
      </div>`;
  }

  function header(title, opts) {
    const o = opts || {};
    return `
      <div class="app-header">
        <div class="app-header-left">
          ${o.noBack ? '' : `<button class="icon-btn" data-act="phone-back" title="Назад">${I.NAV.back}</button>`}
          ${o.avatarHtml || ''}
          <div style="min-width:0;flex:1;">
            <div class="app-header-title">${title}</div>
            ${o.sub ? `<div class="app-header-sub">${o.sub}</div>` : ''}
          </div>
        </div>
        <div class="app-header-actions">
          ${o.extraHtml || ''}
          <button class="icon-btn" data-act="phone-close" title="Закрыть телефон">${I.NAV.close}</button>
        </div>
      </div>`;
  }

  function renderLock(app) {
    const clk = app.state.game.clock || { dayFull: 'Воскресенье', timeStr: '19:42' };
    const lot = app.state.game.lot || { name: 'Виллоу Крик' };
    return `
      ${statusBar(app)}
      <div class="lock-screen" data-act="unlock-phone">
        <div class="lock-date">${esc(clk.dayFull)}</div>
        <div class="lock-clock">${esc(clk.timeStr)}</div>
        <div class="lock-lot-pill">${esc(lot.name)}</div>
        <div class="lock-hint">Нажмите, чтобы открыть</div>
      </div>`;
  }

  function renderHome(app) {
    const clk = app.state.game.clock || { dayFull: 'Воскресенье', timeStr: '19:42' };
    const sim = app.state.game.activeSim || { name: 'Сим', mood: 'Счастье' };
    const unread = app.getTotalUnread();

    const gridApps = [
      { id: 'photos',   label: 'Фото',      icon: 'photos' },
      { id: 'feed',     label: 'Лента',     icon: 'feed' },
      { id: 'bank',     label: 'Банк',      icon: 'bank' },
      { id: 'social',   label: 'Социальное',icon: 'social' },
      { id: 'business', label: 'Бизнес',    icon: 'business' },
      { id: 'travel',   label: 'Поездки',   icon: 'travel' },
      { id: 'home_cat', label: 'Дом',       icon: 'home' },
      { id: 'fun',      label: 'Досуг',     icon: 'fun' },
      { id: 'map',      label: 'Карта',     icon: 'map' },
      { id: 'calendar', label: 'Календарь', icon: 'calendar' },
      { id: 'rooms',    label: 'Комнаты',   icon: 'rooms' },
      { id: 'more',     label: 'Ещё',       icon: 'more' },
    ];

    const dockApps = [
      { id: 'messages', label: 'Сообщения', icon: 'messages', badge: unread },
      { id: 'contacts', label: 'Контакты',  icon: 'contacts' },
      { id: 'camera',   label: 'Камера',    icon: 'camera' },
      { id: 'settings', label: 'Настройки', icon: 'settings' },
    ];

    const tileHtml = (a) => `
      <button class="app-tile" data-act="open-app" data-app="${a.id}">
        <span class="app-icon-box">
          ${I.APP_ICONS[a.icon] || I.APP_ICONS.more}
          ${a.badge ? `<span class="app-tile-badge">${a.badge}</span>` : ''}
        </span>
        <span class="app-label">${esc(a.label)}</span>
      </button>`;

    return `
      ${statusBar(app)}
      <div class="home-screen">
        <div class="home-widget">
          <div>
            <div class="widget-time">${esc(clk.timeStr)}</div>
            <div class="widget-day">${esc(clk.dayFull)}</div>
          </div>
          <div class="widget-mood">
            <div class="mood-chip">✦ ${esc(sim.mood)}</div>
            <div class="widget-sim-name">${esc(sim.name)}</div>
          </div>
        </div>
        <div class="app-grid">
          ${gridApps.map(tileHtml).join('')}
        </div>
        <div class="wallpaper-spacer"></div>
        <div class="phone-dock">
          ${dockApps.map(tileHtml).join('')}
        </div>
      </div>`;
  }

  function renderMore(app) {
    const moreApps = [
      { id: 'timers',        label: 'Таймеры',    icon: 'timers' },
      { id: 'classic_phone', label: 'Обычный тел.', icon: 'classic' },
      { id: 'incoming_demo', label: 'Тест звонка',icon: 'contacts' },
      { id: 'profile_link',  label: 'Память',     icon: 'social' },
    ];
    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header('Ещё · Приложения', { sub: 'Дополнительные модули SimPulse' })}
        <div class="app-body">
          <div class="card">
            <div class="app-grid" style="gap:14px 8px;">
              ${moreApps.map(a => `
                <button class="app-tile" data-act="open-app" data-app="${a.id}">
                  <span class="app-icon-box">${I.APP_ICONS[a.icon]}</span>
                  <span class="app-label">${esc(a.label)}</span>
                </button>`).join('')}
            </div>
          </div>
          <div class="card" style="font-size:11.5px;color:var(--text-dim);line-height:1.45;">
            Все разделы карты приложений доступны с главного экрана, из дока или из этой папки.
          </div>
        </div>
      </div>`;
  }

  // ==================== MESSAGES ====================
  function renderMessagesInbox(app) {
    const threads = Object.values(app.state.threads || {}).sort((a, b) => {
      const la = a.messages && a.messages.length ? a.messages[a.messages.length - 1].ts : 0;
      const lb = b.messages && b.messages.length ? b.messages[b.messages.length - 1].ts : 0;
      return lb - la;
    });

    const rows = threads.length
      ? threads.map(th => {
          const last = th.messages && th.messages.length ? th.messages[th.messages.length - 1] : null;
          const p0 = (th.participants && th.participants[0]) || { name: th.title, accent: '#5b8def' };
          return `
            <div class="list-row" data-act="open-thread" data-thread="${esc(th.id)}">
              <div class="avatar">${I.avatarSvg(th.title, p0.accent, th.isGroup ? null : p0.id)}</div>
              <div class="row-main">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                  <div class="row-title">${th.isGroup ? '👥 ' : ''}${esc(th.title)}</div>
                  <span style="font-size:10px;color:var(--text-faint);">${last ? esc(last.timeLabel) : ''}</span>
                </div>
                <div class="row-sub">${last ? esc(last.text) : 'Нет сообщений'}</div>
              </div>
              ${th.unread ? `<span class="app-tile-badge" style="position:static;">${th.unread}</span>` : ''}
            </div>`;
        }).join('')
      : `<div class="card" style="text-align:center;padding:22px 14px;color:var(--text-dim);">
           <div style="font-size:13px;font-weight:600;color:#fff;margin-bottom:4px;">Входящие пусты</div>
           <div style="font-size:11.5px;margin-bottom:10px;">Начните личный диалог или создайте группу через Контакты.</div>
           <button class="btn btn-primary btn-sm" data-act="open-app" data-app="contacts">Новое сообщение</button>
         </div>`;

    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header('Сообщения', {
          sub: 'Локальные диалоги · Сохраняются',
          extraHtml: `<button class="icon-btn" data-act="open-app" data-app="contacts" title="Новое сообщение">${I.NAV.plus}</button>`
        })}
        <div class="app-body">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span class="live-pill">● Локальная переписка</span>
            <button class="btn btn-sm" data-act="open-new-group">+ Группа</button>
          </div>
          ${rows}
        </div>
      </div>`;
  }

  function renderChatMessagesHtml(app, threadId) {
    const th = (app.state.threads || {})[threadId];
    if (!th) return '';
    const p0 = (th.participants && th.participants[0]) || { id: 'demo_elena', name: th.title, accent: '#5b8def' };
    const serverMsgs = th.messages || [];
    const pendingMsgs = (app.ui.chatPending && app.ui.chatPending[threadId]) || [];
    const msgs = serverMsgs.concat(pendingMsgs);
    const isTyping = !!(app.ui.chatTyping && app.ui.chatTyping[threadId]);

    const msgsHtml = msgs.length
      ? msgs.map(m => {
          if (m.type === 'system_visit') {
            const st = m.visitStatus || 'scheduled';
            const icon = st === 'arrived' ? '✓' : (st === 'failed' ? '⚠' : (st === 'summoning' ? '⏳' : '📅'));
            const label = String(m.text || '').replace(/^[✓⚠📅⏳]\s*/, '');
            return `
              <div class="msg-system-visit ${esc(st)}" data-msg-id="${esc(m.id)}" data-visit-id="${esc(m.visitId || '')}">
                <span>${icon} ${esc(label)}</span>
              </div>`;
          }
          const isMe = m.senderId === 'active';
          let statusHtml = '';
          if (isMe) {
            if (m.status === 'pending') {
              statusHtml = '<span style="color:#9ec5ff;">· ⏳ Ожидание ответа…</span>';
            } else if (m.status === 'failed') {
              statusHtml = '<span style="color:#ff8a9b;">· ⚠ Не отправлено</span>';
            } else {
              statusHtml = '· Доставлено';
            }
          }
          const retryRow = (isMe && m.status === 'failed')
            ? `<div style="margin-top:4px;display:flex;align-items:center;gap:6px;font-size:10.5px;color:#ffb3be;">
                 <span>${esc(m.errorText || 'Не удалось отправить реплику.')}</span>
                 <button class="btn btn-sm btn-danger" style="padding:2px 8px;font-size:10.5px;" data-act="chat-retry-msg" data-thread="${esc(threadId)}" data-msg-id="${esc(m.id)}">↻ Повторить</button>
               </div>`
            : '';
          return `
            <div class="msg-wrap ${isMe ? 'me' : 'other'}" data-msg-id="${esc(m.id)}">
              ${(!isMe && th.isGroup) ? `<div class="msg-author">${esc(m.senderName)}</div>` : ''}
              <div class="msg-bubble" ${m.status === 'failed' ? 'style="opacity:0.82;border:1px solid rgba(255,92,114,0.6);"' : ''}><div class="msg-text">${esc((m.text || '').trim())}</div>${m.attachment ? `<div class="invite-card">🖼 Фото: <b>${esc(m.attachment.title)}</b></div>` : ''}${m.inviteCard ? `<div class="invite-card">📍 <b>Приглашение на участок:</b> ${esc(m.inviteCard.lot)}</div>` : ''}</div>
              <div class="msg-meta">${esc(m.timeLabel || '')} ${statusHtml}${m.friendshipDelta ? ` · ${m.friendshipDelta > 0 ? '💚+' : '💔'}${m.friendshipDelta}` : ''}${m.romanceDelta ? ` · 💗+${m.romanceDelta}` : ''}</div>
              ${retryRow}
            </div>`;
        }).join('')
      : `<div class="chat-empty">
           <div class="avatar xl">${I.avatarSvg(th.title, p0.accent, th.isGroup ? null : p0.id)}</div>
           <div style="font-size:14px;font-weight:700;color:#fff;">${esc(th.title)}</div>
           <div style="font-size:11.5px;">${th.isGroup ? `Участники: ${th.participants.map(p => esc(p.name)).join(', ')}` : 'Напишите первую реплику — она сохранится в дневнике.'}</div>
         </div>`;
    return `${msgsHtml}${isTyping ? `<div class="typing-pill">Собеседник отвечает…</div>` : ''}`;
  }

  function renderChatThread(app, threadId) {
    const th = (app.state.threads || {})[threadId];
    if (!th) return renderMessagesInbox(app);
    const p0 = (th.participants && th.participants[0]) || { id: 'demo_elena', name: th.title, accent: '#5b8def' };
    const msgs = th.messages || [];
    const draft = app.ui.chatDrafts[threadId] || '';
    const errText = app.ui.chatErrors[threadId] || '';

    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header(esc(th.title), {
          sub: th.isGroup ? `Группа · ${th.participants.length} уч.` : 'В сети · Нажмите портрет для памяти',
          avatarHtml: `<div class="avatar sm" style="cursor:pointer;" data-act="open-profile-sim" data-sim="${esc(p0.id)}" title="Открыть профиль и память">${I.avatarSvg(th.title, p0.accent, th.isGroup ? null : p0.id)}</div>`,
          extraHtml: (!th.isGroup && p0.isAcquaintance) ? `<button class="icon-btn" data-act="bank-open-for-sim" data-sim="${esc(p0.id)}" title="Перевести симолеоны через СимБанк">💳</button>` : ''
        })}
        <div class="chat-messages" id="chat-scroll-box">
          ${renderChatMessagesHtml(app, threadId)}
        </div>
        ${errText ? `
          <div style="margin:0 10px 6px;padding:7px 10px;border-radius:11px;background:rgba(255,92,114,0.18);border:1px solid rgba(255,92,114,0.45);font-size:11px;display:flex;align-items:center;justify-content:space-between;gap:6px;">
            <span>${esc(errText)}</span>
            <button class="btn btn-sm btn-danger" data-act="chat-retry" data-thread="${esc(threadId)}">Повторить</button>
          </div>` : ''}
        <div class="chat-quick-bar">
          ${(() => {
            const lastIn = msgs.slice().reverse().find(m => m.senderId !== 'active' && Array.isArray(m.followUps) && m.followUps.length);
            const chips = lastIn ? lastIn.followUps.slice(0, 2) : ['Привет! Как твой день?'];
            return chips.map(ch => `<button class="quick-chip" data-act="chat-quick" data-text="${esc(ch)}">${esc(ch)}</button>`).join('');
          })()}
          <button class="quick-chip" data-act="chat-invite" data-thread="${esc(threadId)}">📍 Позвать на участок</button>
          <button class="quick-chip" data-act="chat-sim-error" data-thread="${esc(threadId)}" title="Проверить кнопку «Повторить» при ошибке">⚠ Тест ошибки</button>
        </div>
        <div class="chat-composer">
          <button class="icon-btn" data-act="open-sheet" data-sheet="attach" title="Вложить фото">📎</button>
          <button class="icon-btn" data-act="open-sheet" data-sheet="emoji" title="Эмодзи">☺</button>
          <textarea id="chat-input" rows="1" placeholder="Сообщение..." data-thread="${esc(threadId)}">${esc(draft)}</textarea>
          <button class="icon-btn" style="background:linear-gradient(135deg,#4b8dff,#7360ff);" data-act="chat-send" data-thread="${esc(threadId)}" title="Отправить">${I.NAV.send}</button>
        </div>
      </div>`;
  }

  // ==================== CONTACTS & NEW GROUP (REAL TS4 ACQUAINTANCES ONLY) ====================
  function renderContacts(app) {
    const q = (app.ui.contactSearch || '').toLowerCase();
    const acquaintances = (app.state.game.contacts || []).filter(c => c.isAcquaintance === true);
    const contacts = acquaintances.filter(c =>
      !q || c.name.toLowerCase().includes(q)
    );
    const groupMode = !!app.ui.groupCreateMode;
    const picked = app.ui.groupSelected || [];

    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header(groupMode ? 'Новая группа' : 'Контакты', {
          sub: groupMode ? `Выбрано: ${picked.length}` : `${acquaintances.length} знакомых`
        })}
        <div class="app-body">
          <input class="sp-input" id="contact-search-input" placeholder="Поиск знакомого сима..." value="${esc(app.ui.contactSearch || '')}" />
          ${!groupMode ? `
            <div class="list-row" style="border-color:rgba(91,155,255,0.4);background:rgba(91,155,255,0.14);" data-act="open-new-group">
              <div class="avatar" style="background:linear-gradient(135deg,#4b8dff,#7360ff);font-size:16px;">👥</div>
              <div class="row-main">
                <div class="row-title">Новая группа</div>
                <div class="row-sub">Выберите знакомых участников</div>
              </div>
            </div>` : `
            <input class="sp-input" id="group-title-input" placeholder="Название группы (необязательно)" value="${esc(app.ui.groupTitle || '')}" />`}
          ${contacts.length ? contacts.map(c => {
            const isSel = picked.includes(c.id);
            const relTag = (c.relBits && c.relBits[0]) || 'Знакомый';
            return `
              <div class="list-row" data-act="${groupMode ? 'toggle-group-member' : 'start-dm'}" data-sim="${esc(c.id)}">
                <div class="avatar">${I.avatarSvg(c.name, c.accent, c.id)}</div>
                <div class="row-main">
                  <div class="row-title">${esc(c.name)}</div>
                  <div class="row-sub">${c.onLot ? '● На участке · ' : ''}${esc(relTag)} · ${esc(c.mood)}</div>
                </div>
                ${groupMode
                  ? `<div style="width:20px;height:20px;border-radius:6px;border:1.5px solid ${isSel ? '#5b9bff' : 'rgba(255,255,255,0.35)'};background:${isSel ? '#5b9bff' : 'transparent'};display:flex;align-items:center;justify-content:center;font-size:12px;">${isSel ? '✓' : ''}</div>`
                  : `<div style="display:flex;gap:4px;"><button class="icon-btn" data-act="open-sim-radial" data-sim="${esc(c.id)}" title="Круговое меню сима">💬</button><button class="icon-btn" data-act="open-profile-sim" data-sim="${esc(c.id)}" title="Профиль и память">👤</button></div>`}
              </div>`;
          }).join('') : `
            <div class="card" style="text-align:center;color:var(--text-dim);padding:18px;font-size:11.5px;line-height:1.45;">
              ${acquaintances.length === 0
                ? 'В телефонной книге пока никого нет. Познакомьтесь с персонажем в The Sims 4, чтобы он появился в контактах.'
                : 'По запросу ничего не найдено.'}
            </div>`}
        </div>
        ${groupMode ? `
          <div style="padding:8px 12px;border-top:1px solid rgba(255,255,255,0.1);background:rgba(12,18,34,0.96);display:flex;gap:8px;">
            <button class="btn" style="flex:1;" data-act="cancel-new-group">Отмена</button>
            <button class="btn btn-primary" style="flex:1.4;" data-act="confirm-new-group" ${picked.length < 2 ? 'disabled style="opacity:0.45;"' : ''}>Создать (${picked.length})</button>
          </div>` : ''}
      </div>`;
  }

  // ==================== CAMERA (LANDSCAPE) ====================
  function renderCamera(app) {
    const mode = app.ui.cameraMode || 'photo';
    const gridOn = !!app.ui.cameraGrid;
    const timerSec = app.ui.cameraTimer || 0;
    const zoom = app.ui.cameraZoom || '1x';
    const photos = app.state.photos || [];
    const lastPhoto = photos[0];
    const modes = [
      { id: 'photo', label: 'Фото' },
      { id: 'selfie', label: 'Селфи' },
      { id: 'portrait', label: 'Портрет' },
      { id: 'group', label: 'Группа' },
    ];
    return `
      <div class="camera-screen">
        <div class="camera-left-tools">
          <button class="icon-btn" data-act="phone-back" title="Назад в портретный режим">${I.NAV.back}</button>
          <button class="icon-btn ${gridOn ? 'btn-primary' : ''}" data-act="cam-toggle-grid" title="Сетка">⊞</button>
          <button class="icon-btn ${timerSec ? 'btn-primary' : ''}" data-act="cam-cycle-timer" title="Таймер">${timerSec ? timerSec + 'с' : '⏱'}</button>
        </div>
        <div class="camera-viewfinder">
          ${gridOn ? '<div class="camera-grid-lines"></div>' : ''}
          <div style="display:flex;justify-content:space-between;align-items:center;z-index:2;">
            <span class="live-pill">● Живая камера · Горизонтальный режим</span>
            <span style="font-size:11px;color:rgba(255,255,255,0.8);">${esc(app.state.game.lot.name)}</span>
          </div>
          <div style="text-align:center;z-index:2;color:rgba(255,255,255,0.78);font-size:11.5px;">
            Нажмите затвор справа, чтобы снять живой кадр игры (${esc(modes.find(m=>m.id===mode).label)})
          </div>
          <div style="display:flex;flex-direction:column;align-items:center;gap:6px;z-index:2;">
            <div style="display:flex;gap:5px;">
              ${['0.5x', '1x', '2x'].map(z => `<button class="btn btn-sm ${zoom === z ? 'btn-primary' : ''}" data-act="cam-zoom" data-val="${z}">${z}</button>`).join('')}
            </div>
            <div style="display:flex;gap:6px;">
              ${modes.map(m => `<button class="quick-chip ${mode === m.id ? 'btn-primary' : ''}" data-act="cam-mode" data-val="${m.id}">${m.label}</button>`).join('')}
            </div>
          </div>
        </div>
        <div class="camera-right-bar">
          <button class="icon-btn" data-act="phone-close" title="Закрыть">${I.NAV.close}</button>
          <button class="shutter-btn" data-act="cam-shutter" title="Сделать снимок"></button>
          <button class="icon-btn" style="width:40px;height:34px;overflow:hidden;padding:0;border-radius:8px;" data-act="open-app" data-app="photos" title="Открыть галерею">
            ${lastPhoto ? I.photoCanvasSvg(lastPhoto) : '🖼'}
          </button>
        </div>
      </div>`;
  }

  // ==================== PHOTOS / GALLERY (LANDSCAPE) ====================
  function renderPhotos(app) {
    const tab = app.ui.photoTab || 'all';
    const photos = app.state.photos || [];
    const filtered = tab === 'fav' ? photos.filter(p => p.favorite) : photos;
    const selectedId = app.ui.selectedPhotoId;
    const selected = photos.find(p => p.id === selectedId);

    if (selected) {
      return `
        <div class="app-view" style="padding-left:26px;">
          ${header(esc(selected.title), { sub: `${esc(selected.lotName)} · ${esc(selected.dateLabel)}` })}
          <div class="gallery-viewer">
            <div style="border-radius:14px;overflow:hidden;border:1px solid rgba(255,255,255,0.16);background:#090f1f;display:flex;align-items:center;justify-content:center;">
              ${selected.imageUrl ? `<img src="${selected.imageUrl}" alt="" style="max-width:100%;max-height:100%;object-fit:contain;display:block;" />` : I.photoCanvasSvg(selected)}
            </div>
            <div style="display:flex;flex-direction:column;gap:6px;overflow-y:auto;">
              <div class="card" style="font-size:11px;line-height:1.4;">
                <div><b>Участок:</b> ${esc(selected.lotName)}</div>
                <div><b>Время:</b> ${esc(selected.dateLabel)}</div>
                <div><b>Участники:</b> ${esc((selected.participants || []).join(', '))}</div>
                <div style="margin-top:4px;color:var(--text-dim);">${esc(selected.caption || '')}</div>
              </div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:5px;">
                <button class="btn btn-sm" data-act="photo-act" data-id="${selected.id}" data-op="profile">В профиль</button>
                <button class="btn btn-sm" data-act="photo-act" data-id="${selected.id}" data-op="send">Отправить</button>
                <button class="btn btn-sm" data-act="photo-act" data-id="${selected.id}" data-op="feed">В ленту</button>
                <button class="btn btn-sm btn-primary" data-act="photo-act" data-id="${selected.id}" data-op="memory">В память</button>
                <button class="btn btn-sm" data-act="photo-act" data-id="${selected.id}" data-op="favorite">${selected.favorite ? '★ В избранном' : '☆ В избранное'}</button>
                <button class="btn btn-sm btn-danger" data-act="photo-act" data-id="${selected.id}" data-op="delete">Удалить</button>
              </div>
            </div>
          </div>
        </div>`;
    }

    return `
      <div class="app-view" style="padding-left:26px;">
        ${header('Фото · Галерея', {
          sub: `${photos.length} снимков`,
          extraHtml: `<button class="btn btn-sm btn-primary" data-act="open-app" data-app="camera">Камера</button>`
        })}
        <div class="app-body" style="padding:8px 12px;">
          <div class="tabs-row">
            <button class="tab-btn ${tab==='all'?'active':''}" data-act="photo-tab" data-val="all">Все фото</button>
            <button class="tab-btn ${tab==='fav'?'active':''}" data-act="photo-tab" data-val="fav">Избранное</button>
            <button class="tab-btn ${tab==='lots'?'active':''}" data-act="photo-tab" data-val="lots">По участкам</button>
            <button class="tab-btn ${tab==='dates'?'active':''}" data-act="photo-tab" data-val="dates">По датам</button>
          </div>
          ${filtered.length ? `
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;">
              ${filtered.map(p => `
                <div class="card card-click" style="padding:5px;" data-act="open-photo" data-id="${p.id}">
                  <div style="height:74px;border-radius:9px;overflow:hidden;margin-bottom:4px;">${I.photoCanvasSvg(p)}</div>
                  <div style="font-size:10.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${p.favorite ? '★ ' : ''}${esc(p.title)}</div>
                  <div style="font-size:9.5px;color:var(--text-dim);">${esc(p.dateLabel)}</div>
                </div>`).join('')}
            </div>` : `
            <div class="card" style="text-align:center;color:var(--text-dim);padding:24px;">
              <div style="font-size:24px;margin-bottom:6px;">📷</div>
              <div style="font-weight:600;color:#fff;margin-bottom:4px;">Галерея пока пуста</div>
              <div style="font-size:11.5px;margin-bottom:10px;">Откройте Камеру, наведите видоискатель на сцену или сима и нажмите спуск.</div>
              <button class="btn btn-sm btn-primary" data-act="open-app" data-app="camera">Открыть видоискатель</button>
            </div>`}
        </div>
      </div>`;
  }

  // ==================== CITY FEED (DEMO) ====================
  function renderFeed(app) {
    const tab = app.ui.feedTab || 'for_you';
    const sub = app.ui.feedSub || 'list';
    const posts = app.state.socialPosts || [];

    if (sub === 'composer') {
      return `
        ${statusBar(app)}
        <div class="app-view">
          ${header('Новый пост', { sub: 'Публикация в Городскую ленту' })}
          <div class="app-body">
            <span class="live-pill">● Соседи отреагируют комментариями</span>
            <textarea class="sp-textarea" id="feed-post-text" rows="5" placeholder="Чем хочется поделиться с городом?">${esc(app.ui.feedDraft || '')}</textarea>
            <div style="display:flex;gap:8px;">
              <button class="btn" style="flex:1;" data-act="feed-save-draft">В черновик</button>
              <button class="btn btn-primary" style="flex:1.4;" data-act="feed-publish">Опубликовать</button>
            </div>
          </div>
        </div>`;
    }

    if (sub === 'profile') {
      const sim = app.state.game.activeSim;
      return `
        ${statusBar(app)}
        <div class="app-view">
          ${header('Профиль в ленте', { sub: esc(app.state.game.lot.name) })}
          <div class="app-body">
            <div style="height:74px;border-radius:14px;background:linear-gradient(135deg,#254184,#6a3d9a,#e3745b);position:relative;margin-bottom:24px;">
              <div class="avatar lg" style="position:absolute;bottom:-22px;left:12px;border:3px solid #0e1629;">${I.avatarSvg(sim.name, sim.accent, sim.id)}</div>
            </div>
            <div style="font-size:15px;font-weight:700;">${esc(sim.name)}</div>
            <div style="font-size:11px;color:var(--text-dim);">@simpulse.live · ${esc(app.state.game.lot.name)}</div>
            <div class="card" style="font-size:11.5px;color:var(--text-dim);">${esc(sim.bio)}</div>
          </div>
        </div>`;
    }

    if (sub === 'story' && app.ui.activeStorySimId) {
      const c = (app.state.game.contacts || []).find(x => x.id === app.ui.activeStorySimId) || { id: 'demo', name: 'Елена Соколова', mood: 'Счастье', accent: '#ec6b8a' };
      const caption = c.activity
        ? `Прямо сейчас: ${c.activity}. Настроение — ${c.mood || 'отличное'}! ✨`
        : `Отличный момент в ${app.state.game.lot.name || 'городе'} · Настроение: ${c.mood || 'Счастье'} ✨`;
      return `
        <div class="story-viewer" style="background:linear-gradient(160deg,${c.accent || '#3b82f6'}55,#0a1226 70%);">
          <div>
            <div class="story-progress"><span></span></div>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-top:10px;">
              <div style="display:flex;align-items:center;gap:8px;">
                <div class="avatar sm">${I.avatarSvg(c.name, c.accent, c.id)}</div>
                <div>
                  <div style="font-size:12px;font-weight:700;">${esc(c.name)}</div>
                  <div style="font-size:10px;color:rgba(255,255,255,0.72);">${c.onLot ? 'На вашем участке' : 'В городе'} · Сейчас</div>
                </div>
              </div>
              <button class="icon-btn" data-act="feed-sub" data-val="list">${I.NAV.close}</button>
            </div>
          </div>
          <div style="text-align:center;padding:14px;">
            <div class="avatar xl" style="margin:0 auto 12px;width:82px;height:82px;border:2px solid rgba(255,255,255,0.4);">${I.avatarSvg(c.name, c.accent, c.id)}</div>
            <div style="font-size:14px;font-weight:600;line-height:1.45;text-shadow:0 2px 10px rgba(0,0,0,0.6);">${esc(caption)}</div>
          </div>
          <div style="display:flex;gap:6px;">
            <button class="btn btn-primary" style="flex:1;" data-act="start-dm" data-sim="${esc(c.id)}">💬 Ответить в ЛС</button>
            <button class="btn" data-act="feed-sub" data-val="list">Закрыть</button>
          </div>
        </div>`;
    }

    if (sub === 'comments' && app.ui.feedPostId) {
      const post = posts.find(p => p.id === app.ui.feedPostId);
      if (!post) { app.ui.feedSub = 'list'; }
      else {
        return `
          ${statusBar(app)}
          <div class="app-view">
            ${header('Комментарии', { sub: esc(post.author) })}
            <div class="app-body">
              <div class="card">
                <div style="font-weight:700;font-size:12px;margin-bottom:3px;">${esc(post.author)} · <span style="color:var(--text-dim);font-weight:400;">${esc(post.time)}</span></div>
                <div style="font-size:12px;line-height:1.4;">${esc(post.text)}</div>
              </div>
              <div style="font-size:11px;color:var(--text-dim);margin-top:2px;">Комментарии (${(post.comments || []).length}):</div>
              ${(post.comments || []).map(cm => `
                <div class="card" style="padding:8px 10px;">
                  <div style="font-size:11px;font-weight:700;color:#9ec5ff;">${esc(cm.author)}</div>
                  <div style="font-size:12px;margin-top:2px;">${esc(cm.text)}</div>
                </div>`).join('') || '<div class="card" style="color:var(--text-dim);text-align:center;">Пока нет комментариев</div>'}
            </div>
            <div class="chat-composer">
              <textarea id="feed-comment-input" rows="1" placeholder="Написать комментарий..."></textarea>
              <button class="icon-btn" style="background:linear-gradient(135deg,#4b8dff,#7360ff);" data-act="feed-send-comment" data-id="${esc(post.id)}">${I.NAV.send}</button>
            </div>
          </div>`;
      }
    }

    if (sub === 'trends' || sub === 'notifs' || sub === 'dm') {
      const titles = { trends: 'Тренды города', notifs: 'Уведомления ленты', dm: 'Личные сообщения' };
      const trends = app.state.feedTrends || [];
      const notifs = app.state.feedNotifications || [];
      return `
        ${statusBar(app)}
        <div class="app-view">
          ${header(titles[sub], { sub: app.state.backend && app.state.backend.connected ? 'Живые данные сервера' : 'Локальные данные' })}
          <div class="app-body">
            ${sub === 'trends' ? trends.map(tr => `
              <div class="list-row">
                <div class="row-main"><div class="row-title">${esc(tr.tag)}</div><div class="row-sub">Обсуждают в городе</div></div>
                <span class="live-pill">${tr.count}</span>
              </div>`).join('') : ''}
            ${sub === 'notifs' ? (notifs.length ? notifs.map(n => `
              <div class="card">
                <div style="font-size:12px;"><b>${esc(n.actor)}</b> ${esc(n.text)}</div>
                <div style="font-size:10px;color:var(--text-dim);margin-top:3px;">${esc(n.time)}</div>
              </div>`).join('') : '<div class="card" style="color:var(--text-dim);">Пока нет новых уведомлений — опубликуйте пост, и соседи отреагируют!</div>') : ''}
            ${sub === 'dm' ? `<div class="card" style="text-align:center;color:var(--text-dim);">Личные переписки синхронизированы с приложением «Сообщения».<div style="margin-top:8px;"><button class="btn btn-primary btn-sm" data-act="open-app" data-app="messages">Открыть сообщения</button></div></div>` : ''}
          </div>
        </div>`;
    }

    const visible = tab === 'for_you' ? posts : posts.filter(p => p.tab === tab);
    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header('Городская лента', {
          sub: app.state.backend && app.state.backend.connected ? 'Живая сеть симов' : 'Локальная лента',
          extraHtml: `<button class="icon-btn" data-act="feed-gen-post" title="Сгенерировать пост от соседа (AI)">✨</button><button class="icon-btn" data-act="feed-sub" data-val="profile" title="Профиль">👤</button>`
        })}
        <div class="app-body">
          <div class="tabs-row">
            <button class="tab-btn ${tab==='for_you'?'active':''}" data-act="feed-tab" data-val="for_you">Для вас</button>
            <button class="tab-btn ${tab==='friends'?'active':''}" data-act="feed-tab" data-val="friends">Друзья</button>
            <button class="tab-btn ${tab==='other_worlds'?'active':''}" data-act="feed-tab" data-val="other_worlds">Города</button>
          </div>
          <div class="stories-strip">
            ${(app.state.game.contacts || []).slice(0, 7).map(c => `
              <button class="story-item" data-act="feed-open-story" data-sim="${esc(c.id)}">
                <span class="story-ring"><span class="story-ring-inner">${I.avatarSvg(c.name, c.accent, c.id)}</span></span>
                <span class="story-name">${esc(c.firstName || c.name)}</span>
              </button>`).join('')}
          </div>
          <div style="display:flex;gap:5px;">
            <button class="btn btn-sm" data-act="feed-sub" data-val="trends">🔥 Тренды</button>
            <button class="btn btn-sm" data-act="feed-sub" data-val="notifs">🔔 Уведомл.</button>
            <button class="btn btn-sm" data-act="feed-sub" data-val="dm">✉ ЛС</button>
          </div>
          ${visible.map(p => `
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">
                <div><b style="font-size:12px;">${esc(p.author)}</b> <span style="font-size:10px;color:var(--text-dim);">${esc(p.time)}</span></div>
                <span class="${app.state.backend && app.state.backend.connected ? 'live-pill' : 'demo-pill'}">${app.state.backend && app.state.backend.connected ? 'Живой' : 'Локально'}</span>
              </div>
              <div style="font-size:12px;line-height:1.4;margin-bottom:7px;">${esc(p.text)}</div>
              ${p.imageUrl ? `<div style="height:110px;border-radius:10px;overflow:hidden;margin-bottom:7px;"><img src="${esc(p.imageUrl)}" style="width:100%;height:100%;object-fit:cover;display:block;"/></div>` : ''}
              <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;color:var(--text-dim);gap:4px;">
                <div style="display:flex;gap:5px;">
                  <button class="btn btn-sm" style="padding:3px 8px;" data-act="feed-like" data-id="${esc(p.id)}">${p.liked ? '❤️' : '🤍'} ${p.likes}</button>
                  <button class="btn btn-sm" style="padding:3px 8px;" data-act="feed-open-comments" data-id="${esc(p.id)}">💬 ${(p.comments || []).length}</button>
                </div>
                <span style="font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:110px;">${esc(p.lot)}</span>
              </div>
            </div>`).join('')}
        </div>
        <div style="padding:6px 12px 2px;display:flex;justify-content:center;">
          <button class="btn btn-primary" style="width:100%;" data-act="feed-sub" data-val="composer">+ Создать пост</button>
        </div>
      </div>`;
  }

  // ==================== SIMBANK (REAL HOUSEHOLD FUNDS ONLY) ====================
  function renderBank(app) {
    const tab = (app.ui.bankTab === 'summary' || app.ui.bankTab === 'transfer') ? app.ui.bankTab : 'transfer';
    const bank = app.state.bank || { transactions: [] };
    const liveFunds = Number((app.state.game.activeSim && app.state.game.activeSim.funds) || 0);
    const filter = app.ui.bankFilter || 'all';
    const txs = (bank.transactions || []).filter(t => !t.isDemo && (filter === 'all' || t.type === filter));
    const acquaintances = (app.state.game.contacts || []).filter(c => c.isAcquaintance === true);
    const preselectedId = app.ui.bankRecipientId || (acquaintances[0] ? acquaintances[0].id : '');
    const busy = !!app.ui.bankTransferBusy;

    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header('СимБанк', { sub: 'Реальный бюджет семьи The Sims 4' })}
        <div class="app-body">
          <div class="card" style="background:linear-gradient(135deg,#0b5345,#154360);">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span style="font-size:11px;color:rgba(255,255,255,0.82);">Бюджет семьи</span>
              <span class="live-pill">● The Sims 4</span>
            </div>
            <div style="font-size:24px;font-weight:800;margin:4px 0 2px;">§ ${liveFunds.toLocaleString('ru-RU')}</div>
            <div style="font-size:10.5px;color:rgba(220,240,255,0.76);">Переводы списываются из бюджета семьи и зачисляются знакомому симу.</div>
          </div>
          <div class="tabs-row">
            <button class="tab-btn ${tab==='transfer'?'active':''}" data-act="bank-tab" data-val="transfer">Перевод</button>
            <button class="tab-btn ${tab==='summary'?'active':''}" data-act="bank-tab" data-val="summary">История (${txs.length})</button>
          </div>
          ${tab === 'transfer' ? `
            <div class="card" style="display:flex;flex-direction:column;gap:8px;">
              <div style="font-size:12px;font-weight:600;">Перевод знакомому симу</div>
              ${acquaintances.length ? `
                <select class="sp-input" id="bank-recipient" ${busy ? 'disabled' : ''}>
                  ${acquaintances.map(c => `<option value="${esc(c.id)}|${esc(c.name)}" ${String(c.id) === String(preselectedId) ? 'selected' : ''}>${esc(c.name)}${typeof c.friendship === 'number' ? ` (дружба ${c.friendship})` : ''}</option>`).join('')}
                </select>
                <input class="sp-input" id="bank-amount" type="number" value="${esc(app.ui.bankAmountDraft || '250')}" min="1" max="${Math.max(1, liveFunds)}" placeholder="Сумма §" ${busy ? 'disabled' : ''} />
                <button class="btn btn-primary" id="bank-send-btn" data-act="bank-send" ${busy || liveFunds < 1 ? 'disabled' : ''}>${busy ? 'Выполняем перевод…' : 'Перевести из бюджета'}</button>
              ` : `
                <div style="font-size:11.5px;color:var(--text-dim);line-height:1.45;">
                  Нет знакомых симов для перевода. Познакомьтесь с персонажем в The Sims 4, чтобы он появился в списке получателей.
                </div>
              `}
            </div>` : ''}
          ${tab === 'summary' ? `
            <div style="display:flex;gap:5px;">
              <button class="btn btn-sm ${filter==='all'?'btn-primary':''}" data-act="bank-filter" data-val="all">Все</button>
              <button class="btn btn-sm ${filter==='out'?'btn-primary':''}" data-act="bank-filter" data-val="out">Списания</button>
              <button class="btn btn-sm ${filter==='in'?'btn-primary':''}" data-act="bank-filter" data-val="in">Поступления</button>
            </div>
            ${txs.length ? txs.map(t => `
              <div class="list-row">
                <div class="row-main">
                  <div class="row-title">${esc(t.title)}</div>
                  <div class="row-sub">${esc(t.person)} · ${esc(t.date)}</div>
                </div>
                <b style="color:${t.amount >= 0 ? '#3ddc97' : '#ff8a9b'};">${t.amount >= 0 ? '+' : ''}§${t.amount}</b>
              </div>`).join('') : `
              <div class="card" style="text-align:center;color:var(--text-dim);padding:18px;font-size:11.5px;">
                История операций пуста. Выполненные переводы появятся здесь.
              </div>`}` : ''}
        </div>
      </div>`;
  }

  // ==================== CATEGORIES & REAL SHORTCUTS ====================
  function renderCategoryStub(app, id) {
    const sim = app.state.game.activeSim || {};
    const lot = app.state.game.lot || {};
    const clk = app.state.game.clock || {};
    const meta = {
      social: {
        title: 'Социальное',
        sub: 'Общение и встречи',
        items: [
          { label: '💬 Круговое меню сима на участке', act: 'open-sim-radial-first' },
          { label: '👥 Создать групповой чат', act: 'open-new-group' },
          { label: '🌐 Открыть Городскую ленту', act: 'open-app', app: 'feed' },
          { label: '🧠 Карта связей и память', act: 'open-profile-active' },
        ],
      },
      business: {
        title: 'Бизнес и карьера',
        sub: sim.career || 'Свободный график',
        items: [
          { label: '💼 Текущая карьера: ' + (sim.career || 'Безработный'), act: 'stub-toast', msg: 'Карьера: ' + (sim.career || 'Безработный') },
          { label: '💰 Бюджет семьи: § ' + Number(sim.funds || 0).toLocaleString('ru-RU'), act: 'open-app', app: 'bank' },
          { label: '📅 Активные обещания и планы', act: 'open-profile-active' },
        ],
      },
      travel: {
        title: 'Поездки и мир',
        sub: lot.world || 'Город',
        items: [
          { label: '📍 Текущий участок: ' + (lot.name || 'Участок'), act: 'stub-toast', msg: 'Вы находитесь в ' + (lot.name || 'городе') },
          { label: '📞 Позвать друга в чат', act: 'open-app', app: 'contacts' },
          { label: '📸 Снять кадр этого места', act: 'open-app', app: 'camera' },
        ],
      },
      home_cat: {
        title: 'Дом и участок',
        sub: lot.name || 'Участок',
        items: [
          { label: '🏡 Заметки участка и семьи', act: 'open-profile-world' },
          { label: '💳 Счета и переводы (СимБанк)', act: 'open-app', app: 'bank' },
          { label: '⏱ Напоминания и таймеры', act: 'open-app', app: 'timers' },
        ],
      },
      fun: {
        title: 'Развлечения',
        sub: 'События и досуг',
        items: [
          { label: '✨ Сюжетный момент (AI)', act: 'open-profile-story' },
          { label: '🗣 Запустить диалог NPC↔NPC', act: 'autonomy-trigger', kind: 'npc_banter' },
          { label: '🌐 Посмотреть сторис друзей', act: 'open-app', app: 'feed' },
        ],
      },
      map: {
        title: 'Карта миров',
        sub: lot.world || 'Виллоу Крик',
        items: [
          { label: '🗺 Текущий мир: ' + (lot.world || 'Виллоу Крик'), act: 'stub-toast', msg: 'Нажмите клавишу M в игре, чтобы открыть карту миров The Sims 4.' },
          { label: '📍 Текущий участок: ' + (lot.name || 'Участок'), act: 'stub-toast', msg: 'Рядом на участке: ' + ((lot.nearbySims || []).join(', ') || 'никого') },
        ],
      },
      calendar: {
        title: 'Календарь и планы',
        sub: (clk.dayFull || 'День') + ' · ' + (clk.timeStr || ''),
        items: [
          { label: '📅 Сегодня: ' + (clk.dayFull || 'День') + ', ' + (clk.timeStr || ''), act: 'stub-toast', msg: 'Активных обещаний: ' + ((app.state.promises || []).filter(p => p.status === 'pending').length) },
          { label: '⏱ Открыть таймеры и напоминания', act: 'open-app', app: 'timers' },
          { label: '📖 Открыть дневник событий', act: 'open-profile-diary' },
        ],
      },
      classic_phone: {
        title: 'Обычный телефон',
        sub: 'Штатный телефон The Sims 4',
        items: [
          { label: '📱 Временно скрыть SimPulse (8 сек) для штатного телефона', act: 'reveal-native-phone' },
        ],
      },
    }[id] || { title: 'Раздел', sub: 'SimPulse', items: [] };

    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header(meta.title, { sub: meta.sub })}
        <div class="app-body">
          ${meta.items.map(it => `
            <div class="list-row" data-act="${it.act}" ${it.app ? `data-app="${it.app}"` : ''} ${it.kind ? `data-kind="${it.kind}"` : ''} ${it.msg ? `data-msg="${esc(it.msg)}"` : ''}>
              <div class="row-main"><div class="row-title">${esc(it.label)}</div></div>
              <span style="color:var(--text-dim);">›</span>
            </div>`).join('')}
        </div>
      </div>`;
  }

  // ==================== ROOMS & CO-OP (LIVE SQLITE + WS) ====================
  function renderRooms(app) {
    const rooms = app.state.rooms || [];
    const activeId = app.ui.activeRoomId;
    const activeRoom = activeId ? rooms.find(r => r.id === activeId) : null;

    if (activeRoom) {
      const msgs = activeRoom.messages || [];
      return `
        ${statusBar(app)}
        <div class="app-view">
          ${header(esc(activeRoom.name), {
            sub: `${(activeRoom.members || []).length} уч. · ${esc(activeRoom.topic)}`,
            extraHtml: `<button class="btn btn-sm" data-act="room-leave">Выйти</button>`
          })}
          <div class="chat-messages">
            ${msgs.length ? msgs.map(m => `
              <div class="msg-wrap ${m.author === app.state.game.activeSim.name ? 'me' : 'other'}">
                <div class="msg-author">${esc(m.author)}</div>
                <div class="msg-bubble">${esc(m.text)}</div>
              </div>`).join('') : '<div class="card" style="text-align:center;color:var(--text-dim);">Напишите первое сообщение в комнату!</div>'}
          </div>
          <div class="chat-composer">
            <textarea id="room-msg-input" rows="1" placeholder="Сообщение в комнату..."></textarea>
            <button class="icon-btn" style="background:linear-gradient(135deg,#4b8dff,#7360ff);" data-act="room-send" data-id="${esc(activeRoom.id)}">${I.NAV.send}</button>
          </div>
        </div>`;
    }

    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header('Комнаты и кооператив', { sub: app.state.backend && app.state.backend.connected ? 'Онлайн · Сервер' : 'Локальные комнаты' })}
        <div class="app-body">
          <div class="card" style="display:flex;flex-direction:column;gap:6px;">
            <input class="sp-input" id="room-name-input" placeholder="Название комнаты..." />
            <input class="sp-input" id="room-topic-input" placeholder="Тема встречи..." />
            <button class="btn btn-primary btn-sm" data-act="room-create">+ Создать комнату</button>
          </div>
          ${rooms.length ? rooms.map(r => `
            <div class="card card-click" data-act="room-open" data-id="${esc(r.id)}">
              <div style="display:flex;justify-content:space-between;align-items:center;"><b>${esc(r.name)}</b><span class="live-pill">Войти ›</span></div>
              <div style="font-size:11px;color:var(--text-dim);margin-top:3px;">${esc(r.topic)}</div>
              <div style="font-size:10.5px;color:#9ec5ff;margin-top:5px;">Участники: ${esc((r.members || []).join(', '))}</div>
            </div>`).join('') : '<div class="card" style="text-align:center;color:var(--text-dim);">Пока нет комнат</div>'}
        </div>
      </div>`;
  }

  // ==================== TIMERS (LIVE COUNTDOWN) ====================
  function renderTimers(app) {
    const timers = app.state.timers || [];
    const fmt = (sec) => {
      const s = Math.max(0, parseInt(sec || 0, 10));
      const m = Math.floor(s / 60);
      const r = s % 60;
      return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
    };
    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header('Таймеры', { sub: 'Активный обратный отсчёт' })}
        <div class="app-body">
          <div class="card" style="display:flex;flex-direction:column;gap:6px;">
            <input class="sp-input" id="timer-title-input" placeholder="Название напоминания..." />
            <div style="display:flex;gap:6px;">
              <input class="sp-input" id="timer-min-input" type="number" value="5" min="1" style="width:82px;" />
              <button class="btn btn-primary btn-sm" style="flex:1;" data-act="timer-create">+ Запустить</button>
            </div>
          </div>
          ${timers.map(t => `
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <b>${esc(t.title)}</b>
                <span class="live-pill">${fmt(t.remainingSec !== undefined ? t.remainingSec : (t.minutes || 1) * 60)}</span>
              </div>
              <div style="font-size:11px;color:var(--text-dim);margin-top:4px;">${esc(t.notifyText || '')}</div>
            </div>`).join('')}
        </div>
      </div>`;
  }

  // ==================== PHONE SETTINGS ====================
  function renderPhoneSettings(app) {
    const s = app.state.settings || {};
    const themes = [
      { id: 'auto',     label: 'Живой день', c: '#4d9de0' },
      { id: 'midnight', label: 'Сумерки',    c: '#162b5c' },
      { id: 'aurora',   label: 'Сияние',     c: '#0f3d56' },
      { id: 'sunset',   label: 'Закат',      c: '#6e3463' },
      { id: 'slate',    label: 'Графит',     c: '#1e293b' },
    ];
    const cases = [
      { id: 'titanium', label: 'Титан',   c: '#9aa5b8' },
      { id: 'obsidian', label: 'Обсидиан',c: '#252a35' },
      { id: 'sage',     label: 'Шалфей',  c: '#729789' },
      { id: 'cobalt',   label: 'Кобальт', c: '#3d63b0' },
    ];
    return `
      ${statusBar(app)}
      <div class="app-view">
        ${header('Настройки телефона', { sub: 'Оформление, анимации и звук' })}
        <div class="app-body">
          <div class="card">
            <div class="toggle-row">
              <div><div style="font-weight:600;">Анимации</div><div style="font-size:10.5px;color:var(--text-dim);">Плавные переходы и поворот</div></div>
              <button class="switch ${s.animations ? 'on' : ''}" data-act="toggle-setting" data-key="animations"></button>
            </div>
          </div>
          <div class="card">
            <div style="font-weight:600;margin-bottom:6px;">Обои и тема</div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
              ${themes.map(t => `<button class="btn btn-sm ${s.phoneTheme===t.id?'btn-primary':''}" data-act="set-setting" data-key="phoneTheme" data-val="${t.id}"><span style="width:10px;height:10px;border-radius:50%;background:${t.c};display:inline-block;"></span>${t.label}</button>`).join('')}
            </div>
            <div style="font-weight:600;margin:10px 0 6px;">Чехол и корпус</div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
              ${cases.map(c => `<button class="btn btn-sm ${s.phoneCase===c.id?'btn-primary':''}" data-act="set-setting" data-key="phoneCase" data-val="${c.id}"><span style="width:10px;height:10px;border-radius:50%;background:${c.c};display:inline-block;"></span>${c.label}</button>`).join('')}
            </div>
          </div>
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;"><b>Звуки интерфейса</b><span class="live-pill">● Работает</span></div>
            <div class="toggle-row"><span>Звуки и рингтон</span><button class="switch ${s.soundEnabled ? 'on' : ''}" data-act="toggle-setting" data-key="soundEnabled"></button></div>
            <div style="font-size:11px;color:var(--text-dim);">Мелодия звонка: ${esc(s.ringtone || 'Сумеречный перезвон')}</div>
            <div style="font-size:11px;color:var(--text-dim);margin-top:2px;">Звук сообщения: ${esc(s.msgTone || 'Мягкий импульс')}</div>
          </div>
          <button class="btn btn-primary" data-act="trigger-incoming-call">📞 Позвонить от сима</button>
        </div>
      </div>`;
  }

  function renderIncomingCall(caller, activeCall) {
    const c = caller || { name: 'Елена Соколова', accent: '#ec6b8a' };
    if (activeCall) {
      const status = activeCall.status || 'connecting';
      const msgs = activeCall.lines || [];

      if (status === 'connecting') {
        return `
          <div style="width:100%;text-align:center;">
            <div class="call-status-pill connecting" style="margin-bottom:10px;">◌ Соединение…</div>
            <div class="avatar xl" style="margin:0 auto 12px;width:82px;height:82px;border:2px solid #5b9bff;">${I.avatarSvg(c.name, c.accent, c.id)}</div>
            <div style="font-size:18px;font-weight:700;">${esc(c.name)}</div>
            <div style="font-size:11.5px;color:var(--text-dim);margin-top:6px;">${esc(activeCall.statusText || 'Ожидание начала звонка в игре…')}</div>
          </div>
          <div style="width:100%;display:flex;flex-direction:column;gap:8px;">
            <button class="btn btn-danger" style="width:100%;" data-act="call-hangup">Отменить звонок</button>
          </div>`;
      }

      if (status === 'failed' || status === 'ended') {
        const isFail = status === 'failed';
        return `
          <div style="width:100%;text-align:center;">
            <div class="call-status-pill ${isFail ? 'failed' : 'ended'}" style="margin-bottom:10px;">${isFail ? '✕ Звонок не начался' : '● Звонок завершён'}</div>
            <div class="avatar lg" style="margin:0 auto 8px;opacity:0.85;">${I.avatarSvg(c.name, c.accent, c.id)}</div>
            <div style="font-size:16px;font-weight:700;">${esc(c.name)}</div>
            <div style="font-size:11.5px;color:${isFail ? '#ffb3be' : 'var(--text-dim)'};margin-top:6px;">${esc(activeCall.statusText || (isFail ? 'Действие звонка не стартовало или было отменено.' : 'Разговор по телефону завершён.'))}</div>
          </div>
          <div style="width:100%;flex:1;overflow-y:auto;margin:10px 0;display:flex;flex-direction:column;gap:6px;">
            ${msgs.map(m => `<div class="card" style="padding:7px 9px;font-size:11.5px;text-align:left;opacity:0.85;"><b>${esc(m.who)}:</b> ${esc(m.text)}</div>`).join('')}
          </div>
          <div style="width:100%;">
            <button class="btn btn-primary" style="width:100%;" data-act="call-close-ended">Закрыть</button>
          </div>`;
      }

      return `
        <div style="width:100%;text-align:center;">
          <div class="live-pill" style="margin-bottom:8px;">● Идёт разговор · <span id="call-timer-text">${esc(activeCall.timerStr || '00:00')}</span></div>
          <div class="avatar lg" style="margin:0 auto 8px;border:2px solid #3ddc97;">${I.avatarSvg(c.name, c.accent, c.id)}</div>
          <div style="font-size:16px;font-weight:700;">${esc(c.name)}</div>
        </div>
        <div style="width:100%;flex:1;overflow-y:auto;margin:10px 0;display:flex;flex-direction:column;gap:6px;">
          ${msgs.map(m => `<div class="card" style="padding:7px 9px;font-size:11.5px;text-align:left;"><b>${esc(m.who)}:</b> ${esc(m.text)}</div>`).join('')}
        </div>
        <div style="width:100%;display:flex;flex-direction:column;gap:6px;">
          <div style="display:flex;gap:5px;">
            <input class="sp-input" id="call-reply-input" placeholder="Сказать в трубку..." />
            <button class="btn btn-primary btn-sm" data-act="call-say">${I.NAV.send}</button>
          </div>
          <button class="btn btn-danger" style="width:100%;" data-act="call-hangup">Завершить звонок</button>
        </div>`;
    }
    return `
      <div style="text-align:center;">
        <div class="live-pill" style="margin-bottom:10px;">● Входящий вызов</div>
        <div class="avatar xl" style="margin:0 auto 12px;width:88px;height:88px;box-shadow:0 0 32px rgba(91,155,255,0.45);">${I.avatarSvg(c.name, c.accent, c.id)}</div>
        <div style="font-size:20px;font-weight:700;">${esc(c.name)}</div>
        <div style="font-size:12px;color:var(--text-dim);margin-top:4px;">SimPulse Аудиовызов…</div>
      </div>
      <div style="display:flex;gap:28px;align-items:center;">
        <button class="btn" style="width:60px;height:60px;border-radius:50%;background:#ef4444;border:none;font-size:22px;" data-act="call-decline" title="Отклонить">✕</button>
        <button class="btn" style="width:60px;height:60px;border-radius:50%;background:#22c55e;border:none;font-size:22px;" data-act="call-accept" title="Принять">📞</button>
      </div>`;
  }

  return {
    renderLock,
    renderHome,
    renderMore,
    renderMessagesInbox,
    renderChatMessagesHtml,
    renderChatThread,
    renderContacts,
    renderCamera,
    renderPhotos,
    renderFeed,
    renderBank,
    renderCategoryStub,
    renderRooms,
    renderTimers,
    renderPhoneSettings,
    renderIncomingCall,
  };
})();
