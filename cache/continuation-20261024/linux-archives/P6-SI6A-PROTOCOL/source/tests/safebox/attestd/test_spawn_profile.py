"""Pinned SI6A data and strict preflight; synthetic pins are never runtime evidence."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import BASE_ENV, SPECS
from trader_safebox.attestd.spawn_profile import (
    ARGV_PROMPT_LIMIT_BYTES,
    MAX_PROFILE_BYTES,
    LaunchProfile,
    ProfileError,
    ProfileHeldError,
    ProfileTable,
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


def test_each_copied_fact_matches_b5_except_the_explicit_codex_no_file_amendment() -> None:
    for item in load_profiles(data()).profiles:
        spec = SPECS[ProviderId(item.provider)]
        expected = spec.argv_template
        if item.provider == "codex_cli":
            index = expected.index("-o")
            assert expected[index + 1] == "{last_file}"
            expected = expected[:index] + expected[index + 2 :]
        assert item.argv == expected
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
