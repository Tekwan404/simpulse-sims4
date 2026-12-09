# -*- coding: utf-8 -*-
"""Local API: calls."""
from .bridge_policy import BridgeFailure


ROUTES = ('/api/game/native_phone', '/api/game/native_sim_menu', '/api/call/accept', '/api/call/decline', '/api/call/end', '/api/call/clear', '/api/game/pause', '/api/game/restore_speed')

def handle(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name):
    if path == "/api/game/native_phone":
        try:
            from simpulse import allow_native_phone_temporarily
            allow_native_phone_temporarily(12.0)
        except Exception:
            pass
        self._send_json({"ok": True})
        return

    if path == "/api/game/native_sim_menu":
        res = {"ok": True, "replayed": False}
        try:
            from simpulse import open_native_sim_menu
            sid = body.get("simId")
            res = parent._run_on_main(lambda s=sid: open_native_sim_menu(s, 10.0)) or res
        except Exception:
            pass
        self._send_json(res)
        return

    if path == "/api/call/accept":
        caller = body.get("caller") or {}
        res = parent._run_on_main(lambda c=caller: parent.bridge.begin_phone_call(c))
        self._send_json(res or {"ok": False, "status": "failed", "reasonCode": "error", "reasonText": "Не удалось запустить звонок."})
        return

    if path == "/api/call/decline":
        res = parent._run_on_main(parent.bridge.decline_phone_call)
        self._send_json(res or {"ok": True, "faceToFacePreserved": True})
        return

    if path == "/api/call/end":
        res = parent._run_on_main(lambda: parent.bridge.end_phone_call(cancel_in_game=True))
        self._send_json(res or {"ok": True})
        return

    if path == "/api/call/clear":
        cid = body.get("callId")
        res = parent._run_on_main(lambda c=cid: parent.bridge.clear_phone_call(c))
        self._send_json(res or {"ok": True})
        return

    if path == "/api/game/pause":
        res = parent._run_on_main(parent.bridge.pause_for_input)
        self._send_json(res or {"ok": True})
        return

    if path == "/api/game/restore_speed":
        res = parent._run_on_main(parent.bridge.restore_speed_after_input)
        self._send_json(res or {"ok": True})
        return
