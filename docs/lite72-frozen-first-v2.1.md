# Lite-72 frozen-first v2.1

This is the versioned reference and data-access workflow. See
[v2.1 T1 results](leaderboards/lite72-v2.1/README.md) separately. The
[manifest](data/lite72-frozen-first-v2.1.json) fixes the
72 task IDs, upstream dataset and executor, T1 protocol, and frozen input
snapshot. Task 251 is included in place of 253.

| Mode | Data access |
| --- | --- |
| Default | 71 frozen tasks; only Task 219 uses live MAST HCV v3. It discovers the source and fetches its light curve, with no cached answer. |
| Optional | Task 264 may also run a separate live Pan-STARRS Crab cutout diagnostic. Its frozen result remains in the default 72. |

## Before downloading

Ask the maintainer for the versioned reference runner, its configuration
and launch command, the audited T1 supervisor and the private handoff format.
These are **not** provided by the planning script. Stop if any are missing.
Use the [v2.1 operator prompt](../LITE72_V21_AGENT_PROMPT.md).

Find `lite72-data-v2.1` in [Releases](https://github.com/Jiangxuejian/AstroVisBench-lite/releases).
If it is not public yet, wait. Download all four mirror parts (6.57 GB total),
`SHA256SUMS` and `lite72-v2.1-setup.zip`. Follow the ZIP’s `SETUP.md` to verify
and restore the data. Setup also downloads provider files and needs the extracted
[upstream environment](https://github.com/NSF-Simons-CosmicAI-Institute/AstroVisBench#environment-setup)
(about 46 GB to download if not already available). Do not substitute the
historical v2 bundle. Keep setup files and upstream notebooks operator-only.

## Operator workflow

1. Select the exact task IDs from the pinned upstream dataset. The code blocks
   below create the input and print the default plan; replace the two shell
   variables with your private source path and a new run directory.
2. Mount restored `frozen-data/files` read-only in the runner. Limit each
   solver session to the allowed inputs for its own stage.
3. Preflight both reference stages in the prepared runner. Use read-only
   frozen inputs and no general network access. Only the named public data
   requests pass through the [HCV](../scripts/live_hcv_v3.py) or optional
   [Pan-STARRS](../scripts/live_ps1_crab.py) broker. A broker is part of the
   execution environment, not a new tool for the model.
4. Review the report before generation or scoring. If Task 219 is
   unavailable, pause the required preflight; do not use a cached winner or
   drop a task. Record service timeouts, transport errors and outages
   separately from missing frozen inputs, notebook errors and model errors.
   Failures of the optional 264 diagnostic do not change the default result.

```sh
python scripts/select_lite72_subset.py --benchmark "$FULL_BENCHMARK_JSON" \
  --manifest docs/data/lite72-frozen-first-v2.1.json \
  --output "$RUN_DIR/selected_benchmark.json"
python scripts/lite72_v21_workflow.py
```

Now use the maintainer’s runner command to execute both reference stages
for all 72 workflows and write `$RUN_DIR/preflight-report.json`. **Do not**
use the printed plan as the report. Then validate the runner’s output:

```sh
python scripts/lite72_v21_workflow.py --check-report "$RUN_DIR/preflight-report.json"
```

Add `--with-ps1-live` when planning or reviewing a run that explicitly
includes the optional diagnostic. The public helper plans and checks
reports; it does not run the reference notebooks or submit scores.

Keep the original **prepare → generate → execute → judge → aggregate**
order and the existing [T1 limits](T1_PROTOCOL.md). Freeze candidates
before final execution and give every future compared run the same input
policy. The historical-data submission checker is not a v2.1 intake path.
Do not submit v2.1 results as historical v2.

## Submission

Arrange private v2.1 intake with the maintainer **before inference**. There
is no public v2.1 packager. Keep the manifest and input hashes, preflight
report, model and harness versions, T1 events, all 144 stage records (including
failures), frozen code and raw execution results with plots. Report network
failures separately. Review for secrets and send only the agreed evidence
privately. Leave judging to the maintainer.

## Reference check

The default preflight produced 72 plots; 71 tasks captured scientific
processing values, and Task 281 returned a function only. No missing
inputs or reference errors blocked execution. Task 219 had zero network
failures. Task 264's optional live pilot passed on follow-up; four earlier
Pan-STARRS timeouts are a separate infrastructure record, not model errors.
