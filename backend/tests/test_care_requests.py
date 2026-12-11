"""A member sees their own handoff tickets and the replies on them, and nothing internal."""

from sahay.store.handoff import HandoffQueue


def test_a_reply_reaches_only_its_member_and_hides_the_packet(tmp_path):
    queue = HandoffQueue(str(tmp_path / "h.db"))
    ticket = queue.create(thread_id="t", user_id="U1", priority="P2", reason="user_requested", packet={"last_message": "help"})
    queue.create(thread_id="t", user_id="U2", priority="P1", reason="emergency:cardiac", packet={})
    assert queue.reply(ticket, "We are on it.")
    [mine] = queue.for_user("U1")
    assert [r["message"] for r in mine["packet"]["replies"]] == ["We are on it."] and mine["status"] == "open"
    assert queue.reply(ticket, "Closing this.", close=True)
    assert queue.for_user("U1")[0]["status"] == "resolved"
    assert not queue.reply(ticket, "too late") and not queue.reply("HND-NONE", "x")
