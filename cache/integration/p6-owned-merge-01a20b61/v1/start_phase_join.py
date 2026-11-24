"""Create only the explicitly claimed development carrier; no source merge yet."""

from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
BRANCH = "codex/p6-phase-join-01a20b61"
BASE = "f1302c750eadb61314fa07a046165ceaac1642cb"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, timeout=60).stdout


if REPO.exists() or git(CANON, "branch", "--list", BRANCH).strip():
    raise RuntimeError("Preserve existing carrier path/ref")
if REPO.resolve().parent != (CANON / ".claude/worktrees").resolve():
    raise RuntimeError("Unexpected explicit carrier parent")
if git(CANON, "cat-file", "-t", BASE).decode().strip() != "commit":
    raise RuntimeError("Missing exact delivered producer source")
git(CANON, "worktree", "add", "-b", BRANCH, str(REPO), BASE)
if git(REPO, "status", "--porcelain") or git(REPO, "rev-parse", "HEAD").decode().strip() != BASE:
    raise RuntimeError("New carrier is not exact clean delivered base")
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
source = before.decode()
title = "# HANDOFF: current work\n\n"
if source.count(title) != 1:
    raise RuntimeError("Expected producer carrier HANDOFF title")
claim = "- **P6-ACTUAL-COMPONENT-JOIN-01a20b61 / 20261124:** READ Root main8d881c50b7 bounded claim/normal-sync-before-source. Codex01a20b61 / helper p6_owned_merge_prepare / win-naji owns new codex/p6-phase-join-01a20b61 at .claude/worktrees/p6-phase-join-01a20b61, exact producer f1302c750eadb61314fa07a046165ceaac1642cb. Ordinary merge CANARYb7f996ed01 then VERSION6680ffb9fb then owned PORTAL3820549950 (exact delivered CSS successor). No source branch overwrite. Reuse reviewed CACHE4 resolutions only after current real merge stages/virtual-base comparison; owned scope is brain_current_status.py/brain_status_current.py/scope_portal.py/test_core.py plus preserving both sides' docs and optional exact owned page-budget2 from7199. Any conflict outside that scope remains preserved for Root; shared tripwire union requires current P5 guard proof, never whole-side choice. Core server.py public r3 and bootstrap display_rest argument remain P5 HELD and unchanged. No financial/private/P5 source change is claimed; capture current source/blob holds at each boundary. Static/pre-gate only, no duplicate Docker/native/knownEAB B421/A434 replay, no accepted final P5/6 train. Current native capacity3 is one per dedicated phase target P5test3/P6test/P7test2; not used here. All phase exits/full coherent gates/native/default/image/review/mutations/final train/release/deploy remain OPEN.\n\n"
if "P6-ACTUAL-COMPONENT-JOIN-01a20b61" in source:
    raise RuntimeError("Preserve existing branch claim")
if path.read_bytes() != before:
    raise RuntimeError("Concurrent HANDOFF write")
path.write_bytes(source.replace(title, title + claim, 1).encode())
print(str(REPO))
