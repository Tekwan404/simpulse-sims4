'use strict';

// Parse ONE choice of an explicitly requested OpenAI-compatible SSE chat response.
// onText receives a cumulative, provisional plain string, never an action or event.
// Render it as text, discard on error/cancel, and validate the final object separately.
function replyPreview(json, limit) {
  const match = /^\s*\{\s*"reply"\s*:\s*"/.exec(json);
  if (!match) return '';
  let end = match[0].length;
  const start = end;
  let length = 0;
  // Find the longest complete prefix of the first top-level JSON string. Decode
  // with JSON.parse, not a regex unescape, so escapes and chunk boundaries agree.
  while (end < json.length && length < limit) {
    const ch = json[end];
    if (ch === '"' || ch.charCodeAt(0) < 32) break;
    if (ch === '\\') {
      const esc = json[end + 1];
      if (esc === 'u' && /^[a-f\d]{4}$/i.test(json.slice(end + 2, end + 6))) end += 6;
      else if (esc && '"\\/bfnrt'.includes(esc)) end += 2;
      else break;
    } else {
      end += 1;
    }
    length++;
  }
  const value = JSON.parse('"' + json.slice(start, end) + '"');
  // A pair can be split even when each individual JSON escape is complete.
  return value.replace(/[\uD800-\uDBFF]$/, '');
}

const MAX_TOTAL = 512 * 1024, MAX_EVENT = 64 * 1024, MAX_JSON = 32768, MAX_PREVIEW = 460;
function bounded(value, max) {
  return Number.isSafeInteger(value) && value > 0 ? Math.min(value, max) : max;
}
function abortError() {
  const e = new Error('Chat stream aborted'); e.name = 'AbortError'; return e;
}

async function readReplyStream(response, {signal, onText, maxTotalBytes, maxEventChars, maxJsonChars, maxReplyChars} = {}) {
  const body = response?.body;
  if (!body?.getReader) throw new Error('Chat stream body unavailable');
  const reader = body.getReader();
  const totalCap = bounded(maxTotalBytes, MAX_TOTAL), eventCap = bounded(maxEventChars, MAX_EVENT);
  const jsonCap = bounded(maxJsonChars, MAX_JSON), previewCap = bounded(maxReplyChars, MAX_PREVIEW);
  const decoder = new TextDecoder('utf-8', {fatal:true});
  let bytes = 0, pending = '', eventLines = [], eventChars = 0, text = '', model = null, usage = null;
  let finishReason = null, done = false, prev = '', skipLF = false, cancelled = false;
  const cancel = () => {
    if (!cancelled) {
      cancelled = true;
      // Do not wait on a remote peer to acknowledge cancellation.
      reader.cancel().catch(() => {});
    }
  };
  function dispatch() {
    if (signal?.aborted) throw abortError();
    if (!eventLines.length) { eventChars = 0; return; }
    const data = eventLines.join('\n');
    eventLines = []; eventChars = 0;
    if (data === '[DONE]') { done = true; return; }
    let packet;
    try { packet = JSON.parse(data); } catch { throw new Error('Malformed chat SSE event'); }
    if (!packet || typeof packet !== 'object' || packet.error || !Array.isArray(packet.choices))
      throw new Error('Invalid chat SSE envelope');
    if (typeof packet.model === 'string') model = packet.model.slice(0, 256);
    if (packet.usage && typeof packet.usage === 'object') usage = packet.usage;
    for (const choice of packet.choices) {
      if (!choice || (choice.index != null && choice.index !== 0)) continue;
      const delta = choice.delta;
      if (!delta || typeof delta !== 'object' || delta.tool_calls || delta.function_call || delta.refusal)
        throw new Error('Unsupported chat delta');
      if (delta.content != null && typeof delta.content !== 'string') throw new Error('Invalid chat content');
      if (delta.content) {
        if (finishReason || text.length + delta.content.length > jsonCap) throw new Error('Unexpected or oversized chat content');
        text += delta.content;
        if (typeof onText === 'function' && prev.length < previewCap) {
          const preview = replyPreview(text, previewCap);
          if (preview && preview !== prev) { prev = preview; onText(preview); }
        }
      }
      if (choice.finish_reason != null) {
        if (choice.finish_reason !== 'stop') throw new Error('Incomplete chat stream');
        finishReason = choice.finish_reason;
      }
    }
  }
  function line(s) {
    if (s.length > eventCap) throw new Error('Oversized chat SSE line');
    if (!s) { dispatch(); return; }
    if (s === 'data' || s.startsWith('data:')) {
      const value = (s === 'data' ? '' : s.slice(5)).replace(/^ /, '');
      eventChars += value.length + 1;
      if (eventChars > eventCap) throw new Error('Oversized chat SSE event');
      eventLines.push(value);
    }
  }
  function consume(chunk) {
    if (skipLF && chunk.length) {
      if (chunk[0] === '\n') chunk = chunk.slice(1);
      skipLF = false;
    }
    let start = 0;
    for (let i=0; i<chunk.length && !done; i++) {
      if (chunk[i] !== '\r' && chunk[i] !== '\n') continue;
      line(pending + chunk.slice(start, i));
      pending = '';
      if (chunk[i] === '\r') {
        if (chunk[i+1] === '\n') i++;
        else if (i+1 === chunk.length) skipLF = true;
      }
      start = i+1;
    }
    if (!done) pending += chunk.slice(start);
    if (!done && pending.length > eventCap) throw new Error('Oversized chat SSE line');
  }
  try {
    if (signal?.aborted) throw abortError();
    if (response.ok === false || !/^text\/event-stream(?:\s*;|$)/i.test(response.headers?.get('content-type') || ''))
      throw new Error('Expected successful chat SSE response');
    signal?.addEventListener('abort', cancel, {once:true});
    while (!done) {
      const part = await reader.read();
      if (signal?.aborted) throw abortError();
      if (part.done) {
        consume(decoder.decode());
        // EOF is not an implicit event delimiter. Require a framed [DONE].
        if (!done) throw new Error('Chat stream ended prematurely');
        break;
      }
      bytes += part.value.byteLength;
      if (bytes > totalCap) throw new Error('Oversized chat stream');
      consume(decoder.decode(part.value, {stream:true}));
    }
    if (signal?.aborted) throw abortError();
    if (!finishReason) throw new Error('Chat stream missing stop reason');
    let obj;
    try { obj = JSON.parse(text); } catch { throw new Error('Invalid final chat JSON'); }
    if (typeof obj?.reply !== 'string' || (prev && !obj.reply.startsWith(prev)))
      throw new Error('Inconsistent final chat reply');
    return {text, model, usage, finishReason};
  } finally {
    signal?.removeEventListener('abort', cancel);
    cancel();
    reader.releaseLock();
  }
}
module.exports = {readReplyStream};
