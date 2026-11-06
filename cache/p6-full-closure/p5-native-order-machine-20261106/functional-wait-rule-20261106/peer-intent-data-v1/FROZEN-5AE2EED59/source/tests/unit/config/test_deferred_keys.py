"""The deferred-keys table (review finding F6): documented keys that no phase has registered yet.

A user answer can fix a default that the Step 1b registry does not hold (RD-Q-33: resting limit
entries are allowed, so ``exec.entry.resting_allowed`` defaults to true). Without a list, the phase
that registers the key could write the old default and nothing would name the answer. These tests
keep the list (``trader.config.deferred``), the registry, the documents and the evidence file
(``docs/evidence/step-1b/config-deferred-keys-and-bounds.md``) in step, and each can fail.
"""

import json
import re
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader.config import ConfigError, IssueKind, default_registry
from trader.config.deferred import DEFERRED_KEYS, DeferredKey, render_markdown_table
from trader.config.keys import RUNTIME_HEARTBEAT_INTERVAL_S
from trader.config.registry import RESERVED_NAME_RE, DefaultKind
from trader.config.secret_scan import looks_like_secret
from trader.config.vocab import AiReach, KeyClass

DOCS: Final = PROJECT_ROOT / "docs"
EVIDENCE: Final = DOCS / "evidence" / "step-1b" / "config-deferred-keys-and-bounds.md"
NAME: Final = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*\.(?:[a-z0-9_]+|\*)$")
PHASES: Final = range(2, 21)  # AR-P-02 .. AR-P-20: Phase 1 is this step

# Defaults that a user answer fixes, typed in again from spec/readme-answers.md. They do not come
# from deferred.py: deleting a row must not delete the check.
ANSWER_PINNED_DEFAULTS: Final = {"exec.entry.resting_allowed": (True, "RD-Q-33")}
ANSWER_OF_ROW: Final = {
    "exec.entry.resting_allowed": "RD-Q-33",
    "protect.preplace.enabled": "RD-Q-29",
    "runtime.dash.stepup_validity_s": "RD-Q-19",
}


def by_name() -> dict[str, DeferredKey]:
    return {row.name: row for row in DEFERRED_KEYS}


def probe_of(row: DeferredKey) -> str:
    """A concrete name inside an open family (``paper.latency.*`` -> ``paper.latency.probe``)."""
    return row.name[:-1] + "probe" if row.is_family else row.name


# --- the table itself ----------------------------------------------------------------------------
def test_the_table_is_not_empty_and_has_no_duplicate_name() -> None:
    names = [row.name for row in DEFERRED_KEYS]
    assert len(names) == 44  # Original 52 rows minus the eight rows promoted by P5 E11.
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("row", DEFERRED_KEYS, ids=lambda row: row.name)
def test_every_row_is_well_formed(row: DeferredKey) -> None:
    assert NAME.match(row.name)
    assert row.owner_phase in PHASES
    assert row.source.strip()
    assert not looks_like_secret(row.name + row.source + row.note)
    if row.default is None:
        assert row.note or row.is_family  # a missing literal is explained, or it is a family
    else:
        assert isinstance(row.default, bool | int | float | str | tuple)
        json.dumps(row.default if not isinstance(row.default, tuple) else list(row.default))


@pytest.mark.parametrize("row", DEFERRED_KEYS, ids=lambda row: row.name)
def test_every_row_is_refused_as_unknown_until_it_is_registered(row: DeferredKey) -> None:
    registry = default_registry()
    registered = {key.name: key for key in registry.keys}
    if row.name in registered:
        # Registered while the row was kept: the default must be the documented one.
        key = registered[row.name]
        assert key.default.kind is DefaultKind.VALUE
        assert key.default.value == row.default
        return
    with pytest.raises(ConfigError) as caught:
        registry.resolve(probe_of(row))
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


def test_no_key_is_both_registered_and_deferred() -> None:
    """GL 4.1: one definition. The phase that registers a key removes its row in the same change
    (review finding F9: Phase 2 registered three keys and left no copy of their defaults here)."""
    registered = {key.name for key in default_registry().keys}
    both = sorted(row.name for row in DEFERRED_KEYS if row.name in registered)
    assert both == []


@pytest.mark.parametrize(
    "name",
    [
        "exec.recv_window_ms",
        "rate.ip_weight_fraction",
        "rate.order_fraction",
        "time.offset_alarm_ms",
        "time.resync_interval_s",
    ],
)
def test_the_phase_2_keys_are_registered_and_have_left_the_table(name: str) -> None:
    assert name in {key.name for key in default_registry().keys}
    assert name not in by_name()


