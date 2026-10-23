# P17-02 A documented expiry field in apiRestrictions

- Plan line(s): .cache/p17-design/PLAN.md :1293, :1189 (second sentence), :1853 (second half)
- Plan text: :1293 "FN16 reads the official apiRestrictions documentation for an expiry field and wires it if documented (UNVERIFIED today)."
- Question: Does the official GET /sapi/v1/account/apiRestrictions documentation define an expiry or expiration field?
- Answer: No. The documented response fields are ipRestrict, createTime, enableReading, enableWithdrawals, enableInternalTransfer, enableMargin, enableFutures, permitsUniversalTransfer, enableVanillaOptions, enableFixApiTrade, enableFixReadOnly, enableSpotAndMarginTrading and enablePortfolioMarginTrading; createTime has no description. The wallet change log lists the endpoint's additions (2021-07-16 endpoint, 2023-11-02 enablePortfolioMarginTrading, 2024-11-08 two FIX fields); none is an expiry field.
- Sources (official; accessed 2026-10-23):
  - https://developers.binance.com/docs/wallet/account/api-key-permission
    Quote: "{ "ipRestrict": false, "createTime": 1623840271000, "enableReading": true,"
  - https://developers.binance.com/docs/wallet/change-log
    Quote: "Add 2 new response fields to GET /sapi/v1/account/apiRestrictions"
- Date: 2026-10-23
- Verdict: VERIFIED (none documented)
- What it changes in the plan: Settled as "no expiry field". FN16 :1293 wires nothing for expiry; :1189 "also uses a documented expiry field if FN16 finds one" has nothing to use; createTime is shown only as key age. Re-check only if the wallet change log adds a field.
- Review 2026-10-23 (reviewer finding REAL, label only): the label now reads "VERIFIED (none documented)", so it cannot be read as "an expiry field exists". Re-read 2026-10-23 at https://developers.binance.com/docs/wallet/account/api-key-permission: the same 13 response fields, none about expiry, createTime without a description. Plan impact unchanged.
