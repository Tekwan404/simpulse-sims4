# -*- coding: utf-8 -*-
import atexit
import os
import queue
import threading
import time

from simpulse.state import SimPulseStore
from simpulse.game_bridge import GameBridge
from simpulse.http_server import SimPulseHTTPServer
from simpulse.overlay_launcher import OverlayLauncher
from simpulse.backend_launcher import BackendLauncher
from simpulse.backend_client import BackendClient
from simpulse.portraits import PortraitCache
from simpulse.autonomy import SimAutonomyEngine
from simpulse.interactions import set_menu_callback, inject_sim_affordance
from simpulse.commands import register_commands

try:
    import alarms
    import clock
    import services
    import sims4.commands
    import sims4.resources
    from sims4.tuning.instance_manager import InstanceManager
    from zone import Zone
    IN_TS4 = True
except Exception:
    IN_TS4 = False


_native_phone_bypass_until = 0.0
_orig_generate_phone_choices = None
_phone_hooked = False

_native_sim_menu_bypass_until = 0.0
_orig_generate_choices = None
_sim_click_hooked = False
_last_intercepted_sim_choice = None

_orig_camera_update = None
_camera_hooked = False


def allow_native_phone_temporarily(seconds=10.0):
    global _native_phone_bypass_until
    import time
    _native_phone_bypass_until = time.time() + float(seconds)


def allow_native_sim_menu_temporarily(seconds=10.0):
    global _native_sim_menu_bypass_until
    import time
    _native_sim_menu_bypass_until = time.time() + float(seconds)


def open_native_sim_menu(sim_id=None, seconds=10.0):
    """Temporarily bypasses SimPulse sim-click hook AND immediately replays the native TS4 pie menu if cached."""
    global _native_sim_menu_bypass_until, _last_intercepted_sim_choice
    import time
    _native_sim_menu_bypass_until = time.time() + float(seconds)
    replayed = False
    if IN_TS4 and _orig_generate_choices is not None and _last_intercepted_sim_choice is not None:
        try:
            saved_tid, saved_args, saved_kwargs = _last_intercepted_sim_choice
            if sim_id is None or str(saved_tid) == str(sim_id):
                _orig_generate_choices(*saved_args, **saved_kwargs)
                replayed = True
        except Exception:
            replayed = False
    return {"ok": True, "replayed": replayed}


def hook_camera_updates(runtime):
    """Hooks TS4 camera.update to track real-time 3D camera position & look-at target for bubble projection."""
    global _orig_camera_update, _camera_hooked
    if not IN_TS4 or _camera_hooked:
        return False
    try:
        import functools
        import camera as ts4_camera
        orig = getattr(ts4_camera, "update", None)
        if orig is None:
            return False
        _orig_camera_update = orig

        @functools.wraps(orig)
        def _simpulse_camera_update(*args, **kwargs):
            res = _orig_camera_update(*args, **kwargs)
            try:
                cam_pos = kwargs.get("camera_position")
                tgt_pos = kwargs.get("target_position")
                if cam_pos is None:
                    cam_pos = getattr(ts4_camera, "_camera_position", None)
                if tgt_pos is None:
                    tgt_pos = getattr(ts4_camera, "_target_position", None)
                if cam_pos is not None and tgt_pos is not None:
                    runtime.bridge.on_camera_updated(cam_pos, tgt_pos)
            except Exception:
                pass
            return res

        ts4_camera.update = _simpulse_camera_update
        _camera_hooked = True
        return True
    except Exception:
        return False


def hook_sim_click(runtime):
    """Hooks clicking another Sim in the 3D world to open the SimPulse Radial Menu directly while never blocking ground/object clicks."""
    global _orig_generate_choices, _sim_click_hooked, _last_intercepted_sim_choice
    if not IN_TS4 or _sim_click_hooked:
        return False
    try:
        import functools
        import time
        from server_commands import interaction_commands
        try:
            from server.pick_info import PickType
        except Exception:
            PickType = None
        orig = getattr(interaction_commands, "generate_choices", None)
        if orig is None:
            return False
        _orig_generate_choices = orig

        @functools.wraps(orig)
        def _simpulse_generate_choices(*args, **kwargs):
            global _last_intercepted_sim_choice
            try:
                pick_type = kwargs.get("pick_type") if "pick_type" in kwargs else (args[1] if len(args) > 1 else None)
                is_world_sim_pick = True
                if PickType is not None and pick_type is not None:
                    try:
                        pick_sim_val = getattr(PickType, "PICK_SIM", None)
                        if pick_sim_val is not None:
                            is_world_sim_pick = (pick_type == pick_sim_val or int(pick_type) == int(pick_sim_val))
                    except Exception:
                        pass

                if is_world_sim_pick and time.time() >= _native_sim_menu_bypass_until and not kwargs.get("shift", False):
                    raw_tid = kwargs.get("target_id") if "target_id" in kwargs else (args[0] if len(args) > 0 else None)
                    if raw_tid is not None:
                        raw_tid = getattr(raw_tid, "target_id", raw_tid)
                        client = services.client_manager().get_first_client()
                        active_id = client.active_sim_info.sim_id if (client and client.active_sim_info) else None
                        tid_int = int(raw_tid)
                        if tid_int != 0 and tid_int != active_id:
                            obj = services.object_manager().get(tid_int)
                            if obj is None:
                                try:
                                    si = services.sim_info_manager().get(tid_int)
                                    if si is not None:
                                        obj = si.get_sim_instance()
                                except Exception:
                                    obj = None
                            if obj is not None and getattr(obj, "is_sim", False):
                                _last_intercepted_sim_choice = (tid_int, args, kwargs)
                                runtime.bridge.on_sim_menu_triggered(obj)
                                return True

                # Non-Sim click (ground, object, active Sim, portrait, etc.): close SimPulse radial menu and pass straight to TS4!
                runtime.store.push_event("close_sim_menu", {"reason": "world_click", "ts": time.time()})
            except Exception:
                pass
            return _orig_generate_choices(*args, **kwargs)

        sims4.commands.Command("interactions.choices", command_type=sims4.commands.CommandType.Live)(_simpulse_generate_choices)
        interaction_commands.generate_choices = _simpulse_generate_choices
        _sim_click_hooked = True
        return True
    except Exception:
        return False


