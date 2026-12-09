# -*- coding: utf-8 -*-
"""Live dialogue and location context, target profiles and action feedback."""
import math
import re
import time
from simpulse import ru_grammar


class GameContextMixin(object):
    def _read_conversation_state(self, active_sim, target_inst, active_info, target_info, rel_data=None):
        """Reads live TS4 conversation tone (e.g. Обидный разговор, Напряжённый разговор) and hostility/hurt signals."""
        rel_data = rel_data or {}
        tone = "neutral"
        label = "Обычный разговор"
        sentiments = list(rel_data.get("sentiments") or [])
        hurt_signals = []

        # 1) Check negative relationship bits & numeric friendship
        fr = rel_data.get("friendship")
        if isinstance(fr, (int, float)) and fr <= -15:
            hurt_signals.append("negative_friendship")
        for b in (rel_data.get("relBits") or []):
            bl = str(b or "").lower()
            if any(k in bl for k in ("враг", "неприязн", "обид", "конфликт", "enemy", "despised", "disliked")):
                hurt_signals.append("negative_bit")

        for s in sentiments:
            sl = str(s or "").lower()
            if any(k in sl for k in ("обид", "ярост", "гореч", "злопамят", "неловк")):
                hurt_signals.append("negative_sentiment")

        # 2) Inspect TS4 social group / buffs / conversation state
        if self._in_ts4 and active_sim is not None:
            raw_tokens = []
            try:
                if hasattr(active_sim, "get_groups_for_sim_gen"):
                    for g in active_sim.get_groups_for_sim_gen():
                        if target_inst is not None and target_inst not in g:
                            continue
                        for attr in ("get_conversation_state", "conversation_state", "_conversation_state", "state"):
                            v = getattr(g, attr, None)
                            if callable(v):
                                try:
                                    v = v()
                                except Exception:
                                    v = None
                            if v is not None:
                                raw_tokens.append(str(v).lower())
            except Exception:
                pass
            for si_obj in (target_info, active_info):
                if si_obj is None:
                    continue
                try:
                    for buff in (getattr(si_obj, "get_active_buff_types", lambda: [])() or []):
                        bn = getattr(buff, "__name__", str(buff)).lower()
                        if any(k in bn for k in ("social", "conversation", "hurt", "offend", "awkward", "embarrass", "angry", "furious", "mean", "insult", "flirt", "pleasant")):
                            raw_tokens.append(bn)
                except Exception:
                    pass
            joined = " ".join(raw_tokens)
            if any(k in joined for k in ("hurtful", "offend", "insult", "hostile", "furious", "mean_social", "bad_conversation")):
                tone = "hurtful"
                label = "Обидный разговор"
                hurt_signals.append("ts4_hurtful_conversation")
            elif any(k in joined for k in ("awkward", "embarrass")):
                tone = "awkward"
                label = "Неловкий разговор"
                hurt_signals.append("ts4_awkward_conversation")
            elif any(k in joined for k in ("tense", "unpleasant", "angry")):
                tone = "tense"
                label = "Напряжённый разговор"
                hurt_signals.append("ts4_tense_conversation")
            elif any(k in joined for k in ("flirty", "steamy", "romantic")):
                tone = "flirty"
                label = "Кокетливый разговор"
            elif any(k in joined for k in ("pleasant", "cheerful", "friendly")):
                tone = "pleasant"
                label = "Приятный разговор"

        # 3) Mood of target Sim
        if target_info is not None:
            try:
                t_mood, _ = self._translate_mood(target_info)
                if t_mood in ("Сердитость", "Напряжение", "Грусть", "Смущение"):
                    hurt_signals.append("negative_mood:" + t_mood)
                    if tone == "neutral":
                        tone = "hurtful" if t_mood == "Сердитость" else "tense"
                        label = "Обидный разговор" if t_mood == "Сердитость" else "Напряжённый разговор"
            except Exception:
                pass

        is_hostile_or_hurt = bool(
            tone in ("hurtful", "tense", "awkward")
            or any(s in hurt_signals for s in ("negative_friendship", "negative_bit", "negative_sentiment", "ts4_hurtful_conversation", "ts4_tense_conversation"))
        )
        if is_hostile_or_hurt and tone == "neutral":
            tone = "hurtful"
            label = "Обидный разговор"

        return {
            "tone": tone,
            "label": label,
            "sentiments": sentiments,
            "isHostileOrHurt": is_hostile_or_hurt,
            "signals": hurt_signals,
        }

    def _is_sim_cooking(self, sim_inst):
        """Returns True ONLY if the Sim currently has an active cooking/baking interaction in TS4."""
        if not self._in_ts4 or sim_inst is None:
            return False
        cooking_keys = ("cook", "bake", "stove", "oven", "grill", "mix", "cake", "food_prep", "preparefood", "fridge_cook")
        try:
            for si in self._collect_sim_interactions(sim_inst):
                if getattr(si, "is_finishing", False) or getattr(si, "finishing", False):
                    continue
                sname = getattr(si, "__name__", "").lower()
                aname = getattr(getattr(si, "affordance", None), "__name__", "").lower()
                if any(k in sname or k in aname for k in cooking_keys):
                    return True
        except Exception:
            pass
        return False

    def _detect_room_and_objects(self, active_sim, target_inst=None):
        """Detects exact current room & nearby objects from TS4 without ever inventing a room when unknown."""
        out = {
            "room": "",
            "roomKnown": False,
            "isOutside": False,
            "nearbyObjects": [],
            "activeIsCooking": False,
            "targetIsCooking": False,
        }
        if not self._in_ts4:
            return out

        ref_sim = active_sim or target_inst
        if ref_sim is None:
            return out

        out["activeIsCooking"] = self._is_sim_cooking(active_sim)
        out["targetIsCooking"] = self._is_sim_cooking(target_inst)

        try:
            if getattr(ref_sim, "is_outside", False):
                out["room"] = "на улице / во дворе"
                out["roomKnown"] = True
                out["isOutside"] = True
        except Exception:
            pass

        room_id = None
        try:
            import build_buy
            zone = self._services.current_zone()
            rs = getattr(ref_sim, "routing_surface", None)
            level = getattr(rs, "secondary_id", 0) if rs is not None else 0
            if zone is not None and hasattr(build_buy, "get_room_id"):
                room_id = build_buy.get_room_id(zone.id, ref_sim.position, level)
                if room_id == 0 and not out["roomKnown"]:
                    out["room"] = "на улице / во дворе"
                    out["roomKnown"] = True
                    out["isOutside"] = True
        except Exception:
            room_id = None

        if out["isOutside"]:
            return out

        obj_translate = [
            ("toilet", "унитаз"),
            ("bathtub", "ванна"),
            ("shower", "душ"),
            ("mirror", "зеркало"),
            ("sink", "раковина"),
            ("stove", "плита"),
            ("oven", "духовка"),
            ("fridge", "холодильник"),
            ("refrigerator", "холодильник"),
            ("microwave", "микроволновка"),
            ("counter", "кухонная тумба"),
            ("bed", "кровать"),
            ("sofa", "диван"),
            ("couch", "диван"),
            ("television", "телевизор"),
            ("tv", "телевизор"),
            ("fireplace", "камин"),
            ("computer", "компьютер"),
            ("desk", "письменный стол"),
            ("bookshelf", "книжный шкаф"),
            ("diningtable", "обеденный стол"),
            ("tabledining", "обеденный стол"),
        ]
        found_keys = set()
        found_labels = []
        try:
            import build_buy
            zone = self._services.current_zone()
            obj_mgr = self._services.object_manager() if hasattr(self._services, "object_manager") else None
            if obj_mgr is not None and hasattr(ref_sim, "position"):
                sp = ref_sim.position
                for obj in obj_mgr.valid_objects():
                    try:
                        if getattr(obj, "is_sim", False):
                            continue
                        op = getattr(obj, "position", None)
                        if op is None:
                            continue
                        if abs(float(op.y - sp.y)) > 2.2:
                            continue
                        dist = math.hypot(float(op.x - sp.x), float(op.z - sp.z))
                        if dist > 8.5:
                            continue
                        if room_id is not None and zone is not None and hasattr(build_buy, "get_room_id"):
                            ors = getattr(obj, "routing_surface", None)
                            olevel = getattr(ors, "secondary_id", 0) if ors is not None else 0
                            if build_buy.get_room_id(zone.id, op, olevel) != room_id:
                                continue
                        elif dist > 4.0:
                            continue
                        dname = getattr(getattr(obj, "definition", None), "name", "") or getattr(obj, "__name__", "")
                        low = str(dname).lower()
                        for key, ru_lbl in obj_translate:
                            if key in low:
                                found_keys.add(key)
                                if ru_lbl not in found_labels and len(found_labels) < 5:
                                    found_labels.append(ru_lbl)
                                break
                    except Exception:
                        continue
        except Exception:
            pass

        out["nearbyObjects"] = found_labels
        if found_keys.intersection({"toilet", "bathtub", "shower"}):
            out["room"] = "ванная комната"
            out["roomKnown"] = True
        elif found_keys.intersection({"stove", "oven", "fridge", "refrigerator"}):
            out["room"] = "кухня"
            out["roomKnown"] = True
        elif "bed" in found_keys:
            out["room"] = "спальня"
            out["roomKnown"] = True
        elif found_keys.intersection({"sofa", "couch", "television", "fireplace"}):
            out["room"] = "гостиная"
            out["roomKnown"] = True
        elif found_keys.intersection({"desk", "computer", "bookshelf"}):
            out["room"] = "кабинет"
            out["roomKnown"] = True
        return out

    def detect_requested_action(self, text):
        """Detects explicit physical interaction requests from player text (e.g. 'Давай обнимемся' -> 'hug')."""
        low = str(text or "").lower().strip()
        if not low or re.search(r"\b(?:не|нет|нельзя|перестань|прекрати|нежела\w*|stop|don't|do not)\b", low):
            return None
        if re.search(r"обним\w*|обнят\w*|объяти\w*|давай\s+обним|можно\s+тебя\s+обня", low):
            return "hug"
        if re.search(r"поцелу\w*|флирту\w*|давай\s+поцел", low):
            return "flirt"
        if re.search(r"расскажи\s+анекдот|пошути\b", low):
            return "joke"
        return None

    def record_action_outcome(self, active_id, target_id, outcome):
        if not active_id or not target_id or not isinstance(outcome, dict):
            return
        with self._lock:
            self._last_action_outcomes[(str(active_id), str(target_id))] = {
                "action": outcome.get("action") or "",
                "confirmed": bool(outcome.get("confirmed")),
                "refused": bool(outcome.get("refused")),
                "cancelled": bool(outcome.get("cancelled")),
                "queued": bool(outcome.get("queued")),
                "status": outcome.get("status", ""),
                "actionId": outcome.get("actionId", ""),
                "unavailable": bool(not outcome.get("confirmed") and not outcome.get("refused") and not outcome.get("queued")),
                "reasonCode": outcome.get("reasonCode") or "",
                "reasonText": outcome.get("reasonText") or "",
                "ts": time.time(),
            }

    def get_previous_action_outcome(self, active_id, target_id, max_age_sec=300.0):
        with self._lock:
            rec = self._last_action_outcomes.get((str(active_id or ""), str(target_id or "")))
            if not rec:
                return None
            if (time.time() - float(rec.get("ts") or 0)) > max_age_sec:
                return None
            return dict(rec)

    def get_sim_profile(self, sim_id):
        """Returns full stock TS4 Sim profile card data by sim_id (age, household, spouse, kinship, known traits, mood)."""
        sid = str(sim_id or "").strip()
        if not self._in_ts4:
            snap = self.get_snapshot()
            active = snap.get("activeSim") or {}
            if not sid or sid == str(active.get("id", "")):
                return {"ok": True, "profile": dict(active)}
            c = self._find_contact_dict(sid)
            if c:
                return {"ok": True, "profile": dict(c)}
            return {"ok": False, "profile": None}
        try:
            sim_mgr = self._services.sim_info_manager()
            client = self._services.client_manager().get_first_client()
            active_info = client.active_sim_info if client is not None else None
            if sim_mgr is None or not sid.isdigit():
                return {"ok": False, "profile": None}
            si = sim_mgr.get(int(sid))
            if si is None:
                return {"ok": False, "profile": None}
            inst = si.get_sim_instance() if hasattr(si, "get_sim_instance") else self._find_sim_instance(sid)
            age_info = self._read_age_info(si)
            hh_info = self._get_household_info(si)
            mood_ru, _ = self._translate_mood(si)
            full_name = "{} {}".format(si.first_name, si.last_name).strip() or "Сим"
            spouse_id = getattr(si, "spouse_sim_id", None)
            spouse_name = ""
            if spouse_id:
                sp_info = sim_mgr.get(spouse_id)
                if sp_info is not None:
                    spouse_name = "{} {}".format(sp_info.first_name, sp_info.last_name).strip()
            rel_with_active = self._read_sim_relationship(active_info, si) if (active_info is not None and active_info.sim_id != si.sim_id) else None
            known_tr = self._get_known_traits(active_info, si) if active_info is not None else self._get_traits(si)
            custom_bios = self.store.data.get("bios", {})
            c_gender = "female" if getattr(si, "is_female", False) else "male"
            profile = {
                "id": str(si.sim_id),
                "name": full_name,
                "firstName": si.first_name or full_name.split(" ")[0],
                "gender": c_gender,
                "age": age_info["age"],
                "ageKey": age_info["ageKey"],
                "isAdult": age_info["isAdult"],
                "isMinor": age_info["isMinor"],
                "householdId": hh_info["householdId"],
                "householdName": hh_info["householdName"],
                "householdMembers": hh_info["members"],
                "spouseSimId": str(spouse_id or ""),
                "spouseName": spouse_name,
                "career": self._get_career_name(si),
                "activity": self._get_activity(inst),
                "mood": mood_ru,
                "onLot": self._is_sim_on_active_lot(si),
                "knownTraits": known_tr,
                "traits": known_tr if known_tr else self._get_traits(si),
                "bio": custom_bios.get(str(si.sim_id), ru_grammar.sim_bio_default(c_gender)),
                "accent": self._sim_accent(str(si.sim_id)),
            }
            if rel_with_active:
                profile.update({
                    "sameHousehold": rel_with_active["sameHousehold"],
                    "isAcquaintance": rel_with_active["isAcquaintance"],
                    "hasRelationship": rel_with_active["hasRelationship"],
                    "friendship": rel_with_active["friendship"],
                    "romance": rel_with_active["romance"],
                    "relBits": rel_with_active["relBits"],
                    "sentiments": rel_with_active["sentiments"],
                    "isSpouse": rel_with_active["isSpouse"],
                    "isFiance": rel_with_active["isFiance"],
                    "isInLove": rel_with_active["isInLove"],
                    "marriageStatus": rel_with_active["marriageStatus"],
                    "kinshipRole": rel_with_active["kinshipRole"],
                    "isBloodRelated": rel_with_active["isBloodRelated"],
                })
            return {"ok": True, "profile": profile}
        except Exception as exc:
            self.log_diagnostic("profile", "get_sim_profile", "exception", str(exc), "Ошибка чтения профиля сима", {"simId": sid})
            return {"ok": False, "profile": None}

    def get_live_dialogue_context(self, sim_id):
        """Fetches fresh TS4 mood, age, household, marriage, kinship, relationships, sentiments, conversation tone, room, and previous action outcome."""
        sid = str(sim_id or "").strip()
        if not self._in_ts4:
            snap = self.get_snapshot()
            active = dict(snap.get("activeSim") or {})
            contact = dict(self._find_contact_dict(sid) or {})
            fr = contact.get("friendship")
            is_hurt = bool(isinstance(fr, (int, float)) and fr <= -15)
            rel_stub = {
                "relationVerified": True,
                "isBloodRelated": bool(contact.get("isBloodRelated")),
            }
            elig = self.evaluate_romantic_eligibility(active, contact, rel_stub)
            return {
                "targetSim": contact,
                "activeSim": active,
                "conversationState": {
                    "tone": "hurtful" if is_hurt else "neutral",
                    "label": "Обидный разговор" if is_hurt else "Обычный разговор",
                    "sentiments": list(contact.get("sentiments") or []),
                    "isHostileOrHurt": is_hurt,
                },
                "locationContext": {
                    "room": "",
                    "roomKnown": False,
                    "isOutside": False,
                    "nearbyObjects": [],
                    "activeIsCooking": False,
                    "targetIsCooking": False,
                },
                "romanticEligibility": elig,
                "previousActionOutcome": self.get_previous_action_outcome(active.get("id"), sid),
            }
        try:
            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim_info is None:
                return {}
            active_sim = client.active_sim
            active_info = client.active_sim_info
            target_info = self._services.sim_info_manager().get(int(sid)) if sid.isdigit() else None
            target_inst = target_info.get_sim_instance() if (target_info is not None and hasattr(target_info, "get_sim_instance")) else self._find_sim_instance(sid)

            a_mood, _ = self._translate_mood(active_info)
            a_age = self._read_age_info(active_info)
            a_hh = self._get_household_info(active_info)
            active_patch = {
                "id": str(active_info.sim_id),
                "name": "{} {}".format(active_info.first_name, active_info.last_name).strip(),
                "firstName": active_info.first_name or "Сим",
                "gender": "female" if getattr(active_info, "is_female", False) else "male",
                "age": a_age["age"],
                "ageKey": a_age["ageKey"],
                "isAdult": a_age["isAdult"],
                "isMinor": a_age["isMinor"],
                "householdId": a_hh["householdId"],
                "householdName": a_hh["householdName"],
                "mood": a_mood,
                "activity": self._get_activity(active_sim),
            }
            target_patch = {}
            rel_data = {}
            if target_info is not None:
                t_mood, _ = self._translate_mood(target_info)
                t_age = self._read_age_info(target_info)
                t_hh = self._get_household_info(target_info)
                rel_data = self._read_sim_relationship(active_info, target_info)
                target_patch = {
                    "id": str(target_info.sim_id),
                    "name": "{} {}".format(target_info.first_name, target_info.last_name).strip(),
                    "firstName": target_info.first_name or "Сим",
                    "gender": "female" if getattr(target_info, "is_female", False) else "male",
                    "age": t_age["age"],
                    "ageKey": t_age["ageKey"],
                    "isAdult": t_age["isAdult"],
                    "isMinor": t_age["isMinor"],
                    "householdId": t_hh["householdId"],
                    "householdName": t_hh["householdName"],
                    "sameHousehold": rel_data["sameHousehold"],
                    "isSpouse": rel_data["isSpouse"],
                    "isFiance": rel_data["isFiance"],
                    "isInLove": rel_data["isInLove"],
                    "marriageStatus": rel_data["marriageStatus"],
                    "kinshipRole": rel_data["kinshipRole"],
                    "isBloodRelated": rel_data["isBloodRelated"],
                    "mood": t_mood,
                    "activity": self._get_activity(target_inst),
                    "onLot": self._is_sim_on_active_lot(target_info),
                    "isAcquaintance": rel_data["isAcquaintance"],
                    "hasRelationship": rel_data["hasRelationship"],
                    "friendship": rel_data["friendship"],
                    "romance": rel_data["romance"],
                    "relBits": rel_data["relBits"],
                    "sentiments": rel_data["sentiments"],
                    "knownTraits": rel_data["knownTraits"],
                    "traits": rel_data["knownTraits"] or self._get_traits(target_info),
                }
            conv_state = self._read_conversation_state(active_sim, target_inst, active_info, target_info, rel_data)
            loc_ctx = self._detect_room_and_objects(active_sim, target_inst)
            elig = self.evaluate_romantic_eligibility(active_info, target_info, rel_data)
            prev_act = self.get_previous_action_outcome(str(active_info.sim_id), sid)
            return {
                "targetSim": target_patch,
                "activeSim": active_patch,
                "conversationState": conv_state,
                "locationContext": loc_ctx,
                "romanticEligibility": elig,
                "previousActionOutcome": prev_act,
            }
        except Exception as exc:
            self.log_diagnostic("context", "get_live_dialogue_context", "exception", str(exc), "Ошибка чтения контекста сима", {"simId": sid})
            return {}

    def check_auto_activity_promises(self, pending_promises):
        """Checks pending auto-verifiable activity promises (e.g. cooking/baking together) against live TS4 state."""
        confirmed_ids = []
        if not self._in_ts4 or not pending_promises:
            return confirmed_ids
        try:
            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return confirmed_ids
            active_sim = client.active_sim
            active_cooking = self._is_sim_cooking(active_sim)
            for pr in pending_promises:
                if not isinstance(pr, dict) or pr.get("status") != "pending":
                    continue
                kind = str(pr.get("kind") or "").lower()
                if kind != "cooking":
                    continue
                sid = str(pr.get("simId") or "").strip()
                if not sid.isdigit():
                    continue
                target_info = self._services.sim_info_manager().get(int(sid))
                if target_info is None or not self._is_sim_on_active_lot(target_info):
                    continue
                target_inst = target_info.get_sim_instance() if hasattr(target_info, "get_sim_instance") else None
                if active_cooking or self._is_sim_cooking(target_inst):
                    confirmed_ids.append(pr["id"])
        except Exception:
            pass
        return confirmed_ids

    def _find_sim_instance(self, sim_id):
        if not self._in_ts4 or sim_id is None:
            return None
        try:
            sid = str(sim_id)
            for inst in self._services.sim_info_manager().instanced_sims_gen():
                if str(inst.sim_id) == sid:
                    return inst
        except Exception:
            pass
        return None
