# order-webhooks

A small service that receives order webhooks from shops, checks that they are genuine, stores each order
once and serves it back.

## Run it

```sh
uv sync
export WEBHOOK_SECRETS='{"acme": "change-me"}'
uv run uvicorn --factory order_webhooks.app:from_env --port 8000
```

| Variable | Meaning | Default |
|---|---|---|
| `WEBHOOK_SECRETS` | JSON object: sender name to its shared secret | required |
| `DATABASE_PATH` | SQLite file | `orders.db` |
| `TIMESTAMP_TOLERANCE_SECONDS` | How old a delivery may be | `300` |
| `RATE_LIMIT_PER_MINUTE` | Deliveries each sender may make per minute; `0` turns the limit off | `60` |
| `RATE_LIMIT_BURST` | Deliveries a sender may make at once, at least `1` | `20` |

## Endpoints

| Request | Answer |
|---|---|
| `POST /webhooks/orders` | `201` stored, `200` seen before, `400` bad body, `401` not genuine, `409` same id with another body, `413` too large, `429` too many |
| `GET /orders/{id}` | `200` with the order, or `404` |
| `GET /health` | `200` when the database answers, otherwise `503` |

Errors are JSON: `{"error": "<code>", "detail": "<what to do>"}`.

## Rate limit

Each sender has its own limit (a token bucket). Over it the answer is `429` with a `Retry-After` header in
seconds, and nothing is stored. Send the delivery again after that time, signed with a new timestamp if the old
one is by then too old. Every genuine delivery counts, repeats and bad orders too. Deliveries that are not
genuine get `401` and do not count, so this limit does not stop a flood of them.

The counts are kept in memory: they start over on a restart, and each worker process counts on its own.

## Sending a webhook

Each sender has a name and a secret. A delivery carries four headers:

| Header | Value |
|---|---|
| `X-Webhook-Sender` | the sender's name |
| `X-Webhook-Id` | a unique id for this delivery; a retry uses the same id |
| `X-Webhook-Timestamp` | Unix seconds when it was sent |
| `X-Webhook-Signature` | `sha256=` and the hex HMAC-SHA256 of `<timestamp>.<raw body>` with the sender's secret |

```sh
BODY='{"id": "A-1001", "total_cents": 4200, "currency": "EUR"}'
TS=$(date +%s)
SIG=$(printf '%s.%s' "$TS" "$BODY" | openssl dgst -sha256 -hmac 'change-me' | sed 's/^.* //')
curl -i localhost:8000/webhooks/orders \
  -H "X-Webhook-Sender: acme" -H "X-Webhook-Id: d-1" \
  -H "X-Webhook-Timestamp: $TS" -H "X-Webhook-Signature: sha256=$SIG" \
  -d "$BODY"
```

Send the same request again and the answer is `200` with `"duplicate": true`. Nothing is stored twice.

## Tests

```sh
uv run pytest -q
uv run ruff check .
```
