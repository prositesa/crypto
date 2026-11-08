from __future__ import annotations
import copy,hashlib,json,sys,time
from fractions import Fraction
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
sys.path.insert(0,str(W/'src'))
import trader_domain.exec_publication as p
assert Path(p.__file__).resolve()==(W/'src/trader_domain/exec_publication.py').resolve()
assert not any(n.startswith('trader.') for n in sys.modules)
before_keys=tuple(vars(Fraction))
before_original=p._recon_schema_class_definition(Fraction)
started=time.perf_counter_ns(); before=p._recon_schema_adapter(); before_ns=time.perf_counter_ns()-started
value=Fraction(1,2)
copied=copy.deepcopy(value)
after_keys=tuple(vars(Fraction))
after_original=p._recon_schema_class_definition(Fraction)
started=time.perf_counter_ns(); after=p._recon_schema_adapter(); after_ns=time.perf_counter_ns()-started
packet={'grade':'HOST_PURE_L0_FRACTION_DECLARATION_COFACTOR_ONLY_NOT_NATIVE','source_sha256':hashlib.sha256(Path(p.__file__).read_bytes()).hexdigest(),'deepcopy_equal_original':copied==value,'before_fixed_adapter':before is p._RECON_SCHEMA_ADAPTER,'after_fixed_adapter':after is p._RECON_SCHEMA_ADAPTER,'before_layout_check_ns':before_ns,'after_layout_check_ns':after_ns,'Fraction_namespace_added_names':[n for n in after_keys if n not in before_keys],'Fraction_namespace_removed_names':[n for n in before_keys if n not in after_keys],'actual_Fraction_declaration_same':before_original==after_original,'slotnames_present_before':'__slotnames__' in before_keys,'slotnames_present_after':'__slotnames__' in after_keys,'limits':'One actual stdlib deepcopy of Fraction DATA. No native firstPRIMARY/fallback/clock/Source cause or permission inferred.'}
(Q/'FRACTION_COFACTOR.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
