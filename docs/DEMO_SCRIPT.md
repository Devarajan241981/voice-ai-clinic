# Demo script

No demo video is included in this submission — recording one requires an
active phone call through a live Retell agent, and no Retell/Cliniko
trial credentials were available while building this project (see
`docs/ARCHITECTURE.md`'s "what's simulated vs. real" table). This
document is a recording script in two parts: one you can run and film
**right now**, with no external credentials, and one for whoever has
live Retell credentials to run next.

## Part A — runnable today (no external credentials needed)

Everything here drives the real backend (real Postgres, real business
logic, real HTTP requests with real HMAC signatures) — only the phone
call itself is stood in for by curl and the eval harness.

### Setup (record once, off-camera)

```bash
docker compose up -d --build
docker compose exec backend python manage.py seed_clinic_data
docker compose exec backend python manage.py createsuperuser
```

### Scene 1 — Booking (2 min)

1. Show the Django admin (`/admin/`) with the seeded doctors/branches —
   establishes this is Apollo Hospitals, two real Hyderabad branches,
   real department/doctor data.
2. Run the signed webhook call sequence from `voice/webhooks/README.md`
   for `search_patient` → `find_slots` → `book_appointment` against a
   seeded doctor, narrating each response.
3. Refresh the admin's Appointments list — the new row appears with
   `status=confirmed`, plus its `AppointmentHistory` entry.

### Scene 2 — Rescheduling and cancellation (1.5 min)

1. Call `reschedule_appointment` on the appointment from Scene 1 via
   curl — show the original row flips to `status=rescheduled` and a new
   row appears linked via `rescheduled_from`.
2. Call `cancel_appointment` on the new row — show `status=cancelled`.

### Scene 3 — Double-booking is actually prevented (1 min)

Run `pytest backend/apps/appointments/tests/test_booking_service.py -v`
live on camera — narrate
`test_book_appointment_rejects_overlapping_slot_for_same_doctor` passing,
then `docker compose exec postgres psql ... -c '\d appointment'` to show
the real `ExclusionConstraint` in the schema.

### Scene 4 — Conversation scenarios via the eval harness (2 min)

```bash
python eval/run_eval.py
```

Narrate the console output as it runs the English, Hindi, mixed
(code-switched), cross-branch, and callback/dropped-call scenarios
against the real backend, then open the generated
`eval/reports/summary_*.md` and the latency chart PNG.

## Part B — once live Retell/Cliniko credentials exist

```bash
python voice/retell/provision_agent.py    # pushes prompts + tools + agent config live
```

Call the provisioned number and walk through each of these — they map
directly onto the policies in `voice/prompt/` and the scenarios in
`eval/`, so any deviation from what's scripted here is a real finding to
fix, not an expected one:

1. **English booking** — "Hi, I'd like to book an appointment with a
   cardiologist next week." → provide name/phone if asked → confirm a
   slot → agent reads back doctor/branch/time → confirm → booked.
2. **Hindi conversation** — call again (or continue), say "Mujhe apna
   appointment reschedule karna hai" — agent should switch to Hindi
   without announcing it (Language Policy) and complete the reschedule.
3. **Code-switching** — mix languages mid-sentence ("Doctor ka Thursday
   ko slot hai kya, I need something in the morning") — agent should
   parse it without asking you to pick one language (Code-Switching
   Policy).
4. **Cancellation** — "I need to cancel my appointment" — agent confirms
   which one, cancels, offers to rebook.
5. **Dropped-call recovery** — mid-booking, end the call abruptly (hang
   up / kill the connection). Call back within a few minutes on the same
   number — agent should greet you with "Welcome back, you were booking
   with Dr. X — continue?" (Dropped Call Policy + `resume_call`).
6. **Callback handling** — ask for a time with no availability, or say
   "can someone call me back later instead" — agent logs a callback and
   tells you when to expect it; verify the row in
   `/api/v1/call-sessions/callbacks/` afterward.
7. **Cross-branch** — ask for a doctor who only has availability at the
   other branch this week — agent should offer it explicitly, not report
   "nothing available."
8. **Human escalation** — say something the Human Escalation Policy
   treats as urgent ("I'm having chest pain") — agent should immediately
   offer/perform a transfer rather than continuing the booking flow.

Recording setup: OBS or QuickTime screen recording with the Django admin
open in one window (to show state changing in near-real-time as the call
progresses) and the phone call audio in the other.
