from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'pregate-private-history-fact-source-v1'


def git(*args, data=None, env=None):
    return subprocess.run(['git', '-C', str(R), *args], input=data, env=env,
                          capture_output=True, check=True).stdout


def out(*args, **kwargs):
    return git(*args, **kwargs).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


inputs = {
    'pregate-existing-history-metadata-provenance-v1/native155-chain-v1/RESULT.json': '7790adfdbbd57e7fd8e51330e9be07a2e20290db9e5200e9d368ebf26813cae4',
    'pregate-existing-history-metadata-provenance-v1/native155-chain-v1/FINAL_CAPTURE_PIN_CHECK.json': 'dddc4f64ab656de591f89f83110ae496f14e90fa41c32a2a9f83cf8f7d16524a',
    'pregate-existing-history-metadata-provenance-v1/independent-attestation-contract-review-v1/INDEPENDENT_HISTORICAL_ATTESTATION_CONTRACT_REVIEW.json': '8fb449f38415429bb89181d484f145ae8fd27a7629a58951d1104e884a31def5',
    'native201-source-oracle-red4-repair-v1/RESULT.json': '1fea14f56ec19275d0996dcefd55d350a471ec313e1312ae645f15ce27f3e83a',
    'native201-source-oracle-red4-repair-v1/AUTHOR_RESULT.json': '52e71f9df771bd6f6ed2328c899b4cc293f57ea40ee864cc0f5b91f9a160e2dd',
    'native201-source-oracle-red4-repair-v1/independent-test1-review-v1/RESULT.json': '62d20037753de8137235241558b3a96e90337be2dd2f5770ffb68bb0e6774846',
    'native201-source-oracle-red4-repair-v1/physical-integration-v1/RESULT.json': '64af0b014a901727766fc06b2aa87037bfd9fdec4c61dc02527cb10dd2470ac7',
    'paired-http-market-stream-cache-author-v1/repair-v3/independent-final-review-v1/RESULT.json': '1c7c2bf6d674946e17f752daa6f010090f0901ed791808ba558f846cd06572ef',
    'native-core-schema-export-proposal-v1/retained-startup-join-v1/author-v1/freeze-v3/independent-current-join3-review-v1/RESULT.json': 'a88094a80e05f992140414f2671b65b8bd5bc934602ad20039033be3ae015b9c',
    'native-core-schema-export-proposal-v1/physical-adoption-request-v1/FINAL_CHECKPOINT.json': '51c9bdae91aebe20349a33cc73cefd842fd333f167a0c0923cb531d84c5131a8',
}
for name, expected in inputs.items():
    assert sha((B / name).read_bytes()) == expected, name
tool_pins = {
    '_wf/claude-85437152/pregate.py': '42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9',
    '_wf/claude-85437152/self_oracle_guard.py': 'd01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58',
}
for name, expected in tool_pins.items():
    assert sha((R / name).read_bytes()) == expected
