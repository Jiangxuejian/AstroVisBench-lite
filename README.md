# AstroVisBench independent evaluations

## Start here

**[Download the Lite-72 v2.1 portable ZIP](https://github.com/Jiangxuejian/AstroVisBench-lite/releases/download/lite72-flex-v1/AstroVisBench-Lite72-T1-Flex-v1.zip)** · 72 workflows · 144 prompts

[T1 Flex v1](docs/T1-Flex-v1.md) is the default for the portable benchmark.
Use any agent or model on any OS. No installation or data download is needed
to generate answers. Local execution is optional.

| How to participate | What you need |
| --- | --- |
| T1 Flex · default | Unzip the prompts and return your Python answers. We handle final execution and judging. |
| [T1 Native](native/README.md) · Claude Code + Opus 5.6 High | Claude Pro, Linux or Linux VM, local data and sandbox |

Copy this prompt into your coding agent:

```text
Follow START_HERE.txt in the extracted ZIP using T1 Flex v1.
Confirm the agent and model. Start with task 001 (both stages) unless I
specify a different scope. You may check each stage up to three times.
If execution is unavailable, submit untested code and note why in run.txt.
Zip answers/ and stop. Ask before expanding to all 72 workflows.
```

Return the ZIP privately. Only complete pairs are evaluated.
[Maintainer instructions](scripts/portable.py) · Flex and Native runs are reported separately from [T1 Strict](docs/T1_PROTOCOL.md).

## TL;DR

- How well can AI analyse astronomical data and make scientifically correct plots?
- **Lite-72** tests 72 workflows: 72 analysis tasks and 72 visualization tasks, selected from the full 432-workflow benchmark.
- [Lite-72 v2.1 workflow](docs/lite72-frozen-first-v2.1.md) · [Results](docs/index.md) · [Historical v2 guide](docs/README.md#run-historical-data-lite-72-v2)

This fork adds independent evaluations and a lower-cost subset to
[AstroVisBench](https://github.com/NSF-Simons-CosmicAI-Institute/AstroVisBench).
It follows the original generation → execution → judging workflow and is not
the official leaderboard.

## Latest results — Lite-72 frozen-first v2.1

[Interactive leaderboard](https://jiangxuejian.github.io/AstroVisBench-lite/) ·
[Astronomy domains](https://jiangxuejian.github.io/AstroVisBench-lite/#domains) ·
[Task time and cost estimates](https://jiangxuejian.github.io/AstroVisBench-lite/#efficiency)

| Model + harness (T1 Strict) | Processing No Error | VIscore | Visualization No Error | CorrectV |
| --- | ---: | ---: | ---: | ---: |
| GPT-6.3 Astra High + Codex | 86.11% | 0.6933 | 100.00% | 41.20% |
| GPT-6.2 Sol High + Codex | 75.00% | 0.6715 | 98.61% | 35.19% |
| Kimi K3.1 Pro High + Claude Code | 75.00% | 0.6011 | 95.83% | 27.78% |
| GPT-6 Luna Max + Codex | 50.00% | 0.6593 | 88.89% | 20.83% |
| Qwen4-35B-A3B UD-IQ4_XS + Codex | 47.22% | 0.8304 | 72.22% | 10.19% |

**T1 Native · unranked:** [Claude Opus 5.6 High + Claude Code](docs/leaderboards/lite72-v2.1/README.md#t1-native)
scored **44.44% CorrectV**, 86.11% processing success, 0.8011 VIscore and 98.61% visualization success.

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

[Detailed methods and run records](docs/lite72-v2-historical.md) ·
[GitLab mirror](https://gitlab.zhejianglab.com/jiangxuejian/astrovisbench-lite/) ·
[Original paper](https://arxiv.org/abs/2505.20538) ·
[Official leaderboard](https://astrovisbench.github.io/)
