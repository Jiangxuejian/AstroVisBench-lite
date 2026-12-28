# Updating the Lite-72 v2.1 site

The [public site](https://jiangxuejian.github.io/AstroVisBench-lite/) is plain HTML, CSS and JavaScript. GitHub Pages serves the root of `gh-pages`, which contains only the contents of `site/`.

1. Add the public score record in `docs/leaderboards/lite72-v2.1/` and register its filename and label in `scripts/build_site_metrics.py`. Use this exporter only for the same T1 protocol, CLI, selection, six notebook families and three-trial Astra xhigh judge. Review the comparison notes and dates with each release.
2. With the private runs on local disk, run `python scripts/build_site_metrics.py /path/to/runs`. It checks the score summary, execution fingerprint, trial counts, task coverage and token ledger before writing `site/metrics.json`. Never copy individual tasks, credentials, prompts or logs into the site.
3. Preview with `python -m http.server 8496 --bind 127.0.0.1 --directory site`. Review the aggregates, desktop and mobile layouts, and calculator. Commit the reviewed changes to main, push main, then use `git subtree push --prefix site origin gh-pages` from a full checkout. Never force-push if the branch has moved.

Timing uses ledger `elapsed_seconds` for each generation stage. One task is one processing or visualization stage. All stages count, including missing submissions. P90 uses the nearest rank. Price estimates use verified request totals: (uncached input × rate + cached input × rate + output × rate) / 1,000,000, divided by the number of tasks for the per-task estimate. Cached tokens are subtracted from total input before charging uncached rates. No default prices or billed costs are assumed.
