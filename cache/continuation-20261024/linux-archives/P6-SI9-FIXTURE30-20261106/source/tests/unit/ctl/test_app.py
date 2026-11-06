"""The dispatcher: which words reach which handler, the usage text, and the key flow end to end.

The ``key`` and ``secret`` handlers belong to the Vault package and are tested there; here the
tests show that the dispatcher routes to them, never to the exchange, and that the whole path a
user takes (make a key, store its id, read it back as a ready key) works through one command line.
"""

import io

import pytest

from tests.unit.ctl.support import LABEL, clean_wiring, run_ctl
from tests.unit.vault.support import FakeConsole, canary
from trader.admin.ctl import app
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_OK, EXIT_USAGE
from trader.admin.ctl.real_wiring import BinanceWiring, production_settings
from trader.admin.vault.commands import CommandContext, command_registry
from trader.admin.vault.keypairs import KeyManager
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import Masker
from trader_domain.clock import ManualClock
from trader_domain.key_model import ExchangeKeyModel

API_KEY_ID = "Z" * 40
START_NS = 1_791_504_000 * 1_000_000_000


def test_the_usage_lists_every_command_of_every_group() -> None:
    text = "\n".join(app.usage_lines())
    for group, name in command_registry():
        assert f"{group} {name}" in text
    assert "exchange ping" in text
    assert "exchange status" in text
    assert "--symbols" in text
    assert "--clock-samples" in text
    assert "hidden prompt" in text
    assert "exit codes: 0 all checks passed" in text


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["unknown"],
        ["unknown", "command"],
        ["key"],
        ["key", "frobnicate"],
        ["secret"],
        ["exchange"],
        ["exchange", "frobnicate"],
        ["exchange", "ping", "extra"],
    ],
)
def test_an_unknown_command_line_prints_the_usage_and_exits_with_two(argv: list[str]) -> None:
    wiring = clean_wiring(API_KEY_ID)
    result = run_ctl(argv, wiring)
    assert result.code == EXIT_USAGE
    assert result.stdout == ""
    assert "exchange status" in result.stderr
    assert wiring.events == []


def test_the_usage_never_echoes_what_was_typed() -> None:
    typed = canary("TYPED")
    result = run_ctl([typed, typed], clean_wiring(API_KEY_ID))
    assert result.code == EXIT_USAGE
    assert typed not in result.everything


def test_key_and_secret_commands_reach_the_vault_and_never_the_exchange() -> None:
    wiring = clean_wiring(API_KEY_ID)
    empty = run_ctl(["key", "list"], wiring)
    assert (empty.code, empty.stdout.strip()) == (EXIT_OK, "No key pairs are stored.")
    assert run_ctl(["secret", "list"], wiring).code == EXIT_OK
    assert wiring.events == []
    assert wiring.adapter.calls == []


def _real(vault: InMemoryVault, clock: ManualClock) -> BinanceWiring:
    return BinanceWiring(
        keys=KeyManager(vault, clock),
        vault=vault,
        clock=clock,
        masker=Masker(),
        settings=production_settings(),
        key_model=ExchangeKeyModel.SEPARATE_READ_TRADE,
    )


def test_the_user_path_from_a_new_key_to_a_ready_key() -> None:
    vault = InMemoryVault()
    clock = ManualClock(START_NS)
    wiring = clean_wiring(API_KEY_ID)

    generated = run_ctl(["key", "generate", LABEL], wiring, vault=vault, clock=clock)
    assert generated.code == EXIT_OK
    assert "BEGIN PUBLIC KEY" in generated.stdout
    assert "BEGIN PRIVATE KEY" not in generated.everything
    assert "not set" in run_ctl(["key", "list"], wiring, vault=vault, clock=clock).stdout

    stored = run_ctl(
        ["key", "set-id", LABEL], wiring, vault=vault, clock=clock, hidden=[API_KEY_ID, API_KEY_ID]
    )
    assert stored.code == EXIT_OK
    assert API_KEY_ID not in stored.everything

    listed = run_ctl(["key", "list"], wiring, vault=vault, clock=clock)
    assert LABEL in listed.stdout
    assert "not set" not in listed.stdout
    assert API_KEY_ID not in listed.everything

    info = _real(vault, clock).read_key(LABEL)
    assert info.api_key_id == API_KEY_ID
    assert info.fingerprint_sha256 in generated.stdout


def test_status_through_the_real_wiring_stops_at_a_pair_without_an_id_and_builds_no_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("a transport was created for a key that is not ready")

    monkeypatch.setattr("trader.admin.ctl.real_wiring.create_transport", forbidden)
    vault = InMemoryVault()
    clock = ManualClock(START_NS)
    run_ctl(["key", "generate", LABEL], clean_wiring(API_KEY_ID), vault=vault, clock=clock)
    out, err = io.StringIO(), io.StringIO()
    context = CommandContext.create(vault, clock, FakeConsole(), out, err)
    code = app.run(context, _real(vault, clock), ["exchange", "status"])
    assert code == EXIT_NOT_RUN
    assert out.getvalue() == ""
    assert f"key set-id {LABEL}" in err.getvalue()
