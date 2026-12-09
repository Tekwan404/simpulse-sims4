# -*- coding: utf-8 -*-
"""Natural-language Russian/English chat invitation parser & acceptance detector for real TS4 visits."""
import re


INVITE_INTENT_RE = re.compile(
    r"\b(?:приходи(?:те)?|заходи(?:те)?|загляни(?:те)?|приезжай(?:те)?|приедешь|прид[её]шь|приглашаю|"
    r"жду\s+тебя\s+(?:в|к|на|сегодня|завтра)|давай(?:те)?\s+(?:ко\s+мне|в\s+гости)|"
    r"(?:пойд[её]м|пошли|го)\s+(?:ко\s+мне|на\s+(?:чай|кофе|ужин))|"
    r"(?:заглянешь|зайд[её]шь)|come\s+over|visit\s+me)\b",
    re.IGNORECASE,
)

HOME_DEST_RE = re.compile(
    r"(домой|ко\s+мне|к\s+себе|у\s+меня|в\s+гост\w*|my\s+place|my\s+home)",
    re.IGNORECASE,
)

IMMEDIATE_RE = re.compile(
    r"(прямо\s+сейчас|прям\s+щас|сейчас|немедленно|right\s+now)",
    re.IGNORECASE,
)

REFUSAL_RE = re.compile(
    r"(\b(?:нет|nope)\b|не\s+(?:могу|сегодня|завтра|сейчас|смогу|хочу|приходи\w*|заходи\w*|приезжай\w*|соглас\w*|буду|готов\w*)\b|не\s+смог\w*|не\s+получ\w*|не\s+прид\w*|не\s+выйд\w*|не\s+успе\w*|в\s+другой\s+раз|откаж\w*|извини[,\s]+(?:но\s+)?не|к\s+сожалению[,\s]+не|занят[аоы]?\b|can'?t\s+make\s+it|sorry[,\s]+i\s+can'?t)",
    re.IGNORECASE,
)

ACCEPT_RE = re.compile(
    r"(соглас\w*|на\s+все\s+сто|прид\w*|буду\s+(?:у\s+тебя|там|в\s+гостях)\b|заглян\w*|зайд\w*|приед\w*|обязательно|договорил\w*|конечно|с\s+удовольствием|с\s+радостью|отлично|супер|идёт|идет|хорошо|ладно|увидимся|до\s+встречи|жду\s+не\s+дождусь|давай|окей|\bок\b|sure|sounds\s+good|i'?ll\s+be\s+there)",
    re.IGNORECASE,
)

WORD_HOURS = {
    "час": 13, "часу": 13,
    "два": 14, "двум": 14, "двух": 14,
    "три": 15, "трём": 15, "трем": 15, "трёх": 15, "трех": 15,
    "четыре": 16, "четырём": 16, "четырем": 16, "четырёх": 16, "четырех": 16,
    "пять": 17, "пяти": 17,
    "шесть": 18, "шести": 18,
    "семь": 19, "семи": 19,
    "восемь": 20, "восьми": 20,
    "девять": 21, "девяти": 21,
    "десять": 22, "десяти": 22,
    "одиннадцать": 23, "одиннадцати": 23,
    "двенадцать": 12, "двенадцати": 12,
}


