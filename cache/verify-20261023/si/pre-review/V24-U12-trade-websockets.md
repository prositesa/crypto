# V24: Bybit /v5/trade auth, OKX WS order op, Binance session.logon

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3385, 245, 2809
- Unverified item: U12
- Access date: 2026-10-23

## Question
Does the Bybit /v5/trade socket use the private-stream auth; does OKX take order ops on the private socket; does Binance session.logon exist?

## Answer
Yes to all three. Bybit's /v5/trade takes op auth with api key, expires and signature, and links to the private-stream signature (HMAC over GET/realtime plus expires). OKX's WS place order is on /ws/v5/private and needs login (quote from the search engine's extract of the official page; the direct fetch was truncated before that section; the plan's local DOC copy agrees). Binance USD-M WebSocket API session.logon exists, Ed25519 keys only, and later requests may omit apiKey and signature.

## Sources (official, accessed 2026-10-23)
- https://bybit-exchange.github.io/docs/v5/websocket/trade/guideline : "Please click here to generate signature"
- https://www.okx.com/docs-v5/en/ : "URL Path /ws/v5/private (required login)"
- https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-api-general-info : "Only Ed25519 keys are supported for this feature. ... you can omit apiKey and signature parameters for future requests"

## Verdict
VERIFIED

## What it changes in the plan
None. Confirms C23 and line 2809: a logged-on session is a bearer trading capability and stays in sbox.
