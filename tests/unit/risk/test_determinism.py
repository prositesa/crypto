"""R10 determinism (P4 plan R10 D1-D4 and D6, run on arm64 by R14): one decision, one byte string.

The golden is an explicit MANUAL entry (no brain authority, so an authority gate on AI or LAB
origins cannot move it) for 25 percent of a fresh 10,000 USD virtual account in BTCUSDT, beside a
held ETHUSDT and XRPUSDT long of different sizes, two undispatched own reservations, a USDT and a
USDC pool, an asymmetric correlation matrix with one two-coin cluster and different stress moves
per coin and side. The stress cap clips it, so the pinned bytes carry a binding constraint. Its
complete answer, its legacy RiskCheckRecord (at the literal chain coordinates below) and every
hash they name are pinned by SHA-256 literals computed once on x86_64 (CPython 3.14, 2026-10-22);
under ``linux_gate.py arm64`` (R14, H2) the same literals are the cross-architecture comparison.
No expected value is produced by the code under test in the assertion that checks it: the record
body hash and the verdict hash are also recomputed with the standard library's json and hashlib.

* D1: repeated evaluations, of one case and of freshly built cases, give byte-identical answers.
* D2: every set-like tuple and every mapping of the inputs, the policy and the stored derived
  object, in each of its orders (rotations for the longer ones), and seeded shuffles of all of
  them at once, give the pinned bytes, and the independent verifier accepts the pinned answer on
  each of them. The guard facts stay the authentic object and the ceiling view keeps its wire
  bytes (a mapping's insertion order is not part of them): those bytes are what the provenance
  names (R10 determinism design, guard wire boundary).
* D3: fresh interpreters with PYTHONHASHSEED 0, 1 and 4242 give the pinned bytes. They run
  without ``-I`` on purpose: ``-I`` implies ``-E``, which discards PYTHONHASHSEED. They are kept
  apart by ``-s -P -B`` and an environment whose only PYTHON* entries are the seed and the source
  path; the host clock, the uuid and random generators and os.urandom raise in them.
* D4: a hostile global decimal context changes no pinned byte.
"""

import hashlib
import json
import os
import random
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import ROUND_UP, Context, Decimal, getcontext, localcontext
from itertools import permutations
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_pool, make_position, make_reservation
from tests.unit.risk.support import ULID_B, ULID_C
from trader_domain import risk_evaluate
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import encode
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_intent import IntentOrigin
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, canonical_json
from trader_domain.risk_verdict import VerdictDecision, check_record
from trader_domain.risk_verify import verify_approval

D = Decimal
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
EVALUATION_UTC_NS: Final = 1_791_619_201_000_000_000
RECORD_UTC_NS: Final = 1_791_619_201_000_000_456
PREVIOUS_HASH: Final = "0123456789abcdef" * 4
ENGINE_VERSION: Final = "p4-r10"
STRESS_MOVES: Final = MappingProxyType(
    {
        ("BTC", LONG): D(".30"),
        ("BTC", SHORT): D(".32"),
        ("ETH", LONG): D(".28"),
        ("ETH", SHORT): D(".35"),
        ("XRP", LONG): D(".40"),
        ("XRP", SHORT): D(".38"),
    }
)
RHO: Final = MappingProxyType(
    {("BTC", "ETH"): D(".8"), ("BTC", "XRP"): D(".1"), ("ETH", "XRP"): D(".3")}
)
CLUSTERS: Final = (("BTC", "ETH"), ("XRP",))
"""BTC and ETH at rho .8 are one cluster at the registry's cluster_rho .60; XRP is alone."""

GOLDEN: Final = MappingProxyType(
    {
        "answer": "02058141aa516ec8c5e5d41462f7c8b0431c5f01b75bc2d2e1ce7ee2889a0a21",
        "record": "6b909b273c5ce1bb009b7fb0ff4b6fcbff1d6b58aec866a0fcff82efa3813fce",
        "verdict_hash": "e6bde2726ff0afc4dca14839124bb10de7fea80e18b99e2a02b4e8266f5f7542",
        "approval_hash": "9286b47a9d5c30e76085d6ce1eae116de419bb1d66489cafea9be17c56d7b820",
        "record_hash": "9be49f9c5f9e9b078bf11cb6ca62497e7ba74e12b356ddea35fec53e9fb7c6cb",
        "inputs_hash": "a5f0fb006d4f729646ad8d954ae7cf1a1890eab889414e00947c42d0f281d071",
        "policy_hash": "f2b1334d21c2403c7c183bf3a37e7bed747fe44021f7c9819c3030c1acfe49e3",
        "derived_hash": "bef9d9fd704aee3e8bf5343b9ad4254c02a7f2b9c72617782524411164ef0870",
    }
)
"""SHA-256 of the canonical GateAnswer text and of the record text, then the hashes they name."""

