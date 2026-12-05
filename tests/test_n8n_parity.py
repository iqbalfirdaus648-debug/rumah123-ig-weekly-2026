"""The n8n workflow must make the same decisions as the Python pipeline.

Rebuilds the workflow JSON, runs its Code nodes in Node.js with n8n globals mocked
(tests/n8n_harness.js), and compares validator verdicts with validate.py.
Skipped if `node` is not installed.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from ig_generator import fetch  # noqa: E402
from ig_generator.validate import validate  # noqa: E402
from test_pipeline import GOOD, STORY  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "news_2026-W49.xml"


def variants():
    yield GOOD, "proposal"
    yield dict(GOOD, caption=GOOD["caption"].replace("bunga 6 persen", "bunga 5 persen")), "proposal"
    yield dict(GOOD, hashtags=["#KPR", "#Rumah"]), "final"
    yield dict(GOOD, caption=GOOD["caption"].replace("Jawab A atau B", "Komen di bawah ya!")), "final"
    yield dict(GOOD, caption=GOOD["caption"].replace("03/12/2026", "04/12/2026")), "final"
    cap = (GOOD["caption"].replace("lagi menggodok", "meluncurkan")
           .replace("masih digodok dan belum final", "sudah ada").replace("rencananya", "nantinya"))
    yield dict(GOOD, caption=cap), "proposal"
    yield dict(GOOD, headline="Skema KPR kelas menengah resmi berlaku mulai 2027 untuk semua"), "proposal"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TestN8nParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_n8n.py")], check=True, capture_output=True)
        wf = ROOT / "n8n" / "rumah123_weekly_ig_generator.json"
        # Shift fixture dates so they are "this week" relative to the real clock (n8n code uses Date.now()).
        items = fetch.parse_feed(FIX.read_bytes())
        newest = max(i.published for i in items)
        shift = datetime.now(timezone.utc).date() - datetime.fromisoformat(newest).date()
        rss = [{
            "title": f"{i.title} - {i.source}", "link": i.link, "contentSnippet": i.text,
            "isoDate": (datetime.fromisoformat(i.published) + shift).strftime("%Y-%m-%dT10:00:00.000Z"),
        } for i in items]
        cls.cases_py = list(variants())
        cases = {
            "validator": [{"post": p, "story": STORY, "status": s} for p, s in cls.cases_py],
            "rss_items": rss,
            "write_response": GOOD,
            "write_ctx": {"story": {**STORY, "link": "https://example.com"},
                          "pick": {"status": "proposal", "audience": "a", "angle": "b"}},
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(cases, f)
        r = subprocess.run(["node", str(ROOT / "tests" / "n8n_harness.js"), str(wf), f.name],
                           capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_validator_verdicts_match_python(self):
        for (post, status), js_problems in zip(self.cases_py, self.out["validator"]):
            self.assertEqual(sorted(validate(post, STORY, status)), sorted(js_problems))

    def test_filter_node_matches_python_filter(self):
        titles = self.out["filter_titles"]
        self.assertEqual(len(titles), 5, titles)
        self.assertFalse(any("Banjir" in t or "Timnas" in t or "Mandiri" in t for t in titles))

    def test_parse_picks_drops_invented_ids(self):
        self.assertTrue(self.out["select_has_k"])
        self.assertEqual(self.out["picks"], 3)

    def test_validate_node_handles_fenced_json(self):
        self.assertTrue(self.out["validate_valid"], self.out["validate_problems"])
        self.assertTrue(self.out["fix_prompt_has_problems"])
        self.assertIn("caption", self.out["row_keys"])


if __name__ == "__main__":
    unittest.main()
