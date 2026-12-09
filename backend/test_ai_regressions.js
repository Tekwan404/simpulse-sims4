'use strict';
// Entirely in-process: real SQLite :memory:, synthetic Sims, no network/TS4/saves/keys.
const test = require('node:test');
const assert = require('node:assert/strict');
const { SimPulseAI } = require('./src/ai');
const { SimPulseDB } = require('./src/db');
const anna = { id: 'a', name: 'Аня', ageKey: 'ADULT', firstName: 'Аня' };
const boris = { id: 'b', name: 'Борис', ageKey: 'ADULT', firstName: 'Борис' };
const third = { id: 'c', name: 'Глеб', ageKey: 'ADULT', firstName: 'Глеб' };
const good = {
  reply: 'Обсудим это вечером?',
  emotion: 'focused',
  action: 'none',
  friendshipDelta: 2,
  romanceDelta: 0,
  followUps: ['Вечером?'],
};
function setup(t, answer = good) {
  const db = new SimPulseDB(':memory:'),
    ai = new SimPulseAI(db),
    calls = [];
  db.updateConfig({
    provider: 'custom',
    baseUrl: 'http://localhost',
    apiKey: '',
    model: 'fixture',
    maxTokens: 40,
    dailyLimit: 30,
  });
  const original = global.fetch;
  global.fetch = async (url, options) => {
    assert.ok(['localhost', 'api.openai.com', 'api.deepseek.com'].includes(new URL(url).hostname)); // mock intercepts all requests
    const body = JSON.parse(options.body);
    calls.push(body);
    const v = typeof answer === 'function' ? await answer(body, options.signal) : answer;
    if (v instanceof Response) return v;
    return new Response(
      JSON.stringify({
        model: 'fixture',
        choices: [
          {
            message: { content: typeof v === 'string' ? v : JSON.stringify(v) },
          },
        ],
        usage: { total_tokens: 6 },
      }),
    );
  };
  t.after(() => {
    global.fetch = original;
    db.db.close();
  });
  const chat = (text = 'Поговорим?', scene = {}, other = {}) =>
    ai.generateChatReply({
      targetSim: boris,
      activeSim: anna,
      lotName: 'Парк',
      userText: text,
      scene,
      ...other,
    });
  return { ai, db, calls, chat };
}
test('Потолок токенов из конфигурации применяется; не создаются факты и слухи из воздуха', async (t) => {
  const { chat, calls, db } = setup(t, {
    ...good,
    newFact: 'Мы купили дом',
    promise: 'Запланировали покупку дома',
    romanceDelta: 8,
  });
  const r = await chat();
  assert.equal(r.mode, 'ai');
  assert.equal(calls[0].max_tokens, 40);
  assert.equal(r.newFact, '');
  assert.equal(r.promise, '');
  assert.equal(r.romanceDelta, 0);
  assert.equal(db.listSimFacts(boris.id, anna.id).length, 0);
  assert.equal(db.listPromises(boris.id, anna.id).length, 0);
  assert.equal(db.listRumors(8).length, 0);
});
test('Пустой JSON, мысли и NPC-пузыри не выдаются за состоявшийся ответ', async (t) => {
  const { chat, ai, calls, db } = setup(t, {});
  const requests = [
    await chat(),
    await ai.generateThoughts({ targetSim: boris, activeSim: anna }),
    await ai.generateNpcBanter({ simA: anna, simB: boris }),
  ];
  for (const r of requests) {
    assert.equal(r.ok, false);
    assert.equal(r.code, 'ai_invalid_reply');
    assert.equal(r.text, '');
    assert.equal(r.friendshipDelta, 0);
  }
  assert.equal(calls.length, 6);
  assert.equal(db.listRumors().length, 0);
});
test('Свободный текст не оказывается репликой и не меняет ничего', async (t) => {
  const { chat, calls } = setup(t, 'Договоримся посмотреть на облака.');
  const r = await chat();
  assert.equal(r.mode, 'error');
  assert.equal(r.text, '');
  assert.equal(r.promise, '');
  assert.equal(r.action, 'none');
  assert.equal(calls.length, 2);
});
test('Без провайдера даже приглашение не порождает принятия или поддельной реплики', async (t) => {
  const { chat, db, calls } = setup(t);
  db.updateConfig({ baseUrl: 'https://example.invalid', apiKey: '' });
  for (const text of ['Не приходи домой', 'Я уже дома', 'Приходи в 19:00']) {
    const r = await chat(text);
    assert.equal(r.code, 'ai_unavailable');
    assert.equal(r.visitAccepted, false);
    assert.equal(r.text, '');
  }
  assert.equal(calls.length, 0);
});
test('Предыдущее отменённое действие не объявляется исполненным', async (t) => {
  const { chat } = setup(t, {
    ...good,
    reply: 'Мы уже обнялись!',
    action: 'hug',
    newFact: 'Мы уже обнялись',
    promise: 'Обнялись',
  });
  const r = await chat('Что дальше?', {
    previousActionOutcome: {
      action: 'hug',
      status: 'cancelled',
      cancelled: true,
      confirmed: false,
    },
  });
  assert.doesNotMatch(r.text, /обнялись/i);
  assert.equal(r.action, 'none');
  assert.equal(r.newFact, '');
  assert.equal(r.friendshipDelta, 0);
  assert.equal(r.promise, '');
});
test('Очередь TS4 не равна окончанию; реально завершённое действие допускает реакцию', async (t) => {
  const { chat } = setup(t, { ...good, reply: 'Мы уже обнялись.' });
  assert.doesNotMatch(
    (
      await chat('Как дела?', {
        actionOutcome: {
          action: 'hug',
          status: 'queued',
          confirmed: false,
          queued: true,
        },
      })
    ).text,
    /обнялись/i,
  );
  assert.match(
    (
      await chat('Как дела?', {
        actionOutcome: { action: 'hug', status: 'completed', confirmed: true },
      })
    ).text,
    /обнялись/i,
  );
});
test('Личная записка и обещание хранятся только с парой и источником', async (t) => {
  const { chat, db } = setup(t);
  await chat('Запомни: забыл на скамейке лиловый зонтик');
  await chat('Обещаю: вернуть лиловый зонтик');
  assert.ok(db.listSimFacts('b', 'a').some((f) => f.text.includes('лиловый')));
  assert.ok(!db.listSimFacts('b', 'c').length);
  assert.ok(db.listPromises('b', 'a').some((p) => p.title.includes('лиловый')));
  assert.equal(db.listPromises('b', 'c').length, 0);
});
function row(db, { id, actor = anna, target = boris, text = 'Привет', reply = 'Привет!', stamp = 100 }) {
  db.addDiaryEntry({
    id,
    activeSimId: actor.id,
    activeSimName: actor.name,
    responderId: target.id,
    replyAuthor: target.name,
    simIds: [target.id],
    mode: 'ai',
    text,
    replyText: reply,
    timestamp: stamp,
  });
}
test('Чужая пара и частная записка отсутствуют в пакетах для группового и публичного AI', async (t) => {
  const { ai, db, calls, chat } = setup(t, good);
  db.saveWorldNote('household', 'МеткаЛичнойЗаметки');
  db.saveSimMemory('b', 'Борис', { goal: 'МеткаЦели', secret: 'МеткаСекрета' });
  row(db, { id: 'x', actor: third, text: 'МеткаДругойПары' });
  await chat();
  assert.doesNotMatch(JSON.stringify(calls.at(-1)), /МеткаДругойПары/);
  assert.match(JSON.stringify(calls.at(-1)), /МеткаЛичнойЗаметки/);
  await chat('Привет', {}, { isGroup: true, groupMembers: [boris, third] });
  assert.doesNotMatch(JSON.stringify(calls.at(-1)), /Метка(ЛичнойЗаметки|Цели|Секрета|ДругойПары)/);
  await ai.generateAutonomousEvent({
    kind: 'feed_post',
    actorSim: { ...boris, friendship: 90 },
    activeSim: anna,
    lotName: 'Парк',
    pairHistory: ['МеткаЧужогоDM'],
  });
  assert.doesNotMatch(JSON.stringify(calls.at(-1)), /Метка(ЛичнойЗаметки|Цели|Секрета|ДругойПары|ЧужогоDM)/);
});
test('Бюджет: одна ошибка — одна попытка, offline не тратит квоту', async (t) => {
  const { chat, db, calls } = setup(t, () => new Response('', { status: 503 }));
  await chat();
  const before = db.getUsageStats().todayAiRequests;
  assert.equal(before, 1);
  db.updateConfig({ baseUrl: 'https://example.invalid', apiKey: '' });
  for (let i = 0; i < 10; i++) await chat();
  assert.equal(db.getUsageStats().todayAiRequests, 1);
  assert.equal(calls.length, 1);
});
test('При параллельной работе максимум десять запросов из одиннадцати', async (t) => {
  const { chat, db, calls } = setup(t, async () => {
    await new Promise((r) => setTimeout(r, 5));
    return good;
  });
  db.updateConfig({ dailyLimit: 10 });
  const replies = await Promise.all(Array.from({ length: 11 }, () => chat()));
  assert.equal(calls.length, 10);
  assert.equal(replies.filter((r) => r.mode === 'ai').length, 10);
});
test('Зависшее тело ответа прекращает ожидание; резерв закрывается один раз', async (t) => {
  const { ai, db } = setup(t, () => new Response(new ReadableStream({ start() {} })));
  const r = await ai._callChatCompletions('timeout-test', [{ role: 'user', content: 'Пример' }], {
    timeoutMs: 22,
  });
  assert.equal(r.ok, false);
  assert.equal(db.getUsageStats().todayAiRequests, 1);
});
test('Сводка ссылается только на реальные события нужной пары; пустая история не выдумывается', async (t) => {
  const { ai, db, calls } = setup(t, {
    relationshipSummary: 'Придуманное событие',
    eventIds: ['old'],
    facts: ['Недоказанный факт'],
  });
  assert.equal((await ai.summarizeRelationship({ targetSim: boris, activeSim: anna })).facts.length, 0);
  assert.equal(calls.length, 0);
  row(db, { id: 'old', text: 'Зонт на скамейке' });
  row(db, { id: 'other', actor: third, text: 'Событие другой пары' });
  const s = await ai.summarizeRelationship({
    targetSim: boris,
    activeSim: anna,
  });
  assert.equal(s.mode, 'ai');
  assert.match(s.relationshipSummary, /Зонт/);
  assert.doesNotMatch(s.relationshipSummary, /Придуманное событие/);
  assert.doesNotMatch(JSON.stringify(calls[0]), /другой пары/);
  assert.equal(db.listSimFacts('b', 'a').length, 0);
});
test('После 60 записей фон запускается раз в 5, не на каждом ходе', async (t) => {
  const { db, ai } = setup(t);
  let n = 0;
  ai.summarizeRelationship = async () => {
    n++;
  };
  for (let i = 1; i <= 65; i++) {
    row(db, { id: 'e' + i, stamp: 200 + i });
    ai._maybeAutoConsolidate(boris, anna);
  }
  assert.equal(n, 13);
  ai._maybeAutoConsolidate(boris, anna);
  assert.equal(n, 13);
});
test('Невозможное время и визит к самому себе не становятся игровой карточкой', async (t) => {
  const { ai } = setup(t, {
    title: 'Визит',
    location: 'Парк',
    proposal: 'Встретимся!',
    choices: [
      {
        label: 'Идём',
        effectType: 'schedule_visit',
        visitHour: 33,
        visitMinute: 78,
      },
      { label: 'Нет', effectType: 'decline' },
    ],
  });
  const a = await ai.generateStoryMoment({
    targetSim: boris,
    activeSim: anna,
    lotName: 'Парк',
  });
  assert.equal(a.mode, 'error');
  assert.equal(a.code, 'ai_invalid_reply');
  assert.equal(a.choices, undefined);
  const solo = await ai.generateStoryMoment({ targetSim: anna, activeSim: anna, contacts: [] });
  assert.equal(solo.ok, false);
  assert.equal(solo.choices, undefined);
});
test('Возраст/родство неизвестны: без романтики, независимо от модели', async (t) => {
  const { chat } = setup(t, {
    ...good,
    reply: 'Пора на свидание!',
    emotion: 'flirty',
    action: 'flirt',
    romanceDelta: 4,
  });
  for (const targetSim of [
    { ...boris, ageKey: 'UNKNOWN' },
    { ...boris, ageKey: 'TEEN' },
    { ...boris, isBloodRelated: true },
  ]) {
    const r = await chat('Добрый день', { romanticEligibility: { romanticAllowed: true } }, { targetSim });
    assert.equal(r.romanceDelta, 0);
    assert.equal(r.action, 'none');
    assert.doesNotMatch(r.text, /свидани/i);
  }
});