@pytest.mark.parametrize("row", DEFERRED_KEYS, ids=lambda row: row.name)
def test_every_row_sits_in_a_class_h_namespace_no_ai_can_reach(row: DeferredKey) -> None:
    """A phase that registers the key must not meet "no GL 2.14 namespace row covers the key"."""
    rule = default_registry().rule_for(probe_of(row))
    assert rule is not None, row.name
    assert rule.cls is KeyClass.H
    assert rule.ai_reach is AiReach.NEVER


def test_no_deferred_name_is_forbidden_or_reserved() -> None:
    from trader.config.registry import FORBIDDEN_NAME_RE  # noqa: PLC0415

    for row in DEFERRED_KEYS:
        assert not FORBIDDEN_NAME_RE.search(row.name), row.name
        assert not RESERVED_NAME_RE.search(row.name), row.name


# --- RD-Q-33: the answer-bound default has a home -------------------------------------------------
@pytest.mark.parametrize(("name", "pinned"), sorted(ANSWER_PINNED_DEFAULTS.items()))
def test_an_answer_bound_default_is_fixed_whether_the_key_is_deferred_or_registered(
    name: str, pinned: tuple[object, str]
) -> None:
    expected, answer = pinned
    registered = {key.name: key for key in default_registry().keys}
    if name in registered:
        assert registered[name].default.value == expected, answer
        assert registered[name].default.value is expected
    else:
        row = by_name()[name]  # KeyError: the row was deleted without registering the key
        assert row.default is expected
        assert row.answer == answer


def test_resting_entries_are_allowed_by_default_not_the_earlier_false() -> None:
    """RD-Q-33 in plain words: the old default (false) is the wrong answer for this key."""
    registry = default_registry()
    registered = {key.name: key for key in registry.keys}
    if "exec.entry.resting_allowed" in registered:
        key = registered["exec.entry.resting_allowed"]
        assert key.default.value is True
        assert "RD-Q-33" in key.source
    else:
        row = by_name()["exec.entry.resting_allowed"]
        assert row.default is True
        assert row.answer == "RD-Q-33"


@pytest.mark.parametrize(("name", "answer"), sorted(ANSWER_OF_ROW.items()))
def test_rows_that_a_user_answer_bears_on_name_the_answer(name: str, answer: str) -> None:
    registered = {key.name for key in default_registry().keys}
    if name in registered:
        return
    assert by_name()[name].answer == answer


@pytest.mark.parametrize("answer", sorted(set(ANSWER_OF_ROW.values())))
def test_the_answer_ids_exist_in_the_recorded_answers(answer: str) -> None:
    text = (DOCS / "spec" / "readme-answers.md").read_text(encoding="utf-8")
    assert re.search(rf"\b{re.escape(answer)}\b", text)


def test_every_row_that_names_an_answer_is_in_the_pinned_set() -> None:
    registered = {key.name: key for key in default_registry().keys}
    expected_deferred = {
        name: answer for name, answer in ANSWER_OF_ROW.items() if name not in registered
    }
    assert {row.name: row.answer for row in DEFERRED_KEYS if row.answer} == expected_deferred
    for name, answer in ANSWER_OF_ROW.items():
        if name in registered:
            assert answer in registered[name].source


# --- the documents cannot gain a key that nothing lists ----------------------------------------
def read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    return text[begin : text.index(end, begin + len(start))]


def first_cells(block: str) -> list[str]:
    """First column of every table row whose first cell starts with a code span."""
    return [line.split("|")[1] for line in block.splitlines() if line.startswith("| `")]


def expand(tokens: list[str]) -> list[str]:
    """Spell ``exec.entry.resting_allowed, .gtd_s`` out: a leading dot reuses the parent."""
    names: list[str] = []
    previous = ""
    for token in tokens:
        name = previous.rsplit(".", 1)[0] + token if token.startswith(".") else token
        if NAME.match(name):
            names.append(name)
            previous = name
    return names


def documented_names(cells: list[str]) -> list[str]:
    names: list[str] = []
    for cell in cells:
        names += expand(re.findall(r"`([^`]+)`", cell))
    return names


def known_names() -> set[str]:
    return {key.name for key in default_registry().keys} | {row.name for row in DEFERRED_KEYS}


def is_covered(name: str) -> bool:
    """A name is covered when it is registered or deferred; ``x.y.*`` also when any key of that
    namespace is (``runtime.db.*`` is the registered ``runtime.db.busy_timeout_ms`` and friends)."""
    known = known_names()
    if name in known:
        return True
    return name.endswith(".*") and any(other.startswith(name[:-1]) for other in known)


def test_execution_section_13_lists_nothing_that_is_neither_registered_nor_deferred() -> None:
    text = read("EXECUTION.md")
    block = section(text, "## 13. Configuration keys", "\n## 14.")
    names = documented_names(first_cells(block))
    assert len(names) > 40  # the parser found the table
    assert "exec.entry.resting_allowed" in names
    missing = [name for name in names if not is_covered(name)]
    assert missing == []


