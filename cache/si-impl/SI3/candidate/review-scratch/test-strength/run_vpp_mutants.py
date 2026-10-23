"""Mutants of the part folders, judged by the engineer's verify_part_pins.check_part (virtual)."""
import sys, json, hashlib
sys.path.insert(0, ".")
import vpp_harness as h
from pathlib import Path
B = h.BASE
HELD = B / "held-auth-reader-v1"
ND = B / "native-duration-prerequisite-v1"
epoch = next((HELD / "focused-runtime").glob("epoch-*"))
aw_epoch = B / "atomic-writer-v1/fresh-runtime/epoch-1792645637543712300"
handoff = Path("C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md").read_text(encoding="utf-8")
prefixes = {p for s in h.fresh()["PARTS"] for _, _, p in s["docs"]}
scrubbed = handoff
for p in prefixes:
    scrubbed = scrubbed.replace(p, "########")
M = [
  ("M1 flip a byte of held/source/src/trader_safebox/vault/filevault.py (frozen tree)", "held-auth-reader",
   dict(overlay=h.flip(HELD / "source/src/trader_safebox/vault/filevault.py"))),
  ("M2 add an unpinned file held/source/src/trader_safebox/vault/extra.py", "held-auth-reader",
   dict(added={h.norm(HELD / "source/src/trader_safebox/vault/extra.py"): b"x = 1\n"})),
  ("M3 delete composition/source/src/trader_safebox/vault/memory.py", "composition",
   dict(deleted={h.norm(B / "composition-v1/source/src/trader_safebox/vault/memory.py")})),
  ("M4 flip a byte of a pinned evidence file held/close_runtime_four_packet_linux_01a16039_v1.py", "held-auth-reader",
   dict(overlay=h.flip(HELD / "close_runtime_four_packet_linux_01a16039_v1.py"))),
  ("M5 DELETE that pinned evidence file", "held-auth-reader",
   dict(deleted={h.norm(HELD / "close_runtime_four_packet_linux_01a16039_v1.py")})),
  ("M6 DELETE pinned evidence fresh-runtime/<epoch>/amd64-A/report.xml (atomic-writer)", "atomic-writer",
   dict(deleted={h.norm(aw_epoch / "amd64-A/report.xml")})),
  ("M7 DELETE the cached preimage native-duration/preimages/tests/architecture/rules/clock.py", "native-duration",
   dict(deleted={h.norm(ND / "preimages/tests/architecture/rules/clock.py")})),
  ("M8 flip a byte of the EXECUTED runtime copy held/focused-runtime/<epoch>/source22/src/trader_safebox/vault/filevault.py", "held-auth-reader",
   dict(overlay=h.flip(epoch / "source22/src/trader_safebox/vault/filevault.py"))),
  ("M9 flip a byte of subkeys/runs/run0001/source/src/trader_safebox/vault/subkeys.py", "subkeys",
   dict(overlay=h.flip(B / "subkeys-v1/runs/run0001/source/src/trader_safebox/vault/subkeys.py"))),
  ("M10 HANDOFF records none of the 42 closure prefixes", "atomic-writer", dict(handoff_text=scrubbed)),
  ("M10b same, held-auth-reader", "held-auth-reader", dict(handoff_text=scrubbed)),
]
out = {"verifier_sha256": hashlib.sha256(h.SRC).hexdigest(), "baseline": {}, "mutants": []}
for part in ("held-auth-reader", "composition", "atomic-writer", "native-duration", "subkeys"):
    out["baseline"][part] = h.run_part(part)
for label, part, kw in M:
    r = h.run_part(part, **kw)
    r["mutant"] = label
    r["part"] = part
    r["outcome"] = "KILLED" if r["verdict"] != "ALL_CLOSURE_AND_SOURCE_PINS_MATCH" else "SURVIVED"
    out["mutants"].append(r)
    print(f"{r['outcome']:8s} {label}\n         verdict={r['verdict']} equal={r['evidence_equal']} different={r['different']} missing={r['missing']} preimages={r['preimages']} problems={r['problems'][:1]}", flush=True)
print(json.dumps(out["baseline"], indent=0))
Path(sys.argv[1]).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
