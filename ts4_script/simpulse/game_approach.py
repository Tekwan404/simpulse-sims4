# -*- coding: utf-8 -*-
"""Resolve social affordances, enqueue an approach, and observe actual arrival."""
import math
import time
from simpulse import ru_grammar


class GameApproachMixin(object):
    def _collect_sim_interactions(self, sim_inst):
        """Collects all active, queued, and transitioning interactions on a Sim instance."""
        all_ints = []
        if sim_inst is None:
            return all_ints
        try:
            if hasattr(sim_inst, "si_state"):
                all_ints.extend(list(sim_inst.si_state))
        except Exception:
            pass
        try:
            q = getattr(sim_inst, "queue", None)
            if q is not None:
                all_ints.extend(list(q))
                tc = getattr(q, "transition_controller", None)
                tc_int = getattr(tc, "interaction", None) if tc is not None else None
                if tc_int is not None and tc_int not in all_ints:
                    all_ints.append(tc_int)
        except Exception:
            pass
        return all_ints

    def _find_active_chat_si(self, sim_inst, other_inst):
        if not self._in_ts4 or sim_inst is None or other_inst is None:
            return None
        try:
            social_words = ("chat", "social", "greet", "intro", "talk")
            # 1) Search active Sim's si_state, queue, and transition_controller
            for si in self._collect_sim_interactions(sim_inst):
                if getattr(si, "is_finishing", False) or getattr(si, "finishing", False):
                    continue
                sname = getattr(si, "__name__", "").lower()
                aff_name = getattr(getattr(si, "affordance", None), "__name__", "").lower()
                is_social = bool(getattr(si, "is_social", False)) or any(w in sname or w in aff_name for w in social_words)
                if not is_social:
                    continue
                tgt = getattr(si, "target", None)
                if tgt == other_inst:
                    return si
                sg = getattr(si, "social_group", None)
                if sg is not None and other_inst in sg:
                    return si
            # 2) Also check target Sim's social interactions directed at active Sim
            for si in self._collect_sim_interactions(other_inst):
                if getattr(si, "is_finishing", False) or getattr(si, "finishing", False):
                    continue
                sname = getattr(si, "__name__", "").lower()
                aff_name = getattr(getattr(si, "affordance", None), "__name__", "").lower()
                is_social = bool(getattr(si, "is_social", False)) or any(w in sname or w in aff_name for w in social_words)
                if not is_social:
                    continue
                tgt = getattr(si, "target", None)
                if tgt == sim_inst:
                    return si
                sg = getattr(si, "social_group", None)
                if sg is not None and sim_inst in sg:
                    return si
        except Exception:
            pass
        return None

    def _resolve_social_affordances(self):
        """Lazily scans loaded TS4 Base Game interactions to resolve real SocialSuperInteraction & SocialMixerInteraction types."""
        if self._action_cache is not None:
            return self._action_cache
        cache = {"chat": None, "hug": [], "flirt": [], "joke": [], "argue": [], "compliment": []}
        if not self._in_ts4:
            self._action_cache = cache
            return cache
        try:
            import sims4.resources
            from interactions.social.social_mixer_interaction import SocialMixerInteraction

            affordance_mgr = self._services.get_instance_manager(sims4.resources.Types.INTERACTION)
            chat_key = sims4.resources.get_resource_key(13998, sims4.resources.Types.INTERACTION)
            cache["chat"] = affordance_mgr.get(chat_key)

            excluded = (
                "toddler", "infant", "child", "pet", "dog", "cat", "horse",
                "ghost", "vampire", "werewolf", "mermaid", "spellcaster",
                "phone", "text", "call", "npc", "autonomous", "death", "grim",
                "bathe", "sleep", "sit", "table", "bar", "pool", "bed", "alien",
            )
            buckets = {"hug": [], "flirt": [], "joke": [], "argue": [], "compliment": []}

            for aff in affordance_mgr.types.values():
                try:
                    name = getattr(aff, "__name__", "").lower()
                    if not name:
                        continue
                    if cache["chat"] is None and name == "sim_chat":
                        cache["chat"] = aff
                        continue
                    if "mixer_social" not in name:
                        continue
                    if any(ex in name for ex in excluded):
                        continue
                    if not issubclass(aff, SocialMixerInteraction):
                        continue

                    score_bonus = 0
                    if "alwayson" in name:
                        score_bonus += 40
                    if "targeted" in name:
                        score_bonus += 25
                    if "basic" in name or "intro" in name:
                        score_bonus += 10
                    score_bonus -= min(30, len(name) // 4)

                    if "hug" in name and ("friendly" in name or "affection" in name):
                        buckets["hug"].append((score_bonus + (20 if "mixer_social_hug" in name else 0), aff))
                    if ("flirt" in name or "complimentappearance" in name) and "romance" in name:
                        buckets["flirt"].append((score_bonus + (20 if "mixer_social_flirt" in name else 0), aff))
                    if ("telljoke" in name or "joke" in name) and "funny" in name:
                        buckets["joke"].append((score_bonus + (20 if "telljoke" in name else 0), aff))
                    if ("argue" in name or "insult" in name or "yellat" in name) and "mean" in name:
                        buckets["argue"].append((score_bonus + (20 if "argue" in name or "insult" in name else 0), aff))
                    if "compliment" in name and "friendly" in name:
                        buckets["compliment"].append((score_bonus + (20 if "compliment" in name else 0), aff))
                except Exception:
                    continue

            for key, items in buckets.items():
                items.sort(key=lambda pair: pair[0], reverse=True)
                cache[key] = [pair[1] for pair in items[:4]]
        except Exception as exc:
            self._last_action_debug = {"resolveError": str(exc)}

        self._action_cache = cache
        return cache

    def check_lot_targets(self, targets):
        """Verifies whether on-lot dialogue targets are still on the lot (distance alone never blocks starting a chat)."""
        if not self._in_ts4:
            return {"ok": True, "valid": list(targets or []), "departed": []}
        try:
            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return {"ok": False, "valid": [], "departed": list(targets or []), "error": "Нет активного сима."}
            valid = []
            departed = []
            for t in (targets or []):
                sid = t.get("id") if isinstance(t, dict) else str(t)
                tname = (t.get("name") or t.get("firstName") or "Персонаж") if isinstance(t, dict) else "Персонаж"
                inst = self._find_sim_instance(sid)
                target_info = getattr(inst, "sim_info", None) if inst is not None else None
                if inst is None or not self._is_sim_on_active_lot(target_info):
                    departed.append({"id": sid, "name": tname, "reason": "off_lot", "distance": 999.0})
                else:
                    valid.append(t)
            return {"ok": True, "valid": valid, "departed": departed}
        except Exception as exc:
            return {"ok": False, "valid": [], "departed": list(targets or []), "error": "Не удалось проверить участок."}

    def _is_conversation_started(self, active_sim, target_inst, si=None):
        """Returns True when TS4 confirms both Sims are actively in conversation (not still walking over)."""
        if not self._in_ts4 or active_sim is None or target_inst is None:
            return False
        try:
            p = target_inst.position
            a = active_sim.position
            dist = math.hypot(float(p.x - a.x), float(p.z - a.z))
            dy = abs(float(p.y - a.y))
        except Exception:
            dist = 99.0
            dy = 0.0

        if dy > 2.2:
            return False

        in_same_group = False
        try:
            if hasattr(active_sim, "is_in_group_with"):
                in_same_group = bool(active_sim.is_in_group_with(target_inst))
            elif hasattr(active_sim, "get_groups_for_sim_gen"):
                for g in active_sim.get_groups_for_sim_gen():
                    if target_inst in g:
                        in_same_group = True
                        break
        except Exception:
            in_same_group = False

        # If TS4 already placed both Sims into the same SocialGroup within speaking range, conversation has started!
        if in_same_group and dist <= 6.0:
            return True

        cur_si = si if (si is not None and not bool(getattr(si, "is_finishing", False))) else self._find_active_chat_si(active_sim, target_inst)
        if cur_si is not None:
            is_running = bool(getattr(cur_si, "running", False)) or ("RUNNING" in str(getattr(cur_si, "pipeline_progress", "")).upper())
            not_finishing = not bool(getattr(cur_si, "is_finishing", False))
            if is_running and not_finishing and dist <= 5.5:
                return True

        return False

    def _find_contact_dict(self, sim_id):
        sid = str(sim_id or "")
        with self._lock:
            for c in (self._cached_snapshot.get("contacts") or []):
                if str(c.get("id", "")) == sid:
                    return c
        return None

    def _classify_approach_enqueue_failure(self, res, target_sim_dict):
        raw_reason = ""
        try:
            tr = getattr(res, "test_result", None)
            if tr is not None:
                raw_reason = str(getattr(tr, "reason", "") or tr)
            if not raw_reason:
                er = getattr(res, "execute_result", None)
                if er is not None:
                    raw_reason = str(er)
            if not raw_reason:
                raw_reason = str(res)
        except Exception:
            raw_reason = ""
        low = raw_reason.lower()
        if any(k in low for k in ("route", "path", "reach", "lock", "blocked", "door", "portal")):
            return "route_blocked", "Не удалось подойти к симу: сим не может добраться до собеседника.", raw_reason or "unknown"
        if any(k in low for k in ("deleted", "destroyed", "not on lot", "off_lot", "missing")):
            return "target_left_lot", "Не удалось подойти к симу: {}".format(ru_grammar.sim_left_lot(target_sim_dict)), raw_reason or "unknown"
        if any(k in low for k in ("sleep", "bathe", "busy", "posture", "incompat", "test", "age", "pool", "disallow")):
            return "target_busy", "Не удалось подойти к симу: собеседник сейчас занят или недоступен для разговора.", raw_reason or "unknown"
        return "enqueue_rejected", "Не удалось подойти к симу: причина неизвестна (игра отклонила действие).", raw_reason or "unknown"

    def reserve_approach(self, sim_id, target_name="", target_gender=None):
        """Thread-safe reservation called from HTTP thread BEFORE main-thread enqueue so timeouts never produce false failures."""
        contact = self._find_contact_dict(sim_id)
        now_ts = time.time()
        with self._lock:
            self._approach_seq += 1
            approach_id = "ap_{}".format(self._approach_seq)
            self._pending_approach = {
                "id": approach_id,
                "simId": str(sim_id or ""),
                "targetName": target_name or (contact.get("name") if contact else "Собеседник"),
                "targetGender": target_gender or (contact.get("gender") if contact else None),
                "si": None,
                "createdAt": now_ts,
                "lastProgressAt": now_ts,
                "lastDist": None,
                "noLiveSince": None,
                "awaitingEnqueue": True,
                "status": "approaching",
                "distance": contact.get("distance") if contact else None,
                "reasonCode": None,
                "reasonText": None,
                "gameReason": None,
            }
            return approach_id

    def begin_approach(self, sim_id, target_name="", target_gender=None, approach_id=None):
        """Queues sim_Chat on active_sim (or reuses active conversation immediately) and tracks until TS4 confirms."""
        contact = self._find_contact_dict(sim_id)
        target_meta = {
            "id": str(sim_id or ""),
            "name": target_name or (contact.get("name") if contact else "Собеседник"),
            "firstName": (contact.get("firstName") if contact else "") or (target_name.split(" ")[0] if target_name else "Собеседник"),
            "gender": target_gender or (contact.get("gender") if contact else None),
        }

        def _finish_reserved(status, distance=None, reason_code=None, reason_text=None, game_reason=None, si=None):
            with self._lock:
                ap = self._pending_approach
                if approach_id and ap is not None and ap.get("id") == approach_id:
                    ap["awaitingEnqueue"] = False
                    ap["status"] = status
                    if distance is not None:
                        ap["distance"] = distance
                        ap["lastDist"] = distance
                    ap["si"] = si
                    ap["reasonCode"] = reason_code
                    ap["reasonText"] = reason_text
                    ap["gameReason"] = game_reason
                    ap["lastProgressAt"] = time.time()
                    return ap["id"]
                if status == "approaching":
                    self._approach_seq += 1
                    aid = approach_id or "ap_{}".format(self._approach_seq)
                    now_ts = time.time()
                    self._pending_approach = {
                        "id": aid,
                        "simId": str(sim_id),
                        "targetName": target_meta["name"],
                        "targetGender": target_meta.get("gender"),
                        "si": si,
                        "createdAt": now_ts,
                        "lastProgressAt": now_ts,
                        "lastDist": distance,
                        "noLiveSince": None,
                        "awaitingEnqueue": False,
                        "status": "approaching",
                        "distance": distance,
                        "reasonCode": None,
                        "reasonText": None,
                        "gameReason": None,
                    }
                    return aid
                self._pending_approach = None
                return approach_id or "immediate"

        if not self._in_ts4:
            aid = _finish_reserved("started", distance=2.0)
            return {"ok": True, "approachId": aid, "status": "started", "distance": 2.0}
        try:
            import sims4.resources
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                msg = "Не удалось подойти к симу: активный сим сейчас недоступен."
                _finish_reserved("failed", reason_code="active_missing", reason_text=msg, game_reason="active_sim is None")
                self.log_diagnostic("precheck", "sim_Chat", "active_missing", "active_sim is None", msg, {"simId": str(sim_id)})
                return {"ok": False, "status": "failed", "reasonCode": "active_missing", "reasonText": msg}

            active_sim = client.active_sim
            target_inst = self._find_sim_instance(sim_id)
            if target_inst is not None and not target_meta.get("gender"):
                tsi = getattr(target_inst, "sim_info", None)
                if tsi is not None:
                    target_meta["gender"] = "female" if getattr(tsi, "is_female", False) else "male"
                    if not target_name:
                        target_meta["name"] = "{} {}".format(getattr(tsi, "first_name", ""), getattr(tsi, "last_name", "")).strip() or target_meta["name"]
                        target_meta["firstName"] = getattr(tsi, "first_name", "") or target_meta["firstName"]

            if target_inst is None:
                msg = "Не удалось подойти к симу: {}".format(ru_grammar.sim_left_lot(target_meta))
                _finish_reserved("failed", reason_code="target_left_lot", reason_text=msg, game_reason="target sim instance not on lot")
                self.log_diagnostic("precheck", "sim_Chat", "target_left_lot", "target sim instance not on lot", msg, {"simId": str(sim_id), "targetName": target_meta["name"]})
                self.show_native_notification("approach_fail_pre_{}_{}".format(sim_id, int(time.time() // 2)), "Не удалось подойти к симу", "{} Реплика сохранена в черновике.".format(ru_grammar.sim_left_lot(target_meta)), sim_id=sim_id)
                return {
                    "ok": False,
                    "status": "failed",
                    "reasonCode": "target_left_lot",
                    "reasonText": msg,
                }

            try:
                p = target_inst.position
                a = active_sim.position
                dist = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
            except Exception:
                dist = 0.0

            # If Sims are ALREADY in conversation with each other -> reuse current conversation immediately without queueing a new approach!
            existing_si = self._find_active_chat_si(active_sim, target_inst)
            if self._is_conversation_started(active_sim, target_inst, existing_si):
                aid = _finish_reserved("started", distance=dist, si=existing_si)
                self._last_action_debug = {"action": "approach", "status": "started_immediately", "reusedConversation": True, "distance": dist}
                return {"ok": True, "approachId": aid, "status": "started", "reusedConversation": True, "distance": dist}

            si = None
            if existing_si is not None and not bool(getattr(existing_si, "is_finishing", False)):
                si = existing_si
            else:
                chat_aff = self._resolve_social_affordances().get("chat")
                if chat_aff is None:
                    affordance_mgr = self._services.get_instance_manager(sims4.resources.Types.INTERACTION)
                    chat_aff = affordance_mgr.get(sims4.resources.get_resource_key(13998, sims4.resources.Types.INTERACTION))
                if chat_aff is None:
                    msg = "Не удалось подойти к симу: действие разговора не найдено в игре."
                    _finish_reserved("failed", reason_code="affordance_missing", reason_text=msg, game_reason="sim_Chat 13998 missing")
                    self.log_diagnostic("precheck", "sim_Chat", "affordance_missing", "sim_Chat 13998 missing", msg, {"simId": str(sim_id)})
                    self.show_native_notification("approach_fail_aff_{}".format(int(time.time() // 2)), "Не удалось подойти к симу", "Действие разговора не найдено в игре. Реплика сохранена в черновике.", sim_id=sim_id)
                    return {"ok": False, "status": "failed", "reasonCode": "affordance_missing", "reasonText": msg}

                ctx = InteractionContext(
                    active_sim,
                    InteractionContext.SOURCE_SCRIPT_WITH_USER_INTENT,
                    Priority.High,
                    insert_strategy=QueueInsertStrategy.NEXT,
                )
                res = active_sim.push_super_affordance(chat_aff, target_inst, ctx)
                si = getattr(res, "interaction", None)
                if si is None:
                    exec_res = getattr(res, "execute_result", None)
                    si = getattr(exec_res, "interaction", None) if exec_res is not None else None
                if si is None:
                    si = self._find_active_chat_si(active_sim, target_inst)

                if not bool(res) and si is None:
                    rcode, rmsg, raw_reason = self._classify_approach_enqueue_failure(res, target_meta)
                    _finish_reserved("failed", distance=dist, reason_code=rcode, reason_text=rmsg, game_reason=raw_reason)
                    self._last_action_debug = {"action": "approach", "status": "push_failed", "reasonCode": rcode, "gameReason": raw_reason}
                    self.log_diagnostic("enqueue", "sim_Chat", rcode, raw_reason, rmsg, {"simId": str(sim_id), "targetName": target_meta["name"], "distance": dist})
                    self.show_native_notification("approach_fail_enq_{}_{}".format(sim_id, int(time.time() // 2)), "Не удалось подойти к симу", "{} Реплика сохранена в черновике.".format(rmsg.replace("Не удалось подойти к симу: ", "")), sim_id=sim_id)
                    return {
                        "ok": False,
                        "status": "failed",
                        "reasonCode": rcode,
                        "gameReason": raw_reason,
                        "reasonText": rmsg,
                    }

            aid = _finish_reserved("approaching", distance=dist, si=si)
            self._last_action_debug = {"action": "approach", "status": "approaching", "id": aid, "distance": dist}
            return {"ok": True, "approachId": aid, "status": "approaching", "distance": dist}
        except Exception as exc:
            msg = "Не удалось подойти к симу: ошибка запуска действия."
            _finish_reserved("failed", reason_code="error", reason_text=msg, game_reason=str(exc))
            self._last_action_debug = {"action": "approach", "error": str(exc)}
            self.log_diagnostic("enqueue", "sim_Chat", "exception", str(exc), msg, {"simId": str(sim_id)})
            self.show_native_notification("approach_fail_exc_{}_{}".format(sim_id, int(time.time() // 2)), "Не удалось подойти к симу", "Ошибка запуска действия. Реплика сохранена в черновике.", sim_id=sim_id)
            return {"ok": False, "status": "failed", "reasonCode": "error", "gameReason": str(exc), "reasonText": msg}

    def poll_pending_approach(self):
        """Main-thread observer for pending approach: confirms conversation start or exact TS4 failure/cancellation reason."""
        if not self._in_ts4:
            return
        with self._lock:
            ap = self._pending_approach
            if ap is None or ap["status"] in ("started", "failed"):
                return
        target_meta = {"id": ap["simId"], "name": ap["targetName"], "gender": ap.get("targetGender")}

        def _fail(reason_code, short_reason, game_reason, extra_info=None):
            full_msg = "Не удалось подойти к симу: {}".format(short_reason)
            with self._lock:
                if self._pending_approach is ap:
                    ap["status"] = "failed"
                    ap["reasonCode"] = reason_code
                    ap["reasonText"] = full_msg
                    ap["gameReason"] = game_reason or "unknown"
            self._last_action_debug = {"action": "approach", "status": "failed", "reason": reason_code, "gameReason": game_reason or "unknown"}
            diag_extra = {"approachId": ap["id"], "simId": ap["simId"], "targetName": ap["targetName"], "distance": ap.get("distance")}
            if isinstance(extra_info, dict):
                diag_extra.update(extra_info)
            self.log_diagnostic("approach", "sim_Chat", reason_code, game_reason or "unknown", full_msg, diag_extra)
            self.show_native_notification("approach_fail_{}".format(ap["id"]), "Не удалось подойти к симу", "{} Реплика сохранена в черновике.".format(short_reason), sim_id=ap["simId"])

        def _confirm_started(note="confirmed"):
            with self._lock:
                if self._pending_approach is ap:
                    ap["status"] = "started"
            self._last_action_debug = {"action": "approach", "status": "started", "note": note, "distance": ap.get("distance")}

        try:
            now = time.time()
            if ap.get("awaitingEnqueue"):
                if now - ap.get("createdAt", now) > 12.0:
                    _fail("main_thread_timeout", "игра слишком долго не отвечала на запуск разговора.", "awaitingEnqueue_timeout_12s")
                return
            client = self._services.client_manager().get_first_client()
            active_sim = client.active_sim if client is not None else None
            if active_sim is None:
                _fail("active_missing", "активный сим сейчас недоступен.", "active_sim is None")
                return

            target_inst = self._find_sim_instance(ap["simId"])
            if target_inst is None:
                _fail("target_left_lot", ru_grammar.sim_left_lot(target_meta), "target_inst is None (left lot)")
                return

            dist = ap.get("distance")
            dy = 0.0
            try:
                p = target_inst.position
                a = active_sim.position
                dist = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
                dy = abs(float(p.y - a.y))
                ap["distance"] = dist
            except Exception:
                pass

            if dist is not None:
                prev_dist = ap.get("lastDist")
                if prev_dist is None or dist <= prev_dist - 0.25:
                    ap["lastDist"] = dist
                    ap["lastProgressAt"] = now

            si = ap.get("si")
            if self._is_conversation_started(active_sim, target_inst, si):
                _confirm_started("social_group_or_running")
                return

            live_list = self._collect_sim_interactions(active_sim)
            alt_si = self._find_active_chat_si(active_sim, target_inst)
            if alt_si is not None and (si is None or bool(getattr(si, "is_finishing", False)) or si not in live_list):
                si = alt_si
                ap["si"] = si
                ap["noLiveSince"] = None
                if self._is_conversation_started(active_sim, target_inst, si):
                    _confirm_started("rebound_chat_si")
                    return

            # Check if active_sim is currently playing a route failure interaction or actively moving
            has_route_fail = False
            for it in live_list:
                iname = (getattr(it, "__name__", "") or getattr(getattr(it, "affordance", None), "__name__", "")).lower()
                if "route_fail" in iname or "routefail" in iname:
                    has_route_fail = True
                    break

            is_moving = False
            try:
                rc = getattr(active_sim, "routing_component", None)
                if rc is not None:
                    is_moving = bool(getattr(rc, "is_moving", False))
            except Exception:
                is_moving = False

            fin_type = str(getattr(si, "finishing_type", "")).upper() if si is not None else ""
            prog = str(getattr(si, "pipeline_progress", "")).upper() if si is not None else ""
            cancel_msg = str(getattr(si, "cancel_reason_msg", "") or "") if si is not None else ""
            user_canceled = (
                bool(getattr(si, "has_been_user_canceled", False))
                or bool(getattr(si, "user_canceled", False))
                or ("USER_CANCEL" in fin_type)
            ) if si is not None else False
            trans_failed = (
                bool(getattr(si, "transition_failed", False))
                or ("TRANSITION_FAILURE" in fin_type)
            ) if si is not None else False
            target_deleted = ("TARGET_DELETED" in fin_type)
            is_finishing = bool(getattr(si, "is_finishing", False)) if si is not None else False
            is_exited = ("EXITED" in prog)
            in_live = (si in live_list) if si is not None else False

            if user_canceled:
                _fail("user_cancel", "действие отменено.", fin_type or cancel_msg or "USER_CANCEL")
                return

            if trans_failed or has_route_fail:
                _fail("route_blocked", "сим не может добраться до собеседника.", (fin_type or ("route_fail_si" if has_route_fail else "TRANSITION_FAILURE")))
                return

            if target_deleted:
                _fail("target_left_lot", ru_grammar.sim_left_lot(target_meta), fin_type or "TARGET_DELETED")
                return

            if "FAILED_TESTS" in fin_type:
                _fail("failed_tests", ru_grammar.sim_unavailable(target_meta), fin_type)
                return

            if "DISPLACED" in fin_type or "INCOMPAT" in fin_type or "POSTURE" in fin_type:
                _fail("displaced", "действие прервано другим взаимодействием.", fin_type)
                return

            if "CANCEL" in fin_type:
                _fail("user_cancel", "действие отменено.", fin_type)
                return

            # If Sim arrived within speaking range (<= 4.0m, same floor) and initial chat SI finished naturally or transitioned cleanly, confirm conversation started!
            if (is_finishing or is_exited or not in_live) and (dist is not None and dist <= 4.0 and dy <= 2.0):
                try:
                    self.ensure_sims_chatting(ap["simId"], force=False)
                except Exception:
                    pass
                _confirm_started("arrived_within_range")
                return

            # Still walking or active SI in queue/transition: keep waiting
            if in_live and not is_finishing and not is_exited:
                ap["noLiveSince"] = None
                if now - ap.get("lastProgressAt", ap["createdAt"]) > 15.0 and not is_moving:
                    _fail("timeout", "сим не смог подойти к собеседнику за отведённое время.", "stalled_timeout dist={}".format(dist))
                return

            # SI is temporarily missing while far away: do NOT fail immediately if Sim is still moving or recently made progress!
            if is_moving or (now - ap.get("lastProgressAt", ap["createdAt"]) < 3.5):
                return

            if ap.get("noLiveSince") is None:
                ap["noLiveSince"] = now
                return

            if now - ap["noLiveSince"] >= 2.5:
                active_names = [getattr(it, "__name__", type(it).__name__) for it in live_list[:6]]
                raw_g = "fin={} prog={} cancel={} dist={} sis={}".format(fin_type or "none", prog or "none", cancel_msg or "none", dist, active_names)
                _fail("interrupted", "сим остановился, не дойдя до собеседника (возможно, путь перекрыт или действие прервано).", raw_g, {"activeSIs": active_names})
        except Exception as exc:
            self._last_action_debug = {"action": "approach_poll_err", "error": str(exc)}
            self.log_diagnostic("approach", "sim_Chat", "poll_exception", str(exc), "Ошибка отслеживания подхода")

    def get_approach_state(self):
        with self._lock:
            ap = self._pending_approach
            if ap is None:
                return None
            return {
                "id": ap["id"],
                "simId": ap["simId"],
                "targetName": ap["targetName"],
                "status": ap["status"],
                "distance": ap["distance"],
                "reasonCode": ap["reasonCode"],
                "reasonText": ap["reasonText"],
            }

    def cancel_approach(self, cancel_in_game=True):
        with self._lock:
            ap = self._pending_approach
            self._pending_approach = None
        if cancel_in_game and self._in_ts4 and ap is not None:
            si = ap.get("si")
            if si is not None and hasattr(si, "cancel"):
                try:
                    from interactions.interaction_finisher import FinishingType
                    si.cancel(FinishingType.USER_CANCEL, cancel_reason_msg="SimPulse cancel")
                except Exception:
                    pass
        return {"ok": True}

    def clear_approach(self, approach_id=None):
        with self._lock:
            if self._pending_approach is not None:
                if approach_id is None or self._pending_approach.get("id") == approach_id:
                    self._pending_approach = None
        return {"ok": True}
