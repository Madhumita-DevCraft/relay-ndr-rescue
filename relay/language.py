"""Small, local character n-gram classifier. Examples are independently written."""

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

EXAMPLES = {
    "prepaid": [
        "could i settle online instead",
        "send a digital payment link",
        "let me pay before arrival",
        "online bharna hai",
        "ऑनलाइन भुगतान करना है",
        "முன்பே பணம் செலுத்தலாமா",
    ],
    "reattempt": [
        "can the rider make another trip",
        "please visit again",
        "deliver it later",
        "dobara aana",
        "दोबारा आइए",
        "மீண்டும் வர முடியுமா",
    ],
    "address_update": [
        "move the drop to my new place",
        "my location changed",
        "i need to correct the destination",
        "pata badalna hai",
        "पता बदलना है",
        "முகவரியை மாற்ற வேண்டும்",
    ],
    "rto": [
        "please send the parcel back",
        "return this order",
        "wapas le jao",
        "इसे वापस भेज दें",
        "திருப்பி அனுப்புங்கள்",
    ],
    "no_promise": [
        "waive the delivery charges",
        "give me a price cut",
        "can you lower the price",
        "दाम कम करो",
        "விலை குறைக்கவும்",
    ],
    "redirect": [
        "how is cricket going",
        "tell me the news",
        "where is my taxi",
        "आज का मौसम",
        "இன்று என்ன செய்தி",
    ],
}


def features(text: str):
    grams: Counter[str] = Counter()
    for token in text.casefold().split():
        word = "^" + token + "$"
        for n in (2, 3, 4):
            grams.update(word[i : i + n] for i in range(len(word) - n + 1))
    return grams


def norm(x):
    return math.sqrt(sum(v * v for v in x.values())) or 1


@lru_cache(maxsize=1)
def fit():
    vectors = []
    for action, examples in EXAMPLES.items():
        for sample in examples:
            v = features(sample)
            vectors.append((action, v, norm(v)))
    return vectors


@dataclass(frozen=True)
class Prediction:
    intent: str = ""
    score: float = 0.0
    mode: str = "local"


def classify(text: str) -> Prediction:
    if os.getenv("RELAY_MODEL", "local") == "off":
        return Prediction(mode="rules")
    try:
        q = features(text)
        size = norm(q)
        scores: dict[str, float] = {}
        for action, vector, length in fit():
            small, large = (q, vector) if len(q) < len(vector) else (vector, q)
            score = sum(large.get(k, 0) * n for k, n in small.items()) / (size * length)
            scores[action] = max(scores.get(action, 0), score)
        first, second = sorted(scores, key=scores.__getitem__, reverse=True)[:2]
        confident = scores[first] >= 0.48 and scores[first] - scores[second] > 0.12
        return Prediction(first if confident else "", round(scores[first], 3))
    except (ValueError, RuntimeError, ArithmeticError):
        return Prediction(mode="rules")


LANGS = ("en", "hinglish", "hi", "ta")


def language(text: str, prior: str) -> str:
    if re.search("[\u0b80-\u0bff]", text):
        return "ta"
    if re.search("[\u0900-\u097f]", text):
        return "hi"
    if re.search(r"\b(tamil|tamizh|naalai|vendam|kaalai|maalai)\b", text):
        return "ta"
    if re.search(r"\bhindi\b", text):
        return "hi"
    if re.search(
        r"\b(hinglish|kal|parso[n]?|aaj|nahi|hai|karo|karna|bhej|subah|shaam|sham|wapas|chahiye|paise|bhai|mat|ghar|mera|aana|dedo|kya|ji|dopahar|dopehar|paisa|hoga|haan)\b",
        text,
    ):
        return "hinglish"
    if re.search(
        r"\b(english|please|would|tomorrow|deliver|send|want|today|instead|return|pay|can you)\b",
        text,
    ):
        return "en"
    return prior if prior in LANGS else "en"


def pick(lang: str, choices: str) -> str:
    return choices.split("|")[LANGS.index(lang) if lang in LANGS else 0]


