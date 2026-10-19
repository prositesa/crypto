"""One bounded, modeled sequential cash-admission observation; no product changes.

Default is prepare-only. Root reviews before --execute. No async, network,
installation, router, Git, filesystem source writes or live account access.
"""

import argparse
import dataclasses
import datetime
import enum
import hashlib
import importlib
import json
import platform
import sys
import time
import traceback
import uuid
from collections.abc import Mapping
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = Path(__file__).with_suffix(".json")
RELEASE = "d" * 64  # Explicit synthetic fixture reference; no runtime-release authority.
# The only sweep: two controlled available balances, one fixed requested notional.
# These are modeled source facts, not policy values/defaults or exchange observations.
BALANCES = ("750", "1000.5")
REQUESTED_NOTIONAL = "500"
PRICE = "100"
EXPECTED = {
    "src/trader/risk/memory_store.py": "5e4913a826765000510d12e9e718f00abbec0522c25a8a17721e4f8422a31ecd",
    "src/trader/risk/reservations.py": "f5e121d46441c366fc2c3e0e623f6af8e1270588a670e1a3ef931e6452e67f9a",
    "src/trader_domain/risk_inputs.py": "0b5e2830522bff71186a935764773d39ad2736218f3c3e885d69a40066284bcb",
    "src/trader_domain/risk_evaluate.py": "147c1a539c2f4165104c25d96ac6e6bcce0f6e4b5f3a18daf89b2054ec827152",
    "src/trader_domain/risk_verify.py": "0bfd20fb918451efac9dc89e7190622a3bec336ccda9821a3a6b323ca88ea660",
    "src/trader_domain/risk_book.py": "b4979e7b03bfea4e894bfbe20ba825fe7d6da439f23a66c0d70c3614bc31e05e",
    "src/trader_domain/risk_money.py": "566c2a0559d8a98b383cf0ae3e8da2726c2af0e366ed9aa19afefe799109a832",
    "src/trader_domain/risk_replay.py": "fb496bfbc313c974688423b8afdc549e0cecf544774e5ac11f0674c1989fad04",
    "src/trader_domain/risk_reservations.py": "5b07b3329da386d06b1b67a28ef7899b40067561cb725de66c5acd24241bcc6f",
    "tests/unit/risk/family_support.py": "5d23f195dc3ac562d9c03fb2684b6a851982553b418ffaa6565763a8fe76dc46",
    "tests/unit/risk/input_support.py": "75a9f859ae62d2bc36c042dc88927995a718c2730fa61eb9dcf21a9f46842aea",
}


def pins():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in EXPECTED}


