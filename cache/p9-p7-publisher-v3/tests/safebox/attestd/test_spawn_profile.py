"""Pinned SI6A data and strict preflight; synthetic pins are never runtime evidence."""

import builtins
import io
import os
import re
import string
import tomllib
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_spawn_helper as image_helper
from hypothesis import given, settings
from hypothesis import strategies as st

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_outputs import OutputSchemaId
from trader_domain.brain_specs import (
    BASE_ENV,
    ENV_FORBIDDEN_NAMES,
    ENV_FORBIDDEN_PREFIXES,
    ENV_FORBIDDEN_SUFFIXES,
    SPECS,
    env_name_forbidden,
)
from trader_harness.providers.gemini import prep as gemini_prep
from trader_safebox import wire
from trader_safebox.attestd.spawn_profile import (
    ARGV_PROMPT_LIMIT_BYTES,
    MAX_PROFILE_BYTES,
    STDERR_CAP_BYTES,
    AccountEntry,
    AccountEntryKind,
    LaunchProfile,
    LoginKind,
    ProfileError,
    ProfileHeldError,
    ProfileTable,
    RunKind,
    SettingsRow,
    env_name_refused,
    load_profiles,
)

if TYPE_CHECKING:
    from collections.abc import Callable

DATA = Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml"


def profile() -> LaunchProfile:
    # Deliberately synthetic: no file, signature, CLI or actual tree was observed.
    return LaunchProfile(
        "grok_cli",
        1134,
        1104,
        "/data/bin/grok_cli/test/bin/grok",
        "test",
        ("-p", "{prompt}"),
        (("HOME", "{home}"), ("GROK_MEMORY", "0")),
        "ARGV",
        "PROMPT",
        r"grok-[a-z]+",
        "a" * 64,
        150_000,
    )


def data() -> bytes:
    return DATA.read_bytes()


def test_all_shipped_profiles_are_held_instead_of_inventing_release_facts() -> None:
    table = load_profiles(data())
    assert {item.provider for item in table.profiles} == {
        "claude_cli",
        "agy_cli",
        "codex_cli",
        "grok_cli",
    }
    for item in table.profiles:
        assert item.tree_sha256 is None
        assert item.outer_timeout_ms == 300_000
        with pytest.raises(ProfileHeldError):
            table.for_peer(item.runner_uid)


def test_each_copied_fact_matches_the_b5_subset_exactly() -> None:
    for item in load_profiles(data()).profiles:
        spec = SPECS[ProviderId(item.provider)]
        assert item.argv == spec.argv_template
        assert item.env == BASE_ENV + spec.env_required
        assert item.version == spec.version_pin
        assert (
            item.binary
            == f"/data/bin/{spec.provider.value}/{spec.version_pin}/bin/{spec.binary_name}"
        )
        assert item.model_pattern == spec.model_regex
        assert item.prompt_via == spec.prompt_via.value
        assert item.system_via == spec.system_via.value


@pytest.mark.parametrize(
    ("peer", "cli", "provider"),
    [
        (1131, 1101, "claude_cli"),
        (1132, 1102, "agy_cli"),
        (1133, 1103, "codex_cli"),
        (1134, 1104, "grok_cli"),
    ],
)
def test_the_native_uid_split_preserves_provider_identity(
    peer: int, cli: int, provider: str
) -> None:
    item = next(row for row in load_profiles(data()).profiles if row.provider == provider)
    assert (item.runner_uid, item.cli_uid) == (peer, cli)
    assert item.runner_uid != item.cli_uid


def test_limits_are_exact_immutable_amendment_values_without_claiming_enforcement() -> None:
    table = load_profiles(data())
    assert dict(table.limits) == {
        "max_concurrent": 3,
        "per_provider": 1,
        "rss_cap_mib": 1536,
        "raw_output_cap_bytes": 4194304,
        "answer_cap_bytes": 65536,
        "argv_prompt_limit_bytes": 126976,
    }
    with pytest.raises(FrozenInstanceError):
        table.__setattr__("limits", ())


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"max_concurrent = 3", b"max_concurrent = 4"),
        (b"rss_cap_mib = 1536", b"rss_cap_mib = 9999"),
        (b"per_provider = 1", b"per_provider = true"),
        (b"answer_cap_bytes = 65536", b"answer_cap_bytes = 65537"),
        (b"format = 1", b"format = 2"),
        (b"format = 1", b"format = 1.0"),
        (b"runner_uid = 1131", b"runner_uid = 1101"),
        (b"runner_uid = 1131", b"runner_uid = 1133"),
        (b'provider = "claude_cli"', b'provider = "unknown"'),
    ],
)
def test_invalid_or_widened_table_values_fail_closed(old: bytes, new: bytes) -> None:
    original = data()
    assert original.count(old) == 1
    with pytest.raises(ProfileError):
        load_profiles(original.replace(old, new))


