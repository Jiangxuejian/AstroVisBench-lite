# Lite-72 frozen-first v2.1 — T1 results

| Model + harness | Processing No Error | VIscore | Visualization No Error | CorrectV | Minor error | Major error | VisFail | Crash |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6.3 Astra High + Codex CLI 0.177.4 | 86.11% | 0.6933 | 100.00% | 41.20% | 35.65% | 18.98% | 4.17% | 0.00% |
| GPT-6.2 Sol High + Codex CLI 0.177.4 | 75.00% | 0.6715 | 98.61% | 35.19% | 30.56% | 27.31% | 5.56% | 1.39% |
| Kimi K3.1 Pro High + Claude Code 2.1.358 | 75.00% | 0.6011 | 95.83% | 27.78% | 25.46% | 35.65% | 6.94% | 4.17% |
| GPT-6 Luna Max + Codex CLI 0.177.4 | 50.00% | 0.6593 | 88.89% | 20.83% | 32.87% | 28.24% | 6.94% | 11.11% |

Both no-error rates use all 72 workflows. Visualization No Error means the
code ran without crashing; a run can still fail the one-plot requirement
(VisFail). VIscore is the unweighted mean among eligible successful
processing runs: 52 for Astra, 45 each for Sol and Kimi, and 27 for Luna.

CorrectV and the other visualization categories use 216 outcomes per model
(three per workflow), including automatic VisFail and Crash outcomes.
Sol had 2 missing processing stages; Luna had 15 missing processing and
6 missing visualization stages. A missing result counts as a failure for
its stage, without credit for VIscore or a plot.

All four runs used `gpt-6.3-astra` at **xhigh** effort as judge. This is the
same alias as the Astra solver, which ran at **high** effort, so the Astra
result is not independently judged. Immutable backend revisions were not
disclosed. Kimi used Claude Code with native MCP tools and the Kimi Messages
API; Luna used revised tool examples. T1 limits were unchanged, but the
comparison does not isolate the model.

Machine-readable scores and provenance: [Astra](scores.json) ·
[Sol](scores-sol-high.json) · [Kimi](scores-kimi-k31-pro-high.json) · [Luna](scores-luna-max.json).

All four runs used the same [v2.1 selection and data policy](../../lite72-frozen-first-v2.1.md):
only Task 219 used a live data service; Task 264 used frozen inputs.
Do not pool these scores with historical v2 or Full-432 results.
