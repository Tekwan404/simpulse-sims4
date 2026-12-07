# -*- coding: utf-8 -*-
import os
import struct
import threading
import time


# True individual Sim portrait resource types in TS4 localthumbcache.package
# (Excludes lot/household thumbnails 0x56278554 / 0x3BD45407 and CAS/object icons 0x3C2A8647)
SIM_PORTRAIT_TYPES = {
    0x16CCF748: 30,  # High-res 256x256 / 128x128 Sim headshot
    0xE254AE6E: 25,  # 256x256 Sim portrait
    0xE18CAEE2: 15,  # 96x96 (group=1) or 48x48 (group=0) Sim HUD/relationship headshot
}
THUMB_INDEX_TYPE = 0xB93A9915


def _decompress_refpack(buf):
    """Pure-Python EA RefPack (0x10FB) decompressor for TS4 DBPF 0xB93A9915 thumbnail index."""
    if not buf or len(buf) < 6:
        return b""
    b0 = buf[0]
    i = 6 if (b0 & 0x80) else 5
    n = len(buf)
    out = bytearray()
    while i < n:
        c0 = buf[i]
        i += 1
        if not (c0 & 0x80):
            if i >= n:
                break
            c1 = buf[i]
            i += 1
            plain = c0 & 3
            copy_len = ((c0 & 0x1C) >> 2) + 3
            copy_off = ((c0 & 0x60) << 3) + c1 + 1
        elif not (c0 & 0x40):
            if i + 1 >= n:
                break
            c1 = buf[i]
            c2 = buf[i + 1]
            i += 2
            plain = (c1 >> 6) & 3
            copy_len = (c0 & 0x3F) + 4
            copy_off = ((c1 & 0x3F) << 8) + c2 + 1
        elif not (c0 & 0x20):
            if i + 2 >= n:
                break
            c1 = buf[i]
            c2 = buf[i + 1]
            c3 = buf[i + 2]
            i += 3
            plain = c0 & 3
            copy_len = ((c0 & 0x0C) << 6) + c3 + 5
            copy_off = ((c0 & 0x10) << 12) + (c1 << 8) + c2 + 1
        else:
            if c0 >= 0xFC:
                plain = c0 & 3
                if plain and i + plain <= n:
                    out.extend(buf[i:i + plain])
                break
            plain = ((c0 & 0x1F) + 1) * 4
            if plain and i + plain <= n:
                out.extend(buf[i:i + plain])
                i += plain
            continue
        if plain:
            if i + plain > n:
                break
            out.extend(buf[i:i + plain])
            i += plain
        if copy_off <= 0 or copy_off > len(out):
            break
        for _ in range(copy_len):
            out.append(out[-copy_off])
    return bytes(out)


