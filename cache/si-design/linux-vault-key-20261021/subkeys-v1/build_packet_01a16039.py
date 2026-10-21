"""Pin a derive-only packet; preserve every earlier candidate and raw receipt."""
from pathlib import Path
import ast
import base64
import hashlib
import json

here = Path(__file__).resolve().parent
source = here / "source"
prior = here.parent / "file-header-v1"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
base = json.loads((here / "base-pins.json").read_bytes())
assert len(pins) == 28 and len(base) == 26
for name, digest in base.items():
    assert sha(source / name) == digest == sha(prior / "source" / name)
assert set(pins) - set(base) == {
    "src/trader_safebox/vault/subkeys.py", "tests/safebox/vault/test_subkeys.py"
}
proof = {
    "base_snapshot": "../file-header-v1/source", "base26_raw_bytes_exact": True,
    "fileformat_parser_source_and_test125_raw_bytes_exact": True,
    "new_files_only": sorted(set(pins) - set(base)), "base_pins": base,
    "new_numeric_product_limits": [],
}
(here / "reuse-proof.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
runs = []
for run in ["run0002", "run0003", "run0004"]:
    path = here / "runs" / run
    receipt = json.loads((path / "receipt.json").read_bytes())
    assert receipt["source_before"] == receipt["source_after"] == pins
    for row in receipt["results"]:
        assert row["exit"] == 0
        for stream in ["stdout", "stderr"]:
            assert sha(path / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        if row["proof"]["kind"] == "pytest":
            p = row["proof"]
            assert p["cases"] == 39 and p["failures"] == p["errors"] == p["skips"] == 0
            assert set(p["cases_by_file"]) == {"test_subkeys.py"}
        else:
            assert len(row["proof"]["tools"]) == 3
            assert all(tool["exit"] == 0 for tool in row["proof"]["tools"])
    runs.append({"path": str((path / "receipt.json").relative_to(here)), "sha256": sha(path / "receipt.json"),
                 "platform": receipt["platform_requested"],
                 "results": [{"label": r["label"], "exit": r["exit"], "cases": r["proof"].get("cases")} for r in receipt["results"]]})
m = here / "mutation-run0001"
mut = json.loads((m / "receipt.json").read_bytes())
assert mut["exit"] == 0 and mut["source_before"] == mut["source_after"] == pins
assert len(mut["proof"]["rows"]) == 8
for row in mut["proof"]["rows"]:
    for stream in ["stdout", "stderr"]:
        assert sha(m / (row["id"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        assert base64.b64decode(row[stream + "_b64"], validate=True) == (m / (row["id"] + "." + stream + ".txt")).read_bytes()
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == 4 and row["failures"] == row["exit"] == 0
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
api = json.loads((here / "api-run0001/receipt.json").read_bytes())
for row in api["rows"]:
    assert row["exit"] == 0 and row["result"]["cryptography"] == "50.0.2"
    for stream in ["stdout", "stderr"]:
        assert sha(here / "api-run0001" / (row["platform"] + "." + stream + ".txt")) == row[stream + "_sha256"]
files = [p for p in here.rglob("*") if p.is_file() and p.name != "packet.json"]
packet = {
    "status": "CACHE_ONLY_DERIVE_FOUNDATION_FOCUSED_GREEN_PENDING_INDEPENDENT_REVIEW_NOT_SI3_ACCEPTANCE",
    "source_pins": pins, "base26_exact": True, "runs": runs,
    "source": "source/src/trader_safebox/vault/subkeys.py",
    "tests": "source/tests/safebox/vault/test_subkeys.py",
    "design": {
        "path": "../../../linux-design/result.json",
        "absolute_logical_path": ".cache/linux-design/result.json",
        "sha256": sha(Path(".cache/linux-design/result.json")),
        "sections": "research[1] report sections5 and11; safe-box retarget in existing SI3/L6 plan",
        "domains": ["trader-vault/1/index", "trader-vault/1/entry", "trader-vault/1/key-id"],
        "length_bytes": [32, 32, 16], "salt": None, "hash": "SHA256",
    },
    "placement": {
        "original": "Design section11/architecture test plan says fileformat.py is the sole AEAD/HKDF importer and names a future exact credential grant at that old core path.",
        "cache_decision": "Parent explicitly authorized separate subkeys.py to preserve the accepted pure-header26 bytes and full old125 module. No existing test or parser is weakened, skipped, adapted or knowingly left RED.",
        "rationale": "Derivation is independent of untrusted structural parsing. The cache-only split retains a narrow crypto owner within trader_safebox.vault and adds no trader* dependency. No cycle or new root composition is introduced.",
        "future_wiring": "Before actual SI3 adoption, root must record/claim exact module placement and reconcile original fileformat-only grant/import pin with safe-box plan. Future seal/open can receive Subkeys or use an explicit composition seam; no re-export/import is added to the frozen parser here. This packet does not grant credential import permission or silently amend policy.",
    },
    "behavior": {
        "master": "Exact VaultKey only, wiped refusal before borrowing, actual memoryview.nbytes==32 checked independently of hostile bytearray.__len__. Master remains caller-owned and unchanged on success/refusal; caller can wipe after success.",
        "derived": "cryptography50.0.2 pinned API HKDF.derive_into writes only module-owned mutable32/32/16 buffers; finally zeros held buffers on every success and library-error path. No public raw-key exporter. Independent AESGCM owners are returned with public16-byte key_id.",
        "exceptions": "Foreign Exception is intentionally caught solely to remove arbitrary crypto text/context. Buffer wiping occurs in finally; closed VaultUnavailableError is raised after foreign handler exits and caller key/view locals cleared. Wrong native type and wiped key use fixed safe refusals.",
        "limits": "No extra production deadline/count/nonce/generation/time policy introduced. No file/entry seal/open, storage, root wrapper, environment intake, Pydantic, signer, mail or runtime activation.",
        "privacy": "Subkeys repr/str/format redact; frozen slots, no shallow/deep copy or pickle/JSON/asdict serialization. All fixtures are public bytes(range32), zeros/reversal and RFC5869 public test data, never credentials.",
        "wiping_limit": "Opaque AESGCM/library/interpreter copies cannot be guaranteed wiped. Immutable caller input and public key_id are not wipeable. No secure-memory/zero-copy guarantee is made.",
    },
    "oracle": {
        "method": "Independent stdlib hmac/hashlib RFC5869 extract/expand, salt=None uses32zero bytes, exact info and output lengths; no cryptography HKDF oracle.",
        "primary_source": "https://www.rfc-editor.org/rfc/rfc5869#appendix-A.1",
        "scope": "RFC5869 A.1 public vector anchors the test's HMAC construction. AEAD challenge equality uses AESGCM only after material is independently derived; it is not an independent AES implementation proof.",
        "library_primary_docs": ["https://cryptography.io/en/50.0.0/hazmat/primitives/key-derivation-functions/", "https://cryptography.io/en/50.0.0/hazmat/primitives/aead/"],
        "actual_api": "api-run0001/receipt.json verifies installed50.0.2 and actual mutable-target/read-only-view API acceptance on both existing immutable images without rerunning candidate tests.",
    },
    "mutations": {"path": "mutation-run0001/receipt.json", "sha256": sha(m / "receipt.json"),
                  "baseline": "4 controls PASS", "new_mutants": "7/7 one causal runtime functionalFAIL each,0import/collection errors/skips; raw SOURCE_PROOF validates mutant source pins",
                  "ids": [r["id"] for r in mut["proof"]["rows"] if r["id"] != "BASELINE"],
                  "historical_evidence": "No old10/7/6 mutation epoch is reused as proof of new derivation."},
    "required_next": {
        "claim": "Root-owned SI3/L6 derive-only source adoption with exact new source/test paths and existing key/header prerequisite pins; preserve active R11 freeze and claims.",
        "source_entries": ["src/trader_safebox/vault/subkeys.py", "tests/safebox/vault/test_subkeys.py"],
        "manifest": "No actual MANIFEST entry added. Any future adoption/deploy list must name exact package dependency closure and source pins through root's normal tested deploy workflow after placement/grant reconciliation; this foundation has no executable router self-check or activation of its own.",
        "remaining": ["Independent root/peer review", "Formal crypto import placement/grant decision before actual adoption", "Future authenticated file/entry format and strict index validation", "FileVault I/O/locking/permissions/atomic storage and key ring integration", "Root FIFO/environment isolation and container proof", "Mail/mandatory outside-router heartbeat foundation remains incomplete"],
    },
    "verification_debt": ["Full SI3/L6/runtime/mail acceptance remains incomplete", "No secure wiping guarantee for opaque library copies", "No actual tracked/doc/MANIFEST/memory/git/router/account change"],
    "preserved_red": "runs/run0001 has initial lint/format/mypy-only RED; no runtime failure. New-file formatting, assert splitting, explicit encoding, unused-name and test-native-import corrections precede run0002 GREEN. All26 inherited files stayed exact throughout.",
    "evidence_pins": {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(files)},
}
path = here / "packet.json"
assert not path.exists()
path.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(path, sha(path), len(packet["evidence_pins"]))
