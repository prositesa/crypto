"""Finite official Root courier for Core1001 -> Portal1002 -> deploy1003.

CACHE proposal, runtime UNRUN. Called only by the protected original Gate role
entry under its unchanged 180s timer. No arbitrary UID, command, path or selector
API; process identities and owned prefixes are literal and checked natively.
"""

from __future__ import annotations

import asyncio
import ctypes
import errno
import hashlib
import importlib.util
import io
import json
import os
import re
import select
import signal
import socket
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

CASE = "core-trade-portal"
FORMAT = "linux-gate.root-control.core-trade-portal.v1"
PAYLOAD_FORMAT = "linux-gate.core-trade-portal-payload.v1"
FIXTURE = "tests/unit/service/trade_portal_native_controls.py"
SOURCE16_FIXTURE = "tests/unit/dash/test_server_inherited_tls.py"
SOURCE16_FIXTURE_SHA256 = "48915a29f608970165ee7a8df8528c255fe8d1f741cf47d10525bf525045d0f8"
FIXTURE_SHA256 = "31d6c2e4466fe06b9cf68f475e281ae72af5a146ddf872d3fc0df2d0585f8485"
REPORT_FD = 4
GO_FD = 8
TIMER_FD = 3
CHILD_ARG_COUNT = 2
PROC_STATUS_LIMIT = 65536
MAX_REPORT = 32768
MAX_WHEEL = 32 * 1024 * 1024
MAX_EXPANDED = 128 * 1024 * 1024
MAX_ENTRIES = 20000
ELF_HEADER_BYTES = 64
ELF_AARCH64 = 183
PUBLIC_PREFIX = Path("/run/trader-trade-portal-control")
PREFIXES = (
    ("/run/trader-trade-portal-control", 0, 0, 0o755),
    ("/run/trader-core", 1001, 1004, 0o750),
    ("/run/trader-portal", 1002, 1004, 0o750),
    ("/data/portal", 1002, 1002, 0o700),
)
ROLES = {
    "core": (1001, 1001, (1004,)),
    "portal": (1002, 1002, (1004,)),
    "deploy": (1003, 1003, (1004, 1005)),
}
ROLE_RESULTS = {
    "core": {
        "role": "core",
        "real_hub": True,
        "hub_restarts": 1,
        "financial_watches_held": True,
        "retired": True,
    },
    "portal": {"role": "portal", "actual_lifespan": True, "restarts": 2, "retired": True},
    "deploy": {
        "role": "deploy",
        "real_pair_peer": True,
        "verified_test_tls": True,
        "actual_all_table_and_selected": True,
        "stale_receipt_preserved": True,
        "revocation_survived_restart": True,
        "retired": True,
    },
}

WHEELS = {
    "annotated_types-0.8.0-py3-none-any.whl": (
        "f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0"
    ),
    "anyio-4.16.0-py3-none-any.whl": (
        "c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026"
    ),
    ("cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"): (
        "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1"
    ),
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl": (
        "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"
    ),
    "h11-0.16.0-py3-none-any.whl": (
        "63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86"
    ),
    "httpcore2-2.13.1-py3-none-any.whl": (
        "e1e05d4f25f7d7d496bfb96748f6f4b67657b03da069b3a68c36069f3db73d0a"
    ),
    "httpx2-2.13.1-py3-none-any.whl": (
        "6dff50fabc270ee5fd25d845d0b078ed20564579744d6d962850975996d2f9a4"
    ),
    "idna-3.20-py3-none-any.whl": (
        "ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c"
    ),
    "iniconfig-2.3.0-py3-none-any.whl": (
        "f631c04d2c48c52b84d0d0549c99ff3859c98df65b3101406327ecc7d53fbf12"
    ),
    "packaging-26.3-py3-none-any.whl": (
        "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c"
    ),
    "pluggy-1.6.0-py3-none-any.whl": (
        "e920276dd6813095e9377c0bc5566d94c932c33b27a3e3945d8389c374dd4746"
    ),
    "pycparser-3.0-py3-none-any.whl": (
        "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992"
    ),
    "pydantic-2.13.5-py3-none-any.whl": (
        "346a034f080da3755d8e9cb5e00e8b07de1d39e4f6e2c87d8ab7cafa0b269a73"
    ),
    ("pydantic_core-2.46.5-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"): (
        "5086029a57366b8cf81b130a43908738095c270c21a8d7f0e8bdfdb89718e2f3"
    ),
    "pygments-2.21.0-py3-none-any.whl": (
        "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"
    ),
    "pytest-9.1.1-py3-none-any.whl": (
        "37a86b45efb9a47a61a36449063e8e18d0cab3161329fc099eb21783169c4f0c"
    ),
    "truststore-0.10.4-py3-none-any.whl": (
        "adaeaecf1cbb5f4de3b1959b42d41f6fab57b2b1666adb59e89cb0b53361d981"
    ),
    "typing_extensions-4.16.0-py3-none-any.whl": (
        "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"
    ),
    "typing_inspection-0.4.4-py3-none-any.whl": (
        "65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147"
    ),
    (
        "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17"
        "_aarch64.manylinux_2_28_aarch64.whl"
    ): ("c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af"),
    "annotated_doc-0.0.5-py3-none-any.whl": (
        "117bac03a25ede5df5440e855b32d556049ca169ead221505badf432fed4b101"
    ),
    "click-8.5.0-py3-none-any.whl": (
        "255bc9599cf7748b4b1a446ccc735421bd08a2ae529a8b88597d3de5664ee360"
    ),
    "fastapi-0.142.2-py3-none-any.whl": (
        "bd5f4d81f1e93a88bcd77caf4dfe3c2dbffc3805407a0007e9a114c18b3a670b"
    ),
    "opentelemetry_api-1.45.0-py3-none-any.whl": (
        "80e068aba7cd56c8b58512d6a36f8d25cb1dfaa0c0a4cc1c938ccf9f362d9cb3"
    ),
    (
        "sqlalchemy-2.1.3-cp314-cp314-manylinux2014_aarch64.manylinux_2_1"
        "7_aarch64.manylinux_2_28_aarch64.whl"
    ): ("7277ba31ffb636666ed207d2aaf74de3cd2ee78436da7552bd4eeadf1f67740a"),
    "starlette-1.7.0-py3-none-any.whl": (
        "67f8e99895493dd2911a03f11314af6ceebeae4e704bb9f43dfc6a9db151c93e"
    ),
    "uvicorn-0.54.0-py3-none-any.whl": (
        "505bdb0f318731d45f1f712071fc781a8981f6847a31c902c9f5e652d4f67faf"
    ),
}


