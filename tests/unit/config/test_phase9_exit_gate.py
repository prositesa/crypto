"""Phase 9 exit evidence is a gate input, never a Settings default or acceptance row."""

from trader.config import keys
from trader.config.phase_gate import evaluate_phase_exit, exit_names


def test_phase9_registers_its_documented_checks_without_passing_an_empty_gate() -> None:
    expected = (
        "aal_scenarios_pass",
        "invented_decisions",
        *keys.COMMON_EXIT_NAMES,
    )
    assert exit_names(9) == expected
    missing = evaluate_phase_exit(9, {})
    assert missing.phase == 9
    assert not missing.passed
    assert missing.missing == expected
    assert missing.failed == ()
    assert missing.unexpected == ()
