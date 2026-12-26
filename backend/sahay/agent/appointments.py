"""Book, move and cancel in normal words. Everything between a request and its confirmation card is here.

A person never needs a number. What was shown is kept as an *offer*: the open times, or the appointments to choose
from. A choice is always one item of that offer, or a number the person typed. The model may choose too, from the same
list only. Nothing is written here: the result is a card, and the card waits for a yes.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Any

from ..llm.slot_text import SHOWN_SLOTS, slot_line, when
from ..tenancy.clock import now_india
from .appointment_words import CANCEL, CHOOSE, MOVE, NEGATED, NOUNS, POINTS, Item, Wish, moment, narrow, number_of, read

SEARCH = "search_doctor_slots"
OPTIONS = "get_reschedule_options"
BOOK, CANCEL_TOOL, MOVE_TOOL = "book_consultation", "cancel_appointment", "reschedule_appointment"
WRITES = frozenset({BOOK, CANCEL_TOOL, MOVE_TOOL})
LIST_TOOL = "list_appointments"
BOOK_VERBS = frozenset({"book", "reserve", "schedule"})
# A question for the list has its own words ("what", "when") that must not count as words of a choice.
LIST_REQUEST = re.compile(
    r"(?:please |can you |could you |i want to |i would like to |i'd like to )*(?:(?:show|list|see|view|check)(?: me)? )?"
    r"(?:my |all my )(?:upcoming )?(?:appointments|bookings|consultations)[?.! ]*"
    r"|(?:what|which) (?:appointments|bookings) do i have[?.! ]*|when is my (?:next )?appointment[?.! ]*", re.I)
KEEP_TURNS = 3  # an offer can be chosen from for this many turns
Direct = tuple[str, str, dict[str, Any]]
Run = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class Card:
    args: dict[str, Any]
    summary: str


@dataclass(frozen=True)
class Reply:
    """An answer without a write: a question with choices, or the reason why nothing can change."""

    text: str
    offer: dict[str, Any] | None = None
    results: list[dict[str, Any]] = field(default_factory=list)


def _offer(tool: str, items: list[Item], booking_id: str | None = None) -> dict[str, Any]:
    return {"tool": tool, "items": items, "booking_id": booking_id, "left": KEEP_TURNS + 1}


# ---------------------------------------------------------------- reading a message

def request(query: str, offer: dict[str, Any] | None, previous_intent: str | None) -> Direct | Reply | None:
    """The tool call a message asks for, a question back, or None when the model must read it."""
    if NEGATED.search(query):
        return None
    if LIST_REQUEST.fullmatch(query.strip()):
        return "consult_booking", LIST_TOOL, {}
    if change := _change(query, about_appointments=previous_intent == "consult_booking"):
        return "consult_booking", *change
    if slot := typed_slot(query):
        return "consult_booking", BOOK, {"slot_id": slot}
    return _choice(query, offer) if offer else None


def _only(numbers: frozenset[str], prefix: str) -> str | None:
    """The one number of this kind, or None when there is none or more than one."""
    found = [n for n in numbers if n.startswith(prefix)]
    return found[0] if len(found) == 1 else None


def typed_slot(query: str) -> str | None:
    """The slot that a person asks to book by its number, with nothing else in the message."""
    wish = read(query, now_india().date(), [])
    if NEGATED.search(query) or wish is None or not wish.words & BOOK_VERBS or len(wish.numbers) != 1:
        return None
    return None if replace(wish, numbers=frozenset()).points else _only(wish.numbers, "S-")


def _change(query: str, *, about_appointments: bool) -> tuple[str, dict[str, Any]] | None:
    """A cancel or a move, with the numbers that the person typed."""
    wish = read(query, now_india().date(), [], extra=CANCEL | MOVE)
    if wish is None:
        return None
    booking = _only(wish.numbers, "BKG-")
    if not (booking or wish.words & NOUNS or (about_appointments and wish.words & POINTS)):
        return None
    args: dict[str, Any] = {"booking_id": booking} if booking else {}
    if wish.words & CANCEL:
        return CANCEL_TOOL, args
    if not wish.words & MOVE:
        return None
    slot = _only(wish.numbers, "S-")
    return MOVE_TOOL, {**args, "slot_id": slot} if slot else args


def _call(offer: dict[str, Any], item: Item) -> Direct:
    args = {"booking_id": item["booking_id"]} if "booking_id" in item else {"slot_id": item["slot_id"]}
    if offer["booking_id"]:
        args = {"booking_id": offer["booking_id"], **args}
    return "consult_booking", offer["tool"], args


def _choice(query: str, offer: dict[str, Any]) -> Direct | Reply | None:
    items = offer["items"]
    wish = read(query, now_india().date(), items)
    if wish is None:
        return None
    if not wish.points:  # "yes, book it": clear only right after the list, and only when the list has one item
        if offer["left"] < KEEP_TURNS or not wish.words & CHOOSE:
            return None
        return _call(offer, items[0]) if len(items) == 1 else _ask("Which one do you want?", offer, items)
    found = narrow(items[:SHOWN_SLOTS], wish) or narrow(items, wish)
    if len(found) == 1:
        return _call(offer, found[0])
    return _ask("More than one fits. Which one do you want?", offer, found) if found else _ask("That one is not open. You can choose from these.", offer, items)


def _ask(lead: str, offer: dict[str, Any], items: list[Item]) -> Reply:
    return Reply("\n".join([lead, *(slot_line(i) for i in items[:SHOWN_SLOTS])]), {**offer, "items": items, "left": KEEP_TURNS + 1})


def chosen(query: str, typed: str | None, offer: dict[str, Any] | None, results: list[dict[str, Any]], slot_id: object) -> bool:
    """May this slot go on a card? Only when the person typed its number, saw it, or described exactly this one of the search."""
    wanted = str(slot_id or "").upper()
    if typed is not None:
        return typed == wanted
    if not wanted or NEGATED.search(query):
        return False
    if offer and offer["tool"] != CANCEL_TOOL and any(number_of(i) == wanted for i in offer["items"]):
        return True
    fresh = found_slots(results)
    wish = Wish(numbers=frozenset({wanted}))
    return len(fresh) == 1 and bool(narrow(fresh, wish))


def trusted(query: str, offer: dict[str, Any] | None, args: dict[str, Any]) -> dict[str, Any]:
    """A model's cancel or move, without any number that the person neither typed nor was offered."""
    seen = {number_of(i) for i in offer["items"]} | {offer["booking_id"]} if offer else set()
    said = query.upper()
    return {k: v for k, v in args.items() if v and (str(v).upper() in said or str(v).upper() in seen)}


