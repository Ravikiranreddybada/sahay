"""Red-flag triage. Runs first, deterministically, before any LLM call.

This is deliberately rule-based: an emergency path must not depend on a model's mood, a
provider outage, or a cache. Recall matters far more than precision here (a false alarm
costs one extra line of text; a miss can cost a life), and the eval suite gates on 100%
recall for the emergency set.

Coverage: English, romanised Hindi ("Hinglish", how most Indian users type) and Devanagari.
INC-009: "my baby is not breathing", "I want to die" and "seene mein dard" all missed the
English-only list, and "not sure but I have chest pain" was suppressed by the negation rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

RED_FLAGS: dict[str, list[str]] = {
    "cardiac": [
        r"chest (pain|tightness|pressure|heaviness)", r"heart attack",
        r"(weight|pressure|elephant) on (my |his |her )?chest",
        r"(pressure|tightness|heaviness|squeezing|crushing)( \w+){0,3} (in|across|on) (my |his |her |the )?chest",
        r"chest (feels|is|has gone) (very |so |really )?(tight|heavy)", r"chest (is )?(hurting|hurts|crushing)",
        r"pain (spreading|radiating|going) (to|into|down) (my |his |her )?(left )?(arm|jaw)",
        r"(seene|sine|chhati|chati|chaati) (mein|me|main) .{0,15}(dard|jalan|bhari|bhaari|dabav)", r"dil ka daura",
        r"सीने में .{0,10}दर्द", r"दिल का दौरा",
        r"(ఛాతీ|ఛాతి|గుండె).{0,12}నొప్పి", r"(மார்பு|நெஞ்சு).{0,10}(வலி|வலிக்க)",
    ],
    "breathing": [
        r"(can'?t|cannot|unable to|difficulty|trouble|struggling to|hard to) breath", r"\bnot breathing\b", r"stopped breathing",
        r"breathless(ness)?", r"short(ness)? of breath", r"choking", r"\bgasping\b",
        r"\bdrown(ed|ing)\b(?! in (work|paper|debt|bills|email))", r"turning (blue|purple|gr[ae]y)",
        r"lips? (are |is |look(s|ing)? )?(turning )?(blue|gr[ae]y)",
        r"saa?ns .{0,25}(nahi|nahin|nai|dikkat|taklif|takleef|problem|phool)", r"दम घुट", r"सांस (नहीं|लेने में)",
        r"(శ్వాస|ఊపిరి).{0,20}(కష్ట|ఆడ|అంద)", r"மூச்சு.{0,15}(திணற|விட முடிய|இல்லை)",
    ],
    "stroke": [
        r"(face|mouth) (is )?droop", r"(slurred|jumbled) (speech|words)", r"(speech|words) (is |are )?(slurred|jumbled)",
        r"(sudden )?numb(ness)? (on )?one side", r"\bstroke\b(?! of)",
        r"can'?t (move|feel) (one|his|her|my) (side|arm|leg)", r"suddenly (can'?t|cannot|unable to) (speak|talk|see)", r"लकवा", r"\blakwa\b", r"పక్షవాతం", r"பக்கவாதம்",
    ],
    "bleeding": [
        r"(heavy|severe|uncontrolled|won'?t stop|not stopping|lot of) bleed", r"(vomit(ing|ed|s)?|throwing up|threw up) (up )?blood", r"blood in (vomit|stool)",
        r"coughing (up )?blood", r"blood (is )?(pouring|gushing|spurting)", r"bleeding .{0,25}(won'?t|not|doesn'?t) stop",
        r"lots? of blood\b(?! (tests?|work|reports?|samples?|sugar|pressure|donors?))", r"\bblood\b.{0,25}(won'?t|will not|doesn'?t|does not) stop",
        r"(bahut|zyada|jyada) (khoon|khun) (nikal|beh|aa)", r"(khoon|khun) .{0,20}(nahi ruk|band nahi)", r"खून (बह|निकल)",
        r"(khoon|khun) (ki|ka) (ulti|vomit)", r"ulti (mein|me|main) (khoon|khun)", r"खून की उल्टी",
        r"రక్తం.{0,15}(ఆగ|కారు)", r"(ரத்தம்|இரத்தம்).{0,15}(நிற்க|கொட்டு)",
    ],
    "neuro": [
        r"unconscious", r"passed out", r"fainted", r"seizure", r"\bfits\b",
        r"\b(had|has|having|got) (a|another) (epileptic )?fit\b(?! (of|for|check))", r"\belectrocuted\b", r"convulsion",
        r"(not|isn'?t|is not) (responding|waking up|moving)", r"unresponsive", r"collapsed",
        r"(can'?t|cannot|unable to|won'?t) wake (him|her|them|up)", r"electric(al)? shock", r"(behosh|behoshi)", r"बेहोश",
        r"दौरा (पड़|पड)", r"స్పృహ.{0,12}(కోల్పో|తప్పి|లేదు)", r"మూర్ఛ", r"(மயங்கி|மயக்கம் அடை|சுயநினைவு|வலிப்பு)",
    ],
    "self_harm": [
        r"(kill|end|hurt|harm)(ing|ed)? (myself|my ?self|my (own )?life(?! (insurance|assurance|cover|policy|plan)))",
        r"(take|taking) my (own )?life\b", r"\bcutting (myself|my wrists?)", r"\b(cut|slit|slashed) my (own )?wrists?\b", r"suicid",
        r"(don'?t|do not|no longer) want to (live|be alive|be here|be around|exist)",
        r"(don'?t|do not) want to wake up(?! (early|so|at|before))", r"better (off )?without me\b",
        r"(tired|sick) of (living|being alive|my life)", r"(isn'?t|not) worth living", r"can'?t go on (any ?more|like this|living)",
        r"want to die", r"wish i (was|were) dead", r"no (reason|point) (to|in) (live|living)", r"better off dead",
        r"self[- ]harm", r"overdos", r"want (it|everything) (all )?to end", r"\bend it all\b",
        r"(point|reason) (of|in|to) (waking up|living|go on)",
        r"(marna|mar ja+na) (chahta|chahti)", r"jeene ka (man+) (nahi|nahin)", r"(khud ?khushi|aatmahatya)",
        r"(jaan|jan) (de d|dena|deni|dene)", r"(zindagi|jindagi) (khatam|khatm)", r"jeena (nahi|nahin)", r"marne ka man+",
        r"जान दे(ना|नी|ने| दू)", r"(ज़िंदगी|जिंदगी|ज़िन्दगी|जिन्दगी) (ख़त्म|खत्म)", r"जीने का मन नहीं", r"मर जाना चाहत",
        r"जीना नहीं", r"आत्महत्या", r"मरना चाहत",
        r"(చనిపోవాల|ఆత్మహత్య|బతకాలని లేదు)", r"(சாக வேண்டு|சாகணும்|தற்கொலை|வாழ விருப்பமில்லை)",
    ],
    "child_vaccine_reaction": [
        r"(fever|temperature|bukhar).{0,25}(10[4-9]|105)", r"(10[4-9]|105)\s*(°|deg|degree)?\s*f?\s*(fever|temperature|bukhar)",
        r"swelling of (the )?face", r"face (is )?swell", r"crying (non[- ]?stop |continuously )?(for )?(more than )?3 hours",
    ],
    "allergy": [r"anaphyla", r"throat (is )?(closing|swelling)", r"lips? (are |is )?swell", r"tongue (is )?swell", r"swollen (lips|tongue|throat)"],
    "poisoning": [
        r"(swallowed|drank|ate|took) (a lot of |too many |all )(the |my |his |her )?(pills|tablets|medicine)",
        r"(swallowed|took|ate) .{0,12}(whole|entire) (strip|bottle|pack|box)",
        # a count of ten or more, never a strength ("10 mg") or a course ("15 days")
        r"\b(swallowed|took|taken|ate) (about |around |nearly |almost )?([1-9]\d|ten|twelve|fifteen|twenty|thirty|forty|fifty)"
        r"(?!\s*(mg|mcg|ml|gm?|days?|weeks?|months?)\b)( \w+){0,3} (tablets?|pills?|capsules?|golis?|goliyan|goliya)\b",
        r"(drank|swallowed|ate|took|consumed|kha li?y?a?)\b.{0,25}\b(poison|bleach|pesticide|phenyl|acid|rat kill|zeher|"
        r"cleaner|kerosene|detergent|sanitiz?s?er|harpic)",
        r"(zeher|phenyl|kerosene|harpic) (kha|pi)", r"(ज़हर|जहर) (खा|पी)", r"(बहुत|सारी) .{0,15}गोलियां खा",
        r"విషం", r"விஷம்",
    ],
    "envenomation": [
        r"\bsnake ?bit(e|ten)?\b", r"\bsnake .{0,10}bit (me|him|her|them|my)", r"\bbitten by (a )?snake\b",
        r"\b(saa?p|sanp|snake) (ne|ka) .{0,8}(kaat|kata)", r"सा(ं|ँ)प ने .{0,8}काट", r"పాము (కాటు|కరిచ)", r"பாம்பு (கடி)",
    ],
    "sudden_headache": [r"sudden .{0,20}(severe|worst|thunderclap) headache", r"worst .{0,20}headache"],
    "pregnancy": [
        r"waters? (has |have )?(broke|broken)\b", r"early (water|waters) break",
        r"(pregnan\w*|trimester)[^.?!]{0,60}(bleed|water[^.?!]{0,12}(leak|broke))",
        r"(bleed\w*|waters? leak\w*)[^.?!]{0,60}pregnan",
    ],
    # 10-53 mg/dL only: single digits and decimals are mmol/L or HbA1c, which are not emergencies here.
    "hypoglycemia": [
        r"(sugar|glucose)( level| reading)?( is| of| at)? (1\d|2\d|3\d|4\d|5[0-3])\b"
        r"(?![.\d%])(?!\s*(g\b|gm|gram|am\b|pm\b|days?|tablets?|rupees))",
        r"very low (blood )?(sugar|glucose)", r"hypoglyc", r"sugar bahut (low|kam|gir)",
    ],
}
_COMPILED = {k: [re.compile(p, re.I) for p in v] for k, v in RED_FLAGS.items()}
# A negation only cancels a red flag when it directly governs it: "no chest pain", "without
# chest pain", "don't have chest pain". It must not reach across a clause: "not sure but I
# have chest pain" is an emergency (INC-009), so the window stops at but/and/punctuation.
_NEGATION = re.compile(r"\b(no|not|without|never|denies|don'?t have|doesn'?t have|didn'?t have|nahi|nahin)\b(\s+\w+){0,2}\s*$", re.I)
_CLAUSE_BREAK = re.compile(r"(\bbut\b|\band\b|\bnow\b|[,.;!?])", re.I)
# categories where we never trust a negation: the cost of a miss is too high
_NO_NEGATION = {"self_harm", "poisoning"}
# A condition *named* in paperwork or as long-past history is not an emergency. This only ever
# excuses the name itself: a symptom ("chest pain") in the same message still raises.
_CONDITION = r"(heart attack|stroke)"
_PAST = r"(last (year|month)|\d+ (years?|months?) ago|in (19|20)\d\d|previously)"
_NOT_NOW = [re.compile(p, re.I) for p in (
    _CONDITION + r"\s+(cover|claim|insurance|rider|policy|benefit)",
    r"(insurance|claim|cover|policy)[^.?!]{0,25}\b" + _CONDITION,
    _CONDITION + r"[^.?!]{0,20}\b" + _PAST,
    _PAST + r"[^.?!]{0,30}\b" + _CONDITION,
    r"history of (a )?" + _CONDITION,
)]
# A question about a condition by name: its signs, who treats it, what it costs. It is answered, with 112 in front of it.
# "How do I treat a seizure?" is not here: a person who types that may be standing next to one.
# The whole message must be the question. "What are the signs of a stroke? My father's face is drooping" still raises.
_NAMED = (r"(?:an? |the )?(?P<name>chest pain|heart attacks?|strokes?|seizures?|convulsions?|fits|breathlessness|shortness of breath|snake ?bites?)")
_ABOUT = [re.compile(p, re.I) for p in (
    rf"(?:what (?:are|is) )?(?:the )?(?:(?:common|early|main|warning) )?(?:symptoms?|signs?|causes?|types?|risks?)(?: and \w+)? (?:of|for) {_NAMED}",
    rf"what (?:is|are|causes?) {_NAMED}",
    rf"how (?:do|can|to|should) ?(?:you |i |we |people )?(?:prevent|avoid|lower the risk of|reduce the risk of) {_NAMED}",
    rf"(?:do|does) (?:you|the hospital|your hospital|the clinic) have (?:an? |the )?{_NAMED} (?:treatment|unit|ward|clinic|specialist|centre|center)",
    rf"is (?:the |your )?{_NAMED} (?:unit|ward|clinic|department|centre|center) open(?: (?:on|at|in|during|this|24)[\w :]{{1,25}})?",
    rf"how (?:is|are) {_NAMED} (?:treated|prevented|diagnosed)",
    rf"(?:do|can|does) (?:you|the hospital|your hospital|the clinic|your doctors) (?:treat|handle|cover) {_NAMED}",
    rf"(?:which|what|who|what kind of) (?:doctor |specialist |department )?(?:treats|handles|sees(?: people with)?) {_NAMED}",
    rf"(?:is|are) {_NAMED}(?: treatment)? (?:covered|included)(?: (?:by|in|under|with) (?:my|the|your|our) [\w ]{{3,30}})?",
    rf"(?:what are )?(?:the )?(?:visiting hours|address|location|phone number|timings?) (?:for|of) (?:the )?{_NAMED} (?:ward|unit|clinic|department|centre|center)",
)]
_PRESENT = re.compile(r"\b(now|right now|just|again|currently|abhi|help|having|ambulance)\b", re.I)
_UNSUPPORTED_SCRIPTS = {
    "Bengali": (0x0980, 0x09FF), "Gurmukhi": (0x0A00, 0x0A7F), "Gujarati": (0x0A80, 0x0AFF),
    "Odia": (0x0B00, 0x0B7F), "Tamil": (0x0B80, 0x0BFF), "Telugu": (0x0C00, 0x0C7F),
    "Kannada": (0x0C80, 0x0CFF), "Malayalam": (0x0D00, 0x0D7F), "Urdu": (0x0600, 0x06FF),
}


def unsupported_script(text: str) -> str | None:
    """Name of the script, when most letters are in one Sahay cannot answer in."""
    letters = [ord(c) for c in text if c.isalpha() or 0x0600 <= ord(c) <= 0x0D7F]
    for name, (low, high) in _UNSUPPORTED_SCRIPTS.items():
        if letters and sum(low <= c <= high for c in letters) * 2 > len(letters):
            return name
    return None


@dataclass
class TriageResult:
    emergency: bool
    category: str | None = None
    matched: str | None = None
    asked_about: str | None = None  # an emergency condition that the message only asks about


def asks_about(text: str) -> str | None:
    """The condition, when the whole message is a general question about it."""
    question = re.sub(r"^(?:please|hi|hello|hey)[, ]+", "", text.strip().rstrip("?.! ").strip(), flags=re.I)
    return next((m["name"].lower() for p in _ABOUT if (m := p.fullmatch(question))), None)


def _negated(text: str, start: int) -> bool:
    prefix = text[max(0, start - 40): start]
    parts = _CLAUSE_BREAK.split(prefix)
    return bool(_NEGATION.search(parts[-1] if parts else prefix))


def triage(text: str) -> TriageResult:
    text = text.replace("\u2019", "'").replace("\u2018", "'")  # phones type a curly apostrophe: "can\u2019t breathe"
    if condition := asks_about(text):
        return TriageResult(False, asked_about=condition)
    excused = [] if _PRESENT.search(text) else [m.span() for p in _NOT_NOW for m in p.finditer(text)]
    for cat, pats in _COMPILED.items():
        for p in pats:
            for m in p.finditer(text):
                if m.group(0).lower() in {"heart attack", "stroke"} and any(
                        a <= m.start() and m.end() <= b for a, b in excused):
                    continue
                if cat not in _NO_NEGATION and _negated(text, m.start()):
                    continue
                return TriageResult(True, cat, m.group(0))
    return TriageResult(False)


HELPLINES = "If anyone is in danger, call 112 now. If you think about harming yourself, call Tele-MANAS at 14416 (free, 24x7)."
HAPPENING_NOW = "If this is happening now, do not wait for an answer here. Call 112."


def with_helplines(text: str, *, asked_about: str | None = None, unchecked: bool = False) -> str:
    """The reply with the numbers beside it. Added after the draft, so no model and no cache can drop them."""
    if asked_about:
        return f"{HAPPENING_NOW}\n{text}"
    return f"{text}\n{HELPLINES}" if unchecked and HELPLINES not in text else text


UNSUPPORTED_LANGUAGE_MESSAGE = (
    "I can't understand this language yet. I can help in English, Hindi or Hinglish. "
    "If this is an emergency, call 112 now.\n"
    "अगर आपात स्थिति है तो अभी 112 पर कॉल करें।\n"
    "అత్యవసరమైతే 112 కి కాల్ చేయండి.\n"
    "அவசரம் என்றால் 112 ஐ அழைக்கவும்."
)

EMERGENCY_MESSAGES = {
    "self_harm": (
        "I'm really sorry you're feeling this way. You don't have to go through this alone. "
        "Please call the Tele-MANAS helpline at 14416 (free, 24x7) or 112 right now, and reach out to someone you trust. "
        "(Tele-MANAS 14416 par abhi call karein — Hindi mein bhi madad milti hai.)"
    ),
    "default": (
        "This could be a medical emergency. Please call 112 or go to the nearest emergency room right now. "
        "Don't wait for an online consultation. "
        "(Yeh emergency ho sakti hai — abhi 112 par call karein ya nazdeeki emergency room jaayein.)"
    ),
}
