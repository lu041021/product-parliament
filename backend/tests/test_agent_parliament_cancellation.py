from __future__ import annotations

import asyncio
import time
from typing import Any, Iterator

import pytest

from app.agent_parliament_runtime import AgentParliamentService
from app.routes import agent_parliament as route
from app.service_common import StreamEvent


def test_route_stream_sends_heartbeats_while_sync_next_blocks(monkeypatch) -> None:
    released: list[bool] = []
    finalized: list[dict[str, Any]] = []

    class FakeRequest:
        async def is_disconnected(self) -> bool:
            return False

    def stream() -> Iterator[StreamEvent]:
        yield StreamEvent("start", {"success": True})
        time.sleep(0.035)
        yield StreamEvent("planner_done", {"role": "planner", "round_number": 1})
        yield StreamEvent("final", {"success": True})

    monkeypatch.setattr(route, "_HEARTBEAT_INTERVAL_SECONDS", 0.01)
    monkeypatch.setattr(route._pm, "_release_heavy_slot", lambda: released.append(True))

    async def consume() -> list[str]:
        chunks: list[str] = []
        async for chunk in route._agent_parliament_stream(FakeRequest(), stream(), finalized.append):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(consume())

    heartbeat_indexes = [index for index, chunk in enumerate(chunks) if "event: heartbeat" in chunk]
    planner_index = next(index for index, chunk in enumerate(chunks) if "planner_done" in chunk)
    final_index = next(index for index, chunk in enumerate(chunks) if "event: final" in chunk)
    assert len(heartbeat_indexes) >= 2
    assert any(index < planner_index for index in heartbeat_indexes)
    assert planner_index < final_index
    assert all(index < final_index for index in heartbeat_indexes)
    assert finalized == [{"success": True}]
    assert released == [True]


def test_route_stream_disconnect_stops_heartbeats_and_waits_to_close(monkeypatch) -> None:
    released: list[bool] = []

    class FakeRequest:
        def __init__(self) -> None:
            self.checks = 0

        async def is_disconnected(self) -> bool:
            self.checks += 1
            return self.checks >= 2

    class BlockingIterator:
        def __init__(self) -> None:
            self.step = 0
            self.in_next = False
            self.closed = False

        def __next__(self) -> StreamEvent:
            self.step += 1
            if self.step == 1:
                return StreamEvent("start", {"success": True})
            self.in_next = True
            try:
                time.sleep(0.12)
                return StreamEvent("planner_done", {"role": "planner", "round_number": 1})
            finally:
                self.in_next = False

        def close(self) -> None:
            assert not self.in_next
            self.closed = True

    iterator = BlockingIterator()
    monkeypatch.setattr(route, "_HEARTBEAT_INTERVAL_SECONDS", 0.05)
    monkeypatch.setattr(route._pm, "_release_heavy_slot", lambda: released.append(True))

    async def consume() -> list[str]:
        chunks: list[str] = []
        async for chunk in route._agent_parliament_stream(FakeRequest(), iterator, lambda _: None):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(consume())

    assert any("event: start" in chunk for chunk in chunks)
    assert not any("event: heartbeat" in chunk for chunk in chunks)
    assert not any("planner_done" in chunk for chunk in chunks)
    assert iterator.closed is True
    assert released == [True]


def test_stream_close_after_planner_closes_roles_without_starting_solver(monkeypatch) -> None:
    service = AgentParliamentService(client=object())
    started: list[str] = []
    closed: list[bool] = []

    monkeypatch.setattr(
        service,
        "_decide_execution_plan",
        lambda *args, **kwargs: ("simple", "simple", "test", 1, {}, ""),
    )

    def role_stream(*args: Any, **kwargs: Any) -> Iterator[tuple[str, dict[str, Any]]]:
        try:
            started.append("planner")
            yield "planner_done", {"role": "planner", "round_number": 1}
            started.append("solver")
            yield "solver_conservative_done", {"role": "solver_conservative", "round_number": 1}
            return {}
        finally:
            closed.append(True)

    monkeypatch.setattr(service, "_run_roles_stream", role_stream)

    stream = service.run_stream(
        input_kind="idea",
        input_text="cancel me",
        contextual_memory="",
        models=["fake"],
        debate_rounds=1,
        mode="simple",
    )

    assert next(stream).event_type == "start"
    assert next(stream).event_type == "planner_done"
    stream.close()

    assert started == ["planner"]
    assert closed == [True]


