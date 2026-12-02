"""Pure v2 evidence with historical bytes and current approved-default context editions.

Synthetic release references are not measured builds.
"""

import ast
import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.risk.engine_support import management_case
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.test_kr12_aggregate import LIMITS
from tests.unit.risk.test_kr12_composition import settlement_case
from trader_domain import risk_replay
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import CeilingView, GuardFacts, encode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import (
    GENESIS_HASH,
    RiskCheckRecord,
    canonical_json,
    content_hash,
    plain_object,
)
from trader_domain.risk_replay import DecisionContext, DecisionContextV2
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval

D = Decimal
_RELEASE: Final = "d" * 64  # Explicit synthetic fixture reference, not actual artifact identity.
_OTHER: Final = "e" * 64
_V1_NAMES: Final = (
    "CONTEXT_VERSION",
    "NonnegativeInt",
    "_Stored",
    "_Method",
    "_Stress",
    "_stress_rows",
    "_stress_map",
    "_BookTerms",
    "_Gates",
    "_Policy",
    "_Volatility",
    "_Atr",
    "_Instrument",
    "_Scenarios",
    "_Correlation",
    "_Matrix",
    "_Derived",
    "_Payload",
    "ReplayedDecision",
    "DecisionContext",
)
_V1_AST: Final = "d8c6d89af90519e887b922322b4bfbb31d84a45a9a6daf1d435ff1cb47104b34"


def _case(kind: str = "entry") -> FamilyCase:
    if "protection" in kind:
        case = management_case()
    else:
        case = family_case(
            family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL),
            price=D(100),
            notional=D(3000) if kind == "clipped" else D(100),
        )
    return (*case[:5], replace(case[5], dry_run=True)) if kind.startswith("dry") else case


def _capture(case: FamilyCase, expected: GateAnswer | None = None) -> DecisionContextV2:
    legacy_guard = case[5].guard
    assert legacy_guard is None or isinstance(legacy_guard, GuardFacts)
    return DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=legacy_guard,
        expected_answer=evaluate(*case) if expected is None else expected,
        release_sha256=_RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )


def _document(context: DecisionContextV2) -> dict[str, Any]:
    value = json.loads(context.to_bytes())
    assert isinstance(value, dict)
    return value


def _reseal(document: dict[str, Any]) -> tuple[bytes, str]:
    digest = content_hash(document["payload"])
    document["context_hash"] = digest
    return canonical_bytes(document), digest


def _fake_answer(answer: GateAnswer, change: str) -> GateAnswer:
    assert answer.approval is not None
    if change == "approval":
        assert not answer.approval.take_profits
        stop = answer.approval.stop
        stop = stop.model_copy(update={"quantity": None if stop.close_position else D(".5")})
        approval = answer.approval.model_copy(update={"quantity": D(".5"), "stop": stop}).sealed()
        approval.verify()
        return GateAnswer.model_validate(
            plain_object(GateAnswer(verdict=answer.verdict, approval=approval))
        )
    verdict = answer.verdict.model_copy(update={"engine_version": "caller-forged-version"})
    approval = answer.approval.model_copy(update={"verdict_hash": verdict.verdict_hash}).sealed()
    return GateAnswer.model_validate(plain_object(GateAnswer(verdict=verdict, approval=approval)))


