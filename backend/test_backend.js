// End-to-end automated test suite for SimPulse Backend (SQLite + OpenAI-compat AI + personal feed + WebSocket)
'use strict';

const assert = require('assert');
const http = require('http');
const net = require('net');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const os = require('os');
const {SimPulseDB} = require('./src/db');
const { DatabaseSync } = require('node:sqlite');
const token = crypto.randomBytes(32).toString('hex');
const { createServer } = require('./src/server');

async function startMockLLM(port) {
  const srv = http.createServer((req, res) => {
    let raw = '';
    req.on('data', c => raw += c);
    req.on('end', async () => {
      const body = JSON.parse(raw || '{}');
      const lastMsg = (body.messages && body.messages[body.messages.length - 1] && body.messages[body.messages.length - 1].content) || '';
      const sysMsg = (body.messages && body.messages[0] && body.messages[0].content) || '';
      let content = JSON.stringify({
        reply: 'Привет от реального AI-движка SimPulse! Отличная идея сыграть в шахматы.',
        emotion: 'happy',
        friendshipDelta: 6,
        romanceDelta: 4,
        action: 'hug',
        newFact: 'Любит играть в шахматы в парке',
        promise: 'Сыграть партию в шахматы завтра вечером',
        followUps: ['Сыграем партию?', 'Пойдём за кофе'],
      });
      if(srv.holdReactions && sysMsg.includes('публичный комментарий')) await srv.holdReactions;
      if(srv.rejectText && lastMsg.includes(srv.rejectText))content='invalid test response';
      else if(sysMsg.includes('Только JSON {"text"'))content=JSON.stringify({text:'Сходим в парк?'});
      else if (sysMsg.includes('одним словом')) content='Готов';
      else if (sysMsg.includes('innerThought')) {
        content = JSON.stringify({
          innerThought: '«Какой приятный вечер в Виллоу Крик!»',
          contextSummary: 'Отличное настроение для беседы.',
          topics: ['Парк', 'Кофе', 'Выходные'],
        });
      } else if (sysMsg.includes('"choices"')) {
        content = JSON.stringify({
          title: 'Огни набережной',
          proposal:'Елена предлагает заглянуть в новую кофейню у реки.',location:'Парк',
          choices:[{label:'Пойти сейчас',effectType:'start_chat',friendshipDelta:0},{label:'Запланировать',effectType:'create_promise',promiseTitle:'Посетить кофейню',friendshipDelta:0},{label:'В другой раз',effectType:'decline',friendshipDelta:0}],
        });
      } else if (sysMsg.includes('relationshipSummary')) {
        content = JSON.stringify({
          eventIds: JSON.parse(lastMsg.slice(lastMsg.indexOf('\n')+1)).events.slice(0,2).map(e=>e.id),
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
      if(srv.failOnSpeaker && body.messages?.some(m=>m.content?.includes('"name":"'+srv.failOnSpeaker+'"'))) content='invalid test response';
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

function connectWS(port,scope='slot-1') {
  return new Promise((resolve,reject)=>{
    const sock=net.connect(port,'127.0.0.1',()=>sock.write([
      'GET /ws HTTP/1.1','Host: 127.0.0.1:'+port,'Upgrade: websocket','Connection: Upgrade',
      'Sec-WebSocket-Key: '+crypto.randomBytes(16).toString('base64'),'Sec-WebSocket-Version: 13',
      'Authorization: Bearer '+token,'X-SimPulse-Save: '+scope,'',''].join('\r\n')));
    const received=[];let pending=Buffer.alloc(0),upgraded=false;
    const timeout=setTimeout(()=>{sock.destroy();reject(new Error('WebSocket handshake timeout'));},2500);
    sock.on('data',chunk=>{
      pending=Buffer.concat([pending,chunk]);
      if(!upgraded){
        const end=pending.indexOf('\r\n\r\n'); if(end<0)return;
        if(!pending.subarray(0,end).toString().startsWith('HTTP/1.1 101 ')){clearTimeout(timeout);sock.destroy();reject(new Error('WebSocket handshake failed'));return;}
        upgraded=true;pending=pending.subarray(end+4); clearTimeout(timeout);resolve({sock,received});
      }
      while(pending.length>=2){
        let size=pending[1]&127, offset=2;
        if(size===126){if(pending.length<4)return;size=pending.readUInt16BE(2);offset=4;}
        else if(size===127){if(pending.length<10)return;size=Number(pending.readBigUInt64BE(2));offset=10;}
        if(pending.length<offset+size)return;
        if((pending[0]&15)===1) received.push(JSON.parse(pending.subarray(offset,offset+size).toString()));
        pending=pending.subarray(offset+size);
      }
    });
    sock.on('error',e=>{clearTimeout(timeout);reject(e);});
  });
}

async function main(){
  const scratch=fs.mkdtempSync(path.join(os.tmpdir(),'simpulse-test-'));
  const testDb=path.join(scratch,'config.sqlite');
  let backend=null,mockLLM=null;
  const sockets=[];let releaseReaction;
  try {
  mockLLM=await startMockLLM(0);
  const mockPort=mockLLM.address().port;
  backend=createServer({port:0,dbPath:testDb,legacyDbPath:path.join(scratch,'none'),sessionToken:token});
  const {port:apiPort}=await backend.start();
  const base='http://127.0.0.1:'+apiPort;
  const reqJson=async(p,body,scope='slot-1',serverBase=base)=>{
    const res=await fetch(serverBase+p,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','Authorization':'Bearer '+token,'X-SimPulse-Save':scope},body:body?JSON.stringify(body):undefined});
    return res.json();
  };
  if(process.argv.includes('--failure-canary')) assert.fail('Intentional failure canary');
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
    for(const k of ['apiKey','apiKeyMasked']) assert(!Object.hasOwn(cfgRes.config,k));
    const cfgGet=(await reqJson('/api/config')).config;
    assert(cfgGet.hasApiKey && !Object.hasOwn(cfgGet,'apiKey') && !Object.hasOwn(cfgGet,'apiKeyMasked'));
    assert.strictEqual(h1.release,'1.0.13-audit');assert.strictEqual(h1.version,h1.release);assert(!Object.hasOwn(h1,'wsOnline'));
    const fresh=await reqJson('/api/feed');assert.deepStrictEqual([fresh.posts,fresh.trends,fresh.notifications],[[],[],[]]);

    const testRes = await reqJson('/api/config/test', {});
    assert.strictEqual(testRes.ok, true);
    assert.strictEqual(testRes.mode, 'ai');

    // 3) AI Chat + Diary persistence
    const chatRes = await reqJson('/api/ai/chat', {
      participants: [{ id: 'sim_1', name: 'Елена Соколова', mood: 'Счастье', friendship: 75, ageKey:'ADULT' }],
      activeSim: { id:'active-a', name: 'Sofia Ervin',ageKey:'ADULT' },
      lotName: 'Виллоу Крик · Парк',
      gameTime: 'Вс 20:10',
      text: 'Запомни: По субботам играю в шахматы', turnId:'first-turn',
    });
    assert.strictEqual(chatRes.ok, true,JSON.stringify(chatRes));
    assert.strictEqual(chatRes.mode, 'ai');
    assert(chatRes.text.includes('SimPulse'));

    // 4) AI On-lot Say
    const lotRes = await reqJson('/api/ai/lot', {
      targets: [{ id: 'sim_1', name: 'Елена Соколова', mood: 'Счастье', gender: 'female', age: 'Молодой', relBits: ['Друзья'] }],
      activeSim: { id:'active-a', name: 'Sofia Ervin',ageKey:'ADULT' },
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
      activeSim: { id:'active-a', name: 'Sofia Ervin',ageKey:'ADULT' },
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

    assert.strictEqual((await reqJson('/api/promises?simId=sim_1&actorSimId=active-a')).promises.length,0,'Private model text cannot create a promise by itself');
    const createdPromise=await reqJson('/api/promises/create',{simId:'sim_1',simName:'Елена',actorSimId:'active-a',title:'Прийти в гости'});
    assert(createdPromise.promise.id);
    const prmList = await reqJson('/api/promises?simId=sim_1&actorSimId=active-a');
    assert(prmList.promises.length >= 1, 'Promise should be auto-extracted');
    const prmUpd = await reqJson('/api/promises/status', { promiseId: prmList.promises[0].id, status: 'kept' });
    assert.strictEqual(prmUpd.promise.status, 'kept');

    const rmrList = await reqJson('/api/rumors');
    assert(rmrList.rumors.length <= 1, 'Private chat or lot labels must not seed public rumors');

    const memWithSecret = await reqJson('/api/memory?simId=sim_1');
    assert(memWithSecret.memory.goal && memWithSecret.memory.secret, 'Sim persona goal & secret must be seeded');

    // Verify auto-extracted fact & semantic recall + world notes sync
    const recallRes = await reqJson('/api/memory/recall?simId=sim_1&actorSimId=active-a&q=' + encodeURIComponent('шахматы'));
    assert(recallRes.recall.facts.some(f => f.text.includes('шахматы')), 'Auto-extracted fact must be recalled');
    const noteRes = await reqJson('/api/notes/save', { scope: 'world', text: 'Виллоу Крик славится вечерними турнирами.' });
    assert(noteRes.notes.world.includes('Виллоу Крик'), 'World note must persist in SQLite');

    // Verify Diary contains BOTH 'phone' and 'lot'
    const diaryRes = await reqJson('/api/diary?simId=sim_1&actorSimId=active-a');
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
      activeSim: { id:'active-a', name: 'Sofia Ervin',ageKey:'ADULT' },
    });
    assert.strictEqual(relRes.ok, true);
    assert.strictEqual(relRes.memory.mode, 'ai');
    assert(relRes.memory.turningPoints.length >= 1, 'Should generate turning points');
    assert(!relRes.memory.facts.some(f=>f.text==='Любит кофе у фонтана'), 'Uncorroborated summary does not become a durable fact');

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
    const wsClient = await connectWS(apiPort); sockets.push(wsClient.sock);
    const other=await connectWS(apiPort,'slot-2'); sockets.push(other.sock);
    const autoSms = await reqJson('/api/ai/autonomous', { kind: 'sms', actorSim: { id: 'sim_1', name: 'Елена Соколова' }, lotName: 'Парк' });
    assert.strictEqual(autoSms.ok, true);
    const autoPost = await reqJson('/api/ai/autonomous', { kind: 'feed_post', actorSim: { id: 'sim_2', name: 'Марк Громов' }, lotName: 'Виллоу Крик' });
    assert.strictEqual(autoPost.ok, true);
    assert(autoPost.post && autoPost.post.id, 'Autonomous feed_post must persist post');

    mockLLM.holdReactions=new Promise(r=>{releaseReaction=r;});
    const postBody={turnId:'feed-once',authorId:'active-a',author:'Sofia Ervin',lot:'Парк',text:'Живой пост через бэкенд! #ВиллоуКрик',contacts:[{id:'sim_1',name:'Елена Соколова'}]};
    const postRes=await Promise.race([reqJson('/api/feed/post',postBody),new Promise((_,reject)=>{const t=setTimeout(()=>reject(new Error('Post waited for provider')),1500);t.unref();})]);
    assert.strictEqual(postRes.ok, true);
    assert.strictEqual(postRes.reaction.state,'queued');assert.deepStrictEqual(postRes.post.comments,[]);
    const repeated=await reqJson('/api/feed/post',postBody);
    assert.deepStrictEqual(repeated,postRes,'A repeated click reuses both content and background job');
    releaseReaction();mockLLM.holdReactions=null;
    const skip=await reqJson('/api/feed/post',{author:'Sofia Ervin',text:'Нет соседей в контактах'});
    assert.strictEqual(skip.reaction.state,'skipped','No fake neighbor should appear');

    const cmtRes = await reqJson('/api/feed/comment', { postId: autoPost.post.id, author: 'Sofia Ervin', text: 'Отличное фото!' });
    assert.strictEqual(cmtRes.ok, true);
    assert.strictEqual(cmtRes.reaction.state,'queued');
    let feedRes; for(let n=0;n<150;n++){
      feedRes=await reqJson('/api/feed');
      if([cmtRes.reaction.id,postRes.reaction.id].every(id=>feedRes.reactions.some(j=>j.id===id&&j.state==='done'))) break;
      await new Promise(r=>setTimeout(r,12));
    }
    assert(feedRes.posts.find(p=>p.id===postRes.post.id).comments.some(c=>c.author==='Елена Соколова'));
    assert(feedRes.posts.find(p=>p.id===autoPost.post.id).comments.some(c=>c.author==='Марк Громов'));
    const feedDelta=await reqJson('/api/feed?since='+feedRes.feedVersion);
    assert(feedDelta.unchanged && !Object.hasOwn(feedDelta,'posts'));
    const bundle=await reqJson('/api/bundle'), notModified=await reqJson('/api/bundle?since='+bundle.worldVersion);
    assert(!Object.hasOwn(bundle,'rooms') && !Object.hasOwn(bundle.health,'wsOnline'));
    assert(notModified.unchanged && !Object.hasOwn(notModified,'posts'));
    assert.strictEqual((await reqJson('/api/bundle?sinceFeed='+bundle.feedVersion)).feedUnchanged,true);
    assert(Array.isArray(feedRes.trends) && feedRes.trends.length > 0, 'Trends must be computed');
    assert(Array.isArray(feedRes.notifications) && feedRes.notifications.length >= 2, 'Notifications must be logged');

    const likeRes = await reqJson('/api/feed/like', { postId: postRes.post.id });
    assert.strictEqual(likeRes.ok, true);

    for(const [route,body] of [['/api/rooms',null],['/api/rooms/create',{}],['/api/rooms/message',{}]]){
      const disabled=await reqJson(route,body);assert.strictEqual(disabled.ok,false);assert.strictEqual(disabled.error,'Not found');
    }
    assert(wsClient.received.some(m=>m.type==='feed_post'));
    assert(!other.received.some(m=>m.type==='feed_post' || m.type==='feed_comment'),'Feed updates are scoped to a save');
    assert.deepStrictEqual((await reqJson('/api/feed',null,'slot-2')).posts,[]);
    assert.deepStrictEqual((await reqJson('/api/notes',null,'slot-2')).notes,{});
    assert.strictEqual((await reqJson('/api/notes/save',{scope:'world',text:'no world'},'')).ok,false);
    assert.strictEqual((await reqJson('/api/promises/status',{promiseId:createdPromise.promise.id,status:'kept'})).changed,false);
    assert.strictEqual((await reqJson('/api/promises/status',{promiseId:createdPromise.promise.id,status:'not-a-status'})).ok,false);
    const standalone=new SimPulseDB(':memory:');
    try {
      standalone.addDiaryEntry({simIds:['vera'],activeSimId:'a',responderId:'vera',text:'Личный разговор',mode:'ai'});
      for(let i=0;i<100;i++)standalone.addDiaryEntry({simIds:['other'],activeSimId:'n',responderId:'other',text:'Другая запись',mode:'ai'});
      assert.strictEqual(standalone.getDiaryForSim('vera',5,'a')[0].text,'Личный разговор');
      assert.deepStrictEqual(standalone.getDiaryForSim('vera',5,'b'),[]);
      const remembered=standalone.addDiaryEntry({simIds:['vera'],activeSimId:'a',responderId:'vera',text:'уникальная вересковая акварель',mode:'ai'});
      for(let i=0;i<175;i++)standalone.addDiaryEntry({simIds:['vera'],activeSimId:'a',responderId:'vera',text:'Обычное приветствие',mode:'ai'});
      const deep=standalone.recallMemoryForQuery('vera','акварель',6,8,'a');
      assert(deep.diary.some(row=>row.id===remembered.id) && deep.totalDiaryCount===177);
      assert.strictEqual(standalone.addSimFact('vera','Мне нравится акварель','player_preference',2,'a',remembered.id).sourceEventId,remembered.id);
      assert.strictEqual(standalone.addSimFact('vera','Мне нравится акварель','player_preference',2,'b',remembered.id),null);
      assert(!standalone.recallMemoryForQuery('vera','акварель',6,8,'b').diary.length);
      standalone.updateConfig({dailyLimit:10});
      for(let i=0;i<12;i++)standalone.logUsage({endpoint:'offline',mode:'fallback'});
      for(let i=0;i<10;i++)assert(standalone.reserveProviderAttempt({endpoint:'mock',model:'fake'}));
      assert.strictEqual(standalone.reserveProviderAttempt({endpoint:'mock',model:'fake'}),null);
      assert.strictEqual(standalone.getUsageStats().todayFallbacks,12);
      standalone.updateConfig({baseUrl:'https://example.org/v1',apiKey:'fake-test-key'});
      assert.strictEqual(standalone.updateConfig({baseUrl:'https://example.com/v1',apiKey:'__KEEP__'}).hasApiKey,false);
      let count=0;
      for(let i=0;i<65;i++){standalone.addDiaryEntry({simIds:['x'],activeSimId:'u',responderId:'x',mode:'ai'});if(standalone.claimConsolidation('x','u',5))count++;}
      assert.strictEqual(count,13); assert.strictEqual(standalone.claimConsolidation('x','u',5),false);
      standalone.savePairMemory('x','u',{relationshipSummary:'Пара X и U'});
      standalone.savePairMemory('x','u',{lastThoughts:['мысль']});
      assert.strictEqual(standalone.getPairMemory('x','u').relationshipSummary,'Пара X и U');
      assert.deepStrictEqual(standalone.getPairMemory('x','u').lastThoughts,['мысль']);
      const epoch=standalone.getHistoryEpoch(); standalone.clearConversationHistory();
      assert.strictEqual(standalone.savePairMemory('x','u',{relationshipSummary:'Устаревший ответ'},epoch),false);
      assert.strictEqual(standalone.getPairMemory('x','u').relationshipSummary,'');
    } finally {standalone.db.close();}
    const slot='slot-3';
    mockLLM.failOnSpeaker='Неразборчивый сим';
    const batch=await reqJson('/api/ai/lot',{targets:[{id:'x',name:'Вера'},{id:'y',name:'Неразборчивый сим'}],activeSim:{id:'u',name:'Майя'},text:'Пойдём в парк'},slot);
    mockLLM.failOnSpeaker=null;
    assert.strictEqual(batch.ok,false,JSON.stringify(batch));assert.strictEqual(batch.action,'none');assert.strictEqual(batch.friendshipDelta,0);
    assert.deepStrictEqual((await reqJson('/api/diary',null,slot)).entries,[],'No partial diary when a later speaker fails');
    const replayBody={turnId:'duplicate',participants:[{id:'one',name:'Один'}],activeSim:{id:'u',name:'У'},text:'Привет'};
    const [rep1,rep2]=await Promise.all([reqJson('/api/ai/chat',replayBody),reqJson('/api/ai/chat',replayBody)]);
    assert.deepStrictEqual(rep1,rep2); assert.strictEqual((await reqJson('/api/diary?simId=one&actorSimId=u')).entries.length,1);
    assert.strictEqual((await reqJson('/api/history/clear',{})).ok,true);
    assert.deepStrictEqual((await reqJson('/api/diary?simId=one&actorSimId=u')).entries,[]);
    assert.strictEqual((await reqJson('/api/ai/chat',replayBody)).ok,false);

    for(const sock of sockets) sock.destroy();
    await backend.stop();
    backend=createServer({port:0,dbPath:testDb,legacyDbPath:path.join(scratch,'none'),sessionToken:token});
    const {port:reopenedPort}=await backend.start();
    const restarted='http://127.0.0.1:'+reopenedPort;
    assert.strictEqual((await reqJson('/api/notes',null,'slot-1',restarted)).notes.world,'Виллоу Крик славится вечерними турнирами.');
    assert.deepStrictEqual((await reqJson('/api/notes',null,'slot-2',restarted)).notes,{});
    assert.strictEqual((await reqJson('/api/ai/chat',replayBody,'slot-1',restarted)).ok,false);
    assert.strictEqual((await reqJson('/api/config/test',{},'slot-1',restarted)).ok,true);
    const raw=backend.db.db.prepare('SELECT api_key FROM ai_config').get().api_key;
    assert(/^(dpapi|aesgcm):v1:/.test(raw),'Key encrypted at rest; Windows uses CurrentUser DPAPI');
    const old=path.join(scratch,'old.sqlite'),migrated=path.join(scratch,'new-dir','migrated.sqlite');
    const writer=new DatabaseSync(old);
    let migrant;
    try {
      writer.exec("PRAGMA journal_mode=WAL;CREATE TABLE test_receipt(id INTEGER);PRAGMA wal_checkpoint(TRUNCATE);INSERT INTO test_receipt VALUES (42)");
      migrant=createServer({port:0,dbPath:migrated,legacyDbPath:old,sessionToken:token});
      assert.strictEqual(migrant.db.db.prepare('SELECT id FROM test_receipt').get().id,42,'Including committed data from WAL');
      assert.strictEqual(writer.prepare('SELECT id FROM test_receipt').get().id,42,'Original database retained');
    } finally {if(migrant)migrant.db.db.close();writer.close();}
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
    if(releaseReaction)releaseReaction();
    for(const sock of sockets) sock.destroy();
    if(backend?.server.listening) await backend.stop();
    if(mockLLM?.listening) await new Promise(resolve=>mockLLM.close(resolve));
    fs.rmSync(scratch,{recursive:true,force:true});
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
