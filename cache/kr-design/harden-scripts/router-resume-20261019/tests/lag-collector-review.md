# Independent read-only lag collector review

Reviewed `diagnostics/collect_lag_window.py` SHA256 `761f005cc35731283bf03d9b7447966fdca05a6f1ee6236a720c0617b6c44dbe` locally on2026-10-19; no remote execution or source edits.

The fixed five raw paths, fixed source/log paths, exact saved endpoint range, per-file2GiB and line8MiB limits, partial-line handling, frozen read endpoint, inode/truncation checks and anchored byte SHA are suitable for bounded public read-only diagnostic evidence. The full mode retains every selected new-threshold lag row with byte offsets rather than replacing earlier exceptions with a later tail. Timestamp/JSON validation scope is explicitly reported. Saved-range and full-ledger receipts remain distinct.

Evidence limits communicated to parent and source helper:

- `coverage_complete` proves presence of all required symbols/index, not exclusive ownership of every book row. Foreign book symbols are ignored; book JSON decoding stops once required coverage is found. `ownership_checks_pass` therefore checks the selected decoded rows, all candidate lag/index rows, and anchored gaps, not every subsequent book row. The result must not be described as a complete all-row partition audit without an additional complete audit.
- `same_pid_still_live` is reported but is not a condition of `complete`; boot/source identity is not compared to the anchor. Full scanning after a restart/source change can include later-process rows above the old start timestamp threshold. Before attributing a full result to the old candidate, independently verify PID/start_ticks, boot and exact source hashes against the anchor/cutover. Otherwise mark the identity/interval mixed or unverified. `complete` currently means the requested file scan completed, not that process provenance or acceptance passed.
- It scans the anchor's fixed UTC day and at most2GiB per file. Rollover or a larger file needs a new explicit bounded range/receipt; neither may be silently treated as a clean complete24h ledger. Logs are bounded tails, not full ten-minute/24h continuity evidence.

The present frozen99, same-PID collection can provide meaningful causal/timing observations with these independent identity checks. Preserve all >20ms observations, including flagged >50ms; timing overlap with startup/aftercheck is correlation and cannot waive a failure. This collector does not start the U-KR-2360-day clock.
