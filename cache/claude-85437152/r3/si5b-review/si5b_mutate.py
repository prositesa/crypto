"""SI5-b review mutants: apply one, run its tests on Linux leg B, restore byte-exact."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_e896ab1d-cf7-5")
LOG = Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\r3\si5b-review")
G = "src/trader_safebox/gate/"
T = "tests/safebox/gate/"

MUTANTS = [
    ("M01 http: reused connection (single-use check removed)", G + "http.py",
     '            if self._carried:\n                raise ConnectionUsedError("single-use connection")\n            self._carried = True',
     "            self._carried = True", [T + "test_http.py"]),
    ("M02 http: request for another host written", G + "http.py",
     "            type(signed) is not SignedRequest\n            or signed.host != self._host\n",
     "            type(signed) is not SignedRequest\n", [T + "test_http.py"]),
    ("M03 http: response cap removed", G + "http.py",
     "        if len(body) > body_cap:\n            return Undelivered(FaultPhase.READ)\n", "",
     [T + "test_http.py"]),
    ("M04 http: peer-closed connection not stale", G + "http.py",
     "            return False\n        return True\n\n    def close", "            return False\n        return False\n\n    def close",
     [T + "test_http.py", T + "test_senders.py"]),
    ("M05 http: non-loopback rehearsal origin accepted", G + "http.py",
     "            or not loopback\n", "", [T + "test_http.py"]),
    ("M06 senders: entry takes the PROTECT spare", G + "senders.py",
     "if protect else (SpareKind.GENERAL,)", "if protect else (SpareKind.GENERAL, SpareKind.PROTECT)",
     [T + "test_senders.py"]),
    ("M07 senders: replacement spare not started at take", G + "senders.py",
     "            self._refill(host, kind)  # the replacement handshake starts now, not after the write\n", "",
     [T + "test_senders.py"]),
    ("M08 senders: PROTECT reservation ignored (general cap)", G + "senders.py",
     "        if self._busy_general < self._general_cap:\n", "        if True:\n", [T + "test_senders.py"]),
    ("M09 senders: per-host cap not applied to PROTECT", G + "senders.py",
     "        for job in self._protect:\n            if self._host_busy.get(job.host, 0) < self._per_host:",
     "        for job in self._protect:\n            if True:", [T + "test_senders.py"]),
    ("M10 senders: a single sender thread", G + "senders.py",
     "            for index in range(threads)\n", "            for index in range(1)\n", [T + "test_senders.py"]),
    ("M11 senders: retry on a WRITE/READ fault", G + "senders.py",
     "        return connection.exchange(signed, timeout_s=self._timeout, body_cap=self._cap)\n\n\nclass SignedReader",
     "        result = connection.exchange(signed, timeout_s=self._timeout, body_cap=self._cap)\n"
     "        if isinstance(result, Undelivered) and result.phase is not FaultPhase.CONNECT:\n"
     "            try:\n"
     "                again = self._opener.open(venue, request.host)\n"
     "            except ConnectError:\n"
     "                return result\n"
     "            result = again.exchange(signed, timeout_s=self._timeout, body_cap=self._cap)\n"
     "        return result\n\n\nclass SignedReader", [T + "test_senders.py"]),
    ("M12 senders: dispatcher sends a non-WRITE row", G + "senders.py",
     "        if request.kind is not Kind.WRITE:\n            return Undelivered(FaultPhase.CONNECT)\n        key = self._keys.key(venue)",
     "        key = self._keys.key(venue)", [T + "test_senders.py"]),
    ("M13 senders: Kraken nonce without high-water mark", G + "senders.py",
     "            self._hwm = max(self._hwm + 1, basis_ms)", "            self._hwm = basis_ms",
     [T + "test_senders.py"]),
    ("M14 listenkey: G18 GUARD lane not costed", G + "listenkey.py",
     "        self._weights.charge(Venue.BINANCE, Lane.GUARD, weight, now_ms=now_ms)\n", "",
     [T + "test_listenkey.py", T + "test_websock.py"]),
    ("M15 listenkey: keepalive always reports extended", G + "listenkey.py",
     "        return isinstance(answer, Delivered) and answer.status == _OK\n\n    def _request",
     "        return True\n\n    def _request", [T + "test_listenkey.py"]),
    ("M16 websock: send without the outbound grammar check", G + "websock.py",
     '        if not outbound_allowed(self._spec.venue, frame):\n            raise SessionError("outbound frame refused")\n', "",
     [T + "test_websock.py"]),
    ("M17 websock: Bybit subscribe accepts any topic list", G + "websock.py",
     "        return args == list(BYBIT_TOPICS)", "        return isinstance(args, list)", [T + "test_websock.py"]),
    ("M18 websock: Kraken challenge answer relayed to core", G + "websock.py",
     '            if venue is Venue.KRAKEN and document.get("event") in {"challenge", "pong"}:\n                return False\n', "",
     [T + "test_websock.py"]),
    ("M19 websock: failed listenKey keepalive ignored", G + "websock.py",
     "                if not self._listen_keys.keepalive(listen):\n                    return  # the key is gone: the next session creates a new one\n",
     "                self._listen_keys.keepalive(listen)\n", [T + "test_websock.py"]),
    ("M20 relay: overflow drops the oldest frame without a gap", G + "relay.py",
     "                self._pending.clear()  # overflow: what was held becomes one gap\n                self._pending.append(None)\n",
     "                self._pending.popleft()\n", [T + "test_relay.py"]),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    only = set(sys.argv[1:])
    results = []
    for name, rel, old, new, tests in MUTANTS:
        if only and name.split()[0] not in only:
            continue
        path = ROOT / rel
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        if text.count(old) != 1:
            results.append({"mutant": name, "verdict": "NOT_APPLIED", "count": text.count(old)})
            continue
        try:
            path.write_bytes(text.replace(old, new).encode("utf-8"))
            command = [r"C:\Python314\python.exe", "-I", "scripts/linux_gate.py", "pytest", "--leg", "B",
                       "--", *tests, "-q", "-x", "-p", "no:randomly"]
            try:
                done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace", timeout=900)
                output, code = done.stdout + done.stderr, done.returncode
            except subprocess.TimeoutExpired as exc:
                output, code = str(exc.stdout or "") + "\nTIMEOUT", -1
        finally:
            path.write_bytes(original)
        restored = sha(path) == digest
        tag = name.split()[0]
        (LOG / f"{tag}.log").write_text(output, encoding="utf-8")
        failed = [line for line in output.splitlines() if line.startswith(("FAILED", "ERROR"))]
        verdict = "SURVIVED" if code == 0 else ("TIMEOUT" if code == -1 else "KILLED")
        results.append({"mutant": name, "verdict": verdict, "exit": code, "restored": restored,
                        "failed": failed[:3]})
        print(json.dumps(results[-1]), flush=True)
        if not restored:
            print("RESTORE FAILED", rel, flush=True)
            return 2
    (LOG / "mutants.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
