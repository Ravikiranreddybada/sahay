"""Reports about an organisation, made by hand and on a schedule, and the staff questions that run by themselves."""

import csv
import io
import json
import time
from datetime import date, datetime

import pytest

from sahay.reports import organisation
from sahay.store.tenant import org_scope
from sahay.tenancy import jobs, schedules
from sahay.tenancy.clock import INDIA, Period, ending, last_complete
from tests.test_client_connections import patient_of
from tests.test_live_people import add, new_client
from tests.test_live_people import client as client  # noqa: F401 - fixture
from tests.test_staff_apps import finish, with_app
from tests.test_staff_apps import model as model  # noqa: F401 - fixture
from tests.test_staff_apps import outside as outside  # noqa: F401 - fixture


class Mail:
    ready = True

    def __init__(self):
        self.sent = {}
        self.fail = 0

    async def send(self, to, letter, *, kind, user_id=None, dedupe_key=None):
        if self.fail:
            self.fail -= 1
            raise RuntimeError("queue is down")
        self.sent.setdefault(dedupe_key, (to, letter.text()))
        return "queued"


@pytest.mark.parametrize(("every", "day", "first", "last"), [
    ("day", "2026-12-25", "2026-12-24", "2026-12-24"), ("week", "2026-12-28", "2026-12-21", "2026-12-27"),
    ("week", "2026-12-27", "2026-12-14", "2026-12-20"), ("month", "2027-01-01", "2026-12-01", "2026-12-31"),
    ("month", "2028-03-15", "2028-02-01", "2028-02-29")])
def test_a_period_is_whole_and_over(every, day, first, last):
    assert ending(every, date.fromisoformat(day)) == Period(date.fromisoformat(first), date.fromisoformat(last))


def test_a_week_is_ready_at_seven_on_monday_in_india():
    assert last_complete("week", datetime(2026, 12, 28, 6, 59, tzinfo=INDIA)).last == date(2026, 12, 20)
    assert last_complete("week", datetime(2026, 12, 28, 7, 0, tzinfo=INDIA)).last == date(2026, 12, 27)


def put(client, table, columns, rows):  # noqa: F811
    sql = client.app.state.agent.deps.sql

    async def run():
        for db, org_id, values in rows:
            with org_scope(org_id):
                await sql.execute(db, f"INSERT INTO {table} ({columns}) VALUES ({','.join('?' * len(values))})", values)
    client.portal.call(run)


def chats(client, org_id, sub, when, intents):  # noqa: F811
    rows = []
    for i, intent in enumerate(intents):
        body = {"started_at": when, "thread_id": f"t{i}", "meta": {"intent": intent, "abstained": intent == "policy_faq"},
                "totals": {"latency_ms": 5, "cost_usd": 0}, "spans": [], "query": "PRIVATE QUESTION"}
        rows.append(("traces", org_id, (f"{sub}-{when}-{i}", f"t{i}", sub, "PRIVATE QUESTION", when, intent, 5, 0, 1, json.dumps(body))))
    put(client, "traces", "trace_id, thread_id, user_id, query, started_at, intent, latency_ms, cost_usd, grounded, body", rows)


def sub_of(client, headers):  # noqa: F811
    from sahay.auth import verify_principal
    return verify_principal(client.app.state.settings, headers["Authorization"].removeprefix("Bearer ")).sub


