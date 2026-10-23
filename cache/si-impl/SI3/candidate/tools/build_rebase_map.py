"""SB-SI3-CONS step 3: the rebase map of the SI3 candidate against the current trees.

Read-only toward git and every tracked file (``git show``/``git log``/``git status`` only).
Writes C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/rebase-map.json (refuses to overwrite).

Sections:
  trees            the commits compared: main, the PR #4 branch (HEAD of the worktree), its remote
  tracked_files    every tracked file SI3/L6 will change (the task's list, plus the related files
                   the candidate's runs and the decision paper name): sha256 on main, on the PR
                   branch and in the worktree, uncommitted or not, the last commit on each side
                   and the lane that owns it now
  pyproject_blocks the import-linter contract blocks AR-B-01-VAULT and AR-SB-01/02/03 (line range
                   and sha256 of the block text) on main, the PR branch, the worktree and in the
                   candidate's pyproject
  preimages        every tracked-file pin a closed part recorded (candidate preimages, scanner
                   inputs, derivation sources, external pins), compared with main / PR / worktree:
                   CURRENT, STALE_ON_PR_ONLY, STALE_ON_MAIN_ONLY, STALE_ON_BOTH, ABSENT
  candidate_paths  each merged candidate file: absent on main and the PR branch (new), or present
                   and byte-identical
  whole_tree_snapshot  the duration runtime's 979-file tracked-tree pin set, counted only
Run: C:/Python314/python.exe -I build_rebase_map.py
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
SI3 = CANDIDATE.parent
CRYPTO = CANDIDATE.parents[3]
assert CRYPTO.name == "CRYPTO"
WORKTREE = CRYPTO / ".claude" / "worktrees" / "project-status-remaining-dd262f"
VK = CRYPTO / ".cache" / "si-design" / "linux-vault-key-20261021"
OUT = SI3 / "rebase-map.json"
BRANCH = "claude/project-status-remaining-dd262f"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str, check: bool = True) -> str:
    done = subprocess.run(["git", "-C", str(WORKTREE), *args], capture_output=True, check=False)
    if check and done.returncode != 0:
        raise RuntimeError(done.stderr.decode())
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


_CAT = subprocess.Popen(["git", "-C", str(WORKTREE), "cat-file", "--batch"],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def blob(commit: str, path: str) -> bytes | None:
    """``commit:path`` through one ``git cat-file --batch`` process (read-only)."""
    assert _CAT.stdin is not None and _CAT.stdout is not None
    _CAT.stdin.write(f"{commit}:{path}\n".encode())
    _CAT.stdin.flush()
    header = _CAT.stdout.readline().decode().split()
    if len(header) != 3 or header[1] != "blob":
        return None
    data = _CAT.stdout.read(int(header[2]))
    _CAT.stdout.read(1)
    return data


def disk(path: str) -> bytes | None:
    file = WORKTREE / path
    return file.read_bytes() if file.is_file() else None


def last_commit(commit: str, path: str) -> str | None:
    line = git("log", "-1", "--format=%h %ad %s", "--date=short", commit, "--", path).strip()
    return line or None


MAIN = git("rev-parse", "main").strip()
HEAD = git("rev-parse", "HEAD").strip()
REMOTE = git("rev-parse", f"origin/{BRANCH}", check=False).strip() or None
MAIN_IS_ANCESTOR = subprocess.run(
    ["git", "-C", str(WORKTREE), "merge-base", "--is-ancestor", MAIN, HEAD]).returncode == 0

# Who owns each file now. Sources: docs/HANDOFF.md (worktree, PR #4 branch) "Now" 2026-10-23
# ~20:10 and ~18:55 entries and the work board rows (P4 chunk B :5899, SAFE BOX :5895); the
# take-over state map .cache/claude-85437152/takeover/round2.json (si.map.constraints and the
# do-not-touch list); git log/status (below, per file).
LANES = {
    "R12": ("P4 chunk B, task R12-1 (ctl risk command; workflow wf_06a21247-e3c MV14b/MV14c/R12), "
            "Claude 85437152; uncommitted edits in the worktree; on the take-over do-not-touch list"),
    "LANEB": ("Lane B (MV5/MV6/KR0, committed f803a9ad7 on the PR branch), Claude 85437152; "
              "open KR0 lead decisions (a) Kraken SCOPE-STREAM grant mechanism and (b) "
              "ALLOWED_KRAKEN_KERNELS will edit the architecture tables again"),
    "KR0SB": ("KR0 SAFE BOX part (e58fd1ff1 on the PR branch: Venue.KRAKEN, wire.py MANIFEST row), "
              "owner-approved 2026-10-23; lead (root) only"),
    "SB": ("Linux SAFE BOX foundation (SI3/SI7), Claude 85437152 (this lane); SAFE_BOX class: two "
           "reviewers from two other vendors plus the user's approval"),
    "SBLOCK": ("INVARIANT (FROZEN): no lane; any change of an existing node is LOCKED (lead at the "
               "root shell after a new user decision in chat); AST-additive tests are SAFE_BOX"),
    "SCANNER": ("P4 chunk B R11 scanner work (e584c9ffc / 935eac55b), Claude 85437152; idle now"),
    "CLK": ("no active lane; untouched since Step 1b (f1abe98bf); changes wait for the root's "
            "decision on conflict (c) (decisions.md section 4, approve C1 with conditions)"),
    "VAULT": ("no active lane; untouched since Phase 2 (dd489ad7e/40994ec01); L6 (SI3) will change "
              "it, after ROADMAP slot #34 and the user's answer to Q-SI3-1 (A3 default: the vault "
              "stays program-side until SI9)"),
    "GATE": ("lead (root): scripts/linux_gate.py, last a0d682efe (six Docker slots)"),
    "CTLTESTS": ("no active lane on these tests; L6 renames the vault seam in them"),
    "LEGACY": ("no active lane; legacy source the box copy was derived from"),
}

TRACKED: list[tuple[str, str, str]] = [
    # (path, why SI3/L6 changes it, lane key)
    *[(f"src/trader/admin/vault/{n}", "L6 Files/Changed list (linux PLAN:302-356); SI3 shim or "
       "program-side vault per decisions.md 2.2", "VAULT") for n in (
        "__init__.py", "__main__.py", "commands.py", "console.py", "errors.py", "keypairs.py",
        "memory.py", "scrub.py", "secret.py", "vault.py", "windows.py")],
    ("src/trader/admin/ctl/entry.py", "L6: lazy vault factory at :28,:61 (main)", "R12"),
    ("tests/architecture/rules/scope.py", "L6: LINUX_PORT_GRANTS one SCOPE-CRED row", "LANEB"),
    ("tests/architecture/test_tripwires.py", "L6: ALL_GRANTS += LINUX_PORT_GRANTS; duration CLK "
     "policy swap of the one scanner call", "LANEB"),
    ("tests/unit/boundary/test_scope_rule.py", "L6: :882-889 the fileformat row", "SCANNER"),
    ("tests/architecture/rules/clock.py", "duration CLK policy wrapper (+66 lines)", "CLK"),
    ("tests/unit/boundary/test_clock_rule.py", "duration CLK policy unit cases (additive)", "CLK"),
    ("tests/architecture/rules/contracts.py", "AR-SB-02 ContractSpec pin (TMP-SB-L6 option A1 "
     "only); AR-SB-03 vault clause at P5-E0", "LANEB"),
    ("pyproject.toml", "AR-B-01-VAULT forbidden_modules (L6); AR-SB rows (A1 only); TID251 "
     "per-file ignore for _duration.py", "LANEB"),
    ("src/trader_safebox/data/MANIFEST.toml", "one row per new safe-box file, same task "
     "(frozen test_boundary exact listing)", "KR0SB"),
    # Related files the candidate's runs or the decision paper name.
    ("tests/architecture/rules/scope_sb.py", "SB_GRANTS: the HEAD scope scanner flags SCOPE-CRED "
     "in envelope.py, entry_payload.py, subkeys.py and SCOPE-LATER 'class Vault' in vault.py "
     "(evidence/statics/linux-run-0002, informational)", "SB"),
    ("tests/architecture/test_import_contracts.py", "test_no_contract_ignores_an_import "
     "(decisions.md a14; A1 only)", "LANEB"),
    ("tests/architecture/rules/scope_kr.py", "new Kraken grant table next to scope.py (busy)",
     "LANEB"),
    ("tests/safebox/frozen/test_boundary.py", "MANIFEST exact listing, TW2 allow-list, AR-SB-02 "
     "no ignore_imports", "SBLOCK"),
    ("tests/safebox/pytest.ini", "the safe-box suite's own ini (the union run used it)", "SB"),
    ("scripts/linux_gate.py", "the gate legs have no private /vault-test tmpfs: 137 file-I/O "
     "cases error at fixture setup per leg (evidence/linux-gate-plain); ARM64_SPOT_TESTS gets "
     "the vault tests (gate b)", "GATE"),
    ("src/trader/config/secret_scan.py", "origin of the box's own secret_scan.py copy", "LEGACY"),
    *[(f"tests/unit/vault/{n}", "L6 tests move to tests/safebox/vault (si PLAN:1845)", "VAULT")
      for n in ("conftest.py", "support.py", "test_commands.py", "test_masker_floor.py",
                "test_names.py", "test_no_secret_leak.py", "test_scrub.py", "test_secret.py",
                "test_static_rules.py", "test_vault_contract.py")],
    *[(f"tests/unit/ctl/{n}", "L6: the vault seam rename", "CTLTESTS")
      for n in ("test_entry.py", "test_market_entry.py", "test_key_model_wiring.py",
                "test_real_wiring.py")],
]

BLOCK_IDS = ("AR-B-01-VAULT", "AR-SB-01", "AR-SB-02", "AR-SB-03")


def contract_blocks(text: str) -> dict[str, dict[str, object]]:
    """Each [[tool.importlinter.contracts]] block by id: 1-based line range and sha256."""
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.strip() == "[[tool.importlinter.contracts]]"]
    result = {}
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        body = lines[start:end]
        # a trailing comment block belongs to the next contract: cut at the last non-comment line
        while body and (not body[-1].strip() or body[-1].lstrip().startswith("#")):
            body = body[:-1]
        match = re.search(r'^id = "([^"]+)"', "".join(body), re.M)
        if match and match.group(1) in BLOCK_IDS:
            result[match.group(1)] = {"lines": f"{start + 1}-{start + len(body)}",
                                      "sha256": sha("".join(body).encode())}
    return result


def state(path: str, pinned: str | None = None) -> dict[str, object]:
    main_b, head_b, disk_b = blob(MAIN, path), blob(HEAD, path), disk(path)
    entry: dict[str, object] = {
        "main": None if main_b is None else sha(main_b),
        "pr": None if head_b is None else sha(head_b),
        "worktree": None if disk_b is None else sha(disk_b),
    }
    entry["uncommitted_in_worktree"] = entry["worktree"] != entry["pr"]
    if pinned is not None:
        entry["pinned"] = pinned
        on_main, on_pr = entry["main"] == pinned, entry["pr"] == pinned
        entry["status"] = (
            "ABSENT_ON_BOTH" if entry["main"] is None and entry["pr"] is None
            else "CURRENT" if on_main and on_pr
            else "STALE_ON_PR_ONLY" if on_main
            else "STALE_ON_MAIN_ONLY" if on_pr
            else "STALE_ON_BOTH")
        if entry["worktree"] not in (None, entry["pr"]):
            entry["worktree_differs_from_pr"] = True
    return entry


SHA_DURATION_PYPROJECT = "8c13bb0e612533ceccfc0bb9df58be91dec32dc5ae301157c910b943af0dca0d"
# What the paths in this map have to do with the run of the candidate: if none of these changed
# between the runs' tree and the PR head, the runs still describe the PR head.
RUN_RELEVANT = ("src/trader_safebox/", "tests/safebox/", "tests/__init__.py", "tests/invariants/",
                "scripts/linux_gate.py", "scripts/linux-runner.Dockerfile", "pyproject.toml",
                "deps/", "requirements.lock", "requirements-dev.lock",
                "tests/architecture/rules/")
# The user's answer to Q-SI3-1 (readme-answers 2026-10-23, commit 7561752d4): 1 = the program keeps
# its own vault until SI9; no TMP-SB-L6 shim, no ignore_imports, test_boundary.py untouched.
UNDER_A3_DEFAULT = {
    "src/trader/admin/vault": "L6 builds the PROGRAM-SIDE vault here (CORE), not a shim; it lives "
                              "until SI9 migrates its data (decisions.md A3)",
    "tests/unit/vault": "stays with the program-side vault until SI9 (the box vault has its own "
                        "tests in tests/safebox/vault)",
    "tests/unit/ctl": "L6 seam rename for the program-side vault (CORE)",
}
UNDER_A3 = {
    "src/trader/admin/ctl/entry.py": "L6 lazy factory for the program-side vault (CORE); busy now",
    "tests/architecture/rules/scope.py": "L6 LINUX_PORT_GRANTS row for the program-side "
                                         "fileformat.py (CORE); busy (Lane B)",
    "tests/architecture/test_tripwires.py": "L6 ALL_GRANTS; the duration CLK swap only if the "
                                            "root approves C1",
    "tests/architecture/rules/contracts.py": "NO AR-SB-02 change (no TMP-SB-L6)",
    "tests/architecture/test_import_contracts.py": "untouched (no ignore_imports anywhere)",
    "pyproject.toml": "AR-SB rows untouched; AR-B-01-VAULT gains the AEAD/KDF modules (L6); the "
                      "TID251 line for _duration.py only after C1",
    "src/trader_safebox/data/MANIFEST.toml": "38 rows for the box vault (blocker B1)",
    "tests/safebox/frozen/test_boundary.py": "stays untouched by the user's answer; blocker B2 "
                                             "shows its runtime-closure node refuses any "
                                             "cryptography submodule import in the box",
}


def adoption_blockers(tree_pins: dict[str, str]) -> list[dict[str, object]]:
    """What the tracked tree will refuse when the candidate lands, as observed in this task."""
    statics = json.loads((CANDIDATE / "evidence/statics/linux-run-0002/receipt.json").read_bytes())
    scan = statics["hygiene_scope_informational"]
    boundary = json.loads((CANDIDATE / "evidence/linux-gate-boundary/leg-B/summary.json")
                          .read_bytes())
    probe = json.loads((CANDIDATE / "evidence/probe-crypto-closure.json").read_bytes())["probe"]
    plain = json.loads((CANDIDATE / "evidence/linux-gate-plain/leg-B/summary.json").read_bytes())
    report = plain["steps"]["pytest-B"]["report"]
    by_file: dict[str, int] = {}
    for failure in report["failures"]:
        by_file[failure["id"].split("::")[0]] = by_file.get(failure["id"].split("::")[0], 0) + 1
    new_rows = [
        {"path": p, "kind": "FILE", "sha256": h} for p, h in sorted(tree_pins.items())
        if p.startswith(("src/trader_safebox/", "tests/safebox/")) and blob(HEAD, p) is None
    ]
    return [
        {
            "id": "B1-MANIFEST",
            "class": "SAFE_BOX (rows in the same task; si PLAN law 5, 4.9)",
            "file": "src/trader_safebox/data/MANIFEST.toml",
            "observed": "tests/safebox/frozen/test_boundary.py::"
                        "test_the_manifest_lists_exactly_the_safe_box_files FAILS on the overlay: "
                        f"{len(new_rows)} files missing (evidence/linux-gate-boundary/leg-B)",
            "needed": "one [[file]] row per new safe-box file, kind FILE; the exact proposed rows "
                      "are below (sha256 of the candidate bytes; recompute if any byte changes)",
            "proposed_rows_not_applied": new_rows,
        },
        {
            "id": "B2-TW2-RUNTIME-CLOSURE (NEW, not in decisions.md)",
            "class": "LOCKED: an existing AST node of the INVARIANT tests/safebox/frozen/"
                     "test_boundary.py (:148-157 compares top-level module names with "
                     "THIRD_PARTY = {cryptography, websockets} at :53); only the lead at the root "
                     "shell after a new user decision, or a plan-level reading of TW2 (si PLAN "
                     ":965) by the lead",
            "observed": "test_importing_every_safe_box_module_loads_no_trader_and_no_other_package"
                        " FAILS on the overlay: " + json.dumps(
                            [f["lines"][0] for f in boundary["steps"]["pytest-B"]["report"]
                             ["failures"] if "loads_no_trader" in f["id"]]),
            "cause": "cryptography " + str(probe["cryptography"]) + " loads the top-level modules "
                     "_cffi_backend (distribution cffi, already in LOCKED_DISTRIBUTIONS and "
                     "deps/locks/safebox.lock) and _openssl as soon as any submodule is imported, "
                     "even cryptography.exceptions; the bare package adds nothing "
                     "(evidence/probe-crypto-closure.json). Vault modules that import cryptography: "
                     + ", ".join(sorted(k for k, v in probe[
                         "added_outside_stdlib_cryptography_and_trader_safebox"].items()
                         if k.startswith("trader_safebox") and v)),
            "consequence": "no safe-box module may import a cryptography submodule while this "
                           "node stands: SI3 (AEAD/HKDF) and SI4 (signers) cannot be adopted as "
                           "designed. The AST allow-list test (:108-118) PASSES on the overlay "
                           "(12 passed of 14).",
        },
        {
            "id": "B3-SCOPE-AND-CLOCK-SCANNERS",
            "class": "SAFE_BOX grant rows (tests/architecture/rules/scope_sb.py SB_GRANTS, empty "
                     "today) and the CLK policy of decisions.md section 4 (root decision)",
            "observed": [f"{f['scanner']} {f['finding']['rule']} {f['path']}:{f['finding']['line']}"
                         f" {f['finding']['detail']}" for f in scan["findings"]],
            "source": "evidence/statics/linux-run-0002 (the PR branch's scanners run over the "
                      "candidate src; informational, not one of the three statics)",
            "needed": "per row a reviewed grant (SCOPE-CRED for the three cryptography importers; "
                      "SCOPE-LATER for vault.py 'class Vault') or a design change; CLK-1 stays "
                      "until the root decides conflict (c)",
        },
        {
            "id": "B4-GATE-VAULT-TMPFS",
            "class": "gate infrastructure (scripts/linux_gate.py, lead) or a reviewed fixture "
                     "change in three SAFE_BOX test files",
            "observed": f"plain gate legs: {report['outcomes']} per leg; errors by file {by_file}; "
                        "every one at fixture setup: assert base.stat().st_uid == os.getuid() on "
                        "/vault-test, which only the parts' own harness mounted "
                        "(evidence/linux-gate-plain)",
            "needed": "the gate legs (and gate b, arm64) mount the private tmpfs "
                      "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216, or the "
                      "file-I/O tests take a private 0700 directory another way; with the mount "
                      "the union is 1429 passed per leg (evidence/linux-gate-vault-tmpfs)",
        },
        {
            "id": "B5-PYPROJECT-TID251",
            "class": "CORE TEST_WEAKENING (decisions.md 4.3: two reviewers) after the root approves "
                     "C1",
            "observed": "the candidate's statics are clean only with the duration's two TID251 "
                        "lines; the PR branch pyproject is f528ec22 (not the 83454d8b preimage)",
            "needed": "re-apply the two lines onto the then-current pyproject; never copy the "
                      "candidate pyproject over it",
        },
    ]


def preimages() -> list[dict[str, object]]:
    """Every tracked-file pin of the closed parts that the SI3 adoption will meet again."""
    rows: list[dict[str, object]] = []

    def add(kind: str, part: str, source: str, pins: dict[str, str], meaning: str) -> None:
        for path, digest in sorted(pins.items()):
            rows.append({"kind": kind, "part": part, "recorded_in": source, "path": path,
                         "meaning": meaning, **state(path, digest)})

    duration = json.loads((VK / "native-duration-prerequisite-v1/packet.json").read_bytes())
    add("CANDIDATE_DIFF_PREIMAGE", "native-duration",
        ".cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1/packet.json "
        "actual4_preimages", duration["actual4_preimages"],
        "the duration candidate's diffs (native-duration-prerequisite-v1/diffs/) apply to these "
        "bytes; adoption re-applies them onto the then-current file and re-runs the focused tests "
        "and the condition-7 mutations (decisions.md 4.3 item 4)")
    candidate6 = {k: v for k, v in duration["candidate6_pins"].items()
                  if not k.startswith(("src/trader_safebox/", "tests/safebox/"))}
    add("CANDIDATE_POSTIMAGE_NOT_MERGED", "native-duration",
        "native-duration-prerequisite-v1/packet.json candidate6_pins", candidate6,
        "the proposed tracked-file bytes (CLK policy, TID251 ignore); NOT in the merged tree; "
        "must be rebuilt on the current preimage, never copied over it")
    atomic = json.loads((VK / "atomic-writer-v1/fresh-runtime-union-packet-01a16039.json")
                        .read_bytes())
    add("STATIC_SCANNER_INPUT", "atomic-writer + held-auth-reader",
        "atomic-writer-v1/fresh-runtime-union-packet-01a16039.json scanner13_pins (the same 13 "
        "files held-auth-reader statics copied from atomic-writer-v1/statics/run0007/scanners)",
        atomic["scanner13_pins"],
        "the tracked hygiene/scope scanners the parts' HYG/SCOPE static scans ran with; a stale "
        "row means the scan must be repeated with the current scanners (this task did, "
        "informational: evidence/statics/linux-run-0002)")
    contract = json.loads((VK / "vault-contract-v1/packet.json").read_bytes())
    add("DERIVATION_SOURCE", "vault-contract", "vault-contract-v1/packet.json source_input_pins",
        contract["source_input_pins"],
        "the legacy tracked files the portable contract (vault.py, memory.py, test_vault_contract, "
        "test_names, conftest) was derived from; a stale row means the port may miss a later edit")
    reuse = json.loads((VK / "secret-masker-v1/reuse-proof-final.json").read_bytes())
    add("DERIVATION_SOURCE", "secret-masker", "secret-masker-v1/reuse-proof-final.json production",
        {v["origin"]: v["origin_sha256"] for v in reuse["production"].values()},
        "the legacy tracked files the box's errors/secret/scrub/secret_scan were derived from")
    index = json.loads((VK / "index-codec-v1/packet.json").read_bytes())
    external: dict[str, str] = {}
    for key, value in index["external_pins"].items():
        digest = value.get("sha256") if isinstance(value, dict) else value
        if key.startswith(("src/", "tests/")) and isinstance(digest, str):
            external[key] = digest
    add("EXTERNAL_PIN", "index-codec", "index-codec-v1/packet.json external_pins", external,
        "tracked files the index codec's review relied on (wire schema, canonical JSON, frozen "
        "boundary)")
    # The statics configuration of every part: one row, the parts listed.
    record = json.loads((CANDIDATE / "evidence" / "part-pins.json").read_bytes())
    configs: dict[str, list[str]] = {}
    for part in record["parts"]:
        for tree_rel, info in part["trees"].items():
            digest = info["tree_sha256"].get("pyproject.toml")
            if digest is not None:
                configs.setdefault(digest, []).append(f"{part['part']} ({tree_rel})")
    for digest, parts in sorted(configs.items()):
        add("STATICS_CONFIG", "; ".join(parts),
            "candidate/evidence/part-pins.json trees[*].tree_sha256['pyproject.toml']",
            {"pyproject.toml": digest},
            "the pyproject the parts' statics ran with; the candidate's statics used main's "
            "83454d8b plus the duration's two TID251 lines (8c13bb0e)")
    for row in rows:
        if row["kind"] == "CANDIDATE_POSTIMAGE_NOT_MERGED" or (
                row["kind"] == "STATICS_CONFIG" and row["pinned"] == SHA_DURATION_PYPROJECT):
            row["status"] = "PROPOSED_POSTIMAGE_NOT_APPLIED"
    return rows


def whole_tree_snapshot() -> dict[str, object]:
    pins = json.loads((VK / "native-duration-prerequisite-v1/runtime-base979-pins.json")
                      .read_bytes())
    counts = {"pins": len(pins), "equal_on_main": 0, "equal_on_pr": 0, "absent_on_pr": 0}
    tree_main = dict(line.split("\t", 1)[::-1] for line in
                     git("ls-tree", "-r", "--format=%(objectname)\t%(path)", MAIN).splitlines())
    tree_pr = dict(line.split("\t", 1)[::-1] for line in
                   git("ls-tree", "-r", "--format=%(objectname)\t%(path)", HEAD).splitlines())
    for path, digest in pins.items():
        for side, tree, commit in (("main", tree_main, MAIN), ("pr", tree_pr, HEAD)):
            if path not in tree:
                if side == "pr":
                    counts["absent_on_pr"] += 1
                continue
            data = blob(commit, path)
            if data is not None and sha(data) == digest:
                counts[f"equal_on_{side}"] += 1
    counts["meaning"] = ("the duration runtime pinned the whole tracked tree it ran on (979 "
                         "files); historical evidence only, not a preimage of the candidate")
    return counts


def main() -> int:
    if OUT.exists():
        print(f"refusing to overwrite {OUT}", file=sys.stderr)
        return 2
    tracked = []
    for path, why, lane in TRACKED:
        row = {"path": path, "why": why, "owner_now": LANES[lane], **state(path)}
        row["main_equals_pr"] = row["main"] == row["pr"]
        row["last_commit_main"] = last_commit(MAIN, path)
        row["last_commit_pr"] = last_commit(HEAD, path)
        tracked.append(row)
    blocks = {}
    for side, data in (("main", blob(MAIN, "pyproject.toml")), ("pr", blob(HEAD, "pyproject.toml")),
                       ("worktree", disk("pyproject.toml")),
                       ("candidate", (CANDIDATE / "tree" / "pyproject.toml").read_bytes())):
        assert data is not None
        blocks[side] = {"file_sha256": sha(data), **contract_blocks(data.decode("utf-8"))}
    for contract_id in BLOCK_IDS:
        values = {side: blocks[side].get(contract_id, {}).get("sha256") for side in blocks}
        blocks.setdefault("block_equal_everywhere", {})[contract_id] = len(set(values.values())) == 1
    candidate_paths = {}
    tree_pins = json.loads((CANDIDATE / "tree-pins.json").read_bytes())
    for path, digest in sorted(tree_pins.items()):
        row = state(path)
        row["candidate"] = digest
        row["relation"] = (
            "NEW (absent on main and the PR branch)" if row["main"] is None and row["pr"] is None
            else "IDENTICAL on main and the PR branch" if row["main"] == row["pr"] == digest
            else "TRACKED FILE, DIFFERS (statics configuration only, not overlaid)"
            if path == "pyproject.toml" else "DIFFERS")
        candidate_paths[path] = row
    pre = preimages()
    stale = [r for r in pre if r["status"] not in ("CURRENT", "PROPOSED_POSTIMAGE_NOT_APPLIED")]
    blockers = adoption_blockers(tree_pins)
    for row in tracked:
        row["under_Q_SI3_1_answer_1"] = UNDER_A3.get(row["path"], UNDER_A3_DEFAULT.get(
            row["path"].rsplit("/", 1)[0], "unchanged by the answer"))
    run_commit = json.loads((CANDIDATE / "evidence/scratch-tree.json").read_bytes())["commit"]
    moved = git("diff", "--name-only", run_commit, HEAD).split()
    record = {
        "task": "SB-SI3-CONS step 3: rebase map",
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "trees": {
            "main": MAIN, "pr_branch": BRANCH, "pr_head": HEAD, "pr_remote": REMOTE,
            "main_is_ancestor_of_pr": MAIN_IS_ANCESTOR,
            "runs_tree_commit": run_commit,
            "paths_changed_runs_tree_to_pr_head": moved,
            "candidate_relevant_paths_changed_since_runs_tree": sorted(
                p for p in moved if p.startswith(RUN_RELEVANT)),
            "worktree": str(WORKTREE),
            "worktree_uncommitted": sorted(
                line[3:] for line in git("status", "--short", "--untracked-files=no").splitlines()),
        },
        "candidate": {"tree_pins_sha256": sha((CANDIDATE / "tree-pins.json").read_bytes()),
                      "files": len(tree_pins)},
        "tracked_files": tracked,
        "pyproject_blocks": blocks,
        "stale_preimages": [
            {k: r[k] for k in ("kind", "part", "path", "pinned", "main", "pr", "status",
                               "recorded_in", "meaning")} for r in stale],
        "preimages": pre,
        "adoption_blockers_observed": blockers,
        "candidate_paths": candidate_paths,
        "whole_tree_snapshot": whole_tree_snapshot(),
        "summary": {
            "tracked_files": len(tracked),
            "tracked_main_differs_from_pr": sorted(r["path"] for r in tracked
                                                   if not r["main_equals_pr"]),
            "tracked_uncommitted_in_worktree": sorted(r["path"] for r in tracked
                                                      if r["uncommitted_in_worktree"]),
            "preimage_rows": len(pre),
            "stale_preimage_rows": len(stale),
            "stale_by_status": {s: sum(1 for r in stale if r["status"] == s)
                                for s in sorted({str(r["status"]) for r in stale})},
            "candidate_new_paths": sum(1 for r in candidate_paths.values()
                                       if r["relation"].startswith("NEW")),
            "candidate_identical_paths": sorted(p for p, r in candidate_paths.items()
                                                if r["relation"].startswith("IDENTICAL")),
            "adoption_blockers": [b["id"] for b in blockers],
        },
    }
    OUT.write_bytes((json.dumps(record, indent=1) + "\n").encode())
    print(json.dumps({"out": str(OUT), "sha256": sha(OUT.read_bytes()),
                      "summary": record["summary"]}, indent=1))
    for row in record["stale_preimages"]:
        print(f"  {row['status']:<18} {row['path']:<48} pinned {str(row['pinned'])[:8]} "
              f"main {str(row['main'])[:8]} pr {str(row['pr'])[:8]}  ({row['kind']}, {row['part']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
