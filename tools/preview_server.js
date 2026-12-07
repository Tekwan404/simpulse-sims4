// Local QA preview server mirroring SimPulse Python HTTP API for visual UI verification
const http = require('http');
const fs = require('fs');
const path = require('path');

const uiDir = path.resolve(__dirname, '..', 'dist', 'SimPulseOverlay', 'ui');
const bgShot = 'C:\\Users\\pokam\\.gemini\\antigravity\\brain\\9b6746e7-b8d7-4fb8-9248-5df7f79446ad\\captures\\01_ingame_live_ts4.jpg';

const state = {
  game: {
    inGame: true, inLiveMode: true, gameVersion: '1.130.60.1030',
    clock: { dayShort: 'Вс', dayFull: 'Воскресенье', timeStr: '20:07', hour: 20, minute: 7, isPaused: false, speed: 1 },
    lot: { name: 'Виллоу Крик · Центральный парк', world: 'Виллоу Крик' },
    activeSim: { id: '719194508495159311', name: 'Sofia Ervin', firstName: 'Sofia', mood: 'Внимательность', funds: 6732, traits: ['Амбициозная', 'Гурман', 'Творческая'], bio: 'Активный персонаж вашей семьи в The Sims 4.', accent: '#f472b6' },
    contacts: [
      { id: 'sim_1', name: 'Елена Соколова', firstName: 'Елена', mood: 'Счастье', onLot: true, friendship: 74, romance: 18, traits: ['Весёлая', 'Меломанка'], bio: 'Обожает уютные кофейни и прогулки в парке.', accent: '#ec6b8a', screenX: 0.49, screenY: 0.44 },
      { id: 'sim_2', name: 'Марк Громов', firstName: 'Марк', mood: 'Уверенность', onLot: true, friendship: 62, romance: 0, traits: ['Мастер', 'Гурман'], bio: 'Играет в шахматы в парке по вечерам.', accent: '#46b99c', screenX: 0.64, screenY: 0.46 },
      { id: 'sim_3', name: 'Алиса Ветрова', firstName: 'Алиса', mood: 'Вдохновение', onLot: false, friendship: 51, romance: 5, traits: ['Книжный червь'], bio: 'Журналистка из Сан Мишуно.', accent: '#9b72f2', screenX: 0.36, screenY: 0.42 },
    ],
  },
  settings: { animations: true, bubbleSize: 'medium', bubbleDuration: 12, bubbleOpacity: 0.94, topNotifications: true, phoneTheme: 'midnight', phoneCase: 'titanium', soundEnabled: true, language: 'ru' },
  threads: {},
  diary: [
    { id: 'demo-1', simIds: ['sim_2'], simNames: ['Марк Громов'], source: 'lot', text: 'Отличная партия в шахматы!', replyText: 'Спасибо, в следующий раз сыграем реванш.', timestamp: Math.floor(Date.now()/1000)-3600, gameTime: 'Вс 19:10', lotName: 'Центральный парк', isDemo: true }
  ],
  photos: [
    { id: 'ph-1', title: 'Сумерки у набережной', mode: 'photo', lotName: 'Виллоу Крик · Парк', dateLabel: 'Сегодня · 19:20', participants: ['Sofia Ervin', 'Елена Соколова'], favorite: true, inMemory: true, palette: ['#162447','#1f4068','#e43f5a','#f6c90e'], caption: 'Тёплый свет фонарей после дождя.' },
    { id: 'ph-2', title: 'Кофе на веранде', mode: 'selfie', lotName: 'Домашний участок', dateLabel: 'Вчера · 10:05', participants: ['Sofia Ervin'], favorite: false, inMemory: false, palette: ['#2b2e4a','#e84545','#903749','#f8b500'], caption: 'Спокойное утро.' },
  ],
  notes: { world: 'Город живёт спокойным ритмом (Демо).', lot: 'Центральный парк Виллоу Крик (Демо).', household: 'Семья Sofia Ervin (Демо).' },
  bios: {}, rooms: [{ id: 'r1', name: 'Вечерний Виллоу Крик', host: 'Елена Соколова', members: ['Елена Соколова', 'Марк Громов'], status: 'Открыта · Демо', topic: 'Прогулка' }],
  timers: [{ id: 't1', title: 'Позвонить соседу', minutes: 15, remainingSec: 900, active: true, notifyText: 'Пора проверить сообщения!' }],
  socialPosts: [{ id: 'p1', tab: 'for_you', author: 'Елена Соколова', time: '12 мин назад', lot: 'Виллоу Крик', text: 'В парке сегодня невероятный закат!', likes: 24, comments: [] }],
  bank: { balance: 14850, transactions: [{ id: 'tx1', type: 'in', title: 'Гонорар', person: 'Студия Виллоу', amount: 2400, date: 'Сегодня' }], loans: [{ id: 'l1', title: 'Ипотека (Демо)', remaining: 8200, rate: '4.5%', nextPayment: 420 }] },
  events: [],
};

const mimes = { '.html':'text/html; charset=utf-8', '.css':'text/css; charset=utf-8', '.js':'application/javascript; charset=utf-8', '.jpg':'image/jpeg', '.svg':'image/svg+xml' };

