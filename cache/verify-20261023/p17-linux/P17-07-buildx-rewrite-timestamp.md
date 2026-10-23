# P17-07 rewrite-timestamp with Docker Desktop's containerd store, and bit-identical rebuilds

- Plan line(s): .cache/p17-design/PLAN.md :1515, :1892
- Plan text: :1515 "rewrite-timestamp=true (UNVERIFIED on the Docker Desktop containerd store)"
- Question: Is rewrite-timestamp a supported option, and does it work with Docker Desktop's default builder and image store?
- Answer: rewrite-timestamp is a documented image-exporter option that rewrites file timestamps to SOURCE_DATE_EPOCH, available since BuildKit v0.13. Docker's docs also say the default "docker" driver does not support the oci and docker (tar) exporters; a docker-container (or other) builder is needed for those outputs. The containerd image store is Docker Desktop's default; no page states whether the docker driver honours rewrite-timestamp when loading into it. The current flow (deploy/router/README.md) is buildx --load followed by docker save.
- Sources (official; accessed 2026-10-23):
  - https://docs.docker.com/build/exporters/image-registry/
    Quote: "Rewrite the file timestamps to the SOURCE_DATE_EPOCH value."
  - https://raw.githubusercontent.com/moby/buildkit/master/docs/build-repro.md
    Quote: "The rewrite-timestamp option is available since BuildKit v0.13."
  - https://docs.docker.com/build/exporters/oci-docker/
    Quote: "The docker driver doesn't support these exporters. You must use docker-container or some other driver"
- Date: 2026-10-23
- Verdict: STILL UNVERIFIED (settled by FN30's two --no-cache builds on the laptop)
- What it changes in the plan: None to FN30's test. Documented fallback if the two builds differ: a docker-container builder on a pinned BuildKit v0.13 or later with --output type=oci (or type=docker),dest=<tar>,rewrite-timestamp=true instead of --load plus docker save (the builder image is one more pinned download).
