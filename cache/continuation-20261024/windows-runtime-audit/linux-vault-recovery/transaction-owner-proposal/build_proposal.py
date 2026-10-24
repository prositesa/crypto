"""Cache-only source/authority inventory. No project imports or execution."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pin(relative: str) -> dict[str, object]:
    path = ROOT / relative
    data = path.read_bytes()
    return {"path": relative, "sha256": sha(data), "bytes": len(data)}


def dump(name: str, value: object) -> str:
    data = (json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("ascii")
    (OUT / name).write_bytes(data)
    return sha(data)


CANDIDATE = ".cache/si-impl/SI3/candidate/tree"
SB = CANDIDATE + "/src/trader_safebox"
authority_paths = [
    ".cache/linux-design/PLAN.md",
    ".cache/linux-design/result.json",
    "docs/spec/readme-answers.md",
    ".cache/si-impl/SI3/decisions.md",
    ".cache/si-impl/SI3/candidate/results.json",
    ".cache/si-impl/SI3/candidate/provenance.json",
    ".cache/si-impl/SI3/candidate/tree-pins.json",
    ".cache/si-design/linux-vault-key-20261021/held-transaction-owner-next-contract-worker-01a16039-v1.json",
    ".cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/format-key-proposal/proposal.json",
    ".cache/continuation-20261024/windows-runtime-audit/secondary-docs-proposal/proposal.json",
    ".cache/continuation-20261024/windows-runtime-audit/secondary-docs-proposal/qsi3-a3-addendum.json",
]
reuse_paths = [
    SB + "/vault/filevault.py", SB + "/vault/composition.py",
    SB + "/vault/fileformat.py", SB + "/vault/index_codec.py",
    SB + "/vault/errors.py", SB + "/vault/subkeys.py", SB + "/vault/vaultkey.py",
    SB + "/_duration.py",
    CANDIDATE + "/tests/safebox/vault/test_file_vault_read.py",
    CANDIDATE + "/tests/safebox/vault/test_held_index_auth.py",
    CANDIDATE + "/tests/safebox/vault/test_atomic_file_replace.py",
    CANDIDATE + "/tests/safebox/test_duration.py",
    "src/trader_domain/clock.py", "src/trader/admin/vault/vault.py",
    "src/trader/admin/vault/errors.py", "src/trader/admin/vault/secret.py",
    "tests/unit/vault/test_vault_contract.py", "tests/unit/vault/conftest.py",
]
pins = [pin(p) for p in authority_paths + reuse_paths]

research = json.loads((ROOT / ".cache/linux-design/result.json").read_text(encoding="utf-8"))["research"][1]
lines = research["report"].splitlines()
selected = list(range(120, 151)) + list(range(165, 188)) + list(range(202, 225)) + list(range(247, 267))
extract = {
    "authority": pin(".cache/linux-design/result.json"),
    "section": "research[1].report",
    "line_number_domain": "1-based lines in the decoded report string, not physical JSON file lines",
    "excerpts": [{"line": i + 1, "text": lines[i]} for i in sorted(set(selected)) if i < len(lines)],
    "precedence_limits": [
        "Historical environment/proc1 key-delivery instructions are NOT proposed for adoption; current delivered FIFO intake and A3/SI9 authority govern.",
        "Historical Windows import/revocation and uid descriptions do not authorize credential access or change current custody.",
        "The later held-owner contract supersedes a broad stale-temp sweep: only owned, identity-proven names are cleaned while the actual lock is held.",
        "Candidate authenticated reader metadata/error precedence is retained; no mechanical relaxation to the older report's looser mode wording.",
    ],
}
extract_sha = dump("authority-extracts.json", extract)

source = (ROOT / (SB + "/vault/filevault.py")).read_text(encoding="utf-8")
tree = ast.parse(source)
anchors = {}
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in {
        "_components", "_directory_ok", "_file_ok", "_read_authenticated_fd",
        "_open_authenticated_at", "_perform", "_close_once", "_io_closed", "read_index",
        "_ReplaceOutcome", "_replace_complete_at", "_perform_write_at", "_write_preflight",
    }:
        normalized = ast.dump(node, include_attributes=False).encode("utf-8")
        anchors[node.name] = {"line": node.lineno, "end_line": node.end_lineno, "ast_sha256": sha(normalized)}

paths = [
    {"path": "src/trader/admin/vault/filevault.py", "action": "NEW", "owner": "handoff_audit after ROOT claim+sync release", "role": "sole CORE filesystem writer and public FileVault/assessment/transaction owner"},
    {"path": "src/trader/admin/vault/errors.py", "action": "CHANGE", "owner": "handoff_audit after ROOT claim+sync release", "role": "append fixed L6 file states/refusals and truthful possible/committed publication outcomes; platform-neutralize only obsolete error docstrings"},
    {"path": "tests/unit/vault/test_file_vault_io.py", "action": "NEW", "owner": "handoff_audit after ROOT claim+sync release", "role": "native POSIX owner/transaction/init/CRUD/lock/crash/rotation/backup/restore/privacy controls"},
    {"path": "tests/unit/vault/test_vault_states.py", "action": "NEW", "owner": "handoff_audit after ROOT claim+sync release", "role": "all ten assessment states, exact key role handling, never-echo fail-closed behavior"},
]

proposal = {
    "kind": "CORE_L6_FILEVAULT_TRANSACTION_OWNER_CLAIM_PROPOSAL",
    "status": "CACHE_ONLY_SOURCE_PROPOSAL_NOT_IMPLEMENTED_NOT_CLAIMED_NOT_TESTED",
    "author": "/root/handoff_audit",
    "source_pins": pins,
    "retained_filevault_ast_anchors": anchors,
    "authority_extracts": {"path": str((OUT / "authority-extracts.json").relative_to(ROOT)).replace("\\", "/"), "sha256": extract_sha},
    "exact_proposed_owned_paths": paths,
    "path_preimages": [{"path": p["path"], "exists": (ROOT / p["path"]).exists(), "sha256": sha((ROOT / p["path"]).read_bytes()) if (ROOT / p["path"]).exists() else None} for p in paths],
    "preservation": {
        "A3": "Q-SI3-1 readme-answers800-809 + decisions179-199 authorizes program-side Linux Vault/current KeyManager and raw-key custody until SI9. Separate CORE and SAFE_BOX code share authenticated file format/public KAT data only; no cross-import.",
        "no_recreation": "Reuse exact newest42 candidate authenticated read and private atomic mechanics; adapt import ownership to CORE, not copy a superseded whole module. Existing algorithms and data KAT remain KR4's format/key ownership.",
        "existing_evidence": "SI3 candidate1429 per leg is retained historical qualified x64 evidence, status pending independent review/not adopted; no owner/CORE/ARM/new execution credit donated.",
        "duration_correction": "Newest42 contains _duration.py/test_duration.py. Old held-owner absence blocker is historical. Its narrow CLK policy files remain unmerged and duration ARM RED remains retained. It is no flock owner or cadence implementation.",
        "unchanged_contracts": "Existing Vault Protocol, CORE Secret, KeyManager, Masker, entry-name/prefix rules and financial controls remain unchanged. Only fileformat imports AEAD/HKDF. No environment reads or implicit creation.",
    },
    "reused_format_interface": {
        "authority": "format-key-proposal/proposal.json ec2701f6cdeba87f52928c0ff4f041681c2bb206a3b2188564369e9f5c4c22e9",
        "accepted_by_owner_as_proposal": True,
        "FileKeys": "current: Subkeys|None; next: Subkeys|None; problems: tuple[IntakeProblem,...]; derive_intake(exact KeyIntake) once at trusted composition. Original masters remain caller-owned and are wiped by that composition.",
        "native_types": "VaultHeader/Subkeys/EntryRecord/VaultIndex aliases and original capture helpers, no duplicate donor types.",
        "role_handling": "Capture current then next genuine opaque holders. Same key present in both is OPEN current-first, not an automatic rotation. OPEN_UNDER_NEXT_KEY only when the selected original holder is the next role and no current route authenticated.",
        "malformed": "Do not collapse malformed intake or derive faults to missing/wrong. Preserve vaultkey.VaultKeyMalformedError/KeyMalformedReason in its stdlib key module; no errors.py reverse import or duplicate class. Health may carry only safe typed reasons, never original payload text.",
        "error_coordination": "errors.py candidate fixed FileAbsent/Corrupt/Format/KeyMissing/KeyWrong/Permission/Storage classes must be present before format imports become runnable; ROOT coordinates this shared checkpoint rather than each author editing errors.py.",
    },
    "public_surface_proposal": {
        "exact_signature_proposal_not_implemented": [
            "FileVault(directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock)",
            "FileVault.create(directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock) -> FileVault",
            "FileVault.open(directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock) -> FileVault",
            "assess(directory: str, keys: FileKeys, *, expected_uid: int, namespace: str) -> VaultHealth",
            "FileVault.status(self) -> VaultHealth",
            "FileVault.generation(self) -> int",
            "FileVault.check(self) -> VaultCheck",
            "FileVault.rotate(self) -> CommitReceipt",
            "FileVault.backup(self) -> BackupRef",
            "FileVault.restore(self, source: BackupSelector) -> CommitReceipt",
            "FileVault.export_backup(self, destination_directory: str, *, destination_uid: int) -> BackupRef",
        ],
        "bounded_constructor_and_extra_types": "Constructor captures configuration only, never creates storage. open performs a bounded authenticated read and returns only if OPEN; explicit create is the only first-primary path. Clock is trusted composition, not a request. Native entropy/wait and fixed names are held internal dependencies; no public arbitrary transform/nonce/wait/FD interface. Extra dataclasses/StrEnums live in filevault.py: VaultHealth, VaultCheck (counts only), CommitReceipt (closed stage/generation/committed facts), BackupRef (fixed generation/name, not ciphertext), BackupSelector (prev or exact native u64 generation, never an arbitrary source path). Public write-method errors distinguish precommit/uncertain/committed-cleanup. Signature details remain ROOT-reviewable before claim; no encoded implementation claim.",
        "readonly_vs_writer": "assess/status/generation/check/fetch/exists/names use the retained unlocked bounded read; no ambient Clock needed for assessment. create/store/delete/rotate/backup/restore/export own the actual lock and all filesystem writes. Export needs ROOT-authorized destination metadata and a distinct checked ciphertext-only destination policy; it never accepts a user path as backup source authority.",
        "FileVault": "Explicit trusted composition of directory + FileKeys + namespace + expected native UID + existing Clock + held native nonce/token/wait implementation. No raw master, environment lookup, borrowed FD, arbitrary filesystem path/transform callback or request-supplied authentication token.",
        "Vault_protocol": ["namespace", "target_name(name)", "store(name, Secret)->None", "fetch(name)->new Secret", "exists(name)->bool", "delete(name)->bool", "names(prefix='')->sorted tuple[str,...]"],
        "extra_operations": [
            "create/init explicitly refuses any existing primary; ordinary open/store never creates storage implicitly",
            "assess/status returns a redacted typed VaultHealth with one of the ten native states; no unrelated exception text",
            "check decrypts each entry only in this explicit operation, returns counts only",
            "rotate uses explicitly delivered current/next roles, decrypts/reseals each entry under the new key and validates the full new candidate before publication",
            "backup retains authenticated generation metadata under fixed backup/ names, last ten retained; export is ciphertext-only and ROOT command composition owns destination authority",
            "restore accepts a typed prev/generation selector, authenticates a bounded held backup and publishes a new generation under an explicit restore operation; confirmation belongs ROOT command layer",
        ],
        "health": "ABSENT, KEY_MISSING, KEY_MALFORMED, KEY_WRONG, FILE_CORRUPT, FORMAT_UNSUPPORTED, PERMISSIONS, STORAGE_UNAVAILABLE, OPEN, OPEN_UNDER_NEXT_KEY. Only the two OPEN states permit signer composition. Candidate crypto/framing/native refusal order retained; assess never raises ordinary operational/input failures and never echoes input. Process-control BaseExceptions remain exceptional, not fabricated health.",
        "generation": "Authenticated native u64 controls writer sequencing; max refuses before transform/nonce. Raw header generation is diagnostic untrusted data until authenticated; UTC metadata never establishes version order or latest authority.",
    },
    "owner_lifecycle": [
        "Capture validated typed configuration/key roles before callbacks; resolve/check ancestor and final parent once into an immediately registered FD lifetime.",
        "Open a fresh vault.lock OFD under the held parent. Exclusive-create distinguishes a new inode; register, fchmod0600, validate. Existing lock is never chmod-repaired. Require regular empty expected-UID0600 nlink1, no-follow/nonblocking/canonical parent, and verify current name identity after flock success.",
        "LOCK_EX|LOCK_NB under the original single5s monotonic contention budget beginning before first attempt after lock validation. Only genuine contention retries; EINTR/wakes never reset it. Wait at most remaining duration and recheck native nondecreasing readings. No count approximation, wall-UTC timer, unbounded blocking flock or new product knob.",
        "Under the actual lock, open primary once through the retained helper, authenticate exactly its stable bounded bytes while retaining the original FD. No read_index-then-reopen gap, previous fallback or implicit create.",
        "Apply one internal native CRUD operation to the authenticated current index. Missing delete is a no-op, no entry value decryption for exists/names/delete. Store never wipes/consumes caller Secret. Validate new graph and seal once at generation+1, preserving record creation times and updating only actual modified records.",
        "Call retained _replace_complete_at only with this owner's actual held parent/oldFD, lock lifetime and captured candidate bytes. Keep separate index nonce and temp-token entropy sources. Preserve previous/primary/barrier facts and never rollback/reapply/reseal on uncertain publication.",
        "Complete managed backup/prune/rotation cleanup while still holding the same lock. Every metadata/name operation is under held parent/backup descriptors, with owner/mode/no-follow/identity validation. Never sweep arbitrary stale names, follow user paths, delete unowned files or infer ownership after a syscall performed then raised.",
        "Close old FD, lock FD and directory FDs in reverse owned order, once each. Keep publication facts if cleanup fails; clear reference-bearing locals before outward fixed exceptions/health/receipts. No path/key/blob/index/callback/foreign-exception retention in own outward error frames.",
    ],
    "closed_publication_outcomes": {
        "REFUSED": "Primary not attempted. Actual safe precommit reason retained; do not claim every namespace unchanged.",
        "COMMIT_UNCERTAIN": "Primary attempted with unknown completion or replace returned without final directory barrier; fixed VaultCommitUncertainError plus closed stage facts. No automatic retry/rollback.",
        "COMMITTED": "Required returned commit+directory barriers and no owner/kernel cleanup failure. Syscall model evidence, not power-loss/latest/antirollback guarantee.",
        "COMMITTED_CLEANUP_FAILED": "Fixed explicit committed-cleanup refusal/receipt preserving committed=True and safe stage facts; never an ordinary safe-to-retry Storage error. Backup/purge failure after publication belongs this state.",
    },
    "format_and_backup_bounds": {
        "unchanged": "1MiB file;512 entries;64KiB value;64-byte authenticated header;AES256GCM/HKDF format unchanged;vault.tv1/prev/lock;directory0700/files0600;hard links allowed for primary/backups but lock nlink1.",
        "names": "backup/vault.tv1.g<generation,minimum12 decimal digits>, canonical native u64 generation; .vault.tv1.<16lowerhex>.tmp and prev temp only as owned by returned exclusive creation. No artificial12-digit maximum on an authenticated u64.",
        "retention": "Last ten managed generation backups by authenticated generation, not mtime or UTC. Validate fixed managed entries before operation; no broad deletion of unknown directory members.",
        "rotation": "All entries resealed to next, new complete index verified with next before commit; old-key managed prev/backups removed only under the lock with explicit stage accounting. Exported old-key ciphertext remains outside owner cleanup authority and is reported honestly.",
        "create": "Exclusive first-primary publication needs its own no-replace path; retained replacement kernel requires an existing old FD and cannot be falsely reused as an implicit init API.",
    },
    "minimal_decisions_for_ROOT_before_code": [
        {"id": "CORE_DURATION_COMPOSITION", "proposal": "Use trusted existing trader_domain.Clock/SystemClock monotonic_ns (not SB imports or new host timer owner) and a native local Event.wait bounded by min(remaining, reviewed short poll cadence). Recheck the original5s deadline after each return. ROOT selects/reviews exact cadence and architecture findings; historical SB helper is reference only, not code adoption."},
        {"id": "RESTORE_CORRUPT_PRIMARY_GENERATION", "proposal": "Explicit restore must work for FILE_CORRUPT/ABSENT, yet normal mutation requires authenticated current. Keep restore a distinct authority path: authenticate selected backup first; choose generation only from authenticated available current/source metadata, never corrupted header. Exact rule when current cannot authenticate needs ROOT approval, with no antirollback/latest claim. Do not silently restrict restore to OPEN or invent a trusted generation."},
        {"id": "PUBLIC_POSTCOMMIT_SIGNAL", "proposal": "Approve fixed CommitUncertain and CommittedCleanupFailure subclasses/closed facts while preserving the existing Vault methods' return ABI. Existing VaultStorageError alone is too coarse after possible publication."},
        {"id": "INTEGRATION_PATHS", "proposal": "ROOT separately owns vault.py DEFAULT_NAMESPACE='trader'/platform docs, existing test_vault_contract+conftest file fixture, CLI/process_guard/commands, real_wiring locked-state tests, scope/contracts/ledger. Owner's four files are a complete transaction component, not full L6/L7 acceptance without those integrations."},
    ],
    "focused_meaningful_native_controls_planned_not_executed": [
        "Retained reader/auth/atomic mechanism tests selectively ported with original assertions and pins; before/after AST proof for any parent-open extraction. Reuse old historical evidence only where bytes/dependencies truly unchanged; adapted CORE imports require fresh applicable native execution.",
        "umask0/077; unsafe UID/mode/ancestor/symlink/FIFO/directory/hardlink/locksize; lock creation vs existing malformed inode; descriptor/name substitution; all descriptors closed once and no retained plaintext/secret canary/error context.",
        "Real independent forked writers open separate lock OFDs; two transforms are serialized with g+2 and no lost update. Real5s busy and release-before-deadline success; deterministic native-type/backward/wake/EINTR budget controls do not substitute for actual duration proof.",
        "No implicit creation; explicit init existing refusal; CRUD exact Protocol; no entry decrypt for names/exists/delete, one for fetch; caller Secret unchanged;512/64KiB/1MiB caps and generation exhaustion refuse before publication.",
        "Fail each syscall stage including performed-then-raised replace, fsync and close; assert genuine exact committed/uncertain/precommit outcomes. Native kill9 loop50gate/200H1 retained requirement, no claim from mocked power failure or old private-kernel tests alone.",
        "Automatic prev+ten hardlinked backups; restore authenticated old data as a new generation; corrupt/tampered/wrong-key/unknown-name/symlink backup refusal; rotation preserves values, old-key files no longer open, managed cleanup failures keep committed facts; off-device old-key exports remain explicit.",
        "All ten assess states including current-only/next-only/same-key roles, malformed-not-missing and foreign derive failure; random/corrupt bounded files never leak or produce an OPEN health; only authenticated OPEN states permit ROOT signer wiring.",
        "Shared data-only KAT is consumed by both implementations without import edges; full x64 official gate and ARM acceptance/known ledger closure are later ROOT integration obligations, not Windows development proof.",
    ],
    "out_of_scope_and_no_credit": [
        "No source/Git/HANDOFF/MANIFEST/scope edits, credential files, transcript reads, keys/canaries from actual users, runtime/provider calls, deployment or tests performed by this proposal.",
        "No SAFE_BOX owner implementation or adoption, no SI9 relocation, no arbitrary subprocess/socket/backend, no new crypto algorithm, no financial knobs/limits or frozen INVARIANT bypass.",
        "No fullL6/L7/phase acceptance; no duplicate old1429 campaign, no fabricated new count or unsupported ARM/power-loss proof.",
        "E0 diagnostic eb93 remains frozen/unapplied/native0; independent task, not folded into vault source claim.",
    ],
    "next": "ROOT reviews exact4 owner scope + coordinated KR4 key/format scope, chooses listed operational semantics, commits/pushes claim and successful sync, then explicitly releases tracked source. Continue saved mechanics selectively; no source edits before release.",
}
proposal_sha = dump("proposal.json", proposal)
print(json.dumps({"status": proposal["status"], "proposal": str(OUT / "proposal.json"), "sha256": proposal_sha, "owned_paths": [p["path"] for p in paths], "authority_extracts_sha256": extract_sha}, indent=2))
