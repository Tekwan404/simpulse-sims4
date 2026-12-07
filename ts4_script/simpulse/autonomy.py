# -*- coding: utf-8 -*-
import random
import threading
import time
import uuid


FREQ_SECONDS = {
    "low": 180,
    "normal": 95,
    "high": 45,
}


class SimAutonomyEngine(object):
    """Drives autonomous Sim SMS, on-lot speech bubbles, incoming calls, and City Feed posts."""

    def __init__(self, store, bridge, backend):
        self.store = store
        self.bridge = bridge
        self.backend = backend
        self._last_tick = time.time()
        self._busy = False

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
            if kind == "auto":
                pool = ["sms", "feed_post", "sms", "call"]
                if on_lot:
                    pool.extend(["lot_bubble", "lot_bubble"])
                if len(on_lot) >= 2:
                    pool.extend(["npc_banter", "npc_banter"])
                chosen_kind = random.choice(pool)
            else:
                chosen_kind = kind

            if chosen_kind == "npc_banter":
                pair = on_lot[:2] if len(on_lot) >= 2 else contacts[:2]
                if len(pair) >= 2:
                    b_res = self.backend.post("/api/ai/npc_banter", {
                        "simA": pair[0],
                        "simB": pair[1],
                        "lotName": lot_name,
                        "gameTime": game_time,
                    }, timeout=20.0) if self.backend else None
                    bubbles = (b_res or {}).get("bubbles") or [
                        {"id": "b-" + uuid.uuid4().hex[:6], "simId": pair[0]["id"], "simName": pair[0]["name"], "text": "Отличный вечер сегодня, правда?"},
                        {"id": "b-" + uuid.uuid4().hex[:6], "simId": pair[1]["id"], "simName": pair[1]["name"], "text": "Согласен(на)! Люблю атмосферу этого района."},
                    ]
                    for b in bubbles:
                        b.setdefault("id", "b-" + uuid.uuid4().hex[:6])
                        self.store.push_event("autonomous_bubble", {"bubble": b})
                return

            if chosen_kind == "lot_bubble" and on_lot:
                actor = random.choice(on_lot)
            else:
                actor = random.choice(contacts[:8])

            res = None
            if self.backend is not None:
                res = self.backend.post("/api/ai/autonomous", {
                    "kind": chosen_kind,
                    "actorSim": actor,
                    "activeSim": active_sim,
                    "lotName": lot_name,
                    "gameTime": game_time,
                }, timeout=20.0)

            text = (res or {}).get("text") or self._local_fallback_text(chosen_kind, actor, lot_name)
            mode = (res or {}).get("mode", "fallback")

            if chosen_kind == "sms":
                self._deliver_autonomous_sms(actor, text, game_time, lot_name, mode)
            elif chosen_kind == "lot_bubble":
                self._deliver_autonomous_bubble(actor, text, game_time, lot_name, mode)
            elif chosen_kind == "call":
                self.store.push_event("incoming_call", {"caller": actor, "greeting": text, "mode": mode})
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

    def _local_fallback_text(self, kind, actor, lot_name):
        if kind == "sms":
            return random.choice([
                "Привет! Как проходит день? Думал(а) заглянуть в парк ближе к вечеру.",
                "Эй, ты сейчас свободен(на)? Есть отличная идея на выходные!",
                "Только что вспомнил(а) наш последний разговор — напиши, как освободишься!",
            ])
        if kind == "lot_bubble":
            return random.choice([
                "Какая сегодня отличная атмосфера здесь, правда?",
                "Кстати, я как раз хотел(а) с тобой кое-что обсудить!",
                "Надеюсь, день у тебя складывается отлично.",
            ])
        if kind == "call":
            return "Привет! Хотел(а) услышать твой голос — есть минутка поболтать?"
        return "Заглянул(а) сегодня в {} — вокруг столько всего интересного! #SimPulse #Город".format(lot_name)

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
            th["messages"].append({
                "id": "m-" + uuid.uuid4().hex[:8],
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