_TEXTS: Final = ("answer", "record")


def golden_case() -> FamilyCase:
    """The pinned decision's six inputs, built only from explicit literals and support builders."""
    btc, eth, xrp = (
        family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in ("BTC", "ETH", "XRP")
    )
    held = tuple(
        make_position(
            symbol=spec.symbol,
            quantity=quantity,
            entry_price=D(100),
            stop_price=D(99),
            isolated_wallet=quantity * 100,
            leverage=1,
            liquidation_price=D(60),
            trade_ref=f"trd_{identity}",
        )
        for spec, quantity, identity in ((eth, D(".1"), ULID_B), (xrp, D(".05"), ULID_C))
    )
    intent, inputs, limits, state, derived, policy = family_case(
        btc,
        price=D(100),
        notional=D(2500),
        extra_specs=(eth, xrp),
        prices={"ETH": D(100), "XRP": D(100)},
        pools=(
            make_pool(wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)),
            make_pool(
                asset="USDC",
                wallet_balance=D(1000),
                margin_balance=D(1000),
                available_balance=D(1000),
            ),
        ),
        positions=held,
    )
    reservations = tuple(
        make_reservation(
            reservation_id=f"res_{identity}",
            intent_id=f"ti_{identity}",
            symbol=spec.symbol,
            quantity=quantity,
            entry_price=D(100),
            stop_price=D(99),
            margin=quantity * 100,
            trade_ref=None,
            dispatched=False,
        )
        for spec, quantity, identity in ((eth, D(".002"), ULID_B), (xrp, D(".001"), ULID_C))
    )
    inputs = inputs.model_copy(update={"reservations": reservations}).canonical_snapshot()
    model = derived.cvar_model
    derived = replace(
        derived,
        cvar_model=replace(model, matrix=replace(model.matrix, values=RHO)),
        stress_moves=STRESS_MOVES,
    )
    terms = replace(policy.book_terms, stress_moves=STRESS_MOVES, clusters=CLUSTERS)
    return intent, inputs, limits, state, derived, replace(policy, book_terms=terms)


def fingerprint(case: FamilyCase, answer: GateAnswer) -> dict[str, str]:
    """The complete answer and record texts with every hash they name (the compared bytes)."""
    verdict, approval = answer.verdict, answer.approval
    assert approval is not None
    assert verdict.policy_hash is not None
    assert verdict.derived_hash is not None
    approval.verify()
    record = check_record(case[0], answer.verdict, prev_hash=PREVIOUS_HASH, at_utc_ns=RECORD_UTC_NS)
    record.verify()
    return {
        "answer": canonical_json(answer),
        "record": record.to_json(),
        "verdict_hash": verdict.verdict_hash,
        "approval_hash": approval.approval_hash,
        "record_hash": record.record_hash,
        "inputs_hash": verdict.inputs_hash,
        "policy_hash": verdict.policy_hash,
        "derived_hash": verdict.derived_hash,
    }


def digests(texts: dict[str, str]) -> dict[str, str]:
    """``fingerprint`` with its two texts replaced by their SHA-256 (the shape of ``GOLDEN``)."""
    return {
        name: hashlib.sha256(value.encode("ascii")).hexdigest() if name in _TEXTS else value
        for name, value in texts.items()
    }


