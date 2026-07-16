# Webhook contract & local testing

This directory holds **example payloads only** — the actual webhook
handlers are Django views at `backend/apps/voice/api/views.py`, routed at:

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/voice/webhooks/tools/<tool_name>/` | Retell custom-function call → dispatches to `apps.voice.tools.TOOL_REGISTRY[tool_name]` |
| `POST /api/v1/voice/webhooks/call-events/` | Retell call lifecycle (`call_started`, `call_ended`, `call_analyzed`) |

Both endpoints require a valid `X-Retell-Signature` header (HMAC-SHA256 of
the raw request body, keyed with `RETELL_WEBHOOK_SIGNING_SECRET`) — see
`backend/apps/voice/services/retell_signature.py`. Requests without a
valid signature get a `403`.

## Testing locally with curl

With the backend running (`docker compose up backend` or `manage.py
runserver`) and `RETELL_WEBHOOK_SIGNING_SECRET=test-signing-secret` set in
your `.env`:

```bash
BODY='{"call":{"call_id":"call_test_1","from_number":"+919812345678","to_number":"+914000000001"},"args":{"query":"jubilee hills"}}'
SECRET="test-signing-secret"
SIGNATURE=$(python3 -c "import hmac,hashlib,sys; print(hmac.new(sys.argv[1].encode(), sys.argv[2].encode(), hashlib.sha256).hexdigest())" "$SECRET" "$BODY")

curl -X POST "http://localhost:8000/api/v1/voice/webhooks/tools/search_branch/" \
  -H "Content-Type: application/json" \
  -H "X-Retell-Signature: $SIGNATURE" \
  -d "$BODY"
```

## Example payloads in this directory

- `examples/call_started.json` — fired the instant Retell answers the call; creates the `CallSession` row.
- `examples/call_ended.json` — fired on hangup; carries the transcript, recording URL, and `disconnection_reason` (used to decide `COMPLETED` vs `DROPPED`).
- `examples/call_analyzed.json` — fired after Retell's async post-call analysis finishes; carries `custom_analysis_data.outcome` and `detected_language`, matching the fields declared in `voice/retell/agent_config.*.json`'s `post_call_analysis_data`.
- `examples/tool_call_book_appointment.json` — a representative custom-function invocation; the shape every one of the 12 tools receives (`call`, `name`, `tool_call_id`, `args`).

## A note on payload accuracy

These shapes follow Retell's documented v2 conventions as of this
writing. `backend/apps/voice/api/views.py` parses them defensively
(accepting a couple of plausible field-name variants) precisely because
this project was built without a live Retell trial account to verify
against — re-confirm exact field names against a real webhook delivery
(Retell's dashboard lets you replay a real call's webhook payload) before
go-live, and adjust the parsing in `ToolCallWebhookView`/
`CallLifecycleWebhookView` if anything differs.