EXPORT_SOURCE = (
    "scripts/linux_trade_portal_control.py",
    "src/trader/__init__.py",
    "src/trader/adapters/__init__.py",
    "src/trader/adapters/base/__init__.py",
    "src/trader/adapters/base/capabilities.py",
    "src/trader/adapters/base/interface.py",
    "src/trader/adapters/base/readonly.py",
    "src/trader/adapters/base/sbox_verbs.py",
    "src/trader/adapters/base/transport/__init__.py",
    "src/trader/adapters/base/transport/common.py",
    "src/trader/adapters/base/transport/constants.py",
    "src/trader/adapters/base/transport/encoding.py",
    "src/trader/adapters/base/transport/factory.py",
    "src/trader/adapters/base/transport/faults.py",
    "src/trader/adapters/base/transport/httpx2_transport.py",
    "src/trader/adapters/base/transport/model.py",
    "src/trader/adapters/base/transport/protocol.py",
    "src/trader/adapters/base/transport/ratelimit.py",
    "src/trader/adapters/base/transport/scrub.py",
    "src/trader/adapters/base/transport/secret.py",
    "src/trader/adapters/base/transport/signing.py",
    "src/trader/adapters/base/transport/stdlib_transport.py",
    "src/trader/adapters/base/transport/stream_model.py",
    "src/trader/adapters/base/transport/stream_policy.py",
    "src/trader/adapters/base/transport/tls.py",
    "src/trader/adapters/base/transport/wire.py",
    "src/trader/adapters/base/transport/ws_logger.py",
    "src/trader/adapters/base/transport/ws_transport.py",
    "src/trader/adapters/binance/__init__.py",
    "src/trader/adapters/binance/adapter.py",
    "src/trader/adapters/binance/budget.py",
    "src/trader/adapters/binance/client.py",
    "src/trader/adapters/binance/endpoints.py",
    "src/trader/adapters/binance/funding_budget.py",
    "src/trader/adapters/binance/market_client.py",
    "src/trader/adapters/binance/market_endpoints.py",
    "src/trader/adapters/binance/models.py",
    "src/trader/adapters/binance/parse_account.py",
    "src/trader/adapters/binance/parse_coin_m.py",
    "src/trader/adapters/binance/parse_instrument_risk.py",
    "src/trader/adapters/binance/parse_mark_price_klines.py",
    "src/trader/adapters/binance/parse_market.py",
    "src/trader/adapters/binance/parse_market_rest.py",
    "src/trader/adapters/binance/parse_orders.py",
    "src/trader/adapters/binance/parse_stream.py",
    "src/trader/adapters/binance/parsing.py",
    "src/trader/adapters/binance/settings.py",
    "src/trader/adapters/binance/stream_names.py",
    "src/trader/admin/__init__.py",
    "src/trader/admin/ctl/__init__.py",
    "src/trader/admin/ctl/clock_service.py",
    "src/trader/agent/__init__.py",
    "src/trader/agent/brain/__init__.py",
    "src/trader/agent/brain/accounts.py",
    "src/trader/agent/brain/baselines.py",
    "src/trader/agent/brain/budget.py",
    "src/trader/agent/brain/call_timing.py",
    "src/trader/agent/brain/canary_history.py",
    "src/trader/agent/brain/canary_schedule_history.py",
    "src/trader/agent/brain/candidates.py",
    "src/trader/agent/brain/check.py",
    "src/trader/agent/brain/cycle.py",
    "src/trader/agent/brain/daily_snapshots.py",
    "src/trader/agent/brain/debate.py",
    "src/trader/agent/brain/discussion.py",
    "src/trader/agent/brain/discussion_engine.py",
    "src/trader/agent/brain/ensemble_modes.py",
    "src/trader/agent/brain/final_labels.py",
    "src/trader/agent/brain/journal.py",
    "src/trader/agent/brain/labels.py",
    "src/trader/agent/brain/management.py",
    "src/trader/agent/brain/pack.py",
    "src/trader/agent/brain/pool.py",
    "src/trader/agent/brain/prompts.py",
    "src/trader/agent/brain/providers_state.py",
    "src/trader/agent/brain/readviews.py",
    "src/trader/agent/brain/routing.py",
    "src/trader/agent/brain/runtime.py",
    "src/trader/agent/brain/scores.py",
    "src/trader/agent/brain/self_review.py",
    "src/trader/agent/brain/settings.py",
    "src/trader/agent/brain/timing.py",
    "src/trader/config/__init__.py",
    "src/trader/config/bootstrap.py",
    "src/trader/config/brain_keys.py",
    "src/trader/config/consistency.py",
    "src/trader/config/errors.py",
    "src/trader/config/keys.py",
    "src/trader/config/posture.py",
    "src/trader/config/registry.py",
    "src/trader/config/rows.py",
    "src/trader/config/secret_scan.py",
    "src/trader/config/settings.py",
    "src/trader/config/vocab.py",
    "src/trader/marketdata/__init__.py",
    "src/trader/marketdata/book_sync.py",
    "src/trader/marketdata/candle_keeper.py",
    "src/trader/marketdata/candle_series.py",
    "src/trader/marketdata/candle_store.py",
    "src/trader/marketdata/clock_sync.py",
    "src/trader/marketdata/events.py",
    "src/trader/marketdata/feeds.py",
    "src/trader/marketdata/health.py",
    "src/trader/marketdata/history.py",
    "src/trader/marketdata/ingest.py",
    "src/trader/marketdata/link.py",
    "src/trader/marketdata/loopmon.py",
    "src/trader/marketdata/publisher.py",
    "src/trader/marketdata/reconcile.py",
    "src/trader/marketdata/refresh.py",
    "src/trader/marketdata/restmeter.py",
    "src/trader/marketdata/resync.py",
    "src/trader/marketdata/rotation.py",
    "src/trader/marketdata/session.py",
    "src/trader/marketdata/settings.py",
    "src/trader/marketdata/snapshots.py",
    "src/trader/marketdata/state.py",
    "src/trader/marketdata/subscriptions.py",
    "src/trader/marketdata/supervisor.py",
    "src/trader/marketdata/topcheck.py",
    "src/trader/marketdata/trade_display.py",
    "src/trader/marketdata/trade_display_owner.py",
    "src/trader/marketdata/universe.py",
    "src/trader/risk/__init__.py",
    "src/trader/risk/cash.py",
    "src/trader/risk/clock_source.py",
    "src/trader/risk/commit_admission.py",
    "src/trader/risk/durable_repository.py",
    "src/trader/risk/durable_state.py",
    "src/trader/risk/engine.py",
    "src/trader/risk/inputs.py",
    "src/trader/risk/market_source.py",
    "src/trader/risk/memory_store.py",
    "src/trader/risk/native_paper.py",
    "src/trader/risk/paper_config.py",
    "src/trader/risk/paper_guard.py",
    "src/trader/risk/paper_prepared.py",
    "src/trader/risk/paper_protection.py",
    "src/trader/risk/prepared.py",
    "src/trader/risk/replay_scope.py",
    "src/trader/risk/reservations.py",
    "src/trader/risk/stage_a.py",
    "src/trader/risk/virtual_account.py",
    "src/trader/store/__init__.py",
    "src/trader/store/audit_db.py",
    "src/trader/store/authorizer.py",
    "src/trader/store/connection.py",
    "src/trader/store/constants.py",
    "src/trader/store/database_file.py",
    "src/trader/store/errors.py",
    "src/trader/store/grade.py",
    "src/trader/store/journal_db.py",
    "src/trader/store/migrate.py",
    "src/trader/store/reader_thread.py",
    "src/trader/store/repos/__init__.py",
    "src/trader/store/repos/base.py",
    "src/trader/store/repos/execution.py",
    "src/trader/store/repos/models.py",
    "src/trader/store/repos/native.py",
    "src/trader/store/repos/order_machine.py",
    "src/trader/store/repos/reservations.py",
    "src/trader/store/repos/risk.py",
    "src/trader/store/repos/risk_publication.py",
    "src/trader/store/runtime_facts.py",
    "src/trader/store/settings.py",
    "src/trader/store/store.py",
    "src/trader/store/volume.py",
    "src/trader/store/writer_lock.py",
    "src/trader/store/writer_thread.py",
    "src/trader/sys/__init__.py",
    "src/trader/sys/service/__init__.py",
    "src/trader/sys/service/brain.py",
    "src/trader/sys/service/brain_account_context.py",
    "src/trader/sys/service/brain_account_operation.py",
    "src/trader/sys/service/brain_admin.py",
    "src/trader/sys/service/brain_baselines.py",
    "src/trader/sys/service/brain_canary.py",
    "src/trader/sys/service/brain_canary_schedule.py",
    "src/trader/sys/service/brain_current_status.py",
    "src/trader/sys/service/brain_cycle.py",
    "src/trader/sys/service/brain_installation.py",
    "src/trader/sys/service/brain_installation_history.py",
    "src/trader/sys/service/brain_market.py",
    "src/trader/sys/service/brain_packs.py",
    "src/trader/sys/service/brain_portal_view.py",
    "src/trader/sys/service/brain_snapshots.py",
    "src/trader/sys/service/brain_status_current.py",
    "src/trader/sys/service/brain_status_framing.py",
    "src/trader/sys/service/brain_status_listener.py",
    "src/trader/sys/service/brain_status_query.py",
    "src/trader/sys/service/brain_status_rpc.py",
    "src/trader/sys/service/paper_brain_authority.py",
    "src/trader/sys/service/server.py",
    "src/trader_dash/__init__.py",
    "src/trader_dash/_device_files.py",
    "src/trader_dash/_device_sources.py",
    "src/trader_dash/_device_state.py",
    "src/trader_dash/app.py",
    "src/trader_dash/assets.py",
    "src/trader_dash/core.py",
    "src/trader_dash/devices.py",
    "src/trader_dash/http_market_stream.py",
    "src/trader_dash/pairing.py",
    "src/trader_dash/process_guard.py",
    "src/trader_dash/security.py",
    "src/trader_dash/server.py",
    "src/trader_dash/static/PROVENANCE.json",
    "src/trader_dash/static/app.css",
    "src/trader_dash/static/app.js",
    "src/trader_dash/static/fonts/ArabicSans.woff2",
    "src/trader_dash/static/fonts/OFL.txt",
    "src/trader_dash/static/index.html",
    "src/trader_domain/__init__.py",
    "src/trader_domain/admin_wire.py",
    "src/trader_domain/ai_health.py",
    "src/trader_domain/binance_write.py",
    "src/trader_domain/brain_adminwire.py",
    "src/trader_domain/brain_baseline_state.py",
    "src/trader_domain/brain_baselines.py",
    "src/trader_domain/brain_calibration.py",
    "src/trader_domain/brain_canary.py",
    "src/trader_domain/brain_canary_schedule.py",
    "src/trader_domain/brain_catalog.py",
    "src/trader_domain/brain_cli.py",
    "src/trader_domain/brain_context.py",
    "src/trader_domain/brain_ensemble.py",
    "src/trader_domain/brain_final_label_state.py",
    "src/trader_domain/brain_grounding.py",
    "src/trader_domain/brain_identity.py",
    "src/trader_domain/brain_ids.py",
    "src/trader_domain/brain_invocation.py",
    "src/trader_domain/brain_management.py",
    "src/trader_domain/brain_management_context.py",
    "src/trader_domain/brain_outputs.py",
    "src/trader_domain/brain_pack.py",
    "src/trader_domain/brain_portal_view.py",
    "src/trader_domain/brain_records.py",
    "src/trader_domain/brain_scoring.py",
    "src/trader_domain/brain_specs.py",
    "src/trader_domain/brain_status.py",
    "src/trader_domain/brain_targets.py",
    "src/trader_domain/brain_weights.py",
    "src/trader_domain/brain_wire.py",
    "src/trader_domain/brain_work.py",
    "src/trader_domain/candles.py",
    "src/trader_domain/canonical_json.py",
    "src/trader_domain/charter.py",
    "src/trader_domain/clock.py",
    "src/trader_domain/clock_plan.py",
    "src/trader_domain/clock_service.py",
    "src/trader_domain/contract_family.py",
    "src/trader_domain/exchange_models.py",
    "src/trader_domain/exec_ids.py",
    "src/trader_domain/exec_journal.py",
    "src/trader_domain/exec_machine.py",
    "src/trader_domain/exec_plan.py",
    "src/trader_domain/exec_publication.py",
    "src/trader_domain/financial_job_scope.py",
    "src/trader_domain/funding_history.py",
    "src/trader_domain/guard_wire.py",
    "src/trader_domain/health_wire.py",
    "src/trader_domain/key_help_links.py",
    "src/trader_domain/key_model.py",
    "src/trader_domain/manage_review.py",
    "src/trader_domain/manage_vocab.py",
    "src/trader_domain/management_horizon.py",
    "src/trader_domain/mark_price_klines.py",
    "src/trader_domain/market_models.py",
    "src/trader_domain/market_ports.py",
    "src/trader_domain/market_quality.py",
    "src/trader_domain/market_source.py",
    "src/trader_domain/order_book.py",
    "src/trader_domain/outage_model.py",
    "src/trader_domain/outcomes.py",
    "src/trader_domain/paper_cash.py",
    "src/trader_domain/paper_config.py",
    "src/trader_domain/paper_financial.py",
    "src/trader_domain/paper_money.py",
    "src/trader_domain/paper_native_flat.py",
    "src/trader_domain/paper_ports.py",
    "src/trader_domain/paper_protection.py",
    "src/trader_domain/portal_devices.py",
    "src/trader_domain/portal_http_prelude.py",
    "src/trader_domain/portal_pairing_wire.py",
    "src/trader_domain/portal_security.py",
    "src/trader_domain/quality_publication.py",
    "src/trader_domain/rate_budget.py",
    "src/trader_domain/recon_model.py",
    "src/trader_domain/recovered_primary.py",
    "src/trader_domain/risk_aggregate.py",
    "src/trader_domain/risk_book.py",
    "src/trader_domain/risk_ceilings.py",
    "src/trader_domain/risk_codes.py",
    "src/trader_domain/risk_evaluate.py",
    "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_intent.py",
    "src/trader_domain/risk_limits.py",
    "src/trader_domain/risk_money.py",
    "src/trader_domain/risk_ports.py",
    "src/trader_domain/risk_records.py",
    "src/trader_domain/risk_replay.py",
    "src/trader_domain/risk_reservations.py",
    "src/trader_domain/risk_scope.py",
    "src/trader_domain/risk_sizing.py",
    "src/trader_domain/risk_state.py",
    "src/trader_domain/risk_stats.py",
    "src/trader_domain/risk_verdict.py",
    "src/trader_domain/risk_verify.py",
    "src/trader_domain/settlement.py",
    "src/trader_domain/stream_seam.py",
    "src/trader_domain/trade_display.py",
    "src/trader_domain/trade_page_budget.py",
    "src/trader_domain/usdm_funding_history.py",
    "src/trader_domain/user_events.py",
    "src/trader_domain/venue_amend.py",
    "src/trader_domain/venue_core.py",
    "src/trader_domain/venue_keys.py",
    "src/trader_domain/venue_liquidation.py",
    "src/trader_domain/venue_models.py",
    "src/trader_domain/venue_profile.py",
    "src/trader_domain/venue_state.py",
    "src/trader_domain/venue_status.py",
    "src/trader_domain/venue_write_binding.py",
    "src/trader_domain/venues.py",
    "src/trader_domain/virtual_account.py",
    "tests/__init__.py",
    "tests/contract/__init__.py",
    "tests/contract/stream/__init__.py",
    "tests/contract/stream/fakes.py",
    "tests/contract/transport/__init__.py",
    "tests/contract/transport/tls_material.py",
    "tests/support/__init__.py",
    "tests/support/journal_wait.py",
    "tests/unit/__init__.py",
    "tests/unit/binance_market/__init__.py",
    "tests/unit/binance_market/rest_support.py",
    "tests/unit/binance_market/test_trade_display_rest.py",
    "tests/unit/binance_read/__init__.py",
    "tests/unit/binance_read/fake_exchange.py",
    "tests/unit/binance_read/fixtures.py",
    "tests/unit/binance_read/rig.py",
    "tests/unit/binance_read/scripted.py",
    "tests/unit/domain/__init__.py",
    "tests/unit/domain/data/README.md",
    "tests/unit/domain/data/exchange_rows_dapi.json",
    "tests/unit/domain/data/exchange_rows_fapi.json",
    "tests/unit/domain/data/klines_btcusd_260925_1d_expired.json",
    "tests/unit/domain/data/klines_btcusd_perp_1m_coinm.json",
    "tests/unit/domain/data/klines_btcusdt_1m.json",
    "tests/unit/domain/data/klines_netusdt_1m_flat.json",
    "tests/unit/domain/data/klines_premium_xauusdt_1h.json",
    "tests/unit/domain/data/klines_usdbrlusdt_1m_flat.json",
    "tests/unit/domain/data/klines_xauusdt_1h.json",
    "tests/unit/domain/data/ob_btcusd_perp_coinm.json",
    "tests/unit/domain/data/ob_btcusdt_261225_equal_end.json",
    "tests/unit/domain/data/ob_btcusdt_straddle.json",
    "tests/unit/domain/data/ob_lgelectronicsusdt_prev_id.json",
    "tests/unit/domain/data/ob_naverusdt_single_id.json",
    "tests/unit/domain/data/ob_nvdausdt_equal_end.json",
    "tests/unit/domain/data/ob_xauusdt_chain.json",
    "tests/unit/domain/data/venue_instruments_mv0.json",
    "tests/unit/domain/data/ws_book/README.md",
    "tests/unit/domain/data/ws_book/bybit_orderbook1_btcusdt.json",
    "tests/unit/domain/data/ws_book/bybit_orderbook50_btcusdt.json",
    "tests/unit/domain/data/ws_book/kraken/sol_sample.json",
    "tests/unit/domain/data/ws_book/okx_bbo_tbt_btc.json",
    "tests/unit/domain/data/ws_book/okx_books5_btc.json",
    "tests/unit/domain/data/ws_book/okx_books_btc.json",
    "tests/unit/domain/market_support.py",
    "tests/unit/marketdata/__init__.py",
    "tests/unit/marketdata/candlekit.py",
    "tests/unit/marketdata/hubkit.py",
    "tests/unit/marketdata/hubrig.py",
    "tests/unit/marketdata/owned_clock_support.py",
    "tests/unit/marketdata/support.py",
    "tests/unit/marketdata/test_trade_display.py",
    "tests/unit/marketdata/test_trade_display_owner.py",
    "tests/unit/service/__init__.py",
    "tests/unit/service/trade_portal_native_controls.py",
    "deploy/router/adv12_keyowner.py",
    "deploy/router/adv12_pins.py",
    "deploy/router/brain_account_homes.py",
    "deploy/router/brain_account_operations.py",
    "deploy/router/brain_cli_install.py",
    "deploy/router/brain_clock_probe.py",
    "deploy/router/brain_release.py",
    "deploy/router/brain_root_policy.py",
    "deploy/router/brain_runtime_policy.py",
    "deploy/router/brain_spawn_helper.py",
    "deploy/router/brain_startup.py",
    "deploy/router/brain_startup_coordinator.py",
    "deploy/router/portal_tls.py",
    "deploy/router/release_manifest.py",
    "deploy/router/safebox_state.py",
    "deploy/router/supervisor.py",
    "deploy/router/supervisor_image.py",
    "deploy/router/trader_release.py",
    "scripts/linux_default_ca_control.py",
    "scripts/native_default_ca.py",
    "src/trader_safebox/__init__.py",
    "src/trader_safebox/approve/__init__.py",
    "src/trader_safebox/approve/fingerprints.py",
    "src/trader_safebox/approve/keys.py",
    "src/trader_safebox/approve/pairing.py",
    "src/trader_safebox/approve/phrase.py",
    "src/trader_safebox/approve/static/__init__.py",
    "src/trader_safebox/approve/static/app.css",
    "src/trader_safebox/approve/static/app.js",
    "src/trader_safebox/approve/static/index.html",
    "src/trader_safebox/approve/static/pair.html",
    "src/trader_safebox/approve/views.py",
    "src/trader_safebox/approve/web.py",
    "src/trader_safebox/attestd/__init__.py",
    "src/trader_safebox/attestd/__main__.py",
    "src/trader_safebox/attestd/account_core_rpc.py",
    "src/trader_safebox/attestd/account_execution.py",
    "src/trader_safebox/attestd/account_protocol.py",
    "src/trader_safebox/attestd/accounts.py",
    "src/trader_safebox/attestd/answer.py",
    "src/trader_safebox/attestd/call_fault_execution.py",
    "src/trader_safebox/attestd/confirmed_slot.py",
    "src/trader_safebox/attestd/data/__init__.py",
    "src/trader_safebox/attestd/data/deciders.toml",
    "src/trader_safebox/attestd/drain.py",
    "src/trader_safebox/attestd/execution.py",
    "src/trader_safebox/attestd/export.py",
    "src/trader_safebox/attestd/export_owner.py",
    "src/trader_safebox/attestd/helper_client.py",
    "src/trader_safebox/attestd/identity.py",
    "src/trader_safebox/attestd/live_watch.py",
    "src/trader_safebox/attestd/output.py",
    "src/trader_safebox/attestd/protocol.py",
    "src/trader_safebox/attestd/render.py",
    "src/trader_safebox/attestd/reply.py",
    "src/trader_safebox/attestd/root_publish.py",
    "src/trader_safebox/attestd/runtime.py",
    "src/trader_safebox/attestd/sbox_client.py",
    "src/trader_safebox/attestd/server.py",
    "src/trader_safebox/attestd/signin.py",
    "src/trader_safebox/attestd/slots.py",
    "src/trader_safebox/attestd/spawn_profile.py",
    "src/trader_safebox/attestd/start_health.py",
    "src/trader_safebox/attestd/status_core_custody.py",
    "src/trader_safebox/attestd/status_core_rpc.py",
    "src/trader_safebox/attestd/status_current_release.py",
    "src/trader_safebox/attestd/status_current_wire.py",
    "src/trader_safebox/attestd/status_execution.py",
    "src/trader_safebox/attestd/status_identity_match.py",
    "src/trader_safebox/attestd/status_identity_rpc.py",
    "src/trader_safebox/attestd/status_protocol.py",
    "src/trader_safebox/attestd/tool_watch.py",
    "src/trader_safebox/attestd/transport_policy.py",
    "src/trader_safebox/bootstrap.py",
    "src/trader_safebox/codes.py",
    "src/trader_safebox/consent/__init__.py",
    "src/trader_safebox/consent/acts.py",
    "src/trader_safebox/consent/ceilings.py",
    "src/trader_safebox/consent/charter.py",
    "src/trader_safebox/consent/confirmed_charter.py",
    "src/trader_safebox/consent/halt.py",
    "src/trader_safebox/consent/live.py",
    "src/trader_safebox/consent/permissions.py",
    "src/trader_safebox/consent/venues.py",
    "src/trader_safebox/data/BRAIN_CHARTER_V1.txt",
    "src/trader_safebox/data/MANIFEST.toml",
    "src/trader_safebox/data/__init__.py",
    "src/trader_safebox/data/allowlist/__init__.py",
    "src/trader_safebox/data/allowlist/binance.json",
    "src/trader_safebox/data/allowlist/bybit.json",
    "src/trader_safebox/data/allowlist/kraken.json",
    "src/trader_safebox/data/allowlist/okx.json",
    "src/trader_safebox/data/ceilings.default.json",
    "src/trader_safebox/data/egress.toml",
    "src/trader_safebox/data/ladders.json",
    "src/trader_safebox/data/numbers.default.json",
    "src/trader_safebox/data/peers.toml",
    "src/trader_safebox/fsio.py",
    "src/trader_safebox/gate/__init__.py",
    "src/trader_safebox/gate/admission.py",
    "src/trader_safebox/gate/attest.py",
    "src/trader_safebox/gate/bench.py",
    "src/trader_safebox/gate/clock.py",
    "src/trader_safebox/gate/conn.py",
    "src/trader_safebox/gate/decoder.py",
    "src/trader_safebox/gate/http.py",
    "src/trader_safebox/gate/journal.py",
    "src/trader_safebox/gate/listenkey.py",
    "src/trader_safebox/gate/peerauth.py",
    "src/trader_safebox/gate/peers.py",
    "src/trader_safebox/gate/portal.py",
    "src/trader_safebox/gate/relay.py",
    "src/trader_safebox/gate/rootsock.py",
    "src/trader_safebox/gate/senders.py",
    "src/trader_safebox/gate/server.py",
    "src/trader_safebox/gate/stops.py",
    "src/trader_safebox/gate/timeprobe.py",
    "src/trader_safebox/gate/venueio.py",
    "src/trader_safebox/gate/verbs.py",
    "src/trader_safebox/gate/web.py",
    "src/trader_safebox/gate/websock.py",
    "src/trader_safebox/gate/weight.py",
    "src/trader_safebox/guard/__init__.py",
    "src/trader_safebox/guard/accounting.py",
    "src/trader_safebox/guard/backstops.py",
    "src/trader_safebox/guard/canary.py",
    "src/trader_safebox/guard/cover.py",
    "src/trader_safebox/guard/facts.py",
    "src/trader_safebox/guard/funding.py",
    "src/trader_safebox/guard/latches.py",
    "src/trader_safebox/guard/leverage.py",
    "src/trader_safebox/guard/market.py",
    "src/trader_safebox/guard/money.py",
    "src/trader_safebox/guard/nav.py",
    "src/trader_safebox/guard/rules.py",
    "src/trader_safebox/guard/shell.py",
    "src/trader_safebox/guard/staleness.py",
    "src/trader_safebox/guard/steps.py",
    "src/trader_safebox/guard/view.py",
    "src/trader_safebox/ledger.py",
    "src/trader_safebox/mail/__init__.py",
    "src/trader_safebox/mail/budget.py",
    "src/trader_safebox/mail/data/__init__.py",
    "src/trader_safebox/mail/data/templates.toml",
    "src/trader_safebox/mail/identity.py",
    "src/trader_safebox/mail/queue.py",
    "src/trader_safebox/mail/sanitize.py",
    "src/trader_safebox/mail/smtp.py",
    "src/trader_safebox/mail/templates.py",
    "src/trader_safebox/py.typed",
    "src/trader_safebox/sbx.py",
    "src/trader_safebox/selftest.py",
    "src/trader_safebox/si/__init__.py",
    "src/trader_safebox/si/data/__init__.py",
    "src/trader_safebox/si/data/paths.toml",
    "src/trader_safebox/sign/__init__.py",
    "src/trader_safebox/sign/binance.py",
    "src/trader_safebox/sign/bybit.py",
    "src/trader_safebox/sign/kraken.py",
    "src/trader_safebox/sign/okx.py",
    "src/trader_safebox/sign/wsauth.py",
    "src/trader_safebox/vault/__init__.py",
    "src/trader_safebox/vault/clock.py",
    "src/trader_safebox/vault/composition.py",
    "src/trader_safebox/vault/entry_payload.py",
    "src/trader_safebox/vault/envelope.py",
    "src/trader_safebox/vault/errors.py",
    "src/trader_safebox/vault/fileformat.py",
    "src/trader_safebox/vault/filekeys.py",
    "src/trader_safebox/vault/filevault.py",
    "src/trader_safebox/vault/import_legacy.py",
    "src/trader_safebox/vault/index_codec.py",
    "src/trader_safebox/vault/init_owner.py",
    "src/trader_safebox/vault/intake.py",
    "src/trader_safebox/vault/keys.py",
    "src/trader_safebox/vault/memory.py",
    "src/trader_safebox/vault/scrub.py",
    "src/trader_safebox/vault/secret.py",
    "src/trader_safebox/vault/secret_scan.py",
    "src/trader_safebox/vault/state_binding.py",
    "src/trader_safebox/vault/subkeys.py",
    "src/trader_safebox/vault/tls_ca.py",
    "src/trader_safebox/vault/tls_owner.py",
    "src/trader_safebox/vault/vault.py",
    "src/trader_safebox/vault/vaultkey.py",
    "src/trader_safebox/venues/__init__.py",
    "src/trader_safebox/venues/binance.py",
    "src/trader_safebox/venues/bybit.py",
    "src/trader_safebox/venues/common.py",
    "src/trader_safebox/venues/kraken.py",
    "src/trader_safebox/venues/okx.py",
    "src/trader_safebox/wire.py",
    "tests/unit/service/default_ca_native_controls.py",
    "tests/unit/service/default_ca_native_inputs.py",
    "tests/unit/service/default_ca_native_issuer.py",
    "tests/unit/service/test_default_ca_native_controls.py",
)


