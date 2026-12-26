"""A person books, moves and cancels in normal words. They choose one exact time, and nothing changes before a yes."""

from __future__ import annotations

from datetime import timedelta

import pytest

from sahay.agent import appointments as ap
from sahay.tenancy.clock import now_india
from tests.test_tenancy import ask, client, confirm, login  # noqa: F401

TODAY = now_india().date()


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


SLOTS = [{"slot_id": "S-201", "doctor": "Dr. Ishaan Varma", "time": f"{day(1)} 10:00", "fee": 900, "mode": "in_clinic"},
         {"slot_id": "S-202", "doctor": "Dr. Ishaan Varma", "time": f"{day(1)} 16:30", "fee": 900, "mode": "video"},
         {"slot_id": "S-203", "doctor": "Dr. Ishaan Varma", "time": f"{day(2)} 11:30", "fee": 900, "mode": "in_clinic"},
         {"slot_id": "S-204", "doctor": "Dr. Ishaan Varma", "time": f"{day(3)} 17:00", "fee": 900, "mode": "video"}]
FOUND = [{"tool": "search_doctor_slots", "result": {"slots": SLOTS}}]
OFFER = ap.next_offer(None, FOUND, abstained=False)


def picked(said: str, offer=OFFER):
    got = ap.request(said, offer, "consult_booking")
    return got[2] if isinstance(got, tuple) else got


@pytest.mark.parametrize(("said", "slot"), [
    ("Book the 10:00 one", "S-201"), ("book the 10 am one please", "S-201"), ("the first one is fine", "S-201"), ("10", "S-201"),
    ("4:30 works", "S-202"), ("the evening one", "S-202"), ("I’ll take the 4.30 pm slot", "S-202"), ("the video one tomorrow", "S-202"),
    ("kal subah wala", "S-201"), ("कल सुबह वाला बुक करो", "S-201"), ("parso wala theek hai", "S-203"), ("dusra wala", "S-202"),
    ("second one", "S-202"), ("5 pm please", "S-204"), ("S-203", "S-203"), ("the earliest please", "S-201"), ("shaam 4:30 baje", "S-202"),
])
def test_normal_words_choose_the_right_time(said, slot):
    assert picked(said) == {"slot_id": slot}


@pytest.mark.parametrize("said", [
    "don't book it", "not the 10:00 one", "what does the 4:30 one cost?", "book the 10:00 one for my father", "is 10:00 too early for a scan",
    "the 10:00 one, and what are the visiting hours?", "thanks", "ok", "find a dermatologist", "10:00 nahi",
])
def test_anything_more_than_a_choice_is_left_to_the_model(said):
    assert picked(said) is None


@pytest.mark.parametrize("said", ["yes, book that one for me", "book it", "tomorrow", "Dr Varma please", "9:15", "S-999"])
def test_an_unclear_or_closed_time_is_asked_again(said):
    reply = picked(said)
    assert isinstance(reply, ap.Reply) and "S-201" in reply.text and reply.offer


def test_a_vague_yes_needs_a_fresh_list_and_a_list_of_one_is_clear():
    older = ap.next_offer(OFFER, [], abstained=False)
    assert picked("book it", older) is None and picked("the 10:00 one", older) == {"slot_id": "S-201"}
    assert picked("book it", {**OFFER, "items": SLOTS[:1]}) == {"slot_id": "S-201"}


def test_an_offer_ends_after_three_turns_or_one_write():
    offer = OFFER
    for _ in range(ap.KEEP_TURNS - 1):
        offer = ap.next_offer(offer, [], abstained=False)
        assert offer and not ap.choices(offer)
    assert ap.next_offer(offer, [], abstained=False) is None
    booked = [{"tool": "book_consultation", "result": {"booking_id": "BKG-1"}}]
    declined = [{"tool": "book_consultation", "result": {"status": "not_performed"}}]
    assert ap.next_offer(OFFER, booked, abstained=False) is None and ap.next_offer(OFFER, declined, abstained=False)


def test_an_answer_without_times_gets_them_and_others_stay():
    draft = {"answer": "The soonest is Dr. Ishaan Varma [tool:search_doctor_slots].", "citations": ["tool:search_doctor_slots"], "abstained": False}
    shown = ap.show_slots(draft, FOUND)
    assert "S-201" in shown["answer"] and "S-202" in shown["answer"] and "S-201" not in draft["answer"]
    for other, results in [({**draft, "answer": "Take S-201."}, FOUND), ({**draft, "abstained": True}, FOUND), (draft, [])]:
        assert ap.show_slots(other, results) == other