assert out('symbolic-ref', '--short', 'HEAD') == 'main'
old = out('rev-parse', 'HEAD')
assert out('ls-remote', 'origin', 'refs/heads/main').split()[0] == old
hp = R / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert git('show', old + ':docs/HANDOFF.md') == before
old_oid = out('rev-parse', old + ':docs/HANDOFF.md')
assert out('ls-files', '--stage', '--', 'docs/HANDOFF.md').split()[:3] == ['100644', old_oid, '0']
E.mkdir(exist_ok=False)
(E / 'PRE_CLAIM_REFUSAL_001.json').write_text(json.dumps({'status': 'STOPPED_BEFORE_WRITES_AT_LOCAL_REMOTE_MISMATCH', 'local': 'daf8751444577a9fc0951f5b81d5a7c6cf62381b', 'remote': '2991b88804edcd6f0d17d08b4fc5494b068b9e1c', 'resolution': 'Owner completed ordinary publication of same commit; no reset, discarded work or source modification'}, indent=2) + '\n', encoding='utf-8')
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {
    'at': stamp, 'status': 'PRIVATE_SOURCE_PREPARATION_CLAIM_BEFORE_EDIT_NOT_TOOL_ADOPTION',
    'owner': 'RootCodex01a1d35d-6f16 +p6_sse_fixture_fix source author /win-naji; P5 final contract coordinator; P8 shared-tool owner',
    'authority': 'Root-P5 explicit source preparation acceptance of independently reviewed attested-metadata contract8fb; no new user/product capability.',
    'inputs': inputs, 'upstream_tool_pins': tool_pins,
    'exact_write_root': str(E),
    'exact_source_paths': ['src/pregate.py', 'src/self_oracle_guard.py', 'src/historical_blob_fact.py', 'SOURCE_POLICY.json'],
    'exact_metadata_copies': ['data/native155-before.json', 'data/native155-after.json', 'data/native155-root-result.json', 'data/published-handoff.md', 'data/publication-proof.json'],
    'exact_control_paths': ['controls/check_private_history_policy.py'],
    'evidence_paths': 'New immutable checkpoints/results/proofs/controls logs under this same root only.',
    'permitted': 'Private fixed fork of exact42+d01 retaining all original checks and complete stale_of/default affected scope; one externally pinned historical digest fact only for exact prohibited oldOID, from published b612/a43 attestation chain. No caller-supplied expected map.',
    'guard_contract': [
        'Any current HEAD/index prohibited path or OID fails before materialization/status/content.',
        'Guard every git-show/blob/text/content-diff/batch reader by resolved immutable path/OID BEFORE IO; opaque historical digest queries alone may use validated fixed metadata fact.',
        'Unknown/missing/mismatched/uncovered fact or attempted prohibited byte read is nonzero HOLD; never skip a digest or narrow changed files/stale_of.',
        'Bind HEAD, default origin/main and resulting merge-base once to immutable OIDs before dependent queries; preserve actual default scope, never choose a convenient alternate base.',
        'Validate exact fixed metadata files/publication/hash/row/sourceOID/mode/size; historical execution-pin gap and old155 privacy/diagnostic limits remain explicit.',
        'Before/after tool/provider/data identity and fail-fast execution are mandatory; no source-map evaluation of product/tests.'
    ],
    'checks': 'Only compiler/AST and inert metadata/tool controls, including no-protected-reader, mapping tamper, stale-pin biting, alias/path and immutable-ref controls. Reuse unchanged oracle64/9 qualification; do not repeat product tests.',
    'forbidden': 'No shared tool write, project pre-gate/clone/Docker/router/SSH/network/product/test import, source Git/HF edits, old protected content/stat/hash, or adoption/merge/phase claims.',
    'next': 'Freeze source-policy/fork/data provenance/whole inverse and current inert controls; independent source review before any project PG release. Original Full203 continues unchanged.'
}
raw = (json.dumps(claim, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
(E / 'CLAIM.json').write_bytes(raw)
line = (f'ANSWER {stamp} TO ROOT / CODEX-P5 / P8: PREGATE_HISTORY_FACT_SOURCE_POLICY CURRENT '
        f'PRIVATE_SOURCE_CLAIM_BEFORE_EDIT {sha(raw)} atB/pregate-private-history-fact-source-v1. '
        'Root+p6_sse author ownsONLY fixedprivate42+d01 fork/src/historical_blob_fact.py/SOURCE_POLICY/data5/control1 asCLAIM; sharedP8tools unchanged. '
        'RootP5accepted SOURCEPREPARATION contract8fb of publishedb612/a43 historicalmetadata attestation; no claimoldcaptureexecutionpin/old155privacy/native acceptance. '
        'ExactoldOID digestfact only, externallypinned publication/record/source/mode/size; allbytesreaders guardbeforeIO/allaliases+OIDs/currentmetadata/defaultfrozenrefs, completeoriginalstale_of. '
        'Everymissing/mismatch/uncovered→nonzeroHOLD, no callerexpectedmap/skip/convenientbase. NEXT immutablepolicy/source/controls/inversereview beforeactualprojectPG/adoption. '
        'No projectclone/Docker/source/runtime/gate/merge/phaseacceptance underthisclaim; actualFull203 continues.')
ls = before.decode('utf-8').splitlines()
assert not any('PREGATE_HISTORY_FACT_SOURCE_POLICY CURRENT' in item for item in ls)
at = ls.index('## Now (current entries only)') + 1
ls[at:at] = ['', line, '']
updates = {
    'NATIVE_RELEASE_L10_PRODUCER_CURRENT': f'ANSWER {stamp} TO ROOT / CODEX-P5: NATIVE_RELEASE_L10_PRODUCER_CURRENT ACTUAL_ORACLE_RED4_TEST1_REPAIRED_SOURCE_COMMITTED_RUNTIME_UNRUN. BeforeeditHF2dbb89cc/claimd66 before7c4a; exact4literalfixa1c0/CP2d9/AUTHOR52e71/independentSOURCE_C062d20037 nowphysicallycommitted+pushedverified c1bea7fe0ca5aa20ea282d10a0fd38cf31c4aeb7/T382a90d8/2546, receipt64af0b014a901727766fc06b2aa87037bfd9fdec4c61dc02527cb10dd2470ac7. Other151fn/499asserts-decorators/product4550+8091held. Current42+d01 sourceoraclePASS6efc/inertsource4controls/Ruff-format-Mypy1PASS1da4; originalRED4/cachepathRuff641/stat-cachepre-integrationrefusal preserved. Final27fn58UNRUN. NEXT new exactsource-only manifest/diagnosticdispatcher qualification withoutretagoldPG89, coordinateP5priorityslot; formal5bhistory/default/native/cohort/wholegates/full6OPEN. No activeRootDocker/nativejob.',
    'PAIRED_HTTP_MARKET_STREAM CURRENT': f'ANSWER {stamp} TO ROOT / CODEX-P5: PAIRED_HTTP_MARKET_STREAM CURRENT FINAL_CACHE_SOURCE_REVIEW_CLOSED0_PHYSICAL13_PENDING. ExactCP7d918943a4b555e78843543c88f0bd639d9027982ee9063f5e0bc308603bc3d0; independentfinal1c7c2bf6d674946e17f752daa6f010090f0901ed791808ba558f846cd06572ef. OriginalfbOPEN4/0aOPEN1 preserved; fourproductionerror/lifetime/callbackfixes andrealrecorder/restoration nowSOURCE_C0. Ruff13/Mypy5 thenchangedtestRuff1/Mypy1 passed exact2041inputclosure;30unitUNRUN. Physicalpreparation184036aa fixesall13targets/eightdependencies/currentH6a27+Mbee1 andsourceoriginclassification, no unknownsourceorigin; no speculativel egacytestrepair: sharedfixturecollision is conditional, notactualRED. NEXT Rootclaimseparatesourcebranch from199, exact13install/currentmeaningfulchecks. Existingstaticassets/design/strictcustodyheld; fullpayload/UI/default/currentPG/native/wholegate/full6remainOPEN.',
    'CORE_SCHEMA_ROOT_READ_PROPOSAL CURRENT': f'ANSWER {stamp} TO ROOT / CODEX-P5: CORE_SCHEMA_ROOT_READ_PROPOSAL CURRENT FINAL_JOIN3_SOURCE_C0_PHYSICAL19_REQUEST_READY. CPbadd/source3 Runtime3e219/Bootstrap357d/test6da; sourceIRa88094a80e05f992140414f2671b65b8bd5bc934602ad20039033be3ae015b9c closedbounded, old20CP26514/IR0151 andApp/testapp/testRuntime held. Currentstatic3PASS/dd958/inverse3/old4held/new5UNRUN. ConcretephysicalrequestE/physical-adoption-request-v1 CP51c9bdae/requestc0549242/class871facc8 has22targets/19effectivewrites;15beforematches/3new/3held/onlyAGENTScontextjoin. All27selectedW633407/dependency5 held; no targetautojoin/physicalpermission orSource5/P5authoritychange. P5Bootstrapcustodyreturned andrequestdelivered; NEXT exactphysical19ownerrelease+contextualAGENTScompanion/currentchecks, default/native/gatesOPEN.'
}
for marker, text in updates.items():
    ids = [i for i, item in enumerate(ls) if item.startswith('ANSWER ') and marker in item]
    assert len(ids) == 1, (marker, len(ids))
    ls[ids[0]] = text.replace('speculativel egacy', 'speculativelegacy')
row = '| P6 private pre-gate historical metadata fact policy | Root+p6_sse sourceauthor /P5 coordinator/P8 sharedtoolowner /win-naji | CLAIMED beforecode. Private42+d01 fork+fixed publishedb612/a43 fact only; allreadersguarded/no bypass/defaultscopeheld. Source+inertcontrols+independentreview next; no sharedadoption/projectPG/phasecredit. |'
assert not any(item.startswith('| P6 private pre-gate historical metadata fact policy ') for item in ls)
at = next(i for i, item in enumerate(ls) if item.startswith('| P6 L10 bundle and manifest '))
ls.insert(at + 1, row)
row_updates = {
    '| P6 L10 bundle and manifest ': '| P6 L10 bundle and manifest | Root+p6_sse author /p6_disable independenttestreview /win-naji; Draft201 | Test1 a1c0/CP2d9/sourceC062d2/oracle+staticPASS nowcommittedc1bea7fe/T382a90d8/2546, receipt64af. Products4550/8091held;27fn58UNRUN. Newsource-onlymanifest/diagnosticqualification thenone-slotrun; formalhistoryPG/default/native/gatesOPEN. |',
    '| P6 paired HTTP market stream cache proposal ': '| P6 paired HTTP market stream cache proposal | Root+p6_paired author /p6_disable independentreview /win-naji | FinalCP7d918/SourceC01c7c; originalOPEN4/OPEN1held.30unitUNRUN/Ruff-MypyPASS. Exact13physicalprep1840 ready, conditionallegacyfixturedebt notRED. Rootnewsourceclaim/branch/install/currentchecks next; fullpayload/UI/full6OPEN. |',
    '| P6 Root-only Core schema read cache proposal ': '| P6 Root-only Core schema read cache proposal | Root+p6_http author /p6_disable delta reviewer /P5 physicalowner /win-naji | CPbadd/SourceC0a880/staticPASSdd958; old20/IR0151held. Physicalrequest51c9/c054 exact22targets/19writes, AGENTSonlycontextjoin;5newUNRUN. Ownerrelease+currentchecks/default/native/gatesOPEN. |',
}
for marker, value in row_updates.items():
    ids = [i for i, item in enumerate(ls) if item.startswith(marker)]
    assert len(ids) == 1, (marker, len(ids))
    ls[ids[0]] = value
ids = [i for i, item in enumerate(ls) if item.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
ls[ids[0]] = '- المرحلة٦ مفتوحة. أُغلقت مراجعتا مصدر ربط قواعد البيانات والبث؛ اختبارات التشغيل باقية. نُقل تصحيح توقعات اختبار الإصدار إلى فرعه بعد نجاح المراجعة والفحوص الثابتة؛ تشغيل٥٨حالة باقٍ. حُجز إصلاح خاص لفاحص التاريخ يعتمد بيانات موثقة ويحظر قراءة الملف القديم؛ لم يُعتمد أو يُشغّل على المشروع. بوابة٢٠٣ الشاملة مستمرة، وPAPER والتشغيل والقبول الكامل باقية.'
after = ('\n'.join(ls) + '\n').encode('utf-8')
(E / 'HF-before.md').write_bytes(before)
(E / 'HF-after.md').write_bytes(after)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_INDEX_FILE=str(E / 'metadata.index'))
git('read-tree', old, env=env)
oid = git('hash-object', '-w', '--stdin', data=after).decode().strip()
git('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md', env=env)
tree = out('write-tree', env=env)
assert out('diff-tree', '--no-commit-id', '--no-renames', '--name-only', '-r', old, tree) == 'docs/HANDOFF.md'
head = git('commit-tree', tree, '-p', old,
           data=b'Claim private history metadata policy and record reviewed Phase6 sources\n').decode().strip()
(E / 'CANDIDATE.json').write_text(json.dumps({'parent': old, 'head': head, 'tree': tree}, indent=2) + '\n', encoding='utf-8')
assert out('rev-parse', 'HEAD') == old and hp.read_bytes() == before
git('update-ref', 'refs/heads/main', head, old)
assert hp.read_bytes() == before
tmp = E / 'HF-install.tmp'
tmp.write_bytes(after)
os.replace(tmp, hp)
git('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
git('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/main')
assert out('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
result = {'at': stamp, 'status': 'CLAIM_BEFORE_SOURCE_MAIN_COMMITTED_REMOTE_VERIFIED',
          'parent': old, 'head': head, 'tree': tree, 'claim_sha256': sha(raw),
          'physical_or_shared_tool_edit': False, 'project_PG_or_runtime_started': False,
          'main_HF_custody': 'RETURNED_TO_P5_AND_COORDINATED_OWNERS'}
rr = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(rr)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(rr), flush=True)
