# -*- coding: utf-8 -*-
import json
import re
import secrets
from collections import OrderedDict
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, quote, urlparse

from simpulse import ru_grammar
from simpulse import visits


from .bridge_policy import BridgeFailure, finish_effect, is_authorized, reserve_effect, turn_digest
from .bridge_bank import transfer_status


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
    def __init__(self, store, bridge, ui_dir, host="127.0.0.1", port=41937, main_thread_runner=None, main_thread_async=None, backend=None, portraits=None, autonomy=None, token=None, capture_dir=None, scene_reader=None, scene_validator=None):
        self.token = token or secrets.token_hex(32)
        self.capture_dir = capture_dir
        self.scene_reader = scene_reader
        self.scene_validator = scene_validator
        self._request = threading.local()
        self._heartbeat = None
        self._closed = False
        self._epoch = secrets.token_hex(8)
        self._turn_lock = threading.Lock()
        self._turns = OrderedDict()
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
            "worldVersion": None, "feedVersion": None,
            "rumors": None,
            "promises": None,
        }
        self._empty_backend = dict(self._backend_cache)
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

    def _refresh_backend_cache_worker(self, scene):
        try:
            if not scene or self._read_scene() != scene:
                return
            with self._backend_lock:
                old = dict(self._backend_cache)
            suffix = "?actorSimId=" + quote(scene[2], safe="")
            if old.get("actorId") == scene[2] and old.get("worldVersion") is not None:
                suffix += "&since=" + quote(str(old["worldVersion"]), safe="") + "&sinceFeed=" + quote(str(old.get("feedVersion", "")), safe="")
            b = self.backend.get("/api/bundle" + suffix, timeout=1.5)
            if self._read_scene() != scene:
                return
            if b and b.get("ok"):
                cached = dict(old, actorId=scene[2], ts=time.time(), health=b.get("health") or old["health"],
                              worldVersion=b.get("worldVersion"), feedVersion=b.get("feedVersion"))
                for wire, key in (("posts","feed"), ("trends","trends"), ("notifications","notifications"),
                                  ("rumors","rumors"), ("promises","promises")):
                    if wire in b:
                        cached[key] = b[wire]
                with self._backend_lock:
                    self._backend_cache = cached
                if "promises" in b:
                    self._check_auto_promises_async(b["promises"])
            else:
                health = self.backend.health()
                with self._backend_lock:
                    self._backend_cache = dict(old, actorId=scene[2], ts=time.time(), health=health)
        except Exception:
            pass
        finally:
            with self._backend_lock:
                self._backend_refreshing = False

    def _get_backend_snapshot(self):
        """Non-blocking cache read: triggers single-request /api/bundle refresh in background so GET /api/state stays < 2ms."""
        scene = self._read_scene()
        if not scene:
            return self._empty_backend
        if self.backend is None:
            return self._backend_cache
        now = time.time()
        with self._backend_lock:
            if self._backend_cache.get("actorId") != scene[2]:
                self._backend_cache = dict(self._empty_backend, actorId=scene[2])
            snap = dict(self._backend_cache)
            stale = (now - snap["ts"] >= 2.5)
            if stale and not self._backend_refreshing:
                self._backend_refreshing = True
                t = threading.Thread(target=self._refresh_backend_cache_worker, args=(scene,), name="SimPulseBackendSync", daemon=True)
                t.start()
        return snap

    def _read_scene(self):
        if self._closed:
            return None
        return self.scene_reader() if self.scene_reader else (getattr(self.store, "slot_id", None) or "fixture", "fixture", str((self.bridge.get_snapshot().get("activeSim") or {}).get("id") or "active"), "0")

    def overlay_ready(self):
        return bool(self._server and not self._closed and self._heartbeat is not None
                    and time.monotonic() - self._heartbeat < 5)

    def _guard(self, fn, scene):
        def checked():
            if not scene or self._read_scene() != scene or (self.scene_validator and not self.scene_validator(scene)):
                raise BridgeFailure("scene_changed", "Участок или активный сим изменился. Откройте действие заново.")
            return fn()
        return checked

    def _run_on_main(self, fn):
        scene = getattr(self._request, "scene", None) or self._read_scene()
        checked = self._guard(fn, scene)
        return self.main_thread_runner(checked) if self.main_thread_runner is not None else checked()

    def _run_on_main_async(self, fn):
        scene = getattr(self._request, "scene", None) or self._read_scene()
        checked = self._guard(fn, scene)
        if self.main_thread_async is not None:
            self.main_thread_async(checked)
        else:
            checked()

    def start(self):
        if self._server is not None:
            return True
        if self.host not in ("127.0.0.1", "localhost"):
            return False
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def _authorized(self, api=True):
                return is_authorized(self.headers, self.server.server_address[1], parent.token, api)

            def _send_json(self, obj, code=200):
                key = getattr(self, "_turn_key", None)
                if key:
                    with parent._turn_lock:
                        receipt = parent._turns.get(key)
                        if receipt is not None:
                            receipt["result"] = (obj, code)
                    self._turn_key = None
                name = getattr(self, "_durable_turn", None)
                if name:
                    self._durable_turn = None
                    if not parent._closed:
                        if obj.get("retryable") and obj.get("mode") == "error":
                            with parent.store.lock:
                                parent.store.data.get("effectReceipts", {}).pop(name, None)
                                parent.store.save()
                        else:
                            finish_effect(parent.store, name, code == 200 and obj.get("ok") is True)
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)

            def _read_json(self):
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    if n < 0 or n > 1024 * 1024:
                        raise BridgeFailure("invalid_length", "Слишком большой запрос.", 413)
                    if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                        raise BridgeFailure("invalid_type", "Ожидается JSON.", 415)
                    obj = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
                    if not isinstance(obj, dict):
                        raise ValueError()
                    return obj
                except (ValueError, UnicodeError):
                    raise BridgeFailure("invalid_json", "Некорректный JSON.", 400)

            def do_OPTIONS(self):
                self.send_error(405)

            def _fail(self, exc):
                obj = {"ok": False, "reasonCode": exc.reason, "error": str(exc)}
                if exc.reason == "main_timeout" and (getattr(self, "_turn_key", None) or (None,None,None,None))[2] == "/api/bank/transfer":
                    with parent._turn_lock:
                        parent._turns.pop(self._turn_key, None)
                    self._turn_key = None
                if exc.status == 202:
                    obj["status"] = "pending"
                    key = getattr(self, "_turn_key", None)
                    if key is not None:
                        obj["turnId"] = key[-1]
                        if key[2] != "/api/bank/transfer":
                            obj.update(status="review", reviewRequired=True)
                        if key[2] == "/api/bank/transfer":
                            # The durable bank journal is authoritative; same-ID retries are safe.
                            obj["transferId"] = key[-1]
                            with parent._turn_lock:
                                parent._turns.pop(key, None)
                            self._turn_key = None
                self._send_json(obj, exc.status)

            def do_GET(self):
                if not self._authorized(urlparse(self.path).path.startswith("/api/")):
                    self.send_error(403)
                    return
                try:
                    self._get()
                except BridgeFailure as exc:
                    self._fail(exc)
                except (ValueError, TypeError, KeyError):
                    self._fail(BridgeFailure("bad_request", "Некорректный запрос.", 400))

            def _get(self):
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
                        "overlayReady": parent.overlay_ready(),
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
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(raw)
                    else:
                        self.send_error(404)
                    return

                if path.startswith("/api/photo_file/"):
                    fname = path[len("/api/photo_file/"):]
                    if not re.fullmatch(r"(?:cap_[a-fA-F0-9]{32}|photo_[a-zA-Z0-9_-]+)\.jpg", fname):
                        self.send_error(404)
                        return
                    full = os.path.join(parent.store.data_dir, "photos", fname)
                    if os.path.isfile(full):
                        with open(full, "rb") as f:
                            raw = f.read()
                        self.send_response(200)
                        self.send_header("Content-Type", _guess_mime(full))
                        self.send_header("Content-Length", str(len(raw)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(raw)
                    else:
                        self.send_error(404)
                    return

                if path == "/api/chat/stream":
                    from urllib.parse import parse_qs
                    from .bridge_chat import read_preview
                    self._send_json(read_preview(parent, parse_qs(parsed.query)))
                    return

                if path == "/api/bank/status":
                    from urllib.parse import parse_qs
                    qs = parse_qs(parsed.query)
                    self._send_json(transfer_status(parent, parent._read_scene(), qs))
                    return

                if path == "/api/state":
                    scene = parent._read_scene()
                    if not scene or (parent.scene_reader and scene[0] != parent.store.slot_id):
                        raise BridgeFailure("scene_unavailable", "Сохранение ещё не загружено.", 503)
                    game = parent.bridge.get_snapshot()
                    if str((game.get("activeSim") or {}).get("id") or "") != scene[2]:
                        raise BridgeFailure("scene_unavailable", "Активный сим ещё загружается.", 503)
                    bk = parent._get_backend_snapshot()
                    ww_installed = False
                    try:
                        from simpulse.ww_integration import is_wickedwhims_installed
                        ww_installed = bool(is_wickedwhims_installed())
                    except Exception:
                        ww_installed = False
                    with parent.store.lock:
                        state_version = "{}.{}.{}".format(parent._epoch, scene[3], getattr(parent.store, "revision", 0))
                        feed_version = "{}.{}".format(parent._epoch, bk.get("feedVersion") if bk.get("feed") is not None else state_version)
                        from urllib.parse import parse_qs
                        since = parse_qs(parsed.query)
                        local_changed = (since.get("since") or [""])[0] != state_version
                        feed_changed = (since.get("sinceFeed") or [""])[0] != feed_version
                        payload = {
                            "stateVersion": state_version, "feedVersion": feed_version, "saveSlot": scene[0], "sceneId": scene[3], "game": game,
                            "backend": bk["health"],
                            "wickedWhimsInstalled": ww_installed,
                            "settings": parent.store.data["settings"],
                            "timers": parent.store.timer_snapshot(),
                            "feedTrends": bk["trends"] or [],
                            "feedNotifications": bk["notifications"] or [],
                            "rumors": bk["rumors"] or [],
                            "promises": bk["promises"] or [],
                            "bank": parent.store.data.get("bank", {}),
                            "scheduledVisits": parent.store.data.get("scheduledVisits", []),
                            "approach": parent.bridge.get_approach_state(),
                            "phoneCall": parent.bridge.get_phone_call_state(),
                            "events": parent.store.pop_events(),
                        }
                        if local_changed:
                            threads = {}
                            for tid, thread in parent.store.data["threads"].items():
                                msgs = [m for m in thread.get("messages", []) if str(m.get("activeSimId", "")) == scene[2]]
                                if msgs or str(thread.get("activeSimId","")) == scene[2]:
                                    threads[tid] = dict(thread, messages=msgs)
                            payload.update(threads=threads,
                                           diary=[e for e in parent.store.data["diary"] if str(e.get("activeSimId","")) == scene[2]],
                                           photos=parent.store.data["photos"], notes=parent.store.data["notes"],
                                           bios=parent.store.data.get("bios", {}))
                        if feed_changed:
                            payload["socialPosts"] = bk["feed"] if bk["feed"] is not None else parent.store.data.get("socialPosts", [])
                    self._send_json(payload)
                    return

                if path == "/api/anchors":
                    self._send_json(parent.bridge.get_anchors())
                    return

                if path in ("/api/sim/profile", "/api/sim/relations", "/api/memory"):
                    from .bridge_relationships import handle
                    game = parent.bridge.get_snapshot()
                    return handle(self, parent, path, {}, parsed, game, parent._read_scene(), None, None, None)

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
                if os.path.commonpath([os.path.realpath(parent.ui_dir), os.path.realpath(full)]) != os.path.realpath(parent.ui_dir):
                    self.send_error(403)
                    return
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
                if not self._authorized():
                    self.send_error(403)
                    return
                try:
                    self._post()
                except BridgeFailure as exc:
                    self._fail(exc)
                except (ValueError, TypeError, KeyError):
                    self._fail(BridgeFailure("bad_request", "Некорректный запрос.", 400))
                except ConnectionError:
                    pass
                except OSError:
                    self._fail(BridgeFailure("storage_error", "Запись не подтверждена. Проверьте состояние сохранения.", 503))
                except Exception:
                    self._fail(BridgeFailure("request_error", "Ошибка обработки запроса. Проверьте состояние игры.", 500))
                finally:
                    parent._request.scene = None

            def _check_backend_operation(self, result):
                if isinstance(result, dict):
                    if result.get("transportUncertain"):
                        raise BridgeFailure("backend_pending", "Сервер уже мог принять запрос. Проверьте результат перед повтором.", 202)
                    if result.get("backendStatus"):
                        raise BridgeFailure("backend_rejected", result.get("error") or "Сервер отклонил запрос.", result["backendStatus"])

            def _ai_failed(self, response):
                self._check_backend_operation(response if not isinstance(response, dict) or not response.get("code") else None)
                if isinstance(response, dict) and response.get("ok") is True and response.get("mode") not in ("fallback","error"):
                    return False
                allowed = {"ai_invalid_reply", "ai_timeout", "ai_unavailable", "ai_limit", "ai_changed"}
                err = response if isinstance(response, dict) else {}
                self._send_json({"ok":False, "mode":"error", "text":"", "code":err.get("code") if err.get("code") in allowed else "ai_unavailable",
                                 "error":err.get("error") or "Нет ответа от ИИ. Проверьте подключение и повторите.", "retryable":True})
                return True

            def _post(self):
                parsed = urlparse(self.path)
                path = parsed.path
                body = self._read_json()
                game = parent.bridge.get_snapshot()
                scene = parent._read_scene()
                if not scene or (parent.scene_reader and scene[0] != parent.store.slot_id):
                    raise BridgeFailure("scene_unavailable", "Сохранение ещё не загружено.", 503)
                if (("expectedSaveSlot" in body and body["expectedSaveSlot"] != scene[0])
                        or ("expectedSceneId" in body and str(body["expectedSceneId"]) != scene[3])
                        or ("expectedActorId" in body and str(body["expectedActorId"]) != scene[2])
                        or str((game.get("activeSim") or {}).get("id") or "") != scene[2]):
                    raise BridgeFailure("scene_changed", "Активный сим или участок изменился.")
                for field in ("expectedSaveSlot", "expectedSceneId", "expectedActorId"):
                    body.pop(field, None)
                parent._request.scene = scene
                if path == "/api/overlay/heartbeat":
                    parent._heartbeat = time.monotonic()
                    self._send_json({"ok": True})
                    return
                if path in ("/api/chat/send", "/api/lot/say", "/api/social/post", "/api/bank/transfer"):
                    tid = body.get("transferId" if path == "/api/bank/transfer" else "turnId")
                    if not isinstance(tid, str) or not re.fullmatch(r"[a-zA-Z0-9._:-]{1,128}", tid):
                        raise BridgeFailure("missing_turn_id", "Нужен идентификатор операции.", 400)
                    key = (scene[0], scene[2], path, tid)
                    digest = turn_digest(body)
                    with parent._turn_lock:
                        prior = parent._turns.get(key)
                        if prior is None:
                            # Never evict an in-flight operation.
                            if len(parent._turns) >= 256:
                                victim = next((k for k,v in parent._turns.items() if v["result"] is not None), None)
                                if victim is None:
                                    raise BridgeFailure("busy", "Слишком много незавершённых запросов.", 503)
                                del parent._turns[victim]
                            if path != "/api/bank/transfer":
                                name, saved_result = reserve_effect(parent.store, key, digest)
                                if saved_result:
                                    self._send_json(saved_result)
                                    return
                                self._durable_turn = name
                            parent._turns[key] = {"digest": digest, "result": None}
                            self._turn_key = key
                    if prior is not None:
                        if prior["digest"] != digest:
                            raise BridgeFailure("id_conflict", "Идентификатор уже использован для другого запроса.")
                        if prior["result"] is None:
                            self._send_json({"ok": False, "status": "pending", "turnId": tid, "transferId": tid}, 202)
                        else:
                            self._send_json(*prior["result"])
                        return
                active_name = game.get("activeSim", {}).get("name", "Вы")
                game_time = "{} {}".format(
                    game.get("clock", {}).get("dayShort", "Вс"),
                    game.get("clock", {}).get("timeStr", "12:00"),
                )
                lot_name = game.get("lot", {}).get("name", "Участок")

                from .bridge_routes import post_handler
                handler = post_handler(path)
                if handler:
                    return handler(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name)

                if path == "/api/settings":
                    if "backendUrl" in body and parent.backend:
                        if not parent.backend.set_base_url(body["backendUrl"]):
                            raise BridgeFailure("invalid_backend", "Поддерживается только локальный сервер SimPulse (порт 41938).", 400)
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




                if path == "/api/backend/config":
                    if body.get("backendUrl") and parent.backend:
                        if not parent.backend.set_base_url(body["backendUrl"]):
                            raise BridgeFailure("invalid_backend", "Поддерживается только локальный сервер SimPulse (порт 41938).", 400)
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

                if path in ("/api/ai/thoughts", "/api/ai/story"):
                    response = parent.backend.post(path, {"targetSim": body.get("targetSim") or {},
                        "activeSim": game.get("activeSim") or {}, "contacts":game.get("contacts") or [],
                        "lotName":lot_name, "gameTime":game_time}, timeout=26) if parent.backend else None
                    if not self._ai_failed(response):
                        self._send_json(response)
                    return












                if path == "/api/autonomy/trigger":
                    kind = body.get("kind", "auto")
                    started = parent.autonomy.trigger_async(kind=kind) if parent.autonomy else False
                    self._send_json({"ok": True, "started": started, "kind": kind})
                    return



                if path == "/api/viewport":
                    res = parent.bridge.set_viewport(body.get("width"), body.get("height"))
                    self._send_json(res or {"ok": False})
                    return







                if path == "/api/camera/focus":
                    sid = body.get("simId")
                    res = parent._run_on_main(lambda: parent.bridge.focus_camera_on_sim(sid))
                    self._send_json(res or {"ok": False, "error": "Не удалось навести камеру."})
                    return

                if path == "/api/photos/capture":
                    fname = body.get("imageFile", "")
                    if not parent.capture_dir or not isinstance(fname, str) or not re.fullmatch(r"cap_[a-fA-F0-9]{32}\.jpg", fname):
                        raise BridgeFailure("capture_missing", "Игра не подтвердила новый снимок.", 400)
                    src = os.path.join(parent.capture_dir, fname)
                    if not os.path.isfile(src) or os.path.islink(src) or os.path.getsize(src) > 12 * 1024 * 1024:
                        raise BridgeFailure("capture_missing", "Файл снимка не найден.", 400)
                    with open(src, "rb") as f:
                        if f.read(3) != b"\xff\xd8\xff":
                            raise BridgeFailure("capture_invalid", "Некорректный файл снимка.", 400)
                    dest = os.path.join(parent.store.data_dir, "photos")
                    os.makedirs(dest, exist_ok=True)
                    parent._run_on_main(lambda: True)
                    os.replace(src, os.path.join(dest, fname))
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

                if path == "/api/timers/create":
                    timer = parent.store.create_timer(body.get("title"), body.get("minutes"))
                    self._send_json({"ok": True, "timer": timer})
                    return









                if path == "/api/history/clear":
                    with parent._turn_lock:
                        if any(v.get("result") is None for v in parent._turns.values()):
                            raise BridgeFailure("busy", "Дождитесь завершения активных запросов.")
                    if body.get("confirmed") is not True:
                        raise BridgeFailure("confirmation_required", "Нужно подтвердить очистку истории.", 400)
                    if not parent.backend or not (parent.backend.post("/api/history/clear", {"confirmed": True}, timeout=4.0) or {}).get("ok"):
                        raise BridgeFailure("backend_unavailable", "История в игре сохранена: сервер не подтвердил очистку.", 503)
                    res = parent.store.clear_history()
                    self._send_json(res)
                    return

                self._send_json({"ok": False, "error": "Unknown endpoint"}, code=404)

        try:
            self._server = ThreadedHTTPServer((self.host, self.port), Handler)
            self._thread = threading.Thread(target=self._server.serve_forever, args=(0.10,), name="SimPulseHTTP", daemon=True)
            self._thread.start()
            return True
        except Exception:
            if self._server:
                self._server.server_close()
            self._server = None
            return False

    def stop(self):
        self._closed = True
        self._heartbeat = None
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
