'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {readReplyStream} = require('./src/reply_stream.js');
const enc = new TextEncoder();
const delta = (content, stop = null) => ({model:'fixture', choices:[{index:0, delta:{content}, finish_reason:stop}]});
const frame = packet => 'data: ' + JSON.stringify(packet) + '\n\n';
const final = frame(delta('', 'stop')) + frame({choices:[],usage:{total_tokens:12}}) + 'data: [DONE]\n\n';
function response(chunks, cancel) {
  let index = 0;
  return new Response(new ReadableStream({
    pull(c) { if (index === chunks.length) c.close(); else { const value = chunks[index++]; c.enqueue(typeof value === 'string' ? enc.encode(value) : value); } },
    cancel
  }), {headers:{'Content-Type':'text/event-stream; charset=utf-8'}});
}

test('real UTF-8 SSE events: previews show only reply; metadata/actions available only at final', async () => {
  const segments = ['{"rep', 'ly":"Да', ', ', '\\uD83C', '\\uDF3B', '\\', '"нет\\"', '","action":"hug","friendshipDelta":2}'];
  const wire = enc.encode((': queued\n\n' + segments.map(x => frame(delta(x))).join('') + final).replaceAll('\n', '\r\n'));
  const got = [];
  const result = await readReplyStream(response(Array.from(wire, b => Uint8Array.of(b))), {onText: text => got.push(text)});
  assert.deepEqual(result, {text:segments.join(''), model:'fixture', usage:{total_tokens:12}, finishReason:'stop'});
  assert.deepEqual(got, ['Да','Да, ','Да, 🌻','Да, 🌻"нет"']);
  assert.equal(JSON.parse(result.text).action, 'hug');
});

test('out-of-order fields never expose action, details or nested reply; final object preserved', async () => {
  const text = '{"action":"hug","nested":{"reply":"private"},"reply":"visible"}', seen=[];
  const result = await readReplyStream(response([frame(delta(text)) + final]),{onText:x=>seen.push(x)});
  assert.deepEqual(seen,[]); assert.equal(result.text,text);
});

test('abort a hanging read, clean up source stream and lock; no synthetic reply', async () => {
  const ctrl = new AbortController(); let cancelled = 0, preview = 0;
  const r = new Response(new ReadableStream({cancel(){ cancelled++; }}),{headers:{'content-type':'text/event-stream'}});
  const pending = readReplyStream(r,{signal:ctrl.signal,onText(){preview++;}});
  ctrl.abort();
  await assert.rejects(pending, {name:'AbortError'});
  assert.equal(cancelled,1); assert.equal(r.body.locked,false); assert.equal(preview,0);
});

test('stop on malformed envelopes, partial JSON, error, unexpected tool output or truncated wire', async () => {
  const bad = ['data: not json\n\n', frame({error:{message:'do not echo this'}}),
    frame({choices:[{delta:{tool_calls:[{function:{name:'placeholder'}}]}}]}),
    frame(delta('{"reply":')) + final, frame(delta('{"reply":"hi"}', 'length')) + 'data: [DONE]\n\n',
    frame(delta('{"reply":"hi"}','stop')), frame(delta('{"reply":"hi"}'))+'data: [DONE]\n\n',
    frame(delta('{"reply":"old"'))+frame(delta(',"reply":"replacement"}'))+final];
  for (const wire of bad) await assert.rejects(readReplyStream(response([wire]),{onText(){}}),
    e => !e.message.includes('do not echo') && e instanceof Error);
});

test('cap an oversized chunk, line, multi-line event, reply payload and rendering', async () => {
  await assert.rejects(readReplyStream(response([new Uint8Array(512*1024+1)])), /Oversized chat stream/);
  await assert.rejects(readReplyStream(response(['z'.repeat(65537)])), /Oversized chat SSE line/);
  await assert.rejects(readReplyStream(response([('data: '+ 'z'.repeat(25000) +'\n').repeat(3)])), /Oversized chat SSE event/);
  await assert.rejects(readReplyStream(response([frame(delta('x'.repeat(32769)))])), /oversized chat content/);
  const seen=[];
  const result = await readReplyStream(response([frame(delta('{"reply":"123456789"}'))+final]),{onText:x=>seen.push(x),maxReplyChars:3});
  assert.deepEqual(seen,['123']); assert.equal(JSON.parse(result.text).reply,'123456789');
});

test('supports CR line endings, multi-line data and ignores provider reasoning fields', async () => {
  const first = 'data: {"choices":[\rdata: {"index":0,"delta":{"reasoning_content":"private"}}]}\r\r';
  const seen = []; await readReplyStream(response([first, frame(delta('{"reply":"hi"}'))+final]),{onText:x=>seen.push(x)});
  assert.deepEqual(seen,['hi']);
});

test('rejects non-SSE and unsupported server content without creating preview', async () => {
  const r = new Response('do not echo',{headers:{'content-type':'text/plain'}});
  await assert.rejects(readReplyStream(r,{onText(){assert.fail();}}), /Expected successful chat SSE response/);
});

test('preview is delivered while stream is open, final is only available after validated stop marker', async () => {
  let ctrl, observed; const seen = new Promise(resolve => {observed=resolve;});
  const r = new Response(new ReadableStream({start(c){ctrl=c;}}),{headers:{'content-type':'text/event-stream'}});
  const pending = readReplyStream(r,{onText:observed});
  ctrl.enqueue(enc.encode(frame(delta('{"reply":"hey'))));
  assert.equal(await seen,'hey');
  ctrl.enqueue(enc.encode(frame(delta('","action":"none"}'))+final)); ctrl.close();
  assert.equal(JSON.parse((await pending).text).action,'none');
});
