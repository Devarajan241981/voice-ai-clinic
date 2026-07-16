"""
Per-turn latency figures for a simulated call.

`tool_execution_ms` is REAL — it's the actual wall-clock time the tool
function took, exactly as recorded in `ToolExecutionLog` by
`apps.voice.services.tool_logging.log_tool_call`. Everything else
(ASR/LLM/TTS/network) is SIMULATED: reproducing them for real requires a
live phone call through Retell's infrastructure, which this environment
has no trial credentials for. The simulated figures are sampled from
Retell's/ElevenLabs' published typical production ranges so the harness
can still exercise and report on the "does turn latency stay
reasonable" question end-to-end, clearly labeled as an estimate rather
than a measurement.
"""

from __future__ import annotations

import dataclasses
import random

# (min_ms, max_ms) — approximate, documented ranges for a well-tuned
# production voice pipeline; NOT measured against a live Retell call.
_ASR_RANGE_MS = (120, 320)
_LLM_RANGE_MS = (350, 900)
_TTS_TIME_TO_FIRST_AUDIO_RANGE_MS = (150, 400)
_NETWORK_RANGE_MS = (40, 150)


@dataclasses.dataclass
class TurnLatency:
    asr_ms: int
    llm_ms: int
    tts_ms: int
    network_ms: int
    tool_execution_ms: int
    is_simulated: bool = True

    @property
    def total_ms(self) -> int:
        return self.asr_ms + self.llm_ms + self.tts_ms + self.network_ms + self.tool_execution_ms


def sample_turn_latency(*, tool_execution_ms: int, rng: random.Random) -> TurnLatency:
    return TurnLatency(
        asr_ms=rng.randint(*_ASR_RANGE_MS),
        llm_ms=rng.randint(*_LLM_RANGE_MS),
        tts_ms=rng.randint(*_TTS_TIME_TO_FIRST_AUDIO_RANGE_MS),
        network_ms=rng.randint(*_NETWORK_RANGE_MS),
        tool_execution_ms=tool_execution_ms,
    )
