"""SB-SI3-CONS step 2: merge the closed SI3 cache parts into one candidate tree.

Starts from held-auth-reader-v1/source (the newest cumulative tree), adds memory.py and the older
part suites (key intake, masker, contract, header, subkeys, envelope, entry, index, composition)
from composition-v1/source, and the native duration module and its test from
native-duration-prerequisite-v1/frozen-candidate6. Every byte is copied, never edited.

Refuses unless part-pins.json (step 1) says EVERY_PART_PIN_MATCHES. Writes:
  candidate/tree/**            the merged tree
  candidate/tree-pins.json     {path: sha256} of the merged tree
  candidate/provenance.json    per path: source part, source path, sha256, the closure pin that
                               holds it, every other part's version of the path (oldest first)
Run: C:/Python314/python.exe -I build_tree.py
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
CRYPTO = CANDIDATE.parents[3]
assert CRYPTO.name == "CRYPTO", CRYPTO
BASE = CRYPTO / ".cache" / "si-design" / "linux-vault-key-20261021"
TREE = CANDIDATE / "tree"
PART_PINS = CANDIDATE / "evidence" / "part-pins.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Every closed part's frozen tree, oldest first (the order the HANDOFF closed them in).
CHAIN = [
    ("secret-masker", "secret-masker-v1/source"),
    ("keyintake", "keyintake-v1/source"),
    ("keyintake-final", "keyintake-v1/retained-wipe-oracle-v2/final/source"),
    ("vault-contract", "vault-contract-v1/source"),
    ("file-header", "file-header-v1/source"),
    ("subkeys", "subkeys-v1/source"),
    ("envelope", "authenticated-payload-v1/nonce-callback-v2/source"),
    ("entry-payload", "entry-payload-v1/source"),
    ("index-codec", "index-codec-v1/source"),
    ("composition", "composition-v1/source"),
    ("authenticated-reader", "authenticated-reader-v1/source"),
    ("atomic-writer", "atomic-writer-v1/source"),
    ("held-auth-reader", "held-auth-reader-v1/source"),
    ("native-duration", "native-duration-prerequisite-v1/frozen-candidate6"),
]
HELD = "held-auth-reader"
COMPOSITION = "composition"
DURATION = "native-duration"
# Paths taken from composition-v1 (dropped from the narrowed reader/writer/held trees, kept
# exact); paths taken from the duration candidate. Everything else comes from held-auth-reader.
FROM_COMPOSITION = [
    "src/trader_safebox/vault/memory.py",
    "tests/safebox/vault/conftest.py",
    "tests/safebox/vault/support.py",
    "tests/safebox/vault/test_authenticated_payload.py",
    "tests/safebox/vault/test_composition.py",
    "tests/safebox/vault/test_entry_payload.py",
    "tests/safebox/vault/test_file_header.py",
    "tests/safebox/vault/test_index_codec.py",
    "tests/safebox/vault/test_key_intake.py",
    "tests/safebox/vault/test_masker_floor.py",
    "tests/safebox/vault/test_names.py",
    "tests/safebox/vault/test_portable_contract.py",
    "tests/safebox/vault/test_scrub.py",
    "tests/safebox/vault/test_secret.py",
    "tests/safebox/vault/test_secret_scan.py",
    "tests/safebox/vault/test_subkeys.py",
    "tests/safebox/vault/test_vault_contract.py",
    "tests/safebox/vault/test_vault_key.py",
]
FROM_DURATION = [
    # The statics configuration: main's pyproject 83454d8b plus the duration candidate's two
    # TID251 lines for this one path. A tracked file: adoption re-applies the hunk (rebase map).
    "pyproject.toml",
    "src/trader_safebox/_duration.py",
    "tests/safebox/test_duration.py",
]
# The duration candidate's tracked-file policy proposal is NOT merged (stale preimages; rebase map).
NOT_MERGED = {
    "tests/architecture/rules/clock.py": "duration CLK policy proposal on a tracked file",
    "tests/architecture/test_tripwires.py": "duration CLK policy proposal on a tracked file",
    "tests/unit/boundary/test_clock_rule.py": "duration CLK policy proposal on a tracked file",
}


def files(tree: Path) -> dict[str, str]:
    return {p.relative_to(tree).as_posix(): sha(p) for p in sorted(tree.rglob("*")) if p.is_file()}


def main() -> int:
    record = json.loads(PART_PINS.read_bytes())
    if record["verdict"] != "EVERY_PART_PIN_MATCHES":
        print("step 1 is not green; refusing to merge", file=sys.stderr)
        return 1
    if TREE.exists():
        print(f"refusing to overwrite {TREE}", file=sys.stderr)
        return 2
    trees = {name: BASE / rel for name, rel in CHAIN}
    versions = {name: files(path) for name, path in trees.items()}
    # The closure pins step 1 verified, per part tree: path -> sha.
    closed: dict[str, dict[str, str]] = {}
    for part in record["parts"]:
        for tree_rel, info in part["trees"].items():
            closed[(Path(part["dir"]) / tree_rel).as_posix()] = info["tree_sha256"]
    plan: dict[str, str] = {}
    for path in versions[HELD]:
        plan[path] = HELD
    for path in FROM_COMPOSITION:
        assert path not in plan, path
        plan[path] = COMPOSITION
    for path in FROM_DURATION:
        plan[path] = DURATION  # pyproject.toml replaces held's 83454d8b (two added lines only)
    provenance = {}
    for path, part in sorted(plan.items()):
        source_tree = trees[part]
        digest = versions[part][path]
        key = source_tree.relative_to(CRYPTO).as_posix()
        assert closed[key][path] == digest, (path, part)
        history = [(name, versions[name][path]) for name, _ in CHAIN if path in versions[name]]
        newest_name, newest_digest = history[-1]
        provenance[path] = {
            "from_part": part,
            "from": f"{key}/{path}",
            "sha256": digest,
            "closure_pin_verified_in_step_1": True,
            "versions_oldest_first": [{"part": n, "sha256": h} for n, h in history],
            "is_newest_closed_version": digest == newest_digest,
            "newest_version_part": newest_name,
        }
        if part == COMPOSITION:
            later = [n for n, _ in CHAIN[[c for c, _ in CHAIN].index(COMPOSITION) + 1:]
                     if path in versions[n]]
            provenance[path]["note"] = (
                "absent from the later narrowed trees (authenticated-reader, atomic-writer, "
                "held-auth-reader); kept byte-exact from composition-v1"
                if not later else f"also in {later}")
        if path == "pyproject.toml":
            provenance[path]["note"] = (
                "statics configuration only: main 83454d8b plus the duration candidate's two "
                "TID251 per-file-ignore lines for src/trader_safebox/_duration.py. Tracked file; "
                "not adopted from here (rebase map)")
    # The one deliberate exception to "newest version": none expected.
    stale = {p: v for p, v in provenance.items() if not v["is_newest_closed_version"]}
    TREE.mkdir(parents=True)
    for path, info in provenance.items():
        target = TREE / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE / Path(info["from"]).relative_to(BASE.relative_to(CRYPTO)), target)
        assert sha(target) == info["sha256"], path
    tree_pins = files(TREE)
    assert set(tree_pins) == set(provenance)
    (CANDIDATE / "tree-pins.json").write_bytes((json.dumps(tree_pins, indent=1) + "\n").encode())
    out = {
        "task": "SB-SI3-CONS step 2",
        "part_pins_sha256": sha(PART_PINS),
        "builder_sha256": sha(Path(__file__)),
        "files": len(provenance),
        "from_part_counts": {
            p: sum(1 for v in provenance.values() if v["from_part"] == p)
            for p in (HELD, COMPOSITION, DURATION)
        },
        "not_newest": sorted(stale),
        "not_merged": NOT_MERGED,
        "paths": provenance,
    }
    (CANDIDATE / "provenance.json").write_bytes((json.dumps(out, indent=1) + "\n").encode())
    print(json.dumps({k: out[k] for k in ("files", "from_part_counts", "not_newest")}, indent=1))
    print("tree-pins.json", sha(CANDIDATE / "tree-pins.json"))
    return 0 if not stale else 1


if __name__ == "__main__":
    raise SystemExit(main())
