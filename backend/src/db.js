// SimPulse Backend SQLite Database (Node 24 built-in node:sqlite, zero external dependencies)
'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { DatabaseSync } = require('node:sqlite');

const DEFAULT_AI_CONFIG = {
  provider: 'openrouter',
  baseUrl: 'https://openrouter.ai/api/v1',
  apiKey: '',
  model: 'openai/gpt-4o-mini',
  temperature: 0.85,
  maxTokens: 320,
  dailyLimit: 500,
  language: 'ru',
  stylePreset: 'realism',
  stylePrompt: 'Отвечай естественно, живо и кратко на русском языке от лица персонажа The Sims 4. Без мета-комментариев об ИИ.',
};

class SimPulseDB {
  constructor(dbPath) {
    const dir = path.dirname(dbPath);
    fs.mkdirSync(dir, { recursive: true });
    this.db = new DatabaseSync(dbPath);
    this.db.exec('PRAGMA journal_mode = WAL;');
    this.db.exec('PRAGMA foreign_keys = ON;');
    this._migrate();
    this._seedIfEmpty();
  }

  _migrate() {
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS ai_config (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        provider TEXT NOT NULL,
        base_url TEXT NOT NULL,
        api_key TEXT NOT NULL,
        model TEXT NOT NULL,
        temperature REAL NOT NULL,
        max_tokens INTEGER NOT NULL,
        daily_limit INTEGER NOT NULL,
        language TEXT NOT NULL,
        style_prompt TEXT NOT NULL,
        updated_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS usage_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        endpoint TEXT NOT NULL,
        model TEXT NOT NULL,
        mode TEXT NOT NULL,
        prompt_tokens INTEGER NOT NULL DEFAULT 0,
        completion_tokens INTEGER NOT NULL DEFAULT 0,
        total_tokens INTEGER NOT NULL DEFAULT 0,
        latency_ms INTEGER NOT NULL DEFAULT 0,
        ok INTEGER NOT NULL DEFAULT 1,
        error_msg TEXT,
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS diary_entries (
        id TEXT PRIMARY KEY,
        sim_ids_json TEXT NOT NULL,
        sim_names_json TEXT NOT NULL,
        source TEXT NOT NULL,
        text TEXT NOT NULL,
        reply_text TEXT,
        reply_author TEXT,
        summary TEXT,
        game_time TEXT,
        lot_name TEXT,
        mood TEXT,
        mode TEXT NOT NULL DEFAULT 'fallback',
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS sim_memories (
        sim_id TEXT PRIMARY KEY,
        sim_name TEXT NOT NULL,
        bio TEXT,
        relationship_summary TEXT,
        turning_points_json TEXT,
        last_thoughts_json TEXT,
        updated_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS sim_facts (
        id TEXT PRIMARY KEY,
        sim_id TEXT NOT NULL,
        fact_text TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'general',
        importance INTEGER NOT NULL DEFAULT 1,
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS world_notes (
        scope TEXT PRIMARY KEY,
        text TEXT NOT NULL,
        updated_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS neighborhood_rumors (
        id TEXT PRIMARY KEY,
        subject_sim_id TEXT,
        subject_name TEXT NOT NULL,
        summary TEXT NOT NULL,
        tone TEXT NOT NULL DEFAULT 'neutral',
        lot_name TEXT,
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS promises (
        id TEXT PRIMARY KEY,
        sim_id TEXT NOT NULL,
        sim_name TEXT NOT NULL,
        title TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS feed_posts (
        id TEXT PRIMARY KEY,
        tab TEXT NOT NULL DEFAULT 'for_you',
        author TEXT NOT NULL,
        author_id TEXT,
        handle TEXT NOT NULL,
        lot TEXT NOT NULL,
        text TEXT NOT NULL,
        likes INTEGER NOT NULL DEFAULT 0,
        liked INTEGER NOT NULL DEFAULT 0,
        has_image INTEGER NOT NULL DEFAULT 0,
        image_url TEXT,
        palette_json TEXT,
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS feed_notifications (
        id TEXT PRIMARY KEY,
        actor TEXT NOT NULL,
        kind TEXT NOT NULL,
        text TEXT NOT NULL,
        post_id TEXT,
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS feed_comments (
        id TEXT PRIMARY KEY,
        post_id TEXT NOT NULL,
        author TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        FOREIGN KEY (post_id) REFERENCES feed_posts(id) ON DELETE CASCADE
      );

      CREATE TABLE IF NOT EXISTS rooms (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        host TEXT NOT NULL,
        topic TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Онлайн',
        members_json TEXT NOT NULL,
        created_at INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS room_messages (
        id TEXT PRIMARY KEY,
        room_id TEXT NOT NULL,
        author TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE CASCADE
      );

      CREATE TABLE IF NOT EXISTS story_moments (
        id TEXT PRIMARY KEY,
        sim_id TEXT NOT NULL,
        sim_name TEXT NOT NULL,
        title TEXT NOT NULL,
        prompt TEXT NOT NULL,
        choices_json TEXT NOT NULL,
        chosen TEXT,
        outcome TEXT,
        mode TEXT NOT NULL DEFAULT 'fallback',
        created_at INTEGER NOT NULL
      );
    `);
    // Safe column migrations for existing DBs
    try { this.db.exec('ALTER TABLE feed_posts ADD COLUMN author_id TEXT;'); } catch (e) {}
    try { this.db.exec('ALTER TABLE feed_posts ADD COLUMN image_url TEXT;'); } catch (e) {}
    try { this.db.exec("ALTER TABLE ai_config ADD COLUMN style_preset TEXT DEFAULT 'realism';"); } catch (e) {}
    try { this.db.exec('ALTER TABLE sim_memories ADD COLUMN goal TEXT;'); } catch (e) {}
    try { this.db.exec('ALTER TABLE sim_memories ADD COLUMN secret TEXT;'); } catch (e) {}
    try { this.db.exec('ALTER TABLE sim_memories ADD COLUMN secret_revealed INTEGER DEFAULT 0;'); } catch (e) {}
    try { this.db.exec('ALTER TABLE promises ADD COLUMN actor_sim_id TEXT;'); } catch (e) {}
    try { this.db.exec('ALTER TABLE promises ADD COLUMN actor_sim_name TEXT;'); } catch (e) {}
    try { this.db.exec('ALTER TABLE promises ADD COLUMN game_time TEXT;'); } catch (e) {}
    try { this.db.exec("ALTER TABLE promises ADD COLUMN kind TEXT DEFAULT 'manual';"); } catch (e) {}
    try { this.db.exec("ALTER TABLE promises ADD COLUMN verify_mode TEXT DEFAULT 'manual';"); } catch (e) {}
    try { this.db.exec('ALTER TABLE promises ADD COLUMN linked_visit_id TEXT;'); } catch (e) {}
    try { this.db.exec('ALTER TABLE promises ADD COLUMN status_detail TEXT;'); } catch (e) {}
  }

  _seedIfEmpty() {
    const now = Math.floor(Date.now() / 1000);
    const cfg = this.db.prepare('SELECT id FROM ai_config WHERE id = 1').get();
    if (!cfg) {
      this.db.prepare(`
        INSERT INTO ai_config (id, provider, base_url, api_key, model, temperature, max_tokens, daily_limit, language, style_prompt, updated_at)
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      `).run(
        process.env.SIMPULSE_AI_PROVIDER || DEFAULT_AI_CONFIG.provider,
        process.env.SIMPULSE_AI_BASE_URL || DEFAULT_AI_CONFIG.baseUrl,
        process.env.SIMPULSE_AI_API_KEY || DEFAULT_AI_CONFIG.apiKey,
        process.env.SIMPULSE_AI_MODEL || DEFAULT_AI_CONFIG.model,
        DEFAULT_AI_CONFIG.temperature,
        DEFAULT_AI_CONFIG.maxTokens,
        DEFAULT_AI_CONFIG.dailyLimit,
        DEFAULT_AI_CONFIG.language,
        DEFAULT_AI_CONFIG.stylePrompt,
        now
      );
    }

    const postCount = this.db.prepare('SELECT COUNT(*) AS c FROM feed_posts').get().c;
    if (postCount === 0) {
      const ins = this.db.prepare(`
        INSERT INTO feed_posts (id, tab, author, handle, lot, text, likes, liked, has_image, palette_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      `);
      ins.run('post-seed-1', 'for_you', 'Елена Соколова', '@elena.willow', 'Виллоу Крик · Парк',
        'В парке сегодня невероятный закат. Кто-нибудь хочет пересечься на чашку кофе?', 24, 0, 1,
        JSON.stringify(['#1a2a6c', '#b21f1f', '#fdbb2d']), now - 720);
      ins.run('post-seed-2', 'friends', 'Марк Громов', '@mark.builds', 'Домашний участок',
        'Наконец-то закончил освещение на веранде. Вечером смотрится как открытка.', 18, 1, 0, null, now - 3600);
      ins.run('post-seed-3', 'other_worlds', 'Алиса Ветрова', '@alisa.sanmyshuno', 'Сан Мишуно · Рынок специй',
        'На фестивале специй сегодня особенно шумно и вкусно. Рекомендую заглянуть!', 61, 0, 1,
        JSON.stringify(['#0f2027', '#203a43', '#2c5364']), now - 10800);

      this.db.prepare('INSERT INTO feed_comments (id, post_id, author, text, created_at) VALUES (?, ?, ?, ?, ?)')
        .run('cmt-seed-1', 'post-seed-1', 'Марк Громов', 'Уже иду! Возьми столик у фонтана.', now - 540);
    }

    const roomCount = this.db.prepare('SELECT COUNT(*) AS c FROM rooms').get().c;
    if (roomCount === 0) {
      this.db.prepare(`
        INSERT INTO rooms (id, name, host, topic, status, members_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
      `).run('room-seed-1', 'Вечерний Виллоу Крик', 'Елена Соколова', 'Совместная прогулка и обмен новостями',
        'Онлайн · Сервер', JSON.stringify(['Елена Соколова', 'Марк Громов']), now - 1800);
    }
  }

  // ==================== AI CONFIG ====================
  getConfig() {
    const r = this.db.prepare('SELECT * FROM ai_config WHERE id = 1').get();
    return {
      provider: r.provider,
      baseUrl: r.base_url,
      apiKey: r.api_key,
      hasApiKey: !!(r.api_key && r.api_key.trim().length > 0),
      apiKeyMasked: r.api_key ? (r.api_key.slice(0, 4) + '••••' + r.api_key.slice(-4)) : '',
      model: r.model,
      temperature: r.temperature,
      maxTokens: r.max_tokens,
      dailyLimit: r.daily_limit,
      language: r.language,
      stylePreset: r.style_preset || 'realism',
      stylePrompt: r.style_prompt,
      updatedAt: r.updated_at,
    };
  }

  updateConfig(patch) {
    const cur = this.getConfig();
    const next = {
      provider: patch.provider !== undefined ? String(patch.provider) : cur.provider,
      baseUrl: patch.baseUrl !== undefined ? String(patch.baseUrl).trim().replace(/\/+$/, '') : cur.baseUrl,
      apiKey: (patch.apiKey !== undefined && patch.apiKey !== '__KEEP__') ? String(patch.apiKey).trim() : cur.apiKey,
      model: patch.model !== undefined ? String(patch.model).trim() : cur.model,
      temperature: patch.temperature !== undefined ? Math.max(0, Math.min(2, Number(patch.temperature))) : cur.temperature,
      maxTokens: patch.maxTokens !== undefined ? Math.max(40, Math.min(2000, parseInt(patch.maxTokens, 10) || 320)) : cur.maxTokens,
      dailyLimit: patch.dailyLimit !== undefined ? Math.max(10, parseInt(patch.dailyLimit, 10) || 500) : cur.dailyLimit,
      language: patch.language !== undefined ? String(patch.language) : cur.language,
      stylePreset: patch.stylePreset !== undefined ? String(patch.stylePreset) : cur.stylePreset,
      stylePrompt: patch.stylePrompt !== undefined ? String(patch.stylePrompt) : cur.stylePrompt,
    };
    this.db.prepare(`
      UPDATE ai_config
      SET provider = ?, base_url = ?, api_key = ?, model = ?, temperature = ?, max_tokens = ?, daily_limit = ?, language = ?, style_preset = ?, style_prompt = ?, updated_at = ?
      WHERE id = 1
    `).run(
      next.provider, next.baseUrl, next.apiKey, next.model,
      next.temperature, next.maxTokens, next.dailyLimit, next.language, next.stylePreset, next.stylePrompt,
      Math.floor(Date.now() / 1000)
    );
    return this.getConfig();
  }

  // ==================== USAGE & LIMITS ====================
  logUsage({ endpoint, model, mode, promptTokens = 0, completionTokens = 0, totalTokens = 0, latencyMs = 0, ok = true, errorMsg = null }) {
    this.db.prepare(`
      INSERT INTO usage_log (endpoint, model, mode, prompt_tokens, completion_tokens, total_tokens, latency_ms, ok, error_msg, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      endpoint, model || 'local', mode || 'fallback',
      promptTokens, completionTokens, totalTokens || (promptTokens + completionTokens),
      latencyMs, ok ? 1 : 0, errorMsg, Math.floor(Date.now() / 1000)
    );
  }

  getUsageStats() {
    const startOfDay = Math.floor(new Date().setHours(0, 0, 0, 0) / 1000);
    const today = this.db.prepare(`
      SELECT
        COUNT(*) AS requests,
        SUM(CASE WHEN mode = 'ai' THEN 1 ELSE 0 END) AS aiRequests,
        COALESCE(SUM(total_tokens), 0) AS tokens,
        COALESCE(AVG(latency_ms), 0) AS avgLatencyMs
      FROM usage_log WHERE created_at >= ?
    `).get(startOfDay);

    const total = this.db.prepare(`
      SELECT
        COUNT(*) AS requests,
        SUM(CASE WHEN mode = 'ai' THEN 1 ELSE 0 END) AS aiRequests,
        COALESCE(SUM(total_tokens), 0) AS tokens
      FROM usage_log
    `).get();

    const cfg = this.getConfig();
    return {
      dailyLimit: cfg.dailyLimit,
      todayRequests: Number(today.requests || 0),
      todayAiRequests: Number(today.aiRequests || 0),
      todayTokens: Number(today.tokens || 0),
      avgLatencyMs: Math.round(Number(today.avgLatencyMs || 0)),
      totalRequests: Number(total.requests || 0),
      totalAiRequests: Number(total.aiRequests || 0),
      totalTokens: Number(total.tokens || 0),
    };
  }

  // ==================== DIARY & MEMORIES ====================
  addDiaryEntry(entry) {
    const id = entry.id || ('d-' + crypto.randomBytes(5).toString('hex'));
    const now = entry.timestamp || Math.floor(Date.now() / 1000);
    this.db.prepare(`
      INSERT OR REPLACE INTO diary_entries
      (id, sim_ids_json, sim_names_json, source, text, reply_text, reply_author, summary, game_time, lot_name, mood, mode, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      id,
      JSON.stringify(entry.simIds || []),
      JSON.stringify(entry.simNames || []),
      entry.source || 'phone',
      entry.text || '',
      entry.replyText || '',
      entry.replyAuthor || '',
      entry.summary || '',
      entry.gameTime || '',
      entry.lotName || '',
      entry.mood || '',
      entry.mode || 'fallback',
      now
    );
    return { ...entry, id, timestamp: now };
  }

  getDiaryForSim(simId, limit = 12) {
    const rows = this.db.prepare('SELECT * FROM diary_entries ORDER BY created_at DESC LIMIT 80').all();
    const out = [];
    for (const r of rows) {
      const ids = JSON.parse(r.sim_ids_json || '[]');
      if (!simId || ids.includes(String(simId))) {
        out.push({
          id: r.id,
          simIds: ids,
          simNames: JSON.parse(r.sim_names_json || '[]'),
          source: r.source,
          text: r.text,
          replyText: r.reply_text,
          replyAuthor: r.reply_author,
          summary: r.summary,
          gameTime: r.game_time,
          lotName: r.lot_name,
          mood: r.mood,
          mode: r.mode,
          timestamp: r.created_at,
        });
        if (out.length >= limit) break;
      }
    }
    return out;
  }

  saveSimMemory(simId, simName, patch) {
    const cur = this.db.prepare('SELECT * FROM sim_memories WHERE sim_id = ?').get(String(simId));
    const now = Math.floor(Date.now() / 1000);
    const bio = patch.bio !== undefined ? patch.bio : (cur ? cur.bio : '');
    const rel = patch.relationshipSummary !== undefined ? patch.relationshipSummary : (cur ? cur.relationship_summary : '');
    const tp = patch.turningPoints !== undefined ? JSON.stringify(patch.turningPoints) : (cur ? cur.turning_points_json : '[]');
    const th = patch.lastThoughts !== undefined ? JSON.stringify(patch.lastThoughts) : (cur ? cur.last_thoughts_json : '[]');
    const goal = patch.goal !== undefined ? patch.goal : (cur ? cur.goal : '');
    const secret = patch.secret !== undefined ? patch.secret : (cur ? cur.secret : '');
    const rev = patch.secretRevealed !== undefined ? (patch.secretRevealed ? 1 : 0) : (cur ? (cur.secret_revealed || 0) : 0);
    this.db.prepare(`
      INSERT OR REPLACE INTO sim_memories (sim_id, sim_name, bio, relationship_summary, turning_points_json, last_thoughts_json, goal, secret, secret_revealed, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(String(simId), simName || (cur ? cur.sim_name : 'Сим'), bio, rel, tp, th, goal, secret, rev, now);
  }

  getSimMemory(simId) {
    const r = this.db.prepare('SELECT * FROM sim_memories WHERE sim_id = ?').get(String(simId));
    const facts = this.listSimFacts(simId);
    const promises = this.listPromises(simId);
    if (!r) {
      return {
        simId: String(simId),
        simName: '',
        bio: '',
        relationshipSummary: '',
        turningPoints: [],
        lastThoughts: [],
        goal: '',
        secret: '',
        secretRevealed: false,
        facts,
        promises,
        updatedAt: 0,
      };
    }
    return {
      simId: r.sim_id,
      simName: r.sim_name,
      bio: r.bio || '',
      relationshipSummary: r.relationship_summary || '',
      turningPoints: JSON.parse(r.turning_points_json || '[]'),
      lastThoughts: JSON.parse(r.last_thoughts_json || '[]'),
      goal: r.goal || '',
      secret: r.secret || '',
      secretRevealed: !!r.secret_revealed,
      facts,
      promises,
      updatedAt: r.updated_at,
    };
  }

  // ==================== RUMORS & PROMISES ====================
  addRumor({ subjectSimId, subjectName, summary, tone = 'neutral', lotName = '' }) {
    const id = 'rmr-' + crypto.randomBytes(4).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare(`
      INSERT INTO neighborhood_rumors (id, subject_sim_id, subject_name, summary, tone, lot_name, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?)
    `).run(id, String(subjectSimId || ''), subjectName || 'Сосед', summary || '', tone, lotName || '', now);
    return { id, subjectSimId, subjectName, summary, tone, lotName, time: 'Только что', createdAt: now };
  }

  listRumors(limit = 10) {
    const rows = this.db.prepare('SELECT * FROM neighborhood_rumors ORDER BY created_at DESC LIMIT ?').all(limit);
    return rows.map(r => ({
      id: r.id,
      subjectSimId: r.subject_sim_id,
      subjectName: r.subject_name,
      summary: r.summary,
      tone: r.tone,
      lotName: r.lot_name,
      time: this._relativeTime(r.created_at),
      createdAt: r.created_at,
    }));
  }

  _formatPromiseRow(r) {
    return {
      id: r.id,
      simId: r.sim_id,
      simName: r.sim_name,
      actorSimId: r.actor_sim_id || '',
      actorSimName: r.actor_sim_name || '',
      title: r.title,
      status: r.status,
      gameTime: r.game_time || '',
      kind: r.kind || 'manual',
      verifyMode: r.verify_mode || 'manual',
      linkedVisitId: r.linked_visit_id || '',
      statusDetail: r.status_detail || '',
      time: this._relativeTime(r.created_at),
      createdAt: r.created_at,
    };
  }

  addPromise(simId, simName, title, opts = {}) {
    const clean = String(title || '').trim();
    if (!clean) return null;
    const sid = String(simId || '');
    const linkedVisitId = String(opts.linkedVisitId || '').trim();
    // Deduplicate active promise by linkedVisitId or identical (simId, title)
    if (linkedVisitId) {
      const ex = this.db.prepare("SELECT * FROM promises WHERE linked_visit_id = ? AND status IN ('pending','scheduled') LIMIT 1").get(linkedVisitId);
      if (ex) return this._formatPromiseRow(ex);
    }
    const existing = this.db.prepare("SELECT * FROM promises WHERE sim_id = ? AND LOWER(title) = LOWER(?) AND status IN ('pending','scheduled') LIMIT 1").get(sid, clean);
    if (existing) return this._formatPromiseRow(existing);

    const low = clean.toLowerCase();
    const inferredKind = opts.kind || (
      linkedVisitId || /зайд|прид|в\s+гост|визит|на\s+чай|домой/.test(low)
        ? 'visit'
        : (/торт|испеч|приготов|готов|ужин|обед|пирог/.test(low) ? 'cooking' : 'manual')
    );
    const inferredVerify = opts.verifyMode || (
      linkedVisitId ? 'auto_visit' : (inferredKind === 'cooking' ? 'auto_activity' : 'manual')
    );
    const id = 'prm-' + crypto.randomBytes(4).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    const initialStatus = opts.status || 'pending';
    const statusDetail = opts.statusDetail || (
      inferredVerify === 'auto_visit'
        ? 'Ожидает прибытия на участок (подтвердится игрой)'
        : (inferredVerify === 'auto_activity' ? 'Ожидает выполнения (или отметьте вручную)' : 'Отмечается вручную')
    );
    this.db.prepare(`
      INSERT INTO promises (id, sim_id, sim_name, title, status, created_at, actor_sim_id, actor_sim_name, game_time, kind, verify_mode, linked_visit_id, status_detail)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      id, sid, simName || 'Сим', clean, initialStatus, now,
      String(opts.actorSimId || ''), String(opts.actorSimName || ''), String(opts.gameTime || ''),
      inferredKind, inferredVerify, linkedVisitId, statusDetail
    );
    const row = this.db.prepare('SELECT * FROM promises WHERE id = ?').get(id);
    return row ? this._formatPromiseRow(row) : null;
  }

  listPromises(simId = null) {
    const rows = simId
      ? this.db.prepare('SELECT * FROM promises WHERE sim_id = ? ORDER BY created_at DESC LIMIT 25').all(String(simId))
      : this.db.prepare('SELECT * FROM promises ORDER BY created_at DESC LIMIT 40').all();
    return rows.map(r => this._formatPromiseRow(r));
  }

  updatePromiseStatus(promiseId, status, statusDetail = '') {
    const allowed = ['pending', 'scheduled', 'kept', 'kept_auto', 'broken', 'cancelled'];
    const st = allowed.includes(status) ? status : 'kept';
    const detail = statusDetail || (
      st === 'kept_auto' ? 'Выполнено игрой' :
      (st === 'kept' ? 'Отмечено выполненным вручную' :
      (st === 'cancelled' ? 'Отменено вручную' :
      (st === 'broken' ? 'Не выполнено' : '')))
    );
    this.db.prepare('UPDATE promises SET status = ?, status_detail = ? WHERE id = ?').run(st, detail, String(promiseId));
    const r = this.db.prepare('SELECT * FROM promises WHERE id = ?').get(String(promiseId));
    return r ? this._formatPromiseRow(r) : null;
  }

  updatePromiseByVisitId(visitId, status, statusDetail = '') {
    const vid = String(visitId || '').trim();
    if (!vid) return null;
    const r = this.db.prepare('SELECT * FROM promises WHERE linked_visit_id = ? ORDER BY created_at DESC LIMIT 1').get(vid);
    if (!r) return null;
    return this.updatePromiseStatus(r.id, status, statusDetail);
  }

  listSimFacts(simId) {
    const rows = this.db.prepare('SELECT * FROM sim_facts WHERE sim_id = ? ORDER BY importance DESC, created_at DESC LIMIT 20').all(String(simId));
    return rows.map(r => ({
      id: r.id,
      simId: r.sim_id,
      text: r.fact_text,
      category: r.category,
      importance: r.importance,
      createdAt: r.created_at,
    }));
  }

  addSimFact(simId, factText, category = 'memory', importance = 1) {
    const clean = String(factText || '').trim();
    if (!clean) return null;
    // Deduplicate case-insensitively
    const existing = this.listSimFacts(simId);
    if (existing.some(f => f.text.toLowerCase() === clean.toLowerCase())) return null;
    const id = 'fct-' + crypto.randomBytes(4).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare('INSERT INTO sim_facts (id, sim_id, fact_text, category, importance, created_at) VALUES (?, ?, ?, ?, ?, ?)')
      .run(id, String(simId), clean, category, importance, now);
    return { id, simId: String(simId), text: clean, category, importance, createdAt: now };
  }

  deleteSimFact(factId) {
    this.db.prepare('DELETE FROM sim_facts WHERE id = ?').run(String(factId));
    return { ok: true };
  }

  saveWorldNote(scope, text) {
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare('INSERT OR REPLACE INTO world_notes (scope, text, updated_at) VALUES (?, ?, ?)')
      .run(String(scope || 'world'), String(text || ''), now);
    return this.getWorldNotes();
  }

  getWorldNotes() {
    const rows = this.db.prepare('SELECT scope, text FROM world_notes').all();
    const out = {};
    for (const r of rows) out[r.scope] = r.text;
    return out;
  }

  /**
   * Relevance-scored memory recall (Russian/English stem overlap + recency).
   * Retrieves both durable facts and relevant past diary entries even from 50+ turns ago.
   */
  recallMemoryForQuery(simId, queryText, maxDiary = 6, maxFacts = 8) {
    const tokens = String(queryText || '')
      .toLowerCase()
      .replace(/[^a-zа-яё0-9\s]/gi, ' ')
      .split(/\s+/)
      .filter(w => w.length >= 4)
      .map(w => w.slice(0, 6));

    const scoreText = (txt) => {
      if (!tokens.length) return 0;
      const low = String(txt || '').toLowerCase();
      let hits = 0;
      for (const t of tokens) {
        if (low.includes(t)) hits += 1;
      }
      return hits;
    };

    const allFacts = this.listSimFacts(simId);
    const rankedFacts = allFacts
      .map((f, idx) => ({ f, score: scoreText(f.text) * 4 + f.importance + Math.max(0, 2 - idx * 0.1) }))
      .sort((a, b) => b.score - a.score)
      .slice(0, maxFacts)
      .map(x => x.f);

    const allDiary = this.getDiaryForSim(simId, 50);
    const rankedDiary = allDiary
      .map((d, idx) => ({
        d,
        score: scoreText((d.text || '') + ' ' + (d.replyText || '') + ' ' + (d.lotName || '')) * 5 + Math.max(0, 3 - idx * 0.15),
      }))
      .sort((a, b) => b.score - a.score)
      .slice(0, maxDiary)
      .sort((a, b) => a.d.timestamp - b.d.timestamp)
      .map(x => x.d);

    return {
      facts: rankedFacts,
      diary: rankedDiary,
      totalDiaryCount: allDiary.length,
    };
  }

  // ==================== CITY FEED ====================
  listFeedPosts() {
    const posts = this.db.prepare('SELECT * FROM feed_posts ORDER BY created_at DESC LIMIT 60').all();
    const comments = this.db.prepare('SELECT * FROM feed_comments ORDER BY created_at ASC').all();
    const byPost = {};
    for (const c of comments) {
      (byPost[c.post_id] = byPost[c.post_id] || []).push({ id: c.id, author: c.author, text: c.text, createdAt: c.created_at });
    }
    return posts.map(p => ({
      id: p.id,
      tab: p.tab,
      author: p.author,
      authorId: p.author_id || '',
      handle: p.handle,
      lot: p.lot,
      text: p.text,
      likes: p.likes,
      liked: !!p.liked,
      hasImage: !!p.has_image || !!p.image_url,
      imageUrl: p.image_url || null,
      palette: p.palette_json ? JSON.parse(p.palette_json) : null,
      comments: byPost[p.id] || [],
      time: this._relativeTime(p.created_at),
      createdAt: p.created_at,
      isDemo: false,
    }));
  }

  createFeedPost({ author, authorId, handle, lot, text, tab = 'for_you', imageUrl = null }) {
    const id = 'post-' + crypto.randomBytes(5).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    const cleanHandle = handle || ('@' + String(author || 'sim').toLowerCase().replace(/[^a-zа-я0-9]+/gi, '.').slice(0, 18));
    this.db.prepare(`
      INSERT INTO feed_posts (id, tab, author, author_id, handle, lot, text, likes, liked, has_image, image_url, palette_json, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, NULL, ?)
    `).run(id, tab, author || 'Сим', authorId ? String(authorId) : null, cleanHandle, lot || 'В игре', text || '', imageUrl ? 1 : 0, imageUrl || null, now);
    return this.listFeedPosts().find(p => p.id === id);
  }

  addFeedNotification(actor, kind, text, postId = null) {
    const id = 'ntf-' + crypto.randomBytes(4).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare('INSERT INTO feed_notifications (id, actor, kind, text, post_id, created_at) VALUES (?, ?, ?, ?, ?, ?)')
      .run(id, actor || 'Сим', kind || 'comment', text || '', postId, now);
    return { id, actor, kind, text, postId, time: 'Только что', createdAt: now };
  }

  listFeedNotifications() {
    const rows = this.db.prepare('SELECT * FROM feed_notifications ORDER BY created_at DESC LIMIT 30').all();
    return rows.map(r => ({
      id: r.id,
      actor: r.actor,
      kind: r.kind,
      text: r.text,
      postId: r.post_id,
      time: this._relativeTime(r.created_at),
      createdAt: r.created_at,
    }));
  }

  getFeedTrends() {
    const rows = this.db.prepare('SELECT text, lot FROM feed_posts ORDER BY created_at DESC LIMIT 60').all();
    const counts = {};
    for (const r of rows) {
      const tags = (String(r.text || '').match(/#[A-Za-zА-Яа-яЁё0-9_]+/g) || []);
      for (const t of tags) {
        counts[t] = (counts[t] || 0) + 1;
      }
      if (r.lot) {
        const lotTag = '#' + String(r.lot).split('·')[0].trim().replace(/\s+/g, '');
        if (lotTag.length > 2) counts[lotTag] = (counts[lotTag] || 0) + 1;
      }
    }
    const list = Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8)
      .map(([tag, count]) => ({ tag, count }));
    if (!list.length) {
      return [
        { tag: '#ВиллоуКрик', count: 14 },
        { tag: '#SimPulse', count: 9 },
        { tag: '#ВечернийГород', count: 6 },
      ];
    }
    return list;
  }

  toggleFeedLike(postId) {
    const p = this.db.prepare('SELECT likes, liked FROM feed_posts WHERE id = ?').get(postId);
    if (!p) return null;
    const nextLiked = p.liked ? 0 : 1;
    const nextLikes = Math.max(0, p.likes + (nextLiked ? 1 : -1));
    this.db.prepare('UPDATE feed_posts SET likes = ?, liked = ? WHERE id = ?').run(nextLikes, nextLiked, postId);
    return { id: postId, likes: nextLikes, liked: !!nextLiked };
  }

  addFeedComment(postId, author, text) {
    const id = 'cmt-' + crypto.randomBytes(4).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare('INSERT INTO feed_comments (id, post_id, author, text, created_at) VALUES (?, ?, ?, ?, ?)')
      .run(id, postId, author || 'Сим', text || '', now);
    return { id, postId, author: author || 'Сим', text: text || '', createdAt: now };
  }

  // ==================== CO-OP ROOMS ====================
  listRooms() {
    const rooms = this.db.prepare('SELECT * FROM rooms ORDER BY created_at DESC LIMIT 40').all();
    const msgs = this.db.prepare('SELECT * FROM room_messages ORDER BY created_at ASC').all();
    const byRoom = {};
    for (const m of msgs) {
      (byRoom[m.room_id] = byRoom[m.room_id] || []).push({ id: m.id, author: m.author, text: m.text, createdAt: m.created_at });
    }
    return rooms.map(r => ({
      id: r.id,
      name: r.name,
      host: r.host,
      topic: r.topic,
      status: r.status,
      members: JSON.parse(r.members_json || '[]'),
      messages: (byRoom[r.id] || []).slice(-30),
      createdAt: r.created_at,
    }));
  }

  createRoom({ name, topic, host }) {
    const id = 'room-' + crypto.randomBytes(5).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    const h = host || 'Активный сим';
    this.db.prepare(`
      INSERT INTO rooms (id, name, host, topic, status, members_json, created_at)
      VALUES (?, ?, ?, ?, 'Онлайн · Сервер', ?, ?)
    `).run(id, name || 'Новая комната', h, topic || 'Свободное общение', JSON.stringify([h]), now);
    return this.listRooms().find(r => r.id === id);
  }

  joinRoom(roomId, memberName) {
    const r = this.db.prepare('SELECT * FROM rooms WHERE id = ?').get(roomId);
    if (!r) return null;
    const members = JSON.parse(r.members_json || '[]');
    if (memberName && !members.includes(memberName)) {
      members.push(memberName);
      this.db.prepare('UPDATE rooms SET members_json = ? WHERE id = ?').run(JSON.stringify(members), roomId);
    }
    return this.listRooms().find(x => x.id === roomId);
  }

  addRoomMessage(roomId, author, text) {
    const id = 'rmsg-' + crypto.randomBytes(4).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare('INSERT INTO room_messages (id, room_id, author, text, created_at) VALUES (?, ?, ?, ?, ?)')
      .run(id, roomId, author || 'Сим', text || '', now);
    return { id, roomId, author: author || 'Сим', text: text || '', createdAt: now };
  }

  // ==================== STORY MOMENTS ====================
  saveStoryMoment(m) {
    const id = m.id || ('story-' + crypto.randomBytes(4).toString('hex'));
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare(`
      INSERT OR REPLACE INTO story_moments (id, sim_id, sim_name, title, prompt, choices_json, chosen, outcome, mode, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(id, String(m.simId || ''), m.simName || 'Сим', m.title || 'Сюжетный момент',
      m.prompt || '', JSON.stringify(m.choices || []), m.chosen || null, m.outcome || null, m.mode || 'fallback', now);
    return { ...m, id, createdAt: now };
  }

  _relativeTime(ts) {
    const diff = Math.max(0, Math.floor(Date.now() / 1000) - ts);
    if (diff < 60) return 'Только что';
    if (diff < 3600) return `${Math.floor(diff / 60)} мин назад`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} ч назад`;
    return `${Math.floor(diff / 86400)} дн назад`;
  }
}

module.exports = { SimPulseDB, DEFAULT_AI_CONFIG };