def require(condition: object) -> None:
    if not condition:
        raise RuntimeError("TRADE_PORTAL_NATIVE_REFUSED")


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in rows:
        require(key not in result)
        result[key] = value
    return result


def payload_document(raw: bytes) -> dict[str, Any]:
    require(0 < len(raw) <= 2 * 1024 * 1024)
    document = json.loads(raw, object_pairs_hook=_pairs)
    require(
        type(document) is dict
        and set(document)
        == {"format", "head", "source_archive_sha256", "source_files", "source_sha256", "artifacts"}
    )
    require(document["format"] == PAYLOAD_FORMAT and raw == canonical(document))
    for name, width in (("head", 40), ("source_archive_sha256", 64), ("source_sha256", 64)):
        require(
            type(document[name]) is str
            and re.fullmatch("[0-9a-f]{" + str(width) + "}", document[name])
        )
    sources = document["source_files"]
    require(type(sources) is dict and 0 < len(sources) <= MAX_ENTRIES)
    for name, pin in sources.items():
        require(type(name) is str and name.isascii() and "\\" not in name)
        require(
            not name.startswith("/")
            and all(part not in {"", ".", ".."} for part in name.split("/"))
        )
        require(type(pin) is str and re.fullmatch(r"[0-9a-f]{64}", pin))
    require(hashlib.sha256(canonical(sources)).hexdigest() == document["source_sha256"])
    artifacts = document["artifacts"]
    pins = payload_pins()
    require(type(artifacts) is dict and set(artifacts) == set(pins))
    for name, row in artifacts.items():
        require(type(row) is dict and set(row) == {"sha256", "size"})
        require(
            row["sha256"] == pins[name]
            and type(row["size"]) is int
            and 0 < row["size"] <= MAX_WHEEL
        )
    return cast("dict[str, Any]", document)


