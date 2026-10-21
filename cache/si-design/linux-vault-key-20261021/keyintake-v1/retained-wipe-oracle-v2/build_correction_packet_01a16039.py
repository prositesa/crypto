"""Assemble a separate correction packet without replacing any prior epoch."""
import ast
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
old = here.parent
out = here / "correction-packet.json"
assert not out.exists()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
final = here / "final"
finalpins = json.loads((final / "pins.json").read_bytes())
assert all(sha(final / "source" / n) == pin for n, pin in finalpins.items())
oldpacket = json.loads((old / "packet.json").read_bytes())
assert sha(old / "packet.json") == "9cc5d4e00a74e2af9e25813c7409e21e77feadde07cca31c5f6727c86e2a324f"
assert sha(old / "peer-review-01a16039-keyintake.json") == "be4fa02c1fa64a5b67a04a3b8acb9081c190f83047bdc98287fab1a6661e184b"
oldarm = json.loads((old / "arm64-extension-run0001/receipt.json").read_bytes())
assert oldarm["status"] == "RED_PRESERVED"
for row in oldarm["results"]:
    p = row["proof"]
    assert row["exit"] == 1 and p["cases"] == 44 and p["failures"] == 1 and p["errors"] == p["skips"] == 0
    assert p["source_pins"] == oldpacket["current_candidate_pins"]
    for name, pin in row["raw_sha256"].items():
        assert sha(old / "arm64-extension-run0001" / name) == pin
        if name.endswith("stdout.txt"):
            raw = (old / "arm64-extension-run0001" / name).read_text(encoding="utf-8")
            assert "assert captured[0] is allocated[0]" in raw and "43 passed" in raw

receipt = json.loads((here / "correction-receipt.json").read_bytes())
rows = {r["label"]: r for r in receipt["results"]}
assert set(rows) == {"amd64-A", "amd64-B", "arm64-A", "arm64-B", "statics", "amd64-mutant", "arm64-mutant"}
for name, row in rows.items():
    folder = here / "checks" / name
    assert sha(folder / "stdout.txt") == row["stdout_sha256"]
    assert sha(folder / "stderr.txt") == row["stderr_sha256"]
    assert row["source_before"] == row["source_after"]
    if name != "statics":
        assert row["validated"] is True
        if "mutant" in name:
            p = row["proof"]["rows"]
            assert p[0]["id"] == "BASELINE" and p[0]["exit"] == 0 and p[0]["cases"] == 1
            assert p[1]["id"] == "I05-partial-key-wipe" and p[1]["exit"] == 1 and p[1]["cases"] == p[1]["failures"] == 1
            assert p[1]["errors"] == p[1]["skips"] == 0
            raw = (folder / "I05-partial-key-wipe.stdout.txt").read_text(encoding="utf-8")
            assert "assert sum(key is allocated[0] for key in captured) == 1" in raw
        else:
            p = row["proof"]
            assert p["cases"] == (44 if name.startswith("arm64") else 1)
            assert p["failures"] == p["errors"] == p["skips"] == 0
            assert p["machine"] == ("aarch64" if name.startswith("arm64") else "x86_64")
            assert p["uid"] == 1000 and p["home"] == "/home/tester" and p["python"].startswith("3.14.8")
            assert p["utf8_mode"] == (0 if name.endswith("A") else 1)
    else:
        assert row["validated"] is False and row["exit"] == 1
        assert [t["exit"] for t in row["proof"]["tools"]] == [1, 1, 0]

statics_path = final / "runs/run0001/receipt.json"
statics = json.loads(statics_path.read_bytes())
assert statics["source_before"] == statics["source_after"] == finalpins
assert len(statics["results"]) == 1 and statics["results"][0]["exit"] == 0
assert [t["exit"] for t in statics["results"][0]["proof"]["tools"]] == [0, 0, 0]
newtest = "tests/safebox/vault/test_key_intake.py"
assert [n for n in finalpins if finalpins[n] != oldpacket["current_candidate_pins"][n]] == [newtest]
assert finalpins["src/trader_safebox/vault/vaultkey.py"] == "22f2c4e0937f440a5e20e496b0866a60ebc7495a1245193552618b1d2b858102"
for p in (here / "reuse-proof.json", final / "reuse-proof.json"):
    json.loads(p.read_bytes())

