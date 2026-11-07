"""Bounded public upstream text collector; never imports or executes fetched data."""

import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request

Q = Path(__file__).resolve().parent
URL = "https://api.github.com/repos/hummingbot/hummingbot/commits?until=2026-10-21T00%3A00%3A00Z&per_page=1"


def fetch(url, maximum=2 * 1024 * 1024):
    request = urllib.request.Request(url, headers={"User-Agent": "CRYPTO-read-only-source-review", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=45) as response:
        data = response.read(maximum + 1)
        assert len(data) <= maximum
        return data, response.geturl(), response.status


if __name__ == "__main__":
    target = Q / "UPSTREAM_COMMIT_RESPONSE.json"
    assert not target.exists()
    raw, effective, status = fetch(URL)
    values = json.loads(raw)
    assert type(values) is list and len(values) == 1
    value = values[0]
    sha = value["sha"]
    assert len(sha) == 40 and all(char in "0123456789abcdef" for char in sha)
    target.write_bytes(raw)
    output = {
        "repository": "https://github.com/hummingbot/hummingbot",
        "commit": sha,
        "commit_url": value["html_url"],
        "committer_date": value["commit"]["committer"]["date"],
        "query": URL,
        "effective_url": effective,
        "status": status,
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "selection": "First actual public repository commit at/before retained Oct21 research cutoff; no earlier immutable source pin exists in that capability-only comparison. One stable source snapshot, no latest/best assertion or HEAD chase.",
        "execution": "Public text acquisition only; no scripts/import/install/private API/credentials/runtime",
    }
    (Q / "UPSTREAM_PIN.json").write_bytes((json.dumps(output, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(output, indent=2))
