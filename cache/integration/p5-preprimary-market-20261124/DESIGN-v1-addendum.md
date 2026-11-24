# DESIGN-v1 addendum — decode once

Read with immutable DESIGN-v1.md SHA406de8110b13e3bffd4fe9d872c0eb232b9c6ada7177dc1eb1f4f2b3c17b72d1.

Initial SETTINGS preflight checks only the actual installed machine's nonempty/no-order inventory and key purposes/states. Decode exact DispatchRecord values ONCE inside retained _check_settings_market_source after capture_source_async; reuse that mapping for source/context scope-key checks. Do not duplicate decoding at both start and retained constructor. Existing _market_pending_current/permission already protects original current machine/root/configuration while waiting.

No source edits. This refines proposal item2 without changing acceptance, publisher, deadlines or lease.
