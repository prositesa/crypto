from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); q=Path(__file__).resolve().parent
p=q/'installed-purpose-proposal-v1/run_installed_once.py'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='44ea5895d7ff7438efad66c5baed1f0e34deea5e678aab3368dfe981165e1e0c'
release={'status':'ROOT_RELEASES_ONE_ORIGINAL_INSTALLED_ARM_COMPONENT_ATTEMPT',
 'head':'859dd2cfff3fb5925b99cfb1a58686af33fd8a19','caller_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
 'packet_sha256':'4a125c232254b9487dd5bc737c22e01ad9a574b04f594307caa79f478f647e9a',
 'arm35_disposition_sha256':'a8a54a6ac866db27528829cbc0e2f6e39008210f6de5101c629f5529a0d5e408',
 'review':'Root independently reviewed whole fixed caller and final pin/self-guard delta. Closed original SDK target/Root control; no arguments/retry/cleanup/adoption interface. All source/index/ZIP/artifacts before/after, strict native oracle and owned retirement remain mandatory.',
 'scope':'ONE sbox-installed-role ARM maintenance component. Native actual Root and authenticated projected source/payload, inherited180-second timerfd3/pidfd/reap/fence/physical custody must prove themselves.',
 'raw_ARM35_outer_qualified':False,'old_run_retirement_accepted':False,'phase_accepted':False,'init_slot_or_final_image_accepted':False}
(q/'installed-purpose-proposal-v1/ROOT_ONE_ATTEMPT_RELEASE.json').write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('record',root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
status=('Actual native ARM35 passed strictly on859dd2cff: aarch64/Python3.14.8, no skips/deselection/failures, complete and run removed; raw log b539b732. '
 'Root reviewed unchanged official snapshot/SSH/test/cleanup chain and held2409 physical Git files/ZIP; original projection2408 intentionally excludes bootstrap.toml. '
 'The generic outer remains false/exit1 because the runner removes its temporary tar and the all-Git equality ignores that exclusion. No raw receipt is rewritten or absent transmitted-byte hash invented. '
 'Root bounded component disposition a8a54a6a accepts only those native namespace/command observations; no pytest-leg/Root/phase acceptance. '
 'Source/literal review0a3bb731 and genuine current packet4a125 remain qualified; initial wrong inventory digest is preserved UNQUALIFIED. '
 'Root now releases ONE exact original installed-role component caller SHA44ea5895, head859dd/ZIP32b71997, with one-attempt fence and all before/after/source/native Root180-second timerfd3/pidfd/reap/custody/strict oracle guards. '
 'See installed-purpose-proposal-v1/ROOT_ONE_ATTEMPT_RELEASE.json. It is not a successful run yet. No retry, old ownerless run adoption/cleanup or phase/deployment approval. '
 'PR142 full gate4531 remains separate and active. Current native result, full gates/integrated review/verified merges/release remain open.')
producer=('E11 has taken the actual IMAGE transport policy source from Root on existing PR131, claim-before-code branch d148cb31c; Root is independent reviewer. '
 'Exclusive source lease: supervisor_image.py and whole new test_image_channel_profile.py. '
 'The fixed Root0:1001 directory /run/trader-sbox-channel is0750; policy.json is0440. '
 'UID and E11 now share the frozen closed8 schema: trader.sbox-channel.policy.v1, UID-mode1010, fixed socket path, frame1000/max65536/Core6, only gate.read and stream.attach. '
 'Actual IMAGE native producer/held publication custody establishes provenance; no self-declared PID, slot, readiness, consent or GO-LIVE body claim. Genuine registered read timeout supplies the consumer connection cap, no default invented. '
 'Claim and successor are in .cache/p6-full-closure/native-image-channel-profile-20261107/. '
 'UID implements the disjoint native opener/config consumer; Claude owns the startup Store API. '
 'Prior maintenance Role native PASS af418182 remains historical bounded evidence, not acceptance of this new source. '
 'Meaningful source/native controls, integrated review, current full gates, verified merge and release/deploy remain open.')
record.update(root,head,'docs: record native namespace observations and release one exact installed purpose',[
('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |'),
('- **P6 actual sbox role bootstrap CURRENT','- **P6 actual sbox role bootstrap CURRENT (E11 source successor / Root01a187fc reviewer / win-naji; PR131 DRAFT):** '+producer),
('| P6 actual sbox role bootstrap |','| P6 actual sbox role bootstrap | E11 source successor / Root01a187fc reviewer / win-naji; PR131 DRAFT | '+producer+' |'),
],'- ROOT نجحت الفحوص المحددة على الراوتر، واعتمدت مراجعة أدلتها في حدودها؛ تجربة تشغيل الصلاحيات الواحدة جاهزة الآن للتنفيذ. مصدر ربط الخزنة يتقدم بالتوازي، وفحص التكامل الكامل مستمر؛ المراحل لم تُغلق بعد.',True)
