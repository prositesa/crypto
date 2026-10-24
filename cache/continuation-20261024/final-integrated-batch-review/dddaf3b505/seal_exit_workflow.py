"""Document existing pure API without invoking it or recording an acceptance."""
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).parent
WT=ROOT/'.claude/worktrees/codex-phase4-integration'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

code='import json,sys; from pathlib import Path; from dataclasses import asdict; from trader.config.phase_gate import evaluate_phase_exit; v=evaluate_phase_exit(4,json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))); print(json.dumps(asdict(v),sort_keys=True)); raise SystemExit(0 if v.passed else 1)'
input_path='.cache/continuation-20261024/phase4-final/exit-results.json'
argv=['C:/Python314/python.exe','-I','scripts/linux_gate.py','run','--','python','-c',code,input_path]
fields=['invariants_green','property_cases','regression_green','docs_updated','user_approval']
proposal={
 'status':'EXISTING_API_WORKFLOW_SOURCE_REVIEWED_PROPOSAL_ONLY_NOT_EXECUTED',
 'source_pins':{p:sha(WT/p) for p in ['src/trader/config/phase_gate.py','src/trader/config/keys.py','tests/unit/config/test_posture_and_phase_gate.py']},
 'existing_api':'trader.config.phase_gate.evaluate_phase_exit(4, results:Mapping[str,object]) -> PhaseExitVerdict',
 'exact_results_JSON_fields':fields,
 'completed_payload_shape_EXAMPLE_ONLY_NOT_CURRENT_RESULTS':dict.fromkeys(fields,True),
 'current_pending_results_not_recorded':True,
 'semantics':[
   'Allfive short names must exist and each value must be the booleantrue. Integer10000,1,stringtrue,missingfields and unknownextra namesfail. property_cases=true cites separate statistics proving10000passing perproperty; the numeric count is not passed as the gate value.',
   'phase.04.exit.<name> is an identifier for a future recorded gate row, not a Settings/config key. No configuration mutation can make a gate pass.',
   'Pass exactly the five-field results mapping into the API. Store source_head, manifest hashes, detailed counts and evidence paths in a separate acceptance envelope/report, not extra keys in thismapping.',
   'The API is pure and does not write Store/phase_gate. No existing phase-gate CLI or production persistent-writer callsite was found in the targeted source/scripts search; do not invent a successful DBrecord or add a new writer merely to close a report.',
   'The command below evaluates an owner-prepared evidenceJSON on the frozen native installed source. It must be run only after actual required evidence and final batch close; this review does not create the input file or execute anything.',
   'user_approval must cite the existing recorded human authorization to complete/publish Phase4 and automatically merge verified work, interpreted by the lead under latest readme decisions. It must not stand in for pending gates or invent a later human statement. No routine new handover question is required by this proposal.',
 ],
 'minimal_native_evaluation_argv_PROPOSAL_ONLY':argv,
 'minimal_powershell_command_PROPOSAL_ONLY':"C:/Python314/python.exe -I scripts/linux_gate.py run -- python -c '"+code+"' '"+input_path+"'",
 'expected_output_ONLY_IF_all_evidence_is_actually_true':{'phase':4,'passed':True,'missing':[],'failed':[],'unexpected':[]},
 'expected_exit_ONLY_IF_all_evidence_is_actually_true':0,
 'publication_after_success':'Lead publishes source-bound gate verdict/evidence and accurate report in the existing PR9 scope, records formal closure in the current HANDOFF, syncs, and performs the already authorized verified merge in dependency order. Evaluation itself is not a LIVE unlock and writes no runtime DB.',
 'execution':{'project_imports':0,'API_calls':0,'tests':0,'native_commands':0,'Store_or_config_writes':0},
 'phase_acceptance':False,
}
out=HERE/'phase-exit-workflow.json'
out.write_text(json.dumps(proposal,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'executed':False}))
