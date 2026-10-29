"""P78-2 r2: which B5-forbidden environment names does attestd's table check accept?

Run with the lane PYTHONPATH. Prints, per B5 rule, a sample name and whether attestd's
spawn_profile._check_environment refuses it. Read-only; no file is written.
"""

from trader_domain import brain_specs as b5
from trader_safebox.attestd import spawn_profile as sp


def attestd_refuses(name: str) -> bool:
    try:
        sp._check_environment(((name, "x"),))
    except sp.ProfileError:
        return True
    return False


samples = sorted(b5.ENV_FORBIDDEN_NAMES)
samples += [prefix + "SAMPLE" for prefix in b5.ENV_FORBIDDEN_PREFIXES]
samples += ["SAMPLE" + suffix for suffix in b5.ENV_FORBIDDEN_SUFFIXES]
samples += ["http_proxy", "anthropic_api_key"]
missing = []
for name in samples:
    forbidden = b5.env_name_forbidden(name)
    refused = attestd_refuses(name)
    if forbidden and not refused:
        missing.append(name)
    print(f"{name:40} B5={forbidden!s:5} attestd_refuses={refused}")
extra = [n for n in ("GH_TOKEN_X", "SOME_TOKEN", "lower_case") if attestd_refuses(n) and not b5.env_name_forbidden(n)]
print("B5-forbidden but accepted by attestd:", missing)
print("refused by attestd but allowed by B5 (attestd stricter):", extra)