def parse_invitation(text, clock_dict=None, lot_name="", home_lot_name="", invite_card=None):
    """Parses who/where/when from a user chat message (or invite_card).

    Returns a structured dict if invitation intent is detected, else None.
    """
    raw = str(text or "").strip()
    if not raw and not invite_card:
        return None

    has_intent = bool(invite_card) or bool(INVITE_INTENT_RE.search(raw))
    if not has_intent or re.search(r"\bне\s+(?:приходи|заходи|приезжай|надо\s+приходить|заглядывай)", raw, re.I):
        return None

    clk = clock_dict or {}
    cur_abs_day = int(clk.get("absDay", 0) or 0)
    cur_hour = int(clk["hour"]) if clk.get("hour") is not None else 12
    cur_min = int(clk.get("minute", 0) or 0)
    cur_total = cur_abs_day * 1440 + cur_hour * 60 + cur_min

    low = raw.lower()

    # 1) Destination
    is_home = bool(HOME_DEST_RE.search(low))
    if is_home:
        dest_type = "home"
        loc_label = home_lot_name or lot_name or "Домашний участок"
    else:
        dest_type = "current_lot"
        loc_label = (invite_card.get("lot") if isinstance(invite_card, dict) else None) or lot_name or "Текущий участок"

    # 2) Day offset
    explicit_day = False
    day_offset = 0
    day_label = "сегодня"
    if "послезавтра" in low:
        day_offset = 2
        day_label = "послезавтра"
        explicit_day = True
    elif "завтра" in low or "tomorrow" in low:
        day_offset = 1
        day_label = "завтра"
        explicit_day = True
    elif "сегодня" in low or "today" in low:
        day_offset = 0
        day_label = "сегодня"
        explicit_day = True

    # 3) Time extraction
    hour = None
    minute = 0
    is_immediate = False

    # 3a) Explicit HH:MM or HH.MM (e.g. "18:00", "к 18:00", "в 20.30")
    m_hm = re.search(r"(?:^|[\s,(])(?:в|к|на|около|до|at)?\s*(\d{1,2})\s*[:.]\s*(\d{2})(?:\b|$)", low)
    if m_hm:
        h = int(m_hm.group(1))
        mi = int(m_hm.group(2))
        if 0 <= h <= 23 and 0 <= mi <= 59:
            hour = h
            minute = mi

    # 3b) Whole hour with preposition ("к 18", "в 6 вечера", "в 9 утра")
    if hour is None:
        m_h = re.search(r"(?:^|[\s,(])(?:в|к|на|около)\s*(\d{1,2})\s*(?:час\w*|ч\b)?\s*(утра|дня|вечера|ночи)?(?:\b|$)", low)
        if m_h:
            h = int(m_h.group(1))
            period = (m_h.group(2) or "").strip()
            if 0 <= h <= 23:
                if period == "вечера" and 1 <= h <= 11:
                    h += 12
                elif period == "дня" and 1 <= h <= 6:
                    h += 12
                elif period == "ночи" and h == 12:
                    h = 0
                hour = h
                minute = 0

    # 3c) Word hours ("к шести", "в шесть вечера", "в полдень", "в полночь")
    if hour is None:
        if "полдень" in low:
            hour, minute = 12, 0
        elif "полночь" in low:
            hour, minute = 0, 0
        else:
            m_w = next((match for match in re.finditer(r"\b(?:в|к|на|около)\s+([а-яё]+)(?:\s+(утра|дня|вечера|ночи))?", low)
                        if match.group(1) in WORD_HOURS), None)
            if m_w:
                h = WORD_HOURS[m_w.group(1)]
                period = (m_w.group(2) or "").strip()
                if period == "утра" and h >= 13:
                    h -= 12
                hour, minute = h, 0

    # 3d) General time of day or immediate
    if hour is None:
        if IMMEDIATE_RE.search(low) or invite_card:
            is_immediate = True
            hour = cur_hour
            minute = cur_min
        elif "вечером" in low:
            hour, minute = 19, 0
        elif "утром" in low:
            hour, minute = 10, 0
        elif "днём" in low or "днем" in low:
            hour, minute = 14, 0
        elif "ночью" in low:
            hour, minute = 22, 0
        else:
            # Invitation without explicit clock time (e.g. "приходи ко мне домой") -> come over now
            is_immediate = True
            hour = cur_hour
            minute = cur_min

    if day_offset > 0:
        is_immediate = False

    target_abs_day = cur_abs_day + day_offset
    target_total = target_abs_day * 1440 + hour * 60 + minute

    if not is_immediate:
        if not explicit_day and target_total < cur_total - 30:
            day_offset = 1
            day_label = "завтра"
            target_abs_day = cur_abs_day + 1
            target_total = target_abs_day * 1440 + hour * 60 + minute
        elif explicit_day and day_offset == 0 and target_total <= cur_total:
            # User explicitly asked for today at a time already reached -> trigger promptly
            is_immediate = True

    time_label = "{:02d}:{:02d}".format(hour, minute)
    display_when = "сейчас" if (is_immediate and not explicit_day and not m_hm) else "{}, {}".format(day_label, time_label)

    return {
        "destinationType": dest_type,
        "locationLabel": loc_label,
        "dayLabel": day_label,
        "timeLabel": time_label,
        "displayWhen": display_when,
        "targetAbsDay": target_abs_day,
        "targetHour": hour,
        "targetMinute": minute,
        "targetTotalMinutes": target_total,
        "isImmediate": bool(is_immediate),
    }


def did_sim_accept_invitation(reply_text, ai_structured=None):
    """Returns True if the Sim's reply accepts the invitation (and does not refuse).

    A refusal or uncertainty wins over a template or incidental affirmative word.
    """
    txt = str(reply_text or "").strip()
    if txt and REFUSAL_RE.search(txt):
        return False
    if txt and re.search(r"\b(?:возможно|наверное|может\s+быть|подумаю|посмотрим|не\s+уверен\w*|maybe)\b", txt, re.I):
        return False
    structured = ai_structured.get("visitAccepted") if isinstance(ai_structured, dict) else None
    if structured is False:
        return False
    return bool(structured is True or (txt and ACCEPT_RE.search(txt)))