def jsonable(value):
    if isinstance(value, bytes):
        return {"bytes_hex": value.hex()}
    if isinstance(value, Fraction):
        return {"numerator": value.numerator, "denominator": value.denominator}
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, enum.Enum):
        return value.value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if dataclasses.is_dataclass(value):
        return {field.name: jsonable(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [jsonable(item) for item in value]
    return value


def ceil8(value):
    """Independent exact money ceiling, never Decimal division/context arithmetic."""
    scaled = value * 100_000_000
    return Fraction(-(-scaled.numerator // scaled.denominator), 100_000_000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({"prepared_only": True, "balances": BALANCES, "requested_notional": REQUESTED_NOTIONAL}))
        return 0
    if ROOT.as_posix().casefold() != "c:/users/nsdaa/crypto":
        raise RuntimeError("only the reviewed canonical checkout is allowed")
    if OUTPUT.exists():
        raise RuntimeError("one execution only: refusing to overwrite existing receipt")
    before = pins()
    record = {
        "schema": "bounded-sequential-cash-observation-v1",
        "start_utc": datetime.datetime.now(datetime.UTC).isoformat(),
        "argv": sys.argv,
        "python": sys.version,
        "executable": sys.executable,
        "platform": platform.platform(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "expected_sources": EXPECTED,
        "before": before,
        "modeled_source_facts": {"balances": BALANCES, "requested_notional": REQUESTED_NOTIONAL, "price": PRICE},
        "scope": "PAPER own virtual account only, no execution/exchange underfund claim; two arms are one fixed sweep",
        "arms": [],
    }
    start = time.monotonic()
    status = 1
    try:
        if before != EXPECTED:
            raise RuntimeError("source pin mismatch; no diagnostic evaluation allowed")
        # An absent private cache prefix plus no-write forces fresh project source
        # compilation rather than reading a prior project's cached bytecode.
        private_cache = OUTPUT.parent / ("cash-joint-pycache-" + uuid.uuid4().hex)
        if private_cache.exists():
            raise RuntimeError("private cache collision")
        sys.pycache_prefix = str(private_cache)
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(ROOT))
        from dataclasses import replace

        from tests.unit.risk.family_support import family_case, family_spec
        from tests.unit.risk.input_support import make_fees, make_pool
        from trader.risk.memory_store import (
            Committed, ContextBinding, EvaluationRequest, MemoryRiskRepository, PreparedDecision,
        )
        from trader.risk.reservations import reservation_spec_from_context
        from trader_domain.contract_family import ContractFamily, QuantityUnit
        from trader_domain.exchange_models import PositionDirection
        from trader_domain.risk_evaluate import evaluate
        from trader_domain.risk_inputs import RiskInputs
        from trader_domain.risk_intent import RiskBook, TradeIntent
        from trader_domain.risk_records import plain_object
        from trader_domain.risk_replay import DecisionContextV2
        from trader_domain.risk_reservations import empty_ledger, reservation_views, reserve
        from trader_domain.risk_verify import verify_approval

        module_names = (
            "trader.risk.memory_store", "trader.risk.reservations", "trader_domain.risk_evaluate",
            "trader_domain.risk_verify", "trader_domain.risk_inputs", "trader_domain.risk_book",
            "trader_domain.risk_money", "trader_domain.risk_replay", "trader_domain.risk_reservations",
        )
        record["runtime_modules"] = {}
        for name in module_names:
            module = importlib.import_module(name)
            path = Path(module.__file__).resolve()
            relative = path.relative_to(ROOT).as_posix()
            if relative not in EXPECTED or hashlib.sha256(path.read_bytes()).hexdigest() != EXPECTED[relative]:
                raise RuntimeError("unexpected imported source: " + name)
            record["runtime_modules"][name] = {"path": str(path), "sha256": EXPECTED[relative], "cached": module.__cached__}
        record["private_fresh_cache_prefix"] = str(private_cache)
        record["bytecode_writes_disabled"] = sys.dont_write_bytecode

        def make_case(available, coin, identity):
            other = "ETH" if coin == "BTC" else "BTC"
            spec = family_spec(coin, ContractFamily.CRYPTO_PERPETUAL)
            extra = family_spec(other, ContractFamily.CRYPTO_PERPETUAL)
            pool = make_pool(available_balance=Decimal(available))
            assert Decimal(0) < pool.available_balance <= pool.wallet_balance == Decimal(10_000)
            case = family_case(
                spec, price=Decimal(PRICE), notional=Decimal(REQUESTED_NOTIONAL),
                extra_specs=(extra,), prices={other: Decimal(PRICE)}, pools=(pool,),
            )
            # Existing nonzero same-key fee fixture, not a selected new product fee.
            fees = tuple(make_fees(item.symbol, item.venue) for item in case[1].instruments)
            assert len(fees) == 2 and all(item.taker_rate > 0 for item in fees)
            inputs = RiskInputs.model_validate(plain_object(case[1].model_copy(update={"fees": fees}))).canonical_snapshot()
            intent = TradeIntent.model_validate({
                **plain_object(case[0]), "strategy_version_id": f"brk_vol@v1.2#{identity:08x}",
            })
            # Guard's own exchange account remains flat; first local reservation
            # is undispatched and is charged explicitly by core on recollection.
            assert not inputs.accounts[0].positions and not inputs.accounts[0].working_entries
            assert case[5].guard is not None and case[5].guard.open_count == 0
            return intent, inputs, case[2], case[3], case[4], replace(case[5], reservation_id=f"cash-probe-{identity}")

        def oracle(case, answer, spec):
            a = answer.approval
            if a is None:
                return None
            instrument = case[1].instrument(a.key)
            market = case[1].market(a.key)
            fees = case[1].fee_rates(a.key)
            assert instrument is not None and market is not None and market.mark is not None and fees is not None
            # Narrow exact oracle, deliberately not pretending to cover another
            # family/side/kind or a missing venue cost row.
            assert instrument.quantity_unit is QuantityUnit.BASE
            assert instrument.margin_model.value == "BINANCE_USDM"
            assert case[0].order_kind.value == "LIMIT" and a.side.value == "BUY"
            assert a.margin_asset == "USDT" and spec.original.direction is PositionDirection.LONG
            q, price, mark, fee = Fraction(a.quantity), Fraction(a.entry_price), Fraction(market.mark.mark_price), max(Fraction(fees.taker_rate), Fraction(0))
            loss = max(Fraction(0), price - mark)
            unit = ceil8(ceil8(price + loss) + fee * price)
            e = q * unit
            v = ceil8(q * price + q * loss) + fee * q * price
            m = ceil8(q * price / a.target_leverage)
            selected = ceil8(q * price / a.target_leverage + q * loss) + fee * q * price
            assert Fraction(spec.original.margin) == m
            return {"q": q, "P": price, "mark": mark, "fee": fee, "selected_leverage": a.target_leverage,
                    "native_initial_margin_M": m, "E_leverage1_admission_budget": e,
                    "V_independent_admission_budget": v, "selected_leverage_modeled_cost_plus_fee": selected}

        def prepare(repo, case):
            snapshot = repo.read(case[0].book)
            assert snapshot is not None
            projection = reservation_views(snapshot.ledger)
            assert not projection.blocks_new_increases
            inputs = RiskInputs.model_validate(plain_object(case[1].model_copy(update={"reservations": projection.views}))).canonical_snapshot()
            state = next(s for s in snapshot.states if s.scope == case[3].scope)
            current = case[0], inputs, case[2], state, case[4], case[5]
            answer = evaluate(*current)
            observation = {"before_snapshot": jsonable(snapshot), "full_answer": jsonable(answer),
                           "included_reservations": jsonable(inputs.reservations)}
            context = DecisionContextV2.capture(
                *current, original_ceiling=current[5].ceiling, original_guard=current[5].guard,
                expected_answer=answer, release_sha256=RELEASE,
                record_prev_hash=snapshot.stamp.audit_head, record_at_utc_ns=inputs.now_utc_ns,
            )
            final = context.cited_record()
            observation.update({"canonical_context": context.to_bytes().decode("ascii"),
                                "context_hash": context.context_hash, "canonical_record": final.to_json()})
            if answer.approval is None:
                observation["independent_verified"] = False
                return None, observation, current
            assert verify_approval(*current, answer), "actual independent verifier refused"
            spec = reservation_spec_from_context(context.to_bytes(), expected_context_hash=context.context_hash,
                expected_release_sha256=RELEASE, expected_record_bytes=final.to_json().encode("ascii"))
            proposed = reserve(snapshot.ledger, spec).ledger
            unit = PreparedDecision(EvaluationRequest(current[0]), snapshot.stamp, answer, (), (final,),
                ContextBinding(context.to_bytes(), context.context_hash, RELEASE, final.record_hash), spec, proposed)
            observation.update({"independent_verified": True, "full_produced_spec": jsonable(spec),
                                "oracle": jsonable(oracle(current, answer, spec))})
            return unit, observation, current

        for arm_index, available in enumerate(BALANCES):
            arm = {"available_source_fact": available, "wallet_source_fact": "10000", "modeled_data": True}
            record["arms"].append(arm)
            try:
                first = make_case(available, "BTC", 2 * arm_index + 1)
                second = make_case(available, "ETH", 2 * arm_index + 2)
                assert first[0].intent_id != second[0].intent_id
                repo = MemoryRiskRepository(states=(first[3],), ledgers=(empty_ledger(RiskBook.PAPER),))
                one, obs1, actual1 = prepare(repo, first)
                arm["first"] = obs1
                if one is None:
                    arm["conclusion"] = "unproven: actual first entry refused"
                    continue
                committed = repo.commit(one)
                assert isinstance(committed, Committed) and not committed.duplicate
                arm["first_atomic_commit"] = jsonable(committed)
                retained = reservation_views(repo.read(RiskBook.PAPER).ledger).views
                assert len(retained) == 1 and retained[0] == one.reservation_spec.original
                two, obs2, actual2 = prepare(repo, second)
                arm["second_recollected"] = obs2
                assert len(actual2[1].reservations) == 1 and actual2[1].reservations[0] == one.reservation_spec.original
                assert {row.key for row in actual2[1].instruments} == {row.key for row in actual1[1].instruments}
                assert {row.key for row in actual2[1].markets} == {row.key for row in actual1[1].markets}
                if two is None:
                    arm["conclusion"] = "unproven: actual second entry refused"
                    continue
                assert one.reservation_spec.original.reservation_id != two.reservation_spec.original.reservation_id
                x, y = oracle(actual1, one.answer, one.reservation_spec), oracle(actual2, two.answer, two.reservation_spec)
                a = Fraction(Decimal(available))
                summed_e = x["E_leverage1_admission_budget"] + y["E_leverage1_admission_budget"]
                summed_v = x["V_independent_admission_budget"] + y["V_independent_admission_budget"]
                selected = x["selected_leverage_modeled_cost_plus_fee"] + y["selected_leverage_modeled_cost_plus_fee"]
                legacy_charge = x["native_initial_margin_M"] + max(y["E_leverage1_admission_budget"], y["V_independent_admission_budget"])
                arm["joint_oracle"] = jsonable({"available": a, "sum_E_leverage1": summed_e,
                    "sum_V": summed_v, "sum_selected_leverage_modeled_cost": selected,
                    "first_IM_plus_second_required": legacy_charge,
                    "both_individually_affordable": max(x["E_leverage1_admission_budget"], x["V_independent_admission_budget"], y["E_leverage1_admission_budget"], y["V_independent_admission_budget"]) <= a,
                    "legacy_pending_IM_budget_fits": legacy_charge <= a,
                    "sequential_admission_budget_gap": max(summed_e, summed_v) > a and legacy_charge <= a,
                    "selected_leverage_model_sum_exceeds": selected > a})
                second_commit = repo.commit(two)
                assert isinstance(second_commit, Committed) and not second_commit.duplicate
                arm["second_atomic_commit"] = jsonable(second_commit)
                arm["conclusion"] = "complete modeled observation; inspect exact budget inequalities, no actual exchange claim"
                arm["complete"] = True
            except Exception:
                arm["complete"] = False
                arm["failure"] = traceback.format_exc()
        status = 0 if all(arm.get("complete") for arm in record["arms"]) else 1
    except Exception:
        record["failure"] = traceback.format_exc()
    finally:
        record["after"] = pins()
        record["sources_unchanged"] = record["after"] == before == EXPECTED
        record["elapsed_s"] = time.monotonic() - start
        record["end_utc"] = datetime.datetime.now(datetime.UTC).isoformat()
        record["complete"] = status == 0 and record["sources_unchanged"]
        record["limitations"] = ["modeled controlled available_balance, not a captured exchange balance",
            "no orders sent or fees actually paid; exchange underfunding not inferred",
            "PAPER Binance linear LIMIT LONG only; no inverse/Bybit/OKX/short/MARKET generalization",
            "memory repository is ephemeral, not durable or complete R11 admission/dispatch authority",
            "one two-balance sweep only; no policy/gates/limits changed"]
        payload = json.dumps(record, indent=2, default=jsonable)
        if len(payload.encode("utf-8")) > 10 * 1024 * 1024:
            raise RuntimeError("bounded diagnostic receipt unexpectedly exceeds10MiB")
        with OUTPUT.open("xb") as stream:
            stream.write(payload.encode("utf-8"))
        print(json.dumps({"receipt": str(OUTPUT), "complete": record["complete"], "sources_unchanged": record["sources_unchanged"],
            "arms": [{"available": a["available_source_fact"], "complete": a.get("complete", False), "joint_oracle": a.get("joint_oracle"), "failure": a.get("failure")} for a in record["arms"]]}, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