def test_a_model_may_only_choose_what_was_offered():
    assert ap.chosen("the cheaper morning slot", None, OFFER, [], "S-201")
    assert not ap.chosen("the cheaper morning slot", None, OFFER, [], "S-999")
    assert not ap.chosen("please do not book S-201", None, OFFER, [], "S-201")
    assert not ap.chosen("book a heart doctor", None, None, FOUND, "S-201")
    assert ap.trusted("shift my visit", None, {"booking_id": "BKG-123456", "slot_id": "S-1"}) == {}
    assert ap.trusted("cancel bkg-123456", None, {"booking_id": "BKG-123456"}) == {"booking_id": "BKG-123456"}


# ---------------------------------------------------------------- the whole path, in one organisation

def booked(client, member, words: str, thread: str) -> dict:  # noqa: F811
    listed = ask(client, member, "Find a cardiologist", thread)
    assert len(listed["choices"]) == 3 and listed["choices"][0]["send"].startswith("Book slot S-"), listed["answer"]
    card = ask(client, member, words, thread)
    assert card["status"] == "needs_confirmation", card["answer"]
    return confirm(client, member, thread)


def test_a_visit_is_booked_moved_and_cancelled_in_normal_words(client):  # noqa: F811
    _, member = login(client, "sunrise")
    done = booked(client, member, "the first one is fine", "words")
    assert "BKG-" in done["answer"], done["answer"]
    moving = ask(client, member, "can you move my appointment", "words")
    assert moving["status"] != "needs_confirmation" and moving["choices"][0]["action"] == "Move", moving["answer"]
    assert ask(client, member, "the first one", "words")["status"] == "needs_confirmation"
    assert "Moved" in confirm(client, member, "words")["answer"]
    assert ask(client, member, "cancel my appointment", "words")["status"] == "needs_confirmation"
    assert "Cancelled" in confirm(client, member, "words")["answer"]
    assert "no appointments" in ask(client, member, "cancel my appointment", "words")["answer"]


def test_a_no_on_the_card_changes_nothing(client):  # noqa: F811
    _, member = login(client, "sunrise")
    ask(client, member, "Find a cardiologist", "no")
    assert ask(client, member, "the second one", "no")["status"] == "needs_confirmation"
    assert "BKG-" not in confirm(client, member, "no", approved=False)["answer"]
    assert "no appointments" in ask(client, member, "Show my appointments", "no")["answer"]


def test_two_visits_are_asked_about_and_one_is_chosen(client):  # noqa: F811
    _, member = login(client, "sunrise")
    booked(client, member, "the first one", "two")
    booked(client, member, "the first one", "two")
    which = ask(client, member, "cancel my appointment", "two")
    assert which["status"] != "needs_confirmation" and len(which["choices"]) == 2, which["answer"]
    card = ask(client, member, "the second one", "two")
    assert card["status"] == "needs_confirmation" and "Cancel" in card["answer"]


def test_an_offer_belongs_to_one_thread(client):  # noqa: F811
    _, member = login(client, "sunrise")
    ask(client, member, "Find a cardiologist", "mine")
    assert ask(client, member, "the first one", "other")["status"] != "needs_confirmation"


BOOKED = {"booking_id": "BKG-1", "doctor": "Dr. Ishaan Varma", "time": f"{day(1)} 10:00", "mode": "in_clinic"}


async def after_the_model_chose(tool: str, said: str, booked=(BOOKED,), **args):
    """What the person sees when the model read the message and chose the tool."""
    async def run(name, _args):
        return {"tool": name, "result": {"appointments": list(booked)} if name == "list_appointments" else {"slots": SLOTS[1:]}}
    return await ap.prepare(run, tool, args, said)


@pytest.mark.parametrize(("said", "slot"), [
    ("would half the family be able to join if we made it 4:30", "S-202"), ("honestly the day after tomorrow suits my work better", "S-203"),
    ("office mein kaam hai, parso rakh lo", "S-203"), ("something came up, any chance of 5 pm", "S-204"),
])
async def test_a_new_time_is_read_from_any_wording_once_the_model_chose_the_tool(said, slot):
    card = await after_the_model_chose(ap.MOVE_TOOL, said)
    assert isinstance(card, ap.Card) and card.args == {"booking_id": "BKG-1", "slot_id": slot}


