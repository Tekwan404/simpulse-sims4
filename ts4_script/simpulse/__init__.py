# -*- coding: utf-8 -*-
import atexit
import os
import queue
import threading
import time
import traceback

from simpulse.paths import get_ts4_docs_dir
from simpulse.state import SimPulseStore


def _boot_log(msg):
    """Lightweight diagnostic boot logger to SimPulseData/boot.log (never raises)."""
    try:
        docs = get_ts4_docs_dir()
        data_dir = os.path.join(docs, "SimPulseData")
        if not os.path.isdir(data_dir):
            os.makedirs(data_dir)
        log_path = os.path.join(data_dir, "boot.log")
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("[{}] {}\n".format(ts, msg))
    except Exception:
        pass
from simpulse.game_bridge import GameBridge
from simpulse.http_server import SimPulseHTTPServer, BridgeFailure
from simpulse.overlay_launcher import OverlayLauncher
from simpulse.backend_launcher import BackendLauncher
from simpulse.backend_client import BackendClient, backend_token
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


def _build_exact_command_wrapper(orig, interceptor):
    """Builds a wrapper whose Python 3.7 inspect.getfullargspec() matches `orig` bit-for-bit.

    CRITICAL for The Sims 4 `sims4.commands.Command`: in Python 3.7, `inspect.getfullargspec`
    does NOT follow `@functools.wraps`, so `def wrapper(*args, **kwargs)` strips `_connection`
    and all type annotations (breaking native pie menu / phone commands). Dynamically compiling
    a wrapper with the exact parameter list, defaults, and annotations fixes this completely.
    """
    import inspect
    spec = inspect.getfullargspec(orig)
    params = list(spec.args)
    if spec.varargs:
        params.append("*" + spec.varargs)
    if spec.kwonlyargs:
        if not spec.varargs:
            params.append("*")
        params.extend(spec.kwonlyargs)
    if spec.varkw:
        params.append("**" + spec.varkw)

    call_pos = list(spec.args)
    if spec.varargs:
        call_pos.append("*" + spec.varargs)
    call_kw = ["{0}={0}".format(k) for k in spec.kwonlyargs]
    if spec.varkw:
        call_kw.append("**" + spec.varkw)

    sig_str = ", ".join(params)
    call_str = ", ".join(call_pos + call_kw)
    src = "def _wrapped({sig}):\n    return _interceptor({call})\n".format(sig=sig_str, call=call_str)
    ns = {"_interceptor": interceptor}
    exec(src, ns)
    fn = ns["_wrapped"]
    fn.__name__ = getattr(orig, "__name__", "_wrapped")
    fn.__doc__ = getattr(orig, "__doc__", None)
    fn.__defaults__ = getattr(orig, "__defaults__", None)
    fn.__kwdefaults__ = getattr(orig, "__kwdefaults__", None)
    fn.__annotations__ = dict(getattr(orig, "__annotations__", {}) or {})
    return fn