def _stdlib_sha256(value: object) -> str:
    """SHA-256 of sorted-key compact ASCII JSON written by the standard library, not the engine."""
    text = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def test_the_golden_answer_and_record_match_every_pinned_sha256() -> None:
    case = golden_case()
    intent, inputs, _, _, _, policy = case
    assert intent.origin is IntentOrigin.MANUAL
    assert intent.authority_kind is None
    assert inputs.now_utc_ns == EVALUATION_UTC_NS
    assert policy.engine_version == ENGINE_VERSION
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert answer.verdict.reason_codes == (RiskCode.SIZE_CLIPPED, RiskCode.LIMIT_STRESS_LOSS)
    assert answer.verdict.binding_constraint is RiskCode.LIMIT_STRESS_LOSS
    assert verify_approval(*case, answer)
    texts = fingerprint(case, answer)
    assert digests(texts) == GOLDEN
    body = json.loads(texts["record"])
    assert body.pop("record_hash") == GOLDEN["record_hash"]
    assert body["prev_hash"] == PREVIOUS_HASH
    assert body["at_utc_ns"] == RECORD_UTC_NS
    assert _stdlib_sha256(body) == GOLDEN["record_hash"]
    assert _stdlib_sha256(body["verdict"]) == GOLDEN["verdict_hash"]
    assert body["verdict"]["inputs_hash"] == GOLDEN["inputs_hash"]
    assert body["verdict"]["policy_hash"] == GOLDEN["policy_hash"]
    assert body["verdict"]["derived_hash"] == GOLDEN["derived_hash"]
    assert json.loads(texts["answer"])["approval"]["approval_hash"] == GOLDEN["approval_hash"]


def test_repeated_evaluations_of_one_case_and_of_fresh_cases_give_identical_bytes() -> None:
    case = golden_case()
    first = fingerprint(case, evaluate(*case))
    assert all(fingerprint(case, evaluate(*case)) == first for _ in range(3))
    for _ in range(3):
        fresh = golden_case()
        assert fingerprint(fresh, evaluate(*fresh)) == first
    assert digests(first) == GOLDEN


def test_the_compared_bytes_follow_the_inputs_and_the_chain_coordinates() -> None:
    # The equalities of this file are not vacuous: one changed reservation changes the inputs
    # hash, the verdict and the record; the chain coordinates change the record alone.
    case = golden_case()
    answer = evaluate(*case)
    rows = case[1].reservations
    larger = rows[0].model_copy(update={"quantity": D(".003"), "margin": D(".3")})
    changed_inputs = case[1].model_copy(update={"reservations": (larger, *rows[1:])})
    changed = (case[0], changed_inputs, *case[2:])
    moved = digests(fingerprint(changed, evaluate(*changed)))
    for name in ("answer", "record", "verdict_hash", "approval_hash", "record_hash", "inputs_hash"):
        assert moved[name] != GOLDEN[name], name
    assert moved["policy_hash"] == GOLDEN["policy_hash"]
    assert moved["derived_hash"] == GOLDEN["derived_hash"]
    later = check_record(
        case[0], answer.verdict, prev_hash=PREVIOUS_HASH, at_utc_ns=RECORD_UTC_NS + 1
    )
    genesis = check_record(case[0], answer.verdict, prev_hash=GENESIS_HASH, at_utc_ns=RECORD_UTC_NS)
    hashes = {later.record_hash, genesis.record_hash, GOLDEN["record_hash"]}
    assert len(hashes) == 3
    assert later.verdict == genesis.verdict
    assert _stdlib_sha256(later.verdict) == GOLDEN["verdict_hash"]


# --- D2: orders ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Slot:
    """One set-like tuple or mapping of the case: its rows, and the case rebuilt with new rows."""

    rows: Callable[[FamilyCase], tuple[Any, ...]]
    put: Callable[[FamilyCase, tuple[Any, ...]], FamilyCase]


def _inputs_slot(name: str) -> _Slot:
    def put(case: FamilyCase, rows: tuple[Any, ...]) -> FamilyCase:
        return (case[0], case[1].model_copy(update={name: rows}), *case[2:])

    return _Slot(lambda case: tuple(getattr(case[1], name)), put)


def _account_slot(name: str) -> _Slot:
    def put(case: FamilyCase, rows: tuple[Any, ...]) -> FamilyCase:
        (account,) = case[1].accounts
        account = account.model_copy(update={name: rows})
        return (case[0], case[1].model_copy(update={"accounts": (account,)}), *case[2:])

    return _Slot(lambda case: tuple(getattr(case[1].accounts[0], name)), put)


def _with_policy(case: FamilyCase, **changes: Any) -> FamilyCase:
    return (*case[:5], replace(case[5], **changes))


def _with_terms(case: FamilyCase, **changes: Any) -> FamilyCase:
    return _with_policy(case, book_terms=replace(case[5].book_terms, **changes))


