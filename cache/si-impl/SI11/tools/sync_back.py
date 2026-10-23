"""Copy the overlay's copies of the candidate files back into the candidate tree (after ruff
format or an edit made in the overlay), and print what changed.

    C:/Python314/python.exe -I sync_back.py <overlay> <candidate>
"""

import hashlib
import json
import sys
from pathlib import Path


def main() -> int:
    overlay, candidate = (Path(arg).resolve() for arg in sys.argv[1:3])
    record_path = overlay.parent / f"{overlay.name}.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    changed = []
    for relative in record["files"]:
        data = (overlay / relative).read_bytes()
        target = candidate / relative
        if target.read_bytes() != data:
            target.write_bytes(data)
            changed.append(relative)
        record["files"][relative]["sha256"] = hashlib.sha256(data).hexdigest()
    record_path.write_text(json.dumps(record, indent=1), encoding="utf-8")
    print(json.dumps({"synced": changed}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