http.createServer((req, res) => {
  const url = req.url.split('?')[0];
  res.setHeader('Access-Control-Allow-Origin', '*');
  if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return; }

  const readBody = (cb) => { let d=''; req.on('data',c=>d+=c); req.on('end',()=>{ try{cb(JSON.parse(d||'{}'));}catch{cb({});} }); };
  const sendJson = (o) => { const b=Buffer.from(JSON.stringify(o),'utf8'); res.writeHead(200,{'Content-Type':'application/json; charset=utf-8'}); res.end(b); };

  if (url === '/api/state') { const ev = state.events.splice(0); return sendJson({ ...state, events: ev }); }
  if (url === '/api/settings') return readBody(b => { Object.assign(state.settings, b); sendJson({ ok: true, settings: state.settings }); });
  if (url === '/api/game/pause') return readBody(() => { state.game.clock.isPaused = true; sendJson({ ok: true, wasPaused: false }); });
  if (url === '/api/game/restore_speed') return readBody(() => { state.game.clock.isPaused = false; sendJson({ ok: true }); });
  if (url === '/api/chat/create_group') return readBody(b => {
    const id = 'grp-' + Date.now();
    const th = { id, title: b.title || b.participants.map(p=>p.firstName).join(', '), isGroup: true, participants: b.participants, unread: 0, messages: [] };
    state.threads[id] = th;
    sendJson({ ok: true, thread: th });
  });
  if (url === '/api/chat/send') return readBody(b => {
    if (b.simulateError) return sendJson({ ok: false, error: 'Тестовая ошибка отправки. Текст сохранён.' });
    let th = state.threads[b.threadId];
    if (!th) { th = { id: b.threadId, title: b.title, isGroup: !!b.isGroup, participants: b.participants, unread: 0, messages: [] }; state.threads[b.threadId] = th; }
    const now = Math.floor(Date.now()/1000);
    th.messages.push({ id: 'm'+now, senderId: 'active', senderName: 'Sofia Ervin', text: b.text, timeLabel: '20:07', ts: now, inviteCard: b.inviteCard, attachment: b.attachment });
    const p = (b.participants && b.participants[0]) || { id: 'sim_1', name: 'Елена Соколова' };
    const rText = 'Привет! Очень рада твоему сообщению — давай встретимся у фонтана в парке!';
    th.messages.push({ id: 'r'+now, senderId: p.id, senderName: p.name, text: rText, timeLabel: '20:07', ts: now+1 });
    state.diary.unshift({ id: 'd'+now, simIds: b.participants.map(x=>x.id), simNames: b.participants.map(x=>x.name), source: 'phone', text: b.text, replyText: rText, replyAuthor: p.name, timestamp: now, gameTime: 'Вс 20:07', lotName: state.game.lot.name, isDemo: false });
    sendJson({ ok: true, thread: th });
  });
  if (url === '/api/lot/say') return readBody(b => {
    state.game.clock.isPaused = false;
    const now = Math.floor(Date.now()/1000);
    const bubbles = (b.targets || []).map((t, i) => {
      const rText = 'Замечательный вечер в Виллоу Крик! Рад(а) пообщаться с тобой лично.';
      state.diary.unshift({ id: 'dl'+now+i, simIds: [t.id], simNames: [t.name], source: 'lot', text: b.text, replyText: rText, replyAuthor: t.name, timestamp: now, gameTime: 'Вс 20:08', lotName: state.game.lot.name, isDemo: false });
      return { id: 'b'+now+i, simId: t.id, simName: t.name, text: rText };
    });
    sendJson({ ok: true, bubbles });
  });
  if (url === '/api/photos/capture') return readBody(b => {
    const ph = { id: 'ph-'+Date.now(), title: 'Снимок · Центральный парк', mode: b.mode||'photo', lotName: state.game.lot.name, dateLabel: 'Только что · 20:08', participants: ['Sofia Ervin'], favorite: false, inMemory: false, palette: ['#0f2027','#203a43','#2c5364','#76b852'], caption: 'Демо-снимок камеры SimPulse.' };
    state.photos.unshift(ph);
    sendJson({ ok: true, photo: ph });
  });
  if (url === '/api/photos/action') return readBody(b => {
    const ph = state.photos.find(p => p.id === b.photoId);
    if (ph && b.action === 'favorite') ph.favorite = !ph.favorite;
    if (ph && b.action === 'memory') ph.inMemory = true;
    sendJson({ ok: true, photo: ph });
  });
  if (url === '/bg.jpg' && fs.existsSync(bgShot)) { res.writeHead(200, {'Content-Type':'image/jpeg'}); return fs.createReadStream(bgShot).pipe(res); }

  if (url === '/qa') {
    const html = fs.readFileSync(path.join(uiDir, 'index.html'), 'utf8')
      .replace('</head>', '<style>body{background:linear-gradient(135deg,#1d334a,#294d3b);}</style></head>')
      .replace('href="css/styles.css"', 'href="/ui/css/styles.css"')
      .replace(/src="js\//g, 'src="/ui/js/');
    res.writeHead(200, {'Content-Type':'text/html; charset=utf-8'});
    return res.end(html);
  }

  let rel = url.startsWith('/ui/') ? url.slice(4) : url.slice(1);
  if (!rel) rel = 'index.html';
  const full = path.join(uiDir, rel);
  if (fs.existsSync(full) && fs.statSync(full).isFile()) {
    res.writeHead(200, {'Content-Type': mimes[path.extname(full)] || 'application/octet-stream'});
    fs.createReadStream(full).pipe(res);
  } else { res.writeHead(404); res.end('Not found'); }
}).listen(41937, '127.0.0.1', () => console.log('QA preview server listening on http://127.0.0.1:41937/qa'));
