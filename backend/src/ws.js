// Zero-dependency RFC 6455 WebSocket Hub for SimPulse live City Feed & Co-op Rooms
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
    this.clients = new Set();
  }

  attach(httpServer) {
    httpServer.on('upgrade', (req, socket) => {
      const key = req.headers['sec-websocket-key'];
      if (!key) {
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

      this.clients.add(socket);
      this._sendSocket(socket, { type: 'welcome', online: this.clients.size, ts: Date.now() });

      socket.on('data', (chunk) => {
        if (!chunk || chunk.length < 2) return;
        const opcode = chunk[0] & 0x0f;
        if (opcode === 0x08) {
          this.clients.delete(socket);
          socket.end();
        } else if (opcode === 0x09) {
          try { socket.write(encodePongFrame()); } catch (e) {}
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

  broadcast(type, payload) {
    const frame = encodeTextFrame(JSON.stringify({ type, payload, ts: Date.now() }));
    for (const sock of this.clients) {
      try {
        if (!sock.destroyed) sock.write(frame);
        else this.clients.delete(sock);
      } catch (e) {
        this.clients.delete(sock);
      }
    }
  }

  onlineCount() {
    return this.clients.size;
  }
}

module.exports = { SimPulseWSHub };
