# -*- coding: utf-8 -*-
import os
import struct
import time


THUMB_TYPES = {0x56278554, 0x3C2A8647, 0x3BD45407}


class PortraitCache(object):
    """Reads real uncompressed JPEG Sim portraits directly from TS4 localthumbcache.package / avatarcache.package."""

    def __init__(self, ts4_docs_dir=None):
        self.docs_dir = ts4_docs_dir or self._find_ts4_docs()
        self._cache = {}        # str(inst_id) -> bytes (JPEG)
        self._mtimes = {}
        self._last_scan = 0.0

    def _find_ts4_docs(self):
        for p in [
            os.path.join(os.path.expanduser("~"), "OneDrive", "Документы", "Electronic Arts", "The Sims 4"),
            os.path.join(os.path.expanduser("~"), "Documents", "Electronic Arts", "The Sims 4"),
        ]:
            if os.path.isdir(p):
                return p
        return ""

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
            if index_pos + 4 > len(data):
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

            for _ in range(min(count, 12000)):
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
                ilo, pos, fsz, msz = struct.unpack_from("<IIII", data, off)
                off += 16
                comp = 0
                if fsz & 0x80000000:
                    if off + 4 > len(data):
                        break
                    comp = struct.unpack_from("<H", data, off)[0]
                    off += 4
                size = fsz & 0x7FFFFFFF
                if comp == 0 and rtype in THUMB_TYPES and size > 1000 and pos + size <= len(data):
                    chunk = data[pos:pos + size]
                    if chunk[:3] == b"\xff\xd8\xff":
                        inst_id = str((ihi << 32) | ilo)
                        # Prefer 0x56278554 (direct Sim portrait) or larger crisp JPEG
                        prev = self._cache.get(inst_id)
                        if prev is None or rtype == 0x56278554 or len(chunk) > len(prev):
                            self._cache[inst_id] = chunk
            self._mtimes[pkg_path] = mt
        except Exception:
            pass

    def refresh_if_needed(self):
        now = time.time()
        if now - self._last_scan < 8.0:
            return
        self._last_scan = now
        if not self.docs_dir:
            return
        self._scan_dbpf(os.path.join(self.docs_dir, "localthumbcache.package"))
        self._scan_dbpf(os.path.join(self.docs_dir, "avatarcache.package"))

    def get_portrait_bytes(self, sim_id):
        self.refresh_if_needed()
        return self._cache.get(str(sim_id))
