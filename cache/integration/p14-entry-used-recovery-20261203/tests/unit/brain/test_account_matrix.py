"""The account-metadata oracle matrix of the Claude and agy homes (brain plan B6, AMENDMENT 6).

``tests/unit/brain/data/account_entry_matrix.json`` lists, per provider, the states of every
account entry (an ancestor of the home, the home, the private directories, the sign-in entry and
the declared owner) and the refusal code each judge must give. ``expect.oracle`` is the code of
the prep judges of ``providers/claude`` and ``providers/gemini``, checked here over fabricated
``EntryView`` rows (no filesystem). ``expect.helper`` is the code the IMAGE root helper's judge
must give (design P78-2 D1, task R5); it differs from the oracle only on an ancestor owned by the
account uid, the one pinned divergence of D1 item 1. ROOT's helper test consumes the same file.
On Linux the same refusals are seen through real ``lstat`` calls on a tree under ``tmp_path``.
"""

import ast
import json
import os
import stat
import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Final

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_harness.providers.claude import prep as claude_prep
from trader_harness.providers.gemini import prep as gemini_prep
from trader_harness.supervisor.env import build_env

if TYPE_CHECKING:
    from collections.abc import Callable

MATRIX_PATH: Final = Path(__file__).resolve().parent / "data" / "account_entry_matrix.json"
OTHER_UID: Final = 4242
ACCOUNT_UID: Final = {ProviderId.CLAUDE_CLI: 1101, ProviderId.AGY_CLI: 1102}
ENTRIES: Final = frozenset({"ancestor", "home", "dir1", "dir2", "auth", "account_uid"})
KINDS: Final = frozenset({"dir", "file", "fifo", "none"})
OWNERS: Final = frozenset({"account", "root", "other", "unknown"})
PREP: Final[dict[ProviderId, ModuleType]] = {
    ProviderId.CLAUDE_CLI: claude_prep,
    ProviderId.AGY_CLI: gemini_prep,
}
NOT_METADATA: Final = frozenset(
    {
        "account_home",
        "environment_forbidden",
        "environment_home",
        "environment_toggle",
        "auto_update_not_disabled",
        "settings_telemetry",
        "settings_tool_permission",
        "settings_credits",
    }
)
"""Refusal codes of the prep modules that judge the call's inputs, not an account entry."""
LINUX: Final = sys.platform == "linux"
ONLY_LINUX: Final = pytest.mark.skipif(not LINUX, reason="real lstat owners and modes")

type Row = dict[str, object]


def _matrix() -> dict[str, object]:
    body = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    assert isinstance(body, dict)
    return body


def _rows() -> list[Row]:
    rows = _matrix()["rows"]
    assert isinstance(rows, list)
    return rows


ROWS: Final = _rows()


def _owner(owner: object, account_uid: int) -> int | None:
    return {"account": account_uid, "root": 0, "other": OTHER_UID, "unknown": None}[str(owner)]


def _view(module: ModuleType, row: Row) -> object:
    """The ``EntryView`` of the row's state, in the judging module's own class."""
    state = row["state"]
    assert isinstance(state, dict)
    uid = row["owner_uid"]
    assert isinstance(uid, int)
    mode = state["mode"]
    return module.EntryView(
        exists=state["exists"],
        is_symlink=state["symlink"],
        is_dir=state["kind"] == "dir",
        is_file=state["kind"] == "file",
        mode=None if mode is None else int(str(mode), 8),
        uid=_owner(state["owner"], uid),
    )


def _forbid(*_args: object, **_kwargs: object) -> object:
    pytest.fail("an invalid declared owner refuses before any filesystem access")


