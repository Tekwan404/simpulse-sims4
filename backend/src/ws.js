// Zero-dependency RFC 6455 WebSocket Hub for SimPulse live City Feed notifications
'use strict';

const crypto = require('crypto');

const WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';

function encodeTextFrame(text) {
  const payload = Buffer.from(text, 'utf8');
  const len = payload.length;
  let header;
  if (len < 126) {
    header = Buffer.alloc(2);
    header[0] = 0x81; // FIN + text opcode
    header[1] = len;
  } else if (len < 65536) {
    header = Buffer.alloc(4);
    header[0] = 0x81;
    header[1] = 126;
    header.writeUInt16BE(len, 2);
  } else {
    header = Buffer.alloc(10);
    header[0] = 0x81;
    header[1] = 127;
    header.writeBigUInt64BE(BigInt(len), 2);
  }
  return Buffer.concat([header, payload]);
}

function encodePongFrame(payload) {
  const buf = payload || Buffer.alloc(0);
  const header = Buffer.alloc(2);
  header[0] = 0x8A; // FIN + pong
  header[1] = Math.min(125, buf.length);
  return Buffer.concat([header, buf.subarray(0, 125)]);
}

class SimPulseWSHub {
  constructor() {
    this.clients = new Map();
  }

  attach(httpServer, authorize) {
    httpServer.on('upgrade', (req, socket) => {
      const world=authorize(req);
      const key=req.headers['sec-websocket-key'];
      if(!world || req.url!=='/ws' || req.headers['sec-websocket-version']!=='13' ||
         String(req.headers.upgrade||'').toLowerCase()!=='websocket' || !key || Buffer.from(key,'base64').length!==16){
        socket.destroy();
        return;
      }
      const accept = crypto.createHash('sha1').update(key + WS_GUID).digest('base64');
      socket.write(
        'HTTP/1.1 101 Switching Protocols\r\n' +
        'Upgrade: websocket\r\n' +
        'Connection: Upgrade\r\n' +
        `Sec-WebSocket-Accept: ${accept}\r\n\r\n`
      );

      this.clients.set(socket,world);
      this._sendSocket(socket,{type:'welcome',ts:Date.now()});

      // Only small control frames are consumed: this is a push-only notifications channel.
      let pending=Buffer.alloc(0);
      socket.on('data',chunk=>{
        pending=Buffer.concat([pending,chunk]);
        while(pending.length>=2){
          const op=pending[0]&15, len=pending[1]&127;
          if(!(pending[0]&128) || (pending[0]&112) || !(pending[1]&128) || ![8,9,10].includes(op) || len>125){socket.destroy();return;}
          if(pending.length<6+len) return;
          const frame=pending.subarray(6,6+len);
          const data=Buffer.alloc(len);
          for(let i=0;i<len;i++) data[i]=frame[i]^pending[2+(i%4)];
          pending=pending.subarray(6+len);
          if(op===8){this.clients.delete(socket);socket.end(Buffer.concat([Buffer.from([0x88,len]),data]));return;}
          if(op===9) socket.write(encodePongFrame(data));
        }
      });
      const cleanup = () => this.clients.delete(socket);
      socket.on('close', cleanup);
      socket.on('error', cleanup);
    });
  }

  _sendSocket(socket, obj) {
    try {
      if (!socket.destroyed) {
        socket.write(encodeTextFrame(JSON.stringify(obj)));
      }
    } catch (e) {
      this.clients.delete(socket);
    }
  }

  broadcast(world, type, payload) {
    const frame = encodeTextFrame(JSON.stringify({ type, payload, ts: Date.now() }));
    for (const [sock,scope] of this.clients) {
      if(scope!==world) continue;
      try {
        if(sock.writableLength>1024*1024){sock.destroy();this.clients.delete(sock);continue;}
        if (!sock.destroyed) sock.write(frame);
        else this.clients.delete(sock);
      } catch (e) {
        this.clients.delete(sock);
      }
    }
  }

  close(){for(const sock of this.clients.keys()) sock.destroy();this.clients.clear();}


}

module.exports = { SimPulseWSHub };