evidence = {}
selected = [old / "packet.json", old / "peer-review-01a16039-keyintake.json", old / "arm64-extension-run0001/receipt.json",
            here / "reuse-proof.json", here / "pins.json", here / "correction-receipt.json",
            final / "reuse-proof.json", final / "pins.json", statics_path]
selected += [p for p in (old / "arm64-extension-run0001").glob("*.txt")]
selected += [p for p in (here / "checks").rglob("*") if p.is_file() and "source" not in p.relative_to(here / "checks").parts and (p.suffix in {".txt", ".json", ".py"})]
selected += list((final / "runs/run0001").glob("*.txt"))
for p in selected:
    evidence[p.relative_to(old).as_posix()] = sha(p)
result = {
    "status": "CACHE_ONLY_CORRECTED_RETAINED_KEY_ORACLE_FOCUSED_PROOFS_PASS_PENDING_INDEPENDENT_ADDENDUM",
    "predecessor_packet_unchanged_sha256": sha(old / "packet.json"),
    "predecessor_peer_unchanged_sha256": sha(old / "peer-review-01a16039-keyintake.json"),
    "final_candidate": "final/source",
    "final_candidate_pins": finalpins,
    "production_change": False,
    "preserved_failure": "Original ARM64 A/B44 each=43PASS/1FAIL at source22f/test4177; capture's first element can be an unrelated delayed destructor. This was a test-oracle ordering defect, not evidence of omitted production wipe.",
    "specific_correction": "Keep allocated[0] externally alive. Require exactly one captured object with that identity, that object's is_wiped/zero32/view refusal; retain original all-captured wiped/zero assertions. Deliberate unrelated destructor before intake makes the ordering premise invalid deterministically.",
    "AST_scope": "All production bytes exact; one test function only. Final LF conversion and combined-with preserve context expression order, enter/exit/body/assertions under explicit grouping normalization. No other test/import/assertion change.",
    "behavioral_proofs": {
        "test_byte_epoch": "29a23666b0d498b1bd8985d0432084c34b61469af9a263d49cc05fc53fdd553d",
        "AMD64": "Retained-key corrected test1 PASS each A/B, source22f unchanged",
        "ARM64": "Complete new intake module plus adapted import boundary44 PASS each A/B; 0 failures/errors/skips",
        "explicit_wipe_mutant": "Baseline1PASS then genuine1FAIL,0errors/skip each AMD64 and ARM64; failure at retained exact identity count, fresh imported mutant source SHA. No destructor substitution and no unrelated-wiped-object oracle.",
        "final_test_byte_epoch": finalpins[newtest],
        "final_test_formatting_reuse": "Behavioral test epoch reused only by exact AST after equivalent with-grouping. No claim that final test bytes themselves were executed.",
        "finalstatics": "Ruff check, Ruff format --check, mypy --strict all0 at final source/test pins",
        "runtime_platform": "Python3.14.8 uid/gid1000 defaultHOME/home/tester; immutable AMD64b04f and ARM646be338; networknone/read-only mounts/no accounts/rootrepo",
        "prior_AMD553": "Prior packet's unchanged552 cases plus corrected retained test1 gives unique553eachleg by AST reuse; no new all-at-once553 run.",
        "prior_ARM_foundations": "Separate key385 source269d and Secret125 exact proofs retained; this extension adds44 focused cases, without claiming full553 current epoch.",
        "old_mutation_credits": "Old key10 and other6 intake mutants remain historical exact-epoch evidence only, not recredited to current corrected test bytes."
    },
    "preserved_intermediate_static_RED": "Corrected behavioral29a test needed equivalent combined-with and LF normalization; Ruff check/format1, mypy0; exact raw retained in checks/statics and correction-receipt statusRED.",
    "remaining": ["Independent correction/addendum review before adoption", "No fullSI3 acceptance, encrypted vault/storage/rotation/root wrapper/shim/MANIFEST or mail/heartbeat implementation", "Trusted FIFO writer must complete and close; no new deadline policy invented"],
    "evidence_pins": evidence,
}
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(out), "sha256": sha(out), "status": result["status"], "final_test": finalpins[newtest]}, indent=2))