def _oracle(row: Row, monkeypatch: pytest.MonkeyPatch) -> str | None:
    """The prep judge the design names for the row (claude's ancestor and home judges for both)."""
    provider = ProviderId(str(row["provider"]))
    entry = row["entry"]
    uid = row["owner_uid"]
    assert isinstance(uid, int)
    if entry == "account_uid":
        monkeypatch.setattr(os, "lstat", _forbid)
        home = Path("/home/ai/account").absolute()  # a drive on Windows, unchanged on Linux
        env = {gemini_prep.UPDATE_ENV_NAME: gemini_prep.UPDATE_ENV_VALUE}
        if provider is ProviderId.CLAUDE_CLI:
            env = build_env(CLAUDE_SPEC, home, home / "runs" / "one", api_timeout_ms=290_000)
        refusal: str | None = PREP[provider].call_refusal(home, uid=uid, env=env)
        return refusal
    if entry == "ancestor":
        judge: Callable[..., str | None] = claude_prep.ancestor_refusal
        module: ModuleType = claude_prep
    elif entry == "home":
        judge, module = claude_prep.account_dir_refusal, claude_prep
    elif entry in {"dir1", "dir2"}:
        module = PREP[provider]
        judge = module.account_dir_refusal
    else:
        module = PREP[provider]
        judge = module.auth_file_refusal
    return judge(_view(module, row), uid=uid)


def test_the_matrix_rows_are_well_formed_and_unique() -> None:
    body = _matrix()
    assert body["format"] == 1
    assert set(body) == {"format", "title", "source", "entries", "owners", "consumers", "rows"}
    entries = body["entries"]
    assert isinstance(entries, dict)
    assert set(entries) == ENTRIES
    ids = [row["id"] for row in ROWS]
    assert len(ids) == len(set(ids))
    for row in ROWS:
        assert set(row) == {"id", "provider", "entry", "owner_uid", "state", "expect"}, row["id"]
        provider = ProviderId(str(row["provider"]))
        assert provider in ACCOUNT_UID
        assert row["entry"] in ENTRIES
        expect = row["expect"]
        assert isinstance(expect, dict)
        assert set(expect) == {"oracle", "helper"}
        if row["entry"] == "account_uid":
            assert row["state"] is None
            continue
        assert row["owner_uid"] == ACCOUNT_UID[provider]
        state = row["state"]
        assert isinstance(state, dict)
        assert set(state) == {"exists", "symlink", "kind", "mode", "owner"}
        assert state["kind"] in KINDS
        assert state["owner"] in OWNERS
        if row["entry"] == "dir2":
            assert provider is ProviderId.AGY_CLI


@pytest.mark.parametrize("row", ROWS, ids=lambda row: str(row["id"]))
def test_every_row_gives_its_oracle_code(row: Row, monkeypatch: pytest.MonkeyPatch) -> None:
    expect = row["expect"]
    assert isinstance(expect, dict)
    assert _oracle(row, monkeypatch) == expect["oracle"]


def test_the_helper_differs_from_the_oracle_only_on_an_account_owned_ancestor() -> None:
    """Design P78-2 D1 item 1: the union rule; nothing else may differ (P78-4 pins the helper).

    The helper refuses every ancestor root does not own by its owner, before any mode: so an
    account-owned ancestor the oracle accepts, and one the oracle refuses for its mode (no
    traverse bit for its owner), are both ``ancestor_owner`` for the helper."""
    differing = []
    for row in ROWS:
        expect = row["expect"]
        assert isinstance(expect, dict)
        if expect["oracle"] != expect["helper"]:
            differing.append(row)
    assert differing
    oracles = set()
    for row in differing:
        state = row["state"]
        assert isinstance(state, dict)
        assert row["entry"] == "ancestor"
        assert state["owner"] == "account"
        expect = row["expect"]
        assert isinstance(expect, dict)
        assert expect["helper"] == "ancestor_owner"
        assert expect["oracle"] in {None, "ancestor_mode"}
        oracles.add(expect["oracle"])
    assert oracles == {None, "ancestor_mode"}
    accounts = [
        row
        for row in ROWS
        if row["entry"] == "ancestor" and isinstance(row["state"], dict)
        if row["state"]["owner"] == "account"
    ]
    assert accounts == differing


def _returned_codes(module: ModuleType) -> set[str]:
    source = Path(str(module.__file__)).read_text(encoding="utf-8")
    return {
        node.value.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Return)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }


def test_the_matrix_covers_every_metadata_refusal_code_of_both_prep_modules() -> None:
    claude_codes = _returned_codes(claude_prep) - NOT_METADATA
    gemini_codes = (_returned_codes(gemini_prep) | {"account_uid"}) - NOT_METADATA
    covered: dict[ProviderId, set[str]] = {provider: set() for provider in ACCOUNT_UID}
    for row in ROWS:
        expect = row["expect"]
        assert isinstance(expect, dict)
        if expect["oracle"] is not None:
            covered[ProviderId(str(row["provider"]))].add(str(expect["oracle"]))
    assert covered[ProviderId.CLAUDE_CLI] == claude_codes
    # agy's ancestors are judged by claude's ancestor judge (the gemini oracle has none).
    ancestor_codes = {code for code in claude_codes if code.startswith("ancestor_")}
    assert covered[ProviderId.AGY_CLI] == gemini_codes | ancestor_codes


@pytest.mark.parametrize("provider", list(ACCOUNT_UID))
def test_the_states_the_design_names_are_rows(provider: ProviderId) -> None:
    """Design P78-2 T3: passing 0600 and 0400, the special bits and a missing traverse bit on an
    ancestor, group or other write, an account-owned ancestor, the home at 0700/0710/0755, and
    the account uid 0 (plus -1 and a bool, which the prep tests also refuse)."""
    states = {
        (row["entry"], row["state"]["mode"], row["state"]["owner"])  # type: ignore[index]
        for row in ROWS
        if row["provider"] == provider.value and row["state"] is not None
    }
    for needed in (
        ("auth", "0600", "account"),
        ("auth", "0400", "account"),
        ("ancestor", "1755", "root"),
        ("ancestor", "2755", "root"),
        ("ancestor", "4755", "root"),
        ("ancestor", "0750", "root"),
        ("ancestor", "0775", "root"),
        ("ancestor", "0757", "root"),
        ("ancestor", "0700", "account"),
        ("home", "0700", "account"),
        ("home", "0710", "account"),
        ("home", "0755", "account"),
    ):
        assert needed in states, needed
    uid_rows = [
        row for row in ROWS if row["provider"] == provider.value and row["entry"] == "account_uid"
    ]
    assert [(type(row["owner_uid"]), row["owner_uid"]) for row in uid_rows] == [
        (int, 0),
        (int, -1),
        (bool, True),
    ]


@pytest.mark.parametrize("provider", list(ACCOUNT_UID))
def test_rows_with_two_faults_pin_the_order_of_each_judges_checks(provider: ProviderId) -> None:
    """A row with one fault cannot tell a judge's check order; the helper parity test (P78-4)
    must also give the same code when an entry has two faults: the kind before the mode, the
    mode before the owner, an ancestor's owner before its mode, and an account-owned ancestor
    without its owner's traverse bit (``0655`` gives others one) refused."""
    dirs = ("dir1",) if provider is ProviderId.CLAUDE_CLI else ("dir1", "dir2")
    needed = {
        ("ancestor", "dir", "0777", "other"): "ancestor_owner",
        ("ancestor", "dir", "0600", "account"): "ancestor_mode",
        ("ancestor", "dir", "0655", "account"): "ancestor_mode",
        ("home", "file", "0644", "account"): "account_dir_not_dir",
        ("home", "dir", "0755", "other"): "account_dir_mode",
        ("auth", "dir", "0755", "account"): "auth_not_file",
        ("auth", "file", "0644", "other"): "auth_mode",
        ("auth", "file", "0644", "root"): "auth_mode",
    }
    for entry in dirs:
        needed[(entry, "file", "0644", "account")] = "account_dir_not_dir"
        needed[(entry, "dir", "0750", "root")] = "account_dir_mode"
        needed[(entry, "dir", "0755", "other")] = "account_dir_mode"
    found = {}
    for row in ROWS:
        state, expect = row["state"], row["expect"]
        if row["provider"] == provider.value and isinstance(state, dict):
            assert isinstance(expect, dict)
            key = (row["entry"], state["kind"], state["mode"], state["owner"])
            found[key] = expect["oracle"]
    for key, oracle in needed.items():
        assert found.get(key) == oracle, key


# --- the same refusals through real lstat calls (Linux, files owned by the test uid) ---------


