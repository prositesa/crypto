"""Prepare a two-file CACHE proposal; never import or execute product code."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "133d45fe0875ecf1bbc0aec685bcd00c6223d156"
CLAIM = "eeaabd5b5f22e186d5d42a76ddbe71d176cd1189"
PATHS = (
    "src/trader/store/repos/paper_risk.py",
    "tests/unit/store/test_publish_validates_once.py",
)


def source(path: str) -> bytes:
    return subprocess.run(
        ["git", "show", f"{BASE}:{path}"], cwd=ROOT, check=True, capture_output=True
    ).stdout


def replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


originals = {path: source(path) for path in PATHS}
assert hashlib.sha256(originals[PATHS[0]]).hexdigest() == (
    "5b818b021e6ac9190a38df88c60e79be4bc2597753d711b827af54d1e0db1eac"
)
assert hashlib.sha256(originals[PATHS[1]]).hexdigest() == (
    "9be2bd2b2ec3fc5d9572ffe3daccbb9e31c4c4252460248124f40e75f613afb7"
)
original = originals[PATHS[0]].decode()
risk = replace_once(
    original,
    "        return _paper_risk_event_encoded_pair(self)[0]\n",
    '        return canonical_bytes(self.model_dump(mode="json"))\n',
)
helper = '''def _paper_risk_event_encoded_pair(value: PaperRiskEvent) -> tuple[bytes, PaperRiskEvent]:
    """One strict DATA validation supplies both canonical bytes and their model."""
    if type(value) is not PaperRiskEvent:
        raise TypeError("PAPER_RISK_EXACT_EVENT_REQUIRED")
    checked = PaperRiskEvent.model_validate_json(value.model_dump_json(), strict=True)
    return canonical_bytes(checked.model_dump(mode="json")), checked


'''
risk = replace_once(risk, helper, "")
old_comment = '''            # VALIDATE-ONCE-AT-PUBLISH-20261122 (measured DIAG-DCOMMIT-8cda3c8d-B: this round
            # trip took 0.34-0.40 s of a decision commit's publish_pending on the router and the
            # payload's own to_bytes validated the event a fourth time inside the 0.39-0.46 s
            # audit append): the shared encoded-pair codec strictly validates
            # every field from its JSON once and returns its canonical bytes and checked model.
            # The payload is read from those bytes. The
            # durable row is still decoded with its canonical-bytes check when it is replayed.
            raw, checked = _paper_risk_event_encoded_pair(value)
'''
new_comment = '''            # Constructors validate event DATA. Encode those values without repeating their
            # validators; the physical joins below remain current for this FULL transaction.
            # Durable input is still strictly decoded and checked for canonical bytes on replay.
            raw, checked = value.to_bytes(), value
'''
risk = replace_once(risk, old_comment, new_comment)

test = originals[PATHS[1]].decode()
test = replace_once(test, "test_publish_pending_validates_the_given_event_once(",
                    "test_publish_pending_preserves_validated_bytes_through_full_and_replay(")
test = replace_once(test, "    validation_counts: list[int] = []\n", "")
spy = '''        validate = PaperRiskEvent.model_validate_json
        calls = 0

        def counted(
            _cls: type[PaperRiskEvent], /, data: str | bytes | bytearray, **kwargs: Any
        ) -> PaperRiskEvent:
            nonlocal calls
            calls += 1
            return validate(data, **kwargs)

        # Measure only the real original publication, not the later replay/codec controls.
        with pytest.MonkeyPatch.context() as counting:
            counting.setattr(PaperRiskEvent, "model_validate_json", classmethod(counted))
            publication_id = publish(
                journal,
                writer,
                value,
                cut,
                **kwargs,
            )
        validation_counts.append(calls)
'''
test = replace_once(test, spy, '''        publication_id = publish(
            journal,
            writer,
            value,
            cut,
            **kwargs,
        )
''')
test = replace_once(test, '''    # Supplement the actual publish/audit/outbox/rollback/recovery and external-input
    # oracles above; never replace them with inspection of implementation syntax.
    assert validation_counts == [1, 1]
''', "")

rows = []
for path, text in zip(PATHS, (risk, test), strict=True):
    stem = Path(path).stem
    (HERE / f"{stem}.original.py").write_bytes(originals[path])
    formatted = subprocess.run(
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--no-cache",
         "--stdin-filename", str(ROOT / path), "-"],
        cwd=ROOT, input=text.encode(), capture_output=True, check=True,
    )
    (HERE / f"{stem}.format.stderr.txt").write_bytes(formatted.stderr)
    candidate = formatted.stdout
    ast.parse(candidate)
    (HERE / f"{stem}.candidate.py").write_bytes(candidate)
    rows.append({"path": path, "original_sha256": hashlib.sha256(originals[path]).hexdigest(),
                 "candidate_sha256": hashlib.sha256(candidate).hexdigest()})

patch = "".join(
    "".join(difflib.unified_diff(
        originals[row["path"]].decode().splitlines(True),
        (HERE / f"{Path(row['path']).stem}.candidate.py").read_text().splitlines(True),
        fromfile="a/" + row["path"], tofile="b/" + row["path"],
    )) for row in rows
)
inverse = "".join(
    "".join(difflib.unified_diff(
        (HERE / f"{Path(row['path']).stem}.candidate.py").read_text().splitlines(True),
        originals[row["path"]].decode().splitlines(True),
        fromfile="a/" + row["path"], tofile="b/" + row["path"],
    )) for row in rows
)
(HERE / "candidate.patch").write_text(patch, newline="\n")
(HERE / "inverse.patch").write_text(inverse, newline="\n")
contracts = HERE / "contracts"
contracts.mkdir(exist_ok=True)
for path in (
    "src/trader/store/repos/paper.py", "src/trader/store/repos/paper_protection.py",
    "src/trader_domain/exec_journal.py", "tests/unit/store/test_e4_paper.py",
    "src/trader/store/audit_db.py", "src/trader_domain/canonical_json.py",
):
    (contracts / Path(path).name).write_bytes(source(path))
(HERE / "initial-hashes.json").write_text(json.dumps({
    "base": BASE, "claim": CLAIM, "status": "IMMUTABLE_CANDIDATE_STATIC_PENDING",
    "files": rows, "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "inverse_sha256": hashlib.sha256(inverse.encode()).hexdigest(),
}, indent=2) + "\n")
print((HERE / "initial-hashes.json").read_text())
