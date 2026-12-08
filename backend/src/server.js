// SimPulse Stage 2 Backend Server (HTTP REST + WebSocket + SQLite + Universal OpenAI-compatible AI)
'use strict';

const http = require('http');
const path = require('path');
const { URL } = require('url');
const { SimPulseDB } = require('./db');
const { SimPulseAI } = require('./ai');
const { SimPulseWSHub } = require('./ws');
const ru = require('./ru_grammar');

function createServer(opts = {}) {
  const port = Number(opts.port || process.env.SIMPULSE_PORT || 41938);
  const host = opts.host || process.env.SIMPULSE_HOST || '127.0.0.1';
  const dbPath = opts.dbPath || process.env.SIMPULSE_DB_PATH || path.resolve(__dirname, '..', 'data', 'simpulse.db');

  const db = new SimPulseDB(dbPath);
  const ai = new SimPulseAI(db);
  const ws = new SimPulseWSHub();

  function readJson(req) {
    return new Promise((resolve) => {
      let raw = '';
      req.on('data', (chunk) => {
        raw += chunk;
        if (raw.length > 2 * 1024 * 1024) req.destroy();
      });
      req.on('end', () => {
        try { resolve(raw ? JSON.parse(raw) : {}); }
        catch (e) { resolve({}); }
      });
      req.on('error', () => resolve({}));
    });
  }

  function sendJson(res, obj, status = 200) {
    const buf = Buffer.from(JSON.stringify(obj), 'utf8');
    res.writeHead(status, {
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Length': buf.length,
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Authorization',
      'Cache-Control': 'no-store',
    });
    res.end(buf);
  }

  const server = http.createServer(async (req, res) => {
    if (req.method === 'OPTIONS') {
      res.writeHead(204, {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type, Authorization',
      });
      res.end();
      return;
    }

    const parsed = new URL(req.url, `http://${host}:${port}`);
    const pathname = parsed.pathname;

    try {
      // ==================== HEALTH & CONFIG ====================
      if (req.method === 'GET' && pathname === '/api/health') {
        const cfg = db.getConfig();
        return sendJson(res, {
          ok: true,
          service: 'SimPulse Backend',
          version: '2.0.0',
          aiReady: !!(cfg.baseUrl && cfg.model && (cfg.hasApiKey || cfg.baseUrl.includes('127.0.0.1') || cfg.baseUrl.includes('localhost'))),
          provider: cfg.provider,
          model: cfg.model,
          wsOnline: ws.onlineCount(),
          ts: Date.now(),
        });
      }

      if (req.method === 'GET' && pathname === '/api/bundle') {
        const cfg = db.getConfig();
        return sendJson(res, {
          ok: true,
          health: {
            connected: true,
            aiReady: !!(cfg.baseUrl && cfg.model && (cfg.hasApiKey || cfg.baseUrl.includes('127.0.0.1') || cfg.baseUrl.includes('localhost'))),
            provider: cfg.provider,
            model: cfg.model,
            wsOnline: ws.onlineCount(),
            url: `http://${host}:${port}`,
          },
          posts: db.listFeedPosts(),
          trends: db.getFeedTrends(),
          notifications: db.listFeedNotifications(),
          rooms: db.listRooms(),
          rumors: db.listRumors(12),
          promises: db.listPromises(null),
          ts: Date.now(),
        });
      }

      if (req.method === 'GET' && pathname === '/api/config') {
        const cfg = db.getConfig();
        return sendJson(res, {
          ok: true,
          config: { ...cfg, apiKey: '' }, // never expose raw key in GET
          presets: ai.getPresets(),
          usage: db.getUsageStats(),
        });
      }

      if (req.method === 'POST' && pathname === '/api/config') {
        const body = await readJson(req);
        const updated = db.updateConfig(body);
        ws.broadcast('config_updated', { provider: updated.provider, model: updated.model, hasApiKey: updated.hasApiKey });
        return sendJson(res, { ok: true, config: { ...updated, apiKey: '' }, usage: db.getUsageStats() });
      }

      if (req.method === 'POST' && pathname === '/api/config/test') {
        const result = await ai.testConnection();
        return sendJson(res, result);
      }

      if (req.method === 'GET' && pathname === '/api/usage') {
        return sendJson(res, { ok: true, usage: db.getUsageStats() });
      }

      // ==================== AI ORCHESTRATION ====================
      if (req.method === 'POST' && pathname === '/api/ai/chat') {
        const t0 = Date.now();
        const body = await readJson(req);
        const participants = Array.isArray(body.participants) ? body.participants : [];
        const responder = body.responder || participants[0] || { id: 'sim', name: 'Собеседник' };
        const result = await ai.generateChatReply({
          targetSim: responder,
          activeSim: body.activeSim || { name: 'Игрок' },
          lotName: body.lotName || '',
          history: body.history || [],
          userText: body.text || '',
          isGroup: !!body.isGroup,
          groupMembers: participants,
          scene: {
            ...(body.scene || {}),
            gameTime: body.gameTime || '',
            scheduledVisits: body.scheduledVisits || (body.scene && body.scene.scheduledVisits) || [],
            conversationState: body.conversationState || (body.scene && body.scene.conversationState) || null,
            locationContext: body.locationContext || (body.scene && body.scene.locationContext) || null,
            actionOutcome: body.actionOutcome || (body.scene && body.scene.actionOutcome) || null,
            previousActionOutcome: body.previousActionOutcome || (body.scene && body.scene.previousActionOutcome) || null,
            romanticEligibility: body.romanticEligibility || (body.scene && body.scene.romanticEligibility) || null,
          },
        });
        const tDb0 = Date.now();
        // Persist in SQLite diary as well
        db.addDiaryEntry({
          simIds: participants.map(p => String(p.id || '')),
          simNames: participants.map(p => p.name || 'Сим'),
          source: 'phone',
          text: body.text || '',
          replyText: result.text,
          replyAuthor: responder.name || 'Сим',
          gameTime: body.gameTime || '',
          lotName: body.lotName || '',
          mood: responder.mood || 'Общение',
          mode: result.mode,
        });
        const dbMs = Date.now() - tDb0;
        const totalMs = Date.now() - t0;
        return sendJson(res, {
          ok: true,
          responder,
          ...result,
          timings: { prepMs: result.prepMs || 0, llmMs: result.latencyMs || 0, dbMs, totalMs },
          usage: db.getUsageStats(),
        });
      }

      if (req.method === 'POST' && pathname === '/api/ai/lot') {
        const t0 = Date.now();
        const body = await readJson(req);
        const targets = Array.isArray(body.targets) ? body.targets.slice(0, 3) : [];
        const replies = [];
        let llmTotal = 0;
        let prepTotal = 0;
        for (const t of targets) {
          const r = await ai.generateLotReply({
            targetSim: t,
            activeSim: body.activeSim || { name: 'Игрок' },
            lotName: body.lotName || '',
            history: Array.isArray(body.history) ? body.history : [],
            userText: body.text || '',
            topic: body.topic || '',
            tone: body.tone || '',
            scene: {
              ...(body.scene || {}),
              gameTime: body.gameTime || '',
              scheduledVisits: body.scheduledVisits || (body.scene && body.scene.scheduledVisits) || [],
              conversationState: body.conversationState || (body.scene && body.scene.conversationState) || null,
              locationContext: body.locationContext || (body.scene && body.scene.locationContext) || null,
              actionOutcome: body.actionOutcome || (body.scene && body.scene.actionOutcome) || null,
              previousActionOutcome: body.previousActionOutcome || (body.scene && body.scene.previousActionOutcome) || null,
              romanticEligibility: body.romanticEligibility || (body.scene && body.scene.romanticEligibility) || null,
            },
          });
          llmTotal += (r.latencyMs || 0);
          prepTotal += (r.prepMs || 0);
          db.addDiaryEntry({
            simIds: [String(t.id || '')],
            simNames: [t.name || 'Сим'],
            source: 'lot',
            text: body.text || '',
            replyText: r.text,
            replyAuthor: t.name || 'Сим',
            gameTime: body.gameTime || '',
            lotName: body.lotName || '',
            mood: t.mood || 'Живой разговор',
            mode: r.mode,
          });
          replies.push({ simId: String(t.id || ''), simName: t.name || 'Сим', gender: t.gender || null, ...r });
        }
        return sendJson(res, {
          ok: true,
          replies,
          timings: { prepMs: prepTotal, llmMs: llmTotal, totalMs: Date.now() - t0 },
          usage: db.getUsageStats(),
        });
      }

      if (req.method === 'POST' && pathname === '/api/ai/autonomous') {
        const body = await readJson(req);
        const kind = body.kind || 'sms';
        const actor = body.actorSim || { id: 'sim', name: 'Сосед' };
        const r = await ai.generateAutonomousEvent({
          kind,
          actorSim: actor,
          activeSim: body.activeSim || { name: 'Игрок' },
          lotName: body.lotName || '',
          gameTime: body.gameTime || '',
          hasHistory: body.hasHistory,
          pairHistory: Array.isArray(body.pairHistory) ? body.pairHistory : [],
        });
        let post = null;
        if (kind === 'feed_post') {
          post = db.createFeedPost({
            author: actor.name,
            authorId: actor.id,
            lot: body.lotName || 'Город',
            text: r.text,
            tab: 'friends',
          });
          db.addFeedNotification(actor.name, 'post', ru.feedPublished(actor, r.text), post.id);
          ws.broadcast('feed_post', post);
        }
        return sendJson(res, { ok: true, kind, actor, ...r, post, usage: db.getUsageStats() });
      }

      if (req.method === 'POST' && pathname === '/api/ai/thoughts') {
        const body = await readJson(req);
        const result = await ai.generateThoughts({
          targetSim: body.targetSim || { id: 'sim', name: 'Сим' },
          activeSim: body.activeSim || { name: 'Игрок' },
          lotName: body.lotName || '',
        });
        return sendJson(res, { ok: true, thoughts: result, usage: db.getUsageStats() });
      }

      if (req.method === 'POST' && pathname === '/api/ai/scene_line') {
        const body = await readJson(req);
        const result = await ai.generateSceneLine({
          speakerSim: body.speakerSim || {},
          partnerSim: body.partnerSim || {},
          lotName: body.lotName || '',
        });
        return sendJson(res, result);
      }

      if (req.method === 'POST' && pathname === '/api/ai/story') {
        const body = await readJson(req);
        const moment = await ai.generateStoryMoment({
          targetSim: body.targetSim || { id: 'sim', name: 'Сим' },
          activeSim: body.activeSim || { name: 'Игрок' },
          contacts: Array.isArray(body.contacts) ? body.contacts : [],
          lotName: body.lotName || '',
          gameTime: body.gameTime || '',
        });
        return sendJson(res, { ok: true, moment, usage: db.getUsageStats() });
      }

      if (req.method === 'GET' && pathname === '/api/diary') {
        const simId = parsed.searchParams.get('simId') || null;
        return sendJson(res, { ok: true, entries: db.getDiaryForSim(simId, 50) });
      }

      if (req.method === 'GET' && pathname === '/api/memory') {
        const simId = parsed.searchParams.get('simId') || '';
        return sendJson(res, { ok: true, memory: db.getSimMemory(simId) });
      }

      if (req.method === 'POST' && pathname === '/api/ai/relationship') {
        const body = await readJson(req);
        const mem = await ai.summarizeRelationship({
          targetSim: body.targetSim || { id: 'sim', name: 'Сим' },
          activeSim: body.activeSim || { name: 'Игрок' },
          diaryEntries: body.diaryEntries || [],
        });
        return sendJson(res, { ok: true, memory: mem, usage: db.getUsageStats() });
      }

      if (req.method === 'POST' && pathname === '/api/memory/fact') {
        const body = await readJson(req);
        const fact = db.addSimFact(body.simId, body.text, body.category || 'pinned', 3);
        return sendJson(res, { ok: true, fact, memory: db.getSimMemory(body.simId) });
      }

      if (req.method === 'POST' && pathname === '/api/memory/fact/delete') {
        const body = await readJson(req);
        db.deleteSimFact(body.factId);
        return sendJson(res, { ok: true, memory: body.simId ? db.getSimMemory(body.simId) : null });
      }

      if (req.method === 'GET' && pathname === '/api/memory/recall') {
        const simId = parsed.searchParams.get('simId') || '';
        const q = parsed.searchParams.get('q') || '';
        return sendJson(res, { ok: true, recall: db.recallMemoryForQuery(simId, q) });
      }

      if (req.method === 'GET' && pathname === '/api/notes') {
        return sendJson(res, { ok: true, notes: db.getWorldNotes() });
      }

      if (req.method === 'POST' && pathname === '/api/notes/save') {
        const body = await readJson(req);
        const notes = db.saveWorldNote(body.scope || 'world', body.text || '');
        return sendJson(res, { ok: true, notes });
      }

      if (req.method === 'POST' && pathname === '/api/ai/group_chat') {
        const body = await readJson(req);
        const participants = Array.isArray(body.participants) ? body.participants : [];
        const replies = await ai.generateGroupChainReply({
          participants,
          activeSim: body.activeSim || { name: 'Игрок' },
          lotName: body.lotName || '',
          history: body.history || [],
          userText: body.text || '',
          scene: body.scene || {},
        });
        for (const r of replies) {
          db.addDiaryEntry({
            simIds: participants.map(p => String(p.id || '')),
            simNames: participants.map(p => p.name || 'Сим'),
            source: 'phone',
            text: body.text || '',
            replyText: r.text,
            replyAuthor: r.responder.name || 'Сим',
            gameTime: body.gameTime || '',
            lotName: body.lotName || '',
            mood: r.responder.mood || 'Общение',
            mode: r.mode,
          });
        }
        return sendJson(res, { ok: true, replies, usage: db.getUsageStats() });
      }

      if (req.method === 'POST' && pathname === '/api/ai/npc_banter') {
        const body = await readJson(req);
        const resBanter = await ai.generateNpcBanter({
          simA: body.simA || { id: 'a', name: 'Елена Соколова' },
          simB: body.simB || { id: 'b', name: 'Марк Громов' },
          lotName: body.lotName || '',
          gameTime: body.gameTime || '',
        });
        ws.broadcast('npc_banter', resBanter);
        return sendJson(res, { ok: true, ...resBanter, usage: db.getUsageStats() });
      }

      if (req.method === 'GET' && pathname === '/api/rumors') {
        return sendJson(res, { ok: true, rumors: db.listRumors(12) });
      }

      if (req.method === 'GET' && pathname === '/api/promises') {
        const simId = parsed.searchParams.get('simId') || null;
        return sendJson(res, { ok: true, promises: db.listPromises(simId) });
      }

      if (req.method === 'POST' && pathname === '/api/promises/create') {
        const body = await readJson(req);
        const pr = db.addPromise(body.simId, body.simName, body.title, {
          actorSimId: body.actorSimId,
          actorSimName: body.actorSimName,
          gameTime: body.gameTime,
          kind: body.kind,
          verifyMode: body.verifyMode,
          linkedVisitId: body.linkedVisitId,
          status: body.status,
          statusDetail: body.statusDetail,
        });
        return sendJson(res, { ok: true, promise: pr });
      }

      if (req.method === 'POST' && pathname === '/api/promises/sync_visit') {
        const body = await readJson(req);
        const updated = db.updatePromiseByVisitId(body.visitId, body.status, body.statusDetail || '');
        return sendJson(res, { ok: true, promise: updated });
      }

      if (req.method === 'POST' && pathname === '/api/promises/status') {
        const body = await readJson(req);
        const updated = db.updatePromiseStatus(body.promiseId, body.status, body.statusDetail || '');
        return sendJson(res, { ok: true, promise: updated });
      }

      // ==================== LIVE CITY FEED ====================
      if (req.method === 'GET' && pathname === '/api/feed') {
        return sendJson(res, {
          ok: true,
          posts: db.listFeedPosts(),
          trends: db.getFeedTrends(),
          notifications: db.listFeedNotifications(),
        });
      }

      if (req.method === 'POST' && pathname === '/api/feed/post') {
        const body = await readJson(req);
        const post = db.createFeedPost(body);
        ws.broadcast('feed_post', post);

        // Generate an organic AI reaction comment from a neighborhood Sim!
        const commenter = (Array.isArray(body.contacts) && body.contacts[0]) || { name: 'Елена Соколова', mood: 'Счастье' };
        let aiComment = null;
        try {
          const cRes = await ai.generateFeedComment({
            commenterSim: commenter,
            postAuthor: post.author,
            postText: post.text,
            lotName: post.lot,
          });
          aiComment = db.addFeedComment(post.id, commenter.name, cRes.text);
          db.addFeedNotification(commenter.name, 'comment', ru.feedCommented(commenter, cRes.text), post.id);
          ws.broadcast('feed_comment', aiComment);
        } catch (e) {}

        const fresh = db.listFeedPosts().find(p => p.id === post.id) || post;
        return sendJson(res, { ok: true, post: fresh, aiComment });
      }

      if (req.method === 'POST' && pathname === '/api/feed/like') {
        const body = await readJson(req);
        const updated = db.toggleFeedLike(body.postId);
        if (!updated) return sendJson(res, { ok: false, error: 'Post not found' }, 404);
        ws.broadcast('feed_like', updated);
        return sendJson(res, { ok: true, ...updated });
      }

      if (req.method === 'POST' && pathname === '/api/feed/comment') {
        const body = await readJson(req);
        const comment = db.addFeedComment(body.postId, body.author, body.text);
        ws.broadcast('feed_comment', comment);

        // If user commented on another Sim's post, generate an AI reply from the post author!
        let replyComment = null;
        try {
          const post = db.listFeedPosts().find(p => p.id === body.postId);
          if (post && post.author && post.author !== body.author) {
            const cRes = await ai.generateFeedComment({
              commenterSim: { name: post.author, mood: 'Счастье' },
              postAuthor: body.author,
              postText: body.text,
              lotName: post.lot,
            });
            replyComment = db.addFeedComment(post.id, post.author, cRes.text);
            db.addFeedNotification(post.author, 'comment', ru.feedReplied(post.authorGender || null, cRes.text), post.id);
            ws.broadcast('feed_comment', replyComment);
          }
        } catch (e) {}

        return sendJson(res, { ok: true, comment, replyComment });
      }

      // ==================== LIVE CO-OP ROOMS ====================
      if (req.method === 'GET' && pathname === '/api/rooms') {
        return sendJson(res, { ok: true, rooms: db.listRooms() });
      }

      if (req.method === 'POST' && pathname === '/api/rooms/create') {
        const body = await readJson(req);
        const room = db.createRoom(body);
        ws.broadcast('room_created', room);
        return sendJson(res, { ok: true, room });
      }

      if (req.method === 'POST' && pathname === '/api/rooms/join') {
        const body = await readJson(req);
        const room = db.joinRoom(body.roomId, body.memberName);
        if (!room) return sendJson(res, { ok: false, error: 'Room not found' }, 404);
        ws.broadcast('room_updated', room);
        return sendJson(res, { ok: true, room });
      }

      if (req.method === 'POST' && pathname === '/api/rooms/message') {
        const body = await readJson(req);
        const msg = db.addRoomMessage(body.roomId, body.author, body.text);
        ws.broadcast('room_message', msg);
        return sendJson(res, { ok: true, message: msg });
      }

      sendJson(res, { ok: false, error: 'Not found' }, 404);
    } catch (err) {
      sendJson(res, { ok: false, error: String(err && err.message || err) }, 500);
    }
  });

  ws.attach(server);

  return {
    server,
    db,
    ai,
    ws,
    start() {
      return new Promise((resolve) => {
        server.listen(port, host, () => {
          console.log(`[SimPulse Backend] Listening on http://${host}:${port} (WS: ws://${host}:${port}/ws)`);
          console.log(`[SimPulse Backend] SQLite DB: ${dbPath}`);
          resolve({ host, port, dbPath });
        });
      });
    },
    stop() {
      return new Promise((resolve) => server.close(() => resolve()));
    },
  };
}

if (require.main === module) {
  const srv = createServer();
  srv.start();
}

module.exports = { createServer };
