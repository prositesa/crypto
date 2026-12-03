# Linux test runner of the project (task L1 of the Linux port, .cache/linux-design/PLAN.md).
#
# Built ONLY by scripts/linux_gate.py ("image" and "arm64"), never by hand. The build context is a
# temporary folder that holds this file and the two hash-pinned locks, nothing else (never the tree,
# whose .cache is large). The image tag is trader-linux-test[-arm64]:<sha12 of this file, the two
# locks and the base digest>, so a change of any of them builds a new image.
#
# BASE is the pinned python:3.14-slim-trixie manifest of one architecture (the digests live in
# scripts/linux_gate.py, BASE_DIGESTS): linux/amd64 for the gate, linux/arm64 (the router's base)
# for the spot check under emulation. Downloads during the build, all approved on 2026-10-15
# (readme-answers "Linux port approvals" and decision D1): the base image, the Debian package git
# (tests/unit/scaffold/test_layout.py asks git itself what .gitignore ignores) and the pinned wheels
# from PyPI, each checked against its hash (--require-hashes and --only-binary=:all: are set inside
# the locks). Nothing is resolved: --no-deps, exact pins only.
ARG BASE
FROM ${BASE}

# --compile for the gate image (every container run starts from this layer, so compiled bytecode
# saves time on every run), --no-compile for the arm64 image (compiling under emulation is slow).
ARG PIP_COMPILE=--compile

RUN apt-get update \
 && apt-get install -y --no-install-recommends git util-linux util-linux-extra \
 && rm -rf /var/lib/apt/lists/*

# Native FN18 controls load the original utility-generated BPF; missing tools fail the build.
RUN enosys --version \
 && setpriv --version \
 && enosys --list >/dev/null \
 && setpriv --help | grep -F -- --seccomp-filter >/dev/null

# uid 1000 is the uid of the trader account on the router as well. The mount points of the gate's
# volumes are created here, owned by that uid, so that a new docker volume starts with that owner.
RUN useradd --uid 1000 --user-group --create-home --shell /bin/sh tester \
 && install -d -o 1000 -g 1000 /opt/venv /opt/locks /work /work/.cache /work/.cache/hypothesis /scratch

COPY --chown=1000:1000 requirements.lock requirements-dev.lock /opt/locks/
USER 1000:1000

# The runtime lock first (it must install and pass pip check on its own), then the dev lock (the
# runtime lock plus the test and analysis tools).
RUN python -m venv /opt/venv \
 && /opt/venv/bin/python -m pip install --isolated --no-cache-dir --no-deps --require-hashes \
      --disable-pip-version-check ${PIP_COMPILE} -r /opt/locks/requirements.lock \
 && /opt/venv/bin/python -m pip check \
 && /opt/venv/bin/python -m pip install --isolated --no-cache-dir --no-deps --require-hashes \
      --disable-pip-version-check ${PIP_COMPILE} -r /opt/locks/requirements-dev.lock \
 && /opt/venv/bin/python -m pip check

ENV PATH=/opt/venv/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin \
    HOME=/home/tester
WORKDIR /work
