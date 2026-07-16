#!/usr/bin/env python3
"""
Provisions (or updates) the Retell LLM, both Agents, and phone-number
routing for Apollo Hospitals' voice receptionist from the config files in
this directory — the single source of truth for what's live on Retell is
this repo, not manual dashboard edits.

What it does, in order:
  1. Reads every `voice/prompt/*.md` policy file and assembles the
     `general_prompt` (concatenation of every cross-cutting policy) plus
     one `state_prompt` per conversation state (the state-specific
     policy file — e.g. `booking_policy.md` for the `booking_flow` state).
  2. Reads every `voice/tool_schemas/*.json` file, substitutes
     `{{RETELL_TOOL_WEBHOOK_BASE_URL}}` in each tool's `url`, and inlines
     them into `llm_config.json`'s `general_tools`.
  3. Creates the LLM if `RETELL_LLM_ID` is unset, otherwise updates it.
  4. Creates/updates both Agents (English, multilingual), pointed at
     that LLM.
  5. Points both branch phone numbers at the multilingual agent (Hyderabad
     patients routinely code-switch between Hindi/Telugu/English, so the
     multilingual agent is the right default for every inbound line; the
     English-only agent is provisioned so ops can attach it to a
     dedicated English line, or use it for outbound reminder campaigns,
     without re-running this whole script).

Usage:
    python voice/retell/provision_agent.py --dry-run   # print payloads only
    python voice/retell/provision_agent.py              # actually call the Retell API

Requires RETELL_API_KEY (and, for phone routing, real Retell phone number
IDs) in the repo-root `.env`. Safe to re-run — every step is an idempotent
create-or-update keyed on the IDs already recorded in `.env`.

NOTE: Retell's Management API endpoint paths/payload shapes below follow
their documented v2 conventions as of this writing. Re-verify against
https://docs.retellai.com/api-references before running against a live
account — provider APIs change, and this script has not been exercised
against a real Retell account (no trial credentials were available while
building this project).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
RETELL_DIR = REPO_ROOT / "voice" / "retell"
TOOL_SCHEMAS_DIR = REPO_ROOT / "voice" / "tool_schemas"
PROMPT_DIR = REPO_ROOT / "voice" / "prompt"
ENV_FILE = REPO_ROOT / ".env"

STATE_TO_POLICY_FILE = {
    "greeting_and_identity": "identity_verification_policy.md",
    "intent_routing": "conversation_policy.md",
    "booking_flow": "booking_policy.md",
    "reschedule_flow": "reschedule_policy.md",
    "cancellation_flow": "cancellation_policy.md",
    "information_flow": "doctor_search_policy.md",
    "callback_flow": "callback_policy.md",
    "closing": "conversation_policy.md",
}

GENERAL_PROMPT_FILES = [
    "system_prompt.md",
    "conversation_policy.md",
    "appointment_policy.md",
    "language_policy.md",
    "code_switching_policy.md",
    "tool_calling_policy.md",
    "error_recovery_policy.md",
    "fallback_policy.md",
    "interruption_handling_policy.md",
    "human_escalation_policy.md",
    "identity_verification_policy.md",
    "earliest_slot_policy.md",
    "branch_search_policy.md",
    "doctor_search_policy.md",
    "dropped_call_policy.md",
    "conversation_memory_policy.md",
]


def _load_env(path: Path) -> dict[str, str]:
    """Minimal `.env` reader — avoids a hard dependency on python-dotenv for a
    standalone script that may be run outside the Django virtualenv."""
    env: dict[str, str] = dict(os.environ)
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        env.setdefault(key.strip(), value.strip())
    return env


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def _read_markdown(filename: str) -> str:
    path = PROMPT_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Expected prompt policy file not found: {path}")
    return path.read_text().strip()


def build_general_prompt() -> str:
    sections = [_read_markdown(name) for name in GENERAL_PROMPT_FILES]
    return "\n\n---\n\n".join(sections)


def build_state_prompts() -> dict[str, str]:
    return {state: _read_markdown(filename) for state, filename in STATE_TO_POLICY_FILE.items()}


def _substitute(value: Any, replacements: dict[str, str]) -> Any:
    if isinstance(value, str):
        for token, replacement in replacements.items():
            value = value.replace(token, replacement)
        return value
    if isinstance(value, dict):
        return {k: _substitute(v, replacements) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v, replacements) for v in value]
    return value


def build_llm_payload(env: dict[str, str]) -> dict[str, Any]:
    llm_config = _read_json(RETELL_DIR / "llm_config.json")
    llm_config.pop("_comment", None)

    resolved_tools = []
    for tool_ref in llm_config["general_tools"]:
        if tool_ref.get("type") == "custom" and "schema_file" in tool_ref:
            schema = _read_json(TOOL_SCHEMAS_DIR / tool_ref["schema_file"])
            resolved_tools.append({"type": "custom", **schema})
        else:
            resolved_tools.append(tool_ref)
    llm_config["general_tools"] = resolved_tools

    general_prompt = build_general_prompt()
    state_prompts = build_state_prompts()

    replacements = {"{{GENERAL_PROMPT}}": general_prompt}
    for state_name, prompt_text in state_prompts.items():
        replacements[f"{{{{STATE_PROMPT:{state_name}}}}}"] = prompt_text
    replacements["{{RETELL_TOOL_WEBHOOK_BASE_URL}}"] = env.get("RETELL_TOOL_WEBHOOK_BASE_URL", "")
    replacements["{{BRANCH_FRONT_DESK_TRANSFER_NUMBER}}"] = env.get(
        "FRONT_DESK_TRANSFER_NUMBER", env.get("RETELL_PHONE_NUMBER_BRANCH_JUBILEE_HILLS", "")
    )

    return _substitute(llm_config, replacements)


def build_agent_payload(filename: str, env: dict[str, str], llm_id: str) -> dict[str, Any]:
    agent_config = _read_json(RETELL_DIR / filename)
    agent_config.pop("_comment", None)
    for key in list(agent_config):
        if key.startswith("_comment"):
            agent_config.pop(key)

    replacements = {
        "{{RETELL_LLM_ID}}": llm_id,
        "{{RETELL_TOOL_WEBHOOK_BASE_URL}}": env.get("RETELL_TOOL_WEBHOOK_BASE_URL", ""),
    }
    return _substitute(agent_config, replacements)


class RetellManagementClient:
    def __init__(self, api_key: str, base_url: str) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            timeout=httpx.Timeout(15.0),
        )

    def create_llm(self, payload: dict) -> dict:
        response = self._client.post("/create-retell-llm", json=payload)
        response.raise_for_status()
        return response.json()

    def update_llm(self, llm_id: str, payload: dict) -> dict:
        response = self._client.patch(f"/update-retell-llm/{llm_id}", json=payload)
        response.raise_for_status()
        return response.json()

    def create_agent(self, payload: dict) -> dict:
        response = self._client.post("/create-agent", json=payload)
        response.raise_for_status()
        return response.json()

    def update_agent(self, agent_id: str, payload: dict) -> dict:
        response = self._client.patch(f"/update-agent/{agent_id}", json=payload)
        response.raise_for_status()
        return response.json()

    def update_phone_number(self, phone_number: str, *, inbound_agent_id: str) -> dict:
        response = self._client.patch(
            f"/update-phone-number/{phone_number}", json={"inbound_agent_id": inbound_agent_id}
        )
        response.raise_for_status()
        return response.json()

    def close(self) -> None:
        self._client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="Print assembled payloads instead of calling the Retell API."
    )
    args = parser.parse_args()

    env = _load_env(ENV_FILE)
    api_key = env.get("RETELL_API_KEY", "")
    base_url = env.get("RETELL_API_BASE_URL", "https://api.retellai.com")

    llm_payload = build_llm_payload(env)

    if args.dry_run:
        print("=== LLM payload ===")
        print(json.dumps(llm_payload, indent=2, ensure_ascii=False))
        placeholder_llm_id = env.get("RETELL_LLM_ID") or "llm_dry_run_placeholder"
        for filename in ("agent_config.english.json", "agent_config.multilingual.json"):
            print(f"\n=== Agent payload ({filename}) ===")
            print(
                json.dumps(
                    build_agent_payload(filename, env, placeholder_llm_id), indent=2, ensure_ascii=False
                )
            )
        return 0

    if not api_key:
        print("RETELL_API_KEY is not set — cannot provision against the live Retell API.", file=sys.stderr)
        return 1

    client = RetellManagementClient(api_key, base_url)
    try:
        existing_llm_id = env.get("RETELL_LLM_ID", "")
        if existing_llm_id:
            llm = client.update_llm(existing_llm_id, llm_payload)
        else:
            llm = client.create_llm(llm_payload)
        llm_id = llm["llm_id"]
        print(f"LLM ready: {llm_id}")

        agent_ids = {}
        for key, filename in (
            ("english", "agent_config.english.json"),
            ("multilingual", "agent_config.multilingual.json"),
        ):
            payload = build_agent_payload(filename, env, llm_id)
            existing_agent_id = env.get(f"RETELL_AGENT_ID_{key.upper()}", "")
            agent = (
                client.update_agent(existing_agent_id, payload)
                if existing_agent_id
                else client.create_agent(payload)
            )
            agent_ids[key] = agent["agent_id"]
            print(f"Agent ready ({key}): {agent['agent_id']}")

        for branch_env_key in (
            "RETELL_PHONE_NUMBER_BRANCH_JUBILEE_HILLS",
            "RETELL_PHONE_NUMBER_BRANCH_HITEC_CITY",
        ):
            phone_number = env.get(branch_env_key, "")
            if not phone_number:
                continue
            client.update_phone_number(phone_number, inbound_agent_id=agent_ids["multilingual"])
            print(f"Routed {phone_number} -> multilingual agent ({agent_ids['multilingual']})")

        print(
            "\nDone. Persist these IDs back into your .env: "
            f"RETELL_LLM_ID={llm_id}, RETELL_AGENT_ID_ENGLISH={agent_ids['english']}, "
            f"RETELL_AGENT_ID_MULTILINGUAL={agent_ids['multilingual']}"
        )
    finally:
        client.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
