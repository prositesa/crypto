"""Update the SAME existing shared Claude memory in place, with reread conflict protection."""
from __future__ import annotations
from pathlib import Path
import os

MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
NOTE = """LATEST 2026-10-19 ROUTER-FIRST RESUME, Codex win-naji/main successor session
01a15413-2b0a-7552-9ff4-1858db01f3cc, SAME claim/shared files. User is HOME/CONNECTED
and says start with router; the old pause is superseded. R10 draft untouched at54237583;
R8/R9 accepted receipts reused. Router four-file recorder group deployed successfully
through sync_state.py deploy --yes at12:25UTC; all9 manifest hashes match and final
dryrun has nothing to deploy. Linux offline153venues+199recorder behavior tests PASS,
no skips; router selftests22/14/14/14PASS. Main tape +4XV processes hold own locks,
all4venues pass13names/produce tops. Kraken trades/tickers grow; healthy existing
RC-KR2 was not restarted and bulk archive remains incomplete. Public collection only,
private Kraken NOT_CONNECTED. /data ext4 NVMe755.73GB available; on-disk reserved
block count unverified because tune2fs absent (statvfs excludes50.03GB).
EVIDENCE .cache/kr-design/harden-scripts/router-resume-20261019/ and docs/HANDOFF.md.
RC-KR4 NOT accepted: preparing fresh captured13symbol replay harness for actual arm64,
10min traffic/first24h lag still pending. Initial Binance loop_p99 max20.265ms retained,
never labelled GREEN. auto_deploy=false during harness staging. NEXT finish reviewed
offline replay artifacts, deploy only through synchronizer, run real rate120s/venue,
record honest result/first10min traffic. Then exact R10 fixture/gate diagnostics from
saved pause; do not repeat R8/R9 or create any checkout/lane/provider memory.

"""

def update(path: Path, marker: str) -> None:
    original = path.read_bytes()
    text=original.decode("utf-8")
    if NOTE.splitlines()[0] in text:
        print(f"already current: {path.name}")
        return
    assert marker in text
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
