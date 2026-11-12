The retained AnyIO transport preparation checks assumed Windows fixture paths. This carrier runs the same 20 model cases on Linux through a strict typed pytest wrapper, with six hash-pinned public DATA fixtures and explicit scratch-path bindings. Original helper/deployer bytes and all 20 method ASTs remain unchanged; real transport, resolver, product locks and gate tools are unchanged.

Based on qualified resolver source `6c8fe9bc8b31f61f87768e94b0069b0bd38a5519`. The wrapper passes default Ruff, format and strict Mypy. All 20 runtime cases are **UNRUN_PENDING_LINUX**; the untyped DATA fixtures are not claimed type-checked. This draft is not operational qualification or merge-ready.

Frozen carrier: `d480041a77a10e9822cc983cc5f3be3cba538340`, tree `8bae5e45bb860775238b1aaa5c34194934c9a79e`, 2,496 public entries. Root owns current pre-gate, source review and the original Linux runner dispatch. No Windows tests, remote actions or actual dependency resolution were performed.
