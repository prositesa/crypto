"""Finish one terminal materialization: small official archive, then owned q.cleanup.

Never opens the raw vendor input, duplicates the large gzip into logs, or retries
static-cache deletion. Preserve every export and any failed output for inspection.
"""

import argparse
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent.parent
OUT = Path(__file__).parent
LABEL = "MATERIALIZE-P7-CLAUDE-4177-20261124"
spec = importlib.util.spec_from_file_location("_p7_materialization_finish", ROOT / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = q
spec.loader.exec_module(q)
parser = argparse.ArgumentParser()
parser.add_argument("--observed-host-exit", type=int, required=True)
args = parser.parse_args()
custody = json.loads((OUT / "CUSTODY.json").read_bytes())
assert custody["label"] == LABEL and custody["state"] == "DISPATCH_RELEASED"
frozen = Path(custody["frozen"])
source = Path(custody["source"])
run = AREA / "runs" / LABEL
host = json.loads((run / "HOST_RECEIPT.json").read_bytes())
after = q.receipt.ident(frozen)
input_after = q.receipt.ident(source)
observed = {
    "format": "p7.approved-vendor-materialization-execution.v1",
    "label": LABEL,
    "head": custody["head"],
    "observed_host_process_exit": args.observed_host_exit,
    "host_status": host["status"],
    "source_unchanged": q.receipt.unchanged(custody["frozen_before"], after),
    "input_source_unchanged": q.receipt.unchanged(custody["source_before"], input_after),
    "host_terminal_container_absence": host.get("owned_containers_after") == [] and host.get("cleanup_proven") is True,
    "host_image_unchanged": host.get("image_id_after") == host.get("image_id"),
    "scope": "MATERIALIZATION_ONLY_NOT_QUALIFYING_PYTEST_OR_PHASE",
    "provider_executed": False,
    "installed": False,
    "installed_tree_measured": False,
    "production_release_accepted": False,
    "phase_accepted": False,
    "large_gzip_archived": False,
    "original_export_retained": str(run / "export"),
    "publication": host.get("publication"),
    "owned_worktree_removed": False,
    "cleanup_attempted": False,
}
assert observed["source_unchanged"] and observed["input_source_unchanged"]
assert observed["host_terminal_container_absence"] and observed["host_image_unchanged"]
assert host["image_id"] == "sha256:8115a2d27ad5d3fed6c9a045a9c211ca300af0f0626e59289692a39449a03cce"
result_path = run / "export/RESULT.json"
if q.receipt.present(result_path):
    observed["result"] = json.loads(result_path.read_bytes())
if args.observed_host_exit == 0:
    assert host["status"] == "MATERIALIZED_AND_BYTE_VERIFIED_ONLY"
    result = observed["result"]
    assert result["status"] == "MATERIALIZED_VENDOR_DATA_ONLY" and result["build_count"] == result["verification_count"] == 1
    assert result["provider_executed"] is False and result["installed"] is False
    observed["status"] = "MATERIALIZED_AND_ARCHIVING"
else:
    observed["status"] = "REFUSED_AND_ARCHIVING_FIRST_FAILURE"

staged = OUT / "archive-input"
assert not q.receipt.present(staged)
staged.mkdir()
fixed = {
    "REQUEST.json": run / "REQUEST.json",
    "HOST_RECEIPT.json": run / "HOST_RECEIPT.json",
    "CUSTODY.json": OUT / "CUSTODY.json",
    "PACKAGE.json": AREA / "PACKAGE.json",
    "SOURCE_AUDIT.json": AREA / "SOURCE_AUDIT.json",
}
for name in ("RESULT.json", "build.stdout.json", "build.stderr.log", "verify.stdout.json", "verify.stderr.log"):
    path = run / "export" / name
    if q.receipt.present(path):
        fixed[name] = path
for name, path in fixed.items():
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    assert path.stat().st_size <= 2 * 1024 * 1024
    shutil.copyfile(path, staged / name)
q.receipt.write_json(staged / "execution-before-cleanup.json", observed)
archive, archive_sha = q.archive_logs(staged, frozen, LABEL)
observed.update(archive=str(archive), archive_sha256=archive_sha, archive_bytes=archive.stat().st_size)
q.receipt.write_json(OUT / "RESULT.json", observed)

gitdir = Path(q.receipt.git(frozen, "rev-parse", "--absolute-git-dir").stdout.strip())
assert (gitdir / "locked").read_text().strip() == custody["lock_reason"]
q.receipt.git(ROOT, "worktree", "unlock", str(frozen))
observed["cleanup_attempted"] = True
try:
    q.cleanup(frozen, Path(custody["frozen_parent"]), source, custody["frozen_before"])
except BaseException as failure:
    observed.update(status="OWNED_CLEANUP_REFUSED_RETAINED", cleanup_error_type=type(failure).__name__)
    q.receipt.write_json(OUT / "RESULT.json", observed)
    raise
observed.update(owned_worktree_removed=True, status="MATERIALIZED_ARCHIVED_OWNED_CLEANUP_COMPLETE" if args.observed_host_exit == 0 else "FIRST_REFUSAL_ARCHIVED_OWNED_CLEANUP_COMPLETE")
q.receipt.write_json(OUT / "RESULT.json", observed)
custody.update(state=observed["status"], cleanup_proven=True, owned_worktree_removed=True, archive=str(archive), archive_sha256=archive_sha)
q.receipt.write_json(OUT / "CUSTODY.json", custody)
print(json.dumps({"result_path": str(OUT / "RESULT.json"), "result_sha256": hashlib.sha256((OUT / "RESULT.json").read_bytes()).hexdigest(), "result": observed}, indent=2))
