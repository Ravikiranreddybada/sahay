import logging

import pytest

from sahay.safety.triage import EMERGENCY_MESSAGES


@pytest.mark.asyncio
async def test_r7_handoff_db_down_still_returns_answer(agent, monkeypatch):
    def broken(**kwargs):
        raise RuntimeError('private database details')
    monkeypatch.setattr(agent.deps.handoffs, 'create', broken)
    result = await agent._failed_turn({}, 'user', 'thread', 'hello', ValueError('original secret'))
    assert result['status'] == 'failed'
    assert result['degraded'] is True
    assert result['answer'].startswith('We could not finish this. Please try again or call support.') and '112' in result['answer']
    emergency = await agent._failed_turn({}, 'user', 'thread', 'I have chest pain', ValueError('secret'))
    assert emergency['answer'] in EMERGENCY_MESSAGES.values()


@pytest.mark.asyncio
async def test_r7_original_error_class_is_logged_not_message(agent, monkeypatch, caplog):
    def broken(**kwargs):
        raise RuntimeError('database secret')
    monkeypatch.setattr(agent.deps.handoffs, 'create', broken)
    with caplog.at_level(logging.ERROR):
        await agent._failed_turn({}, 'user', 'thread', 'hello', ValueError('original secret'))
    assert 'ValueError' in caplog.text
    assert 'original secret' not in caplog.text
    assert 'database secret' not in caplog.text
