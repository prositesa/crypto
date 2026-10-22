"""Fresh independent policy-removal controls, using final source and test55."""
import ast
import json
from pathlib import Path

here=Path(__file__).resolve().parent
prototype=here.parent/'linux-vault-key-20261021/composition-v1'
inner=(prototype.parent/'keyintake-v1/run_mutations_inner.py').read_text()
inner=inner.replace('trader_safebox.vault.vaultkey','trader_safebox.mail.core_budget').replace('src/trader_safebox/vault/vaultkey.py','src/trader_safebox/mail/core_budget.py').replace('tests/safebox/vault','tests/safebox/mail').replace('test_key_intake','test_core_budget').replace('INTAKE_MUTATION_RESULT ','MAIL_BUDGET_MUTATION_RESULT ')
ast.parse(inner)
(here/'run_mutations_inner.py').write_text(inner,newline='\n')
mutants=[
 {'id':'M01-hour-cap','before':'HOURLY_LIMIT = 10','after':'HOURLY_LIMIT = 11','tests':['test_core_and_sictl_share_hourly_capacity[attempt0-10-CoreMailDecision.DEFER_HOUR]']},
 {'id':'M02-day-cap','before':'DAILY_LIMIT = 100','after':'DAILY_LIMIT = 101','tests':['test_urgent_may_use_all_unspent_daily_capacity[100-CoreMailDecision.DEFER_DAY]']},
 {'id':'M03-urgent-reserve','before':'URGENT_DAILY_RESERVE = 30','after':'URGENT_DAILY_RESERVE = 0','tests':['test_thirty_daily_slots_remain_reserved_for_urgent[70-0-CoreMailDecision.DEFER_RESERVED]']},
 {'id':'M04-condition-pair','before':'and row.condition_key == attempt.condition_key','after':'and True','tests':['test_urgent_dedup_uses_both_template_and_condition[URGENT-different]']},
 {'id':'M05-template-pair','before':'and row.template_id == attempt.template_id','after':'and True','tests':['test_urgent_dedup_uses_both_template_and_condition[OTHER-condition]']},
 {'id':'M06-hour-boundary','before':'row.sent_utc_ns > now - HOUR_NS','after':'row.sent_utc_ns >= now - HOUR_NS','tests':['test_hour_boundary_is_open_on_left[0-CoreMailDecision.ALLOW]']},
 {'id':'M07-future-history','before':'and row.sent_utc_ns <= now','after':'and True','tests':['test_even_expired_or_future_history_must_be_valid[108000000000001]']},
 {'id':'M08-expired-metadata','before':'and _metadata(row.actor, row.urgent, row.template_id, row.condition_key)','after':'and True','tests':['test_expired_metadata_is_checked_before_window_filtering']},
]
source=(here/'source/src/trader_safebox/mail/core_budget.py').read_text()
for item in mutants:
    assert source.count(item['before'])==1,item['id']
    ast.parse(source.replace(item['before'],item['after']))
driver=(prototype/'run_mutations_01a16039.py').read_text()
start=driver.index('inner = ')
end=driver.index('(folder / "run_mutations_inner.py")',start)
driver=driver[:start]+"inner = (here/'run_mutations_inner.py').read_text()\n"+driver[end:]
start=driver.index('mutants = ')
end=driver.index('\nbaseline = ',start)
driver=driver[:start]+'mutants = '+repr(mutants)+'\n'+driver[end:]
driver=driver.replace('si3-composition-mutants','mail-core-budget-mutants').replace('INTAKE_MUTATION_RESULT ','MAIL_BUDGET_MUTATION_RESULT ')
ast.parse(driver)
(here/'run_mutations_root.py').write_text(driver,newline='\n')
print(json.dumps({'mutants':len(mutants),'baseline':len({t for m in mutants for t in m['tests']})}))