@pytest.mark.parametrize(
    "raw", [b"", b"\xff", b"format=1\nformat=1", b"x=[[[", b" " * (MAX_PROFILE_BYTES + 1)]
)
def test_malformed_table_bytes_are_refused(raw: bytes) -> None:
    with pytest.raises(ProfileError):
        load_profiles(raw)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tree_sha256", "A" * 64),
        ("tree_sha256", "fake"),
        ("outer_timeout_ms", True),
        ("outer_timeout_ms", 0),
        ("runner_uid", True),
        ("cli_uid", 1134),
        ("binary", "/bin/grok"),
        ("binary", "/data/bin/grok_cli/test/bin/../grok"),
        ("model_pattern", "["),
        ("prompt_via", "FILE"),
    ],
)
def test_native_construction_cannot_bypass_profile_validation(field: str, value: object) -> None:
    invalid_replace = cast("Callable[..., LaunchProfile]", replace)
    with pytest.raises(ProfileError):
        invalid_replace(profile(), **{field: value})


@pytest.mark.parametrize(
    "name",
    ["XAI_API_KEY", "GITHUB_TOKEN", "NODE_OPTIONS", "LD_PRELOAD", "PYTHONPATH", "https_proxy"],
)
def test_environment_credentials_and_parent_injection_names_are_refused(name: str) -> None:
    with pytest.raises(ProfileError):
        replace(profile(), env=((name, "not-a-real-value"),))


def test_duplicate_environment_names_and_provider_rows_are_refused() -> None:
    with pytest.raises(ProfileError, match="duplicate"):
        replace(profile(), env=(("HOME", "one"), ("HOME", "two")))
    table = load_profiles(data())
    with pytest.raises(ProfileError, match="duplicate"):
        ProfileTable((table.profiles[0], table.profiles[0]), table.limits)


@pytest.mark.parametrize(
    "argv",
    [
        ("exec", "-o", "answer"),
        ("exec", "-oanswer"),
        ("exec", "--output-last-message=answer"),
        ("exec", "{last_file}"),
    ],
)
def test_codex_can_never_choose_a_provider_writable_answer_file(argv: tuple[str, ...]) -> None:
    with pytest.raises(ProfileError, match="owned pipe"):
        replace(
            profile(),
            provider="codex_cli",
            runner_uid=1133,
            cli_uid=1103,
            binary="/data/bin/codex_cli/test/bin/codex",
            argv=argv,
        )


