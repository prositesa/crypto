"""Review-only mutation check of the E6-E8 fix tests (never committed; restores every file)."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

WT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_727bfb2f-74e-15")
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
FACE = "src/trader/adapters/binance/trade_face.py"
LIC = "src/trader/adapters/binance/license.py"
SBOX = "src/trader/adapters/base/sbox_client.py"
FAKE = "tests/contract/venue/binance_venue.py"
RULES = "tests/architecture/rules/exec_static.py"
T_FACE = "tests/unit/adapters/binance/test_trade_face.py"
T_CONF = "tests/unit/adapters/binance/test_trade_face_gate_conformance.py"
T_LIC = "tests/unit/adapters/binance/test_license.py"
T_SBOX = "tests/unit/transport/test_sbox_client.py"
T_FAKE = "tests/contract/venue/test_fake_fidelity.py"
T_STATIC = "tests/architecture/test_exec_static.py"
LG6 = T_FACE + "::test_lg6_actual_client_with_only_first_five_phases_never_opens_socket"

MUTANTS: dict[str, tuple[str, list[tuple[str, str]], list[str]]] = {
    "baseline-unmutated": (FACE, [], [T_FACE, T_CONF, T_LIC, T_FAKE, T_STATIC]),
    "price-protect-lowercase": (
        FACE,
        [('        "priceProtect": "FALSE",\n', '        "priceProtect": "false",\n')],
        [T_FACE, T_CONF],
    ),
    "E8-amend-facts-unchecked": (
        FACE,
        [
            (
                "    facts = _native(amendment, DurableAmendContext).checked_for(request, request_id)\n",
                "    facts = amendment\n",
            )
        ],
        [T_FACE],
    ),
    "E8-envelope-binding-dropped": (
        FACE,
        [
            (
                "        isinstance(request, (OrderRequest, AlgoRequest, AmendRequest))\n"
                "        and request.envelope != context.envelope\n",
                "        False\n",
            )
        ],
        [T_FACE],
    ),
    "E8-registry-row-unbound": (FACE, [("        or actual != row\n", "")], [T_FACE]),
    "E8-workingtype-pin-dropped": (
        FACE,
        [
            (
                "    if request.working_type is not WorkingType.MARK_PRICE or request.price_protect is not False:\n",
                "    if request.working_type is None:\n",
            )
        ],
        [T_FACE],
    ),
    "effect-binding-dropped": (
        FACE,
        [("    if reducing == increasing:\n", "    if False:\n")],
        [T_FACE, T_CONF],
    ),
    "algo-entry-allowed": (
        FACE,
        [("    if increasing and isinstance(request, AlgoRequest):\n", "    if False:\n")],
        [T_FACE, T_CONF],
    ),
    "coinm-entry-allowed": (
        FACE,
        [("    if increasing and segment is ContractVenue.COIN_M:\n", "    if False:\n")],
        [T_FACE, T_CONF],
    ),
    "gtd-allowed": (
        FACE,
        [("    if request.good_till_date_ms is not None and (\n", "    if False and (\n")],
        [T_FACE, T_CONF],
    ),
    "setting-effect-on-order": (
        FACE,
        [("    if envelope.effect not in _ORDER_EFFECTS:\n", "    if False:\n")],
        [T_FACE, T_CONF],
    ),
    "leverage-unbounded": (
        FACE,
        [("        if request.leverage not in _GATE_LEVERAGE:\n", "        if False:\n")],
        [T_FACE, T_CONF],
    ),
    "coinm-ten-digits-dropped": (
        FACE,
        [
            (
                "        and (Fraction(value).denominator != 1 or value >= _COIN_M_CONTRACTS_CEILING)\n",
                "        and Fraction(value).denominator != 1\n",
            )
        ],
        [T_FACE, T_CONF],
    ),
    "amend-sent-to-gate": (
        FACE,
        [("        if operation is WriteOperation.ORDER_AMEND:\n", "        if False:\n")],
        [T_FACE, T_CONF],
    ),
    "connect-indeterminate": (
        FACE,
        [
            (
                "            if error.phase is ChannelPhase.CONNECT and error.may_have_reached_gate is False:\n",
                "            if False:\n",
            )
        ],
        [T_FACE],
    ),
    "connect-any-phase": (
        FACE,
        [
            (
                "            if error.phase is ChannelPhase.CONNECT and error.may_have_reached_gate is False:\n",
                "            if True:\n",
            )
        ],
        [T_FACE],
    ),
    "protocol-refusal-unknown": (
        FACE,
        [
            (
                "        except (ClientRefusedError, ProtocolRefusedError):\n",
                "        except ClientRefusedError:\n",
            )
        ],
        [T_FACE],
    ),
    "E8-licence-without-phase-gate": (
        LIC,
        [
            (
                "        passed = await self.phase_check.require_open(deadline_ns=deadline_ns)\n",
                "        passed: tuple[int, ...] = ()\n",
            ),
            (
                "            result = LiveLockOpen(\n"
                "                phase_gate.live_lock_open(passed, settings.get(keys.PHASE_LIVE_REQUIRES))\n"
                "            )\n",
                "            result = LiveLockOpen(passed == () or phase_gate.live_lock_open(passed, 19))\n",
            ),
        ],
        [T_LIC],
    ),
    "S08-reply-frame-ceiling-dropped": (
        SBOX,
        [
            (
                "        first = await reader.readexactly(1)\n"
                "        async with asyncio.timeout(\n"
                "            min(limits.frame_timeout_ms / 1000, self._remaining(deadline_ns))\n"
                "        ):\n",
                "        first = await reader.readexactly(1)\n"
                "        async with asyncio.timeout(self._remaining(deadline_ns)):\n",
            )
        ],
        [T_SBOX + "::test_reply_frame_ceiling_starts_at_the_first_byte_without_a_socket"],
    ),
    "send-frame-ceiling-dropped": (
        SBOX,
        [
            (
                "        async with asyncio.timeout(\n"
                "            min(limits.frame_timeout_ms / 1000, self._remaining(deadline_ns))\n"
                "        ):\n"
                "            writer.write(",
                "        async with asyncio.timeout(self._remaining(deadline_ns)):\n"
                "            writer.write(",
            )
        ],
        [T_SBOX + "::test_request_frame_ceiling_bites_long_before_a_long_caller_deadline"],
    ),
    "fake-price-protect-lowercase": (
        FAKE,
        [('        if value not in {"TRUE", "FALSE"}:\n', '        if value not in {"true", "false"}:\n')],
        [T_FAKE],
    ),
    "fake-algo-filters-dropped": (
        FAKE,
        [("        self._algo_filters(rule, kind, p, qty, close)\n", "")],
        [T_FAKE],
    ),
    "fake-algo-quantity-filter-dropped": (
        FAKE,
        [
            (
                "            rule.check_quantity(qty, market=kind.endswith(\"MARKET\"))\n",
                "            pass\n",
            )
        ],
        [T_FAKE],
    ),
    "fake-all-sapi-405": (
        FAKE,
        [
            (
                '        return lower.startswith("/sapi/") and request.method != "GET"\n',
                '        return lower.startswith("/sapi/")\n',
            )
        ],
        [T_FAKE],
    ),
    "fake-sapi-get-transfer-allowed": (
        FAKE,
        [
            (
                '        if any(token in lower for token in ("withdraw", "transfer")):\n',
                "        if False:\n",
            )
        ],
        [T_FAKE],
    ),
    "static-client-constructor-free": (
        RULES,
        [
            (
                '    {"BinanceTradeFace", "BinanceReconReads", "BinanceUserStream", "SignedVenueClient"}\n',
                '    {"BinanceTradeFace", "BinanceReconReads", "BinanceUserStream"}\n',
            )
        ],
        [T_STATIC],
    ),
    "static-client-import-free": (
        RULES,
        [
            (
                "        if _reaches_sbox_client(node, resolver, aliases) and not _may_import_sbox_client(label):\n",
                "        if False:\n",
            )
        ],
        [T_STATIC],
    ),
    "static-live-lock-any": (
        RULES,
        [
            (
                '    elif name == "SignedVenueClient" and not _live_lock_from_licence(node, resolver, aliases):\n',
                '    elif name == "SignedVenueClient" and False:\n',
            )
        ],
        [T_STATIC],
    ),
}


def main() -> int:
    results = {}
    chosen = set(sys.argv[1:])
    for name, (file, edits, tests) in MUTANTS.items():
        if chosen and name not in chosen:
            continue
        path = WT / file
        original = path.read_bytes()
        text = original.decode("utf-8")
        for old, new in edits:
            if text.count(old) != 1:  # every mutant edit must apply exactly once
                results[name] = "EDIT_NOT_APPLIED"
                break
            text = text.replace(old, new)
        else:
            path.write_bytes(text.encode("utf-8"))
            try:
                run = subprocess.run(
                    [PY, ".tmp-e6e8/wt_pytest.py", "-q", "-x", "-p", "no:cacheprovider",
                     "--basetemp=.tmp-e6e8/bt-mut", "--deselect", LG6, *tests],
                    cwd=WT, capture_output=True, text=True, timeout=900, check=False,
                )
                tail = run.stdout.strip().splitlines()[-1:] or [""]
                results[name] = ("KILLED" if run.returncode == 1 else f"SURVIVED rc={run.returncode}") + " | " + tail[0]
            finally:
                path.write_bytes(original)
        assert hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(original).digest()
        print(name, results[name], flush=True)
    out = WT / (".tmp-e6e8/mutants-result.json" if not chosen else ".tmp-e6e8/mutants-rerun.json")
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