def wheel_files(name: str, data: bytes) -> dict[str, bytes]:
    """Validate pinned wheels as DATA; permit real ARM ELF instead of pure-wheel fiction."""
    require(name in WHEELS and hashlib.sha256(data).hexdigest() == WHEELS[name])
    require(0 < len(data) <= MAX_WHEEL)
    result: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        rows = archive.infolist()
        require(0 < len(rows) <= MAX_ENTRIES and len({row.filename for row in rows}) == len(rows))
        require(sum(row.file_size for row in rows) <= MAX_EXPANDED)
        for row in rows:
            name_in_wheel = row.filename
            path = PurePosixPath(name_in_wheel)
            require(
                name_in_wheel.isascii() and "\\" not in name_in_wheel and not path.is_absolute()
            )
            require(
                all(part not in {"", ".", ".."} for part in name_in_wheel.rstrip("/").split("/"))
            )
            kind = stat.S_IFMT(row.external_attr >> 16)
            require(kind in {0, stat.S_IFREG, stat.S_IFDIR})
            require(not (row.external_attr >> 16) & (stat.S_ISUID | stat.S_ISGID | stat.S_ISVTX))
            require(not row.flag_bits & 1 and row.file_size <= MAX_WHEEL)
            require(path.suffix.lower() not in {".pth", ".pyc", ".pyo", ".pyd", ".dll", ".exe"})
            require(not any(part.endswith(".data") for part in path.parts))
            if row.is_dir():
                continue
            value = archive.read(row)
            require(len(value) == row.file_size)
            if path.suffix == ".so":
                require("aarch64" in name and value[:6] == b"\x7fELF\x02\x01")
                require(
                    len(value) >= ELF_HEADER_BYTES
                    and int.from_bytes(value[18:20], "little") == ELF_AARCH64
                )
            result[name_in_wheel] = value
    return result


