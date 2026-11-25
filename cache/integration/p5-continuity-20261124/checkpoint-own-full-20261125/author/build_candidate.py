"""CACHE-only reuse of an owned FULL's already checked historical origin."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "59a039a5976ee72dd6b93c0a6d474bbe8cbb4f99"
PAPER = "src/trader/store/repos/paper.py"
PROTECTION = "src/trader/store/repos/paper_protection.py"


def source(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{PIN}:{path}"], cwd=ROOT)


def edit(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old[:140]
    return text.replace(old, new)


paper = source(PAPER).decode()
paper = edit(paper, "    cut: PaperFinancialCut | None = None\n", "    cut: PaperFinancialCut | None = None\n    checkpoint: tuple[_Trust, int, int, paper_protection.PaperProtectionOrigin] | None = None\n")
methods = '''    def _remember_checkpoint(
        self, event: OutboxEvent, origin: paper_protection.PaperProtectionOrigin, trust: _Trust
    ) -> None:
        """Plain own-commit DATA, retained only through its post-FULL sync."""
        self._known[event.event_id] = _Known(
            canonical_json(event.payload),
            checkpoint=(trust, event.sequence, event.audit_sequence, origin),
        )

    def _known_checkpoint_origin(
        self,
        writer: WriterConnection,
        event: OutboxEvent,
        payload: object,
        current: PaperRiskPublication,
    ) -> paper_protection.PaperProtectionOrigin | None:
        known = self._known.get(event.event_id)
        if known is None or known.checkpoint is None:
            return None
        trust, sequence, audit_sequence, origin = known.checkpoint
        if (
            trust.writer() is not writer
            or (sequence, audit_sequence) != (event.sequence, event.audit_sequence)
            or known.text != canonical_json(payload)
            or self._risk is None
            or current is not self._risk._publication
            or self._risk._risk_graph is None
            or current.event_id != origin.current_publication_id
            or self._fingerprint(writer) != trust.fingerprint
        ):
            return None
        return origin

'''
paper = edit(paper, "    def _reset(self) -> None:\n", methods + "    def _reset(self) -> None:\n")

protection = source(PROTECTION).decode()
protection = edit(protection, '''def check_checkpoint(
    paper: PaperRepository, writer: WriterConnection, payload: object
) -> PaperProtectionOrigin:
''', '''def check_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    payload: object,
    *,
    checkpoint: OutboxEvent | None = None,
) -> PaperProtectionOrigin:
''')
old_origin = '''    origin = _protection_origin_at(
        paper,
        writer,
        payload["primary_publication_id"],
        payload["event_ordinal"],
        current,
        at_sequence=journal._event(writer, payload["source_publication_id"]).sequence,
        source_publication_id=payload["source_publication_id"],
    )
'''
new_origin = '''    origin = (
        None
        if checkpoint is None
        else paper._known_checkpoint_origin(writer, checkpoint, payload, current)
    )
    if origin is None:
''' + "".join("    " + line for line in old_origin.splitlines(keepends=True))
protection = edit(protection, old_origin, new_origin)
protection = edit(protection, "    check_checkpoint(paper, writer, checkpoint.payload)\n", "    check_checkpoint(paper, writer, checkpoint.payload, checkpoint=checkpoint)\n")
protection = edit(protection, "    check_checkpoint(paper, writer, event.payload)\n", "    check_checkpoint(paper, writer, event.payload, checkpoint=event)\n")
start = protection.index("    still_trusted = paper._trust is trusted\n", protection.index("def publish_checkpoint("))
end = protection.index("    # Actual caller joins the original return", start)
post_full = protection[start:end]
assert post_full.count("            paper._trust = replace(trusted, fingerprint=after)\n") == 1
post_full = post_full.replace(
    "            paper._trust = replace(trusted, fingerprint=after)\n",
    "            paper._trust = replace(trusted, fingerprint=after)\n            paper._remember_checkpoint(checkpoint, origin, paper._trust)\n",
)
protection = protection[:start] + "    try:\n" + "".join("    " + line for line in post_full.splitlines(keepends=True)) + '''    finally:
        # Replay/reset may have consumed it already; never retain across jobs.
        paper._known.pop(checkpoint_id, None)
''' + protection[end:]

patch, inverse, proof = [], [], {}
for path, text in ((PAPER, paper), (PROTECTION, protection)):
    original = source(path)
    candidate = text.encode()
    ast.parse(candidate)
    name = Path(path).stem
    (HERE/f"{name}.original.py").write_bytes(original)
    (HERE/f"{name}.candidate.py").write_bytes(candidate)
    patch.append("".join(difflib.unified_diff(original.decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    inverse.append("".join(difflib.unified_diff(text.splitlines(keepends=True), original.decode().splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    proof[path] = {"original_sha256": hashlib.sha256(original).hexdigest(), "candidate_sha256": hashlib.sha256(candidate).hexdigest()}
(HERE/"checkpoint-own-full.patch").write_text("".join(patch))
(HERE/"checkpoint-own-full.inverse.patch").write_text("".join(inverse))
(HERE/"candidate-proof.json").write_text(json.dumps({"status": "CACHE_WIP", "pin": PIN, "files": proof}, indent=2)+"\n")
print(json.dumps(proof, indent=2))
