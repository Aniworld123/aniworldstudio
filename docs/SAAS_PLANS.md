# ANIWORLD STUDIO — Free / Pro plans and usage quotas

## Current plan model

Every newly registered account starts on **Free**. Existing accounts are migrated to Free when the `plan` column is added. Administrators are exempt from metered limits.

| Resource | Free / month | Pro / month | Metering unit |
|---|---:|---:|---|
| AI | 30 | 1,000 | Accepted AI requests |
| TTS | 30,000 | 1,000,000 | Input text characters |
| Render | 10 | 300 | Output jobs; each batch item counts as one |

Limits use the UTC calendar month and reset at 00:00 UTC on the first day of the next month. Usage is isolated by username/account and resource. SQLite writes use an immediate transaction so concurrent requests cannot both spend the same remaining quota.

## Protected operations

- AI requests: chat, AI generation, AI connection test, AI-assisted music composition, and AI production.
- TTS characters: direct TTS, dialogue, batch TTS, music vocal generation, and the voiceover stage of AI production.
- Render jobs: audio editing/mixing, video sync, dialogue output, batch items, and AI production output.

`GET /api/account/usage` returns the authenticated account's plan, current period, reset timestamp, limits, used units, and remaining units.

When a limit is reached, metered endpoints return HTTP `429` with `detail.code = "quota_exceeded"` and the resource, usage, limit, requested units, and reset timestamp. Usage is recorded when a metered request is accepted; a downstream provider or rendering failure after acceptance does not automatically refund the units.

## Admin plan management

Only an authenticated administrator can change a user's plan:

```http
POST /api/admin/users/{username}/plan
Authorization: Bearer <admin-token>
Content-Type: application/json

{"plan":"pro"}
```

Use `{"plan":"free"}` to downgrade. Admin accounts cannot be changed through this endpoint. The admin user list includes the current plan, and the Admin UI exposes a Free/Pro selector.

## Billing and launch boundary

This implementation provides entitlement enforcement and manual admin plan assignment. It does **not** charge cards, process subscriptions, issue invoices, handle failed renewals, or automatically upgrade/downgrade accounts. Connect a payment provider and verify signed billing webhooks before enabling self-service Pro purchases.

For production SaaS, move the usage ledger and user database to a durable shared database before running multiple application instances. The current SQLite ledger is suitable for the repository's existing single-instance architecture, not a distributed deployment. Add provider-specific cost controls, request timeouts, abuse throttling, audit events, and alerts before public launch.