def hook_sim_click(runtime):
    """Hooks clicking another Sim in the 3D world to open SimPulse Radial Menu while preserving 100% native TS4 pie menu support."""
    global _orig_generate_choices, _sim_click_hooked, _last_intercepted_sim_choice
    if not IN_TS4 or _sim_click_hooked:
        return False
    try:
        import time
        from server_commands import interaction_commands
        try:
            from server.pick_info import PickType
        except Exception:
            PickType = None
        orig = getattr(interaction_commands, "generate_choices", None)
        if orig is None:
            _boot_log("hook_sim_click: generate_choices not found")
            return False
        _orig_generate_choices = orig

        import inspect
        orig_spec = inspect.getfullargspec(orig)
        arg_idx = {name: i for i, name in enumerate(orig_spec.args)}
        _boot_log("hook_sim_click: orig spec args={} kwonly={}".format(orig_spec.args, orig_spec.kwonlyargs))

        def _get_arg(name, args, kwargs, default=None):
            if name in kwargs:
                return kwargs[name]
            idx = arg_idx.get(name)
            if idx is not None and idx < len(args):
                return args[idx]
            return default

        def _interceptor(*args, **kwargs):
            global _last_intercepted_sim_choice
            try:
                if not runtime.overlay_ready():
                    return _orig_generate_choices(*args, **kwargs)
                use_native = bool(runtime.store.data.get("settings", {}).get("useNativeSimMenu", False))
                if use_native:
                    runtime.store.push_event("close_sim_menu", {"reason": "native_mode", "ts": time.time()})
                    return _orig_generate_choices(*args, **kwargs)

                pick_type = _get_arg("pick_type", args, kwargs, None)
                is_world_sim_pick = True
                if PickType is not None and pick_type is not None:
                    try:
                        pick_sim_val = getattr(PickType, "PICK_SIM", None)
                        if pick_sim_val is not None:
                            is_world_sim_pick = (pick_type == pick_sim_val or int(pick_type) == int(pick_sim_val))
                    except Exception:
                        pass

                is_shift = bool(_get_arg("shift", args, kwargs, False))

                if is_world_sim_pick and time.time() >= _native_sim_menu_bypass_until and not is_shift:
                    raw_tid = _get_arg("target_id", args, kwargs, None)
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

                # Non-Sim click (ground, object, active Sim, portrait, shift-click, or temp bypass): close SimPulse menu and open native TS4 choices!
                runtime.store.push_event("close_sim_menu", {"reason": "world_click", "ts": time.time()})
            except Exception as exc:
                try:
                    runtime.bridge.log_diagnostic("sim_click_hook", "interactions.choices", "hook_error", str(exc), "Ошибка хука клика по симу")
                except Exception:
                    pass
            return _orig_generate_choices(*args, **kwargs)

        wrapper = _build_exact_command_wrapper(orig, _interceptor)
        sims4.commands.Command("interactions.choices", command_type=sims4.commands.CommandType.Live)(wrapper)
        interaction_commands.generate_choices = wrapper
        _sim_click_hooked = True
        _boot_log("hook_sim_click: hooked=True")
        return True
    except Exception:
        _boot_log("hook_sim_click ERROR:\n" + traceback.format_exc())
        return False


def hook_native_phone_button(runtime):
    global _orig_generate_phone_choices, _phone_hooked
    if not IN_TS4 or _phone_hooked:
        return False
    try:
        import time
        from server_commands import interaction_commands
        orig = getattr(interaction_commands, "generate_phone_choices", None)
        if orig is None:
            return False
        _orig_generate_phone_choices = orig

        def _interceptor(*args, **kwargs):
            if time.time() < _native_phone_bypass_until or not runtime.overlay_ready():
                return _orig_generate_phone_choices(*args, **kwargs)
            try:
                runtime.store.push_event("toggle_phone", {})
            except Exception:
                return _orig_generate_phone_choices(*args, **kwargs)
            return True

        wrapper = _build_exact_command_wrapper(orig, _interceptor)
        sims4.commands.Command("interactions.phone_choices", command_type=sims4.commands.CommandType.Live)(wrapper)
        interaction_commands.generate_phone_choices = wrapper
        _phone_hooked = True
        _boot_log("hook_native_phone_button: hooked=True")
        return True
    except Exception:
        _boot_log("hook_native_phone_button ERROR:\n" + traceback.format_exc())
        return False


