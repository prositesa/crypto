# U-FV-35a: What is the Kraken spot WebSocket token lifetime (GetWebSocketsToken)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1111, 1852, 2256 (U-FV-35)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What is the Kraken spot WebSocket token lifetime (GetWebSocketsToken)?

## Answer

Use within 15 minutes of creation (expires = 900 s); once a private subscription is made and kept, it does not expire.

## Sources (official; quotes of at most 25 words)

- URL: https://docs.kraken.com/api/docs/rest-api/get-websockets-token
  - Quote: "should be used within 15 minutes of creation ... it does not expire once a successful Websockets connection and private subscription has been made"
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

1111/1852: fetch a fresh token for every reconnect and use it at once; no periodic renewal while the connection is held.
