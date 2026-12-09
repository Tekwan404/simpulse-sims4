# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import threading
import time


class BackendLauncher(object):
    """Automatically starts & stops the local SimPulse Node.js backend alongside The Sims 4."""

    def __init__(self, port=41938):
        self.port = port
        self._proc = None
        self._lock = threading.Lock()
        self.last_error = ""
        self._stopping = threading.Event()

    def _find_node(self):
        candidates = [
            os.environ.get("SIMPULSE_NODE", ""),
            r"C:\Program Files\nodejs\node.exe",
            r"C:\Program Files (x86)\nodejs\node.exe",
            shutil.which("node") or "",
        ]
        for c in candidates:
            if c and os.path.isfile(c):
                try:
                    probe = subprocess.run([c, "-e", "if (+process.versions.node.split('.')[0]<24) process.exit(1); require('node:sqlite')"],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                           timeout=4, creationflags=0x08000000 if os.name == "nt" else 0)
                    if probe.returncode == 0:
                        return c
                except (OSError, subprocess.SubprocessError):
                    continue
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
        ])
        for c in candidates:
            if os.path.isfile(c):
                return c
        return None

    def ensure_running(self, backend_client):
        # Caller runs this in a daemon worker, never on a TS4 frame.
        with self._lock:
            try:
                if self._stopping.is_set() or not backend_client or not backend_client.token:
                    return False
                if backend_client.health().get("connected"):
                    self.last_error = ""
                    return True
                if self._proc is None or self._proc.poll() is not None:
                    node_exe, server_js = self._find_node(), self._find_server_js()
                    if not node_exe:
                        self.last_error = "Не найден совместимый Node.js 24+ с node:sqlite. Установите Node.js 24+ и перезапустите игру."
                        return False
                    if not server_js:
                        self.last_error = "Сервер SimPulse не найден в установленном моде. Проверьте содержимое архива."
                        return False
                    from simpulse.paths import get_ts4_docs_dir
                    data_dir = os.path.join(get_ts4_docs_dir(), "SimPulseData")
                    os.makedirs(data_dir, exist_ok=True)
                    env = dict(os.environ, SIMPULSE_PORT=str(self.port), SIMPULSE_HOST="127.0.0.1",
                               SIMPULSE_DB_PATH=os.path.join(data_dir, "simpulse.db"),
                               SIMPULSE_SESSION_TOKEN=backend_client.token)
                    if self._stopping.is_set():
                        return False
                    self._proc = subprocess.Popen([node_exe, server_js], cwd=os.path.dirname(os.path.dirname(server_js)),
                                                  env=env, creationflags=0x08000000 if os.name == "nt" else 0)
                until = time.monotonic() + 8
                while not self._stopping.is_set() and self._proc.poll() is None and time.monotonic() < until:
                    if backend_client.health().get("connected"):
                        self.last_error = ""
                        return True
                    self._stopping.wait(0.25)
                self.last_error = "Сервер не подтвердил готовность. Проверьте порт 41938 и версию SimPulse."
                return False
            except (OSError, ValueError, subprocess.SubprocessError):
                self.last_error = "Не удалось запустить локальный сервер SimPulse. Проверьте Node.js и права к папке данных."
                return False

    def stop(self):
        self._stopping.set()
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
            except Exception:
                pass
            self._proc = None
