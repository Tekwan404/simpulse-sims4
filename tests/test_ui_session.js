'use strict';
// Run with node --test; no game, browser, sockets or provider credentials needed.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const crypto = require('node:crypto').webcrypto;
const root = path.join(__dirname, '../ui/js');
const memory = () => { const m = new Map(); return {getItem:k=>m.get(k),setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)}; };
const state = (saveSlot = 'slot_A') => ({saveSlot, sceneId:'lot1', game:{inGame:true, activeSim:{id:'10101', name:'A', funds:500}, contacts:[{id:'20202',name:'B',isAcquaintance:true}]}, settings:{bankTransfersEnabled:true}, bank:{transactions:[]}, events:[]});
function appHarness(snapshot, store=memory()) {
  const handlers={}, elements={}, calls=[], notices=[], intervals=[], bridge = {
    hasHost:true, apiGet:async () => snapshot, apiPost:async (p,b) => { calls.push([p,b]); return {ok:true}; },
    setSaveSlot(){}, onHostMessage(){}, syncHitRects(){}, scheduleHitRectsSync(){}
  };
  const makeEl = () => ({innerHTML:'',value:'',classList:{add(){},remove(){},contains(){return false;},toggle(){}},style:{setProperty(){}},addEventListener(){},setAttribute(){},getAttribute(){return null;}});
  const doc = {documentElement:makeEl(),body:makeEl(),activeElement:null,
    getElementById:id=>elements[id] || (elements[id]=makeEl()),
    addEventListener:(type,fn)=>{(handlers[type]||=[]).push(fn);}, querySelectorAll:()=>[]};
  const ctx=vm.createContext({window:null, console, document:doc, URL, URLSearchParams, crypto, localStorage:store,
    setTimeout:()=>1,clearTimeout(){},setInterval:(fn,n)=>{intervals.push([n,fn]);return 1;},clearInterval(){},
    addEventListener(){},location:{reload(){ctx.reloaded=true;}},SimPulseBridge:bridge});
  ctx.window=ctx;
  for (const f of ['session','icons','phone_apps','world_ui','app'])
    vm.runInContext(fs.readFileSync(path.join(root,f+'.js'),'utf8'),ctx,{filename:f});
  const app=ctx.__SimPulseApp;
  app.showToast=(title,msg)=>notices.push([title,msg]); app.renderPhone=()=>{}; app.renderSettingsPanel=()=>{};
  app.renderCameraViewfinder=()=>{}; app.showIsland=()=>{};
  function dispatch(type,target) {
    return Promise.all((handlers[type]||[]).map(h=>h({target,stopPropagation(){}})));
  }
  async function click(act) {
    const btn = {getAttribute: k => k === 'data-act' ? act : null};
    await dispatch('click',{closest:()=>btn});
  }
  return {app,ctx,bridge,calls,elements,notices,intervals,click,dispatch,doc};
}
const tick=()=>new Promise(r=>setImmediate(r));
test('uncertain transfer blocks double-click; reload and reconcile use the identical ID',async()=>{
  const snap=state(), store=memory(), h=appHarness(snap,store); await tick();
  h.doc.getElementById('bank-recipient').value='20202'; h.doc.getElementById('bank-amount').value='125';
  let sent;
  h.bridge.apiPost=async(p,b)=>{if(p==='/api/bank/transfer') {sent=b;throw Error('offline');}return {ok:true};};
  await h.click('bank-send'); assert.ok(sent.transferId); assert.equal(h.app.ui.bankIntent.transferId,sent.transferId);
  let repeats=0;h.bridge.apiPost=async()=>{repeats++;}; await h.click('bank-send'); assert.equal(repeats,0);
  const reopened=appHarness(snap,store); await tick(); assert.equal(reopened.app.ui.bankIntent.transferId,sent.transferId);
  let retried; reopened.bridge.apiPost=async(p,b)=>{retried=b;return {ok:true,duplicate:true};};
  reopened.bridge.apiGet=async p=>p.startsWith('/api/bank/status') ? {ok:true,status:'not_found',transferId:sent.transferId} : snap;
  await reopened.click('bank-reconcile'); assert.equal(retried,undefined); assert.equal(reopened.app.ui.bankIntent.notFound,true);
  await reopened.click('bank-retry-same'); assert.equal(retried.transferId,sent.transferId);assert.equal(reopened.app.ui.bankIntent,null);
});
test('new scope excludes drafts, and return to old scope restores them',async()=>{
  const store=memory(), s=state(),h=appHarness(s,store); await tick();
  await h.dispatch('input',{id:'chat-input',style:{},value:'мой черновик',getAttribute:()=> 'dm_22'});
  const other=appHarness(state('slot_B'),store); const same=appHarness(state('slot_A'),store);await tick();
  assert.equal(other.app.ui.chatDrafts.dm_22,undefined); assert.equal(same.app.ui.chatDrafts.dm_22,'мой черновик');
  s.saveSlot='slot_B'; await h.app.refreshState(); assert.equal(h.ctx.reloaded,true);
});
test('failed capture does not POST or claim success; history needs explicit confirmation',async()=>{
  const h=appHarness(state());await tick();h.app.ui.cameraViewfinder=true;h.bridge.requestCapture=async()=>null;
  h.ctx.SimPulseWorldUI.computeViewfinderFrame=()=>({rx:0,ry:0,rw:1,rh:1});
  await h.click('cam-shutter');assert.equal(h.calls.some(([p])=>p==='/api/photos/capture'),false);
  assert.match(h.notices.at(-1)[1],/не сохранено/i);assert.equal(h.app.ui.cameraCapturing,false);
  await h.click('clear-history'); await h.click('clear-history-cancel'); await h.click('clear-history-confirm');
  assert.equal(h.calls.some(([p])=>p==='/api/history/clear'),false);
  await h.click('clear-history');await h.click('clear-history-confirm');
  assert.equal(h.calls.filter(([p])=>p==='/api/history/clear').length,1);
});
test('timer uses deadline; provider key retention is confined to exact old configuration',async()=>{
  const h=appHarness(state()); await tick();const S=h.ctx.SimPulseSession;
  assert.equal(S.remaining({active:true,endsAt:300,remainingSec:999},299200),1);
  assert.equal(S.remaining({active:true,endsAt:300,remainingSec:999},301000),0);
  const old={provider:'custom',baseUrl:'https://one.invalid/v1'};
  const bk='http://127.0.0.1:41938'; const next={...old,backendUrl:bk};
  assert.equal(S.keyForConfig(old,next,'',bk),'__KEEP__');
  for(const diff of [{baseUrl:'https://two.invalid/v1'},{baseUrl:'https://one.invalid/v2'},{provider:'openai'},{backendUrl:'http://127.0.0.1:1234'}])
    assert.equal(S.keyForConfig(old,{...next,...diff},'',bk),'');
});
test('no native heartbeat before successful refresh or after bridge goes offline',async()=>{
  const h=appHarness(state());await tick();const heart=h.intervals.find(([n])=>n===2000)[1];
  await heart();assert.equal(h.calls.filter(([p])=>p.endsWith('heartbeat')).length,1);
  h.bridge.apiGet=async()=>{throw Error('offline');};await h.app.refreshState();await heart();
  assert.equal(h.calls.filter(([p])=>p.endsWith('heartbeat')).length,1);
});

