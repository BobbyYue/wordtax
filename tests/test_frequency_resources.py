"""Synthetic adapter controls; real resource execution is recorded separately."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_grader import g

spec = importlib.util.spec_from_file_location("frequency_test_module", g.ROOT / "scripts/frequency_resources.py")
frequency = importlib.util.module_from_spec(spec)
spec.loader.exec_module(frequency)


def reference():
    return {"provider": "wordfreq", "version": "SYNTHETIC", "language": "zh", "wordlist": "large", "low_below": 3,
            "threshold_basis": "SYNTHETIC screening only", "audience": "SYNTHETIC reader", "permission_basis": "SYNTHETIC fixture",
            "replaces": "SYNTHETIC unavailable reference", "cache_path": "cache/words.json"}


class FrequencyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        package = self.base / "provider"
        (package / "data").mkdir(parents=True)
        for name in ("__init__.py", "data/large_zh.msgpack.gz", "data/_chinese_mapping.msgpack.gz", "data/jieba_zh.txt"):
            (package / name).write_text("SYNTHETIC fixture")
        self.module = SimpleNamespace(__file__=str(package / "__init__.py"), zipf_frequency=lambda word, lang, wordlist: {"甲": 4, "乙": 2, "丙": 0}[word])
        self.text = "甲乙丙甲"
        self.tokens = [{"start": i, "end": i + 1, "quote": ch} for i, ch in enumerate(self.text)]
        self.version = patch.object(frequency.importlib.metadata, "version", return_value="SYNTHETIC").start()
        self.module_patch = patch.object(frequency.importlib, "import_module", return_value=self.module).start()
        self.addCleanup(patch.stopall)

    def prepared(self, config=None):
        return frequency.prepare(self.tokens, "SYNTHETIC tokenization", "1", config or reference(), self.base)

    def test_known_low_and_missing_are_distinct_and_recomputed(self):
        data, receipt, _ = self.prepared()
        values = g.lexical_metrics.frequency_row(self.text, self.text, data)["values"]
        self.assertEqual((values["denominator"], values["known"], values["low"], values["unknown"]), (4, 3, 1, 1))
        self.assertAlmostEqual(values["ratio"], 1 / 3)
        self.assertEqual(values["candidates"][1]["zipf"], None)
        self.assertEqual(receipt["fresh_queries"], 3)

    def test_warm_cache_needs_no_provider_queries(self):
        first, _, _ = self.prepared()
        self.module.zipf_frequency = lambda *a, **k: self.fail("Warm cache performed a new query")
        second, receipt, _ = self.prepared()
        self.assertEqual(first, second)
        self.assertEqual((receipt["cache_status"], receipt["cache_hits"], receipt["fresh_queries"]), ("reused", 3, 0))

    def test_tampered_cache_is_recomputed_not_trusted(self):
        self.prepared()
        path = self.base / "cache/words.json"
        cache = json.loads(path.read_text())
        cache["entries"]["甲"] = 1
        path.write_text(json.dumps(cache))
        data, receipt, _ = self.prepared()
        self.assertEqual(receipt["cache_status"], "invalidated")
        self.assertEqual(next(r for r in data["frequency_reference"]["records"] if r["word"] == "甲")["zipf"], 4)

    def test_provider_change_invalidates_cache(self):
        self.prepared()
        (self.base / "provider/data/large_zh.msgpack.gz").write_text("SYNTHETIC new version")
        _, receipt, _ = self.prepared()
        self.assertEqual(receipt["cache_status"], "invalidated")

    def test_cache_cannot_leave_authorized_directory(self):
        config = reference()
        config["cache_path"] = "../outside.json"
        with self.assertRaisesRegex(ValueError, "authorized"):
            self.prepared(config)

    def test_wrong_version_is_rejected(self):
        config = reference()
        config["version"] = "other"
        with self.assertRaisesRegex(ValueError, "version"):
            self.prepared(config)

    def test_missing_frequency_resource_is_not_empty_list(self):
        (self.base / "provider/data/large_zh.msgpack.gz").unlink()
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.prepared()

    def test_duplicate_query_and_omitted_tokens_are_rejected(self):
        data, _, _ = self.prepared()
        for mutate in (lambda d: d["frequency_reference"]["records"].append(copy.deepcopy(d["frequency_reference"]["records"][0])),
                       lambda d: d["frequency_reference"]["records"].pop(), lambda d: d["tokens"].pop()):
            bad = copy.deepcopy(data)
            mutate(bad)
            with self.assertRaises(ValueError):
                g.lexical_metrics.frequency_row(self.text, self.text, bad)

    def test_missing_is_null_not_zero_or_nan(self):
        data, _, _ = self.prepared()
        for value in (0, float("nan")):
            bad = copy.deepcopy(data)
            for record in bad["frequency_reference"]["records"]:
                if record["status"] == "not_found_or_below_floor":
                    record["zipf"] = value
            with self.assertRaises(ValueError):
                g.lexical_metrics.frequency_row(self.text, self.text, bad)

    def test_list_and_frequency_cannot_silently_mix(self):
        data, _, _ = self.prepared()
        data["wordlist"] = {"version": "SYNTHETIC", "entries": ["甲"]}
        with self.assertRaisesRegex(ValueError, "silently combine"):
            g.lexical_metrics.frequency_row(self.text, self.text, data)

    def test_real_original_spans_become_context_review_candidates(self):
        data, _, _ = self.prepared()
        measured = g.metrics.measure(self.text, g.load(g.ROOT / "config/metrics.json"), {"tokenization": data})
        signals = [s for s in measured["signals"] if s["kind"] == "vocabulary"]
        self.assertEqual([s["match"]["quote"] for s in signals], ["乙", "丙"])
        row = next(r for r in measured["rows"] if r["id"] == "zh_words")
        self.assertEqual(row["state"], "measured")
        rendered = g.metric_report.values_text(row)
        self.assertIn("未查得1", rendered)
        self.assertNotIn("表外", rendered)

    def test_missing_threshold_basis_and_permission_are_rejected(self):
        for key in ("threshold_basis", "permission_basis", "audience", "replaces"):
            config = reference()
            del config[key]
            with self.assertRaises(ValueError):
                self.prepared(config)


if __name__ == "__main__":
    unittest.main()
