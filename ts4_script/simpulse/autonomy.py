# -*- coding: utf-8 -*-
import random
import threading
import time
import uuid

from simpulse import ru_grammar


FREQ_SECONDS = {
    "low": 180,
    "normal": 95,
    "high": 45,
}

INCOMING_GLOBAL_COOLDOWN = {
    "low": 300,
    "normal": 180,
    "high": 90,
}

INCOMING_PER_SENDER_COOLDOWN = {
    "low": 900,
    "normal": 600,
    "high": 300,
}


class SimAutonomyEngine(object):
    """Drives autonomous Sim SMS, on-lot speech bubbles, incoming calls, and City Feed posts.

    Autonomous DMs and calls ONLY come from real TS4 acquaintances and enforce both
    a global incoming cooldown and a per-sender cooldown. Existing threads are always preserved.
    """

    def __init__(self, store, bridge, backend, main_thread_async=None):
        self.store = store
        self.bridge = bridge
        self.backend = backend
        self.main_thread_async = main_thread_async
        self._last_tick = time.time()
        self._busy = False

    def _get_incoming_cooldowns(self):
        settings = self.store.data.get("settings", {})
        freq = settings.get("autoReplyFreq", "normal")
        global_cd = int(settings.get("autonomyGlobalCooldownSec") or INCOMING_GLOBAL_COOLDOWN.get(freq, 180))
        sender_cd = int(settings.get("autonomyPerSenderCooldownSec") or INCOMING_PER_SENDER_COOLDOWN.get(freq, 600))
        # Scale by user frequency preference if they haven't customized raw seconds
        if global_cd == 180 and freq in INCOMING_GLOBAL_COOLDOWN:
            global_cd = INCOMING_GLOBAL_COOLDOWN[freq]
        if sender_cd == 600 and freq in INCOMING_PER_SENDER_COOLDOWN:
            sender_cd = INCOMING_PER_SENDER_COOLDOWN[freq]
        return max(15, global_cd), max(30, sender_cd)

    def _eligible_incoming_acquaintances(self, contacts, now=None, ignore_cooldowns=False):
        """Returns real TS4 acquaintances eligible to send an autonomous DM or call right now."""
        now_ts = float(now if now is not None else time.time())
        acquaintances = [c for c in (contacts or []) if c.get("isAcquaintance") is True]
        if not acquaintances:
            return []
        if ignore_cooldowns:
            return acquaintances
        global_cd, sender_cd = self._get_incoming_cooldowns()
        with self.store.lock:
            cd_state = self.store.data.setdefault("autonomyCooldowns", {"lastIncomingTs": 0, "bySender": {}})
            last_global = float(cd_state.get("lastIncomingTs") or 0)
            by_sender = dict(cd_state.get("bySender") or {})
        if last_global > 0 and (now_ts - last_global) < global_cd:
            return []
        ready = []
        for c in acquaintances:
            sid = str(c.get("id", ""))
            last_s = float(by_sender.get(sid) or 0)
            if last_s <= 0 or (now_ts - last_s) >= sender_cd:
                ready.append(c)
        return ready

    def _get_pair_conversation_history(self, actor, active_sim):
        """Returns (has_history, snippets) strictly for real past conversations between active_sim and actor."""
        sid = str((actor or {}).get("id", ""))
        if not sid:
            return False, []
        snippets = []
        with self.store.lock:
            # 1) Check DM thread with this specific Sim for real user<->Sim turns (ignore unanswered autonomous openers)
            th = (self.store.data.get("threads") or {}).get("dm_" + sid)
            if isinstance(th, dict):
                msgs = th.get("messages") or []
                has_user_msg = any(m.get("senderId") == "active" for m in msgs)
                if has_user_msg:
                    for m in msgs[-6:]:
                        if m.get("type") == "system_visit":
                            continue
                        txt = str(m.get("text") or "").strip()
                        if txt:
                            who = (active_sim or {}).get("firstName", "Игрок") if m.get("senderId") == "active" else (actor or {}).get("firstName", "Сим")
                            snippets.append("{}: {}".format(who, txt[:110]))
            # 2) Check real non-demo diary entries strictly for this Sim
            for d in (self.store.data.get("diary") or [])[:40]:
                if d.get("isDemo"):
                    continue
                sim_ids = [str(x) for x in (d.get("simIds") or [])]
                if sid not in sim_ids:
                    continue
                d_txt = str(d.get("text") or "").strip()
                if not d_txt or d_txt.startswith("(Автономн"):
                    continue
                rep_txt = str(d.get("replyText") or "").strip()
                line = "«{}» → «{}»".format(d_txt[:80], rep_txt[:80]) if rep_txt else "«{}»".format(d_txt[:100])
                if line not in snippets:
                    snippets.append(line)
                if len(snippets) >= 4:
                    break
        return (len(snippets) > 0), snippets[-4:]

    def _record_incoming_delivered(self, sim_id, now=None):
        now_ts = float(now if now is not None else time.time())
        sid = str(sim_id or "")
        with self.store.lock:
            cd_state = self.store.data.setdefault("autonomyCooldowns", {"lastIncomingTs": 0, "bySender": {}})
            cd_state["lastIncomingTs"] = now_ts
            by_sender = cd_state.setdefault("bySender", {})
            if sid:
                by_sender[sid] = now_ts
            self.store.save()

    def _notify_native(self, event_id, title, body, sim_id=None):
        fn = lambda: self.bridge.show_native_notification(event_id, title, body, sim_id=sim_id)
        if self.main_thread_async is not None:
            self.main_thread_async(fn)
        else:
            fn()

    def maybe_tick(self):
        settings = self.store.data.get("settings", {})
        if not settings.get("autoReplies", True):
            return
        snap = self.bridge.get_snapshot()
        if not snap.get("inLiveMode", True):
            return
        if snap.get("clock", {}).get("isPaused", False):
            return
        freq = settings.get("autoReplyFreq", "normal")
        interval = FREQ_SECONDS.get(freq, 95)
        now = time.time()
        if self._busy or (now - self._last_tick) < interval:
            return
        self._last_tick = now
        self.trigger_async(kind="auto")

    def trigger_async(self, kind="auto"):
        if self._busy:
            return False
        self._busy = True
        t = threading.Thread(target=self._run_event, args=(kind,), name="SimPulseAutonomy", daemon=True)
        t.start()
        return True

    def _run_event(self, kind):
        try:
            snap = self.bridge.get_snapshot()
            contacts = snap.get("contacts") or []
            if not contacts:
                return
            active_sim = snap.get("activeSim") or {"name": "Вы"}
            lot_name = snap.get("lot", {}).get("name", "Виллоу Крик")
            game_time = "{} {}".format(
                snap.get("clock", {}).get("dayShort", "Вс"),
                snap.get("clock", {}).get("timeStr", "12:00"),
            )

            on_lot = [c for c in contacts if c.get("onLot")]
            eligible_incoming = self._eligible_incoming_acquaintances(contacts, ignore_cooldowns=(kind != "auto"))

            if kind == "auto":
                pool = ["feed_post"]
                if eligible_incoming:
                    pool.extend(["sms", "sms", "call"])
                if on_lot:
                    pool.extend(["lot_bubble", "lot_bubble"])
                if len(on_lot) >= 2:
                    pool.extend(["npc_banter", "npc_banter"])
                chosen_kind = random.choice(pool)
            else:
                chosen_kind = kind

            if chosen_kind in ("sms", "call"):
                # Strictly enforce: ONLY real TS4 acquaintances may send autonomous DMs or calls!
                eligible = self._eligible_incoming_acquaintances(contacts, ignore_cooldowns=False)
                if not eligible:
                    return
                actor = random.choice(eligible[:8])
            elif chosen_kind == "npc_banter":
                pair = on_lot[:2] if len(on_lot) >= 2 else []
                if len(pair) >= 2:
                    b_res = self.backend.post("/api/ai/npc_banter", {
                        "simA": pair[0],
                        "simB": pair[1],
                        "lotName": lot_name,
                        "gameTime": game_time,
                    }, timeout=20.0) if self.backend else None
                    agree_txt = ru_grammar.pick(pair[1], "Согласен! Люблю атмосферу этого района.", "Согласна! Люблю атмосферу этого района.", "Точно! Люблю атмосферу этого района.")
                    bubbles = (b_res or {}).get("bubbles") or [
                        {"id": "b-" + uuid.uuid4().hex[:6], "simId": pair[0]["id"], "simName": pair[0]["name"], "text": "Отличный вечер сегодня, правда?"},
                        {"id": "b-" + uuid.uuid4().hex[:6], "simId": pair[1]["id"], "simName": pair[1]["name"], "text": agree_txt},
                    ]
                    for b in bubbles:
                        b.setdefault("id", "b-" + uuid.uuid4().hex[:6])
                        self.store.push_event("autonomous_bubble", {"bubble": b})
                return
            elif chosen_kind == "lot_bubble":
                if not on_lot:
                    return
                actor = random.choice(on_lot)
            else:
                # feed_post: prefer acquaintances, fall back to on-lot sims
                acquaintances_all = [c for c in contacts if c.get("isAcquaintance") is True]
                feed_pool = acquaintances_all or on_lot
                if not feed_pool:
                    return
                actor = random.choice(feed_pool[:8])

            has_history, pair_history = self._get_pair_conversation_history(actor, active_sim)
            res = None
            if self.backend is not None:
                res = self.backend.post("/api/ai/autonomous", {
                    "kind": chosen_kind,
                    "actorSim": actor,
                    "activeSim": active_sim,
                    "lotName": lot_name,
                    "gameTime": game_time,
                    "hasHistory": has_history,
                    "pairHistory": pair_history,
                }, timeout=20.0)

            text = (res or {}).get("text") or self._local_fallback_text(
                chosen_kind, actor, lot_name, active_sim=active_sim, has_history=has_history, pair_history=pair_history
            )
            mode = (res or {}).get("mode", "fallback")

            if chosen_kind == "sms":
                self._record_incoming_delivered(actor.get("id"))
                self._deliver_autonomous_sms(actor, text, game_time, lot_name, mode)
            elif chosen_kind == "lot_bubble":
                self._deliver_autonomous_bubble(actor, text, game_time, lot_name, mode)
            elif chosen_kind == "call":
                self._record_incoming_delivered(actor.get("id"))
                call_ev_id = "auto_call_" + uuid.uuid4().hex[:8]
                self.store.push_event("incoming_call", {"caller": actor, "greeting": text, "mode": mode, "eventId": call_ev_id})
                self._notify_native(call_ev_id, ru_grammar.sim_called(actor), text[:140], sim_id=actor.get("id"))
            elif chosen_kind == "feed_post":
                # If backend didn't already create the post, save locally
                if not (res and res.get("post")):
                    self.store.create_social_post(actor.get("name", "Сим"), lot_name, text)
                self.store.push_event("toast", {
                    "title": "Новая запись в ленте · {}".format(actor.get("name", "Сим")),
                    "body": text[:110],
                })
        except Exception:
            pass
        finally:
            self._busy = False

    def _local_fallback_text(self, kind, actor, lot_name, active_sim=None, has_history=False, pair_history=None):
        g = ru_grammar.resolve_gender(actor)
        ag = ru_grammar.resolve_gender(active_sim)
        if kind == "sms":
            # Never fabricate memories of past conversations when no history exists between this pair!
            greetings = [
                ru_grammar.pick(g, "Привет! Как проходит день? Думал заглянуть в парк ближе к вечеру.", "Привет! Как проходит день? Думала заглянуть в парк ближе к вечеру.", "Привет! Как проходит день? Есть идея заглянуть в парк ближе к вечеру."),
                ru_grammar.pick(ag, "Привет! Как настроение сегодня? Ты сейчас свободен?", "Привет! Как настроение сегодня? Ты сейчас свободна?", "Привет! Как настроение сегодня? Есть минутка поболтать?"),
                "Привет! Хорошего дня! Напиши, если захочешь поболтать.",
            ]
            if has_history and pair_history:
                greetings.append(
                    ru_grammar.pick(g, "Привет! Рад, что мы на связи — как у тебя дела?", "Привет! Рада, что мы на связи — как у тебя дела?", "Привет! Как у тебя дела после нашей прошлой беседы?")
                )
            return random.choice(greetings)
        if kind == "lot_bubble":
            return random.choice([
                "Какая сегодня отличная атмосфера здесь, правда?",
                ru_grammar.pick(g, "Кстати, я как раз хотел с тобой кое-что обсудить!", "Кстати, я как раз хотела с тобой кое-что обсудить!", "Кстати, есть кое-что интересное, что стоит обсудить!"),
                "Надеюсь, день у тебя складывается отлично.",
            ])
        if kind == "call":
            return ru_grammar.pick(
                g,
                "Привет! Хотел услышать твой голос — есть минутка поболтать?",
                "Привет! Хотела услышать твой голос — есть минутка поболтать?",
                "Привет! Есть минутка поболтать по телефону?",
            )
        return ru_grammar.pick(
            g,
            "Заглянул сегодня в {} — вокруг столько всего интересного! #SimPulse #Город".format(lot_name),
            "Заглянула сегодня в {} — вокруг столько всего интересного! #SimPulse #Город".format(lot_name),
            "Сегодня в {} вокруг столько всего интересного! #SimPulse #Город".format(lot_name),
        )

    def _deliver_autonomous_sms(self, actor, text, game_time, lot_name, mode):
        now = int(time.time())
        tid = "dm_" + str(actor.get("id", "sim"))
        with self.store.lock:
            th = self.store.data["threads"].get(tid)
            if not th:
                th = {
                    "id": tid,
                    "title": actor.get("name", "Сим"),
                    "isGroup": False,
                    "participants": [actor],
                    "unread": 0,
                    "messages": [],
                }
                self.store.data["threads"][tid] = th
            msg_id = "m-" + uuid.uuid4().hex[:8]
            th["messages"].append({
                "id": msg_id,
                "senderId": str(actor.get("id", "sim")),
                "senderName": actor.get("name", "Сим"),
                "text": text,
                "timeLabel": game_time,
                "ts": now,
                "status": "received",
                "mode": mode,
                "autonomous": True,
            })
            th["unread"] = int(th.get("unread", 0)) + 1
            self.store.data["diary"].insert(0, {
                "id": "d-" + uuid.uuid4().hex[:8],
                "simIds": [str(actor.get("id", ""))],
                "simNames": [actor.get("name", "Сим")],
                "source": "phone",
                "text": "(Автономное сообщение от {})".format(actor.get("name", "Сима")),
                "replyText": text,
                "replyAuthor": actor.get("name", "Сим"),
                "timestamp": now,
                "gameTime": game_time,
                "lotName": lot_name,
                "mood": actor.get("mood", "Общение"),
                "mode": mode,
                "isDemo": False,
            })
            self.store.save()
        self.store.push_event("autonomous_sms", {
            "threadId": tid,
            "senderName": actor.get("name", "Сим"),
            "text": text,
        })
        self._notify_native("auto_sms_" + msg_id, ru_grammar.sim_wrote(actor), text[:150], sim_id=actor.get("id"))

    def _deliver_autonomous_bubble(self, actor, text, game_time, lot_name, mode):
        now = int(time.time())
        bubble = {
            "id": "b-" + uuid.uuid4().hex[:8],
            "simId": str(actor.get("id", "sim")),
            "simName": actor.get("name", "Сим"),
            "text": text,
            "mode": mode,
            "autonomous": True,
            "createdAt": time.time(),
        }
        with self.store.lock:
            self.store.data["diary"].insert(0, {
                "id": "d-" + uuid.uuid4().hex[:8],
                "simIds": [str(actor.get("id", ""))],
                "simNames": [actor.get("name", "Сим")],
                "source": "lot",
                "text": "(Автономная реплика на участке)",
                "replyText": text,
                "replyAuthor": actor.get("name", "Сим"),
                "timestamp": now,
                "gameTime": game_time,
                "lotName": lot_name,
                "mood": actor.get("mood", "Живой разговор"),
                "mode": mode,
                "isDemo": False,
            })
            self.store.save()
        self.store.push_event("autonomous_bubble", {"bubble": bubble})
        self._notify_native("auto_bubble_" + bubble["id"], ru_grammar.sim_said(actor), text[:150], sim_id=actor.get("id"))