@pytest.mark.parametrize("said", ["10:00 is not good for me", "I would like some other time", "not 4:30, something else"])
async def test_a_refused_time_is_never_taken_as_the_new_one(said):
    reply = await after_the_model_chose(ap.MOVE_TOOL, said)
    assert isinstance(reply, ap.Reply) and reply.offer["tool"] == ap.MOVE_TOOL and len(reply.offer["items"]) == 3


async def test_a_cancel_in_any_wording_names_one_visit_or_asks():
    other = {**BOOKED, "booking_id": "BKG-2", "doctor": "Dr. Sara Khan", "time": f"{day(2)} 12:00"}
    one = await after_the_model_chose(ap.CANCEL_TOOL, "get rid of the thing with Dr Khan", (BOOKED, other))
    assert isinstance(one, ap.Card) and one.args == {"booking_id": "BKG-2"}
    assert isinstance(await after_the_model_chose(ap.CANCEL_TOOL, "something came up, call it off", (BOOKED, other)), ap.Reply)


def test_times_that_the_model_read_itself_can_be_chosen():
    from sahay.agent import appointments

    slot = {"slot_id": "S-202", "doctor": "Dr. Ishaan Varma", "time": "2026-12-26 16:30", "mode": "video", "fee": 900}
    read_by_model = [{"tool": appointments.OPTIONS, "result": {"booking_id": "BKG-1", "slots": [slot]}}]
    offer = appointments.next_offer(None, read_by_model, abstained=False)
    assert appointments.choices(offer)[0]["send"] == "Move appointment BKG-1 to S-202"
    fresh = {"tool": appointments.MOVE_TOOL, "items": [slot], "booking_id": "BKG-9", "left": appointments.KEEP_TURNS + 1}
    assert appointments.next_offer(fresh, read_by_model, abstained=False)["booking_id"] == "BKG-9"
    assert appointments.next_offer(None, read_by_model, abstained=True) is None


@pytest.mark.parametrize(("said", "tool", "args"), [
    ("cancel my appointment BKG-9999 please", ap.CANCEL_TOOL, {"booking_id": "BKG-9999"}),
    ("cancel bkg9999", ap.CANCEL_TOOL, {"booking_id": "BKG-9999"}),
    ("move appointment BKG-1234 to S-202", ap.MOVE_TOOL, {"booking_id": "BKG-1234", "slot_id": "S-202"}),
    ("please book slot S-201 for me", ap.BOOK, {"slot_id": "S-201"}),
    ("I want to book S201", ap.BOOK, {"slot_id": "S-201"}),
])
def test_a_typed_number_is_the_one_that_is_used(said, tool, args):
    assert ap.request(said, None, None) == ("consult_booking", tool, args)


@pytest.mark.parametrize("said", ["show my appointments", "which bookings do i have", "when is my next appointment?"])
def test_a_request_for_the_list_needs_no_model(said):
    assert ap.request(said, None, None) == ("consult_booking", "list_appointments", {})


@pytest.mark.parametrize("said", ["book S-201 for my father", "should I book S-201?", "do not cancel BKG-1234"])
def test_a_typed_number_with_more_around_it_is_left_to_the_model(said):
    assert ap.request(said, None, None) is None


@pytest.mark.parametrize("args", [{}, {"booking_id": "BKG-9999"}])
async def test_a_number_that_is_not_booked_never_reaches_another_visit(args):
    reply = await after_the_model_chose(ap.CANCEL_TOOL, "cancel my appointment BKG-9999 please", **args)
    assert isinstance(reply, ap.Reply) and "couldn't find" in reply.text


@pytest.mark.parametrize(("said", "args"), [
    ("cancel appointment BKG-9998 and BKG-9999", {}),
    ("cancel appointment BKG-9999", {"booking_id": "BKG-1"}),  # the model's choice never beats the typed number
    ("cancel my appointment with Dr Khan", {}),
])
async def test_a_cancel_that_names_another_visit_gives_no_card(said, args):
    reply = await after_the_model_chose(ap.CANCEL_TOOL, said, **args)
    assert isinstance(reply, ap.Reply) and "couldn't find" in reply.text


@pytest.mark.parametrize("said", ["Find a cardiologist in Jaipur", "Book a cardiologist in person"])
def test_a_place_that_is_not_known_is_never_replaced_by_the_clinic_city(said):
    from sahay.llm.offline_llm import extract_entities
    from sahay.tenancy.routing import org_request

    org = {"id": "sunrise", "agents": [], "city": "Bengaluru"}
    assert org_request(said, extract_entities(said), org) is None