class SimPulseRuntime(object):
    def __init__(self):
        # Never instantiate a global save/store on import. TS4 identifies the
        # active slot only after persistence and the client have been loaded.
        self.store = self.bridge = self.backend = self.autonomy = self.ww_watcher = None
        self.launcher = OverlayLauncher(port=41937)
        self.backend_launcher = BackendLauncher(port=41938)
        self.portraits = None
        self._main_queue = queue.Queue()
        self._alarm_handle = self._server = self._scene = None
        self._scene_serial = 0
        self._last_identity = None
        self._started = False
        self._last_snap_ts = self._next_services = self._next_overlay = 0
        self._backend_worker = None
        self._last_service_notice = ""
        self._closing = False

    def _identity(self):
        # This method must run on the simulation thread. Never infer a slot
        # from a username, household, save timestamp or most recent filename.
        if not IN_TS4:
            return ("fixture", "fixture", "active", 0)
        try:
            svc = services.get_persistence_service()
            proto = svc.get_save_slot_proto_buff()
            slot = int(getattr(proto, "slot_id", 0) or 0)
            zone = services.current_zone()
            client = services.client_manager().get_first_client()
            actor = int(client.active_sim_info.sim_id)
            zid = int(zone.id)
            if slot > 0 and actor and zid and zone.is_zone_running:
                return ("slot-" + str(slot), str(zid), str(actor), id(zone))
        except (AttributeError, TypeError, ValueError, RuntimeError):
            pass
        return None

    def _live_matches(self, scene):
        return bool(scene and self._scene == scene and self._identity() == self._last_identity)

    def overlay_ready(self):
        return bool(self._started and self._server and self._server.overlay_ready()
                    and self._live_matches(self._scene)
                    and self.launcher._proc and self.launcher._proc.poll() is None)

    def _refresh_scene(self):
        ident = self._identity()
        if ident != self._last_identity:
            global _last_intercepted_sim_choice
            _last_intercepted_sim_choice = None
            self._scene = None
            self._scene_serial += 1
            self._last_identity = ident
        if not ident:
            return False
        if self.store is None or self.store.slot_id != ident[0]:
            self._started = False
            if self._server:
                self._server.stop()
                self._server = None
            root = os.path.join(get_ts4_docs_dir(), "SimPulseData")
            store = SimPulseStore.for_slot(ident[0], root_dir=root)
            bridge = GameBridge(store)
            backend = BackendClient(store.data["settings"].get("backendUrl"), store.slot_id, backend_token(root))
            self.store, self.bridge, self.backend = store, bridge, backend
            self.portraits = PortraitCache()
            self.autonomy = SimAutonomyEngine(store, bridge, backend, main_thread_async=self.run_on_main_thread_async,
                                              scene_reader=lambda: self._scene,
                                              scene_validator=self._live_matches)
            try:
                from simpulse.ww_integration import WickedWhimsSceneWatcher
                self.ww_watcher = WickedWhimsSceneWatcher(bridge, store, backend)
            except Exception:
                self.ww_watcher = None
            self.launcher.capture_dir = os.path.join(root, "pending-captures", self.launcher.capture_nonce)
            self._next_services = self._next_overlay = 0
        if not self._scene:
            self.bridge.refresh_snapshot()
            self._scene = (ident[0], ident[1], ident[2], str(self._scene_serial))
        return True

    def run_on_main_thread(self, fn, timeout=1.5):
        if not IN_TS4:
            return fn()
        done, lock = threading.Event(), threading.Lock()
        box = {"state": "queued"}

        def _job():
            with lock:
                if box["state"] != "queued":
                    return
                box["state"] = "running"
            try:
                box["result"] = fn()
            except Exception as exc:
                box["error"] = exc
            finally:
                done.set()

        self._main_queue.put(_job)
        if not done.wait(float(timeout)):
            with lock:
                if box["state"] == "queued":
                    box["state"] = "cancelled"
                    raise BridgeFailure("main_timeout", "Игра не обработала запрос. Действие отменено.", 503)
            # Started effects cannot be undone. Keep this worker and its replay
            # key pending until we have the real result; never send a false failure.
            if not done.wait(max(float(timeout), 0.1)):
                raise BridgeFailure("main_pending", "Действие уже началось. Проверьте результат, не создавая новую операцию.", 202)
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def drain_main_queue(self, limit=16):
        """Drains queued HTTP bridge actions on TS4's main thread (safe to call even while game is paused)."""
        for _ in range(int(limit)):
            try:
                job = self._main_queue.get_nowait()
            except queue.Empty:
                break
            try:
                job()
            except Exception:
                pass

    def run_on_main_thread_async(self, fn):
        """Non-blocking fire-and-forget enqueue onto TS4 main thread (zero HTTP response latency)."""
        if not IN_TS4:
            try:
                fn()
            except Exception:
                pass
            return
        def _job():
            try:
                fn()
            except Exception:
                pass
        self._main_queue.put(_job)

    def _tick_main_thread(self, _handle):
        try:
            if not self._refresh_scene():
                self.drain_main_queue(16)
                return
            self._maintain_services()
            self.drain_main_queue(16)
            self.bridge.poll_pending_approach()
            self.bridge.poll_phone_call()
            self.bridge.poll_scheduled_visits()
            self.bridge.refresh_anchors()
            now = time.time()
            if now - self._last_snap_ts >= 0.5:
                self._last_snap_ts = now
                self.bridge.refresh_snapshot()
            self.autonomy.maybe_tick()
            if self.ww_watcher is not None:
                self.ww_watcher.poll()
        except Exception:
            pass

    def start_services(self):
        if self._started:
            return
        _boot_log("start_services: starting HTTP server on 127.0.0.1:41937")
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
            main_thread_async=self.run_on_main_thread_async,
            backend=self.backend,
            portraits=self.portraits,
            autonomy=self.autonomy, token=self.launcher.token,
            capture_dir=self.launcher.capture_dir, scene_reader=lambda: self._scene,
            scene_validator=self._live_matches,
        )
        self._started = self._server.start()
        if not self._started:
            _boot_log("HTTP bind failed; keeping native menus")
            return False
        _boot_log("start_services: HTTP server listening (ui_dir={})".format(ui_dir))

    def _maintain_services(self):
        if self._closing:
            return
        now = time.monotonic()
        if not self._started and now >= self._next_services:
            self._next_services = now + 5.0
            self.start_services()
        if self._started and now >= self._next_overlay:
            self._next_overlay = now + 15.0
            self.launcher.launch()
            if not self._backend_worker or not self._backend_worker.is_alive():
                def ensure(client, store):
                    ok = self.backend_launcher.ensure_running(client)
                    msg = "" if ok else self.backend_launcher.last_error
                    if msg and msg != self._last_service_notice and store is self.store and not self._closing:
                        store.push_event("toast", {"title":"Сервер SimPulse", "body":msg})
                        _boot_log(msg)
                    self._last_service_notice = msg
                self._backend_worker = threading.Thread(target=ensure,
                                                        args=(self.backend,self.store), name="SimPulseBackendReady", daemon=True)
                self._backend_worker.start()

    def on_zone_ready(self):
        _boot_log("on_zone_ready: enter")
        if self._refresh_scene():
            self._maintain_services()
        inject_sim_affordance()
        hook_native_phone_button(self)
        hook_sim_click(self)
        hook_camera_updates(self)
        if IN_TS4:
            try:
                if self._alarm_handle is not None:
                    alarms.cancel_alarm(self._alarm_handle)
                if hasattr(alarms, "add_alarm_real_time"):
                    self._alarm_handle = alarms.add_alarm_real_time(
                        self,
                        clock.interval_in_real_seconds(0.10),
                        self._tick_main_thread,
                        repeating=True,
                    )
                else:
                    self._alarm_handle = alarms.add_alarm(
                        self,
                        clock.interval_in_real_seconds(0.10),
                        self._tick_main_thread,
                        repeating=True,
                    )
            except Exception:
                _boot_log("on_zone_ready alarm ERROR:\n" + traceback.format_exc())
        _boot_log("on_zone_ready: done")

    def shutdown(self):
        self._closing = True
        self._scene = None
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


