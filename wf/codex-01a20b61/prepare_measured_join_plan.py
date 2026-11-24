"""Pin the three reviewed returned repairs; no code or acceptance mutation."""
import argparse
import hashlib
import json
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
I = C / ".cache/integration"
parser = argparse.ArgumentParser()
parser.add_argument("kind", choices=("scaffold", "architecture", "service"))
parser.add_argument("--prior", required=True)
args = parser.parse_args()


def read(relative, expected):
    raw = (I / relative).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    return json.loads(raw)


base = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
if args.kind == "scaffold":
    review = read("p6-scaffold-reconcile-01a20b61/portal-actual-adoption-v1/independent-review-5b65.json",
                  "b37c510a72cdcbc323849431631d42d2b9e37dcef29aefb7c29311fa43c5d9e0")
    assert review["status"] == "ACTUAL_SCAFFOLD_5B65_SOURCE_CLOSED0_RUNTIME_PENDING"
    pins = review["actual_source6_pins"]
    incoming = review["head"]
    evidence = "SAME actualsource b37 closes sole094P2; explicitall6RETURN/463feeea. Actual x86 prescribed18GREEN3s/archive1ecffecd, cleanunchanged/noownedcontainers. Original55 unreadtable dependency proof retained; changed raw envelope never relabeled."
elif args.kind == "architecture":
    review = read("p6-architecture-reconcile-01a20b61/tracked-review-repair-v3/independent-review-1e41.json",
                  "a728f88631fc76fb6685b5a644ea51b9edacdca314d126dcfc7f90f456309c5b")
    delivery = read("p6-architecture-reconcile-01a20b61/tracked-review-repair-v3/SOURCE-DELIVERY.json",
                    "c882193ac5d3560d62c60e52b734b8d2df05ba5c5b80165df0cfa193399e7d81")
    correction = read("p6-architecture-reconcile-01a20b61/cleanup-mutant-target-v4/SOURCE-DELIVERY.json",
                      "d79bcd7da69fc7507e02e16722ff351948bf8abb907a0986b074ef63f06dcbb0")
    pins = delivery["code_paths"]
    pins["tests/architecture/test_tripwires.py"] = "d075c3fbb744c0dde1283d4ab5554e04ae0064b80eb458a6d96d194f6e582995"
    incoming = correction["head"]
    evidence = "SAME actualguard source a728 after2 real grant gaps fixed; all9RETURN. Actual1e DIAG123PASS/1cleanupfixtureFAIL archive45db; only testtarget correction5cbf keepsallrules/otherinputs and actualONEcleanupGREEN2s/archivec2c761. These exact records are combined by explicit dependency proof, not relabeled same-head124pass. P5 protected HYG/import contracts remain OPEN."
else:
    review = read("p6-schema-failure-reconcile-01a20b61/final-source-delivery/independent-selfcheck-review-b32.json",
                  "a607ca8b234a19a7957f792179978db7654ce82428fc915c42ab1d1d38834f56")
    delivery = read("p6-schema-failure-reconcile-01a20b61/final-source-delivery/SOURCE-DELIVERY.json",
                    "7d5b72cd54e981f4fffb80296295f4ae3e7fdd23000dd706877179737854efd8")
    correction = read("p6-schema-failure-reconcile-01a20b61/namespace-correction/SOURCE-DELIVERY.json",
                      "44c2013ac5d00bf3c2318c8fefaa7e62ace86bba4d033e9fd44b7a6f6a5ef214")
    assert review["status"] == "ACTUAL_SELFCHECK_B32_SOURCE_CLOSED0_TESTS_RUNTIME_PENDING"
    pins = delivery["source_sha256"]
    pins[correction["path"]] = correction["source_sha256"]
    incoming = correction["head"]
    evidence = "SAME selfcheck-only actualsource a607/2e9 holds OS/bootstrap/key/content guards; test-onlyd48 realnamespace correction keepsproduct/app/schema/pendingbytes. All5finitechangedpathsRETURN; real runtime and whole gates remain pending separately. Original product deadlines unchanged; only declared functional test observers changed."
plan = {"kind": args.kind, "prior": args.prior, "incoming": incoming, "base": base,
        "source_pins": pins, "same_source_review_closed": True,
        "review_scope": "EXACT_COMPONENT_PRODUCTION_DELTA_ONLY; no whole current cohort or runtime approval",
        "custody_returned": True, "evidence": evidence,
        "claim": "Existing Root phasejoin ownership plus returned named claims a52/79c/a2d; postclaim normal sync51383 terminalLOCK preserved",
        "evidence_directory": "returned-" + args.kind + "-measured-join-v1"}
destination = I / "p6-phase-join-01a20b61" / ("measured-join-plan-" + args.kind + ".json")
assert not destination.exists()
raw = (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode()
destination.write_bytes(raw)
print(json.dumps({"plan": str(destination), "sha256": hashlib.sha256(raw).hexdigest(),
                  "incoming": incoming, "source_paths": len(pins)}))
