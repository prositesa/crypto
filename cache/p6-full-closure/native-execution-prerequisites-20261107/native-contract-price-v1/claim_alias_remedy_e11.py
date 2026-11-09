from pathlib import Path
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-contract-price'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()=='dc75a5b43b395b678cd5497e48f80a4e54271786'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
hf=W/'docs/HANDOFF.md'
lines=hf.read_text(encoding='utf-8').splitlines(keepends=True)
now=[i for i,l in enumerate(lines) if l.startswith('E11 NATIVE CONTRACT PRICE SERIES-SLOT CURRENT_PG FREEZE:')]
row=[i for i,l in enumerate(lines) if l.startswith('| P5 native raw1m contract-price publication |')]
summary=[i for i,l in enumerate(lines) if l.startswith('- E11: مصدر سعر العقد الخام')]
assert len(now)==len(row)==len(summary)==1
lines[now[0]]='E11 NATIVE CONTRACT PRICE ALIAS REMEDY CLAIM: /root/e11_takeover / Root01a187fc / win-naji, SAME PR167/codex/p5-native-contract-price. Root explicit release: SAME integrated review PRICE-IR-01 P2 OPEN1 at sourceffdb/carrierdc75; INTEGRATED_REVIEW_FFDB_OPEN1_SOURCE_ONLY.json SHAa0a5dea23debe05e4e041e93bf3918f3836b5c934f702e9b7c95eae7cc8ec5e7 read full. Claim ONLY finite admin namespace alias identity guard from defining _CONTRACT_CLOCK_ROLES before existing _native_bundle_values/_nq_root_context, preserving old helper/ABI/legacy bodies. Whole new test extends both aliases before first consumer import on genuine original native graph +after real price binding, donor0/healthy restoration; original6 cases retained, new2 native children pending. Same Rule59 clarification/HF/source commit follows. No product edit yet at this claim. Old static8/PGffdbGREEN171CLEAN/inverses268+16 preserved; ALL6 oldnativeUNRUN/current newnativeUNRUN. NEXT actual remedy/statics/inverses/currentPG/freeze then SAME reviewer closure, Root alone nativequeue; no new review/phase claim. Normal sync retainedLOCK_HELD/mirrorsUNCONFIRMED/nooverride; one normal invocation after claim.\n'
lines[row[0]]='| P5 native raw1m contract-price publication | E11 /root/e11_takeover / SAME reviewer/Root native / win-naji | PRICE-IR-01 P2 OPEN1 finite admin clock aliases remedy CLAIMED before edit; originalsourceffdb/PG171CLEAN retained historical, allnativeUNRUN. Exact existing7source lease/newwhole controls; old helper/ABI/legacy math exact. NEXT code+sameLesson59+statics/inverses/currentPG/SAMEreview, no ownnative. |\n'
lines[summary[0]]='- E11: مراجعة مسودةPR167 حدّدت نقطة واحدة في ربط مراجع الساعة؛ إصلاحها محدد ومحجوز داخل نفس الفرع، مع ضوابط على المالك الأصلي قبل الاستيراد وبعد الربط. الفحوص السابقة محفوظة، والحالات الفعلية لم تعمل بعد.\n'
hf.write_text(''.join(lines),encoding='utf-8',newline='')
for args in (['diff','--check'],['add','docs/HANDOFF.md'],['commit','-m','Claim precise native-price clock alias remedy'],['push']):
    subprocess.run(['git',*args],cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip())