@pytest.mark.parametrize(("offset", "refused"), [(-1, False), (0, True), (1, True)])
def test_pc2_14_counts_the_final_whole_utf8_prompt_at_equality(offset: int, refused: bool) -> None:
    item = profile()
    payload = ("ت" * ((ARGV_PROMPT_LIMIT_BYTES + offset) // 2)).encode("utf-8")
    payload += b"x" * (ARGV_PROMPT_LIMIT_BYTES + offset - len(payload))
    assert len(payload) == ARGV_PROMPT_LIMIT_BYTES + offset
    if refused:
        with pytest.raises(ProfileError, match="PROMPT_TOO_LARGE"):
            item.check_prompt(payload)
    else:
        item.check_prompt(payload)


def test_the_exact_32k_system_plus_96k_user_example_is_refused_before_execution() -> None:
    with pytest.raises(ProfileError, match="PROMPT_TOO_LARGE"):
        profile().check_prompt(b"s" * 32768 + b"u" * 98304)


def test_pc2_14_does_not_turn_the_single_argument_limit_into_a_stdin_limit() -> None:
    replace(profile(), prompt_via="STDIN").check_prompt(b"x" * (ARGV_PROMPT_LIMIT_BYTES + 1))


def test_bad_utf8_and_mutated_pin_objects_are_revalidated() -> None:
    item = profile()
    with pytest.raises(ProfileError, match="UTF-8"):
        item.check_prompt(b"\xff")
    object.__setattr__(item, "runner_uid", 1104)
    with pytest.raises(ProfileError, match="binding"):
        item.check_model("grok-test")


@pytest.mark.parametrize(
    ("category", "remaining", "expected"),
    [
        ("FORECASTER", 900000, 150000),
        ("ADVISOR", 900000, 150000),
        ("FINAL", 900000, 210000),
        ("FINAL", 2001, 1),
        ("FINAL", 10000, 8000),
    ],
)
def test_c9_timeout_is_the_minimum_with_the_two_second_margin(
    category: str, remaining: int, expected: int
) -> None:
    assert (
        replace(profile(), outer_timeout_ms=300000).timeout_budget_ms(
            category=category, remaining_ms=remaining
        )
        == expected
    )


@pytest.mark.parametrize("remaining", [True, 0, 1, 1999, 2000])
def test_an_exhausted_or_non_native_deadline_budget_is_refused(remaining: int) -> None:
    with pytest.raises(ProfileError):
        profile().timeout_budget_ms(category="FINAL", remaining_ms=remaining)


@pytest.mark.parametrize("category", ["CODE_REVIEW", "ENGINEERING", "RISK", "LOCAL"])
def test_categories_without_an_explicit_c9_mapping_stay_held(category: str) -> None:
    with pytest.raises(ProfileHeldError):
        profile().timeout_budget_ms(category=category, remaining_ms=10000)


def test_ready_shipped_profiles_never_reach_a_held_row_through_listing() -> None:
    table = load_profiles(data())
    for item in table.profiles:
        assert table.listed_peer(item.runner_uid) is item
    for peer in (1120, 1101, 1135, 1000):
        with pytest.raises(ProfileError, match="unknown runner peer"):
            table.listed_peer(peer)


# --- P78-2 R3: frozen command rows, sign-in rows and the account entries ---------------------


def shipped(provider: str) -> LaunchProfile:
    return next(row for row in load_profiles(data()).profiles if row.provider == provider)


@pytest.mark.parametrize("provider", ["claude_cli", "agy_cli", "codex_cli", "grok_cli"])
def test_frozen_command_and_sign_in_rows_equal_the_b5_metadata(provider: str) -> None:
    item = shipped(provider)
    spec = SPECS[ProviderId(provider)]
    assert item.version_argv == spec.version_argv
    assert item.status_argv == spec.status_argv
    assert item.sign_in_prompts == spec.sign_in_prompts
    login = item.login
    assert login is not None
    assert login.argv == spec.login_argv
    assert login.kind.value == spec.login_kind.value
    assert login.url_hosts == tuple(sorted(spec.login_url_hosts))
    assert login.code_regex == spec.code_regex
    assert login.menu_keys == spec.menu_keys
    assert login.paste_prompts == spec.paste_prompts
    assert login.success_detector == spec.success_detector
    assert (login.ttl_ms, login.idle_ms) == (900_000, 600_000)
    logout = item.logout
    if spec.logout_argv is None and spec.logout_menu_key is None:
        assert logout is None
    else:
        assert logout is not None
        assert (logout.argv, logout.menu_key) == (spec.logout_argv, spec.logout_menu_key)
    assert item.stderr_cap_bytes == STDERR_CAP_BYTES == 262_144


@pytest.mark.parametrize("provider", ["codex_cli", "grok_cli"])
def test_uncaptured_device_auth_rows_stay_fail_closed(provider: str) -> None:
    item = shipped(provider)
    login = item.login
    assert login is not None
    assert login.kind is LoginKind.DEVICE_CODE
    assert login.url_hosts == ()
    for sample in ("ABCD-1234", "x" * 8, "WDJB-MJHT", "123456", ""):
        assert re.search(login.code_regex, sample) is None
    assert item.logout is None
    assert login.paste_prompts == ()
    assert login.success_detector is None


def test_frozen_commands_are_the_only_status_and_version_argv_and_missing_rows_hold() -> None:
    table = load_profiles(
        data().replace(b'tree_sha256 = ""', b'tree_sha256 = "' + b"a" * 64 + b'"')
    )
    rows = {row.provider: row for row in table.profiles}
    assert rows["claude_cli"].frozen_command("STATUS") == ("auth", "status")
    assert rows["codex_cli"].frozen_command("STATUS") == ("login", "status")
    assert rows["codex_cli"].frozen_command("VERSION") == ("--version",)
    with pytest.raises(ProfileHeldError, match="frozen command"):
        rows["agy_cli"].frozen_command("STATUS")
    for kind in ("FINAL", "PROBE", "FORECASTER", "status"):
        with pytest.raises(ProfileError, match="no frozen command"):
            rows["claude_cli"].frozen_command(kind)
    with pytest.raises(ProfileHeldError):
        shipped("claude_cli").frozen_command("STATUS")


ORACLES = {
    "agy_cli": gemini_prep,
}


@pytest.mark.parametrize("provider", sorted(ORACLES))
def test_account_entries_equal_the_service_oracle_constants(provider: str) -> None:
    oracle = ORACLES[provider]
    dirs = (
        oracle.ACCOUNT_DIR_PARTS
        if hasattr(oracle, "ACCOUNT_DIR_PARTS")
        else (oracle.ACCOUNT_DIR_NAME,)
    )
    expected: list[AccountEntry] = []
    path = ""
    for part in dirs:
        path = f"{path}/{part}" if path else part
        expected.append(
            AccountEntry(AccountEntryKind.DIR, path, frozenset({oracle.ACCOUNT_DIR_MODE}))
        )
    expected.append(
        AccountEntry(
            AccountEntryKind.FILE,
            f"{path}/{oracle.AUTH_FILE_NAME}",
            frozenset(oracle.AUTH_FILE_MODES),
        )
    )
    assert shipped(provider).account == tuple(expected)


@pytest.mark.parametrize(
    ("provider", "directory"), [("codex_cli", ".codex"), ("grok_cli", ".grok")]
)
def test_account_entries_match_the_shipped_private_paths(provider: str, directory: str) -> None:
    assert shipped(provider).account == (
        AccountEntry(AccountEntryKind.DIR, directory, frozenset({0o700})),
        AccountEntry(AccountEntryKind.FILE, f"{directory}/auth.json", frozenset({0o400, 0o600})),
    )


@pytest.mark.parametrize("provider", ["codex_cli", "grok_cli"])
@pytest.mark.parametrize("auth_mode", [0o400, 0o600])
@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("none", None),
        ("private_0710", "account_dir_mode"),
        ("missing", "auth_missing"),
        ("auth_symlink", "auth_symlink"),
        ("private_symlink", "account_dir_symlink"),
        ("wide_auth", "auth_mode"),
        ("auth_directory", "auth_not_file"),
        ("wrong_owner", "account_dir_owner"),
    ],
)
def test_shipped_account_rows_use_physical_lstat_custody_without_opening_auth(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    auth_mode: int,
    mutation: str,
    reason: str | None,
) -> None:
    # The account-subtree subject lives below pytest's foreign private basetemp.
    # Its ancestor policy has separate original controls; keep home/entry lstat checks real.
    monkeypatch.setattr(image_helper, "_ancestor_refusal", lambda _path: None)
    rows = shipped(provider).account
    assert rows is not None
    entries = tuple(image_helper.AccountEntry(row.kind.value, row.path, row.modes) for row in rows)
    home = tmp_path / "public-fixture-home"
    home.mkdir(mode=0o700)
    private, auth = (home / row.path for row in rows)
    private.mkdir(mode=0o700)
    # A public empty stand-in, never an actual provider credential.
    auth.touch(mode=auth_mode)
    if mutation == "private_0710":
        private.chmod(0o710)
    elif mutation == "missing":
        auth.unlink()
    elif mutation == "auth_symlink":
        auth.unlink()
        auth.symlink_to(private / "public-missing-target")
    elif mutation == "private_symlink":
        saved = home / "public-saved-directory"
        private.rename(saved)
        private.symlink_to(saved, target_is_directory=True)
    elif mutation == "wide_auth":
        auth.chmod(0o644)
    elif mutation == "auth_directory":
        auth.unlink()
        auth.mkdir(mode=0o700)
    uid = os.geteuid() + (1 if mutation == "wrong_owner" else 0)

    def forbidden_open(*_args: object, **_kwargs: object) -> object:
        pytest.fail("account custody must use lstat, never open provider auth")

    with monkeypatch.context() as guarded:
        for owner in (builtins, io, os, Path):
            guarded.setattr(owner, "open", forbidden_open)
        assert image_helper._account_refusal(home, entries, uid) == reason