test('Комментарий получает оригинальный пост, не только фразу на которую отвечает', async (t) => {
  const { ai, calls } = setup(t, { text: 'В парке!' });
  const r = await ai.generateFeedComment({
    commenterSim: boris,
    postAuthor: 'Аня',
    postText: 'А где?',
    parentPostText: 'Играем в парке в шахматы.',
  });
  assert.equal(r.text, 'В парке!');
  assert.match(JSON.stringify(calls[0]), /в парке в шахматы/);
  assert.match(JSON.stringify(calls[0]), /А где/);
});
test('Частично повреждённый структурированный ответ ничего не меняет', async (t) => {
  const { chat } = setup(t, {
    ...good,
    friendshipDelta: '9',
    emotion: 'happy',
    action: 'hug',
  });
  const r = await chat();
  assert.equal(r.mode, 'error');
  assert.equal(r.friendshipDelta, 0);
  assert.equal(r.action, 'none');
});
test('Проверка связи и внешняя сцена требуют валидный тип, возраст и подтверждение со стороны игры', async (t) => {
  const { ai, calls } = setup(t, { text: 'С тобой сегодня так уютно!' });
  assert.equal((await ai.testConnection()).ok, false);
  const scene = { speakerSim: boris, partnerSim: anna };
  const n = calls.length;
  assert.equal((await ai.generateSceneLine(scene)).blocked, true);
  assert.equal(calls.length, n);
  const r = await ai.generateSceneLine({
    ...scene,
    relationshipVerified: true,
  });
  assert.equal(r.mode, 'ai');
  assert.equal(r.text, 'С тобой сегодня так уютно!');
  assert.doesNotMatch(JSON.stringify(calls.at(-1)), /Борис|Аня/);
});
test('Сброшенная во время генерации память не появляется снова', async (t) => {
  let release, entered;
  const gate = new Promise((r) => (release = r)),
    ready = new Promise((r) => (entered = r));
  const { ai, db } = setup(t, async () => {
    entered();
    await gate;
    return { relationshipSummary: 'старый', eventIds: ['old'] };
  });
  row(db, { id: 'old', text: 'Исчезающая запись' });
  const promise = ai.summarizeRelationship({
    targetSim: boris,
    activeSim: anna,
  });
  await ready;
  db.clearConversationHistory();
  release();
  await promise;
  const m = db.getPairMemory('b', 'a');
  assert.ok(!m.relationshipSummary);
  assert.deepEqual(m.turningPoints, []);
});

