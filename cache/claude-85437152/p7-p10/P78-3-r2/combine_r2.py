"""P78-3 r2: combine the mutation runs into mutations.json with one verdict per (id, runner).

usage: combine_r2.py <evidence dir>
Later runs of the same id and runner (the final head) replace earlier ones; every entry keeps
the head it ran on. SC-order alone is EQUIVALENT in r2 (proof in its note).
"""

import json
import sys
from pathlib import Path

E = Path(sys.argv[1])
RUNS = [
    ("r1-engineer-windows.json", "copy-head.txt"),
    ("r2-windows.json", "copy-head.txt"),
    ("r2-windows-head2.json", "copy2-head.txt"),
    ("r2-extra-windows.json", "copy2-head.txt"),
    ("r2-linux.json", "copy2-head.txt"),
    ("r2-extra-linux.json", "copy2-head.txt"),
]
EQUIVALENT = {
    "SC-order-equivalent": (
        "r2 reads no status text when the version is refused, so status_refusal is None whenever "
        "version_refusal is set; both precedence orders give the same reason on every input. "
        "The precedence is pinned through SC-order-and-read (read the status AND let its reason "
        "win), which is KILLED."
    ),
    "F3@win": "its killer (SIG_IGN survives TERM) needs POSIX signals: run on Linux, see F3@linux",
}


def main() -> None:
    table: dict[str, dict[str, object]] = {}
    for name, head_file in RUNS:
        path = E / name
        if not path.exists():
            continue
        head = (E / head_file).read_text(encoding="ascii").strip()
        for ident, row in json.loads(path.read_text(encoding="utf-8")).items():
            runner = row.get("runner", "win")
            key = f"{ident}@{runner}"
            entry = {**row, "head": head, "source": name}
            note = EQUIVALENT.get(ident.replace("SC-order", "SC-order-equivalent", 1)
                                  if ident == "SC-order" else ident) or EQUIVALENT.get(key)
            if note is not None:
                entry["note"] = note
                if ident in {"SC-order", "SC-order-equivalent"} and row["status"] == "SURVIVED":
                    entry["status"] = "EQUIVALENT"
                if key == "F3@win" and row["status"] == "SURVIVED":
                    entry["status"] = "LINUX_ONLY"
            table[key] = entry
    counts: dict[str, int] = {}
    for entry in table.values():
        counts[str(entry["status"])] = counts.get(str(entry["status"]), 0) + 1
    body = {"counts": counts, "mutants": table}
    (E / "mutations.json").write_bytes(
        json.dumps(body, indent=1, ensure_ascii=False).encode("utf-8")
    )
    print(json.dumps(counts))
    for key, entry in sorted(table.items()):
        if entry["status"] != "KILLED":
            print(key, entry["status"], entry.get("summary"))


if __name__ == "__main__":
    main()
