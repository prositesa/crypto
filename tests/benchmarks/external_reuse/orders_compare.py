"""Offline, installed-package order model comparison. Run only on Linux.

This measures typed event translation plus actual order-model application. It is
not an exchange connector, a second OMS, a financial risk engine or a deployment.
Unknown, unsupported and missing packages never become comparative winners.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import tempfile
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).with_name("orders") / "scenarios.json"
NS = 1_000_000_000


class Unsupported(Exception):
    """A comparison boundary has no implemented equivalent in this driver."""


def decimal_text(value: Any) -> str:
    method = getattr(value, "as_decimal", None)
    return str(method() if callable(method) else Decimal(str(value)))


class NativeReducer:
    boundary = "native pure OrderRecord/apply_evidence; no Store, fee ledger or sender"
    distribution = "trader-desktop"

    def __init__(self, fixture: dict[str, Any]) -> None:
        from tests.unit.execution import oms_normal_inputs as inputs
        from trader_domain import exec_machine as machine

        self.inputs, self.machine, self.fixture = inputs, machine, fixture
        self.order = inputs.order(None, quantity=Decimal(fixture["quantity"]),
                                  client_id=fixture["client_id"])

    def step(self, event: dict[str, Any], index: int) -> None:
        m, kind = self.machine, event["kind"]
        observed = 12 * NS + index * 1_000_000
        if kind in {"create", "submit", "cancel_request", "unknown"}:
            action = {"create": m.LocalAction.TX1_COMMITTED,
                      "submit": m.LocalAction.TX2_COMMITTED,
                      "cancel_request": m.LocalAction.CANCEL_SENT,
                      "unknown": m.LocalAction.RESTART_UNRESOLVED}[kind]
            evidence = m.LocalEvidence(action, observed,
                                       1000 if kind == "submit" else None,
                                       observed + NS if kind == "submit" else None)
        elif kind == "checkpoint":
            from trader.store.repos.order_machine import decode_order, order_json

            self.order = decode_order(order_json(self.order))
            return
        else:
            from trader_domain.exchange_models import OrderStatus

            status = {"ack": "NEW", "cancel_ack": "CANCELED"}.get(kind,
                            event.get("status", "UNKNOWN"))
            evidence = self.inputs.native(
                self.order, OrderStatus(status), Decimal(event["qty"]),
                source=m.EvidenceSource.STREAM, observed=observed,
                exchange_ms=event.get("exchange_ms", 1100 + index))
            if kind == "fill":
                assert evidence.event is not None
                evidence = replace(evidence, event=evidence.event.model_copy(update={
                    "last_quantity": Decimal(event["delta"]),
                    "last_price": Decimal(event["price"]),
                    "commission": Decimal(event["fee"]),
                    "commission_asset": self.fixture["fee_asset"],
                    "trade_id": event["trade_id"],
                }))
        self.order, self.effects = m.apply_evidence(self.order, evidence)

    def snapshot(self) -> dict[str, Any]:
        return {"quantity": str(self.order.cumulative_quantity),
                "client_id": self.order.client_id, "order_id": self.order.order_id,
                "raw_state": str(self.order.state), "fees": None, "trade_ids": None}

    def common_snapshot(self) -> dict[str, Any]:
        return {"quantity": str(self.order.cumulative_quantity),
                "client_id": self.order.client_id, "order_id": self.order.order_id}


class HummingbotModel:
    boundary = "installed Hummingbot InFlightOrder typed updates; not ClientOrderTracker/recorder"
    distribution = "hummingbot"

    def __init__(self, fixture: dict[str, Any]) -> None:
        from hummingbot.core.data_type import in_flight_order as model
        from hummingbot.core.data_type.common import OrderType, TradeType
        from hummingbot.core.data_type.trade_fee import AddedToCostTradeFee, TokenAmount

        self.model, self.fee_type, self.token = model, AddedToCostTradeFee, TokenAmount
        self.fixture = fixture
        self.order = model.InFlightOrder(
            client_order_id=fixture["client_id"], trading_pair="BTC-USDT",
            order_type=OrderType.LIMIT, trade_type=TradeType.BUY,
            amount=Decimal(fixture["quantity"]), creation_timestamp=0,
            price=Decimal(fixture["limit_price"]))

    def step(self, event: dict[str, Any], index: int) -> None:
        kind, model = event["kind"], self.model
        if kind in {"create", "submit"}:
            return
        if kind == "unknown":
            raise Unsupported("InFlightOrder has no native TX1/TX2 UNKNOWN evidence contract")
        if kind == "checkpoint":
            raw = json.loads(json.dumps(self.order.to_json(), allow_nan=False))
            self.order = model.InFlightOrder.from_json(raw)
            return
        if kind == "fill":
            self.order.update_with_trade_update(model.TradeUpdate(
                trade_id=event["trade_id"], client_order_id=self.fixture["client_id"],
                exchange_order_id=self.fixture["order_id"], trading_pair="BTC-USDT",
                fill_timestamp=event["exchange_ms"] / 1000,
                fill_price=Decimal(event["price"]), fill_base_amount=Decimal(event["delta"]),
                fill_quote_amount=Decimal(event["price"]) * Decimal(event["delta"]),
                fee=self.fee_type(flat_fees=[self.token(self.fixture["fee_asset"],
                                                       Decimal(event["fee"]))])))
        state = {"ack": "OPEN", "cancel_request": "PENDING_CANCEL",
                 "cancel_ack": "CANCELED"}.get(kind, event.get("status"))
        self.order.update_with_order_update(model.OrderUpdate(
            trading_pair="BTC-USDT", update_timestamp=event.get("exchange_ms", index) / 1000,
            new_state=getattr(model.OrderState, state),
            client_order_id=self.fixture["client_id"], exchange_order_id=self.fixture["order_id"]))

    def snapshot(self) -> dict[str, Any]:
        fees = sum((Decimal(str(amount.amount)) for fill in self.order.order_fills.values()
                    for amount in fill.fee.flat_fees), Decimal(0))
        return {"quantity": str(self.order.executed_amount_base),
                "client_id": self.order.client_order_id, "order_id": self.order.exchange_order_id,
                "raw_state": str(self.order.current_state), "fees": str(fees),
                "trade_ids": sorted(self.order.order_fills)}

    def common_snapshot(self) -> dict[str, Any]:
        return {"quantity": str(self.order.executed_amount_base),
                "client_id": self.order.client_order_id, "order_id": self.order.exchange_order_id}


class NautilusModel:
    boundary = "installed Nautilus Python order/event model; no LiveExecEngine/cache reconciliation"
    distribution = "nautilus_trader"

    def __init__(self, fixture: dict[str, Any]) -> None:
        from nautilus_trader.core.uuid import UUID4
        from nautilus_trader.model import currencies, enums, events, identifiers, objects
        from nautilus_trader.model.orders import LimitOrder

        self.fixture, self.enums, self.events = fixture, enums, events
        self.ids, self.obj, self.uuid, self.currency = identifiers, objects, UUID4, currencies.USDT
        self.common = {
            "trader_id": identifiers.TraderId("TRADER-001"),
            "strategy_id": identifiers.StrategyId("S-001"),
            "instrument_id": identifiers.InstrumentId.from_str("BTCUSDT.BINANCE"),
            "client_order_id": identifiers.ClientOrderId(fixture["client_id"]),
        }
        self.account = identifiers.AccountId("BINANCE-001")
        self.exchange_id = identifiers.VenueOrderId(fixture["order_id"])
        self.order = LimitOrder(
            **self.common, order_side=enums.OrderSide.BUY,
            quantity=objects.Quantity.from_str(fixture["quantity"]),
            price=objects.Price.from_str(fixture["limit_price"]),
            init_id=UUID4(), ts_init=0, time_in_force=enums.TimeInForce.GTC)

    def step(self, event: dict[str, Any], index: int) -> None:
        kind = event["kind"]
        if kind == "create":
            return
        if kind in {"unknown", "checkpoint"}:
            raise Unsupported("This order-model port has no qualified UNKNOWN or persisted-cache restore boundary")
        kwargs = dict(self.common, event_id=self.uuid(), ts_event=(1100 + index) * 1_000_000,
                      ts_init=(1100 + index) * 1_000_000)
        if kind == "submit":
            observed = self.events.OrderSubmitted(**kwargs, account_id=self.account)
        elif kind == "ack":
            observed = self.events.OrderAccepted(**kwargs, account_id=self.account,
                                                  venue_order_id=self.exchange_id)
        elif kind == "cancel_request":
            observed = self.events.OrderPendingCancel(**kwargs, account_id=self.account,
                                                       venue_order_id=self.exchange_id)
        elif kind == "cancel_ack":
            observed = self.events.OrderCanceled(**kwargs, account_id=self.account,
                                                  venue_order_id=self.exchange_id)
        elif kind == "fill":
            kwargs["ts_event"] = event["exchange_ms"] * 1_000_000
            observed = self.events.OrderFilled(
                **kwargs, account_id=self.account, venue_order_id=self.exchange_id,
                trade_id=self.ids.TradeId(event["trade_id"]), position_id=None,
                order_side=self.enums.OrderSide.BUY, order_type=self.enums.OrderType.LIMIT,
                last_qty=self.obj.Quantity.from_str(event["delta"]),
                last_px=self.obj.Price.from_str(event["price"]), currency=self.currency,
                commission=self.obj.Money(Decimal(event["fee"]), self.currency),
                liquidity_side=self.enums.LiquiditySide.TAKER)
        else:
            raise Unsupported("Unmapped Nautilus event: " + kind)
        try:
            self.order.apply(observed)
        except Exception as exc:
            # Do not filter input ourselves. An explicit duplicate rejection by
            # the actual model is acceptable only if the state assertions hold.
            if not (event.get("duplicate") and "duplicate" in str(exc).lower()):
                raise

    def snapshot(self) -> dict[str, Any]:
        trades = getattr(self.order, "trade_ids", None)
        trades = trades() if callable(trades) else trades
        commissions = getattr(self.order, "commissions", None)
        commissions = commissions() if callable(commissions) else commissions
        fees = None
        if commissions is not None:
            values = commissions.values() if isinstance(commissions, dict) else commissions
            fees = str(sum((Decimal(decimal_text(value)) for value in values), Decimal(0)))
        return {"quantity": decimal_text(self.order.filled_qty),
                "client_id": str(self.order.client_order_id),
                "order_id": None if self.order.venue_order_id is None else str(self.order.venue_order_id),
                "raw_state": str(self.order.status), "fees": fees,
                "trade_ids": None if trades is None else sorted(str(value) for value in trades)}

    def common_snapshot(self) -> dict[str, Any]:
        return {"quantity": decimal_text(self.order.filled_qty),
                "client_id": str(self.order.client_order_id),
                "order_id": None if self.order.venue_order_id is None else str(self.order.venue_order_id)}


DRIVERS = {"native": NativeReducer, "hummingbot": HummingbotModel, "nautilus": NautilusModel}


def run_case(driver: type, fixture: dict[str, Any], case: dict[str, Any], *,
             verify: bool) -> dict[str, Any]:
    model, snapshots = driver(fixture), []
    for index, event in enumerate(case["events"]):
        model.step(event, index)
        if verify:
            snap = model.snapshot()
            assert Decimal(snap["quantity"]) == Decimal(event["qty"]), (index, event, snap)
            assert snap["client_id"] == fixture["client_id"], (index, snap)
            if event["kind"] not in {"create", "submit", "unknown"}:
                assert snap["order_id"] == fixture["order_id"], (index, snap)
            if snap["fees"] is not None:
                assert Decimal(snap["fees"]) == Decimal(event["fees"]), (index, event, snap)
            snapshots.append(snap)
    result = model.snapshot() if verify else model.common_snapshot()
    if verify and result["trade_ids"] is not None:
        assert result["trade_ids"] == sorted(case["expected_trade_ids"]), result
    return {"final": result, "snapshots": snapshots}


def oms_event(rig: Any) -> Any:
    from tests.unit.execution.test_oms_fills import event_copy, fill_evidence

    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    event = fixture["cases"][0]["events"][3]
    evidence = fill_evidence(rig, delta=Decimal(event["qty"]), trade_id=event["trade_id"])
    assert evidence.event is not None
    return replace(evidence, event=event_copy(
        evidence.event, last_quantity=Decimal(event["delta"]), last_price=Decimal(event["price"]),
        commission=Decimal(event["fee"]), average_price=Decimal(event["price"])))


def oms_worker(mode: str, folder: Path) -> None:
    """An actual Store commit followed by process exit with its writer alive."""
    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
    from tests.unit.execution.test_journal_model import make_record
    from tests.unit.execution.test_oms import Rig, evidence_count, outbox, stored_order
    from tests.unit.execution.test_oms_fills import fill_count, fill_rig
    from tests.unit.execution.test_order_table import order
    from trader.execution.oms import OMS
    from trader.store import core_database_settings
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.clock import ManualClock

    if mode == "commit-exit":
        owner = fill_rig(folder)
        rig = owner.__enter__()
        first = rig.oms.fill(rig.dispatch.key, rig.order, oms_event(rig))
        assert first.order.cumulative_quantity == Decimal("0.40")
        assert fill_count(rig) == evidence_count(rig) == 1
        # FULL commit has returned. Deliberately skip fixture/runtime.close().
        os._exit(0)
    runtime = ExecutionStoreRuntime(ManualClock(0, 0),
                                    journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(core_database_settings(folder, busy_timeout_ms=500),
                            wait_for_dead_holder=True)
        rig = Rig(runtime, runtime.journal, OMS(runtime.journal), make_record(),
                  order(quantity=Decimal("1.00")))
        before = stored_order(rig)
        assert before.cum_qty == Decimal("0.40")
        out_before, evidence_before = outbox(rig), evidence_count(rig)
        repeated = rig.oms.fill(rig.dispatch.key, rig.order, oms_event(rig))
        assert repeated.duplicate
        assert stored_order(rig) == before
        assert fill_count(rig) == evidence_count(rig) == evidence_before == 1
        assert outbox(rig) == out_before
        commissions = rig.journal.owner.call(
            lambda writer: writer.query("SELECT commission,commission_asset FROM fill"))
        assert len(commissions) == 1
        assert Decimal(str(commissions[0][0])) == Decimal("0.04")
        assert commissions[0][1] == "USDT"
        print(json.dumps({"status": "PASS", "quantity": str(before.cum_qty),
                          "fills": 1, "fees": "0.04", "duplicate_replay_writes": 0}))
    finally:
        runtime.close()


def native_oms_probe(timeout: float) -> dict[str, Any]:
    result: dict[str, Any] = {
        "boundary": "actual native OMS+Store+reservation+journal/outbox component; not whole Core/PAPER or financial publication",
        "fault": "exit immediately after acknowledged FULL partial-fill commit; fresh process reopens then replays identical fill",
        "external_comparability": "UNSUPPORTED: no equivalent installed framework recorder/cache/atomic-risk driver composed",
    }
    try:
        with tempfile.TemporaryDirectory(prefix="external-orders-oms-") as path:
            for mode in ("commit-exit", "reopen"):
                child = subprocess.run(
                    [sys.executable, str(Path(__file__).resolve()), "--oms-worker", mode,
                     "--workdir", path], capture_output=True, text=True, encoding="utf-8",
                    errors="strict", timeout=timeout, check=False, start_new_session=True)
                if child.returncode:
                    raise RuntimeError(f"{mode}: exit={child.returncode}; {child.stderr[-6000:]}")
                if mode == "reopen":
                    result["recovered"] = json.loads(child.stdout.strip().splitlines()[-1])
        result["status"] = "PASS"
    except Exception as exc:
        result.update(status="HARNESS_OR_COMPONENT_ERROR", error=f"{type(exc).__name__}: {exc}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["all", *DRIVERS], default="all")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--samples", type=int, default=9)
    parser.add_argument("--loops", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--native-oms-probe", action="store_true")
    parser.add_argument("--worker-timeout", type=float, default=120)
    parser.add_argument("--oms-worker", choices=["commit-exit", "reopen"])
    parser.add_argument("--workdir", type=Path)
    args = parser.parse_args()
    if sys.platform != "linux":
        raise SystemExit("Linux only; Windows is not a product-test or benchmark host")
    if args.samples < 3 or args.loops < 1 or args.warmup < 0 or args.worker_timeout <= 0:
        parser.error("samples >=3, positive loops/worker-timeout, nonnegative warmup required")
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    if str(REPO / "src") not in sys.path:
        sys.path.insert(0, str(REPO / "src"))
    if args.oms_worker:
        if args.workdir is None:
            parser.error("--oms-worker requires --workdir")
        oms_worker(args.oms_worker, args.workdir)
        return 0
    from tests.benchmarks.external_reuse.common import compare, digest_json, environment

    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    fixture_original_digest = digest_json(fixture)
    selected = DRIVERS if args.provider == "all" else {args.provider: DRIVERS[args.provider]}
    report: dict[str, Any] = {
        "schema": "external-reuse-orders-result-v1", "platform": platform.platform(),
        "environment": environment(),
        "python": platform.python_version(), "fixture_sha256": hashlib.sha256(raw).hexdigest(),
        "timed_scope": "Each call constructs one actual order model, translates and applies the same six typed inputs, then reads its snapshot. Imports and reliability assertions are outside timing; native Store is outside the comparison.",
        "shared_performance_contract": ["exact cumulative quantity", "client/exchange identity", "duplicate fill does not add quantity"],
        "limits": ["Not whole-framework or connector reliability", "Native pure reducer exposes no fee ledger/trade-id index", "Unsupported features are not failures or wins", "No timing result is a production/router performance result without its recorded load"],
        "providers": {}, "provenance": {
            "hummingbot_inspected_commit": "3351adad0a09f6a57a202219d3e52fe794672421",
            "nautilus_inspected_commit": "8fa9a6babaaae1be19c7ffa9b2272bfc8b174559",
            "installed_distributions_are_reported_separately": True,
            "license": "Driver/fixtures are independently authored. HB is Apache-2.0, NT inspected source LGPL-3.0; no upstream code is vendored here."},
    }
    arms = {}
    for name, driver in selected.items():
        entry: dict[str, Any] = {"boundary": driver.boundary, "cases": {}}
        try:
            entry["installed_version"] = importlib.metadata.version(driver.distribution)
        except importlib.metadata.PackageNotFoundError:
            entry["installed_version"] = "source-checkout" if name == "native" else None
        report["providers"][name] = entry
        try:
            actual = driver(fixture)
            entry["actual_order_type"] = type(actual.order).__module__ + "." + type(actual.order).__qualname__
        except (ImportError, OSError) as exc:
            entry.update(status="UNAVAILABLE", error=f"{type(exc).__name__}: {exc}")
            continue
        except Exception as exc:
            entry.update(status="ADAPTER_ERROR", error=f"{type(exc).__name__}: {exc}")
            continue
        for case in fixture["cases"]:
            try:
                outcome = run_case(driver, fixture, case, verify=True)
                entry["cases"][case["id"]] = {"status": "PASS", **outcome}
                if case["id"] == "partial_duplicate_final":
                    arms[name] = lambda d=driver, c=case: run_case(d, fixture, c, verify=False)
            except Unsupported as exc:
                entry["cases"][case["id"]] = {"status": "UNSUPPORTED", "reason": str(exc)}
            except AssertionError as exc:
                entry["cases"][case["id"]] = {"status": "FAIL", "error": str(exc)}
            except Exception as exc:
                entry["cases"][case["id"]] = {"status": "HARNESS_OR_COMPONENT_ERROR", "error": f"{type(exc).__name__}: {exc}"}
        entry["status"] = "OBSERVED"
        entry["full_durable_atomic_contract"] = "UNSUPPORTED_IN_THIS_MODEL_DRIVER"
    report["performance"] = compare(arms, samples=args.samples, loops=args.loops,
                                      warmup=args.warmup) if arms else {"status": "NO_COMPARABLE_ARMS"}
    native_pass = "native" in arms
    report["comparative_claim_supported"] = native_pass and len(arms) > 1
    report["input_unchanged"] = fixture_original_digest == digest_json(fixture)
    report["status"] = ("INVALID_NATIVE_CONTROL_OR_INPUT_MUTATION" if not report["input_unchanged"]
                        or ("native" in selected and not native_pass) else
                        "MEASURED_COMMON_MODEL_BOUNDARY" if report["comparative_claim_supported"]
                        else "PARTIAL_SINGLE_ARM_OR_UNAVAILABLE")
    if args.native_oms_probe:
        report["native_oms_component_crash_probe"] = native_oms_probe(args.worker_timeout)
    text = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text)
    return 1 if report["status"] == "INVALID_NATIVE_CONTROL_OR_INPUT_MUTATION" else 0


if __name__ == "__main__":
    raise SystemExit(main())
