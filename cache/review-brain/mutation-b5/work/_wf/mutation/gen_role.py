"""Write role.json: NEW mutants (not in the previous review's 209) for ids/canonical bytes, quorum
and routing fallback. Usage: C:/Python314/python.exe -I gen_role.py
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent / "work"
CJ = "src/trader_domain/canonical_json.py"
EN = "src/trader_domain/brain_ensemble.py"
TESTS = ["tests/unit/brain", "tests/integration/brain"]
M: list[dict] = []


def mut(mid: str, area: str, file: str, old: str, new: str, desc: str) -> None:
    M.append({"id": mid, "area": area, "file": file, "old": old, "new": new, "desc": desc,
              "tests": TESTS})  # fmt: skip


mut("CN1", "ids", CJ, "        sort_keys=True,\n", "        sort_keys=False,\n",
    "canonical bytes keep insertion order (keys not sorted)")
mut("CN4", "ids", CJ,
    '    number = int.from_bytes(data, "big") << (chars * _BITS_PER_CHAR - bit_count)',
    '    number = int.from_bytes(data, "big")',
    "Crockford base32 without the right zero padding of the last character")
mut("CN5", "ids", CJ,
    "        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT\n", "",
    "canonical Decimal exponent bound removed")
mut("CN7", "ids", CJ,
    "    if data.startswith(_UTF8_BOM):\n        raise CanonicalJsonError(\"a byte order mark is refused\")\n",
    "", "loads_strict accepts a byte order mark")
mut("CN8", "ids", CJ, "            parse_float=_refuse_float,\n", "",
    "loads_strict accepts a fraction (float) in a frame")
mut("QN1", "quorum", EN,
    '    if len(finals) > 1:\n        raise ValueError("two FINAL answers count in one discussion")\n', "",
    "two counted FINAL answers settled by order (first wins)")
mut("QN2", "quorum", EN, "    if len(set(calls)) != len(calls):", "    if False:",
    "the same call's answer counted twice")
mut("QN3", "quorum", EN,
    "    return not (isinstance(given, AdvisorV1) and given.stance is Stance.ABSTAIN)",
    "    return True", "an advisor's ABSTAIN counted in the quorum (M38)")
mut("QN4", "quorum", EN,
    "    if given.symbol != symbol or (_is_local(answer.provider) and answer.role not in LOCAL_ROLES):",
    "    if given.symbol != symbol:", "the local model counted outside LOCAL_ROLES (M43)")
mut("QN5", "quorum", EN, "    if not finals or not risks or not sides:",
    "    if not finals or not sides:", "the RISK quorum removed (M40)")
mut("QN6", "quorum", EN, "    if not finals or not risks or not sides:",
    "    if not risks or not sides:", "the FINAL quorum removed (M40)")
mut("RT1", "routing", EN,
    "        return [p for p in self.chains.get(role, ()) if self.eligible(p, role, states)]",
    "        return list(self.chains.get(role, ()))", "a role's chain keeps providers that are not READY")
mut("RT3", "routing", EN,
    "        if state is None or not state.ready or provider in API_KEY_PROVIDERS:",
    "        if state is None or provider in API_KEY_PROVIDERS:", "a provider that is not READY is eligible")
mut("RT6", "routing", EN,
    "            allowed = self.forecasters if self.forecasters is not None else frozenset(ProviderId)",
    "            allowed = frozenset(ProviderId)", "the FORECASTER limit (routing.FORECASTER) ignored")
mut("RT11", "routing", EN,
    "            ordered = self._apart_from(Role.BULL, ordered, states, strict=False)",
    "            ordered = self._apart_from(Role.FINAL, ordered, states, strict=False)",
    "BEAR kept apart from FINAL's family instead of BULL's")
mut("RT12", "routing", EN,
    "        seats = self._ready_in_order(other, states)",
    "        seats = list(self.chains.get(other, ()))",
    "family separation against the CONFIGURED seat even when it is down (not the READY seat)")


def main() -> int:
    bad = []
    for m in M:
        count = (WORK / m["file"]).read_text(encoding="utf-8").count(m["old"])
        if count != 1:
            bad.append((m["id"], count))
    print("role mutants", len(M), "bad", bad)
    (HERE / "role.json").write_text(json.dumps({"timeout_s": 1500, "fresh_hypothesis_db": True,
                                                "mutants": M}, indent=1), encoding="utf-8")  # fmt: skip
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
