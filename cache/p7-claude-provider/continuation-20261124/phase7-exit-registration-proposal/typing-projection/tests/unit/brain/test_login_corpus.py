"""The login-screen corpus is the oracle of the sign-in relay's detectors (brain plan task B6).

Every cell of ``tests/fixtures/brain/<provider>/login/`` (README: ``tests/fixtures/brain/LOGIN.md``)
runs through ``brain_cli.extract_login`` with its provider's spec and must give the view it names.
Each detector branch has a cell that tells the original from a mutant: exact host equality (a
look-alike, a sub-domain, a suffix-attached and a trailing-dot host), the user part, the scheme,
the port, the OSC-8 link target, the password prompt in English (whole words, the plural too)
and in each Arabic form, and the token shape with one cell per character class, both sides of
its 40-character bound and a token-shaped run inside an allowed URL (the URLs are left out of
the token check). Secret-shaped inputs are slots expanded here, and no corpus file holds any
shape the B5 secret scan forbids (mutations M61 and M68, design P78-2 T2).
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from tests.unit.brain.cli_fixtures import FIXTURES, fixture_paths
from tests.unit.brain.cli_fixtures import load as load_b5
from tests.unit.brain.test_fixture_conformance import FORBIDDEN_SHAPES
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import LoginView, UrlRefusal, extract_login
from trader_domain.brain_specs import SPECS

LOGIN_PROVIDERS: Final = (ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI)
CELL_COUNT: Final = 26
CELLS: Final = tuple(f"L{number:02d}" for number in range(1, CELL_COUNT + 1))
README: Final = FIXTURES / "LOGIN.md"
PTY_NEWLINE: Final = "\r\n"
PROVENANCES: Final = frozenset({"CAPTURED", "SYNTHETIC"})
_TOP_KEYS: Final = frozenset(
    {"scenario", "provider", "title", "provenance", "source", "derivation", "input", "expect"}
)
_INPUT_KEYS: Final = frozenset({"pty_lines", "slots"})
_EXPECT_KEYS: Final = frozenset(
    {
        "url_ok",
        "refusal",
        "refused_host",
        "paste_prompt",
        "password_prompt",
        "token_shaped",
        "success",
    }
)
_SLOT: Final = re.compile(r"\{([a-z_]+)\}")

# Secret-shaped inputs, kept in parts so that no file of the tree holds them whole.
_USERINFO_PARTS: Final = {
    ProviderId.CLAUDE_CLI: ("https://claude.ai", "@", "evil.example/oauth/authorize"),
    ProviderId.AGY_CLI: ("https://accounts.google.com", "@", "evil.example/o/oauth2/auth"),
}
_TOKEN_PREFIXED_PARTS: Final = ("s", "k-", "ant-oat01-", "AbCdEfGhIjKlMnOp")
_LONG_RUN_PART: Final = "aB1"
_LONG_RUN_REPEAT: Final = 16
_TOKEN_RUN_MIN_CHARS: Final = 40
"""The shortest mixed run ``brain_cli`` calls token-shaped (its docstring: "40 or more")."""


def slot_value(provider: ProviderId, name: str) -> str:
    """The text a slot stands for (LOGIN.md, "Slots")."""
    if name == "userinfo_url":
        return "".join(_USERINFO_PARTS[provider])
    if name == "token_prefixed":
        return "".join(_TOKEN_PREFIXED_PARTS)
    if name == "token_long_run":
        return _LONG_RUN_PART * _LONG_RUN_REPEAT
    if name == "token_run_forty":
        return (_LONG_RUN_PART * _LONG_RUN_REPEAT)[:_TOKEN_RUN_MIN_CHARS]
    raise ValueError(f"no slot called {name}")


SLOT_NAMES: Final = ("userinfo_url", "token_prefixed", "token_long_run", "token_run_forty")


@dataclass(frozen=True, slots=True)
class LoginCell:
    """One login-screen file, read strictly."""

    path: Path
    scenario: str
    provider: ProviderId
    title: str
    provenance: str
    source: str
    derivation: str
    pty_lines: tuple[str, ...]
    slots: tuple[str, ...]
    expect: dict[str, object]

    def screen(self) -> str:
        """The PTY text: slots expanded, each line followed by CR LF."""
        text = "".join(f"{line}{PTY_NEWLINE}" for line in self.pty_lines)
        return _SLOT.sub(lambda match: slot_value(self.provider, match[1]), text)


def login_paths() -> list[Path]:
    return sorted(FIXTURES.glob("*/login/*.json"))


def load_cell(path: Path) -> LoginCell:
    body = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(body, dict)
    assert set(body) == _TOP_KEYS, path
    given, expect = body["input"], body["expect"]
    assert isinstance(given, dict)
    assert isinstance(expect, dict)
    assert set(given) == _INPUT_KEYS, path
    assert set(expect) == _EXPECT_KEYS, path
    lines, slots = given["pty_lines"], given["slots"]
    assert isinstance(lines, list)
    assert all(isinstance(line, str) for line in lines)
    assert isinstance(slots, list)
    assert all(isinstance(slot, str) for slot in slots)
    return LoginCell(
        path=path,
        scenario=body["scenario"],
        provider=ProviderId(body["provider"]),
        title=body["title"],
        provenance=body["provenance"],
        source=body["source"],
        derivation=body["derivation"],
        pty_lines=tuple(lines),
        slots=tuple(slots),
        expect=expect,
    )


PATHS: Final = login_paths()


def _view_fields(view: LoginView) -> dict[str, object]:
    return {
        "url_ok": view.url is not None,
        "refusal": None if view.refusal is None else view.refusal.value,
        "refused_host": view.refused_host,
        "paste_prompt": view.paste_prompt,
        "password_prompt": view.password_prompt,
        "token_shaped": view.token_shaped,
        "success": view.success,
    }


def test_the_corpus_has_every_cell_for_claude_and_agy_and_nothing_else() -> None:
    cells = [load_cell(path) for path in PATHS]
    found = sorted((cell.provider.value, cell.scenario) for cell in cells)
    expected = sorted((provider.value, cell) for provider in LOGIN_PROVIDERS for cell in CELLS)
    assert found == expected
    assert len(PATHS) == 2 * CELL_COUNT


def test_the_forty_character_slot_is_mixed_and_exactly_forty_long() -> None:
    """L22 and L23 sit on both sides of the token-shaped bound only if this holds."""
    run = slot_value(ProviderId.AGY_CLI, "token_run_forty")
    assert len(run) == _TOKEN_RUN_MIN_CHARS
    assert re.search("[0-9]", run)
    assert re.search("[a-z]", run)
    assert re.search("[A-Z]", run)
    (short,) = [
        load_cell(path)
        for path in PATHS
        if path.parents[1].name == ProviderId.AGY_CLI.value and path.name.startswith("l23-")
    ]
    assert short.pty_lines == (f"Code: {run[:-1]}",)


@pytest.mark.parametrize("path", PATHS, ids=lambda path: f"{path.parents[1].name}/{path.stem}")
def test_a_cell_sits_in_its_provider_login_folder_and_starts_with_its_scenario(
    path: Path,
) -> None:
    cell = load_cell(path)
    assert path.parent.name == "login"
    assert path.parents[1].name == cell.provider.value
    assert re.fullmatch(rf"{cell.scenario.lower()}-[a-z0-9]+(?:-[a-z0-9]+)*\.json", path.name)


def test_every_cell_names_its_provenance_source_and_derivation() -> None:
    for path in PATHS:
        cell = load_cell(path)
        assert cell.provenance in PROVENANCES, path.name
        assert len(cell.title) >= 10, path.name
        assert len(cell.source) >= 10, path.name
        assert len(cell.derivation) >= 10, path.name
        captured = cell.provider is ProviderId.AGY_CLI and cell.scenario == "L01"
        assert (cell.provenance == "CAPTURED") == captured, path.name
        if cell.provider is ProviderId.CLAUDE_CLI:
            assert "no Claude login transcript exists" in cell.derivation, path.name


def test_the_captured_agy_cell_is_the_sign_in_part_of_the_captured_call() -> None:
    (cell,) = [
        load_cell(path)
        for path in PATHS
        if load_cell(path).provider is ProviderId.AGY_CLI and load_cell(path).scenario == "L01"
    ]
    call = load_b5(FIXTURES / "agy_cli" / "s10-signed-out-call.json")
    assert cell.source == call.source
    assert list(cell.pty_lines) == call.stderr.splitlines()[:4]


def test_slots_are_declared_exactly_and_known() -> None:
    used_anywhere = set()
    for path in PATHS:
        cell = load_cell(path)
        used = {match[1] for line in cell.pty_lines for match in _SLOT.finditer(line)}
        assert used == set(cell.slots), path.name
        assert used <= set(SLOT_NAMES), path.name
        used_anywhere |= used
    assert used_anywhere == set(SLOT_NAMES)


@pytest.mark.parametrize("path", PATHS, ids=lambda path: f"{path.parents[1].name}/{path.stem}")
def test_every_cell_gives_the_view_it_names(path: Path) -> None:
    cell = load_cell(path)
    view = extract_login(cell.screen(), SPECS[cell.provider])
    assert _view_fields(view) == cell.expect
    if view.refusal is not None:
        assert UrlRefusal(str(cell.expect["refusal"])) is view.refusal


def test_an_accepted_screen_relays_its_url_and_a_refused_one_relays_none() -> None:
    for path in PATHS:
        cell = load_cell(path)
        view = extract_login(cell.screen(), SPECS[cell.provider])
        if cell.expect["url_ok"]:
            assert view.url is not None
            assert view.url.startswith("https://"), path.name
        assert (view.url is None) or (view.refusal is None), path.name


def test_the_login_corpus_is_outside_the_b5_conformance_glob() -> None:
    assert PATHS
    assert not set(PATHS) & set(fixture_paths())


@pytest.mark.parametrize("name", sorted(FORBIDDEN_SHAPES))
def test_no_login_file_holds_an_email_a_token_an_id_or_a_cost(name: str) -> None:
    scanned = [*login_paths(), README]
    assert scanned[:-1] == sorted(FIXTURES.glob("*/login/*.json"))
    assert len(scanned) > 1
    pattern = FORBIDDEN_SHAPES[name]
    hits = [
        (path.name, match[0][:24])
        for path in scanned
        for match in pattern.finditer(path.read_text(encoding="utf-8"))
    ]
    assert hits == []


@pytest.mark.parametrize(
    ("provider", "name", "shape"),
    [
        (ProviderId.CLAUDE_CLI, "userinfo_url", "e-mail"),
        (ProviderId.AGY_CLI, "userinfo_url", "e-mail"),
        (ProviderId.CLAUDE_CLI, "token_prefixed", "prefixed token"),
        (ProviderId.CLAUDE_CLI, "token_long_run", "long base64 run"),
        (ProviderId.CLAUDE_CLI, "token_run_forty", "long base64 run"),
    ],
)
def test_each_slot_would_be_caught_by_the_scan_if_it_were_stored(
    provider: ProviderId, name: str, shape: str
) -> None:
    """Why the slots exist, and proof that the scan above is not vacuous for them."""
    assert FORBIDDEN_SHAPES[shape].search(slot_value(provider, name))


def test_an_unknown_slot_is_refused() -> None:
    with pytest.raises(ValueError, match="no slot called"):
        slot_value(ProviderId.CLAUDE_CLI, "password")


def test_the_readme_names_the_slot_rule_and_the_provenance() -> None:
    text = README.read_text(encoding="utf-8")
    for needed in (
        "{userinfo_url}",
        "{token_prefixed}",
        "{token_long_run}",
        "{token_run_forty}",
        "FORBIDDEN_SHAPES",
        "CAPTURED",
        "SYNTHETIC",
        "The tests never read `.cache`.",
    ):
        assert needed in text, needed
