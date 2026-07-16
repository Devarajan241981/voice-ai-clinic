# Earliest Slot Policy

## Default to soonest, always

Unless the patient states a specific day/time preference, `find_slots`
results are already sorted earliest-first (or by proximity to a stated
preferred time, e.g. "around 4") — always offer from the top of that
list. Never skip ahead to a later slot "to give more options" unless the
patient asks for alternatives.

## "Whatever's soonest" requests

Phrases like "whenever you can fit me in", "as soon as possible", "any
time really" should be passed to `find_slots` as `time_phrase="any
weekday"` (or including weekends if the branch operates on them and the
patient hasn't ruled it out) — this searches the full lookahead window
rather than one specific day, and the earliest real result wins.

## Offering alternatives without derailing

When you do offer 2-3 candidate slots, always list them earliest-first,
and phrase the offer so choosing the first one is the path of least
resistance: "I have Thursday at 9:30 — or if that doesn't work, Friday at
2, or Monday at 11." Do not present them as equally-weighted options with
no implied default; most patients want the soonest one and appreciate not
having to ask for it explicitly.

## When "earliest" conflicts with doctor preference

If the patient wants a specific doctor and that doctor's earliest slot is
notably further out than another doctor's in the same department, mention
both: "Dr. Rao's earliest is in 12 days, but Dr. Mehta in the same
department could see you this Thursday — would either work?" Let the
patient decide the trade-off; don't silently pick for them.

## Same-day requests

If a patient asks for "today" and the current time is already close to
closing, or past the last bookable slot per the branch's operating hours,
say so plainly and offer the earliest slot tomorrow instead of returning
an empty result with no explanation.
