"""Run: python -m unittest discover -s tests   (no API key, no network needed)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ig_generator import fetch, pipeline  # noqa: E402
from ig_generator.validate import validate, numbers_not_in_source  # noqa: E402

FIX = Path(__file__).parent / "fixtures" / "news_2026-W49.xml"
NOW = datetime(2026, 12, 6, 1, 0, tzinfo=timezone.utc)

STORY = {
    "title": "Gaji 20 Juta Masih Cocok Dapat KPR buat Kelas Menengah?",
    "source": "detikProperti", "published": "2026-12-03",
    "text": "Pemerintah sedang menggodok skema KPR kelas menengah. Batas gaji Rp 20 juta single dan "
            "Rp 25 juta berpasangan. Bunga 6 persen rumah tapak, 7 persen rusun. Tenor 30 tahun.",
}

GOOD = {
    "hook": "Gaji pas-pasan buat KPR komersial, kegedean buat subsidi? 🤔",
    "caption": (
        "Gaji pas-pasan buat KPR komersial, kegedean buat subsidi? 🤔\n\n"
        "Pemerintah lagi menggodok skema KPR kelas menengah: batas gaji Rp 20 juta (single) "
        "dan Rp 25 juta (berpasangan), bunga 6 persen untuk rumah tapak.\n\n"
        "📌 Cek apakah gajimu masuk batas\n📌 Tenor rencananya 30 tahun\n\n"
        "Catatan: skema ini masih digodok dan belum final, cek detail resminya sebelum mengambil keputusan.\n\n"
        "Kalau skema ini jadi, kamu pilih yang mana?\nA. Tim Tapak: punya halaman sendiri.\n"
        "B. Tim Rusun: dekat ke kantor.\nJawab A atau B, ceritakan alasanmu di komentar 💬\n\n"
        "Kalau berguna, simpan buat pantau kabarnya, kirim ke teman seperjuangan, dan cari rumah di Rumah123 ✨\n\n"
        "Sumber: detikProperti, 03/12/2026"
    ),
    "hashtags": ["#Rumah123", "#KPR", "#KelasMenengah", "#BeliRumahPertama", "#InfoProperti"],
    "headline": "Skema KPR kelas menengah digodok",
    "subheadline": "Batas gaji Rp 20 juta untuk single",
    "image_brief": "Young professional looking at a row of houses at dusk, no text.",
    "alt_text": "Seorang pekerja muda memandangi deretan rumah saat senja.",
}


class TestFetch(unittest.TestCase):
    def test_filters_dedupes_and_blocks(self):
        items = fetch.collect(local_files=[FIX], now=NOW, fulltext=False, log=lambda *_: None)
        titles = [i.title for i in items]
        self.assertEqual(len(items), 5, titles)                       # 9 raw -> 5
        self.assertFalse(any("Banjir" in t for t in titles))           # blocklist
        self.assertFalse(any("Timnas" in t for t in titles))           # off-topic
        self.assertFalse(any("Mandiri Lelang" in t for t in titles))   # older than 7 days
        self.assertEqual(sum("Akad Massal" in t for t in titles), 1)   # duplicate removed
        self.assertTrue(all(" - " not in t for t in titles))           # source suffix stripped

    def test_seen_stories_are_skipped(self):
        first = fetch.collect(local_files=[FIX], now=NOW, fulltext=False, log=lambda *_: None)
        again = fetch.collect(local_files=[FIX], now=NOW, fulltext=False, seen={first[0].id}, log=lambda *_: None)
        self.assertEqual(len(again), len(first) - 1)


class TestValidator(unittest.TestCase):
    def test_good_post_passes(self):
        self.assertEqual(validate(GOOD, STORY, "proposal"), [])

    def test_hallucinated_number_is_caught(self):
        bad = dict(GOOD, caption=GOOD["caption"].replace("bunga 6 persen", "bunga 5 persen"))
        probs = validate(bad, STORY, "proposal")
        self.assertTrue(any("['5']" in p for p in probs), probs)

    def test_number_format_variants_are_equal(self):
        self.assertEqual(numbers_not_in_source("bunga 1.31%", "mulai 1,31% per tahun"), [])
        self.assertEqual(numbers_not_in_source("217,291 unit", "217.291 unit"), [])

    def test_proposal_must_be_labelled(self):
        cap = GOOD["caption"].replace("lagi menggodok", "meluncurkan").replace(
            "masih digodok dan belum final", "sudah ada").replace("rencananya", "nantinya")
        probs = validate(dict(GOOD, caption=cap), STORY, "proposal")
        self.assertTrue(any("not final" in p for p in probs), probs)

    def test_banned_phrase_and_hashtags(self):
        cap = GOOD["caption"].replace("Jawab A atau B", "Komen di bawah ya! Jawab A atau B")
        probs = validate(dict(GOOD, caption=cap, hashtags=["#KPR"]), STORY, "proposal")
        joined = " | ".join(probs)
        self.assertIn("komen di bawah ya", joined)
        self.assertIn("#Rumah123", joined)
        self.assertIn("5-6 hashtags", joined)


class TestEndToEndMock(unittest.TestCase):
    def test_mock_run_produces_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pipeline.run(provider="mock", k=3, local_feeds=[FIX], out_root=Path(tmp),
                                remember=False, fulltext=False, now=NOW, log=lambda *_: None)
            data = json.loads((path.parent / "posts.json").read_text())
            self.assertEqual(len(data["posts"]), 3)
            for p in data["posts"]:
                self.assertTrue(p["valid"], p["problems"])
            self.assertIn("## Post 1", path.read_text())


if __name__ == "__main__":
    unittest.main()
