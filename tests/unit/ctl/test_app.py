"""The dispatcher: which words reach which handler and the usage text.

P6R-08 (SI9 single key custody): Core holds no key, vault or signing path, so the ``key`` and
``secret`` groups and the signed ``exchange status`` are retired. Asking for any of them gets the
usage (exit 2) and never reaches the wiring, the adapter or a key.
"""

import pytest

from tests.unit.ctl.leak_support import canary
from tests.unit.ctl.support import clean_wiring, run_ctl
from trader.admin.ctl import app
from trader.admin.ctl.exit_codes import EXIT_USAGE


def test_the_usage_lists_every_keyless_command_and_no_retired_one() -> None:
    text = "\n".join(app.usage_lines())
    assert "exchange ping" in text
    assert "--clock-samples" in text
    assert "market " in text
    assert "risk " in text
    assert "exit codes: 0 all checks passed" in text
    for retired in ("exchange status", "key generate", "key set-id", "secret set", "hidden prompt"):
        assert retired not in text


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["unknown"],
        ["unknown", "command"],
        ["key"],
        ["key", "list"],
        ["key", "generate", "binance_read"],
        ["key", "set-id", "binance_read"],
        ["secret"],
        ["secret", "list"],
        ["secret", "set", "name"],
        ["exchange"],
        ["exchange", "frobnicate"],
        ["exchange", "ping", "extra"],
        ["exchange", "status"],
        ["exchange", "status", "--symbols", "BTCUSDT"],
        ["--vault-key-fd", "3", "exchange", "ping"],
    ],
)
def test_an_unknown_or_retired_command_line_prints_the_usage_and_exits_with_two(
    argv: list[str],
) -> None:
    wiring = clean_wiring()
    result = run_ctl(argv, wiring)
    assert result.code == EXIT_USAGE
    assert result.stdout == ""
    assert "exchange ping" in result.stderr
    assert wiring.events == []
    assert wiring.adapter.calls == []


def test_the_usage_never_echoes_what_was_typed() -> None:
    typed = canary("TYPED")
    result = run_ctl([typed, typed], clean_wiring())
    assert result.code == EXIT_USAGE
    assert typed not in result.everything
