"""Cache-only pure defaults export generation; no actual tree writes or tests."""
import difflib
import hashlib
import json
import sys
import tomllib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/p4-impl/R11/resume-20261019/defaults-export-email-provenance-repair-v1"
EXPECTED = ("notify.telegram.enabled", "notify.email.enabled", "notify.offpc.accepted")
SOURCE_PATHS = (
    "config/README.md", "config/settings/defaults.export.toml",
    "src/trader/__init__.py", "src/trader/config/__init__.py",
    "src/trader/config/export.py", "src/trader/config/keys.py",
    "src/trader/config/registry.py", "src/trader/config/bootstrap.py",
    "src/trader/config/settings.py", "src/trader/config/consistency.py",
    "src/trader/config/rows.py", "src/trader/config/errors.py",
    "src/trader/config/posture.py", "src/trader/config/secret_scan.py",
    "src/trader/config/vocab.py", "tests/unit/config/test_export_and_scan.py",
)

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def exclusive(name: str, data: bytes) -> dict[str, object]:
    target = OUT / name
    with target.open("xb") as stream:
        stream.write(data)
    return {"path": target.relative_to(ROOT).as_posix(), "bytes": len(data), "sha256": sha(data)}


before = {name: (ROOT / name).read_bytes() for name in SOURCE_PATHS}
sys.path.insert(0, str(ROOT / "src"))
from trader.config.export import render_defaults_toml
from trader.config.keys import default_registry
from trader.config.registry import DefaultKind
import trader.config.export as export_module
import trader.config.keys as key_module

assert Path(export_module.__file__).resolve() == (ROOT / "src/trader/config/export.py").resolve()
assert Path(key_module.__file__).resolve() == (ROOT / "src/trader/config/keys.py").resolve()
registry = default_registry()
old = before["config/settings/defaults.export.toml"]
new = render_defaults_toml(registry).encode("utf-8")
old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
assert len(old_lines) == len(new_lines)
changes = []
for index, (left, right) in enumerate(zip(old_lines, new_lines, strict=True), 1):
    if left == right:
        continue
    assert left.startswith(b"# ") and right.startswith(b"# ")
    changes.append({"line": index, "before": left.decode().rstrip("\n"), "after": right.decode().rstrip("\n")})
assert len(changes) == 3, changes
assert tuple(row["after"].split(":", 1)[0][2:] for row in changes) == EXPECTED
old_noncomments = b"".join(line for line in old_lines if not line.lstrip().startswith(b"#"))
new_noncomments = b"".join(line for line in new_lines if not line.lstrip().startswith(b"#"))
assert old_noncomments == new_noncomments
old_doc, new_doc = tomllib.loads(old.decode()), tomllib.loads(new.decode())

def shape(value: object) -> object:
    if isinstance(value, dict):
        return {"type": "dict", "entries": [[key, shape(item)] for key, item in value.items()]}
    if isinstance(value, list):
        return {"type": "list", "entries": [shape(item) for item in value]}
    return {"type": type(value).__name__, "value": value}

assert old_doc == new_doc
assert shape(old_doc) == shape(new_doc)
assert set(new_doc) == {"config"}
expected_values = {key.name for key in registry.keys if key.default.kind is DefaultKind.VALUE}
assert set(new_doc["config"]) == expected_values
assert old.isascii() and new.isascii() and b"\r" not in old and b"\r" not in new
assert old.endswith(b"\n") and new.endswith(b"\n")
for name in EXPECTED:
    assert type(old_doc["config"][name]) is bool
    assert old_doc["config"][name] is False and new_doc["config"][name] is False
source_after = {name: (ROOT / name).read_bytes() for name in SOURCE_PATHS}
assert before == source_after
patch = "".join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile="a/config/settings/defaults.export.toml", tofile="b/config/settings/defaults.export.toml")).encode()
outputs = {
    "preimage": exclusive("defaults.export.before.toml", old),
    "candidate": exclusive("defaults.export.candidate.toml", new),
    "patch": exclusive("defaults.export.patch", patch),
}
changed_keys = []
for name in EXPECTED:
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    changed_keys.append({"key": name, "keyClass": key.cls.value, "aiReach": rule.ai_reach.value, "source": key.source, "value": False, "parsedType": "bool"})
receipt = {
    "schema": "defaults-export-email-provenance-cache-repair-v1",
    "utc": datetime.now(timezone.utc).isoformat(),
    "status": "CACHE_CANDIDATE_GENERATED_EXACT_THREE_COMMENT_DELTA_NO_ACTUAL_APPLY_OR_TEST",
    "canonicalTarget": "config/settings/defaults.export.toml",
    "canonicalMechanism": "python -m trader.config.export [PATH] (config/README.md); actual render_defaults_toml(registry) called here with cache-only exclusive writes",
    "generator": {"path": str(Path(__file__).relative_to(ROOT)).replace("\\", "/"), "sha256": sha(Path(__file__).read_bytes())},
    "inputs": [{"path": name, "bytes": len(data), "sha256": sha(data)} for name, data in before.items()],
    "origins": {"export": str(export_module.__file__), "keys": str(key_module.__file__)},
    "sourceBeforeAfterExact": True,
    "outputs": outputs,
    "changes": changes,
    "changedMetadata": changed_keys,
    "preservation": {
        "onlyCommentLinesChanged": 3,
        "lineCountBefore": len(old_lines), "lineCountAfter": len(new_lines),
        "nonCommentBytesExact": True, "nonCommentSha256": sha(old_noncomments),
        "parsedTomlValueEquality": True, "recursiveNativeTypeAndShapeEquality": True,
        "singleConfigTable": True, "valueKeysMatchActualRegistry": True,
        "defaultValueCount": len(new_doc["config"]),
        "topLevelValueTypes": dict(Counter(type(item).__name__ for item in new_doc["config"].values())),
        "typedParsedDocumentSha256": sha(json.dumps(shape(new_doc), ensure_ascii=True, separators=(",", ":")).encode()),
        "asciiLfFinalNewline": True,
        "sourceCodeOrRegistryValuesChanged": False,
    },
    "scope": {"actualTrackedWrites": 0, "testsRun": 0, "networkVaultSecretReads": 0, "gitSyncRouterActions": 0, "authorizedPureProductImport": "trader.config.export/default_registry only; no main/write_defaults_example invoked"},
    "expectedFocusedCheckAfterClaimAndApply": "C:/Python314/python.exe -I scripts/linux_gate.py pytest --label USER-RISK-DISSENT --leg B -- -q tests/unit/config/test_export_and_scan.py",
    "limits": ["This is pure export generation and byte/TOML structural proof, not pytest or full-gate acceptance.", "Full gate run0006 remains RED; this candidate addresses only the two derived-example drift failures and leaves the other new failures to root."],
}
receipt_bytes = (json.dumps(receipt, indent=2, ensure_ascii=True) + "\n").encode()
written = exclusive("receipt.json", receipt_bytes)
print(json.dumps({"status": receipt["status"], "receipt": written, "candidate": outputs["candidate"], "changes": len(changes), "valueCount": len(new_doc["config"])}))
