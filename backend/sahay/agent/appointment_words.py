"""What a person means by "the 10:00 one", "kal subah wala" or "move it to the next day".

Every word of the message must be known. One unknown word ("what", "not", "cost", "papa") means that this is not
a plain choice, and the model reads the message instead. So a rule here can never guess past a word it ignored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any

Item = dict[str, Any]  # a slot or an appointment: doctor, time, mode and its number

_HINDI = {
    "कल": "kal", "आज": "aaj", "परसों": "parso", "सुबह": "subah", "दोपहर": "dopahar", "शाम": "shaam", "रात": "raat", "बजे": "baje",
    "पहला": "first", "पहली": "first", "पहले": "first", "दूसरा": "second", "दूसरी": "second", "तीसरा": "third", "तीसरी": "third",
    "वाला": "wala", "वाली": "wali", "वाले": "wale", "बुक": "book", "करो": "karo", "कर": "kar", "दो": "do", "दीजिए": "dijiye", "हाँ": "haan",
    "हां": "haan", "ठीक": "theek", "है": "hai", "का": "ka", "की": "ki", "को": "ko", "मेरी": "my", "मेरा": "my", "अपॉइंटमेंट": "appointment",
    "रद्द": "cancel", "कैंसल": "cancel", "बदल": "badal", "बदलो": "badal",
}
_HOURS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
          "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5, "chhe": 6, "cheh": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
          "gyarah": 11, "barah": 12, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10}
_HOUR = "|".join(_HOURS)
_ORDINALS = {"first": 0, "1st": 0, "pehla": 0, "pehli": 0, "pehle": 0, "second": 1, "2nd": 1, "dusra": 1, "doosra": 1, "dusri": 1, "doosri": 1,
             "third": 2, "3rd": 2, "teesra": 2, "tisra": 2, "teesri": 2, "fourth": 3, "4th": 3, "last": -1, "aakhri": -1, "akhri": -1}
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_PARTS = {"morning": (0, 12), "subah": (0, 12), "afternoon": (12, 17), "dopahar": (12, 17), "dopeher": (12, 17), "noon": (12, 13),
          "evening": (16, 24), "shaam": (16, 24), "sham": (16, 24), "night": (18, 24), "raat": (18, 24)}
_MODES = {"video": "video", "online": "video", "clinic": "in_clinic", "in-clinic": "in_clinic", "person": "in_clinic", "in-person": "in_clinic"}
CHOOSE = frozenset("book reserve take confirm choose pick select schedule yes yeah yep haan".split())
CANCEL = frozenset("cancel cancle".split())
MOVE = frozenset("move reschedule change shift postpone prepone badal badlo".split())
NOUNS = frozenset("appointment appointments booking consultation visit".split())
POINTS = frozenset("it that this".split())
_FILLER = CHOOSE | NOUNS | POINTS | frozenset(
    "i i'll i'd ill me my we us our for please pls ok okay sure great good fine perfect works work suits suit is am are the a an one ones slot "
    "slots time timing at on in of to by and then can could you would do will be let's lets just dr doctor doctor's call option number want go "
    "with get give need like prefer now upcoming "
    "karo kar kardo karna do de dijiye dena lena chahiye wala wali wale waala ka ki ke ko hi hai theek thik sahi ji mujhe mera meri".split())
NEGATED = re.compile(r"\b(?:no|not|don'?t|do not|never|neither|except|mat|nahi|nahin|without)\b|नहीं|मत", re.I)


@dataclass(frozen=True)
class Wish:
    """The parts of a message that point at one item."""

    numbers: frozenset[str] = frozenset()
    clock: tuple[int, int | None, bool] | None = None  # hour, minute, and whether am or pm is certain
    day: date | None = None
    days_later: int | None = None  # "the next day": counted from the appointment that moves
    weekday: int | None = None
    month_day: tuple[int | None, int] | None = None
    hours: tuple[int, int] | None = None
    mode: str | None = None
    names: frozenset[str] = frozenset()
    place: int | None = None
    earliest: bool = False
    words: frozenset[str] = field(default_factory=frozenset)

    @property
    def points(self) -> bool:
        return any(v is not None for v in (self.clock, self.day, self.days_later, self.weekday, self.month_day, self.hours, self.mode, self.place)) \
            or bool(self.numbers or self.names or self.earliest)


def moment(item: Item) -> datetime | None:
    try:
        return datetime.strptime(str(item.get("time", ""))[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def number_of(item: Item) -> str:
    return str(item.get("slot_id") or item.get("booking_id") or "").upper()


def _spoken_hours(low: str) -> str:
    """"paanch baje" as "5 baje", "saadhe chaar baje" and "half past four" as "4:30". Only beside a word that means a time."""
    low = re.sub(rf"\b(?:half past|half|s[a]+dhe) ({_HOUR}|\d{{1,2}})(?!\S)(?: (?:baje|o'clock))?", lambda m: f"{_HOURS.get(m[1]) or m[1]}:30", low)
    return re.sub(rf"(?<!\S)({_HOUR}) (बजे|baje|o'clock|am|pm)(?!\S)", lambda m: f"{_HOURS[m[1]]} {m[2]}", low)


def _clean(text: str) -> str:
    low = _spoken_hours(text.lower().replace("\u2019", "'").replace("\u0964", " "))
    low = re.sub(r"\b([ap])\.m\b\.?", r"\1m", low)
    return " ".join(_HINDI.get(w, w) for w in re.sub(r"[?!,;\"()]|\.(?!\d)", " ", low).split())


def read(text: str, today: date, items: list[Item], extra: frozenset[str] = frozenset(), *, loose: bool = False) -> Wish | None:
    """The wish in a message, or None when a word in it is not understood.

    ``loose`` skips unknown words. It is only for a message that the model read already, where the tool is known and
    a card still shows the exact appointment and time before the person says yes."""
    wish, rest = Wish(), f" {_clean(text)} "

    def cut(pattern: str) -> re.Match[str] | None:
        nonlocal rest
        if match := re.search(pattern, rest):
            rest = f"{rest[:match.start()]} {rest[match.end():]}"
        return match

    numbers: set[str] = set()
    while match := cut(r"\b(s|bkg)[- ]?(\d{1,8})\b"):
        numbers.add(f"{match[1].upper()}-{match[2]}")
    wish = replace(wish, numbers=frozenset(numbers))
    if match := cut(r"\b(\d{4})-(\d{2})-(\d{2})\b"):
        try:
            wish = replace(wish, day=date(int(match[1]), int(match[2]), int(match[3])))
        except ValueError:
            return None
    months = "|".join(_MONTHS)
    if match := cut(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({months})[a-z]*\b"):
        wish = replace(wish, month_day=(_MONTHS.index(match[2]) + 1, int(match[1])))
    elif match := cut(rf"\b({months})[a-z]* (\d{{1,2}})(?:st|nd|rd|th)?\b"):
        wish = replace(wish, month_day=(_MONTHS.index(match[1]) + 1, int(match[2])))
    if match := cut(r"\b(\d{1,2})[:.](\d{2}) ?(am|pm|baje)?\b"):
        wish = replace(wish, clock=_clock(int(match[1]), int(match[2]), match[3]))
    elif match := cut(r"\b(\d{1,2}) ?(am|pm|baje|o'clock)\b"):
        wish = replace(wish, clock=_clock(int(match[1]), None, match[2]))
    if cut(r"\b(?:day after tomorrow|parson?)\b"):
        wish = replace(wish, day=today + timedelta(days=2))
    elif cut(r"\b(?:tomorrow|tmrw|tmr|kal)\b"):
        wish = replace(wish, day=today + timedelta(days=1))
    elif cut(r"\b(?:today|aaj)\b"):
        wish = replace(wish, day=today)
    elif cut(r"\b(?:next|following) day\b") or cut(r"\ba day later\b"):
        wish = replace(wish, days_later=1)
    if match := cut(rf"\b(?:next |this |coming )?({'|'.join(_WEEKDAYS)})\b"):
        wish = replace(wish, weekday=_WEEKDAYS.index(match[1]))
    known = {w for item in items for w in re.findall(r"[a-z]+", str(item.get("doctor", "")).lower()) if w != "dr"}
    left: list[int] = []
    names: set[str] = set()
    words: set[str] = set()
    previous = ""
    for word in rest.split():
        named = word in known or (previous == "dr" and word not in _FILLER | extra)  # "dr khan", who is not in the list
        previous = word
        words.add(word)
        if word in _ORDINALS:
            wish = replace(wish, place=_ORDINALS[word])
        elif word in _PARTS:
            wish = replace(wish, hours=_PARTS[word])
        elif word in _MODES:
            wish = replace(wish, mode=_MODES[word])
        elif word in {"earliest", "soonest"} or (word == "next" and extra):  # "cancel my next appointment"
            wish = replace(wish, earliest=True)
        elif named and not word[0].isdigit():
            names.add(word)
        elif re.fullmatch(r"\d{1,2}(?:th)?", word):
            left.append(int(word.removesuffix("th")))
        elif word not in _FILLER and word not in extra and not loose:
            return None
    if len(left) == 1:  # a bare number is an hour, or a day of the month ("the 27th")
        if f"{left[0]}th" in words:
            wish = replace(wish, month_day=wish.month_day or (None, left[0]))
        else:
            wish = replace(wish, clock=wish.clock or _clock(left[0], None, None))
    elif left:
        return None
    return replace(wish, names=frozenset(names), words=frozenset(words))


def _clock(hour: int, minute: int | None, half: str | None) -> tuple[int, int | None, bool]:
    if half == "pm" and hour < 12:
        hour += 12
    if half == "am" and hour == 12:
        hour = 0
    return hour, minute, half in {"am", "pm"} or hour > 12


def _fits(item: Item, wish: Wish, after: date | None) -> bool:
    if wish.numbers and number_of(item) not in wish.numbers:
        return False
    if wish.mode and item.get("mode") != wish.mode:
        return False
    if wish.names and not wish.names <= set(re.findall(r"[a-z]+", str(item.get("doctor", "")).lower())):
        return False
    at = moment(item)
    if at is None:
        return bool(wish.numbers or wish.mode or wish.names) or not wish.points
    if wish.clock:
        hour, minute, certain = wish.clock
        if (at.hour != hour if certain else at.hour % 12 != hour % 12) or (minute is not None and at.minute != minute):
            return False
    if wish.day and at.date() != wish.day:
        return False
    if wish.days_later and (after is None or at.date() != after + timedelta(days=wish.days_later)):
        return False
    if wish.weekday is not None and at.weekday() != wish.weekday:
        return False
    if wish.month_day and (at.day != wish.month_day[1] or wish.month_day[0] not in {None, at.month}):
        return False
    return not wish.hours or wish.hours[0] <= at.hour < wish.hours[1]


def narrow(items: list[Item], wish: Wish, after: date | None = None) -> list[Item]:
    """The items that fit every part of the wish. An order word ("the second one") counts in what is left."""
    fit = [item for item in items if _fits(item, wish, after)]
    if wish.earliest and fit:
        return [min(fit, key=lambda item: str(item.get("time", "")))]
    if wish.place is not None:
        return [fit[wish.place]] if -len(fit) <= wish.place < len(fit) else []
    return fit
