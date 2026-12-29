"""Check the published score feed without access to private benchmark runs."""
from collections import Counter
import unittest

from build_site_metrics import ROOT, historical_scores, read


class SiteMetricsTests(unittest.TestCase):
    def test_adjusted_end_to_end_time(self):
        for row in read(ROOT / "site/metrics.json"):
            if "timing" not in row:
                self.assertNotIn("elapsed", row)
                continue
            t = row["elapsed"]
            self.assertGreaterEqual(t["generation_seconds"], t["active_generation_seconds"])
            self.assertGreater(t["execution_seconds"], 0)
            self.assertAlmostEqual(t["total_seconds"] - t["harness_wait_seconds"]
                                   - t["reference_wait_seconds"], t["adjusted_seconds"], delta=.002)
            self.assertAlmostEqual(t["generation_seconds"] + t["execution_seconds"],
                                   t["adjusted_seconds"], delta=.002)
            self.assertAlmostEqual(t["adjusted_seconds"]/144, t["adjusted_seconds_per_task"], delta=.001)

    def test_standard_api_estimates(self):
        for row in read(ROOT / "site/metrics.json"):
            if "timing" not in row:
                self.assertNotIn("pricing", row)
                continue
            rates = row["pricing"]["usd_per_million"]
            self.assertEqual(set(rates), {"uncached", "cached", "output"})
            for t in row["timing"].values():
                total = sum(t[k] * rate for k, rate in rates.items()) / 1e6
                self.assertAlmostEqual(total, t["estimated_usd"])
                self.assertAlmostEqual(total / t["n"], t["estimated_usd_per_task"])
            splits = sum(row["timing"][s]["estimated_usd"] for s in ("processing", "visualization"))
            self.assertAlmostEqual(splits, row["timing"]["all"]["estimated_usd"])

    def test_kimi_pro_uses_claude_code(self):
        rows = read(ROOT / "site/metrics.json")
        kimi, = [row for row in rows if row["name"] == "Kimi K3.1 Pro"]
        self.assertEqual((kimi["suite"], kimi["track"]), ("Lite-72 v2.1", "Claude Code · T1"))
        self.assertEqual(sum(kimi["trials"].values()), 216)
        self.assertEqual(sum(d["correct"] for d in kimi["domains"].values()), 60)
        for key in ("requests", "output", "cached", "uncached", "checks", "missing"):
            self.assertEqual(kimi["timing"]["all"][key],
                             sum(kimi["timing"][s][key] for s in ("processing", "visualization")))

    def test_k3_effort_uses_harness_observation(self):
        agent, = [r for r in historical_scores() if r["name"] == "Kimi K3" and r["suite"] == "Lite-72 v1"]
        self.assertEqual((agent["track"], agent["effort"]), ("Claude Code · T1", "High"))
        model = read(ROOT / agent["source"])["model"]
        self.assertEqual(model["reasoning_effort_target"], "low")
        self.assertEqual(sum(model["effort_evidence"]["sessions_by_version"].values()), 144)

    def test_historical_coverage(self):
        rows = list(historical_scores())
        self.assertEqual(Counter(r["suite"] for r in rows),
                         {"Full-432": 10, "Lite-72 v2": 1, "Lite-72 v1": 2})
        published = read(ROOT / "site/metrics.json")
        for name in ("Qwen3.8-27B Q4_K_M", "Kimi K3"):
            self.assertCountEqual([r["suite"] for r in published if r["name"] == name],
                                  ["Full-432", "Lite-72 v1"])
        for r in rows:
            self.assertEqual(published.count(r), 1)
            self.assertNotIn("timing", r)
            self.assertNotIn("domains", r)
            self.assertAlmostEqual(r["metrics"]["Crash %"] +
                                   r["metrics"]["Visualization No Error %"], 100)

    def test_public_sources_and_scores(self):
        for row in read(ROOT / "site/metrics.json"):
            source = ROOT / row["source"]
            self.assertTrue(source.is_file())
            if "timing" in row:
                self.assertEqual(row["metrics"], read(source)["metrics"])
                self.assertEqual(row["timing"]["all"]["n"], 2 * row["workflows"])
            self.assertLessEqual(row["metrics"]["VIscore"], 1)
            if row["track"] != "Published":
                self.assertAlmostEqual(sum(row["metrics"][k + " %"] for k in
                                           ("CorrectV", "MiE", "MaE", "VisFail", "Crash")), 100)
