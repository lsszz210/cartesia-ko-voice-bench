"""Tests for the Korean benchmark corpus."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.corpus import (  # noqa: E402
    CATEGORIES,
    CorpusError,
    category_counts,
    filter_sentences,
    load_dataset,
    parse_sentences,
)


class BundledDatasetTests(unittest.TestCase):
    def test_bundled_dataset_loads_and_covers_every_category(self):
        sentences = load_dataset()
        self.assertEqual(len(sentences), 36)
        counts = category_counts(sentences)
        for category in CATEGORIES:
            self.assertEqual(counts[category], 6, f"category {category} should have 6 sentences")
        self.assertIn("edge", CATEGORIES)

    def test_edge_sentences_cover_currency_and_versions(self):
        edge = [s for s in load_dataset() if s.category == "edge"]
        texts = " ".join(s.text for s in edge)
        for marker in ("₩", "$", "%", "/", ":"):
            self.assertIn(marker, texts)

    def test_every_sentence_has_required_fields(self):
        for sentence in load_dataset():
            self.assertTrue(sentence.text.strip())
            self.assertTrue(sentence.focus.strip())
            self.assertIn(sentence.category, CATEGORIES)
            self.assertIsInstance(sentence.tags, tuple)

    def test_ids_are_unique(self):
        ids = [s.id for s in load_dataset()]
        self.assertEqual(len(ids), len(set(ids)))


class ValidationTests(unittest.TestCase):
    def _valid_raw(self):
        return {
            "language": "ko",
            "sentences": [
                {"id": "a_1", "category": "numbers", "text": "하나", "focus": "숫자", "tags": ["t"]},
            ],
        }

    def test_parse_valid(self):
        sentences = parse_sentences(self._valid_raw())
        self.assertEqual(len(sentences), 1)
        self.assertEqual(sentences[0].id, "a_1")

    def test_duplicate_id_rejected(self):
        raw = self._valid_raw()
        raw["sentences"].append(dict(raw["sentences"][0]))
        with self.assertRaises(CorpusError):
            parse_sentences(raw)

    def test_empty_text_rejected(self):
        raw = self._valid_raw()
        raw["sentences"][0]["text"] = "  "
        with self.assertRaises(CorpusError):
            parse_sentences(raw)

    def test_unknown_category_rejected(self):
        raw = self._valid_raw()
        raw["sentences"][0]["category"] = "weather"
        with self.assertRaises(CorpusError):
            parse_sentences(raw)

    def test_wrong_language_rejected(self):
        raw = self._valid_raw()
        raw["language"] = "en"
        with self.assertRaises(CorpusError):
            parse_sentences(raw)

    def test_empty_sentence_list_rejected(self):
        with self.assertRaises(CorpusError):
            parse_sentences({"language": "ko", "sentences": []})

    def test_bad_tags_rejected(self):
        raw = self._valid_raw()
        raw["sentences"][0]["tags"] = [1, 2]
        with self.assertRaises(CorpusError):
            parse_sentences(raw)

    def test_invalid_id_rejected(self):
        raw = self._valid_raw()
        raw["sentences"][0]["id"] = "BAD ID!"
        with self.assertRaises(CorpusError):
            parse_sentences(raw)

    def test_missing_file_and_bad_json(self):
        with self.assertRaises(CorpusError):
            load_dataset("/nonexistent/path/sentences.json")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(CorpusError):
                load_dataset(path)


class FilterTests(unittest.TestCase):
    def test_filter_by_category_and_limit(self):
        sentences = load_dataset()
        dates = filter_sentences(sentences, categories=["dates"])
        self.assertTrue(all(s.category == "dates" for s in dates))
        limited = filter_sentences(sentences, limit=2)
        self.assertEqual(len(limited), 2)

    def test_filter_by_id(self):
        selected = filter_sentences(load_dataset(), sentence_ids=["num_01", "date_01"])
        self.assertEqual([s.id for s in selected], ["num_01", "date_01"])

    def test_unknown_category_or_id_raises(self):
        sentences = load_dataset()
        with self.assertRaises(CorpusError):
            filter_sentences(sentences, categories=["weather"])
        with self.assertRaises(CorpusError):
            filter_sentences(sentences, sentence_ids=["nope_99"])

    def test_no_selection_raises(self):
        with self.assertRaises(CorpusError):
            filter_sentences(load_dataset(), categories=["dates"], sentence_ids=["num_01"])

    def test_invalid_limit_raises(self):
        with self.assertRaises(CorpusError):
            filter_sentences(load_dataset(), limit=0)


if __name__ == "__main__":
    unittest.main()
