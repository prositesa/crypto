Enable the closed test-container selector for trader-test, trader-test2 and trader-test3 so Phase 5/6 jobs can use the three existing router containers. Keep the original default target and reject the production container.

The change includes scripts/linux_gate.py and both affected scaffold test files. Source is frozen at bbeffa526fff2daa0fa624097fb6529c1cdf1573 on the independently reauthored public bootstrap prerequisite. Current integrated review and qualified Linux acceptance are pending; previous results remain source-specific. No unfinished auto-merge is queued.