def _with_derived(case: FamilyCase, **changes: Any) -> FamilyCase:
    return (*case[:4], replace(case[4], **changes), case[5])


def _with_model(case: FamilyCase, **changes: Any) -> FamilyCase:
    return _with_derived(case, cvar_model=replace(case[4].cvar_model, **changes))


def _ceiling_slot(name: str) -> _Slot:
    def rows(case: FamilyCase) -> tuple[Any, ...]:
        assert case[5].ceiling is not None
        return tuple(getattr(case[5].ceiling, name).items())

    def put(case: FamilyCase, items: tuple[Any, ...]) -> FamilyCase:
        assert case[5].ceiling is not None
        changes: dict[str, Any] = {name: dict(items)}
        return _with_policy(case, ceiling=replace(case[5].ceiling, **changes))

    return _Slot(rows, put)


def _cluster_members(case: FamilyCase) -> tuple[Any, ...]:
    return next(group for group in case[5].book_terms.clusters if len(group) > 1)


def _put_cluster_members(case: FamilyCase, members: tuple[Any, ...]) -> FamilyCase:
    groups = case[5].book_terms.clusters
    return _with_terms(
        case, clusters=tuple(members if set(group) == set(members) else group for group in groups)
    )


SLOTS: Final = MappingProxyType(
    {
        **{
            name: _inputs_slot(name)
            for name in (
                "instruments",
                "markets",
                "fees",
                "brackets",
                "coin_mappings",
                "reservations",
            )
        },
        "pools": _account_slot("pools"),
        "positions": _account_slot("positions"),
        "funding": _Slot(
            lambda case: case[5].funding, lambda case, rows: _with_policy(case, funding=rows)
        ),
        "terms.stress_moves": _Slot(
            lambda case: tuple(case[5].book_terms.stress_moves.items()),
            lambda case, rows: _with_terms(case, stress_moves=dict(rows)),
        ),
        "terms.clusters": _Slot(
            lambda case: case[5].book_terms.clusters,
            lambda case, rows: _with_terms(case, clusters=rows),
        ),
        "terms.cluster_members": _Slot(_cluster_members, _put_cluster_members),
        **{
            f"ceiling.{name}": _ceiling_slot(name) for name in ("values", "max_slippage_bps", "f_v")
        },
        "derived.instruments": _Slot(
            lambda case: case[4].instruments,
            lambda case, rows: _with_derived(case, instruments=rows),
        ),
        "derived.stress_moves": _Slot(
            lambda case: tuple(case[4].stress_moves.items()),
            lambda case, rows: _with_derived(case, stress_moves=dict(rows)),
        ),
        "matrix.values": _Slot(
            lambda case: tuple(case[4].cvar_model.matrix.values.items()),
            lambda case, rows: _with_model(
                case, matrix=replace(case[4].cvar_model.matrix, values=dict(rows))
            ),
        ),
        "matrix.groups": _Slot(
            lambda case: tuple(case[4].cvar_model.matrix.groups.items()),
            lambda case, rows: _with_model(
                case, matrix=replace(case[4].cvar_model.matrix, groups=dict(rows))
            ),
        ),
        "scenarios.sigmas": _Slot(
            lambda case: tuple(case[4].cvar_model.scenarios.sigmas.items()),
            lambda case, rows: _with_model(
                case, scenarios=replace(case[4].cvar_model.scenarios, sigmas=dict(rows))
            ),
        ),
    }
)
"""Every set-like tuple and mapping of the golden; not the guard facts nor an ordered series."""

_ALL_ORDERS_UP_TO: Final = 4


def _orders(size: int) -> list[tuple[int, ...]]:
    """Every order but the given one; for longer rows each rotation, forwards and backwards."""
    identity = tuple(range(size))
    if size <= _ALL_ORDERS_UP_TO:
        candidates = list(permutations(identity))
    else:
        rotations = [identity[shift:] + identity[:shift] for shift in range(size)]
        candidates = rotations + [tuple(reversed(order)) for order in rotations]
    return [order for order in dict.fromkeys(candidates) if order != identity]


def _ceiling_bytes(case: FamilyCase) -> bytes:
    assert case[5].ceiling is not None
    return encode(case[5].ceiling)


