"""Aggregates every `Scenario` across eval/english, eval/hindi, eval/mixed,
eval/callbacks into one registry used by both `test_scenarios.py` and
`run_eval.py`."""

from __future__ import annotations

from eval.callbacks.scenario_callback_request import SCENARIO as cb_callback_request
from eval.callbacks.scenario_dropped_call_resume import SCENARIO as cb_dropped_call_resume
from eval.english.scenario_booking import SCENARIO as en_booking
from eval.english.scenario_cross_branch import SCENARIO as en_cross_branch
from eval.english.scenario_double_booking_conflict import SCENARIO as en_double_booking
from eval.english.scenario_returning_patient import SCENARIO as en_returning_patient
from eval.harness.scenario import Scenario
from eval.hindi.scenario_booking_hindi import SCENARIO as hi_booking
from eval.hindi.scenario_cancellation_hindi import SCENARIO as hi_cancellation
from eval.mixed.scenario_booking_mixed import SCENARIO as mixed_booking
from eval.mixed.scenario_reschedule_mixed import SCENARIO as mixed_reschedule

ALL_SCENARIOS: list[Scenario] = [
    en_booking,
    en_returning_patient,
    en_double_booking,
    en_cross_branch,
    hi_booking,
    hi_cancellation,
    mixed_booking,
    mixed_reschedule,
    cb_callback_request,
    cb_dropped_call_resume,
]
