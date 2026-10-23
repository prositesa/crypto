# U-FV-05a: Does Binance enableMargin ('Enable Margin Loan, Repay & Transfer') alone permit wallet transfers?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1637, 2194, 2226 (U-FV-5)
- Verdict: STILL UNVERIFIED
- Accessed: 2026-10-23

## Question

Does Binance enableMargin ('Enable Margin Loan, Repay & Transfer') alone permit wallet transfers?

## Answer

Not stated anywhere. Evidence: the permission name still says 'Transfer'; the dedicated margin transfer endpoints (POST /sapi/v1/margin/transfer and /margin/isolated/transfer) were removed on 2024-03-31 and replaced by POST /sapi/v1/asset/transfer, whose page requires the separate 'Permits Universal Transfer' option (secondary (search index), not page read: the page body did not render on 2026-10-23, neither for lane D nor for the review). The api-key-permission page (read) describes that option as "a dedicated universal transfer API" and says "Each business's own transfer API rights are not affected by this authorization", so a margin-specific transfer right under enableMargin is neither confirmed nor ruled out. So no documented transfer path is opened by enableMargin alone, but no page says so explicitly.

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/margin_trading/best-practice
  - Quote: "check the setting to “Enable Spot & Margin Trading, and Enable Margin Loan, Repay & Transfer”, otherwise margin API calls will be rejected"
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://developers.binance.com/docs/margin_trading/change-log
  - Quote: "POST /sapi/v1/margin/isolated/transfer will be removed, please replace with POST /sapi/v1/asset/transfer"
  - Source date / kind: changelog entry 2024-01-09 (removal 2024-03-31 04:00 UTC); accessed 2026-10-23
- URL: https://developers.binance.com/docs/wallet/asset/user-universal-transfer
  - Quote: "(body not rendered for fetch; search index of this official page: the key must have 'Permits Universal Transfer' enabled)"
  - Source date / kind: secondary (search index), not page read; developer docs; accessed 2026-10-23
- URL: https://developers.binance.com/docs/wallet/account/api-key-permission
  - Quote: "Each business's own transfer API rights are not affected by this authorization"
  - Source date / kind: developer docs, field permitsUniversalTransfer (page read by the review); accessed 2026-10-23

## What it changes in the plan

None to the design: the conservative branch (FV-L13) holds; the evidence supports Q-FV-33's alternative if he wants it. FV5's signed read stays the settling step.

## Review correction (2026-10-23)

- The user-universal-transfer citation is marked secondary (search index), not page read; the read api-key-permission page is added. Verdict (STILL UNVERIFIED) and plan impact unchanged.
- Pre-review copy: pre-review/U-FV-05a.md.
