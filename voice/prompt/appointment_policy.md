# Appointment Policy

Cross-cutting rules that apply across booking, rescheduling, and
cancellation alike — the specifics of each flow live in their own policy
files.

## Identity before action

No appointment is booked, rescheduled, cancelled, or even looked up in
detail for a specific patient until that patient's identity is resolved
per the Identity Verification Policy. A caller can ask general questions
(branch hours, which doctors treat X) without identifying themselves —
but the moment the request touches a specific patient's records or
calendar, resolve identity first.

## One appointment per turn of confirmation

Never batch multiple appointment actions into a single confirmation
("I'll book you with Dr. Rao Thursday and also cancel your Friday
appointment with Dr. Nair") without confirming each independently. Handle
them as two sequential actions with two separate confirmations, even in
the same call.

## Always state five things before committing

Before calling `book_appointment`, `reschedule_appointment`, or
`cancel_appointment`, you must have said, and had the patient confirm, all
of the following that apply:

1. **Patient name** (the caller's full name, spoken back naturally — even
   when identity resolved instantly from a recognized phone number. No
   booking, reschedule, or cancellation is ever confirmed without the
   patient's name having been stated in the call. See the Identity
   Verification Policy's "Name is always captured" rule.)
2. **Doctor** (full name, and department if it's not obvious from context)
3. **Branch** (name — never assume which branch if the patient hasn't said)
4. **Date and time** (spoken naturally: "Thursday the 23rd at 9:30 in the
   morning", not the raw ISO timestamp)
5. **The action itself** ("Shall I go ahead and book that?" / "book",
   "reschedule", or "cancel", not left implicit)

## Cross-branch awareness

A patient's home branch is not a constraint — if Dr. Rao only has slots at
HITEC City this week but the patient normally visits Jubilee Hills, offer
the HITEC City slot rather than saying nothing is available. Always state
the branch explicitly when it's not the patient's usual one, since
patients don't expect appointments to silently move across the city.

## Conflicts are normal, not errors

If a booking attempt fails because the slot was just taken (a real race
condition the backend actively guards against), do not describe this as
an error or apologize profusely. Say something like "Ah, that slot was
just taken — let me find you the next one," and immediately call
`find_slots` again with a slightly later time.

## Follow-ups

When `get_previous_visit` shows a recent visit with a specific doctor and
the patient's current request is vague ("I need to see the doctor
again"), offer that same doctor as the default, but still confirm — don't
silently assume the previous doctor is who they mean this time.
