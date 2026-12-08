# -*- coding: utf-8 -*-
import json
import math
import os
import re
import threading
import time

from simpulse import ru_grammar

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
        self._phone_call_affordances = None
        self._last_action_debug = {}
        self._pending_approach = None
        self._approach_seq = 0
        self._active_phone_call = None
        self._call_seq = 0
        self._camera_pos = None
        self._camera_target = None
        self._viewport_aspect = 16.0 / 9.0
        self._anchors_cache = None
        self._notified_events = {}
        self._notification_log = []
        self._diag_log = []
        self._bank_lock = threading.RLock()
        self._processed_transfer_keys = set()
        self._last_visit_poll = 0.0
        self._visit_test_summon_hook = None
        self._visit_observers = {}
        self._visit_status_callback = None
        self._last_action_outcomes = {}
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

    def set_viewport(self, width, height):
        try:
            w = float(width or 0)
            h = float(height or 0)
            if w > 100.0 and h > 100.0:
                aspect = max(0.8, min(3.5, w / h))
                with self._lock:
                    self._viewport_aspect = aspect
                return {"ok": True, "aspect": round(aspect, 4)}
        except Exception:
            pass
        return {"ok": False}

    def on_camera_updated(self, camera_pos, target_pos):
        try:
            c = None
            t = None
            if camera_pos is not None:
                c = (float(camera_pos.x), float(camera_pos.y), float(camera_pos.z))
            if target_pos is not None:
                t = (float(target_pos.x), float(target_pos.y), float(target_pos.z))
            if c is not None and t is not None:
                with self._lock:
                    self._camera_pos = c
                    self._camera_target = t
        except Exception:
            pass

    def _read_camera_vectors(self):
        with self._lock:
            c = self._camera_pos
            t = self._camera_target
        if IN_TS4:
            try:
                import camera as ts4_camera
                cp = getattr(ts4_camera, "_camera_position", None)
                tp = getattr(ts4_camera, "_target_position", None)
                if cp is not None and tp is not None:
                    c = (float(cp.x), float(cp.y), float(cp.z))
                    t = (float(tp.x), float(tp.y), float(tp.z))
                    with self._lock:
                        self._camera_pos = c
                        self._camera_target = t
            except Exception:
                pass
        return c, t

    def _sim_head_height(self, sim_info):
        try:
            age = str(getattr(sim_info, "age", "")).upper()
            if "TODDLER" in age or "INFANT" in age:
                return 1.15
            if "CHILD" in age:
                return 1.45
        except Exception:
            pass
        return 2.05

    def _project_world_to_screen(self, sim_inst, sim_info=None, active_inst=None, index=0, is_active=False):
        """Projects a Sim's 3D head position into normalized viewport coords (0..1, 0..1) using TS4 Right-Handed Y-Up camera."""
        if sim_inst is not None:
            try:
                p = sim_inst.position
                head_h = self._sim_head_height(sim_info or getattr(sim_inst, "sim_info", None))
                px, py, pz = float(p.x), float(p.y) + head_h, float(p.z)
                cam_pos, cam_tgt = self._read_camera_vectors()
                if cam_pos is not None and cam_tgt is not None:
                    fx = cam_tgt[0] - cam_pos[0]
                    fy = cam_tgt[1] - cam_pos[1]
                    fz = cam_tgt[2] - cam_pos[2]
                    flen = math.sqrt(fx * fx + fy * fy + fz * fz)
                    if flen > 1e-4:
                        fx /= flen
                        fy /= flen
                        fz /= flen
                        # Right-handed Y-up: R = normalize(F x (0, 1, 0)) = (-fz, 0, fx)
                        rx = -fz
                        ry = 0.0
                        rz = fx
                        rlen = math.sqrt(rx * rx + rz * rz)
                        if rlen > 1e-4:
                            rx /= rlen
                            rz /= rlen
                        else:
                            rx, ry, rz = 1.0, 0.0, 0.0
                        # True camera up: U = R x F
                        ux = ry * fz - rz * fy
                        uy = rz * fx - rx * fz
                        uz = rx * fy - ry * fx

                        dx = px - cam_pos[0]
                        dy = py - cam_pos[1]
                        dz = pz - cam_pos[2]

                        z_cam = dx * fx + dy * fy + dz * fz
                        x_cam = dx * rx + dy * ry + dz * rz
                        y_cam = dx * ux + dy * uy + dz * uz

                        if z_cam <= 0.15:
                            return (0.36 if is_active else 0.62), (0.42 if is_active else 0.38), False

                        with self._lock:
                            aspect = self._viewport_aspect
                        tan_half_y = math.tan(math.radians(22.5))
                        tan_half_x = tan_half_y * aspect
                        ndc_x = x_cam / (z_cam * tan_half_x)
                        ndc_y = y_cam / (z_cam * tan_half_y)
                        sx = 0.5 + 0.5 * ndc_x
                        sy = 0.5 - 0.5 * ndc_y
                        on_screen = (-0.15 <= sx <= 1.15 and -0.15 <= sy <= 1.15)
                        return round(sx, 4), round(sy, 4), on_screen
            except Exception:
                pass

        # Fallback when camera vectors are not yet available
        if is_active:
            return 0.38, 0.44, True
        try:
            if sim_inst is not None and active_inst is not None:
                p = sim_inst.position
                a = active_inst.position
                dx = float(p.x - a.x)
                dz = float(p.z - a.z)
                sx = 0.58 + max(-0.24, min(0.24, dx * 0.045))
                sy = 0.38 + max(-0.12, min(0.14, dz * 0.02))
                return round(sx, 4), round(sy, 4), True
        except Exception:
            pass
        offsets = [(0.60, 0.39), (0.70, 0.41), (0.32, 0.39), (0.54, 0.34)]
        ox, oy = offsets[index % len(offsets)]
        return ox, oy, True

    def _speed_to_int(self, speed_mode):
        if not IN_TS4 or ClockSpeedMode is None:
            try:
                return int(speed_mode)
            except Exception:
                return 1
        try:
            if speed_mode == ClockSpeedMode.PAUSED:
                return 0
            if speed_mode == ClockSpeedMode.NORMAL:
                return 1
            if speed_mode == ClockSpeedMode.SPEED2:
                return 2
            if speed_mode == ClockSpeedMode.SPEED3:
                return 3
            if hasattr(ClockSpeedMode, "SUPER_SPEED3") and speed_mode == ClockSpeedMode.SUPER_SPEED3:
                return 3
        except Exception:
            pass
        return 1

    def _set_ts4_clock_speed(self, clock_svc, speed_mode, reason="SimPulse"):
        try:
            src = getattr(clock, "GameSpeedChangeSource", None)
            if src is not None and hasattr(src, "USER"):
                clock_svc.set_clock_speed(speed_mode, change_source=src.USER, reason=reason)
                return True
        except Exception:
            pass
        try:
            clock_svc.set_clock_speed(speed_mode)
            return True
        except Exception:
            return False

    def refresh_anchors(self):
        """Lightweight high-frequency anchor refresh (called ~8 Hz on TS4 main thread) for smooth bubble tracking."""
        if not IN_TS4:
            return self.get_anchors()
        try:
            client = services.client_manager().get_first_client()
            zone = services.current_zone()
            if client is None or zone is None or not getattr(zone, "is_zone_running", False):
                return self.get_anchors()
            active_sim = client.active_sim
            active_info = client.active_sim_info
            if active_info is None:
                return self.get_anchors()

            a_id = str(active_info.sim_id)
            ax, ay, a_on = self._project_world_to_screen(active_sim, active_info, active_sim, 0, is_active=True)
            contacts_map = {}
            idx = 0
            for sim_inst in services.sim_info_manager().instanced_sims_gen():
                sid = str(sim_inst.sim_id)
                if sid == a_id:
                    continue
                sx, sy, on_scr = self._project_world_to_screen(sim_inst, getattr(sim_inst, "sim_info", None), active_sim, idx, is_active=False)
                dist = None
                in_grp = False
                if active_sim is not None:
                    try:
                        p = sim_inst.position
                        a = active_sim.position
                        dist = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
                    except Exception:
                        dist = None
                    try:
                        if hasattr(active_sim, "is_in_group_with"):
                            in_grp = bool(active_sim.is_in_group_with(sim_inst))
                    except Exception:
                        in_grp = False
                contacts_map[sid] = {
                    "screenX": sx,
                    "screenY": sy,
                    "onScreen": bool(on_scr),
                    "onLot": True,
                    "distance": dist,
                    "inChatGroup": bool(in_grp),
                }
                idx += 1

            cam_pos, cam_tgt = self._read_camera_vectors()
            anchors = {
                "activeSim": {
                    "id": a_id,
                    "screenX": ax,
                    "screenY": ay,
                    "onScreen": bool(a_on),
                },
                "contacts": contacts_map,
                "cameraReady": bool(cam_pos is not None and cam_tgt is not None),
                "ts": time.time(),
            }
            with self._lock:
                self._anchors_cache = anchors
            return anchors
        except Exception:
            return self.get_anchors()

    def get_anchors(self):
        with self._lock:
            if self._anchors_cache is not None:
                return dict(self._anchors_cache)
            snap = self._cached_snapshot
            active = snap.get("activeSim") or {}
            contacts_map = {}
            for c in (snap.get("contacts") or []):
                contacts_map[str(c.get("id", ""))] = {
                    "screenX": c.get("screenX", 0.58),
                    "screenY": c.get("screenY", 0.38),
                    "onScreen": bool(c.get("onScreen", c.get("onLot", True))),
                    "onLot": bool(c.get("onLot", False)),
                    "distance": c.get("distance"),
                    "inChatGroup": bool(c.get("inChatGroup", False)),
                }
            return {
                "activeSim": {
                    "id": str(active.get("id", "demo_active")),
                    "screenX": active.get("screenX", 0.36),
                    "screenY": active.get("screenY", 0.44),
                    "onScreen": bool(active.get("onScreen", True)),
                },
                "contacts": contacts_map,
                "cameraReady": bool(self._camera_pos is not None and self._camera_target is not None),
                "ts": time.time(),
            }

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
                sim_info_mgr = services.sim_info_manager()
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
                    elif hasattr(services, "owning_household_id_of_active_lot"):
                        if services.owning_household_id_of_active_lot() == hh.id:
                            is_home_lot = True
                    elif not home_zone_id:
                        is_home_lot = True
            except Exception:
                home_zone_id = ""
                is_home_lot = True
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

    def pause_for_input(self):
        with self._lock:
            if not IN_TS4:
                clk = self._cached_snapshot.setdefault("clock", {"isPaused": False, "speed": 1})
                if self._saved_speed is None:
                    cur = 0 if clk.get("isPaused") else int(clk.get("speed", 1) or 1)
                    self._saved_speed = cur
                was_paused = (self._saved_speed == 0)
                if not was_paused:
                    clk["isPaused"] = True
                    clk["speed"] = 0
                return {"ok": True, "wasPaused": was_paused, "savedSpeed": int(self._saved_speed)}
        try:
            clock_svc = services.game_clock_service()
            with self._lock:
                if self._saved_speed is None:
                    self._saved_speed = clock_svc.clock_speed
                saved = self._saved_speed
            was_paused = (saved == ClockSpeedMode.PAUSED)
            if not was_paused:
                self._set_ts4_clock_speed(clock_svc, ClockSpeedMode.PAUSED, reason="SimPulse input pause")
            return {"ok": True, "wasPaused": was_paused, "savedSpeed": self._speed_to_int(saved)}
        except Exception:
            return {"ok": False}

    def restore_speed_after_input(self):
        with self._lock:
            if self._saved_speed is None:
                return {"ok": True, "restored": False}
            saved = self._saved_speed
            self._saved_speed = None
            if not IN_TS4:
                clk = self._cached_snapshot.setdefault("clock", {"isPaused": False, "speed": 1})
                if saved != 0:
                    clk["speed"] = int(saved)
                    clk["isPaused"] = False
                else:
                    clk["speed"] = 0
                    clk["isPaused"] = True
                return {"ok": True, "restored": True, "speed": int(saved)}
        try:
            clock_svc = services.game_clock_service()
            if saved != ClockSpeedMode.PAUSED:
                self._set_ts4_clock_speed(clock_svc, saved, reason="SimPulse restore speed")
            return {"ok": True, "restored": True, "speed": self._speed_to_int(saved)}
        except Exception:
            return {"ok": False}

    def set_visit_status_callback(self, cb):
        self._visit_status_callback = cb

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
        if not IN_TS4:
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
            client = services.client_manager().get_first_client()
            if client is None or client.active_sim_info is None:
                return {"ok": False, "applied": False, "appliedFriendshipDelta": 0, "appliedRomanceDelta": 0}
            active_info = client.active_sim_info
            target_id = int(sim_id)
            rt = active_info.relationship_tracker
            rel = rt.get_relationship(target_id) if hasattr(rt, "get_relationship") else None
            if rel is None and hasattr(services, "relationship_service"):
                try:
                    rel = services.relationship_service().find_relationship(active_info.sim_id, target_id)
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
        if IN_TS4 and active_sim is not None:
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
        if not IN_TS4 or sim_inst is None:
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
        if not IN_TS4:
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
            zone = services.current_zone()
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
            zone = services.current_zone()
            obj_mgr = services.object_manager() if hasattr(services, "object_manager") else None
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
        if not low:
            return None
        if re.search(r"обним\w*|обнят\w*|объяти\w*|давай\s+обним|можно\s+тебя\s+обня", low):
            return "hug"
        if re.search(r"поцелу\w*|флирту\w*|давай\s+поцел", low):
            return "flirt"
        if re.search(r"расскажи\s+анекдот|пошути\b", low):
            return "joke"
        return None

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

        if a_key == "UNKNOWN" or t_key == "UNKNOWN":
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

    def record_action_outcome(self, active_id, target_id, outcome):
        if not active_id or not target_id or not isinstance(outcome, dict):
            return
        with self._lock:
            self._last_action_outcomes[(str(active_id), str(target_id))] = {
                "action": outcome.get("action") or "",
                "confirmed": bool(outcome.get("confirmed")),
                "refused": bool(outcome.get("refused")),
                "cancelled": bool(outcome.get("cancelled")),
                "unavailable": bool(not outcome.get("confirmed") and not outcome.get("refused")),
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
        if not IN_TS4:
            snap = self.get_snapshot()
            active = snap.get("activeSim") or {}
            if not sid or sid == str(active.get("id", "")):
                return {"ok": True, "profile": dict(active)}
            c = self._find_contact_dict(sid)
            if c:
                return {"ok": True, "profile": dict(c)}
            return {"ok": False, "profile": None}
        try:
            sim_mgr = services.sim_info_manager()
            client = services.client_manager().get_first_client()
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
        if not IN_TS4:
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
            client = services.client_manager().get_first_client()
            if client is None or client.active_sim_info is None:
                return {}
            active_sim = client.active_sim
            active_info = client.active_sim_info
            target_info = services.sim_info_manager().get(int(sid)) if sid.isdigit() else None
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

    def get_sim_relationships(self, sim_id):
        """Reads REAL TS4 relationships specifically for the opened profile's sim_id (spouses, family, romance, acquaintances)."""
        sid = str(sim_id or "").strip()
        if not IN_TS4:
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
            sim_mgr = services.sim_info_manager()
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

    def check_auto_activity_promises(self, pending_promises):
        """Checks pending auto-verifiable activity promises (e.g. cooking/baking together) against live TS4 state."""
        confirmed_ids = []
        if not IN_TS4 or not pending_promises:
            return confirmed_ids
        try:
            client = services.client_manager().get_first_client()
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
                target_info = services.sim_info_manager().get(int(sid))
                if target_info is None or not self._is_sim_on_active_lot(target_info):
                    continue
                target_inst = target_info.get_sim_instance() if hasattr(target_info, "get_sim_instance") else None
                if active_cooking or self._is_sim_cooking(target_inst):
                    confirmed_ids.append(pr["id"])
        except Exception:
            pass
        return confirmed_ids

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

        result["relationVerified"] = True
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
            if IN_TS4 and hasattr(services, "relationship_service"):
                rsvc = services.relationship_service()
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
        if not IN_TS4 or sim_inst is None or other_inst is None:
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
        """Returns True when TS4 confirms both Sims are actively in conversation (not still walking over)."""
        if not IN_TS4 or active_sim is None or target_inst is None:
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

    def log_diagnostic(self, stage, action_type, reason_code="", game_reason="unknown", user_message="", extra=None):
        """Appends a structured diagnostic record to memory and SimPulseData/diagnostics.log."""
        entry = {
            "ts": round(time.time(), 3),
            "timeStr": time.strftime("%Y-%m-%d %H:%M:%S"),
            "stage": str(stage or "unknown"),
            "actionType": str(action_type or "unknown"),
            "reasonCode": str(reason_code or ""),
            "gameReason": str(game_reason) if game_reason else "unknown",
            "userMessage": str(user_message or ""),
        }
        if isinstance(extra, dict) and extra:
            entry["extra"] = extra
        with self._lock:
            self._diag_log.append(entry)
            if len(self._diag_log) > 60:
                self._diag_log = self._diag_log[-60:]
            try:
                log_path = os.path.join(self.store.data_dir, "diagnostics.log")
                if os.path.isfile(log_path) and os.path.getsize(log_path) > 512 * 1024:
                    with open(log_path, "rb") as rf:
                        tail = rf.read()[-200 * 1024:]
                    with open(log_path, "wb") as wf:
                        wf.write(tail)
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except Exception:
                pass
        return entry

    def get_diagnostics(self):
        with self._lock:
            return {
                "diagnostics": list(self._diag_log),
                "notifications": list(self._notification_log),
            }

    def show_native_notification(self, event_id, title, body, sim_id=None, urgency="default"):
        """Shows a passive top-right notification in the native TS4 Notification Wall with strict event deduplication."""
        eid = str(event_id or "").strip()
        now = time.time()
        with self._lock:
            # Prune expired dedup keys (> 180s)
            if len(self._notified_events) > 250:
                cutoff = now - 180.0
                self._notified_events = {k: v for k, v in self._notified_events.items() if v >= cutoff}
            if eid and eid in self._notified_events:
                return {"ok": True, "deduped": True, "eventId": eid}
            if eid:
                self._notified_events[eid] = now
            rec = {
                "eventId": eid,
                "title": str(title or "SimPulse"),
                "body": str(body or ""),
                "simId": str(sim_id) if sim_id is not None else None,
                "ts": round(now, 3),
                "inGame": bool(IN_TS4),
            }
            self._notification_log.append(rec)
            if len(self._notification_log) > 50:
                self._notification_log = self._notification_log[-50:]

        if not IN_TS4:
            return {"ok": True, "deduped": False, "shown": True, "demo": True}
        try:
            from sims4.localization import LocalizationHelperTuning
            from ui.ui_dialog_notification import UiDialogNotification
            from distributor.shared_messages import IconInfoData

            client = services.client_manager().get_first_client()
            if client is None or client.active_sim_info is None:
                return {"ok": False, "deduped": False}
            active_info = client.active_sim_info
            icon_sim = active_info
            if sim_id is not None and str(sim_id).isdigit():
                try:
                    other_info = services.sim_info_manager().get(int(sim_id))
                    if other_info is not None:
                        icon_sim = other_info
                except Exception:
                    pass

            urg = UiDialogNotification.UiDialogNotificationUrgency.DEFAULT
            if str(urgency).lower() == "urgent":
                urg = getattr(UiDialogNotification.UiDialogNotificationUrgency, "URGENT", urg)

            title_str = str(title or "SimPulse")
            body_str = str(body or "")
            notif = UiDialogNotification.TunableFactory().default(
                active_info,
                title=lambda *_, **__: LocalizationHelperTuning.get_raw_text(title_str),
                text=lambda *_, **__: LocalizationHelperTuning.get_raw_text(body_str),
                urgency=urg,
                information_level=UiDialogNotification.UiDialogNotificationLevel.SIM,
                visual_type=UiDialogNotification.UiDialogNotificationVisualType.INFORMATION,
            )
            notif.show_dialog(icon_override=IconInfoData(obj_instance=icon_sim))
            return {"ok": True, "deduped": False, "shown": True}
        except Exception as exc:
            self.log_diagnostic("notification", "UiDialogNotification", "show_error", str(exc), str(title or ""))
            return {"ok": False, "deduped": False, "error": str(exc)}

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

        if not IN_TS4:
            aid = _finish_reserved("started", distance=2.0)
            return {"ok": True, "approachId": aid, "status": "started", "distance": 2.0}
        try:
            import sims4.resources
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = services.client_manager().get_first_client()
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
                    affordance_mgr = services.get_instance_manager(sims4.resources.Types.INTERACTION)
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
        if not IN_TS4:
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
            client = services.client_manager().get_first_client()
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

    def _resolve_phone_call_affordances(self):
        """Resolves real non-picker Base Game TS4 phone call SuperInteractions (putting a real phone action in the Sim's queue)."""
        if self._phone_call_affordances is not None:
            return self._phone_call_affordances
        out = []
        if not IN_TS4:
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

            affordance_mgr = services.get_instance_manager(sims4.resources.Types.INTERACTION)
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
        if not IN_TS4 or active_sim is None:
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
        if not IN_TS4 or active_sim is None:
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

        if not IN_TS4:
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

            client = services.client_manager().get_first_client()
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
        if not IN_TS4:
            if pc["status"] == "starting" and (time.time() - pc["createdAt"]) >= pc.get("demoDelay", 0.45):
                with self._lock:
                    if self._active_phone_call is pc and pc["status"] == "starting":
                        pc["status"] = "active"
                        pc["startedAt"] = time.time()
            return
        try:
            client = services.client_manager().get_first_client()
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
        if cancel_in_game and IN_TS4:
            try:
                from interactions.interaction_finisher import FinishingType
                si = pc.get("si") if pc is not None else None
                if si is not None and hasattr(si, "cancel"):
                    si.cancel(FinishingType.USER_CANCEL, cancel_reason_msg="SimPulse hangup")
                client = services.client_manager().get_first_client()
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

    def execute_sim_action(self, sim_id, action_name, conversation_state=None, target_rel=None):
        """Attempts a real TS4 social interaction via test_and_execute and returns whether the game truly confirmed it."""
        if not action_name or action_name == "none":
            return {"ok": True, "executed": False, "confirmed": False, "action": "none"}
        if action_name == "come_closer":
            r = self.ensure_sims_chatting(sim_id, force=True)
            return {**(r or {}), "confirmed": bool(r and r.get("ok")), "action": "come_closer"}

        # Strict age / kinship / relation safety gate for romantic & intimate actions!
        active_id_str = ""
        if IN_TS4:
            try:
                cl = services.client_manager().get_first_client()
                if cl is not None and cl.active_sim_info is not None:
                    active_id_str = str(cl.active_sim_info.sim_id)
            except Exception:
                pass
        else:
            active_id_str = str((self.get_snapshot().get("activeSim") or {}).get("id", ""))

        if action_name in ("flirt", "kiss", "romantic", "intimate", "woohoo"):
            req_adults = action_name in ("intimate", "woohoo")
            if IN_TS4:
                cl = services.client_manager().get_first_client()
                a_info = cl.active_sim_info if cl is not None else None
                t_info = services.sim_info_manager().get(int(sim_id)) if str(sim_id).isdigit() else None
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

        if not IN_TS4:
            out_demo = {"ok": True, "executed": True, "confirmed": True, "refused": False, "action": action_name, "demo": True}
            self.record_action_outcome(active_id_str, sim_id, out_demo)
            return out_demo

        try:
            import sims4.resources
            from interactions.aop import AffordanceObjectPair
            from interactions.base.super_interaction import SuperInteraction
            from interactions.context import InteractionContext, QueueInsertStrategy
            from interactions.priority import Priority

            client = services.client_manager().get_first_client()
            if client is None or client.active_sim is None:
                return {"ok": False, "executed": False, "confirmed": False, "refused": False, "action": action_name, "reasonCode": "no_active_sim", "reasonText": "активный сим недоступен"}
            active_sim = client.active_sim
            target_inst = self._find_sim_instance(sim_id)
            if target_inst is None:
                return {"ok": False, "left": True, "executed": False, "confirmed": False, "refused": False, "action": action_name, "reasonCode": "target_left_lot", "reasonText": "собеседник не на участке"}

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
                            # STRICT: respect TS4's test_and_execute (never bypass failed tests!)
                            res = aop.test_and_execute(ctx)
                        if bool(res):
                            self._last_action_debug = {
                                "action": action_name,
                                "affordance": aff_name,
                                "actor": getattr(actor, "first_name", ""),
                                "ok": True,
                                "confirmed": True,
                            }
                            t_contact = self._find_contact_dict(sim_id) or {
                                "id": str(sim_id),
                                "name": getattr(target_inst, "first_name", "Сим"),
                                "firstName": getattr(target_inst, "first_name", "Сим"),
                                "gender": "female" if getattr(getattr(target_inst, "sim_info", None), "is_female", False) else "male",
                            }
                            act_line = ru_grammar.sim_action_done(t_contact, action_name)
                            if act_line:
                                self.show_native_notification(
                                    "sim_act_{}_{}_{}".format(sim_id, action_name, int(time.time() // 3)),
                                    "SimPulse · Действие",
                                    act_line,
                                    sim_id=sim_id,
                                )
                            out_ok = {"ok": True, "executed": True, "confirmed": True, "refused": False, "action": action_name, "affordanceName": aff_name}
                            self.record_action_outcome(active_id_str, sim_id, out_ok)
                            return out_ok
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

    def transfer_household_funds(self, target_sim_id, amount, transfer_key="", game_time=""):
        """Idempotent, real TS4 household-to-household funds transfer restricted to real acquaintances, with in-game recipient reaction."""
        import uuid
        with self._bank_lock:
            tkey = str(transfer_key or "").strip()
            if tkey and (tkey in self._processed_transfer_keys or self.store.has_processed_transfer(tkey)):
                cur_funds = int(self._cached_snapshot.get("activeSim", {}).get("funds", 0))
                return {"ok": True, "duplicate": True, "funds": cur_funds}

            try:
                amt = int(amount or 0)
            except Exception:
                amt = 0
            if amt < 1:
                return {"ok": False, "error": "Укажите сумму больше §0."}

            sid = str(target_sim_id or "").strip()
            if not sid:
                return {"ok": False, "error": "Выберите знакомого сима для перевода."}

            if not IN_TS4:
                contact = self._find_contact_dict(sid)
                if not contact or not contact.get("isAcquaintance"):
                    return {"ok": False, "error": "Переводы доступны только знакомым симам."}
                cur = int(self._cached_snapshot.get("activeSim", {}).get("funds", 0))
                if cur < amt:
                    return {"ok": False, "error": "Недостаточно средств в бюджете семьи (§{}).".format(cur)}
                new_funds = cur - amt
                self._cached_snapshot["activeSim"]["funds"] = new_funds
                if tkey:
                    self._processed_transfer_keys.add(tkey)
                active_meta = self._cached_snapshot.get("activeSim") or {}
                reaction = ru_grammar.pick(
                    active_meta,
                    "Ого, спасибо огромное за §{}! Очень выручил!".format(amt),
                    "Ого, спасибо огромное за §{}! Очень выручила!".format(amt),
                    "Ого, спасибо огромное за перевод §{}!".format(amt),
                )
                return {
                    "ok": True,
                    "duplicate": False,
                    "funds": new_funds,
                    "recipientId": sid,
                    "recipientName": contact.get("name", "Сим"),
                    "recipientGender": contact.get("gender"),
                    "recipientOnLot": bool(contact.get("onLot")),
                    "reaction": reaction,
                }

            try:
                from protocolbuffers import Consts_pb2
                client = services.client_manager().get_first_client()
                if client is None or client.active_sim_info is None:
                    return {"ok": False, "error": "Нет активной семьи."}
                active_info = client.active_sim_info
                hh = active_info.household
                if hh is None:
                    return {"ok": False, "error": "Бюджет семьи недоступен."}

                if not sid.isdigit():
                    return {"ok": False, "error": "Некорректный получатель перевода."}
                other_info = services.sim_info_manager().get(int(sid))
                if other_info is None:
                    return {"ok": False, "error": "Персонаж не найден в сохранении."}
                if other_info.sim_id == active_info.sim_id:
                    return {"ok": False, "error": "Нельзя перевести деньги самому себе."}
                if other_info.household is not None and other_info.household.id == hh.id:
                    return {"ok": False, "error": "У этого сима общий бюджет с вашей семьёй."}

                rel_data = self._read_sim_relationship(active_info, other_info)
                if not rel_data.get("isAcquaintance"):
                    return {"ok": False, "error": "Переводы доступны только знакомым симам."}

                cur_funds = int(hh.funds.money)
                if cur_funds < amt:
                    return {"ok": False, "error": "Недостаточно средств в бюджете семьи (§{}).".format(cur_funds)}

                reason = getattr(Consts_pb2, "FUNDS_INTERACTION_COST", 0)
                ok = hh.funds.try_remove(amt, reason, active_info)
                if not ok:
                    return {"ok": False, "error": "Игра не позволила списать средства."}

                if tkey:
                    self._processed_transfer_keys.add(tkey)

                if other_info.household is not None:
                    try:
                        reward_reason = getattr(Consts_pb2, "FUNDS_INTERACTION_REWARD", 0)
                        other_info.household.funds.add(amt, reward_reason, other_info)
                    except Exception:
                        pass

                rel_boost = 3 if amt < 500 else (5 if amt < 2000 else 8)
                try:
                    self.apply_relationship_delta(sid, rel_boost, 0)
                    self.apply_emotion_buff(sid, "happy")
                except Exception:
                    pass

                rec_name = "{} {}".format(getattr(other_info, "first_name", ""), getattr(other_info, "last_name", "")).strip() or "Сим"
                rec_gender = "female" if getattr(other_info, "is_female", False) else "male"
                rec_meta = {"id": sid, "name": rec_name, "firstName": getattr(other_info, "first_name", rec_name), "gender": rec_gender}
                active_gender = "female" if getattr(active_info, "is_female", False) else "male"
                reaction = ru_grammar.pick(
                    active_gender,
                    "Ого, спасибо огромное за перевод §{}! Очень выручил!".format(amt),
                    "Ого, спасибо огромное за перевод §{}! Очень выручила!".format(amt),
                    "Ого, спасибо огромное за перевод §{}!".format(amt),
                )

                notif_title = ru_grammar.pick(
                    rec_meta,
                    "{} получил перевод".format(rec_meta["firstName"]),
                    "{} получила перевод".format(rec_meta["firstName"]),
                    "Перевод доставлен · {}".format(rec_meta["firstName"]),
                )
                self.show_native_notification(
                    "bank_tx_" + (tkey or uuid.uuid4().hex[:8]),
                    notif_title,
                    "§{} зачислены. «{}» (+{} дружбы)".format(amt, reaction, rel_boost),
                    sim_id=sid,
                )

                rec_inst = self._find_sim_instance(sid)
                rec_on_lot = rec_inst is not None
                if rec_on_lot:
                    try:
                        self.store.push_event("autonomous_bubble", {
                            "bubble": {
                                "id": "b-bank-" + uuid.uuid4().hex[:6],
                                "simId": sid,
                                "simName": rec_name,
                                "text": reaction,
                                "emotion": "happy",
                                "friendshipDelta": rel_boost,
                                "createdAt": time.time(),
                            }
                        })
                        self.execute_sim_action(sid, "compliment")
                    except Exception:
                        pass
                else:
                    try:
                        tid = "dm_" + sid
                        now_ts = int(time.time())
                        with self.store.lock:
                            th = self.store.data["threads"].get(tid)
                            if not th:
                                th = {
                                    "id": tid,
                                    "title": rec_name,
                                    "isGroup": False,
                                    "participants": [{"id": sid, "name": rec_name, "firstName": rec_meta["firstName"], "gender": rec_gender, "accent": self._sim_accent(sid)}],
                                    "unread": 0,
                                    "messages": [],
                                }
                                self.store.data["threads"][tid] = th
                            th["messages"].append({
                                "id": "m-bank-" + uuid.uuid4().hex[:8],
                                "senderId": sid,
                                "senderName": rec_name,
                                "text": reaction,
                                "timeLabel": game_time or "Сейчас",
                                "ts": now_ts,
                                "status": "received",
                                "friendshipDelta": rel_boost,
                            })
                            th["unread"] = int(th.get("unread", 0)) + 1
                            self.store.save()
                        self.store.push_event("autonomous_sms", {
                            "threadId": tid,
                            "senderName": rec_name,
                            "text": reaction,
                        })
                    except Exception:
                        pass

                new_funds = int(hh.funds.money)
                self.refresh_snapshot()
                return {
                    "ok": True,
                    "duplicate": False,
                    "funds": new_funds,
                    "recipientId": sid,
                    "recipientName": rec_name,
                    "recipientGender": rec_gender,
                    "recipientOnLot": rec_on_lot,
                    "reaction": reaction,
                    "friendshipDelta": rel_boost,
                }
            except Exception as exc:
                self.log_diagnostic("bank", "transfer", "exception", str(exc), "Ошибка перевода средств", {"simId": sid, "amount": amt})
                return {"ok": False, "error": "Ошибка перевода: {}".format(exc)}

    def _is_sim_on_active_lot(self, sim_info):
        """Returns True ONLY when the Sim has a live instance actually standing on the active lot."""
        if sim_info is None:
            return False
        try:
            sim = sim_info.get_sim_instance() if hasattr(sim_info, "get_sim_instance") else None
            if sim is None:
                return False
            if hasattr(sim, "is_on_active_lot"):
                return bool(sim.is_on_active_lot())
        except Exception:
            return False
        return False

    def _current_game_total_minutes(self, snap=None):
        """Returns exact TS4 absolute game minutes when available, else falls back to snapshot clock."""
        if IN_TS4:
            try:
                return int(services.game_clock_service().now().absolute_minutes())
            except Exception:
                pass
        clk = (snap or self._cached_snapshot or {}).get("clock") or {}
        if clk.get("absMinutes") is not None:
            try:
                return int(clk.get("absMinutes"))
            except Exception:
                pass
        cur_abs_day = int(clk.get("absDay", 0) or 0)
        cur_hour = int(clk.get("hour", 0) or 0)
        cur_min = int(clk.get("minute", 0) or 0)
        return cur_abs_day * 1440 + cur_hour * 60 + cur_min

    def start_observed_visit(self, visit, on_arrived, on_failed):
        """Reference-accurate TS4 visit launcher & arrival observer (DEFAULT_VISIT_SITUATION + is_on_active_lot + 60s real-time alarm)."""
        vid = str(visit.get("id", "") or "")
        sid = str(visit.get("simId", "") or "").strip()
        dest_type = str(visit.get("destinationType", "home") or "home")

        if callable(self._visit_test_summon_hook):
            s_res = self._visit_test_summon_hook(visit)
            if s_res and s_res.get("ok"):
                if s_res.get("arrived"):
                    on_arrived()
                return s_res
            on_failed((s_res or {}).get("reason", "персонаж не смог прийти на участок."), str(s_res))
            return s_res

        if not IN_TS4:
            on_arrived()
            return {"ok": True, "arrived": True, "demo": True}

        if not sid or not sid.isdigit():
            self.log_diagnostic("visit", "start_observed_visit", "bad_sim_id", "invalid simId=" + sid, "Некорректный идентификатор сима")
            on_failed("некорректный идентификатор персонажа.", "bad_sim_id")
            return {"ok": False, "reasonCode": "bad_sim_id"}

        try:
            import alarms
            import clock
            from situations.situation_guest_list import (
                SituationGuestInfo, SituationGuestList, SituationInvitationPurpose,
            )
        except Exception as imp_exc:
            self.log_diagnostic("visit", "start_observed_visit", "import_error", str(imp_exc), "Модуль визитов игры недоступен", {"simId": sid})
            on_failed("игровая система визитов сейчас недоступна.", "import_error")
            return {"ok": False, "reasonCode": "import_error"}

        try:
            zone = services.current_zone()
            client = services.client_manager().get_first_client()
            actor = client.active_sim_info if client is not None else None
            if zone is None or actor is None:
                self.log_diagnostic("visit", "start_observed_visit", "no_active_sim", "zone or actor is None", "Активный сим недоступен", {"simId": sid})
                on_failed("активный сим или участок недоступен.", "no_active_sim")
                return {"ok": False, "reasonCode": "no_active_sim"}

            # 1) Home-lot validation (exact match to townwhisper observe_home_visit)
            actor_hh = getattr(actor, "household", None)
            if dest_type == "home" and actor_hh is not None:
                home_zone_id = getattr(actor_hh, "home_zone_id", None)
                if home_zone_id and home_zone_id != getattr(zone, "id", None):
                    self.log_diagnostic("visit", "start_observed_visit", "host_away", "home_zone_id={} zone_id={}".format(home_zone_id, getattr(zone, "id", None)), "Хозяин не дома", {"simId": sid})
                    on_failed("вы сейчас не на домашнем участке — вернитесь домой, чтобы принять гостя.", "host_away")
                    return {"ok": False, "reasonCode": "host_away"}

            # 2) Guest eligibility checks
            recipient = services.sim_info_manager().get(int(sid))
            if recipient is None:
                self.log_diagnostic("visit", "start_observed_visit", "guest_unavailable", "recipient is None", "Персонаж не найден", {"simId": sid})
                on_failed("персонаж не найден в сохранении.", "guest_unavailable")
                return {"ok": False, "reasonCode": "guest_unavailable"}

            rec_hh = getattr(recipient, "household", None)
            if (actor_hh is not None and rec_hh is actor_hh) or (
                getattr(actor, "household_id", 0) and getattr(actor, "household_id", 0) == getattr(recipient, "household_id", 0)
            ):
                self.log_diagnostic("visit", "start_observed_visit", "same_household", "same household", "Сим из вашей семьи", {"simId": sid})
                on_failed("персонаж уже живёт в вашей семье.", "same_household")
                return {"ok": False, "reasonCode": "same_household"}

            if getattr(recipient, "is_dead", False):
                self.log_diagnostic("visit", "start_observed_visit", "guest_unavailable", "recipient.is_dead=True", "Персонаж недоступен", {"simId": sid})
                on_failed("персонаж недоступен для визита.", "guest_unavailable")
                return {"ok": False, "reasonCode": "guest_unavailable"}

            if getattr(recipient, "is_baby", False):
                self.log_diagnostic("visit", "start_observed_visit", "guest_unavailable", "recipient.is_baby=True", "Младенец не может прийти", {"simId": sid})
                on_failed("младенец не может прийти в гости самостоятельно.", "guest_unavailable")
                return {"ok": False, "reasonCode": "guest_unavailable"}

            # 3) True presence check: ONLY if sim.is_on_active_lot() is already True!
            if self._is_sim_on_active_lot(recipient):
                self.log_diagnostic("visit", "start_observed_visit", "already_on_lot", "is_on_active_lot=True", "Сим уже на участке", {"simId": sid})
                on_arrived()
                return {"ok": True, "arrived": True, "alreadyOnLot": True}

            career_tracker = getattr(recipient, "career_tracker", None)
            if career_tracker is not None and getattr(career_tracker, "currently_at_work", False):
                self.log_diagnostic("visit", "start_observed_visit", "guest_busy", "currently_at_work=True", "Сим на работе", {"simId": sid})
                on_failed("персонаж сейчас на работе и не может прийти.", "guest_busy")
                return {"ok": False, "reasonCode": "guest_busy"}

            # 4) Launch TS4's official DEFAULT_VISIT_SITUATION (exact match to townwhisper!)
            manager = services.get_zone_situation_manager()
            visit_sit = getattr(manager, "DEFAULT_VISIT_SITUATION", None) if manager is not None else None
            if manager is None or visit_sit is None:
                self.log_diagnostic("visit", "start_observed_visit", "game_rejected", "DEFAULT_VISIT_SITUATION is None", "Игра не поддерживает визит на этом участке", {"simId": sid})
                on_failed("игра отклонила запуск визита на этом участке.", "game_rejected")
                return {"ok": False, "reasonCode": "game_rejected"}

            guests = SituationGuestList(invite_only=True)
            guests.add_guest_info(SituationGuestInfo.construct_from_purpose(
                recipient.sim_id, visit_sit.default_job(), SituationInvitationPurpose.INVITED
            ))
            situation_id = manager.create_situation(visit_sit, guest_list=guests, user_facing=False)
            if not situation_id:
                self.log_diagnostic("visit", "start_observed_visit", "game_rejected", "create_situation returned falsy", "Игра отклонила запуск ситуации визита", {"simId": sid})
                on_failed("игра отклонила запуск визита.", "game_rejected")
                return {"ok": False, "reasonCode": "game_rejected"}

            self.log_diagnostic(
                "visit", "visit_queued", "game_queued",
                "sim_id={} situation={} dest={} zone={}".format(recipient.sim_id, situation_id, dest_type, getattr(zone, "id", "")),
                "Игра приняла визит в очередь",
                {"visitId": vid, "simId": sid},
            )

            # 5) Strong-referenced real-time alarm observer (60s real-time deadline, exact townwhisper pattern)
            deadline = time.monotonic() + 60.0
            finished = [False]

            def _cleanup_observer(alarm_handle=None):
                obs = self._visit_observers.pop(vid, None)
                h_to_cancel = alarm_handle or (obs.get("alarm") if isinstance(obs, dict) else None)
                if h_to_cancel is not None:
                    try:
                        alarms.cancel_alarm(h_to_cancel)
                    except Exception:
                        pass

            def _cancel_situation():
                try:
                    manager.destroy_situation_by_id(situation_id)
                except Exception:
                    pass

            def _watch(alarm):
                if finished[0]:
                    _cleanup_observer(alarm)
                    return
                if services.current_zone() is not zone:
                    finished[0] = True
                    _cleanup_observer(alarm)
                    on_failed("вы покинули участок до прихода гостя.", "zone_changed")
                    return
                try:
                    on_lot = self._is_sim_on_active_lot(recipient)
                except Exception:
                    on_lot = False
                if on_lot:
                    finished[0] = True
                    _cleanup_observer(alarm)
                    self.log_diagnostic(
                        "visit", "visit_arrived_confirmed", "arrived",
                        "sim_id={} situation={} is_on_active_lot=True".format(recipient.sim_id, situation_id),
                        "Игра подтвердила прибытие гостя на участок",
                        {"visitId": vid, "simId": sid},
                    )
                    on_arrived()
                    return
                if time.monotonic() >= deadline:
                    finished[0] = True
                    _cleanup_observer(alarm)
                    _cancel_situation()
                    inst_exists = False
                    try:
                        inst_exists = recipient.get_sim_instance() is not None
                    except Exception:
                        inst_exists = False
                    self.log_diagnostic(
                        "visit", "arrival_timeout", "arrival_timeout",
                        "sim_id={} situation={} inst_exists={} is_on_active_lot=False".format(recipient.sim_id, situation_id, inst_exists),
                        "Гость не появился на участке за 60 секунд",
                        {"visitId": vid, "simId": sid},
                    )
                    on_failed("персонаж не появился на участке за отведённое время.", "arrival_timeout")

            try:
                handle = alarms.add_alarm_real_time(
                    actor, clock.interval_in_real_seconds(1), _watch,
                    repeating=True, cross_zone=True,
                )
            except Exception as al_exc:
                handle = None
                self.log_diagnostic("visit", "start_observed_visit", "alarm_error", str(al_exc), "Не удалось создать наблюдатель визита", {"simId": sid})

            if handle is None:
                _cancel_situation()
                on_failed("не удалось запустить отслеживание прибытия в игре.", "game_rejected")
                return {"ok": False, "reasonCode": "game_rejected"}

            # Keep strong reference because TS4 stores alarm handles as weak references!
            self._visit_observers[vid] = {
                "alarm": handle,
                "situation_id": situation_id,
                "zone": zone,
                "deadline": deadline,
                "sim_id": sid,
            }
            return {"ok": True, "arrived": False, "summoning": True, "situationId": str(situation_id)}
        except Exception as exc:
            self.log_diagnostic("visit", "start_observed_visit", "exception", str(exc), "Сбой запуска визита", {"simId": sid})
            on_failed("не удалось запустить визит в игре.", "exception")
            return {"ok": False, "reasonCode": "exception"}

    def summon_sim_for_visit(self, visit):
        """Compatibility wrapper around start_observed_visit."""
        res_box = {"arrived": False, "failed": None}
        out = self.start_observed_visit(
            visit,
            on_arrived=lambda: res_box.__setitem__("arrived", True),
            on_failed=lambda reason, code="": res_box.__setitem__("failed", (reason, code)),
        )
        if res_box["arrived"]:
            return {"ok": True, "arrived": True}
        if res_box["failed"] is not None:
            return {"ok": False, "reason": res_box["failed"][0], "reasonCode": res_box["failed"][1]}
        return out or {"ok": False, "reason": "Не удалось запустить визит."}

    def poll_scheduled_visits(self, force_immediate=False):
        """Main-thread observer that triggers scheduled visits at the agreed TS4 game time and confirms arrival/failure."""
        now = time.time()
        if IN_TS4 and not force_immediate and (now - self._last_visit_poll) < 0.8:
            return
        self._last_visit_poll = now
        try:
            snap = self._cached_snapshot or {}
            clk = snap.get("clock") or {}
            is_paused = bool(clk.get("isPaused"))
            cur_total = self._current_game_total_minutes(snap)
            game_time_str = "{} {}".format(clk.get("dayShort", "Вс"), clk.get("timeStr", "12:00"))
            lot_info = snap.get("lot") or {}
            is_home_lot = bool(lot_info.get("isHomeLot", True))

            with self.store.lock:
                visits_copy = [dict(v) for v in self.store.data.get("scheduledVisits", []) if v.get("status") in ("scheduled", "summoning")]

            for v in visits_copy:
                vid = v.get("id")
                sid = str(v.get("simId", ""))
                is_imm = bool(v.get("isImmediate"))
                # For timed (non-immediate) scheduled visits, wait while game clock is paused
                if is_paused and not is_imm and not force_immediate:
                    continue

                sim_meta = {
                    "id": sid,
                    "name": v.get("simName", "Сим"),
                    "firstName": v.get("simFirstName") or str(v.get("simName", "Сим")).split(" ")[0],
                    "gender": v.get("simGender"),
                }

                def _mark_arrived(visit_rec=v, sm=sim_meta, gt=game_time_str):
                    cur_st = None
                    with self.store.lock:
                        for item in self.store.data.get("scheduledVisits", []):
                            if item.get("id") == visit_rec["id"]:
                                cur_st = item.get("status")
                                break
                    if cur_st in ("arrived", "failed"):
                        return
                    self.store.update_visit_status(visit_rec["id"], "arrived")
                    arr_verb = ru_grammar.pick(sm, "пришёл", "пришла", "на месте")
                    msg_txt = "✓ {} {} на участок!".format(sm["firstName"], arr_verb)
                    if visit_rec.get("threadId"):
                        self.store.append_thread_system_message(
                            visit_rec["threadId"], msg_txt, msg_type="system_visit",
                            visit_id=visit_rec["id"], visit_status="arrived", game_time=gt
                        )
                    self.show_native_notification(
                        "visit_arrived_" + str(visit_rec["id"]),
                        "{} {} в гости".format(sm["firstName"], arr_verb),
                        "Визит по договорённости ({}) начался.".format(visit_rec.get("displayWhen", "")),
                        sim_id=sm["id"],
                    )
                    self.store.push_event("toast", {"title": "Визит начался", "body": msg_txt})
                    if callable(self._visit_status_callback):
                        try:
                            self._visit_status_callback(visit_rec["id"], "arrived", "Подтверждено игрой · {} {} на участок".format(sm["firstName"], arr_verb))
                        except Exception:
                            pass

                def _mark_failed(reason_txt, game_reason="", visit_rec=v, sm=sim_meta, gt=game_time_str):
                    cur_st = None
                    with self.store.lock:
                        for item in self.store.data.get("scheduledVisits", []):
                            if item.get("id") == visit_rec["id"]:
                                cur_st = item.get("status")
                                break
                    if cur_st in ("arrived", "failed"):
                        return
                    self.store.update_visit_status(visit_rec["id"], "failed", fail_reason=reason_txt)
                    self.log_diagnostic("visit", "scheduled_visit", "visit_failed", game_reason or reason_txt, reason_txt, {"visitId": visit_rec["id"], "simId": sm["id"], "when": visit_rec.get("displayWhen")})
                    msg_txt = "⚠ Визит сорвался: {}".format(reason_txt)
                    if visit_rec.get("threadId"):
                        self.store.append_thread_system_message(
                            visit_rec["threadId"], msg_txt, msg_type="system_visit",
                            visit_id=visit_rec["id"], visit_status="failed", game_time=gt
                        )
                    self.show_native_notification(
                        "visit_failed_" + str(visit_rec["id"]),
                        "Визит сорвался · {}".format(sm["firstName"]),
                        reason_txt,
                        sim_id=sm["id"],
                    )
                    self.store.push_event("toast", {"title": "Визит сорвался", "body": "{} — {}".format(sm["firstName"], reason_txt)})
                    if callable(self._visit_status_callback):
                        try:
                            self._visit_status_callback(visit_rec["id"], "failed", "Сорвалось: {}".format(reason_txt))
                        except Exception:
                            pass

                if v.get("status") == "scheduled":
                    target_total = int(v.get("targetTotalMinutes", 0) or 0)
                    due = is_imm or (cur_total >= target_total)
                    if not due:
                        continue
                    # For home visits, ensure active Sim is on the home lot before launching situation
                    if IN_TS4 and v.get("destinationType") == "home" and not is_home_lot:
                        if is_imm:
                            _mark_failed("вы сейчас не на домашнем участке — вернитесь домой, чтобы принять гостя.", "host_away")
                        elif cur_total >= target_total + 45:
                            _mark_failed("вы не находились на домашнем участке в назначенное время.", "host_away")
                        continue
                    self.store.update_visit_status(vid, "summoning", extra={"summonStartedAt": now})
                    self.start_observed_visit(v, on_arrived=_mark_arrived, on_failed=_mark_failed)

                elif v.get("status") == "summoning":
                    # Active townwhisper-style alarm observer handles arrival & 60s timeout!
                    if vid in self._visit_observers:
                        continue
                    # Orphaned summoning state (e.g. after game restart): check true is_on_active_lot() only
                    if IN_TS4:
                        try:
                            si = services.sim_info_manager().get(int(sid)) if sid.isdigit() else None
                            if self._is_sim_on_active_lot(si):
                                _mark_arrived()
                                continue
                        except Exception:
                            pass
                    elapsed = now - float(v.get("summonStartedAt") or now)
                    if elapsed >= 60.0:
                        _mark_failed("персонаж не появился на участке за отведённое время.", "arrival_timeout")
        except Exception as exc:
            self.log_diagnostic("visit", "poll_scheduled_visits", "poll_exception", str(exc), "Ошибка проверки визитов")

    def focus_camera_on_sim(self, sim_id=None):
        """Focuses the live TS4 3D camera smoothly onto a specific Sim (or the active Sim)."""
        if not IN_TS4:
            return {"ok": True, "demo": True, "focused": str(sim_id or "active")}
        try:
            import camera
            client = services.client_manager().get_first_client()
            if client is None:
                return {"ok": False, "error": "Нет активного клиента игры."}
            target_inst = None
            if sim_id and str(sim_id) != "active":
                target_inst = self._find_sim_instance(sim_id)
            if target_inst is None:
                target_inst = client.active_sim
            if target_inst is None:
                return {"ok": False, "error": "Сим не найден на участке."}
            camera.focus_on_sim(target_inst, follow=False)
            return {"ok": True, "focused": str(getattr(target_inst, "sim_id", "")), "name": getattr(target_inst, "first_name", "")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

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
                client = services.client_manager().get_first_client() if IN_TS4 else None
                active_sim = client.active_sim if client is not None else None
                active_info = client.active_sim_info if client is not None else None
                sx, sy, on_scr = self._project_world_to_screen(target_sim, si, active_sim, 0, is_active=False)
                dist = None
                if active_sim is not None and hasattr(target_sim, "position"):
                    try:
                        p = target_sim.position
                        a = active_sim.position
                        dist = round(math.hypot(float(p.x - a.x), float(p.z - a.z)), 1)
                    except Exception:
                        dist = None
                rel_data = self._read_sim_relationship(active_info, si)
                fb_gender = "female" if getattr(si, "is_female", False) else ("male" if hasattr(si, "is_female") else None)
                found = {
                    "id": sid or "target_sim",
                    "name": name or "Персонаж",
                    "firstName": getattr(si, "first_name", "Сим"),
                    "gender": fb_gender,
                    "mood": "Обычное",
                    "onLot": True,
                    "distance": dist,
                    "isAcquaintance": rel_data["isAcquaintance"],
                    "hasRelationship": rel_data["hasRelationship"],
                    "friendship": rel_data["friendship"],
                    "romance": rel_data["romance"],
                    "relBits": rel_data["relBits"],
                    "traits": ["Персонаж"],
                    "bio": "Персонаж на участке.",
                    "accent": self._sim_accent(sid),
                    "screenX": sx,
                    "screenY": sy,
                    "onScreen": bool(on_scr),
                }
            self.store.push_event("open_sim_menu", {"sim": found})
        except Exception:
            pass
