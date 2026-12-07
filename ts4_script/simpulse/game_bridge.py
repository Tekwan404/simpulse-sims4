# -*- coding: utf-8 -*-
import math
import threading
import time

try:
    import services
    import clock
    from clock import ClockSpeedMode
    IN_TS4 = True
except Exception:
    IN_TS4 = False
    ClockSpeedMode = None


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


class GameBridge(object):
    def __init__(self, store):
        self.store = store
        self._saved_speed = None
        self._lock = threading.RLock()
        self._action_cache = None
        self._last_action_debug = {}
        self._pending_approach = None
        self._approach_seq = 0
        self._cached_snapshot = self._demo_snapshot()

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
                "isPaused": False,
                "speed": 1,
            },
            "lot": {
                "name": "Виллоу Крик · Кипарисовая терраса",
                "world": "Виллоу Крик",
            },
            "activeSim": {
                "id": "demo_active",
                "name": "София Морозова",
                "firstName": "София",
                "mood": "Вдохновение",
                "moodKey": "Mood_Inspired",
                "funds": 21450,
                "traits": ["Творческая", "Дружелюбная", "Любительница природы"],
                "bio": "Любит вечерние прогулки по Виллоу Крик, фотографирует город и всегда на связи с друзьями.",
                "accent": "#5b8def",
            },
            "contacts": [
                {
                    "id": "demo_elena",
                    "name": "Елена Соколова",
                    "firstName": "Елена",
                    "mood": "Счастье",
                    "onLot": True,
                    "distance": 2.2,
                    "inChatGroup": True,
                    "friendship": 74,
                    "romance": 18,
                    "traits": ["Весёлая", "Меломанка", "Добрая"],
                    "bio": "Обожает уютные кофейни, музыку и спонтанные встречи.",
                    "accent": "#ec6b8a",
                    "screenX": 0.44,
                    "screenY": 0.38,
                },
                {
                    "id": "demo_mark",
                    "name": "Марк Громов",
                    "firstName": "Марк",
                    "mood": "Уверенность",
                    "onLot": True,
                    "distance": 3.4,
                    "inChatGroup": False,
                    "friendship": 62,
                    "romance": 0,
                    "traits": ["Самоуверенный", "Мастер на все руки", "Гурман"],
                    "bio": "Строит веранды, готовит отличный эспрессо и знает всех в районе.",
                    "accent": "#46b99c",
                    "screenX": 0.62,
                    "screenY": 0.41,
                },
                {
                    "id": "demo_alisa",
                    "name": "Алиса Ветрова",
                    "firstName": "Алиса",
                    "mood": "Игривость",
                    "onLot": False,
                    "friendship": 51,
                    "romance": 5,
                    "traits": ["Амбициозная", "Любительница кошек", "Книжный червь"],
                    "bio": "Журналистка из Сан Мишуно, всегда в курсе городских событий.",
                    "accent": "#9b72f2",
                    "screenX": 0.50,
                    "screenY": 0.36,
                },
                {
                    "id": "demo_timur",
                    "name": "Тимур Волков",
                    "firstName": "Тимур",
                    "mood": "Внимательность",
                    "onLot": False,
                    "friendship": 38,
                    "romance": 0,
                    "traits": ["Гений", "Перфекционист", "Одиночка"],
                    "bio": "Увлекается астрономией и шахматами в парке.",
                    "accent": "#f0a24b",
                    "screenX": 0.55,
                    "screenY": 0.37,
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

    def _get_age_ru(self, sim_info):
        try:
            age = str(getattr(sim_info, "age", "")).upper()
            if "CHILD" in age: return "Ребёнок"
            if "TEEN" in age: return "Подросток"
            if "YOUNGADULT" in age: return "Молодой"
            if "ADULT" in age: return "Взрослый"
            if "ELDER" in age: return "Пожилой"
        except Exception:
            pass
        return "Взрослый"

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

    def _get_rel_bits(self, rel):
        out = []
        try:
            if rel is None:
                return out
            bit_map = [
                ("spouse", "Супруги"),
                ("engaged", "Помолвлены"),
                ("significant_other", "Пара"),
                ("bff", "Лучшие друзья"),
                ("good_friends", "Хорошие друзья"),
                ("friends", "Друзья"),
                ("despised", "Враги"),
                ("disliked", "Неприязнь"),
                ("family", "Родственники"),
                ("coworker", "Коллеги"),
            ]
            for bit in rel.get_bits():
                bname = getattr(bit, "__name__", str(bit)).lower()
                for key, label in bit_map:
                    if key in bname and label not in out:
                        out.append(label)
        except Exception:
            pass
        return out[:4]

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

    def _estimate_screen_anchor(self, sim_inst, active_inst, index):
        # Smooth relative projection estimate based on Sim 3D position vs Active Sim
        try:
            if sim_inst is not None and active_inst is not None:
                p = sim_inst.position
                a = active_inst.position
                dx = float(p.x - a.x)
                dz = float(p.z - a.z)
                # Map nearby offset (-8..8 tiles) around center screen
                sx = 0.50 + max(-0.28, min(0.28, dx * 0.045))
                sy = 0.36 + max(-0.12, min(0.14, dz * 0.02))
                return round(sx, 3), round(sy, 3)
        except Exception:
            pass
        offsets = [(0.48, 0.36), (0.60, 0.39), (0.37, 0.39), (0.54, 0.34)]
        return offsets[index % len(offsets)]

    def refresh_snapshot(self):
        if not IN_TS4:
            return self._cached_snapshot
        try:
            client = services.client_manager().get_first_client()
            zone = services.current_zone()
            if client is None or zone is None or not getattr(zone, "is_zone_running", False):
                return self._cached_snapshot

            active_sim = client.active_sim
            active_info = client.active_sim_info
            if active_info is None:
                return self._cached_snapshot

            # Clock
            clock_svc = services.game_clock_service()
            now_dt = clock_svc.now()
            day_idx = int(now_dt.day()) % 7
            hour = int(now_dt.hour())
            minute = int(now_dt.minute())
            cur_speed = clock_svc.clock_speed
            is_paused = (cur_speed == ClockSpeedMode.PAUSED)

            # Lot / World
            lot_name = "Текущий участок"
            world_name = "Город"
            try:
                lot = services.active_lot()
                if lot and getattr(lot, "name", None):
                    lot_name = str(lot.name)
            except Exception:
                pass
            try:
                region = services.current_region()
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
                for sim_inst in services.sim_info_manager().instanced_sims_gen():
                    on_lot_map[str(sim_inst.sim_id)] = sim_inst
            except Exception:
                pass

            candidates = []
            # 1) Sims currently on lot first
            for sid, sim_inst in on_lot_map.items():
                if sid not in seen:
                    seen.add(sid)
                    candidates.append((sim_inst.sim_info, sim_inst, True))

            # 2) Known Sims from relationship tracker
            try:
                rel_tracker = active_info.relationship_tracker
                sim_info_mgr = services.sim_info_manager()
                for rel in rel_tracker:
                    other_id = rel.get_other_sim_id(active_info.sim_id)
                    osid = str(other_id)
                    if osid in seen:
                        continue
                    other_info = sim_info_mgr.get(other_id)
                    if other_info is not None and not getattr(other_info, "is_baby", False):
                        seen.add(osid)
                        candidates.append((other_info, on_lot_map.get(osid), osid in on_lot_map))
            except Exception:
                pass

            # 3) Fallback: other household/world sims if list is still short
            if len(contacts) + len(candidates) < 6:
                try:
                    for si in services.sim_info_manager().get_all():
                        sid = str(si.sim_id)
                        if sid in seen:
                            continue
                        if getattr(si, "is_human", True):
                            seen.add(sid)
                            candidates.append((si, on_lot_map.get(sid), sid in on_lot_map))
                        if len(candidates) >= 18:
                            break
                except Exception:
                    pass

            for idx, (si, inst, on_lot) in enumerate(candidates[:24]):
                sid = str(si.sim_id)
                full_name = "{} {}".format(si.first_name, si.last_name).strip() or "Сим"
                mood_ru, _ = self._translate_mood(si)
                friendship = 25
                romance = 0
                rel_bits = []
                try:
                    rt = active_info.relationship_tracker
                    rel = rt.get_relationship(si.sim_id) if hasattr(rt, "get_relationship") else None
                    if rel is not None:
                        rel_bits = self._get_rel_bits(rel)
                        for tr in rel.relationship_track_tracker:
                            tname = getattr(tr, "__name__", "").lower()
                            val = int(tr.get_value())
                            if "friendship" in tname:
                                friendship = max(-100, min(100, val))
                            elif "romance" in tname:
                                romance = max(-100, min(100, val))
                except Exception:
                    pass

                sx, sy = self._estimate_screen_anchor(inst, active_sim, idx)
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

                contacts.append({
                    "id": sid,
                    "name": full_name,
                    "firstName": si.first_name or full_name.split(" ")[0],
                    "gender": "female" if getattr(si, "is_female", False) else "male",
                    "age": self._get_age_ru(si),
                    "career": self._get_career_name(si),
                    "activity": self._get_activity(inst),
                    "mood": mood_ru,
                    "needs": self._get_needs(si),
                    "onLot": bool(on_lot),
                    "distance": distance,
                    "inChatGroup": bool(in_chat_group),
                    "friendship": friendship,
                    "romance": romance,
                    "relBits": rel_bits,
                    "traits": self._get_traits(si),
                    "bio": custom_bios.get(sid, "Житель мира The Sims 4. Открыт(а) к общению и новым историям."),
                    "accent": self._sim_accent(sid),
                    "screenX": sx,
                    "screenY": sy,
                })

            nearby_names = [c["name"] for c in contacts if c.get("onLot")][:6]
            snap = {
                "inGame": True,
                "inLiveMode": True,
                "gameVersion": "1.130.60.1030",
                "clock": {
                    "dayShort": DAYS_RU[day_idx],
                    "dayFull": DAYS_FULL_RU[day_idx],
                    "timeStr": "{:02d}:{:02d}".format(hour, minute),
                    "timeOfDay": self._time_of_day_ru(hour),
                    "hour": hour,
                    "minute": minute,
                    "isPaused": bool(is_paused),
                    "speed": 0 if is_paused else 1,
                },
                "lot": {
                    "name": lot_name,
                    "world": world_name,
                    "nearbySims": nearby_names,
                },
                "activeSim": {
                    "id": a_id,
                    "name": a_name or "Активный сим",
                    "firstName": active_info.first_name or "Сим",
                    "gender": "female" if getattr(active_info, "is_female", False) else "male",
                    "age": self._get_age_ru(active_info),
                    "career": self._get_career_name(active_info),
                    "activity": self._get_activity(active_sim),
                    "mood": a_mood,
                    "moodKey": a_mood_key,
                    "needs": self._get_needs(active_info),
                    "funds": funds,
                    "traits": self._get_traits(active_info),
                    "bio": custom_bios.get(a_id, "Активный персонаж вашей семьи в The Sims 4."),
                    "accent": self._sim_accent(a_id),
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

    def pause_for_input(self):
        if not IN_TS4:
            return {"ok": True, "wasPaused": False}
        try:
            clock_svc = services.game_clock_service()
            if self._saved_speed is None:
                self._saved_speed = clock_svc.clock_speed
            was_paused = (self._saved_speed == ClockSpeedMode.PAUSED)
            if not was_paused:
                clock_svc.set_clock_speed(ClockSpeedMode.PAUSED)
            return {"ok": True, "wasPaused": was_paused}
        except Exception:
            return {"ok": False}

    def restore_speed_after_input(self):
        if not IN_TS4:
            return {"ok": True}
        try:
            clock_svc = services.game_clock_service()
            if self._saved_speed is not None:
                clock_svc.set_clock_speed(self._saved_speed)
                self._saved_speed = None
            return {"ok": True}
        except Exception:
            return {"ok": False}

    def apply_relationship_delta(self, sim_id, friendship_delta=0, romance_delta=0):
        """Applies real friendship/romance deltas in The Sims 4 relationship tracker."""
        if not IN_TS4 or (not friendship_delta and not romance_delta):
            return {"ok": True, "applied": False}
        try:
            client = services.client_manager().get_first_client()
            if client is None or client.active_sim_info is None:
                return {"ok": False}
            active_info = client.active_sim_info
            target_id = int(sim_id)
            rt = active_info.relationship_tracker
            rel = rt.get_relationship(target_id) if hasattr(rt, "get_relationship") else None
            if rel is None:
                return {"ok": False}
            applied = False
            for tr in rel.relationship_track_tracker:
                tname = getattr(tr, "__name__", "").lower()
                if friendship_delta and "friendship" in tname:
                    rt.add_relationship_score(target_id, float(friendship_delta), type(tr))
                    applied = True
                elif romance_delta and "romance" in tname:
                    rt.add_relationship_score(target_id, float(romance_delta), type(tr))
                    applied = True
            return {"ok": True, "applied": applied}
        except Exception:
            return {"ok": False}

    def _find_sim_instance(self, sim_id):
        if not IN_TS4 or sim_id is None:
            return None
        try:
            sid = str(sim_id)
            for inst in services.sim_info_manager().instanced_sims_gen():
                if str(inst.sim_id) == sid:
                    return inst
        except Exception:
            pass
        return None

    def _find_active_chat_si(self, sim_inst, other_inst):
        if not IN_TS4 or sim_inst is None or other_inst is None:
            return None
        try:
            all_ints = []
            if hasattr(sim_inst, "si_state"):
                all_ints.extend(list(sim_inst.si_state))
            if hasattr(sim_inst, "queue"):
                all_ints.extend(list(sim_inst.queue))
            for si in all_ints:
                if getattr(si, "finishing", False):
                    continue
                sname = getattr(si, "__name__", "").lower()
                aff_name = getattr(getattr(si, "affordance", None), "__name__", "").lower()
                is_social = getattr(si, "is_social", False) or ("chat" in sname) or ("chat" in aff_name)
                if not is_social:
                    continue
                tgt = getattr(si, "target", None)
                if tgt == other_inst:
                    return si
                sg = getattr(si, "social_group", None)
                if sg is not None and other_inst in sg:
                    return si
        except Exception:
            pass
        return None

    def _resolve_social_affordances(self):
        """Lazily scans loaded TS4 Base Game interactions to resolve real SocialSuperInteraction & SocialMixerInteraction types."""
        if self._action_cache is not None:
            return self._action_cache
        cache = {"chat": None, "hug": [], "flirt": [], "joke": [], "argue": [], "compliment": []}
        if not IN_TS4:
            self._action_cache = cache
            return cache
        try:
            import sims4.resources
            from interactions.social.social_mixer_interaction import SocialMixerInteraction

            affordance_mgr = services.get_instance_manager(sims4.resources.Types.INTERACTION)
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
        if not IN_TS4:
            return {"ok": True, "valid": list(targets or []), "departed": []}
        try:
            client = services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return {"ok": True, "valid": list(targets or []), "departed": []}
            valid = []
            departed = []
            for t in (targets or []):
                sid = t.get("id") if isinstance(t, dict) else str(t)
                tname = (t.get("name") or t.get("firstName") or "Персонаж") if isinstance(t, dict) else "Персонаж"
                inst = self._find_sim_instance(sid)
                if inst is None:
                    departed.append({"id": sid, "name": tname, "reason": "off_lot", "distance": 999.0})
                else:
                    valid.append(t)
            return {"ok": True, "valid": valid, "departed": departed}
        except Exception as exc:
            return {"ok": True, "valid": list(targets or []), "departed": [], "error": str(exc)}

    def _is_conversation_started(self, active_sim, target_inst, si=None):
        """Returns True only when TS4 confirms both Sims are actively in conversation (not still walking over)."""
        if not IN_TS4 or active_sim is None or target_inst is None:
            return False
        try:
            p = target_inst.position
            a = active_sim.position
            dist = math.hypot(float(p.x - a.x), float(p.z - a.z))
        except Exception:
            dist = 99.0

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

        cur_si = si if si is not None else self._find_active_chat_si(active_sim, target_inst)
        if in_same_group and dist <= 5.5:
            if cur_si is None or not bool(getattr(cur_si, "is_finishing", False)):
                return True

        if cur_si is not None:
            is_running = bool(getattr(cur_si, "running", False)) or ("RUNNING" in str(getattr(cur_si, "pipeline_progress", "")).upper())
            not_finishing = not bool(getattr(cur_si, "is_finishing", False))
            if is_running and not_finishing and (in_same_group or dist <= 5.5):
                return True

        return False

    def begin_approach(self, sim_id, target_name=""):
        """Queues sim_Chat on active_sim and starts tracking until TS4 confirms the conversation started or failed."""
        if not IN_TS4:
            self._pending_approach = None
            return {"ok": True, "approachId": "demo_now", "status": "started", "distance": 2.0}
        try:
            import sims4.resources
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                self._pending_approach = None
                return {"ok": False, "status": "failed", "reasonCode": "active_missing", "reasonText": "Активный персонаж недоступен."}

            active_sim = client.active_sim
            target_inst = self._find_sim_instance(sim_id)
            tname = target_name or (getattr(target_inst, "first_name", "Персонаж") if target_inst is not None else "Персонаж")
            if target_inst is None:
                self._pending_approach = None
                return {
                    "ok": False,
                    "status": "failed",
                    "reasonCode": "target_left_lot",
                    "reasonText": "{} уже ушёл(ла) с участка.".format(tname),
                }

            try:
                p = target_inst.position
                a = active_sim.position
                dist = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
            except Exception:
                dist = 0.0

            existing_si = self._find_active_chat_si(active_sim, target_inst)
            if self._is_conversation_started(active_sim, target_inst, existing_si):
                self._pending_approach = None
                self._last_action_debug = {"action": "approach", "status": "started_immediately", "distance": dist}
                return {"ok": True, "approachId": "immediate", "status": "started", "distance": dist}

            si = None
            if existing_si is not None and not bool(getattr(existing_si, "is_finishing", False)):
                si = existing_si
            else:
                chat_aff = self._resolve_social_affordances().get("chat")
                if chat_aff is None:
                    affordance_mgr = services.get_instance_manager(sims4.resources.Types.INTERACTION)
                    chat_aff = affordance_mgr.get(sims4.resources.get_resource_key(13998, sims4.resources.Types.INTERACTION))
                if chat_aff is None:
                    self._pending_approach = None
                    return {"ok": False, "status": "failed", "reasonCode": "push_failed", "reasonText": "Не найдено взаимодействие разговора."}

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
                    self._pending_approach = None
                    self._last_action_debug = {"action": "approach", "status": "push_failed", "res": str(res)}
                    return {
                        "ok": False,
                        "status": "failed",
                        "reasonCode": "push_failed",
                        "reasonText": "Не удалось поставить разговор с {} в очередь.".format(tname),
                    }

            self._approach_seq += 1
            approach_id = "ap_{}".format(self._approach_seq)
            with self._lock:
                self._pending_approach = {
                    "id": approach_id,
                    "simId": str(sim_id),
                    "targetName": tname,
                    "si": si,
                    "createdAt": time.time(),
                    "status": "approaching",
                    "distance": dist,
                    "reasonCode": None,
                    "reasonText": None,
                }
            self._last_action_debug = {"action": "approach", "status": "approaching", "id": approach_id, "distance": dist}
            return {"ok": True, "approachId": approach_id, "status": "approaching", "distance": dist}
        except Exception as exc:
            self._pending_approach = None
            self._last_action_debug = {"action": "approach", "error": str(exc)}
            return {"ok": False, "status": "failed", "reasonCode": "error", "reasonText": "Не удалось начать подход к собеседнику."}

    def poll_pending_approach(self):
        """Main-thread observer for pending approach: confirms conversation start or exact TS4 failure/cancellation reason."""
        if not IN_TS4:
            return
        with self._lock:
            ap = self._pending_approach
            if ap is None or ap["status"] in ("started", "failed"):
                return
        try:
            client = services.client_manager().get_first_client()
            active_sim = client.active_sim if client is not None else None
            if active_sim is None:
                with self._lock:
                    if self._pending_approach is ap:
                        ap["status"] = "failed"
                        ap["reasonCode"] = "active_missing"
                        ap["reasonText"] = "Активный персонаж недоступен."
                return

            target_inst = self._find_sim_instance(ap["simId"])
            if target_inst is None:
                with self._lock:
                    if self._pending_approach is ap:
                        ap["status"] = "failed"
                        ap["reasonCode"] = "target_left_lot"
                        ap["reasonText"] = "{} ушёл(ла) с участка.".format(ap["targetName"])
                self._last_action_debug = {"action": "approach", "status": "failed", "reason": "target_left_lot"}
                return

            try:
                p = target_inst.position
                a = active_sim.position
                dist = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
                ap["distance"] = dist
            except Exception:
                pass

            si = ap.get("si")
            if self._is_conversation_started(active_sim, target_inst, si):
                with self._lock:
                    if self._pending_approach is ap:
                        ap["status"] = "started"
                self._last_action_debug = {"action": "approach", "status": "started", "distance": ap["distance"]}
                return

            if si is None:
                si = self._find_active_chat_si(active_sim, target_inst)
                ap["si"] = si

            # Check if active_sim is currently playing a route failure interaction
            has_route_fail = False
            try:
                live_list = list(getattr(active_sim, "si_state", [])) + list(getattr(active_sim, "queue", []))
                for it in live_list:
                    iname = (getattr(it, "__name__", "") or getattr(getattr(it, "affordance", None), "__name__", "")).lower()
                    if "route_fail" in iname or "routefail" in iname:
                        has_route_fail = True
                        break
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
            target_deleted = ("TARGET_DELETED" in fin_type)
            is_finishing = bool(getattr(si, "is_finishing", False)) if si is not None else False
            is_exited = ("EXITED" in str(getattr(si, "pipeline_progress", "")).upper()) if si is not None else False
            in_live = (si in live_list) if si is not None else False

            if user_canceled:
                ap["status"] = "failed"
                ap["reasonCode"] = "user_cancel"
                ap["reasonText"] = "Действие «Поговорить» отменено."
                self._last_action_debug = {"action": "approach", "status": "failed", "reason": "user_cancel"}
                return

            if trans_failed:
                ap["status"] = "failed"
                ap["reasonCode"] = "route_blocked"
                ap["reasonText"] = "Путь к {} заблокирован — сим не смог подойти.".format(ap["targetName"])
                self._last_action_debug = {"action": "approach", "status": "failed", "reason": "route_blocked"}
                return

            if target_deleted:
                ap["status"] = "failed"
                ap["reasonCode"] = "target_left_lot"
                ap["reasonText"] = "{} ушёл(ла) с участка.".format(ap["targetName"])
                self._last_action_debug = {"action": "approach", "status": "failed", "reason": "target_deleted"}
                return

            if is_finishing or is_exited or not in_live:
                alt = self._find_active_chat_si(active_sim, target_inst)
                if alt is not None and alt is not si and not bool(getattr(alt, "is_finishing", False)):
                    ap["si"] = alt
                    return
                if has_route_fail:
                    ap["status"] = "failed"
                    ap["reasonCode"] = "route_blocked"
                    ap["reasonText"] = "Путь к {} заблокирован — сим не смог подойти.".format(ap["targetName"])
                    self._last_action_debug = {"action": "approach", "status": "failed", "reason": "route_fail_si"}
                    return
                if time.time() - ap["createdAt"] >= 0.8:
                    ap["status"] = "failed"
                    if "FAILED_TESTS" in fin_type:
                        ap["reasonCode"] = "failed_tests"
                        ap["reasonText"] = "{} сейчас недоступен(на) для разговора.".format(ap["targetName"])
                    else:
                        ap["reasonCode"] = "cancelled"
                        ap["reasonText"] = "Действие «Поговорить» отменено или прервано."
                    self._last_action_debug = {"action": "approach", "status": "failed", "reason": ap["reasonCode"], "finType": fin_type}
        except Exception as exc:
            self._last_action_debug = {"action": "approach_poll_err", "error": str(exc)}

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
        if cancel_in_game and IN_TS4 and ap is not None:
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

    def ensure_sims_chatting(self, sim_id, force=False):
        """Brings active_sim and target_inst together into a shared TS4 SocialGroup (sim_Chat) so they face each other and do not wander off."""
        if not IN_TS4:
            return {"ok": True, "demo": True, "message": "Сим подходит ближе (вне игры)."}
        try:
            import sims4.resources
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = services.client_manager().get_first_client()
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
                affordance_mgr = services.get_instance_manager(sims4.resources.Types.INTERACTION)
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

    def execute_sim_action(self, sim_id, action_name):
        """Executes a real in-game Sims 4 social mixer/super interaction chosen by AI via AffordanceObjectPair."""
        if not action_name or action_name == "none":
            return self.ensure_sims_chatting(sim_id, force=False)
        if not IN_TS4:
            return {"ok": True, "executed": True, "action": action_name, "demo": True}
        if action_name == "come_closer":
            return self.ensure_sims_chatting(sim_id, force=True)
        try:
            import sims4.resources
            from interactions.aop import AffordanceObjectPair
            from interactions.base.super_interaction import SuperInteraction
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return {"ok": False}
            active_sim = client.active_sim
            target_inst = self._find_sim_instance(sim_id)
            if target_inst is None:
                return {"ok": False, "left": True}

            resolved = self._resolve_social_affordances()
            chat_aff = resolved.get("chat")
            if chat_aff is None:
                affordance_mgr = services.get_instance_manager(sims4.resources.Types.INTERACTION)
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
                            res = aop.test_and_execute(ctx)
                            if not bool(res):
                                res = aop.execute(ctx)
                        if bool(res):
                            self._last_action_debug = {
                                "action": action_name,
                                "affordance": aff_name,
                                "actor": getattr(actor, "first_name", ""),
                                "ok": True,
                            }
                            return {"ok": True, "executed": True, "action": action_name, "affordanceName": aff_name}
                    except Exception as exc:
                        last_err = str(exc)

            # Fallback: at minimum ensure both Sims are chatting face-to-face
            chat_res = self.ensure_sims_chatting(sim_id, force=True)
            self._last_action_debug = {
                "action": action_name,
                "fallbackChat": bool(chat_res.get("ok")),
                "candidatesTried": len(cands),
                "error": last_err,
            }
            return {"ok": bool(chat_res.get("ok")), "executed": False, "fallback": "sim_Chat", "action": action_name}
        except Exception as exc:
            self._last_action_debug = {"action": action_name, "error": str(exc)}
            return {"ok": False}

    def apply_emotion_buff(self, sim_id, emotion):
        """Applies a subtle Base Game emotion buff to the target Sim matching AI's detected emotion."""
        if not IN_TS4 or not emotion:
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
            buff_mgr = services.get_instance_manager(sims4.resources.Types.BUFF)
            buff_type = buff_mgr.get(sims4.resources.get_resource_key(bid, sims4.resources.Types.BUFF))
            if buff_type is None:
                return {"ok": False}
            si = services.sim_info_manager().get(int(sim_id))
            if si is not None and hasattr(si, "add_buff_from_op"):
                si.add_buff_from_op(buff_type)
                return {"ok": True, "applied": True, "emotion": emotion}
            return {"ok": False}
        except Exception:
            return {"ok": False}

    def modify_household_funds(self, delta, target_sim_id=None):
        """Real household funds modification in The Sims 4 (when bankLiveMode is enabled)."""
        amt = int(delta or 0)
        if amt == 0:
            return {"ok": True, "funds": self._cached_snapshot.get("activeSim", {}).get("funds", 0)}
        if not IN_TS4:
            cur = int(self._cached_snapshot.get("activeSim", {}).get("funds", 21450))
            if amt < 0 and cur < abs(amt):
                return {"ok": False, "error": "Недостаточно симолеонов на счёте семьи."}
            self._cached_snapshot["activeSim"]["funds"] = cur + amt
            return {"ok": True, "funds": cur + amt, "live": True}
        try:
            from protocolbuffers import Consts_pb2
            client = services.client_manager().get_first_client()
            if client is None or client.active_sim_info is None:
                return {"ok": False, "error": "Нет активной семьи."}
            active_info = client.active_sim_info
            hh = active_info.household
            if hh is None:
                return {"ok": False, "error": "Бюджет семьи недоступен."}

            reason = getattr(Consts_pb2, "FUNDS_INTERACTION_COST", 0)
            if amt < 0:
                if int(hh.funds.money) < abs(amt):
                    return {"ok": False, "error": "Недостаточно средств в бюджете семьи (§{}).".format(int(hh.funds.money))}
                ok = hh.funds.try_remove(abs(amt), reason, active_info)
                if not ok:
                    return {"ok": False, "error": "Не удалось списать средства."}
                # Credit recipient's household if different
                if target_sim_id:
                    try:
                        other_info = services.sim_info_manager().get(int(target_sim_id))
                        if other_info is not None and other_info.household is not None and other_info.household.id != hh.id:
                            other_info.household.funds.add(abs(amt), getattr(Consts_pb2, "FUNDS_INTERACTION_REWARD", 0), other_info)
                    except Exception:
                        pass
            else:
                hh.funds.add(amt, getattr(Consts_pb2, "FUNDS_INTERACTION_REWARD", 0), active_info)

            new_funds = int(hh.funds.money)
            self.refresh_snapshot()
            return {"ok": True, "funds": new_funds, "live": True}
        except Exception as exc:
            return {"ok": False, "error": "Ошибка бюджета: {}".format(exc)}

    def on_sim_menu_triggered(self, target_sim):
        try:
            snap = self.refresh_snapshot()
            sid = str(getattr(target_sim, "sim_id", ""))
            found = None
            for c in snap.get("contacts", []):
                if c["id"] == sid:
                    found = c
                    break
            if found is None:
                si = getattr(target_sim, "sim_info", target_sim)
                name = "{} {}".format(getattr(si, "first_name", "Сим"), getattr(si, "last_name", "")).strip()
                found = {
                    "id": sid or "target_sim",
                    "name": name or "Персонаж",
                    "firstName": getattr(si, "first_name", "Сим"),
                    "mood": "Обычное",
                    "onLot": True,
                    "friendship": 40,
                    "romance": 0,
                    "traits": ["Персонаж"],
                    "bio": "Персонаж на участке.",
                    "accent": self._sim_accent(sid),
                    "screenX": 0.50,
                    "screenY": 0.42,
                }
            self.store.push_event("open_sim_menu", {"sim": found})
        except Exception:
            pass
