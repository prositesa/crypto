"""Builders shared by the configuration tests (no test lives here)."""

from collections.abc import Mapping
from typing import Annotated, Final, TypedDict, Unpack

from pydantic import Field

from trader.config import BootstrapConfig, ConfigRow, parse_bootstrap
from trader.config.registry import AnyKey, Key, required_no_default
from trader.config.rows import ActorRef
from trader.config.vocab import ActorKind, KeyClass

# The router layout of the Linux port (plan section 0 and task L9): siblings under /data, never in
# /home/trader.
VALID_PATHS = {
    "data_dir": "/data/state",
    "backups_dir": "/data/backups",
    "logs_dir": "/data/logs",
    "run_dir": "/data/run",
}


def bootstrap_text(
    *,
    paths: Mapping[str, str] | None = None,
    port: str = "8765",
    kind: str = '"unix_socket"',
    release: str = '"0.0.0.dev0"',
    extra: str = "",
) -> str:
    """A valid ``bootstrap.toml`` text; each argument is the raw TOML right-hand side."""
    chosen = dict(VALID_PATHS if paths is None else paths)
    lines = ["[paths]"]
    lines += [f'{name} = "{value}"' for name, value in chosen.items()]
    lines += [
        "[dashboard]",
        f"port = {port}",
        "[ipc]",
        f"kind = {kind}",
        "[release]",
        f"current = {release}",
    ]
    return "\n".join(lines) + "\n" + extra


def valid_bootstrap() -> BootstrapConfig:
    """The smallest valid bootstrap configuration."""
    return parse_bootstrap(bootstrap_text())


# The namespaces whose ``config`` rows only the user writes (an AI or SYSTEM row is
# SYS.CLASS_VIOLATION), typed in from both plans: the hard limits (Phase 4 plan decision D-23) and
# the promotion criteria (brain plan B0). Since the merge of 2026-10-16 ONE mechanism carries the
# rule, the ``human_rows_only`` flag of the GL 2.14 row; this is its one test table.
HUMAN_ROWS_ONLY_NAMESPACES: Final[tuple[str, ...]] = (
    "promo.",
    "risk.limits.",
    "risk.guard.",
    "learn.",
    "lab.",
)

HUMAN = ActorRef(kind=ActorKind.HUMAN)
SYSTEM = ActorRef(kind=ActorKind.SYSTEM)
GOVERNOR = ActorRef(kind=ActorKind.AI, role="RISK_GOVERNOR", episode_id="ep_01TEST")
ANALYST = ActorRef(kind=ActorKind.AI, role="MARKET_ANALYST", episode_id="ep_01TEST")


class RowOverrides(TypedDict, total=False):
    """Fields of a test row that a test may override to build a bad row."""

    version: int
    actor: ActorRef
    key_class: KeyClass
    type_name: str
    rationale: str | None
    evidence_refs: tuple[str, ...]
    name: str


class Justification(TypedDict):
    """Rationale and evidence of a class A write."""

    rationale: str
    evidence_refs: tuple[str, ...]


def row(key: AnyKey, value_json: str, **overrides: Unpack[RowOverrides]) -> ConfigRow:
    """A ``config`` row for ``key``; every field can be overridden to build a bad row."""
    version = overrides.get("version", 1)
    return ConfigRow(
        key=overrides.get("name", key.name),
        key_class=overrides.get("key_class", key.cls),
        type_name=overrides.get("type_name", key.type_name),
        value_json=value_json,
        version=version,
        ts_utc_ns=1_700_000_000_000_000_000 + version,
        actor=overrides.get("actor", HUMAN),
        rationale=overrides.get("rationale"),
        evidence_refs=overrides.get("evidence_refs", ()),
    )


def raw_row(
    name: str, value_json: str, *, key_class: KeyClass = KeyClass.H, type_name: str = "str"
) -> ConfigRow:
    """A row for a key name that need not be registered."""
    return ConfigRow(
        key=name,
        key_class=key_class,
        type_name=type_name,
        value_json=value_json,
        version=1,
        ts_utc_ns=1_700_000_000_000_000_000,
        actor=HUMAN,
    )


def required_int_key(name: str = "sec.test.required") -> Key[int]:
    """A class H key without a default, for the REQUIRED_NO_DEFAULT path."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[int, Field(strict=True, ge=1)],
        type_name="int",
        default=required_no_default(),
        source="test",
    )
