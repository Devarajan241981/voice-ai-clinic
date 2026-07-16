"""
Executes a `Scenario` against the real Django backend.

For each turn with a `tool_name`, this calls the exact same
`apps.voice.tools.TOOL_REGISTRY` entry the Retell webhook view dispatches
to in production — same validation, same services layer, same
`ToolExecutionLog` row written. The only thing not exercised here is the
Retell/LLM layer itself (see `harness/scenario.py` for why).
"""

from __future__ import annotations

import dataclasses
import random
import time
from datetime import UTC, datetime
from typing import Any

from eval.harness.latency import TurnLatency, sample_turn_latency
from eval.harness.redundancy import RedundancyFinding, find_redundant_questions
from eval.harness.scenario import Scenario


@dataclasses.dataclass
class TurnResult:
    turn_index: int
    speaker: str
    text: str
    tool_name: str | None
    tool_response: dict[str, Any] | None
    latency: TurnLatency | None
    succeeded: bool


@dataclasses.dataclass
class ScenarioResult:
    scenario: Scenario
    call_session_id: str
    turn_results: list[TurnResult]
    redundant_questions: list[RedundancyFinding]
    started_at: datetime
    ended_at: datetime

    @property
    def success(self) -> bool:
        return all(t.succeeded for t in self.turn_results if t.tool_name is not None)

    @property
    def turns_to_completion(self) -> int:
        return len(self.turn_results)

    @property
    def total_latency_ms(self) -> int:
        return sum(t.latency.total_ms for t in self.turn_results if t.latency is not None)

    @property
    def total_tool_execution_ms(self) -> int:
        return sum(t.latency.tool_execution_ms for t in self.turn_results if t.latency is not None)

    @property
    def booked(self) -> bool:
        return any(
            t.tool_name == "book_appointment" and t.succeeded and t.tool_response
            for t in self.turn_results
        )


def _resolve_path(responses_by_tool: dict[str, dict], path: str) -> Any:
    tool_name, *rest = path.split(".")
    value: Any = responses_by_tool[tool_name]
    for key in rest:
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def run_scenario(scenario: Scenario, *, seed: int | None = None) -> ScenarioResult:
    from apps.call_sessions.models import CallSession
    from apps.voice.tools import TOOL_REGISTRY
    from tests.factories import CallSessionFactory

    rng = random.Random(seed if seed is not None else abs(hash(scenario.id)) % (2**32))
    started_at = datetime.now(UTC)

    call_session: CallSession = CallSessionFactory(
        retell_call_id=f"eval_{scenario.id}_{int(time.time() * 1000)}"
    )
    context = scenario.setup(call_session)

    responses_by_tool: dict[str, dict] = {}
    agent_lines: list[str] = []
    turn_results: list[TurnResult] = []

    for index, turn in enumerate(scenario.turns):
        if turn.speaker == "agent":
            agent_lines.append(turn.text)

        if turn.tool_name is None:
            turn_results.append(
                TurnResult(
                    turn_index=index,
                    speaker=turn.speaker,
                    text=turn.text,
                    tool_name=None,
                    tool_response=None,
                    latency=None,
                    succeeded=True,
                )
            )
            continue

        args = dict(turn.tool_args)
        for arg_name, path in turn.bind_from_previous.items():
            args[arg_name] = _resolve_path(responses_by_tool, path)
        for key, value in list(args.items()):
            if isinstance(value, str) and value.startswith("$context."):
                args[key] = context[value.removeprefix("$context.")]

        tool_function = TOOL_REGISTRY[turn.tool_name]
        call_session.refresh_from_db()

        wall_start = time.perf_counter()
        response = tool_function(
            call_session=call_session,
            idempotency_key="",
            retell_invocation_id=f"eval-{scenario.id}-{index}",
            **args,
        )
        tool_execution_ms = int((time.perf_counter() - wall_start) * 1000)

        responses_by_tool[turn.tool_name] = response
        succeeded = response.get("success", False) == turn.expect_success

        turn_results.append(
            TurnResult(
                turn_index=index,
                speaker=turn.speaker,
                text=turn.text,
                tool_name=turn.tool_name,
                tool_response=response,
                latency=sample_turn_latency(tool_execution_ms=tool_execution_ms, rng=rng),
                succeeded=succeeded,
            )
        )

    ended_at = datetime.now(UTC)
    redundant_questions = find_redundant_questions(agent_lines)

    return ScenarioResult(
        scenario=scenario,
        call_session_id=str(call_session.id),
        turn_results=turn_results,
        redundant_questions=redundant_questions,
        started_at=started_at,
        ended_at=ended_at,
    )
