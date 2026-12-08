# -*- coding: utf-8 -*-
"""Optional, opt-in WickedWhims integration bridge for SimPulse (Python 3.7 / TS4).

Safety & design guarantees:
- 100% defensive: when WickedWhims is NOT installed, every helper returns False/None with zero errors.
- Strictly opt-in via settings["wickedWhimsEnabled"] (default False).
- Strictly adult-only (`YOUNGADULT`, `ADULT`, `ELDER`) & non-blood-related (verified via bridge.evaluate_romantic_eligibility).
- Short, in-character, tasteful (non-explicit / SFW) speech bubbles during confirmed active scenes.
- Immediately stops all scene bubbles when the scene ends or is cancelled.
"""
import time


ADULT_AGE_KEYS = ("YOUNGADULT", "YOUNG_ADULT", "ADULT", "ELDER")

TASTEFUL_SCENE_LINES = [
    "Мне так хорошо рядом с тобой…",
    "Никуда не торопись, этот момент только наш.",
    "Ты сегодня особенно очарователен.",
    "Рядом с тобой обо всём остальном просто забываешь.",
    "Не отпускай меня…",
]

TASTEFUL_SCENE_LINES_F = [
    "Мне так хорошо рядом с тобой…",
    "Никуда не торопись, этот момент только наш.",
    "Ты сегодня особенно очаровательна.",
    "Рядом с тобой обо всём остальном просто забываешь.",
    "Не отпускай меня…",
]


def is_wickedwhims_installed():
    """Returns True only if WickedWhims script modules are loaded in TS4."""
    try:
        import wickedwhims  # noqa: F401
        return True
    except Exception:
        return False


def _get_ww_active_scene_participants(active_info):
    """Safely inspects WickedWhims active scene handler for active_info. Returns list of SimInfo or []."""
    if active_info is None or not is_wickedwhims_installed():
        return []
    # Primary: WickedWhims active sex handler
    try:
        from wickedwhims.sex.active.active_sex_handlers_operator import get_sim_active_sex_handler
        handler = get_sim_active_sex_handler(active_info)
        if handler is not None:
            participants = []
            for attr in ("get_actors_sim_info_gen", "get_sims_info", "actors"):
                fn = getattr(handler, attr, None)
                if fn is None:
                    continue
                try:
                    items = list(fn()) if callable(fn) else list(fn)
                    for it in items:
                        si = getattr(it, "sim_info", it)
                        if si is not None and si not in participants:
                            participants.append(si)
                    if participants:
                        return participants
                except Exception:
                    continue
            return [active_info]
    except Exception:
        pass

    # Secondary: non-invasive active SI inspection
    try:
        sim_inst = active_info.get_sim_instance() if hasattr(active_info, "get_sim_instance") else None
        if sim_inst is not None:
            for si in getattr(sim_inst, "si_state", ()):
                if getattr(si, "is_finishing", False) or getattr(si, "finishing", False):
                    continue
                name = getattr(getattr(si, "__class__", si), "__name__", "").lower()
                if "wickedwhims" in name and ("sex" in name or "intimate" in name):
                    tgt = getattr(si, "target", None)
                    t_info = getattr(tgt, "sim_info", None)
                    return [active_info, t_info] if t_info is not None else [active_info]
    except Exception:
        pass
    return []


class WickedWhimsSceneWatcher(object):
    """Watches confirmed adult WW scenes and emits brief, tasteful in-character bubbles until scene ends."""

    def __init__(self, bridge, store, backend=None):
        self.bridge = bridge
        self.store = store
        self.backend = backend
        self._active_scene_key = None
        self._last_line_ts = 0.0
        self._lines_emitted = 0
        self._last_poll_ts = 0.0

    def is_scene_active(self):
        return self._active_scene_key is not None

    def stop_scene(self):
        """Immediately clears active scene state so no further bubbles can emit."""
        self._active_scene_key = None
        self._lines_emitted = 0

    def poll(self):
        now = time.time()
        if (now - self._last_poll_ts) < 2.0:
            return None
        self._last_poll_ts = now

        # Opt-in setting + WW installed check
        enabled = bool(self.store.data.get("settings", {}).get("wickedWhimsEnabled", False))
        if not enabled or not is_wickedwhims_installed():
            if self._active_scene_key is not None:
                self.stop_scene()
            return None

        try:
            import services
            client = services.client_manager().get_first_client()
            active_info = client.active_sim_info if client is not None else None
        except Exception:
            active_info = None

        if active_info is None:
            self.stop_scene()
            return None

        participants = _get_ww_active_scene_participants(active_info)
        if len(participants) < 2:
            if self._active_scene_key is not None:
                self.stop_scene()
            return None

        # STRICT safety gate: verify EVERY participant is a confirmed adult & non-blood-related!
        for p in participants:
            age_info = self.bridge._read_age_info(p)
            if not age_info.get("isAdult") or age_info.get("ageKey") not in ADULT_AGE_KEYS:
                self.stop_scene()
                return None

        partner_info = next((p for p in participants if getattr(p, "sim_id", None) != active_info.sim_id), None)
        if partner_info is None:
            self.stop_scene()
            return None

        elig = self.bridge.evaluate_romantic_eligibility(active_info, partner_info, require_adults_only=True)
        if not elig.get("intimateAllowed"):
            self.stop_scene()
            return None

        scene_key = tuple(sorted(str(getattr(p, "sim_id", "")) for p in participants))
        if self._active_scene_key != scene_key:
            self._active_scene_key = scene_key
            self._lines_emitted = 0
            self._last_line_ts = 0.0

        # Rate-limit: max 3 tasteful lines per scene, at least 28s apart
        if self._lines_emitted >= 3 or (now - self._last_line_ts) < 28.0:
            return None

        self._last_line_ts = now
        self._lines_emitted += 1
        speaker = partner_info
        speaker_id = str(getattr(speaker, "sim_id", ""))
        speaker_name = "{} {}".format(getattr(speaker, "first_name", "Сим"), getattr(speaker, "last_name", "")).strip()
        active_is_female = bool(getattr(active_info, "is_female", False))
        pool = TASTEFUL_SCENE_LINES_F if active_is_female else TASTEFUL_SCENE_LINES
        line_text = pool[(self._lines_emitted - 1) % len(pool)]

        if self.backend is not None:
            try:
                res = self.backend.post("/api/ai/scene_line", {
                    "speakerSim": {
                        "id": speaker_id,
                        "name": speaker_name,
                        "gender": "female" if getattr(speaker, "is_female", False) else "male",
                        "ageKey": self.bridge._read_age_info(speaker)["ageKey"],
                    },
                    "partnerSim": {
                        "id": str(active_info.sim_id),
                        "name": "{} {}".format(active_info.first_name, active_info.last_name).strip(),
                        "gender": "female" if active_is_female else "male",
                        "ageKey": self.bridge._read_age_info(active_info)["ageKey"],
                    },
                    "lotName": (self.bridge.get_snapshot().get("lot") or {}).get("name", ""),
                }, timeout=4.0)
                if res and res.get("ok") and res.get("text"):
                    line_text = str(res["text"]).strip()
            except Exception:
                pass

        # Re-verify scene is still active before pushing bubble!
        still_participants = _get_ww_active_scene_participants(active_info)
        if len(still_participants) < 2:
            self.stop_scene()
            return None

        bubble = {
            "id": "ww-" + str(int(now * 1000)),
            "simId": speaker_id,
            "simName": speaker_name,
            "text": line_text,
            "emotion": "flirty",
            "sceneTag": "ww",
        }
        self.store.push_event("lot_bubble", bubble)
        return bubble
