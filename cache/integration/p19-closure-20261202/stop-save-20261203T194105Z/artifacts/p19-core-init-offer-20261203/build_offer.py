"""Build a pinned UNAPPLIED CLI offer; never import or execute product code."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path


BASE = "428f61c1914a5e2ebf0f7e385d5891f1f6468047"
CLAUDE = "958f6847f3c6cb059a8d7c045bdb1d857b21419c"
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO")
OUT = Path(__file__).parent
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
ENTRY = "src/trader/admin/ctl/entry.py"
WRAPPER = "deploy/router/supervisor_image.py"


def git(*arguments: str) -> bytes:
    return subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, check=True, timeout=30
    ).stdout


def once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


entry_base = git("show", f"{BASE}:{ENTRY}")
wrapper_base = git("show", f"{BASE}:{WRAPPER}")
assert entry_base == git("show", f"{CLAUDE}:{ENTRY}")
assert wrapper_base == git("show", f"{CLAUDE}:{WRAPPER}")
entry = entry_base.decode("utf-8")
entry = once(
    entry,
    'def _main_private(arguments: Sequence[str]) -> int:\n',
    'def _main_core_init() -> int:\n'
    '    """Harden before loading the original Core commissioning composition."""\n'
    '    from trader.admin.vault.process_guard import ProcessGuardError  # noqa: PLC0415\n\n'
    '    try:\n'
    '        guard_process()\n'
    '    except ProcessGuardError:\n'
    '        sys.stderr.write("error: process hardening refused; nothing was changed\\n")\n'
    '        return EXIT_NOT_RUN\n\n'
    '    from trader.admin.ctl.core_init import main as initialize  # noqa: PLC0415\n\n'
    '    return initialize()\n\n\n'
    'def _main_private(arguments: Sequence[str]) -> int:\n',
)
entry = once(
    entry,
    '    arguments = list(sys.argv[1:] if argv is None else argv)\n',
    '    arguments = list(sys.argv[1:] if argv is None else argv)\n'
    '    if arguments[:1] == ["init"]:\n'
    '        if arguments != ["init"]:\n'
    '            sys.stderr.write("error: init accepts no arguments; nothing was changed\\n")\n'
    '            return EXIT_USAGE\n'
    '        return _main_core_init()\n',
)
entry = once(
    entry,
    'arguments[2:3] in ([market.GROUP], [risk.GROUP])',
    'arguments[2:3] in ([market.GROUP], [risk.GROUP], ["init"])',
)
wrapper = once(
    wrapper_base.decode("utf-8"),
    '    needs_key = kind == "vault" or tuple(arguments[:1]) not in {("market",), ("risk",)}\n',
    '    if kind == "ctl" and tuple(arguments[:1]) == ("init",) and tuple(arguments) != ("init",):\n'
    '        raise ImageError("IMAGE wrapper arguments refused")\n'
    '    needs_key = kind == "vault" or (\n'
    '        tuple(arguments[:1]) not in {("market",), ("risk",)}\n'
    '        and tuple(arguments) != ("init",)\n'
    '    )\n',
)

checks = []
proposed = {}
for path, content in ((ENTRY, entry), (WRAPPER, wrapper)):
    formatted = subprocess.run(
        [RUFF, "format", "--no-cache", "--stdin-filename", path, "-"],
        cwd=ROOT, input=content.encode("utf-8"), capture_output=True, check=True, timeout=30,
    ).stdout
    tree = ast.parse(formatted, filename=path)
    compile(tree, path, "exec")
    for arguments in (
        ["check", "--no-cache", "--stdin-filename", path, "-"],
        ["format", "--check", "--no-cache", "--stdin-filename", path, "-"],
    ):
        result = subprocess.run(
            [RUFF, *arguments], cwd=ROOT, input=formatted, capture_output=True,
            check=False, timeout=30,
        )
        checks.append({
            "path": path, "arguments": arguments, "exit": result.returncode,
            "stdout": result.stdout.decode("utf-8"), "stderr": result.stderr.decode("utf-8"),
        })
        assert result.returncode == 0, checks[-1]
    proposed[path] = formatted
    (OUT / ("entry.proposed.py.txt" if path == ENTRY else "supervisor_image.proposed.py.txt")).write_bytes(formatted)

patch = "".join(
    "".join(difflib.unified_diff(
        (entry_base if path == ENTRY else wrapper_base).decode("utf-8").splitlines(keepends=True),
        data.decode("utf-8").splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}",
    ))
    for path, data in proposed.items()
)
(OUT / "cli-wrapper.unapplied.patch").write_text(patch, encoding="utf-8", newline="\n")

contracts = [
    ENTRY, WRAPPER, "src/trader/store/store.py", "src/trader/store/database_file.py",
    "src/trader/store/connection.py", "src/trader/store/writer_lock.py", "src/trader/store/migrate.py",
    "src/trader/sys/service/execution_bootstrap.py", "src/trader/admin/vault/vault_commands.py",
]
pins = {path: {
    "git_blob": git("rev-parse", f"{BASE}:{path}").decode("ascii").strip(),
    "sha256": hashlib.sha256(git("show", f"{BASE}:{path}")).hexdigest(),
} for path in contracts}
offer = {
    "status": "UNAPPLIED_NAMED_OWNER_REQUEST_NOT_AN_IMPLEMENTED_INIT",
    "base": BASE, "compared_claude": CLAUDE,
    "authority": "canonical PLAN closing AMENDMENT FN23-a; SIMPLIFY-PROPOSAL-20261126 FN23-a",
    "pins": pins,
    "proposed_files": {path: hashlib.sha256(data).hexdigest() for path, data in proposed.items()},
    "patch_sha256": hashlib.sha256(patch.encode("utf-8")).hexdigest(),
    "existing_behavior_preserved": [
        "vault init and vault init --replace remain existing FileVault handlers",
        "SI9 source/import wrappers, activation, actual VPS role and ServiceSpec(core) stay unchanged",
        "only exact ctl ('init',) becomes keyless; malformed init is rejected before PID1 key borrow",
        "normal KEY_MISSING PAPER is not classified as VaultState.ABSENT",
    ],
    "required_original_api": {
        "store_signature": "Store.open_initial_core(settings: DatabaseSettings, *, check: Callable[[], None], deadline_ns: int) -> WriterConnection",
        "ownership": "same original Store.open_writer creation path; one original SQLite connection and _ExistingCoreOpen custody; no new actor/pool/writer",
        "lock_signature": "WriterLock.acquire_initial_core(*, wait_for_dead_holder: bool, check: Callable[[], None], deadline_ns: int, failure: ExistingCoreFailure) -> LockAcquisition",
        "file_contract": "original resolver strict O_EXCL variant; FileExistsError must never fall through to existing; actual new file FD retained until original SQLite borrower physically retires",
        "native_builder": "NEW trader.admin.ctl.core_init.main only after original ports exist; fixed original /etc/trader/bootstrap.toml, actual core UID from existing wrapper, original SystemClock",
        "horizon": "P6 must bind one real immutable initialization H; exec.report_wait_ms is existing preflight input, not assumed to be initialization policy; no guessed duration, new token or CLI budget/path option",
    },
    "callgraph": [
        "existing root wrapper validates actual VPS role and active release -> ServiceSpec(core) without FD3 only for exact init",
        "ctl.entry exact init -> existing guard_process -> original Core initialization composition (currently missing)",
        "actual configured data directory and original volume/owner/path checks; no mkdir or supplied database path",
        "original Store retains actual operation/lock before I/O; observe existing Core without opening it and refuse",
        "original bounded WriterLock guards the canonical missing-Core sidecar before strict exclusive file creation; recheck absence under lock",
        "retain creator FD/DatabaseFile identity and reuse original creating Store opener; no second SQLite connect or lock acquisition",
        "same original writer.existing_core_startup(check, deadline_ns=H) -> migrate(writer, original clock) -> AuditLog(writer, original clock).verify()",
        "real IOERR/FULL/EIO/ENOSPC/EDQUOT poisons before any dependent application write, checkpoint or clean publication; retain raw/pin/kernel debt and all actual errors",
        "publish only the actual completed schema/full audit result; no Ready or trading permit; retirement and completed result survive cancellation",
    ],
    "normal_start_prerequisite": "original service main must map genuine missing Core / VaultState.ABSENT to DATA_VOLUME_MISSING exit78 without DB/lock/WAL/SHM creation; do not map lawful KEY_MISSING to absent and do not change IOERR exit75",
    "static": {"ast_compile": "PASS: proposed CLI/wrapper only", "ruff": checks,
               "mypy": "NOT_RUN: real core_init composition and original owner methods do not exist; no stubs or ignored missing interfaces supplied"},
    "product_imported_or_executed": False, "runtime": "UNRUN", "source_applied": False,
}
(OUT / "owner-request.json").write_text(json.dumps(offer, indent=2) + "\n", encoding="utf-8", newline="\n")
cases = [
    ("fresh_full_initialization", "actual empty canonical local data_dir; original Store/Clock and functional-test H", "open_initial_core -> existing_core_startup -> migrate -> full AuditLog.verify", "same native writer; FULL=2; registered schema; verified audit; real close then kernel reacquire"),
    ("existing_core_untouched", "real migrated Core plus original durable audit sentinel; capture inode, bytes and names", "open_initial_core", "refuse without Core FD/open or SQLite mutation; exact sentinel/inode/bytes/names retained"),
    ("existing_empty_or_unversioned_core_untouched", "existing empty or nonempty unversioned Core", "open_initial_core", "refuse; no migration/overwrite or automatic fresh start"),
    ("exclusive_create_race", "native other file appears after absence observation and before O_EXCL", "original exclusive creator under original kernel lock", "FileExistsError retained; other file unchanged; zero SQLite connections; no fallback"),
    ("actual_holder_cannot_be_displaced", "original live Core writer and native flock", "second init owner", "no extra Core descriptor; original writer/lock/FULL and durable contents remain"),
    ("same_immutable_H_and_revocation", "actual injected Clock/current callback; expired before create and revoked immediately before COMMIT", "original init/migration scopes", "same original error identity; no budget renewal; zero artifacts before create; actual rollback/cleanup and retained completion after a committed effect"),
    ("fatal_driver_io_keeps_real_debt", "reuse original Core428 typed native-driver injection pattern at init open/config/migration", "SQLITE_IOERR/FULL and native flush errors", "poison before next SQL/fsync/clean publication; original raw/pin/flock debt and every cleanup error visible; exit75, no fabricated init result"),
    ("native_cli_and_vault_separation", "original wrapper/ctl constructors with observable key-borrow and vault factories", "exact init; init with arbitrary arguments; vault init; SI9 routes", "init no PID1/key/vault intake; same core role/release; invalid init no operation; existing vault/SI9 byte contracts unchanged"),
    ("normal_missing_and_keyless_paper", "reuse original Core428 missing-Core negative and genuine VaultState values", "normal start, not explicit init", "genuine absent -> exit78/no DB lock WAL SHM; KEY_MISSING PAPER remains lawful; no first-run token introduced"),
]
(OUT / "causal-test-proposal.json").write_text(json.dumps({
    "status": "PROPOSAL_ONLY_REQUIRES_REAL_OWNER_PORTS", "base": BASE,
    "new_test_paths": ["tests/unit/store/test_core_initialization.py", "tests/unit/ctl/test_core_init.py"],
    "tests": [{"name": name, "actual_setup": setup, "action": action, "causal_assertions": assertions}
              for name, setup, action, assertions in cases],
    "runtime": "UNRUN", "no_product_import_or_behavior": True,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"status": offer["status"], "base": BASE,
                  "patch_sha256": offer["patch_sha256"], "proposed_files": offer["proposed_files"],
                  "ast_compile": "PASS2", "ruff_check_and_format": "PASS2", "runtime": "UNRUN"}, indent=2))
