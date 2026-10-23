# P17-01 Binance 90-day expiry of trading keys without an IP allow-list

- Plan line(s): .cache/p17-design/PLAN.md :817, :1189, :1828, :1853 (first half)
- Plan text: :1828 "The 90-day rule comes from user reports and is UNVERIFIED." :817 "notify.key_age.expiry_days 90 (UNVERIFIED expiry)"
- Question: Do Binance API keys used for trading, without an IP allow-list, lose trading permission or expire 90 days after activation?
- Answer: Not under any rule Binance documents today. The rule did exist: from 2021-07-27 the "Enable Spot & Margin Trading" permission of a key without an IP whitelist was valid for 90 days (the announcement names only that Spot & Margin permission). Binance's own announcement now says those rules no longer apply as of 2023-10-24. The current API-key FAQ (last updated 2025-03-20) names no validity period; it limits unrestricted-IP system-generated HMAC keys to reading and lists self-generated Ed25519/RSA keys as one way to other permissions (our key is a self-generated Ed25519 key). A different risk is documented: a Binance security blog post dated 2025-03-24 says a key that is not IP-whitelisted and is inactive for 30 days is deleted.
- Sources (official; accessed 2026-10-23):
  - https://www.binance.com/en/support/announcement/updates-to-api-key-permission-rules-2021-07-26-11e4c2f44e7a47b9b5fc0e479c0b256f
    Quote: "The following API key permission rules are no longer applicable as of 2023-10-24."
  - https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072
    Quote: "Unrestricted-IP-Access HMAC API Key(s) won't have any permission other than reading."
  - https://www.binance.com/en/blog/security/how-to-use-an-api-key-securely-5-tips-from-binance-8638066848800196896
    Quote: "If your API key is not IP whitelisted and inactive for 30 days, it will be deleted."
- Date: 2026-10-23
- Verdict: CONTRADICTED (the 90-day rule; residual check NOT WEB-VERIFIABLE: the key's futures-trading permission and absence of a validity date, his API Management page at FN16 key creation)
- Corrected fact: No 90-day expiry has been documented since 2023-10-24 (and the old rule named only the Spot & Margin Trading permission). Documented today: unrestricted-IP HMAC keys are read-only (not our key type), and a key that is not IP-whitelisted and inactive for 30 days is deleted.
- What it changes in the plan: FN12 :817: notify.key_age.expiry_days 90 and notice_days [30,14,7,3,1] lose their exchange-expiry basis (keep them only as his own rotation reminder, worded as such, never "the key expires"). FN12 :1189 KEY COUNTDOWN: replace by key-health notices from FN16 (a permission flip, the key rejected or missing) plus an inactivity warning, e.g. when no signed request has used the key for 21 days (core stopped), before the 30-day deletion. Q18 :1826-1828: the 30/14/7/3/1 countdown and the 90-day sentence change accordingly; the static-IP allow-list stays optional hardening and also removes the inactivity deletion. Section 10 :1853 first half: the 90-day rule is closed, but its check "his API Management page" stays as an FN16 key-creation step (see Review 2026-10-23). Other plans that carry the same 90-day assumption are outside lane D.
- Review 2026-10-23 (reviewer finding REAL; verdict unchanged, two residual points added):
  - (a) The FAQ offers self-generated Ed25519/RSA keys as one route to other permissions, but does not say outright that an unrestricted-IP Ed25519 key may hold the futures-trading permission.
    https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072 (accessed 2026-10-23)
    Quote: "If you’d like to enable other permissions, please add IP access (IPv4 format) restrictions, use self-generated keys"
  - (b) The security blog does not define "inactive" for its 30-day deletion (for example whether read-only signed calls count) and names no effective date.
    https://www.binance.com/en/blog/security/how-to-use-an-api-key-securely-5-tips-from-binance-8638066848800196896 (accessed 2026-10-23)
  - Residual verdict: NOT WEB-VERIFIABLE (needs his account at FN16 key creation).
  - Plan impact added: FN16 at key creation confirms on his API Management page that the Ed25519 key without an IP allow-list holds the futures-trading permission and shows no validity date. If the permission is refused, Q18's IP allow-list is needed for trading; if a validity date is shown, the countdown is rebuilt on that date. The 21-day inactivity warning stays as written; because "inactive" is undefined, FN16's key-health notice (key rejected or missing) stays the backstop for a deletion.
