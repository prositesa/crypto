from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-build'
raw_census = (N / 'IMAGE_STATIC_CENSUS.json').read_bytes()
assert hashlib.sha256(raw_census).hexdigest() == '56e6faf9e41356fd0e4d7d7ec73e80b8bc2e15c327dc0375149f82a3b99545ff'
census = json.loads(raw_census)
outer = json.loads((N / 'ROOT_CENSUS_OUTER_RESULT.json').read_bytes())
assert census['verdict'] == 'CENSUS_GREEN' and census['counts'] == {'PASS': 23, 'FAIL': 0, 'UNMEASURED': 0}
assert outer['exit'] == 0 and outer['all2512_RAW_before_after_exact']
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'NoS1/nativeRootroles/releasecredituntilactualresults.'
assert text.count(old) == 1
text = text.replace(old, 'ActualcorrectedS1 TERMINAL23PASS0FAIL0UNMEASURED/CENSUS_GREEN56e6faf9/all2512RAWheld/bff4producer; recorde78/newtar9d92/168741376/33contextfiles/31layers/606reviewedlayer/4lockedwheels+bootstrap167of167 bound, noimagecodeexecution. RootRELEASES UIDdisjoint P6finiteimageDATA rebind SAMEPR166authorWproject-status-remaining-dd262f exactc4: existing3control/testfiles only actualnewtarhash/bytes/R8/tableDATA/nativeoraclepins, noalgorithms/assertwaiver/functionmove/productchange. Preserveold52a/KIT; claimbranchBEFOREedit. Cachecurrentnewtables/KITsuccessor PREPARATIONonlyfromexistinggovernedrenderers afteractualsourceproof, noRootoperatorACK/transport/useract. Rootowns qualification/review/native/finalrelease.', 1)
old = 'E11S9 sameleaseongoing/full5/6OPEN/noClaudepoll/useract.'
assert text.count(old) == 1
text = text.replace(old, 'E11S9 SAMEclaimfiniteextraEOF-onlysrc/trader/risk/paper_prepared.py lease accepted afterRootsource-read: fixedzeroarg realdefiningcompletion intoalreadyloadedownednative_paper fornewSTATE _runtime_capture/_runtime_storage/_RuntimeMetadata.check+actualfixedmetadatahelperdependencies; strictoriginalwholeprefixRAWheld, beforegetter/callback Code/globals/closure/descriptor checks, early/foreign/duplicaterefusal+restore/no genericresolver/authorityregistry. Originalinitial/SYSTEM held; actualeffects/completedflatpositive/defaultService stillHOLD. Full5/6OPEN/noClaudepoll/useract.', 1)
lines = text.splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('| P6 SI9 authenticated initialization and recovery |')]
assert len(hits) == 1
lines[hits[0]] = '| P6 SI9 authenticated initialization and recovery | Root01a187fc / UID finite DATA rebind / win-naji | Currentc4 BUILD0/e78 newtar9d92/168741376 +correctedS1actual23PASS/56e6faf9/all2512RAWheld. Rootreleases UID existing3files finiteimage DATA/nativeAST rebind samePR166; originalmethods/assertions held, unique oldKITpreserving cachepreparation only. Rootcurrentqualification/KITreview/nativeRootroles/lifecycle/finalwholetrain/merge/release/full6OPEN; no transport. |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- نجحت اختبارات تصحيح المرحلة٦ الستة على Linux التطوير وعلى معمارية الراوتر')]
assert len(hits) == 1
lines[hits[0]] = '- اكتمل بناء حزمة حاوية الخزنة الحالية، ونجحت فحوص محتوياتها وبصماتها الـ٢٣ مع تطابق المصدر؛ اختبارات التصحيح الستة ناجحة على Linux التطوير والراوتر. التالي ربط أدوات الفحص والحزمة ببصماتها الجديدة ثم الربط والتشغيل والنشر والقبول؛ لم تُنقل الحزمة للراوتر بعد.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record qualified current image census and claim finite follow-up bindings'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
