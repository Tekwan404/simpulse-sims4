# -*- coding: utf-8 -*-
"""Local API: relationships."""
from urllib.parse import quote
from .bridge_policy import BridgeFailure


ROUTES = ('/api/sim/profile', '/api/sim/relations', '/api/memory', '/api/sim/bring_closer', '/api/ai/relationship', '/api/memory/fact', '/api/memory/fact/delete')

def handle(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name):
    if path == "/api/sim/profile":
        from urllib.parse import parse_qs
        qs = parse_qs(parsed.query)
        sid = str(body.get("simId") or (qs.get("simId") or [""])[0]).strip()
        p_res = parent._run_on_main(lambda s=sid: parent.bridge.get_sim_profile(s)) or {"ok": False, "profile": None}
        self._send_json(p_res)
        return

    if path == "/api/sim/relations":
        from urllib.parse import parse_qs
        qs = parse_qs(parsed.query)
        sid = str(body.get("simId") or (qs.get("simId") or [""])[0]).strip()
        rel_res = parent._run_on_main(lambda s=sid: parent.bridge.get_sim_relationships(s)) or {"ok": False, "subject": {"id": sid, "name": "Персонаж"}, "links": []}
        subj = rel_res.get("subject") or {"id": sid}
        subj_id = str(subj.get("id") or sid)
        active_id = str((parent.bridge.get_snapshot().get("activeSim") or {}).get("id") or "")
        bk = parent._get_backend_snapshot()
        rumors_all = bk.get("rumors") or []
        with parent.store.lock:
            diary_all = [d for d in (parent.store.data.get("diary") or []) if str(d.get("activeSimId") or "") == active_id]
        for lk in (rel_res.get("links") or []):
            other_id = str(lk.get("id") or "")
            other_name = str(lk.get("name") or "").lower()
            subj_name = str(subj.get("name") or "").lower()
            pair_hist = []
            for d in diary_all:
                if not isinstance(d, dict) or d.get("isDemo"):
                    continue
                d_ids = [str(x) for x in (d.get("simIds") or [])]
                # ActiveSim <-> OtherSim entries have other_id in simIds
                if (subj_id == active_id and other_id in d_ids) or (other_id == active_id and subj_id in d_ids) or (subj_id in d_ids and other_id in d_ids):
                    pair_hist.append({
                        "id": d.get("id"),
                        "source": d.get("source"),
                        "text": d.get("text"),
                        "replyText": d.get("replyText"),
                        "gameTime": d.get("gameTime"),
                        "lotName": d.get("lotName"),
                    })
                    if len(pair_hist) >= 8:
                        break
            pair_rumors = []
            for r in rumors_all:
                r_txt = (str(r.get("subjectName") or "") + " " + str(r.get("summary") or "")).lower()
                if subj_name and other_name and (subj_name.split(" ")[0] in r_txt and other_name.split(" ")[0] in r_txt):
                    pair_rumors.append(r.get("summary"))
            lk["sharedHistory"] = pair_hist
            lk["sharedRumors"] = pair_rumors[:4]
        self._send_json(rel_res)
        return

    if path == "/api/memory":
        from urllib.parse import parse_qs
        qs = parse_qs(parsed.query)
        sid = str(body.get("simId") or (qs.get("simId") or [""])[0])
        if parent.backend:
            b_res = parent.backend.get("/api/memory?simId=" + quote(sid, safe="") + "&actorSimId=" + quote(str((parent.bridge.get_snapshot().get("activeSim") or {}).get("id", "")), safe=""), timeout=2.5)
            if b_res and b_res.get("ok"):
                self._send_json(b_res)
                return
        self._send_json({"ok": True, "memory": {"simId": sid, "relationshipSummary": "", "turningPoints": [], "facts": []}})
        return

    if path == "/api/sim/bring_closer":
        sid = body.get("simId")
        res = parent._run_on_main(lambda: parent.bridge.bring_sim_closer(sid))
        self._send_json(res or {"ok": False})
        return

    if path == "/api/ai/relationship":
        target = body.get("targetSim") or {}
        with parent.store.lock:
            tid = str(target.get("id", ""))
            rel_diary = [d for d in parent.store.data.get("diary", []) if str(d.get("activeSimId","")) == scene[2] and tid in (d.get("simIds") or [])][:12]
        if parent.backend:
            b_res = parent.backend.post("/api/ai/relationship", {
                "targetSim": target,
                "activeSim": game.get("activeSim", {}),
                "diaryEntries": rel_diary,
            }, timeout=22.0)
            if b_res and b_res.get("ok"):
                self._send_json(b_res)
                return
        self._ai_failed(b_res if parent.backend else None)
        return

    if path == "/api/memory/fact":
        if parent.backend:
            b_res = parent.backend.post("/api/memory/fact", body, timeout=3.0)
            if b_res and b_res.get("ok"):
                self._send_json(b_res)
                return
        self._send_json({"ok": False, "error": "Сервер памяти не запущен."})
        return

    if path == "/api/memory/fact/delete":
        if parent.backend:
            b_res = parent.backend.post("/api/memory/fact/delete", body, timeout=3.0)
            if b_res and b_res.get("ok"):
                self._send_json(b_res)
                return
        self._send_json({"ok": False})
        return
