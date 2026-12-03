"""Cache-only exact public Git DATA/DTO comparison; never import product code."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

OUT = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/.codex/worktrees/phase17-closure/CRYPTO")
ROOT = "94d11986e160d80205e8debfd334b650ace461bb"
P7 = "9ea45edcbdaf3385ccaf8f9fca8a32fe8ea2bef2"
P9 = "e4523cc0c66ee119f52968f8fb073c2ae2b6ac2a"
RECORDS = "src/trader_domain/brain_records.py"
CLOCK = "src/trader_domain/clock_service.py"
DTO = "src/trader_domain/brain_portal_view.py"
NEUTRAL = (
    "ClockSampleV1",
    "ClockEstimateV1",
    "ExchangeObservationV1",
    "ExchangeTimingV1",
    "OriginalDeadlineV1",
    "FinalDecisionOrigin",
)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def source(ref: str, path: str) -> str:
    return subprocess.check_output(["git", "show", ref + ":" + path], cwd=REPO).decode()


def node(text: str, name: str) -> ast.AST:
    return next(n for n in ast.parse(text).body if getattr(n, "name", None) == name)


def fragment(text: str, name: str) -> str:
    item = node(text, name)
    decorators = getattr(item, "decorator_list", [])
    start = min([item.lineno, *(n.lineno for n in decorators)])
    return "\n".join(text.splitlines()[start - 1 : item.end_lineno]) + "\n"


def ast_value(item: ast.AST) -> str:
    return ast.dump(item, include_attributes=False)


def write(name: str, value: object) -> None:
    raw = (
        value.encode()
        if isinstance(value, str)
        else (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    )
    (OUT / name).write_bytes(raw)


def patch(before: str, after: str, path: str) -> str:
    compile(after, "UNAPPLIED_CACHE_PROPOSAL:" + path, "exec")
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
    )


def untouched_definitions(before: str, after: str, changed: set[str]) -> bool:
    named = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    old = {n.name: ast_value(n) for n in ast.parse(before).body if isinstance(n, named)}
    new = {n.name: ast_value(n) for n in ast.parse(after).body if isinstance(n, named)}
    return all(new[k] == v for k, v in old.items() if k not in changed)


def main() -> None:
    base = {p: source(ROOT, p) for p in (RECORDS, CLOCK, DTO)}
    p9 = {p: source(P9, p) for p in (RECORDS, CLOCK)}
    p7 = {p: source(P7, p) for p in (RECORDS, CLOCK, DTO)}
    for name in NEUTRAL:
        assert ast_value(node(p9[RECORDS], name)) == ast_value(node(p7[RECORDS], name))
    assert p9[CLOCK] == p7[CLOCK]
    for name in ("_copy_estimate", "OwnedExchangeTime", "OwnedClockService"):
        assert ast_value(node(base[CLOCK], name)) == ast_value(node(p9[CLOCK], name))
    for ref in (P7, P9):
        assert source(ROOT, "src/trader_domain/clock.py") == source(
            ref, "src/trader_domain/clock.py"
        )
    for absent in ("OffsetSampleSnapshotV1", "OffsetEstimateSnapshotV1"):
        assert absent not in p9[RECORDS] and absent not in p7[RECORDS]
    extra_imports = (
        "from trader_domain.clock import (\n"
        "    NS_PER_MS,\n    ClockOffsetState,\n    OffsetEstimate,\n"
        "    OffsetObservation,\n    OffsetReason,\n    OffsetSample,\n)\n"
        "from trader_domain.clock_service import OwnedExchangeObservation\n"
        "from trader_domain.risk_intent import RiskBook\n"
        "from trader_domain.venues import VenueId\n"
    )
    records = base[RECORDS].replace(
        ")\n\nTERMINAL_RECORD_VERSION:", ")\n" + extra_imports + "\nTERMINAL_RECORD_VERSION:", 1
    )
    assert records != base[RECORDS]
    declarations = (
        'TimingUnavailableReason = Literal["SOURCE_UNAVAILABLE", "OFFSET_UNAVAILABLE"]\n\n\n'
        + "\n\n".join(fragment(p9[RECORDS], name).rstrip() for name in NEUTRAL)
        + "\n\n\n"
    )
    assert records.count("RECORD_MODELS: Final[") == 1
    records = records.replace("RECORD_MODELS: Final[", declarations + "RECORD_MODELS: Final[", 1)
    clock = base[CLOCK].replace(
        "    OffsetEstimate,\n", "    OffsetEstimate,\n    OffsetObservation,\n", 1
    )
    clock = clock.replace("    OffsetReason,\n", "    OffsetReason,\n    OffsetSample,\n", 1)
    clock = clock.replace(
        "class OwnedExchangeTime(Protocol):",
        fragment(p9[CLOCK], "OwnedExchangeObservation") + "\n\nclass OwnedExchangeTime(Protocol):",
        1,
    )
    assert untouched_definitions(base[RECORDS], records, set())
    assert untouched_definitions(base[CLOCK], clock, set())
    for name in NEUTRAL:
        assert ast_value(node(records, name)) == ast_value(node(p9[RECORDS], name))
    assert ast_value(node(clock, "OwnedExchangeObservation")) == ast_value(
        node(p9[CLOCK], "OwnedExchangeObservation")
    )
    write(
        "neutral-data.patch",
        patch(base[RECORDS], records, RECORDS) + patch(base[CLOCK], clock, CLOCK),
    )
    dto = base[DTO].replace(
        "    DisabledReason,\n",
        "    DisabledReason,\n    ExchangeTimingV1,\n    FinalDecisionOrigin,\n    OriginalDeadlineV1,\n",
        1,
    )
    dto = dto.replace(
        "DEFAULT_PRIVATE_PAGE_ROWS: Final = 64\n",
        "DEFAULT_PRIVATE_PAGE_ROWS: Final = 64\n_TIMED_DISCUSSION_VERSION: Final = 3\n",
        1,
    )
    for name in ("PortalDiscussionDecision", "PortalDiscussionRow"):
        dto = dto.replace(fragment(base[DTO], name), fragment(p7[DTO], name), 1)
    dto = dto.replace(
        "class PortalDiscussionDecision(_Closed):",
        fragment(p7[DTO], "PortalDiscussionOpening")
        + "\n\nclass PortalDiscussionDecision(_Closed):",
        1,
    )
    assert untouched_definitions(
        base[DTO], dto, {"PortalDiscussionDecision", "PortalDiscussionRow"}
    )
    for name in ("PortalDiscussionOpening", "PortalDiscussionDecision", "PortalDiscussionRow"):
        assert ast_value(node(dto, name)) == ast_value(node(p7[DTO], name))
    write("p7-timed-dto.patch", patch(base[DTO], dto, DTO))
    fragments = {}
    for name in NEUTRAL:
        item = node(p9[RECORDS], name)
        fragments[name] = {
            "supplier_path": RECORDS,
            "supplier_start_line": item.lineno,
            "supplier_end_line": item.end_lineno,
            "exact_fragment_sha256": digest(fragment(p9[RECORDS], name).encode()),
            "p7_class_ast_identical": True,
            "fields": [
                {
                    "name": n.target.id,
                    "type": ast.unparse(n.annotation),
                    "default": None if n.value is None else ast.unparse(n.value),
                }
                for n in item.body
                if isinstance(n, ast.AnnAssign)
            ],
        }
    source_pins = {}
    for label, ref, contents in (("root", ROOT, base), ("p7", P7, p7), ("p9", P9, p9)):
        source_pins[label] = {
            "head": ref,
            "files": {
                p: {"bytes": len(s.encode()), "sha256": digest(s.encode())}
                for p, s in contents.items()
            },
        }
    for name in (
        "RECORD_MODELS",
        "RECORD_PAIRS",
        "RECORD_READER_REVISION",
        "RECORD_VERSION",
        "TERMINAL_RECORD_VERSION",
    ):

        def assignment(text: str) -> ast.AST:
            for n in ast.parse(text).body:
                if (
                    isinstance(n, ast.AnnAssign)
                    and isinstance(n.target, ast.Name)
                    and n.target.id == name
                ):
                    return n
            raise AssertionError(name)

        assert ast_value(assignment(base[RECORDS])) == ast_value(assignment(records))
    # Wire diff is independent of timed DTO transport and must not be adopted here.
    wire_root = source(ROOT, "src/trader_domain/brain_adminwire.py")
    wire_p7 = source(P7, "src/trader_domain/brain_adminwire.py")
    for name in ("AdminDiscussionReadV2", "AdminDiscussionStateV2"):
        assert ast_value(node(wire_root, name)) == ast_value(node(wire_p7, name))
    write(
        "reconciliation.json",
        {
            "status": "READ_ONLY_CACHE_PROPOSAL_NO_SOURCE_ADOPTION_ALL_BEHAVIOR_UNRUN",
            "source_pins": source_pins,
            "neutral_classes": fragments,
            "actual_name_mismatch": "Released description mentions OffsetSampleSnapshotV1/OffsetEstimateSnapshotV1, but e452 and P7 9ea45 actually define ClockSampleV1/ClockEstimateV1. Keep actual original names; no invented compatibility aliases.",
            "required_new_imports_records": [
                "NS_PER_MS",
                "ClockOffsetState",
                "OffsetEstimate",
                "OffsetObservation",
                "OffsetReason",
                "OffsetSample",
                "OwnedExchangeObservation",
                "RiskBook",
                "VenueId",
            ],
            "only_required_new_alias": "TimingUnavailableReason",
            "required_new_imports_clock_service": ["OffsetObservation", "OffsetSample"],
            "clock_service_new_class": "OwnedExchangeObservation(source: VenueId, point: OffsetObservation), original frozen slots dataclass and detach/copy validation",
            "existing_copy_estimate_and_clock_ports_unchanged": True,
            "whole_clock_arithmetic_module_identical_root_p7_p9": True,
            "not_needed": [
                "BeforeValidator",
                "_native_timing_version",
                "TimingVersion1",
                "TimingVersion3",
                "ClockBracketRead",
                "ObservedExchangeTime",
                "Clock source/provider/producer changes",
                "new records or record map/revision",
                "brain_ids or brain_wire alias relocation",
                "AiBook action DTOs",
                "AdminStateV2 storage/settings revision3",
            ],
            "minimal_source_paths_neutral_only": [RECORDS, CLOCK],
            "separate_minimal_p7_timed_dto_path": DTO,
            "brain_adminwire_timed_changes_needed": False,
            "api_contract": "Existing AdminDiscussionReadV2/StateV2 tagged read and original262144-byte native frame unchanged; DTO model changes only. No producer or journal v3 support created.",
            "actual_constructor_facts": [
                "RecordModel remains frozen/strict/extra-forbid/no floats; each nullable field with no default is still required as a field.",
                "Sample snapshots use original six native-int OffsetSample fields and original constructor validation.",
                "Estimate snapshots retain ordered OffsetReason tuple, state, nullable offset/uncertainty/rtt/age and nonnegative held/usable counts; no current clock read.",
                "OwnedExchangeObservation takes actual VenueId and OffsetObservation, detaches optional OffsetSample and uses existing exact _copy_estimate; missing sample/reasons remain unchanged.",
                "ExchangeTiming requires SOURCE_UNAVAILABLE iff observation missing; unavailable signing correction retains observation and OFFSET_UNAVAILABLE; usable correction must equal floor((host_utc_ns+offset_ns)/NS_PER_MS).",
                "OriginalDeadline requires supplied bounded UTC/exchange pair and origin with known exchange_ms; it never projects/renews/reconstructs a missing deadline.",
                "FinalDecisionOrigin requires PAPER and positive bounded settings_generation plus settings_record_hash/settings_sha256; GENESIS_HASH is refused. This DATA type does not issue HUMAN authority.",
                "Timed v3 DTO needs EARLY/bookNone/published/opening-ref and final-call-ref when outcome.final is present. Original code does not forbid a final-call-ref solely because outcome.final is absent; preserve exact original validator.",
                "Legacy DTO1/2 keep timed refs and origin null; row keeps source symbol/pack and opening-ref/final-origin equality; original closed frame/page bounds unchanged.",
            ],
            "static": {
                "three_proposed_modules_compile": "PASS_NO_IMPORTS",
                "all_existing_non_DTO_definitions_unchanged_AST": True,
                "six_neutral_class_ASTs_equal_original_P7_and_P9": True,
                "same_original_OwnedExchangeObservation_AST": True,
                "unchanged_record_registries_versions": True,
            },
            "behavior": "UNRUN",
            "tracked_or_canonical_written": False,
        },
    )
    compile(Path(__file__).read_bytes(), str(__file__), "exec")


if __name__ == "__main__":
    main()
