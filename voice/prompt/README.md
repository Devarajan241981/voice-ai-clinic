# Prompt engineering layer

Twenty markdown policy files, each a focused, standalone piece of the
agent's behavior. None of these are decorative — every one is actually
assembled into the live LLM config by `voice/retell/provision_agent.py`:

- **General/cross-cutting** (concatenated into `general_prompt`, present
  in every state): `system_prompt.md`, `conversation_policy.md`,
  `appointment_policy.md`, `language_policy.md`, `code_switching_policy.md`,
  `tool_calling_policy.md`, `error_recovery_policy.md`, `fallback_policy.md`,
  `interruption_handling_policy.md`, `human_escalation_policy.md`,
  `identity_verification_policy.md`, `earliest_slot_policy.md`,
  `branch_search_policy.md`, `doctor_search_policy.md`,
  `dropped_call_policy.md`, `conversation_memory_policy.md`.
- **State-specific** (used as the `state_prompt` for one node in the
  conversation flow — see `voice/retell/llm_config.json`):
  `booking_policy.md` (`booking_flow`), `reschedule_policy.md`
  (`reschedule_flow`), `cancellation_policy.md` (`cancellation_flow`),
  `callback_policy.md` (`callback_flow`); four more state prompts reuse a
  general-prompt file directly (`identity_verification_policy.md` for
  `greeting_and_identity`, `conversation_policy.md` for `intent_routing`
  and `closing`, `doctor_search_policy.md` for `information_flow`).

## Why markdown, not JSON strings

Prompts are the part of this system a non-engineer (a clinic ops lead, a
prompt-focused contractor) is most likely to need to read and edit.
Markdown files with clear headers are reviewable in a PR diff the way a
multi-thousand-character JSON string literal never would be.
`provision_agent.py` is the only place these get flattened into the
Retell API payload.

## Editing a policy

1. Edit the relevant `.md` file.
2. Run `python voice/retell/provision_agent.py --dry-run` and read the
   assembled `general_prompt`/`state_prompt` output to sanity-check it.
3. Run the eval harness (`eval/`) against a few representative
   conversation scenarios before pushing the change live with
   `provision_agent.py` (no `--dry-run`) — a policy wording change can
   shift model behavior in ways worth catching before patients do.
