# AstroVisBench independent evaluations

## Start here

Any coding agent can help with setup. The public [T1 Native harness](native/README.md) currently benchmarks Claude Code only.

| Agent under test | T1 Native support |
| --- | --- |
| Claude Code + Opus 5.6 High | Experimental · Claude Pro login, no API key · Linux, WSL2 or Linux VM |
| Codex, Gemini CLI, Kimi Code and others | Not yet supported · each needs a Native adapter |

Copy this prompt into your coding agent:

```text
Help me set up AstroVisBench Lite-72 v2.1 using T1 Native.
Read https://github.com/Jiangxuejian/AstroVisBench-lite/blob/main/native/README.md
Confirm which agent and model I want to test. If unsupported, stop and explain.
Check my environment and ask before large downloads or subscription use.
Run probe-only first, then prepare the data and run the reference checks.
Report any blockers and wait for my approval before benchmark generation.
```

Native results are separate from the [T1 Strict leaderboard](docs/leaderboards/lite72-v2.1/README.md).

## TL;DR

- How well can AI analyse astronomical data and make scientifically correct plots?
- **Lite-72** tests 72 workflows: 72 analysis tasks and 72 visualization tasks, selected from the full 432-workflow benchmark.
- [Lite-72 v2.1 workflow](docs/lite72-frozen-first-v2.1.md) · [Results](docs/index.md) · [Historical v2 data (~9.9 GB)](docs/lite72-data-release.md)

This fork adds independent evaluations and a lower-cost subset to
[AstroVisBench](https://github.com/NSF-Simons-CosmicAI-Institute/AstroVisBench).
It follows the original generation → execution → judging workflow and is not
the official leaderboard.

## Latest results — Lite-72 frozen-first v2.1

[Interactive leaderboard](https://jiangxuejian.github.io/AstroVisBench-lite/) ·
[Astronomy domains](https://jiangxuejian.github.io/AstroVisBench-lite/#domains) ·
[Task time and cost estimates](https://jiangxuejian.github.io/AstroVisBench-lite/#efficiency)

| Model + harness (T1) | Processing No Error | VIscore | Visualization No Error | CorrectV |
| --- | ---: | ---: | ---: | ---: |
| GPT-6.3 Astra High + Codex | 86.11% | 0.6933 | 100.00% | 41.20% |
| GPT-6.2 Sol High + Codex | 75.00% | 0.6715 | 98.61% | 35.19% |
| Kimi K3.1 Pro High + Claude Code | 75.00% | 0.6011 | 95.83% | 27.78% |
| GPT-6 Luna Max + Codex | 50.00% | 0.6593 | 88.89% | 20.83% |
| Qwen4-35B-A3B UD-IQ4_XS + Codex | 47.22% | 0.8304 | 72.22% | 10.19% |

[Full v2.1 scores and judge details](docs/leaderboards/lite72-v2.1/README.md).

## Leaderboard — 20261227

![AstroVisBench model comparison, including the three Lite-72 v2.1 GPT runs](docs/leaderboards/20261227/leaderboard.png)

[SVG and score sources](docs/leaderboards/20261227/README.md)
· [Historical 20261101 snapshot](docs/leaderboards/20261101/correctv/README.md)
· [All versions](docs/leaderboards/README.md).

**CorrectV** is the percentage of all visualization tasks judged free of errors.
A program that runs successfully is not necessarily scientifically correct.
**VIscore** (separate right-hand panel, 0–1) measures agreement with reference
data products among eligible successful processing runs. Higher is better.
Reference coverage is incomplete, so these historical VI scores remain provisional.

Models are sorted by **CorrectV only**, highest first. VIscore is shown
separately and does not affect the order.

Full-benchmark and Lite runs differ in tasks, tools and judging; this is not
a controlled ranking. `(lite-bench v2.1)` marks the frozen-first subset.
The historical Qwen3.8 recovery run includes extra attempts.
See the [tables, metric definitions and limitations](docs/index.md).

## Run Lite-72 frozen-first v2.1

For a Claude Pro subscription, see [T1 Native (experimental)](native/README.md).
Native runs report observable usage separately and are not eligible for T1 Strict scores.

[Manifest](docs/data/lite72-frozen-first-v2.1.json) · [Operator guide](docs/lite72-frozen-first-v2.1.md)

1. Ask the maintainer for the audited v2.1 runner, T1 supervisor and submission instructions before starting. The repository alone cannot run controlled T1.
2. Look for `lite72-data-v2.1` in [GitHub Releases](https://github.com/Jiangxuejian/AstroVisBench-lite/releases). If absent, wait for publication. Follow `SETUP.md` in the setup ZIP. The 6.57 GB mirror is **not** the entire dataset.
3. Give your coordinator the [v2.1 operator prompt](LITE72_V21_AGENT_PROMPT.md). Preflight both stages before generation. Only Task 219 requires live data during the run; Task 264’s live check is optional.

Do not use the historical v2 bundle or packager for v2.1.

## Run historical-data Lite-72 v2

1. [Download and prepare the data](docs/lite72-data-release.md).
2. Give your coordinating agent the [benchmark prompt](LITE72_AGENT_PROMPT.md). New runs default to [T1](docs/T1_PROTOCOL.md): bounded tool use with up to three candidate checks per stage.
3. [Package and submit your results](docs/SUBMIT_RESULTS.md) for maintainer-side scoring. You do not need judge credentials.

Data downloads: [GitHub](https://github.com/Jiangxuejian/AstroVisBench/releases/tag/lite72-data-20261109) · [GitLab](https://gitlab.zhejianglab.com/jiangxuejian/astrovisbench-lite/-/tree/data/lite72-20261109-curated-v1/lite72-data/20261109-curated-v1).

T1 requires verified external controls; otherwise stop and ask. No-tool T0 or
unverified agent-pilot runs require explicit selection and separate reporting.
T1 allows up to three provider-error retries per stage within existing budgets,
and resumption after quota resets. Documented quota/backoff waits do not consume
stage time; unknown failure usage is conservatively charged, never assumed zero.

Lite-72 spans spectroscopy, photometry, imaging, time series, cosmology and
simulation/modeling, using provisional notebook-family labels. It is a fixed
sample, not a replacement for the full benchmark.

Some historical-data v2 tasks still need online services. Keep reference
solutions hidden from the evaluated model. The old shared data include a
compact NIRISS variant and should not be used as the v2.1 input snapshot.

[Detailed methods and run records](docs/lite72-v2-historical.md) ·
[GitLab mirror](https://gitlab.zhejianglab.com/jiangxuejian/astrovisbench-lite/) ·
[Original paper](https://arxiv.org/abs/2505.20538) ·
[Official leaderboard](https://astrovisbench.github.io/)