def _caps() -> dict[str, int]:
    rows = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="utf-8").split("\n")
        if ":" in line
    )
    result = {
        key: int(rows[key].strip(), 16)
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    }
    require(all(value == 0 for value in result.values()) and rows["NoNewPrivs"].strip() == "1")
    return result


def validate_source(source: dict[str, bytes]) -> None:
    if (
        re.fullmatch(r"[0-9a-f]{64}", SOURCE16_FIXTURE_SHA256) is None
        or SOURCE16_FIXTURE not in source
    ):
        raise RuntimeError("TRADE_PORTAL_SOURCE16_FD7_DEPENDENCY_UNAVAILABLE")
    require(hashlib.sha256(source[SOURCE16_FIXTURE]).hexdigest() == SOURCE16_FIXTURE_SHA256)
    require(hashlib.sha256(source.get(FIXTURE, b"")).hexdigest() == FIXTURE_SHA256)
    for name in (
        "scripts/linux_trade_portal_control.py",
        "scripts/linux_trade_portal_data.py",
        "tests/support/journal_wait.py",
        "tests/contract/transport/tls_material.py",
        "tests/unit/marketdata/hubrig.py",
        "tests/unit/marketdata/test_trade_display_owner.py",
        "src/trader/marketdata/session.py",
        "src/trader/sys/service/server.py",
        "src/trader_dash/app.py",
        "src/trader_dash/server.py",
        "src/trader_dash/process_guard.py",
        "src/trader_dash/core.py",
        "src/trader_dash/pairing.py",
        "src/trader_domain/trade_display.py",
        "deps/locks/dash.lock",
    ):
        require(name in source)


def fresh_artifacts(
    source: dict[str, bytes], cache: Path, *, read: Callable[[Path, int], bytes]
) -> dict[str, bytes]:
    """Already pinned local wheels only; no resolver, download or provider call."""
    validate_source(source)
    directories = (
        cache / "integration/p6-core-trade-native-01a20b61/wheels",
        cache
        / (
            "continuation-20261024/p6-supervisor-runtime/image-integration-v1/"
            "l10-bundle-v1/locked-arm64-wheelhouse/wheels"
        ),
    )
    result = {}
    for name in WHEELS:
        candidates = [root / name for root in directories if (root / name).is_file()]
        require(bool(candidates))
        path = candidates[0]
        before = path.lstat()
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
        require(0 < before.st_size <= MAX_WHEEL)
        data = read(path, MAX_WHEEL)
        wheel_files(name, data)
        require(_identity(path.lstat()) == _identity(before))
        result[name] = data
    result.update(_default_module().fresh_artifacts(source, cache, read=read))
    return result


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _drop(role: str, parent: int) -> None:
    """Literal production identities/groups; no caller UID or arbitrary command API."""
    require(role in ROLES)
    uid, gid, groups = ROLES[role]
    libc = ctypes.CDLL(None, use_errno=True)
    os.setsid()
    require(libc.prctl(1, signal.SIGKILL, 0, 0, 0) == 0)
    require(os.getppid() == parent)
    for capability in range(64):
        result = libc.prctl(24, capability, 0, 0, 0)
        require(result == 0 or ctypes.get_errno() == errno.EINVAL)
    require(libc.prctl(47, 4, 0, 0, 0) == 0)
    os.setgroups(list(groups))
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)
    # UID transition clears PDEATHSIG; install again after entering the real role.
    require(libc.prctl(1, signal.SIGKILL, 0, 0, 0) == 0)
    require(os.getppid() == parent)
    require(os.getresuid() == (uid,) * 3 and os.getresgid() == (gid,) * 3)
    require(os.getgroups() == list(groups))
    _caps()


def _fds() -> set[int]:
    result = set()
    for name in os.listdir("/proc/self/fd"):  # noqa: PTH208 -- Held native descriptor or transient proc FD inventory.
        descriptor = int(name)
        try:
            os.fstat(descriptor)
        except OSError as error:
            require(error.errno == errno.EBADF)
        else:
            result.add(descriptor)
    return result


def _expected_child(role: str) -> dict[str, object]:
    require(role in ROLES)
    uid, gid, groups = ROLES[role]
    return {
        "role": role,
        "uid": [uid] * 3,
        "gid": [gid] * 3,
        "groups": list(groups),
        "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
        "nnp": 1,
        "session_owned": True,
        "fd_cleanup": True,
        "observations": ROLE_RESULTS[role],
    }


def _child(role: str) -> None:
    require(sys.platform == "linux" and os.uname().machine == "aarch64")
    require(sys.version_info[:3] == (3, 14, 8) and role in ROLES)
    require(
        sys.flags.isolated == 1 and sys.flags.no_site == 1 and sys.flags.dont_write_bytecode == 1
    )
    uid, gid, groups = ROLES[role]
    require(os.getresuid() == (uid,) * 3 and os.getresgid() == (gid,) * 3)
    require(os.getgroups() == list(groups))
    require(os.getsid(0) == os.getpid() == os.getpgrp())
    caps = _caps()
    require(_fds() == ({0, 1, 2, 4, 5, 6, GO_FD} if role == "deploy" else {0, 1, 2, 4, 5, GO_FD}))
    require(os.write(REPORT_FD, b"R") == 1)
    require(os.read(GO_FD, 1) == b"G")
    os.close(GO_FD)
    sys.path[:0] = [
        str(PUBLIC_PREFIX / "packages"),
        str(PUBLIC_PREFIX / "source/src"),
        str(PUBLIC_PREFIX / "source"),
    ]

    fixture = importlib.import_module("tests.unit.service.trade_portal_native_controls")

    observations = asyncio.run(fixture.run_role(cast("Any", role)))
    require(observations == ROLE_RESULTS[role])
    require(_fds() == {0, 1, 2, 4})
    require(os.getgroups() == list(groups))
    require(_caps() == caps and os.getresuid() == (uid,) * 3 and os.getresgid() == (gid,) * 3)
    report = canonical(_expected_child(role))
    require(len(report) <= MAX_REPORT and os.write(REPORT_FD, report) == len(report))