# ---------------------------------------------------------------- the card

async def prepare(run: Run, tool: str, args: dict[str, Any], query: str) -> Card | Reply:
    """The card for one write, from the records as they are now."""
    if tool == BOOK:
        return await _book_card(run, args)
    mine = await run(LIST_TOOL, {})
    if mine.get("error"):
        return Reply(f"I couldn't read your appointments: {mine['error']}.", results=[mine])
    booked: list[Item] = (mine.get("result") or {}).get("appointments", [])
    if not booked:
        return Reply("You have no appointments booked here, so there is nothing to change.", results=[mine])
    said = read(query, now_india().date(), [], loose=True) or Wish()
    typed = {n for n in said.numbers if n.startswith("BKG-")}  # what the person typed beats what the model chose
    wanted = typed or ({str(args["booking_id"]).upper()} if args.get("booking_id") else set())
    which, target = _which_and_target(query, tool, booked, known=bool(wanted))
    if wanted:
        found = [b for b in booked if b["booking_id"] in wanted]
    else:
        found = narrow(booked, which) if which.points else booked
        if not found and not which.names:  # "cancel it, I am busy tomorrow": the day names no appointment
            found = booked
    if not found:  # a number or a doctor that is not booked: never another visit in its place
        return Reply("I couldn't find that appointment. These are your appointments.\n" + "\n".join(map(slot_line, booked)),
                     _offer(tool, booked), [mine])
    if len(found) > 1:
        verb = "cancel" if tool == CANCEL_TOOL else "move"
        return Reply("\n".join([f"Which appointment do you want to {verb}?", *(slot_line(b) for b in found[:SHOWN_SLOTS])]), _offer(tool, found), [mine])
    now = found[0]
    head = f"{now['booking_id']} with {now['doctor']} on {now['time']} IST"
    if tool == CANCEL_TOOL:
        return Card({"booking_id": now["booking_id"]}, f"Cancel appointment {head}?")
    return await _move_card(run, args, now, head, target, mine)


async def _book_card(run: Run, args: dict[str, Any]) -> Card | Reply:
    slot = (await run("get_consultation_preview", {"slot_id": args.get("slot_id", "")})).get("result")
    if not slot:
        return Reply("I couldn't load that consultation slot. Please choose an available slot and try again.")
    return Card(args, f"Book {slot['mode'].replace('_', ' ')} consultation with {slot['doctor']} on {slot['time']} IST "
                      f"for {slot['patient']} (account holder), fee ₹{slot['fee']}?")