_runtime = SimPulseRuntime() if IN_TS4 else None

if IN_TS4:
    _boot_log("module import: TS4")
    atexit.register(_runtime.shutdown)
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

    # Hook Zone spin-up AND loading screen finished so SimPulse always starts even when game loads unfocused
    _orig_zone_spin_up = getattr(Zone, "do_zone_spin_up", None)
    if _orig_zone_spin_up is not None:
        def _simpulse_zone_spin_up(self, *args, **kwargs):
            res = _orig_zone_spin_up(self, *args, **kwargs)
            try:
                _runtime.on_zone_ready()
            except Exception:
                _boot_log("_simpulse_zone_spin_up ERROR:\n" + traceback.format_exc())
            return res

        Zone.do_zone_spin_up = _simpulse_zone_spin_up

    _orig_zone_ready = Zone.on_loading_screen_animation_finished

    def _simpulse_zone_ready(self, *args, **kwargs):
        res = _orig_zone_ready(self, *args, **kwargs)
        try:
            _runtime.on_zone_ready()
        except Exception:
            _boot_log("_simpulse_zone_ready ERROR:\n" + traceback.format_exc())
        return res

    Zone.on_loading_screen_animation_finished = _simpulse_zone_ready

    # Hook Zone.update to drain queued main-thread actions on every frame even while the game is paused!
    _orig_zone_update = getattr(Zone, "update", None)
    if _orig_zone_update is not None:
        def _simpulse_zone_update(self, *args, **kwargs):
            res = _orig_zone_update(self, *args, **kwargs)
            try:
                if not _runtime._main_queue.empty():
                    _runtime.drain_main_queue(8)
            except Exception:
                pass
            return res

        Zone.update = _simpulse_zone_update

    _boot_log("IN_TS4 hooks registered cleanly")
