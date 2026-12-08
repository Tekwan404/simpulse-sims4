# -*- coding: utf-8 -*-
import json
import os
import random
import re
import threading
import time
import uuid


from simpulse.paths import get_ts4_docs_dir
from simpulse import ru_grammar


def _default_data_dir():
    try:
        data_dir = os.path.join(get_ts4_docs_dir(), "SimPulseData")
        os.makedirs(data_dir, exist_ok=True)
        return data_dir
    except Exception:
        fallback = os.path.join(os.path.expanduser("~"), ".simpulse_data")
        os.makedirs(fallback, exist_ok=True)
        return fallback


DEFAULT_SETTINGS = {
    "animations": True,
    "bubbleSize": "medium",       # small | medium | large
    "bubbleDuration": 7,          # seconds
    "textSpeed": 1.0,             # 0.5 .. 2.0
    "bubbleOpacity": 0.94,        # 0.6 .. 1.0
    "topNotifications": True,
    "autoReplies": True,
    "autoReplyFreq": "normal",    # low | normal | high
    "autonomyGlobalCooldownSec": 180,
    "autonomyPerSenderCooldownSec": 600,
    "replyHints": True,
    "groupTalks": True,
    "phoneTheme": "midnight",     # midnight | aurora | sunset | slate
    "phoneCase": "titanium",      # titanium | obsidian | sage | cobalt
    "soundEnabled": True,
    "ringtone": "Сумеречный перезвон",
    "msgTone": "Мягкий импульс",
    "openMode": "hud_button",
    "useNativeSimMenu": False,
    "appNotifications": {
        "messages": True,
        "feed": True,
        "bank": True,
        "timers": True,
        "rooms": False,
    },
    "voiceEnabled": False,
    "voiceVolume": 75,
    "selectedVoice": "Алиса · Тёплый альт",
    "language": "ru",
    "backendUrl": "http://127.0.0.1:41938",
    "bankLiveMode": True,
    "wickedWhimsEnabled": False,
}


