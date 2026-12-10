from __future__ import annotations

from cryptography.fernet import Fernet

from sahay.channels.outbox import decrypt_outbox, protect_outbox
from sahay.safety.pii import redact
from sahay.store.handoff import HandoffQueue


def test_s6_handoff_error_text_is_redacted(tmp_path) -> None:
    handoffs = HandoffQueue(str(tmp_path / "handoffs.sqlite"))
    handoffs.create(thread_id="t", user_id="u", priority="P2", reason="error",
                    packet={"error": "failed for 9876543210 ravi@example.com patient: Asha"})
    packet = handoffs.list()[0]["packet"]
    assert "9876543210" not in packet["error"]
    assert "ravi@example.com" not in packet["error"]
    assert "Asha" not in packet["error"]


def test_s6_outbox_payload_has_no_plain_phone() -> None:
    key = Fernet.generate_key().decode()
    recipient, payload = protect_outbox("919876543210", {"to": "919876543210", "text": "hello"}, key)
    assert "919876543210" not in recipient
    assert "919876543210" not in str(payload)
    message = decrypt_outbox({"recipient": recipient, "payload": payload}, key)
    assert message["recipient"] == "919876543210"
    assert message["payload"]["to"] == "919876543210"


def test_s6_redactor_catches_name_address_dob_mrn_fixtures() -> None:
    result = redact("Patient name: Asha Sharma; address: 12 Lake Road, Pune; DOB: 03/04/1985; MRN: MRN-123456")
    for value in ("Asha Sharma", "12 Lake Road", "03/04/1985", "MRN-123456"):
        assert value not in result.text
    assert {"NAME", "ADDRESS", "DOB", "MRN"} <= set(result.found)


def test_s6_redactor_offline_fallback_works_without_model() -> None:
    result = redact("Name: Arun Kumar, DOB 12-05-1970, record MRN 2345678")
    assert "Arun Kumar" not in result.text
    assert "2345678" not in result.text
