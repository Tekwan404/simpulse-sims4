# -*- coding: utf-8 -*-
"""Schedule visits on the game thread and confirm a Sim actually arrived."""
import time
from simpulse import ru_grammar


class GameVisitsMixin(object):
    def set_visit_status_callback(self, cb):
        self._visit_status_callback = cb

    def _is_sim_on_active_lot(self, sim_info):
        """Returns True ONLY when the Sim has a live instance actually standing on the active lot."""
        if sim_info is None:
            return False
        try:
            sim = sim_info.get_sim_instance() if hasattr(sim_info, "get_sim_instance") else None
            if sim is None:
                return False
            if hasattr(sim, "is_on_active_lot"):
                flag = sim.is_on_active_lot
                return bool(flag() if callable(flag) else flag)
        except Exception:
            return False
        return False

    def _current_game_total_minutes(self, snap=None):
        """Returns exact TS4 absolute game minutes when available, else falls back to snapshot clock."""
        if self._in_ts4:
            try:
                return int(self._services.game_clock_service().now().absolute_minutes())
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

    def _visit_context_matches(self, visit):
        """Check the active household/lot now, including visits resumed after a restart."""
        if not self._in_ts4:
            return self.store.slot_id == "fixture"
        try:
            zone = self._services.current_zone()
            host = self._services.client_manager().get_first_client().active_sim_info
            current = str(getattr(zone, "id", "") or "")
            if not current or str(getattr(host, "sim_id", "") or "") != str(visit.get("hostSimId") or ""):
                return False
            if (visit.get("destinationType") or "home") == "home":
                hh = getattr(host, "household", None)
                home = getattr(hh, "home_zone_id", None)
                return bool(home and current == str(home))
            return bool(visit.get("zoneId") and current == str(visit["zoneId"]))
        except Exception:
            return False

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

        if not self._visit_context_matches(visit):
            on_failed("хозяин или место встречи изменились.", "host_away")
            return {"ok": False, "reasonCode": "host_away"}
        if not self._in_ts4:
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
            zone = self._services.current_zone()
            client = self._services.client_manager().get_first_client()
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
            recipient = self._services.sim_info_manager().get(int(sid))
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
            manager = self._services.get_zone_situation_manager()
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
                if not self._visit_context_matches(visit) or self._services.current_zone() is not zone:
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
        if self._in_ts4 and not force_immediate and (now - self._last_visit_poll) < 0.8:
            return
        self._last_visit_poll = now
        try:
            snap = self._cached_snapshot or {}
            clk = snap.get("clock") or {}
            is_paused = bool(clk.get("isPaused"))
            cur_total = self._current_game_total_minutes(snap)
            game_time_str = "{} {}".format(clk.get("dayShort", "Вс"), clk.get("timeStr", "12:00"))
            lot_info = snap.get("lot") or {}
            is_home_lot = bool(lot_info.get("isHomeLot", False))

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
                    if self._in_ts4 and (not v.get("hostSimId") or str(v["hostSimId"]) != str((snap.get("activeSim") or {}).get("id"))
                                   or (v.get("destinationType") == "current_lot" and
                                       (not v.get("zoneId") or str(v["zoneId"]) != str(lot_info.get("currentZoneId"))))):
                        if cur_total >= target_total + 45:
                            _mark_failed("хозяин или место встречи изменились.", "host_away")
                        continue
                    # For home visits, ensure active Sim is on the home lot before launching situation
                    if self._in_ts4 and v.get("destinationType") == "home" and not is_home_lot:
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
                    if self._in_ts4:
                        if not self._visit_context_matches(v):
                            _mark_failed("хозяин или место встречи изменились.", "host_away")
                            continue
                        try:
                            si = self._services.sim_info_manager().get(int(sid)) if sid.isdigit() else None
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
