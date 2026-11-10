from pathlib import Path
import datetime
import json
import os
import stat
import time

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).parent
LOCK = ROOT / ".git/sync-state/lock"


def observed():
    try:
        before = LOCK.lstat()
    except FileNotFoundError:
        return {"state": "ABSENT"}
    try:
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or getattr(before, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or before.st_size > 65536):
            return {"state": "UNKNOWN"}
        with LOCK.open("rb") as stream:
            current = os.fstat(stream.fileno())
            if (current.st_dev, current.st_ino) != (before.st_dev, before.st_ino):
                return {"state": "UNKNOWN"}
            body = stream.read(65537)
            after = os.fstat(stream.fileno())
        named = LOCK.lstat()
        signature = lambda row: (row.st_dev, row.st_ino, row.st_size,
                                 row.st_mtime_ns, row.st_ctime_ns)
        if len(body) > 65536 or signature(before) != signature(after) or signature(after) != signature(named):
            return {"state": "UNKNOWN"}
        value = json.loads(body)
        owner = value.get("pid") if type(value) is dict else None
        if type(owner) is not int or owner <= 0:
            return {"state": "UNKNOWN"}
        return {"state": "PRESENT", "owner_pid": owner, "mtime_ns": after.st_mtime_ns}
    except (OSError, ValueError, UnicodeError):
        return {"state": "UNKNOWN"}


def main():
    intent = json.loads((HERE / "WAITER_INTENT.json").read_bytes())
    baseline = intent["baseline"]
    deadline = time.monotonic() + 900.0
    polls = unknown = 0
    event = None
    while True:
        current = observed()
        polls += 1
        if current["state"] == "ABSENT":
            event = {"event": "LOCK_ABSENT_OBSERVED", "observed": current}
        elif current["state"] == "PRESENT" and (
            current["owner_pid"] != baseline["owner_pid"]
            or current["mtime_ns"] != baseline["mtime_ns"]
        ):
            event = {"event": "LOCK_OWNER_OR_MTIME_CHANGE_OBSERVED", "observed": current}
        elif current["state"] == "UNKNOWN":
            unknown += 1
        if event is not None:
            event["utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            event["baseline"] = baseline
            event["permission"] = "DATA_ONLY_WAIT_FRESH_ROOT_ACK_NO_AUTO_DEPLOY"
            print(json.dumps(event, separators=(",", ":")), flush=True)
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(5.0, remaining))
    result = {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "status": "OBSERVED_CHANGE_WAIT_ROOT_ACK" if event else "EXPIRED_NO_CHANGE_HOLD",
              "event": event, "polls": polls, "unknown_reads": unknown,
              "interval_seconds": 5, "maximum_seconds": 900,
              "network_process_actions_deploys": "NONE"}
    with (HERE / "WAITER_RESULT.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
