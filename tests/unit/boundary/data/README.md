# The OKX V5 POST paths of the saved doc copy (multi-venue plan, task MV0; finding MUT-MV-01)

`okx_v5_post_paths.txt` holds, one per line and sorted, the 142 unique paths that follow
`POST /api/v5/` in `.cache/mv-design/okx-v5/okx-docs-v5-en.txt`, the text copy of the official OKX
API guide https://www.okx.com/docs-v5/en/ (served 2026-10-15 21:17 UTC, `last-modified` 2026-10-13
10:52:48 GMT, `.cache/mv-design/okx-v5/docs-headers.txt`), which tests never read. A full stop that
ends a sentence of the doc is not part of a path; nothing else is edited.
`.cache/mv-impl/MUT-MV/extract_okx_post.py` wrote it.

Every path is a write of some kind: orders, algo and bot orders, spread and RFQ orders, transfers,
withdrawals, convert, loans, staking, account settings, API key changes. What it proves
(tests/unit/boundary/test_scope_mv_rule.py): the scope rule SCOPE-STREAM flags each one, whatever
its group, because the rule over the Bybit and OKX V5 APIs denies by default and lets only the named
read groups and read endpoints through. Before that fix, 117 of the 142 were flagged by no rule.
No Bybit doc copy exists in `.cache`, so the Bybit side is covered by the default itself (a property
over any unlisted path) and the Bybit write paths the plan names.

# The Kraken Derivatives paths (Kraken plan, task KR0)

`kraken_paths.txt` holds, one per line, the Kraken Derivatives paths that task KR0 of
`.cache/kr-design/PLAN.md` asks the scope rule to judge: every write and refused path named in the
plan's safe-box rows ([J], section 6.3, inserted in the SAFE BOX plan as 6.D KRAKEN ROWS), every
write path and every listed read of the saved DOC copies under
`.cache/kr-design/account-costs-history/evidence/docs` (the OpenAPI line of each page, such as
`post /sendorder` of send-order, `post /transfer` of initiate-wallet-transfer, `post /withdrawal`
of initiate-withdrawal-to-spot-wallet and `put /leveragepreferences` of set-leverage-settings,
and the endpoint names of the derivatives rate-limit page), and the reads the plan lists
(`KRAKEN_READ_GROUPS`, `KRAKEN_READS`). Tests never read the DOC copies.

Each row is `KIND METHOD PATH  # source`. KIND `DENY` must be a SCOPE-STREAM finding of
tests/architecture/rules/scope.py (bare, in upper case and inside a URL with a query string);
KIND `READ` must stay clean. A [J] row written with `*` (`subaccount/*`, `assignmentprogram/*`,
`rfqs/*`, `options-mm-*`, `portfolio-margining/*`) is checked with one example segment, marked
"(example)": the rule denies every path under it by default, so the example stands for all.
`PUT self-trade-strategy` is refused by name in [J], so the GET of the same path is not a listed
read (as `leveragepreferences` and `pnlpreferences`): the task that needs it grants it exactly.
What it proves (tests/unit/boundary/test_scope_kr_rule.py): the Kraken rule denies by default and
lets only the named read groups and read endpoints through, so no write of the plan or of the DOC
copies, and no path of another version, escapes it.
