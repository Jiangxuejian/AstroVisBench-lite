# Lite-72 frozen-first v2.1 — operator prompt

Give this to the coordinator, **not** the evaluated model.

```text
Run Lite-72 frozen-first v2.1 as the operator. Read docs/lite72-frozen-first-v2.1.md,
docs/T1_PROTOCOL.md and submission/t1_protocol.json. Use only the pinned
docs/data/lite72-frozen-first-v2.1.json manifest. Never substitute historical v2.

Before downloading or spending tokens, confirm the exact model, harness,
resource approval, upstream JSON, new run directory, audited runner and
configuration, externally enforced T1 supervisor and private v2.1 handoff.
Stop and ask the maintainer for missing items. A prompt cannot enforce T1.

Follow the release SETUP.md and the guide’s selection and planning commands.
Verify hashes. Run both reference stages with the supplied runner and validate
its report with --check-report. Stop on failed preflight. Task 219 requires
live HCV v3 via the broker. Keep 264 frozen; a live diagnostic never replaces it.
Separate network outages, missing inputs, reference errors and model errors.

Use 144 independent solver sessions with original stage packets and T1 rules.
Keep operator files, reference answers and plots hidden; preserve the original
reference processing prelude in the visualization packet. Follow T1 exactly,
including check, retry, quota and freeze rules. Freeze all stages before final
execution. Never repair or retry code based on final results.

Preserve all evidence listed under Submission in the guide. Report coverage,
failures and deviations. Return local paths for private review. Do not run
judges, use package_lite72_submission.py or upload results automatically.
```
