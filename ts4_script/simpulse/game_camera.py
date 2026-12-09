# -*- coding: utf-8 -*-
"""Camera projections, screen anchors, and clock control for overlay input."""
import math
import time


class GameCameraMixin(object):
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
        if self._in_ts4:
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
        if not self._in_ts4 or self._speed_mode is None:
            try:
                return int(speed_mode)
            except Exception:
                return 1
        try:
            if speed_mode == self._speed_mode.PAUSED:
                return 0
            if speed_mode == self._speed_mode.NORMAL:
                return 1
            if speed_mode == self._speed_mode.SPEED2:
                return 2
            if speed_mode == self._speed_mode.SPEED3:
                return 3
            if hasattr(self._speed_mode, "SUPER_SPEED3") and speed_mode == self._speed_mode.SUPER_SPEED3:
                return 3
        except Exception:
            pass
        return 1

    def _set_ts4_clock_speed(self, clock_svc, speed_mode, reason="SimPulse"):
        try:
            import clock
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
        if not self._in_ts4:
            return self.get_anchors()
        try:
            client = self._services.client_manager().get_first_client()
            zone = self._services.current_zone()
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
            for sim_inst in self._services.sim_info_manager().instanced_sims_gen():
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

    def pause_for_input(self):
        with self._lock:
            if not self._in_ts4:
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
            clock_svc = self._services.game_clock_service()
            with self._lock:
                if self._saved_speed is None:
                    self._saved_speed = clock_svc.clock_speed
                saved = self._saved_speed
            was_paused = (saved == self._speed_mode.PAUSED)
            if not was_paused:
                self._set_ts4_clock_speed(clock_svc, self._speed_mode.PAUSED, reason="SimPulse input pause")
            return {"ok": True, "wasPaused": was_paused, "savedSpeed": self._speed_to_int(saved)}
        except Exception:
            return {"ok": False}

    def restore_speed_after_input(self):
        with self._lock:
            if self._saved_speed is None:
                return {"ok": True, "restored": False}
            saved = self._saved_speed
            self._saved_speed = None
            if not self._in_ts4:
                clk = self._cached_snapshot.setdefault("clock", {"isPaused": False, "speed": 1})
                if saved != 0:
                    clk["speed"] = int(saved)
                    clk["isPaused"] = False
                else:
                    clk["speed"] = 0
                    clk["isPaused"] = True
                return {"ok": True, "restored": True, "speed": int(saved)}
        try:
            clock_svc = self._services.game_clock_service()
            if saved != self._speed_mode.PAUSED:
                self._set_ts4_clock_speed(clock_svc, saved, reason="SimPulse restore speed")
            return {"ok": True, "restored": True, "speed": self._speed_to_int(saved)}
        except Exception:
            return {"ok": False}

    def focus_camera_on_sim(self, sim_id=None):
        """Focuses the live TS4 3D camera smoothly onto a specific Sim (or the active Sim)."""
        if not self._in_ts4:
            return {"ok": True, "demo": True, "focused": str(sim_id or "active")}
        try:
            import camera
            client = self._services.client_manager().get_first_client()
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
