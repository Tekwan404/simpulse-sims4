# -*- coding: utf-8 -*-
"""World snapshot, Sim identity, traits and household information."""
import math
from simpulse import ru_grammar

DAYS_RU = ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"]
DAYS_FULL_RU = ["Воскресенье", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]

MOOD_RU = {
    "Mood_Happy": "Счастье",
    "Mood_Fine": "Обычное",
    "Mood_Inspired": "Вдохновение",
    "Mood_Energized": "Возбуждение",
    "Mood_Focused": "Внимательность",
    "Mood_Confident": "Уверенность",
    "Mood_Playful": "Игривость",
    "Mood_Flirty": "Кокетливость",
    "Mood_Sad": "Грусть",
    "Mood_Angry": "Сердитость",
    "Mood_Tense": "Напряжение",
    "Mood_Uncomfortable": "Дискомфорт",
    "Mood_Embarrassed": "Смущение",
    "Mood_Bored": "Скука",
    "Mood_Dazed": "Ошеломление",
    "Mood_Asleep": "Сон",
}


class GameStateMixin(object):
    def _demo_snapshot(self):
        return {
            "inGame": False,
            "inLiveMode": True,
            "gameVersion": "1.130.60.1030",
            "clock": {
                "dayShort": "Вс",
                "dayFull": "Воскресенье",
                "timeStr": "19:42",
                "hour": 19,
                "minute": 42,
                "absDay": 0,
                "isPaused": False,
                "speed": 1,
            },
            "lot": {
                "name": "Виллоу Крик · Кипарисовая терраса",
                "world": "Виллоу Крик",
                "homeZoneId": "home_1",
                "currentZoneId": "home_1",
                "isHomeLot": True,
            },
            "activeSim": {
                "id": "demo_active",
                "name": "София Морозова",
                "firstName": "София",
                "gender": "female",
                "mood": "Вдохновение",
                "moodKey": "Mood_Inspired",
                "funds": 21450,
                "traits": ["Творческая", "Дружелюбная", "Любительница природы"],
                "bio": "Любит вечерние прогулки по Виллоу Крик, фотографирует город и всегда на связи с друзьями.",
                "accent": "#5b8def",
                "screenX": 0.36,
                "screenY": 0.44,
                "onScreen": True,
            },
            "contacts": [
                {
                    "id": "demo_elena",
                    "name": "Елена Соколова",
                    "firstName": "Елена",
                    "gender": "female",
                    "mood": "Счастье",
                    "onLot": True,
                    "distance": 2.2,
                    "inChatGroup": True,
                    "isAcquaintance": True,
                    "hasRelationship": True,
                    "friendship": 74,
                    "romance": 18,
                    "traits": ["Весёлая", "Меломанка", "Добрая"],
                    "bio": "Обожает уютные кофейни, музыку и спонтанные встречи.",
                    "accent": "#ec6b8a",
                    "screenX": 0.60,
                    "screenY": 0.40,
                    "onScreen": True,
                },
                {
                    "id": "demo_mark",
                    "name": "Марк Громов",
                    "firstName": "Марк",
                    "gender": "male",
                    "mood": "Уверенность",
                    "onLot": True,
                    "distance": 3.4,
                    "inChatGroup": False,
                    "isAcquaintance": True,
                    "hasRelationship": True,
                    "friendship": 62,
                    "romance": 0,
                    "traits": ["Самоуверенный", "Мастер на все руки", "Гурман"],
                    "bio": "Строит веранды, готовит отличный эспрессо и знает всех в районе.",
                    "accent": "#46b99c",
                    "screenX": 0.72,
                    "screenY": 0.42,
                    "onScreen": True,
                },
                {
                    "id": "demo_alisa",
                    "name": "Алиса Ветрова",
                    "firstName": "Алиса",
                    "gender": "female",
                    "mood": "Игривость",
                    "onLot": False,
                    "isAcquaintance": True,
                    "hasRelationship": True,
                    "friendship": 51,
                    "romance": 5,
                    "traits": ["Амбициозная", "Любительница кошек", "Книжный червь"],
                    "bio": "Журналистка из Сан Мишуно, всегда в курсе городских событий.",
                    "accent": "#9b72f2",
                    "screenX": 0.50,
                    "screenY": 0.36,
                    "onScreen": False,
                },
                {
                    "id": "demo_timur",
                    "name": "Тимур Волков",
                    "firstName": "Тимур",
                    "gender": "male",
                    "mood": "Внимательность",
                    "onLot": False,
                    "friendship": 38,
                    "romance": 0,
                    "traits": ["Гений", "Перфекционист", "Одиночка"],
                    "bio": "Увлекается астрономией и шахматами в парке.",
                    "accent": "#f0a24b",
                    "screenX": 0.55,
                    "screenY": 0.37,
                    "onScreen": False,
                },
            ],
        }

    def _sim_accent(self, sim_id):
        palette = ["#5b8def", "#ec6b8a", "#46b99c", "#9b72f2", "#f0a24b", "#38bdf8", "#f472b6"]
        try:
            idx = abs(int(sim_id)) % len(palette)
        except Exception:
            idx = abs(hash(str(sim_id))) % len(palette)
        return palette[idx]

    def _translate_mood(self, sim_info):
        try:
            mood = sim_info.get_mood()
            if mood is not None:
                mname = getattr(mood, "__name__", str(mood))
                for k, v in MOOD_RU.items():
                    if k.lower() in mname.lower():
                        return v, k
                return mname.replace("Mood_", ""), mname
        except Exception:
            pass
        return "Обычное", "Mood_Fine"

    def _get_traits(self, sim_info):
        out = []
        try:
            tracker = getattr(sim_info, "trait_tracker", None)
            if tracker:
                for t in getattr(tracker, "personality_traits", []):
                    name = getattr(t, "__name__", "")
                    clean = name.replace("trait_", "").replace("_", " ").strip()
                    if clean:
                        out.append(clean)
        except Exception:
            pass
        return out[:5] or ["Дружелюбный персонаж"]

    def _read_age_info(self, sim_info):
        """Returns canonical TS4 age tuple dict (never defaults unknown/toddler/infant to adult!)."""
        raw = ""
        try:
            age_obj = getattr(sim_info, "age", None)
            raw = str(getattr(age_obj, "name", "") or age_obj or "").upper().strip()
        except Exception:
            raw = ""
        if "BABY" in raw:
            return {"ageKey": "BABY", "age": "Новорождённый", "isAdult": False, "isMinor": True}
        if "INFANT" in raw:
            return {"ageKey": "INFANT", "age": "Младенец", "isAdult": False, "isMinor": True}
        if "TODDLER" in raw:
            return {"ageKey": "TODDLER", "age": "Малыш", "isAdult": False, "isMinor": True}
        if "CHILD" in raw:
            return {"ageKey": "CHILD", "age": "Ребёнок", "isAdult": False, "isMinor": True}
        if "TEEN" in raw:
            return {"ageKey": "TEEN", "age": "Подросток", "isAdult": False, "isMinor": True}
        if "YOUNGADULT" in raw or "YOUNG_ADULT" in raw:
            return {"ageKey": "YOUNGADULT", "age": "Молодой", "isAdult": True, "isMinor": False}
        if "ELDER" in raw:
            return {"ageKey": "ELDER", "age": "Пожилой", "isAdult": True, "isMinor": False}
        if "ADULT" in raw:
            return {"ageKey": "ADULT", "age": "Взрослый", "isAdult": True, "isMinor": False}
        return {"ageKey": "UNKNOWN", "age": "Неизвестно", "isAdult": False, "isMinor": False}

    def _get_age_ru(self, sim_info):
        return self._read_age_info(sim_info)["age"]

    def _get_household_info(self, sim_info):
        out = {"householdId": "", "householdName": "", "members": []}
        if sim_info is None:
            return out
        try:
            hh = getattr(sim_info, "household", None)
            hh_id = getattr(sim_info, "household_id", None) or (getattr(hh, "id", None) if hh is not None else None)
            if hh_id:
                out["householdId"] = str(hh_id)
            if hh is not None:
                hname = getattr(hh, "name", "") or ""
                if hname:
                    out["householdName"] = str(hname).strip()
                try:
                    for m in hh:
                        m_name = "{} {}".format(getattr(m, "first_name", ""), getattr(m, "last_name", "")).strip()
                        if m_name:
                            out["members"].append({"id": str(getattr(m, "sim_id", "")), "name": m_name})
                except Exception:
                    pass
        except Exception:
            pass
        return out

    def _get_known_traits(self, viewer_info, target_info):
        """Reads stock TS4 Sim Profile known traits via relationship_tracker.get_knowledge(target_id)."""
        if target_info is None:
            return []
        try:
            same_sim = (viewer_info is not None and getattr(viewer_info, "sim_id", None) == getattr(target_info, "sim_id", None))
            same_hh = (
                viewer_info is not None
                and getattr(viewer_info, "household_id", 0)
                and getattr(viewer_info, "household_id", 0) == getattr(target_info, "household_id", 0)
            )
            if same_sim or same_hh:
                return self._get_traits(target_info)
            if viewer_info is not None:
                rt = getattr(viewer_info, "relationship_tracker", None)
                if rt is not None and hasattr(rt, "get_knowledge"):
                    kn = rt.get_knowledge(target_info.sim_id)
                    if kn is not None:
                        kt = getattr(kn, "known_traits", None) or ()
                        out = []
                        for t in kt:
                            name = getattr(t, "__name__", "")
                            clean = name.replace("trait_", "").replace("_", " ").strip()
                            if clean and clean not in out:
                                out.append(clean)
                        return out[:6]
        except Exception:
            pass
        return []

    def _read_genealogy_kinship(self, sim_a, sim_b, raw_bit_names=()):
        """Reads kinship (parent/child/sibling/etc.) and blood relation from TS4 genealogy & family bits."""
        role = ""
        blood = False
        if sim_a is None or sim_b is None:
            return role, blood
        aid = getattr(sim_a, "sim_id", None)
        bid = getattr(sim_b, "sim_id", None)
        try:
            gen_a = getattr(sim_a, "genealogy", None)
            if gen_a is not None and bid is not None:
                if hasattr(gen_a, "get_parent_sim_ids_gen") and bid in list(gen_a.get_parent_sim_ids_gen()):
                    return "Родитель", True
                if hasattr(gen_a, "get_children_sim_ids_gen") and bid in list(gen_a.get_children_sim_ids_gen()):
                    return "Ребёнок", True
                if hasattr(gen_a, "get_siblings_sim_ids_gen") and bid in list(gen_a.get_siblings_sim_ids_gen()):
                    return "Брат/Сестра", True
                if hasattr(gen_a, "get_grandparents_sim_ids_gen") and bid in list(gen_a.get_grandparents_sim_ids_gen()):
                    return "Бабушка/Дедушка", True
                if hasattr(gen_a, "get_grandchildren_sim_ids_gen") and bid in list(gen_a.get_grandchildren_sim_ids_gen()):
                    return "Внук/Внучка", True
                if hasattr(gen_a, "get_family_relation_bit"):
                    fbit = gen_a.get_family_relation_bit(bid)
                    if fbit is not None:
                        raw_bit_names = list(raw_bit_names) + [getattr(fbit, "__name__", str(fbit)).lower()]
        except Exception:
            pass
        try:
            gen_b = getattr(sim_b, "genealogy", None)
            if gen_b is not None and aid is not None:
                if hasattr(gen_b, "get_parent_sim_ids_gen") and aid in list(gen_b.get_parent_sim_ids_gen()):
                    return "Ребёнок", True
                if hasattr(gen_b, "get_children_sim_ids_gen") and aid in list(gen_b.get_children_sim_ids_gen()):
                    return "Родитель", True
        except Exception:
            pass

        bit_kinship = [
            ("family_son_daughter", "Ребёнок", True),
            ("family_parent", "Родитель", True),
            ("family_brother_sister", "Брат/Сестра", True),
            ("family_sibling", "Брат/Сестра", True),
            ("family_grandparent", "Бабушка/Дедушка", True),
            ("family_grandchild", "Внук/Внучка", True),
            ("family_aunt_uncle", "Дядя/Тётя", True),
            ("family_niece_nephew", "Племянник/Племянница", True),
            ("family_cousin", "Кузен/Кузина", True),
            ("family_stepsibling", "Сводный брат/сестра", False),
        ]
        for bn in (raw_bit_names or ()):
            bl = str(bn or "").lower()
            for key, lbl, is_blood in bit_kinship:
                if key in bl:
                    return lbl, is_blood
        return role, blood

    def _get_career_name(self, sim_info):
        try:
            ct = getattr(sim_info, "career_tracker", None)
            if ct and getattr(ct, "careers", None):
                for c in ct.careers.values():
                    cname = getattr(c, "__name__", "") or type(c).__name__
                    clean = cname.replace("career_", "").replace("Adult_", "").replace("_", " ").strip()
                    if clean:
                        return clean
        except Exception:
            pass
        return ""

    def _get_activity(self, sim_inst):
        try:
            if sim_inst is None:
                return ""
            for si in getattr(sim_inst, "si_state", []):
                sname = getattr(si, "__name__", "") or type(si).__name__
                clean = sname.replace("sim_", "").replace("social_", "").replace("_", " ").strip()
                if clean and "stand" not in clean.lower():
                    return clean[:48]
        except Exception:
            pass
        return ""

    def _collect_raw_rel_bit_names(self, rel, sim_a=None, sim_b=None):
        """Reads all TS4 relationship bit names safely (tracker.get_all_bits(other_id) + rel.get_bits(sim_id))."""
        raw_names = []
        seen = set()
        def _add_bits(bits):
            for bit in (bits or ()):
                bname = getattr(bit, "__name__", str(bit)).lower()
                if bname and bname not in seen:
                    seen.add(bname)
                    raw_names.append(bname)
        if sim_a is not None and sim_b is not None:
            for owner, other in ((sim_a, sim_b), (sim_b, sim_a)):
                try:
                    rt = getattr(owner, "relationship_tracker", None)
                    if rt is not None and hasattr(rt, "get_all_bits"):
                        _add_bits(rt.get_all_bits(other.sim_id))
                except Exception:
                    pass
        if rel is not None:
            for arg in ((sim_a.sim_id,) if sim_a is not None else ()):
                try:
                    if hasattr(rel, "get_bits"):
                        _add_bits(rel.get_bits(arg))
                except TypeError:
                    pass
                except Exception:
                    pass
            try:
                if hasattr(rel, "get_bits"):
                    _add_bits(rel.get_bits())
            except Exception:
                pass
        return raw_names

    def _get_rel_bits(self, rel, sim_a=None, sim_b=None, raw_names=None):
        out = []
        try:
            names = raw_names if raw_names is not None else self._collect_raw_rel_bit_names(rel, sim_a, sim_b)
            bit_map = [
                ("married", "Супруги"),
                ("spouse", "Супруги"),
                ("husband_wife", "Супруги"),
                ("engaged", "Помолвлены"),
                ("fiance", "Помолвлены"),
                ("soulmate", "Родственные души"),
                ("lovebirds", "Влюблены"),
                ("lovers", "Влюблены"),
                ("in_love", "Влюблены"),
                ("sweethearts", "Влюблены"),
                ("enamored", "Влюблены"),
                ("significant_other", "Пара"),
                ("girlfriend", "Пара"),
                ("boyfriend", "Пара"),
                ("crush", "Симпатия"),
                ("bff", "Лучшие друзья"),
                ("good_friends", "Хорошие друзья"),
                ("friends", "Друзья"),
                ("despised", "Враги"),
                ("enemy", "Враги"),
                ("disliked", "Неприязнь"),
                ("family_parent", "Родитель"),
                ("family_son_daughter", "Ребёнок"),
                ("family_brother_sister", "Брат/Сестра"),
                ("family_sibling", "Брат/Сестра"),
                ("family", "Родственники"),
                ("coworker", "Коллеги"),
                ("roommate", "Соседи по дому"),
            ]
            for bname in names:
                for key, label in bit_map:
                    if key in bname and label not in out:
                        out.append(label)
        except Exception:
            pass
        return out[:6]

    def _time_of_day_ru(self, hour):
        if 6 <= hour < 12: return "Утро"
        if 12 <= hour < 18: return "День"
        if 18 <= hour < 23: return "Вечер"
        return "Ночь"

    def _get_needs(self, sim_info):
        """Reads real normalized (0..100) Sim motives: hunger, energy, fun, social, hygiene."""
        out = {}
        try:
            ct = getattr(sim_info, "commodity_tracker", None)
            if ct is None:
                return out
            targets = {
                "motive_hunger": "hunger",
                "motive_energy": "energy",
                "motive_fun": "fun",
                "motive_social": "social",
                "motive_hygiene": "hygiene",
            }
            for stat in ct:
                sname = getattr(stat, "__name__", type(stat).__name__).lower()
                for key, label in targets.items():
                    if key in sname:
                        val = float(stat.get_value())  # TS4 motives range -100..+100
                        pct = int(max(0, min(100, round((val + 100.0) / 2.0))))
                        out[label] = pct
                        break
        except Exception:
            pass
        return out


    @staticmethod
    def _live_mode(client, zone):
        """Only report a mode exposed by the build. A running clock is not proof of Live mode."""
        for obj in (client, zone):
            try:
                mode = getattr(obj, "is_in_live_mode", None)
                mode = mode() if callable(mode) else mode
                if isinstance(mode, bool):
                    return mode
                label = str(getattr(getattr(obj, "game_mode", None), "name", "")).upper()
                if label in ("LIVE", "LIVE_MODE"):
                    return True
                if label in ("BUILD_BUY", "BUILD_MODE", "CAS", "MANAGE_WORLDS"):
                    return False
                flag = getattr(obj, "is_in_build_buy", None)
                if (flag() if callable(flag) else flag) is True:
                    return False
            except Exception:
                continue
        return None

    def refresh_snapshot(self):
        if not self._in_ts4:
            return self._cached_snapshot
        try:
            client = self._services.client_manager().get_first_client()
            zone = self._services.current_zone()
            if client is None or zone is None or not getattr(zone, "is_zone_running", False):
                return self._cached_snapshot

            active_sim = client.active_sim
            active_info = client.active_sim_info
            if active_info is None:
                return self._cached_snapshot

            # Clock
            clock_svc = self._services.game_clock_service()
            now_dt = clock_svc.now()
            day_idx = int(now_dt.day()) % 7
            hour = int(now_dt.hour())
            minute = int(now_dt.minute())
            cur_speed = clock_svc.clock_speed
            is_paused = (cur_speed == self._speed_mode.PAUSED)

            # Lot / World
            lot_name = "Текущий участок"
            world_name = "Город"
            try:
                lot = self._services.active_lot()
                if lot and getattr(lot, "name", None):
                    lot_name = str(lot.name)
            except Exception:
                pass
            try:
                region = self._services.current_region()
                if region is not None:
                    world_name = getattr(region, "__name__", "Город").replace("region_", "").replace("_", " ")
            except Exception:
                pass

            # Funds
            funds = 0
            try:
                hh = active_info.household
                if hh:
                    funds = int(hh.funds.money)
            except Exception:
                pass

            a_mood, a_mood_key = self._translate_mood(active_info)
            a_id = str(active_info.sim_id)
            a_name = "{} {}".format(active_info.first_name, active_info.last_name).strip()
            custom_bios = self.store.data.get("bios", {})

            # Contacts: Sims on lot + known relationships
            contacts = []
            seen = {a_id}
            on_lot_map = {}
            try:
                for sim_inst in self._services.sim_info_manager().instanced_sims_gen():
                    on_lot_map[str(sim_inst.sim_id)] = sim_inst
            except Exception:
                pass

            candidates = []
            # 1) Sims currently on lot first
            for sid, sim_inst in on_lot_map.items():
                if sid not in seen:
                    seen.add(sid)
                    candidates.append((sim_inst.sim_info, sim_inst, True))

            # 2) Household members (always backfill spouses, children, family in same house!)
            try:
                hh = getattr(active_info, "household", None)
                if hh is not None:
                    for hh_sim in hh:
                        hsid = str(getattr(hh_sim, "sim_id", ""))
                        if hsid and hsid not in seen:
                            seen.add(hsid)
                            candidates.append((hh_sim, on_lot_map.get(hsid), hsid in on_lot_map))
            except Exception:
                pass

            # 3) Known Sims from relationship tracker (target_sim_gen + legacy iteration for old saves!)
            try:
                rel_tracker = active_info.relationship_tracker
                sim_info_mgr = self._services.sim_info_manager()
                target_ids = []
                if hasattr(rel_tracker, "target_sim_gen"):
                    try:
                        target_ids.extend(list(rel_tracker.target_sim_gen()))
                    except Exception:
                        pass
                try:
                    for rel in rel_tracker:
                        oid = rel.get_other_sim_id(active_info.sim_id)
                        if oid not in target_ids:
                            target_ids.append(oid)
                except Exception:
                    pass
                for other_id in target_ids:
                    osid = str(other_id)
                    if osid in seen:
                        continue
                    other_info = sim_info_mgr.get(other_id)
                    if other_info is not None:
                        rel_data = self._read_sim_relationship(active_info, other_info)
                        if rel_data["isAcquaintance"]:
                            seen.add(osid)
                            candidates.append((other_info, on_lot_map.get(osid), osid in on_lot_map))
            except Exception:
                pass

            for idx, (si, inst, on_lot) in enumerate(candidates[:40]):
                sid = str(si.sim_id)
                full_name = "{} {}".format(si.first_name, si.last_name).strip() or "Сим"
                mood_ru, _ = self._translate_mood(si)
                age_info = self._read_age_info(si)
                hh_info = self._get_household_info(si)
                rel_data = self._read_sim_relationship(active_info, si)
                is_acq = bool(rel_data["isAcquaintance"])
                has_rel = bool(rel_data["hasRelationship"])
                friendship = rel_data["friendship"]
                romance = rel_data["romance"]
                rel_bits = rel_data["relBits"]

                sx, sy, on_scr = self._project_world_to_screen(inst, si, active_sim, idx, is_active=False)
                distance = None
                in_chat_group = False
                if on_lot and inst is not None and active_sim is not None:
                    try:
                        p = inst.position
                        a = active_sim.position
                        distance = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
                    except Exception:
                        distance = None
                    try:
                        if hasattr(active_sim, "is_in_group_with"):
                            in_chat_group = bool(active_sim.is_in_group_with(inst))
                        elif hasattr(active_sim, "get_groups_for_sim_gen"):
                            for g in active_sim.get_groups_for_sim_gen():
                                if inst in g:
                                    in_chat_group = True
                                    break
                    except Exception:
                        in_chat_group = False

                c_gender = "female" if getattr(si, "is_female", False) else "male"
                known_tr = rel_data.get("knownTraits") or []
                contacts.append({
                    "id": sid,
                    "name": full_name,
                    "firstName": si.first_name or full_name.split(" ")[0],
                    "gender": c_gender,
                    "age": age_info["age"],
                    "ageKey": age_info["ageKey"],
                    "isAdult": age_info["isAdult"],
                    "isMinor": age_info["isMinor"],
                    "householdId": hh_info["householdId"],
                    "householdName": hh_info["householdName"],
                    "sameHousehold": bool(rel_data.get("sameHousehold")),
                    "spouseSimId": str(getattr(si, "spouse_sim_id", "") or ""),
                    "isSpouse": bool(rel_data.get("isSpouse")),
                    "isFiance": bool(rel_data.get("isFiance")),
                    "isInLove": bool(rel_data.get("isInLove")),
                    "marriageStatus": rel_data.get("marriageStatus", "none"),
                    "kinshipRole": rel_data.get("kinshipRole", ""),
                    "isBloodRelated": bool(rel_data.get("isBloodRelated")),
                    "career": self._get_career_name(si),
                    "activity": self._get_activity(inst),
                    "mood": mood_ru,
                    "needs": self._get_needs(si),
                    "onLot": bool(on_lot),
                    "distance": distance,
                    "inChatGroup": bool(in_chat_group),
                    "isAcquaintance": is_acq,
                    "hasRelationship": has_rel,
                    "friendship": friendship,
                    "romance": romance,
                    "relBits": rel_bits,
                    "sentiments": rel_data.get("sentiments", []),
                    "knownTraits": known_tr,
                    "traits": known_tr if known_tr else self._get_traits(si),
                    "bio": custom_bios.get(sid, ru_grammar.sim_bio_default(c_gender)),
                    "accent": self._sim_accent(sid),
                    "screenX": sx,
                    "screenY": sy,
                    "onScreen": bool(on_scr and on_lot),
                })

            a_sx, a_sy, a_on_scr = self._project_world_to_screen(active_sim, active_info, active_sim, 0, is_active=True)
            nearby_names = [c["name"] for c in contacts if c.get("onLot")][:6]
            abs_day = 0
            abs_minutes = 0
            try:
                abs_day = int(now_dt.absolute_days())
            except Exception:
                abs_day = day_idx
            try:
                abs_minutes = int(now_dt.absolute_minutes())
            except Exception:
                abs_minutes = abs_day * 1440 + hour * 60 + minute
            cur_zone_id = str(getattr(zone, "id", "") or "")
            home_zone_id = ""
            is_home_lot = False
            try:
                hh = active_info.household
                if hh is not None:
                    home_zone_id = str(getattr(hh, "home_zone_id", "") or "")
                    if cur_zone_id and home_zone_id and cur_zone_id == home_zone_id:
                        is_home_lot = True
                    elif hasattr(self._services, "owning_household_id_of_active_lot"):
                        if self._services.owning_household_id_of_active_lot() == hh.id:
                            is_home_lot = True
            except Exception:
                home_zone_id = ""
                is_home_lot = False
            snap = {
                "inGame": True,
                "inLiveMode": self._live_mode(client, zone),
                "gameVersion": self._installed_game_version,
                "clock": {
                    "dayShort": DAYS_RU[day_idx],
                    "dayFull": DAYS_FULL_RU[day_idx],
                    "timeStr": "{:02d}:{:02d}".format(hour, minute),
                    "timeOfDay": self._time_of_day_ru(hour),
                    "hour": hour,
                    "minute": minute,
                    "absDay": abs_day,
                    "absMinutes": abs_minutes,
                    "isPaused": bool(is_paused),
                    "speed": self._speed_to_int(cur_speed),
                },
                "lot": {
                    "name": lot_name,
                    "world": world_name,
                    "nearbySims": nearby_names,
                    "homeZoneId": home_zone_id,
                    "currentZoneId": cur_zone_id,
                    "isHomeLot": is_home_lot,
                },
                "activeSim": {
                    "id": a_id,
                    "name": a_name or "Активный сим",
                    "firstName": active_info.first_name or "Сим",
                    "gender": "female" if getattr(active_info, "is_female", False) else "male",
                    "age": self._read_age_info(active_info)["age"],
                    "ageKey": self._read_age_info(active_info)["ageKey"],
                    "isAdult": self._read_age_info(active_info)["isAdult"],
                    "isMinor": self._read_age_info(active_info)["isMinor"],
                    "householdId": self._get_household_info(active_info)["householdId"],
                    "householdName": self._get_household_info(active_info)["householdName"],
                    "spouseSimId": str(getattr(active_info, "spouse_sim_id", "") or ""),
                    "career": self._get_career_name(active_info),
                    "activity": self._get_activity(active_sim),
                    "mood": a_mood,
                    "moodKey": a_mood_key,
                    "needs": self._get_needs(active_info),
                    "funds": funds,
                    "traits": self._get_traits(active_info),
                    "knownTraits": self._get_traits(active_info),
                    "bio": custom_bios.get(a_id, "Активный персонаж вашей семьи в The Sims 4."),
                    "accent": self._sim_accent(a_id),
                    "screenX": a_sx,
                    "screenY": a_sy,
                    "onScreen": bool(a_on_scr),
                },
                "contacts": contacts,
            }
            with self._lock:
                self._cached_snapshot = snap
            return snap
        except Exception:
            return self._cached_snapshot

    def get_snapshot(self):
        with self._lock:
            return dict(self._cached_snapshot)
