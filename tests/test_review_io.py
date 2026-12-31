"""Synthetic transport, selected reads, exact edits and lexical lookup checks."""
import argparse
import copy
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_grader import Fixture, ROOT, g


class ReviewIOTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        with patch.object(g.review_io, "AUTO_BYTES", 0):
            self.f = Fixture(self.root)

    def packet(self):
        return g.packet(self.f.run, "professional")[0]

    def test_auto_indexes_large_only_and_full_remains_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            original = g.packet(f.run, "professional")[0]
            self.assertNotIn("packet_mode", original)
            self.assertEqual(g.review_io.pack(original, "hash", g.encoded, "full"), original)
            self.assertEqual(g.review_io.pack(original, "hash", g.encoded), original)
            self.assertEqual(g.review_io.pack(original, "hash", g.encoded, "indexed")["packet_mode"], "indexed")
            with self.assertRaises(ValueError):
                g.review_io.pack(original, "hash", g.encoded, "summary")

    def test_index_restores_all_spans_and_assets_without_changing_checks(self):
        p = self.packet()
        plan = g.load(self.f.run / "metric-plan.json")
        self.assertEqual(p["artifact_text"], self.f.text)
        self.assertEqual(len(p["metric_plan"]["metrics"]), 60)
        self.assertNotIn("units", p["metric_plan"])
        self.assertEqual(sum(p["metric_plan"]["unit_index"]["counts"].values()), len(plan["units"]))
        exact = g.review_io.units(g, argparse.Namespace(run=self.f.run, ids=list(plan["units"])))
        self.assertEqual(exact["units"], plan["units"])
        restored = g.review_io.full_assets(p["assets"], lambda path: (self.f.run / path).read_text("utf-8"))
        self.assertEqual(restored[0]["text"], self.f.source.read_text("utf-8"))
        self.assertNotIn("text_external", restored[0])
        self.assertTrue(p["assets"][0]["text_external"])

    def test_missing_lexical_resources_name_the_actual_input_without_changing_status(self):
        rows = {row["id"]: row for row in g.load(self.f.run / "measurement-preflight.json")["metrics"]}
        for key, field in {"zh_char": "wordlists.zh_char", "en_word": "wordlists.en_word",
                           "zh_words": "tokenization", "function_words": "pos_tokens"}.items():
            self.assertEqual(rows[key]["state"], "unavailable")
            self.assertEqual(rows[key]["required_input"], field)
            self.assertIn(field, rows[key]["reason"])

    def test_indexed_and_full_finish_identical_scores_reports_and_reader_packets(self):
        for profile in ("functional", "message", "literary", "creative"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                with patch.object(g.review_io, "AUTO_BYTES", 10 ** 9):
                    full = Fixture(a, profile=profile)
                with patch.object(g.review_io, "AUTO_BYTES", 0):
                    indexed = Fixture(b, profile=profile)
                for f in (full, indexed):
                    _, _, v = f.reviews(packet_mode="full")
                    result = g.finish(argparse.Namespace(run=f.run, verdict=f.save("verdict.json", v)))
                    self.assertEqual(result["verification"], "verified")
                grades = [g.load(f.run / "grade.json") for f in (full, indexed)]
                for grade in grades:
                    for binding in ("manifest_sha256", "verdict_packet_sha256"):
                        self.assertEqual(len(grade.pop(binding)), 64)
                self.assertEqual(grades[0], grades[1])
                for name in ("report.md", "metrics.csv", "sentences.csv", "metrics-details.md",
                             "packets/reader-free.json", "packets/reader-tasks.json"):
                    self.assertEqual((full.run / name).read_bytes(), (indexed.run / name).read_bytes(), name)
                self.assertEqual(g.packet(full.run, "verdict")[0]["assets"], g.packet(indexed.run, "verdict")[0]["assets"])

    def test_source_slices_rejoin_exactly_with_absolute_offsets(self):
        path = self.packet()["assets"][0]["file"]
        start, chunks = 0, []
        while start is not None:
            result = g.review_io.source(g, argparse.Namespace(run=self.f.run, file=path, start=start, count=3))
            chunks.append(result["text"])
            self.assertEqual(result["end"] - result["start"], len(result["text"]))
            start = result["next_start"]
        self.assertEqual("".join(chunks), self.f.source.read_text("utf-8"))

    def test_unauthorized_source_tamper_and_invalid_slices_rejected(self):
        path = self.packet()["assets"][0]["file"]
        for file, start, count in (("../source.txt", 0, 10), ("artifact.txt", 0, 10),
                                   (path, -1, 1), (path, 100000, 1), (path, 0, 0), (path, 0, 40001)):
            with self.subTest(file=file, start=start, count=count), self.assertRaises(ValueError):
                g.review_io.source(g, argparse.Namespace(run=self.f.run, file=file, start=start, count=count))
        self.f.source.write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Original input changed"):
            g.review_io.source(g, argparse.Namespace(run=self.f.run, file=path, start=0, count=10))

    def test_source_snapshot_plan_and_packet_tamper_rejected(self):
        paths = [self.packet()["assets"][0]["file"], "metric-plan.json", "packets/professional.json"]
        for relative in paths:
            file = self.f.run / relative
            raw = file.read_bytes()
            try:
                file.write_bytes(raw + b" ")
                with self.subTest(path=relative), self.assertRaises(ValueError):
                    g.review_io.bound(g, self.f.run, relative)
            finally:
                file.write_bytes(raw)

    def test_units_do_not_accept_unknown_or_overlapping_ranges(self):
        for ids in (["S99999"], ["S00001", "S00001"], ["all"], ["S00001..B00002"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                g.review_io.units(g, argparse.Namespace(run=self.f.run, ids=ids))

    def test_whole_article_check_can_use_exact_spans_without_repeating_text(self):
        result = g.review_io.units(g, argparse.Namespace(run=self.f.run, ids=["Q05"], spans_only=True))
        expected = g.load(self.f.run / "metric-plan.json")["units"]["Q05"]
        self.assertEqual(result["units"]["Q05"], {k: expected[k] for k in ("start", "end")})
        self.assertEqual(result["artifact_sha256"], self.f.manifest["artifact_sha256"])

    def test_inspect_pages_preserve_exact_values_and_escape_paths(self):
        file = self.f.save("large.json", {"a/b": {"~x": [{"value": i} for i in range(20)]}})
        args = argparse.Namespace(input=file, pointer="/a~1b/~0x", summary=False, start=0, count=7)
        values = []
        while args.start is not None:
            result = g.review_io.inspect(g, args)
            values.extend(result["value"])
            args.start = result["next_start"]
        self.assertEqual(values, [{"value": i} for i in range(20)])
        result = g.review_io.inspect(g, argparse.Namespace(input=file, pointer="", summary=True, start=0, count=10))
        self.assertIn("a/b", result["summary"])
        self.assertNotIn("value", result)

    def test_large_output_fails_instead_of_silent_truncation(self):
        file = self.f.save("large.json", {"long": "x" * 50000})
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/review_io.py"),
                                 "inspect", "--input", str(file)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Nothing was truncated", result.stderr)

    def test_default_string_inspection_returns_normal_reason_without_extra_call(self):
        reason = "Synthetic supported judgment: preserve the release conditions and pending date."
        file = self.f.save("reason.json", {"reason": reason})
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/review_io.py"), "inspect", "--input", str(file),
                                 "--pointer", "/reason"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        value = json.loads(result.stdout)
        self.assertEqual(value["value"], reason)
        self.assertIsNone(value["next_start"])

    def patch_args(self, operations):
        base = {**self.f.head("professional"), "limits": ["old"], "nested": {"a": [1, 2]}}
        file = self.f.save("draft.json", base)
        return base, argparse.Namespace(base=file, expect_sha256=g.digest(file.read_bytes()),
            changes=self.f.save("changes.json", operations), output=self.root / "new.json")

    def test_patch_preserves_every_unselected_value_and_original_bytes(self):
        original, args = self.patch_args([{"path": "/limits", "value": ["new"]}, {"path": "/nested/a/1", "value": 3}])
        raw = args.base.read_bytes()
        result = g.review_io.patch(g, args)
        expected = copy.deepcopy(original)
        expected["limits"] = ["new"]
        expected["nested"]["a"][1] = 3
        self.assertEqual(g.load(args.output), expected)
        self.assertEqual(args.base.read_bytes(), raw)
        self.assertEqual(result["status"], "draft-written-not-validated")

    def test_stale_patch_or_identity_or_unknown_or_overlap_rejected(self):
        cases = [[{"path": "", "value": {}}], [{"path": "/context_id", "value": "wrong"}],
                 [{"path": "/nested/a/01", "value": 3}], [{"path": "/missing", "value": 3}],
                 [{"path": "/nested", "value": {"a": [1]}}, {"path": "/nested/a", "value": []}],
                 [{"path": "/limits", "value": []}, {"path": "/limits", "value": [1]}],
                 [{"path": "/~2", "value": 1}]]
        for changes in cases:
            _, args = self.patch_args(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                g.review_io.patch(g, args)
            self.assertFalse(args.output.exists())
        _, args = self.patch_args([{"path": "/limits", "value": []}])
        args.expect_sha256 = "old"
        with self.assertRaisesRegex(ValueError, "base changed"):
            g.review_io.patch(g, args)

    def test_patch_cannot_write_frozen_run_or_overwrite_or_follow_alias(self):
        _, args = self.patch_args([{"path": "/limits", "value": []}])
        for output in (self.f.run / "draft.json", args.base):
            args.output = output
            with self.subTest(output=str(output)), self.assertRaises(ValueError):
                g.review_io.patch(g, args)
        alias = self.root / "alias"
        alias.symlink_to(self.f.run, target_is_directory=True)
        args.output = alias / "draft.json"
        with self.assertRaises(ValueError):
            g.review_io.patch(g, args)

    def test_patch_never_turns_missing_coverage_into_acceptance(self):
        p, _, _ = self.f.reviews()
        args = argparse.Namespace(base=self.root / "professional.json",
            expect_sha256=g.digest((self.root / "professional.json").read_bytes()),
            changes=self.f.save("drop.json", [{"path": "/measurement_completion/annotations/grammar/groups", "value": []}]),
            output=self.root / "invalid.json")
        g.review_io.patch(g, args)
        with self.assertRaises(ValueError):
            g.professional(self.f.run, self.f.manifest, g.load(args.output), with_measurements=True)


class LexicalIndexTests(unittest.TestCase):
    def test_randomized_sentence_containment_matches_naive_counts(self):
        rng = random.Random(31)
        text = "in the office. with a note. Alice waits. " * 20
        categories = {"function": ["det", "prep"], "preposition": ["prep"]}
        tokens = [{"start": m.start(), "end": m.end(), "quote": m[0], "tag": rng.choice(["det", "prep", "other"])}
                  for m in re.finditer(r"[A-Za-z]+", text)]
        rng.shuffle(tokens)
        units = []
        for _ in range(250):
            a = rng.randrange(len(text))
            b = rng.randrange(a + 1, len(text) + 1)
            units.append({"start": a, "end": b, "quote": text[a:b]})
        data = {"pos_tokens": {"method": "SYNTHETIC", "version": "1", "tokens": tokens, "categories": categories}}
        result = g.lexical_metrics.lexical(text, text, data, units)[-1]["values"]["per_sentence"]
        expected = []
        for unit in units:
            items = [t for t in tokens if unit["start"] <= t["start"] < t["end"] <= unit["end"]]
            expected.append({**unit, "tokens": len(items), **{key: sum(t["tag"] in tags for t in items) for key, tags in categories.items()}})
        self.assertEqual(result, expected)

    def test_invalid_token_coverage_and_overlap_still_rejected(self):
        data = {"method": "SYNTHETIC", "version": "1", "categories": {"function": [], "preposition": []},
                "tokens": [{"start": 0, "end": 3, "quote": "the", "tag": "det"}]}
        with self.assertRaises(ValueError):
            g.lexical_metrics.lexical("the cat", "the cat", {"pos_tokens": data})
        data["tokens"] *= 2
        with self.assertRaises(ValueError):
            g.lexical_metrics.lexical("the", "the", {"pos_tokens": data})


if __name__ == "__main__":
    unittest.main()
