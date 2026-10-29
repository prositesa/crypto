"""Reviewer killer tests (P78-2 rv23) for the survivors on the Claude-ownable oracles."""

from __future__ import annotations

import pytest

from trader_domain.brain_cli import extract_login
from trader_domain.brain_specs import AGY_SPEC, CLAUDE_SPEC
from trader_harness.providers.claude.prep import EntryView, ancestor_refusal


def test_a_long_run_without_a_digit_is_not_token_shaped() -> None:
    """R06: the token-shaped rule needs digits AND lower AND upper case (B5 docstring)."""
    letters = "aB" * 25  # 50 letters, both cases, no digit, no known prefix
    assert not extract_login(f"Code: {letters}", AGY_SPEC).token_shaped
    assert not extract_login(f"Code: {letters}", CLAUDE_SPEC).token_shaped
    assert extract_login(f"Code: {letters}7", AGY_SPEC).token_shaped


@pytest.mark.parametrize("mode", [0o1755, 0o2755, 0o4755])
def test_an_ancestor_with_a_special_mode_bit_is_refused(mode: int) -> None:
    """R09: sticky, setgid and setuid ancestors are refused (SPECIAL_MODE_BITS)."""
    view = EntryView(exists=True, is_symlink=False, is_dir=True, is_file=False, mode=mode, uid=0)
    assert ancestor_refusal(view, uid=1101) == "ancestor_mode"
    plain = EntryView(exists=True, is_symlink=False, is_dir=True, is_file=False, mode=0o755, uid=0)
    assert ancestor_refusal(plain, uid=1101) is None