def _tree(base: Path, parts: tuple[str, ...], auth_name: str) -> tuple[Path, list[Path], Path]:
    home = base / "home"
    home.mkdir()
    home.chmod(0o700)
    directories = []
    current = home
    for part in parts:
        current /= part
        current.mkdir()
        current.chmod(0o700)
        directories.append(current)
    auth = current / auth_name
    auth.write_bytes(b"")
    auth.chmod(0o600)
    return home, directories, auth


def _test_uid() -> int:
    uid = os.getuid()  # type: ignore[attr-defined,unused-ignore]
    if uid == 0:
        pytest.skip("the account owner is never root; run as an ordinary uid")
    assert isinstance(uid, int)
    return uid


@ONLY_LINUX
def test_gemini_call_refusal_order_on_a_real_tree(tmp_path: Path) -> None:
    uid = _test_uid()
    env = {gemini_prep.UPDATE_ENV_NAME: gemini_prep.UPDATE_ENV_VALUE}
    home, (gemini, agy), auth = _tree(
        tmp_path, gemini_prep.ACCOUNT_DIR_PARTS, gemini_prep.AUTH_FILE_NAME
    )
    assert gemini_prep.call_refusal(home, uid=uid, env=env) is None
    auth.chmod(0o644)
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "auth_mode"
    auth.unlink()
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "auth_missing"
    agy.chmod(0o755)
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "account_dir_mode"
    real = tmp_path / "elsewhere"
    gemini.rename(real)
    gemini.symlink_to(real, target_is_directory=True)
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "account_dir_symlink"
    assert gemini_prep.call_refusal(home, uid=uid + 1, env=env) == "account_dir_symlink"
    gemini.unlink()
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "account_dir_missing"


@ONLY_LINUX
def test_gemini_refuses_an_entry_another_uid_owns_on_a_real_tree(tmp_path: Path) -> None:
    uid = _test_uid()
    env = {gemini_prep.UPDATE_ENV_NAME: gemini_prep.UPDATE_ENV_VALUE}
    home, _, _ = _tree(tmp_path, gemini_prep.ACCOUNT_DIR_PARTS, gemini_prep.AUTH_FILE_NAME)
    assert gemini_prep.call_refusal(home, uid=uid + 1, env=env) == "account_dir_owner"


@ONLY_LINUX
def test_claude_judges_on_real_lstat_views(tmp_path: Path) -> None:
    """Claude's call_refusal also judges every ancestor up to ``/`` (a shared tmp is no account
    tree), so its entry judges are run on real ``view_of`` observations here."""
    uid = _test_uid()
    home, (config,), auth = _tree(
        tmp_path, (claude_prep.ACCOUNT_DIR_NAME,), claude_prep.AUTH_FILE_NAME
    )
    assert claude_prep.account_dir_refusal(claude_prep.view_of(home), uid=uid) is None
    assert claude_prep.account_dir_refusal(claude_prep.view_of(config), uid=uid) is None
    assert claude_prep.auth_file_refusal(claude_prep.view_of(auth), uid=uid) is None
    auth.chmod(0o400)
    assert claude_prep.auth_file_refusal(claude_prep.view_of(auth), uid=uid) is None
    assert claude_prep.auth_file_refusal(claude_prep.view_of(auth), uid=uid + 1) == "auth_owner"
    auth.chmod(0o644)
    assert claude_prep.auth_file_refusal(claude_prep.view_of(auth), uid=uid) == "auth_mode"
    auth.unlink()
    assert claude_prep.auth_file_refusal(claude_prep.view_of(auth), uid=uid) == "auth_missing"
    auth.symlink_to(tmp_path)
    assert claude_prep.auth_file_refusal(claude_prep.view_of(auth), uid=uid) == "auth_symlink"
    config.chmod(0o710)
    assert claude_prep.account_dir_refusal(claude_prep.view_of(config), uid=uid) == (
        "account_dir_mode"
    )
    view = claude_prep.view_of(tmp_path)
    assert view.mode is not None
    assert stat.S_IMODE(os.lstat(tmp_path).st_mode) == view.mode
