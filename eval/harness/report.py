"""Turns a list of `ScenarioResult`s into CSV, markdown, and chart artifacts."""

from __future__ import annotations

import csv
import statistics
from datetime import datetime
from pathlib import Path

from eval.harness.simulator import ScenarioResult

REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def write_csv(results: list[ScenarioResult], *, path: Path | None = None) -> Path:
    path = path or REPORTS_DIR / f"results_{_timestamp()}.csv"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "scenario_id",
                "scenario_name",
                "language",
                "success",
                "booked",
                "turns_to_completion",
                "total_latency_ms",
                "total_tool_execution_ms",
                "redundant_question_count",
                "duration_wall_clock_ms",
            ]
        )
        for result in results:
            duration_ms = int((result.ended_at - result.started_at).total_seconds() * 1000)
            writer.writerow(
                [
                    result.scenario.id,
                    result.scenario.name,
                    result.scenario.language,
                    result.success,
                    result.booked,
                    result.turns_to_completion,
                    result.total_latency_ms,
                    result.total_tool_execution_ms,
                    sum(f.count for f in result.redundant_questions),
                    duration_ms,
                ]
            )
    return path


def _avg(values: list[float]) -> float:
    return round(statistics.mean(values), 1) if values else 0.0


def write_markdown_summary(results: list[ScenarioResult], *, path: Path | None = None) -> Path:
    path = path or REPORTS_DIR / f"summary_{_timestamp()}.md"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    total = len(results)
    successes = sum(1 for r in results if r.success)
    booking_scenarios = [
        r for r in results if any(t.tool_name == "book_appointment" for t in r.turn_results)
    ]
    booked_successfully = sum(1 for r in booking_scenarios if r.booked)

    by_language: dict[str, list[ScenarioResult]] = {}
    for r in results:
        by_language.setdefault(r.scenario.language, []).append(r)

    success_rate = _avg([100 * successes / total] if total else [0])
    avg_turns = _avg([r.turns_to_completion for r in results])
    avg_latency = _avg([r.total_latency_ms for r in results])
    avg_tool_ms = _avg([r.total_tool_execution_ms for r in results])
    redundant_total = sum(sum(f.count for f in r.redundant_questions) for r in results)

    lines = [
        "# Evaluation Report",
        "",
        f"Generated {datetime.now().isoformat(timespec='seconds')}",
        "",
        "## Headline metrics",
        "",
        f"- **Scenarios run:** {total}",
        f"- **Overall success rate:** {successes}/{total} ({success_rate}%)",
        f"- **Booking success rate:** {booked_successfully}/{len(booking_scenarios)} scenarios",
        f"- **Avg turns to completion:** {avg_turns}",
        f"- **Avg total simulated turn latency:** {avg_latency} ms",
        f"- **Avg real tool-execution latency:** {avg_tool_ms} ms",
        f"- **Redundant questions detected:** {redundant_total}",
        "",
        "## By language",
        "",
        "| Language | Scenarios | Success rate | Avg turns | Avg latency (ms) |",
        "|---|---|---|---|---|",
    ]
    for language, group in sorted(by_language.items()):
        group_successes = sum(1 for r in group if r.success)
        lines.append(
            f"| {language} | {len(group)} | {group_successes}/{len(group)} | "
            f"{_avg([r.turns_to_completion for r in group])} | "
            f"{_avg([r.total_latency_ms for r in group])} |"
        )

    lines += [
        "",
        "## Per-scenario detail",
        "",
        "| Scenario | Language | Success | Turns | Latency (ms) | Redundant Qs |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        redundant_count = sum(f.count for f in r.redundant_questions)
        lines.append(
            f"| {r.scenario.name} | {r.scenario.language} | {'✅' if r.success else '❌'} | "
            f"{r.turns_to_completion} | {r.total_latency_ms} | {redundant_count} |"
        )

    lines += [
        "",
        "## Notes on latency figures",
        "",
        "`total_tool_execution_ms` is measured wall-clock time of this project's own "
        "backend code (the same figures recorded in `ToolExecutionLog`). ASR/LLM/TTS/"
        "network figures folded into `total_latency_ms` are simulated from documented "
        "typical ranges — see `eval/harness/latency.py` — since this environment has no "
        "live Retell trial credentials to measure them against a real phone call.",
    ]

    path.write_text("\n".join(lines) + "\n")
    return path


def write_latency_chart(results: list[ScenarioResult], *, path: Path | None = None) -> Path | None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    path = path or REPORTS_DIR / f"latency_breakdown_{_timestamp()}.png"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    labels = [r.scenario.id for r in results]
    asr = [sum(t.latency.asr_ms for t in r.turn_results if t.latency) for r in results]
    llm = [sum(t.latency.llm_ms for t in r.turn_results if t.latency) for r in results]
    tts = [sum(t.latency.tts_ms for t in r.turn_results if t.latency) for r in results]
    network = [sum(t.latency.network_ms for t in r.turn_results if t.latency) for r in results]
    tool_exec = [r.total_tool_execution_ms for r in results]

    fig, ax = plt.subplots(figsize=(max(8, len(labels) * 0.6), 6))
    bottom = [0] * len(labels)
    for series, name, color in [
        (asr, "ASR (simulated)", "#8ecae6"),
        (llm, "LLM (simulated)", "#219ebc"),
        (tts, "TTS (simulated)", "#ffb703"),
        (network, "Network (simulated)", "#fb8500"),
        (tool_exec, "Tool execution (real)", "#023047"),
    ]:
        ax.bar(labels, series, bottom=bottom, label=name, color=color)
        bottom = [b + s for b, s in zip(bottom, series, strict=True)]

    ax.set_ylabel("Latency (ms)")
    ax.set_title("Per-scenario latency breakdown")
    ax.legend(loc="upper right", fontsize="small")
    plt.xticks(rotation=45, ha="right")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def write_turns_chart(results: list[ScenarioResult], *, path: Path | None = None) -> Path | None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    path = path or REPORTS_DIR / f"turns_to_completion_{_timestamp()}.png"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    labels = [r.scenario.id for r in results]
    turns = [r.turns_to_completion for r in results]
    colors = ["#2a9d8f" if r.success else "#e76f51" for r in results]

    fig, ax = plt.subplots(figsize=(max(8, len(labels) * 0.6), 5))
    ax.bar(labels, turns, color=colors)
    ax.set_ylabel("Turns to completion")
    ax.set_title("Turns to completion per scenario (green=success, red=failure)")
    plt.xticks(rotation=45, ha="right")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_all_reports(results: list[ScenarioResult]) -> dict[str, Path | None]:
    return {
        "csv": write_csv(results),
        "markdown": write_markdown_summary(results),
        "latency_chart": write_latency_chart(results),
        "turns_chart": write_turns_chart(results),
    }