@pytest.mark.parametrize("provider", ["codex_cli", "grok_cli"])
def test_shipped_account_path_mismatch_is_rejected_by_the_original_helper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    # The account-subtree subject lives below pytest's foreign private basetemp.
    # Its ancestor policy has separate original controls; keep home/entry lstat checks real.
    monkeypatch.setattr(image_helper, "_ancestor_refusal", lambda _path: None)
    rows = shipped(provider).account
    assert rows is not None
    entries = tuple(image_helper.AccountEntry(row.kind.value, row.path, row.modes) for row in rows)
    home = tmp_path / "public-fixture-home"
    home.mkdir(mode=0o700)
    (home / entries[0].path).mkdir(mode=0o700)
    bad = (entries[0], replace(entries[1], path="other/auth.json"))
    with pytest.raises(image_helper.HelperError, match="account entries must form one chain"):
        image_helper._account_refusal(home, bad, os.geteuid())


def test_claude_account_entries_match_the_captured_private_paths() -> None:
    assert shipped("claude_cli").account == (
        AccountEntry(AccountEntryKind.DIR, ".claude", frozenset({0o700})),
        AccountEntry(AccountEntryKind.FILE, ".claude/.credentials.json", frozenset({0o400, 0o600})),
    )


GOOD_ACCOUNT = (
    AccountEntry(AccountEntryKind.DIR, ".cli", frozenset({0o700})),
    AccountEntry(AccountEntryKind.FILE, ".cli/token", frozenset({0o600, 0o400})),
)


