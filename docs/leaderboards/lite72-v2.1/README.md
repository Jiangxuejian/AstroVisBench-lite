# Lite-72 frozen-first v2.1 — T1 results

| Model + harness | Processing No Error | VIscore | Visualization No Error | CorrectV | Minor error | Major error | VisFail | Crash |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6.3 Astra High + Codex CLI 0.177.4 | 86.11% | 0.6933 | 100.00% | 41.20% | 35.65% | 18.98% | 4.17% | 0.00% |

Processing succeeded on 62 of 72 workflows; VIscore is the unweighted mean
over 52 eligible workflows. Visualization ran without crashing on all 72,
but three failed the one-plot requirement. CorrectV is 89 of 216 trial
outcomes. Of those 216 outcomes, 207 came from the judge and nine were
assigned VisFail by the executor's plot-count rule.

The solver requested `gpt-6.3-astra` at **high** effort. The judge used
the same model alias at **xhigh** effort, so this is not an independent
judge comparison. Immutable backend revisions were not disclosed. The
completed three-trial xhigh results are reported on their own.

[Machine-readable scores and provenance](scores.json) ·
[v2.1 workflow](../../lite72-frozen-first-v2.1.md)

This is a separate T1 result under the frozen-first v2.1 selection and
data policy: only Task 219 used a live data service; Task 264 used frozen
inputs. Do not pool this row with the historical v2 or Full-432 scores.
