# -*- coding: utf-8 -*-
import os
import shutil
import subprocess


class BackendLauncher(object):
    """Automatically starts & stops the local SimPulse Node.js backend alongside The Sims 4."""

    def __init__(self, port=41938):
        self.port = port
        self._proc = None

    def _find_node(self):
        candidates = [
            os.path.join(os.path.expanduser("~"), ".cache", "codex-runtimes", "codex-primary-runtime", "dependencies", "node", "bin", "node.exe"),
            r"C:\Program Files\nodejs\node.exe",
            r"C:\Program Files (x86)\nodejs\node.exe",
            shutil.which("node") or "",
        ]
        for c in candidates:
            if c and os.path.isfile(c):
                return c
        return None

    def _find_server_js(self):
        from simpulse.paths import get_ts4_docs_dir
        docs = get_ts4_docs_dir()
        candidates = []
        try:
            here = os.path.abspath(__file__)
            parts = here
            for _ in range(5):
                parts = os.path.dirname(parts)
                cand = os.path.join(parts, "backend", "src", "server.js")
                if cand not in candidates:
                    candidates.append(cand)
        except Exception:
            pass
        candidates.extend([
            os.path.join(docs, "Mods", "SimPulse", "backend", "src", "server.js"),
            os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "scratch", "simpulse", "backend", "src", "server.js"),
        ])
        for c in candidates:
            if os.path.isfile(c):
                return c
        return None

    def ensure_running(self, backend_client):
        try:
            if backend_client is not None:
                url = getattr(backend_client, "base_url", "")
                if "127.0.0.1" not in url and "localhost" not in url:
                    return False  # Remote server configured; do not start local
                h = backend_client.health()
                if h.get("connected"):
                    return True
            if self._proc is not None and self._proc.poll() is None:
                return True
            node_exe = self._find_node()
            server_js = self._find_server_js()
            if not node_exe or not server_js:
                return False
            env = dict(os.environ)
            env["SIMPULSE_PORT"] = str(self.port)
            try:
                from simpulse.paths import get_ts4_docs_dir
                docs = get_ts4_docs_dir()
                data_dir = os.path.join(docs, "SimPulseData")
                os.makedirs(data_dir, exist_ok=True)
                target_db = os.path.join(data_dir, "simpulse.db")
                if not os.path.isfile(target_db):
                    legacy_db = os.path.join(os.path.dirname(os.path.dirname(server_js)), "data", "simpulse.db")
                    if os.path.isfile(legacy_db):
                        shutil.copy2(legacy_db, target_db)
                env["SIMPULSE_DB_PATH"] = target_db
            except Exception:
                pass
            creation_flags = 0x08000000  # CREATE_NO_WINDOW
            self._proc = subprocess.Popen(
                [node_exe, server_js],
                cwd=os.path.dirname(os.path.dirname(server_js)),
                env=env,
                creationflags=creation_flags,
            )
            return True
        except Exception:
            return False

    def stop(self):
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
            except Exception:
                pass
            self._proc = None
