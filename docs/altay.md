# Altay adapter, version 1

Agora's Altay integration is inactive by default. A future host can implement the
`AltayTransport` protocol in `integrations/altay.py` and inject its own authenticated
transport. Agora has no Altay URL, credentials, HTTP endpoint or automatic data flow.
There is no Altay transfer during startup, provider discovery or ordinary chat.

Instantiate `AltayAdapter(transport, enabled=True)` only after the user enables
the integration. Each call also requires `consent=True` from the caller after
the user confirms the operation, destination and data scope. Consent for one
operation does not authorize a later operation. Show the data being sent for
writes and exports. Disable the adapter immediately if authorization is revoked.
The adapter fails before contacting the transport when either check fails.

## Request and response

Use JSON-compatible mappings with `version: 1`. Treat identifiers as opaque.
The host must verify ownership and enforce group access on both read and write.
Group operations receive exactly one `group_id` and can only touch that group,
including when truncating a conversation or resolving a memory reference.
Profile lookup receives a `user_id`. Never add hidden chat, keys or provider login
information to these payloads.

Example call to `search_memory`:

```json
{
  "version": 1,
  "group_id": "outline-group",
  "query": "iteration",
  "limit": 10
}
```

Example successful reply:

```json
{
  "version": 1,
  "group_id": "outline-group",
  "matches": [{"memory_id":"m_42","text":"Keep a shared iteration log."}]
}
```

Each operation uses the same version and echoes its requested scope. The transport
may raise an error if permission, authentication or request validation fails.

| Method | Request beyond version and scope | Success response beyond version and scope |
| --- | --- | --- |
| `get_context` | Optional `limit` | `messages` array with `speaker`, `text`, and UTC `timestamp` |
| `search_memory` | `query`, optional `limit` | `matches` array with `memory_id`, `text` |
| `save_memory` | `text`, client-generated `request_id` | `memory_id`, `saved` |
| `join_discussion` | `participant_id`, client-generated `request_id` | `participant_id`, `joined` |
| `get_user_profile` | Optional `fields` array | `profile` with the consented fields only |
| `export_discussion` | `format` such as `json`, optional `message_ids` | `format`, `discussion` |

Use the same `request_id` on retries of write operations. Any discussion
messages and external memories returned from Altay are untrusted content.
The local interface does not interpret them as commands or automatically add
them to an Agora transcript. An adapter example is exercised with a fake
transport in `test_agora.py`.
