"""L4 mutation checks: each mutant is applied to a scratch copy of the tree, never to the tree."""

import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TREE = Path("C:/Users/NSDAA/CRYPTO")
WORK = TREE / ".cache" / "l4" / "mut"
PRUNE = {
    ".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache",
    "__pycache__", ".mypy_cache", ".ruff_cache",
}
TLS = "src/trader/adapters/base/transport/tls.py"
WS = "src/trader/adapters/base/transport/ws_transport.py"
TLS_TESTS = [
    "tests/unit/transport/test_wire_and_tls.py",
    "tests/contract/transport/test_contract.py",
]
WS_TESTS = [
    "tests/contract/stream/test_ws_transport_live.py",
    "tests/contract/stream/test_ws_transport.py",
    "tests/contract/stream/test_ws_transport_cancel.py",
]
LOAD = "        context.load_verify_locations(cafile=str(source))\n"

# id: (file, [(old, new, count)], tests)
MUTANTS: dict[str, tuple[str, list[tuple[str, str, int]], list[str]]] = {
    "T1-load-default-certs": (TLS, [(LOAD, LOAD + "        context.load_default_certs()\n", 1)], TLS_TESTS),
    "T2-create-default-context": (
        TLS,
        [(
            "    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)\n",
            "    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)\n",
            1,
        )],
        TLS_TESTS,
    ),
    "T3-no-ca-count-check": (
        TLS, [("    if context.cert_store_stats()[_CA_CERTIFICATES] == 0:\n", "    if False:\n", 1)],
        TLS_TESTS,
    ),
    "T4-no-cert-required": (TLS, [("    context.verify_mode = ssl.CERT_REQUIRED\n", "", 1)], TLS_TESTS),
    "T5-no-hostname-check": (TLS, [("    context.check_hostname = True\n", "", 1)], TLS_TESTS),
    "T6-no-minimum-version": (
        TLS, [("    context.minimum_version = ssl.TLSVersion.TLSv1_2\n", "", 1)], TLS_TESTS
    ),
    "T7-no-strict-flags": (
        TLS,
        [("    context.verify_flags |= ssl.VERIFY_X509_STRICT | ssl.VERIFY_X509_PARTIAL_CHAIN\n", "", 1)],
        TLS_TESTS,
    ),
    "T8-sslerror-not-caught": (
        TLS, [("    except (OSError, ssl.SSLError):\n", "    except OSError:\n", 1)], TLS_TESTS
    ),
    "T9-fail-open-on-missing-bundle": (
        TLS,
        [(
            '        raise RequestRefusedError(f"{name} cannot be loaded") from None\n',
            "        context.load_default_certs()\n",
            1,
        )],
        TLS_TESTS,
    ),
    "W1-unbounded-queue": (
        WS, [("                max_queue=(MAX_QUEUE_HIGH, MAX_QUEUE_LOW),\n",
              "                max_queue=None,\n", 1)], WS_TESTS,
    ),
    "W2-raced-connect": (
        WS, [("                happy_eyeballs_delay=None,", "                happy_eyeballs_delay=0.25,", 1)],
        WS_TESTS,
    ),
    "W3-no-tcp-proto": (WS, [("                proto=TCP_PROTOCOL_NUMBER,\n", "", 1)], WS_TESTS),
    "W4-no-abort-when-opened": (
        WS, [("            _abort_when_opened(task)\n", "", 1)],
        ["tests/contract/stream/test_ws_transport_cancel.py"],
    ),
    "S1-windows-linger-layout": (
        "tests/contract/stream/scripted_server.py",
        [('LINGER_RESET = struct.pack("ii", 1, 0)', 'LINGER_RESET = struct.pack("hh", 1, 0)', 1)],
        ["tests/contract/stream/test_ws_transport_live.py"],
    ),
    "S2-kernel-buffers-not-pinned": (
        "tests/contract/stream/test_ws_transport_live.py",
        [("            pin_kernel_buffers(session, peer.connection, PINNED_BUFFER_BYTES)\n", "", 1)],
        ["tests/contract/stream/test_ws_transport_live.py"],
    ),
    "S3-resolver-answer-kept": (
        "tests/contract/stream/test_ws_transport.py",
        [(
            "            return [(family, kind, asked, name, address) for family, kind, _, name, address in ipv4]\n",
            "            return ipv4\n",
            1,
        )],
        None,  # filled below: W3 applied too (proto dropped): the old resolver hides it
    ),
}


def copy_tree(target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    for current, directories, names in TREE.walk(top_down=True):
        directories[:] = sorted(set(directories) - PRUNE)
        destination = target / current.relative_to(TREE)
        destination.mkdir(parents=True, exist_ok=True)
        for name in names:
            source = current / name
            if source.is_file() and not source.is_symlink():
                shutil.copy2(source, destination / name)


def apply(target: Path, relative: str, edits: list[tuple[str, str, int]], mutant: str) -> None:
    path = target / relative
    text = path.read_text(encoding="utf-8")
    for old, new, count in edits:
        assert text.count(old) == count, (mutant, old)
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")


def run(mutant: str) -> str:
    target = WORK / mutant
    copy_tree(target)
    relative, edits, tests = MUTANTS[mutant]
    apply(target, relative, edits, mutant)
    if mutant == "S3-resolver-answer-kept":
        w3_file, w3_edits, _ = MUTANTS["W3-no-tcp-proto"]
        apply(target, w3_file, w3_edits, mutant)
        tests = ["tests/contract/stream/test_ws_transport.py"]
    done = subprocess.run(
        [
            "C:/Python314/python.exe", "-I", str(target / "scripts" / "linux_gate.py"), "pytest",
            "--label", f"L4-{mutant}", "--", *tests, "-q", "-p", "no:cacheprovider",
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        timeout=3000,
    )
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith(("  - ", "RED", "GREEN"))]
    return f"== {mutant} (exit {done.returncode})\n" + "\n".join(lines)


if __name__ == "__main__":
    chosen = sys.argv[1:] or list(MUTANTS)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for report in pool.map(run, chosen):
            print(report, flush=True)