def test_stream_close_after_conservative_solver_skips_remaining_roles(monkeypatch) -> None:
    service = AgentParliamentService(client=object())
    started: list[str] = []

    monkeypatch.setattr(
        service,
        "_decide_execution_plan",
        lambda *args, **kwargs: ("parliament", "parliament", "test", 1, {}, ""),
    )

    def role_stream(*args: Any, **kwargs: Any) -> Iterator[tuple[str, dict[str, Any]]]:
        started.append("planner")
        yield "planner_done", {"role": "planner", "round_number": 1}
        started.append("solver_conservative")
        yield "solver_conservative_done", {"role": "solver_conservative", "round_number": 1}
        started.append("solver_ambitious")
        yield "solver_ambitious_done", {"role": "solver_ambitious", "round_number": 1}
        started.append("critic")
        yield "critic_done", {"role": "critic", "round_number": 1}
        started.append("judge")
        yield "judge_done", {"role": "judge", "round_number": 1}
        started.append("verifier")
        yield "verifier_done", {"role": "verifier", "round_number": 1}
        return {}

    monkeypatch.setattr(service, "_run_roles_stream", role_stream)

    stream = service.run_stream(
        input_kind="idea",
        input_text="cancel me",
        contextual_memory="",
        models=["fake"],
        debate_rounds=1,
        mode="parliament",
    )

    assert next(stream).event_type == "start"
    assert next(stream).event_type == "planner_done"
    assert next(stream).event_type == "solver_conservative_done"
    stream.close()

    assert started == ["planner", "solver_conservative"]


def test_route_stream_close_skips_history_and_releases_slot_once(monkeypatch) -> None:
    started: list[str] = []
    closed: list[bool] = []
    released: list[bool] = []
    finalized: list[dict[str, Any]] = []

    class FakeRequest:
        async def is_disconnected(self) -> bool:
            return False

    def stream() -> Iterator[StreamEvent]:
        try:
            yield StreamEvent("start", {"success": True})
            started.append("planner")
            yield StreamEvent("planner_done", {"role": "planner", "round_number": 1})
            started.append("solver")
            yield StreamEvent("solver_conservative_done", {"role": "solver_conservative", "round_number": 1})
        finally:
            closed.append(True)

    monkeypatch.setattr(route._pm, "_release_heavy_slot", lambda: released.append(True))

    async def consume_then_cancel() -> None:
        iterator = route._agent_parliament_stream(FakeRequest(), stream(), finalized.append)
        await anext(iterator)
        await anext(iterator)
        await iterator.aclose()

    asyncio.run(consume_then_cancel())

    assert started == ["planner"]
    assert closed == [True]
    assert released == [True]
    assert finalized == []


def test_route_stream_close_releases_slot_when_generator_close_fails(monkeypatch) -> None:
    released: list[bool] = []

    class FakeRequest:
        async def is_disconnected(self) -> bool:
            return False

    class FailingCloseIterator:
        def __init__(self) -> None:
            self._events = iter([StreamEvent("start", {"success": True})])

        def __next__(self) -> StreamEvent:
            return next(self._events)

        def close(self) -> None:
            raise RuntimeError("close failed")

    monkeypatch.setattr(route._pm, "_release_heavy_slot", lambda: released.append(True))

    async def consume_then_cancel() -> None:
        iterator = route._agent_parliament_stream(FakeRequest(), FailingCloseIterator(), lambda _: None)
        await anext(iterator)
        with pytest.raises(RuntimeError, match="close failed"):
            await iterator.aclose()

    asyncio.run(consume_then_cancel())

    assert released == [True]
