"""Resolve only append-only HANDOFF conflict; verify returned native source custody."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
HEAD = "90be7e9261fa1011351e67dbfe4bec3513bd8d6a"
INCOMING = "5297da69b3cd0ef480ecb0e43ff61cdb69dc1477"
SOURCE = {
    "deploy/router/supervisor.py": "1ba605c139714d0fdfb82b714f51a2d1c2a1072a941ad679491fa0433ae1f23d",
    "tests/unit/deploy/test_supervisor_fork_cleanup.py": "5a2508f37aca35fe575cfa49e092f4914e95fc9c7106b1b59ee89764a17e692c",
}
WIP_GUARD = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-repair-v1/source-guard.json"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/kernel-return-v1"


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resolve", action="store_true")
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--head")
    args = parser.parse_args()
    if git("rev-parse", "HEAD").decode().strip() != HEAD or git("rev-parse", "MERGE_HEAD").decode().strip() != INCOMING:
        raise RuntimeError("exact ordinary merge parents required")
    handoff = W / "docs/HANDOFF.md"
    if args.resolve:
        text = handoff.read_text(encoding="utf-8")
        if text.count("<<<<<<< HEAD\n") != 1 or text.count("=======\n") != 1 or text.count(">>>>>>> " + INCOMING + "\n") != 1:
            raise RuntimeError("exact one append-only HF conflict required")
        text = text.replace("<<<<<<< HEAD\n", "").replace("=======\n", "").replace(">>>>>>> " + INCOMING + "\n", "")
        line = "- **P6-KERNEL-CUSTODY-RETURNED-JOIN-20261124:** ordinary merge returned5297 preserves exact Kernel1ba605/test5a250 and original cleanup2 source review08bdd55d, Linux4PASS0.14s archive7a6a58ef/6CRC; baseline2RED1PASSabc9 retained. Root released entire Kernel and new cleanup test to Source16 owner; both source/docs histories retained. Current Rootmodule397 Linux19/archive98d held, IMAGE/build4 WIP byte-held outside merge; contextual watch/FD7 hooks and final true Kernel/IMAGE/relay pins follow on this branch. Real process-local spawn_cleanup_unconfirmed fd/child debt never retried or cleared; all production/native/default/whole acceptance remains OPEN.\n\n"
        text = text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + line, 1)
        handoff.write_text(text, encoding="utf-8", newline="")
        print("both HANDOFF histories preserved; exact ordinary merge ready for guarded commit")
        return
    if args.repo is None or args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact owned merge commit context required")
    guard = json.loads(WIP_GUARD.read_bytes())
    for path, digest in {**guard["source"], **guard["held_uncommitted_wip"], **SOURCE}.items():
        if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("held/returned source byte changed: " + path)
    for path in SOURCE:
        if git("show", ":" + path) != git("show", INCOMING + ":" + path):
            raise RuntimeError("index must retain exact reviewed returned source")
    allowed = set(guard["held_uncommitted_wip"]) | set(SOURCE) | {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if changed != allowed or git("ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("only returned source/docs + four exact WIP allowed")
    if any(marker in handoff.read_text(encoding="utf-8") for marker in ("<<<<<<<", ">>>>>>>")):
        raise RuntimeError("preserve/resolve actual conflict")
    O.mkdir(exist_ok=True)
    (O / "merge-proof.json").write_text(json.dumps({"ours": HEAD, "incoming": INCOMING,
        "source": SOURCE, "review_sha256": "08bdd55da2f9bf4f468c4ef97329276ac966287e1a0a40fea35c37b390bcd6bc",
        "kernel_four_PASS_archive_sha256": "7a6a58ef003689fd5306aea11cb1ba34cb8d65ab641add0319f81e20f5313bca",
        "held_uncommitted_wip": guard["held_uncommitted_wip"], "original_source2_held": guard["source"],
        "coherent_final_pins": "PENDING_AFTER_CONTEXTUAL_HOOKS", "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print("exact returned source2/index, original2 and four WIP bytes held; ordinary merge proof GREEN")


if __name__ == "__main__":
    main()
