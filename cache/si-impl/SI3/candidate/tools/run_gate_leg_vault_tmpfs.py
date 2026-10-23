"""SB-SI3-CONS: one gate pytest leg (scripts/linux_gate.py of the scratch whole tree, unchanged)
plus the ONE harness mount every closed SI3 file-I/O part ran with: a private tmpfs at
/vault-test (rw, noexec, mode 0700, uid/gid 1000, 16 MiB). The plain gate leg has no such mount,
so the 138 file-I/O cases stop at fixture setup ("assert base.stat().st_uid == os.getuid()",
evidence/linux-gate-plain/). Nothing else differs from ``linux_gate.py pytest --leg L``: same
image, snapshot, offline install, leg environment, recorder plugin, slots and summary.

The tracked linux_gate.py is imported from the scratch tree and only its create_args is wrapped
to add the --tmpfs flag before the image name. Run from anywhere:
  C:/Python314/python.exe -I run_gate_leg_vault_tmpfs.py A|B
"""

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
VAULT_TMPFS = "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216"
SELECTION = ["tests/safebox/vault", "tests/safebox/test_duration.py"]


def main() -> int:
    leg = sys.argv[1] if len(sys.argv) == 2 else ""
    if leg not in ("A", "B"):
        print("usage: run_gate_leg_vault_tmpfs.py A|B", file=sys.stderr)
        return 2
    record = json.loads((CANDIDATE / "evidence" / "scratch-tree.json").read_bytes())
    scratch = CANDIDATE.parents[3] / record["scratch"]
    spec = importlib.util.spec_from_file_location("linux_gate", scratch / "scripts" / "linux_gate.py")
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    sys.modules["linux_gate"] = gate
    spec.loader.exec_module(gate)
    assert gate.ROOT == scratch.resolve(), gate.ROOT
    original = gate.create_args

    def create_args(container: object, name: str) -> list[str]:
        args = original(container, name)
        image = args.index(container.image)  # type: ignore[attr-defined]
        return [*args[:image], "--tmpfs", VAULT_TMPFS, *args[image:]]

    gate.create_args = create_args
    print(f"harness delta: --tmpfs {VAULT_TMPFS}", flush=True)
    return int(gate.main(["pytest", "--leg", leg, "--label", f"SI3-CONS-VT-{leg}", "--",
                          *SELECTION]))


if __name__ == "__main__":
    raise SystemExit(main())