test('external QA toolbar drives settings, bank and a slow DM under same-origin CSP',async()=>{
  const snap = state(); snap.preview = true;
  const h=appHarness(snap); await tick();
  const c=h.ctx, html=fs.readFileSync(path.join(root,'../index.html'),'utf8');
  assert.match(html, /script-src 'self';/); assert.equal(h.app.ui.bridgeMode,'preview');
  const source=fs.readFileSync(path.join(root,'../../tools/preview_server.js'),'utf8');
  assert.match(source, /<script src="\/qa.js">/);
  let onload; c.addEventListener=(e,cb)=>{if(e==='load') onload=cb;};
  let cfg; c.fetch=async (url,opt)=>{assert.equal(url,'/api/qa/config');cfg=JSON.parse(opt.body);return {json:async()=>({ok:true})};};
  vm.runInContext(fs.readFileSync(path.join(root,'../../tools/preview_qa.js'),'utf8'),c); onload();
  const ev={stopPropagation(){}}; h.app.togglePhone=yes=>{h.app.ui.phoneOpen=yes;};
  await h.elements['qa-open-settings'].onclick(ev);assert.equal(h.app.ui.settingsOpen,true);
  await h.elements['qa-open-bank'].onclick(ev);assert.equal(h.app.currentPhoneRoute().screen,'bank');
  await h.elements['qa-open-slow-dm'].onclick(ev);assert.equal(cfg.aiDelayMs,1800);
  assert.equal(h.app.currentPhoneRoute().screen,'thread');
  assert.equal(h.app.currentPhoneRoute().threadId,'dm_20202');
});

