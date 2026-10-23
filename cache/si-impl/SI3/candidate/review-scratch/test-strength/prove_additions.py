"""Prove each proposed test: PASS on the candidate bytes, FAIL on the mutant it targets.
Work copy ./prove-work (candidate/tree + PR head tests/safebox/pytest.ini + the proposed file).
Usage: python -I prove_additions.py <out.json>"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAND = HERE.parents[1]
WORK = HERE / "prove-work"
PY = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe")
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
TEST = "tests/safebox/vault/test_review_additions.py"
V = "src/trader_safebox/vault/"

# (id, file, old, new, test-name filter)
MUTANTS = [
    ("secret_scan L40 40->41", V + "secret_scan.py", "LONG_TOKEN_MIN_CHARS: Final = 40", "LONG_TOKEN_MIN_CHARS: Final = 41", "long_token"),
    ("secret_scan L40 40->39", V + "secret_scan.py", "LONG_TOKEN_MIN_CHARS: Final = 40", "LONG_TOKEN_MIN_CHARS: Final = 39", "long_token"),
    ("scrub L46 8->7", V + "scrub.py", "MIN_MASKED_BYTES: Final = 8", "MIN_MASKED_BYTES: Final = 7", "seven_bytes"),
    ("scrub L56 repr(raw)[3:-1]", V + "scrub.py", "repr(raw)[2:-1]", "repr(raw)[3:-1]", "bytes_repr"),
    ("scrub L56 repr(raw)[1:-1]", V + "scrub.py", "repr(raw)[2:-1]", "repr(raw)[1:-1]", "bytes_repr"),
    ("scrub L63 repr(text)[2:-1]", V + "scrub.py", "repr(text)[1:-1]", "repr(text)[2:-1]", "str_repr"),
    ("scrub L63 repr(text)[0:-1]", V + "scrub.py", "repr(text)[1:-1]", "repr(text)[0:-1]", "str_repr"),
    ("scrub L63 repr(text)[1:-0]", V + "scrub.py", "repr(text)[1:-1]", "repr(text)[1:-0]", "str_repr"),
    ("secret L111 NotImplemented->None", V + "secret.py", "            return NotImplemented", "            return None", "non_secret"),
    ("secret L113 False->None", V + "secret.py", "        if self._wiped or other.is_wiped:\n            return False", "        if self._wiped or other.is_wiped:\n            return None", "wiped_secret"),
    ("secret L119 raise->pass", V + "secret.py", '        raise TypeError("a Secret is not hashable")', "        pass", "hash_refusal"),
    ("vault L69 return prefix->None", V + "vault.py", "        raise InvalidNameError(\"invalid prefix: use a-z 0-9 and underscore only\")\n    return prefix", "        raise InvalidNameError(\"invalid prefix: use a-z 0-9 and underscore only\")\n    return None", "validate_prefix"),
    ("envelope L44 2**64-0", V + "envelope.py", "_UINT64_MAX = 2**64 - 1", "_UINT64_MAX = 2**64 - 0", "out_of_range_u64"),
    ("envelope L44 3**64-1", V + "envelope.py", "_UINT64_MAX = 2**64 - 1", "_UINT64_MAX = 3**64 - 1", "out_of_range_u64"),
    ("envelope L44 2**65-1", V + "envelope.py", "_UINT64_MAX = 2**64 - 1", "_UINT64_MAX = 2**65 - 1", "out_of_range_u64"),
    ("composition L175 and->or", V + "composition.py", "if held_keys is not None and type(value) is Secret and _callable(nonce_source):", "if held_keys is not None or type(value) is Secret or _callable(nonce_source):", "seal_entry_record_shape"),
    ("composition L112 and->or", V + "composition.py", "            held_keys is not None\n            and _uint64(generation)\n            and _uint64(written_utc_ns)\n            and _callable(nonce_source)", "            held_keys is not None\n            or _uint64(generation)\n            or _uint64(written_utc_ns)\n            or _callable(nonce_source)", "seal_index_file_shape"),
    ("composition L210 drop _name_refusal()", V + "composition.py", "            if not _namespace(namespace):\n                _name_refusal()\n            stage = \"RECORD\"", "            if not _namespace(namespace):\n                pass\n            stage = \"RECORD\"", "open_entry_record_namespace"),
    ("entry_payload L107 and->or", V + "entry_payload.py", "if _valid_subkeys(subkeys) and type(value) is Secret and _callable(nonce_source):", "if _valid_subkeys(subkeys) or type(value) is Secret or _callable(nonce_source):", "seal_value_shape"),
    ("index_codec L92 drop _operation_refusal (_EntryRecord)", V + "index_codec.py",
     "        valid = _capture_record(self) is not None\n        del self\n        if not valid:\n            _operation_refusal()",
     "        valid = _capture_record(self) is not None\n        del self\n        if not valid:\n            pass", "entry_record_refuses"),
    ("index_codec L104 drop _operation_refusal (_VaultIndex)", V + "index_codec.py",
     "        valid = _capture_index(self) is not None\n        del self\n        if not valid:\n            _operation_refusal()",
     "        valid = _capture_index(self) is not None\n        del self\n        if not valid:\n            pass", "vault_index_refuses"),
    ("subkeys L48 raise->pass", V + "subkeys.py", '            raise TypeError("invalid Subkeys shape")', "            pass", "invalid_shape"),
    ("subkeys L42 or->and", V + "subkeys.py",
     "            type(self.key_id) is not bytes\n            or len(self.key_id) != _KEY_ID_BYTES\n            or type(self.index) is not AESGCM\n            or type(self.entry) is not AESGCM\n            or self.index is self.entry",
     "            type(self.key_id) is not bytes\n            and len(self.key_id) != _KEY_ID_BYTES\n            and type(self.index) is not AESGCM\n            and type(self.entry) is not AESGCM\n            and self.index is self.entry", "invalid_shape"),
    ("subkeys L61 __reduce__ raise->pass", V + "subkeys.py",
     "    def __reduce__(self) -> NoReturn:\n        raise TypeError(_NOT_COPYABLE)",
     "    def __reduce__(self) -> NoReturn:\n        pass", "reduce_refuses"),
    ("vaultkey L86 CHARSET->None", V + "vaultkey.py",
     "    if not separator or \".\" in check:\n        return KeyMalformedReason.CHARSET",
     "    if not separator or \".\" in check:\n        return None", "second_dot"),
    ("vaultkey L133 drop window.release()", V + "vaultkey.py",
     "            self._wiped = False\n        finally:\n            window.release()",
     "            self._wiped = False\n        finally:\n            pass", "releases_the_callers"),
    ("vaultkey L213 False->None", V + "vaultkey.py",
     "        if self._wiped or other.is_wiped:\n            return False",
     "        if self._wiped or other.is_wiped:\n            return None", "wiped_vault_key"),
    ("vaultkey L231 __reduce__ raise->pass", V + "vaultkey.py",
     "    def __reduce__(self) -> NoReturn:\n        raise TypeError(_NOT_COPYABLE)",
     "    def __reduce__(self) -> NoReturn:\n        pass", "vault_key_reduce"),
]


def env() -> dict:
    e = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST", "PYTHON"))}
    e["PYTHONPATH"] = os.pathsep.join([str(WORK / "src"), str(WORK)])
    e["PYTHONUTF8"] = "1"
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def run(k: str | None) -> tuple[int, str]:
    cmd = [str(PY), "-m", "pytest", "-p", "no:cacheprovider", "-q", "--no-header", TEST]
    if k:
        cmd += ["-k", k]
    done = subprocess.run(cmd, cwd=WORK, env=env(), capture_output=True, timeout=600, check=False)
    lines = [x for x in done.stdout.decode("utf-8", "replace").splitlines() if x.strip()]
    return done.returncode, lines[-1] if lines else ""


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK)
    shutil.copytree(CAND / "tree", WORK)
    ini = subprocess.run(["git", "-C", WT, "show", "31925f6e:tests/safebox/pytest.ini"],
                         capture_output=True, check=True).stdout
    (WORK / "tests/safebox/pytest.ini").write_bytes(ini)
    shutil.copyfile(HERE / "proposed" / "test_review_additions.py", WORK / TEST)
    out: dict = {"proposed_sha256": hashlib.sha256((WORK / TEST).read_bytes()).hexdigest()}
    code, tail = run(None)
    out["candidate"] = {"exit": code, "tail": tail}
    print("candidate:", code, tail, flush=True)
    rows = []
    for ident, rel, old, new, k in MUTANTS:
        path = WORK / rel
        original = path.read_text(encoding="utf-8")
        assert original.count(old) == 1, ident
        path.write_text(original.replace(old, new), encoding="utf-8")
        code, tail = run(k)
        path.write_text(original, encoding="utf-8")
        outcome = "KILLED_BY_PROPOSED_TEST" if code == 1 else ("NOT_KILLED" if code == 0 else f"OTHER_EXIT_{code}")
        rows.append({"mutant": ident, "test_filter": k, "outcome": outcome, "tail": tail})
        print(f"{outcome:24s} {ident:40s} {tail}", flush=True)
    out["mutants"] = rows
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
