from pathlib import Path
def edit(path, old, new):
    p = Path(path); t = p.read_text(encoding="utf-8")
    assert t.count(old) == 1, old[:70]
    p.write_text(t.replace(old, new), encoding="utf-8", newline="\n")
E = r"C:/Users/NSDAA/CRYPTO-brain/src/trader_domain/brain_ensemble.py"
R = r"C:/Users/NSDAA/CRYPTO-brain/src/trader_domain/brain_records.py"
edit(E, """def _check_chain(role: Role, chain: tuple[ProviderId, ...]) -> None:
    if not isinstance(chain, tuple) or len(set(chain)) != len(chain):""",
"""def _check_chain(role: Role, chain: tuple[ProviderId, ...]) -> None:
    given: object = chain
    if not isinstance(given, tuple) or len(set(chain)) != len(chain):""")
edit(R, """    if not isinstance(prev_hash, str) or _SHA256.fullmatch(prev_hash) is None:""",
"""    given: object = prev_hash
    if not isinstance(given, str) or _SHA256.fullmatch(given) is None:""")
print("ok")
