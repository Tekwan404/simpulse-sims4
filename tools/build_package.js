// Builds SimPulse.package (DBPF 2.1) with custom Interaction Tuning XML + RU/EN STBL
const fs = require('fs');
const path = require('path');

// Unique SimPulse resource IDs (completely independent of any other mod)
const INTERACTION_INSTANCE_HEX = '9A4E7B2C1D8F3E01';
const INTERACTION_INSTANCE_DEC = BigInt('0x' + INTERACTION_INSTANCE_HEX).toString(10);
const STBL_KEY_INTERACTION_NAME = 0xE4A1C301;
const STBL_INST_RU = BigInt('0x12A4E7B2C1D8F301'); // locale 0x12 = Russian
const STBL_INST_EN = BigInt('0x00A4E7B2C1D8F301'); // locale 0x00 = English

const TYPE_INTERACTION = 0xE882D22F;
const TYPE_STBL = 0x220557DA;

const interactionXml = `<?xml version="1.0" encoding="utf-8"?>
<I c="SimPulseOpenMenuInteraction" i="interaction" m="simpulse.interactions" n="simpulse_open_sim_menu" s="${INTERACTION_INSTANCE_DEC}">
  <V n="_saveable" t="disabled" />
  <T n="allow_autonomous">False</T>
  <T n="allow_from_sim_inventory">False</T>
  <T n="allow_user_directed">True</T>
  <T n="can_shoo">False</T>
  <T n="display_name">0x${STBL_KEY_INTERACTION_NAME.toString(16).toUpperCase()}</T>
  <T n="pie_menu_priority">10</T>
  <E n="target_type">OBJECT</E>
  <L n="test_globals">
    <V t="sim_info">
      <U n="sim_info">
        <V n="ages" t="specified">
          <L n="specified">
            <E>CHILD</E>
            <E>TEEN</E>
            <E>YOUNGADULT</E>
            <E>ADULT</E>
            <E>ELDER</E>
          </L>
        </V>
        <E n="who">TargetSim</E>
      </U>
    </V>
  </L>
</I>
`;

function buildStbl(entries) {
  // STBL v5 format
  const encoded = entries.map(([key, text]) => {
    const buf = Buffer.from(text, 'utf8');
    return { key: key >>> 0, buf };
  });
  let totalStrBytes = 0;
  for (const e of encoded) {
    totalStrBytes += e.buf.length + 1;
  }
  const headerSize = 21;
  let bodySize = 0;
  for (const e of encoded) {
    bodySize += 4 + 1 + 2 + e.buf.length;
  }
  const out = Buffer.alloc(headerSize + bodySize);
  out.write('STBL', 0, 4, 'ascii');
  out.writeUInt16LE(5, 4); // version 5
  out.writeUInt8(0, 6);    // compressed = 0
  out.writeBigUInt64LE(BigInt(encoded.length), 7);
  out.writeUInt16LE(0, 15); // reserved
  out.writeUInt32LE(totalStrBytes, 17);

  let off = headerSize;
  for (const e of encoded) {
    out.writeUInt32LE(e.key, off); off += 4;
    out.writeUInt8(0, off); off += 1;
    out.writeUInt16LE(e.buf.length, off); off += 2;
    e.buf.copy(out, off); off += e.buf.length;
  }
  return out;
}

function buildDbpf(resources) {
  // DBPF 2.1 header = 96 bytes
  const headerSize = 96;
  let dataOffset = headerSize;
  const entries = [];
  for (const r of resources) {
    entries.push({
      type: r.type >>> 0,
      group: r.group >>> 0,
      instHi: Number((r.instance >> 32n) & 0xFFFFFFFFn) >>> 0,
      instLo: Number(r.instance & 0xFFFFFFFFn) >>> 0,
      offset: dataOffset,
      size: r.data.length,
      data: r.data,
    });
    dataOffset += r.data.length;
  }

  const indexOffset = dataOffset;
  // Index: 4 bytes flags (0) + N * 32 bytes
  const indexSize = 4 + entries.length * 32;
  const totalSize = indexOffset + indexSize;
  const buf = Buffer.alloc(totalSize);

  buf.write('DBPF', 0, 4, 'ascii');
  buf.writeUInt32LE(2, 4);  // major version
  buf.writeUInt32LE(1, 8);  // minor version
  buf.writeUInt32LE(entries.length, 36); // index entry count
  buf.writeUInt32LE(indexSize, 44);      // index size
  buf.writeUInt32LE(3, 60);              // index minor version = 3
  buf.writeBigUInt64LE(BigInt(indexOffset), 64); // index position (64-bit)

  for (const e of entries) {
    e.data.copy(buf, e.offset);
  }

  let ioff = indexOffset;
  buf.writeUInt32LE(0, ioff); ioff += 4; // index flags = 0 (no constant fields)
  for (const e of entries) {
    buf.writeUInt32LE(e.type, ioff); ioff += 4;
    buf.writeUInt32LE(e.group, ioff); ioff += 4;
    buf.writeUInt32LE(e.instHi, ioff); ioff += 4;
    buf.writeUInt32LE(e.instLo, ioff); ioff += 4;
    buf.writeUInt32LE(e.offset, ioff); ioff += 4;
    buf.writeUInt32LE((e.size | 0x80000000) >>> 0, ioff); ioff += 4; // bit 31 = extended entry
    buf.writeUInt32LE(e.size, ioff); ioff += 4; // decompressed size
    buf.writeUInt16LE(0x0000, ioff); ioff += 2; // uncompressed
    buf.writeUInt16LE(1, ioff); ioff += 2;      // committed = 1
  }

  return buf;
}

const xmlFixed = interactionXml.replace('<E n="target_type">OBJECT</T>', '<E n="target_type">OBJECT</E>');

const stblRu = buildStbl([
  [STBL_KEY_INTERACTION_NAME, 'SimPulse · Поговорить'],
]);
const stblEn = buildStbl([
  [STBL_KEY_INTERACTION_NAME, 'SimPulse · Talk'],
]);

const pkg = buildDbpf([
  {
    type: TYPE_INTERACTION,
    group: 0x00000000,
    instance: BigInt('0x' + INTERACTION_INSTANCE_HEX),
    data: Buffer.from(xmlFixed, 'utf8'),
  },
  {
    type: TYPE_STBL,
    group: 0x00000000,
    instance: STBL_INST_RU,
    data: stblRu,
  },
  {
    type: TYPE_STBL,
    group: 0x00000000,
    instance: STBL_INST_EN,
    data: stblEn,
  },
]);

const outPath = path.resolve(__dirname, '..', 'dist', 'SimPulse.package');
fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, pkg);
console.log(`Built ${outPath} (${pkg.length} bytes), interaction instance=${INTERACTION_INSTANCE_DEC}`);
