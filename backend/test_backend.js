// End-to-end automated test suite for SimPulse Backend (SQLite + OpenAI-compat AI + Feed + Rooms + WebSocket)
'use strict';

const assert = require('assert');
const http = require('http');
const net = require('net');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { createServer } = require('./src/server');

async function startMockLLM(port) {
  const srv = http.createServer((req, res) => {
    let raw = '';
    req.on('data', c => raw += c);
    req.on('end', () => {
      const body = JSON.parse(raw || '{}');
      const lastMsg = (body.messages && body.messages[body.messages.length - 1] && body.messages[body.messages.length - 1].content) || '';
      const sysMsg = (body.messages && body.messages[0] && body.messages[0].content) || '';
      let content = JSON.stringify({
        reply: 'Привет от реального AI-движка SimPulse! Отличная идея сыграть в шахматы.',
        emotion: 'flirty',
        friendshipDelta: 6,
        romanceDelta: 4,
        action: 'hug',
        newFact: 'Любит играть в шахматы в парке',
        promise: 'Сыграть партию в шахматы завтра вечером',
        followUps: ['Сыграем партию?', 'Пойдём за кофе'],
      });
      if (sysMsg.includes('innerThought')) {
        content = JSON.stringify({
          innerThought: '«Какой приятный вечер в Виллоу Крик!»',
          contextSummary: 'Отличное настроение для беседы.',
          topics: ['Парк', 'Кофе', 'Выходные'],
        });
      } else if (sysMsg.includes('"choices"')) {
        content = JSON.stringify({
          title: 'Огни набережной',
          prompt: 'Елена предлагает заглянуть в новую кофейню у реки.',
          choices: ['Пойти сейчас', 'Позвать Марка', 'Перенести на завтра'],
        });
      } else if (sysMsg.includes('relationshipSummary')) {
        content = JSON.stringify({
          relationshipSummary: 'Sofia и Елена быстро нашли общий язык в парке Виллоу Крик и регулярно общаются.',
          turningPoints: [{ title: 'Первая партия в шахматы', detail: 'Договорились встречаться чаще.', gameTime: 'Вс 20:12' }],
          facts: ['Любит кофе у фонтана', 'Живёт рядом с Виллоу Крик'],
        });
      } else if (sysMsg.includes('"lineA"')) {
        content = JSON.stringify({
          lineA: 'Марк, видел, какой сегодня закат в парке?',
          lineB: 'Да, Елена! Вечером здесь просто волшебно.',
          rumor: 'Елена и Марк любовались закатом в парке.',
        });
      }
      const resp = {
        id: 'mock-1',
        model: body.model || 'mock-gpt',
        choices: [{ message: { role: 'assistant', content } }],
        usage: { prompt_tokens: 42, completion_tokens: 18, total_tokens: 60 },
      };
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify(resp));
    });
  });
  await new Promise(r => srv.listen(port, '127.0.0.1', r));
  return srv;
}

function connectWS(port) {
  return new Promise((resolve, reject) => {
    const key = crypto.randomBytes(16).toString('base64');
    const sock = net.connect(port, '127.0.0.1', () => {
      sock.write(
        'GET /ws HTTP/1.1\r\n' +
        `Host: 127.0.0.1:${port}\r\n` +
        'Upgrade: websocket\r\n' +
        'Connection: Upgrade\r\n' +
        `Sec-WebSocket-Key: ${key}\r\n` +
        'Sec-WebSocket-Version: 13\r\n\r\n'
      );
    });
    const received = [];
    let upgraded = false;
    sock.on('data', (chunk) => {
      const s = chunk.toString('utf8');
      if (!upgraded && s.includes('101 Switching Protocols')) {
        upgraded = true;
        resolve({ sock, received });
      } else {
        received.push(s);
      }
    });
    sock.on('error', reject);
  });
}

