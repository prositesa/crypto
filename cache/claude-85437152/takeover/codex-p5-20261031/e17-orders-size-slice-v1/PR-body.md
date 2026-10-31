Add a bounded LIVE orders read port over the existing core.db writer. Reads verify the audit/materialized rows, preserve stable ordering and exact monetary text, and project only the public fields. Explicit writer wait bounds, cancellation, malformed inputs and the full response-frame cap fail closed without writing.

This is the first concrete E17 read capability; connecting it to the service and adding other read producers follow separately. The complete earlier E17 implementation and its evidence remain preserved. The final CORE bundle contains 387 code/test lines, 389 including HANDOFF, within the 400-line limit.

Scoped Ruff, formatting and strict mypy passed on the current main inputs. Seventeen new cases and the affected architecture checks are running on both x86 and native ARM. The integrated review and required final gates remain open, so this PR stays a draft.
