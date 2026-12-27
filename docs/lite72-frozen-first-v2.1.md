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

## Operator workflow

1. Select the exact task IDs from the pinned upstream dataset. The code blocks
   below create the input and print the default plan; replace the two shell
   variables with your private source path and a new run directory.
2. Obtain the matching frozen snapshot and audited execution environment
   separately. This GitHub update does **not** include those inputs. The existing
   [20261109 data bundle](lite72-data-release.md) is for historical-data v2;
   it is not the v2.1 snapshot.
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
# Check the report from the prepared operator's reference run:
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

## Reference check

The default preflight produced 72 plots; 71 tasks captured scientific
processing values, and Task 281 returned a function only. No missing
inputs or reference errors blocked execution. Task 219 had zero network
failures. Task 264's optional live pilot passed on follow-up; four earlier
Pan-STARRS timeouts are a separate infrastructure record, not model errors.
Data archives are not included in this workflow.
