# -*- coding: utf-8 -*-
"""Discover phone interactions and manage a single pending or active call."""
import time
from simpulse import ru_grammar


class GameCallsMixin(object):
    def _resolve_phone_call_affordances(self):
        """Resolves real non-picker Base Game TS4 phone call SuperInteractions (putting a real phone action in the Sim's queue)."""
        if self._phone_call_affordances is not None:
            return self._phone_call_affordances
        out = []
        if not self._in_ts4:
            self._phone_call_affordances = out
            return out
        try:
            import sims4.resources
            from interactions.base.super_interaction import SuperInteraction
            from interactions.base.immediate_interaction import ImmediateSuperInteraction
            try:
                from interactions.base.picker_interaction import PickerSuperInteraction
            except Exception:
                PickerSuperInteraction = None

            affordance_mgr = self._services.get_instance_manager(sims4.resources.Types.INTERACTION)
            seen_ids = set()

            def _is_valid_phone_si(aff):
                if aff is None:
                    return False
                try:
                    if not issubclass(aff, SuperInteraction):
                        return False
                    if issubclass(aff, ImmediateSuperInteraction):
                        return False
                    if PickerSuperInteraction is not None and issubclass(aff, PickerSuperInteraction):
                        return False
                    return True
                except Exception:
                    return False

            def _add_candidate(score, aff):
                if not _is_valid_phone_si(aff):
                    return
                aid = id(aff)
                if aid in seen_ids:
                    return
                seen_ids.add(aid)
                out.append((score, aff))

            # Step A: Extract real continuation SuperInteraction from phone_Chat picker (13784) or any phone_chat picker
            def _extract_continuations(picker_aff, base_score=200):
                if picker_aff is None:
                    return
                for attr in ("actor_continuation", "picked_continuation", "continuations"):
                    conts = getattr(picker_aff, attr, None)
                    if not conts:
                        continue
                    try:
                        for c in conts:
                            target_aff = getattr(c, "affordance", None)
                            if target_aff is not None:
                                _add_candidate(base_score, target_aff)
                    except Exception:
                        pass

            try:
                phone_chat_picker = affordance_mgr.get(sims4.resources.get_resource_key(13784, sims4.resources.Types.INTERACTION))
                _extract_continuations(phone_chat_picker, base_score=240)
                if _is_valid_phone_si(phone_chat_picker):
                    _add_candidate(230, phone_chat_picker)
            except Exception:
                pass

            # Step B: Scan loaded interactions for real non-picker phone chat/talk/call SuperInteractions
            excluded = (
                "picker", "text", "photo", "selfie", "npc", "autonomous", "death", "grim",
                "toddler", "infant", "child", "vampire", "werewolf", "mermaid", "spellcaster",
                "ghost", "alien", "travel", "vacation", "hire", "order", "delivery", "job",
                "career", "quit", "invite", "cancel", "prank", "browse", "game", "stream",
                "socialmedia", "sell", "buy", "adopt", "report", "silence", "mute", "ring",
            )
            for aff in affordance_mgr.types.values():
                try:
                    name = getattr(aff, "__name__", "").lower()
                    if not name or "phone" not in name:
                        continue
                    if "phone_chat" in name and PickerSuperInteraction is not None and issubclass(aff, PickerSuperInteraction):
                        _extract_continuations(aff, base_score=210)
                        continue
                    if not _is_valid_phone_si(aff):
                        continue
                    if any(ex in name for ex in excluded):
                        continue
                    if not ("chat" in name or "talk" in name or "call" in name or "converse" in name):
                        continue
                    score = 100
                    if "phone_chat" in name:
                        score += 60
                    elif "phone_talk" in name or "phone_call" in name:
                        score += 45
                    if "continuation" in name or "frompicker" in name:
                        score += 20
                    score -= min(30, len(name) // 3)
                    _add_candidate(score, aff)
                except Exception:
                    continue

            out.sort(key=lambda pair: pair[0], reverse=True)
            self._phone_call_affordances = [pair[1] for pair in out[:8]]
        except Exception as exc:
            self._last_action_debug = {"phoneResolveError": str(exc)}
            self._phone_call_affordances = []
        return self._phone_call_affordances

    def _cancel_face_to_face_chats(self, active_sim):
        """Suspends/ends active face-to-face social interactions on active_sim when accepting a phone call."""
        cancelled = 0
        if not self._in_ts4 or active_sim is None:
            return cancelled
        try:
            from interactions.interaction_finisher import FinishingType
            all_ints = []
            if hasattr(active_sim, "si_state"):
                all_ints.extend(list(active_sim.si_state))
            if hasattr(active_sim, "queue"):
                all_ints.extend(list(active_sim.queue))
            for si in all_ints:
                if getattr(si, "is_finishing", False) or getattr(si, "finishing", False):
                    continue
                sname = getattr(si, "__name__", "").lower()
                aff_name = getattr(getattr(si, "affordance", None), "__name__", "").lower()
                if "phone" in sname or "phone" in aff_name:
                    continue
                is_social = getattr(si, "is_social", False) or ("chat" in sname) or ("chat" in aff_name) or ("social" in aff_name)
                if is_social and hasattr(si, "cancel"):
                    try:
                        si.cancel(FinishingType.USER_CANCEL, cancel_reason_msg="SimPulse accepted phone call")
                        cancelled += 1
                    except Exception:
                        pass
        except Exception:
            pass
        self.cancel_approach(cancel_in_game=True)
        return cancelled

    def _find_active_phone_si(self, active_sim):
        if not self._in_ts4 or active_sim is None:
            return None
        try:
            resolved = set(self._resolve_phone_call_affordances())
            all_ints = []
            if hasattr(active_sim, "si_state"):
                all_ints.extend(list(active_sim.si_state))
            if hasattr(active_sim, "queue"):
                all_ints.extend(list(active_sim.queue))
            for si in all_ints:
                if getattr(si, "is_finishing", False) or getattr(si, "finishing", False):
                    continue
                aff = getattr(si, "affordance", None)
                sname = getattr(si, "__name__", "").lower()
                aff_name = getattr(aff, "__name__", "").lower()
                if aff in resolved or ("phone" in sname) or ("phone" in aff_name):
                    if "chat" in sname or "chat" in aff_name or "talk" in sname or "talk" in aff_name or "call" in sname or "call" in aff_name or aff in resolved:
                        return si
        except Exception:
            pass
        return None

    def begin_phone_call(self, caller=None):
        """Accepts an incoming call by ending face-to-face chat and queueing a real TS4 phone SuperInteraction."""
        caller = caller or {}
        caller_id = caller.get("id")
        caller_name = caller.get("name") or caller.get("firstName") or "Собеседник"
        self.restore_speed_after_input()

        if not self._in_ts4:
            self._call_seq += 1
            call_id = "call_{}".format(self._call_seq)
            if caller.get("simulateFail"):
                with self._lock:
                    self._active_phone_call = None
                return {
                    "ok": False,
                    "callId": call_id,
                    "status": "failed",
                    "reasonCode": "push_failed",
                    "reasonText": "Не удалось запустить действие звонка в игре.",
                }
            with self._lock:
                self._active_phone_call = {
                    "id": call_id,
                    "caller": caller,
                    "si": None,
                    "createdAt": time.time(),
                    "startedAt": None,
                    "status": "starting",
                    "reasonCode": None,
                    "reasonText": None,
                    "demoDelay": float(caller.get("demoDelay", 0.45)),
                }
            return {"ok": True, "callId": call_id, "status": "starting"}

        try:
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return {"ok": False, "status": "failed", "reasonCode": "active_missing", "reasonText": "Активный персонаж недоступен."}

            active_sim = client.active_sim
            cancelled_chats = self._cancel_face_to_face_chats(active_sim)
            cands = self._resolve_phone_call_affordances()
            if not cands:
                self._last_action_debug = {"action": "phone_call", "status": "no_affordance"}
                return {
                    "ok": False,
                    "status": "failed",
                    "reasonCode": "no_affordance",
                    "reasonText": "В игре не найдено действие звонка по телефону.",
                }

            picked_ids = None
            try:
                if caller_id is not None and str(caller_id).isdigit():
                    picked_ids = (int(caller_id),)
            except Exception:
                picked_ids = None

            pushed_si = None
            pushed_aff_name = ""
            last_err = ""
            for aff in cands:
                aff_name = getattr(aff, "__name__", str(aff))
                ctx = InteractionContext(
                    active_sim,
                    InteractionContext.SOURCE_SCRIPT_WITH_USER_INTENT,
                    Priority.High,
                    insert_strategy=QueueInsertStrategy.NEXT,
                )
                for use_picked in ((True, False) if picked_ids else (False,)):
                    try:
                        if use_picked:
                            res = active_sim.push_super_affordance(aff, active_sim, ctx, picked_item_ids=picked_ids)
                        else:
                            res = active_sim.push_super_affordance(aff, active_sim, ctx)
                        si = getattr(res, "interaction", None)
                        if si is None:
                            exec_res = getattr(res, "execute_result", None)
                            si = getattr(exec_res, "interaction", None) if exec_res is not None else None
                        if bool(res) or si is not None:
                            pushed_si = si if si is not None else self._find_active_phone_si(active_sim)
                            pushed_aff_name = aff_name
                            break
                    except Exception as exc:
                        last_err = str(exc)
                if pushed_si is not None or pushed_aff_name:
                    break

            if pushed_si is None and not pushed_aff_name:
                self._last_action_debug = {"action": "phone_call", "status": "push_failed", "error": last_err, "candidates": len(cands)}
                return {
                    "ok": False,
                    "status": "failed",
                    "reasonCode": "push_failed",
                    "reasonText": "Не удалось поставить звонок {} в очередь действий.".format(caller_name),
                }

            self._call_seq += 1
            call_id = "call_{}".format(self._call_seq)
            with self._lock:
                self._active_phone_call = {
                    "id": call_id,
                    "caller": caller,
                    "si": pushed_si,
                    "affordance": pushed_aff_name,
                    "createdAt": time.time(),
                    "startedAt": None,
                    "status": "starting",
                    "reasonCode": None,
                    "reasonText": None,
                }
            self._last_action_debug = {
                "action": "phone_call",
                "status": "starting",
                "id": call_id,
                "affordance": pushed_aff_name,
                "cancelledChats": cancelled_chats,
            }
            return {"ok": True, "callId": call_id, "status": "starting", "cancelledChats": cancelled_chats}
        except Exception as exc:
            self._last_action_debug = {"action": "phone_call", "error": str(exc)}
            return {"ok": False, "status": "failed", "reasonCode": "error", "reasonText": "Ошибка запуска звонка в игре."}

    def poll_phone_call(self):
        """Main-thread observer for active/starting TS4 phone call interaction."""
        with self._lock:
            pc = self._active_phone_call
            if pc is None or pc["status"] in ("failed", "ended"):
                return
        if not self._in_ts4:
            if pc["status"] == "starting" and (time.time() - pc["createdAt"]) >= pc.get("demoDelay", 0.45):
                with self._lock:
                    if self._active_phone_call is pc and pc["status"] == "starting":
                        pc["status"] = "active"
                        pc["startedAt"] = time.time()
            return
        try:
            client = self._services.client_manager().get_first_client()
            active_sim = client.active_sim if client is not None else None
            if active_sim is None:
                with self._lock:
                    if self._active_phone_call is pc:
                        pc["status"] = "failed" if pc["status"] == "starting" else "ended"
                        pc["reasonCode"] = "active_missing"
                        pc["reasonText"] = "Активный персонаж недоступен."
                return

            si = pc.get("si")
            if si is None:
                si = self._find_active_phone_si(active_sim)
                pc["si"] = si

            live_list = []
            try:
                live_list = list(getattr(active_sim, "si_state", [])) + list(getattr(active_sim, "queue", []))
            except Exception:
                live_list = []

            fin_type = str(getattr(si, "finishing_type", "")).upper() if si is not None else ""
            user_canceled = (
                bool(getattr(si, "has_been_user_canceled", False))
                or bool(getattr(si, "user_canceled", False))
                or ("USER_CANCEL" in fin_type)
            ) if si is not None else False
            trans_failed = (
                bool(getattr(si, "transition_failed", False))
                or ("TRANSITION_FAILURE" in fin_type)
            ) if si is not None else False
            is_finishing = bool(getattr(si, "is_finishing", False)) if si is not None else False
            is_exited = ("EXITED" in str(getattr(si, "pipeline_progress", "")).upper()) if si is not None else False
            in_live = (si in live_list) if si is not None else False
            is_running = (
                bool(getattr(si, "running", False))
                or ("RUNNING" in str(getattr(si, "pipeline_progress", "")).upper())
            ) if si is not None else False

            if pc["status"] == "starting":
                if user_canceled:
                    pc["status"] = "failed"
                    pc["reasonCode"] = "user_cancel"
                    pc["reasonText"] = "Звонок отменён в очереди действий."
                    self._last_action_debug = {"action": "phone_call", "status": "failed", "reason": "user_cancel"}
                    self.log_diagnostic("call_poll", "phone_call", "user_cancel", fin_type or "USER_CANCEL", pc["reasonText"], {"callId": pc["id"]})
                    self.show_native_notification("call_fail_{}".format(pc["id"]), "Звонок не начался", pc["reasonText"], sim_id=(pc.get("caller") or {}).get("id"))
                    return
                if trans_failed:
                    pc["status"] = "failed"
                    pc["reasonCode"] = "transition_failed"
                    pc["reasonText"] = "Сим не смог начать звонок."
                    self._last_action_debug = {"action": "phone_call", "status": "failed", "reason": "transition_failed"}
                    self.log_diagnostic("call_poll", "phone_call", "transition_failed", fin_type or "TRANSITION_FAILURE", pc["reasonText"], {"callId": pc["id"]})
                    self.show_native_notification("call_fail_{}".format(pc["id"]), "Звонок не начался", pc["reasonText"], sim_id=(pc.get("caller") or {}).get("id"))
                    return
                if si is not None and is_running and not is_finishing and not is_exited:
                    pc["status"] = "active"
                    pc["startedAt"] = time.time()
                    self._last_action_debug = {"action": "phone_call", "status": "active", "id": pc["id"]}
                    caller = pc.get("caller") or {}
                    self.show_native_notification("call_active_{}".format(pc["id"]), "Звонок начался", "Идёт разговор: {}".format(ru_grammar.sim_full_name(caller)), sim_id=caller.get("id"))
                    return
                if si is None or is_finishing or is_exited or not in_live:
                    alt = self._find_active_phone_si(active_sim)
                    if alt is not None and alt is not si and not bool(getattr(alt, "is_finishing", False)):
                        pc["si"] = alt
                        return
                    if time.time() - pc["createdAt"] >= 0.8:
                        pc["status"] = "failed"
                        pc["reasonCode"] = "not_started"
                        pc["reasonText"] = "Звонок не начался или был прерван игрой."
                        self._last_action_debug = {"action": "phone_call", "status": "failed", "reason": "not_started", "finType": fin_type}
                        self.log_diagnostic("call_poll", "phone_call", "not_started", fin_type or "unknown", pc["reasonText"], {"callId": pc["id"]})
                        self.show_native_notification("call_fail_{}".format(pc["id"]), "Звонок не начался", pc["reasonText"], sim_id=(pc.get("caller") or {}).get("id"))
            elif pc["status"] == "active":
                if user_canceled:
                    pc["status"] = "ended"
                    pc["reasonCode"] = "user_cancel"
                    pc["reasonText"] = "Звонок отменён в игре."
                    self._last_action_debug = {"action": "phone_call", "status": "ended", "reason": "user_cancel"}
                    self.show_native_notification("call_end_{}".format(pc["id"]), "Звонок завершён", pc["reasonText"], sim_id=(pc.get("caller") or {}).get("id"))
                    return
                if si is None or is_finishing or is_exited or not in_live:
                    alt = self._find_active_phone_si(active_sim)
                    if alt is not None and alt is not si and not bool(getattr(alt, "is_finishing", False)):
                        pc["si"] = alt
                        return
                    pc["status"] = "ended"
                    pc["reasonCode"] = "ended_in_game"
                    pc["reasonText"] = "Действие звонка завершилось в игре."
                    self._last_action_debug = {"action": "phone_call", "status": "ended", "reason": "ended_in_game"}
                    self.show_native_notification("call_end_{}".format(pc["id"]), "Звонок завершён", pc["reasonText"], sim_id=(pc.get("caller") or {}).get("id"))
        except Exception as exc:
            self._last_action_debug = {"action": "phone_call_poll_err", "error": str(exc)}

    def get_phone_call_state(self):
        with self._lock:
            pc = self._active_phone_call
            if pc is None:
                return None
            return {
                "id": pc["id"],
                "caller": pc.get("caller"),
                "status": pc["status"],
                "reasonCode": pc.get("reasonCode"),
                "reasonText": pc.get("reasonText"),
                "startedAt": pc.get("startedAt"),
            }

    def decline_phone_call(self):
        """Declining an incoming call leaves any ongoing face-to-face conversation intact."""
        self._last_action_debug = {"action": "phone_call", "status": "declined_preserved_chat"}
        return {"ok": True, "faceToFacePreserved": True}

    def end_phone_call(self, cancel_in_game=True):
        with self._lock:
            pc = self._active_phone_call
            self._active_phone_call = None
        if cancel_in_game and self._in_ts4:
            try:
                from interactions.interaction_finisher import FinishingType
                si = pc.get("si") if pc is not None else None
                if si is not None and hasattr(si, "cancel"):
                    si.cancel(FinishingType.USER_CANCEL, cancel_reason_msg="SimPulse hangup")
                client = self._services.client_manager().get_first_client()
                active_sim = client.active_sim if client is not None else None
                if active_sim is not None:
                    alt = self._find_active_phone_si(active_sim)
                    if alt is not None and alt is not si and hasattr(alt, "cancel"):
                        alt.cancel(FinishingType.USER_CANCEL, cancel_reason_msg="SimPulse hangup")
            except Exception:
                pass
        return {"ok": True}

    def clear_phone_call(self, call_id=None):
        with self._lock:
            if self._active_phone_call is not None:
                if call_id is None or self._active_phone_call.get("id") == call_id:
                    self._active_phone_call = None
        return {"ok": True}
