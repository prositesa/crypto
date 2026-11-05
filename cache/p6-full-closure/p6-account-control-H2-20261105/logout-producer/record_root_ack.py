from pathlib import Path
import hashlib
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
contract=HERE/'CONTRACT.json'
data=contract.read_bytes()
digest=hashlib.sha256(data).hexdigest()
assert digest=='563a618f41f721c481f4b8406dbb9625ac325ab7e1a3f5c143e9c0a51686729f'
value=json.loads(data)
assert len(value['exact_35_path_lease'])==35
ack={
 'contract_sha256':digest,'state':'ROOT_ACK_BOUNDED_CACHE_IMPLEMENTATION_ONLY',
 'product_accepted':False,'native_topology_qualified':False,'phase_accepted':False,
 'reviewer':'Root01a187fc / win-naji',
 'accepted_design':[
  'Exact35 leased source/test paths, disjoint E11 Core/Domain, UID attestd/harness, p6 Root/private registration; Root serialized image+MANIFEST. No new paths implicitly authorized.',
  'Distinct approved private account_operation_timeout_ms30000, strict1..300000, one original whole-operation deadline; missing current approved policy is HELD. Engineering default, not a new user decision or product UI knob.',
  'Stable effective policy body identity may survive timestamp-only fresh observation refresh, exact original evidence retained; actual release/provider/version/tree/budget/verifier changes retire operation; no deadline renewal.',
  'Root independently reads protected Core-owned current+dispatch-claim witness after genuine journal fsync then witness fsync before claim ACK. No caller DTO, UID grant or Root-to-Core auth bypass.',
  'Reuse SAME guarded /run/trader-brain-context CoreRW/RootRO mount; closed operations category and deterministic flat filenames from V3. Separate Root0444 budget policy on existing installation projection mount. Original VERSION grammar unchanged.',
  'Existing registered signedout parsers/stream/raw-wait-status facts; unsupported logout/capture/menu/version rows HELD. Genuine Root one-shot durable phase history, captured official logout, same owned HOME verification then eligible anchored deletion only.'
 ],
 'mandatory_open_dependencies':[
  'Actual current source has no proven native writable category provisioner. Core publisher opens only pre-existing directories; Root RO side cannot mkdir/chown. Missing or invalid operations category must HELD. Actual factory/provisioner source requires exact preclaim if outside35; consumer code or Docker fixtures do not prove router topology.',
  'All implementation, independent integrated source review, real old-API causal witnesses and affected native checks, architecture/TW1/current full authoritative gates, mutations, verified PR merges/release/deploy/final acceptance remain OPEN.',
  'No real CLI/credentials/signin/paid/inference/RouterOS changes during prototype authoring; no synthetic installed/captured/ready facts may become authority.',
  'Preserve existing H2 WHOLE48+causal2, old R7/STATUS/Root checks and every historical failure. Additional actual paths or policy expansion require Root evidence/preclaim BEFORE edits.'
 ],
 'authoring_destination':'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/<owner>/{originals,files,...}',
 'source_basis':'Current PR48 production9eb067bf1 and fixture-onlyd5, explicitly pending-parent/unaccepted-main cache prototype. Preserve exact originals and current owned source pins.'
}
out=HERE/'ROOT_CONTRACT_ACK.json'
assert not out.exists()
out.write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'))
checked,update=api['checked'],api['update']
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM'
line=next(x for x in lines if x.startswith(prefix))
suffix=(' Root ACK of frozen V3 contract563a618f recorded in .cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/ROOT_CONTRACT_ACK.json '
    '(bounded cache implementation ONLY, not accepted product/native/topology). E11/UID/p6 may author exact35 disjoint cache source/test proposals now. '
    'Stable policy-body identity/fresh envelope semantics approved with immutable admitted evidence/no deadline refresh. '
    'Reuse existing /run/trader-brain-context operations/current.<provider>.<account>.json and context.<provider>.<operation>.json; no new mount/UID grant. '
    'Actual native category provisioner absent/unproven: existing Core owner opens only pre-existing categories; Root RO cannot create. Require actual category or HELD; '
    'factory/provisioner debt explicitly OPEN and any extra source path needs prior exact lease. '
    'Producer callbacks/decoded DTOs/test fixtures never stand in for current native policy/journal/custody. Preserve whole existing48/R7/STATUS/Root checks. '
    'Full implementation/native/mutations/current gates/review/verified merge/deploy/phase remain OPEN.')
row=next(x for x in lines if x.startswith('| P6 genuine HUMAN LOGOUT/REMOVE producer |'))
update(ROOT,checked(ROOT,'git','rev-parse','HEAD'),'docs: approve bounded logout prototype contract and retain native factory debt',[
 (prefix,line+suffix),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | ROOT01a187fc / E11 Core / UID attestd-harness / p6 Root | Frozen V3 contract563a618f Root ACK: exact35 disjoint cache implementation authorized. Existing protected mount operations category; actual writable provisioner/topology HELD/unproven, no caller-DTO authority or UID grant. Dedicated30000ms whole deadline, stable approved policy/native custody, actual captured official logout+signedout+eligible HOME deletion. Native/source review/gates/verified merge/full6 OPEN. |')],
 '- ROOT مسار الخروج: اعتمدت عقد التنفيذ المحدد ووزعته على ثلاثة أصحاب بملفات منفصلة. تجهيز المجلد المحمي على البيئة الفعلية ما زال اعتمادًا مفتوحًا؛ أي نقص فيه يبقي العملية مرفوضة، ولا يُحسب نجاحًا أو نشرًا.')
print('ROOT_ACK_SHA256',hashlib.sha256(out.read_bytes()).hexdigest(),flush=True)
