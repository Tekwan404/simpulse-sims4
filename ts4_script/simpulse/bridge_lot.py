# -*- coding: utf-8 -*-
"""Local API: lot."""
import time
from . import ru_grammar
from .bridge_policy import BridgeFailure


ROUTES = ('/api/lot/start_chat', '/api/lot/approach', '/api/lot/approach/cancel', '/api/lot/approach/clear', '/api/lot/say')

def handle(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name):
    if path == "/api/lot/start_chat":
        targets = body.get("targets", [])
        results = []
        for t in targets:
            sid = t.get("id") if isinstance(t, dict) else str(t)
            if sid:
                r = parent._run_on_main(lambda s=sid: parent.bridge.ensure_sims_chatting(s, force=False))
                results.append(r or {"ok": False})
        self._send_json({"ok": bool(results) and all(r.get("ok") for r in results), "results": results})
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
        def _do_approach(s=sid, n=tname, g=tgender):
            a = parent.bridge.reserve_approach(s, n, g)
            parent.bridge.restore_speed_after_input()
            return parent.bridge.begin_approach(s, n, g, approach_id=a)
        res = parent._run_on_main(_do_approach)
        if not res:
            raise BridgeFailure("approach_unavailable", "Не удалось начать подход.", 503)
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
        raw_targets = [t for t in (body.get("targets") or []) if isinstance(t, dict) and t.get("id")][:3]
        t_pre0 = time.time()
        # Single batched main-thread call: verify targets AND ensure chatting
        def _pre_lot_say():
            chk_res = parent.bridge.check_lot_targets(raw_targets) or {}
            vts = chk_res.get("valid") or []
            if not vts and chk_res.get("departed"):
                parent.bridge.restore_speed_after_input()
                return chk_res
            return chk_res
        chk = parent._run_on_main(_pre_lot_say) or {}
        if chk.get("error") or not (chk.get("valid") or chk.get("departed")):
            raise BridgeFailure("targets_unavailable", "Участники разговора недоступны.")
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
        lot_pair_hist = parent.store.get_pair_history(primary_lot_sid, limit=10, active_sim_id=scene[2]) if primary_lot_sid else []
        user_say_text = body.get("text", "")
        req_action = parent.bridge.detect_requested_action(user_say_text)

        # Gather a separate private context for each recipient on the game thread.
        def collect_contexts():
            contexts = {}
            for t in valid_targets:
                sid = str(t["id"])
                ctx = dict(parent.bridge.get_live_dialogue_context(sid) or {})
                if not ctx.get("targetSim") or not ctx["targetSim"].get("onLot"):
                    continue
                ctx.update(history=parent.store.get_pair_history(sid, limit=10, active_sim_id=scene[2]),
                           scheduledVisits=parent.store.get_active_visits_for_sim(sid, active_sim_id=scene[2]))
                if sid == primary_lot_sid and req_action:
                    ctx["requestedAction"] = req_action  # proposal only; never queue before AI success
                contexts[sid] = ctx
            return contexts
        contexts = parent._run_on_main(collect_contexts) or {}
        if not contexts:
            raise BridgeFailure("targets_unavailable", "Собеседники покинули участок.")
        live_lot_ctx = contexts.get(primary_lot_sid) or {}
        fresh_lot_active = dict(game.get("activeSim") or {})
        fresh_lot_active.update(live_lot_ctx.get("activeSim") or {})
        fresh_lot_targets = [dict(t, **(contexts[str(t["id"])].get("targetSim") or {}))
                             for t in valid_targets if str(t["id"]) in contexts]
        t_bk0 = time.time()
        if not parent.backend:
            self._ai_failed(None)
            return
        if parent.backend:
            ai_res = parent.backend.post("/api/ai/lot", {
                "turnId": body["turnId"], "targets": fresh_lot_targets, "text": user_say_text,
                "topic": body.get("topic", ""), "tone": body.get("tone", ""),
                "activeSim": fresh_lot_active, "gameTime": game_time, "lotName": lot_name,
                "contextsByTarget": contexts,
            }, timeout=32.0)
            if self._ai_failed(ai_res):
                return
            if ai_res and ai_res.get("ok"):
                ai_replies = ai_res.get("replies") or []
                if ({str(rr.get("simId")) for rr in ai_replies} != set(contexts)
                        or len(ai_replies) != len(contexts)
                        or any(not str(rr.get("text") or "").strip() or rr.get("mode") in ("fallback","error") for rr in ai_replies)):
                    self._ai_failed({"code":"ai_invalid_reply"})
                    return
                backend_timings = ai_res.get("timings") or {}
        backend_ms = int((time.time() - t_bk0) * 1000)
        parent._run_on_main(lambda: True)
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
            if sid not in contexts:
                continue
            act = ((req_action if sid == primary_lot_sid else None) or rr_copy.get("action") or "none")
            f_d = int(rr_copy.get("friendshipDelta") or 0)
            r_d = int(rr_copy.get("romanceDelta") or 0)
            emo = rr_copy.get("emotion")

            def _verify_one(s=sid, a=act, fd=f_d, rd=r_d, em=emo, pre_act=contexts[sid].get("actionOutcome")):
                lctx = parent.bridge.get_live_dialogue_context(s) or {}
                target = lctx.get("targetSim") or {}
                if str(target.get("id")) != s or not target.get("onLot"):
                    raise BridgeFailure("target_left", "Собеседник покинул участок.")
                parent.bridge.restore_speed_after_input()
                parent.bridge.ensure_sims_chatting(s, force=False)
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
                contexts[sid]["actionOutcome"] = act_res
                rr_copy["actionAttempted"] = act_res.get("action") or act
                rr_copy["actionConfirmed"] = bool(act_res.get("confirmed"))
                rr_copy["actionStatus"] = act_res.get("status", "")
                rr_copy["actionQueued"] = bool(act_res.get("queued"))
                if act_res.get("queued") and not act_res.get("confirmed"):
                    rr_copy["action"] = "none"
                    rr_copy["actionFailedReason"] = ""
                elif not act_res.get("confirmed"):
                    rr_copy["action"] = "none"
                    rr_copy["actionFailedReason"] = act_res.get("reasonText") or ""
                else:
                    rr_copy["action"] = act_res.get("action") or act
            verified_ai_replies.append(rr_copy)

        res = parent.store.send_lot_say(
            targets=fresh_lot_targets,
            text=user_say_text,
            active_sim_name=active_name, active_sim_id=scene[2],
            active_sim_gender=(fresh_lot_active or {}).get("gender"),
            game_time=game_time,
            lot_name=lot_name,
            ai_replies=verified_ai_replies if verified_ai_replies else None,
            conversation_state=(live_lot_ctx or {}).get("conversationState"),
            location_context=(live_lot_ctx or {}).get("locationContext"),
            contexts_by_target=contexts,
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
