#!/bin/bash
# Export of trader-vps:0.1.2 and checks of the F2 fallback archive (docker-archive layout made by
# deploy/router/to_docker_archive.py). Files stay in .cache/router. The fallback is also built
# under a separate tag (CHECK) and loaded, so the tag trader-vps:0.1.2 is never replaced; that
# tag, its test container and the two check tars are removed at the end. Logs: v012/logs.
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.." || exit 2   # .cache/router
ROOT=/c/Users/NSDAA/CRYPTO
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
PY="$ROOT/.venv/Scripts/python.exe"
TOOL=C:/Users/NSDAA/CRYPTO/deploy/router/to_docker_archive.py   # a Windows path for Windows Python
IMG=trader-vps:0.1.2
CHECK=trader-vps-fallback-check:0.1.2
TAR=trader-vps-0.1.2-arm64.tar
FB=trader-vps-0.1.2-arm64-docker-archive.tar
FB2=fallback-repeat.tar
FBC=fallback-check.tar
L=v012/logs
OUT=$L/archive-results.txt
: > "$OUT"
PASS=0; FAIL=0
rec() { printf '%s %s %s\n' "$1" "$2" "$3" | tee -a "$OUT"; if [ "$2" = PASS ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi; }
check() { local id=$1 text=$2; shift 3; if "$@" >/dev/null 2>&1; then rec "$id" PASS "$text"; else rec "$id" FAIL "$text"; fi; }
note() { printf '   %s\n' "$*" | tee -a "$OUT"; }
size() { stat -c %s "$1"; }
sha() { sha256sum "$1" | cut -d' ' -f1; }

# --- the main archive --------------------------------------------------------------------------
"$D" save "$IMG" -o "$TAR"
sha "$TAR" | sed "s|\$| *.cache/router/$TAR|" > "$TAR.sha256"
note "$TAR: $(size "$TAR") bytes, sha256 $(sha "$TAR")"
note "image id (manifest): $("$D" image inspect -f '{{.Id}}' "$IMG")"
"$PY" -I scan_layers.py "$TAR" > $L/layer-scan-0.1.2.txt 2>&1
cat $L/layer-scan-0.1.2.txt | sed 's/^/   scan: /' | tee -a "$OUT"
check A01 "the main tar holds no key material (layer scan)" -- grep -q "suspicious non-directory names: none" $L/layer-scan-0.1.2.txt
check A02 "the main tar's config: linux arm64, entrypoint is the entrypoint script itself (no tini)" -- grep -q "config: linux arm64 [^ ]* entrypoint: \['/usr/local/sbin/trader-vps-entrypoint'\]$" $L/layer-scan-0.1.2.txt
# owners and modes of the StrictModes path and the persistent paths, in every layer of the tar
"$PY" -I v012/layer_dirs.py "$TAR" > $L/layer-dirs-0.1.2.txt 2>&1
sed 's/^/   dirs: /' $L/layer-dirs-0.1.2.txt | tee -a "$OUT"
bad=$(grep -E "^    '(\.|etc|etc/ssh|etc/ssh/authorized_keys)' " $L/layer-dirs-0.1.2.txt | grep -vc ' dir  0:0 0755$')
check A03 "in every layer, '.', etc, etc/ssh and etc/ssh/authorized_keys are 0:0 0755 dirs (others: $bad)" -- test "$bad" = 0
pk_old=$("$D" image inspect -f '{{index .RootFS.Layers 4}}' trader-vps:0.1.1 2>/dev/null)
pk_new=$("$D" image inspect -f '{{index .RootFS.Layers 4}}' "$IMG")
check A04 "the package layer is the one of 0.1.0 and 0.1.1, byte for byte ($pk_new)" -- test -n "$pk_old" -a "$pk_old" = "$pk_new"

# --- the fallback archive ----------------------------------------------------------------------
"$PY" -I "$TOOL" "$TAR" "$FB" "$IMG" > $L/fallback-convert.txt 2>&1
rc=$?
sed 's/^/   convert: /' $L/fallback-convert.txt | tee -a "$OUT"
check A10 "to_docker_archive.py converted the tar (exit $rc)" -- test "$rc" = 0
sha "$FB" | sed "s|\$| *.cache/router/$FB|" > "$FB.sha256"
note "$FB: $(size "$FB") bytes, sha256 $(sha "$FB")"
tar -tvf "$FB" > $L/fallback-listing.txt
check A11 "fallback layout: no OCI files (oci-layout, index.json, blobs/)" -- sh -c "test -s $L/fallback-listing.txt && ! grep -Eq ' (oci-layout|index.json|blobs/)' $L/fallback-listing.txt"
nl=$(grep -Ec ' [0-9a-f]{64}\.tar$' $L/fallback-listing.txt)
nj=$(grep -Ec ' [0-9a-f]{64}/json$' $L/fallback-listing.txt)
nv=$(grep -Ec ' [0-9a-f]{64}/VERSION$' $L/fallback-listing.txt)
nk=$(grep -Ec '^l.* [0-9a-f]{64}/layer.tar -> \.\./[0-9a-f]{64}\.tar$' $L/fallback-listing.txt)
check A12 "fallback layout: 8 layer tars, 8 legacy json/VERSION/layer.tar links ($nl $nj $nv $nk)" -- test "$nl $nj $nv $nk" = "8 8 8 8"
check A13 "fallback layout: <config>.json, manifest.json and repositories present" -- sh -c "grep -Eq ' [0-9a-f]{64}\.json$' $L/fallback-listing.txt && grep -q ' manifest.json$' $L/fallback-listing.txt && grep -q ' repositories$' $L/fallback-listing.txt"
first=$(tar -xOf "$FB" "$(grep -Eo '[0-9a-f]{64}\.tar$' $L/fallback-listing.txt | head -1)" | head -c 2 | od -An -tx1 | tr -d ' ')
check A14 "layers are uncompressed (first bytes are not gzip: $first)" -- test -n "$first" -a "$first" != 1f8b
"$PY" -I "$TOOL" "$TAR" "$FB2" "$IMG" > /dev/null 2>&1
check A15 "the same input gives a byte-identical fallback (deterministic)" -- test -s "$FB2" -a "$(sha "$FB")" = "$(sha "$FB2")"
note "repeat file to delete afterwards: .cache/router/$FB2"

# --- load test under a separate tag ------------------------------------------------------------
"$PY" -I "$TOOL" "$TAR" "$FBC" "$CHECK" > /dev/null 2>&1
note "check file to delete afterwards: .cache/router/$FBC"
"$D" rmi "$CHECK" >/dev/null 2>&1
ld=$("$D" load -i "$FBC" 2>&1 | tr '\n' ' ')
check A20 "docker load accepts the fallback ($ld)" -- sh -c "echo '$ld' | grep -q 'Loaded image: $CHECK'"
FMT='{{.Os}}/{{.Architecture}} {{json .RootFS.Layers}} {{json .Config.Entrypoint}} {{json .Config.Cmd}} {{json .Config.Env}} {{json .Config.Volumes}} {{json .Config.ExposedPorts}} {{.Config.StopSignal}} {{json .Config.Labels}} {{.Config.User}}'
a=$("$D" image inspect -f "$FMT" "$IMG"); b=$("$D" image inspect -f "$FMT" "$CHECK")
check A21 "loaded fallback: platform, layers, entrypoint, env, volumes, ports, stop signal, labels identical" -- test "$a" = "$b"
note "inspect: $a"
K=test-keys
"$D" rm -f -v fbcheck >/dev/null 2>&1
"$D" run -d --name fbcheck --platform linux/arm64 -p 127.0.0.1:2241:22 -e AUTHORIZED_KEY="$(cat $K/good_ed25519.pub)" "$CHECK" >/dev/null
for i in $(seq 1 45); do "$D" logs fbcheck 2>&1 | grep -q 'Server listening' && break; sleep 2; done
who=$(ssh -p 2241 -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=/dev/null -o StrictHostKeyChecking=no -o ConnectTimeout=30 -o LogLevel=ERROR -i $K/good_ed25519 trader@127.0.0.1 'whoami; python3 --version' 2>&1 | tr '\n' ' ')
check A22 "a container from the loaded fallback starts and trader logs in ($who)" -- sh -c "echo '$who' | grep -Eq '^trader Python 3\.14\.'"
"$D" rm -f -v fbcheck >/dev/null
"$D" rmi "$CHECK" >/dev/null
still=$("$D" image inspect -f '{{.Id}}' "$IMG" 2>&1)
check A23 "the check tag is removed and $IMG is untouched ($still)" -- sh -c "! '$D' image inspect '$CHECK' >/dev/null 2>&1 && '$D' image inspect '$IMG' >/dev/null 2>&1"
rm -f "$FB2" "$FBC"
check A24 "the two check tars are deleted ($FB2, $FBC)" -- test ! -e "$FB2" -a ! -e "$FBC"
printf 'TOTAL PASS=%s FAIL=%s\n' "$PASS" "$FAIL" | tee -a "$OUT"
