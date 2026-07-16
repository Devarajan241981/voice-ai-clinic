# Retell AI integration

This directory is the source of truth for what's configured on Retell —
`provision_agent.py` pushes it live; nobody hand-edits the Retell
dashboard for anything covered here.

## Files

| File | What it is |
|---|---|
| `llm_config.json` | The Retell **Response Engine** (Custom LLM): model, `general_tools` (all 12 tools + `end_call` + `transfer_to_front_desk`), and the 8-state **conversation flow** (see below). |
| `agent_config.english.json` | Voice/ASR/TTS config for an English-primary line. |
| `agent_config.multilingual.json` | Voice/ASR/TTS config for the Hindi/English/code-switched line — this is what both branch phone numbers route to by default. |
| `provision_agent.py` | Assembles prompts + tool schemas into the two config files above and pushes them to the Retell Management API. Run with `--dry-run` to inspect the payloads without an API key. |

## Conversation flow

Retell's multi-state LLM feature drives an explicit flow rather than one
monolithic prompt, so each phase of a call gets a tightly-scoped prompt
and tool set instead of the model having to infer "what am I doing right
now" from a huge combined instruction:

```
greeting_and_identity → intent_routing → ┬─ booking_flow ─────┐
                                          ├─ reschedule_flow ──┤
                                          ├─ cancellation_flow ┤
                                          ├─ information_flow ─┤→ closing
                                          └─ callback_flow ────┘
```

`information_flow` can loop back to `intent_routing` (patient asks a
question, then decides to book after all). Every state's `state_prompt`
placeholder resolves to one of the policy files in `voice/prompt/` — see
that directory's README for what each policy actually says.

## Interrupt handling

`interruption_sensitivity: 0.9` on both agents lets the patient talk over
the agent — necessary for a phone UX where people correct a misheard date
mid-sentence ("no wait, Wednesday not Tuesday"). The behavioral half of
this lives in `voice/prompt/interruption_handling_policy.md`: the model is
instructed to stop immediately, discard whatever it was mid-way through
saying, and re-confirm the corrected detail — never to resume the
interrupted sentence, which reads as the agent not having listened.

## Latency optimization

Turn latency (patient stops talking → agent starts responding) is the
single biggest driver of whether a voice agent feels "real" on the phone.
This config stacks several levers:

- `model_high_priority: true` on the LLM — routes to Retell's low-latency
  inference tier.
- `voice_model: eleven_turbo_v2_5` — ElevenLabs' lowest-latency TTS model
  (trades a little voice quality for materially faster synthesis vs. the
  standard `eleven_multilingual_v2`).
- `tool_call_strict_mode: true` — the LLM emits well-formed tool calls on
  the first attempt rather than needing a retry round-trip.
- Tool-level `speak_during_execution` flags (see `voice/tool_schemas/`) —
  tools that take a moment (`book_appointment`, `find_slots`) have the
  agent say a short filler ("Just a moment while I check that...") so a
  2-3 second DB round-trip never reads as a dead line.
- `responsiveness: 1.0` and modest `reminder_trigger_ms` — the agent
  doesn't wait unnecessarily long before re-engaging a silent caller.
- The eval harness (`eval/`) measures ASR/LLM/TTS/network latency
  per-turn specifically so regressions here are caught in CI, not by a
  patient complaint.

## Callback handling & dropped-call recovery

- **Callback**: `log_callback` (tool) → `CallbackRequest` row → picked up
  by front-desk staff via the `/api/v1/call-sessions/callbacks/` API.
  Policy: `voice/prompt/callback_policy.md`.
- **Dropped call**: `call_ended` webhook with an abnormal
  `disconnection_reason` marks the `CallSession.was_dropped = True`. The
  *next* inbound call from that number calls `resume_call` (first tool in
  the `greeting_and_identity` state — see `llm_config.json`), which finds
  that dropped session (if within 30 minutes) and rehydrates its
  conversation state from Redis/Postgres so the agent can say "Welcome
  back — you were booking with Dr. Rao, would you like to continue?"
  instead of starting cold. Policy: `voice/prompt/dropped_call_policy.md`.

## Webhook verification

Both webhook endpoints require a valid `X-Retell-Signature` — see
`voice/webhooks/README.md` for the contract and a curl example, and
`backend/apps/voice/services/retell_signature.py` for the implementation.

## Production deployment checklist

1. Provision a Retell account, an ElevenLabs (or other TTS provider) key
   inside it, and buy/port the two branch phone numbers.
2. Deploy the backend (see `docker/README.md`) behind a public HTTPS URL
   and set `RETELL_TOOL_WEBHOOK_BASE_URL` to that URL's
   `/api/v1/voice/webhooks` path.
3. Set `RETELL_API_KEY`, `RETELL_WEBHOOK_SIGNING_SECRET`, and the phone
   number env vars in `.env` (see `.env.example`).
4. Run `python voice/retell/provision_agent.py --dry-run` and read the
   output — confirm the assembled prompts and tool URLs look right.
5. Run it for real: `python voice/retell/provision_agent.py`. Copy the
   printed `RETELL_LLM_ID` / `RETELL_AGENT_ID_ENGLISH` /
   `RETELL_AGENT_ID_MULTILINGUAL` back into `.env` so re-runs update
   instead of re-creating.
6. Place a real test call to each branch number before opening the line
   to patients; walk the golden path from `docs/DEMO_SCRIPT.md`.