test('Обрезанный JSON: ровно один исправляющий вызов, обе физические попытки учитываются', async (t) => {
  let n = 0;
  const { db, chat, calls } = setup(t, () => (++n === 1 ? '{"reply":"Да' : good));
  const r = await chat();
  assert.equal(r.ok, true);
  assert.equal(r.text, good.reply);
  assert.equal(calls.length, 2);
  assert.equal(db.getUsageStats().todayAiRequests, 2);
  assert.match(calls[1].messages.at(-1).content, /формат/);
});
test('Потерянный ответ/таймаут не запускают второй запрос и не выдают fallback', async (t) => {
  const { chat, calls, db } = setup(t, () => new Response(new ReadableStream({ start() {} })));
  const r = await chat('Успеешь?', { remainingMs: 18 });
  assert.equal(r.code, 'ai_timeout');
  assert.equal(r.ok, false);
  assert.equal(r.text, '');
  assert.equal(calls.length, 1);
  assert.equal(db.getUsageStats().todayAiRequests, 1);
});
test('json_object только у известного сочетания провайдера, origin и модели', async (t) => {
  const { chat, calls, db } = setup(t);
  await chat();
  assert.equal(calls.at(-1).response_format, undefined);
  db.updateConfig({
    provider: 'openai',
    baseUrl: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    apiKey: 'fixture',
  });
  await chat();
  assert.equal(calls.at(-1).response_format.type, 'json_object');
  db.updateConfig({ model: 'unverified-model' });
  await chat();
  assert.equal(calls.at(-1).response_format, undefined);
});
test('Детские цели не несут взрослый сценарий; младенцы без секретов; высокая дружба не раскрывает чужой личный секрет другой паре', async (t) => {
  const { ai } = setup(t);
  const { designPersona } = require('./src/ai_contract');
  const c = ai._ensurePersona({ ...boris, ageKey: 'INFANT', friendship: 100 });
  assert.equal(c.secret, '');
  assert.equal(c.canReveal, false);
  const made = Array.from({ length: 20 }, (_, i) => designPersona({ id: String(i), ageKey: 'ADULT' }));
  assert.ok(new Set(made.map((s) => s.goal + '|' + s.secret)).size > 15);
  assert.equal(designPersona({ id: 'c', ageKey: 'CHILD' }).age, 'child');
  const x = ai._ensurePersona({ ...anna, ageKey: 'ADULT', friendship: 80 });
  assert.ok(x.canReveal);
  const y = ai._ensurePersona({ ...anna, ageKey: 'ADULT', friendship: 0 });
  assert.equal(y.canReveal, false);
});
test('Обычная фраза игрока извлекается дословно, а русские перефразы не дублируют факт и не поглощают отрицание', async (t) => {
  const { chat, db } = setup(t);
  await chat('Я люблю джаз');
  await chat('Мне нравится джаз.');
  await chat('Я не люблю джаз');
  await chat('Я люблю джаз?');
  await chat('Он любит джаз');
  const facts = db.listSimFacts('b', 'a');
  assert.equal(facts.length, 2);
  assert.ok(facts.some((f) => f.text === 'Я люблю джаз'));
  assert.ok(facts.some((f) => f.text === 'Я не люблю джаз'));
});
test('Фон восстанавливает только подтверждённые предпочтения автора данной пары; нет облачных вызовов', async (t) => {
  const { ai, db, calls } = setup(t);
  for (let i = 0; i < 5; i++)
    row(db, { id: 'bg' + i, text: i === 2 ? 'Я люблю шахматы' : 'Привет', stamp: 200 + i });
  row(db, { id: 'other', actor: third, text: 'Я обожаю живопись' });
  ai._maybeAutoConsolidate(boris, anna);
  await new Promise((r) => setImmediate(r));
  assert.equal(calls.length, 0);
  assert.ok(db.listSimFacts('b', 'a').some((f) => f.text === 'Я люблю шахматы'));
  assert.ok(!db.listSimFacts('b', 'a').some((f) => f.text.includes('живопись')));
});