class SimPulseStore(object):
    def __init__(self, data_dir=None):
        self.lock = threading.RLock()
        self.data_dir = data_dir or _default_data_dir()
        self.state_path = os.path.join(self.data_dir, "state.json")
        self.data = self._load_or_init()
        self.pending_events = []
        self.active_bubbles = []

    def _initial_data(self):
        return {
            "settings": dict(DEFAULT_SETTINGS),
            "threads": {},
            "diary": [
                {
                    "id": "demo-diary-1",
                    "simIds": ["demo_elena"],
                    "simNames": ["Елена Соколова"],
                    "source": "phone",
                    "text": "Заглянешь вечером на набережную? Погода сегодня отличная.",
                    "replyText": "Обязательно! Возьму кофе по дороге и напишу, когда буду рядом.",
                    "timestamp": int(time.time()) - 7200,
                    "gameTime": "Вс 16:40",
                    "lotName": "Виллоу Крик · Набережная",
                    "mood": "Вдохновение",
                    "isDemo": True,
                },
                {
                    "id": "demo-diary-2",
                    "simIds": ["demo_mark"],
                    "simNames": ["Марк Громов"],
                    "source": "lot",
                    "text": "Мы обсудили ремонт террасы и договорились собраться в пятницу.",
                    "replyText": "Отличная идея — как раз привезу новые фонари для двора.",
                    "timestamp": int(time.time()) - 3600,
                    "gameTime": "Вс 18:15",
                    "lotName": "Домашний участок",
                    "mood": "Счастье",
                    "isDemo": True,
                },
            ],
            "photos": [],
            "notes": {
                "world": "Город живёт спокойным ритмом: соседи часто собираются у парка, а по вечерам в центре зажигаются тёплые гирлянды.",
                "lot": "Уютный дом с просторной гостиной и террасой. Хорошее место для вечерних разговоров.",
                "household": "Семья строит новые знакомства, развивает навыки и сохраняет важные моменты в дневнике SimPulse.",
            },
            "bios": {},
            "rooms": [
                {
                    "id": "room-demo-1",
                    "name": "Вечерний Виллоу Крик",
                    "host": "Елена Соколова",
                    "members": ["Елена Соколова", "Марк Громов"],
                    "status": "Открыта · Демо",
                    "topic": "Совместная прогулка и обсуждение планов",
                }
            ],
            "timers": [
                {
                    "id": "timer-demo-1",
                    "title": "Позвонить соседу",
                    "minutes": 15,
                    "remainingSec": 900,
                    "active": True,
                    "notifyText": "Пора проверить сообщения и ответить другу.",
                }
            ],
            "socialPosts": [
                {
                    "id": "post-demo-1",
                    "tab": "for_you",
                    "author": "Елена Соколова",
                    "handle": "@elena.willow",
                    "time": "12 мин назад",
                    "lot": "Виллоу Крик",
                    "text": "В парке сегодня невероятный закат. Кто-нибудь хочет пересечься на чашку кофе?",
                    "likes": 24,
                    "liked": False,
                    "comments": [
                        {"author": "Марк Громов", "text": "Уже иду! Возьми столик у фонтана."},
                    ],
                    "hasImage": True,
                    "palette": ["#1a2a6c", "#b21f1f", "#fdbb2d"],
                    "isDemo": True,
                },
                {
                    "id": "post-demo-2",
                    "tab": "friends",
                    "author": "Марк Громов",
                    "handle": "@mark.builds",
                    "time": "1 ч назад",
                    "lot": "Домашний участок",
                    "text": "Наконец-то закончил освещение на веранде. Вечером смотрится как открытка.",
                    "likes": 18,
                    "liked": True,
                    "comments": [],
                    "hasImage": False,
                    "isDemo": True,
                },
                {
                    "id": "post-demo-3",
                    "tab": "other_worlds",
                    "author": "Алиса Ветрова",
                    "handle": "@alisa.sanmyshuno",
                    "time": "3 ч назад",
                    "lot": "Сан Мишуно · Рынок специй",
                    "text": "На фестивале специй сегодня особенно шумно и вкусно. Рекомендую заглянуть!",
                    "likes": 61,
                    "liked": False,
                    "comments": [
                        {"author": "Елена Соколова", "text": "Сохраняю в планы на выходные!"},
                    ],
                    "hasImage": True,
                    "palette": ["#0f2027", "#203a43", "#2c5364"],
                    "isDemo": True,
                },
            ],
            "bank": {
                "transactions": [],
                "processedKeys": [],
            },
            "autonomyCooldowns": {
                "lastIncomingTs": 0,
                "bySender": {},
            },
            "scheduledVisits": [],
        }

    def _load_or_init(self):
        if os.path.isfile(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                base = self._initial_data()
                # Ensure all top-level keys exist
                for k, v in base.items():
                    if k not in loaded:
                        loaded[k] = v
                for k, v in DEFAULT_SETTINGS.items():
                    if k not in loaded["settings"]:
                        loaded["settings"][k] = v
                # Clean legacy demo bank transactions, demo balance, and fake loans
                bank = loaded.get("bank")
                if not isinstance(bank, dict):
                    bank = {"transactions": [], "processedKeys": []}
                bank["transactions"] = [
                    tx for tx in (bank.get("transactions") or [])
                    if not tx.get("isDemo") and "(Демо)" not in str(tx.get("title", ""))
                ]
                bank.pop("balance", None)
                bank.pop("loans", None)
                if not isinstance(bank.get("processedKeys"), list):
                    bank["processedKeys"] = []
                loaded["bank"] = bank
                # Clean legacy fake SVG demo photos
                if isinstance(loaded.get("photos"), list):
                    loaded["photos"] = [p for p in loaded["photos"] if not p.get("isDemo")]
                if not isinstance(loaded.get("autonomyCooldowns"), dict):
                    loaded["autonomyCooldowns"] = {"lastIncomingTs": 0, "bySender": {}}
                if not isinstance(loaded.get("scheduledVisits"), list):
                    loaded["scheduledVisits"] = []
                return loaded
            except Exception:
                pass
        return self._initial_data()

    def save(self):
        with self.lock:
            try:
                os.makedirs(self.data_dir, exist_ok=True)
                tmp = self.state_path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=2)
                if os.path.exists(self.state_path):
                    os.replace(tmp, self.state_path)
                else:
                    os.rename(tmp, self.state_path)
            except Exception:
                pass

    def push_event(self, event_type, payload):
        with self.lock:
            self.pending_events.append({
                "id": uuid.uuid4().hex[:10],
                "type": event_type,
                "payload": payload,
                "ts": time.time(),
            })
            if len(self.pending_events) > 40:
                self.pending_events = self.pending_events[-40:]

    def pop_events(self):
        with self.lock:
            ev = list(self.pending_events)
            self.pending_events = []
            return ev

    def update_settings(self, patch):
        with self.lock:
            for k, v in patch.items():
                if k == "appNotifications" and isinstance(v, dict):
                    self.data["settings"].setdefault("appNotifications", {}).update(v)
                else:
                    self.data["settings"][k] = v
            self.save()
            return dict(self.data["settings"])

    def _extract_mentioned_time(self, text):
        low = str(text or "").lower()
        m_hm = re.search(r"(?:^|[\s,(])(?:в|к|на|около|до|at)?\s*(\d{1,2})\s*[:.]\s*(\d{2})(?:\b|$)", low)
        if m_hm:
            h, mi = int(m_hm.group(1)), int(m_hm.group(2))
            if 0 <= h <= 23 and 0 <= mi <= 59:
                return "{:02d}:{:02d}".format(h, mi)
        m_h = re.search(r"(?:^|[\s,(])(?:в|к|на|около)\s*(\d{1,2})\s*(?:час\w*|ч\b)?(?:\s*(утра|дня|вечера|ночи))?(?:\b|$)", low)
        if m_h:
            h = int(m_h.group(1))
            p = (m_h.group(2) or "").strip()
            if 0 <= h <= 23:
                if (p == "вечера" and 1 <= h <= 11) or (p == "дня" and 1 <= h <= 6):
                    h += 12
                elif p == "ночи" and h == 12:
                    h = 0
                return "{:02d}:00".format(h)
        if "вечером" in low:
            return "вечером"
        if "утром" in low:
            return "утром"
        if "днём" in low or "днем" in low:
            return "днём"
        if "завтра" in low:
            return "завтра"
        return ""

    def _pick_non_repeating(self, options, recent_replies=None, seed_str=""):
        recent_norm = set(str(r or "").strip().lower() for r in (recent_replies or []))
        fresh = [opt for opt in options if str(opt).strip().lower() not in recent_norm]
        pool = fresh if fresh else options
        h = 0
        s = str(seed_str or "") + "|" + str(len(recent_replies or []))
        for ch in s:
            h = ((h * 31) + ord(ch)) & 0x7FFFFFFF
        return pool[h % len(pool)]

    def get_pair_history(self, sim_id, limit=10):
        """Returns recent chronological dialogue strictly for one Sim (non-demo, excluding system cards)."""
        sid = str(sim_id or "").strip()
        if not sid:
            return []
        out = []
        with self.lock:
            dm_th = self.data.get("threads", {}).get("dm_" + sid)
            if isinstance(dm_th, dict):
                for m in (dm_th.get("messages") or []):
                    if not isinstance(m, dict):
                        continue
                    if m.get("senderId") == "system" or m.get("type") == "system_visit":
                        continue
                    txt = str(m.get("text") or "").strip()
                    if not txt:
                        continue
                    out.append({
                        "senderId": "active" if m.get("senderId") == "active" else sid,
                        "senderName": m.get("senderName") or "",
                        "text": txt,
                        "ts": int(m.get("ts") or 0),
                    })
            for d in (self.data.get("diary") or []):
                if not isinstance(d, dict) or d.get("isDemo"):
                    continue
                if d.get("source") != "lot":
                    continue
                sids = [str(x) for x in (d.get("simIds") or [])]
                if sid not in sids:
                    continue
                u_txt = str(d.get("text") or "").strip()
                r_txt = str(d.get("replyText") or "").strip()
                if not u_txt or u_txt.startswith("(Автономн"):
                    continue
                ts = int(d.get("timestamp") or 0)
                out.append({"senderId": "active", "senderName": "Игрок", "text": u_txt, "ts": ts})
                if r_txt:
                    out.append({"senderId": sid, "senderName": d.get("replyAuthor") or "", "text": r_txt, "ts": ts + 1})
        out.sort(key=lambda x: x.get("ts", 0))
        return out[-limit:]

    def get_recent_sim_replies(self, sim_id, limit=6):
        hist = self.get_pair_history(sim_id, limit=limit * 2)
        return [m["text"] for m in hist if m.get("senderId") != "active"][-limit:]

    def _generate_local_reply(self, sim_name, text, context="phone", mood="", gender=None, active_gender=None, scheduled_visits=None, recent_replies=None, conversation_state=None, location_context=None, action_outcome=None):
        raw = str(text or "").strip()
        low = raw.lower()
        g = ru_grammar.resolve_gender(gender)
        ag = ru_grammar.resolve_gender(active_gender)
        active_visits = list(scheduled_visits or [])
        conv = conversation_state or {}
        loc = location_context or {}
        act_out = action_outcome or None
        is_hurt = bool(conv.get("isHostileOrHurt")) or any(k in str(mood or "").lower() for k in ("сердит", "злост", "ярост"))
        seed = "{}:{}".format(sim_name or "", raw)

        # 0) Hurtful/hostile state or refused physical action overrides cheerful templates
        if (act_out and act_out.get("refused")) or (is_hurt and re.search(r"обним|обнят|объяти|поцелу|флирт|люблю|милая|милый", low)):
            opts = [
                "Сейчас совсем не время для объятий — мне всё ещё неприятно после нашего разговора. Давай сначала спокойно разберёмся.",
                "Отстранись, пожалуйста. После такого разговора мне сначала хочется услышать нормальные извинения.",
            ]
            return self._pick_non_repeating(opts, recent_replies, seed)
        if act_out and not act_out.get("confirmed") and act_out.get("action"):
            return "Сейчас не получилось это сделать — давай чуть позже, когда будет удобнее."
        if is_hurt and not re.search(r"извини|прости", low):
            opts = [
                ru_grammar.pick(g, "Я всё ещё обижен. Если хочешь нормально поговорить — начни с извинений.", "Я всё ещё обижена. Если хочешь нормально поговорить — начни с извинений.", "Мне всё ещё неприятно после этого разговора."),
                "У меня сейчас нет настроения делать вид, что ничего не случилось.",
            ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 0b) Spatial awareness: bathroom + cake/cooking -> suggest heading to kitchen
        if loc.get("roomKnown") and "ванн" in str(loc.get("room") or "").lower() and not loc.get("activeIsCooking") and not loc.get("targetIsCooking") and re.search(r"торт|испеч|готов|кухн|пирог", low):
            return "Про торт я помню! Только мы сейчас в ванной — давай сначала перейдём на кухню, и там уже начнём готовить."

        # 1) Active scheduled visit follow-up
        if active_visits and re.search(r"жду|скоро|прид[её]ш|во\s+сколько|не\s+забуд|готов|где\s+ты|выходиш", low):
            v = active_visits[0]
            if v.get("status") == "arrived":
                return "Я уже на месте, прямо на участке! Давай пообщаемся."
            return "Уже собираюсь! Как и договорились — буду {} ({}).".format(
                v.get("displayWhen") or "скоро",
                v.get("locationLabel") or "у тебя дома",
            )

        # 2) Visit / home invitation (checked BEFORE greetings so "Привет, приходи домой к 17:00" accepts!)
        if re.search(r"приход\w*|заход\w*|заглян\w*|приезжа\w*|приед\w*|в\s+гост\w*|ко\s+мне|к\s+себе|домой|приглаш\w*|на\s+чай|на\s+кофе|на\s+ужин", low):
            when = self._extract_mentioned_time(raw)
            is_home = bool(re.search(r"домой|ко\s+мне|к\s+себе|у\s+меня|в\s+гост", low))
            place_part = " к тебе домой" if is_home else ""
            time_part = (" к " + when) if (when and any(c.isdigit() for c in when)) else ((" " + when) if when else "")
            opts = [
                "С удовольствием! Обязательно приду{}{}, договорились.".format(place_part, time_part),
                ru_grammar.pick(
                    g,
                    "Отличная идея — я согласен! Буду{}{}.".format(place_part, time_part),
                    "Отличная идея — я согласна! Буду{}{}.".format(place_part, time_part),
                    "Отличная идея! Буду{}{}.".format(place_part, time_part),
                ),
            ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 3) Farewell
        if re.search(r"пока\b|до\s+встречи|увидимся|спокойной\s+ночи|мне\s+пора|до\s+завтра|прощай", low):
            opts = [
                "До скорого! Напиши, когда снова будет свободная минутка.",
                "Береги себя! Увидимся совсем скоро.",
                ru_grammar.pick(g, "Пока! Рад был пообщаться.", "Пока! Рада была пообщаться.", "Пока! Хорошо пообщались."),
            ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 4) Gratitude / apology
        if re.search(r"спасибо|благодар|извини|прости", low):
            if re.search(r"извини|прости", low):
                opts = [
                    "Всё в порядке, не переживай! Главное, что мы разобрались.",
                    "Ничего страшного, я не обижаюсь.",
                ]
            else:
                opts = [
                    ru_grammar.pick(g, "Всегда пожалуйста! Рад помочь.", "Всегда пожалуйста! Рада помочь.", "Всегда пожалуйста!"),
                    "Не за что! Обращайся в любое время.",
                ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 5) Romance / compliment
        if re.search(r"люблю|нравишься|красив|очароват|скучал|поцелу|свидан|обнят|милый|милая|прекрасн|потрясающ|отлично\s+выглядиш|хорошо\s+выглядиш|восхит", low):
            opts = [
                ru_grammar.pick(ag, "Ты меня прямо смутил… мне очень приятно это слышать!", "Ты меня прямо смутила… мне очень приятно это слышать!", "Как приятно это слышать!"),
                "Умеешь же подобрать слова… от этого сразу становится теплее на душе.",
                "Мне тоже очень хорошо рядом с тобой. Давай не терять этот момент.",
            ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 6) Conflict / negative emotion / tired
        if re.search(r"злюсь|бесит|раздраж|грустн|устал|плохо|надоел|отстань|проблем|поссорил|обид|скучно|болит|тяжело|ужас", low):
            if re.search(r"надоел|отстань|бесит|поссорил", low):
                opts = [
                    "Эй, давай не будем ругаться сгоряча. Расскажи спокойно, что не так.",
                    "Понимаю, что ты на взводе, но мне тоже неприятно это слышать.",
                ]
            else:
                opts = [
                    "Сочувствую… расскажи, что именно случилось, я выслушаю.",
                    "Похоже, день выдался непростой. Может, немного передохнём и отвлечёмся?",
                    "Мне жаль, что так вышло. Хочешь, подумаем вместе, как всё исправить?",
                ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 7) Activities / food / hobbies / work / plans
        if re.search(r"работ|карьер|уч[её]б|готов|еда|ужин|обед|завтрак|кофе|чай|фильм|кино|музык|игр|гулят|парк|вечер|выходн|планы|пойд[её]м|погул", low):
            opts = [
                "Звучит здорово! Мне нравится такой настрой — расскажи, как ты это себе представляешь.",
                ru_grammar.pick(g, "Отличная тема! Я как раз недавно об этом задумывался — давай обсудим детали.", "Отличная тема! Я как раз недавно об этом задумывалась — давай обсудим детали.", "Отличная тема! Давай обсудим детали."),
                "Поддерживаю! Если всё правильно спланировать, получится отличный день.",
            ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 8) Questions
        if "?" in low or re.search(r"^(как|что|где|куда|когда|почему|зачем|кто)\b", low):
            if re.search(r"как\s+дела|как\s+настроен|что\s+нового|как\s+ты(?:\s*[?!.]|$|\s+(?:себя|там|пожива|вообще))", low):
                opts = [
                    "В целом всё идёт своим чередом, а у тебя что нового?",
                    "Неплохо! Как раз было бы здорово услышать, чем ты сегодня занимаешься.",
                ]
            elif re.search(r"что\s+делаеш|чем\s+занят|где\s+ты", low):
                opts = [
                    "Занимаюсь своими делами, но на разговор время нашлось. А у тебя какие планы?",
                    "Наконец-то выкроил свободную минутку поболтать. Ты чем сейчас занят?",
                ]
            else:
                opts = [
                    "Интересный вопрос! Мне кажется, здесь стоит прислушаться к интуиции — а ты как думаешь?",
                    ru_grammar.pick(g, "Если честно, я как раз об этом думал. А ты как считаешь?", "Если честно, я как раз об этом думала. А ты как считаешь?", "Если честно, эта мысль мне очень близка. А ты как считаешь?"),
                    "Сложно сказать сразу, но звучит интригующе. Расскажи, почему ты об этом задумался?",
                ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 9) Pure greeting (ONLY if none of the specific intents matched)
        if re.search(r"привет|здравств|хай|добрый|доброе\s+утро|добрый\s+вечер", low):
            if context == "lot":
                opts = [
                    ru_grammar.pick(g, "Привет! Рад наконец поболтать с тобой вживую.", "Привет! Рада наконец поболтать с тобой вживую.", "Привет! Здорово наконец поболтать вживую."),
                    "Привет! Как раз вовремя — чем сегодня занимаешься?",
                ]
            else:
                opts = [
                    ru_grammar.pick(g, "Привет! Рад тебя слышать. Как проходит твой день?", "Привет! Рада тебя слышать. Как проходит твой день?", "Привет! Как проходит твой день?"),
                    "Привет! Что нового сегодня происходит?",
                ]
            return self._pick_non_repeating(opts, recent_replies, seed)

        # 10) General varied statements (never a single repeating cliché)
        if context == "lot":
            opts = [
                "Любопытный взгляд! Расскажи чуть подробнее, что тебя на эту мысль натолкнуло.",
                ru_grammar.pick(g, "Понимаю, о чём ты. Я и сам недавно ловил себя на похожем ощущении.", "Понимаю, о чём ты. Я и сама недавно ловила себя на похожем ощущении.", "Понимаю, о чём ты — в этом точно есть смысл."),
                "Ого, неожиданный поворот! И что ты планируешь делать дальше?",
                "Интересно звучит. Давай обсудим это подробнее, пока есть время.",
                "Хм, в твоих словах есть резон. Мне даже захотелось взглянуть на это с другой стороны.",
            ]
        else:
            opts = [
                ru_grammar.pick(g, "Понял тебя! Расскажи подробнее, как всё продвигается.", "Поняла тебя! Расскажи подробнее, как всё продвигается.", "Интересно! Расскажи подробнее, как всё продвигается."),
                "Ничего себе! Напиши потом, чем всё обернётся.",
                "Звучит любопытно — обязательно обсудим это подробнее при встрече.",
                "Хорошая мысль! Мне нравится, как ты смотришь на вещи.",
            ]
        return self._pick_non_repeating(opts, recent_replies, seed)

    def send_chat_message(self, thread_id, participants, title, is_group, text, active_sim_name, game_time, lot_name, invite_card=None, attachment=None, simulate_error=False, ai_reply=None, ai_replies=None, active_sim_gender=None):
        with self.lock:
            if simulate_error:
                return {"ok": False, "error": "Тестовая ошибка отправки. Текст сохранён — нажмите «Повторить»."}

            now = int(time.time())
            th = self.data["threads"].get(thread_id)
            if not th:
                th = {
                    "id": thread_id,
                    "title": title,
                    "isGroup": bool(is_group),
                    "participants": participants,
                    "unread": 0,
                    "messages": [],
                }
                self.data["threads"][thread_id] = th

            user_msg = {
                "id": "m-" + uuid.uuid4().hex[:8],
                "senderId": "active",
                "senderName": active_sim_name or "Вы",
                "text": text,
                "timeLabel": game_time or time.strftime("%H:%M"),
                "ts": now,
                "status": "sent",
                "inviteCard": invite_card,
                "attachment": attachment,
            }
            th["messages"].append(user_msg)

            # Generate 1 or chained 2+ replies (for group threads!)
            replies = []
            incoming_list = ai_replies if (ai_replies and len(ai_replies) > 0) else ([ai_reply] if ai_reply else [])
            if not incoming_list and participants:
                responder = participants[0] if not is_group else random.choice(participants)
                r_sid = str(responder.get("id", ""))
                prev_reps = [m.get("text", "") for m in th.get("messages", []) if m.get("senderId") not in ("active", "system") and m.get("type") != "system_visit"][-6:]
                sched_v = [dict(v) for v in self.data.get("scheduledVisits", []) if v.get("status") in ("scheduled", "summoning", "arrived") and str(v.get("simId", "")) == r_sid]
                incoming_list = [{
                    "responder": responder,
                    "text": self._generate_local_reply(
                        responder.get("name", "Собеседник"), text, context="phone",
                        gender=responder.get("gender"), active_gender=active_sim_gender,
                        scheduled_visits=sched_v, recent_replies=prev_reps,
                    ),
                    "mode": "fallback",
                }]

            for idx, item in enumerate(incoming_list):
                responder = (item or {}).get("responder") or (participants[0] if participants else {"id": "demo", "name": "Собеседник"})
                r_name = responder.get("name", "Собеседник")
                r_id = str(responder.get("id", "demo"))
                prev_reps = [m.get("text", "") for m in th.get("messages", []) if m.get("senderId") not in ("active", "system") and m.get("type") != "system_visit"][-6:]
                sched_v = [dict(v) for v in self.data.get("scheduledVisits", []) if v.get("status") in ("scheduled", "summoning", "arrived") and str(v.get("simId", "")) == r_id]
                reply_text = (item or {}).get("text") or self._generate_local_reply(
                    r_name, text, context="phone", gender=responder.get("gender"),
                    active_gender=active_sim_gender, scheduled_visits=sched_v, recent_replies=prev_reps,
                )
                reply_mode = (item or {}).get("mode", "fallback")
                promise_txt = (item or {}).get("promise", "")
                reply_msg = {
                    "id": "m-" + uuid.uuid4().hex[:8],
                    "senderId": r_id,
                    "senderName": r_name,
                    "text": reply_text,
                    "timeLabel": game_time or time.strftime("%H:%M"),
                    "ts": now + 1 + idx,
                    "status": "received",
                    "mode": reply_mode,
                    "friendshipDelta": (item or {}).get("friendshipDelta", 0),
                    "romanceDelta": (item or {}).get("romanceDelta", 0),
                    "newFact": (item or {}).get("newFact", ""),
                    "promise": promise_txt,
                    "followUps": (item or {}).get("followUps", []),
                }
                th["messages"].append(reply_msg)
                replies.append(reply_msg)

                if promise_txt:
                    self.create_timer("Обещание ({}): {}".format(r_name.split(" ")[0], promise_txt[:42]), 30)

                diary_entry = {
                    "id": "d-" + uuid.uuid4().hex[:8],
                    "simIds": [str(p.get("id", "")) for p in participants],
                    "simNames": [p.get("name", "Сим") for p in participants],
                    "source": "phone",
                    "text": text,
                    "replyText": reply_text,
                    "replyAuthor": r_name,
                    "timestamp": now + idx,
                    "gameTime": game_time or time.strftime("%H:%M"),
                    "lotName": lot_name or "В игре",
                    "mood": "Общение",
                    "mode": reply_mode,
                    "isDemo": False,
                }
                self.data["diary"].insert(0, diary_entry)

            self.save()
            return {"ok": True, "thread": th, "replies": replies}

    def create_group_thread(self, title, participants):
        with self.lock:
            tid = "grp-" + uuid.uuid4().hex[:8]
            names = [p.get("name", "Сим") for p in participants]
            final_title = title.strip() if title and title.strip() else ", ".join([n.split(" ")[0] for n in names[:3]])
            th = {
                "id": tid,
                "title": final_title or "Новая группа",
                "isGroup": True,
                "participants": participants,
                "unread": 0,
                "messages": [],
            }
            self.data["threads"][tid] = th
            self.save()
            return th

    def send_lot_say(self, targets, text, active_sim_name, game_time, lot_name, ai_replies=None, active_sim_gender=None, conversation_state=None, location_context=None, action_outcome=None):
        with self.lock:
            now = int(time.time())
            bubbles = []
            by_sim = {}
            for ar in (ai_replies or []):
                by_sim[str(ar.get("simId", ""))] = ar
            for idx, t in enumerate(targets[:3]):
                r_name = t.get("name", "Сим")
                r_id = str(t.get("id", "demo"))
                ar = by_sim.get(r_id)
                prev_reps = [
                    d.get("replyText", "") for d in self.data.get("diary", [])
                    if isinstance(d, dict) and not d.get("isDemo") and r_id in [str(x) for x in (d.get("simIds") or [])] and d.get("replyText")
                ][:6]
                sched_v = [dict(v) for v in self.data.get("scheduledVisits", []) if v.get("status") in ("scheduled", "summoning", "arrived") and str(v.get("simId", "")) == r_id]
                reply_text = (ar or {}).get("text") or self._generate_local_reply(
                    r_name, text, context="lot", mood=t.get("mood", ""), gender=t.get("gender"),
                    active_gender=active_sim_gender, scheduled_visits=sched_v, recent_replies=prev_reps,
                    conversation_state=conversation_state, location_context=location_context, action_outcome=action_outcome,
                )
                reply_mode = (ar or {}).get("mode", "fallback")
                promise_txt = (ar or {}).get("promise", "")
                if promise_txt:
                    self.create_timer("Обещание ({}): {}".format(r_name.split(" ")[0], promise_txt[:42]), 30)
                bubbles.append({
                    "id": "b-" + uuid.uuid4().hex[:8],
                    "simId": r_id,
                    "simName": r_name,
                    "text": reply_text,
                    "mode": reply_mode,
                    "emotion": (ar or {}).get("emotion", "happy"),
                    "action": (ar or {}).get("action", "none"),
                    "actionAttempted": (ar or {}).get("actionAttempted") or ((action_outcome or {}).get("action") if action_outcome else None),
                    "actionConfirmed": (ar or {}).get("actionConfirmed") if (ar and "actionConfirmed" in ar) else ((action_outcome or {}).get("confirmed") if action_outcome else None),
                    "actionFailedReason": (ar or {}).get("actionFailedReason") or ((action_outcome or {}).get("reasonText") if (action_outcome and not action_outcome.get("confirmed")) else ""),
                    "friendshipDelta": (ar or {}).get("friendshipDelta", 0),
                    "romanceDelta": (ar or {}).get("romanceDelta", 0),
                    "newFact": (ar or {}).get("newFact", ""),
                    "promise": promise_txt,
                    "followUps": (ar or {}).get("followUps", []),
                    "promptText": text,
                    "slotIndex": idx,
                    "createdAt": time.time(),
                })
                diary_entry = {
                    "id": "d-" + uuid.uuid4().hex[:8],
                    "simIds": [r_id],
                    "simNames": [r_name],
                    "source": "lot",
                    "text": text,
                    "replyText": reply_text,
                    "replyAuthor": r_name,
                    "timestamp": now,
                    "gameTime": game_time or time.strftime("%H:%M"),
                    "lotName": lot_name or "Текущий участок",
                    "mood": "Живой разговор",
                    "mode": reply_mode,
                    "isDemo": False,
                }
                self.data["diary"].insert(0, diary_entry)
            self.save()
            return {"ok": True, "bubbles": bubbles}

    def capture_demo_photo(self, mode, lot_name, game_time, participants, image_file=None):
        with self.lock:
            palettes = [
                ["#141e30", "#243b55", "#f7971e", "#ffd200"],
                ["#0f2027", "#203a43", "#2c5364", "#76b852"],
                ["#2c3e50", "#4ca1af", "#ff7e5f", "#feb47b"],
                ["#1f1c2c", "#928dab", "#e65c00", "#f9d423"],
            ]
            mode_names = {
                "photo": "Снимок участка",
                "selfie": "Селфи",
                "portrait": "Портрет",
                "group": "Групповой кадр",
            }
            photo = {
                "id": "photo-" + uuid.uuid4().hex[:8],
                "title": "{} · {}".format(mode_names.get(mode, "Снимок"), lot_name or "Участок"),
                "mode": mode,
                "lotName": lot_name or "Текущий участок",
                "dateLabel": "Только что · {}".format(game_time or time.strftime("%H:%M")),
                "participants": participants or ["Активный сим"],
                "favorite": False,
                "inMemory": False,
                "palette": random.choice(palettes),
                "imageUrl": ("/api/photo_file/" + image_file) if image_file else None,
                "caption": "Живой игровой снимок камеры SimPulse." if image_file else "Демонстрационный снимок камеры SimPulse.",
                "isDemo": not bool(image_file),
            }
            self.data["photos"].insert(0, photo)
            self.save()
            return photo

    def photo_action(self, photo_id, action):
        with self.lock:
            photos = self.data["photos"]
            for i, p in enumerate(photos):
                if p["id"] == photo_id:
                    if action == "favorite":
                        p["favorite"] = not p.get("favorite", False)
                    elif action == "memory":
                        p["inMemory"] = True
                    elif action == "delete":
                        photos.pop(i)
                        self.save()
                        return {"ok": True, "deleted": True}
                    self.save()
                    return {"ok": True, "photo": p}
            return {"ok": False}

    def save_bio(self, sim_id, bio_text):
        with self.lock:
            self.data.setdefault("bios", {})[str(sim_id)] = bio_text
            self.save()
            return {"ok": True}

    def save_note(self, scope, text):
        with self.lock:
            self.data.setdefault("notes", {})[scope] = text
            self.save()
            return {"ok": True}

    def create_room(self, name, topic, host_name):
        with self.lock:
            room = {
                "id": "room-" + uuid.uuid4().hex[:8],
                "name": name or "Новая комната",
                "host": host_name or "Активный сим",
                "members": [host_name or "Активный сим"],
                "status": "Локальная · Демо",
                "topic": topic or "Свободное общение",
            }
            self.data.setdefault("rooms", []).insert(0, room)
            self.save()
            return room

    def create_timer(self, title, minutes):
        with self.lock:
            m = max(1, int(minutes or 5))
            t = {
                "id": "timer-" + uuid.uuid4().hex[:8],
                "title": title or "Напоминание",
                "minutes": m,
                "remainingSec": m * 60,
                "active": True,
                "notifyText": "Таймер «{}» завершён! (Демо)".format(title or "Напоминание"),
            }
            self.data.setdefault("timers", []).insert(0, t)
            self.save()
            return t

    def create_social_post(self, author, lot, text):
        with self.lock:
            post = {
                "id": "post-" + uuid.uuid4().hex[:8],
                "tab": "for_you",
                "author": author or "Активный сим",
                "handle": "@simpulse.local",
                "time": "Только что",
                "lot": lot or "Текущий участок",
                "text": text,
                "likes": 1,
                "liked": True,
                "comments": [],
                "hasImage": False,
                "isDemo": True,
            }
            self.data.setdefault("socialPosts", []).insert(0, post)
            self.save()
            return post

    def has_processed_transfer(self, transfer_key):
        tkey = str(transfer_key or "").strip()
        if not tkey:
            return False
        with self.lock:
            keys = self.data.setdefault("bank", {}).setdefault("processedKeys", [])
            return tkey in keys

    def record_bank_transfer(self, transfer_key, sim_id, person, amount, game_time="", balance_after=None, title=None):
        with self.lock:
            amt = abs(int(amount or 0))
            bank = self.data.setdefault("bank", {"transactions": [], "processedKeys": []})
            keys = bank.setdefault("processedKeys", [])
            tkey = str(transfer_key or "").strip()
            if tkey:
                if tkey in keys:
                    for existing in bank.get("transactions", []):
                        if existing.get("transferKey") == tkey:
                            return existing
                    return None
                keys.append(tkey)
                if len(keys) > 200:
                    bank["processedKeys"] = keys[-200:]
            tx = {
                "id": "tx-" + uuid.uuid4().hex[:8],
                "transferKey": tkey,
                "type": "out",
                "title": title or "Перевод симу",
                "simId": str(sim_id or ""),
                "person": person or "Получатель",
                "amount": -amt,
                "balanceAfter": int(balance_after) if balance_after is not None else None,
                "date": game_time or "Только что",
                "ts": int(time.time()),
                "isDemo": False,
            }
            bank.setdefault("transactions", []).insert(0, tx)
            bank["transactions"] = bank["transactions"][:100]
            self.save()
            return tx

    def upsert_scheduled_visit(self, visit_dict):
        """Creates or updates an active scheduled visit for (simId, threadId) and persists to state.json."""
        with self.lock:
            visits_list = self.data.setdefault("scheduledVisits", [])
            sid = str(visit_dict.get("simId", ""))
            tid = str(visit_dict.get("threadId", ""))
            # Replace any prior pending scheduled visit for the same Sim in the same thread
            visits_list[:] = [
                v for v in visits_list
                if not (str(v.get("simId", "")) == sid and str(v.get("threadId", "")) == tid and v.get("status") == "scheduled")
            ]
            rec = dict(visit_dict)
            rec.setdefault("id", "vis-" + uuid.uuid4().hex[:8])
            rec.setdefault("status", "scheduled")
            rec.setdefault("failReason", "")
            rec.setdefault("createdAt", int(time.time()))
            visits_list.insert(0, rec)
            self.data["scheduledVisits"] = visits_list[:30]
            self.save()
            return dict(rec)

    def update_visit_status(self, visit_id, status, fail_reason="", extra=None):
        with self.lock:
            for v in self.data.setdefault("scheduledVisits", []):
                if v.get("id") == visit_id:
                    v["status"] = status
                    if fail_reason:
                        v["failReason"] = fail_reason
                    if isinstance(extra, dict):
                        v.update(extra)
                    self.save()
                    return dict(v)
        return None

    def get_active_visits_for_sim(self, sim_id, thread_id=None):
        sid = str(sim_id or "")
        tid = str(thread_id or "") if thread_id else None
        now_s = int(time.time())
        with self.lock:
            out = []
            for v in self.data.get("scheduledVisits", []):
                st = v.get("status")
                if st not in ("scheduled", "summoning"):
                    if not (st == "arrived" and (now_s - int(v.get("createdAt") or 0)) <= 1800):
                        continue
                if sid and str(v.get("simId", "")) == sid:
                    out.append(dict(v))
                elif tid and str(v.get("threadId", "")) == tid:
                    out.append(dict(v))
            return out

    def append_thread_system_message(self, thread_id, text, msg_type="system_visit", visit_id=None, visit_status=None, game_time=""):
        with self.lock:
            th = self.data.get("threads", {}).get(thread_id)
            if not th:
                return None
            msg = {
                "id": "sys-" + uuid.uuid4().hex[:8],
                "type": msg_type,
                "senderId": "system",
                "senderName": "SimPulse",
                "text": str(text or ""),
                "visitId": visit_id,
                "visitStatus": visit_status or "scheduled",
                "timeLabel": game_time or "",
                "ts": int(time.time()),
            }
            th.setdefault("messages", []).append(msg)
            self.save()
            return msg

    def clear_history(self):
        with self.lock:
            self.data["threads"] = {}
            self.data["diary"] = [d for d in self.data["diary"] if d.get("isDemo")]
            self.save()
            return {"ok": True}
