from pathlib import Path
import hashlib
import json

root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-p5-e1-vocabulary'
out=root/'.cache/continuation-20261024/phase5-continuation/E1-outcomes/root-glossary'
p=tree/'docs/GLOSSARY.md';raw=p.read_bytes();before=raw.decode('utf-8')
assert 'Phase 5 E1 append-only vocabulary (AMENDMENT 5)' not in before
start=before.index('### 2.12 Reason codes, tool statuses, outcome classes')
end=before.index('### 2.13 Id formats',start)
section=before[start:end]
old_risk=next(x for x in section.splitlines() if x.startswith('| `RISK` |'))
old_mode=next(x for x in section.splitlines() if x.startswith('| `MODE` |'))
old_exch=next(x for x in section.splitlines() if x.startswith('| `EXCH` |'))
assert '`SYMBOL_LOCKED_MANUAL`' not in old_risk and '`GATE_REFUSED`' not in old_exch
new_risk=old_risk[:-2]+', `SYMBOL_LOCKED_MANUAL` (R, a manual trade locks the instrument or underlying under the configured manual lock scope) |'
new_mode=old_mode.replace('`WIND_DOWN_REDUCE_ONLY`','`WIND_DOWN_REDUCE_ONLY` (R)')
new_exch=old_exch
for value in ['REJECTED_FILTER','REJECTED_MARGIN','REJECTED_REDUCE_ONLY','REJECTED_OTHER','RETRYABLE_FAILURE','RATE_LIMITED','AUTH_OR_CLOCK','STATE_CONFLICT','INDETERMINATE','SYMBOL_RESTRICTED','ACCOUNT_RESTRICTED']:
 new_exch=new_exch.replace('`'+value+'`','`'+value+'` (R)')
new_exch=new_exch[:-2]+', `GATE_REFUSED` (R, categorical safe-box refusal; the native guard code is retained separately) |'
for old,new in [(old_risk,new_risk),(old_mode,new_mode),(old_exch,new_exch)]:
 assert section.count(old)==1
 section=section.replace(old,new,1)
removed=' and `RISK.STOP_LOOSENING_REFUSED` (a widening stop runs the whole chain; the order manager of Phase 5 adds it)'
assert section.count(removed)==1
section=section.replace(removed,'',1)
note='''Phase 5 E1 append-only vocabulary (AMENDMENT 5): the new catalogue entries are all kind R. The existing no-trade names `NTC.MISSING_PROTECTION`, `NTC.SYMBOL_FROZEN`, `NTC.STOP_LIVE_ACTIVE`, `NTC.EMERGENCY_ACTIVE` and `NTC.EXCESSIVE_SLIPPAGE` now have catalogue values; `NTC.ABNORMAL_LATENCY` and `RISK.STOP_ALREADY_CROSSED` retain their existing values and positions. The guard integration adds `NTC.GATE_DOWN` (the gate is unavailable), `NTC.SAFEBOX_KEY_MISSING` (the required safe-box key is unavailable), `NTC.GUARD_BACKSTOP` (reconciliation adopts an sbox-confirmed guard-role order or fill under AMENDMENT 5 E3) and `NTC.RELAY_PATH` (the relay-path status named by AMENDMENT 5 E1; its producer remains later integration). Adding vocabulary does not implement its producers or authorize a send. `EXCH.GATE_REFUSED` retains the actual categorical guard refusal separately; a race refusal retains its kind and wait and does not count as a categorical disagreement. The Phase 4 engine still does not emit `RISK.STOP_LOOSENING_REFUSED`; the Phase 5 order manager owns its later producer. The appended catalogue and the Phase 4 engine's emitted subset are distinct.

'''
anchor='Risk engine codes (Phase 4, task R2, 2026-10-15).'
assert section.count(anchor)==1
section=section.replace(anchor,note+anchor,1)
after=before[:start]+section+before[end:]
assert after[:start]==before[:start] and after[after.index('### 2.13 Id formats',start):]==before[end:]
not_given=section[section.index('Not given by the Phase 4 engine:'):section.index('The verdicts are',section.index('Not given by the Phase 4 engine:'))]
assert 'RISK.STOP_LOOSENING_REFUSED' not in not_given
assert all(x in not_given for x in ['RISK.LIMIT_WEEKLY_LOSS','RISK.LIMIT_SYMBOL_CAP','RISK.LIMIT_AAL_MULTIPLIER'])
out.mkdir();(out/'GLOSSARY.before.md').write_bytes(raw)
assert p.read_bytes()==raw
p.write_text(after,encoding='utf-8',newline='\n')
receipt={'before_sha256':hashlib.sha256(raw).hexdigest(),'after_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'scope':'existing2.12only; preserve all oldnames/order/kinds; append missingnames and explicit kinds; move only STOP_LOOSENING outside historical not_given parsed block','phase_acceptance':False}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(receipt),flush=True)
