# Phases 10-11 fixtures (lane P0-5, scratch only)

Section 6.0 lane P0-5 of `.cache/p10-design/PLAN.md`. Nothing here is product code or a test: the owning tasks copy
what they need into `tests/.../data/` (tests never read `.cache`, L11) with these READMEs as the source note.

| fixture | label | what | where | proposed gz bytes |
|---|---|---|---|---|
| FX-1 | CAPTURED | 20 s full-universe window (3 connections) and 40 symbols x two 15-bar 1m windows (+60 look-back) | `fx1/` | CORE 1,495,938 (+ OPTIONAL 504,377) |
| FX-2 | — | not named or defined in the plan text; OP1's "captured exchangeInfo fixtures" (823 eligible on 2026-10-15) look like it but are outside this lane | — | — |
| FX-3 | SYNTHETIC | pump-shape DSL tables, the expander, two reference plans, draft decisions from the oracle | `fx3/` | code only (expected_decisions.json 8 KB) |
| FX-4 | CAPTURED | crash days 2020-03-12, 2021-05-19, 2025-10-10: 1m klines and 1m mark-price klines of 8 USD-M symbols, BTC warm-up day | `fx4/` | LEAN 720,774 (COLS 1,589,169; ROWS 2,199,613) |

Budget (L11: at most 3.5 MB gz for both phases): FX-1 CORE + FX-4 LEAN = **2,216,712** bytes, leaving about 1.28 MB
for FX-6 and the rest. FX-1 OPTIONAL and FX-4 COLS do not fit together with them; the lead chooses. A by-column store
of the FX-1 mark arrays would save about 384 KB more (measured, not built; see fx1/README.md).

Every build here is byte-reproducible (gzip mtime 0; each was rebuilt into scratch and all sha256 matched).
Network: only FX-4 used it (55 public GET requests, 470 documented weight, at most 24 in any 60 s, statuses 200 only).
FX-1 reuses the sibling capture; FX-3 is scripted.

Oracles: `../oracles/` (README there).