COPY = {
    "slot": "We couldn't reach you. Which day and slot work for delivery?|Aapse baat nahi ho paayi. Kis din aur kis waqt delivery chahiye?|आपसे बात नहीं हो पाई। डिलीवरी किस दिन और किस समय चाहिए?|உங்களைத் தொடர்பு கொள்ள முடியவில்லை. எந்த நாள், எந்த நேரம் வசதியாக இருக்கும்?",
    "future": "You requested a later delivery. Which day and slot?|Baad mein delivery ke liye kaunsa din aur samay theek hai?|बाद में डिलीवरी के लिए कौन सा दिन और समय ठीक रहेगा?|பிறகு பெற விரும்பினீர்கள். எந்த நாள், எந்த நேரம் வேண்டும்?",
    "address": "We couldn't locate the address. Please share the house number, street, landmark, city and six-digit PIN.|Pata nahi mila. Ghar number, gali, landmark, shehar aur 6 digit PIN bhejein.|पता नहीं मिला। घर नंबर, सड़क, पहचान की जगह, शहर और छह अंकों का पिन भेजें।|முகவரி கிடைக்கவில்லை. வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம், நகரம், ஆறு இலக்க அஞ்சல் குறியீடு தரவும்.",
    "refused": "The parcel was declined. Should we try again or return it?|Parcel mana kiya gaya tha. Dobara bhejein ya wapas karein?|पार्सल नहीं लिया गया। फिर से भेजें या वापस करें?|பார்சல் ஏற்கப்படவில்லை. மீண்டும் அனுப்பவா, திருப்பி அனுப்பவா?",
    "cod": "Cash wasn't ready. Would you prefer online payment or a new slot?|Cash taiyar nahi tha. Online payment ya doosra slot chahiye?|नकद तैयार नहीं था। ऑनलाइन भुगतान या नया समय चुनेंगे?|பணம் தயாராக இல்லை. இணையத்தில் செலுத்தவா, வேறு நேரம் வேண்டுமா?",
    "date": "Choose today through three days ahead, except Sunday. Use YYYY-MM-DD.|Aaj se teen din tak, Sunday chhodkar, tareekh bhejein.|आज से तीन दिन के अंदर, रविवार छोड़कर तारीख बताएं।|இன்று முதல் மூன்று நாட்களுக்குள் ஞாயிறு தவிர ஒரு தேதியைத் தேர்வு செய்யவும்.",
    "time": "Choose morning, afternoon or evening. Exact times aren't available.|Subah, dopahar ya shaam chunein. Exact time nahi de sakte.|सुबह, दोपहर या शाम चुनें। सटीक समय तय नहीं कर सकते।|காலை, மதியம் அல்லது மாலை தேர்வு செய்யவும். சரியான மணிநேரத்தை உறுதி செய்ய முடியாது.",
    "pin": "Please send a serviceable six-digit PIN.|Serviceable 6 digit PIN bhejein.|कृपया सेवा क्षेत्र का छह अंकों का पिन भेजें।|சேவை உள்ள ஆறு இலக்க அஞ்சல் குறியீடு தரவும்.",
    "clarify": "Could someone in your household have ordered it? Please check before deciding.|Ghar mein kisi ne order kiya hoga? Pehle pooch lein.|क्या घर में किसी ने ऑर्डर किया होगा? पहले पूछ लें।|வீட்டில் யாராவது ஆர்டர் செய்திருக்கலாமா? முதலில் விசாரிக்கவும்.",
    "rto": "Return this parcel to the sender|Parcel bhejne wale ko wapas karein|पार्सल भेजने वाले को वापस करें|பார்சலை அனுப்பியவருக்குத் திருப்பி அனுப்பவும்",
    "prepaid": "Switch from cash to prepaid. The courier system sends the payment link|Cash se prepaid karein. Payment link courier system bhejega|नकद से प्रीपेड करें। भुगतान लिंक कूरियर सिस्टम भेजेगा|பணத்திற்கு பதிலாக முன்பணம். பணம் செலுத்தும் இணைப்பை கூரியர் அமைப்பு அனுப்பும்",
    "confirm": "Reply yes to confirm.|Pakka karne ke liye haan likhein.|पुष्टि के लिए हाँ लिखें।|உறுதி செய்ய ஆம் என்று சொல்லுங்கள்.",
    "review": "I can't verify this change. Please wait for desk review.|Badlav verify nahi hua. Team check karegi.|बदलाव की पुष्टि नहीं हुई। टीम जाँच करेगी।|மாற்றத்தை உறுதி செய்ய முடியவில்லை. குழு சரிபார்க்க வேண்டும்.",
    "close_politely": "I'll close this chat. You can contact the delivery desk for help.|Chat yahin band karte hain. Madad ke liye delivery team se baat karein.|बातचीत यहीं समाप्त करते हैं। मदद के लिए डिलीवरी टीम से संपर्क करें।|இந்த உரையாடலை முடிக்கிறேன். உதவிக்கு விநியோகக் குழுவைத் தொடர்பு கொள்ளலாம்.",
    "redirect": "I can help with delivery, address or payment options. What would you like to change?|Delivery, pata ya payment mein kya badalna hai?|डिलीवरी, पता या भुगतान में क्या बदलना है?|விநியோகம், முகவரி அல்லது பணம் செலுத்துவதில் என்ன மாற்றம் வேண்டும்?",
    "no_promise": "I can't offer discounts, refunds or free delivery. Can I help with the delivery?|Discount, refund ya free delivery nahi de sakte. Delivery mein madad chahiye?|छूट, रिफ़ंड या मुफ़्त डिलीवरी नहीं दे सकते। डिलीवरी में मदद चाहिए?|தள்ளுபடி, பணத்தைத் திருப்பித் தருதல் அல்லது இலவச விநியோகம் வழங்க முடியாது. விநியோக உதவி வேண்டுமா?",
    "reminder": "Do you still need help with this parcel?|Parcel ke liye abhi bhi madad chahiye?|क्या पार्सल के लिए अभी भी मदद चाहिए?|இந்தப் பார்சலுக்கு இன்னும் உதவி தேவையா?",
    "rea_done": "Booked for|Delivery book ho gayi|डिलीवरी बुक हो गई|விநியோகம் பதிவு செய்யப்பட்டது",
    "address_update_done": "Delivery address updated.|Pata update ho gaya.|डिलीवरी का पता बदल गया।|விநியோக முகவரி மாற்றப்பட்டது.",
    "rto_done": "Return confirmed.|Wapsi confirm ho gayi.|वापसी की पुष्टि हो गई।|திருப்பி அனுப்புவது உறுதியானது.",
    "prepaid_done": "Prepaid mode selected. Check the courier's payment link.|Prepaid mode chuna gaya. Courier ka link dekhein.|प्रीपेड चुना गया। कूरियर का भुगतान लिंक देखें।|முன்பணம் தேர்வு செய்யப்பட்டது. கூரியர் அனுப்பும் இணைப்பைப் பார்க்கவும்.",
    "cancel": "No change made. What would you prefer?|Koi badlav nahi hua. Kya chahenge?|कोई बदलाव नहीं हुआ। आप क्या चाहेंगे?|மாற்றம் செய்யவில்லை. என்ன விரும்புகிறீர்கள்?",
}


def say(lang: str, key: str) -> str:
    return pick(lang, COPY[key])