def hook_native_phone_button(runtime):
    global _orig_generate_phone_choices, _phone_hooked
    if not IN_TS4 or _phone_hooked:
        return False
    try:
        import functools
        import time
        from server_commands import interaction_commands
        orig = getattr(interaction_commands, "generate_phone_choices", None)
        if orig is None:
            return False
        _orig_generate_phone_choices = orig

        @functools.wraps(orig)
        def _simpulse_phone_choices(*args, **kwargs):
            if time.time() < _native_phone_bypass_until:
                return _orig_generate_phone_choices(*args, **kwargs)
            try:
                runtime.store.push_event("toggle_phone", {})
            except Exception:
                pass
            return True

        sims4.commands.Command("interactions.phone_choices", command_type=sims4.commands.CommandType.Live)(_simpulse_phone_choices)
        interaction_commands.generate_phone_choices = _simpulse_phone_choices
        _phone_hooked = True
        return True
    except Exception:
        return False


class SimPulseRuntime(object):
    def __init__(self):
        self.store = SimPulseStore()
        self.bridge = GameBridge(self.store)
        self.launcher = OverlayLauncher(port=41937)
        self.backend_launcher = BackendLauncher(port=41938)
        self.backend = BackendClient(self.store.data["settings"].get("backendUrl", "http://127.0.0.1:41938"))
        self.portraits = PortraitCache()
        self.autonomy = SimAutonomyEngine(self.store, self.bridge, self.backend)
        self._main_queue = queue.Queue()
        self._alarm_handle = None
        self._server = None
        self._started = False
        self._last_snap_ts = 0.0

    def run_on_main_thread(self, fn):
        if not IN_TS4:
            return fn()
        done = threading.Event()
        box = {"result": None}

        def _job():
            try:
                box["result"] = fn()
            except Exception:
                pass
            finally:
                done.set()

        self._main_queue.put(_job)
        done.wait(0.35)
        return box["result"]

    def _tick_main_thread(self, _handle):
        try:
            for _ in range(16):
                try:
                    job = self._main_queue.get_nowait()
                except queue.Empty:
                    break
                job()
            self.bridge.poll_pending_approach()
            self.bridge.poll_phone_call()
            self.bridge.refresh_anchors()
            now = time.time()
            if now - self._last_snap_ts >= 0.5:
                self._last_snap_ts = now
                self.bridge.refresh_snapshot()
            self.autonomy.maybe_tick()
        except Exception:
            pass

    def start_services(self):
        if self._started:
            return
        self._started = True
        set_menu_callback(self.bridge.on_sim_menu_triggered)
        _, ui_dir = self.launcher.find_overlay_paths()
        if not ui_dir:
            ui_dir = os.path.dirname(__file__)
        self._server = SimPulseHTTPServer(
            store=self.store,
            bridge=self.bridge,
            ui_dir=ui_dir,
            host="127.0.0.1",
            port=41937,
            main_thread_runner=self.run_on_main_thread,
            backend=self.backend,
            portraits=self.portraits,
            autonomy=self.autonomy,
        )
        self._server.start()
        atexit.register(self.shutdown)

    def on_zone_ready(self):
        self.start_services()
        inject_sim_affordance()
        hook_native_phone_button(self)
        hook_sim_click(self)
        hook_camera_updates(self)
        self.bridge.refresh_snapshot()
        self.bridge.refresh_anchors()
        self.backend_launcher.ensure_running(self.backend)
        self.launcher.launch()
        if IN_TS4:
            try:
                if self._alarm_handle is not None:
                    alarms.cancel_alarm(self._alarm_handle)
                self._alarm_handle = alarms.add_alarm(
                    self,
                    clock.interval_in_real_seconds(0.12),
                    self._tick_main_thread,
                    repeating=True,
                )
            except Exception:
                pass

    def shutdown(self):
        try:
            self.launcher.stop()
        except Exception:
            pass
        try:
            self.backend_launcher.stop()
        except Exception:
            pass
        try:
            if self._server is not None:
                self._server.stop()
        except Exception:
            pass


_runtime = SimPulseRuntime()

if IN_TS4:
    register_commands(_runtime)

    # Hook InstanceManager for reliable Sim affordance injection
    _orig_load_data = InstanceManager.load_data_into_class_instances

    def _simpulse_load_data(self, *args, **kwargs):
        res = _orig_load_data(self, *args, **kwargs)
        try:
            if self.TYPE in (sims4.resources.Types.OBJECT, sims4.resources.Types.INTERACTION):
                inject_sim_affordance()
        except Exception:
            pass
        return res

    InstanceManager.load_data_into_class_instances = _simpulse_load_data

    # Hook Zone loading finished to launch overlay + start refresh loop
    _orig_zone_ready = Zone.on_loading_screen_animation_finished

    def _simpulse_zone_ready(self, *args, **kwargs):
        res = _orig_zone_ready(self, *args, **kwargs)
        try:
            _runtime.on_zone_ready()
        except Exception:
            pass
        return res

    Zone.on_loading_screen_animation_finished = _simpulse_zone_ready
