# -*- coding: utf-8 -*-
"""Queue and verify gameplay actions and apply supported emotion effects."""
import math


class GameActionsMixin(object):
    def ensure_sims_chatting(self, sim_id, force=False):
        """Brings active_sim and target_inst together into a shared TS4 SocialGroup (sim_Chat) so they face each other and do not wander off."""
        if not self._in_ts4:
            return {"ok": True, "demo": True, "message": "Сим подходит ближе (вне игры)."}
        try:
            import sims4.resources
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return {"ok": False, "message": "Нет активного сима."}
            active_sim = client.active_sim
            target_inst = self._find_sim_instance(sim_id)
            if target_inst is None:
                return {"ok": False, "left": True, "message": "Персонаж сейчас не на текущем участке."}

            try:
                p = target_inst.position
                a = active_sim.position
                dist = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
            except Exception:
                dist = 0.0

            already_in_group = False
            try:
                if hasattr(active_sim, "is_in_group_with"):
                    already_in_group = bool(active_sim.is_in_group_with(target_inst))
                elif hasattr(active_sim, "get_groups_for_sim_gen"):
                    for g in active_sim.get_groups_for_sim_gen():
                        if target_inst in g:
                            already_in_group = True
                            break
            except Exception:
                already_in_group = False

            if already_in_group and (not force or dist <= 3.5):
                self._last_action_debug = {"action": "ensure_chat", "status": "already_in_group", "distance": dist}
                return {"ok": True, "alreadyChatting": True, "distance": dist, "message": "{} уже общается с вами.".format(target_inst.first_name)}

            if not force and self._find_active_chat_si(active_sim, target_inst) is not None:
                self._last_action_debug = {"action": "ensure_chat", "status": "already_queued", "distance": dist}
                return {"ok": True, "alreadyQueued": True, "distance": dist, "message": "{} уже идёт к вам.".format(target_inst.first_name)}

            chat_aff = self._resolve_social_affordances().get("chat")
            if chat_aff is None:
                affordance_mgr = self._services.get_instance_manager(sims4.resources.Types.INTERACTION)
                chat_key = sims4.resources.get_resource_key(13998, sims4.resources.Types.INTERACTION)
                chat_aff = affordance_mgr.get(chat_key)

            if chat_aff is None:
                return {"ok": False, "message": "Не найдено взаимодействие sim_Chat."}

            ctx = InteractionContext(
                active_sim,
                InteractionContext.SOURCE_SCRIPT_WITH_USER_INTENT,
                Priority.High,
                insert_strategy=QueueInsertStrategy.NEXT,
            )
            res = active_sim.push_super_affordance(chat_aff, target_inst, ctx)
            pushed = bool(res)

            if not pushed:
                t_ctx = InteractionContext(
                    target_inst,
                    InteractionContext.SOURCE_SCRIPT,
                    Priority.High,
                    insert_strategy=QueueInsertStrategy.NEXT,
                )
                res2 = target_inst.push_super_affordance(chat_aff, active_sim, t_ctx)
                pushed = bool(res2)

            self._last_action_debug = {
                "action": "ensure_chat",
                "pushed": pushed,
                "distance": dist,
                "target": getattr(target_inst, "first_name", str(sim_id)),
            }
            return {
                "ok": pushed,
                "pushed": pushed,
                "distance": dist,
                "message": "{} подходит для разговора.".format(target_inst.first_name) if pushed else "Не удалось подозвать персонажа.",
            }
        except Exception as exc:
            self._last_action_debug = {"action": "ensure_chat", "error": str(exc)}
            return {"ok": False, "message": "Действие недоступно в текущей сцене."}

    def bring_sim_closer(self, sim_id):
        """Pushes a friendly chat/approach interaction so both Sims walk together and stay in conversation."""
        return self.ensure_sims_chatting(sim_id, force=True)

    def _track_queued_action(self, actor_id, target_id, action, affordance, interaction):
        import uuid
        action_id = uuid.uuid4().hex
        queued = {"ok": True, "queued": True, "executed": False, "confirmed": False, "refused": False,
                  "status": "queued", "action": action, "actionId": action_id, "affordanceName": affordance}
        self.record_action_outcome(actor_id, target_id, queued)
        self._last_action_debug = dict(queued)
        def on_finished(*args, **kwargs):
            # Termination without a known TS4 finishing reason must never confirm a social.
            try:
                from interactions.utils.finishing_type import FinishingType
                reason = interaction.finishing_type
                natural = reason == FinishingType.NATURAL
            except (AttributeError, ImportError):
                return
            with self._lock:
                last = self._last_action_outcomes.get((str(actor_id), str(target_id))) or {}
                if last.get("actionId") != action_id:
                    return
                outcome = dict(queued, queued=False, executed=natural, confirmed=natural,
                               cancelled=not natural, status="completed" if natural else "cancelled")
                self.record_action_outcome(actor_id, target_id, outcome)
                self._last_action_debug = dict(outcome)
        try:
            interaction.register_on_finishing_callback(on_finished)
        except (AttributeError, TypeError):
            pass  # Some immediate affordances expose only a queue acknowledgement.
        return queued

    def execute_sim_action(self, sim_id, action_name, conversation_state=None, target_rel=None):
        """Attempts a real TS4 social interaction via test_and_execute and returns whether the game truly confirmed it."""
        if not action_name or action_name == "none":
            return {"ok": True, "executed": False, "confirmed": False, "action": "none"}
        if action_name == "come_closer":
            r = self.ensure_sims_chatting(sim_id, force=True)
            return dict(r or {}, confirmed=False, executed=False, queued=bool(r and r.get("ok")), action="come_closer")

        # Strict age / kinship / relation safety gate for romantic & intimate actions!
        active_id_str = ""
        if self._in_ts4:
            try:
                cl = self._services.client_manager().get_first_client()
                if cl is not None and cl.active_sim_info is not None:
                    active_id_str = str(cl.active_sim_info.sim_id)
            except Exception:
                pass
        else:
            active_id_str = str((self.get_snapshot().get("activeSim") or {}).get("id", ""))

        if action_name in ("flirt", "kiss", "romantic", "intimate", "woohoo"):
            req_adults = action_name in ("intimate", "woohoo")
            if self._in_ts4:
                cl = self._services.client_manager().get_first_client()
                a_info = cl.active_sim_info if cl is not None else None
                t_info = self._services.sim_info_manager().get(int(sim_id)) if str(sim_id).isdigit() else None
                elig = self.evaluate_romantic_eligibility(a_info, t_info, require_adults_only=req_adults)
            else:
                snap_a = (self.get_snapshot().get("activeSim") or {})
                rel_stub = {"relationVerified": bool(target_rel is not None), "isBloodRelated": bool((target_rel or {}).get("isBloodRelated"))}
                elig = self.evaluate_romantic_eligibility(snap_a, target_rel, rel_stub, require_adults_only=req_adults)
            if not (elig["intimateAllowed"] if req_adults else elig["romanticAllowed"]):
                out_ref = {
                    "ok": False,
                    "executed": False,
                    "confirmed": False,
                    "refused": True,
                    "action": action_name,
                    "reasonCode": elig["reasonCode"],
                    "reasonText": elig["reasonText"],
                }
                self.record_action_outcome(active_id_str, sim_id, out_ref)
                self.log_diagnostic("action", action_name, elig["reasonCode"], "safety_gate_blocked", elig["reasonText"], {"simId": str(sim_id)})
                return out_ref

        # Relationship / hurtful conversation refusal guard for affectionate actions
        conv = conversation_state or {}
        rel = target_rel or {}
        fr = rel.get("friendship")
        is_hurt = bool(conv.get("isHostileOrHurt")) or (isinstance(fr, (int, float)) and fr <= -15)
        if action_name in ("hug", "flirt") and is_hurt:
            reason_txt = "персонаж отказался из-за напряжённого или обидного разговора"
            out_ref = {
                "ok": False,
                "executed": False,
                "confirmed": False,
                "refused": True,
                "action": action_name,
                "reasonCode": "sim_refused_relationship",
                "reasonText": reason_txt,
            }
            self.record_action_outcome(active_id_str, sim_id, out_ref)
            self.log_diagnostic("action", action_name, "sim_refused_relationship", "hurtful_or_negative_rel", reason_txt, {"simId": str(sim_id), "friendship": fr})
            return out_ref

        if not self._in_ts4:
            out_demo = {"ok": True, "executed": False, "confirmed": False, "queued": False, "status": "demo", "refused": False, "action": action_name, "demo": True}
            self.record_action_outcome(active_id_str, sim_id, out_demo)
            return out_demo

        try:
            import sims4.resources
            from interactions.aop import AffordanceObjectPair
            from interactions.base.super_interaction import SuperInteraction
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return {"ok": False, "executed": False, "confirmed": False, "refused": False, "action": action_name, "reasonCode": "no_active_sim", "reasonText": "активный сим недоступен"}
            active_sim = client.active_sim
            target_inst = self._find_sim_instance(sim_id)
            if target_inst is None:
                return {"ok": False, "left": True, "executed": False, "confirmed": False, "refused": False, "action": action_name, "reasonCode": "target_left_lot", "reasonText": "собеседник не на участке"}

            resolved = self._resolve_social_affordances()
            chat_aff = resolved.get("chat")
            if chat_aff is None:
                affordance_mgr = self._services.get_instance_manager(sims4.resources.Types.INTERACTION)
                chat_aff = affordance_mgr.get(sims4.resources.get_resource_key(13998, sims4.resources.Types.INTERACTION))

            cands = resolved.get(action_name, [])
            last_err = ""

            for aff in cands:
                aff_name = getattr(aff, "__name__", str(aff))
                for actor, recipient in ((active_sim, target_inst), (target_inst, active_sim)):
                    try:
                        ctx = InteractionContext(
                            actor,
                            InteractionContext.SOURCE_SCRIPT_WITH_USER_INTENT,
                            Priority.High,
                            insert_strategy=QueueInsertStrategy.NEXT,
                        )
                        if issubclass(aff, SuperInteraction):
                            res = actor.push_super_affordance(aff, recipient, ctx)
                        else:
                            source_si = self._find_active_chat_si(actor, recipient)
                            aop = AffordanceObjectPair(aff, recipient, chat_aff, source_si)
                            # STRICT: respect TS4's test_and_execute (never bypass failed tests!)
                            res = aop.test_and_execute(ctx)
                        if bool(res):
                            # An accepted push is an intent, not proof of completion.
                            interaction = getattr(res, "interaction", None)
                            return self._track_queued_action(active_id_str, sim_id, action_name, aff_name, interaction)
                        else:
                            tr = getattr(res, "test_result", None)
                            if tr is not None:
                                last_err = str(getattr(tr, "reason", "") or tr)
                    except Exception as exc:
                        last_err = str(exc)

            reason_txt = "игра не смогла выполнить это взаимодействие прямо сейчас"
            self.log_diagnostic("action", action_name, "game_rejected", last_err or "test_and_execute_false", reason_txt, {"simId": str(sim_id), "candidates": len(cands)})
            self._last_action_debug = {
                "action": action_name,
                "confirmed": False,
                "candidatesTried": len(cands),
                "error": last_err,
            }
            out_fail = {
                "ok": False,
                "executed": False,
                "confirmed": False,
                "refused": False,
                "action": action_name,
                "reasonCode": "game_rejected",
                "reasonText": reason_txt,
            }
            self.record_action_outcome(active_id_str, sim_id, out_fail)
            return out_fail
        except Exception as exc:
            self._last_action_debug = {"action": action_name, "error": str(exc)}
            self.log_diagnostic("action", action_name, "exception", str(exc), "Сбой запуска взаимодействия", {"simId": str(sim_id)})
            return {"ok": False, "executed": False, "confirmed": False, "refused": False, "action": action_name, "reasonCode": "exception", "reasonText": "сбой запуска действия в игре"}

    def apply_emotion_buff(self, sim_id, emotion):
        """Applies a subtle Base Game emotion buff to the target Sim matching AI's detected emotion."""
        if not self._in_ts4 or not emotion:
            return {"ok": True, "applied": False}
        try:
            import sims4.resources
            buff_map = {
                "happy":     12838,  # buff_Motives_Fun_Playful / Happy base
                "flirty":    12840,  # Flirty
                "inspired":  12841,  # Inspired
                "playful":   12842,  # Playful
                "confident": 12837,  # Confident
                "focused":   12839,  # Focused
                "sad":       12843,  # Sad
                "angry":     12834,  # Angry
                "tense":     12845,  # Tense
            }
            bid = buff_map.get(str(emotion).lower())
            if not bid:
                return {"ok": True, "applied": False}
            buff_mgr = self._services.get_instance_manager(sims4.resources.Types.BUFF)
            buff_type = buff_mgr.get(sims4.resources.get_resource_key(bid, sims4.resources.Types.BUFF))
            if buff_type is None:
                return {"ok": False}
            si = self._services.sim_info_manager().get(int(sim_id))
            if si is not None and hasattr(si, "add_buff_from_op"):
                si.add_buff_from_op(buff_type)
                return {"ok": True, "applied": True, "emotion": emotion}
            return {"ok": False}
        except Exception:
            return {"ok": False}
