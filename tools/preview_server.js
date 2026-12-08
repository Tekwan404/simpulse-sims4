// Local QA preview server mirroring SimPulse Python HTTP API for visual & E2E UI verification
const http = require('http');
const fs = require('fs');
const path = require('path');

const uiSrcDir = path.resolve(__dirname, '..', 'ui');
const uiDistDir = path.resolve(__dirname, '..', 'dist', 'SimPulseOverlay', 'ui');
const uiDir = fs.existsSync(uiSrcDir) ? uiSrcDir : uiDistDir;

let savedSpeed = null;
let callSeq = 0;
let approachSeq = 0;
let aiDelayMs = 200;
let callMode = 'confirm'; // 'confirm' | 'fail' | 'cancel_during_active'
let approachMode = 'immediate'; // 'immediate' | 'walk_then_start' | 'route_blocked'
let simMotion = false;
let motionAngle = 0;

const state = {
  game: {
    inGame: true, inLiveMode: true, gameVersion: '1.130.60.1030',
    clock: { dayShort: 'Вс', dayFull: 'Воскресенье', timeStr: '20:07', hour: 20, minute: 7, isPaused: false, speed: 2 },
    lot: { name: 'Виллоу Крик · Центральный парк', world: 'Виллоу Крик' },
    activeSim: {
      id: '719194508495159311', name: 'Sofia Ervin', firstName: 'Sofia', gender: 'female', mood: 'Внимательность',
      funds: 6732, traits: ['Амбициозная', 'Гурман', 'Творческая'],
      bio: 'Активный персонаж вашей семьи в The Sims 4.', accent: '#f472b6',
      screenX: 0.34, screenY: 0.48, onScreen: true,
    },
    contacts: [
      { id: 'sim_1', name: 'Елена Соколова', firstName: 'Елена', gender: 'female', mood: 'Счастье', onLot: true, distance: 2.1, inChatGroup: true, isAcquaintance: true, hasRelationship: true, friendship: 74, romance: 18, relBits: ['Хорошие друзья'], traits: ['Весёлая', 'Меломанка'], bio: 'Обожает уютные кофейни и прогулки в парке.', accent: '#ec6b8a', screenX: 0.64, screenY: 0.44, onScreen: true },
      { id: 'sim_2', name: 'Марк Громов', firstName: 'Марк', gender: 'male', mood: 'Уверенность', onLot: true, distance: 14.8, inChatGroup: false, isAcquaintance: true, hasRelationship: true, friendship: 62, romance: 0, relBits: ['Друзья'], traits: ['Мастер', 'Гурман'], bio: 'Играет в шахматы в парке по вечерам.', accent: '#46b99c', screenX: 0.78, screenY: 0.42, onScreen: true },
      { id: 'sim_stranger', name: 'Случайный Прохожий', firstName: 'Прохожий', gender: 'male', mood: 'Обычное', onLot: true, distance: 6.0, inChatGroup: false, isAcquaintance: false, hasRelationship: false, friendship: null, romance: null, relBits: [], traits: ['Неизвестно'], bio: 'Незнакомец на участке.', accent: '#64748b', screenX: 0.22, screenY: 0.48, onScreen: true },
      { id: 'sim_3', name: 'Алиса Ветрова', firstName: 'Алиса', gender: 'female', mood: 'Вдохновение', onLot: false, distance: null, inChatGroup: false, isAcquaintance: true, hasRelationship: true, friendship: 51, romance: 5, relBits: ['Знакомые'], traits: ['Книжный червь'], bio: 'Журналистка из Сан Мишуно.', accent: '#9b72f2', screenX: 0.36, screenY: 0.42, onScreen: false },
    ],
  },
  settings: { animations: true, bubbleSize: 'medium', bubbleDuration: 12, textSpeed: 1.0, bubbleOpacity: 0.94, topNotifications: true, phoneTheme: 'midnight', phoneCase: 'titanium', soundEnabled: false, language: 'ru', useNativeSimMenu: false },
  threads: {},
  diary: [
    { id: 'demo-1', simIds: ['sim_1'], simNames: ['Елена Соколова'], source: 'lot', text: 'Отличный кофе сегодня!', replyText: 'Согласна, уютное место.', timestamp: Math.floor(Date.now() / 1000) - 1800, gameTime: 'Вс 19:40', lotName: 'Центральный парк', isDemo: false },
    { id: 'demo-2', simIds: ['sim_2'], simNames: ['Марк Громов'], source: 'lot', text: 'Отличная партия в шахматы!', replyText: 'Спасибо, в следующий раз сыграем реванш.', timestamp: Math.floor(Date.now() / 1000) - 3600, gameTime: 'Вс 19:10', lotName: 'Центральный парк', isDemo: false }
  ],
  promises: [
    { id: 'pr-1', simId: 'sim_1', simName: 'Елена Соколова', title: 'Сходить вместе в кофейню завтра', status: 'pending' },
    { id: 'pr-2', simId: 'sim_2', simName: 'Марк Громов', title: 'Сыграть реванш в шахматы в пятницу', status: 'pending' },
  ],
  rumors: [
    { id: 'rm-1', summary: 'В Виллоу Крик скоро откроется ночной фестиваль фонарей.', time: 'Сегодня' },
  ],
  photos: [],
  notes: { world: 'Город живёт спокойным ритмом.', lot: 'Центральный парк Виллоу Крик.', household: 'Семья Sofia Ervin.' },
  bios: {}, rooms: [], timers: [], socialPosts: [],
  bank: { transactions: [], processedKeys: [] },
  approach: null,
  phoneCall: null,
  events: [],
};

