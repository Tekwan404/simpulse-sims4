// SimPulse Backend SQLite Database (Node 24 built-in node:sqlite, zero external dependencies)
'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { DatabaseSync } = require('node:sqlite');
const {execFileSync} = require('node:child_process');
const {factKey}=require('./ai_contract');
function termsOf(s){return [...new Set(String(s||'').toLocaleLowerCase('ru').replace(/ё/g,'е').split(/[^a-zа-я0-9]+/u).filter(w=>w.length>=4).map(w=>w.slice(0,6)))].slice(0,128);}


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
  constructor(dbPath, configStore = null) {
    this.configStore = configStore;
    this.dbPath=dbPath;
    this.keyCache=null;
    this.localWrappingKey=null;
    const dir = path.dirname(dbPath);
    fs.mkdirSync(dir, { recursive: true });
    this.db = new DatabaseSync(dbPath);
    this.db.exec('PRAGMA journal_mode = WAL;');
    this.db.exec('PRAGMA foreign_keys = ON;');
    this.db.exec('PRAGMA secure_delete = ON;');
    this._migrate();
    this._initializeConfig();
    if (!configStore) {
      const row=this.db.prepare('SELECT api_key AS value FROM ai_config WHERE id=1').get();
      if(row?.value && !/^(?:dpapi|aesgcm):v1:/.test(row.value)) {
        const protectedValue=this.protectKey(row.value);
        this.db.prepare('UPDATE ai_config SET api_key=? WHERE id=1').run(protectedValue);
      }
    }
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
    // Existing user data is upgraded in-place; a real failure must abort startup.
    this.db.exec('BEGIN IMMEDIATE');
    try {
      for (const [table, column, definition] of [
        ["feed_posts", "author_id", "TEXT"],
        ["feed_posts", "image_url", "TEXT"],
        ["ai_config", "style_preset", "TEXT DEFAULT 'realism'"],
        ["sim_memories", "goal", "TEXT"],
        ["sim_memories", "secret", "TEXT"],
        ["sim_memories", "secret_revealed", "INTEGER DEFAULT 0"],
        ["promises", "actor_sim_id", "TEXT"],
        ["promises", "actor_sim_name", "TEXT"],
        ["promises", "game_time", "TEXT"],
        ["promises", "kind", "TEXT DEFAULT 'manual'"],
        ["promises", "verify_mode", "TEXT DEFAULT 'manual'"],
        ["promises", "linked_visit_id", "TEXT"],
        ["promises", "status_detail", "TEXT"],
        ["diary_entries", "active_sim_id", "TEXT NOT NULL DEFAULT ''"],
        ["diary_entries", "active_sim_name", "TEXT NOT NULL DEFAULT ''"],
        ["diary_entries", "responder_id", "TEXT NOT NULL DEFAULT ''"],
        ["sim_facts", "actor_sim_id", "TEXT NOT NULL DEFAULT ''"]]) {
        if (!this.db.prepare(`PRAGMA table_info(${table})`).all().some(r => r.name === column)) {
          this.db.exec(`ALTER TABLE ${table} ADD COLUMN ${column} ${definition}`);
        }
      }
      this.db.exec(`
        CREATE TABLE IF NOT EXISTS diary_members (entry_id TEXT REFERENCES diary_entries(id) ON DELETE CASCADE, sim_id TEXT NOT NULL, PRIMARY KEY (entry_id,sim_id));
        CREATE INDEX IF NOT EXISTS idx_dm_sim ON diary_members(sim_id,entry_id);
        CREATE INDEX IF NOT EXISTS idx_diary_pair ON diary_entries(responder_id,active_sim_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_diary_time ON diary_entries(created_at);
        CREATE INDEX IF NOT EXISTS idx_facts_actor ON sim_facts(sim_id,actor_sim_id,importance);
        CREATE INDEX IF NOT EXISTS idx_promises_actor ON promises(sim_id,actor_sim_id);
        CREATE INDEX IF NOT EXISTS idx_usage_day ON usage_log(created_at,mode);
        CREATE INDEX IF NOT EXISTS idx_feed_comment_post ON feed_comments(post_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_feed_posts_time ON feed_posts(created_at);
        CREATE INDEX IF NOT EXISTS idx_feed_notifications_time ON feed_notifications(created_at);
        CREATE INDEX IF NOT EXISTS idx_feed_notifications_post_time ON feed_notifications(post_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_rumors_time ON neighborhood_rumors(created_at);
        CREATE INDEX IF NOT EXISTS idx_promises_time ON promises(created_at);
        CREATE INDEX IF NOT EXISTS idx_promises_sim_time ON promises(sim_id,actor_sim_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_simfacts_sim_time ON sim_facts(sim_id,actor_sim_id,importance,created_at);
        CREATE INDEX IF NOT EXISTS idx_simfacts_time ON sim_facts(created_at);
        CREATE TABLE IF NOT EXISTS feed_jobs(id TEXT PRIMARY KEY,post_id TEXT NOT NULL REFERENCES feed_posts(id) ON DELETE CASCADE,
          trigger_id TEXT NOT NULL UNIQUE, comment_id TEXT,actor_json TEXT NOT NULL, state TEXT NOT NULL,
          error_code TEXT, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_feed_jobs_ready ON feed_jobs(state,created_at);
        CREATE INDEX IF NOT EXISTS idx_feed_jobs_post ON feed_jobs(post_id,created_at);

        CREATE TABLE IF NOT EXISTS pair_memories(sim_id TEXT NOT NULL, actor_id TEXT NOT NULL, relationship_summary TEXT NOT NULL DEFAULT '', turning_points TEXT NOT NULL DEFAULT '[]', cursor INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(sim_id,actor_id));
        CREATE TABLE IF NOT EXISTS schema_metadata (name TEXT PRIMARY KEY, version INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS api_turns(id TEXT PRIMARY KEY, signature TEXT NOT NULL, result_json TEXT, created_at INTEGER NOT NULL);
      `);
      if(!this.db.prepare('PRAGMA table_info(sim_facts)').all().some(r=>r.name==='source_event_id')){
        this.db.exec('ALTER TABLE sim_facts ADD COLUMN source_event_id TEXT REFERENCES diary_entries(id) ON DELETE SET NULL');
      }
      if(!this.db.prepare('PRAGMA table_info(sim_facts)').all().some(r=>r.name==='normalized_key')){
        this.db.exec("ALTER TABLE sim_facts ADD COLUMN normalized_key TEXT NOT NULL DEFAULT ''");
      }
      this.db.exec(`CREATE INDEX IF NOT EXISTS idx_facts_norm ON sim_facts(sim_id,actor_sim_id,normalized_key);
        CREATE TABLE IF NOT EXISTS diary_terms(entry_id TEXT NOT NULL REFERENCES diary_entries(id) ON DELETE CASCADE,term TEXT NOT NULL,PRIMARY KEY(entry_id,term));
        CREATE INDEX IF NOT EXISTS idx_diary_term ON diary_terms(term,entry_id);
        CREATE TABLE IF NOT EXISTS fact_terms(fact_id TEXT NOT NULL REFERENCES sim_facts(id) ON DELETE CASCADE,term TEXT NOT NULL,PRIMARY KEY(fact_id,term));
        CREATE INDEX IF NOT EXISTS idx_fact_term ON fact_terms(term,fact_id);`);
      if(!this.db.prepare("SELECT 1 FROM schema_metadata WHERE name='memory_terms_v1'").get()){
        const put=this.db.prepare('INSERT OR IGNORE INTO diary_terms(entry_id,term) VALUES(?,?)');
        for(const row of this.db.prepare('SELECT id,text,reply_text,lot_name FROM diary_entries').iterate()){
          for(const term of termsOf([row.text,row.reply_text,row.lot_name].join(' ')))put.run(row.id,term);
        }
        const u=this.db.prepare('UPDATE sim_facts SET normalized_key=? WHERE id=?'),k=this.db.prepare('INSERT OR IGNORE INTO fact_terms(fact_id,term) VALUES(?,?)');
        for(const row of this.db.prepare('SELECT id,fact_text FROM sim_facts').iterate()){
          u.run(factKey(row.fact_text),row.id);
          for(const term of termsOf(row.fact_text))k.run(row.id,term);
        }
        this.db.exec("INSERT INTO schema_metadata VALUES ('memory_terms_v1',1)");
      }
      // Explicit legacy demo identity: never delete old posts or attached user comments.
      if(!this.db.prepare('PRAGMA table_info(feed_posts)').all().some(r=>r.name==='is_demo')) {
        this.db.exec("ALTER TABLE feed_posts ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0");
      }
      this.db.exec("UPDATE feed_posts SET is_demo=1 WHERE is_demo=0 AND id IN ('post-seed-1','post-seed-2','post-seed-3')");
      this.db.exec("CREATE INDEX IF NOT EXISTS idx_feed_live_time ON feed_posts(is_demo,created_at)");
      this.db.exec("INSERT OR IGNORE INTO schema_metadata VALUES ('world_version',0),('feed_version',0)");
      // Version and content mutations commit together, including async reactions.
      for(const table of ['feed_posts','feed_comments','feed_jobs','feed_notifications','promises','neighborhood_rumors']){
        const feed=table.startsWith('feed_');
        for(const op of ['INSERT','UPDATE','DELETE']){
          this.db.exec(`CREATE TRIGGER IF NOT EXISTS version_${table}_${op} AFTER ${op} ON ${table} BEGIN
            UPDATE schema_metadata SET version=version+1 WHERE name IN ('world_version'${feed?",'feed_version'":''});
          END`);
        }
      }
      if(!this.db.prepare('PRAGMA table_info(api_turns)').all().some(r=>r.name==='route')) {
        this.db.exec("ALTER TABLE api_turns ADD COLUMN route TEXT NOT NULL DEFAULT ''");
      }
      if(!this.db.prepare('PRAGMA table_info(pair_memories)').all().some(r=>r.name==='last_thoughts')) {
        this.db.exec("ALTER TABLE pair_memories ADD COLUMN last_thoughts TEXT NOT NULL DEFAULT '[]'");
      }
      if (!this.db.prepare("SELECT 1 FROM schema_metadata WHERE name='diary_members_v1'").get()) {
        this.db.exec(`INSERT OR IGNORE INTO diary_members(entry_id,sim_id)
          SELECT d.id,CAST(j.value AS TEXT) FROM diary_entries d,json_each(CASE WHEN json_valid(d.sim_ids_json) THEN d.sim_ids_json ELSE '[]' END) j;
          INSERT INTO schema_metadata VALUES ('diary_members_v1',1)`);
      }
      this.db.exec('COMMIT');
    } catch (e) { this.db.exec('ROLLBACK'); throw e; }

  }

  _initializeConfig() {
    const now = Math.floor(Date.now() / 1000);
    const cfg = this.db.prepare('SELECT id FROM ai_config WHERE id = 1').get();
    if (!cfg && !this.configStore) {
      this.db.prepare(`
        INSERT INTO ai_config (id, provider, base_url, api_key, model, temperature, max_tokens, daily_limit, language, style_prompt, updated_at)
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      `).run(
        process.env.SIMPULSE_AI_PROVIDER || DEFAULT_AI_CONFIG.provider,
        process.env.SIMPULSE_AI_BASE_URL || DEFAULT_AI_CONFIG.baseUrl,
        this.protectKey(process.env.SIMPULSE_AI_API_KEY || DEFAULT_AI_CONFIG.apiKey),
        process.env.SIMPULSE_AI_MODEL || DEFAULT_AI_CONFIG.model,
        DEFAULT_AI_CONFIG.temperature,
        DEFAULT_AI_CONFIG.maxTokens,
        DEFAULT_AI_CONFIG.dailyLimit,
        DEFAULT_AI_CONFIG.language,
        DEFAULT_AI_CONFIG.stylePrompt,
        now
      );
    }

    // Never manufacture live neighbors or online rooms on a fresh install.

  }

  // ==================== AI CONFIG ====================
  // Windows user-bound DPAPI; test/non-Windows fallback uses an owner-only key separate from SQLite.
  _localKey() {
    if(this.localWrappingKey) return this.localWrappingKey;
    if(this.dbPath===':memory:') return this.localWrappingKey=crypto.randomBytes(32);
    const file=path.join(path.dirname(this.dbPath),'provider.wrapkey');
    if(!fs.existsSync(file)){
      const tmp=file+'.'+crypto.randomUUID();
      try {
        fs.writeFileSync(tmp,crypto.randomBytes(32),{flag:'wx',mode:0o600});
        try{fs.linkSync(tmp,file);}catch(e){if(e.code!=='EEXIST')throw e;}
      }finally{if(fs.existsSync(tmp))fs.unlinkSync(tmp);}
    }
    const stat=fs.statSync(file);
    if(!stat.isFile() || (stat.mode&0o077)!==0) throw new Error('Provider credential file permissions must be private');
    const key=fs.readFileSync(file);
    if(key.length!==32)throw new Error('Provider credential key is unavailable');
    return this.localWrappingKey=key;
  }

  _dpapi(input,decrypt) {
    // All user data is passed on stdin as base64; it is never part of a command line or log.
    const action=decrypt?'Unprotect':'Protect';
    const command="$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Security; "+
      "$x=[Convert]::FromBase64String([Console]::In.ReadToEnd()); "+
      "$y=[Security.Cryptography.ProtectedData]::"+action+"($x,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser); "+
      "[Console]::Write([Convert]::ToBase64String($y))";
    try {
      return Buffer.from(execFileSync('powershell.exe',['-NoLogo','-NoProfile','-NonInteractive','-Command',command],
        {input:input.toString('base64'),encoding:'utf8',timeout:8000,windowsHide:true,stdio:['pipe','pipe','pipe']}).trim(),'base64');
    }catch{throw new Error('Windows could not access the current user credential store');}
  }

  protectKey(value) {
    if(!value) return '';
    if(this.keyCache?.plain===value)return this.keyCache.cipher;
    let cipher;
    if(process.platform==='win32'){
      cipher='dpapi:v1:'+this._dpapi(Buffer.from(value),false).toString('base64');
    }else{
      const iv=crypto.randomBytes(12), enc=crypto.createCipheriv('aes-256-gcm',this._localKey(),iv);
      const data=Buffer.concat([enc.update(value,'utf8'),enc.final()]);
      cipher='aesgcm:v1:'+Buffer.concat([iv,enc.getAuthTag(),data]).toString('base64');
    }
    this.keyCache={cipher,plain:value};return cipher;
  }

  revealKey(cipher){
    if(!cipher) return '';
    if(this.keyCache?.cipher===cipher)return this.keyCache.plain;
    let plain;
    try {
      if(cipher.startsWith('dpapi:v1:')) plain=this._dpapi(Buffer.from(cipher.slice(9),'base64'),true).toString('utf8');
      else if(cipher.startsWith('aesgcm:v1:')){
        const b=Buffer.from(cipher.slice(10),'base64'),dec=crypto.createDecipheriv('aes-256-gcm',this._localKey(),b.subarray(0,12));
        dec.setAuthTag(b.subarray(12,28));plain=Buffer.concat([dec.update(b.subarray(28)),dec.final()]).toString('utf8');
      }else throw new Error('Unknown credential format');
    }catch{throw new Error('Provider key cannot be decrypted by this OS user; restore the credential store');}
    this.keyCache={cipher,plain};return plain;
  }
  getConfig() {
    if (this.configStore) return this.configStore.getConfig();
    const r = this.db.prepare('SELECT * FROM ai_config WHERE id = 1').get();
    const plain=this.revealKey(r.api_key);
    return {
      provider: r.provider,
      baseUrl: r.base_url,
      apiKey: plain,
      hasApiKey: !!plain,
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
    if (this.configStore) return this.configStore.updateConfig(patch);
    const cur = this.getConfig();
    let nextBase;
    try {
      nextBase = new URL(String(patch.baseUrl === undefined ? cur.baseUrl : patch.baseUrl).trim());
      const local = ['127.0.0.1','localhost','[::1]'].includes(nextBase.hostname);
      if (nextBase.username || nextBase.password || nextBase.search || nextBase.hash ||
          !(nextBase.protocol === 'https:' || (nextBase.protocol === 'http:' && local))) throw new Error();
    } catch { throw Object.assign(new Error('Invalid provider URL (HTTPS or local HTTP required)'), {statusCode:400}); }
    const sameOrigin = (() => { try {return new URL(cur.baseUrl).origin === nextBase.origin;} catch {return false;} })();
    const sameProvider = patch.provider === undefined || String(patch.provider) === cur.provider;
    const next = {
      provider: patch.provider !== undefined ? String(patch.provider) : cur.provider,
      baseUrl: patch.baseUrl !== undefined ? String(patch.baseUrl).trim().replace(/\/+$/, '') : cur.baseUrl,
      apiKey: (patch.apiKey !== undefined && patch.apiKey !== '__KEEP__') ? String(patch.apiKey).trim() : (sameOrigin && sameProvider ? cur.apiKey : ''),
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
      next.provider, next.baseUrl, this.protectKey(next.apiKey), next.model,
      next.temperature, next.maxTokens, next.dailyLimit, next.language, next.stylePreset, next.stylePrompt,
      Math.floor(Date.now() / 1000)
    );
    return this.getConfig();
  }

  // ==================== USAGE & LIMITS ====================
  logUsage({ endpoint, model, mode, promptTokens = 0, completionTokens = 0, totalTokens = 0, latencyMs = 0, ok = true, errorMsg = null }) {
    if (this.configStore) return this.configStore.logUsage({endpoint,model,mode,promptTokens,completionTokens,totalTokens,latencyMs,ok,errorMsg});
    this.db.prepare(`
      INSERT INTO usage_log (endpoint, model, mode, prompt_tokens, completion_tokens, total_tokens, latency_ms, ok, error_msg, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      endpoint, model || 'local', mode || 'fallback',
      promptTokens, completionTokens, totalTokens || (promptTokens + completionTokens),
      latencyMs, ok ? 1 : 0, errorMsg, Math.floor(Date.now() / 1000)
    );
  }

  reserveProviderAttempt({ endpoint, model }) {
    if (this.configStore) return this.configStore.reserveProviderAttempt({endpoint,model});
    const day = Math.floor(new Date().setHours(0,0,0,0)/1000);
    // Single SQLite write statement: reservations and completed attempts consume one slot.
    const r = this.db.prepare(`INSERT INTO usage_log(endpoint,model,mode,ok,created_at)
      SELECT ?,?,'ai',0,? WHERE (SELECT COUNT(*) FROM usage_log WHERE mode='ai' AND created_at>=?) <
      (SELECT daily_limit FROM ai_config WHERE id=1)`).run(endpoint,model,Math.floor(Date.now()/1000),day);
    return r.changes ? Number(r.lastInsertRowid) : null;
  }

  finishProviderAttempt(id, { model, ok, promptTokens=0, completionTokens=0, totalTokens=0, latencyMs=0, errorMsg=null }) {
    if (this.configStore) return this.configStore.finishProviderAttempt(id,{model,ok,promptTokens,completionTokens,totalTokens,latencyMs,errorMsg});
    this.db.prepare(`UPDATE usage_log SET model=COALESCE(?,model),ok=?,prompt_tokens=?,completion_tokens=?,total_tokens=?,latency_ms=?,error_msg=? WHERE id=? AND mode='ai'`)
      .run(model ?? null,ok?1:0,promptTokens,completionTokens,totalTokens || promptTokens+completionTokens,latencyMs,errorMsg,id);
  }

  getUsageStats() {
    if (this.configStore) return this.configStore.getUsageStats();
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
      todayRequests: Number(today.aiRequests || 0),
      todayEvents: Number(today.requests || 0),
      todayFallbacks: Number(today.requests || 0)-Number(today.aiRequests || 0),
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
    const own=!this.db.isTransaction;
    if(own)this.db.exec('BEGIN IMMEDIATE');
    try {
    this.db.prepare(`
      INSERT OR REPLACE INTO diary_entries
      (id, sim_ids_json, sim_names_json, source, text, reply_text, reply_author, summary, game_time, lot_name, mood, mode, created_at, active_sim_id, active_sim_name, responder_id)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
      now, String(entry.activeSimId || ''), String(entry.activeSimName || ''), String(entry.responderId || '')
    );
    const put = this.db.prepare('INSERT OR IGNORE INTO diary_members (entry_id,sim_id) VALUES (?,?)');
    for (const sid of new Set([...(entry.simIds || []),entry.responderId].filter(Boolean).map(String))) put.run(id,sid);
    const index=this.db.prepare('INSERT OR IGNORE INTO diary_terms(entry_id,term) VALUES(?,?)');
    for(const term of termsOf([entry.text,entry.replyText,entry.lotName].join(' ')))index.run(id,term);
    if(own)this.db.exec('COMMIT');
    } catch(e) { if(own)this.db.exec('ROLLBACK'); throw e; }
    return { ...entry, id, timestamp: now };
  }


  addDiaryEntries(entries) {
    this.db.exec('BEGIN IMMEDIATE');
    try{const rows=entries.map(e=>this.addDiaryEntry(e));this.db.exec('COMMIT');return rows;}
    catch(e){this.db.exec('ROLLBACK');throw e;}
  }
  getDiaryForSim(simId, limit = 12, actorSimId = null) {
    const n = Math.min(500,Math.max(1,Number(limit)||12));
    let rows;
    if (simId && actorSimId) rows = this.db.prepare(`SELECT d.* FROM diary_entries d
      WHERE d.responder_id=? AND d.active_sim_id=? ORDER BY d.created_at DESC,d.rowid DESC LIMIT ?`).all(String(simId),String(actorSimId),n);
    else if (simId) rows = this.db.prepare(`SELECT d.* FROM diary_members m JOIN diary_entries d ON d.id=m.entry_id
      WHERE m.sim_id=? ORDER BY d.created_at DESC,d.rowid DESC LIMIT ?`).all(String(simId),n);
    else rows = this.db.prepare('SELECT * FROM diary_entries ORDER BY created_at DESC,rowid DESC LIMIT ?').all(n);
    return rows.map(r=>this._diaryRow(r));
  }
  _diaryRow(r){
    return {id:r.id,activeSimId:r.active_sim_id,activeSimName:r.active_sim_name,responderId:r.responder_id,
      simIds:JSON.parse(r.sim_ids_json||'[]'),simNames:JSON.parse(r.sim_names_json||'[]'),
      source:r.source,text:r.text,replyText:r.reply_text,replyAuthor:r.reply_author,summary:r.summary,
      gameTime:r.game_time,lotName:r.lot_name,mood:r.mood,mode:r.mode,timestamp:r.created_at};
  }

  beginTurn(id,signature,route='',retry=false) {
    const added=this.db.prepare("INSERT OR IGNORE INTO api_turns(id,signature,route,created_at) VALUES(?,?,?,unixepoch())").run(id,signature,route);
    if (added.changes) return {state:'new'};
    const row=this.db.prepare('SELECT signature,result_json FROM api_turns WHERE id=?').get(id);
    if(row.signature!==signature)return {state:'conflict'};
    if(!row.result_json)return {state:'pending'};
    const result=JSON.parse(row.result_json);
    if(retry && result.obj?.ok===false && result.obj.retryable===true) {
      const claimed=this.db.prepare('UPDATE api_turns SET result_json=NULL WHERE id=? AND signature=? AND result_json=?').run(id,signature,row.result_json);
      return {state:claimed.changes?'new':'pending'};
    }
    return {state:'done',result};
  }
  finishTurn(id,result) {
    this.db.prepare('UPDATE api_turns SET result_json=? WHERE id=? AND result_json IS NULL').run(JSON.stringify(result),id);
  }

  clearConversationHistory() {
    this.db.exec('BEGIN IMMEDIATE');
    try {
      const n=this.db.prepare('DELETE FROM diary_entries').run().changes;
      this.db.prepare("INSERT INTO schema_metadata VALUES ('history_epoch',1) ON CONFLICT(name) DO UPDATE SET version=version+1").run();
      this.db.exec("DELETE FROM pair_memories; DELETE FROM sim_facts WHERE category IN ('auto','player_quote','player_preference'); UPDATE sim_memories SET relationship_summary='',turning_points_json='[]',last_thoughts_json='[]'");
      // Keep idempotency tombstones but erase the old response contents.
      this.db.prepare("UPDATE api_turns SET result_json=? WHERE route='' OR route LIKE '/api/ai/%'").run(JSON.stringify({status:410,obj:{ok:false,error:'Conversation history cleared'}}));
      this.db.exec('COMMIT');return n;
    } catch(e) {this.db.exec('ROLLBACK');throw e;}
  }
  getHistoryEpoch() {return this.db.prepare("SELECT version FROM schema_metadata WHERE name='history_epoch'").get()?.version || 0;}

  getPairMemory(simId, actorSimId) {
    const row=simId && actorSimId && this.db.prepare('SELECT * FROM pair_memories WHERE sim_id=? AND actor_id=?').get(String(simId),String(actorSimId));
    return {relationshipSummary:row?.relationship_summary || '',turningPoints:JSON.parse(row?.turning_points || '[]'),lastThoughts:JSON.parse(row?.last_thoughts || '[]')};
  }

  savePairMemory(simId,actorSimId,patch,expectedEpoch) {
    if (!simId || !actorSimId || (expectedEpoch!==undefined && expectedEpoch!==this.getHistoryEpoch())) return false;
    const current=this.getPairMemory(simId,actorSimId);
    this.db.prepare(`INSERT INTO pair_memories(sim_id,actor_id,relationship_summary,turning_points,last_thoughts) VALUES(?,?,?,?,?)
      ON CONFLICT(sim_id,actor_id) DO UPDATE SET relationship_summary=excluded.relationship_summary,turning_points=excluded.turning_points,last_thoughts=excluded.last_thoughts`)
      .run(String(simId),String(actorSimId),String(patch.relationshipSummary ?? current.relationshipSummary),JSON.stringify(patch.turningPoints ?? current.turningPoints),JSON.stringify(patch.lastThoughts ?? current.lastThoughts));
  }

  claimConsolidation(simId, actorSimId, every=5) {
    if (!simId || !actorSimId) return false;
    const sid=String(simId), aid=String(actorSimId);
    this.db.exec('BEGIN IMMEDIATE');
    try {
      this.db.prepare('INSERT OR IGNORE INTO pair_memories(sim_id,actor_id) VALUES(?,?)').run(sid,aid);
      const {cursor}=this.db.prepare('SELECT cursor FROM pair_memories WHERE sim_id=? AND actor_id=?').get(sid,aid);
      const tail=this.db.prepare("SELECT rowid AS seq FROM diary_entries WHERE rowid>? AND responder_id=? AND active_sim_id=? AND mode='ai' ORDER BY rowid LIMIT ?").all(cursor,sid,aid,Math.max(1,every));
      const hit=tail.length >= Math.max(1,every);
      if (hit) this.db.prepare('UPDATE pair_memories SET cursor=? WHERE sim_id=? AND actor_id=?').run(tail[tail.length-1].seq,sid,aid);
      this.db.exec('COMMIT'); return hit;
    } catch(e) { this.db.exec('ROLLBACK'); throw e; }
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
    const existing = this.db.prepare("SELECT * FROM promises WHERE sim_id = ? AND actor_sim_id = ? AND LOWER(title) = LOWER(?) AND linked_visit_id = ? AND status IN ('pending','scheduled') LIMIT 1").get(sid, String(opts.actorSimId || ''), clean, linkedVisitId);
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
    if (!['pending','scheduled','kept','kept_auto','broken','cancelled'].includes(initialStatus)) throw Object.assign(new Error('Invalid promise status'),{statusCode:400});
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

  listPromises(simId = null, actorSimId = null) {
    if(!simId && actorSimId){
      return this.db.prepare('SELECT * FROM promises WHERE actor_sim_id=? ORDER BY created_at DESC,rowid DESC LIMIT 40').all(String(actorSimId)).map(r=>this._formatPromiseRow(r));
    }
    const rows = simId && actorSimId
      ? this.db.prepare('SELECT * FROM promises WHERE sim_id=? AND actor_sim_id=? ORDER BY created_at DESC,rowid DESC LIMIT 25').all(String(simId),String(actorSimId))
      : simId
      ? this.db.prepare('SELECT * FROM promises WHERE sim_id = ? ORDER BY created_at DESC LIMIT 25').all(String(simId))
      : this.db.prepare('SELECT * FROM promises ORDER BY created_at DESC,rowid DESC LIMIT 40').all();
    return rows.map(r => this._formatPromiseRow(r));
  }

  updatePromiseStatus(promiseId, status, statusDetail = '') {
    const allowed = ['pending', 'scheduled', 'kept', 'kept_auto', 'broken', 'cancelled'];
    if (!allowed.includes(status)) throw Object.assign(new Error('Invalid promise status'),{statusCode:400});
    const st = status;
    const prev=this.db.prepare('SELECT * FROM promises WHERE id=?').get(String(promiseId));
    if(!prev) return null;
    if(prev.status===st) return {...this._formatPromiseRow(prev),changed:false};
    if(!['pending','scheduled'].includes(prev.status)) throw Object.assign(new Error('Promise already finalized'),{statusCode:409});
    const detail = statusDetail || (
      st === 'kept_auto' ? 'Выполнено игрой' :
      (st === 'kept' ? 'Отмечено выполненным вручную' :
      (st === 'cancelled' ? 'Отменено вручную' :
      (st === 'broken' ? 'Не выполнено' : '')))
    );
    this.db.prepare('UPDATE promises SET status = ?, status_detail = ? WHERE id = ?').run(st, detail, String(promiseId));
    const r = this.db.prepare('SELECT * FROM promises WHERE id = ?').get(String(promiseId));
    return r ? {...this._formatPromiseRow(r),changed:true} : null;
  }

  updatePromiseByVisitId(visitId, status, statusDetail = '') {
    const vid = String(visitId || '').trim();
    if (!vid) return null;
    const r = this.db.prepare('SELECT * FROM promises WHERE linked_visit_id = ? ORDER BY created_at DESC LIMIT 1').get(vid);
    if (!r) return null;
    return this.updatePromiseStatus(r.id, status, statusDetail);
  }

  listSimFacts(simId,actorSimId=null) {
    const rows = this.db.prepare(`SELECT * FROM sim_facts WHERE sim_id=? AND (actor_sim_id='' OR actor_sim_id=?)
      ORDER BY importance DESC, created_at DESC,rowid DESC LIMIT 20`).all(String(simId),String(actorSimId || ''));
    return rows.map(r=>this._factRow(r));
  }
  _factRow(r){return {id:r.id,simId:r.sim_id,text:r.fact_text,category:r.category,importance:r.importance,createdAt:r.created_at,sourceEventId:r.source_event_id||null};}

  addSimFact(simId,factText,category='memory',importance=1,actorSimId='',sourceEventId=null) {
    const clean=String(factText||'').trim();if(!clean || !simId) return null;
    const sid=String(simId),actor=String(actorSimId||''),normal=factKey(clean);
    if(sourceEventId && !this.db.prepare('SELECT 1 FROM diary_entries WHERE id=? AND responder_id=? AND active_sim_id=?').get(String(sourceEventId),sid,actor))return null;
    this.db.exec('BEGIN IMMEDIATE');
    try{
      if(this.db.prepare('SELECT 1 FROM sim_facts WHERE sim_id=? AND actor_sim_id=? AND normalized_key=? LIMIT 1').get(sid,actor,normal)){
        this.db.exec('COMMIT');return null;
      }
      const id='fct-'+crypto.randomUUID(),now=Math.floor(Date.now()/1000);
      this.db.prepare('INSERT INTO sim_facts(id,sim_id,fact_text,category,importance,created_at,actor_sim_id,normalized_key,source_event_id) VALUES(?,?,?,?,?,?,?,?,?)')
        .run(id,sid,clean,category,importance,now,actor,normal,sourceEventId?String(sourceEventId):null);
      const put=this.db.prepare('INSERT INTO fact_terms(fact_id,term) VALUES(?,?)');
      for(const term of termsOf(clean))put.run(id,term);
      this.db.exec('COMMIT');return {id,simId:sid,text:clean,category,importance,createdAt:now,sourceEventId:sourceEventId||null};
    } catch(e){this.db.exec('ROLLBACK');throw e;}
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
  recallMemoryForQuery(simId, queryText, maxDiary = 6, maxFacts = 8, actorSimId=null) {
    const tokens=termsOf(queryText).slice(0,12);
    const scoreText = (txt) => {
      if (!tokens.length) return 0;
      const low = String(txt || '').toLowerCase().replace(/ё/g,'е');
      let hits = 0;
      for (const t of tokens) {
        if (low.includes(t)) hits += 1;
      }
      return hits;
    };

    const sid=String(simId),actor=String(actorSimId||'');
    const placeholders=tokens.map(()=>'?').join(',');
    const extraFacts=tokens.length?this.db.prepare(`SELECT f.* FROM fact_terms t JOIN sim_facts f ON f.id=t.fact_id
      WHERE t.term IN (${placeholders}) AND f.sim_id=? AND f.actor_sim_id IN ('',?) GROUP BY f.id
      ORDER BY COUNT(*) DESC,f.importance DESC,f.created_at DESC,f.rowid DESC LIMIT 24`).all(...tokens,sid,actor).map(row=>this._factRow(row)):[];
    const unique=items=>[...new Map(items.map(item=>[item.id,item])).values()];
    const allFacts=unique([...this.listSimFacts(simId,actorSimId),...extraFacts]);
    const rankedFacts = allFacts
      .map((f, idx) => ({ f, score: scoreText(f.text) * 4 + f.importance + Math.max(0, 2 - idx * 0.1) }))
      .sort((a, b) => b.score - a.score)
      .slice(0, maxFacts)
      .map(x => x.f);

    const pair=Boolean(actorSimId);
    const filters=pair?'d.responder_id=? AND d.active_sim_id=?':'EXISTS(SELECT 1 FROM diary_members m WHERE m.entry_id=d.id AND m.sim_id=?)';
    const ids=pair?[sid,actor]:[sid];
    const oldMatches=tokens.length?this.db.prepare(`SELECT d.* FROM diary_terms t JOIN diary_entries d ON d.id=t.entry_id
      WHERE t.term IN (${placeholders}) AND ${filters} GROUP BY d.id
      ORDER BY COUNT(*) DESC,d.created_at DESC,d.rowid DESC LIMIT 24`).all(...tokens,...ids).map(r=>this._diaryRow(r)):[];
    const allDiary=unique([...this.getDiaryForSim(simId,30,actorSimId),...oldMatches]);
    const totalDiaryCount=this.db.prepare(`SELECT COUNT(*) AS n FROM diary_entries d WHERE ${filters}`).get(...ids).n;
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
      totalDiaryCount,
    };
  }

  // ==================== CITY FEED ====================
  getVersions() {
    const versions=Object.fromEntries(this.db.prepare("SELECT name,version FROM schema_metadata WHERE name IN ('feed_version','world_version')").all().map(r=>[r.name,r.version]));
    return {worldVersion:versions.world_version||0,feedVersion:versions.feed_version||0};
  }

  _feedPostRow(p,comments=[]) {
    return {id:p.id,tab:p.tab,author:p.author,authorId:p.author_id||'',handle:p.handle,lot:p.lot,text:p.text,likes:p.likes,liked:!!p.liked,
      hasImage:!!(p.has_image||p.image_url),imageUrl:p.image_url||null,palette:p.palette_json?JSON.parse(p.palette_json):null,comments,
      time:this._relativeTime(p.created_at),createdAt:p.created_at,isDemo:!!p.is_demo};
  }
  getFeedPost(id){
    const row=this.db.prepare('SELECT * FROM feed_posts WHERE id=? AND is_demo=0').get(id);
    return row?this._feedPostRow(row):null;
  }
  listFeedPosts() {
    const posts=this.db.prepare('SELECT * FROM feed_posts WHERE is_demo=0 ORDER BY created_at DESC,rowid DESC LIMIT 60').all();
    const comments=this.db.prepare('SELECT id,author,text,created_at AS createdAt FROM feed_comments WHERE post_id=? ORDER BY created_at DESC,rowid DESC LIMIT 30');
    return posts.map(p=>this._feedPostRow(p,comments.all(p.id).reverse()));
  }
  createFeedPost({author,authorId,handle,lot,text,tab='for_you',imageUrl=null}) {
    const id='post-'+crypto.randomUUID(), now=Math.floor(Date.now()/1000), clean=String(text||'').trim();
    if(!clean && !imageUrl)throw Object.assign(new Error('Post text or photo is required'),{statusCode:400});
    const cleanHandle=handle||('@'+String(author||'sim').toLowerCase().replace(/[^a-zа-я0-9]+/gi,'.').slice(0,18));
    this.db.prepare(`INSERT INTO feed_posts(id,tab,author,author_id,handle,lot,text,likes,liked,has_image,image_url,palette_json,created_at)
      VALUES(?,?,?,?,?,?,?,0,0,?,?,NULL,?)`).run(id,tab,author||'Сим',authorId?String(authorId):null,cleanHandle,lot||'В игре',clean,imageUrl?1:0,imageUrl||null,now);
    return this.getFeedPost(id);
  }

  enqueueFeedReaction(postId,triggerId,commentId,actor) {
    if(!actor?.id || !actor.name || !this.getFeedPost(postId))return {state:'skipped'};
    const waiting=this.db.prepare("SELECT COUNT(*) AS n FROM feed_jobs WHERE state IN ('queued','running')").get().n;
    if(waiting>=32)return {state:'skipped',code:'queue_full'};
    const id='reaction-'+crypto.randomUUID(),now=Math.floor(Date.now()/1000);
    const safe={id:String(actor.id).slice(0,100),name:String(actor.name).slice(0,120),gender:String(actor.gender||'').slice(0,20),mood:String(actor.mood||'').slice(0,80)};
    this.db.prepare(`INSERT OR IGNORE INTO feed_jobs(id,post_id,trigger_id,comment_id,actor_json,state,created_at,updated_at)
      VALUES(?,?,?,?,?,'queued',?,?)`).run(id,postId,triggerId,commentId||null,JSON.stringify(safe),now,now);
    return this.db.prepare('SELECT id,state FROM feed_jobs WHERE trigger_id=?').get(triggerId);
  }
  claimFeedReaction(){
    // A provider attempt interrupted by a previous process is uncertain: never bill it twice.
    this.db.prepare("UPDATE feed_jobs SET state='failed',error_code='interrupted',updated_at=unixepoch() WHERE state='running' AND updated_at<unixepoch()-120").run();
    const job=this.db.prepare(`UPDATE feed_jobs SET state='running',updated_at=unixepoch()
      WHERE id=(SELECT id FROM feed_jobs WHERE state='queued' ORDER BY created_at,rowid LIMIT 1) AND state='queued' RETURNING *`).get();
    if(!job)return null;
    return {id:job.id,post:this.getFeedPost(job.post_id),comment:job.comment_id?this.db.prepare('SELECT id,author,text FROM feed_comments WHERE id=? AND post_id=?').get(job.comment_id,job.post_id):null,actor:JSON.parse(job.actor_json)};
  }
  finishFeedReaction(job,text,notification,errorCode){
    this.db.exec('BEGIN IMMEDIATE');
    try{
      const changed=this.db.prepare("UPDATE feed_jobs SET state=?,error_code=?,updated_at=unixepoch() WHERE id=? AND state='running'")
        .run(errorCode?'failed':'done',errorCode||null,job.id);
      if(!changed.changes){this.db.exec('COMMIT');return null;}
      let result=null;
      if(!errorCode){
        result=this.addFeedComment(job.post.id,job.actor.name,text);
        this.addFeedNotification(job.actor.name,'comment',notification,job.post.id);
      }
      this.db.exec('COMMIT');return result;
    } catch(e){this.db.exec('ROLLBACK');throw e;}
  }
  listFeedReactions(){
    return this.db.prepare("SELECT id,post_id AS postId,state,error_code AS code FROM feed_jobs ORDER BY created_at DESC,rowid DESC LIMIT 30").all();
  }

  addFeedNotification(actor, kind, text, postId = null) {
    const id = 'ntf-' + crypto.randomBytes(4).toString('hex');
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare('INSERT INTO feed_notifications (id, actor, kind, text, post_id, created_at) VALUES (?, ?, ?, ?, ?, ?)')
      .run(id, actor || 'Сим', kind || 'comment', text || '', postId, now);
    return { id, actor, kind, text, postId, time: 'Только что', createdAt: now };
  }

  listFeedNotifications() {
    const rows = this.db.prepare('SELECT n.* FROM feed_notifications n LEFT JOIN feed_posts p ON p.id=n.post_id WHERE p.is_demo=0 OR n.post_id IS NULL ORDER BY n.created_at DESC,n.rowid DESC LIMIT 30').all();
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
    const rows = this.db.prepare('SELECT text, lot FROM feed_posts WHERE is_demo=0 ORDER BY created_at DESC,rowid DESC LIMIT 60').all();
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
    return list;
  }

  toggleFeedLike(postId) {
    const p = this.db.prepare('SELECT likes, liked FROM feed_posts WHERE is_demo=0 AND id=?').get(postId);
    if (!p) return null;
    const nextLiked = p.liked ? 0 : 1;
    const nextLikes = Math.max(0, p.likes + (nextLiked ? 1 : -1));
    this.db.prepare('UPDATE feed_posts SET likes = ?, liked = ? WHERE id = ?').run(nextLikes, nextLiked, postId);
    return { id: postId, likes: nextLikes, liked: !!nextLiked };
  }

  addFeedComment(postId, author, text) {
    if(!this.getFeedPost(postId)) throw Object.assign(new Error('Post not found'),{statusCode:404});
    const clean=String(text||'').trim();if(!clean)throw Object.assign(new Error('Empty comment'),{statusCode:400});
    text=clean;
    const id='cmt-'+crypto.randomUUID();
    const now = Math.floor(Date.now() / 1000);
    this.db.prepare('INSERT INTO feed_comments (id, post_id, author, text, created_at) VALUES (?, ?, ?, ?, ?)')
      .run(id, postId, author || 'Сим', text || '', now);
    return { id, postId, author: author || 'Сим', text: text || '', createdAt: now };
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
