# -*- coding: utf-8 -*-
import json
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import urlparse

from simpulse import ru_grammar
from simpulse import visits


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
    def __init__(self, store, bridge, ui_dir, host="127.0.0.1", port=41937, main_thread_runner=None, main_thread_async=None, backend=None, portraits=None, autonomy=None):
        self.store = store
        self.bridge = bridge
        self.ui_dir = ui_dir
        self.host = host
        self.port = port
        self.main_thread_runner = main_thread_runner
        self.main_thread_async = main_thread_async
        self.backend = backend
        self.portraits = portraits
        self.autonomy = autonomy
        self._server = None
        self._thread = None
        self._backend_refreshing = False
        self._backend_lock = threading.RLock()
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
        if hasattr(self.bridge, "set_visit_status_callback"):
            self.bridge.set_visit_status_callback(self._on_visit_status_changed)

    def _on_visit_status_changed(self, visit_id, status, detail=""):
        """Automatically syncs visit-linked promises when TS4 confirms arrival or failure."""
        if not self.backend or not visit_id:
            return
        mapped = "kept_auto" if status == "arrived" else ("broken" if status == "failed" else None)
        if not mapped:
            return
        def _sync():
            try:
                self.backend.post("/api/promises/sync_visit", {
                    "visitId": str(visit_id),
                    "status": mapped,
                    "statusDetail": str(detail or ""),
                }, timeout=3.0)
                self._backend_cache["ts"] = 0
            except Exception:
                pass
        threading.Thread(target=_sync, name="SimPulsePromiseSync", daemon=True).start()

    def _check_auto_promises_async(self, promises):
        if not self.backend or not promises:
            return
        pending_auto = [p for p in promises if isinstance(p, dict) and p.get("status") == "pending" and p.get("kind") == "cooking"]
        if not pending_auto:
            return
        def _run_chk():
            confirmed_ids = self.bridge.check_auto_activity_promises(pending_auto)
            if confirmed_ids:
                def _post_done():
                    for pid in confirmed_ids:
                        try:
                            self.backend.post("/api/promises/status", {
                                "promiseId": pid,
                                "status": "kept_auto",
                                "statusDetail": "Выполнено игрой · готовка началась",
                            }, timeout=3.0)
                        except Exception:
                            pass
                    self._backend_cache["ts"] = 0
                threading.Thread(target=_post_done, name="SimPulseAutoPromiseDone", daemon=True).start()
        self._run_on_main_async(_run_chk)

    def _refresh_backend_cache_worker(self):
        try:
            b = self.backend.get("/api/bundle", timeout=1.5)
            if b and b.get("ok"):
                h = b.get("health") or {"connected": True, "aiReady": False, "url": self.backend.base_url}
                with self._backend_lock:
                    self._backend_cache = {
                        "ts": time.time(),
                        "health": h,
                        "feed": b.get("posts"),
                        "trends": b.get("trends"),
                        "notifications": b.get("notifications"),
                        "rooms": b.get("rooms"),
                        "rumors": b.get("rumors"),
                        "promises": b.get("promises"),
                    }
                self._check_auto_promises_async(b.get("promises"))
                return
            h = self.backend.health()
            feed = trends = notifications = rooms = rumors = promises = None
            if h.get("connected"):
                f_res = self.backend.get("/api/feed", timeout=1.2)
                if f_res and f_res.get("ok"):
                    feed = f_res.get("posts")
                    trends = f_res.get("trends")
                    notifications = f_res.get("notifications")
                r_res = self.backend.get("/api/rooms", timeout=1.2)
                if r_res and r_res.get("ok"):
                    rooms = r_res.get("rooms")
                rm_res = self.backend.get("/api/rumors", timeout=1.2)
                if rm_res and rm_res.get("ok"):
                    rumors = rm_res.get("rumors")
                pr_res = self.backend.get("/api/promises", timeout=1.2)
                if pr_res and pr_res.get("ok"):
                    promises = pr_res.get("promises")
            with self._backend_lock:
                self._backend_cache = {
                    "ts": time.time(), "health": h, "feed": feed, "trends": trends,
                    "notifications": notifications, "rooms": rooms, "rumors": rumors, "promises": promises,
                }
        except Exception:
            pass
        finally:
            with self._backend_lock:
                self._backend_refreshing = False

    def _get_backend_snapshot(self):
        """Non-blocking cache read: triggers single-request /api/bundle refresh in background so GET /api/state stays < 2ms."""
        if self.backend is None:
            return self._backend_cache
        now = time.time()
        with self._backend_lock:
            snap = dict(self._backend_cache)
            stale = (now - snap["ts"] >= 2.5)
            if stale and not self._backend_refreshing:
                self._backend_refreshing = True
                t = threading.Thread(target=self._refresh_backend_cache_worker, name="SimPulseBackendSync", daemon=True)
                t.start()
        return snap

    def _run_on_main(self, fn):
        if self.main_thread_runner is not None:
            return self.main_thread_runner(fn)
        return fn()

    def _run_on_main_async(self, fn):
        if self.main_thread_async is not None:
            self.main_thread_async(fn)
        else:
            self._run_on_main(fn)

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
                    diag = parent.bridge.get_diagnostics()
                    self._send_json({
                        "ok": True,
                        "mod": "SimPulse",
                        "interactionInjected": is_injected(),
                        "useNativeSimMenu": bool(parent.store.data.get("settings", {}).get("useNativeSimMenu", False)),
                        "cachedPortraits": len(parent.portraits.cached_sim_ids()) if parent.portraits else 0,
                        "lastActionDebug": getattr(parent.bridge, "_last_action_debug", {}),
                        "recentDiagnostics": diag["diagnostics"][-10:],
                        "recentNotifications": diag["notifications"][-10:],
                        "ts": time.time(),
                    })
                    return

                if path == "/api/diagnostics":
                    self._send_json({"ok": True, **parent.bridge.get_diagnostics()})
                    return

                if path.startswith("/api/portrait/"):
                    sim_id = path[len("/api/portrait/"):].replace(".jpg", "").replace(".png", "").strip()
                    raw = parent.portraits.get_portrait_bytes(sim_id) if parent.portraits else None
                    if raw:
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(len(raw)))
                        self.send_header("Cache-Control", "public, max-age=300")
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
                    ww_installed = False
                    try:
                        from simpulse.ww_integration import is_wickedwhims_installed
                        ww_installed = bool(is_wickedwhims_installed())
                    except Exception:
                        ww_installed = False
                    with parent.store.lock:
                        payload = {
                            "game": game,
                            "backend": bk["health"],
                            "wickedWhimsInstalled": ww_installed,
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
                            "scheduledVisits": parent.store.data.get("scheduledVisits", []),
                            "approach": parent.bridge.get_approach_state(),
                            "phoneCall": parent.bridge.get_phone_call_state(),
                            "events": parent.store.pop_events(),
                        }
                    self._send_json(payload)
                    return

                if path == "/api/anchors":
                    self._send_json(parent.bridge.get_anchors())
                    return

                if path == "/api/sim/profile":
                    from urllib.parse import parse_qs
                    qs = parse_qs(parsed.query)
                    sid = (qs.get("simId") or [""])[0].strip()
                    p_res = parent._run_on_main(lambda s=sid: parent.bridge.get_sim_profile(s)) or {"ok": False, "profile": None}
                    self._send_json(p_res)
                    return

                if path == "/api/sim/relations":
                    from urllib.parse import parse_qs
                    qs = parse_qs(parsed.query)
                    sid = (qs.get("simId") or [""])[0].strip()
                    rel_res = parent._run_on_main(lambda s=sid: parent.bridge.get_sim_relationships(s)) or {"ok": False, "subject": {"id": sid, "name": "Персонаж"}, "links": []}
                    subj = rel_res.get("subject") or {"id": sid}
                    subj_id = str(subj.get("id") or sid)
                    active_id = str((parent.bridge.get_snapshot().get("activeSim") or {}).get("id") or "")
                    bk = parent._get_backend_snapshot()
                    rumors_all = bk.get("rumors") or []
                    with parent.store.lock:
                        diary_all = list(parent.store.data.get("diary") or [])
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
                    if body.get("useNativeSimMenu") is True:
                        parent.store.push_event("close_sim_menu", {"reason": "native_mode_enabled", "ts": time.time()})
                    self._send_json({"ok": True, "settings": updated})
                    return

                if path == "/api/notify":
                    ev_id = body.get("eventId") or "ui_{}".format(int(time.time() * 1000))
                    title = body.get("title") or "SimPulse"
                    msg = body.get("body") or ""
                    sid = body.get("simId")
                    urg = body.get("urgency") or "default"
                    res = parent._run_on_main(lambda: parent.bridge.show_native_notification(ev_id, title, msg, sim_id=sid, urgency=urg))
                    self._send_json(res or {"ok": True})
                    return

                if path == "/api/sim/profile":
                    from urllib.parse import parse_qs
                    qs = parse_qs(parsed.query)
                    sid = (qs.get("simId") or [""])[0].strip()
                    p_res = parent._run_on_main(lambda s=sid: parent.bridge.get_sim_profile(s)) or {"ok": False, "profile": None}
                    self._send_json(p_res)
                    return

                if path == "/api/sim/relations":
                    from urllib.parse import parse_qs
                    qs = parse_qs(parsed.query)
                    sid = (qs.get("simId") or [""])[0].strip()
                    rel_res = parent._run_on_main(lambda s=sid: parent.bridge.get_sim_relationships(s)) or {"ok": False, "subject": {"id": sid, "name": "Персонаж"}, "links": []}
                    subj = rel_res.get("subject") or {"id": sid}
                    subj_id = str(subj.get("id") or sid)
                    active_id = str((parent.bridge.get_snapshot().get("activeSim") or {}).get("id") or "")
                    bk = parent._get_backend_snapshot()
                    rumors_all = bk.get("rumors") or []
                    with parent.store.lock:
                        diary_all = list(parent.store.data.get("diary") or [])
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
                    contacts = game.get("contacts") or []
                    if parent.backend:
                        res = parent.backend.post("/api/ai/story", {
                            "targetSim": target,
                            "activeSim": game.get("activeSim", {}),
                            "contacts": contacts,
                            "lotName": lot_name,
                            "gameTime": game_time,
                        }, timeout=24.0)
                        if res and res.get("ok"):
                            self._send_json(res)
                            return
                    active = game.get("activeSim") or {"id": "active", "name": "Активный сим", "firstName": "Игрок"}
                    is_self = str(target.get("id", "")) == str(active.get("id", ""))
                    acqs = [c for c in contacts if str(c.get("id", "")) != str(active.get("id", "")) and (c.get("isAcquaintance") or c.get("hasRelationship"))]
                    proposer = (acqs[0] if (is_self and acqs) else (active if is_self else target)) or target
                    p_name = proposer.get("name") or "Знакомый сим"
                    p_first = proposer.get("firstName") or p_name.split(" ")[0]
                    r_name = active.get("name") or "Активный сим"
                    r_first = active.get("firstName") or r_name.split(" ")[0]
                    self._send_json({
                        "ok": True,
                        "moment": {
                            "id": "story-local-" + str(int(time.time())),
                            "proposerId": str(proposer.get("id", "")),
                            "proposerName": p_name,
                            "proposerFirstName": p_first,
                            "proposerGender": proposer.get("gender"),
                            "recipientId": str(active.get("id", "")),
                            "recipientName": r_name,
                            "recipientFirstName": r_first,
                            "isSolo": bool(is_self and not acqs),
                            "location": "Домашний участок",
                            "title": "Встреча с {}".format(p_first),
                            "proposal": "{} предлагает {} зайти сегодня в гости к 19:00 или договориться вместе приготовить ужин.".format(p_name, r_first),
                            "choices": [
                                {
                                    "id": "accept_visit",
                                    "label": "Пригласить {} домой сегодня в 19:00".format(p_first),
                                    "outcomeLabel": "Запланирует реальный визит на 19:00, создаст авто-план и +3 к дружбе",
                                    "effectType": "schedule_visit",
                                    "visitDestination": "home",
                                    "visitHour": 19,
                                    "visitMinute": 0,
                                    "promiseTitle": "{} зайдёт в гости к 19:00".format(p_first),
                                    "friendshipDelta": 3,
                                },
                                {
                                    "id": "make_plan",
                                    "label": "Договориться приготовить ужин вместе",
                                    "outcomeLabel": "Добавит отдельный план «Приготовить ужин вместе» и +2 к дружбе",
                                    "effectType": "create_promise",
                                    "promiseTitle": "Приготовить ужин вместе с {}".format(p_first),
                                    "friendshipDelta": 2,
                                },
                                {
                                    "id": "decline",
                                    "label": "Вежливо перенести на другой день",
                                    "outcomeLabel": "Сохранит отказ без новых планов (-1 к дружбе)",
                                    "effectType": "decline",
                                    "friendshipDelta": -1,
                                },
                            ],
                            "mode": "fallback",
                        },
                    })
                    return

                if path == "/api/story/choose":
                    choice = body.get("choice") or {}
                    moment = body.get("moment") or {}
                    eff = str(choice.get("effectType") or "decline")
                    proposer_id = str(moment.get("proposerId") or body.get("simId") or "").strip()
                    proposer_name = moment.get("proposerName") or body.get("simName") or "Сим"
                    proposer_first = moment.get("proposerFirstName") or proposer_name.split(" ")[0]
                    proposer_gender = moment.get("proposerGender")
                    req_delta = int(choice.get("friendshipDelta") or 0)
                    applied_delta = 0
                    created_visit = None
                    created_promise = None
                    result_parts = []

                    if proposer_id and req_delta and proposer_id != str((game.get("activeSim") or {}).get("id", "")):
                        d_res = parent._run_on_main(lambda: parent.bridge.apply_relationship_delta(proposer_id, req_delta, 0)) or {}
                        applied_delta = int(d_res.get("appliedFriendshipDelta") or 0)

                    if eff == "schedule_visit" and proposer_id:
                        clk = game.get("clock") or {}
                        cur_abs = int(clk.get("absDay", 0) or 0)
                        cur_h = int(clk.get("hour", 12) or 12)
                        cur_m = int(clk.get("minute", 0) or 0)
                        vh = int(choice.get("visitHour") if choice.get("visitHour") is not None else 19)
                        vm = int(choice.get("visitMinute") if choice.get("visitMinute") is not None else 0)
                        cur_total = cur_abs * 1440 + cur_h * 60 + cur_m
                        target_abs = cur_abs
                        day_lbl = "сегодня"
                        if target_abs * 1440 + vh * 60 + vm <= cur_total + 15:
                            target_abs = cur_abs + 1
                            day_lbl = "завтра"
                        tid = "dm_" + proposer_id
                        with parent.store.lock:
                            if tid not in parent.store.data["threads"]:
                                parent.store.data["threads"][tid] = {
                                    "id": tid, "title": proposer_name, "isGroup": False,
                                    "participants": [{"id": proposer_id, "name": proposer_name, "firstName": proposer_first, "gender": proposer_gender}],
                                    "unread": 0, "messages": [],
                                }
                        vis_rec = {
                            "simId": proposer_id,
                            "simName": proposer_name,
                            "simFirstName": proposer_first,
                            "simGender": proposer_gender,
                            "threadId": tid,
                            "destinationType": choice.get("visitDestination") or "home",
                            "locationLabel": lot_name if game.get("lot", {}).get("isHomeLot") else "Домашний участок",
                            "dayLabel": day_lbl,
                            "timeLabel": "{:02d}:{:02d}".format(vh, vm),
                            "displayWhen": "{}, {:02d}:{:02d}".format(day_lbl, vh, vm),
                            "targetAbsDay": target_abs,
                            "targetHour": vh,
                            "targetMinute": vm,
                            "targetTotalMinutes": target_abs * 1440 + vh * 60 + vm,
                            "isImmediate": False,
                        }
                        created_visit = parent.store.upsert_scheduled_visit(vis_rec)
                        parent.store.append_thread_system_message(
                            tid,
                            "Визит запланирован на {}".format(created_visit["displayWhen"]),
                            msg_type="system_visit",
                            visit_id=created_visit["id"],
                            visit_status="scheduled",
                            game_time=game_time,
                        )
                        if parent.backend:
                            p_title = choice.get("promiseTitle") or "{} зайдёт в гости ({})".format(proposer_first, created_visit["displayWhen"])
                            p_res = parent.backend.post("/api/promises/create", {
                                "simId": proposer_id,
                                "simName": proposer_name,
                                "actorSimId": str((game.get("activeSim") or {}).get("id", "")),
                                "actorSimName": active_name,
                                "title": p_title,
                                "gameTime": game_time,
                                "kind": "visit",
                                "verifyMode": "auto_visit",
                                "linkedVisitId": created_visit["id"],
                                "status": "scheduled",
                                "statusDetail": "Запланирован визит на {} (подтвердится игрой)".format(created_visit["displayWhen"]),
                            }, timeout=3.0)
                            if p_res and p_res.get("ok"):
                                created_promise = p_res.get("promise")
                                parent._backend_cache["ts"] = 0
                        parent._run_on_main_async(lambda sv=created_visit: parent.bridge.show_native_notification(
                            "story_visit_" + str(sv["id"]), "Визит запланирован",
                            "{} придёт {}.".format(sv["simFirstName"], sv["displayWhen"]), sim_id=sv["simId"],
                        ))
                        result_parts.append("Запланирован визит на {} (подтвердится автоматически при прибытии)".format(created_visit["displayWhen"]))

                    elif eff == "create_promise":
                        p_title = choice.get("promiseTitle") or choice.get("label") or "Совместный план"
                        if parent.backend:
                            p_res = parent.backend.post("/api/promises/create", {
                                "simId": proposer_id or str((game.get("activeSim") or {}).get("id", "")),
                                "simName": proposer_name,
                                "actorSimId": str((game.get("activeSim") or {}).get("id", "")),
                                "actorSimName": active_name,
                                "title": p_title,
                                "gameTime": game_time,
                            }, timeout=3.0)
                            if p_res and p_res.get("ok"):
                                created_promise = p_res.get("promise")
                                parent._backend_cache["ts"] = 0
                        result_parts.append("Создан план «{}» в разделе «Обещания и планы»".format(p_title))

                    elif eff == "start_chat" and proposer_id:
                        c_res = parent._run_on_main(lambda: parent.bridge.ensure_sims_chatting(proposer_id, force=True))
                        result_parts.append("Запущен разговор на участке" if (c_res and c_res.get("ok")) else "Персонаж сейчас не рядом для очного разговора")
                    else:
                        result_parts.append("Выбор сохранён без новых планов")

                    if applied_delta != 0:
                        result_parts.append("дружба {}{}".format("+" if applied_delta > 0 else "", applied_delta))

                    self._send_json({
                        "ok": True,
                        "resultText": " · ".join(result_parts),
                        "appliedFriendshipDelta": applied_delta,
                        "createdVisit": created_visit,
                        "createdPromise": created_promise,
                    })
                    return

                if path == "/api/chat/send":
                    t_req0 = time.time()
                    ai_reply = None
                    ai_replies = None
                    backend_timings = {}
                    is_grp = bool(body.get("isGroup", False))
                    parts = body.get("participants", [])
                    rel_deltas = []
                    tid = body.get("threadId", "default")
                    primary_part = parts[0] if parts else {}
                    primary_sid = str(primary_part.get("id", "")) if isinstance(primary_part, dict) else ""
                    active_visits_for_sim = parent.store.get_active_visits_for_sim(primary_sid, thread_id=tid) if not is_grp else []
                    live_ctx = parent._run_on_main(lambda s=primary_sid: parent.bridge.get_live_dialogue_context(s)) if (primary_sid and not is_grp) else {}
                    fresh_active = dict(game.get("activeSim") or {})
                    if isinstance(live_ctx, dict) and live_ctx.get("activeSim"):
                        fresh_active.update(live_ctx["activeSim"])
                    fresh_parts = list(parts)
                    if not is_grp and fresh_parts and isinstance(fresh_parts[0], dict) and isinstance(live_ctx, dict) and live_ctx.get("targetSim"):
                        merged_p0 = dict(fresh_parts[0])
                        merged_p0.update(live_ctx["targetSim"])
                        fresh_parts[0] = merged_p0
                    t_bk0 = time.time()
                    if parent.backend and not body.get("simulateError"):
                        with parent.store.lock:
                            existing = parent.store.data["threads"].get(tid, {})
                            hist = [
                                m for m in (existing.get("messages", []) or [])
                                if isinstance(m, dict) and m.get("senderId") != "system" and m.get("type") != "system_visit"
                            ][-10:]
                        payload = {
                            "threadId": tid,
                            "participants": fresh_parts,
                            "isGroup": is_grp,
                            "text": body.get("text", ""),
                            "activeSim": fresh_active,
                            "gameTime": game_time,
                            "lotName": lot_name,
                            "scheduledVisits": active_visits_for_sim,
                            "conversationState": (live_ctx or {}).get("conversationState"),
                            "locationContext": (live_ctx or {}).get("locationContext"),
                            "previousActionOutcome": (live_ctx or {}).get("previousActionOutcome"),
                            "romanticEligibility": (live_ctx or {}).get("romanticEligibility"),
                            "scene": {
                                "timeOfDay": game.get("clock", {}).get("timeOfDay", ""),
                                "nearbySims": game.get("lot", {}).get("nearbySims", []),
                                "scheduledVisits": active_visits_for_sim,
                                "conversationState": (live_ctx or {}).get("conversationState"),
                                "locationContext": (live_ctx or {}).get("locationContext"),
                                "previousActionOutcome": (live_ctx or {}).get("previousActionOutcome"),
                                "romanticEligibility": (live_ctx or {}).get("romanticEligibility"),
                            },
                            "history": hist,
                        }
                        if is_grp and len(parts) >= 2:
                            ai_res = parent.backend.post("/api/ai/group_chat", payload, timeout=34.0)
                            if ai_res and ai_res.get("ok"):
                                ai_replies = ai_res.get("replies")
                                for rr in (ai_replies or []):
                                    resp_sim = rr.get("responder") or {}
                                    if resp_sim.get("id") and (rr.get("friendshipDelta") or rr.get("romanceDelta")):
                                        rel_deltas.append((resp_sim.get("id"), rr.get("friendshipDelta", 0), rr.get("romanceDelta", 0)))
                        else:
                            ai_res = parent.backend.post("/api/ai/chat", payload, timeout=26.0)
                            if ai_res and ai_res.get("ok"):
                                ai_reply = ai_res
                                backend_timings = ai_res.get("timings") or {}
                                f_d = ai_res.get("friendshipDelta", 0)
                                r_d = ai_res.get("romanceDelta", 0)
                                resp_sim = ai_res.get("responder") or (parts[0] if parts else {})
                                if (f_d or r_d) and resp_sim.get("id"):
                                    rel_deltas.append((resp_sim.get("id"), f_d, r_d))
                    backend_ms = int((time.time() - t_bk0) * 1000)
                    # Log AI outcome (ai vs fallback + reason) into SimPulseData/diagnostics.log
                    if not body.get("simulateError"):
                        ai_mode = (ai_reply or {}).get("mode", "local_fallback") if not is_grp else ("ai" if ai_replies else "local_fallback")
                        ai_reason = (ai_reply or {}).get("fallbackReason", "") if ai_reply else ("backend_unreachable_or_timeout" if parent.backend else "no_backend")
                        parent.bridge.log_diagnostic(
                            "ai", "chat", ai_mode,
                            "model={} latency={}ms reason={}".format((ai_reply or {}).get("model", ""), backend_ms, ai_reason or "ok"),
                            "AI chat reply",
                            {"simId": primary_sid, "threadId": tid, "historyLen": len(hist) if parent.backend else 0},
                        )
                    t_st0 = time.time()
                    res = parent.store.send_chat_message(
                        thread_id=body.get("threadId", "default"),
                        participants=parts,
                        title=body.get("title", "Чат"),
                        is_group=is_grp,
                        text=body.get("text", ""),
                        active_sim_name=active_name,
                        active_sim_gender=(game.get("activeSim") or {}).get("gender"),
                        game_time=game_time,
                        lot_name=lot_name,
                        invite_card=body.get("inviteCard"),
                        attachment=body.get("attachment"),
                        simulate_error=bool(body.get("simulateError", False)),
                        ai_reply=ai_reply,
                        ai_replies=ai_replies,
                    )
                    store_ms = int((time.time() - t_st0) * 1000)
                    # Detect invitation acceptance in DM -> schedule real TS4 visit & post chat confirmation immediately!
                    scheduled_visit = None
                    if res.get("ok") and not is_grp and not body.get("simulateError"):
                        replies_list = res.get("replies") or []
                        first_reply_text = str(replies_list[0].get("text", "")) if replies_list else ""
                        home_lot_label = lot_name if game.get("lot", {}).get("isHomeLot", False) else "Домашний участок"
                        parsed_inv = visits.parse_invitation(
                            body.get("text", ""),
                            clock_dict=game.get("clock", {}),
                            lot_name=lot_name,
                            home_lot_name=home_lot_label,
                            invite_card=body.get("inviteCard"),
                        )
                        if parsed_inv is None:
                            # Check previous user message in the same thread (within last 3 min) in case Sim just agreed on follow-up
                            with parent.store.lock:
                                th_msgs = list((parent.store.data.get("threads", {}).get(tid) or {}).get("messages", []))
                            now_s = int(time.time())
                            for prev_m in reversed(th_msgs[:-2]):
                                if prev_m.get("senderId") == "active" and (now_s - int(prev_m.get("ts") or 0)) <= 180:
                                    parsed_inv = visits.parse_invitation(
                                        prev_m.get("text", ""),
                                        clock_dict=game.get("clock", {}),
                                        lot_name=lot_name,
                                        home_lot_name=home_lot_label,
                                        invite_card=prev_m.get("inviteCard"),
                                    )
                                    break
                        is_immediate_btn = isinstance(body.get("inviteCard"), dict) and bool(body.get("inviteCard").get("immediate"))
                        if parsed_inv is not None and (
                            visits.did_sim_accept_invitation(first_reply_text, ai_reply)
                            or (is_immediate_btn and not visits.REFUSAL_RE.search(first_reply_text))
                        ):
                            target_contact = parent.bridge._find_contact_dict(primary_sid) or primary_part
                            sim_name = target_contact.get("name") or (replies_list[0].get("senderName") if replies_list else "Сим")
                            sim_first = target_contact.get("firstName") or str(sim_name).split(" ")[0]
                            vis_rec = dict(parsed_inv)
                            if is_immediate_btn:
                                vis_rec["isImmediate"] = True
                                vis_rec["displayWhen"] = "сейчас"
                            vis_rec.update({
                                "simId": primary_sid,
                                "simName": sim_name,
                                "simFirstName": sim_first,
                                "simGender": target_contact.get("gender"),
                                "threadId": tid,
                            })
                            scheduled_visit = parent.store.upsert_scheduled_visit(vis_rec)
                            confirm_text = (
                                "Приглашение отправлено — ожидаем прибытия {}…".format(sim_first)
                                if scheduled_visit.get("isImmediate")
                                else "Визит запланирован на {}".format(scheduled_visit["displayWhen"])
                            )
                            parent.store.append_thread_system_message(
                                tid,
                                confirm_text,
                                msg_type="system_visit",
                                visit_id=scheduled_visit["id"],
                                visit_status="summoning" if scheduled_visit.get("isImmediate") else "scheduled",
                                game_time=game_time,
                            )
                            with parent.store.lock:
                                res["thread"] = parent.store.data["threads"].get(tid, res.get("thread"))
                            res["scheduledVisit"] = scheduled_visit

                    # Verify & apply relationship deltas synchronously BEFORE returning chat reply!
                    if res.get("ok") and rel_deltas:
                        def _apply_chat_deltas(deltas=rel_deltas):
                            out_map = {}
                            for sid, fd, rd in deltas:
                                out_map[str(sid)] = parent.bridge.apply_relationship_delta(sid, fd, rd)
                            return out_map
                        applied_map = parent._run_on_main(_apply_chat_deltas) or {}
                        for rmsg in (res.get("replies") or []):
                            dinfo = applied_map.get(str(rmsg.get("senderId", "")))
                            if dinfo is not None:
                                rmsg["friendshipDelta"] = int(dinfo.get("appliedFriendshipDelta") or 0)
                                rmsg["romanceDelta"] = int(dinfo.get("appliedRomanceDelta") or 0)

                    # Also create an auto-verified visit promise when a visit is scheduled!
                    if scheduled_visit is not None and parent.backend:
                        try:
                            parent.backend.post("/api/promises/create", {
                                "simId": scheduled_visit["simId"],
                                "simName": scheduled_visit["simName"],
                                "actorSimId": str((game.get("activeSim") or {}).get("id", "")),
                                "actorSimName": active_name,
                                "title": "{} придёт в гости ({})".format(scheduled_visit["simFirstName"], scheduled_visit["displayWhen"]),
                                "gameTime": game_time,
                                "kind": "visit",
                                "verifyMode": "auto_visit",
                                "linkedVisitId": scheduled_visit["id"],
                                "status": "scheduled",
                                "statusDetail": "Ожидает прибытия на участок (подтвердится игрой)",
                            }, timeout=2.5)
                            parent._backend_cache["ts"] = 0
                        except Exception:
                            pass

                    # Non-blocking single-batch TS4 main-thread dispatch for native notifications & immediate visits!
                    if res.get("ok"):
                        replies_list = res.get("replies") or []
                        part_by_id = {str(p.get("id", "")): p for p in parts}
                        def _post_chat_effects(reps=replies_list, pmap=part_by_id, sv=scheduled_visit):
                            if sv is not None:
                                if sv.get("isImmediate"):
                                    parent.bridge.show_native_notification(
                                        "visit_sched_" + str(sv.get("id", "")),
                                        "Приглашение отправлено",
                                        "Ожидаем прибытия {} на участок.".format(sv.get("simFirstName", "Сим")),
                                        sim_id=sv.get("simId"),
                                    )
                                    parent.bridge.poll_scheduled_visits(force_immediate=True)
                                else:
                                    parent.bridge.show_native_notification(
                                        "visit_sched_" + str(sv.get("id", "")),
                                        "Визит запланирован",
                                        "{} придёт {} ({}).".format(sv.get("simFirstName", "Сим"), sv.get("displayWhen", ""), sv.get("locationLabel", "")),
                                        sim_id=sv.get("simId"),
                                    )
                            elif reps:
                                r0 = reps[0]
                                sid = str(r0.get("senderId", ""))
                                sim_obj = pmap.get(sid) or parent.bridge._find_contact_dict(sid) or {"id": sid, "name": r0.get("senderName", "Сим")}
                                parent.bridge.show_native_notification(
                                    "chat_reply_" + str(r0.get("id", "")),
                                    ru_grammar.sim_replied(sim_obj),
                                    str(r0.get("text", ""))[:160],
                                    sim_id=sid,
                                )
                        parent._run_on_main_async(_post_chat_effects)
                    total_ms = int((time.time() - t_req0) * 1000)
                    res["timings"] = {
                        "backendMs": backend_ms,
                        "storeMs": store_ms,
                        "totalMs": total_ms,
                        **backend_timings,
                    }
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

                if path == "/api/visit/invite":
                    sid = str(body.get("simId") or "").strip()
                    tid = body.get("threadId") or ("dm_" + sid)
                    if not sid:
                        self._send_json({"ok": False, "error": "Не указан сим для приглашения."})
                        return
                    target_contact = parent.bridge._find_contact_dict(sid) or {"id": sid, "name": body.get("simName") or "Сим"}
                    sim_name = target_contact.get("name") or "Сим"
                    sim_first = target_contact.get("firstName") or str(sim_name).split(" ")[0]
                    clk = game.get("clock", {})
                    cur_abs = int(clk.get("absDay", 0) or 0)
                    cur_h = int(clk.get("hour", 12) or 12)
                    cur_m = int(clk.get("minute", 0) or 0)
                    vis_rec = {
                        "simId": sid,
                        "simName": sim_name,
                        "simFirstName": sim_first,
                        "simGender": target_contact.get("gender"),
                        "threadId": tid,
                        "destinationType": "current_lot",
                        "locationLabel": lot_name,
                        "dayLabel": "сегодня",
                        "timeLabel": "{:02d}:{:02d}".format(cur_h, cur_m),
                        "displayWhen": "сейчас",
                        "targetAbsDay": cur_abs,
                        "targetHour": cur_h,
                        "targetMinute": cur_m,
                        "targetTotalMinutes": cur_abs * 1440 + cur_h * 60 + cur_m,
                        "isImmediate": True,
                    }
                    sv = parent.store.upsert_scheduled_visit(vis_rec)
                    parent.store.append_thread_system_message(
                        tid,
                        "Приглашение отправлено — ожидаем прибытия {}…".format(sim_first),
                        msg_type="system_visit",
                        visit_id=sv["id"],
                        visit_status="summoning",
                        game_time=game_time,
                    )
                    parent._run_on_main_async(lambda: parent.bridge.poll_scheduled_visits(force_immediate=True))
                    self._send_json({"ok": True, "visit": sv})
                    return

                if path == "/api/lot/approach":
                    targets = body.get("targets", [])
                    primary = targets[0] if targets else None
                    sid = primary.get("id") if isinstance(primary, dict) else (str(primary) if primary else "")
                    tname = (primary.get("name") or primary.get("firstName") or "Собеседник") if isinstance(primary, dict) else "Собеседник"
                    tgender = primary.get("gender") if isinstance(primary, dict) else None
                    if not sid:
                        self._send_json({"ok": False, "status": "failed", "reasonCode": "no_target", "reasonText": "Не удалось подойти к симу: не выбран собеседник."})
                        return
                    aid = parent.bridge.reserve_approach(sid, tname, tgender)
                    def _do_approach(s=sid, n=tname, g=tgender, a=aid):
                        parent.bridge.restore_speed_after_input()
                        return parent.bridge.begin_approach(s, n, g, approach_id=a)
                    res = parent._run_on_main(_do_approach)
                    if res is None:
                        # Main thread is still processing the queued action — keep tracking the SAME attempt instead of returning a false error!
                        self._send_json({
                            "ok": True,
                            "approachId": aid,
                            "status": "approaching",
                            "pendingMainThread": True,
                        })
                        return
                    self._send_json(res)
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
                    t_req0 = time.time()
                    raw_targets = body.get("targets", [])
                    t_pre0 = time.time()
                    # Single batched main-thread call: verify targets AND ensure chatting
                    def _pre_lot_say():
                        chk_res = parent.bridge.check_lot_targets(raw_targets) or {"valid": raw_targets, "departed": []}
                        vts = chk_res.get("valid") or []
                        if not vts and chk_res.get("departed"):
                            parent.bridge.restore_speed_after_input()
                            return chk_res
                        for vt in vts:
                            vsid = vt.get("id") if isinstance(vt, dict) else str(vt)
                            if vsid:
                                parent.bridge.ensure_sims_chatting(vsid, force=False)
                        return chk_res
                    chk = parent._run_on_main(_pre_lot_say) or {"valid": raw_targets, "departed": []}
                    bridge_pre_ms = int((time.time() - t_pre0) * 1000)
                    valid_targets = chk.get("valid") or []
                    departed = chk.get("departed") or []
                    if not valid_targets and departed:
                        dep = departed[0]
                        dep_contact = parent.bridge._find_contact_dict(dep.get("id")) or dep
                        err_msg = "Не удалось подойти к симу: {}".format(ru_grammar.sim_left_lot(dep_contact))
                        parent.bridge.log_diagnostic("confirm_say", "sim_Chat", "target_left_lot", "target departed before say", err_msg, {"simId": str(dep.get("id", ""))})
                        parent._run_on_main_async(lambda: parent.bridge.show_native_notification("lot_dep_{}_{}".format(dep.get("id"), int(time.time() // 2)), "Не удалось подойти к симу", "{} Реплика сохранена в черновике.".format(ru_grammar.sim_left_lot(dep_contact)), sim_id=dep.get("id")))
                        self._send_json({
                            "ok": False,
                            "ended": True,
                            "reason": dep.get("reason", "departed"),
                            "error": err_msg,
                        })
                        return

                    ai_replies = None
                    backend_timings = {}
                    primary_lot_sid = str(valid_targets[0].get("id", "")) if (valid_targets and isinstance(valid_targets[0], dict)) else ""
                    lot_pair_hist = parent.store.get_pair_history(primary_lot_sid, limit=10) if primary_lot_sid else []
                    lot_active_visits = parent.store.get_active_visits_for_sim(primary_lot_sid) if primary_lot_sid else []
                    user_say_text = body.get("text", "")
                    req_action = parent.bridge.detect_requested_action(user_say_text)

                    # Fetch live mood/relationship/conversationTone/room AND attempt explicit requested action FIRST!
                    def _pre_ctx_and_action(s=primary_lot_sid, act=req_action):
                        lctx = parent.bridge.get_live_dialogue_context(s) if s else {}
                        a_out = None
                        if s and act:
                            a_out = parent.bridge.execute_sim_action(
                                s, act,
                                conversation_state=(lctx or {}).get("conversationState"),
                                target_rel=(lctx or {}).get("targetSim"),
                            )
                        return lctx, a_out
                    live_lot_ctx, pre_action_outcome = parent._run_on_main(_pre_ctx_and_action) or ({}, None)

                    fresh_lot_active = dict(game.get("activeSim") or {})
                    if isinstance(live_lot_ctx, dict) and live_lot_ctx.get("activeSim"):
                        fresh_lot_active.update(live_lot_ctx["activeSim"])
                    fresh_lot_targets = list(valid_targets)
                    if fresh_lot_targets and isinstance(fresh_lot_targets[0], dict) and isinstance(live_lot_ctx, dict) and live_lot_ctx.get("targetSim"):
                        mt0 = dict(fresh_lot_targets[0])
                        mt0.update(live_lot_ctx["targetSim"])
                        fresh_lot_targets[0] = mt0

                    t_bk0 = time.time()
                    if parent.backend:
                        ai_res = parent.backend.post("/api/ai/lot", {
                            "targets": fresh_lot_targets,
                            "text": user_say_text,
                            "topic": body.get("topic", ""),
                            "tone": body.get("tone", ""),
                            "activeSim": fresh_lot_active,
                            "gameTime": game_time,
                            "lotName": lot_name,
                            "history": lot_pair_hist,
                            "scheduledVisits": lot_active_visits,
                            "conversationState": (live_lot_ctx or {}).get("conversationState"),
                            "locationContext": (live_lot_ctx or {}).get("locationContext"),
                            "actionOutcome": pre_action_outcome,
                            "previousActionOutcome": (live_lot_ctx or {}).get("previousActionOutcome"),
                            "romanticEligibility": (live_lot_ctx or {}).get("romanticEligibility"),
                            "scene": {
                                "timeOfDay": game.get("clock", {}).get("timeOfDay", ""),
                                "nearbySims": game.get("lot", {}).get("nearbySims", []),
                                "scheduledVisits": lot_active_visits,
                                "conversationState": (live_lot_ctx or {}).get("conversationState"),
                                "locationContext": (live_lot_ctx or {}).get("locationContext"),
                                "actionOutcome": pre_action_outcome,
                                "previousActionOutcome": (live_lot_ctx or {}).get("previousActionOutcome"),
                                "romanticEligibility": (live_lot_ctx or {}).get("romanticEligibility"),
                            },
                        }, timeout=26.0)
                        if ai_res and ai_res.get("ok"):
                            ai_replies = ai_res.get("replies")
                            backend_timings = ai_res.get("timings") or {}
                    backend_ms = int((time.time() - t_bk0) * 1000)
                    first_lot_rep = (ai_replies[0] if (ai_replies and len(ai_replies) > 0) else {}) or {}
                    parent.bridge.log_diagnostic(
                        "ai", "lot", first_lot_rep.get("mode", "local_fallback"),
                        "model={} latency={}ms reason={}".format(first_lot_rep.get("model", ""), backend_ms, first_lot_rep.get("fallbackReason", "") or ("ok" if ai_replies else "backend_unreachable_or_timeout")),
                        "AI lot reply",
                        {"simId": primary_lot_sid, "historyLen": len(lot_pair_hist), "room": ((live_lot_ctx or {}).get("locationContext") or {}).get("room", "")},
                    )

                    # Synchronously verify & apply AI-chosen actions and relationship deltas in TS4 BEFORE building bubbles!
                    verified_ai_replies = []
                    for rr in (ai_replies or []):
                        rr_copy = dict(rr)
                        sid = str(rr_copy.get("simId") or primary_lot_sid)
                        act = rr_copy.get("action") or "none"
                        f_d = int(rr_copy.get("friendshipDelta") or 0)
                        r_d = int(rr_copy.get("romanceDelta") or 0)
                        emo = rr_copy.get("emotion")

                        def _verify_one(s=sid, a=act, fd=f_d, rd=r_d, em=emo, pre_act=pre_action_outcome, lctx=live_lot_ctx):
                            parent.bridge.restore_speed_after_input()
                            act_res = pre_act if (pre_act is not None and s == primary_lot_sid) else None
                            if act_res is None and a and a != "none":
                                act_res = parent.bridge.execute_sim_action(
                                    s, a,
                                    conversation_state=(lctx or {}).get("conversationState"),
                                    target_rel=(lctx or {}).get("targetSim"),
                                )
                            delta_res = parent.bridge.apply_relationship_delta(s, fd, rd) if (fd or rd) else {"appliedFriendshipDelta": 0, "appliedRomanceDelta": 0}
                            if em and s:
                                parent.bridge.apply_emotion_buff(s, em)
                            return act_res, delta_res

                        act_res, delta_res = parent._run_on_main(_verify_one) or (None, {"appliedFriendshipDelta": 0, "appliedRomanceDelta": 0})
                        # Replace raw LLM deltas with TS4-verified applied deltas!
                        rr_copy["friendshipDelta"] = int((delta_res or {}).get("appliedFriendshipDelta") or 0)
                        rr_copy["romanceDelta"] = int((delta_res or {}).get("appliedRomanceDelta") or 0)
                        if act_res is not None:
                            rr_copy["actionAttempted"] = act_res.get("action") or act
                            rr_copy["actionConfirmed"] = bool(act_res.get("confirmed"))
                            if not act_res.get("confirmed"):
                                rr_copy["action"] = "none"
                                rr_copy["actionFailedReason"] = act_res.get("reasonText") or ""
                            else:
                                rr_copy["action"] = act_res.get("action") or act
                        verified_ai_replies.append(rr_copy)

                    res = parent.store.send_lot_say(
                        targets=fresh_lot_targets,
                        text=user_say_text,
                        active_sim_name=active_name,
                        active_sim_gender=(fresh_lot_active or {}).get("gender"),
                        game_time=game_time,
                        lot_name=lot_name,
                        ai_replies=verified_ai_replies if verified_ai_replies else None,
                        conversation_state=(live_lot_ctx or {}).get("conversationState"),
                        location_context=(live_lot_ctx or {}).get("locationContext"),
                        action_outcome=pre_action_outcome,
                    )

                    # Non-blocking main-thread notifications
                    bubbles_out = res.get("bubbles") or []
                    tgt_by_id = {str(t.get("id", "")): t for t in fresh_lot_targets if isinstance(t, dict)}
                    def _post_lot_notifs(bbls=bubbles_out, tmap=tgt_by_id):
                        parent.bridge.restore_speed_after_input()
                        for b in bbls:
                            sid = str(b.get("simId", ""))
                            sim_obj = tmap.get(sid) or parent.bridge._find_contact_dict(sid) or {"id": sid, "name": b.get("simName", "Сим")}
                            parent.bridge.show_native_notification(
                                "lot_reply_" + str(b.get("id", "")),
                                ru_grammar.sim_replied(sim_obj),
                                str(b.get("text", ""))[:160],
                                sim_id=sid,
                            )
                    parent._run_on_main_async(_post_lot_notifs)
                    res["timings"] = {
                        "bridgePreMs": bridge_pre_ms,
                        "backendMs": backend_ms,
                        "totalMs": int((time.time() - t_req0) * 1000),
                        **backend_timings,
                    }
                    self._send_json(res)
                    return

                if path == "/api/promises/status":
                    pid = body.get("promiseId")
                    st = body.get("status", "kept")
                    sid = body.get("simId")
                    detail = body.get("statusDetail", "")
                    if parent.backend:
                        parent.backend.post("/api/promises/status", {"promiseId": pid, "status": st, "statusDetail": detail}, timeout=3.0)
                        parent._backend_cache["ts"] = 0
                    applied_f = 0
                    if sid:
                        delta = 5 if st == "kept" else (-5 if st == "broken" else 0)
                        if delta:
                            d_res = parent._run_on_main(lambda: parent.bridge.apply_relationship_delta(sid, delta, 0)) or {}
                            applied_f = int(d_res.get("appliedFriendshipDelta") or 0)
                    self._send_json({"ok": True, "status": st, "appliedFriendshipDelta": applied_f})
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

                if path == "/api/camera/focus":
                    sid = body.get("simId")
                    res = parent._run_on_main(lambda: parent.bridge.focus_camera_on_sim(sid))
                    self._send_json(res or {"ok": False, "error": "Не удалось навести камеру."})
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
                    try:
                        amt = int(body.get("amount") or 0)
                    except Exception:
                        amt = 0
                    target_id = str(body.get("simId") or "").strip()
                    tkey = str(body.get("transferId") or "").strip()
                    if not tkey:
                        import uuid
                        tkey = "tr-" + uuid.uuid4().hex[:10]
                    f_res = parent._run_on_main(
                        lambda: parent.bridge.transfer_household_funds(target_id, amt, transfer_key=tkey, game_time=game_time)
                    )
                    if not (f_res and f_res.get("ok")):
                        self._send_json({"ok": False, "error": (f_res or {}).get("error", "Не удалось выполнить перевод.")})
                        return
                    tx = None
                    if not f_res.get("duplicate"):
                        tx = parent.store.record_bank_transfer(
                            transfer_key=tkey,
                            sim_id=target_id,
                            person=f_res.get("recipientName") or body.get("person") or "Сим",
                            amount=amt,
                            game_time=game_time,
                            balance_after=f_res.get("funds"),
                            title=body.get("title") or "Перевод симу",
                        )
                    self._send_json({
                        "ok": True,
                        "duplicate": bool(f_res.get("duplicate")),
                        "tx": tx,
                        "funds": f_res.get("funds"),
                        "reaction": f_res.get("reaction"),
                        "recipientName": f_res.get("recipientName"),
                        "recipientOnLot": bool(f_res.get("recipientOnLot")),
                        "friendshipDelta": f_res.get("friendshipDelta", 0),
                    })
                    return

                if path in ("/api/bank/loan_take", "/api/bank/loan_pay"):
                    self._send_json({"ok": False, "error": "Операция отключена — используйте реальные переводы бюджета семьи."})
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
                        "firstName": "Елена",
                        "gender": "female",
                        "mood": "Счастье",
                        "accent": "#ec6b8a",
                    }
                    ev_id = "demo_call_{}".format(int(time.time() * 10))
                    parent.store.push_event("incoming_call", {"caller": caller, "eventId": ev_id})
                    parent._run_on_main_async(lambda c=caller, e=ev_id: parent.bridge.show_native_notification(e, ru_grammar.sim_called(c), "Входящий звонок SimPulse.", sim_id=c.get("id")))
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