test('Opt-in SSE: видна только незаконченная речь до stop; финал и фиксация эффектов отдельны', async (t) => {
  const enc = new TextEncoder();
  let writer, opened;
  const seen = new Promise((r) => (opened = r));
  const event = (content, finish_reason = null) =>
    'data: ' + JSON.stringify({ choices: [{ delta: content ? { content } : {}, finish_reason }] }) + '\n\n';
  const { chat, calls, db } = setup(
    t,
    () =>
      new Response(
        new ReadableStream({
          start(c) {
            writer = c;
            c.enqueue(enc.encode(event('{"reply":"Сего')));
          },
        }),
        { headers: { 'Content-Type': 'text/event-stream' } },
      ),
  );
  db.updateConfig({
    provider: 'openai',
    baseUrl: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    apiKey: 'fixture',
  });
  const previews = [];
  let resolved = false;
  const promise = chat('Привет', {
    onText: (t) => {
      previews.push(t);
      opened();
    },
    romanticEligibility: { romanticAllowed: true },
  }).then((r) => {
    resolved = true;
    return r;
  });
  await seen;
  assert.equal(resolved, false);
  assert.equal(calls[0].stream, true);
  assert.equal(previews[0], 'Сего');
  writer.enqueue(
    enc.encode(
      event(
        'дня в парке!","emotion":"happy","action":"none","friendshipDelta":2,"romanceDelta":0,"followUps":[]}',
      ),
    ),
  );
  writer.enqueue(enc.encode(event('', 'stop') + 'data: [DONE]\n\n'));
  writer.close();
  const r = await promise;
  assert.equal(r.ok, true);
  assert.equal(r.text, 'Сегодня в парке!');
  assert.equal(r.friendshipDelta, 2);
  assert.ok(previews.every((p) => !p.includes('friendshipDelta')));
});
test('Непроверенный возраст или закрытый контекст отключает превью, обычный ответ работает', async (t) => {
  const { chat, calls, db } = setup(t);
  db.updateConfig({
    provider: 'openai',
    baseUrl: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    apiKey: 'fixture',
  });
  const r = await chat(
    'Привет',
    { onText: () => assert.fail('Недоступная сцена не должна стримиться') },
    { targetSim: { ...boris, ageKey: 'UNKNOWN' } },
  );
  assert.equal(r.ok, true);
  assert.equal(calls[0].stream, undefined);
});