def test_all_twenty_v1_definition_asts_remain_exactly_the_pre_v2_baseline() -> None:
    nodes: dict[str, str] = {}
    for node in ast.parse(Path(risk_replay.__file__).read_bytes()).body:
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            name = node.name
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        else:
            continue
        if name == "_Payload":
            assert isinstance(node, ast.ClassDef)
            legacy_guards = [
                item
                for item in node.body
                if isinstance(item, ast.FunctionDef) and item.name == "_legacy_inputs_only"
            ]
            expected = ast.parse(
                '@model_validator(mode="after")\n'
                "def _legacy_inputs_only(self) -> Self:\n"
                "    if self.inputs.native_paper is not None:\n"
                '        raise ValueError("native PAPER inputs require decision context v3")\n'
                "    return self"
            ).body[0]
            assert len(legacy_guards) == 1
            assert ast.dump(legacy_guards[0]) == ast.dump(expected)
            node.body.remove(legacy_guards[0])
        if name == "DecisionContext":
            assert isinstance(node, ast.ClassDef)
            capture = next(
                item
                for item in node.body
                if isinstance(item, ast.FunctionDef) and item.name == "capture"
            )
            # The only V1 change is explicit refusal of policy the frozen schema cannot retain.
            guard = ast.parse(
                "if policy.settlement_limits is not None "
                "or policy.settlement_total_loss_fraction is not None:\n"
                '    raise ValueError("v1 cannot store configured settlement policy; use v2")'
            ).body[0]
            assert ast.get_docstring(capture) is not None
            assert ast.dump(capture.body[1]) == ast.dump(guard)
            del capture.body[1]
        if name in _V1_NAMES:
            nodes[name] = hashlib.sha256(ast.dump(node).encode()).hexdigest()
    assert set(nodes) == set(_V1_NAMES)
    assert (
        hashlib.sha256(
            json.dumps(nodes, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        == _V1_AST
    )
    assert risk_replay.CONTEXT_VERSION == 1


@pytest.mark.parametrize("kind", ["entry", "clipped", "protection", "dry-entry", "dry-protection"])
def test_genuine_complete_answers_and_all_citations_replay_exactly(kind: str) -> None:
    case = _case(kind)
    expected = evaluate(*case)
    assert expected.verdict.decision is (
        VerdictDecision.APPROVED_CLIPPED if kind == "clipped" else VerdictDecision.APPROVED
    )
    if kind.startswith("dry"):
        assert expected.verdict.dry_run
        assert expected.approval is None
        assert expected.protection_approval is None
    elif kind == "protection":
        assert expected.protection_approval is not None
        assert expected.approval is None
        assert verify_approval(*case[:5], replace(case[5], reservation_id=None), expected)
    else:
        assert expected.approval is not None
        assert verify_approval(*case, expected)
    context = _capture(case, expected)
    external_hash = context.context_hash
    record_bytes = context.cited_record().to_json().encode("ascii")
    restored = DecisionContextV2.from_bytes(context.to_bytes(), expected_context_hash=external_hash)
    result = restored.replay(
        expected_context_hash=external_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=record_bytes,
    )
    assert canonical_json(result.answer) == canonical_json(expected)
    assert result.record.to_json().encode("ascii") == record_bytes
    assert result.record.decision_context_sha256 == external_hash
    assert case[5].ceiling is not None
    assert case[5].guard is not None
    assert result.record.ceiling_set_sha256 == case[5].ceiling.sha256
    assert result.record.guard_facts_sha256 == hashlib.sha256(encode(case[5].guard)).hexdigest()
    assert result.record.facts_seq == case[5].guard.facts_seq
    assert restored.payload.decision.policy.restore() == case[5]
    assert (
        context.payload.expected_answer_sha256
        == hashlib.sha256(canonical_bytes(plain_object(expected))).hexdigest()
    )
    if kind.startswith("dry"):
        assert restored.payload.expected_payload_kind == "NONE"
        assert restored.payload.expected_payload_sha256 is None
        assert restored.payload.decision.policy.dry_run
    else:
        payload = expected.approval or expected.protection_approval
        assert payload is not None
        assert context.payload.expected_payload_sha256 == payload.approval_hash


@pytest.mark.parametrize(
    "source", ["missing-ceiling", "missing-guard", "mismatch", "bad-id", "negative-seq"]
)
def test_actual_refusals_keep_original_supplier_claims_and_independent_nullable_refs(
    source: str,
) -> None:
    case = _case()
    ceiling, guard = case[5].ceiling, case[5].guard
    assert ceiling is not None
    assert guard is not None
    assert isinstance(guard, GuardFacts)
    original_ceiling: CeilingView | None = ceiling
    original_guard: GuardFacts | None = guard
    policy = case[5]
    if source == "missing-ceiling":
        original_ceiling = None
        policy = replace(policy, ceiling=None)
    elif source == "missing-guard":
        original_guard = None
        policy = replace(policy, guard=None)
    elif source == "mismatch":
        policy = replace(policy, guard=replace(guard, ceiling_set_sha256=_OTHER))
    elif source == "bad-id":
        original_ceiling = replace(ceiling, sha256="malformed-original-id")
        policy = replace(policy, ceiling=original_ceiling)
    else:
        original_guard = replace(guard, facts_seq=-1)
        policy = replace(policy, guard=original_guard)
    changed = (*case[:5], policy)
    answer = evaluate(*changed)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    context = DecisionContextV2.capture(
        *changed,
        original_ceiling=original_ceiling,
        original_guard=original_guard,
        expected_answer=answer,
        release_sha256=_RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    record = context.cited_record()
    assert record.ceiling_set_sha256 == (
        None if source in {"missing-ceiling", "bad-id"} else ceiling.sha256
    )
    assert record.guard_facts_sha256 == (
        None if original_guard is None else hashlib.sha256(encode(original_guard)).hexdigest()
    )
    assert record.facts_seq == (
        None if source in {"missing-guard", "negative-seq"} else guard.facts_seq
    )
    if source == "mismatch":
        assert context.payload.original_guard_wire != context.payload.decision.policy.guard_wire
    result = context.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=record.to_json().encode("ascii"),
    )
    assert canonical_json(result.answer) == canonical_json(answer)


def test_zero_sequence_is_a_real_citation_and_no_verifier_stamp_is_added_to_dry_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    assert case[5].guard is not None
    case = (*case[:5], replace(case[5], guard=replace(case[5].guard, facts_seq=0)))
    expected = evaluate(*case)
    assert expected.approval is not None
    assert _capture(case, expected).cited_record().facts_seq == 0
    dry = (*case[:5], replace(case[5], dry_run=True))
    dry_answer = evaluate(*dry)
    assert dry_answer.verdict.dry_run

    def forbidden(*_args: object, **_kwargs: object) -> bool:
        raise AssertionError("public dry answers must not be stamped executable")

    monkeypatch.setattr(risk_replay, "verify_approval", forbidden)
    assert _capture(dry, dry_answer).cited_record().facts_seq == 0


@pytest.mark.parametrize(
    "source", ["missing-ceiling", "missing-guard", "guard-bytes", "ceiling-bytes"]
)
def test_executable_publication_requires_the_exact_original_suppliers(source: str) -> None:
    case = _case()
    expected = evaluate(*case)
    assert expected.approval is not None
    ceiling, guard = case[5].ceiling, case[5].guard
    assert ceiling is not None
    assert guard is not None
    assert isinstance(guard, GuardFacts)
    if source == "missing-ceiling":
        ceiling = None
    elif source == "missing-guard":
        guard = None
    elif source == "guard-bytes":
        guard = replace(guard, as_of_ns=guard.as_of_ns - 1)
    else:
        ceiling = replace(ceiling, as_of_ns=ceiling.as_of_ns - 1)
    with pytest.raises(ValueError, match="evidence binding"):
        DecisionContextV2.capture(
            *case,
            original_ceiling=ceiling,
            original_guard=guard,
            expected_answer=expected,
            release_sha256=_RELEASE,
            record_prev_hash=GENESIS_HASH,
            record_at_utc_ns=case[1].now_utc_ns,
        )


@pytest.mark.parametrize("change", ["verdict", "approval"])
def test_capture_and_resealed_context_cannot_publish_a_fabricated_complete_answer(
    change: str,
) -> None:
    case = _case()
    actual = evaluate(*case)
    fake = _fake_answer(actual, change)
    assert canonical_json(fake) != canonical_json(actual)
    with pytest.raises(ValueError, match="complete answer"):
        _capture(case, fake)
    context = _capture(case, actual)
    document = _document(context)
    document["payload"].update(
        expected_answer=plain_object(fake),
        expected_answer_sha256=content_hash(fake),
        expected_payload_sha256=fake.approval.approval_hash if fake.approval else None,
    )
    data, digest = _reseal(document)
    forged = DecisionContextV2.from_bytes(data, expected_context_hash=digest)
    with pytest.raises(ValueError, match="complete answer"):
        forged.cited_record()
    with pytest.raises(ValueError, match="complete answer"):
        forged.replay(
            expected_context_hash=digest,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=context.cited_record().to_json().encode("ascii"),
        )


@pytest.mark.parametrize("anchor", ["context", "release"])
def test_wrong_external_context_or_release_is_refused_before_evaluation(
    anchor: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = _capture(_case())
    record = context.cited_record().to_json().encode("ascii")

    def forbidden(*_args: object, **_kwargs: object) -> GateAnswer:
        raise AssertionError("wrong external anchor reached evaluation")

    monkeypatch.setattr(risk_replay, "evaluate_stored", forbidden)
    with pytest.raises(ValueError, match=f"external {anchor} reference"):
        context.replay(
            expected_context_hash=_OTHER if anchor == "context" else context.context_hash,
            expected_release_sha256=_OTHER if anchor == "release" else _RELEASE,
            expected_record_bytes=record,
        )


@pytest.mark.parametrize("kind", ["entry", "protection"])
def test_publishing_bound_positive_still_requires_independent_verification(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _case(kind)
    actual = evaluate(*case)
    context = _capture(case, actual)
    external_hash = context.context_hash
    record = context.cited_record().to_json().encode("ascii")

    def denied(*_args: object, **_kwargs: object) -> bool:
        return False

    monkeypatch.setattr(risk_replay, "verify_approval", denied)
    with pytest.raises(ValueError, match="independent approval verification"):
        _capture(case, actual)
    with pytest.raises(ValueError, match="independent approval verification"):
        context.cited_record()
    with pytest.raises(ValueError, match="independent approval verification"):
        context.replay(
            expected_context_hash=external_hash,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=record,
        )


@pytest.mark.parametrize(
    "field",
    [
        "at_utc_ns",
        "prev_hash",
        "book",
        "intent_id",
        "intent",
        "verdict",
        "ceiling_set_sha256",
        "guard_facts_sha256",
        "facts_seq",
        "decision_context_sha256",
    ],
)
def test_independently_resealed_external_record_must_match_every_coordinate_and_citation(
    field: str,
) -> None:
    context = _capture(_case())
    record = context.cited_record()
    raw: dict[str, Any] = json.loads(record.to_json())
    if field in {"at_utc_ns", "facts_seq"}:
        raw[field] += 1
    elif field == "book":
        raw[field] = "LIVE"
    elif field == "intent_id":
        raw[field] = "ti_01JA0000000000000000000000"
    elif field == "intent":
        raw[field]["timeframe"] = "4h"
    elif field == "verdict":
        raw[field]["engine_version"] = "foreign-record"
    else:
        raw[field] = _OTHER
    external = RiskCheckRecord.model_validate(raw).sealed()
    external.verify()
    assert external.record_hash != record.record_hash
    with pytest.raises(ValueError, match="external record"):
        context.replay(
            expected_context_hash=context.context_hash,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=external.to_json().encode("ascii"),
        )


@pytest.mark.parametrize("field", ["record_at_utc_ns", "record_prev_hash"])
def test_resealed_changed_context_coordinates_cannot_reuse_the_original_external_record(
    field: str,
) -> None:
    context = _capture(_case())
    record = context.cited_record().to_json().encode("ascii")
    document = _document(context)
    document["payload"]["decision"][field] = (
        document["payload"]["decision"][field] + 1 if field == "record_at_utc_ns" else _OTHER
    )
    data, digest = _reseal(document)
    changed = DecisionContextV2.from_bytes(data, expected_context_hash=digest)
    with pytest.raises(ValueError, match="external record"):
        changed.replay(
            expected_context_hash=digest,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=record,
        )


@pytest.mark.parametrize(
    "bad",
    [
        "version",
        "bool",
        "float",
        "numeric-string",
        "nested-version",
        "extra",
        "cycle",
        "kind",
        "hash",
        "noncanonical-wire",
    ],
)
def test_rehashed_structurally_invalid_context_still_fails(bad: str) -> None:
    document = _document(_capture(_case()))
    payload = document["payload"]
    if bad == "version":
        payload["version"] = 3
    elif bad == "bool":
        payload["version"] = True
    elif bad == "float":
        payload["version"] = 2.0
    elif bad == "numeric-string":
        payload["version"] = "2"
    elif bad == "nested-version":
        payload["decision"]["version"] = 2
    elif bad == "extra":
        payload["unknown_source"] = None
    elif bad == "cycle":
        payload["record_hash"] = _OTHER
    elif bad == "kind":
        payload["expected_payload_kind"] = "NONE"
    elif bad == "hash":
        payload["expected_answer_sha256"] = _OTHER
    else:
        payload["original_guard_wire"] = " " + payload["original_guard_wire"]
    if bad == "float":
        with pytest.raises(CanonicalJsonError):
            DecisionContextV2.from_bytes(
                json.dumps(document).encode("ascii"),
                expected_context_hash=document["context_hash"],
            )
        return
    data, digest = _reseal(document)
    with pytest.raises(ValidationError):
        DecisionContextV2.from_bytes(data, expected_context_hash=digest)


@pytest.mark.parametrize(
    "field",
    [
        "original_ceiling_wire",
        "original_guard_wire",
        "expected_answer",
        "expected_payload_sha256",
        "release_sha256",
    ],
)
def test_nullable_v2_fields_are_required_not_silently_defaulted(field: str) -> None:
    document = _document(_capture(_case()))
    document["payload"].pop(field)
    data, digest = _reseal(document)
    with pytest.raises(ValidationError):
        DecisionContextV2.from_bytes(data, expected_context_hash=digest)


def test_nested_model_copy_forgery_is_revalidated_before_any_record_can_escape() -> None:
    context = _capture(_case())
    forged = context.payload.decision.model_copy(update={"record_at_utc_ns": True})
    changed = context.model_copy(
        update={"payload": context.payload.model_copy(update={"decision": forged})}
    )
    with pytest.raises(ValueError, match=r"record_at_utc_ns|[Ss]erializ"):
        changed.to_bytes()
    with pytest.raises(ValueError, match=r"record_at_utc_ns|[Ss]erializ"):
        changed.cited_record()


@pytest.mark.parametrize("noncanonical", ["context-space", "record-space", "duplicate-context-key"])
def test_canonical_external_bytes_are_required_without_whitespace_or_duplicate_key_normalization(
    noncanonical: str,
) -> None:
    context = _capture(_case())
    record = context.cited_record().to_json().encode("ascii")
    if noncanonical == "record-space":
        with pytest.raises(ValueError, match="canonical"):
            context.replay(
                expected_context_hash=context.context_hash,
                expected_release_sha256=_RELEASE,
                expected_record_bytes=b" " + record,
            )
    else:
        data = b" " + context.to_bytes()
        if noncanonical == "duplicate-context-key":
            data = b'{"context_hash":"' + _OTHER.encode() + b'",' + context.to_bytes()[1:]
        with pytest.raises(ValueError, match=r"twice|canonical"):
            DecisionContextV2.from_bytes(data, expected_context_hash=context.context_hash)


def test_replay_requires_all_three_explicit_external_anchors() -> None:
    context = _capture(_case())
    with pytest.raises(TypeError):
        context.replay()  # type: ignore[call-arg]  # Deliberately missing the mandatory anchors.


@pytest.mark.parametrize(
    "missing", ["expected_context_hash", "expected_release_sha256", "expected_record_bytes"]
)
def test_each_external_anchor_is_mandatory_even_with_the_other_two(missing: str) -> None:
    context = _capture(_case())
    supplied: dict[str, Any] = {
        "expected_context_hash": context.context_hash,
        "expected_release_sha256": _RELEASE,
        "expected_record_bytes": context.cited_record().to_json().encode("ascii"),
    }
    supplied.pop(missing)
    with pytest.raises(TypeError):
        context.replay(**supplied)


def test_fresh_child_executes_stored_only_context_with_private_bytecode_and_code_proof(
    tmp_path: Path,
) -> None:
    context = _capture(_case())
    record = context.cited_record().to_json()
    external_hash = context.context_hash
    root = Path(__file__).resolve().parents[3]
    cache = tmp_path / "fresh-bytecode"
    assert not cache.exists()
    packet = canonical_bytes(
        {
            "context": context.to_bytes().decode("ascii"),
            "expected_context_hash": external_hash,
            "expected_release_sha256": _RELEASE,
            "expected_record": record,
        }
    )
    program = r"""
import hashlib,json,sys,time,types
from pathlib import Path
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'src'))
from trader_domain import risk_evaluate,risk_replay,risk_verify,risk_ports
from trader_domain.risk_records import canonical_json
assert not any(n=='tests' or n.startswith('tests.') for n in sys.modules)
def walk(code):
    yield code
    for c in code.co_consts:
        if isinstance(c,types.CodeType): yield from walk(c)
imports={}
for module,func in ((risk_replay,risk_replay.DecisionContextV2.capture.__func__),
                    (risk_evaluate,risk_evaluate.evaluate),(risk_verify,risk_verify.verify_approval)):
    path=Path(module.__file__).resolve()
    assert path==root/'src'/Path(*module.__name__.split('.')).with_suffix('.py')
    source=path.read_bytes()
    compiled=compile(source,func.__code__.co_filename,'exec',dont_inherit=True)
    code=next(c for c in walk(compiled) if c.co_qualname==func.__code__.co_qualname)
    assert code==func.__code__
    cached=Path(module.__cached__).resolve()
    assert cached.is_relative_to(Path(sys.pycache_prefix).resolve()) and cached.is_file()
    imports[module.__name__]={'source_sha256':hashlib.sha256(source).hexdigest(),
        'path':str(path),'cached':str(cached),'runtime_code_equal_fresh_source':True}
def bomb(*args,**kwargs):
    raise AssertionError('stored v2 replay touched StageA/clock/latest producer')
for n in ('derive_inputs','vol_estimate','wilder_atr','fhs_scenarios','correlation_matrix'):
    setattr(risk_evaluate,n,bomb)
for n in ('time','time_ns','monotonic','monotonic_ns','perf_counter','perf_counter_ns'):
    setattr(time,n,bomb)
risk_ports.CeilingSource.ceilings=bomb
risk_ports.GuardFactsSource.facts=bomb
p=json.loads(sys.stdin.buffer.read())
context=risk_replay.DecisionContextV2.from_bytes(p['context'].encode('ascii'),
    expected_context_hash=p['expected_context_hash'])
result=context.replay(expected_context_hash=p['expected_context_hash'],
    expected_release_sha256=p['expected_release_sha256'],
    expected_record_bytes=p['expected_record'].encode('ascii'))
print(canonical_json({'context_hash':result.context_hash,'answer':canonical_json(result.answer),
    'record':result.record.to_json(),'imports':imports,'python':sys.version,'platform':sys.platform}))
"""
    child = subprocess.run(
        [sys.executable, "-I", "-X", f"pycache_prefix={cache}", "-c", program, str(root)],
        cwd=root,
        input=packet,
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert child.returncode == 0, child.stderr.decode("utf-8")
    proof = json.loads(child.stdout)
    assert proof["context_hash"] == external_hash
    assert proof["answer"] == canonical_json(context.payload.expected_answer)
    assert proof["record"] == record
    for item in proof["imports"].values():
        assert item["runtime_code_equal_fresh_source"]
        assert item["source_sha256"] == hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest()


def _settlement_policy_case(fields: str = "both") -> FamilyCase:
    case = _case()
    return (
        *case[:5],
        replace(
            case[5],
            settlement_limits=None if fields == "fraction" else LIMITS,
            settlement_total_loss_fraction=None if fields == "limits" else D(".4"),
        ),
    )


def test_absent_settlement_preserves_historical_bytes_and_current_approved_defaults() -> None:
    """Original pre-repair anchors remain historical; current guard/defaults get new bytes."""
    fixtures = Path(__file__).resolve().parents[2] / "fixtures/risk/fee-absence-editions"
    historical_v1_wire = (fixtures / "entry-historical-context-v1.json").read_bytes()
    historical_v2_wire = (fixtures / "entry-historical-context-v2.json").read_bytes()
    historical_v1 = DecisionContext.from_bytes(
        historical_v1_wire,
        expected_context_hash="1e353cc44c6ad334b3c2821943b1e7d1135462c5169defb20f0ea127b7c3bc1c",
    )
    historical_v2 = DecisionContextV2.from_bytes(
        historical_v2_wire,
        expected_context_hash="3ac1e946db8cf904b8e0fc6f48144e8da07b835978ba8023a4b553906a329ae7",
    )
    assert (
        historical_v1.context_hash
        == "1e353cc44c6ad334b3c2821943b1e7d1135462c5169defb20f0ea127b7c3bc1c"
    )
    assert (
        historical_v2.context_hash
        == "3ac1e946db8cf904b8e0fc6f48144e8da07b835978ba8023a4b553906a329ae7"
    )
    assert (
        hashlib.sha256(historical_v1_wire).hexdigest()
        == "7401b7cddd82f601f167de8dfbe80bef7df45bf5bd1f51580062fa27e0c5df90"
    )
    assert (
        hashlib.sha256(historical_v2_wire).hexdigest()
        == "caaf6d1dd3a67e583d1073a896d8550203fe2c91dc42261168f200de17421d65"
    )
    assert historical_v1.to_bytes() == historical_v1_wire
    assert historical_v2.to_bytes() == historical_v2_wire
    assert "settlement_limits" not in _document(historical_v2)["payload"]
    assert "settlement_total_loss_fraction" not in _document(historical_v2)["payload"]
    assert historical_v2.payload.settlement_limits is None
    assert historical_v2.payload.settlement_total_loss_fraction is None

    case = _case()
    v1 = DecisionContext.capture(
        *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
    )
    v2 = _capture(case)
    expected_v1_wire = (fixtures / "entry-current-context-v1.json").read_bytes()
    expected_v2_wire = (fixtures / "entry-current-context-v2.json").read_bytes()
    assert v1.context_hash == "fbf1d499879207582a9b90f2a40608c20107b50c56653270c58b5a66d306113f"
    assert v2.context_hash == "0f0f3e6b5caa40348f27ab48d48068c02d4283d2c15cd2c1f8f6be05d6b07605"
    assert (
        hashlib.sha256(v1.to_bytes()).hexdigest()
        == "4219a66237efc0e5eb42251aa436280b125d5a084236c9ff5ba60d6b07db7d6b"
    )
    assert (
        hashlib.sha256(v2.to_bytes()).hexdigest()
        == "778a06645fc888d75eb0565615ba2e7fa6093179654e8b5bef7948819224f803"
    )
    assert v1.to_bytes() == expected_v1_wire
    assert v2.to_bytes() == expected_v2_wire
    restored_v1 = DecisionContext.from_bytes(
        expected_v1_wire, expected_context_hash=v1.context_hash
    )
    restored_v2 = DecisionContextV2.from_bytes(
        expected_v2_wire, expected_context_hash=v2.context_hash
    )
    assert restored_v1.to_bytes() == expected_v1_wire
    assert restored_v2.to_bytes() == expected_v2_wire
    assert "settlement_limits" not in _document(v2)["payload"]
    assert "settlement_total_loss_fraction" not in _document(v2)["payload"]
    assert v2.payload.settlement_limits is None
    assert v2.payload.settlement_total_loss_fraction is None
    assert v2.payload.paper_fee_model is None
    expected_record = (fixtures / "entry-current-record.json").read_bytes()
    assert (
        hashlib.sha256(expected_record).hexdigest()
        == "bea95cdc87a08cad3b52a1cde87d71b45aa5b4a99485bd126d9934db96700c57"
    )
    assert (
        v2.cited_record().record_hash
        == "592f42cd1eeb119de8274b3347864446f1409707c6ea9e72eb0ddc7de736665b"
    )
    assert v2.cited_record().to_json().encode("ascii") == expected_record
    replayed = restored_v2.replay(
        expected_context_hash=v2.context_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=expected_record,
    )
    assert replayed.answer == v2.payload.expected_answer
    assert replayed.record.to_json().encode("ascii") == expected_record


@pytest.mark.parametrize("fields", ["limits", "fraction", "both"])
def test_v1_explicitly_refuses_settlement_policy_it_cannot_store(fields: str) -> None:
    case = _settlement_policy_case(fields)
    with pytest.raises(ValueError, match="v1 cannot store configured settlement policy; use v2"):
        DecisionContext.capture(
            *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
        )


@pytest.mark.parametrize("fields", ["limits", "fraction", "both"])
def test_v2_restores_each_independently_optional_settlement_policy_operand(fields: str) -> None:
    case = _settlement_policy_case(fields)
    context = _capture(case)
    original = case[5]
    restored = DecisionContextV2.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    assert restored.evaluation_policy() == original
    assert restored.evaluation_policy().policy_hash == original.policy_hash
    assert restored.payload.paper_fee_model is None
    legacy = restored.payload.decision.policy.restore()
    assert legacy.settlement_limits is None
    assert legacy.settlement_total_loss_fraction is None
    assert legacy.policy_hash != original.policy_hash
    document = _document(restored)["payload"]
    assert ("settlement_limits" in document) is (fields != "fraction")
    assert ("settlement_total_loss_fraction" in document) is (fields != "limits")
    replayed = restored.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=context.cited_record().to_json().encode("ascii"),
    )
    assert canonical_json(replayed.answer) == canonical_json(evaluate(*case))


def test_actual_mixed_usd_pool_context_replays_the_complete_independently_verified_answer() -> None:
    case, aggregate = settlement_case()
    expected = evaluate(*case, aggregate=aggregate)
    assert expected.approval is not None
    assert verify_approval(*case, expected, aggregate=aggregate)
    legacy_guard = case[5].guard
    assert legacy_guard is None or isinstance(legacy_guard, GuardFacts)
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=legacy_guard,
        expected_answer=expected,
        release_sha256=_RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
        aggregate=aggregate,
    )
    data = context.to_bytes()
    restored = DecisionContextV2.from_bytes(data, expected_context_hash=context.context_hash)
    assert restored.to_bytes() == data
    assert restored.evaluation_policy() == case[5]
    assert restored.evaluation_policy().policy_hash == case[5].policy_hash
    assert restored.payload.aggregate_context() == aggregate
    record = context.cited_record().to_json().encode("ascii")
    replayed = restored.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=record,
    )
    assert canonical_json(replayed.answer) == canonical_json(expected)
    assert replayed.record.to_json().encode("ascii") == record


@pytest.mark.parametrize("change", ["drop-limits", "drop-fraction", "limits", "fraction"])
def test_settlement_metadata_is_bound_by_external_hash_and_by_actual_replayed_answer(
    change: str,
) -> None:
    context = _capture(_settlement_policy_case())
    document = _document(context)
    payload = document["payload"]
    if change == "drop-limits":
        payload.pop("settlement_limits")
    elif change == "drop-fraction":
        payload.pop("settlement_total_loss_fraction")
    elif change == "limits":
        payload["settlement_limits"]["max_usdt_usd_basis"] = "0.03"
    else:
        payload["settlement_total_loss_fraction"] = "0.3"
    data, digest = _reseal(document)
    with pytest.raises(ValueError, match="external context reference"):
        DecisionContextV2.from_bytes(data, expected_context_hash=context.context_hash)
    forged = DecisionContextV2.from_bytes(data, expected_context_hash=digest)
    with pytest.raises(ValueError, match="complete answer"):
        forged.cited_record()
    with pytest.raises(ValueError, match="complete answer"):
        forged.replay(
            expected_context_hash=digest,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=context.cited_record().to_json().encode("ascii"),
        )


@pytest.mark.parametrize("value", [True, 0, 1, 0.4, "0", "1", "NaN", "Infinity"])
def test_stored_settlement_fraction_obeys_the_native_exact_finite_fraction_contract(
    value: object,
) -> None:
    document = _document(_capture(_settlement_policy_case()))
    document["payload"]["settlement_total_loss_fraction"] = value
    with pytest.raises(ValidationError) as failure:
        DecisionContextV2.model_validate(document)
    assert any(
        error["loc"][:2] == ("payload", "settlement_total_loss_fraction")
        for error in failure.value.errors()
    )


def test_stored_settlement_limits_keep_the_existing_strict_typed_model_contract() -> None:
    document = _document(_capture(_settlement_policy_case()))
    document["payload"]["settlement_limits"]["unknown_source"] = True
    with pytest.raises(ValidationError) as failure:
        DecisionContextV2.model_validate(document)
    assert any(
        error["loc"] == ("payload", "settlement_limits", "unknown_source")
        for error in failure.value.errors()
    )
