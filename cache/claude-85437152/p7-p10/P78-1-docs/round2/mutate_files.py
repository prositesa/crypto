"""File mutations for P78-1-docs round 2, on a scratch COPY only, restored byte-exact.

Usage: python mutate_files.py <copy_root> <tmp> <basetemp_prefix> <out_dir>

Each mutant of the test module's MUTANTS table (plus the reviewer's two controls) is written into
the copy's document; then ONLY the document checks run
(``-k "not finds_a_changed_document"``: the in-memory self-checks would fail by construction once
their anchor text is gone, which is no kill). KILLED = pytest exit != 0. The file is restored and
its sha256 compared with the original.
"""

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

VENV_PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SHIM = (
    r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache"
    r"\claude-85437152\mut\P4-23\shim"
)
TEST = "tests/unit/brain/test_provider_doc_alignment.py"
CONTROLS = (
    (
        "MP6-control",
        "AI_PROVIDERS.md",
        "- Current state: `agy_cli` is a real provider.",
        "- Current state: `agy_cli` is a real provider (DeepSeek note).",
        "(control: removed provider name, owned by test_catalog)",
    ),
    (
        "MG1-control",
        "GLOSSARY.md",
        "| `agy_cli` | gemini (`GeminiProvider`) | Antigravity CLI, Google-account login |",
        "| `agy_cli` | google (`GeminiProvider`) | Antigravity CLI, Google-account login |",
        "(control: GL 2.5 family cell, owned by test_catalog)",
    ),
)


def run(root: Path, tmp: Path, basetemp: Path, log: Path) -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{root / 'src'};{root};{SHIM}"
    env["TEMP"] = str(tmp)
    env["TMP"] = str(tmp)
    env.pop("PYTHONSTARTUP", None)
    args = [
        VENV_PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={basetemp}", "-rf",
        "-k", "not finds_a_changed_document", TEST,
    ]
    with log.open("w", encoding="utf-8") as out:
        return subprocess.run(args, cwd=root, env=env, stdout=out, stderr=subprocess.STDOUT).returncode


def main() -> None:
    root, tmp, basetemp, out = (
        Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]),
    )
    sys.path[:0] = [str(root / "src"), str(root)]
    from tests.unit.brain.test_provider_doc_alignment import MUTANTS  # noqa: PLC0415

    out.mkdir(parents=True, exist_ok=True)
    table = [(m.name, m.document, m.old, m.new, m.check) for m in MUTANTS] + list(CONTROLS)
    rows = ["| Mutant | Document | Expected check | Verdict | Summary | Failed tests | Restored |",
            "|---|---|---|---|---|---|---|"]
    for name, document, old, new, check in table:
        path = root / "docs" / document
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        assert text.count(old) == 1, name
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        log = out / f"{name}.log"
        try:
            code = run(root, tmp, Path(f"{basetemp}-{name}"), log)
        finally:
            path.write_bytes(original)
        restored = hashlib.sha256(path.read_bytes()).hexdigest() == digest
        body = log.read_text(encoding="utf-8", errors="replace")
        failed = sorted({hit for hit in re.findall(r"FAILED \S+::(\S+?)(?: - |\s|$)", body)})
        summary = next((line for line in reversed(body.splitlines()) if line.strip()), "")
        verdict = "KILLED" if code != 0 else "SURVIVED"
        row = (
            f"| {name} | {document} | {check} | {verdict} (exit {code}) | {summary} | "
            f"{', '.join(failed)} | {restored} |"
        )
        print(row, flush=True)
        rows.append(row)
    (out / "mutation-table-round2.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
