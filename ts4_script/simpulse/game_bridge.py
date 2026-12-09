# -*- coding: utf-8 -*-
import json
import math
import os
import re
import threading
import time

from .game_state import GameStateMixin
from .game_camera import GameCameraMixin
from .game_relationships import GameRelationshipsMixin
from .game_context import GameContextMixin
from .game_approach import GameApproachMixin
from .game_calls import GameCallsMixin
from .game_actions import GameActionsMixin
from .game_bank import GameBankMixin
from .game_visits import GameVisitsMixin

try:
    import services
    from clock import ClockSpeedMode
    IN_TS4 = True
except Exception:
    IN_TS4 = False
    services = None
    ClockSpeedMode = None


class GameBridge(GameStateMixin, GameCameraMixin, GameRelationshipsMixin, GameContextMixin,
                 GameApproachMixin, GameCallsMixin, GameActionsMixin, GameBankMixin, GameVisitsMixin):
    """Public façade: one instance per save slot. Subsystems share this instance and its locks."""
    # Keep one source of truth for TS4 imports, including offline tests and build discovery.
    @property
    def _in_ts4(self):
        return IN_TS4

    @property
    def _services(self):
        return services

    @property
    def _speed_mode(self):
        return ClockSpeedMode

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
        self._cached_snapshot = ({"inGame": False, "inLiveMode": False, "gameVersion": None,
                                  "clock": {"isPaused": True}, "lot": {}, "contacts": [], "activeSim": {}}
                                 if IN_TS4 or getattr(store, "slot_id", None) != "fixture" else self._demo_snapshot())
        self._installed_game_version = None
        if IN_TS4:
            try:
                from simpulse.paths import get_ts4_docs_dir
                with open(os.path.join(get_ts4_docs_dir(), "GameVersion.txt"), "rb") as f:
                    version = re.search(rb"\d+\.\d+\.\d+\.\d+", f.read(128))
                    self._installed_game_version = version.group().decode("ascii") if version else None
            except OSError:
                pass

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
                os.makedirs(self.store.data_dir, exist_ok=True)
                if os.path.isfile(log_path) and os.path.getsize(log_path) >= 512 * 1024:
                    # Rename one whole file; never split a UTF-8/JSON line or rewrite a partial tail.
                    os.replace(log_path, log_path + ".1")
                with open(log_path, "a", encoding="utf-8") as f:
                    safe = {k: entry[k] for k in ("ts", "timeStr")}
                    for k in ("stage", "actionType", "reasonCode"):
                        safe[k] = re.sub(r"[^a-zA-Z0-9._:-]", "_", entry[k])[:64]
                    f.write(json.dumps(safe, ensure_ascii=False) + "\n")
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