@pytest.mark.parametrize(
    "entries",
    [
        (),
        (GOOD_ACCOUNT[1],),
        (GOOD_ACCOUNT[0],),
        (GOOD_ACCOUNT[1], GOOD_ACCOUNT[0]),
        (GOOD_ACCOUNT[0], GOOD_ACCOUNT[1], GOOD_ACCOUNT[1]),
        (GOOD_ACCOUNT[0], replace(GOOD_ACCOUNT[1], path="other/token")),
        (GOOD_ACCOUNT[0], replace(GOOD_ACCOUNT[1], path="token")),
        (GOOD_ACCOUNT[0], GOOD_ACCOUNT[0], GOOD_ACCOUNT[1]),
        (
            GOOD_ACCOUNT[0],
            replace(GOOD_ACCOUNT[0], path=".cli/a"),
            replace(GOOD_ACCOUNT[0], path=".cli/a/b"),
            replace(GOOD_ACCOUNT[0], path=".cli/a/b/c"),
            replace(GOOD_ACCOUNT[1], path=".cli/a/b/c/token"),
        ),
    ],
)
def test_account_entries_form_one_bounded_chain_ending_in_the_one_auth_file(
    entries: tuple[AccountEntry, ...],
) -> None:
    with pytest.raises(ProfileError):
        replace(profile(), account=entries)


@pytest.mark.parametrize(
    ("kind", "path", "modes"),
    [
        (AccountEntryKind.DIR, "/abs", {0o700}),
        (AccountEntryKind.DIR, "../up", {0o700}),
        (AccountEntryKind.DIR, ".cli/../x", {0o700}),
        (AccountEntryKind.DIR, "./.cli", {0o700}),
        (AccountEntryKind.DIR, ".cli/", {0o700}),
        (AccountEntryKind.DIR, ".cli//x", {0o700}),
        (AccountEntryKind.DIR, ".cli\\x", {0o700}),
        (AccountEntryKind.DIR, "", {0o700}),
        (AccountEntryKind.DIR, ".cli", {0o755}),
        (AccountEntryKind.DIR, ".cli", {0o710}),
        (AccountEntryKind.DIR, ".cli", {0o700, 0o600}),
        (AccountEntryKind.DIR, ".cli", set()),
        (AccountEntryKind.FILE, ".cli/token", {0o644}),
        (AccountEntryKind.FILE, ".cli/token", {0o640}),
        (AccountEntryKind.FILE, ".cli/token", {0o700}),
        (AccountEntryKind.FILE, ".cli/token", {0o4600}),
        (AccountEntryKind.FILE, ".cli/token", {True}),
    ],
)
def test_account_entry_paths_are_plain_and_modes_never_wider_than_custody(
    kind: AccountEntryKind, path: str, modes: set[int]
) -> None:
    with pytest.raises(ProfileError):
        AccountEntry(kind, path, frozenset(modes))


