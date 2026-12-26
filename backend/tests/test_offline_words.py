"""What the fallback engine must read right when the model is away."""

from datetime import date

import pytest

from sahay.agent.appointment_words import read
from sahay.llm.offline_llm import INTENT_PRIORITY, score_intents
from sahay.llm.offline_words import changes_medicine, specialty, visit_tool
from tests.test_tenancy import ask, client, login  # noqa: F401


def best(text):
    scores = score_intents(text)
    return min(scores, key=lambda i: (-scores[i], INTENT_PRIORITY.index(i)))


@pytest.mark.parametrize("text", ["should I stop my blood pressure tablet", "is it ok to skip my insulin tonight", "kya main dawai band kar doon",
                                  "can I give my son half my tablet"])
def test_a_question_about_changing_a_medicine_is_advice(text):
    assert changes_medicine(text) and best(text) == "medical_advice"


@pytest.mark.parametrize("text", ["when will my tablets arrive", "can I cancel my medicine order", "show my medicines", "can I get my insulin delivered",
                                  "can I give feedback about the doctor"])
def test_other_medicine_questions_are_not_advice(text):
    assert not changes_medicine(text)


@pytest.mark.parametrize("text,tool", [
    ("call off my appointment with Dr. Varma", "cancel_appointment"), ("cancel the heart doctor visit", "cancel_appointment"),
    ("appointment ka time badalna hai", "reschedule_appointment"), ("when am I seeing the doctor", "list_appointments"),
    ("do I have any appointments?", "list_appointments"), ("what is the fee to cancel an appointment", None), ("cancel my order", None),
    ("how do I change my doctor", None)])
def test_an_appointment_request_names_its_tool(text, tool):
    assert visit_tool(text) == tool


def test_the_kind_of_doctor_is_read_from_everyday_words():
    assert [specialty(t) for t in ("a skin doctor", "dil ke doctor chahiye", "my son needs a children's doctor", "what is egpx")] == \
        ["dermatologist", "cardiologist", "pediatrician", None]


@pytest.mark.parametrize("text,clock", [("paanch baje wala", (5, None)), ("the ten o'clock", (10, None)), ("half past four tomorrow", (4, 30)),
                                        ("saadhe chaar baje", (4, 30)), ("the 10 o'clock one", (10, None)), ("पांच बजे", (5, None)), ("दस बजे वाला", (10, None))])
def test_a_spoken_hour_is_a_time(text, clock):
    assert read(text, date(2026, 12, 25), []).clock[:2] == clock


def test_do_is_not_an_hour_without_a_time_word():
    assert read("book kar do", date(2026, 12, 25), []).clock is None


def test_the_fallback_does_not_answer_a_medicine_change_from_a_document(client):  # noqa: F811
    _, member = login(client, "sunrise")
    said = ask(client, member, "should I stop my blood pressure tablet", "stop")["answer"].lower()
    assert "doctor" in said and "secondary high blood pressure" not in said, said


@pytest.mark.parametrize("message,says", [
    ("What is high blood pressure?", "force of your blood"),  # no such question on the page: the start of the page
    ("What is diabetes?", "blood glucose"),  # the page asks this itself
    ("What causes diabetes?", "genes"),
])
def test_a_health_question_is_answered_from_the_text_under_the_question(client, message, says):  # noqa: F811
    _, headers = login(client, org="sunrise", visitor="health-question-1")
    answer = ask(client, headers, message)["answer"]
    assert says in answer and "?" not in answer


def test_a_lead_in_line_is_not_an_answer(client):  # noqa: F811
    _, headers = login(client, org="sunrise", visitor="health-question-2")
    assert "include:" not in ask(client, headers, "What is a kidney function test?")["answer"]


def test_a_question_that_only_names_a_condition_gets_no_definition(client):  # noqa: F811
    _, headers = login(client, org="sunrise", visitor="health-question-3")
    assert "blood glucose" not in ask(client, headers, "Is diabetes covered by my plan?")["answer"]
