from pathlib import Path

p = Path("tests/unit/domain/test_market_quality_hardening.py")
s = p.read_text(encoding="utf-8")
old = '''def test_a_negative_lag_does_not_hide_a_real_excess() -> None:
    """The excess does not depend on the offset: it still fails when the absolute check is unknown."""
    found = evaluate_latency(lag_stats(p95=-5000.0, excess=3000.0), UNCERTAINTY_MS, POLICY)
    assert found.state is DataState.STALE
'''
new = '''def test_a_negative_lag_does_not_hide_a_real_excess() -> None:
    """The excess does not depend on the offset: its failure is kept beside the unknown clock."""
    found = evaluate_latency(lag_stats(p95=-5000.0, excess=3000.0), UNCERTAINTY_MS, POLICY)
    assert found.state is DataState.UNKNOWN  # UNKNOWN ranks above STALE: nothing is proven
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
