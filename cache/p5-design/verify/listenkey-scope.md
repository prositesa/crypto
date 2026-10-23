# P5-P1 verify: one listenKey per account or per key

- Fact: whether there is one listenKey per account or per key (P5 plan lines 1981, 2002).
- Verdict: VERIFIED (DOC): one ACTIVE listenKey per account (per venue); a new POST returns the existing
  key instead of creating a second one.
- Checked: 2026-10-23 by Kimi Code (P5-P1)

## Sources (all fetched 2026-10-23)

- USDⓈ-M, https://developers.binance.com/docs/derivatives/usds-margined-futures/user-data-streams
  (official "Start User Data Stream"): "Start a new user data stream. The stream will close after
  60 minutes unless a keepalive is sent. If the account has an active `listenKey`, that `listenKey` will
  be returned and its validity will be extended for 60 minutes."
- COIN-M, https://developers.binance.com/docs/derivatives/coin-margined-futures/user-data-streams
  (official): "A User Data Stream `listenKey` is valid for 60 minutes after creation. Doing a `PUT` on a
  `listenKey` will extend its validity for 60 minutes... Doing a `DELETE` on a `listenKey` will close the
  stream and invalidate the `listenKey`. Doing a `POST` on an account with an active `listenKey` will
  return the currently active `listenKey` and extend its validity for 60 minutes."

## Wording (exact)

- "If the account has an active `listenKey`, that `listenKey` will be returned and its validity will be
  extended for 60 minutes." (USDⓈ-M)
- "Doing a `POST` on an account with an active `listenKey` will return the currently active `listenKey`..."
  (COIN-M)

## Notes for the P5 plan

- One listenKey per account per venue (fapi and dapi are separate streams with separate keys); a second
  POST does not create a parallel key, so two processes sharing one account share one stream owner —
  the plan's single-owner user-stream design is correct.
- Keepalive: PUT every <60 minutes; a single websocket connection is valid 24 hours (official CM page),
  so reconnect daily on the same listenKey.
