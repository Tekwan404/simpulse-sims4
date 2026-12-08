// Universal OpenAI-compatible AI Orchestration Engine (OpenAI / OpenRouter / DeepSeek / Ollama / LM Studio / Custom)
'use strict';

const ru = require('./ru_grammar');

const PROVIDER_PRESETS = {
  tooken:     { label: 'Tooken Club', baseUrl: 'https://tooken.club/v1',      defaultModel: 'deepseek-v4.1-flash-1017', needsKey: true },
  openrouter: { label: 'OpenRouter',  baseUrl: 'https://openrouter.ai/api/v1', defaultModel: 'openai/gpt-4o-mini',      needsKey: true },
  openai:     { label: 'OpenAI',     baseUrl: 'https://api.openai.com/v1',    defaultModel: 'gpt-4o-mini',        needsKey: true },
  deepseek:   { label: 'DeepSeek',   baseUrl: 'https://api.deepseek.com/v1',  defaultModel: 'deepseek-chat',      needsKey: true },
  ollama:     { label: 'Ollama (Локально)', baseUrl: 'http://127.0.0.1:11434/v1', defaultModel: 'llama3.1:8b',    needsKey: false },
  lmstudio:   { label: 'LM Studio (Локально)', baseUrl: 'http://127.0.0.1:1234/v1', defaultModel: 'local-model',  needsKey: false },
  custom:     { label: 'Свой OpenAI-совместимый URL', baseUrl: 'http://127.0.0.1:8000/v1', defaultModel: 'gpt-4o-mini', needsKey: false },
};

const STYLE_PRESETS = {
  realism: 'Стиль: жизненный реализм, естественная современная русская речь, тёплые бытовые детали.',
  drama:   'Стиль: сериальная драма, глубокие эмоции, интриги, недосказанность и яркие реакции.',
  comedy:  'Стиль: лёгкая комедия, остроумный юмор, самоирония и игривые подколы.',
  romance: 'Стиль: романтическая история, тонкий флирт, чуткость к настроению и красивые образы.',
};

const SEED_GOALS = [
  'Найти настоящее вдохновение и изменить свою жизнь к лучшему',
  'Собрать вокруг себя компанию верных друзей в этом городе',
  'Добиться успеха в карьере и открыть собственное уютное место',
  'Раскрыть тайну старого района и завести незабываемые знакомства',
];
const SEED_SECRETS = [
  'Втайне мечтает всё бросить и уехать на пару недель к морю, но боится признаться.',
  'Хранит старое письмо, которое когда-то полностью перевернуло взгляд на любовь.',
  'Ночами пишет рассказы о соседях по району под вымышленным именем.',
  'Испытывает тайную симпатию к одному из знакомых, но скрывает это за шутками.',
];

class SimPulseAI {
  constructor(db) {
    this.db = db;
  }

  getPresets() {
    return PROVIDER_PRESETS;
  }

  _canCallLLM(cfg) {
    if (!cfg.baseUrl || !cfg.model) return false;
    const isLocal = cfg.baseUrl.includes('127.0.0.1') || cfg.baseUrl.includes('localhost');
    if (!isLocal && !cfg.apiKey) return false;
    return true;
  }

