# MV-13: API-key expiry without a fixed IP (Binance rule; Bybit 90 days; OKX 14 days unused)

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :2029 (Q15), :2063 (U-19); context :193 (C14)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action); review correction 2026-10-23
- Verdict: **CONTRADICTED (the Binance 90-day expiry rule was withdrawn on 2023-10-24); corrected fact: Binance deletes a key that has no IP whitelist and is inactive for 30 days (official security blog, 2025-03-24); what counts as activity is NOT WEB-VERIFIABLE; the Bybit and OKX parts of the same line are VERIFIED**

## Question

Without IP binding, when do Binance, Bybit and OKX keys expire?

## Answer

Bybit: a key created without IP binding expires after 90 days (API FAQ); query-api returns expiredAt/deadlineDay only for keys with no IP bound or after a password change. OKX: a key not linked to an IP with trade or withdraw permission expires after 14 days of inactivity; only authenticated calls count, and on WebSocket only the login counts (subscriptions and orders on an open connection do not); demo keys do not expire. Binance: the only official 90-day rule (announcement of 2021-07-26: the Spot & Margin trading permission of a key without IP whitelisting was valid 90 days) now carries the note that it is no longer applicable as of 2023-10-24. The current Binance FAQ (last updated 20 March 2025) is silent on expiry or deletion; it says an unrestricted-IP HMAC key can only read, and names self-generated keys (Ed25519 or RSA) as the alternative to IP restriction for other permissions. The FAQ's silence does not mean there is no rule: Binance's official security blog (2025-03-24) says a key that is not IP whitelisted and is inactive for 30 days is deleted, and that an IP whitelist avoids the deletion. The blog does not distinguish key types and does not define activity, so it is applied to the plan's Ed25519 key, and what counts as activity stays open.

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
5. https://www.binance.com/en/blog/security/how-to-use-an-api-key-securely-5-tips-from-binance-8638066848800196896 (published 2025-03-24)
   > "If your API key is not IP whitelisted and inactive for 30 days, it will be deleted."
   Same article: an IP whitelist avoids the automatic deletion. It does not define activity or distinguish key types.

## What it changes in the plan

Corrected fact (review correction 2026-10-23): the 2021 90-day Spot & Margin rule ended on 2023-10-24, but Binance deletes a key that has no IP whitelist and is inactive for 30 days (security blog, 2025-03-24). An unrestricted-IP HMAC key is read-only, while a self-generated Ed25519 key (the plan's Binance key, :466) may carry trading permission without an IP restriction, and such a key is exposed to the 30-day deletion unless Q15 binds an IP. Text to change: Q15 (:2029) 'Binance's rule is UNVERIFIED' -> 'Binance deletes a key without an IP whitelist after 30 days of inactivity (2021 90-day rule withdrawn 2023-10-24)'; U-19 (:2063) 'The Binance 90-day key expiry' -> 'what counts as activity for Binance's 30-day inactivity deletion (NOT WEB-VERIFIABLE: his key's observed behaviour or Binance support)'. FN16/MV22 KEEP a Binance inactivity countdown (30 days from the last successful signed call) whenever the key has no IP whitelist, and the program needs a Binance keepalive (an authenticated signed REST call well within 30 days) whenever the key has no IP whitelist. OKX keepalive (Q15 'keepalive') must be an authenticated REST call or a WS login, because WS subscriptions and orders do not count.

## Still open / settled by

What counts as activity for the Binance 30-day deletion (NOT WEB-VERIFIABLE: his key's observed behaviour, or Binance support); his own Binance API Management page for any per-key field.

## Review correction 2026-10-23

The pre-review version (pre-review/MV-13_U-19_key-expiry-binance-bybit-okx.md) kept the right CONTRADICTED verdict for the 90-day rule but gave a wrong corrected fact ('Binance documents no key expiry today') and told FN16/MV22 to drop the Binance countdown. The review (high) cited the Binance security blog; re-checked on that page on 2026-10-23 (title 'How to Secure Your API Keys on Binance', dated 2025-03-24, quote above): REAL. The corrected fact, the Q15/U-19 replacement texts and the FN16/MV22 instruction were changed; the Bybit and OKX parts are unchanged.
