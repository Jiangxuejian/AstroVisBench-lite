"""Check the published score feed without access to private benchmark runs."""
from collections import Counter
import unittest

from build_site_metrics import ROOT, historical_scores, read


class SiteMetricsTests(unittest.TestCase):
    def test_historical_coverage(self):
        rows = list(historical_scores())
        self.assertEqual(Counter(r["suite"] for r in rows),
                         {"Full-432": 10, "Lite-72 v2": 3, "Lite-72 v1": 2})
        published = read(ROOT / "site/metrics.json")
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