@pytest.mark.parametrize("name", list(SLOTS))
def test_every_order_of_each_set_like_tuple_and_mapping_gives_the_pinned_bytes(name: str) -> None:
    case = golden_case()
    golden = evaluate(*case)
    slot = SLOTS[name]
    rows = slot.rows(case)
    orders = _orders(len(rows))
    assert orders, f"{name} has a single row; its order cannot be tested"
    for order in orders:
        reordered = slot.put(case, tuple(rows[index] for index in order))
        assert slot.rows(reordered) != rows
        assert reordered[5].guard is case[5].guard
        assert _ceiling_bytes(reordered) == _ceiling_bytes(case)
        assert digests(fingerprint(reordered, evaluate(*reordered))) == GOLDEN, order
        assert verify_approval(*reordered, golden), order


@pytest.mark.parametrize("seed", range(8))
def test_seeded_shuffles_of_every_tuple_and_mapping_at_once_give_the_pinned_bytes(
    seed: int,
) -> None:
    case = golden_case()
    golden = evaluate(*case)
    shuffler = random.Random(seed)  # noqa: S311 - a reproducible test order, not a secret
    shuffled = case
    for slot in SLOTS.values():
        rows = list(slot.rows(shuffled))
        shuffler.shuffle(rows)
        shuffled = slot.put(shuffled, tuple(rows))
    assert (
        sum(SLOTS[name].rows(shuffled) != SLOTS[name].rows(case) for name in SLOTS)
        >= len(SLOTS) // 2
    )
    assert shuffled[5].guard is case[5].guard
    assert _ceiling_bytes(shuffled) == _ceiling_bytes(case)
    assert digests(fingerprint(shuffled, evaluate(*shuffled))) == GOLDEN
    assert verify_approval(*shuffled, golden)


# --- D3: hash seeds -----------------------------------------------------------------------------

_SEEDS: Final = ("0", "1", "4242")
_CHILD: Final = """
import json, os, random, sys, time, uuid
from tests.unit.risk import test_determinism as golden
from trader_domain import risk_evaluate
def bomb(*args, **kwargs):
    raise AssertionError("the decision read a host clock, an id or a random source")
for owner, names in (
    (time, ("time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns")),
    (uuid, ("uuid1", "uuid4")),
    (random, ("random", "getrandbits", "randbytes", "randrange", "randint", "choice", "shuffle")),
    (os, ("urandom",)),
):
    for name in names:
        setattr(owner, name, bomb)
case = golden.golden_case()
print(json.dumps({
    "seed": os.environ["PYTHONHASHSEED"],
    "randomized": sys.flags.hash_randomization,
    "str_hash": hash("determinism"),
    "module": risk_evaluate.__file__,
    "fingerprint": golden.fingerprint(case, risk_evaluate.evaluate(*case)),
}))
"""
# The children import the very sources this process imported, whatever is installed.
_SOURCE_ROOT: Final = Path(risk_evaluate.__file__).resolve().parents[1]


def _child(seed: str) -> dict[str, Any]:
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("PYTHON")
    }
    environment["PYTHONHASHSEED"] = seed
    environment["PYTHONPATH"] = os.pathsep.join((str(_SOURCE_ROOT), str(PROJECT_ROOT)))
    done = subprocess.run(
        [sys.executable, "-s", "-P", "-B", "-c", _CHILD],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr
    result: dict[str, Any] = json.loads(done.stdout)
    return result


def test_fresh_interpreters_with_three_hash_seeds_give_the_pinned_bytes() -> None:
    case = golden_case()
    expected = fingerprint(case, evaluate(*case))
    assert digests(expected) == GOLDEN
    children = [_child(seed) for seed in _SEEDS]
    for seed, child in zip(_SEEDS, children, strict=True):
        assert child["seed"] == seed
        assert child["randomized"] == (0 if seed == "0" else 1)
        assert Path(child["module"]).resolve() == Path(risk_evaluate.__file__).resolve()
        assert child["fingerprint"] == expected, seed
    # The seeds really differed: one string hashed three ways.
    assert len({child["str_hash"] for child in children}) == len(_SEEDS)


# --- D4: the ambient decimal context ------------------------------------------------------------


def test_a_hostile_global_decimal_context_changes_no_pinned_byte() -> None:
    ambient = str(getcontext())
    with localcontext(Context(prec=6, rounding=ROUND_UP, Emin=-9, Emax=9)):
        case = golden_case()
        observed = digests(fingerprint(case, evaluate(*case)))
    assert str(getcontext()) == ambient
    assert observed == GOLDEN
