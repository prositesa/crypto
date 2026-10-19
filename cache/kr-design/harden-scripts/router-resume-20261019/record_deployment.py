"""Record verified deployment facts without changing any deployed payload."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]

def main() -> None:
    after = json.loads((HERE/"after/snapshot.json").read_text(encoding="utf-8"))
    checks = json.loads((HERE/"after-runtime.json").read_text(encoding="utf-8"))
    manifest = json.loads((REPO/".cache/sync-router/manifest.json").read_text(encoding="utf-8"))
    matched = {}
    for entry in manifest["entries"]:
        path = REPO/".cache"/entry["src"].removeprefix("cache/")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert after["files"][entry["dst"]]["sha256"] == digest
        matched[entry["name"]] = digest
    assert all(row["exit"]==0 for row in checks["checks"].values())
    assert all(after["locks"][key].get("holders") for key in after["locks"] if key.startswith("/data/tape/"))
    receipt = {
        "status":"DEPLOYED_RUNTIME_VERIFIED_ACCEPTANCE_PENDING",
        "command":["C:/Python314/python.exe","-I","scripts/sync_state.py","deploy","--yes"],
        "exit":0,"deployed":["restart_recorder","start_recorder","tape_recorder","xv_tops"],
        "final_dry_run":{"exit":0,"stdout":"deploy: nothing to deploy"},
        "matched_files_sha256":matched,
        "linux_behavior_tests":{"venues":153,"recorder":199,"skips":0},
        "router_selftests":{"key_check":22,"venues":14,"tape":14,"xv":14},
        "live_processes":{k:v for k,v in after["locks"].items() if k.startswith("/data/tape/")},
        "evidence":["before/snapshot.json","after/snapshot.json","before-runtime.json","after-runtime.json",
                    "tests/results.json","initial-growth.json","venues-runtime-health.json"],
        "remaining":["captured-frame replay on arm64","first10min traffic all4 nonzero",
                     "first24h lag assessment","tune2fs unavailable; on-disk reservation count unverified"],
        "initial_live_p99_exception_ms":{"binance":20.265},
        "r10":"preserved unchanged; resume after router verification",
    }
    (HERE/"deployment-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    path=REPO/"docs/HANDOFF.md"
    text=path.read_text(encoding="utf-8")
    marker="## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
    note=("- ROUTER DEPLOYED 2026-10-19 12:25UTC, SAME session/claim. Four approved recorder files\n"
          "  installed ONLY through sync_state.py deploy --yes, exit0. Fresh before/after hashes\n"
          "  verified ALL9 manifest entries match; final deploy --dry-run: nothing to deploy.\n"
          "  Linux offline behavior suites:153 venues +199 recorder PASS, no skips. Router\n"
          "  selftests22/14/14/14 PASS. Tape PID10726 and fourXV PID10741/10755/10763/10770 hold\n"
          "  their own locks. All4 venues passed13/13 name checks and produce nonzero tops;\n"
          "  Kraken trades3.67MB/tickers132KB at12:26:41UTC. RC-KR2 already matched/healthy\n"
          "  and was not restarted. Public-data collection only; private Kraken NOT_CONNECTED.\n"
          "  Receipt .cache/kr-design/harden-scripts/router-resume-20261019/deployment-receipt.json.\n"
          "  RC-KR4 NOT accepted: pending captured-frame arm64 replay,10min traffic,24h lag;\n"
          "  initial Binance loop_p99 max20.265ms is retained, no false GREEN. Replay harness\n"
          "  and fresh raw13symbol captures in preparation; auto_deploy=false while staging.\n"
          "  /data NVMe ext4:755.75GB available,983.35GB total, statvfs excludes50.03GB for\n"
          "  unprivileged writer; tune2fs absent, on-disk reserved block count unverified.\n"
          "  R10 draft untouched. Continue router acceptance work then exact saved R10 step.\n\n")
    assert marker in text
    if "- ROUTER DEPLOYED 2026-10-19 12:25UTC" not in text:
        text=text.replace(marker,marker+note,1)
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if line.startswith("| RC-KR2 review, router deploy of RC-KR2..4 |"):
            lines[i] = ("| RC-KR2 review, router deploy of RC-KR2..4 | laptop `win-naji`, Codex session "
                        "`01a15413-2b0a-7552-9ff4-1858db01f3cc`, same router-first claim | "
                        "DEPLOYED 2026-10-19 12:25UTC via synchronizer; all9 hashes match/dry-run empty. "
                        "RC-KR1/2 already healthy; RC-KR3/4 four files installed and5 processes recording. "
                        "153+199 Linux behavior tests and22/14/14/14 router selftests PASS. "
                        "RC-KR4 ACCEPTANCE INCOMPLETE: captured-frame arm64 replay,10min all4 traffic "
                        "and24h lag pending; initial Binance20.265ms retained. "
                        "Evidence `.cache/kr-design/harden-scripts/router-resume-20261019/`; "
                        "auto_deploy=false during harness staging. Private Kraken NOT_CONNECTED. |")
    path.write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("Deployment receipt and existing HANDOFF updated; no payload changed")

if __name__=="__main__": main()
