# -*- coding: utf-8 -*-
"""Read relationship tracks, confirm eligibility and apply relationship changes."""


class GameRelationshipsMixin(object):
    def apply_relationship_delta(self, sim_id, friendship_delta=0, romance_delta=0):
        """Applies real friendship/romance deltas in TS4 and verifies actual before/after track changes."""
        req_f = int(friendship_delta or 0)
        req_r = int(romance_delta or 0)
        if not req_f and not req_r:
            return {
                "ok": True,
                "applied": False,
                "appliedFriendshipDelta": 0,
                "appliedRomanceDelta": 0,
                "friendshipAfter": None,
                "romanceAfter": None,
            }
        if not self._in_ts4:
            return {
                "ok": True,
                "applied": True,
                "demo": True,
                "appliedFriendshipDelta": req_f,
                "appliedRomanceDelta": req_r,
                "friendshipAfter": None,
                "romanceAfter": None,
            }
        try:
            client = self._services.client_manager().get_first_client()
            if client is None or client.active_sim_info is None:
                return {"ok": False, "applied": False, "appliedFriendshipDelta": 0, "appliedRomanceDelta": 0}
            active_info = client.active_sim_info
            target_id = int(sim_id)
            rt = active_info.relationship_tracker
            rel = rt.get_relationship(target_id) if hasattr(rt, "get_relationship") else None
            if rel is None and hasattr(self._services, "relationship_service"):
                try:
                    rel = self._services.relationship_service().find_relationship(active_info.sim_id, target_id)
                except Exception:
                    rel = None
            if rel is None:
                return {"ok": False, "applied": False, "appliedFriendshipDelta": 0, "appliedRomanceDelta": 0}

            def _read_tracks(r_obj):
                f_val = None
                r_val = None
                f_type = None
                r_type = None
                tracker = getattr(r_obj, "relationship_track_tracker", None)
                if tracker is not None:
                    for tr in tracker:
                        tname = getattr(tr, "__name__", type(tr).__name__).lower()
                        try:
                            val = float(tr.get_value())
                        except Exception:
                            continue
                        if "friendship" in tname and f_type is None:
                            f_val = val
                            f_type = type(tr)
                        elif "romance" in tname and r_type is None:
                            r_val = val
                            r_type = type(tr)
                return f_val, r_val, f_type, r_type

            f_before, r_before, f_type, r_type = _read_tracks(rel)
            if req_f and f_type is not None:
                rt.add_relationship_score(target_id, float(req_f), f_type)
            if req_r and r_type is not None:
                rt.add_relationship_score(target_id, float(req_r), r_type)

            f_after, r_after, _, _ = _read_tracks(rel)
            applied_f = int(round(f_after - f_before)) if (req_f and f_before is not None and f_after is not None) else 0
            applied_r = int(round(r_after - r_before)) if (req_r and r_before is not None and r_after is not None) else 0
            applied = bool(applied_f != 0 or applied_r != 0)
            return {
                "ok": True,
                "applied": applied,
                "appliedFriendshipDelta": applied_f,
                "appliedRomanceDelta": applied_r,
                "friendshipAfter": int(round(f_after)) if f_after is not None else None,
                "romanceAfter": int(round(r_after)) if r_after is not None else None,
            }
        except Exception as exc:
            self.log_diagnostic("relationship", "apply_delta", "exception", str(exc), "Не удалось применить изменение отношений", {"simId": str(sim_id)})
            return {"ok": False, "applied": False, "appliedFriendshipDelta": 0, "appliedRomanceDelta": 0}

    def _read_sim_sentiments(self, rel, sim_id=None):
        """Extracts human-readable Russian sentiments from a TS4 Relationship object."""
        out = []
        if rel is None:
            return out
        sentiment_map = [
            ("furious", "Ярость на собеседника", True),
            ("bitter", "Горечь / обида", True),
            ("hurt", "Обида", True),
            ("grudge", "Злопамятность", True),
            ("guilty", "Чувство вины", False),
            ("festering", "Затаённая обида", True),
            ("awkward", "Неловкость", True),
            ("enamored", "Влюблённость", False),
            ("adoring", "Обожание", False),
            ("close", "Близость", False),
            ("happy", "Тёплое воспоминание", False),
            ("motivating", "Вдохновение", False),
        ]
        raw_names = []
        try:
            for attr in ("sentiment_track_tracker", "get_all_bits", "get_bits"):
                obj = getattr(rel, attr, None)
                if obj is None:
                    continue
                items = obj() if callable(obj) else obj
                for it in (items or []):
                    nm = getattr(it, "__name__", type(it).__name__ if not isinstance(it, str) else it).lower()
                    if "sentiment" in nm or any(k in nm for k, _, _ in sentiment_map):
                        raw_names.append(nm)
        except Exception:
            pass
        seen = set()
        for nm in raw_names:
            for key, label, _ in sentiment_map:
                if key in nm and label not in seen:
                    seen.add(label)
                    out.append(label)
        return out[:5]

    def evaluate_romantic_eligibility(self, actor_info, target_info, rel_data=None, require_adults_only=False):
        """Strictly verifies age of ALL participants, blood kinship, and relation knowledge before any romantic/intimate action."""
        if actor_info is None or target_info is None:
            return {"romanticAllowed": False, "intimateAllowed": False, "reasonCode": "sim_missing", "reasonText": "данные одного из симов недоступны"}

        if isinstance(actor_info, dict):
            a_key = str(actor_info.get("ageKey") or "UNKNOWN").upper()
        else:
            a_key = self._read_age_info(actor_info)["ageKey"]
        if isinstance(target_info, dict):
            t_key = str(target_info.get("ageKey") or "UNKNOWN").upper()
        else:
            t_key = self._read_age_info(target_info)["ageKey"]

        adult_keys = ("YOUNGADULT", "YOUNG_ADULT", "ADULT", "ELDER")
        child_keys = ("BABY", "INFANT", "TODDLER", "CHILD")

        if a_key not in adult_keys + child_keys + ("TEEN",) or t_key not in adult_keys + child_keys + ("TEEN",):
            return {"romanticAllowed": False, "intimateAllowed": False, "reasonCode": "age_unknown", "reasonText": "возраст одного из симов неизвестен — романтическое/интимное действие недоступно"}
        if a_key in child_keys or t_key in child_keys:
            return {"romanticAllowed": False, "intimateAllowed": False, "reasonCode": "minor_not_allowed", "reasonText": "романтические действия недоступны для детей и малышей"}

        a_adult = a_key in adult_keys
        t_adult = t_key in adult_keys
        if a_adult != t_adult:
            return {"romanticAllowed": False, "intimateAllowed": False, "reasonCode": "age_mismatch", "reasonText": "романтические действия между взрослым и подростком недоступны"}

        if rel_data is None and not isinstance(actor_info, dict) and not isinstance(target_info, dict):
            rel_data = self._read_sim_relationship(actor_info, target_info)
        if not isinstance(rel_data, dict) or not rel_data.get("relationVerified", False):
            return {"romanticAllowed": False, "intimateAllowed": False, "reasonCode": "relation_unknown", "reasonText": "тип связи между симами не подтверждён — интимное действие недоступно"}
        if rel_data.get("isBloodRelated"):
            return {"romanticAllowed": False, "intimateAllowed": False, "reasonCode": "blood_related", "reasonText": "романтические и интимные действия между родственниками недоступны"}

        both_adults = bool(a_adult and t_adult)
        if require_adults_only and not both_adults:
            return {"romanticAllowed": False, "intimateAllowed": False, "reasonCode": "adults_only", "reasonText": "интимные действия доступны только между взрослыми симами"}

        return {"romanticAllowed": True, "intimateAllowed": both_adults, "reasonCode": "ok", "reasonText": ""}

    def get_sim_relationships(self, sim_id):
        """Reads REAL TS4 relationships specifically for the opened profile's sim_id (spouses, family, romance, acquaintances)."""
        sid = str(sim_id or "").strip()
        if not self._in_ts4:
            snap = self.get_snapshot()
            active = snap.get("activeSim") or {}
            contacts = snap.get("contacts") or []
            if not sid or sid == str(active.get("id", "")):
                links = [c for c in contacts if c.get("isAcquaintance") or c.get("hasRelationship")]
                return {"ok": True, "subject": active, "links": links}
            subj = next((c for c in contacts if str(c.get("id", "")) == sid), None)
            if subj is None:
                return {"ok": True, "subject": {"id": sid, "name": "Персонаж"}, "links": []}
            demo_links = []
            if subj.get("isAcquaintance") or subj.get("hasRelationship"):
                demo_links.append({
                    "id": str(active.get("id", "demo_active")),
                    "name": active.get("name", "София Морозова"),
                    "firstName": active.get("firstName", "София"),
                    "gender": active.get("gender", "female"),
                    "accent": active.get("accent", "#5b8def"),
                    "mood": active.get("mood", "Вдохновение"),
                    "isAcquaintance": True,
                    "hasRelationship": True,
                    "friendship": subj.get("friendship"),
                    "romance": subj.get("romance"),
                    "relBits": list(subj.get("relBits") or []),
                    "sentiments": list(subj.get("sentiments") or []),
                    "isSpouse": bool(subj.get("isSpouse")),
                    "isInLove": bool(subj.get("isInLove")),
                    "kinshipRole": subj.get("kinshipRole", ""),
                    "sameHousehold": bool(subj.get("sameHousehold")),
                })
            return {"ok": True, "subject": subj, "links": demo_links}

        try:
            sim_mgr = self._services.sim_info_manager()
            if sim_mgr is None or not sid.isdigit():
                return {"ok": False, "subject": {"id": sid, "name": "Персонаж"}, "links": []}
            subject_info = sim_mgr.get(int(sid))
            if subject_info is None:
                return {"ok": False, "subject": {"id": sid, "name": "Персонаж"}, "links": []}

            subj_name = "{} {}".format(subject_info.first_name, subject_info.last_name).strip() or "Сим"
            subj_mood, _ = self._translate_mood(subject_info)
            subj_age = self._read_age_info(subject_info)
            subj_hh = self._get_household_info(subject_info)
            subject_dict = {
                "id": str(subject_info.sim_id),
                "name": subj_name,
                "firstName": subject_info.first_name or subj_name.split(" ")[0],
                "gender": "female" if getattr(subject_info, "is_female", False) else "male",
                "age": subj_age["age"],
                "ageKey": subj_age["ageKey"],
                "householdName": subj_hh["householdName"],
                "mood": subj_mood,
                "accent": self._sim_accent(str(subject_info.sim_id)),
            }

            links = []
            seen = {str(subject_info.sim_id)}
            candidate_ids = []
            # 1) Household members & spouse first
            sp_id = getattr(subject_info, "spouse_sim_id", None)
            if sp_id:
                candidate_ids.append(sp_id)
            hh = getattr(subject_info, "household", None)
            if hh is not None:
                try:
                    for m in hh:
                        if m.sim_id not in candidate_ids:
                            candidate_ids.append(m.sim_id)
                except Exception:
                    pass
            # 2) Relationship tracker targets (target_sim_gen + legacy iteration)
            rel_tracker = getattr(subject_info, "relationship_tracker", None)
            if rel_tracker is not None:
                if hasattr(rel_tracker, "target_sim_gen"):
                    try:
                        for tid in rel_tracker.target_sim_gen():
                            if tid not in candidate_ids:
                                candidate_ids.append(tid)
                    except Exception:
                        pass
                try:
                    for rel in rel_tracker:
                        oid = rel.get_other_sim_id(subject_info.sim_id)
                        if oid not in candidate_ids:
                            candidate_ids.append(oid)
                except Exception:
                    pass

            for other_id in candidate_ids:
                try:
                    osid = str(other_id)
                    if osid in seen:
                        continue
                    other_info = sim_mgr.get(other_id)
                    if other_info is None:
                        continue
                    rel_data = self._read_sim_relationship(subject_info, other_info)
                    if not rel_data["isAcquaintance"]:
                        continue
                    seen.add(osid)
                    oname = "{} {}".format(other_info.first_name, other_info.last_name).strip() or "Сим"
                    omood, _ = self._translate_mood(other_info)
                    oage = self._read_age_info(other_info)
                    links.append({
                        "id": osid,
                        "name": oname,
                        "firstName": other_info.first_name or oname.split(" ")[0],
                        "gender": "female" if getattr(other_info, "is_female", False) else "male",
                        "age": oage["age"],
                        "ageKey": oage["ageKey"],
                        "mood": omood,
                        "accent": self._sim_accent(osid),
                        "isAcquaintance": True,
                        "hasRelationship": True,
                        "friendship": rel_data["friendship"],
                        "romance": rel_data["romance"],
                        "relBits": rel_data["relBits"],
                        "sentiments": rel_data["sentiments"],
                        "isSpouse": rel_data["isSpouse"],
                        "isFiance": rel_data["isFiance"],
                        "isInLove": rel_data["isInLove"],
                        "marriageStatus": rel_data["marriageStatus"],
                        "kinshipRole": rel_data["kinshipRole"],
                        "isBloodRelated": rel_data["isBloodRelated"],
                        "sameHousehold": rel_data["sameHousehold"],
                    })
                except Exception:
                    continue

            links.sort(key=lambda c: (0 if c.get("isSpouse") else (1 if c.get("isFiance") else (2 if c.get("sameHousehold") else 3)), -(abs(c.get("friendship") or 0) + abs(c.get("romance") or 0))))
            return {"ok": True, "subject": subject_dict, "links": links[:24]}
        except Exception as exc:
            self.log_diagnostic("relations", "get_sim_relationships", "exception", str(exc), "Ошибка чтения связей сима", {"simId": sid})
            return {"ok": False, "subject": {"id": sid, "name": "Персонаж"}, "links": []}

    def _read_sim_relationship(self, active_info, target_info):
        """Reads stock TS4 relationship data: friendship, romance (RelationshipTrack), marriage, kinship, bits, sentiments, household, known traits."""
        result = {
            "isAcquaintance": False,
            "hasRelationship": False,
            "relationVerified": False,
            "friendship": None,
            "romance": None,
            "relBits": [],
            "sentiments": [],
            "isSpouse": False,
            "isFiance": False,
            "isInLove": False,
            "marriageStatus": "none",
            "kinshipRole": "",
            "isBloodRelated": False,
            "sameHousehold": False,
            "knownTraits": [],
        }
        if active_info is None or target_info is None:
            return result

        try:
            a_hh = getattr(active_info, "household_id", 0) or 0
            t_hh = getattr(target_info, "household_id", 0) or 0
            same_household = bool(a_hh and t_hh and a_hh == t_hh)
        except Exception:
            same_household = False
        result["sameHousehold"] = same_household

        # Direct SimInfo spouse / fiance checks (exact stock TS4 Sim Profile source!)
        is_spouse = False
        is_fiance = False
        try:
            if getattr(active_info, "spouse_sim_id", None) == target_info.sim_id or getattr(target_info, "spouse_sim_id", None) == active_info.sim_id:
                is_spouse = True
            if getattr(active_info, "fiance_sim_id", None) == target_info.sim_id or getattr(target_info, "fiance_sim_id", None) == active_info.sim_id:
                is_fiance = True
        except Exception:
            pass

        rel = None
        try:
            if self._in_ts4 and hasattr(self._services, "relationship_service"):
                rsvc = self._services.relationship_service()
                if rsvc is not None and hasattr(rsvc, "find_relationship"):
                    rel = rsvc.find_relationship(active_info.sim_id, target_info.sim_id)
        except Exception:
            rel = None
        if rel is None:
            try:
                rt = getattr(active_info, "relationship_tracker", None)
                if rt is not None and hasattr(rt, "get_relationship"):
                    rel = rt.get_relationship(target_info.sim_id)
            except Exception:
                rel = None

        raw_bit_names = self._collect_raw_rel_bit_names(rel, active_info, target_info)
        kinship_role, is_blood_related = self._read_genealogy_kinship(active_info, target_info, raw_bit_names)
        result["kinshipRole"] = kinship_role
        result["isBloodRelated"] = is_blood_related
        # Empty lists and a missing genealogy API are not evidence of unrelatedness.
        verified_family_query = bool(is_blood_related)
        for owner, other in ((active_info, target_info), (target_info, active_info)):
            try:
                query = getattr(getattr(owner, "genealogy", None), "get_family_relation_bit", None)
                if callable(query):
                    bit = query(other.sim_id)
                    if bit is None:  # explicit successful family lookup: no family bit
                        verified_family_query = True
                    elif kinship_role:
                        verified_family_query = True
                    else:  # unknown positive family relation: do not enable romantic actions
                        result["isBloodRelated"] = True
            except Exception:
                pass
        result["relationVerified"] = verified_family_query

        if any(("married" in b or "spouse" in b or "husband_wife" in b) for b in raw_bit_names):
            is_spouse = True
        if not is_spouse and any(("engaged" in b or "fiance" in b) for b in raw_bit_names):
            is_fiance = True
        is_partner = any(("significant_other" in b or "girlfriend" in b or "boyfriend" in b) for b in raw_bit_names)

        # Read official TS4 RelationshipTrack scores (FRIENDSHIP_TRACK & ROMANCE_TRACK) first!
        friendship = None
        romance = None
        try:
            from relationships.relationship_track import RelationshipTrack
            fr_track = getattr(RelationshipTrack, "FRIENDSHIP_TRACK", None)
            rom_track = getattr(RelationshipTrack, "ROMANCE_TRACK", None)
            for owner, other in ((active_info, target_info), (target_info, active_info)):
                rt = getattr(owner, "relationship_tracker", None)
                if rt is None or not hasattr(rt, "get_relationship_score"):
                    continue
                if friendship is None and fr_track is not None:
                    try:
                        val = rt.get_relationship_score(other.sim_id, track=fr_track)
                        if val is not None:
                            friendship = max(-100, min(100, int(round(float(val)))))
                    except Exception:
                        pass
                if romance is None and rom_track is not None:
                    try:
                        val = rt.get_relationship_score(other.sim_id, track=rom_track)
                        if val is not None:
                            romance = max(-100, min(100, int(round(float(val)))))
                    except Exception:
                        pass
                if friendship is not None and romance is not None:
                    break
        except Exception:
            pass

        # Fallback to track trackers on rel (bidirectional_track_tracker / relationship_track_tracker)
        if rel is not None and (friendship is None or romance is None):
            for tr_attr in ("bidirectional_track_tracker", "relationship_track_tracker"):
                tracker = getattr(rel, tr_attr, None)
                if tracker is None:
                    continue
                try:
                    for tr in tracker:
                        tname = getattr(tr, "__name__", type(tr).__name__).lower()
                        val = int(round(float(tr.get_value())))
                        if friendship is None and "friendship" in tname:
                            friendship = max(-100, min(100, val))
                        elif romance is None and "romance" in tname:
                            romance = max(-100, min(100, val))
                except Exception:
                    pass

        has_met = bool(same_household or is_spouse or is_fiance or is_partner or bool(kinship_role))
        if not has_met and rel is not None:
            try:
                from relationships.global_relationship_tuning import RelationshipGlobalTuning
                has_met_bit = getattr(RelationshipGlobalTuning, "HAS_MET_RELATIONSHIP_BIT", None)
                if has_met_bit is not None and hasattr(rel, "has_bit"):
                    try:
                        has_met = bool(rel.has_bit(active_info.sim_id, has_met_bit))
                    except TypeError:
                        has_met = bool(rel.has_bit(has_met_bit))
            except Exception:
                pass
        if not has_met:
            known_keys = (
                "has_met", "family", "friend", "romantic", "spouse", "married", "engaged",
                "significant_other", "acquaintance", "coworker", "roommate", "lovebirds",
                "soulmate", "neighbor", "despised", "disliked", "enemy", "bff",
            )
            if any(any(k in b for k in known_keys) for b in raw_bit_names):
                has_met = True
        if not has_met and ((friendship is not None and friendship != 0) or (romance is not None and romance != 0)):
            has_met = True

        if not has_met:
            return result

        rel_bits = self._get_rel_bits(rel, active_info, target_info, raw_names=raw_bit_names)
        if is_spouse and "Супруги" not in rel_bits:
            rel_bits.insert(0, "Супруги")
        elif is_fiance and "Помолвлены" not in rel_bits:
            rel_bits.insert(0, "Помолвлены")
        if kinship_role and kinship_role not in rel_bits:
            rel_bits.insert(0, kinship_role)

        is_in_love = bool(
            (romance is not None and romance >= 40)
            or any(k in b for b in raw_bit_names for k in ("lovebirds", "soulmate", "lovers", "in_love", "sweethearts", "enamored"))
        )
        if is_in_love and "Влюблены" not in rel_bits:
            rel_bits.append("Влюблены")

        result["isAcquaintance"] = True
        result["hasRelationship"] = True
        result["friendship"] = friendship
        result["romance"] = romance
        result["relBits"] = rel_bits[:6]
        result["sentiments"] = self._read_sim_sentiments(rel, target_info.sim_id)
        result["isSpouse"] = is_spouse
        result["isFiance"] = is_fiance
        result["isInLove"] = is_in_love
        result["marriageStatus"] = "married" if is_spouse else ("engaged" if is_fiance else ("partner" if is_partner else "none"))
        result["knownTraits"] = self._get_known_traits(active_info, target_info)
        return result