setInterval(() => {
  if (!simMotion) return;
  motionAngle += 0.25;
  state.game.activeSim.screenX = Number((0.34 + Math.sin(motionAngle) * 0.08).toFixed(4));
  state.game.activeSim.screenY = Number((0.48 + Math.cos(motionAngle) * 0.05).toFixed(4));
  state.game.contacts[0].screenX = Number((0.64 + Math.cos(motionAngle) * 0.09).toFixed(4));
  state.game.contacts[0].screenY = Number((0.44 + Math.sin(motionAngle) * 0.06).toFixed(4));
}, 120);

const mimes = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'application/javascript; charset=utf-8', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml' };

http.createServer((req, res) => {
  const url = req.url.split('?')[0];
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
  if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return; }

  const readBody = (cb) => { let d = ''; req.on('data', c => d += c); req.on('end', () => { try { cb(JSON.parse(d || '{}')); } catch { cb({}); } }); };
  const sendJson = (o) => { const b = Buffer.from(JSON.stringify(o), 'utf8'); res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' }); res.end(b); };

  if (url.startsWith('/api/portrait/')) {
    const id = url.slice('/api/portrait/'.length).replace(/\.jpg$/i, '');
    // Serve a minimal valid JPEG for sim_1 & activeSim; 404 for sim_2 to test initials fallback
    if (id === 'sim_1' || id === '719194508495159311') {
      const tinyJpg = Buffer.from(
        '/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=',
        'base64'
      );
      res.writeHead(200, { 'Content-Type': 'image/jpeg', 'Cache-Control': 'no-store' });
      return res.end(tinyJpg);
    }
    res.writeHead(404);
    return res.end();
  }
  if (url === '/api/state') {
    const ev = state.events.splice(0);
    return sendJson({ ...state, events: ev });
  }
  if (url === '/api/anchors') {
    const contacts = {};
    for (const c of state.game.contacts) {
      contacts[c.id] = { screenX: c.screenX, screenY: c.screenY, onScreen: c.onScreen, onLot: c.onLot, distance: c.distance, inChatGroup: c.inChatGroup };
    }
    return sendJson({
      activeSim: { id: state.game.activeSim.id, screenX: state.game.activeSim.screenX, screenY: state.game.activeSim.screenY, onScreen: state.game.activeSim.onScreen },
      contacts,
      cameraReady: true,
      ts: Date.now() / 1000,
    });
  }
  if (url === '/api/viewport') return readBody(() => sendJson({ ok: true }));
  if (url === '/api/qa/config') return readBody(b => {
    if (typeof b.speed === 'number') {
      state.game.clock.speed = b.speed;
      state.game.clock.isPaused = (b.speed === 0);
      savedSpeed = null;
    }
    if (typeof b.aiDelayMs === 'number') aiDelayMs = b.aiDelayMs;
    if (b.callMode) callMode = b.callMode;
    if (b.approachMode) approachMode = b.approachMode;
    if (typeof b.simMotion === 'boolean') simMotion = b.simMotion;
    if (b.pushEvent) state.events.push(b.pushEvent);
    sendJson({ ok: true, clock: state.game.clock, aiDelayMs, callMode, approachMode, simMotion });
  });

  if (url === '/api/camera/focus') return readBody(b => {
    const c = state.game.contacts.find(x => x.id === b.simId);
    sendJson({ ok: true, focused: b.simId || 'active', name: c ? c.firstName : state.game.activeSim.firstName });
  });
  if (url === '/api/photos/capture') return readBody(b => {
    const p = {
      id: 'ph_' + Date.now(),
      title: 'Кадр · ' + (b.mode || 'photo'),
      mode: b.mode || 'photo',
      lotName: state.game.lot.name,
      dateLabel: 'Вс 20:07',
      participants: b.participants || [state.game.activeSim.name],
      favorite: false,
      inMemory: false,
      imageUrl: '/api/portrait/sim_1.jpg',
      caption: 'Снято через видоискатель SimPulse.',
    };
    state.photos.unshift(p);
    sendJson({ ok: true, photo: p });
  });
  if (url === '/api/bank/transfer') return readBody(b => {
    const amt = parseInt(b.amount || 0, 10);
    const tkey = String(b.transferId || '');
    if (tkey && state.bank.processedKeys.includes(tkey)) {
      return sendJson({ ok: true, duplicate: true, funds: state.game.activeSim.funds });
    }
    const c = state.game.contacts.find(x => x.id === b.simId);
    if (!c || !c.isAcquaintance) return sendJson({ ok: false, error: 'Переводы доступны только знакомым симам.' });
    if (amt < 1) return sendJson({ ok: false, error: 'Укажите сумму больше §0.' });
    if (amt > state.game.activeSim.funds) return sendJson({ ok: false, error: 'Недостаточно средств в бюджете семьи.' });
    state.game.activeSim.funds -= amt;
    if (tkey) state.bank.processedKeys.push(tkey);
    const tx = { id: 'tx_' + Date.now(), type: 'out', title: 'Перевод симу', simId: c.id, person: c.name, amount: -amt, date: 'Вс 20:07', isDemo: false };
    state.bank.transactions.unshift(tx);
    sendJson({ ok: true, duplicate: false, tx, funds: state.game.activeSim.funds, recipientName: c.name, reaction: `Ого, спасибо огромное за перевод §${amt}! Очень выручила!` });
  });
  if (url.startsWith('/api/sim/profile')) {
    const u = new URL(req.url, 'http://127.0.0.1');
    const sid = u.searchParams.get('simId') || '';
    const active = state.game.activeSim;
    const found = (!sid || sid === active.id) ? active : state.game.contacts.find(c => c.id === sid);
    if (!found) return sendJson({ ok: false, profile: null });
    const enriched = Object.assign({
      age: 'Молодой',
      ageKey: 'YOUNGADULT',
      isAdult: true,
      isMinor: false,
      householdName: 'Эрвин',
      sameHousehold: found.id === 'sim_1',
      isSpouse: found.id === 'sim_1',
      isInLove: found.id === 'sim_1',
      spouseName: found.id === 'sim_1' ? active.name : '',
      knownTraits: found.traits || ['Весёлая', 'Добрая'],
    }, found);
    return sendJson({ ok: true, profile: enriched });
  }
  if (url.startsWith('/api/sim/relations')) {
    const u = new URL(req.url, 'http://127.0.0.1');
    const sid = u.searchParams.get('simId') || '';
    const active = state.game.activeSim;
    if (!sid || sid === active.id) {
      const links = state.game.contacts
        .filter(c => c.isAcquaintance)
        .map(c => ({ ...c, sharedHistory: state.diary.filter(d => (d.simIds || []).includes(c.id)).slice(0, 4), sharedRumors: [] }));
      return sendJson({ ok: true, subject: active, links });
    }
    const subj = state.game.contacts.find(c => c.id === sid);
    if (!subj) return sendJson({ ok: true, subject: { id: sid, name: 'Персонаж' }, links: [] });
    if (!subj.isAcquaintance) {
      return sendJson({ ok: true, subject: subj, links: [] });
    }
    const links = [
      {
        id: active.id,
        name: active.name,
        firstName: active.firstName,
        accent: active.accent,
        friendship: subj.friendship,
        romance: subj.romance,
        relBits: subj.relBits || ['Друзья'],
        sentiments: [],
        sharedHistory: state.diary.filter(d => (d.simIds || []).includes(subj.id)).slice(0, 4),
        sharedRumors: [],
      },
    ];
    return sendJson({ ok: true, subject: subj, links });
  }
  if (url === '/api/ai/story') return readBody(b => {
    const t = b.targetSim || state.game.contacts[0];
    const active = state.game.activeSim;
    const isSelf = t.id === active.id;
    const proposer = isSelf ? (state.game.contacts.find(c => c.isAcquaintance) || active) : t;
    const pFirst = proposer.firstName || proposer.name.split(' ')[0];
    sendJson({
      ok: true,
      moment: {
        id: 'story_' + Date.now(),
        proposerId: proposer.id,
        proposerName: proposer.name,
        proposerFirstName: pFirst,
        recipientId: active.id,
        recipientName: active.name,
        recipientFirstName: active.firstName,
        isSolo: false,
        location: 'Домашний участок',
        title: `Встреча с ${pFirst}`,
        proposal: `${proposer.name} предлагает ${active.firstName} зайти сегодня домой к 19:00 на чай или договориться испечь торт вместе.`,
        choices: [
          { id: 'accept_visit', label: `Пригласить ${pFirst} домой сегодня в 19:00`, outcomeLabel: 'Запланирует визит на 19:00, создаст авто-план и +3 к дружбе', effectType: 'schedule_visit', visitDestination: 'home', visitHour: 19, visitMinute: 0, promiseTitle: `${pFirst} зайдёт на чай в 19:00`, friendshipDelta: 3 },
          { id: 'make_plan', label: `Договориться испечь торт вместе с ${pFirst}`, outcomeLabel: 'Добавит отдельный план «Испечь торт вместе» и +2 к дружбе', effectType: 'create_promise', promiseTitle: `Испечь торт вместе с ${pFirst}`, friendshipDelta: 2 },
          { id: 'decline', label: 'Вежливо перенести на другой день', outcomeLabel: 'Сохранит отказ без новых планов (-1 к дружбе)', effectType: 'decline', friendshipDelta: -1 },
        ],
        mode: 'fallback',
      },
    });
  });
  if (url === '/api/story/choose') return readBody(b => {
    const ch = b.choice || {};
    const m = b.moment || {};
    if (ch.effectType === 'schedule_visit' || ch.effectType === 'create_promise') {
      state.promises.unshift({
        id: 'prm_' + Date.now(),
        simId: m.proposerId || 'sim_1',
        simName: m.proposerName || 'Елена Соколова',
        actorSimId: state.game.activeSim.id,
        actorSimName: state.game.activeSim.name,
        title: ch.promiseTitle || ch.label || 'Совместный план',
        status: ch.effectType === 'schedule_visit' ? 'scheduled' : 'pending',
        gameTime: 'Вс 20:07',
        kind: ch.effectType === 'schedule_visit' ? 'visit' : 'cooking',
        verifyMode: ch.effectType === 'schedule_visit' ? 'auto_visit' : 'auto_activity',
        statusDetail: ch.effectType === 'schedule_visit' ? 'Ожидает прибытия на участок (подтвердится игрой)' : 'Отмечается вручную или после готовки',
      });
    }
    sendJson({
      ok: true,
      resultText: ch.effectType === 'schedule_visit'
        ? 'Запланирован визит на сегодня, 19:00 · дружба +3'
        : (ch.effectType === 'create_promise' ? `Создан план «${ch.promiseTitle || ch.label}» · дружба +2` : 'Выбор сохранён без новых планов'),
      appliedFriendshipDelta: ch.friendshipDelta || 0,
    });
  });
  if (url === '/api/promises/status') return readBody(b => {
    const pr = state.promises.find(x => x.id === b.promiseId);
    if (pr) {
      pr.status = b.status || 'kept';
      pr.statusDetail = b.status === 'kept' ? 'Отмечено выполненным вручную' : 'Отменено вручную';
    }
    sendJson({ ok: true, status: b.status, appliedFriendshipDelta: b.status === 'kept' ? 5 : 0 });
  });
  if (url === '/api/settings') return readBody(b => { Object.assign(state.settings, b); sendJson({ ok: true, settings: state.settings }); });
  if (url === '/api/game/pause') return readBody(() => {
    if (savedSpeed === null) {
      savedSpeed = state.game.clock.isPaused ? 0 : (state.game.clock.speed || 1);
    }
    const wasPaused = (savedSpeed === 0);
    if (!wasPaused) {
      state.game.clock.isPaused = true;
      state.game.clock.speed = 0;
    }
    sendJson({ ok: true, wasPaused, savedSpeed });
  });
  if (url === '/api/game/restore_speed') return readBody(() => {
    if (savedSpeed === null) return sendJson({ ok: true, restored: false });
    const s = savedSpeed;
    savedSpeed = null;
    if (s !== 0) {
      state.game.clock.speed = s;
      state.game.clock.isPaused = false;
    } else {
      state.game.clock.speed = 0;
      state.game.clock.isPaused = true;
    }
    sendJson({ ok: true, restored: true, speed: s });
  });
  if (url === '/api/game/native_sim_menu') return readBody(() => sendJson({ ok: true, replayed: true }));

  if (url === '/api/call/accept') return readBody(b => {
    callSeq += 1;
    const cid = 'call_' + callSeq;
    if (callMode === 'fail') {
      state.phoneCall = { id: cid, caller: b.caller, status: 'starting', reasonCode: null, reasonText: null };
      setTimeout(() => {
        if (state.phoneCall && state.phoneCall.id === cid) {
          state.phoneCall.status = 'failed';
          state.phoneCall.reasonCode = 'user_cancel';
          state.phoneCall.reasonText = 'Звонок отменён в очереди действий.';
        }
      }, 450);
      return sendJson({ ok: true, callId: cid, status: 'starting' });
    }
    state.phoneCall = { id: cid, caller: b.caller, status: 'starting', reasonCode: null, reasonText: null };
    setTimeout(() => {
      if (state.phoneCall && state.phoneCall.id === cid && state.phoneCall.status === 'starting') {
        state.phoneCall.status = 'active';
        state.phoneCall.startedAt = Date.now() / 1000;
        if (callMode === 'cancel_during_active') {
          setTimeout(() => {
            if (state.phoneCall && state.phoneCall.id === cid && state.phoneCall.status === 'active') {
              state.phoneCall.status = 'ended';
              state.phoneCall.reasonCode = 'user_cancel';
              state.phoneCall.reasonText = 'Звонок отменён в игре.';
            }
          }, 900);
        }
      }
    }, 550);
    return sendJson({ ok: true, callId: cid, status: 'starting' });
  });
  if (url === '/api/call/decline') return readBody(() => sendJson({ ok: true, faceToFacePreserved: true }));
  if (url === '/api/call/end') return readBody(() => { state.phoneCall = null; sendJson({ ok: true }); });
  if (url === '/api/call/clear') return readBody(() => { state.phoneCall = null; sendJson({ ok: true }); });

  if (url === '/api/lot/approach') return readBody(b => {
    const primary = (b.targets && b.targets[0]) || state.game.contacts[0];
    if (approachMode === 'immediate') {
      return sendJson({ ok: true, approachId: 'immediate', status: 'started', distance: primary.distance || 2.1 });
    }
    approachSeq += 1;
    const aid = 'ap_' + approachSeq;
    state.approach = { id: aid, simId: primary.id, targetName: primary.name, status: 'approaching', distance: primary.distance || 14.8, reasonCode: null, reasonText: null };
    setTimeout(() => {
      if (!state.approach || state.approach.id !== aid) return;
      if (approachMode === 'route_blocked') {
        state.approach.status = 'failed';
        state.approach.reasonCode = 'route_blocked';
        state.approach.reasonText = `Путь к ${primary.name} заблокирован — сим не смог подойти.`;
      } else {
        state.approach.status = 'started';
        state.approach.distance = 2.0;
      }
    }, 650);
    return sendJson({ ok: true, approachId: aid, status: 'approaching', distance: state.approach.distance });
  });
  if (url === '/api/lot/approach/cancel') return readBody(() => { state.approach = null; sendJson({ ok: true }); });
  if (url === '/api/lot/approach/clear') return readBody(() => { state.approach = null; sendJson({ ok: true }); });

  if (url === '/api/lot/say') return readBody(b => {
    setTimeout(() => {
      const now = Math.floor(Date.now() / 1000);
      const bubbles = (b.targets || []).map((t, i) => {
        const rText = 'Замечательный вечер в Виллоу Крик! Очень рада пообщаться с тобой лично и обсудить планы.';
        state.diary.unshift({ id: 'dl' + now + i, simIds: [t.id], simNames: [t.name], source: 'lot', text: b.text, replyText: rText, replyAuthor: t.name, timestamp: now, gameTime: 'Вс 20:08', lotName: state.game.lot.name, isDemo: false });
        return { id: 'b' + Date.now() + i, simId: t.id, simName: t.name, text: rText, emotion: 'happy', friendshipDelta: 3, followUps: ['Пойдём за кофе?', 'Как твои дела?'] };
      });
      sendJson({ ok: true, bubbles });
    }, aiDelayMs);
  });

  if (url === '/api/chat/send') return readBody(b => {
    if (b.simulateError) return sendJson({ ok: false, error: 'Тестовая ошибка отправки. Текст сохранён.' });
    setTimeout(() => {
      let th = state.threads[b.threadId];
      if (!th) { th = { id: b.threadId, title: b.title, isGroup: !!b.isGroup, participants: b.participants, unread: 0, messages: [] }; state.threads[b.threadId] = th; }
      const now = Math.floor(Date.now() / 1000);
      th.messages.push({ id: 'm' + now, senderId: 'active', senderName: 'Sofia Ervin', text: b.text, timeLabel: '20:07', ts: now, inviteCard: b.inviteCard, attachment: b.attachment });
      const p = (b.participants && b.participants[0]) || { id: 'sim_1', name: 'Елена Соколова' };
      const lowTxt = String(b.text || '').toLowerCase();
      let rText = 'Привет! Очень рада твоему сообщению — давай встретимся у фонтана в парке!';
      let sysVisit = null;
      if (/приход|в\s+гост|домой|18:00/.test(lowTxt)) {
        rText = 'Согласна на все сто! Буду к шести.';
        th._scheduledVisit = { id: 'vis_' + now, displayWhen: 'сегодня, 18:00' };
        sysVisit = { id: 'sys_' + now, type: 'system_visit', senderId: 'system', senderName: 'SimPulse', text: 'Визит запланирован на сегодня, 18:00', visitId: th._scheduledVisit.id, visitStatus: 'scheduled', timeLabel: '20:07', ts: now + 2 };
      } else if (/жду/.test(lowTxt) && th._scheduledVisit) {
        rText = `Уже собираюсь! Как и договорились — буду ${th._scheduledVisit.displayWhen}.`;
      }
      const reply = { id: 'r' + now, senderId: p.id, senderName: p.name, text: rText, timeLabel: '20:07', ts: now + 1 };
      th.messages.push(reply);
      if (sysVisit) th.messages.push(sysVisit);
      sendJson({ ok: true, thread: th, replies: [reply], scheduledVisit: th._scheduledVisit || null, timings: { totalMs: aiDelayMs } });
    }, aiDelayMs);
  });

  if (url === '/qa') {
    const qaBar = `
<div id="qa-toolbar" style="position:fixed;top:8px;left:8px;z-index:9999;display:flex;flex-wrap:wrap;gap:5px;max-width:780px;padding:6px 8px;border-radius:10px;background:rgba(10,16,30,0.92);border:1px solid rgba(255,255,255,0.2);font-family:Segoe UI,sans-serif;font-size:11px;color:#fff;pointer-events:auto;">
  <button id="qa-open-distant" style="padding:3px 7px;cursor:pointer;">1. Distant Menu</button>
  <button id="qa-cfg-blocked" style="padding:3px 7px;cursor:pointer;">2. Cfg Blocked Spd2</button>
  <button id="qa-push-stale" style="padding:3px 7px;cursor:pointer;">3. Stale Menu Event</button>
  <button id="qa-cfg-paused" style="padding:3px 7px;cursor:pointer;">4. Cfg Paused</button>
  <button id="qa-open-say-near" style="padding:3px 7px;cursor:pointer;">5. Open Say Elena</button>
  <button id="qa-cfg-dual" style="padding:3px 7px;cursor:pointer;">6. Cfg Dual+Motion Spd2</button>
  <button id="qa-call-confirm" style="padding:3px 7px;cursor:pointer;">7. Call Confirm</button>
  <button id="qa-call-fail" style="padding:3px 7px;cursor:pointer;">8. Call Fail</button>
  <button id="qa-open-settings" style="padding:3px 7px;cursor:pointer;">9. Mod Settings</button>
  <button id="qa-open-slow-dm" style="padding:3px 7px;cursor:pointer;">10. Slow DM (1.8s)</button>
  <button id="qa-open-profile-elena" style="padding:3px 7px;cursor:pointer;">11. Profile Elena</button>
  <button id="qa-open-bank" style="padding:3px 7px;cursor:pointer;">12. SimBank</button>
  <button id="qa-open-camera" style="padding:3px 7px;cursor:pointer;">13. Camera VF</button>
  <span id="qa-status" style="margin-left:6px;color:#9ec5ff;">ready</span>
</div>
<script>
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
    a.ui.phoneStack = [{ screen: 'home' }, { screen: 'chats' }, { screen: 'chat', threadId: tid }];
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
</script>`;
    const html = fs.readFileSync(path.join(uiDir, 'index.html'), 'utf8')
      .replace('</head>', '<style>body{background:linear-gradient(135deg,#1d334a,#294d3b);}</style></head>')
      .replace('</body>', qaBar + '</body>')
      .replace('href="css/styles.css"', 'href="/ui/css/styles.css"')
      .replace(/src="js\//g, 'src="/ui/js/');
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end(html);
  }

  let rel = url.startsWith('/ui/') ? url.slice(4) : url.slice(1);
  if (!rel) rel = 'index.html';
  const full = path.join(uiDir, rel);
  if (fs.existsSync(full) && fs.statSync(full).isFile()) {
    res.writeHead(200, { 'Content-Type': mimes[path.extname(full)] || 'application/octet-stream', 'Cache-Control': 'no-store' });
    fs.createReadStream(full).pipe(res);
  } else { res.writeHead(404); res.end('Not found'); }
}).listen(41937, '127.0.0.1', () => console.log('QA preview server listening on http://127.0.0.1:41937/qa (uiDir=' + uiDir + ')'));