def _witness(custody: Any, pid: int, role: str, pidfd: int) -> dict[str, object]:  # noqa: ANN401 -- Fixed protected Gate module interface; no caller module API.
    """Held direct-child birth/pidfd; ready gate prevents early success exit."""
    require(role in ROLES and not select.select([pidfd], [], [], 0)[0])
    proc = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        parent, birth = custody._RoleChildren._record(proc, pid)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
        require(parent == os.getpid() and birth > 0)
        fd = os.open(f"{pid}/status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=proc)
        try:
            raw = os.read(fd, 65537)
            require(len(raw) <= PROC_STATUS_LIMIT and not os.read(fd, 1))
        finally:
            os.close(fd)
        required = {
            "Uid",
            "Gid",
            "Groups",
            "NoNewPrivs",
            "CapInh",
            "CapPrm",
            "CapEff",
            "CapBnd",
            "CapAmb",
        }
        fields = {}
        for line in raw.decode("utf-8", "surrogateescape").split("\n"):
            key, separator, value = line.partition(":")
            if key in required:
                require(bool(separator) and key not in fields and value.isascii())
                fields[key] = value.strip()
        require(set(fields) == required)
        uid, gid, groups = ROLES[role]
        require([int(x) for x in fields["Uid"].split()] == [uid] * 4)
        require([int(x) for x in fields["Gid"].split()] == [gid] * 4)
        require([int(x) for x in fields["Groups"].split()] == list(groups))
        require(fields["NoNewPrivs"] == "1")
        require(all(int(fields[key], 16) == 0 for key in required if key.startswith("Cap")))
        require(custody._RoleChildren._record(proc, pid) == (parent, birth))  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
        require(os.getsid(pid) == pid == os.getpgid(pid))
        require(not select.select([pidfd], [], [], 0)[0])
        return {
            "role": role,
            "pid": pid,
            "start_ticks": birth,
            "uid": uid,
            "gid": gid,
            "groups": list(groups),
        }
    finally:
        os.close(proc)


def _launch(
    custody: Any,  # noqa: ANN401 -- Original protected Gate custody module.
    role: str,
    controls: tuple[int, ...],
) -> tuple[int, int, int, dict[str, object]]:
    import fcntl  # noqa: PLC0415 -- Native-only FD duplication; host artifact loading stays portable.

    require(role in ROLES and len(controls) == (2 if role == "deploy" else 1))
    data = _data_module()
    reader = writer = go_reader = go_writer = pidfd = -1
    try:
        reader, writer = os.pipe2(os.O_CLOEXEC)
        go_reader, go_writer = os.pipe2(os.O_CLOEXEC)
        parent = os.getpid()
        pid = os.fork()
        if pid == 0:
            try:
                duplicates = [
                    fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 16)
                    for fd in (writer, *controls, go_reader)
                ]
                targets = (4, 5, 6, GO_FD) if role == "deploy" else (4, 5, GO_FD)
                for original, target in zip(duplicates, targets, strict=True):
                    os.dup2(original, target, inheritable=True)
                for fd in _fds() - {0, 1, 2, *targets}:
                    os.close(fd)
                _drop(role, parent)
                os.chdir("/")
                os.execve(  # noqa: S606 -- Fixed isolated system Python and three literal child modes.
                    sys.executable,
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-B",
                        str(PUBLIC_PREFIX / "source/scripts/linux_trade_portal_control.py"),
                        "--" + role,
                    ],
                    {
                        "PATH": "/usr/bin:/bin",
                        "LANG": "C.UTF-8",
                        "LC_ALL": "C.UTF-8",
                        "HOME": "/",
                        "PYTHONHASHSEED": "0",
                    },
                )
            finally:
                os._exit(1)
        closing, writer = writer, -1
        os.close(closing)
        closing, go_reader = go_reader, -1
        os.close(closing)
        pidfd = os.pidfd_open(pid, 0)
        custody._ready(reader, 3)  # noqa: SLF001 -- Original protected Root readiness boundary.
        require(os.read(reader, 1) == b"R")
        witness = _witness(custody, pid, role, pidfd)
        closing, pidfd = pidfd, -1
        os.close(closing)
        result = pid, reader, go_writer, witness
        reader = go_writer = -1  # Transfer only after witness and pidfd retirement both succeed.
        return result
    finally:
        data.close_descriptors(
            (reader, writer, go_reader, go_writer, pidfd), primary=sys.exception()
        )


def _export(custody: Any, source: dict[str, bytes], packages: dict[str, bytes]) -> None:  # noqa: ANN401 -- Fixed protected Gate module interface; no caller module API.
    """Public bytes in one NEW Root-owned prefix; original private source stays0700."""
    require(set(EXPORT_SOURCE).issubset(source))
    total = 0
    for group, rows in (("source", source), ("packages", packages)):
        root = PUBLIC_PREFIX / group
        root.mkdir(mode=0o755)
        for relative, data in rows.items():
            custody._role_active(3)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
            path = PurePosixPath(relative)
            if group == "source":
                if relative not in EXPORT_SOURCE:
                    continue
                require(not (path.name.startswith("bootstrap") and path.suffix == ".toml"))
            require(
                not path.is_absolute() and all(part not in {"", ".", ".."} for part in path.parts)
            )
            target = root / relative
            target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            with target.open("xb") as stream:
                require(stream.write(data) == len(data))
            target.chmod(0o444)
            total += len(data)
            require(total <= 2 * MAX_EXPANDED)
        for directory, children, _files in root.walk(top_down=False):
            for child in children:
                (directory / child).chmod(0o555)
        root.chmod(0o555)


def prove_removed(_directory: int) -> None:
    for raw, _uid, _gid, _mode in PREFIXES:
        try:
            Path(raw).lstat()
        except FileNotFoundError:
            continue
        raise RuntimeError("TRADE_PORTAL_PREFIX_RETIREMENT_UNCONFIRMED")
    _data_module().prove_restored(_directory)


