"""Check the published score feed without access to private benchmark runs."""
from collections import Counter
import unittest

from build_site_metrics import ROOT, historical_scores, native_opus, read


class SiteMetricsTests(unittest.TestCase):
    def test_native_opus_is_ranked_and_excludes_uncapped_retry(self):
        rows = read(ROOT / "site/metrics.json")
        row, = [r for r in rows if r["name"] == "Claude Opus 5.6"]
        self.assertEqual(row, native_opus())
        self.assertNotIn("ranked", row)
        self.assertFalse(read(ROOT / row["source"])["strict_eligible"])
        self.assertEqual(row["track"], "Claude Code · T1 Native")
        self.assertNotIn("pricing", row)
        scenario = row["cost_scenario"]
        self.assertEqual(scenario["basis"], "assumed_tokens")
        self.assertEqual(scenario["model_id"], "claude-opus-5-6")
        self.assertEqual(row["observed"]["sessions_with_final_usage"], 1)
        self.assertEqual(row["observed"]["output_tokens"], 42396)
        self.assertEqual(sum(scenario["assumed_tokens"].values()), 5_300_000)
        self.assertAlmostEqual(scenario["scenario_usd"], 19.30)
        self.assertEqual(scenario["plausible_run_usd"], [10, 40])
        self.assertEqual(scenario["usd"], 20)
        self.assertAlmostEqual(scenario["usd_per_task"], 20 / 144)
        self.assertEqual(row["eligible"], 52)
        self.assertAlmostEqual(row["metrics"]["Processing No Error %"], 100 * 62 / 72)
        self.assertAlmostEqual(row["metrics"]["CorrectV %"], 100 * 96 / 216)
        self.assertAlmostEqual(row["metrics"]["Visualization No Error %"], 100 * 71 / 72)
        self.assertAlmostEqual(row["metrics"]["VIscore"], 0.8010531135531136)
        self.assertAlmostEqual(row["observed"]["seconds_per_task"], row["observed"]["wall_seconds"]/144, places=3)

    def test_adjusted_end_to_end_time(self):
        for row in read(ROOT / "site/metrics.json"):
            if "timing" not in row:
                self.assertNotIn("elapsed", row)
                continue
            t = row["elapsed"]
            n = 2 * row["workflows"]
            if t.get("reconstructed"):
                self.assertIn(row["name"], {"GPT-6 Astra Medium", "Kimi K3"})
                self.assertIsNone(t["total_seconds"])
                self.assertAlmostEqual(t["generation_seconds"] / n, row["timing"]["all"]["mean"], delta=.001)
            else:
                self.assertGreaterEqual(t["generation_seconds"], t["active_generation_seconds"])
                self.assertAlmostEqual(t["total_seconds"] - t["harness_wait_seconds"]
                                       - t["reference_wait_seconds"], t["adjusted_seconds"], delta=.002)
            self.assertGreater(t["execution_seconds"], 0)
            self.assertAlmostEqual(t["generation_seconds"] + t["execution_seconds"],
                                   t["adjusted_seconds"], delta=.002)
            self.assertAlmostEqual(t["adjusted_seconds"]/n, t["adjusted_seconds_per_task"], delta=.001)

    def test_standard_api_estimates(self):
        for row in read(ROOT / "site/metrics.json"):
            if "timing" not in row:
                self.assertNotIn("pricing", row)
                continue
            if row["pricing"] is None:
                self.assertTrue(read(ROOT / row["source"])["model"]["provider"].startswith("local "))
                for stage in row["timing"].values():
                    self.assertNotIn("estimated_usd_per_task", stage)
                continue
            rates = row["pricing"]["usd_per_million"]
            self.assertEqual(set(rates), {"uncached", "cached", "output"})
            for t in row["timing"].values():
                total = sum(t[k] * rate for k, rate in rates.items()) / 1e6
                self.assertAlmostEqual(total, t["estimated_usd"])
                self.assertAlmostEqual(total / t["n"], t["estimated_usd_per_task"])
            splits = sum(row["timing"][s]["estimated_usd"] for s in ("processing", "visualization"))
            self.assertAlmostEqual(splits, row["timing"]["all"]["estimated_usd"])

    def test_local_qwen4(self):
        row, = [r for r in read(ROOT / "site/metrics.json") if r["name"].startswith("Qwen4")]
        self.assertEqual((row["suite"], row["track"], row["effort"]), ("Lite-72 v2.1", "Codex · T1", "Thinking off"))
        self.assertIsNone(row["pricing"])
        self.assertEqual(row["eligible"], 28)
        self.assertEqual(sum(row["trials"].values()), 216)
        self.assertEqual(sum(d["correct"] for d in row["domains"].values()), 22)
        self.assertEqual(row["timing"]["processing"]["missing"], 2)
        self.assertEqual(row["timing"]["visualization"]["missing"], 0)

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
        direct, = [r for r in historical_scores() if r["name"] == "Kimi K3" and r["track"] == "No tools"]
        self.assertEqual(direct["effort"], "Low")
        self.assertEqual(read(ROOT / direct["source"])["model"]["generation_reasoning_effort"], "low")

    def test_k3_reconstructed_efficiency(self):
        rows = read(ROOT / "site/metrics.json")
        direct, = [r for r in rows if r["name"] == "Kimi K3" and r["track"] == "No tools"]
        agent, = [r for r in rows if r["name"] == "Kimi K3" and r["track"] == "Claude Code · T1"]
        self.assertEqual(direct["timing"]["all"]["requests"], 864)
        self.assertAlmostEqual(direct["elapsed"]["execution_seconds"], 89861.712)
        self.assertAlmostEqual(direct["timing"]["all"]["estimated_usd"], 10.0247058)
        self.assertEqual(agent["elapsed"]["execution_seconds"], 14793)
        usage = agent["timing"]["all"]
        self.assertEqual(usage["requests"], usage["recorded"] + usage["output_only"] + usage["unknown"])
        self.assertEqual((usage["recorded"], usage["output_only"], usage["unknown"]), (1057, 3, 9))
        self.assertAlmostEqual(usage["estimated_usd"], 11.7234057)

    def test_historical_astra_efficiency(self):
        row, = [r for r in read(ROOT / "site/metrics.json") if r["name"] == "GPT-6 Astra Medium"]
        self.assertTrue(row["elapsed"]["reconstructed"])
        self.assertAlmostEqual(row["elapsed"]["adjusted_seconds_per_task"], 338.124)
        self.assertEqual(row["pricing"]["model_id"], "gpt-6-astra")
        usage = row["timing"]["all"]
        self.assertEqual((usage["recorded"], usage["unknown"]), (1590, 7))
        self.assertEqual(usage["requests"], usage["recorded"] + usage["unknown"])
        self.assertAlmostEqual(usage["estimated_usd"], 45.345518)
        for key in ("uncached", "cached", "output", "requests", "unknown", "recorded"):
            self.assertEqual(usage[key], sum(row["timing"][s][key] for s in ("processing", "visualization")))

    def test_historical_coverage(self):
        rows = list(historical_scores())
        self.assertEqual(Counter(r["suite"] for r in rows),
                         {"Full-432": 10, "Lite-72 v2": 1, "Lite-72 v1": 1})
        published = read(ROOT / "site/metrics.json")
        self.assertEqual([r["suite"] for r in published if r["name"].startswith("Qwen3.8")], ["Full-432"])
        self.assertCountEqual([r["suite"] for r in published if r["name"] == "Kimi K3"],
                              ["Full-432", "Lite-72 v1"])
        for r in rows:
            actual, = [row for row in published if row["source"] == r["source"] and row["name"] == r["name"]
                       and row["suite"] == r["suite"]]
            if r["name"] in {"GPT-6 Astra Medium", "Kimi K3"}:
                actual = {k: v for k, v in actual.items() if k not in ("timing", "pricing", "elapsed")}
            self.assertEqual(actual, r)
            self.assertNotIn("domains", r)
            self.assertAlmostEqual(r["metrics"]["Crash %"] +
                                   r["metrics"]["Visualization No Error %"], 100)

    def test_public_sources_and_scores(self):
        for row in read(ROOT / "site/metrics.json"):
            source = ROOT / row["source"]
            self.assertTrue(source.is_file())
            if "domains" in row:
                self.assertEqual(row["metrics"], read(source)["metrics"])
            if "timing" in row:
                self.assertEqual(row["timing"]["all"]["n"], 2 * row["workflows"])
            self.assertLessEqual(row["metrics"]["VIscore"], 1)
            if row["track"] != "Published":
                self.assertAlmostEqual(sum(row["metrics"][k + " %"] for k in
                                           ("CorrectV", "MiE", "MaE", "VisFail", "Crash")), 100)