  async _callChatCompletions(endpointName, messages, opts = {}) {
    const cfg = this.db.getConfig();
    const usage = this.db.getUsageStats();
    if (usage.todayRequests >= cfg.dailyLimit) {
      return { ok: false, mode: 'limit', error: `Достигнут дневной лимит запросов (${cfg.dailyLimit}).` };
    }
    if (!this._canCallLLM(cfg)) {
      return { ok: false, mode: 'fallback', error: 'API ключ не задан — используется локальный fallback.' };
    }

    const url = cfg.baseUrl.replace(/\/+$/, '') + '/chat/completions';
    const headers = { 'Content-Type': 'application/json' };
    if (cfg.apiKey) headers['Authorization'] = `Bearer ${cfg.apiKey}`;
    if (cfg.baseUrl.includes('openrouter.ai')) {
      headers['HTTP-Referer'] = 'https://simpulse.local';
      headers['X-Title'] = 'SimPulse for The Sims 4';
    }

    const body = {
      model: cfg.model,
      messages,
      temperature: opts.temperature !== undefined ? opts.temperature : cfg.temperature,
      max_tokens: opts.maxTokens || cfg.maxTokens,
    };

    const t0 = Date.now();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), opts.timeoutMs || 20000);

    try {
      const res = await fetch(url, {
        method: 'POST',
        headers,
        body: JSON.stringify(body),
        signal: controller.signal,
      });
      clearTimeout(timer);
      const latencyMs = Date.now() - t0;
      const rawText = await res.text();
      if (!res.ok) {
        const errMsg = `HTTP ${res.status}: ${rawText.slice(0, 180)}`;
        this.db.logUsage({ endpoint: endpointName, model: cfg.model, mode: 'ai', latencyMs, ok: false, errorMsg: errMsg });
        return { ok: false, mode: 'fallback', error: errMsg };
      }

      const data = JSON.parse(rawText);
      const content = (data.choices && data.choices[0] && data.choices[0].message && data.choices[0].message.content) || '';
      const u = data.usage || {};
      this.db.logUsage({
        endpoint: endpointName,
        model: data.model || cfg.model,
        mode: 'ai',
        promptTokens: u.prompt_tokens || 0,
        completionTokens: u.completion_tokens || 0,
        totalTokens: u.total_tokens || 0,
        latencyMs,
        ok: true,
      });
      return { ok: true, mode: 'ai', text: content.trim(), model: data.model || cfg.model, latencyMs, usage: u };
    } catch (err) {
      clearTimeout(timer);
      const latencyMs = Date.now() - t0;
      const errMsg = err && err.name === 'AbortError' ? 'Таймаут ответа AI-провайдера' : String(err.message || err);
      this.db.logUsage({ endpoint: endpointName, model: cfg.model, mode: 'ai', latencyMs, ok: false, errorMsg: errMsg });
      return { ok: false, mode: 'fallback', error: errMsg };
    }
  }

  async testConnection() {
    const cfg = this.db.getConfig();
    if (!this._canCallLLM(cfg)) {
      return {
        ok: false,
        mode: 'fallback',
        message: 'Укажите API-ключ (или выберите локальный Ollama/LM Studio) и нажмите «Проверить связь».',
      };
    }
    const r = await this._callChatCompletions('test', [
      { role: 'system', content: 'Ответь одним словом: Готов.' },
      { role: 'user', content: 'Проверка связи SimPulse.' },
    ], { maxTokens: 24, temperature: 0.2, timeoutMs: 15000 });

    if (r.ok) {
      return { ok: true, mode: 'ai', model: r.model, latencyMs: r.latencyMs, message: `Подключено (${r.model}, ${r.latencyMs} мс)` };
    }
    return { ok: false, mode: 'fallback', message: r.error || 'Не удалось подключиться к провайдеру.' };
  }

  _ensurePersona(sim) {
    if (!sim || !sim.id) return { goal: '', secret: '', canReveal: false };
    let mem = this.db.getSimMemory(sim.id);
    if (!mem.goal || !mem.secret) {
      const h = Math.abs(String(sim.id).split('').reduce((a, c) => ((a << 5) - a + c.charCodeAt(0)) | 0, 0));
      const goal = mem.goal || SEED_GOALS[h % SEED_GOALS.length];
      const secret = mem.secret || SEED_SECRETS[(h + 1) % SEED_SECRETS.length];
      this.db.saveSimMemory(sim.id, sim.name || 'Сим', { goal, secret });
      mem = this.db.getSimMemory(sim.id);
    }
    const canReveal = (Number(sim.friendship || 0) >= 60) || (Number(sim.romance || 0) >= 40) || mem.secretRevealed;
    return { goal: mem.goal, secret: mem.secret, canReveal };
  }

  _formatNeedsHint(needs) {
    if (!needs || typeof needs !== 'object') return '';
    const alerts = [];
    if (needs.hunger !== undefined && needs.hunger < 38) alerts.push(`голод (${needs.hunger}%)`);
    if (needs.energy !== undefined && needs.energy < 35) alerts.push(`усталость/сонливость (${needs.energy}%)`);
    if (needs.fun !== undefined && needs.fun < 35) alerts.push(`скука (${needs.fun}%)`);
    if (needs.social !== undefined && needs.social < 35) alerts.push(`нехватка общения (${needs.social}%)`);
    if (needs.hygiene !== undefined && needs.hygiene < 30) alerts.push(`нужен душ (${needs.hygiene}%)`);
    return alerts.length ? `Физическое состояние прямо сейчас (упомяни органично при случае): ${alerts.join(', ')}.` : '';
  }

  _buildSimContext(sim, activeSim, lotName, queryText = '', scene = {}) {
    const cfg = this.db.getConfig();
    const traits = Array.isArray(sim.traits) ? sim.traits.join(', ') : '';
    const relBits = Array.isArray(sim.relBits) && sim.relBits.length ? sim.relBits.join(', ') : '';
    const mem = sim && sim.id ? this.db.getSimMemory(sim.id) : null;
    const persona = this._ensurePersona(sim);
    const recall = sim && sim.id ? this.db.recallMemoryForQuery(sim.id, queryText, 6, 8) : { facts: [], diary: [] };
    const worldNotes = this.db.getWorldNotes();
    const rumors = this.db.listRumors(3);
    const pendingPromises = sim && sim.id ? this.db.listPromises(sim.id).filter(p => p.status === 'pending').slice(0, 3) : [];

    const factsLines = recall.facts.map(f => `- ${f.text}`).join('\n');
    const activeSaidVerb = ru.pick(activeSim, 'сказал', 'сказала', 'написал');
    const simRepliedVerb = ru.pick(sim, 'ответил', 'ответила', 'ответ');
    const realDiary = (recall.diary || []).filter(d =>
      !d.isDemo && d.text && !String(d.text).startsWith('(Автономн') && d.mode !== 'fallback'
    );
    const memLines = realDiary.map(d =>
      `- [${d.source === 'phone' ? 'Телефон' : 'На участке'}] ${d.gameTime || ''}: ${activeSim.firstName || 'Игрок'} (${activeSaidVerb}): «${d.text}» → Ты (${simRepliedVerb}): «${d.replyText || ''}»`
    ).join('\n');
    const scheduledVisits = (scene && Array.isArray(scene.scheduledVisits)) ? scene.scheduledVisits : [];
    const visitContextLines = scheduledVisits.map(v => {
      const verb = ru.pick(sim, 'договорился', 'договорилась', 'договорились');
      if (v.status === 'arrived') {
        return `- ВИЗИТ УЖЕ НАЧАЛСЯ: ты уже ${ru.pick(sim, 'пришёл', 'пришла', 'на месте')} на участок (${v.locationLabel || 'в гости'}). НЕ пиши, что сидишь дома!`;
      }
      if (v.status === 'summoning') {
        return `- ВИЗИТ СЕЙЧАС: ты уже в пути на участок (${v.locationLabel || 'в гости'}). НЕ пиши, что сидишь дома!`;
      }
      return `- УЖЕ СОГЛАСОВАННЫЙ ПЛАН ВИЗИТА (ОБЯЗАТЕЛЬНО ПОМНИ): ты уже ${verb} прийти в гости (${v.locationLabel || 'домой'}) — ${v.displayWhen || ''}. НЕ переспрашивай время и место и учитывай этот план в ответах.`;
    }).join('\n');
    const rumorLines = rumors.map(r => `- ${r.summary}`).join('\n');
    const promiseLines = pendingPromises.map(p => `- ${p.title}`).join('\n');

    const genderHint = sim.gender === 'female'
      ? 'Пол: женский (говори о себе в женском роде).'
      : (sim.gender === 'male' ? 'Пол: мужской (говори о себе в мужском роде).' : '');
    const activeGenderHint = activeSim && activeSim.gender === 'female'
      ? ' (женский пол, обращайся в женском роде)'
      : (activeSim && activeSim.gender === 'male' ? ' (мужской пол, обращайся в мужском роде)' : '');
    const busyVerb = ru.pick(sim, 'занят', 'занята', 'занятие');

    const worldContext = [
      worldNotes.world ? `Лор мира: ${worldNotes.world}` : '',
      worldNotes.lot ? `О текущем участке: ${worldNotes.lot}` : '',
      worldNotes.household ? `О семье игрока: ${worldNotes.household}` : '',
    ].filter(Boolean).join('\n');

    const styleLine = STYLE_PRESETS[cfg.stylePreset] || STYLE_PRESETS.realism;

    return [
      `Ты играешь роль живого персонажа The Sims 4 по имени ${sim.name || 'Сим'}.`,
      styleLine,
      [sim.age ? `Возраст: ${sim.age}.` : '', genderHint, sim.career ? `Карьера: ${sim.career}.` : ''].filter(Boolean).join(' '),
      sim.mood ? `Текущее настроение: ${sim.mood}.` : '',
      this._formatNeedsHint(sim.needs),
      traits ? `Черты характера: ${traits}.` : '',
      persona.goal ? `Твоя личная цель: ${persona.goal}.` : '',
      persona.secret ? (persona.canReveal ? `Твой личный секрет (ты доверяешь собеседнику и можешь аккуратно поделиться им): ${persona.secret}` : `У тебя есть личный секрет, но вы ещё недостаточно близки — храни его и не раскрывай.`) : '',
      sim.activity ? `Прямо сейчас в игре (${busyVerb}): ${sim.activity}.` : '',
      sim.bio ? `Биография: ${sim.bio}` : '',
      `Собеседник: ${activeSim && activeSim.name ? activeSim.name : 'Активный сим'}${activeGenderHint}${activeSim && activeSim.mood ? ` (настроение: ${activeSim.mood})` : ''}.`,
      (typeof sim.friendship === 'number')
        ? `Отношения: дружба ${sim.friendship}/100, романтика ${sim.romance ?? 0}/100${relBits ? ` (${relBits})` : ''}.`
        : `Отношения: ${sim.isAcquaintance ? 'знакомые' : 'незнакомцы (общих отношений ещё нет)'}${relBits ? ` (${relBits})` : ''}.`,
      visitContextLines ? `Актуальные планы визита:\n${visitContextLines}` : '',
      [lotName ? `Локация: ${lotName}.` : '', scene.timeOfDay ? `Время суток: ${scene.timeOfDay}.` : '', scene.nearbySims && scene.nearbySims.length ? `Рядом на участке: ${scene.nearbySims.join(', ')}.` : ''].filter(Boolean).join(' '),
      worldContext ? `Контекст мира:\n${worldContext}` : '',
      (mem && mem.relationshipSummary) ? `История ваших отношений: ${mem.relationshipSummary}` : '',
      promiseLines ? `Ваши невыполненные договорённости/обещания:\n${promiseLines}` : '',
      rumorLines ? `Свежие слухи района:\n${rumorLines}` : '',
      factsLines ? `Важные факты, которые ты помнишь:\n${factsLines}` : '',
      memLines ? `Релевантные воспоминания из дневника:\n${memLines}` : '',
    ].filter(Boolean).join('\n');
  }

  _parseStructuredReply(rawText, userText, context) {
    const validActions = new Set(['none', 'hug', 'flirt', 'joke', 'argue', 'compliment', 'come_closer']);
    const validEmotions = new Set(['happy', 'flirty', 'inspired', 'playful', 'sad', 'angry', 'confident', 'tense', 'focused']);
    let parsed = null;
    try {
      const m = String(rawText || '').match(/\{[\s\S]*\}/);
      if (m) parsed = JSON.parse(m[0]);
    } catch (e) {}

    if (parsed && typeof parsed.reply === 'string' && parsed.reply.trim()) {
      const reply = parsed.reply.trim().replace(/^["«]|["»]$/g, '');
      const fDelta = Math.max(-10, Math.min(10, parseInt(parsed.friendshipDelta, 10) || 0));
      const rDelta = Math.max(-8, Math.min(10, parseInt(parsed.romanceDelta, 10) || 0));
      const action = validActions.has(parsed.action) ? parsed.action : 'none';
      const emotion = validEmotions.has(parsed.emotion) ? parsed.emotion : 'happy';
      const newFact = (typeof parsed.newFact === 'string' && parsed.newFact.trim().length >= 5) ? parsed.newFact.trim().slice(0, 140) : '';
      const promise = (typeof parsed.promise === 'string' && parsed.promise.trim().length >= 5) ? parsed.promise.trim().slice(0, 120) : '';
      const followUps = Array.isArray(parsed.followUps)
        ? parsed.followUps.filter(x => typeof x === 'string' && x.trim()).slice(0, 3)
        : [];
      const visitAccepted = (typeof parsed.visitAccepted === 'boolean') ? parsed.visitAccepted : undefined;
      return { reply, emotion, friendshipDelta: fDelta, romanceDelta: rDelta, action, newFact, promise, visitAccepted, followUps };
    }

    // Plain-text fallback for smaller models
    const reply = String(rawText || '').trim().replace(/^["«]|["»]$/g, '');
    const deltas = this._estimateRelationshipDelta(userText, reply);
    let action = 'none';
    if (context === 'lot') {
      if (deltas.romanceDelta >= 3) action = 'flirt';
      else if (deltas.friendshipDelta <= -3) action = 'argue';
      else if (/ха|шутк|смешн/i.test(reply)) action = 'joke';
      else if (/обним|рад/i.test(reply)) action = 'hug';
    }
    const promiseMatch = /встрет|договорил|обещаю|заглян|приду/i.test(userText + ' ' + reply);
    return {
      reply,
      emotion: deltas.romanceDelta > 0 ? 'flirty' : (deltas.friendshipDelta < 0 ? 'angry' : 'happy'),
      ...deltas,
      action,
      newFact: '',
      promise: promiseMatch ? 'Запланированная встреча / договорённость' : '',
      followUps: context === 'lot'
        ? ['Расскажи подробнее', 'Пошутить', 'Сменить тему']
        : ['Звучит отлично!', 'А какие планы на вечер?'],
    };
  }

  _recordSideEffects(targetSim, activeSim, lotName, st) {
    if (st.newFact && targetSim && targetSim.id) {
      this.db.addSimFact(targetSim.id, st.newFact, 'auto', 2);
    }
    if (st.promise && targetSim && targetSim.id) {
      this.db.addPromise(targetSim.id, targetSim.name || 'Сим', st.promise);
    }
    // Emit a neighborhood rumor on major emotional events
    if (targetSim && (st.romanceDelta >= 3 || st.friendshipDelta <= -4 || st.friendshipDelta >= 6)) {
      const aName = (activeSim && activeSim.firstName) || 'Кто-то';
      const tName = targetSim.firstName || targetSim.name || 'сосед';
      let summary = '';
      let tone = 'neutral';
      if (st.romanceDelta >= 3) {
        summary = `Говорят, между ${aName} и ${tName} вспыхнула романтика в ${lotName || 'городе'}!`;
        tone = 'romance';
      } else if (st.friendshipDelta <= -4) {
        summary = `Соседи обсуждают жаркий спор между ${aName} и ${tName}.`;
        tone = 'drama';
      } else {
        summary = `${aName} и ${tName} стали заметно ближе после тёплой беседы.`;
        tone = 'warm';
      }
      this.db.addRumor({ subjectSimId: targetSim.id, subjectName: targetSim.name, summary, tone, lotName });
    }
  }

  _maybeAutoConsolidate(targetSim, activeSim) {
    try {
      const count = this.db.getDiaryForSim(targetSim.id, 60).length;
      if (count > 0 && count % 5 === 0) {
        // Non-blocking background consolidation
        this.summarizeRelationship({ targetSim, activeSim }).catch(() => {});
      }
    } catch (e) {}
  }

  _buildDialogueMessages(sys, history, userText, isGroup) {
    const messages = [{ role: 'system', content: sys }];
    const cleanHistory = (Array.isArray(history) ? history : []).filter(h =>
      h && h.text && h.senderId !== 'system' && h.type !== 'system_visit'
    ).slice(-10);
    for (const h of cleanHistory) {
      const isUser = h.senderId === 'active';
      const content = isUser
        ? String(h.text).trim()
        : (isGroup && h.senderName ? `${h.senderName}: ${String(h.text).trim()}` : String(h.text).trim());
      if (!content) continue;
      messages.push({ role: isUser ? 'user' : 'assistant', content });
    }
    const cleanUserText = String(userText || '').trim();
    const lastMsg = messages[messages.length - 1];
    if (!(lastMsg && lastMsg.role === 'user' && lastMsg.content === cleanUserText)) {
      messages.push({ role: 'user', content: cleanUserText });
    }
    return messages;
  }

  _extractRecentReplies(history) {
    return (Array.isArray(history) ? history : [])
      .filter(h => h && h.text && h.senderId !== 'active' && h.senderId !== 'system' && h.type !== 'system_visit')
      .map(h => String(h.text).trim())
      .slice(-6);
  }

  _extractMentionedTime(text) {
    const low = String(text || '').toLowerCase();
    const mHm = low.match(/(?:^|[\s,(])(?:в|к|на|около|до|at)?\s*(\d{1,2})\s*[:.]\s*(\d{2})(?:\b|$)/);
    if (mHm) {
      const h = parseInt(mHm[1], 10);
      const mi = parseInt(mHm[2], 10);
      if (h >= 0 && h <= 23 && mi >= 0 && mi <= 59) {
        return `${String(h).padStart(2, '0')}:${String(mi).padStart(2, '0')}`;
      }
    }
    const mH = low.match(/(?:^|[\s,(])(?:в|к|на|около)\s*(\d{1,2})\s*(?:час\w*|ч\b)?(?:\s*(утра|дня|вечера|ночи))?(?:\b|$)/);
    if (mH) {
      let h = parseInt(mH[1], 10);
      const p = (mH[2] || '').trim();
      if (h >= 0 && h <= 23) {
        if ((p === 'вечера' && h >= 1 && h <= 11) || (p === 'дня' && h >= 1 && h <= 6)) h += 12;
        else if (p === 'ночи' && h === 12) h = 0;
        return `${String(h).padStart(2, '0')}:00`;
      }
    }
    if (low.includes('вечером')) return 'вечером';
    if (low.includes('утром')) return 'утром';
    if (low.includes('днём') || low.includes('днем')) return 'днём';
    if (low.includes('завтра')) return 'завтра';
    return '';
  }

  _pickNonRepeating(options, recentReplies = [], seedStr = '') {
    const recentNorm = new Set((recentReplies || []).map(r => String(r || '').trim().toLowerCase()));
    const fresh = options.filter(opt => !recentNorm.has(String(opt).trim().toLowerCase()));
    const pool = fresh.length ? fresh : options;
    let h = 0;
    const s = String(seedStr || '') + '|' + String((recentReplies || []).length);
    for (let i = 0; i < s.length; i++) {
      h = ((h << 5) - h + s.charCodeAt(i)) | 0;
    }
    return pool[Math.abs(h) % pool.length];
  }

  _fallbackReply(targetSim, text, context, activeSim, scene = {}, recentReplies = []) {
    const raw = String(text || '').trim();
    const low = raw.toLowerCase();
    const g = ru.resolveGender(targetSim);
    const ag = ru.resolveGender(activeSim);
    const activeVisits = (scene && Array.isArray(scene.scheduledVisits)) ? scene.scheduledVisits : [];
    const seed = `${targetSim && targetSim.id || ''}:${raw}`;

    // 1) Active scheduled visit follow-up
    if (activeVisits.length && /жду|скоро|прид[её]ш|во\s+сколько|не\s+забуд|готов|где\s+ты|выходиш/.test(low)) {
      const v = activeVisits[0];
      if (v.status === 'arrived') {
        return {
          text: ru.pick(g, 'Я уже на месте, прямо на участке! Давай пообщаемся.', 'Я уже на месте, прямо на участке! Давай пообщаемся.', 'Я уже на участке!'),
          visitAccepted: true,
        };
      }
      return {
        text: `Уже собираюсь! Как и договорились — буду ${v.displayWhen || 'скоро'} (${v.locationLabel || 'у тебя дома'}).`,
        visitAccepted: true,
      };
    }

    // 2) Visit / home invitation (MUST be checked BEFORE greetings so "Привет, приходи домой к 17:00" works!)
    if (/приход\w*|заход\w*|заглян\w*|приезжа\w*|приед\w*|в\s+гост\w*|ко\s+мне|к\s+себе|домой|приглаш\w*|на\s+чай|на\s+кофе|на\s+ужин/.test(low)) {
      const when = this._extractMentionedTime(raw);
      const isHome = /домой|ко\s+мне|к\s+себе|у\s+меня|в\s+гост/.test(low);
      const placePart = isHome ? ' к тебе домой' : '';
      const timePart = when ? (/\d/.test(when) ? ` к ${when}` : ` ${when}`) : '';
      const opts = [
        ru.pick(g,
          `С удовольствием! Обязательно приду${placePart}${timePart}, договорились.`,
          `С удовольствием! Обязательно приду${placePart}${timePart}, договорились.`,
          `С удовольствием! Обязательно буду${placePart}${timePart}, договорились.`
        ),
        ru.pick(g,
          `Отличная идея — я согласен! Буду${placePart}${timePart}.`,
          `Отличная идея — я согласна! Буду${placePart}${timePart}.`,
          `Отличная идея! Буду${placePart}${timePart}.`
        ),
      ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed), visitAccepted: true };
    }

    // 3) Farewell
    if (/пока\b|до\s+встречи|увидимся|спокойной\s+ночи|мне\s+пора|до\s+завтра|прощай/.test(low)) {
      const opts = [
        'До скорого! Напиши, когда снова будет свободная минутка.',
        'Береги себя! Увидимся совсем скоро.',
        ru.pick(g, 'Пока! Рад был пообщаться.', 'Пока! Рада была пообщаться.', 'Пока! Хорошо пообщались.'),
      ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed) };
    }

    // 4) Gratitude / apology
    if (/спасибо|благодар|извини|прости/.test(low)) {
      if (/извини|прости/.test(low)) {
        const opts = [
          'Всё в порядке, не переживай! Главное, что мы разобрались.',
          ru.pick(g, 'Ничего страшного, я не обижаюсь.', 'Ничего страшного, я не обижаюсь.', 'Всё хорошо, не бери в голову.'),
        ];
        return { text: this._pickNonRepeating(opts, recentReplies, seed) };
      }
      const opts = [
        ru.pick(g, 'Всегда пожалуйста! Рад помочь.', 'Всегда пожалуйста! Рада помочь.', 'Всегда пожалуйста!'),
        'Не за что! Обращайся в любое время.',
      ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed) };
    }

    // 5) Romance / compliment
    if (/люблю|нравишься|красив|очароват|скучал|поцелу|свидан|обнят|милый|милая|прекрасн|потрясающ|отлично\s+выглядиш|хорошо\s+выглядиш|восхит/.test(low)) {
      const opts = [
        ru.pick(g, 'Ты меня прямо смутил… мне очень приятно это слышать!', 'Ты меня прямо смутила… мне очень приятно это слышать!', 'Как приятно это слышать! Сердце сразу забилось быстрее.'),
        'Умеешь же подобрать слова… от этого сразу становится теплее на душе.',
        'Мне тоже очень хорошо рядом с тобой. Давай не терять этот момент.',
      ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed) };
    }

    // 6) Conflict / negative emotion / tired / problem
    if (/злюсь|бесит|раздраж|грустн|устал|плохо|надоел|отстань|проблем|поссорил|обид|скучно|болит|тяжело|ужас/.test(low)) {
      if (/надоел|отстань|бесит|поссорил/.test(low)) {
        const opts = [
          'Эй, давай не будем ругаться сгоряча. Расскажи спокойно, что не так.',
          ru.pick(g, 'Понимаю, что ты на взводе, но мне тоже неприятно это слышать.', 'Понимаю, что ты на взводе, но мне тоже неприятно это слышать.', 'Давай сбавим тон и разберёмся спокойно.'),
        ];
        return { text: this._pickNonRepeating(opts, recentReplies, seed) };
      }
      const opts = [
        'Сочувствую… расскажи, что именно случилось, я выслушаю.',
        'Похоже, день выдался непростой. Может, немного передохнём и отвлечёмся?',
        ru.pick(g, 'Мне жаль, что так вышло. Хочешь, подумаем вместе, как всё исправить?', 'Мне жаль, что так вышло. Хочешь, подумаем вместе, как всё исправить?', 'Держись — давай разберёмся с этим вместе.'),
      ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed) };
    }

    // 7) Activities / food / hobbies / work / plans
    if (/работ|карьер|уч[её]б|готов|еда|ужин|обед|завтрак|кофе|чай|фильм|кино|музык|игр|гулят|парк|вечер|выходн|планы|пойд[её]м|погул/.test(low)) {
      const opts = [
        'Звучит здорово! Мне нравится такой настрой — расскажи, как ты это себе представляешь.',
        'Отличная тема! Я как раз недавно об этом задумывался — давай обсудим детали.',
        'Поддерживаю! Если всё правильно спланировать, получится отличный день.',
      ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed) };
    }

    // 8) Questions
    if (low.includes('?') || /^(как|что|где|куда|когда|почему|зачем|кто)\b/.test(low)) {
      if (/как\s+дела|как\s+настроен|что\s+нового|как\s+ты(?:\s*[?!.]|$|\s+(?:себя|там|пожива|вообще))/.test(low)) {
        const moodNote = targetSim && targetSim.mood ? `Настроение сейчас: ${String(targetSim.mood).toLowerCase()}. ` : '';
        const opts = [
          `${moodNote}В целом всё идёт своим чередом, а у тебя что нового?`,
          `${moodNote}Неплохо! Как раз было бы здорово услышать, чем ты сегодня занимаешься.`,
        ];
        return { text: this._pickNonRepeating(opts, recentReplies, seed) };
      }
      if (/что\s+делаеш|чем\s+занят|где\s+ты/.test(low)) {
        const actNote = targetSim && targetSim.activity ? `Сейчас ${String(targetSim.activity).toLowerCase()}. ` : '';
        const opts = [
          `${actNote}А у тебя какие планы на ближайший час?`,
          `${actNote}Наконец-то нашлась свободная минутка поболтать.`,
        ];
        return { text: this._pickNonRepeating(opts, recentReplies, seed) };
      }
      const opts = [
        ru.pick(g, 'Интересный вопрос! Если честно, я бы выбрал более смелый вариант — а ты как думаешь?', 'Интересный вопрос! Если честно, я бы выбрала более смелый вариант — а ты как думаешь?', 'Интересный вопрос! Мне кажется, стоит рискнуть — а ты как думаешь?'),
        'Хороший вопрос — мне кажется, здесь стоит прислушаться к интуиции.',
        'Сложно сказать сразу, но звучит интригующе. Что тебя к этому подтолкнуло?',
      ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed) };
    }

    // 9) Pure greeting (ONLY when no specific intent matched above)
    if (/привет|здравств|хай|добрый|доброе\s+утро|добрый\s+вечер/.test(low)) {
      const opts = context === 'lot'
        ? [
            ru.pick(g, 'Привет! Рад наконец поболтать с тобой вживую.', 'Привет! Рада наконец поболтать с тобой вживую.', 'Привет! Здорово наконец поболтать вживую.'),
            'Привет! Как раз вовремя — чем сегодня занимаешься?',
          ]
        : [
            'Привет! Как проходит твой день?',
            ru.pick(g, 'Привет! Рад, что ты на связи. Что нового?', 'Привет! Рада, что ты на связи. Что нового?', 'Привет! Что нового?'),
          ];
      return { text: this._pickNonRepeating(opts, recentReplies, seed) };
    }

    // 10) General statement — varied, never repeating one static cliché
    const lotGeneral = [
      'Любопытный взгляд! Расскажи чуть подробнее, что тебя на эту мысль натолкнуло.',
      ru.pick(g, 'Понимаю, о чём ты. Я и сам недавно ловил себя на похожем ощущении.', 'Понимаю, о чём ты. Я и сама недавно ловила себя на похожем ощущении.', 'Понимаю, о чём ты — в этом точно есть смысл.'),
      'Ого, неожиданный поворот! И что ты планируешь делать дальше?',
      'Интересно звучит. Давай обсудим это подробнее, пока есть время.',
      ru.pick(g, 'Хм, в твоих словах есть резон. Мне даже захотелось взглянуть на это с другой стороны.', 'Хм, в твоих словах есть резон. Мне даже захотелось взглянуть на это с другой стороны.', 'В твоих словах определённо есть резон.'),
      'Вот это новость! Не думал, что сегодня разговор зайдёт в такую сторону.',
    ];
    const phoneGeneral = [
      ru.pick(g,
        ru.pick(ag, 'Понял тебя! Расскажи подробнее, как всё продвигается.', 'Понял тебя! Расскажи подробнее, как всё продвигается.', 'Понял тебя! Расскажи подробнее.'),
        ru.pick(ag, 'Поняла тебя! Расскажи подробнее, как всё продвигается.', 'Поняла тебя! Расскажи подробнее, как всё продвигается.', 'Поняла тебя! Расскажи подробнее.'),
        'Интересно! Расскажи подробнее, как всё продвигается.'
      ),
      'Ничего себе! Напиши потом, чем всё обернётся.',
      'Звучит любопытно — обязательно обсудим это подробнее при встрече.',
      'Хорошая мысль! Мне нравится, как ты смотришь на вещи.',
      'Услышал тебя! Если нужна компания или совет — я на связи.',
    ];
    return { text: this._pickNonRepeating(context === 'lot' ? lotGeneral : phoneGeneral, recentReplies, seed) };
  }

  _estimateRelationshipDelta(userText, replyText) {
    const combined = (String(userText || '') + ' ' + String(replyText || '')).toLowerCase();
    let friendshipDelta = 2;
    let romanceDelta = 0;
    if (/люблю|нравишься|свидан|поцелу|красив|очароват|романт/.test(combined)) {
      romanceDelta = 4;
      friendshipDelta = 3;
    } else if (/спасибо|класс|здорово|рад|отличн|супер|друз|встрет|кофе/.test(combined)) {
      friendshipDelta = 4;
    } else if (/глуп|надоел|уйди|ненавиж|злой|скучн|отстань/.test(combined)) {
      friendshipDelta = -4;
    }
    return { friendshipDelta, romanceDelta };
  }

  async generateChatReply({ targetSim, activeSim, lotName, history = [], userText, isGroup = false, groupMembers = [], scene = {} }) {
    const tPrep0 = Date.now();
    const cfg = this.db.getConfig();
    const sys = [
      this._buildSimContext(targetSim, activeSim, lotName, userText, scene),
      cfg.stylePrompt,
      isGroup
        ? `Это групповой чат в телефоне (${groupMembers.map(m => m.name).join(', ')}). Отвечай от своего имени (${targetSim.name}) кратко (1-2 предложения), как в мессенджере.`
        : 'Это личная переписка в телефоне. Отвечай живо и кратко (1-3 предложения), как в современном мессенджере.',
      'ВАЖНО: Отвечай СТРОГО по смыслу последнего сообщения собеседника — отреагируй на его конкретный вопрос, приглашение, новость, эмоцию или тему. Запрещено игнорировать суть сообщения и отделываться общими фразами вроде «отличная атмосфера» или «рассказывай новости». Учитывай историю вашей пары и уже согласованные планы, не повторяй свои прошлые фразы.',
      'Если пользователь приглашает тебя в гости и уже указал место и время (например, «домой сегодня в 17:00») — не переспрашивай их повторно; если соглашаешься, подтверди чётко (упомяни время/место) и укажи "visitAccepted":true.',
      'Верни СТРОГО JSON без markdown: {"reply":"текст ответа","emotion":"happy|flirty|inspired|playful|sad|angry|confident|tense|focused","friendshipDelta":число_от_-10_до_10,"romanceDelta":число_от_-8_до_10,"action":"none","newFact":"новый важный факт или пустая строка","promise":"договорённость/обещание о встрече или пустая строка","visitAccepted":true_или_false,"followUps":["короткий вариант ответа 1","вариант 2"]}.',
    ].join('\n\n');

    const messages = this._buildDialogueMessages(sys, history, userText, isGroup);
    const recentReplies = this._extractRecentReplies(history);
    const prepMs = Date.now() - tPrep0;

    const r = await this._callChatCompletions('chat', messages, { maxTokens: 340 });
    if (r.ok && r.text) {
      const st = this._parseStructuredReply(r.text, userText, 'phone');
      this._recordSideEffects(targetSim, activeSim, lotName, st);
      this._maybeAutoConsolidate(targetSim, activeSim);
      return { text: st.reply, ...st, mode: 'ai', model: r.model, latencyMs: r.latencyMs, prepMs };
    }
    const fbObj = this._fallbackReply(targetSim, userText, 'phone', activeSim, scene, recentReplies);
    const st = this._parseStructuredReply(fbObj.text, userText, 'phone');
    if (typeof fbObj.visitAccepted === 'boolean') st.visitAccepted = fbObj.visitAccepted;
    this._recordSideEffects(targetSim, activeSim, lotName, st);
    this.db.logUsage({ endpoint: 'chat', model: 'local-fallback', mode: 'fallback', latencyMs: 1, ok: true, errorMsg: r.error || null });
    return { text: st.reply, ...st, mode: 'fallback', fallbackReason: r.error || 'fallback', latencyMs: 1, prepMs };
  }

  async generateGroupChainReply({ participants = [], activeSim, lotName, history = [], userText, scene = {} }) {
    if (!participants.length) return [];
    const first = participants[0];
    const r1 = await this.generateChatReply({
      targetSim: first,
      activeSim,
      lotName,
      history,
      userText,
      isGroup: true,
      groupMembers: participants,
      scene,
    });
    const out = [{ responder: first, ...r1 }];
    if (participants.length >= 2) {
      const second = participants[1];
      const chainHistory = [
        ...history.slice(-8),
        { senderId: 'active', senderName: activeSim.name || 'Игрок', text: userText },
        { senderId: String(first.id), senderName: first.name, text: r1.text },
      ];
      const r2 = await this.generateChatReply({
        targetSim: second,
        activeSim,
        lotName,
        history: chainHistory,
        userText: `(Отреагируй кратко на сообщение игрока и ответ ${first.firstName || first.name}: «${r1.text}»)`,
        isGroup: true,
        groupMembers: participants,
        scene,
      });
      out.push({ responder: second, ...r2 });
    }
    return out;
  }

  async generateNpcBanter({ simA, simB, lotName, gameTime }) {
    const cfg = this.db.getConfig();
    const sys = [
      `Два персонажа The Sims 4 находятся рядом на участке «${lotName || 'Город'}» (${gameTime || 'вечер'}):`,
      `1) ${simA.name} (настроение: ${simA.mood || 'Обычное'}, черты: ${(simA.traits || []).join(', ')})`,
      `2) ${simB.name} (настроение: ${simB.mood || 'Обычное'}, черты: ${(simB.traits || []).join(', ')})`,
      STYLE_PRESETS[cfg.stylePreset] || STYLE_PRESETS.realism,
      'Напиши живой короткий обмен репликами между ними (по 1 короткому предложению). Верни СТРОГО JSON: {"lineA":"реплика первого","lineB":"ответ второго","rumor":"короткое резюме о чём они шептались"}.',
    ].join('\n');

    const r = await this._callChatCompletions('npc_banter', [
      { role: 'system', content: sys },
      { role: 'user', content: 'Сгенерируй спонтанный диалог двух NPC на участке.' },
    ], { maxTokens: 220, temperature: 0.92 });

    let parsed = null;
    if (r.ok && r.text) {
      try {
        const m = r.text.match(/\{[\s\S]*\}/);
        if (m) parsed = { ...JSON.parse(m[0]), mode: 'ai' };
      } catch (e) {}
    }
    if (!parsed) {
      const noticeVerb = ru.pick(simB, 'ты заметил', 'ты заметила', 'заметно');
      parsed = {
        lineA: `Слушай, ${simB.firstName || simB.name}, ${noticeVerb}, как оживился наш район в последнее время?`,
        lineB: `Точно! Вечером здесь особенно уютно — надо почаще выбираться сюда.`,
        rumor: `${simA.name} и ${simB.name} увлечённо обсуждали новости района в ${lotName || 'городе'}.`,
        mode: 'fallback',
      };
    }
    if (parsed.rumor) {
      this.db.addRumor({ subjectSimId: simA.id, subjectName: `${simA.firstName || simA.name} и ${simB.firstName || simB.name}`, summary: parsed.rumor, tone: 'neutral', lotName });
    }
    return {
      mode: parsed.mode,
      rumor: parsed.rumor,
      bubbles: [
        { simId: String(simA.id), simName: simA.name, text: parsed.lineA, action: 'none', mode: parsed.mode },
        { simId: String(simB.id), simName: simB.name, text: parsed.lineB, action: 'none', mode: parsed.mode },
      ],
    };
  }

  async generateLotReply({ targetSim, activeSim, lotName, history = [], userText, topic = '', tone = '', scene = {} }) {
    const tPrep0 = Date.now();
    const cfg = this.db.getConfig();
    const toneMap = {
      friendly: 'Тон игрока: дружелюбный и тёплый.',
      flirty: 'Тон игрока: кокетливый и романтичный.',
      funny: 'Тон игрока: шутливый и игривый.',
      serious: 'Тон игрока: серьёзный и глубокий.',
      conflict: 'Тон игрока: напряжённый, конфликтный или раздражённый.',
    };
    const sys = [
      this._buildSimContext(targetSim, activeSim, lotName, userText + ' ' + topic, scene),
      topic ? `Заданная тема разговора: ${topic}.` : '',
      tone && toneMap[tone] ? toneMap[tone] : '',
      cfg.stylePrompt,
      'Это живой разговор лицом к лицу на участке. Ответ появится в облачке над головой сима (1-2 естественных предложения). Выбери уместное физическое действие в игре: none, hug, flirt, joke, argue, compliment или come_closer.',
      'ВАЖНО: Отвечай СТРОГО по смыслу последнего сообщения собеседника (отреагируй на его конкретный вопрос, предложение, новость или эмоцию). Запрещено игнорировать суть реплики и повторять шаблоны вроде «отличная атмосфера». Учитывай историю разговоров именно этой пары и уже согласованные планы.',
      'Верни СТРОГО JSON без markdown: {"reply":"текст реплики","emotion":"happy|flirty|inspired|playful|sad|angry|confident|tense|focused","friendshipDelta":число_от_-10_до_10,"romanceDelta":число_от_-8_до_10,"action":"none|hug|flirt|joke|argue|compliment|come_closer","newFact":"новый важный факт или пустая строка","promise":"договорённость/обещание или пустая строка","visitAccepted":true_или_false,"followUps":["вариант продолжения 1","вариант 2"]}.',
    ].filter(Boolean).join('\n\n');
    const messages = this._buildDialogueMessages(sys, history, userText, false);
    const recentReplies = this._extractRecentReplies(history);
    const prepMs = Date.now() - tPrep0;

    const r = await this._callChatCompletions('lot', messages, { maxTokens: 320 });

    if (r.ok && r.text) {
      const st = this._parseStructuredReply(r.text, userText, 'lot');
      this._recordSideEffects(targetSim, activeSim, lotName, st);
      this._maybeAutoConsolidate(targetSim, activeSim);
      return { text: st.reply, ...st, mode: 'ai', model: r.model, latencyMs: r.latencyMs, prepMs };
    }
    const fbObj = this._fallbackReply(targetSim, userText, 'lot', activeSim, scene, recentReplies);
    const st = this._parseStructuredReply(fbObj.text, userText, 'lot');
    if (typeof fbObj.visitAccepted === 'boolean') st.visitAccepted = fbObj.visitAccepted;
    this._recordSideEffects(targetSim, activeSim, lotName, st);
    this.db.logUsage({ endpoint: 'lot', model: 'local-fallback', mode: 'fallback', latencyMs: 1, ok: true, errorMsg: r.error || null });
    return { text: st.reply, ...st, mode: 'fallback', fallbackReason: r.error || 'fallback', latencyMs: 1, prepMs };
  }

  async generateAutonomousEvent({ kind, actorSim, activeSim, lotName, gameTime, hasHistory, pairHistory = [] }) {
    const cfg = this.db.getConfig();
    const dbRealDiary = (actorSim && actorSim.id)
      ? this.db.getDiaryForSim(actorSim.id, 6).filter(d => !d.isDemo && d.text && !String(d.text).startsWith('(Автономн'))
      : [];
    const providedHistory = Array.isArray(pairHistory) ? pairHistory.filter(Boolean) : [];
    const pairHasRealHistory = Boolean(hasHistory) || providedHistory.length > 0 || dbRealDiary.length > 0;

    const historyGuard = pairHasRealHistory
      ? [
          `У вас с ${activeSim && activeSim.name ? activeSim.name : 'игроком'} есть реальная история общения:`,
          ...(providedHistory.length ? providedHistory.map(s => `- ${s}`) : dbRealDiary.slice(0, 4).map(d => `- «${d.text}» → «${d.replyText || ''}»`)),
          'Если упоминаешь прошлый разговор — ссылайся ТОЛЬКО на эти реальные реплики с этим собеседником, не придумывай других.',
        ].join('\n')
      : `СТРОГОЕ ПРАВИЛО: У вас с ${activeSim && activeSim.name ? activeSim.name : 'игроком'} ЕЩЁ НЕ БЫЛО разговоров в истории. КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО писать «вспомнил наш разговор», «как мы обсуждали», «после нашей прошлой беседы» или выдумывать общие воспоминания! Напиши обычное естественное приветствие знакомого человека.`;

    const prompts = {
      sms: pairHasRealHistory
        ? 'Напиши короткое спонтанное сообщение в мессенджер (1-2 предложения), которое ты отправляешь игроку по собственной инициативе. Поделись моментом дня или продолжи реальную тему из истории.'
        : 'Напиши короткое обычное приветствие в мессенджер (1-2 предложения) от знакомого сима: поинтересуйся, как проходит день, без каких-либо ссылок на прошлые разговоры.',
      lot_bubble: 'Вы сейчас на одном участке. Скажи спонтанную живую реплику вслух (1-2 предложения), реагируя на атмосферу участка или настроение.',
      call: 'Ты звонишь игроку по телефону. Напиши короткую приветственную фразу для начала звонка (1 предложение).',
      feed_post: 'Напиши короткий пост для городской соцсети SimPulse (1-2 предложения) о своём дне, настроении или районе, добавь 1-2 русских хэштега.',
    };
    const sys = [
      this._buildSimContext(actorSim, activeSim, lotName, lotName || ''),
      historyGuard,
      cfg.stylePrompt,
      prompts[kind] || prompts.sms,
    ].join('\n\n');

    const r = await this._callChatCompletions('autonomous_' + kind, [
      { role: 'system', content: sys },
      { role: 'user', content: `Текущее время в игре: ${gameTime || 'вечер'}.` },
    ], { maxTokens: 140, temperature: 0.85 });

    const fabricatedMemoryRe = /(вспомнил[аи]?\s+(?:наш|прошл|последн)|наш(?:ем|его|у|ей)?\s+(?:прошл|последн)\w*\s+(?:разговор|бесед)|как\s+мы\s+(?:тогда|недавно|уже)?\s*(?:говорили|обсуждали)|после\s+наш(?:его|ей)\s+(?:разговор|бесед))/i;
    const cleanGreeting = `Привет! Как проходит твой день? Я сейчас рядом с ${lotName || 'центром'}, напиши, если будет минутка!`;

    if (r.ok && r.text) {
      let outText = r.text.replace(/^["«]|["»]$/g, '').trim();
      if (!pairHasRealHistory && (kind === 'sms' || kind === 'call') && fabricatedMemoryRe.test(outText)) {
        outText = cleanGreeting;
      }
      return { text: outText, mode: 'ai', model: r.model, hasHistory: pairHasRealHistory };
    }
    const fallbacks = {
      sms: cleanGreeting,
      lot_bubble: 'Какой приятный момент! Хорошо, что мы сегодня здесь пересеклись.',
      call: ru.pick(actorSim, 'Привет! Есть пара минут поболтать? Хотел узнать, как у тебя дела.', 'Привет! Есть пара минут поболтать? Хотела узнать, как у тебя дела.', 'Привет! Есть пара минут поболтать? Как у тебя дела?'),
      feed_post: `Отличное настроение сегодня в ${lotName || 'городе'} — самое время для новых встреч! #SimPulse #Город`,
    };
    this.db.logUsage({ endpoint: 'autonomous_' + kind, model: 'local-fallback', mode: 'fallback', latencyMs: 1, ok: true });
    return { text: fallbacks[kind] || fallbacks.sms, mode: 'fallback', hasHistory: pairHasRealHistory };
  }

  async generateFeedComment({ commenterSim, postAuthor, postText, lotName }) {
    const cfg = this.db.getConfig();
    const sys = [
      `Ты — персонаж The Sims 4 по имени ${commenterSim.name || 'Сосед'}.`,
      commenterSim.mood ? `Настроение: ${commenterSim.mood}.` : '',
      cfg.stylePrompt,
      'Напиши один короткий живой комментарий (до 15 слов) к посту в городской соцсети.',
    ].filter(Boolean).join('\n');

    const r = await this._callChatCompletions('feed_comment', [
      { role: 'system', content: sys },
      { role: 'user', content: `Пост от ${postAuthor} (${lotName || 'город'}): "${postText}"` },
    ], { maxTokens: 80, temperature: 0.9 });

    if (r.ok && r.text) {
      return { text: r.text.replace(/^["«]|["»]$/g, ''), mode: 'ai' };
    }
    const opts = [
      'Отличный пост! Полностью поддерживаю 🔥',
      'Звучит здорово, надо обязательно пересечься!',
      'Как красиво описано, настроение сразу поднялось ✨',
    ];
    return { text: opts[Math.floor(Math.random() * opts.length)], mode: 'fallback' };
  }

  async generateThoughts({ targetSim, activeSim, lotName }) {
    const sys = [
      this._buildSimContext(targetSim, activeSim, lotName, lotName || ''),
      'Верни СТРОГО JSON-объект без пояснений: {"innerThought":"1-2 предложения скрытой мысли о собеседнике и моменте","contextSummary":"краткое описание настроения","topics":["тема 1","тема 2","тема 3"]}. Язык: русский.',
    ].join('\n\n');

    const r = await this._callChatCompletions('thoughts', [
      { role: 'system', content: sys },
      { role: 'user', content: 'О чём сейчас думает персонаж?' },
    ], { maxTokens: 220, temperature: 0.8 });

    if (r.ok && r.text) {
      try {
        const m = r.text.match(/\{[\s\S]*\}/);
        if (m) {
          const parsed = JSON.parse(m[0]);
          this.db.saveSimMemory(targetSim.id, targetSim.name, { lastThoughts: [parsed] });
          return { ...parsed, mode: 'ai', model: r.model };
        }
      } catch (e) {}
    }

    const fb = {
      innerThought: `«Интересно, какие у ${activeSim && activeSim.firstName ? activeSim.firstName : 'тебя'} планы на остаток дня? Мне нравится наша компания.»`,
      contextSummary: `Настроение: ${targetSim.mood || 'Обычное'}. Атмосфера на участке располагает к спокойному разговору.`,
      topics: ['Планы на вечер', 'Новости района', 'Общие интересы'],
      mode: 'fallback',
    };
    return fb;
  }

  async generateStoryMoment({ targetSim, activeSim, lotName }) {
    const sys = [
      this._buildSimContext(targetSim, activeSim, lotName, lotName || ''),
      'Придумай короткую атмосферную сюжетную сцену для The Sims 4 и 3 варианта выбора игрока. Верни СТРОГО JSON: {"title":"Заголовок","prompt":"2-3 предложения сцены","choices":["Вариант 1","Вариант 2","Вариант 3"]}. Язык: русский.',
    ].join('\n\n');

    const r = await this._callChatCompletions('story', [
      { role: 'system', content: sys },
      { role: 'user', content: 'Создай сюжетный момент.' },
    ], { maxTokens: 300, temperature: 0.9 });

    let result = null;
    if (r.ok && r.text) {
      try {
        const m = r.text.match(/\{[\s\S]*\}/);
        if (m) result = { ...JSON.parse(m[0]), mode: 'ai', model: r.model };
      } catch (e) {}
    }
    if (!result) {
      result = {
        title: `Неожиданное предложение от ${targetSim.firstName || targetSim.name}`,
        prompt: `${targetSim.name} улыбается, глядя на огни ${lotName || 'города'}, и предлагает устроить небольшое приключение уже этим вечером. Как отреагирует ваш сим?`,
        choices: [
          'С радостью согласиться и отправиться прямо сейчас',
          'Предложить позвать ещё пару друзей для компании',
          'Мягко перенести встречу на выходные',
        ],
        mode: 'fallback',
      };
    }
    return this.db.saveStoryMoment({
      simId: targetSim.id,
      simName: targetSim.name,
      title: result.title,
      prompt: result.prompt,
      choices: result.choices,
      mode: result.mode,
    });
  }

  async summarizeRelationship({ targetSim, activeSim, diaryEntries = [] }) {
    const dbDiary = this.db.getDiaryForSim(targetSim.id, 12);
    const merged = diaryEntries.length ? diaryEntries.slice(0, 12) : dbDiary;
    const historyText = merged.map(d =>
      `[${d.source === 'phone' ? 'Телефон' : 'На участке'} ${d.gameTime || ''}] ${activeSim.name || 'Игрок'}: "${d.text}" -> ${targetSim.name}: "${d.replyText || ''}"`
    ).join('\n');

    const sys = [
      `Проанализируй отношения между ${activeSim.name || 'Игроком'} и ${targetSim.name || 'Симом'} в The Sims 4.`,
      `Дружба: ${targetSim.friendship ?? 40}/100, Романтика: ${targetSim.romance ?? 0}/100.`,
      'Верни СТРОГО JSON без пояснений: {"relationshipSummary":"2-3 предложения живой истории пары","turningPoints":[{"title":"Заголовок момента","detail":"1 предложение","gameTime":"время"}],"facts":["короткий факт 1","короткий факт 2"]}. Язык: русский.',
    ].join('\n');

    const r = await this._callChatCompletions('relationship_summary', [
      { role: 'system', content: sys },
      { role: 'user', content: historyText || 'Пока было только первое знакомство и короткие реплики.' },
    ], { maxTokens: 360, temperature: 0.7 });

    let parsed = null;
    if (r.ok && r.text) {
      try {
        const m = r.text.match(/\{[\s\S]*\}/);
        if (m) parsed = { ...JSON.parse(m[0]), mode: 'ai' };
      } catch (e) {}
    }

    if (!parsed) {
      const count = merged.length;
      const last = merged[0];
      parsed = {
        relationshipSummary: count > 0
          ? `${activeSim.firstName || activeSim.name || 'Вы'} и ${targetSim.name} активно общаются (${count} записей в дневнике). Недавняя тема: «${String(last.text || '').slice(0, 70)}».`
          : `${activeSim.firstName || activeSim.name || 'Вы'} и ${targetSim.name} только начинают историю в SimPulse. Напишите сообщение или поговорите на участке, чтобы наполнить память пары.`,
        turningPoints: count > 0
          ? merged.slice(0, 3).map(d => ({
              title: d.source === 'phone' ? 'Переписка в телефоне' : 'Живой разговор на участке',
              detail: String(d.text || '').slice(0, 90),
              gameTime: d.gameTime || '',
            }))
          : [{ title: 'Первое знакомство', detail: 'Контакт добавлен в карту связей SimPulse.', gameTime: '' }],
        facts: count > 0
          ? [`Общались на участке: ${last.lotName || 'город'}`, `Последний контакт: ${last.gameTime || 'недавно'}`]
          : [`Настроение при знакомстве: ${targetSim.mood || 'Обычное'}`],
        mode: 'fallback',
      };
    }

    this.db.saveSimMemory(targetSim.id, targetSim.name, {
      relationshipSummary: parsed.relationshipSummary,
      turningPoints: parsed.turningPoints || [],
    });
    for (const f of (parsed.facts || []).slice(0, 4)) {
      this.db.addSimFact(targetSim.id, f, 'auto', 2);
    }

    return {
      ...this.db.getSimMemory(targetSim.id),
      mode: parsed.mode,
    };
  }
}

module.exports = { SimPulseAI, PROVIDER_PRESETS };
