# Lite-72 frozen-first v2.1 — T1 results

Sorted by CorrectV across tracks.

| Model + harness | Processing No Error | VIscore | Visualization No Error | CorrectV | Minor error | Major error | VisFail | Crash |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Claude Opus 5.6 High + Claude Code 2.1.358](#t1-native "T1 Native") | 86.11% | 0.8011 | 98.61% | 44.44% | 31.02% | 23.15% | 0.00% | 1.39% |
| GPT-6.3 Astra High + Codex CLI 0.177.4 | 86.11% | 0.6933 | 100.00% | 41.20% | 35.65% | 18.98% | 4.17% | 0.00% |
| GPT-6.2 Sol High + Codex CLI 0.177.4 | 75.00% | 0.6715 | 98.61% | 35.19% | 30.56% | 27.31% | 5.56% | 1.39% |
| Kimi K3.1 Pro High + Claude Code 2.1.358 | 75.00% | 0.6011 | 95.83% | 27.78% | 25.46% | 35.65% | 6.94% | 4.17% |
| GPT-6 Luna Max + Codex CLI 0.177.4 | 50.00% | 0.6593 | 88.89% | 20.83% | 32.87% | 28.24% | 6.94% | 11.11% |
| Qwen4-35B-A3B UD-IQ4_XS + Codex CLI 0.177.4 | 47.22% | 0.8304 | 72.22% | 10.19% | 20.83% | 27.31% | 13.89% | 27.78% |

Both no-error rates use all 72 workflows. Visualization No Error means the
code ran without crashing; a run can still fail the one-plot requirement
(VisFail). VIscore is the unweighted mean among eligible successful
processing runs: 52 each for Opus and Astra, 45 each for Sol and Kimi, 27 for Luna and 28 for Qwen4.

CorrectV and the other visualization categories use 216 outcomes per model
(three per workflow), including automatic VisFail and Crash outcomes.
Sol and Qwen4 each had 2 missing processing stages; Luna had 15 missing processing and
6 missing visualization stages. A missing result counts as a failure for
its stage, without credit for VIscore or a plot.

All six runs used `gpt-6.3-astra` at **xhigh** effort as judge. This is the
same alias as the Astra solver, which ran at **high** effort, so the Astra
result is not independently judged. Immutable backend revisions were not
disclosed. Kimi used Claude Code with native MCP tools and the Kimi Messages
API; Luna used revised tool examples. Qwen4 ran locally with llama.cpp b13024
and thinking off, so no API cost is reported. Tool and budget enforcement
differ across tracks, so the comparison does not isolate the model.

Machine-readable scores and provenance: [Astra](scores.json) ·
[Sol](scores-sol-high.json) · [Kimi](scores-kimi-k31-pro-high.json) · [Luna](scores-luna-max.json) · [Qwen4](scores-qwen4-35b-a3b.json).

All six runs used the same [v2.1 selection](../../lite72-frozen-first-v2.1.md):
only Task 219 used a live data service; Task 264 used frozen inputs.
Do not pool these scores with historical v2 or Full-432 results.

## T1 Native

[Native 1.1.0](../../../native/README.md) requested High effort but could not verify
provider-side effort or token totals. Wall time averaged
256.7 seconds per task, including execution and excluding judging.

At [Anthropic’s output rate](https://platform.claude.com/docs/en/models/opus-5-6/overview)
of $20 per million tokens, the 42,396 observed output tokens cost $0.84792
in API equivalents across 144 tasks. This is a lower bound: only one session
reported final usage, and input and cache counts are unavailable.

The original submission passed 62/72 processing and 71/72 visualization tasks.
VIscore covers 52 eligible workflows. GPT-6.3 Astra (xhigh) judged 71 plots
three times, with three automatic crash outcomes: 96/216 were error-free.

Workflow 7 lacked a processing submission and counts as a failure. A separate
retry without the output token cap would give 63/72 (87.50%) and VIscore
0.8001 (n=53). Those figures are diagnostic only. All plot inputs matched the
original submission, so the retry does not affect visualization scores.
[Aggregate scores and provenance](scores-opus56-native.json).
