"""Read retained immutable source and raw results only; no project imports or execution."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/KR6-FOUNDATION-INTEGRATED"
OUT = ROOT / ".cache/continuation-20261024/kr6-foundation/final-gate-integrated"
SOURCE = ARCHIVE / "source"
RAW = SOURCE / ".cache/linux-gate/KR6-FOUNDATION-FINAL/run-0001"
HEAD = "b3dd4a80aba49f4da64a8138f1d7149b4fb779fa"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path: Path) -> dict[str, object]:
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path), "bytes": path.stat().st_size}


def main() -> None:
    manifest = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
    result_path = ARCHIVE / "gate-KR6-FOUNDATION-FINAL-result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    summary = json.loads((RAW / "summary.json").read_text(encoding="utf-8"))
    failures = json.loads((RAW / "failures.json").read_text(encoding="utf-8"))["failures"]
    assert manifest["head"] == result["head"] == HEAD
    assert len(manifest["files"]) == 1291
    assert result["exit"] == 1 and result["source_unchanged"] is True
    assert digest(ARCHIVE / "gate-KR6-FOUNDATION-FINAL.log") == result["log_sha256"]
    assert summary["verdict"] == "RED"
    fresh = [row for row in failures if row["id"].startswith("tests/unit/ctl/test_stage_a_wiring.py::")]
    assert len(fresh) == len({row["id"] for row in fresh}) == 6
    ranges = {
        "test_native_stage_a_refuses_changed_original_readers_before_any_donor_call[series_facts-class]": ("B", 619, 688),
        "test_native_stage_a_rechecks_private_configured_source_after_heavy_work[after-configuration-active]": ("B", 689, 755),
        "test_native_stage_a_rechecks_private_configured_source_after_heavy_work[after-derive-active]": ("B", 756, 795),
        "test_native_stage_a_normalizes_existing_owner_storage_preflight_without_descriptor_call": ("B", 796, 860),
        "test_native_stage_a_rejects_foreign_genuine_configuration_owner_before_read[owner-repository]": ("A", 619, 720),
        "test_native_stage_a_refuses_native_proxy_registry_key_before_hash_or_equality_callbacks": ("A", 721, 784),
    }
    rows = []
    for row in fresh:
        name = row["id"].split("::", 1)[1]
        leg, first, last = ranges[name]
        assert leg == row["leg"]
        log = RAW / f"pytest-{leg}.log"
        text = log.read_text(encoding="utf-8").splitlines()
        assert name in text[first - 1]
        extract = OUT / "traces" / f"{leg}-{name}.txt"
        extract.parent.mkdir(exist_ok=True)
        extract.write_text("\n".join(f"{i}: {text[i-1]}" for i in range(first, last + 1)) + "\n", encoding="utf-8")
        details = {"nodeid": row["id"], "leg": leg, "fingerprint": row["fingerprint"], "raw_log": pin(log), "raw_lines": [first, last], "extract": pin(extract)}
        if "after-derive-active" in name:
            details.update({
                "actual_leaf": "test_stage_a_wiring.py:768 assert changed == [True]; actual []",
                "observed": "pytest.raises(NativeStageAUnavailable) completed, but the original derive_inputs return callback did not append True",
                "causal_boundary": "Targeted after-derive mutation did not run. The saved trace does not record the caught early refusal message or its origin.",
                "inner_cause": "UNKNOWN from retained output; cannot infer clock, configuration, mapping, history, or producer-identity cause",
            })
        elif "owner-repository" in name:
            details.update({
                "actual_leaf": "src/trader/risk/paper_config.py:1963 PaperConfigurationUnavailable('native configuration preparation is not signing usable')",
                "observed": "_world:192 -> build_virtual_account_runtime:2699 -> _activate_initial_native:2113 -> prepare_config_activation:2279 -> _prepare",
                "causal_boundary": "Fails while constructing the first native world, before the owner/repository attack at test_stage_a_wiring.py:855 onward",
                "inner_cause": "The native bracket check disjunction failed: selected index absent, selection unstable, state/reasons unstable, or before/after estimate not signing usable. Individual term/estimate/reasons are NOT in saved output.",
            })
        else:
            report_line = next(line for line in text[first-1:last] if line.startswith("E           AssertionError: HistoryReport("))
            details.update({
                "actual_leaf": "tests/unit/ctl/test_stage_a_wiring.py:263 assert report.complete, report",
                "observed_report": report_line.removeprefix("E           AssertionError: "),
                "causal_boundary": "_world.load history preparation fails before the named attack or ownership assertion is installed",
                "inner_cause": "Native HistoryBootstrap stops after 20 local BUDGET_REFUSED attempts for a page; specific refusal rule is NOT preserved in report (samples=()). Not sufficient evidence of quota exhaustion.",
            })
        rows.append(details)
    source_paths = [
        "tests/unit/ctl/test_stage_a_wiring.py", "tests/unit/ctl/test_paper_guard_wiring.py",
        "src/trader/admin/ctl/virtual_account.py", "src/trader/admin/ctl/market_source.py",
        "src/trader/admin/ctl/market_real_wiring.py", "src/trader/risk/paper_config.py",
        "src/trader/marketdata/history.py", "src/trader/adapters/binance/market_client.py",
        "src/trader/adapters/binance/adapter.py", "src/trader_domain/clock.py",
        "src/trader/adapters/kraken/outcomes.py", "src/trader/adapters/kraken/budget.py",
    ]
    source_pins = {}
    for relative in source_paths:
        actual = digest(SOURCE / relative)
        assert actual == manifest["files"][relative]
        source_pins[relative] = actual
    receipt = {
        "schema": "bounded-native-terminal-triage-v1",
        "status": "TERMINAL_RED_SIX_NEW_FAILURES_SAVED_TRACE_TRIAGE_COMPLETE_INNER_CAUSES_OPEN",
        "head": HEAD, "source_file_count": 1291,
        "source_unchanged": True, "source_unchanged_authority": pin(result_path),
        "manifest": pin(ARCHIVE / "manifest.json"),
        "archive_sha256": "43126c43ecd87dbb7d28249557bdf954b3bf62ff2243bb5fe6262bcce15aa6f3",
        "official_log": pin(ARCHIVE / "gate-KR6-FOUNDATION-FINAL.log"),
        "wrapper_result": pin(OUT / "launcher-result.json"),
        "raw_artifacts": {name: pin(RAW / name) for name in ["summary.json", "failures.json", "observed-ledger.json", "pytest-A.log", "pytest-B.log", "tools.log"]},
        "counts": summary["counts"], "image": summary["image"], "new_unique_failures": 6,
        "new_rows": rows, "reviewed_source_pins": source_pins,
        "source_only_conclusions": [
            "HistoryBootstrap._judge history.py:597-602 maps repeated BUDGET_REFUSED to BUDGET_EXHAUSTED; label alone does not identify the original local condition.",
            "BinanceMarketClient._exchange_time market_client.py:660-670 maps ClockOffsetUnavailableError to BUDGET_REFUSED with CLOCK_RETRY_NS=1e9. This is an alternative native cause, not proved as the actual cause by retained report.",
            "Actual pools are freshly default_budgets once per _world; four traces do not prove shared pool overflow. No external network/Cloudflare failure appears in these wire-only fixtures.",
            "Native Stage A may reject before derive_inputs; pytest.raises currently discards its message, so changed=[] cannot establish the exact earlier check.",
            "The configuration exception establishes native clock bracket rejection, not a reason to relax clock selection/age/uncertainty rules.",
            "No Kraken outcomes.py/budget.py frame appears in these six traces. Causal attribution to foundation modules is not established.",
        ],
        "next_minimal_scope_proposal": {
            "paths": ["tests/unit/ctl/test_stage_a_wiring.py"],
            "diagnostic_only": True,
            "report_failure": "Append existing market.diagnostics() fault/sample rules, current pool snapshot and actual clock estimate ONLY on report.complete failure.",
            "after_derive_failure": "Retain pytest.raises and every assertion, but bind caught exception and append its exact safe message/cause to changed==[True] failure context.",
            "preflight_failure": "If available in original caught traceback, append only the actual _prepare OffsetBracketObservation selected/stability/estimate scalar fields. No arbitrary locals/body/config dump.",
            "prohibited": ["no changed existing conditions", "no higher limits/deadlines/clock ages", "no forged facts", "no runtime fix based only on this trace", "no automatic rerun"],
        },
        "scope_limits": [
            "New trace extraction/static source reads only; no project imports, pytest, native/Docker execution, process changes, source/Git/docs changes, or retries.",
            "No accepted117 or mutation proof repeated. No full KR6 runtime claim. Full gate remains RED and PR10 merge is not qualified by this receipt.",
            "Known vault/Windows dependency failures and three collection errors remain recorded by the official ledger; not relabeled as new or independently re-diagnosed here.",
        ],
    }
    target = OUT / "terminal-review.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": digest(target), "status": receipt["status"], "new_unique_failures": 6}))


if __name__ == "__main__":
    main()
