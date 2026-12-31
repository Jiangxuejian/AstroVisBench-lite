# Documentation

For astronomers:

- [T1 Flex v1 — default for portable runs](T1-Flex-v1.md)
- [Results and score interpretation](index.md)
- [Dated leaderboard snapshots](leaderboards/README.md)
- [Lite-72 frozen-first v2.1 workflow and manifest](lite72-frozen-first-v2.1.md)
- [Download and prepare historical-data v2](lite72-data-release.md)
- [Run historical-data v2 with your agent](#run-historical-data-lite-72-v2)
- [T1: checks, revisions and final execution](T1_PROTOCOL.md)
- [Package and submit results for scoring](SUBMIT_RESULTS.md)

For reproducibility and maintenance:

- [Detailed methods and historical run records](lite72-v2-historical.md)
- [Execution and network-fairness audit](execution-fairness.md)
- [Data preparation notes](maintainer-data-notes.md)
- [Machine-readable scores and provenance](data/)
- [Archived v1 guide](archive/lite72-v1/README.md)

Folder map: `leaderboards/` holds frozen results; `data/` holds current public
score/evidence exports; `assets/` keeps compatibility figure URLs; `archive/`
holds superseded guides. Upstream workflow folders and `submission/` stay in
their original locations. Scientific data packages are distributed separately,
not copied into the documentation.

The v2.1 workflow is versioned separately from historical-data v2 runs.
Its input snapshot is not included in this repository update. GitHub Pages
hosting is not enabled; these pages are readable in the repository.

## Run historical-data Lite-72 v2

1. [Download and prepare the data](lite72-data-release.md).
2. Give your coordinating agent the [benchmark prompt](../LITE72_AGENT_PROMPT.md). New runs default to [T1](T1_PROTOCOL.md): bounded tool use with up to three candidate checks per stage.
3. [Package and submit your results](SUBMIT_RESULTS.md) for maintainer-side scoring. You do not need judge credentials.

Data downloads: [GitHub](https://github.com/Jiangxuejian/AstroVisBench-lite/releases/tag/lite72-data-20261109) · [GitLab](https://gitlab.zhejianglab.com/jiangxuejian/astrovisbench-lite/-/tree/data/lite72-20261109-curated-v1/lite72-data/20261109-curated-v1).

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
