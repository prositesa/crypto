"""Pinned primary public source DATA only; fetched files are never imported/run."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request

Q = Path(__file__).resolve().parent
PIN = json.loads((Q / "UPSTREAM_PIN.json").read_text(encoding="utf-8"))["commit"]
PATHS = (
    "LICENSE", "NOTICE", "pyproject.toml", "environment.yml", "setup.py", "hummingbot/VERSION",
    "hummingbot/connector/client_order_tracker.py",
    "hummingbot/core/data_type/in_flight_order.py",
    "hummingbot/connector/exchange_py_base.py",
    "hummingbot/core/api_throttler/async_throttler.py",
    "hummingbot/core/api_throttler/async_throttler_base.py",
    "hummingbot/core/api_throttler/async_request_context.py",
    "hummingbot/core/api_throttler/data_types.py",
    "hummingbot/connector/trading_rule.py",
    "hummingbot/core/data_type/trade_fee.py",
    "test/hummingbot/connector/test_client_order_tracker.py",
    "test/hummingbot/core/data_type/test_in_flight_order.py",
    "test/hummingbot/core/api_throttler/test_async_throttler.py",
)


def acquire(path):
    target = Q / "primary" / path
    assert not target.exists(), path
    url = f"https://raw.githubusercontent.com/hummingbot/hummingbot/{PIN}/{path}"
    request = urllib.request.Request(url, headers={"User-Agent": "CRYPTO-read-only-source-review"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = response.read(2 * 1024 * 1024 + 1)
            assert len(data) <= 2 * 1024 * 1024
            data.decode("utf-8")
            return path, data, {"path": path, "url": url, "effective_url": response.geturl(), "http_status": response.status, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        return path, None, {"path": path, "url": url, "http_status": error.code, "disposition": "ABSENT_AT_PINNED_PATH_NOT_A_GLOBAL_NOTICE_OR_LICENSE_CLEARANCE"}


if __name__ == "__main__":
    manifest = Q / "PRIMARY_MANIFEST_STAGE1.json"
    assert not manifest.exists()
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(acquire, PATHS))
    for path, data, _ in results:
        if data is not None:
            target = Q / "primary" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            assert not target.exists()
            target.write_bytes(data)
    output = {"repository": "hummingbot/hummingbot", "commit": PIN, "kind": "BOUNDED_PRIMARY_PUBLIC_TEXT_ONLY", "files": [record for _, _, record in results], "executed_or_imported_foreign_code": False, "dependency_or_product_install": False}
    manifest.write_bytes((json.dumps(output, indent=2) + "\n").encode("utf-8"))
    for _, _, record in results:
        print(record["http_status"], record["path"], record.get("bytes", 0))
    print("MANIFEST", hashlib.sha256(manifest.read_bytes()).hexdigest(), flush=True)