CLAUDE_AUTH = b'".claude/.credentials.json", modes = ["0400", "0600"]'
CLAUDE_DIR = b'path = ".claude", modes = ["0700"]'
CLAUDE_STATUS = b'status_argv = ["auth", "status"]'
CLAUDE_LOGIN = b'login = {argv = ["auth", "login"]'
CLAUDE_KIND = b'"auth", "login"], kind = "PASTE_CODE"'
CLAUDE_HOSTS = b'url_hosts = ["claude.ai", "claude.com"]'
CLAUDE_LOGOUT = b'logout = {argv = ["auth", "logout"]}'
AGY_PROMPT = b"Please visit the URL to log in:', "
FINAL_IDS = b'FINAL = ["brain.decision.v1", "review.v2", "brain.decision.v2"]'


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (CLAUDE_AUTH, b'".claude/.credentials.json", modes = ["0644"]'),
        (CLAUDE_AUTH, b'".claude/.credentials.json", modes = ["0400", "0400"]'),
        (CLAUDE_DIR, b'path = ".claude", modes = ["0755"]'),
        (CLAUDE_DIR, b'path = ".claude", modes = ["700"]'),
        (CLAUDE_DIR, b'path = ".claude", modes = ["0700", "0700"]'),
        (CLAUDE_DIR, b'path = ".claude", modes = [448]'),
        (CLAUDE_DIR, b'path = "/home/ai/claude/.claude", modes = ["0700"]'),
        (b'{kind = "dir", path = ".claude"', b'{kind = "link", path = ".claude"'),
        (b'{kind = "dir", path = ".claude"', b'{kind = "dir", owner = 0, path = ".claude"'),
        (CLAUDE_STATUS, b'status_argv = ["auth", "{status}"]'),
        (CLAUDE_STATUS, b"status_argv = []"),
        (CLAUDE_STATUS, b'status_argv = ["auth", ""]'),
        (CLAUDE_LOGIN, b'login = {argv = ["setup-token"]'),
        (CLAUDE_LOGIN, b'login = {argv = ["auth", "login", "--console"]'),
        (CLAUDE_LOGIN, b'login = {argv = ["auth", "login", "--console=x"]'),
        (CLAUDE_KIND, b'"auth", "login"], kind = "TOKEN"'),
        (CLAUDE_HOSTS, b'url_hosts = ["claude.com", "claude.ai"]'),
        (CLAUDE_HOSTS, b'url_hosts = ["Claude.ai", "claude.com"]'),
        (CLAUDE_HOSTS, b'url_hosts = ["claude.ai:443", "claude.com"]'),
        (CLAUDE_HOSTS, b'url_hosts = ["*.claude.ai", "claude.com"]'),
        (CLAUDE_HOSTS, b'url_hosts = ["claude", "claude.com"]'),
        (b'success_detector = "Login successful"', b'success_detector = "["'),
        (CLAUDE_LOGOUT, b'logout = {argv = ["auth", "logout"], menu_key = "/logout"}'),
        (CLAUDE_LOGOUT, b"logout = {}"),
        (b'logout = {menu_key = "/logout"}', b'logout = {menu_key = ""}'),
        (AGY_PROMPT, b"Please visit the URL to log in:', '(', "),
        (FINAL_IDS, b'FINAL = ["brain.decision.v1", "brain.advisor.v1"]'),
        (FINAL_IDS, b'FINAL = ["brain.decision.v1", "brain.decision.v1"]'),
        (FINAL_IDS, b'FINAL = ["decision.v1"]'),
        (b"STATUS = []", b'STATUS = ["brain.canary.v1"]'),
        (b"VERSION = []", b'VERSION = ["brain.canary.v1"]'),
        (b"VERSION = []", b""),
        (b"VERSION = []", b"VERSION = []\nENGINEERING = []"),
        (b"[schemas]", b"[schemata]"),
    ],
)
def test_widened_or_malformed_r3_rows_fail_closed(old: bytes, new: bytes) -> None:
    original = data()
    assert original.count(old) == 1
    with pytest.raises(ProfileError):
        load_profiles(original.replace(old, new))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"stderr_cap_bytes = 262144", b"stderr_cap_bytes = 262145"),
        (b"stderr_cap_bytes = 262144", b"stderr_cap_bytes = 131072"),
        (b"stderr_cap_bytes = 262144", b"stderr_cap_bytes = true"),
        (b"ttl_ms = 900000", b"ttl_ms = 900001"),
        (b"idle_ms = 600000", b"idle_ms = 1"),
        (b'version_argv = ["--version"]', b'version_argv = ["{version}"]'),
    ],
)
def test_every_profile_pins_the_same_ceilings_and_fixed_commands(old: bytes, new: bytes) -> None:
    original = data()
    assert original.count(old) == 4
    for index in range(4):
        parts = original.split(old)
        changed = old.join(parts[: index + 1]) + new + old.join(parts[index + 1 :])
        with pytest.raises(ProfileError):
            load_profiles(changed)