def test_the_numbers_are_of_this_client_and_this_week_only(client):  # noqa: F811
    org_id, owner = new_client(client, "Count Hospital", "o@count.test")
    other_id, _ = new_client(client, "Else Hospital", "o@else.test")
    mine, theirs = sub_of(client, patient_of(client, org_id, "p@count.test")), sub_of(client, patient_of(client, other_id, "p@else.test"))
    week = last_complete("week")
    chats(client, org_id, mine, week.start, ["health_records", "health_records", "policy_faq", "emergency"])
    chats(client, org_id, mine, week.end - 1, ["human_agent"])
    chats(client, org_id, mine, week.end, ["chitchat"])
    chats(client, org_id, mine, week.start - 1, ["chitchat"])
    chats(client, other_id, theirs, week.start, ["chitchat"] * 3)
    made = client.post("/v1/org/work-reports", headers=owner, json={"every": "week"})
    report = client.get(f"/v1/org/work-reports/{made.json()['report_id']}", headers=owner)
    assert report.json()["chats"] == {"questions": 5, "conversations": 4, "answered": 2, "to_a_person": 2, "not_known": 1, "emergencies": 1}
    assert report.json()["before"]["questions"] == 1 and report.json()["topics"][0] == {"label": "Medicines and records", "questions": 2}
    assert "PRIVATE" not in report.text and mine not in report.text
    again = client.post("/v1/org/work-reports", headers=owner, json={"every": "week"})
    assert again.json() == made.json() and len(client.get("/v1/org/work-reports", headers=owner).json()["reports"]) == 1


def test_only_managers_make_reports_and_no_other_client_reads_them(client):  # noqa: F811
    _, owner = new_client(client, "Lock Hospital", "o@lock.test")
    staff = add(client, owner, "s@lock.test", "staff")
    _, other = new_client(client, "Key Hospital", "o@key.test")
    assert client.post("/v1/org/work-reports", headers=staff, json={"every": "week"}).status_code == 403
    report_id = client.post("/v1/org/work-reports", headers=owner, json={"every": "month"}).json()["report_id"]
    path = f"/v1/org/work-reports/{report_id}"
    assert [client.get(path, headers=h).status_code for h in (staff, other)] == [200, 404]
    assert client.get(f"{path}/csv", headers=other).status_code == 404


def test_the_csv_has_the_numbers_and_no_formula(client):  # noqa: F811
    _, owner = new_client(client, "Sheet Hospital", "o@sheet.test")
    report_id = client.post("/v1/org/work-reports", headers=owner, json={"every": "week"}).json()["report_id"]
    got = client.get(f"/v1/org/work-reports/{report_id}/csv", headers=owner)
    assert got.headers["content-disposition"].startswith('attachment; filename="sahay-report-')
    assert ["Questions", "0"] == list(csv.reader(io.StringIO(got.text.lstrip("\ufeff"))))[4][:2]
    report = client.get(f"/v1/org/work-reports/{report_id}", headers=owner).json()
    for bad in ("=1+1", "+1", "-1", "@SUM(A1)", "\t=1"):
        rows = list(csv.reader(io.StringIO(organisation.to_csv({**report, "organisation": bad}))))
        assert rows[0][1] == "'" + bad


def back(client, schedule_id):  # noqa: F811
    """Make a schedule due: it was last done long ago."""
    sql = client.app.state.agent.deps.sql
    client.portal.call(sql.execute, "domain", "UPDATE schedules SET done_day='2020-01-01', ran_at=NULL, tries=0 WHERE schedule_id=?", (schedule_id,))


def run(client, mail):  # noqa: F811
    return client.portal.call(jobs.run_once, client.app.state.agent.deps, mail, client.app.state.settings)


@pytest.fixture
def mail(client, monkeypatch):  # noqa: F811
    fake = Mail()
    monkeypatch.setattr(client.app.state.channels, "email", fake)
    return fake


def test_a_scheduled_report_is_sent_once_for_a_period(client, mail):  # noqa: F811
    _, owner = new_client(client, "Clock Hospital", "o@clock.test")
    add(client, owner, "a@clock.test", "admin")
    add(client, owner, "s@clock.test", "staff")
    made = client.post("/v1/org/work-reports/schedules", headers=owner, json={"every": "week", "who": "managers"}).json()
    run(client, mail)
    assert mail.sent == {}  # the week that was over before the schedule is not sent
    back(client, made["id"])
    mail.fail = 1
    run(client, mail)
    assert mail.sent == {}
    client.portal.call(client.app.state.agent.deps.sql.execute, "domain", "UPDATE schedules SET ran_at=ran_at-1000 WHERE schedule_id=?", (made["id"],))
    run(client, mail)
    run(client, mail)
    assert sorted(to for to, _ in mail.sent.values()) == ["a@clock.test", "o@clock.test"]
    assert all("view=orgreport" in text and "Questions" not in text for _, text in mail.sent.values())
    assert len(client.get("/v1/org/work-reports", headers=owner).json()["reports"]) == 1


