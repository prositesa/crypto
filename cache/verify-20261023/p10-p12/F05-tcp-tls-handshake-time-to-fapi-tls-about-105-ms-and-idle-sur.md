# F05 TCP+TLS handshake time to fapi (TLS about 105 ms) and idle survival of a pre-opened connection

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs the M0 / BT17 handshake probe and idle-survival test from the router) |
| Plan line(s) | P10 PLAN:659, 2418; P12 PLAN:164, 429, 1500 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does a fresh write connection cost one more round trip for TLS (about 105 ms), and how long does an idle TLS connection to fapi survive?

## Answer

Protocol basis VERIFIED: in TLS 1.3 the client may send application data only after its Finished message, i.e. after one round trip following the TCP handshake (TLS 1.2 needs two). So 'TLS about 105 ms = one more RTT equal to the measured TCP connect' holds only if fapi negotiates TLS 1.3 without a HelloRetryRequest at the same edge. Whether it does, and the idle-connection lifetime, are not published by Binance (no keep-alive statement found).

## Sources (official only, unless labelled)

1. https://www.rfc-editor.org/rfc/rfc8446.html
   - Quote (words: 18): "Application Data MUST NOT be sent prior to sending the Finished message, except as specified in Section 2.3."
   - Note: Section 2
   - Accessed: 2026-10-23

## What it changes in the plan

None now. If the probe shows TLS 1.2 or a HelloRetryRequest, P12 C5 (PLAN:164) and the L_order row (PLAN:429) gain one more RTT (about 105 ms).
