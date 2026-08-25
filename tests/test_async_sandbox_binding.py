"""Regression tests for signed async-task sandbox bindings."""

import pytest

from agent.core.async_sandbox_claims import (
    create_async_sandbox_claim,
    decode_async_sandbox_claim,
)
from agent.middlewares.user_async_subagents import (
    create_user_async_subagent_middleware,
)


def test_async_sandbox_claim_round_trip():
    """A valid task receives its original private-sandbox identity."""
    token = create_async_sandbox_claim(
        user_id="user-1",
        sandbox_id="sandbox-1",
        task_id="task-1",
    )
    assert decode_async_sandbox_claim(token, task_id="task-1") == (
        "user-1",
        "sandbox-1",
    )


def test_async_sandbox_claim_rejects_other_task():
    """A signed claim cannot be replayed for a different async task."""
    token = create_async_sandbox_claim(
        user_id="user-1",
        sandbox_id="sandbox-1",
        task_id="task-1",
    )
    with pytest.raises(ValueError, match="does not match"):
        decode_async_sandbox_claim(token, task_id="task-2")


def test_user_async_middleware_exposes_complete_toolset():
    """Replacing start/update keeps all standard async controls available."""
    middleware = create_user_async_subagent_middleware(
        user_id="user-1",
        sandbox_id="sandbox-1",
        url="http://127.0.0.1:2024",
        graph_id="procurement_analyst_async",
    )
    assert {tool.name for tool in middleware.tools} == {
        "start_async_task",
        "check_async_task",
        "update_async_task",
        "cancel_async_task",
        "list_async_tasks",
    }