def test_a_schedule_ends_with_its_maker(client, mail):  # noqa: F811
    org_id, owner = new_client(client, "Gone Hospital", "o@gone.test")
    admin = add(client, owner, "a@gone.test", "admin")
    made = client.post("/v1/org/work-reports/schedules", headers=admin, json={"every": "week"}).json()
    client.portal.call(client.app.state.agent.deps.sql.execute, "domain", "UPDATE org_people SET role='staff' WHERE email='a@gone.test'", ())
    back(client, made["id"])
    run(client, mail)
    assert mail.sent == {}
    left = client.portal.call(client.app.state.agent.deps.sql.fetch, "domain", "SELECT * FROM schedules WHERE org_id=?", (org_id,))
    assert left == []


def test_no_schedule_when_e_mail_cannot_leave(client):  # noqa: F811
    _, owner = new_client(client, "Mute Hospital", "o@mute.test")
    refused = client.post("/v1/org/work-reports/schedules", headers=owner, json={"every": "week"})
    assert refused.status_code == 409 and "cannot send e-mail" in refused.json()["detail"]


def test_a_scheduled_question_reads_and_cannot_send(client, outside, model, mail):  # noqa: F811
    org_id, owner, conn = with_app(client, "Morning Hospital")
    staff = add(client, owner, "s@morning.test", "staff")
    finish(client, outside, owner, conn)
    made = client.post("/v1/org/apps/schedules", headers=owner, json={"question": "What changed in my mail?", "every": "day"}).json()
    back(client, made["id"])
    model.steps = [("send_message", {"to": ["x@x.test"], "subject": "s", "body": "b"}), ("search_threads", {"query": "is:unread"}), "The meeting moved."]
    run(client, mail)
    got = client.get("/v1/org/apps/schedules", headers=owner).json()["schedules"][0]
    assert (got["question"], got["answer"]) == ("What changed in my mail?", "The meeting moved.") and got["ran_at"] > time.time() - 60
    assert outside.sent == [] and "send_message" not in {f["name"] for f in model.seen[0]["tools"][0]["functionDeclarations"]}
    assert client.get("/v1/org/apps/schedules", headers=staff).json()["schedules"] == []
    assert client.delete(f"/v1/org/apps/schedules/{made['id']}", headers=staff).status_code == 404
    raw = client.portal.call(client.app.state.agent.deps.sql.fetch, "domain", "SELECT question, answer FROM schedules WHERE org_id=?", (org_id,))
    assert "meeting" not in json.dumps(raw) and "mail" not in json.dumps(raw)


def test_one_person_has_a_limit_of_schedules(client, mail):  # noqa: F811
    _, owner = new_client(client, "Many Hospital", "o@many.test")
    codes = [client.post("/v1/org/apps/schedules", headers=owner, json={"question": "What is new?", "every": "day"}).status_code
             for _ in range(schedules.MAX_FOR_ONE + 1)]
    assert codes == [201] * schedules.MAX_FOR_ONE + [409]


def test_erasure_removes_the_questions_of_a_person_and_their_name_on_reports(client, mail):  # noqa: F811
    from types import SimpleNamespace

    from sahay.store.erasure import StaffApps
    org_id, owner = new_client(client, "Erase Hospital", "o@erase.test")
    client.post("/v1/org/apps/schedules", headers=owner, json={"question": "What is new?", "every": "day"})
    client.post("/v1/org/work-reports", headers=owner, json={"every": "week"})
    sql = client.app.state.agent.deps.sql
    client.portal.call(StaffApps().erase, SimpleNamespace(sql=sql, user_id=sub_of(client, owner)))
    assert client.portal.call(sql.fetch, "domain", "SELECT * FROM schedules WHERE org_id=?", (org_id,)) == []
    assert client.portal.call(sql.fetch, "domain", "SELECT made_by FROM org_reports WHERE org_id=?", (org_id,)) == [{"made_by": ""}]
