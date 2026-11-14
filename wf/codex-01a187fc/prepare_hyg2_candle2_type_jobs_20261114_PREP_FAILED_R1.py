"""Prepare two independent frozen changed-file type jobs, without running Mypy."""
from pathlib import Path
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
xp = lambda p: Path(str(p) if str(p).startswith("\\\\?\\") else "\\\\?\\" + str(p))
digest = lambda b: hashlib.sha256(b).hexdigest()
hyg_dir = C / "genuine-quote-statistics-producer-r14-v1/default-native-consumer-v1/source-r14-v1/fresh-canonical-type6-r2-v1/actual-ah-i-failed4-triage-r17-v1/local-definition-proof-r2-v1"
hyg_raw = xp(hyg_dir / "SOURCE_FREEZE_LOCAL_DEFINITION_SUBSET_R2.json").read_bytes()
assert digest(hyg_raw) == "11b4b68aaeb4f3052c4f7f21b16d1d15f4020d862ab6447c52dcbc653bd81270"
hyg = json.loads(hyg_raw)
cf = C / "candle-completeness-observation-producer-preflight-v1/source-r1-v1"
candle_raw = xp(cf / "SOURCE_FREEZE_R1.json").read_bytes()
assert digest(candle_raw) == "69b687bd142a396a06361c94c3b2ec247447b38fa4b892b645951ae1fa6a6eb8"
candle = json.loads(candle_raw)
plans = [
    ("HYG_R2_FIRST_CHANGED2", ".cache/p5-hyg-r2-first-type2", digest(hyg_raw), {name: {"before_sha256": row["before_sha256"], "after_sha256": row["after_sha256"], "original_delivery_path": str(hyg_dir / "delivery-local-r2" / name)} for name, row in hyg["files"].items() if row["changed"]}),
    ("CANDLE_R1_STABLE_STORE_AND_STREAM_FIRST2", ".cache/p5-candle-r1-first-type2", digest(candle_raw), {name: {"before_sha256": candle["original"][name]["sha256"], "after_sha256": candle["files"][name]["sha256"], "original_delivery_path": str(Path(candle["delivery"]) / name)} for name in ("src/trader/marketdata/candle_store.py", "tests/unit/marketdata/test_candle_store_stream.py")}),
]
for label, relative, freeze_sha, shadows in plans:
    out = R / relative
    out.mkdir(exist_ok=False)
    short = out / "shadows"
    short.mkdir()
    for name, row in shadows.items():
        raw = xp(Path(row["original_delivery_path"])).read_bytes()
        assert digest(raw) == row["after_sha256"]
        p = short / Path(name).name
        assert len(str(p)) < 200 and not p.exists()
        p.write_bytes(raw)
        row["short_shadow_path"] = str(p)
    job = {"status": "READY_ROOT_REVIEWED_FIRST_ACTUAL_TYPES_UNRUN", "label": label, "source_freeze_sha256": freeze_sha, "output_directory": str(out), "targets": sorted(shadows), "shadows": shadows, "runtime": False, "phase5": "OPEN"}
    raw = json.dumps(job, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    (out / "JOB.json").write_bytes(raw)
    print(label, "JOB_SHA256", digest(raw), "TARGETS", len(shadows))