def test_the_schema_table_lists_every_kind_and_only_known_b2_ids() -> None:
    table = load_profiles(data())
    rows = dict(table.schemas)
    assert set(rows) == {kind.value for kind in wire.CallKind} | {kind.value for kind in RunKind}
    assert rows["STATUS"] == rows["VERSION"] == ()
    assert rows["ARMING"] == rows["DRILL_CONSENT"] == rows["CODE_REVIEW"] == ()
    known = {schema.value for schema in OutputSchemaId} | {"brain.canary.v1"}
    assert {schema for ids in rows.values() for schema in ids} <= known
    assert rows["FINAL"] == (
        OutputSchemaId.DECISION.value,
        OutputSchemaId.MANAGEMENT_REVIEW.value,
        OutputSchemaId.ORDER_DECISION.value,
    )
    for kind in ("RISK", "BULL", "BEAR", "ADVISOR"):
        assert rows[kind] == (OutputSchemaId.ADVISOR.value,)
    assert rows["FORECASTER"] == (OutputSchemaId.FORECAST.value,)
    assert rows["PROBE"] == ("brain.canary.v1",)
    assert table.allowed_schemas("PROBE") == ("brain.canary.v1",)
    with pytest.raises(ProfileError, match="unknown call kind"):
        table.allowed_schemas("ENGINEERING")


def test_every_shipped_profile_carries_its_r3_custody_rows() -> None:
    raw = tomllib.loads(data().decode("utf-8"))
    for row in raw["profiles"]:
        assert {"account", "login", "stderr_cap_bytes", "version_argv"} <= set(row)
    present = {row["provider"]: set(row) for row in raw["profiles"]}
    assert "status_argv" not in present["agy_cli"]
    assert "logout" not in present["codex_cli"]
    assert "logout" not in present["grok_cli"]


# --- P78-2 R4: one-way parity with the B5 forbidden-environment predicate ----------------------


def b5_samples() -> list[str]:
    names = set(ENV_FORBIDDEN_NAMES)
    for prefix in ENV_FORBIDDEN_PREFIXES:
        names |= {prefix, prefix + "X", prefix + "SOME_NAME", prefix.rstrip("_")}
    for suffix in ENV_FORBIDDEN_SUFFIXES:
        names |= {"X" + suffix, "SOME" + suffix, suffix.lstrip("_")}
    variants = set()
    for name in names:
        variants |= {name, name.lower(), name.title(), name[:1].lower() + name[1:]}
    return sorted(name for name in variants if env_name_forbidden(name))


def test_every_b5_forbidden_sample_and_case_variant_is_refused_by_attestd() -> None:
    samples = b5_samples()
    assert len(samples) > 100
    assert [name for name in samples if not env_name_refused(name)] == []


@pytest.mark.parametrize(
    "name",
    [
        "ANTHROPIC_MODEL",
        "OPENAI_ORG_ID",
        "CLAUDE_CODE_USE_BEDROCK",
        "XDG_CONFIG_HOME",
        "TRADER_VAULT_KEY",
        "TRADER_VAULT_KEY_FILE",
    ],
)
def test_each_b5_prefix_is_refused_on_its_own(name: str) -> None:
    # None of these names is an exact 5.2 name or ends in _API_KEY/_TOKEN: only the prefix refuses.
    assert env_name_forbidden(name)
    assert not name.endswith(("_API_KEY", "_TOKEN"))
    assert env_name_refused(name)
    with pytest.raises(ProfileError, match="forbidden"):
        replace(profile(), env=((name, "1"),))


@pytest.mark.parametrize("name", ["SOME_TOKEN", "GH_TOKEN", "x_api_key", "home", "Path", "1PATH"])
def test_the_stricter_token_and_case_rules_stay(name: str) -> None:
    assert env_name_refused(name)
    with pytest.raises(ProfileError):
        replace(profile(), env=((name, "1"),))