test('canonical and legacy bubbles render text; destructive and bank controls are explicit',async()=>{
  const snap=state(), h=appHarness(snap); await tick();const seen=[];
  h.app.upsertSpeechBubble=b=>seen.push(b.text);
  const bubble={simId:'20202',simName:'B',text:'реплика'};
  snap.events=[{type:'autonomous_bubble',payload:{bubble}},{type:'lot_bubble',payload:bubble}];
  await h.app.refreshState();assert.deepEqual(seen,['реплика','реплика']);
  h.app.ui.bankTab='transfer';snap.settings.bankTransfersEnabled=false;await h.app.refreshState();
  assert.doesNotMatch(h.ctx.SimPulsePhoneApps.renderBank(h.app),/id="bank-send-btn"/);
  const prior=h.app.state.settings;h.app.state.settings={...prior, bankTransfersEnabled:true};
  assert.match(h.ctx.SimPulsePhoneApps.renderBank(h.app),/id="bank-send-btn"/);
});
test('actor or scene switch discards previous view before it can merge callbacks',async()=>{
  const snap=state(), h=appHarness(snap);await tick();
  snap.game={...snap.game,activeSim:{id:'30303',name:'C',funds:200}};
  await h.app.refreshState();assert.equal(h.ctx.reloaded,true);
});
test('home has only five entry points; complete mood, SVG actions and no trailing separator',async()=>{
  const snap=state(), h=appHarness(snap);await tick(); const P=h.ctx.SimPulsePhoneApps;
  const matches=[...P.renderHome(h.app).matchAll(/data-app="([^"]+)"/g)].map(x=>x[1]);
  assert.deepEqual(matches,['messages','contacts','feed','camera','settings']);
  snap.game.contacts[0].mood='Вдохновение';snap.threads={dm_20202:{id:'dm_20202',title:'B',participants:snap.game.contacts,messages:[{id:'m1',text:'ок',senderId:'20202',timeLabel:'19:00'}],unread:2}};await h.app.refreshState();
  const thread=P.renderChatThread(h.app,'dm_20202'),list=P.renderMessagesInbox(h.app);
  assert.match(thread,/Вдохновение/);assert.match(thread,/data-sheet="attach"[^>]*><svg/);assert.match(thread,/data-act="bank-open-for-sim"[^>]*><svg/);
  assert.doesNotMatch(thread,/Тест ошибки|Локальная реплика|В сети ·| · <\/div>/);
  assert.match(list,/inbox-avatar/);assert.match(list,/<time>19:00<\/time>/);assert.match(list,/Непрочитанных: 2/);
  assert.doesNotMatch(list,/Локальная переписка/);
  h.app.state.photos=[{id:'p1',title:'A < B',lotName:'<дом>',dateLabel:''}];h.app.ui.selectedPhotoId='p1';
  const photo=P.renderPhotos(h.app);assert.match(photo,/A &lt; B/);assert.match(photo,/&lt;дом&gt;/);assert.doesNotMatch(photo,/<дом>|&lt;дом&gt; · <\/div>/);
});
test('delta uses versions, retains omitted lists and honors explicit clears',async()=>{
  const snap=state(), h=appHarness(snap);snap.stateVersion='s1';snap.feedVersion='f1';snap.photos=[{id:1}];
  snap.threads={existing:{id:'existing',messages:[]}};snap.socialPosts=[{id:2}];await tick();await h.app.refreshState();
  let query='';h.bridge.apiGet=async p=>{query=p;return {game:snap.game,saveSlot:snap.saveSlot,sceneId:snap.sceneId,stateVersion:'s2',feedVersion:'f2',socialPosts:[]}};
  await h.app.refreshState();assert.match(query,/since=s1/);assert.match(query,/sinceFeed=f1/);
  assert.equal(h.app.state.photos[0].id,1);assert.ok(h.app.state.threads.existing);assert.equal(h.app.state.socialPosts.length,0);
});
test('known terminal AI failure keeps draft and no NPC reply; explicit retry alone gets new ID',async()=>{
  const snap=state(), store=memory(), h=appHarness(snap,store);await tick(); let ids=[];
  const fail={ok:false,mode:'error',code:'ai_unavailable',error:'Провайдер недоступен',text:'',retryable:true};
  h.bridge.apiPost=async(p,b)=>{if(p==='/api/chat/send'){ids.push(b.turnId); return fail;}return {ok:true};};
  await h.app.sendChat('dm_20202',{text:'Привет'});assert.equal(h.app.ui.chatDrafts.dm_20202,'Привет');
  assert.equal(h.app.state.threads.dm_20202.messages.length,0);assert.equal(h.app.ui.chatPending.dm_20202[0].errorText,fail.error);
  const reopened=appHarness(snap,store);await tick();assert.equal(reopened.app.ui.chatDrafts.dm_20202,'Привет');
  reopened.bridge.apiPost=h.bridge.apiPost;await reopened.app.sendChat('dm_20202',{retryMsgId:reopened.app.ui.chatPending.dm_20202[0].id});
  assert.equal(ids.length,2);assert.notEqual(ids[0],ids[1]);
  reopened.bridge.apiPost=async(p,b)=>{if(p==='/api/chat/send'){ids.push(b.turnId);throw Error('offline');}return {ok:true};};
  await reopened.app.sendChat('dm_20202',{text:'следующее'});
  await reopened.app.sendChat('dm_20202',{text:'следующее'});assert.equal(ids[2],ids[3]);
});
test('streamed draft is escaped, private-only, and never written in the persistent draft or conversation',async()=>{
  const snap=state(), store=memory(),h=appHarness(snap,store);await tick();let finish;
  await h.click('stream-toggle');assert.equal(h.app.ui.streamEnabled,true);
  h.bridge.apiPost=async(p,b)=>p==='/api/chat/send' ? new Promise(r=>{finish=r;assert.equal(b.stream,true);}) : {ok:true};
  const request=h.app.sendChat('dm_20202',{text:'привет'});await tick();
  h.bridge.apiGet=async()=>({ok:true,status:'streaming',text:'Первая <часть>'});
  const poll=h.intervals.find(([n])=>n===450)[1];await poll();
  assert.match(h.ctx.SimPulsePhoneApps.renderChatMessagesHtml(h.app,'dm_20202'),/Первая &lt;часть&gt;/);
  assert.doesNotMatch(store.getItem('simpulse.v2.slot_A.drafts:10101'),/Первая/);
  finish({ok:false,mode:'error',code:'ai_timeout',error:'Ответ не получен'});await request;
  assert.equal(h.app.ui.streamDrafts.dm_20202,undefined);
  assert.equal(h.app.state.threads.dm_20202.messages.length,0);
  h.app.state.threads.g={id:'g',title:'Группа',participants:[],isGroup:true,messages:[]};
  let groupStream;h.bridge.apiPost=async(p,b)=>{if(p==='/api/chat/send')groupStream=b.stream;return {ok:false,error:'пауза'};};
  await h.app.sendChat('g',{text:'раз'});assert.equal(groupStream,false);
});
