// SimPulse Stage 2 Backend Server (HTTP REST + WebSocket + SQLite + Universal OpenAI-compatible AI)
'use strict';

const http = require('http');
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const { DatabaseSync } = require('node:sqlite');
const { URL } = require('url');
const { SimPulseDB } = require('./db');
const { SimPulseAI } = require('./ai');
const { SimPulseWSHub } = require('./ws');
const ru = require('./ru_grammar');
const BUILD_VERSION='1.0.13-audit';
const publicConfig=({apiKey,apiKeyMasked,...visible})=>visible;
const invalidAI=(r,message='Не удалось получить подтверждённый ответ модели.')=>({
  ok:false,mode:'error',code:r?.code||'ai_unavailable',error:r?.error||message,text:'',reply:'',action:'none',
  friendshipDelta:0,romanceDelta:0,retryable:r?.retryable!==false
});

function createServer(opts = {}) {
  let port = Number(opts.port ?? process.env.SIMPULSE_PORT ?? 41938);
  const host = opts.host || process.env.SIMPULSE_HOST || '127.0.0.1';
  const dbPath = opts.dbPath || process.env.SIMPULSE_DB_PATH || (() => {
    const docs=process.platform==='win32' ?
      require('node:child_process').execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',"[Console]::Write([Environment]::GetFolderPath('MyDocuments'))"],{encoding:'utf8',windowsHide:true,timeout:6000}).trim() :
      path.join(require('node:os').homedir(),'Documents');
    if(!docs) throw new Error('Unable to locate Documents; set SIMPULSE_DB_PATH');
    return path.join(docs,'Electronic Arts','The Sims 4','SimPulseData','simpulse.db');
  })();

  if (!['localhost','127.0.0.1','::1'].includes(host)) {
    throw new Error('Remote binding is disabled: this edition is a local single-install service');
  }
  // Recover the old local database through SQLite, including committed WAL pages.
  if (dbPath!==':memory:') {
    fs.mkdirSync(path.dirname(dbPath),{recursive:true});
    const old=opts.legacyDbPath || path.resolve(__dirname,'..','data','simpulse.db');
    if (!fs.existsSync(dbPath) && path.resolve(old)!==path.resolve(dbPath) && fs.existsSync(old)) {
      const tmp=dbPath+'.migrate-'+crypto.randomUUID();
      const legacy=new DatabaseSync(old,{readOnly:true});
      try {
        legacy.prepare('VACUUM INTO ?').run(tmp);
        const snapshot=new DatabaseSync(tmp,{readOnly:true});
        try {
          const check=snapshot.prepare('PRAGMA integrity_check').get();
          if (!check || check.integrity_check!=='ok') throw new Error('Legacy database integrity check failed; original preserved');
        } finally { snapshot.close(); }
        try {fs.linkSync(tmp,dbPath);} catch(e) {if(e.code!=='EEXIST') throw e;}
      } finally {legacy.close(); if(fs.existsSync(tmp)) fs.unlinkSync(tmp);}
    }
  }
  const supplied = opts.sessionToken || process.env.SIMPULSE_SESSION_TOKEN;
  const token=(() => {
    if(supplied) return String(supplied);
    if(dbPath===':memory:') return crypto.randomBytes(32).toString('hex');
    const filename=path.join(path.dirname(dbPath),'backend.token');
    if(!fs.existsSync(filename)){
      const temporary=filename+'.'+crypto.randomUUID();
      try {
        fs.writeFileSync(temporary,crypto.randomBytes(32).toString('hex'),{flag:'wx',mode:0o600});
        try {fs.linkSync(temporary,filename);} catch(e) {if(e.code!=='EEXIST') throw e;}
      } finally {if(fs.existsSync(temporary)) fs.unlinkSync(temporary);}
    }
    const value=fs.readFileSync(filename,'utf8').trim();
    if(value.length<32) throw new Error('Invalid local SimPulse backend token file');
    return value;
  })();
  if (token.length<32) throw new Error('Local session token must be at least 32 characters');
  const rootDB=new SimPulseDB(dbPath);
  const stores=new Map();
  const activeTurns=new Map();
  const activeGenerations=new Map();
  const feedWorkers=new Map();
  const previews=new Map();
  function prunePreviews(){
    const now=Date.now();
    for(const [k,v] of previews)if(v.expires<=now)previews.delete(k);
    while(previews.size>=128)previews.delete(previews.keys().next().value);
  }
  function beginPreview(scope,id,actor,res){
    if(!id||!actor||!/^[a-zA-Z0-9_.:-]{1,128}$/.test(id))return undefined;
    prunePreviews();
    const key=scope+'|'+id, preview={actor:String(actor),status:'pending',text:'',expires:Date.now()+60000};
    previews.set(key,preview);
    res.closePreview=ok=>{
      if(previews.get(key)!==preview)return;
      preview.text='';preview.status=ok?'done':'none';preview.expires=Date.now()+30000;
    };
    return text=>{
      if(previews.get(key)!==preview||!['pending','streaming'].includes(preview.status))return;
      // This callback receives only the decoded reply field, never an SSE event, usage, or JSON.
      preview.text=typeof text==='string'?text.slice(0,460):'';
      preview.status=preview.text?'streaming':'pending';
    };
  }
  let closing=false;
  const ws = new SimPulseWSHub();
  const worldOf=req=>String(req.headers['x-simpulse-save'] || '');
  const validWorld=id=>/^slot-[0-9]{1,24}$/.test(id) || id==='demo' || (id==='legacy' && (opts.allowLegacy===true || process.env.SIMPULSE_ALLOW_LEGACY==='1'));
  const isAllowed=req=>{
    // The WebView talks to the Python bridge; this API accepts native, paired loopback clients only.
    const peer=req.socket.remoteAddress;
    const authority=String(req.headers.host||'').toLowerCase();
    if(!['127.0.0.1','::1','::ffff:127.0.0.1'].includes(peer) ||
       !['127.0.0.1','localhost','[::1]'].some(h=>authority===h+':'+port) ||
       Object.hasOwn(req.headers,'origin')) return false;
    const a=Buffer.from(String(req.headers.authorization || '')), b=Buffer.from('Bearer '+token);
    return a.length===b.length && crypto.timingSafeEqual(a,b);
  };
  function storeFor(id){
    if(id==='legacy') return rootDB;
    if(stores.has(id)) return stores.get(id);
    const file=dbPath===':memory:' || id==='demo' ? ':memory:' : path.join(path.dirname(dbPath),'worlds',id+'.sqlite');
    const s=new SimPulseDB(file,rootDB);
    stores.set(id,s); runFeedWorker(id,s);
    return s;
  }

  function runFeedWorker(scope,db){
    if(closing || feedWorkers.has(scope)) return;
    const work=new Promise(done=>setImmediate(done)).then(async()=>{
      while(!closing){
        const job=db.claimFeedReaction(); if(!job)break;
        try{
          if(!job.post) {db.finishFeedReaction(job,'','','post_unavailable');continue;}
          const result=await new SimPulseAI(db).generateFeedComment({
            commenterSim:job.actor,postAuthor:job.comment?.author||job.post.author,
            postText:job.comment?.text||job.post.text,parentPostText:job.comment?job.post.text:'',lotName:job.post.lot
          });
          const valid=result?.mode==='ai' && result.ok!==false && typeof result.text==='string' && result.text.trim();
          const notice=valid?(job.comment?ru.feedReplied(job.actor,result.text):ru.feedCommented(job.actor,result.text)):'';
          const reply=db.finishFeedReaction(job,valid?result.text:'',notice,valid?null:result?.code||'ai_unavailable');
          if(reply)ws.broadcast(scope,'feed_comment',reply);
          ws.broadcast(scope,'feed_reaction',{id:job.id,state:reply?'done':'failed',...db.getVersions()});
        }catch(e){db.finishFeedReaction(job,'','','reaction_failed');}
      }
    }).catch(e=>{console.warn('[SimPulse] Background feed reaction did not complete');}).finally(()=>feedWorkers.delete(scope));
    feedWorkers.set(scope,work);
  }

  function readJson(req) {
    if (req.parsedBody) return Promise.resolve(req.parsedBody);
    return new Promise((resolve,reject) => {
      const chunks=[]; let bytes=0;
      req.on('data', chunk=>{bytes+=chunk.length; if(bytes<=2*1024*1024) chunks.push(chunk);});
      req.on('end',()=>{
        if(bytes>2*1024*1024) return reject(Object.assign(new Error('Body is too large'),{statusCode:413}));
        try {
          const body=chunks.length?JSON.parse(Buffer.concat(chunks).toString('utf8')):{};
          if(!body || typeof body!=='object' || Array.isArray(body)) throw new Error();
          req.parsedBody=body; resolve(body);
        } catch {reject(Object.assign(new Error('Expected a JSON object'),{statusCode:400}));}
      });
      req.on('aborted',()=>reject(Object.assign(new Error('Request aborted'),{statusCode:400})));
      req.on('error',reject);
    });
  }

  function sendJson(res, obj, status = 200) {
    if(res.closePreview){res.closePreview(obj?.ok===true && obj?.mode==='ai');res.closePreview=null;}
    if (res.settleTurn) { const settle=res.settleTurn; res.settleTurn=null; settle({status,obj}); }
    if (res.destroyed || res.writableEnded) return;
    const buf = Buffer.from(JSON.stringify(obj), 'utf8');
    res.writeHead(status, {
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Length': buf.length,
      'Cache-Control': 'no-store',
    });
    res.end(buf);
  }

  const server = http.createServer(async (req, res) => {
    let busyScope=null;
    try {
      if (!isAllowed(req)) return sendJson(res,{ok:false,error:'Paired native local client required'},401);
      const parsed = new URL(req.url,'http://127.0.0.1');
      const pathname=parsed.pathname;
      const scope=worldOf(req);
      const actorId=()=>parsed.searchParams.get('actorSimId') || req.headers['x-simpulse-actor'] || null;
      const globalRoute=['/api/health','/api/config','/api/config/test','/api/usage'].includes(pathname);
      if(!globalRoute && !validWorld(scope)) return sendJson(res,{ok:false,error:'A loaded save slot is required'},409);
      const db=globalRoute?rootDB:storeFor(scope);
      const ai=new SimPulseAI(db);
      if(req.method==='POST' && pathname.startsWith('/api/ai/')){
        busyScope=scope;activeGenerations.set(scope,(activeGenerations.get(scope)||0)+1);
      }
      const announce=(type,payload)=>ws.broadcast(scope,type,payload);
      if(req.method==='GET' && pathname==='/api/ai/chat/stream'){
        const id=parsed.searchParams.get('turnId'),actor=actorId(),found=previews.get(scope+'|'+id);
        const shown=found&&found.actor===String(actor||'')&&found.expires>Date.now();
        return sendJson(res,{ok:true,status:shown?found.status:'none',text:shown?found.text:''});
      }
      if(req.method==='POST' && ['/api/ai/chat','/api/ai/group_chat','/api/ai/lot','/api/feed/post','/api/feed/comment'].includes(pathname)){
        const body=await readJson(req);
        const id=String(req.headers['x-simpulse-turn'] || body.turnId || '');
        if(id){
          if(!/^[a-zA-Z0-9_.:-]{1,128}$/.test(id)) return sendJson(res,{ok:false,error:'Invalid turn ID'},400);
          const identity={route:pathname,actor:String(body.activeSim?.id||''),thread:String(body.threadId||''),
            targets:(body.participants||body.targets||[]).map(t=>String(t?.id||'')),responder:String(body.responder?.id||''),
            text:String(body.text||''),topic:String(body.topic||''),tone:String(body.tone||''),author:String(body.authorId||body.author||''),
            parent:String(body.postId||''), attachment:body.attachment||body.imageUrl||null};
          const signature=crypto.createHash('sha256').update(JSON.stringify(identity)).digest('hex');
          const key=scope+'|'+id;
          const state=db.beginTurn(id,signature,pathname,body.retry===true);
          if(state.state==='conflict') return sendJson(res,{ok:false,error:'Turn ID was already used for a different request'},409);
          if(state.state==='done') return sendJson(res,state.result.obj,state.result.status);
          if(state.state==='pending') {
            if(!activeTurns.has(key)) return sendJson(res,{ok:false,error:'Interrupted turn requires reconciliation; not replayed',turnId:id},409);
            const previous=await activeTurns.get(key); return sendJson(res,previous.obj,previous.status);
          }
          let resolve;
          activeTurns.set(key,new Promise(r=>{resolve=r;}));
          res.settleTurn=result=>{
            try {db.finishTurn(id,result);} finally {activeTurns.delete(key);resolve(result);}
          };
        }
      }
      // ==================== HEALTH & CONFIG ====================
      if (req.method === 'GET' && pathname === '/api/health') {
        const cfg = db.getConfig();
        return sendJson(res, {
          ok: true,
          service: 'SimPulse Backend',
          version:BUILD_VERSION, apiVersion:1, release:BUILD_VERSION,
          aiReady: ai._canCallLLM(cfg),
          provider: cfg.provider,
          model: cfg.model,
          ts: Date.now(),
        });
      }

      if (req.method==='GET' && pathname==='/api/bundle'){
        const cfg=db.getConfig(),v=db.getVersions();
        const meta={ok:true,...v,ts:Date.now(),health:{connected:true,aiReady:ai._canCallLLM(cfg),provider:cfg.provider,model:cfg.model,url:`http://${host}:${port}`}};
        if(parsed.searchParams.get('since')===String(v.worldVersion))return sendJson(res,{...meta,unchanged:true});
        const sameFeed=(parsed.searchParams.get('sinceFeed')||parsed.searchParams.get('sinceFeedVersion'))===String(v.feedVersion);
        return sendJson(res,{...meta,feedUnchanged:sameFeed,...(sameFeed?{}:{
          posts:db.listFeedPosts(),trends:db.getFeedTrends(),notifications:db.listFeedNotifications(),reactions:db.listFeedReactions()
        }),rumors:db.listRumors(12),promises:actorId()?db.listPromises(null,actorId()):[]});
      }

      if (req.method === 'GET' && pathname === '/api/config') {
        const cfg = db.getConfig();
        return sendJson(res, {
          ok: true,
          config: publicConfig(cfg),
          presets: ai.getPresets(),
          usage: db.getUsageStats(),
        });
      }

      if (req.method === 'POST' && pathname === '/api/config') {
        const body = await readJson(req);
        const updated = db.updateConfig(body);
        announce('config_updated', { provider: updated.provider, model: updated.model, hasApiKey: updated.hasApiKey });
        return sendJson(res, { ok: true, config: publicConfig(updated), usage: db.getUsageStats() });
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
        const id=String(req.headers['x-simpulse-turn']||body.turnId||'');
        const onText=body.stream===true && !body.isGroup && participants.length===1 ? beginPreview(scope,id,body.activeSim?.id,res) : undefined;
        const result = await ai.generateChatReply({
          targetSim: responder,
          activeSim: body.activeSim || { name: 'Игрок' },
          lotName: body.lotName || '',
          history: body.history || [],
          userText: body.text || '',
          isGroup: !!body.isGroup,
          groupMembers: participants,
          scene: {
            ...(body.scene || {}),onText,
            gameTime: body.gameTime || '',
            scheduledVisits: body.scheduledVisits || (body.scene && body.scene.scheduledVisits) || [],
            conversationState: body.conversationState || (body.scene && body.scene.conversationState) || null,
            locationContext: body.locationContext || (body.scene && body.scene.locationContext) || null,
            actionOutcome: body.actionOutcome || (body.scene && body.scene.actionOutcome) || null,
            previousActionOutcome: body.previousActionOutcome || (body.scene && body.scene.previousActionOutcome) || null,
            romanticEligibility: body.romanticEligibility || (body.scene && body.scene.romanticEligibility) || null,
          },
        });
        if(result?.ok===false || result?.mode!=='ai'||!result.text) return sendJson(res,invalidAI(result));
        const tDb0 = Date.now();
        // Persist in SQLite diary as well
        db.addDiaryEntry({
          activeSimId: body.activeSim?.id, activeSimName: body.activeSim?.name, responderId:responder.id,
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
        if (result.mode==='ai' && body.activeSim?.id) ai._maybeAutoConsolidate(responder,body.activeSim);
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
        const rows=[], deferred=[];
        const epoch=db.getHistoryEpoch();
        for (const [index,t] of targets.entries()) {
          const privateCtx=body.contextsByTarget?.[String(t.id)] || (index===0 ? body : {});
          const scene=privateCtx.scene || {};
          const remainingMs=24000-(Date.now()-t0);
          if(remainingMs<=0)return sendJson(res,invalidAI({code:'ai_timeout'}));
          const r = await ai.generateLotReply({
            targetSim: t,
            activeSim: body.activeSim || { name: 'Игрок' },
            lotName: body.lotName || '',
            history: Array.isArray(privateCtx.history) ? privateCtx.history : [],
            userText: body.text || '',
            topic: body.topic || '',
            tone: body.tone || '',
            scene: {
              ...scene, remainingMs, deferSideEffects:targets.length>1,
              gameTime: body.gameTime || '',
              scheduledVisits: privateCtx.scheduledVisits || scene.scheduledVisits || [],
              conversationState: privateCtx.conversationState || scene.conversationState || null,
              locationContext: privateCtx.locationContext || scene.locationContext || null,
              actionOutcome: privateCtx.actionOutcome || scene.actionOutcome || null,
              previousActionOutcome: privateCtx.previousActionOutcome || scene.previousActionOutcome || null,
              romanticEligibility: privateCtx.romanticEligibility || scene.romanticEligibility || null,
            },
          });
          if(r?.ok===false || r?.mode!=='ai' || !r.text)return sendJson(res,invalidAI(r));
          llmTotal += (r.latencyMs || 0);
          prepTotal += (r.prepMs || 0);
          rows.push({
            activeSimId: body.activeSim?.id, activeSimName:body.activeSim?.name, responderId:t.id,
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
          if(targets.length>1)deferred.push({t,r,scene:{...scene,...privateCtx,gameTime:body.gameTime}});
          replies.push({ simId: String(t.id || ''), simName: t.name || 'Сим', gender: t.gender || null, ...r });
        }
        db.addDiaryEntries(rows);
        for(const x of deferred) if(typeof ai.commitDialogueSideEffects==='function') ai.commitDialogueSideEffects(x.t,body.activeSim,body.text,x.r,x.scene,epoch);
        for(const target of targets) if(body.activeSim?.id) ai._maybeAutoConsolidate(target,body.activeSim);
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
        if(r?.ok===false || r?.mode!=='ai'||!r.text)return sendJson(res,invalidAI(r));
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
          announce('feed_post', post);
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
        if(result?.ok===false || result?.mode!=='ai')return sendJson(res,invalidAI(result));
        return sendJson(res, { ok: true, thoughts: result, usage: db.getUsageStats() });
      }

      if (req.method === 'POST' && pathname === '/api/ai/scene_line') {
        const body = await readJson(req);
        const result = await ai.generateSceneLine({
          speakerSim: body.speakerSim || {},
          partnerSim: body.partnerSim || {}, relationshipVerified: body.relationshipVerified===true,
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
        if(moment?.ok===false || moment?.mode!=='ai')return sendJson(res,invalidAI(moment));
        return sendJson(res, { ok: true, moment, usage: db.getUsageStats() });
      }

      if(req.method==='POST' && pathname==='/api/history/clear'){
        if(activeGenerations.get(scope) || [...activeTurns.keys()].some(k=>k.startsWith(scope+'|'))) return sendJson(res,{ok:false,error:'Conversation is still in progress'},409);
        for(const key of previews.keys())if(key.startsWith(scope+'|'))previews.delete(key);
        return sendJson(res,{ok:true,deletedEntries:db.clearConversationHistory()});
      }

      if (req.method === 'GET' && pathname === '/api/diary') {
        const simId = parsed.searchParams.get('simId') || null;
        return sendJson(res, { ok: true, entries: simId&&!actorId()?[]:db.getDiaryForSim(simId,50,actorId()) });
      }

      if (req.method === 'GET' && pathname === '/api/memory') {
        const simId = parsed.searchParams.get('simId') || '';
        const actor=actorId();
        const mem=db.getSimMemory(simId);
        return sendJson(res, {ok:true,memory:{...mem,...db.getPairMemory(simId,actor),facts:db.listSimFacts(simId,actor),promises:actor?db.listPromises(simId,actor):[]}});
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
        return sendJson(res, { ok: true, recall: actorId()?db.recallMemoryForQuery(simId,q,6,8,actorId()):{facts:[],diary:[],totalDiaryCount:0} });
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
          scene: {...(body.scene || {}), remainingMs:32000}, contextsByTarget: body.contextsByTarget || {},
        });
        if(!Array.isArray(replies))return sendJson(res,invalidAI(replies));
        const failed=replies.find(r=>r?.ok===false || r?.mode!=='ai' || !r.text);
        if(failed)return sendJson(res,invalidAI(failed));
        const rows=replies.map(r=>({
            activeSimId: body.activeSim?.id,activeSimName:body.activeSim?.name,responderId:r.responder.id,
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
          }));
        db.addDiaryEntries(rows);
        for (const r of replies) if(body.activeSim?.id) ai._maybeAutoConsolidate(r.responder,body.activeSim);
        return sendJson(res, { ok: true, replies, usage: db.getUsageStats() });
      }

      if (req.method === 'POST' && pathname === '/api/ai/npc_banter') {
        const body = await readJson(req);
        if(!body.simA?.id||!body.simB?.id)return sendJson(res,{ok:false,error:'Two actual Sims are required'},400);
        const resBanter = await ai.generateNpcBanter({
          simA: body.simA,
          simB: body.simB,
          lotName: body.lotName || '',
          gameTime: body.gameTime || '',
        });
        if(resBanter?.ok===false || resBanter?.mode!=='ai')return sendJson(res,invalidAI(resBanter));
        announce('npc_banter', resBanter);
        return sendJson(res, { ok: true, ...resBanter, usage: db.getUsageStats() });
      }

      if (req.method === 'GET' && pathname === '/api/rumors') {
        return sendJson(res, { ok: true, rumors: db.listRumors(12) });
      }

      if (req.method === 'GET' && pathname === '/api/promises') {
        const simId = parsed.searchParams.get('simId') || null;
        return sendJson(res, { ok: true, promises: actorId()?db.listPromises(simId,actorId()):[] });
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
        return pr ? sendJson(res,{ok:true,promise:pr}) : sendJson(res,{ok:false,error:'Missing promise title'},400);
      }

      if (req.method === 'POST' && pathname === '/api/promises/sync_visit') {
        const body = await readJson(req);
        const updated = db.updatePromiseByVisitId(body.visitId, body.status, body.statusDetail || '');
        return updated ? sendJson(res,{ok:true,promise:updated,changed:updated.changed}) : sendJson(res,{ok:false,error:'Promise not found'},404);
      }

      if (req.method === 'POST' && pathname === '/api/promises/status') {
        const body = await readJson(req);
        const updated = db.updatePromiseStatus(body.promiseId, body.status, body.statusDetail || '');
        return updated ? sendJson(res,{ok:true,promise:updated,changed:updated.changed}) : sendJson(res,{ok:false,error:'Promise not found'},404);
      }

      // Personal city feed: writes return immediately, reactions surface independently via versioned reads.
      if(req.method==='GET' && pathname==='/api/feed'){
        const v=db.getVersions();
        if(parsed.searchParams.get('since')===String(v.feedVersion))return sendJson(res,{ok:true,...v,unchanged:true});
        return sendJson(res,{ok:true,...v,posts:db.listFeedPosts(),trends:db.getFeedTrends(),notifications:db.listFeedNotifications(),reactions:db.listFeedReactions()});
      }
      if(req.method==='POST' && pathname==='/api/feed/post'){
        const body=await readJson(req),post=db.createFeedPost(body);
        const actor=Array.isArray(body.contacts)&&body.contacts.find(c=>c?.id&&c.name&&String(c.id)!==String(body.authorId||'')&&c.name!==body.author);
        const reaction=body.autoReplies!==false&&actor?db.enqueueFeedReaction(post.id,post.id,null,actor):{state:'skipped'};
        announce('feed_post',post); if(reaction.state==='queued')runFeedWorker(scope,db);
        return sendJson(res,{ok:true,post,reaction,...db.getVersions()});
      }
      if(req.method==='POST' && pathname==='/api/feed/like'){
        const body=await readJson(req),updated=db.toggleFeedLike(body.postId);
        if(!updated)return sendJson(res,{ok:false,error:'Post not found'},404);
        announce('feed_like',updated); return sendJson(res,{ok:true,...updated,...db.getVersions()});
      }
      if(req.method==='POST' && pathname==='/api/feed/comment'){
        const body=await readJson(req),post=db.getFeedPost(body.postId);
        if(!post)return sendJson(res,{ok:false,error:'Post not found'},404);
        const comment=db.addFeedComment(post.id,body.author,body.text);
        const actor=post.authorId&&post.author!==body.author&&String(post.authorId)!==String(body.authorId||'')?{id:post.authorId,name:post.author}:null;
        const reaction=body.autoReplies!==false&&actor?db.enqueueFeedReaction(post.id,comment.id,comment.id,actor):{state:'skipped'};
        announce('feed_comment',comment); if(reaction.state==='queued')runFeedWorker(scope,db);
        return sendJson(res,{ok:true,comment,reaction,...db.getVersions()});
      }

      sendJson(res, { ok: false, error: 'Not found' }, 404);
    } catch (err) {
      sendJson(res,{ok:false,error:String(err?.message||err)},err.statusCode||500);
    } finally {if(busyScope) {const left=(activeGenerations.get(busyScope)||1)-1;if(left)activeGenerations.set(busyScope,left);else activeGenerations.delete(busyScope);}}
  });

  ws.attach(server,req=>isAllowed(req) && validWorld(worldOf(req)) ? worldOf(req) : null);

  return {
    server,
    db:rootDB,
    ai:new SimPulseAI(rootDB),
    ws,
    start() {
      return new Promise((resolve,reject) => {
        server.once('error',reject);
        server.listen(port, host, () => {
          server.removeListener('error',reject);
          port=server.address().port;
          console.log(`[SimPulse Backend] Listening on http://${host}:${port} (WS: ws://${host}:${port}/ws)`);
          console.log(`[SimPulse Backend] SQLite DB: ${dbPath}`);
          resolve({ host, port, dbPath });
        });
      });
    },
    async stop() {
      closing=true;previews.clear();ws.close();
      await Promise.allSettled([...feedWorkers.values()]);
      return new Promise((resolve,reject) => server.close(err=>{try {for(const d of stores.values())d.db.close();rootDB.db.close();}catch(e){reject(e);return;} if(err)reject(err);else resolve();}));
    },
  };
}

if (require.main === module) {
  const srv = createServer();
  srv.start();
}

module.exports = { createServer };
