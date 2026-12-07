# -*- coding: utf-8 -*-
"""Russian grammatical gender helpers for SimPulse (TS4 script side).

Uses explicit Sim gender (`'female'` / `'male'`) from The Sims 4 `sim_info.is_female`.
When gender is absent or unknown, always falls back to neutral Russian phrasing —
never outputs slash forms like «ответил(а)» or «ушёл(ла)».
"""


def resolve_gender(sim_or_gender):
    if isinstance(sim_or_gender, dict):
        g = sim_or_gender.get("gender")
    else:
        g = sim_or_gender
    if not g:
        return "unknown"
    s = str(g).strip().lower()
    if s in ("female", "f", "жен", "женский"):
        return "female"
    if s in ("male", "m", "муж", "мужской"):
        return "male"
    return "unknown"


def sim_short_name(sim):
    if isinstance(sim, dict):
        return (sim.get("firstName") or (sim.get("name") or "").split(" ")[0] or "Сим").strip()
    return (str(sim or "").strip().split(" ")[0]) or "Сим"


def sim_full_name(sim):
    if isinstance(sim, dict):
        return (sim.get("name") or sim.get("firstName") or "Сим").strip()
    return str(sim or "Сим").strip() or "Сим"


def pick(gender, male_text, female_text, neutral_text):
    g = resolve_gender(gender)
    if g == "female":
        return female_text
    if g == "male":
        return male_text
    return neutral_text


def sim_called(sim):
    name = sim_short_name(sim)
    return pick(sim, "{} позвонил".format(name), "{} позвонила".format(name), "Вызов от {}".format(name))


def sim_replied(sim):
    name = sim_short_name(sim)
    return pick(sim, "{} ответил".format(name), "{} ответила".format(name), "Новый ответ: {}".format(name))


def sim_wrote(sim):
    name = sim_short_name(sim)
    return pick(sim, "{} написал".format(name), "{} написала".format(name), "Сообщение от {}".format(name))


def sim_said(sim):
    name = sim_short_name(sim)
    return pick(sim, "{} сказал".format(name), "{} сказала".format(name), "Реплика: {}".format(name))


def sim_left_lot(sim):
    name = sim_full_name(sim)
    return pick(sim, "{} ушёл с участка.".format(name), "{} ушла с участка.".format(name), "Собеседник ушёл с участка.")


def sim_unavailable(sim):
    name = sim_full_name(sim)
    return pick(
        sim,
        "{} сейчас недоступен для разговора.".format(name),
        "{} сейчас недоступна для разговора.".format(name),
        "Собеседник сейчас недоступен для разговора.",
    )


def sim_action_done(sim, action):
    name = sim_short_name(sim)
    table = {
        "hug": ("{} обнял вас", "{} обняла вас", "Объятие: {}"),
        "flirt": ("{} пофлиртовал с вами", "{} пофлиртовала с вами", "Флирт: {}"),
        "joke": ("{} пошутил", "{} пошутила", "Шутка: {}"),
        "argue": ("{} поспорил с вами", "{} поспорила с вами", "Спор: {}"),
        "compliment": ("{} сделал комплимент", "{} сделала комплимент", "Комплимент: {}"),
    }
    tpl = table.get(str(action or "").lower())
    if not tpl:
        return ""
    return pick(sim, tpl[0].format(name), tpl[1].format(name), tpl[2].format(name))


def sim_bio_default(gender):
    return pick(
        gender,
        "Житель мира The Sims 4. Открыт к общению и новым историям.",
        "Жительница мира The Sims 4. Открыта к общению и новым историям.",
        "Житель мира The Sims 4. Всегда на связи и любит интересные беседы.",
    )
