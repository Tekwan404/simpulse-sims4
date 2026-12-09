# -*- coding: utf-8 -*-
"""Local API: visits."""
import time
from . import ru_grammar
from .bridge_policy import BridgeFailure


ROUTES = ('/api/story/choose', '/api/visit/invite', '/api/promises/status')

def handle(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name):
    if path == "/api/story/choose":
        choice = body.get("choice") or {}
        moment = body.get("moment") or {}
        eff = str(choice.get("effectType") or "decline")
        proposer_id = str(moment.get("proposerId") or body.get("simId") or "").strip()
        proposer_name = moment.get("proposerName") or body.get("simName") or "Сим"
        proposer_first = moment.get("proposerFirstName") or proposer_name.split(" ")[0]
        proposer_gender = moment.get("proposerGender")
        req_delta = int(choice.get("friendshipDelta") or 0)
        is_solo = bool(moment.get("isSolo") or proposer_id == scene[2])
        if moment.get("recipientId") and str(moment.get("recipientId")) != scene[2]:
            raise BridgeFailure("scene_changed", "Это предложение для другого сима.")
        if eff not in (("create_promise", "decline") if is_solo else ("schedule_visit", "create_promise", "start_chat", "decline")):
            raise BridgeFailure("invalid_choice", "Недоступный вариант.", 400)
        req_delta = 0 if is_solo else max(-5, min(6, req_delta))
        if eff == "schedule_visit" and not (type(choice.get("visitHour")) is int and 0 <= choice["visitHour"] <= 23
                                             and type(choice.get("visitMinute")) is int and 0 <= choice["visitMinute"] <= 59):
            raise BridgeFailure("invalid_time", "Некорректное время визита.", 400)
        applied_delta = 0
        created_visit = None
        created_promise = None
        result_parts = []

        if eff == "schedule_visit" and proposer_id:
            clk = game.get("clock") or {}
            cur_abs = int(clk.get("absDay", 0) or 0)
            cur_h = int(clk.get("hour", 12))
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
                "hostSimId": scene[2], "zoneId": scene[1],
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
            if not created_promise:
                raise BridgeFailure("backend_unavailable", "План не создан: сервер недоступен.", 503)
            result_parts.append("Создан план «{}» в разделе «Обещания и планы»".format(p_title))

        elif eff == "start_chat" and proposer_id:
            c_res = parent._run_on_main(lambda: parent.bridge.ensure_sims_chatting(proposer_id, force=True))
            result_parts.append("Запущен разговор на участке" if (c_res and c_res.get("ok")) else "Персонаж сейчас не рядом для очного разговора")
        else:
            result_parts.append("Выбор сохранён без новых планов")

        if proposer_id and req_delta and proposer_id != str((game.get("activeSim") or {}).get("id", "")):
            d_res = parent._run_on_main(lambda: parent.bridge.apply_relationship_delta(proposer_id, req_delta, 0)) or {}
            applied_delta = int(d_res.get("appliedFriendshipDelta") or 0)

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
        cur_h = int(clk.get("hour", 12))
        cur_m = int(clk.get("minute", 0) or 0)
        vis_rec = {
            "hostSimId": scene[2], "zoneId": scene[1],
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

    if path == "/api/promises/status":
        pid = body.get("promiseId")
        st = body.get("status", "kept")
        sid = body.get("simId")
        detail = body.get("statusDetail", "")
        if parent.backend:
            p_result = parent.backend.post("/api/promises/status", {"promiseId": pid, "status": st, "statusDetail": detail}, timeout=3.0)
            if not p_result or not p_result.get("ok"):
                raise BridgeFailure("promise_rejected", "Статус обещания не изменён.")
            parent._backend_cache["ts"] = 0
            promise = p_result.get("promise") or {}
            sid = promise.get("simId") if p_result.get("changed") and str(promise.get("actorSimId") or "") == scene[2] else None
        else:
            raise BridgeFailure("backend_unavailable", "Сервер обещаний недоступен.", 503)
        applied_f = 0
        if sid:
            delta = 5 if st == "kept" else (-5 if st == "broken" else 0)
            if delta:
                d_res = parent._run_on_main(lambda: parent.bridge.apply_relationship_delta(sid, delta, 0)) or {}
                applied_f = int(d_res.get("appliedFriendshipDelta") or 0)
        self._send_json({"ok": True, "status": st, "appliedFriendshipDelta": applied_f})
        return