def test_the_deferred_table_names_every_execution_section_13_key() -> None:
    """The other direction: a row that EXECUTION no longer documents is stale."""
    text = read("EXECUTION.md")
    block = section(text, "## 13. Configuration keys", "\n## 14.")
    documented = set(documented_names(first_cells(block)))
    stale = [
        row.name
        for row in DEFERRED_KEYS
        if row.source.startswith("EX section 13") and row.name not in documented
    ]
    assert stale == []


def dp_section_6_names() -> list[str]:
    """Names of the "Keys owned here" table: rows `runtime.*` and `notify.*` use relative names."""
    text = read("DEPLOYMENT_DESKTOP.md")
    block = section(text, "Keys owned here", "Notification thresholds use R")
    names: list[str] = []
    for line in block.splitlines():
        if not line.startswith("| `"):
            continue
        group_cell, keys_cell = line.split("|")[1:3]
        groups = [token[:-1] for token in re.findall(r"`([^`]+)`", group_cell)]  # "runtime."
        for token in re.findall(r"`([^`]+)`", keys_cell):
            absolute = any(token.startswith(group) for group in groups)
            name = token if absolute or len(groups) != 1 else groups[0] + token
            if NAME.match(name):
                names.append(name)
    return names


def test_deployment_desktop_section_6_lists_nothing_that_is_neither_registered_nor_deferred() -> (
    None
):
    names = dp_section_6_names()
    assert len(names) > 30
    assert {
        "runtime.dash.session_idle_timeout_min",
        "ui.default_book",
        "notify.large_loss_r",
    } <= set(names)
    missing = [name for name in names if not is_covered(name)]
    assert missing == []


def test_security_sc_14_2_lists_nothing_that_is_neither_registered_nor_deferred() -> None:
    text = read("SECURITY.md")
    block = section(text, "SC-14.2 Keys", "SC-14.3 Requirements")
    names = [
        name
        for name in documented_names(first_cells(block))
        if not RESERVED_NAME_RE.search(name)  # sec.stepup.*: reserved, no second factor (RD-Q-19)
    ]
    assert {"runtime.dash.token_bytes", "runtime.audit.anchor_interval_min"} <= set(names)
    missing = [name for name in names if not is_covered(name)]
    assert missing == []


def test_the_parser_helpers_can_fail() -> None:
    """The completeness tests above are not vacuous: an unlisted name is reported."""
    assert expand(["exec.entry.resting_allowed", ".gtd_s"]) == [
        "exec.entry.resting_allowed",
        "exec.entry.gtd_s",
    ]
    assert expand(["not a key", "`x`"]) == []
    assert not is_covered("exec.never.documented")
    assert not is_covered("exec.never.*")
    assert is_covered("runtime.db.*")


# --- the evidence file ---------------------------------------------------------------------------
def test_the_evidence_table_is_the_rendering_of_the_code() -> None:
    """Regenerate: see section 2 of the evidence file."""
    text = EVIDENCE.read_text(encoding="utf-8")
    start = "<!-- deferred-keys:start -->\n"
    block = text[text.index(start) + len(start) : text.index("<!-- deferred-keys:end -->")]
    assert block.strip() == render_markdown_table().strip()


def test_the_evidence_file_names_rd_q_33_and_the_key() -> None:
    text = EVIDENCE.read_text(encoding="utf-8")
    assert "RD-Q-33" in text
    assert "`exec.entry.resting_allowed`" in text


@pytest.mark.parametrize("document", ["EXECUTION.md", "DEPLOYMENT_DESKTOP.md"])
def test_the_documents_point_at_the_deferred_table_from_their_amendments(document: str) -> None:
    text = read(document)
    amendments = text[text.index("## Amendments 2026-10-09") :]
    assert "config-deferred-keys-and-bounds.md" in amendments
    assert "trader.config.deferred" in amendments


def test_the_rendering_has_one_line_per_row() -> None:
    lines = render_markdown_table().strip().splitlines()
    assert len(lines) == len(DEFERRED_KEYS) + 2
    assert lines[0].startswith("| Key | Owner phase | Default")
    assert all(line.startswith("| `") for line in lines[2:])


def test_l8_promotes_only_the_heartbeat_interval_and_keeps_other_runtime_rows() -> None:
    rows = by_name()
    key = RUNTIME_HEARTBEAT_INTERVAL_S
    assert key.name == "runtime.heartbeat.interval_s"
    assert key.name not in rows
    assert default_registry().resolve(key.name) is key
    assert key.default.kind is DefaultKind.VALUE
    assert key.default.value == 5
    assert rows["runtime.heartbeat.alert_after_s"].default == 120
    assert rows["runtime.restart.interval_s"].default == 60
    assert rows["runtime.restart.count"].default == 3
    assert rows["runtime.power.gap_detect_s"].default == 30