(async () => {
  const testDb = path.resolve(__dirname, 'data', 'test_simpulse.db');
  for (const ext of ['', '-wal', '-shm']) {
    if (fs.existsSync(testDb + ext)) fs.unlinkSync(testDb + ext);
  }

  const mockPort = 41991;
  const apiPort = 41992;
  const mockLLM = await startMockLLM(mockPort);
  const backend = createServer({ port: apiPort, dbPath: testDb });
  await backend.start();

  const base = `http://127.0.0.1:${apiPort}`;
  const reqJson = async (p, body) => {
    const res = await fetch(base + p, body ? {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    } : {});
    return res.json();
  };

  try {
    // 1) Health & Config
    const h1 = await reqJson('/api/health');
    assert.strictEqual(h1.ok, true);
    assert.strictEqual(h1.aiReady, false, 'Without key on remote provider, aiReady should be false');

    // 2) Configure custom OpenAI-compatible mock LLM & test connection
    const cfgRes = await reqJson('/api/config', {
      provider: 'custom',
      baseUrl: `http://127.0.0.1:${mockPort}/v1`,
      apiKey: 'sk-test-12345678',
      model: 'mock-gpt-4o-mini',
    });
    assert.strictEqual(cfgRes.ok, true);
    assert.strictEqual(cfgRes.config.hasApiKey, true);
    assert.strictEqual(cfgRes.config.apiKey, '', 'Raw API key must never be returned');

    const testRes = await reqJson('/api/config/test', {});
    assert.strictEqual(testRes.ok, true);
    assert.strictEqual(testRes.mode, 'ai');

    // 3) AI Chat + Diary persistence
    const chatRes = await reqJson('/api/ai/chat', {
      participants: [{ id: 'sim_1', name: 'Елена Соколова', mood: 'Счастье', friendship: 75 }],
      activeSim: { name: 'Sofia Ervin' },
      lotName: 'Виллоу Крик · Парк',
      gameTime: 'Вс 20:10',
      text: 'Привет! Как дела?',
    });
    assert.strictEqual(chatRes.ok, true);
    assert.strictEqual(chatRes.mode, 'ai');
    assert(chatRes.text.includes('SimPulse'));

    // 4) AI On-lot Say
    const lotRes = await reqJson('/api/ai/lot', {
      targets: [{ id: 'sim_1', name: 'Елена Соколова', mood: 'Счастье', gender: 'female', age: 'Молодой', relBits: ['Друзья'] }],
      activeSim: { name: 'Sofia Ervin' },
      lotName: 'Виллоу Крик · Парк',
      gameTime: 'Вс 20:12',
      tone: 'friendly',
      text: 'Сыграем в шахматы?',
    });
    assert.strictEqual(lotRes.ok, true);
    assert.strictEqual(lotRes.replies[0].mode, 'ai');
    assert.strictEqual(lotRes.replies[0].action, 'hug', 'Structured AI action should be parsed');
    assert.strictEqual(lotRes.replies[0].friendshipDelta, 6, 'Structured friendshipDelta should be parsed');
    assert(lotRes.replies[0].followUps.length === 2, 'Follow-ups should be parsed');

    // Verify Group Chain (2 Sims reply in sequence), NPC Banter, Promises, Rumors, Secrets
    const grpChain = await reqJson('/api/ai/group_chat', {
      participants: [
        { id: 'sim_1', name: 'Елена Соколова', mood: 'Счастье', needs: { hunger: 25, energy: 80 } },
        { id: 'sim_2', name: 'Марк Громов', mood: 'Уверенность', needs: { hunger: 75, energy: 20 } },
      ],
      activeSim: { name: 'Sofia Ervin' },
      lotName: 'Виллоу Крик · Парк',
      text: 'Собираемся вечером?',
    });
    assert.strictEqual(grpChain.ok, true);
    assert.strictEqual(grpChain.replies.length, 2, 'Group chain should return 2 sequential replies');

    const banter = await reqJson('/api/ai/npc_banter', {
      simA: { id: 'sim_1', name: 'Елена Соколова' },
      simB: { id: 'sim_2', name: 'Марк Громов' },
      lotName: 'Парк',
    });
    assert.strictEqual(banter.ok, true);
    assert.strictEqual(banter.bubbles.length, 2, 'NPC banter should return 2 bubbles');

    const prmList = await reqJson('/api/promises?simId=sim_1');
    assert(prmList.promises.length >= 1, 'Promise should be auto-extracted');
    const prmUpd = await reqJson('/api/promises/status', { promiseId: prmList.promises[0].id, status: 'kept' });
    assert.strictEqual(prmUpd.promise.status, 'kept');

    const rmrList = await reqJson('/api/rumors');
    assert(rmrList.rumors.length >= 2, 'District rumors should be logged');

    const memWithSecret = await reqJson('/api/memory?simId=sim_1');
    assert(memWithSecret.memory.goal && memWithSecret.memory.secret, 'Sim persona goal & secret must be seeded');

    // Verify auto-extracted fact & semantic recall + world notes sync
    const recallRes = await reqJson('/api/memory/recall?simId=sim_1&q=' + encodeURIComponent('шахматы'));
    assert(recallRes.recall.facts.some(f => f.text.includes('шахматы')), 'Auto-extracted fact must be recalled');
    const noteRes = await reqJson('/api/notes/save', { scope: 'world', text: 'Виллоу Крик славится вечерними турнирами.' });
    assert(noteRes.notes.world.includes('Виллоу Крик'), 'World note must persist in SQLite');

    // Verify Diary contains BOTH 'phone' and 'lot'
    const diaryRes = await reqJson('/api/diary?simId=sim_1');
    const sources = new Set(diaryRes.entries.map(e => e.source));
    assert(sources.has('phone') && sources.has('lot'), 'Diary must have both phone and lot entries');

    // 5) AI Thoughts & Story Moment
    const thRes = await reqJson('/api/ai/thoughts', { targetSim: { id: 'sim_1', name: 'Елена Соколова' } });
    assert.strictEqual(thRes.thoughts.mode, 'ai');
    assert(thRes.thoughts.topics.length === 3);

    const stRes = await reqJson('/api/ai/story', { targetSim: { id: 'sim_1', name: 'Елена Соколова' } });
    assert.strictEqual(stRes.moment.mode, 'ai');
    assert(stRes.moment.choices.length === 3);

    // 5b) Long-term Relationship Summary & Pinned Facts
    const relRes = await reqJson('/api/ai/relationship', {
      targetSim: { id: 'sim_1', name: 'Елена Соколова', friendship: 75, romance: 10 },
      activeSim: { name: 'Sofia Ervin' },
    });
    assert.strictEqual(relRes.ok, true);
    assert.strictEqual(relRes.memory.mode, 'ai');
    assert(relRes.memory.turningPoints.length >= 1, 'Should generate turning points');
    assert(relRes.memory.facts.length >= 2, 'Should extract durable facts');

    const pinRes = await reqJson('/api/memory/fact', { simId: 'sim_1', text: 'Обожает джаз по вечерам' });
    assert.strictEqual(pinRes.ok, true);
    assert(pinRes.memory.facts.some(f => f.text === 'Обожает джаз по вечерам'));
    const delRes = await reqJson('/api/memory/fact/delete', { factId: pinRes.fact.id, simId: 'sim_1' });
    assert.strictEqual(delRes.ok, true);
    assert(!delRes.memory.facts.some(f => f.text === 'Обожает джаз по вечерам'));

    // 6) Usage stats accounting
    const uRes = await reqJson('/api/usage');
    assert(uRes.usage.todayAiRequests >= 5, 'Should count all AI requests');
    assert(uRes.usage.todayTokens >= 300, 'Should sum real token usage');

    // 7) Autonomous events + Living Social Network + WebSocket
    const wsClient = await connectWS(apiPort);
    const autoSms = await reqJson('/api/ai/autonomous', { kind: 'sms', actorSim: { id: 'sim_1', name: 'Елена Соколова' }, lotName: 'Парк' });
    assert.strictEqual(autoSms.ok, true);
    const autoPost = await reqJson('/api/ai/autonomous', { kind: 'feed_post', actorSim: { id: 'sim_2', name: 'Марк Громов' }, lotName: 'Виллоу Крик' });
    assert.strictEqual(autoPost.ok, true);
    assert(autoPost.post && autoPost.post.id, 'Autonomous feed_post must persist post');

    const postRes = await reqJson('/api/feed/post', { author: 'Sofia Ervin', lot: 'Парк', text: 'Живой пост через бэкенд! #ВиллоуКрик' });
    assert.strictEqual(postRes.ok, true);
    assert(postRes.aiComment && postRes.aiComment.text, 'Player post should receive AI neighbor comment');

    const cmtRes = await reqJson('/api/feed/comment', { postId: autoPost.post.id, author: 'Sofia Ervin', text: 'Отличное фото!' });
    assert.strictEqual(cmtRes.ok, true);
    assert(cmtRes.replyComment && cmtRes.replyComment.author === 'Марк Громов', 'Post author should reply to user comment');

    const feedRes = await reqJson('/api/feed');
    assert(Array.isArray(feedRes.trends) && feedRes.trends.length > 0, 'Trends must be computed');
    assert(Array.isArray(feedRes.notifications) && feedRes.notifications.length >= 2, 'Notifications must be logged');

    const likeRes = await reqJson('/api/feed/like', { postId: postRes.post.id });
    assert.strictEqual(likeRes.ok, true);

    const roomRes = await reqJson('/api/rooms/create', { name: 'Тест комната', topic: 'Проверка WS', host: 'Sofia Ervin' });
    assert.strictEqual(roomRes.ok, true);
    const joinRes = await reqJson('/api/rooms/join', { roomId: roomRes.room.id, memberName: 'Елена Соколова' });
    assert(joinRes.room.members.includes('Елена Соколова'));

    await new Promise(r => setTimeout(r, 100));
    assert(wsClient.received.some(m => m.includes('feed_post')), 'WS should broadcast feed_post');
    assert(wsClient.received.some(m => m.includes('room_created')), 'WS should broadcast room_created');
    wsClient.sock.destroy();

    console.log('ALL BACKEND TESTS PASSED:', {
      aiRequests: uRes.usage.todayAiRequests,
      tokens: uRes.usage.todayTokens,
      diarySources: Array.from(sources),
      friendshipDelta: chatRes.friendshipDelta,
      feedTrends: feedRes.trends.length,
      feedNotifs: feedRes.notifications.length,
      wsBroadcasts: wsClient.received.length,
    });
  } finally {
    try { backend.server.close(); } catch (e) {}
    try { mockLLM.close(); } catch (e) {}
    try { backend.db.db.close(); } catch (e) {}
    for (const ext of ['', '-wal', '-shm']) {
      try { if (fs.existsSync(testDb + ext)) fs.unlinkSync(testDb + ext); } catch (e) {}
    }
    process.exit(0);
  }
})();
