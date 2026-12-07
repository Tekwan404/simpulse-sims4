# -*- coding: utf-8 -*-
import os
import subprocess


class OverlayLauncher(object):
    def __init__(self, port=41937):
        self.port = port
        self._proc = None

    def find_overlay_paths(self):
        candidates = []
        # 1) Relative to Mods/SimPulse/SimPulseOverlay
        docs_candidates = [
            os.path.join(os.path.expanduser("~"), "OneDrive", "Документы", "Electronic Arts", "The Sims 4", "Mods", "SimPulse", "SimPulseOverlay"),
            os.path.join(os.path.expanduser("~"), "Documents", "Electronic Arts", "The Sims 4", "Mods", "SimPulse", "SimPulseOverlay"),
            os.path.join(os.path.expanduser("~"), "OneDrive", "Документы", "Electronic Arts", "The Sims 4", "Mods", "SimPulseOverlay"),
            os.path.join(os.path.expanduser("~"), "Documents", "Electronic Arts", "The Sims 4", "Mods", "SimPulseOverlay"),
        ]
        # 2) Relative to this script's zip location
        try:
            here = os.path.abspath(__file__)
            # Inside .ts4script: .../Mods/SimPulse/SimPulse.ts4script/simpulse/overlay_launcher.py
            parts = here
            for _ in range(5):
                parts = os.path.dirname(parts)
                cand = os.path.join(parts, "SimPulseOverlay")
                if cand not in candidates:
                    candidates.append(cand)
        except Exception:
            pass
        candidates.extend(docs_candidates)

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
        try:
            url = "http://127.0.0.1:{}/ui/index.html".format(self.port)
            pid = str(os.getpid())
            creation_flags = 0x08000000  # CREATE_NO_WINDOW
            self._proc = subprocess.Popen(
                [exe, "--url", url, "--pid", pid],
                cwd=os.path.dirname(exe),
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
