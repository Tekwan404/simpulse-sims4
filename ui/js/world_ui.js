// World-level UI: Compact Sim Menu, "Сказать" Editor, Speech Bubbles, Profile/Relationships/Memory Window, Bottom-Right Mod Settings Panel
window.SimPulseWorldUI = (function () {
  const I = window.SimPulseIcons;

  function esc(s) {
    return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // ==================== COMPACT SIM MENU ====================
  function renderSimMenu(app) {
    const sim = app.ui.simMenuTarget;
    if (!sim) return '';
    const preview = app.ui.simMenuPreview;
    const xPct = Math.max(18, Math.min(82, (sim.screenX || 0.5) * 100));
    const yPct = Math.max(24, Math.min(72, (sim.screenY || 0.44) * 100));

    if (preview) {
      return `
        <div class="sim-menu-ring hit-target" style="left:${xPct}%;top:${yPct}%;">
          <div class="sim-menu-center">
            <button class="icon-btn" data-act="sim-menu-preview-back">${I.NAV.back}</button>
            <div class="row-main">
              <div class="row-title">${esc(preview.title)}</div>
              <div class="row-sub">Превью действия · ${esc(sim.name)}</div>
            </div>
            <button class="icon-btn" data-act="sim-menu-close">${I.NAV.close}</button>
          </div>
          <div class="card" style="font-size:12px;line-height:1.45;color:var(--text-dim);margin-bottom:10px;">
            <div>${esc(preview.desc)}</div>
          </div>
          <button class="btn btn-primary" style="width:100%;" data-act="sim-menu-preview-back">Вернуться к меню</button>
        </div>`;
    }

    const liveSim = (app.state.game.contacts || []).find(c => c.id === sim.id) || sim;
    const distLabel = (typeof liveSim.distance === 'number') ? `${liveSim.distance.toFixed(1)} м` : '';
    const relLabel = liveSim.isAcquaintance ? '' : 'Незнакомец';
    const subMeta = [relLabel, distLabel].filter(Boolean).join(' · ');

    return `
      <div class="sim-radial-stage" style="left:${xPct}%;top:${yPct}%;">
        <div class="sim-radial-hub hit-target">
          <div class="avatar" style="width:48px;height:48px;">${I.avatarSvg(sim.name, sim.accent, sim.id)}</div>
          <div class="sim-radial-name">${esc(sim.firstName || sim.name)}</div>
          ${subMeta ? `<div style="font-size:var(--text-caption);color:rgba(190,220,255,0.8);line-height:1;">${esc(subMeta)}</div>` : ''}
          <button class="sim-radial-close hit-target" data-act="sim-menu-close" title="Закрыть">✕</button>
        </div>
        <button class="sim-petal primary hit-target" style="left:50%;top:11%;" data-act="sim-act-say">💬 Поговорить</button>
        <button class="sim-petal hit-target" style="left:82%;top:27%;" data-act="sim-act-group">👥 Группа</button>
        <button class="sim-petal hit-target" style="left:88%;top:53%;" data-act="open-profile-sim" data-sim="${esc(sim.id)}">🧠 Память</button>
        <button class="sim-petal hit-target" style="left:77%;top:79%;" data-act="sim-act-bring-closer" data-sim="${esc(sim.id)}">📍 Ближе</button>
        <button class="sim-petal hit-target" style="left:50%;top:90%;" data-act="sim-act-read-thoughts">✨ Мысли</button>
        <button class="sim-petal hit-target" style="left:23%;top:79%;" data-act="sim-act-topic" data-topic="Личные чувства и отношения">🎯 Тема</button>
        <button class="sim-petal hit-target" style="left:12%;top:53%;" data-act="sim-act-topic" data-topic="Планы на вечер и новости города">💭 Обсудить</button>
        <button class="sim-petal hit-target" style="left:18%;top:27%;" data-act="sim-native-menu" data-sim="${esc(sim.id)}" title="Открыть обычное меню игры">⚙ Игра</button>
      </div>`;
  }

  // ==================== "СКАЗАТЬ" MODAL ====================
  function renderSayModal(app) {
    const say = app.ui.sayModal;
    if (!say) return '';

    if (say.step === 'pick_group') {
      const contacts = app.state.game.contacts || [];
      const picked = say.targets.map(t => t.id);
      return `
        <div style="padding:14px 16px;border-bottom:1px solid rgba(255,255,255,0.1);display:flex;align-items:center;justify-content:space-between;">
          <div>
            <div style="font-size:15px;font-weight:700;">Групповой разговор на участке</div>
            <div style="font-size:11px;color:var(--text-dim);">Выберите участников (от 1 до 3)</div>
          </div>
          <button class="icon-btn" data-act="say-cancel">${I.NAV.close}</button>
        </div>
        <div style="padding:14px 16px;display:flex;flex-wrap:wrap;gap:10px;max-height:260px;overflow-y:auto;">
          ${contacts.map(c => {
            const on = picked.includes(c.id);
            return `
              <button class="card card-click" style="width:calc(50% - 5px);display:flex;align-items:center;gap:8px;border-color:${on ? '#5b9bff' : 'rgba(255,255,255,0.12)'};background:${on ? 'rgba(91,155,255,0.2)' : 'rgba(255,255,255,0.06)'};" data-act="say-toggle-target" data-sim="${esc(c.id)}">
                <div class="avatar sm">${I.avatarSvg(c.name, c.accent, c.id)}</div>
                <div style="text-align:left;min-width:0;flex:1;">
                  <div class="row-title">${esc(c.firstName || c.name)}</div>
                  <div class="row-sub">${on ? '✓ В группе' : 'Нажмите'}</div>
                </div>
              </button>`;
          }).join('')}
        </div>
        <div style="padding:12px 16px;border-top:1px solid rgba(255,255,255,0.1);display:flex;justify-content:flex-end;gap:8px;">
          <button class="btn" data-act="say-cancel">Отмена</button>
          <button class="btn btn-primary" data-act="say-next-editor" ${say.targets.length === 0 ? 'disabled' : ''}>Далее (${say.targets.length})</button>
        </div>`;
    }

    const names = say.targets.map(t => t.name).join(', ');
    const text = say.text || '';
    const curTone = say.tone || 'friendly';
    const primary = say.targets[0] || {};
    const livePrimary = (app.state.game.contacts || []).find(c => c.id === primary.id) || primary;
    const liveDist = (typeof livePrimary.distance === 'number') ? livePrimary.distance : null;
    const subHint = say.restoredDraft
      ? 'Черновик восстановлен · Enter — отправить, Shift+Enter — новая строка'
      : (liveDist !== null && liveDist > 5.0
        ? `Дистанция ${liveDist.toFixed(1)} м — сим подойдёт и начнёт разговор · Enter — отправить`
        : 'Игра на паузе · Enter — отправить, Shift+Enter — новая строка');
    const tones = [
      { id: 'friendly', label: '😊 Дружелюбно' },
      { id: 'flirty',   label: '💘 Флирт' },
      { id: 'funny',    label: '😄 Шуточно' },
      { id: 'serious',  label: '🧠 Серьёзно' },
      { id: 'conflict', label: '⚡ Конфликт' },
    ];
    return `
      <div style="padding:14px 16px;border-bottom:1px solid rgba(255,255,255,0.1);display:flex;align-items:center;justify-content:space-between;gap:10px;">
        <div style="display:flex;align-items:center;gap:10px;min-width:0;">
          <div class="avatar sm">${I.avatarSvg(primary.name, primary.accent, primary.id)}</div>
          <div style="min-width:0;">
            <div style="font-size:14px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">Поговорить: ${esc(names)}</div>
            <div style="font-size:var(--text-caption);color:var(--text-dim);">${esc(subHint)}</div>
          </div>
        </div>
        <button class="icon-btn" data-act="say-cancel">${I.NAV.close}</button>
      </div>
      <div style="padding:12px 16px 14px;">
        <div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:8px;">
          ${tones.map(t => `<button class="quick-chip ${curTone===t.id?'btn-primary':''}" data-act="say-tone" data-val="${t.id}">${t.label}</button>`).join('')}
        </div>
        <textarea id="say-textarea" class="sp-textarea" rows="4" maxlength="400" placeholder="Введите реплику для разговора на участке...">${esc(text)}</textarea>
        <div style="display:flex;justify-content:space-between;margin-top:6px;font-size:11px;color:var(--text-dim);">
          <span>Запишется в дневник («На участке»)</span>
          <span id="say-counter">${text.length} / 400</span>
        </div>
      </div>
      <div style="padding:10px 16px 14px;border-top:1px solid rgba(255,255,255,0.08);display:flex;justify-content:flex-end;gap:8px;">
        <button class="btn" data-act="say-cancel">Отмена</button>
        <button class="btn btn-primary" data-act="say-send">Отправить</button>
      </div>`;
  }

  // ==================== SPEECH BUBBLES OVER SIMS ====================
  function computeBubbleAnchor(app, b) {
    const active = app.state.game && app.state.game.activeSim;
    const contacts = (app.state.game && app.state.game.contacts) || [];
    let sim = null;
    if (b.isSelf || (active && String(active.id) === String(b.simId))) {
      sim = active;
    } else {
      sim = contacts.find(c => String(c.id) === String(b.simId));
    }
    const defX = b.isSelf ? 0.36 : 0.62;
    const defY = b.isSelf ? 0.44 : 0.40;
    const sx = (sim && typeof sim.screenX === 'number') ? sim.screenX : defX;
    const sy = (sim && typeof sim.screenY === 'number') ? sim.screenY : defY;
    return {
      leftPct: Math.max(12, Math.min(88, sx * 100)),
      topPct: Math.max(16, Math.min(76, sy * 100)),
      onScreen: sim ? (sim.onScreen !== false) : true,
    };
  }

  function renderSingleBubbleHtml(app, b, coords) {
    const opacity = (app.state.settings && app.state.settings.bubbleOpacity) || 0.94;
    const pos = coords || computeBubbleAnchor(app, b);
    const isSelf = !!b.isSelf;

    const actionLabels = {
      hug: '🤗 Обнимает',
      flirt: '💘 Флиртует',
      joke: '😄 Шутит',
      argue: '⚡ Спорит',
      compliment: '✨ Комплимент',
      come_closer: '📍 Подходит ближе',
    };
    const actConfirmed = (b.actionConfirmed !== false);
    const actTag = !isSelf && b.action && b.action !== 'none' && actionLabels[b.action] && actConfirmed
      ? ` · ${actionLabels[b.action]}`
      : (!isSelf && b.actionAttempted && b.actionConfirmed === false ? ' · ✕ Действие не выполнилось' : '');
    const fTag = !isSelf && b.friendshipDelta ? ` · ${b.friendshipDelta > 0 ? '💚+' : '💔'}${b.friendshipDelta}` : '';
    const rTag = !isSelf && b.romanceDelta ? ` · 💗${b.romanceDelta > 0 ? '+' : ''}${b.romanceDelta}` : '';
    const fups = (!isSelf && Array.isArray(b.followUps)) ? b.followUps.slice(0, 2) : [];
    const floatDelta = (!isSelf && (b.friendshipDelta || b.romanceDelta))
      ? `<div class="bubble-float-delta">${b.friendshipDelta ? (b.friendshipDelta > 0 ? '💚 +' + b.friendshipDelta + ' Дружба' : '💔 ' + b.friendshipDelta) : ''}${b.romanceDelta ? ' 💗 +' + b.romanceDelta : ''}</div>`
      : '';
    const shownText = (b._typedText !== undefined) ? b._typedText : b.text;

    return `
      <div class="speech-bubble ${isSelf ? 'self-bubble' : ''} hit-target" data-bubble-id="${esc(b.id)}" data-sim-id="${esc(b.simId)}" data-emotion="${esc(b.emotion || 'happy')}" style="left:${pos.leftPct.toFixed(2)}%;top:${pos.topPct.toFixed(2)}%;opacity:${opacity};">
        ${floatDelta}
        <div class="bubble-speaker-pill">${esc(b.simName)}${actTag}${fTag}${rTag}</div>
        <div class="bubble-body">
          <div class="bubble-text-content" data-bubble-id="${esc(b.id)}">${esc(shownText)}</div>
          <div class="bubble-actions">
            ${fups.map(f => `<button class="quick-chip" data-act="bubble-followup" data-sim="${esc(b.simId)}" data-text="${esc(f)}">${esc(f)}</button>`).join('')}
            ${!isSelf ? `<button class="quick-chip" data-act="bubble-continue" data-sim="${esc(b.simId)}">Ответить</button>` : ''}
            <button class="quick-chip" data-act="bubble-dismiss" data-id="${esc(b.id)}">✕</button>
          </div>
          <div class="bubble-tail"></div>
        </div>
      </div>`;
  }

  function renderBubbles(app) {
    const bubbles = app.ui.bubbles || [];
    if (!bubbles.length) return '';
    return bubbles.map(b => renderSingleBubbleHtml(app, b)).join('');
  }

  // ==================== PROFILE, RELATIONSHIPS & MEMORY WINDOW (575 x 700) ====================
  function renderProfileModal(app) {
    const pm = app.ui.profileModal;
    if (!pm) return '';
    const baseSim = pm.sim || app.state.game.activeSim;
    const liveProf = (pm.profileData && String(pm.profileData.id) === String(baseSim.id)) ? pm.profileData : null;
    const sim = liveProf ? Object.assign({}, baseSim, liveProf) : baseSim;
    const activeSim = app.state.game.activeSim || {};
    const isActiveProfile = String(sim.id || '') === String(activeSim.id || '');
    const tab = pm.tab || 'thoughts';
    const contacts = app.state.game.contacts || [];
    const diary = app.state.diary || [];

    const matchesSelectedSim = (itemSimId, itemSimName) => {
      if (isActiveProfile) return true;
      const sid = String(sim.id || '');
      const sname = String(sim.name || '').trim().toLowerCase();
      if (itemSimId && sid && String(itemSimId) === sid) return true;
      if (itemSimName && sname && String(itemSimName).trim().toLowerCase() === sname) return true;
      return false;
    };

    let bodyHtml = '';
    let bottomSheetHtml = '';

    // Special sub-views: Photo Memory Card or Story Choice Screen
    if (pm.subView === 'photo_memory' && pm.photoMemory) {
      const p = pm.photoMemory;
      bodyHtml = `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
          <button class="btn btn-sm" data-act="profile-sub-back">← Назад</button>
          <b>Воспоминание по снимку</b>
          <span class="live-pill">Фото в памяти</span>
        </div>
        <div style="height:210px;border-radius:16px;overflow:hidden;border:1px solid rgba(255,255,255,0.15);margin-bottom:10px;">
          ${I.photoCanvasSvg(p)}
        </div>
        <div class="card" style="display:flex;flex-direction:column;gap:6px;font-size:12.5px;">
          <div><b>Название:</b> ${esc(p.title)}</div>
          <div><b>Участок:</b> ${esc(p.lotName)}</div>
          <div><b>Время:</b> ${esc(p.dateLabel)}</div>
          <div><b>Участники:</b> ${esc((p.participants || []).join(', '))}</div>
          <div style="color:var(--text-dim);margin-top:4px;">${esc(p.caption || 'Сохранено в памяти персонажа.')}</div>
        </div>`;
    } else if (pm.subView === 'story_choice') {
      const chosen = pm.storyChosen;
      const resultText = pm.storyResultText || '';
      const st = pm.storyData || {
        title: 'Сюжетный момент',
        proposerName: sim.name,
        recipientName: activeSim.name || 'Ваш сим',
        location: (app.state.game.lot && app.state.game.lot.name) || 'Текущий участок',
        proposal: 'Подбираем сцену на основе отношений и контекста…',
        choices: [],
        mode: 'fallback',
      };
      const choices = Array.isArray(st.choices) ? st.choices : [];
      bodyHtml = `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
          <button class="btn btn-sm" data-act="profile-sub-back">← Назад</button>
          <b>Сюжетный момент</b>
          <button class="btn btn-sm" style="margin-left:auto;" data-act="profile-regen-story">↻ Новая</button>
        </div>
        <div class="card" style="padding:14px;line-height:1.5;">
          <div style="font-size:15px;font-weight:700;margin-bottom:8px;">${esc(st.title)}</div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px;font-size:11px;">
            ${st.proposerName ? `<span class="quick-chip">${st.isSolo ? '👤 Участник: ' + esc(st.recipientName || sim.name) : '👤 Предлагает: ' + esc(st.proposerName)}</span>` : ''}
            ${(!st.isSolo && st.recipientName) ? `<span class="quick-chip">🎯 Для: ${esc(st.recipientName)}</span>` : ''}
            ${st.location ? `<span class="quick-chip">📍 ${esc(st.location)}</span>` : ''}
          </div>
          <div style="color:#e6eefc;font-size:12.5px;margin-bottom:12px;">${esc(st.proposal || st.prompt || '')}</div>
          ${chosen ? `
            <div class="card" style="border-color:rgba(61,220,151,0.45);background:rgba(61,220,151,0.12);">
              <div><b>Выбранный вариант:</b> ${esc(chosen)}</div>
              <div style="font-size:11.5px;color:#d2f8e8;margin-top:5px;">${esc(resultText || 'Результат применён и сохранён.')}</div>
            </div>` : `
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${choices.map((ch, idx) => {
                const lbl = (typeof ch === 'string') ? ch : (ch.label || 'Выбрать');
                const out = (typeof ch === 'object' && ch && ch.outcomeLabel) ? ch.outcomeLabel : '';
                return `
                  <button class="card card-click" style="text-align:left;padding:10px 12px;border-color:${idx===0 ? 'rgba(91,155,255,0.55)' : 'rgba(255,255,255,0.14)'};background:${idx===0 ? 'rgba(91,155,255,0.16)' : 'rgba(255,255,255,0.05)'};" data-act="story-pick" data-idx="${idx}">
                    <div style="font-size:12.5px;font-weight:700;color:#fff;">${esc(lbl)}</div>
                    ${out ? `<div style="font-size:11px;color:var(--text-dim);margin-top:3px;">→ ${esc(out)}</div>` : ''}
                  </button>`;
              }).join('')}
            </div>`}
        </div>`;
    } else if (tab === 'thoughts') {
      const thoughts = [
        { id: 't1', title: 'Настроение: ' + (sim.mood || 'Обычное'), preview: 'Спокойный ритм дня и приятное ожидание новых разговоров.', detail: 'Персонаж чувствует себя уверенно на текущем участке и готов к общению как по телефону, так и лично.' },
        { id: 't2', title: 'Недавний контекст участка', preview: 'Запоминает последние реплики и атмосферу вокруг.', detail: 'Все реальные переписки в телефоне и реплики через «Сказать» автоматически связываются с общим дневником.' },
        { id: 't3', title: 'Сюжетный момент · Готов к просмотру', preview: 'Доступна карточка сюжетного выбора от AI.', detail: 'Нажмите кнопку ниже, чтобы открыть интерактивную сюжетную сцену.', isStory: true },
      ];
      if (pm.selectedThought) {
        const th = thoughts.find(x => x.id === pm.selectedThought) || thoughts[0];
        bodyHtml = `
          <button class="btn btn-sm" style="align-self:flex-start;" data-act="profile-thought-close">← К мыслям</button>
          <div class="card" style="padding:14px;line-height:1.5;">
            <div style="font-size:15px;font-weight:700;margin-bottom:6px;">${esc(th.title)}</div>
            <div style="color:var(--text-dim);">${esc(th.detail)}</div>
          </div>`;
      } else {
        const allSimPromises = (app.state.promises || []).filter(p => matchesSelectedSim(p.simId, p.simName));
        const activeSimPromises = allSimPromises.filter(p => p.status === 'pending' || p.status === 'scheduled');
        const resolvedSimPromises = allSimPromises.filter(p => p.status !== 'pending' && p.status !== 'scheduled').slice(0, 3);
        const visiblePromises = [...activeSimPromises.slice(0, 6), ...resolvedSimPromises];
        const statusBadge = (pr) => {
          if (pr.status === 'kept_auto') return '<span class="live-pill">✓ Выполнено игрой</span>';
          if (pr.status === 'kept') return '<span class="live-pill">✓ Выполнено вручную</span>';
          if (pr.status === 'broken') return '<span class="demo-pill" style="background:rgba(255,92,114,0.2);color:#ff9aa8;border-color:rgba(255,92,114,0.4);">⚠ Сорвалось</span>';
          if (pr.status === 'cancelled') return '<span class="demo-pill">✕ Отменено</span>';
          if (pr.verifyMode === 'auto_visit' || pr.status === 'scheduled') return '<span class="demo-pill" style="background:rgba(91,155,255,0.18);color:#b7d4ff;border-color:rgba(91,155,255,0.4);">⏳ Ждёт подтверждения игрой</span>';
          return '<span class="demo-pill">● Активный план</span>';
        };
        const simMemPhotos = (app.state.photos || []).filter(p => {
          if (!p.inMemory) return false;
          if (isActiveProfile) return true;
          const parts = (p.participants || []).map(x => String(x || '').toLowerCase());
          return parts.includes(String(sim.name || '').toLowerCase());
        });
        bodyHtml = `
          <div class="card" style="display:flex;justify-content:space-between;align-items:center;">
            <div>
              <div style="font-size:11px;color:var(--text-dim);">Текущее настроение</div>
              <div style="font-size:16px;font-weight:700;">✦ ${esc(sim.mood || 'Обычное')}</div>
            </div>
            <div style="display:flex;gap:5px;flex-wrap:wrap;justify-content:flex-end;max-width:290px;">
              ${(sim.traits || []).map(tr => `<span class="quick-chip">${esc(tr)}</span>`).join('')}
            </div>
          </div>
          ${thoughts.map(th => `
            <div class="card card-click" data-act="${th.isStory ? 'profile-open-story' : 'profile-thought-open'}" data-id="${th.id}">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <b>${esc(th.title)}</b>
                <span style="color:var(--text-dim);">›</span>
              </div>
              <div style="font-size:11.5px;color:var(--text-dim);margin-top:4px;">${esc(th.preview)}</div>
            </div>`).join('')}
          <div class="card">
            <div style="font-weight:700;margin-bottom:3px;">${isActiveProfile ? '📅 Обещания и планы' : `📅 Обещания и планы · ${esc(sim.firstName || sim.name)}`}</div>
            <div style="font-size:var(--text-caption);color:var(--text-dim);margin-bottom:8px;">Визиты и игровые действия подтверждаются игрой автоматически. Остальные планы можно отметить вручную.</div>
            ${visiblePromises.length ? `
              <div style="display:flex;flex-direction:column;gap:8px;">
                ${visiblePromises.map(pr => {
                  const isOpen = (pr.status === 'pending' || pr.status === 'scheduled');
                  const isAutoVisit = (pr.verifyMode === 'auto_visit');
                  const participantsLbl = pr.actorSimName ? `${pr.actorSimName} ↔ ${pr.simName}` : pr.simName;
                  const whenLbl = pr.gameTime || pr.time || '';
                  return `
                    <div style="padding:8px 10px;border-radius:10px;background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.08);font-size:11.5px;display:flex;flex-direction:column;gap:5px;">
                      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:6px;">
                        <div style="font-weight:600;color:#fff;flex:1;">${esc(pr.title)}</div>
                        ${statusBadge(pr)}
                      </div>
                      <div style="font-size:var(--text-caption);color:var(--text-dim);">
                        Участники: ${esc(participantsLbl)}${whenLbl ? ` · Договорились: ${esc(whenLbl)}` : ''}
                      </div>
                      ${pr.statusDetail ? `<div style="font-size:var(--text-caption);color:rgba(190,220,255,0.8);">${esc(pr.statusDetail)}</div>` : ''}
                      ${isOpen ? `
                        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:2px;">
                          ${!isAutoVisit ? `<button class="btn btn-sm btn-primary" data-act="promise-status" data-id="${esc(pr.id)}" data-sim="${esc(pr.simId)}" data-val="kept">Отметить выполненным</button>` : ''}
                          <button class="btn btn-sm btn-danger" data-act="promise-status" data-id="${esc(pr.id)}" data-sim="${esc(pr.simId)}" data-val="cancelled">Отменить</button>
                        </div>` : ''}
                    </div>`;
                }).join('')}
              </div>` : `<div style="font-size:11.5px;color:var(--text-dim);">Активных планов пока нет. Договоритесь о встрече или деле в чате — план появится здесь.</div>`}
          </div>
          ${simMemPhotos.length ? `
            <div class="card card-click" data-act="profile-open-photo-mem">
              <div style="display:flex;justify-content:space-between;"><b>🖼 Фото в памяти</b><span class="live-pill">Открыть</span></div>
              <div style="font-size:11.5px;color:var(--text-dim);margin-top:3px;">Перейти к сохранённому снимку из галереи.</div>
            </div>` : ''}`;
      }
    } else if (tab === 'links') {
      // Interactive node map around the OPENED PROFILE SIM (pm.sim), fetched by simId from TS4!
      const relState = (pm.profileRelations && String(pm.profileRelations.simId) === String(sim.id)) ? pm.profileRelations : null;
      const loadingRels = !!pm.relationsLoading && !relState;
      const knownContacts = relState
        ? (relState.links || [])
        : (isActiveProfile
            ? contacts.filter(c => c.isAcquaintance === true || c.hasRelationship === true)
            : []);
      const sortedLinks = knownContacts.slice().sort((a, b) => (Math.abs(b.friendship || 0) + Math.abs(b.romance || 0)) - (Math.abs(a.friendship || 0) + Math.abs(a.romance || 0)));
      const shownLinks = sortedLinks.slice(0, 6);
      const positions = [
        { x: 24, y: 26 }, { x: 76, y: 28 }, { x: 22, y: 70 }, { x: 78, y: 70 }, { x: 50, y: 18 }, { x: 50, y: 82 }
      ];
      if (loadingRels) {
        bodyHtml = `<div class="card" style="text-align:center;color:var(--text-dim);padding:24px;">Загружаем реальные связи ${esc(sim.name)} из The Sims 4…</div>`;
      } else if (!shownLinks.length) {
        bodyHtml = `
          <div class="card" style="text-align:center;padding:24px;display:flex;flex-direction:column;align-items:center;gap:8px;">
            <div class="avatar lg" style="border:2px solid #5b9bff;">${I.avatarSvg(sim.name, sim.accent, sim.id)}</div>
            <div style="font-size:14px;font-weight:700;">${esc(sim.name)}</div>
            <div style="font-size:12px;color:var(--text-dim);max-width:340px;">У ${esc(sim.firstName || sim.name)} пока нет подтверждённых знакомств в The Sims 4. Как только появятся отношения в игре, они отобразятся здесь.</div>
          </div>`;
      } else {
        bodyHtml = `
          <div style="font-size:11.5px;color:var(--text-dim);">Реальные знакомства <b>${esc(sim.name)}</b> из The Sims 4 (${sortedLinks.length}). Нажмите на портрет, чтобы увидеть отношения пары и общую историю.</div>
          <div class="profile-rel-map">
            <svg style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;">
              ${shownLinks.map((c, i) => {
                const p = positions[i];
                const hasFr = (typeof c.friendship === 'number');
                const hasRom = (typeof c.romance === 'number');
                const fr = hasFr ? c.friendship : 0;
                const rom = hasRom ? c.romance : 0;
                const isRom = hasRom && rom >= 15;
                const isNeg = hasFr && fr < 0;
                const stroke = isRom ? 'rgba(244,114,182,0.75)' : (isNeg ? 'rgba(255,92,114,0.75)' : 'rgba(61,220,151,0.62)');
                const sw = Math.max(1.8, Math.min(4.8, 1.5 + Math.abs(fr) / 28));
                const mx = (50 + p.x) / 2;
                const my = (50 + p.y) / 2;
                const statusLbl = c.isSpouse ? '💍 Супруги' : (c.isFiance ? '💍 Помолвлены' : (c.kinshipRole || (c.relBits && c.relBits[0]) || (c.isInLove || isRom ? '💘 Влюблены' : (hasFr && fr >= 60 ? 'Близкие' : (hasFr && fr < 0 ? 'Неприязнь' : 'Знакомые')))));
                return `
                  <line x1="50%" y1="50%" x2="${p.x}%" y2="${p.y}%" stroke="${stroke}" stroke-width="${sw.toFixed(1)}" stroke-linecap="round"/>
                  <text x="${mx}%" y="${my}%" fill="rgba(235,245,255,0.85)" font-size="9.5" text-anchor="middle" dy="-4">${esc(statusLbl)}</text>`;
              }).join('')}
            </svg>
            <div class="rel-node" style="left:50%;top:50%;">
              <div class="avatar lg" style="border:2px solid #5b9bff;">${I.avatarSvg(sim.name, sim.accent, sim.id)}</div>
              <div class="rel-node-label">${esc(sim.firstName || sim.name)}</div>
            </div>
            ${shownLinks.map((c, i) => {
              const p = positions[i];
              const isSel = String(pm.selectedLinkSimId || '') === String(c.id);
              const scoreSuffix = (typeof c.friendship === 'number') ? ` · ${c.friendship}` : '';
              return `
                <div class="rel-node" style="left:${p.x}%;top:${p.y}%;" data-act="profile-link-select" data-sim="${esc(c.id)}">
                  <div class="avatar" style="width:46px;height:46px;border:${isSel ? '2.5px solid #3ddc97' : '1.5px solid rgba(255,255,255,0.35)'};">${I.avatarSvg(c.name, c.accent, c.id)}</div>
                  <div class="rel-node-label">${esc(c.firstName || c.name)}${scoreSuffix}</div>
                </div>`;
            }).join('')}
          </div>`;
      }

      if (pm.selectedLinkSimId) {
        const pairSim = sortedLinks.find(c => String(c.id) === String(pm.selectedLinkSimId)) || null;
        if (pairSim) {
          const sharedHist = Array.isArray(pairSim.sharedHistory) ? pairSim.sharedHistory : [];
          const sharedRumors = Array.isArray(pairSim.sharedRumors) ? pairSim.sharedRumors : [];
          const mem = (pm.pairMemory && String(pm.pairMemory.simId) === String(pairSim.id)) ? pm.pairMemory : null;
          const frDisplay = (typeof pairSim.friendship === 'number') ? `${pairSim.friendship} / 100` : 'Нет данных';
          const romDisplay = (typeof pairSim.romance === 'number') ? `${pairSim.romance} / 100` : 'Нет данных';
          const bitsList = (pairSim.relBits || []).concat(pairSim.sentiments || []);

          bottomSheetHtml = `
            <div class="profile-bottom-sheet">
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  <div class="avatar sm">${I.avatarSvg(sim.name, sim.accent, sim.id)}</div>
                  <span style="color:var(--text-dim);">↔</span>
                  <div class="avatar sm">${I.avatarSvg(pairSim.name, pairSim.accent, pairSim.id)}</div>
                  <div>
                    <div style="font-weight:700;">${esc(sim.firstName || sim.name)} и ${esc(pairSim.name)}</div>
                    <div style="font-size:11px;color:var(--text-dim);">Общих записей: ${sharedHist.length}${bitsList.length ? ' · ' + esc(bitsList.slice(0, 2).join(', ')) : ''}</div>
                  </div>
                </div>
                <div style="display:flex;gap:5px;">
                  ${isActiveProfile ? `<button class="btn btn-sm" data-act="memory-refresh" data-sim="${esc(pairSim.id)}" title="Сгенерировать AI-сводку пары">${pm.memoryLoading ? '…' : '↻ Память AI'}</button>` : ''}
                  <button class="icon-btn" data-act="profile-link-close">${I.NAV.close}</button>
                </div>
              </div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
                <div class="card">
                  <div style="font-size:var(--text-caption);color:var(--text-dim);">Дружба</div>
                  <div style="font-weight:700;color:${(pairSim.friendship || 0) < 0 ? '#ff7b8a' : '#3ddc97'};">${frDisplay}</div>
                </div>
                <div class="card">
                  <div style="font-size:var(--text-caption);color:var(--text-dim);">Романтика</div>
                  <div style="font-weight:700;color:#f472b6;">${romDisplay}</div>
                </div>
              </div>
              <div class="card" style="font-size:11.5px;color:var(--text-dim);margin-bottom:8px;line-height:1.42;">
                <b style="color:#fff;">Общая история пары:</b>
                ${sharedHist.length ? `
                  <div style="margin-top:5px;display:flex;flex-direction:column;gap:4px;">
                    ${sharedHist.slice(0, 4).map(h => `<div>• <span style="opacity:0.7;">[${esc(h.gameTime || '')}]</span> «${esc(String(h.text || '').slice(0, 75))}»${h.replyText ? ` → «${esc(String(h.replyText).slice(0, 75))}»` : ''}</div>`).join('')}
                  </div>` : (mem && mem.relationshipSummary ? `<div style="margin-top:4px;">${esc(mem.relationshipSummary)}</div>` : '<div style="margin-top:4px;">Общей истории этой пары в SimPulse пока нет.</div>')}
                ${sharedRumors.length ? `<div style="margin-top:6px;"><b style="color:#cfe3ff;">Слухи о паре:</b> ${sharedRumors.map(r => esc(r)).join(' · ')}</div>` : ''}
              </div>
              ${isActiveProfile ? `<button class="btn btn-primary" style="width:100%;" data-act="profile-open-pair-diary" data-sim="${esc(pairSim.id)}">📖 Открыть дневник пары (${sharedHist.length})</button>` : ''}
            </div>`;
        }
      }
    } else if (tab === 'diary') {
      const filter = pm.diaryFilter || 'all';
      const sortAsc = !!pm.diarySortAsc;
      const pairSimId = pm.diaryPairSimId || (!isActiveProfile ? sim.id : null);

      let entries = diary.slice();
      if (pairSimId) {
        const ps = contacts.find(c => String(c.id) === String(pairSimId)) || (!isActiveProfile ? sim : null);
        entries = entries.filter(d =>
          (d.simIds || []).map(String).includes(String(pairSimId)) ||
          (ps && (d.simNames || []).includes(ps.name))
        );
      }
      if (filter !== 'all') {
        entries = entries.filter(d => d.source === filter);
      }
      entries.sort((a, b) => sortAsc ? (a.timestamp - b.timestamp) : (b.timestamp - a.timestamp));

      if (pm.selectedDiaryId) {
        const entry = diary.find(d => d.id === pm.selectedDiaryId);
        bodyHtml = `
          <button class="btn btn-sm" style="align-self:flex-start;" data-act="profile-diary-detail-back">← К дневнику</button>
          ${entry ? `
            <div class="card" style="padding:14px;display:flex;flex-direction:column;gap:8px;line-height:1.48;">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <span class="${entry.source === 'phone' ? 'live-pill' : 'demo-pill'}">${entry.source === 'phone' ? '📱 Телефон' : '🏡 На участке'}</span>
                <span style="font-size:11px;color:var(--text-dim);">${esc(entry.gameTime)} · ${esc(entry.lotName)}</span>
              </div>
              <div><b>Участники:</b> ${esc((entry.simNames || []).join(', '))}</div>
              <div class="card"><b>Ваша реплика:</b><div style="margin-top:4px;">${esc(entry.text)}</div></div>
              ${entry.replyText ? `<div class="card"><b>Ответ (${esc(entry.replyAuthor || (entry.simNames && entry.simNames[0]) || 'Сим')}):</b><div style="margin-top:4px;">${esc(entry.replyText)}</div></div>` : ''}
            </div>` : ''}`;
      } else {
        bodyHtml = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
            ${pm.diaryPairSimId ? `<button class="btn btn-sm btn-primary" data-act="profile-back-to-link">← К выбранной связи</button>` : `<span class="live-pill">${isActiveProfile ? 'Общий дневник' : `Личная история · ${esc(sim.firstName || sim.name)}`}</span>`}
            <div style="display:flex;gap:5px;">
              <button class="btn btn-sm ${filter==='all'?'btn-primary':''}" data-act="diary-filter" data-val="all">Все</button>
              <button class="btn btn-sm ${filter==='phone'?'btn-primary':''}" data-act="diary-filter" data-val="phone">Телефон</button>
              <button class="btn btn-sm ${filter==='lot'?'btn-primary':''}" data-act="diary-filter" data-val="lot">На участке</button>
              <button class="btn btn-sm" data-act="diary-sort">${sortAsc ? '↑ Старые' : '↓ Новые'}</button>
            </div>
          </div>
          ${entries.length ? entries.map(e => `
            <div class="card card-click" data-act="diary-open-detail" data-id="${esc(e.id)}">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
                <div style="display:flex;align-items:center;gap:6px;">
                  <span class="${e.source === 'phone' ? 'live-pill' : 'demo-pill'}">${e.source === 'phone' ? 'Телефон' : 'На участке'}</span>
                  <b style="font-size:12px;">${esc((e.simNames || []).join(', '))}</b>
                  ${e.isDemo ? '<span style="font-size:var(--text-caption);color:var(--text-faint);">(Демо)</span>' : ''}
                </div>
                <span style="font-size:var(--text-caption);color:var(--text-dim);">${esc(e.gameTime)}</span>
              </div>
              <div style="font-size:12px;color:#fff;margin-bottom:3px;">${esc(e.text)}</div>
              ${e.replyText ? `<div style="font-size:11px;color:var(--text-dim);">↳ ${esc(e.replyText)}</div>` : ''}
            </div>`).join('') : '<div class="card" style="text-align:center;color:var(--text-dim);padding:20px;">Записей по выбранному фильтру пока нет. Напишите симу в телефоне или поговорите на участке.</div>'}`;
      }
    } else if (tab === 'profile') {
      const bioVal = (app.state.bios && app.state.bios[sim.id]) || sim.bio || '';
      const voices = ['Алиса · Тёплый альт', 'Максим · Спокойный баритон', 'Ева · Живой тенор', 'Даниил · Мягкий тембр'];
      const selVoice = (app.state.settings && app.state.settings.selectedVoice) || voices[0];
      const knownTr = (Array.isArray(sim.knownTraits) && sim.knownTraits.length) ? sim.knownTraits : (sim.traits || []);
      const metaChips = [
        sim.age ? `🎂 ${sim.age}` : '',
        sim.householdName ? `🏠 Семья: ${sim.householdName}` : '',
        sim.isSpouse ? '💍 Супруги' : (sim.spouseName ? `💍 В браке с ${sim.spouseName}` : (sim.isFiance ? '💍 Помолвлены' : '')),
        sim.isInLove ? '💘 Влюблены' : '',
        sim.kinshipRole ? `👨‍👩‍👧 ${sim.kinshipRole}` : (sim.sameHousehold ? '🏡 В одном доме' : ''),
        sim.mood ? `✦ ${sim.mood}` : '',
      ].filter(Boolean);
      bodyHtml = `
        <div class="card" style="display:flex;align-items:center;gap:12px;">
          <div class="avatar lg">${I.avatarSvg(sim.name, sim.accent, sim.id)}</div>
          <div style="min-width:0;flex:1;">
            <div style="font-size:16px;font-weight:700;">${esc(sim.name)}</div>
            <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:5px;">
              ${metaChips.map(ch => `<span class="quick-chip">${esc(ch)}</span>`).join('')}
            </div>
            <div style="font-size:11px;color:var(--text-dim);margin-top:5px;">Известные черты: ${esc(knownTr.join(' · ') || 'Неизвестны')}</div>
          </div>
        </div>
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <b>Биография и личность</b>
            ${!pm.editingBio ? `<button class="btn btn-sm" data-act="bio-edit-start">Редактировать</button>` : ''}
          </div>
          ${pm.editingBio ? `
            <textarea id="bio-textarea" class="sp-textarea" rows="4">${esc(bioVal)}</textarea>
            <div style="display:flex;justify-content:flex-end;gap:6px;margin-top:8px;">
              <button class="btn btn-sm" data-act="bio-edit-cancel">Отмена</button>
              <button class="btn btn-sm btn-primary" data-act="bio-edit-save" data-sim="${esc(sim.id)}">Сохранить</button>
            </div>` : `<div style="font-size:12px;color:var(--text-dim);line-height:1.45;">${esc(bioVal)}</div>`}
        </div>
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <b>Каталог голосов</b><span class="live-pill">● Озвучка</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;">
            ${voices.map(v => `
              <div class="list-row">
                <div class="row-main"><div class="row-title">${esc(v)}</div></div>
                <button class="btn btn-sm" data-act="voice-preview" data-val="${esc(v)}">▶</button>
                <button class="btn btn-sm ${selVoice===v?'btn-primary':''}" data-act="set-setting" data-key="selectedVoice" data-val="${esc(v)}">${selVoice===v?'Выбран':'Выбрать'}</button>
              </div>`).join('')}
          </div>
        </div>`;
    } else if (tab === 'world') {
      const notes = app.state.notes || {};
      const editScope = pm.editingNoteScope;
      if (editScope) {
        const titles = { world: 'Заметки мира', lot: 'Заметки участка', household: 'Сводка семьи' };
        const txt = notes[editScope] || '';
        bodyHtml = `
          <div style="font-weight:700;font-size:14px;">Редактор: ${titles[editScope]}</div>
          <textarea id="world-note-textarea" class="sp-textarea" rows="8" maxlength="600">${esc(txt)}</textarea>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:11px;color:var(--text-dim);" id="note-counter">${txt.length} / 600</span>
            <div style="display:flex;gap:8px;">
              <button class="btn btn-sm" data-act="note-cancel">Отмена</button>
              <button class="btn btn-sm btn-primary" data-act="note-save" data-scope="${editScope}">Сохранить</button>
            </div>
          </div>`;
      } else {
        const scopes = [
          { id: 'world', title: 'Заметки мира', text: notes.world },
          { id: 'lot', title: 'Заметки участка (' + (app.state.game.lot.name || '') + ')', text: notes.lot },
          { id: 'household', title: 'Сводка семьи', text: notes.household },
        ];
        const rumors = app.state.rumors || [];
        bodyHtml = scopes.map(sc => `
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">
              <b>${esc(sc.title)}</b>
              <button class="btn btn-sm" data-act="note-edit" data-scope="${sc.id}">Изменить</button>
            </div>
            <div style="font-size:12px;color:var(--text-dim);line-height:1.45;">${esc(sc.text || '')}</div>
          </div>`).join('') + `
          <div class="card">
            <div style="font-weight:700;margin-bottom:6px;">🗣 Слухи и репутация района</div>
            ${rumors.length ? `
              <div style="display:flex;flex-direction:column;gap:5px;font-size:11.5px;color:var(--text-dim);">
                ${rumors.slice(0, 8).map(r => `<div>• ${esc(r.summary)} <span style="opacity:0.6;">(${esc(r.time || '')})</span></div>`).join('')}
              </div>` : '<div style="font-size:11.5px;color:var(--text-dim);">Свежих слухов в районе пока нет.</div>'}
          </div>`;
      }
    }

    return `
      <div style="padding:14px 18px;border-bottom:1px solid rgba(255,255,255,0.1);display:flex;align-items:center;justify-content:space-between;background:rgba(16,24,44,0.95);flex-shrink:0;">
        <div style="display:flex;align-items:center;gap:11px;">
          <div class="avatar">${I.avatarSvg(sim.name, sim.accent, sim.id)}</div>
          <div>
            <div style="font-size:16px;font-weight:700;">${esc(sim.name)}</div>
            <div style="font-size:11px;color:var(--text-dim);">Профиль, связи и память · SimPulse</div>
          </div>
        </div>
        <button class="icon-btn" data-act="profile-close" title="Закрыть">${I.NAV.close}</button>
      </div>
      <div id="profile-scroll-body" style="flex:1;overflow-y:auto;padding:14px 18px;display:flex;flex-direction:column;gap:10px;">
        ${bodyHtml}
      </div>
      ${bottomSheetHtml}
      <div style="height:56px;padding:8px 14px;border-top:1px solid rgba(255,255,255,0.1);background:rgba(12,18,34,0.96);display:flex;gap:6px;flex-shrink:0;">
        ${[
          { id: 'thoughts', label: 'Мысли' },
          { id: 'links',    label: 'Связи' },
          { id: 'diary',    label: 'Дневник' },
          { id: 'profile',  label: 'Профиль' },
          { id: 'world',    label: 'Мир' },
        ].map(t => `<button class="tab-btn ${tab===t.id && !pm.subView ? 'active' : ''}" data-act="profile-tab" data-val="${t.id}">${t.label}</button>`).join('')}
      </div>`;
  }

  // ==================== BOTTOM-RIGHT MOD SETTINGS PANEL (~450 x 575) ====================
  function renderModSettingsPanel(app) {
    const s = app.state.settings || {};
    const sizes = [
      { id: 'small',  label: 'Маленький' },
      { id: 'medium', label: 'Средний' },
      { id: 'large',  label: 'Крупный' },
    ];
    const langs = [
      { id: 'ru', label: 'Русский' },
      { id: 'en', label: 'English' },
      { id: 'de', label: 'Deutsch' },
      { id: 'fr', label: 'Français' },
    ];
    return `
      <div style="padding:14px 16px;border-bottom:1px solid rgba(255,255,255,0.1);display:flex;align-items:center;justify-content:space-between;background:rgba(18,26,48,0.92);flex-shrink:0;">
        <div>
          <div style="font-size:15px;font-weight:700;">Настройки SimPulse</div>
          <div style="font-size:11px;color:var(--text-dim);">${({live:'Игра подключена',waiting:'Ожидание семьи',loading:'Подключение к игре…',offline:'Нет связи с игрой',preview:'Предпросмотр · демоданные'})[app.ui.bridgeMode] || 'Ожидание игры'}</div>
        </div>
        <div style="display:flex;gap:6px;">
          <button class="btn btn-sm btn-primary" data-act="open-profile-active">🧠 Профиль сима</button>
          <button class="icon-btn" data-act="settings-close">${I.NAV.close}</button>
        </div>
      </div>
      <div style="flex:1;overflow-y:auto;padding:12px 16px;display:flex;flex-direction:column;gap:10px;">
        <!-- Круговое меню и управление -->
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
            <b>Круговое меню и управление</b>
          </div>
          <div class="toggle-row">
            <div>
              <div>Штатное круговое меню сима</div>
              <div style="font-size:var(--text-caption);color:var(--text-dim);">Вкл — обычный клик открывает меню The Sims 4; Выкл — меню SimPulse</div>
            </div>
            <button class="switch ${s.useNativeSimMenu ? 'on' : ''}" id="toggle-native-sim-menu" data-act="toggle-setting" data-key="useNativeSimMenu"></button>
          </div>
        </div>

        <!-- Облачка (ALL LIVE controls!) -->
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <b>Облачка реплик</b>
          </div>
          <div style="font-size:11px;color:var(--text-dim);margin-bottom:5px;">Размер облачка:</div>
          <div style="display:flex;gap:6px;margin-bottom:8px;">
            ${sizes.map(sz => `<button class="btn btn-sm ${s.bubbleSize===sz.id?'btn-primary':''}" style="flex:1;" data-act="set-setting" data-key="bubbleSize" data-val="${sz.id}">${sz.label}</button>`).join('')}
          </div>
          <div style="font-size:11px;color:var(--text-dim);margin-bottom:5px;">Длительность показа:</div>
          <div style="display:flex;gap:6px;margin-bottom:8px;">
            ${[4, 7, 12].map(sec => `<button class="btn btn-sm ${Number(s.bubbleDuration||7)===sec?'btn-primary':''}" style="flex:1;" data-act="set-setting-num" data-key="bubbleDuration" data-val="${sec}">${sec} сек</button>`).join('')}
          </div>
          <div style="font-size:11px;color:var(--text-dim);margin-bottom:5px;">Скорость печати текста:</div>
          <div style="display:flex;gap:6px;margin-bottom:6px;">
            ${[{v:0.7,l:'Плавно'},{v:1,l:'Обычно'},{v:1.6,l:'Быстро'}].map(sp => `<button class="btn btn-sm ${Number(s.textSpeed||1)===sp.v?'btn-primary':''}" style="flex:1;" data-act="set-setting-num" data-key="textSpeed" data-val="${sp.v}">${sp.l}</button>`).join('')}
          </div>
          <div class="toggle-row"><div>Переводы СимБанка<div style="font-size:var(--text-caption);color:var(--text-dim);">Меняют настоящий бюджет семей в текущем сохранении. По умолчанию выключены.</div></div><button class="switch ${s.bankTransfersEnabled === true?'on':''}" data-act="toggle-setting" data-key="bankTransfersEnabled" aria-label="Разрешить реальные переводы"></button></div>
          <div class="toggle-row"><span>Верхние уведомления</span><button class="switch ${s.topNotifications?'on':''}" data-act="toggle-setting" data-key="topNotifications"></button></div>
        </div>

        <!-- Телефон (LIVE animations & sounds!) -->
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <b>Телефон</b>
          </div>
          <div class="toggle-row">
            <div><div>Анимации телефона</div><div style="font-size:var(--text-caption);color:var(--text-dim);">При выключении переходы мгновенные</div></div>
            <button class="switch ${s.animations?'on':''}" data-act="toggle-setting" data-key="animations"></button>
          </div>
          <div class="toggle-row"><span>Звуки интерфейса и рингтон</span><button class="switch ${s.soundEnabled?'on':''}" data-act="toggle-setting" data-key="soundEnabled"></button></div>
        </div>

        <!-- Разговоры и автономность симов (LIVE!) -->
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <b>Автономность и живой город</b>
          </div>
          <div class="toggle-row">
            <div><div>Автономные события симов</div><div style="font-size:var(--text-caption);color:var(--text-dim);">Симы сами пишут, звонят, говорят на участке и постят</div></div>
            <button class="switch ${s.autoReplies?'on':''}" data-act="toggle-setting" data-key="autoReplies"></button>
          </div>
          <div class="toggle-row">
            <div>
              <div>Интеграция WickedWhims (18+, опционально)</div>
              <div style="font-size:var(--text-caption);color:var(--text-dim);">${app.state.wickedWhimsInstalled ? '● WickedWhims обнаружен · короткие реплики без явных описаний' : '○ WickedWhims не установлен · обычные диалоги работают штатно'}</div>
            </div>
            <button class="switch ${s.wickedWhimsEnabled?'on':''}" data-act="toggle-setting" data-key="wickedWhimsEnabled"></button>
          </div>
          <div style="font-size:11px;color:var(--text-dim);margin:4px 0 6px;">Частота автономных событий:</div>
          <div style="display:flex;gap:5px;margin-bottom:8px;">
            ${[{id:'low',l:'Редко'},{id:'normal',l:'Обычно'},{id:'high',l:'Часто'}].map(f => `<button class="btn btn-sm ${s.autoReplyFreq===f.id?'btn-primary':''}" style="flex:1;" data-act="set-setting" data-key="autoReplyFreq" data-val="${f.id}">${f.l}</button>`).join('')}
          </div>
          <div style="font-size:11px;color:var(--text-dim);margin-bottom:5px;">Вызвать живое событие прямо сейчас:</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:5px;">
            <button class="btn btn-sm" data-act="autonomy-trigger" data-kind="sms">📩 SMS от сима</button>
            <button class="btn btn-sm" data-act="autonomy-trigger" data-kind="lot_bubble">💬 Реплика на участке</button>
            <button class="btn btn-sm" data-act="autonomy-trigger" data-kind="npc_banter">🗣 Диалог NPC↔NPC</button>
            <button class="btn btn-sm" data-act="autonomy-trigger" data-kind="feed_post">🌐 Пост в ленту</button>
            <button class="btn btn-sm" style="grid-column:span 2;" data-act="autonomy-trigger" data-kind="call">📞 Входящий звонок от сима</button>
          </div>
        </div>

        <!-- Голос (LIVE Web Speech TTS!) -->
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
            <b>Голос симов (TTS)</b><span class="demo-pill">${window.speechSynthesis ? 'Системный синтез речи' : 'Недоступен'}</span>
          </div>
          <div class="toggle-row"><span>Озвучивать реплики вслух</span><button class="switch ${s.voiceEnabled?'on':''}" data-act="toggle-setting" data-key="voiceEnabled"></button></div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;">
            <span style="font-size:11px;color:var(--text-dim);">Голос: ${esc(s.selectedVoice || 'Алиса')}</span>
            <button class="btn btn-sm" data-act="voice-preview" data-val="${esc(s.selectedVoice || 'Алиса')}">▶ Прослушать</button>
          </div>
        </div>

        <!-- Язык -->
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <b>Язык общения AI</b>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
            ${langs.map(l => `<button class="btn btn-sm ${s.language===l.id?'btn-primary':''}" data-act="set-setting" data-key="language" data-val="${l.id}">${l.label}</button>`).join('')}
          </div>
        </div>

        <!-- Данные, AI и расход (LIVE Backend Config!) -->
        <div class="card">
          ${(() => {
            const bk = app.state.backend || {};
            const cfg = app.ui.backendConfig || {};
            const usage = app.ui.backendUsage || {};
            const usageKnown = Number.isFinite(usage.todayRequests) && Number.isFinite(usage.dailyLimit);
            const exhausted = usageKnown && usage.todayRequests >= usage.dailyLimit;
            const statusPill = exhausted ? '<span class="demo-pill">Дневной лимит исчерпан</span>' : bk.connected
              ? (bk.aiReady ? '<span class="live-pill">● Сервер · AI настроен</span>' : '<span class="live-pill">● Сервер · AI не настроен</span>')
              : '<span class="demo-pill">○ Нет связи с сервером</span>';
            const prov = cfg.provider || 'openrouter';
            return `
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <b>AI, сервер и расход</b>${statusPill}
              </div>
              <div style="font-size:11px;color:var(--text-dim);margin-bottom:8px;">
                Запросы сегодня: <b>${usageKnown ? esc(String(usage.todayRequests)) + ' / ' + esc(String(usage.dailyLimit)) : 'нет данных'}</b> · Токены: <b>${Number.isFinite(usage.todayTokens) ? usage.todayTokens : '—'}</b> · Задержка: <b>${Number.isFinite(usage.avgLatencyMs) ? usage.avgLatencyMs + ' мс' : '—'}</b>
              </div>
              <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:8px;">
                <input class="sp-input" id="bk-url" placeholder="URL сервера SimPulse" value="${esc(s.backendUrl || 'http://127.0.0.1:41938')}" />
                <select class="sp-input" id="bk-provider">
                  <option value="tooken" ${prov==='tooken'?'selected':''}>Tooken Club</option>
                  <option value="openrouter" ${prov==='openrouter'?'selected':''}>OpenRouter</option>
                  <option value="openai" ${prov==='openai'?'selected':''}>OpenAI</option>
                  <option value="deepseek" ${prov==='deepseek'?'selected':''}>DeepSeek</option>
                  <option value="ollama" ${prov==='ollama'?'selected':''}>Ollama (Локально)</option>
                  <option value="lmstudio" ${prov==='lmstudio'?'selected':''}>LM Studio (Локально)</option>
                  <option value="custom" ${prov==='custom'?'selected':''}>Свой OpenAI-совместимый URL</option>
                </select>
                <input class="sp-input" id="bk-base-url" placeholder="Base URL (например https://openrouter.ai/api/v1)" value="${esc(cfg.baseUrl || 'https://openrouter.ai/api/v1')}" />
                <input class="sp-input" id="bk-model" placeholder="Модель (например openai/gpt-4o-mini)" value="${esc(cfg.model || 'openai/gpt-4o-mini')}" />
                <input class="sp-input" id="bk-api-key" type="password" placeholder="${cfg.hasApiKey ? 'Ключ сохранён — оставьте пустым' : 'API Key (не нужен для Ollama/LM Studio)'}" value="" />
                <select class="sp-input" id="bk-style-preset">
                  <option value="realism" ${(cfg.stylePreset||'realism')==='realism'?'selected':''}>Стиль: Реализм</option>
                  <option value="drama" ${cfg.stylePreset==='drama'?'selected':''}>Стиль: Драма и интриги</option>
                  <option value="comedy" ${cfg.stylePreset==='comedy'?'selected':''}>Стиль: Лёгкая комедия</option>
                  <option value="romance" ${cfg.stylePreset==='romance'?'selected':''}>Стиль: Романтика</option>
                </select>
                <textarea class="sp-textarea" id="bk-style-prompt" rows="2" placeholder="Свой системный промпт...">${esc(cfg.stylePrompt || '')}</textarea>
              </div>
              ${app.ui.backendTestMsg ? `<div style="font-size:11px;color:#9ec5ff;margin-bottom:8px;">${esc(app.ui.backendTestMsg)}</div>` : ''}
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <button class="btn btn-sm btn-primary" data-act="backend-save">Сохранить AI</button>
                <button class="btn btn-sm" data-act="backend-test">Проверить связь</button>
                <button class="btn btn-sm" data-act="demo-open-sim-menu">💬 Меню сима</button>
                <button class="btn btn-sm" data-act="trigger-incoming-call">📞 Звонок</button>
                <button class="btn btn-sm" data-act="bridge-diagnostics">Диагностика моста</button>
                ${app.ui.diagnosticText ? `<div>${esc(app.ui.diagnosticText)}</div>` : ''}
                ${app.ui.clearHistoryArmed ? `<div class="card"><b>Удалить переписки и записи дневника из этого сохранения?</b><p>Действие необратимо. Память AI на сервере и локальные черновики не удаляются.</p><button class="btn btn-sm" data-act="clear-history-cancel">Отмена</button> <button class="btn btn-sm btn-danger" data-act="clear-history-confirm">Удалить переписки и дневник</button></div>` : `<button class="btn btn-sm btn-danger" data-act="clear-history" ${!app.ui.scope || app.ui.clearHistoryBusy ? 'disabled' : ''}>Очистить локальную историю…</button>`}
              </div>`;
          })()}
        </div>
      </div>`;
  }

  function renderApproachBanner(app) {
    const pa = app.ui.pendingApproach;
    if (!pa) return '';
    const distStr = (typeof pa.distance === 'number') ? `· ${pa.distance.toFixed(1)} м` : '';

    if (pa.status === 'failed') {
      const rawReason = String(pa.failedReason || '').trim();
      const titleText = !rawReason
        ? 'Не удалось подойти к симу'
        : (rawReason.indexOf('Не удалось подойти к симу') === 0 ? rawReason : `Не удалось подойти к симу: ${rawReason}`);
      return `
        <div class="approach-banner failed hit-target">
          <div class="approach-dot"></div>
          <div class="approach-main">
            <div class="approach-title">${esc(titleText)}</div>
            <div class="approach-draft">Черновик сохранён: «${esc(pa.text)}»</div>
          </div>
          <div class="approach-actions">
            <button class="btn btn-sm btn-primary" data-act="approach-retry">Повторить</button>
            <button class="icon-btn" data-act="approach-dismiss" title="Закрыть">${I.NAV.close}</button>
          </div>
        </div>`;
    }

    if (pa.status === 'sending') {
      return `
        <div class="approach-banner hit-target">
          <div class="approach-dot"></div>
          <div class="approach-main">
            <div class="approach-title">Разговор начался · ${esc(pa.primaryName)}</div>
            <div class="approach-draft">Отправляем: «${esc(pa.text)}»</div>
          </div>
        </div>`;
    }

    return `
      <div class="approach-banner hit-target">
        <div class="approach-dot"></div>
        <div class="approach-main">
          <div class="approach-title">Сим подходит… <span class="approach-dist" id="approach-dist-text">${esc(distStr)}</span></div>
          <div class="approach-draft">${esc(pa.primaryName)} · «${esc(pa.text)}»</div>
        </div>
        <div class="approach-actions">
          <button class="btn btn-sm" data-act="approach-cancel">Отмена</button>
        </div>
      </div>`;
  }

  // ==================== FULLSCREEN INTERACTIVE CAMERA VIEWFINDER ====================
  function computeViewfinderFrame(app) {
    const mode = app.ui.cameraMode || 'photo';
    const zoomStr = app.ui.cameraZoom || '1x';
    const zoom = zoomStr === '2x' ? 2.0 : (zoomStr === '1.5x' ? 1.5 : 1.0);
    const vw = Math.max(640, window.innerWidth || 1280);
    const vh = Math.max(400, window.innerHeight || 720);
    // Safe play area between top HUD (~74px) and bottom TS4 HUD (~130px)
    const maxW = vw * 0.72;
    const maxH = vh * 0.66;
    const targetAspect = mode === 'portrait' ? (3 / 4) : (mode === 'square' ? 1.0 : (16 / 9));

    let fw = maxW;
    let fh = fw / targetAspect;
    if (fh > maxH) {
      fh = maxH;
      fw = fh * targetAspect;
    }
    fw = Math.max(220, fw / zoom);
    fh = Math.max(180, fh / zoom);

    const left = Math.round((vw - fw) / 2);
    const top = Math.round((vh - fh) / 2) - 10;
    const clampedTop = Math.max(76, Math.min(vh - fh - 110, top));
    return {
      left,
      top: clampedTop,
      width: Math.round(fw),
      height: Math.round(fh),
      rx: Math.max(0, Math.min(0.95, left / vw)),
      ry: Math.max(0, Math.min(0.95, clampedTop / vh)),
      rw: Math.max(0.05, Math.min(1.0, fw / vw)),
      rh: Math.max(0.05, Math.min(1.0, fh / vh)),
    };
  }

  function renderCameraViewfinder(app) {
    if (!app.ui.cameraViewfinder) return '';
    const mode = app.ui.cameraMode || 'photo';
    const zoom = app.ui.cameraZoom || '1x';
    const timerSec = app.ui.cameraTimer || 0;
    const countdown = app.ui.cameraCountdown || 0;
    const busy = !!app.ui.cameraCapturing;
    const flash = !!app.ui.cameraFlash;
    const frame = computeViewfinderFrame(app);
    const activeSim = app.state.game.activeSim || {};
    const onLotSims = (app.state.game.contacts || []).filter(c => c.onLot).slice(0, 5);
    const photos = app.state.photos || [];
    const lastPhoto = photos[0] || null;
    const modes = [
      { id: 'photo', label: '16:9 Фото' },
      { id: 'portrait', label: '3:4 Портрет' },
      { id: 'square', label: '1:1 Квадрат' },
      { id: 'selfie', label: 'Селфи' },
    ];
    const brColor = flash ? '#ffffff' : 'rgba(255, 255, 255, 0.92)';
    const arm = 28;
    const thk = 4;

    return `
      <!-- 4 corner L-brackets (each arm is a tiny hit-target so SetWindowRgn renders them while the entire frame interior stays 100% click-through to TS4!) -->
      <div class="vf-bracket hit-target" style="left:${frame.left}px;top:${frame.top}px;width:${arm}px;height:${thk}px;background:${brColor};"></div>
      <div class="vf-bracket hit-target" style="left:${frame.left}px;top:${frame.top}px;width:${thk}px;height:${arm}px;background:${brColor};"></div>

      <div class="vf-bracket hit-target" style="left:${frame.left + frame.width - arm}px;top:${frame.top}px;width:${arm}px;height:${thk}px;background:${brColor};"></div>
      <div class="vf-bracket hit-target" style="left:${frame.left + frame.width - thk}px;top:${frame.top}px;width:${thk}px;height:${arm}px;background:${brColor};"></div>

      <div class="vf-bracket hit-target" style="left:${frame.left}px;top:${frame.top + frame.height - thk}px;width:${arm}px;height:${thk}px;background:${brColor};"></div>
      <div class="vf-bracket hit-target" style="left:${frame.left}px;top:${frame.top + frame.height - arm}px;width:${thk}px;height:${arm}px;background:${brColor};"></div>

      <div class="vf-bracket hit-target" style="left:${frame.left + frame.width - arm}px;top:${frame.top + frame.height - thk}px;width:${arm}px;height:${thk}px;background:${brColor};"></div>
      <div class="vf-bracket hit-target" style="left:${frame.left + frame.width - thk}px;top:${frame.top + frame.height - arm}px;width:${thk}px;height:${arm}px;background:${brColor};"></div>

      <!-- Top compact HUD bar -->
      <div class="vf-top-bar hit-target">
        <span class="live-pill">● Видоискатель</span>
        <span style="font-size:11px;color:rgba(225,238,255,0.88);">Вращайте камеру в игре (ПКМ / WASD / Колесо)</span>
        <div class="vf-divider"></div>
        <span style="font-size:var(--text-caption);color:var(--text-dim);">Навести:</span>
        <button class="btn btn-sm" data-act="cam-focus-sim" data-sim="active">${esc(activeSim.firstName || 'Мой сим')}</button>
        ${onLotSims.map(c => `<button class="btn btn-sm" data-act="cam-focus-sim" data-sim="${esc(c.id)}">${esc(c.firstName || c.name)}</button>`).join('')}
        <button class="btn btn-sm" data-act="cam-toggle-tab" title="Переключить свободную камеру The Sims 4 (Tab)">🎥 Tab-камера</button>
        ${countdown > 0 ? `<span class="live-pill" style="background:rgba(239,68,68,0.35);border-color:#ff6b7a;color:#fff;">⏱ ${countdown}</span>` : ''}
        <button class="icon-btn" data-act="cam-exit" title="Выйти из режима съёмки (Esc)">${I.NAV.close}</button>
      </div>

      <!-- Bottom compact shutter & framing bar -->
      <div class="vf-bottom-bar hit-target">
        <div style="display:flex;gap:4px;">
          ${modes.map(m => `<button class="btn btn-sm ${mode === m.id ? 'btn-primary' : ''}" data-act="cam-mode" data-val="${m.id}">${m.label}</button>`).join('')}
        </div>
        <div class="vf-divider"></div>
        <div style="display:flex;gap:4px;">
          ${['1x', '1.5x', '2x'].map(z => `<button class="btn btn-sm ${zoom === z ? 'btn-primary' : ''}" data-act="cam-zoom" data-val="${z}">${z}</button>`).join('')}
        </div>
        <button class="btn btn-sm ${timerSec ? 'btn-primary' : ''}" data-act="cam-cycle-timer" title="Таймер спуска">${timerSec ? '⏱ ' + timerSec + 'с' : '⏱ 0с'}</button>
        <button class="shutter-btn vf-shutter" data-act="cam-shutter" ${busy ? 'disabled' : ''} title="Снять кадр в галерею"></button>
        <button class="btn btn-sm" data-act="cam-open-gallery" style="display:flex;align-items:center;gap:6px;" title="Открыть галерею">
          ${lastPhoto ? `<span style="width:24px;height:18px;border-radius:4px;overflow:hidden;display:inline-block;">${I.photoCanvasSvg(lastPhoto)}</span>` : '🖼'}
          <span>Галерея (${photos.length})</span>
        </button>
      </div>`;
  }

  return {
    renderSimMenu,
    renderSayModal,
    renderBubbles,
    renderSingleBubbleHtml,
    computeBubbleAnchor,
    renderApproachBanner,
    renderProfileModal,
    renderModSettingsPanel,
    computeViewfinderFrame,
    renderCameraViewfinder,
  };
})();
