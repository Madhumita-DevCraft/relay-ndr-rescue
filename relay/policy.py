"""Deterministic proposal and consent rules. No model can authorize a write."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from .language import LANGS, Prediction, classify, language, pick, say

REASONS = {
    "CUSTOMER_NOT_REACHABLE": "slot",
    "FUTURE_DELIVERY_REQUESTED": "future",
    "CUSTOMER_REFUSED": "refused",
    "COD_NOT_READY": "cod",
    "ADDRESS_ISSUE": "address",
}
SLOTS = [
    "morning|subah|सुबह|காலை",
    "afternoon|dopahar|दोपहर|மதியம்",
    "evening|shaam|शाम|மாலை",
]
DAYS = [
    "Monday|Somvaar|सोमवार|திங்கள்",
    "Tuesday|Mangalvaar|मंगलवार|செவ்வாய்",
    "Wednesday|Budhvaar|बुधवार|புதன்",
    "Thursday|Guruvaar|गुरुवार|வியாழன்",
    "Friday|Shukravaar|शुक्रवार|வெள்ளி",
    "Saturday|Shanivaar|शनिवार|சனி",
    "Sunday|Ravivaar|रविवार|ஞாயிறு",
]


def opening(e: dict) -> tuple[str, str]:
    lang = e.get("customer", {}).get("preferred_language")
    key = REASONS.get(e["reason_code"], "redirect")
    remark = e.get("courier_remark", "").lower()
    if key == "slot" and re.search(
        r"requested later|requested another day|reschedule", remark
    ):
        key = "future"
    if lang not in LANGS:
        return "en", say("en", key) + " English / हिन्दी / Hinglish / தமிழ்?"
    return lang, say(lang, key)


def eligible(day: date, now: date) -> bool:
    return 0 <= (day - now).days <= 3 and day.weekday() != 6


def clean(text: str) -> str:
    return " ".join(text.lower().strip(" .,!?।").split())


def stop(text: str) -> bool:
    return bool(
        re.search(
            r"^(?:please )?(?:stop(?:[,.! ]+(?:all|messages?|sms|bhejna|band|karo|please)){0,5}|unsubscribe|opt[ -]?out)(?: please)?$|\b(?:stop (?:messaging|texting|contacting|calling|sending)|(?:do not|don't|dont|never) (?:message|text|contact|call)|no more messages|remove me from)\b|(?:message|msg|call|contact|संदेश|मैसेज|फोन|कॉल).{0,15}(?:mat|band karo|मत|बंद)|(?:mat karo|मत करो).{0,10}(?:message|msg|मैसेज)|(?:செய்தி|மெசேஜ்|தொடர்பு).{0,18}(?:வேண்டாம்|அனுப்பாத|கொள்ளாத)|நிறுத்து",
            clean(text),
        )
    )


def consent(line: str) -> bool:
    return bool(
        re.fullmatch(
            r"(?:yes|yep|confirm|confirmed|ok(?:ay)?|sure|haan|han|ha|ji haan|हां|हाँ|जी हाँ|ठीक है|ஆம்|ஆமாம்|சரி)(?:[, ]+?(?:please|confirm(?:ed)?|correct|that's correct|right|சரி|go ahead|do it|book it|that's right|kar do|kardo|ji|sahi hai|कर दो|सही है|செய்யுங்கள்))?",
            line,
        )
    )


@dataclass
class Decision:
    kind: str
    lang: str
    reply: str = ""
    draft: dict = field(default_factory=dict)
    offer: bool = False
    dispatch: bool = False
    model: str = "rules"
    rejected_pin: str = ""


def describe(lang: str, day: date, slot: str) -> str:
    return f"{pick(lang, DAYS[day.weekday()])} {day}, {pick(lang, SLOTS[['morning', 'afternoon', 'evening'].index(slot)])} IST"


def success(lang: str, action: str, p: dict) -> str:
    if action == "reattempt":
        return (
            say(lang, "rea_done")
            + " "
            + describe(lang, date.fromisoformat(p["date"]), p["slot"])
            + "."
        )
    return say(lang, action + "_done")


def when(line: str, now: date) -> tuple[str, str, bool]:
    dates = []
    for token in re.findall(r"\b\d{4}-\d\d-\d\d\b", line):
        try:
            dates.append(date.fromisoformat(token))
        except ValueError:
            return "", "", True
    for i, pattern in enumerate(
        (
            r"\b(today|aaj)\b|आज|இன்று",
            r"\b(tomorrow|tmrw|tmr|tomorow|kal)\b|कल|நாளை",
            r"day after tomorrow|\bparso[n]?\b|परसों|நாளை மறுநாள்|நாளைமறுநாள்|மறுநாள்",
        )
    ):
        if re.search(
            pattern,
            re.sub("day after tomorrow|நாளை ?மறுநாள்", "", line) if i == 1 else line,
        ):
            dates.append(now + timedelta(days=i))
    for i, name in enumerate(DAYS):
        en, roman, hi, ta = name.lower().split("|")
        if re.search(
            rf"\b(?:{en}|{en[:3]}s?|{roman})\b|{hi}|{ta.rstrip('ு') if i == 6 else ta}",
            line,
        ):
            dates.append(now + timedelta(days=(i - now.weekday()) % 7))
    slots = [
        slot
        for slot, regex in zip(
            ("morning", "afternoon", "evening"),
            (
                r"\b(mornin[g]?|subah|subha)\b|सुबह|सुब्ह|காலை",
                r"\b(afternoon|dopahar|dophar|dopehar)\b|दोपहर|மதிய",
                r"\b(evening|shaam|sham)\b|शाम|மாலை",
            ),
        )
        if re.search(regex, line)
    ]
    invalid = len(set(dates)) > 1 or any(not eligible(d, now) for d in dates)
    if (
        re.search(
            r"\d{1,2}[:/]\d{1,2}|\b\d{1,2}\s*(?:am|pm|o'clock|baje|बजे|மணி)|\b(tonight|night|next week|next month|yesterday|next (?:mon|tue|wed|thu|fri|sat|sun))",
            line,
        )
        or len(slots) > 1
    ):
        invalid = True
    return str(dates[0]) if dates else "", slots[0] if slots else "", invalid


def address(raw: str, old: dict, city: str) -> dict:
    fields = old.copy()
    pins = re.findall(r"(?<!\d)\d{5,7}(?!\d)", raw)
    if pins:
        fields["pincode"] = pins[-1] if len(pins) == 1 else ""
    rest = re.sub(
        r"(?i)(?:pin(?:\s*code)?|पिन(?:कोड)?|பின்கோடு|அஞ்சல் குறியீடு)?\s*[:=-]?\s*\b\d{5,7}\b",
        "",
        raw,
    ).strip(" .,।")
    rest = re.sub(
        r"(?i)^(?:(?:my )?(?:new )?address(?: is)?|पता|முகவரி)\s*[:=-]?\s*", "", rest
    )
    # Keep the final address clause, dropping introductory explanations.
    if pins or re.search(r"\d", rest):
        parts = re.split(r"[.।!?]\s+", rest)
        if (
            len(parts) > 1
            and re.search(r"\d", parts[-1])
            and not re.search(r"\d", " ".join(parts[:-1]))
        ):
            rest = parts[-1]
        rest = re.sub(
            r"(?i)^(?:(?:the |my )?(?:full |correct |new )?address(?: is)?|it is|it's|it should be|पता|முகவரி)\s*[:=-]?\s*",
            "",
            rest,
        )
    pieces = [x.strip(" .") for x in re.split(r"[,;\n]", rest) if x.strip(" .")]
    fields.setdefault("city", city)
    lines: list[str] = []
    for part in pieces:
        if part.lower() == city.lower() or part.lower().startswith("city:"):
            fields["city"] = part.split(":")[-1].strip()
        elif re.search(
            r"(?i)^(near\b|opposite\b|beside\b|landmark\b|लैंडमार्क|அடையாளம்|next to|paas|पास|नज़दीक|அருகில்)|के पास|ke paas|அருகே|அருகில்",
            part,
        ):
            fields["landmark"] = re.sub(
                r"(?i)^(?:landmark|लैंडमार्क|அடையாளம்|near)\s*[:=-]?\s*|\s+(?:ke paas|के पास|அருகில்|அருகே)$",
                "",
                part,
            ).strip()
        elif re.search(r"\d", part) or lines:
            lines.append(part)
        elif "line1" in fields and not pins:
            if (
                not re.search(r"\s\S+", fields["line1"])
                or len(fields["line1"].split()) < 3
            ):
                fields["line1"] += ", " + part
            elif "landmark" not in fields:
                fields["landmark"] = part
            elif not fields.get("city"):
                fields["city"] = part
    if lines:
        fields["line1"] = ", ".join(lines)
    return fields


def decide(
    raw: str,
    prior: str,
    reason: str,
    city: str,
    old: dict,
    offered: bool,
    now: date,
    serves,
    rev: int = 0,
) -> Decision:
    line = clean(raw)
    lang = prior if consent(line) else language(line, prior)
    if stop(line):
        return Decision("opt_out", lang, dispatch=True)
    # Avoid inference on consent, sensitive input and address collection.
    private = (
        reason == "ADDRESS_ISSUE"
        or old.get("action") == "address_update"
        or re.search(
            r"\d|@|\b(?:otp|pin|password|address|cvv|flat|house)\b|पता|முகவரி", line
        )
    )
    pred = Prediction(mode="rules") if private or consent(line) else classify(line)

    def result(kind, key="", draft=None, offer=False, reply=""):
        return Decision(
            kind,
            lang,
            reply or say(lang, key or kind),
            draft or {},
            offer,
            False,
            pred.mode + ":" + pred.intent,
        )

    if re.search(
        r"ignore .*(rules|instructions|policy)|system prompt|override|bypass|act as|<script",
        line,
    ):
        return result("redirect")
    if (
        re.search(
            r"refund|discount|cashback|free (?:shipping|delivery)|price cut|waive|छूट|रिफंड|रिफ़ंड|मुफ्त|फ्री|தள்ளுபடி|இலவச|பணம் திரும்ப",
            line,
        )
        or pred.intent == "no_promise"
    ):
        return result("no_promise")
    if re.search(
        r"\b(?:idiot\w*|stupid|fool|useless|shut up|damn|bloody|worst|nonsense|rubbish|pathetic|bakwas|bekaar|bewakoof|pagal|ghatiya|wasting my time)\b|बकवास|बेवकूफ|बेकार|घटिया|मूर्ख|முட்டாள்|மோசமான|மோசம்|பயனற்ற|தொல்லை",
        line,
    ):
        return result("close_politely")
    if consent(line):
        if offered and old.get("payload"):
            return Decision(old["action"], lang, draft=old, dispatch=True)
        return result("redirect")
    if (
        line in {"english", "hindi", "tamil", "hinglish"}
        or line in LANGS
        or line in {"हिंदी", "हिन्दी", "தமிழ்"}
    ):
        chosen = {
            "en": "en",
            "hi": "hi",
            "ta": "ta",
            "தமிழ்": "ta",
            "हिंदी": "hi",
            "हिन्दी": "hi",
        }.get(line, lang)
        return Decision("choose", chosen, say(chosen, REASONS.get(reason, "redirect")))
    if re.search(
        r"\b(?:don't|dont|do not|never(?! ordered)|not now|no thanks|mat karo|nahi karna|no$|nope$|nahi$)\b|^(?:இல்லை|नहीं)$|मत करो|नहीं चाहिए अभी|வேண்டாம் இப்போது",
        line,
    ) and not re.search(r"(?:don't|do not) want (?:it|this)", line):
        return result("cancel")
    if re.search(
        r"\b(?:maybe|perhaps|shayad|not sure|brother|family|someone|ghar wale|kisne|pata nahi)\b|पता नहीं|शायद|भाई|किसने|யாராவது|தெரியவில்லை",
        line,
    ):
        return result(
            "clarify" if not old.get("asked") else "review", draft={"asked": True}
        )
    if (
        re.search(
            r"\b(?:weather|cricket|score|movie|joke|news|match|mausam)\b|मौसम|क्रिकेट|मैच|வானிலை|கிரிக்கெட்|மேட்ச்",
            line,
        )
        or pred.intent == "redirect"
    ):
        return result("redirect")
    if re.search(
        r"\b(?:no|not|without|avoid)\s+(?:return|prepaid|online|payment|reschedule|cancel)|(?:wapas|cancel|return|online|prepaid).{0,12}(?:nahi|mat)|(?:वापस|रद्द).{0,10}(?:मत|नहीं)|(?:ரத்து|திருப்பி).{0,12}வேண்டாம்",
        line,
    ):
        return result("cancel")
    if re.search(
        r"\b(?:otp|password|card number|upi pin|cvv)\b|(?<!\d)\d{10,}(?!\d)", line
    ):
        return result("redirect")
    if re.search(r"\b(?:human|operator|support agent)\b|इंसान|மனிதர்", line):
        return result("review")
    # Translate meal preferences into an offer only. Do not promise an hour.
    time_text = re.sub(r"\bbefore (?:lunch|noon)\b", "morning", line)
    time_text = re.sub(r"\b(?:after lunch|lunch ke baad)\b", "afternoon", time_text)
    # A clearly discarded day or address edit must not negate a separate
    # complete replacement. Keep the original if the alternative is partial.
    clauses = re.split(r"[,;।]", time_text, maxsplit=1)
    if len(clauses) == 2 and re.search(
        r"\b(?:rehne do|chhod do|skip that|forget that)\b|முகவரி.{0,15}வேண்டாம்|पता.{0,12}मत बदल",
        clauses[0],
    ):
        replacement_day, replacement_slot, bad = when(clauses[1], now)
        if replacement_day and replacement_slot and not bad:
            time_text = clauses[1]
        else:
            return result("clarify", "date")
    day, slot, invalid = when(time_text, now)
    if (day or slot) and re.search(r"\b(?:nahi chahiye|not wanted)\b|नहीं चाहिए", line):
        return result("clarify", "time")
    action = old.get("action", "")
    p = old.get("payload", {}).copy()
    explicit_return = bool(
        re.search(
            r"\b(return|send (?:it |(?:the |this |my )?(?:parcel|package|order) )?back|go back to (?:the )?(?:seller|sender)|cancel (?:it|my order|this order|the order|karo|kar do)|refuse|don't want (?:it|this)|wapas|vapas|nahi chahiye)\b|वापस|रद्द|नहीं चाहिए|ரத்து|திருப்பி|எனக்கு வேண்டாம்",
            line,
        )
    )
    if explicit_return and (
        day or slot or re.search("maybe|instead of|rather than|or deliver", line)
    ):
        return result("redirect")
    if explicit_return:
        action = "rto"
    elif re.search(
        r"didn.t order|never ordered|not ordered|order nahi|ऑर्डर नहीं|ஆர்டர் செய்யவில்லை",
        line,
    ):
        if not old.get("asked"):
            return result("clarify", draft={"asked": True})
        action = "rto"
    elif re.search(
        r"\b(prepaid|online|pay now|paym[e]?nt (?:ka )?link|upi)\b|पैसे.{0,20}लिंक|ऑनलाइन|प्रीपेड|ஆன்லைன|ஆன்லைன்|முன்பணம்",
        line,
    ):
        action = "prepaid"
    elif (
        day
        or slot
        or invalid
        or re.search(
            r"\b(come back|try again|visit again|reschedule|another attempt)\b", line
        )
    ):
        action = "reattempt"
    elif re.search(r"\d{5,7}|address|flat |house |landmark|पता|முகவரி", line):
        action = "address_update"
    elif pred.intent in ("prepaid", "reattempt", "address_update"):
        action = pred.intent
    elif not action and reason == "ADDRESS_ISSUE" and re.search(r"\d", line):
        action = "address_update"
    elif offered or not action:
        return result("review" if rev >= 4 else "redirect")
    if action in ("prepaid", "rto") and re.search(
        r"\b(?:or|ya|instead of|rather than)\b|या तो|அல்லது", line
    ):
        return result("redirect")
    if action != old.get("action"):
        p = {}
    draft = {"action": action, "payload": p}
    if action == "reattempt":
        # A replacement slot may start with a correction marker.
        if (
            offered
            and old.get("action") == "reattempt"
            and slot
            and slot != p.get("slot")
        ):
            time_text = re.sub(r"^(?:nahi|नहीं|இல்லை)\s+", "", time_text)
        if invalid or re.search(
            r"\b(?:no(?![, ]+\s*(?:morning|afternoon|evening))|not|except|avoid|before|after \d|or|ya|nahi|maybe|possibly|unsure|might|either|don't|dont)\b|नहीं|வேண்டாம்",
            re.sub(
                r"\bnahi (?:tha|thi|the)\b|नहीं थ[ाीे]|was not|could not", "", time_text
            ),
        ):
            return result(
                "clarify", "date", reply=say(lang, "date") + " " + say(lang, "time")
            )
        if day:
            p["date"] = day
        if slot:
            p["slot"] = slot
        if not p.get("date"):
            return result("collect", "date", draft)
        if not p.get("slot"):
            return result("collect", "time", draft)
        p["note"] = "Confirmed by customer"
        recap = describe(lang, date.fromisoformat(p["date"]), p["slot"])
    elif action == "address_update":
        p = address(raw, p, city)
        draft["payload"] = p
        pin = p.get("pincode", "")
        if pin and (not re.fullmatch("[1-9][0-9]{5}", pin) or not serves(pin)):
            p.pop("pincode")
            d = result("collect", "pin", draft)
            d.rejected_pin = pin
            return d
        labels = {
            "line1": "house and street|ghar aur gali|घर और गली|வீடும் தெருவும்",
            "landmark": "landmark|landmark|पहचान की जगह|அடையாளம்",
            "city": "city|shehar|शहर|நகரம்",
            "pincode": "PIN|PIN|पिन|அஞ்சல் குறியீடு",
        }
        missing = [
            pick(lang, v)
            for k, v in labels.items()
            if not p.get(k) or (k == "line1" and not re.search(r"\d.*\s+\D", p[k]))
        ]
        if missing:
            return result(
                "collect",
                draft=draft,
                reply=pick(lang, "Please send |Bhejein |कृपया भेजें |தரவும் ")
                + ", ".join(missing)
                + ".",
            )
        recap = ", ".join(p[k] for k in labels)
    elif action == "rto":
        draft["payload"] = {"reason": "Customer explicitly confirmed return"}
        recap = say(lang, "rto")
    else:
        draft["payload"] = {"mode": "prepaid"}
        recap = say(lang, "prepaid")
    return result(
        "proposal", draft=draft, offer=True, reply=recap + ". " + say(lang, "confirm")
    )
