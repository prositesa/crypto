from pathlib import Path
import json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-e11-config-controls-20261104';files=out/'files'
def write(name,text):
    p=files/name;p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_bytes(text.encode('utf-8'))
text=(out/'originals/src/trader/config/keys.py').read_text(encoding='utf-8')
anchor='\n# E5 promotes existing EX-15/16/18 defaults; values remain H, AI reach NEVER.\n'
block='''
# E11/N3-N4: registration alone never authorizes a retry or dispatch.
_E11: Final = "P5 E11: proposed default, to be calibrated by evidence"
EXEC_INTENT_MAX_REVISIONS: Final = int_key(
    "exec.intent.max_revisions", default=3, ge=0, source=f"GL 2.11; {_E11}"
)
EXEC_SETTLE_WINDOW_MS: Final = int_key(
    "exec.settle_window_ms", default=5000, source=f"EXECUTION section 13 BX-CFG-04; {_E11}"
)
EXEC_INDETERMINATE_RECHECK_MS: Final = int_key(
    "exec.indeterminate.recheck_ms", default=1000, source=f"EXECUTION EX-44; {_E11}"
)
EXEC_INDETERMINATE_MAX_WAIT_S: Final = int_key(
    "exec.indeterminate.max_wait_s", default=60, source=f"EXECUTION EX-44; {_E11}"
)
EXEC_RETRY_ENTRY_ATTEMPTS: Final = int_key(
    "exec.retry.entry_attempts", default=0, ge=0, le=0,
    source="P5 E11/N3: entries never retry automatically; a new entry is a new decision",
)
EXEC_RETRY_REDUCE_ONLY_ATTEMPTS: Final = int_key(
    "exec.retry.reduce_only_attempts", default=3, ge=0, source=f"EXECUTION EX-42; {_E11}"
)
EXEC_RETRY_BACKOFF_MS: Final[Key[tuple[int, ...]]] = Key(
    name="exec.retry.backoff_ms",
    cls=KeyClass.H,
    annotation=Annotated[
        tuple[Annotated[int, Field(strict=True, ge=1, le=MAX_SAFE_INT)], ...], Field(strict=True)
    ],
    type_name="list[int]",
    default=with_default((200, 400, 800)),
    source=f"EXECUTION EX-42; {_E11}",
)
EXEC_FAULT_UNKNOWN_TRIP_COUNT: Final = int_key(
    "exec.fault.unknown_trip_count", default=3, source=f"{_E11}; section 8.2(f)"
)
EXEC_FAULT_UNKNOWN_TRIP_WINDOW_S: Final = int_key(
    "exec.fault.unknown_trip_window_s", default=3600, source=f"{_E11}; section 8.2(f)"
)
EXEC_MANUAL_SYMBOL_LOCK: Final = bool_key(
    "exec.manual.symbol_lock", default=True, source="P5 E11: HUMAN rows only, AI reach NEVER"
)
PHASE_5_CONTROL_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_INTENT_MAX_REVISIONS,
    EXEC_SETTLE_WINDOW_MS,
    EXEC_INDETERMINATE_RECHECK_MS,
    EXEC_INDETERMINATE_MAX_WAIT_S,
    EXEC_RETRY_ENTRY_ATTEMPTS,
    EXEC_RETRY_REDUCE_ONLY_ATTEMPTS,
    EXEC_RETRY_BACKOFF_MS,
    EXEC_FAULT_UNKNOWN_TRIP_COUNT,
    EXEC_FAULT_UNKNOWN_TRIP_WINDOW_S,
    EXEC_MANUAL_SYMBOL_LOCK,
)

'''
assert text.count(anchor)==1;text=text.replace(anchor,'\n'+block+anchor)
assert text.count('    *PHASE_5_REPORT_KEYS,\n')==1;text=text.replace('    *PHASE_5_REPORT_KEYS,\n','    *PHASE_5_REPORT_KEYS,\n    *PHASE_5_CONTROL_KEYS,\n')
write('src/trader/config/keys.py',text)
text=(out/'originals/src/trader/config/deferred.py').read_text(encoding='utf-8')
promoted=['exec.intent.max_revisions','exec.settle_window_ms','exec.indeterminate.recheck_ms','exec.indeterminate.max_wait_s','exec.retry.entry_attempts','exec.retry.reduce_only_attempts','exec.retry.backoff_ms']
start=text.index('    *_rows(\n        _PHASE_EXEC,\n        f"{_EX13}, GL 2.11",');end=text.index('    *_rows(_PHASE_EXEC, f"{_EX13}, BX-CFG-02"',start);text=text[:start]+text[end:]
start=text.index('    *_rows(\n        _PHASE_EXEC,\n        f"{_EX13}, BX-CFG-04",');end=text.index('    *_rows(\n        _PHASE_EXEC,\n        f"{_EX13}, BX-CFG-06',start);text=text[:start]+text[end:]
for name in promoted[4:]:
    line=next(x for x in text.splitlines(keepends=True) if f'("{name}",' in x);assert text.count(line)==1;text=text.replace(line,'')
write('src/trader/config/deferred.py',text)
text=(out/'originals/docs/evidence/step-1b/config-deferred-keys-and-bounds.md').read_text(encoding='utf-8')
removed=[]
for name in promoted:
    line=next(x for x in text.splitlines(keepends=True) if x.startswith(f'| `{name}` |'));assert text.count(line)==1;removed.append(line);text=text.replace(line,'')
write('docs/evidence/step-1b/config-deferred-keys-and-bounds.md',text)
(out/'removed-promoted-rows.json').write_bytes((json.dumps(removed,indent=2)+'\n').encode('utf-8'))
print('Written scoped keys/deferred/evidence candidates only; registry/consistency/property lease expansion pending')
