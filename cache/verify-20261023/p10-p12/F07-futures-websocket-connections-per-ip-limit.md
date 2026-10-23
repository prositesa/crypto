# F07 Futures WebSocket connections-per-IP limit

| Field | Value |
|---|---|
| Verdict | VERIFIED |
| Plan line(s) | P10 PLAN:2420 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does Binance document a connections-per-IP (or connection-attempt) limit for USD-M market streams?

## Answer

Still not documented for USD-M market streams on 2026-10-23. The documented limits are per connection: 10 incoming messages per second, at most 1024 streams, 24 h validity, a server ping every 3 minutes with a 10-minute pong window; IPs that are repeatedly disconnected may be banned. The USD-M WebSocket API (orders) charges 5 weight per handshake. The plan's statement 'not documented' is correct.

## Sources (official only, unless labelled)

1. https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/websocket-market-streams
   - Quote (words: 22): "WebSocket connections have a limit of 10 incoming messages per second. A single connection can listen to a maximum of 1024 streams."
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-api-general-info
   - Quote (words: 6): "WebSocket handshake attempt costs 5 weight."
   - Note: WebSocket API, not market streams
   - Accessed: 2026-10-23

## What it changes in the plan

None. P10's kline shards of at most 450 streams (PLAN:431) fit under 1024; the Phase 3 cap of 30 reconnects an hour per host stays; the OP8 soak keeps observing.
