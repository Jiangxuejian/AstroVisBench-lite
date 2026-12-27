# Leaderboard 20261227

![Combined AstroVisBench leaderboard](leaderboard.png)

[SVG](leaderboard.svg) · [Lite-72 v2.1 scores and judge details](../lite72-v2.1/README.md)
· [Historical scores and audit records](../20261101/correctv/README.md)

The figure adds Astra High, Sol High and Luna Max with Codex (T1) to the
historical figure. Higher CorrectV rows appear first. VIscore stays on its own
0–1 scale. Different benchmark versions, tools and judges make this a visual
comparison, not a controlled ranking. No scores were recalculated.

To rebuild the figure from the published score files, run from the repo root:

```bash
python scripts/build_leaderboard_assets.py \
  --v21-scores docs/leaderboards/lite72-v2.1/scores.json \
               docs/leaderboards/lite72-v2.1/scores-sol-high.json \
               docs/leaderboards/lite72-v2.1/scores-luna-max.json \
  --output-dir docs/leaderboards/20261227
```
