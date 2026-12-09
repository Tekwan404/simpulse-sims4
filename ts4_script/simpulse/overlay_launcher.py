# -*- coding: utf-8 -*-
import os
import subprocess
import secrets


class OverlayLauncher(object):
    def __init__(self, port=41937):
        self.port = port
        self._proc = None
        self.token = secrets.token_hex(32)
        self.capture_nonce = secrets.token_hex(12)
        self.capture_dir = None

    def find_overlay_paths(self):
        from simpulse.paths import get_ts4_docs_dir
        docs = get_ts4_docs_dir()
        candidates = []
        # 1) Relative to this script's zip location
        try:
            here = os.path.abspath(__file__)
            parts = here
            for _ in range(5):
                parts = os.path.dirname(parts)
                cand = os.path.join(parts, "SimPulseOverlay")
                if cand not in candidates:
                    candidates.append(cand)
        except Exception:
            pass
        # 2) Standard Mods/SimPulse/SimPulseOverlay
        candidates.extend([
            os.path.join(docs, "Mods", "SimPulse", "SimPulseOverlay"),
            os.path.join(docs, "Mods", "SimPulseOverlay"),
        ])

        for folder in candidates:
            exe = os.path.join(folder, "SimPulseOverlay.exe")
            ui = os.path.join(folder, "ui")
            if os.path.isfile(exe) and os.path.isdir(ui):
                return exe, ui
        return None, None

    def launch(self):
        if self._proc is not None and self._proc.poll() is None:
            return True
        exe, ui = self.find_overlay_paths()
        if not exe:
            return False
        if not self.capture_dir:
            return False
        try:
            os.makedirs(self.capture_dir, exist_ok=True)
            url = "http://127.0.0.1:{}/ui/index.html".format(self.port)
            pid = str(os.getpid())
            creation_flags = 0x08000000  # CREATE_NO_WINDOW
            self._proc = subprocess.Popen(
                [exe, "--url", url, "--pid", pid],
                cwd=os.path.dirname(exe),
                creationflags=creation_flags if os.name == "nt" else 0,
                env=dict(os.environ, SIMPULSE_BRIDGE_TOKEN=self.token, SIMPULSE_CAPTURE_DIR=self.capture_dir),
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
