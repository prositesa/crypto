"""Bind frozen administrative source proposals and Root-reported prefix result."""

import hashlib
import json
from pathlib import Path

D = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
prefix = json.loads((D / "PREFIX-FIRST-CENSUS.json").read_text())
source = json.loads((D / "static-source-r2/report.json").read_text())
proof = json.loads((D / "SOURCE-SCOPE-PROOF.json").read_text())
assert sha(D / "prefix_admin.py") == prefix["host_sha256"]
assert sha(D / "prefix_native.py") == prefix["native_sha256"]
assert sha(D / "source_admin.py") == source["host_sha256"] == proof["host_sha256"]
assert sha(D / "source_native_rendered.py") == source["native_sha256"] == proof["native_sha256"]
(D / "LESSON.txt").write_text(
    "Actual e996 H3 remained INFRA because its failed cleanup rejected four genuine vault aliases "
    "whose two inode groups each had2links, all names internal to the actual born /run/trader-sbox "
    "prefix. Administrative disposal is a separate resource action, never a passing test, CLEAN "
    "fabrication or general product nlink waiver. Root first observes exact full metadata under "
    "fresh actual EXNB, dead original owner/group, original UID absence and restored DATA. A Root "
    "ACK binds the current complete census and source; fresh same acquisition/recheck precedes "
    "unlink. Literal hardlink groups retain inode FDs and spend only confirmed links; actual new "
    "ctime is read, not guessed. Failed2s partials retain their progress/marker and need a real "
    "fresh subset and NEW RootACK. After exact prefix absence, current source namespace uses "
    "the original96675 closed source protocol with actual e996 courier bindings, original modes, "
    "Root-only entries, all8prefixes freshly absent, original read-only DATA proof and markerLAST. "
    "No chown/chmod/UID kills/DATA writes/RouterOS/production effect. Original f99 archive and "
    "failed-case status remain untouched. Author made no target call.\n", encoding="utf-8")
manifest = {
    "status": "ADMIN_PROPOSALS_FROZEN_AUTHOR_NO_TARGET_CALLS",
    "scope": "Only failed e996 owned prefix21:17828927 then source namespace21:27792857; original case forever FAILED_INFRA/no native or phase acceptance",
    "prefix": {"host": str(D / "prefix_admin.py"), "host_sha256": prefix["host_sha256"], "native": str(D / "prefix_native.py"), "native_sha256": prefix["native_sha256"], "source_static": "static-prefix-r2/report.json", "actual_result": "Root reported actual census0 entries16/42bb0f6c33f5642d5a80368136842ecee445e0bf4dedc3dd9036de2db5d3556c then exact fresh EXNB+RootACK delete0 all16+prefixrmdir. No more prefix calls needed.", "evidence": str(D / "prefix-census-r1")},
    "source_namespace": {"host": str(D / "source_admin.py"), "host_sha256": source["host_sha256"], "rendered_native": str(D / "source_native_rendered.py"), "native_sha256": source["native_sha256"], "source_static": "static-source-r2/report.json", "primitive_proof": "SOURCE-SCOPE-PROOF.json", "primitive_proof_sha256": sha(D / "SOURCE-SCOPE-PROOF.json"), "first_root_census_argv": ["C:/Python314/python.exe", "-I", str(D / "source_admin.py"), "census"], "native_bytes": source["native_bytes"], "remote_command_bytes": source["remote_command_bytes"], "sample_windows_utf16_including_NUL": source["sample_windows_utf16_including_NUL"], "execution": "NOT_INVOKED_BY_AUTHOR_ROOT_OWNS_REVIEW_CENSUS_ACK_DELETE", "ROOT_ACK": "New actual Source full census required; prefix/oldA390 ACK cannot authorize Source deletion"},
    "binding": {"archived_binding": str(D / "archived-binding.json"), "binding_sha256": sha(D / "archived-binding.json"), "archived_role_manifest": str(D / "archived-role-payload.json"), "role_manifest_sha256": sha(D / "archived-role-payload.json"), "original_canonical_archive": "f99ef89d888195b9b63a7bc8bb9628b20a58449f6b3cf04c481751ab5c266413/68members retained by Root", "old_source_only_protocol_sha256": prefix["original_protocol_sha256"]},
    "preserved": ["original2s once/actualEXNB/no record writes or breaking locks", "deadowner19408/start42383809, physical boot+namespace, UID1000/1001/1010/1012 absence", "original DATA prove_restored read API, exact DATA inode/mode/UID and no xattrs", "all8fixed prefixes freshly absent for Source-only", "actual source/payload image/courier hashes, sizes and extractor mode contracts", "complete fresh RootACK census before effects, original source markerLAST", "failed partials preserve actual progress and require new surviving-subset census/ACK"],
    "prohibited_effects": ["product Gate/SI9 source edits", "generic nlink relaxation", "RouterOS", "production", "DATA mutation", "chmod/chown", "UID signals/kills", "fake original CLEAN/native pass"],
    "source_or_target_effects_by_author": False,
    "lesson": str(D / "LESSON.txt")
}
(D / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"manifest": str(D / "manifest.json"), "manifest_sha256": sha(D / "manifest.json"), "source_host_sha256": source["host_sha256"], "source_native_sha256": source["native_sha256"], "author_target_calls": False}))
