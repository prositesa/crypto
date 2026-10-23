# X-BY-USDCPERP: Do Bybit USDC perpetuals need the Options key group (OptionsTrade)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 408, 2198
- Verdict: VERIFIED as documented (the group covers USDC perps); whether it is required is settled by the FV14 signed read (10005)
- Accessed: 2026-10-23

## Question

Do Bybit USDC perpetuals need the Options key group (OptionsTrade)?

## Answer

Documented: the Options group is the 'USDC Contract' permission and "supports trade option and USDC perpetual". Not documented: that it is REQUIRED for USDC perps under the Unified Trading Account, where USDC perps are category=linear and the ContractTrade group ("Permission of contract trade") may cover them; the Options-group text may predate UTA. The FV14 signed read settles it (a 10005 answer names the missing group).

## Sources (official; quotes of at most 25 words)

- URL: https://bybit-exchange.github.io/docs/v5/user/apikey-info
  - Quote: "Permission of USDC Contract. It supports trade option and USDC perpetual."
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://bybit-exchange.github.io/docs/v5/user/apikey-info
  - Quote: "ContractTrade array Permission of contract trade Order , Position"
  - Source date / kind: developer docs (same response table); accessed 2026-10-23
- URL: https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey
  - Quote: "Options: USDC Contract. ["OptionsTrade"]"
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

Rows 408 and 2198: 'needs ... the Options key group, UNVERIFIED' becomes 'the Options group covers USDC perps (documented); whether it is required is settled by the FV14 signed read (10005)'. Consequence kept (safe either way): if OptionsTrade is ticked on the MAIN key, that key can also trade options on MAIN, so GUARD.SLOT_SCOPE must refuse category=option on MAIN (options only on SUB, C-FV3).

## Review correction (2026-10-23)

- Was: VERIFIED, "Yes: the Options group ... covers options and USDC perpetuals", read as REQUIRED. The source says the group covers USDC perps; it does not say the group is required under UTA.
- Pre-review copy: pre-review/X-BY-USDCPERP.md.
