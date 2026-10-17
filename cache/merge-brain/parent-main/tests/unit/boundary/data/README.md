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
