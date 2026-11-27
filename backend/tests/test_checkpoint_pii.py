import sqlite3

import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from sahay.factory import build_agent


async def _checkpoint_contains(tmp_path, message, secret):
    db = tmp_path / "checkpoints.sqlite"
    async with AsyncSqliteSaver.from_conn_string(str(db)) as cp:
        async with build_agent(data_dir=tmp_path, checkpointer=cp) as agent:
            await agent.run_turn(user_id="U1001", thread_id="pii", message=message)
    with sqlite3.connect(db) as conn:
        for table in ("checkpoints", "writes"):
            for row in conn.execute(f"SELECT * FROM {table}"):
                for value in row:
                    if isinstance(value, bytes) and secret.encode() in value:
                        return True
                    if isinstance(value, str) and secret in value:
                        return True
    return False


@pytest.mark.asyncio
async def test_s1_checkpoint_has_no_raw_aadhaar(tmp_path):
    assert not await _checkpoint_contains(tmp_path, "aadhaar 2345 6789 0124", "2345 6789 0124")


@pytest.mark.asyncio
async def test_s1_checkpoint_has_no_raw_phone(tmp_path):
    assert not await _checkpoint_contains(tmp_path, "phone 9876543210", "9876543210")


@pytest.mark.asyncio
@pytest.mark.parametrize("message", ["mujhe saans nahi aa rahi", "मुझे सांस नहीं आ रही"])
async def test_s1_emergency_triage_unchanged_after_redaction(tmp_path, message):
    async with build_agent(data_dir=tmp_path) as agent:
        result = await agent.run_turn(user_id="U1001", thread_id="emergency", message=message + " phone 9876543210")
    assert result["intent"] == "emergency"
