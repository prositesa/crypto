from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-read-v1/read-data-contract-v1'
Q.mkdir(parents=True, exist_ok=True)
old = '5db0eb22a6047798179f4268966bc62dcd10f2b2'
current_read = 'f92a094e3b57f99612adb5b1158d4886c6499545'
files = [
    'src/trader/risk/native_paper.py', 'src/trader/risk/paper_config.py',
    'src/trader/store/repos/paper.py', 'src/trader/store/repos/paper_risk.py',
    'src/trader/sys/service/paper_runtime.py', 'src/trader/risk/inputs.py',
    'src/trader/risk/engine.py', 'src/trader/sys/service/paper_plans.py',
    'src/trader_domain/risk_inputs.py',
]
pins = {}
for head in (old, current_read):
    pins[head] = {}
    for name in files:
        result = subprocess.run(['git', 'show', head + ':' + name], cwd=R, capture_output=True)
        pins[head][name] = hashlib.sha256(result.stdout).hexdigest() if result.returncode == 0 else 'ABSENT_AT_THIS_REVISION'
audit = {
    'status': 'READONLY_READ_SET_AND_AUTHORITY_CONTRACT_SOURCE_PREFLIGHT_NO_GUARD_CHANGE',
    'owner': '/root/e11_takeover / Codex01a187fc / win-naji',
    'actual_failed_scope': 'ROOT-ACTIVE-READ-23D-DIAG-ARM cleanRED1 proves changedmarketONLY/all5financeparts+clock unchanged/allownerflagshealthy. Exactpublisher UNKNOWN, no thirdmarketdiagnostic requested.',
    'source_revisions': {'actual149_hf_carrier': old, 'executed_actual_guard': '23d70e68f3470812bf4e931bc4deda4de823d760 nonHF exact149 carrier',
                         'latest_read44_source': current_read, 'native44_carrier': '8d27e1f52cb5b2354dff23a88adb266f837f6bc7',
                         'read44_qualification': 'Existing44PASS/CLEAN269.43 is bounded prior evidence; source adds restrictiveREADdeadline and strictPlans revalidation, no volatile-only waiver. UID JOURNALWIP not used.'},
    'source_pins': pins,
    'read_set': {
        'logical_coordinates': 'AdmissionStamp is PAPERbook/revision/all-books audit_head only. encode_paper_root191 serializes head/books(staged states, ledger, holds)/receipts/contexts/records; no volatileRoot.clock/market.',
        'writer_source': 'PaperRiskRepository.capture_source815 reads original verified physical snapshot: economiccut+policy canonicalbytes/eventID/auditsequence; actualriskpublicationID/revision/head+canonicalledger. No newvaluation/now/marketRoot/approval is read or issued.',
        'physical_preconditions': 'PaperRepository._capture_native_work1124 exactregisteredREAD/owner/backend/no unit. ActualWriter callback prohibits activeTX, fingerprints before/after, original_sync and riskgraph current_digest==owner._digest, then journal.capture_source. It retains actualphysicalresult plus exactriskpublication/economiccut pointers.',
        'postwriter_authority': 'NativeRiskcapture verifies actualbackend._returned and originalWork/current/publisher before consuming. Backend._current→PaperRepository._current_native_work681 additionally requires current SAMEactualriskpublication and financialcut refs, owner/backend and work.check. Actualreturned registry/source/Writer remains independently authenticated. A5-field Root comparison alone is NOT the complete read proof.',
        'volatile_siblings': 'Root.clock/market contain live source observations, but READ returns only committed NativePaperSourceV2 DATA. Replacing actualSystemClock/controller/owner/Settings/publisher/configuration is still prohibited. An updatedclock observation child is distinct from replacing the realClock owner.'},
    'checkpoint_trace': [
        'NativePaperWork.__init__ originalTask/owner/stamp exact; captures immutable actualRoot/actualClock/backend/config/publisher/kind in registered _WorkCapture; no rebase.',
        'NativePaperRiskRepository.capture_source_async clears prior sameTaskcfg observation via begin_native_read, checks originalpublisher/onework, issues READ.',
        'Runtime._capture checks actualRuntime/backend/owner and Work.check(caller=True), then original retained _observe arms one horizon beforequeue and drains physicaljob independently oncancel.',
        'Store._capture_native_work Work.check(caller=False), originalowner/physicalgraph/sourcechecks, post-source Work.check(caller=False), before/afterfingerprint, originalreturn registry and capturedeconomic/risk refs.',
        'Runtime afterawait Work.check(caller=True) and exactSourceV2; failure retains existing originalwithdraw/reap behavior.',
        'NativeRisk afterawait _issued/_returned/Work.check(caller=True)/publisher.check/backend._current, THEN optionalcfg.observe_native_read, then actualconsume/retire/deletework.',
        'cfg.observe_native_read authenticates issued READ, actualreturned/current backend and originalStore configuration_observation; that method repeats actualbackendcurrent/returned before retrieving optionalproof.',
        'cfg.observe strictsameTask/configepoch/record/deadline/proofroot/actualRoot predicate currently couples dataREAD to a fullRoot current-configuration observation.'
    ],
    'configuration_authority_coupling': {
        'store_proof': 'OriginalStore stores _NativeConfigurationObservation(work._before,epoch,record,deadline) ONLY after originalCore generation checks before/after. It never contains a laterRoot.',
        'existing_optional_absence': 'observe_native_read already returns without installing when activationrecord absent or originalStore proof absent; begin_native_read removes any older sameTask proof first.',
        'strict_root_grants': 'capture2452 requires actualRoot ISobserved.root plus sameTask/record/epoch/originalconfiguration/Clock/horizon. check_executable2627 requires observed.root ISdecisionwork._before plus canonicalV3/configuredlimits+controls/fees. These remain unchanged.',
        'new_boundary_if_authorized': 'A financial-data READ could return unchanged committedSource2 under volatile-onlyRoot change, while optionalcurrent-config proof staysABSENT. Authenticate all originalproof fields first, then decline ONLY the legitimate latestRoot!=originalwork._before case supported by a successful finance-safeREAD check. Never rebase proof.root/work._before or copy a laterRoot into grant.',
        'must_still_raise': 'Foreign/copiedwork/result, missingactualregistry, mismatchedpublication/economiccut, changedfinanceparts/digest, replacedconfig/owner/controller/realClock/Settings/publisher, wrongTask/deadline, malformedproof/foreignproofroot or record/epoch mismatch retain original failure and retirement behavior. Do not convert every cfgfailure into optionalabsence.'},
    'all_production_read_callers': [
        {'caller': 'RiskCollector._capture_native_paper inputs1796',
         'use': 'NativeSource2→originalprojection; rechecks repositoryidentity and currentAdmissionStamp, then reads currentbook/states/ledger. Increasing path later reads actualmarket/clock/fee sources, requires ACTIVEfees via cfg.capture. SourceDATA alone creates no permission.',
         'additional_fence': 'Engine._decide1374-80 and _redecide1672/1691-94 require SAMEfullRoot before judging/publishing or boundedretry. _retained_entry_root967-75 also strictfullRoot. All unchanged.'},
        {'caller': 'Currentdelivered f92 NativePaperPlans.inputs358 via defining-original capturedREAD method',
         'use': 'Does not consume returnedSource2 as admission; obtains cfgobservation as prerequisite. Captures actualRoot/configepoch/heldoriginalapproval beforeawait, then365 FULLRoot identity+sameTask/epoch/heldapproval/deadline checks before _build_planned.',
         'additional_fence': 'VolatilechangedRoot means returnsNone even if DATAREAD succeeds; missingcfg proof likewise cannot generate originalPlanFacts/ENTRY. Existingcurrent preparedloan/DECISION/ENTRYchecks staystrict.'}
    ],
    'remaining_test_goal': {
        'actual_fixture_budget': 'actual_initial_case inherits actual_core persisted exec.journal.db_timeout_ms and EXEC_REPORT_WAIT_MS = FUNCTIONAL_JOURNAL_WAIT_MS. It is functionalrealSystemClock provenance, not default500/1s throughput acceptance.',
        'existing_stable_positive': 'Samegenuine ACTIVEcase physicallyactivatesoriginalFULL and verifies ACTIVE/source/fees/ledger before entering livePAPERhub, preserving this earlier positive.',
        'after_final_read': 'FinaloriginalACTIVEtest asserts source.reservation_ledger==current.ledger AND cfg.capture().availability ACTIVE at800. A DATA-onlyREAD remedy can satisfy first but cannot promise second after volatileRoot change. Do not silently remove/lower the finalACTIVEoracle or describe the originalcase as closed by DATAreturn alone.',
        'explicit_debt': 'Genuinelycurrent configuration observation/approvedENTRY under runningmarket remains OPEN unless originalstrictsameRoot proof is actually obtained. EarlierACTIVEFULL+market/funding/data evidence is boundedcomponent evidence only.'},
    'smallest_reviewable_source_delta_if_authorized': {
        'risk_native_paper': 'NativePaperWork.check ONLYexactsealedREAD branch could compare current financial5-part prefix to capturedbefore while preserving everyother lifetime/owner/Task/config/realClock/horizon check and rejecting any READ accountedRoot misuse. All nonREAD kinds remain oldFULLRoot strict. Actualbackend physicalpublication/cut/return checks remain mandatory and unchanged.',
        'risk_paper_config': 'observe_native_read ONLY optionalobservation boundary: all originalproof/custody checks retained; actuallatestRoot different from originalcapturedRoot after successfulfinance-safeREAD means no installedcurrent-config observation. capture/check_executable untouched.',
        'no_other_product_edit': 'No Runtime/Writer/Store source/math/valuation/current-root rebase/retry/clock/marketproducer/fee/ENTRY/expiry/state/config-FULL changes proposed. Existing readonly _account_physical predicate is evidence of separatefinancialpart structure, not permission automatically reused.'},
    'meaningful_native_controls_proposed': [
        'Genuine GR1/S9/ACTIVE original owner; held originalPaperWriter before queuedREAD; after actualsealedREADregistered, run original boundhub publisher to produce a realmarketRoot successor. Releasequeue: require actualunchanged committedSource2/ledger/publication, repository/runtime open, originalphysicalretire/no DBwrites, same-readerTask cfgUNAVAILABLE/no staleproof. No property/donatedRoot positive.',
        'Sameoriginal stableREAD positive still requires originalcfgproof/currentRoot and ACTIVE. Keep actualstrictconfig capture/check_executable unchanged; later actualRootpublication invalidates it, no rebasing.',
        'Realoriginal NativePaperClockBundle.service.calibrate_adapter during gatedREAD, sameSystemClock owner/unchangedfinancialprefix: SourceDATA preserved, updatedclock child cannot mint cfg/ENTRYpermission. Source-onlycontract untilactualnativecontrol.',
        'Each financialpart negative (head value/books/receipts/contexts/records identity), backendriskpublication/economiccut/actualreturn substitution must still refuse; forgedsame-value copies are negative tamper controls, never positiveauthorities. Restoreoriginal fields and retain originalhealthycontrol.',
        'Actual READ sourceTask/controller/Clock/config/owner/Settings/deadline/foreignwork/close/cancel controls and physicaldebt remain enforced; currentREAD44 evidence reusable only where its inputs hold, affectedones rerun asqualified. No whole7/104replay or gatewaiver.',
        'DECISION/ENTRY/EXPIRY/STATE/config-FULL actualvolatileRoot mutation stillrefuses after preserving any actualphysicalcommit accounting; no READcomparison leak into thosekinds.'
    ],
    'source_status': 'NO_PRODUCT_EDIT; comparator592318 NOT_SELECTED_PENDING_MEANINGFUL_CAUSE. Need parent source/contractdisposition before any READguard/testsemanticchange or crossowner filelease.'
}
audit['artifact_preparation_error'] = 'First ignored report write at an excessively nested current-read-frontier/read-data-contract path raised FileNotFoundError, after source reads; no report or product change was claimed. This bounded report uses the existing shorter paper-read-v1 logical owner directory instead; no filesystem inventory/deletion or source-missing inference.'
p = Q / 'READ_SET_AND_AUTHORITY_PREFLIGHT_E11.json'
p.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(p)
print(hashlib.sha256(p.read_bytes()).hexdigest())