def _data_module() -> Any:  # noqa: ANN401 -- Fixed protected native resource helper.
    path = Path(__file__).with_name("linux_trade_portal_data.py")
    spec = importlib.util.spec_from_file_location("_closed_trade_portal_data", path)
    require(spec is not None and spec.loader is not None)
    if spec is None or spec.loader is None:
        raise RuntimeError("TRADE_PORTAL_DATA_HELPER_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _default_module() -> Any:  # noqa: ANN401 -- Fixed source companion, as with the original data helper.
    name = "_linux_default_ca_control"
    module = sys.modules.get(name)
    if module is None:
        specification = importlib.util.spec_from_file_location(
            name, Path(__file__).with_name("linux_default_ca_control.py")
        )
        if specification is None or specification.loader is None:
            raise RuntimeError("DEFAULT_CA_FIXED_COMPANION_UNAVAILABLE")
        module = importlib.util.module_from_spec(specification)
        sys.modules[name] = module
        specification.loader.exec_module(module)
    return module


def payload_pins() -> dict[str, str]:
    return {**WHEELS, **_default_module().BOOTSTRAP_PINS}


def _retire_graph(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- One finite retirement lifetime mechanically extracted from run.
    custody: Any,  # noqa: ANN401 -- Original protected resource module/owner interface.
    data: Any,  # noqa: ANN401 -- Original protected resource module/owner interface.
    *,
    signals: Any,  # noqa: ANN401 -- Original protected resource module/owner interface.
    owner: Any,  # noqa: ANN401 -- Original protected resource module/owner interface.
    window: Any,  # noqa: ANN401 -- Original protected resource module/owner interface.
    prefixes: list[Any],
    children: list[tuple[str, int, int, int, dict[str, object]]],
    sockets: list[socket.socket],
    parents: dict[str, int],
    payload: int,
    directory: int,
    primary: BaseException | None,
    default_layout: Any = None,  # noqa: ANN401 -- Same actual original resource owner, not a replacement registry.
) -> dict[str, object] | None:
    cleanup = -1
    window_report = None
    errors: list[BaseException] = []
    if signals is not None:
        signals.retiring = True
    try:
        cleanup = 3 if primary is None else custody._timer(2)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
    except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup and preserve the actual primary.
        errors.append(error)
    if owner is not None:
        try:
            owner.retire(cleanup)
        except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup and preserve the actual primary.
            errors.append(error)
    if not errors and default_layout is not None:
        try:
            default_layout.retire(owner, cleanup)
        except BaseException as error:  # noqa: BLE001 -- Keep original owner/debt until every fresh prefix can retire.
            errors.append(error)
    if default_layout is not None:
        try:
            default_layout.close()
        except BaseException as error:  # noqa: BLE001 -- Attempt all independent FD cleanup and preserve the initiating error.
            errors.append(error)
    # Never seal/unlink fixed state while descendant retirement remains uncertain.
    if not errors:
        for prefix, (_raw, uid, _gid, _mode) in reversed(
            list(zip(prefixes, PREFIXES, strict=False))
        ):
            if prefix.created:
                try:
                    data.retire_fresh_prefix(prefix, custody, cleanup, uid)
                except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup and preserve the actual primary.
                    errors.append(error)
    for peer in sockets:
        try:
            peer.close()
        except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup and preserve the actual primary.
            errors.append(error)
    for prefix in prefixes:
        try:
            prefix.close()
        except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup and preserve the actual primary.
            errors.append(error)
    descriptors = [fd for _role, _pid, reader, go, _witness in children for fd in (reader, go)]
    for fd in (
        *descriptors,
        *parents.values(),
        payload,
        directory,
    ):
        if fd >= 0:
            try:
                os.close(fd)
            except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup and preserve the actual primary.
                errors.append(error)
    # Retain the original data inode FD until restoration. All case children,
    # prefix FDs, report FDs and temporary parent FDs have retired first.
    if window is not None:
        if not errors:
            try:
                window.restore(timer=cleanup)
                window_report = window.report()
            except BaseException as error:  # noqa: BLE001 -- Unknown restore remains debt under the Root fence.
                errors.append(error)
        try:
            window.close()
        except BaseException as error:  # noqa: BLE001 -- Never retry an ambiguous numeric FD close.
            errors.append(error)
    if cleanup >= 0 and cleanup != TIMER_FD:
        try:
            os.close(cleanup)
        except BaseException as error:  # noqa: BLE001 -- Close the owned restoration timer once, retaining unknown debt.
            errors.append(error)
    if signals is not None:
        try:
            signals.close()
        except BaseException as error:  # noqa: BLE001 -- Attempt all owned cleanup and preserve the actual primary.
            errors.append(error)
    if errors:
        if primary is None:
            raise RuntimeError("TRADE_PORTAL_RETIREMENT_UNCONFIRMED") from BaseExceptionGroup(
                "retirement", errors
            )
        primary.add_note("TRADE_PORTAL_RETIREMENT_UNCONFIRMED")
        for cleanup_error in errors:
            primary.add_note(type(cleanup_error).__name__)
        raise primary from BaseExceptionGroup("retirement", errors)
    return cast("dict[str, object] | None", window_report)


def _control_socketpairs() -> tuple[socket.socket, socket.socket, socket.socket, socket.socket]:
    data = _data_module()  # Acquire the independent close primitive before any live sockets.
    peers: list[socket.socket] = []
    try:
        core, deploy_core = socket.socketpair()
        peers.extend((core, deploy_core))
        portal, deploy_portal = socket.socketpair()
        peers.extend((portal, deploy_portal))
        return core, deploy_core, portal, deploy_portal  # noqa: TRY300 -- Transfer all four only after complete acquisition.
    except BaseException:
        data.close_descriptors((), peers=tuple(peers), primary=sys.exception())
        raise


AUXILIARY_RESULTS = {
    "data_window": {"profile": "OFFICIAL_NATIVE_ROOT_REQUIRED", "cases": 4},
    "inherited_tls": {
        "profile": "OFFICIAL_NATIVE_ROOT_REQUIRED",
        "cases": 6,
        "Portal_uid": 1002,
        "Root_uid": 0,
    },
}


def _auxiliary_modules() -> tuple[ModuleType, ModuleType]:
    """Exactly two protected captured files, independent of cached public tests packages."""
    work = Path(__file__).absolute().parent.parent
    modules = []
    for name, relative in (
        ("_closed_trade_portal_scaffold", "tests/unit/scaffold/test_linux_trade_portal_control.py"),
        ("_closed_trade_portal_inherited_tls", "tests/unit/dash/test_server_inherited_tls.py"),
    ):
        specification = importlib.util.spec_from_file_location(name, work / relative)
        if specification is None or specification.loader is None:
            raise RuntimeError("TRADE_PORTAL_FIXED_AUXILIARY_UNAVAILABLE")
        module = importlib.util.module_from_spec(specification)
        sys.modules[specification.name] = module
        specification.loader.exec_module(module)
        modules.append(module)
    return modules[0], modules[1]


def _root_auxiliary_controls(custody: Any, data: Any, work: Path) -> dict[str, object]:  # noqa: ANN401 -- Fixed protected original Root resources, never a caller program/path API.
    """The same fixed native case: four actual directory controls plus reviewed FD7 program."""
    require(sys.platform == "linux" and os.uname().machine == "aarch64")
    require(os.getresuid() == (0,) * 3 and os.getresgid() == (0,) * 3)
    before = _fds()
    saved_path = sys.path[:]
    home = PUBLIC_PREFIX / "native-controls"
    home.mkdir(mode=0o700)
    try:
        # Root may read its protected captured source; UID1002 children receive only
        # the already declared public export paths inside the reviewed fixed SCRIPT.
        sys.path[:0] = [str(work), str(PUBLIC_PREFIX / "packages"), str(work / "src")]
        windows, tls = _auxiliary_modules()
        custody._role_active(3)  # noqa: SLF001 -- Fixed source loading cannot stale the original effect frontier.
        directories = home / "data-window"
        inherited = home / "inherited-tls"
        directories.mkdir(mode=0o700)
        inherited.mkdir(mode=0o700)
        result = {
            "data_window": windows.run_native_data_controls(directories, data, custody),
            "inherited_tls": tls.run_native_fd7_controls(inherited),
        }
        require(result == AUXILIARY_RESULTS)
        require(_fds() == before)
        custody._role_uid_preabsence(frozenset({1000, 1001, 1002, 1003}))  # noqa: SLF001 -- Every auxiliary child must actually retire before the graph starts.
        return result
    finally:
        sys.path[:] = saved_path


def run() -> dict[str, Any]:  # noqa: PLR0912, PLR0915, C901 -- One protected native ownership and retirement lifetime.
    """Protected original Gate only; no Root CLI entry or replacement native timer."""
    custody = cast("Any", sys.modules.get("_governed_installed_role_control"))
    require(custody is not None and sys.platform == "linux" and os.uname().machine == "aarch64")
    require(os.getresuid() == (0,) * 3 and os.getresgid() == (0,) * 3)
    require(sys.version_info[:3] == (3, 14, 8))
    custody._role_active(3)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
    work = Path(__file__).absolute().parent.parent
    base = work.parent.parent
    require(work == Path.cwd() / "work" and work == base / "source/work")
    require(base.parent == Path("/scratch/linux-gate-installed-role"))
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name))
    directory = payload = -1
    data = None
    signals = owner = window = None
    window_report = None
    default_layout = None
    default_report = None
    parents: dict[str, int] = {}
    prefixes: list[Any] = []
    children: list[tuple[str, int, int, int, dict[str, object]]] = []
    sockets: list[socket.socket] = []
    try:
        signals = custody._RoleSignals()  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        raw_document = custody._role_file_bytes(  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
            directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT
        )
        document = payload_document(raw_document)
        source = custody._role_source_census(work, document, 3)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
        validate_source(source)
        require(set(os.listdir(payload)) == set(payload_pins()))  # noqa: PTH208 -- Held native descriptor or transient proc FD inventory.
        packages: dict[str, bytes] = {}
        artifacts = {}
        for name, wheel_pin in WHEELS.items():
            data = custody._role_file_bytes(payload, name, MAX_WHEEL)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
            members = wheel_files(name, data)
            require(not packages.keys() & members.keys())
            packages.update(members)
            require(sum(map(len, packages.values())) <= MAX_EXPANDED)
            require(document["artifacts"][name] == {"sha256": wheel_pin, "size": len(data)})
            artifacts[name] = data
        for artifact_name, artifact_pin in _default_module().BOOTSTRAP_PINS.items():
            artifact_data = custody._role_file_bytes(payload, artifact_name, MAX_WHEEL)  # noqa: SLF001 -- Original protected artifact reader.
            require(hashlib.sha256(artifact_data).hexdigest() == artifact_pin)
            require(
                document["artifacts"][artifact_name]
                == {"sha256": artifact_pin, "size": len(artifact_data)}
            )
            artifacts[artifact_name] = artifact_data
        custody._role_uid_preabsence(frozenset({1000, 1001, 1002, 1003}))  # noqa: SLF001 -- All actual users of the temporary directory window must be absent.
        owner = custody._RoleChildren()  # noqa: SLF001 -- Includes the metadata-only UID1000 reader under the original owner/timer.
        data = _data_module()
        data.retirement_capabilities()
        # Check all other fixed destinations before changing any /data metadata.
        for raw, _uid, _gid, _mode in PREFIXES:
            path = Path(raw)
            if path.parent == Path("/data"):
                continue
            if str(path.parent) not in parents:
                parents[str(path.parent)] = custody._role_parent(path.parent)  # noqa: SLF001 -- Original protected parent anchor.
            try:
                os.stat(path.name, dir_fd=parents[str(path.parent)], follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise RuntimeError("TRADE_PORTAL_PREFIX_ALREADY_EXISTS")
        window = data.DataWindow.fixed(custody)
        custody._role_write(  # noqa: SLF001 -- Original Root fence writes the before witness.
            directory, data.BEFORE_NAME, canonical(window.before_record()), 0o444, 3
        )
        custody._role_uid_preabsence(frozenset({1000, 1001, 1002, 1003}))  # noqa: SLF001 -- Reader has been genuinely reaped; recheck custody before mutation.
        window.activate()
        # Complete preabsence before creating any fixed prefix.
        for raw, _uid, _gid, _mode in PREFIXES:
            path = Path(raw)
            if str(path.parent) not in parents:
                require(path.parent == Path("/data"))  # /run was held before the window.
                parents[str(path.parent)] = window.active_parent()
            parent = parents[str(path.parent)]
            try:
                os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise RuntimeError("TRADE_PORTAL_PREFIX_ALREADY_EXISTS")
            prefixes.append(custody._OwnedPrefix(parent, path.name))  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
        for index, (prefix, (raw, uid, gid, mode)) in enumerate(
            zip(prefixes, PREFIXES, strict=True)
        ):
            prefix.create()
            custody._role_write(  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
                directory,
                f"trade-portal-prefix-{index}.json",
                canonical({"path": raw, "identity": prefix.identity}),
                0o444,
                3,
            )
            os.fchown(prefix.fd, uid, gid)
            os.fchmod(prefix.fd, mode)
            info = os.fstat(prefix.fd)
            prefix.root_attributes = info.st_mode, info.st_uid, info.st_gid
            prefix.check_root()
        _export(custody, source, packages)
        saved_path = sys.path[:]
        try:
            sys.path[:0] = [
                str(PUBLIC_PREFIX / "source"),
                str(PUBLIC_PREFIX / "packages"),
                str(PUBLIC_PREFIX / "source/src"),
            ]
            default_layout = _default_module().NativeDefaultLayout(
                custody, data, parents, prefixes[0], directory
            )
            default_layout.create(source, artifacts, base)
            default_report = default_layout.run()
            require(_default_module().valid_report(default_report))
            print(
                "VALIDATED_PUBLIC_DEFAULT_REPORT " + canonical(default_report).decode("ascii"),
                flush=True,
            )
            custody._role_active(3)  # noqa: SLF001 -- Fresh original deadline after the bounded public log write.
            custody._role_uid_preabsence(frozenset({1010}))  # noqa: SLF001 -- All actual issuer children retired before Graph starts.
        finally:
            sys.path[:] = saved_path
        auxiliary = _root_auxiliary_controls(custody, data, work)
        core, deploy_core, portal, deploy_portal = _control_socketpairs()
        sockets.extend((core, deploy_core, portal, deploy_portal))
        for role, controls in (
            ("core", (core.fileno(),)),
            ("portal", (portal.fileno(),)),
            ("deploy", (deploy_core.fileno(), deploy_portal.fileno())),
        ):
            pid, reader, go, witness = _launch(custody, role, controls)
            children.append((role, pid, reader, go, witness))
        for peer in sockets:
            peer.close()
        sockets.clear()
        # Native witness for every child precedes any product import/effect in those children.
        for _role, _pid, _reader, go, _witness in children:
            require(os.write(go, b"G") == 1)
        reports = {}
        for role, pid, reader, _go, _witness in children:
            chunks = []
            size = 0
            while True:
                custody._ready(reader, 3)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
                block = os.read(reader, 4096)
                if not block:
                    break
                size += len(block)
                require(size <= MAX_REPORT)
                chunks.append(block)
            require(custody._wait(pid, 3) == 0)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
            raw_report = b"".join(chunks)
            report = json.loads(raw_report, object_pairs_hook=_pairs)
            require(report == _expected_child(role) and raw_report == canonical(report))
            reports[role] = report
        require(custody._role_source_census(work, document, 3) == source)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
        require(
            all(
                custody._role_file_bytes(payload, name, MAX_WHEEL) == data  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
                for name, data in artifacts.items()
            )
        )
        require(
            custody._role_file_bytes(directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
            == raw_document
        )
    finally:
        window_report = _retire_graph(
            custody,
            data,
            signals=signals,
            owner=owner,
            window=window,
            prefixes=prefixes,
            children=children,
            sockets=sockets,
            parents=parents,
            payload=payload,
            directory=directory,
            primary=sys.exception(),
            default_layout=default_layout,
        )
    require(signals is not None and not signals.interrupted)
    custody._role_active(3)  # noqa: SLF001 -- Original protected native FD/child/prefix custody primitive.
    require(window_report is not None)
    return {
        "format": FORMAT,
        "case": CASE,
        "source_head": document["head"],
        "source_sha256": document["source_sha256"],
        "source_files": len(source),
        "fixture_sha256": FIXTURE_SHA256,
        "payload_files": len(payload_pins()),
        "roles": reports,
        "auxiliary_controls": auxiliary,
        "default_ca_control": default_report,
        "data_window": window_report,
        "native_witnesses": [row[4] for row in children],
        "cleanup": "COMPLETE",
        "source_before_after_held": True,
        "production_release_accepted": False,
        "default_boot_accepted": False,
        "paper_accepted": False,
        "phase_accepted": False,
    }


def findings(result: dict[str, Any], inputs: dict[str, Any], pins: dict[str, str]) -> list[str]:  # noqa: PLR0911 -- Fail-fast closed external native evidence grammar.
    failure = ["native Core/Hub/paired Portal control evidence incomplete or mismatched"]
    report = result.get("root_control")
    if (
        type(report) is not dict
        or result.get("complete") is not True
        or result.get("machine") != "aarch64"
    ):
        return failure
    if result.get("root_control_source") != pins:
        return failure
    if not valid_data_window(report.get("data_window")) or not _default_module().valid_report(
        report.get("default_ca_control")
    ):
        return failure
    expected = {
        "format": FORMAT,
        "case": CASE,
        "source_head": inputs.get("head"),
        "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"),
        "fixture_sha256": FIXTURE_SHA256,
        "payload_files": len(payload_pins()),
        "roles": {role: _expected_child(role) for role in ROLES},
        "auxiliary_controls": AUXILIARY_RESULTS,
        "default_ca_control": report.get("default_ca_control"),
        "data_window": report["data_window"],
        "cleanup": "COMPLETE",
        "source_before_after_held": True,
        "production_release_accepted": False,
        "default_boot_accepted": False,
        "paper_accepted": False,
        "phase_accepted": False,
    }
    witnesses = report.get("native_witnesses")
    if type(witnesses) is not list or len(witnesses) != len(ROLES):
        return failure
    identities = set()
    for witness, (role, (uid, gid, groups)) in zip(witnesses, ROLES.items(), strict=True):
        if type(witness) is not dict or set(witness) != {
            "role",
            "pid",
            "start_ticks",
            "uid",
            "gid",
            "groups",
        }:
            return failure
        if (witness["role"], witness["uid"], witness["gid"], witness["groups"]) != (
            role,
            uid,
            gid,
            list(groups),
        ):
            return failure
        if any(
            type(witness[key]) is not int or witness[key] <= 0 for key in ("pid", "start_ticks")
        ):
            return failure
        identities.add(witness["pid"])
    if len(identities) != len(ROLES):
        return failure
    expected["native_witnesses"] = witnesses
    steps = result.get("steps")
    if type(steps) is not dict or set(steps) != {"snapshot", "root-control", "snapshot-after"}:
        return failure
    if any(
        type(row) is not dict or type(row.get("exit")) is not int or row["exit"] != 0
        for row in steps.values()
    ):
        return failure
    return [] if canonical(report) == canonical(expected) else failure


DATA_ENTRY_LIMIT = 256
NAMESPACE_ID_FIELDS = 2


def valid_data_window(value: object) -> bool:  # noqa: C901, PLR0911, PLR0912 -- Fail closed on each external receipt field.
    """External receipt grammar only; DATA decoding establishes no live native fact."""
    if type(value) is not dict or set(value) != {
        "before",
        "after",
        "ownership_window_applied",
        "entries_preserved",
        "restored",
        "ctime_changed",
    }:
        return False
    if value["entries_preserved"] is not True or value["restored"] is not True:
        return False
    before, after = value["before"], value["after"]
    if type(before) is not dict or set(before) != {
        "stat",
        "disposition",
        "xattr_names",
        "entry_count",
        "entry_metadata_sha256",
        "reader_witness",
    }:
        return False
    first = before["stat"]
    fields = {"dev", "ino", "uid", "gid", "mode", "ctime_ns"}
    for row in (first, after):
        if type(row) is not dict or set(row) != fields:
            return False
        if any(type(number) is not int or number < 0 for number in row.values()):
            return False
    if any(first[key] != after[key] for key in fields - {"ctime_ns"}):
        return False
    disposition = before["disposition"]
    states = {
        "ROOT_SAFE": (0, 0, stat.S_IFDIR | 0o755),
        "LEGACY": (1000, 1000, stat.S_IFDIR | 0o750),
    }
    if type(disposition) is not str or disposition not in states:
        return False
    if (first["uid"], first["gid"], first["mode"]) != states[disposition]:
        return False
    if value["ownership_window_applied"] is not (disposition == "LEGACY"):
        return False
    if value["ctime_changed"] is not (first["ctime_ns"] != after["ctime_ns"]):
        return False
    if type(before["xattr_names"]) is not list or before["xattr_names"]:
        return False
    if type(before["entry_count"]) is not int or not 0 <= before["entry_count"] <= DATA_ENTRY_LIMIT:
        return False
    pin = before["entry_metadata_sha256"]
    if type(pin) is not str or re.fullmatch(r"[0-9a-f]{64}", pin) is None:
        return False
    reader = before["reader_witness"]
    if reader is None:
        return True
    if type(reader) is not dict or set(reader) != {
        "pid",
        "start_ticks",
        "uid",
        "gid",
        "groups",
        "nnp",
        "session_owned",
        "caps",
        "namespaces",
    }:
        return False
    if any(type(reader[key]) is not int or reader[key] <= 0 for key in ("pid", "start_ticks")):
        return False
    if reader["uid"] != [1000] * 4 or reader["gid"] != [1000] * 4 or reader["groups"] != []:
        return False
    if type(reader["nnp"]) is not int or reader["nnp"] != 1 or reader["session_owned"] is not True:
        return False
    caps = reader["caps"]
    if type(caps) is not dict or set(caps) != {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"}:
        return False
    if any(type(number) is not int or number != 0 for number in caps.values()):
        return False
    namespaces = reader["namespaces"]
    if type(namespaces) is not dict or set(namespaces) != {
        "user",
        "mnt",
        "pid",
        "net",
        "ipc",
        "uts",
        "cgroup",
    }:
        return False
    return all(
        type(row) is list
        and len(row) == NAMESPACE_ID_FIELDS
        and all(type(number) is int and number >= 0 for number in row)
        for row in namespaces.values()
    )


if __name__ == "__main__":
    require(len(sys.argv) == CHILD_ARG_COUNT and sys.argv[1] in {"--core", "--portal", "--deploy"})
    _child(sys.argv[1].removeprefix("--"))
