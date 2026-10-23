# MV-13: API-key expiry without a fixed IP (Binance rule; Bybit 90 days; OKX 14 days unused)

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :2029 (Q15), :2063 (U-19); context :193 (C14)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **CONTRADICTED (the Binance 90-day expiry is not current official policy); the Bybit and OKX parts of the same line are VERIFIED**

## Question

Without IP binding, when do Binance, Bybit and OKX keys expire?

## Answer

Bybit: a key created without IP binding expires after 90 days (API FAQ); query-api returns expiredAt/deadlineDay only for keys with no IP bound or after a password change. OKX: a key not linked to an IP with trade or withdraw permission expires after 14 days of inactivity; only authenticated calls count, and on WebSocket only the login counts (subscriptions and orders on an open connection do not); demo keys do not expire. Binance: the only official 90-day rule (announcement of 2021-07-26: the Spot & Margin trading permission of a key without IP whitelisting was valid 90 days) now carries the note that it is no longer applicable as of 2023-10-24. The current Binance FAQ (last updated 20 March 2025) states no expiry; it says an unrestricted-IP HMAC key can only read, and names self-generated keys (Ed25519 or RSA) as the alternative to IP restriction for other permissions.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/faq (FAQ on extending an API key)
   > "An API key created without binding IP address(es) will expire after 90 days."
2. https://www.okx.com/docs-v5/en/#overview-api-key-creation-api-key-security
   > "API keys that are not linked to an IP address and have trade or withdraw permissions will expire after 14 days of inactivity."
   Same section: only authenticated calls count; on WebSocket only the login counts.
3. https://www.binance.com/en/support/announcement/updates-to-api-key-permission-rules-2021-07-26-11e4c2f44e7a47b9b5fc0e479c0b256f (published 2021-07-26)
   > "Note: The following API key permission rules are no longer applicable as of 2023-10-24."
   The withdrawn rule: Spot & Margin trading permission valid 90 days without IP whitelisting.
4. https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072 (page: last updated 20 March 2025)
   > "Unrestricted-IP-Access HMAC API Key(s) won't have any permission other than reading."
   No expiry, deletion or inactivity rule on the page.

## What it changes in the plan

Corrected fact: Binance documents no key expiry today; its 2021 90-day rule ended on 2023-10-24; an unrestricted-IP HMAC key is read-only, while a self-generated Ed25519 key (the plan's Binance key, :466) may carry trading permission without an IP restriction. Text to change: Q15 (:2029) 'Binance's rule is UNVERIFIED' -> 'Binance documents no expiry (2021 rule withdrawn 2023-10-24)'; U-19 (:2063) 'The Binance 90-day key expiry' -> 'no documented Binance expiry; his API Management page is read for any field'; FN16 must not run a 90-day countdown for Binance unless his page shows one. OKX keepalive (Q15 'keepalive') must be an authenticated REST call or a WS login, because WS subscriptions and orders do not count.

## Still open / settled by

His own Binance API Management page (NOT WEB-VERIFIABLE) for any per-key field.
