# -*- coding: utf-8 -*-
"""Local API: chat."""
import time
from . import ru_grammar, visits
from .bridge_policy import BridgeFailure


ROUTES = ('/api/chat/send', '/api/chat/create_group')

def handle(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name):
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
        allowed_ids = {str(p.get("id")) for p in parts if isinstance(p, dict) and p.get("id")}
        active_visits_for_sim = parent.store.get_active_visits_for_sim(primary_sid, thread_id=tid, active_sim_id=scene[2]) if not is_grp else []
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
        if not parent.backend and not body.get("simulateError"):
            self._ai_failed(None)
            return
        if parent.backend and not body.get("simulateError"):
            with parent.store.lock:
                existing = parent.store.data["threads"].get(tid, {})
                hist = [
                    m for m in (existing.get("messages", []) or [])
                    if isinstance(m, dict) and str(m.get("activeSimId","")) == scene[2] and m.get("senderId") != "system" and m.get("type") != "system_visit"
                ][-10:]
            contexts = {}
            if is_grp:
                def group_context():
                    return {sid:parent.bridge.get_live_dialogue_context(sid) or {} for sid in sorted(allowed_ids)[:8]}
                contexts = parent._run_on_main(group_context) or {}
            payload = {
                "turnId": body["turnId"], "stream": not is_grp and body.get("stream") is True, "contextsByTarget": contexts,
                "inviteCard": body.get("inviteCard"), "threadId": tid,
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
                ai_res = parent.backend.post("/api/ai/group_chat", payload, timeout=42.0)
                if self._ai_failed(ai_res):
                    return
                if ai_res and ai_res.get("ok"):
                    ai_replies = ai_res.get("replies")
                    if not ai_replies:
                        self._ai_failed({"code":"ai_invalid_reply"})
                        return
                    for rr in (ai_replies or []):
                        if not rr.get("text") or rr.get("mode") in ("fallback", "error"):
                            self._ai_failed({"code":"ai_invalid_reply"})
                            return
                        resp_sim = rr.get("responder") or {}
                        if str(resp_sim.get("id")) in allowed_ids and (rr.get("friendshipDelta") or rr.get("romanceDelta")):
                            rel_deltas.append((resp_sim.get("id"), rr.get("friendshipDelta", 0), rr.get("romanceDelta", 0)))
            else:
                ai_res = parent.backend.post("/api/ai/chat", payload, timeout=26.0)
                if self._ai_failed(ai_res):
                    return
                if ai_res and ai_res.get("ok"):
                    if not str(ai_res.get("text") or "").strip():
                        self._ai_failed({"code":"ai_invalid_reply"})
                        return
                    ai_reply = ai_res
                    backend_timings = ai_res.get("timings") or {}
                    f_d = ai_res.get("friendshipDelta", 0)
                    r_d = ai_res.get("romanceDelta", 0)
                    resp_sim = ai_res.get("responder") or (parts[0] if parts else {})
                    if (f_d or r_d) and str(resp_sim.get("id")) in allowed_ids:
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
        parent._run_on_main(lambda: True)  # discard late replies from a previous scene
        t_st0 = time.time()
        res = parent.store.send_chat_message(
            thread_id=body.get("threadId", "default"),
            participants=parts,
            title=body.get("title", "Чат"),
            is_group=is_grp,
            text=body.get("text", ""),
            active_sim_name=active_name, active_sim_id=scene[2],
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
            # A previous message or an immediate button never implies fresh consent.
            is_immediate_btn = isinstance(body.get("inviteCard"), dict) and bool(body.get("inviteCard").get("immediate"))
            if parsed_inv is not None and visits.did_sim_accept_invitation(first_reply_text, ai_reply):
                target_contact = parent.bridge._find_contact_dict(primary_sid) or primary_part
                sim_name = target_contact.get("name") or (replies_list[0].get("senderName") if replies_list else "Сим")
                sim_first = target_contact.get("firstName") or str(sim_name).split(" ")[0]
                vis_rec = dict(parsed_inv)
                if is_immediate_btn:
                    vis_rec["isImmediate"] = True
                    vis_rec["displayWhen"] = "сейчас"
                vis_rec.update({
                    "hostSimId": scene[2], "zoneId": scene[1],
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
                    thread = parent.store.data["threads"].get(tid) or {}
                    res["thread"] = dict(thread, messages=[m for m in thread.get("messages",[]) if str(m.get("activeSimId","")) == scene[2]])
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
                rmsg["friendshipDelta"] = int((dinfo or {}).get("appliedFriendshipDelta") or 0)
                rmsg["romanceDelta"] = int((dinfo or {}).get("appliedRomanceDelta") or 0)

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
            active_sim_id=scene[2], title=body.get("title", ""),
            participants=body.get("participants", []),
        )
        self._send_json({"ok": True, "thread": th})
        return


def read_preview(parent, query):
    """Provisional text only: no game queue, memory write or visible next actor."""
    import re
    from urllib.parse import quote
    scene = parent._read_scene()
    tid = (query.get("turnId") or [""])[0]
    if not scene or (query.get("expectedSaveSlot") or [""])[0] != scene[0]:
        raise BridgeFailure("scene_changed", "Это другой слот.")
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,128}", tid):
        raise BridgeFailure("invalid_id", "Нужен идентификатор реплики.", 400)
    with parent._turn_lock:
        receipt = parent._turns.get((scene[0], scene[2], "/api/chat/send", tid))
        if not receipt or receipt.get("result") is not None:
            return {"ok":True,"status":"done" if receipt else "none","text":""}
    path = "/api/ai/chat/stream?turnId=" + quote(tid,safe="") + "&actorSimId=" + quote(scene[2],safe="")
    r = (parent.backend.get(path, timeout=1.5) if parent.backend else None) or {}
    if parent._read_scene() != scene:
        raise BridgeFailure("scene_changed", "Активный сим изменился.")
    status = r.get("status")
    if status not in ("pending","streaming","done","none"):
        status = "none"
    return {"ok":True, "status":status, "text":str(r.get("text") or "")[:460] if status=="streaming" else ""}