def test_attestd_alone_is_stricter_where_pinned_and_admits_every_shipped_name() -> None:
    assert not env_name_forbidden("SOME_TOKEN")
    assert env_name_refused("SOME_TOKEN")
    for item in load_profiles(data()).profiles:
        assert [name for name, _ in item.env if env_name_refused(name)] == []
    for value in (None, 1, b"PATH"):
        assert env_name_refused(value)


@given(st.text(alphabet=string.ascii_letters + string.digits + "_", min_size=1, max_size=40))
@settings(max_examples=400, deadline=None)
def test_property_b5_forbidden_implies_attestd_refused(name: str) -> None:
    if env_name_forbidden(name):
        assert env_name_refused(name)


@given(
    st.sampled_from(ENV_FORBIDDEN_PREFIXES),
    st.text(alphabet=string.ascii_letters + string.digits + "_", max_size=20),
)
@settings(max_examples=200, deadline=None)
def test_property_every_prefixed_name_is_refused_in_any_case(prefix: str, tail: str) -> None:
    for name in (prefix + tail, (prefix + tail).lower(), (prefix + tail).swapcase()):
        assert env_name_forbidden(name)
        assert env_name_refused(name)


def test_loading_supplied_bytes_never_opens_a_path_or_reads_parent_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    supplied = data()

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("pure profile validation attempted I/O")

    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr("os.getenv", forbidden)
    table = load_profiles(supplied)
    assert len(table.profiles) == 4


# P78-2 R10 is trusted IMAGE policy, outside the L0 execution subset.
def test_settings_row_pins_only_the_three_agy_overrides() -> None:
    profiles = load_profiles(data()).profiles
    agy = next(item for item in profiles if item.provider == "agy_cli")
    assert agy.settings == SettingsRow(
        ".gemini/antigravity-cli/settings.json",
        (("enableTelemetry", False), ("toolPermission", "strict"), ("useG1Credits", False)),
    )
    assert all(item.settings is None for item in profiles if item.provider != "agy_cli")
    with pytest.raises(ProfileError):
        replace(profile(), settings=agy.settings)


@pytest.mark.parametrize(
    "overrides",
    [
        (),
        (("enableTelemetry", False), ("toolPermission", "strict")),
        (("enableTelemetry", 0), ("toolPermission", "strict"), ("useG1Credits", False)),
        (("enableTelemetry", False), ("toolPermission", "all"), ("useG1Credits", False)),
        (("enableTelemetry", False), ("toolPermission", "strict"), ("useG1Credits", True)),
        (("enableTelemetry", False), ("useG1Credits", False), ("toolPermission", "strict")),
    ],
)
def test_native_settings_cannot_widen_or_substitute_switch_types(overrides: object) -> None:
    with pytest.raises(ProfileError):
        SettingsRow(
            ".gemini/antigravity-cli/settings.json",
            cast("tuple[tuple[str, bool | str], ...]", overrides),
        )


@pytest.mark.parametrize("path", ["../settings.json", "/outside/settings.json", ".codex/auth.json"])
def test_settings_path_cannot_point_at_an_auth_file_or_escape_home(path: str) -> None:
    with pytest.raises(ProfileError):
        SettingsRow(
            path,
            (("enableTelemetry", False), ("toolPermission", "strict"), ("useG1Credits", False)),
        )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"enableTelemetry = false", b"enableTelemetry = 0"),
        (b"useG1Credits = false", b"useG1Credits = true"),
        (b'toolPermission = "strict"', b'toolPermission = "all"'),
        (b"enableTelemetry = false, ", b""),
        (b"overrides = {", b"extra = true, overrides = {"),
        (
            b".gemini/antigravity-cli/settings.json",
            b".gemini/antigravity-cli/antigravity-oauth-token",
        ),
    ],
)
def test_settings_table_rejects_missing_extra_unsafe_or_ambiguous_facts(
    old: bytes, new: bytes
) -> None:
    assert old in data()
    with pytest.raises(ProfileError):
        load_profiles(data().replace(old, new))


def test_settings_revalidates_even_a_mutated_frozen_native_row() -> None:
    agy = next(item for item in load_profiles(data()).profiles if item.provider == "agy_cli")
    assert agy.settings is not None
    object.__setattr__(agy.settings, "overrides", (("enableTelemetry", True),))
    with pytest.raises(ProfileError):
        replace(agy)
