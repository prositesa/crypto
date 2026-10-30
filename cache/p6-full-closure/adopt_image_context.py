import hashlib
import json
import pathlib
import subprocess

root = pathlib.Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
evidence = root / ".cache/p6-full-closure/image-context-v1"
ready = json.loads((evidence / "ready-static.json").read_text(encoding="utf-8"))
for name, sha in ready["owned_new_files"].items():
    raw = (repo / name).read_bytes()
    assert b"\r\n" not in raw and hashlib.sha256(raw).hexdigest() == sha, name
for name, sha in ready["qualified_inputs_unchanged"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == sha, name

docker = repo / "deploy/router/Dockerfile"
old_docker = docker.read_text(encoding="utf-8")
marker = "COPY --chmod=0644 brain_startup.py /usr/local/lib/trader-vps/\n"
assert old_docker.count(marker) == 1
assert "COPY --chmod=0444 safe-box-wheels/" not in old_docker
docker.write_text(old_docker.replace(marker, marker + "# The generated frozen context admits only the four hash-locked SafeBox wheels.\n# Its lock stays audit DATA; the loader reads the signed release's own lock.\nCOPY --chmod=0444 safe-box-wheels/*.whl /opt/wheels/safebox/\n"), encoding="utf-8", newline="\n")

ignore = repo / "deploy/router/.dockerignore"
old_ignore = ignore.read_text(encoding="utf-8")
assert old_ignore.startswith("# Build context MUST be deploy/router, never the project/cache/home.\n")
new_ignore = old_ignore.replace("# Build context MUST be deploy/router, never the project/cache/home.", "# Build only the validated generated context, never the project/cache/home.", 1)
new_ignore += "!safe-box-wheels/\n!safe-box-wheels/*.whl\n!safe-box-wheels/safebox.lock\n"
ignore.write_text(new_ignore, encoding="utf-8", newline="\n")

readme = repo / "deploy/router/README.md"
old_readme = readme.read_text(encoding="utf-8")
old = "Build context is ONLY deploy/router. No project cache, home, secret or credentials\nbelongs in that context. No new image build, router transfer or C1-C7 acceptance\nis claimed by this source packet."
new = "Build context is the new directory produced by `scripts/deploy/build_image_context.py`\nfrom a frozen tracked snapshot and the four existing hash-locked ARM SafeBox wheels.\nIt admits only the reviewed router files and those wheel bytes. No project cache,\nhome, secret or credentials enters the context. This source and context DATA do\nnot establish a built image, router transfer or C1-C7 acceptance."
assert old_readme.count(old) == 1
new_readme = old_readme.replace(old, new, 1)
old = "## Build and export (from the project root, Docker Desktop with buildx)\n\n    docker buildx build --platform linux/arm64 --provenance=false --sbom=false --load -t trader-vps:0.1.2 deploy/router\n"
new = """## Prepare the current offline image context

Use an already frozen, verified tracked source directory and its JSON inventory
(`head` and `files`, optionally `archive_sha256`, as in the L10 bundle snapshot).
The wheelhouse must contain exactly the four approved `deps/locks/safebox.lock`
ARM wheels. Context preparation executes no wheel or ARM binary and installs
nothing. It rechecks every frozen file and wheel before and after copying;
an existing output directory, a link, a changed input or an extra wheel refuses.

    C:/Python314/python.exe -I scripts/deploy/build_image_context.py --source <frozen-source> --inventory <frozen-inventory.json> --wheelhouse <locked-arm-wheelhouse> --output <new-image-context> --platform manylinux_2_41_aarch64

`context-manifest.json` records the source identity and exact output hashes.
The Dockerfile copies only the four `.whl` files into root-owned
`/opt/wheels/safebox` as 0444. It keeps the audit lock outside that runtime
directory: the SafeBox loader installs offline from the signed release's own
verified lock, and refuses any non-wheel entry in its wheel directory.

After the required image and phase checks qualify the exact source, build with
that generated directory as the context. Product ARM tests run on `trader-test`;
this preparation step supplies no emulated test or deployment acceptance.

## Historical 0.1.2 build and export (2026-10-15)

The following commands and hashes document the old image. The current 0.2.1
source requires the generated offline context described above.

    docker buildx build --platform linux/arm64 --provenance=false --sbom=false --load -t trader-vps:0.1.2 deploy/router
"""
assert new_readme.count(old) == 1
readme.write_text(new_readme.replace(old, new, 1), encoding="utf-8", newline="\n")

handoff = repo / "docs/HANDOFF.md"
lines = handoff.read_text(encoding="utf-8").splitlines()
ix = next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix] += " ADOPTED exactimagecontext2 tool3465af2b/test9fac01a1 staticGREEN/new47literalcases/nativeUNRUN; ONLYARMTarget, deterministic15router+4lockedwheels+lock+manifest, noGit/home/cache/privateinputs. ROOTDockerCOPYonly4whlsroot0444into/opt/wheels/safebox (lockNOTinruntimedir), exactdockerignorewheelallowlist+READMEcurrentgeneratedcontext/historical0.1.2. ActualfrozenARMcontextqualification/new47nativeNEXT, nobuild/install/ARMexecution/deploy acceptance."
first = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first] = "- 2026-10-30: حُفظت أداة سياق صورة الراوتر وربط نسخ الحزم الأربع المقفلة فقط داخل الصورة. فحوص المصدر ناجحة؛ يتبعها فحص الحالات الجديدة والتحقق من السياق بالحزم الفعلية. نجاح٦٢للإيصال محفوظ؛ المرحلة كاملة وقبول الراوتر والنشر مفتوحة."
row = "| P6 deterministic offline ARM image context | ROOT01a187fc / win-naji; integratedPR48 | Exact2source staticGREEN/tool3465af2b/test9fac01a1, new47literalcases/nativeUNRUN. DockerCOPIESonly4whls0444/no lockinruntimedir, narrowallowlist; realfrozenARMcontext qualificationNEXT. No imagebuild/ARMexecution/target/deployment/full6acceptance. |"
assert not any(line.startswith("| P6 deterministic offline ARM image context |") for line in lines)
ix = next(i for i,line in enumerate(lines) if line.startswith("| P6 full offline SafeBox release runtime qualification |"))
lines.insert(ix+1, row)
handoff.write_text("\n".join(lines)+"\n", encoding="utf-8", newline="\n")
(evidence / "root-adoption.json").write_text(json.dumps({"source":ready["owned_new_files"],"root_glue_sha256":{p.relative_to(repo).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (docker,ignore,readme)},"preimages_sha256":{"Dockerfile":hashlib.sha256(old_docker.encode()).hexdigest(),"dockerignore":hashlib.sha256(old_ignore.encode()).hexdigest(),"README":hashlib.sha256(old_readme.encode()).hexdigest()},"native":"UNRUN","context":"UNRUN","image_build":"UNRUN"},indent=2)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add",*ready["owned_new_files"],"deploy/router/Dockerfile","deploy/router/.dockerignore","deploy/router/README.md","docs/HANDOFF.md"],["git","commit","-m","feat(p6): assemble verified offline ARM image contexts"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
