# -*- coding: utf-8 -*-
import json
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import urlparse


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _guess_mime(path):
    ext = os.path.splitext(path)[1].lower()
    table = {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".webp": "image/webp",
        ".woff2": "font/woff2",
    }
    return table.get(ext) or (mimetypes.guess_type(path)[0] or "application/octet-stream")


class SimPulseHTTPServer(object):
    def __init__(self, store, bridge, ui_dir, host="127.0.0.1", port=41937, main_thread_runner=None, backend=None, portraits=None, autonomy=None):
        self.store = store
        self.bridge = bridge
        self.ui_dir = ui_dir
        self.host = host
        self.port = port
        self.main_thread_runner = main_thread_runner
        self.backend = backend
        self.portraits = portraits
        self.autonomy = autonomy
        self._server = None
        self._thread = None
        self._backend_cache = {
            "ts": 0,
            "health": {"connected": False, "aiReady": False, "url": "http://127.0.0.1:41938"},
            "feed": None,
            "trends": None,
            "notifications": None,
            "rooms": None,
            "rumors": None,
            "promises": None,
        }

    def _get_backend_snapshot(self):
        if self.backend is None:
            return self._backend_cache
        now = time.time()
        if now - self._backend_cache["ts"] < 2.5:
            return self._backend_cache
        h = self.backend.health()
        feed = None
        trends = None
        notifications = None
        rooms = None
        rumors = None
        promises = None
        if h.get("connected"):
            f_res = self.backend.get("/api/feed", timeout=1.5)
            if f_res and f_res.get("ok"):
                feed = f_res.get("posts")
                trends = f_res.get("trends")
                notifications = f_res.get("notifications")
            r_res = self.backend.get("/api/rooms", timeout=1.5)
            if r_res and r_res.get("ok"):
                rooms = r_res.get("rooms")
            rm_res = self.backend.get("/api/rumors", timeout=1.5)
            if rm_res and rm_res.get("ok"):
                rumors = rm_res.get("rumors")
            pr_res = self.backend.get("/api/promises", timeout=1.5)
            if pr_res and pr_res.get("ok"):
                promises = pr_res.get("promises")
        self._backend_cache = {
            "ts": now, "health": h, "feed": feed, "trends": trends,
            "notifications": notifications, "rooms": rooms, "rumors": rumors, "promises": promises,
        }
        return self._backend_cache

    def _run_on_main(self, fn):
        if self.main_thread_runner is not None:
            return self.main_thread_runner(fn)
        return fn()

    def start(self):
        if self._server is not None:
            return
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def _send_json(self, obj, code=200):
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)

            def _read_json(self):
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    if n <= 0:
                        return {}
                    raw = self.rfile.read(n).decode("utf-8")
                    return json.loads(raw)
                except Exception:
                    return {}

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()

            def do_GET(self):
                parsed = urlparse(self.path)
                path = parsed.path

                if path == "/api/health":
                    from simpulse.interactions import is_injected
                    self._send_json({
                        "ok": True,
                        "mod": "SimPulse",
                        "interactionInjected": is_injected(),
                        "lastActionDebug": getattr(parent.bridge, "_last_action_debug", {}),
                        "ts": time.time(),
                    })
                    return

                if path.startswith("/api/portrait/"):
                    sim_id = path[len("/api/portrait/"):].replace(".jpg", "").replace(".png", "").strip()
                    raw = parent.portraits.get_portrait_bytes(sim_id) if parent.portraits else None
                    if raw:
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(len(raw)))
                        self.send_header("Cache-Control", "public, max-age=120")
                        self.end_headers()
                        self.wfile.write(raw)
                    else:
                        self.send_error(404)
                    return

                if path.startswith("/api/photo_file/"):
                    fname = os.path.basename(path[len("/api/photo_file/"):])
                    full = os.path.join(parent.store.data_dir, "photos", fname)
                    if os.path.isfile(full):
                        with open(full, "rb") as f:
                            raw = f.read()
                        self.send_response(200)
                        self.send_header("Content-Type", _guess_mime(full))
                        self.send_header("Content-Length", str(len(raw)))
                        self.send_header("Cache-Control", "public, max-age=300")
                        self.end_headers()
                        self.wfile.write(raw)
                    else:
                        self.send_error(404)
                    return

                if path == "/api/state":
                    game = parent.bridge.get_snapshot()
                    bk = parent._get_backend_snapshot()
                    with parent.store.lock:
                        payload = {
                            "game": game,
                            "backend": bk["health"],
                            "settings": parent.store.data["settings"],
                            "threads": parent.store.data["threads"],
                            "diary": parent.store.data["diary"],
                            "photos": parent.store.data["photos"],
                            "notes": parent.store.data["notes"],
                            "bios": parent.store.data.get("bios", {}),
                            "rooms": bk["rooms"] if bk["rooms"] is not None else parent.store.data.get("rooms", []),
                            "timers": parent.store.data.get("timers", []),
                            "socialPosts": bk["feed"] if bk["feed"] is not None else parent.store.data.get("socialPosts", []),
                            "feedTrends": bk["trends"] or [{"tag": "#ВиллоуКрик", "count": 12}, {"tag": "#SimPulse", "count": 8}],
                            "feedNotifications": bk["notifications"] or [],
                            "rumors": bk["rumors"] or [],
                            "promises": bk["promises"] or [],
                            "bank": parent.store.data.get("bank", {}),
                            "approach": parent.bridge.get_approach_state(),
                            "phoneCall": parent.bridge.get_phone_call_state(),
                            "events": parent.store.pop_events(),
                        }
                    self._send_json(payload)
                    return

                if path == "/api/anchors":
                    self._send_json(parent.bridge.get_anchors())
                    return

                if path == "/api/memory":
                    from urllib.parse import parse_qs
                    qs = parse_qs(parsed.query)
                    sid = (qs.get("simId") or [""])[0]
                    if parent.backend:
                        b_res = parent.backend.get("/api/memory?simId=" + sid, timeout=2.5)
                        if b_res and b_res.get("ok"):
                            self._send_json(b_res)
                            return
                    self._send_json({"ok": True, "memory": {"simId": sid, "relationshipSummary": "", "turningPoints": [], "facts": []}})
                    return

                if path == "/api/backend/config":
                    if parent.backend:
                        res = parent.backend.get("/api/config", timeout=2.5)
                        if res and res.get("ok"):
                            res["backendUrl"] = parent.backend.base_url
                            self._send_json(res)
                            return
                    self._send_json({
                        "ok": False,
                        "backendUrl": parent.backend.base_url if parent.backend else "http://127.0.0.1:41938",
                        "error": "Бэкенд-сервер не запущен",
                    })
                    return

                # Serve static UI files
                if path == "/" or path == "/ui" or path == "/ui/":
                    rel = "index.html"
                elif path.startswith("/ui/"):
                    rel = path[4:]
                else:
                    rel = path.lstrip("/")

                rel = os.path.normpath(rel).lstrip("\\/")
                if ".." in rel.split(os.sep):
                    self.send_error(403)
                    return
                full = os.path.join(parent.ui_dir, rel)
                if os.path.isfile(full):
                    try:
                        with open(full, "rb") as f:
                            data = f.read()
                        self.send_response(200)
                        self.send_header("Content-Type", _guess_mime(full))
                        self.send_header("Content-Length", str(len(data)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(data)
                    except Exception:
                        self.send_error(500)
                else:
                    self.send_error(404)

            def do_POST(self):
                parsed = urlparse(self.path)
                path = parsed.path
                body = self._read_json()
                game = parent.bridge.get_snapshot()
                active_name = game.get("activeSim", {}).get("name", "Вы")
                game_time = "{} {}".format(
                    game.get("clock", {}).get("dayShort", "Вс"),
                    game.get("clock", {}).get("timeStr", "12:00"),
                )
                lot_name = game.get("lot", {}).get("name", "Участок")

                if path == "/api/settings":
                    if "backendUrl" in body and parent.backend:
                        parent.backend.set_base_url(body["backendUrl"])
                        parent._backend_cache["ts"] = 0
                    updated = parent.store.update_settings(body)
                    self._send_json({"ok": True, "settings": updated})
                    return

                if path == "/api/memory":
                    from urllib.parse import parse_qs
                    qs = parse_qs(parsed.query)
                    sid = (qs.get("simId") or [""])[0]
                    if parent.backend:
                        b_res = parent.backend.get("/api/memory?simId=" + sid, timeout=2.5)
                        if b_res and b_res.get("ok"):
                            self._send_json(b_res)
                            return
                    self._send_json({"ok": True, "memory": {"simId": sid, "relationshipSummary": "", "turningPoints": [], "facts": []}})
                    return

                if path == "/api/backend/config":
                    if body.get("backendUrl") and parent.backend:
                        parent.backend.set_base_url(body["backendUrl"])
                        parent.store.update_settings({"backendUrl": body["backendUrl"]})
                    parent._backend_cache["ts"] = 0
                    if parent.backend:
                        res = parent.backend.post("/api/config", body, timeout=4.0)
                        if res and res.get("ok"):
                            self._send_json(res)
                            return
                    self._send_json({"ok": False, "error": "Не удалось связаться с бэкенд-сервером SimPulse."})
                    return

                if path == "/api/backend/test":
                    parent._backend_cache["ts"] = 0
                    if parent.backend:
                        res = parent.backend.post("/api/config/test", {}, timeout=18.0)
                        if res is not None:
                            self._send_json(res)
                            return
                    self._send_json({"ok": False, "message": "Бэкенд-сервер SimPulse не запущен (ожидается http://127.0.0.1:41938)."})
                    return

                if path == "/api/ai/thoughts":
                    target = body.get("targetSim") or {}
                    if parent.backend:
                        res = parent.backend.post("/api/ai/thoughts", {
                            "targetSim": target,
                            "activeSim": game.get("activeSim", {}),
                            "lotName": lot_name,
                        }, timeout=20.0)
                        if res and res.get("ok"):
                            self._send_json(res)
                            return
                    self._send_json({
                        "ok": True,
                        "thoughts": {
                            "innerThought": "«Приятно оказаться здесь вместе — интересно, что будет дальше?»",
                            "contextSummary": "Локальный режим (бэкенд не подключён).",
                            "topics": ["Планы на вечер", "Настроение", "Новости района"],
                            "mode": "fallback",
                        },
                    })
                    return

                if path == "/api/ai/story":
                    target = body.get("targetSim") or {}
                    if parent.backend:
                        res = parent.backend.post("/api/ai/story", {
                            "targetSim": target,
                            "activeSim": game.get("activeSim", {}),
                            "lotName": lot_name,
                        }, timeout=22.0)
                        if res and res.get("ok"):
                            self._send_json(res)
                            return
                    self._send_json({
                        "ok": True,
                        "moment": {
                            "title": "Вечерний разговор на террасе",
                            "prompt": "Персонаж предлагает вместе запланировать событие на выходные. Как вы отреагируете?",
                            "choices": [
                                "Поддержать идею и устроить вечер с друзьями",
                                "Предложить спокойную прогулку вдвоём",
                                "Отложить решение до завтра",
                            ],
                            "mode": "fallback",
                        },
                    })
                    return

                if path == "/api/chat/send":
                    ai_reply = None
                    ai_replies = None
                    is_grp = bool(body.get("isGroup", False))
                    parts = body.get("participants", [])
                    if parent.backend and not body.get("simulateError"):
                        tid = body.get("threadId", "default")
                        with parent.store.lock:
                            existing = parent.store.data["threads"].get(tid, {})
                            hist = list(existing.get("messages", []))[-10:]
                        payload = {
                            "threadId": tid,
                            "participants": parts,
                            "isGroup": is_grp,
                            "text": body.get("text", ""),
                            "activeSim": game.get("activeSim", {}),
                            "gameTime": game_time,
                            "lotName": lot_name,
                            "scene": {
                                "timeOfDay": game.get("clock", {}).get("timeOfDay", ""),
                                "nearbySims": game.get("lot", {}).get("nearbySims", []),
                            },
                            "history": hist,
                        }
                        if is_grp and len(parts) >= 2:
                            ai_res = parent.backend.post("/api/ai/group_chat", payload, timeout=28.0)
                            if ai_res and ai_res.get("ok"):
                                ai_replies = ai_res.get("replies")
                                for rr in (ai_replies or []):
                                    resp_sim = rr.get("responder") or {}
                                    if resp_sim.get("id") and (rr.get("friendshipDelta") or rr.get("romanceDelta")):
                                        parent._run_on_main(lambda s=resp_sim.get("id"), fd=rr.get("friendshipDelta", 0), rd=rr.get("romanceDelta", 0): parent.bridge.apply_relationship_delta(s, fd, rd))
                        else:
                            ai_res = parent.backend.post("/api/ai/chat", payload, timeout=22.0)
                            if ai_res and ai_res.get("ok"):
                                ai_reply = ai_res
                                f_d = ai_res.get("friendshipDelta", 0)
                                r_d = ai_res.get("romanceDelta", 0)
                                resp_sim = ai_res.get("responder") or (parts[0] if parts else {})
                                if (f_d or r_d) and resp_sim.get("id"):
                                    parent._run_on_main(lambda s=resp_sim.get("id"), fd=f_d, rd=r_d: parent.bridge.apply_relationship_delta(s, fd, rd))
                    res = parent.store.send_chat_message(
                        thread_id=body.get("threadId", "default"),
                        participants=parts,
                        title=body.get("title", "Чат"),
                        is_group=is_grp,
                        text=body.get("text", ""),
                        active_sim_name=active_name,
                        game_time=game_time,
                        lot_name=lot_name,
                        invite_card=body.get("inviteCard"),
                        attachment=body.get("attachment"),
                        simulate_error=bool(body.get("simulateError", False)),
                        ai_reply=ai_reply,
                        ai_replies=ai_replies,
                    )
                    self._send_json(res)
                    return

                if path == "/api/chat/create_group":
                    th = parent.store.create_group_thread(
                        title=body.get("title", ""),
                        participants=body.get("participants", []),
                    )
                    self._send_json({"ok": True, "thread": th})
                    return

                if path == "/api/lot/start_chat":
                    targets = body.get("targets", [])
                    results = []
                    for t in targets:
                        sid = t.get("id") if isinstance(t, dict) else str(t)
                        if sid:
                            r = parent._run_on_main(lambda s=sid: parent.bridge.ensure_sims_chatting(s, force=False))
                            results.append(r or {"ok": False})
                    self._send_json({"ok": True, "results": results})
                    return

                if path == "/api/lot/approach":
                    targets = body.get("targets", [])
                    parent._run_on_main(parent.bridge.restore_speed_after_input)
                    primary = targets[0] if targets else None
                    sid = primary.get("id") if isinstance(primary, dict) else (str(primary) if primary else "")
                    tname = (primary.get("name") or primary.get("firstName") or "Персонаж") if isinstance(primary, dict) else "Персонаж"
                    if not sid:
                        self._send_json({"ok": False, "status": "failed", "reasonCode": "no_target", "reasonText": "Не выбран собеседник."})
                        return
                    res = parent._run_on_main(lambda s=sid, n=tname: parent.bridge.begin_approach(s, n))
                    self._send_json(res or {"ok": False, "status": "failed", "reasonCode": "error", "reasonText": "Не удалось начать подход."})
                    return

                if path == "/api/lot/approach/cancel":
                    res = parent._run_on_main(lambda: parent.bridge.cancel_approach(cancel_in_game=True))
                    self._send_json(res or {"ok": True})
                    return

                if path == "/api/lot/approach/clear":
                    aid = body.get("approachId")
                    res = parent._run_on_main(lambda a=aid: parent.bridge.clear_approach(a))
                    self._send_json(res or {"ok": True})
                    return

                if path == "/api/lot/say":
                    raw_targets = body.get("targets", [])
                    chk = parent._run_on_main(lambda: parent.bridge.check_lot_targets(raw_targets)) or {"valid": raw_targets, "departed": []}
                    valid_targets = chk.get("valid") or []
                    departed = chk.get("departed") or []
                    if not valid_targets and departed:
                        parent._run_on_main(parent.bridge.restore_speed_after_input)
                        dep_name = departed[0].get("name", "Персонаж")
                        self._send_json({
                            "ok": False,
                            "ended": True,
                            "reason": departed[0].get("reason", "departed"),
                            "error": "{} уже ушёл(ла) слишком далеко — разговор на участке завершён.".format(dep_name),
                        })
                        return

                    # Immediately bring valid targets into a shared SocialGroup so they meet and stay talking
                    for vt in valid_targets:
                        vsid = vt.get("id") if isinstance(vt, dict) else str(vt)
                        if vsid:
                            parent._run_on_main(lambda s=vsid: parent.bridge.ensure_sims_chatting(s, force=False))

                    ai_replies = None
                    if parent.backend:
                        ai_res = parent.backend.post("/api/ai/lot", {
                            "targets": valid_targets,
                            "text": body.get("text", ""),
                            "topic": body.get("topic", ""),
                            "tone": body.get("tone", ""),
                            "activeSim": game.get("activeSim", {}),
                            "gameTime": game_time,
                            "lotName": lot_name,
                            "scene": {
                                "timeOfDay": game.get("clock", {}).get("timeOfDay", ""),
                                "nearbySims": game.get("lot", {}).get("nearbySims", []),
                            },
                        }, timeout=22.0)
                        # Restore game speed BEFORE executing animations so Sims start moving & reacting right away
                        parent._run_on_main(parent.bridge.restore_speed_after_input)
                        if ai_res and ai_res.get("ok"):
                            ai_replies = ai_res.get("replies")
                            for rr in (ai_replies or []):
                                f_d = rr.get("friendshipDelta", 0)
                                r_d = rr.get("romanceDelta", 0)
                                act = rr.get("action", "none")
                                sid = rr.get("simId")
                                if (f_d or r_d) and sid:
                                    parent._run_on_main(lambda s=sid, fd=f_d, rd=r_d: parent.bridge.apply_relationship_delta(s, fd, rd))
                                if sid:
                                    parent._run_on_main(lambda s=sid, a=act: parent.bridge.execute_sim_action(s, a))
                                emo = rr.get("emotion")
                                if emo and sid:
                                    parent._run_on_main(lambda s=sid, e=emo: parent.bridge.apply_emotion_buff(s, e))
                    else:
                        parent._run_on_main(parent.bridge.restore_speed_after_input)
                    res = parent.store.send_lot_say(
                        targets=valid_targets,
                        text=body.get("text", ""),
                        active_sim_name=active_name,
                        game_time=game_time,
                        lot_name=lot_name,
                        ai_replies=ai_replies,
                    )
                    self._send_json(res)
                    return

                if path == "/api/promises/status":
                    pid = body.get("promiseId")
                    st = body.get("status", "kept")
                    sid = body.get("simId")
                    if parent.backend:
                        b_res = parent.backend.post("/api/promises/status", {"promiseId": pid, "status": st}, timeout=3.0)
                        parent._backend_cache["ts"] = 0
                    if sid:
                        delta = 5 if st == "kept" else (-5 if st == "broken" else 0)
                        if delta:
                            parent._run_on_main(lambda: parent.bridge.apply_relationship_delta(sid, delta, 0))
                    self._send_json({"ok": True, "status": st})
                    return

                if path == "/api/sim/bring_closer":
                    sid = body.get("simId")
                    res = parent._run_on_main(lambda: parent.bridge.bring_sim_closer(sid))
                    self._send_json(res or {"ok": False})
                    return

                if path == "/api/autonomy/trigger":
                    kind = body.get("kind", "auto")
                    started = parent.autonomy.trigger_async(kind=kind) if parent.autonomy else False
                    self._send_json({"ok": True, "started": started, "kind": kind})
                    return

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

                if path == "/api/viewport":
                    res = parent.bridge.set_viewport(body.get("width"), body.get("height"))
                    self._send_json(res or {"ok": False})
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

                if path == "/api/photos/capture":
                    photo = parent.store.capture_demo_photo(
                        mode=body.get("mode", "photo"),
                        lot_name=lot_name,
                        game_time=game_time,
                        participants=body.get("participants") or [active_name],
                        image_file=body.get("imageFile"),
                    )
                    self._send_json({"ok": True, "photo": photo})
                    return

                if path == "/api/photos/action":
                    res = parent.store.photo_action(body.get("photoId"), body.get("action"))
                    self._send_json(res)
                    return

                if path == "/api/profile/bio":
                    res = parent.store.save_bio(body.get("simId"), body.get("bio", ""))
                    self._send_json(res)
                    return

                if path == "/api/notes/save":
                    sc = body.get("scope", "world")
                    txt = body.get("text", "")
                    res = parent.store.save_note(sc, txt)
                    if parent.backend:
                        parent.backend.post("/api/notes/save", {"scope": sc, "text": txt}, timeout=2.5)
                    self._send_json(res)
                    return

                if path == "/api/rooms/create":
                    if parent.backend:
                        b_res = parent.backend.post("/api/rooms/create", {"name": body.get("name"), "topic": body.get("topic"), "host": active_name}, timeout=3.0)
                        if b_res and b_res.get("ok"):
                            parent._backend_cache["ts"] = 0
                            self._send_json(b_res)
                            return
                    room = parent.store.create_room(body.get("name"), body.get("topic"), active_name)
                    self._send_json({"ok": True, "room": room})
                    return

                if path == "/api/rooms/join":
                    if parent.backend:
                        b_res = parent.backend.post("/api/rooms/join", {"roomId": body.get("roomId"), "memberName": active_name}, timeout=3.0)
                        if b_res and b_res.get("ok"):
                            parent._backend_cache["ts"] = 0
                            self._send_json(b_res)
                            return
                    self._send_json({"ok": False})
                    return

                if path == "/api/rooms/message":
                    if parent.backend:
                        b_res = parent.backend.post("/api/rooms/message", {"roomId": body.get("roomId"), "author": active_name, "text": body.get("text", "")}, timeout=3.0)
                        if b_res and b_res.get("ok"):
                            parent._backend_cache["ts"] = 0
                            self._send_json(b_res)
                            return
                    self._send_json({"ok": False})
                    return

                if path == "/api/timers/create":
                    timer = parent.store.create_timer(body.get("title"), body.get("minutes"))
                    self._send_json({"ok": True, "timer": timer})
                    return

                if path == "/api/social/post":
                    if parent.backend:
                        b_res = parent.backend.post("/api/feed/post", {
                            "author": active_name,
                            "authorId": game.get("activeSim", {}).get("id", ""),
                            "lot": lot_name,
                            "text": body.get("text", ""),
                            "tab": body.get("tab", "for_you"),
                            "imageUrl": body.get("imageUrl"),
                            "contacts": game.get("contacts", [])[:5],
                        }, timeout=12.0)
                        if b_res and b_res.get("ok"):
                            parent._backend_cache["ts"] = 0
                            self._send_json(b_res)
                            return
                    post = parent.store.create_social_post(active_name, lot_name, body.get("text", ""))
                    self._send_json({"ok": True, "post": post})
                    return

                if path == "/api/social/like":
                    if parent.backend:
                        b_res = parent.backend.post("/api/feed/like", {"postId": body.get("postId")}, timeout=3.0)
                        if b_res and b_res.get("ok"):
                            parent._backend_cache["ts"] = 0
                            self._send_json(b_res)
                            return
                    self._send_json({"ok": False})
                    return

                if path == "/api/social/comment":
                    if parent.backend:
                        b_res = parent.backend.post("/api/feed/comment", {"postId": body.get("postId"), "author": active_name, "text": body.get("text", "")}, timeout=3.0)
                        if b_res and b_res.get("ok"):
                            parent._backend_cache["ts"] = 0
                            self._send_json(b_res)
                            return
                    self._send_json({"ok": False})
                    return

                if path == "/api/ai/relationship":
                    target = body.get("targetSim") or {}
                    with parent.store.lock:
                        tid = str(target.get("id", ""))
                        rel_diary = [d for d in parent.store.data.get("diary", []) if tid in (d.get("simIds") or [])][:12]
                    if parent.backend:
                        b_res = parent.backend.post("/api/ai/relationship", {
                            "targetSim": target,
                            "activeSim": game.get("activeSim", {}),
                            "diaryEntries": rel_diary,
                        }, timeout=22.0)
                        if b_res and b_res.get("ok"):
                            self._send_json(b_res)
                            return
                    self._send_json({
                        "ok": True,
                        "memory": {
                            "simId": str(target.get("id", "")),
                            "relationshipSummary": "Локальная сводка: {} записей в дневнике с {}.".format(len(rel_diary), target.get("name", "персонажем")),
                            "turningPoints": [{"title": "Живое общение", "detail": d.get("text", "")[:80], "gameTime": d.get("gameTime", "")} for d in rel_diary[:3]],
                            "facts": [],
                            "mode": "fallback",
                        },
                    })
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

                if path == "/api/bank/transfer":
                    amt = abs(int(body.get("amount") or 100))
                    is_live = bool(parent.store.data["settings"].get("bankLiveMode", False))
                    target_id = body.get("simId")
                    if is_live:
                        f_res = parent._run_on_main(lambda: parent.bridge.modify_household_funds(-amt, target_sim_id=target_id))
                        if not (f_res and f_res.get("ok")):
                            self._send_json({"ok": False, "error": (f_res or {}).get("error", "Не удалось выполнить перевод.")})
                            return
                        if target_id:
                            parent._run_on_main(lambda: parent.bridge.apply_relationship_delta(target_id, 3, 0))
                    tx = parent.store.demo_bank_transfer(body.get("person"), amt, is_live=is_live, title=body.get("title"))
                    self._send_json({"ok": True, "tx": tx, "live": is_live})
                    return

                if path == "/api/bank/loan_take":
                    amt = max(100, abs(int(body.get("amount") or 1000)))
                    is_live = bool(parent.store.data["settings"].get("bankLiveMode", False))
                    if is_live:
                        f_res = parent._run_on_main(lambda: parent.bridge.modify_household_funds(amt))
                        if not (f_res and f_res.get("ok")):
                            self._send_json({"ok": False, "error": (f_res or {}).get("error", "Не удалось зачислить займ.")})
                            return
                    loan, tx = parent.store.take_loan(body.get("title"), amt, is_live=is_live)
                    self._send_json({"ok": True, "loan": loan, "tx": tx, "live": is_live})
                    return

                if path == "/api/bank/loan_pay":
                    amt = max(50, abs(int(body.get("amount") or 250)))
                    is_live = bool(parent.store.data["settings"].get("bankLiveMode", False))
                    if is_live:
                        f_res = parent._run_on_main(lambda: parent.bridge.modify_household_funds(-amt))
                        if not (f_res and f_res.get("ok")):
                            self._send_json({"ok": False, "error": (f_res or {}).get("error", "Недостаточно средств для платежа.")})
                            return
                    loan, tx = parent.store.pay_loan(body.get("loanId"), amt, is_live=is_live)
                    self._send_json({"ok": True, "loan": loan, "tx": tx, "live": is_live})
                    return

                if path == "/api/history/clear":
                    res = parent.store.clear_history()
                    self._send_json(res)
                    return

                if path == "/api/demo/incoming_call":
                    contacts = game.get("contacts", [])
                    caller = contacts[0] if contacts else {
                        "id": "demo_elena",
                        "name": "Елена Соколова",
                        "mood": "Счастье",
                        "accent": "#ec6b8a",
                    }
                    parent.store.push_event("incoming_call", {"caller": caller})
                    self._send_json({"ok": True, "caller": caller})
                    return

                if path == "/api/demo/open_sim_menu":
                    contacts = game.get("contacts", [])
                    target = None
                    tid = str(body.get("simId", ""))
                    for c in contacts:
                        if c["id"] == tid:
                            target = c
                            break
                    if target is None and contacts:
                        target = contacts[0]
                    if target:
                        parent.store.push_event("open_sim_menu", {"sim": target})
                    self._send_json({"ok": True, "sim": target})
                    return

                self._send_json({"ok": False, "error": "Unknown endpoint"}, code=404)

        try:
            self._server = ThreadedHTTPServer((self.host, self.port), Handler)
            self._thread = threading.Thread(target=self._server.serve_forever, name="SimPulseHTTP", daemon=True)
            self._thread.start()
        except Exception:
            self._server = None

    def stop(self):
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
