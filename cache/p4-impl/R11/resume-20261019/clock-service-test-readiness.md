# Native clock-bundle test readiness

Only `tests/unit/ctl/test_clock_service.py` is owned and changed. Final SHA `af664b5b3a4f15abd57198cefac506addda8bf848a99a1cfdb14c9192a687d4a`; first syntax-valid source `ac3cd5b7` is recoverable, and the finite first-to-final diff is saved. Product sources remain frozen `437eb69f` / `e5edeaee`.

All three actual final static commands pass: Ruff check, format check and ordinary strict mypy `--no-incremental` on this one new module. Earlier actual34 Ruff findings, format failure,5 own typing findings and the later one-line formatting finding remain raw evidence; they are static findings, not fabricated runtime failures. No test, collection or product import has been executed here.

The new tests use genuine request/parse/probe/CAS and real task-context execution. Cancellation separately blocks the actual warm-up and the second configured-provider measured request. Cleanup failure/cancellation and session setup failure each require a following actual sync probe to succeed. Financial and invalidation races retain the actual winning root and complete financial projections. Strict diagnostic reports and literal native rounding remain separate from authority.

Root and independent peer review must precede the first focused runtime. Existing test modules are unchanged. No full R11, current runtime hook closure, source authentication, dispatch or durability acceptance is implied.