class PortraitCache(object):
    """Reads real per-Sim JPEG headshots from TS4 localthumbcache.package via the 0xB93A9915 index.

    - Maps each Sim ID deterministically to one highest-quality cached portrait across all screens.
    - Scans asynchronously in a background thread so opening menus or contacts is never blocked.
    """

    def __init__(self, ts4_docs_dir=None):
        self.docs_dir = ts4_docs_dir or self._find_ts4_docs()
        self._lock = threading.RLock()
        self._cache = {}        # str(sim_id) -> (priority, len, bytes)
        self._mtimes = {}
        self._last_scan = 0.0
        self._scanning = False
        # Kick off an initial non-blocking warm scan
        self.refresh_async()

    def _find_ts4_docs(self):
        from simpulse.paths import get_ts4_docs_dir
        return get_ts4_docs_dir()

    def _score_entry(self, rtype, rgroup, size):
        base = SIM_PORTRAIT_TYPES.get(rtype, 0)
        if rtype == 0xE18CAEE2 and rgroup == 1:
            base += 5  # Prefer 96x96 over 48x48
        return (base, size)

    def _scan_dbpf(self, pkg_path):
        if not os.path.isfile(pkg_path):
            return
        try:
            mt = os.path.getmtime(pkg_path)
            if self._mtimes.get(pkg_path) == mt:
                return
            with open(pkg_path, "rb") as f:
                data = f.read()
            if len(data) < 96 or data[:4] != b"DBPF":
                return
            count = struct.unpack_from("<I", data, 36)[0]
            index_pos = struct.unpack_from("<Q", data, 64)[0]
            if count == 0 or index_pos + 4 > len(data):
                return
            flags = struct.unpack_from("<I", data, index_pos)[0]
            off = index_pos + 4
            const_type = struct.unpack_from("<I", data, off)[0] if (flags & 1) else None
            if flags & 1:
                off += 4
            const_group = struct.unpack_from("<I", data, off)[0] if (flags & 2) else None
            if flags & 2:
                off += 4
            const_ihi = struct.unpack_from("<I", data, off)[0] if (flags & 4) else None
            if flags & 4:
                off += 4

            sim_jpegs = {}   # (rtype, rgroup, inst) -> bytes
            index_raw = None

            for _ in range(min(count, 25000)):
                if off + 20 > len(data):
                    break
                if flags & 1:
                    rtype = const_type
                else:
                    rtype = struct.unpack_from("<I", data, off)[0]
                    off += 4
                if flags & 2:
                    rgroup = const_group
                else:
                    rgroup = struct.unpack_from("<I", data, off)[0]
                    off += 4
                if flags & 4:
                    ihi = const_ihi
                else:
                    ihi = struct.unpack_from("<I", data, off)[0]
                    off += 4
                ilo, pos, fsz, _msz = struct.unpack_from("<IIII", data, off)
                off += 16
                comp = 0
                if fsz & 0x80000000:
                    if off + 4 > len(data):
                        break
                    comp = struct.unpack_from("<H", data, off)[0]
                    off += 4
                size = fsz & 0x7FFFFFFF
                if pos + size > len(data) or size <= 0:
                    continue

                if rtype == THUMB_INDEX_TYPE:
                    chunk = data[pos:pos + size]
                    if comp == 0xFFFF or (len(chunk) >= 2 and chunk[1] == 0xFB):
                        index_raw = _decompress_refpack(chunk)
                    else:
                        index_raw = chunk
                elif comp == 0 and rtype in SIM_PORTRAIT_TYPES and size > 800:
                    chunk = data[pos:pos + size]
                    if chunk[:3] == b"\xff\xd8\xff":
                        inst = (ihi << 32) | ilo
                        sim_jpegs[(rtype, rgroup, inst)] = chunk

            new_entries = {}

            def _put(sim_id_str, score, jpeg_bytes):
                prev = new_entries.get(sim_id_str)
                if prev is None or score > prev[0]:
                    new_entries[sim_id_str] = (score, jpeg_bytes)

            # 1) Primary: map sequential cached JPEGs via 0xB93A9915 ThumbnailCacheIndex
            if index_raw and sim_jpegs:
                for (rt, rg, ri), jpeg_bytes in sim_jpegs.items():
                    key_bytes = struct.pack("<IIQ", rt, rg, ri)
                    search_from = 0
                    while True:
                        idx = index_raw.find(key_bytes, search_from)
                        if idx < 0:
                            break
                        search_from = idx + 16
                        obj_id = None
                        # Verified double-copy Sim ID check (subkind=1: offset -12 & -29; subkind=2: -8 & -25)
                        if idx >= 29:
                            c1 = struct.unpack_from("<Q", index_raw, idx - 12)[0]
                            c1_prev = struct.unpack_from("<Q", index_raw, idx - 29)[0]
                            if c1 == c1_prev and c1 > 1000000:
                                obj_id = c1
                        if obj_id is None and idx >= 25:
                            c2 = struct.unpack_from("<Q", index_raw, idx - 8)[0]
                            c2_prev = struct.unpack_from("<Q", index_raw, idx - 25)[0]
                            if c2 == c2_prev and c2 > 1000000:
                                obj_id = c2
                        if obj_id is not None:
                            score = self._score_entry(rt, rg, len(jpeg_bytes))
                            _put(str(obj_id), score, jpeg_bytes)
                            break

            # 2) Secondary fallback: direct 64-bit Sim ID instance match (only for Sim portrait types)
            for (rt, rg, ri), jpeg_bytes in sim_jpegs.items():
                if ri > 1000000:
                    score = self._score_entry(rt, rg, len(jpeg_bytes))
                    _put(str(ri), score, jpeg_bytes)

            with self._lock:
                for sid, (score, jpeg_bytes) in new_entries.items():
                    prev = self._cache.get(sid)
                    if prev is None or score >= prev[0]:
                        self._cache[sid] = (score, jpeg_bytes)
                self._mtimes[pkg_path] = mt
        except Exception:
            pass

    def refresh_sync(self):
        if not self.docs_dir:
            return
        self._last_scan = time.time()
        self._scan_dbpf(os.path.join(self.docs_dir, "localthumbcache.package"))
        self._scan_dbpf(os.path.join(self.docs_dir, "avatarcache.package"))

    def refresh_async(self):
        with self._lock:
            if self._scanning:
                return
            self._scanning = True

        def _worker():
            try:
                self.refresh_sync()
            finally:
                with self._lock:
                    self._scanning = False

        t = threading.Thread(target=_worker, name="SimPulsePortraits", daemon=True)
        t.start()

    def get_portrait_bytes(self, sim_id):
        now = time.time()
        if now - self._last_scan >= 3.0:
            self.refresh_async()
        with self._lock:
            entry = self._cache.get(str(sim_id))
            return entry[1] if entry is not None else None

    def cached_sim_ids(self):
        with self._lock:
            return sorted(self._cache.keys())
