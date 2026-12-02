"""Synthetic BT1 inputs; no dataset, account, calibration or runtime producer claim."""

import hashlib
from decimal import Decimal

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile, UniverseRecord
from trader_domain.exchange_models import InstrumentSpec
from trader_domain.lab_records import ReportMetric, ReportRecord
from trader_domain.lab_spec import ExperimentSpec, JobSpec, TimeWindow
from trader_domain.lab_vocab import (
    CalibrationLabel,
    CodeVersion,
    DataTier,
    LabLabel,
    ModelVersions,
    Origin,
    ResultContext,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

HASH_A = "a" * 64
HASH_B = "b" * 64
KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
FAMILY = ContractFamily.CRYPTO_PERPETUAL
SOURCE_BYTES = b"synthetic closed bars\n"


def make_context() -> ResultContext:
    return ResultContext(
        models=ModelVersions(
            fill_model_version="fill-v1",
            cost_model_version="cost-v1",
            latency_model_version="latency-v1",
        ),
        data_tier=DataTier.T0,
        data_manifest_hash=HASH_A,
        limit_set_hash=HASH_B,
        code_version=CodeVersion(
            src_tree_sha256=HASH_A,
            lock_sha256=HASH_B,
            cpython_version="3.14.8",
            libmpdec_version="4.0.1",
        ),
        seed=7,
        book=RiskBook.BACKTEST,
        calibration=CalibrationLabel.UNCALIBRATED,
        calibration_ref=None,
        hypothetical=True,
        labels=(LabLabel.ESTIMATE,),
    )


def make_job() -> JobSpec:
    context = make_context()
    experiment = ExperimentSpec(
        experiment_ref="exp-synthetic",
        hypothesis="closed-bar fixture only",
        rule_spec_sha256=HASH_A,
        param_spec_sha256=HASH_B,
        grid_sha256=HASH_A,
        universe_rule_sha256=HASH_B,
        window=TimeWindow(start_ns=0, end_ns=1000),
        split_plan_sha256=HASH_A,
        models=context.models,
        seeds=(7,),
        success_keys=("expectancy_r",),
        origin=Origin.USER,
    )
    return JobSpec(
        experiment=experiment,
        trial_ref="trial-0001",
        parameters_sha256=HASH_B,
        shard=0,
        context=context,
    )


def make_report() -> ReportRecord:
    return ReportRecord(
        experiment_ref="exp-synthetic",
        trial_ref="trial-0001",
        sequence=0,
        context=make_context(),
        trade_count=2,
        metrics=(ReportMetric(name="expectancy_r", value=Decimal("0.125")),),
    )


def make_epoch() -> InstrumentEpoch:
    return InstrumentEpoch(
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        listed_from_ns=10,
        listed_to_ns=100,
        contract_multiplier=Decimal(1),
        source_ref="synthetic instruments fixture",
        source_sha256=HASH_A,
    )


def make_manifest() -> DataManifest:
    file = ManifestFile(
        name="bars/fixture.csv",
        sha256=hashlib.sha256(SOURCE_BYTES).hexdigest(),
        size_bytes=len(SOURCE_BYTES),
        epoch_ids=("epoch-1",),
        start_ns=10,
        end_ns=100,
    )
    universe = UniverseRecord(
        timestamp_ns=10,
        epoch_ids=("epoch-1",),
        complete=True,
        source_ref="synthetic universe fixture",
        source_sha256=HASH_A,
    )
    return DataManifest(epochs=(make_epoch(),), files=(file,), universes=(universe,), labels=())


def make_candle() -> Candle:
    return Candle(
        symbol=KEY.symbol,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=0,
        close_time_ms=59_999,
        open=Decimal(100),
        high=Decimal(102),
        low=Decimal(99),
        close=Decimal(101),
        volume=Decimal(2),
        quote_volume=Decimal(201),
        trades=3,
        taker_buy_volume=Decimal(1),
        taker_buy_quote_volume=Decimal(100),
        closed=True,
    )


def make_filters() -> InstrumentSpec:
    return InstrumentSpec.model_validate(
        {
            "symbol": "BTCUSDT",
            "contract_type": "PERPETUAL",
            "status": "TRADING",
            "base_asset": "BTC",
            "quote_asset": "USDT",
            "margin_asset": "USDT",
            "price_precision": 2,
            "quantity_precision": 3,
            "tick_size": "0.01",
            "min_price": "0",
            "max_price": "1000000",
            "step_size": "0.001",
            "min_quantity": "0.001",
            "max_quantity": "1000",
            "market_step_size": "0.001",
            "market_min_quantity": "0.001",
            "market_max_quantity": "1000",
            "min_notional": "5",
        }
    )
