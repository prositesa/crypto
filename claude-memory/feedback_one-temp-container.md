---
name: one-temp-container
description: Every later check uses one temporary container that is deleted when it ends; remove extra containers once done with them
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-04T03:28:06.474Z
---

User, 2026-12-04 (mybot work): any later check runs in a single temporary container that is deleted when it finishes; extra containers I created and no longer need are to be deleted.

**Why:** leftover test containers and images piled up in Docker Desktop and on the router.

**How to apply:** `docker run --rm` with one at a time; remove my test images afterwards; after a router swap is verified, remove the previous container. Do not touch containers or images that Codex made. Related: [[mybot-restart]].