async def _move_card(run: Run, args: dict[str, Any], now: Item, head: str, target: Wish, mine: dict[str, Any]) -> Card | Reply:
    options = await run(OPTIONS, {"booking_id": now["booking_id"]})
    slots: list[Item] = (options.get("result") or {}).get("slots", [])
    if not slots:
        return Reply(f"{now['doctor']} has no other open time now, so your appointment on {when(now['time'])} stays as it is.", results=[mine, options])
    if wanted := str(args.get("slot_id") or "").upper():
        fit = [s for s in slots if s["slot_id"] == wanted]
    else:
        at = moment(now)
        fit = narrow(slots, target, at.date() if at else None) if target.points else []
    if len(fit) == 1:
        slot = fit[0]
        return Card({"booking_id": now["booking_id"], "slot_id": slot["slot_id"]},
                    f"Move appointment {head} to {slot['doctor']} on {slot['time']} IST, fee ₹{slot['fee']}?")
    lead = (f"Your appointment with {now['doctor']} is on {when(now['time'])}. " if fit or not (target.points or args.get("slot_id"))
            else "That time is not open. ") + "You can move it to one of these times."
    shown = fit or slots
    return Reply("\n".join([lead, *(slot_line(s) for s in shown[:SHOWN_SLOTS])]), _offer(MOVE_TOOL, shown, now["booking_id"]), [mine, options])


def _which_and_target(query: str, tool: str, booked: list[Item], *, known: bool) -> tuple[Wish, Wish]:
    """ "Move my 10:00 appointment to Friday": what stands before "to" names the appointment, what follows is the new time."""
    today, words = now_india().date(), CANCEL | MOVE
    if NEGATED.search(query) or (known and not words & set(query.lower().replace("?", " ").split())):
        return Wish(), Wish()  # "10 am does not suit me" names no new time; or a choice from a list ("the first one"): the call already names the appointment
    def part(text: str) -> Wish:
        return read(text, today, booked, extra=words, loose=True) or Wish()

    if tool == CANCEL_TOOL:
        return part(query), Wish()
    before, _, after = query.rpartition(" to ")
    target = part(after)
    if before and target.points:
        return part(before), target
    whole = part(query)
    return (whole, Wish()) if whole.points and narrow(booked, whole) else (Wish(), whole)


# ---------------------------------------------------------------- what was shown

def found_slots(results: list[dict[str, Any]]) -> list[Item]:
    found = [r["result"].get("slots") for r in results if r["tool"] == SEARCH and r.get("result")]
    return next((s for s in reversed(found) if s), [])


def _options_read(results: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The offer for a move, when the model read the other times itself instead of asking for a move."""
    last = next((r["result"] for r in reversed(results) if r["tool"] == OPTIONS and r.get("result")), None)
    return _offer(MOVE_TOOL, last["slots"], last["booking_id"]) if last and last.get("slots") else None


def show_slots(draft: dict[str, Any], results: list[dict[str, Any]]) -> dict[str, Any]:
    """The same draft, with the open times when the model left them out of its answer."""
    slots = found_slots(results)[:SHOWN_SLOTS]
    if not slots or draft.get("abstained") or any(s["slot_id"] in draft.get("answer", "") for s in slots):
        return draft
    ref = f"tool:{SEARCH}"
    lines = "\n".join(slot_line(s) for s in slots)
    return {**draft, "answer": f"{draft['answer']}\nOpen times [{ref}]:\n{lines}",
            "citations": [*dict.fromkeys([*draft.get("citations", []), ref])]}


def next_offer(offer: dict[str, Any] | None, results: list[dict[str, Any]], *, abstained: bool) -> dict[str, Any] | None:
    """The offer after this turn: used up by a write, replaced by a new search, or one turn older."""
    if any(r["tool"] in WRITES and r.get("result") and r["result"].get("status") != "not_performed" for r in results):
        return None
    if (slots := found_slots(results)) and not abstained:
        offer = _offer(BOOK, slots)
    elif not abstained and not (offer and offer["left"] > KEEP_TURNS):  # an offer made in this turn is already right
        offer = _options_read(results) or offer
    if not offer or offer["left"] <= 1:
        return None
    return {**offer, "left": offer["left"] - 1}


def choices(offer: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The offer of this turn as cards for a screen. Each one sends a message that names its target."""
    if not offer or offer["left"] != KEEP_TURNS:
        return []
    verb = {BOOK: "Book", CANCEL_TOOL: "Cancel", MOVE_TOOL: "Move"}[offer["tool"]]
    return [{"title": i["doctor"], "when": when(i["time"]), "mode": i.get("mode"), "fee": i.get("fee"), "action": verb, "send": _send(offer, i)}
            for i in offer["items"][:SHOWN_SLOTS]]


def _send(offer: dict[str, Any], item: Item) -> str:
    if offer["tool"] == BOOK:
        return f"Book slot {item['slot_id']}"
    if offer["tool"] == CANCEL_TOOL:
        return f"Cancel appointment {item['booking_id']}"
    return f"Move appointment {offer['booking_id']} to {item['slot_id']}" if offer["booking_id"] else f"Move appointment {item['booking_id']}"
