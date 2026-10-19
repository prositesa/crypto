import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CJ = "src/trader_domain/canonical_json.py"
IDS = "src/trader_domain/brain_ids.py"
WIRE = "src/trader_domain/brain_wire.py"
T_IDS = "tests/unit/brain/test_ids.py"
T_WIRE = "tests/unit/brain/test_wire.py"
BOTH = [T_IDS, T_WIRE]

M = []


def add(mid, edit, file, old, new, tests=BOTH):
    text = (ROOT / file).read_text(encoding="utf-8")
    assert text.count(old) == 1, (mid, text.count(old))
    M.append({"id": mid, "edit": edit, "file": file, "old": old, "new": new, "tests": tests})


add("M72a", "the frame cap removed from the header check (decode side)", WIRE,
    '    if size > MAX_FRAME_BYTES:\n        raise FrameError(FrameFault.TOO_LARGE, f"{size} bytes > {MAX_FRAME_BYTES}")\n',
    "")
add("M72b", "the frame cap removed from encode_frame", WIRE,
    '    if len(payload) > MAX_FRAME_BYTES:\n        raise FrameError(FrameFault.TOO_LARGE, f"{len(payload)} bytes > {MAX_FRAME_BYTES}")\n',
    "")
add("M72c", "the header cap off by one (a frame of exactly 512 KiB refused)", WIRE,
    "    if size > MAX_FRAME_BYTES:\n", "    if size >= MAX_FRAME_BYTES:\n")
add("M72d", "the frame cap doubled to 1 MiB", WIRE,
    "MAX_FRAME_BYTES: Final = 512 * 1024\n", "MAX_FRAME_BYTES: Final = 1024 * 1024\n")
add("M81a", "a uuid4 value mixed into every content id", CJ,
    "    digest = hashlib.sha256(canonical_bytes(value)).digest()\n    return prefix",
    "    import uuid\n\n    digest = hashlib.sha256(canonical_bytes(value) + uuid.uuid4().bytes).digest()\n    return prefix")
add("M81b", "a random salt in the cycle id", IDS,
    'return content_id(CYCLE_PREFIX, {"v": ID_SCHEME_VERSION, "boundary_exch_ms": boundary})',
    'return content_id(CYCLE_PREFIX, {"v": ID_SCHEME_VERSION, "boundary_exch_ms": boundary, "salt": __import__("random").getrandbits(32)})')
add("M81c", "a hash-seeded value (hash of the symbol) in the episode id", IDS,
    '        "symbol": _symbol(symbol),\n    }\n    return content_id(EPISODE_PREFIX, fields)',
    '        "symbol": _symbol(symbol),\n        "seed": hash(symbol) & 0xFFFF,\n    }\n    return content_id(EPISODE_PREFIX, fields)')
add("F1", "a float accepted by canonical_json (written as a JSON number)", CJ,
    '    if isinstance(value, float):\n        raise CanonicalJsonError("a float is refused: write a Decimal or an integer (GL 0.5)")\n',
    "    if isinstance(value, float):\n        return value\n")
add("F2", "a float accepted by loads_strict", CJ,
    "            parse_float=_refuse_float,\n", "            parse_float=float,\n")
add("K1", "canonical keys not sorted", CJ,
    "        sort_keys=True,\n", "        sort_keys=False,\n")
add("K2", "canonical bytes in raw UTF-8 instead of ASCII escapes", CJ,
    '        ensure_ascii=True,\n        allow_nan=False,\n    )\n    return text.encode("ascii")',
    '        ensure_ascii=False,\n        allow_nan=False,\n    )\n    return text.encode("utf-8")')
add("K3", "a Decimal written with str() instead of its canonical text", CJ,
    "    return decimal_text(value)\n", "    return str(value)\n")
add("K4", "the nesting pre-check of loads_strict removed", CJ,
    "    if nesting_depth(text) > MAX_NESTING:\n", "    if nesting_depth(text) > MAX_NESTING * 1000:\n")
add("K5", "duplicate keys accepted by loads_strict", CJ,
    "    if len(result) != len(pairs):\n", "    if len(result) > len(pairs):\n")
add("W1", "the canonical re-encoding check of decode_frame removed", WIRE,
    '    if encode_frame(decoded) != frame:\n        raise FrameError(FrameFault.NOT_CANONICAL, "not the canonical spelling of the message")\n',
    "")
add("W2", "the direction of a verb not checked (every verb accepted on both sides)", WIRE,
    "        for verb in accept:\n", "        for verb in LinkVerb:\n")
add("W3", "the version check weakened (any non-null version accepted)", WIRE,
    "    if type(version) is not int or version != WIRE_VERSION:\n", "    if version is None:\n")
add("W4", "a non-object body passed to the model", WIRE,
    "    if not isinstance(body, dict):\n", "    if body is None:\n")
add("W5", "a server throttle taken as QUOTA (M31 through the reason table)", WIRE,
    "        _R.SERVER_THROTTLED: _E.FAULT,\n", "        _R.SERVER_THROTTLED: _E.QUOTA,\n")
add("W6", "an ABSTAIN result allowed to carry an answer", WIRE,
    "        elif self.reason is None or self.output_json is not None or self.output_sha256 is not None:\n",
    "        elif self.reason is None:\n")
add("W7", "pack_ref no longer bound to pack_sha256", WIRE,
    "            if self.pack_ref != pack_ref_of(self.pack_sha256):\n",
    "            if self.pack_ref is None:\n")
add("W8", "validation errors show their input (a pasted code can leak)", WIRE,
    "        hide_input_in_errors=True,\n", "        hide_input_in_errors=False,\n")
add("W9", "a canary accepted as a DECISION call (verb and purpose not bound)", WIRE,
    "        if purpose is not None and getattr(self.body, \"purpose\", None) is not purpose:\n",
    "        if purpose is None and getattr(self.body, \"purpose\", None) is not purpose:\n")
add("W10", "the lockdown flag no longer tied to LOCKDOWN_VIOLATION", WIRE,
    "        if self.lockdown_ok == (self.reason is BrainReason.LOCKDOWN_VIOLATION):\n",
    "        if self.lockdown_ok and self.reason is BrainReason.LOCKDOWN_VIOLATION:\n")
add("I1", "an episode accepted as the subject of a label", IDS,
    '"subject_id": _matching(subject_id, _PREDICTION, _DECISION, name="subject_id"),',
    '"subject_id": _matching(subject_id, _PREDICTION, _DECISION, _EPISODE, name="subject_id"),')
add("I2", "a third attempt (a retry beyond the one repair) given an id", IDS,
    "MAX_ATTEMPT: Final = 1\n", "MAX_ATTEMPT: Final = 2\n")
add("I3", "the role dropped from the prediction id inputs", IDS,
    '        "role": _role(role),\n    }\n    return content_id(PREDICTION_PREFIX, fields)',
    '    }\n    return content_id(PREDICTION_PREFIX, fields)')

out = Path(__file__).with_name("mutations.json")
out.write_text(json.dumps(M, indent=1), encoding="utf-8")
print(len(M), "mutations written to", out)
