"""Update the SAME existing shared Claude memory in place, with reread conflict protection."""
from __future__ import annotations
from pathlib import Path
import os

MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
NOTE = """LATEST 2026-10-19 ROUTER-FIRST RESUME, Codex win-naji/main successor session
01a15413-2b0a-7552-9ff4-1858db01f3cc, SAME claim/shared files. HOME/CONNECTED,
user says start router then complete everything; no gate waiver, no new lane/checkout.
User REAFFIRMED Linux/router-only runtime: services/state/web portal on CCR2116,
laptop canonical source/tests/sync are development/preservation only. Phase20 Linux
service deployment/updates/ten-step web wizard; NO Windows installer/runtime/tray.
Existing2026-10-15 amendments already binding; corrected misleading active doc labels.
R8/R9 accepted receipts reused; entire product unfinished, never claim all deployed.
Healthy RC-KR2 archive unchanged/running; bulk incomplete. Public recorder on router;
private Kraken NOT_CONNECTED. Original behavior153venues+199recorder Linux PASS.
Split99d986e0 deployed13:31UTC: six processes, own EX locks + two SH legacy holders,
separate files/summaries, oneFX, scoped gaps/max-tail, majors-only legacy maintenance,
shutdownexecutorjoin. Starter9/restart11/migration4 Linux PASS; pre-split bytes retained.
Current source87ed3190 DEPLOYED14:03UTC via sync deploy: Binance-only yield16,
other paths64. Start10c11650/restart22ac2325 unchanged. Harness baseline360e2805,
split3999a859; all12 installed hashes match, dry-run empty. Auto_deploy=TRUE and
normal restart metadata RESTORED. Canonical payloads FROZEN; shadow future work,
root must hold auto before staging. Unrelated backup age>1800 proved predeploy.
Source87 mandatory218run=198PASS/20behavior-skips;10+13 pin controls PASS; native
BN120s PASS360k/.242665core/p991.352ms; split10s60k smoke PASS. Source99 previous
BN/BY/OK native360k/120 and simultaneousKR720k/120 PASS, CPU~.25,p99<1.8ms;
do not relabel old receipts as new87 measurements. Exact nonBN path unchanged.
Original OKX ACK-audit RED and split.12s cold RED retained; narrow harness repairs
reviewed without threshold/data/cold-cost waivers. First-strptime39ms cost retained.
LIVE87 STILL RED: six Binance unflagged20.4–23.958ms through~14:10, heavy85–88k
frames/10s CPU7.6–7.8s; others0. No first24h/RC-KR4 acceptance/60day clock.
Readonly30s/20ms exact-PID proc1500samples complete,.03283core observer. Two raw-FD
blocking fsync calls caught, but all3covered lower-load lag windows passed; duration/
RED causal attribution UNPROVED. No ptrace/kernel/source changes. Full ledger scan
retains every lag/index; later book validation bounded to required coverage.
Separate telemetry bug: report replaces COUNTS list while receiver retains oldalias.
One-line shadow11fcb86e in-place reset reviewed, same-connection second-report control
fails old87, candidate2PASS incl no-receiver. SHADOW only, no latency acceptance.
R10 fixturecheckpoint ed4a33f8 reused. Verifier0bfd20fb/test974e434e global positiveP5
veto+continuous known-open exact TradFi horizon:79focused PASS, independent39825
interval-oracle cases0mismatch. Evaluator de2ee1a3 now aligns session closure and
canonical unnamed multiplier multiset preserving duplicates/Decimal encodings;
34familyPASS. New contracts96c87ec5:39PASS+statics; genuine approved .576Fraction
oracle corrected minnotional fixture failure without changing limits. Retimed synthetic
own guard/origin atomic; actualPhase3 UTC/quality age preserved:5integrationPASS,
helper7711231a/test4edf7fd6 +statics PASS. Frozen for independent reviews/checkpoint;
D6/fullD7 persisted replay, mutations, fullDocker and later tasks remain. R10 NOT accepted.
EVIDENCE .cache/kr-design/harden-scripts/router-resume-20261019/, R10/resume-20261019/
and docs/HANDOFF.md. /data ext4 NVMe755GB available; on-disk reserve count unverified.
Same existing memory/sync-state mapping only; preserve all earlier RED/INFRA/history.

"""

def update(path: Path, marker: str) -> None:
    original = path.read_bytes()
    text=original.decode("utf-8")
    assert marker in text
    header=NOTE.splitlines()[0]
    if header in text:
        start=text.index(header)
        end=text.index(marker,start)
        text=text[:start]+NOTE+text[end:]
    else:
        text=text.replace(marker,NOTE+marker,1)
    tmp=path.with_name(path.name+".router-update.tmp")
    tmp.write_text(text,encoding="utf-8")
    if path.read_bytes()!=original:
        tmp.unlink()
        raise RuntimeError(f"concurrent memory edit: {path.name}")
    os.replace(tmp,path)
    print(f"updated existing {path.name}")

def main() -> None:
    update(MEMORY/"MEMORY.md","LATEST 2026-10-19 (USER-REQUESTED PAUSE during R10):")
    update(MEMORY/"project_ai-trader-desktop.md","## Current R10 paused checkpoint")
if __name__=="__main__": main()
