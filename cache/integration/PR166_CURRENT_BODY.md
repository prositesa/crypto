SafeBox could not complete a native Root-owned initialization from its actual daemon/key owners and immutable pin records. Add the bounded initialization exchange, same-ledger binding verification, health dispatch, and native sbgk/bench key-owner source while preserving held startup when a required producer is absent.

Root initialization retains the intent/basis across retries, binds only the verified first SBOX_INIT ledger row, refuses re-genesis of existing bound state, closes descriptors before replying, and finalizes through a rechecked Root record. Key publications use fixed owned temporary paths, exact no-follow checks and no-replace publication; changed pins/keys or leftovers remain held/frozen. No private key cross-import or production credential movement is performed by this PR.

Current source is unfinished. Claude remains the sole branch writer. The FD7 private-read seam is in progress; the minimal workshop/bench first-start leaf requires its exact source proposal and implementation before runtime qualification. Production RouterOS container creation remains the user's act.

Validation currently records lint/types, portable checks, review remedies and exact manifest/kernel source checks only. The coherent native packet, ARM A/B, x86 affected architecture/gates, actual image UID/Root/FD controls and end-to-end initialization remain open. The branch also carries unmerged TRAIN7F dependency history; its whole gate and verified dependency integration must close before any merge.

This PR stays DRAFT with no auto-merge or Root exact-head merge acknowledgement. Full Phase 6, default startup, deployment and final acceptance are not complete. Root will schedule native tests against the coherent final FD7/bench source to avoid repeating superseded kernel controls.
