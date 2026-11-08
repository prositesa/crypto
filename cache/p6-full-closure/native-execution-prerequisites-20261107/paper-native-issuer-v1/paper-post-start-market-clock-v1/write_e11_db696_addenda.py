from pathlib import Path
import datetime
import hashlib
import json

Q=Path(__file__).parent
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
review=json.loads((Q/'INDEPENDENT_DB696_REVIEW_E11.json').read_text(encoding='utf-8'))
assert review['head']=='db696d7df09c31ef10d0d06dbaa36b1bb5169d9c' and len(review['findings'])==3
addendum={
 'status':'SAME_SEALED_BATCH_OPEN3_RULE59_FINDING_SUPPLEMENT_NOT_NEW_WHOLE_REVIEW',
 'source':review['head'],'original_review_sha256':sha((Q/'INDEPENDENT_DB696_REVIEW_E11.json').read_bytes()),
 'utc':datetime.datetime.now(datetime.UTC).isoformat(),
 'finding':'PAPER-CLOCK-PREIMPORT-ORIGINAL-03',
 'additional_exact_callee':'NativePaperClockBundle.__init__ and require_current_metadata invoke self._check_runtime_methods(runtime). The target is a non-data staticmethod descriptor; instance dictionary can shadow it.',
 'cause':'On actual genuine completed bundle, setting only instance _check_runtime_methods to donatedcallable leaves own class namespace/MRO and all23 pinned graph refs unchanged. raw extra string keys are accepted. Original metadata then dispatches the donated instance value before original runtime checks.',
 'scope':'Same closed-original callable Rule59 boundary, not a new producer or generic Python/module adversary. No target import/actual native cause measured by reviewer.',
 'measurement':'Rootauthor acknowledged and adds actual genuine bundle instance counter/getter0 before remedy, alongside3exports+GC+MRO =>6 pre-fixcausal cases. AllUNRUN until official resource release.',
 'narrow_remedy_candidate':'Exact closed original instance field-name census before selfdispatch, retaining every legitimate mutable lifetime field and original23 identities; or invoke alreadyvalidated original static class function. Rootowns actual choice aftermeasurement; no edit by reviewer.',
 'v2_export_child_sha256':sha((Q/'E11_PREFIRSTIMPORT_CHILD_V2.py').read_bytes()),
 'remaining':'OriginalOPEN3 notclosed; testoracle13c fix+Protocoltyping source-only followup qualification pending, all actual native/release/wholephase debts retained.',
}
save('E11_DB696_CALLABLE_ADDENDUM.json',addendum)
proposal={
 'status':'READONLY_NARROW_GC_REMEDY_ASSESSMENT_AFTER_ACTUAL_CAUSE_ONLY',
 'source':review['head'],'finding':'PAPER-CLOCK-ISSUANCE-RETENTION-01',
 'preferred':'Root proposed minimal closed non-rooting tombstone in existing WeakKeyDictionary after successful original drain is sound in bounded source design; no new witness framework necessary.',
 'sequence':[
  'Keep active23-reference tuple and all current original identity checks throughout active operation and unresolved physical custody.',
  'Original close restricts admission/invalidates; do not replace active registry on close alone, observer cancel, Task.done alone, timeout, or original close failure.',
  'In successful original _drain only AFTER original gather/shield, _retire_completed, no remaining loans and no _close_failure, replace _ISSUED[self] with one private closed non-rooting marker. Same Task/loan/physical algorithms remain.',
  'require_current_metadata first retains exact originalclass/type guards; recognize genuine marker from registered exactweakkey and raise SAME PAPER_CLOCK_LIFETIME_CLOSED before23 tuple iteration. Missing/unconstructed/copy still exact ORIGINAL_CONSTRUCTION_REQUIRED.',
  'Retain _CONSTRUCTED WeakSet once-lifetime tombstone so a still-alive original closed instance cannot __init__ again. No id-only witness or field-based invented completed membership.',
 ],
 'why_replacement_over_removal':'Removing _ISSUED entry makes originalclosed metadata fail ORIGINAL_CONSTRUCTION_REQUIRED before existing lifetime check; moving a raw_closed check before issuance confuses caller shell flags with genuine completed closure. A private marker preserves genuine completed+closed distinction and old error contract without strong graph backrefs.',
 'lifetime':'Weakkey+marker doesnotgloballyroot bundle. Legitimate bundle/reader/service/parts/runtime cycles can GC only after all external real scopes/loops/transportowners release. Activephysical operations continue to stronglyretain original graph as required.',
 'failure_debt':'Any remaining loans or original close_failure retains active tuple/physical debt; never silently clear registry to force GC or upgrade failed quiesce.',
 'needed_controls':'Actual originalGC RED first. After remedy sameactualGC/control + existing closedmetadata/copy/unconstructed/reinit and activecancel/physicaldebt controls; healthyrealPAPERwire/default/current source gates remain separate.',
 'review_limit':'This is design/source assessment, not implemented or tested proof. Reviewer makes no tracked edit/native call; Rootauthor owns exact source after actualmeasurement.',
}
save('E11_GC_MINIMAL_REMEDY.json',proposal)
print(json.dumps({'addendum_sha256':sha((Q/'E11_DB696_CALLABLE_ADDENDUM.json').read_bytes()),'gc_assessment_sha256':sha((Q/'E11_GC_MINIMAL_REMEDY.json').read_bytes())},indent=2))
