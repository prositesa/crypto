"""Recover exact earlier reviewed WIP bytes by reversing only the finite guard edit."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
prior = json.loads((HERE / "market-source-root-statics-6fa9d7e91a3f4ec4872c51e383692931/result.json").read_bytes())
folder = HERE / "market-source-review-history" / "before-initial-bind-guard"
folder.mkdir(parents=True)
rows = []
for path in ("src/trader_domain/market_source.py", "src/trader/risk/market_source.py"):
    raw = (ROOT / path).read_bytes()
    nl = b"\r\n" if b"\r\n" in raw else b"\n"
    text = raw.decode().replace("\r\n", "\n")
    if path.startswith("src/trader_domain/"):
        for line in ("        self._revision = 0\n", "        self._active = 0\n",
                     "        self._revision += 1\n", "        self._active += 1\n",
                     "            self._active -= 1\n"):
            assert text.count(line) == 1
            text = text.replace(line, "", 1)
    else:
        added = ('        revisions = tuple((ops, ops._revision) for ops in operations)  # noqa: SLF001\n'
                 '        if any(ops._active for ops in operations):  # noqa: SLF001\n'
                 '            raise RuntimeError("a native producer is active during initial binding")\n')
        assert text.count(added) == 1
        text = text.replace(added, "", 1)
        added = ('            if (\n'
                 '                repository._root is not expected_root  # noqa: SLF001\n'
                 '                or any(ops._revision != revision or ops._active for ops, revision in revisions)  # noqa: SLF001\n'
                 '            ):\n')
        old = '            if repository._root is not expected_root or self._owner is not None:  # noqa: SLF001\n'
        assert text.count(added) == 1
        text = text.replace(added, old, 1)
    restored = text.replace("\n", nl.decode()).encode()
    digest = hashlib.sha256(restored).hexdigest()
    assert digest == prior["paths"][path], (path, digest, prior["paths"][path])
    target = folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(restored)
    rows.append({"path": path, "sha256": digest, "reconstruction_exact_prior_recorded_hash": True})
with (folder / "receipt.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump({"method": "Reverse only finite initial-bind guard edit; hash matches earlier actual statics source pins. Not an executed failure or a pre-edit snapshot claim.", "rows": rows}, stream, indent=2)
    stream.write("\n")
print(json.dumps(rows))
